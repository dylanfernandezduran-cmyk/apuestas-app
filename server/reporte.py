"""Motor de decisión NRNM por partido: cruza TODO y responde «¿hay una apuesta con valor real aquí?».

No es un resumen de estadísticas. Cada factor pesa según lo que ha DEMOSTRADO en el récord real, no con pesos inventados:

1. PRECIO (la ventaja comprobada): cada mercado del juego, principal, extras y props con valor ya registrados, contra la probabilidad
   SIN MARGEN de Pinnacle. Valor real = EV contra Pinnacle al mejor precio de una casa apostable. En el récord: valor sólo del
   modelo 51-42 (−0.3u); valor contra Pinnacle 18-10 (+9.6u) y CLV +3.7 pp.
2. FILTROS QUE EL RÉCORD PROBÓ:
   - línea o RLM en contra: 72-86 (−32u);
   - lado que el mercado no ve probable (< 50 % sin margen) como inclinación: 38-58 (−15.7u);
   - portero NHL cambiado: 13-21;
   - sin casa real (consenso de Action Network): no se puede apostar.
3. HISTORIAL DEL MISMO TIPO DE APUESTA: récord real del segmento (deporte × mercado × tipo, prop × estadística, extra × mercado).
   Un segmento con récord negativo y muestra suficiente baja de nivel; uno sin muestra se marca «sin prueba».
4. CONTEXTO VERIFICADO: lesiones o dudas clave, tickets contra dinero (sólo si hay dato real), descanso. Se muestra a favor o en
   contra, pero NO mueve el veredicto por sí solo (las «tendencias» y el «físico» no predijeron en el récord: 44.8 % y 47.4 %).

Veredicto:
- APOSTAR: hay al menos una opción que pasa el valor exigido contra Pinnacle y todos los filtros probados, y su segmento no es negativo.
- ESPERAR: la mejor opción limpia está cerca. Se da la CUOTA MÍNIMA a la que sí entraría (para comparar con tu casa: Playdoit, etc.).
- PASS: nada tiene ventaja. También se dice qué conviene evitar y por qué.
"""
from __future__ import annotations

import time

from . import contrato as CT
from .config import EV_PICK as EV_PIN_MIN

EV_SOCCER_MIN = 4.0
UNDER_BONUS = 0.5
NEAR_PP = 3.0          # «ESPERAR» si la mejor opción limpia está a ≤ 3 pp del valor exigido
SEG_MIN_N = 40         # muestra mínima para que el historial de un segmento cuente como evidencia
_SEG = dict(ts=0, data=None)
SOCCER = {"eng.1", "esp.1", "ita.1", "ger.1", "fra.1", "mex.1", "usa.1", "uefa.champions", "uefa.europa", "uefa.europa.conf",
          "uefa.nations", "concacaf.nations.league", "fifa.friendly", "fra.coupe_de_france", "esp.copa_del_rey", "eng.fa",
          "eng.league_cup", "ita.coppa_italia", "ger.dfb_pokal"}
MK_ES = {"ML": "Ganador", "Spread": "Hándicap", "Total": "Total", "BTTS": "Ambos anotan"}


def _fam(league):
    return "futbol" if league in SOCCER else league


def am_dec(a):
    return None if a is None else 1 + (a / 100 if a > 0 else 100 / -a)


def dec_am(d):
    if not d or d <= 1: return None
    return round((d - 1) * 100) if d >= 2 else round(-100 / (d - 1))


def need_ev(league, market, side):
    """Valor exigido contra Pinnacle (los mismos umbrales con los que se publica)."""
    under = market == "Total" and side == "under"
    if league in SOCCER: return EV_SOCCER_MIN - (1.5 if under else 0.0)
    return EV_PIN_MIN - (UNDER_BONUS if under else 0.0)


def min_price(p_nv, need_pct):
    """Cuota mínima (americana y decimal) para tener `need_pct` % de valor con prob. justa `p_nv`."""
    if not p_nv or p_nv <= 0: return None, None
    d = (1 + need_pct / 100) / p_nv
    return dec_am(d), round(d, 2)


