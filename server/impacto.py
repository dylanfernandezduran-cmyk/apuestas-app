"""Impacto de alineación en los props: situación de hoy, proyección condicionada, reevaluación antes del partido y control de calidad.

  situacion()    quién falta, quién está en duda, quién regresa y si la alineación ya está confirmada (inj_cur, inj_events, lineup_snap, li_box)
  juego()        datos de /api/alineacion/nba/{eid}: jugadores con su proyección base y condicionada
  registrar()    li-v1 (primera proyección) y li-v1-act (última antes del inicio) en exp_preds, contra Pinnacle. Se califican solas.
  reevaluar()    una fila en prop_reeval por cada cambio relevante de un prop ya registrado. El pick original NUNCA se modifica.
  calidad()      revisión punto por punto de cada prop abierto → completo | reservas | sin_valor | pendiente
El modelo condicionado es experimental: informa y advierte; la probabilidad oficial sigue siendo la de Pinnacle sin margen.
"""
from __future__ import annotations

import json
import time

from . import alineacion as A
from . import history
from . import playermodel as PM
from .odds import am_to_dec, am_to_prob

ACT = "li-v1-act"
OFI = "li-v1-of"                 # el mismo li-v1, pero sabiendo lo que dice el reporte oficial de la NBA. Va aparte: li-v1 y li-v1-act siguen con lo que ya veían
MIN_ROT = 12                     # minutos por partido para contar como jugador de rotación (mismo corte del laboratorio)
MAE_MIN = 4.3                    # error medio de los minutos del modelo en la prueba 2026-27: un cambio mayor no es ruido
SD_MIN_P90 = 7.7                 # percentil 90 de la variación de minutos (2022-23 a 2025-26)
VIEJO = dict(lesiones=240, historial=6 * 1440)     # minutos


def _q(sql, a=()):
    with history._lock:
        c = history._open()
        if c is None: return []
        try: cur = c.execute(sql, a)
        except Exception: return []
        k = [d[0] for d in cur.description]; return [dict(zip(k, r)) for r in cur.fetchall()]


def _c():
    c = history._open()
    if c is None: return None
    c.execute("""CREATE TABLE IF NOT EXISTS prop_reeval(id INTEGER PRIMARY KEY AUTOINCREMENT, pick_id INTEGER, ts INTEGER, fase TEXT, motivos TEXT, version TEXT,
                 p_li REAL, mu_li REAL, min_li REAL, p_base REAL, p_pin REAL, ev REAL, estado TEXT, insumos TEXT)""")
    c.execute("CREATE INDEX IF NOT EXISTS ix_reeval ON prop_reeval(pick_id, ts)")
    return c


# ------------------------------------------------------------------ situación de hoy
def _oficial(H, team, oficial, plantel, est, out, duda):
    """El reporte oficial de la NBA manda sobre ESPN. oficial: nba_reporte.de_partido(). Modifica est, out y duda; devuelve {pid: ficha del reporte}."""
    from .nba_reporte import NOMBRE, norm
    J, entregado = oficial["equipos"].get(team) or {}, bool(oficial["entregado"].get(team)); ids = {}
    for p in {q for (t, q) in H.pos if t == team and H.equipo_de(q) == team} | set(plantel or {}): ids.setdefault(norm((plantel or {}).get(p) or H.nombre.get(p)), p)
    for p, r in est.items(): ids.setdefault(norm(r.get("name")), p)
    of = {ids[k]: dict(x) for k, x in J.items() if k in ids}
    for p, x in of.items():
        e = x["estado"]
        if e == "retirado": x["estado"] = "available" if entregado else "retirado"
        for c in (out, duda): c.discard(p)
        if e in ("out", "doubtful"): out.add(p)
        elif e == "questionable": duda.add(p)
        if e != "retirado": est[p] = dict(est.get(p) or {}, pid=p, name=H.nombre.get(p) or (plantel or {}).get(p) or x["nombre"], status=NOMBRE[e], bucket=dict(out="out", doubtful="doubt", questionable="dtd").get(e, "prob"), detail=x["razon"] or (est.get(p) or {}).get("detail"), fuente="NBA")
    if entregado:                                                     # el equipo ya entregó: quien no aparece está disponible según la liga
        for p in [p for p in set(out) | set(duda) if p not in of]:
            if p in out: out.discard(p); duda.add(p); est[p] = dict(est[p], detail="ESPN lo da fuera, pero no está en el reporte oficial")
            else: duda.discard(p); est.pop(p, None)
    return of


