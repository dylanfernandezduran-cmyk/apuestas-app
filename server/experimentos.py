"""Versiones experimentales independientes de los modelos del laboratorio, registradas antes del partido y calificadas solas.

No reemplazan a ningún modelo en evaluación (pm_preds, cc_preds, fj_preds siguen igual): cada versión escribe en exp_preds
con su nombre y versión, junto al precio de Pinnacle de ese momento, y se compara automáticamente (server/evaluacion.py).

NFL (experimento 18, datos de server/nflverse.py):
  nfl-acarreos-v2   acarreos: EWMA (vida media 4) encogida a la media de su posición, binomial negativa r=3   (+11.5 % vs simple)
  nfl-tackles-v1    tackles: igual, r=12                                                                     (+7.6 %)
  nfl-rec-larga-v1  recepción más larga: 1 − exp(−λ·p₁), λ = recepciones esperadas, p₁ = prob. de una recepción > línea
                    (del jugador, encogida 30 jugadas hacia la liga)                                         (+8.6 a +13.6 % Brier)
  nfl-car-larga-v1  carrera más larga: igual con acarreos                                                    (+3.6 a +14.2 %)
  nfl-pase-largo-v1 pase completo más largo: igual con pases completos del QB                               (sin prueba propia aún:
                    se registra para medirlo contra Pinnacle directamente)
Fútbol (experimento 27, datos de server/futbol_datos.py):
  fj-bayes-v1       remates del jugador: Bayes jerárquico empírico (Gamma–Poisson por posición)               (−14.3 % de devianza vs media móvil)
                    Hiperparámetros CONGELADOS (los de lab/resultados/bayes_jugador.json): volver a correr el laboratorio no los mueve.
                    Se registra junto a la predicción del modelo actual (futbol_jugadores.py) del MISMO momento, línea y jugador
                    (filas «~control»), para compararlos en papel sin tocar el registro propio del modelo actual (fj_preds).
                    Aviso: el 14.3 % es contra la media móvil. Contra el modelo ACTUAL, en 118 partidos ya jugados (3,053 jugadores, 23-dic-2026),
                    salió algo peor: devianza −1.1 % (IC 95 % −2.0 a −0.3). Por eso no lo reemplaza: el registro prospectivo lo confirmará o no.
Todo queda en simulación: sólo el registro contra Pinnacle dirá si alguna sirve.
"""
from __future__ import annotations

import json
import math
import time

from . import history

MODELS = {
    "rush_att": ("Acarreos NFL", "nfl-acarreos-v2"), "tackles": ("Tackles NFL", "nfl-tackles-v1"),
    "long_rec": ("Recepción más larga NFL", "nfl-rec-larga-v1"), "long_rush": ("Carrera más larga NFL", "nfl-car-larga-v1"),
    "long_pass": ("Pase completo más largo NFL", "nfl-pase-largo-v1"),
}
R_DISP = {"rush_att": 3, "tackles": 12}

# ---- fj-bayes-v1 (exp. 27): congelado el 23-dic-2026. Cambiar cualquier valor exige una versión nueva, no editar ésta.
FJB, FJB_MODEL = "fj-bayes-v1", "Remates por jugador (Bayes)"
FJB_HYPER = {"D": (4.225, 7.505), "M": (3.317, 2.401), "F": (15.42, 6.091)}     # α, β de la tasa por 90 min
FJB_HL, FJB_MIN_PREV = 4, 3          # vida media de los minutos esperados · apariciones previas mínimas
FJB_LINE = 1.5                       # línea fija («remata 2+»): una sola por jugador, para no contar varias veces el mismo partido
FJB_CONTROL_SUF = "~control"         # el modelo actual en ese mismo momento; no es otro modelo en evaluación


def _c():
    c = history._open()
    if c is None: return None
    c.execute("""CREATE TABLE IF NOT EXISTS exp_preds(model TEXT, version TEXT, league TEXT, eid TEXT, pid TEXT, name TEXT, key TEXT, line REAL,
                 p REAL, mu REAL, p_ref REAL, price_over INTEGER, price_under INTEGER, p_close REAL, start_ts INTEGER, created_at INTEGER,
                 result REAL, y INTEGER, graded_at INTEGER, note TEXT, PRIMARY KEY(version, league, eid, pid, key, line))""")
    return c


def _norm(n):
    from .nbanhl import norm
    return norm(n or "")


