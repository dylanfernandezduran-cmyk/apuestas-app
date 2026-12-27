"""Más casas vía OddsPapi (plan gratis: 250 consultas al mes, todas las casas, Pinnacle incluida en la misma respuesta).
Se activa sólo si existe la llave ODDSPAPI_KEY (secreto del repo). Presupuesto: 1 revisión al día (desde las 9:00 CDMX),
hasta 5 partidos de fútbol del día en las ligas principales; nunca más de 8 consultas al día ni 240 al mes.
Para cada partido: precio justo = Pinnacle sin vig (1X2) del MISMO payload; cualquier casa que pague más con >= 2% de valor
(y a no más de 12 pp del justo, para descartar datos rotos) se marca. Nada se inventa: sin llave, sin Pinnacle o sin respuesta, no hay datos."""
import json, os, time
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
import httpx
from . import history
from .market import _sim

BASE = "https://api.oddspapi.io/v4"
CDMX = ZoneInfo("America/Mexico_City")
SOCCER_ID = 10
PRIORITY = ["mex.1", "uefa.champions", "eng.1", "esp.1", "ita.1", "ger.1", "fra.1", "uefa.europa", "usa.1", "uefa.europa.conf"]
TOURNAMENT_NAMES = {"mex.1": ("Mexico", "Liga MX"), "uefa.champions": ("International Clubs", "UEFA Champions League"), "eng.1": ("England", "Premier League"),
                    "esp.1": ("Spain", "LaLiga"), "ita.1": ("Italy", "Serie A"), "ger.1": ("Germany", "Bundesliga"), "fra.1": ("France", "Ligue 1"),
                    "uefa.europa": ("International Clubs", "UEFA Europa League"), "usa.1": ("USA", "MLS"), "uefa.europa.conf": ("International Clubs", "UEFA Conference League")}
MAX_GAMES, MAX_DAY, MAX_MONTH = 5, 8, 240
EV_MIN, MAX_GAP = 0.02, 0.12
SKIP = ("demo", "singbet-b", "vertexv1")
# Casas que se pueden usar desde México (slug exacto de OddsPapi). bet365.de / betano.pe, etc. NO cuentan: son otras licencias.
MX_BOOKS = {"caliente", "codere", "playdoit", "betano.mx", "winpot.mx", "strendus", "bet365", "betway", "bwin", "betsson", "stake",
            "1xbet", "betcris", "jugabet", "mostbet", "campobet"}
MX_HINT = ("caliente", "codere", "playdoit", "betano", "winpot", "strendus", "bet365", "betway", "bwin", "betsson", "stake", "mostbet", "campobet", "1xbet", "betcris", "jugabet")


def is_mx(slug):
    s = (slug or "").lower()
    return s in MX_BOOKS or s.endswith(".mx")


def snapshot(league, eid, max_age_h=36, now=None):
    """Última foto de OddsPapi para el partido: (books, ts) o None. books = {slug: {home, draw, away}} en decimal."""
    now = now or time.time()
    with history._lock:
        c = _c()
        if c is None: return None
        r = c.execute("SELECT books, ts FROM mas_casas WHERE league=? AND eid=?", (league, str(eid))).fetchone()
    if not r or now - r[1] > max_age_h * 3600: return None
    return json.loads(r[0]), r[1]


def best_mx(books):
    """Mejor precio por lado SOLO entre casas que se pueden usar desde México: {side: (slug, dec)}."""
    out = {}
    for slug, row in (books or {}).items():
        if not is_mx(slug): continue
        for side, d in row.items():
            if side not in out or d > out[side][1]: out[side] = (slug, d)
    return out


def key():
    return (os.environ.get("ODDSPAPI_KEY") or "").strip()


# ------------------------------------------------------------------ base de datos (presupuesto, caché, resultados)
def _c():
    c = history._open()
    if c is None: return None
    c.execute("CREATE TABLE IF NOT EXISTS oddspapi_calls(day TEXT, n INTEGER, PRIMARY KEY(day))")
    c.execute("CREATE TABLE IF NOT EXISTS oddspapi_cache(k TEXT PRIMARY KEY, v TEXT, ts INTEGER)")
    c.execute("""CREATE TABLE IF NOT EXISTS mas_casas(league TEXT, eid TEXT, home TEXT, away TEXT, start_ts INTEGER, books TEXT, ts INTEGER,
                 PRIMARY KEY(league, eid))""")
    return c


