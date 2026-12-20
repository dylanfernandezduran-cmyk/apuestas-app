"""Confidence Score NRNM (v2): qué tan SÓLIDA es la evidencia de una oportunidad. NO es la probabilidad de ganar.

Componentes (pesos fijados de antemano, antes de ver resultados; suman 100):
  pinnacle     20  hay precio de Pinnacle a la misma línea (referencia de precio justo)
  precio_real  10  la cuota es de una casa real donde se puede apostar (no un consenso)
  valor        20  EV contra Pinnacle: ≥ lo exigido = 20 · positivo pero menor = 10 · negativo = 0 (incluye la brecha cuota vs justa)
  mercado      15  movimiento del mercado: a favor = 15 · sin dirección = 8 · en contra = 0
  alineaciones 15  confirmadas = 15 · proyectadas = 10 · sin dato = 7 · duda/baja clave sin confirmar = 0 (NHL: porteros)
  historial    10  récord real del tipo de apuesta: probado positivo = 10 · sin prueba = 5 · negativo = 0
  datos        10  frescura del precio de Pinnacle (≤ 3 h: 5) + cobertura de casas (≥ 4: 5)
Grupos: alta ≥ 70 · media 45-69 · baja < 45.

Uso: SÓLO se registra y se mide (tabla conf_log, la última foto ANTES del inicio). No filtra picks hasta que la validación fuera de
muestra muestre que los grupos se distinguen en acierto contra lo esperado, ROI o CLV.
"""
from __future__ import annotations

import json, math, random, time
from . import history

W = dict(pinnacle=20, precio_real=10, valor=20, mercado=15, alineaciones=15, historial=10, datos=10)
LABELS = dict(pinnacle="Precio de Pinnacle", precio_real="Casa real", valor="Valor contra el precio justo", mercado="Movimiento del mercado",
              alineaciones="Alineaciones y lesiones", historial="Historial de este tipo de apuesta", datos="Frescura y cobertura de datos")
MK = {"Ganador": "ml", "Hándicap": "spread", "Total": "total"}


def bucket(score):
    return "alta" if score >= 70 else "media" if score >= 45 else "baja"


def _move(opt):
    if opt.get("market_against"): return "en_contra"
    for s in ((opt.get("analysis") or {}).get("signals") or []):
        if s.get("key") in ("movimiento", "rlm", "steam") and s.get("verdict") == "a_favor": return "a_favor"
    return "neutral"


def _lineups(out):
    """-> (estado, detalle) con lo que ya trajo la sección de información (ESPN + RotoWire + CBS + DailyFaceoff). Sin dato: 'sin_dato'."""
    it = out.get("intel") or {}
    sides = it.get("sides") or {}
    if not isinstance(sides, dict) or not sides: return "sin_dato", "Sin información de alineaciones"
    key_doubt = [p.get("name") for s in sides.values() for p in (s.get("players") or []) if p.get("key") and p.get("bucket") in ("doubt", "prob", "gtd")]
    if key_doubt: return "duda_clave", "Duda clave: " + ", ".join(key_doubt[:3])
    gs = [((s.get("goalie") or {}).get("status")) for s in sides.values() if s.get("goalie")]
    if gs:
        if all(g == "confirmed" for g in gs): return "confirmadas", "Porteros confirmados"
        return "proyectadas" if all(g in ("confirmed", "likely", "expected") for g in gs) else "sin_dato", "Porteros sin confirmar"
    ls = [s.get("lineup") for s in sides.values()]
    if ls and all(l == "confirmed" for l in ls): return "confirmadas", "Alineaciones confirmadas"
    if ls and all(l in ("confirmed", "expected", "likely") for l in ls if l): return ("proyectadas", "Alineaciones proyectadas") if any(ls) else ("sin_dato", "Sin alineación publicada")
    return "sin_dato", "Sin alineación publicada"


def _data(out, now):
    mk = out.get("market") or {}
    h = ((mk.get("history") or {}).get("lines") or {})
    last = 0
    for m in h.values():
        for side in (m.get("pin") or {}).values():
            if side: last = max(last, side[-1][0])
    fresh = bool(last) and (now - last) <= 3 * 3600
    n_books = len([b for b in (mk.get("books") or []) if b.get("kind") in (None, "book")]) if isinstance(mk.get("books"), list) else 0
    return fresh, n_books, last


