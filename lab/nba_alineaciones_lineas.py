"""Laboratorio NRNM · Lineup Impact Engine · líneas de mercado previas al partido.

Uso: python lab/nba_alineaciones_lineas.py CARPETA history.db [bajar]
  bajar → CARPETA/dk/open.parquet: línea y precios de APERTURA de DraftKings (vía ESPN) de cada partido 2026-27.
  siempre → CARPETA/dk/pin.parquet: última línea de Pinnacle guardada por la app antes del inicio.
"""
import json, os, re, sqlite3, sys, time, urllib.request
from concurrent.futures import ThreadPoolExecutor
import pandas as pd

D, DB = sys.argv[1], sys.argv[2]
U = "https://sports.core.api.espn.com/v2/sports/basketball/leagues/nba/events/{0}/competitions/{0}/odds/100/propBets?limit=1000"
K = {"Total Points": "pts", "Total Rebounds": "reb", "Total Assists": "ast", "Total 3-Point Field Goals": "fg3", "Total Steals": "stl",
     "Total Blocks": "blk", "Total Points, Rebounds, and Assists": "pra", "Total Turnovers": "tov"}


def baja(e):
    for i in range(3):
        try:
            with urllib.request.urlopen(urllib.request.Request(U.format(e), headers={"User-Agent": "nrnm-lab"}), timeout=25) as r: return e, json.loads(r.read())
        except Exception: time.sleep(1 + i)
    return e, None


def dk():
    b = pd.read_parquet(f"{D}/box_2027.parquet", columns=["game_id", "season_type"]); ev = sorted(b[b.season_type == 2].game_id.unique().tolist()); filas = []
    with ThreadPoolExecutor(8) as ex:
        for e, r in ex.map(baja, ev):
            pr = {}
            for i in (r or {}).get("items", []):
                k = K.get(i["type"]["name"]); a = re.search(r"athletes/(\d+)", (i.get("athlete") or {}).get("$ref", "")); o = i.get("odds") or {}
                if k and a: pr.setdefault((int(a[1]), k), []).append(((o.get("total") or {}).get("open"), (o.get("american") or {}).get("open")))
            filas += [(e, a, k, v[0][0], v[0][1], v[1][1]) for (a, k), v in pr.items() if len(v) == 2 and v[0][0] == v[1][0]]
    pd.DataFrame(filas, columns=["eid", "pid", "key", "ol", "oo", "ou"]).to_parquet(f"{D}/dk/open.parquet")


def pin():
    c = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
    q = pd.read_sql("select eid,aid pid,key,side,line,price,ts from prop_odds where league='nba' and src='pinnacle' order by ts", c)
    b = pd.read_parquet(f"{D}/box_2027.parquet", columns=["game_id", "game_date_time"]).drop_duplicates("game_id")
    ini = {str(g): pd.Timestamp(t).timestamp() for g, t in zip(b.game_id, b.game_date_time)}
    q = q[[t < ini.get(e, 0) for t, e in zip(q.ts, q.eid)]]
    u = q.groupby(["eid", "pid", "key", "side"]).last().reset_index().pivot_table(index=["eid", "pid", "key"], columns="side", values=["line", "price"])
    u.columns = ["_".join(x) for x in u.columns]; u = u.dropna().reset_index(); u = u[u.line_over == u.line_under]
    u = u.rename(columns={"line_over": "ol", "price_over": "oo", "price_under": "ou"})[["eid", "pid", "key", "ol", "oo", "ou"]]; u.eid = u.eid.astype(int); u.pid = u.pid.astype(int)
    u.to_parquet(f"{D}/dk/pin.parquet"); print("pinnacle", len(u), u.eid.nunique())


if __name__ == "__main__":
    if "bajar" in sys.argv: dk()
    pin()
