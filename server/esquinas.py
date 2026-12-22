"""NRNM Corners & Cards (fútbol). Módulo INDEPENDIENTE del motor de picks: mide antes de publicar.

Qué hace, todo con datos reales:
- Precio justo: Pinnacle (guest API) publica córners y tarjetas («Bookings») como matchups hijos del partido: total, hándicap y
  total por equipo. Se usa la línea principal (no alternas) a juego completo, sin el margen (devig proporcional).
- Estadísticas: ESPN (boxscore de cada partido terminado del equipo, en todas sus competiciones oficiales): córners ganados,
  amarillas y rojas. Se guardan compactas en la tabla `cc_games` (nunca se vuelve a pedir un partido ya guardado).
- Modelo base: binomial negativa por equipo. Media = promedio de la liga × fuerza ofensiva del equipo × «concede» del rival,
  ambas encogidas hacia 1 (k=6 partidos) y con el sesgo local/visitante medido en la propia muestra. Dispersión medida en la muestra.
- Registro congelado (`cc_preds`): la primera vez que se ve cada línea en las 24 h previas; luego sólo se actualiza la
  probabilidad de Pinnacle de cierre. Se califica con el boxscore real de ESPN.
- Validación: Brier del modelo vs. Brier de Pinnacle sobre los mismos partidos, calibración por deciles, y acierto cuando el
  modelo se separa de Pinnacle ≥ 5 pp. NADA se publica como pick con valor: no hay precio gratis de otra casa para estos mercados.

Tarjetas: regla de Pinnacle/mercado (amarilla = 1, roja = 2). ESPN no distingue la roja por doble amarilla, así que los partidos
con roja se ANULAN para la validación de tarjetas (nunca se califica con un dato dudoso). Sin árbitro (ESPN no lo publica)."""
from __future__ import annotations

import asyncio, json, math, re, time
from datetime import datetime, timezone, timedelta

from . import history
from .cache import get_json
from .config import ESPN, LEAGUES
from .odds import am_to_prob, devig

LEAGUES_CC = ("eng.1", "esp.1", "ita.1", "ger.1", "fra.1", "mex.1", "usa.1", "uefa.champions", "uefa.europa", "uefa.europa.conf")
SKIP_COMP = re.compile(r"friendly|charity|super_cup|supercopa|community", re.I)
N_GAMES = 12          # últimos partidos por equipo
MIN_GAMES = 6         # menos que esto: no hay modelo (no se fuerza)
SHRINK_K = 6.0
WINDOW_H = 24         # se registra en las 24 h previas al inicio
MIN_N_VERDICT = 150   # criterio del plan: mínimo de predicciones calificadas antes de evaluar
KINDS = {"corners": "Córners", "cards": "Tarjetas"}
MKTS = {"total": "Total", "tt_home": "Local", "tt_away": "Visitante", "hcp": "Hándicap local"}


# ------------------------------------------------------------------ distribución
def nb_pmf(mu, phi, kmax=40):
    """Binomial negativa con media mu y varianza phi·mu (phi>1). Si phi≤1.02 cae a Poisson."""
    mu = max(mu, 1e-6)
    if phi <= 1.02:
        p = [math.exp(-mu)]
        for k in range(1, kmax + 1): p.append(p[-1] * mu / k)
        return p
    r = mu / (phi - 1.0); q = r / (r + mu)          # p de éxito
    p = [q ** r]
    for k in range(1, kmax + 1): p.append(p[-1] * (k - 1 + r) / k * (1 - q))
    return p


def conv(a, b):
    out = [0.0] * (len(a) + len(b) - 1)
    for i, x in enumerate(a):
        if x < 1e-12: continue
        for j, y in enumerate(b): out[i + j] += x * y
    return out


def p_over(pmf, line):
    """P(más de `line`) condicionada a que no haya push (líneas enteras), como liquida el mercado."""
    over = sum(p for k, p in enumerate(pmf) if k > line + 1e-9)
    push = pmf[int(line)] if abs(line - round(line)) < 1e-9 and int(line) < len(pmf) else 0.0
    den = 1.0 - push
    return over / den if den > 1e-9 else None


