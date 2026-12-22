"""Laboratorio NRNM · Experimento 10 · Fútbol: córners, remates, remates a puerta y tarjetas (por equipo y totales).

Criterios fijados antes en lab/criterios_mercados.md. No hay momios históricos de estos mercados: el máximo nivel posible es
«mejora sobre el modelo simple» y luego simulación prospectiva contra Pinnacle.

Datos reales: football-data.co.uk (HS/AS remates, HST/AST a puerta, HC/AC córners, HY/AY/HR/AR tarjetas), 5 ligas, 2021-22 → hoy.
Entrenamiento 2021-22 → 2023-24; prueba 2024-25 → hoy. Ajuste semanal sólo con partidos anteriores.

Modelos por estadística (conteo del equipo local y del visitante en el partido):
  M0  Poisson con el promedio de la liga (local / visitante)
  M1  Poisson con «genera» del equipo × «concede» del rival (multiplicativo, decaimiento ξ, encogimiento k)
  M2  M1 con binomial negativa (dispersión estimada en entrenamiento) — los conteos de fútbol suelen tener sobredispersión
  M3  M2 condicionado al contexto: × exp(β·ventaja esperada en goles) (el favorito ataca más; el que va perdiendo también)
  Sólo remates a puerta:
  M4  volumen × precisión: remates ~ M2 de remates; a puerta | remates ~ beta-binomial con precisión del equipo encogida
Ventanas: ξ ∈ {0, 0.002, 0.005, 0.01} (vida media ∞, 347, 139, 69 días), elegido en entrenamiento.
"""
from __future__ import annotations

import json, math, os, sys
from datetime import timedelta

import numpy as np
from scipy.special import gammaln, betaln
from scipy.stats import nbinom, poisson

sys.path.insert(0, os.path.dirname(__file__))
from futbol_mercados import load, fit, boot, TRAIN  # noqa: E402

OUT = os.path.join(os.path.dirname(__file__), "resultados", "futbol_conteos.json")
STATS = {"corners": ("hc", "ac"), "remates": ("hs", "as_"), "a_puerta": ("hst", "ast"), "tarjetas": ("hy", "ay")}
LINES = {"corners": dict(total=(8.5, 9.5, 10.5), equipo=(3.5, 4.5, 5.5)), "remates": dict(total=(22.5, 24.5, 26.5), equipo=(10.5, 12.5)),
         "a_puerta": dict(total=(7.5, 8.5, 9.5), equipo=(3.5, 4.5)), "tarjetas": dict(total=(3.5, 4.5, 5.5), equipo=(1.5, 2.5))}
XIS = (0.0, 0.002, 0.005, 0.01)
KS = (2.0, 6.0, 12.0)
N = 60


def nb_pmf(mu, r):
    """binomial negativa con media mu y tamaño r (r→∞ = Poisson)."""
    k = np.arange(N)
    if r is None or r > 1e4: return poisson.pmf(k, mu)
    return nbinom.pmf(k, r, r / (r + mu))


def betabin_pmf(n, a, b):
    k = np.arange(n + 1)
    return np.exp(gammaln(n + 1) - gammaln(k + 1) - gammaln(n - k + 1) + betaln(k + a, n - k + b) - betaln(a, b))


