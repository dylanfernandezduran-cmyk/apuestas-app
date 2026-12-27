"""Módulo especializado NBA / NHL: props y mercados del partido con historial propio de precios.

Fuentes (todas reales; si una falta, esa columna queda vacía):
- DraftKings vía ESPN (sin llave): líneas principales y alternas «N+» de cada jugador.
- Pinnacle (sin llave): props principales; es el PRECIO JUSTO cuando existe (casa más afinada).
- PropLine (con llave PROPLINE_API_KEY): DraftKings, FanDuel, Bovada, Unibet, PrizePicks, Underdog… (lo guarda cuotas_ext).
Cada precio se guarda sólo cuando cambia (tabla prop_odds) → apertura, actual, cierre (último antes del inicio) y movimiento.
Precio justo: Pinnacle sin margen a la MISMA línea; si no hay, consenso sin margen de 3+ casas a esa línea (rotulado «consenso»).
Sin precio justo no hay EV: nunca se extrapola a otra línea.
"""
from __future__ import annotations

import asyncio, json, statistics, time, zlib
from . import contrato as CT, history

LEAGUES = ("nba", "nhl")
HOURS = 30
DIFF_LINE = {"nba": 1.0, "nhl": 0.5}     # diferencia de línea entre casas que se marca como discrepancia
DIFF_PP = 5.0                            # misma línea, probabilidad distinta en ≥ 5 pp
BOOK_NAMES = {"dk": "DraftKings", "draftkings": "DraftKings", "pin": "Pinnacle", "pinnacle": "Pinnacle", "fanduel": "FanDuel", "bovada": "Bovada",
              "unibet": "Unibet", "prizepicks": "PrizePicks", "underdog": "Underdog", "betmgm": "BetMGM", "caesars": "Caesars", "espnbet": "ESPN BET"}
SRC_NAMES = {"espn": "ESPN (DraftKings)", "pinnacle": "Pinnacle", "propline": "PropLine", "sportsgameodds": "SportsGameOdds"}
BOOK_NAMES.update({"betrivers": "BetRivers", "betparx": "betPARX", "ballybet": "Bally Bet", "hardrock": "Hard Rock", "thescorebet": "theScore Bet", "fanatics": "Fanatics",
                   "bet99": "Bet99", "tonybet": "TonyBet", "onexbet": "1xBet", "sbobet": "SBOBET", "bet105": "bet105", "heritage": "Heritage", "jazzsports": "Jazz Sports",
                   "stoiximan": "Stoiximan", "superbet_ro": "Superbet", "sleeper": "Sleeper", "dabble": "Dabble", "pick6": "Pick6", "parlayplay": "ParlayPlay",
                   "novig": "Novig", "prophetx": "ProphetX", "kalshi": "Kalshi", "polymarket_us": "Polymarket", "smarkets": "Smarkets", "fliff": "Fliff"})
# Qué es cada «casa» de PropLine. Sólo una casa de apuestas con cuota propia puede dar «mejor precio» o votar en el precio justo.
# · fantasía: se eligen 2+ jugadores a premio fijo. PrizePicks y Pick6 mandan SIEMPRE +100: no es una cuota (salían ventajas falsas de +31 %).
# · intercambio: precios de otros usuarios, a veces con centavos de liquidez (hasta +49900).   · sorteo: juegan con monedas de la app, no con dinero.
FANTASIA = {"prizepicks", "pick6", "underdog", "sleeper", "dabble", "parlayplay", "betr", "dst_propbuilder"}
INTERCAMBIO = {"novig", "prophetx", "kalshi", "polymarket", "polymarket_us", "smarkets", "sxbet", "betfair"}
SORTEO = {"fliff", "rebet", "sportzino", "thrillzz", "onyx", "courtside", "elabet"}
# Casas que publican la MISMA cuota (medido el 24-dic-2026 en 8 partidos, 1,500-3,900 props: 86-96 % idénticas): valen un solo voto.
FAMILIA = {"unibet": "kambi", "betparx": "kambi", "betrivers": "kambi", "ballybet": "kambi"}
VIVO_H = {"sportsgameodds": 7}           # horas que sirve la última foto de una fuente (las demás: 3 h)


