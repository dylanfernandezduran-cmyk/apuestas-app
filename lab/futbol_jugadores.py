"""Laboratorio NRNM · Experimento 14 · Fútbol por jugador (remates, a puerta, goleador, asistencia, tarjeta, faltas, atajadas)
y mercados por mitad (córners y tarjetas por tiempo) y hándicap de córners.

Criterios: lab/criterios_mercados.md (fijados antes). Datos reales: ESPN (lab/futbol_espn.py), 5 ligas.
Entrenamiento: 2025-26. Prueba: 2026-27 a la fecha. Cada predicción usa sólo partidos anteriores.
Se predice a jugadores con ≥ 3 apariciones previas. No hay momios históricos de estos mercados: el techo es «mejor que lo simple».

Jugadores (conteo por partido; binomial negativa con dispersión estimada en entrenamiento):
  M0  tasa por 90 de su posición en la liga × minutos proyectados (Poisson)
  M1  tasa por 90 del jugador (promedio exponencial) encogida hacia su posición × minutos proyectados
  M2  M1 × rival (lo que concede por 90 en esa estadística) ^ γ
  M3  sólo goleador/asistencia: volumen → precisión. Goles = a puerta × conversión del jugador (encogida)
  M4  el mejor modelo con la ALINEACIÓN CONFIRMADA (titular o suplente) en la proyección de minutos
  Tarjetas: además regresión logística regularizada (scikit-learn) con tasa de tarjetas, faltas, faltas que recibe el rival,
  minutos, posición y localía.
Mitades: córners y tarjetas del 1.er y 2.º tiempo; total del equipo (ratings) × reparto por mitad de la liga vs promedio por mitad.
Hándicap de córners: diferencia local − visitante (dos binomiales negativas) vs el promedio de la liga.
"""
from __future__ import annotations

import json, math, os, sys

import numpy as np
import pandas as pd
from scipy.stats import nbinom, poisson

sys.path.insert(0, os.path.dirname(__file__))
from futbol_mercados import boot, fit  # noqa: E402

DIR = os.environ.get("FUT_DIR", "/tmp/fut")
OUT = os.path.join(os.path.dirname(__file__), "resultados", "futbol_jugadores.json")
TEST_FROM = "2026-07-01"
STATS = {"shots": "remates", "sot": "remates a puerta", "fc": "faltas cometidas", "fs": "faltas recibidas", "saves": "atajadas (porteros)"}
EVENTS = {"goal": "anota (goleador)", "assist": "asistencia", "card": "tarjeta"}


def posgroup(p):
    p = str(p)
    if p == "G": return "POR"
    if p.startswith("CD") or p in ("LB", "RB", "D", "CB", "LWB", "RWB"): return "DEF"
    if p in ("F", "CF", "CF-L", "CF-R", "ST", "LW", "RW"): return "DEL"
    return "MED"


def gewm(df, col, hl, key="pid"):
    sh = df.groupby(key, sort=False)[col].shift(1)
    return sh.groupby(df[key], sort=False).ewm(halflife=hl, min_periods=1).mean().reset_index(level=0, drop=True).reindex(df.index)


def nbll(y, mu, r):
    mu = np.maximum(mu, 1e-6)
    if r is None or r > 1e5: return poisson.logpmf(y, mu)
    return nbinom.logpmf(y, r, r / (r + mu))


def bll(p, y):
    p = np.clip(p, 1e-6, 1 - 1e-6); return -(y * np.log(p) + (1 - y) * np.log(1 - p))


def disp(y, mu):
    return max((1, 2, 3, 5, 8, 12, 20, 50, 1e9), key=lambda r: nbll(y, mu, r).sum())


def bh(tests, q=0.10):
    tests = sorted(tests, key=lambda t: t[-1]); ok = set()
    for i, t in enumerate(tests, 1):
        if t[-1] <= q * i / len(tests): ok = {tuple(x[:-1]) for x in tests[:i]}
    return ok


def pval(d):
    se = d.std(ddof=1) / math.sqrt(len(d)); z = d.mean() / se if se else 0
    return 0.5 * math.erfc(-z / math.sqrt(2))


