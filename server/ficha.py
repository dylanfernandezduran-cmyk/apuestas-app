"""Ficha del pick principal de un partido: lo que hace falta para entender la decisión, con cinco conceptos SEPARADOS que antes se
resumían en una «confianza» que no servía (exp. 31: fuera de muestra no distingue aciertos de fallos):
  1 probabilidad de acertar · 2 calidad de los datos · 3 incertidumbre · 4 ventaja sobre la cuota · 5 rendimiento histórico.
Todo sale de lo que ya calculó el análisis; si un dato no existe, el campo queda vacío y se dice en `falta`.
"""
from __future__ import annotations

import time

from . import contrato as CT, detalle_apuesta as DA, history
from .odds import am_to_dec, am_to_prob

LINEUP = {"confirmada": "confirmada", "confirmado": "confirmada", "confirmed": "confirmada", "proyectada": "proyectada", "proyectado": "proyectada", "expected": "proyectada",
          "profundidad": "sin publicar; sólo el orden de la plantilla", "sin_publicar": "sin publicar", "unconfirmed": "sin confirmar", "likely": "probable"}
MOV = 1.0      # pp: por debajo de esto no se cuenta como movimiento


def _n(x): return " ".join(str(x or "").split())


def _lados(out):
    """Bajas y dudas por equipo (varias fuentes) y qué tan firme es la alineación."""
    g = out.get("game") or {}; it = (out.get("intel") or {}).get("sides") or {}; lu = (out.get("lineups") or {}).get("sides") or {}
    r = {}
    for s in ("away", "home"):
        P = [p for p in ((it.get(s) or {}).get("players") or []) if isinstance(p, dict)]
        inj = [x for x in ((out.get("injuries") or {}).get(str((g.get(s) or {}).get("id"))) or []) if isinstance(x, dict)]
        fuera = [dict(nombre=_n(p.get("name")), clave=bool(p.get("key")), estado=p.get("label"), fuentes=sorted((p.get("srcs") or {}))) for p in P if p.get("bucket") == "out"]
        duda = [dict(nombre=_n(p.get("name")), clave=bool(p.get("key")), estado=p.get("label"), fuentes=sorted((p.get("srcs") or {}))) for p in P if p.get("bucket") == "doubt"]
        if not P and inj:
            fuera = [dict(nombre=_n(x.get("name")), clave=False, estado=x.get("status"), fuentes=["ESPN"]) for x in inj if str(x.get("status")).lower() in ("out", "injured reserve", "suspension")]
            duda = [dict(nombre=_n(x.get("name")), clave=False, estado=x.get("status"), fuentes=["ESPN"]) for x in inj if str(x.get("status")).lower() in ("questionable", "doubtful", "day-to-day")]
        st = str((it.get(s) or {}).get("lineup") or (lu.get(s) or {}).get("status") or "").lower()
        r[s] = dict(equipo=(g.get(s) or {}).get("name"), alineacion=LINEUP.get(st, st or None), fuera=sorted(fuera, key=lambda x: not x["clave"])[:12], duda=sorted(duda, key=lambda x: not x["clave"])[:12])
    return r


def _fuentes(out, now):
    """Hora real de cada dato que entra en la decisión."""
    F = [dict(fuente=s.get("name"), ts=int(s["ts"])) for s in ((out.get("market") or {}).get("sources") or []) if s.get("ts")]
    lg = (out.get("game") or {}).get("league")
    try:
        with history._lock:
            c = history._open()
            t = c.execute("SELECT MAX(seen) FROM inj_cur WHERE league=?", (lg,)).fetchone()[0] if c else None
        if t: F.append(dict(fuente="Lesiones", ts=int(t)))
    except Exception: pass
    for f in F: f["hace_min"] = max(0, round((now - f["ts"]) / 60)); f["vigente"] = now - f["ts"] <= (CT.EDAD_MAX if f["fuente"] != "Lesiones" else 3 * 3600)
    return F


