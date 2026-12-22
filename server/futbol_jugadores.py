"""Modelos especializados de fútbol por jugador en la app (los del experimento 14, lab/futbol_jugadores.py).

Reemplazan al modelo genérico (promedio de los últimos 10/20) SÓLO en las estadísticas donde el laboratorio demostró que
mejoran al modelo simple (Benjamini-Hochberg q=0.10, mejora ≥ 0.5 % e IC 95 % sin cruzar 0, prueba fuera de muestra):

  remates            M2  tasa/90 del jugador (EWMA, vida media 20 apariciones) encogida hacia su posición × minutos
                         proyectados × (lo que concede el rival)^0.5           +7.3 % (con alineación confirmada +10.5 %)
  remates a puerta   M2  igual                                                 +4.2 % (+6.4 % con alineación)
  faltas cometidas   M1  tasa/90 encogida × minutos                            +2.8 % (+5.5 %)
  faltas recibidas   M1  igual                                                 +5.4 % (+9.2 %)
  atajadas           M1  igual (porteros)                                      +1.1 % (+1.3 %)
  goleador           M3  a puerta esperados × conversión del jugador          +2.2 %
  tarjeta            M5  regresión logística (tasa de tarjetas, faltas, minutos, posición, localía)   +1.5 %
  asistencia         ninguno superó al simple → se muestra como EXPERIMENTAL (M1) y nunca como validado

Ninguno se ha comparado contra precios (no hay momios históricos de estos mercados): todos siguen EN SIMULACIÓN hasta
acumular registros prospectivos contra Pinnacle/DraftKings (tabla fj_preds). Parámetros: lab/resultados/futbol_jugadores.json.
Datos: server/futbol_datos.py (sólo partidos anteriores al que se predice).
"""
from __future__ import annotations

import json
import math
import os
import time

from . import history
from . import futbol_datos as FD

VERSION = "fj-2026-12-22"
PARAMS_FILE = os.path.join(os.path.dirname(os.path.dirname(__file__)), "lab", "resultados", "futbol_jugadores.json")
STATS = ("shots", "sot", "fc", "fs", "saves")
RATE_COLS = ("shots", "sot", "goals", "ast", "fc", "fs", "saves", "card")
OPPF = {"shots": "shots", "sot": "sot", "fc": "fs", "fs": "fc", "saves": "sot", "goal": "sot", "assist": "sot", "card": "fs"}
# clave de props de la app -> estadística del modelo
PROP_KEY = {"shots": "shots", "sot": "sot", "fouls": "fc", "fouls_won": "fs", "saves": "saves", "goals": "goal", "cards": "card", "ast": "assist"}
_P = None
_cache = {}


def params():
    global _P
    if _P is None:
        try:
            r = json.load(open(PARAMS_FILE))
        except Exception:
            r = {}
        J = r.get("jugadores") or {}
        hp = r.get("hiperparametros") or {}
        _P = dict(hl=hp.get("vida_media_apariciones", 20), k=hp.get("encogimiento_min", 450), stats={})
        for c, o in J.items():
            el = o.get("elegido_sin_alineacion")
            _P["stats"][c] = dict(modelo=el, validado=el is not None, gamma=o.get("gamma_rival") or 0, r=o.get("dispersion"),
                                  mejora=(o.get("modelos", {}).get(el) or {}).get("mejora_pct") if el else None,
                                  mejora_alineacion=(o.get("modelos", {}).get("M4") or {}).get("mejora_pct"),
                                  coef=o.get("logistica_coef"), intercepto=o.get("logistica_intercepto"))
    return _P


def posgroup(p):
    p = str(p or "")
    if p == "G": return "POR"
    if p.startswith("CD") or p in ("LB", "RB", "D", "CB", "LWB", "RWB"): return "DEF"
    if p in ("F", "CF", "CF-L", "CF-R", "ST", "LW", "RW"): return "DEL"
    return "MED"


def ewm(vals, hl):
    """Media exponencial (pandas ewm adjust=True) del más viejo al más reciente."""
    if not vals: return None
    a = 1 - math.exp(math.log(0.5) / hl)
    num = den = 0.0
    for x in vals:
        num = num * (1 - a) + x; den = den * (1 - a) + 1
    return num / den


