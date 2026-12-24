"""Laboratorio NRNM · Experimento 33 · 9) entrena la versión final (todo hasta el 23-dic-2026) y la congela para la app.

Uso: python lab/nba_exportar.py X.parquet X_estado.json COMPARAR.json SALIDA.json.gz OOF.parquet [OOF.parquet…]
Mismas recetas que nba_modelos.py. Los pesos de la mezcla y del apilado salen de predicciones fuera de muestra (2018-19 a 2026-27).
"""
from __future__ import annotations

import gzip, json, os, sys, tempfile
import numpy as np
import pandas as pd
from scipy.optimize import minimize
from sklearn.linear_model import LogisticRegression, Ridge
from sklearn.naive_bayes import GaussianNB
from sklearn.neural_network import MLPRegressor

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from lab.nba_comparar import BASES, lg, ll, sg
from lab.nba_modelos import GRUPOS, SEM, Escala, arboles, prepara
from server import nba_modelos as N
from server.nba_motor import VARS, VARS_T

R = lambda v, d=6: [round(float(z), d) for z in np.ravel(v)]
sig = lambda v, n=6: float(f"{float(v):.{n}g}")


def plano(k, m, V):
    d = dict(vars=V, f32=k != "M10", base=0.0, tipo="suma")
    if k in ("M07", "M08"):
        d["tipo"] = "promedio"; d["arboles"] = [[e.tree_.feature.tolist(), [sig(v, 9) for v in e.tree_.threshold], e.tree_.children_left.tolist(), e.tree_.children_right.tolist(), [sig(v[0][0]) for v in e.tree_.value]] for e in m.estimators_]
        return d
    if k == "M11":
        f = os.path.join(tempfile.mkdtemp(), "c.json"); m.save_model(f, format="json"); j = json.load(open(f)); d["tipo"] = "simetrico"; sc, b = j["scale_and_bias"]; d["base"] = float(np.ravel(b)[0])
        d["arboles"] = [[[s["float_feature_index"] for s in t["splits"]], [s["border"] for s in t["splits"]], [sig(sc * v) for v in t["leaf_values"]]] for t in j["oblivious_trees"]]; return d
    d["arboles"] = []
    if k == "M09":
        b = m.get_booster(); d["base"] = float(np.ravel(json.loads(json.loads(b.save_config())["learner"]["learner_model_param"]["base_score"]) if "[" in json.loads(b.save_config())["learner"]["learner_model_param"]["base_score"] else float(json.loads(b.save_config())["learner"]["learner_model_param"]["base_score"]))[0]); T = [json.loads(t) for t in b.get_dump(dump_format="json")]
        hijos = lambda n: (next(c for c in n["children"] if c["nodeid"] == n["yes"]), next(c for c in n["children"] if c["nodeid"] == n["no"])); hoja, val = lambda n: "leaf" in n, lambda n: n["leaf"]; corte = lambda n: float(np.nextafter(np.float32(n["split_condition"]), np.float32(-np.inf))); var = lambda n: int(n["split"][1:])
    else:
        T = [t["tree_structure"] for t in m.booster_.dump_model()["tree_info"]]; hijos = lambda n: (n["left_child"], n["right_child"]); hoja, val = lambda n: "leaf_value" in n and "split_feature" not in n, lambda n: n["leaf_value"]; corte, var = lambda n: n["threshold"], lambda n: n["split_feature"]
    for t in T:
        F, C, I, D, H = [], [], [], [], []

        def pon(n):
            i = len(F); F.append(-1); C.append(0); I.append(-1); D.append(-1); H.append(0)
            if hoja(n): H[i] = sig(val(n)); return i
            F[i], C[i] = var(n), corte(n); a, b = hijos(n); I[i] = pon(a); D[i] = pon(b); return i
        pon(t); d["arboles"].append([F, C, I, D, H])
    return d


