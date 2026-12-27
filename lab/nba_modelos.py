"""Laboratorio NRNM · Experimento 33 · 3) veinticuatro modelos de partido completo, validados hacia adelante.

Uso: python lab/nba_modelos.py X.parquet SALIDA_oof.parquet AÑO [AÑO…]        (un proceso por temporada; se pueden correr en paralelo)
Para predecir la temporada T sólo se entrena con temporadas anteriores a T (ventana que crece desde 2014-15). Nada se elige mirando T.
Los hiperparámetros se fijaron con las temporadas 2018-19 a 2021-22 (rejilla corta, abajo) y ya no se tocaron. 2026-27 es la prueba final.
Todos los deportivos predicen el MARGEN; la probabilidad sale de la normal con el error del entrenamiento (o directa, si el modelo es un clasificador).
Criterios de aceptación: lab/criterios_nba_motor.md (escritos antes de correr).
"""
from __future__ import annotations

import os, sys, time, warnings
os.environ.setdefault("OMP_NUM_THREADS", "2")
import numpy as np
import pandas as pd
from scipy.stats import norm
from sklearn.ensemble import ExtraTreesRegressor, RandomForestRegressor
from sklearn.linear_model import LogisticRegression, Ridge
from sklearn.naive_bayes import GaussianNB
from sklearn.neural_network import MLPRegressor

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from server.nba_motor import VARS, VARS_T
warnings.filterwarnings("ignore")

SEM = 20261224
GRUPOS = {"M03 Elo": ["elo_d"], "M04 Elo + disponibilidad": ["elo_d", "vval_d", "vmin_d", "talento_d"], "M06 Ridge": list(VARS), "M14 Kalman": ["kal_d"], "M15 Bayesiano jerárquico": ["bay_d"],
          "M16 Cuatro factores": ["tiro_d", "per_d", "reo_d", "tl_d", "tiroc_d", "perc_d", "reoc_d", "tlc_d"], "M17 Posesiones": ["pos_dif"], "M18 Jugadores disponibles": ["talento_d"],
          "M19 Impacto de bajas": ["kal_d", "vval_d", "vmin_d", "b2b_h", "b2b_a"], "M20 Rotaciones": ["kal_d", "cont_d", "tit_d", "hhi_d", "vmin_d"]}


def arboles():
    from catboost import CatBoostRegressor
    from lightgbm import LGBMRegressor
    from xgboost import XGBRegressor
    return {"M07 Bosque aleatorio": RandomForestRegressor(n_estimators=200, max_depth=7, min_samples_leaf=30, max_features=.35, n_jobs=2, random_state=SEM),
            "M08 Extra Trees": ExtraTreesRegressor(n_estimators=200, max_depth=8, min_samples_leaf=25, max_features=.5, n_jobs=2, random_state=SEM),
            "M09 XGBoost": XGBRegressor(n_estimators=260, max_depth=3, learning_rate=.03, subsample=.7, colsample_bytree=.5, reg_lambda=30, min_child_weight=40, n_jobs=2, random_state=SEM),
            "M10 LightGBM": LGBMRegressor(n_estimators=260, max_depth=3, num_leaves=7, learning_rate=.03, subsample=.7, subsample_freq=1, colsample_bytree=.5, reg_lambda=30, min_child_samples=80, n_jobs=2, random_state=SEM, verbose=-1),
            "M11 CatBoost": CatBoostRegressor(iterations=300, depth=4, learning_rate=.04, l2_leaf_reg=30, random_seed=SEM, thread_count=2, verbose=False)}


def prepara(x):
    x = x[x.temp >= 2015].copy(); x["pos_dif"] = x.pos_h - x.pos_a; return x


class Escala:
    def __init__(self, X): self.m, self.s = X.mean(0), X.std(0) + 1e-9
    def __call__(self, X): return np.clip((X - self.m) / self.s, -5, 5)


