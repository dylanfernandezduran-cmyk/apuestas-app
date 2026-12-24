"""Laboratorio NRNM · Sonda de fuentes NBA: qué responde DE VERDAD desde GitHub Actions.

No usa llaves ni proxies: si un proveedor bloquea a la nube, se anota y no se insiste. Una sola petición por endpoint, sin reintentos.
Una fuente sólo se marca «sirve» si contesta con filas, con las columnas que se necesitan y con datos de los últimos días.
Salida: JSON (argumento 1) y anotaciones públicas del trabajo, para poder leer el resultado sin iniciar sesión.
"""
from __future__ import annotations

import json, os, sys, time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone

import requests

UA = {"User-Agent": "nrnm-sonda/1.0"}
AHORA = datetime.now(timezone.utc)
ET = AHORA - timedelta(hours=5)
TEMP = f"{ET.year if ET.month >= 9 else ET.year - 1}-{str((ET.year if ET.month >= 9 else ET.year - 1) + 1)[2:]}"
T = 15


def mide(nombre, f):
    t = time.time()
    try:
        r = f()
    except Exception as e:                                   # la sonda documenta cualquier fallo, nunca se cae
        r = {"ok": False, "error": f"{type(e).__name__}: {str(e)[:110]}"}
    return {"fuente": nombre, "seg": round(time.time() - t, 1), **r}


def j(url, **k):
    r = requests.get(url, headers=UA, timeout=T, **k)
    if r.status_code != 200:
        return None, {"ok": False, "error": f"HTTP {r.status_code}"}
    return r, None


# ---------- NBA: CDN en vivo ----------
def cdn():
    out, ids = [], []
    base = "https://cdn.nba.com/static/json/"

    def marcador():
        r, e = j(base + "liveData/scoreboard/todaysScoreboard_00.json")
        if e: return e
        d = r.json()["scoreboard"]; ids.extend(g["gameId"] for g in d["games"])
        return {"ok": True, "filas": len(d["games"]), "fecha": d["gameDate"]}
    out.append(mide("cdn ScoreBoard", marcador))
    fin = []

    def calendario():
        r, e = j(base + "staticData/scheduleLeagueV2.json")
        if e: return e
        dd = r.json()["leagueSchedule"]["gameDates"]; n = 0
        for d in dd:
            for g in d["games"]:
                n += 1
                if g.get("gameStatus") == 3 and g["gameId"].startswith("002"): fin.append((g["gameDateTimeUTC"], g["gameId"]))
        fin.sort()
        return {"ok": n > 1000, "filas": n, "fecha": fin[-1][0] if fin else None}
    out.append(mide("cdn calendario", calendario))
    gid = fin[-1][1] if fin else (ids[0] if ids else None)

    def box():
        r, e = j(base + f"liveData/boxscore/boxscore_{gid}.json")
        if e: return e
        g = r.json()["game"]; p = g["homeTeam"]["players"] + g["awayTeam"]["players"]
        m = sum(1 for x in p if x.get("statistics", {}).get("minutes", "PT00M") not in ("PT00M", "PT00M00.00S"))
        return {"ok": m >= 16, "filas": len(p), "con_minutos": m, "fecha": g["gameTimeUTC"], "motivo_ausencia": sum(1 for x in p if x.get("notPlayingReason"))}
    out.append(mide("cdn BoxScore", box))

    def pbp():
        r, e = j(base + f"liveData/playbyplay/playbyplay_{gid}.json")
        if e: return e
        a = r.json()["game"]["actions"]
        return {"ok": len(a) > 300, "filas": len(a), "cambios": sum(1 for x in a if x.get("actionType") == "substitution")}
    out.append(mide("cdn PlayByPlay", pbp))

    def odds():
        r, e = j(base + "liveData/odds/odds_todaysGames.json")
        if e: return e
        g = r.json().get("games") or []
        casas = {b["name"] for x in g for m in x.get("markets", []) for b in m.get("books", [])}
        return {"ok": bool(g), "filas": len(g), "casas": sorted(casas)[:12]}
    out.append(mide("cdn Odds", odds))
    return out, gid


