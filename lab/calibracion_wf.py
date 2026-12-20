"""Experimento 7: calibración y ensamble walk-forward de la probabilidad oficial NRNM.

Candidatos (todos se ajustan SÓLO con predicciones de partidos ya terminados antes de cada fecha, se reajustan cada 7 días):
- NRNM tal cual; Pinnacle sin margen a la misma hora y línea;
- Platt (logística sobre logit NRNM); Isotónica sobre NRNM;
- Ensamble logístico: logit(NRNM) + logit(Pinnacle) + intercepto por deporte (aprende cuánto confiar en cada uno).
Prueba = predicciones después del primer 40 % del periodo. Aceptación (fijada antes): el candidato mejora el log loss de NRNM
en la prueba Y no es peor que Pinnacle; IC 95 % bootstrap de la mejora sin cruzar 0. Tenis hándicap/total se excluye: el marcador
guardado es de sets y la línea de juegos.
"""
import json, math, random, sys
import numpy as np
from sklearn.isotonic import IsotonicRegression
from sklearn.linear_model import LogisticRegression
sys.path.insert(0, "lab")
from auditoria_modelo import build, metrics

EPS = 1e-4
lg = lambda p: math.log(min(max(p, EPS), 1 - EPS) / (1 - min(max(p, EPS), 1 - EPS)))
SPORTS = ["nba", "nhl", "nfl", "futbol", "tenis"]


def feats(r, with_pin=True):
    x = [lg(r["p"])] + ([lg(r["pin"])] if with_pin else [])
    return x + [1.0 if r["sport"] == s else 0.0 for s in SPORTS]


def run(rows, mk):
    R = sorted([r for r in rows if r["mk"] == mk and r["pin"] is not None and not (r["sport"] == "tenis" and mk != "ganador")], key=lambda r: r["ts"])
    if len(R) < 200: return None
    t0 = R[int(len(R) * 0.4)]["ts"]
    out = {k: [] for k in ("nrnm", "pinnacle", "platt", "isotonica", "ensamble")}
    ys, last_fit, models = [], None, None
    test = [r for r in R if r["ts"] >= t0]
    for r in test:
        if last_fit is None or r["ts"] - last_fit >= 7 * 86400:
            tr = [q for q in R if q["ts"] < r["ts"] - 6 * 3600]          # sólo partidos ya terminados
            y = np.array([q["y"] for q in tr])
            pl = LogisticRegression(C=1.0).fit(np.array([[lg(q["p"])] for q in tr]), y)
            iso = IsotonicRegression(out_of_bounds="clip", y_min=0.02, y_max=0.98).fit([q["p"] for q in tr], y)
            en = LogisticRegression(C=1.0).fit(np.array([feats(q) for q in tr]), y)
            models, last_fit = (pl, iso, en), r["ts"]
        pl, iso, en = models
        out["nrnm"].append(r["p"]); out["pinnacle"].append(r["pin"])
        out["platt"].append(float(pl.predict_proba([[lg(r["p"])]])[0, 1]))
        out["isotonica"].append(float(iso.predict([r["p"]])[0]))
        out["ensamble"].append(float(en.predict_proba([feats(r)])[0, 1]))
        ys.append(r["y"])
    res = {k: metrics(v, ys) for k, v in out.items()}
    def ll_each(ps): return [-(y * math.log(min(max(p, EPS), 1 - EPS)) + (1 - y) * math.log(1 - min(max(p, EPS), 1 - EPS))) for p, y in zip(ps, ys)]
    base = ll_each(out["nrnm"])
    for k in ("platt", "isotonica", "ensamble", "pinnacle"):
        d = [a - b for a, b in zip(base, ll_each(out[k]))]
        random.seed(5); bs = sorted(sum(d[random.randrange(len(d))] for _ in d) / len(d) for _ in range(1000))
        res[k]["mejora_ll_vs_nrnm"] = round(sum(d) / len(d), 4); res[k]["ic95"] = [round(bs[25], 4), round(bs[975], 4)]
    res["_n_entrenamiento_inicial"] = len([q for q in R if q["ts"] < t0]); res["_n_prueba"] = len(test)
    if models:
        en = models[2]; res["_pesos_ensamble_final"] = dict(nrnm=round(float(en.coef_[0][0]), 3), pinnacle=round(float(en.coef_[0][1]), 3))
    return res


if __name__ == "__main__":
    rows, _ = build(sys.argv[1])
    out = {mk: run(rows, mk) for mk in ("ganador", "hándicap", "total")}
    print(json.dumps(out, indent=1, ensure_ascii=False))
    json.dump(out, open("lab/resultados/calibracion_wf.json", "w"), indent=1, ensure_ascii=False)