# ------------------------------------------------------------------ historial real por segmento
def segments():
    """Récord real (unidades a 1u) por segmento, desde la base del récord. Caché 30 min."""
    if _SEG["data"] is not None and time.time() - _SEG["ts"] < 1800: return _SEG["data"]
    out = {}
    try:
        from . import history
        with history._lock:
            c = history._open()
            for lg, mk, tier, w, l, u in c.execute(
                    "SELECT league, market, tier, SUM(status IN ('GANADO','MEDIO_GANADO')), SUM(status='PERDIDO'), SUM(COALESCE(units,0)) "
                    "FROM picks WHERE status IN ('GANADO','PERDIDO','MEDIO_GANADO') GROUP BY league, market, tier"):
                k = ("main", _fam(lg), (mk or "").lower(), tier or "-")
                a = out.setdefault(k, [0, 0, 0.0]); a[0] += w or 0; a[1] += l or 0; a[2] += u or 0
            for lg, key, w, l, u in c.execute(
                    "SELECT league, key, SUM(status='GANADO'), SUM(status='PERDIDO'), SUM(COALESCE(result_u,0)) FROM prop_picks "
                    "WHERE status IN ('GANADO','PERDIDO') GROUP BY league, key"):
                out[("prop", lg, key, "")] = [w or 0, l or 0, u or 0]
            for lg, code, w, l, u in c.execute(
                    "SELECT league, code, SUM(status='GANADO'), SUM(status='PERDIDO'), SUM(COALESCE(result_u,0)) FROM extra_picks "
                    "WHERE status IN ('GANADO','PERDIDO') GROUP BY league, code"):
                k = ("extra", _fam(lg), code or "", "")
                a = out.setdefault(k, [0, 0, 0.0]); a[0] += w or 0; a[1] += l or 0; a[2] += u or 0
    except Exception:
        out = {}
    _SEG.update(ts=time.time(), data=out)
    return out


def seg_todos(lg, market):
    """Récord del mercado en ese deporte, juntando todos los niveles (cuando todavía no hay picks con valor)."""
    s = segments(); return seg_view(None, [v for k, v in s.items() if k[:3] == ("main", _fam(lg), (market or "").lower())])


def seg_view(key, filas=None):
    filas = [segments().get(key) or (0, 0, 0.0)] if filas is None else filas
    w, l, u = (sum(f[i] for f in filas) for i in range(3))
    n = w + l
    if n < SEG_MIN_N:
        estado = "sin prueba"
    else:
        estado = "probado" if u > 0 else "negativo"
    return dict(record=f"{w}-{l}", n=n, units=round(u, 1), roi=(round(100 * u / n, 1) if n else None), estado=estado)


def _motivo_contra(k):
    """Texto de «Evitar»: dice qué se movió. «movimiento» = Pinnacle bajó la probabilidad de este lado;
    «rlm» = el % de dinero va al otro lado (o la línea se mueve contra el lado público), aunque el precio no se haya movido."""
    return "Pinnacle bajó su probabilidad desde la apertura" if k == "movimiento" else "el dinero profesional va al otro lado"


# ------------------------------------------------------------------ opciones del partido
def _main_options(out):
    from . import quality as Q
    lg = (out.get("game") or {}).get("league")
    pk = out.get("picks") or {}
    tier_of = (pk.get("lean") or {}).get("tier")
    opts = []
    for c in pk.get("candidates") or []:
        if c.get("price") is None or c.get("market") not in MK_ES: continue
        an = None
        try: an = Q.panel(out, c, out.get("pred"))
        except Exception: pass
        mkt_against = Q.market_against(an) if an else None
        probable = Q.lean_probable(c)
        evp = c.get("ev_pin")
        need = need_ev(lg, c.get("market"), c.get("side"))
        fails = []
        r = CT.revisar(c, need, pk.get("ctx"))       # el mismo contrato que decide la publicación
        if r and r[1] not in ("sin_valor", "precio_cerca", "sin_pinnacle"): fails.append(r[2])
        if mkt_against: fails.append("la línea o el dinero se movió en contra (freno preventivo, en evaluación)")
        if evp is None: fails.append("sin precio de Pinnacle para comparar")
        elif evp < need: fails.append(f"valor contra Pinnacle {evp:+.1f}% (se exige {need:.1f}%)")
        if c.get("blocked"): fails.append(str(c.get("blocked")))
        if not fails and pk.get("published") is False: fails.append("no se publicó: " + str(pk.get("discard_reason") or "no pasa los filtros"))      # misma decisión que la lista de picks
        seg = seg_view(("main", _fam(lg), c["market"].lower(), "valor"))
        mn_am, mn_dec = (None, None) if c.get("blocked") else _piso(min_price(c.get("p_nv"), need))      # bloqueado por el récord: ningún precio lo arregla
        opts.append(dict(kind="principal", label=c.get("label"), market=MK_ES.get(c["market"], c["market"]), side=c.get("side"), line=c.get("line"), price=c.get("price"), nv_src=c.get("nv_src"), book_real=c.get("book_real"),
                         book=c.get("book"), p_nv=c.get("p_nv"), p_model=c.get("p_final"), ev_pin=evp, need=need,
                         fair=dec_am(1 / c["p_nv"]) if c.get("p_nv") else None, min_price=mn_am, min_dec=mn_dec,
                         probable=probable, market_against=mkt_against, fails=fails, segment=seg,
                         money=(c.get("signals") or {}).get("money"), tickets=(c.get("signals") or {}).get("tickets"),
                         analysis=an, ok=not fails and seg["estado"] != "negativo"))
    return opts


