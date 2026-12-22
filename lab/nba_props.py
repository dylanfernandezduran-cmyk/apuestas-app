"""Laboratorio NRNM · Experimento 11 · NBA props por jugador (puntos, rebotes, asistencias, triples, robos, bloqueos, pérdidas)
y combinados (P+R+A, P+R, P+A, R+A, doble-doble).

Criterios fijados antes en lab/criterios_mercados.md.
Datos reales: boxscores de ESPN (lab/nba_boxscores.py). Entrenamiento: temporada 2025-26. Prueba: 2026-27 a la fecha.
Cada jugador-partido se predice sólo con partidos anteriores. Se exige ≥ 5 partidos previos en la temporada (si no: no se predice).

Modelos (media del conteo; distribución binomial negativa con dispersión por estadística estimada en entrenamiento):
  M0  promedio del jugador en la temporada (Poisson)
  M1  promedio de los últimos N partidos, N ∈ {5, 10, 20, 30} elegido en entrenamiento (Poisson)  ← ¿qué ventana predice?
  M2  minutos proyectados × tasa por minuto (promedios exponenciales con vida media elegida en entrenamiento, tasa encogida
      hacia la de su posición) + binomial negativa
  M3  M2 × contexto: rival (lo que permite por minuto en esa estadística), ritmo esperado (posesiones de ambos), local,
      2 días seguidos (factores con exponentes ajustados en entrenamiento)
  M4  gradient boosting (scikit-learn HistGradientBoosting, pérdida Poisson) con las mismas variables + ventanas 5/10/20;
      importancia por permutación en validación (último 20 % del entrenamiento)
Combinados: A = suma independiente; B = binomial negativa con la varianza que incluye las covarianzas entre estadísticas
(correlación de residuos estimada en entrenamiento). Doble-doble: Monte Carlo con cópula gaussiana (B) vs independiente (A),
con control de convergencia.
Mercado real: las líneas guardadas en la app (DraftKings, Pinnacle) de los partidos que tienen props; muestra chica.
"""
from __future__ import annotations

import json, math, os, sqlite3, sys
from collections import defaultdict

import numpy as np
import pandas as pd
from scipy.stats import nbinom, poisson, norm

sys.path.insert(0, os.path.dirname(__file__))
from futbol_mercados import boot  # noqa: E402

BOX = os.environ.get("NBA_BOX", "/tmp/nba/box.csv")
OUT = os.path.join(os.path.dirname(__file__), "resultados", "nba_props.json")
STATS = ["pts", "reb", "ast", "fg3m", "stl", "blk", "tov"]
COMBOS = {"pra": ("pts", "reb", "ast"), "pr": ("pts", "reb"), "pa": ("pts", "ast"), "ra": ("reb", "ast")}
TRAIN_SEASON, TEST_SEASON = 2026, 2027
K = 120


def nb_logpmf(y, mu, r):
    mu = np.maximum(mu, 1e-6)
    if r is None or r > 1e5: return poisson.logpmf(y, mu)
    return nbinom.logpmf(y, r, r / (r + mu))


def nb_sf(line, mu, r):
    """P(X > line)."""
    k = np.floor(line)
    if r is None or r > 1e5: return poisson.sf(k, mu)
    return nbinom.sf(k, r, r / (r + np.maximum(mu, 1e-6)))


def ewm(s, hl):
    """promedio exponencial de los partidos ANTERIORES (shift) con vida media hl partidos."""
    return s.shift(1).ewm(halflife=hl, min_periods=1).mean()


