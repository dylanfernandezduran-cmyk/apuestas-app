"""Lineup Impact Engine (NBA): cómo cambian los números de un jugador según quién juega y quién falta.

Modelo li-v1 (experimento 29, lab/nba_alineaciones.py), CONGELADO en server/datos/alineacion_v1.json:
  minutos esperados  = regresión ridge (minutos recientes, titularidad, descanso y minutos que dejan vacantes sus compañeros)
  tasa por minuto    = la del jugador en sus últimos 10/20 partidos, encogida hacia la de su posición
  multiplicador      = Poisson ridge (tiros, asistencias, rebotes y minutos vacantes × su papel, rol reciente, rival, ritmo, local, descanso)
  distribución       = binomial negativa con dispersión de liga por estadística
«Vacante» no es quién falta hoy, sino qué cambió: 1 si falta hoy menos la fracción (ponderada) de sus últimos 20 partidos en que ya
faltaba. Una baja de hace un mes ya está en el promedio reciente del jugador y casi no suma.
Li-v1 es EXPERIMENTAL: mejora a los modelos sin alineación en 9 de 10 estadísticas, pero no le gana al mercado. No genera picks.

Datos: boxscores de ESPN (tabla li_box). Semilla 2025-26 y 2026-27 de SportsDataverse (origen ESPN, CC-BY-4.0).
"""
from __future__ import annotations

import csv
import gzip
import io
import json
import math
import os
import time
from bisect import bisect_left
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone

from . import history
from .futbol_datos import _get

AQUI = os.path.join(os.path.dirname(os.path.abspath(__file__)), "datos")
SB = "https://site.api.espn.com/apis/site/v2/sports/basketball/nba/scoreboard?dates={}"
SU = "https://site.api.espn.com/apis/site/v2/sports/basketball/nba/summary?event={}"
COLS = ("eid", "ts", "temp", "team", "opp", "loc", "pid", "nombre", "g3", "min", "tit", "cd", "pts", "reb", "ast", "fg3", "stl", "blk", "tov", "fga", "fg3a", "fta", "oreb")
TXT = ("eid", "team", "opp", "pid", "nombre", "g3")
ST = ("pts", "reb", "ast", "fg3", "stl", "blk", "tov", "fga", "fg3a", "usg", "pra")
PAP = ("min", "usg", "ast", "reb", "fga", "fg3a", "pts")
STATS = ("pts", "reb", "ast", "fg3", "pra", "stl", "blk", "tov", "fga", "fg3a")
MIN_PREV, MIN_MIN, MIN_ESP = 6, 6, 15
W10, W20 = 0.6, 0.4
_COEF = None


def coef():
    global _COEF
    if _COEF is None: _COEF = json.load(open(os.path.join(AQUI, "alineacion_v1.json"), encoding="utf-8"))
    return _COEF


VERSION = "li-v1"


# ------------------------------------------------------------------ datos (li_box)
def _c():
    c = history._open()
    if c is None: return None
    c.execute(f"CREATE TABLE IF NOT EXISTS li_box({', '.join(k + (' TEXT' if k in TXT else ' INTEGER') for k in COLS)}, PRIMARY KEY(eid, pid))")
    c.execute("CREATE INDEX IF NOT EXISTS ix_li_box ON li_box(ts)")
    return c


def _semilla():
    with gzip.open(os.path.join(AQUI, "nba_box_semilla.csv.gz"), "rt", encoding="utf-8", newline="") as f:
        return [tuple(r[k] if k in TXT else int(r[k]) for k in COLS) for r in csv.DictReader(f)]


