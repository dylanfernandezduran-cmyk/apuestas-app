"""Revisión continua de los picks abiertos: ¿lo que se registró era cierto?, ¿hoy todavía se puede apostar?

Dos preguntas separadas, porque la respuesta sirve para cosas distintas:
  origen  con los precios que había en el minuto del registro, ¿el pick cumplía? Si no, queda INVALIDADO para siempre.
  ahora   con los precios de esta corrida, ¿sigue cumpliendo el contrato? APROBADO · ESPERAR · PASS.
El registro original (línea, cuota, casa, probabilidad y EV guardados) NUNCA se toca: un pick invalidado se califica igual y cuenta en el récord.
Cada cambio de estado o de fase queda en `pick_estados` (sólo se inserta), así que se puede ver qué se sabía y cuándo.
"""
from __future__ import annotations

import json, statistics, time

from . import contrato as CT, history
from .market import AN_BOOKS
from .odds import am_to_dec, am_to_prob, devig

FASES = (("5 min", 300), ("15 min", 900), ("30 min", 1800), ("60 min", 3600), ("2 h", 7200), ("6 h", 21600), ("24 h", 86400))
MKT = {"ml": "ML", "spread": "Spread", "total": "Total"}
CASA = {f"an{k}": v[0] for k, v in AN_BOOKS.items() if v[1] in ("book", "dudosa")}
EXT = {"BetMGM": "betmgm", "DraftKings": "draftkings", "FanDuel": "fanduel", "BetRivers": "betrivers", "Fanatics": "fanatics", "Caesars": "caesars", "bet365": "bet365"}


def fase(start_ts, now):
    """Última marca que ya pasó (24 h, 6 h, 2 h, 60, 30, 15 y 5 min antes). Con más de un día por delante: «antes»."""
    r = start_ts - now
    return next((n for n, s in FASES if r <= s), "antes")


def _c():
    c = history._open()
    if c is not None:
        c.execute("""CREATE TABLE IF NOT EXISTS pick_estados(id INTEGER PRIMARY KEY AUTOINCREMENT, src TEXT, pick_id INTEGER, ts INTEGER, fase TEXT,
                     estado TEXT, codigo TEXT, motivo TEXT, datos TEXT)""")
        c.execute("CREATE INDEX IF NOT EXISTS ix_pest ON pick_estados(src, pick_id, ts)")
    return c


def _es_fut(league): return "." in league


def libros(c, league, eid, market, t, vivos=False):
    """Las casas tal como estaban en el momento t, con la forma del comparador (market.game_market). Con `vivos` sólo entran precios que la
    casa seguía publicando hace poco (tabla `seen`): un renglón de `lines` dice cuándo CAMBIÓ, no si sigue existiendo."""
    u = {}
    for b, s, ln, pr, ts in c.execute("SELECT book, side, line, price, ts FROM lines WHERE league=? AND eid=? AND market=? AND ts<=? ORDER BY ts", (league, str(eid), market, t)):
        u[(b, s)] = (ln, pr, ts)
    visto = history.seen_map(c, league, eid) if vivos else {}
    B, edad = {}, {}
    for (b, s), (ln, pr, ts) in u.items():
        if b != "pin" and b not in CASA: continue
        if vivos:
            ts = max(ts, visto.get(("lines", b, market, s, float(ln or 0)), 0))
            if t - ts > CT.EDAD_MAX: continue
        x = B.setdefault(b, dict(id=b, name="Pinnacle" if b == "pin" else CASA[b], kind="sharp" if b == "pin" else "book", ml={}, spread={}, total={}))
        x[market][s] = pr if market == "ml" else dict(line=ln, price=pr)
        edad[b] = min(edad.get(b, ts), ts)
    return list(B.values()), edad


