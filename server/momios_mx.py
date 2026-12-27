"""NRNM · momios de casinos mexicanos (Winpot) contra Pinnacle, vía OddsPapi (plan gratis, llave ODDSPAPI_KEY en secretos).

Por qué así y no leyendo las páginas de los casinos: sus sitios cargan los momios con APIs internas sin documentar y sus
términos no permiten automatizarlas; NRNM no evade restricciones ni usa endpoints privados. OddsPapi es un agregador con
API documentada y plan gratis (250 consultas al mes). Verificado el 25-dic-2026 con la llave real (sondeo):
  · winpot.mx  → ACTIVO. OddsPapi lo marca como copia («cloneOf») del feed de Lottoland: el precio puede no ser idéntico al de winpot.mx.
  · caliente   → ACCESO RESTRINGIDO en el plan gratis (403 RESTRICTED_ACCESS).
  · betano.mx  → copia del feed general de Betano; betcris → copia de bookmaker.eu. PlayDoIt, Codere MX, Strendus y Novibet no aparecen.
Consumo: GET /v4/odds-by-tournaments (hasta 5 torneos, UNA casa por consulta). Por revisión: 1 consulta de Winpot + 1 de Pinnacle por
grupo de torneos (9:00 los dos grupos = 4 consultas; 16:00 sólo EE. UU. + Liga MX = 2). Tope compartido con mascasas.py (8 al día, 240 al mes).

Comparación estricta: sólo se compara un precio de Winpot con el de Pinnacle si coinciden partido, mercado, periodo, línea,
selección (y jugador en props). Sin la pareja exacta no hay EV. Nada se inventa."""
from __future__ import annotations

import json, os, time
from datetime import datetime
from zoneinfo import ZoneInfo

from . import history
from . import mascasas as MC

CDMX = ZoneInfo("America/Mexico_City")
CAT_PATH = os.path.join(os.path.dirname(__file__), "datos", "oddspapi_mercados_v1.json")
BOOKS = ("winpot.mx", "pinnacle")              # casas que se piden (una consulta cada una)
NAMES = {"winpot.mx": "Winpot", "pinnacle": "Pinnacle", "caliente": "Caliente"}
# torneos de OddsPapi (ids confirmados en el sondeo del 25-dic-2026; fútbol: los que ya usa mascasas.py)
TOURNAMENTS = {"nba": 132, "nfl": 31, "nhl": 234, "mlb": 109, "mex.1": 27464, "eng.1": 17, "esp.1": 8, "uefa.champions": 7,
               "ita.1": 23, "ger.1": 35, "fra.1": 34, "uefa.europa": 679}
GROUPS = [("nba", "nfl", "nhl", "mlb", "mex.1"), ("eng.1", "esp.1", "uefa.champions", "ita.1", "ger.1")]
REFRESH_HOURS = (9, 16)                         # CDMX: mañana y antes de los juegos de la tarde
STALE_H = 3.0                                   # precio más viejo que esto: «desactualizado»
EV_MIN, DEC_MIN = 0.02, 1.60
EV_MAX = 0.10                                   # EV > 10 % contra Pinnacle: casi siempre precio viejo o feed distinto -> «revisar», no valor
KEEP_DAYS = 10
_CAT = None


def catalog():
    global _CAT
    if _CAT is None:
        _CAT = json.load(open(CAT_PATH, encoding="utf-8"))["mercados"]
    return _CAT


# ------------------------------------------------------------------ base de datos
def _c():
    c = history._open()
    if c is None: return None
    c.execute("""CREATE TABLE IF NOT EXISTS momios_mx(
        k TEXT PRIMARY KEY, book TEXT, fixture TEXT, league TEXT, sport TEXT, home TEXT, away TEXT, start_ts INTEGER,
        market TEXT, period TEXT, selection TEXT, line REAL, player TEXT, price REAL, first_price REAL, first_ts INTEGER,
        min_price REAL, max_price REAL, n_changes INTEGER, active INTEGER, src_ts TEXT, ts INTEGER, url TEXT)""")
    c.execute("CREATE TABLE IF NOT EXISTS momios_mx_hist(k TEXT, price REAL, ts INTEGER)")
    c.execute("CREATE INDEX IF NOT EXISTS momios_mx_fx ON momios_mx(fixture)")
    c.execute("CREATE TABLE IF NOT EXISTS momios_mx_runs(ts INTEGER, book TEXT, group_name TEXT, status INTEGER, fixtures INTEGER, prices INTEGER, ms INTEGER, err TEXT)")
    return c


