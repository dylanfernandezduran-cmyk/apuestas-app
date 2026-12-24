"""Experimento 29b · ¿Las ausencias de compañeros mejoran la predicción de un jugador en NFL, NHL y fútbol? ¿Y el lugar en el orden al bat en MLB?
Criterios: lab/criterios_alineaciones.md, anexo 2 (fijados antes de correr). Misma idea que en NBA: importa el hueco NUEVO, es decir, cuánto cambia la ausencia
de cada compañero respecto a los últimos partidos del propio jugador. Cada predicción usa sólo partidos anteriores.
Uso: python lab/ausencias_otros_deportes.py {nfl|nhl|futbol|mlb} ENTRADA     (nfl: carpeta con w2019..w2026.parquet; nhl: carpeta con s2022..s2027.parquet; futbol: base SQLite; mlb: parquet de Statcast)"""
import json, os, sys
import numpy as np, pandas as pd
from scipy.optimize import minimize_scalar
from scipy.stats import nbinom, norm

AQUI = os.path.dirname(os.path.abspath(__file__)); DEP, ENT = sys.argv[1], sys.argv[2]
CFG = {"nfl": dict(st=["targets", "receptions", "rec_yds", "carries", "rush_yds"], drv=["targets", "carries"], K=8, k=2, minp=4, esc=dict(targets=8, carries=10), rol=dict(targets=3, carries=5)),
       "nhl": dict(st=["sog", "pts", "ast", "goles"], drv=["toi", "sog", "pts"], K=20, k=5, minp=8, esc=dict(toi=20, sog=3, pts=1), rol=dict(toi=14, sog=1.5, pts=.4)),
       "futbol": dict(st=["shots", "sot"], drv=["shots"], K=12, k=3, minp=4, esc=dict(shots=3), rol=dict(shots=1.0))}


