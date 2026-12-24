"""¿Qué respalda cada señal? Se mide contra el precio de Pinnacle, no contra 50 %, y se dice con cinco clases:

  Evidencia favorable      acierta MÁS de lo que ya decía Pinnacle, pasa la corrección por comparaciones múltiples y mejora el pronóstico fuera de muestra
  Evidencia desfavorable   acierta menos de lo que decía Pinnacle con la misma exigencia, o empeora el pronóstico fuera de muestra
  Evidencia insuficiente   menos de 200 lecturas o de 100 partidos: el margen de error es mayor que cualquier ventaja realista
  Sin mejora demostrable   hay muestra y no se separa de lo que ya decía el precio
  Posible error de datos   al quitar los registros defectuosos la lectura cambia de sentido: no se concluye nada

Un 55 % de acierto puede ser malo (si el precio decía 58 %) y un 46 % puede ser bueno (si decía 42 %): por eso la vara es lo esperado.
Sólo describe. Ningún módulo que decide picks lee esto (tests/test_evidencia.py lo comprueba) y ninguna clase cambia pesos ni bloqueos.
"""
from __future__ import annotations

import json
import math
import os

import numpy as np

from .odds import am_to_dec, am_to_prob

MIN_N, MIN_PARTIDOS, ALFA = 200, 100, .05
CLASES = {
    "favorable": ("Evidencia favorable", "Acierta más de lo que ya decía el precio y mejora el pronóstico con partidos que no había visto."),
    "desfavorable": ("Evidencia desfavorable", "Acierta menos de lo que ya decía el precio, o empeora el pronóstico con partidos que no había visto."),
    "insuficiente": ("Evidencia insuficiente", f"Menos de {MIN_N} lecturas o de {MIN_PARTIDOS} partidos: el margen de error es mayor que cualquier ventaja realista."),
    "sin_mejora": ("Sin mejora demostrable", "Hay muestra y no se separa de lo que ya decía el precio de Pinnacle."),
    "datos": ("Posible error de datos", "Al quitar los registros defectuosos la lectura cambia de sentido: no se concluye nada."),
}
GAN, PER = ("GANADO", "MEDIO_GANADO"), ("PERDIDO", "MEDIO_PERDIDO")
LAB = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "lab", "resultados", "evidencia.json")


def _json(x):
    try: d = json.loads(x) if isinstance(x, str) else x
    except ValueError: return {}
    return d if isinstance(d, dict) else {}


def clave(r):
    """Identidad de una apuesta: mercado, lado y línea."""
    m = str(r.get("market") or "").lower(); ln = r.get("line")
    return f"{m}|{r.get('selection') or r.get('side')}|{'' if ln is None or m == 'ml' else format(float(ln), 'g')}"


def propia(r):
    """¿Las señales guardadas son de ESTE pick? Hasta el 24-dic-2026 se guardaban las del pick principal en todos los picks del partido."""
    j = _json(r.get("signals_json"))
    if not j: return False
    if j.get("de"): return j["de"] == clave(r)
    a, b = j.get("p_final"), r.get("p_final")
    return a is not None and b is not None and abs(float(a) - float(b)) < 1e-6


def lecturas(r, exigir=True):
    """{señal: a_favor|en_contra|…} del pick; vacío si son de otro pick (con exigir=True)."""
    v = _json(r.get("signals_json")).get("verdicts")
    return v if isinstance(v, dict) and (not exigir or propia(r)) else {}


def cruzado(r):
    """La cuota guardada difiere más de 12 puntos de la probabilidad de referencia: la casa tenía los lados cruzados."""
    try: return abs(am_to_prob(float(r["odds"])) - float(r["p_nv"])) > .12
    except (KeyError, TypeError, ValueError): return False


# ---------------------------------------------------------------- estadística por partido
def _g(g): return np.unique(np.asarray(g), return_inverse=True)[1]


def media(x, g, var=0.0):
    """Media con IC 95 % y valor p, robustos a que un partido traiga varios picks. var = varianza mínima (binomial)."""
    x = np.asarray(x, float); n = len(x)
    if not n: return None, None, None
    D = np.bincount(_g(g), x - x.mean()); D0 = np.bincount(_g(g), x); m = float(x.mean())
    if len(D) < 8: return m, None, None
    se = math.sqrt(max((D ** 2).sum(), var)) / n; s0 = math.sqrt(max((D0 ** 2).sum(), var))
    return m, [m - 1.96 * se, m + 1.96 * se], (math.erfc(abs(x.sum()) / s0 / math.sqrt(2)) if s0 > 0 else None)


def bh(L, campo="p"):
    """Benjamini-Hochberg: valor p ajustado en `p_bh`."""
    M = sorted([x for x in L if x.get(campo) is not None], key=lambda x: x[campo]); prev = 1.0
    for i in range(len(M) - 1, -1, -1): prev = min(prev, M[i][campo] * len(M) / (i + 1)); M[i]["p_bh"] = round(prev, 4)
    return L