def walk(rows, stat, window_days=730):
    """-> lista de dict con, por partido: valores reales y medias de cada configuración (ξ,k), ventaja esperada en goles."""
    hk, ak = STATS[stat]
    rows = [r for r in rows if r[hk] is not None and r[ak] is not None]
    by_lg = {}
    for r in rows: by_lg.setdefault(r["lg"], []).append(r)
    P = []
    for lg, rs in by_lg.items():
        teams = sorted({r["home"] for r in rs} | {r["away"] for r in rs}); ti = {t: i for i, t in enumerate(teams)}
        Hh = np.array([ti[r["home"]] for r in rs]); Aa = np.array([ti[r["away"]] for r in rs])
        xh = np.array([r[hk] for r in rs], float); xa = np.array([r[ak] for r in rs], float)
        gh = np.array([r["hg"] for r in rs], float); ga = np.array([r["ag"] for r in rs], float)
        sh = np.array([r["hs"] or 0 for r in rs], float); sa = np.array([r["as_"] or 0 for r in rs], float)
        th = np.array([r["hst"] or 0 for r in rs], float); ta = np.array([r["ast"] or 0 for r in rs], float)
        dt = np.array([r["date"].toordinal() for r in rs])
        weeks = {}
        for i, r in enumerate(rs): weeks.setdefault((r["date"] - timedelta(days=r["date"].weekday())).toordinal(), []).append(i)
        for wk in sorted(weeks):
            m = (dt < wk) & (wk - dt <= window_days)
            if m.sum() < 200: continue
            h, a, age = Hh[m], Aa[m], wk - dt[m]
            seen = set(h) | set(a)
            fits = {(xi, k): fit(h, a, xh[m], xa[m], np.exp(-xi * age), len(teams), k) for xi in XIS for k in KS}
            gfit = fit(h, a, gh[m], ga[m], np.exp(-0.002 * age), len(teams), 12.0)          # goles (experimento 9, M4)
            sfit = fit(h, a, sh[m], sa[m], np.exp(-0.005 * age), len(teams), 6.0) if stat == "a_puerta" else None
            # precisión (a puerta / remates) por equipo, encogida hacia la liga
            if stat == "a_puerta":
                w = np.exp(-0.005 * age)
                shots = np.bincount(h, w * sh[m], len(teams)) + np.bincount(a, w * sa[m], len(teams))
                ont = np.bincount(h, w * th[m], len(teams)) + np.bincount(a, w * ta[m], len(teams))
                acc_lg = ont.sum() / max(shots.sum(), 1)
            bh, ba = xh[m].mean(), xa[m].mean()
            for i in weeks[wk]:
                if Hh[i] not in seen or Aa[i] not in seen: continue
                d = dict(season=rs[i]["season"], yh=int(xh[i]), ya=int(xa[i]), m0=(bh, ba), mu={})
                for key, (att, dfn, home) in fits.items():
                    d["mu"][key] = (att[Hh[i]] * dfn[Aa[i]] * home, att[Aa[i]] * dfn[Hh[i]])
                ga_, gd_, gho = gfit
                d["sup"] = ga_[Hh[i]] * gd_[Aa[i]] * gho - ga_[Aa[i]] * gd_[Hh[i]]
                if stat == "a_puerta":
                    sa_, sd_, sho = sfit
                    d["shots_mu"] = (sa_[Hh[i]] * sd_[Aa[i]] * sho, sa_[Aa[i]] * sd_[Hh[i]])
                    kk = 60.0
                    d["acc"] = tuple((ont[t] + kk * acc_lg) / (shots[t] + kk) for t in (Hh[i], Aa[i]))
                P.append(d)
    return P


def disp_mle(P, key):
    """dispersión r de la binomial negativa (común), por máxima verosimilitud en una rejilla, sólo con estos datos."""
    best = None
    for r in (2, 3, 5, 8, 12, 20, 35, 60, 120, 1e9):
        ll = 0.0
        for d in P:
            for mu, y in zip(d["mu"][key], (d["yh"], d["ya"])):
                ll += math.log(max(nb_pmf(mu, r)[min(y, N - 1)], 1e-300))
        if best is None or ll > best[1]: best = (r, ll)
    return best[0]


def team_pmfs(d, model, cfg, stat):
    key, r, beta = cfg["key"], cfg["r"], cfg["beta"]
    if model == "M0": mus, rr = d["m0"], None
    elif model == "M1": mus, rr = d["mu"][key], None
    elif model == "M2": mus, rr = d["mu"][key], r
    elif model == "M3":
        s = d["sup"]; mus, rr = (d["mu"][key][0] * math.exp(beta * s), d["mu"][key][1] * math.exp(-beta * s)), r
    elif model == "M4":
        out = []
        for smu, acc in zip(d["shots_mu"], d["acc"]):
            ps = nb_pmf(smu, cfg["r_shots"]); pm = np.zeros(N)
            phi = cfg["phi"]; a, b = acc * phi, (1 - acc) * phi
            for n in range(min(N, 45)):
                if ps[n] < 1e-10: continue
                pm[:n + 1] += ps[n] * betabin_pmf(n, a, b)
            out.append(pm / pm.sum())
        return out
    return [nb_pmf(mu, rr) for mu in mus]