def _requisitos(c, need, ctx, lados):
    """`datos` = ¿lo que se usó es sólido?; `regla` = ¿el precio alcanza? Son preguntas distintas y se cuentan aparte."""
    ok = lambda k, v, t: dict(k=k, ok=v, t=t, g="regla" if k in ("cuota", "valor") else "datos")
    e = c.get("edad_s"); d = am_to_dec(c["price"]) if c.get("price") is not None else None
    claves = [j["nombre"] for x in lados.values() for j in x["duda"] if j["clave"]]
    return [ok("pinnacle", c.get("nv_src") == "Pinnacle" and c.get("ev_pin") is not None, "Pinnacle cotiza este mercado y esta línea"),
            ok("casa", c.get("book_real") is True, "La cuota es de una casa donde se puede apostar"),
            ok("respaldo", None if d is None else c.get("respaldo") is not False, "Otra casa respalda la cuota"),
            ok("vigente", None if e is None else e <= CT.EDAD_MAX, "Precio de hace menos de 90 min"),
            ok("cuota", None if d is None else d >= CT.DEC_MIN - 1e-9, f"Cuota de {CT.DEC_MIN:.2f} o más"),
            ok("valor", None if c.get("ev_pin") is None else c["ev_pin"] >= need, f"Valor de {need:.1f} % o más contra Pinnacle"),
            ok("jugadores", not (ctx or {}).get("key_doubt") and not (ctx or {}).get("critical_missing"), "Sin jugador clave en duda" + (f" (falta {', '.join(((ctx or {}).get('key_doubt_names') or claves)[:2])})" if (ctx or {}).get("key_doubt") else ""))]


def _riesgo(c, det, o, ctx, lados):
    if (ctx or {}).get("key_doubt"): return "Sigue en duda " + ", ".join((ctx.get("key_doubt_names") or ["un jugador clave"])[:2]) + ": si cambia, este precio deja de servir."
    if (ctx or {}).get("critical_missing"): return f"Falta confirmar: {ctx['critical_missing']}."
    if o and o.get("market_against"): return "El precio de Pinnacle ya se movió en contra: el mercado puede saber algo que aquí no se ve."
    ev, r = c.get("ev_pin"), det.get("ev_rango")
    if ev is not None and ev > 0 and r and r["bajo"] < 0: return f"La ventaja es chica: con el error normal de Pinnacle (±{det['intervalo']['error_calibracion_pp']} pp) el valor real puede ser {r['bajo']:+.1f} %."
    if ev is not None and ev <= 0: return "A este precio se paga de más: aunque gane, a la larga pierde."
    s = (o or {}).get("segment") or {}
    if s.get("estado") == "negativo": return f"Este tipo de apuesta va {s['record']} ({s['units']:+}u) en el récord."
    p = c.get("p_nv") or c.get("p_final")
    return f"Aun con ventaja, pierde {100 * (1 - p):.0f} de cada 100 veces." if p else None


