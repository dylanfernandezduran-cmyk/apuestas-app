"""Autopsia de picks: por qué se ganó o se perdió cada pick calificado y qué falla de forma repetida.

Separa SUERTE de ERROR con el CLV (la cuota registrada contra el precio justo de cierre de Pinnacle):
  · perdido con CLV > 0  → «Buena apuesta, mala suerte» (era correcto apostarla)
  · perdido con CLV < 0  → «Pagaba menos que el cierre». NO explica la derrota: de 523 picks con ese defecto, 249 ganaron (exp. 32). Es una mala
                           compra, y casi siempre es el margen de la casa: el CLV resta la cuota CON margen, así que −110 nace en −2.4 pp
  · perdido sin CLV claro y con 2+ señales a favor → «Sorpresa»; si no → «Sin ventaja clara»
  · ganado con CLV > 0   → «Ganada con valor»;  ganado con CLV < 0 → «Ganada de suerte»
Además mide cada señal contra lo que ya decía el precio (server/evidencia.py) y lista los segmentos del
récord que pierden (learn.py, con muestra mínima e intervalos). Sin dato, no hay etiqueta: nunca se inventa."""
import json
from collections import defaultdict

from . import evidencia as EV, history
from .odds import am_to_prob

DONE = ("GANADO", "PERDIDO", "MEDIO_GANADO", "MEDIO_PERDIDO")
CLV_EPS = 0.5          # pp: por debajo de esto el CLV se considera «igual al cierre»
MIN_N = 30

LABELS = {
    "mala_suerte": ("Buena apuesta, mala suerte", "Perdió, pero el momio era mejor que el precio justo de cierre: apostarla era correcto."),
    "error_precio": ("Pagaba menos que el cierre", "La cuota quedó por debajo del precio justo de cierre, por el margen de la casa o porque la línea se movió. No es la causa de la derrota."),
    "sorpresa": ("Sorpresa", "Perdió con varias señales a favor y sin movimiento en contra: resultado raro o noticia de último minuto."),
    "sin_ventaja": ("Sin ventaja clara", "Perdió sin señales claras a favor ni dato de cierre para saber si había valor."),
    "ganada_valor": ("Ganada con valor", "Ganó y además el momio era mejor que el de cierre."),
    "ganada_suerte": ("Ganada de suerte", "Ganó, pero con un momio peor que el de cierre: a la larga eso pierde."),
    "ganada": ("Ganada", "Ganó; no hay dato de cierre para saber si tenía valor."),
    "dato_cruzado": ("Momio sospechoso", "El momio registrado difiere más de 12 pp del precio justo: la casa tenía los lados cruzados. Ya se filtra."),
}
SIGNAL_NAMES = {"modelo": "Modelo", "movimiento": "Movimiento de línea", "rlm": "Dinero vs público", "lesiones": "Lesiones",
                "tendencias": "Forma reciente", "fisico": "Descanso / físico", "clima": "Clima", "alineaciones": "Alineaciones",
                "h2h": "Historial directo", "valor": "Precio / valor", "publico": "Contra el público"}


def _clv(r):
    v = r.get("clv")
    try:
        v = float(v)
    except (TypeError, ValueError):
        return None
    return None if v < -900 else v


def _verdicts(r):
    raw = r.get("signals_json")
    if not raw: return {}
    try:
        d = json.loads(raw) if isinstance(raw, str) else raw
    except Exception:
        return {}
    v = (d or {}).get("verdicts") if isinstance(d, dict) else None
    return v if isinstance(v, dict) and (r.get("p_final") is None or EV.propia(r)) else {}      # las señales de otro pick del partido no cuentan


def _why_lines(r):
    raw = r.get("why_json")
    if not raw: return []
    try:
        d = json.loads(raw) if isinstance(raw, str) else raw
    except Exception:
        return []
    lines = (d or {}).get("lines") if isinstance(d, dict) else None
    return [x for x in (lines or []) if isinstance(x, dict) and x.get("t")]


def classify(r):
    st = r.get("status")
    if st not in DONE: return None
    won = st in ("GANADO", "MEDIO_GANADO")
    clv = _clv(r)
    try:
        o, pnv = float(r.get("odds")), float(r.get("p_nv"))
        imp = 100 / (o + 100) if o > 0 else -o / (-o + 100)
        crossed = abs(imp - pnv) > 0.12
    except (TypeError, ValueError):
        crossed = False
    if crossed:
        code = "dato_cruzado"
    elif won:
        code = "ganada_valor" if clv is not None and clv > CLV_EPS else "ganada_suerte" if clv is not None and clv < -CLV_EPS else "ganada"
    else:
        if clv is not None and clv > CLV_EPS: code = "mala_suerte"
        elif clv is not None and clv < -CLV_EPS: code = "error_precio"
        else:
            v = _verdicts(r)
            fav = sum(1 for x in v.values() if x == "a_favor"); con = sum(1 for x in v.values() if x == "en_contra")
            code = "sorpresa" if fav >= 2 and con == 0 else "sin_ventaja"
    lab, det = LABELS[code]
    # señales que «fallaron» en este pick (dijeron a favor y perdió / en contra y ganó)
    wrong = [SIGNAL_NAMES.get(k, k) for k, x in _verdicts(r).items() if (x == "a_favor" and not won) or (x == "en_contra" and won)]
    return dict(code=code, label=lab, detail=det, clv=clv, wrong_signals=wrong, won=won)


