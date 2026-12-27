"""Simulador NBA (nba-sim-v1, experimento 33). Partido por cuartos y jugadores dentro del mismo partido simulado.

Partido: cada cuarto sale de la proyección (margen y total) con el error MEDIDO por cuarto en 5,245 partidos de 2022-23 a 2025-26. Quien va ganando
por mucho afloja (efecto medido), los empates al final del 4.º cuarto ocurren con su frecuencia real (5.1 %) y hay prórroga hasta que alguien gana.
No simula posesión por posesión: hacerlo como si fueran independientes infla el margen (desviación ≈ 16 contra 13.8 real).
Jugadores: su media y dispersión son las de li-v1. Los minutos se reparten entre quienes sí juegan (240 por equipo, 265 con una prórroga), los titulares
juegan menos en palizas y sus estadísticas suben o bajan con los puntos de su equipo (elasticidades medidas en 94,753 jugador-partido). Así las
correlaciones salen del partido, no de un supuesto. La dispersión que ya explican esos factores se descuenta: la marginal sigue siendo la de li-v1.
El número de simulaciones se adapta: lotes de 10,000 hasta que el error estándar de las probabilidades sea menor que 0.3 puntos (tope 60,000).
Experimental: informa, no genera picks.
"""
from __future__ import annotations

import json
import math
import os

import numpy as np

VERSION = "nba-sim-v1"
_P = None
COMBO = dict(pr=("pts", "reb"), pa=("pts", "ast"), ar=("reb", "ast"), pra=("pts", "reb", "ast"), sb=("stl", "blk"))
BASE = ("pts", "reb", "ast", "fg3", "stl", "blk", "tov", "fga", "fg3a")


def params():
    global _P
    if _P is None: _P = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "datos", "nba_sim_v1.json"), encoding="utf-8"))
    return _P


# ------------------------------------------------------------------ partido
def partido(mar, tot, n, rng, sd=1.0):
    """mar: margen esperado del local; tot: total esperado; sd: factor de incertidumbre. → dict de arreglos enteros por simulación."""
    P = params()["partido"]; tot = tot - P["prorroga"] * P["ot_pts"]                          # el total esperado ya incluye los puntos de la prórroga
    dv = np.zeros(n); rt = np.zeros(n); H, A = np.zeros((4, n), int), np.zeros((4, n), int); hu, au = np.zeros(n), np.zeros(n)
    for q in range(4):
        s = P["reparto"][q]; m = s * mar + P["efecto"][q] * dv + rng.normal(0, P["sd_m"][q] * sd, n); e = P["rezago"][q] * rt + rng.normal(0, P["sd_t"][q], n); t = s * tot + e
        h, a = np.maximum((t + m) / 2, 6), np.maximum((t - m) / 2, 6)
        # enteros sin sesgo: se arrastra el sobrante del redondeo al cuarto siguiente
        hu, au = hu + h, au + a; H[q] = np.rint(hu); A[q] = np.rint(au); hu -= H[q]; au -= A[q]; dv = dv + m - s * mar; rt = rt + e
    d = (H - A).sum(0)
    # final cerrado: ±1 y ±2 terminan en empate más de lo que diría una curva suave
    for k, p in P["a_empate"].items():
        z = (np.abs(d) == int(k)) & (rng.random(n) < p); g = d * z; H[3] -= np.where(g > 0, g, 0); A[3] -= np.where(g < 0, -g, 0)
    rh, ra = H.sum(0), A.sum(0); fh, fa = rh.copy(), ra.copy(); ot = np.zeros(n, int)
    for _ in range(6):
        z = fh == fa
        if not z.any(): break
        k = int(z.sum()); m = rng.normal(mar * 5 / 48, P["ot_sd_m"], k); t = rng.normal(P["ot_pts"], 4.2, k); fh[z] += np.maximum(np.rint((t + m) / 2), 2).astype(int); fa[z] += np.maximum(np.rint((t - m) / 2), 2).astype(int); ot += z
    z = fh == fa; fh = fh + (z & (rng.random(n) < .5)); fa = fa + (fh == fa)
    return dict(h=fh, a=fa, q_h=H, q_a=A, ot=ot)


# ------------------------------------------------------------------ minutos: 240 por equipo
def entra(H, pid, team, ts, n=12):
    """Probabilidad de que un jugador DISPONIBLE entre a jugar: con qué frecuencia lo hizo en los últimos partidos en que estuvo disponible."""
    v = [H.estado(team, g[1], pid) for g in H.eq.get(team, []) if g[0] < ts][-n:]; v = [e for e in v if e != "fuera"]
    return (sum(e == "jugo" for e in v) + 1.6) / (len(v) + 2) if v else .7


