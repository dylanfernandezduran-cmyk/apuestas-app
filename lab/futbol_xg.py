"""Laboratorio NRNM · Experimento 13 · Fútbol: ¿el xG mejora al modelo de goles? ¿aporta sobre Pinnacle?

Criterios: lab/criterios_mercados.md (fijados antes).
Datos reales:
  - xG por remate de StatsBomb Open Data (temporada 2015-16 completa de Premier, LaLiga, Serie A y Ligue 1; la Bundesliga
    abierta trae sólo 34 partidos y se excluye). lab/statsbomb_xg.py
  - Goles y momios de Pinnacle (1X2) y promedio del mercado (Más/Menos 2.5) de football-data.co.uk, 2014-15 y 2015-16.
  Understat (xG actual) hoy responde a la nube con una página vacía: no se pudo usar para temporadas recientes.

Diseño: ajuste semanal ataque/defensa (como el experimento 9) con historia 2014-15 (goles) + 2015-16 hasta esa semana.
  G   ratings con goles
  X   ratings con xG en 2015-16 (2014-15 sólo tiene goles)
  GX  ratings con w·xG + (1−w)·goles en 2015-16
  S   ratings con remates a puerta × conversión de la liga (proxy de xG que sí existe en todas las temporadas)
w, ξ y ρ se eligen con los partidos de ago-dic 2015; la prueba es ene-may 2016.
"""
from __future__ import annotations

import csv, io, json, math, os, sys
from datetime import datetime, timedelta

import numpy as np

sys.path.insert(0, os.path.dirname(__file__))
from futbol_mercados import fit, mat_dc, mk, devig, ll, boot, fit_blend, apply_blend  # noqa: E402

XG = os.environ.get("SB_XG", "/tmp/sb/xg_1516.csv")
FD = os.environ.get("FD_DIR", "/tmp/fd")
LEAGUES = ("E0", "SP1", "I1", "F1")
CUT = datetime(2016, 1, 1)
OUT = os.path.join(os.path.dirname(__file__), "resultados", "futbol_xg.json")


def fnum(v):
    try:
        x = float(v); return x if x > 1 else None
    except (TypeError, ValueError):
        return None


def load():
    xg = {}
    for r in csv.DictReader(open(XG)):
        if r["comp"] not in LEAGUES: continue
        xg.setdefault(r["comp"], []).append(r)
    rows = []
    for lg in LEAGUES:
        for s in ("1415", "1516"):
            for r in csv.DictReader(io.StringIO(open(os.path.join(FD, f"{lg}_{s}.csv"), encoding="utf-8-sig", errors="ignore").read())):
                try:
                    d = datetime.strptime(r["Date"], "%d/%m/%Y" if len(r["Date"]) == 10 else "%d/%m/%y")
                    hg, ag = int(r["FTHG"]), int(r["FTAG"])
                except (KeyError, ValueError):
                    continue
                rows.append(dict(lg=lg, season=s, date=d, home=r["HomeTeam"], away=r["AwayTeam"], hg=hg, ag=ag,
                                 hst=float(r.get("HST") or 0), ast=float(r.get("AST") or 0),
                                 c1=tuple(fnum(r.get(k)) for k in ("PSH", "PSD", "PSA")), ou=(fnum(r.get("BbAv>2.5")), fnum(r.get("BbAv<2.5")))))
    # emparejar xG (StatsBomb) con football-data: misma liga, fecha ±1 día y mismo marcador; nombres por mayoría
    by = {}
    for r in rows:
        if r["season"] == "1516": by.setdefault((r["lg"], r["hg"], r["ag"]), []).append(r)
    votes = {}
    for lg, L in xg.items():
        for x in L:
            d = datetime.strptime(x["date"], "%Y-%m-%d")
            cand = [r for r in by.get((lg, int(x["hg"]), int(x["ag"])), []) if abs((r["date"] - d).days) <= 1]
            if len(cand) == 1:
                votes.setdefault((lg, x["home"]), {}).setdefault(cand[0]["home"], 0); votes[(lg, x["home"])][cand[0]["home"]] += 1
                votes.setdefault((lg, x["away"]), {}).setdefault(cand[0]["away"], 0); votes[(lg, x["away"])][cand[0]["away"]] += 1
    name = {k: max(v, key=v.get) for k, v in votes.items()}
    idx = {(r["lg"], r["home"], r["away"]): r for r in rows if r["season"] == "1516"}
    matched = 0
    for lg, L in xg.items():
        for x in L:
            r = idx.get((lg, name.get((lg, x["home"])), name.get((lg, x["away"]))))
            if r and r["hg"] == int(x["hg"]) and r["ag"] == int(x["ag"]):
                r["hx"], r["ax"] = float(x["h_xg"]), float(x["a_xg"]); matched += 1
    rows.sort(key=lambda r: (r["date"], r["lg"]))
    return rows, matched


