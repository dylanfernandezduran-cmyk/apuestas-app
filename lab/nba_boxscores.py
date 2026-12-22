"""Descarga boxscores reales de NBA (ESPN, API pública) a un CSV local para el experimento 11. No se versiona el CSV.

Uso: python lab/nba_boxscores.py [salida.csv]
Temporadas: 2025-26 completa (fase regular) y 2026-27 a la fecha. Una fila por jugador-partido que jugó.
"""
from __future__ import annotations

import csv, json, os, sys, time, urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta

OUT = sys.argv[1] if len(sys.argv) > 1 else "/tmp/nba/box.csv"
RANGES = [(date(2025, 10, 21), date(2026, 4, 12)), (date(2026, 10, 20), date.today() - timedelta(days=1))]
SB = "https://site.api.espn.com/apis/site/v2/sports/basketball/nba/scoreboard?dates={}"
SU = "https://site.api.espn.com/apis/site/v2/sports/basketball/nba/summary?event={}"
COLS = ["season", "date", "eid", "team", "opp", "home", "starter", "pid", "name", "pos", "min", "pts", "fgm", "fga", "fg3m", "fg3a",
        "ftm", "fta", "reb", "ast", "tov", "stl", "blk", "oreb", "dreb", "pf", "team_pts", "opp_pts"]


def get(url, tries=3):
    for i in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "nrnm-lab"}), timeout=30) as r:
                return json.loads(r.read())
        except Exception:
            time.sleep(1 + i)
    return None


def events_for(d):
    j = get(SB.format(d.strftime("%Y%m%d"))) or {}
    out = []
    for e in j.get("events", []):
        st = e.get("season") or {}
        if st.get("type") != 2 or not e["status"]["type"].get("completed"): continue
        out.append((e["id"], st.get("year"), d.isoformat()))
    return out


def parse(eid, season, day):
    j = get(SU.format(eid))
    if not j: return []
    comp = j["header"]["competitions"][0]
    side = {c["team"]["abbreviation"]: c for c in comp["competitors"]}
    rows = []
    for t in j.get("boxscore", {}).get("players", []):
        ab = t["team"]["abbreviation"]; me = side.get(ab) or {}
        opp = [k for k in side if k != ab]; opp = opp[0] if opp else ""
        st = t["statistics"][0]; keys = st.get("keys") or []
        for a in st.get("athletes", []):
            if a.get("didNotPlay") or not a.get("stats"): continue
            v = dict(zip(keys, a["stats"]))
            try:
                mins = float(v.get("minutes") or 0)
            except ValueError:
                continue
            if mins <= 0: continue
            def mm(k):
                s = v.get(k) or "0-0"; x, y = s.split("-"); return int(x), int(y)
            fgm, fga = mm("fieldGoalsMade-fieldGoalsAttempted"); f3m, f3a = mm("threePointFieldGoalsMade-threePointFieldGoalsAttempted")
            ftm, fta = mm("freeThrowsMade-freeThrowsAttempted")
            n = lambda k: int(float(v.get(k) or 0))
            rows.append(dict(season=season, date=day, eid=eid, team=ab, opp=opp, home=int(me.get("homeAway") == "home"), starter=int(bool(a.get("starter"))),
                             pid=a["athlete"]["id"], name=a["athlete"]["displayName"], pos=(a["athlete"].get("position") or {}).get("abbreviation", ""),
                             min=mins, pts=n("points"), fgm=fgm, fga=fga, fg3m=f3m, fg3a=f3a, ftm=ftm, fta=fta, reb=n("rebounds"), ast=n("assists"),
                             tov=n("turnovers"), stl=n("steals"), blk=n("blocks"), oreb=n("offensiveRebounds"), dreb=n("defensiveRebounds"), pf=n("fouls"),
                             team_pts=int(me.get("score") or 0), opp_pts=int((side.get(opp) or {}).get("score") or 0)))
    return rows


if __name__ == "__main__":
    days = []
    for a, b in RANGES:
        d = a
        while d <= b: days.append(d); d += timedelta(days=1)
    with ThreadPoolExecutor(6) as ex:
        evs = [e for lst in ex.map(events_for, days) for e in lst]
    print("partidos:", len(evs), file=sys.stderr)
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    n = 0
    with open(OUT, "w", newline="") as f, ThreadPoolExecutor(6) as ex:
        w = csv.DictWriter(f, COLS); w.writeheader()
        for rows in ex.map(lambda e: parse(*e), evs):
            for r in rows: w.writerow(r); n += 1
    print("filas:", n, file=sys.stderr)