def tipo(book):
    return "fantasia" if book in FANTASIA else "intercambio" if book in INTERCAMBIO else "sorteo" if book in SORTEO else "casa"


def familia(book):
    return FAMILIA.get(book, book)


def norm(name):
    try:
        from .intel import norm_name
        return norm_name(name)
    except Exception:
        return " ".join(str(name or "").lower().replace(".", " ").split())


def am_dec(a):
    if a is None: return None
    a = float(a)
    return 1 + a / 100 if a >= 100 else 1 + 100 / -a if a <= -100 else None


def _nv(over, under):
    do, du = am_dec(over), am_dec(under)
    if not do or not du: return None
    po, pu = 1 / do, 1 / du
    return po / (po + pu)


def dec_am(d):
    if not d or d <= 1: return None
    return round((d - 1) * 100) if d >= 2 else round(-100 / (d - 1))


# ------------------------------------------------------------------ almacenamiento (sólo cambios)
_last = {}
_seeded = set()


def _seed(league, eid, src):
    """Carga la última cuota guardada de cada clave de este partido. Cada corrida de GitHub Actions es un proceso nuevo:
    sin esto, el «sólo lo que cambió» se olvidaba y se volvía a guardar todo cada 15 min (la base pasó de 100 MB, 21-dic)."""
    k0 = (league, str(eid), src)
    if k0 in _seeded: return
    _seeded.add(k0)
    try:
        with history._lock:
            c = _c()
            if c is None: return
            rows = c.execute("SELECT book, pkey, key, side, line, price FROM prop_odds WHERE league=? AND eid=? AND src=? ORDER BY ts", k0).fetchall()
    except Exception:
        return
    for book, pk, key, side, line, price in rows:
        if line is not None and price is not None: _last[(league, str(eid), src, book, pk, key, side, float(line))] = int(price)


def pin_prop_lines(league, eid):
    """Líneas de props que Pinnacle publicó para el partido: {(jugador_norm, key): {líneas}}."""
    try:
        with history._lock:
            c = _c()
            if c is None: return {}
            rows = c.execute("SELECT DISTINCT pkey, key, line FROM prop_odds WHERE league=? AND eid=? AND src='pinnacle'", (league, str(eid))).fetchall()
    except Exception:
        return {}
    out = {}
    for pk, key, ln in rows:
        if ln is not None: out.setdefault((pk, key), set()).add(float(ln))
    return out


def _c():
    c = history._open()
    if c is None: return None
    c.execute("""CREATE TABLE IF NOT EXISTS prop_odds(league TEXT, eid TEXT, src TEXT, book TEXT, player TEXT, pkey TEXT, aid TEXT, key TEXT,
                 side TEXT, line REAL, price INTEGER, ts INTEGER)""")
    c.execute("CREATE INDEX IF NOT EXISTS ix_prop_odds ON prop_odds(league, eid)")
    c.execute("CREATE TABLE IF NOT EXISTS prop_vivos(league TEXT, eid TEXT, src TEXT, ts INTEGER, claves BLOB, PRIMARY KEY(league, eid, src))")
    return c


