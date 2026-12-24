"""Evaluación continua: detecta cuándo algo deja de rendir y prueba los cambios en simulación antes de activarlos.

1) DEGRADACIÓN. Cada serie (todos los picks, cada nivel, cada mercado, cada señal, props de NBA) se compara partido a partido con lo que prometía
   Pinnacle. Como esto se recalcula cada pocos minutos, un valor p normal daría falsas alarmas: se usa un detector de e-valores, válido aunque se
   mire todo el tiempo. x = p − resultado: si nada empeoró, su media es ≤ 0 y el detector no crece. Alarma = 20 × número de series vigiladas.
2) SIMULACIÓN. `senales_log` guarda, antes de cada partido, TODAS las opciones evaluadas (no sólo los picks) con lo que decía cada señal. Los cambios
   candidatos se escriben en CAMBIOS con su criterio ANTES de tener datos, y sólo se miden con partidos posteriores a su registro.
3) CANDADO. Cumplir el criterio sólo deja el cambio en «listo para revisión». Nada se activa solo: `HUELLA` es la firma de las reglas vigentes y
   tests/test_evidencia.py falla si alguien cambia una regla de decisión sin pasar por aquí.
"""
from __future__ import annotations

import hashlib
import json
import math
import time

import numpy as np

from . import evidencia as EV, history
from .odds import am_to_prob

LAM = (.1, .25, .5)
AVISO, MIN_SERIE = 20.0, 30
CAMBIOS = (
    dict(id="sin-bloqueo-publico", nombre="Quitar el bloqueo «contra el público»", desde="2026-12-25", tipo="regla", senales=("publico",), margen=.03,
         hipotesis="El lado con 35 % o menos de las apuestas no acierta 3 puntos menos de lo que dice Pinnacle: el bloqueo sobra.",
         motivo="La regla salió del récord hasta el 4-dic (30 % contra 44 %). Después: 59 % contra 51 % en 49 picks, y 55.3 % contra 55.8 % al seguirla en 1,920 lecturas de todos los partidos."),
    dict(id="sin-bloqueo-mercado", nombre="Quitar el bloqueo «la línea o el dinero en contra»", desde="2026-12-25", tipo="regla", senales=("movimiento", "rlm"), margen=.03,
         hipotesis="El lado contra el que se movió la línea o el dinero no acierta 3 puntos menos de lo que dice Pinnacle.",
         motivo="El precio que se compara ya trae ese movimiento; fuera de muestra la señal no mejora a Pinnacle."),
    dict(id="totales-movimiento", nombre="Ajustar los totales con el movimiento de línea", desde="2026-12-25", tipo="peso", senales=("movimiento",), market="total", peso=.263,
         hipotesis="Con el total ya movido, el lado al que se movió acierta más de lo que dice Pinnacle.",
         motivo="57.0 % contra 49.7 % en 342 totales, pero no pasa la corrección por comparaciones múltiples (p ajustado 0.15)."),
    dict(id="handicap-lesiones", nombre="Ajustar el hándicap con las bajas", desde="2026-12-25", tipo="peso", senales=("lesiones",), market="spread", peso=.205,
         hipotesis="El equipo con dos bajas menos que el rival cubre más de lo que dice Pinnacle.",
         motivo="55.7 % contra 50.1 % en 287 hándicaps, sin pasar la corrección (p ajustado 0.38)."),
    dict(id="sin-bloqueo-visitante", nombre="Quitar el bloqueo del visitante en fútbol", desde="2026-12-25", tipo="regla", senales=(), grupo=("futbol", "ml", "away"), margen=.03,
         hipotesis="El visitante en fútbol no gana 3 puntos menos de lo que dice Pinnacle: el bloqueo por récord (learn.py) sobra.",
         motivo="El récord lo bloquea solo desde antes de esta auditoría, por un ROI de −29.7 % en 61 picks. No pasa la corrección (p ajustado 0.45) y en 394 partidos ganó 28.9 % contra 31.3 %."),
)
MIN_CAMBIO, FUTIL = 300, 1500


