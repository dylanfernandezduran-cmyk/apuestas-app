"""Panel de proveedores de datos (sólo lectura): estado, consumo contra el cupo, errores, frescura, cobertura y cruces entre fuentes.
Las llaves viven sólo como secretos de GitHub Actions (variables de entorno del build). Aquí nunca se lee ni se publica su valor:
sólo si existe o no. Nada se inventa: sin consultas reales no hay estado, y sin datos de dos fuentes no hay cruce."""
import os, time
from datetime import datetime
from zoneinfo import ZoneInfo
from . import history
from . import cache as HC

CDMX = ZoneInfo("America/Mexico_City")
STALE_MIN = 180          # una fuente que se consulta en cada corrida y lleva más de 3 h sin responder se marca como vieja
HOLGURA = 1.6            # las que se consultan cada N horas se marcan viejas sólo si pasó 1.6 veces ese intervalo (y al menos 3 h)
DIFF_PP = 2.0            # dos fuentes que difieren más de 2 pp en la misma casa y el mismo lado: desfase
MAX_GAP_MIN = 60       # si nuestro primer dato llegó más de 1 h DESPUÉS, no es comparable
ACTIVE_H = 36            # partidos con cuotas en las últimas 36 h = cobertura actual

# Proveedores. `books` = prefijo/ids de casa en la tabla común `lines`; `hosts` = dominios consultados.
PROVIDERS = [
    dict(id="pinnacle", name="Pinnacle", kind="Cuotas sharp", hosts=["guest.api.arcadia.pinnacle.com"], books=["pin"], key=None,
         gives="Línea sharp para el precio justo (sin margen), props de NFL, córners y tarjetas.",
         limit="Sin cupo publicado · tope propio por corrida", rights="API pública de invitado. Se usa para calcular el precio justo."),
    dict(id="actionnetwork", name="Action Network", kind="Casas de EE. UU. + % de apuestas", hosts=["api.actionnetwork.com"], books=["an"], key=None,
         gives="DraftKings, FanDuel, BetMGM, Caesars, BetRivers, bet365, Fanatics, Unibet; apertura; % de boletos y de dinero.",
         limit="Sin cupo publicado · tope propio por corrida", rights="Endpoint público. Se muestra como referencia."),
    dict(id="oddspapi", name="OddsPapi", kind="300+ casas · Winpot MX", hosts=["api.oddspapi.io"], books=[], key="ODDSPAPI_KEY",
         gives="Winpot MX y Pinnacle por torneo (NBA, NFL, NHL, MLB, Liga MX y fútbol europeo) para «Casinos MX»; todas las casas por partido de fútbol. Caliente: restringido en el plan gratis.",
         limit="Plan gratis 250 consultas/mes · tope propio 8 al día y 240 al mes", rights="Plan gratis. Uso comercial: revisar sus términos."),
    dict(id="espn", name="ESPN", kind="Calendario, marcadores, estadísticas", hosts=["site.api.espn.com", "sports.core.api.espn.com", "site.web.api.espn.com"],
         books=[], key=None, gives="Partidos, resultados para calificar, estadísticas, alineaciones y líneas de props.",
         limit="Sin cupo publicado (API no oficial)", rights="API pública no documentada."),
    dict(id="theoddsapi", name="The Odds API", kind="Cuotas EE. UU. + Pinnacle + offshore", hosts=["api.the-odds-api.com"], books=[],
         key="THE_ODDS_API_KEY", ext=True,
         gives="Ganador, hándicap y total de NBA, NFL, NHL y MLB en 10 casas (Pinnacle, DraftKings, FanDuel, BetMGM, Caesars, Bovada, BetOnline…).",
         limit="Plan gratis 500 créditos/mes · tope propio 12 al día y 420 al mes (3 créditos por deporte, cada 12 h)", rights="Plan gratis."),
    dict(id="therundown", name="TheRundown", kind="Cuotas EE. UU.", hosts=["therundown.io"], books=[], key="RUNDOWN_API_KEY", ext=True,
         gives="Ganador, hándicap y total de DraftKings, FanDuel y BetMGM (5 min de retraso en el plan gratis). Sirve de verificación.",
         limit="Plan gratis 20,000 datos/día, 1 consulta/s · tope propio 40 consultas al día", rights="Plan gratis: mostrar sus datos en una app pública requiere plan Pro; aquí sólo se usan para verificar."),
    dict(id="propline", name="PropLine", kind="Props NBA/NHL por casa + periodos", hosts=["api.prop-line.com"], books=[], key="PROPLINE_API_KEY", ext=True,
         gives="Props de NBA y NHL en DraftKings, FanDuel, Bovada, Unibet, PrizePicks y Underdog; cuartos, mitades, periodos y totales por equipo.",
         limit="Plan gratis 1,000 consultas/día · tope propio 600 al día, cada 2 h", rights="Plan gratis: histórico, cierre y movimiento de PropLine son de paga (aquí se usan fotos propias)."),
    dict(id="betstack", name="BetStack", kind="Consenso + casas EE. UU.", hosts=["api.betstack.dev"], books=[], key="BETSTACK_API_KEY", ext=True,
         gives="Ganador, hándicap y total de NBA, NFL, NHL y MLB: consenso del mercado y DraftKings / FanDuel. Una consulta por corrida, rotando.",
         limit="Gratis para siempre, 1 consulta por minuto · tope propio 150 al día", rights="Gratis «para la mayoría de las apps»; términos de exhibición por verificar."),
    dict(id="bettingdata", name="Betting Data API", kind="Ganador EE. UU. (plan gratis)", hosts=["api.bettingdataapi.com"], books=[],
         key="BETTINGDATA_API_KEY", ext=True,
         gives="Ganador de NFL, NBA y MLB en casas grandes de EE. UU. (Pinnacle, props e histórico sólo en el plan de $99).",
         limit="Plan gratis 25 consultas/día · tope propio 20 al día, cada 6 h", rights="Términos de exhibición por verificar."),
    dict(id="oddslink", name="OddsLink", kind="Pinnacle + 60 casas por vía autorizada", hosts=["oddslink.app"], books=[],
         key="ODDSLINK_API_KEY", ext=True,
         gives="Ganador, hándicap y total de NBA, NFL, NHL y MLB en todas sus casas, incluida Pinnacle, con una sola consulta por liga.",
         limit="Plan gratis 1,000 consultas/mes, sin tarjeta ni cobros extra · tope propio 30 al día y 900 al mes, cada 3 h",
         rights="Sus términos permiten mostrar los datos en una app propia; no permiten revenderlos ni publicarlos como otra API."),
    dict(id="sportsgameodds", name="SportsGameOdds", kind="Props de NBA en 4 casas", hosts=["api.sportsgameodds.com"], books=[],
         key="SPORTSGAMEODDS_API_KEY", ext=True,
         gives="Puntos, rebotes y asistencias por jugador en FanDuel, DraftKings, BetMGM y Caesars (el plan gratis se actualiza cada 10 min).",
         limit="Plan gratis 2,500 partidos/mes y 10 consultas/min · tope propio 75 al día y 2,300 al mes, cada 4 h",
         rights="Se puede mostrar dentro de una app propia con valor adicional; no se puede revender ni publicar como descarga o API."),
    dict(id="sportwizzard", name="SportWizzard", kind="Cuotas + apps de props (DFS)", hosts=["api.sportwizzard.com"], books=[],
         key="SPORTWIZZARD_API_KEY", ext=True,
         gives="Cuotas normalizadas de casas y apps de props. Esquema público incompleto: sólo se lee lo que se reconoce.",
         limit="Llave gratis sin tarjeta (límite no publicado) · tope propio 40 consultas al día", rights="Términos de uso de datos por verificar."),
]
OTHERS = [("RotoWire", "rotowire.com"), ("DailyFaceoff", "dailyfaceoff.com"), ("CBS Sports", "cbssports.com"), ("Covers", "covers.com"),
          ("Open-Meteo", "open-meteo.com"), ("MLB Stats", "statsapi.mlb.com"), ("Baseball Savant", "baseballsavant.mlb.com"), ("Understat", "understat.com")]
