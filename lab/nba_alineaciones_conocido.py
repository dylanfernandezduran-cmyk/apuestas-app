"""Comprobación de robustez de li-v1 (experimento 29): ¿se sostiene la mejora si sólo se usan las bajas PUBLICADAS 60 minutos antes del partido?
La prueba principal supone que toda ausencia se conocía antes del inicio. Aquí se reconstruye lo que decía el reporte oficial de lesiones de la NBA
(archivo por hora de SportsDataverse, release nba_stats_injury_report) y se vuelve a calcular con el motor de producción, sin reajustar nada.
  real       ausencias que de verdad ocurrieron (la prueba principal)
  conocido   fuera en el partido previo, corregido con el último reporte oficial ≥ 60 min antes: Out/Doubtful = fuera; Questionable/Probable/Available = juega
No elige ni cambia el modelo: sólo mide cuánto se pierde por no saberlo todo.
Uso: python lab/nba_alineaciones_conocido.py <carpeta sdv> <injury_report_2027.parquet> <parte> <partes>"""
import json, os, re, sys, unicodedata
AQUI = os.path.dirname(os.path.abspath(__file__)); sys.path[:0] = [AQUI, os.path.dirname(AQUI)]
import numpy as np, pandas as pd
from scipy.special import gammaln
from server import alineacion as A
D, REP, K, N = sys.argv[1], sys.argv[2], int(sys.argv[3]), int(sys.argv[4]); MARGEN = 3600


def nom(s):
    s = unicodedata.normalize("NFKD", str(s)).encode("ascii", "ignore").decode().lower(); s = " ".join(reversed(s.split(","))) if "," in s else s
    return " ".join(w for w in re.sub(r"[^a-z ]", " ", s.replace("'", "").replace(".", "")).split() if w not in ("jr", "sr", "ii", "iii", "iv", "v"))


def ll(y, mu, r): return gammaln(y + r) - gammaln(r) - gammaln(y + 1) + r * np.log(r / (r + mu)) + y * np.log(mu / (r + mu))


def main():
    H = A.Historia(A._semilla()); R = pd.read_parquet(REP); R["ts"] = R.report_datetime.dt.tz_localize("America/New_York", ambiguous=True, nonexistent="shift_forward").map(lambda t: int(t.timestamp()))
    eq = {"golden state warriors": "9", "new orleans pelicans": "3", "new york knicks": "18", "san antonio spurs": "24", "utah jazz": "26", "washington wizards": "27", "phoenix suns": "21", "brooklyn nets": "17", "charlotte hornets": "30", "la clippers": "12", "los angeles clippers": "12", "los angeles lakers": "13",
          "atlanta hawks": "1", "boston celtics": "2", "chicago bulls": "4", "cleveland cavaliers": "5", "dallas mavericks": "6", "denver nuggets": "7", "detroit pistons": "8", "houston rockets": "10", "indiana pacers": "11", "miami heat": "14", "milwaukee bucks": "15", "minnesota timberwolves": "16", "orlando magic": "19",
          "philadelphia 76ers": "20", "portland trail blazers": "22", "sacramento kings": "23", "oklahoma city thunder": "25", "toronto raptors": "28", "memphis grizzlies": "29"}
    R["t"] = R.team.str.lower().map(eq); assert R.t.notna().mean() > .99, R[R.t.isna()].team.unique(); R["n"] = R.report_player_name.map(nom); por = {k: g for k, g in R.groupby(["t", R.game_date.astype(str).str[:10]])}
    ids = {}
    for p, n in H.nombre.items(): ids.setdefault(nom(n), []).append(p)
    C = A.coef(); jue = sorted((g[0], t, g[1], g[3], g[4]) for t, L in H.eq.items() for g in L if g[0] >= 1790000000); F, cu = [], dict(real=0, vistas=0, falsas=0, sin_reporte=0, juegos=0)
    for ts, t, e, opp, loc in jue[K::N]:
        prev = [g for g in H.eq[t] if g[0] < ts]
        if not prev: continue
        cu["juegos"] += 1; pool = {p for (q, p) in H.pos if q == t}; real = {p for p in pool if H.estado(t, e, p) == "fuera"}; ant = {p for p in pool if H.estado(t, prev[-1][1], p) == "fuera"}
        dia = pd.Timestamp(ts, unit="s", tz="UTC").tz_convert("America/New_York").strftime("%Y-%m-%d"); g = por.get((t, dia)); g = g[g.ts <= ts - MARGEN] if g is not None else None; con = set(ant)
        if g is not None and len(g):
            u = g[g.ts == g.ts.max()]; st = {}
            for n, s in zip(u.n, u.current_status):
                for p in ids.get(n, []):
                    if p in pool or H.equipo_de(p) == t: st[p] = s
            con |= {p for p, s in st.items() if s in ("Out", "Doubtful")}; con -= {p for p, s in st.items() if s in ("Questionable", "Probable", "Available")}
            con -= {p for p in ant if p not in st and any(H.estado(t, q[1], p) != "fuera" for q in prev[-4:-1])}          # faltó hace poco y ya no está en el reporte
        else: cu["sin_reporte"] += 1
        rot = lambda S: {p for p in S if (H.papel(p, ts) or {"min": 0})["min"] >= 12 and any(q["team"] == t for q in H.previos(p, ts)[-10:])}
        a, b = rot(real - ant), rot(con - ant); cu["real"] += len(a); cu["vistas"] += len(a & b); cu["falsas"] += len(b - a)
        for p, b0 in H.box[(t, e)].items():
            if b0["min"] <= 0: continue
            x = A.variables(H, p, t, opp, ts, loc, real - {p}); 
            if not x or x["mu_min"] < A.MIN_ESP: continue
            q, z = A.proyectar(x), A.proyectar(A.variables(H, p, t, opp, ts, loc, con - {p})); F.append((e, *[v for s in A.STATS for v in (b0[s] if s in b0 else b0["pts"] + b0["reb"] + b0["ast"], q["stats"][s]["base"], q["stats"][s]["r_base"], q["stats"][s]["mu"], q["stats"][s]["r"], z["stats"][s]["mu"], z["stats"][s]["r"])], b0["min"], q["min_base"], q["minutos"], z["minutos"]))
    np.save(os.path.join(D, "out", f"conocido_{K}.npy"), np.array([[float(v) for v in f] for f in F])); json.dump(cu, open(os.path.join(D, "out", f"conocido_{K}.json"), "w")); print(K, len(F), cu)


