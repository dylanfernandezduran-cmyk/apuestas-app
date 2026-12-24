"""Movimientos de línea y de momio por juego (pestaña «Movimientos»), sólo con el historial real guardado en SQLite.

Por juego próximo (o en las últimas 3 h) y por mercado (ganador, hándicap, total):
  · apertura → ahora en Pinnacle (la casa sharp; si no hay, el consenso de Action Network): línea, momio y prob. sin vig
  · cambio en puntos porcentuales de la prob. sin vig y de la línea, con la serie para la gráfica
  · % de apuestas / % de dinero (Action Network) cuando existen
  · etiquetas: FUERTE (≥ 3 pp), RLM (la línea va contra el lado con más apuestas), NÚMERO CLAVE (NFL cruza 3 o 7), LÍNEA CONGELADA (≥ 70% de apuestas en un lado y la línea no se mueve)
  · mejor momio actual por casa
  · el pick registrado de NRNM y si el movimiento va a favor o en contra (CLV en vivo)
Si algo no existe, no se inventa: el campo queda en None."""
import time
from . import history
from .market import BOOK_NAMES as _BOOKS
from .odds import am_to_prob

SHARP, CONS, OPEN = "pin", "an15", "an30"
BOOK_NAMES = {**_BOOKS, "an15": "Consenso", "an30": "Apertura"}
STRONG_PP = 3.0
STEAM_PP, STEAM_WIN = 2.0, 3600     # STEAM: la prob. sin vig de Pinnacle cambia ≥ 2 pp en ≤ 1 hora (dinero fuerte y rápido)
LINE_STRONG = {"nba": 1.5, "nfl": 1.5, "nhl": 0.5, "mlb": 0.5, "futbol": 0.5, "tenis": 1.5}   # movimiento de línea «fuerte»
SIDES = {"ml": ("home", "away"), "spread": ("home", "away"), "total": ("over", "under")}


def _nv(a, b, d=None):
    try:
        pa, pb = am_to_prob(int(a)), am_to_prob(int(b))
        pd = am_to_prob(int(d)) if d is not None else 0.0
        return pa / (pa + pb + pd)
    except Exception:
        return None


def _series(rows, book, market):
    """rows: [(book, market, side, line, price, ts)] → lista ordenada de puntos {ts, line, a, b, d, nv} (lado 1 y 2 juntos).
    En ML de fútbol (1X2) el vig se quita con los tres lados."""
    s1, s2 = SIDES[market]
    by_ts = {}
    for bk, mk, side, line, price, ts in rows:
        if bk != book or mk != market or side not in (s1, s2, "draw"): continue
        by_ts.setdefault(ts, {})[side] = (line, price)
    has_draw = market == "ml" and any("draw" in v for v in by_ts.values())
    pts, last = [], {}
    for ts in sorted(by_ts):
        last.update(by_ts[ts])                     # sólo se guarda lo que cambió: se arrastra el otro lado
        if s1 in last and s2 in last and (not has_draw or "draw" in last):
            (l1, p1), (l2, p2) = last[s1], last[s2]
            pd = last["draw"][1] if has_draw else None
            pts.append(dict(ts=ts, line=l1, a=p1, b=p2, d=pd, nv=_nv(p1, p2, pd)))
    return pts


