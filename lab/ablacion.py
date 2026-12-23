"""Laboratorio NRNM · Experimento 25 · Ablación sistemática y permutation importance (T157, T158; mide T085 en fútbol).

Pregunta: ¿qué variable aporta de verdad a los modelos por jugador? Para cada grupo de variables se reentrena SIN él
(ablación) y se mide cuánto empeora la devianza de Poisson en la prueba. Además, permutation importance (barajar una
variable en la prueba) sobre el modelo completo. Todo con datos reales guardados (APUESTAS_DB).

Conjuntos (sólo información ANTERIOR al partido; nada del futuro):
- NFL (nflverse, tabla nfl_jp): yardas por recepción y recepciones de receptores (≥ 3 juegos previos en la temporada).
  Variables: media móvil del jugador (yardas, recepciones, objetivos), su parte de objetivos del equipo, volumen de pase
  del equipo, yardas por recepción que permite el rival, semana.
- Fútbol (ESPN, tabla fut_jp): remates del jugador. Variables: media móvil de remates, a puerta y minutos del jugador,
  TITULAR (alineación confirmada: T085), remates del equipo, remates que concede el rival, local/visitante.
Modelo: HistGradientBoostingRegressor con pérdida Poisson (y una regresión de Poisson lineal como control).
Validación: cronológica (80 % primero entrena, 20 % último prueba). Línea base M0: la media móvil del propio jugador.
IC 95 %: bootstrap pareado por partido (1000). Criterio fijado antes: una variable «aporta» si quitarla empeora la devianza
≥ 0.5 % con IC que no cruza 0.
"""
from __future__ import annotations

import json, os, sqlite3, sys
import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.linear_model import PoissonRegressor
from sklearn.inspection import permutation_importance
from sklearn.metrics import mean_poisson_deviance

OUT = os.path.join(os.path.dirname(__file__), "resultados", "ablacion.json")
RNG = np.random.default_rng(25)


def _ewm(s, hl=4):
    return s.shift(1).ewm(halflife=hl, min_periods=1).mean()


def nfl(c):
    df = pd.read_sql("SELECT season, week, game_id, player_id, team, opp, position, targets, receptions, rec_yds FROM nfl_jp "
                     "WHERE position IN ('WR','TE','RB')", c)
    df = df.sort_values(["season", "week"]).reset_index(drop=True)
    df[["targets", "receptions", "rec_yds"]] = df[["targets", "receptions", "rec_yds"]].fillna(0)
    g = df.groupby(["season", "player_id"], group_keys=False)
    df["p_yds"] = g["rec_yds"].apply(_ewm); df["p_rec"] = g["receptions"].apply(_ewm); df["p_tgt"] = g["targets"].apply(_ewm)
    df["n_prev"] = g.cumcount()
    team = df.groupby(["season", "week", "team"], as_index=False)["targets"].sum().rename(columns={"targets": "t_tgt"}).sort_values(["season", "week"])
    team["t_vol"] = team.groupby(["season", "team"])["t_tgt"].transform(lambda s: s.shift(1).ewm(halflife=4, min_periods=1).mean())
    df = df.merge(team[["season", "week", "team", "t_vol"]], on=["season", "week", "team"], how="left")
    df["p_share"] = df["p_tgt"] / df["t_vol"].replace(0, np.nan)
    allowed = df.groupby(["season", "week", "opp"], as_index=False).agg(a_yds=("rec_yds", "sum"), a_rec=("receptions", "sum")).sort_values(["season", "week"])
    allowed["o_ypr"] = allowed.groupby(["season", "opp"], group_keys=False).apply(lambda x: (x["a_yds"].shift(1).rolling(6, min_periods=2).sum() / x["a_rec"].shift(1).rolling(6, min_periods=2).sum()))
    df = df.merge(allowed[["season", "week", "opp", "o_ypr"]], on=["season", "week", "opp"], how="left")
    df = df[(df["n_prev"] >= 3) & (df["p_tgt"] > 0.5)].dropna(subset=["p_yds", "p_share", "o_ypr", "t_vol"])
    groups = {"forma del jugador (yardas)": ["p_yds"], "forma del jugador (recepciones)": ["p_rec"], "objetivos del jugador": ["p_tgt"],
              "parte de objetivos del equipo": ["p_share"], "volumen de pase del equipo": ["t_vol"], "defensa rival (yardas por recepción)": ["o_ypr"], "semana": ["week"]}
    return df.sort_values(["season", "week"]), groups, {"rec_yds": "p_yds", "receptions": "p_rec"}, "game_id"


