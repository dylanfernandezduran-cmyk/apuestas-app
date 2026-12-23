"""Modelo por jugador: proyección de una estadística y probabilidad de pasar la línea.
  · Baloncesto: ritmo por minuto (últimos 10 pesan 60%, últimos 20 el 40%) × minutos esperados
    (minutos proyectados de RotoWire si existen; si no, su promedio reciente de minutos).
  · Resto: promedio ponderado de los últimos 10 y 20 juegos.
  · Distribución: conteos chicos (triples, asistencias, tiros, goles, recepciones, TD...) con binomial negativa
    (varianza real del jugador, mínimo la de Poisson); el resto con normal y corrección de continuidad.
Se usa para CONFIRMAR o descartar un precio, no para inventar líneas."""
import math
from . import props as P
from .config import LEAGUES

COUNT_KEYS = {"fg3", "ast", "stl", "blk", "sb", "reb", "goals", "goals2", "goals3", "shots", "pts_nhl", "rec", "rush_att", "pass_td", "int", "td", "td2",
              "pass_cmp", "pass_att", "hits", "runs", "rbi", "hr", "p_k", "p_bb", "p_er", "sot", "cards", "fouls", "fouls_won"}
MIN_GAMES = 6


def _mean(v):
    return sum(v) / len(v) if v else None


def _sd(v):
    if len(v) < 2: return None
    m = _mean(v)
    return math.sqrt(sum((x - m) ** 2 for x in v) / (len(v) - 1))


def _minutes(s):
    v = s.get("minutes")
    try:
        return float(str(v).split(":")[0]) if v not in (None, "", "-") else None
    except Exception:
        return None


def project(fam, key, games, minutes_proj=None):
    """games: bitácora (más reciente primero). -> dict(mu, sd, n, kind, note) o None."""
    vals, mins = [], []
    for g in games[:20]:
        v = P.stat_value(fam, key, g["s"])
        if v is None: continue
        m = _minutes(g["s"]) if fam == "basketball" else None
        if fam == "basketball" and (m is None or m < 6): continue      # no jugó de verdad (o salió lesionado al inicio)
        vals.append(v); mins.append(m)
    if len(vals) < MIN_GAMES: return None
    v10, v20 = vals[:10], vals
    note = None
    if fam == "basketball":
        r10 = sum(v10) / sum(mins[:10]); r20 = sum(v20) / sum(mins)
        rate = 0.6 * r10 + 0.4 * r20
        m_exp = minutes_proj if minutes_proj else (0.6 * _mean(mins[:10]) + 0.4 * _mean(mins))
        if minutes_proj:
            note = f"{minutes_proj:.0f} min proyectados (RotoWire) vs {_mean(mins[:10]):.0f} de promedio"
        mu = rate * m_exp
        per = [x / m for x, m in zip(vals, mins)]
        sd = (_sd([p * m_exp for p in per]) or 0)
    else:
        mu = 0.6 * _mean(v10) + 0.4 * _mean(v20)
        sd = _sd(v20) or 0
    kind = "count" if (key in COUNT_KEYS or fam == "hockey") and mu < 12 else "normal"
    if kind == "normal":
        sd = max(sd, 0.18 * mu, 1.0)
    return dict(mu=round(mu, 2), sd=round(sd, 2), n=len(vals), kind=kind, note=note, avg10=round(_mean(v10), 2))


def _nb_cdf(k, mu, var):
    """P(X <= k) binomial negativa con media mu y varianza var (var > mu); Poisson si var <= mu."""
    if k < 0: return 0.0
    if var <= mu * 1.0001:
        t, s = math.exp(-mu), 0.0
        for i in range(int(k) + 1):
            s += t; t *= mu / (i + 1)
        return min(1.0, s)
    r = mu * mu / (var - mu); p = r / (r + mu)
    t = p ** r; s = t
    for i in range(1, int(k) + 1):
        t *= (i + r - 1) / i * (1 - p); s += t
    return min(1.0, s)