def _piso(m):
    """La cuota de entrada nunca baja de la mínima de una recomendación (1.60)."""
    return m if not m or m[1] is None or m[1] >= CT.DEC_MIN else (-166, CT.DEC_MIN)


def _hay(c, tabla):
    return c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (tabla,)).fetchone() is not None


def _reg(kind, label, market, price, book, ev, p, seg, ts=None):
    fails = [f"paga {am_dec(price):.2f}: se exige una cuota de {CT.DEC_MIN:.2f} o más"] if am_dec(price) < CT.DEC_MIN - 1e-9 else []
    if kind == "extra" and book == "BetMGM": fails.append("la cuota viene de una fuente que falla (BetMGM de Action Network)")
    h = (time.time() - ts) / 3600 if ts else 0
    if h * 3600 > CT.EDAD_MAX: fails.append(f"cuota de hace {h:.0f} h: confirma que siga antes de jugarla")
    mn = _piso(min_price(p, EV_PIN_MIN))
    return dict(kind=kind, label=label, market=market, price=price, book=book, p_nv=p, ev_pin=ev, need=EV_PIN_MIN, fair=dec_am(1 / p) if p else None, min_price=mn[0], min_dec=mn[1],
                probable=(p or 0) >= 0.5, market_against=None, fails=fails, segment=seg, ok=not fails and seg["estado"] != "negativo")


def _recorded_options(league, eid):
    """Props y mercados extra con valor YA registrados para este juego (pasaron sus propios filtros contra Pinnacle)."""
    opts = []
    try:
        # Se leen las filas y se suelta la base ANTES de pedir el historial del segmento: seg_view también la bloquea y, si su caché
        # estaba vacía, la corrida se quedaba colgada (el candado no es reentrante).
        from . import history
        with history._lock:
            c = history._open()
            props = c.execute("SELECT label, player, key, line, side, price, book, ev, p_pin, created_at FROM prop_picks WHERE league=? AND eid=? AND status='PENDIENTE' "
                              "ORDER BY ev DESC", (league, str(eid))).fetchall() if _hay(c, "prop_picks") else []
            extras = c.execute("SELECT label, code, price, book, ev, p_fair, created_at FROM extra_picks WHERE league=? AND eid=? AND status='PENDIENTE' ORDER BY ev DESC",
                               (league, str(eid))).fetchall() if _hay(c, "extra_picks") else []
        for label, player, key, line, side, price, book, ev, p_pin, ts in props:
            opts.append(_reg("prop", f"{player}: {'Más' if side == 'over' else 'Menos'} de {line} {label or key}", "Prop", price, book, ev, p_pin, seg_view(("prop", league, key, "")), ts))
        for label, code, price, book, ev, p, ts in extras:
            opts.append(_reg("extra", label, "Mercado extra", price, book, ev, p, seg_view(("extra", _fam(league), code or "", "")), ts))
    except Exception:
        pass
    return opts


# ------------------------------------------------------------------ casas de México (OddsPapi)
MX_FRESH_H = 6          # una foto de OddsPapi de hace más de 6 h ya no basta para decir APOSTAR (sólo ESPERAR / confirmar)
MX_SIDE = {"home": "home", "away": "away", "draw": "draw"}


