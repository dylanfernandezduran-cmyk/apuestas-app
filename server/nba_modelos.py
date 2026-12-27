"""Los 24 modelos NBA de partido completo, CONGELADOS (nba-v1, experimento 33) y calculados sin dependencias de aprendizaje automático.

lab/nba_exportar.py los entrena y los deja como números en datos/nba_modelos_v1.json.gz (coeficientes y árboles); aquí sólo se evalúan. Una prueba
comprueba que dan lo mismo que scikit-learn, XGBoost, LightGBM y CatBoost. Ninguno se reentrena solo: una versión nueva se llama nba-v2.
Resultado fuera de muestra (4,648 partidos): ninguno le gana al precio del mercado. Se registran antes de cada partido para comprobarlo de verdad.
«Mercado» = usa momios (M01, M02, M22). «Deportivo» = no los ve nunca (los demás).
"""
from __future__ import annotations

import gzip
import json
import math
import os

import numpy as np

VERSION = "nba-v1"
_M = None
NOMBRES = {"M01": "Pinnacle sin margen", "M02": "Consenso de casas", "M03": "Elo", "M04": "Elo + disponibilidad", "M05": "Logística", "M06": "Ridge", "M07": "Bosque aleatorio", "M08": "Extra Trees", "M09": "XGBoost", "M10": "LightGBM",
           "M11": "CatBoost", "M12": "Bayes ingenuo", "M13": "Red neuronal", "M14": "Kalman", "M15": "Bayesiano jerárquico", "M16": "Cuatro factores", "M17": "Posesiones", "M18": "Jugadores disponibles", "M19": "Impacto de bajas",
           "M20": "Rotaciones", "M21": "Monte Carlo", "M22": "Movimiento de mercado", "M23": "Mezcla ponderada", "M24": "Apilado"}
MERCADO = ("M01", "M02", "M22")

fi = lambda z: .5 * (1 + math.erf(z / math.sqrt(2)))
sg = lambda z: 1 / (1 + math.exp(-max(-30, min(30, z))))
lg = lambda p: math.log(min(max(p, .01), .99) / (1 - min(max(p, .01), .99)))


def ppf(p):
    from statistics import NormalDist
    return NormalDist().inv_cdf(min(max(p, 1e-6), 1 - 1e-6))


def modelos():
    global _M
    if _M is None:
        with gzip.open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "datos", "nba_modelos_v1.json.gz"), "rt", encoding="utf-8") as f: _M = json.load(f)
    return _M


def lineal(m, x):
    z = [max(-5, min(5, (x[v] - a) / b)) for v, a, b in zip(m["vars"], m["media"], m["desv"])]; return m["b0"] + sum(b * v for b, v in zip(m["b"], z))


def bosque(m, x):
    """Suma (o promedio) de árboles guardados en arreglos planos: nodo → (variable, corte, izquierda, derecha, valor)."""
    v = [float(np.float32(x[k])) if m["f32"] else float(x[k]) for k in m["vars"]]; t = 0.0
    if m["tipo"] == "simetrico":
        for f, c, h in m["arboles"]:
            i = 0
            for b, (a, q) in enumerate(zip(f, c)): i |= int(v[a] > q) << b
            t += h[i]
    else:
        for f, c, iz, de, h in m["arboles"]:
            n = 0
            while f[n] >= 0: n = iz[n] if v[f[n]] <= c[n] else de[n]
            t += h[n]
    return m["base"] + (t / len(m["arboles"]) if m["tipo"] == "promedio" else t)


def _red(m, x):
    z = np.array([max(-5, min(5, (x[v] - a) / b)) for v, a, b in zip(m["vars"], m["media"], m["desv"])]); return m["escala"] * float(np.mean([float((np.maximum(z @ np.array(W1) + np.array(b1), 0) @ np.array(W2) + np.array(b2))[0]) for W1, b1, W2, b2 in m["redes"]]))


def _nb(m, x):
    z = [max(-5, min(5, (x[v] - a) / b)) for v, a, b in zip(m["vars"], m["media"], m["desv"])]; L = [math.log(m["previa"][k]) - .5 * sum(math.log(2 * math.pi * s) + (v - t) ** 2 / s for v, t, s in zip(z, m["theta"][k], m["var"][k])) for k in (0, 1)]; return sg(L[1] - L[0])


def predecir(x, mercado=None):
    """x: Motor.variables(). mercado: dict(pin=…, consenso=…, apertura=…) con probabilidades sin margen del local, o None.
    → {id: dict(p=prob. del local, mu=margen esperado o None)}. Lo que no se puede calcular no aparece: nunca se rellena."""
    G = modelos(); L = G["lineales"]; x = dict(x, pos_dif=x["pos_h"] - x["pos_a"]); r = {}; c = lambda p: min(max(p, .01), .99)
    for k, m in L.items():
        mu = lineal(m, x); s = m["sd"]
        if k == "M14": s = math.sqrt(s * s + max(x["kal_v"] - m["v0"], -20))
        if k == "M15": s = math.sqrt(s * s + max(x["bay_v"] - m["v0"], -20))
        r[k] = dict(p=c(fi(mu / s)), mu=mu)
    s0 = L["M06"]["sd"]; p = c(sg(lineal(G["logistica"], x))); r["M05"] = dict(p=p, mu=s0 * ppf(p)); p = c(_nb(G["nb"], x)); r["M12"] = dict(p=p, mu=s0 * ppf(p)); mu = _red(G["red"], x); r["M13"] = dict(p=c(fi(mu / G["red"]["sd"])), mu=mu)
    for k, m in G["arboles"].items(): mu = bosque(m, x); r[k] = dict(p=c(fi(mu / s0)), mu=mu)
    Z = [lg(r[k]["p"]) for k in G["mezcla"]["ids"]]; p = c(sg(sum(w * z for w, z in zip(G["mezcla"]["pesos"], Z)))); r["M23"] = dict(p=p, mu=s0 * ppf(p)); p = c(sg(G["apilado"]["b0"] + sum(w * z for w, z in zip(G["apilado"]["b"], Z)))); r["M24"] = dict(p=p, mu=s0 * ppf(p))
    for k, (a, b) in G["platt"].items():                                  # calibración final; la mezcla y el apilado usan las probabilidades sin calibrar
        if k in r: r[k]["p"] = c(sg(a + b * lg(r[k]["p"])))
    q = mercado or {}
    if q.get("pin"): r["M01"] = dict(p=q["pin"], mu=None)
    if q.get("consenso"): r["M02"] = dict(p=q["consenso"], mu=None)
    if q.get("pin") and q.get("apertura"): b = G["movimiento"]; r["M22"] = dict(p=c(sg(b[0] + b[1] * lg(q["pin"]) + b[2] * (lg(q["pin"]) - lg(q["apertura"])))), mu=None)
    return dict(sorted(r.items()))


def monte_carlo(mu, tot, semilla, n=20000):
    """M21: proporción de simulaciones de nba_sim que gana el local, centradas en el margen de Ridge y el total propio."""
    from . import nba_sim as S
    P = S.partido(mu, tot, n, np.random.default_rng(semilla)); return dict(p=min(max(float((P["h"] > P["a"]).mean()), .01), .99), mu=mu)


def total(x):
    """Total de puntos esperado y su desviación (Ridge sobre el bayesiano)."""
    m = modelos()["total"]; return x["pts_bay"] + lineal(m, x), m["sd"]