def _market(rows, market, splits, sport):
    src = SHARP if any(r[0] == SHARP and r[1] == market for r in rows) else CONS
    pts = _series(rows, src, market)
    if not pts: return None
    o, n = pts[0], pts[-1]                       # apertura y ahora de la MISMA casa (comparables)
    d_line = None
    if market != "ml" and n.get("line") is not None and o.get("line") is not None:
        d_line = round(float(n["line"]) - float(o["line"]), 2)
    # el cambio de prob. sin vig sólo tiene sentido a la misma línea (si la línea cambió, el movimiento es la línea)
    d_nv = None
    if n.get("nv") is not None and o.get("nv") is not None and (market == "ml" or not d_line):
        d_nv = round((n["nv"] - o["nv"]) * 100, 1)
    s1, s2 = SIDES[market]
    sp = (splits or {}).get(market) or {}
    t1, t2 = sp.get(s1), sp.get(s2)
    tags = []
    steam = _steam(pts)
    big_line = d_line is not None and abs(d_line) >= LINE_STRONG.get(sport, 1.0)
    if (d_nv is not None and abs(d_nv) >= STRONG_PP) or big_line: tags.append("FUERTE")
    # hacia qué lado se movió: prob. del lado 1 sube, o la línea se hace más favorable al lado 1 (hándicap más negativo / total más alto)
    to1 = (d_nv > 0) if d_nv else ((d_line < 0) if market == "spread" else (d_line > 0)) if d_line else None
    meaningful = (d_nv is not None and abs(d_nv) >= 1.5) or bool(d_line)
    if meaningful and to1 is not None and t1 and t1[0] is not None:
        moved_to = s1 if to1 else s2
        pub = s1 if t1[0] >= 50 else s2
        if moved_to != pub and max(t1[0], 100 - t1[0]) >= 55: tags.append("RLM")
    if steam: tags.append("STEAM")
    # LÍNEA CONGELADA: ≥ 70% de las apuestas en un lado y la línea no se mueve (la casa no le teme a ese lado)
    if t1 and t1[0] is not None and max(t1[0], 100 - t1[0]) >= 70 and len(pts) >= 4 and not d_line and (d_nv is None or abs(d_nv) < 1.0):
        tags.append("LÍNEA CONGELADA")
    if sport == "nfl" and market == "spread" and o.get("line") is not None and n.get("line") is not None:
        lo, hi = sorted((abs(float(o["line"])), abs(float(n["line"]))))
        if any(lo < k <= hi or lo <= k < hi for k in (3, 7)) and lo != hi: tags.append("NÚMERO CLAVE")
    # mejores momios actuales por casa (último dato de cada casa a la línea actual)
    books = {}
    for bk, mk, side, line, price, ts in rows:
        if mk != market or bk in (CONS, OPEN): continue
        if market != "ml" and n.get("line") is not None and line is not None:
            ref = float(n["line"]) if side in ("home", "over") else (-float(n["line"]) if market == "spread" else float(n["line"]))
            if abs(float(line) - ref) > 1e-9: continue
        cur = books.setdefault(bk, {})
        if side not in cur or ts >= cur[side][1]: cur[side] = (price, ts)
    best = {}
    for side in (s1, s2):
        cands = [(v[side][0], bk) for bk, v in books.items() if side in v and v[side][0] is not None]
        if cands:
            pr, bk = max(cands, key=lambda x: (1 + x[0] / 100) if x[0] > 0 else (1 + 100 / -x[0]))
            best[side] = dict(price=int(pr), book=BOOK_NAMES.get(bk, bk))
    step = max(1, len(pts) // 40)
    spark = [[p["ts"], round(p["nv"], 4) if p["nv"] is not None else None, p["line"]] for p in pts[::step]]
    if spark and spark[-1][0] != n["ts"]: spark.append([n["ts"], round(n["nv"], 4) if n["nv"] is not None else None, n["line"]])
    vig = None
    try:
        if n.get("a") is not None and n.get("b") is not None:
            ip = lambda x: 100 / (x + 100) if x > 0 else -x / (-x + 100)
            vig = round((ip(int(n["a"])) + ip(int(n["b"])) + (ip(int(n["d"])) if n.get("d") is not None else 0) - 1) * 100, 1)
    except Exception:
        vig = None
    return dict(market=market, src=BOOK_NAMES.get(src, src), n_points=len(pts), vig=vig,
                open=dict(line=o["line"], a=o["a"], b=o["b"], nv=o["nv"], ts=o["ts"]),
                now=dict(line=n["line"], a=n["a"], b=n["b"], nv=n["nv"], ts=n["ts"]),
                d_nv_pp=d_nv, d_line=d_line, steam=steam, to=(s1 if to1 else s2) if to1 is not None else None, strength=_strength(d_nv, d_line, sport), tags=tags, best=best, spark=spark,
                tickets=dict(zip((s1, s2), (t1[0] if t1 else None, t2[0] if t2 else None))),
                money=dict(zip((s1, s2), (t1[1] if t1 else None, t2[1] if t2 else None))))


def _steam(pts):
    """Movimiento rápido: ≥ STEAM_PP en ≤ 1 h a la misma línea. Devuelve {pp, side_first, ts} del más grande, o None."""
    best = None
    j = 0
    for i in range(len(pts)):
        while pts[i]["ts"] - pts[j]["ts"] > STEAM_WIN: j += 1
        a, b = pts[j], pts[i]
        if a.get("nv") is None or b.get("nv") is None or a.get("line") != b.get("line"): continue
        d = (b["nv"] - a["nv"]) * 100
        if abs(d) >= STEAM_PP and (best is None or abs(d) > abs(best["pp"])):
            best = dict(pp=round(d, 1), ts=b["ts"], minutes=round((b["ts"] - a["ts"]) / 60))
    return best


def _strength(d_nv, d_line, sport):
    """Fuerza comparable entre mercados: pp de prob. o la línea medida en «umbrales fuertes» (× 3 pp)."""
    a = abs(d_nv) if d_nv is not None else 0.0
    b = abs(d_line) / LINE_STRONG.get(sport, 1.0) * STRONG_PP if d_line else 0.0
    return round(max(a, b), 1)


def _pick_move(pk, mkts):
    """¿El mercado se movió a favor del pick registrado? CLV en vivo = prob. sin vig ahora − prob. implícita de la cuota registrada."""
    m = mkts.get(pk["market"])
    if not m or pk.get("odds") is None or m["now"]["nv"] is None: return None
    first = SIDES[pk["market"]][0]
    if pk["market"] != "ml" and m["now"]["line"] is not None and pk.get("line") is not None:
        ref = float(m["now"]["line"]) if pk["selection"] in ("home", "over") else (-float(m["now"]["line"]) if pk["market"] == "spread" else float(m["now"]["line"]))
        if abs(float(pk["line"]) - ref) > 1e-9:
            return dict(clv_pp=None, note="la línea actual ya no es la del pick")
    nv = m["now"]["nv"] if pk["selection"] == first else 1 - m["now"]["nv"]
    clv = round((nv - am_to_prob(int(pk["odds"]))) * 100, 1)
    return dict(clv_pp=clv, verdict="a_favor" if clv > 0 else "en_contra" if clv < 0 else "igual")


def board(hours=48, now=None, limit=80):
    now = int(now or time.time())
    with history._lock:
        c = history._open()
        if c is None: return dict(games=[], now=now, hours=hours)
        try:
            games = c.execute("SELECT league, eid, sport, start_ts, home, away FROM predictions WHERE start_ts BETWEEN ? AND ? ORDER BY start_ts",
                              (now - 3 * 3600, now + hours * 3600)).fetchall()
        except Exception:
            games = []
        seen = {(g[0], str(g[1])) for g in games}
        try:
            for g in c.execute("SELECT DISTINCT league, eid, sport, start_ts, home, away FROM picks WHERE start_ts BETWEEN ? AND ?",
                               (now - 3 * 3600, now + hours * 3600)).fetchall():
                if (g[0], str(g[1])) not in seen: games.append(g); seen.add((g[0], str(g[1])))
        except Exception:
            pass
        out = []
        for league, eid, sport, start, home, away in games:
            eid = str(eid)
            rows = c.execute("SELECT book, market, side, line, price, ts FROM lines WHERE league=? AND eid=? AND market IN ('ml','spread','total') AND ts<=? ORDER BY ts",
                             (league, eid, max(now, 0) if start is None or start > now else start)).fetchall()
            if not rows: continue
            splits = {}
            for mk, side, t, m in c.execute("SELECT market, side, tickets, money FROM splits WHERE league=? AND eid=? ORDER BY ts", (league, eid)):
                splits.setdefault(mk, {})[side] = (t, m)
            mkts = {}
            for mk in ("ml", "spread", "total"):
                v = _market(rows, mk, splits, sport)
                if v: mkts[mk] = v
            if not mkts: continue
            picks = []
            try:
                from . import revision as RV
                RV._c()      # crea la tabla de estados si aún no existe
                for r in c.execute("SELECT market, selection, line, odds, label, book, type, tier, status FROM picks WHERE league=? AND eid=? AND status<>'ANULADO' AND " + RV.SIN_INVALIDOS + " ORDER BY type='main' DESC",
                                   (league, eid)).fetchall():
                    pk = dict(zip(("market", "selection", "line", "odds", "label", "book", "type", "tier", "status"), r))
                    pk["move"] = _pick_move(pk, mkts)
                    picks.append(pk)
            except Exception:
                pass
            biggest = max((m["strength"] for m in mkts.values()), default=0)
            out.append(dict(league=league, eid=eid, sport=sport, start_ts=start, home=home, away=away, markets=mkts, picks=picks,
                            biggest_pp=biggest, tags=sorted({t for m in mkts.values() for t in m["tags"]}), started=bool(start and start <= now)))
    out.sort(key=lambda g: (g["started"], -g["biggest_pp"]))
    return dict(games=out[:limit], now=now, hours=hours, strong_pp=STRONG_PP)
