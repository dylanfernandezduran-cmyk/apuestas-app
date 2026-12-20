"""Motor de sistemas (NFL y fútbol) con datos históricos REALES y precios de cierre reales.

Un «sistema» es una regla fija (ej. «local no favorito en partido divisional»). Se mide contra el precio de CIERRE:
NFL con la línea y el momio de cierre de nflverse (games.csv, 1999→hoy); fútbol con el cierre de Pinnacle de football-data.co.uk.
Ganarle al cierre es lo difícil: casi ningún sistema lo logra, y eso también se publica.

Validación honesta (las reglas se escribieron ANTES de mirar resultados, no se buscan combinaciones a ciegas):
- Se separan temporadas de entrenamiento y de prueba (NFL ≤2018 / ≥2019; fútbol 21-22..23-24 / 24-25→).
- «VALIDADO» sólo si gana en entrenamiento Y en prueba, con muestra suficiente y ventaja significativa en la prueba (z ≥ 1.64).
- «TENDENCIA» si gana en entrenamiento y en prueba pero sin significancia; «INESTABLE» si gana en total pero pierde en
  una de las dos mitades (no se sostuvo); «SIN VENTAJA» si pierde contra el cierre.
El constructor (builder) deja probar cualquier combinación, con la advertencia de que buscar combinaciones infla el resultado.
"""
from __future__ import annotations

import csv, io, json, math, time
from datetime import datetime, timedelta, timezone

NFL_URL = "https://raw.githubusercontent.com/nflverse/nfldata/master/data/games.csv"
FD_URL = "https://www.football-data.co.uk/mmz4281/{season}/{code}.csv"
FD_LEAGUES = {"E0": "eng.1", "SP1": "esp.1", "I1": "ita.1", "D1": "ger.1", "F1": "fra.1"}
FD_SEASONS = ["2122", "2223", "2324", "2425", "2526", "2627"]
NFL_TEST_FROM = 2019
FD_TEST_FROM = "2425"
MIN_N = 60
Z_MIN = 1.64

DIVS = {"AFC East": "BUF MIA NE NYJ", "AFC North": "BAL CIN CLE PIT", "AFC South": "HOU IND JAX TEN", "AFC West": "DEN KC LV LAC",
        "NFC East": "DAL NYG PHI WAS", "NFC North": "CHI DET GB MIN", "NFC South": "ATL CAR NO TB", "NFC West": "ARI LA SF SEA"}


def _f(x):
    try:
        v = float(x)
        return v if math.isfinite(v) else None
    except Exception:
        return None


def am_dec(a):
    a = _f(a)
    if a is None or -100 < a < 100: return None
    return 1 + a / 100 if a > 0 else 1 + 100 / -a


# ------------------------------------------------------------------ NFL
def load_nfl(text):
    rows = []
    for r in csv.DictReader(io.StringIO(text.lstrip("\ufeff"))):
        hs, as_ = _f(r.get("home_score")), _f(r.get("away_score"))
        rows.append(dict(id=r["game_id"], season=int(r["season"]), type=r.get("game_type") or "REG", week=int(_f(r.get("week")) or 0),
                         date=r.get("gameday"), time=r.get("gametime") or "", weekday=r.get("weekday") or "",
                         home=r["home_team"], away=r["away_team"], hs=hs, as_=as_, espn=(r.get("espn") or "").strip(),
                         spread=_f(r.get("spread_line")), total=_f(r.get("total_line")),
                         hml=am_dec(r.get("home_moneyline")), aml=am_dec(r.get("away_moneyline")),
                         hso=am_dec(r.get("home_spread_odds")), aso=am_dec(r.get("away_spread_odds")),
                         oo=am_dec(r.get("over_odds")), uo=am_dec(r.get("under_odds")),
                         div=r.get("div_game") == "1", roof=r.get("roof") or "", temp=_f(r.get("temp")), wind=_f(r.get("wind")),
                         hrest=_f(r.get("home_rest")), arest=_f(r.get("away_rest")), neutral=r.get("location") == "Neutral"))
    rows.sort(key=lambda g: (g["date"] or "", g["id"]))
    _nfl_prev(rows)
    return rows


def _nfl_prev(rows):
    """Para cada equipo: cómo le fue en su partido anterior DE LA MISMA TEMPORADA (sólo información previa al juego)."""
    last = {}
    for g in rows:
        for side, team in (("h", g["home"]), ("a", g["away"])):
            p = last.get((g["season"], team))
            g[f"{side}_prev"] = p
        if g["hs"] is None: continue
        res = g["hs"] - g["as_"]
        for side, team, m in (("home", g["home"], res), ("away", g["away"], -res)):
            line = None if g["spread"] is None else (g["spread"] if side == "home" else -g["spread"])   # >0 = era favorito
            cover = None if line is None else (1 if m > line else -1 if m < line else 0)
            last[(g["season"], team)] = dict(margin=m, won=m > 0, fav=None if line is None else line > 0, cover=cover)


def _fav(g):
    """'home'/'away' favorito por la línea de cierre (nflverse: spread_line > 0 = local favorito)."""
    if g["spread"] is None or g["spread"] == 0: return None
    return "home" if g["spread"] > 0 else "away"


def _dog(g):
    f = _fav(g)
    return None if f is None else ("away" if f == "home" else "home")


def _ats_line(g, side):
    """Puntos que recibe `side` (positivo = no favorito)."""
    return -g["spread"] if side == "home" else g["spread"]