def _mx_layer(out, main, now=None):
    """Para Ganador (1X2) de fútbol: mejor momio entre casas usables desde México según la foto diaria de OddsPapi,
    contra el MISMO precio justo de Pinnacle de la opción. Devuelve dict con la foto (o None) y marca cada opción con `mx`."""
    g = out.get("game") or {}
    if g.get("league") not in SOCCER: return None
    try:
        from . import mascasas as MC
        snap = MC.snapshot(g.get("league"), g.get("id"), now=now)
    except Exception:
        snap = None
    if not snap: return None
    books, ts = snap
    best = MC.best_mx(books)
    fair_op = MC.fair(books)
    now = now or time.time()
    age_h = round((now - ts) / 3600, 1)
    for o in main:
        if o.get("market") != MK_ES["ML"]: continue
        side = o.get("side")
        if side not in best: continue
        slug, dec = best[side]
        p = o.get("p_nv") or (fair_op or {}).get(side)
        if not p: continue
        ev = round((p * dec - 1) * 100, 2)
        o["mx"] = dict(book=slug, dec=round(dec, 3), am=dec_am(dec), ev=ev, ts=ts, age_h=age_h,
                       beats_us=(o.get("price") is not None and dec > am_dec(o["price"]) + 1e-9))
    rows = {k: dict(book=v[0], dec=round(v[1], 3), am=dec_am(v[1])) for k, v in best.items()}
    return dict(ts=ts, age_h=age_h, n_books=len(books), n_mx=sum(1 for b in books if MC.is_mx(b)), best=rows,
                fair=({k: round(v, 4) for k, v in fair_op.items()} if fair_op else None))


# ------------------------------------------------------------------ más fuentes con llave (The Odds API, TheRundown, SportWizzard)
EXT_MK = {"Ganador": "ml", "Hándicap": "spread", "Total": "total"}
EXT_FRESH_H = 13


def _ext_layer(out, main, now=None):
    """Mejor momio para la MISMA apuesta (mercado, lado y línea) en las fuentes con llave, contra el mismo precio justo de Pinnacle.
    Informativo: marca cada opción con `ext` si alguna casa de esas fuentes paga más que el mejor precio que ya teníamos."""
    g = out.get("game") or {}
    try:
        from . import cuotas_ext as CX
        rows = CX.latest(g.get("league"), g.get("id"))
    except Exception:
        rows = []
    if not rows: return None
    now = now or time.time()
    rows = [r for r in rows if now - r["ts"] <= EXT_FRESH_H * 3600]
    for o in main:
        mk = EXT_MK.get(o.get("market"))
        if not mk or not o.get("p_nv"): continue
        cand = [r for r in rows if r["market"] == mk and r["side"] == o.get("side")
                and (mk == "ml" or (r["line"] is not None and o.get("line") is not None and abs(r["line"] - float(o["line"])) < 1e-6))]
        cand = [r for r in cand if r["book"] not in ("pinnacle", "betstack")]      # Pinnacle es la referencia; «betstack» es consenso, no una casa
        if not cand: continue
        b = max(cand, key=lambda r: r["price"])
        ev = round((o["p_nv"] * b["price"] - 1) * 100, 2)
        o["ext"] = dict(book=b["book"], provider=b["provider"], dec=round(b["price"], 3), am=dec_am(b["price"]), ev=ev,
                        age_h=round((now - b["ts"]) / 3600, 1), n=len({(r["provider"], r["book"]) for r in cand}),
                        beats_us=(o.get("price") is not None and b["price"] > am_dec(o["price"]) + 1e-9))
    provs = sorted({r["provider"] for r in rows})
    return dict(providers=provs, n_books=len({r["book"] for r in rows}))


