"""Laboratorio NRNM · Experimento 20 · ¿El consenso de casas predice mejor que Pinnacle sola?

Criterios fijados antes (lab/criterios_mercados.md): una variante sólo «gana» si mejora el log-loss de Pinnacle con
Benjamini-Hochberg q=0.10, mejora ≥ 0.5 % e IC 95 % bootstrap sin cruzar 0. Los pesos por calidad se eligen SÓLO con la
primera mitad de los partidos (cronológica) y se prueban en la segunda.

Datos: lo que la app guardó (tabla lines: Pinnacle + casas de Action Network) y los marcadores finales (predictions).
Se compara la MISMA línea y el MISMO momento: la última foto de cada casa en los 60 min antes del inicio (cierre), y para
totales sólo casas con la misma línea que Pinnacle. ML de NBA, NHL y NFL (2 vías) y totales de esas ligas.

Variantes: PIN · CONS (promedio sin margen de todas las casas, sin Pinnacle) · MED (mediana) · W (ponderado por la
calidad de cada casa en la primera mitad: 1/Brier) · FRESCO (sólo casas actualizadas ≤ 15 min antes del cierre) ·
SIN_ATIP (sin casas a más de 3 pp de la mediana) · PIN+CONS (promedio de Pinnacle y CONS).
Dependencia: se mide la correlación de las probabilidades de cada par de casas; las que van idénticas (> 0.995) cuentan como
una sola en CONS_IND (no se les da doble peso por compartir proveedor de precios).
"""
from __future__ import annotations

import json, math, os, sqlite3, sys
from collections import defaultdict

import numpy as np

sys.path.insert(0, os.path.dirname(__file__))
from futbol_mercados import boot  # noqa: E402

DB = os.environ.get("APUESTAS_DB", "/tmp/db/h.db")
OUT = os.path.join(os.path.dirname(__file__), "resultados", "consenso_casas.json")
LEAGUES = ("nba", "nhl", "nfl")
BOOKS_EXCL = {"an15", "an30"}       # consenso y apertura de Action Network no son casas


def imp(am):
    am = float(am); return (-am / (-am + 100)) if am < 0 else (100 / (am + 100))


def pval(d):
    se = d.std(ddof=1) / math.sqrt(len(d)); z = d.mean() / se if se else 0
    return 0.5 * math.erfc(-z / math.sqrt(2))


def load():
    c = sqlite3.connect(DB)
    games = {(lg, eid): (st, fh, fa) for lg, eid, st, fh, fa in c.execute(
        f"SELECT league, eid, start_ts, final_home, final_away FROM predictions WHERE status='GRADED' AND final_home IS NOT NULL AND league IN {LEAGUES}")}
    snap = defaultdict(dict)   # (lg, eid, market) -> book -> {side: (line, price, ts)}
    for lg, eid, ts, book, mk, side, line, price in c.execute(
            f"SELECT league, eid, ts, book, market, side, line, price FROM lines WHERE league IN {LEAGUES} AND market IN ('ml','total') AND price IS NOT NULL ORDER BY ts"):
        g = games.get((lg, eid))
        if not g or ts >= g[0] or ts < g[0] - 3600 or book in BOOKS_EXCL: continue
        snap[(lg, eid, mk)].setdefault(book, {})[side] = (line, price, ts)
    rows = []
    for (lg, eid, mk), books in snap.items():
        st, fh, fa = games[(lg, eid)]
        pin = books.get("pin")
        sides = ("home", "away") if mk == "ml" else ("over", "under")
        if not pin or not all(s in pin for s in sides): continue
        if mk == "total" and pin["over"][0] != pin["under"][0]: continue
        line = pin[sides[0]][0]
        if mk == "ml": y = 1 if fh > fa else 0 if fh < fa else None
        else: y = None if fh + fa == line else int(fh + fa > line)
        if y is None: continue
        def nv(b):
            a, d = imp(b[sides[0]][1]), imp(b[sides[1]][1]); return a / (a + d)
        others = {}
        for bk, b in books.items():
            if bk == "pin" or not all(s in b for s in sides): continue
            if mk == "total" and (b["over"][0] != line or b["under"][0] != line): continue
            others[bk] = (nv(b), max(b[s][2] for s in sides))
        if len(others) < 3: continue
        rows.append(dict(lg=lg, eid=eid, mk=mk, st=st, y=y, pin=nv(pin), others=others))
    rows.sort(key=lambda r: r["st"])
    return rows