def temporada(x, T, sufijos=("", "_pub")):
    """Entrena con lo anterior a T y predice T. → DataFrame largo: eid, modelo, version (real / pub), mu, sd, p, total."""
    tr, te = x[x.temp < T], x[x.temp == T]; w = .85 ** (T - 1 - tr.temp.to_numpy()); y = tr.y_mar.to_numpy(float); yr = np.clip(y, -30, 30); out = []
    vers = [("real", te)]
    if "vval_d_pub" in te and te.vval_d_pub.notna().any():
        q = te[te.vval_d_pub.notna()].copy()
        for c in [c for c in q if c.endswith("_pub")]: q[c[:-4]] = q[c]
        vers.append(("pub", q))

    def pon(nombre, f, sd, p=None):
        for v, d in vers:
            mu = f(d); s = sd(d) if callable(sd) else np.full(len(d), sd); pr = norm.cdf(mu / s) if p is None else p(d)
            out.append(pd.DataFrame(dict(eid=d.eid.to_numpy(), temp=T, modelo=nombre, version=v, mu=mu, sd=s, p=np.clip(pr, .01, .99))))
    sde = lambda mu: float(np.sqrt(np.average((y - mu) ** 2, weights=w)))
    for n, V in GRUPOS.items():
        e = Escala(tr[V].to_numpy(float)); m = Ridge(alpha=150 if len(V) > 3 else 1).fit(e(tr[V].to_numpy(float)), yr, sample_weight=w); s0 = sde(m.predict(e(tr[V].to_numpy(float)))); f = lambda d, V=V, e=e, m=m: m.predict(e(d[V].to_numpy(float)))
        if n.startswith("M14"): pon(n, f, lambda d, s0=s0: np.sqrt(s0 ** 2 + np.maximum(d.kal_v.to_numpy() - tr.kal_v.mean(), -20)))
        elif n.startswith("M15"): pon(n, f, lambda d, s0=s0: np.sqrt(s0 ** 2 + np.maximum(d.bay_v.to_numpy() - tr.bay_v.mean(), -20)))
        else: pon(n, f, s0)
    V = list(VARS); e = Escala(tr[V].to_numpy(float)); Z = e(tr[V].to_numpy(float)); g = (y > 0).astype(int); r = Ridge(alpha=150).fit(Z, yr, sample_weight=w); s0 = sde(r.predict(Z))
    lo = LogisticRegression(C=.02, max_iter=500).fit(Z, g, sample_weight=w); p = lambda d: lo.predict_proba(e(d[V].to_numpy(float)))[:, 1]; pon("M05 Logística", lambda d: s0 * norm.ppf(np.clip(p(d), .01, .99)), s0, p)
    B = ["elo_d", "l5_d", "talento_d", "vval_d", "desc_d", "carga_d"]; eb = Escala(tr[B].to_numpy(float)); nb = GaussianNB(var_smoothing=.05).fit(eb(tr[B].to_numpy(float)), g, sample_weight=w); pn = lambda d: nb.predict_proba(eb(d[B].to_numpy(float)))[:, 1]
    pon("M12 Bayes ingenuo", lambda d: s0 * norm.ppf(np.clip(pn(d), .01, .99)), s0, pn)
    ml = [MLPRegressor(hidden_layer_sizes=(16,), alpha=30, learning_rate_init=.002, max_iter=40, early_stopping=True, validation_fraction=.15, n_iter_no_change=6, random_state=SEM + k).fit(Z, yr / 12) for k in range(4)]
    fm = lambda d: 12 * np.mean([m.predict(e(d[V].to_numpy(float))) for m in ml], 0); pon("M13 Red neuronal", fm, sde(fm(tr)))
    for n, m in arboles().items():
        m.fit(tr[V].to_numpy(float), yr, sample_weight=w); pon(n, lambda d, m=m: np.asarray(m.predict(d[V].to_numpy(float))), s0)
    # total de puntos
    VT = list(VARS_T); tr["_l"], te["_l"] = 0, 0; et = Escala(tr[VT].to_numpy(float)); yt = tr.y_tot.to_numpy(float) - tr.pts_bay.to_numpy(); mt = Ridge(alpha=150).fit(et(tr[VT].to_numpy(float)), yt, sample_weight=w)
    st = float(np.sqrt(np.average((yt - mt.predict(et(tr[VT].to_numpy(float)))) ** 2, weights=w)))
    for v, d in vers: out.append(pd.DataFrame(dict(eid=d.eid.to_numpy(), temp=T, modelo="T Ridge", version=v, mu=mt.predict(et(d[VT].to_numpy(float))) + d.pts_bay.to_numpy(), sd=st, p=np.nan)))
    out.append(pd.DataFrame(dict(eid=te.eid.to_numpy(), temp=T, modelo="T Bayes", version="real", mu=te.pts_bay.to_numpy(), sd=st, p=np.nan)))
    out.append(pd.DataFrame(dict(eid=te.eid.to_numpy(), temp=T, modelo="T Posesiones", version="real", mu=(te.pos_h + te.pos_a).to_numpy(), sd=st, p=np.nan)))
    return pd.concat(out)


if __name__ == "__main__":
    t0 = time.time(); x = prepara(pd.read_parquet(sys.argv[1])); r = pd.concat([temporada(x, int(T)) for T in sys.argv[3:]]); r.to_parquet(sys.argv[2])
    k = x.set_index("eid"); r["y"] = (k.y_mar.reindex(r.eid).to_numpy() > 0); r["ym"] = k.y_mar.reindex(r.eid).to_numpy(); r["yt"] = k.y_tot.reindex(r.eid).to_numpy()
    r["ll"] = -np.log(np.where(r.y, r.p, 1 - r.p)); r["ae"] = np.where(r.modelo.str.startswith("T "), (r.yt - r.mu).abs(), (r.ym - r.mu).abs())
    print(r.groupby(["modelo", "version"])[["ll", "ae"]].mean().round(4).to_string()); print(round(time.time() - t0), "s")
