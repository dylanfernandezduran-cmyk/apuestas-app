"""Laboratorio NRNM · Lineup Impact Engine · 3) entrenamiento y prueba cronológica.

Uso: python lab/nba_alineaciones.py CARPETA {validar|probar}
  validar: ajusta con 2022-23 a 2024-25 y elige hiperparámetros en 2025-26. No toca la prueba.
  probar : reajusta con las cuatro temporadas y corre UNA vez la prueba 2026-27. Escribe lab/resultados/nba_alineaciones.json y
           server/datos/alineacion_v1.json (coeficientes congelados).
Criterios fijados antes en lab/criterios_alineaciones.md.
"""
from __future__ import annotations

import json, os, sys
from concurrent.futures import ProcessPoolExecutor
import numpy as np
import pandas as pd
from scipy.optimize import minimize_scalar
from scipy.stats import nbinom, poisson, norm
from sklearn.ensemble import HistGradientBoostingRegressor

AQUI = os.path.dirname(os.path.abspath(__file__))
D = sys.argv[1] if len(sys.argv) > 1 else "/tmp/nba"
STATS = ["pts", "reb", "ast", "fg3", "pra", "stl", "blk", "tov", "fga", "fg3a"]
OO = {"fg3": "fg3a"}                                   # con y sin en cancha: los triples usan los intentos
CONTEO = {"fg3", "ast", "stl", "blk", "reb", "fga"}    # claves de conteo de playermodel.py (fga: 'shots' no aplica; normal si ≥ 12)
AFIT, VAL, TEST = [2023, 2024, 2025], [2026], [2027]
MODELOS = ["BASE", "AUSENCIAS", "MINUTOS", "ROL", "CONTEXTO", "SIN_ALINEACION", "COMBINADO", "COMBINADO-C", "LI", "LI-C"]          # LI = COMBINADO sin «con y sin en cancha» (versión de producción, elegida en validación)


def cargar(ys):
    X = pd.concat([pd.read_parquet(f"{D}/out/x_{y}.parquet") for y in ys], ignore_index=True)
    X = X[(X.n_prev >= 6) & (X.mu_min >= 15)].reset_index(drop=True)
    X["b2b"] = (X.dias < 1.6).astype(float); X["desc"] = np.log(np.clip(X.dias, 1, 30))
    X["regreso"] = (X.dias > 9).astype(float)
    X["dmin3"] = X.min3 - X.mu_min
    X["banca"] = (36 - X.mu_min).clip(0, 25) / 10
    X["ww"] = X.ww_min.clip(-8, 8)
    X["vm"], X["vmm"] = X.v_min.clip(-80, 80) / 10, X.v_min_mism.clip(-60, 60) / 10
    X["vm_b"], X["vmm_b"] = X.vm * X.banca, X.vmm * X.banca
    X["cambio_tit_ult"] = X.tit_ult - X.tit_w; X["cambio_tit_hoy"] = X.titular_hoy.astype(float) - X.tit_w
    X["tit_hoy_b"] = X.cambio_tit_hoy * X.banca; X["tit_ult_b"] = X.cambio_tit_ult * X.banca
    return X


F_MIN = {"BASE": None,
         "AUSENCIAS": ["mu_min", "vm", "vmm", "vm_b", "vmm_b", "ww"],
         "MINUTOS": ["mu_min", "dmin3", "min_sd", "tit_w", "cambio_tit_ult", "tit_ult_b", "b2b", "desc", "regreso", "local"],
         "ROL": None, "CONTEXTO": None}
F_MIN["SIN_ALINEACION"] = F_MIN["MINUTOS"]
F_MIN["COMBINADO"] = F_MIN["MINUTOS"] + F_MIN["AUSENCIAS"][1:]
F_MIN["COMBINADO-C"] = F_MIN["COMBINADO"] + ["cambio_tit_hoy", "tit_hoy_b"]
F_MIN["LI"], F_MIN["LI-C"] = F_MIN["COMBINADO"], F_MIN["COMBINADO-C"]