def reparte(M, act, total=240.0):
    """M: minutos si juega (k); act: quién entra en cada simulación (k×n). → minutos por simulación.
    Medido (lab/nba_minutos240.py): cuando falta alguien, la rotación casi no crece y los minutos se van a la banca. Obligar a la rotación a sumar 240 la
    infla hasta 2.7 minutos por jugador. Por eso sólo se reparte la MITAD de lo que falta, con mucho más peso a quien juega poco; el resto lo toman
    jugadores sin historial, que no se proyectan."""
    m = M[:, None] * act; w = np.exp(-M / 7)[:, None] * act
    return np.where(act, np.clip(m + .5 * (total - m.sum(0)) * w / np.maximum(w.sum(0), 1e-6), 1.0, 42.0), 0.0)


def jugadores(P, lado, jug, rng, esperado):
    """P: partido(); jug: [{id, min, sd, entra, p_juega, stats: {s: (mu, r)}}]; esperado: puntos esperados del equipo. → {id: {stat: arreglo}} (−1 = no jugó)"""
    J = params()["jugadores"]; n = len(P["h"]); pts = P[lado]; F = np.clip(pts / max(esperado, 1), .55, 1.6); d = np.abs(P["h"] - P["a"]); out = {}
    ot = P["ot"] > 0; g = np.where(ot, "prorroga", np.where(d <= 8, "cerrado", np.where(d <= 17, "medio", np.where(d <= 27, "paliza", "palizon"))))
    base = np.array([max(j["min"], 1) for j in jug], float); act = np.array([rng.random(n) < j.get("p_juega", 1.0) * j.get("entra", 1.0) for j in jug]); MS = reparte(base, act); M = base
    for i, j in enumerate(jug):
        t = J["minutos"]["alto" if M[i] >= 28 else "medio" if M[i] >= 18 else "bajo"]; f = np.array([t[k] for k in ("cerrado", "medio", "paliza", "palizon", "prorroga")]); fm = f[np.select([g == "cerrado", g == "medio", g == "paliza", g == "palizon"], [0, 1, 2, 3], 4)]
        fm = fm / fm.mean(); vm = max((j.get("sd") or 4.0) * .55 / max(M[i], 6), .05); mu_ln = rng.normal(-vm * vm / 2, vm, n); min_s = np.clip(MS[i] * fm * np.exp(mu_ln), 0, 53); esc = min_s / base[i]; r = {"min": min_s}; ac = act[i]
        for s, (mu, disp) in j["stats"].items():
            el = J["elasticidad"].get(s, 0.0); Fe = np.clip(1 + el * (F - 1), .2, 2.5); lam = mu * esc * Fe / float(np.mean(Fe)); la = lam[ac] if ac.any() else lam; v = float(np.var(la) / max(np.mean(la) ** 2, 1e-9)); q = 1 / disp - v
            lam = np.maximum(lam, 1e-6)
            if q > .004: lam = lam * rng.gamma(1 / q, q, n)                             # lo que falta de dispersión para llegar a la de li-v1
            r[s] = rng.poisson(lam)
        for k, L in COMBO.items():
            if all(s in r for s in L): r[k] = sum(r[s] for s in L)
        if all(s in r for s in ("pts", "reb", "ast")):
            dd = sum((r[s] >= 10).astype(int) for s in ("pts", "reb", "ast", "stl", "blk") if s in r); r["dd"], r["td"] = (dd >= 2).astype(int), (dd >= 3).astype(int)
        out[j["id"]] = {k: np.where(ac, v, -1) for k, v in r.items()}                       # −1 = no jugó: ese prop se cancela
    return out


# ------------------------------------------------------------------ lectura
def pmas(v, linea):
    """→ (P más, P menos, P empate) sin contar simulaciones en que el jugador no juega."""
    v = v[v >= 0]
    if not len(v): return None
    return float((v > linea).mean()), float((v < linea).mean()), float((v == linea).mean())


def justa(p, push=0.0): return round((1 - push) / p, 3) if p > 0 else None


def resumen_simple(v):
    """Igual que resumen(), para margen y puntos del partido (el margen sí puede ser negativo)."""
    q = np.percentile(v, [10, 25, 50, 75, 90]); return dict(media=float(v.mean()), sd=float(v.std()), p10=float(q[0]), p25=float(q[1]), mediana=float(q[2]), p75=float(q[3]), p90=float(q[4]))


def resumen(v):
    v = v[v >= 0]; q = np.percentile(v, [10, 25, 50, 75, 90]) if len(v) else [None] * 5
    return dict(media=round(float(v.mean()), 2), sd=round(float(v.std()), 2), p10=float(q[0]), p25=float(q[1]), mediana=float(q[2]), p75=float(q[3]), p90=float(q[4])) if len(v) else None


