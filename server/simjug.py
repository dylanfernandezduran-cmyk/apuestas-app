"""NRNM · simulación conjunta por jugador (T121 básquetbol, T122 fútbol americano).

Para cada jugador simula a la vez sus estadísticas principales (Monte Carlo, cópula gaussiana):
- Marginales: las MISMAS de playermodel.project (ritmo por minuto × minutos en básquetbol; binomial negativa para conteos chicos,
  normal para el resto). No cambia ninguna fórmula: sólo las combina.
- Dependencia: correlación de rangos (Spearman) medida en sus últimos ≤20 juegos reales, encogida hacia 0 con k=10 juegos
  (con pocos juegos la correlación medida es ruido).
- Combos (P+R, P+A, R+A, P+R+A; yardas de carrera + recepción, etc.) y doble-doble salen de SUMAR las simulaciones, así
  respetan la correlación (no se suman probabilidades como si fueran independientes).
Experimental: es información, no pick. No registra nada."""
from __future__ import annotations

import math
import numpy as np

from . import props as P
from . import playermodel as PM

N_SIM = 20000
MIN_GAMES = 8
SHRINK_K = 10.0
BASE = {
    "basketball": ("pts", "reb", "ast", "fg3"),
    "football": ("pass_yds", "pass_att", "pass_cmp", "pass_td", "int", "rush_att", "rush_yds", "rec", "rec_yds"),
}
COMBOS = {
    "basketball": {"pr": ("pts", "reb"), "pa": ("pts", "ast"), "ar": ("ast", "reb"), "pra": ("pts", "reb", "ast")},
    "football": {"rush_rec_yds": ("rush_yds", "rec_yds"), "pass_rush_yds": ("pass_yds", "rush_yds")},
}


def _vectors(fam, keys, games):
    """Valores alineados por juego (mismo filtro que playermodel: en básquetbol, sólo juegos con ≥6 min)."""
    rows = []
    for g in games[:20]:
        s = g.get("s") or {}
        if fam == "basketball":
            m = PM._minutes(s)
            if m is None or m < 6: continue
        rows.append([P.stat_value(fam, k, s) for k in keys])
    return rows


def _rank(v):
    o = np.argsort(v, kind="mergesort"); r = np.empty(len(v)); r[o] = np.arange(len(v))
    # empates: rango promedio
    vs = np.asarray(v)
    for u in np.unique(vs):
        idx = np.where(vs == u)[0]
        if len(idx) > 1: r[idx] = r[idx].mean()
    return r


def _psd(R):
    w, V = np.linalg.eigh(R)
    w = np.clip(w, 1e-6, None)
    R2 = V @ np.diag(w) @ V.T
    d = np.sqrt(np.diag(R2))
    return R2 / np.outer(d, d)


def _nb_quantile(u, mu, var, kmax=None):
    """Cuantil de la binomial negativa (o Poisson si var≤mu) para un vector u."""
    kmax = kmax or int(mu + 12 * math.sqrt(max(var, mu)) + 10)
    cdf = np.array([PM._nb_cdf(k, mu, var) for k in range(kmax + 1)])
    return np.searchsorted(cdf, u, side="left").astype(float)


def _norm_ppf(u):
    # inversa de la normal estándar (Acklam), suficiente para simulación
    a = [-3.969683028665376e+01, 2.209460984245205e+02, -2.759285104469687e+02, 1.383577518672690e+02, -3.066479806614716e+01, 2.506628277459239e+00]
    b = [-5.447609879822406e+01, 1.615858368580409e+02, -1.556989798598866e+02, 6.680131188771972e+01, -1.328068155288572e+01]
    c = [-7.784894002430293e-03, -3.223964580411365e-01, -2.400758277161838e+00, -2.549732539343734e+00, 4.374664141464968e+00, 2.938163982698783e+00]
    d = [7.784695709041462e-03, 3.224671290700398e-01, 2.445134137142996e+00, 3.754408661907416e+00]
    u = np.clip(u, 1e-10, 1 - 1e-10); x = np.empty_like(u)
    lo, hi = u < 0.02425, u > 1 - 0.02425; mid = ~(lo | hi)
    q = np.sqrt(-2 * np.log(u[lo])); x[lo] = (((((c[0]*q+c[1])*q+c[2])*q+c[3])*q+c[4])*q+c[5]) / ((((d[0]*q+d[1])*q+d[2])*q+d[3])*q+1)
    q = np.sqrt(-2 * np.log(1 - u[hi])); x[hi] = -(((((c[0]*q+c[1])*q+c[2])*q+c[3])*q+c[4])*q+c[5]) / ((((d[0]*q+d[1])*q+d[2])*q+d[3])*q+1)
    q = u[mid] - 0.5; r = q * q
    x[mid] = (((((a[0]*r+a[1])*r+a[2])*r+a[3])*r+a[4])*r+a[5])*q / (((((b[0]*r+b[1])*r+b[2])*r+b[3])*r+b[4])*r+1)
    return x


