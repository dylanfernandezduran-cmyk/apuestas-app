"""Laboratorio NRNM · Experimento 9 · Fútbol: distribución completa de marcadores → 1X2, Más/Menos 2.5, ambos anotan, hándicap asiático.

Criterios fijados antes en lab/criterios_mercados.md.

Datos reales (football-data.co.uk, 5 grandes ligas, 2021-22 → 2026-27 a la fecha): goles, momios de APERTURA y de CIERRE de
Pinnacle para 1X2, Más/Menos 2.5 y hándicap asiático. Entrenamiento: 2021-22 → 2023-24. Prueba: 2024-25 → 2026-27.

Modelos (ataque/defensa por equipo, ajuste cada semana sólo con partidos anteriores):
  M0  promedio de la liga (Poisson independiente)
  M1  Poisson independiente (Maher) con decaimiento exp(−ξ·días)
  M2  M1 + Dixon-Coles (ρ)
  M3  Poisson bivariado (componente común λ3 que correlaciona los goles)
  M4  jerárquico: M1 con encogimiento fuerte hacia la media de la liga (prior gamma, pseudo-partidos k) — el MAP de un
      modelo jerárquico bayesiano Poisson-gamma
  Ventanas: ξ ∈ {0, 0.001, 0.002, 0.003, 0.005} (vida media ∞, 693, 347, 231, 139 días), elegido en entrenamiento.
Mercado: Pinnacle sin margen (apertura y cierre). Prueba de información: mezcla logística mercado+modelo ajustada en entrenamiento.
"""
from __future__ import annotations

import csv, io, json, math, os, sys
from datetime import datetime, timedelta

import numpy as np
from scipy.stats import poisson

LEAGUES = {"E0": "Premier", "SP1": "LaLiga", "I1": "Serie A", "D1": "Bundesliga", "F1": "Ligue 1"}
SEASONS = ["2122", "2223", "2324", "2425", "2526", "2627"]
TRAIN = {"2122", "2223", "2324"}
DATA = os.environ.get("FD_DIR", "/tmp/fd")
G = 11
OUT = os.path.join(os.path.dirname(__file__), "resultados", "futbol_mercados.json")


def fnum(r, k):
    try:
        v = float(r.get(k) or "")
        return v if v > 1.0 else None
    except ValueError:
        return None


def load():
    rows = []
    for s in SEASONS:
        for l in LEAGUES:
            p = os.path.join(DATA, f"{l}_{s}.csv")
            if not os.path.exists(p): continue
            for r in csv.DictReader(io.StringIO(open(p, encoding="utf-8-sig", errors="ignore").read())):
                try:
                    d = datetime.strptime(r["Date"], "%d/%m/%Y" if len(r["Date"]) == 10 else "%d/%m/%y")
                    hg, ag = int(r["FTHG"]), int(r["FTAG"])
                except (KeyError, ValueError):
                    continue
                def num(k):
                    try: return float(r.get(k) or "")
                    except ValueError: return None
                rows.append(dict(lg=l, season=s, date=d, home=r["HomeTeam"], away=r["AwayTeam"], hg=hg, ag=ag,
                                 c1=tuple(fnum(r, k) for k in ("PSCH", "PSCD", "PSCA")), o1=tuple(fnum(r, k) for k in ("PSH", "PSD", "PSA")),
                                 cou=(fnum(r, "PC>2.5"), fnum(r, "PC<2.5")), oou=(fnum(r, "P>2.5"), fnum(r, "P<2.5")),
                                 cah=(num("AHCh"), fnum(r, "PCAHH"), fnum(r, "PCAHA")), oah=(num("AHh"), fnum(r, "PAHH"), fnum(r, "PAHA")),
                                 hs=num("HS"), as_=num("AS"), hst=num("HST"), ast=num("AST"), hc=num("HC"), ac=num("AC"),
                                 hy=num("HY"), ay=num("AY"), hr=num("HR"), ar=num("AR"), ref=r.get("Referee") or ""))
    rows.sort(key=lambda r: (r["date"], r["lg"]))
    return rows


