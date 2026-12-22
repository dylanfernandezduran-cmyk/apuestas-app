"""Laboratorio NRNM · Experimento 16 · NFL: props de QB (intentos, completos, yardas, TD, intercepciones), anotar TD (RB/WR/TE),
puntos por equipo, total y hándicap del partido (contra el cierre real) y mitades/cuartos.

Criterios: lab/criterios_mercados.md. Datos reales: nflverse stats_player_week 2023-2026 y nfldata games.csv (marcadores, líneas
de cierre con momios, clima, descanso); cuartos de ESPN. Entrenamiento: 2023-2024. Prueba: 2025-2026.
Cada predicción usa sólo semanas anteriores. Las líneas de cierre se usan como variable (información de antes del partido).

QB (mín. 3 juegos previos como QB):
  M0  promedio del QB en sus juegos previos
  M1  etapas: intentos del equipo (promedio exponencial) × % completos encogido × yardas por completo encogidas;
      TD e intercepciones = intentos × tasa encogida
  M2  M1 × rival (lo que permite por intento) × guion del partido (spread y total de cierre: el que va abajo lanza más)
Anotar TD (RB/WR/TE, mín. 3 juegos):
  M0  tasa de su posición; M1 tasa del jugador encogida; M2 oportunidades (acarreos + targets) × TD por oportunidad de su posición
  × TD esperados del equipo según el cierre (puntos implícitos / 7)
Equipo: M0 promedio de liga; M1 puntos propios y permitidos; M2 EPA por jugada (ataque propio vs defensa rival) por regresión
  en entrenamiento; M3 M2 + descanso, viento y temperatura. Mercado: total y hándicap de cierre (momios reales sin margen).
"""
from __future__ import annotations

import json, math, os, sys, urllib.request
from concurrent.futures import ThreadPoolExecutor

import numpy as np
import pandas as pd
from scipy.stats import nbinom, norm, poisson

sys.path.insert(0, os.path.dirname(__file__))
from futbol_mercados import boot, fit_blend, apply_blend  # noqa: E402

D = os.environ.get("NFL_DIR", "/tmp/nfl")
OUT = os.path.join(os.path.dirname(__file__), "resultados", "nfl_mercados.json")
TRAIN = {2023, 2024}


def dec(a):
    a = float(a); return 1 + a / 100 if a > 0 else 1 + 100 / -a


def bll(p, y):
    p = np.clip(p, 1e-5, 1 - 1e-5); return -(y * np.log(p) + (1 - y) * np.log(1 - p))


def pval(d):
    se = d.std(ddof=1) / math.sqrt(len(d)); z = d.mean() / se if se else 0
    return 0.5 * math.erfc(-z / math.sqrt(2))


def load():
    s = pd.concat([pd.read_csv(os.path.join(D, f"stats_{y}.csv"), low_memory=False) for y in (2023, 2024, 2025, 2026)])
    s = s[s.season_type.isin(["REG", "POST"])].copy()
    g = pd.read_csv(os.path.join(D, "games.csv")); g = g[(g.season >= 2023) & g.home_score.notna()].copy()
    g["gorder"] = g.season * 100 + g.week
    return s, g


def gewm(df, col, hl, key):
    sh = df.groupby(key, sort=False)[col].shift(1)
    return sh.groupby(df[key], sort=False).ewm(halflife=hl, min_periods=1).mean().reset_index(level=0, drop=True).reindex(df.index)


