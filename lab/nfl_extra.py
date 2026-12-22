"""Laboratorio NRNM · Experimento 18 · NFL: acarreos, tackles, recepción/carrera más larga y touchdowns por equipo.

Criterios fijados antes (lab/criterios_mercados.md): un modelo se acepta si mejora al modelo simple (M0) con
Benjamini-Hochberg q=0.10, mejora ≥ 0.5 % e IC 95 % (bootstrap) sin cruzar 0, en temporadas de PRUEBA que no se usaron para
elegir nada. Entrenamiento: 2024. Prueba: 2025 y 2026 a la fecha. Cada predicción usa sólo semanas anteriores.
No hay momios históricos de estos mercados: el techo es «mejor que lo simple»; después, simulación prospectiva.

Datos reales (nflverse, gratis): stats_player_week (acarreos, tackles), play_by_play (jugadas: más larga, TD por equipo),
nfldata games.csv (líneas de cierre → puntos implícitos de cada equipo).

  Acarreos      M0 media de la posición · M1 EWMA del jugador (vida media 4) encogida · M2 M1 × (puntos implícitos/22.5)^β
  Tackles       M0 media de la posición · M1 EWMA del jugador encogida
  Más larga     (recepción y carrera) M0 distribución de la posición · M1 máximo de n jugadas con la distribución de yardas
                del jugador (encogida a la de su posición) y n = sus jugadas esperadas. Se evalúa con Brier en 15.5 / 20.5 / 25.5 yd.
  TD por equipo M0 media de la liga (Poisson) · M1 Poisson con λ = a × puntos implícitos (a de entrenamiento)
"""
from __future__ import annotations

import json, math, os, sys

import numpy as np
import pandas as pd
from scipy.stats import nbinom, poisson

sys.path.insert(0, os.path.dirname(__file__))
from futbol_mercados import boot  # noqa: E402

D = os.environ.get("NFL_DIR", "/tmp/nfl")
OUT = os.path.join(os.path.dirname(__file__), "resultados", "nfl_extra.json")
TRAIN, TEST = {2024}, {2025, 2026}


def pval(d):
    se = d.std(ddof=1) / math.sqrt(len(d)); z = d.mean() / se if se else 0
    return 0.5 * math.erfc(-z / math.sqrt(2))


def bh(tests, q=0.10):
    t = sorted(tests, key=lambda x: x[2]); m = len(t); ok = set(); k = 0
    for i, (a, b, p) in enumerate(t, 1):
        if p <= q * i / m: k = i
    for a, b, p in t[:k]: ok.add((a, b))
    return ok


def nbll(y, mu, r):
    mu = np.maximum(mu, 1e-6)
    if r is None: return -poisson.logpmf(y, mu)
    return -nbinom.logpmf(y, r, r / (r + mu))


def disp(y, mu):
    best, bv = None, None
    for r in (1, 2, 3, 5, 8, 12, 20, 50, None):
        v = nbll(y, mu, r).mean()
        if bv is None or v < bv: best, bv = r, v
    return best


def gewm(df, col, hl, key):
    sh = df.groupby(key, sort=False)[col].shift(1)
    return sh.groupby(df[key], sort=False).ewm(halflife=hl, min_periods=1).mean().reset_index(level=0, drop=True).reindex(df.index)


def implied(g):
    """Puntos implícitos de cada equipo por partido desde el cierre (total y hándicap de nfldata)."""
    g = g[g.total_line.notna() & g.spread_line.notna()].copy()
    h = g.assign(team=g.home_team, pts_imp=(g.total_line + g.spread_line) / 2)
    a = g.assign(team=g.away_team, pts_imp=(g.total_line - g.spread_line) / 2)
    return pd.concat([h, a])[["season", "week", "team", "pts_imp"]]


