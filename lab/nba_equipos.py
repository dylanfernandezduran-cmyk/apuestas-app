"""Laboratorio NRNM · Experimento 15 · NBA por equipo: puntos por equipo, hándicap y total del partido, mitades y cuartos.

Criterios: lab/criterios_mercados.md. Datos reales: marcadores por cuarto (ESPN scoreboard) y boxscores (lab/nba_boxscores.py)
para posesiones (FGA + 0.44·FTA + TO − OREB). Entrenamiento 2025-26; prueba 2026-27. Mercado: Pinnacle (tabla `lines` de la app,
último precio antes del inicio, partido completo). Para mitades y cuartos la app tiene líneas de sólo 3-4 partidos: no se valida
contra el mercado.

Modelos (puntos de cada equipo; distribución normal con desviación estimada en entrenamiento):
  M0  promedio de la liga (local / visitante)
  M1  promedio de puntos del equipo y lo que permite el rival (promedios exponenciales)
  M2  ritmo × eficiencia: posesiones esperadas (ritmo de ambos) × puntos por 100 posesiones (ofensiva propia y defensiva rival,
      encogidas hacia la liga)
  M3  M2 + descanso (2 días seguidos) y localía, ajustados en entrenamiento
Periodos: reparto de la liga por cuarto (entrenamiento) × proyección del partido.
"""
from __future__ import annotations

import json, math, os, sqlite3, sys, urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta

import numpy as np
import pandas as pd
from scipy.stats import norm

sys.path.insert(0, os.path.dirname(__file__))
from futbol_mercados import boot, fit_blend, apply_blend  # noqa: E402

BOX = os.environ.get("NBA_BOX", "/tmp/nba/box.csv")
QFILE = "/tmp/nba/quarters.csv"
OUT = os.path.join(os.path.dirname(__file__), "resultados", "nba_equipos.json")
RANGES = [(date(2025, 10, 21), date(2026, 4, 12)), (date(2026, 10, 20), date.today() - timedelta(days=1))]


def get(url):
    for _ in range(3):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "nrnm-lab"}), timeout=30) as r: return json.loads(r.read())
        except Exception:
            pass
    return None


def quarters():
    if os.path.exists(QFILE): return pd.read_csv(QFILE, dtype={"eid": str})
    days = []
    for a, b in RANGES:
        d = a
        while d <= b: days.append(d); d += timedelta(days=1)
    def one(d):
        j = get(f"https://site.api.espn.com/apis/site/v2/sports/basketball/nba/scoreboard?dates={d.strftime('%Y%m%d')}") or {}
        out = []
        for e in j.get("events", []):
            if (e.get("season") or {}).get("type") != 2 or not e["status"]["type"].get("completed"): continue
            c = e["competitions"][0]
            for t in c["competitors"]:
                ls = [float(x.get("value", x.get("displayValue", 0)) or 0) for x in t.get("linescores") or []]
                if len(ls) < 4: continue
                out.append(dict(eid=e["id"], date=d.isoformat(), start=e["date"], team=t["team"]["abbreviation"], home=int(t["homeAway"] == "home"),
                                q1=ls[0], q2=ls[1], q3=ls[2], q4=ls[3], ot=sum(ls[4:]), pts=float(t.get("score") or 0)))
        return out
    with ThreadPoolExecutor(6) as ex:
        rows = [r for lst in ex.map(one, days) for r in lst]
    q = pd.DataFrame(rows); q.to_csv(QFILE, index=False); return q


def build():
    q = quarters()
    b = pd.read_csv(BOX, dtype={"eid": str})
    tb = b.groupby(["eid", "team"]).agg(fga=("fga", "sum"), fta=("fta", "sum"), tov=("tov", "sum"), oreb=("oreb", "sum"), season=("season", "first")).reset_index()
    tb["poss"] = tb.fga + 0.44 * tb.fta + tb.tov - tb.oreb
    t = q.merge(tb, on=["eid", "team"], how="inner")
    opp = t[["eid", "team", "pts", "poss"]].rename(columns={"team": "opp", "pts": "opp_pts", "poss": "opp_poss"})
    t = t.merge(opp, on="eid"); t = t[t.team != t.opp].copy()
    t["date"] = pd.to_datetime(t["date"]); t = t.sort_values(["date", "eid", "home"]).reset_index(drop=True)
    t["gposs"] = (t.poss + t.opp_poss) / 2
    t["ortg"] = t.pts / t.gposs * 100; t["drtg"] = t.opp_pts / t.gposs * 100
    g = t.groupby(["season", "team"])
    for c in ("pts", "opp_pts", "gposs", "ortg", "drtg"):
        t[f"e_{c}"] = g[c].transform(lambda s: s.shift(1).ewm(halflife=10, min_periods=1).mean())
    t["n_prev"] = g.cumcount()
    t["prev_date"] = g["date"].shift(1); t["b2b"] = ((t.date - t.prev_date).dt.days == 1).astype(int)
    # rival: sus promedios (mismas columnas) en ese partido
    r = t[["eid", "team", "e_pts", "e_opp_pts", "e_gposs", "e_ortg", "e_drtg", "b2b"]].rename(columns=lambda c: "o_" + c if c not in ("eid",) else c)
    t = t.merge(r, left_on=["eid", "opp"], right_on=["eid", "o_team"])
    lg = t.groupby("season")
    t["lg_pts"] = lg["pts"].transform(lambda s: s.shift(2).expanding().mean()); t["lg_rtg"] = lg["ortg"].transform(lambda s: s.shift(2).expanding().mean())
    t["lg_poss"] = lg["gposs"].transform(lambda s: s.shift(2).expanding().mean())
    t["lg_home"] = t.groupby(["season", "home"])["pts"].transform(lambda s: s.shift(1).expanding().mean())
    return t


