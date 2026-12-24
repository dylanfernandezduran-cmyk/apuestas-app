"""NFL · acarreos de corredores con las ausencias del equipo (nfl-ausencias-v1, EXPERIMENTAL, laboratorio exp. 29c).

Compara dos versiones del mismo modelo: con el historial del jugador solo, y corregido por el hueco NUEVO que dejan los compañeros que faltan
(cuánto cambia su ausencia respecto a los últimos 8 partidos del propio jugador). Coeficientes congelados en server/datos/nfl_ausencias_v1.json.
Sólo acarreos: yardas por tierra, recepciones y yardas de recepción no cumplieron el criterio con lo que se sabe antes del partido.
No genera picks. Se registra antes de cada partido junto al precio de Pinnacle (exp_preds) para medirlo."""
from __future__ import annotations

import asyncio, json, math, os

from . import history

VERSION, MODELO, CLAVE = "nfl-ausencias-v1", "Acarreos NFL con ausencias", "rush_att"
ESPN = {"LAR": "LA", "WSH": "WAS"}
GRUPO = {"QB": "QB", "RB": "RB", "FB": "RB", "HB": "RB", "WR": "WR", "TE": "TE"}
_COEF, _LOCK = None, asyncio.Lock()          # el candado evita que 16 partidos pedidos a la vez repitan la misma consulta a Pinnacle y ESPN


def coef():
    global _COEF
    if _COEF is None: _COEF = json.load(open(os.path.join(os.path.dirname(__file__), "datos", "nfl_ausencias_v1.json"), encoding="utf-8"))
    return _COEF


def variables(filas, pid, conoc, antes=None):
    """filas: [(semana, pid, nombre, pos, acarreos, targets, completos)] del EQUIPO en la temporada. conoc(pid, nombre) → True fuera / False juega / None sin noticia.
    -> dict(x, n, faltan) o None. Sólo usa semanas anteriores a `antes`."""
    C = coef(); filas = [f for f in filas if GRUPO.get(f[3]) and f[4] + f[5] + f[6] > 0 and (antes is None or f[0] < antes)]
    sem = sorted({f[0] for f in filas}); P = {}
    for w, p, nm, pos, ca, ta, co in filas: P.setdefault(p, dict(nombre=nm, g=GRUPO[pos], j={}))["j"][w] = (ca, ta, co * 1.55); P[p]["g"] = GRUPO[pos]
    yo = P.get(pid)
    if not yo or len(yo["j"]) < C["minp"]: return None
    v = sorted(yo["j"])[-C["K"]:]; x = {k: 0.0 for k in C["cols"]}; faltan = []
    for p, o in P.items():
        u = sorted(o["j"])
        if p == pid or len(u) < 3: continue
        r = [sum(o["j"][w][i] for w in u[-10:]) / len(u[-10:]) for i in range(3)]
        if not (r[1] >= C["rol"]["targets"] or r[0] >= C["rol"]["carries"] or r[2] >= 10): continue
        k = conoc(p, o["nombre"]); f = float(k) if k is not None else float(len(sem) >= 2 and sem[-1] not in o["j"] and sem[-2] not in o["j"])
        ch = f - sum(w not in o["j"] for w in v) / len(v); m = "_m" if o["g"] == yo["g"] else "_o"
        x["v_targets" + m] += ch * r[1] / C["esc"]["targets"]; x["v_carries" + m] += ch * r[0] / C["esc"]["carries"]
        if o["g"] == "QB": x["v_qb"] += ch * r[2] / 35
        if abs(ch) >= .1: faltan.append(dict(nombre=o["nombre"], pos=o["g"], fuera=bool(f), cambio=round(ch, 2), acarreos=round(r[0], 1), targets=round(r[1], 1), hoy=k))
    faltan.sort(key=lambda z: -abs(z["cambio"]) * (z["acarreos"] + z["targets"] * .4)); return dict(x=x, n=len(v), faltan=faltan)