def score(out, opt, now=None):
    """opt: opción principal del Reporte (dict completo, antes de recortar). -> dict(score, bucket, comps)."""
    now = now or time.time()
    comps = []
    def add(k, pts, val, det):
        comps.append(dict(key=k, label=LABELS[k], points=pts, max=W[k], value=val, detail=det))
    pin = opt.get("ev_pin") is not None and opt.get("p_nv") is not None and opt.get("nv_src", "Pinnacle") == "Pinnacle"
    add("pinnacle", W["pinnacle"] if pin else 0, pin, "Sí" if pin else "Sin precio de Pinnacle a esta línea")
    real = opt.get("book_real", True) and bool(opt.get("book"))
    add("precio_real", W["precio_real"] if real else 0, real, opt.get("book") or "—")
    ev, need = opt.get("ev_pin"), opt.get("need") or 0
    pv = W["valor"] if (ev is not None and ev >= need) else (10 if (ev is not None and ev > 0) else 0)
    add("valor", pv, ev, "—" if ev is None else f"EV {ev:+.1f}% (se exige {need:.1f}%)")
    mv = _move(opt)
    add("mercado", {"a_favor": 15, "neutral": 8, "en_contra": 0}[mv], mv, {"a_favor": "A favor", "neutral": "Sin dirección clara", "en_contra": "En contra"}[mv])
    ls, ld = _lineups(out)
    add("alineaciones", {"confirmadas": 15, "proyectadas": 10, "sin_dato": 7, "duda_clave": 0}[ls], ls, ld)
    seg = opt.get("segment") or {}
    est = seg.get("estado")
    ph = 10 if (est == "probado" and (seg.get("units") or 0) > 0) else 0 if est == "negativo" else 5
    add("historial", ph, est, f"{seg.get('record', '—')} · {seg.get('units', 0):+}u" if seg else "Sin historial")
    fresh, nb, last = _data(out, now)
    add("datos", (5 if fresh else 0) + (5 if nb >= 4 else 0), dict(fresh=fresh, books=nb), f"Pinnacle {'al día' if fresh else 'sin actualizar en 3 h'} · {nb} casas")
    sc = sum(c["points"] for c in comps)
    return dict(score=sc, bucket=bucket(sc), comps=comps, version=2)


# ------------------------------------------------------------------ registro (última foto ANTES del inicio)
def _c():
    c = history._open()
    if c is None: return None
    c.execute("""CREATE TABLE IF NOT EXISTS conf_log(league TEXT, eid TEXT, market TEXT, side TEXT, line REAL, start_ts INTEGER, ts INTEGER,
                 score INTEGER, bucket TEXT, comps TEXT, p_nv REAL, price INTEGER, book TEXT, ev_pin REAL, tier TEXT,
                 PRIMARY KEY(league, eid, market, side, line))""")
    return c


def log(out, options, now=None):
    """Guarda/actualiza la puntuación de cada opción principal mientras el partido no empieza. Después del inicio no se toca."""
    from . import data
    now = int(now or time.time())
    g = out.get("game") or {}
    st = data.parse_dt(g.get("date"))
    st = int(st.timestamp()) if st else None
    if not st or now >= st: return 0
    n = 0
    with history._lock:
        c = _c()
        if c is None: return 0
        for o in options or []:
            mk = MK.get(o.get("market"))
            if not mk or not o.get("conf") or o.get("price") is None: continue
            line = float(o["line"]) if o.get("line") is not None and mk != "ml" else -999.0
            c.execute("""INSERT INTO conf_log VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?) ON CONFLICT(league, eid, market, side, line) DO UPDATE SET
                         ts=excluded.ts, score=excluded.score, bucket=excluded.bucket, comps=excluded.comps, p_nv=excluded.p_nv, price=excluded.price,
                         book=excluded.book, ev_pin=excluded.ev_pin, tier=excluded.tier WHERE excluded.ts < conf_log.start_ts""",
                      (g.get("league"), str(g.get("id")), mk, o.get("side"), line, st, now, o["conf"]["score"], o["conf"]["bucket"],
                       json.dumps({x["key"]: x["points"] for x in o["conf"]["comps"]}), o.get("p_nv"), int(o["price"]), o.get("book"), o.get("ev_pin"),
                       o.get("tier")))
            n += 1
        c.commit()
    return n


# ------------------------------------------------------------------ evaluación fuera de muestra
EPS = 1e-4
MAX_GAP_BOOK = 0.12


def _am_dec(a):
    a = float(a); return 1 + a / 100 if a > 0 else 1 + 100 / -a


def outcome(mk, side, line, fh, fa):
    """1 gana · 0 pierde · None push/no aplica."""
    if mk == "ml":
        if fh == fa: return None
        return int((fh > fa) == (side == "home"))
    if mk == "spread":
        m = (fh - fa) if side == "home" else (fa - fh)
        v = m + line
        return None if v == 0 else int(v > 0)
    if mk == "total":
        v = (fh + fa) - line
        return None if v == 0 else int((v > 0) == (side == "over"))
    return None


