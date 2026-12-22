"""Historial de fútbol por jugador y partido (ESPN, API pública), guardado en la base de forma incremental.

Lo que el laboratorio descargaba a /tmp cada vez (lab/futbol_espn.py) ahora vive en la base para que los modelos
especializados (server/futbol_jugadores.py) corran en la app con los mismos datos:
  fut_partido(league, eid, date, start_ts, home, away, hg, ag, hg1, ag1, hc1, hc2, ac1, ac2, hk1, hk2, ak1, ak2, ingested_at)
  fut_jp(league, eid, date, start_ts, side, team, opp, pid, name, pos, starter, mins, shots, sot, goals, ast, fc, fs, yc, rc,
         saves, faced, ingested_at)
`ingested_at` = cuándo se supo el dato (siempre después del partido): permite reconstruir qué estaba disponible antes de
cada encuentro. Sólo partidos terminados. Nada se estima: si ESPN no trae una estadística, queda 0 como la publica ESPN
(el laboratorio usó el mismo criterio).
"""
from __future__ import annotations

import json
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone

from . import history

LIGAS = ("eng.1", "esp.1", "ita.1", "ger.1", "fra.1", "mex.1", "usa.1", "uefa.champions", "uefa.europa")
DESDE = date(2025, 8, 15)          # inicio del historial (mismo que el laboratorio)
SB = "https://site.api.espn.com/apis/site/v2/sports/soccer/{}/scoreboard?dates={}"
SU = "https://site.api.espn.com/apis/site/v2/sports/soccer/{}/summary?event={}"
COLS_P = ("league", "eid", "date", "start_ts", "home", "away", "hg", "ag", "hg1", "ag1", "hc1", "hc2", "ac1", "ac2",
          "hk1", "hk2", "ak1", "ak2", "ingested_at")
COLS_J = ("league", "eid", "date", "start_ts", "side", "team", "opp", "team_id", "opp_id", "pid", "name", "pos", "starter", "mins", "shots", "sot",
          "goals", "ast", "fc", "fs", "yc", "rc", "saves", "faced", "ingested_at")


def _c():
    c = history._open()
    if c is None: return None
    c.execute(f"CREATE TABLE IF NOT EXISTS fut_partido({', '.join(COLS_P)}, PRIMARY KEY(league, eid))")
    c.execute(f"CREATE TABLE IF NOT EXISTS fut_jp({', '.join(COLS_J)}, PRIMARY KEY(league, eid, pid))")
    c.execute("CREATE INDEX IF NOT EXISTS ix_fut_jp_pid ON fut_jp(pid, start_ts)")
    c.execute("CREATE INDEX IF NOT EXISTS ix_fut_jp_team ON fut_jp(team_id, start_ts)")
    c.execute("CREATE TABLE IF NOT EXISTS fut_scan(league TEXT, day TEXT, ts INTEGER, PRIMARY KEY(league, day))")
    return c


def _get(url, getter=None):
    if getter: return getter(url)
    for i in range(3):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "nrnm"}), timeout=30) as r:
                return json.loads(r.read())
        except Exception:
            time.sleep(1 + i)
    return None


def _minute(ev):
    v = (ev.get("clock") or {}).get("value")
    try:
        return min(90.0, float(v) / 60)
    except (TypeError, ValueError):
        return None


def parse(lg, eid, day, j):
    """Resumen de ESPN -> (partido, [jugadores]) o None. Misma lógica que lab/futbol_espn.py + goles del 1.er tiempo."""
    if not j or not j.get("rosters"): return None
    comp = j["header"]["competitions"][0]
    if not ((comp.get("status") or {}).get("type") or {}).get("completed", True): return None
    home = [c for c in comp["competitors"] if c["homeAway"] == "home"][0]
    away = [c for c in comp["competitors"] if c["homeAway"] == "away"][0]
    tname = {home["team"]["displayName"]: "home", away["team"]["displayName"]: "away"}
    sub_in, sub_out = {}, {}
    cards = {("home", 1): 0, ("home", 2): 0, ("away", 1): 0, ("away", 2): 0}
    goals1 = {"home": 0, "away": 0}
    for k in j.get("keyEvents") or []:
        t = (k.get("type") or {}).get("type") or ""; per = (k.get("period") or {}).get("number") or 0
        if t == "substitution":
            ps = k.get("participants") or []; m = _minute(k)
            if len(ps) >= 2 and m is not None:
                sub_in[ps[0]["athlete"]["id"]] = m; sub_out[ps[1]["athlete"]["id"]] = m
        if t in ("yellow-card", "red-card") and per in (1, 2):
            s = tname.get((k.get("team") or {}).get("displayName"))
            if s: cards[(s, per)] += 1
        if k.get("scoringPlay") and per == 1:
            s = tname.get((k.get("team") or {}).get("displayName"))
            if s: goals1[s] += 1
    corners = {("home", 1): 0, ("home", 2): 0, ("away", 1): 0, ("away", 2): 0}
    for cm in j.get("commentary") or []:
        pl = cm.get("play") or {}
        if (pl.get("type") or {}).get("type") != "corner-awarded": continue
        per = (pl.get("period") or {}).get("number"); s = tname.get((pl.get("team") or {}).get("displayName"))
        if s and per in (1, 2): corners[(s, per)] += 1
    try:
        st = int(datetime.fromisoformat(comp["date"].replace("Z", "+00:00")).timestamp())
    except Exception:
        st = None
    now = int(time.time())
    m = dict(league=lg, eid=str(eid), date=day, start_ts=st, home=home["team"]["displayName"], away=away["team"]["displayName"],
             hg=int(home.get("score") or 0), ag=int(away.get("score") or 0), hg1=goals1["home"], ag1=goals1["away"],
             hc1=corners[("home", 1)], hc2=corners[("home", 2)], ac1=corners[("away", 1)], ac2=corners[("away", 2)],
             hk1=cards[("home", 1)], hk2=cards[("home", 2)], ak1=cards[("away", 1)], ak2=cards[("away", 2)], ingested_at=now)
    P = []
    tid = {"home": str(home["team"]["id"]), "away": str(away["team"]["id"])}
    for r in j["rosters"]:
        s = "home" if r.get("homeAway") == "home" else "away"
        team = r["team"]["displayName"]
        for p in r.get("roster") or []:
            stt = {x["name"]: x.get("value") for x in p.get("stats") or []}
            pid = p["athlete"]["id"]; starter = bool(p.get("starter"))
            if starter: mins = sub_out.get(pid, 90.0)
            elif pid in sub_in: mins = 90.0 - sub_in[pid]
            else: mins = 0.0
            if mins <= 0 and not stt.get("appearances"): continue

            def g(k):
                try: return float(stt.get(k) or 0)
                except (TypeError, ValueError): return 0.0
            P.append(dict(league=lg, eid=str(eid), date=day, start_ts=st, side=s, team=team, opp=m["away" if s == "home" else "home"],
                          team_id=tid[s], opp_id=tid["away" if s == "home" else "home"], pid=str(pid), name=p["athlete"]["displayName"], pos=(p.get("position") or {}).get("abbreviation", ""),
                          starter=int(starter), mins=round(mins, 1), shots=g("totalShots"), sot=g("shotsOnTarget"), goals=g("totalGoals"),
                          ast=g("goalAssists"), fc=g("foulsCommitted"), fs=g("foulsSuffered"), yc=g("yellowCards"), rc=g("redCards"),
                          saves=g("saves"), faced=g("shotsFaced"), ingested_at=now))
    return m, P