def nb_sf(line, mu, r):
    """P(X > line) con X ~ binomial negativa (media mu, dispersión r); Poisson si r es None."""
    k = int(math.floor(line))
    if mu <= 0: return 0.0
    cdf = 0.0
    if r is None or r > 1e5:
        p = math.exp(-mu)
        for i in range(k + 1):
            cdf += p; p *= mu / (i + 1)
    else:
        q = r / (r + mu)
        for i in range(k + 1):
            cdf += math.exp(math.lgamma(i + r) - math.lgamma(r) - math.lgamma(i + 1) + r * math.log(q) + i * math.log(1 - q))
    return max(0.0, min(1.0, 1 - cdf))


def _rows(sql, a=()):
    with history._lock:
        c = FD._c()
        if c is None: return []
        return c.execute(sql, a).fetchall()


def _pos_rates(before):
    """Tasa por 90 de cada grupo de posición (todas las ligas guardadas, sólo partidos anteriores)."""
    key = ("pos", before // 86400)
    if key in _cache: return _cache[key]
    main = {}
    for pid, pos, n in _rows("SELECT pid, pos, COUNT(*) FROM fut_jp WHERE pos<>'' AND pos<>'SUB' AND start_ts<? GROUP BY pid, pos", (before,)):
        if n > main.get(pid, ("", 0))[1]: main[pid] = (pos, n)
    agg = {}
    for pid, mins, sh, so, g, a, fc, fs, sv, card in _rows(
            "SELECT pid, mins, shots, sot, goals, ast, fc, fs, saves, (CASE WHEN yc+rc>0 THEN 1 ELSE 0 END) FROM fut_jp WHERE mins>0 AND start_ts<?", (before,)):
        pg = posgroup(main.get(pid, ("", 0))[0])
        t = agg.setdefault(pg, [0.0] * 9)
        for i, v in enumerate((mins, sh, so, g, a, fc, fs, sv, card)): t[i] += v or 0
    out = {pg: {c: (t[i + 1] / t[0] * 90 if t[0] else None) for i, c in enumerate(RATE_COLS)} for pg, t in agg.items()}
    _cache[key] = (out, {pid: posgroup(p[0]) for pid, p in main.items()})
    return _cache[key]


def _opp_factor(team_id, before):
    """Lo que el equipo concede por partido (suma de los jugadores rivales, EWMA vida media 8, mínimo 3 partidos) contra
    el promedio de todos los equipos. -> {estadística: factor}, recortado a [0.5, 2]."""
    key = ("opp", team_id, before // 3600)
    if key in _cache: return _cache[key]
    rows = _rows("SELECT eid, start_ts, SUM(shots), SUM(sot), SUM(fc), SUM(fs) FROM fut_jp WHERE opp_id=? AND start_ts<? GROUP BY eid ORDER BY start_ts",
                 (str(team_id), before))
    lg = _rows("SELECT AVG(s1), AVG(s2), AVG(s3), AVG(s4) FROM (SELECT SUM(shots) s1, SUM(sot) s2, SUM(fc) s3, SUM(fs) s4 FROM fut_jp WHERE start_ts<? GROUP BY eid, team_id)", (before,))
    out = {}
    for i, c in enumerate(("shots", "sot", "fc", "fs")):
        if len(rows) >= 3 and lg and lg[0][i]:
            out[c] = max(0.5, min(2.0, ewm([r[2 + i] or 0 for r in rows], 8) / lg[0][i]))
        else:
            out[c] = 1.0
    _cache[key] = out
    return out


def _history(pid, before):
    return _rows("SELECT mins, shots, sot, goals, ast, fc, fs, saves, yc, rc, starter, team_id FROM fut_jp WHERE pid=? AND start_ts<? ORDER BY start_ts",
                 (str(pid), before))


def project_player(pid, opp_id, home, before=None, starter=None):
    """Proyección de un jugador para un partido. starter: True/False si hay ALINEACIÓN CONFIRMADA, None si no.
    -> dict o None si tiene menos de 3 apariciones previas (el laboratorio sólo validó con ≥ 3)."""
    P = params(); before = int(before or time.time())
    H = [h for h in _history(pid, before) if (h[0] or 0) > 0]
    if len(H) < 3: return None
    pos_rates, main = _pos_rates(before)
    pg = main.get(str(pid), "MED")
    pr = pos_rates.get(pg) or {}
    mins = [h[0] for h in H]
    cm = sum(mins)
    w = cm / (cm + P["k"])
    den = max(ewm(mins, P["hl"]) or 1, 1)
    vals = {"shots": [h[1] for h in H], "sot": [h[2] for h in H], "goals": [h[3] for h in H], "ast": [h[4] for h in H],
            "fc": [h[5] for h in H], "fs": [h[6] for h in H], "saves": [h[7] for h in H], "card": [1 if (h[8] or 0) + (h[9] or 0) > 0 else 0 for h in H]}
    R = {}
    for c in RATE_COLS:
        r90 = (ewm(vals[c], P["hl"]) or 0) / den * 90
        pos = pr.get(c) or r90
        R[c] = w * r90 + (1 - w) * pos
    proj = ewm(mins, 3)
    lu = None
    if starter is not None:            # M4: minutos según su papel (titular o suplente) en partidos anteriores
        same = [h[0] for h in H if bool(h[10]) == bool(starter)]
        proj = ewm(same, 3) if same else (85.0 if starter else 20.0)
        lu = bool(starter)
    of = _opp_factor(opp_id, before) if opp_id else {}
    out = dict(pid=str(pid), posicion=pg, apariciones=len(H), minutos_proyectados=round(proj, 1), alineacion=lu, stats={}, version=VERSION)
    for c in STATS:
        if c == "saves" and pg != "POR": continue
        if c != "saves" and pg == "POR": continue
        sp = P["stats"].get(c) or {}
        g = sp.get("gamma", 0) or 0
        mu = R[c] * proj / 90 * (of.get(OPPF[c], 1.0) ** g)
        out["stats"][c] = dict(mu=round(mu, 3), r=sp.get("r"), modelo=("M4" if lu is not None else sp.get("modelo")), validado=bool(sp.get("validado")))
    if pg != "POR":
        sg = P["stats"].get("goal") or {}
        conv = max(0.02, min(0.9, R["goals"] / max(R["sot"], 0.05)))
        lam = R["sot"] * proj / 90 * (of.get("sot", 1.0) ** (sg.get("gamma") or 0))
        out["p_gol"] = dict(p=round(1 - math.exp(-lam * conv), 4), modelo="M3", validado=bool(sg.get("validado")))
        sa = P["stats"].get("assist") or {}
        mu_a = R["ast"] * proj / 90 * (of.get("sot", 1.0) ** (sa.get("gamma") or 0))
        out["p_asistencia"] = dict(p=round(1 - math.exp(-mu_a), 4), modelo="M1", validado=False,
                                   nota="Ningún modelo de asistencias superó al simple en el laboratorio: experimental.")
        # anota o asiste: experimental (depende de asistencias, que no está validado). P = 1 − P(no gol)·P(no asist.)
        out["p_gol_o_asistencia"] = dict(p=round(1 - (1 - out["p_gol"]["p"]) * (1 - out["p_asistencia"]["p"]), 4), modelo="experimental",
                                         validado=False, nota="Combina goleador (validado) con asistencias (no validado), suponiéndolos independientes.")
        sc = P["stats"].get("card") or {}
        if sc.get("coef") and sc.get("intercepto") is not None:
            f = dict(r_card=R["card"], r_fc=R["fc"], opp_fs=of.get("fs", 1.0), mins=proj, home=1 if home else 0,
                     d=1 if pg == "DEF" else 0, m=1 if pg == "MED" else 0)
            z = sc["intercepto"] + sum(sc["coef"].get(k, 0) * v for k, v in f.items())
            out["p_tarjeta"] = dict(p=round(1 / (1 + math.exp(-z)), 4), modelo="M5", validado=bool(sc.get("validado")))
    return out


def prob(proj, key, line):
    """P(Más de `line`) para una clave de props de la app con la proyección de project_player. None si no hay modelo."""
    c = PROP_KEY.get(key)
    if not proj or not c: return None
    if c in STATS:
        s = proj["stats"].get(c)
        if not s: return None
        return dict(p_over=round(nb_sf(line, s["mu"], s["r"]), 4), mu=s["mu"], modelo=s["modelo"], validado=s["validado"])
    if c == "goal" and line is not None and line < 1 and proj.get("p_gol"):
        return dict(p_over=proj["p_gol"]["p"], modelo="M3", validado=proj["p_gol"]["validado"])
    if c == "card" and proj.get("p_tarjeta"):
        return dict(p_over=proj["p_tarjeta"]["p"], modelo="M5", validado=proj["p_tarjeta"]["validado"])
    if c == "assist" and line is not None and line < 1 and proj.get("p_asistencia"):
        return dict(p_over=proj["p_asistencia"]["p"], modelo="M1", validado=False)
    return None


def _lineup(league, eid, team_id):
    try:
        r = _rows("SELECT status, players FROM lineup_snap WHERE league=? AND eid=? AND team_id=? ORDER BY ts DESC LIMIT 1", (league, str(eid), str(team_id)))
    except Exception:
        return None
    if not r or r[0][0] != "confirmado": return None
    try:
        return {str(p["id"]) for p in json.loads(r[0][1])}
    except Exception:
        return None


def squad(team_id, before, n_matches=5):
    """Jugadores que aparecieron con el equipo en sus últimos `n_matches` partidos (antes de `before`)."""
    eids = [r[0] for r in _rows("SELECT eid FROM fut_jp WHERE team_id=? AND start_ts<? GROUP BY eid ORDER BY MAX(start_ts) DESC LIMIT ?",
                                (str(team_id), before, n_matches))]
    if not eids: return []
    q = ",".join("?" * len(eids))
    return _rows(f"SELECT pid, MAX(name), SUM(mins) FROM fut_jp WHERE team_id=? AND eid IN ({q}) GROUP BY pid ORDER BY SUM(mins) DESC",
                 (str(team_id), *eids))


def match(league, eid, home_id, away_id, start_ts):
    """Proyección de ambos equipos para un partido: jugadores (con alineación confirmada si existe) y totales de equipo
    (suma de jugadores; el total de equipo así NO está validado)."""
    out = dict(version=VERSION, eid=str(eid), equipos={})
    for side, tid, oid in (("home", home_id, away_id), ("away", away_id, home_id)):
        lu = _lineup(league, eid, tid)
        rows = squad(tid, start_ts)
        players = []
        for pid, name, _ in rows:
            st = (pid in lu) if lu is not None else None
            if lu is not None and not st: continue          # con alineación confirmada sólo se proyecta a los titulares
            pr = project_player(pid, oid, side == "home", start_ts, starter=st)
            if pr: players.append(dict(name=name, **pr))
        players = sorted(players, key=lambda p: -(p["minutos_proyectados"] or 0))[: (11 if lu is not None else 16)]
        # total del equipo: media exponencial de sus propios partidos (vida media 8). El exp. 24 mostró que es mejor que sumar
        # jugadores (la suma subestima ~20 %); se muestra la media del equipo y no la suma.
        prev = _rows("SELECT SUM(shots), SUM(sot), SUM(fc), SUM(fs) FROM fut_jp WHERE team_id=? AND start_ts<? GROUP BY eid ORDER BY MAX(start_ts)", (str(tid), start_ts))
        tot = {c: round(ewm([p[i] or 0 for p in prev], 8), 2) for i, c in enumerate(("shots", "sot", "fc", "fs"))} if len(prev) >= 3 else {}
        out["equipos"][side] = dict(team_id=str(tid), alineacion_confirmada=lu is not None, jugadores=players,
                                    totales=dict(tot, partidos=len(prev), nota="Media exponencial del equipo (exp. 24: mejor que sumar jugadores). Sin precio para validar contra el mercado"))
    out["datos"] = FD.cobertura()
    return out


# ------------------------------------------------------------------ registro prospectivo (antes del partido, congelado)
def _log_table(c):
    c.execute("""CREATE TABLE IF NOT EXISTS fj_preds(league TEXT, eid TEXT, pid TEXT, name TEXT, stat TEXT, line REAL, p_over REAL, mu REAL,
                 modelo TEXT, version TEXT, alineacion INTEGER, price_over INTEGER, price_under INTEGER, book TEXT, start_ts INTEGER,
                 created_at INTEGER, result REAL, y INTEGER, graded_at INTEGER, PRIMARY KEY(league, eid, pid, stat, line, version))""")


def log(league, eid, start_ts, pid, name, key, line, pr, price_over=None, price_under=None, book=None, now=None):
    """Guarda la predicción SÓLO antes del inicio y sólo la primera vez por (jugador, estadística, línea, versión)."""
    now = int(now or time.time())
    if not pr or start_ts is None or now >= int(start_ts): return False
    with history._lock:
        c = FD._c(); _log_table(c)
        c.execute("INSERT OR IGNORE INTO fj_preds VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,NULL,NULL,NULL)",
                  (league, str(eid), str(pid), name, PROP_KEY.get(key, key), line, pr["p_over"], pr.get("mu"), pr.get("modelo"), VERSION,
                   None, price_over, price_under, book, int(start_ts), now))
        c.commit()
    return True


def log_price(league, eid, pid, key, line, over, under, book="DraftKings", now=None, start_ts=None):
    """Agrega al registro el precio de la casa del MISMO momento (antes del inicio, una sola vez): permite medir contra el mercado."""
    now = int(now or time.time())
    if start_ts is not None and now >= int(start_ts): return 0
    if over is None: return 0
    with history._lock:
        c = FD._c(); _log_table(c)
        cur = c.execute("UPDATE fj_preds SET price_over=?, price_under=?, book=? WHERE league=? AND eid=? AND pid=? AND stat=? AND line=? AND price_over IS NULL AND y IS NULL",
                        (int(over), (int(under) if under is not None else None), book, league, str(eid), str(pid), PROP_KEY.get(key, key), line))
        c.commit()
        return cur.rowcount or 0


def grade():
    """Califica con el resultado real de fut_jp (si el jugador no jugó, queda anulado: y NULL)."""
    col = {"shots": "shots", "sot": "sot", "fc": "fc", "fs": "fs", "saves": "saves", "goal": "goals", "assist": "ast", "card": "yc+rc"}
    n = 0
    with history._lock:
        c = FD._c(); _log_table(c)
        rows = c.execute("SELECT rowid, league, eid, pid, stat, line FROM fj_preds WHERE graded_at IS NULL AND start_ts<?", (int(time.time()) - 3 * 3600,)).fetchall()
        for rid, lg, eid, pid, st, line in rows:
            r = c.execute(f"SELECT mins, {col.get(st, 'NULL')} FROM fut_jp WHERE league=? AND eid=? AND pid=?", (lg, eid, pid)).fetchone()
            if r is None:
                if not c.execute("SELECT 1 FROM fut_partido WHERE league=? AND eid=?", (lg, eid)).fetchone(): continue    # aún no se descarga
                c.execute("UPDATE fj_preds SET graded_at=? WHERE rowid=?", (int(time.time()), rid)); n += 1; continue   # no jugó
            v = r[1] if (r[0] or 0) > 0 else None
            c.execute("UPDATE fj_preds SET result=?, y=?, graded_at=? WHERE rowid=?",
                      (v, (None if v is None else int(v > line)), int(time.time()), rid)); n += 1
        c.commit()
    return n


def validation():
    """Brier del modelo vs el precio sin margen (cuando hubo dos precios) en lo ya calificado, por estadística."""
    out = {}
    rows = _rows("SELECT stat, p_over, y, price_over, price_under FROM fj_preds WHERE y IS NOT NULL") if _has_log() else []
    for st in sorted({r[0] for r in rows}):
        R = [r for r in rows if r[0] == st]
        bm = sum((r[1] - r[2]) ** 2 for r in R) / len(R)
        mk = []
        for r in R:
            if r[3] is not None and r[4] is not None:
                a, b = _imp(r[3]), _imp(r[4]); mk.append(((a / (a + b)) - r[2]) ** 2)
        out[st] = dict(n=len(R), brier_modelo=round(bm, 4), n_con_precio=len(mk), brier_mercado=(round(sum(mk) / len(mk), 4) if mk else None),
                       estado="en simulación" if len(R) < 150 else "revisión inicial (150)")
    return out


def _has_log():
    return bool(_rows("SELECT name FROM sqlite_master WHERE name='fj_preds'"))


def _imp(am):
    am = int(am)
    return (-am / (-am + 100)) if am < 0 else (100 / (am + 100))
