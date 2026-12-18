"""Laboratorio NRNM · Fútbol · Goles (1X2 y Más/Menos 2.5).

Pregunta: ¿un modelo de goles con datos públicos aporta información que el precio de cierre de Pinnacle no tenga?

Datos (reales, gratis): football-data.co.uk, temporadas 2021-22 a 2025-26 de Premier, LaLiga, Serie A, Bundesliga y Ligue 1.
Resultados finales y momios de CIERRE de Pinnacle (PSCH/PSCD/PSCA, PC>2.5/PC<2.5). Se descargan al correr (no se versionan).

Modelos candidatos (definidos ANTES de ver resultados; criterios de aceptación abajo):
  M0  base: promedio de goles local/visitante de la liga (Poisson).
  M1  Poisson ataque/defensa (Maher) con decaimiento temporal exp(−ξ·días) — ξ elegido SÓLO con temporadas de entrenamiento.
  M2  M1 + corrección Dixon-Coles (ρ) para marcadores bajos, ρ estimado en entrenamiento.
  MKT mercado: cierre de Pinnacle sin margen (normalización proporcional).
  BL  mezcla logística mercado+modelo (log-odds), pesos ajustados en entrenamiento: prueba de «información adicional».

Validación: walk-forward cronológico. Cada jornada (fecha) se predice SÓLO con partidos anteriores. Entrenamiento/ajuste de
hiperparámetros: 2021-22 a 2023-24. Prueba fuera de muestra: 2024-25 y 2025-26 (no se toca nada después de verla).
Métricas: log-loss y RPS (1X2), Brier (Más 2.5), calibración por deciles, IC 95% por bootstrap de la diferencia contra el mercado.

Criterios de aceptación (fijados antes): un modelo sólo se integra si en PRUEBA (a) mejora a M0 y (b) la mezcla BL mejora al
mercado con IC 95% de la diferencia de log-loss totalmente por debajo de 0. Si no, se documenta como experimento fallido.
"""
from __future__ import annotations

import csv, io, json, math, os, random, sys, urllib.request
from datetime import datetime

LEAGUES = {"E0": "Premier", "SP1": "LaLiga", "I1": "Serie A", "D1": "Bundesliga", "F1": "Ligue 1"}
SEASONS = ["2122", "2223", "2324", "2425", "2526"]
TRAIN, TEST = {"2122", "2223", "2324"}, {"2425", "2526"}
DATA = os.environ.get("FD_DIR", "/tmp/fd")
MAXG = 10


# ------------------------------------------------------------------ datos
def load():
    rows = []
    for s in SEASONS:
        for l in LEAGUES:
            p = os.path.join(DATA, f"{l}_{s}.csv")
            if not os.path.exists(p):
                os.makedirs(DATA, exist_ok=True)
                urllib.request.urlretrieve(f"https://football-data.co.uk/mmz4281/{s}/{l}.csv", p)
            txt = open(p, encoding="utf-8-sig", errors="ignore").read()
            for r in csv.DictReader(io.StringIO(txt)):
                try:
                    d = datetime.strptime(r["Date"], "%d/%m/%Y" if len(r["Date"]) == 10 else "%d/%m/%y")
                    hg, ag = int(r["FTHG"]), int(r["FTAG"])
                    ph, pd, pa = float(r["PSCH"]), float(r["PSCD"]), float(r["PSCA"])
                    po, pu = float(r["PC>2.5"]), float(r["PC<2.5"])
                    oh, od, oa = float(r["PSH"]), float(r["PSD"]), float(r["PSA"])   # apertura (primer momio publicado)
                except (KeyError, ValueError):
                    continue
                if min(ph, pd, pa, po, pu, oh, od, oa) <= 1.0: continue          # momio faltante o inválido: el partido no entra
                rows.append(dict(lg=l, season=s, date=d, home=r["HomeTeam"], away=r["AwayTeam"], hg=hg, ag=ag, odds=(ph, pd, pa), ou=(po, pu), open=(oh, od, oa)))
    rows.sort(key=lambda r: (r["date"], r["lg"]))
    return rows


def devig(odds):
    q = [1 / o for o in odds]; s = sum(q); return [x / s for x in q]


# ------------------------------------------------------------------ modelos
def pois(k, m):
    return math.exp(-m) * m ** k / math.factorial(k)