def f_tasa(X, s, modelo, kap):
    """Variables del multiplicador de la tasa por minuto (en logaritmo)."""
    f = {}; onoff = not modelo.startswith("LI"); modelo = modelo.replace("LI", "COMBINADO")
    z = np.log((X["r_" + s] + .02) / (X["rp_" + s] + .02)).clip(-1.5, 1.5)
    zu = np.log((X["r_usg"] + .02) / (X["rp_usg"] + .02)).clip(-1.5, 1.5)
    lin = modelo in ("AUSENCIAS", "COMBINADO", "COMBINADO-C")
    if lin:
        for a, b, c in (("v_usg", 30, 10), ("v_ast", 10, 3), ("v_reb", 15, 5), ("v_min", 80, 25)):
            f[a] = X[a].clip(-b, b) / c
        f["v_usg_x"] = f["v_usg"] * zu; f["v_ast_x"] = f["v_ast"] * z; f["v_usg_z"] = f["v_usg"] * z
    if onoff and modelo in ("ROL", "COMBINADO", "COMBINADO-C"):
        k = OO.get(s, s); f["oo"] = X[f"oo{kap}_{k}"].clip(-.6, .6) * 5; f["oo_usg"] = X[f"oo{kap}_usg"].clip(-.4, .4) * 5
    if modelo in ("ROL", "SIN_ALINEACION", "COMBINADO", "COMBINADO-C"):
        f["rec"] = np.log((X["r5_" + s] + .03) / (X["r_" + s] + .03)).clip(-1, 1); f["rec_usg"] = np.log((X.r5_usg + .03) / (X.r_usg + .03)).clip(-1, 1)
        f["tit"] = X.cambio_tit_ult
    if modelo == "COMBINADO-C": f["tit"] = X.cambio_tit_hoy
    if modelo in ("CONTEXTO", "SIN_ALINEACION", "COMBINADO", "COMBINADO-C"):
        f["opp"] = np.log(X["opp_" + s]) * 10; f["ritmo"] = np.log(X.ritmo) * 20; f["local"] = X.local; f["b2b"] = X.b2b
    f["z"] = z; f["min"] = (X.mu_min - 27) / 8          # recalibración (todas, también BASE)
    return pd.DataFrame(f)


def ridge(A, y, a):
    m, sd = A.mean(0), A.std(0) + 1e-9; Z = (A - m) / sd
    b = np.linalg.solve(Z.T @ Z + a * np.eye(Z.shape[1]), Z.T @ (y - y.mean()))
    return dict(b0=float(y.mean() - (b / sd) @ m), b=(b / sd))


def poisson_ridge(A, y, off, a, it=12):
    """GLM Poisson con offset y penalización ridge (variables estandarizadas; el intercepto no se penaliza)."""
    m, sd = A.mean(0), A.std(0) + 1e-9; Z = np.c_[np.ones(len(A)), (A - m) / sd]
    P = a * np.eye(Z.shape[1]); P[0, 0] = 0; b = np.zeros(Z.shape[1]); b[0] = np.log(y.sum() / off.sum())
    for _ in range(it):
        mu = off * np.exp(np.clip(Z @ b, -3, 3)); g = Z.T @ (y - mu) - P @ b
        d = np.linalg.solve((Z * mu[:, None]).T @ Z + P, g); b = b + d
        if np.abs(d).max() < 1e-7: break
    c = b[1:] / sd
    return dict(b0=float(b[0] - c @ m), b=c)


def ll_nb(y, mu, r): return poisson.logpmf(y, mu) if r is None else nbinom.logpmf(y, r, r / (r + mu))
def disp(y, mu): return float(minimize_scalar(lambda t: -ll_nb(y, mu, np.exp(t)).sum(), bounds=(-1, 7), method="bounded").x)


def minutos(X, modelo, aj, a_min):
    if F_MIN[modelo] is None: return X.mu_min.to_numpy()
    c = aj; return np.clip(c["b0"] + X[F_MIN[modelo]].to_numpy(float) @ np.asarray(c["b"]), 4, 42)


