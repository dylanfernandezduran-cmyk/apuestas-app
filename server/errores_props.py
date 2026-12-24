"""Registro de errores predictivos de props (NBA): qué pasó de verdad en cada pick calificado, ganado o perdido.

No busca culpables en cada derrota. Revisa los MISMOS hechos en ganados y perdidos y sólo habla de un patrón cuando hay muestra:
  · hecho = algo comprobable que ocurrió (cambió una baja después del registro, cambiaron los titulares, minutos o uso fuera de lo normal…)
  · sin ningún hecho → «Variabilidad natural»: un pronóstico de 56 % pierde 44 de cada 100 veces y sigue siendo correcto
  · patrón = con un hecho dado se pierde más de lo que decía la probabilidad, con ≥ 30 casos y corrección por comparaciones múltiples
  · «Mala calibración» nunca se asigna a un pick: sólo a un grupo completo (estadística × lado)
«Normal» = el rango donde cayó el 80 % de 81 mil jugador-partido de 2022-23 a 2025-26 con el modelo li-v1: ±7.0 minutos y 0.64 a 1.40 veces su uso por minuto.
"""
from __future__ import annotations

import json
import math
import time

from . import alineacion as A
from . import impacto as I
from . import history
from .odds import am_to_prob

VER = "err-v1"
MIN_80, USO_80 = 7.0, (0.64, 1.40)
MIN_N = 30
MUEVE = .02                      # una baja o un regreso cuenta como hecho sólo si movía 2 puntos o más la probabilidad de ESE prop
CAT = {
    "lesiones": ("Lesiones", "Después de registrar el pick cambió quién jugaba, y eso movía 2 puntos o más la probabilidad."),
    "alineaciones": ("Alineaciones", "Cambió el quinteto titular respecto al del partido previo sin que una baja conocida lo explicara."),
    "minutos": ("Minutos", "Jugó más de 7 minutos arriba o abajo de lo esperado."),
    "rotaciones": ("Rotaciones", "Un compañero de 20+ minutos jugó menos de la mitad de lo normal (lesión en el partido, faltas o decisión del entrenador)."),
    "rol": ("Cambios de rol", "Su participación por minuto (tiros, libres y pérdidas) salió de su rango normal. Es casi el resultado mismo: con uso alto pierde el «Menos» y con uso bajo pierde el «Más»."),
    "datos": ("Datos desactualizados", "El dato de lesiones o el historial estaba viejo al registrar el pick."),
    "implementacion": ("Error de implementación", "El precio guardado no era compatible con la probabilidad de referencia."),
    "liquidacion": ("Error de liquidación", "El resultado guardado no coincide con el boxscore oficial."),
    "calibracion": ("Mala calibración", "Sólo por grupo: aciertos distintos a los que prometía la probabilidad."),
    "natural": ("Variabilidad natural", "No cambió nada relevante: el resultado estaba dentro de lo que el pronóstico permitía."),
}


DESPUES = ("minutos", "rotaciones", "rol")          # salen del boxscore final: describen el partido, no pueden usarse para predecirlo (exp. 32)


def _c():
    c = history._open()
    if c is None: return None
    c.execute("CREATE TABLE IF NOT EXISTS prop_errores(pick_id INTEGER PRIMARY KEY, version TEXT, ts INTEGER, hechos TEXT, detalle TEXT)")
    return c


def lesiones_en(team, ts):
    """Reporte de lesiones del equipo tal como se había visto en el momento `ts` (reconstruido de inj_events). → {pid: bucket}"""
    from .injuries import bucket
    d = {}
    for e in I._q("SELECT pid,ts,kind,new FROM inj_events WHERE league='nba' AND team_id=? AND ts<=? ORDER BY ts", (str(team), ts)):
        if e["kind"] == "salio": d.pop(e["pid"], None)
        else: d[e["pid"]] = bucket(e["new"])
    return d


def _segun(H, team, ts_juego, ts_reg):
    """Quién se daba por ausente al registrar: los que faltaron al partido anterior a ese momento, corregidos con el reporte de lesiones de entonces."""
    prev = [g for g in H.eq.get(team, []) if g[0] < min(ts_reg, ts_juego)]; les = lesiones_en(team, ts_reg)
    f = {p for (t, p) in H.pos if t == team and prev and H.estado(team, prev[-1][1], p) == "fuera"}
    out = {p for p, b in les.items() if b in ("out", "doubt")}; duda = {p for p, b in les.items() if b == "dtd"}
    return (f - {p for p in f if p not in les and _reciente(H, team, prev, p)}) | out, duda, prev[-1] if prev else None


def _reciente(H, team, prev, p): return any(H.estado(team, g[1], p) != "fuera" for g in prev[-4:-1])


