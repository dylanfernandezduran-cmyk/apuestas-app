"""Laboratorio NRNM · Experimento 28 · Llevar los lifts del experimento 26 al SGP Lab (T125).

El exp. 26 midió el lift P(A y B)/(P(A)·P(B)) con frecuencias PROMEDIO. Multiplicar por ese mismo lift cuando el equipo es muy
favorito da absurdos (0.16 × 0.69 × 1.74 > 0.16: diría que si el jugador anota, su equipo SIEMPRE anota 2+). Preguntas:
  1) ¿Se transfiere mejor como razón de momios (OR), que nunca pasa de los límites? OR = la que corresponde al lift medido con
     las frecuencias del entrenamiento. Se compara el error por fuerza previa del equipo (diferencia de goles en partidos
     anteriores): lift con tope min(P(A), P(B)) contra OR.
  2) Con dos o tres patas del equipo a la vez (p. ej. gana + 3+ goles + el jugador anota): lift del conjunto, igual que en el exp. 26.
Mismos datos, filtro (titular con ≥ 5 partidos previos), división 70/30 cronológica, bootstrap por partido y Benjamini-Hochberg
que el exp. 26. Criterio: mejora del Brier ≥ 0.5 % con IC 95 % > 0 frente a multiplicar.
uso: APUESTAS_DB=history.db python lab/sgp_jugador.py
"""
from __future__ import annotations

import itertools, json, os, sqlite3
import numpy as np
import pandas as pd

OUT = os.path.join(os.path.dirname(__file__), "resultados", "sgp_jugador.json")
A_KEYS = {"rem": "jugador remata 2+", "gol": "jugador anota"}
B_KEYS = {"T2": "equipo anota 2+", "W": "equipo gana", "G3": "partido 3+ goles"}


def odds_ratio(pa, pb, lift):
    pab = pa * pb * lift
    return pab * (1 - pa - pb + pab) / ((pa - pab) * (pb - pab))


def joint(pa, pb, o):
    """P(A y B) con marginales pa, pb y razón de momios o (siempre dentro de los límites de Fréchet)."""
    if abs(o - 1) < 1e-9: return pa * pb
    s = 1 + (pa + pb) * (o - 1)
    return (s - np.sqrt(s * s - 4 * o * (o - 1) * pa * pb)) / (2 * (o - 1))


def main():
    c = sqlite3.connect(os.environ["APUESTAS_DB"]); rng = np.random.default_rng(28)
    jp = pd.read_sql("SELECT eid, start_ts, side, team_id, pid, shots, goals FROM fut_jp WHERE pos != 'G' AND starter=1", c).sort_values("start_ts")
    jp["n_prev"] = jp.groupby("pid").cumcount()
    al = jp.merge(pd.read_sql("SELECT eid, hg, ag FROM fut_partido WHERE hg IS NOT NULL", c), on="eid", how="inner")
    h = al["side"] == "home"; al["tg"], al["og"] = np.where(h, al["hg"], al["ag"]), np.where(h, al["ag"], al["hg"])
    t = al.drop_duplicates(["eid", "side"]).copy(); t["gd"] = t["tg"] - t["og"]        # fuerza previa: sólo partidos anteriores
    t["f"] = t.groupby("team_id")["gd"].transform(lambda s: s.shift(1).expanding(5).mean())
    F = t.set_index(["eid", "side"])["f"]
    df = al[al["n_prev"] >= 5].copy(); opp = np.where(df["side"] == "home", "away", "home")
    dif = F.reindex(pd.MultiIndex.from_arrays([df["eid"], df["side"]])).values - F.reindex(pd.MultiIndex.from_arrays([df["eid"], opp])).values
    A = {"rem": (df["shots"].fillna(0) >= 2).values, "gol": (df["goals"].fillna(0) >= 1).values}
    b1 = {"T2": (df["tg"] >= 2).values, "W": (df["tg"] > df["og"]).values, "G3": (df["tg"] + df["og"] >= 3).values}
    B = {"+".join(k): np.logical_and.reduce([b1[x] for x in k]) for r in (1, 2, 3) for k in itertools.combinations(b1, r)}
    n = len(df); cut = int(n * 0.7); te = np.arange(n) >= cut
    _, gi = np.unique(df["eid"].astype(str).values[cut:], return_inverse=True); G = gi.max() + 1
    W = rng.multinomial(G, np.full(G, 1 / G), size=1000).astype(float)                 # bootstrap por partido
    out, pv = {"experimento": 28, "n_entrena": cut, "n_prueba": int(n - cut), "partidos_prueba": int(G), "pares": {}}, []
    for (ak, a), (bk, b) in itertools.product(A.items(), B.items()):
        pa, pb = a[:cut].mean(), b[:cut].mean(); lift = (a & b)[:cut].mean() / (pa * pb); o = odds_ratio(pa, pb, lift)
        y = (a & b)[cut:].astype(float); e0, e1 = (pa * pb - y) ** 2, (joint(pa, pb, o) - y) ** 2
        s0, s1 = np.bincount(gi, e0, G), np.bincount(gi, e1, G); bs = (1 - (W @ s1) / (W @ s0)) * 100
        ic = [round(float(np.percentile(bs, q)), 2) for q in (2.5, 97.5)]; p = float(2 * min((bs <= 0).mean(), (bs >= 0).mean())); pv.append(p)
        ok = te & ~np.isnan(dif); q = np.quantile(dif[ok], [0, .15, .5, .85, 1]); q[-1] += 1; st = []
        for i in range(4):
            m = ok & (dif >= q[i]) & (dif < q[i + 1]); x, z = a[m].mean(), b[m].mean()
            st.append(dict(n=int(m.sum()), p_equipo=round(float(z), 3), real=round(float((a & b)[m].mean()), 4), multiplicar=round(float(x * z), 4),
                           lift_con_tope=round(float(min(x * z * lift, x, z)), 4), razon_momios=round(float(joint(x, z, o)), 4)))
        out["pares"][f"{ak}|{bk}"] = dict(nombre=f"{A_KEYS[ak]} + {' y '.join(B_KEYS[k] for k in bk.split('+'))}", p_a=round(float(pa), 5), p_b=round(float(pb), 5), lift=round(float(lift), 3),
                                          razon_momios=round(float(o), 3), mejora_brier_pct=round(float((1 - e1.mean() / e0.mean()) * 100), 2), ic95=ic, p=p, por_fuerza=st,
                                          error_pp={k: round(float(np.mean([abs(s[k] - s["real"]) for s in st])) * 100, 2) for k in ("multiplicar", "lift_con_tope", "razon_momios")})
    order = np.argsort(pv); ok = np.zeros(len(pv), bool)
    for r, i in enumerate(order, 1):
        if pv[i] <= 0.05 * r / len(pv): ok[order[:r]] = True
    for v, k in zip(out["pares"].values(), ok): v["acepta"] = bool(k and v["mejora_brier_pct"] >= 0.5 and v["ic95"][0] > 0)
    json.dump(out, open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    for k, v in out["pares"].items(): print(k, v["lift"], v["razon_momios"], v["mejora_brier_pct"], v["ic95"], v["acepta"], v["error_pp"])


if __name__ == "__main__":
    main()