def parse(j):
    """Resumen de ESPN de un partido TERMINADO de temporada regular → filas de li_box (una por jugador listado)."""
    comp = (((j or {}).get("header") or {}).get("competitions") or [{}])[0]; st = (comp.get("status") or {}).get("type") or {}
    se = (j.get("header") or {}).get("season") or {}
    if not st.get("completed") or se.get("type") != 2: return []
    eq = {str(c["id"]): c.get("homeAway") == "home" for c in comp.get("competitors") or []}
    if len(eq) != 2 or any(not t.isdigit() or int(t) > 30 for t in eq): return []        # juego de estrellas y similares
    ts = int(datetime.fromisoformat(comp["date"].replace("Z", "+00:00")).timestamp()); out = []
    for t in (j.get("boxscore") or {}).get("players") or []:
        tid = str((t.get("team") or {}).get("id")); s = (t.get("statistics") or [{}])[0]; ks = s.get("keys") or []
        if tid not in eq: continue
        opp = next(k for k in eq if k != tid)
        for a in s.get("athletes") or []:
            at = a.get("athlete") or {}
            if not at.get("id"): continue
            v = dict(zip(ks, a.get("stats") or [])); jugo = not a.get("didNotPlay") and bool(v)
            def n(k, i=0):
                try: return int(float(str(v.get(k, "0")).split("-")[i]))
                except (ValueError, IndexError): return 0
            g3 = ((at.get("position") or {}).get("abbreviation") or "F")[-1]
            out.append((str(j["header"]["id"]), ts, int(se.get("year") or 0), tid, opp, int(eq[tid]), str(at["id"]), at.get("displayName") or "", g3 if g3 in "GFC" else "F",
                        n("minutes") if jugo else 0, int(bool(a.get("starter"))), int(bool(a.get("didNotPlay")) and "COACH" in (a.get("reason") or "").upper()),
                        n("points"), n("rebounds"), n("assists"), n("threePointFieldGoalsMade-threePointFieldGoalsAttempted"), n("steals"), n("blocks"), n("turnovers"),
                        n("fieldGoalsMade-fieldGoalsAttempted", 1), n("threePointFieldGoalsMade-threePointFieldGoalsAttempted", 1), n("freeThrowsMade-freeThrowsAttempted", 1), n("offensiveRebounds")))
    return out


def ingest(getter=None, today=None, dias=4, budget_s=60):
    """Semilla (una sola vez) + partidos terminados que falten desde el último guardado. Datos reales de ESPN; si algo falla se reintenta en la próxima corrida."""
    global _H
    t0 = time.time(); today = today or datetime.now(timezone.utc).date()
    with history._lock:
        c = _c()
        if c is None: return dict(nuevos=0, error="sin base")
        if not c.execute("SELECT 1 FROM li_box LIMIT 1").fetchone():
            c.executemany(f"INSERT OR IGNORE INTO li_box VALUES({','.join('?' * len(COLS))})", _semilla()); c.commit()
        have = {r[0] for r in c.execute("SELECT DISTINCT eid FROM li_box")}; ult = c.execute("SELECT MAX(ts) FROM li_box").fetchone()[0]
    d0 = min(today - timedelta(days=dias), datetime.fromtimestamp(ult, timezone.utc).date() - timedelta(days=1)); ds = []
    while d0 <= today: ds.append(d0); d0 += timedelta(days=1)
    todo, fallos = [], 0
    with ThreadPoolExecutor(6) as ex:
        for j in ex.map(lambda d: _get(SB.format(d.strftime("%Y%m%d")), getter), ds):
            if j is None: fallos += 1; continue
            for e in j.get("events") or []:
                if ((e.get("status") or {}).get("type") or {}).get("completed") and (e.get("season") or {}).get("type") == 2 and str(e["id"]) not in have: todo.append(str(e["id"]))
        filas = []; todo = list(dict.fromkeys(todo))
        for j in ex.map(lambda e: _get(SU.format(e), getter) if time.time() - t0 < budget_s else None, todo):
            r = parse(j) if j else []
            if not r: fallos += 1
            filas += r
    if filas:
        with history._lock:
            c = _c(); c.executemany(f"INSERT OR IGNORE INTO li_box VALUES({','.join('?' * len(COLS))})", filas); c.commit()
        _H = None
    return dict(nuevos=len({f[0] for f in filas}), fallos=fallos, segundos=round(time.time() - t0, 1))


