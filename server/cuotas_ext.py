"""Proveedores de cuotas con llave (planes gratis): The Odds API, TheRundown, PropLine, BetStack, Betting Data API, SportWizzard y OddsLink.

Cada uno se prende SOLO si existe su secreto en GitHub Actions (`env` en PROV).
Todo pasa a un esquema común (tabla ext_odds): proveedor, liga, partido de ESPN, casa, mercado, lado, línea, momio decimal, hora.
Sólo se guarda un precio cuando cambió (historial propio sin duplicados). Cada proveedor tiene tope diario y mensual propio,
por debajo de su plan gratis; si se acerca al límite se apaga hasta el día/mes siguiente. Un 429 por ir muy rápido espera lo que pida el
proveedor (Retry-After); un 429 por cupo agotado hace pausa larga. El saldo que manda el proveedor (`x-requests-remaining`) caduca: al
cambiar de mes, o tras 24 h sin noticias, se permite UNA consulta para volver a preguntarlo (antes se quedaba apagado para siempre).
Nada se inventa: si la respuesta no trae un dato, no hay dato; si el formato no se reconoce, se registra como error."""
import json, os, time
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo
import httpx
from . import history

CDMX = ZoneInfo("America/Mexico_City")
LEAGUES = ("nba", "nfl", "nhl", "mlb")

PROV = {
    "theoddsapi": dict(name="The Odds API", env="THE_ODDS_API_KEY", host="api.the-odds-api.com",
                       every_h=12, max_day=12, max_month=420, free_month=500, unit="créditos", cost=3),
    "therundown": dict(name="TheRundown", env="RUNDOWN_API_KEY", host="therundown.io",
                       every_h=3, max_day=40, max_month=1000, free_month=None, unit="consultas"),
    "propline": dict(name="PropLine", env="PROPLINE_API_KEY", host="api.prop-line.com",
                     every_h=1, max_day=600, max_month=15000, free_month=None, unit="consultas"),
    "betstack": dict(name="BetStack", env="BETSTACK_API_KEY", host="api.betstack.dev",
                     every_h=0, max_day=150, max_month=4000, free_month=None, unit="consultas"),
    "bettingdata": dict(name="Betting Data API", env="BETTINGDATA_API_KEY", host="api.bettingdataapi.com",
                        every_h=6, max_day=20, max_month=600, free_month=750, unit="consultas"),
    "sportwizzard": dict(name="SportWizzard", env="SPORTWIZZARD_API_KEY", host="api.sportwizzard.com",
                         every_h=3, max_day=40, max_month=1000, free_month=None, unit="consultas"),
    # OddsLink (gratis 1,000 consultas/mes, sin tarjeta, corte duro sin cobros extra): 1 consulta = todas las casas de una liga, con Pinnacle
    "oddslink": dict(name="OddsLink", env="ODDSLINK_API_KEY", host="oddslink.app",
                     every_h=3, max_day=30, max_month=900, free_month=1000, unit="consultas"),
    # SportsGameOdds (gratis 2,500 «objetos»/mes = partidos devueltos, no consultas): props de NBA en FanDuel, DraftKings, BetMGM y Caesars
    "sportsgameodds": dict(name="SportsGameOdds", env="SPORTSGAMEODDS_API_KEY", host="api.sportsgameodds.com",
                           every_h=4, max_day=75, max_month=2300, free_month=2500, unit="partidos"),
}
# sólo las estadísticas que su documentación pública nombra; las demás se descartan hasta verlas en una respuesta real
SGO_STAT = {"points": "pts", "rebounds": "reb", "assists": "ast", "steals": "stl"}
SGO_LIMITE = 12             # partidos por consulta (cada partido devuelto cuenta como 1 objeto)
OL_SPORT = {"nba": "nba", "nfl": "nfl", "nhl": "nhl", "mlb": "mlb"}
RESERVA = 20                # consultas/créditos que nunca se tocan (para otras pruebas del dueño de la llave)
SALDO_H = 24                # el saldo oficial sirve 24 h; después se vuelve a preguntar
PAUSA_CUPO_H, PAUSA_RITMO_S = 6, 120
ESPERA_REINTENTO = 1.5
TOA_SPORT = {"nba": "basketball_nba", "nfl": "americanfootball_nfl", "nhl": "icehockey_nhl", "mlb": "baseball_mlb"}
# 10 casas = cuesta como 1 región (3 mercados -> 3 créditos por deporte)
TOA_BOOKS = "pinnacle,draftkings,fanduel,betmgm,williamhill_us,betrivers,espnbet,bovada,betonlineag,lowvig"
RD_SPORT = {"nfl": 2, "mlb": 3, "nba": 4, "nhl": 6}
# PropLine (gratis 1,000 consultas/día): props de NBA/NHL por casa + periodos y totales por equipo; trae el id de ESPN de cada evento
PL_SPORT = {"nba": "basketball_nba", "nhl": "hockey_nhl"}
PL_PERIODS = {"nba": ["q1", "q2", "q3", "q4", "h1", "h2"], "nhl": ["p1", "p2", "p3"]}
PL_PROPS = {
    "nba": {"player_points": ("pts", "ou"), "player_rebounds": ("reb", "ou"), "player_assists": ("ast", "ou"), "player_threes": ("fg3", "ou"),
            "player_steals": ("stl", "ou"), "player_blocks": ("blk", "ou"), "player_turnovers": ("tov", "ou"),
            "player_points_rebounds": ("pr", "ou"), "player_points_assists": ("pa", "ou"), "player_rebounds_assists": ("ar", "ou"),
            "player_points_rebounds_assists": ("pra", "ou"),
            # intentos: se guardan si PropLine los publica con estos nombres (formato The Odds API); si no, no llega nada
            "player_threes_attempts": ("fg3a", "ou"), "player_field_goals_attempts": ("fga", "ou"),
            "player_double_double": ("dd", "yes"), "player_triple_double": ("td3", "yes")},
    "nhl": {"player_goals": ("goals", "yes"), "player_goals_2plus": ("goals2", "yes"), "player_goals_3plus": ("goals3", "yes"),
            "player_shots_on_goal": ("shots", "ou"), "player_points_1plus": ("pts", "yes"), "player_points_2plus": ("pts", "yes2"),
            "player_points_3plus": ("pts", "yes3"), "player_assists": ("ast", "ou"), "player_power_play_points": ("ppp", "ou"),
            "goalie_saves": ("saves", "ou"), "player_blocked_shots": ("blk_shots", "ou")},
}
YES_LINE = {"yes": 0.5, "yes2": 1.5, "yes3": 2.5}