def _ewm(vals, hl):
    a = 1 - math.exp(math.log(0.5) / hl); num = den = 0.0
    for x in vals: num = num * (1 - a) + x; den = den * (1 - a) + 1
    return num / den if den else None


def _nb_sf(line, mu, r):
    from .futbol_jugadores import nb_sf
    return nb_sf(line, mu, r)


_NAMES = {}


def player_rows(c, name):
    """Partidos del jugador en nfl_jp (por nombre normalizado), del más viejo al más reciente."""
    k = _norm(name)
    if not _NAMES:
        for pid, nm in c.execute("SELECT DISTINCT player_id, name FROM nfl_jp"): _NAMES.setdefault(_norm(nm), set()).add(pid)
    ids = _NAMES.get(k)
    if not ids: return []
    q = ",".join("?" * len(ids))
    return c.execute(f"SELECT season, week, position, carries, tackles, receptions, rec_list, rush_list, pass_list, completions FROM nfl_jp WHERE player_id IN ({q}) ORDER BY season, week",
                     tuple(ids)).fetchall()


def predict(c, key, name, line):
    """-> dict(p, mu, version) o None si no hay modelo o historial (≥ 3 partidos)."""
    if key not in MODELS: return None
    H = player_rows(c, name)
    if len(H) < 3: return None
    pos = H[-1][2]
    if key in ("rush_att", "tackles"):
        col = 3 if key == "rush_att" else 4
        vals = [h[col] or 0 for h in H]
        if key == "tackles" and sum(vals) == 0: return None
        pm = c.execute(f"SELECT AVG({'carries' if key == 'rush_att' else 'tackles'}) FROM nfl_jp WHERE position=?", (pos,)).fetchone()[0] or 0
        n = len(vals); w = n / (n + 4)
        mu = max(0.05, w * _ewm(vals, 4) + (1 - w) * pm)
        return dict(p=round(_nb_sf(line, mu, R_DISP[key]), 4), mu=round(mu, 2), version=MODELS[key][1])
    lst_col, cnt_col, lcol = {"long_rec": (6, 5, "rec_list"), "long_rush": (7, 3, "rush_list"), "long_pass": (8, 9, "pass_list")}[key]
    plays = [y for h in H for y in json.loads(h[lst_col] or "[]")]
    if len(plays) < 10: return None
    league = c.execute(f"SELECT {lcol} FROM nfl_jp").fetchall()
    lg = [y for (s,) in league for y in json.loads(s or "[]")]
    if not lg: return None
    p_pl = sum(1 for y in plays if y > line) / len(plays); p_lg = sum(1 for y in lg if y > line) / len(lg)
    k = len(plays); p1 = (k * p_pl + 30 * p_lg) / (k + 30)
    lam = _ewm([h[cnt_col] or 0 for h in H], 4)
    return dict(p=round(1 - math.exp(-lam * p1), 4), mu=round(lam, 2), version=MODELS[key][1])


def log_nfl(item, rows, now=None):
    """Desde propmed: por cada prop de Pinnacle de esas claves, registra la versión experimental (sólo antes del partido)."""
    now = int(now or time.time())
    if item["start_ts"] <= now: return 0
    n = 0
    with history._lock:
        c = _c()
        if c is None: return 0
        try:
            if not c.execute("SELECT 1 FROM sqlite_master WHERE name='nfl_jp'").fetchone(): return 0
        except Exception:
            return 0
        for r in rows:
            if r.get("key") not in MODELS or r.get("line") is None: continue
            pr = predict(c, r["key"], r["player"], float(r["line"]))
            if not pr: continue
            cur = c.execute("INSERT OR IGNORE INTO exp_preds(model,version,league,eid,pid,name,key,line,p,mu,p_ref,price_over,price_under,p_close,start_ts,created_at) "
                            "VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                            (MODELS[r["key"]][0], pr["version"], item["league"], item["eid"], r["aid"], r["player"], r["key"], float(r["line"]), pr["p"], pr["mu"],
                             r.get("p_pin"), r.get("over_price"), r.get("under_price"), r.get("p_pin"), item["start_ts"], now))
            n += cur.rowcount or 0
            # cierre: el último precio de Pinnacle antes del inicio (misma línea)
            c.execute("UPDATE exp_preds SET p_close=? WHERE league=? AND eid=? AND pid=? AND key=? AND line=? AND y IS NULL",
                      (r.get("p_pin"), item["league"], item["eid"], r["aid"], r["key"], float(r["line"])))
        c.commit()
    return n