def analizar(H, r):
    """r: fila calificada de prop_picks. → dict(hechos, detalle) o None si todavía no hay boxscore."""
    eid, pid, ts = str(r["eid"]), str(r["aid"]), r["start_ts"]
    team = next((t for (t, e), b in H.box.items() if e == eid and pid in b), None)
    if not team: return None
    b = H.box[(team, eid)][pid]; j = next(g for g in H.eq[team] if g[1] == eid); h, d = [], {}
    n = H.nombre.get; real = b[r["key"]] if r["key"] in b else None
    if real is not None and b["min"] > 0:
        gano = None if real == r["line"] else (real > r["line"]) == (r["side"] == "over")
        if r["actual"] is not None and (float(r["actual"]) != float(real) or (gano is not None and gano != (r["status"] == "GANADO"))):
            h.append("liquidacion"); d["liquidacion"] = f"Guardado {r['actual']:g}, boxscore {real}"
    if abs(am_to_prob(r["price"]) - r["p_pin"]) > .12: h.append("implementacion"); d["implementacion"] = "Precio y probabilidad difieren más de 12 puntos"
    fu0, duda, prev = _segun(H, team, ts, r["created_at"]); fu1 = {p for p in {q for (t, q) in H.pos if t == team} if H.estado(team, eid, p) == "fuera"}
    rot = lambda p: p != pid and (H.papel(p, ts) or {"min": 0})["min"] >= I.MIN_ROT and any(q["team"] == team for q in H.previos(p, ts)[-10:])
    nb, vu = [p for p in fu1 - fu0 if rot(p)], [p for p in fu0 - fu1 if rot(p) and H.box[(team, eid)].get(p, {}).get("min", 0) > 0]
    x = A.variables(H, pid, team, j[3], ts, j[4], fu0 - {pid}); p = A.proyectar(x) if x and x["mu_min"] >= A.MIN_ESP else None; mueve = None
    if (nb or vu) and p and r["key"] in p["stats"]:
        q = A.proyectar(A.variables(H, pid, team, j[3], ts, j[4], fu1 - {pid}))["stats"][r["key"]]; s = p["stats"][r["key"]]; mueve = A.p_mas(q["mu"], q["r"], r["line"]) - A.p_mas(s["mu"], s["r"], r["line"]); d["_mueve"] = round(mueve if r["side"] == "over" else -mueve, 4)
    if (nb or vu) and (abs(mueve) >= MUEVE if mueve is not None else any(H.papel(q, ts)["min"] >= 20 for q in nb + vu)): h.append("lesiones"); d["lesiones"] = "; ".join(([("Faltaron: " + ", ".join(n(p) for p in nb))] if nb else []) + ([("Volvieron: " + ", ".join(n(p) for p in vu))] if vu else []))
    if prev:
        t0 = {q for q, z in H.box[(team, prev[1])].items() if z["tit"]}; t1 = {q for q, z in H.box[(team, eid)].items() if z["tit"]}
        sor = [q for q in t0 - t1 if q not in fu0 and q not in nb]
        if len(t0) == len(t1) == 5 and sor: h.append("alineaciones"); d["alineaciones"] = "Salió del quinteto: " + ", ".join(n(q) for q in sor)
    if p:
        dm = b["min"] - p["minutos"]
        if abs(dm) > MIN_80: h.append("minutos"); d["minutos"] = f"Jugó {b['min']}, se esperaban {p['minutos']:.0f}"
        if b["min"] >= 12:
            u = b["usg"] / b["min"] / max(x["r_usg"], 1e-6)
            if not USO_80[0] <= u <= USO_80[1]: h.append("rol"); d["rol"] = f"Participación por minuto {u:.0%} de lo habitual"
        s = p["stats"].get(r["key"])
        if s: q = A.p_mas(s["mu"], s["r"], r["line"]); d["_li"] = round(q if r["side"] == "over" else 1 - q, 4)
        d["_min"] = [round(p["minutos"], 1), b["min"]]
    cor = [q for q, z in H.box[(team, eid)].items() if q != pid and z["min"] > 0 and len(H.previos(q, ts)) >= 10 and (H.papel(q, ts) or {"min": 0})["min"] >= 20 and z["min"] < .5 * H.papel(q, ts)["min"]]
    if cor: h.append("rotaciones"); d["rotaciones"] = "Jugaron muy poco: " + ", ".join(f"{n(q)} ({H.box[(team, eid)][q]['min']} min)" for q in cor)
    rv = I._q("SELECT * FROM prop_reeval WHERE pick_id=? ORDER BY ts,id LIMIT 1", (r["id"],))
    if prev and r["created_at"] - prev[0] > 6 * 86400: h.append("datos"); d["datos"] = "El último partido guardado del equipo tenía más de 6 días"
    if rv: d["_original"] = dict(p_li=rv[0]["p_li"], estado=rv[0]["estado"])
    d["_real"] = real
    return dict(hechos=h or ["natural"], detalle=d)


