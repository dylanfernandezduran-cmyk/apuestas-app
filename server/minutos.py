"""Minutos proyectados de NBA con historia (RotoWire, gratis sólo para el equipo visitante).

Antes la proyección se usaba al momento y se perdía: no había forma de entrenar ni validar nada con minutos. Ahora cada
proyección se guarda con su hora (tabla nba_min_snap, sólo cuando cambia), antes del partido. Es la historia que hacía falta para un modelo de
props de NBA con minutos: cuando haya suficientes partidos se compara la proyección con los minutos reales de ESPN.
"""
from __future__ import annotations

import json
import time

from . import history


def _c():
    c = history._open()
    if c is None: return None
    c.execute("CREATE TABLE IF NOT EXISTS nba_min_snap(league TEXT, eid TEXT, team TEXT, ts INTEGER, start_ts INTEGER, players TEXT)")
    c.execute("CREATE INDEX IF NOT EXISTS ix_nms ON nba_min_snap(league, eid, team, ts)")
    return c


def track(league, eid, team, start_ts, players, now=None):
    """Guarda la proyección (sólo antes del partido y sólo si cambió). -> True si se guardó."""
    now = int(now or time.time())
    if not players or (start_ts and now >= int(start_ts)): return False
    cur = json.dumps([dict(name=p.get("name"), proj=p.get("proj"), lo=p.get("lo"), hi=p.get("hi"), inj=p.get("inj"), role=p.get("role")) for p in players],
                     ensure_ascii=False, sort_keys=True)
    with history._lock:
        c = _c()
        if c is None: return False
        last = c.execute("SELECT players FROM nba_min_snap WHERE league=? AND eid=? AND team=? ORDER BY ts DESC LIMIT 1", (league, str(eid), team)).fetchone()
        if last and last[0] == cur: return False
        c.execute("INSERT INTO nba_min_snap VALUES(?,?,?,?,?,?)", (league, str(eid), team, now, int(start_ts) if start_ts else None, cur)); c.commit()
    return True


def last_before_start(league, eid, team):
    with history._lock:
        c = _c()
        r = c.execute("SELECT players FROM nba_min_snap WHERE league=? AND eid=? AND team=? AND (start_ts IS NULL OR ts<start_ts) ORDER BY ts DESC LIMIT 1",
                      (league, str(eid), team)).fetchone()
    return json.loads(r[0]) if r else None


def cobertura():
    with history._lock:
        c = _c()
        return dict(partidos=c.execute("SELECT COUNT(DISTINCT eid) FROM nba_min_snap").fetchone()[0], fotos=c.execute("SELECT COUNT(*) FROM nba_min_snap").fetchone()[0])
