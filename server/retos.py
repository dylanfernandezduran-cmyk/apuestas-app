"""Retos: reto escalera y parlay del día. Usan SOLO picks ya registrados por el sistema (con su momio registrado), así que no hay forma
de escoger a mano después del resultado. Todo se califica solo cuando se califican los picks.

Reto escalera: se empieza con $100 y cada escalón apuesta TODO lo acumulado al pick más probable del día (con valor o sugerencia segura,
momio entre -250 y -120). Si gana, sube; si pierde, la escalera se reinicia desde $100. Meta: $1,000.
Parlay del día: (1) «con valor»: los 2-3 picks con más valor de juegos distintos; (2) «seguro»: 2-3 picks con la probabilidad más alta.
Un parlay de picks con valor sigue teniendo valor, pero gana muchas menos veces: es para apostar poco."""
import json, time
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
from . import history
from .odds import am_to_dec

CDMX = ZoneInfo("America/Mexico_City")
START_BANK, GOAL = 100.0, 1000.0
STEP_PRICE = (-250, -120)
FACTOR = {"GANADO": None, "PERDIDO": 0.0, "PUSH": 1.0, "ANULADO": 1.0}


def _ensure(c):
    c.execute("""CREATE TABLE IF NOT EXISTS ladder_runs(id INTEGER PRIMARY KEY AUTOINCREMENT, started_at INTEGER, start_bank REAL, goal REAL,
                 status TEXT DEFAULT 'ACTIVO', ended_at INTEGER, best_bank REAL)""")
    c.execute("""CREATE TABLE IF NOT EXISTS ladder_steps(id INTEGER PRIMARY KEY AUTOINCREMENT, run_id INTEGER, step INTEGER, pick_id INTEGER, label TEXT,
                 league TEXT, home TEXT, away TEXT, odds INTEGER, p REAL, bank_before REAL, bank_after REAL, status TEXT DEFAULT 'PENDIENTE', start_ts INTEGER, created_at INTEGER)""")
    c.execute("""CREATE TABLE IF NOT EXISTS parlays(id INTEGER PRIMARY KEY AUTOINCREMENT, day TEXT, kind TEXT, legs TEXT, dec REAL, p REAL, ev REAL,
                 status TEXT DEFAULT 'PENDIENTE', result_u REAL, created_at INTEGER, first_ts INTEGER, UNIQUE(day, kind))""")


def _q(c, sql, args=()):
    cur = c.execute(sql, args); cols = [d[0] for d in cur.description]
    return [dict(zip(cols, r)) for r in cur.fetchall()]


def leg_factor(status, odds):
    """Multiplicador del dinero de un pick ya calificado (None si sigue pendiente)."""
    if status == "GANADO": return am_to_dec(int(odds))
    if status == "MEDIO_GANADO": return (1 + am_to_dec(int(odds))) / 2
    if status == "MEDIO_PERDIDO": return 0.5
    if status in FACTOR: return FACTOR[status]
    return None


# ------------------------------------------------------------------ reto escalera
def _inv():
    """Un pick INVALIDADO (precio falso o sin comparador) no entra a la escalera ni a los parlays."""
    from . import revision as RV
    RV._c(); return RV.SIN_INVALIDOS


def _candidates(c, now, horizon_h=20):
    return _q(c, """SELECT id, label, league, home, away, odds, p_final, ev, start_ts, tier FROM picks
                    WHERE status='PENDIENTE' AND tier IN ('valor','seguro') AND odds BETWEEN ? AND ? AND start_ts>? AND start_ts<?
                    AND p_final IS NOT NULL AND """ + _inv() + " ORDER BY p_final DESC, ev DESC LIMIT 20",
              (STEP_PRICE[0], STEP_PRICE[1], now + 15 * 60, now + horizon_h * 3600))