# ------------------------------------------------------------------ lectura de la respuesta
def _sel(mtype, oname, h1, h2):
    """Nombre de salida de OddsPapi -> selección de NRNM (home/away/draw/over/under/yes/no/1X/12/X2)."""
    o = (oname or "").strip().lower()
    if mtype in ("moneyline", "1x2", "spreads", "drawnobet"):
        return {"1": h1, "2": h2, "x": "draw"}.get(o)
    if mtype == "doublechance":
        return {"1x": "1X" if h1 == "home" else "X2", "x2": "X2" if h1 == "home" else "1X", "12": "12"}.get(o)
    if mtype == "bothteamsscore": return {"yes": "yes", "no": "no"}.get(o)
    if mtype.startswith("totals") or mtype.startswith("teamtotals") or mtype.startswith("playertotals"): return {"over": "over", "under": "under"}.get(o)
    return None


def _market_key(mtype, h1):
    if mtype == "moneyline" or mtype == "1x2": return "ml"
    if mtype == "spreads": return "spread"
    if mtype == "totals": return "total"
    if mtype.startswith("teamtotals-team"): return "team_total_" + ("home" if (mtype.endswith("1") == (h1 == "home")) else "away")
    if mtype == "bothteamsscore": return "btts"
    if mtype == "doublechance": return "dc"
    if mtype == "drawnobet": return "dnb"
    if mtype.startswith("playertotals-"): return "prop_" + mtype.split("-", 1)[1]
    return None


def _league_of(fx):
    tid = fx.get("tournamentId")
    return next((lg for lg, t in TOURNAMENTS.items() if t == tid), None)


def parse(payload, book, now=None, home_first=None):
    """Respuesta de /odds-by-tournaments -> filas estandarizadas. home_first(fx) dice si participant1 es el local
    (por omisión, sí: así lo entrega OddsPapi para EE. UU. y fútbol; se verifica después contra ESPN por nombre)."""
    now = now or time.time()
    cat = catalog(); rows = []
    for fx in payload or []:
        lg = _league_of(fx)
        if not lg: continue
        bk = ((fx.get("bookmakerOdds") or {}).get(book)) or {}
        if not bk or bk.get("bookmakerIsActive") is False: continue
        p1_home = True if home_first is None else bool(home_first(fx))
        h1, h2 = ("home", "away") if p1_home else ("away", "home")
        home = fx.get("participant1Name") if p1_home else fx.get("participant2Name")
        away = fx.get("participant2Name") if p1_home else fx.get("participant1Name")
        try: st = int(datetime.fromisoformat(fx["startTime"].replace("Z", "+00:00")).timestamp())
        except Exception: continue
        for mid, mk in (bk.get("markets") or {}).items():
            meta = cat.get(str(mid))
            if not meta: continue
            sport, mtype, period, hcap, outs = meta
            want_period = "fulltime" if sport == "futbol" else "result"     # fútbol: 90'; EE. UU. y NHL: incluye tiempo extra (como liquidan las casas)
            if period != want_period: continue
            mkey = _market_key(mtype, h1)
            if not mkey: continue
            for oid, oc in (mk.get("outcomes") or {}).items():
                sel = _sel(mtype, outs.get(str(oid)), h1, h2)
                if not sel: continue
                for pid, pl in ((oc or {}).get("players") or {}).items():
                    price = pl.get("price")
                    if not price or price <= 1.0: continue
                    player = pl.get("playerName") if mtype.startswith("playertotals") else None
                    if mtype.startswith("playertotals") and not player: continue
                    line = None
                    if mtype == "spreads" and hcap is not None:
                        line = float(hcap) if sel == h1 else -float(hcap)       # handicap del catálogo = del participante 1 -> línea de ESE lado
                    elif mtype.startswith(("totals", "teamtotals", "playertotals")) and hcap is not None:
                        line = float(hcap)
                    active = bool(pl.get("active", True)) and mk.get("marketActive", True) is not False and not bk.get("suspended")
                    rows.append(dict(sportsbook=NAMES.get(book, book), book=book, provider="oddspapi", sport=sport, league=lg, fixture=fx["fixtureId"],
                                     home_team=home, away_team=away, player=player, start_ts=st, market=mkey, period=("90 min" if want_period == "fulltime" else "partido (incl. tiempo extra)"),
                                     selection=sel, line=line, decimal_odds=float(price), american_odds=pl.get("priceAmerican"),
                                     status="activo" if active else "suspendido", source_timestamp=pl.get("changedAt"), collected_at=int(now),
                                     source_url=bk.get("fixturePath")))
    return rows


def key_of(r):
    return "|".join(str(x) for x in (r["book"], r["fixture"], r["market"], r["period"], r["selection"], r["line"], r.get("player") or ""))