def walk(rows, w_grid=(0.0, 0.25, 0.5, 0.75, 1.0), xis=(0.0, 0.003, 0.006)):
    P = []
    for lg in LEAGUES:
        rs = [r for r in rows if r["lg"] == lg]
        teams = sorted({r["home"] for r in rs} | {r["away"] for r in rs}); ti = {t: i for i, t in enumerate(teams)}
        H = np.array([ti[r["home"]] for r in rs]); A = np.array([ti[r["away"]] for r in rs])
        hg = np.array([r["hg"] for r in rs], float); ag = np.array([r["ag"] for r in rs], float)
        hx = np.array([r.get("hx", np.nan) for r in rs]); ax = np.array([r.get("ax", np.nan) for r in rs])
        has = ~np.isnan(hx)
        conv = (hg.sum() + ag.sum()) / max(sum(r["hst"] + r["ast"] for r in rs), 1)
        hs = np.array([r["hst"] for r in rs]) * conv; as_ = np.array([r["ast"] for r in rs]) * conv
        dt = np.array([r["date"].toordinal() for r in rs]); s16 = np.array([r["season"] == "1516" for r in rs])
        weeks = {}
        for i, r in enumerate(rs):
            if r["season"] == "1516" and r["date"] >= datetime(2015, 9, 14) and "hx" in r:
                weeks.setdefault((r["date"] - timedelta(days=r["date"].weekday())).toordinal(), []).append(i)
        for wk in sorted(weeks):
            m = dt < wk
            age = wk - dt[m]; h, a = H[m], A[m]
            out = {}
            for xi in xis:
                wts = np.exp(-xi * age)
                out[("G", xi)] = fit(h, a, hg[m], ag[m], wts, len(teams), 3.0)
                out[("S", xi)] = fit(h, a, np.where(s16[m], hs[m], hg[m]), np.where(s16[m], as_[m], ag[m]), wts, len(teams), 3.0)
                for wv in w_grid:
                    th = np.where(s16[m] & has[m], wv * np.nan_to_num(hx[m]) + (1 - wv) * hg[m], hg[m])
                    ta = np.where(s16[m] & has[m], wv * np.nan_to_num(ax[m]) + (1 - wv) * ag[m], ag[m])
                    out[("GX", xi, wv)] = fit(h, a, th, ta, wts, len(teams), 3.0)
            for i in weeks[wk]:
                r = rs[i]; d = dict(lg=lg, date=r["date"], hg=r["hg"], ag=r["ag"], c1=r["c1"], ou=r["ou"], mu={})
                for k, (at, df, ho) in out.items():
                    d["mu"][k] = (at[H[i]] * df[A[i]] * ho, at[A[i]] * df[H[i]])
                P.append(d)
    return P


def scores(P, key, rho=-0.05):
    v13, vou = [], []
    for d in P:
        x3, o, _ = mk(mat_dc(*d["mu"][key], rho)); y = 0 if d["hg"] > d["ag"] else 1 if d["hg"] == d["ag"] else 2
        v13.append(-math.log(max(x3[y], 1e-12))); vou.append(ll(o, d["hg"] + d["ag"] > 2))
    return np.array(v13), np.array(vou)