def _price_dec(p):
    try: p = float(p)
    except Exception: return None
    if p >= 100 or p <= -100: return _am_dec(p)
    return p if p > 1 else None


def _dec_am(d):
    if not d or d <= 1: return None
    return round((d - 1) * 100) if d >= 2 else round(-100 / (d - 1))


def parse_propline_lines(payload, period=None):
    """PropLine /odds (formato tipo The Odds API) -> {id_evento: [filas]}; totales con `team` = total por equipo."""
    out = {}
    for ev in payload or []:
        if not isinstance(ev, dict): continue
        h, a = ev.get("home_team"), ev.get("away_team")
        rows = []
        for bk in ev.get("bookmakers") or []:
            book = norm_book(bk.get("key"))
            for mk in bk.get("markets") or []:
                base = {"h2h": "ml", "spreads": "spread", "totals": "total", "team_totals": "total"}.get(mk.get("key"))
                if not base: continue
                team = mk.get("team")
                m = base if not team else ("tt_home" if team == h else "tt_away" if team == a else None)
                if not m: continue
                for o in mk.get("outcomes") or []:
                    d = _price_dec(o.get("price")); nm = o.get("name")
                    if not d: continue
                    if m in ("total", "tt_home", "tt_away"): side = {"over": "over", "under": "under"}.get(str(nm).lower())
                    else: side = "home" if nm == h else "away" if nm == a else ("draw" if str(nm).lower() == "draw" else None)
                    line = o.get("point")
                    if not side or (m != "ml" and line is None): continue
                    rows.append(dict(book=book, market=(f"{period}:{m}" if period else m), side=side, line=line if m != "ml" else None, price=round(d, 3)))
        out[str(ev.get("id"))] = rows
    return out


def parse_propline_props(payload, league):
    """PropLine /events/{id}/odds con mercados de jugador -> [dict(book, player, key, side, line, price americano)]."""
    mp = PL_PROPS.get(league, {})
    rows = []
    for bk in (payload or {}).get("bookmakers") or []:
        book = norm_book(bk.get("key"))
        for mk in bk.get("markets") or []:
            k = str(mk.get("key") or "")
            base = k[:-len("_alternate")] if k.endswith("_alternate") else k
            if base not in mp: continue
            key, kind = mp[base]
            for o in mk.get("outcomes") or []:
                player = o.get("description"); nm = str(o.get("name") or "").lower()
                pr = o.get("price")
                try: pr = float(pr)
                except Exception: continue
                am = int(pr) if (pr >= 100 or pr <= -100) else _dec_am(pr)
                if not player or am is None: continue
                if kind.startswith("yes"):
                    if nm not in ("yes", "over"): continue
                    side, line = "over", YES_LINE[kind]
                else:
                    side = {"over": "over", "under": "under"}.get(nm); line = o.get("point")
                    if not side or line is None: continue
                rows.append(dict(book=book, player=player, aid=None, key=key, side=side, line=float(line), price=am))
    return rows


async def run_propline(now=None, getter=None):
    pid = "propline"; now = now or time.time(); k = key(pid)
    if not k or not _due(pid, now): return 0
    _meta(f"{pid}:last_run", int(now))
    from . import nbanhl
    base = "https://api.prop-line.com/v1/sports"; hd = {"X-API-Key": k}
    n = 0
    for lg, sk in PL_SPORT.items():
        games = {str(g["id"]): g for g in await _games(lg)}
        if not games: continue
        evs = _http(pid, f"{base}/{sk}/events", headers=hd, now=now, getter=getter)
        idmap = {str(e.get("id")): str(e.get("espn_event_id")) for e in evs or [] if isinstance(e, dict) and str(e.get("espn_event_id")) in games}
        # respaldo: si PropLine no trae el id de ESPN, se empareja por equipos y hora (±3 h)
        try:
            from .market import match_event
            from . import data
            pend = [dict(id=str(e.get("id")), home=e.get("home_team"), away=e.get("away_team"), start=_iso(e.get("commence_time")))
                    for e in evs or [] if isinstance(e, dict) and str(e.get("id")) not in idmap and e.get("home_team") and e.get("away_team")]
            for gid, g in games.items():
                if gid in idmap.values() or not pend: continue
                ev, flip = match_event(pend, g["home"]["name"], g["away"]["name"], data.parse_dt(g.get("date")))
                if ev and not flip: idmap[ev["id"]] = gid
        except Exception:
            pass
        _meta(f"{pid}:{lg}:matched", dict(events=len(evs or []), games=len(games), matched=len(idmap)))
        if not idmap: continue
        ins, vistos = [], []
        mk_props = ",".join(PL_PROPS[lg])
        for per in [None] + PL_PERIODS[lg]:
            # partido completo: líneas Y props de TODOS los partidos en una sola consulta (recomendación de PropLine)
            params = dict(markets="h2h,spreads,totals" + ("" if per else "," + mk_props))
            if per: params["period"] = per
            pl = _http(pid, f"{base}/{sk}/odds", params, headers=hd, now=now, getter=getter)
            for plid, rows in parse_propline_lines(pl, per).items():
                eid = idmap.get(plid)
                if not eid: continue
                _seed(pid, lg, eid)
                for r in main_lines(rows, pin_lines(lg, eid)):
                    kk = (pid, lg, eid, r["book"], r["market"], r["side"], r["line"])
                    val = r["price"]
                    vistos.append((lg, eid, r["book"], r["market"], r["side"], r["line"]))
                    if _last.get(kk) == val: continue
                    _last[kk] = val
                    ins.append((pid, lg, eid, r["book"], r["market"], r["side"], r["line"], r["price"], int(now)))
            if not per:
                for ev in pl or []:
                    eid = idmap.get(str((ev or {}).get("id")))
                    if eid: n += nbanhl.store(lg, eid, "propline", main_prop_lines(parse_propline_props(ev, lg), nbanhl.pin_prop_lines(lg, eid)), now)
        if ins or vistos:
            with history._lock:
                c = _c(); c.executemany("INSERT INTO ext_odds VALUES(?,?,?,?,?,?,?,?,?)", ins); history.mark_seen(c, pid, vistos, now); c.commit()
            n += len(ins)
    return n