NFL_SYSTEMS = [
    dict(id="nfl_home_dog", name="Local no favorito", market="ats", desc="El local recibe puntos.",
         pick=lambda g: "home" if _dog(g) == "home" and not g["neutral"] else None),
    dict(id="nfl_road_fav", name="Visitante favorito", market="ats", desc="Apostar al visitante cuando da puntos.",
         pick=lambda g: "away" if _fav(g) == "away" and not g["neutral"] else None),
    dict(id="nfl_big_home_dog", name="Local no favorito por 7 o más", market="ats", desc="El local recibe 7+ puntos.",
         pick=lambda g: "home" if _dog(g) == "home" and _ats_line(g, "home") >= 7 and not g["neutral"] else None),
    dict(id="nfl_div_dog", name="No favorito en partido divisional", market="ats", desc="Rivales de división: el que recibe puntos.",
         pick=lambda g: _dog(g) if g["div"] else None),
    dict(id="nfl_dog_after_blowout", name="No favorito tras perder por 14+", market="ats",
         desc="Equipo que viene de perder por 14 o más y ahora recibe puntos.",
         pick=lambda g: next((s for s in ("home", "away") if _dog(g) == s and (g[f"{s[0]}_prev"] or {}).get("margin", 0) <= -14), None)),
    dict(id="nfl_fav_after_upset", name="Favorito tras perder siendo favorito", market="ats",
         desc="Perdió la semana pasada siendo favorito y hoy vuelve a ser favorito.",
         pick=lambda g: next((s for s in ("home", "away") if _fav(g) == s and (g[f"{s[0]}_prev"] or {}).get("fav") and not (g[f"{s[0]}_prev"] or {}).get("won")), None)),
    dict(id="nfl_rest_edge", name="Ventaja de descanso de 3+ días", market="ats", desc="El equipo con 3+ días más de descanso (ej. tras semana libre).",
         pick=lambda g: (None if g["hrest"] is None or g["arest"] is None else "home" if g["hrest"] - g["arest"] >= 3 else "away" if g["arest"] - g["hrest"] >= 3 else None)),
    dict(id="nfl_key3_dog", name="No favorito de +3 / +3.5", market="ats", desc="Recibe exactamente 3 o 3.5 (número clave).",
         pick=lambda g: _dog(g) if _dog(g) and _ats_line(g, _dog(g)) in (3, 3.5) else None),
    dict(id="nfl_dbl_digit_dog", name="No favorito de +10 o más", market="ats", desc="Recibe 10 o más puntos.",
         pick=lambda g: _dog(g) if _dog(g) and _ats_line(g, _dog(g)) >= 10 else None),
    dict(id="nfl_late_home_dog", name="Local no favorito desde la semana 15", market="ats", desc="Final de temporada regular.",
         pick=lambda g: "home" if g["type"] == "REG" and g["week"] >= 15 and _dog(g) == "home" and not g["neutral"] else None),
    dict(id="nfl_prime_dog", name="No favorito en horario estelar", market="ats", desc="Partido que empieza 20:00 (hora del Este) o más tarde.",
         pick=lambda g: _dog(g) if g["time"] >= "20:00" else None),
    dict(id="nfl_playoff_dog", name="No favorito en playoffs", market="ats", desc="Postemporada.",
         pick=lambda g: _dog(g) if g["type"] != "REG" else None),
    dict(id="nfl_ml_home_dog", name="Local no favorito a ganar directo", market="ml", desc="Ganador (moneyline) del local que no es favorito.",
         pick=lambda g: "home" if _dog(g) == "home" and not g["neutral"] else None),
    dict(id="nfl_wind_under", name="Under con viento de 15+ mph", market="total", desc="Partidos al aire libre con viento fuerte.",
         pick=lambda g: "under" if (g["wind"] or 0) >= 15 and g["roof"] in ("outdoors", "open") else None),
    dict(id="nfl_div_under", name="Under en partido divisional", market="total", desc="Rivales de división.",
         pick=lambda g: "under" if g["div"] else None),
    dict(id="nfl_dome_over", name="Over en estadio techado", market="total", desc="Domo o techo cerrado.",
         pick=lambda g: "over" if g["roof"] in ("dome", "closed") else None),
    dict(id="nfl_high_total_under", name="Under en totales de 50+", market="total", desc="El mercado espera muchos puntos.",
         pick=lambda g: "under" if (g["total"] or 0) >= 50 else None),
    dict(id="nfl_low_total_over", name="Over en totales de 38 o menos", market="total", desc="El mercado espera pocos puntos.",
         pick=lambda g: "over" if g["total"] is not None and g["total"] <= 38 else None),
    dict(id="nfl_playoff_under", name="Under en playoffs", market="total", desc="Postemporada.",
         pick=lambda g: "under" if g["type"] != "REG" else None),
]


def grade_nfl(g, market, side):
    """(resultado, unidades) a 1u con el momio de cierre (si falta el momio de hándicap/total se usa −110). None si no hay dato."""
    if g["hs"] is None: return None
    res = g["hs"] - g["as_"]
    if market == "ats":
        if g["spread"] is None: return None
        m = res if side == "home" else -res
        line = _ats_line(g, side)
        d = (g["hso"] if side == "home" else g["aso"]) or 1 + 100 / 110
        v = m + line
    elif market == "ml":
        d = g["hml"] if side == "home" else g["aml"]
        if not d: return None
        v = res if side == "home" else -res
    else:
        if g["total"] is None: return None
        d = (g["oo"] if side == "over" else g["uo"]) or 1 + 100 / 110
        t = g["hs"] + g["as_"]
        v = (t - g["total"]) if side == "over" else (g["total"] - t)
    if v > 0: return "W", d - 1
    if v < 0: return "L", -1.0
    return "P", 0.0


# ------------------------------------------------------------------ fútbol
def load_fd(text, code, season):
    rows = []
    for r in csv.DictReader(io.StringIO(text.lstrip("\ufeff"))):
        if not r.get("HomeTeam"): continue
        try: dt = datetime.strptime(r["Date"], "%d/%m/%Y" if len(r["Date"]) > 8 else "%d/%m/%y").date().isoformat()
        except Exception: continue
        hg, ag = _f(r.get("FTHG")), _f(r.get("FTAG"))
        ph, pd, pa = _f(r.get("PSCH")) or _f(r.get("PSH")), _f(r.get("PSCD")) or _f(r.get("PSD")), _f(r.get("PSCA")) or _f(r.get("PSA"))
        po, pu = _f(r.get("PC>2.5")) or _f(r.get("P>2.5")), _f(r.get("PC<2.5")) or _f(r.get("P<2.5"))
        rows.append(dict(league=FD_LEAGUES.get(code, code), season=season, date=dt, home=r["HomeTeam"], away=r["AwayTeam"], hg=hg, ag=ag,
                         ph=ph if ph and ph > 1 else None, pd=pd if pd and pd > 1 else None, pa=pa if pa and pa > 1 else None,
                         po=po if po and po > 1 else None, pu=pu if pu and pu > 1 else None, ref=r.get("Referee") or ""))
    return rows


def fd_prev(rows):
    """Racha previa de cada equipo dentro de su liga y temporada (sólo partidos ANTERIORES)."""
    rows.sort(key=lambda g: (g["date"], g["league"], g["home"]))
    hist = {}
    for g in rows:
        for side, team in (("h", g["home"]), ("a", g["away"])):
            h = hist.get((g["league"], g["season"], team), [])
            g[f"{side}_last"] = h[-1] if h else None
            g[f"{side}_lstreak"] = next((i for i, x in enumerate(reversed(h)) if x != "L"), len(h)) if h else 0
            g[f"{side}_n"] = len(h)
        if g["hg"] is None: continue
        rh = "W" if g["hg"] > g["ag"] else "L" if g["hg"] < g["ag"] else "D"
        ra = {"W": "L", "L": "W", "D": "D"}[rh]
        hist.setdefault((g["league"], g["season"], g["home"]), []).append(rh)
        hist.setdefault((g["league"], g["season"], g["away"]), []).append(ra)
    return rows


