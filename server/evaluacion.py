"""Evaluación automática y permanente de todos los modelos en seguimiento (Fase 10 de la segunda fase, «validación permanente»).

En cada corrida del sitio:
  1. Junta los registros de antes del partido de cada modelo y versión (cc_preds, pm_preds, fj_preds, exp_preds, sim_preds).
  2. Compara cada uno contra TODO lo que haya guardado para ese registro, en el mismo orden de exigencia:
       · promedio histórico (tasa de acierto previa del mismo mercado, sólo con registros anteriores: walk-forward)
       · Pinnacle en el momento de la predicción (p_pin) y al cierre (close_p)
       · modelo base de la misma tabla cuando existe (p. ej. el modelo genérico frente al de oportunidades de TD)
     con Brier, log-loss, IC 95 % bootstrap de la diferencia y Benjamini-Hochberg sobre todas las comparaciones.
  3. Cuando un modelo cruza 150, 300, 600 o 1200 calificados, deja una REVISIÓN fechada (tabla revisiones) con el veredicto
     y la escribe en ALMACEN_REVISIONES para que el workflow avise (issue + celular). Nadie tiene que pedirla.
Veredicto «supera» sólo si pasa BH, el IC no cruza 0 y es contra Pinnacle (no basta con superar al promedio).
Consenso de casas y cuota de apertura no están guardados por registro en estas tablas: se dice así, no se estima.
"""
from __future__ import annotations

import json
import math
import os
import random
import time

from . import history

UMBRALES = (150, 300, 600, 1200)


def _q(c, sql, a=()):
    try:
        cur = c.execute(sql, a)
    except Exception:
        return []
    cols = [d[0] for d in cur.description]
    return [dict(zip(cols, r)) for r in cur.fetchall()]


def _imp(am):
    am = int(am); return (-am / (-am + 100)) if am < 0 else (100 / (am + 100))


def fuentes(c):
    """-> {nombre: lista de registros dict(pm, y, ts, mk, pin, close, base)} por modelo y versión."""
    M = {}
    cols = {r["name"] for r in _q(c, "PRAGMA table_info(cc_preds)")}
    vcol = "COALESCE(version,'cc-v1')" if "version" in cols else "CASE WHEN mkt='hcp' THEN 'cc-hcp-#70' ELSE 'cc-v1' END"
    for r in _q(c, "SELECT kind, mkt, p_model pm, p_pin pin, close_p close, CASE result WHEN 'over' THEN 1 WHEN 'under' THEN 0 END y, created_at ts, "
                   f"{vcol} v FROM cc_preds WHERE status='CALIFICADO' AND result IN ('over','under')"):
        M.setdefault(f"{'Córners' if r['kind'] == 'corners' else 'Tarjetas'} · {r['v']}", []).append(dict(r, mk=r["mkt"]))
    for r in _q(c, "SELECT key mk, p_model pm, p_model2 pm2, p_pin pin, close_p close, CASE result WHEN 'over' THEN 1 WHEN 'under' THEN 0 END y, created_at ts "
                   "FROM pm_preds WHERE status='CALIFICADO' AND result IN ('over','under')"):
        M.setdefault("Props NFL · pm-v1", []).append(r)
        if r.get("pm2") is not None:
            M.setdefault("Anotar TD (oportunidades) · pm-td-#70", []).append(dict(r, pm=r["pm2"], base=r["pm"]))
    for r in _q(c, "SELECT stat mk, p_over pm, price_over po, price_under pu, book, y, created_at ts, version v FROM fj_preds WHERE y IS NOT NULL"):
        if r.get("book") == "Pinnacle" and r.get("po") is not None and r.get("pu") is not None:
            # el precio que hoy se guarda aquí es de DraftKings: no cuenta como Pinnacle
            a, b = _imp(r["po"]), _imp(r["pu"]); r["pin"] = a / (a + b)
        M.setdefault(f"Jugadores de fútbol · {r['v']}", []).append(r)
    ecols = {r["name"] for r in _q(c, "PRAGMA table_info(exp_preds)")}
    bcol = "p_base" if "p_base" in ecols else "NULL"          # fj-bayes-v1: probabilidad del modelo actual en el mismo registro
    for r in _q(c, f"SELECT model mk, key k, line ln, eid, pid, p pm, p_ref pin, p_close close, {bcol} base, y, created_at ts, version v FROM exp_preds WHERE y IS NOT NULL"):
        name = f"{r['mk']} · {r['v']}"
        if str(r["v"]).startswith("li-"): r["mk"], r["g"], r["u"] = r["k"], r["eid"], (r["eid"], r["pid"])      # props NBA: un partido = un dato
        if str(r["v"]).startswith("fj-"):
            r["mk"] = f"{r['k']} {r['ln']}"                       # fútbol: promedio histórico por línea (0.5 / 1.5 / 2.5)
            r["g"], r["u"] = r["eid"], (r["eid"], r["pid"])       # 3 líneas del mismo jugador y 22 jugadores del mismo partido no son datos independientes
        M.setdefault(name, []).append(r)
    return M