# BetStack (gratis): 1 consulta por minuto -> UNA por corrida del build, rotando liga x casa (ciclo completo ~2 h)
BS_LEAGUE = {"nba": "basketball_nba", "nfl": "americanfootball_nfl", "nhl": "icehockey_nhl", "mlb": "baseball_mlb"}
BS_BOOKS = ("betstack", "draftkings", "fanduel")
# Betting Data API (gratis): 25 consultas/día, sólo ganador de NFL/NBA/MLB en casas grandes de EE. UU.; formato tipo The Odds API
BD_SPORT = {"nba": "basketball_nba", "nfl": "americanfootball_nfl", "mlb": "baseball_mlb"}
SW_LEAGUE = {"nba": "NBA", "nfl": "NFL", "nhl": "NHL", "mlb": "MLB"}
# nombres de casa -> id normalizado (para cruzar con Action Network / Pinnacle)
BOOK_NORM = {"williamhill_us": "caesars", "caesars": "caesars", "draftkings": "draftkings", "fanduel": "fanduel", "betmgm": "betmgm",
             "betrivers": "betrivers", "pinnacle": "pinnacle", "espnbet": "espnbet", "bovada": "bovada", "betonlineag": "betonline",
             "betonline": "betonline", "lowvig": "lowvig", "bet365": "bet365", "fanatics": "fanatics"}
AN_OF = {"draftkings": "an68", "fanduel": "an69", "betmgm": "an75", "caesars": "an123", "betrivers": "an71", "bet365": "an79",
         "fanatics": "an2988", "pinnacle": "pin"}


def key(pid):
    return (os.environ.get(PROV[pid]["env"]) or "").strip()


def norm_book(name):
    s = "".join(ch for ch in str(name or "").lower() if ch.isalnum() or ch == "_")
    return BOOK_NORM.get(s, s)


# ------------------------------------------------------------------ base de datos
def _c():
    c = history._open()
    if c is None: return None
    c.execute("""CREATE TABLE IF NOT EXISTS ext_odds(provider TEXT, league TEXT, eid TEXT, book TEXT, market TEXT, side TEXT,
                 line REAL, price REAL, ts INTEGER)""")
    c.execute("CREATE INDEX IF NOT EXISTS ix_ext ON ext_odds(league, eid, market)")
    c.execute("CREATE TABLE IF NOT EXISTS ext_calls(provider TEXT, day TEXT, n INTEGER, PRIMARY KEY(provider, day))")
    c.execute("CREATE TABLE IF NOT EXISTS ext_meta(k TEXT PRIMARY KEY, v TEXT)")
    return c


def _meta(k, v=None):
    with history._lock:
        c = _c()
        if c is None: return None
        if v is None:
            r = c.execute("SELECT v FROM ext_meta WHERE k=?", (k,)).fetchone()
            return json.loads(r[0]) if r else None
        c.execute("INSERT OR REPLACE INTO ext_meta VALUES(?,?)", (k, json.dumps(v))); c.commit()


def usage(pid, now=None):
    d = datetime.fromtimestamp(now or time.time(), CDMX)
    with history._lock:
        c = _c()
        if c is None: return dict(day=0, month=0)
        day = (c.execute("SELECT n FROM ext_calls WHERE provider=? AND day=?", (pid, d.strftime("%Y-%m-%d"))).fetchone() or [0])[0]
        month = c.execute("SELECT COALESCE(SUM(n),0) FROM ext_calls WHERE provider=? AND day LIKE ?", (pid, d.strftime("%Y-%m") + "%")).fetchone()[0]
    return dict(day=day, month=month)


def _spend(pid, n=1, now=None):
    d = datetime.fromtimestamp(now or time.time(), CDMX).strftime("%Y-%m-%d")
    with history._lock:
        c = _c()
        c.execute("INSERT INTO ext_calls VALUES(?,?,?) ON CONFLICT(provider, day) DO UPDATE SET n = n + excluded.n", (pid, d, n)); c.commit()


def saldo(pid, now=None):
    """Saldo oficial (lo que dijo el proveedor) si sigue vigente; None si no lo publica o ya caducó (cambio de mes UTC o > 24 h)."""
    now = now or time.time()
    rem = _meta(f"{pid}:remaining")
    if rem is None: return None
    ts = _meta(f"{pid}:remaining_ts") or _meta(f"{pid}:last_run") or now
    mes = lambda t: datetime.fromtimestamp(t, timezone.utc).strftime("%Y-%m")
    return None if (mes(ts) != mes(now) or now - ts > SALDO_H * 3600) else rem


def sin_creditos(pid, now=None):
    """True si el último saldo publicado por el proveedor (de este mes) ya no alcanza para otra consulta sin tocar la reserva."""
    now = now or time.time()
    rem = _meta(f"{pid}:remaining")
    if rem is None or rem >= PROV[pid].get("cost", 1) + RESERVA: return False
    ts = _meta(f"{pid}:remaining_ts") or _meta(f"{pid}:last_run") or now
    mes = lambda t: datetime.fromtimestamp(t, timezone.utc).strftime("%Y-%m")
    return mes(ts) == mes(now)


def can_spend(pid, cost=1, now=None):
    now = now or time.time()
    p, u = PROV[pid], usage(pid, now)
    if (_meta(f"{pid}:blocked_until") or 0) > now: return False
    rem = saldo(pid, now)
    if rem is not None and rem < cost + RESERVA: return False       # el proveedor dice que queda poco: no se arriesga
    return u["day"] + cost <= p["max_day"] and u["month"] + cost <= p["max_month"]


