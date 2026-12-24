"""Campos por apuesta (secciones 8 y 14 del documento de modelos): intervalo de incertidumbre, EV con el error histórico de
calibración, apertura → actual de Pinnacle, antigüedad del dato, estado de validación del modelo, a favor / en contra, fuentes y
cómo se obtuvo. Sólo datos reales; si falta algo, el campo queda vacío.

Intervalo: probabilidad sin margen de Pinnacle ± su error de calibración (ECE) medido en la auditoría (lab/auditoria y
lab/resultados/nrnm_vs_pinnacle.json) para ese deporte y mercado. Si el grupo no tiene medición, se usa el de «todos».
"""
from __future__ import annotations

import json, os, time

from . import history

CAL = os.path.join(os.path.dirname(os.path.dirname(__file__)), "lab", "resultados", "nrnm_vs_pinnacle.json")
MK = {"Ganador": ("ml", "ganador"), "Hándicap": ("spread", "hándicap"), "Total": ("total", "total")}
_CAL = None


def _cal():
    global _CAL
    if _CAL is None:
        try: _CAL = json.load(open(CAL))
        except Exception: _CAL = {}
    return _CAL


def sport_of(league):
    if league in ("nba", "nfl", "nhl"): return league
    if league in ("atp", "wta"): return "tenis"
    return "futbol"


def ece(league, market_es):
    c = _cal(); m = (MK.get(market_es) or (None, None))[1]
    if not m: return None, None
    for key in (f"{sport_of(league)} · {m}", f"todos · {m}"):
        v = c.get(key)
        if v and (v.get("pinnacle") or {}).get("ece") is not None:
            return float(v["pinnacle"]["ece"]) / 100, dict(grupo=key, n=v.get("n"))
    return None, None


def _dec(a):
    a = float(a); return 1 + a / 100 if a > 0 else 1 + 100 / -a


def pin_history(league, eid, market, side, line, start_ts=None):
    """(apertura, actual, ts_actual) del precio de Pinnacle; si el partido ya empezó, también el CIERRE real (última foto antes del inicio)."""
    try:
        with history._lock:
            c = history._open()
            if c is None: return None
            rows = c.execute("SELECT ts, line, price FROM lines WHERE league=? AND eid=? AND book='pin' AND market=? AND side=? AND ts<=? ORDER BY ts",
                             (league, str(eid), market, side, int(time.time()))).fetchall()
    except Exception:
        return None
    if not rows: return None
    first, last = rows[0], rows[-1]
    out = dict(apertura=dict(linea=first[1], momio=first[2]), actual=dict(linea=last[1], momio=last[2]), ts=last[0], cambios=len(rows))
    if start_ts and time.time() >= start_ts:
        pre = [r for r in rows if r[0] < start_ts]
        if pre: out["cierre"] = dict(linea=pre[-1][1], momio=pre[-1][2])
    return out


def enrich(out, o, now=None):
    now = now or time.time()
    g = out.get("game") or {}; lg = g.get("league"); eid = g.get("id")
    res = {}
    p, price = o.get("p_nv"), o.get("price")
    e, grp = ece(lg, o.get("market"))
    if p is not None and e is not None:
        lo, hi = max(0.01, p - e), min(0.99, p + e)
        res["intervalo"] = dict(bajo=round(lo * 100, 1), alto=round(hi * 100, 1), error_calibracion_pp=round(e * 100, 1), medido_en=grp)
        if price is not None:
            d = _dec(price)
            res["ev_rango"] = dict(bajo=round((lo * d - 1) * 100, 1), alto=round((hi * d - 1) * 100, 1))
            res["ev_robusto"] = bool(lo * d - 1 > 0)
    mk = (MK.get(o.get("market")) or (None,))[0]
    if mk and o.get("side"):
        try:
            from .data import parse_dt
            st = parse_dt(g.get("date")); st = int(st.timestamp()) if st else None
        except Exception:
            st = None
        h = pin_history(lg, eid, mk, o["side"], o.get("line"), st)
        if h:
            h["antiguedad_min"] = max(0, round((now - h.pop("ts")) / 60)); res["pinnacle"] = h
    # a favor / en contra (de los filtros del reporte, todos con historia real)
    fav, contra = [], list(o.get("fails") or [])
    if o.get("ev_pin") is not None and o.get("need") is not None and o["ev_pin"] >= o["need"]: fav.append(f"Valor contra Pinnacle {o['ev_pin']:+.1f}% (se exige {o['need']}%)")
    if o.get("market_against") is False: fav.append("Pinnacle no se movió en contra")
    if o.get("market_against") and not any("en contra" in str(x) for x in contra): contra.append("Pinnacle se movió en contra (en el récord: 72-86, −32u)")
    seg = o.get("segment") or {}
    if seg.get("record") and seg.get("estado") in ("probado", "negativo"):      # con poca muestra no es argumento ni a favor ni en contra
        (fav if seg["estado"] == "probado" else contra).append(f"Este tipo de apuesta en el récord: {seg['record']} ({seg.get('units', 0):+}u, {seg.get('estado', '')})")
    res["a_favor"], res["en_contra"] = fav[:4], contra[:4]
    srcs = ["Pinnacle (precio justo)"]
    if o.get("book"): srcs.append(f"{o['book']} (precio a apostar)")
    for s in (((out.get("intel") or {}).get("sources")) or []):
        if s.get("ok"): srcs.append(f"{s['name']} ({s.get('what', '')})")
    if out.get("lectura"): srcs.append("Action Network (% boletos y dinero)")
    res["fuentes"] = srcs[:6]
    res["validacion"] = ("Precio contra Pinnacle sin margen: es lo único validado con dinero real en el récord. "
                         "Ningún modelo propio le gana a Pinnacle (laboratorio, experimentos 7-17), así que la probabilidad mostrada ES la de Pinnacle.")
    res["como"] = [
        "1. Probabilidad: precio de Pinnacle sin su margen" + (" (fútbol: con el empate)" if sport_of(lg) == "futbol" else "") + ".",
        f"2. Intervalo: ± {res['intervalo']['error_calibracion_pp']} pp, el error de calibración real de Pinnacle en {res['intervalo']['medido_en']['grupo']}." if res.get("intervalo") else "2. Sin medición de calibración para este mercado.",
        "3. EV = probabilidad × cuota decimal − 1, con la cuota real de la casa; se calcula en los dos extremos del intervalo.",
        "4. Filtros con historia real (movimiento en contra, momios caros, rachas del tipo de apuesta) deciden APOSTAR / ESPERAR / NO APOSTAR.",
        "5. Nada se fuerza: si no hay valor, no hay pick.",
    ]
    return res
