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

from . import experimentos as EX, history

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
        if r.get("book") == "Pinnacle" and r.get("po") is not None and r.get("pu") is not None:      # el precio de DraftKings no cuenta como Pinnacle
            a, b = _imp(r["po"]), _imp(r["pu"]); r["pin"] = a / (a + b)
        M.setdefault(f"Jugadores de fútbol · {r['v']}", []).append(r)
    for r in _q(c, "SELECT model mk, p pm, p_ref pin, p_close close, y, created_at ts, version v FROM exp_preds WHERE y IS NOT NULL AND model<>?", (EX.FJB_MODEL,)):
        M.setdefault(f"{r['mk']} · {r['v']}", []).append(r)
    # fj-bayes-v1: «modelo base» = el modelo actual en el mismo momento, jugador y línea (fila ~control). g = partido: los jugadores
    # de un mismo partido no son independientes, así que el IC y el valor p se calculan por partido.
    for r in _q(c, "SELECT 'remates ' || e.line mk, e.p pm, e.p_ref pin, e.p_close close, e.y, e.created_at ts, e.version v, e.eid g, e.mu, b.mu mu_base, e.result res, b.p base "
                   "FROM exp_preds e LEFT JOIN exp_preds b ON b.model=e.model AND b.version=? AND b.league=e.league AND b.eid=e.eid AND b.pid=e.pid AND b.key=e.key AND b.line=e.line "
                   "WHERE e.model=? AND e.version=? AND e.y IS NOT NULL", (_control(), EX.FJB_MODEL, EX.FJB)):
        M.setdefault(f"{EX.FJB_MODEL} · {r['v']}", []).append(r)
    return M


def _control():
    from .futbol_jugadores import VERSION
    return VERSION + EX.FJB_CONTROL_SUF


def pendientes(c):
    """Predicciones experimentales ya registradas que esperan resultado, por modelo y versión (sin las filas de control)."""
    return {f"{r['m']} · {r['v']}": dict(n=r["n"], partidos=r["g"], con_pinnacle=r["pin"]) for r in
            _q(c, "SELECT model m, version v, COUNT(*) n, COUNT(DISTINCT eid) g, COUNT(p_ref) pin FROM exp_preds WHERE graded_at IS NULL AND version NOT LIKE ? GROUP BY 1,2", ("%" + EX.FJB_CONTROL_SUF,))}


def _por_grupo(d, g):
    """Diferencias sumadas por partido, ya divididas entre el tamaño medio: su media es la misma y cada partido cuenta como un solo bloque."""
    s = {}
    for x, k in zip(d, g): s[k] = s.get(k, 0.0) + x
    m = len(d) / len(s)
    return [v / m for v in s.values()]


def _dev(y, mu):
    mu = max(mu, 1e-6); return 2 * ((y * math.log(y / mu) if y > 0 else 0.0) - (y - mu))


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
    # promedio histórico walk-forward: tasa previa del mismo mercado (con prior 0.5 y peso 10)
    seen = {}
    for r in rows:
        k = r.get("mk"); s, n = seen.get(k, (0, 0)); r["hist"] = (s + 5) / (n + 10); seen[k] = (s + r["y"], n + 1)
    refs = (("Promedio histórico", "hist"), ("Pinnacle al predecir", "pin"), ("Pinnacle al cierre", "close"), ("Modelo base", "base"))
    for name, key in refs:
        R = [r for r in rows if r.get(key) is not None]
        if len(R) < 15: out["comparaciones"][name] = dict(n=len(R), nota="sin datos suficientes" if R else "no guardado para estos registros"); continue
        d = [(r["pm"] - r["y"]) ** 2 - (r[key] - r["y"]) ** 2 for r in R]
        if R[0].get("g") is not None:
            d = _por_grupo(d, [r["g"] for r in R])
            if len(d) < 5: out["comparaciones"][name] = dict(n=len(R), nota=f"sólo {len(d)} partidos: faltan para un intervalo"); continue
        lo, hi = _boot(d); bm = sum((r["pm"] - r["y"]) ** 2 for r in R) / len(R); br = sum((r[key] - r["y"]) ** 2 for r in R) / len(R)
        out["comparaciones"][name] = dict(n=len(R), brier_modelo=round(bm, 4), brier_ref=round(br, 4), mejora_pct=round((br - bm) / br * 100, 2) if br else None,
                                          logloss_modelo=round(sum(_ll(r["pm"], r["y"]) for r in R) / len(R), 4),
                                          logloss_ref=round(sum(_ll(r[key], r["y"]) for r in R) / len(R), 4),
                                          ic95=[round(lo, 5), round(hi, 5)], p=_pval(d))
    R = [r for r in rows if r.get("mu") is not None and r.get("mu_base") is not None and r.get("res") is not None]
    if R:            # misma métrica del experimento 27: devianza de Poisson de los remates esperados
        a, b = sum(_dev(r["res"], r["mu"]) for r in R) / len(R), sum(_dev(r["res"], r["mu_base"]) for r in R) / len(R)
        out["devianza"] = dict(n=len(R), partidos=len({r["g"] for r in R}), modelo=round(a, 4), base=round(b, 4), mejora_pct=round((b - a) / b * 100, 2) if b else None)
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
        r["siguiente_revision"] = next((u for u in UMBRALES if u > r["n"]), None)
    nuevas = []
    if write_reviews:
        with history._lock:
            c = history._open()
            c.execute("CREATE TABLE IF NOT EXISTS revisiones(modelo TEXT, umbral INTEGER, ts INTEGER, n INTEGER, veredicto TEXT, detalle TEXT, PRIMARY KEY(modelo, umbral))")
            for k, r in res.items():
                for u in UMBRALES:
                    if r["n"] >= u and not c.execute("SELECT 1 FROM revisiones WHERE modelo=? AND umbral=?", (k, u)).fetchone():
                        c.execute("INSERT INTO revisiones VALUES(?,?,?,?,?,?)", (k, u, now, r["n"], r["veredicto"], json.dumps(r["comparaciones"], ensure_ascii=False)))
                        nuevas.append(dict(modelo=k, umbral=u, n=r["n"], veredicto=r["veredicto"]))
            c.commit()
            hist = _q(c, "SELECT modelo, umbral, ts, n, veredicto FROM revisiones ORDER BY ts DESC LIMIT 100")
        p = os.environ.get("ALMACEN_REVISIONES")
        if p and nuevas:
            try: json.dump(nuevas, open(p, "w"), ensure_ascii=False)
            except Exception: pass
    else:
        hist = []
    return dict(modelos=res, pendientes=pend, revisiones=hist, nuevas=nuevas, umbrales=list(UMBRALES), now=now,
                criterio="Un modelo sólo «supera» si mejora a Pinnacle con Benjamini-Hochberg (q=0.10) e IC 95 % sin cruzar 0. Superar al promedio histórico no basta.")
