"""Ausencias NBA: qué deja libre cada jugador que falta, quién lo absorbe y cómo quedan los 240 minutos del equipo.

Todo sale de li-v1 (server/alineacion.py), que ya está probado: aquí sólo se le pregunta dos veces, «si juega» y «si no juega», con lo demás igual.
La diferencia es el efecto de ESA ausencia. li-v1 encoge hacia la liga, así que dos partidos raros sin un compañero no mueven la proyección.
Aparte, y sin mezclarlo, se dan los partidos COMPLETOS con y sin el compañero (con_y_sin). No son minutos sin compartir cancha: eso exige jugada por
jugada y no se afirma aquí.
"""
from __future__ import annotations

import math

from . import alineacion as A

MIN_ROT = 12
CLAVES = ("pts", "reb", "ast", "fg3", "fga", "tov")


def rotacion(H, team, opp, ts, local, S, plantel=None):
    """{pid: (variables, proyección)} de quienes hoy pueden jugar y tienen muestra."""
    out = {}
    for p in dict.fromkeys([p for (t, p) in H.pos if t == team and p not in S["fuera"] and H.equipo_de(p) == team] + list(S["nuevos"])):
        x = A.variables(H, p, team, opp, ts, local, S["fuera"], S["nuevos"], S["titulares"])
        if x and x["mu_min"] >= 5: out[p] = (x, A.proyectar(x))
    return out


def suma240(H, R, team, ts, total=240.0):
    """Minutos del equipo cuadrados a 240. → ({pid: minutos esperados}, minutos que quedan para jugadores sin historial).
    Medido (lab/nba_minutos240.py): la rotación casi no absorbe una baja; los minutos se van a la banca. Se reparte la mitad de lo que falta, con más peso
    a quien juega poco (error de la banca −20 %, el de la rotación igual), y el resto se dice que no está asignado en lugar de inflar a los titulares."""
    from .nba_sim import entra
    e = {p: entra(H, p, team, ts) for p in R}; M = {p: q["minutos"] for p, (x, q) in R.items()}; f = total - sum(M[p] * e[p] for p in M); w = {p: math.exp(-M[p] / 7) * e[p] for p in M}; t = sum(w.values()) or 1.0
    m = {p: min(max(M[p] + .5 * f * w[p] / t, 0.0), 42.0) * e[p] for p in M}; s = sum(m.values())
    if s > total: m = {p: v * total / s for p, v in m.items()}; s = total
    return m, total - s


def efecto(H, pid, team, opp, ts, local, S, R=None):
    """Efecto de que `pid` NO juegue contra que sí juegue, con el resto de la situación igual. → dict(libera, absorben) o None sin muestra."""
    pp = H.papel(pid, ts)
    if not pp or pp["min"] < MIN_ROT: return None
    sin, con = S["fuera"] | {pid}, S["fuera"] - {pid}; tit = None if S["titulares"] is None else S["titulares"]; L = []
    for p in (R or rotacion(H, team, opp, ts, local, S)):
        if p == pid: continue
        a = A.variables(H, p, team, opp, ts, local, sin, S["nuevos"], tit); b = A.variables(H, p, team, opp, ts, local, con, S["nuevos"], tit)
        if not a or not b or a["mu_min"] < 8: continue
        qa, qb = A.proyectar(a), A.proyectar(b); d = {k: round(qa["stats"][k]["mu"] - qb["stats"][k]["mu"], 2) for k in CLAVES}
        ua, ub = (sum(q["stats"][k]["mu"] * w for k, w in (("fga", 1), ("tov", 1))) for q in (qa, qb))
        L.append(dict(id=p, nombre=H.nombre.get(p) or p, min=round(qa["minutos"] - qb["minutos"], 1), uso=round(ua - ub, 1), **d, pos=H.pos.get((team, p)), con_sin={k: v for k, v in A.con_y_sin(H, p, team, pid, ts).items()}))
    L.sort(key=lambda r: -(r["pts"] + .8 * r["ast"] + .5 * r["reb"])); n = [g for g in H.eq.get(team, []) if g[0] < ts and H.estado(team, g[1], pid) == "fuera" and g[2] == H.temp]
    tot = lambda k: round(sum(r[k] for r in L), 1)
    return dict(id=pid, nombre=H.nombre.get(pid) or pid, pos=H.pos.get((team, pid)), libera={k: round(pp[k], 1) for k in ("min", "fga", "ast", "reb", "pts")} | dict(uso=round(pp["usg"], 1)),
                absorbe={k: tot(k) for k in ("min", "fga", "ast", "reb", "pts")}, partidos_sin=len(n), sube=[r for r in L if r["pts"] + .8 * r["ast"] + .5 * r["reb"] > .15][:6], baja=[r for r in reversed(L) if r["pts"] + .8 * r["ast"] + .5 * r["reb"] < -.15][:4])


def con_sin_varios(H, pid, team, ausentes, ts, minutos=None, titular=None, temp=None):
    """Partidos completos del jugador cuando faltaron TODOS los `ausentes` contra cuando jugaron todos. Filtros: rango de minutos, titular o suplente, temporada."""
    L = [r for r in H.jug.get(pid, []) if r["team"] == team and r["ts"] < ts and (temp is None or r["temp"] == temp) and (minutos is None or minutos[0] <= r["min"] <= minutos[1]) and (titular is None or bool(r["tit"]) == titular)]
    e = lambda r: [H.estado(team, r["eid"], a) for a in ausentes]; g = dict(sin=[r for r in L if all(v == "fuera" for v in e(r))], con=[r for r in L if all(v == "jugo" for v in e(r))])
    pr = lambda v: round(sum(v) / len(v), 1)
    return {k: dict(n=len(v), **({s: pr([r[s] for r in v]) for s in ("min", *CLAVES)} if v else {})) for k, v in g.items()}


def quintetos(H, team, ts, temp=None, tope=6):
    """Quintetos titulares usados en la temporada: partidos, récord y margen medio. El margen es del partido completo, no de sus minutos juntos."""
    Q = {}
    for g in H.eq.get(team, []):
        if g[0] >= ts or g[2] != (temp or H.temp): continue
        b = H.box[(team, g[1])]; t = tuple(sorted(p for p, r in b.items() if r["tit"]))
        if len(t) != 5: continue
        m = sum(r["pts"] for r in b.values()) - sum(r["pts"] for r in H.box.get((g[3], g[1]), {}).values()); q = Q.setdefault(t, dict(n=0, g=0, m=0, ult=0)); q["n"] += 1; q["g"] += m > 0; q["m"] += m; q["ult"] = g[0]
    return [dict(ids=list(t), jugadores=[H.nombre.get(p) for p in t], partidos=q["n"], ganados=q["g"], margen=round(q["m"] / q["n"], 1), ultimo=q["ult"]) for t, q in sorted(Q.items(), key=lambda kv: (-kv[1]["n"], -kv[1]["ult"]))[:tope]]
