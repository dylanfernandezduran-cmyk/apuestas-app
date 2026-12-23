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
Fútbol (experimento 27, lab/bayes_jugador.py, T107):
  fj-bayes-v1       remates por jugador: Bayes jerárquico empírico Gamma–Poisson por posición (D, M, F). Tasa posterior
                    (α + remates previos) / (β + minutos previos/90) × minutos esperados (EWMA vida media 4); P(Más) con la
                    predictiva posterior (binomial negativa, r = α + remates previos). Hiperparámetros CONGELADOS abajo
                    (entrenamiento del exp. 27). −14.3 % de devianza contra la media móvil en el laboratorio.
                    Se registra antes de cada partido (próximas 48 h) para los mismos jugadores que proyecta el modelo actual
                    (fj-2026-12-22), en líneas 0.5 / 1.5 / 2.5 y en cualquier línea real de props, con la probabilidad del
                    modelo actual al lado (p_base) para compararlos en papel. Se califica con fut_jp. No reemplaza a nadie.
                    Aviso: el 14.3 % es contra la media móvil. Contra el modelo ACTUAL, en 118 partidos ya jugados (3,053 jugadores,
                    23-dic-2026) salió algo peor: devianza −1.1 % (IC 95 % −2.0 a −0.3). Pinnacle no publica remates por jugador en
                    la fuente de la app (revisado el 23-dic-2026): p_ref queda vacío, no se estima.