def p_over(proj, line):
    """Probabilidad de que el valor supere `line` (líneas x.5; si es entera, el empate se reparte fuera)."""
    if not proj: return None
    if proj.get("kind") == "especializado":       # fútbol: binomial negativa del modelo especializado (o Poisson equivalente)
        from .futbol_jugadores import nb_sf
        return nb_sf(line, proj["mu"], proj.get("r")) if proj.get("mu") else None
    mu, sd = proj["mu"], proj["sd"]
    if proj["kind"] == "count":
        var = max(mu * 1.05, sd * sd)
        k = math.floor(line)
        if abs(line - k) < 1e-9:              # línea entera: P(> línea) / (1 - P(= línea))
            pe = _nb_cdf(k, mu, var) - _nb_cdf(k - 1, mu, var)
            po = 1 - _nb_cdf(k, mu, var)
            return po / (1 - pe) if pe < 1 else None
        return 1 - _nb_cdf(k, mu, var)
    z = (line - mu) / sd
    return 0.5 * math.erfc(z / math.sqrt(2))


async def model_for(league, aid, key, line, minutes_proj=None, eid=None):
    fam = LEAGUES[league]["family"]
    if fam == "soccer" and eid is not None and line is not None:
        sp = await soccer_specialized(league, eid, aid, key, line)
        if sp: return sp
    try:
        games = await P.gamelog(league, aid)
    except Exception:
        return None
    pr = project(fam, key, games or [], minutes_proj)
    if not pr: return None
    po = p_over(pr, line)
    pr["p_over"] = None if po is None else round(po, 4)
    vals = [P.stat_value(fam, key, g["s"]) for g in (games or [])[:10]]
    pr["hit10"] = P.hit_stats(vals, line, "over", 10)
    return pr


async def soccer_specialized(league, eid, aid, key, line):
    """Fútbol: modelo especializado del laboratorio (server/futbol_jugadores.py) cuando existe para esa estadística y el
    jugador tiene historial. Sustituye al genérico (promedio de 10/20). Queda registrado antes del partido (fj_preds)."""
    from . import futbol_jugadores as FJ
    from . import data
    if key not in FJ.PROP_KEY: return None
    try:
        games = await data.list_games(league)
        if isinstance(games, tuple): games = games[0]
        g = next((x for x in games or [] if str(x.get("id")) == str(eid)), None)
        if not g: return None
        st = data.parse_dt(g.get("date"))
        st_ts = int(st.timestamp()) if st else None
        H = FJ._history(aid, st_ts or 2 ** 31)
        if not H: return None
        tid = H[-1][11]
        side = "home" if str(tid) == str(g["home"]["id"]) else "away" if str(tid) == str(g["away"]["id"]) else None
        if side is None: return None
        opp = g["away"]["id"] if side == "home" else g["home"]["id"]
        lu = FJ._lineup(league, eid, tid)
        starter = (str(aid) in lu) if lu is not None else None
        pr = FJ.project_player(aid, opp, side == "home", st_ts, starter=starter)
        r = FJ.prob(pr, key, line)
        if not r: return None
        try: FJ.log(league, eid, st_ts, aid, None, key, line, r)
        except Exception: pass
        if FJ.PROP_KEY[key] == "shots":      # T107: fj-bayes-v1 en la misma línea real (en papel; p_base = modelo actual)
            try:
                from . import experimentos as EXP
                EXP.log_fj_bayes_line(league, eid, st_ts, aid, None, line, p_base=r["p_over"])
            except Exception: pass
        import math as _m
        mu = r.get("mu") if r.get("mu") is not None else (-_m.log(max(1e-9, 1 - r["p_over"])) if line < 1 else None)
        return dict(mu=mu, r=(pr["stats"].get(FJ.PROP_KEY[key], {}).get("r") if r.get("mu") is not None else None), sd=None, p_over=r["p_over"], n=pr["apariciones"], kind="especializado", modelo=r["modelo"], validado=r["validado"],
                    alineacion=pr["alineacion"], minutos=pr["minutos_proyectados"], version=FJ.VERSION,
                    note=(f"Modelo especializado {r['modelo']} (laboratorio, exp. 14)" + (" con alineación confirmada" if pr["alineacion"] is not None else "")
                          + ("" if r["validado"] else " · EXPERIMENTAL: no superó al modelo simple") + ". En simulación: aún sin validar contra precios."))
    except Exception:
        return None
