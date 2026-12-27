"""Laboratorio NRNM · Experimento 33 · 5) cómo se mueven los jugadores con su equipo (parámetros del simulador).

Uso: python lab/nba_sim_jugadores.py CARPETA_BOX SALIDA.json      (temporadas 2022-23 a 2025-26; no usa 2026-27)
Elasticidad: si el equipo anota 10 % más de lo suyo, ¿cuánto sube cada estadística del jugador? Minutos: qué les pasa a titulares y suplentes
según la diferencia final y en prórroga. Correlación real entre compañeros (para comprobar después lo que produce el simulador).
"""
from __future__ import annotations

import json, os, sys
import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from lab.nba_modelos_datos import filas

S = ["pts", "reb", "ast", "fg3", "stl", "blk", "tov", "fga", "fg3a", "fta"]


def main(d, sal):
    X = pd.concat([filas(d, y) for y in (2023, 2024, 2025, 2026)]); X = X[X["min"] > 0]; e = X.groupby(["eid", "team"]).agg(tp=("pts", "sum"), tm=("min", "sum")).reset_index()
    X = X.merge(e, on=["eid", "team"]).merge(e.rename(columns=dict(team="opp", tp="op", tm="om")), on=["eid", "opp"]).sort_values(["pid", "ts"]); g = X.groupby(["pid", "temp"])
    for s in S + ["min"]: X["b_" + s] = g[s].transform(lambda v: v.shift().rolling(12, min_periods=8).mean())
    te = X.drop_duplicates(["eid", "team"]).sort_values(["team", "ts"]); te["bt"] = te.groupby(["team", "temp"]).tp.transform(lambda v: v.shift().rolling(12, min_periods=8).mean()); X = X.merge(te[["eid", "team", "bt"]], on=["eid", "team"]).dropna(subset=["b_min", "bt"])
    X["rt"] = X.tp / X.bt - 1; X["mar"] = X.tp - X.op; X["ot"] = (X.tm - 240).clip(lower=0) // 24; P = dict(n=len(X), elasticidad={}, minutos={}, correlacion={}); reg = X[X.ot == 0]
    for s in S:
        v = reg[reg["b_" + s] > .4]; w = v["b_" + s]; r = (v[s] - v["b_" + s] * v["min"] / v.b_min) / v["b_" + s]; P["elasticidad"][s] = round(float((w * v.rt * r).sum() / (w * v.rt ** 2).sum()), 3)
    for n, a, b in (("alto", 28, 49), ("medio", 18, 28), ("bajo", 8, 18)):
        v = X[(X.b_min >= a) & (X.b_min < b)]; m0 = (v["min"] / v.b_min).mean(); f = lambda q: round(float((v[q]["min"] / v[q].b_min).mean() / m0), 4)
        P["minutos"][n] = dict(cerrado=f((v.ot == 0) & (v.mar.abs() <= 8)), medio=f((v.ot == 0) & v.mar.abs().between(9, 17)), paliza=f((v.ot == 0) & v.mar.abs().between(18, 27)), palizon=f((v.ot == 0) & (v.mar.abs() >= 28)), prorroga=f(v.ot >= 1),
                               sd=round(float((v["min"] / v.b_min).std()), 3))
    Z = X[X.b_min >= 24].copy()
    for s in ("pts", "reb", "ast"): Z["z_" + s] = Z[s] - Z["b_" + s]
    for s in ("pts", "reb", "ast"):
        G = Z.groupby(["eid", "team"])["z_" + s]; n = G.transform("size"); q = Z[n > 1]; k = q.groupby(["eid", "team"])["z_" + s].agg(["sum", "size", lambda v: (v ** 2).sum()]); k.columns = ["s", "n", "c"]
        P["correlacion"][s] = round(float(((k.s ** 2 - k.c)).sum() / (k.n * (k.n - 1)).sum() / (Z["z_" + s] ** 2).mean()), 4)
    P["correlacion"]["pts-ast mismo jugador"] = round(float(np.corrcoef(Z.z_pts, Z.z_ast)[0, 1]), 4); P["correlacion"]["pts-reb mismo jugador"] = round(float(np.corrcoef(Z.z_pts, Z.z_reb)[0, 1]), 4)
    json.dump(P, open(sal, "w"), indent=1); print(json.dumps(P))


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