def ingest(max_new=300, days_back=4, leagues=LIGAS, getter=None, today=None, workers=8, budget_s=150):
    """Agrega partidos terminados que falten. Recorre primero los últimos `days_back` días y después rellena el historial
    hacia atrás (desde DESDE) con lo que alcance de `max_new` y `budget_s`. -> dict(nuevos, dias_revisados)."""
    t0 = time.time()
    today = today or datetime.now(timezone.utc).date()
    with history._lock:
        c = _c()
        if c is None: return dict(nuevos=0, error="sin base")
        have = {(r[0], r[1]) for r in c.execute("SELECT league, eid FROM fut_partido")}
        scanned = {(r[0], r[1]) for r in c.execute("SELECT league, day FROM fut_scan")}
    days = [today - timedelta(days=i) for i in range(1, days_back + 1)]
    d = today - timedelta(days=days_back + 1)
    while d >= DESDE:
        days.append(d); d -= timedelta(days=1)
    # los días recientes se revisan siempre; los viejos sólo si no se revisaron antes
    jobs = [(lg, dd) for dd in days for lg in leagues if dd >= today - timedelta(days=days_back) or (lg, dd.isoformat()) not in scanned]
    todo, revis = [], []
    with ThreadPoolExecutor(workers) as ex:
        for i in range(0, len(jobs), workers * 4):
            if len(todo) >= max_new or time.time() - t0 > budget_s * 0.4: break
            chunk = jobs[i:i + workers * 4]
            for (lg, dd), j in zip(chunk, ex.map(lambda a: _get(SB.format(a[0], a[1].strftime("%Y%m%d")), getter), chunk)):
                if j is None: continue
                revis.append((lg, dd.isoformat()))
                for e in j.get("events") or []:
                    if ((e.get("status") or {}).get("type") or {}).get("completed") and (lg, str(e["id"])) not in have:
                        todo.append((lg, str(e["id"]), dd.isoformat()))
    todo = todo[:max_new]
    rows_p, rows_j = [], []
    with ThreadPoolExecutor(workers) as ex:
        for (lg, eid, day), j in zip(todo, ex.map(lambda a: _get(SU.format(a[0], a[1]), getter), todo)):
            if time.time() - t0 > budget_s: break
            r = parse(lg, eid, day, j)
            if r: rows_p.append(r[0]); rows_j.extend(r[1])
    with history._lock:
        c = _c()
        c.executemany(f"INSERT OR IGNORE INTO fut_partido VALUES({', '.join('?' * len(COLS_P))})", [tuple(m[k] for k in COLS_P) for m in rows_p])
        c.executemany(f"INSERT OR IGNORE INTO fut_jp VALUES({', '.join('?' * len(COLS_J))})", [tuple(p[k] for k in COLS_J) for p in rows_j])
        # un día viejo cuenta como revisado sólo si todos sus partidos ya están (si se cortó por tiempo, se vuelve a ver)
        done = {(m["league"], m["date"]) for m in rows_p}
        pend = {(lg, day) for lg, _, day in todo} - done
        c.executemany("INSERT OR REPLACE INTO fut_scan VALUES(?,?,?)", [(lg, dd, int(time.time())) for lg, dd in revis if (lg, dd) not in pend])
        c.commit()
    return dict(nuevos=len(rows_p), jugadores=len(rows_j), dias_revisados=len(revis), pendientes=max(0, len(todo) - len(rows_p)),
                segundos=round(time.time() - t0, 1))


def cobertura():
    """Cuántos partidos y jugador-partido hay por liga y hasta qué fecha (para la página de fuentes)."""
    with history._lock:
        c = _c()
        if c is None: return {}
        return {lg: dict(partidos=n, desde=a, hasta=b) for lg, n, a, b in
                c.execute("SELECT league, COUNT(*), MIN(date), MAX(date) FROM fut_partido GROUP BY league")}
