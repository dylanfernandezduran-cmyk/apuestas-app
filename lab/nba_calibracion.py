"""Laboratorio NRNM · Experimento 33 · 12) calibración (Platt e isotónica), ventana de entrenamiento y segmentos.

Uso: python lab/nba_calibracion.py X.parquet COMPARAR_P.parquet MOMIOS.parquet SALIDA.json
Calibrar: se ajusta sólo con temporadas anteriores fuera de muestra. Ventana: Ridge con todo lo anterior, con 3 o con 5 temporadas. Segmentos: dónde pierde más contra el mercado.
"""
from __future__ import annotations

import json, os, sys
import numpy as np
import pandas as pd
from scipy.stats import norm
from sklearn.isotonic import IsotonicRegression
from sklearn.linear_model import LogisticRegression, Ridge

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from lab.nba_modelos import Escala, prepara
from server.nba_motor import VARS

lg = lambda p: np.log(p / (1 - p)); ll = lambda p, y: -np.log(np.where(y, np.clip(p, .01, .99), 1 - np.clip(p, .01, .99)))


def ic(d, dia, n=2000):
    k, ix = np.unique(dia, return_inverse=True); q = np.random.default_rng(5).integers(0, len(k), (n, len(k))); s, c = np.bincount(ix, d), np.bincount(ix); b = np.sort(s[q].sum(1) / c[q].sum(1)); return [round(float(b[int(.025 * n)]), 5), round(float(b[int(.975 * n)]), 5)]


if __name__ == "__main__":
    x = prepara(pd.read_parquet(sys.argv[1])); X = x.set_index("eid"); P = pd.read_parquet(sys.argv[2]).join(X[["temp", "tipo", "ts", "y_mar", "b2b_h", "b2b_a", "vval_d", "vmin_s", "fase"]]); P = P[P.tipo == 2]; y = (P.y_mar > 0).to_numpy(); te = P.temp.to_numpy(); dia = (P.ts.to_numpy() - 36000) // 86400; out = dict(calibracion={}, ventana={}, segmentos={})
    for m in ("M05 Logística", "M06 Ridge", "M07 Bosque aleatorio", "M09 XGBoost", "M03 Elo", "M23 Mezcla ponderada"):
        p = np.clip(P[m].to_numpy(float), .01, .99); r = {k: np.full(len(p), np.nan) for k in ("platt", "isotonica")}; ok = np.isfinite(P[m].to_numpy(float))
        for t in (2024, 2025, 2026, 2027):
            a, b = ok & (te < t), ok & (te == t)
            if a.sum() < 800: continue
            r["platt"][b] = LogisticRegression(C=1e3).fit(lg(p[a])[:, None], y[a]).predict_proba(lg(p[b])[:, None])[:, 1]; r["isotonica"][b] = IsotonicRegression(out_of_bounds="clip", y_min=.02, y_max=.98).fit(p[a], y[a]).predict(p[b])
        z = np.isfinite(r["platt"]); out["calibracion"][m] = dict(n=int(z.sum()), sin=round(float(ll(p, y)[z].mean()), 5), **{k: dict(logloss=round(float(ll(v, y)[z].mean()), 5), dif=round(float((ll(v, y) - ll(p, y))[z].mean()), 5), ic=ic((ll(v, y) - ll(p, y))[z], dia[z])) for k, v in r.items()})
    V = list(VARS); base = None
    for n, w0 in (("todo lo anterior", 99), ("5 temporadas", 5), ("3 temporadas", 3), ("2 temporadas", 2)):
        L, D = [], []
        for t in (2023, 2024, 2025, 2026):
            tr, tt = x[(x.temp < t) & (x.temp >= t - w0)], x[(x.temp == t) & (x.tipo == 2)]; w = .85 ** (t - 1 - tr.temp.to_numpy()); e = Escala(tr[V].to_numpy(float)); f = Ridge(alpha=150).fit(e(tr[V].to_numpy(float)), np.clip(tr.y_mar, -30, 30), sample_weight=w); s = np.sqrt(np.average((tr.y_mar - f.predict(e(tr[V].to_numpy(float)))) ** 2, weights=w)); L.append(ll(norm.cdf(f.predict(e(tt[V].to_numpy(float))) / s), tt.y_mar.to_numpy() > 0)); D.append((tt.ts.to_numpy() - 36000) // 86400)
        L, D = np.concatenate(L), np.concatenate(D); base = L if base is None else base; out["ventana"][n] = dict(n=len(L), logloss=round(float(L.mean()), 5), dif=round(float((L - base).mean()), 5), ic=ic(L - base, D))
    mk = pd.read_parquet(sys.argv[3]).set_index("eid").p_c.reindex(P.index).to_numpy(float); z = np.isfinite(mk) & np.isfinite(P["M06 Ridge"].to_numpy(float)) & (te >= 2023); d = ll(np.clip(P["M06 Ridge"].to_numpy(float), .01, .99), y) - ll(mk, y); fv = np.maximum(mk, 1 - mk)
    for n, k in (("Favorito claro (75 % o más)", fv >= .75), ("Favorito medio (60 a 75 %)", (fv >= .6) & (fv < .75)), ("Parejo (menos de 60 %)", fv < .6), ("Alguien juega en días seguidos", (P.b2b_h + P.b2b_a).to_numpy() > 0), ("Sin días seguidos", (P.b2b_h + P.b2b_a).to_numpy() == 0), ("Bajas nuevas importantes", np.abs(P.vval_d.to_numpy()) >= np.nanquantile(np.abs(P.vval_d), .8)), ("Sin bajas nuevas importantes", np.abs(P.vval_d.to_numpy()) < np.nanquantile(np.abs(P.vval_d), .8)),
                 ("Primer cuarto de la temporada", P.fase.to_numpy() < .25), ("Resto de la temporada", P.fase.to_numpy() >= .25), ("Local favorito", mk >= .5), ("Visita favorita", mk < .5)):
        q = z & k; out["segmentos"][n] = dict(n=int(q.sum()), modelo=round(float((d + ll(mk, y))[q].mean()), 4), mercado=round(float(ll(mk, y)[q].mean()), 4), dif=round(float(d[q].mean()), 4), ic=ic(d[q], dia[q]))
    json.dump(out, open(sys.argv[4], "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    for k, v in out.items(): print("==", k); [print(f"{a:34}", b) for a, b in v.items()]