def score_matrix(mh, ma, rho=0.0):
    M = [[pois(i, mh) * pois(j, ma) for j in range(MAXG)] for i in range(MAXG)]
    if rho:
        M[0][0] *= 1 - mh * ma * rho; M[0][1] *= 1 + mh * rho; M[1][0] *= 1 + ma * rho; M[1][1] *= 1 - rho
        s = sum(map(sum, M)); M = [[x / s for x in row] for row in M]
    return M


def markets(M):
    h = sum(M[i][j] for i in range(MAXG) for j in range(MAXG) if i > j)
    d = sum(M[i][i] for i in range(MAXG))
    o = sum(M[i][j] for i in range(MAXG) for j in range(MAXG) if i + j > 2)
    return [h, d, 1 - h - d], o


def fit_maher(hist, ref_date, xi, iters=25):
    """Ataque/defensa por equipo + ventaja de local, con pesos exp(−ξ·días). Ajuste por puntos fijos (MLE Poisson)."""
    teams = {r["home"] for r in hist} | {r["away"] for r in hist}
    w = [math.exp(-xi * (ref_date - r["date"]).days) for r in hist]
    att = {t: 1.0 for t in teams}; dfn = {t: 1.0 for t in teams}; home = 1.3
    for _ in range(iters):
        na = {t: 0.0 for t in teams}; da = {t: 0.0 for t in teams}
        for r, wi in zip(hist, w):
            na[r["home"]] += wi * r["hg"]; da[r["home"]] += wi * home * dfn[r["away"]]
            na[r["away"]] += wi * r["ag"]; da[r["away"]] += wi * dfn[r["home"]]
        att = {t: (na[t] + 1) / (da[t] + 1) for t in teams}          # +1: encogimiento leve hacia 1
        nd = {t: 0.0 for t in teams}; dd = {t: 0.0 for t in teams}
        for r, wi in zip(hist, w):
            nd[r["away"]] += wi * r["hg"]; dd[r["away"]] += wi * home * att[r["home"]]
            nd[r["home"]] += wi * r["ag"]; dd[r["home"]] += wi * att[r["away"]]
        dfn = {t: (nd[t] + 1) / (dd[t] + 1) for t in teams}
        hn = sum(wi * r["hg"] for r, wi in zip(hist, w)); hd = sum(wi * att[r["home"]] * dfn[r["away"]] for r, wi in zip(hist, w))
        home = hn / hd if hd else 1.3
    return att, dfn, home


# ------------------------------------------------------------------ métricas
def ll3(p, y):
    return -math.log(max(p[y], 1e-12))


def rps(p, y):
    c = [p[0], p[0] + p[1]]; o = [1.0 if y <= 0 else 0.0, 1.0 if y <= 1 else 0.0]
    return sum((a - b) ** 2 for a, b in zip(c, o)) / 2


def logit(p):
    p = min(max(p, 1e-6), 1 - 1e-6); return math.log(p / (1 - p))


def blend3(pm, pk, a, b):
    """Mezcla en log-espacio: p ∝ pk^a · pm^b (a,b ajustados en entrenamiento)."""
    z = [math.exp(a * math.log(max(x, 1e-9)) + b * math.log(max(y, 1e-9))) for x, y in zip(pk, pm)]
    s = sum(z); return [x / s for x in z]


def boot_ci(diffs, n=2000, seed=7):
    rnd = random.Random(seed); m = len(diffs); out = []
    for _ in range(n):
        out.append(sum(diffs[rnd.randrange(m)] for _ in range(m)) / m)
    out.sort(); return out[int(0.025 * n)], out[int(0.975 * n)]


# ------------------------------------------------------------------ walk-forward
RHOS = (-0.15, -0.1, -0.05, 0.0, 0.05)


