"""Laboratorio NRNM · Experimento 33 · 8b) resume las partes de nba_distribuciones.py.   Uso: … SALIDA.json A.json… -- B.json…   (A elige, B confirma)"""
import json, sys
import numpy as np

ix = sys.argv.index("--"); out = {}
for n, F in (("2025-26 (elige)", sys.argv[2:ix]), ("2026-27 (confirma)", sys.argv[ix + 1:])):
    R = [r for f in F for r in json.load(open(f))["filas"]]; P = [r for f in F for r in json.load(open(f))["pares"]]; D = out[n] = dict(stats={}, pares={})
    ll = lambda p, y: float(-np.log(np.where(y, np.clip(p, .003, .997), 1 - np.clip(p, .003, .997))).mean())
    for s in dict.fromkeys(r[0] for r in R):
        q = [r for r in R if r[0] == s]; y = np.array([r[1] for r in q]); d = dict(n=len(q), real=round(100 * float(y.mean()), 1))
        for i, k in enumerate(("poisson", "binomial_negativa", "normal", "simulador", "frecuencia_ult20"), 2):
            v = [r[i] for r in q]
            if v[0] is None: continue
            v = np.array(v, float); d[k] = dict(logloss=round(ll(v, y), 4), media=round(100 * float(v.mean()), 1), ece=round(100 * float(sum(abs(v[b].mean() - y[b].mean()) * b.mean() for c in range(10) if (b := (np.clip((v * 10).astype(int), 0, 9) == c)).any())), 1))
        d["mejor"] = min((k for k in d if isinstance(d[k], dict)), key=lambda k: d[k]["logloss"]); D["stats"][s] = d
    for s in dict.fromkeys(r[0] for r in P):
        q = [r for r in P if r[0] == s]; y = np.array([r[1] for r in q]); a, b = (np.array([r[i] for r in q]) for i in (2, 3)); D["pares"][s] = dict(n=len(q), real=round(100 * float(y.mean()), 1), simulador=round(100 * float(a.mean()), 1), independiente=round(100 * float(b.mean()), 1), logloss=[round(ll(a, y), 4), round(ll(b, y), 4)])
json.dump(out, open(sys.argv[1], "w", encoding="utf-8"), ensure_ascii=False, indent=1)
for n, D in out.items():
    print("==", n)
    for s, d in D["stats"].items(): print(f"{s:5} n={d['n']} real {d['real']} mejor {d['mejor']:18}", {k: (v["logloss"], v["media"], v["ece"]) for k, v in d.items() if isinstance(v, dict)})
    print(D["pares"])
