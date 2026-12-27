"""Price shopping: para cada partido de las próximas 36 h y cada apuesta (ganador, hándicap, total a la línea de Pinnacle):
precio justo de Pinnacle sin margen, cuota de CADA casa a la misma línea, EV por casa, mejor cuota, diferencia de precio,
cuota mínima con valor («deja de tener valor por debajo de…»), y si Pinnacle se movió en contra desde que abrió.
También revisa los picks registrados que siguen pendientes: ¿todavía hay una casa que pague lo mínimo, o ya no?
Datos: tabla común `lines` (Pinnacle + casas de Action Network) y fuentes con llave (`ext_odds`). Nada se inventa:
una casa a más de 12 pp del precio justo se descarta (dato cruzado o roto), igual que en los picks.
Dos filtros más para no anunciar valor donde no lo hay:
  · vigencia: sólo cuentan precios que la casa seguía publicando hace 90 min o menos (tabla `seen`; si no hay registro, la hora del último cambio)
  · respaldo: si la mejor casa paga más de 3 % sobre la segunda, nadie más respalda ese precio; se enseña aparte y no cuenta como valor.
Los dos y la cuota mínima (1.60) son los del contrato central (contrato.py): hasta el 24-dic-2026 esta pantalla usaba 2 h, 5 % y ninguna cuota
mínima, y anunciaba «CON VALOR» precios que el contrato no aprueba.
Es una comparación de precios: aprobar un pick exige además alineación, movimiento y vigencia (ver revision.py)."""
from __future__ import annotations

import time
from . import contrato as CT, history

# sin el BetMGM de Action Network (contrato.DUDOSAS); el de PropLine sí entra, por su propia fuente
BOOKS = {"an68": "DraftKings", "an69": "FanDuel", "an123": "Caesars", "an71": "BetRivers", "an79": "bet365",
         "an2988": "Fanatics", "an247": "Unibet"}
MAX_GAP = 0.12
NICE = {"draftkings": "DraftKings", "fanduel": "FanDuel", "betmgm": "BetMGM", "caesars": "Caesars", "betrivers": "BetRivers", "bovada": "Bovada",
        "betonline": "BetOnline", "lowvig": "LowVig", "espnbet": "ESPN BET", "bet365": "bet365", "fanatics": "Fanatics", "unibet": "Unibet"}
PROV = {"theoddsapi": "The Odds API", "oddslink": "OddsLink", "sportwizzard": "SportWizzard", "betstack": "BetStack", "bettingdata": "Betting Data", "propline": "PropLine", "therundown": "TheRundown"}
SKIP_EXT = ("pinnacle", "betstack")      # Pinnacle es la referencia; «betstack» es consenso, no una casa
MOVE_PP = 2.0
MAX_AGE = CT.EDAD_MAX    # s: después de esto el precio ya no se usa
MK_ES = {"ml": "Ganador", "spread": "Hándicap", "total": "Total"}


def _dec(a):
    a = float(a); return 1 + a / 100 if a > 0 else 1 + 100 / -a


def _am(d):
    if not d or d <= 1: return None
    return round((d - 1) * 100) if d >= 2 else round(-100 / (d - 1))


def _need(league, mk, side):
    try:
        from .reporte import need_ev
        return need_ev(league, {"ml": "ML", "spread": "Spread", "total": "Total"}[mk], side)
    except Exception:
        return 2.0


def _separar(books):
    """books ordenados de mejor a peor -> (confirmados, por_confirmar, respaldo). Decide contrato.elegir: la misma regla que aprueba los picks."""
    r = CT.elegir([(b["price"], b["book"]) for b in books])
    if not r: return [], [], False
    n = len(r["descartados"])
    return books[n:], books[:n], r["respaldo"]