def ladder_advance(now=None):
    now = int(now or time.time())
    with history._lock:
        c = history._open()
        if c is None: return None
        _ensure(c)
        try: c.execute("SELECT 1 FROM picks LIMIT 1")
        except Exception: return None
        run = (_q(c, "SELECT * FROM ladder_runs WHERE status='ACTIVO' ORDER BY id DESC LIMIT 1") or [None])[0]
        if not run:
            c.execute("INSERT INTO ladder_runs(started_at, start_bank, goal, best_bank) VALUES(?,?,?,?)", (now, START_BANK, GOAL, START_BANK))
            run = _q(c, "SELECT * FROM ladder_runs ORDER BY id DESC LIMIT 1")[0]
        steps = _q(c, "SELECT * FROM ladder_steps WHERE run_id=? ORDER BY step", (run["id"],))
        bank = steps[-1]["bank_after"] if steps and steps[-1]["bank_after"] is not None else run["start_bank"]
        last = steps[-1] if steps else None
        if last and last["status"] == "PENDIENTE":
            pk = (_q(c, "SELECT status, odds FROM picks WHERE id=?", (last["pick_id"],)) or [None])[0]
            f = leg_factor(pk["status"], last["odds"]) if pk else None
            if f is None:
                c.commit(); return run["id"]
            bank = round(last["bank_before"] * f, 2)
            c.execute("UPDATE ladder_steps SET status=?, bank_after=? WHERE id=?", (pk["status"], bank, last["id"]))
            if bank <= 0.01:
                c.execute("UPDATE ladder_runs SET status='PERDIDO', ended_at=? WHERE id=?", (now, run["id"]))
                c.commit(); return run["id"]
            c.execute("UPDATE ladder_runs SET best_bank=MAX(COALESCE(best_bank,0), ?) WHERE id=?", (bank, run["id"]))
            if bank >= run["goal"]:
                c.execute("UPDATE ladder_runs SET status='COMPLETADO', ended_at=? WHERE id=?", (now, run["id"]))
                c.commit(); return run["id"]
            last = None
        if not last or last["status"] != "PENDIENTE":
            cands = _candidates(c, now)
            used = {s["pick_id"] for s in steps}
            pick = next((x for x in cands if x["id"] not in used), None)
            if pick:
                c.execute("""INSERT INTO ladder_steps(run_id, step, pick_id, label, league, home, away, odds, p, bank_before, start_ts, created_at)
                             VALUES(?,?,?,?,?,?,?,?,?,?,?,?)""",
                          (run["id"], len(steps) + 1, pick["id"], pick["label"], pick["league"], pick["home"], pick["away"], pick["odds"],
                           pick["p_final"], bank, pick["start_ts"], now))
        c.commit()
        return run["id"]


def ladder_view():
    with history._lock:
        c = history._open()
        if c is None: return None
        _ensure(c)
        runs = _q(c, "SELECT * FROM ladder_runs ORDER BY id DESC LIMIT 30")
        if not runs: return dict(run=None, steps=[], history=dict(runs=0, completed=0, best=None))
        cur = runs[0]
        steps = _q(c, "SELECT * FROM ladder_steps WHERE run_id=? ORDER BY step", (cur["id"],))
        done = [r for r in runs if r["status"] != "ACTIVO"]
    bank = next((s["bank_after"] for s in reversed(steps) if s["bank_after"] is not None), cur["start_bank"])
    return dict(run=dict(cur, bank=bank), steps=steps,
                history=dict(runs=len(done), completed=sum(1 for r in done if r["status"] == "COMPLETADO"),
                             best=max([r["best_bank"] or 0 for r in runs] or [0]), past=[dict(id=r["id"], status=r["status"], best=r["best_bank"],
                             started=r["started_at"]) for r in done[:8]]))


# ------------------------------------------------------------------ parlay del día
def _today(now):
    return datetime.fromtimestamp(now, CDMX).strftime("%Y-%m-%d")


def _day_bounds(day):
    d0 = datetime.strptime(day, "%Y-%m-%d").replace(tzinfo=CDMX)
    return int(d0.timestamp()), int((d0 + timedelta(days=1, hours=6)).timestamp())


def pick_legs(cands, kind):
    """cands: picks pendientes del día. -> lista de 2-3 patas de juegos distintos, o []."""
    seen, pool = set(), []
    key = (lambda x: -(x["ev"] or -99)) if kind == "valor" else (lambda x: -(x["p_final"] or 0))
    for x in sorted(cands, key=key):
        g = (x["league"], x["eid"])
        if g in seen: continue
        if kind == "valor" and (x["tier"] != "valor" or not (-200 <= x["odds"] <= 150)): continue
        if kind == "seguro" and (x["p_final"] < 0.60 or x["odds"] < -250): continue
        seen.add(g); pool.append(x)
    if len(pool) < 2: return []
    legs = pool[:3]
    p3 = 1.0
    for x in legs: p3 *= x["p_final"]
    if len(legs) == 3 and (p3 < (0.20 if kind == "valor" else 0.35)): legs = legs[:2]
    return legs


