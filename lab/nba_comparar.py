"""Laboratorio NRNM · Experimento 33 · 6) comparación formal de los modelos entre sí y contra el mercado.

Uso: python lab/nba_comparar.py X.parquet MOMIOS.parquet SALIDA.json OOF.parquet [OOF.parquet…]
Une las predicciones fuera de muestra, arma M21 (simulación), M23 (mezcla con pesos aprendidos SÓLO con temporadas anteriores) y M24 (apilado igual),
y compara en los MISMOS partidos con remuestreo por jornada. Versión de bajas: «pub» en 2025-26 y 2026-27 (lo publicado 45 min antes), «real» antes.
"""
from __future__ import annotations

import json, os, sys, warnings
warnings.filterwarnings("ignore")
import numpy as np
import pandas as pd
from scipy.optimize import minimize
from scipy.stats import norm
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from server import nba_sim

lg = lambda p: np.log(np.clip(p, .01, .99) / (1 - np.clip(p, .01, .99))); sg = lambda z: 1 / (1 + np.exp(-z))
ll = lambda p, y: -np.log(np.where(y, np.clip(p, .005, .995), 1 - np.clip(p, .005, .995)))
RNG = np.random.default_rng(33)
BASES = ["M04 Elo + disponibilidad", "M05 Logística", "M06 Ridge", "M07 Bosque aleatorio", "M08 Extra Trees", "M09 XGBoost", "M10 LightGBM", "M11 CatBoost", "M13 Red neuronal", "M14 Kalman", "M15 Bayesiano jerárquico", "M16 Cuatro factores",
         "M17 Posesiones", "M19 Impacto de bajas", "M20 Rotaciones"]


def boot(d, dia, n=2000):
    """IC 95 % y p de la media de d remuestreando jornadas completas."""
    k, ix = np.unique(dia, return_inverse=True); s, c = np.bincount(ix, d), np.bincount(ix); q = RNG.integers(0, len(k), (n, len(k))); m = s[q].sum(1) / c[q].sum(1); m.sort()
    return [round(float(m[int(.025 * n)]), 5), round(float(m[int(.975 * n)]), 5)], float(max((m >= 0).mean(), 1 / n))


def met(p, y, mu, ym):
    a = (p > .5) == y; b = np.clip((p * 10).astype(int), 0, 9); ece = sum(abs(p[b == k].mean() - y[b == k].mean()) * (b == k).mean() for k in range(10) if (b == k).any())
    return dict(n=int(len(p)), acierto=round(100 * float(a.mean()), 1), brier=round(float(((p - y) ** 2).mean()), 4), logloss=round(float(ll(p, y).mean()), 4), auc=round(float(roc_auc_score(y, p)), 4), ece=round(100 * float(ece), 1), mae=round(float(np.abs(ym - mu).mean()), 2), rmse=round(float(np.sqrt(((ym - mu) ** 2).mean())), 2))


