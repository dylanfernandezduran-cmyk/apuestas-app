"""Experimento 8: ¿un modelo de machine learning con variables propias le agrega algo al mercado en NFL?

Datos: nflverse games.csv (1999→2026). Objetivo: gana el local (ganador). Variables SÓLO previas al partido:
Elo propio (actualizado con resultados anteriores), diferencia de descanso, divisional, techo, viento (sólo histórico: en vivo
requiere pronóstico), diferencial de puntos por juego en la temporada, último margen de cada equipo, semana, playoffs.
Mercado: probabilidad sin margen del momio de CIERRE (home/away moneyline). Walk-forward por temporada: entrena con temporadas
anteriores y prueba la siguiente (2010→2025). Modelos: mercado solo; logística (variables + logit del mercado);
gradient boosting (HistGradientBoosting, variables + mercado); y variables SIN mercado. Aceptación: mejora de log loss sobre el
mercado con IC 95 % bootstrap sin cruzar 0.
"""
import json, math, random, sys
import numpy as np
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.linear_model import LogisticRegression
sys.path.insert(0, ".")
from server import sistemas as S

EPS = 1e-4
lgt = lambda p: math.log(min(max(p, EPS), 1 - EPS) / (1 - min(max(p, EPS), 1 - EPS)))


def dataset(G):
    elo, pdiff = {}, {}
    X, y, mkt, season = [], [], [], []
    for g in G:
        if g["hs"] is None: continue
        h, a, s = g["home"], g["away"], g["season"]
        eh, ea = elo.get(h, 1500.0), elo.get(a, 1500.0)
        # regresión a la media entre temporadas
        if (h, "s") not in elo or elo[(h, "s")] != s: eh = 1500 + 0.67 * (eh - 1500); elo[(h, "s")] = s
        if (a, "s") not in elo or elo[(a, "s")] != s: ea = 1500 + 0.67 * (ea - 1500); elo[(a, "s")] = s
        ph, pa = pdiff.get((s, h), [0, 0]), pdiff.get((s, a), [0, 0])
        hml, aml = g["hml"], g["aml"]
        if hml and aml:
            m = (1 / hml) / (1 / hml + 1 / aml)
            f = [eh - ea, (g["hrest"] or 7) - (g["arest"] or 7), 1 if g["div"] else 0, 1 if g["roof"] in ("dome", "closed") else 0,
                 g["wind"] or 0, ph[0] / max(1, ph[1]) - pa[0] / max(1, pa[1]),
                 (g["h_prev"] or {}).get("margin", 0), (g["a_prev"] or {}).get("margin", 0), g["week"], 1 if g["type"] != "REG" else 0,
                 0 if g["neutral"] else 1]
            if g["hs"] != g["as_"]:
                X.append(f); y.append(1 if g["hs"] > g["as_"] else 0); mkt.append(m); season.append(s)
        # actualizar después del partido
        res = 1 if g["hs"] > g["as_"] else 0 if g["hs"] < g["as_"] else 0.5
        exp = 1 / (1 + 10 ** (-(eh + 55 - ea) / 400))
        mov = math.log(abs(g["hs"] - g["as_"]) + 1) * 2.2 / ((eh - ea) * 0.001 + 2.2)
        elo[h] = eh + 20 * mov * (res - exp); elo[a] = ea - 20 * mov * (res - exp)
        pdiff[(s, h)] = [ph[0] + g["hs"] - g["as_"], ph[1] + 1]; pdiff[(s, a)] = [pa[0] + g["as_"] - g["hs"], pa[1] + 1]
    return np.array(X, float), np.array(y), np.array(mkt), np.array(season)


def ll(p, y): p = np.clip(p, EPS, 1 - EPS); return -(y * np.log(p) + (1 - y) * np.log(1 - p))


def main():
    G = S.load_nfl(open(sys.argv[1]).read())
    X, y, m, se = dataset(G)
    L = np.array([lgt(v) for v in m])[:, None]
    P = {k: np.zeros(0) for k in ("mercado", "logistica+mercado", "gbm+mercado", "solo_variables")}
    Y = np.zeros(0)
    for s in range(2010, 2026):
        tr, te = se < s, se == s
        if te.sum() == 0: continue
        Xtr, Xte = np.hstack([X[tr], L[tr]]), np.hstack([X[te], L[te]])
        lr = LogisticRegression(C=0.5, max_iter=2000).fit(Xtr, y[tr])
        gb = HistGradientBoostingClassifier(max_depth=3, learning_rate=0.05, max_iter=200, l2_regularization=1.0, random_state=0).fit(Xtr, y[tr])
        fo = LogisticRegression(C=0.5, max_iter=2000).fit(X[tr], y[tr])
        P["mercado"] = np.r_[P["mercado"], m[te]]
        P["logistica+mercado"] = np.r_[P["logistica+mercado"], lr.predict_proba(Xte)[:, 1]]
        P["gbm+mercado"] = np.r_[P["gbm+mercado"], gb.predict_proba(Xte)[:, 1]]
        P["solo_variables"] = np.r_[P["solo_variables"], fo.predict_proba(X[te])[:, 1]]
        Y = np.r_[Y, y[te]]
    out = {}
    base = ll(P["mercado"], Y)
    for k, p in P.items():
        d = base - ll(p, Y)
        random.seed(2); bs = sorted(float(np.mean(d[np.random.RandomState(i).randint(0, len(d), len(d))])) for i in range(1000))
        out[k] = dict(n=int(len(Y)), acc=round(100 * float(np.mean((p >= .5) == Y)), 1), brier=round(float(np.mean((p - Y) ** 2)), 4),
                      logloss=round(float(np.mean(ll(p, Y))), 4), mejora_ll_vs_mercado=round(float(np.mean(d)), 4), ic95=[round(bs[25], 4), round(bs[975], 4)])
    print(json.dumps(out, indent=1, ensure_ascii=False))
    json.dump(out, open("lab/resultados/nfl_ml_vs_mercado.json", "w"), indent=1, ensure_ascii=False)


if __name__ == "__main__":
    main()
