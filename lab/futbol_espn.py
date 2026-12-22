"""Descarga partidos de fútbol de ESPN (API pública) y guarda, por partido y por jugador, lo necesario para el experimento 14.

Por jugador: titular, minutos (por los cambios con su minuto), remates, a puerta, goles, asistencias, faltas cometidas y
recibidas, amarillas, rojas, atajadas, remates recibidos (porteros), posición.
Por partido y mitad: córners y tarjetas de cada equipo (comentario y eventos clave con su periodo).
Ligas: Premier, LaLiga, Serie A, Bundesliga, Ligue 1. Temporadas: 2025-26 y 2026-27 a la fecha.
Salidas (no se versionan): /tmp/fut/players.csv y /tmp/fut/matches.csv
"""
from __future__ import annotations

import csv, json, os, re, sys, time, urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta

LGS = ["eng.1", "esp.1", "ita.1", "ger.1", "fra.1"]
RANGES = [(date(2025, 8, 15), date(2026, 5, 31)), (date(2026, 8, 14), date.today() - timedelta(days=1))]
SB = "https://site.api.espn.com/apis/site/v2/sports/soccer/{}/scoreboard?dates={}"
SU = "https://site.api.espn.com/apis/site/v2/sports/soccer/{}/summary?event={}"
OUT = sys.argv[1] if len(sys.argv) > 1 else "/tmp/fut"


def get(url):
    for i in range(3):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "nrnm-lab"}), timeout=40) as r: return json.loads(r.read())
        except Exception:
            time.sleep(1 + i)
    return None


def events(args):
    lg, d = args
    j = get(SB.format(lg, d.strftime("%Y%m%d"))) or {}
    return [(lg, e["id"], d.isoformat()) for e in j.get("events", []) if e["status"]["type"].get("completed")]


def minute(ev):
    v = (ev.get("clock") or {}).get("value")
    try:
        return min(90.0, float(v) / 60)
    except (TypeError, ValueError):
        m = re.match(r"(\d+)", (ev.get("clock") or {}).get("displayValue") or "")
        return min(90.0, float(m.group(1))) if m else None


def parse(args):
    lg, eid, day = args
    j = get(SU.format(lg, eid))
    if not j or not j.get("rosters"): return None
    comp = j["header"]["competitions"][0]
    side = {c["team"]["id"]: c for c in comp["competitors"]}
    home = [c for c in comp["competitors"] if c["homeAway"] == "home"][0]; away = [c for c in comp["competitors"] if c["homeAway"] == "away"][0]
    tname = {home["team"]["displayName"]: "home", away["team"]["displayName"]: "away"}
    sub_in, sub_out = {}, {}
    cards_h = {("home", 1): 0, ("home", 2): 0, ("away", 1): 0, ("away", 2): 0}
    for k in j.get("keyEvents") or []:
        t = (k.get("type") or {}).get("type"); per = (k.get("period") or {}).get("number") or 0
        if t == "substitution":
            ps = k.get("participants") or []
            m = minute(k)
            if len(ps) >= 2 and m is not None:
                sub_in[ps[0]["athlete"]["id"]] = m; sub_out[ps[1]["athlete"]["id"]] = m
        if t in ("yellow-card", "red-card") and per in (1, 2):
            s = tname.get((k.get("team") or {}).get("displayName"))
            if s: cards_h[(s, per)] += 1
    corners = {("home", 1): 0, ("home", 2): 0, ("away", 1): 0, ("away", 2): 0}
    for c in j.get("commentary") or []:
        pl = c.get("play") or {}
        if (pl.get("type") or {}).get("type") != "corner-awarded": continue
        per = (pl.get("period") or {}).get("number"); s = tname.get((pl.get("team") or {}).get("displayName"))
        if s and per in (1, 2): corners[(s, per)] += 1
    match = dict(lg=lg, eid=eid, date=day, home=home["team"]["displayName"], away=away["team"]["displayName"],
                 hg=int(home.get("score") or 0), ag=int(away.get("score") or 0),
                 hc1=corners[("home", 1)], hc2=corners[("home", 2)], ac1=corners[("away", 1)], ac2=corners[("away", 2)],
                 hk1=cards_h[("home", 1)], hk2=cards_h[("home", 2)], ak1=cards_h[("away", 1)], ak2=cards_h[("away", 2)],
                 n_comment=len(j.get("commentary") or []))
    players = []
    for r in j["rosters"]:
        s = "home" if r.get("homeAway") == "home" else "away"
        team = r["team"]["displayName"]
        for p in r.get("roster") or []:
            st = {x["name"]: x.get("value") for x in p.get("stats") or []}
            pid = p["athlete"]["id"]; starter = bool(p.get("starter"))
            if starter: mins = sub_out.get(pid, 90.0)
            elif pid in sub_in: mins = 90.0 - sub_in[pid]
            else: mins = 0.0
            if mins <= 0 and not st.get("appearances"): continue
            def g(k):
                try: return float(st.get(k) or 0)
                except (TypeError, ValueError): return 0.0
            players.append(dict(lg=lg, eid=eid, date=day, side=s, team=team, opp=match["away" if s == "home" else "home"], pid=pid,
                                name=p["athlete"]["displayName"], pos=(p.get("position") or {}).get("abbreviation", ""), starter=int(starter),
                                mins=round(mins, 1), shots=g("totalShots"), sot=g("shotsOnTarget"), goals=g("totalGoals"), ast=g("goalAssists"),
                                fc=g("foulsCommitted"), fs=g("foulsSuffered"), yc=g("yellowCards"), rc=g("redCards"), saves=g("saves"), faced=g("shotsFaced")))
    return match, players


if __name__ == "__main__":
    os.makedirs(OUT, exist_ok=True)
    jobs = []
    for lg in LGS:
        for a, b in RANGES:
            d = a
            while d <= b: jobs.append((lg, d)); d += timedelta(days=1)
    with ThreadPoolExecutor(8) as ex:
        evs = sorted({e for lst in ex.map(events, jobs) for e in lst})
    print("partidos:", len(evs), file=sys.stderr)
    M, P = [], []
    with ThreadPoolExecutor(8) as ex:
        for res in ex.map(parse, evs):
            if res: M.append(res[0]); P.extend(res[1])
    for name, rows in (("matches.csv", M), ("players.csv", P)):
        with open(os.path.join(OUT, name), "w", newline="") as f:
            w = csv.DictWriter(f, list(rows[0].keys())); w.writeheader(); w.writerows(rows)
    print("partidos con datos:", len(M), "jugador-partido:", len(P), file=sys.stderr)