def actualizar(H, now=None):
    """Clasifica los props de NBA calificados que falten. El registro no se reescribe."""
    now = int(now or time.time()); n = 0
    with history._lock:
        if _c() is None: return 0
    for r in I._q("SELECT p.* FROM prop_picks p LEFT JOIN prop_errores e ON e.pick_id=p.id WHERE p.league='nba' AND p.status IN ('GANADO','PERDIDO') AND e.pick_id IS NULL"):
        a = analizar(H, r)
        if not a: continue
        with history._lock:
            c = _c(); c.execute("INSERT OR IGNORE INTO prop_errores VALUES(?,?,?,?,?)", (r["id"], VER, now, json.dumps(a["hechos"]), json.dumps(a["detalle"], ensure_ascii=False))); c.commit()
        n += 1
    return n


def _z(gan, esp, var): return (gan - esp) / math.sqrt(var) if var > 0 else 0.0
def _pv(z): return math.erfc(abs(z) / math.sqrt(2))


def _bh(L, q=.10):
    """Marca `significativo` con Benjamini-Hochberg entre los grupos con muestra suficiente."""
    M = sorted([x for x in L if x["n"] >= MIN_N], key=lambda x: x["p"]); k = max([i + 1 for i, x in enumerate(M) if x["p"] <= q * (i + 1) / len(M)] or [0])
    for x in L: x["concluye"] = x["n"] >= MIN_N; x["significativo"] = False
    for x in M[:k]: x["significativo"] = True
    return L


def _grupo(rs):
    n, g = len(rs), sum(r["status"] == "GANADO" for r in rs); e = sum(r["p_pin"] for r in rs); D = {}
    for r in rs: D[r["eid"]] = D.get(r["eid"], 0) + (r["status"] == "GANADO") - r["p_pin"]
    z = _z(g, e, max(sum(r["p_pin"] * (1 - r["p_pin"]) for r in rs), sum(v * v for v in D.values())))      # los props de un mismo partido no son independientes
    return dict(n=n, ganados=g, pct=round(100 * g / n, 1) if n else None, esperado=round(100 * e / n, 1) if n else None, p=round(_pv(z), 4), z=round(z, 2))


def tablero(limit=30):
    """Datos para la página Errores y para NRNM Intelligence."""
    with history._lock:
        if _c() is None: return None
    from .propvalor import _shape, _ensure
    _ensure()
    rs = I._q("SELECT p.id,p.eid,p.player,p.team,p.key,p.label,p.side,p.line,p.price,p.p_pin,p.p_model,p.close_p,p.close_ts,p.status,p.actual,p.start_ts,p.created_at,p.home,p.away,e.hechos,e.detalle FROM prop_picks p "
              "JOIN prop_errores e ON e.pick_id=p.id ORDER BY p.start_ts DESC, p.id DESC")
    for r in rs: r["hechos"] = json.loads(r["hechos"]); r["detalle"] = json.loads(r["detalle"])
    if not rs: return None
    H = [dict(k=k, nombre=CAT[k][0], que=CAT[k][1], despues=k in DESPUES, **_grupo([r for r in rs if k in r["hechos"]])) for k in CAT if k != "calibracion"]; _bh(H)
    G = {}
    for r in rs: G.setdefault((r["label"], "Más" if r["side"] == "over" else "Menos"), []).append(r)
    K = [dict(grupo=f"{a} · {b}", **_grupo(v)) for (a, b), v in G.items()]; _bh(K); K.sort(key=lambda x: -x["n"])
    li = [r for r in rs if r["detalle"].get("_li") is not None]; y = lambda r: float(r["status"] == "GANADO")
    br = lambda f: round(sum((f(r) - y(r)) ** 2 for r in li) / len(li), 4) if li else None
    cl = [v for v in (_shape(r)["clv"] for r in rs) if v is not None]
    return dict(version=VER, total=_grupo(rs), hechos=H, calibracion=K, min_n=MIN_N, clv=round(sum(cl) / len(cl), 2) if cl else None, clv_n=len(cl),
                brier=dict(n=len(li), pinnacle=br(lambda r: r["p_pin"]), actual=br(lambda r: r["p_model"]), li=br(lambda r: r["detalle"]["_li"])),
                recientes=[dict(id=r["id"], eid=r["eid"], jugador=r["player"], equipo=r["team"], prop=f"{'Más' if r['side'] == 'over' else 'Menos'} de {r['line']:g} {r['label'].lower()}", cuota=r["price"], p=r["p_pin"], status=r["status"], real=r["actual"], ts=r["start_ts"],
                                hechos=[CAT[k][0] for k in r["hechos"]], detalle=[v for k, v in r["detalle"].items() if not k.startswith("_")], minutos=r["detalle"].get("_min"), p_li=r["detalle"].get("_li")) for r in rs[:limit]],
                nota="Los mismos hechos se revisan en ganados y perdidos. Un patrón sólo cuenta con 30 casos o más y si se separa de lo que prometía la probabilidad.")
