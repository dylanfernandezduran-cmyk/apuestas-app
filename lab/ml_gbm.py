"""Laboratorio NRNM · Experimento 23 · XGBoost, LightGBM y SHAP (corre en GitHub Actions, gratis: .github/workflows/lab-ml.yml).

En este entorno de trabajo no se pueden instalar paquetes, pero GitHub Actions sí: el workflow instala xgboost, lightgbm y shap,
descarga los datos (football-data.co.uk) y corre esto. Resultado: lab/resultados/ml_gbm.json (artefacto del workflow).

Pregunta: ¿un modelo de árboles con variables de forma (goles, remates, a puerta, córners de los partidos ANTERIORES, EWMA)
más la probabilidad de APERTURA de Pinnacle predice mejor que el CIERRE de Pinnacle? Mercados: gana el local y Más de 2.5.
Validación: walk-forward por temporada (entrena con todas las anteriores, prueba la siguiente). Comparación: log-loss contra
(a) el cierre de Pinnacle y (b) la apertura de Pinnacle sola. Bootstrap e IC 95 %; Benjamini-Hochberg en todas las pruebas.
SHAP: importancia media |SHAP| de cada variable en la última temporada de prueba.
"""
from __future__ import annotations

import io, json, math, os, sys, urllib.request

import numpy as np
import pandas as pd

LGS = ("E0", "SP1", "I1", "D1", "F1")
SEAS = ("1920", "2021", "2122", "2223", "2324", "2425", "2526", "2627")
DATA = os.environ.get("FD_DIR", "/tmp/fd")
OUT = os.path.join(os.path.dirname(__file__), "resultados", "ml_gbm.json")


def fetch():
    os.makedirs(DATA, exist_ok=True)
    for s in SEAS:
        for lg in LGS:
            p = os.path.join(DATA, f"{lg}_{s}.csv")
            if os.path.exists(p): continue
            try:
                with urllib.request.urlopen(f"https://www.football-data.co.uk/mmz4281/{s}/{lg}.csv", timeout=60) as r: open(p, "wb").write(r.read())
            except Exception as e:
                print("sin", lg, s, e, file=sys.stderr)


def load():
    fr = []
    for s in SEAS:
        for lg in LGS:
            p = os.path.join(DATA, f"{lg}_{s}.csv")
            if not os.path.exists(p): continue
            d = pd.read_csv(p, encoding="latin-1", on_bad_lines="skip")
            d["season"], d["lg"] = s, lg; fr.append(d)
    d = pd.concat(fr, ignore_index=True)
    d["Date"] = pd.to_datetime(d["Date"], dayfirst=True, errors="coerce")
    need = ["FTHG", "FTAG", "HS", "AS", "HST", "AST", "HC", "AC", "PSH", "PSD", "PSA", "PSCH", "PSCD", "PSCA", "P>2.5", "P<2.5", "PC>2.5", "PC<2.5"]
    d = d.dropna(subset=["Date", "HomeTeam", "AwayTeam"] + need).sort_values("Date").reset_index(drop=True)
    return d


def nv(*o):
    inv = [1 / x for x in o]; s = sum(inv); return [x / s for x in inv]


def features(d):
    # forma previa de cada equipo (EWMA vida media 6 partidos, sólo partidos anteriores)
    long = pd.concat([
        pd.DataFrame(dict(idx=d.index, date=d.Date, team=d.HomeTeam, gf=d.FTHG, ga=d.FTAG, sf=d.HS, sa=d.AS, tf=d.HST, ta=d.AST, cf=d.HC, ca=d.AC)),
        pd.DataFrame(dict(idx=d.index, date=d.Date, team=d.AwayTeam, gf=d.FTAG, ga=d.FTHG, sf=d.AS, sa=d.HS, tf=d.AST, ta=d.HST, cf=d.AC, ca=d.HC))]).sort_values(["date", "idx"])
    cols = ["gf", "ga", "sf", "sa", "tf", "ta", "cf", "ca"]
    for c in cols:
        long[f"e_{c}"] = long.groupby("team")[c].transform(lambda s: s.shift(1).ewm(halflife=6, min_periods=3).mean())
    long["n_prev"] = long.groupby("team").cumcount()
    h = long.merge(d[["HomeTeam"]], left_on="idx", right_index=True); h = h[h.team == h.HomeTeam].set_index("idx")
    a = long.merge(d[["AwayTeam"]], left_on="idx", right_index=True); a = a[a.team == a.AwayTeam].set_index("idx")
    X = pd.DataFrame(index=d.index)
    for c in cols:
        X[f"h_{c}"] = h[f"e_{c}"]; X[f"a_{c}"] = a[f"e_{c}"]
    po = np.array([nv(*r) for r in d[["PSH", "PSD", "PSA"]].values]); pc = np.array([nv(*r) for r in d[["PSCH", "PSCD", "PSCA"]].values])
    X["p_open_home"], X["p_open_away"] = po[:, 0], po[:, 2]
    X["p_open_over"] = np.array([nv(*r)[0] for r in d[["P>2.5", "P<2.5"]].values])
    ref = dict(home=pc[:, 0], over=np.array([nv(*r)[0] for r in d[["PC>2.5", "PC<2.5"]].values]),
               home_open=po[:, 0], over_open=X["p_open_over"].values)
    y = dict(home=(d.FTHG > d.FTAG).astype(int).values, over=((d.FTHG + d.FTAG) > 2.5).astype(int).values)
    ok = (h["n_prev"].reindex(d.index) >= 3) & (a["n_prev"].reindex(d.index) >= 3)
    return X, y, ref, ok.values