def situacion(H, team, eid, ts, plantel=None, lesiones=None, eventos=None, snap=None, oficial=None):
    """team: id de ESPN. plantel: {id: nombre} del equipo (ESPN) o None. → quién falta / duda / regresa hoy, con lo que se sabe AHORA.
    oficial: reporte de la NBA para este partido (nba_reporte.de_partido) o None = sólo ESPN, como siempre."""
    team, eid = str(team), str(eid)
    if lesiones is None: lesiones = _q("SELECT pid,name,pos,status,bucket,detail,since,seen FROM inj_cur WHERE league='nba' AND team_id=?", (team,))
    if snap is None:
        s = _q("SELECT ts,status,players FROM lineup_snap WHERE league='nba' AND eid=? AND team_id=? ORDER BY ts DESC LIMIT 1", (eid, team)); snap = s[0] if s else None
    juegos = [g for g in H.eq.get(team, []) if g[0] < ts]; ult = juegos[-1] if juegos else None
    if eventos is None: eventos = _q("SELECT pid,ts,kind,old,new FROM inj_events WHERE league='nba' AND team_id=? AND ts>? ORDER BY ts", (team, (ult or (0,))[0]))
    pool = {p for (t, p) in H.pos if t == team}
    fuera = {p for p in pool if ult and H.estado(team, ult[1], p) == "fuera"}
    est = {str(r["pid"]): r for r in lesiones}; salieron = {str(e["pid"]) for e in eventos if e["kind"] == "salio"}
    out = {p for p, r in est.items() if r["bucket"] in ("out", "doubt")}; duda = {p for p, r in est.items() if r["bucket"] == "dtd"}
    # faltó hace poco y ya no aparece en el reporte: lo más probable es que vuelva, pero no está confirmado → duda, no baja
    for p in fuera:
        if p in est or p in salieron or H.equipo_de(p) != team or not any(H.estado(team, g[1], p) != "fuera" for g in juegos[-4:-1]): continue
        est[p] = dict(pid=p, name=H.nombre.get(p), status="Sin reporte", bucket="dtd", detail="Faltó al último partido y no está en el reporte de lesiones", since=None, seen=None); duda.add(p)
    hay = bool(oficial and oficial.get("ts")); of = _oficial(H, team, oficial, plantel, est, out, duda) if hay else {}
    entr = hay and bool(oficial["entregado"].get(team))
    regresa = {p for p in fuera if H.equipo_de(p) == team and (p in salieron or p in duda or p in of or (entr and p in (plantel or {}))) and p not in out}
    nuevos = set()
    if plantel:
        for p in plantel:
            if p not in pool and p not in out and H.papel(p, ts): nuevos.add(p)
        fuera |= {p for p in pool if p not in plantel}             # ya no está en el plantel
    fuera = (fuera | out) - regresa
    conf = bool(snap and snap["status"] == "confirmado"); tit = None
    if conf:
        tit = {str(p["id"]) for p in json.loads(snap["players"])}
        if len(tit) != 5: conf, tit = False, None
        else: fuera -= tit; duda -= tit
    return dict(fuera=fuera, duda=duda - out, regresa=regresa - duda, nuevos=nuevos, confirmada=conf, titulares=tit, lesiones=est, ultimo=ult,
                visto=max((r["seen"] or 0 for r in lesiones), default=None), snap_ts=snap["ts"] if snap else None,
                oficial=of, entregado=entr, reporte_ts=(oficial or {}).get("ts"))


def _esc(H, pid, team, opp, ts, local, S, fuera=None):
    x = A.variables(H, pid, team, opp, ts, local, S["fuera"] if fuera is None else fuera, S["nuevos"], S["titulares"])
    return (x, A.proyectar(x)) if x else (None, None)


def proyeccion(H, pid, team, opp, ts, local, S):
    """Proyección central y una por cada compañero de rotación en duda (como si faltara). None si no hay muestra."""
    x, p = _esc(H, pid, team, opp, ts, local, S)
    if not p or x["mu_min"] < A.MIN_ESP: return None
    alt = {}
    for d in S["duda"] - {pid}:
        r = H.papel(d, ts)
        if r and r["min"] >= MIN_ROT: alt[d] = _esc(H, pid, team, opp, ts, local, S, S["fuera"] | {d})[1]
    return dict(x=x, p=p, alt=alt)


def _actual(H, pid, ts, key, line):
    """Probabilidad de Más del modelo actual de la app (playermodel) con el mismo historial, para comparar en papel."""
    h = H.previos(pid, ts)[-20:][::-1]
    if len(h) < PM.MIN_GAMES: return None
    v, m = [r[key] for r in h], [r["min"] for r in h]
    mu = (.6 * sum(v[:10]) / sum(m[:10]) + .4 * sum(v) / sum(m)) * (.6 * PM._mean(m[:10]) + .4 * PM._mean(m)); e = .6 * PM._mean(m[:10]) + .4 * PM._mean(m)
    sd = PM._sd([a / b * e for a, b in zip(v, m)]) or 0; kind = "count" if key in PM.COUNT_KEYS and mu < 12 else "normal"
    if kind == "normal": sd = max(sd, .18 * mu, 1.0)
    return PM.p_over(dict(mu=mu, sd=sd, kind=kind), line)