def budget(now=None):
    d = datetime.fromtimestamp(now or time.time(), CDMX)
    with history._lock:
        c = _c()
        if c is None: return dict(day=0, month=0)
        day = (c.execute("SELECT n FROM oddspapi_calls WHERE day=?", (d.strftime("%Y-%m-%d"),)).fetchone() or [0])[0]
        month = c.execute("SELECT COALESCE(SUM(n),0) FROM oddspapi_calls WHERE day LIKE ?", (d.strftime("%Y-%m") + "%",)).fetchone()[0]
    return dict(day=day, month=month)


def espera(now=None):
    """¿Hoy no hay nada que preguntar? Frase para el panel si la revisión de hoy ya corrió y no hubo consultas (sin partidos de sus ligas); si no, None."""
    now = now or time.time()
    d = datetime.fromtimestamp(now, CDMX)
    with history._lock:
        c = _c()
        if c is None: return None
        done = c.execute("SELECT v FROM oddspapi_cache WHERE k='last_day'").fetchone()
        ult = c.execute("SELECT MAX(day) FROM oddspapi_calls WHERE n>0").fetchone()[0]
    if budget(now)["day"]: return None
    u = f" Última consulta: {ult}." if ult else ""
    if done and json.loads(done[0]) == d.strftime("%Y-%m-%d"):
        return "En espera: hoy no quedan partidos de las ligas de fútbol que revisa, así que no gasta consultas." + u
    if budget(now)["month"] >= MAX_MONTH: return "En espera: tope propio del mes alcanzado, para no pasar del plan gratis. Vuelve el día 1." + u
    return ("En espera: la primera revisión del día es a las 9:00." + u) if d.hour < 9 else None


def _spend(now=None):
    d = datetime.fromtimestamp(now or time.time(), CDMX).strftime("%Y-%m-%d")
    with history._lock:
        c = _c()
        c.execute("INSERT INTO oddspapi_calls(day, n) VALUES(?, 1) ON CONFLICT(day) DO UPDATE SET n = n + 1", (d,))
        c.commit()


def _can_spend(now=None):
    b = budget(now)
    return b["day"] < MAX_DAY and b["month"] < MAX_MONTH


def _get(path, params, now=None):
    if not key() or not _can_spend(now): return None
    _spend(now)
    from .cache import host_event
    try:
        r = httpx.get(f"{BASE}{path}", params=dict(params, apiKey=key()), timeout=20)
    except Exception as e:
        host_event("api.oddspapi.io", False, type(e).__name__)
        return None
    if r.status_code == 404:
        host_event("api.oddspapi.io", True); return []          # p. ej. FIXTURE_NOT_FOUND = ventana vacía
    if r.status_code != 200:
        host_event("api.oddspapi.io", False, f"HTTP {r.status_code}"); return None
    host_event("api.oddspapi.io", True)
    try: return r.json()
    except Exception: return None
    finally: time.sleep(1.1)                    # la doc pide >= 1 s entre consultas


def _cache_get(k, max_age):
    with history._lock:
        c = _c(); row = c.execute("SELECT v, ts FROM oddspapi_cache WHERE k=?", (k,)).fetchone()
    if row and time.time() - row[1] < max_age:
        return json.loads(row[0])
    return None


def _cache_put(k, v):
    with history._lock:
        c = _c(); c.execute("INSERT OR REPLACE INTO oddspapi_cache(k, v, ts) VALUES(?,?,?)", (k, json.dumps(v), int(time.time()))); c.commit()


# ------------------------------------------------------------------ interpretación
def tournament_ids(tournaments):
    """Lista de /tournaments -> {liga: tournamentId} con los nombres de TOURNAMENT_NAMES."""
    out = {}
    for lg, (cat, name) in TOURNAMENT_NAMES.items():
        best, sc = None, 0
        for t in tournaments or []:
            s = _sim(t.get("tournamentName") or "", name) + (0.5 if _sim(t.get("categoryName") or "", cat) >= 1 else 0)
            if s > sc: best, sc = t, s
        if best and sc >= 1: out[lg] = best.get("tournamentId")
    return out


def parse_1x2(payload):
    """/odds -> {slug: {'home': dec, 'draw': dec, 'away': dec}} sólo con precios activos y sin feeds de prueba."""
    out = {}
    for slug, bk in ((payload or {}).get("bookmakerOdds") or {}).items():
        if "+" in slug or slug in SKIP: continue
        mk = ((bk or {}).get("markets") or {}).get("101") or {}
        oc = mk.get("outcomes") or {}
        row = {}
        for oid, side in (("101", "home"), ("102", "draw"), ("103", "away")):
            pr = (((oc.get(oid) or {}).get("players") or {}).get("0") or {})
            if pr.get("active") is False or pr.get("price") in (None, 0): continue
            try: row[side] = float(pr["price"])
            except Exception: continue
        if len(row) == 3: out[slug] = row
    return out