CAUSAS = {
    "dato_equivocado": ("Precio o comparación equivocada", "El pick se apoyó en una cuota falsa o no tenía a Pinnacle para comparar. Es error nuestro, gane o pierda."),
    "lesion": ("Lesión después de registrarlo", "Un jugador importante del lado elegido quedó fuera entre el registro y el inicio."),
    "pago_de_mas": ("Se pagó de más", "Al registrarlo, la cuota ya daba menos que el precio justo de Pinnacle: es el margen de la casa. Se sabía antes del partido."),
    "mercado_en_contra": ("La línea se movió después", "Pinnacle se movió en contra entre el registro y el cierre. No se podía saber al registrarlo."),
    "poco_probable": ("Resultado poco probable", "El mercado le daba 70 % o más y aun así perdió."),
    "variacion": ("Variación normal", "No aparece ningún error: es la parte que se pierde aunque la elección sea buena."),
    "sin_dato": ("Sin datos para saberlo", "No hay precio de cierre: no se puede distinguir error de suerte."),
}


def causas(r, origen=None, lesiones=None):
    """Causas con evidencia de un pick PERDIDO (F9). Puede haber varias; «variación normal» sólo si no aparece ninguna otra.
    -> (lista de {code,label,evidencia}, juicio): juicio = error (mala decisión: se sabía antes) · bien_perdida (buena decisión que perdió) · sin_saber."""
    if r.get("status") not in ("PERDIDO", "MEDIO_PERDIDO"): return [], None
    clv = _clv(r); out = []; add = lambda k, e: out.append(dict(code=k, label=CAUSAS[k][0], evidencia=e))
    if origen and not origen.get("ok"): add("dato_equivocado", origen["motivo"])
    if lesiones: add("lesion", "quedó fuera " + ", ".join(lesiones[:3]))
    try: p = float(r.get("p_nv"))
    except (TypeError, ValueError): p = None
    mg = mv = None                       # CLV = margen pagado + movimiento posterior (exacto). Lo primero se sabía; lo segundo no
    if p is not None and r.get("odds") is not None and not EV.cruzado(r):
        mg = 100 * (p - am_to_prob(float(r["odds"]))); mv = None if clv is None else clv - mg
    if mg is not None and mg < -CLV_EPS: add("pago_de_mas", f"{-mg:.1f} pp por encima del precio justo")
    if mv is not None and mv < -CLV_EPS: add("mercado_en_contra", f"Pinnacle se movió {-mv:.1f} pp después de registrarlo")
    if p is not None and p >= 0.70 and not (origen and not origen.get("ok")): add("poco_probable", f"el mercado le daba {100 * p:.0f} %")
    err = any(x["code"] in ("dato_equivocado", "pago_de_mas") for x in out)      # sólo lo que se podía saber ANTES del partido es mala decisión
    if not out: add(*(("sin_dato", "sin precio de cierre") if clv is None else ("variacion", f"CLV {clv:+.1f} pp" + (f"; el mercado le daba {100 * p:.0f} %" if p else ""))))
    return out, "error" if err else "sin_saber" if clv is None else "bien_perdida"


def _compra(r):
    """¿La cuota registrada pagaba lo justo contra Pinnacle en ese momento? Se mira igual en ganados y perdidos."""
    p = EV._ref(r)
    if p is None or r.get("odds") is None or EV.cruzado(r): return None
    return "de_mas" if 100 * (p - am_to_prob(float(r["odds"]))) < -CLV_EPS else "justa"


def _contexto(rows):
    """Origen del precio (picks con valor) y lesiones posteriores al registro, por pick. Sólo lo que quedó guardado."""
    from . import revision as RV
    O, L = {}, {}
    with history._lock:
        c = history._open()
        if c is None: return O, L
        hay = lambda t: c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (t,)).fetchone()
        ev, box = hay("inj_events"), hay("li_box")
        for r in rows:
            if r.get("tier") == "valor" and r.get("market") in RV.MKT:
                try: O[r["id"]] = RV.origen(c, r)
                except Exception: pass
            if r.get("status") not in ("PERDIDO", "MEDIO_PERDIDO") or not ev or r.get("league") not in ("nba", "nfl") or not r.get("created_at"): continue
            eq = [r.get("home_id"), r.get("away_id")] if r.get("market") == "total" else [r.get("home_id") if r.get("selection") == "home" else r.get("away_id")]
            for t in [str(x) for x in eq if x]:
                for pid, nm, pos, old, new in c.execute("SELECT pid,name,pos,old,new FROM inj_events WHERE league=? AND team_id=? AND ts>? AND ts<? ORDER BY ts", (r["league"], t, r["created_at"], r["start_ts"])).fetchall():
                    if "out" not in str(new or "").lower() or "out" in str(old or "").lower(): continue
                    if r["league"] == "nfl": imp = pos == "QB"
                    else:
                        m = [x[0] for x in c.execute("SELECT min FROM li_box WHERE pid=? AND ts<? AND min>0 ORDER BY ts DESC LIMIT 10", (str(pid), r["start_ts"]))] if box else []
                        imp = len(m) >= 5 and sum(m) / len(m) >= 24
                    if imp and nm not in L.setdefault(r["id"], []): L[r["id"]].append(nm)
    return O, L