def features(df):
    df = df.sort_values(["date", "eid"]).copy()
    df["poss"] = df["fga"] + 0.44 * df["fta"] + df["tov"] - df["oreb"]
    df["date"] = pd.to_datetime(df["date"])
    g = df.groupby(["season", "pid"], group_keys=False)
    df["gp"] = g.cumcount()                                          # partidos previos en la temporada
    for st in STATS + ["min"]:
        df[f"sm_{st}"] = g[st].transform(lambda s: s.shift(1).expanding().mean())
        for n in (5, 10, 20, 30):
            df[f"l{n}_{st}"] = g[st].transform(lambda s, n=n: s.shift(1).rolling(n, min_periods=1).mean())
    df["prev_date"] = g["date"].shift(1)
    df["b2b"] = ((df["date"] - df["prev_date"]).dt.days == 1).astype(int)
    # equipo: posesiones por partido (ritmo) y lo que permite el rival por minuto de jugador en cada estadística
    tg = df.groupby(["season", "eid", "team", "opp", "date"], as_index=False).agg(poss=("poss", "sum"), **{st: (st, "sum") for st in STATS}, mins=("min", "sum"))
    tg = tg.sort_values("date")
    tg["pace_team"] = tg.groupby(["season", "team"])["poss"].transform(lambda s: s.shift(1).expanding().mean())
    allowed = tg.rename(columns={"team": "x", "opp": "team"})        # lo que hizo el rival contra «team»
    for st in STATS:
        allowed[f"pm_{st}"] = allowed[st] / allowed["mins"]
        allowed[f"allow_{st}"] = allowed.groupby(["season", "team"])[f"pm_{st}"].transform(lambda s: s.shift(1).expanding(min_periods=3).mean())
    allowed["pace_opp_allow"] = allowed.groupby(["season", "team"])["poss"].transform(lambda s: s.shift(1).expanding().mean())
    a = allowed[["season", "eid", "team"] + [f"allow_{st}" for st in STATS] + ["pace_opp_allow"]].rename(columns={"team": "opp"})
    df = df.merge(a, on=["season", "eid", "opp"], how="left")
    p = tg[["season", "eid", "team", "pace_team"]]
    df = df.merge(p, on=["season", "eid", "team"], how="left")
    # liga a la fecha (sin el futuro): por minuto y ritmo
    lg = tg.groupby(["season", "date"]).agg(**{st: (st, "sum") for st in STATS}, mins=("mins", "sum"), poss=("poss", "mean")).reset_index().sort_values("date")
    for st in STATS:
        lg[f"lg_{st}"] = lg.groupby("season")[st].transform(lambda s: s.shift(1).cumsum()) / lg.groupby("season")["mins"].transform(lambda s: s.shift(1).cumsum())
    lg["lg_pace"] = lg.groupby("season")["poss"].transform(lambda s: s.shift(1).expanding().mean())
    df = df.merge(lg[["season", "date"] + [f"lg_{st}" for st in STATS] + ["lg_pace"]], on=["season", "date"], how="left")
    return df.sort_values(["date", "eid"]).reset_index(drop=True)


def gewm(df, col, hl):
    """promedio exponencial de partidos ANTERIORES por jugador-temporada (vectorizado)."""
    key = df["season"].astype(str) + ":" + df["pid"].astype(str)
    sh = df.groupby(key, sort=False)[col].shift(1)
    return sh.groupby(key, sort=False).ewm(halflife=hl, min_periods=1).mean().reset_index(level=0, drop=True).reindex(df.index)


def add_rate_proj(df, hl_min, hl_rate, kmin):
    g = df.groupby(["season", "pid"], group_keys=False)
    df["proj_min"] = gewm(df, "min", hl_min)
    cmin = g["min"].cumsum() - df["min"]
    mden = gewm(df, "min", hl_rate).clip(lower=1)
    for st in STATS:
        rate = gewm(df, st, hl_rate) / mden
        lgr = df[f"lg_{st}"].fillna(df[f"lg_{st}"].mean())
        # encogimiento hacia la tasa de la liga según minutos jugados (kmin minutos de «pseudo-dato»)
        w = cmin / (cmin + kmin)
        df[f"rate_{st}"] = w * rate.fillna(lgr) + (1 - w) * lgr
        df[f"m2_{st}"] = df["proj_min"] * df[f"rate_{st}"]
    return df


def ctx_mu(df, st, ga, gp, gh, gb):
    opp = (df[f"allow_{st}"] / df[f"lg_{st}"]).fillna(1.0).clip(0.6, 1.6)
    pace = ((df["pace_team"] + df["pace_opp_allow"]) / (2 * df["lg_pace"])).fillna(1.0).clip(0.85, 1.15)
    return df[f"m2_{st}"] * opp ** ga * pace ** gp * np.exp(gh * (df["home"] - 0.5) + gb * df["b2b"])


def disp(y, mu):
    best = None
    for r in (1, 2, 3, 5, 8, 12, 20, 35, 60, 120, 1e9):
        ll = nb_logpmf(y, mu, r).sum()
        if best is None or ll > best[1]: best = (r, ll)
    return best[0]