def _nom(H, p, S=None): return ((S or {}).get("lesiones", {}).get(p) or {}).get("name") or H.nombre.get(p) or p


# ------------------------------------------------------------------ publicación por partido
def juego(H, g, planteles=None, now=None, oficial=None):
    """g: partido de data.list_games. → dict para la app, sólo con datos existentes."""
    from .data import parse_dt
    now = int(now or time.time()); ts = int(parse_dt(g["date"]).timestamp()); eid = str(g["id"]); eqs = []
    for lado, otro in (("home", "away"), ("away", "home")):
        t, o = str(g[lado]["id"]), str(g[otro]["id"]); S = situacion(H, t, eid, ts, (planteles or {}).get(t), oficial=oficial); aus = []
        r1 = lambda v, n=1: round(float(v), n)
        for p in S["fuera"]:
            pp = H.papel(p, ts); hoy = H.equipo_de(p) == t or p in S["lesiones"]
            if not pp or pp["min"] < MIN_ROT or not hoy: continue
            L = S["lesiones"].get(p) or {}; ju = [q for q in H.eq.get(t, []) if q[0] < ts]; k = 0
            for q in reversed(ju):
                if H.estado(t, q[1], p) != "fuera": break
                k += 1
            aus.append(dict(id=p, nombre=_nom(H, p, S), pos=H.pos.get((t, p)), estado=L.get("status") or "No ha jugado", detalle=L.get("detail"), desde=L.get("since"), partidos_fuera=k,
                            min=r1(pp["min"]), pts=r1(pp["pts"]), reb=r1(pp["reb"]), ast=r1(pp["ast"]), fga=r1(pp["fga"]), uso=r1(pp["usg"])))
        aus.sort(key=lambda a: -a["min"]); jug = []
        disp = [p for (tt, p) in H.pos if tt == t and p not in S["fuera"] and H.equipo_de(p) == t] + list(S["nuevos"])
        for p in dict.fromkeys(disp):
            z = proyeccion(H, p, t, o, ts, lado == "home", S)
            if not z: continue
            x, q = z["x"], z["p"]; st = {}
            for s, v in q["stats"].items():
                am = [a["stats"][s]["mu"] for a in z["alt"].values()]
                st[s] = dict(mu=r1(v["mu"], 2), r=r1(v["r"], 2), base=r1(v["base"], 2), rb=r1(v["r_base"], 2), **(dict(dudas=[r1(min(am + [v["mu"]]), 2), r1(max(am + [v["mu"]]), 2)]) if am else {}))
            vac = sorted(((j, d) for j, d in x["vacantes"].items() if abs(d["cambio"]) * d["min"] >= 3), key=lambda k: -abs(k[1]["cambio"]) * k[1]["min"])[:6]
            jug.append(dict(id=p, nombre=H.nombre.get(p) or (planteles or {}).get(t, {}).get(p), n=x["n_prev"], n20=min(x["n_prev"], 20), min=dict(base=r1(q["min_base"]), li=r1(q["minutos"]), sd=r1(x["min_sd"])),
                            titular=dict(ultimo=bool(x["tit_ult"]), pct10=round(100 * x["tit_w"]), hoy=None if x["titular_hoy"] is None else bool(x["titular_hoy"])), dias=r1(x["dias"]), en_duda=p in S["duda"], stats=st,
                            cambios=[dict(id=j, nombre=_nom(H, j, S), cambio=r1(d["cambio"], 2), falta=j in S["fuera"], min=r1(d["min"]), ast=r1(d["ast"]), uso=r1(d["usg"])) for j, d in vac],
                            con_sin=[dict(id=a["id"], nombre=a["nombre"], **A.con_y_sin(H, p, t, a["id"], ts)) for a in sorted(aus, key=lambda a: (-max(0, x["vacantes"].get(a["id"], {}).get("cambio", 0)) * a["min"], -a["min"]))[:5]]))
        jug.sort(key=lambda j: -j["min"]["li"])
        eqs.append(dict(id=t, abbr=g[lado].get("abbr"), nombre=g[lado].get("name"), local=lado == "home", alineacion="confirmada" if S["confirmada"] else "proyectada", alineacion_ts=S["snap_ts"],
                        ausentes=aus, dudas=[dict(id=p, nombre=_nom(H, p, S), estado=S["lesiones"][p]["status"], min=r1((H.papel(p, ts) or {"min": 0})["min"])) for p in S["duda"]],
                        regresan=[dict(id=p, nombre=_nom(H, p, S)) for p in S["regresa"]], nuevos=[dict(id=p, nombre=(planteles or {}).get(t, {}).get(p)) for p in S["nuevos"]],
                        lesiones_vistas=S["visto"], reporte=dict(ts=S["reporte_ts"], entregado=S["entregado"]) if S["reporte_ts"] else None, ultimo_partido=S["ultimo"][0] if S["ultimo"] else None, jugadores=jug))
    C = A.coef()
    return dict(liga="nba", eid=eid, inicio=ts, ts=now, version=A.VERSION, experimental=True, acepta={s: C["acepta"][s]["LI"] for s in A.STATS}, prueba=C["prueba"], equipos=eqs,
                fuentes=(["Reporte oficial de lesiones de la NBA"] if oficial and oficial.get("ts") else []) + ["ESPN (boxscores, lesiones, plantel)", "SportsDataverse (semilla histórica, CC-BY-4.0)"],
                nota="Modelo experimental: predice mejor que uno sin alineación, pero no le gana al mercado. La probabilidad oficial es la de Pinnacle sin margen.")