def store(league, eid, src, rows, ts=None):
    """rows: [dict(book, player, aid, key, side, line, price)] (price americano). Inserta sólo lo que cambió. -> nº de filas nuevas."""
    ts = int(ts or time.time())
    _seed(league, eid, src)
    ins = []
    for r in rows:
        if r.get("price") is None or r.get("line") is None: continue
        pk = norm(r["player"])
        k = (league, str(eid), src, r["book"], pk, r["key"], r["side"], float(r["line"]))
        if _last.get(k) == int(r["price"]): continue
        _last[k] = int(r["price"])
        ins.append((league, str(eid), src, r["book"], r["player"], pk, r.get("aid"), r["key"], r["side"], float(r["line"]), int(r["price"]), ts))
    if ins or rows:
        with history._lock:
            c = _c()
            if ins: c.executemany("INSERT INTO prop_odds VALUES(?,?,?,?,?,?,?,?,?,?,?,?)", ins)
            # qué props seguía publicando la fuente en esta foto: lo que falte quedó retirado o suspendido y ya no es un precio vigente
            viv = "\n".join(sorted({_clave(r["book"], norm(r["player"]), r["key"], r["side"], r["line"]) for r in rows
                                    if r.get("price") is not None and r.get("line") is not None}))
            c.execute("INSERT OR REPLACE INTO prop_vivos VALUES(?,?,?,?,?)", (league, str(eid), src, ts, zlib.compress(viv.encode(), 6)))
            c.execute("DELETE FROM prop_vivos WHERE ts<?", (ts - 4 * 86400,)); c.commit()
    return len(ins)


def _clave(book, pk, key, side, line): return f"{book}|{pk}|{key}|{side}|{float(line):g}"


def _vivos(league, eid):
    """{fuente: (hora de la última foto, claves publicadas en ella)}."""
    with history._lock:
        c = _c()
        if c is None: return {}
        rs = c.execute("SELECT src, ts, claves FROM prop_vivos WHERE league=? AND eid=?", (league, str(eid))).fetchall()
    return {src: (ts, set(zlib.decompress(z).decode().split("\n"))) for src, ts, z in rs}


def _rows(league, eid):
    with history._lock:
        c = _c()
        if c is None: return []
        return c.execute("SELECT src, book, player, pkey, aid, key, side, line, price, ts FROM prop_odds WHERE league=? AND eid=? ORDER BY ts",
                         (league, str(eid))).fetchall()


# ------------------------------------------------------------------ captura de fuentes sin llave (ESPN/DraftKings y Pinnacle)
def dk_rows(all_props, names):
    """Si hay línea normal (Más/Menos) y alterna «N+» en el mismo número, se queda la normal (no es un movimiento de precio)."""
    out = []
    has_ou = {(str(p["aid"]), p["key"], p["line"]) for p in all_props or [] if p.get("kind") == "ou"}
    for p in all_props or []:
        if p.get("kind") != "ou" and (str(p["aid"]), p["key"], p["line"]) in has_ou: continue
        nm = names.get(str(p["aid"]))
        if not nm: continue
        if p.get("over") is not None:
            out.append(dict(book="draftkings", player=nm, aid=str(p["aid"]), key=p["key"], side="over", line=p["line"], price=p["over"]))
        if p.get("under") is not None:
            out.append(dict(book="draftkings", player=nm, aid=str(p["aid"]), key=p["key"], side="under", line=p["line"], price=p["under"]))
    return out


def pin_rows(pins, aid_of):
    out = []
    for p in pins or []:
        aid = aid_of.get(norm(p["player"]))
        out.append(dict(book="pinnacle", player=p["player"], aid=aid, key=p["key"], side="over", line=p["line"], price=p["over"]))
        out.append(dict(book="pinnacle", player=p["player"], aid=aid, key=p["key"], side="under", line=p["line"], price=p["under"]))
    return out


async def snapshot(now=None):
    """Guarda las líneas de DraftKings (ESPN) y Pinnacle de los partidos NBA/NHL de las próximas 30 h. -> {liga: filas nuevas}."""
    from . import data, props as P, propvalor as PV
    from .market import match_event
    now = now or time.time()
    out = {}
    for league in LEAGUES:
        n = 0
        try:
            gs = await data.list_games(league); gs = gs[0] if isinstance(gs, tuple) else gs
        except Exception:
            gs = []
        gs = [g for g in gs or [] if g.get("state") == "pre" and (data.parse_dt(g.get("date")).timestamp() if data.parse_dt(g.get("date")) else now) <= now + HOURS * 3600]
        try: pins = await PV.pin_props(league)
        except Exception: pins = []
        evs = {}
        for p in pins: evs.setdefault(p["parent"], dict(id=p["parent"], home=p["home"], away=p["away"], start=p["start"]))
        for g in gs:
            try:
                allp = await P.event_props_all(league, g["id"])
                r1, r2 = await asyncio.gather(PV.roster(league, g["home"]["id"]), PV.roster(league, g["away"]["id"]))
            except Exception:
                continue
            names = {str(k): v for k, v in {**r1, **r2}.items()}
            aid_of = {norm(v): k for k, v in names.items()}
            n += store(league, g["id"], "espn", dk_rows(allp, names), now)
            ev, _ = match_event(list(evs.values()), g["home"]["name"], g["away"]["name"], data.parse_dt(g.get("date")))
            if ev: n += store(league, g["id"], "pinnacle", pin_rows([p for p in pins if p["parent"] == ev["id"]], aid_of), now)
        out[league] = n
    return out