def count_model(s, col, pos_ok, name, imp=None):
    d = s[s.position.isin(pos_ok)].sort_values(["season", "week"]).reset_index(drop=True)
    d["app"] = d.groupby("player_id").cumcount()
    d["y"] = d[col].fillna(0)
    d["pos_mean"] = d.groupby(["position"])["y"].transform(lambda x: x.shift(1).expanding().mean())
    d["ew"] = gewm(d, "y", 4, "player_id")
    n = d["app"]; w = n / (n + 4)
    d["m1"] = (w * d["ew"].fillna(d["pos_mean"]) + (1 - w) * d["pos_mean"]).clip(lower=0.05)
    d["m0"] = d["pos_mean"].clip(lower=0.05)
    res = dict(nombre=name, modelos={})
    tr = d.season.isin(TRAIN) & (d.app >= 3) & d.m0.notna(); te = d.season.isin(TEST) & (d.app >= 3) & d.m0.notna()
    cands = {"M1": d["m1"]}
    if imp is not None:
        d = d.merge(imp, left_on=["season", "week", "team"], right_on=["season", "week", "team"], how="left")
        f = (d["pts_imp"] / 22.5).fillna(1).clip(0.5, 1.8)
        tr = d.season.isin(TRAIN) & (d.app >= 3) & d.m0.notna(); te = d.season.isin(TEST) & (d.app >= 3) & d.m0.notna()
        best = min((0.0, 0.25, 0.5, 0.75, 1.0), key=lambda b: nbll(d.loc[tr, "y"], (d.loc[tr, "m1"] * f[tr] ** b).values, None).mean())
        cands["M2"] = d["m1"] * f ** best; res["beta_puntos_implicitos"] = best
    r0 = disp(d.loc[tr, "y"].values, d.loc[tr, "m0"].values)
    base = nbll(d.loc[te, "y"].values, d.loc[te, "m0"].values, r0)
    res["n_entrenamiento"], res["n_prueba"] = int(tr.sum()), int(te.sum())
    tests = []
    for nm, mu in cands.items():
        r = disp(d.loc[tr, "y"].values, mu[tr].values)
        v = nbll(d.loc[te, "y"].values, mu[te].values, r); dd = v - base; lo, hi = boot(dd)
        res["modelos"][nm] = dict(nll=round(float(v.mean()), 4), mejora_pct=round(float(-dd.mean() / base.mean() * 100), 2), ic95=[round(lo, 5), round(hi, 5)],
                                  dispersion=r, mae=round(float(np.abs(mu[te].values - d.loc[te, "y"].values).mean()), 3))
        tests.append((name, nm, pval(dd)))
    res["modelos"]["M0"] = dict(nll=round(float(base.mean()), 4), dispersion=r0)
    return res, tests


def pbp():
    cols = ["game_id", "season", "week", "posteam", "defteam", "receiver_player_id", "rusher_player_id", "yards_gained", "complete_pass",
            "rush_attempt", "touchdown", "td_team", "play_type"]
    return pd.concat([pd.read_csv(os.path.join(D, f"play_by_play_{y}.csv.gz"), usecols=cols, low_memory=False) for y in (2024, 2025, 2026)
                      if os.path.exists(os.path.join(D, f"play_by_play_{y}.csv.gz"))])


def longest(P, kind):
    """Más larga (recepción o carrera) por jugador y partido; Brier en 15.5/20.5/25.5 yardas."""
    if kind == "rec":
        q = P[(P.complete_pass == 1) & P.receiver_player_id.notna()].rename(columns={"receiver_player_id": "pid"})
    else:
        q = P[(P.rush_attempt == 1) & P.rusher_player_id.notna()].rename(columns={"rusher_player_id": "pid"})
    q = q[["game_id", "season", "week", "pid", "yards_gained"]].dropna()
    g = q.groupby(["game_id", "season", "week", "pid"]).agg(n=("yards_gained", "size"), mx=("yards_gained", "max")).reset_index()
    g = g.sort_values(["season", "week"]).reset_index(drop=True)
    g["app"] = g.groupby("pid").cumcount()
    lines = (15.5, 20.5, 25.5) if kind == "rec" else (9.5, 14.5, 19.5)
    # M0: proporción histórica de la liga (antes de la semana) de partidos con más larga > línea, entre jugadores con ≥ 3 previos
    out = dict(nombre="recepción más larga" if kind == "rec" else "carrera más larga", lineas=list(lines), modelos={})
    seq = {}  # pid -> lista de yardas previas
    rows = []
    for (s, w), grp in g.groupby(["season", "week"], sort=True):
        hist_all = np.concatenate([np.array(v["y"], float) for v in seq.values() if v["y"]]) if seq else np.array([])
        for _, r in grp.iterrows():
            prev = seq.get(r.pid)
            if prev is not None and len(prev["n"]) >= 3 and len(hist_all) > 500:
                ys = np.array(prev["y"]); k = len(ys)
                lam = float(pd.Series(prev["n"]).ewm(halflife=4).mean().iloc[-1])
                row = dict(season=s, n_pred=lam, mx=r.mx)
                for L in lines:
                    p_pl = (ys > L).mean(); p_lg = (hist_all > L).mean()
                    p1 = (k * p_pl + 30 * p_lg) / (k + 30)                     # prob. de que UNA jugada pase L (encogida)
                    row[f"m1_{L}"] = 1 - math.exp(-lam * p1)                    # máximo de n~Poisson(λ) jugadas
                    row[f"y_{L}"] = int(r.mx > L)
                rows.append(row)
        for _, r in grp.iterrows():
            d = seq.setdefault(r.pid, {"y": [], "n": []})
            d["n"].append(r.n)
        for (gid, pid), yy in q[(q.season == s) & (q.week == w)].groupby(["game_id", "pid"])["yards_gained"]:
            seq.setdefault(pid, {"y": [], "n": []})["y"].extend(yy.tolist())
    R = pd.DataFrame(rows)
    tr = R.season.isin(TRAIN); te = R.season.isin(TEST)
    tests = []
    for L in lines:
        base_rate = R.loc[tr, f"y_{L}"].mean()                               # M0: tasa de entrenamiento
        y = R.loc[te, f"y_{L}"].values; p1 = R.loc[te, f"m1_{L}"].clip(0.01, 0.99).values
        b0 = (base_rate - y) ** 2; b1 = (p1 - y) ** 2; dd = b1 - b0; lo, hi = boot(dd)
        out["modelos"][f"M1_{L}"] = dict(brier=round(float(b1.mean()), 4), brier_M0=round(float(b0.mean()), 4),
                                         mejora_pct=round(float(-dd.mean() / b0.mean() * 100), 2), ic95=[round(lo, 5), round(hi, 5)],
                                         pred=round(float(p1.mean()) * 100, 1), real=round(float(y.mean()) * 100, 1))
        tests.append((out["nombre"], f"M1_{L}", pval(dd)))
    out["n_prueba"] = int(te.sum())
    return out, tests