def _phi(z):
    from math import erf
    y = z / math.sqrt(2); return 0.5 * (1 + np.fromiter(map(erf, y.ravel().tolist()), float, y.size).reshape(y.shape))      # igual que np.vectorize, bit a bit, en la mitad de tiempo


def _lines(mu, step=1.0):
    base = math.floor(mu) + 0.5 if step == 1.0 else round(mu / step) * step + step / 2
    return [round(base + k * step, 1) for k in (-2, -1, 0, 1, 2) if base + k * step > 0]


def simulate(fam, games, minutes_proj=None, seed=0, n=N_SIM, want=None):
    """want=(key, line): agrega esa línea (la de la casa) a las calculadas de esa estadística."""
    if fam not in BASE: return None
    keys, projs = [], {}
    for k in BASE[fam]:
        pr = PM.project(fam, k, games or [], minutes_proj)
        if pr and pr["mu"] > 0.05: keys.append(k); projs[k] = pr
    if not keys: return None
    rows = [r for r in _vectors(fam, keys, games or []) if all(v is not None for v in r)]
    if len(rows) < MIN_GAMES: return None
    X = np.array(rows, float); m = X.shape[0]
    R = np.eye(len(keys))
    if len(keys) > 1:
        Rk = np.column_stack([_rank(X[:, j]) for j in range(len(keys))])
        sd = Rk.std(axis=0)
        ok = sd > 0
        C = np.eye(len(keys))
        if ok.sum() > 1:
            Cc = np.corrcoef(Rk[:, ok], rowvar=False)
            C[np.ix_(ok, ok)] = np.nan_to_num(Cc, nan=0.0)
        w = m / (m + SHRINK_K)
        R = _psd(np.eye(len(keys)) * (1 - w) + C * w)
    rng = np.random.default_rng(seed)
    Z = rng.standard_normal((n, len(keys))) @ np.linalg.cholesky(R).T
    U = _phi(Z)
    S = {}
    for j, k in enumerate(keys):
        pr = projs[k]; mu, sdv = pr["mu"], pr["sd"]
        if pr["kind"] == "count":
            S[k] = _nb_quantile(U[:, j], mu, max(mu * 1.05, sdv * sdv))
        else:
            S[k] = np.clip(mu + sdv * Z[:, j], 0, None)
    for ck, parts in COMBOS[fam].items():
        if all(p in S for p in parts): S[ck] = sum(S[p] for p in parts)
    labels = {k: P.STATS[fam][k][0] for k in S if k in P.STATS[fam]}
    out_stats = []
    for k, v in S.items():
        mu = float(v.mean()); step = 1.0 if mu < 60 else 5.0
        out_stats.append(dict(key=k, nombre=labels.get(k, k), media=round(mu, 1), p10=round(float(np.percentile(v, 10)), 1),
                              p50=round(float(np.percentile(v, 50)), 1), p90=round(float(np.percentile(v, 90)), 1),
                              combo=k in COMBOS[fam],
                              lineas=[dict(linea=L, mas=round(float((v > L).mean()) * 100, 1)) for L in sorted(set(_lines(mu, step) + ([float(want[1])] if want and want[0] == k and want[1] is not None else [])))]))
    extra = {}
    if fam == "basketball" and all(k in S for k in ("pts", "reb", "ast")):
        tens = (S["pts"] >= 10).astype(int) + (S["reb"] >= 10).astype(int) + (S["ast"] >= 10).astype(int)
        extra = dict(doble_doble=round(float((tens >= 2).mean()) * 100, 1), triple_doble=round(float((tens >= 3).mean()) * 100, 1))
    corr = [dict(a=labels.get(keys[i], keys[i]), b=labels.get(keys[j], keys[j]), r=round(float(R[i, j]), 2))
            for i in range(len(keys)) for j in range(i + 1, len(keys)) if abs(R[i, j]) >= 0.15]
    return dict(simulaciones=n, juegos=m, stats=out_stats, correlaciones=sorted(corr, key=lambda x: -abs(x["r"]))[:6], **extra,
                metodo="Cópula gaussiana: marginales del modelo por jugador + correlación de rangos de sus últimos juegos (encogida).",
                aviso="Experimental: información, no pick. Sin validar contra el mercado.")


def p_over(sim, key, line):
    """Probabilidad de la simulación conjunta para `key` y `line` (sólo si la línea está entre las calculadas)."""
    if not sim: return None
    st = next((s for s in sim["stats"] if s["key"] == key), None)
    if not st: return None
    hit = next((l for l in st["lineas"] if abs(l["linea"] - line) < 1e-9), None)
    return hit["mas"] if hit else None
