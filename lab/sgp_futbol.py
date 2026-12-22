"""Laboratorio NRNM · Experimento 19 · Probabilidades conjuntas del mismo partido (SGP) en fútbol.

Pregunta: para combinar dos mercados del MISMO partido, ¿la matriz de marcadores (Dixon-Coles ajustada al 1X2 de cierre de
Pinnacle) da mejores probabilidades conjuntas que multiplicar las probabilidades individuales?

Criterios (fijados antes, como en lab/criterios_mercados.md): Benjamini-Hochberg q=0.10, mejora ≥ 0.5 % en log-loss e IC 95 %
bootstrap sin cruzar 0, en temporadas de prueba (2024-25 en adelante). Datos: football-data.co.uk, cierre de Pinnacle
(1X2 y Más/Menos 2.5), 5 ligas.

Para cada partido y cada combinación:
  IND  producto de las probabilidades sin margen de Pinnacle (lo que hace quien «multiplica» las patas)
  MAT  probabilidad conjunta exacta de la matriz (captura la correlación: p. ej. gana el local y hay más de 2.5 goles)
  MAT-IND  producto de las marginales de la MISMA matriz (aísla el efecto de la correlación)
"""
from __future__ import annotations

import json, math, os, sys

import numpy as np

sys.path.insert(0, os.path.dirname(__file__))
from futbol_mercados import load, boot, mat_dc  # noqa: E402

OUT = os.path.join(os.path.dirname(__file__), "resultados", "sgp_futbol.json")
TEST = {"2425", "2526", "2627"}
RHO = -0.05
G = 11
I, J = np.meshgrid(np.arange(G), np.arange(G), indexing="ij")


def devig(ps):
    s = sum(1 / x for x in ps); return [1 / x / s for x in ps]


def fit(ph, pa, tot=2.6):
    x = np.log([tot * 0.55, tot * 0.45])
    for _ in range(60):
        def f(v):
            M = mat_dc(math.exp(v[0]), math.exp(v[1]), RHO); return np.array([M[I > J].sum() - ph, M[I < J].sum() - pa])
        r = f(x)
        if np.abs(r).max() < 1e-8: break
        Jm = np.zeros((2, 2))
        for k in range(2):
            e = np.zeros(2); e[k] = 1e-5; Jm[:, k] = (f(x + e) - r) / 1e-5
        try: x = x - np.linalg.solve(Jm, r)
        except np.linalg.LinAlgError: return None
        x = np.clip(x, math.log(0.05), math.log(6))
    return mat_dc(math.exp(x[0]), math.exp(x[1]), RHO)


EV = {  # nombre -> (máscara de la matriz, función del resultado real, marginales (1X2 idx o None, over? True/False/None, btts? None))
    "local y más de 2.5": (lambda: (I > J) & (I + J > 2), lambda h, a: h > a and h + a > 2, ("h", "o")),
    "local y menos de 2.5": (lambda: (I > J) & (I + J < 3), lambda h, a: h > a and h + a < 3, ("h", "u")),
    "empate y menos de 2.5": (lambda: (I == J) & (I + J < 3), lambda h, a: h == a and h + a < 3, ("d", "u")),
    "visitante y más de 2.5": (lambda: (I < J) & (I + J > 2), lambda h, a: h < a and h + a > 2, ("a", "o")),
    "ambos anotan y más de 2.5": (lambda: (I > 0) & (J > 0) & (I + J > 2), lambda h, a: h > 0 and a > 0 and h + a > 2, ("btts", "o")),
    "local y ambos anotan": (lambda: (I > J) & (I > 0) & (J > 0), lambda h, a: h > a and a > 0, ("h", "btts")),
}


def pval(d):
    se = d.std(ddof=1) / math.sqrt(len(d)); z = d.mean() / se if se else 0
    return 0.5 * math.erfc(-z / math.sqrt(2))


def main():
    rows = [r for r in load() if r["season"] in TEST and all(r["c1"]) and all(r["cou"])]
    acc = {k: {"y": [], "ind": [], "mat": [], "matind": []} for k in EV}
    for r in rows:
        ph, pd_, pa = devig(r["c1"]); po, pu = devig(r["cou"])
        M = fit(ph, pa)
        if M is None: continue
        mg = dict(h=ph, d=pd_, a=pa, o=po, u=pu)
        mm = dict(h=M[I > J].sum(), d=M[I == J].sum(), a=M[I < J].sum(), o=M[I + J > 2].sum(), u=M[I + J < 3].sum(),
                  btts=M[(I > 0) & (J > 0)].sum())
        for k, (mask, real, legs) in EV.items():
            a_, b_ = legs
            # «multiplicar las patas» con lo que publica Pinnacle; ambos anotan no está en football-data: se toma de la matriz
            pi = (mg.get(a_, mm.get(a_))) * (mg.get(b_, mm.get(b_)))
            acc[k]["y"].append(int(real(r["hg"], r["ag"])))
            acc[k]["ind"].append(pi); acc[k]["mat"].append(float(M[mask()].sum())); acc[k]["matind"].append(float(mm[a_] * mm[b_]))
    out, tests = dict(n_partidos=len(rows), combinaciones={}), []
    for k, v in acc.items():
        y = np.array(v["y"], float)
        def ll(p):
            p = np.clip(np.array(p), 1e-6, 1 - 1e-6); return -(y * np.log(p) + (1 - y) * np.log(1 - p))
        b, m, mi = ll(v["ind"]), ll(v["mat"]), ll(v["matind"])
        d = m - b; lo, hi = boot(d)
        o = dict(n=len(y), real=round(float(y.mean()) * 100, 2), pred_producto=round(float(np.mean(v["ind"])) * 100, 2),
                 pred_matriz=round(float(np.mean(v["mat"])) * 100, 2), logloss_producto=round(float(b.mean()), 5), logloss_matriz=round(float(m.mean()), 5),
                 logloss_producto_misma_matriz=round(float(mi.mean()), 5), mejora_pct=round(float(-d.mean() / b.mean() * 100), 2), ic95=[round(lo, 6), round(hi, 6)])
        tests.append((k, pval(d))); out["combinaciones"][k] = o
    t = sorted(tests, key=lambda x: x[1]); m_ = len(t); kmax = 0
    for i, (k, p) in enumerate(t, 1):
        if p <= 0.10 * i / m_: kmax = i
    ok = {k for k, _ in t[:kmax]}
    for k, o in out["combinaciones"].items():
        o["bh_pasa"] = k in ok; o["acepta"] = bool(k in ok and o["mejora_pct"] >= 0.5 and o["ic95"][1] < 0)
    json.dump(out, open(OUT, "w"), ensure_ascii=False, indent=1)
    print(json.dumps(out, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