# ------------------------------------------------------------------ registro prospectivo y reevaluación
def _pinnacle(eid):
    """Última pareja Más/Menos de Pinnacle por jugador, estadística y línea (prop_odds)."""
    d = {}
    for r in _q("SELECT aid,player,key,side,line,price,ts FROM prop_odds WHERE league='nba' AND eid=? AND src='pinnacle' ORDER BY ts", (str(eid),)): d.setdefault((r["aid"], r["key"]), {}).setdefault(r["line"], {})[r["side"]] = r
    out = {}
    for k, L in d.items():
        L = {l: v for l, v in L.items() if len(v) == 2}
        if not L: continue
        l, v = max(L.items(), key=lambda t: max(z["ts"] for z in t[1].values())); a, b = am_to_prob(v["over"]["price"]), am_to_prob(v["under"]["price"])
        out[k] = dict(line=l, p=a / (a + b), over=v["over"]["price"], under=v["under"]["price"], player=v["over"]["player"])
    return out


def registrar(H, juegos, planteles, now=None, oficial=None):
    """li-v1 congela la primera proyección de cada prop con línea de Pinnacle; li-v1-act guarda la última antes del inicio.
    oficial: {eid: reporte}. Con él sólo se escribe li-v1-of (última, con reporte oficial); las otras dos no cambian."""
    from .data import parse_dt
    from . import experimentos as EXP
    now = int(now or time.time()); n = 0; filas = []
    for g in juegos:
        ts = int(parse_dt(g["date"]).timestamp())
        if ts <= now: continue
        pin = _pinnacle(g["id"]) if oficial is None or (oficial.get(str(g["id"])) or {}).get("ts") else None
        if not pin: continue
        Z = {}
        for lado, otro in (("home", "away"), ("away", "home")):
            t = str(g[lado]["id"]); S = situacion(H, t, g["id"], ts, planteles.get(t), oficial=(oficial or {}).get(str(g["id"])))
            for aid in {a for a, _ in pin if H.equipo_de(a) == t}: Z[aid] = proyeccion(H, aid, t, str(g[otro]["id"]), ts, lado == "home", S)
        for (aid, key), q in pin.items():
            z = Z.get(aid)
            if not z or key not in A.STATS: continue
            s = z["p"]["stats"][key]; filas.append((g["id"], aid, q["player"], key, q["line"], A.p_mas(s["mu"], s["r"], q["line"]), s["mu"], q["p"], q["over"], q["under"], ts, _actual(H, aid, ts, key, q["line"])))
    with history._lock:
        c = EXP._c()
        if c is None: return 0
        for e, a, nom, k, l, p, mu, pr, po, pu, ts, pb in filas:
            base = ("nba", str(e), a, nom, k, l, round(p, 4), round(mu, 3), round(pr, 4), po, pu, round(pr, 4), ts, now, None if pb is None else round(pb, 4))
            cols = "league,eid,pid,name,key,line,p,mu,p_ref,price_over,price_under,p_close,start_ts,created_at,p_base"
            if oficial is not None: n += c.execute(f"INSERT OR REPLACE INTO exp_preds(model,version,{cols}) VALUES('Props NBA (alineación + reporte oficial)','{OFI}',{','.join('?' * 15)})", base).rowcount; continue
            n += c.execute(f"INSERT OR IGNORE INTO exp_preds(model,version,{cols}) VALUES('Props NBA (alineación)','{A.VERSION}',{','.join('?' * 15)})", base).rowcount
            c.execute(f"INSERT OR REPLACE INTO exp_preds(model,version,{cols}) VALUES('Props NBA (alineación, última)','{ACT}',{','.join('?' * 15)})", base)
            c.execute("UPDATE exp_preds SET p_close=? WHERE version=? AND league='nba' AND eid=? AND pid=? AND key=? AND line=? AND graded_at IS NULL", (round(pr, 4), A.VERSION, str(e), a, k, l))
        c.commit()
    return n


