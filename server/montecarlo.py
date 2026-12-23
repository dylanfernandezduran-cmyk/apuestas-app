"""Motor Monte Carlo (EXPERIMENTAL · simulación). Nunca genera picks.

Parte del precio sin margen de Pinnacle de ese partido. El laboratorio mostró que ningún modelo propio le gana a ese precio
(experimentos 9-17). Desde ahí simula los mercados derivados que la app no ve con precio propio:
  - Fútbol: distribución completa de marcadores (Dixon-Coles con ρ del experimento 9, ajustada para reproducir el 1X2 de
    Pinnacle) → marcador más probable, ambos anotan, goles por equipo, hándicap asiático con push y medias líneas.
  - NBA / NFL: total y margen del partido ~ normales centradas en el cierre de Pinnacle, con la desviación y la correlación
    MEDIDAS con datos reales (lab/montecarlo_params.py); mitades y 1.er cuarto con su reparto y desviación medidos;
    puntos por equipo = (total ± margen)/2.
Simulaciones por lotes de 10,000 hasta que el error estándar máximo de las probabilidades mostradas sea < 0.25 pp (tope 100,000).
Cada simulación de antes del partido se congela en sim_preds y se califica después (simulación prospectiva).
"""
from __future__ import annotations

import json, math, os, time

import numpy as np

from . import history

PARAMS = os.path.join(os.path.dirname(os.path.dirname(__file__)), "lab", "resultados", "montecarlo_params.json")
G = 11
_P = None


def params():
    global _P
    if _P is None:
        try: _P = json.load(open(PARAMS))
        except Exception: _P = {}
    return _P


def _pin_nv(d):
    for b in ((d.get("market") or {}).get("books") or []):
        if b.get("id") == "pin": return b.get("nv") or {}
    return {}


# ------------------------------------------------------------------ fútbol (exacto: matriz de marcadores)
def _pois(lam):
    k = np.arange(G); out = np.exp(-lam) * lam ** k
    f = 1.0
    for i in range(1, G): f *= i; out[i] /= f
    return out


def _dc(lh, la, rho):
    M = np.outer(_pois(lh), _pois(la))
    M[0, 0] *= 1 - lh * la * rho; M[0, 1] *= 1 + lh * rho; M[1, 0] *= 1 + la * rho; M[1, 1] *= 1 - rho
    M = np.clip(M, 0, None); return M / M.sum()


I, J = np.meshgrid(np.arange(G), np.arange(G), indexing="ij")


def fit_lambdas(ph, pa, rho, total_hint=2.6):
    """λ local y visitante que reproducen P(local) y P(visitante) de Pinnacle (Newton en 2D)."""
    x = np.log(np.array([total_hint * 0.55, total_hint * 0.45]))
    for _ in range(60):
        def f(v):
            M = _dc(math.exp(v[0]), math.exp(v[1]), rho); return np.array([M[I > J].sum() - ph, M[I < J].sum() - pa])
        r = f(x)
        if np.abs(r).max() < 1e-7: break
        Jm = np.zeros((2, 2)); h = 1e-5
        for k in range(2):
            e = np.zeros(2); e[k] = h; Jm[:, k] = (f(x + e) - r) / h
        try: x = x - np.linalg.solve(Jm, r)
        except np.linalg.LinAlgError: return None
        x = np.clip(x, math.log(0.05), math.log(6))
    return math.exp(x[0]), math.exp(x[1])


def _fair(p):
    if p <= 0 or p >= 1: return None
    d = 1 / p; return round((d - 1) * 100) if d >= 2 else round(-100 / (d - 1))


