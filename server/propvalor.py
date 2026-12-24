"""Props con valor (NBA, NHL, NFL): precio de DraftKings contra la probabilidad SIN VIG de Pinnacle en el mismo jugador, estadística y línea,
confirmado por el modelo por jugador (playermodel) y por el estado del jugador (RotoWire / CBS / ESPN).
Se registran en su propio récord (tabla prop_picks) y se califican con la bitácora real del jugador. Nada se inventa:
si falta Pinnacle, DraftKings o la bitácora del jugador, ese prop no se publica."""
import asyncio, re, time
from datetime import datetime, timedelta, timezone
from . import history, props as P, playermodel as PM, stake as STK
from .cache import get_json
from .config import ESPN, LEAGUES
from .market import _pin_get, pin_league_ids, pin_wanted_names, PIN_SPORT, odds_ttl, match_event, _dt
from .odds import am_to_dec, am_to_prob, devig
from .intel import same_player, norm_name
from .sources import rotowire as RW, cbs as CBS

PROP_LEAGUES = ("nba", "nhl", "nfl")
UNITS = {
    "basketball": {"Points": "pts", "Rebounds": "reb", "Assists": "ast", "Threes Made": "fg3", "Pts & Rebs & Asts": "pra"},
    "hockey": {"Shots On Goal": "shots", "Points": "pts", "Goals": "goals", "Assists": "ast"},
    "football": {"Receiving Yards": "rec_yds", "Receptions": "rec", "Touchdowns": "td", "Rushing Yards": "rush_yds", "Rush Attempts": "rush_att",
                 "Passing Yards": "pass_yds", "Pass Attempts": "pass_att", "Touchdown Passes": "pass_td", "Pass Completions": "pass_cmp", "Interceptions": "int",
                 "Longest Reception": "long_rec", "Rushing + Receiving Yards": "rush_rec_yds", "Rush + Rec Yards": "rush_rec_yds", "Longest Rush": "long_rush", "Longest Pass Completion": "long_pass", "Tackles + Assists": "tackles"},
}
EV_MIN = 0.03            # props: más ruido que los mercados principales -> umbral más alto
PRICE_MIN, PRICE_MAX = -166, 150      # −166 = 1.60, la cuota mínima de una recomendación (contrato.DEC_MIN)
MAX_PER_GAME, MAX_TOTAL = 2, 10
MODEL_MIN = 0.50         # el modelo por jugador tiene que estar del mismo lado
HOURS = 30


# ------------------------------------------------------------------ Pinnacle
def parse_pin_props(matchups, straight, fam):
    units = UNITS.get(fam, {})
    parents = {}
    for x in matchups or []:
        if x.get("type") == "matchup" and not x.get("parentId"):
            ps = {p.get("alignment"): p.get("name") for p in x.get("participants", [])}
            if "home" in ps and "away" in ps:
                parents[x["id"]] = dict(home=ps["home"], away=ps["away"], start=_dt(x.get("startTime")))
    by = {}
    for q in straight or []:
        if q.get("period") == 0 and q.get("type") == "total": by.setdefault(q["matchupId"], q)
    out = []
    for x in matchups or []:
        if x.get("type") != "special" or ((x.get("special") or {}).get("category") != "Player Props"): continue
        key = units.get(x.get("units"))
        par = parents.get(x.get("parentId"))
        q = by.get(x["id"])
        if not key or not par or not q: continue
        desc = (x.get("special") or {}).get("description") or ""
        player = desc.rsplit(" Total ", 1)[0].strip() if " Total " in desc else None
        if not player: continue
        ids = {p.get("name"): p.get("id") for p in x.get("participants", [])}
        pr = {p.get("participantId"): p for p in q.get("prices", [])}
        o, u = pr.get(ids.get("Over")), pr.get(ids.get("Under"))
        if not o or not u or o.get("points") is None: continue
        out.append(dict(parent=x.get("parentId"), home=par["home"], away=par["away"], start=par["start"], player=player, key=key,
                        line=float(o["points"]), over=int(o["price"]), under=int(u["price"]), limit=((q.get("limits") or [{}])[0] or {}).get("amount")))
    return out


async def pin_props(league):
    sid = PIN_SPORT.get(league)
    if not sid: return []
    ls = await _pin_get(f"/sports/{sid}/leagues?all=false", odds_ttl(3600)) or []
    lids = pin_league_ids(ls, pin_wanted_names(league))
    out = []
    for lid in lids:
        m, k = await asyncio.gather(_pin_get(f"/leagues/{lid}/matchups", odds_ttl(240)), _pin_get(f"/leagues/{lid}/markets/straight", odds_ttl(240)))
        out += parse_pin_props(m, k, LEAGUES[league]["family"])
    return out


