"""Más mercados: 1ª mitad, 1er cuarto, 2ª mitad, 1er periodo (NHL), primeras 5 entradas (MLB), totales por equipo,
doble oportunidad, empate no apuesta y ambos anotan (fútbol, también en 1ª mitad).
  · Precio JUSTO de cada mercado = Pinnacle sin vig. Se muestra el momio mínimo que todavía deja +2% de valor, para comparar en tu casa
    (Caliente, Codere…) aunque la app no pueda leerla.
  · Si una casa que sí leemos (FanDuel, DraftKings, BetMGM, Caesars… vía Action Network; DraftKings para ambos anotan) paga MÁS que el
    precio justo a la MISMA línea, es un pick con valor: se registra (1 por juego) y se califica con el marcador por periodo."""
import asyncio, time
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo
from . import history
from .cache import get_json
from .config import LEAGUES
from .market import (_pin_get, pin_league_ids, pin_wanted_names, PIN_SPORT, odds_ttl, match_event, _dt, _sim, AN_SLUG, AN_BOOKS, UA, ET)
from . import contrato as CT
from .odds import am_to_dec, am_to_prob, devig, prob_to_am

EV_MIN = 2.5
EV_SANE = 15.0          # más de 15% de valor contra Pinnacle casi siempre es un dato roto (mercado distinto, línea equivocada): no se publica
MAX_BOOK_GAP = 0.12     # precio de casa a más de 12 pp del justo: se ignora (mismo candado que en los picks principales)
PRICE_MIN, PRICE_MAX = -166, 150      # −166 = 1.60, la cuota mínima de una recomendación (contrato.DEC_MIN)
EV_MAX_PUB = 5.0       # autopsia 17-dic: mercados extra con 5% o más de «valor» van 1-5 (líneas mal emparejadas); con menos, 41-42
AN_URL = "https://api.actionnetwork.com/web/v2/scoreboard/{slug}"
BOOKS = {bid: nm for bid, (nm, kind) in AN_BOOKS.items() if kind == "book"}
# periodo de Action Network -> (periodo de Pinnacle, nombre, código para calificar)
PERIODS = {
    "basketball": {"firsthalf": (1, "1ª mitad", "h1"), "secondhalf": (2, "2ª mitad", "h2"), "firstquarter": (3, "1er cuarto", "q1"),
                   "secondquarter": (4, "2º cuarto", "q2"), "thirdquarter": (5, "3er cuarto", "q3"), "fourthquarter": (6, "4º cuarto", "q4")},
    "football": {"firsthalf": (1, "1ª mitad", "h1"), "secondhalf": (2, "2ª mitad", "h2"), "firstquarter": (3, "1er cuarto", "q1"),
                 "secondquarter": (4, "2º cuarto", "q2"), "thirdquarter": (5, "3er cuarto", "q3"), "fourthquarter": (6, "4º cuarto", "q4")},
    "hockey": {"firstperiod": (1, "1er periodo", "p1")},
    "baseball": {"firstfiveinnings": (1, "Primeras 5 entradas", "f5")},
    "soccer": {"firsthalf": (1, "1ª mitad", "h1")},
}
SPECIALS = {"Double Chance": ("dc", 0), "Double Chance 1st Half": ("dc", 1), "Both Teams To Score?": ("btts", 0),
            "Both Teams To Score? 1st Half": ("btts", 1), "Draw No Bet": ("dnb", 0)}


def _min_am(p, ev=0.02):
    if not p: return None
    d = (1 + ev) / p
    return int(round((d - 1) * 100)) if d >= 2 else int(round(-100 / (d - 1)))


def _fair_am(p):
    try: return int(round(prob_to_am(p)))
    except Exception: return None


# ------------------------------------------------------------------ Pinnacle
def _bal(prices):
    ps = [am_to_prob(x["price"]) for x in prices if x.get("price")]
    return abs(ps[0] - ps[1]) if len(ps) == 2 else 9