def save(rows, now=None):
    """Guarda la foto sin borrar lo válido: si el precio cambia se anota en el historial (movimiento de línea)."""
    now = int(now or time.time()); n_new = n_chg = 0
    with history._lock:
        c = _c()
        if c is None: return 0, 0
        for r in rows:
            k = key_of(r)
            old = c.execute("SELECT price, min_price, max_price, n_changes FROM momios_mx WHERE k=?", (k,)).fetchone()
            if old is None:
                c.execute("INSERT INTO momios_mx VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                          (k, r["book"], r["fixture"], r["league"], r["sport"], r["home_team"], r["away_team"], r["start_ts"], r["market"], r["period"],
                           r["selection"], r["line"], r.get("player"), r["decimal_odds"], r["decimal_odds"], now, r["decimal_odds"], r["decimal_odds"], 0,
                           1 if r["status"] == "activo" else 0, r.get("source_timestamp"), now, r.get("source_url")))
                c.execute("INSERT INTO momios_mx_hist VALUES(?,?,?)", (k, r["decimal_odds"], now)); n_new += 1
            else:
                p0, mn, mx, nc = old
                ch = abs((p0 or 0) - r["decimal_odds"]) > 1e-9
                c.execute("UPDATE momios_mx SET price=?, min_price=?, max_price=?, n_changes=?, active=?, src_ts=?, ts=?, url=? WHERE k=?",
                          (r["decimal_odds"], min(mn, r["decimal_odds"]), max(mx, r["decimal_odds"]), nc + (1 if ch else 0),
                           1 if r["status"] == "activo" else 0, r.get("source_timestamp"), now, r.get("source_url"), k))
                if ch: c.execute("INSERT INTO momios_mx_hist VALUES(?,?,?)", (k, r["decimal_odds"], now)); n_chg += 1
        cut = now - KEEP_DAYS * 86400
        c.execute("DELETE FROM momios_mx_hist WHERE k IN (SELECT k FROM momios_mx WHERE start_ts < ?)", (cut,))
        c.execute("DELETE FROM momios_mx WHERE start_ts < ?", (cut,))
        c.commit()
    return n_new, n_chg


def _log_run(book, group, status, fixtures, prices, ms, err=None, now=None):
    with history._lock:
        c = _c()
        if c is None: return
        c.execute("INSERT INTO momios_mx_runs VALUES(?,?,?,?,?,?,?,?)", (int(now or time.time()), book, group, status, fixtures, prices, ms, err))
        c.execute("DELETE FROM momios_mx_runs WHERE ts < ?", (int(time.time()) - 30 * 86400,))
        c.commit()


def _due(now):
    """¿Toca revisión? Una por cada hora de REFRESH_HOURS ya pasada hoy (CDMX), sin repetir."""
    d = datetime.fromtimestamp(now, CDMX)
    slots = [h for h in REFRESH_HOURS if d.hour >= h]
    if not slots: return None
    slot = f"{d:%Y-%m-%d}@{slots[-1]}"
    return None if MC._cache_get("momios_mx_slot", 86400 * 2) == slot else slot


def refresh(now=None, force=False):
    """Revisión: por cada grupo de torneos, 1 consulta de Winpot y 1 de Pinnacle (si alcanza el tope diario/mensual)."""
    now = now or time.time()
    if not MC.key(): return dict(estado="SIN LLAVE")
    slot = _due(now)
    if not slot and not force: return dict(estado="al día")
    MC._cache_put("momios_mx_slot", slot or "manual")
    out = dict(estado="ok", consultas=0, filas=0, nuevos=0, cambios=0, errores=[])
    first = slot is None or slot.endswith(f"@{REFRESH_HOURS[0]}")
    for gi, grp in enumerate(GROUPS):
        if gi > 0 and not first: continue          # fútbol europeo: una vez al día (la mañana); EE. UU. + Liga MX: mañana y tarde
        ids = ",".join(str(TOURNAMENTS[g]) for g in grp)
        for book in BOOKS:
            if not MC._can_spend(now):
                out["errores"].append("tope de consultas alcanzado"); return out
            t = time.time()
            payload = MC._get("/odds-by-tournaments", dict(tournamentIds=ids, bookmaker=book, verbosity=3), now)
            ms = int((time.time() - t) * 1000); out["consultas"] += 1
            if payload is None:
                _log_run(book, f"g{gi}", 0, 0, 0, ms, "sin respuesta / error HTTP", now); out["errores"].append(f"{book} g{gi}"); continue
            rows = parse(payload if isinstance(payload, list) else [], book, now)
            nn, nc = save(rows, now)
            _log_run(book, f"g{gi}", 1, len(payload) if isinstance(payload, list) else 0, len(rows), ms, None, now)
            out["filas"] += len(rows); out["nuevos"] += nn; out["cambios"] += nc
    return out


