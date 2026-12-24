"""Laboratorio NRNM · Experimento 33 · 11) M01 (Pinnacle), M02 (consenso) y M22 (movimiento) con los precios que guardó la propia app (2026-27).

Uso: APUESTAS_DB=copia.db python lab/nba_mercado_propio.py X.parquet COMPARAR_P.parquet SALIDA.json
Precios vigentes 60 minutos antes de cada partido, los mismos partidos para todos. Es una revisión hacia atrás: el registro prospectivo empieza el 25-dic-2026.
"""
from __future__ import annotations

import json, os, sys
import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from server import nba_lab as L, nba_modelos as N

if __name__ == "__main__":
    X = pd.read_parquet(sys.argv[1]).set_index("eid"); P = pd.read_parquet(sys.argv[2]).join(X[["ts", "temp", "y_mar"]]).reset_index(); P["y"] = P.y_mar > 0; P = P[P.temp == 2027].reset_index(drop=True); Q = L._lineas(P.eid.tolist()); b = N.modelos()["movimiento"]; lg = lambda p: np.log(p / (1 - p)); R = []
    for r in P.itertuples():
        m, c = L.mercado(Q.get(r.eid, []), r.ts - 3600), L.mercado(Q.get(r.eid, []), r.ts)
        if m["pin"] and m["consenso"] and m["apertura"] and c["pin"]: R.append((r.Index, r.ts, r.y, m["pin"], m["consenso"], m["apertura"], c["pin"], 1 / (1 + np.exp(-(b[0] + b[1] * lg(m["pin"]) + b[2] * (lg(m["pin"]) - lg(m["apertura"])))))))
    D = pd.DataFrame(R, columns=["i", "ts", "y", "M01", "M02", "apertura", "cierre", "M22"]).set_index("i"); y = D.y.to_numpy(bool); ll = lambda p: -np.log(np.where(y, p, 1 - p)); u, ix = np.unique((D.ts - 36000) // 86400, return_inverse=True); q = np.random.default_rng(33).integers(0, len(u), (2000, len(u))); c = np.bincount(ix); out = dict(n=len(D), modelos={})
    for k in [m for m in P.columns if m.startswith("M")]: D[k] = P.loc[D.index, k]
    for k in ["cierre", "M01", "M02", "M22", "apertura"] + [m for m in D.columns if m.startswith("M") and m not in ("M01", "M02", "M22")]:
        p = np.clip(D[k].to_numpy(float), .01, .99)
        if np.isnan(p).any(): continue
        d = ll(p) - ll(D.M01.to_numpy()); s = np.sort(np.bincount(ix, d)[q].sum(1) / c[q].sum(1)); out["modelos"][k] = dict(acierto=round(100 * float(((p > .5) == y).mean()), 1), logloss=round(float(ll(p).mean()), 4), brier=round(float(((p - y) ** 2).mean()), 4), dif_vs_pinnacle=round(float(d.mean()), 4), ic=[round(float(s[50]), 4), round(float(s[1949]), 4)])
    json.dump(out, open(sys.argv[3], "w", encoding="utf-8"), ensure_ascii=False, indent=1); print(out["n"]); [print(f"{k:28}", v) for k, v in out["modelos"].items()]