# ------------------------------------------------------------------ contexto verificado
def _context(out, best):
    pro, con = [], []
    an = (best or {}).get("analysis") or {}
    for s in an.get("signals") or []:
        if s.get("key") in ("tendencias", "fisico"): continue                 # no predijeron en el récord: sólo informativas
        det = (s.get("detail") or "").split(" · por casa")[0].split(" · entradas")[0].split(" · ganador del juego")[0]
        txt = f"{(s.get('label') or '').split(' (')[0]}: {det[:150]}"
        if s.get("verdict") == "a_favor": pro.append(txt)
        elif s.get("verdict") == "en_contra": con.append(txt)
    it = out.get("intel") or {}
    for side, x in ((it.get("sides") or {}).items() if isinstance(it.get("sides"), dict) else []):
        d = (x or {}).get("doubts") or []
        if d: con.append(f"Duda de último momento ({side}): " + ", ".join(str(y.get('name') if isinstance(y, dict) else y) for y in d[:3]))
    if best and best.get("money") is not None and best.get("tickets") is not None:
        gap = best["money"] - best["tickets"]
        if abs(gap) >= 10:
            (pro if gap > 0 else con).append(f"Dinero {best['money']}% vs tickets {best['tickets']}% en este lado (Action Network): "
                                             + ("el dinero grande va más que el público." if gap > 0 else "el público va más que el dinero grande."))
    return pro[:5], con[:5]