def players():
    p = pd.read_csv(os.path.join(DIR, "players.csv"), dtype={"pid": str, "eid": str})
    p = p[p.mins > 0].sort_values(["date", "eid"]).reset_index(drop=True)
    q = p[p.pos.notna() & (p.pos != "SUB")]; main_pos = q.groupby("pid")["pos"].agg(lambda s: s.value_counts().index[0])
    p["pg"] = p["pid"].map(main_pos).fillna("MED").map(posgroup)
    p["goal"] = (p.goals > 0).astype(int); p["assist"] = (p.ast > 0).astype(int); p["card"] = ((p.yc + p.rc) > 0).astype(int)
    p["app"] = p.groupby("pid").cumcount()
    p["proj_min"] = gewm(p, "mins", 3)
    p["start_min"] = p.groupby(["pid", "starter"])["mins"].transform(lambda s: s.shift(1).ewm(halflife=3, min_periods=1).mean())
    p["proj_min_lu"] = p["start_min"].fillna(pd.Series(np.where(p.starter == 1, 85.0, 20.0), index=p.index))
    cm = p.groupby("pid")["mins"].cumsum() - p["mins"]
    # tasa de la posición en la liga a la fecha (sin el futuro): acumulado por (liga, grupo de posición) hasta el día anterior
    day = p.groupby(["lg", "pg", "date"])[["mins", "shots", "sot", "goals", "ast", "fc", "fs", "yc", "rc", "saves", "faced", "goal", "assist", "card"]].sum().reset_index()
    day = day.sort_values("date")
    for c in ["shots", "sot", "goals", "ast", "fc", "fs", "saves", "goal", "assist", "card"]:
        num = day.groupby(["lg", "pg"])[c].transform(lambda s: s.shift(1).cumsum()); den = day.groupby(["lg", "pg"])["mins"].transform(lambda s: s.shift(1).cumsum())
        day[f"pos90_{c}"] = num / den * 90
    p = p.merge(day[["lg", "pg", "date"] + [c for c in day.columns if c.startswith("pos90_")]], on=["lg", "pg", "date"], how="left")
    # rival: lo que concede por partido (suma de los jugadores del otro equipo) en remates, a puerta, faltas recibidas
    tm = p.groupby(["eid", "date", "team", "opp"])[["shots", "sot", "fs", "fc"]].sum().reset_index().sort_values("date")
    conc = tm.rename(columns={"team": "x", "opp": "team"})
    for c in ("shots", "sot", "fc", "fs"):
        conc[f"opp_allow_{c}"] = conc.groupby("team")[c].transform(lambda s: s.shift(1).ewm(halflife=8, min_periods=3).mean())
        conc[f"lg_{c}"] = conc[c].shift(1).expanding().mean()
    conc = conc.rename(columns={"team": "opp"})[["eid", "opp"] + [f"opp_allow_{c}" for c in ("shots", "sot", "fc", "fs")] + [f"lg_{c}" for c in ("shots", "sot", "fc", "fs")]]
    p = p.merge(conc, on=["eid", "opp"], how="left")
    p["cm"] = cm.values
    return p


def player_rates(p, hl, k):
    out = {}
    w = p["cm"] / (p["cm"] + k)
    for c in ["shots", "sot", "goals", "ast", "fc", "fs", "saves", "goal", "assist", "card"]:
        num = gewm(p, c, hl); den = gewm(p, "mins", hl).clip(lower=1)
        r90 = num / den * 90; pos = p[f"pos90_{c}"].fillna(p[f"pos90_{c}"].mean())
        out[c] = (w * r90.fillna(pos) + (1 - w) * pos)
    return out


OPPF = {"shots": "shots", "sot": "sot", "fc": "fs", "fs": "fc", "goal": "sot", "assist": "sot", "card": "fs", "saves": "sot"}