def build(out, now=None):
    from . import quality as Q, reporte as RP, revision as RV
    now = now or time.time(); pk = out.get("picks") or {}; c = pk.get("lean"); g = out.get("game") or {}
    if g.get("state") != "pre": return None
    v = CT.veredicto(pk or None, bool(out.get("odds"))); L = _lados(out); F = _fuentes(out, now); ctx = pk.get("ctx") or {}
    r = dict(estado=v["estado"], codigo=v["codigo"], motivo=v["motivo"], lados=L, fuentes=F, actualizado=int(now), falta=[])
    for s in L.values():
        if s["alineacion"] not in ("confirmada",): r["falta"].append(f"alineación de {s['equipo']}" + (f" (hoy: {s['alineacion']})" if s["alineacion"] else ""))
    r["falta"] += [f"si juega {j['nombre']}" for s in L.values() for j in s["duda"] if j["clave"]][:4]
    if c and c.get("price") is not None:
        need = Q.need_ev(c, ctx); O = RP._main_options(out)
        o = next((x for x in O if (x["label"], x["side"], x["line"]) == (c.get("label"), c.get("side"), c.get("line"))), None)
        try: det = DA.enrich(out, o, now) if o else {}
        except Exception: det = {}
        pin = c.get("nv_src") == "Pinnacle"; p = c.get("p_nv") if pin else None; d = am_to_dec(c["price"]); req = _requisitos(c, need, ctx, L)
        am, dec = RP.min_price(p, need) if p else (None, None)
        if dec and dec < CT.DEC_MIN: am, dec = -166, CT.DEC_MIN
        if c.get("blocked"): am, dec = None, None      # mercado bloqueado por el récord: ningún precio lo vuelve recomendable
        h = det.get("pinnacle") or {}; a, z = h.get("apertura"), h.get("actual")
        r["apuesta"] = dict(label=c.get("label"), market=c.get("market"), side=c.get("side"), line=c.get("line"), price=c["price"], dec=round(d, 3), book=c.get("book"))
        r["probabilidad"] = dict(p=None if p is None else round(p, 4), fuente="Pinnacle sin su margen" if pin else None, implicita=round(am_to_prob(c["price"]), 4), nota=None if pin else "Sin Pinnacle en esta línea no se da una probabilidad: el resto sería una suposición.")
        r["cuota"] = dict(justa=None if not p else round(1 / p, 3), justa_am=None if not p else RP.dec_am(1 / p), disponible=round(d, 3), minima=dec, minima_am=am)
        r["ventaja"] = dict(ev=c.get("ev_pin") if pin else None, exige=need, rango=det.get("ev_rango"))
        r["incertidumbre"] = det.get("intervalo")
        base = [x for x in req if x["g"] == "datos"]; r["datos"] = dict(ok=sum(1 for x in base if x["ok"]), de=len(base), lista=req)
        seg = (o or {}).get("segment"); r["historico"] = dict(seg, tipo=f"{RP.MK_ES.get(c.get('market'), c.get('market'))} con valor") if seg and seg.get("n") else None
        if r["historico"] is None:
            seg = RP.seg_todos(g.get("league"), c.get("market"))
            r["historico"] = dict(seg, tipo=f"{RP.MK_ES.get(c.get('market'), c.get('market'))}, todos los niveles", estado="bloqueado" if c.get("blocked") else seg["estado"]) if seg["n"] else None
        r["apertura"] = dict(antes=a, ahora=z) if a and z else None
        an = (o or {}).get("analysis") or {}
        r["favor"], r["contra"] = [x for x in (det.get("a_favor") or [])][:4], [x for x in (det.get("en_contra") or [])][:4]
        if any(x["k"] == "cuota" and x["ok"] is False for x in r["datos"]["lista"]): r["contra"].append(f"cuota {r['cuota']['disponible']:.2f}: menor a la mínima de {CT.DEC_MIN:.2f}")
        if (o or {}).get("market_against") is False and not any("Pinnacle" in x for x in r["favor"]) and an: r["favor"].append("Pinnacle no se movió en contra")
        r["riesgo"] = _riesgo(c, det, o, ctx, L); r["descartados"] = (c.get("descartados") or [])[:4]
        if not pin: r["falta"].insert(0, "precio de Pinnacle para esta línea")
    # lo que YA quedó registrado para este partido, revisado con los precios de esta corrida
    R = []
    for x in out.get("record") or []:
        if x.get("tier") != "valor" or x.get("status") != "PENDIENTE" or (x.get("type") or "main") != "main": continue
        try:
            with history._lock: e = RV.uno(history._open(), x, int(now), ctx)
        except Exception: continue
        R.append(dict(id=x["id"], label=x["label"], odds=x["odds"], dec=round(am_to_dec(x["odds"]), 3), book=x["book"], created_at=x["created_at"], p=x.get("p_final"), ev=x.get("ev"), **e))
    r["registrados"] = R
    return r