def justa(books, league, market, side, line):
    """Pinnacle sin margen para exactamente esa apuesta; None si falta un lado, otra línea o (fútbol) el empate."""
    b = next((x for x in books if x["id"] == "pin"), None); otro = CT.OTRO.get(side)
    if not b or not otro: return None
    f = lambda s, ln: CT._celda(b, market, s, ln)
    ps = [f(side, line), f(otro, -line if market == "spread" and line is not None else line)]
    if market == "ml" and _es_fut(league): ps.append(b["ml"].get("draw"))
    return None if any(p is None for p in ps) else devig([am_to_prob(p) for p in ps])[0][0]


def linea_pin(books, market, side):
    b = next((x for x in books if x["id"] == "pin"), None)
    return ((b or {}).get(market) or {}).get(side, {}).get("line") if b and market != "ml" else None


def _segunda_fuente(c, r, ventana=3 * 3600):
    """Mejor cuota decimal que OTRA fuente vio en esa misma casa alrededor del registro. None = no hay con qué comparar."""
    try:
        v = [x[0] for x in c.execute("SELECT price FROM ext_odds WHERE provider<>'betstack' AND league=? AND eid=? AND book=? AND market=? AND side=? AND ABS(ts-?)<=? AND (?='ml' OR ABS(COALESCE(line,0)-?)<1e-9)",
                                     (r["league"], str(r["eid"]), EXT.get(r["book"], "-"), r["market"], r["selection"], r["created_at"], ventana, r["market"], r["line"] or 0))]
    except Exception: v = []
    return max(v) if v else None


def _pct(x): return f"{x:+.1f}%"


def origen(c, r):
    """¿El pick era cierto cuando se registró? -> dict(ok, codigo, motivo, p, ev)."""
    if r["market"] not in MKT: return dict(ok=False, codigo="sin_pinnacle", motivo="Pinnacle no publica este mercado: no había con qué comprobar el valor", p=None, ev=None)
    B, _ = libros(c, r["league"], r["eid"], r["market"], r["created_at"] + 90)
    p = justa(B, r["league"], r["market"], r["selection"], r["line"]); d = am_to_dec(r["odds"]); ev = None if p is None else round((p * d - 1) * 100, 2)
    o = dict(ok=True, codigo="ok", motivo="cumplía al registrarse", p=None if p is None else round(p, 4), ev=ev)
    if p is None:
        o.update(ok=False, codigo="sin_pinnacle", motivo="se registró sin precio de Pinnacle para comparar: el «valor» salía de comparar a la casa consigo misma")
    elif ev <= 0:
        o.update(ok=False, codigo="ev_falso", motivo=f"al registrarlo, contra Pinnacle el EV ya era {_pct(ev)}")
    elif r["book"] in CT.DUDOSAS.values() or r["book"] == "BetMGM":
        s = _segunda_fuente(c, r)
        if s is None or s < d * 0.99:
            o.update(ok=False, codigo="precio_falso", motivo="la cuota de BetMGM llegó de una fuente que entrega los lados cambiados" + (f"; otra fuente la tenía en {s:.2f}, no en {d:.2f}" if s else " y ninguna otra la confirma"))
    return o


