"""Escáner integral (Fase 12): todos los mercados con datos de las próximas 36 h en una sola lista filtrable.

Cada fila dice de dónde sale su probabilidad y en qué estado está, para no confundir:
  · estado «operativo»     — comparación de precio contra Pinnacle sin margen (mercados principales y props con valor)
  · estado «experimental»  — mercados extra contra Pinnacle (mitades, cuartos…) o modelos propios contra Pinnacle (córners,
                             tarjetas, props NFL, jugadores de fútbol): se muestran para seguimiento, no son picks
Una fila sin precio de casa queda con «—» y se cuenta en «datos faltantes»: nunca se rellena con un número inventado.
También da la hora de actualización de cada fuente (última cuota guardada por casa/proveedor).
"""
from __future__ import annotations

import time

from . import history
from . import precios as PR
from .market import BOOK_NAMES



def _q(c, sql, a=()):
    try:
        cur = c.execute(sql, a)
    except Exception:
        return []
    cols = [d[0] for d in cur.description]
    return [dict(zip(cols, r)) for r in cur.fetchall()]


def _sport(league):
    from .config import LEAGUES
    return (LEAGUES.get(league) or {}).get("sport") or league


def _hace(now, ts):
    """Minutos desde que se registró el precio (None si no se sabe). Los picks de props y mercados extra guardan el precio de ese momento."""
    try:
        return max(0, round((now - float(ts)) / 60))
    except (TypeError, ValueError):
        return None


def _record_extra(c):
    """Récord vivo de los mercados extra (la misma cuenta que mercados.board, a 1u por apuesta), no un texto fijo."""
    r = _q(c, "SELECT SUM(status='GANADO') w, SUM(status='PERDIDO') l, SUM(CASE WHEN status='PERDIDO' THEN -1.0 WHEN status<>'GANADO' THEN 0 "
              "WHEN price>0 THEN price/100.0 ELSE -100.0/price END) u FROM extra_picks WHERE status IN ('GANADO','PERDIDO','PUSH')")
    if not r or not (r[0]["w"] or r[0]["l"]): return "mercados extra: en seguimiento"
    return f"mercados extra: {r[0]['w']}-{r[0]['l']}, {'−' if r[0]['u'] < 0 else '+'}{abs(r[0]['u']):.1f}u"


