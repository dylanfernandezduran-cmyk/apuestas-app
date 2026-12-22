"""Laboratorio NRNM · Experimento 22 · ¿Comparar precios contra Pinnacle gana a largo plazo? (validación histórica grande)

El récord real de NRNM (comparación de precios) tiene muestra chica. football-data.co.uk publica, para cada partido de 5 ligas
desde 2014-15, el cierre de Pinnacle, el cierre de Bet365 y el MEJOR precio de cierre del mercado (Max) — y lo mismo en apertura.
Eso permite medir, con decenas de miles de apuestas, la estrategia de NRNM: apostar donde una casa paga más que el precio justo
de Pinnacle (sin margen). También: calibración de Pinnacle por rango de momio (¿hay sesgo favorito-sorpresa?) y la pregunta del
usuario: ¿qué pasa con momios de 1.60 o más?

Criterios: cada (estrategia × rango de momio) es una prueba de «ROI > 0»; todas juntas por Benjamini-Hochberg (q=0.10).
Se reporta IC 95 % bootstrap del ROI. Advertencias: el «mejor precio» (Max) puede incluir casas con límites bajos o precios
no apostables un momento; Bet365 es una casa real y apostable (aunque limita a ganadores).
"""
from __future__ import annotations

import csv, io, json, math, os

import numpy as np

DATA = os.environ.get("FD_DIR", "/tmp/fd")
OUT = os.path.join(os.path.dirname(__file__), "resultados", "precio_historico.json")
LGS = ("E0", "SP1", "I1", "D1", "F1")
SEAS = ("1415", "1516", "2122", "2223", "2324", "2425", "2526", "2627")
BANDS = ((1.0, 1.6, "< 1.60"), (1.6, 2.2, "1.60-2.19"), (2.2, 3.0, "2.20-2.99"), (3.0, 5.0, "3.00-4.99"), (5.0, 1e9, "≥ 5.00"))


def f(r, k):
    try:
        v = float(r.get(k) or "")
        return v if v > 1.0 else None
    except ValueError:
        return None


def load():
    out = []
    for s in SEAS:
        for lg in LGS:
            p = os.path.join(DATA, f"{lg}_{s}.csv")
            if not os.path.exists(p): continue
            for r in csv.DictReader(io.StringIO(open(p, encoding="utf-8-sig", errors="ignore").read())):
                try: hg, ag = int(r["FTHG"]), int(r["FTAG"])
                except (KeyError, ValueError): continue
                y = {"H": hg > ag, "D": hg == ag, "A": hg < ag}
                out.append(dict(s=s, lg=lg, y=y, tot=hg + ag,
                                pc=[f(r, k) for k in ("PSCH", "PSCD", "PSCA")], po=[f(r, k) for k in ("PSH", "PSD", "PSA")],
                                mc=[f(r, k) for k in ("MaxCH", "MaxCD", "MaxCA")], mo=[f(r, k) for k in ("MaxH", "MaxD", "MaxA")],
                                bc=[f(r, k) for k in ("B365CH", "B365CD", "B365CA")],
                                ouc=[f(r, "PC>2.5"), f(r, "PC<2.5")], oum=[f(r, "MaxC>2.5"), f(r, "MaxC<2.5")], oub=[f(r, "B365C>2.5"), f(r, "B365C<2.5")]))
    return out


def nv(odds):
    if not odds or any(o is None for o in odds): return None
    s = sum(1 / o for o in odds); return [1 / o / s for o in odds]


def boot_mean(x, n=2000, seed=3):
    x = np.asarray(x, float)
    if len(x) < 2: return None, None
    rng = np.random.default_rng(seed); m = rng.choice(x, (n, len(x))).mean(1)
    return float(np.percentile(m, 2.5)), float(np.percentile(m, 97.5))


def pval_pos(x):
    x = np.asarray(x, float); se = x.std(ddof=1) / math.sqrt(len(x)); z = x.mean() / se if se else 0
    return 0.5 * math.erfc(z / math.sqrt(2))


def band(o):
    return next(lab for a, b, lab in BANDS if a <= o < b)


def strategy(rows, fair_key, price_key, thr, market="1x2"):
    bets = []
    for r in rows:
        if market == "1x2":
            p = nv(r[fair_key]); pr = r[price_key]; ys = [r["y"]["H"], r["y"]["D"], r["y"]["A"]]
        else:
            p = nv(r["ouc"]); pr = r[price_key]; ys = [r["tot"] > 2.5, r["tot"] < 2.5]
        if p is None or not pr or any(x is None for x in pr): continue
        for pi, o, y in zip(p, pr, ys):
            ev = pi * o - 1
            if ev >= thr and ev < 0.25:            # > 25 % = precio roto
                bets.append(dict(o=o, u=(o - 1) if y else -1.0, ev=ev, s=r["s"]))
    return bets


