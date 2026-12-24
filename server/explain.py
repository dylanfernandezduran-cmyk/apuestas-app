"""«Por qué» de cada pick, en español sencillo y con cifras reales (máx. 4 renglones).

Cada renglón es {t: texto, k: 'pos' | 'neg' | 'info'}: pos = a favor del pick, neg = en contra, info = contexto.
Sólo se usan datos que ya existen en el análisis (precio, Pinnacle, modelo, movimiento, % apuestas/dinero, lesiones,
forma). Si un dato falta, ese renglón no aparece: nunca se inventa."""
from .odds import prob_to_am

MAX_LINES = 4


def _am(o):
    try:
        o = int(round(float(o)))
    except (TypeError, ValueError):
        return None
    return f"+{o}" if o > 0 else str(o)


def _pc(p):
    try:
        p = float(p)
    except (TypeError, ValueError):
        return None
    return f"{p * 100:.0f}%" if p <= 1.0 else f"{p:.0f}%"


def _sig(analysis, key):
    for s in (analysis or {}).get("signals") or []:
        if s.get("key") == key: return s
    return {}


def _price_line(c, tier):
    price, book, pnv, ev = c.get("price"), c.get("book"), c.get("p_nv"), c.get("ev")
    if price is None or pnv is None: return None
    fair = _am(prob_to_am(pnv))
    src = "de Pinnacle" if c.get("nv_src") == "Pinnacle" else "del mercado"
    where = f"{book} paga {_am(price)}" if book else f"Paga {_am(price)}"
    if ev is not None and ev > 0:
        return dict(t=f"{where}, mejor que el precio justo {src} ({fair}): EV {ev:+.1f}%.", k="pos")
    if ev is not None:
        return dict(t=f"{where}; el precio justo {src} es {fair}, así que no paga el riesgo (EV {ev:+.1f}%).", k="neg")
    return None


def _draw_line(c):
    pd = c.get("p_draw")
    if pd is None: return None
    if c.get("market") == "Spread" and c.get("line") is not None and float(c["line"]) >= 0.5:
        return dict(t=f"Si empatan, también gana (empate {_pc(pd)} según Pinnacle).", k="pos")
    return dict(t=f"Si empatan, pierde: el empate tiene {_pc(pd)} según Pinnacle.", k="neg")


def _model_line(c):
    pm, pnv = c.get("p_model_raw", c.get("p_model")), c.get("p_nv")
    if pm is None or pnv is None: return None
    d = (float(pm) - float(pnv)) * 100
    if abs(d) < 1: return dict(t=f"El modelo coincide con el mercado ({_pc(pm)}).", k="info")
    if d > 0: return dict(t=f"El modelo le da {_pc(pm)}, más que el mercado ({_pc(pnv)}).", k="pos")
    return dict(t=f"El modelo le da sólo {_pc(pm)}, menos que el mercado ({_pc(pnv)}).", k="neg")


def _move_line(analysis):
    s = _sig(analysis, "movimiento"); f = s.get("figures") or {}
    o, n, pp = _am(f.get("open_odds")), _am(f.get("now_odds")), f.get("d_nv_pp")
    span = f" ({o} → {n})" if o and n and o != n else ""
    amt = f" {abs(pp):.1f} pp" if isinstance(pp, (int, float)) and abs(pp) >= 0.5 else ""
    if s.get("verdict") == "a_favor": return dict(t=f"La línea se movió{amt} hacia este lado desde la apertura{span}.", k="pos")
    if s.get("verdict") == "en_contra": return dict(t=f"La línea se movió{amt} en contra desde la apertura{span}.", k="neg")
    return None


def _money_line(c, analysis):
    sg = c.get("signals") or {}
    f = (_sig(analysis, "rlm").get("figures")) or {}
    t, m = sg.get("tickets", f.get("tickets")), sg.get("money", f.get("money"))
    v = _sig(analysis, "rlm").get("verdict")
    if t is None or m is None:
        return None
    t, m = float(t), float(m)
    if v == "a_favor" or (m - t >= 10):
        return dict(t=f"Sólo {t:.0f}% de las apuestas pero {m:.0f}% del dinero: el dinero grande está de este lado.", k="pos")
    if v == "en_contra" or (t - m >= 10 and t >= 55):
        return dict(t=f"El público está aquí ({t:.0f}% de las apuestas) pero el dinero grande no ({m:.0f}%).", k="neg")
    return None


def _public_line(analysis):
    s = _sig(analysis, "publico")
    t = (s.get("figures") or {}).get("tickets")
    if s.get("verdict") == "en_contra" and t is not None:
        return dict(t=f"Sólo {t:.0f}% de las apuestas van de este lado: por precaución no se publica (regla en evaluación).", k="neg")
    return None


def _injury_line(analysis, ctx):
    if (ctx or {}).get("key_doubt"):
        names = ", ".join(((ctx or {}).get("key_doubt_names") or [])[:2])
        return dict(t=f"Jugador clave en duda{': ' + names if names else ''}.", k="neg")
    s = _sig(analysis, "lesiones")
    if s.get("verdict") == "a_favor": return dict(t="El rival llega con bajas importantes.", k="pos")
    if s.get("verdict") == "en_contra": return dict(t="Este lado llega con bajas importantes.", k="neg")
    return None


def _form_line(analysis):
    s = _sig(analysis, "tendencias")
    if s.get("verdict") == "a_favor": return dict(t="Viene en mejor forma reciente que el rival.", k="pos")
    if s.get("verdict") == "en_contra": return dict(t="El rival viene en mejor forma reciente.", k="neg")
    return None


def explain(c, analysis=None, ctx=None, tier=None, reason=None):
    """Lista corta de razones para el pick `c` (lean o sugerencia)."""
    if not c: return []
    if tier == "seguro":
        out = [dict(t=f"Es de lo más probable del juego ({_pc(c.get('p_final'))}).", k="pos"),
               dict(t=f"Paga poco ({_am(c.get('price'))}): sirve para acertar seguido, no para ganar mucho.", k="info")]
        m = _move_line(analysis)
        return out + ([m] if m else [])
    lines = [_price_line(c, tier), _draw_line(c), _move_line(analysis), _money_line(c, analysis), _public_line(analysis), _model_line(c), _injury_line(analysis, ctx)]     # «forma reciente» fuera: no predice (44.8% en el récord)
    lines = [x for x in lines if x]
    if tier == "valor":
        lines.sort(key=lambda x: {"pos": 0, "info": 1, "neg": 2}[x["k"]])     # primero lo que lo respalda
    out = lines[:MAX_LINES]
    if tier != "valor" and reason and not any(x["k"] == "neg" for x in out[:1]):
        out = [dict(t=f"No pasa los filtros: {reason}.", k="neg")] + out[:MAX_LINES - 1]
    if c.get("blocked"):
        out = [dict(t=c["blocked"] + ".", k="neg")] + [x for x in out if x["t"] != c["blocked"] + "."][:MAX_LINES - 1]
    return out