def team_tds(P, imp):
    t = P[(P.touchdown == 1) & P.td_team.notna()].groupby(["game_id", "season", "week", "td_team"]).size().rename("td").reset_index()
    games = P.groupby(["game_id", "season", "week"])[["posteam", "defteam"]].first().reset_index()
    teams = pd.concat([games.assign(team=games.posteam), games.assign(team=games.defteam)])[["game_id", "season", "week", "team"]].dropna().drop_duplicates()
    d = teams.merge(t.rename(columns={"td_team": "team"}), on=["game_id", "season", "week", "team"], how="left").fillna({"td": 0})
    d = d.merge(imp, on=["season", "week", "team"], how="left").dropna(subset=["pts_imp"])
    tr = d.season.isin(TRAIN); te = d.season.isin(TEST)
    lam0 = d.loc[tr, "td"].mean()
    a = d.loc[tr, "td"].sum() / d.loc[tr, "pts_imp"].sum()
    y = d.loc[te, "td"].values
    b0 = -poisson.logpmf(y, lam0); b1 = -poisson.logpmf(y, a * d.loc[te, "pts_imp"].values); dd = b1 - b0; lo, hi = boot(dd)
    # calibración de P(≥ 3 TD)
    p3 = 1 - poisson.cdf(2, a * d.loc[te, "pts_imp"].values)
    return dict(nombre="touchdowns por equipo", n_prueba=int(te.sum()), a_td_por_punto=round(float(a), 5), lam_M0=round(float(lam0), 3),
                modelos=dict(M1=dict(nll=round(float(b1.mean()), 4), nll_M0=round(float(b0.mean()), 4), mejora_pct=round(float(-dd.mean() / b0.mean() * 100), 2),
                                     ic95=[round(lo, 5), round(hi, 5)])),
                calibracion_3mas=dict(pred=round(float(p3.mean()) * 100, 1), real=round(float((y >= 3).mean()) * 100, 1))), [("touchdowns por equipo", "M1", pval(dd))]


if __name__ == "__main__":
    s = pd.concat([pd.read_csv(os.path.join(D, f"stats_{y}.csv"), low_memory=False) for y in (2024, 2025, 2026)])
    s = s[s.season_type.isin(["REG", "POST"])].copy()
    s["tackles"] = s.def_tackles_solo.fillna(0) + s.def_tackle_assists.fillna(0)
    g = pd.read_csv(os.path.join(D, "games.csv")); imp = implied(g[g.season >= 2024])
    R, T = {}, []
    r, t = count_model(s, "carries", ["RB", "QB", "WR"], "acarreos", imp); R["acarreos"] = r; T += t
    r, t = count_model(s[s.tackles > 0].pipe(lambda x: s[s.player_id.isin(x.player_id.unique())]), "tackles", ["LB", "DB", "CB", "S", "SS", "FS", "DE", "DT", "DL", "OLB", "ILB", "MLB"], "tackles"); R["tackles"] = r; T += t
    P = pbp()
    for k in ("rec", "rush"):
        r, t = longest(P, k); R[r["nombre"]] = r; T += t
    r, t = team_tds(P, imp); R["td_equipo"] = r; T += t
    ok = bh(T)
    for k, o in R.items():
        for nm, v in o["modelos"].items():
            if "mejora_pct" not in v: continue
            v["bh_pasa"] = (o["nombre"], nm) in ok
            v["acepta_vs_M0"] = bool(v["bh_pasa"] and v["mejora_pct"] >= 0.5 and v["ic95"][1] < 0)
    json.dump(R, open(OUT, "w"), ensure_ascii=False, indent=1, default=float)
    for k, o in R.items():
        print(k, json.dumps(o["modelos"], ensure_ascii=False))