FD_SYSTEMS = [
    dict(id="fd_away_fav", name="Visitante favorito", market="1x2", desc="El visitante paga menos que el local.",
         pick=lambda g: "away" if g["pa"] and g["ph"] and g["pa"] < g["ph"] else None),
    dict(id="fd_big_home_dog", name="Local con momio de 4.0 o más", market="1x2", desc="Local muy poco probable.",
         pick=lambda g: "home" if (g["ph"] or 0) >= 4.0 else None),
    dict(id="fd_short_home_fav", name="Local favorito claro (≤ 1.50)", market="1x2", desc="Local muy favorito.",
         pick=lambda g: "home" if g["ph"] and g["ph"] <= 1.5 else None),
    dict(id="fd_draw_even", name="Empate en partido parejo", market="1x2", desc="Local y visitante con momios casi iguales (diferencia < 0.4).",
         pick=lambda g: "draw" if g["ph"] and g["pa"] and abs(g["ph"] - g["pa"]) < 0.4 else None),
    dict(id="fd_draw_low_total", name="Empate cuando se esperan pocos goles", market="1x2", desc="Under 2.5 paga 1.70 o menos.",
         pick=lambda g: "draw" if g["pu"] and g["pu"] <= 1.70 else None),
    dict(id="fd_home_after_loss", name="Local que viene de perder", market="1x2", desc="Perdió su partido anterior y juega en casa.",
         pick=lambda g: "home" if g["h_last"] == "L" and g["h_n"] >= 3 else None),
    dict(id="fd_away_3_losses", name="Visitante tras 3+ derrotas seguidas", market="1x2", desc="Racha negativa; el mercado podría exagerarla.",
         pick=lambda g: "away" if g["a_lstreak"] >= 3 else None),
    dict(id="fd_fav_after_loss", name="Favorito que viene de perder", market="1x2", desc="Favorito (local o visitante) tras una derrota.",
         pick=lambda g: next((s for s in ("home", "away") if g["ph"] and g["pa"] and
                              ((s == "home" and g["ph"] < g["pa"]) or (s == "away" and g["pa"] < g["ph"])) and g[f"{s[0]}_last"] == "L"), None)),
    dict(id="fd_under_low", name="Under 2.5 cuando ya es favorito", market="ou", desc="Under paga menos que over.",
         pick=lambda g: "under" if g["pu"] and g["po"] and g["pu"] < g["po"] else None),
    dict(id="fd_over_high", name="Over 2.5 cuando paga 1.60 o menos", market="ou", desc="El mercado espera muchos goles.",
         pick=lambda g: "over" if g["po"] and g["po"] <= 1.60 else None),
    dict(id="fd_ita_under", name="Under 2.5 en Serie A", market="ou", desc="Liga con fama de cerrada.",
         pick=lambda g: "under" if g["league"] == "ita.1" else None),
    dict(id="fd_ger_over", name="Over 2.5 en Bundesliga", market="ou", desc="Liga con fama de goleadora.",
         pick=lambda g: "over" if g["league"] == "ger.1" else None),
]


def grade_fd(g, market, side):
    if g["hg"] is None: return None
    if market == "1x2":
        d = {"home": g["ph"], "draw": g["pd"], "away": g["pa"]}[side]
        if not d: return None
        res = "home" if g["hg"] > g["ag"] else "away" if g["hg"] < g["ag"] else "draw"
        return ("W", d - 1) if res == side else ("L", -1.0)
    d = g["po"] if side == "over" else g["pu"]
    if not d: return None
    t = g["hg"] + g["ag"]
    return ("W", d - 1) if (t > 2.5) == (side == "over") else ("L", -1.0)


# ------------------------------------------------------------------ evaluación
def _stats(results):
    n = len(results)
    w = sum(1 for r, _ in results if r == "W"); l = sum(1 for r, _ in results if r == "L"); p = n - w - l
    u = sum(x for _, x in results)
    xs = [x for _, x in results]
    sd = (sum((x - u / n) ** 2 for x in xs) / (n - 1)) ** 0.5 if n > 1 else None
    z = (u / n) / (sd / n ** 0.5) if sd else None
    return dict(n=n, w=w, l=l, p=p, units=round(u, 1), roi=round(100 * u / n, 1) if n else None, z=round(z, 2) if z is not None else None,
                hit=round(100 * w / (w + l), 1) if w + l else None)


def perf(results_by_season):
    """[(temporada, unidades)] en orden -> curva acumulada por temporada, drawdown máximo (sobre la secuencia de apuestas)."""
    cum, peak, dd, curve = 0.0, 0.0, 0.0, []
    for season, units_list in results_by_season:
        for u in units_list:
            cum += u; peak = max(peak, cum); dd = max(dd, peak - cum)
        curve.append([season, round(cum, 1)])
    seasons = [sum(u) for _, u in results_by_season if u]
    pos = sum(1 for x in seasons if x > 0)
    return dict(curve=curve, max_dd=round(dd, 1), seasons=len(seasons), seasons_pos=pos)


def system_score(a, t2, pf):
    """Calificación 0-100 de la CALIDAD de la evidencia (no una promesa de ganancia):
    40 = ventaja fuera de muestra (z de la prueba, 0 si pierde), 20 = tamaño de muestra, 25 = constancia (temporadas en positivo),
    15 = riesgo (drawdown chico respecto a lo ganado). Un sistema que pierde contra el cierre no pasa de 30."""
    if not a["n"]: return 0
    zt = max(0.0, min(1.0, (t2.get("z") or 0) / 3)) if (t2.get("units") or 0) > 0 else 0.0
    ns = min(1.0, a["n"] / 600)
    cons = (pf["seasons_pos"] / pf["seasons"]) if pf["seasons"] else 0
    risk = 1.0 - min(1.0, pf["max_dd"] / max(1.0, abs(a["units"]) + pf["max_dd"]))
    sc = 40 * zt + 20 * ns + 25 * cons + 15 * risk
    if (a["units"] or 0) <= 0: sc = min(sc, 30)
    return int(round(sc))


def evaluate(systems, games, grade, is_test, min_n=None):
    min_n = min_n or MIN_N
    out = []
    for s in systems:
        tr, te, all_, bys = [], [], [], {}
        for g in games:
            try: side = s["pick"](g)
            except Exception: side = None
            if not side: continue
            r = grade(g, s["market"], side)
            if not r: continue
            all_.append(r); (te if is_test(g) else tr).append(r)
            bys.setdefault(g.get("season") if g.get("season") else str(g.get("date", ""))[:7], []).append(r[1])
        a, t1, t2 = _stats(all_), _stats(tr), _stats(te)
        pf = perf(sorted(bys.items(), key=lambda kv: str(kv[0])))
        if a["n"] < min_n: verdict = "MUESTRA CHICA"
        elif (a["units"] or 0) <= 0: verdict = "SIN VENTAJA"
        elif t1["units"] > 0 and t2["units"] > 0 and t2["n"] >= min_n // 2 and (t2["z"] or 0) >= Z_MIN: verdict = "VALIDADO"
        elif t1["units"] > 0 and t2["units"] > 0: verdict = "TENDENCIA"
        else: verdict = "INESTABLE"
        a["yield"] = a["roi"]
        out.append(dict(id=s["id"], name=s["name"], desc=s["desc"], market=s["market"], all=a, train=t1, test=t2, verdict=verdict,
                        perf=pf, score=system_score(a, t2, pf)))
    order = {"VALIDADO": 0, "TENDENCIA": 1, "INESTABLE": 2, "SIN VENTAJA": 3, "MUESTRA CHICA": 4}
    out.sort(key=lambda x: (order[x["verdict"]], -(x["all"]["roi"] or -99)))
    return out