def ahora(c, r, now, ctx=None):
    """El mismo contrato, con los precios de esta corrida y para la MISMA apuesta (mercado, lado y línea)."""
    from . import quality as Q
    ctx = ctx or {}
    B, ed = libros(c, r["league"], r["eid"], r["market"], now, vivos=True)
    p = justa(B, r["league"], r["market"], r["selection"], r["line"]); q = CT.mejor_precio(dict(books=B), r["market"], r["selection"], r["line"], p)
    lp = linea_pin(B, r["market"], r["selection"]); need = Q.need_ev(dict(market=MKT.get(r["market"]), side=r["selection"]), dict(family="soccer" if _es_fut(r["league"]) else None))
    o = dict(p=None if p is None else round(p, 4), casa=(q or {}).get("book"), cuota=(q or {}).get("price"), n_casas=(q or {}).get("n_casas", 0), descartados=(q or {}).get("descartados") or [],
             ev=None if p is None or not q else round((p * am_to_dec(q["price"]) - 1) * 100, 2), exige=need, linea_pinnacle=lp, pin_ts=ed.get("pin"), casas_ts=max([v for k, v in ed.items() if k != "pin"], default=None))
    if p is not None:
        from .reporte import min_price
        o["justa"] = round(1 / p, 3); am, dec = min_price(p, need); o["min_price"], o["min_dec"] = (am, dec) if dec and dec >= CT.DEC_MIN else (-166, CT.DEC_MIN)
    if lp is not None and r["line"] is not None and abs(lp - r["line"]) > 1e-9:
        o.update(estado=CT.PASS, codigo="linea_movida", motivo=f"Pinnacle movió la línea de {r['line']:g} a {lp:g}: esa apuesta ya no tiene precio justo con qué compararla"); return o
    x = CT.revisar(dict(price=o["cuota"], book=o["casa"], ev_pin=o["ev"], nv_src="Pinnacle" if p is not None else None, book_real=bool(q), respaldo=bool(q and q["respaldo"]),
                        edad_s=now - min(ed.values()) if ed else None), need, ctx)
    if x is None: o.update(estado=CT.APROBADO, codigo="ok", motivo=f"sigue pagando {am_to_dec(o['cuota']):.2f} en {o['casa']} ({_pct(o['ev'])} contra Pinnacle)")
    else: o.update(estado=x[0], codigo=x[1], motivo=x[2] if x[1] not in ("sin_valor", "precio_cerca") else f"hoy la mejor cuota real es {am_to_dec(o['cuota']):.2f} ({_pct(o['ev'])} contra Pinnacle); vuelve a valer desde {o['min_dec']:.2f}")
    return o


def uno(c, r, now, ctx=None):
    """Origen + ahora de un pick registrado -> dict(estado, codigo, motivo, fase, origen, ahora). No escribe nada."""
    o = origen(c, r); h = ahora(c, r, now, ctx)
    e = (CT.INVALIDADO, o["codigo"], o["motivo"]) if not o["ok"] else (h["estado"], h["codigo"], h["motivo"])
    return dict(estado=e[0], codigo=e[1], motivo=e[2], fase=fase(r["start_ts"], now), origen=o, ahora=h)


SIN_INVALIDOS = "id NOT IN (SELECT pick_id FROM pick_estados WHERE src='pick' AND estado='INVALIDADO')"      # para armar parlays, escaleras y alertas


def _guardar(c, src, pid, now, fs, estado, codigo, motivo, datos):
    u = c.execute("SELECT fase, estado, codigo FROM pick_estados WHERE src=? AND pick_id=? ORDER BY id DESC LIMIT 1", (src, pid)).fetchone()
    if u and tuple(u) == (fs, estado, codigo): return False
    c.execute("INSERT INTO pick_estados(src,pick_id,ts,fase,estado,codigo,motivo,datos) VALUES(?,?,?,?,?,?,?,?)", (src, pid, now, fs, estado, codigo, motivo, json.dumps(datos, ensure_ascii=False)))
    return True


def _filas(c, sql, a=()):
    cur = c.execute(sql, a); k = [d[0] for d in cur.description]
    return [dict(zip(k, r)) for r in cur.fetchall()]


def ultimos(src="pick"):
    """{pick_id: último estado}. Lo usan las listas de picks: un INVALIDADO no se enseña como recomendación."""
    with history._lock:
        c = _c()
        if c is None: return {}
        return {r["pick_id"]: r for r in _filas(c, "SELECT * FROM pick_estados WHERE id IN (SELECT MAX(id) FROM pick_estados WHERE src=? GROUP BY pick_id)", (src,))}


_ULT = dict(k=None, d={})


def _vigentes():
    """`ultimos()` sin releer la tabla mientras no haya filas nuevas (las listas preguntan pick por pick)."""
    with history._lock:
        c = _c()
        if c is None: return {}
        k = (id(c), c.execute("SELECT MAX(id) FROM pick_estados").fetchone()[0])
    if _ULT["k"] != k: _ULT.update(d=ultimos(), k=k)
    return _ULT["d"]


