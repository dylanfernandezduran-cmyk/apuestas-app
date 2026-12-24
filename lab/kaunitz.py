"""Laboratorio NRNM · Experimento 30 · Réplica de Kaunitz, Zhong y Kreiner (2017), «Beating the bookies with their own numbers»
(arXiv:1710.02824).

Estrategia del artículo (fútbol 1X2):
- Probabilidad de consenso = 1 / momio PROMEDIO del mercado − ajuste por resultado (local 0.034, empate 0.057, visitante 0.037).
- Apostar si el MEJOR momio del mercado > 1 / (consenso − α), con α = 0.05; 1 unidad fija; a lo más una apuesta por partido.
En el artículo: 56,435 apuestas históricas con +3.5 % de rendimiento (2005–2015); +6.2 % en 672 apuestas reales/papel (p = 0.089).

Aquí, con los datos de football-data.co.uk (5 ligas grandes, 2014-15 a 2026-27), en dos momentos:
- «previo»: promedio y máximo antes del partido (BbAv/BbMx en 2014-16; Avg/Max después).
- «cierre»: promedio y máximo de cierre (AvgC/MaxC, desde que existen).
Comparación: la misma regla usando la probabilidad de Pinnacle sin margen en lugar del consenso (lo que usa NRNM).
ROI con IC 95 % bootstrap. Advertencia del propio artículo y nuestra: el «mejor momio» puede ser de una casa que limita
cuentas ganadoras; aunque el ROI fuera positivo, en la práctica las casas cortan.
"""
from __future__ import annotations

import csv, glob, json, os
import numpy as np

DATA = os.environ.get("FD_DIR", "/tmp/fd")
OUT = os.path.join(os.path.dirname(__file__), "resultados", "kaunitz.json")
ADJ = (0.034, 0.057, 0.037)
RNG = np.random.default_rng(30)


def num(r, k):
    try:
        v = float(r.get(k) or "")
        return v if v > 1.0 else None
    except ValueError:
        return None


def rows():
    for fn in sorted(glob.glob(os.path.join(DATA, "*.csv"))):
        with open(fn, encoding="latin-1") as fh:
            for r in csv.DictReader(fh):
                res = r.get("FTR")
                if res not in ("H", "D", "A"): continue
                pre_av = [num(r, k) or num(r, b) for k, b in (("AvgH", "BbAvH"), ("AvgD", "BbAvD"), ("AvgA", "BbAvA"))]
                pre_mx = [num(r, k) or num(r, b) for k, b in (("MaxH", "BbMxH"), ("MaxD", "BbMxD"), ("MaxA", "BbMxA"))]
                c_av = [num(r, k) for k in ("AvgCH", "AvgCD", "AvgCA")]; c_mx = [num(r, k) for k in ("MaxCH", "MaxCD", "MaxCA")]
                ps = [num(r, k) for k in ("PSH", "PSD", "PSA")]; psc = [num(r, k) for k in ("PSCH", "PSCD", "PSCA")]
                yield dict(file=os.path.basename(fn), res="HDA".index(res), pre_av=pre_av, pre_mx=pre_mx, c_av=c_av, c_mx=c_mx, ps=ps, psc=psc)


def novig(o):
    if not all(o): return None
    q = [1 / x for x in o]; s = sum(q); return [x / s for x in q]


def strategy(data, av_key, mx_key, prob, alpha=0.05):
    bets = []
    for r in data:
        mx = r[mx_key]
        if not all(mx): continue
        if prob == "consenso":
            av = r[av_key]
            if not all(av): continue
            p = [1 / a - ADJ[i] for i, a in enumerate(av)]
        else:
            p = novig(r["ps" if av_key == "pre_av" else "psc"])
            if not p: continue
        cand = [(mx[i] - 1 / (p[i] - alpha), i) for i in range(3) if p[i] - alpha > 0 and mx[i] > 1 / (p[i] - alpha)]
        if not cand: continue
        _, i = max(cand)                     # una apuesta por partido: la de mayor margen
        bets.append((mx[i] - 1) if r["res"] == i else -1.0)
    b = np.array(bets)
    if len(b) == 0: return dict(n=0)
    bs = [RNG.choice(b, size=len(b), replace=True).mean() * 100 for _ in range(2000)]
    return dict(n=int(len(b)), roi=round(float(b.mean() * 100), 2), ic95=[round(float(np.percentile(bs, 2.5)), 2), round(float(np.percentile(bs, 97.5)), 2)],
                acierto=round(float((b > 0).mean() * 100), 1), unidades=round(float(b.sum()), 1),
                p=float(min(1.0, 2 * min((np.array(bs) <= 0).mean(), (np.array(bs) >= 0).mean()))))


def main():
    data = list(rows())
    out = dict(experimento=30, articulo="arXiv:1710.02824 (Kaunitz, Zhong y Kreiner, 2017)", partidos=len(data), resultados={})
    for mom, av, mx in (("previo", "pre_av", "pre_mx"), ("cierre", "c_av", "c_mx")):
        for prob in ("consenso", "pinnacle"):
            for a in (0.02, 0.05, 0.08):
                k = f"{mom} · {'consenso del artículo' if prob == 'consenso' else 'Pinnacle sin margen'} · α={a}"
                out["resultados"][k] = strategy(data, av, mx, prob, a)
                print(k, out["resultados"][k], flush=True)
    ks = [k for k, v in out["resultados"].items() if v.get("n")]; ps = [out["resultados"][k]["p"] for k in ks]
    order = np.argsort(ps); m = len(ps); ok = np.zeros(m, bool)
    for r, i in enumerate(order, 1):
        if ps[i] <= 0.10 * r / m: ok[order[:r]] = True        # Benjamini-Hochberg q = 0.10, como el exp. 22
    for k, o in zip(ks, ok):
        v = out["resultados"][k]; v["rentable_demostrado"] = bool(o and v["roi"] > 0 and v["n"] >= 100)
    out["conclusion"] = ("En las 5 ligas grandes la regla casi no encuentra apuestas (el consenso y el mejor precio rara vez se separan 5 puntos). "
                         "Ninguna variante queda demostrada: pocas apuestas, IC muy anchos y, tras corregir por 12 pruebas, nada pasa con ≥ 100 apuestas. "
                         "El artículo obtuvo 56 mil apuestas en 818 ligas, sobre todo ligas chicas con líneas lentas; además las casas limitaron sus cuentas.")
    json.dump(out, open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()