# ------------------------------------------------------------------ historial en memoria
class Historia:
    def __init__(self, filas):
        self.jug, self.box, self.nombre, self.pos, self.ult = {}, {}, {}, {}, {}
        self.eq = {}                                   # equipo → [(ts, eid, temp, opp, loc)]
        vistos = set()
        for f in sorted(filas, key=lambda r: (r[1], r[0])):
            r = dict(zip(COLS, f)); r["usg"] = r["fga"] + .44 * r["fta"] + r["tov"]; r["pra"] = r["pts"] + r["reb"] + r["ast"]
            k = (r["team"], r["eid"])
            if k not in vistos: vistos.add(k); self.eq.setdefault(r["team"], []).append((r["ts"], r["eid"], r["temp"], r["opp"], r["loc"]))
            self.box.setdefault(k, {})[r["pid"]] = r
            self.nombre[r["pid"]] = r["nombre"]; self.pos[(r["team"], r["pid"])] = r["g3"]; self.ult[r["pid"]] = r
            if r["min"] >= MIN_MIN: self.jug.setdefault(r["pid"], []).append(r)
        self.ts = {p: [r["ts"] for r in h] for p, h in self.jug.items()}
        self.hasta = max((g[-1][0] for g in self.eq.values()), default=None)
        self.temp = max((g[-1][2] for g in self.eq.values()), default=None)
        # rival y ritmo: sumas por equipo-partido de la temporada en curso
        self.sumas = {}
        for (t, e), b in self.box.items():
            rs = [r for r in b.values() if r["min"] > 0]
            if not rs or rs[0]["temp"] != self.temp: continue
            s = {k: sum(r[k] for r in rs) for k in ST + ("fta", "oreb")}; s["pos"] = s["fga"] + .44 * s["fta"] + s["tov"] - s["oreb"]
            self.sumas.setdefault(t, []).append((rs[0]["ts"], rs[0]["opp"], s))
        self.permite = {}
        for t, L in self.sumas.items():
            for ts, opp, s in L: self.permite.setdefault(opp, []).append((ts, s))
        for L in self.permite.values(): L.sort(key=lambda x: x[0])

    def previos(self, pid, ts): return self.jug.get(pid, [])[:bisect_left(self.ts.get(pid, []), ts)]

    def papel(self, pid, ts):
        """Tamaño del papel de un jugador: promedio de sus últimos 10 partidos en cualquier equipo (None si tiene menos de 3)."""
        h = self.previos(pid, ts)
        if len(h) < 3: return None
        h = h[-10:]; return {k: sum(r[k] for r in h) / len(h) for k in PAP}

    def equipo_de(self, pid): return (self.ult.get(pid) or {}).get("team")

    def estado(self, team, eid, pid):
        """Qué pasó con un jugador en un partido: jugo | banca (decisión del entrenador) | fuera."""
        r = self.box.get((team, eid), {}).get(pid)
        return "jugo" if r and r["min"] > 0 else "banca" if r and r["cd"] else "fuera"

    def _indice(self, L, s, liga, n0=10): return (sum(x[s] for x in L) + n0 * liga[s]) / (len(L) + n0) / liga[s]

    def rival(self, opp, ts, s): return self._indice([x for t, x in self.permite.get(opp, []) if t < ts], s, coef()["liga"])

    def ritmo(self, a, b, ts):
        f = lambda t: self._indice([x for u, _, x in self.sumas.get(t, []) if u < ts], "pos", coef()["liga"]); return f(a) * f(b)


_H, _HT = None, 0


def historia():
    global _H, _HT
    if _H is None or time.time() - _HT > 1800:
        with history._lock:
            c = _c(); filas = c.execute(f"SELECT {','.join(COLS)} FROM li_box").fetchall() if c else []
        _H, _HT = Historia(filas), time.time()
    return _H


# ------------------------------------------------------------------ variables previas al partido (idénticas a lab/nba_alineaciones_datos.py)
_prom = lambda v: sum(v) / len(v) if v else 0.0
_lim = lambda x, a, b: min(max(x, a), b)