def soccer(d):
    nv = _pin_nv(d); ml = nv.get("ml") or {}
    if not all(k in ml for k in ("home", "draw", "away")): return None
    rho = (params().get("futbol") or {}).get("rho", -0.05)
    lam = fit_lambdas(ml["home"], ml["away"], rho)
    if not lam: return None
    M = _dc(*lam, rho)
    top = sorted(((float(M[i, j]), i, j) for i in range(6) for j in range(6)), reverse=True)[:6]
    D = I - J
    def ah(line):
        halves = [line] if abs(line * 4) % 2 == 0 else [line - 0.25, line + 0.25]
        win = sum(M[D + h > 1e-9].sum() for h in halves) / len(halves); push = sum(M[np.abs(D + h) < 1e-9].sum() for h in halves) / len(halves)
        return dict(linea=line, gana=round(float(win) * 100, 1), devuelve=round(float(push) * 100, 1), pierde=round(float(1 - win - push) * 100, 1),
                    justa=_fair(win / (1 - push)) if 0 < push < 1 else _fair(float(win)))
    tot = nv.get("total") or {}
    over_market = tot.get("over") if tot.get("line") == 2.5 else None
    btts = float(M[(I > 0) & (J > 0)].sum())
    out = dict(tipo="futbol", metodo="exacto (matriz de marcadores)", simulaciones=None,
               lambdas=dict(local=round(lam[0], 3), visitante=round(lam[1], 3)),
               marcadores=[dict(m=f"{i}-{j}", p=round(p * 100, 1)) for p, i, j in top],
               ambos_anotan=dict(si=round(btts * 100, 1), justa=_fair(btts)),
               goles_local={f"más {L}": round(float(M[I > L].sum()) * 100, 1) for L in (0.5, 1.5, 2.5)},
               goles_visitante={f"más {L}": round(float(M[J > L].sum()) * 100, 1) for L in (0.5, 1.5, 2.5)},
               total={f"más {L}": round(float(M[I + J > L].sum()) * 100, 1) for L in (1.5, 2.5, 3.5)},
               handicap=[ah(L) for L in (-1.5, -1.0, -0.75, -0.5, -0.25, 0.0, 0.25, 0.5, 1.0, 1.5)],
               chequeo=dict(mas_2_5_modelo=round(float(M[I + J > 2.5].sum()) * 100, 1), mas_2_5_pinnacle=round(over_market * 100, 1) if over_market else None))
    # hándicap europeo (3 vías, sin devolución): local gana / empata / pierde con la ventaja sumada
    out["sgp"] = dict(lh=round(lam[0], 5), la=round(lam[1], 5), rho=rho)      # para el SGP Lab (cálculo conjunto en el navegador)
    out["handicap_europeo"] = [dict(linea=h, local=round(float(M[D + h > 0].sum()) * 100, 1), empate=round(float(M[D + h == 0].sum()) * 100, 1),
                                    visitante=round(float(M[D + h < 0].sum()) * 100, 1)) for h in (-2, -1, 1, 2)]
    out["porteria_cero"] = dict(local=round(float(M[J == 0].sum()) * 100, 1), visitante=round(float(M[I == 0].sum()) * 100, 1))
    # mitades: cada λ se reparte con la proporción de goles del 1.er tiempo MEDIDA (fut_partido); Poisson independiente por mitad
    sh, n_sh = half_share()
    def half(f):
        A, B = _pois(lam[0] * f), _pois(lam[1] * f); H = np.outer(A, B); H = H / H.sum()
        return dict(local=round(float(H[I > J].sum()) * 100, 1), empate=round(float(H[I == J].sum()) * 100, 1), visitante=round(float(H[I < J].sum()) * 100, 1),
                    total={f"más {L}": round(float(H[I + J > L].sum()) * 100, 1) for L in (0.5, 1.5, 2.5)},
                    handicap={f"local {h:+g}": round(float(H[I - J + h > 0].sum()) * 100, 1) for h in (-0.5, 0.5)}), H
    h1, H1 = half(sh); h2, H2 = half(1 - sh)
    out["mitades"] = dict(reparto_1er_tiempo=round(sh, 3), partidos_medidos=n_sh, primer_tiempo=h1, segundo_tiempo=h2,
                          nota="Reparto por mitad medido en partidos reales de ESPN; cada mitad como Poisson independiente. Derivado de Pinnacle, sin validar.")
    out["congelar"] = [("btts", None, "si", btts), ("cs_home", None, "si", float(M[J == 0].sum())), ("cs_away", None, "si", float(M[I == 0].sum())),
                       ("h2_total", 1.5, "over", float(H2[I + J > 1.5].sum())), ("h2_total", 0.5, "over", float(H2[I + J > 0.5].sum())), ("tt_home", 1.5, "over", float(M[I > 1.5].sum())), ("tt_away", 1.5, "over", float(M[J > 1.5].sum())),
                       ("tt_home", 0.5, "over", float(M[I > 0.5].sum())), ("tt_away", 0.5, "over", float(M[J > 0.5].sum()))]
    cc = corners_cards(d)
    if cc: out["corners_tarjetas"] = cc
    return out