def team_table(s, g):
    t = s.groupby(["season", "week", "game_id", "team", "opponent_team"]).agg(
        att=("attempts", "sum"), cmp=("completions", "sum"), pyds=("passing_yards", "sum"), ptd=("passing_tds", "sum"), ints=("passing_interceptions", "sum"),
        car=("carries", "sum"), pepa=("passing_epa", "sum"), repa=("rushing_epa", "sum"), sacks=("sacks_suffered", "sum")).reset_index()
    t["plays"] = t.att + t.car + t.sacks; t["epa_pp"] = (t.pepa.fillna(0) + t.repa.fillna(0)) / t.plays.clip(lower=1)
    t["gorder"] = t.season * 100 + t.week; t = t.sort_values("gorder").reset_index(drop=True)
    for c in ("att", "epa_pp", "plays"):
        t[f"e_{c}"] = gewm(t, c, 6, "team")
    opp = t.rename(columns={"team": "x", "opponent_team": "team"})
    for c, nm in (("cmp", "cmp"), ("att", "att"), ("pyds", "pyds"), ("ptd", "ptd"), ("ints", "ints"), ("epa_pp", "epa_pp")):
        opp[f"allow_{nm}"] = gewm(opp, c, 6, "team")
    a = opp[["game_id", "team"] + [c for c in opp.columns if c.startswith("allow_")]].rename(columns={"team": "opponent_team"})
    t = t.merge(a, on=["game_id", "opponent_team"], how="left")
    # puntos implícitos del cierre
    rows = []
    for r in g.itertuples():
        for team, opp_, home, pts, opts in ((r.home_team, r.away_team, 1, r.home_score, r.away_score), (r.away_team, r.home_team, 0, r.away_score, r.home_score)):
            sp = r.spread_line if home else -r.spread_line          # spread_line de nfldata: + = favorito local
            imp = (r.total_line + sp) / 2 if pd.notna(r.total_line) and pd.notna(sp) else np.nan
            rows.append(dict(game_id=r.game_id, team=team, home=home, pts=pts, opp_pts=opts, spread_fav=sp, total_line=r.total_line, implied=imp,
                             rest=(r.home_rest if home else r.away_rest), opp_rest=(r.away_rest if home else r.home_rest), wind=r.wind, temp=r.temp, roof=r.roof))
    gi = pd.DataFrame(rows)
    return t.merge(gi, on=["game_id", "team"], how="left")


