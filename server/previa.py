"""Previa del juego, con datos de ESPN (summary) y nada inventado:
estadio (techado/abierto, pasto natural/artificial), clima, cómo llega cada equipo (últimos 5 con rival y marcador, racha),
historial entre ellos (serie de la temporada), promedios de cada equipo, estilo (NFL: por tierra o por aire) y duelos clave
(líderes de cada equipo y el choque ofensiva-vs-defensa más desigual). Si ESPN no trae un dato, ese bloque no aparece."""

F_TO_C = lambda f: round((float(f) - 32) * 5 / 9)
MPH_TO_KMH = lambda m: round(float(m) * 1.609)

# estadística de ESPN -> (etiqueta, decimales, «más es mejor»)
STATS = {
    "football": [("totalPointsPerGame", "Puntos por juego", True), ("totalPointsPerGameAllowed", "Puntos permitidos", False),
                 ("yardsPerGame", "Yardas por juego", True), ("passingYardsPerGame", "Yardas por aire", True),
                 ("rushingYardsPerGame", "Yardas por tierra", True), ("yardsPerGameAllowed", "Yardas permitidas", False)],
    "basketball": [("avgPoints", "Puntos por juego", True), ("avgPointsAgainst", "Puntos permitidos", False),
                   ("fieldGoalPct", "% de tiro de campo", True), ("threePointFieldGoalPct", "% de triples", True),
                   ("avgRebounds", "Rebotes", True), ("avgAssists", "Asistencias", True), ("avgTotalTurnovers", "Pérdidas", False)],
    "hockey": [("avgGoals", "Goles por juego", True), ("avgGoalsAgainst", "Goles permitidos", False), ("avgShots", "Tiros por juego", True),
               ("avgShotsAgainst", "Tiros permitidos", False), ("powerPlayPct", "% power play", True), ("penaltyKillPct", "% penalty kill", True)],
    "soccer": [("totalGoals", "Goles a favor (temporada)", True), ("goalsConceded", "Goles en contra (temporada)", False),
               ("goalDifference", "Diferencia de goles", True)],
    "baseball": [("runs", "Carreras", True), ("avg", "Promedio de bateo", True), ("ERA", "ERA", False)],
}
# (ofensiva propia, defensa del rival, cómo se describe)
CLASH = {
    "football": [("rushingYardsPerGame", "rushingYardsPerGameAllowed", "su ataque por tierra"), ("passingYardsPerGame", "passingYardsPerGameAllowed", "su ataque por aire"),
                 ("totalPointsPerGame", "totalPointsPerGameAllowed", "su ofensiva")],
    "basketball": [("avgPoints", "avgPointsAgainst", "su ofensiva")],
    "hockey": [("avgGoals", "avgGoalsAgainst", "su ofensiva"), ("avgShots", "avgShotsAgainst", "sus tiros")],
}
LEADER_ES = {"passingYards": "Pases", "rushingYards": "Carrera", "receivingYards": "Recepción", "sacks": "Capturas", "pointsPerGame": "Puntos",
             "reboundsPerGame": "Rebotes", "assistsPerGame": "Asistencias", "goals": "Goles", "points": "Puntos", "assists": "Asistencias"}
LEADER_KEYS = {"football": ["passingYards", "rushingYards", "receivingYards"], "basketball": ["pointsPerGame", "reboundsPerGame", "assistsPerGame"],
               "hockey": ["points", "goals"], "soccer": ["goals", "assists"], "baseball": []}


def _num(v):
    try: return float(str(v).replace(",", "").replace("%", ""))
    except Exception: return None


def _abbr(t):
    return (t or {}).get("abbreviation") or (t or {}).get("shortDisplayName") or (t or {}).get("displayName")