def proyectar(x, previos, linea=None):
    """previos: acarreos del jugador en la temporada (todos sus partidos, en orden)."""
    from .futbol_jugadores import nb_sf
    C = coef(); S = C["stats"]["carries"]; h = previos[-C["K"]:]; m0 = (sum(h) + C["k"] * S["media"]) / (len(h) + C["k"])
    if m0 < S["min"]: return None
    e = lambda b, v=(): math.exp(max(-9, min(7, b[0] + b[1] * math.log(m0) + sum(c * max(-3, min(3, x[k])) for c, k in zip(b[2:], v)))))
    a, b = e(S["base"]), e(S["coef"], C["cols"]); o = dict(mu0=m0, mu_sin=round(a, 2), mu_con=round(b, 2))
    if linea is not None: o.update(p_sin=round(nb_sf(linea, a, S["r_base"]), 4), p_con=round(nb_sf(linea, b, S["r"]), 4))
    return o


def estados(plantel, reporte):
    """-> {nombre: True fuera | False juega} de un equipo. El reporte de ESPN sólo trae los 25 movimientos más recientes, así que una baja larga se pierde: por eso
    manda el plantel (reserva de lesionados, suspendidos, equipo de práctica). «Active» NO cuenta como que juega: ESPN lo pone también a quien
    el entrenador deja fuera (MarShawn Lloyd, 20-dic-2026). Esos casos quedan en la regla probada: fuera si no tocó el balón en los dos últimos partidos."""
    from .experimentos import _norm
    from .injuries import _entry
    R, nombres = {}, set()
    for i in reporte or []:
        e = _entry(i)
        if e["bucket"]: R[_norm(e["name"] or "")] = e["bucket"] in ("out", "doubt")
    for g in (plantel or {}).get("athletes") or []:
        fuera = g.get("position") in ("injuredReserveOrOut", "suspended", "practiceSquad")
        for a in g.get("items") or []:
            k = _norm(a.get("displayName") or ""); nombres.add(k)
            if fuera: R[k] = True
    return R, nombres


async def estados_de(ids):
    """Plantel y reporte de los dos equipos. Si ESPN no responde: None (se usa sólo inj_cur y la regla de respaldo)."""
    from .cache import get_json
    from .config import ESPN, LEAGUES
    b = f"{ESPN}/{LEAGUES['nfl']['path']}"; rep, *pl = await asyncio.gather(get_json(f"{b}/injuries", ttl=600), *[get_json(f"{b}/teams/{t}/roster", ttl=3600) for t in ids])
    por = {str(t.get("id")): t.get("injuries") for t in (rep or {}).get("injuries") or []}; o = {}
    for t, p in zip(ids, pl):
        ab = ((p or {}).get("team") or {}).get("abbreviation")
        if ab and p.get("athletes"): o[ab] = estados(p, por.get(str(t)))
    return o