def candado(r):
    """None = un pick registrado y abierto se puede enseñar como recomendación activa; si no, dict(key, label, reason, estado).
    Falla cerrada: sin revisar todavía, o de un nivel que no es «con valor», no es una recomendación. Los calificados no pasan por aquí."""
    if (r.get("status") or "PENDIENTE") != "PENDIENTE": return None
    L = lambda e, m: dict(key="estado", label="Estado", reason=m, estado=e)
    if r.get("tier") != "valor": return L(None, "no es una recomendación: se registró sólo para medir")
    e = _vigentes().get(r.get("id"))
    if not e: return L(None, "sin revisar todavía con las reglas vigentes")
    return None if e["estado"] == CT.APROBADO else L(e["estado"], f"{e['estado'].capitalize()}: {e['motivo']}")


def frescura(c, now, ligas):
    """Hora REAL de la última vez que cada fuente entregó algo que se usa para decidir. Si falló, se ve vieja: no se simula."""
    out = []
    def add(nombre, usa, ts, tope):
        e = None if not ts else round((now - ts) / 60)
        out.append(dict(fuente=nombre, usa=usa, ts=ts, hace_min=e, estado="sin dato" if e is None else "vigente" if e <= tope else "vieja"))
    uno = lambda sql, a=(): (c.execute(sql, a).fetchone() or [None])[0]
    def seguro(sql, a=()):
        try: return uno(sql, a)
        except Exception: return None
    add("Pinnacle", "precio justo", seguro("SELECT MAX(ts) FROM seen WHERE src='lines' AND book='pin'"), 90)
    add("Action Network", "cuotas de casas y % de apuestas", seguro("SELECT MAX(ts) FROM seen WHERE src='lines' AND book LIKE 'an%'"), 90)
    add("PropLine", "segunda fuente de cuotas", seguro("SELECT MAX(ts) FROM seen WHERE src='propline'") or seguro("SELECT MAX(ts) FROM ext_odds WHERE provider='propline'"), 240)
    for lg in ligas: add(f"Lesiones {lg.upper()}", "disponibilidad de jugadores", seguro("SELECT MAX(seen) FROM inj_cur WHERE league=?", (lg,)), 180)
    add("Alineaciones", "titulares confirmados o proyectados", seguro("SELECT MAX(ts) FROM lineup_snap"), 360)
    g = [r[0] for r in c.execute("SELECT DISTINCT ts FROM lines WHERE ts>? ORDER BY ts", (now - 86400,))]; d = [b - a for a, b in zip(g, g[1:]) if b - a > 120]
    return out, (round(statistics.median(d) / 60) if len(d) >= 5 else None)