def simular(mar, tot, equipos=None, sd=1.0, seed=1, lote=10000, tope=60000, tol=.003, lineas=None):
    """equipos: {"h": [jugadores], "a": [...]}. lineas: probabilidades extra a vigilar [(id, stat, línea)]. → dict con simulaciones, jugadores y n."""
    rng = np.random.default_rng(seed); L, Js = [], {"h": [], "a": []}; n = 0
    while n < tope:
        p = partido(mar, tot, lote, rng, sd); L.append(p); n += lote
        for l in ("h", "a"):
            if equipos and equipos.get(l): Js[l].append(jugadores(p, l, equipos[l], rng, (tot + mar) / 2 if l == "h" else (tot - mar) / 2))
        if math.sqrt(.25 / n) < tol: break
    P = {k: np.concatenate([p[k] for p in L], axis=-1) for k in L[0]}; J = {}
    for l in Js:
        for i in (Js[l][0] if Js[l] else {}): J[i] = {k: np.concatenate([x[i][k] for x in Js[l]]) for k in Js[l][0][i]}
    return dict(partido=P, jugadores=J, n=n, error=round(100 * math.sqrt(.25 / n), 2))


def mercados(P, lineas=None):
    """Mercados del partido y por periodo con empate (push) aparte. lineas: dict(hcp=…, total=…, th=…, ta=…) reales; si faltan, se usa la media."""
    h, a = P["h"], P["a"]; m, t = h - a, h + a; L = lineas or {}; med = lambda v: math.floor(float(np.median(v))) + .5; out = []
    pon = lambda mk, sel, lin, p, push=0.0: out.append(dict(mercado=mk, seleccion=sel, linea=lin, p=round(p, 4), empate=round(push, 4), justa=justa(p, push)))
    pon("Ganador", "local", None, float((m > 0).mean())); pon("Ganador", "visita", None, float((m < 0).mean()))
    c = L.get("hcp") if L.get("hcp") is not None else -med(m)                       # hándicap del local
    for x in (c - 3, c, c + 3): pon("Hándicap", "local", x, float((m + x > 0).mean()), float((m + x == 0).mean())); pon("Hándicap", "visita", -x, float((m + x < 0).mean()), float((m + x == 0).mean()))
    T = L.get("total") if L.get("total") is not None else med(t)
    for x in (T - 5, T, T + 5): pon("Total", "más", x, float((t > x).mean()), float((t == x).mean())); pon("Total", "menos", x, float((t < x).mean()), float((t == x).mean()))
    for k, v, n in (("th", h, "local"), ("ta", a, "visita")):
        x = L.get(k) if L.get(k) is not None else med(v); pon("Puntos del equipo", n + " más", x, float((v > x).mean()), float((v == x).mean())); pon("Puntos del equipo", n + " menos", x, float((v < x).mean()), float((v == x).mean()))
    qh, qa = P["q_h"], P["q_a"]
    for n, i in (("1.er cuarto", [0]), ("2.º cuarto", [1]), ("3.er cuarto", [2]), ("4.º cuarto", [3]), ("1.ª mitad", [0, 1]), ("2.ª mitad", [2, 3])):
        x, y = qh[i].sum(0), qa[i].sum(0); u, w = x - y, x + y; l = med(w); pon(n + " · ganador", "local", None, float((u > 0).mean()), float((u == 0).mean())); pon(n + " · ganador", "visita", None, float((u < 0).mean()), float((u == 0).mean()))
        pon(n + " · total", "más", l, float((w > l).mean()), float((w == l).mean())); pon(n + " · total", "menos", l, float((w < l).mean()), float((w == l).mean()))
    for r, (lo, hi) in (("por 1 a 5", (1, 5)), ("por 6 a 10", (6, 10)), ("por 11 o más", (11, 99))):
        pon("Margen de victoria", "local " + r, None, float(((m >= lo) & (m <= hi)).mean())); pon("Margen de victoria", "visita " + r, None, float(((-m >= lo) & (-m <= hi)).mean()))
    pon("Prórroga", "sí", None, float((P["ot"] > 0).mean())); return out


def conjunta(S, piernas):
    """Probabilidad conjunta de varias selecciones del MISMO partido. piernas: [("jug", id, stat, "mas"|"menos", línea) | ("total", "mas", x) | ("hcp", "h"|"a", x)]"""
    P = S["partido"]; k = np.ones(len(P["h"]), bool); sep = 1.0
    for g in piernas:
        if g[0] == "jug": v = S["jugadores"][g[1]][g[2]]; b = (v > g[4]) if g[3] == "mas" else (v < g[4]) & (v >= 0)
        elif g[0] == "total": v = P["h"] + P["a"]; b = v > g[2] if g[1] == "mas" else v < g[2]
        else: d = P["h"] - P["a"]; b = (d + g[2] > 0) if g[1] == "h" else (-d + g[2] > 0)
        k &= b; sep *= float(b.mean())
    p = float(k.mean()); return dict(p=round(p, 4), independiente=round(sep, 4), justa=justa(p), n=int(len(k)), error=round(math.sqrt(max(p * (1 - p), 1e-9) / len(k)), 4))