# ------------------------------------------------------------------ vista por partido: props
def _series(rows, start_ts, now):
    """rows de UNA (fuente, casa, jugador, clave, lado, línea) ordenadas -> apertura, actual, cierre y movimiento."""
    first, last = rows[0], rows[-1]
    pre = [r for r in rows if r[-1] <= start_ts] if start_ts else rows
    close = pre[-1] if pre and start_ts and now >= start_ts else None
    return dict(open=first[8], now=last[8], close=close[8] if close else None, ts=last[9], n=len(rows))


def _justo(rows):
    """Precio justo del Más: Pinnacle sin margen; si no hay, mediana de casas de verdad con UN voto por casa o familia (mínimo 3). -> (p, texto)."""
    dos = [r for r in rows if r.get("over") and r.get("under")]
    pin = max((r for r in dos if r["book"] == "pinnacle"), key=lambda r: r["over"]["ts"], default=None)
    if pin: return _nv(pin["over"]["now"], pin["under"]["now"]), "Pinnacle"
    votos = {}
    for r in dos:
        if r["tipo"] != "casa": continue
        p = _nv(r["over"]["now"], r["under"]["now"])
        if p is not None: votos.setdefault(familia(r["book"]), []).append(p)
    if len(votos) < 3: return None, None
    return statistics.median(statistics.median(v) for v in votos.values()), f"consenso de {len(votos)} casas"


def _mejor(rows, side, fair):
    """Mejor cuota con la misma regla que los picks (contrato.elegir): sólo casas de verdad, y el precio debe respaldarlo otra casa.
    El EV sólo se calcula si hay precio justo; `respaldo` False = ninguna otra casa confirma esa cuota (la pantalla lo dice)."""
    p = fair if side == "over" else (1 - fair if fair is not None else None)
    of = []
    for r in rows:
        if not r.get(side) or r["tipo"] != "casa" or r["book"] == "pinnacle": continue
        d = am_dec(r[side]["now"])
        if d and (p is None or abs(1 / d - p) <= CT.BRECHA_MAX): of.append((r[side]["now"], r["name"]))
    e = CT.elegir(of)
    if not e: return None
    d = am_dec(e["price"])
    return dict(book=e["book"].split(" (")[0], price=e["price"], ev=round((p * d - 1) * 100, 2) if p else None, fair=dec_am(1 / p) if p else None, respaldo=e["respaldo"])


