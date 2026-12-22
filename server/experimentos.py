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


async def grade(now=None):
    """Califica con el gamelog real de ESPN (igual que pm_preds). Si no jugó en 2 días: anulado (y NULL)."""
    from . import props as P
    from .config import LEAGUES
    now = int(now or time.time())
    with history._lock:
        c = _c()
        pend = c.execute("SELECT rowid, league, eid, pid, key, line, start_ts FROM exp_preds WHERE graded_at IS NULL AND start_ts<?", (now - 5 * 3600,)).fetchall() if c else []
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