def variables(H, pid, team, opp, ts, local, fuera, plantel=(), titulares=None):
    """fuera: ids que hoy NO juegan. plantel: ids disponibles hoy que quizá aún no debutan con el equipo. titulares: ids confirmados (o None)."""
    h = H.previos(pid, ts); n = len(h)
    if n < MIN_PREV: return None
    h10, h20, h3, h5 = h[-10:], h[-20:], h[-3:], h[-5:]
    x = dict(n_prev=n, min10=_prom([r["min"] for r in h10]), min20=_prom([r["min"] for r in h20]), min3=_prom([r["min"] for r in h3]))
    x["mu_min"] = W10 * x["min10"] + W20 * x["min20"]
    x["min_sd"] = math.sqrt(max(_prom([r["min"] ** 2 for r in h20]) - x["min20"] ** 2, 0))
    tasa = lambda L, s: sum(r[s] for r in L) / max(sum(r["min"] for r in L), 1)
    for s in ST: x["r_" + s] = W10 * tasa(h10, s) + W20 * tasa(h20, s); x["r5_" + s] = tasa(h5, s)
    x["tit_w"] = _prom([r["tit"] for r in h10]); x["tit_ult"] = h[-1]["tit"]; x["dias"] = (ts - h[-1]["ts"]) / 86400
    x["g3"] = g3 = h[-1]["g3"]; x["local"] = float(local)
    # qué cambió en la alineación respecto a sus últimos 20 partidos con este equipo
    juegos = {g[1]: g for g in H.eq.get(team, [])}; nv = len(h20); w = {}
    for a, r in enumerate(reversed(h20), 1):
        if r["team"] == team and r["eid"] in juegos: w[r["eid"]] = W20 / nv + (W10 / len(h10) if a <= len(h10) else 0)
    pool = {p for e in w for p in H.box[(team, e)]} | {p for p in fuera if (team, p) in H.pos} | set(plantel) | {p for (t, p) in H.pos if t == team}
    d = {}
    for j in pool:
        if j == pid: continue
        v = sum(k * (float(j in fuera) - float(H.estado(team, e, j) == "fuera")) for e, k in w.items())
        if abs(v) > 1e-9: d[j] = v
    V = dict.fromkeys(("v_min", "v_min_mism", "v_usg", "v_ast", "v_reb", "v_fga", "v_fg3a"), 0.0); ww = 0.0; det = {}
    mis = [r for r in H.jug.get(pid, []) if r["team"] == team and r["ts"] < ts]
    for j, v in d.items():
        pj = H.papel(j, ts)
        if not pj: continue
        for k in ("min", "usg", "ast", "reb", "fga", "fg3a"): V["v_" + k] += v * pj[k]
        if H.pos.get((team, j), (H.ult.get(j) or {}).get("g3", "F")) == H.pos.get((team, pid), g3): V["v_min_mism"] += v * pj["min"]
        det[j] = dict(cambio=v, **pj)
        if pj["min"] < 12: continue
        sin = [r["min"] for r in mis if H.estado(team, r["eid"], j) == "fuera"]; con = [r["min"] for r in mis if H.estado(team, r["eid"], j) == "jugo"]
        if sin and con: m = len(sin) * len(con) / (len(sin) + len(con)); ww += v * (_prom(sin) - _prom(con)) * m / (m + 4)
    x.update(V, ww_min=ww, vacantes=det)
    for s in ST: x["opp_" + s] = H.rival(opp, ts, s)
    x["ritmo"] = H.ritmo(team, opp, ts); x["titular_hoy"] = None if titulares is None else float(pid in titulares)
    return x


def _minutos(x, m):
    banca = _lim(36 - x["mu_min"], 0, 25) / 10; vm, vmm = _lim(x["v_min"], -80, 80) / 10, _lim(x["v_min_mism"], -60, 60) / 10
    cu = x["tit_ult"] - x["tit_w"]; ch = (x["titular_hoy"] if x["titular_hoy"] is not None else x["tit_ult"]) - x["tit_w"]
    f = dict(mu_min=x["mu_min"], dmin3=x["min3"] - x["mu_min"], min_sd=x["min_sd"], tit_w=x["tit_w"], cambio_tit_ult=cu, tit_ult_b=cu * banca, b2b=float(x["dias"] < 1.6),
             desc=math.log(_lim(x["dias"], 1, 30)), regreso=float(x["dias"] > 9), local=x["local"], vm=vm, vmm=vmm, vm_b=vm * banca, vmm_b=vmm * banca, ww=_lim(x["ww_min"], -8, 8),
             cambio_tit_hoy=ch, tit_hoy_b=ch * banca)
    c = coef()["minutos"][m]; return _lim(c["b0"] + sum(b * f[k] for k, b in zip(c["vars"], c["b"])), 4, 42)