def _falta(best, respaldo, move):
    """Qué le falta a un precio con valor para cumplir los candados de precio del contrato; None si no le falta nada."""
    if _dec(best["price"]) < CT.DEC_MIN - 1e-9: return f"paga {_dec(best['price']):.2f} y se exige una cuota de {CT.DEC_MIN:.2f} o más"
    if not respaldo: return "ninguna otra casa respalda ese precio"
    if move is not None and move <= -MOVE_PP: return "Pinnacle se movió en contra desde que abrió"
    return None


def game_prices(c, league, eid, sport, now):
    rows = c.execute("SELECT book, market, side, line, price, ts FROM lines WHERE league=? AND eid=? AND market IN ('ml','spread','total') ORDER BY ts",
                     (league, str(eid))).fetchall()
    last, first = {}, {}
    for book, mk, side, line, price, ts in rows:
        k = (book, mk, side); last[k] = (line, price, ts); first.setdefault(k, (line, price, ts))
    try:
        ext = c.execute("SELECT provider, book, market, side, line, price, ts FROM ext_odds WHERE league=? AND eid=? AND market IN ('ml','spread','total') ORDER BY ts",
                        (league, str(eid))).fetchall()
    except Exception:
        ext = []
    extl = {}
    for prov, book, mk, side, line, price, ts in ext:
        if book in SKIP_EXT: continue
        extl[(f"{book}·{prov}", mk, side)] = (line, _am(price), ts)
    seen = history.seen_map(c, league, eid)

    def visto(bk, mk, side, line, ts):
        b0, _, pv = bk.partition("·")
        return max(ts, seen.get((pv or "lines", b0, mk, side, float(line or 0)), 0))

    out = []
    for mk, s1, s2 in (("ml", "home", "away"), ("spread", "home", "away"), ("total", "over", "under")):
        a, b = last.get(("pin", mk, s1)), last.get(("pin", mk, s2))
        if not a or not b: continue
        dr = last.get(("pin", "ml", "draw")) if mk == "ml" else None
        if mk == "ml" and sport == "futbol" and not dr: continue
        ref = [visto("pin", mk, sd, x[0], x[2]) for sd, x in ((s1, a), (s2, b), ("draw", dr)) if x]
        if now - min(ref) > MAX_AGE: continue            # sin Pinnacle vigente no hay precio justo
        tot = 1 / _dec(a[1]) + 1 / _dec(b[1]) + (1 / _dec(dr[1]) if dr else 0)
        for side, mine in ((s1, a), (s2, b)):
            p = (1 / _dec(mine[1])) / tot
            line = mine[0]
            need = _need(league, mk, side)
            books = []
            for (bk, m, sd), (ln, pr, ts) in list(last.items()) + list(extl.items()):
                if m != mk or sd != side or bk == "pin" or pr is None: continue
                if bk not in BOOKS and "·" not in bk: continue
                if mk != "ml" and (ln is None or abs(ln - line) > 1e-9): continue
                if abs(1 / _dec(pr) - p) > MAX_GAP: continue
                t = visto(bk, mk, side, ln, ts)
                if now - t > MAX_AGE: continue
                ev = (p * _dec(pr) - 1) * 100
                if "·" in bk:
                    b0, pv = bk.split("·", 1); name = f"{NICE.get(b0, b0)} ({PROV.get(pv, pv)})"
                else:
                    name = BOOKS.get(bk, bk)
                books.append(dict(book=name, price=int(pr), ev=round(ev, 2), age_min=round((now - t) / 60)))
            if not books: continue
            books.sort(key=lambda x: -x["ev"])
            books, dudosos, respaldo = _separar(books)
            best = books[0]
            dmin = (1 + need / 100) / p
            o0 = first.get(("pin", mk, side)); o1 = first.get(("pin", mk, s2 if side == s1 else s1))
            move = None
            if o0 and o1 and (mk == "ml" or o0[0] == line):
                p0 = (1 / _dec(o0[1])) / (1 / _dec(o0[1]) + 1 / _dec(o1[1]) + (1 / _dec(dr[1]) if dr else 0))
                move = round((p - p0) * 100, 1)
            falta = _falta(best, respaldo, move) if best["ev"] >= need else None
            label = (f"{'Local' if side == 'home' else 'Visitante'}" if mk == "ml" else
                     f"{'Local' if side == 'home' else 'Visitante'} {line:+g}" if mk == "spread" else f"{'Más' if side == 'over' else 'Menos'} de {line:g}")
            out.append(dict(market=mk, market_es=MK_ES[mk], side=side, line=line if mk != "ml" else None, label=label,
                            p_fair=round(p, 4), fair=_am(1 / p), pin_price=int(mine[1]), pin_age_min=round((now - min(ref)) / 60),
                            best=best, books=books[:8], por_confirmar=dudosos[:3], gap_pp=round((p - 1 / _dec(best["price"])) * 100, 2), need=need,
                            min_price=_am(dmin), falta=falta,
                            status=("confirmar" if falta else "valor" if best["ev"] >= need else "cerca" if best["ev"] > 0 else "sin_valor"),
                            pin_move_pp=move, against=bool(move is not None and move <= -MOVE_PP)))
    return out