def pin_rows(matchups, straight, mid, fam, H, A):
    """Mercados de Pinnacle de un juego -> lista de dict(grp, per, code, mkt, sel, line, price, p) con p sin vig."""
    out = []
    by = [q for q in straight if q["matchupId"] == mid and q.get("status", "open") == "open" and not q.get("isAlternate")]
    pmap = {v[0]: (v[1], v[2]) for v in PERIODS.get(fam, {}).values()}
    # mitades / cuartos / periodos: ML, hándicap y total (línea principal = la más pareja)
    best = {}
    for q in by:
        per = q.get("period")
        if q["type"] == "team_total":
            if per not in (0, 1) or (per == 1 and 1 not in pmap): continue
            k = ("tt", per, q.get("side"))
        elif per in pmap and q["type"] in ("moneyline", "spread", "total"):
            k = (q["type"], per, None)
        else:
            continue
        if k not in best or _bal(q["prices"]) < _bal(best[k]["prices"]): best[k] = q
    for (typ, per, side), q in best.items():
        grp, code = pmap.get(per, ("Partido", "ft")) if per else ("Partido", "ft")
        pr = {x.get("designation"): x for x in q["prices"]}
        if typ == "moneyline":
            sels = [s for s in ("home", "away", "draw") if s in pr]
            if len(sels) < 2: continue
            nv, _ = devig([am_to_prob(pr[s]["price"]) for s in sels])
            for s, p in zip(sels, nv):
                out.append(dict(grp=grp, per=per, code=code, mkt="ml", sel=s, line=None, price=int(pr[s]["price"]), p=p))
        elif typ == "spread" and "home" in pr and "away" in pr:
            nv, _ = devig([am_to_prob(pr["home"]["price"]), am_to_prob(pr["away"]["price"])])
            for s, p in zip(("home", "away"), nv):
                out.append(dict(grp=grp, per=per, code=code, mkt="spread", sel=s, line=float(pr[s]["points"]), price=int(pr[s]["price"]), p=p))
        elif typ in ("total", "tt") and "over" in pr and "under" in pr:
            nv, _ = devig([am_to_prob(pr["over"]["price"]), am_to_prob(pr["under"]["price"])])
            mkt = "total" if typ == "total" else f"tt_{side}"
            for s, p in zip(("over", "under"), nv):
                out.append(dict(grp=grp, per=per, code=code, mkt=mkt, sel=s, line=float(pr[s]["points"]), price=int(pr[s]["price"]), p=p))
    # fútbol: doble oportunidad, empate no apuesta, ambos anotan
    if fam == "soccer":
        smk = {}
        for q in straight:
            if q.get("type") == "moneyline": smk.setdefault(q["matchupId"], q)
        for x in matchups:
            if x.get("type") != "special" or x.get("parentId") != mid: continue
            desc = (x.get("special") or {}).get("description") or ""
            spec = SPECIALS.get(desc)
            q = smk.get(x["id"])
            if not spec or not q: continue
            mkt, per = spec
            names = {p["id"]: p["name"] for p in x.get("participants", [])}
            prices = [(names.get(p["participantId"]), p["price"]) for p in q.get("prices", []) if p.get("participantId") in names]
            if len(prices) < 2: continue
            imps = [am_to_prob(pr) for _, pr in prices]
            if mkt == "dc":            # las 3 opciones se traslapan: suman 2 (cada resultado está en dos de ellas)
                tot = sum(imps); nv = [x * 2 / tot for x in imps]
            else:
                nv, _ = devig(imps)
            grp, code = ("1ª mitad", "h1") if per == 1 else ("Partido", "ft")
            for (nm, pr), p in zip(prices, nv):
                sel = _special_sel(mkt, nm, H, A)
                if sel: out.append(dict(grp=grp, per=per, code=code, mkt=mkt, sel=sel, line=None, price=int(pr), p=p))
    return out