def signal_accuracy(rows):
    """Cada señal contra lo que ya prometía el precio de Pinnacle, con una de las cinco clases de server/evidencia.py."""
    return EV.senales(rows, SIGNAL_NAMES)


def _rows(days=None):
    with history._lock:
        c = history._open()
        if c is None: return []
        q = ("SELECT * FROM picks WHERE status IN ('GANADO','PERDIDO','MEDIO_GANADO','MEDIO_PERDIDO') AND start_ts>100000")
        cur = c.execute(q + " ORDER BY start_ts DESC, id DESC")
        names = [d[0] for d in cur.description]
        return [dict(zip(names, r)) for r in cur.fetchall()]


def _resumen(rs):
    from .odds import am_to_dec
    f = {"GANADO": lambda d: d - 1, "MEDIO_GANADO": lambda d: (d - 1) / 2, "PERDIDO": lambda d: -1.0, "MEDIO_PERDIDO": lambda d: -0.5}
    u = [f[r["status"]](am_to_dec(r["odds"])) for r in rs if r.get("odds") is not None and r.get("status") in f]; v = [x for x in map(_clv, rs) if x is not None]
    return dict(n=len(rs), w=sum(r["status"] in ("GANADO", "MEDIO_GANADO") for r in rs), l=sum(r["status"] in ("PERDIDO", "MEDIO_PERDIDO") for r in rs), units=round(sum(u), 2), roi=round(100 * sum(u) / len(u), 1) if u else None, clv=round(sum(v) / len(v), 2) if v else None, n_clv=len(v))


def board(limit=40):
    rows = _rows()
    counts = defaultdict(int)
    recent = []
    O, Ls = _contexto(rows); nc, nj = defaultdict(int), defaultdict(int); compra = {}
    for r in rows:
        k = classify(r)
        if not k: continue
        counts[k["code"]] += 1
        cs, juicio = causas(r, O.get(r.get("id")), Ls.get(r.get("id")))
        for x in cs: nc[x["code"]] += 1
        d = _compra(r)
        if d: compra.setdefault(d, dict(ganados=0, perdidos=0))["ganados" if k["won"] else "perdidos"] += 1
        if juicio: nj[juicio] += 1
        if len(recent) < limit:
            recent.append(dict(id=r.get("id"), label=r.get("label"), sport=r.get("sport"), league=r.get("league"), eid=r.get("eid"),
                               home=r.get("home"), away=r.get("away"), start_ts=r.get("start_ts"), odds=r.get("odds"), book=r.get("book"),
                               units=r.get("units"), status=r.get("status"), tier=r.get("tier"), type=r.get("type"),
                               score=r.get("score_text"), why=_why_lines(r)[:3], code=k["code"], tag=k["label"], detail=k["detail"],
                               clv=k["clv"], wrong_signals=k["wrong_signals"], won=k["won"], causas=cs, juicio=juicio, p=r.get("p_nv"), start=r.get("start_ts"),
                               sin_base=bool(O.get(r.get("id")) and not O[r["id"]]["ok"])))
    lost = sum(nj.values())      # una sola cuenta de derrotas: la misma que se reparte entre causas y juicio
    try:
        from . import learn
        w = learn.workings(typ=None)
        fails = [dict(label=x["label"], n=x["n"], hit=x["hit"], roi=x["roi"], clv=x["clv"], action=x["action"]) for x in (w.get("no_funciona") or []) + (w.get("mas_estricto") or [])]
        works = [dict(label=x["label"], n=x["n"], hit=x["hit"], roi=x["roi"], clv=x["clv"]) for x in (w.get("funciona") or [])]
    except Exception:
        fails, works = [], []
    base = [r for r in rows if r.get("id") in O]; res = lambda ok: _resumen([r for r in base if O[r["id"]]["ok"] == ok])
    return dict(compra=compra, causas=[dict(code=k, label=v[0], detail=v[1], n=nc.get(k, 0)) for k, v in CAUSAS.items()], juicio=dict(nj), con_base=res(True), sin_base=res(False),
                counts=dict(counts), total=sum(counts.values()), lost=lost,
                bad_luck_share=(round(100 * nj["bien_perdida"] / lost, 1) if lost else None),
                labels={k: dict(label=v[0], detail=v[1]) for k, v in LABELS.items()},
                signals=signal_accuracy(rows), clases={k: dict(label=v[0], detail=v[1]) for k, v in EV.CLASES.items()}, auditoria=EV.auditoria(), fails=fails[:8], works=works[:6], recent=recent, min_n=MIN_N)
