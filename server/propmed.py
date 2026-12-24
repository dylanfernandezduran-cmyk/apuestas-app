"""NRNM NFL Props EN MEDICIÓN: modelo por jugador vs. precio justo de Pinnacle (sin precio de otra casa = no son picks).

Por qué existe: ESPN trae las líneas de DraftKings de la NFL SIN momios, así que `propvalor` nunca puede calcular EV con una casa
real y no ha salido ningún prop de NFL. Pinnacle sí publica ~470 props de NFL (yardas de pase/tierra/recepción, recepciones,
intentos...). Aquí se registra, ANTES del juego, la probabilidad del modelo y la de Pinnacle (sin margen) para la línea principal,
se califica con el gamelog real de ESPN y se mide si el modelo le gana a Pinnacle (Brier, calibración, CLV cuando difiere ≥ 5 pp).
En la app se muestra la cuota justa para comparar con tu casa. Nada se publica como pick hasta pasar la validación del plan."""
from __future__ import annotations

import asyncio, time
from datetime import datetime, timezone, timedelta

from . import history, props as P, playermodel as PM
from .config import LEAGUES
from .odds import am_to_prob, devig

LEAGUES_PM = ("nfl",)
WINDOW_H = 24          # se registra en las 24 h previas
SCAN_H = 48            # se muestran los juegos de las próximas 48 h
MIN_N_VERDICT = 150
_C = dict(ts=0, board=[])


def _db():
    c = history._open()
    if c is None: return None
    c.execute("""CREATE TABLE IF NOT EXISTS pm_preds(id INTEGER PRIMARY KEY AUTOINCREMENT, league TEXT, eid TEXT, aid TEXT, player TEXT, team TEXT,
                 key TEXT, label TEXT, line REAL, p_model REAL, mu REAL, p_pin REAL, over_price INTEGER, under_price INTEGER, close_p REAL,
                 start_ts INTEGER, home TEXT, away TEXT, created_at INTEGER, status TEXT DEFAULT 'PENDIENTE', actual REAL, result TEXT,
                 graded_at INTEGER, note TEXT, UNIQUE(league, eid, aid, key))""")
    try: c.execute("ALTER TABLE pm_preds ADD COLUMN p_model2 REAL")      # anotar TD: modelo de oportunidades (laboratorio, exp. 16)
    except Exception: pass
    # versión de cada modelo (Fase 10): p_model = genérico «pm-v1»; p_model2 = oportunidades de TD «pm-td-#70» (congelado)
    try: c.execute("ALTER TABLE pm_preds ADD COLUMN version TEXT")
    except Exception: pass
    c.execute("UPDATE pm_preds SET version=CASE WHEN p_model2 IS NOT NULL THEN 'pm-v1+pm-td-#70' ELSE 'pm-v1' END WHERE version IS NULL")
    return c


_LAB = None


def _td_params():
    """TD por acarreo y por target de la liga (entrenamiento 2023-24 del experimento 16, lab/resultados/nfl_mercados.json)."""
    global _LAB
    if _LAB is None:
        import json, os
        try:
            o = json.load(open(os.path.join(os.path.dirname(os.path.dirname(__file__)), "lab", "resultados", "nfl_mercados.json")))["anota_td"]
            _LAB = (o["td_por_acarreo"], o["td_por_target"], o.get("puntos_implicitos_base", 22.5), o.get("vida_media_partidos", 4))
        except Exception:
            _LAB = ()
    return _LAB


def implied_points(league, eid, home):
    """Puntos implícitos del equipo según el último total y hándicap de Pinnacle guardados ((total ± hándicap)/2)."""
    try:
        with history._lock:
            c = history._open()
            tot = c.execute("SELECT line FROM lines WHERE league=? AND eid=? AND book='pin' AND market='total' AND side='over' ORDER BY ts DESC LIMIT 1", (league, str(eid))).fetchone()
            sp = c.execute("SELECT line FROM lines WHERE league=? AND eid=? AND book='pin' AND market='spread' AND side='home' ORDER BY ts DESC LIMIT 1", (league, str(eid))).fetchone()
    except Exception:
        return None
    if not tot or not sp or tot[0] is None or sp[0] is None: return None
    return (tot[0] - sp[0]) / 2 if home else (tot[0] + sp[0]) / 2


def td_opportunity(games, implied):
    """P(anota ≥ 1 TD) = 1 − exp(−λ), λ = (acarreos·TD/acarreo + targets·TD/target) × puntos implícitos/22.5 (exp. 16, modelo M3)."""
    par = _td_params()
    if not par or not games or implied is None: return None
    tpc, tpt, base, hl = par
    import math
    w = [0.5 ** (i / hl) for i in range(len(games))]
    def ew(k):
        v = [float((g.get("s") or {}).get(k) or 0) for g in games]
        return sum(a * b for a, b in zip(w, v)) / sum(w)
    lam = (ew("rushingAttempts") * tpc + ew("receivingTargets") * tpt) * max(0.4, min(1.8, implied / base))
    return round(1 - math.exp(-lam), 4)


