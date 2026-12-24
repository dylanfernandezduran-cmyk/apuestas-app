"""Laboratorio NRNM · Experimento 33 · 10) ¿obligar a que los minutos sumen 240 mejora la proyección cuando falta alguien importante?

Uso: APUESTAS_DB=copia.db python lab/nba_minutos240.py SALIDA.json DESDE HASTA SALTO RESTO
Por equipo-partido: disponibles = quienes estuvieron vestidos (se sabe antes del partido). li-v1 da sus minutos por separado; la versión «240» los ajusta
juntos con distintas fuerzas y reglas de reparto. Se compara el error en minutos y en puntos de quienes jugaron, separando partidos con baja nueva grande.
"""
from __future__ import annotations

import json, os, sys, time
from datetime import datetime, timezone
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from server import alineacion as A, nba_sim as S

REGLAS = {"parejo": lambda m, sd, b: m ** 0 , "proporcional": lambda m, sd, b: m, "firmeza": lambda m, sd, b: sd * np.sqrt(m), "hueco": lambda m, sd, b: np.maximum(40 - m, 1) * np.sqrt(m),
          "banca": lambda m, sd, b: np.where(m < 14, 1.0, .02), "banca y algo": lambda m, sd, b: np.where(m < 14, 1.0, .15), "exp": lambda m, sd, b: np.exp(-m / 7)}


def main(sal, d0, d1, salto, resto):
    H = A.historia(); a, b = (int(datetime.fromisoformat(d).replace(tzinfo=timezone.utc).timestamp()) for d in (d0, d1)); out = []; t0 = time.time()
    K = sorted((next(iter(bx.values()))["ts"], t, e) for (t, e), bx in H.box.items() if a <= next(iter(bx.values()))["ts"] < b)
    for i, (ts, t, e) in enumerate(K):
        if i % salto != resto: continue
        bx = H.box[(t, e)]; r0 = next(iter(bx.values())); fu = {p for (tt, p) in H.pos if tt == t and H.estado(t, e, p) == "fuera"}; L = []
        for p, r in bx.items():
            if r["min"] <= 0 and not r["cd"]: continue
            x = A.variables(H, p, t, r0["opp"], ts, r0["loc"], fu)
            q = A.proyectar(x) if x else None; L.append((p, q["minutos"] if q else 6.0, max(x["min_sd"], 2.0) if x else 5.0, S.entra(H, p, t, ts), r["min"], r["pts"], q["stats"]["pts"]["mu"] if q else None, x["mu_min"] if x else 0, x["v_min"] if x else None))
        if len(L) < 7 or sum(z[4] for z in L) < 230: continue
        m, sd, en = (np.array([z[k] for z in L], float) for k in (1, 2, 3)); tot = sum(z[4] for z in L); v = np.median([z[8] for z in L if z[8] is not None] or [0])
        esp = m * en; res = {"li": m}
        for n, f in REGLAS.items():
            w = f(m, sd, None) * en; k = m.copy()
            for _ in range(6): k = np.clip(k + (240 - (k * en).sum()) * w / max((w * en).sum(), 1e-6), 0, 42)
            res[n] = k
        for j, z in enumerate(L):
            if z[4] > 0: out.append([round(float(v), 1), z[4], z[5], round(z[6] or 0, 2), round(float(esp.sum()), 1)] + [round(float(res[n][j]), 2) for n in ("li", *REGLAS)] + [round(z[7], 1)])
        if time.time() - t0 > 80: break
    json.dump(out, open(sal, "w")); print(sal, len(out), round(time.time() - t0), "s")


def resumen(sal, A_, B_):
    o = {}
    for n, F in (("2025-26 (elige)", A_), ("2026-27 (confirma)", B_)):
        X = np.array([r for f in F for r in json.load(open(f))], float); o[n] = {}
        R_, N_ = X[:, -1] >= 12, X[:, -1] < 12
        for g, k in (("BANCA (menos de 12 min) · vacante < 25", N_ & (X[:, 0] < 25)), ("BANCA (menos de 12 min) · vacante 25+", N_ & (X[:, 0] >= 25)), ("sin cambios (vacante < 10 min)", R_ & (X[:, 0] < 10)), ("vacante 10 a 25 min", R_ & (X[:, 0] >= 10) & (X[:, 0] < 25)), ("vacante de 25 min o más", R_ & (X[:, 0] >= 25))):
            Z = X[k]; d = dict(n=len(Z), suma_li=round(float(Z[:, 4].mean()), 1))
            for i, m in enumerate(("li", *REGLAS)):
                for al in ((1.0,) if m == "li" else (.5, 1.0)):
                    mi = Z[:, 5] + al * (Z[:, 5 + i] - Z[:, 5]); pt = Z[:, 3] * mi / Z[:, 5]; d[m if m == "li" else f"{m} {al:g}"] = dict(mae_min=round(float(np.abs(mi - Z[:, 1]).mean()), 3), sesgo_min=round(float((mi - Z[:, 1]).mean()), 2), mae_pts=round(float(np.abs(pt - Z[:, 2]).mean()), 3), sesgo_pts=round(float((pt - Z[:, 2]).mean()), 2))
            o[n][g] = d
    json.dump(o, open(sal, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    for n, D in o.items():
        for g, d in D.items(): print("==", n, g, d["n"], "suma li", d["suma_li"]); [print(f"   {k:18}", v) for k, v in d.items() if isinstance(v, dict)]


if __name__ == "__main__":
    if sys.argv[1] == "resumen": i = sys.argv.index("--"); resumen(sys.argv[2], sys.argv[3:i], sys.argv[i + 1:])
    else: main(sys.argv[1], sys.argv[2], sys.argv[3], int(sys.argv[4]), int(sys.argv[5]))