# ---------------------------------------------------------------- firma de las reglas vigentes
def politica():
    """Las reglas de las que depende que un pick se apruebe. Cambiar cualquiera cambia la firma."""
    from . import contrato as CT, learn as LR, quality as Q, reporte as RP
    n = lambda v: sorted(map(str, v)) if isinstance(v, (set, frozenset)) else [n(x) for x in v] if isinstance(v, (list, tuple)) else {str(k): n(x) for k, x in sorted(v.items(), key=lambda z: str(z[0]))} if isinstance(v, dict) else v
    f = lambda m, ks: {k: n(getattr(m, k)) for k in ks if hasattr(m, k)}
    return dict(calidad=f(Q, ("CONTRARIAN_MAX", "MIN_PRESENT", "MIN_AGREE", "MAX_AGAINST", "MARKET_SIGNALS", "LEAN_MIN_P")) | dict(INFO_ONLY=sorted(Q.INFO_ONLY)), record=f(LR, ("MIN_N", "PRIOR_N", "Z")),
                contrato={k: n(v) for k, v in sorted(vars(CT).items()) if k.isupper() and isinstance(v, (int, float, str, tuple, set, frozenset, dict))},
                ev={f"{lg}|{m}|{s}": RP.need_ev(lg, m, s) for lg in ("nba", "nhl", "nfl", "eng.1", "atp") for m, s in (("ML", "home"), ("Spread", "away"), ("Total", "over"), ("Total", "under"))})


def huella(): return hashlib.sha1(json.dumps(politica(), sort_keys=True, default=str).encode()).hexdigest()[:12]
HUELLA = "8302e40d5f07"       # reglas del 24-dic-2026 (#110). Antes de cambiarla: registrar el cambio en CAMBIOS, simularlo y que el usuario lo apruebe


# ---------------------------------------------------------------- registro previo al partido
MK = {"Ganador": "ml", "ML": "ml", "Hándicap": "spread", "Spread": "spread", "Total": "total"}


def _c():
    c = history._open()
    if c is None: return None
    c.execute("""CREATE TABLE IF NOT EXISTS senales_log(league TEXT, eid TEXT, market TEXT, side TEXT, line REAL, start_ts INTEGER, ts INTEGER, p_nv REAL, price INTEGER, book TEXT,
                 ev REAL, ok INTEGER, v TEXT, PRIMARY KEY(league, eid, market, side))""")
    c.execute("CREATE TABLE IF NOT EXISTS vigilancia(clave TEXT, ts INTEGER, estado TEXT, n INTEGER, e REAL, detalle TEXT)")
    return c


def log(out, options, now=None):
    """Guarda cada opción evaluada con lo que decía cada señal. Al empezar el partido queda congelada: el WHERE impide tocarla después."""
    from . import data
    now = int(now or time.time()); g = out.get("game") or {}; st = data.parse_dt(g.get("date")); st = int(st.timestamp()) if st else None; n = 0
    if not st or now >= st: return 0
    with history._lock:
        c = _c()
        if c is None: return 0
        for o in options or []:
            mk = MK.get(o.get("market")); v = {s["key"]: {"a_favor": 1, "en_contra": -1}.get(s["verdict"], 0) for s in (o.get("analysis") or {}).get("signals") or [] if s["verdict"] != "sin_dato"}
            if not mk or o.get("p_nv") is None or o.get("price") is None or not v or o.get("side") == "draw": continue
            c.execute("""INSERT INTO senales_log VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?) ON CONFLICT(league, eid, market, side) DO UPDATE SET line=excluded.line, start_ts=excluded.start_ts, ts=excluded.ts,
                         p_nv=excluded.p_nv, price=excluded.price, book=excluded.book, ev=excluded.ev, ok=excluded.ok, v=excluded.v WHERE excluded.ts < senales_log.start_ts""",
                      (g.get("league"), str(g.get("id")), mk, o.get("side"), None if mk == "ml" or o.get("line") is None else float(o["line"]), st, now, o["p_nv"], int(o["price"]), o.get("book"), o.get("ev_pin"), int(bool(o.get("ok"))), json.dumps(v, separators=(",", ":")))); n += 1
        c.commit()
    return n


# ---------------------------------------------------------------- detectores válidos aunque se miren a diario
def _por_partido(F):
    """[(ts, partido, x)] → media de x por partido, en orden: los picks de un mismo partido cuentan una vez."""
    d = {}
    for t, g, x in sorted(F, key=lambda f: (f[0], str(f[1]))): d.setdefault(g, [t, []])[1].append(x)
    return [(t, float(np.clip(sum(v) / len(v), -1, 1))) for t, v in d.values()]


def e_final(xs):
    """e-valor de «la media es ≤ 0»: 20 equivale a p = 0.05, pero sirve aunque se revise después de cada partido."""
    x = np.asarray(xs, float)
    return float(np.mean([math.exp(min(np.log1p(l * x).sum(), 700)) for l in LAM])) if len(x) else 1.0