def run():
    raw = pd.read_csv(BOX)
    df = features(raw)
    tr_all = df[(df.season == TRAIN_SEASON) & (df.gp >= 5)]
    res = dict(n_jugador_partido=dict(entrenamiento=int(len(tr_all)), prueba=int(((df.season == TEST_SEASON) & (df.gp >= 5)).sum())))
    # ----- 1) ventanas e hiperparámetros SÓLO con entrenamiento
    win = {}
    for st in STATS:
        sc = {n: float(-poisson.logpmf(tr_all[st], tr_all[f"l{n}_{st}"].clip(lower=0.05)).mean()) for n in (5, 10, 20, 30)}
        sc["temporada"] = float(-poisson.logpmf(tr_all[st], tr_all[f"sm_{st}"].clip(lower=0.05)).mean())
        win[st] = sc
    res["ventanas_entrenamiento"] = win
    bestN = {st: min((5, 10, 20, 30), key=lambda n: win[st][n]) for st in STATS}
    grid = []
    def sc(hm, hr, km):
        d = add_rate_proj(df.copy(), hm, hr, km); t = d[(d.season == TRAIN_SEASON) & (d.gp >= 5)]
        return float(np.mean([-poisson.logpmf(t[st], t[f"m2_{st}"].clip(lower=0.05)).mean() for st in STATS]))
    for hm in (3, 6, 12):
        for hr in (5, 10, 20, 40):
            grid.append(((hm, hr, 300), sc(hm, hr, 300)))
    (hm, hr, _), _ = min(grid, key=lambda x: x[1])
    for km in (100, 800):
        grid.append(((hm, hr, km), sc(hm, hr, km)))
    (hm, hr, km), _ = min(grid, key=lambda x: x[1])
    res["m2_rejilla"] = {f"min={a},tasa={b},k={c}": round(v, 5) for (a, b, c), v in grid}
    res["m2_hiperparametros"] = dict(vida_media_minutos=hm, vida_media_tasa=hr, encogimiento_min=km)
    df = add_rate_proj(df, hm, hr, km)
    tr = df[(df.season == TRAIN_SEASON) & (df.gp >= 5)].copy(); te = df[(df.season == TEST_SEASON) & (df.gp >= 5)].copy()
    # contexto: exponentes en entrenamiento (rejilla)
    ctx = {}
    for st in STATS:
        best = None
        for ga in (0, 0.5, 1.0):
            for gp in (0, 1.0):
                for gh in (0, 0.04):
                    for gb in (0, -0.04):
                        s = -poisson.logpmf(tr[st], ctx_mu(tr, st, ga, gp, gh, gb).clip(lower=0.05)).mean()
                        if best is None or s < best[1]: best = ((ga, gp, gh, gb), s)
        ctx[st] = best[0]
    res["m3_contexto"] = {st: dict(rival=v[0], ritmo=v[1], local=v[2], b2b=v[3]) for st, v in ctx.items()}
    # dispersión por estadística (entrenamiento, sobre M2)
    R = {st: disp(tr[st].values, tr[f"m2_{st}"].clip(lower=0.05).values) for st in STATS}
    res["dispersion"] = R
    # ----- M4 gradient boosting
    from sklearn.ensemble import HistGradientBoostingRegressor
    from sklearn.inspection import permutation_importance
    feats_base = ["proj_min", "gp", "b2b", "home", "starter_prev", "pace_team", "pace_opp_allow"]
    df["starter_prev"] = df.groupby(["season", "pid"])["starter"].shift(1).fillna(0)
    tr = df[(df.season == TRAIN_SEASON) & (df.gp >= 5)].copy(); te = df[(df.season == TEST_SEASON) & (df.gp >= 5)].copy()
    imp = {}
    gbm_mu = {}
    for st in STATS:
        F = feats_base + [f"rate_{st}", f"m2_{st}", f"l5_{st}", f"l10_{st}", f"l20_{st}", f"sm_{st}", f"allow_{st}", f"lg_{st}", "l5_min", "l10_min", "sm_min"]
        cut = int(len(tr) * 0.8)
        fit_df, val_df = tr.iloc[:cut], tr.iloc[cut:]
        m = HistGradientBoostingRegressor(loss="poisson", max_iter=300, learning_rate=0.05, max_leaf_nodes=31, min_samples_leaf=80, l2_regularization=1.0, random_state=0)
        m.fit(fit_df[F], fit_df[st])
        pi = permutation_importance(m, val_df[F], val_df[st], n_repeats=3, random_state=0, scoring="neg_mean_poisson_deviance")
        imp[st] = sorted(((f, round(float(v), 4)) for f, v in zip(F, pi.importances_mean)), key=lambda x: -x[1])[:8]
        m.fit(tr[F], tr[st])                    # reajuste con todo el entrenamiento; la prueba no se toca
        gbm_mu[st] = np.clip(m.predict(te[F]), 0.05, None)
    res["m4_importancia_validacion"] = imp
    # ----- 2) prueba
    out = {}
    tests = []
    for st in STATS:
        y = te[st].values
        mu = {"M0": te[f"sm_{st}"].clip(lower=0.05).values, "M1": te[f"l{bestN[st]}_{st}"].clip(lower=0.05).values,
              "M2": te[f"m2_{st}"].clip(lower=0.05).values, "M3": ctx_mu(te, st, *ctx[st]).clip(lower=0.05).values, "M4": gbm_mu[st]}
        rr = {"M0": None, "M1": None, "M2": R[st], "M3": R[st], "M4": R[st]}
        base = -nb_logpmf(y, mu["M0"], None)
        o = dict(n=int(len(y)), ventana_M1=bestN[st], modelos={})
        # línea sintética como la de una casa: promedio de los últimos 10 redondeado a .5
        line = np.floor(te[f"l10_{st}"].values) + 0.5
        for k in mu:
            nll = -nb_logpmf(y, mu[k], rr[k]); d = nll - base; lo, hi = boot(d)
            po = nb_sf(line, mu[k], rr[k]); br = float(np.mean((po - (y > line)) ** 2))
            q10 = nbinom.ppf(0.1, rr[k], rr[k] / (rr[k] + mu[k])) if rr[k] else poisson.ppf(0.1, mu[k])
            q90 = nbinom.ppf(0.9, rr[k], rr[k] / (rr[k] + mu[k])) if rr[k] else poisson.ppf(0.9, mu[k])
            o["modelos"][k] = dict(nll=round(float(nll.mean()), 4), mejora_pct=round(float(-d.mean() / base.mean() * 100), 2), ic95=[round(lo, 5), round(hi, 5)],
                                   mae=round(float(np.abs(mu[k] - y).mean()), 3), rmse=round(float(np.sqrt(((mu[k] - y) ** 2).mean())), 3),
                                   brier_linea=round(br, 4), cobertura80=round(float(((y >= q10) & (y <= q90)).mean()), 3))
            if k != "M0":
                se = d.std(ddof=1) / math.sqrt(len(d)); z = d.mean() / se if se else 0
                tests.append((st, k, 0.5 * math.erfc(-z / math.sqrt(2))))
        out[st] = o
        te[f"best_{st}"] = mu[min(("M2", "M3", "M4"), key=lambda k: o["modelos"][k]["nll"])]
    tests.sort(key=lambda t: t[2]); ok = set()
    for i, t in enumerate(tests, 1):
        if t[2] <= 0.10 * i / len(tests): ok = {(a, b) for a, b, _ in tests[:i]}
    for st, o in out.items():
        for k, v in o["modelos"].items():
            if k == "M0": continue
            v["bh_pasa"] = (st, k) in ok; v["acepta_vs_M0"] = bool(v["bh_pasa"] and v["mejora_pct"] >= 0.5 and v["ic95"][1] < 0)
        cand = [k for k, v in o["modelos"].items() if v.get("acepta_vs_M0")]
        o["elegido"] = min(cand, key=lambda k: o["modelos"][k]["nll"]) if cand else None
    res["estadisticas"] = out
    # ----- 3) combinados: correlación de residuos (entrenamiento) y prueba
    trr = tr.copy()
    for st in ("pts", "reb", "ast"):
        trr[f"z_{st}"] = (trr[st] - trr[f"m2_{st}"]) / np.sqrt(trr[f"m2_{st}"].clip(lower=0.05) * (1 + trr[f"m2_{st}"] / R[st]))
    corr = trr[[f"z_{s}" for s in ("pts", "reb", "ast")]].corr().values
    res["correlacion_residuos"] = dict(pts_reb=round(float(corr[0, 1]), 3), pts_ast=round(float(corr[0, 2]), 3), reb_ast=round(float(corr[1, 2]), 3))
    ci = {"pts": 0, "reb": 1, "ast": 2}
    comb = {}
    for name, parts in COMBOS.items():
        y = sum(te[p].values for p in parts)
        mus = [te[f"best_{p}"].values for p in parts]; var = [m * (1 + m / R[p]) for m, p in zip(mus, parts)]
        mtot = sum(mus); vind = sum(var); vcor = vind.copy()
        for i in range(len(parts)):
            for j in range(i + 1, len(parts)):
                vcor = vcor + 2 * corr[ci[parts[i]], ci[parts[j]]] * np.sqrt(var[i] * var[j])
        def nll_from_var(v):
            v = np.maximum(v, mtot * 1.0001); r = mtot ** 2 / (v - mtot)
            return -nbinom.logpmf(y, r, r / (r + mtot))
        a, b = nll_from_var(vind), nll_from_var(vcor); d = b - a; lo, hi = boot(d)
        comb[name] = dict(n=int(len(y)), nll_independiente=round(float(a.mean()), 4), nll_correlacionado=round(float(b.mean()), 4),
                          mejora_pct=round(float(-d.mean() / a.mean() * 100), 2), ic95=[round(lo, 5), round(hi, 5)], acepta=bool(hi < 0 and -d.mean() / a.mean() * 100 >= 0.5))
    res["combinados"] = comb
    # doble-doble: Monte Carlo (cópula gaussiana con la correlación de residuos) vs independiente, con convergencia
    rng = np.random.default_rng(3)
    sub = te.sample(min(1500, len(te)), random_state=1)
    mus = np.column_stack([sub[f"best_{s}"].values for s in ("pts", "reb", "ast")]); rs = [R["pts"], R["reb"], R["ast"]]
    ydd = ((sub[["pts", "reb", "ast"]].values >= 10).sum(1) >= 2).astype(int)
    ytd = ((sub[["pts", "reb", "ast"]].values >= 10).sum(1) >= 3).astype(int)
    L = np.linalg.cholesky(corr + 1e-9 * np.eye(3))
    TD = {}
    def sim(n, correl, need=2):
        z = rng.standard_normal((n, 3)); z = z @ L.T if correl else z
        u = norm.cdf(z)
        p = np.zeros(len(sub)); ptd = np.zeros(len(sub))
        for i in range(len(sub)):
            x = np.column_stack([nbinom.ppf(u[:, j], rs[j], rs[j] / (rs[j] + mus[i, j])) for j in range(3)])
            k = (x >= 10).sum(1); p[i] = (k >= 2).mean(); ptd[i] = (k >= 3).mean()
        TD[correl] = ptd
        return p
    conv = []
    for n in (2000, 10000):
        conv.append((n, sim(n, True)))
    p_corr = conv[-1][1]; p_ind = sim(10000, False)
    se = float(np.sqrt(p_corr * (1 - p_corr) / 10000).max())
    dif_conv = float(np.abs(conv[0][1] - conv[1][1]).max())
    def lls(p): p = np.clip(p, 1e-4, 1 - 1e-4); return -(ydd * np.log(p) + (1 - ydd) * np.log(1 - p))
    d = lls(p_corr) - lls(p_ind); lo, hi = boot(d)
    def lls2(p, y): p = np.clip(p, 1e-5, 1 - 1e-5); return -(y * np.log(p) + (1 - y) * np.log(1 - p))
    dtd = lls2(TD[True], ytd) - lls2(TD[False], ytd); lo3, hi3 = boot(dtd)
    res["triple_doble"] = dict(n=int(len(ytd)), casos=int(ytd.sum()), tasa_real=round(float(ytd.mean()) * 100, 3), pred_corr=round(float(TD[True].mean()) * 100, 3),
                               pred_ind=round(float(TD[False].mean()) * 100, 3), logloss_corr=round(float(lls2(TD[True], ytd).mean()), 5),
                               logloss_ind=round(float(lls2(TD[False], ytd).mean()), 5), ic95_corr_menos_ind=[round(lo3, 5), round(hi3, 5)],
                               nota="evento muy raro: muestra insuficiente para validar")
    res["doble_doble"] = dict(n=int(len(ydd)), tasa_real=round(float(ydd.mean()), 4), pred_corr=round(float(p_corr.mean()), 4), pred_ind=round(float(p_ind.mean()), 4),
                              logloss_corr=round(float(lls(p_corr).mean()), 4), logloss_ind=round(float(lls(p_ind).mean()), 4), ic95_corr_menos_ind=[round(lo, 5), round(hi, 5)],
                              montecarlo=dict(simulaciones=10000, error_estandar_max=round(se, 4), max_dif_2000_vs_10000=round(dif_conv, 4)))
    # ----- 4) mercado real: líneas guardadas (DraftKings y Pinnacle) de los partidos de prueba que tienen props
    res["mercado"] = market_check(te, R)
    return res