def fair(books):
    pin = books.get("pinnacle")
    if not pin: return None
    imp = {k: 1 / v for k, v in pin.items()}; t = sum(imp.values())
    return {k: v / t for k, v in imp.items()}


def value_finds(books):
    """Casas que pagan más que el justo de Pinnacle: [dict(book, side, price, ev, p, mx)] de mayor a menor valor."""
    p = fair(books)
    if not p: return []
    out = []
    for slug, row in books.items():
        if slug == "pinnacle": continue
        for side, d in row.items():
            ev = p[side] * d - 1
            if ev >= EV_MIN and abs(1 / d - p[side]) <= MAX_GAP:
                out.append(dict(book=slug, side=side, price=d, ev=round(ev * 100, 2), p=round(p[side], 4), mx=is_mx(slug)))
    out.sort(key=lambda x: -x["ev"])
    return out


def best_prices(books):
    out = {}
    for slug, row in books.items():
        for side, d in row.items():
            if side not in out or d > out[side][1]: out[side] = (slug, d)
    return out


# ------------------------------------------------------------------ revisión diaria
async def daily(now=None):
    """Una vez al día (desde las 9:00 CDMX): odds de todas las casas para hasta 5 partidos de fútbol de hoy. Devuelve cuántos guardó."""
    if not key(): return 0
    from . import data
    now = now or time.time()
    d = datetime.fromtimestamp(now, CDMX)
    if d.hour < 9: return 0
    today = d.strftime("%Y-%m-%d")
    with history._lock:
        c = _c()
        done = c.execute("SELECT v FROM oddspapi_cache WHERE k='last_day'").fetchone()
    if done and json.loads(done[0]) == today: return 0
    games = []
    for lg in PRIORITY:
        try:
            gs = await data.list_games(lg)
            gs = gs[0] if isinstance(gs, tuple) else gs
        except Exception:
            continue
        for g in gs or []:
            st = data.parse_dt(g.get("date"))
            if g.get("state") == "pre" and st and st.astimezone(CDMX).strftime("%Y-%m-%d") == today and st.timestamp() > now + 1800:
                games.append((lg, g, st))
    games = games[:MAX_GAMES]
    _cache_put("last_day", today)
    if not games: return 0
    tids = _cache_get("tournaments", 30 * 86400)
    if tids is None:
        tl = _get("/tournaments", dict(sportId=SOCCER_ID), now)
        if tl is None: return 0
        tids = tournament_ids(tl); _cache_put("tournaments", tids)
    fx = {}
    for lg in {lg for lg, _, _ in games}:
        tid = tids.get(lg)
        if not tid: continue
        r = _get("/fixtures", {"tournamentId": tid, "from": today, "to": (d + timedelta(days=1)).strftime("%Y-%m-%d")}, now)
        fx[lg] = r if isinstance(r, list) else []
    saved = 0
    for lg, g, st in games:
        f = next((x for x in fx.get(lg, []) if _sim(x.get("participant1Name") or "", g["home"]["name"]) >= 1
                  and _sim(x.get("participant2Name") or "", g["away"]["name"]) >= 1), None)
        if not f: continue
        payload = _get("/odds", {"fixtureId": f["fixtureId"]}, now)
        books = parse_1x2(payload)
        if "pinnacle" not in books: continue
        with history._lock:
            c = _c()
            c.execute("INSERT OR REPLACE INTO mas_casas(league, eid, home, away, start_ts, books, ts) VALUES(?,?,?,?,?,?,?)",
                      (lg, str(g["id"]), g["home"]["name"], g["away"]["name"], int(st.timestamp()), json.dumps(books), int(now)))
            c.commit()
        saved += 1
    return saved


def board(now=None):
    now = now or time.time()
    with history._lock:
        c = _c()
        if c is None: return dict(active=bool(key()), games=[], budget=dict(day=0, month=0))
        rows = c.execute("SELECT league, eid, home, away, start_ts, books, ts FROM mas_casas WHERE start_ts>? ORDER BY start_ts", (now - 3 * 3600,)).fetchall()
    games = []
    for lg, eid, h, a, st, books, ts in rows:
        b = json.loads(books)
        games.append(dict(league=lg, eid=eid, home=h, away=a, start_ts=st, ts=ts, n_books=len(b), fair=fair(b),
                          best={k: dict(book=v[0], price=v[1]) for k, v in best_prices(b).items()}, value=value_finds(b)[:8],
                          mx={s: r for s, r in b.items() if is_mx(s)}))
    return dict(active=bool(key()), games=games, budget=budget(now), limits=dict(day=MAX_DAY, month=MAX_MONTH))