def main():
    rows = load()
    n = len(rows); half = n // 2
    tr, te = rows[:half], rows[half:]
    # calidad por casa en la primera mitad
    acc = defaultdict(list)
    for r in tr:
        for bk, (p, _) in r["others"].items(): acc[bk].append((p - r["y"]) ** 2)
    w = {bk: 1 / np.mean(v) for bk, v in acc.items() if len(v) >= 30}
    # dependencia: correlación de probabilidades por par de casas (mismos partidos)
    books = sorted({bk for r in rows for bk in r["others"]})
    pairs, clusters = {}, {bk: bk for bk in books}
    for i, a in enumerate(books):
        for b in books[i + 1:]:
            xs = [(r["others"][a][0], r["others"][b][0]) for r in rows if a in r["others"] and b in r["others"]]
            if len(xs) >= 50:
                x = np.array(xs); cc = float(np.corrcoef(x[:, 0], x[:, 1])[0, 1]); same = float(np.mean(np.abs(x[:, 0] - x[:, 1]) < 0.002))
                pairs[f"{a}~{b}"] = dict(n=len(xs), corr=round(cc, 4), identicas_pct=round(same * 100, 1))
                if same > 0.9: clusters[b] = clusters[a]
    def variants(r):
        ps = {bk: p for bk, (p, _) in r["others"].items()}; v = np.array(list(ps.values()))
        med = float(np.median(v)); fresh_cut = max(t for _, t in r["others"].values()) - 900
        fr = [p for bk, (p, t) in r["others"].items() if t >= fresh_cut]
        sa = [p for p in v if abs(p - med) <= 0.03]
        ww = [(ps[bk], w[bk]) for bk in ps if bk in w]
        ind = defaultdict(list)
        for bk, p in ps.items(): ind[clusters.get(bk, bk)].append(p)
        cons = float(v.mean())
        return dict(PIN=r["pin"], CONS=cons, MED=med, W=(sum(p * q for p, q in ww) / sum(q for _, q in ww) if ww else cons),
                    FRESCO=float(np.mean(fr)) if fr else cons, SIN_ATIP=float(np.mean(sa)) if sa else cons,
                    CONS_IND=float(np.mean([np.mean(x) for x in ind.values()])), PIN_CONS=(r["pin"] + cons) / 2)
    V = [variants(r) for r in te]; y = np.array([r["y"] for r in te], float)
    def ll(p):
        p = np.clip(np.array(p), 1e-6, 1 - 1e-6); return -(y * np.log(p) + (1 - y) * np.log(1 - p))
    base = ll([v["PIN"] for v in V]); bri0 = (np.array([v["PIN"] for v in V]) - y) ** 2
    out = dict(n_total=n, n_prueba=len(te), por_mercado={m: sum(1 for r in te if r["mk"] == m) for m in ("ml", "total")},
               casas_por_partido=round(float(np.mean([len(r["others"]) for r in te])), 1), pesos_calidad={k: round(v, 2) for k, v in sorted(w.items())},
               dependencia=pairs, grupos_identicos={k: v for k, v in clusters.items() if k != v},
               PIN=dict(logloss=round(float(base.mean()), 5), brier=round(float(bri0.mean()), 5)), variantes={})
    tests = []
    for k in ("CONS", "MED", "W", "FRESCO", "SIN_ATIP", "CONS_IND", "PIN_CONS"):
        p = np.array([v[k] for v in V]); l = ll(p); d = l - base; lo, hi = boot(d); br = (p - y) ** 2
        # calibración: predicho vs real en 5 grupos
        q = np.quantile(p, [0, .2, .4, .6, .8, 1]); cal = []
        for a, b in zip(q[:-1], q[1:]):
            m = (p >= a) & (p <= b)
            if m.sum(): cal.append(dict(pred=round(float(p[m].mean()) * 100, 1), real=round(float(y[m].mean()) * 100, 1), n=int(m.sum())))
        out["variantes"][k] = dict(logloss=round(float(l.mean()), 5), brier=round(float(br.mean()), 5), mejora_vs_pin_pct=round(float(-d.mean() / base.mean() * 100), 3),
                                   ic95=[round(lo, 6), round(hi, 6)], calibracion=cal)
        tests.append((k, pval(d)))
    t = sorted(tests, key=lambda x: x[1]); kmax = 0
    for i, (k, p) in enumerate(t, 1):
        if p <= 0.10 * i / len(t): kmax = i
    ok = {k for k, _ in t[:kmax]}
    for k, o in out["variantes"].items():
        o["bh_pasa"] = k in ok; o["supera_a_pinnacle"] = bool(k in ok and o["mejora_vs_pin_pct"] >= 0.5 and o["ic95"][1] < 0)
    json.dump(out, open(OUT, "w"), ensure_ascii=False, indent=1)
    print(json.dumps({k: out[k] for k in ("n_total", "n_prueba", "por_mercado", "casas_por_partido", "PIN")}, ensure_ascii=False))
    for k, o in out["variantes"].items(): print(k, o["logloss"], o["brier"], o["mejora_vs_pin_pct"], o["ic95"], o["supera_a_pinnacle"])
    print("grupos idénticos:", out["grupos_identicos"])


if __name__ == "__main__":
    main()