# ------------------------------------------------------------------ veredicto
def build(out):
    g = out.get("game") or {}
    if not g: return None
    lg, eid = g.get("league"), g.get("id")
    main = _main_options(out)
    mx = None
    try: mx = _mx_layer(out, main)
    except Exception: mx = None
    try: ext = _ext_layer(out, main)
    except Exception: ext = None
    # Confidence Score v2: se calcula y se REGISTRA (antes del inicio) para medirlo; todavía no filtra nada
    try:
        from . import confianza as CF
        for o in main: o["conf"] = CF.score(out, o)
        CF.log(out, main)
    except Exception:
        pass
    try:   # todas las opciones con lo que decía cada señal, antes del inicio: la base de la evaluación continua y de los cambios en simulación
        from . import vigilancia as VG
        VG.log(out, main)
    except Exception:
        pass
    try:   # campos por apuesta: intervalo con error de calibración real, apertura → actual, a favor / en contra, fuentes, cómo
        from . import detalle_apuesta as DA
        for o in main: o["det"] = DA.enrich(out, o)
    except Exception:
        pass
    rec = _recorded_options(lg, eid)
    allo = main + rec
    if not allo:
        return dict(verdict="PASS", title="PASS: sin momios para analizar",
                     summary="Todavía no hay precios de casas ni de Pinnacle para este partido.", options=[], avoid=[], pro=[], con=[])
    ok = sorted([o for o in allo if o["ok"] and (o.get("ev_pin") or -99) >= o["need"]], key=lambda o: -(o.get("ev_pin") or -99))
    clean = sorted([o for o in main if not o["market_against"] and o["probable"] and o.get("ev_pin") is not None and o["segment"]["estado"] != "negativo"],
                   key=lambda o: -(o["ev_pin"] - o["need"]))
    props = [o for o in rec if o["kind"] == "prop"]
    avoid = []
    for o in main:
        why = []
        if o["market_against"]: why.append(_motivo_contra(o["market_against"]))
        if not o["probable"] and (o.get("p_nv") or 0) < 0.45: why.append(f"el mercado le da {round(100 * (o.get('p_nv') or 0))}%")
        if o["segment"]["estado"] == "negativo": why.append(f"ese tipo de apuesta va {o['segment']['record']} ({o['segment']['units']:+}u)")
        if why: avoid.append(dict(label=o["label"], price=o["price"], why=" · ".join(why)))
    mx_ok = sorted([o for o in clean if (o.get("mx") or {}).get("ev") is not None and o["mx"]["ev"] >= o["need"]],
                   key=lambda o: -o["mx"]["ev"])
    best = ok[0] if ok else (mx_ok[0] if mx_ok else (clean[0] if clean else None))
    pro, con = _context(out, best)
    if not ok and mx_ok and mx_ok[0]["mx"]["age_h"] <= MX_FRESH_H:
        b = mx_ok[0]; m = b["mx"]
        verdict, title = "ESPERAR", f"ESPERAR: confirma {b['label']} a {m['dec']} en {_bk(m['book'])}"
        summary = (f"En EE. UU. no llega ({_am(b['price'])}, {b['ev_pin']:+.1f}%), pero {_bk(m['book'])} pagaba {m['dec']} ({_am(m['am'])}) "
                   f"hace {m['age_h']} h: valor {m['ev']:+.1f}% contra Pinnacle (se exige {b['need']:.1f}%). Va con el mercado y es el lado probable. "
                   f"Entra sólo si tu casa paga {b['min_dec']} ({_am(b['min_price'])}) o más.")
    elif ok:
        b = ok[0]
        verdict, title = "APOSTAR", f"APOSTAR: {b['label']} {_am(b['price'])} en {b.get('book') or '—'}"
        summary = (f"Valor real contra Pinnacle {b['ev_pin']:+.1f}% (se exige {b['need']:.1f}%). Prob. justa {_pc(b['p_nv'])}, "
                   f"cuota justa {_am(b['fair'])}. Entra hasta {_am(b['min_price'])} ({b['min_dec']}).")
    elif clean and clean[0]["ev_pin"] >= clean[0]["need"] - NEAR_PP:
        b = clean[0]
        verdict, title = "ESPERAR", f"ESPERAR: {b['label']} sólo a {_am(b['min_price'])} ({b['min_dec']}) o mejor"
        summary = (f"Es la opción más limpia (va con el mercado y es el lado probable), pero al mejor precio de EE. UU. "
                   f"({_am(b['price'])}) el valor es {b['ev_pin']:+.1f}%. Si tu casa paga {_am(b['min_price'])} o más, entra.")
    else:
        verdict, title = "PASS", "PASS: ningún mercado tiene ventaja real"
        summary = ("Ningún precio le gana al precio justo de Pinnacle por lo exigido, o lo que se ve barato va contra el mercado. "
                   "No apostar también es una decisión con valor.")
        if clean:
            b = clean[0]
            summary += f" Si aun así quieres algo: {b['label']} sólo a {_am(b['min_price'])} ({b['min_dec']}) o mejor."
    ext_ok = sorted([o for o in clean if (o.get("ext") or {}).get("ev") is not None and o["ext"]["ev"] >= o["need"] and o["ext"]["beats_us"]],
                    key=lambda o: -o["ext"]["ev"])
    if verdict != "APOSTAR" and ext_ok:
        e = ext_ok[0]["ext"]
        summary += (f" Otra fuente ({e['provider']}) vio {ext_ok[0]['label']} a {e['dec']} en {_bk(e['book'])} hace {e['age_h']} h "
                    f"({e['ev']:+.1f}% contra Pinnacle): si tu casa iguala ese precio, sí hay valor.")
    if verdict != "APOSTAR" and mx_ok:
        m = mx_ok[0]["mx"]
        summary += (f" Ojo: {_bk(m['book'])} pagaba {m['dec']} por {mx_ok[0]['label']} hace {m['age_h']} h ({m['ev']:+.1f}%); "
                    f"es una foto vieja, confírmalo antes.")
    alt = next((o for o in (ok[1:] + clean) if best is None or o["label"] != best["label"]), None)
    def slim(o):
        return {k: o.get(k) for k in ("kind", "label", "market", "price", "book", "p_nv", "p_model", "ev_pin", "need", "fair", "min_price",
                                       "min_dec", "probable", "market_against", "fails", "segment", "ok", "side", "line", "mx", "ext", "conf", "det")} if o else None
    return dict(verdict=verdict, title=title, summary=summary, best=slim(best), alternative=slim(alt),
                best_prop=slim(props[0]) if props else None,
                options=[slim(o) for o in sorted(allo, key=lambda o: -((o.get("ev_pin") or -99) - o["need"]))][:8],
                avoid=avoid[:4], pro=pro, con=con, mx=mx, ext=ext,
                method=("Precio contra Pinnacle sin margen + filtros probados en el récord + historial real del tipo de apuesta. "
                        "Tendencias y descanso no mueven el veredicto (no predijeron en el récord)."))


def _bk(slug):
    s = str(slug or "—").replace(".mx", " MX")
    return " ".join(w.capitalize() if not w.isupper() else w for w in s.replace("-", " ").split())


def _am(a):
    return "—" if a is None else (f"+{a}" if a > 0 else str(a))


def _pc(p):
    return "—" if p is None else f"{round(100 * p)}%"


# ------------------------------------------------------------------ texto del reporte (sólo datos reales; si falta algo, no se menciona)
def _nm(t):
    return (t or {}).get("short") or (t or {}).get("name") or "—"