def calificar(H, now=None):
    """Resultado real (li_box) de li-v1, li-v1-act y li-v1-of. Si no jugó, se cierra sin resultado."""
    now = int(now or time.time()); n = 0; box = {}
    for (t, e), b in H.box.items(): box.setdefault(e, {}).update(b)
    pend = _q(f"SELECT rowid i,eid,pid,key,line FROM exp_preds WHERE version IN ('{A.VERSION}','{ACT}','{OFI}') AND graded_at IS NULL AND start_ts<?", (now - 3 * 3600,))
    with history._lock:
        c = history._open()
        for r in pend:
            if r["eid"] not in box: continue
            b = box[r["eid"]].get(r["pid"]); v = b[r["key"]] if b and b["min"] > 0 else None
            y = None if v is None or v == r["line"] else int(v > r["line"])
            c.execute("UPDATE exp_preds SET result=?, y=?, graded_at=?, note=? WHERE rowid=?", (v, y, now, None if v is not None else "no jugó", r["i"])); n += 1
        if c is not None: c.commit()
    return n


def _motivos(H, a, b, S):
    """Diferencias relevantes entre dos fotos de insumos, en texto."""
    m = []; f = lambda k: (set(a.get(k) or []), set(b.get(k) or []))
    x, y = f("fuera"); m += [f"Nueva baja: {_nom(H, p, S)}" for p in sorted(y - x)] + [f"Vuelve a estar disponible: {_nom(H, p, S)}" for p in sorted(x - y)]
    x, y = f("duda"); m += [f"Nueva duda: {_nom(H, p, S)}" for p in sorted(y - x) if p not in (a.get("fuera") or [])] + [f"Duda resuelta: {_nom(H, p, S)}" for p in sorted(x - y) if p not in (b.get("fuera") or [])]
    if b.get("titulares") and not a.get("titulares"):
        m.append("Alineación confirmada")
        if a.get("tit_ult"): m += [f"Entra de titular: {_nom(H, p, S)}" for p in sorted(set(b["titulares"]) - set(a["tit_ult"]))]
    elif b.get("titulares") and set(b["titulares"]) != set(a["titulares"]): m.append("Cambió la alineación confirmada")
    if a.get("min_rw") and b.get("min_rw") and abs(a["min_rw"] - b["min_rw"]) >= MAE_MIN: m.append(f"Minutos proyectados (RotoWire): {a['min_rw']:.0f} → {b['min_rw']:.0f}")
    return m


def _historia(L): return [dict(ts=q["ts"], fase=q["fase"], motivos=json.loads(q["motivos"] or "[]"), p_li=q["p_li"], p_pin=q["p_pin"], min=q["min_li"], mu=q["mu_li"]) for q in L][-6:]


def _estado(P):
    """pendiente: algo relevante sin resolver · sin_valor: se revisó y el precio registrado ya no paga · reservas: hay avisos · completo."""
    f = {p["k"] for p in P if p["ok"] == "falla"}
    return "pendiente" if f - {"precio"} else "sin_valor" if f else "reservas" if any(p["ok"] == "aviso" for p in P) else "completo"