def devig(o):
    if not o or any(x is None for x in o): return None
    q = np.array([1 / x for x in o]); return q / q.sum()


# ------------------------------------------------------------------ ajuste ataque/defensa (vectorizado)
def fit(H, A, hg, ag, w, nteams, k=1.0, iters=30):
    """Poisson ataque/defensa + localía, MLE ponderada con prior gamma(k,k) en ataque y defensa (k pseudo-partidos)."""
    att = np.ones(nteams); dfn = np.ones(nteams); home = 1.3
    for _ in range(iters):
        na = np.bincount(H, w * hg, nteams) + np.bincount(A, w * ag, nteams)
        da = np.bincount(H, w * home * dfn[A], nteams) + np.bincount(A, w * dfn[H], nteams)
        att = (na + k) / (da + k)
        nd = np.bincount(A, w * hg, nteams) + np.bincount(H, w * ag, nteams)
        dd = np.bincount(A, w * home * att[H], nteams) + np.bincount(H, w * att[A], nteams)
        dfn = (nd + k) / (dd + k)
        home = (w * hg).sum() / max((w * att[H] * dfn[A]).sum(), 1e-9)
    return att, dfn, home


def mat_indep(mh, ma):
    return np.outer(poisson.pmf(np.arange(G), mh), poisson.pmf(np.arange(G), ma))


def mat_dc(mh, ma, rho):
    M = mat_indep(mh, ma)
    M[0, 0] *= 1 - mh * ma * rho; M[0, 1] *= 1 + mh * rho; M[1, 0] *= 1 + ma * rho; M[1, 1] *= 1 - rho
    M = np.clip(M, 0, None); return M / M.sum()


def mat_biv(mh, ma, l3):
    """Poisson bivariado: X=U+C, Y=V+C, C~Pois(l3); medias mh, ma se conservan."""
    l3 = min(l3, 0.95 * min(mh, ma))
    pu = poisson.pmf(np.arange(G), mh - l3); pv = poisson.pmf(np.arange(G), ma - l3); pc = poisson.pmf(np.arange(G), l3)
    M = np.zeros((G, G))
    for c in range(G):
        if pc[c] < 1e-12: break
        sub = np.outer(pu[:G - c], pv[:G - c]) * pc[c]
        M[c:, c:] += sub
    return M / M.sum()


I, J = np.meshgrid(np.arange(G), np.arange(G), indexing="ij")


def mk(M):
    h = M[I > J].sum(); d = np.trace(M); o = M[I + J > 2].sum(); btts = M[(I > 0) & (J > 0)].sum()
    return np.array([h, d, 1 - h - d]), o, btts


def ah_probs(M, line):
    """Hándicap asiático del local (línea del local, p.ej. −0.75). -> [(p_gana, p_pierde, peso)] por media línea."""
    halves = [line] if abs(line * 4) % 2 == 0 else [line - 0.25, line + 0.25]
    out = []
    D = I - J
    for h in halves:
        win = M[D + h > 1e-9].sum(); lose = M[D + h < -1e-9].sum()
        out.append((win, lose, 1 / len(halves)))
    return out


def ah_outcome(hg, ag, line):
    halves = [line] if abs(line * 4) % 2 == 0 else [line - 0.25, line + 0.25]
    return [(1 if hg - ag + h > 1e-9 else 0 if hg - ag + h < -1e-9 else None) for h in halves]


# ------------------------------------------------------------------ walk-forward
XIS = (0.0, 0.001, 0.002, 0.003, 0.005)
KS = (1.0, 3.0, 6.0, 12.0)
RHOS = (-0.15, -0.1, -0.05, 0.0)
L3S = (0.0, 0.05, 0.1, 0.15, 0.2)