def run(xi=0.0019, window_days=730):
    """Walk-forward: el modelo se ajusta cada SEMANA sólo con partidos anteriores al lunes de esa semana y predice esa semana."""
    from datetime import timedelta
    rows = load()
    by_lg = {}
    for r in rows: by_lg.setdefault(r["lg"], []).append(r)
    preds = []
    for lg, rs in by_lg.items():
        weeks = {}
        for r in rs: weeks.setdefault(r["date"] - timedelta(days=r["date"].weekday()), []).append(r)
        for wk in sorted(weeks):
            hist = [r for r in rs if r["date"] < wk and (wk - r["date"]).days <= window_days]
            if len(hist) < 200: continue
            att, dfn, home = fit_maher(hist, wk, xi)
            bh = sum(r["hg"] for r in hist) / len(hist); ba = sum(r["ag"] for r in hist) / len(hist)
            p0, o0 = markets(score_matrix(bh, ba))
            for r in weeks[wk]:
                if r["home"] not in att or r["away"] not in att: continue
                mh = att[r["home"]] * dfn[r["away"]] * home; ma = att[r["away"]] * dfn[r["home"]]
                y = 0 if r["hg"] > r["ag"] else 1 if r["hg"] == r["ag"] else 2
                d = dict(lg=lg, season=r["season"], y=y, over=1 if r["hg"] + r["ag"] > 2 else 0, M0=p0, o0=o0, MKT=devig(r["odds"]), OPEN=devig(r["open"]), oK=devig(r["ou"])[0])
                d["M1"], d["o1"] = markets(score_matrix(mh, ma))
                d["byrho"] = {rho: markets(score_matrix(mh, ma, rho)) for rho in RHOS}
                preds.append(d)
    return preds


def set_rho(P, rho):
    for p in P: p["M2"], p["o2"] = p["byrho"][rho]
    return P


def summarize(preds, a=None, b=None):
    out = {}
    for split, ss in (("entrenamiento", TRAIN), ("prueba", TEST)):
        P = [p for p in preds if p["season"] in ss]
        if not P: continue
        res = dict(n=len(P))
        for m in ("M0", "M1", "M2", "MKT"):
            res[m] = dict(logloss=round(sum(ll3(p[m], p["y"]) for p in P) / len(P), 4), rps=round(sum(rps(p[m], p["y"]) for p in P) / len(P), 4))
        for m, k in (("M0", "o0"), ("M1", "o1"), ("M2", "o2"), ("MKT", "oK")):
            res[m]["brier_mas25"] = round(sum((p[k] - p["over"]) ** 2 for p in P) / len(P), 4)
        if a is not None:
            bl = [blend3(p["M2"], p["MKT"], a, b) for p in P]
            res["BL"] = dict(logloss=round(sum(ll3(q, p["y"]) for q, p in zip(bl, P)) / len(P), 4),
                             rps=round(sum(rps(q, p["y"]) for q, p in zip(bl, P)) / len(P), 4))
            d = [ll3(q, p["y"]) - ll3(p["MKT"], p["y"]) for q, p in zip(bl, P)]
            res["BL_vs_MKT_logloss"] = dict(dif=round(sum(d) / len(d), 5), ic95=[round(x, 5) for x in boot_ci(d)])
        if "ao" in OPENFIT:
            ao, bo = OPENFIT["ao"], OPENFIT["bo"]
            res["APERTURA"] = dict(logloss=round(sum(ll3(p["OPEN"], p["y"]) for p in P) / len(P), 4))
            blo = [blend3(p["M2"], p["OPEN"], ao, bo) for p in P]
            do = [ll3(q, p["y"]) - ll3(p["OPEN"], p["y"]) for q, p in zip(blo, P)]
            res["BL_apertura_vs_apertura_logloss"] = dict(dif=round(sum(do) / len(do), 5), ic95=[round(x, 5) for x in boot_ci(do)], peso_modelo=bo)
            # ¿el cierre se mueve HACIA el modelo? (fuente de CLV): correlación del movimiento apertura→cierre con (modelo − apertura), en P(local)
            mv = [(p["MKT"][0] - p["OPEN"][0], p["M2"][0] - p["OPEN"][0]) for p in P]
            mx = sum(a for a, _ in mv) / len(mv); my = sum(b for _, b in mv) / len(mv)
            cov = sum((a - mx) * (b - my) for a, b in mv); vx = sum((a - mx) ** 2 for a, _ in mv); vy = sum((b - my) ** 2 for _, b in mv)
            res["cierre_se_mueve_hacia_modelo_corr"] = round(cov / math.sqrt(vx * vy), 4) if vx and vy else None
        dm = [ll3(p["M2"], p["y"]) - ll3(p["MKT"], p["y"]) for p in P]
        res["M2_vs_MKT_logloss"] = dict(dif=round(sum(dm) / len(dm), 5), ic95=[round(x, 5) for x in boot_ci(dm)])
        cal = []
        for lo in [i / 10 for i in range(10)]:
            v = [(p["M2"][0], 1 if p["y"] == 0 else 0) for p in P if lo <= p["M2"][0] < lo + .1]
            if len(v) >= 30: cal.append(dict(bin=f"{int(lo*100)}-{int(lo*100)+10}%", n=len(v), pred=round(sum(x for x, _ in v) / len(v), 3), real=round(sum(y for _, y in v) / len(v), 3)))
        res["calibracion_local_M2"] = cal
        out[split] = res
    return out


