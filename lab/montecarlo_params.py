"""Parámetros del motor Monte Carlo (server/montecarlo.py), medidos con datos reales — nada se fija a mano.

NFL: nfldata games.csv (2023-2026, líneas de cierre) + cuartos de ESPN (lab/nfl_mercados.py).
NBA: líneas de cierre de Pinnacle guardadas por la app (tabla lines) + cuartos de ESPN (lab/nba_equipos.py).
Para cada liga: desviación del total real respecto al total de cierre, del margen real respecto al hándicap de cierre, la
correlación entre ambos errores, el reparto medio de puntos por cuarto y la desviación de cada periodo respecto a su parte del total.
Fútbol: ρ de Dixon-Coles del experimento 9 (lab/resultados/futbol_mercados.json).
"""
from __future__ import annotations

import json, os, sqlite3

import numpy as np
import pandas as pd

OUT = os.path.join(os.path.dirname(__file__), "resultados", "montecarlo_params.json")


def periods(df, tot_line, margin_line):
    """df con columnas q1..q4 de local y visitante (hq1.., aq1..) y líneas."""
    T = df[[f"hq{i}" for i in range(1, 5)]].values + df[[f"aq{i}" for i in range(1, 5)]].values
    tot = T.sum(1); share = T.sum(0) / T.sum()
    out = dict(reparto=[round(float(x), 4) for x in share])
    for name, idx in (("q1", [0]), ("q2", [1]), ("q3", [2]), ("q4", [3]), ("h1", [0, 1]), ("h2", [2, 3])):
        s = share[idx].sum(); y = T[:, idx].sum(1)
        out[f"sd_{name}_total"] = round(float(np.std(y - s * tot_line)), 3)
        M = df[[f"hq{i+1}" for i in idx]].values.sum(1) - df[[f"aq{i+1}" for i in idx]].values.sum(1)
        out[f"sd_{name}_margen"] = round(float(np.std(M - s * margin_line)), 3)
    return out


def nfl():
    g = pd.read_csv("/tmp/nfl/games.csv"); g = g[(g.season >= 2023) & g.home_score.notna() & g.total_line.notna()].copy()
    tot = g.home_score + g.away_score; mar = g.home_score - g.away_score
    et = tot - g.total_line; em = mar - g.spread_line
    q = pd.read_csv("/tmp/nfl/quarters.csv", dtype={"espn": str})
    g["espn"] = g.espn.astype("Int64").astype(str)
    h = q[q.home == 1].rename(columns={f"q{i}": f"hq{i}" for i in range(1, 5)}); a = q[q.home == 0].rename(columns={f"q{i}": f"aq{i}" for i in range(1, 5)})
    m = g.merge(h[["espn"] + [f"hq{i}" for i in range(1, 5)]], on="espn").merge(a[["espn"] + [f"aq{i}" for i in range(1, 5)]], on="espn")
    return dict(n=int(len(g)), sd_total=round(float(et.std()), 3), sd_margen=round(float(em.std()), 3), corr=round(float(np.corrcoef(et, em)[0, 1]), 3),
                periodos=periods(m, m.total_line.values, m.spread_line.values), n_periodos=int(len(m)))


def nba():
    c = sqlite3.connect(os.environ.get("APUESTAS_DB", "/tmp/st/h4.db"))
    st = dict(c.execute("SELECT eid, start_ts FROM predictions WHERE league='nba'").fetchall())
    L = {}
    for eid, ts, mk, side, line in c.execute("SELECT eid, ts, market, side, line FROM lines WHERE league='nba' AND book='pin' AND market IN ('spread','total') ORDER BY ts"):
        if st.get(eid) and ts < st[eid]: L[(eid, mk, side)] = line
    q = pd.read_csv("/tmp/nba/quarters.csv", dtype={"eid": str})
    rows = []
    for eid in {k[0] for k in L}:
        tl, sl = L.get((eid, "total", "over")), L.get((eid, "spread", "home"))
        hq = q[(q.eid == eid) & (q.home == 1)]; aq = q[(q.eid == eid) & (q.home == 0)]
        if tl is None or sl is None or hq.empty or aq.empty: continue
        h, a = hq.iloc[0], aq.iloc[0]
        rows.append(dict(total_line=tl, spread_line=-sl, **{f"hq{i}": h[f"q{i}"] for i in range(1, 5)}, **{f"aq{i}": a[f"q{i}"] for i in range(1, 5)},
                         tot=h.pts + a.pts, mar=h.pts - a.pts))
    d = pd.DataFrame(rows)
    et = d.tot - d.total_line; em = d.mar - d.spread_line
    return dict(n=int(len(d)), sd_total=round(float(et.std()), 3), sd_margen=round(float(em.std()), 3), corr=round(float(np.corrcoef(et, em)[0, 1]), 3),
                periodos=periods(d, d.total_line.values, d.spread_line.values), n_periodos=int(len(d)))


if __name__ == "__main__":
    fm = json.load(open(os.path.join(os.path.dirname(__file__), "resultados", "futbol_mercados.json")))
    prev = json.load(open(OUT)) if os.path.isfile(OUT) else {}
    R = dict(nfl=(nfl() if os.path.isfile("/tmp/nfl/games.csv") else prev.get("nfl")), nba=nba(), futbol=dict(rho=fm["hiperparametros"]["rho"]),
             nota="Hándicap: margen local − visitante; línea en convención «local −x» = favorito local por x.")
    json.dump(R, open(OUT, "w"), ensure_ascii=False, indent=1)
    print(json.dumps(R, ensure_ascii=False, indent=1))