def corners_cards(d):
    """Córners y tarjetas del partido con el MISMO modelo de esquinas.py (binomial negativa por equipo, sin cambios) sobre el
    historial guardado en cc_games: totales, por equipo y hándicap de córners. Sólo lectura: no registra nada.
    None si no hay muestra suficiente o equipos de ligas distintas (la misma regla del módulo)."""
    try:
        from . import esquinas as CC, data
        g = d.get("game") or {}
        h, a = g.get("home") or {}, g.get("away") or {}
        st = data.parse_dt(g.get("date"))
        if not (h.get("id") and a.get("id") and st): return None
        sts = int(st.timestamp())
        hh, ha = CC.stored_history(h["id"], sts), CC.stored_history(a["id"], sts)
        mh, ma = CC.main_comp(hh), CC.main_comp(ha)
        if mh and ma and mh != ma and not str(g.get("league", "")).startswith("uefa."): return None
        mdl = CC.model_game(hh, ha, CC.league_base(sts))
        if not mdl: return None
    except Exception:
        return None
    def block(kind, lines, tlines):
        m = mdl[kind]; pt, ph, pa = m["pmf_total"], m["pmf_home"], m["pmf_away"]
        o = dict(media_local=m["mu_home"], media_visitante=m["mu_away"],
                 total={f"más {L}": round(CC.p_over(pt, L) * 100, 1) for L in lines},
                 local={f"más {L}": round(CC.p_over(ph, L) * 100, 1) for L in tlines},
                 visitante={f"más {L}": round(CC.p_over(pa, L) * 100, 1) for L in tlines})
        if kind == "corners":    # hándicap: diferencia local − visitante con las dos distribuciones (independientes)
            P = np.outer(ph, pa); K = np.arange(len(ph))[:, None] - np.arange(len(pa))[None, :]
            o["handicap"] = [dict(linea=hc, local=round(float(P[K + hc > 0].sum()) * 100, 1), visitante=round(float(P[K + hc < 0].sum()) * 100, 1))
                             for hc in (-2.5, -1.5, -0.5, 0.5, 1.5)]
        return o
    return dict(corners=block("corners", (7.5, 8.5, 9.5, 10.5, 11.5), (3.5, 4.5, 5.5)),
                tarjetas=block("cards", (2.5, 3.5, 4.5, 5.5), (0.5, 1.5, 2.5)),
                muestra=dict(local=len(hh), visitante=len(ha)),
                nota="Modelo propio de córners y tarjetas (cc-v1, en seguimiento contra Pinnacle; aún sin validar). Tarjetas: amarilla = 1, roja = 2.")


def half_share(min_n=200, default=0.45):
    """Proporción de goles del 1.er tiempo en partidos guardados (fut_partido). Con menos de `min_n` partidos se usa 0.45."""
    try:
        with history._lock:
            c = history._open()
            r = c.execute("SELECT COUNT(*), SUM(hg1+ag1), SUM(hg+ag) FROM fut_partido").fetchone()
        if r and r[0] >= min_n and r[2]: return r[1] / r[2], int(r[0])
    except Exception:
        pass
    return default, 0


# ------------------------------------------------------------------ NBA / NFL (Monte Carlo con convergencia)
def _converge(sampler, probs_of, seed, batch=10000, cap=100000, tol=0.0025):
    rng = np.random.default_rng(seed); acc = None; n = 0
    while True:
        x = sampler(rng, batch); p = probs_of(x)
        acc = p * batch if acc is None else acc + p * batch; n += batch
        m = acc / n; se = float(np.sqrt(np.clip(m * (1 - m), 0, None) / n).max())
        if se < tol or n >= cap: return m, n, se