OPENFIT = {}


def fit_blend_open(P):
    best = None
    for a in [x / 10 for x in range(6, 13)]:
        for b in [x / 20 for x in range(0, 9)]:
            v = sum(ll3(blend3(p["M2"], p["OPEN"], a, b), p["y"]) for p in P) / len(P)
            if best is None or v < best[0]: best = (v, a, b)
    OPENFIT.update(ao=best[1], bo=best[2])


def fit_blend(P):
    """Busca (a,b) en malla minimizando log-loss en ENTRENAMIENTO."""
    best = None
    for a in [x / 10 for x in range(6, 13)]:
        for b in [x / 20 for x in range(0, 9)]:
            v = sum(ll3(blend3(p["M2"], p["MKT"], a, b), p["y"]) for p in P) / len(P)
            if best is None or v < best[0]: best = (v, a, b)
    return best[1], best[2]


if __name__ == "__main__":
    log = {"fecha": datetime.now().strftime("%Y-%m-%d"), "experimentos": []}
    # 1) ξ (decaimiento) elegido sólo con entrenamiento
    tries = []
    for xi in (0.0, 0.001, 0.0019, 0.003, 0.005):
        P = set_rho(run(xi=xi), 0.0)
        tr = [p for p in P if p["season"] in TRAIN]
        v = sum(ll3(p["M1"], p["y"]) for p in tr) / len(tr)
        tries.append((v, xi)); log["experimentos"].append(dict(nombre=f"M1 ξ={xi}", split="entrenamiento", logloss=round(v, 4)))
        print(f"ξ={xi}: logloss entrenamiento {v:.4f}", flush=True)
    xi = min(tries)[1]
    # 2) ρ Dixon-Coles elegido sólo con entrenamiento (mismo ajuste, sólo cambia la corrección de marcadores bajos)
    P = run(xi=xi)
    best = None
    for rho in RHOS:
        set_rho(P, rho)
        tr = [p for p in P if p["season"] in TRAIN]
        v = sum(ll3(p["M2"], p["y"]) for p in tr) / len(tr)
        log["experimentos"].append(dict(nombre=f"M2 ρ={rho}", split="entrenamiento", logloss=round(v, 4)))
        print(f"ρ={rho}: logloss entrenamiento {v:.4f}", flush=True)
        if best is None or v < best[0]: best = (v, rho)
    rho = best[1]
    set_rho(P, rho)
    a, b = fit_blend([p for p in P if p["season"] in TRAIN])
    fit_blend_open([p for p in P if p["season"] in TRAIN])
    res = summarize(P, a, b)
    t = res["prueba"]
    ok = t["M2"]["logloss"] < t["M0"]["logloss"] and t["BL_vs_MKT_logloss"]["ic95"][1] < 0
    ok_open = t["M2"]["logloss"] < t["M0"]["logloss"] and t["BL_apertura_vs_apertura_logloss"]["ic95"][1] < 0
    log.update(parametros=dict(xi=xi, rho=rho, mezcla_a=a, mezcla_b=b, **OPENFIT), resultados=res,
               veredicto_cierre=("ACEPTADO" if ok else "NO ACEPTADO: no agrega información al cierre de Pinnacle"),
               veredicto_apertura=("ACEPTADO: agrega información a la apertura de Pinnacle (posible fuente de CLV)" if ok_open else
                                   "NO ACEPTADO: tampoco agrega información a la apertura de Pinnacle"))
    print(json.dumps(log, ensure_ascii=False, indent=1))
    os.makedirs(os.path.join(os.path.dirname(__file__), "resultados"), exist_ok=True)
    json.dump(log, open(os.path.join(os.path.dirname(__file__), "resultados", "futbol_goles.json"), "w"), ensure_ascii=False, indent=1)