def tasa(X, s, kr):
    M = X.min20 * np.minimum(X.n_prev, 20)
    return ((X["r_" + s] * M + kr * X["rp_" + s]) / (M + kr)).to_numpy()


def actual(X, s):
    """Réplica de server/playermodel.project (sin minutos proyectados) → log-verosimilitud, media y función P(> línea)."""
    mu = (X["r_" + s] * X.mu_min).to_numpy(); sd = (X["sdr_" + s] * X.mu_min).to_numpy()
    cnt = (np.isin(s, list(CONTEO - {"fga"}))) & (mu < 12); mu = np.maximum(mu, 1e-3)
    var = np.maximum(mu * 1.05, sd ** 2); r = mu ** 2 / (var - mu); sn = np.maximum(np.maximum(sd, .18 * mu), 1.0)
    def ll(y): return np.where(cnt, nbinom.logpmf(y, r, r / (r + mu)), np.log(np.maximum(norm.cdf((y + .5 - mu) / sn) - norm.cdf((y - .5 - mu) / sn), 1e-9)))
    def sob(l, i): return np.where(cnt[i], nbinom.sf(np.floor(l), r[i], r[i] / (r[i] + mu[i])), norm.sf((l - mu[i]) / sn[i]))
    return mu, ll, sob


def ajustar(X, s, modelo, h, amin):
    kr, a, kap = h; mm = minutos(X, modelo, amin.get(modelo), None)
    off = np.maximum(mm * tasa(X, s, kr), 1e-3); A = f_tasa(X, s, modelo, kap); y = X["y_" + s].to_numpy(float)
    c = poisson_ridge(A.to_numpy(float), y, off, a); mu = off * np.exp(np.clip(c["b0"] + A.to_numpy(float) @ c["b"], -1.5, 1.5))
    return dict(kr=kr, a=a, kap=kap, vars=list(A.columns), b0=c["b0"], b=[float(v) for v in c["b"]], r=float(np.exp(disp(y, mu))))


def media(X, s, modelo, c, amin):
    off = np.maximum(minutos(X, modelo, amin.get(modelo), None) * tasa(X, s, c["kr"]), 1e-3)
    return off * np.exp(np.clip(c["b0"] + f_tasa(X, s, modelo, c["kap"])[c["vars"]].to_numpy(float) @ np.asarray(c["b"]), -1.5, 1.5))


def ajuste_min(X, a):
    o = {}
    for m, f in F_MIN.items():
        if f is None: continue
        c = ridge(X[f].to_numpy(float), X.y_min.to_numpy(float), a); o[m] = dict(vars=f, b0=c["b0"], b=[float(v) for v in c["b"]])
    return o


def _val(s):
    A, V = cargar(AFIT), cargar(VAL); am = ajuste_min(A, 100.0); y = V["y_" + s].to_numpy(float); out = {}
    _, ll, _ = actual(V, s); out["ACTUAL"] = dict(ll=float(ll(y).mean()))
    krs = [(k, float(ll_nb(y, media(V, s, "BASE", c, am), c["r"]).mean())) for k in (60, 150, 300, 600, 1200) for c in [ajustar(A, s, "BASE", (k, 10., 200), am)]]
    kr = max(krs, key=lambda t: t[1])[0]
    for m in MODELOS:
        best = None
        for a in ((10.,) if m == "BASE" else (30., 300., 3000.)):
            for kap in ((200, 600) if m in ("ROL", "COMBINADO", "COMBINADO-C") else (200,)):
                c = ajustar(A, s, m, (kr, a, kap), am); mu = media(V, s, m, c, am); L = float(ll_nb(y, mu, c["r"]).mean())
                if best is None or L > best["ll"]: best = dict(ll=L, h=(kr, a, kap), mae=float(np.abs(y - mu).mean()), r=c["r"], ll_poisson=float(ll_nb(y, mu, None).mean()))
        out[m] = best
    return s, out