def _nv(o, u):
    return devig([am_to_prob(o), am_to_prob(u)])[0][0]


def fair_am(p):
    if not p or p <= 0 or p >= 1: return None
    d = 1 / p
    return round((d - 1) * 100) if d >= 2 else round(-100 / (d - 1))


async def scan(now=None):
    from . import data
    from .market import match_event
    from .propvalor import pin_props, roster
    from .intel import same_player
    now_dt = datetime.now(timezone.utc) if now is None else datetime.fromtimestamp(now, timezone.utc)
    now = int(now_dt.timestamp())
    board = []
    for league in LEAGUES_PM:
        fam = LEAGUES[league]["family"]
        try:
            pins = await pin_props(league)
            gs = await data.list_games(league); gs = gs[0] if isinstance(gs, tuple) else gs
        except Exception:
            continue
        evs = {}
        for p in pins or []: evs.setdefault(p["parent"], dict(id=p["parent"], home=p["home"], away=p["away"], start=p["start"]))
        for g in gs or []:
            st = data.parse_dt(g.get("date"))
            if g.get("state") != "pre" or not st or st > now_dt + timedelta(hours=SCAN_H): continue
            ev, _ = match_event(list(evs.values()), g["home"]["name"], g["away"]["name"], st)
            if not ev: continue
            try:
                r1, r2 = await asyncio.gather(roster(league, g["home"]["id"]), roster(league, g["away"]["id"]))
            except Exception:
                continue
            names = {**r1, **r2}
            team_of = {**{a: g["home"] for a in r1}, **{a: g["away"] for a in r2}}
            sem = asyncio.Semaphore(8)

            async def one(pin):
                aid = next((a for a, n in names.items() if same_player(n, pin["player"])), None)
                if not aid or pin["key"] not in P.STATS[fam]: return None
                async with sem:
                    mdl = await PM.model_for(league, aid, pin["key"], pin["line"])
                po = (mdl or {}).get("p_over")
                t = team_of.get(aid) or {}
                p2 = None
                if pin["key"] == "td":
                    try: p2 = td_opportunity((await P.gamelog(league, aid) or [])[:16], implied_points(league, g["id"], t is g["home"]))
                    except Exception: p2 = None
                return dict(aid=aid, player=names[aid], team=t.get("abbr") or t.get("name"), key=pin["key"], label=P.STATS[fam][pin["key"]][0],
                            line=pin["line"], p_model=po, mu=(round(mdl["mu"], 1) if mdl and mdl.get("mu") is not None else None),
                            p_pin=round(_nv(pin["over"], pin["under"]), 4), over_price=pin["over"], under_price=pin["under"],
                            hit10=(mdl or {}).get("hit10"), p_model2=p2)
            rows = [r for r in await asyncio.gather(*[one(p) for p in pins if p["parent"] == ev["id"]]) if r]
            item = dict(league=league, eid=str(g["id"]), start_ts=int(st.timestamp()), home=g["home"]["name"], away=g["away"]["name"], rows=rows)
            board.append(item)
            try:   # acarreos con ausencias (exp. 29c): experimental, no toca pm_preds
                from . import nfl_ausencias as NA
                try: est = await NA.estados_de([g["home"]["id"], g["away"]["id"]]) if any(r["key"] == NA.CLAVE for r in rows) else None
                except Exception: est = None
                NA.anotar(item, now, est)
            except Exception: pass
            if item["start_ts"] - now <= WINDOW_H * 3600:
                _record(item, now)
                try:   # versiones experimentales independientes (exp. 18): no tocan pm_preds
                    from . import experimentos as EX
                    EX.log_nfl(item, rows, now)
                except Exception:
                    pass
    return board