def detector(P):
    """CUSUM de e-valores: se reinicia mientras todo va bien y crece si la media reciente es > 0. → (valor, desde cuándo)."""
    M = [1.0] * len(LAM); D = [None] * len(LAM)
    for t, x in P:
        for i, l in enumerate(LAM):
            if M[i] <= 1.0: M[i], D[i] = 1.0, t
            M[i] = min(M[i] * (1 + l * x), 1e12)
    i = int(np.argmax(M)) if P else 0
    return float(np.mean(M)), D[i] if P and M[i] > 1 else None


def _fam(lg): return "Fútbol" if "." in str(lg) else str(lg).upper()
LADO = {"home": "local", "away": "visitante", "over": "Más", "under": "Menos", "draw": "empate"}
MER = {"ml": "ganador", "spread": "hándicap", "total": "total"}


def series(picks, props=()):
    """{clave: (nombre, métrica, [(ts, partido, x, y, p)])}. `acierto`: x = p − y. `precio`: x = lo que Pinnacle se movió en contra (en décimas de probabilidad)."""
    S = {}
    def mete(k, nom, met, r, x, y, p): S.setdefault((k, met), (nom, []))[1].append((r["start_ts"], EV._pid(r), x, y, p))
    for r in picks:
        p = EV._ref(r)
        if r.get("status") not in EV.GAN + EV.PER or p is None or EV.cruzado(r): continue
        y = float(r["status"] in EV.GAN); G = [("todos", "Todos los picks"), ("nivel:" + (r.get("tier") or "legado"), {"valor": "Picks con valor", "inclinacion": "Inclinaciones", "seguro": "Sugerencias"}.get(r.get("tier"), "Picks de antes de los niveles"))]
        if r.get("market") in MER: G.append((f"mercado:{_fam(r['league'])}|{r['market']}|{r['selection']}", f"{_fam(r['league'])}, {MER[r['market']]} {LADO.get(r['selection'], r['selection'])}"))
        for k, n in G:
            mete(k, n, "acierto", r, p - y, y, p)
            if r.get("clv") is not None and float(r["clv"]) > -900 and r.get("odds") is not None: m = float(r["clv"]) / 100 + am_to_prob(float(r["odds"])) - p; mete(k, n, "precio", r, float(np.clip(-10 * m, -1, 1)), m, 0.0)
        for k, x in EV.lecturas(r).items():
            if x in ("a_favor", "en_contra"): s = x == "a_favor"; q, z = (p, y) if s else (1 - p, 1 - y); mete("senal:" + k, "Señal: " + _nom(k), "acierto", r, q - z, z, q)
    for r in props:
        if r["status"] in ("GANADO", "PERDIDO") and r["p_pin"]: y = float(r["status"] == "GANADO"); mete("props:nba", "Props de NBA", "acierto", r, r["p_pin"] - y, y, r["p_pin"])
    return S


def _nom(k):
    from .autopsia import SIGNAL_NAMES
    return SIGNAL_NAMES.get(k, k)


def degradacion(S):
    V = {k: v for k, v in S.items() if len({f[1] for f in v[1]}) >= MIN_SERIE}; tope = AVISO * max(len(V), 1); out = []
    for (k, met), (nom, F) in V.items():
        P = _por_partido([f[:3] for f in F]); e, d = detector(P); m = float(np.mean([f[3] - f[4] for f in F])); u = F and sorted(F)[-60:]
        out.append(dict(clave=k, nombre=nom, metrica=met, n=len(F), partidos=len(P), dif=round(100 * m, 2), dif_reciente=round(100 * float(np.mean([f[3] - f[4] for f in u])), 2), e=round(e, 1), desde=d if e >= AVISO else None, estado="degradado" if e >= tope else "vigilar" if e >= AVISO else "estable"))
    return sorted(out, key=lambda x: (-x["e"], x["clave"])), tope


def _finales(c):
    from .confianza import _final
    return _final(c)