def _special_sel(mkt, nm, H, A):
    n = (nm or "").strip()
    if mkt == "btts": return {"Yes": "yes", "No": "no"}.get(n)
    if mkt == "dnb":
        if _sim(n, H["name"]) >= 1: return "home"
        if _sim(n, A["name"]) >= 1: return "away"
        return None
    if mkt == "dc":
        parts = [p.strip() for p in n.split(" Or ")]
        if len(parts) != 2: return None
        tag = set()
        for p in parts:
            if p == "Draw": tag.add("X")
            elif _sim(p, H["name"]) >= 1: tag.add("1")
            elif _sim(p, A["name"]) >= 1: tag.add("2")
        return {frozenset("1X"): "1X", frozenset("X2"): "X2", frozenset("12"): "12"}.get(frozenset(tag))
    return None


async def pin_game(league, H, A, start):
    sid = PIN_SPORT.get(league)
    if not sid or sid == 33: return None, None, None
    ls = await _pin_get(f"/sports/{sid}/leagues?all=false", odds_ttl(3600)) or []
    for lid in pin_league_ids(ls, pin_wanted_names(league)):
        m, k = await asyncio.gather(_pin_get(f"/leagues/{lid}/matchups", odds_ttl(240)), _pin_get(f"/leagues/{lid}/markets/straight", odds_ttl(240)))
        evs = []
        for x in m or []:
            if x.get("type") == "matchup" and not x.get("parentId"):
                ps = {p.get("alignment"): p.get("name") for p in x.get("participants", [])}
                if "home" in ps and "away" in ps: evs.append(dict(id=x["id"], home=ps["home"], away=ps["away"], start=_dt(x.get("startTime"))))
        ev, flip = match_event(evs, H["name"], A["name"], start)
        if ev and not flip: return m or [], k or [], ev["id"]
    return None, None, None


# ------------------------------------------------------------------ Action Network (FanDuel, DraftKings, BetMGM…)
async def an_game(league, H, A, start):
    slug = AN_SLUG.get(league)
    if not slug or not start: return None
    d = start.astimezone(ET).strftime("%Y%m%d")
    pers = ",".join(["event"] + list(PERIODS.get(LEAGUES[league]["family"], {})))
    js = await get_json(AN_URL.format(slug=slug), ttl=odds_ttl(240), headers=UA,
                        params={"bookIds": ",".join(str(b) for b in BOOKS), "date": d, "periods": pers})
    for g in (js or {}).get("games") or []:
        tm = {t["id"]: t.get("full_name") for t in g.get("teams") or []}
        hn, an = tm.get(g.get("home_team_id")), tm.get(g.get("away_team_id"))
        if hn and an and _sim(hn, H["name"]) >= 1 and _sim(an, A["name"]) >= 1:
            return dict(markets=g.get("markets") or {}, home_id=g.get("home_team_id"), away_id=g.get("away_team_id"))
    return None


def an_prices(an, fam):
    """-> {(per, mkt, sel, line): [(precio, casa)]}"""
    out = {}
    if not an: return out
    per_of = {k: v[0] for k, v in PERIODS.get(fam, {}).items()}; per_of["event"] = 0
    for bid, blk in an["markets"].items():
        bk = BOOKS.get(int(bid)) if str(bid).isdigit() else None
        if not bk: continue
        for pname, mk in (blk or {}).items():
            per = per_of.get(pname)
            if per is None: continue
            for typ, rows in (mk or {}).items():
                for o in rows or []:
                    if o.get("is_live") or o.get("is_alt_market") or o.get("odds") in (None, 0): continue
                    s = o.get("side"); v = o.get("value")
                    if typ == "moneyline":
                        key = (per, "ml", s, None)
                        if s == "draw": out.setdefault(("_draw", per), set()).add(bk)
                    elif typ == "spread": key = (per, "spread", s, float(v) if v is not None else None)
                    elif typ == "total": key = (per, "total", s, float(v) if v is not None else None)
                    elif typ == "core_bet_type_6_team_score":
                        side = "home" if o.get("team_id") == an["home_id"] else "away" if o.get("team_id") == an["away_id"] else None
                        if not side: continue
                        key = (per, f"tt_{side}", s, float(v) if v is not None else None)
                    else:
                        continue
                    if per == 0 and typ in ("moneyline", "spread", "total"): continue     # el partido completo ya lo cubre el pick principal
                    out.setdefault(key, []).append((int(o["odds"]), bk))
    return out