# ------------------------------------------------------------------ comparador
def _am(d):
    if not d or d <= 1: return None
    return round((d - 1) * 100) if d >= 2 else round(-100 / (d - 1))


def fair_pair(p_a, p_b):
    """Probabilidades sin margen de un mercado de 2 salidas (multiplicativo)."""
    if not p_a or not p_b: return None
    a, b = 1 / p_a, 1 / p_b; s = a + b
    return a / s, b / s


OPP = {"home": "away", "away": "home", "over": "under", "under": "over", "yes": "no", "no": "yes"}


def compare(now=None, book="winpot.mx"):
    """Para cada precio de `book`: pareja EXACTA en Pinnacle (mismo partido, mercado, periodo, línea, selección y jugador) y su
    contraparte (lado opuesto, misma línea) para quitar el margen. Mercados de 3 salidas (1X2): margen quitado con las 3."""
    now = now or time.time()
    with history._lock:
        c = _c()
        if c is None: return []
        rows = c.execute("SELECT k, book, fixture, league, sport, home, away, start_ts, market, period, selection, line, player, price, first_price, "
                         "min_price, max_price, n_changes, active, ts, url FROM momios_mx WHERE start_ts > ?", (int(now),)).fetchall()
    cols = ["k", "book", "fixture", "league", "sport", "home", "away", "start_ts", "market", "period", "selection", "line", "player", "price",
            "first_price", "min_price", "max_price", "n_changes", "active", "ts", "url"]
    R = [dict(zip(cols, r)) for r in rows]
    pin = {(r["fixture"], r["market"], r["period"], r["selection"], r["line"], r["player"]): r for r in R if r["book"] == "pinnacle"}
    pin3 = {}
    for r in R:
        if r["book"] == "pinnacle" and r["market"] == "ml": pin3.setdefault((r["fixture"], r["period"], r["player"]), {})[r["selection"]] = r
    out = []
    for r in R:
        if r["book"] != book: continue
        p = pin.get((r["fixture"], r["market"], r["period"], r["selection"], r["line"], r["player"]))
        fair = None; why = None
        if p is None:
            why = "Pinnacle no ofrece exactamente este mercado y línea: no se compara"
        else:
            if r["market"] == "ml" and "draw" in pin3.get((r["fixture"], r["period"], r["player"]), {}):
                s3 = pin3[(r["fixture"], r["period"], r["player"])]
                if all(x in s3 for x in ("home", "away", "draw")):
                    t = sum(1 / s3[x]["price"] for x in ("home", "away", "draw")); fair = (1 / s3[r["selection"]]["price"]) / t
            else:
                oline = -r["line"] if (r["market"] == "spread" and r["line"] is not None) else r["line"]
                o = pin.get((r["fixture"], r["market"], r["period"], OPP.get(r["selection"]), oline, r["player"]))
                if o: fair = fair_pair(p["price"], o["price"])[0]
                else: why = "falta el lado contrario en Pinnacle: no se puede quitar el margen"
        age_h = (now - r["ts"]) / 3600
        pin_age_h = (now - p["ts"]) / 3600 if p else None
        ev = (fair * r["price"] - 1) if fair else None
        stale = age_h > STALE_H or (pin_age_h is not None and pin_age_h > STALE_H)
        out.append(dict(fixture=r["fixture"], league=r["league"], sport=r["sport"], home=r["home"], away=r["away"], start_ts=r["start_ts"],
                        market=r["market"], period=r["period"], selection=r["selection"], line=r["line"], player=r["player"],
                        book=NAMES.get(book, book), price=r["price"], american=_am(r["price"]), implied=round(1 / r["price"], 4),
                        pinnacle=p["price"] if p else None, fair_p=round(fair, 4) if fair else None, fair_odds=round(1 / fair, 3) if fair else None,
                        ev=round(ev * 100, 2) if ev is not None else None, min_ok=round(max(DEC_MIN, (1 + EV_MIN) / fair), 3) if fair else None,
                        opening=r["first_price"], low=r["min_price"], high=r["max_price"], changes=r["n_changes"], active=bool(r["active"]),
                        age_min=round(age_h * 60), stale=stale, url=r["url"], why=why,
                        revisar=bool(ev is not None and ev > EV_MAX),
                        valor=bool(ev is not None and EV_MIN <= ev <= EV_MAX and r["price"] >= DEC_MIN and r["active"] and not stale)))
    out.sort(key=lambda x: (x["start_ts"], x["fixture"], -(x["ev"] if x["ev"] is not None else -99)))
    # movimiento observado (sólo de lo que se destaca, para no inflar la página): [ts, momio] de Winpot y de Pinnacle
    want = [x for x in out if x["valor"] or x["revisar"]]
    if want:
        kmap = {}
        for r in R:
            kmap[(r["book"], r["fixture"], r["market"], r["period"], r["selection"], r["line"], r["player"])] = r["k"]
        with history._lock:
            c = _c()
            for x in want:
                for bk, fld in ((book, "hist"), ("pinnacle", "hist_pin")):
                    k = kmap.get((bk, x["fixture"], x["market"], x["period"], x["selection"], x["line"], x["player"]))
                    x[fld] = [list(t) for t in c.execute("SELECT ts, price FROM momios_mx_hist WHERE k=? ORDER BY ts DESC LIMIT 24", (k,)).fetchall()][::-1] if k else []
    return out


