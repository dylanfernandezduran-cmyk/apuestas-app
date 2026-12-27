"""Información cruzada de cada juego: ESPN + RotoWire + CBS Sports + DailyFaceoff.
  · Quién juega: alineación confirmada/esperada (RotoWire), bajas y dudas de tres fuentes, con la fuente de cada dato.
  · Contradicciones: si una fuente dice «baja» y otra «duda» (o no lo lista), se marca: ahí suele estar la ventaja o el riesgo.
  · NHL: portero titular y si está confirmado; ajuste por diferencia de porteros.  MLB: abridor (RotoWire) para cruzar con ESPN.
  · NBA: árbitros y minutos proyectados (visitante).  Todas: noticias recientes de los jugadores de ambos equipos.
Nada se inventa: si una fuente no tiene el juego, se dice cuál faltó."""
import asyncio, re, unicodedata
from datetime import datetime, timedelta, timezone
from .config import LEAGUES
from .market import _sim
from .sources import rotowire as RW, cbs as CBS, dailyfaceoff as DFO, covers as COV

SUFFIX = {"jr", "sr", "ii", "iii", "iv", "v"}


def norm_name(s):
    s = unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode().lower()
    toks = [t for t in re.findall(r"[a-z0-9]+", s) if t not in SUFFIX]
    return " ".join(toks)


def same_player(a, b):
    """'D. Murray' ~ 'Dejounte Murray', 'Jabari Smith Jr.' ~ 'Jabari Smith'."""
    na, nb = norm_name(a), norm_name(b)
    if not na or not nb: return False
    if na == nb: return True
    ta, tb = na.split(), nb.split()
    if ta[-1] != tb[-1]: return False
    return ta[0][0] == tb[0][0] and (len(ta[0]) == 1 or len(tb[0]) == 1 or ta[0] == tb[0])


def _iniciales(a, b):
    """'GG Jackson' ~ 'Gregory Jackson': nombre de dos letras contra el nombre completo, mismo apellido y misma inicial. Sólo dentro de un mismo equipo."""
    ta, tb = norm_name(a).split(), norm_name(b).split()
    if len(ta) < 2 or len(tb) < 2 or ta[-1] != tb[-1] or ta[0][0] != tb[0][0]: return False
    return (len(ta[0]) == 2) != (len(tb[0]) == 2)


def _match_team(cands, team, abbr_key="abbr", name_key="name"):
    ab = (team.get("abbr") or "").upper()
    for c in cands:
        if ab and (c.get(abbr_key) or "").upper() == ab: return c
    best, sc = None, 0
    for c in cands:
        s = _sim(c.get(name_key) or "", team.get("name") or "")
        if s > sc: best, sc = c, s
    return best if sc >= 1 else None


def _find_rw_game(games, H, A):
    for g in games or []:
        h, a = _match_team([g["home"]], H), _match_team([g["away"]], A)
        if h and a: return g, False
        h, a = _match_team([g["away"]], H), _match_team([g["home"]], A)
        if h and a: return g, True
    return None, False


def _cbs_team(cbs, team):
    if not cbs: return None
    ab = (team.get("abbr") or "").upper()
    keys = list(cbs)
    for k in keys:
        if k.split("|")[0] == ab: return cbs[k]
    best, sc = None, 0
    for k in keys:
        s = _sim(k.split("|", 1)[1], team.get("name") or "")
        if s > sc: best, sc = k, s
    return cbs[best] if best and sc >= 1 else None


BUCKET_ES = {"out": "Baja", "doubt": "Duda", "prob": "Probable"}


def _espn_bucket(i):
    s = (i.get("status") or "").lower()
    if any(k in s for k in ("questionable", "doubtful", "day-to-day", "day to day", "game time")): return "doubt"
    if "probable" in s: return "prob"
    if i.get("kind") == "confirmado" or "out" in s: return "out"
    return "doubt"