def past_games(systems, games, grade, sid, limit=12):
    s = next((x for x in systems if x["id"] == sid), None)
    if not s: return []
    out = []
    for g in reversed(games):
        try: side = s["pick"](g)
        except Exception: side = None
        if not side: continue
        r = grade(g, s["market"], side)
        if not r: continue
        out.append(dict(date=g["date"], game=f"{g['away']} @ {g['home']}", side=side, res=r[0], units=round(r[1], 2),
                        score=f"{int(g.get('as_', g.get('ag')) or 0)}-{int(g.get('hs', g.get('hg')) or 0)}"))
        if len(out) >= limit: break
    return out


# ------------------------------------------------------------------ datos compactos para el constructor (builder)
def builder_rows_nfl(games):
    """Filas compactas (sólo partidos jugados con línea): lista de listas para no pesar en el celular."""
    out = []
    for g in games:
        if g["hs"] is None or g["spread"] is None: continue
        out.append([g["season"], g["week"], 1 if g["type"] != "REG" else 0, g["home"], g["away"], int(g["hs"]), int(g["as_"]),
                    g["spread"], g["total"], 1 if g["div"] else 0, g["roof"][:1], int(g["wind"]) if g["wind"] is not None else None,
                    int(g["hrest"]) if g["hrest"] is not None else None, int(g["arest"]) if g["arest"] is not None else None,
                    round(g["hml"], 3) if g["hml"] else None, round(g["aml"], 3) if g["aml"] else None,
                    (g["h_prev"] or {}).get("margin"), (g["a_prev"] or {}).get("margin"), 1 if g["neutral"] else 0])
    return dict(cols=["season", "week", "playoff", "home", "away", "hs", "as", "spread", "total", "div", "roof", "wind", "hrest", "arest",
                      "hml", "aml", "hprev", "aprev", "neutral"], rows=out)


def builder_rows_fd(games):
    out = []
    for g in games:
        if g["hg"] is None or not (g["ph"] and g["pd"] and g["pa"]): continue
        out.append([g["league"], g["season"], g["home"], g["away"], int(g["hg"]), int(g["ag"]), g["ph"], g["pd"], g["pa"], g["po"], g["pu"],
                    g["h_last"], g["a_last"], g["h_lstreak"], g["a_lstreak"]])
    return dict(cols=["league", "season", "home", "away", "hg", "ag", "ph", "pd", "pa", "po", "pu", "hlast", "alast", "hls", "als"], rows=out)


# ------------------------------------------------------------------ partidos de hoy que cumplen un sistema
def nfl_upcoming(games, now=None, days=8, live_spread=None, live_total=None):
    """Partidos NFL sin jugar en los próximos `days` días. Si nflverse todavía no trae la línea, se usa la de Pinnacle
    (live_spread[espn_id] = puntos del local, negativo = local favorito; live_total[espn_id])."""
    now = now or time.time()
    d0 = datetime.fromtimestamp(now - 86400, timezone.utc).date().isoformat(); d1 = datetime.fromtimestamp(now + days * 86400, timezone.utc).date().isoformat()
    out = []
    for g in games:
        if g["hs"] is not None or not g["date"] or not (d0 <= g["date"] <= d1): continue
        g = dict(g)
        ls = (live_spread or {}).get(g["espn"])
        if ls is not None: g["spread"] = -ls                         # nflverse: positivo = local favorito
        lt = (live_total or {}).get(g["espn"])
        if lt is not None: g["total"] = lt
        out.append(g)
    return out


def matches(systems, upcoming, verdicts):
    """[{game, side, system}] para los partidos que cumplen cada sistema; `verdicts` = {id: resumen}."""
    res = []
    for g in upcoming:
        hits = []
        for s in systems:
            try: side = s["pick"](g)
            except Exception: side = None
            if side: hits.append(dict(id=s["id"], side=side, market=s["market"], name=s["name"], verdict=verdicts.get(s["id"], {}).get("verdict"),
                                      roi=verdicts.get(s["id"], {}).get("all", {}).get("roi"), n=verdicts.get(s["id"], {}).get("all", {}).get("n")))
        if hits: res.append(dict(g=g, hits=hits))
    return res


def score(hits):
    """0-100 por lado: sólo cuentan sistemas VALIDADOS (+) y, con menos peso, TENDENCIAS. Los SIN VENTAJA no suman.
    Si ninguno está validado, el puntaje se queda bajo a propósito: un patrón sin prueba no es una ventaja."""
    by = {}
    for h in hits:
        w = 30 if h["verdict"] == "VALIDADO" else 8 if h["verdict"] == "TENDENCIA" else 0
        by[(h["market"], h["side"])] = min(100, by.get((h["market"], h["side"]), 0) + w)
    return by


# ------------------------------------------------------------------ datos (descarga con caché en la base) y armado del panel
def _cc():
    from . import history
    c = history._open()
    if c is None: return None
    c.execute("CREATE TABLE IF NOT EXISTS sys_cache(k TEXT PRIMARY KEY, v BLOB, ts INTEGER)")
    return c


def _cached_text(k, max_age):
    import zlib
    from . import history
    with history._lock:
        c = _cc()
        r = c.execute("SELECT v, ts FROM sys_cache WHERE k=?", (k,)).fetchone() if c else None
    if r and (max_age is None or time.time() - r[1] < max_age): return zlib.decompress(r[0]).decode("utf-8", "replace"), True
    return (zlib.decompress(r[0]).decode("utf-8", "replace") if r else None), False


def _put_text(k, text):
    import zlib
    from . import history
    with history._lock:
        c = _cc()
        if c is None: return
        c.execute("INSERT OR REPLACE INTO sys_cache VALUES(?,?,?)", (k, zlib.compress(text.encode("utf-8"), 9), int(time.time()))); c.commit()


async def _text(k, url, max_age, enc="utf-8"):
    """Texto de `url` guardado en la base. Temporadas cerradas: se bajan una vez (max_age None). Si falla, se usa lo guardado."""
    old, fresh = _cached_text(k, max_age)
    if fresh: return old
    try:
        from .cache import fetch_bytes, host_event
        got = await fetch_bytes(url, accept="text/csv,text/plain,*/*")
        if got and got[0] and len(got[0]) > 1000:
            txt = got[0].decode(enc, "replace"); _put_text(k, txt)
            return txt
    except Exception:
        pass
    return old