def main(xf, mf, sal, oofs):
    x = pd.read_parquet(xf).set_index("eid"); mk = pd.read_parquet(mf).set_index("eid"); o = pd.concat([pd.read_parquet(f) for f in oofs]); T = sorted(o.temp.unique())
    A = {v: {c: o[o.version == v].pivot_table(index="eid", columns="modelo", values=c) for c in ("p", "mu", "sd")} for v in ("real", "pub")}
    P, M, V = A["real"]["p"].copy(), A["real"]["mu"].copy(), {}
    q = A["pub"]["p"].index; P.loc[q, A["pub"]["p"].columns], M.loc[q, A["pub"]["mu"].columns] = A["pub"]["p"], A["pub"]["mu"]; te = x.temp.reindex(P.index); y = (x.y_mar.reindex(P.index) > 0).to_numpy(); ym = x.y_mar.reindex(P.index).to_numpy(float); dia = (x.ts.reindex(P.index).to_numpy() - 36000) // 86400
    S = {}
    for i in np.flatnonzero(te.to_numpy() >= 2023):                                            # M21: simulación completa del partido
        z = nba_sim.partido(M["M06 Ridge"].iloc[i], M["T Ridge"].iloc[i] if np.isfinite(M["T Ridge"].iloc[i]) else 226, 4000, RNG); S[P.index[i]] = float((z["h"] > z["a"]).mean())
    P["M21 Monte Carlo"] = pd.Series(S); M["M21 Monte Carlo"] = M["M06 Ridge"]; sd = float(np.nanmean(A["real"]["sd"]["M06 Ridge"])); R = A["real"]["p"]; pesos = {}
    for t in [t for t in T if t >= 2022]:
        a, b = te.to_numpy() < t, te.to_numpy() == t; Z, Zt = lg(R[BASES].to_numpy()[a]), lg(P[BASES].to_numpy()[b]); k = len(BASES)
        f = lambda w: ll(sg(Z @ w), y[a]).mean() + .02 * ((w - 1 / k) ** 2).sum(); w = minimize(f, np.full(k, 1 / k), bounds=[(0, 1)] * k, constraints=dict(type="eq", fun=lambda w: w.sum() - 1), method="SLSQP").x
        L = LogisticRegression(C=.003, max_iter=500).fit(Z, y[a]); P.loc[P.index[b], "M23 Mezcla ponderada"], P.loc[P.index[b], "M24 Apilado"] = sg(Zt @ w), L.predict_proba(Zt)[:, 1]; pesos[int(t)] = dict(mezcla={m: round(float(v), 3) for m, v in zip(BASES, w)}, apilado=[round(float(L.intercept_[0]), 4)] + [round(float(v), 4) for v in L.coef_[0]])
    for n in ("M23 Mezcla ponderada", "M24 Apilado"): M[n] = sd * norm.ppf(P[n])
    J = mk.reindex(P.index); out = dict(generado=str(pd.Timestamp.now().date()), modelos={}, pesos=pesos, sd_margen=round(sd, 2)); mods = [c for c in P.columns if c.startswith("M")]
    vent = {"2022-23 a 2025-26": (te >= 2023) & (te <= 2026), "2026-27": te == 2027, "2025-26": te == 2026}
    for vn, vm in vent.items():
        b = (vm.to_numpy() & J.p_c.notna().to_numpy() & P["M06 Ridge"].notna().to_numpy() & (J.tipo == 2).to_numpy()); pc = J.p_c.to_numpy()[b]; yy, d = y[b], dia[b]; r = {"Mercado (cierre)": met(pc, yy, J.mar_c.to_numpy(float)[b] if J.mar_c[b].notna().all() else sd * norm.ppf(pc), ym[b])}; ps = []
        for m in mods:
            pm = P[m].to_numpy()[b]; u = met(pm, yy, M[m].to_numpy()[b], ym[b]); df = ll(pm, yy) - ll(pc, yy); ic, pv = boot(df, d); u.update(dif_mercado=round(float(df.mean()), 5), ic=ic, p=round(pv, 4))
            de = ll(pm, yy) - ll(P["M03 Elo"].to_numpy()[b], yy); u["dif_elo"], u["ic_elo"] = round(float(de.mean()), 5), boot(de, d)[0]; r[m] = u; ps.append((pv, m))
        ps.sort(); K = max([i for i, (p, _) in enumerate(ps, 1) if p <= .05 * i / len(ps)] or [0])
        for i, (p, m) in enumerate(ps, 1): r[m]["supera_mercado"] = bool(i <= K and r[m]["ic"][1] < 0)
        out["modelos"][vn] = r
    # ¿agrega algo el modelo al precio? Se ajusta en 2022-23 a 2024-25 y se prueba en 2025-26 y 2026-27, con el último precio antes del partido
    # (las bajas «pub» se conocen 45 min antes: compararlas con la APERTURA sería usar información que no existía a esa hora)
    z = J.p_c.notna().to_numpy() & (J.tipo == 2).to_numpy() & P["M24 Apilado"].notna().to_numpy(); best = "M05 Logística"; F = np.c_[lg(J.p_c.to_numpy(float)), lg(P[best].to_numpy())]; a, b = z & ((te >= 2023) & (te <= 2025)).to_numpy(), z & (te >= 2026).to_numpy()
    L = LogisticRegression(C=1e3).fit(F[a], y[a]); L0 = LogisticRegression(C=1e3).fit(F[a][:, :1], y[a]); pj, p0 = L.predict_proba(F[b])[:, 1], L0.predict_proba(F[b][:, :1])[:, 1]; df = ll(pj, y[b]) - ll(p0, y[b]); bs = []; ia = np.flatnonzero(a)
    for _ in range(300): i = RNG.choice(ia, len(ia)); bs.append(LogisticRegression(C=1e3).fit(F[i], y[i]).coef_[0][1])
    out["agrega_al_precio"] = dict(modelo=best, coef_mercado=round(float(L.coef_[0][0]), 3), coef_modelo=round(float(L.coef_[0][1]), 3), ic_coef_modelo=[round(float(v), 3) for v in np.percentile(bs, [2.5, 97.5])], n_ajuste=int(a.sum()), n_prueba=int(b.sum()), dif_logloss=round(float(df.mean()), 5), ic=boot(df, dia[b])[0])
    # M22 · movimiento: ¿el camino apertura→precio dice algo que el precio final no? (2025-26 ajusta, 2026-27 prueba)
    z = J.p_c.notna().to_numpy() & J.p_a.notna().to_numpy() & (J.tipo == 2).to_numpy(); G = np.c_[lg(J.p_c.to_numpy(float)), lg(J.p_c.to_numpy(float)) - lg(J.p_a.to_numpy(float))]; a, b = z & (te == 2026).to_numpy(), z & (te == 2027).to_numpy(); bs = []
    L = LogisticRegression(C=1e3).fit(G[a], y[a]); ia = np.flatnonzero(a)
    for _ in range(300): i = RNG.choice(ia, len(ia)); bs.append(LogisticRegression(C=1e3).fit(G[i], y[i]).coef_[0][1])
    df = ll(L.predict_proba(G[b])[:, 1], y[b]) - ll(J.p_c.to_numpy(float)[b], y[b]); out["movimiento"] = dict(coef=[round(float(v), 4) for v in (L.intercept_[0], *L.coef_[0])], ic_movimiento=[round(float(v), 3) for v in np.percentile(bs, [2.5, 97.5])], n=[int(a.sum()), int(b.sum())], dif_logloss=round(float(df.mean()), 5), ic=boot(df, dia[b])[0])
    # apuesta simulada. Sin fuga: los modelos que NO usan bajas apuestan a la apertura (y se mide CLV); los que sí, al último precio previo.
    dec = lambda s: np.where(s > 0, 1 + s / 100, 1 - 100 / s); ap = []; SIN = ("M03", "M14", "M15", "M16", "M17"); z = J.p_a.notna().to_numpy() & J.p_c.notna().to_numpy() & (J.tipo == 2).to_numpy()
    for m in mods:
        ini = m[:3] in SIN; H, A_ = (J.mlh_a, J.mla_a) if ini else (J.mlh_c, J.mla_c)
        for i in np.flatnonzero(z & (te >= 2026).to_numpy()):
            ph = P[m].iloc[i]
            if not np.isfinite(ph): continue
            oh, oa = float(dec(H.iloc[i])), float(dec(A_.iloc[i])); c = max(((ph * oh - 1, oh, y[i], J.p_c.iloc[i]), ((1 - ph) * oa - 1, oa, not y[i], 1 - J.p_c.iloc[i])))
            if c[0] >= .03 and c[1] >= 1.6: ap.append((m, int(te.iloc[i]), c[1], c[0], (c[1] - 1) if c[2] else -1.0, c[1] * c[3] - 1 if ini else np.nan, dia[i], bool(c[2])))
    D = pd.DataFrame(ap, columns=["m", "t", "cuota", "ev", "u", "clv", "dia", "gana"]); out["apuesta"] = {}
    for m, g in D.groupby("m"):
        s = g.sort_values("dia").u.cumsum(); out["apuesta"][m] = dict(n=len(g), acierto=round(100 * float(g.gana.mean()), 1), cuota=round(float(g.cuota.mean()), 2), roi=round(100 * float(g.u.mean()), 1), ic_roi=[round(100 * v, 1) for v in boot(g.u.to_numpy(), g.dia.to_numpy())[0]], precio="apertura" if m[:3] in SIN else "último antes del partido", clv=round(100 * g.clv.mean(), 2) if m[:3] in SIN else None, ic_clv=[round(100 * v, 2) for v in boot(g.clv.to_numpy(), g.dia.to_numpy())[0]] if m[:3] in SIN else None, factor=round(float(g.u[g.u > 0].sum() / max(-g.u[g.u < 0].sum(), 1e-9)), 2), caida=round(float((s.cummax() - s).max()), 1))
    g = D[D.m == best]; out["por_cuota"] = {f"{a:.2f}–{b - .01:.2f}": dict(n=int(len(h)), acierto=round(100 * float(h.gana.mean()), 1), necesario=round(100 * float((1 / h.cuota).mean()), 1), roi=round(100 * float(h.u.mean()), 1)) for a, b in ((1.6, 1.7), (1.7, 1.8), (1.8, 1.9), (1.9, 2.0), (2.0, 2.21), (2.21, 99)) if len(h := g[(g.cuota >= a) & (g.cuota < b)])}
    # total de puntos
    tt = (te >= 2023) & J.tot_c.notna() & (J.tipo == 2); yt = x.y_tot.reindex(P.index); out["total"] = {("2026-27" if k == 2027 else "2022-23 a 2025-26"): {n: dict(n=int(c.sum()), mae=round(float((yt[c] - v[c]).abs().mean()), 2)) for n, v in (("Mercado (cierre)", J.tot_c), ("Ridge", M["T Ridge"]), ("Bayesiano", M["T Bayes"]), ("Posesiones", M["T Posesiones"]))} for k in (2026, 2027) for c in [tt & ((te == 2027) if k == 2027 else (te <= 2026)) & M["T Ridge"].notna()]}
    json.dump(out, open(sal, "w", encoding="utf-8"), ensure_ascii=False, indent=1); P.to_parquet(sal.replace(".json", "_p.parquet"))
    for vn, r in out["modelos"].items():
        print("==", vn)
        for m, u in sorted(r.items(), key=lambda k: k[1]["logloss"]): print(f"{m:27} n={u['n']} LL {u['logloss']} Br {u['brier']} ac {u['acierto']} AUC {u['auc']} ECE {u['ece']} MAE {u['mae']} | vs mercado {u.get('dif_mercado')} {u.get('ic')} p={u.get('p')} supera={u.get('supera_mercado')} | vs Elo {u.get('ic_elo')}")
    print(out["agrega_al_precio"]); print(out["movimiento"]); print(out["por_cuota"]); print(out["total"])
    for m, u in out["apuesta"].items(): print(m, list(u.values()))


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4:])
