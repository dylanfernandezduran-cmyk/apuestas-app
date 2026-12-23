"""Laboratorio NRNM · Experimento 26 · Dependencia jugador–equipo en el mismo partido (T125).

Pregunta: en una combinada del mismo partido (SGP), ¿se puede multiplicar la probabilidad de un mercado de jugador por la de
un mercado del equipo, o están correlacionados? Datos reales de ESPN guardados: fut_jp (jugadores) y fut_partido (marcador).
Pares medidos (jugador titular con ≥ 5 partidos previos):
  A = el jugador remata 2+ veces / el jugador anota  ·  B = su equipo anota 2+ goles / su equipo gana / el partido tiene 3+ goles.
Métrica: «lift» = P(A y B) / (P(A)·P(B)) con frecuencias reales; 1 = independientes. Para usarlo en la app importa si la
corrección mejora la predicción: en la prueba (último 30 %, cronológico) se compara el Brier de P(A y B) con
  (a) producto P̂(A)·P̂(B) de las frecuencias del entrenamiento  vs  (b) producto × lift del entrenamiento.
IC 95 % bootstrap por partido; Benjamini-Hochberg sobre los pares. Criterio fijado antes: mejora ≥ 0.5 % con IC > 0.
"""
from __future__ import annotations

import json, os, sqlite3
import numpy as np
import pandas as pd

OUT = os.path.join(os.path.dirname(__file__), "resultados", "jugador_equipo.json")
RNG = np.random.default_rng(26)


def main():
    c = sqlite3.connect(os.environ["APUESTAS_DB"])
    jp = pd.read_sql("SELECT eid, start_ts, side, pid, starter, shots, goals FROM fut_jp WHERE pos != 'G' AND starter=1", c)
    fp = pd.read_sql("SELECT eid, hg, ag FROM fut_partido WHERE hg IS NOT NULL", c)
    jp = jp.sort_values("start_ts")
    jp["n_prev"] = jp.groupby("pid").cumcount()
    df = jp.merge(fp, on="eid", how="inner")
    df = df[df["n_prev"] >= 5].copy()
    df["tg"] = np.where(df["side"] == "home", df["hg"], df["ag"]); df["og"] = np.where(df["side"] == "home", df["ag"], df["hg"])
    A = {"jugador remata 2+": (df["shots"].fillna(0) >= 2).values, "jugador anota": (df["goals"].fillna(0) >= 1).values}
    B = {"equipo anota 2+": (df["tg"] >= 2).values, "equipo gana": (df["tg"] > df["og"]).values, "partido 3+ goles": (df["tg"] + df["og"] >= 3).values}
    n = len(df); cut = int(n * 0.7); eids = df["eid"].astype(str).values
    te_e = eids[cut:]; u = np.unique(te_e); idx = {k: np.where(te_e == k)[0] for k in u}
    out = {"experimento": 26, "n_entrena": cut, "n_prueba": n - cut, "pares": {}}
    pvals = []
    for an, a in A.items():
        for bn, b in B.items():
            atr, btr, ate, bte = a[:cut], b[:cut], a[cut:], b[cut:]
            pa, pb, pab = atr.mean(), btr.mean(), (atr & btr).mean()
            lift = pab / (pa * pb)
            y = (ate & bte).astype(float)
            p_ind = np.full(len(y), pa * pb); p_lift = np.full(len(y), min(0.999, pa * pb * lift))
            b_ind, b_lift = (p_ind - y) ** 2, (p_lift - y) ** 2
            imp = (b_ind.mean() - b_lift.mean()) / b_ind.mean() * 100
            bs = []
            for _ in range(1000):
                pick = RNG.choice(u, size=len(u), replace=True); ii = np.concatenate([idx[k] for k in pick])
                bs.append((b_ind[ii].mean() - b_lift[ii].mean()) / b_ind[ii].mean() * 100)
            bs = np.array(bs); ic = [round(float(np.percentile(bs, 2.5)), 2), round(float(np.percentile(bs, 97.5)), 2)]
            p = float(2 * min((bs <= 0).mean(), (bs >= 0).mean())); pvals.append(p)
            real_lift_te = (ate & bte).mean() / (ate.mean() * bte.mean())
            out["pares"][f"{an} + {bn}"] = dict(lift_entrena=round(float(lift), 3), lift_prueba=round(float(real_lift_te), 3),
                                                 p_conjunta_real=round(float(y.mean()) * 100, 2), p_producto=round(float(pa * pb) * 100, 2),
                                                 mejora_brier_pct=round(float(imp), 2), ic95=ic, p=p)
    # Benjamini-Hochberg
    keys = list(out["pares"]); order = np.argsort(pvals); m = len(pvals); ok = np.zeros(m, bool)
    for r, i in enumerate(order, 1):
        if pvals[i] <= 0.05 * r / m: ok[order[:r]] = True
    for k, o in zip(keys, ok):
        v = out["pares"][k]; v["acepta"] = bool(o and v["mejora_brier_pct"] >= 0.5 and v["ic95"][0] > 0)
    json.dump(out, open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    for k, v in out["pares"].items(): print(k, v)


if __name__ == "__main__":
    main()
