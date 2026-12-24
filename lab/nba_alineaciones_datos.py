"""Laboratorio NRNM · Lineup Impact Engine · 2) variables previas al partido.

Uso: python lab/nba_alineaciones_datos.py CARPETA AÑO   (AÑO = año en que termina la temporada: 2027 = 2026-27)
Lee CARPETA/box_AÑO.parquet, box_AÑO-1 (sólo para el historial del jugador) y out/q_AÑO.parquet (quintetos).
Escribe CARPETA/out/x_AÑO.parquet: una fila por jugador-partido. Todo lo que no empieza con «y_» se conocía antes del partido
(la titularidad real va en «titular_hoy» y sólo la usa el modelo con alineación confirmada).
"""
from __future__ import annotations

import os, sys
import numpy as np
import pandas as pd

ST = ["pts", "reb", "ast", "fg3", "stl", "blk", "tov", "fga", "fg3a", "usg", "pra"]
ONOFF = ["pts", "reb", "ast", "fg3a", "stl", "blk", "tov", "fga", "usg", "pra"]
W10, W20 = 0.6, 0.4                     # mismos pesos que server/playermodel.py
MIN_PREV, MIN_MIN = 6, 6


def carga(d, y):
    b = pd.read_parquet(f"{d}/box_{y}.parquet")
    b = b[b.season_type == 2].copy()
    b = b[b.team_id.between(1, 30) & b.athlete_id.notna()]
    b["athlete_id"] = b.athlete_id.astype("int64")
    c = {"points": "pts", "rebounds": "reb", "assists": "ast", "three_point_field_goals_made": "fg3", "steals": "stl", "blocks": "blk",
         "turnovers": "tov", "field_goals_attempted": "fga", "three_point_field_goals_attempted": "fg3a", "free_throws_attempted": "fta", "offensive_rebounds": "oreb"}
    b = b.rename(columns=c)
    for k in c.values(): b[k] = b[k].fillna(0.0)
    b["min"] = b.minutes.where(~b.did_not_play.astype(bool), 0).fillna(0.0)
    b["usg"] = b.fga + .44 * b.fta + b.tov
    b["pra"] = b.pts + b.reb + b.ast
    b["t"] = pd.to_datetime(b.game_date_time, utc=True)
    b["dnp_cd"] = b.did_not_play.astype(bool) & b.reason.fillna("").str.upper().str.contains("COACH")
    b["g3"] = b.athlete_position_abbreviation.fillna("F").str[-1].where(lambda s: s.isin(["G", "F", "C"]), "F")
    return b.sort_values(["t", "game_id"]).drop_duplicates(["game_id", "athlete_id"])


def base_jugador(h):
    """h: partidos jugados (≥ 6 min) de UN jugador en orden. Devuelve promedios con los partidos ANTERIORES a cada fila."""
    n = len(h); m = h["min"].to_numpy(); idx = np.arange(n)
    cm = np.r_[0, np.cumsum(m)]
    a10, a20, a3 = np.maximum(idx - 10, 0), np.maximum(idx - 20, 0), np.maximum(idx - 3, 0)
    d = lambda c, a: c[idx] - c[a]
    n10, n20, n3 = np.maximum(idx - a10, 1), np.maximum(idx - a20, 1), np.maximum(idx - a3, 1)
    o = {"n_prev": idx, "min10": d(cm, a10) / n10, "min20": d(cm, a20) / n20, "min3": d(cm, a3) / n3}
    cm2 = np.r_[0, np.cumsum(m * m)]
    o["min_sd"] = np.sqrt(np.maximum(d(cm2, a20) / n20 - (d(cm, a20) / n20) ** 2, 0))
    o["mu_min"] = W10 * o["min10"] + W20 * o["min20"]
    for s in ST:
        y = h[s].to_numpy(); c = np.r_[0, np.cumsum(y)]
        r10, r20 = d(c, a10) / np.maximum(d(cm, a10), 1), d(c, a20) / np.maximum(d(cm, a20), 1)
        o["r_" + s] = W10 * r10 + W20 * r20
        o["r5_" + s] = d(c, np.maximum(idx - 5, 0)) / np.maximum(d(cm, np.maximum(idx - 5, 0)), 1)
        q = y / m; cq, cq2 = np.r_[0, np.cumsum(q)], np.r_[0, np.cumsum(q * q)]
        v = np.maximum(d(cq2, a20) - d(cq, a20) ** 2 / n20, 0) / np.maximum(n20 - 1, 1)
        o["sdr_" + s] = np.sqrt(v)
    o["tit_w"] = d(np.r_[0, np.cumsum(h["starter"].to_numpy(float))], a10) / n10
    o["tit_ult"] = np.r_[0, h["starter"].to_numpy(float)[:-1]]
    t = h["t"].astype("int64").to_numpy() / (8.64e10 if h["t"].dt.unit == "us" else 8.64e13)
    o["dias"] = np.r_[30, np.diff(t)]
    return pd.DataFrame(o, index=h.index)