def _logit(p): p = np.clip(p, 1e-4, 1 - 1e-4); return np.log(p / (1 - p))
def _ll(p, y): p = np.clip(p, 1e-6, 1 - 1e-6); return -(y * np.log(p) + (1 - y) * np.log(1 - p))


def fuera_de_muestra(F, ini=.4, k=6, lam=10.0):
    """¿Corregir a Pinnacle con esta señal mejora el pronóstico de partidos POSTERIORES? F = [(ts, partido, p, y, s)], s ∈ {+1, 0, −1}.
    Cada ventana se ajusta sólo con partidos ya terminados. → cambio de pérdida logarítmica (negativo = mejora) con IC 95 %."""
    F = sorted(F); n = len(F)
    if n < 150 or sum(1 for f in F if f[4]) < 40: return None
    t, p, y, s = (np.array([f[i] for f in F], float) for i in (0, 2, 3, 4)); c = [int(n * (ini + (1 - ini) * i / k)) for i in range(k + 1)]; d, g = [], []
    for a, b in zip(c, c[1:]):
        tr = t[:a] + 6 * 3600 < t[a]; o, S, Y, w = _logit(p[:a][tr]), s[:a][tr], y[:a][tr], 0.0
        for _ in range(30):
            q = 1 / (1 + np.exp(-(o + S * w))); h = ((q * (1 - q)) * S * S).sum() + lam; e = ((S * (q - Y)).sum() + lam * w) / h; w -= e
            if abs(e) < 1e-10: break
        d.append(_ll(1 / (1 + np.exp(-(_logit(p[a:b]) + s[a:b] * w))), y[a:b]) - _ll(p[a:b], y[a:b])); g += [f[1] for f in F[a:b]]
    m, ic, pv = media(np.concatenate(d), g)
    return dict(n_prueba=len(g), delta=round(m, 5), ic95=[round(x, 5) for x in ic] if ic else None, p=round(pv, 4) if pv is not None else None)


def grupo(Z):
    """Z = [(partido, y, p)] → acierto contra lo esperado."""
    if not Z: return dict(n=0)
    y, p = np.array([z[1] for z in Z], float), np.array([z[2] for z in Z], float); m, ic, pv = media(y - p, [z[0] for z in Z], float((p * (1 - p)).sum())); f = lambda x: round(100 * float(x), 1)
    return dict(n=len(Z), partidos=len({z[0] for z in Z}), hit=int(y.sum()), pct=f(y.mean()), esperado=f(p.mean()), dif=f(m), dif_ic95=[f(a) for a in ic] if ic else None, p=round(pv, 4) if pv is not None else None)


def clasificar(m, fuera=None, todo=None):
    """Una de las cinco clases. m = medición limpia (con p_bh); fuera = resultado fuera de muestra; todo = la misma medición con los registros defectuosos."""
    ic, f, sig = m.get("dif_ic95"), (fuera or {}).get("ic95"), m.get("p_bh") is not None and m["p_bh"] < ALFA
    if todo and m.get("n") and todo.get("dif") is not None and m.get("dif") is not None and todo["n"] > m["n"] and todo["dif"] * m["dif"] < 0 and abs(todo["dif"] - m["dif"]) > 2: return "datos"
    if (m.get("n") or 0) < MIN_N or (m.get("partidos") or 0) < MIN_PARTIDOS or not ic: return "insuficiente"
    if sig and ic[0] > 0 and f and f[1] < 0: return "favorable"
    if (sig and ic[1] < 0) or (f and f[0] > 0): return "desfavorable"
    return "sin_mejora"


# ---------------------------------------------------------------- señales en los picks calificados
def _precio(R):
    """Cuota media, ROI y CLV del grupo de picks (sin importar qué dijo la señal)."""
    d = [am_to_dec(r["odds"]) for r in R if r.get("odds") is not None]; ug = [(float(r["units"]), _pid(r)) for r in R if r.get("units") is not None and r.get("odds") is not None]; cv = [(float(r["clv"]), _pid(r)) for r in R if r.get("clv") is not None and float(r["clv"]) > -900]; o = {}
    if d: o["cuota"] = round(sum(d) / len(d), 2)
    if ug: m, ic, _ = media(*zip(*ug)); o.update(roi=round(100 * m, 1), roi_ic95=[round(100 * x, 1) for x in ic] if ic else None)
    if cv: m, ic, _ = media(*zip(*cv)); o.update(clv=round(m, 2), clv_ic95=[round(x, 2) for x in ic] if ic else None)
    return o


def _pid(r): return f"{r.get('league')}|{r.get('eid')}" if r.get("eid") else f"#{r.get('id')}|{id(r)}"
def _ref(r):
    try: p = float(r.get("p_nv"))
    except (TypeError, ValueError): return None
    return p if 0 < p < 1 else None