def run_players():
    p = players()
    tr = p[(p.date < TEST_FROM) & (p.app >= 3)]; te_mask = (p.date >= TEST_FROM) & (p.app >= 3)
    res = dict(n_entrenamiento=int(len(tr)), n_prueba=int(te_mask.sum()))
    # hiperparámetros (sólo entrenamiento)
    grid = {}
    for hl in (5, 10, 20):
        for k in (180, 450, 900):
            R = player_rates(p, hl, k); m = (p.date < TEST_FROM) & (p.app >= 3)
            s = 0
            for c in ("shots", "sot", "fc"):
                s += -poisson.logpmf(p.loc[m, c], (R[c][m] * p.loc[m, "proj_min"] / 90).clip(lower=1e-3)).mean()
            grid[(hl, k)] = float(s)
    hl, k = min(grid, key=grid.get)
    res["hiperparametros"] = dict(vida_media_apariciones=hl, encogimiento_min=k, rejilla={f"hl={a},k={b}": round(v, 4) for (a, b), v in grid.items()})
    R = player_rates(p, hl, k)
    out, tests = {}, []
    trm = (p.date < TEST_FROM) & (p.app >= 3)
    for c, label in list(STATS.items()) + list(EVENTS.items()):
        src = {"goal": "goal", "assist": "assist", "card": "card"}.get(c, c)
        rows = te_mask & ((p.pg == "POR") if c == "saves" else (p.pg != "POR"))
        trr = trm & ((p.pg == "POR") if c == "saves" else (p.pg != "POR"))
        of = OPPF[c]
        oppf = (p[f"opp_allow_{of}"] / p[f"lg_{of}"]).fillna(1).clip(0.5, 2.0)
        base_mu = (p[f"pos90_{src}"].fillna(p[f"pos90_{src}"].mean()) * p["proj_min"] / 90).clip(lower=1e-4)
        m1 = (R[src] * p["proj_min"] / 90).clip(lower=1e-4)
        gam = min((0, 0.5, 1.0), key=lambda g: (-poisson.logpmf((p.loc[trr, c] if c in STATS else p.loc[trr, src]), (m1 * oppf ** g)[trr].clip(lower=1e-4))).mean() if c in STATS
                  else bll(1 - np.exp(-(m1 * oppf ** g)[trr]), p.loc[trr, src]).mean())
        m2 = (m1 * oppf ** gam).clip(lower=1e-4)
        m2lu = (R[src] * p["proj_min_lu"] / 90 * oppf ** gam).clip(lower=1e-4)
        o = dict(n=int(rows.sum()), gamma_rival=gam, modelos={})
        if c in STATS:
            y = p.loc[rows, c].values
            r = disp(p.loc[trr, c].values, m2[trr].values)
            cand = {"M0": (base_mu, None), "M1": (m1, r), "M2": (m2, r), "M4": (m2lu, r)}
            base = -nbll(y, base_mu[rows].values, None)
            for nm, (mu, rr) in cand.items():
                v = -nbll(y, mu[rows].values, rr); d = v - base; lo, hi = boot(d)
                o["modelos"][nm] = dict(nll=round(float(v.mean()), 4), mejora_pct=round(float(-d.mean() / base.mean() * 100), 2), ic95=[round(lo, 5), round(hi, 5)],
                                        mae=round(float(np.abs(mu[rows].values - y).mean()), 3))
                if nm != "M0": tests.append((c, nm, pval(d)))
            o["dispersion"] = r
        else:
            y = p.loc[rows, src].values.astype(float)
            pr = {"M0": 1 - np.exp(-base_mu[rows].values), "M1": 1 - np.exp(-m1[rows].values), "M2": 1 - np.exp(-m2[rows].values),
                  "M4": 1 - np.exp(-m2lu[rows].values)}
            if c in ("goal", "assist"):
                # volumen → precisión: P(≥1) con a puerta ~ Poisson(λ) y conversión c: 1 − exp(−λ·c)
                conv = (R["goals" if c == "goal" else "ast"] / R["sot"].clip(lower=0.05)).clip(0.02, 0.9)
                lam = (R["sot"] * p["proj_min"] / 90 * oppf ** gam)
                pr["M3"] = 1 - np.exp(-(lam * conv)[rows].values)
            if c == "card":
                from sklearn.linear_model import LogisticRegression
                feats = pd.DataFrame(dict(r_card=R["card"], r_fc=R["fc"], opp_fs=oppf, mins=p["proj_min"], home=(p.side == "home").astype(int),
                                          d=(p.pg == "DEF").astype(int), m=(p.pg == "MED").astype(int))).fillna(0)
                lr = LogisticRegression(C=1.0, max_iter=500).fit(feats[trr], p.loc[trr, "card"])
                pr["M5"] = lr.predict_proba(feats[rows])[:, 1]
                o["logistica_coef"] = {f: round(float(v), 5) for f, v in zip(feats.columns, lr.coef_[0])}
                o["logistica_intercepto"] = round(float(lr.intercept_[0]), 5)
            base = bll(pr["M0"], y)
            for nm, q in pr.items():
                v = bll(q, y); d = v - base; lo, hi = boot(d)
                o["modelos"][nm] = dict(logloss=round(float(v.mean()), 4), mejora_pct=round(float(-d.mean() / base.mean() * 100), 2), ic95=[round(lo, 5), round(hi, 5)],
                                        pred=round(float(q.mean()) * 100, 2), real=round(float(y.mean()) * 100, 2))
                if nm != "M0": tests.append((c, nm, pval(d)))
        out[c] = dict(o, nombre=label)
    ok = bh(tests)
    for c, o in out.items():
        for nm, v in o["modelos"].items():
            if nm == "M0": continue
            v["bh_pasa"] = (c, nm) in ok; v["acepta_vs_M0"] = bool(v["bh_pasa"] and v["mejora_pct"] >= 0.5 and v["ic95"][1] < 0)
        cand = [nm for nm, v in o["modelos"].items() if v.get("acepta_vs_M0") and nm != "M4"]
        o["elegido_sin_alineacion"] = min(cand, key=lambda nm: o["modelos"][nm].get("nll", o["modelos"][nm].get("logloss"))) if cand else None
        if "M4" in o["modelos"] and o["elegido_sin_alineacion"] in ("M2",):
            a = o["modelos"]["M4"]; b = o["modelos"]["M2"]; key = "nll" if "nll" in a else "logloss"
            o["valor_de_la_alineacion_pct"] = round((b[key] - a[key]) / b[key] * 100, 2)
    res["jugadores"] = out
    return res