def simular(c, now=None):
    """Cada cambio candidato, sólo con partidos que empezaron después de registrarlo."""
    from .confianza import outcome
    fin = _finales(c); L = []
    for lg, eid, mk, sd, ln, st, ts, p, price, book, ev, ok, v in c.execute("SELECT * FROM senales_log WHERE ts<start_ts ORDER BY start_ts"):
        f = fin.get((lg, str(eid)))
        if not f or f[0] == "tenis" and mk != "ml": continue
        y = outcome(mk, sd, ln, f[1], f[2], f[0] == "futbol")
        if y is not None: L.append(dict(g=f"{lg}|{eid}", sp=f[0], mk=mk, sd=sd, st=st, p=p, y=float(y), v=json.loads(v)))
    out = []
    for x in CAMBIOS:
        t0 = _utc(x["desde"]); R = [r for r in L if r["st"] >= t0]; P = []; n = 0; D = []
        if x["tipo"] == "regla":
            for r in R:
                if any(r["v"].get(s) == -1 for s in x["senales"]) or (r["sp"], r["mk"], r["sd"]) == x.get("grupo"): P.append((r["st"], r["g"], r["y"] - r["p"] + x["margen"])); D.append(r["y"] - r["p"]); n += 1
            P = _por_partido(P); e = e_final([a for _, a in P]); efecto = round(100 * float(np.mean(D)), 1) if D else None
        else:
            lr = 0.0
            for r in R:
                s = r["v"].get(x["senales"][0], 0)
                if r["mk"] != x["market"] or r["sd"] not in ("home", "over") or not s: continue
                q = 1 / (1 + math.exp(-(math.log(r["p"] / (1 - r["p"])) + x["peso"] * s))); lr += math.log(q / r["p"] if r["y"] else (1 - q) / (1 - r["p"])); D.append((r["y"] - r["p"]) * s); P.append((r["st"], 0)); n += 1
            e = math.exp(min(lr, 700)); efecto = round(100 * float(np.mean(D)), 1) if D else None
        tope = AVISO * len(CAMBIOS); est = "listo para revisión" if len(P) >= MIN_CAMBIO and e >= tope else "descartado" if len(P) >= FUTIL and e < 1 else "en simulación"
        out.append(dict({k: x[k] for k in ("id", "nombre", "desde", "tipo", "hipotesis", "motivo")}, n=n, partidos=len(P), minimo=MIN_CAMBIO, efecto=efecto, e=round(e, 2), tope=tope, estado=est))
    return out


def _utc(d):
    import calendar
    return calendar.timegm(time.strptime(d, "%Y-%m-%d"))


def run(now=None, escribir=True):
    """Tablero de vigilancia. Sólo inserta en `vigilancia` cuando una serie o un cambio pasa a otro estado; el historial no se reescribe."""
    now = int(now or time.time())
    with history._lock:
        c = _c()
        if c is None: return dict(series=[], cambios=[], nuevas=[], historial=[])
        q = lambda s: (lambda cur: [dict(zip([d[0] for d in cur.description], r)) for r in cur.fetchall()])(c.execute(s)); hay = lambda t: c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (t,)).fetchone()
        picks = q("SELECT * FROM picks WHERE graded_at IS NOT NULL AND start_ts>100000") if hay("picks") else []
        props = q("SELECT id,league,eid,start_ts,status,p_pin FROM prop_picks WHERE league='nba'") if hay("prop_picks") else []
        D, tope = degradacion(series(picks, props)); C = simular(c, now) if hay("predictions") else []; prev = {}
        for k, e in c.execute("SELECT clave, estado FROM vigilancia ORDER BY ts"): prev[k] = e
        nuevas = []
        for k, est, n, e, nom, neutro in [(f"{x['clave']}|{x['metrica']}", x["estado"], x["n"], x["e"], x["nombre"] + (" (precio)" if x["metrica"] == "precio" else ""), "estable") for x in D] + [("cambio|" + x["id"], x["estado"], x["n"], x["e"], x["nombre"], "en simulación") for x in C]:
            if prev.get(k, neutro) == est: continue
            if escribir: c.execute("INSERT INTO vigilancia VALUES(?,?,?,?,?,?)", (k, now, est, n, e, nom))
            nuevas.append(dict(clave=k, nombre=nom, estado=est, n=n))
        if escribir: c.commit()
        H = q("SELECT * FROM vigilancia ORDER BY ts DESC LIMIT 30"); reg = c.execute("SELECT COUNT(*), COUNT(DISTINCT league||eid) FROM senales_log").fetchone()
    return dict(series=D, cambios=C, nuevas=nuevas, historial=H, tope=tope, aviso=AVISO, registro=dict(opciones=reg[0], partidos=reg[1]), reglas=dict(huella=huella(), igual=huella() == HUELLA), now=now,
                nota="Nada se activa solo: un cambio que cumple su criterio queda «listo para revisión» y lo decide el usuario.")


def avisar(nuevas):
    """Sólo lo que pide una decisión: una serie degradada o un cambio que cumplió (o ya no puede cumplir) su criterio."""
    import os
    p = os.environ.get("ALMACEN_REVISIONES"); L = [dict(modelo=x["nombre"], n=x["n"], umbral="vigilancia", veredicto=x["estado"]) for x in nuevas if x["estado"] in ("degradado", "listo para revisión", "descartado")]
    if not p or not L: return 0
    prev = json.load(open(p)) if os.path.exists(p) else []
    json.dump(prev + L, open(p, "w"), ensure_ascii=False)
    return len(L)