# ------------------------------------------------------------------ base de datos
def _db():
    c = history._open()
    if c is None: return None
    c.execute("""CREATE TABLE IF NOT EXISTS cc_games(eid TEXT, team_id TEXT, comp TEXT, ts INTEGER, home INTEGER,
                 corners_for INTEGER, corners_against INTEGER, yc_for INTEGER, rc_for INTEGER, yc_against INTEGER, rc_against INTEGER,
                 PRIMARY KEY(eid, team_id))""")
    c.execute("CREATE INDEX IF NOT EXISTS ix_ccg_team ON cc_games(team_id, ts)")
    c.execute("""CREATE TABLE IF NOT EXISTS cc_preds(id INTEGER PRIMARY KEY AUTOINCREMENT, league TEXT, eid TEXT, start_ts INTEGER,
                 home TEXT, away TEXT, kind TEXT, mkt TEXT, line REAL, p_model REAL, mu REAL, p_pin REAL, over_price INTEGER, under_price INTEGER,
                 close_p REAL, n_home INTEGER, n_away INTEGER, created_at INTEGER, status TEXT DEFAULT 'PENDIENTE', actual REAL, result TEXT,
                 graded_at INTEGER, note TEXT, UNIQUE(league, eid, kind, mkt))""")
    # versión del modelo en cada registro (Fase 10): lo anterior al 22-dic es cc-v1; el hándicap empezó con el PR #70
    try: c.execute("ALTER TABLE cc_preds ADD COLUMN version TEXT")
    except Exception: pass
    c.execute("UPDATE cc_preds SET version=CASE WHEN mkt='hcp' THEN 'cc-hcp-#70' ELSE 'cc-v1' END WHERE version IS NULL")
    return c


def _stat(stats, name):
    for s in stats or []:
        if s.get("name") == name:
            try: return int(float(s.get("displayValue")))
            except (TypeError, ValueError): return None
    return None


def parse_box(summ):
    """{team_id: dict(corners, yc, rc, home)} desde el summary de ESPN; None si falta algo (no se inventa)."""
    teams = ((summ or {}).get("boxscore") or {}).get("teams") or []
    comp = (((summ or {}).get("header") or {}).get("competitions") or [{}])[0]
    ha = {str(c.get("id") or (c.get("team") or {}).get("id")): c.get("homeAway") for c in comp.get("competitors") or []}
    out = {}
    for t in teams:
        tid = str((t.get("team") or {}).get("id"))
        st = t.get("statistics") or []
        cr, yc, rc = _stat(st, "wonCorners"), _stat(st, "yellowCards"), _stat(st, "redCards")
        if cr is None or yc is None or rc is None: return None
        out[tid] = dict(corners=cr, yc=yc, rc=rc, home=1 if ha.get(tid) == "home" else 0)
    return out if len(out) == 2 else None


async def _summary(comp, eid):
    """Summary de ESPN. Sus números quedan en cc_games, así que se saca de la caché HTTP en cuanto se lee: si no, cientos de
    resúmenes (100-300 KB cada uno) desplazarían de la caché persistente (tope 8 MB) a los momios y demás datos del build."""
    from . import cache as HC
    url, params = f"{ESPN}/soccer/{comp}/summary", {"event": eid}
    d = await get_json(url, ttl=600, params=params)
    try: HC._store.pop(HC._key(url, params), None)
    except Exception: pass
    return d


def stored_history(tid, before_ts):
    with history._lock:
        c = _db()
        rows = c.execute("SELECT ts, home, corners_for, corners_against, yc_for, rc_for, yc_against, rc_against, comp FROM cc_games "
                         "WHERE team_id=? AND ts<? ORDER BY ts DESC LIMIT ?", (str(tid), before_ts, N_GAMES)).fetchall() if c else []
    return [dict(ts=r[0], home=r[1], cf=r[2], ca=r[3], kf=r[4] + 2 * r[5], ka=r[6] + 2 * r[7], comp=r[8]) for r in rows]