# ------------------------------------------------------------------ fútbol: fj-bayes-v1 (exp. 27)
def fjb_grupo(pos):
    """Posición de ESPN -> D / M / F, con la MISMA regla del experimento 27 (los hiperparámetros se estimaron con ella)."""
    p = str(pos or "").upper()
    if p in ("SUB", ""): return None
    if p.startswith("CD") or p in ("RB", "LB", "LWB", "RWB", "D", "SW"): return "D"
    if p.startswith("CF") or p in ("F", "ST", "LW", "RW", "LF", "RF", "SS"): return "F"
    return "M"


def fjb_predict(rows, line=FJB_LINE):
    """rows = [(mins, remates, pos)] de los partidos ANTERIORES del jugador, del más viejo al más reciente. -> dict(p, mu, r, grupo) o None.
    Tasa posterior (α + remates) / (β + minutos/90) × minutos esperados/90; la predictiva exacta es binomial negativa con r = α + remates."""
    from .futbol_jugadores import ewm
    H = [(float(m), float(s or 0), p) for m, s, p in rows if (m or 0) > 0 and str(p or "").upper() != "G"]
    if len(H) < FJB_MIN_PREV: return None
    cnt = {}
    for _, _, p in H:
        g = fjb_grupo(p)
        if g: cnt[g] = cnt.get(g, 0) + 1
    if not cnt: return None                                       # siempre suplente y sin posición conocida: no se adivina
    g = min(cnt, key=lambda k: (-cnt[k], k)); a, b = FJB_HYPER[g]
    sh = sum(h[1] for h in H); m90 = sum(h[0] for h in H) / 90
    mu = (a + sh) / (b + m90) * ewm([h[0] for h in H], FJB_HL) / 90
    return dict(p=round(_nb_sf(line, mu, a + sh), 4), mu=round(mu, 3), r=a + sh, grupo=g)


def log_futbol(league, eid, start_ts, proj, pins=None, now=None):
    """Registra fj-bayes-v1 y su control para los jugadores de campo proyectados (salida de futbol_jugadores.match).
    pins = {pid: dict(line, p, over, under)} si Pinnacle publica remates del jugador. Sólo antes del inicio; la primera vez queda congelada."""
    from . import futbol_datos as FD, futbol_jugadores as FJ
    now = int(now or time.time())
    if not proj or start_ts is None or now >= int(start_ts) or league not in FD.LIGAS: return 0      # sin historial de esa liga no se podría calificar
    pins, n = pins or {}, 0
    ins = ("INSERT OR IGNORE INTO exp_preds(model,version,league,eid,pid,name,key,line,p,mu,p_ref,price_over,price_under,p_close,start_ts,created_at) "
           "VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)")
    with history._lock:
        c = _c()
        if c is None: return 0
        FD._c()
        for t in (proj.get("equipos") or {}).values():
            for j in t.get("jugadores") or []:
                act = (j.get("stats") or {}).get("shots")
                if not act: continue                              # porteros: sin modelo de remates
                pid, pin = str(j["pid"]), pins.get(str(j["pid"])) or {}
                H = c.execute("SELECT mins, shots, pos FROM fut_jp WHERE pid=? AND start_ts<? ORDER BY start_ts", (pid, int(start_ts))).fetchall()
                for line in sorted({FJB_LINE} | ({float(pin["line"])} if pin.get("line") is not None else set())):
                    b = fjb_predict(H, line)
                    if not b: continue
                    ref = (pin.get("p"), pin.get("over"), pin.get("under")) if pin.get("line") == line else (None, None, None)
                    com = (league, str(eid), pid, j.get("name"), "shots", line)
                    n += c.execute(ins, (FJB_MODEL, FJB, *com, b["p"], b["mu"], *ref, ref[0], int(start_ts), now)).rowcount or 0
                    c.execute(ins, (FJB_MODEL, FJ.VERSION + FJB_CONTROL_SUF, *com, round(_nb_sf(line, act["mu"], act["r"]), 4), act["mu"], *ref, ref[0], int(start_ts), now))
                    if ref[0] is not None:                        # cierre: último precio de Pinnacle antes del inicio (misma línea)
                        c.execute("UPDATE exp_preds SET p_close=? WHERE league=? AND eid=? AND pid=? AND key='shots' AND line=? AND y IS NULL", (ref[0], league, str(eid), pid, line))
        c.commit()
    return n