def _record(item, now):
    with history._lock:
        c = _db()
        for r in item["rows"]:
            if r.get("p_model") is None: continue
            cur = c.execute("SELECT id, line FROM pm_preds WHERE league=? AND eid=? AND aid=? AND key=?", (item["league"], item["eid"], r["aid"], r["key"])).fetchone()
            if cur is None:
                c.execute("""INSERT INTO pm_preds(league,eid,aid,player,team,key,label,line,p_model,mu,p_pin,over_price,under_price,close_p,start_ts,home,away,created_at,p_model2)
                             VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                          (item["league"], item["eid"], r["aid"], r["player"], r["team"], r["key"], r["label"], r["line"], r["p_model"], r["mu"], r["p_pin"],
                           r["over_price"], r["under_price"], r["p_pin"], item["start_ts"], item["home"], item["away"], now, r.get("p_model2")))
            elif cur[1] == r["line"] and item["start_ts"] > now:
                c.execute("UPDATE pm_preds SET close_p=? WHERE id=?", (r["p_pin"], cur[0]))
        c.commit()


async def grade(now=None):
    """Califica con el gamelog real de ESPN. Si el jugador no aparece en el juego 2 días después, se anula (no jugó)."""
    now = int(now or time.time())
    with history._lock:
        c = _db()
        pend = c.execute("SELECT id, league, eid, aid, key, line, start_ts FROM pm_preds WHERE status='PENDIENTE' AND start_ts<?", (now - 5 * 3600,)).fetchall() if c else []
    logs, n = {}, 0
    for pid, lg, eid, aid, key, line, sts in pend:
        if (lg, aid) not in logs:
            try: logs[(lg, aid)] = await P.gamelog(lg, aid)
            except Exception: logs[(lg, aid)] = None
        gl = logs[(lg, aid)]
        if gl is None: continue
        g = next((x for x in gl if str(x.get("eid")) == str(eid)), None)
        with history._lock:
            c = _db()
            if g is None:
                if now - sts > 2 * 86400:
                    c.execute("UPDATE pm_preds SET status='ANULADO', graded_at=?, note='no jugó (no aparece en su gamelog)' WHERE id=?", (now, pid))
                c.commit(); continue
            v = P.stat_value(LEAGUES[lg]["family"], key, g.get("s") or {})
            if v is None:
                c.execute("UPDATE pm_preds SET status='ANULADO', graded_at=?, note='ESPN no trae esa estadística' WHERE id=?", (now, pid))
            else:
                res = "over" if v > line else "under" if v < line else "push"
                c.execute("UPDATE pm_preds SET status='CALIFICADO', actual=?, result=?, graded_at=? WHERE id=?", (v, res, now, pid)); n += 1
            c.commit()
    return n


def validation_td():
    """Anotar TD: modelo actual vs modelo de oportunidades (exp. 16) vs Pinnacle, sólo filas con los dos modelos."""
    with history._lock:
        c = _db()
        rs = c.execute("SELECT p_model, p_model2, p_pin, result FROM pm_preds WHERE key='td' AND status='CALIFICADO' AND result IN ('over','under') AND p_model2 IS NOT NULL").fetchall() if c else []
    if not rs: return dict(n=0, estado="en medición")
    y = [1.0 if r[3] == "over" else 0.0 for r in rs]; n = len(rs)
    b = lambda j: round(sum((r[j] - v) ** 2 for r, v in zip(rs, y)) / n, 4)
    return dict(n=n, brier_actual=b(0), brier_oportunidades=b(1), brier_pinnacle=b(2), estado="en medición" if n < MIN_N_VERDICT else
                ("le gana a Pinnacle" if b(1) < b(2) else "no le gana a Pinnacle"))


def validation():
    with history._lock:
        c = _db()
        rs = c.execute("SELECT p_model, p_pin, close_p, result FROM pm_preds WHERE status='CALIFICADO' AND result IN ('over','under')").fetchall() if c else []
    n = len(rs)
    if not n: return dict(n=0, estado="en medición", nota=f"faltan {MIN_N_VERDICT} predicciones calificadas")
    y = [1.0 if r[3] == "over" else 0.0 for r in rs]
    bm = sum((r[0] - v) ** 2 for r, v in zip(rs, y)) / n
    bp = sum((r[1] - v) ** 2 for r, v in zip(rs, y)) / n
    dif = [(r, v) for r, v in zip(rs, y) if abs(r[0] - r[1]) >= 0.05]
    hit = sum(1 for r, v in dif if (r[0] > r[1]) == (v == 1.0))
    clv = [((r[2] - r[1]) if r[0] > r[1] else (r[1] - r[2])) * 100 for r, _ in dif if r[2] is not None]
    return dict(n=n, brier_modelo=round(bm, 4), brier_pinnacle=round(bp, 4), difiere_n=len(dif), difiere_acierto=(round(hit / len(dif), 3) if dif else None),
                clv_pp=(round(sum(clv) / len(clv), 2) if clv else None),
                estado=("en medición" if n < MIN_N_VERDICT else "le gana a Pinnacle" if bm < bp else "no le gana a Pinnacle: sólo informativo"),
                nota=(f"faltan {MIN_N_VERDICT - n} predicciones para evaluar" if n < MIN_N_VERDICT else None))


def shape(board):
    out = []
    for it in sorted(board, key=lambda x: x["start_ts"]):
        rows = []
        for r in it["rows"]:
            pm = r.get("p_model")
            rows.append(dict({k: v for k, v in r.items() if k != "hit10"}, diff_pp=None if pm is None else round((pm - r["p_pin"]) * 100, 1),
                             fair_over=fair_am(r["p_pin"]), fair_under=fair_am(1 - r["p_pin"]),
                             hit10=(r.get("hit10") or {}).get("pct")))
        rows.sort(key=lambda r: (r["team"] or "", r["key"], r["player"]))
        out.append({k: v for k, v in it.items() if k != "rows"} | dict(rows=rows))
    return out


async def endpoint():
    if time.time() - _C["ts"] > 600:
        try: _C.update(board=await scan(), ts=time.time())
        except Exception as ex: _C["err"] = str(ex)[:120]
    return dict(games=shape(_C["board"]), validation=validation(), validation_td=validation_td(), ts=_C["ts"] or None,
                note="En medición: modelo NRNM vs. precio justo de Pinnacle. No hay momio de otra casa gratis para props de NFL, así que no son picks.")