def qb_props(s, T):
    q = s[s.position == "QB"].copy()
    q = q.merge(T[["game_id", "team", "e_att", "allow_cmp", "allow_att", "allow_pyds", "allow_ptd", "allow_ints", "spread_fav", "total_line", "implied"]], on=["game_id", "team"], how="left")
    q["gorder"] = q.season * 100 + q.week; q = q.sort_values("gorder").reset_index(drop=True)
    q["n_prev"] = q.groupby("player_id").cumcount()
    q = q[q.attempts >= 10].copy()                         # el titular (no relevos de una serie)
    q["n_prev"] = q.groupby("player_id").cumcount()
    for c in ("attempts", "completions", "passing_yards", "passing_tds", "passing_interceptions"):
        q[f"m0_{c}"] = q.groupby("player_id")[c].transform(lambda x: x.shift(1).rolling(16, min_periods=1).mean())
    cum = lambda c: q.groupby("player_id")[c].transform(lambda x: x.shift(1).cumsum())
    A, C, Y, TD, IN = cum("attempts"), cum("completions"), cum("passing_yards"), cum("passing_tds"), cum("passing_interceptions")
    lgc, lgy, lgt, lgi = 0.645, 10.9, 0.045, 0.024           # tasas de la liga 2023-24 (sólo entrenamiento, se recalculan abajo)
    tr = q[q.season.isin(TRAIN)]
    lgc = tr.completions.sum() / tr.attempts.sum(); lgy = tr.passing_yards.sum() / tr.completions.sum()
    lgt = tr.passing_tds.sum() / tr.attempts.sum(); lgi = tr.passing_interceptions.sum() / tr.attempts.sum()
    cp = (C + 150 * lgc) / (A + 150); ypc = (Y + 80 * lgy) / (C + 80); tdr = (TD + 300 * lgt) / (A + 300); itr = (IN + 400 * lgi) / (A + 400)
    att = q["e_att"].fillna(q.m0_attempts)
    lg_allow_c = tr.allow_cmp.sum() / tr.allow_att.sum() if tr.allow_att.sum() else lgc
    M = {"M1": dict(attempts=att, completions=att * cp, passing_yards=att * cp * ypc, passing_tds=att * tdr, passing_interceptions=att * itr)}
    # M2: rival y guion; coeficientes del guion por regresión en entrenamiento
    oc = (q.allow_cmp / q.allow_att / lg_allow_c).fillna(1).clip(0.8, 1.2)
    oy = (q.allow_pyds / q.allow_cmp.clip(lower=1) / lgy).fillna(1).clip(0.8, 1.2)
    ot = (q.allow_ptd / q.allow_att.clip(lower=1) / lgt).fillna(1).clip(0.5, 1.6)
    oi = (q.allow_ints / q.allow_att.clip(lower=1) / lgi).fillna(1).clip(0.5, 1.6)
    trm = q.season.isin(TRAIN) & (q.n_prev >= 3) & q.spread_fav.notna()
    X = np.column_stack([q.spread_fav.fillna(0), q.total_line.fillna(45) - 45, np.ones(len(q))])
    b = np.linalg.lstsq(X[trm.values], (q.attempts - att)[trm].values, rcond=None)[0]
    att2 = att + X @ b
    imp_f = (q.implied / 22.5).fillna(1).clip(0.5, 1.6)
    M["M2"] = dict(attempts=att2, completions=att2 * cp * oc, passing_yards=att2 * cp * oc * ypc * oy, passing_tds=att2 * tdr * ot ** 0.5 * imp_f ** 0.5,
                   passing_interceptions=att2 * itr * oi ** 0.5)
    te = (~q.season.isin(TRAIN)) & (q.n_prev >= 3)
    out, tests = {"guion_intentos": dict(por_punto_de_spread=round(float(b[0]), 3), por_punto_de_total=round(float(b[1]), 3))}, []
    for c, nm in (("attempts", "intentos de pase"), ("completions", "pases completos"), ("passing_yards", "yardas de pase"), ("passing_tds", "TD de pase"), ("passing_interceptions", "intercepciones")):
        y = q.loc[te, c].values.astype(float)
        mods = {"M0": q.loc[te, f"m0_{c}"].values, "M1": M["M1"][c][te].values, "M2": M["M2"][c][te].values}
        o = dict(nombre=nm, n=int(te.sum()), modelos={})
        if c == "passing_yards":
            sd = {k: float((q.loc[trm, c] - (q.loc[trm, f"m0_{c}"] if k == "M0" else M[k][c][trm])).std()) for k in mods}
            nll = {k: -norm.logpdf(y, v, sd[k]) for k, v in mods.items()}
        else:
            nll = {k: -poisson.logpmf(y, np.clip(v, 0.02, None)) for k, v in mods.items()}
        for k in mods:
            d = nll[k] - nll["M0"]; lo, hi = boot(d)
            o["modelos"][k] = dict(mae=round(float(np.abs(y - mods[k]).mean()), 3), nll=round(float(nll[k].mean()), 4), mejora_pct=round(float(-d.mean() / nll["M0"].mean() * 100), 2), ic95=[round(lo, 5), round(hi, 5)])
            if k != "M0": tests.append((c, k, pval(d)))
        out[c] = o
    return out, tests