# ------------------------------------------------------------------ ESPN: nombres de jugadores por equipo
def parse_roster(d):
    out = {}
    for a in (d or {}).get("athletes") or []:
        items = a.get("items") if isinstance(a, dict) and "items" in a else [a]
        for x in items or []:
            if x.get("id") and x.get("displayName"): out[str(x["id"])] = x["displayName"]
    return out


async def roster(league, tid):
    path = LEAGUES[league]["path"]
    return parse_roster(await get_json(f"{ESPN}/{path}/teams/{tid}/roster", ttl=43200))


# ------------------------------------------------------------------ estado del jugador (todas las fuentes)
async def status_index(league):
    fam = LEAGUES[league]["family"]
    rw, cbs = await asyncio.gather(RW.lineups(league, fam), CBS.injuries(league), return_exceptions=True)
    idx = []
    for g in (rw if isinstance(rw, list) else []) or []:
        for s in ("home", "away"):
            for p in g[s].get("may_not_play", []) + [p for p in g[s].get("starters", []) if p.get("bucket")]:
                if p.get("bucket") in ("out", "doubt"): idx.append((p["name"], p["bucket"], "RotoWire " + (p.get("inj_es") or p.get("inj") or "")))
    for rows in (cbs if isinstance(cbs, dict) else {}).values():
        for r in rows:
            if r.get("bucket") in ("out", "doubt"): idx.append((r["name"], r["bucket"], "CBS " + (r.get("status") or "")))
    return idx


def player_flag(idx, name):
    for n, b, why in idx or []:
        if same_player(n, name): return b, why
    return None, None


# ------------------------------------------------------------------ valor
def units_for(p, price):
    k = STK.quarter_kelly(p, price, 100.0, unit_pct=1.0)
    if not k or k["units"] <= 0: return 0.5
    return max(0.5, min(2.0, round(k["units"] * 2) / 2))


def evaluate(pin, dk, model, flag=None):
    """pin: prop de Pinnacle; dk: prop de DraftKings (mismo jugador/estadística); model: playermodel. -> mejor lado con valor o None."""
    nv, _ = devig([am_to_prob(pin["over"]), am_to_prob(pin["under"])])
    best = None
    for side in ("over", "under"):
        price = dk.get(side) if dk.get("kind") != "yes" else (dk.get("over") if side == "over" else None)
        if price is None or not (PRICE_MIN <= price <= PRICE_MAX): continue
        dl, pl = dk.get("line"), pin["line"]
        if dl is None: continue
        # comparable si es la misma línea, o la de DraftKings es MEJOR para ese lado (más baja para Más, más alta para Menos)
        if not (abs(dl - pl) < 1e-9 or (side == "over" and dl < pl) or (side == "under" and dl > pl)): continue
        p = nv[0] if side == "over" else nv[1]
        ev = p * am_to_dec(price) - 1
        if ev < EV_MIN or ev > 0.15: continue          # > 15% contra Pinnacle = dato roto (otro jugador u otra línea)
        if abs(am_to_prob(price) - p) > 0.12: continue
        pm = None
        if model and model.get("mu") is not None:
            po = PM.p_over(model, dl)
            pm = None if po is None else (po if side == "over" else 1 - po)
        if pm is None or pm < MODEL_MIN: continue
        if flag in ("out", "doubt"): continue
        c = dict(side=side, line=dl, price=price, p_pin=round(p, 4), ev=round(ev * 100, 2), p_model=round(pm, 4), pin_line=pl, pin_price=pin[side])
        if not best or c["ev"] > best["ev"]: best = c
    return best