# OddsPapi slug -> id de casa de Action Network en `lines` (mismas casas, fuentes independientes)
CROSS_BOOKS = {"draftkings": "an68", "fanduel": "an69", "bet365": "an79", "caesars": "an123", "betrivers": "an71", "fanatics": "an2988"}
_persisted = {}


def _c():
    c = history._open()
    if c is None: return None
    c.execute("""CREATE TABLE IF NOT EXISTS prov_log(day TEXT, provider TEXT, ok INTEGER, fail INTEGER, last_ok INTEGER, last_err_ts INTEGER,
                 last_err TEXT, PRIMARY KEY(day, provider))""")
    return c


def has_key(env):
    """Sólo dice si la llave existe; nunca devuelve su valor."""
    return bool((os.environ.get(env) or "").strip()) if env else True


def _host_rows(hosts):
    """Suma las estadísticas de esta corrida para los dominios del proveedor (coincidencia por sufijo)."""
    by = (HC.STATS.get("by_host") or {})
    agg = dict(ok=0, fail=0, calls=0, last_ok=None, last_err_ts=None, last_err=None)
    for h, v in by.items():
        if not any(h == x or h.endswith("." + x) or h.endswith(x) for x in hosts): continue
        agg["ok"] += v.get("ok", 0); agg["fail"] += v.get("fail", 0); agg["calls"] += v.get("misses", 0)
        if v.get("last_ok") and (agg["last_ok"] or 0) < v["last_ok"]: agg["last_ok"] = v["last_ok"]
        if v.get("last_err_ts") and (agg["last_err_ts"] or 0) < v["last_err_ts"]:
            agg["last_err_ts"] = v["last_err_ts"]; agg["last_err"] = v.get("last_err")
    try:
        from .sources import STATUS
        for url, v in STATUS.items():
            if not any(x in url for x in hosts): continue
            if v.get("ok"):
                agg["ok"] += 1; agg["last_ok"] = max(agg["last_ok"] or 0, v["ts"])
            else:
                agg["fail"] += 1
                if (agg["last_err_ts"] or 0) < v["ts"]: agg["last_err_ts"] = v["ts"]; agg["last_err"] = "sin respuesta"
    except Exception:
        pass
    return agg