def pendientes(c):
    """Predicciones experimentales ya registradas que esperan resultado, por modelo y versión."""
    return {f"{r['m']} · {r['v']}": dict(n=r["n"], partidos=r["g"], con_pinnacle=r["pin"]) for r in
            _q(c, "SELECT model m, version v, COUNT(*) n, COUNT(DISTINCT eid) g, COUNT(p_ref) pin FROM exp_preds WHERE graded_at IS NULL GROUP BY 1,2")}


def _por_grupo(d, g):
    """Suma las diferencias de cada partido (divididas entre el tamaño medio): la media es la misma y cada partido cuenta como un solo dato."""
    s = {}
    for x, k in zip(d, g): s[k] = s.get(k, 0.0) + x
    m = len(d) / len(s)
    return [v / m for v in s.values()]


def _boot(d, n=1000, seed=5):
    if len(d) < 2: return None, None
    rnd = random.Random(seed); m = []
    for _ in range(n):
        s = [d[rnd.randrange(len(d))] for _ in d]; m.append(sum(s) / len(s))
    m.sort(); return m[int(0.025 * n)], m[int(0.975 * n)]


def _pval(d):
    n = len(d)
    if n < 2: return 1.0
    mu = sum(d) / n; sd = (sum((x - mu) ** 2 for x in d) / (n - 1)) ** 0.5
    if not sd: return 0.0 if mu < 0 else 1.0
    return 0.5 * math.erfc(-(mu / (sd / math.sqrt(n))) / math.sqrt(2))      # H1: modelo mejor (diferencia de Brier < 0)


def _ll(p, y):
    p = min(max(p, 1e-6), 1 - 1e-6); return -(y * math.log(p) + (1 - y) * math.log(1 - p))


def comparar(rows):
    rows = sorted([r for r in rows if r.get("pm") is not None and r.get("y") is not None], key=lambda r: r.get("ts") or 0)
    out = dict(n=len(rows), comparaciones={})
    if not rows: return out
    por_partido = rows[0].get("g") is not None
    if por_partido: out["jugadores"], out["partidos"] = len({r["u"] for r in rows}), len({r["g"] for r in rows})
    # promedio histórico walk-forward: tasa previa del mismo mercado (con prior 0.5 y peso 10)
    seen = {}
    for r in rows:
        k = r.get("mk"); s, n = seen.get(k, (0, 0)); r["hist"] = (s + 5) / (n + 10); seen[k] = (s + r["y"], n + 1)
    refs = (("Promedio histórico", "hist"), ("Pinnacle al predecir", "pin"), ("Pinnacle al cierre", "close"), ("Modelo base", "base"))
    for name, key in refs:
        R = [r for r in rows if r.get(key) is not None]
        if len(R) < 15: out["comparaciones"][name] = dict(n=len(R), nota="sin datos suficientes" if R else "no guardado para estos registros"); continue
        d = [(r["pm"] - r["y"]) ** 2 - (r[key] - r["y"]) ** 2 for r in R]
        if por_partido:
            d = _por_grupo(d, [r["g"] for r in R])
            if len(d) < 5: out["comparaciones"][name] = dict(n=len(R), nota=f"sólo {len(d)} partido{'s' if len(d) > 1 else ''}: faltan para un intervalo"); continue
        lo, hi = _boot(d); bm = sum((r["pm"] - r["y"]) ** 2 for r in R) / len(R); br = sum((r[key] - r["y"]) ** 2 for r in R) / len(R)
        out["comparaciones"][name] = dict(n=len(R), brier_modelo=round(bm, 4), brier_ref=round(br, 4), mejora_pct=round((br - bm) / br * 100, 2) if br else None,
                                          logloss_modelo=round(sum(_ll(r["pm"], r["y"]) for r in R) / len(R), 4),
                                          logloss_ref=round(sum(_ll(r[key], r["y"]) for r in R) / len(R), 4),
                                          ic95=[round(lo, 5), round(hi, 5)], p=_pval(d))
    for name in ("Consenso de casas", "Cuota de apertura"):
        out["comparaciones"][name] = dict(nota="no se guarda por registro en esta tabla (no se estima)")
    return out