def validar():
    A, V = cargar(AFIT), cargar(VAL); print("ajuste", len(A), "validación", len(V))
    yv = V.y_min.to_numpy(); print("minutos · MAE BASE %.3f" % np.abs(yv - V.mu_min).mean())
    for a in (10., 100., 1000.):
        am = ajuste_min(A, a); print("  ridge", a, {m: round(float(np.abs(yv - minutos(V, m, am[m], None)).mean()), 3) for m in am})
    f = F_MIN["COMBINADO"]; g = HistGradientBoostingRegressor(max_iter=250, learning_rate=.05, max_leaf_nodes=15, min_samples_leaf=80, l2_regularization=5, random_state=0).fit(A[f], A.y_min)
    print("  árboles (COMBINADO) %.3f" % np.abs(yv - g.predict(V[f])).mean())
    with ProcessPoolExecutor(5) as ex: R = dict(ex.map(_val, STATS))
    for s in STATS:
        b = R[s]["BASE"]["ll"]; print(f"{s:5s} kr={R[s]['BASE']['h'][0]:<5} BASE {b:.4f} (Poisson {R[s]['BASE']['ll_poisson']:.4f}) ACTUAL {100*(R[s]['ACTUAL']['ll']-b)/abs(b):+.2f}% | " +
                                      " ".join(f"{m} {100*(R[s][m]['ll']-b)/abs(b):+.2f}%" for m in MODELOS[1:]) + f" | MAE {R[s]['BASE']['mae']:.3f}→{R[s]['COMBINADO']['mae']:.3f}→{R[s]['COMBINADO-C']['mae']:.3f}")
    json.dump(R, open(f"{D}/out/validacion.json", "w"), indent=1)


def boot(dif, g, n=2000, seed=7):
    """IC 95 % de la media de `dif` con bootstrap por partido."""
    u, k = np.unique(g, return_inverse=True); S, N = np.bincount(k, dif), np.bincount(k); rng = np.random.default_rng(seed)
    I = rng.integers(0, len(u), (n, len(u))); m = S[I].sum(1) / N[I].sum(1)
    return [float(np.quantile(m, .025)), float(np.quantile(m, .975))], float(2 * min((m <= 0).mean(), (m >= 0).mean()))


def ece(p, y, k=10):
    q = np.clip((p * k).astype(int), 0, k - 1); return float(sum(abs(p[q == b].mean() - y[q == b].mean()) * (q == b).mean() for b in range(k) if (q == b).any()))


imp = lambda a: np.where(a > 0, 100 / (a + 100), -a / (-a + 100))
dec = lambda a: np.where(a > 0, 1 + a / 100, 1 + 100 / np.maximum(-a, 1))
logit = lambda p: np.log(np.clip(p, 1e-4, 1 - 1e-4) / (1 - np.clip(p, 1e-4, 1 - 1e-4)))
lls = lambda p, y: -(y * np.log(np.clip(p, 1e-4, 1)) + (1 - y) * np.log(np.clip(1 - p, 1e-4, 1)))


def logistica(A, y, a=1.0):
    Z = np.c_[np.ones(len(A)), A]; b = np.zeros(Z.shape[1]); P = a * np.eye(len(b)); P[0, 0] = 0
    for _ in range(30):
        p = 1 / (1 + np.exp(-Z @ b)); b = b + np.linalg.solve((Z * (p * (1 - p))[:, None]).T @ Z + P, Z.T @ (y - p) - P @ b)
    return b


def lineas(archivo):
    L = pd.read_parquet(archivo); L["oo"] = pd.to_numeric(L.oo.astype(str).str.replace("EVEN", "100"), errors="coerce"); L["ou"] = pd.to_numeric(L.ou.astype(str).str.replace("EVEN", "100"), errors="coerce"); L["ol"] = pd.to_numeric(L.ol)
    L = L.dropna(); L = L[(L.ol % 1) == .5]; a, b = imp(L.oo.to_numpy(float)), imp(L.ou.to_numpy(float)); L["pm"] = a / (a + b); return L[(a + b > 1) & (a + b < 1.2)]