# ------------------------------------------------------------------ armado
SEL_ES = {"over": "Más de", "under": "Menos de", "yes": "Sí", "no": "No", "1X": "Local o empate", "X2": "Empate o visitante", "12": "Local o visitante", "draw": "Empate"}


def label(r, H, A):
    team = {"home": H.get("short") or H["name"], "away": A.get("short") or A["name"]}
    pre = "" if r["grp"] == "Partido" else r["grp"] + " · "
    m, s, ln = r["mkt"], r["sel"], r["line"]
    if m == "ml": return pre + ("Empate" if s == "draw" else f"Gana {team[s]}")
    if m == "dnb": return pre + f"{team[s]} (empate no apuesta)"
    if m == "spread": return pre + f"{team[s]} {ln:+g}"
    if m == "total": return pre + f"Total {SEL_ES[s]} {ln:g}"
    if m.startswith("tt_"): return pre + f"{team[m[3:]]}: {SEL_ES[s]} {ln:g}"
    if m == "btts": return pre + f"Ambos anotan: {SEL_ES[s]}"
    if m == "dc": return pre + f"Doble oportunidad: {SEL_ES[s]}"
    return pre + m


def book_cands(r, rows, bp):
    """Precios de casas comparables con el renglón de Pinnacle `r` (misma línea, mismas opciones, no absurdos)."""
    cands = bp.get((r["per"], r["mkt"], r["sel"], r["line"])) or []
    if r["mkt"] == "ml" and r["per"] and r.get("fam") != "basketball":
        return []      # ganador de un periodo: en hockey, fútbol, NFL (cuartos/mitades) y MLB (5 entradas) el empate es frecuente y cada
                       # casa lo da con o sin empate sin decirlo -> no comparable. En NBA casi no hay empates.
    if r["mkt"] == "ml" and r["per"]:
        # el ganador de un periodo puede ser de 2 opciones (empate = devolución) o de 3 (con empate): sólo se compara lo mismo
        pin3 = any(x["mkt"] == "ml" and x["per"] == r["per"] and x["sel"] == "draw" for x in rows)
        with_draw = bp.get(("_draw", r["per"])) or set()
        cands = [c for c in cands if (c[1] in with_draw) == pin3]
    return [c for c in cands if abs(am_to_prob(c[0]) - r["p"]) <= MAX_BOOK_GAP]


async def game_extra(league, game, btts_dk=None):
    """-> dict(rows=[...], best=pick con valor o None)."""
    fam = LEAGUES[league]["family"]
    if fam == "tennis" or game.get("state") != "pre": return None
    H, A = game["home"], game["away"]
    start = _dt(game.get("date"))
    (m, k, mid), an = await asyncio.gather(pin_game(league, H, A, start), an_game(league, H, A, start))
    if not mid: return None
    rows = pin_rows(m, k, mid, fam, H, A)
    for r in rows: r["fam"] = fam
    bp = an_prices(an, fam)
    if btts_dk:
        bp[(0, "btts", "yes", None)] = [(btts_dk["yes"], "DraftKings")]
        bp[(0, "btts", "no", None)] = [(btts_dk["no"], "DraftKings")]
    best = None
    for r in rows:
        r["label"] = label(r, H, A)
        r["fair"] = _fair_am(r["p"]); r["min"] = _min_am(r["p"])
        cands = book_cands(r, rows, bp)
        if cands:
            q = CT.elegir(cands)
            pr, bk = q["price"], q["book"]
            r["book"], r["book_price"], r["respaldo"], r["n_casas"] = bk, pr, q["respaldo"], q["n_casas"]
            r["ev"] = round((r["p"] * am_to_dec(pr) - 1) * 100, 2)
            # sin otra casa que respalde el precio no hay recomendación (contrato): una sola casa puede traer el mercado mal etiquetado
            if q["respaldo"] and EV_MIN <= r["ev"] < EV_MAX_PUB and PRICE_MIN <= pr <= PRICE_MAX and (not best or r["ev"] > best["ev"]):
                best = r
        r["p"] = round(r["p"], 4)
    order = {"Partido": 0, "1ª mitad": 1, "1er cuarto": 2, "2ª mitad": 3, "1er periodo": 1, "Primeras 5 entradas": 1}
    rows.sort(key=lambda r: (order.get(r["grp"], 9), r["mkt"], r["sel"]))
    return dict(rows=rows, best=best, books=bool(bp))