def calidad(r, H, z, S, p_pin, pin_ln, now, reevals):
    """Revisión de un prop abierto de NBA. r: fila de prop_picks. → dict(estado, puntos, …). Cada punto: ok | aviso | falla."""
    P = []; add = lambda k, t, ok, d: P.append(dict(k=k, t=t, ok=ok, d=d)); aid, key, sg = str(r["aid"]), r["key"], (lambda p: p if r["side"] == "over" else 1 - p)
    L = S["lesiones"].get(aid) or {}
    add("jugador", "Disponibilidad del jugador", "falla" if aid in S["fuera"] or aid in S["duda"] else "ok", f"{L['status']} · {L.get('detail') or 'sin detalle'}" if L else "Sin reporte de lesión")
    s = z["p"]["stats"].get(key) if z else None; pli = sg(A.p_mas(s["mu"], s["r"], r["line"])) if s else None; pba = sg(A.p_mas(s["base"], s["r_base"], r["line"])) if s else None
    imp = am_to_prob(r["price"]); ofi = p_pin if p_pin is not None else r["p_pin"]; alt = {d: sg(A.p_mas(q["stats"][key]["mu"], q["stats"][key]["r"], r["line"])) for d, q in (z or {}).get("alt", {}).items()} if s else {}
    malo = min(alt.items(), key=lambda t: t[1]) if alt else None; quita = bool(malo and ofi >= imp and ofi + (malo[1] - pli) < imp)
    fu = [d for d in S["fuera"] if d in ((z or {}).get("x") or {}).get("vacantes", {}) and z["x"]["vacantes"][d]["min"] >= MIN_ROT and H.equipo_de(d) == r["_team"]]
    if malo: add("companeros", "Compañeros relevantes", "falla" if quita else "aviso", ("Si falta " + _nom(H, malo[0], S) + (", el precio deja de tener valor" if quita else f", la probabilidad pasa de {pli:.0%} a {malo[1]:.0%}" if round(pli, 2) != round(malo[1], 2) else ", la probabilidad casi no cambia")))
    else: add("companeros", "Compañeros relevantes", "ok", ("Faltan: " + ", ".join(_nom(H, d, S) for d in sorted(fu, key=lambda d: -z["x"]["vacantes"][d]["min"])[:4]) + ". Ya están en la proyección condicionada") if fu else "Sin bajas ni dudas nuevas de rotación")
    if z:
        d = z["p"]["minutos"] - z["p"]["min_base"]; add("minutos", "Minutos esperados", "aviso" if abs(d) >= MAE_MIN else "ok", f"{z['p']['minutos']:.0f} (venía en {z['p']['min_base']:.0f})")
        w = z["x"]["tit_w"]; add("rol", "Estabilidad del rol", "aviso" if .2 < w < .8 or z["x"]["min_sd"] > SD_MIN_P90 else "ok", f"Titular en {round(10 * w)} de sus últimos 10; sus minutos varían ±{z['x']['min_sd']:.0f}")
    else: add("minutos", "Minutos esperados", "falla", "Sin muestra suficiente para proyectar minutos")
    ed = None if not S["visto"] else (now - S["visto"]) / 60; dh = None if not S["ultimo"] else (r["start_ts"] - S["ultimo"][0]) / 60
    add("datos", "Antigüedad de los datos", "falla" if ed is None or ed > VIEJO["lesiones"] else "aviso" if dh is None or dh > VIEJO["historial"] else "ok",
        "Sin reporte de lesiones" if ed is None else f"Lesiones vistas hace {ed:.0f} min; último partido del equipo hace {dh / 1440:.0f} días" if dh is not None else "Sin historial del equipo")
    n = z["x"]["n_prev"] if z else len(H.previos(aid, r["start_ts"])); add("muestra", "Tamaño de muestra", "ok" if n >= 20 else "aviso" if n >= A.MIN_PREV else "falla", f"{min(n, 20)} partidos en la ventana")
    ult = reevals[-1] if reevals else None; camb = [m for q in reevals[1:] for m in json.loads(q["motivos"] or "[]")]; ev = None if ofi is None else (ofi * am_to_dec(r["price"]) - 1) * 100
    add("cambios", "Cambios desde el registro", "aviso" if camb else "ok", ("; ".join(camb[-4:]) + ". Ya se recalculó") if camb else "Ninguno")
    if pin_ln is not None and abs(pin_ln - r["line"]) > 1e-9:      # movió la línea: el último precio guardado ya no describe al mercado de hoy
        contra = (pin_ln < r["line"]) == (r["side"] == "over"); add("precio", "Precio contra Pinnacle ahora", "falla" if contra else "ok", f"Pinnacle movió la línea de {r['line']:g} a {pin_ln:g}, {'en contra' if contra else 'a favor'} del pick")
    else: add("precio", "Precio contra Pinnacle ahora", "aviso" if p_pin is None else "falla" if ev < 0 else "ok", "Sin precio actual de Pinnacle para esa línea" if p_pin is None else f"EV {ev:+.1f}%" + (": ya no tiene valor al precio registrado" if ev < 0 else ""))
    if s: add("incertidumbre", "Incertidumbre", "aviso" if pli < imp else "ok", f"Condicionada {pli:.0%}, sin alineación {pba:.0%}; el precio pide {imp:.0%}")
    if s and p_pin is not None: add("coherencia", "Coherencia con el mercado", "aviso" if abs(pli - p_pin) > .12 else "ok", f"Pinnacle {p_pin:.0%}, modelo condicionado {pli:.0%}")
    ac = A.coef()["acepta"].get(key, {}).get("LI"); add("validacion", "Validación del modelo", "ok" if ac else "aviso", "Mejora comprobada fuera de muestra; no le gana al mercado" if ac else "Sin mejora comprobada en esta estadística")
    est = _estado(P)
    rd = lambda v, k=4: None if v is None else round(v, k)
    return dict(estado=est, puntos=P, p_li=rd(pli), p_base=rd(pba), mu_li=rd(s["mu"], 2) if s else None, mu_base=rd(s["base"], 2) if s else None, min_li=rd(z["p"]["minutos"], 1) if z else None, min_base=rd(z["p"]["min_base"], 1) if z else None,
                p_pin=rd(p_pin), ev=rd(ev, 2), precio_pide=rd(imp), version=A.VERSION, confirmada=S["confirmada"], ts=now,
                historia=_historia(reevals))