def junta():
    """Dos poblaciones: la de la prueba principal (jugó 6 minutos o más ese día) y todas las apariciones, incluidas las que terminaron en segundos o minutos."""
    T = np.vstack([np.load(os.path.join(D, "out", f"conocido_{k}.npy")) for k in range(N)]); cu = [json.load(open(os.path.join(D, "out", f"conocido_{k}.json"))) for k in range(N)]; cu = {k: sum(c[k] for c in cu) for k in cu[0]}
    out = dict(margen_min=MARGEN // 60, bajas_nuevas=dict(cu, pct_vistas=round(100 * cu["vistas"] / cu["real"], 1)))
    for nombre, Z in (("jugo_6_o_mas", T[T[:, -4] >= 6]), ("todas", T)):
        _, g = np.unique(Z[:, 0], return_inverse=True); G = g.max() + 1; W = np.random.default_rng(28).multinomial(G, np.full(G, 1 / G), 2000); o = out[nombre] = dict(n=len(Z), stats={})
        for i, s in enumerate(A.STATS):
            y, m0, r0, m1, r1, m2, r2 = Z[:, 1 + 7 * i:8 + 7 * i].T; b, a, c = ll(y, m0, r0), ll(y, m1, r1), ll(y, m2, r2)
            f = lambda d: [round(float(v), 2) for v in (100 * d.sum() / -b.sum(), *np.percentile(100 * (W @ np.bincount(g, d, G)) / (W @ np.bincount(g, -b, G)), [2.5, 97.5]))]; o["stats"][s] = dict(real=f(a - b), conocido=f(c - b))
        m = Z[:, -4:]; o["mae_min"] = {k: round(float(abs(m[:, 0] - m[:, q]).mean()), 3) for k, q in (("base", 1), ("real", 2), ("conocido", 3))}; print(nombre, o["n"], o["mae_min"]); [print("  ", s, v) for s, v in o["stats"].items()]
    json.dump(out, open(os.path.join(AQUI, "resultados", "nba_alineaciones_conocido.json"), "w"), indent=1)


if __name__ == "__main__": junta() if K < 0 else main()