def run():
    t = build()
    t = t[t.n_prev >= 5].copy()
    tr = t[t.season == 2026]; te = t[t.season == 2027]
    res = dict(n_equipo_partido=dict(entrenamiento=int(len(tr)), prueba=int(len(te))))
    k = 10.0
    def m2(df, kk):
        w = df.n_prev / (df.n_prev + kk)
        off = w * df.e_ortg + (1 - w) * df.lg_rtg; dfn = w * df.o_e_drtg + (1 - w) * df.lg_rtg
        poss = (df.e_gposs + df.o_e_gposs) / 2
        return poss * (off + dfn - df.lg_rtg) / 100
    kk = min((3, 10, 25), key=lambda x: float(np.abs(m2(tr, x) - tr.pts).mean())); res["encogimiento_partidos"] = kk
    mus = lambda df: {"M0": df.lg_home.fillna(df.lg_pts), "M1": (df.e_pts + df.o_e_opp_pts) / 2, "M2": m2(df, kk)}
    # M3: localía y descanso por regresión lineal sobre el residuo de M2 (entrenamiento)
    X = np.column_stack([tr.home - 0.5, tr.b2b, tr.o_b2b]); y = tr.pts - m2(tr, kk)
    beta = np.linalg.lstsq(np.column_stack([X, np.ones(len(X))]), y, rcond=None)[0]
    res["m3_ajustes_puntos"] = dict(localia=round(float(beta[0]), 2), propio_b2b=round(float(beta[1]), 2), rival_b2b=round(float(beta[2]), 2))
    def all_mu(df):
        d = mus(df); d["M3"] = d["M2"] + beta[0] * (df.home - 0.5) + beta[1] * df.b2b + beta[2] * df.o_b2b; return d
    mtr, mte = all_mu(tr), all_mu(te)
    sd = {k_: float((tr.pts - v).std()) for k_, v in mtr.items()}
    res["desviacion"] = {k_: round(v, 2) for k_, v in sd.items()}
    base = -norm.logpdf(te.pts, mte["M0"], sd["M0"])
    res["puntos_equipo"] = {}
    for k_, v in mte.items():
        nll = -norm.logpdf(te.pts, v, sd[k_]); d = nll - base; lo, hi = boot(d)
        res["puntos_equipo"][k_] = dict(n=int(len(te)), mae=round(float(np.abs(te.pts - v).mean()), 2), nll=round(float(nll.mean()), 4),
                                        mejora_pct=round(float(-d.mean() / base.mean() * 100), 2), ic95=[round(lo, 5), round(hi, 5)],
                                        acepta=bool(hi < 0 and -d.mean() / base.mean() * 100 >= 0.5))
    best = "M3" if res["puntos_equipo"]["M3"]["nll"] <= res["puntos_equipo"]["M2"]["nll"] else "M2"
    res["elegido"] = best
    # periodos: reparto por cuarto de la liga (entrenamiento) × proyección
    share = {qq: float(tr[qq].sum() / (tr[["q1", "q2", "q3", "q4"]].sum().sum())) for qq in ("q1", "q2", "q3", "q4")}
    res["reparto_cuartos"] = {k_: round(v, 4) for k_, v in share.items()}
    per = {}
    for name, cols in (("1.er cuarto", ["q1"]), ("1.ª mitad", ["q1", "q2"]), ("2.ª mitad", ["q3", "q4"]), ("4.º cuarto", ["q4"])):
        s = sum(share[c] for c in cols)
        ytr = tr[cols].sum(axis=1); yte = te[cols].sum(axis=1)
        for k_ in ("M0", best):
            pass
        mu_b = mte[best] * s; mu_0 = te[[c for c in cols]].sum(axis=1) * 0 + tr[cols].sum(axis=1).mean() * (te.home * 0 + 1)
        sdb = float((ytr - mtr[best] * s).std()); sd0 = float((ytr - ytr.mean()).std())
        a = -norm.logpdf(yte, mu_b, sdb); b0 = -norm.logpdf(yte, mu_0, sd0); d = a - b0; lo, hi = boot(d)
        per[name] = dict(n=int(len(te)), mae_modelo=round(float(np.abs(yte - mu_b).mean()), 2), mae_promedio=round(float(np.abs(yte - mu_0).mean()), 2),
                         mejora_pct=round(float(-d.mean() / b0.mean() * 100), 2), ic95=[round(lo, 5), round(hi, 5)], acepta=bool(hi < 0 and -d.mean() / b0.mean() * 100 >= 0.5))
    res["periodos_equipo"] = per
    # partido: total y hándicap contra Pinnacle (último antes del inicio)
    res["vs_pinnacle"] = market(te, mte[best], tr, mtr[best], sd[best])
    return res