def board(now=None, hours=36):
    now = now or time.time()
    games, picks = [], []
    with history._lock:
        c = history._open()
        if c is None: return dict(games=[], picks=[])
        try:
            P = c.execute("SELECT league, eid, sport, start_ts, home, away FROM predictions WHERE start_ts>? AND start_ts<=? ORDER BY start_ts",
                          (int(now), int(now + hours * 3600))).fetchall()
        except Exception:
            P = []
        for lg, eid, sport, st, h, a in P:
            opp = game_prices(c, lg, eid, sport, now)
            if opp: games.append(dict(league=lg, eid=str(eid), start_ts=st, home=h, away=a, opps=opp))
        # picks registrados pendientes: ¿sigue habiendo una casa que pague lo mínimo con valor?
        try:
            R = c.execute("SELECT league, eid, market, selection, line, odds, book, tier, label, start_ts, id FROM picks WHERE status='PENDIENTE' AND start_ts>?",
                          (int(now),)).fetchall()
        except Exception:
            R = []
    idx = {(g["league"], g["eid"], o["market"], o["side"], o["line"]): o for g in games for o in g["opps"]}
    from . import revision as RV
    est = RV.ultimos()
    for lg, eid, mk, sel, line, odds, book, tier, label, st, pid in R:
        e = (est.get(pid) or {}).get("estado")
        if e == CT.INVALIDADO: continue      # nació de un precio falso o sin Pinnacle: no hay nada que confirmar
        o = idx.get((lg, str(eid), mk, sel, line if mk != "ml" else None))
        if not o: continue
        picks.append(dict(league=lg, eid=str(eid), label=label, tier=tier, odds=odds, book=book, start_ts=st, estado=e, now_best=o["best"], min_price=o["min_price"],
                          still=o["status"] == "valor", against=o["against"], pin_move_pp=o["pin_move_pp"]))
    allo = [dict(g=dict(league=x["league"], eid=x["eid"], home=x["home"], away=x["away"], start_ts=x["start_ts"]), **o) for x in games for o in x["opps"]]
    allo.sort(key=lambda o: -o["best"]["ev"])
    return dict(updated=int(now), n_games=len(games), top=allo[:40], picks=picks,
                counts=dict(valor=sum(1 for o in allo if o["status"] == "valor"), confirmar=sum(1 for o in allo if o["status"] == "confirmar"),
                            cerca=sum(1 for o in allo if o["status"] == "cerca"), total=len(allo)),
                note="Precio justo = Pinnacle sin margen (fútbol: con el empate). EV por casa a la MISMA línea. «Mínimo» = cuota por debajo de la cual ya no hay valor. "
                     "Casas a más de 12 pp del justo se descartan (dato cruzado). Compara precios: no es un pick aprobado.")