def de_jugador(c, nombre, equipo, linea, est=None):
    """Proyección de acarreos de hoy. equipo: abreviatura de ESPN. None si no es corredor, no hay historial suficiente o cambió de equipo."""
    from .experimentos import _norm
    t = ESPN.get(equipo, equipo); s = c.execute("SELECT MAX(season) FROM nfl_jp").fetchone()[0]; k = _norm(nombre)
    filas = c.execute("SELECT week, player_id, name, position, COALESCE(carries,0), COALESCE(targets,0), COALESCE(completions,0) FROM nfl_jp WHERE season=? AND team=? ORDER BY week", (s, t)).fetchall()
    ids = {f[1] for f in filas if _norm(f[2]) == k and GRUPO.get(f[3]) == "RB"}
    if len(ids) != 1: return None
    pid = ids.pop(); ult = c.execute("SELECT team FROM nfl_jp WHERE player_id=? AND season=? ORDER BY week DESC LIMIT 1", (pid, s)).fetchone()
    if ult[0] != t: return None
    les = {_norm(n): b for n, b in c.execute("SELECT name, bucket FROM inj_cur WHERE league='nfl'")}
    e, plantel = (est or {}).get(equipo) or ({}, None)

    def conoc(p, n):
        k = _norm(n)
        if k in e: return e[k]
        if plantel and k not in plantel: return True          # ya no está en el equipo
        return {"out": True, "doubt": True, "dtd": False}.get(les.get(k))
    V = variables(filas, pid, conoc)
    if not V: return None
    prev = [r[0] for r in c.execute("SELECT COALESCE(carries,0) FROM nfl_jp WHERE player_id=? AND season=? AND COALESCE(carries,0)+COALESCE(targets,0)+COALESCE(completions,0)>0 ORDER BY week", (pid, s))]
    q = proyectar(V["x"], prev, linea); h, u = prev[-coef()["K"]:], prev[-3:]; m, m3 = sum(h) / max(len(h), 1), sum(u) / max(len(u), 1)
    # papel inestable: sus últimos 3 partidos se alejan de la ventana del modelo, que aún no lo refleja. Sólo avisa; no cambia el número
    return dict(q, linea=linea, n=V["n"], faltan=V["faltan"][:6], prom=round(m, 1), ult3=round(m3, 1), rol_cambio=abs(m3 - m) >= max(3, .3 * m), version=VERSION) if q else None


def anotar(item, now, est=None):
    """Desde propmed: agrega r['aus'] a los acarreos y registra la predicción antes del partido (24 h). No toca pm_preds."""
    from . import experimentos as EX
    n = 0
    with history._lock:
        c = EX._c()
        if c is None or not c.execute("SELECT 1 FROM sqlite_master WHERE name='nfl_jp'").fetchone() or not c.execute("SELECT 1 FROM sqlite_master WHERE name='inj_cur'").fetchone(): return 0
        for r in item["rows"]:
            if r.get("key") != CLAVE or r.get("line") is None: continue
            a = de_jugador(c, r["player"], r.get("team"), float(r["line"]), est)
            if not a: continue
            r["aus"] = a
            if not now < item["start_ts"] <= now + 86400: continue
            nota = "faltan: " + ", ".join(f["nombre"] for f in a["faltan"] if f["fuera"] and f["cambio"] > 0) if any(f["fuera"] and f["cambio"] > 0 for f in a["faltan"]) else None
            cur = c.execute("INSERT OR IGNORE INTO exp_preds(model,version,league,eid,pid,name,key,line,p,mu,p_ref,price_over,price_under,p_close,start_ts,created_at,note,p_base) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                            (MODELO, VERSION, item["league"], item["eid"], r["aid"], r["player"], CLAVE, float(r["line"]), a["p_con"], a["mu_con"], r.get("p_pin"), r.get("over_price"), r.get("under_price"), r.get("p_pin"), item["start_ts"], now, nota, a["p_sin"])); n += cur.rowcount or 0
            c.execute("UPDATE exp_preds SET p_close=? WHERE version=? AND eid=? AND pid=? AND key=? AND line=? AND y IS NULL", (r.get("p_pin"), VERSION, item["eid"], r["aid"], CLAVE, float(r["line"])))
        c.commit()
    return n


async def juego(eid):
    """Para /api/alineacion/nfl/{eid}: corredores con línea de acarreos en Pinnacle."""
    from . import propmed as PMED
    async with _LOCK: await PMED.endpoint()
    it = next((i for i in PMED._C["board"] if i["eid"] == str(eid)), None)
    if not it: return None
    S = coef()["stats"]["carries"]
    return dict(liga="nfl", eid=str(eid), version=VERSION, experimental=True, stat=CLAVE, prueba=S["prueba"], fuentes=["nflverse (CC-BY-4.0)", "ESPN: plantel y lesiones", "Pinnacle: línea"],
                jugadores=[dict(id=str(r["aid"]), nombre=r["player"], equipo=r["team"], p_pin=r.get("p_pin"), **r["aus"]) for r in it["rows"] if r.get("aus")])