async def board(now=None):
    """Busca props con valor en los juegos de las próximas HOURS horas, registra los nuevos, califica los terminados y devuelve el tablero."""
    from . import data
    now = now or datetime.now(timezone.utc)
    _ensure()
    try: await grade(now)
    except Exception: pass
    found = []
    for league in PROP_LEAGUES:
        fam = LEAGUES[league]["family"]
        try:
            pins = await pin_props(league)
            games = await data.list_games(league)
            if isinstance(games, tuple): games = games[0]
        except Exception:
            continue
        games = [g for g in games or [] if g.get("state") == "pre" and (data.parse_dt(g.get("date")) or now) <= now + timedelta(hours=HOURS)]
        if not pins or not games: continue
        evs = {}
        for p in pins: evs.setdefault(p["parent"], dict(id=p["parent"], home=p["home"], away=p["away"], start=p["start"]))
        sidx = await status_index(league)
        for g in games:
            ev, flip = match_event(list(evs.values()), g["home"]["name"], g["away"]["name"], data.parse_dt(g.get("date")))
            if not ev: continue
            gp = [p for p in pins if p["parent"] == ev["id"]]
            try:
                dk = await P.event_props(league, g["id"])
                r1, r2 = await asyncio.gather(roster(league, g["home"]["id"]), roster(league, g["away"]["id"]))
            except Exception:
                continue
            names = {**r1, **r2}
            team_of = {**{a: g["home"] for a in r1}, **{a: g["away"] for a in r2}}
            mins = {}
            if league == "nba":
                try:
                    rwg = await RW.lineups(league, fam) or []
                    from .intel import _find_rw_game
                    rg, fl = _find_rw_game(rwg, g["home"], g["away"])
                    ab = ((rg["home"] if fl else rg["away"]).get("abbr")) if rg else None
                    for m in (await RW.nba_minutes(ab) or []):
                        if m.get("proj"): mins[norm_name(m["name"])] = m["proj"]
                except Exception:
                    pass
            per_game = []
            for pin in gp:
                aid = next((a for a, n in names.items() if same_player(n, pin["player"])), None)
                if not aid: continue
                d = dk.get((aid, pin["key"]))
                if not d: continue
                flag, why = player_flag(sidx, pin["player"])
                model = await PM.model_for(league, aid, pin["key"], d["line"], mins.get(norm_name(pin["player"])), eid=g["id"])
                best = evaluate(pin, d, model, flag)
                if not best: continue
                t = team_of.get(aid) or {}
                best.update(league=league, eid=g["id"], aid=aid, player=names[aid], team=t.get("abbr") or t.get("name"), key=pin["key"],
                            label=P.STATS[fam][pin["key"]][0], start=g.get("date"), home=g["home"]["name"], away=g["away"]["name"],
                            mu=model["mu"], hit10=model.get("hit10"), model_note=model.get("note"), units=units_for(best["p_pin"], best["price"]),
                            book="DraftKings", limit=pin.get("limit"))
                per_game.append(best)
            per_game.sort(key=lambda c: -c["ev"])
            found += per_game[:MAX_PER_GAME]
            # CLV: probabilidad de Pinnacle ahora para los props ya registrados de este juego
            _update_close(league, g["id"], gp, names)
    found.sort(key=lambda c: -c["ev"])
    found = found[:MAX_TOTAL]
    record(found, now)
    return dict(picks=open_rows(now), summary=summary(), recent=recent(), ts=int(now.timestamp()))


# ------------------------------------------------------------------ récord de props
def _ensure():
    with history._lock:
        c = history._open()
        if c is None: return
        c.execute("""CREATE TABLE IF NOT EXISTS prop_picks(id INTEGER PRIMARY KEY AUTOINCREMENT, league TEXT, eid TEXT, aid TEXT, player TEXT, team TEXT,
                     key TEXT, label TEXT, side TEXT, line REAL, price INTEGER, book TEXT, p_pin REAL, p_model REAL, ev REAL, mu REAL, units REAL,
                     start_ts INTEGER, home TEXT, away TEXT, created_at INTEGER, close_p REAL, status TEXT DEFAULT 'PENDIENTE', actual REAL,
                     result_u REAL, graded_at INTEGER, UNIQUE(league, eid, aid, key))""")
        for col, typ in (("close_ts", "INTEGER"), ("close_line", "REAL")):      # cuándo se vio Pinnacle por última vez y con qué línea
            try: c.execute(f"ALTER TABLE prop_picks ADD COLUMN {col} {typ}")
            except Exception: pass
        c.commit()


def _ts(iso):
    try: return int(datetime.fromisoformat(iso.replace("Z", "+00:00")).timestamp())
    except Exception: return None