def anytime_td(s, T):
    p = s[s.position.isin(["RB", "WR", "TE"])].copy()
    p = p.merge(T[["game_id", "team", "implied"]], on=["game_id", "team"], how="left")
    p["gorder"] = p.season * 100 + p.week; p = p.sort_values("gorder").reset_index(drop=True)
    p["td"] = ((p.rushing_tds.fillna(0) + p.receiving_tds.fillna(0)) > 0).astype(int)
    p["opp"] = p.carries.fillna(0) + p.targets.fillna(0)
    p["n_prev"] = p.groupby("player_id").cumcount()
    tr = p[p.season.isin(TRAIN)]
    pos_rate = tr.groupby("position")["td"].mean(); pos_conv = tr.groupby("position").apply(lambda d: (d.rushing_tds.fillna(0) + d.receiving_tds.fillna(0)).sum() / max(d.opp.sum(), 1))
    tds = p.groupby("player_id")["td"].transform(lambda x: x.shift(1).cumsum()); n = p.n_prev
    m1 = (tds + 6 * p.position.map(pos_rate)) / (n + 6)
    e_opp = gewm(p, "opp", 4, "player_id")
    lam = e_opp * p.position.map(pos_conv) * (p.implied / 22.5).fillna(1).clip(0.4, 1.8)
    m2 = 1 - np.exp(-lam)
    # M3: igual que M2 pero sin posición (lo que la app tiene en vivo): TD por acarreo y TD por target de la liga
    tpc = float(tr.rushing_tds.fillna(0).sum() / max(tr.carries.fillna(0).sum(), 1)); tpt = float(tr.receiving_tds.fillna(0).sum() / max(tr.targets.fillna(0).sum(), 1))
    e_car = gewm(p.assign(c_=p.carries.fillna(0)), "c_", 4, "player_id"); e_tgt = gewm(p.assign(t_=p.targets.fillna(0)), "t_", 4, "player_id")
    m3 = 1 - np.exp(-(e_car * tpc + e_tgt * tpt) * (p.implied / 22.5).fillna(1).clip(0.4, 1.8))
    te = (~p.season.isin(TRAIN)) & (p.n_prev >= 3)
    y = p.loc[te, "td"].values
    mods = {"M0": p.loc[te, "position"].map(pos_rate).values, "M1": m1[te].values, "M2": m2[te].values, "M3": m3[te].values}
    o = dict(nombre="anota TD (RB/WR/TE)", n=int(te.sum()), tasa_real=round(float(y.mean()) * 100, 2), modelos={}, td_por_acarreo=round(tpc, 5), td_por_target=round(tpt, 5),
             puntos_implicitos_base=22.5, vida_media_partidos=4); tests = []
    base = bll(mods["M0"], y)
    for k, v in mods.items():
        l = bll(v, y); d = l - base; lo, hi = boot(d)
        o["modelos"][k] = dict(logloss=round(float(l.mean()), 4), pred=round(float(np.mean(v)) * 100, 2), mejora_pct=round(float(-d.mean() / base.mean() * 100), 2), ic95=[round(lo, 5), round(hi, 5)])
        if k != "M0": tests.append(("td", k, pval(d)))
    return o, tests


def espn_quarters(g):
    f = os.path.join(D, "quarters.csv")
    if os.path.exists(f): return pd.read_csv(f, dtype={"espn": str})
    def one(args):
        yr, st, wk = args
        try:
            with urllib.request.urlopen(urllib.request.Request(f"https://site.api.espn.com/apis/site/v2/sports/football/nfl/scoreboard?dates={yr}&seasontype={st}&week={wk}",
                                                              headers={"User-Agent": "nrnm-lab"}), timeout=30) as r:
                j = json.loads(r.read())
        except Exception:
            return []
        out = []
        for e in j.get("events", []):
            for c in e["competitions"][0]["competitors"]:
                ls = [float(x.get("value", 0) or 0) for x in c.get("linescores") or []]
                if len(ls) >= 4: out.append(dict(espn=str(e["id"]), home=int(c["homeAway"] == "home"), q1=ls[0], q2=ls[1], q3=ls[2], q4=ls[3]))
        return out
    jobs = [(y, 2, w) for y in (2023, 2024, 2025, 2026) for w in range(1, 19)] + [(y, 3, w) for y in (2023, 2024, 2025) for w in range(1, 6)]
    with ThreadPoolExecutor(6) as ex:
        rows = [r for lst in ex.map(one, jobs) for r in lst]
    q = pd.DataFrame(rows); q.to_csv(f, index=False); return q