def lee():
    """→ jugador-partido con: g (partido), t (fecha), team, pid, grp, fase (aj|val|pr), y columnas."""
    if DEP == "nfl":
        D = pd.concat([pd.read_parquet(f"{ENT}/w{y}.parquet") for y in range(2019, 2027)], ignore_index=True); D = D[D.position_group.isin(["QB", "RB", "WR", "TE"])]
        D = D.assign(g=D.game_id, t=D.season * 100 + D.week, pid=D.player_id, grp=D.position_group, rec_yds=D.receiving_yards.fillna(0).clip(0).round(), rush_yds=D.rushing_yards.fillna(0).clip(0).round(), pases=D.attempts.fillna(0), completos=D.completions.fillna(0))
        D["fase"] = np.where(D.season <= 2023, "aj", np.where(D.season == 2024, "val", "pr")); D["exp"] = 1.0
        D = D[(D.targets.fillna(0) + D.carries.fillna(0) + D.pases) > 0]
        return D[["g", "t", "team", "pid", "grp", "fase", "exp", "targets", "receptions", "rec_yds", "carries", "rush_yds", "pases", "completos"]].fillna(0)
    if DEP == "nhl":
        D = pd.concat([pd.read_parquet(f"{ENT}/s{y}.parquet") for y in range(2022, 2028)], ignore_index=True); D = D[D.position != "G"]; m = D.toi.astype(str).str.split(":", expand=True).astype(float); D["toi"] = m[0] + m[1] / 60
        D = D[(D.game_id // 10000 % 100 == 2) & (D.toi > 0)]
        D = D.assign(g=D.game_id, t=pd.to_datetime(D.game_date), team=D.team_abbrev, pid=D.player_id, grp=np.where(D.position == "D", "D", "F"), sog=D.shots_on_goal, pts=D.points, ast=D.assists, goles=D.goals); y = D.season % 10000
        D["fase"] = np.where(y <= 2024, "aj", np.where(y == 2025, "val", "pr")); D["exp"] = 1.0; return D[["g", "t", "team", "pid", "grp", "fase", "exp", "toi", "sog", "pts", "ast", "goles"]].fillna(0)
    import sqlite3
    D = pd.read_sql("SELECT eid g,start_ts t,team_id team,pid,pos,starter,mins,shots,sot,date FROM fut_jp WHERE mins>0", sqlite3.connect(f"file:{ENT}?mode=ro", uri=True))
    b = D[D.pos != "SUB"].groupby("pid").pos.agg(lambda s: s.mode().iloc[0]); z = lambda p: "P" if p == "G" else "D" if p[:2] in ("CD", "RB", "LB") or p in ("D", "SW") else "A" if p[:1] == "F" or p in ("CF-L", "CF-R", "RF", "LF", "ST", "AM", "RW", "LW") else "M"
    D["grp"] = D.pid.map(b.map(z)).fillna("M"); D = D[D.grp != "P"]; D["fase"] = np.where(D.date < "2026-03-01", "aj", np.where(D.date < "2026-07-01", "val", "pr")); D["exp"] = D.mins / 90; D["tit"] = D.starter; return D


def variables(D, c, solo=None, conoc=None):
    """Para cada jugador-partido: conteo esperado por historial y hueco nuevo de compañeros (mismo grupo / otros).
    solo: grupo de jugadores que se predicen. conoc(team, partidos, jugadores, jugó) → matriz de ausencias CONOCIDAS antes de cada partido (por defecto, las reales)."""
    F = []; K = c["K"]; ex = c["drv"] + (["pases"] if DEP == "nfl" else [])
    for team, T in D.groupby("team", sort=False):
        gs = T.drop_duplicates("g").sort_values("t"); gi = {g: i for i, g in enumerate(gs.g)}; ps = T.pid.unique(); pi = {p: i for i, p in enumerate(ps)}; G, P = len(gi), len(pi); gx, px = T.g.map(gi).to_numpy(), T.pid.map(pi).to_numpy()
        J = np.zeros((G, P), bool); J[gx, px] = True; grp = T.drop_duplicates("pid", keep="last").set_index("pid").grp.reindex(ps).to_numpy(); ord_ = np.argsort(gx, kind="stable"); V = {s: np.zeros((G, P)) for s in set(ex)}
        for s in V: V[s][gx, px] = T[s].to_numpy(float)
        # papel de cada compañero antes de cada partido: promedio de sus últimas 10 apariciones con el equipo (≥ 3)
        R = {s: np.zeros((G, P)) for s in V}
        for j in range(P):
            a = np.flatnonzero(J[:, j]); n = np.searchsorted(a, np.arange(G))
            for s in V:
                cs = np.concatenate([[0], np.cumsum(V[s][a, j])]); lo = np.maximum(n - 10, 0); R[s][:, j] = np.where(n >= 3, (cs[n] - cs[lo]) / np.maximum(n - lo, 1), 0)
        vivo = np.zeros((G, P), bool)
        for s in c["drv"]: vivo |= R[s] >= c["rol"][s]
        if DEP == "nfl": vivo |= R["pases"] >= 10
        F_ = (~J).astype(float); H_ = F_ if conoc is None else conoc(team, gs, ps, J)
        for r in range(len(T)):
            g, p = gx[r], px[r]
            if solo and grp[p] != solo: continue
            a = np.flatnonzero(J[:g, p])
            if len(a) < c["minp"]: continue
            w = a[-K:]; ch = H_[g] - F_[w].mean(0); ch[p] = 0; ch = ch * vivo[g]; mis = grp == grp[p]; f = {"i": T.index[r], "n": len(a)}
            for s in c["drv"]: x = ch * R[s][g]; f["v_" + s + "_m"] = x[mis].sum() / c["esc"][s]; f["v_" + s + "_o"] = x[~mis].sum() / c["esc"][s]
            if DEP == "nfl": f["v_qb"] = (ch * R["pases"][g])[grp == "QB"].sum() / 35 if grp[p] != "QB" else 0.0
            F.append(f)
    X = pd.DataFrame(F).set_index("i"); return X


def historia(D, c, s):
    """Tasa previa por exposición en las últimas K apariciones, encogida hacia su grupo (medias de la fase de ajuste)."""
    D = D.sort_values(["pid", "t"]); g = D.groupby("pid"); a = g[s].transform(lambda x: x.shift().rolling(c["K"], 1).sum()); b = g["exp"].transform(lambda x: x.shift().rolling(c["K"], 1).sum()); m = D[D.fase == "aj"].groupby("grp")[[s, "exp"]].sum(); m = m[s] / m["exp"]
    e = g["exp"].transform(lambda x: x.shift().rolling(c["K"], 1).mean()) if DEP != "futbol" else pd.Series(1.0, D.index); return ((a + c["k"] * D.grp.map(m)) / (b + c["k"]) * e).rename("mu0")


def ajusta(A, y, a, it=15):
    b = np.zeros(A.shape[1]); b[0] = np.log(max(y.mean(), 1e-3)) if True else 0; P = np.full(A.shape[1], a); P[:2] = 1e-6; b[1] = 1e-3
    for _ in range(it):
        mu = np.exp(np.clip(A @ b, -9, 7)); b = b + np.linalg.solve((A * mu[:, None]).T @ A + np.diag(P), A.T @ (y - mu) - P * b)
    return b


ll = lambda y, mu, r: nbinom.logpmf(y, r, r / (r + mu)); disp = lambda y, mu: float(np.exp(minimize_scalar(lambda t: -ll(y, mu, np.exp(t)).sum(), bounds=(-2, 7), method="bounded").x))


def compara(y, l0, l1, m0, m1, g, af):
    _, i = np.unique(g, return_inverse=True); G = i.max() + 1; W = np.random.default_rng(28).multinomial(G, np.full(G, 1 / G), 2000); d = l1 - l0; B = 100 * (W @ np.bincount(i, d, G)) / (W @ np.bincount(i, -l0, G)); e = 100 * d.sum() / -l0.sum()
    return dict(n=len(y), partidos=int(G), mejora_pct=round(float(e), 3), ic_pct=[round(float(v), 3) for v in np.percentile(B, [2.5, 97.5])], p=float(max((B <= 0).mean(), 1 / 2000)), mae_sin=round(float(abs(y - m0).mean()), 4), mae_con=round(float(abs(y - m1).mean()), 4), afectados_pct=round(float(100 * d[af].sum() / -l0[af].sum()), 3), n_afectados=int(af.sum()))


def principal():
    c = CFG[DEP]; D = lee().reset_index(drop=True); X = variables(D, c); cols = [k for k in X if k != "n"]; out = {}; print(DEP, len(D), "jugador-partido;", len(X), "predecibles", D.fase.value_counts().to_dict())
    for s in c["st"]:
        Z = X.join(D).join(historia(D, c, s)); rol = {"targets": ("WR", "TE", "RB"), "receptions": ("WR", "TE", "RB"), "rec_yds": ("WR", "TE", "RB"), "carries": ("RB",), "rush_yds": ("RB",)}.get(s)
        if rol: Z = Z[Z.grp.isin(rol)]
        if DEP == "nfl": Z = Z[Z.mu0 >= dict(targets=2.5, receptions=1.8, rec_yds=20, carries=5, rush_yds=20)[s]]          # quien suele tener línea
        if DEP == "nhl": Z = Z[X.loc[Z.index, "n"].ge(10) & (Z.groupby("pid").toi.transform(lambda x: x.shift().rolling(10, 1).mean()) >= 13)]
        if DEP == "futbol": Z = Z[Z.tit == 1]; Z["y"] = Z[s]
        Z = Z.dropna(subset=["mu0"]); y = Z[s].to_numpy(float); L = np.log(Z.mu0.clip(.02)); gd = pd.get_dummies(Z.grp, dtype=float).iloc[:, 1:]; b0 = np.column_stack([np.ones(len(Z)), L, gd]); b1 = np.column_stack([b0, Z[cols].clip(-3, 3)]); f = Z.fase.to_numpy(); aj, va, pr = f == "aj", f == "val", f == "pr"
        def corre(A, a, tr, te): b = ajusta(A[tr], y[tr], a); mt = np.exp(np.clip(A[tr] @ b, -9, 7)); m = np.exp(np.clip(A[te] @ b, -9, 7)); return ll(y[te], m, disp(y[tr], mt)), m, b
        best = max((10., 100., 1000., 10000.), key=lambda a: corre(b1, a, aj, va)[0].sum()); l0, m0, _ = corre(b0, best, aj | va, pr); l1, m1, b = corre(b1, best, aj | va, pr); v = np.abs(Z[cols].to_numpy()[pr]).sum(1); val = corre(b1, best, aj, va)[0].sum() - corre(b0, best, aj, va)[0].sum()
        o = out[s] = dict(compara(y[pr], l0, l1, m0, m1, Z.g.to_numpy()[pr], v >= np.quantile(v, .75)), regularizacion=best, mejora_validacion=round(float(val), 2), efecto={k: round(float(w), 4) for k, w in zip(cols, b[-len(cols):])})
    return out


def mlb():
    D = pd.read_parquet(ENT, columns=["game_pk", "game_date", "game_type", "at_bat_number", "inning_topbot", "batter", "events"]); D = D[D.game_type == "R"]; E = D.dropna(subset=["events"]).drop_duplicates(["game_pk", "at_bat_number"]).sort_values(["game_date", "game_pk", "at_bat_number"]); E["lado"] = E.inning_topbot.eq("Bot").astype(int); k = ["game_pk", "lado", "batter"]
    o = E.drop_duplicates(k)[k + ["game_date"]].copy(); o["orden"] = o.groupby(["game_pk", "lado"]).cumcount() + 1; o = o[o.orden <= 9]; h = E.assign(pa=1, hits=E.events.isin(["single", "double", "triple", "home_run"]).astype(int), bases=E.events.map({"single": 1, "double": 2, "triple": 3, "home_run": 4}).fillna(0)).groupby(k)[["pa", "hits", "bases"]].sum().reset_index()
    T = o.merge(h, on=k).sort_values(["batter", "game_date", "game_pk"]); g = T.groupby("batter"); r = lambda s, n=20: g[s].transform(lambda x: x.shift().rolling(n, 8).mean()); T["pa0"], T["or0"], T["h0"], T["b0"], T["lado0"] = r("pa"), r("orden"), r("hits", 40), r("bases", 40), r("lado"); T = T.dropna(subset=["pa0", "or0"]); co = np.sort(T.game_date.astype(str).unique()); co = co[int(.6 * len(co))]; tr = (T.game_date.astype(str) < co).to_numpy(); pr = ~tr
    m = lambda A, y: (lambda b: A @ b)(np.linalg.lstsq(A[tr], y[tr], rcond=None)[0]); y = T.pa.to_numpy(float); B = np.column_stack([np.ones(len(T)), T.pa0, T.lado - T.lado0]); C = np.column_stack([B, T.orden - T.or0, T.orden]); p0, p1 = m(B, y), m(C, y); _, i = np.unique(T.game_pk[pr], return_inverse=True); G = i.max() + 1; W = np.random.default_rng(28).multinomial(G, np.full(G, 1 / G), 2000)
    d = abs(y - p0)[pr] - abs(y - p1)[pr]; q = (W @ np.bincount(i, d, G)) / (W @ np.bincount(i, minlength=G)); out = {"turnos_al_bat": dict(n=int(pr.sum()), mae_sin=round(float(abs(y - p0)[pr].mean()), 4), mae_con=round(float(abs(y - p1)[pr].mean()), 4), mejora_mae=round(float(d.mean()), 4), ic=[round(float(v), 4) for v in np.percentile(q, [2.5, 97.5])]), "turnos_por_lugar": {int(k): round(float(v), 2) for k, v in T[tr].groupby("orden").pa.mean().items()}}
    for s, z in (("hits", "h0"), ("bases", "b0")):
        yy = T[s].to_numpy(float); base = np.log(((T[z] * 40 + 15 * T[s][tr].mean()) / 55).clip(.05)).to_numpy(); A0 = np.column_stack([np.ones(len(T)), base]); A1 = np.column_stack([A0, np.log(p1 / p0)]); af = np.abs(T.orden - T.or0)[pr].to_numpy(); L = []
        for A in (A0, A1): b = ajusta(A[tr], yy[tr], 1.0); mt, me = np.exp(A[tr] @ b), np.exp(A[pr] @ b); L.append((ll(yy[pr], me, disp(yy[tr], mt)), me))
        out[s] = compara(yy[pr], L[0][0], L[1][0], L[0][1], L[1][1], T.game_pk.to_numpy()[pr], af >= np.quantile(af, .75))
    return out


if __name__ == "__main__":
    R = mlb() if DEP == "mlb" else principal(); M = sorted([(v["p"], k) for k, v in R.items() if "p" in v]); corte = max([i + 1 for i, (p, _) in enumerate(M) if p <= .10 * (i + 1) / len(M)] or [0])
    for i, (p, k) in enumerate(M): R[k]["cumple"] = bool(i < corte and R[k]["mejora_pct"] >= .5 and R[k]["ic_pct"][0] > 0)
    f = os.path.join(AQUI, "resultados", "ausencias_otros_deportes.json"); A = json.load(open(f, encoding="utf-8")) if os.path.exists(f) else {}; print(json.dumps(R, indent=0)[:6000]); json.dump(R, open(f.replace(".json", f"_{DEP}.json"), "w", encoding="utf-8"), indent=1)