def parlay_build(now=None):
    now = int(now or time.time())
    day = _today(now); a, b = _day_bounds(day)
    with history._lock:
        c = history._open()
        if c is None: return
        _ensure(c)
        try:
            cands = _q(c, """SELECT id, league, eid, label, home, away, odds, p_final, ev, tier, start_ts FROM picks
                             WHERE status='PENDIENTE' AND type IN ('main','suggestion') AND tier IN ('valor','seguro') AND p_final IS NOT NULL
                             AND odds IS NOT NULL AND start_ts>? AND start_ts BETWEEN ? AND ? AND """ + _inv(), (now + 20 * 60, a, b))
        except Exception:
            return
        hour = datetime.fromtimestamp(now, CDMX).hour
        for kind in ("valor", "seguro"):
            if c.execute("SELECT 1 FROM parlays WHERE day=? AND kind=?", (day, kind)).fetchone(): continue
            legs = pick_legs(cands, kind)
            if not legs: continue
            first = min(x["start_ts"] for x in legs)
            if hour < 11 and first - now > 3 * 3600: continue          # se arma a mediodía (o 3 h antes del primer juego): más picks para escoger
            dec, p = 1.0, 1.0
            for x in legs: dec *= am_to_dec(int(x["odds"])); p *= x["p_final"]
            c.execute("INSERT OR IGNORE INTO parlays(day, kind, legs, dec, p, ev, created_at, first_ts) VALUES(?,?,?,?,?,?,?,?)",
                      (day, kind, json.dumps([dict(id=x["id"], label=x["label"], league=x["league"], home=x["home"], away=x["away"], odds=x["odds"],
                                                    p=round(x["p_final"], 4)) for x in legs], ensure_ascii=False),
                       round(dec, 3), round(p, 4), round((p * dec - 1) * 100, 1), now, first))
        c.commit()


def parlay_grade(now=None):
    with history._lock:
        c = history._open()
        if c is None: return
        _ensure(c)
        for pr in _q(c, "SELECT * FROM parlays WHERE status='PENDIENTE'"):
            legs = json.loads(pr["legs"]); f = 1.0; pending = False; lost = False
            for lg in legs:
                pk = (_q(c, "SELECT status, odds FROM picks WHERE id=?", (lg["id"],)) or [None])[0]
                x = leg_factor(pk["status"], lg["odds"]) if pk else 1.0
                if x is None: pending = True; continue
                if x == 0: lost = True
                f *= x; lg["status"] = pk["status"] if pk else "ANULADO"
            if lost:
                c.execute("UPDATE parlays SET status='PERDIDO', result_u=-1, legs=? WHERE id=?", (json.dumps(legs, ensure_ascii=False), pr["id"]))
            elif not pending:
                c.execute("UPDATE parlays SET status=?, result_u=?, legs=? WHERE id=?",
                          ("GANADO" if f > 1 else "PUSH", round(f - 1, 3), json.dumps(legs, ensure_ascii=False), pr["id"]))
            else:
                c.execute("UPDATE parlays SET legs=? WHERE id=?", (json.dumps(legs, ensure_ascii=False), pr["id"]))
        c.commit()


def parlay_view(now=None):
    now = int(now or time.time())
    with history._lock:
        c = history._open()
        if c is None: return None
        _ensure(c)
        rows = _q(c, "SELECT * FROM parlays ORDER BY day DESC, kind LIMIT 60")
    for r in rows: r["legs"] = json.loads(r["legs"])
    today = [r for r in rows if r["day"] == _today(now)]
    done = [r for r in rows if r["status"] in ("GANADO", "PERDIDO")]
    rec = {}
    for k in ("valor", "seguro"):
        d = [r for r in done if r["kind"] == k]
        rec[k] = dict(w=sum(1 for r in d if r["status"] == "GANADO"), l=sum(1 for r in d if r["status"] == "PERDIDO"),
                      units=round(sum(r["result_u"] or 0 for r in d), 2))
    return dict(today=today, recent=[r for r in rows if r["day"] != _today(now)][:14], record=rec,
                nota=("Cada pata es de un partido distinto: la probabilidad del parlay es el producto de probabilidades independientes "
                      "(sin precio de Pinnacle). Retos nunca combina patas del mismo partido; para eso está el SGP Lab, sin EV."))


def tick(now=None):
    """Lo llama cada ciclo: califica parlays, avanza la escalera y arma los parlays del día."""
    for fn in (parlay_grade, ladder_advance, parlay_build):
        try: fn(now)
        except Exception: pass
