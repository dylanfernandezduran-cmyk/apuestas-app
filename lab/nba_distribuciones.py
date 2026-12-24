"""Laboratorio NRNM · Experimento 33 · 8) props: qué distribución usar en cada mercado y si el simulador está calibrado.

Uso: APUESTAS_DB=copia.db python lab/nba_distribuciones.py SALIDA.json DESDE HASTA SALTO RESTO     (fechas AAAA-MM-DD; un proceso por RESTO)
Para cada jugador con 15+ minutos esperados: media y dispersión de li-v1 (sólo con lo anterior al partido; las bajas son las reales, igual para todas).
Se compara la probabilidad de superar tres líneas (mediana y ±15 %) con cuatro distribuciones: Poisson, binomial negativa (li-v1), normal y la que sale
del simulador. Para combinados, dobles-dobles y minutos sólo existe el simulador; se compara con la frecuencia del propio jugador en sus últimos 20.
"""
from __future__ import annotations

import json, os, sys, time
from datetime import datetime, timezone
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from scipy.stats import nbinom, norm, poisson
from server import alineacion as A, nba_sim as S

COMB = {"pr": ("pts", "reb"), "pa": ("pts", "ast"), "ar": ("reb", "ast"), "pra": ("pts", "reb", "ast")}

pm = lambda v, li: float((v[v >= 0] > li).mean())


def main(sal, d0, d1, salto, resto):
    H = A.historia(); a, b = (int(datetime.fromisoformat(d).replace(tzinfo=timezone.utc).timestamp()) for d in (d0, d1)); G = {}
    for (t, e), bx in H.box.items():
        r = next(iter(bx.values()))
        if a <= r["ts"] < b: G.setdefault(e, {})[t] = bx
    out, par, res, fue, t0 = [], [], [], [], time.time(); ms = {}
    for k, (e, eq) in enumerate(sorted(G.items())):
        if k % salto != resto or len(eq) != 2: continue
        jug, esp = {}, {}
        for t, bx in eq.items():
            r0 = next(iter(bx.values())); L = []; fuera = {p for (tt, p) in H.pos if tt == t and H.estado(t, e, p) == "fuera"}
            for p, r in bx.items():
                if r["min"] <= 0 and not r["cd"]: continue                                # quien estaba disponible y no entró (decisión del entrenador) también cuenta: antes del partido no se sabe
                x = A.variables(H, p, t, r0["opp"], r0["ts"], r0["loc"], fuera)
                if not x or x["mu_min"] < 8: continue
                q = A.proyectar(x); h = H.previos(p, r0["ts"])[-20:]; L.append((dict(id=p, min=q["minutos"], sd=x["min_sd"], entra=S.entra(H, p, t, r0["ts"]), stats={s: (v["mu"], v["r"]) for s, v in q["stats"].items() if s != "pra"}), r, h, q))
            jug["h" if r0["loc"] else "a"] = L; esp["h" if r0["loc"] else "a"] = sum(j["stats"]["pts"][0] for j, *_ in L)
        if min(len(v) for v in jug.values()) < 7: continue
        mh, ma = (float(np.mean([sum(z["pts"] for z in H.box[(t, g[1])].values()) for g in [g for g in H.eq[t] if g[0] < r0["ts"]][-15:]] or [114])) for t in sorted(eq, key=lambda t: -next(iter(eq[t].values()))["loc"]))
        z = S.simular(mh - ma, mh + ma, {l: [j for j, *_ in L] for l, L in jug.items()}, seed=k, lote=5000, tope=5000)
        for l, L in jug.items():
            res.append(240 - sum(r["min"] for _, r, *_ in L)); fue += [(j["entra"], r["min"] > 0) for j, r, *_ in L]; zz = {}
            for j, r, h, q in L:
                sj = z["jugadores"][j["id"]]; ok = q["min_base"] >= 15 and r["min"] > 0                  # si no jugó, la apuesta se cancela
                if not ok: continue
                real = {**r, "min": r["min"], **{c: sum(r[s] for s in u) for c, u in COMB.items()}}; dd = sum(r[s] >= 10 for s in ("pts", "reb", "ast", "stl", "blk")); real["dd"], real["td"] = int(dd >= 2), int(dd >= 3)
                for s, (mu, rr) in {**j["stats"], "pra": (q["stats"]["pra"]["mu"], q["stats"]["pra"]["r"])}.items():
                    n = nbinom(rr, rr / (rr + mu)); med = float(n.ppf(.5))
                    for f in (.85, 1.0, 1.15):
                        li = np.floor(med * f) + .5 if f != 1 else med - .5 if med >= 1 else .5; y = real[s] > li; sd = np.sqrt(mu + mu * mu / rr)
                        out.append((s, y, poisson.sf(li, mu), n.sf(li), 1 - norm.cdf((li - mu) / sd), pm(sj[s], li), np.nan))
                for s in ("pr", "pa", "ar", "min", "dd", "td"):
                    v = [sum(g[u] for u in COMB[s]) if s in COMB else g["min"] if s == "min" else int(sum(g[u] >= 10 for u in ("pts", "reb", "ast", "stl", "blk")) >= (2 if s == "dd" else 3)) for g in h]; li = .5 if s in ("dd", "td") else np.floor(np.median(sj[s][sj[s] >= 0])) + .5
                    out.append((s, real[s] > li, np.nan, np.nan, np.nan, pm(sj[s], li), (sum(x > li for x in v) + 1) / (len(v) + 2)))
                zz[j["id"]] = (sj, r, q["minutos"])
            top = sorted(zz.values(), key=lambda t: -t[2])[:4]                                   # pares de compañeros: puntos+puntos y puntos+asistencias; y jugador + total del partido
            for i in range(len(top)):
                for w in range(i + 1, len(top)):
                    for s1, s2 in (("pts", "pts"), ("pts", "ast")):
                        x1, x2 = top[i][0][s1], top[w][0][s2]; ok = (x1 >= 0) & (x2 >= 0); x1, x2 = x1[ok], x2[ok]; l1, l2 = np.floor(np.median(x1)) + .5, np.floor(np.median(x2)) + .5; b1, b2 = x1 > l1, x2 > l2; par.append((f"{s1}+{s2}", top[i][1][s1] > l1 and top[w][1][s2] > l2, float((b1 & b2).mean()), float(b1.mean() * b2.mean())))
                x1 = top[i][0]["pts"]; ok = x1 >= 0; x1 = x1[ok]; l1 = np.floor(np.median(x1)) + .5; tt = (z["partido"]["h"] + z["partido"]["a"])[ok]; T = np.floor(np.median(tt)) + .5; yt = sum(q["pts"] for bx in eq.values() for q in bx.values()) > T
                par.append(("pts+total", top[i][1]["pts"] > l1 and yt, float(((x1 > l1) & (tt > T)).mean()), float((x1 > l1).mean() * (tt > T).mean())))
        if time.time() - t0 > 95: break
    json.dump(dict(filas=[[s, bool(y)] + [None if v != v else round(float(v), 4) for v in r] for s, y, *r in out], pares=[[a, bool(b), round(c, 4), round(d, 4)] for a, b, c, d in par]), open(sal, "w"))
    print(sal, len(out), len(par), "resto", round(float(np.mean(res)), 2), "entra", np.round(np.mean(fue, 0), 3), round(time.time() - t0), "s")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2], sys.argv[3], int(sys.argv[4]), int(sys.argv[5]))