def team_points(T, g):
    T = T.copy(); T["gorder"] = T.season * 100 + T.week; T = T.sort_values("gorder").reset_index(drop=True)
    T["e_pts"] = gewm(T, "pts", 6, "team"); T["e_opp_pts"] = gewm(T, "opp_pts", 6, "team")
    T["n_prev"] = T.groupby("team").cumcount()
    o = T[["game_id", "team", "e_opp_pts", "e_epa_pp"]].rename(columns={"team": "opponent_team", "e_opp_pts": "o_allow_pts", "e_epa_pp": "o_epa"})
    T = T.merge(o, on=["game_id", "opponent_team"], how="left")
    tr = T[T.season.isin(TRAIN) & (T.n_prev >= 4)].dropna(subset=["e_pts", "o_allow_pts", "e_epa_pp", "allow_epa_pp"])
    te = T[~T.season.isin(TRAIN) & (T.n_prev >= 4)].dropna(subset=["e_pts", "o_allow_pts", "e_epa_pp", "allow_epa_pp"])
    lg = tr.pts.mean()
    def feats(d, extra):
        X = [d.e_epa_pp, d.allow_epa_pp, d.home - 0.5]
        if extra:
            X += [(d.rest - d.opp_rest).clip(-7, 7).fillna(0), d.wind.fillna(0) * (d.roof == "outdoors"), (d.temp.fillna(60) < 32).astype(float)]
        return np.column_stack(X + [np.ones(len(d))])
    b2 = np.linalg.lstsq(feats(tr, False), tr.pts, rcond=None)[0]; b3 = np.linalg.lstsq(feats(tr, True), tr.pts, rcond=None)[0]
    mtr = {"M0": np.full(len(tr), lg), "M1": ((tr.e_pts + tr.o_allow_pts) / 2).values, "M2": feats(tr, False) @ b2, "M3": feats(tr, True) @ b3}
    mte = {"M0": np.full(len(te), lg), "M1": ((te.e_pts + te.o_allow_pts) / 2).values, "M2": feats(te, False) @ b2, "M3": feats(te, True) @ b3}
    sd = {k: float((tr.pts - v).std()) for k, v in mtr.items()}
    res = dict(n=int(len(te)), coef_M3=dict(zip(["epa_ataque", "epa_permitida_rival", "localia", "descanso", "viento_aire_libre", "frio"], [round(float(x), 2) for x in b3[:-1]])), modelos={})
    tests = []
    base = -norm.logpdf(te.pts, mte["M0"], sd["M0"])
    for k in mte:
        l = -norm.logpdf(te.pts, mte[k], sd[k]); d = l - base; lo, hi = boot(d)
        res["modelos"][k] = dict(mae=round(float(np.abs(te.pts - mte[k]).mean()), 2), nll=round(float(l.mean()), 4), mejora_pct=round(float(-d.mean() / base.mean() * 100), 2), ic95=[round(lo, 5), round(hi, 5)])
        if k != "M0": tests.append(("pts", k, pval(d)))
    # contra el cierre: total y hándicap del local
    te = te.assign(mu=mte["M3"])
    gg = g.set_index("game_id")
    hh = te[te.home == 1].set_index("game_id"); aa = te[te.home == 0].set_index("game_id")
    ids = hh.index.intersection(aa.index)
    mk = {}
    for kind in ("total", "spread"):
        pk, pm, y = [], [], []
        for gid in ids:
            r = gg.loc[gid]; h, a = hh.loc[gid], aa.loc[gid]
            if kind == "total":
                if pd.isna(r.total_line) or pd.isna(r.over_odds): continue
                L = r.total_line; act = r.home_score + r.away_score; mu = h.mu + a.mu; s = sd["M3"] * math.sqrt(2)
                q1, q2 = 1 / dec(r.over_odds), 1 / dec(r.under_odds); p = 1 - norm.cdf(L, mu, s)
            else:
                if pd.isna(r.spread_line) or pd.isna(r.home_spread_odds): continue
                L = r.spread_line; act = r.home_score - r.away_score; mu = h.mu - a.mu; s = sd["M3"] * math.sqrt(2)
                q1, q2 = 1 / dec(r.home_spread_odds), 1 / dec(r.away_spread_odds); p = 1 - norm.cdf(L, mu, s)   # local cubre si margen > spread_line
            if act == L: continue
            pk.append(q1 / (q1 + q2)); pm.append(p); y.append(int(act > L))
        pk, pm, y = np.array(pk), np.array(pm), np.array(y)
        lm, lmo = bll(pk, y), bll(pm, y); lo, hi = boot(lmo - lm)
        trn = g[g.season.isin(TRAIN)]
        h_ = len(y) // 2; w = fit_blend(pk[:h_], pm[:h_], y[:h_]); pb = apply_blend(w, pk[h_:], pm[h_:]); lo2, hi2 = boot(bll(pb, y[h_:]) - lm[h_:])
        mk[kind] = dict(n=int(len(y)), logloss_cierre=round(float(lm.mean()), 4), logloss_modelo=round(float(lmo.mean()), 4), ic95_modelo_menos_cierre=[round(lo, 5), round(hi, 5)],
                        peso_modelo=round(float(w[1]), 3), ic95_mezcla_menos_cierre=[round(lo2, 5), round(hi2, 5)], aporta_info=bool(hi2 < 0 and w[1] > 0))
    res["vs_cierre"] = mk
    # periodos: reparto por cuarto de entrenamiento × proyección (M3) vs promedio
    q = espn_quarters(g)
    gq = g[["game_id", "espn", "season"]].dropna(); gq["espn"] = gq.espn.astype(int).astype(str)
    q = q.merge(gq, on="espn")
    T2 = T.merge(q, on=["game_id", "home"], how="inner", suffixes=("", "_q"))
    T2 = T2.merge(te[["game_id", "team", "mu"]], on=["game_id", "team"], how="left")
    trq = T2[T2.season.isin(TRAIN)]; teq = T2[~T2.season.isin(TRAIN) & T2.mu.notna()]
    tot = trq[["q1", "q2", "q3", "q4"]].sum().sum()
    share = {c: float(trq[c].sum() / tot) for c in ("q1", "q2", "q3", "q4")}
    per = {}
    for name, cols in (("1.er cuarto", ["q1"]), ("1.ª mitad", ["q1", "q2"]), ("2.ª mitad", ["q3", "q4"])):
        s_ = sum(share[c] for c in cols); ytr = trq[cols].sum(axis=1); yte = teq[cols].sum(axis=1)
        mu_m = teq.mu * s_; mu_0 = ytr.mean()
        sdm = float(ytr.std()) * 0.98; sd0 = float(ytr.std())
        a = -norm.logpdf(yte, mu_m, sdm); b0 = -norm.logpdf(yte, mu_0, sd0); d = a - b0; lo, hi = boot(d)
        per[name] = dict(n=int(len(yte)), mae_modelo=round(float(np.abs(yte - mu_m).mean()), 2), mae_promedio=round(float(np.abs(yte - mu_0).mean()), 2),
                         mejora_pct=round(float(-d.mean() / b0.mean() * 100), 2), ic95=[round(lo, 5), round(hi, 5)])
        tests.append(("per", name, pval(d)))
    res["periodos_equipo"] = per; res["reparto_cuartos"] = {k: round(v, 4) for k, v in share.items()}
    return res, tests