def narrativa(out, rep):
    g = out.get("game") or {}
    H, A = g.get("home") or {}, g.get("away") or {}
    hn, an = _nm(H), _nm(A)
    pv = out.get("previa") or {}
    ps = []
    # 1) cómo llegan
    fr = pv.get("form") or {}
    bits = []
    for side, nm in (("away", an), ("home", hn)):
        rec = (g.get(side) or {}).get("record")
        f = fr.get(side)
        if rec or f:
            bits.append(f"{nm}" + (f" ({rec})" if rec else "") + (f" va {f['record']} en sus últimos 5 y {f['streak'].lower()}" if f else ""))
    h2h = pv.get("h2h") or {}
    last = (h2h.get("games") or [None])[0]
    lead = "; ".join(bits) + "." if bits else ""
    if last:
        lead += f" Último enfrentamiento ({last.get('date')}): {last.get('score')}" + (f", ganó {last.get('winner')}" if last.get("winner") else "") + "."
        if len(h2h.get("games") or []) < 3:
            lead += " Son muy pocos partidos entre ellos para tomarlo como tendencia."
    v = pv.get("venue") or {}
    if v.get("name"):
        lead += f" Se juega en {v['name']}" + (f" ({v['city']})" if v.get("city") else "") + "."
    if lead: ps.append(lead.strip())
    # 2) el mercado
    o = out.get("odds") or {}
    ml, op = (o.get("ml") or {}), ((o.get("open") or {}).get("ml") or {})
    nv = ((o.get("nv") or {}).get("ml") or {})
    if ml.get("home") is not None and nv:
        fav = "home" if (nv.get("home") or 0) >= (nv.get("away") or 0) else "away"
        fn = hn if fav == "home" else an
        txt = f"El mercado ve favorito a {fn}: {round(100 * nv[fav])}% sin margen (ML {_am(ml.get(fav))})."
        if op.get(fav) is not None and op.get(fav) != ml.get(fav):
            mas = (am_dec(ml[fav]) or 9) < (am_dec(op[fav]) or 9)
            txt += f" Abrió en {_am(op[fav])} y ya va en {_am(ml[fav])}: el dinero " + ("entró a ese lado." if mas else "fue hacia el otro lado.")
        tot = (o.get("total") or {}).get("over") or {}
        if tot.get("line") is not None: txt += f" Total en {tot['line']}."
        ps.append(txt)
    # 3) bajas y porteros
    inj = (out.get("injuries_full") or {}).get("sides") or {}
    lb = []
    for side, nm in (("away", an), ("home", hn)):
        es = [e for e in (inj.get(side) or {}).get("entries") or [] if e.get("bucket") in ("out", "doubt", "questionable")]
        es.sort(key=lambda e: (not e.get("key"), e.get("bucket") != "out"))
        if es:
            lb.append(f"{nm}: " + ", ".join(f"{e['name']} ({(e.get('status_es') or e.get('status') or '').lower()}{', ' + e['detail'] if e.get('detail') else ''})" for e in es[:3])
                      + (f" y {len(es) - 3} más" if len(es) > 3 else ""))
    lu = (out.get("lineups") or {}).get("sides") or {}
    gs = []
    for side, nm in (("away", an), ("home", hn)):
        x = lu.get(side) or {}
        if x.get("goalie"):
            gs.append(f"{nm} con {x['goalie'].get('name')} ({'confirmado' if x.get('status') == 'confirmado' else 'proyectado, sin confirmar'})")
    if lb or gs:
        t = ("Bajas: " + "; ".join(lb) + ". ") if lb else ""
        if gs:
            t += "Porteros: " + "; ".join(gs) + "."
            if any("sin confirmar" in s for s in gs) and g.get("league") == "nhl":
                t += " Si cambia el portero antes del inicio, el pick se retira (en el récord esos picks van 13-21)."
        ps.append(t.strip())
    # 4) descanso (sólo si hay algo que decir)
    rs = out.get("rest") or {}
    b2b = [nm for side, nm in (("away", an), ("home", hn)) if (rs.get(side) or {}).get("b2b")]
    if b2b: ps.append(f"Juegan en días seguidos: {', '.join(b2b)}. (Dato informativo: el «físico» no predijo en el récord.)")
    # 5) conclusión: la decisión
    ps.append(rep.get("summary") or "")
    title = rep.get("title") or ""
    return dict(title=title, lead=ps[0] if ps else "", paragraphs=ps[1:], updated=out.get("updated"))