def run(now=None, write_reviews=True):
    now = int(now or time.time())
    with history._lock:
        c = history._open()
        if c is None: return {}
        M = fuentes(c); pend = pendientes(c)
    res = {k: comparar(v) for k, v in M.items()}
    tests = [(k, ref, x["p"]) for k, r in res.items() for ref, x in r["comparaciones"].items() if "p" in x]
    t = sorted(tests, key=lambda z: z[2]); kmax = 0
    for i, (_, _, p) in enumerate(t, 1):
        if p <= 0.10 * i / len(t): kmax = i
    ok = {(a, b) for a, b, _ in t[:kmax]}
    for k, r in res.items():
        for ref, x in r["comparaciones"].items():
            if "p" not in x: continue
            x["bh_pasa"] = (k, ref) in ok; x["supera"] = bool(x["bh_pasa"] and x["ic95"][1] < 0); x["p"] = round(x["p"], 5)
        pin = r["comparaciones"].get("Pinnacle al predecir", {})
        r["veredicto"] = ("supera a Pinnacle (con BH e IC)" if pin.get("supera") else
                          "peor que Pinnacle" if pin.get("ic95") and pin["ic95"][0] > 0 else
                          "sin diferencia demostrada con Pinnacle" if pin.get("n") else
                          "sin precio de Pinnacle para comparar")
        r["siguiente_revision"] = next((u for u in UMBRALES if u > r.get("jugadores", r["n"])), None)      # fútbol: cuenta jugadores, no líneas
    nuevas = []
    if write_reviews:
        with history._lock:
            c = history._open()
            c.execute("CREATE TABLE IF NOT EXISTS revisiones(modelo TEXT, umbral INTEGER, ts INTEGER, n INTEGER, veredicto TEXT, detalle TEXT, PRIMARY KEY(modelo, umbral))")
            for k, r in res.items():
                alta = None      # si de golpe cruza varios umbrales se registran todos, pero se avisa una sola vez (el más alto)
                for u in UMBRALES:
                    if r.get("jugadores", r["n"]) >= u and not c.execute("SELECT 1 FROM revisiones WHERE modelo=? AND umbral=?", (k, u)).fetchone():
                        c.execute("INSERT INTO revisiones VALUES(?,?,?,?,?,?)", (k, u, now, r["n"], r["veredicto"], json.dumps(r["comparaciones"], ensure_ascii=False)))
                        alta = dict(modelo=k, umbral=u, n=r["n"], veredicto=r["veredicto"])
                if alta: nuevas.append(alta)
            c.commit()
            hist = _q(c, "SELECT modelo, umbral, ts, n, veredicto FROM revisiones ORDER BY ts DESC LIMIT 100")
        p = os.environ.get("ALMACEN_REVISIONES")
        if p and nuevas:
            try:
                prev = json.load(open(p)) if os.path.exists(p) else []          # la vigilancia puede haber escrito antes en la misma corrida
                json.dump(prev + nuevas, open(p, "w"), ensure_ascii=False)
            except Exception: pass
    else:
        hist = []
    return dict(modelos=res, pendientes=pend, revisiones=hist, nuevas=nuevas, umbrales=list(UMBRALES), now=now,
                criterio="Un modelo sólo «supera» si mejora a Pinnacle con Benjamini-Hochberg (q=0.10) e IC 95 % sin cruzar 0. Superar al promedio histórico no basta.")