def bh(tests, q=0.10):
    tests = sorted(tests, key=lambda t: t[-1]); ok = set()
    for i, t in enumerate(tests, 1):
        if t[-1] <= q * i / len(tests): ok = {tuple(x[:-1]) for x in tests[:i]}
    return ok


if __name__ == "__main__":
    s, g = load()
    T = team_table(s, g)
    Q, t1 = qb_props(s, T)
    TD, t2 = anytime_td(s, T)
    TP, t3 = team_points(T, g)
    ok = bh(t1 + t2 + t3)
    for c, o in Q.items():
        if c == "guion_intentos": continue
        for k, v in o["modelos"].items():
            if k != "M0": v["acepta_vs_M0"] = bool((c, k) in ok and v["mejora_pct"] >= 0.5 and v["ic95"][1] < 0)
    for k, v in TD["modelos"].items():
        if k != "M0": v["acepta_vs_M0"] = bool(("td", k) in ok and v["mejora_pct"] >= 0.5 and v["ic95"][1] < 0)
    for k, v in TP["modelos"].items():
        if k != "M0": v["acepta_vs_M0"] = bool(("pts", k) in ok and v["mejora_pct"] >= 0.5 and v["ic95"][1] < 0)
    for name, v in TP["periodos_equipo"].items():
        v["acepta"] = bool(("per", name) in ok and v["mejora_pct"] >= 0.5 and v["ic95"][1] < 0)
    R = dict(qb=Q, anota_td=TD, equipo=TP)
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    json.dump(R, open(OUT, "w"), ensure_ascii=False, indent=1, default=float)
    print(json.dumps(R, ensure_ascii=False, default=float, indent=0)[:6000])