def reevaluar(H, picks, planteles, now=None):
    """picks: filas abiertas de prop_picks (NBA). Guarda la foto original y una fila nueva por cada cambio relevante; devuelve {id: calidad}."""
    now = int(now or time.time()); out = {}; cache = {}; PIN = {}
    from .minutos import last_before_start
    for r in picks:
        t = H.equipo_de(str(r["aid"])); g = next((x for x in planteles.get("_juegos", []) if str(x["id"]) == str(r["eid"])), None)
        if not g or r["start_ts"] <= now: continue
        lado = "home" if str(g["home"]["id"]) == t else "away" if str(g["away"]["id"]) == t else None
        if not lado: continue
        opp = str(g["away" if lado == "home" else "home"]["id"]); k = (r["eid"], t)
        if k not in cache: cache[k] = situacion(H, t, r["eid"], r["start_ts"], planteles.get(t), oficial=(planteles.get("_oficial") or {}).get(str(r["eid"])))
        S = cache[k]
        if r["eid"] not in PIN: PIN[r["eid"]] = _pinnacle(r["eid"])
        pin_ln = (PIN[r["eid"]].get((str(r["aid"]), r["key"])) or {}).get("line"); z = proyeccion(H, str(r["aid"]), t, opp, r["start_ts"], lado == "home", S); r = dict(r, _team=t)
        rot = lambda s: sorted(p for p in s if H.equipo_de(p) == t and (H.papel(p, r["start_ts"]) or {"min": 0})["min"] >= MIN_ROT)
        tu = sorted(p for p, b in H.box.get((t, S["ultimo"][1]), {}).items() if b["tit"]) if S["ultimo"] else None; rw = None
        try:
            m = last_before_start("nba", r["eid"], g[lado]["name"]); rw = next((float(p["proj"]) for p in m or [] if p.get("proj") and PMN(p["name"]) == PMN(r["player"])), None)
        except Exception: pass
        ins = dict(fuera=rot(S["fuera"]), duda=rot(S["duda"]), titulares=sorted(S["titulares"]) if S["titulares"] else None, tit_ult=tu, min_rw=rw)
        pin = _q("SELECT close_p FROM prop_picks WHERE id=?", (r["id"],)); pp = pin[0]["close_p"] if pin else None
        prev = _q("SELECT * FROM prop_reeval WHERE pick_id=? ORDER BY ts, id", (r["id"],)); mot = _motivos(H, json.loads(prev[-1]["insumos"]), ins, S) if prev else []
        if not prev or mot:
            C = calidad(r, H, z, S, pp, pin_ln, now, prev); fase = "actualizada" if prev else "original"
            if not prev and now - r["created_at"] > 1800: mot = ["Primera revisión, posterior al registro del pick"]
            with history._lock:
                c = _c(); c.execute("INSERT INTO prop_reeval(pick_id,ts,fase,motivos,version,p_li,mu_li,min_li,p_base,p_pin,ev,estado,insumos) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
                                    (r["id"], now, fase, json.dumps(mot, ensure_ascii=False), A.VERSION, C["p_li"], C["mu_li"], C["min_li"], C["p_base"], C["p_pin"], C["ev"], C["estado"], json.dumps(ins))); c.commit()
            prev = _q("SELECT * FROM prop_reeval WHERE pick_id=? ORDER BY ts, id", (r["id"],))
        out[r["id"]] = calidad(r, H, z, S, pp, pin_ln, now, prev)
    return out


def PMN(s):
    from .intel import norm_name
    return norm_name(s)