def main(d, y):
    b = carga(d, y); prev = carga(d, y - 1) if os.path.exists(f"{d}/box_{y - 1}.parquet") else b.iloc[:0]
    H = pd.concat([prev, b]); H = H[H["min"] >= MIN_MIN].sort_values(["athlete_id", "t"]).reset_index(drop=True)
    F = pd.concat([base_jugador(h) for _, h in H.groupby("athlete_id", sort=False)])
    H = H.join(F); H["k"] = H.groupby("athlete_id").cumcount()
    tasas_pos = H[H.season == y - 1] if len(prev) else H
    # rivales y ritmo (sólo partidos anteriores)
    E = b[b["min"] > 0].groupby(["game_id", "t", "team_id", "opponent_team_id"])[["pts", "reb", "ast", "fg3", "stl", "blk", "tov", "fga", "fg3a", "fta", "oreb", "usg", "pra"]].sum().reset_index().sort_values("t")
    E["pos"] = E.fga + .44 * E.fta + E.tov - E.oreb
    liga = {s: E[s].mean() for s in ST + ["pos"]} if not len(prev) else None
    if liga is None:
        e0 = prev[prev["min"] > 0].groupby(["game_id", "team_id"])[["pts", "reb", "ast", "fg3", "stl", "blk", "tov", "fga", "fg3a", "fta", "oreb", "usg", "pra"]].sum()
        e0["pos"] = e0.fga + .44 * e0.fta + e0.tov - e0.oreb; liga = {s: e0[s].mean() for s in ST + ["pos"]}
    K0 = 10
    for s in ST: E["perm_" + s] = E.groupby("opponent_team_id")[s].transform(lambda v: (v.shift(1).fillna(0).cumsum() + K0 * liga[s]) / (np.arange(len(v)) + K0)) / liga[s]
    E["ritmo"] = E.groupby("team_id")["pos"].transform(lambda v: (v.shift(1).fillna(0).cumsum() + K0 * liga["pos"]) / (np.arange(len(v)) + K0)) / liga["pos"]
    E = E.set_index(["game_id", "team_id"])
    q = pd.concat([pd.read_parquet(f"{d}/out/q_{a}.parquet") for a in (y - 1, y) if os.path.exists(f"{d}/out/q_{a}.parquet") and (a == y or len(prev))])
    q["reb"] = q.oreb + q.dreb; q["fg3a"] = q.fga3; q["usg"] = q.fga + .44 * q.fta + q.tov; q["pra"] = q.pts + q.reb + q.ast
    qt = {k: v for k, v in q.groupby("team_id")}
    filas = []
    # tamaño del papel de cada jugador: promedio de sus últimos 10 partidos jugados en cualquier equipo
    PAP = ["min", "usg", "ast", "reb", "fga", "fg3a", "pts"]
    hist = {}
    for p, h in H.groupby("athlete_id", sort=False):
        hist[p] = (h["t"].astype("int64").to_numpy(), np.vstack([np.zeros(len(PAP)), np.cumsum(h[PAP].to_numpy(float), 0)]))
    todo = pd.concat([prev, b]) if len(prev) else b
    equipos = set(b.team_id)
    for tid, T in todo.groupby("team_id"):
        if tid not in equipos: continue
        G0 = T.drop_duplicates("game_id").sort_values("t"); gs = G0.game_id.tolist(); tg = G0.t.astype("int64").to_numpy(); act = (G0.season == y).to_numpy(); gi = {g: i for i, g in enumerate(gs)}
        ps = sorted(T.athlete_id.unique()); pi = {p: i for i, p in enumerate(ps)}; G, P = len(gs), len(ps)
        gx, px = T.game_id.map(gi).to_numpy(), T.athlete_id.map(pi).to_numpy()
        M = np.zeros((G, P)); M[gx, px] = T["min"]
        CD = np.zeros((G, P), bool); CD[gx, px] = T.dnp_cd
        jug = M > 0
        grupo = np.array(["F"] * P); 
        for p, g3 in zip(T.athlete_id, T.g3): grupo[pi[p]] = g3
        fuera = ~jug & ~CD                    # ni jugó ni estuvo en la banca por decisión del entrenador (incluye «aún no llegaba al equipo» y «ya se fue»)
        TAM = {k: np.zeros((G, P)) for k in PAP}      # 0 si todavía no tiene 3 partidos: no se inventa su papel
        for p, i in pi.items():
            if p not in hist: continue
            th, c = hist[p]; j = np.searchsorted(th, tg); a = np.maximum(j - 10, 0); ok = j >= 3
            m = (c[j] - c[a]) / np.maximum(j - a, 1)[:, None]
            for u, k in enumerate(PAP): TAM[k][:, i] = np.where(ok, m[:, u], 0)
        # con y sin cada compañero EN CANCHA (acumulado hasta el partido anterior)
        Q = qt.get(tid); S = len(ONOFF)
        ON = np.zeros((G, P, P, S + 1), np.float32); TOT = np.zeros((G, P, S + 1), np.float32)
        if Q is not None:
            Q = Q[Q.game_id.isin(gi) & Q.pid.isin(pi)]
            X = Q[["pos"] + ONOFF].to_numpy(np.float32); g_, p_ = Q.game_id.map(gi).to_numpy(), Q.pid.map(pi).to_numpy()
            X = X * np.where(act[g_], 1.0, 0.5).astype(np.float32)[:, None]        # la temporada anterior pesa la mitad
            np.add.at(TOT, (g_, p_), X)
            clave = Q.groupby(["game_id", "tramo"], sort=False).ngroup().to_numpy(); o = np.argsort(clave, kind="stable"); ck = clave[o]
            ini = np.r_[0, np.flatnonzero(np.diff(ck)) + 1]; tam = np.diff(np.r_[ini, len(ck)])
            five = tam == 5; I = (ini[five][:, None] + np.arange(5)); I = o[I]
            for a in range(5):
                for z in range(5):
                    if a != z: np.add.at(ON, (g_[I[:, a]], p_[I[:, a]], p_[I[:, z]]), X[I[:, a]])
        cON = np.concatenate([np.zeros((1, P, P, S + 1), np.float32), np.cumsum(ON, 0)[:-1]]); cTOT = np.concatenate([np.zeros((1, P, S + 1), np.float32), np.cumsum(TOT, 0)[:-1]])
        # fracción de las posesiones de i con j fuera de cancha en los partidos en que AMBOS jugaron
        amb = (jug[:, :, None] & jug[:, None, :])
        posj = np.concatenate([np.zeros((1, P, P)), np.cumsum(TOT[:, :, None, 0] * amb, 0)[:-1]])
        f_play = np.where(posj > 50, 1 - cON[..., 0] / np.maximum(posj, 1), 0.45)
        HT = H[(H.season == y) & (H.team_id == tid) & (H.n_prev >= MIN_PREV)]
        kk = {}
        HH = H[H.team_id == tid]
        for p, k, g in zip(HH.athlete_id, HH.k, HH.game_id): kk[(p, k)] = gi[g]
        for r in HT.itertuples():
            g, i, k = gi[r.game_id], pi[r.athlete_id], r.k
            n10, n20 = min(k, 10), min(k, 20)
            dO = np.zeros(P); mw = nw = 0.0
            for a in range(1, n20 + 1):
                h = kk.get((r.athlete_id, k - a))
                if h is None: continue
                w = W20 / n20 + (W10 / n10 if a <= n10 else 0); dO += w * (fuera[g].astype(float) - fuera[h])
            dO[i] = 0
            viv = np.abs(dO) > 1e-9; mism = grupo == grupo[i]
            f = {"game_id": r.game_id, "pid": r.athlete_id, "team_id": tid, "n_fuera": int((viv & fuera[g] & (TAM["min"][g] >= 15)).sum()),
                 "v_min": dO @ TAM["min"][g], "v_min_mism": (dO * mism) @ TAM["min"][g], "v_usg": dO @ TAM["usg"][g], "v_ast": dO @ TAM["ast"][g],
                 "v_reb": dO @ TAM["reb"][g], "v_fga": dO @ TAM["fga"][g], "v_fg3a": dO @ TAM["fg3a"][g], "v_reb_mism": (dO * mism) @ TAM["reb"][g]}
            # minutos con y sin cada compañero (partidos), encogido
            jp = np.flatnonzero(viv); ww = 0.0; nmin = 0
            mis = np.flatnonzero(M[:g, i] >= MIN_MIN)
            for j in jp:
                if TAM["min"][g, j] < 12: continue
                fu = fuera[mis, j]; ju = jug[mis, j]
                n1, n0 = fu.sum(), ju.sum()
                if n1 and n0: ww += dO[j] * (M[mis[fu], i].mean() - M[mis[ju], i].mean()) * (n1 * n0 / (n1 + n0)) / (n1 * n0 / (n1 + n0) + 4)
                if fuera[g, j]: nmin = max(nmin, 0) + int(n1)
            f["ww_min"] = ww; f["n_sin"] = nmin
            for si, s in enumerate(ONOFF, 1):
                tp, ty = cTOT[g, i, 0], cTOT[g, i, si]
                rr = (ty + 1e-6) / max(tp, 1)
                for KAP in (200, 600):
                    z = 0.0
                    if tp > 150 and ty > 0:
                        for j in jp:
                            if TAM["min"][g, j] < 12: continue
                            po, yo = cON[g, i, j, 0], cON[g, i, j, si]
                            ron, rof = (yo + KAP * rr) / (po + KAP), (ty - yo + KAP * rr) / (tp - po + KAP)
                            z += dO[j] * (1 - f_play[g, i, j]) * np.log(rof / ron)
                    f[f"oo{KAP}_{s}"] = z
            filas.append(f)
    X = pd.DataFrame(filas)
    c = ["season", "game_id", "t", "team_id", "opponent_team_id", "home_away", "athlete_id", "athlete_display_name", "g3", "min", "starter"] + ST + list(F.columns)
    Z = H[(H.season == y)][c].rename(columns={"athlete_id": "pid", "athlete_display_name": "nombre", "starter": "titular_hoy", "min": "y_min", **{s: "y_" + s for s in ST}})
    Z = X.merge(Z, on=["game_id", "pid", "team_id"])
    idx = pd.MultiIndex.from_frame(Z[["game_id", "team_id"]]); ido = pd.MultiIndex.from_frame(Z[["game_id", "opponent_team_id"]])
    for s in ST: Z["opp_" + s] = E["perm_" + s].reindex(idx).to_numpy()
    Z["ritmo"] = (E["ritmo"].reindex(idx).to_numpy() * E["ritmo"].reindex(ido).to_numpy())
    # tasa típica por posición (temporada anterior) para encoger
    for s in ST:
        tp = tasas_pos.groupby("g3")[s].sum() / tasas_pos.groupby("g3")["min"].sum(); Z["rp_" + s] = Z.g3.map(tp)
    Z["local"] = (Z.home_away == "home").astype(float)
    Z.drop(columns=["home_away"]).to_parquet(f"{d}/out/x_{y}.parquet", index=False)
    print(y, Z.shape, "con cambio de vacantes >5 min: %.0f%%" % (100 * (Z.v_min.abs() > 5).mean()), flush=True)


if __name__ == "__main__":
    main(sys.argv[1], int(sys.argv[2]))