def score(P, model, cfg, stat):
    lt, le, mae_t, cov, brier = [], [], [], [], {}
    for d in P:
        if model == "M5":   # total directo: media = suma de las medias de M2, dispersión propia del total
            ph, pa = team_pmfs(d, "M2", cfg, stat)
            pt = nb_pmf(sum(d["mu"][cfg["key"]]), cfg["r_tot"]); pt = pt / pt.sum()
        else:
            ph, pa = team_pmfs(d, model, cfg, stat)
            pt = np.convolve(ph, pa)[:N]; pt = pt / pt.sum()
        yt = min(d["yh"] + d["ya"], N - 1)
        lt.append(-math.log(max(pt[yt], 1e-300)))
        le.append(-math.log(max(ph[min(d["yh"], N - 1)], 1e-300)) - math.log(max(pa[min(d["ya"], N - 1)], 1e-300)))
        mean_t = float((np.arange(N) * pt).sum()); mae_t.append(abs(mean_t - yt))
        cdf = np.cumsum(pt); lo = int(np.searchsorted(cdf, 0.1)); hi = int(np.searchsorted(cdf, 0.9)); cov.append(lo <= yt <= hi)
        for L in LINES[stat]["total"]:
            po = float(pt[int(L) + 1:].sum()); brier.setdefault(f"total>{L}", []).append((po - (yt > L)) ** 2)
        for L in LINES[stat]["equipo"]:
            po = float(ph[int(L) + 1:].sum()); brier.setdefault(f"local>{L}", []).append((po - (d["yh"] > L)) ** 2)
    return dict(nll_total=np.array(lt), nll_equipos=np.array(le), mae_total=np.array(mae_t), cobertura80=float(np.mean(cov)), brier={k: np.array(v) for k, v in brier.items()})


def run(stat, rows):
    P = walk(rows, stat)
    tr = [d for d in P if d["season"] in TRAIN]; te = [d for d in P if d["season"] not in TRAIN]
    sub = tr[::2]
    # 1) ventana y encogimiento (Poisson M1) en entrenamiento
    grid = {}
    for key in tr[0]["mu"]:
        grid[key] = float(score(sub, "M1", dict(key=key, r=None, beta=0), stat)["nll_equipos"].mean())
    key = min(grid, key=grid.get)
    r = disp_mle(sub, key)
    # 2) contexto β en entrenamiento
    gb = {b: float(score(sub, "M3", dict(key=key, r=r, beta=b), stat)["nll_equipos"].mean()) for b in (-0.15, -0.08, 0.0, 0.08, 0.15, 0.25)}
    beta = min(gb, key=gb.get)
    cfg = dict(key=key, r=r, beta=beta)
    gt = {}
    for rt in (3, 5, 8, 12, 20, 35, 60, 120, 1e9):
        cfg["r_tot"] = rt; gt[rt] = float(score(sub, "M5", cfg, stat)["nll_total"].mean())
    cfg["r_tot"] = min(gt, key=gt.get)
    models = ["M0", "M1", "M2", "M3", "M5"]
    if stat == "a_puerta":
        # dispersión de remates y φ de la beta-binomial, en entrenamiento
        tmp = [dict(d, mu={key: d["shots_mu"]}, yh=0, ya=0) for d in sub]
        cfg["r_shots"] = 8.0
        gp = {}
        for phi in (20.0, 60.0, 200.0, 1e4):
            cfg["phi"] = phi; gp[phi] = float(score(sub[::2], "M4", cfg, stat)["nll_equipos"].mean())
        cfg["phi"] = min(gp, key=gp.get); cfg["rejilla_phi"] = gp
        models.append("M4")
    S = {mo: score(te, mo, cfg, stat) for mo in models}
    out = dict(n_train=len(tr), n_test=len(te), ventana=dict(xi=key[0], vida_media_dias=round(math.log(2) / key[0]) if key[0] else None, k=key[1]),
               rejilla_ventana={f"xi={k[0]},k={k[1]}": round(v, 4) for k, v in grid.items()}, dispersion_r=r, beta_contexto=beta, rejilla_beta=gb, modelos={})
    out["dispersion_total"] = cfg["r_tot"]; out["rejilla_dispersion_total"] = gt
    if "rejilla_phi" in cfg: out["phi"] = cfg["phi"]; out["rejilla_phi"] = cfg["rejilla_phi"]
    base = S["M0"]
    for mo in models:
        s = S[mo]; d = s["nll_equipos"] - base["nll_equipos"]; lo, hi = boot(d)
        dt = s["nll_total"] - base["nll_total"]; lot, hit = boot(dt)
        out["modelos"][mo] = dict(nll_equipos=round(float(s["nll_equipos"].mean()), 4), mejora_equipos_pct=round(float(-d.mean() / base["nll_equipos"].mean() * 100), 2),
                                  ic95_equipos=[round(lo, 5), round(hi, 5)], nll_total=round(float(s["nll_total"].mean()), 4),
                                  mejora_total_pct=round(float(-dt.mean() / base["nll_total"].mean() * 100), 2), ic95_total=[round(lot, 5), round(hit, 5)],
                                  mae_total=round(float(s["mae_total"].mean()), 3), cobertura80=round(s["cobertura80"], 3),
                                  brier={k: round(float(v.mean()), 4) for k, v in s["brier"].items()},
                                  _d=d, _dt=dt)
    return out