def calidad_general(r, now):
    """Otras ligas (NHL, NFL): sin modelo de alineación. Sólo lo que sí se puede comprobar; lo demás se dice que falta."""
    P = []; add = lambda k, t, ok, d: P.append(dict(k=k, t=t, ok=ok, d=d))
    L = _q("SELECT status,bucket,detail,seen,team_id FROM inj_cur WHERE league=? AND pid=?", (r["league"], str(r["aid"]))); v = _q("SELECT MAX(seen) s FROM inj_cur WHERE league=?", (r["league"],)); v = v[0]["s"] if v else None
    add("jugador", "Disponibilidad del jugador", "falla" if L else "ok", f"{L[0]['status']} · {L[0]['detail'] or 'sin detalle'}" if L else "Sin reporte de lesión")
    add("datos", "Antigüedad de los datos", "falla" if not v or now - v > VIEJO["lesiones"] * 60 else "ok", f"Lesiones vistas hace {(now - v) / 60:.0f} min" if v else "Sin reporte de lesiones")
    ev = None if r.get("close_p") is None else (r["close_p"] * am_to_dec(r["price"]) - 1) * 100
    add("precio", "Precio contra Pinnacle ahora", "falla" if ev is not None and ev < 0 else "ok" if ev is not None else "aviso", "Sin precio actual de Pinnacle" if ev is None else f"Contra Pinnacle ahora: {ev:+.1f}%")
    add("companeros", "Compañeros y alineación", "aviso", "No hay modelo de alineación validado para esta liga")
    return dict(estado=_estado(P), puntos=P, ev=None if ev is None else round(ev, 2), p_pin=r.get("close_p"), ts=now)


# ------------------------------------------------------------------ entrada desde main
_CTX = dict(ts=0)


async def contexto(now=None):
    """Historia + partidos de NBA próximos + planteles (caché de 10 min por corrida)."""
    from . import data
    from .propvalor import roster
    now = int(now or time.time())
    if _CTX.get("ts") and now - _CTX["ts"] < 600: return _CTX
    H = A.historia(); gs = await data.list_games("nba"); gs = gs[0] if isinstance(gs, tuple) else gs
    gs = [g for g in gs or [] if g.get("state") == "pre" and data.parse_dt(g.get("date")) and data.parse_dt(g["date"]).timestamp() < now + 48 * 3600]; pl = {"_juegos": gs}
    for g in gs:
        for l in ("home", "away"):
            t = str(g[l]["id"])
            if t in pl: continue
            try: r = await roster("nba", t)
            except Exception: r = None
            if r and len(r) >= 10: pl[t] = r
    from . import nba_reporte as R
    of, est = {}, dict(ok=False, error="no consultado")
    try:
        import asyncio
        est = await asyncio.to_thread(R.actualizar)
        with history._lock:
            c = R._c()
            if c is not None: of = {str(g["id"]): R.de_partido(c, R.fecha_et(data.parse_dt(g["date"])), str(g["home"]["id"]), str(g["away"]["id"]), now) for g in gs}
    except Exception as ex: est = dict(ok=False, error=type(ex).__name__)                    # la fuente oficial se cayó: se sigue con ESPN y se dice
    of = {e: r for e, r in of.items() if r.get("ts") and now - r["ts"] < 14 * 3600}      # un reporte de ayer no describe el partido de hoy
    pl["_oficial"] = of; _CTX.update(ts=now, H=H, juegos=gs, planteles=pl, oficial=of, reporte=est); return _CTX


async def enriquecer(b, now=None):
    """Agrega `calidad` a los props abiertos de /api/props_valor y registra li-v1. Nunca cambia el pick."""
    now = int(now or time.time()); ab = [r for r in b.get("picks") or [] if r["status"] == "PENDIENTE" and r["start_ts"] > now]; Q = {}
    try:
        x = await contexto(now); b["li"] = dict(nuevas=registrar(x["H"], x["juegos"], x["planteles"], now), con_oficial=registrar(x["H"], x["juegos"], x["planteles"], now, x.get("oficial") or {}), calificadas=calificar(x["H"], now))
        Q = reevaluar(x["H"], [r for r in ab if r["league"] == "nba"], x["planteles"], now)
    except Exception as ex: b["li_error"] = type(ex).__name__
    for r in b.get("picks") or []:      # ya empezó: sólo la última revisión que se hizo antes del inicio
        if r["league"] != "nba" or r["start_ts"] > now: continue
        h = _q("SELECT * FROM prop_reeval WHERE pick_id=? AND ts<? ORDER BY ts,id", (r["id"], r["start_ts"]))
        if h: r["calidad"] = dict(estado=h[-1]["estado"], puntos=[], cerrada=True, historia=_historia(h), ts=h[-1]["ts"])
    for r in ab:
        if r["id"] in Q: r["calidad"] = Q[r["id"]]
        elif r["league"] != "nba": r["calidad"] = calidad_general(r, now)
        else: r["calidad"] = dict(estado="pendiente", puntos=[dict(k="datos", t="Datos", ok="falla", d="No se pudo revisar la alineación en esta corrida")], ts=now)
    return b