def _td_rate():
    try:
        return json.load(open(os.path.join(os.path.dirname(PARAMS), "nfl_extra.json")))["td_equipo"]["a_td_por_punto"]
    except Exception:
        return None


def us(d, league):
    P = params().get(league)
    if not P: return None
    nv = _pin_nv(d); tot = (nv.get("total") or {}).get("line"); sp = (nv.get("spread") or {}).get("line")
    if tot is None or sp is None: return None
    mu_m = -float(sp)            # línea del local −x = favorito por x → margen esperado +x
    sd_t, sd_m, c = P["sd_total"], P["sd_margen"], P["corr"]
    per = P["periodos"]; sh = per["reparto"]
    half = lambda x: math.floor(x) + 0.5                      # media línea: sin devolución
    lines = dict(total=float(tot), h1=half(tot * (sh[0] + sh[1])), q1=half(tot * sh[0]), tt_home=half((tot + mu_m) / 2), tt_away=half((tot - mu_m) / 2))
    def sampler(rng, n):
        z1 = rng.standard_normal(n); z2 = c * z1 + math.sqrt(1 - c * c) * rng.standard_normal(n)
        # incertidumbre de parámetros: las desviaciones se midieron con n partidos; cada simulación usa una desviación
        # sacada de su distribución de muestreo (σ̂·√(χ²ₙ₋₁/(n−1))) en vez de tratarlas como exactas
        k = max(int(P.get("n") or 100) - 1, 10)
        st_ = sd_t * np.sqrt(rng.chisquare(k, n) / k); sm_ = sd_m * np.sqrt(rng.chisquare(k, n) / k)
        T = tot + st_ * z1; Mg = mu_m + sm_ * z2
        H1 = tot * (sh[0] + sh[1]) + per["sd_h1_total"] * rng.standard_normal(n)
        Q1 = tot * sh[0] + per["sd_q1_total"] * rng.standard_normal(n)
        H1m = mu_m * (sh[0] + sh[1]) + per["sd_h1_margen"] * rng.standard_normal(n)
        return dict(T=T, M=Mg, H1=H1, Q1=Q1, H1m=H1m, home=(T + Mg) / 2, away=(T - Mg) / 2)
    def probs_of(x):
        return np.array([(x["home"] > lines["tt_home"]).mean(), (x["away"] > lines["tt_away"]).mean(), (x["H1"] > lines["h1"]).mean(),
                         (x["Q1"] > lines["q1"]).mean(), (x["H1m"] > 0).mean(), (x["T"] > lines["total"]).mean()])
    seed = abs(hash((league, str((d.get("game") or {}).get("id"))))) % (2 ** 32)
    m, n, se = _converge(sampler, probs_of, seed)
    names = [("Puntos local", f"más de {lines['tt_home']}"), ("Puntos visitante", f"más de {lines['tt_away']}"), ("1.ª mitad · total", f"más de {lines['h1']}"),
             ("1.er cuarto · total", f"más de {lines['q1']}"), ("1.ª mitad · margen del local", "más de 0"), ("Total del partido (chequeo)", f"más de {lines['total']}")]
    mk = [dict(nombre=a, linea=b, p=round(float(p) * 100, 1), justa=_fair(float(p))) for (a, b), p in zip(names, m)]
    # riesgo de partido desequilibrado (los titulares juegan menos minutos): P(|margen| ≥ 15 en NBA / ≥ 17 en NFL)
    big = 15 if league == "nba" else 17
    p_big = 0.5 * math.erfc((big - mu_m) / (sd_m * math.sqrt(2))) + 0.5 * math.erfc((big + mu_m) / (sd_m * math.sqrt(2)))
    mk.append(dict(nombre="Partido desequilibrado", linea=f"diferencia final de {big}+ puntos", p=round(p_big * 100, 1), justa=None))
    # NFL: touchdowns por equipo ~ Poisson(a × puntos implícitos), a medido en 2024 (exp. 18, mejora +3.8 % vs la media de la liga)
    if league == "nfl":
        a = _td_rate()
        if a:
            for nm, pts in (("local", (tot + mu_m) / 2), ("visitante", (tot - mu_m) / 2)):
                lam = a * pts
                for k in (2, 3, 4):
                    p_k = 1 - sum(math.exp(-lam) * lam ** i / math.factorial(i) for i in range(k))
                    mk.append(dict(nombre=f"TD del {nm}", linea=f"{k} o más", p=round(p_k * 100, 1), justa=_fair(p_k)))
    # 2.º, 3.º y 4.º cuarto: total y margen ~ normales con su parte del total y su desviación MEDIDAS (lab/montecarlo_params.py)
    for k, nm in ((1, "2.º cuarto"), (2, "3.er cuarto"), (3, "4.º cuarto")):
        sdt, sdm = per.get(f"sd_q{k + 1}_total"), per.get(f"sd_q{k + 1}_margen")
        if sdt is None or sdm is None: continue
        mt, mm = tot * sh[k], mu_m * sh[k]; ln = half(mt)
        p_over = 0.5 * math.erfc((ln - mt) / (sdt * math.sqrt(2)))
        p_home = 0.5 * math.erfc((0 - mm) / (sdm * math.sqrt(2)))
        mk.append(dict(nombre=f"{nm} · total", linea=f"más de {ln}", p=round(p_over * 100, 1), justa=_fair(p_over)))
        mk.append(dict(nombre=f"{nm} · gana el local", linea="sin empate", p=round(p_home * 100, 1), justa=_fair(p_home)))
    out = dict(tipo=league, metodo="Monte Carlo", simulaciones=n, error_estandar_max_pp=round(se * 100, 2),
               mercados=mk,
               parametros=dict(sd_total=sd_t, sd_margen=sd_m, muestra=P.get("n"), incertidumbre="desviaciones re-muestreadas según su n (χ²)"))
    out["congelar"] = [("tt_home", lines["tt_home"], "over", float(m[0])), ("tt_away", lines["tt_away"], "over", float(m[1]))]
    out["sgp"] = dict(tot=float(tot), mu_m=mu_m, sd_t=sd_t, sd_m=sd_m, corr=c, spread=float(sp), tt_home=lines["tt_home"], tt_away=lines["tt_away"])
    return out