def _persist(pid, agg, now):
    """Acumula por día lo que pasó en esta corrida (sólo el incremento, así llamar dos veces no duplica)."""
    prev = _persisted.get(pid, (0, 0))
    d_ok, d_fail = agg["ok"] - prev[0], agg["fail"] - prev[1]
    _persisted[pid] = (agg["ok"], agg["fail"])
    day = datetime.fromtimestamp(now, CDMX).strftime("%Y-%m-%d")
    with history._lock:
        c = _c()
        if c is None: return
        if d_ok or d_fail:
            c.execute("""INSERT INTO prov_log(day, provider, ok, fail, last_ok, last_err_ts, last_err) VALUES(?,?,?,?,?,?,?)
                         ON CONFLICT(day, provider) DO UPDATE SET ok = ok + excluded.ok, fail = fail + excluded.fail,
                         last_ok = COALESCE(MAX(COALESCE(last_ok,0), COALESCE(excluded.last_ok,0)), last_ok),
                         last_err_ts = CASE WHEN COALESCE(excluded.last_err_ts,0) > COALESCE(last_err_ts,0) THEN excluded.last_err_ts ELSE last_err_ts END,
                         last_err = CASE WHEN COALESCE(excluded.last_err_ts,0) > COALESCE(last_err_ts,0) THEN excluded.last_err ELSE last_err END""",
                      (day, pid, max(d_ok, 0), max(d_fail, 0), int(agg["last_ok"]) if agg["last_ok"] else None,
                       int(agg["last_err_ts"]) if agg["last_err_ts"] else None, agg["last_err"]))
            c.commit()


