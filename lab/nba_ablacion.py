"""Laboratorio NRNM · Experimento 33 · 7) ¿qué variables aportan? Se quita un grupo a la vez y se vuelve a entrenar hacia adelante.

Uso: python lab/nba_ablacion.py X.parquet SALIDA.json     Modelo: Ridge sobre el margen (el más simple de los mejores). Temporadas 2022-23 a 2025-26.
Positivo = quitarla empeora (la variable aporta). Con intervalo por jornada. Una variable «no demostrada» no se quita sola: se reporta.
"""
from __future__ import annotations

import json, os, sys
import numpy as np
import pandas as pd
from scipy.stats import norm
from sklearn.linear_model import Ridge

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from lab.nba_modelos import Escala, prepara
from server.nba_motor import VARS

G = {"Elo": ["elo_d"], "Kalman": ["kal_d"], "Bayesiano": ["bay_d"], "Eficiencia neta": ["net_d"], "Las tres fuerzas (Kalman, Bayes, Elo)": ["elo_d", "kal_d", "bay_d"], "Forma últimos 5 y 10": ["l5_d", "l10_d"],
     "Cuatro factores": ["tiro_d", "per_d", "reo_d", "tl_d", "tiroc_d", "perc_d", "reoc_d", "tlc_d"], "Fuerza en casa del equipo": ["casa_d"], "Descanso y back-to-back": ["desc_d", "b2b_h", "b2b_a"], "Carga de 7 días": ["carga_d"],
     "Viaje y husos": ["viaje_a", "huso_a"], "Altitud": ["altura"], "Bajas netas (minutos y valor)": ["vmin_d", "vval_d"], "Talento disponible": ["talento_d"], "Todo lo de alineación": ["vmin_d", "vval_d", "talento_d", "cont_d", "tit_d", "hhi_d"],
     "Continuidad, titulares que faltan y concentración": ["cont_d", "tit_d", "hhi_d"], "Volatilidad": ["sd_s"], "Momento de la temporada": ["fase"]}


def oof(x, V, T=(2023, 2024, 2025, 2026)):
    out = []
    for t in T:
        tr, te = x[x.temp < t], x[(x.temp == t) & (x.tipo == 2)]; w = .85 ** (t - 1 - tr.temp.to_numpy()); e = Escala(tr[V].to_numpy(float)); y = np.clip(tr.y_mar.to_numpy(float), -30, 30)
        m = Ridge(alpha=150).fit(e(tr[V].to_numpy(float)), y, sample_weight=w); s = np.sqrt(np.average((tr.y_mar - m.predict(e(tr[V].to_numpy(float)))) ** 2, weights=w)); mu = m.predict(e(te[V].to_numpy(float)))
        p = np.clip(norm.cdf(mu / s), .01, .99); out.append(np.c_[-np.log(np.where(te.y_mar > 0, p, 1 - p)), np.abs(te.y_mar - mu), (te.ts - 36000) // 86400])
    return np.vstack(out)


if __name__ == "__main__":
    x = prepara(pd.read_parquet(sys.argv[1])); b = oof(x, list(VARS)); r = np.random.default_rng(7); k, ix = np.unique(b[:, 2], return_inverse=True); q = r.integers(0, len(k), (2000, len(k))); c = np.bincount(ix); out = dict(n=len(b), logloss=round(b[:, 0].mean(), 5), mae=round(b[:, 1].mean(), 3), grupos={})
    for n, L in G.items():
        a = oof(x, [v for v in VARS if v not in L]); d = a[:, 0] - b[:, 0]; s = np.bincount(ix, d); m = np.sort(s[q].sum(1) / c[q].sum(1)); ic = [round(float(m[50]), 5), round(float(m[1949]), 5)]
        out["grupos"][n] = dict(aporta=round(float(d.mean()), 5), ic=ic, mae=round(float((a[:, 1] - b[:, 1]).mean()), 4), veredicto="aporta" if ic[0] > 0 else "estorba" if ic[1] < 0 else "no demostrada")
    json.dump(out, open(sys.argv[2], "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    for n, u in sorted(out["grupos"].items(), key=lambda t: -t[1]["aporta"]): print(f"{n:52} {u}")
