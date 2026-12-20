"""Rachas y posiciones por equipo, sólo con datos reales:
- NFL: récord, contra el hándicap (ATS), Over/Under, como local/visitante y como favorito/no favorito, y últimos 5, de la temporada
  actual (nflverse games.csv con la línea de cierre).
- Fútbol (5 ligas): tabla de posiciones, local/visitante, Over/Under 2.5 y últimos 5, de la temporada actual (football-data.co.uk).
- NBA / NHL: tabla de ESPN (récord, local, visitante, últimos 10, racha).
Las rachas ATS/OU NO predicen por sí solas (en el motor de sistemas no se sostienen): se muestran como contexto, y se dice.
"""
from __future__ import annotations

import time

ESPN_STAND = {"nba": "https://site.api.espn.com/apis/v2/sports/basketball/nba/standings",
              "nhl": "https://site.api.espn.com/apis/v2/sports/hockey/nhl/standings"}
NFL_ABBR = {"WSH": "WAS", "LAR": "LA", "JAC": "JAX"}


def _rec(w, l, p=0):
    return f"{w}-{l}" + (f"-{p}" if p else "")


def nfl_table(G, season=None):
    """{abbr: dict(...)} con la temporada regular actual."""
    played = [g for g in G if g["hs"] is not None]
    if not played: return {}
    season = season or max(g["season"] for g in played)
    out = {}
    for g in played:
        if g["season"] != season: continue
        res = g["hs"] - g["as_"]
        for side, team, m in (("home", g["home"], res), ("away", g["away"], -res)):
            t = out.setdefault(team, dict(w=0, l=0, t=0, ats=[0, 0, 0], ou=[0, 0, 0], home_ats=[0, 0, 0], away_ats=[0, 0, 0],
                                          fav_ats=[0, 0, 0], dog_ats=[0, 0, 0], last=[]))
            if m > 0: t["w"] += 1
            elif m < 0: t["l"] += 1
            else: t["t"] += 1
            r = None
            if g["spread"] is not None:
                line = -g["spread"] if side == "home" else g["spread"]          # puntos que recibe
                v = m + line
                r = 0 if v > 0 else 1 if v < 0 else 2
                t["ats"][r] += 1; t[f"{side}_ats"][r] += 1
                if line < 0: t["fav_ats"][r] += 1
                elif line > 0: t["dog_ats"][r] += 1
            if g["total"] is not None:
                tot = g["hs"] + g["as_"]
                t["ou"][0 if tot > g["total"] else 1 if tot < g["total"] else 2] += 1
            t["last"].append(dict(res="G" if m > 0 else "P" if m < 0 else "E", ats="✓" if r == 0 else "✕" if r == 1 else "=" if r == 2 else "·",
                                  opp=g["away"] if side == "home" else g["home"], where="vs" if side == "home" else "@",
                                  score=f"{int(g['hs'])}-{int(g['as_'])}" if side == "home" else f"{int(g['as_'])}-{int(g['hs'])}"))
    view = {}
    for k, t in out.items():
        view[k] = dict(record=_rec(t["w"], t["l"], t["t"]), ats=_rec(*t["ats"]), ou=_rec(*t["ou"]), home_ats=_rec(*t["home_ats"]),
                       away_ats=_rec(*t["away_ats"]), fav_ats=_rec(*t["fav_ats"]), dog_ats=_rec(*t["dog_ats"]),
                       ats_pct=round(100 * t["ats"][0] / max(1, t["ats"][0] + t["ats"][1])), last5=t["last"][-5:][::-1])
    return dict(season=season, teams=view)


def fd_tables(F, season):
    """{league: [filas ordenadas]} con puntos, goles, local/visitante, Over 2.5 y últimos 5."""
    tabs = {}
    for g in F:
        if g["season"] != season or g["hg"] is None: continue
        T = tabs.setdefault(g["league"], {})
        for side, team, gf, ga in (("h", g["home"], g["hg"], g["ag"]), ("a", g["away"], g["ag"], g["hg"])):
            t = T.setdefault(team, dict(team=team, pj=0, w=0, d=0, l=0, gf=0, ga=0, pts=0, hw=0, hd=0, hl=0, aw=0, ad=0, al=0, o25=0, form=[]))
            r = "W" if gf > ga else "L" if gf < ga else "D"
            t["pj"] += 1; t["gf"] += int(gf); t["ga"] += int(ga)
            t[{"W": "w", "D": "d", "L": "l"}[r]] += 1; t["pts"] += {"W": 3, "D": 1, "L": 0}[r]
            t[side + {"W": "w", "D": "d", "L": "l"}[r]] += 1
            if g["hg"] + g["ag"] > 2.5: t["o25"] += 1
            t["form"].append({"W": "G", "D": "E", "L": "P"}[r])
    out = {}
    for lg, T in tabs.items():
        rows = sorted(T.values(), key=lambda t: (-t["pts"], -(t["gf"] - t["ga"]), -t["gf"]))
        out[lg] = [dict(pos=i + 1, team=t["team"], pj=t["pj"], rec=f"{t['w']}-{t['d']}-{t['l']}", gf=t["gf"], ga=t["ga"], dg=t["gf"] - t["ga"],
                        pts=t["pts"], home=f"{t['hw']}-{t['hd']}-{t['hl']}", away=f"{t['aw']}-{t['ad']}-{t['al']}",
                        o25=round(100 * t["o25"] / max(1, t["pj"])), form="".join(t["form"][-5:]))
                   for i, t in enumerate(rows)]
    return out


def parse_espn_standings(js):
    """ESPN standings -> [dict(group, team, abbr, id, w, l, pct, gb, home, road, l10, streak)]. Lee sólo lo que trae."""
    out = []
    def walk(node, group=None):
        if not isinstance(node, dict): return
        g = node.get("name") or group
        for e in ((node.get("standings") or {}).get("entries") or []):
            tm = e.get("team") or {}
            st = {}
            for s in e.get("stats") or []:
                v = s.get("displayValue") or s.get("summary")
                if s.get("name"): st[str(s["name"]).lower()] = v
                if s.get("type"): st[str(s["type"]).lower()] = v
            out.append(dict(group=g, team=tm.get("displayName"), abbr=tm.get("abbreviation"), id=str(tm.get("id") or ""),
                            w=st.get("wins"), l=st.get("losses"), otl=st.get("otlosses") or st.get("overtimelosses"),
                            pct=st.get("winpercent"), gb=st.get("gamesbehind"), pts=st.get("points"),
                            home=st.get("home"), road=st.get("road") or st.get("away"), l10=st.get("lasttengames") or st.get("last ten games"),
                            streak=st.get("streak")))
        for ch in node.get("children") or []: walk(ch, g)
    walk(js or {})
    return out


async def panel(now=None):
    from . import sistemas as SY
    G, F = await SY.load_all()
    res = dict(updated=int(now or time.time()), nfl=nfl_table(G) if G else {}, futbol={}, standings={})
    cur = SY.FD_SEASONS[-1]
    seasons = {g["season"] for g in F}
    if cur not in seasons and seasons: cur = max(seasons)
    res["futbol"] = dict(season=cur, tables=fd_tables(F, cur))
    try:
        from .cache import get_json
        for lg, url in ESPN_STAND.items():
            js = await get_json(url, ttl=3 * 3600)
            rows = parse_espn_standings(js)
            if rows: res["standings"][lg] = rows
    except Exception:
        pass
    res["note"] = ("Rachas contra el hándicap y de Over/Under: contexto, no predicción. En el motor de sistemas ninguna racha "
                   "de este tipo se sostiene contra el precio de cierre.")
    return res