def props_view(league, eid, start_ts=None, now=None):
    now = now or time.time()
    viv = _vivos(league, eid) if not start_ts or now < start_ts else {}       # ya empezado: se muestran apertura y cierre, no precios vigentes
    by, retirados = {}, 0
    for r in _rows(league, eid):
        src, book, player, pk, aid, key, side, line, price, ts = r
        by.setdefault((pk, key, line), {}).setdefault((src, book), {}).setdefault(side, []).append(r)
    players = {}
    for (pk, key, line), books in by.items():
        for (src, book), sides in books.items():
            if src in viv:
                foto, claves = viv[src]
                sides = {sd: rs for sd, rs in sides.items() if now - foto <= VIVO_H.get(src, 3) * 3600 and _clave(book, pk, key, sd, line) in claves}
                if not sides: retirados += 1; continue
            P = players.setdefault((pk, key), dict(player=None, aid=None, key=key, lines={}))
            any_r = next(iter(sides.values()))[0]
            P["player"] = P["player"] or any_r[2]; P["aid"] = P["aid"] or any_r[4]
            row = dict(src=src, book=book, name=BOOK_NAMES.get(book, book), tipo=tipo(book))
            for side, rs in sides.items(): row[side] = _series(rs, start_ts, now)
            P["lines"].setdefault(line, []).append(row)
    out = []
    for (pk, key), P in players.items():
        # línea principal: la que más casas distintas tienen con los dos lados (si no, la que más casas tienen)
        def score(item):
            _, rows = item
            f = lambda q: len({familia(r["book"]) for r in q if r["tipo"] == "casa"})
            return (f(r for r in rows if r.get("over") and r.get("under")), f(rows), len(rows))
        main_line, rows = max(P["lines"].items(), key=score)
        fair, fair_src = _justo(rows)
        best = {sd: b for sd in ("over", "under") for b in [_mejor(rows, sd, fair)] if b}
        alts = []
        for line, rs in sorted(P["lines"].items()):
            if line == main_line: continue
            o = [(am_dec(r["over"]["now"]), r) for r in rs if r.get("over") and r["tipo"] == "casa"]
            o = [x for x in o if x[0]]
            if o:
                d, r = max(o, key=lambda x: x[0])
                alts.append(dict(line=line, book=r["name"], over=r["over"]["now"], n_books=len({familia(x["book"]) for x in rs if x["tipo"] == "casa"})))
        mv = None
        ref = next((r for r in rows if r.get("over") and r["over"]["n"] > 1 and r["tipo"] == "casa"), None)
        if ref: mv = dict(book=ref["name"], open=ref["over"]["open"], now=ref["over"]["now"])
        out.append(dict(player=P["player"], aid=P["aid"], key=key, line=main_line, books=rows, fair=round(fair, 4) if fair is not None else None,
                        fair_src=fair_src, best=best, alts=alts[:8], move=mv, n_books=len({familia(r["book"]) for r in rows if r["tipo"] == "casa"})))
    pes = lambda b: (b["ev"] if b["ev"] is not None else -99) - (0 if b["respaldo"] else 50)          # primero lo que otra casa confirma
    out.sort(key=lambda x: (-max([pes(b) for b in x["best"].values()] or [-999]), x["player"] or ""))
    return out


def discrepancies(league, view):
    """Diferencias entre casas o proveedores en la MISMA apuesta: línea distinta, precio distinto a la misma línea, o la misma casa
    leída por dos proveedores con datos distintos (uno de los dos está viejo o roto)."""
    out = []
    for x in view:
        # misma línea, distinta probabilidad
        nv = [(b["name"] + ("" if b["src"] != "propline" else " (PropLine)"), _nv(b["over"]["now"], b["under"]["now"]))
              for b in x["books"] if b.get("over") and b.get("under") and b["tipo"] == "casa"]
        nv = [(n, p) for n, p in nv if p is not None]
        if len(nv) >= 2:
            hi, lo = max(nv, key=lambda t: t[1]), min(nv, key=lambda t: t[1])
            if (hi[1] - lo[1]) * 100 >= DIFF_PP:
                out.append(dict(kind="precio", player=x["player"], key=x["key"], line=x["line"],
                                text=f"{hi[0]} da {round(100 * hi[1])}% al Más y {lo[0]} {round(100 * lo[1])}% (misma línea {x['line']:g})."))
        # misma casa, dos proveedores
        dk = [b for b in x["books"] if b["book"] == "draftkings"]
        if len(dk) == 2 and dk[0].get("over") and dk[1].get("over") and dk[0]["over"]["now"] != dk[1]["over"]["now"]:
            out.append(dict(kind="proveedor", player=x["player"], key=x["key"], line=x["line"],
                            text=f"DraftKings según {SRC_NAMES.get(dk[0]['src'])}: {dk[0]['over']['now']:+d}; según {SRC_NAMES.get(dk[1]['src'])}: {dk[1]['over']['now']:+d}."))
    return out