def walk(rows, window_days=730):
    by_lg = {}
    for r in rows: by_lg.setdefault(r["lg"], []).append(r)
    P = []
    for lg, rs in by_lg.items():
        teams = sorted({r["home"] for r in rs} | {r["away"] for r in rs}); ti = {t: i for i, t in enumerate(teams)}
        Hh = np.array([ti[r["home"]] for r in rs]); Aa = np.array([ti[r["away"]] for r in rs])
        hg = np.array([r["hg"] for r in rs], float); ag = np.array([r["ag"] for r in rs], float)
        dt = np.array([r["date"].toordinal() for r in rs])
        sth = np.array([r["hst"] if r["hst"] is not None else np.nan for r in rs], float); sta = np.array([r["ast"] if r["ast"] is not None else np.nan for r in rs], float)
        weeks = {}
        for i, r in enumerate(rs): weeks.setdefault((r["date"] - timedelta(days=r["date"].weekday())).toordinal(), []).append(i)
        for wk in sorted(weeks):
            m = (dt < wk) & (wk - dt <= window_days)
            if m.sum() < 200: continue
            h, a, x, y, age = Hh[m], Aa[m], hg[m], ag[m], wk - dt[m]
            seen = set(h) | set(a)
            fits = {}
            for xi in XIS:
                fits[(xi, 1.0)] = fit(h, a, x, y, np.exp(-xi * age), len(teams), 1.0)
            for k in KS[1:]:
                fits[(0.002, k)] = fit(h, a, x, y, np.exp(-0.002 * age), len(teams), k)
            # M5: remates a puerta × conversión de la liga (proxy de xG; experimento 13)
            sh_, sa_ = sth[m], sta[m]; ok = ~(np.isnan(sh_) | np.isnan(sa_))
            conv = (x[ok].sum() + y[ok].sum()) / max(sh_[ok].sum() + sa_[ok].sum(), 1)
            fits["SOT"] = fit(h[ok], a[ok], sh_[ok] * conv, sa_[ok] * conv, np.exp(-0.005 * age[ok]), len(teams), 12.0)
            bh, ba = x.mean(), y.mean()
            for i in weeks[wk]:
                r = rs[i]
                if Hh[i] not in seen or Aa[i] not in seen: continue
                d = dict(lg=lg, season=r["season"], date=r["date"].isoformat()[:10], hg=r["hg"], ag=r["ag"], row=r, mus={})
                d["mus"]["M0"] = (bh, ba)
                for key, (att, dfn, home) in fits.items():
                    d["mus"][key] = (att[Hh[i]] * dfn[Aa[i]] * home, att[Aa[i]] * dfn[Hh[i]])
                P.append(d)
    return P


# ------------------------------------------------------------------ métricas
def ll(p, y):
    return -math.log(max(p, 1e-12)) if y else -math.log(max(1 - p, 1e-12))


def boot(d, n=2000, seed=11):
    d = np.asarray(d, float); rng = np.random.default_rng(seed)
    idx = rng.integers(0, len(d), (n, len(d))); ms = d[idx].mean(1)
    return float(np.quantile(ms, 0.025)), float(np.quantile(ms, 0.975))


def logit(p):
    p = np.clip(p, 1e-6, 1 - 1e-6); return np.log(p / (1 - p))


def fit_blend(pk, pm, y):
    """p = σ(a·logit(pk) + b·logit(pm) + c), ajuste por Newton en entrenamiento."""
    X = np.column_stack([logit(pk), logit(pm), np.ones(len(pk))]); y = np.asarray(y, float); w = np.array([1.0, 0.0, 0.0])
    for _ in range(50):
        z = X @ w; p = 1 / (1 + np.exp(-z)); g = X.T @ (p - y); Hs = (X * (p * (1 - p))[:, None]).T @ X + 1e-6 * np.eye(3)
        w -= np.linalg.solve(Hs, g)
    return w


