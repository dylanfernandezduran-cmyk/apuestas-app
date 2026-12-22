"""Descarga los remates (con xG de StatsBomb) de la temporada 2015-16 completa de las 5 grandes ligas desde StatsBomb Open Data
(GitHub, licencia abierta con atribución a StatsBomb) y los resume por partido: xG, xG a puerta (xGOT no está en los datos abiertos
de 2015-16), remates, remates a puerta, xG de balón parado y penales. Salida: CSV local (no se versiona).

Uso: python lab/statsbomb_xg.py [salida.csv]
"""
from __future__ import annotations

import csv, json, os, sys, urllib.request
from concurrent.futures import ThreadPoolExecutor

BASE = "https://raw.githubusercontent.com/statsbomb/open-data/master/data"
COMPS = {2: "E0", 11: "SP1", 12: "I1", 9: "D1", 7: "F1"}   # competition_id -> código football-data
SEASON = 27                                                 # 2015/2016
OUT = sys.argv[1] if len(sys.argv) > 1 else "/tmp/sb/xg_1516.csv"


def get(url):
    for _ in range(3):
        try:
            with urllib.request.urlopen(url, timeout=60) as r: return json.loads(r.read())
        except Exception:
            pass
    return None


def summarize(m):
    ev = get(f"{BASE}/events/{m['match_id']}.json") or []
    home = m["home_team"]["home_team_name"]; away = m["away_team"]["away_team_name"]
    agg = {home: dict(xg=0.0, xg_np=0.0, xg_sp=0.0, shots=0, sot=0, pens=0), away: dict(xg=0.0, xg_np=0.0, xg_sp=0.0, shots=0, sot=0, pens=0)}
    for e in ev:
        if (e.get("type") or {}).get("name") != "Shot": continue
        if (e.get("period") or 0) > 4: continue                       # tanda de penales
        t = e["team"]["name"]; s = e.get("shot") or {}
        x = float(s.get("statsbomb_xg") or 0); a = agg.setdefault(t, dict(xg=0.0, xg_np=0.0, xg_sp=0.0, shots=0, sot=0, pens=0))
        typ = (s.get("type") or {}).get("name"); out = (s.get("outcome") or {}).get("name")
        a["xg"] += x; a["shots"] += 1
        if typ == "Penalty": a["pens"] += 1
        else: a["xg_np"] += x
        if (e.get("play_pattern") or {}).get("name") in ("From Corner", "From Free Kick", "From Throw In") or typ == "Free Kick": a["xg_sp"] += x
        if out in ("Goal", "Saved", "Saved To Post"): a["sot"] += 1
    h, a = agg[home], agg[away]
    return dict(comp=COMPS[m["competition"]["competition_id"]], date=m["match_date"], home=home, away=away, hg=m["home_score"], ag=m["away_score"],
                **{f"h_{k}": round(v, 4) for k, v in h.items()}, **{f"a_{k}": round(v, 4) for k, v in a.items()})


if __name__ == "__main__":
    ms = []
    for cid in COMPS:
        ms += get(f"{BASE}/matches/{cid}/{SEASON}.json") or []
    print("partidos:", len(ms), file=sys.stderr)
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with ThreadPoolExecutor(8) as ex:
        rows = list(ex.map(summarize, ms))
    with open(OUT, "w", newline="") as f:
        w = csv.DictWriter(f, list(rows[0].keys())); w.writeheader(); w.writerows(rows)
    print("filas:", len(rows), file=sys.stderr)