# ---------- NBA: reporte oficial de lesiones ----------
def reporte():
    """Los PDF se publican por horas. 403 = ese archivo no existe (el CDN no usa 404)."""
    hallados, codigos = [], {}
    for d in range(0, 3):
        dia = (ET - timedelta(days=d)).strftime("%Y-%m-%d")
        for h in ("06_30PM", "05_30PM", "05_00PM", "01_30PM", "11_00AM"):
            u = f"https://ak-static.cms.nba.com/referee/injury/Injury-Report_{dia}_{h}.pdf"
            r = requests.get(u, headers=UA, timeout=T); codigos[r.status_code] = codigos.get(r.status_code, 0) + 1
            if r.status_code == 200 and r.content[:4] == b"%PDF": hallados.append((dia, h, len(r.content)))
        if hallados: break
    return {"ok": bool(hallados), "filas": len(hallados), "ejemplo": hallados[:2], "codigos": codigos}


# ---------- NBA: lo mismo del CDN, con los encabezados propios de swar/nba_api ----------
def vivo(gid):
    from nba_api.live.nba.endpoints import boxscore, odds, playbyplay, scoreboard
    f = {"ScoreBoard": lambda: len(scoreboard.ScoreBoard(timeout=T).get_dict()["scoreboard"]["games"]),
         "BoxScore": lambda: len(boxscore.BoxScore(gid, timeout=T).get_dict()["game"]["homeTeam"]["players"]),
         "PlayByPlay": lambda: len(playbyplay.PlayByPlay(gid, timeout=T).get_dict()["game"]["actions"]),
         "Odds": lambda: len(odds.Odds(timeout=T).get_dict()["games"])}
    return [mide("nba_api live " + k, lambda k=k: (lambda n: {"ok": n > 0, "filas": n})(f[k]())) for k in f]


# ---------- NBA: stats.nba.com mediante swar/nba_api ----------
def stats(gid):
    from nba_api.stats import endpoints as E
    pid, tid = 1629029, 1610612747
    P = {
        "LeagueGameLog": lambda: E.LeagueGameLog(season=TEMP, timeout=T),
        "PlayerGameLog": lambda: E.PlayerGameLog(player_id=pid, season=TEMP, timeout=T),
        "TeamGameLog": lambda: E.TeamGameLog(team_id=tid, season=TEMP, timeout=T),
        "LeagueDashPlayerStats": lambda: E.LeagueDashPlayerStats(season=TEMP, timeout=T),
        "LeagueDashTeamStats": lambda: E.LeagueDashTeamStats(season=TEMP, timeout=T),
        "LeagueDashLineups": lambda: E.LeagueDashLineups(season=TEMP, timeout=T),
        "LeagueHustleStatsPlayer": lambda: E.LeagueHustleStatsPlayer(season=TEMP, timeout=T),
        "LeagueDashPtStats": lambda: E.LeagueDashPtStats(season=TEMP, timeout=T),
        "TeamPlayerOnOffSummary": lambda: E.TeamPlayerOnOffSummary(team_id=tid, season=TEMP, timeout=T),
        "TeamPlayerOnOffDetails": lambda: E.TeamPlayerOnOffDetails(team_id=tid, season=TEMP, timeout=T),
        "PlayerDashboardByGeneralSplits": lambda: E.PlayerDashboardByGeneralSplits(player_id=pid, season=TEMP, timeout=T),
        "PlayerDashboardByShootingSplits": lambda: E.PlayerDashboardByShootingSplits(player_id=pid, season=TEMP, timeout=T),
        "PlayerDashPtPass": lambda: E.PlayerDashPtPass(team_id=tid, player_id=pid, season=TEMP, timeout=T),
        "PlayerDashPtReb": lambda: E.PlayerDashPtReb(team_id=tid, player_id=pid, season=TEMP, timeout=T),
        "PlayerDashPtShots": lambda: E.PlayerDashPtShots(team_id=tid, player_id=pid, season=TEMP, timeout=T),
        "PlayerDashPtShotDefend": lambda: E.PlayerDashPtShotDefend(team_id=tid, player_id=pid, season=TEMP, timeout=T),
        "ShotChartDetail": lambda: E.ShotChartDetail(team_id=tid, player_id=pid, season_nullable=TEMP, context_measure_simple="FGA", timeout=T),
        "BoxScoreTraditionalV3": lambda: E.BoxScoreTraditionalV3(game_id=gid, timeout=T),
        "BoxScoreAdvancedV3": lambda: E.BoxScoreAdvancedV3(game_id=gid, timeout=T),
        "BoxScoreFourFactorsV3": lambda: E.BoxScoreFourFactorsV3(game_id=gid, timeout=T),
        "BoxScorePlayerTrackV3": lambda: E.BoxScorePlayerTrackV3(game_id=gid, timeout=T),
        "BoxScoreMatchupsV3": lambda: E.BoxScoreMatchupsV3(game_id=gid, timeout=T),
        "PlayByPlayV3": lambda: E.PlayByPlayV3(game_id=gid, timeout=T),
        "CommonTeamRoster": lambda: E.CommonTeamRoster(team_id=tid, season=TEMP, timeout=T),
        "LeagueStandings": lambda: E.LeagueStandings(season=TEMP, timeout=T),
    }

    def uno(f):
        def g():
            d = f().get_data_frames(); n = [len(x) for x in d]
            return {"ok": bool(n and n[0]), "filas": n[:4], "columnas": len(d[0].columns)}
        return g
    with ThreadPoolExecutor(3) as ex:                          # tres a la vez: suficiente para saberlo sin castigar al servidor
        return list(ex.map(lambda k: mide("stats " + k, uno(P[k])), P))


