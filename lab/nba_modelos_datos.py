"""Laboratorio NRNM · Experimento 33 · 1) variables previas al partido de 13 temporadas (2013-14 a 2026-27).

Uso: python lab/nba_modelos_datos.py CARPETA_BOX SALIDA.parquet [REPORTES.parquet]     (CARPETA_BOX: player_box_AAAA.parquet de SportsDataverse, CC-BY-4.0)
Recorre los partidos en orden con server/nba_motor.py, la misma clase que usa la app. Cada fila sólo sabe lo anterior a su partido, salvo la
alineación: aquí «quién juega» es quien de verdad jugó (columnas normales) y, aparte, quién estaba anunciado fuera (sufijo _pub; ver lab/nba_reportes.py).
"""
from __future__ import annotations

import json, os, sys
import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from server import nba_motor as M

REN = dict(points="pts", rebounds="reb", assists="ast", three_point_field_goals_made="fg3", steals="stl", blocks="blk", turnovers="tov", field_goals_attempted="fga",
           three_point_field_goals_attempted="fg3a", free_throws_attempted="fta", offensive_rebounds="oreb", minutes="min")

ALI = ("vmin_d", "vval_d", "talento_d", "cont_d", "tit_d", "hhi_d", "vval_s", "vmin_s")


def filas(d, y):
    x = pd.read_parquet(os.path.join(d, f"player_box_{y}.parquet")); x = x[x.season_type.isin([2, 3]) & (x.team_id <= 30) & (x.opponent_team_id <= 30)]
    o = pd.DataFrame(dict(eid=x.game_id.astype(str), ts=(pd.to_datetime(x.game_date_time, utc=True) - pd.Timestamp("1970-01-01", tz="UTC")) // pd.Timedelta("1s"), temp=x.season, team=x.team_id.astype(str),
                          opp=x.opponent_team_id.astype(str), loc=(x.home_away == "home").astype(int), pid=x.athlete_id.astype(str), nombre=x.athlete_display_name.fillna(""), g3=x.athlete_position_abbreviation.fillna("F").str[-1],
                          tit=x.starter.fillna(False).astype(int), cd=(x.did_not_play.fillna(False).astype(bool) & x.reason.fillna("").str.upper().str.contains("COACH")).astype(int), tipo=x.season_type))
    for a, b in REN.items(): o[b] = x[a].fillna(0).astype(int)
    return o.sort_values(["ts", "eid"], kind="stable")


def main(d, sal, rep=None, anios=range(2014, 2028)):
    m = M.Motor(); out = []; pub = {}
    if rep:                                                                                    # estados publicados ~45 min antes → probabilidad de NO jugar
        R = pd.read_parquet(rep); J = R[R.clave != ""]; A = R[R.clave == ""]
        pf = J[J.temp == 2026].assign(f=lambda z: z["min"] == 0).groupby("estado").f.mean().to_dict(); print("P(no juega) por estado, 2025-26:", {k: round(v, 3) for k, v in pf.items()})
        for e in A.eid.unique(): pub[e] = {}
        for e, pid, es in zip(J.eid, J.pid, J.estado): pub.setdefault(e, {})[pid] = pf.get(es, 0.0)
    for y in anios:
        if y == 2027: json.dump(m.exporta(), open(sal.replace(".parquet", "_estado.json"), "w"))      # con esto arranca la app: lo aprendido hasta junio de 2026
        for eid, g in filas(d, y).groupby("eid", sort=False):
            F = g.to_dict("records"); h = next((r["team"] for r in F if r["loc"]), None); a = next((r["team"] for r in F if not r["loc"]), None)
            if not h or not a: continue
            ju = {t: {r["pid"] for r in F if r["team"] == t and r["min"] > 0} for t in (h, a)}; cd = {r["pid"] for r in F if r["cd"]}
            neu = y == 2020 and F[0]["ts"] > 1595000000                                       # burbuja de Orlando
            m.cambia_temporada(y, h, a)
            antes = {t: list(m.eq[t].cajas) for t in (h, a)}
            if eid in pub:
                lista = {r["pid"] for r in F}; q = {p: 1.0 for t in (h, a) for b in antes[t] for p in b if p not in lista}; q.update({p: v for p, v in pub[eid].items() if p})
                z = m.variables(h, a, F[0]["ts"], fuera=q, neutral=neu)
            else: z = None
            x = m.variables(h, a, F[0]["ts"], juegan=ju, cd=cd, neutral=neu); r = m.suma(F, neutral=neu)
            if x is None or r is None: continue
            x.pop("_ali")
            if z: x.update({k + "_pub": z[k] for k in ALI})                                      # segunda versión: sólo con lo publicado antes del partido
            out.append(dict(eid=eid, ts=F[0]["ts"], temp=y, tipo=F[0]["tipo"], h=h, a=a, y_mar=r["margen"], y_tot=r["total"], y_pos=r["pos"], y_pr=r["pr"], **x))
    t = pd.DataFrame(out); t.to_parquet(sal); print(t.groupby("temp").agg(n=("eid", "size"), gana_local=("y_mar", lambda v: round((v > 0).mean(), 3)), tot=("y_tot", "mean"), nul=("bay_d", lambda v: v.isna().sum())))
    c = t[t.temp >= 2017]
    for k in ("elo_d", "kal_d", "bay_d", "net_d", "l5_d", "vval_d", "vmin_d", "talento_d"): print(k, round(np.corrcoef(c[k], c.y_mar)[0, 1], 4), end=" · ")
    for k in ("pts_bay", "ritmo_s", "l10_tot", "vval_s"): print(k, round(np.corrcoef(c[k], c.y_tot)[0, 1], 4), end=" · ")
    print()


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2], sys.argv[3] if len(sys.argv) > 3 else None)