def contra_mercado(s, X, y, P, archivo):
    """P: modelo → función sob(línea, índice) = P(> línea)."""
    L = lineas(archivo); L = L[L.key == s].drop_duplicates(["eid", "pid"])
    ix = pd.Series(np.arange(len(X)), index=pd.MultiIndex.from_arrays([X.game_id, X.pid])); k = pd.MultiIndex.from_arrays([L.eid, L.pid]); L = L[k.isin(ix.index)]
    if len(L) < 60: return dict(n=int(len(L)))
    i = ix.reindex(pd.MultiIndex.from_arrays([L.eid, L.pid])).to_numpy(); l = L.ol.to_numpy(float); o = (y[i] > l).astype(float); g = X.game_id.to_numpy()[i]; t = X.t.to_numpy()[i]; pm = L.pm.to_numpy()
    R = dict(n=int(len(L)), partidos=int(len(np.unique(g))), pasa=float(o.mean()), mercado=dict(brier=float(((pm - o) ** 2).mean()), ll=float(lls(pm, o).mean()), ece=ece(pm, o)), modelos={})
    corte = np.median(np.unique(g)); corte_t = np.sort(np.unique(t))[len(np.unique(t)) // 2]; A, B = t < corte_t, t >= corte_t
    for m, f in P.items():
        p = f(l, i); e = dict(brier=float(((p - o) ** 2).mean()), ll=float(lls(p, o).mean()), ece=ece(p, o)); e["ic_ll_menos_mercado"], _ = boot(lls(p, o) - lls(pm, o), g)
        if A.sum() > 60 and B.sum() > 60:
            b1 = logistica(np.c_[logit(pm)[A]], o[A]); b2 = logistica(np.c_[logit(pm)[A], logit(p)[A]], o[A]); q = 1 / (1 + np.exp(-(b2[0] + np.c_[logit(pm)[B], logit(p)[B]] @ b2[1:])))
            d = lls(q, o[B]) - lls(pm[B], o[B]); ic, pv = boot(d, g[B]); e["mezcla"] = dict(peso_modelo=float(b2[2]), dif_ll=float(d.mean()), ic=ic, p=pv, n=int(B.sum()))
        do, du = dec(L.oo.to_numpy(float)), dec(L.ou.to_numpy(float)); eo, eu = p * do - 1, (1 - p) * du - 1; lado = eo >= eu; ev = np.where(lado, eo, eu); J = ev > .03
        if J.sum() > 30:
            u = np.where(np.where(lado, o, 1 - o) > 0, np.where(lado, do, du) - 1, -1.0)[J]; ic, _ = boot(u, g[J]); e["apuestas"] = dict(n=int(J.sum()), roi=float(u.mean()), ic=ic)
        R["modelos"][m] = e
    return R


def _test(s):
    h = json.load(open(f"{D}/out/validacion.json"))[s]; A, X = cargar(AFIT + VAL), cargar(TEST); am = ajuste_min(A, 100.0); y = X["y_" + s].to_numpy(float); g = X.game_id.to_numpy()
    mu0, ll0, sob0 = actual(X, s); LL, MU, P, C = {"ACTUAL": ll0(y)}, {"ACTUAL": mu0}, {"ACTUAL": sob0}, {}
    for m in MODELOS:
        c = ajustar(A, s, m, tuple(h[m]["h"]), am); mu = media(X, s, m, c, am); C[m] = c; LL[m], MU[m] = ll_nb(y, mu, c["r"]), mu
        P[m] = (lambda mu, r: lambda l, i: nbinom.sf(np.floor(l), r, r / (r + mu[i])))(mu, c["r"])
    LL["BASE-Poisson"] = ll_nb(y, MU["BASE"], None); MU["BASE-Poisson"] = MU["BASE"]
    # techo: BASE con los minutos que de verdad jugó (no se puede conocer antes del partido)
    mr = np.maximum(X.y_min.to_numpy() * tasa(X, s, C["BASE"]["kr"]), 1e-3); LL["TECHO-minutos-reales"] = ll_nb(y, mr, C["BASE"]["r"]); MU["TECHO-minutos-reales"] = mr
    # referencia no lineal: árboles con pérdida de Poisson y las mismas variables
    V = lambda Z: np.c_[f_tasa(Z, s, "COMBINADO", 200).to_numpy(float), Z[F_MIN["COMBINADO"]].to_numpy(float), media(Z, s, "COMBINADO", C["COMBINADO"], am)]
    gb = HistGradientBoostingRegressor(loss="poisson", max_iter=150, learning_rate=.04, max_leaf_nodes=8, min_samples_leaf=200, l2_regularization=10, random_state=0).fit(V(A), A["y_" + s])
    mg = np.maximum(gb.predict(V(X)), 1e-3); ma = np.maximum(gb.predict(V(A)), 1e-3); LL["ARBOLES"] = ll_nb(y, mg, float(np.exp(disp(A["y_" + s].to_numpy(float), ma)))); MU["ARBOLES"] = mg
    vm = X.v_min.abs().to_numpy(); af = vm >= np.quantile(vm, .75); b = LL["BASE"]; O = dict(n=len(X), partidos=int(len(np.unique(g))), modelos={})
    for m in LL:
        d = LL[m] - b; ic, pv = boot(d, g); ica, pa = boot(d[af], g[af]); e = dict(ll=float(LL[m].mean()), mejora_pct=float(100 * d.mean() / abs(b.mean())), ic_pct=[100 * v / abs(b.mean()) for v in ic], p=pv,
            mae=float(np.abs(y - MU[m]).mean()), afectados=dict(n=int(af.sum()), mejora_pct=float(100 * d[af].mean() / abs(b[af].mean())), ic_pct=[100 * v / abs(b[af].mean()) for v in ica], mae=float(np.abs(y - MU[m])[af].mean()), mae_base=float(np.abs(y - MU["BASE"])[af].mean())))
        if m in C:
            r = C[m]["r"]; lo, hi = nbinom.ppf(.1, r, r / (r + MU[m])), nbinom.ppf(.9, r, r / (r + MU[m])); e["cobertura80"] = float(((y >= lo) & (y <= hi)).mean())
        O["modelos"][m] = e
    dc = LL["COMBINADO"] - LL["SIN_ALINEACION"]; ic, pv = boot(dc, g); O["aporte_alineacion"] = dict(mejora_pct=float(100 * dc.mean() / abs(LL["SIN_ALINEACION"].mean())), ic_pct=[100 * v / abs(b.mean()) for v in ic], p=pv)
    dc = LL["COMBINADO-C"] - LL["COMBINADO"]; ic, pv = boot(dc, g); O["aporte_confirmada"] = dict(mejora_pct=float(100 * dc.mean() / abs(LL["COMBINADO"].mean())), ic_pct=[100 * v / abs(b.mean()) for v in ic], p=pv)
    Pm = {k: P[k] for k in ("ACTUAL", "BASE", "AUSENCIAS", "MINUTOS", "ROL", "COMBINADO", "COMBINADO-C", "LI", "LI-C")}
    O["dk_apertura"] = contra_mercado(s, X, y, Pm, f"{D}/dk/open.parquet"); O["pinnacle_cierre"] = contra_mercado(s, X, y, Pm, f"{D}/dk/pin.parquet")
    return s, O, C, am


def probar():
    X = cargar(TEST); ym = X.y_min.to_numpy(); A = cargar(AFIT + VAL); am = ajuste_min(A, 100.0); g = X.game_id.to_numpy(); e0 = np.abs(ym - X.mu_min.to_numpy())
    M = {"BASE": dict(mae=float(e0.mean()))}
    for m in am: e = np.abs(ym - minutos(X, m, am[m], None)); ic, _ = boot(e - e0, g); M[m] = dict(mae=float(e.mean()), ic_dif=ic)
    with ProcessPoolExecutor(5) as ex: R = list(ex.map(_test, STATS))
    S = {s: o for s, o, _, _ in R}
    for m in MODELOS[1:]:                                                 # Benjamini-Hochberg por modelo sobre las estadísticas
        ps = sorted((S[s]["modelos"][m]["p"], s) for s in STATS); k = max([i + 1 for i, (p, _) in enumerate(ps) if p <= .10 * (i + 1) / len(ps)] or [0]); ok = {s for _, s in ps[:k]}
        for s in STATS: e = S[s]["modelos"][m]; e["acepta"] = bool(s in ok and e["mejora_pct"] >= .5 and e["ic_pct"][0] > 0)
    for k in ("dk_apertura",):
        for m in ("ACTUAL", "BASE", "COMBINADO", "COMBINADO-C", "LI", "LI-C"):
            ps = sorted((S[s][k]["modelos"][m]["mezcla"]["p"], s) for s in STATS if "mezcla" in S[s][k].get("modelos", {}).get(m, {})); n = max([i + 1 for i, (p, _) in enumerate(ps) if p <= .10 * (i + 1) / len(ps)] or [0])
            for i, (_, s) in enumerate(ps): z = S[s][k]["modelos"][m]["mezcla"]; z["acepta"] = bool(i < n and z["ic"][1] < 0)
    out = dict(generado="2026-12-23", ajuste="2022-23 a 2025-26", prueba="2026-27 al 22-dic-2026", n_ajuste=len(A), n_prueba=len(X), minutos=M, stats=S)
    json.dump(out, open(os.path.join(AQUI, "resultados", "nba_alineaciones.json"), "w"), indent=1)
    json.dump(dict(version="li-v1", coef={s: {m: c[m] for m in ("BASE", "LI", "LI-C")} for s, _, c, _ in R}, minutos={m: am[m] for m in ("LI", "LI-C")},
                   # tasa por minuto típica de cada posición en 2025-26 (la que se usa para predecir 2026-27)
                   pos={s: {k: float(v) for k, v in X.groupby("g3")["rp_" + s].first().items()} for s in STATS + ["usg"]},
                   acepta={s: {m: bool(S[s]["modelos"][m]["acepta"]) for m in ("LI", "LI-C")} for s in STATS}), open(f"{D}/out/coef.json", "w"))
    print("minutos MAE", {k: round(v["mae"], 3) for k, v in M.items()}, "n", len(X))
    for s in STATS:
        o = S[s]; q = o["modelos"]; f = lambda m: f"{m} {q[m]['mejora_pct']:+.2f}% [{q[m]['ic_pct'][0]:+.2f},{q[m]['ic_pct'][1]:+.2f}]{'✔' if q[m].get('acepta') else ''}"
        print("\n" + s, "|", " | ".join(f(m) for m in ("ACTUAL", "BASE-Poisson", "AUSENCIAS", "MINUTOS", "ROL", "CONTEXTO", "SIN_ALINEACION", "COMBINADO", "COMBINADO-C", "LI", "LI-C", "ARBOLES", "TECHO-minutos-reales")))
        print("   MAE", {m: round(q[m]["mae"], 3) for m in ("ACTUAL", "BASE", "COMBINADO", "COMBINADO-C", "ARBOLES", "TECHO-minutos-reales")}, "cob80", round(q["COMBINADO"]["cobertura80"], 3), "| afectados", f"{q['COMBINADO']['afectados']['mejora_pct']:+.2f}%", "aporte alineación", f"{o['aporte_alineacion']['mejora_pct']:+.2f}% {[round(v, 2) for v in o['aporte_alineacion']['ic_pct']]}")
        for k in ("dk_apertura", "pinnacle_cierre"):
            d = o[k]
            if "modelos" in d:
                print("  ", k, "n", d["n"], "| LL mercado %.4f brier %.4f" % (d["mercado"]["ll"], d["mercado"]["brier"]), "|", " ".join(f"{m} {e['ll']:.4f}" for m, e in d["modelos"].items()))
                e = d["modelos"]["COMBINADO"]; print("      mezcla", {a: (round(b, 4) if isinstance(b, float) else b if not isinstance(b, list) else [round(v, 4) for v in b]) for a, b in e.get("mezcla", {}).items()}, "apuestas", e.get("apuestas"))


if __name__ == "__main__":
    if sys.argv[2] == "validar": validar()
    if sys.argv[2] == "probar": probar()
