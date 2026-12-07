"""DailyFaceoff: porteros titulares NHL del día con su estado (Confirmed / Likely / Unconfirmed), récord, % de atajadas y la fuente de la noticia."""
import json, re
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
from . import fetch_parsed

URL = "https://www.dailyfaceoff.com/starting-goalies/{d}"
ET = ZoneInfo("America/New_York")


def _f(x):
    try: return float(x)
    except Exception: return None


def _goalie(g, side):
    nm = g.get(f"{side}GoalieName")
    if not nm:
        return None
    w, l, ot = (g.get(f"{side}GoalieWins") or 0), (g.get(f"{side}GoalieLosses") or 0), (g.get(f"{side}GoalieOvertimeLosses") or 0)
    status = (g.get(f"{side}NewsStrengthName") or "").strip() or "Unconfirmed"
    return dict(name=nm, status=status.lower(), sv=_f(g.get(f"{side}GoalieSavePercentage")), gaa=_f(g.get(f"{side}GoalieGoalsAgainstAvg")),
                gp=int(w) + int(l) + int(ot), record=f"{w}-{l}-{ot}", src=g.get(f"{side}NewsSourceName"),
                note=(g.get(f"{side}NewsDetails") or None))


def parse(text):
    m = re.search(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', text, re.S)
    if not m:
        return None
    try:
        data = json.loads(m.group(1))["props"]["pageProps"]["data"]
    except Exception:
        return None
    out = []
    for g in data or []:
        out.append(dict(home=g.get("homeTeamName"), home_abbr=g.get("homeTeamAbbreviation"), away=g.get("awayTeamName"), away_abbr=g.get("awayTeamAbbreviation"),
                        time=g.get("dateGmt") or g.get("date"), home_goalie=_goalie(g, "home"), away_goalie=_goalie(g, "away")))
    return out


async def goalies(date_iso=None):
    """Porteros para la fecha (ET) del juego. date_iso: fecha/hora ISO del juego; por defecto hoy."""
    try:
        d = datetime.fromisoformat(date_iso.replace("Z", "+00:00")).astimezone(ET).date() if date_iso else datetime.now(ET).date()
    except Exception:
        d = datetime.now(ET).date()
    return await fetch_parsed(URL.format(d=d.isoformat()), parse, ttl=420)


LEAGUE_SV = 0.900     # % de atajadas de referencia de la liga
SHOTS = 28.5          # tiros recibidos por partido (promedio NHL)


def goalie_edge(gh, ga):
    """Ajuste de margen (goles, a favor del local) por diferencia de porteros: (sv - liga) × tiros, encogido por partidos jugados.
    Devuelve (ajuste, nota) o (0, None) si falta un portero o no está al menos «likely»."""
    if not gh or not ga or gh.get("sv") is None or ga.get("sv") is None:
        return 0.0, None
    if gh.get("status") not in ("confirmed", "likely") or ga.get("status") not in ("confirmed", "likely"):
        return 0.0, None
    def val(g):
        w = g["gp"] / (g["gp"] + 15.0)
        return (g["sv"] - LEAGUE_SV) * SHOTS * w
    adj = round(max(-0.6, min(0.6, val(gh) - val(ga))), 3)
    return adj, f"Porteros: {gh['name']} ({gh['sv']:.3f}) vs {ga['name']} ({ga['sv']:.3f}) → {adj:+.2f} goles al local"