Todo queda en simulación: sólo el registro contra Pinnacle dirá si alguna sirve.
"""
from __future__ import annotations

import json
import math
import time

from . import history
from .futbol_datos import LIGAS

MODELS = {
    "rush_att": ("Acarreos NFL", "nfl-acarreos-v2"), "tackles": ("Tackles NFL", "nfl-tackles-v1"),
    "long_rec": ("Recepción más larga NFL", "nfl-rec-larga-v1"), "long_rush": ("Carrera más larga NFL", "nfl-car-larga-v1"),
    "long_pass": ("Pase completo más largo NFL", "nfl-pase-largo-v1"),
}
R_DISP = {"rush_att": 3, "tackles": 12}

# fj-bayes-v1: hiperparámetros congelados del exp. 27 (lab/resultados/bayes_jugador.json). No se recalculan.
FJB_VERSION = "fj-bayes-v1"
FJB_MODEL = "Remates jugador fútbol (Bayes)"
FJB_HYPER = {"D": (4.225, 7.505), "M": (3.317, 2.401), "F": (15.42, 6.091)}
FJB_LINES = (0.5, 1.5, 2.5)


def _c():
    c = history._open()
    if c is None: return None
    c.execute("""CREATE TABLE IF NOT EXISTS exp_preds(model TEXT, version TEXT, league TEXT, eid TEXT, pid TEXT, name TEXT, key TEXT, line REAL,
                 p REAL, mu REAL, p_ref REAL, price_over INTEGER, price_under INTEGER, p_close REAL, start_ts INTEGER, created_at INTEGER,
                 result REAL, y INTEGER, graded_at INTEGER, note TEXT, PRIMARY KEY(version, league, eid, pid, key, line))""")
    if "p_base" not in {r[1] for r in c.execute("PRAGMA table_info(exp_preds)")}:
        c.execute("ALTER TABLE exp_preds ADD COLUMN p_base REAL")       # probabilidad del modelo actual en el mismo registro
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


async def grade(now=None):
    """Califica con el gamelog real de ESPN (igual que pm_preds). Si no jugó en 2 días: anulado (y NULL)."""
    from . import props as P
    from .config import LEAGUES
    now = int(now or time.time())
    with history._lock:
        c = _c()
        pend = c.execute("SELECT rowid, league, eid, pid, key, line, start_ts FROM exp_preds WHERE graded_at IS NULL AND start_ts<? AND version NOT LIKE 'fj-%'",
                         (now - 5 * 3600,)).fetchall() if c else []
    logs, n = {}, 0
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


# ------------------------------------------------------------------ fj-bayes-v1 (fútbol, remates por jugador, exp. 27)
def _fjb_grp(p):
    """Posiciones de ESPN -> D / M / F, igual que lab/bayes_jugador.py (SUB y vacío: sin posición)."""
    p = str(p or "").upper()
    if p in ("SUB", ""): return None
    if p.startswith("CD") or p in ("RB", "LB", "LWB", "RWB", "D", "SW"): return "D"
    if p.startswith("CF") or p in ("F", "ST", "LW", "RW", "LF", "RF", "SS"): return "F"
    return "M"


def fj_bayes_predict(c, pid, before):
    """-> dict(mu, r, pos, n) con sólo partidos anteriores a `before`, o None (portero, < 3 apariciones o sin posición)."""
    H = c.execute("SELECT pos, mins, shots FROM fut_jp WHERE pid=? AND start_ts<? AND mins>0 ORDER BY start_ts", (str(pid), int(before))).fetchall()
    if any(str(h[0] or "").upper() == "G" for h in H): return None
    if len(H) < 3: return None
    gs = [g for g in (_fjb_grp(h[0]) for h in H) if g]
    if not gs: return None
    pos = max(sorted(set(gs)), key=gs.count)                       # posición habitual (moda)
    a, b = FJB_HYPER[pos]
    cum_sh = sum(h[2] or 0 for h in H); cum_90 = sum(h[1] or 0 for h in H) / 90.0
    em = (_ewm([h[1] or 0 for h in H], 4) or 0) / 90.0
    ap, bp = a + cum_sh, b + cum_90
    return dict(mu=round(ap / bp * em, 4), r=ap, pos=pos, n=len(H))


def log_fj_bayes(league, eid, start_ts, fj_match, lines=None, now=None):
    """Registra fj-bayes-v1 SÓLO antes del inicio, una vez por (jugador, línea), para los jugadores que proyecta el modelo
    actual (FJ.match). Guarda al lado la probabilidad del modelo actual (p_base). Sin precio de Pinnacle: p_ref queda vacío."""
    from . import futbol_jugadores as FJ
    now = int(now or time.time())
    if not fj_match or start_ts is None or int(start_ts) <= now or league not in LIGAS: return 0      # liga sin historial: no se podría calificar
    lines = tuple(lines or FJB_LINES); n = 0
    with history._lock:
        c = _c()
        if c is None: return 0
        for side in ("home", "away"):
            for pl in ((fj_match.get("equipos") or {}).get(side) or {}).get("jugadores") or []:
                pid = pl.get("pid")
                if not pid: continue
                pr = fj_bayes_predict(c, pid, start_ts)
                if not pr: continue
                base = (pl.get("stats") or {}).get("shots")
                for ln in lines:
                    pb = round(FJ.nb_sf(ln, base["mu"], base.get("r")), 4) if base else None
                    cur = c.execute("INSERT OR IGNORE INTO exp_preds(model,version,league,eid,pid,name,key,line,p,mu,p_ref,p_close,start_ts,created_at,p_base,note) "
                                    "VALUES(?,?,?,?,?,?,?,?,?,?,NULL,NULL,?,?,?,?)",
                                    (FJB_MODEL, FJB_VERSION, league, str(eid), str(pid), pl.get("name"), "shots", float(ln),
                                     round(FJ.nb_sf(ln, pr["mu"], pr["r"]), 4), pr["mu"], int(start_ts), now, pb,
                                     "alineación confirmada" if pl.get("alineacion") is not None else None))
                    n += cur.rowcount or 0
        c.commit()
    return n


def log_fj_bayes_line(league, eid, start_ts, pid, name, line, p_base=None, price_over=None, price_under=None, now=None):
    """Igual que log_fj_bayes para una línea real de props (antes del inicio); guarda el precio de la casa de ese momento."""
    from . import futbol_jugadores as FJ
    now = int(now or time.time())
    if start_ts is None or int(start_ts) <= now or line is None or league not in LIGAS: return 0
    with history._lock:
        c = _c()
        if c is None: return 0
        pr = fj_bayes_predict(c, pid, start_ts)
        if not pr: return 0
        cur = c.execute("INSERT OR IGNORE INTO exp_preds(model,version,league,eid,pid,name,key,line,p,mu,p_ref,price_over,price_under,p_close,start_ts,created_at,p_base) "
                        "VALUES(?,?,?,?,?,?,?,?,?,?,NULL,?,?,NULL,?,?,?)",
                        (FJB_MODEL, FJB_VERSION, league, str(eid), str(pid), name, "shots", float(line), round(FJ.nb_sf(float(line), pr["mu"], pr["r"]), 4),
                         pr["mu"], price_over, price_under, int(start_ts), now, p_base))
        c.commit()
        return cur.rowcount or 0


def price_fj_bayes(league, eid, pid, line, over, under, now=None):
    """Precio de la casa (DraftKings vía ESPN) del MISMO momento en el registro fj-bayes-v1 de esa línea, una sola vez y antes
    del inicio. No es Pinnacle: no se usa como p_ref."""
    now = int(now or time.time())
    if over is None or line is None: return 0
    with history._lock:
        c = _c()
        if c is None: return 0
        cur = c.execute("UPDATE exp_preds SET price_over=?, price_under=? WHERE version=? AND league=? AND eid=? AND pid=? AND key='shots' AND line=? "
                        "AND price_over IS NULL AND y IS NULL AND start_ts>?",
                        (int(over), (int(under) if under is not None else None), FJB_VERSION, league, str(eid), str(pid), float(line), now))
        c.commit()
        return cur.rowcount or 0


def grade_fj_bayes(now=None):
    """Califica fj-bayes-v1 con fut_jp (remates reales). No jugó (sin minutos o fuera del partido descargado): anulado."""
    now = int(now or time.time()); n = 0
    with history._lock:
        c = _c()
        if c is None: return 0
        try:
            pend = c.execute("SELECT rowid, league, eid, pid, line FROM exp_preds WHERE version=? AND graded_at IS NULL AND start_ts<?",
                             (FJB_VERSION, now - 3 * 3600)).fetchall()
        except Exception:
            return 0
        for rid, lg, eid, pid, line in pend:
            try:
                r = c.execute("SELECT mins, shots FROM fut_jp WHERE league=? AND eid=? AND pid=?", (lg, eid, pid)).fetchone()
                done = c.execute("SELECT 1 FROM fut_partido WHERE league=? AND eid=?", (lg, eid)).fetchone()
            except Exception:
                return n
            if r is None or not (r[0] or 0) > 0:
                if not done: continue                                 # el partido aún no se descarga
                c.execute("UPDATE exp_preds SET graded_at=?, note='no jugó' WHERE rowid=?", (now, rid)); continue
            v = float(r[1] or 0)
            c.execute("UPDATE exp_preds SET result=?, y=?, graded_at=? WHERE rowid=?", (v, int(v > line), now, rid)); n += 1
        c.commit()
    return n