def futbol(c):
    df = pd.read_sql("SELECT eid, start_ts, side, team_id, opp_id, pid, starter, mins, shots, sot FROM fut_jp WHERE pos != 'G'", c)
    df = df.sort_values("start_ts").reset_index(drop=True)
    df[["shots", "sot", "mins"]] = df[["shots", "sot", "mins"]].fillna(0)
    g = df.groupby("pid", group_keys=False)
    df["p_sh"] = g["shots"].apply(_ewm); df["p_sot"] = g["sot"].apply(_ewm); df["p_min"] = g["mins"].apply(_ewm); df["n_prev"] = g.cumcount()
    tm = df.groupby(["eid", "start_ts", "team_id", "opp_id"], as_index=False)["shots"].sum().sort_values("start_ts")
    tm["t_sh"] = tm.groupby("team_id")["shots"].transform(lambda s: s.shift(1).ewm(halflife=4, min_periods=1).mean())
    tm["o_conc"] = tm.groupby("opp_id")["shots"].transform(lambda s: s.shift(1).ewm(halflife=4, min_periods=1).mean())
    df = df.merge(tm[["eid", "team_id", "t_sh", "o_conc"]], on=["eid", "team_id"], how="left")
    df["home"] = (df["side"] == "home").astype(int); df["starter"] = df["starter"].fillna(0).astype(int)
    df = df[(df["n_prev"] >= 5)].dropna(subset=["p_sh", "t_sh", "o_conc"])
    groups = {"forma del jugador (remates)": ["p_sh"], "forma del jugador (a puerta)": ["p_sot"], "minutos recientes": ["p_min"],
              "titular (alineación confirmada)": ["starter"], "remates del equipo": ["t_sh"], "remates que concede el rival": ["o_conc"], "local": ["home"]}
    return df.sort_values("start_ts"), groups, {"shots": "p_sh"}, "eid"


def boot_rel(base_dev, alt_dev, game_ids, B=1000):
    """IC 95 % del cambio relativo de devianza (alt vs base), bootstrap pareado por partido."""
    gids = pd.Series(game_ids).astype(str).values
    u = np.unique(gids); idx = {k: np.where(gids == k)[0] for k in u}
    out = []
    for _ in range(B):
        pick = RNG.choice(u, size=len(u), replace=True)
        ii = np.concatenate([idx[k] for k in pick])
        b, a = base_dev[ii].mean(), alt_dev[ii].mean()
        out.append((a - b) / b * 100)
    return [round(float(np.percentile(out, 2.5)), 2), round(float(np.percentile(out, 97.5)), 2)]


def unit_dev(y, mu):
    mu = np.clip(mu, 1e-6, None)
    with np.errstate(divide="ignore", invalid="ignore"):
        t = np.where(y > 0, y * np.log(y / mu), 0.0)
    return 2 * (t - (y - mu))


def run(name, df, groups, targets, gcol):
    feats = [f for v in groups.values() for f in v]
    n = len(df); cut = int(n * 0.8)
    tr, te = df.iloc[:cut], df.iloc[cut:]
    res = {"n_entrena": int(len(tr)), "n_prueba": int(len(te)), "objetivos": {}}
    for y, base_col in targets.items():
        ytr, yte = np.clip(tr[y].values.astype(float), 0, None), np.clip(te[y].values.astype(float), 0, None)   # yardas negativas (raras) -> 0
        def fit(cols):
            m = HistGradientBoostingRegressor(loss="poisson", max_iter=250, learning_rate=0.05, max_leaf_nodes=15, min_samples_leaf=40, random_state=0)
            m.fit(tr[cols].values, ytr); return m
        full = fit(feats); mu_full = full.predict(te[feats].values); d_full = unit_dev(yte, mu_full)
        d_m0 = unit_dev(yte, te[base_col].values)
        lin = PoissonRegressor(alpha=1e-3, max_iter=400).fit(tr[feats].fillna(0).values, ytr); d_lin = unit_dev(yte, lin.predict(te[feats].fillna(0).values))
        o = {"devianza_M0": round(float(d_m0.mean()), 4), "devianza_completo": round(float(d_full.mean()), 4), "devianza_lineal": round(float(d_lin.mean()), 4),
             "mejora_vs_M0_pct": round(float((d_m0.mean() - d_full.mean()) / d_m0.mean() * 100), 2),
             "ic95_vs_M0": [-x for x in boot_rel(d_m0, d_full, te[gcol].values)][::-1], "ablacion": {}, "permutacion": {}}
        for gname, cols in groups.items():
            keep = [f for f in feats if f not in cols]
            m = fit(keep); d = unit_dev(yte, m.predict(te[keep].values))
            pct = (d.mean() - d_full.mean()) / d_full.mean() * 100
            ic = boot_rel(d_full, d, te[gcol].values)
            o["ablacion"][gname] = dict(empeora_pct=round(float(pct), 2), ic95=ic, aporta=bool(pct >= 0.5 and ic[0] > 0))
        pi = permutation_importance(full, te[feats].values, yte, n_repeats=5, random_state=0,
                                    scoring=lambda est, X, yy: -mean_poisson_deviance(yy, np.clip(est.predict(X), 1e-6, None)))
        base = mean_poisson_deviance(yte, np.clip(mu_full, 1e-6, None))
        for f, mimp, simp in zip(feats, pi.importances_mean, pi.importances_std):
            o["permutacion"][f] = dict(empeora_pct=round(float(mimp / base * 100), 2), sd_pct=round(float(simp / base * 100), 2))
        res["objetivos"][y] = o
        print(name, y, "M0", o["devianza_M0"], "completo", o["devianza_completo"], {k: v["empeora_pct"] for k, v in o["ablacion"].items()}, flush=True)
    return res


def main():
    c = sqlite3.connect(os.environ["APUESTAS_DB"])
    out = {"experimento": 25, "fecha": pd.Timestamp.now(tz="America/Mexico_City").strftime("%Y-%m-%d"),
           "criterio": "una variable aporta si quitarla empeora la devianza ≥ 0.5 % con IC 95 % > 0 (bootstrap por partido)"}
    for name, fn in (("nfl", nfl), ("futbol", futbol)):
        df, groups, targets, gcol = fn(c)
        out[name] = run(name, df, groups, targets, gcol)
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    json.dump(out, open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("guardado", OUT)


if __name__ == "__main__":
    main()