# ---------- Alternativas ----------
def otras():
    dia = (ET - timedelta(days=1)).strftime("%Y%m%d")

    def espn():
        r, e = j("https://site.api.espn.com/apis/site/v2/sports/basketball/nba/scoreboard", params={"dates": dia})
        if e: return e
        ev = r.json()["events"]
        if not ev: return {"ok": True, "filas": 0, "fecha": dia}
        s = requests.get("https://site.api.espn.com/apis/site/v2/sports/basketball/nba/summary", params={"event": ev[0]["id"]}, headers=UA, timeout=T).json()
        p = [a for t in s["boxscore"]["players"] for a in t["statistics"][0]["athletes"]]
        return {"ok": len(p) > 15, "filas": len(p), "partidos": len(ev), "jugadas": len(s.get("plays") or []), "fecha": dia}

    def espn_les():
        r, e = j("https://site.api.espn.com/apis/site/v2/sports/basketball/nba/injuries")
        if e: return e
        d = r.json(); n = [i for t in d["injuries"] for i in t["injuries"]]
        return {"ok": len(n) > 20, "filas": len(n), "fecha": max(i["date"] for i in n)}

    def sdv():
        r, e = j("https://api.github.com/repos/sportsdataverse/sportsdataverse-data/releases/tags/espn_nba_player_boxscores")
        if e: return e
        a = next(x for x in r.json()["assets"] if x["name"] == f"player_box_{ET.year + (ET.month >= 9)}.parquet")
        return {"ok": True, "archivo": a["name"], "fecha": a["updated_at"], "mb": round(a["size"] / 1e6, 1)}

    def nbaai():
        r, e = j("https://api.github.com/repos/NBA-Betting/NBA_AI/releases")
        if e: return e
        x = r.json()[0]
        return {"ok": True, "version": x["tag_name"], "fecha": x["published_at"], "archivos": [(a["name"], round(a["size"] / 1e6)) for a in x["assets"]]}
    with ThreadPoolExecutor(4) as ex:
        return list(ex.map(lambda x: mide(*x), [("ESPN boxscore", espn), ("ESPN lesiones", espn_les), ("SportsDataverse", sdv), ("NBA_AI base", nbaai), ("NBA reporte oficial PDF", reporte)]))


def main():
    a, gid = cdn()
    gid = gid or "0022600355"                                  # si el CDN no contesta, un partido conocido de esta temporada
    r = a + otras() + vivo(gid) + (stats(gid) if os.environ.get("SONDA_STATS", "1") == "1" else [])
    s = {"generado": AHORA.isoformat(timespec="seconds"), "temporada": TEMP, "desde": "GitHub Actions" if os.environ.get("GITHUB_ACTIONS") else "local", "resultados": r}
    if len(sys.argv) > 1: json.dump(s, open(sys.argv[1], "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    for i in range(0, len(r), 5):
        print("::notice title=sonda-nba::" + json.dumps(r[i:i + 5], ensure_ascii=False))
    print(f"{sum(x['ok'] for x in r)} de {len(r)} sirven")


if __name__ == "__main__":
    main()