def _retry_after(hd, tope=6 * 3600):
    try: return max(1, min(int(float(hd.get("retry-after"))), tope))
    except (TypeError, ValueError): return None


def _es_cupo(r):
    """¿El 429/403 dice que se acabó el cupo (y no que se fue muy rápido)? Se lee el código del error, no se adivina."""
    try: t = str(getattr(r, "text", "") or "")[:600].upper()
    except Exception: t = ""
    return any(x in t for x in ("ALLOWANCE_SPENT", "OUT_OF_USAGE", "QUOTA", "MONTHLY", "DAILY LIMIT", "USAGE CREDITS"))


def _http(pid, url, params=None, headers=None, cost=1, now=None, getter=None):
    """GET con presupuesto. Devuelve JSON o None. Registra el resultado en el panel de proveedores."""
    from .cache import host_event
    host = PROV[pid]["host"]
    if not can_spend(pid, cost, now): return None
    _spend(pid, cost, now)
    t0 = now or time.time()
    r = None
    for intento in (0, 1):                                    # un solo reintento, sólo si el servidor falló (no cuenta doble en su plan)
        try:
            r = (getter or httpx.get)(url, params=params or {}, headers=headers or {}, timeout=20)
        except Exception as e:
            if intento or not isinstance(e, (httpx.TimeoutException, httpx.TransportError)):
                host_event(host, False, type(e).__name__); return None
            time.sleep(ESPERA_REINTENTO); continue
        if r.status_code in (500, 502, 503, 504) and not intento:
            time.sleep(ESPERA_REINTENTO); continue
        break
    hd = {k.lower(): v for k, v in (getattr(r, "headers", None) or {}).items()}
    for campo, dest in (("x-requests-remaining", "remaining"), ("x-requests-used", "used")):
        if campo in hd:
            try: _meta(f"{pid}:{dest}", float(hd[campo])); _meta(f"{pid}:{dest}_ts", int(t0))
            except Exception: pass
    if r.status_code == 429 or (r.status_code in (402, 403) and _es_cupo(r)):
        ra = _retry_after(hd)
        cupo = _es_cupo(r) or (ra or 0) > 600 or (ra is None and r.status_code == 429)
        espera = (ra or PAUSA_CUPO_H * 3600) if cupo else ra
        _meta(f"{pid}:blocked_until", int(t0 + max(espera, PAUSA_RITMO_S)))
        _meta(f"{pid}:blocked_why", "cupo" if cupo else "ritmo")
        host_event(host, False, f"HTTP {r.status_code} ({'cupo agotado' if cupo else 'muy rápido'})"); return None
    if r.status_code in (401, 403):
        host_event(host, False, f"HTTP {r.status_code} (llave rechazada)"); return None
    if r.status_code != 200:
        host_event(host, False, f"HTTP {r.status_code}"); return None
    try:
        data = r.json()
    except Exception:
        host_event(host, False, "respuesta no es JSON"); return None
    host_event(host, True)
    try: _meta(f"{pid}:shape", _shape(data))
    except Exception: pass
    return data


def _shape(x, depth=0):
    """Estructura de una respuesta (tipos y nombres de campos, sin valores) para diagnosticar formatos nuevos."""
    if depth > 3: return "…"
    if isinstance(x, dict): return {k: _shape(v, depth + 1) for k, v in list(x.items())[:14]}
    if isinstance(x, list): return [_shape(x[0], depth + 1), f"n={len(x)}"] if x else []
    return type(x).__name__


# ------------------------------------------------------------------ interpretación (cada proveedor -> filas comunes)
def _iso(s):
    try: return datetime.fromisoformat(str(s).replace("Z", "+00:00"))
    except Exception: return None


def _am_dec(a):
    try: a = float(a)
    except Exception: return None
    if a >= 100: return round(1 + a / 100, 4)
    if a <= -100: return round(1 + 100 / -a, 4)
    return None


def parse_toa(payload):
    """The Odds API v4 (oddsFormat=decimal) -> [(evento, filas)]. evento = dict(home, away, start)."""
    out = []
    for ev in payload or []:
        if not isinstance(ev, dict): continue
        h, a = ev.get("home_team"), ev.get("away_team")
        st = _iso(ev.get("commence_time"))
        if not (h and a and st): continue
        rows = []
        for bk in ev.get("bookmakers") or []:
            book = norm_book(bk.get("key"))
            for mk in bk.get("markets") or []:
                m = {"h2h": "ml", "spreads": "spread", "totals": "total"}.get(mk.get("key"))
                if not m: continue
                for o in mk.get("outcomes") or []:
                    nm, price = o.get("name"), o.get("price")
                    if not isinstance(price, (int, float)) or price <= 1: continue
                    if m == "total":
                        side = {"over": "over", "under": "under"}.get(str(nm).lower())
                    else:
                        side = "home" if nm == h else "away" if nm == a else ("draw" if str(nm).lower() == "draw" else None)
                    if not side: continue
                    line = o.get("point") if m != "ml" else None
                    if m != "ml" and line is None: continue
                    rows.append(dict(book=book, market=m, side=side, line=line, price=float(price)))
        out.append((dict(home=h, away=a, start=st), rows))
    return out