def build(now=None, hours=36):
    now = int(now or time.time()); end = now + hours * 3600
    rows = []
    # 1) mercados principales: todas las oportunidades con precio (no sólo el top)
    with history._lock:
        c = history._open()
        if c is None: return dict(rows=[], fuentes=[], faltantes={})
        games = _q(c, "SELECT league, eid, sport, start_ts, home, away FROM predictions WHERE start_ts>? AND start_ts<=? ORDER BY start_ts", (now, end))
        for g in games:
            for o in PR.game_prices(c, g["league"], g["eid"], g["sport"], now):
                bb = o.get("best") or {}
                rows.append(dict(sport=g["sport"], league=g["league"], eid=str(g["eid"]), start_ts=g["start_ts"], home=g["home"], away=g["away"],
                                 team=(g["home"] if o["side"] == "home" else g["away"] if o["side"] == "away" else None), player=None,
                                 market=o["market_es"], label=o["label"], book=bb.get("book"), odds=bb.get("price"), p=o["p_fair"], p_src="Pinnacle sin margen",
                                 ev=bb.get("ev"), calidad=None, estado="operativo", visto_min=bb.get("age_min"), por_confirmar=(o.get("por_confirmar") or [None])[0], falta=o.get("falta"),
                                 validacion="compara precios con Pinnacle; no es un pick aprobado y su ventaja no está demostrada",
                                 tipo="mercado principal"))
        # 2) props con valor registradas (operativas)
        for r in _q(c, "SELECT league, eid, player, team, label, side, line, price, book, p_pin, ev, start_ts, home, away, created_at FROM prop_picks WHERE status='PENDIENTE' AND start_ts>?", (now,)):
            rows.append(dict(sport=_sport(r["league"]), league=r["league"], eid=str(r["eid"]), start_ts=r["start_ts"], home=r["home"], away=r["away"], team=r["team"],
                             player=r["player"], market=f"Prop · {r['label']}", label=f"{r['player']} {'Más' if r['side'] == 'over' else 'Menos'} de {r['line']}",
                             book=r["book"], odds=r["price"], p=r["p_pin"], p_src="Pinnacle sin margen", ev=r["ev"], calidad=None, estado="operativo",
                             reg_min=_hace(now, r["created_at"]), validacion="compara el precio con Pinnacle; ventaja no demostrada", tipo="prop"))
        # 3) mercados extra (experimental: récord propio aún negativo)
        val_extra = _record_extra(c)
        from . import contrato as CT, revision as RV
        for r in _q(c, "SELECT * FROM extra_picks WHERE status='PENDIENTE' AND start_ts>?", (now,)):
            est, _, motivo = RV.extra(r)      # el mismo estado que el resto de la app
            if est == CT.INVALIDADO: continue
            rows.append(dict(sport=_sport(r["league"]), league=r["league"], eid=str(r["eid"]), start_ts=r["start_ts"], home=r["home"], away=r["away"], team=None,
                             player=None, market=f"Extra · {r['code']}", label=r["label"], book=r["book"], odds=r["price"], p=r["p_fair"], p_src="Pinnacle sin margen",
                             ev=r["ev"], calidad=None, reg_min=_hace(now, r["created_at"]), estado="experimental", central=est, motivo=(None if est == CT.APROBADO else motivo), validacion=val_extra, tipo="mercado extra"))
        # 4) modelos propios contra Pinnacle (sin precio de casa: sólo seguimiento)
        for r in _q(c, "SELECT league, eid, home, away, start_ts, kind, mkt, line, p_model, p_pin FROM cc_preds WHERE status='PENDIENTE' AND start_ts>?", (now,)):
            nm = {"corners": "Córners", "cards": "Tarjetas"}.get(r["kind"], r["kind"])
            rows.append(dict(sport="futbol", league=r["league"], eid=str(r["eid"]), start_ts=r["start_ts"], home=r["home"], away=r["away"], team=None, player=None,
                             market=f"{nm} · {r['mkt']}", label=f"Más de {r['line']}", book=None, odds=None, p=r["p_model"], p_src="modelo propio",
                             p_ref=r["p_pin"], ev=None, calidad=None, estado="experimental", validacion="en simulación contra Pinnacle", tipo="modelo propio"))
        for r in _q(c, "SELECT league, eid, home, away, start_ts, player, team, label, line, p_model, p_pin FROM pm_preds WHERE status='PENDIENTE' AND start_ts>?", (now,)):
            rows.append(dict(sport="nfl", league=r["league"], eid=str(r["eid"]), start_ts=r["start_ts"], home=r["home"], away=r["away"], team=r["team"],
                             player=r["player"], market=f"Prop NFL · {r['label']}", label=f"{r['player']} Más de {r['line']}", book=None, odds=None, p=r["p_model"],
                             p_src="modelo propio", p_ref=r["p_pin"], ev=None, calidad=None, estado="experimental", validacion="en simulación (peor que Pinnacle hasta hoy)",
                             tipo="modelo propio"))
        # calidad de la evidencia (si se calculó para ese mercado)
        conf = {(r["league"], str(r["eid"]), r["market"], r["side"]): r["score"] for r in _q(c, "SELECT league, eid, market, side, MAX(score) score FROM conf_log WHERE start_ts>? GROUP BY 1,2,3,4", (now,))}
        # frescura por fuente
        fuentes = [dict(fuente=BOOK_NAMES.get(r["book"], r["book"]), ultima=r["t"], hace_min=round((now - r["t"]) / 60)) for r in _q(c, "SELECT book, MAX(ts) t FROM lines WHERE ts>? AND book<>'an30' GROUP BY book", (now - 7 * 86400,))]
        fuentes += [dict(fuente=f"{r['provider']} (API)", ultima=r["t"], hace_min=round((now - r["t"]) / 60)) for r in _q(c, "SELECT provider, MAX(ts) t FROM ext_odds WHERE ts>? GROUP BY provider", (now - 7 * 86400,))]
        fuentes += [dict(fuente=f"Props · {r['src']}", ultima=r["t"], hace_min=round((now - r["t"]) / 60)) for r in _q(c, "SELECT src, MAX(ts) t FROM prop_odds WHERE ts>? GROUP BY src", (now - 7 * 86400,))]
        fuentes += [dict(fuente="Alineaciones", ultima=r["t"], hace_min=round((now - r["t"]) / 60)) for r in _q(c, "SELECT MAX(ts) t FROM lineup_snap") if r["t"]]
        fuentes += [dict(fuente="Lesiones", ultima=r["t"], hace_min=round((now - r["t"]) / 60)) for r in _q(c, "SELECT MAX(ts) t FROM inj_events") if r["t"]]
        fuentes += [dict(fuente="Historial fútbol (ESPN)", ultima=r["t"], hace_min=round((now - r["t"]) / 60)) for r in _q(c, "SELECT MAX(ingested_at) t FROM fut_partido") if r["t"]]
    for r in rows:
        mk = {"Ganador": "ml", "Hándicap": "spread", "Total": "total"}.get(r["market"])
        if mk:
            side = "home" if r["label"].startswith("Local") else "away" if r["label"].startswith("Visit") else "over" if r["label"].startswith("Más") else "under"
            r["calidad"] = conf.get((r["league"], r["eid"], mk, side))
    # mejor evaluado de cada partido (mayor EV entre las filas operativas con precio que no tienen nada por confirmar)
    best = {}
    for i, r in enumerate(rows):
        if r["estado"] != "operativo" or r["ev"] is None or r.get("falta"): continue
        k = (r["league"], r["eid"])
        if k not in best or r["ev"] > rows[best[k]]["ev"]: best[k] = i
    for i in best.values(): rows[i]["mejor_del_partido"] = True
    falt = dict(sin_precio=sum(1 for r in rows if r["odds"] is None), sin_ev=sum(1 for r in rows if r["ev"] is None),
                sin_calidad=sum(1 for r in rows if r["calidad"] is None), total=len(rows))
    return dict(rows=rows, fuentes=sorted(fuentes, key=lambda f: f["hace_min"]), faltantes=falt, horas=hours, now=now, filtros=filtros(rows),
                nota="«Precio comparado» = cuota de una casa contra Pinnacle sin margen; no es un pick aprobado. «Experimental» = mercados extra y modelos propios en seguimiento. "
                     "«—» = dato que no existe (nunca se rellena).")


def filtros(rows):
    """Chips de deporte y liga con su nombre y cuántos mercados hay (sólo lo que existe en las filas; orden por cantidad)."""
    from .config import LEAGUES, SPORTS
    SN = {x["key"]: (x["name"], x["emoji"]) for x in SPORTS}
    dep, lig = {}, {}
    for r in rows:
        dep[r.get("sport")] = dep.get(r.get("sport"), 0) + 1
        k = (r.get("sport"), r.get("league")); lig[k] = lig.get(k, 0) + 1
    deportes = [dict(key=k, label=SN.get(k, (str(k).upper(), ""))[0], emoji=SN.get(k, ("", "•"))[1], n=n)
                for k, n in sorted(dep.items(), key=lambda x: (-x[1], str(x[0]))) if k]
    ligas = [dict(key=l, sport=sp, label=(LEAGUES.get(l) or {}).get("name") or str(l).upper(), n=n)
             for (sp, l), n in sorted(lig.items(), key=lambda x: (-x[1], str(x[0][1]))) if l]
    return dict(deportes=deportes, ligas=ligas)
