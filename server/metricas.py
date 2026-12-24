"""Métricas completas del récord (Fase 11) y seguimiento prospectivo (Fase 10).

Separa el rendimiento por TIPO de decisión, que no se deben mezclar:
  · comparación de precios   — picks «valor» (precio de una casa contra el justo de Pinnacle) y props con valor
  · probabilidad del mercado — picks «seguro» e «inclinación» (la probabilidad es la de Pinnacle; no hay ventaja de precio)
  · mercados experimentales  — mercados extra (mitades, cuartos, doble oportunidad…) contra Pinnacle
  · modelos propios          — registros prospectivos del modelo vs Pinnacle (córners/tarjetas, props NFL, jugadores de fútbol)
  · simulaciones             — mercados derivados del Monte Carlo (sim_preds)
Desgloses del récord por liga, mercado, base, rango de momio y rango de probabilidad, con IC 95 %; curva de calibración;
ventanas móviles y estabilidad temporal; y una auditoría de las fórmulas (unidades/ROI, EV, CLV, liquidación) recalculadas
desde cero contra lo guardado.
"""
from __future__ import annotations

import math
import time

from . import history
from .odds import am_to_dec, am_to_prob

DONE = ("GANADO", "PERDIDO", "PUSH", "MEDIO_GANADO", "MEDIO_PERDIDO")


def _q(sql, a=()):
    with history._lock:
        c = history._open()
        if c is None: return []
        try:
            cur = c.execute(sql, a)
        except Exception:
            return []
        cols = [d[0] for d in cur.description]
        return [dict(zip(cols, r)) for r in cur.fetchall()]


def _tables():
    return {r["name"] for r in _q("SELECT name FROM sqlite_master WHERE type='table'")}


def _units(status, odds):
    if odds is None or status not in DONE: return None
    d = am_to_dec(int(odds)) - 1
    return {"GANADO": d, "MEDIO_GANADO": d / 2, "PUSH": 0.0, "MEDIO_PERDIDO": -0.5, "PERDIDO": -1.0}[status]


def wilson(w, n):
    if not n: return None, None
    p = w / n; z = 1.96; den = 1 + z * z / n
    c = (p + z * z / (2 * n)) / den; h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / den
    return round((c - h) * 100, 1), round((c + h) * 100, 1)


def stat(rows):
    """rows: [dict(status, odds, clv)] -> n, G-P, % con IC (Wilson), unidades, ROI con IC (t), CLV medio."""
    u = [x for x in (_units(r["status"], r.get("odds")) for r in rows) if x is not None]
    W = sum(1 for r in rows if r["status"] in ("GANADO", "MEDIO_GANADO")); L = sum(1 for r in rows if r["status"] in ("PERDIDO", "MEDIO_PERDIDO"))
    n = len(u); roi = (sum(u) / n * 100) if n else None
    sd = (sum((x - sum(u) / n) ** 2 for x in u) / (n - 1)) ** 0.5 if n > 1 else None
    h = 1.96 * sd / n ** 0.5 * 100 if sd is not None else None
    lo, hi = wilson(W, W + L)
    clv = [r["clv"] for r in rows if r.get("clv") is not None]
    return dict(n=len(rows), W=W, L=L, acierto=(round(W / (W + L) * 100, 1) if W + L else None), acierto_ic=[lo, hi],
                unidades=round(sum(u), 2), roi=(round(roi, 1) if roi is not None else None),
                roi_ic=([round(roi - h, 1), round(roi + h, 1)] if h is not None else None),
                clv=(round(sum(clv) / len(clv), 2) if clv else None), clv_n=len(clv))


def _band_odds(o):
    if o is None: return "sin momio"
    for a, b, lab in ((-10000, -250, "≤ −250"), (-250, -150, "−250 a −151"), (-150, -110, "−150 a −111"), (-110, 100, "−110 a +99"),
                      (100, 150, "+100 a +149"), (150, 100000, "≥ +150")):
        if a <= o < b: return lab
    return "otro"


def _band_p(p):
    if p is None: return "sin prob."
    for a, b in ((0, .4), (.4, .5), (.5, .55), (.55, .6), (.6, .7), (.7, 1.01)):
        if a <= p < b: return f"{int(a * 100)}-{int(min(b, 1) * 100)} %"
    return "otro"


def calibration(rows, key="p_final", bins=(0, .4, .45, .5, .55, .6, .65, .7, .8, 1.01)):
    out = []
    for a, b in zip(bins[:-1], bins[1:]):
        g = [r for r in rows if r.get(key) is not None and a <= r[key] < b and r["status"] in ("GANADO", "PERDIDO")]
        if len(g) < 5: continue
        out.append(dict(rango=f"{int(a * 100)}-{int(min(b, 1) * 100)}", n=len(g), pred=round(sum(r[key] for r in g) / len(g) * 100, 1),
                        real=round(sum(1 for r in g if r["status"] == "GANADO") / len(g) * 100, 1)))
    return out