def parse_rundown(payload, affiliates):
    """TheRundown v2 /sports/{id}/events/{fecha} -> [(evento, filas)]. affiliates = {id: nombre}. Momios americanos."""
    out = []
    for ev in (payload or {}).get("events") or []:
        teams = ev.get("teams") or []
        th = next((t for t in teams if t.get("is_home")), None); ta = next((t for t in teams if t.get("is_away")), None)
        st = _iso(ev.get("event_date"))
        if not (th and ta and st): continue
        hn = " ".join(x for x in (th.get("name"), th.get("mascot")) if x); an = " ".join(x for x in (ta.get("name"), ta.get("mascot")) if x)
        rows = []
        for mk in ev.get("markets") or []:
            if mk.get("period_id") not in (None, 0): continue
            m = {"moneyline": "ml", "handicap": "spread", "spread": "spread", "totals": "total", "total": "total"}.get(str(mk.get("name")).lower())
            if not m: continue
            for pt in mk.get("participants") or []:
                pn = str(pt.get("name") or "")
                if m == "total":
                    side = {"over": "over", "under": "under"}.get(pn.lower())
                else:
                    pid = pt.get("id")
                    side = ("home" if pid == th.get("team_id") else "away" if pid == ta.get("team_id") else
                            "home" if pn and pn in hn else "away" if pn and pn in an else None)
                if not side: continue
                for ln in pt.get("lines") or []:
                    val = ln.get("value")
                    try: line = float(val) if val not in (None, "") else None
                    except Exception: continue
                    if m != "ml" and line is None: continue
                    for aff, pr in (ln.get("prices") or {}).items():
                        if pr.get("is_main_line") is False: continue
                        d = _am_dec((pr or {}).get("price"))
                        if not d: continue
                        rows.append(dict(book=norm_book(affiliates.get(str(aff)) or f"rd{aff}"), market=m, side=side,
                                         line=line if m != "ml" else None, price=d))
        out.append((dict(home=hn, away=an, start=st), rows))
    return out


def parse_sportwizzard(events_payload, odds_payload):
    """SportWizzard v1 (sobre {success, data}). El esquema público no está completo: se lee sólo lo que se reconoce
    (participants con side home/away, market moneyline/spread/total, selectionPrice.priceDecimal) y lo demás se descarta."""
    evs = {}
    for ev in (events_payload or {}).get("data") or []:
        parts = ev.get("participants") or []
        h = next((p.get("name") for p in parts if str(p.get("side", "")).lower() == "home"), None)
        a = next((p.get("name") for p in parts if str(p.get("side", "")).lower() == "away"), None)
        st = _iso(ev.get("startTime") or ev.get("startsAt") or ev.get("start_time"))
        if ev.get("id") and h and a and st: evs[str(ev["id"])] = (dict(home=h, away=a, start=st), [])
    for o in (odds_payload or {}).get("data") or []:
        e = evs.get(str(o.get("eventId") or o.get("event_id") or ""))
        if not e or str(o.get("phase", "PRE")).upper() != "PRE": continue
        mk = str(o.get("market") or o.get("marketType") or o.get("statType") or "").lower()
        m = "ml" if mk in ("moneyline", "ml", "h2h") else "spread" if mk in ("spread", "point_spread", "handicap") else \
            "total" if mk in ("total", "totals", "over_under") else None
        if not m: continue
        side = str(o.get("side") or o.get("outcomeCode") or "").lower()
        side = {"home": "home", "away": "away", "over": "over", "under": "under"}.get(side)
        sp = o.get("selectionPrice") or o
        price = sp.get("priceDecimal") or _am_dec(sp.get("priceAmerican"))
        line = o.get("line") if o.get("line") is not None else o.get("point")
        if not side or not price or (m != "ml" and line is None): continue
        e[1].append(dict(book=norm_book(o.get("sportsbook") or o.get("bookmaker")), market=m, side=side,
                         line=float(line) if m != "ml" else None, price=float(price)))
    return list(evs.values())


def parse_betstack(payload):
    """BetStack /api/v1/lines -> [(evento, filas)]. Momios americanos; casa 'betstack' = consenso (no es una casa real)."""
    items = payload.get("data") if isinstance(payload, dict) else payload
    evs = {}
    for ln in items or []:
        if not isinstance(ln, dict): continue
        ev = ln.get("event") if isinstance(ln.get("event"), dict) else {}
        nm = lambda t: (t.get("name") if isinstance(t, dict) else t) if t else None
        h = nm(ev.get("home_team") or ln.get("home_team")); a = nm(ev.get("away_team") or ln.get("away_team"))
        st = _iso(ev.get("commence_time") or ln.get("commence_time"))
        if not (h and a and st): continue
        k = str(ln.get("event_id") or ev.get("id") or f"{h}|{a}")
        e = evs.setdefault(k, (dict(home=h, away=a, start=st), []))
        bk = ln.get("bookmaker")
        book = norm_book((bk.get("key") if isinstance(bk, dict) else bk) or "betstack")
        ml = ln.get("moneyline") if isinstance(ln.get("moneyline"), dict) else {}
        for side in ("home", "away", "draw"):
            d = _am_dec(ml.get(side))
            if d: e[1].append(dict(book=book, market="ml", side=side, line=None, price=d))
        sp = ln.get("spread") if isinstance(ln.get("spread"), dict) else {}
        for side in ("home", "away"):
            x = sp.get(side) if isinstance(sp.get(side), dict) else {}
            d = _am_dec(x.get("price"))
            if d and x.get("point") is not None:
                e[1].append(dict(book=book, market="spread", side=side, line=float(x["point"]), price=d))
        tt = ln.get("total") if isinstance(ln.get("total"), dict) else {}
        if tt.get("number") is not None:
            for side in ("over", "under"):
                d = _am_dec(tt.get(side))
                if d: e[1].append(dict(book=book, market="total", side=side, line=float(tt["number"]), price=d))
    return list(evs.values())


# ------------------------------------------------------------------ líneas principales (PropLine)
# PropLine manda TODAS las líneas alternas de cada casa (hasta 20 por mercado). Guardarlas todas hacía crecer la base
# ~2 MB comprimidos por día (22-dic: 200 mil filas por corrida). Para comparar precios sólo sirven la línea principal de
# cada casa y las líneas que Pinnacle también publica (misma línea = comparación válida). El resto no se guarda.
_PAIR = {"over": "under", "home": "away"}


def _imp(d):
    try: return 1.0 / float(d) if float(d) > 1 else None
    except Exception: return None