async def load_all():
    nfl = await _text("nfl_games", NFL_URL, 12 * 3600)
    G = load_nfl(nfl) if nfl else []
    F = []
    cur = FD_SEASONS[-1]
    for code in FD_LEAGUES:
        for se in FD_SEASONS:
            t = await _text(f"fd_{code}_{se}", FD_URL.format(season=se, code=code), 24 * 3600 if se == cur else None, enc="latin-1")
            if t: F += load_fd(t, code, se)
    fd_prev(F)
    return G, F


def _live_lines():
    """Últimas líneas de Pinnacle (tabla común `lines`): spread del local, total y 1X2 / total 2.5 de fútbol, por partido ESPN."""
    from . import history
    sp, tt, ml, ou = {}, {}, {}, {}
    with history._lock:
        c = history._open()
        if c is None: return sp, tt, ml, ou
        since = int(time.time() - 4 * 86400)
        for lg, eid, mk, side, line, price, ts in c.execute(
                "SELECT league, eid, market, side, line, price, ts FROM lines WHERE book='pin' AND ts>=? AND market IN ('spread','total','ml') ORDER BY ts",
                (since,)):
            if mk == "spread" and side == "home": sp[eid] = line
            elif mk == "total" and side == "over":
                tt[eid] = line
                ou.setdefault(eid, {})["over"] = (line, am_dec(price))
            elif mk == "total" and side == "under": ou.setdefault(eid, {})["under"] = (line, am_dec(price))
            elif mk == "ml": ml.setdefault((lg, eid), {})[side] = am_dec(price)
    return sp, tt, ml, ou


def _view(r):
    return {k: r.get(k) for k in ("id", "name", "desc", "market", "all", "train", "test", "verdict", "past", "perf", "score", "auto")}


async def panel(now=None):
    now = now or time.time()
    G, F = await load_all()
    rn = evaluate(NFL_SYSTEMS, G, grade_nfl, lambda g: g["season"] >= NFL_TEST_FROM) if G else []
    rf = evaluate(FD_SYSTEMS, F, grade_fd, lambda g: g["season"] >= FD_TEST_FROM) if F else []
    vn, vf = {r["id"]: r for r in rn}, {r["id"]: r for r in rf}
    for r in rn: r["past"] = past_games(NFL_SYSTEMS, G, grade_nfl, r["id"], 8)
    for r in rf: r["past"] = past_games(FD_SYSTEMS, F, grade_fd, r["id"], 8)
    sp, tt, ml, ou = _live_lines()
    # NFL: partidos de los próximos 8 días (nflverse trae el id de ESPN)
    # buscador (se recalcula una vez al día; se guarda en la base)
    fn = _cached_finder("finder_nfl", lambda: finder("nfl", G, grade_nfl, lambda g: g["season"] >= NFL_TEST_FROM)) if G else None
    ff = _cached_finder("finder_futbol", lambda: finder("futbol", F, grade_fd, lambda g: g["season"] >= FD_TEST_FROM)) if F else None
    def _from_ids(sport, f):
        out = []
        for i in (f or {}).get("_ids") or []:
            try:
                _, sp_, mk_, role, cs = i.split(":", 4); out.append(_auto_system(sp_, mk_, role, cs.split("+")))
            except Exception: pass
        return out
    nfl_auto, fd_auto = _from_ids("nfl", fn), _from_ids("futbol", ff)
    for f, sysv in ((fn, vn), (ff, vf)):
        for x in (f or {}).get("systems") or []: sysv[x["id"]] = x
    up = nfl_upcoming(G, now, live_spread=sp, live_total=tt)
    # viento ANTES del partido: nflverse sólo lo trae ya jugado -> pronóstico de Open-Meteo para el estadio (sólo al aire libre)
    try:
        from . import data, weather as W
        egs = await data.list_games("nfl"); egs = egs[0] if isinstance(egs, tuple) else egs
        by_id = {str(e["id"]): e for e in egs or []}
        for g in up:
            if g.get("wind") is not None or g.get("roof") in ("dome", "closed"): continue
            e = by_id.get(g["espn"])
            if not e: continue
            wx = await W.game_weather(e, "football", data.parse_dt(e.get("date")))
            if wx.get("status") == "ok" and wx.get("wind_kmh") is not None:
                g["wind"] = round(wx["wind_kmh"] / 1.609, 1); g["wind_src"] = "pronóstico Open-Meteo"
    except Exception:
        pass
    nfl_m = []
    for m in matches(NFL_SYSTEMS + nfl_auto, up, vn):
        g = m["g"]
        nfl_m.append(dict(league="nfl", eid=g["espn"], date=g["date"], home=g["home"], away=g["away"], spread=g["spread"], total=g["total"],
                          wind=g.get("wind"), wind_src=g.get("wind_src"),
                          hits=m["hits"], score={f"{k[0]}:{k[1]}": v for k, v in score(m["hits"]).items()}))
    # fútbol: partidos de ESPN de las 5 ligas con 1X2 de Pinnacle; racha previa desde football-data (empate de nombres)
    fd_m = []
    try:
        from . import data
        from .market import _sim
        last = {}
        for g in F:
            if g["hg"] is None: continue
            rh = "W" if g["hg"] > g["ag"] else "L" if g["hg"] < g["ag"] else "D"
            for team, r in ((g["home"], rh), (g["away"], {"W": "L", "L": "W", "D": "D"}[rh])):
                h = last.setdefault((g["league"], team), []); h.append(r)
        for lg in FD_LEAGUES.values():
            try:
                gs = await data.list_games(lg); gs = gs[0] if isinstance(gs, tuple) else gs
            except Exception:
                gs = []
            teams = [t for (l, t) in last if l == lg]
            def hist(name):
                best = max(teams, key=lambda t: _sim(t, name), default=None)
                return last.get((lg, best), []) if best and _sim(best, name) >= 1 else []
            for eg in gs or []:
                if eg.get("state") != "pre": continue
                odds = ml.get((lg, str(eg["id"])))
                if not odds or not all(odds.get(k) for k in ("home", "draw", "away")): continue
                o = ou.get(str(eg["id"])) or {}
                po = o["over"][1] if o.get("over") and o["over"][0] == 2.5 else None
                pu = o["under"][1] if o.get("under") and o["under"][0] == 2.5 else None
                hh, ha = hist(eg["home"]["name"]), hist(eg["away"]["name"])
                fg = dict(league=lg, season=FD_SEASONS[-1], date=(eg.get("date") or "")[:10], home=eg["home"]["name"], away=eg["away"]["name"],
                          hg=None, ag=None, ph=odds["home"], pd=odds["draw"], pa=odds["away"], po=po, pu=pu,
                          h_last=hh[-1] if hh else None, a_last=ha[-1] if ha else None, h_n=len(hh), a_n=len(ha),
                          h_lstreak=next((i for i, x in enumerate(reversed(hh)) if x != "L"), len(hh)),
                          a_lstreak=next((i for i, x in enumerate(reversed(ha)) if x != "L"), len(ha)))
                for m in matches(FD_SYSTEMS + fd_auto, [fg], vf):
                    fd_m.append(dict(league=lg, eid=str(eg["id"]), date=eg.get("date"), home=fg["home"], away=fg["away"],
                                     odds=dict(home=round(fg["ph"], 2), draw=round(fg["pd"], 2), away=round(fg["pa"], 2)), hits=m["hits"],
                                     score={f"{k[0]}:{k[1]}": v for k, v in score(m["hits"]).items()}))
    except Exception:
        pass
    extra = {}
    for lg in ("nba", "nhl"):
        try:
            P = own_panel(lg, now)
        except Exception:
            extra[lg] = dict(n_games=0, systems=[], matches=[]); continue
        try: P["matches"] = await own_matches(lg, P, now)
        except Exception: P["matches"] = []
        P.pop("_G", None); P.pop("_sys", None)
        extra[lg] = P
    return dict(updated=int(now), **extra,
                nfl=dict(source="nflverse games.csv (cierre de las casas de EE. UU.)", n_games=sum(1 for g in G if g["hs"] is not None),
                         seasons=[G[0]["season"], G[-1]["season"]] if G else None, test_from=NFL_TEST_FROM, systems=[_view(r) for r in rn], matches=nfl_m,
                         finder={k: v for k, v in (fn or {}).items() if k != "_ids"}),
                futbol=dict(source="football-data.co.uk (cierre de Pinnacle)", n_games=sum(1 for g in F if g["hg"] is not None),
                            seasons=[FD_SEASONS[0], FD_SEASONS[-1]], test_from=FD_TEST_FROM, systems=[_view(r) for r in rf], matches=fd_m,
                            finder={k: v for k, v in (ff or {}).items() if k != "_ids"}),
                rules=dict(min_n=MIN_N, own_min_n=OWN_MIN_N, z_min=Z_MIN),
                note="Cada sistema es una regla fija medida contra el precio de CIERRE. Un sistema sin validar no es una ventaja: es un patrón.")