def _laboratorio():
    """Exp. 32: las mismas señales en todos los partidos guardados, 3 h antes, sin elegir picks. {señal: {medición, fuera}}"""
    try: U = json.load(open(LAB, encoding="utf-8"))["universo"]
    except (OSError, ValueError, KeyError): return {}
    fu = {f["senal"]: f for f in U["ablacion"]["todos"]["filas"] if f["tipo"] == "agregar sólo ésta"}; o = {}
    for x in U["senales"]:
        if x["mercado"] == "todos": o[x["senal"]] = dict(n=x["n"], partidos=x.get("partidos") or x["n"], pct=x["acierto"], esperado=x["esperado"], dif=x["dif"], dif_ic95=x["dif_ic95"], p=x["p"], p_bh=x["p_bh"], roi=x["roi"], roi_ic95=x["roi_ic95"], cuota=x["cuota"], fuera={k: fu[x["senal"]][k] for k in ("delta", "ic95", "p")} if x["senal"] in fu else None)
    return o


def senales(rows, nombres):
    """Tabla de señales: en los picks (sólo lecturas propias) y en todos los partidos. La clase sale de la fuente con más partidos."""
    H = [r for r in rows if r.get("status") in GAN + PER]; acum = {}; base = [r for r in H if lecturas(r) and not cruzado(r) and _ref(r) is not None]
    for r in H:
        w = r["status"] in GAN; p = _ref(r); ok = propia(r) and not cruzado(r) and p is not None
        for k, x in lecturas(r, False).items():
            if x not in ("a_favor", "en_contra"): continue
            a = acum.setdefault(k, dict(todo=[], limpio=[], fav=[], con=[], n=0)); a["n"] += 1; s = x == "a_favor"
            z = (_pid(r), w == s, p if s else None if p is None else 1 - p)
            if p is not None: a["todo"].append(z)
            if ok: a["limpio"].append(z); a["fav" if s else "con"].append(r)
    T = [dict(key=k, name=nombres.get(k, k), excluidos=a["n"] - len(a["limpio"]), **grupo(a["limpio"]), _todo=grupo(a["todo"]), a_favor=dict(n=len(a["fav"]), **_precio(a["fav"])), en_contra=dict(n=len(a["con"]), **_precio(a["con"]))) for k, a in acum.items()]
    bh(T); lab = _laboratorio()
    for t in T:
        k = t["key"]; t["fuera"] = fuera_de_muestra([(r.get("start_ts") or 0, _pid(r), _ref(r), float(r["status"] in GAN), {"a_favor": 1, "en_contra": -1}.get(lecturas(r).get(k), 0)) for r in base])
        t["clase_picks"] = clasificar(t, t["fuera"], t.pop("_todo")); u = lab.get(k); t["todos"] = dict(u, clase=clasificar(u, u.get("fuera"))) if u else None
        c = t["todos"]["clase"] if u and t["clase_picks"] != "datos" and u["partidos"] >= (t.get("partidos") or 0) else t["clase_picks"]
        t.update(clase=c, verdict=CLASES[c][0], motivo=_motivo(t))
    return sorted(T, key=lambda t: -(t.get("n") or 0))


def _motivo(t):
    f = lambda x, d: f"{x['pct']:.1f} % contra {x['esperado']:.1f} % esperado en {x['n']} {d}"
    a = [f(t, "picks")] if t.get("n") else []
    if t.get("todos"): a.append(f(t["todos"], "partidos y mercados sin elegir"))
    if t.get("excluidos"): a.append(f"{t['excluidos']} lecturas fuera por ser de otro pick o de una cuota cruzada")
    return "; ".join(a) + "." if a else ""


def auditoria():
    """Resumen del experimento 32 para la página Errores (archivo del laboratorio, no se recalcula)."""
    try: L = json.load(open(LAB, encoding="utf-8")); P, C, M, N = L["precio"], L["causas"], L["mercados"], L["nba"]
    except (OSError, ValueError, KeyError): return None
    f = lambda x: {k: x.get(k) for k in ("n", "acierto", "esperado", "dif", "dif_ic95", "p", "p_bh", "roi", "roi_ic95", "cuota", "clv")}
    return dict(experimento=L["experimento"], base=L["base"], barras=C["explicacion"], precio=dict(n=P["auditados"], causas=[dict(causa=k, **v) for k, v in P["por_causa"].items()], ganados_igual=P["ganados_con_el_mismo_defecto"]["n"], variabilidad=P["variabilidad"]["todos_con_el_defecto"], unidades=P["costo_en_unidades"]),
                mercados=[dict(nombre=n, picks=f(M[k]["total"]), todos=M["todos_los_partidos"][k], azar=M[k]["azar"]["prob_de_un_roi_asi_o_peor"]) for k, n in (("futbol_ml_visitante", "Fútbol, ganador visitante"), ("nhl_spread_local", "NHL, hándicap local"))], peor_por_azar=M["peor_segmento_por_azar"],
                ablacion=dict(n=L["universo"]["ablacion"]["todos"]["n_prueba"], pinnacle=L["universo"]["ablacion"]["todos"]["logloss_pinnacle"], con_senales=L["universo"]["ablacion"]["todos"]["logloss_con_todas"], interacciones=dict(pares=L["interacciones"]["pares"], pasan=len(L["interacciones"]["pasan_bh"]))),
                nba=dict(despues={k: N["conocido_despues"][k] for k in ("rotaciones", "rol")}))