def _history(pid, now, days=7):
    """Últimos días guardados: consultas buenas/fallidas, última vez que respondió y último error."""
    with history._lock:
        c = _c()
        if c is None: return dict(days=[], last_ok=None, last_err=None, last_err_ts=None)
        rows = c.execute("SELECT day, ok, fail, last_ok, last_err_ts, last_err FROM prov_log WHERE provider=? ORDER BY day DESC LIMIT ?", (pid, days)).fetchall()
    last_ok = max((r[3] or 0 for r in rows), default=0) or None
    er = max(rows, key=lambda r: r[4] or 0) if rows else None
    return dict(days=[dict(day=r[0], ok=r[1], fail=r[2]) for r in rows], last_ok=last_ok,
                last_err=er[5] if er and er[4] else None, last_err_ts=er[4] if er and er[4] else None)


def _state(p, agg, hist, now, extra=None):
    if p.get("key") and not has_key(p["key"]):
        return "sin_llave", "Sin llave: se agrega como secreto del repo en GitHub."
    if p.get("pending"):
        return "no_conectado", "Llave lista, falta conectar el adaptador." if has_key(p.get("key")) else "Opcional: no configurado."
    if extra and extra.get("sin_creditos"):
        return "sin_cupo", "Créditos gratis agotados: no trae cuotas nuevas hasta que el proveedor los renueve. Sus precios viejos no se usan."
    if extra and extra.get("cap_reached"):
        return "tope", "Tope del día alcanzado a propósito; vuelve a revisar mañana."
    last_ok = max(agg["last_ok"] or 0, hist["last_ok"] or 0) or None
    bu = (extra or {}).get("blocked_until")
    if bu and bu > now:
        por = "se acabó el cupo gratis de este proveedor" if (extra or {}).get("blocked_why") == "cupo" else "el proveedor pidió ir más lento"
        return "pausa", f"En pausa: {por}. Se vuelve a intentar después de las {_hora(bu, now)}."
    if agg["fail"] and not agg["ok"]:
        return "error", f"Falló en esta corrida: {agg['last_err'] or 'sin respuesta'}."
    if extra and extra.get("espera"):
        return "en_espera", extra["espera"]
    cada = (extra or {}).get("every_h") or 0
    if last_ok and now - last_ok <= max(STALE_MIN * 60, cada * 3600 * HOLGURA):
        prox = (extra or {}).get("next_run")
        return "ok", "Respondiendo." + (f" Se consulta cada {cada} h; la siguiente toca hacia las {_hora(max(prox, now), now)}." if cada > 1 and prox else "")
    if last_ok:
        return "viejo", f"Última respuesta hace {round((now - last_ok) / 3600, 1)} h" + (f" (se consulta cada {cada} h)." if cada else ".")
    return "sin_datos", "Todavía sin consultas registradas."


def _hora(ts, now):
    d = datetime.fromtimestamp(ts, CDMX)
    return d.strftime("%H:%M") + ("" if d.date() == datetime.fromtimestamp(now, CDMX).date() else f" del {d.day}/{d.month}")


def coverage(now=None):
    """Partidos con cuotas en las últimas 36 h, por liga: cuántos tienen Pinnacle (precio justo), cuántos casas de EE. UU. y cuántos ambas."""
    now = now or time.time()
    with history._lock:
        c = history._open()
        if c is None: return []
        act = c.execute("SELECT DISTINCT league, eid FROM lines WHERE ts>=?", (int(now - ACTIVE_H * 3600),)).fetchall()
        out = {}
        for lg, eid in act:
            r = c.execute("SELECT MAX(book='pin'), MAX(book LIKE 'an%' AND book NOT IN ('an15','an30')) FROM lines WHERE league=? AND eid=?", (lg, eid)).fetchone()
            o = out.setdefault(lg, dict(league=lg, games=0, pin=0, an=0, both=0, no_fair=0))
            o["games"] += 1; o["pin"] += bool(r[0]); o["an"] += bool(r[1]); o["both"] += bool(r[0] and r[1])
            o["no_fair"] += (not r[0])
    return sorted(out.values(), key=lambda x: -x["games"])


def _am2p(a):
    if a is None: return None
    a = float(a)
    d = 1 + a / 100 if a > 0 else 1 + 100 / -a if a < 0 else None
    return 1 / d if d else None