def line_shopping(league, eid):
    """Misma jugador y estadística con líneas principales distintas entre casas (≥ 1 punto en NBA, ≥ 0.5 en NHL)."""
    thr = DIFF_LINE.get(league, 1.0)
    rows = _rows(league, eid)
    last = {}
    for src, book, player, pk, aid, key, side, line, price, ts in rows:
        if side != "over" or tipo(book) != "casa": continue
        last.setdefault((pk, key), {}).setdefault((src, book), {})[line] = (player, price)
    out = []
    for (pk, key), books in last.items():
        mains = {}
        for sb, lines in books.items():
            # la línea principal de cada casa: la de precio más cercano a −110
            line = min(lines, key=lambda l: abs((am_dec(lines[l][1]) or 2) - 1.91))
            mains[sb] = (line, lines[line][0])
        vals = [v[0] for v in mains.values()]
        if len(vals) >= 2 and max(vals) - min(vals) >= thr:
            lo = min(mains.items(), key=lambda kv: kv[1][0]); hi = max(mains.items(), key=lambda kv: kv[1][0])
            out.append(dict(kind="linea", player=lo[1][1], key=key,
                            text=f"Línea {lo[1][0]:g} en {BOOK_NAMES.get(lo[0][1], lo[0][1])} y {hi[1][0]:g} en {BOOK_NAMES.get(hi[0][1], hi[0][1])}: "
                                 f"el Más es más fácil en la primera y el Menos en la segunda."))
    return out


# ------------------------------------------------------------------ vista por partido: mercados del juego (líneas, periodos, totales por equipo)
GAME_MK = {"ml": "Ganador", "spread": "Hándicap / puck line", "total": "Total", "tt_home": "Total del local", "tt_away": "Total del visitante"}
PERIODS = {"nba": ["q1", "q2", "q3", "q4", "h1", "h2"], "nhl": ["p1", "p2", "p3"]}
PER_ES = {"q1": "1er cuarto", "q2": "2º cuarto", "q3": "3er cuarto", "q4": "4º cuarto", "h1": "1ª mitad", "h2": "2ª mitad",
          "p1": "1er periodo", "p2": "2º periodo", "p3": "3er periodo"}
AN_NAMES = {"an68": "DraftKings", "an69": "FanDuel", "an75": "BetMGM", "an123": "Caesars", "an71": "BetRivers", "an79": "bet365",
            "an2988": "Fanatics", "an247": "Unibet", "pin": "Pinnacle"}


def game_view(league, eid, start_ts=None, now=None):
    """Partido completo con la tabla común `lines` (Pinnacle + casas de Action Network) y periodos/totales por equipo de las fuentes
    con llave (`ext_odds`: PropLine, etc.). Para cada mercado y lado: apertura, actual, cierre, movimiento y mejor momio."""
    now = now or time.time()
    out = {}
    with history._lock:
        c = history._open()
        if c is None: return {}
        L = c.execute("SELECT book, market, side, line, price, ts FROM lines WHERE league=? AND eid=? AND market IN ('ml','spread','total') ORDER BY ts",
                      (league, str(eid))).fetchall()
        try:
            E = c.execute("SELECT provider, book, market, side, line, price, ts FROM ext_odds WHERE league=? AND eid=? ORDER BY ts",
                          (league, str(eid))).fetchall()
        except Exception:
            E = []
    def add(period, mk, side, book, line, price_dec, ts):
        M = out.setdefault(period, {}).setdefault(mk, {}).setdefault(side, {})
        b = M.setdefault(book, [])
        b.append((ts, line, price_dec))
    for book, mk, side, line, price, ts in L:
        if book in ("an15", "an30"): continue
        if not CT.dudosa(book): add("partido", mk, side, AN_NAMES.get(book, book), line, am_dec(price), ts)
    for prov, book, mk, side, line, price, ts in E:
        if tipo(book) != "casa": continue
        per, _, m = mk.partition(":") if ":" in mk else ("partido", "", mk)
        add(per, m, side, (BOOK_NAMES.get(book, book) + ("" if prov == "propline" else f" ({prov})")), line, price, ts)
    res = {}
    for per, mks in out.items():
        for mk, sides in mks.items():
            for side, books in sides.items():
                rows = []
                for book, pts in books.items():
                    pre = [p for p in pts if not start_ts or p[0] <= start_ts]
                    rows.append(dict(book=book, open=dict(line=pts[0][1], dec=round(pts[0][2], 3) if pts[0][2] else None),
                                     now=dict(line=pts[-1][1], dec=round(pts[-1][2], 3) if pts[-1][2] else None),
                                     close=(dict(line=pre[-1][1], dec=round(pre[-1][2], 3) if pre[-1][2] else None) if start_ts and now >= start_ts and pre else None)))
                # mejor momio a la línea más común (no se comparan momios de líneas distintas)
                lines = [r["now"]["line"] for r in rows]
                common = max(set(lines), key=lines.count) if lines else None
                same = [r for r in rows if r["now"]["line"] == common and r["now"]["dec"] and r["book"] != "Pinnacle"]
                best = max(same, key=lambda r: r["now"]["dec"]) if same else None
                res.setdefault(per, {}).setdefault(mk, {})[side] = dict(books=rows, line=common,
                                                                          best=dict(book=best["book"], dec=best["now"]["dec"]) if best else None)
    return res