async def builder_data(sport):
    G, F = await load_all()
    return builder_rows_nfl(G) if sport == "nfl" else builder_rows_fd(F)


# ------------------------------------------------------------------ NBA / NHL con el historial PROPIO de la app
# Resultado: tabla `predictions` (calificada con ESPN). Precio: último precio de Pinnacle ANTES del inicio (tabla `lines`).
# Muestra chica (empezó en noviembre de 2026): casi todo saldrá «MUESTRA CHICA» al principio; crece solo cada día.
OWN = {"nba": dict(blowout=15, hi_total=235, lo_total=215, big=10), "nhl": dict(blowout=3, hi_total=6.5, lo_total=5.5, big=None)}
OWN_TEST_SHARE = 0.4
OWN_MIN_N = 150          # historial propio corto: se exige más muestra antes de llamar algo «tendencia» o «validado»


def load_own(league):
    from . import history
    with history._lock:
        c = history._open()
        if c is None: return []
        P = c.execute("SELECT eid, start_ts, home, away, final_home, final_away FROM predictions WHERE league=? AND final_home IS NOT NULL "
                      "AND final_away IS NOT NULL ORDER BY start_ts", (league,)).fetchall()
        L = {}
        for eid, mk, side, line, price, ts in c.execute(
                "SELECT eid, market, side, line, price, ts FROM lines WHERE league=? AND book='pin' AND market IN ('ml','spread','total') ORDER BY ts",
                (league,)):
            L.setdefault(eid, []).append((mk, side, line, price, ts))
    rows, last = [], {}
    for eid, st, h, a, fh, fa in P:
        close = {}
        for mk, side, line, price, ts in L.get(eid, []):
            if ts <= st: close[(mk, side)] = (line, price)
        sp = close.get(("spread", "home")); tt = close.get(("total", "over"))
        g = dict(id=eid, season=0, type="REG", week=0, date=datetime.fromtimestamp(st, timezone.utc).date().isoformat(), ts=st, time="",
                 home=h, away=a, hs=float(fh), as_=float(fa), espn=str(eid),
                 spread=(-sp[0] if sp and sp[0] is not None else None), total=(tt[0] if tt else None),
                 hml=am_dec((close.get(("ml", "home")) or (None, None))[1]), aml=am_dec((close.get(("ml", "away")) or (None, None))[1]),
                 hso=am_dec(sp[1]) if sp else None, aso=am_dec((close.get(("spread", "away")) or (None, None))[1]),
                 oo=am_dec(tt[1]) if tt else None, uo=am_dec((close.get(("total", "under")) or (None, None))[1]),
                 div=False, roof="", temp=None, wind=None, neutral=False)
        for side, team in (("h", h), ("a", a)):
            p = last.get(team)
            g[f"{side}_prev"] = p
            g[f"{side}_rest"] = None if not p else round((st - p["ts"]) / 86400, 1)
        res = g["hs"] - g["as_"]
        for team, m in ((h, res), (a, -res)): last[team] = dict(ts=st, margin=m, won=m > 0)
        rows.append(g)
    return rows


def _b2b(g, s): return g.get(f"{s[0]}_rest") is not None and g[f"{s[0]}_rest"] < 1.5


def own_systems(league):
    k = OWN[league]
    S = [
        dict(id=f"{league}_home_dog", name="Local no favorito", market="ats", desc="El local recibe puntos.",
             pick=lambda g: "home" if _dog(g) == "home" else None),
        dict(id=f"{league}_road_fav", name="Visitante favorito", market="ats", desc="El visitante da puntos.",
             pick=lambda g: "away" if _fav(g) == "away" else None),
        dict(id=f"{league}_fade_b2b", name="Contra el equipo en back-to-back", market="ats",
             desc="Un equipo jugó ayer y el rival no: apostar al rival descansado.",
             pick=lambda g: ("home" if _b2b(g, "away") and not _b2b(g, "home") else "away" if _b2b(g, "home") and not _b2b(g, "away") else None)),
        dict(id=f"{league}_rest_edge", name="Ventaja de 2+ días de descanso", market="ats", desc="El equipo con 2 o más días extra.",
             pick=lambda g: (None if g.get("h_rest") is None or g.get("a_rest") is None else
                             "home" if g["h_rest"] - g["a_rest"] >= 2 else "away" if g["a_rest"] - g["h_rest"] >= 2 else None)),
        dict(id=f"{league}_dog_after_blowout", name=f"No favorito tras perder por {k['blowout']}+", market="ats",
             desc="Viene de una derrota fuerte y ahora recibe puntos.",
             pick=lambda g: next((s for s in ("home", "away") if _dog(g) == s and (g[f"{s[0]}_prev"] or {}).get("margin", 0) <= -k["blowout"]), None)),
        dict(id=f"{league}_hi_under", name=f"Under en totales de {k['hi_total']}+", market="total", desc="El mercado espera muchos puntos.",
             pick=lambda g: "under" if (g["total"] or 0) >= k["hi_total"] else None),
        dict(id=f"{league}_lo_over", name=f"Over en totales de {k['lo_total']} o menos", market="total", desc="El mercado espera pocos puntos.",
             pick=lambda g: "over" if g["total"] is not None and g["total"] <= k["lo_total"] else None),
        dict(id=f"{league}_ml_home_dog", name="Local no favorito a ganar directo", market="ml", desc="Ganador del local que no es favorito.",
             pick=lambda g: "home" if g["hml"] and g["aml"] and g["hml"] > g["aml"] else None),
        dict(id=f"{league}_ml_road_dog_rest", name="Visitante no favorito descansado contra back-to-back", market="ml",
             desc="El local jugó ayer; el visitante no.", pick=lambda g: "away" if g["hml"] and g["aml"] and g["aml"] > g["hml"] and _b2b(g, "home") and not _b2b(g, "away") else None),
    ]
    if k["big"]:
        S.append(dict(id=f"{league}_big_dog", name=f"No favorito de +{k['big']} o más", market="ats", desc="Recibe muchos puntos.",
                      pick=lambda g: _dog(g) if _dog(g) and _ats_line(g, _dog(g)) >= k["big"] else None))
    return S