def market(te, mu_te, tr, mu_tr, sd):
    db = os.environ.get("APUESTAS_DB", "/tmp/st/h4.db")
    if not os.path.exists(db): return None
    c = sqlite3.connect(db)
    starts = dict(c.execute("SELECT eid, start_ts FROM predictions WHERE league='nba'").fetchall())
    L = {}
    for eid, ts, mkt, side, line, price in c.execute("SELECT eid, ts, market, side, line, price FROM lines WHERE league='nba' AND book='pin' AND market IN ('spread','total') ORDER BY ts"):
        st = starts.get(eid)
        if st and ts < st: L[(eid, mkt, side)] = (line, price)
    def dec(a): return 1 + a / 100 if a > 0 else 1 + 100 / -a
    g = te.assign(mu=mu_te.values)
    home = g[g.home == 1].set_index("eid"); away = g[g.home == 0].set_index("eid")
    out = {}
    corr = 0.0
    for mk in ("total", "spread"):
        pk, pm, y = [], [], []
        for eid in home.index.intersection(away.index):
            h, a = home.loc[eid], away.loc[eid]
            if mk == "total":
                o, u = L.get((eid, "total", "over")), L.get((eid, "total", "under"))
                if not o or not u or o[0] is None: continue
                line = o[0]; mu = h.mu + a.mu; s = sd * math.sqrt(2 + 2 * corr); act = h.pts + a.pts
                p = 1 - norm.cdf(line, mu, s)
                q1, q2 = 1 / dec(o[1]), 1 / dec(u[1])
            else:
                hh, aa = L.get((eid, "spread", "home")), L.get((eid, "spread", "away"))
                if not hh or not aa or hh[0] is None: continue
                line = hh[0]; mu = h.mu - a.mu; s = sd * math.sqrt(2 - 2 * corr); act = h.pts - a.pts
                p = 1 - norm.cdf(-line, mu, s)          # local cubre: margen + línea > 0
                q1, q2 = 1 / dec(hh[1]), 1 / dec(aa[1])
                act = act + line
                line = 0
            if act == line: continue
            pk.append(q1 / (q1 + q2)); pm.append(p); y.append(int(act > line))
        pk, pm, y = np.array(pk), np.array(pm), np.array(y)
        if len(y) < 50: continue
        lm = -(y * np.log(pk) + (1 - y) * np.log(1 - pk)); lmo = -(y * np.log(np.clip(pm, 1e-4, 1 - 1e-4)) + (1 - y) * np.log(np.clip(1 - pm, 1e-4, 1 - 1e-4)))
        lo, hi = boot(lmo - lm)
        # mezcla (mitad cronológica para ajustar, mitad para probar)
        h_ = len(y) // 2
        w = fit_blend(pk[:h_], pm[:h_], y[:h_]); pb = apply_blend(w, pk[h_:], pm[h_:])
        lb = -(y[h_:] * np.log(pb) + (1 - y[h_:]) * np.log(1 - pb)); lo2, hi2 = boot(lb - lm[h_:])
        out[mk] = dict(n=int(len(y)), logloss_pinnacle=round(float(lm.mean()), 4), logloss_modelo=round(float(lmo.mean()), 4), ic95_modelo_menos_pin=[round(lo, 5), round(hi, 5)],
                       peso_modelo_mezcla=round(float(w[1]), 3), ic95_mezcla_menos_pin=[round(lo2, 5), round(hi2, 5)], aporta_info=bool(hi2 < 0 and w[1] > 0))
    return out


if __name__ == "__main__":
    R = run()
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    json.dump(R, open(OUT, "w"), ensure_ascii=False, indent=1, default=float)
    print(json.dumps(R, ensure_ascii=False, indent=1, default=float))