def _line_at(c, lg, eid, book, side, ts):
    """Momio ML de `book` vigente a la hora `ts` (el último cambio antes; si no hay, el primero después)."""
    r = c.execute("SELECT price, ts FROM lines WHERE league=? AND eid=? AND book=? AND market='ml' AND side=? AND ts<=? ORDER BY ts DESC LIMIT 1",
                  (lg, eid, book, side, ts)).fetchone()
    if not r:
        r = c.execute("SELECT price, ts FROM lines WHERE league=? AND eid=? AND book=? AND market='ml' AND side=? AND ts>? ORDER BY ts LIMIT 1",
                      (lg, eid, book, side, ts)).fetchone()
    return r


def cross_check(now=None):
    """Misma casa, dos fuentes independientes (OddsPapi vs. Pinnacle directo / Action Network), a la misma hora.
    Diferencias > 2 pp = desfase (cuota vieja o dato roto en una de las dos). Sirve para saber en cuál confiar."""
    import json
    now = now or time.time()
    out, agree, total = [], 0, 0
    with history._lock:
        c = history._open()
        if c is None: return dict(pairs=0, agree=0, items=[])
        try:
            rows = c.execute("SELECT league, eid, home, away, books, ts FROM mas_casas WHERE ts>=?", (int(now - 3 * 86400),)).fetchall()
        except Exception:
            rows = []
        for lg, eid, h, a, books, ts in rows:
            b = json.loads(books)
            pairs = [("pinnacle", "pin", "Pinnacle")] + [(s, bid, s) for s, bid in CROSS_BOOKS.items()]
            for slug, bid, nm in pairs:
                row = b.get(slug)
                if not row: continue
                for side in ("home", "draw", "away"):
                    if side not in row: continue
                    r = _line_at(c, lg, eid, bid, side, ts)
                    if not r or r[0] is None: continue
                    p_ours, p_op = _am2p(r[0]), 1 / row[side]
                    if p_ours is None: continue
                    gap_min = round(abs(ts - r[1]) / 60)
                    # sólo comparable si nuestro dato estaba vigente cerca de esa hora (cambió antes y no hay otro cambio cerca)
                    if r[1] > ts and gap_min > MAX_GAP_MIN: continue
                    total += 1
                    diff = round((p_op - p_ours) * 100, 1)
                    if abs(diff) <= DIFF_PP: agree += 1
                    else:
                        out.append(dict(league=lg, eid=eid, game=f"{h} vs {a}", book=nm, side=side, oddspapi=round(row[side], 3),
                                        ours=round(1 / p_ours, 3), diff_pp=diff, gap_min=gap_min))
        # proveedores con llave (The Odds API, TheRundown, SportWizzard) contra Pinnacle directo / Action Network
        try:
            from . import cuotas_ext as CX
            ext = c.execute("SELECT provider, league, eid, book, market, side, line, price, ts FROM ext_odds WHERE ts>=?",
                            (int(now - 2 * 86400),)).fetchall()
        except Exception:
            ext = []
        seen = set()
        for prov, lg, eid, book, mk, side, line, price, ts in ext:
            bid = CX.AN_OF.get(book)
            if not bid or bid == "an75" or (prov, lg, eid, book, mk, side) in seen: continue          # an75 (BetMGM) llega con lados cambiados y no se usa: no es un desfase
            seen.add((prov, lg, eid, book, mk, side))
            r = c.execute("SELECT price, line, ts FROM lines WHERE league=? AND eid=? AND book=? AND market=? AND side=? AND ts<=? ORDER BY ts DESC LIMIT 1",
                          (lg, eid, bid, mk, side, ts)).fetchone()
            if not r or r[0] is None: continue
            if mk != "ml" and (r[1] is None or line is None or abs(r[1] - line) > 1e-6): continue      # otra línea: no comparable
            p_ours = _am2p(r[0])
            if p_ours is None: continue
            total += 1
            diff = round((1 / price - p_ours) * 100, 1)
            if abs(diff) <= DIFF_PP: agree += 1
            else:
                out.append(dict(league=lg, eid=eid, game=f"{lg.upper()} {eid}", book=book, side=side, market=mk, line=line,
                                oddspapi=round(price, 3), ours=round(1 / p_ours, 3), diff_pp=diff, gap_min=round(abs(ts - r[2]) / 60), source=prov))
    out.sort(key=lambda x: -abs(x["diff_pp"]))
    return dict(pairs=total, agree=agree, agree_pct=round(100 * agree / total, 1) if total else None, items=out[:20])