# ------------------------------------------------------------------ registro y calificación (1 por juego)
def _ensure():
    with history._lock:
        c = history._open()
        if c is None: return
        c.execute("""CREATE TABLE IF NOT EXISTS extra_picks(id INTEGER PRIMARY KEY AUTOINCREMENT, league TEXT, eid TEXT, home TEXT, away TEXT,
                     home_id TEXT, away_id TEXT, start_ts INTEGER, code TEXT, mkt TEXT, sel TEXT, line REAL, label TEXT, price INTEGER, book TEXT,
                     p_fair REAL, ev REAL, units REAL, created_at INTEGER, status TEXT DEFAULT 'PENDIENTE', result_u REAL, score TEXT, graded_at INTEGER,
                     UNIQUE(league, eid))""")
        try: c.execute("ALTER TABLE extra_picks ADD COLUMN respaldo INTEGER")      # ¿otra casa respaldaba la cuota al registrarlo?
        except Exception: pass
        # picks con valor imposible (dato roto: p. ej. ganador del 1er periodo de 3 opciones contra uno de 2) quedan anulados
        c.execute("UPDATE extra_picks SET status='ANULADO', score='dato roto: mercados distintos' WHERE status='PENDIENTE' AND ev>?", (EV_SANE,))
        c.execute("""UPDATE extra_picks SET status='ANULADO', score='ganador de periodo no comparable (con/sin empate)'
                     WHERE status='PENDIENTE' AND mkt='ml' AND code IN ('p1','h1','h2','q1','q2','q3','q4','f5') AND league NOT IN ('nba','wnba')""")
        c.commit()