def own_panel(league, now=None):
    G = load_own(league)
    if not G: return dict(n_games=0, systems=[], matches=[])
    cut_ts = sorted(g["ts"] for g in G)[int(len(G) * (1 - OWN_TEST_SHARE))]
    systems = own_systems(league)
    R = evaluate(systems, G, grade_nfl, lambda g: g["ts"] >= cut_ts, min_n=OWN_MIN_N)
    for r in R: r["past"] = past_games(systems, G, grade_nfl, r["id"], 8)
    # partidos próximos: juegos de ESPN sin resultado con línea de Pinnacle de ahora (tabla lines) y descanso desde el historial
    return dict(n_games=len(G), source="Historial propio de la app (resultados de ESPN, cierre de Pinnacle)",
                seasons=[G[0]["date"], G[-1]["date"]], test_from=datetime.fromtimestamp(cut_ts, timezone.utc).date().isoformat(),
                systems=[_view(r) for r in R], _G=G, _sys=systems)


async def own_matches(league, P, now=None):
    """Partidos de hoy/mañana con línea de Pinnacle que cumplen un sistema (descanso calculado con el último juego de cada equipo)."""
    from . import data
    now = now or time.time()
    G, systems = P.pop("_G", []), P.pop("_sys", [])
    if not systems: return []
    verdicts = {s["id"]: s for s in P["systems"]}
    last = {}
    for g in G:
        last[g["home"]] = dict(ts=g["ts"], margin=g["hs"] - g["as_"], won=g["hs"] > g["as_"])
        last[g["away"]] = dict(ts=g["ts"], margin=g["as_"] - g["hs"], won=g["as_"] > g["hs"])
    sp, tt, ml, ou = _live_lines()
    try:
        gs = await data.list_games(league); gs = gs[0] if isinstance(gs, tuple) else gs
    except Exception:
        gs = []
    out = []
    for eg in gs or []:
        if eg.get("state") != "pre": continue
        eid = str(eg["id"]); st = data.parse_dt(eg.get("date"))
        st = st.timestamp() if st else now
        h, a = eg["home"]["name"], eg["away"]["name"]
        odds = ml.get((league, eid)) or {}
        g = dict(id=eid, hs=None, as_=None, spread=(-sp[eid] if sp.get(eid) is not None else None), total=tt.get(eid),
                 hml=odds.get("home"), aml=odds.get("away"), neutral=False, type="REG", week=0, time="", div=False, roof="", wind=None)
        for side, team in (("h", h), ("a", a)):
            p = last.get(team)
            g[f"{side}_prev"] = p
            g[f"{side}_rest"] = None if not p else round((st - p["ts"]) / 86400, 1)
        for m in matches(systems, [g], verdicts):
            out.append(dict(league=league, eid=eid, date=eg.get("date"), home=h, away=a, spread=g["spread"], total=g["total"], hits=m["hits"],
                             score={f"{k[0]}:{k[1]}": v for k, v in score(m["hits"]).items()}))
    return out


# ------------------------------------------------------------------ BUSCADOR de sistemas (Systems Finder)
# Prueba combinaciones de 1-2 condiciones de una biblioteca fija. Para no «encontrar» suerte:
#  1) se ELIGE sólo con temporadas de entrenamiento (n ≥ 80, ROI > 3 %, z ≥ 1.5);
#  2) lo elegido se mide en temporadas de PRUEBA que el buscador no vio;
#  3) corrección por comparaciones múltiples (Benjamini-Hochberg, q = 10 %) sobre los p-valores de la prueba.
# Sólo lo que sobrevive las tres cosas se marca VALIDADO; lo demás se publica como «no se sostuvo» con su número de intentos.
import math as _m

FIND_TRAIN = dict(n=80, roi=3.0, z=1.5)
FIND_Q = 0.10


def _recv(g, side):
    if g["spread"] is None: return None
    return _ats_line(g, side)


NFL_ROLES = {"home": lambda g: "home", "away": lambda g: "away", "fav": _fav, "dog": _dog}
NFL_COND = {
    "r1_3": ("recibe 1-3", lambda g, s: (_recv(g, s) or -99) > 0 and _recv(g, s) <= 3),
    "r35_7": ("recibe 3.5-7", lambda g, s: 3.5 <= (_recv(g, s) or -99) <= 7),
    "r75": ("recibe 7.5+", lambda g, s: (_recv(g, s) or -99) >= 7.5),
    "g1_3": ("da 1-3", lambda g, s: -3 <= (_recv(g, s) or 99) < 0),
    "g35_7": ("da 3.5-7", lambda g, s: -7 <= (_recv(g, s) or 99) <= -3.5),
    "g75": ("da 7.5+", lambda g, s: (_recv(g, s) or 99) <= -7.5),
    "div": ("divisional", lambda g, s: g["div"]),
    "nodiv": ("no divisional", lambda g, s: not g["div"]),
    "rest+": ("con 3+ días más de descanso", lambda g, s: g["hrest"] is not None and g["arest"] is not None and
              ((g["hrest"] - g["arest"]) if s == "home" else (g["arest"] - g["hrest"])) >= 3),
    "lost14": ("viene de perder por 14+", lambda g, s: (g[f"{s[0]}_prev"] or {}).get("margin", 0) <= -14),
    "won": ("viene de ganar", lambda g, s: bool((g[f"{s[0]}_prev"] or {}).get("won"))),
    "lost": ("viene de perder", lambda g, s: g[f"{s[0]}_prev"] is not None and not g[f"{s[0]}_prev"].get("won")),
    "late": ("semana 10 o más", lambda g, s: g["type"] == "REG" and g["week"] >= 10),
    "early": ("semanas 1-4", lambda g, s: g["type"] == "REG" and 1 <= g["week"] <= 4),
    "prime": ("horario estelar", lambda g, s: g["time"] >= "20:00"),
    "wind": ("viento 10+ mph", lambda g, s: (g["wind"] or 0) >= 10),
    "dome": ("techado", lambda g, s: g["roof"] in ("dome", "closed")),
    "hitot": ("total 47+", lambda g, s: (g["total"] or 0) >= 47),
    "lotot": ("total 41 o menos", lambda g, s: g["total"] is not None and g["total"] <= 41),
}
NFL_TOT_COND = {k: NFL_COND[k] for k in ("div", "nodiv", "late", "early", "prime", "wind", "dome", "hitot", "lotot")}