KEYMAP = {"pts": "pts", "reb": "reb", "ast": "ast", "fg3": "fg3m", "stl": "stl", "blk": "blk", "tov": "tov"}


def market_check(te, R):
    db = os.environ.get("APUESTAS_DB", "/tmp/st/h4.db")
    if not os.path.exists(db): return None
    c = sqlite3.connect(db)
    rows = c.execute("""SELECT eid, src, book, pkey, key, side, line, price, ts FROM prop_odds WHERE league='nba' AND key IN ('pts','reb','ast','fg3','stl','blk','tov')
                        AND book IN ('draftkings','pinnacle') ORDER BY ts""").fetchall()
    starts = dict(c.execute("SELECT eid, start_ts FROM predictions WHERE league='nba'").fetchall())
    last = {}
    for eid, src, book, pk, key, side, line, price, ts in rows:
        st = starts.get(eid)
        if st and ts >= st: continue                                 # sólo precios de antes del inicio
        last[(eid, book, pk, key, line, side)] = price
    def dec(a): return 1 + a / 100 if a > 0 else 1 + 100 / -a
    from server.nbanhl import norm as _n  # noqa
    te = te.copy(); te["pk"] = te["name"].map(_n)
    idx = {(str(r.eid), r.pk): r for r in te.itertuples()}
    out = defaultdict(list)
    for (eid, book, pk, key, line, side), price in last.items():
        if side != "over": continue
        u = last.get((eid, book, pk, key, line, "under"))
        r = idx.get((str(eid), pk))
        if u is None or r is None: continue
        st = KEYMAP[key]; y = getattr(r, st)
        if y == line: continue
        po, pu = 1 / dec(price), 1 / dec(u); pmk = po / (po + pu)
        pm = float(nb_sf(line, getattr(r, f"best_{st}"), R[st]))
        out[book].append((pmk, pm, int(y > line), dec(price), dec(u)))
    res = {}
    for book, v in out.items():
        a = np.array(v)
        if len(a) < 20: continue
        l_m = -(a[:, 2] * np.log(np.clip(a[:, 0], 1e-4, 1)) + (1 - a[:, 2]) * np.log(np.clip(1 - a[:, 0], 1e-4, 1)))
        l_mod = -(a[:, 2] * np.log(np.clip(a[:, 1], 1e-4, 1)) + (1 - a[:, 2]) * np.log(np.clip(1 - a[:, 1], 1e-4, 1)))
        lo, hi = boot(l_mod - l_m)
        # ROI simulado apostando donde el modelo ve EV>0 a ese precio
        ev_o = a[:, 1] * a[:, 3] - 1; ev_u = (1 - a[:, 1]) * a[:, 4] - 1
        pnl = []
        for i in range(len(a)):
            if ev_o[i] > 0 and ev_o[i] >= ev_u[i]: pnl.append(a[i, 3] - 1 if a[i, 2] else -1)
            elif ev_u[i] > 0: pnl.append(a[i, 4] - 1 if not a[i, 2] else -1)
        roi = (float(np.mean(pnl)) * 100, boot(np.array(pnl) * 100)) if len(pnl) >= 20 else (None, None)
        res[book] = dict(n=int(len(a)), partidos=None, logloss_mercado=round(float(l_m.mean()), 4), logloss_modelo=round(float(l_mod.mean()), 4),
                         ic95_modelo_menos_mercado=[round(lo, 5), round(hi, 5)], apuestas_ev=len(pnl), roi_pct=None if roi[0] is None else round(roi[0], 2),
                         ic95_roi=None if roi[1] is None else [round(roi[1][0], 1), round(roi[1][1], 1)])
    return res


if __name__ == "__main__":
    sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
    R = run()
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    json.dump(R, open(OUT, "w"), ensure_ascii=False, indent=1, default=float)
    print(json.dumps({k: R[k] for k in ("n_jugador_partido", "m2_hiperparametros", "dispersion", "correlacion_residuos")}, default=float))
    for st, o in R["estadisticas"].items():
        print(f"\n== {st} n={o['n']} ventana M1={o['ventana_M1']} elegido={o['elegido']}")
        for k, v in o["modelos"].items(): print("  ", k, v)
    print("\nventanas (entrenamiento):", json.dumps(R["ventanas_entrenamiento"], default=float))
    print("\ncombinados:", json.dumps(R["combinados"], default=float))
    print("doble-doble:", json.dumps(R["doble_doble"], default=float))
    print("importancia:", json.dumps(R["m4_importancia_validacion"], default=float)[:1500])
    print("mercado:", json.dumps(R["mercado"], default=float))