def for_game(d):
    g = d.get("game") or {}
    try:
        if d.get("kind") == "team" and g.get("league") not in ("nba", "nfl", "nhl") and (g.get("sport") in (None, "futbol", "soccer")):
            s = soccer(d)
        elif g.get("league") in ("nba", "nfl"):
            s = us(d, g["league"])
        else:
            s = None
    except Exception:
        s = None
    if s:
        s["aviso"] = "EXPERIMENTAL · simulación derivada del precio de Pinnacle. No es pick: sirve para ver precios justos de mercados derivados."
    return s


# ------------------------------------------------------------------ congelar y calificar (simulación prospectiva)
def _c():
    c = history._open()
    if c is None: return None
    c.execute("""CREATE TABLE IF NOT EXISTS sim_preds(league TEXT, eid TEXT, market TEXT, line REAL, side TEXT, p REAL, ts INTEGER, start_ts INTEGER,
                 result INTEGER, PRIMARY KEY(league, eid, market, line, side))""")
    return c


def log(d, s, now=None):
    if not s or not s.get("congelar"): return 0
    g = d.get("game") or {}
    from .data import parse_dt
    st = parse_dt(g.get("date")); now = int(now or time.time())
    st = st.timestamp() if hasattr(st, "timestamp") else st
    if not st or now >= st: return 0
    rows = [(g.get("league"), str(g.get("id")), mk, -1 if ln is None else ln, side, round(p, 5), now, int(st)) for mk, ln, side, p in s["congelar"]]
    with history._lock:
        c = _c()
        if c is None: return 0
        c.executemany("""INSERT INTO sim_preds(league, eid, market, line, side, p, ts, start_ts) VALUES(?,?,?,?,?,?,?,?)
                         ON CONFLICT(league, eid, market, line, side) DO UPDATE SET p=excluded.p, ts=excluded.ts""", rows)
        c.commit()
    return len(rows)