# ------------------------------------------------------------------ CLV de los props registrados
def props_clv(league, eid, start_ts):
    """Para cada prop con valor registrado: precio tomado contra el cierre de la misma casa y línea (fotos propias)."""
    out = []
    with history._lock:
        c = history._open()
        if c is None: return out
        try:
            picks = c.execute("SELECT player, key, side, line, price, book, status FROM prop_picks WHERE league=? AND eid=?", (league, str(eid))).fetchall()
        except Exception:
            picks = []
    if not picks: return out
    rows = _rows(league, eid)
    for player, key, side, line, price, book, status in picks:
        pk = norm(player)
        rs = [r for r in rows if r[3] == pk and r[5] == key and r[6] == side and r[7] == line and BOOK_NAMES.get(r[1], r[1]).lower() == str(book or "").lower()
              and (not start_ts or r[9] <= start_ts)]
        close = rs[-1][8] if rs else None
        clv = None
        if close is not None and price is not None:
            clv = round(100 * ((1 / am_dec(close)) - (1 / am_dec(price))), 2)      # pp a favor si el cierre quedó más caro
        out.append(dict(player=player, key=key, side=side, line=line, price=price, book=book, close=close, clv_pp=clv, status=status))
    return out


async def view(league, eid):
    from . import data
    start = None
    try:
        gs = await data.list_games(league); gs = gs[0] if isinstance(gs, tuple) else gs
        g = next((x for x in gs or [] if str(x.get("id")) == str(eid)), None)
        st = data.parse_dt(g.get("date")) if g else None
        start = int(st.timestamp()) if st else None
    except Exception:
        g = None
    pv = props_view(league, eid, start)
    disc = discrepancies(league, pv) + line_shopping(league, eid)
    srcs = sorted({b["src"] for x in pv for b in x["books"]})
    return dict(league=league, eid=str(eid), start_ts=start, props=pv, discrepancies=disc[:40], game=game_view(league, eid, start),
                clv=props_clv(league, eid, start), sources=[SRC_NAMES.get(s, s) for s in srcs], periods=PERIODS.get(league, []),
                period_names=PER_ES, market_names=GAME_MK, updated=int(time.time()),
                note=("Precio justo = Pinnacle sin margen a la misma línea; si no hay, consenso sin margen de 3+ casas distintas (rotulado). "
                      "Sin precio justo no se calcula EV; «sin respaldo» = ninguna otra casa confirma esa cuota. Apps de fantasía (PrizePicks, Underdog…), "
                      "de sorteo y de intercambio no cuentan como casa. Apertura y cierre = primera y última foto propia antes del inicio."))