def venue(summ, fam):
    gi = (summ or {}).get("gameInfo") or {}
    v = gi.get("venue") or {}
    if not v.get("fullName"): return None
    w = gi.get("weather") or {}
    out = dict(name=v.get("fullName"), city=", ".join(x for x in ((v.get("address") or {}).get("city"), (v.get("address") or {}).get("state")) if x))
    if v.get("grass") is not None and fam in ("football", "baseball", "soccer"):
        out["surface"] = "Pasto natural" if v["grass"] else "Pasto artificial"
    if v.get("indoor") is not None:
        out["roof"] = "Techado" if v["indoor"] else "Al aire libre"
    elif fam in ("basketball", "hockey"):
        out["roof"] = "Techado (arena)"
    elif fam == "football":
        out["roof"] = "Al aire libre" if w else "Techado o domo (sin clima)"
    elif fam == "soccer":
        out["roof"] = "Al aire libre"
    if w.get("temperature") is not None:
        wx = dict(temp_c=F_TO_C(w["temperature"]))
        if w.get("gust") is not None: wx["wind_kmh"] = MPH_TO_KMH(w["gust"])
        if w.get("precipitation") is not None: wx["rain_pct"] = int(w["precipitation"])
        notes = []
        if wx.get("wind_kmh", 0) >= 30: notes.append("viento fuerte: suele bajar los pases largos y las patadas")
        if wx.get("rain_pct", 0) >= 50: notes.append("probable lluvia: más juego por tierra y más balones sueltos")
        if wx["temp_c"] <= 0: notes.append("frío extremo")
        if notes: wx["note"] = "; ".join(notes)
        out["weather"] = wx
    return out


def form(summ, H, A):
    """Últimos 5 de cada equipo: [dict(res, score, opp, where, date)] + resumen 'W-L' y racha."""
    out = {}
    ids = {str(H.get("id")): "home", str(A.get("id")): "away"}
    for t in (summ or {}).get("lastFiveGames") or []:
        side = ids.get(str((t.get("team") or {}).get("id")))
        if not side: continue
        ev = []
        evs = sorted(t.get("events") or [], key=lambda e: e.get("gameDate") or "", reverse=True)[:5]     # más reciente primero
        for e in evs:
            ev.append(dict(res=e.get("gameResult"), score=e.get("score"), opp=_abbr(e.get("opponent")), where="vs" if e.get("atVs") == "vs" else "@",
                           date=(e.get("gameDate") or "")[:10]))
        if not ev: continue
        w = sum(1 for e in ev if e["res"] == "W"); l = sum(1 for e in ev if e["res"] == "L"); d = sum(1 for e in ev if e["res"] == "D")
        streak, k = 0, ev[0]["res"]
        for e in ev:
            if e["res"] == k: streak += 1
            else: break
        rec = f"{w}G {d}E {l}P" if any(e["res"] == "D" for e in ev) or d else f"{w}-{l}"
        out[side] = dict(games=ev, record=rec, streak=f"{ {'W': 'Ganó', 'L': 'Perdió', 'D': 'Empató'}.get(k, '')} {streak} seguido{'s' if streak > 1 else ''}".strip())
    return out


def h2h(summ, H):
    """Juegos ya jugados entre ellos esta temporada (serie) -> lista con fecha, marcador y ganador."""
    out = []
    for s in (summ or {}).get("seasonseries") or []:
        for e in s.get("events") or []:
            if (e.get("statusType") or {}).get("state") != "post" and e.get("status") != "post": continue
            comp = e.get("competitors") or []
            sc = {str(c.get("id") or (c.get("team") or {}).get("id")): c for c in comp}
            if len(sc) < 2: continue
            parts = [f"{_abbr(c.get('team'))} {c.get('score')}" for c in comp]
            win = next((_abbr(c.get("team")) for c in comp if c.get("winner")), None)
            out.append(dict(date=(e.get("date") or "")[:10], score=" – ".join(parts), winner=win))
        if out:
            out.sort(key=lambda g: g["date"], reverse=True)
            yrs = {g["date"][:4] for g in out}
            season = len(yrs) <= 2 and min(yrs) >= str(int(max(yrs)) - 1)
            return dict(title="Serie de la temporada" if season else "Últimos enfrentamientos",
                        summary=(s.get("seriesScore") or None) if season else None, games=out[:5])
    for t in (summ or {}).get("headToHeadGames") or []:
        for e in (t.get("events") or [])[:5]:
            out.append(dict(date=(e.get("gameDate") or "")[:10], score=e.get("score"), winner=None))
        if out: return dict(title="Últimos enfrentamientos", summary=None, games=out)
    return None