def rolling(rows, window=50):
    """Ventanas móviles (cada `window` picks en orden de juego) y por semana: unidades, ROI y CLV."""
    rs = sorted([r for r in rows if r["status"] in DONE], key=lambda r: r["start_ts"] or 0)
    win = []
    for i in range(window, len(rs) + 1, max(1, window // 2)):
        s = stat(rs[i - window:i]); win.append(dict(hasta=time.strftime("%Y-%m-%d", time.gmtime(rs[i - 1]["start_ts"])), roi=s["roi"], clv=s["clv"], n=s["n"]))
    wk = {}
    for r in rs: wk.setdefault(time.strftime("%G-S%V", time.gmtime(r["start_ts"])), []).append(r)
    semanas = [dict(semana=k, **{x: stat(v)[x] for x in ("n", "unidades", "roi", "clv")}) for k, v in sorted(wk.items())]
    half = len(rs) // 2
    est = dict(primera_mitad=stat(rs[:half]), segunda_mitad=stat(rs[half:])) if len(rs) >= 40 else None
    return dict(ventanas=win, semanas=semanas, estabilidad=est, ventana=window)


def prospectivo():
    """Seguimiento de modelos en evaluación: modelo vs Pinnacle (Brier y log-loss), n, estado frente a 150 calificados."""
    T = _tables(); out = {}
    def summ(name, rows, version):
        rows = [r for r in rows if r["pm"] is not None and r["pp"] is not None and r["y"] is not None]
        if not rows: out[name] = dict(n=0, version=version, estado="sin calificados"); return
        def ll(p, y): p = min(max(p, 1e-6), 1 - 1e-6); return -(y * math.log(p) + (1 - y) * math.log(1 - p))
        n = len(rows)
        bm = sum((r["pm"] - r["y"]) ** 2 for r in rows) / n; bp = sum((r["pp"] - r["y"]) ** 2 for r in rows) / n
        lm = sum(ll(r["pm"], r["y"]) for r in rows) / n; lp = sum(ll(r["pp"], r["y"]) for r in rows) / n
        clv = [r["clv"] for r in rows if r.get("clv") is not None]
        # «mejor» o «peor» sólo si el intervalo de 95 % (bootstrap por partido: varias líneas del mismo juego no son independientes) no toca el cero
        from . import evaluacion as EV
        d = [(r["pm"] - r["y"]) ** 2 - (r["pp"] - r["y"]) ** 2 for r in rows]; igual = all(r["pm"] == r["pp"] for r in rows)
        if rows[0].get("g") is not None: d = EV._por_grupo(d, [r["g"] for r in rows])
        lo, hi = EV._boot(d) if len(d) >= 15 and not igual else (None, None)
        ver = "es el mismo precio" if igual else "faltan partidos" if lo is None else "mejor" if hi < 0 else "peor" if lo > 0 else "sin diferencia demostrada"
        out[name] = dict(n=n, version=version, brier_modelo=round(bm, 4), brier_pinnacle=round(bp, 4), logloss_modelo=round(lm, 4), logloss_pinnacle=round(lp, 4),
                         mejor_que_pinnacle=ver == "mejor", veredicto=ver, partidos=len(d), ic95=(None if lo is None else [round(lo, 4), round(hi, 4)]), clv_pp=(round(sum(clv) / len(clv) * 100, 2) if clv else None),
                         estado=("en simulación" if n < 150 else "revisión inicial (150 calificados; no es garantía de significancia)"))
    if "cc_preds" in T:
        for kind, nm in (("corners", "Córners por equipo y total"), ("cards", "Tarjetas por equipo y total")):
            rows = _q("SELECT eid g, p_model pm, p_pin pp, CASE result WHEN 'over' THEN 1 WHEN 'under' THEN 0 END y, close_p - p_pin clv FROM cc_preds "
                      "WHERE kind=? AND status='CALIFICADO' AND mkt<>'hcp'", (kind,))
            summ(nm, rows, "cc-v1")
            rows = _q("SELECT eid g, p_model pm, p_pin pp, CASE result WHEN 'over' THEN 1 WHEN 'under' THEN 0 END y FROM cc_preds WHERE kind=? AND status='CALIFICADO' AND mkt='hcp'", (kind,))
            summ(f"Hándicap de {'córners' if kind == 'corners' else 'tarjetas'}", rows, "cc-hcp-#70")
    if "pm_preds" in T:
        summ("Props NFL (modelo genérico)", _q("SELECT eid g, p_model pm, p_pin pp, CASE result WHEN 'over' THEN 1 WHEN 'under' THEN 0 END y, close_p - p_pin clv FROM pm_preds WHERE status='CALIFICADO'"), "pm-v1")
        summ("Anotador de TD (oportunidades, congelado)", _q("SELECT eid g, p_model2 pm, p_pin pp, CASE result WHEN 'over' THEN 1 WHEN 'under' THEN 0 END y FROM pm_preds WHERE status='CALIFICADO' AND key='td' AND p_model2 IS NOT NULL"), "pm-td-#70")
    if "fj_preds" in T:
        rows = _q("SELECT eid g, p_over pm, price_over po, price_under pu, book, y FROM fj_preds WHERE y IS NOT NULL")
        for r in rows:
            r["pp"] = None
            if r["book"] == "Pinnacle" and r["po"] is not None and r["pu"] is not None:      # hoy se guarda el de DraftKings: no es Pinnacle
                a, b = am_to_prob(int(r["po"])), am_to_prob(int(r["pu"])); r["pp"] = a / (a + b)
        summ("Jugadores de fútbol (especializados)", rows, "fj-2026-12-22")
        if rows and not out["Jugadores de fútbol (especializados)"]["n"]:
            out["Jugadores de fútbol (especializados)"]["estado"] = f"{len(rows)} calificados, sin precio de Pinnacle para comparar"
    if "sim_preds" in T:
        rows = _q("""SELECT s.eid g, s.market, s.line, s.p pm, p.final_home fh, p.final_away fa FROM sim_preds s JOIN predictions p ON p.league=s.league AND p.eid=s.eid
                     WHERE p.status='GRADED' AND p.final_home IS NOT NULL AND s.ts < s.start_ts""")
        ys = []
        for r in rows:
            fh, fa, ln = r["fh"], r["fa"], r["line"]
            y = {"btts": int(fh > 0 and fa > 0), "cs_home": int(fa == 0), "cs_away": int(fh == 0)}.get(r["market"])
            if r["market"] == "tt_home" and fh != ln: y = int(fh > ln)
            if r["market"] == "tt_away" and fa != ln: y = int(fa > ln)
            if y is not None: ys.append(dict(g=r["g"], pm=r["pm"], pp=r["pm"], y=y))
        summ("Simulaciones por partido (derivadas de Pinnacle)", ys, "mc-v1")
        if "Simulaciones por partido (derivadas de Pinnacle)" in out:
            out["Simulaciones por partido (derivadas de Pinnacle)"]["nota"] = "La simulación ES el precio de Pinnacle: comparar contra Pinnacle no tiene sentido; sólo se mide calibración."
    return out


def audit():
    """Recalcula unidades, EV, CLV y liquidación desde cero y cuenta diferencias con lo guardado."""
    out = {}
    P = _q("SELECT id, status, odds, units, p_final, ev, clv, market, selection, line, final_home, final_away, sport FROM picks WHERE status IN ('GANADO','PERDIDO','PUSH','MEDIO_GANADO','MEDIO_PERDIDO')")
    bad_u = [r["id"] for r in P if r["odds"] is not None and r["units"] is not None and abs(_units(r["status"], r["odds"]) - r["units"]) > 1e-3]
    out["unidades"] = dict(revisados=len(P), diferencias=len(bad_u), ejemplos=bad_u[:5], formula="ganado: decimal − 1 · perdido: −1 · push: 0 · medios: la mitad")
    ev_rows = [r for r in P if r["ev"] is not None and r["p_final"] is not None and r["odds"] is not None]
    bad_ev = [r["id"] for r in ev_rows if abs((r["p_final"] * am_to_dec(int(r["odds"])) - 1) * 100 - r["ev"]) > 0.6]
    out["ev"] = dict(revisados=len(ev_rows), diferencias=len(bad_ev), ejemplos=bad_ev[:5], formula="EV % = (prob. justa × momio decimal − 1) × 100",
                     nota="Las diferencias pequeñas pueden venir de que el EV se guardó con la cuota de ese momento y la cuota registrada cambió después.")
    out["clv"] = dict(con_dato=sum(1 for r in P if r["clv"] is not None), sin_dato=sum(1 for r in P if r["clv"] is None),
                      marcas_invalidas=sum(1 for r in P if r["clv"] is not None and r["clv"] < -900),
                      formula="CLV pp = prob. sin margen de Pinnacle al cierre − prob. implícita de la cuota registrada (misma línea)")
    bad_s = []
    for r in P:
        if r["market"] != "ml" or r["final_home"] is None or r["sport"] == "futbol": continue
        won = (r["final_home"] > r["final_away"]) if r["selection"] == "home" else (r["final_away"] > r["final_home"]) if r["selection"] == "away" else None
        if won is None or r["final_home"] == r["final_away"]: continue
        if (won and r["status"] != "GANADO") or (not won and r["status"] != "PERDIDO"): bad_s.append(r["id"])
    out["liquidacion_ml"] = dict(revisados=sum(1 for r in P if r["market"] == "ml" and r["sport"] != "futbol" and r["final_home"] is not None),
                                 diferencias=len(bad_s), ejemplos=bad_s[:5], formula="ganador con el marcador final guardado (sin empates)")
    return out


def build():
    T = _tables()
    picks = _q("SELECT sport, league, market, basis, tier, odds, p_final, status, clv, start_ts FROM picks WHERE status IN ('GANADO','PERDIDO','PUSH','MEDIO_GANADO','MEDIO_PERDIDO')")
    cats = {}
    cats["Comparación de precios"] = [r for r in picks if r["tier"] == "valor"]
    if "prop_picks" in T:
        from .propvalor import _shape, _ensure
        _ensure()
        pp = _q("SELECT status, price odds, result_u, start_ts, close_p, price, p_pin, close_ts FROM prop_picks WHERE status IN ('GANADO','PERDIDO','PUSH')")
        for r in pp:     # CLV de props: prob. de cierre de Pinnacle − prob. implícita del precio tomado
            r["clv"] = _shape(r)["clv"]
        cats["Comparación de precios (props)"] = pp
    cats["Probabilidad del mercado (seguro)"] = [r for r in picks if r["tier"] == "seguro"]
    cats["Probabilidad del mercado (inclinación)"] = [r for r in picks if r["tier"] == "inclinacion"]
    cats["Histórico sin nivel (antes de los niveles)"] = [r for r in picks if not r["tier"]]
    if "extra_picks" in T:
        ex = _q("SELECT status, price odds, start_ts, code, mkt FROM extra_picks WHERE status IN ('GANADO','PERDIDO','PUSH')")
        cats["Mercados experimentales (extra)"] = ex
    tipos = {k: stat(v) for k, v in cats.items()}
    if "Comparación de precios (props)" in tipos:   # props se apuestan con tamaño variable: también las unidades con ese tamaño
        tipos["Comparación de precios (props)"]["unidades_con_tamano"] = round(sum(r.get("result_u") or 0 for r in cats["Comparación de precios (props)"]), 2)
    oficial = [r for r in picks if r["tier"] in ("valor", "seguro")]
    def by(key, rows):
        g = {}
        for r in rows: g.setdefault(key(r), []).append(r)
        return sorted(({"grupo": k, **stat(v)} for k, v in g.items()), key=lambda x: -x["n"])
    return dict(
        tipos=tipos,
        nota_tipos="Los modelos propios y las simulaciones no generan picks: se miden en «prospectivo» contra Pinnacle.",
        desglose_extra=dict(mercado=by(lambda r: {"ml": "ganador", "spread": "hándicap", "total": "total", "tt_home": "puntos/goles local", "tt_away": "puntos/goles visitante",
                                                  "dc": "doble oportunidad", "dnb": "empate no apuesta", "btts": "ambos anotan"}.get(r.get("mkt"), r.get("mkt") or "—"), cats.get("Mercados experimentales (extra)", [])),
                            periodo=by(lambda r: {"ft": "partido", "h1": "1.ª mitad", "h2": "2.ª mitad", "q1": "1.er cuarto", "q2": "2.º cuarto", "q3": "3.er cuarto", "q4": "4.º cuarto",
                                                  "p1": "1.er periodo", "f5": "5 entradas"}.get(r.get("code"), r.get("code") or "—"), cats.get("Mercados experimentales (extra)", []))),
        desglose=dict(liga=by(lambda r: r["league"], oficial), mercado=by(lambda r: r["market"], oficial), base=by(lambda r: r["basis"] or "—", oficial),
                      nivel=by(lambda r: r["tier"] or "sin nivel", picks), rango_momio=by(lambda r: _band_odds(r["odds"]), oficial),
                      rango_probabilidad=by(lambda r: _band_p(r["p_final"]), oficial), deporte=by(lambda r: r["sport"], oficial)),
        alcance_desglose="Picks oficiales (valor + seguro)",
        calibracion=dict(oficial=calibration(oficial), todos=calibration(picks)),
        temporal=rolling(oficial),
        prospectivo=prospectivo(),
        auditoria=audit(),
        now=time.time())