def main_lines(rows, pin=None):
    """rows de parse_propline_lines -> sólo ML, la línea principal (la más pareja) de cada casa y mercado, y las líneas que
    coinciden con Pinnacle (`pin` = {(mercado, lado): {líneas}})."""
    pin = pin or {}
    out, groups = [], {}
    for r in rows:
        if r.get("line") is None: out.append(r); continue
        groups.setdefault((r["book"], r["market"]), []).append(r)
    for (book, mk), rs in groups.items():
        by = {}
        for r in rs: by.setdefault((r["side"], float(r["line"])), r)
        best, best_gap = None, None
        for (side, ln), r in by.items():
            if side not in _PAIR: continue
            other = by.get((_PAIR[side], ln if side == "over" else -ln))
            a, b = _imp(r["price"]), _imp(other["price"]) if other else None
            gap = abs(a - b) if (a is not None and b is not None) else (abs(a - 0.5) + 1 if a is not None else None)
            if gap is not None and (best_gap is None or gap < best_gap): best, best_gap = ln, gap
        keep = set()
        if best is not None: keep |= {("over", best), ("under", best), ("home", best), ("away", -best)}
        base = mk.split(":")[-1]
        for side in ("over", "under", "home", "away"):
            for ln in pin.get((base, side), ()) if ":" not in mk else ():
                keep.add((side, float(ln)))
        out.extend(r for (side, ln), r in by.items() if (side, ln) in keep)
    return out


def main_prop_lines(rows, pin=None):
    """Props de PropLine -> por casa/jugador/estadística: la línea más pareja + las que Pinnacle publica (`pin` =
    {(jugador_norm, key): {líneas}}). Las de sí/no (anota TD, doble-doble) tienen una sola línea y pasan completas."""
    from .nbanhl import norm
    pin = pin or {}
    groups = {}
    for r in rows: groups.setdefault((r["book"], norm(r["player"]), r["key"]), []).append(r)
    out = []
    for (book, pk, key), rs in groups.items():
        by = {}
        for r in rs: by.setdefault((r["side"], float(r["line"])), r)
        lines = {ln for _, ln in by}
        if len(lines) <= 1: out.extend(by.values()); continue
        def am_imp(a):
            a = int(a); return (-a / (-a + 100)) if a < 0 else (100 / (a + 100))
        best, gap = None, None
        for ln in lines:
            o, u = by.get(("over", ln)), by.get(("under", ln))
            g = abs(am_imp(o["price"]) - am_imp(u["price"])) if (o and u) else (abs(am_imp((o or u)["price"]) - 0.5) + 1)
            if gap is None or g < gap: best, gap = ln, g
        keep = {best} | {float(x) for x in pin.get((pk, key), ())}
        out.extend(r for (side, ln), r in by.items() if ln in keep)
    return out


def pin_lines(league, eid):
    """Líneas que Pinnacle publicó para el partido (tabla lines): {(mercado, lado): {líneas}}."""
    try:
        with history._lock:
            c = _c()
            if c is None: return {}
            rows = c.execute("SELECT DISTINCT market, side, line FROM lines WHERE league=? AND eid=? AND book='pin' AND line IS NOT NULL",
                             (league, str(eid))).fetchall()
    except Exception:
        return {}
    out = {}
    for mk, side, ln in rows: out.setdefault((mk, side), set()).add(float(ln))
    return out


# ------------------------------------------------------------------ guardar (sólo cambios) emparejado con ESPN
_last = {}
_seeded = set()


def _seed(pid, lg, eid):
    """Carga la última cuota guardada por clave (cada corrida es un proceso nuevo; ver nbanhl._seed)."""
    k0 = (pid, lg, str(eid))
    if k0 in _seeded: return
    _seeded.add(k0)
    try:
        with history._lock:
            c = _c()
            if c is None: return
            rows = c.execute("SELECT book, market, side, line, price FROM ext_odds WHERE provider=? AND league=? AND eid=? ORDER BY ts", k0).fetchall()
    except Exception:
        return
    for book, mk, side, line, price in rows: _last[(pid, lg, str(eid), book, mk, side, line)] = price


def store(pid, league, games, parsed, now=None):
    """games = partidos de ESPN [{id, home:{name}, away:{name}, date}]; parsed = [(evento, filas)].
    Empareja por nombres y hora (±3 h); si el proveedor tiene local/visita al revés, voltea lados. Devuelve filas nuevas."""
    from .market import match_event
    from . import data
    now = int(now or time.time())
    evs = [dict(home=e["home"], away=e["away"], start=e["start"], rows=r) for e, r in parsed]
    ins, vistos = [], []
    for g in games or []:
        st = data.parse_dt(g.get("date"))
        ev, flip = match_event(evs, g["home"]["name"], g["away"]["name"], st)
        if not ev: continue
        _seed(pid, league, g["id"])
        for r in ev["rows"]:
            side, line = r["side"], r["line"]
            if flip and side in ("home", "away"):
                side = "away" if side == "home" else "home"
            k = (pid, league, str(g["id"]), r["book"], r["market"], side, line)
            val = round(r["price"], 3)
            vistos.append((league, g["id"], r["book"], r["market"], side, line))
            if _last.get(k) == val: continue
            _last[k] = val
            ins.append((pid, league, str(g["id"]), r["book"], r["market"], side, line, round(r["price"], 3), now))
    if ins or vistos:
        with history._lock:
            c = _c(); c.executemany("INSERT INTO ext_odds VALUES(?,?,?,?,?,?,?,?,?)", ins); history.mark_seen(c, pid, vistos, now); c.commit()
    return len(ins)


def latest(league, eid):
    """Último precio de cada (proveedor, casa, mercado, lado) para un partido: [dict]."""
    with history._lock:
        c = _c()
        if c is None: return []
        rows = c.execute("""SELECT e.provider, e.book, e.market, e.side, e.line, e.price, e.ts FROM ext_odds e
                            JOIN (SELECT provider, book, market, side, MAX(ts) m FROM ext_odds WHERE league=? AND eid=? GROUP BY 1,2,3,4) x
                            ON e.provider=x.provider AND e.book=x.book AND e.market=x.market AND e.side=x.side AND e.ts=x.m
                            WHERE e.league=? AND e.eid=?""", (league, str(eid), league, str(eid))).fetchall()
    return [dict(provider=r[0], book=r[1], market=r[2], side=r[3], line=r[4], price=r[5], ts=r[6]) for r in rows]