def _closing_nv(c, lg, eid, mk, side, line, st):
    other = {"home": "away", "away": "home", "over": "under", "under": "over"}.get(side)
    last = {}
    for s_, ln, pr in c.execute("SELECT side, line, price FROM lines WHERE league=? AND eid=? AND book='pin' AND market=? AND ts<=? ORDER BY ts",
                                (lg, eid, mk, st)):
        if mk != "ml" and (ln is None or abs((ln if s_ in ("home", "over") else (-ln if mk == "spread" else ln)) - (line if side in ("home", "over") else (-line if mk == "spread" else line))) > 1e-6):
            continue
        last[s_] = pr
    if side in last and other in last:
        a, b = 1 / _am_dec(last[side]), 1 / _am_dec(last[other]); return a / (a + b)
    return None


def _stats(rows):
    n = len(rows)
    if not n: return dict(n=0)
    ys = [r["y"] for r in rows]; ps = [r["p"] for r in rows]
    roi = [(_am_dec(r["price"]) - 1) if r["y"] else -1.0 for r in rows]
    clv = [r["clv"] for r in rows if r["clv"] is not None]
    def ci(xs):
        if len(xs) < 10: return None
        random.seed(13); bs = sorted(sum(xs[random.randrange(len(xs))] for _ in xs) / len(xs) for _ in range(1000))
        return [round(bs[25], 3), round(bs[975], 3)]
    diff = [y - p for y, p in zip(ys, ps)]
    return dict(n=n, acierto=round(100 * sum(ys) / n, 1), esperado=round(100 * sum(ps) / n, 1),
                acierto_vs_esperado=round(100 * sum(diff) / n, 1), ic95_vs_esperado=[round(100 * x, 1) for x in ci(diff)] if ci(diff) else None,
                brier=round(sum((p - y) ** 2 for p, y in zip(ps, ys)) / n, 4),
                logloss=round(-sum(y * math.log(min(max(p, EPS), 1 - EPS)) + (1 - y) * math.log(1 - min(max(p, EPS), 1 - EPS)) for p, y in zip(ps, ys)) / n, 4),
                roi=round(100 * sum(roi) / n, 1), ic95_roi=[round(100 * x, 1) for x in ci(roi)] if ci(roi) else None,
                clv_pp=round(100 * sum(clv) / len(clv), 2) if clv else None, clv_n=len(clv))


def _final(c):
    out = {}
    try:
        q = c.execute("SELECT league, eid, sport, final_home, final_away, games_home, games_away FROM predictions WHERE final_home IS NOT NULL").fetchall()
    except Exception:
        q = [r + (None, None) for r in c.execute("SELECT league, eid, sport, final_home, final_away FROM predictions WHERE final_home IS NOT NULL").fetchall()]
    for lg, eid, sport, fh, fa, gh, ga in q:
        out[(lg, str(eid))] = (sport, fh, fa, gh, ga)
    return out


def evaluate(now=None):
    """Resultados por grupo de confianza con lo registrado ANTES del inicio (conf_log)."""
    with history._lock:
        c = _c()
        if c is None: return dict(n=0)
        fin = _final(c)
        rows = []
        for lg, eid, mk, side, line, st, ts, sc, bk, comps, p_nv, price, book, ev, tier in c.execute("SELECT * FROM conf_log"):
            f = fin.get((lg, str(eid)))
            if not f or p_nv is None or price is None: continue
            sport, fh, fa, gh, ga = f
            if sport == "tenis" and mk != "ml":
                if gh is None: continue
                fh, fa = gh, ga
            y = outcome(mk, side, line if mk != "ml" else None, fh, fa)
            if y is None: continue
            cl = _closing_nv(c, lg, str(eid), mk, side, line, st)
            rows.append(dict(bucket=bk, y=y, p=p_nv, price=price, clv=(cl - 1 / _am_dec(price)) if cl is not None else None, ev=ev, mk=mk, lg=lg))
    return dict(n=len(rows), por_grupo={b: _stats([r for r in rows if r["bucket"] == b]) for b in ("alta", "media", "baja")},
                con_valor=_stats([r for r in rows if (r["ev"] or -99) > 0]), sin_valor=_stats([r for r in rows if (r["ev"] or -99) <= 0]))