FD_ROLES = {"home": lambda g: "home", "away": lambda g: "away", "draw": lambda g: "draw",
            "fav": lambda g: (None if not (g["ph"] and g["pa"]) else "home" if g["ph"] < g["pa"] else "away"),
            "dog": lambda g: (None if not (g["ph"] and g["pa"]) else "away" if g["ph"] < g["pa"] else "home")}
_fd_price = lambda g, s: {"home": g["ph"], "draw": g["pd"], "away": g["pa"]}.get(s)
FD_COND = {
    "o_lt16": ("momio < 1.60", lambda g, s: (_fd_price(g, s) or 99) < 1.6),
    "o16_22": ("momio 1.60-2.20", lambda g, s: 1.6 <= (_fd_price(g, s) or 0) <= 2.2),
    "o22_35": ("momio 2.20-3.50", lambda g, s: 2.2 < (_fd_price(g, s) or 0) <= 3.5),
    "o_gt35": ("momio > 3.50", lambda g, s: (_fd_price(g, s) or 0) > 3.5),
    "lost": ("el equipo viene de perder", lambda g, s: s in ("home", "away") and g[f"{s[0]}_last"] == "L"),
    "won": ("el equipo viene de ganar", lambda g, s: s in ("home", "away") and g[f"{s[0]}_last"] == "W"),
    "streak2": ("2+ derrotas seguidas", lambda g, s: s in ("home", "away") and g[f"{s[0]}_lstreak"] >= 2),
    "lowgoals": ("se esperan pocos goles (Under ≤ 1.75)", lambda g, s: (g["pu"] or 9) <= 1.75),
    "highgoals": ("se esperan muchos goles (Over ≤ 1.65)", lambda g, s: (g["po"] or 9) <= 1.65),
    **{f"lg_{lg}": (f"liga {lg}", (lambda L: lambda g, s: g["league"] == L)(lg)) for lg in FD_LEAGUES.values()},
}
FD_OU_COND = {k: FD_COND[k] for k in ("lowgoals", "highgoals", *[f"lg_{lg}" for lg in FD_LEAGUES.values()])}


def _auto_system(sport, market, role, conds):
    """Reconstruye un sistema del buscador a partir de su id (role + condiciones)."""
    if sport == "nfl":
        R, C = (NFL_ROLES, NFL_COND) if market == "ats" else (None, NFL_TOT_COND)
    else:
        R, C = (FD_ROLES, FD_COND) if market == "1x2" else (None, FD_OU_COND)
    fs = [C[c][1] for c in conds]
    if market in ("total", "ou"):
        side = role
        pick = lambda g: side if all(f(g, side) for f in fs) else None
        rn = {"over": "Over", "under": "Under"}[role]
    else:
        rf = R[role]
        def pick(g):
            s_ = rf(g)
            return s_ if s_ and all(f(g, s_) for f in fs) else None
        rn = {"home": "Local", "away": "Visitante", "fav": "Favorito", "dog": "No favorito", "draw": "Empate"}[role]
    name = rn + " · " + " · ".join(C[c][0] for c in conds)
    return dict(id=f"auto:{sport}:{market}:{role}:{'+'.join(conds)}", name=name, desc="Encontrado por el buscador (combinación de condiciones).",
                market=market, pick=pick, auto=True)


def _candidates(sport):
    out = []
    if sport == "nfl":
        specs = [("ats", list(NFL_ROLES), NFL_COND), ("total", ["over", "under"], NFL_TOT_COND)]
    else:
        specs = [("1x2", list(FD_ROLES), FD_COND), ("ou", ["over", "under"], FD_OU_COND)]
    for market, roles, C in specs:
        keys = list(C)
        for role in roles:
            for i, a in enumerate(keys):
                out.append(_auto_system(sport, market, role, [a]))
                for b in keys[i + 1:]:
                    out.append(_auto_system(sport, market, role, [a, b]))
    return out


def _pval(z):
    return 0.5 * _m.erfc((z or 0) / _m.sqrt(2))


def finder(sport, games, grade, is_test, top=15):
    cands = _candidates(sport)
    res = evaluate(cands, games, grade, is_test, min_n=FIND_TRAIN["n"])
    passed = [r for r in res if r["train"]["n"] >= FIND_TRAIN["n"] and (r["train"]["roi"] or -99) > FIND_TRAIN["roi"]
              and (r["train"]["z"] or 0) >= FIND_TRAIN["z"] and r["test"]["n"] >= 30]
    # Benjamini-Hochberg sobre los p-valores de la PRUEBA de los que pasaron el entrenamiento
    ps = sorted([(_pval(r["test"]["z"]) if (r["test"]["units"] or 0) > 0 else 1.0, i) for i, r in enumerate(passed)])
    m, cut = len(ps), -1
    for k, (p, i) in enumerate(ps, 1):
        if p <= FIND_Q * k / max(1, m): cut = k
    survivors = {i for k, (p, i) in enumerate(ps, 1) if k <= cut}
    for i, r in enumerate(passed):
        r["auto"] = True
        r["verdict"] = "VALIDADO" if i in survivors else ("TENDENCIA" if (r["test"]["units"] or 0) > 0 else "NO SE SOSTUVO")
        r["p_test"] = round(ps[[j for _, j in ps].index(i)][0], 4) if m else None
    passed.sort(key=lambda r: (-(r["verdict"] == "VALIDADO"), -(r["score"] or 0)))
    return dict(tested=len(cands), train_pass=len(passed), survived=len(survivors),
                rule=f"Elegidos con entrenamiento (n ≥ {FIND_TRAIN['n']}, ROI > {FIND_TRAIN['roi']} %, z ≥ {FIND_TRAIN['z']}); "
                     f"validados en prueba con corrección por comparaciones múltiples (Benjamini-Hochberg, q = {int(FIND_Q * 100)} %).",
                systems=[_view(r) for r in passed[:top]], _ids=[r["id"] for r in passed if r["verdict"] == "VALIDADO"])


def _cached_finder(key, compute, max_age=24 * 3600):
    txt, fresh = _cached_text(key, max_age)
    if fresh and txt:
        try: return json.loads(txt)
        except Exception: pass
    res = compute()
    try: _put_text(key, json.dumps(res))
    except Exception: pass
    return res