def team_stats(summ, H, A, fam):
    raw = {}
    ids = {str(H.get("id")): "home", str(A.get("id")): "away"}
    for t in ((summ or {}).get("boxscore") or {}).get("teams") or []:
        side = ids.get(str((t.get("team") or {}).get("id")))
        if side: raw[side] = {s.get("name"): s.get("displayValue") for s in t.get("statistics") or []}
    if len(raw) < 2: return None, raw
    rows = []
    for k, lab, more in STATS.get(fam, []):
        h, a = raw["home"].get(k), raw["away"].get(k)
        if h is None or a is None: continue
        hn, an = _num(h), _num(a)
        better = None
        if hn is not None and an is not None and hn != an:
            better = "home" if (hn > an) == more else "away"
        rows.append(dict(label=lab, home=h, away=a, better=better))
    return (rows or None), raw


def style(raw, fam):
    """NFL: % de yardas por tierra -> 'Juega por tierra' / 'Juega por aire' / 'Balanceado'."""
    if fam != "football": return None
    out = {}
    for side, st in raw.items():
        r, p = _num(st.get("rushingYardsPerGame")), _num(st.get("passingYardsPerGame"))
        if r is None or p is None or r + p == 0: continue
        sh = r / (r + p)
        out[side] = dict(run_pct=round(sh * 100), label="Juega por tierra" if sh >= 0.38 else "Juega por aire" if sh <= 0.30 else "Balanceado")
    return out or None


def clashes(raw, fam, H, A):
    """El choque ofensiva-vs-defensa más desigual (comparado con lo que permite el rival)."""
    out = []
    names = {"home": H.get("short") or H.get("name"), "away": A.get("short") or A.get("name")}
    for side, opp in (("home", "away"), ("away", "home")):
        for off, dfn, txt in CLASH.get(fam, []):
            o, d = _num((raw.get(side) or {}).get(off)), _num((raw.get(opp) or {}).get(dfn))
            if o is None or d is None or d == 0: continue
            out.append(dict(side=side, edge=round((o / d - 1) * 100), text=f"{txt} ({o:g} por juego) contra una defensa que permite {d:g}", team=names[side]))
    best = {}
    for c in sorted(out, key=lambda x: -abs(x["edge"])):
        best.setdefault(c["side"], c)          # un duelo por equipo: el más desigual
    return sorted(best.values(), key=lambda x: -abs(x["edge"])) or None


def leaders(summ, H, A, fam):
    ids = {str(H.get("id")): "home", str(A.get("id")): "away"}
    per = {}
    for t in (summ or {}).get("leaders") or []:
        side = ids.get(str((t.get("team") or {}).get("id")))
        if not side: continue
        for cat in t.get("leaders") or []:
            top = (cat.get("leaders") or [None])[0]
            if top and cat.get("name") in LEADER_KEYS.get(fam, []):
                per.setdefault(cat["name"], {})[side] = dict(name=(top.get("athlete") or {}).get("displayName"), value=top.get("displayValue"))
    out = []
    for k in LEADER_KEYS.get(fam, []):
        if k in per and len(per[k]) == 2:
            out.append(dict(cat=LEADER_ES.get(k, k), home=per[k]["home"], away=per[k]["away"]))
    return out or None


def build(summ, game, fam):
    if not summ or fam == "tennis": return None
    H, A = game["home"], game["away"]
    rows, raw = team_stats(summ, H, A, fam)
    out = dict(venue=venue(summ, fam), form=form(summ, H, A) or None, h2h=h2h(summ, H), stats=rows,
               style=style(raw, fam), clashes=clashes(raw, fam, H, A) if len(raw) == 2 else None, leaders=leaders(summ, H, A, fam))
    return out if any(v for v in out.values()) else None