def _multiplicador(x, s, m, c, rp):
    z = _lim(math.log((x["r_" + s] + .02) / (rp[s] + .02)), -1.5, 1.5); zu = _lim(math.log((x["r_usg"] + .02) / (rp["usg"] + .02)), -1.5, 1.5)
    vu, va, vr, vm = _lim(x["v_usg"], -30, 30) / 10, _lim(x["v_ast"], -10, 10) / 3, _lim(x["v_reb"], -15, 15) / 5, _lim(x["v_min"], -80, 80) / 25
    lg = lambda a, b: _lim(math.log((a + .03) / (b + .03)), -1, 1)
    tit = (x["titular_hoy"] if m == "LI-C" and x["titular_hoy"] is not None else x["tit_ult"]) - x["tit_w"]
    f = dict(v_usg=vu, v_ast=va, v_reb=vr, v_min=vm, v_usg_x=vu * zu, v_ast_x=va * z, v_usg_z=vu * z, rec=lg(x["r5_" + s], x["r_" + s]), rec_usg=lg(x["r5_usg"], x["r_usg"]), tit=tit,
             opp=math.log(x["opp_" + s]) * 10, ritmo=math.log(x["ritmo"]) * 20, local=x["local"], b2b=float(x["dias"] < 1.6), z=z, min=(x["mu_min"] - 27) / 8)
    return math.exp(_lim(c["b0"] + sum(b * f[k] for k, b in zip(c["vars"], c["b"])), -1.5, 1.5))


def proyectar(x, stats=STATS):
    """x: variables() → dict por estadística con media condicionada, media base (sin alineación) y dispersión."""
    C = coef(); m = "LI-C" if x["titular_hoy"] is not None else "LI"; mm = _minutos(x, m); M = x["min20"] * min(x["n_prev"], 20)
    rp = {s: C["pos"][s].get(x["g3"], C["pos"][s]["F"]) for s in C["pos"]}; out = {}
    for s in stats:
        c = C["coef"][s][m]; t = (x["r_" + s] * M + c["kr"] * rp[s]) / (M + c["kr"]); mu = max(mm * t, 1e-3) * _multiplicador(x, s, m, c, rp)
        b = C["coef"][s]["BASE"]; z = _lim(math.log((x["r_" + s] + .02) / (rp[s] + .02)), -1.5, 1.5)
        mb = max(x["mu_min"] * (x["r_" + s] * M + b["kr"] * rp[s]) / (M + b["kr"]), 1e-3) * math.exp(_lim(b["b0"] + b["b"][0] * z + b["b"][1] * (x["mu_min"] - 27) / 8, -1.5, 1.5))
        out[s] = dict(mu=mu, r=c["r"], base=mb, r_base=b["r"])
    return dict(modelo=m, minutos=mm, min_base=x["mu_min"], stats=out)


def p_mas(mu, r, linea):
    """P(valor > línea) con binomial negativa; en línea entera el empate se reparte fuera."""
    from .playermodel import _nb_cdf
    k = math.floor(linea); var = mu + mu * mu / r; arriba = 1 - _nb_cdf(k, mu, var)
    if abs(linea - k) > 1e-9: return arriba
    igual = _nb_cdf(k, mu, var) - _nb_cdf(k - 1, mu, var); return arriba / (1 - igual) if igual < 1 else None


def con_y_sin(H, pid, team, ausente, ts, stats=("min", "pts", "reb", "ast", "fg3", "fga", "tov")):
    """Partidos del jugador (temporada en curso y anterior, mismo equipo) con y sin un compañero. Descriptivo: sin ajustar ni encoger."""
    mis = [r for r in H.jug.get(pid, []) if r["team"] == team and r["ts"] < ts]; g = dict(sin=[], con=[])
    for r in mis:
        e = H.estado(team, r["eid"], ausente)
        if e != "banca": g["sin" if e == "fuera" else "con"].append(r)
    return {k: dict(n=len(L), **({s: round(_prom([r[s] for r in L]), 1) for s in stats} if L else {})) for k, L in g.items()}