def summarize(bets):
    if len(bets) < 30: return dict(n=len(bets))
    u = [b["u"] for b in bets]; lo, hi = boot_mean(u)
    return dict(n=len(bets), roi=round(float(np.mean(u)) * 100, 2), ic95=[round(lo * 100, 2), round(hi * 100, 2)],
                ev_medio=round(float(np.mean([b["ev"] for b in bets])) * 100, 2), momio_medio=round(float(np.mean([b["o"] for b in bets])), 2),
                acierto=round(float(np.mean([b["u"] > 0 for b in bets])) * 100, 1), p=pval_pos(u))


def calibration(rows):
    """Pinnacle cierre sin margen: predicho vs real por rango de momio justo (sesgo favorito-sorpresa)."""
    acc = {lab: [[], []] for _, _, lab in BANDS}
    for r in rows:
        p = nv(r["pc"])
        if not p: continue
        for pi, y in zip(p, [r["y"]["H"], r["y"]["D"], r["y"]["A"]]):
            acc[band(1 / pi)][0].append(pi); acc[band(1 / pi)][1].append(float(y))
    out = {}
    for lab, (p, y) in acc.items():
        if len(p) < 50: continue
        d = np.array(y) - np.array(p); lo, hi = boot_mean(d)
        out[lab] = dict(n=len(p), pred=round(float(np.mean(p)) * 100, 2), real=round(float(np.mean(y)) * 100, 2),
                        diff_pp=round(float(d.mean()) * 100, 2), ic95_pp=[round(lo * 100, 2), round(hi * 100, 2)])
    return out


def main():
    rows = load()
    res = dict(n_partidos=len(rows), temporadas=sorted({r["s"] for r in rows}), calibracion_pinnacle_cierre=calibration(rows), estrategias={})
    tests = []
    specs = [("Mejor precio de cierre (Max) vs Pinnacle cierre", "pc", "mc", "1x2"), ("Bet365 cierre vs Pinnacle cierre", "pc", "bc", "1x2"),
             ("Mejor precio de apertura (Max) vs Pinnacle apertura", "po", "mo", "1x2"),
             ("Más/Menos 2.5: mejor precio de cierre vs Pinnacle", None, "oum", "ou"), ("Más/Menos 2.5: Bet365 cierre vs Pinnacle", None, "oub", "ou")]
    for name, fk, pk, mk in specs:
        for thr in (0.0, 0.02, 0.04):
            bets = strategy(rows, fk, pk, thr, mk)
            key = f"{name} · EV ≥ {int(thr * 100)} %"
            o = dict(total=summarize(bets), por_momio={})
            for _, _, lab in BANDS:
                s = summarize([b for b in bets if band(b["o"]) == lab]); o["por_momio"][lab] = s
                if s.get("p") is not None: tests.append((key, lab, s["p"]))
            s16 = summarize([b for b in bets if b["o"] >= 1.6]); o["momio_1_60_o_mas"] = s16
            if s16.get("p") is not None: tests.append((key, "≥ 1.60", s16["p"]))
            if o["total"].get("p") is not None: tests.append((key, "total", o["total"]["p"]))
            res["estrategias"][key] = o
    t = sorted(tests, key=lambda x: x[2]); kmax = 0
    for i, (_, _, p) in enumerate(t, 1):
        if p <= 0.10 * i / len(t): kmax = i
    ok = {(a, b) for a, b, _ in t[:kmax]}
    for key, o in res["estrategias"].items():
        for lab, s in [("total", o["total"]), ("≥ 1.60", o["momio_1_60_o_mas"])] + list(o["por_momio"].items()):
            if "p" in s:
                s["bh_pasa"] = (key, lab) in ok; s["rentable_demostrado"] = bool(s["bh_pasa"] and s["ic95"][0] > 0); s["p"] = round(s["p"], 5)
    res["pruebas"] = len(tests)
    json.dump(res, open(OUT, "w"), ensure_ascii=False, indent=1)
    print("partidos", len(rows))
    for k, v in res["calibracion_pinnacle_cierre"].items(): print("cal", k, v)
    for k, o in res["estrategias"].items():
        print(k, "| total", {x: o["total"].get(x) for x in ("n", "roi", "ic95", "bh_pasa")}, "| ≥1.60", {x: o["momio_1_60_o_mas"].get(x) for x in ("n", "roi", "ic95", "rentable_demostrado")})


if __name__ == "__main__":
    main()
