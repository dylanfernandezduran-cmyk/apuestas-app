"""Laboratorio NRNM · Experimento 33 · 4) parámetros medidos para el simulador NBA (server/nba_sim.py).

Uso: python lab/nba_sim_params.py CARPETA_PBP X.parquet OOF.parquet… SALIDA.json
Puntos por cuarto de cada partido (jugada por jugada de ESPN/SportsDataverse, 2022-23 a 2025-26) contra lo que esperaba el modelo Ridge ANTES del
partido. Mide: reparto por cuarto, desviación y correlación de los errores, cuánto se acercan los marcadores cuando hay ventaja (efecto paliza),
frecuencia de empates y prórrogas. No usa 2026-27.
"""
from __future__ import annotations

import json, sys
import numpy as np
import pandas as pd


def cuartos(f):
    d = pd.read_parquet(f, columns=["game_id", "period_number", "home_score", "away_score", "season_type"]); d = d[d.season_type.isin([2, 3])]
    g = d.groupby(["game_id", "period_number"])[["home_score", "away_score"]].max().unstack().ffill(axis=1); o = pd.DataFrame(index=g.index)
    for l, c in (("h", "home_score"), ("a", "away_score")):
        s = g[c]; prev = 0
        for q in range(1, 5): o[f"{l}{q}"] = s[q] - prev; prev = s[q]
        o[l + "f"] = s.max(axis=1); o[l + "r"] = s[4]
    o["n_ot"] = d.groupby("game_id").period_number.max() - 4; o.index = o.index.astype(str); return o


def main(d, xf, oofs, sal):
    q = pd.concat([cuartos(f"{d}/pbp_{y}.parquet") for y in (2023, 2024, 2025, 2026)]); x = pd.read_parquet(xf).set_index("eid"); o = pd.concat([pd.read_parquet(f) for f in oofs]); o = o[o.version == "real"]
    q["mu"] = o[o.modelo == "M06 Ridge"].set_index("eid").mu.reindex(q.index); q["to"] = o[o.modelo == "T Ridge"].set_index("eid").mu.reindex(q.index); q["ym"] = x.y_mar.reindex(q.index); q = q.dropna()
    print("partidos", len(q), "· marcador final igual al boxscore", round(((q.hf - q.af) == q.ym).mean(), 4)); q = q[(q.hf - q.af) == q.ym]
    q = q[(q[[f"{l}{k}" for l in "ha" for k in (1, 2, 3, 4)]] > 5).all(axis=1)]
    T = sum(q[f"h{k}"] + q[f"a{k}"] for k in (1, 2, 3, 4)); P = dict(n=len(q), reparto=[], sd_m=[], sd_t=[], efecto=[], rezago=[]); R = {}; ven = 0; exp_v = 0; rt = 0
    for k in (1, 2, 3, 4):
        m, t = q[f"h{k}"] - q[f"a{k}"], q[f"h{k}"] + q[f"a{k}"]; s = float(t.sum() / T.sum()); P["reparto"].append(round(s, 4))
        rm = m - s * q.mu; dv = ven - exp_v
        b = float((rm * dv).sum() / (dv ** 2).sum()) if k > 1 else 0.0; P["efecto"].append(round(b, 4)); rm = rm - b * dv
        re = t - s * q.to; bt = float((re * rt).sum() / (rt ** 2).sum()) if k > 1 else 0.0; P["rezago"].append(round(bt, 4)); re2 = re - bt * rt
        R[k] = (rm, re2); P["sd_m"].append(round(float(rm.std()), 3)); P["sd_t"].append(round(float(re2.std()), 3)); ven = ven + m; exp_v = exp_v + s * q.mu; rt = rt + re
    P["sesgo_t"] = round(float((T - q.to).mean()), 2); reg = q.hr - q.ar; P["empate_reg"] = round(float((reg == 0).mean()), 4); P["prorroga"] = round(float((q.n_ot > 0).mean()), 4)
    P["regular"] = {str(k): round(float((reg.abs() == k).mean()), 4) for k in range(0, 9)}
    ot = q[q.n_ot > 0]; P["ot_pts"] = round(float(((ot.hf + ot.af) - (ot.hr + ot.ar)).div(ot.n_ot).mean()), 2); u = ot[ot.n_ot == 1]; P["ot_sd_m"] = round(float(np.sqrt((((u.hf - u.hr) - (u.af - u.ar)) ** 2).mean())), 2)
    P["residual_margen"] = round(float((q.ym - q.mu).std()), 2); P["residual_total"] = round(float((q.hf + q.af - q.to).std()), 2)
    po = x.y_pos.reindex(q.index); P["residuo_posesiones"] = round(float(po.std()), 2); json.dump(P, open(sal, "w"), indent=1); print(json.dumps(P))


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2], sys.argv[3:-1], sys.argv[-1])