def record(found, now):
    nt = int(now.timestamp())
    with history._lock:
        c = history._open()
        if c is None: return
        for f in found:
            st = _ts(f["start"])
            if not st or st <= nt: continue
            c.execute("""INSERT OR IGNORE INTO prop_picks(league,eid,aid,player,team,key,label,side,line,price,book,p_pin,p_model,ev,mu,units,start_ts,home,away,created_at,close_p)
                         VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                      (f["league"], f["eid"], f["aid"], f["player"], f["team"], f["key"], f["label"], f["side"], f["line"], f["price"], f["book"],
                       f["p_pin"], f["p_model"], f["ev"], f["mu"], f["units"], st, f["home"], f["away"], nt, f["p_pin"]))
        c.commit()


def _update_close(league, eid, gp, names):
    now = int(time.time())
    with history._lock:
        c = history._open()
        if c is None: return
        rows = c.execute("SELECT id, player, key, side, line FROM prop_picks WHERE league=? AND eid=? AND start_ts>?", (league, eid, now)).fetchall()
        for pid, player, key, side, line in rows:
            L = [p for p in gp if p["key"] == key and same_player(p["player"], player)]
            if not L: continue
            pin = next((p for p in L if abs(p["line"] - line) < 1e-9), None)
            if not pin:      # Pinnacle movió la línea: el último precio a la línea vieja ya no es un cierre (antes se quedaba pegado y sesgaba el CLV)
                c.execute("UPDATE prop_picks SET close_p=NULL, close_line=?, close_ts=? WHERE id=?", (L[0]["line"], now, pid)); continue
            nv, _ = devig([am_to_prob(pin["over"]), am_to_prob(pin["under"])])
            c.execute("UPDATE prop_picks SET close_p=?, close_line=?, close_ts=? WHERE id=?", (round(nv[0] if side == "over" else nv[1], 4), line, now, pid))
        c.commit()


def _rows(sql, args=()):
    with history._lock:
        c = history._open()
        if c is None: return []
        cur = c.execute(sql, args); cols = [d[0] for d in cur.description]
        return [dict(zip(cols, r)) for r in cur.fetchall()]


def _profit(status, price, units=1.0):
    if status == "GANADO": return round(units * (am_to_dec(price) - 1), 3)
    if status == "PERDIDO": return -units
    return 0.0


def _shape(r):
    r = dict(r)
    # sin hora de cierre (filas de antes del 24-dic) y con el mismo precio del registro no se sabe si Pinnacle no se movió o si movió la línea: sin dato
    pegado = r.get("close_ts") is None and r.get("close_p") is not None and r["close_p"] == r.get("p_pin")
    r["clv"] = None if r.get("close_p") is None or pegado else round((r["close_p"] - am_to_prob(r["price"])) * 100, 2)
    return r


def open_rows(now=None):
    nt = int((now or datetime.now(timezone.utc)).timestamp())
    return [_shape(r) for r in _rows("SELECT * FROM prop_picks WHERE status='PENDIENTE' AND start_ts>? ORDER BY start_ts, ev DESC", (nt - 4 * 3600,))]


def recent(limit=40):
    return [_shape(r) for r in _rows("SELECT * FROM prop_picks WHERE status!='PENDIENTE' ORDER BY start_ts DESC LIMIT ?", (limit,))]


def summary():
    rows = _rows("SELECT * FROM prop_picks WHERE status IN ('GANADO','PERDIDO','PUSH')")
    w = sum(1 for r in rows if r["status"] == "GANADO"); l = sum(1 for r in rows if r["status"] == "PERDIDO"); p = sum(1 for r in rows if r["status"] == "PUSH")
    flat = round(sum(_profit(r["status"], r["price"]) for r in rows), 2)
    staked = round(sum(_profit(r["status"], r["price"], r["units"] or 1) for r in rows), 2)
    risk = sum((r["units"] or 1) for r in rows if r["status"] != "PUSH") or 0
    clvs = [v for v in (_shape(r)["clv"] for r in rows) if v is not None]
    return dict(w=w, l=l, p=p, n=w + l, pct=(round(w / (w + l) * 100, 1) if w + l else None), units=flat, units_staked=staked,
                roi_staked=(round(staked / risk * 100, 1) if risk else None), clv=(round(sum(clvs) / len(clvs), 2) if clvs else None))


async def grade(now=None):
    nt = int((now or datetime.now(timezone.utc)).timestamp())
    rows = _rows("SELECT * FROM prop_picks WHERE status='PENDIENTE' AND start_ts<?", (nt - 4 * 3600,))
    for r in rows:
        fam = LEAGUES[r["league"]]["family"]
        try:
            games = await P.gamelog(r["league"], r["aid"], need=5)
        except Exception:
            continue
        g = next((x for x in games or [] if str(x["eid"]) == str(r["eid"])), None)
        status, actual = None, None
        if g:
            actual = P.stat_value(fam, r["key"], g["s"])
            if actual is not None:
                if abs(actual - r["line"]) < 1e-9: status = "PUSH"
                elif (actual > r["line"]) == (r["side"] == "over"): status = "GANADO"
                else: status = "PERDIDO"
        elif nt - r["start_ts"] > 36 * 3600:
            status = "ANULADO"           # no jugó: las casas anulan la apuesta
        if not status: continue
        with history._lock:
            c = history._open()
            c.execute("UPDATE prop_picks SET status=?, actual=?, result_u=?, graded_at=? WHERE id=?",
                      (status, actual, _profit(status, r["price"], r["units"] or 1), nt, r["id"]))
            c.commit()