def run_halves():
    m = pd.read_csv(os.path.join(DIR, "matches.csv"), dtype={"eid": str}).sort_values("date").reset_index(drop=True)
    m = m[m.n_comment > 0].reset_index(drop=True)
    res = {}
    teams = sorted(set(m.home) | set(m.away)); ti = {t: i for i, t in enumerate(teams)}
    H = m.home.map(ti).values; A = m.away.map(ti).values; dt = pd.to_datetime(m.date).map(pd.Timestamp.toordinal).values
    test = (m.date >= TEST_FROM).values
    tests = []
    for stat, (hc, ac) in {"córners": (("hc1", "hc2"), ("ac1", "ac2")), "tarjetas": (("hk1", "hk2"), ("ak1", "ak2"))}.items():
        th = m[list(hc)].sum(axis=1).values.astype(float); ta = m[list(ac)].sum(axis=1).values.astype(float)
        preds = []
        for i in np.where(test)[0]:
            prev = (dt < dt[i]) & (dt >= dt[i] - 400) & (m.lg.values == m.lg.values[i])
            if prev.sum() < 150: continue
            preds.append(i)
        # re-ajuste semanal para velocidad
        wk = {}
        for i in preds: wk.setdefault(dt[i] - pd.Timestamp.fromordinal(int(dt[i])).weekday(), []).append(i)
        mu = {}
        for w, idx in wk.items():
            for lg in set(m.lg.values[idx]):
                prev = (dt < w) & (dt >= w - 400) & (m.lg.values == lg)
                at, df, ho = fit(H[prev], A[prev], th[prev], ta[prev], np.exp(-0.002 * (w - dt[prev])), len(teams), 6.0)
                sh1 = m.loc[prev, [hc[0], ac[0]]].values.sum() / max(m.loc[prev, list(hc) + list(ac)].values.sum(), 1)
                lgm = {h: m.loc[prev, h].mean() for h in list(hc) + list(ac)}
                for i in idx:
                    if m.lg.values[i] != lg: continue
                    mh, ma = at[H[i]] * df[A[i]] * ho, at[A[i]] * df[H[i]]
                    mu[i] = dict(mh=mh, ma=ma, sh1=sh1, lgm=lgm)
        idx = sorted(mu)
        o = {}
        for half, (kh, ka) in (("1.er tiempo", (hc[0], ac[0])), ("2.º tiempo", (hc[1], ac[1]))):
            y = (m.loc[idx, kh] + m.loc[idx, ka]).values
            base = -poisson.logpmf(y, np.array([mu[i]["lgm"][kh] + mu[i]["lgm"][ka] for i in idx]))
            s = np.array([mu[i]["sh1"] if half.startswith("1") else 1 - mu[i]["sh1"] for i in idx])
            mm = np.array([(mu[i]["mh"] + mu[i]["ma"]) for i in idx]) * s
            v = -poisson.logpmf(y, mm); d = v - base; lo, hi = boot(d)
            o[half] = dict(n=len(idx), nll_promedio=round(float(base.mean()), 4), nll_modelo=round(float(v.mean()), 4), mejora_pct=round(float(-d.mean() / base.mean() * 100), 2),
                           ic95=[round(lo, 5), round(hi, 5)], reparto_1er_tiempo=round(float(np.mean([mu[i]["sh1"] for i in idx])), 3))
            tests.append((stat, half, pval(d)))
        if stat == "córners":
            # hándicap de córners: diferencia local − visitante. Probabilidad de cubrir −1.5, −0.5, +0.5 … del local
            yd = (th - ta)[idx]
            res_h = {}
            for L in (-2.5, -1.5, -0.5, 0.5, 1.5):
                pm, pb = [], []
                for i in idx:
                    k = np.arange(30)
                    ph = nbinom.pmf(k, 12, 12 / (12 + mu[i]["mh"])); pa = nbinom.pmf(k, 12, 12 / (12 + mu[i]["ma"]))
                    p0h = poisson.pmf(k, mu[i]["lgm"][hc[0]] + mu[i]["lgm"][hc[1]]); p0a = poisson.pmf(k, mu[i]["lgm"][ac[0]] + mu[i]["lgm"][ac[1]])
                    D = np.subtract.outer(k, k)
                    pm.append(float((np.outer(ph, pa)[D + L > 0]).sum())); pb.append(float((np.outer(p0h, p0a)[D + L > 0]).sum()))
                yy = (yd + L > 0).astype(float); a, b = bll(np.array(pm), yy), bll(np.array(pb), yy); d = a - b; lo, hi = boot(d)
                res_h[f"local {L:+g}"] = dict(n=len(idx), logloss_modelo=round(float(a.mean()), 4), logloss_promedio=round(float(b.mean()), 4),
                                              mejora_pct=round(float(-d.mean() / b.mean() * 100), 2), ic95=[round(lo, 5), round(hi, 5)])
                tests.append(("hcp", L, pval(d)))
            o["handicap"] = res_h
        res[stat] = o
    ok = bh(tests)
    for stat, o in res.items():
        for half in ("1.er tiempo", "2.º tiempo"):
            v = o[half]; v["acepta"] = bool((stat, half) in ok and v["mejora_pct"] >= 0.5 and v["ic95"][1] < 0)
        for L, v in (o.get("handicap") or {}).items():
            v["acepta"] = bool(v["mejora_pct"] >= 0.5 and v["ic95"][1] < 0)
    return res


if __name__ == "__main__":
    R = run_players()
    R["mitades"] = run_halves()
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    json.dump(R, open(OUT, "w"), ensure_ascii=False, indent=1, default=float)
    print(json.dumps({k: R[k] for k in ("n_entrenamiento", "n_prueba", "hiperparametros")}, ensure_ascii=False, default=float)[:600])
    for c, o in R["jugadores"].items():
        print(f"\n== {o['nombre']} n={o['n']} γ={o['gamma_rival']} elegido={o['elegido_sin_alineacion']} alineación={o.get('valor_de_la_alineacion_pct')} {o.get('logistica_coef', '')}")
        for nm, v in o["modelos"].items(): print("  ", nm, v)
    print("\nmitades:", json.dumps(R["mitades"], ensure_ascii=False, indent=1, default=float))