def record(league, game, best, now=None):
    if not best: return
    _ensure()
    st = _dt(game.get("date")); nt = int(now or time.time())
    if not st or st.timestamp() <= nt: return
    from .propvalor import units_for
    with history._lock:
        c = history._open()
        if c is None: return
        c.execute("""INSERT OR IGNORE INTO extra_picks(league,eid,home,away,home_id,away_id,start_ts,code,mkt,sel,line,label,price,book,p_fair,ev,units,created_at,respaldo)
                     VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                  (league, game["id"], game["home"]["name"], game["away"]["name"], str(game["home"]["id"]), str(game["away"]["id"]), int(st.timestamp()),
                   best["code"], best["mkt"], best["sel"], best["line"], best["label"], best["book_price"], best["book"], best["p"], best["ev"],
                   units_for(best["p"], best["book_price"]), nt, int(bool(best.get("respaldo")))))
        c.commit()


def period_score(fam, code, lh, la, final=None):
    """Marcador del periodo desde los parciales de ESPN. None si falta."""
    if code == "ft": return final
    need = {"h1": 2, "q1": 1, "q2": 2, "q3": 3, "q4": 4, "p1": 1, "f5": 5, "h2": 4}.get(code, 1)
    if fam == "soccer" and code == "h1": need = 1
    if len(lh) < need or len(la) < need or None in lh[:need] + la[:need]: return None
    if code == "h1": n = 1 if fam == "soccer" else 2; return sum(lh[:n]), sum(la[:n])
    if code in ("q1", "p1"): return lh[0], la[0]
    if code in ("q2", "q3"): i = int(code[1]) - 1; return lh[i], la[i]
    if code == "q4": return sum(x for x in lh[3:] if x is not None), sum(x for x in la[3:] if x is not None)   # como Pinnacle: incluye tiempo extra
    if code == "f5": return sum(lh[:5]), sum(la[:5])
    if code == "h2": return sum(x for x in lh[2:] if x is not None), sum(x for x in la[2:] if x is not None)     # 2ª mitad incluye tiempo extra
    return None


def settle_extra(fam, r, lh, la, final):
    from .grading import settle
    sc = period_score(fam, r["code"], lh, la, final)
    if not sc: return None, None
    h, a = sc
    m = r["mkt"]
    if m.startswith("tt_"):
        v = h if m == "tt_home" else a
        return settle("total", r["sel"], r["line"], dict(home=v, away=0)), f"{h}-{a}"
    if m == "dnb":
        if h == a: return "PUSH", f"{h}-{a}"
        return settle("ml", r["sel"], None, dict(home=h, away=a)), f"{h}-{a}"
    return settle(m, r["sel"], r["line"], dict(home=h, away=a), three_way=(fam == "soccer")), f"{h}-{a}"


async def grade(now=None):
    from .grading import parse_team_summary
    from .config import ESPN
    _ensure()
    nt = int(now or time.time())
    rows = _rows("SELECT * FROM extra_picks WHERE status='PENDIENTE' AND start_ts<?", (nt - 2 * 3600,))
    for r in rows:
        cfg = LEAGUES.get(r["league"]); fam = cfg["family"]
        summ = await get_json(f"{ESPN}/{cfg['path']}/summary", ttl=60, params={"event": r["eid"]})
        if not summ: continue
        res = parse_team_summary(summ, r["home_id"], r["away_id"], fam)
        if res.get("state") == "void":
            st, sc = "ANULADO", None
        elif res.get("state") != "final":
            continue
        else:
            st, sc = settle_extra(fam, r, res.get("ls_home") or [], res.get("ls_away") or [], (res["home"], res["away"]))
            if not st: continue
        from .propvalor import _profit
        with history._lock:
            c = history._open()
            c.execute("UPDATE extra_picks SET status=?, result_u=?, score=?, graded_at=? WHERE id=?",
                      (st, _profit(st, r["price"], r["units"] or 1) if st in ("GANADO", "PERDIDO") else 0.0, sc, nt, r["id"]))
            c.commit()


def _rows(sql, args=()):
    with history._lock:
        c = history._open()
        if c is None: return []
        cur = c.execute(sql, args); cols = [d[0] for d in cur.description]
        return [dict(zip(cols, r)) for r in cur.fetchall()]


def board(now=None):
    _ensure()
    nt = int(now or time.time())
    open_ = _rows("SELECT * FROM extra_picks WHERE status='PENDIENTE' AND start_ts>? ORDER BY start_ts", (nt - 3 * 3600,))
    from . import revision as RV
    for r in open_: r["estado"], r["codigo"], r["motivo"] = RV.extra(r)
    done = _rows("SELECT * FROM extra_picks WHERE status IN ('GANADO','PERDIDO','PUSH') ORDER BY start_ts DESC")
    w = sum(1 for r in done if r["status"] == "GANADO"); l = sum(1 for r in done if r["status"] == "PERDIDO")
    flat = round(sum((am_to_dec(r["price"]) - 1) if r["status"] == "GANADO" else -1 if r["status"] == "PERDIDO" else 0 for r in done), 2)
    st = round(sum(r["result_u"] or 0 for r in done), 2)
    return dict(picks=open_, recent=done[:30], summary=dict(w=w, l=l, n=w + l, pct=(round(w / (w + l) * 100, 1) if w + l else None), units=flat, units_staked=st))