def evaluate():
    """Califica con los marcadores finales guardados y resume Brier y calibración por mercado."""
    with history._lock:
        c = _c()
        if c is None: return {}
        rows = c.execute("""SELECT s.market, s.line, s.side, s.p, p.final_home, p.final_away FROM sim_preds s JOIN predictions p
                            ON p.league=s.league AND p.eid=s.eid WHERE p.status='GRADED' AND p.final_home IS NOT NULL AND s.ts < s.start_ts""").fetchall()
    out = {}
    for mk, line, side, p, fh, fa in rows:
        if mk == "btts": y = int(fh > 0 and fa > 0)
        elif mk == "cs_home": y = int(fa == 0)
        elif mk == "cs_away": y = int(fh == 0)
        elif mk == "tt_home": y = int(fh > line) if fh != line else None
        elif mk == "tt_away": y = int(fa > line) if fa != line else None
        else: continue
        if y is None: continue
        out.setdefault(mk, []).append((p, y))
    res = {}
    for mk, v in out.items():
        a = np.array(v, float)
        res[mk] = dict(n=len(a), brier=round(float(((a[:, 0] - a[:, 1]) ** 2).mean()), 4), pred=round(float(a[:, 0].mean()) * 100, 1), real=round(float(a[:, 1].mean()) * 100, 1))
    return res


# ------------------------------------------------------------------ SGP Lab: patas de jugador de fútbol (T125, experimental)
_LIFT_FILE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "lab", "resultados", "jugador_equipo.json")
# pares del exp. 26 -> (pata del jugador, pata del equipo/partido en el SGP Lab, relativa al equipo del jugador)
_LIFT_PAIRS = {"jugador anota + equipo anota 2+": ("anota", "tt2"), "jugador anota + equipo gana": ("anota", "gana"),
               "jugador anota + partido 3+ goles": ("anota", "over25"), "jugador remata 2+ + equipo anota 2+": ("rem2", "tt2"),
               "jugador remata 2+ + equipo gana": ("rem2", "gana"), "jugador remata 2+ + partido 3+ goles": ("rem2", "over25")}


def sgp_lifts():
    """Lifts medidos en el entrenamiento del exp. 26 (sólo los pares aceptados; los demás se multiplican y se dice)."""
    try:
        J = json.load(open(_LIFT_FILE, encoding="utf-8")).get("pares") or {}
    except Exception:
        return {}
    out = {}
    for name, (pl, tm) in _LIFT_PAIRS.items():
        x = J.get(name)
        if x and x.get("lift_entrena") is not None:
            out[f"{pl}|{tm}"] = dict(lift=x["lift_entrena"], acepta=bool(x.get("acepta")), lift_prueba=x.get("lift_prueba"))
    return out


def sgp_players(fj, top=4):
    """Patas de jugador para el SGP Lab desde la proyección de futbol_jugadores (sin portero): P(anota) del modelo M3 y
    P(remata 2+) = P(remates > 1.5) con la binomial negativa del modelo de remates. Los `top` con más P(anota) por equipo."""
    if not fj: return None
    from .futbol_jugadores import nb_sf
    out = []
    for side in ("home", "away"):
        L = []
        for p in ((fj.get("equipos") or {}).get(side) or {}).get("jugadores") or []:
            g, sh = p.get("p_gol"), (p.get("stats") or {}).get("shots")
            if not g or not sh: continue
            L.append(dict(nombre=p.get("name"), lado=side, anota=g["p"], rem2=round(nb_sf(1.5, sh["mu"], sh.get("r")), 4),
                          alineacion=p.get("alineacion")))
        out += sorted(L, key=lambda x: -x["anota"])[:top]
    lifts = sgp_lifts()
    if not out or not lifts: return None
    return dict(jugadores=out, lifts=lifts, fuente="exp. 26 (lab/jugador_equipo.py) · modelos de jugador del exp. 14",
                nota="Experimental: las probabilidades de jugador salen de modelos propios que no se han validado contra precios.")
