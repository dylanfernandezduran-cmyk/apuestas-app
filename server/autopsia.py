"""Autopsia de picks: por qué se ganó o se perdió cada pick calificado y qué falla de forma repetida.

Separa SUERTE de ERROR con el CLV (la cuota registrada contra el precio justo de cierre de Pinnacle):
  · perdido con CLV > 0  → «Buena apuesta, mala suerte» (era correcto apostarla)
  · perdido con CLV < 0  → «Error de precio» (el mercado se movió en contra: sabía algo que el modelo no)
  · perdido sin CLV claro y con 2+ señales a favor → «Sorpresa»; si no → «Sin ventaja clara»
  · ganado con CLV > 0   → «Ganada con valor»;  ganado con CLV < 0 → «Ganada de suerte»
Además mide qué tan seguido acierta cada señal (movimiento, dinero, lesiones, forma…) y lista los segmentos del
récord que pierden (learn.py, con muestra mínima e intervalos). Sin dato, no hay etiqueta: nunca se inventa."""
import json
from collections import defaultdict

from . import history

DONE = ("GANADO", "PERDIDO", "MEDIO_GANADO", "MEDIO_PERDIDO")
CLV_EPS = 0.5          # pp: por debajo de esto el CLV se considera «igual al cierre»
MIN_N = 30

LABELS = {
    "mala_suerte": ("Buena apuesta, mala suerte", "Perdió, pero el momio era mejor que el precio justo de cierre: apostarla era correcto."),
    "error_precio": ("Error de precio", "El momio empeoró hasta el cierre: el mercado sabía algo que el modelo no."),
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
    return v if isinstance(v, dict) else {}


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


def signal_accuracy(rows):
    """Por señal: veces que dijo «a favor» o «en contra» y cuántas acertó (a favor y ganó / en contra y perdió)."""
    acc = defaultdict(lambda: dict(n=0, hit=0))
    for r in rows:
        if r.get("status") not in DONE: continue
        won = r["status"] in ("GANADO", "MEDIO_GANADO")
        for k, x in _verdicts(r).items():
            if x not in ("a_favor", "en_contra"): continue
            a = acc[k]; a["n"] += 1
            if (x == "a_favor" and won) or (x == "en_contra" and not won): a["hit"] += 1
    out = []
    for k, a in acc.items():
        pct = round(100 * a["hit"] / a["n"], 1) if a["n"] else None
        out.append(dict(key=k, name=SIGNAL_NAMES.get(k, k), n=a["n"], hit=a["hit"], pct=pct,
                        verdict=("pocos datos" if a["n"] < MIN_N else "ayuda" if pct >= 55 else "no ayuda" if pct < 48 else "neutra")))
    out.sort(key=lambda x: (-x["n"]))
    return out


def _rows(days=None):
    with history._lock:
        c = history._open()
        if c is None: return []
        q = ("SELECT * FROM picks WHERE status IN ('GANADO','PERDIDO','MEDIO_GANADO','MEDIO_PERDIDO') AND start_ts>100000")
        cur = c.execute(q + " ORDER BY start_ts DESC, id DESC")
        names = [d[0] for d in cur.description]
        return [dict(zip(names, r)) for r in cur.fetchall()]


def board(limit=40):
    rows = _rows()
    counts = defaultdict(int)
    recent = []
    for r in rows:
        k = classify(r)
        if not k: continue
        counts[k["code"]] += 1
        if len(recent) < limit:
            recent.append(dict(id=r.get("id"), label=r.get("label"), sport=r.get("sport"), league=r.get("league"), eid=r.get("eid"),
                               home=r.get("home"), away=r.get("away"), start_ts=r.get("start_ts"), odds=r.get("odds"), book=r.get("book"),
                               units=r.get("units"), status=r.get("status"), tier=r.get("tier"), type=r.get("type"),
                               score=r.get("score_text"), why=_why_lines(r)[:3], code=k["code"], tag=k["label"], detail=k["detail"],
                               clv=k["clv"], wrong_signals=k["wrong_signals"], won=k["won"]))
    lost = sum(v for c, v in counts.items() if c in ("mala_suerte", "error_precio", "sorpresa", "sin_ventaja"))
    try:
        from . import learn
        w = learn.workings(typ=None)
        fails = [dict(label=x["label"], n=x["n"], hit=x["hit"], roi=x["roi"], clv=x["clv"], action=x["action"]) for x in (w.get("no_funciona") or []) + (w.get("mas_estricto") or [])]
        works = [dict(label=x["label"], n=x["n"], hit=x["hit"], roi=x["roi"], clv=x["clv"]) for x in (w.get("funciona") or [])]
    except Exception:
        fails, works = [], []
    return dict(counts=dict(counts), total=sum(counts.values()), lost=lost,
                bad_luck_share=(round(100 * counts.get("mala_suerte", 0) / lost, 1) if lost else None),
                labels={k: dict(label=v[0], detail=v[1]) for k, v in LABELS.items()},
                signals=signal_accuracy(rows), fails=fails[:8], works=works[:6], recent=recent, min_n=MIN_N)