def panel(now=None):
    now = now or time.time()
    provs = []
    for p in PROVIDERS:
        agg = _host_rows(p["hosts"])
        _persist(p["id"], agg, now)
        hist = _history(p["id"], now)
        extra = {}
        if p.get("ext"):
            try:
                from . import cuotas_ext as CX
                u = CX.status(now)[p["id"]]
                extra = dict(used_day=u["used_day"], cap_day=u["cap_day"], used_month=u["used_month"], cap_month=u["cap_month"],
                             free_month=u["free_month"] or u["cap_month"], unit=u["unit"], remaining=u["remaining"], remaining_ts=u["remaining_ts"],
                             used_official=u["used_official"], sin_creditos=u["sin_creditos"], every_h=u["every_h"],
                             next_run=(u["last_run"] + u["every_h"] * 3600) if u["last_run"] and u["every_h"] else None,
                             blocked_until=u["blocked_until"], blocked_why=u["blocked_why"],
                             cap_reached=u["used_day"] >= u["cap_day"] and not agg["fail"])
            except Exception:
                extra = {}
        elif p["id"] == "oddspapi":
            try:
                from . import mascasas as MC
                b = MC.budget(now)
                extra = dict(used_day=b["day"], cap_day=MC.MAX_DAY, used_month=b["month"], cap_month=MC.MAX_MONTH, free_month=250,
                             cap_reached=b["day"] >= MC.MAX_DAY and not agg["fail"], espera=MC.espera(now))
            except Exception:
                pass
        else:
            cap = None
            for h in p["hosts"]:
                cap = HC._budget_of(h) or cap
            if cap: extra = dict(used_run=sum(HC._budget_used.get(h, 0) for h in p["hosts"]), cap_run=cap)
            motivo = next((m for m in (HC.pausado(h, now) for h in p["hosts"]) if m), None)
            if motivo: extra["pausa_run"] = motivo
        st, note = _state(p, agg, hist, now, extra)
        if extra.get("pausa_run") and st == "ok":
            note = f"Respondió, pero después negó el acceso ({extra['pausa_run']}) y se dejó de consultar por esta corrida. Se muestra lo último guardado, con su hora."
        last_ok = max(agg["last_ok"] or 0, hist["last_ok"] or 0) or None
        provs.append(dict(id=p["id"], name=p["name"], kind=p["kind"], gives=p["gives"], limit=p["limit"], rights=p["rights"],
                          key_name=p.get("key"), key_ok=has_key(p.get("key")) if p.get("key") else None, state=st, note=note,
                          run=dict(ok=agg["ok"], fail=agg["fail"]), last_ok=int(last_ok) if last_ok else None,
                          last_err=agg["last_err"] or hist["last_err"], last_err_ts=int(agg["last_err_ts"] or hist["last_err_ts"] or 0) or None,
                          days=hist["days"], usage=extra or None))
    others = []
    for nm, host in OTHERS:
        agg = _host_rows([host])
        if not (agg["ok"] or agg["fail"]): continue
        others.append(dict(name=nm, ok=agg["ok"], fail=agg["fail"], last_ok=int(agg["last_ok"]) if agg["last_ok"] else None))
    try: cov = coverage(now)
    except Exception: cov = []
    try: cx = cross_check(now)
    except Exception: cx = dict(pairs=0, agree=0, items=[])
    ODDS = ("pinnacle", "actionnetwork", "oddspapi", "propline", "theoddsapi", "therundown", "sportwizzard", "betstack", "bettingdata", "oddslink", "sportsgameodds")
    active = [p for p in provs if p["id"] in ODDS and p["state"] in ("ok", "tope")]
    return dict(updated=int(now), providers=provs, others=others, coverage=cov, cross=cx, odds_sources_active=len(active), odds_sources_total=len(ODDS),
                note="Las llaves se guardan como secretos de GitHub Actions y sólo se usan en el servidor de publicación; la app nunca las recibe.")