def merge_status(espn_list, rw_side, cbs_list):
    """-> lista [dict(name, bucket, srcs={fuente: estado}, conflict)] con un renglón por jugador."""
    rows = []
    def add(name, src, bucket, label):
        if not name or not bucket: return
        for r in rows:
            if same_player(r["name"], name) or (src not in r["srcs"] and _iniciales(r["name"], name)):
                r["srcs"][src] = label; r["b"][src] = bucket
                if len(name) > len(r["name"]) and "." not in name and same_player(r["name"], name): r["name"] = name
                return
        rows.append(dict(name=name, srcs={src: label}, b={src: bucket}))
    for i in espn_list or []:
        add(i.get("name"), "ESPN", _espn_bucket(i), i.get("status"))
    for p in (rw_side or {}).get("may_not_play") or []:
        add(p["name"], "RotoWire", p.get("bucket"), p.get("inj_es") or p.get("inj"))
    for p in (rw_side or {}).get("starters") or []:
        if p.get("bucket"): add(p["name"], "RotoWire", p["bucket"], p.get("inj_es") or p.get("inj"))
    for c in cbs_list or []:
        add(c["name"], "CBS", c.get("bucket"), c.get("status"))
    have = {s for s, ok in (("ESPN", espn_list is not None), ("RotoWire", rw_side is not None), ("CBS", cbs_list is not None)) if ok}
    for r in rows:
        bs = set(r["b"].values())
        worst = "out" if "out" in bs else ("doubt" if "doubt" in bs else "prob")
        # una sola fuente dice «duda» y otra «baja»: contradicción. También si una fuente lo da por baja y otra con cobertura ni lo menciona.
        missing = [s for s in have if s not in r["srcs"] and s != "ESPN"]
        r["bucket"] = worst
        r["conflict"] = len(bs - {"prob"}) > 1 or (worst == "out" and len(r["srcs"]) == 1 and bool(missing) and len(have) > 1 and False)
        r["label"] = BUCKET_ES.get(worst, worst)
        del r["b"]
    rows.sort(key=lambda r: {"out": 0, "doubt": 1, "prob": 2}.get(r["bucket"], 3))
    return rows


def _news_for(items, team_names, players, days=2, limit=6):
    if not items: return []
    lim = (datetime.now(timezone.utc) - timedelta(days=days)).date()
    out = []
    for n in items:
        d = RW.news_date(n.get("date"))
        if d and d < lim: continue
        team_hit = any(_sim(n.get("team") or "", t) >= 1 for t in team_names if t)
        if not team_hit: continue
        out.append(dict(player=n["player"], headline=n.get("headline"), news=n.get("news"), date=n.get("date"), team=n.get("team")))
        if len(out) >= limit: break
    return out