async def board(now=None):
    """Revisa todo lo abierto, guarda los cambios y devuelve el tablero (/api/estados)."""
    from . import data
    now = int(now or time.time())
    with history._lock:
        c = _c()
        if c is None: return dict(updated=now, picks=[], counts={}, fuentes=[])
        P = _filas(c, "SELECT * FROM picks WHERE status='PENDIENTE' AND tier='valor' AND start_ts>? ORDER BY start_ts", (now,))
    ctx = {}
    for lg, eid in {(r["league"], str(r["eid"])) for r in P}:
        try: a = await data.analyze(lg, eid)
        except Exception: a = None
        L = ((a or {}).get("lineups") or {}).get("sides") or {}
        ctx[(lg, eid)] = dict(((a or {}).get("picks") or {}).get("ctx") or {}, _al={k: v.get("status") for k, v in L.items() if isinstance(v, dict)})
    out = []
    with history._lock:
        c = _c()
        for r in P:
            x = ctx.get((r["league"], str(r["eid"]))) or {}; u = uno(c, r, now, x)
            _guardar(c, "pick", r["id"], now, u["fase"], u["estado"], u["codigo"], u["motivo"], dict(origen=u["origen"], ahora=u["ahora"], alineacion=x.get("_al")))
            H = _filas(c, "SELECT ts, fase, estado, codigo, motivo FROM pick_estados WHERE src='pick' AND pick_id=? ORDER BY id", (r["id"],))
            out.append(dict(id=r["id"], src="pick", league=r["league"], eid=str(r["eid"]), home=r["home"], away=r["away"], start_ts=r["start_ts"], label=r["label"], market=r["market"], line=r["line"], odds=r["odds"], book=r["book"],
                            p_registrada=r["p_final"], ev_registrado=r["ev"], created_at=r["created_at"], alineacion=x.get("_al") or None, historia=H[-12:], **u))
        out += _extras(c, now)
        F, cada = frescura(c, now, sorted({r["league"] for r in P if r["league"] in ("nba", "nfl", "nhl", "mlb")}) or ["nba", "nfl", "nhl"])
        inv = _filas(c, "SELECT p.id, p.label, p.league, p.eid, p.home, p.away, p.start_ts, p.odds, p.book, p.status, p.units, e.motivo, e.ts FROM pick_estados e JOIN picks p ON p.id=e.pick_id WHERE e.src='pick' AND e.estado='INVALIDADO' "
                       "AND e.id IN (SELECT MAX(id) FROM pick_estados WHERE src='pick' GROUP BY pick_id) ORDER BY p.start_ts DESC LIMIT 60")
        c.commit()
    n = {k: sum(1 for x in out if x["estado"] == k) for k in (CT.APROBADO, CT.ESPERAR, CT.PASS, CT.INVALIDADO)}
    return dict(updated=now, counts=n, picks=out, invalidados=inv, fuentes=F, cada_min=cada, fases=[f for f, _ in reversed(FASES)],
                nota="Se revisa en cada publicación del sitio" + (f" (en las últimas 24 h, cada {cada} min)" if cada else "") + ". Las marcas de 15 y 5 min antes sólo se cumplen si GitHub corre a tiempo: no se garantizan.",
                reglas=dict(cuota_minima=CT.DEC_MIN, casas=CT.CASAS_MIN, separacion_pct=CT.SEP_MAX * 100, edad_min=CT.EDAD_MAX // 60))


def extra(r):
    """Estado de un mercado extra registrado -> (estado, código, motivo)."""
    d = am_to_dec(r["price"])
    if r["book"] == "BetMGM": return CT.INVALIDADO, "precio_falso", "la cuota de BetMGM llegó de una fuente que entrega los lados cambiados y ninguna otra la confirma"
    if d < CT.DEC_MIN - 1e-9: return CT.PASS, "cuota_baja", f"paga {d:.2f}: se exige una cuota de {CT.DEC_MIN:.2f} o más"
    if not r.get("respaldo"): return CT.ESPERAR, "precio_solo", f"al registrarlo no se comprobó que otra casa respaldara la cuota de {r['book']}: confírmala antes"
    return CT.APROBADO, "ok", f"{r['book']} pagaba {d:.2f} al registrarlo, con respaldo de otras casas"


def _extras(c, now):
    """Mercados extra (mitades, cuartos, totales por equipo) abiertos: no hay historia por casa, así que sólo se comprueba lo que quedó guardado."""
    try: R = _filas(c, "SELECT * FROM extra_picks WHERE status='PENDIENTE' AND start_ts>? ORDER BY start_ts", (now,))
    except Exception: return []
    out = []
    for r in R:
        e = extra(r)
        fs = fase(r["start_ts"], now); _guardar(c, "extra", r["id"], now, fs, *e, dict(p=r["p_fair"], ev=r["ev"]))
        out.append(dict(id=r["id"], src="extra", league=r["league"], eid=str(r["eid"]), home=r["home"], away=r["away"], start_ts=r["start_ts"], label=r["label"], market=r["mkt"], line=r["line"], odds=r["price"], book=r["book"],
                        p_registrada=r["p_fair"], ev_registrado=r["ev"], created_at=r["created_at"], estado=e[0], codigo=e[1], motivo=e[2], fase=fs))
    return out