def retro(max_days=60, now=None):
    """Reconstrucción histórica PARCIAL con lo que sí quedó guardado antes del inicio (tabla lines): Pinnacle, mejor casa de EE. UU.,
    EV, movimiento de Pinnacle (apertura → 3 h antes) y cobertura. Alineaciones e historial no se pueden reconstruir sin usar el futuro:
    se ponen en su valor neutral (7 y 5). Momento de decisión: 3 h antes del inicio."""
    from .reporte import need_ev
    now = now or time.time()
    AN = ("an68", "an69", "an75", "an123", "an71", "an79", "an2988", "an247")
    rows = []
    with history._lock:
        c = history._open()
        if c is None: return dict(n=0)
        fin = _final(c)
        preds = c.execute("SELECT league, eid, start_ts, sport FROM predictions WHERE final_home IS NOT NULL AND start_ts>=?",
                          (int(now - max_days * 86400),)).fetchall()
        for lg, eid, st, sport in preds:
            T = st - 3 * 3600
            L = c.execute("SELECT book, market, side, line, price, ts FROM lines WHERE league=? AND eid=? AND ts<=? AND market IN ('ml','spread','total') ORDER BY ts",
                          (lg, str(eid), T)).fetchall()
            if not L: continue
            last, first = {}, {}
            for book, mk, side, line, price, ts in L:
                k = (book, mk, side); last[k] = (line, price, ts); first.setdefault(k, (line, price, ts))
            f = fin.get((lg, str(eid)))
            if not f: continue
            _, fh, fa, gh, ga = f
            for mk, s1, s2 in (("ml", "home", "away"), ("spread", "home", "away"), ("total", "over", "under")):
                a, b = last.get(("pin", mk, s1)), last.get(("pin", mk, s2))
                if not a or not b: continue
                pa, pb = 1 / _am_dec(a[1]), 1 / _am_dec(b[1])
                dr = last.get(("pin", "ml", "draw")) if mk == "ml" else None
                if mk == "ml" and f[0] == "futbol" and not dr: continue          # fútbol: sin empate no se puede quitar el margen bien
                pd = 1 / _am_dec(dr[1]) if dr else 0.0
                for side, mine, opp in ((s1, a, b), (s2, b, a)):
                    p_nv = (1 / _am_dec(mine[1])) / (pa + pb + pd)
                    line = mine[0]
                    # mismo filtro que los picks: una casa a más de 12 pp del precio justo es un dato cruzado o roto
                    books = [(k[0], v) for k, v in last.items() if k[0] in AN and k[1] == mk and k[2] == side and (mk == "ml" or v[0] == line)
                             and abs(1 / _am_dec(v[1]) - p_nv) <= MAX_GAP_BOOK]
                    if not books: continue
                    bk, (bl, bp, bts) = max(books, key=lambda x: _am_dec(x[1][1]))
                    ev = (p_nv * _am_dec(bp) - 1) * 100
                    need = need_ev(lg, {"ml": "ML", "spread": "Spread", "total": "Total"}[mk], side)
                    o0 = first.get(("pin", mk, side)); o1 = first.get(("pin", mk, s2 if side == s1 else s1))
                    mv = "neutral"
                    if o0 and o1:
                        p0 = (1 / _am_dec(o0[1])) / (1 / _am_dec(o0[1]) + 1 / _am_dec(o1[1]))
                        same_line = mk == "ml" or o0[0] == line
                        if same_line and p_nv - p0 >= 0.02: mv = "a_favor"
                        elif same_line and p0 - p_nv >= 0.02: mv = "en_contra"
                    nb = len({k[0] for k in last if k[0] in AN and k[1] == mk})
                    sc = W["pinnacle"] + W["precio_real"] + (20 if ev >= need else 10 if ev > 0 else 0) + {"a_favor": 15, "neutral": 8, "en_contra": 0}[mv] \
                        + 7 + 5 + (5 if T - mine[2] <= 3 * 3600 else 0) + (5 if nb >= 4 else 0)
                    ffh, ffa = (gh, ga) if (f[0] == "tenis" and mk != "ml" and gh is not None) else (fh, fa)
                    if f[0] == "tenis" and mk != "ml" and gh is None: continue
                    y = outcome(mk, side, line if mk != "ml" else None, ffh, ffa)
                    if y is None: continue
                    cl = _closing_nv(c, lg, str(eid), mk, side, line, st)
                    rows.append(dict(bucket=bucket(sc), y=y, p=p_nv, price=bp, ev=ev, mv=mv, lg=lg, mk=mk, book=bk, sport=f[0],
                                     clv=(cl - 1 / _am_dec(bp)) if cl is not None else None))
    return dict(n=len(rows), nota="Reconstrucción parcial: alineaciones e historial en valor neutral; decisión 3 h antes del inicio; precio = mejor casa de EE. UU.",
                por_grupo={b: _stats([r for r in rows if r["bucket"] == b]) for b in ("alta", "media", "baja")},
                por_movimiento={m: _stats([r for r in rows if r["mv"] == m]) for m in ("a_favor", "neutral", "en_contra")},
                con_valor=_stats([r for r in rows if r["ev"] > 0]), sin_valor=_stats([r for r in rows if r["ev"] <= 0]))