def ll(p, y):
    p = np.clip(p, 1e-6, 1 - 1e-6); return -(y * np.log(p) + (1 - y) * np.log(1 - p))


def boot(dd, n=2000, seed=7):
    rng = np.random.default_rng(seed); m = rng.choice(dd, (n, len(dd))).mean(1); return float(np.percentile(m, 2.5)), float(np.percentile(m, 97.5))


def pval(dd):
    se = dd.std(ddof=1) / math.sqrt(len(dd)); z = dd.mean() / se if se else 0; return 0.5 * math.erfc(-z / math.sqrt(2))


def main():
    fetch()
    import lightgbm as lgb, xgboost as xgb, shap
    d = load(); X, Y, REF, ok = features(d)
    seasons = d.season.values
    res = dict(n_partidos=int(ok.sum()), variables=list(X.columns), resultados={}, shap={})
    tests = []
    for tgt in ("home", "over"):
        for name, mk in (("XGBoost", lambda: xgb.XGBClassifier(n_estimators=300, max_depth=3, learning_rate=0.03, subsample=0.8, colsample_bytree=0.8, eval_metric="logloss")),
                         ("LightGBM", lambda: lgb.LGBMClassifier(n_estimators=300, num_leaves=15, learning_rate=0.03, subsample=0.8, colsample_bytree=0.8, verbose=-1))):
            P, Yt, Rc, Ro = [], [], [], []
            last_model = None; last_X = None
            for i, s in enumerate(SEAS[2:], start=2):
                tr = ok & np.isin(seasons, SEAS[:i]); te = ok & (seasons == s)
                if te.sum() < 50 or tr.sum() < 500: continue
                m = mk(); m.fit(X[tr], Y[tgt][tr]); p = m.predict_proba(X[te])[:, 1]
                P.append(p); Yt.append(Y[tgt][te]); Rc.append(REF[tgt][te]); Ro.append(REF[f"{tgt}_open"][te]); last_model, last_X = m, X[te]
            P, Yt, Rc, Ro = map(np.concatenate, (P, Yt, Rc, Ro))
            fin = np.isfinite(Rc) & np.isfinite(Ro) & (Rc > 0) & (Rc < 1) & (Ro > 0) & (Ro < 1)      # cuotas vacías o rotas fuera
            P, Yt, Rc, Ro = P[fin], Yt[fin], Rc[fin], Ro[fin]
            out = dict(n=int(len(P)), logloss_modelo=round(float(ll(P, Yt).mean()), 5), logloss_cierre=round(float(ll(Rc, Yt).mean()), 5),
                       logloss_apertura=round(float(ll(Ro, Yt).mean()), 5))
            for refn, R in (("cierre", Rc), ("apertura", Ro)):
                dd = ll(P, Yt) - ll(R, Yt); lo, hi = boot(dd)
                out[f"vs_{refn}"] = dict(mejora_pct=round(float(-dd.mean() / ll(R, Yt).mean() * 100), 3), ic95=[round(lo, 6), round(hi, 6)], p=pval(dd))
                tests.append((tgt, name, refn, out[f"vs_{refn}"]["p"]))
            res["resultados"][f"{tgt} · {name}"] = out
            if name == "XGBoost":
                sv = shap.TreeExplainer(last_model).shap_values(last_X)
                imp = np.abs(sv).mean(0)
                res["shap"][tgt] = {c: round(float(v), 5) for c, v in sorted(zip(X.columns, imp), key=lambda z: -z[1])[:12]}
    t = sorted(tests, key=lambda z: z[3]); k = 0
    for i, z in enumerate(t, 1):
        if z[3] <= 0.10 * i / len(t): k = i
    ok_ = {z[:3] for z in t[:k]}
    for key, o in res["resultados"].items():
        tgt, name = key.split(" · ")
        for refn in ("cierre", "apertura"):
            v = o[f"vs_{refn}"]; v["bh_pasa"] = (tgt, name, refn) in ok_; v["supera"] = bool(v["bh_pasa"] and v["ic95"][1] < 0); v["p"] = round(v["p"], 5)
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    json.dump(res, open(OUT, "w"), ensure_ascii=False, indent=1)
    print(json.dumps(res, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