def health(now=None):
    """Estado real por casa (para «Fuentes»): última consulta, último éxito, último error, partidos y precios, consumo."""
    now = now or time.time()
    with history._lock:
        c = _c()
        runs = c.execute("SELECT ts, book, group_name, status, fixtures, prices, ms, err FROM momios_mx_runs ORDER BY ts DESC LIMIT 200").fetchall() if c else []
        cnt = dict(c.execute("SELECT book, COUNT(*) FROM momios_mx WHERE start_ts > ? GROUP BY book", (int(now),)).fetchall()) if c else {}
        fx = dict(c.execute("SELECT book, COUNT(DISTINCT fixture) FROM momios_mx WHERE start_ts > ? GROUP BY book", (int(now),)).fetchall()) if c else {}
    b = MC.budget(now)
    def one(book):
        rs = [r for r in runs if r[1] == book]
        ok = [r for r in rs if r[3] == 1]; bad = [r for r in rs if r[3] != 1]
        last_ok = ok[0][0] if ok else None
        if not MC.key(): st = "SIN LLAVE"
        elif not rs: st = "SIN DATOS"
        elif last_ok and now - last_ok > 30 * 3600: st = "DESACTUALIZADO"
        elif rs[0][3] != 1: st = "ERROR DE INTEGRACIÓN" if not ok else "PARCIAL"
        elif not cnt.get(book): st = "SIN DATOS"
        else: st = "ACTIVO"
        return dict(casa=NAMES.get(book, book), slug=book, estado=st, ultima_consulta=rs[0][0] if rs else None, ultimo_exito=last_ok,
                    ultimo_error=(bad[0][7], bad[0][0]) if bad else None, partidos=fx.get(book, 0), precios=cnt.get(book, 0),
                    ms=rs[0][6] if rs else None, disponibilidad=round(len(ok) / len(rs) * 100) if rs else None)
    casas = [one(bk) for bk in BOOKS]
    casas.append(dict(casa="Caliente", slug="caliente", estado="ACCESO RESTRINGIDO", nota="OddsPapi devuelve 403 RESTRICTED_ACCESS en el plan gratis (sondeo del 25-dic-2026)."))
    return dict(casas=casas, consumo=dict(dia=b["day"], mes=b["month"], tope_dia=MC.MAX_DAY, tope_mes=MC.MAX_MONTH, plan_mes=250),
                proxima=[f"{h}:00 CDMX" for h in REFRESH_HOURS])


def board(now=None):
    now = now or time.time()
    rows = [r for r in compare(now) if r["fair_p"] is not None or r["market"] in ("ml", "btts", "dc", "dnb")]   # publica lo comparable (pareja exacta)
    games = {}
    for r in rows:
        g = games.setdefault(r["fixture"], dict(fixture=r["fixture"], league=r["league"], sport=r["sport"], home=r["home"], away=r["away"],
                                                start_ts=r["start_ts"], url=r["url"], precios=[]))
        g["precios"].append(r)
    gl = sorted(games.values(), key=lambda g: g["start_ts"])
    return dict(activo=bool(MC.key()), juegos=gl, n_precios=len(rows), n_comparables=sum(1 for r in rows if r["fair_p"] is not None), n_valor=sum(1 for r in rows if r["valor"]),
                n_revisar=sum(1 for r in rows if r["revisar"]),
                salud=health(now), ts=int(now),
                aviso="Winpot vía OddsPapi (agregador). OddsPapi indica que su feed es copia del de Lottoland: confirma el momio en winpot.mx antes de apostar. "
                      "EV contra Pinnacle sin margen, sólo con la pareja exacta (mercado, línea, periodo y selección).")