# ------------------------------------------------------------------ ciclo de cada proveedor
def _due(pid, now):
    last = _meta(f"{pid}:last_run") or 0
    return now - last >= PROV[pid]["every_h"] * 3600


async def _games(league):
    from . import data
    try:
        gs = await data.list_games(league)
        gs = gs[0] if isinstance(gs, tuple) else gs
    except Exception:
        return []
    return [g for g in gs or [] if g.get("state") == "pre"]


async def run_toa(now=None, getter=None):
    pid = "theoddsapi"; now = now or time.time(); k = key(pid)
    if not k or not _due(pid, now): return 0
    _meta(f"{pid}:last_run", int(now))
    base = "https://api.the-odds-api.com/v4/sports"
    active = _http(pid, base, dict(apiKey=k), cost=0, now=now, getter=getter)       # /sports no gasta créditos
    act = {s.get("key") for s in active or [] if s.get("active")} if isinstance(active, list) else set(TOA_SPORT.values())
    n = 0
    for lg in LEAGUES:
        sk = TOA_SPORT[lg]
        if sk not in act: continue
        games = await _games(lg)
        if not games: continue
        pl = _http(pid, f"{base}/{sk}/odds", dict(apiKey=k, bookmakers=TOA_BOOKS, markets="h2h,spreads,totals", oddsFormat="decimal",
                                                  dateFormat="iso"), cost=3, now=now, getter=getter)
        if pl is None: continue
        n += store(pid, lg, games, parse_toa(pl), now)
    return n


async def run_rundown(now=None, getter=None):
    pid = "therundown"; now = now or time.time(); k = key(pid)
    if not k or not _due(pid, now): return 0
    _meta(f"{pid}:last_run", int(now))
    base = "https://therundown.io/api/v2"; hd = {"X-TheRundown-Key": k}
    aff = _meta("therundown:affiliates")
    if not aff:
        a = _http(pid, f"{base}/affiliates", headers=hd, cost=0, now=now, getter=getter)
        lst = (a or {}).get("affiliates") if isinstance(a, dict) else a
        aff = {str(x.get("affiliate_id") or x.get("id")): x.get("affiliate_name") or x.get("name") for x in lst or [] if isinstance(x, dict)}
        if aff: _meta("therundown:affiliates", aff)
    n = 0
    today = datetime.fromtimestamp(now, CDMX).date()
    for lg in LEAGUES:
        games = await _games(lg)
        if not games: continue
        for d in (today, today + timedelta(days=1)):
            pl = _http(pid, f"{base}/sports/{RD_SPORT[lg]}/events/{d.isoformat()}", dict(market_ids="1,2,3", main_line="true"),
                       headers=hd, cost=1, now=now, getter=getter)
            if pl is None: continue
            time.sleep(1.05)                              # el plan gratis pide 1 consulta por segundo
            n += store(pid, lg, games, parse_rundown(pl, aff or {}), now)
    return n


async def run_sportwizzard(now=None, getter=None):
    from .cache import host_event
    pid = "sportwizzard"; now = now or time.time(); k = key(pid)
    if not k or not _due(pid, now): return 0
    _meta(f"{pid}:last_run", int(now))
    base = "https://api.sportwizzard.com/api/v1"; hd = {"X-Api-Key": k}
    n = 0
    for lg in LEAGUES:
        games = await _games(lg)
        if not games: continue
        ev = _http(pid, f"{base}/events", dict(league=SW_LEAGUE[lg], status="scheduled", limit=100), headers=hd, now=now, getter=getter)
        od = _http(pid, f"{base}/odds", dict(league=SW_LEAGUE[lg], limit=500), headers=hd, now=now, getter=getter) if ev else None
        if ev is None or od is None: continue
        parsed = parse_sportwizzard(ev, od)
        if (ev.get("data") or od.get("data")) and not any(r for _, r in parsed):
            host_event(PROV[pid]["host"], False, "formato no reconocido (sin cuotas legibles)")
        n += store(pid, lg, games, parsed, now)
    return n


async def run_betstack(now=None, getter=None):
    """Una consulta por corrida (su plan gratis permite 1 por minuto), rotando liga x casa."""
    pid = "betstack"; now = now or time.time(); k = key(pid)
    if not k: return 0
    combos = [(lg, b) for lg in LEAGUES for b in BS_BOOKS]
    i = int(_meta("betstack:cursor") or 0)
    for step in range(len(combos)):
        lg, book = combos[(i + step) % len(combos)]
        games = await _games(lg)
        if games: break
    else:
        return 0
    _meta("betstack:cursor", (i + step + 1) % len(combos)); _meta(f"{pid}:last_run", int(now))
    params = dict(league_key=BS_LEAGUE[lg])
    if book != "betstack": params["bookmaker_key"] = book
    pl = _http(pid, "https://api.betstack.dev/api/v1/lines", params, headers={"X-API-Key": k}, now=now, getter=getter)
    if pl is None: return 0
    return store(pid, lg, games, parse_betstack(pl), now)


async def run_bettingdata(now=None, getter=None):
    pid = "bettingdata"; now = now or time.time(); k = key(pid)
    if not k or not _due(pid, now): return 0
    _meta(f"{pid}:last_run", int(now))
    n = 0
    for lg, sk in BD_SPORT.items():
        games = await _games(lg)
        if not games: continue
        pl = _http(pid, "https://api.bettingdataapi.com/odds", dict(sport_key=sk, markets="h2h", oddsFormat="decimal", regions="us"),
                   headers={"x-api-key": k}, now=now, getter=getter)
        if pl is None: continue
        if isinstance(pl, dict): pl = pl.get("data") or pl.get("events") or pl.get("odds") or pl.get("results") or []
        n += store(pid, lg, games, parse_toa(pl), now)
    return n