async def team_history(tid, before_ts, sem, league=None):
    """Últimos N_GAMES partidos oficiales terminados del equipo (antes de `before_ts`), guardados en cc_games.
    ESPN a veces devuelve vacío el calendario «all» (p. ej. Bayern): entonces se usa el de la liga del partido."""
    sch = await get_json(f"{ESPN}/soccer/all/teams/{tid}/schedule", ttl=3 * 3600)
    if not (sch or {}).get("events") and league:
        sch = await get_json(f"{ESPN}/soccer/{league}/teams/{tid}/schedule", ttl=3 * 3600)
    evs = []
    for e in (sch or {}).get("events") or []:
        comp = ((e.get("league") or {}).get("slug") or league or "")
        st = (((e.get("competitions") or [{}])[0].get("status") or {}).get("type") or {})
        if not st.get("completed") or not comp or SKIP_COMP.search(comp): continue
        try: ts = int(datetime.fromisoformat(e["date"].replace("Z", "+00:00")).timestamp())
        except Exception: continue
        if ts < before_ts: evs.append((ts, str(e["id"]), comp))
    evs.sort(reverse=True); evs = evs[:N_GAMES]
    with history._lock:
        c = _db()
        have = {r[0] for r in c.execute(f"SELECT eid FROM cc_games WHERE team_id=? AND eid IN ({','.join('?' * len(evs)) or 'NULL'})",
                                        (str(tid), *[e[1] for e in evs]))} if c and evs else set()
    need = [e for e in evs if e[1] not in have]

    async def one(ts, eid, comp):
        async with sem:
            box = parse_box(await _summary(comp, eid))
        if not box or str(tid) not in box: return
        me = box[str(tid)]; op = next(v for k, v in box.items() if k != str(tid))
        with history._lock:
            c = _db()
            for team, a, b in ((str(tid), me, op), (next(k for k in box if k != str(tid)), op, me)):
                c.execute("INSERT OR IGNORE INTO cc_games VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                          (eid, team, comp, ts, a["home"], a["corners"], b["corners"], a["yc"], a["rc"], b["yc"], b["rc"]))
            c.commit()
    await asyncio.gather(*[one(*e) for e in need])
    return stored_history(tid, before_ts)


def main_comp(hist):
    """Competición doméstica principal del equipo en su muestra (las UEFA no cuentan)."""
    from collections import Counter
    c = Counter(x["comp"] for x in hist if x.get("comp") and not x["comp"].startswith("uefa."))
    return c.most_common(1)[0][0] if c else None


# ------------------------------------------------------------------ modelo
def league_base(before_ts):
    """Promedios y dispersión medidos en TODA la muestra guardada (sólo partidos anteriores: sin mirar el futuro)."""
    with history._lock:
        c = _db()
        rows = c.execute("SELECT home, corners_for, yc_for + 2*rc_for FROM cc_games WHERE ts<?", (before_ts,)).fetchall() if c else []
    if len(rows) < 60: return None
    def mv(xs):
        m = sum(xs) / len(xs); v = sum((x - m) ** 2 for x in xs) / max(1, len(xs) - 1); return m, v
    out = {}
    for key, idx in (("corners", 1), ("cards", 2)):
        allm, allv = mv([r[idx] for r in rows])
        hm, _ = mv([r[idx] for r in rows if r[0] == 1] or [allm]); am, _ = mv([r[idx] for r in rows if r[0] == 0] or [allm])
        out[key] = dict(mean=allm, home=hm / allm if allm else 1.0, away=am / allm if allm else 1.0, phi=max(1.0, min(3.0, allv / allm if allm else 1.0)))
    out["n"] = len(rows)
    return out


def _strength(xs, mean):
    n = len(xs)
    if not n or not mean: return 1.0
    raw = (sum(xs) / n) / mean
    w = n / (n + SHRINK_K)
    return w * raw + (1 - w) * 1.0


def model_game(hh, ha, base):
    """Medias y distribuciones de córners y tarjetas para local y visitante. None si no hay muestra suficiente."""
    if not base or len(hh) < MIN_GAMES or len(ha) < MIN_GAMES: return None
    out = {}
    for kind, f, a in (("corners", "cf", "ca"), ("cards", "kf", "ka")):
        b = base[kind]; m = b["mean"]
        mu_h = m * b["home"] * _strength([x[f] for x in hh], m) * _strength([x[a] for x in ha], m)
        mu_a = m * b["away"] * _strength([x[f] for x in ha], m) * _strength([x[a] for x in hh], m)
        ph, pa = nb_pmf(mu_h, b["phi"]), nb_pmf(mu_a, b["phi"])
        out[kind] = dict(mu_home=round(mu_h, 2), mu_away=round(mu_a, 2), pmf_home=ph, pmf_away=pa, pmf_total=conv(ph, pa))
    return out


# ------------------------------------------------------------------ Pinnacle
def pin_children(matchups, markets):
    """{parentId: {'corners'|'cards': {'total'|'tt_home'|'tt_away': dict(line, over, under)}}} con la línea PRINCIPAL a juego completo."""
    kind_of = {}
    for m in matchups or []:
        if m.get("type") != "matchup" or not m.get("parentId"): continue
        names = " ".join(p.get("name", "") for p in m.get("participants") or [])
        k = "corners" if "(Corners)" in names else "cards" if "(Bookings)" in names else None
        if k: kind_of[m["id"]] = (m["parentId"], k)
    out = {}
    for q in markets or []:
        mid = q.get("matchupId")
        if mid not in kind_of or q.get("period") != 0 or q.get("isAlternate") or q.get("status") != "open": continue
        typ = q.get("type"); side = q.get("side")
        mk = "total" if typ == "total" else f"tt_{side}" if typ == "team_total" and side in ("home", "away") else "hcp" if typ == "spread" else None
        if not mk: continue
        pr = {p.get("designation"): p for p in q.get("prices") or []}
        parent, kind = kind_of[mid]
        if mk == "hcp":   # hándicap: «over» = cubre el local de Pinnacle (con su línea), «under» = cubre el visitante
            if "home" not in pr or "away" not in pr or pr["home"].get("points") is None: continue
            out.setdefault(parent, {}).setdefault(kind, {})[mk] = dict(line=float(pr["home"]["points"]), over=int(pr["home"]["price"]), under=int(pr["away"]["price"]))
            continue
        if "over" not in pr or "under" not in pr or pr["over"].get("points") is None: continue
        out.setdefault(parent, {}).setdefault(kind, {})[mk] = dict(line=float(pr["over"]["points"]), over=int(pr["over"]["price"]), under=int(pr["under"]["price"]))
    return out


async def pin_league(league):
    from . import market as MK
    if not MK.PIN_ON or MK.PIN_SPORT.get(league) != 29: return []
    ls = await MK._pin_get("/sports/29/leagues?all=false", MK.odds_ttl(3600)) or []
    out = []
    for lid in MK.pin_league_ids(ls, MK.pin_wanted_names(league)):
        ms, ks = await asyncio.gather(MK._pin_get(f"/leagues/{lid}/matchups", MK.odds_ttl(240)), MK._pin_get(f"/leagues/{lid}/markets/straight", MK.odds_ttl(240)))
        kids = pin_children(ms, ks)
        for m in ms or []:
            if m.get("type") != "matchup" or m.get("parentId") or m["id"] not in kids: continue
            ps = {p.get("alignment"): p.get("name") for p in m.get("participants") or []}
            if "home" in ps and "away" in ps:
                st = datetime.fromisoformat(m["startTime"].replace("Z", "+00:00")) if m.get("startTime") else None
                out.append(dict(id=m["id"], home=ps["home"], away=ps["away"], start=st, cc=kids[m["id"]]))
    return out


def _nv(over, under):
    ps, _ = devig([am_to_prob(over), am_to_prob(under)])
    return ps[0]


# ------------------------------------------------------------------ escaneo + registro
def _rows_for(game, cc, mdl, flip):
    """Filas de predicción para un partido. `flip`: Pinnacle tiene local/visitante al revés que ESPN."""
    rows = []
    for kind, mk_d in cc.items():
        d = (mdl or {}).get(kind)
        for mk, q in mk_d.items():
            mk2 = {"tt_home": "tt_away", "tt_away": "tt_home"}.get(mk, mk) if flip else mk
            if mk == "hcp":
                # hándicap desde el local de ESPN: si Pinnacle los tiene al revés, la línea cambia de signo y los precios se cruzan
                line, op, up = (-q["line"], q["under"], q["over"]) if flip else (q["line"], q["over"], q["under"])
                pm = None
                if d is not None:
                    ph, pa = d["pmf_home"], d["pmf_away"]
                    win = sum(ph[i] * pa[j] for i in range(len(ph)) for j in range(len(pa)) if i - j + line > 1e-9)
                    push = sum(ph[i] * pa[j] for i in range(len(ph)) for j in range(len(pa)) if abs(i - j + line) < 1e-9)
                    pm = win / (1 - push) if push < 1 else None
                rows.append(dict(kind=kind, mkt="hcp", line=line, p_model=None if pm is None else round(pm, 4),
                                 mu=None if d is None else round(d["mu_home"] - d["mu_away"], 2), p_pin=round(_nv(op, up), 4), over_price=op, under_price=up))
                continue
            if d is None:     # sin modelo: sólo el precio justo de Pinnacle (para comparar con tu casa); no se registra
                rows.append(dict(kind=kind, mkt=mk2, line=q["line"], p_model=None, mu=None, p_pin=round(_nv(q["over"], q["under"]), 4),
                                 over_price=q["over"], under_price=q["under"]))
                continue
            pmf = d["pmf_total"] if mk2 == "total" else d["pmf_home"] if mk2 == "tt_home" else d["pmf_away"]
            mu = d["mu_home"] + d["mu_away"] if mk2 == "total" else d["mu_home"] if mk2 == "tt_home" else d["mu_away"]
            pm = p_over(pmf, q["line"])
            if pm is None: continue
            rows.append(dict(kind=kind, mkt=mk2, line=q["line"], p_model=round(pm, 4), mu=round(mu, 2), p_pin=round(_nv(q["over"], q["under"]), 4),
                             over_price=q["over"], under_price=q["under"]))
    return rows


def fair_am(p):
    if not p or p <= 0 or p >= 1: return None
    d = 1 / p
    return round((d - 1) * 100) if d >= 2 else round(-100 / (d - 1))


async def scan(now=None):
    """Recorre las ligas, empareja Pinnacle ↔ ESPN, modela, y registra/actualiza. Devuelve la lista de partidos de hoy con sus líneas."""
    from . import data, market as MK
    now = int(now or time.time())
    sem = asyncio.Semaphore(6)
    board, todo = [], []
    for lg in LEAGUES_CC:
        try:
            pins = await pin_league(lg)
            if not pins: continue
            gs = await data.list_games(lg); gs = gs[0] if isinstance(gs, tuple) else gs
        except Exception:
            continue
        for g in gs or []:
            if g.get("state") != "pre": continue
            st = data.parse_dt(g.get("date"))
            if not st: continue
            ev, flip = MK.match_event(pins, g["home"]["name"], g["away"]["name"], st)
            if ev: todo.append((lg, g, ev, flip, int(st.timestamp())))
    # 1) historiales (se guardan); 2) promedios de liga ya con toda la muestra; 3) modelo y registro
    hists = await asyncio.gather(*[asyncio.gather(team_history(g["home"]["id"], sts, sem, lg), team_history(g["away"]["id"], sts, sem, lg), return_exceptions=True)
                                   for lg, g, ev, flip, sts in todo])
    for (lg, g, ev, flip, sts), hx in zip(todo, hists):
        if isinstance(hx, Exception) or any(isinstance(x, Exception) for x in hx): continue
        hh, ha = stored_history(g["home"]["id"], sts), stored_history(g["away"]["id"], sts)   # relee: incluye lo que guardaron los demás
        mh, ma = main_comp(hh), main_comp(ha)
        mixed = bool(mh and ma and mh != ma and not lg.startswith("uefa."))
        mdl = None if mixed else model_game(hh, ha, league_base(sts))
        rows = _rows_for(g, ev["cc"], mdl, flip)
        item = dict(league=lg, eid=str(g["id"]), start_ts=sts, home=g["home"]["name"], away=g["away"]["name"], n_home=len(hh), n_away=len(ha),
                    model=bool(mdl), rows=rows,
                    why_none=None if mdl else ("equipos de ligas distintas: sus números no son comparables (no se fuerza)" if mixed
                                                else f"muestra insuficiente (se piden {MIN_GAMES}+ partidos por equipo)"))
        board.append(item)
        if mdl and rows and sts - now <= WINDOW_H * 3600: _record(item, now)
    return board


def _record(item, now):
    with history._lock:
        c = _db()
        for r in item["rows"]:
            if r.get("p_model") is None: continue
            cur = c.execute("SELECT id, line FROM cc_preds WHERE league=? AND eid=? AND kind=? AND mkt=?", (item["league"], item["eid"], r["kind"], r["mkt"])).fetchone()
            if cur is None:
                c.execute("""INSERT INTO cc_preds(league,eid,start_ts,home,away,kind,mkt,line,p_model,mu,p_pin,over_price,under_price,close_p,n_home,n_away,created_at)
                             VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                          (item["league"], item["eid"], item["start_ts"], item["home"], item["away"], r["kind"], r["mkt"], r["line"], r["p_model"], r["mu"],
                           r["p_pin"], r["over_price"], r["under_price"], r["p_pin"], item["n_home"], item["n_away"], now))
            elif cur[1] == r["line"] and item["start_ts"] > now:
                c.execute("UPDATE cc_preds SET close_p=? WHERE id=?", (r["p_pin"], cur[0]))     # cierre: sólo si la línea es la misma
        c.commit()


# ------------------------------------------------------------------ calificación
async def grade(now=None):
    now = int(now or time.time())
    with history._lock:
        c = _db()
        pend = c.execute("SELECT DISTINCT league, eid FROM cc_preds WHERE status='PENDIENTE' AND start_ts<?", (now - 3 * 3600,)).fetchall() if c else []
    n = 0
    for lg, eid in pend:
        summ = await _summary(lg, eid)
        comp = (((summ or {}).get("header") or {}).get("competitions") or [{}])[0]
        if not ((comp.get("status") or {}).get("type") or {}).get("completed"): continue
        box = parse_box(summ)
        if not box: continue
        side = {v["home"]: v for v in box.values()}
        h, a = side.get(1), side.get(0)
        if not h or not a: continue
        reds = h["rc"] + a["rc"]
        val = {("corners", "total"): h["corners"] + a["corners"], ("corners", "tt_home"): h["corners"], ("corners", "tt_away"): a["corners"],
               ("cards", "total"): h["yc"] + a["yc"] + 2 * reds, ("cards", "tt_home"): h["yc"] + 2 * h["rc"], ("cards", "tt_away"): a["yc"] + 2 * a["rc"],
               ("corners", "hcp"): h["corners"] - a["corners"], ("cards", "hcp"): (h["yc"] + 2 * h["rc"]) - (a["yc"] + 2 * a["rc"])}
        with history._lock:
            c = _db()
            for pid, kind, mk, line in c.execute("SELECT id, kind, mkt, line FROM cc_preds WHERE league=? AND eid=? AND status='PENDIENTE'", (lg, eid)).fetchall():
                x = val.get((kind, mk))
                if x is None: continue
                if kind == "cards" and reds:
                    c.execute("UPDATE cc_preds SET status='ANULADO', actual=?, graded_at=?, note=? WHERE id=?",
                              (x, now, "hubo roja: ESPN no distingue la doble amarilla (no se califica con un dato dudoso)", pid)); continue
                if mk == "hcp":   # «over» = cubre el local: diferencia + línea > 0
                    res = "over" if x + line > 0 else "under" if x + line < 0 else "push"
                else:
                    res = "over" if x > line else "under" if x < line else "push"
                c.execute("UPDATE cc_preds SET status='CALIFICADO', actual=?, result=?, graded_at=? WHERE id=?", (x, res, now, pid)); n += 1
            c.commit()
    return n


# ------------------------------------------------------------------ validación
def validation(kind=None):
    with history._lock:
        c = _db()
        q = "SELECT kind, p_model, p_pin, close_p, result, mkt FROM cc_preds WHERE status='CALIFICADO' AND result IN ('over','under')"
        rows = c.execute(q + (" AND kind=?" if kind else ""), (kind,) if kind else ()).fetchall() if c else []
    out = {}
    for k in ([kind] if kind else list(KINDS)):
        rs = [r for r in rows if r[0] == k]
        n = len(rs)
        if not n:
            out[k] = dict(n=0, estado="en medición", nota=f"faltan {MIN_N_VERDICT} predicciones calificadas"); continue
        y = [1.0 if r[4] == "over" else 0.0 for r in rs]
        bm = sum((r[1] - yy) ** 2 for r, yy in zip(rs, y)) / n
        bp = sum((r[2] - yy) ** 2 for r, yy in zip(rs, y)) / n
        dif = [(r, yy) for r, yy in zip(rs, y) if abs(r[1] - r[2]) >= 0.05]
        hit = sum(1 for r, yy in dif if (r[1] > r[2]) == (yy == 1.0))
        clv = [((r[3] - r[2]) if r[1] > r[2] else (r[2] - r[3])) * 100 for r, _ in dif if r[3] is not None]
        cal = []
        for lo in [i / 10 for i in range(10)]:
            b = [(r[1], yy) for r, yy in zip(rs, y) if lo <= r[1] < lo + 0.1]
            if len(b) >= 5: cal.append(dict(bin=f"{int(lo*100)}-{int(lo*100)+10}%", n=len(b), pred=round(sum(p for p, _ in b) / len(b), 3), real=round(sum(v for _, v in b) / len(b), 3)))
        estado = ("en medición" if n < MIN_N_VERDICT else "le gana a Pinnacle" if bm < bp else "no le gana a Pinnacle: sólo informativo")
        pm_ = {}
        for r, yy in zip(rs, y): pm_.setdefault(r[5], []).append((r[1], r[2], yy))
        por_mercado = {m: dict(n=len(v), brier_modelo=round(sum((a - t) ** 2 for a, _, t in v) / len(v), 4), brier_pinnacle=round(sum((b - t) ** 2 for _, b, t in v) / len(v), 4))
                       for m, v in pm_.items()}
        out[k] = dict(n=n, por_mercado=por_mercado, brier_modelo=round(bm, 4), brier_pinnacle=round(bp, 4), difiere_n=len(dif), difiere_acierto=(round(hit / len(dif), 3) if dif else None),
                      clv_pp=(round(sum(clv) / len(clv), 2) if clv else None), calibracion=cal, estado=estado,
                      nota=(f"faltan {MIN_N_VERDICT - n} predicciones para evaluar" if n < MIN_N_VERDICT else None))
    return out


def recent(limit=30):
    with history._lock:
        c = _db()
        rows = c.execute("SELECT league,eid,home,away,kind,mkt,line,p_model,p_pin,actual,result,status,start_ts,note FROM cc_preds "
                         "WHERE status<>'PENDIENTE' ORDER BY start_ts DESC LIMIT ?", (limit,)).fetchall() if c else []
    ks = ("league", "eid", "home", "away", "kind", "mkt", "line", "p_model", "p_pin", "actual", "result", "status", "start_ts", "note")
    return [dict(zip(ks, r)) for r in rows]


def shape_board(board):
    """Para la app: por partido, cada línea con prob. del modelo, prob. justa de Pinnacle y cuota justa (para comparar con tu casa)."""
    out = []
    for it in sorted(board, key=lambda x: x["start_ts"]):
        rows = []
        for r in it["rows"]:
            pm = r.get("p_model")
            side = None if pm is None else "over" if pm >= r["p_pin"] else "under"
            rows.append(dict(r, lean=side, diff_pp=None if pm is None else round((pm - r["p_pin"]) * 100, 1), fair_over=fair_am(r["p_pin"]), fair_under=fair_am(1 - r["p_pin"]),
                             label=f"{KINDS[r['kind']]} · {MKTS[r['mkt']]}"))
        out.append({k: v for k, v in it.items() if k != "rows"} | dict(rows=rows))
    return out


# ------------------------------------------------------------------ backtest walk-forward (sin mirar el futuro)
_WF = dict(ts=0, n_rows=0, out=None)


def walk_forward(max_games=600):
    """Predice cada partido guardado usando SÓLO los anteriores (equipos y promedios de liga) y compara contra el modelo básico
    (promedio de liga con sesgo local). Mide error medio, log-loss y Brier a una línea típica (córners 9.5, tarjetas 3.5)."""
    with history._lock:
        c = _db()
        rows = c.execute("SELECT eid, team_id, ts, home, corners_for, corners_against, yc_for, rc_for, yc_against, rc_against FROM cc_games ORDER BY ts").fetchall() if c else []
    if _WF["out"] is not None and _WF["n_rows"] == len(rows) and time.time() - _WF["ts"] < 6 * 3600: return _WF["out"]
    games, by_team = {}, {}
    for r in rows:
        games.setdefault(r[0], {})[r[3]] = r
        by_team.setdefault(r[1], []).append(r)
    G = sorted((v[1][2], v[1], v[0]) for v in games.values() if 1 in v and 0 in v)[-max_games:]
    ts_sorted = [r[2] for r in rows]
    import bisect
    pref = {"corners": [0.0], "cards": [0.0], "home": {"corners": [0.0], "cards": [0.0]}, "nh": [0]}
    for r in rows:
        pref["corners"].append(pref["corners"][-1] + r[4]); pref["cards"].append(pref["cards"][-1] + r[6] + 2 * r[7])
    def hist(tid, ts):
        xs = [r for r in by_team.get(tid, []) if r[2] < ts][-N_GAMES:]
        return [dict(home=r[3], cf=r[4], ca=r[5], kf=r[6] + 2 * r[7], ka=r[8] + 2 * r[9]) for r in reversed(xs)]
    res = {"corners": [], "cards": []}
    for ts, h, a in G:
        i = bisect.bisect_left(ts_sorted, ts)
        prev = rows[:i]
        if len(prev) < 60: continue
        hh, ha = hist(h[1], ts), hist(a[1], ts)
        if len(hh) < MIN_GAMES or len(ha) < MIN_GAMES: continue
        b = {}
        for k, f in (("corners", lambda r: r[4]), ("cards", lambda r: r[6] + 2 * r[7])):
            v = [f(r) for r in prev]; m = sum(v) / len(v); var = sum((x - m) ** 2 for x in v) / (len(v) - 1)
            hm = [f(r) for r in prev if r[3] == 1] or [m]; am = [f(r) for r in prev if r[3] == 0] or [m]
            b[k] = dict(mean=m, home=(sum(hm) / len(hm)) / m, away=(sum(am) / len(am)) / m, phi=max(1.0, min(3.0, var / m)))
        mdl = model_game(hh, ha, b)
        for k, line in (("corners", 9.5), ("cards", 3.5)):
            if k == "cards" and (h[7] or a[7]): continue          # con roja no se califica tarjetas
            act = h[4] + a[4] if k == "corners" else h[6] + a[6]
            pm = mdl[k]["pmf_total"]
            pb = conv(nb_pmf(b[k]["mean"] * b[k]["home"], b[k]["phi"]), nb_pmf(b[k]["mean"] * b[k]["away"], b[k]["phi"]))
            y = 1.0 if act > line else 0.0
            g = lambda p, x: -math.log(max(p[x] if x < len(p) else 1e-9, 1e-9))
            res[k].append((abs(mdl[k]["mu_home"] + mdl[k]["mu_away"] - act), abs(b[k]["mean"] * (b[k]["home"] + b[k]["away"]) - act),
                           g(pm, act), g(pb, act), (p_over(pm, line) - y) ** 2, (p_over(pb, line) - y) ** 2))
    out = {}
    for k, v in res.items():
        n = len(v)
        if not n: out[k] = dict(n=0); continue
        avg = lambda i: round(sum(x[i] for x in v) / n, 4)
        out[k] = dict(n=n, error_modelo=avg(0), error_basico=avg(1), logloss_modelo=avg(2), logloss_basico=avg(3), brier_modelo=avg(4), brier_basico=avg(5),
                      veredicto=(f"muestra chica (se piden {MIN_N_VERDICT})" if n < MIN_N_VERDICT else "mejor que el básico" if avg(2) < avg(3) and avg(4) < avg(5) else "no mejora al básico"))
    _WF.update(ts=time.time(), n_rows=len(rows), out=out)
    return out