def apply_blend(w, pk, pm):
    return 1 / (1 + np.exp(-(w[0] * logit(pk) + w[1] * logit(pm) + w[2])))


def evaluate(P):
    tr = [p for p in P if p["season"] in TRAIN]; te = [p for p in P if p["season"] not in TRAIN]
    res = dict(n_train=len(tr), n_test=len(te), periodo_prueba=[te[0]["date"], te[-1]["date"]] if te else None)

    # --- 1) elegir hiperparámetros SÓLO en entrenamiento (log loss 1X2 + O/U)
    def score_cfg(S, key, kind, par):
        tot = 0.0
        for p in S:
            mh, ma = p["mus"][key]
            M = mat_indep(mh, ma) if kind == "ind" else mat_dc(mh, ma, par) if kind == "dc" else mat_biv(mh, ma, par)
            x3, o, _ = mk(M); y = 0 if p["hg"] > p["ag"] else 1 if p["hg"] == p["ag"] else 2
            tot += -math.log(max(x3[y], 1e-12)) + ll(o, p["hg"] + p["ag"] > 2)
        return tot / len(S)
    sub = tr[::3]
    grid_xi = {xi: score_cfg(sub, (xi, 1.0), "ind", 0) for xi in XIS}
    xi = min(grid_xi, key=grid_xi.get)
    grid_k = {1.0: grid_xi[0.002]} | {k: score_cfg(sub, (0.002, k), "ind", 0) for k in KS[1:]}
    kbest = min(grid_k, key=grid_k.get)
    key1 = (xi, 1.0); key4 = (0.002, kbest)
    grid_rho = {rho: score_cfg(sub, key1, "dc", rho) for rho in RHOS}; rho = min(grid_rho, key=grid_rho.get)
    grid_l3 = {l3: score_cfg(sub, key1, "biv", l3) for l3 in L3S}; l3 = min(grid_l3, key=grid_l3.get)
    res["hiperparametros"] = dict(xi=xi, vida_media_dias=(round(math.log(2) / xi) if xi else None), rejilla_xi=grid_xi,
                                  k_jerarquico=kbest, rejilla_k=grid_k, rho=rho, rejilla_rho=grid_rho, lambda3=l3, rejilla_l3=grid_l3)

    models = {"M0": ("M0", "ind", 0), "M1": (key1, "ind", 0), "M2": (key1, "dc", rho), "M3": (key1, "biv", l3), "M4": (key4, "ind", 0), "M5": ("SOT", "ind", 0)}

    def preds(S):
        out = []
        for p in S:
            row = p["row"]; q = dict(y=0 if p["hg"] > p["ag"] else 1 if p["hg"] == p["ag"] else 2, over=int(p["hg"] + p["ag"] > 2),
                                     btts=int(p["hg"] > 0 and p["ag"] > 0), hg=p["hg"], ag=p["ag"], row=row, m={})
            for name, (key, kind, par) in models.items():
                mh, ma = p["mus"][key]
                M = mat_indep(mh, ma) if kind == "ind" else mat_dc(mh, ma, par) if kind == "dc" else mat_biv(mh, ma, par)
                x3, o, bt = mk(M); q["m"][name] = dict(x3=x3, o=o, bt=bt, M=M if name in ("M2", "M3") else None)
            out.append(q)
        return out
    PT, PE = preds(tr), preds(te)

    # --- 2) cada modelo contra M0 en prueba (sin mercado: todos los partidos)
    def metric(S, name, mkt):
        v = []
        for q in S:
            x = q["m"][name]
            if mkt == "1x2": v.append(-math.log(max(x["x3"][q["y"]], 1e-12)))
            elif mkt == "ou": v.append(ll(x["o"], q["over"]))
            elif mkt == "btts": v.append(ll(x["bt"], q["btts"]))
        return np.array(v)
    vs_m0 = {}
    pvals = []
    for mkt in ("1x2", "ou", "btts"):
        base = metric(PE, "M0", mkt)
        for name in ("M1", "M2", "M3", "M4", "M5"):
            v = metric(PE, name, mkt); d = v - base; lo, hi = boot(d)
            imp = -d.mean() / base.mean() * 100
            vs_m0[f"{mkt}:{name}"] = dict(n=len(v), logloss=round(float(v.mean()), 4), m0=round(float(base.mean()), 4), mejora_pct=round(imp, 2), ic95=[round(lo, 5), round(hi, 5)])
            se = d.std(ddof=1) / math.sqrt(len(d)); z = d.mean() / se if se else 0
            pvals.append((f"{mkt}:{name}", 0.5 * math.erfc(-z / math.sqrt(2))))   # H1: d<0 (mejora)
    # Benjamini-Hochberg
    pvals.sort(key=lambda t: t[1]); m = len(pvals); passed = set()
    for i, (k, pv) in enumerate(pvals, 1):
        if pv <= 0.10 * i / m: passed = {kk for kk, _ in pvals[:i]}
    for k, v in vs_m0.items():
        v["bh_pasa"] = k in passed
        v["acepta_vs_M0"] = bool(k in passed and v["mejora_pct"] >= 0.5 and v["ic95"][1] < 0)
    res["vs_M0"] = vs_m0
    best = {mkt: min(("M1", "M2", "M3", "M4"), key=lambda n: vs_m0[f"{mkt}:{n}"]["logloss"]) for mkt in ("1x2", "ou", "btts")}
    res["mejor_modelo"] = best

    # --- 3) contra el mercado (apertura y cierre) + mezcla ajustada en entrenamiento
    def binary_sets(S, mkt, when, name):
        pk, pm, y = [], [], []
        for q in S:
            r = q["row"]
            if mkt == "ou":
                mp = devig(r["oou"] if when == "open" else r["cou"])
                if mp is None: continue
                pk.append(mp[0]); pm.append(q["m"][name]["o"]); y.append(q["over"])
            elif mkt == "home":   # 1X2 reducido a «gana el local» (binario) para la mezcla
                mp = devig(r["o1"] if when == "open" else r["c1"])
                if mp is None: continue
                pk.append(mp[0]); pm.append(q["m"][name]["x3"][0]); y.append(int(q["y"] == 0))
            elif mkt == "away":
                mp = devig(r["o1"] if when == "open" else r["c1"])
                if mp is None: continue
                pk.append(mp[2]); pm.append(q["m"][name]["x3"][2]); y.append(int(q["y"] == 2))
            elif mkt == "ah":
                line, oh, oa = r["oah"] if when == "open" else r["cah"]
                mp = devig((oh, oa)) if (line is not None and oh and oa) else None
                if mp is None: continue
                M = q["m"][name]["M"]
                for (w, l, wt), out in zip(ah_probs(M, line), ah_outcome(q["hg"], q["ag"], line)):
                    if out is None or w + l <= 0: continue
                    pk.append(mp[0]); pm.append(w / (w + l)); y.append(out)
        return np.array(pk), np.array(pm), np.array(y)

    vs_mkt = {}
    for mkt, name in (("ou", best["ou"]), ("ou", "M5"), ("home", best["1x2"]), ("away", best["1x2"]), ("ah", "M2"), ("ah", "M3")):
        for when in ("open", "close"):
            ktr = binary_sets(PT, mkt, when, name); kte = binary_sets(PE, mkt, when, name)
            if len(kte[2]) < 100: continue
            w = fit_blend(*ktr)
            wr = fit_blend(ktr[0], ktr[0], ktr[2])        # mercado recalibrado solo (misma forma, sin el modelo)
            pb = apply_blend(w, kte[0], kte[1]); pr = apply_blend(wr, kte[0], kte[0])
            l_m = np.array([ll(p, y) for p, y in zip(kte[0], kte[2])]); l_mod = np.array([ll(p, y) for p, y in zip(kte[1], kte[2])])
            l_b = np.array([ll(p, y) for p, y in zip(pb, kte[2])]); l_r = np.array([ll(p, y) for p, y in zip(pr, kte[2])])
            lo, hi = boot(l_b - l_m); lo2, hi2 = boot(l_b - l_r)
            d = l_b - l_r; se = d.std(ddof=1) / math.sqrt(len(d)); z = d.mean() / se if se else 0
            vs_mkt[f"{mkt}:{name}:{when}"] = dict(n=int(len(l_m)), logloss_mercado=round(float(l_m.mean()), 4), logloss_modelo=round(float(l_mod.mean()), 4),
                                                   logloss_mercado_recal=round(float(l_r.mean()), 4), logloss_mezcla=round(float(l_b.mean()), 4),
                                                   peso_mercado=round(float(w[0]), 3), peso_modelo=round(float(w[1]), 3),
                                                   ic95_mezcla_menos_mercado=[round(lo, 5), round(hi, 5)], ic95_mezcla_menos_recal=[round(lo2, 5), round(hi2, 5)],
                                                   p_una_cola=0.5 * math.erfc(-z / math.sqrt(2)))
    # el modelo aporta información sólo si mejora al mercado recalibrado (IC < 0) y pasa BH sobre todas las pruebas de mercado
    ps = sorted(vs_mkt.items(), key=lambda kv: kv[1]["p_una_cola"]); m = len(ps); ok = set()
    for i, (k, v) in enumerate(ps, 1):
        if v["p_una_cola"] <= 0.10 * i / m: ok = {kk for kk, _ in ps[:i]}
    for k, v in vs_mkt.items():
        v["bh_pasa"] = k in ok
        v["aporta_info"] = bool(k in ok and v["ic95_mezcla_menos_recal"][1] < 0 and v["ic95_mezcla_menos_mercado"][1] < 0 and v["peso_modelo"] > 0)
    res["vs_mercado"] = vs_mkt

    # --- 4) ¿el cierre se mueve hacia el modelo? (fuente de CLV)
    mv = []
    for q in PE:
        r = q["row"]; po, pc = devig(r["oou"]), devig(r["cou"])
        if po is None or pc is None: continue
        mv.append((q["m"][best["ou"]]["o"] - po[0], pc[0] - po[0]))
    if mv:
        a = np.array(mv); res["clv_ou"] = dict(n=len(a), corr_modelo_vs_movimiento=round(float(np.corrcoef(a[:, 0], a[:, 1])[0, 1]), 4))

    # --- 5) calibración de ambos anotan (sin precio histórico) del mejor modelo
    pb = np.array([q["m"][best["btts"]]["bt"] for q in PE]); yb = np.array([q["btts"] for q in PE])
    bins = np.clip((pb * 10).astype(int), 0, 9); cal = []
    for b in range(10):
        s = bins == b
        if s.sum() >= 30: cal.append(dict(rango=f"{b*10}-{b*10+10}%", n=int(s.sum()), pred=round(float(pb[s].mean()) * 100, 1), real=round(float(yb[s].mean()) * 100, 1)))
    res["calibracion_btts"] = cal
    return res


if __name__ == "__main__":
    rows = load()
    print("partidos:", len(rows), "temporadas:", sorted({r["season"] for r in rows}))
    P = walk(rows)
    print("predicciones walk-forward:", len(P))
    R = evaluate(P)
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    json.dump(R, open(OUT, "w"), ensure_ascii=False, indent=1, default=float)
    print(json.dumps({k: R[k] for k in ("n_train", "n_test", "hiperparametros", "mejor_modelo")}, ensure_ascii=False, default=float)[:1500])
    for k, v in R["vs_M0"].items(): print("M0", k, v)
    for k, v in R["vs_mercado"].items(): print("MKT", k, v)
    print(R.get("clv_ou")); print(R["calibracion_btts"])