def main(xf, ef, cf, sal, oofs):
    x = prepara(pd.read_parquet(xf)); w = .85 ** (2027 - x.temp.to_numpy()); y = x.y_mar.to_numpy(float); yr = np.clip(y, -30, 30); g = (y > 0).astype(int); G = dict(version=N.VERSION, congelado="2026-12-24", hasta=int(x.ts.max()), n=len(x), lineales={}, arboles={}); sde = lambda mu: round(float(np.sqrt(np.average((y - mu) ** 2, weights=w))), 4)
    def fila(V, e, b0, b, **k): return dict(vars=list(V), media=R(e.m), desv=R(e.s), b0=round(float(b0), 6), b=R(b), **k)
    nat = {}
    for n, V in GRUPOS.items():
        k = n[:3]; e = Escala(x[V].to_numpy(float)); Z = e(x[V].to_numpy(float)); m = Ridge(alpha=150 if len(V) > 3 else 1).fit(Z, yr, sample_weight=w); G["lineales"][k] = fila(V, e, m.intercept_, m.coef_, sd=sde(m.predict(Z)), **({"v0": round(float(x[{"M14": "kal_v", "M15": "bay_v"}[k]].mean()), 4)} if k in ("M14", "M15") else {})); nat[k] = m.predict(Z)
    V = list(VARS); e = Escala(x[V].to_numpy(float)); Z = e(x[V].to_numpy(float)); m = LogisticRegression(C=.02, max_iter=500).fit(Z, g, sample_weight=w); G["logistica"] = fila(V, e, m.intercept_[0], m.coef_[0]); nat["M05p"] = m.predict_proba(Z)[:, 1]
    B = ["elo_d", "l5_d", "talento_d", "vval_d", "desc_d", "carga_d"]; eb = Escala(x[B].to_numpy(float)); m = GaussianNB(var_smoothing=.05).fit(eb(x[B].to_numpy(float)), g, sample_weight=w); G["nb"] = dict(vars=B, media=R(eb.m), desv=R(eb.s), previa=R(m.class_prior_), theta=[R(v) for v in m.theta_], var=[R(v) for v in m.var_]); nat["M12p"] = m.predict_proba(eb(x[B].to_numpy(float)))[:, 1]
    ml = [MLPRegressor(hidden_layer_sizes=(16,), alpha=30, learning_rate_init=.002, max_iter=40, early_stopping=True, validation_fraction=.15, n_iter_no_change=6, random_state=SEM + k).fit(Z, yr / 12) for k in range(4)]; nat["M13"] = 12 * np.mean([m.predict(Z) for m in ml], 0)
    G["red"] = dict(vars=V, media=R(e.m), desv=R(e.s), escala=12, sd=sde(nat["M13"]), redes=[[[R(f, 5) for f in m.coefs_[0]], R(m.intercepts_[0], 5), [R(f, 5) for f in m.coefs_[1]], R(m.intercepts_[1], 5)] for m in ml])
    for n, m in arboles().items(): m.fit(x[V].to_numpy(float), yr, sample_weight=w); G["arboles"][n[:3]] = plano(n[:3], m, V); nat[n[:3]] = np.asarray(m.predict(x[V].to_numpy(float)))
    VT = list(VARS_T); et = Escala(x[VT].to_numpy(float)); yt = x.y_tot.to_numpy(float) - x.pts_bay.to_numpy(); m = Ridge(alpha=150).fit(et(x[VT].to_numpy(float)), yt, sample_weight=w); G["total"] = fila(VT, et, m.intercept_, m.coef_, sd=round(float(np.sqrt(np.average((yt - m.predict(et(x[VT].to_numpy(float)))) ** 2, weights=w))), 4))
    o = pd.concat([pd.read_parquet(f) for f in oofs]); P = o[o.version == "real"].pivot_table(index="eid", columns="modelo", values="p")[BASES].dropna(); yy = x.set_index("eid").y_mar.reindex(P.index).to_numpy() > 0; ZZ = lg(P.to_numpy()); k = len(BASES)
    f = lambda v: ll(sg(ZZ @ v), yy).mean() + .02 * ((v - 1 / k) ** 2).sum(); v = minimize(f, np.full(k, 1 / k), bounds=[(0, 1)] * k, constraints=dict(type="eq", fun=lambda v: v.sum() - 1), method="SLSQP").x; L = LogisticRegression(C=.003, max_iter=500).fit(ZZ, yy); ids = [b[:3] for b in BASES]
    # calibración de Platt con predicciones fuera de muestra: sólo donde mejoró de forma demostrada o donde el modelo sale del margen (exp. 33, paso 12). M05 y M24 ya salen calibrados
    G["platt"] = {}; Q = o[o.version == "real"].pivot_table(index="eid", columns="modelo", values="p"); Q["M23"] = pd.Series(sg(ZZ @ v), index=P.index); gy = x.set_index("eid").y_mar
    for c in [c for c in Q.columns if c[:3] not in ("M05", "M12") and c.startswith("M")]:
        q = Q[c].dropna(); f2 = LogisticRegression(C=1e3).fit(lg(np.clip(q.to_numpy(), .01, .99))[:, None], gy.reindex(q.index).to_numpy() > 0); G["platt"][c[:3]] = [round(float(f2.intercept_[0]), 5), round(float(f2.coef_[0][0]), 5)]
    G["mezcla"] = dict(ids=ids, pesos=R(v, 5)); G["apilado"] = dict(ids=ids, b0=round(float(L.intercept_[0]), 6), b=R(L.coef_[0])); G["movimiento"] = json.load(open(cf, encoding="utf-8"))["movimiento"]["coef"]; G["estado"] = json.load(open(ef))
    with gzip.GzipFile(sal, "wb", mtime=0) as z: z.write(json.dumps(G, separators=(",", ":")).encode())
    N._M = json.loads(json.dumps(G)); q = x.iloc[np.linspace(0, len(x) - 1, 60).astype(int)]; mx = {}                                          # ¿la app da lo mismo que las bibliotecas?
    for i in np.linspace(0, len(x) - 1, 60).astype(int):
        r = N.predecir(x.iloc[i].to_dict())
        for k, vv in nat.items(): mx[k] = max(mx.get(k, 0), abs((r[k[:3]]["p"] if k.endswith("p") else r[k]["mu"]) - (np.clip(vv[i], .01, .99) if k.endswith("p") else vv[i])))
    print("diferencia máxima contra la biblioteca:", {k: round(float(v), 5) for k, v in mx.items()}); print("platt", G["platt"]); print("mezcla", dict(zip(ids, G["mezcla"]["pesos"]))); print("tamaño", round(os.path.getsize(sal) / 1e3), "KB")
    ej = [dict(eid=str(x.iloc[i].eid), x={c: round(float(x.iloc[i][c]), 6) for c in x.columns if c not in ("eid", "h", "a", "y_pr") and not c.endswith("_pub") and not c.startswith("y_")}, mu={k: round(float(v[i]), 4) for k, v in nat.items()}) for i in np.linspace(5, len(x) - 5, 6).astype(int)]
    json.dump(ej, open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tests", "datos_nba_modelos.json"), "w"), indent=0)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4], sys.argv[5:])