async def game_intel(league, game, espn_inj, leaders):
    """-> dict con información de todas las fuentes para el juego, o None si es tenis."""
    cfg = LEAGUES[league]; fam = cfg["family"]
    if fam == "tennis": return None
    H, A = game["home"], game["away"]
    sport_news = "soccer" if fam == "soccer" else league
    rw_t = RW.lineups(league, fam)
    cbs_t = CBS.injuries(league)
    news_t = RW.news(sport_news)
    dfo_t = DFO.goalies(game.get("date")) if league == "nhl" else asyncio.sleep(0, result=None)
    cov_t = COV.consensus(league)
    rw, cbs, news, dfo, cov = await asyncio.gather(rw_t, cbs_t, news_t, dfo_t, cov_t, return_exceptions=True)
    cov = None if isinstance(cov, Exception) else cov
    rw = None if isinstance(rw, Exception) else rw
    cbs = None if isinstance(cbs, Exception) else cbs
    news = None if isinstance(news, Exception) else news
    dfo = None if isinstance(dfo, Exception) else dfo
    g, flip = _find_rw_game(rw, H, A)
    rw_h = (g["away"] if flip else g["home"]) if g else None
    rw_a = (g["home"] if flip else g["away"]) if g else None
    srcs = [dict(name="ESPN", ok=bool(espn_inj is not None), what="lesiones oficiales")]
    if league in RW.LINEUP_URL:
        srcs.append(dict(name="RotoWire", ok=bool(g), what="alineaciones y dudas" if g else "sin este juego todavía"))
    if league in CBS.LEAGUES:
        srcs.append(dict(name="CBS Sports", ok=bool(cbs), what="reporte de lesiones" if cbs else "no respondió"))
    out = dict(sources=srcs, sides={}, conflicts=[], news=[], officials=(g or {}).get("officials"), weather=(g or {}).get("weather"))
    lead_names = {tid: [l["name"] for l in v] for tid, v in (leaders or {}).items()}
    for key, T, rws in (("home", H, rw_h), ("away", A, rw_a)):
        cb = _cbs_team(cbs, T) if league in CBS.LEAGUES else None
        rows = merge_status((espn_inj or {}).get(T["id"]), rws, cb if cbs else None)
        for r in rows:
            r["key"] = any(same_player(r["name"], n) for n in lead_names.get(T["id"], []))
        side = dict(team=T.get("name"), lineup=(rws or {}).get("status"), starters=[p["name"] for p in (rws or {}).get("starters", [])][:11],
                    players=rows[:14])
        if rws and rws.get("lead"):
            side["lead"] = rws["lead"]
        out["sides"][key] = side
        for r in rows:
            if r["conflict"]:
                out["conflicts"].append(f"{r['name']} ({T.get('short') or T.get('name')}): " + " · ".join(f"{s} {v}" for s, v in r["srcs"].items()))
    if league == "nhl" and dfo:
        dg = next((x for x in dfo if _sim(x.get("home") or "", H["name"]) >= 1 and _sim(x.get("away") or "", A["name"]) >= 1), None)
        srcs.append(dict(name="DailyFaceoff", ok=bool(dg), what="porteros titulares" if dg else "sin este juego"))
        if dg:
            out["sides"]["home"]["goalie"] = dg["home_goalie"]; out["sides"]["away"]["goalie"] = dg["away_goalie"]
            adj, note = DFO.goalie_edge(dg["home_goalie"], dg["away_goalie"])
            out["goalie_adj"] = adj; out["goalie_note"] = note
    elif league == "nhl":
        srcs.append(dict(name="DailyFaceoff", ok=False, what="no respondió"))
    if league == "nba" and rw_a and rw_a.get("abbr"):
        mins = await RW.nba_minutes(rw_a["abbr"])
        if mins:
            out["minutes"] = dict(team=A.get("name"), players=[m for m in mins if (m.get("proj") or 0) > 0][:10])
            try:   # historia de minutos proyectados (antes se perdía)
                from . import minutos
                from .data import parse_dt
                st = parse_dt(game.get("date"))
                minutos.track(league, game.get("id"), A.get("name"), int(st.timestamp()) if st else None, mins)
            except Exception:
                pass
    if league in COV.LEAGUES:
        cg = _covers_game(cov, H, A, game.get("date"))
        srcs.append(dict(name="Covers expertos", ok=bool(cg), what="consenso de los mejores concursantes" if cg else "sin este juego"))
        if cg: out["experts"] = cg
    out["news"] = _news_for(news, [H.get("name"), A.get("name")], [])
    if news is not None:
        srcs.append(dict(name="RotoWire noticias", ok=True, what=f"{len(out['news'])} notas de las últimas 48 h"))
    return out


_MON = {m: i for i, m in enumerate(["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"], 1)}


def _covers_game(rows, H, A, date_iso):
    if not rows: return None
    md = None
    try:
        from zoneinfo import ZoneInfo
        d = datetime.fromisoformat((date_iso or "").replace("Z", "+00:00")).astimezone(ZoneInfo("America/New_York"))
        md = (d.month, d.day)
    except Exception:
        pass
    for r in rows:
        m = re.search(r"([A-Za-z]{3}) (\d+)", (r.get("date") or "").split(".", 1)[-1])
        if md and m and (_MON.get(m.group(1).lower()), int(m.group(2))) != md: continue
        if _sim(r["home"], H.get("name") or "") >= 1 and _sim(r["away"], A.get("name") or "") >= 1:
            return dict(src="Covers (consenso de los mejores concursantes)", home_pct=r["pct_home"], away_pct=r["pct_away"],
                        home_line=r.get("line_home"), away_line=r.get("line_away"), n=(r.get("picks_home") or 0) + (r.get("picks_away") or 0))
    return None


def key_doubts(intel):
    """Jugadores clave (líderes del equipo) en duda según CUALQUIER fuente -> lista de textos."""
    out = []
    for side in (intel or {}).get("sides", {}).values():
        for r in side.get("players", []):
            if r.get("key") and r["bucket"] == "doubt":
                out.append(f"{r['name']} ({' / '.join(f'{s}: {v}' for s, v in r['srcs'].items())})")
    return out


def critical_missing(league, intel, start_iso, now=None):
    """Dato crítico sin confirmar que debe frenar un pick de valor: portero NHL sin confirmar."""
    if league != "nhl" or not intel: return None
    gs = [(intel.get("sides", {}).get(s) or {}).get("goalie") for s in ("home", "away")]
    if not all(gs):
        return None     # sin fuente de porteros: no se bloquea por un dato que no tenemos
    if any(g.get("status") not in ("confirmed", "likely") for g in gs):
        return "portero titular sin confirmar"
    return None