if __name__ == "__main__":
    rows = load()
    R = {}
    for stat in STATS:
        R[stat] = run(stat, rows); print(stat, "listo", R[stat]["n_test"], file=sys.stderr)
    # Benjamini-Hochberg sobre todas las comparaciones contra M0 (equipos)
    tests = []
    for stat, o in R.items():
        for mo, v in o["modelos"].items():
            if mo == "M0": continue
            for kind in ("_d", "_dt"):
                d = v.pop(kind); se = d.std(ddof=1) / math.sqrt(len(d)); z = d.mean() / se if se else 0
                tests.append((stat, mo + kind, 0.5 * math.erfc(-z / math.sqrt(2))))
        o["modelos"]["M0"].pop("_d", None); o["modelos"]["M0"].pop("_dt", None)
    tests.sort(key=lambda t: t[2]); ok = set()
    for i, t in enumerate(tests, 1):
        if t[2] <= 0.10 * i / len(tests): ok = {(a, b) for a, b, _ in tests[:i]}
    for stat, o in R.items():
        for mo, v in o["modelos"].items():
            if mo == "M0": continue
            v["bh_pasa"] = (stat, mo + "_d") in ok
            v["acepta_vs_M0"] = bool(v["bh_pasa"] and v["mejora_equipos_pct"] >= 0.5 and v["ic95_equipos"][1] < 0) if mo != "M5" else None
            v["acepta_total_vs_M0"] = bool((stat, mo + "_dt") in ok and v["mejora_total_pct"] >= 0.5 and v["ic95_total"][1] < 0)
        cand = [mo for mo, v in o["modelos"].items() if v.get("acepta_vs_M0")]
        o["elegido"] = min(cand, key=lambda mo: o["modelos"][mo]["nll_equipos"]) if cand else None
        ct = [mo for mo, v in o["modelos"].items() if v.get("acepta_total_vs_M0")]
        o["elegido_total"] = min(ct, key=lambda mo: o["modelos"][mo]["nll_total"]) if ct else None
    json.dump(R, open(OUT, "w"), ensure_ascii=False, indent=1, default=float)
    for stat, o in R.items():
        print(f"\n== {stat}  n_prueba={o['n_test']}  ventana={o['ventana']}  r={o['dispersion_r']}  β={o['beta_contexto']}  elegido={o['elegido']}  total={o['elegido_total']} r_tot={o['dispersion_total']}")
        for mo, v in o["modelos"].items():
            print(f"  {mo}: nll_eq {v['nll_equipos']} ({v['mejora_equipos_pct']:+}% IC {v['ic95_equipos']})  nll_tot {v['nll_total']} ({v['mejora_total_pct']:+}%)  MAE {v['mae_total']}  cob80 {v['cobertura80']}  ok_eq {v.get('acepta_vs_M0')} ok_tot {v.get('acepta_total_vs_M0')}")