async def run_oddslink(now=None, getter=None):
    """OddsLink: 1 consulta por liga = todas sus casas (incluida Pinnacle) con ganador, hándicap y total del partido completo.
    Su formato es el mismo de The Odds API (home_team/away_team, bookmakers[].markets[].outcomes[]), así que usa el mismo intérprete."""
    pid = "oddslink"; now = now or time.time(); k = key(pid)
    if not k or not _due(pid, now): return 0
    _meta(f"{pid}:last_run", int(now))
    n = 0
    for lg in LEAGUES:
        games = await _games(lg)
        if not games: continue
        pl = _http(pid, f"https://oddslink.app/v1/sports/{OL_SPORT[lg]}/odds", dict(markets="h2h,spreads,totals", oddsFormat="decimal"),
                   headers={"X-API-Key": k}, now=now, getter=getter)
        if pl is None: continue
        if getter is None: time.sleep(0.6)                    # plan gratis: 2 consultas por segundo
        n += store(pid, lg, games, [(e, main_lines(r)) for e, r in parse_toa(solo_partido(pl))], now)
    return n


def parse_sgo(payload):
    """SportsGameOdds v2 /events -> [(evento, [filas de props])]. Sólo jugador + partido completo + over/under, casa disponible y previo al inicio.
    El evento usa los nombres de equipo que trae la respuesta; si faltan, se descarta (nunca se adivina el partido)."""
    out = []
    for ev in (payload or {}).get("data") or [] if isinstance(payload, dict) else []:
        st = ev.get("status") or {}
        if st.get("started") or st.get("live") or st.get("ended") or st.get("cancelled"): continue
        tm = ev.get("teams") or {}
        nom = lambda t: ((t or {}).get("names") or {}).get("long") or (t or {}).get("name")
        h, a, ini = nom(tm.get("home")), nom(tm.get("away")), _iso(st.get("startsAt"))
        if not (h and a and ini): continue
        jug, rows = ev.get("players") or {}, []
        for o in (ev.get("odds") or {}).values():
            k = SGO_STAT.get(o.get("statID")); pl = (jug.get(o.get("playerID")) or {}).get("name")
            if not k or not pl or o.get("periodID") != "game" or o.get("betTypeID") != "ou" or o.get("sideID") not in ("over", "under"): continue
            if o.get("started") or o.get("ended") or o.get("cancelled"): continue
            for casa, b in (o.get("byBookmaker") or {}).items():
                if b.get("available") is not True: continue                       # suspendido o retirado: no es un precio vigente
                try: am, ln = int(float(str(b.get("odds")).replace("+", ""))), float(b.get("overUnder"))
                except (TypeError, ValueError): continue
                if -100 < am < 100: continue
                rows.append(dict(book=norm_book(casa), player=pl, aid=None, key=k, side=o["sideID"], line=ln, price=am))
        out.append((dict(home=h, away=a, start=ini), rows))
    return out


async def run_sportsgameodds(now=None, getter=None):
    """Props de NBA. Cada partido devuelto gasta 1 objeto, por eso se piden sólo los que empiezan en las próximas 24 h."""
    from . import data, nbanhl
    from .cache import host_event
    from .market import match_event
    pid = "sportsgameodds"; now = now or time.time(); k = key(pid)
    if not k or not _due(pid, now): return 0
    _meta(f"{pid}:last_run", int(now))
    games = [g for g in await _games("nba") if (lambda d: d and now < d.timestamp() < now + 86400)(data.parse_dt(g.get("date")))]
    if not games: return 0
    lim = min(len(games), SGO_LIMITE)
    iso = lambda t: datetime.fromtimestamp(t, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    pl = _http(pid, "https://api.sportsgameodds.com/v2/events", dict(leagueID="NBA", oddsAvailable="true", startsAfter=iso(now), startsBefore=iso(now + 86400), limit=lim),
               headers={"X-Api-Key": k}, cost=lim, now=now, getter=getter)
    if pl is None: return 0
    par = parse_sgo(pl)
    if (pl.get("data") if isinstance(pl, dict) else None) and not any(r for _, r in par):
        host_event(PROV[pid]["host"], False, "formato no reconocido (sin props legibles)")
    evs, n = [dict(e, rows=r) for e, r in par], 0
    for g in games:
        ev, _ = match_event(evs, g["home"]["name"], g["away"]["name"], data.parse_dt(g.get("date")))
        if ev and ev["rows"]:
            n += nbanhl.store("nba", str(g["id"]), pid, main_prop_lines(ev["rows"], nbanhl.pin_prop_lines("nba", str(g["id"]))), now)
    return n


def solo_partido(payload):
    """Quita los mercados de cuartos/mitades (campo `period`) y los partidos ya empezados: aquí sólo se guarda el partido completo previo."""
    out = []
    for ev in payload if isinstance(payload, list) else []:
        if not isinstance(ev, dict) or ev.get("is_live"): continue
        out.append(dict(ev, bookmakers=[dict(b, markets=[m for m in b.get("markets") or [] if not m.get("period")]) for b in ev.get("bookmakers") or []]))
    return out


async def run_all(now=None):
    out = {}
    for pid, fn in (("propline", run_propline), ("theoddsapi", run_toa), ("therundown", run_rundown), ("sportwizzard", run_sportwizzard),
                    ("betstack", run_betstack), ("bettingdata", run_bettingdata), ("oddslink", run_oddslink),
                    ("sportsgameodds", run_sportsgameodds)):
        try: out[pid] = await fn(now)
        except Exception as e: out[pid] = f"error {type(e).__name__}"
    return out


def status(now=None):
    now = now or time.time()
    res = {}
    for pid, p in PROV.items():
        u = usage(pid, now)
        res[pid] = dict(key_ok=bool(key(pid)), used_day=u["day"], cap_day=p["max_day"], used_month=u["month"], cap_month=p["max_month"],
                        free_month=p["free_month"], unit=p["unit"], remaining=_meta(f"{pid}:remaining"), sin_creditos=sin_creditos(pid, now),
                        remaining_ts=_meta(f"{pid}:remaining_ts"), used_official=_meta(f"{pid}:used"), every_h=p["every_h"],
                        blocked_until=_meta(f"{pid}:blocked_until"), blocked_why=_meta(f"{pid}:blocked_why"), last_run=_meta(f"{pid}:last_run"), shape=_meta(f"{pid}:shape"),
                        matched=({lg: _meta(f"{pid}:{lg}:matched") for lg in ("nba", "nhl")} if pid == "propline" else None))
    return res