async def registrar_futbol(league, game, proj, now=None):
    """Busca el precio de Pinnacle de remates por jugador (si existe) y registra. Hoy Pinnacle no los publica en la fuente de la app
    (23-dic-2026: 0 props de jugador en Premier, LaLiga, Serie A y Liga MX): entonces p_ref queda vacío, no se estima."""
    from .data import parse_dt
    from .intel import same_player
    from .market import match_event
    from .odds import am_to_prob, devig
    from .propvalor import pin_props
    st = parse_dt(game.get("date")); pins = {}
    if not st: return 0
    try:
        P_ = [p for p in await pin_props(league) or [] if p["key"] == "shots"]
        evs = {p["parent"]: dict(id=p["parent"], home=p["home"], away=p["away"], start=p["start"]) for p in P_}
        ev = match_event(list(evs.values()), game["home"]["name"], game["away"]["name"], st)[0] if evs else None
        for p in P_ if ev else []:
            if p["parent"] != ev["id"]: continue
            pid = next((str(j["pid"]) for t in proj["equipos"].values() for j in t["jugadores"] if same_player(j["name"], p["player"])), None)
            if pid: pins[pid] = dict(line=p["line"], p=round(devig([am_to_prob(p["over"]), am_to_prob(p["under"])])[0][0], 4), over=p["over"], under=p["under"])
    except Exception:
        pins = {}
    return log_futbol(league, game["id"], int(st.timestamp()), proj, pins, now)


def grade_futbol(now=None):
    """Califica fj-bayes-v1 y su control con el resultado real de ESPN ya guardado (fut_jp). No jugó: anulado (y NULL)."""
    from . import futbol_datos as FD
    now, n = int(now or time.time()), 0
    with history._lock:
        c = _c()
        if c is None: return 0
        FD._c()
        for rid, lg, eid, pid, line, sts in c.execute("SELECT rowid, league, eid, pid, line, start_ts FROM exp_preds WHERE model=? AND graded_at IS NULL AND start_ts<?", (FJB_MODEL, now - 3 * 3600)).fetchall():
            r = c.execute("SELECT mins, shots FROM fut_jp WHERE league=? AND eid=? AND pid=?", (lg, eid, pid)).fetchone()
            if r is None and not c.execute("SELECT 1 FROM fut_partido WHERE league=? AND eid=?", (lg, eid)).fetchone():
                if now - sts > 14 * 86400: c.execute("UPDATE exp_preds SET graded_at=?, note='partido sin datos en ESPN' WHERE rowid=?", (now, rid))
                continue                                          # todavía no se descarga (o se aplazó)
            if r is None or not (r[0] or 0) > 0:
                c.execute("UPDATE exp_preds SET graded_at=?, note='no jugó' WHERE rowid=?", (now, rid)); continue
            c.execute("UPDATE exp_preds SET result=?, y=?, graded_at=? WHERE rowid=?", (r[1], None if r[1] == line else int(r[1] > line), now, rid)); n += 1
        c.commit()
    return n


async def grade(now=None):
    """Califica con el gamelog real de ESPN (igual que pm_preds). Si no jugó en 2 días: anulado (y NULL). El fútbol, con fut_jp."""
    from . import props as P
    from .config import LEAGUES
    now = int(now or time.time())
    nf = grade_futbol(now)
    with history._lock:
        c = _c()
        pend = c.execute("SELECT rowid, league, eid, pid, key, line, start_ts FROM exp_preds WHERE graded_at IS NULL AND start_ts<? AND model<>?", (now - 5 * 3600, FJB_MODEL)).fetchall() if c else []
    logs, n = {}, nf
    for rid, lg, eid, aid, key, line, sts in pend:
        if (lg, aid) not in logs:
            try: logs[(lg, aid)] = await P.gamelog(lg, aid)
            except Exception: logs[(lg, aid)] = None
        gl = logs[(lg, aid)]
        if gl is None: continue
        g = next((x for x in gl if str(x.get("eid")) == str(eid)), None)
        with history._lock:
            c = _c()
            if g is None:
                if now - sts > 2 * 86400: c.execute("UPDATE exp_preds SET graded_at=?, note='no jugó' WHERE rowid=?", (now, rid))
                c.commit(); continue
            v = P.stat_value(LEAGUES[lg]["family"], key, g.get("s") or {})
            if v is None:
                c.execute("UPDATE exp_preds SET graded_at=?, note='ESPN no trae esa estadística' WHERE rowid=?", (now, rid))
            else:
                c.execute("UPDATE exp_preds SET result=?, y=?, graded_at=? WHERE rowid=?", (v, None if v == line else int(v > line), now, rid)); n += 1
            c.commit()
    return n