def main():
    rows, matched = load()
    P = walk(rows)
    tr = [d for d in P if d["date"] < CUT]; te = [d for d in P if d["date"] >= CUT]
    res = dict(xg_emparejados=matched, n_ajuste=len(tr), n_prueba=len(te), conversion_nota="S = remates a puerta × conversión de la liga")
    # selección en ajuste
    grid = {}
    for k in tr[0]["mu"]:
        a, b = scores(tr, k); grid[k] = float(a.mean() + b.mean())
    def best(prefix):
        ks = [k for k in grid if k[0] == prefix]; return min(ks, key=grid.get)
    sel = {"G": best("G"), "S": best("S"), "GX": best("GX")}
    res["seleccion"] = {n: dict(xi=k[1], peso_xg=(k[2] if n == "GX" else None)) for n, k in sel.items()}
    res["rejilla_peso_xg"] = {str(k[2]): round(v, 4) for k, v in grid.items() if k[0] == "GX" and k[1] == sel["GX"][1]}
    # prueba vs G
    base13, baseou = scores(te, sel["G"])
    res["vs_goles"] = {}
    for n in ("S", "GX"):
        a, b = scores(te, sel[n])
        for nm, v, bv in (("1x2", a, base13), ("ou", b, baseou)):
            d = v - bv; lo, hi = boot(d)
            res["vs_goles"][f"{n}:{nm}"] = dict(n=len(v), logloss=round(float(v.mean()), 4), goles=round(float(bv.mean()), 4),
                                               mejora_pct=round(float(-d.mean() / bv.mean() * 100), 2), ic95=[round(lo, 5), round(hi, 5)],
                                               acepta=bool(hi < 0 and -d.mean() / bv.mean() * 100 >= 0.5))
    # vs mercado (1X2 Pinnacle: gana local / visitante; Más 2.5: promedio del mercado) con mezcla ajustada en ago-dic
    res["vs_mercado"] = {}
    for n in ("G", "GX", "S"):
        for which in ("home", "away", "over"):
            def sets(S):
                pk, pm, y = [], [], []
                for d in S:
                    x3, o, _ = mk(mat_dc(*d["mu"][sel[n]], -0.05))
                    if which == "over":
                        mp = devig(d["ou"]) if all(d["ou"]) else None
                        if mp is None: continue
                        pk.append(mp[0]); pm.append(o); y.append(int(d["hg"] + d["ag"] > 2))
                    else:
                        mp = devig(d["c1"]) if all(d["c1"]) else None
                        if mp is None: continue
                        j = 0 if which == "home" else 2
                        pk.append(mp[j]); pm.append(x3[j]); y.append(int((d["hg"] > d["ag"]) if j == 0 else (d["hg"] < d["ag"])))
                return np.array(pk), np.array(pm), np.array(y)
            A, B = sets(tr), sets(te)
            w = fit_blend(*A); wr = fit_blend(A[0], A[0], A[2])
            pb = apply_blend(w, B[0], B[1]); pr = apply_blend(wr, B[0], B[0])
            lm = np.array([ll(p, y) for p, y in zip(B[0], B[2])]); lmo = np.array([ll(p, y) for p, y in zip(B[1], B[2])])
            lb = np.array([ll(p, y) for p, y in zip(pb, B[2])]); lr = np.array([ll(p, y) for p, y in zip(pr, B[2])])
            lo, hi = boot(lb - lr)
            res["vs_mercado"][f"{n}:{which}"] = dict(n=int(len(lm)), mercado=round(float(lm.mean()), 4), modelo=round(float(lmo.mean()), 4),
                                                     mezcla=round(float(lb.mean()), 4), peso_modelo=round(float(w[1]), 3),
                                                     ic95_mezcla_menos_recal=[round(lo, 5), round(hi, 5)], aporta_info=bool(hi < 0 and w[1] > 0))
    return res


if __name__ == "__main__":
    R = main()
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    json.dump(R, open(OUT, "w"), ensure_ascii=False, indent=1, default=float)
    print(json.dumps(R, ensure_ascii=False, indent=1, default=float))
