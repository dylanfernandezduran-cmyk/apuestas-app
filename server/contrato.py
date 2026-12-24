"""Contrato único de una recomendación: qué se tiene que cumplir para decir APROBADO y qué pasa cuando no.

Falla CERRADO: si no se puede comprobar algo, no hay recomendación. Antes los candados revisaban «si hay dato y es malo»;
cuando el dato faltaba, el pick pasaba (Texans −6.5 del 19-dic: sin Pinnacle para comparar, EV real −4.3 %, salió «con valor»).

APROBADO    todo comprobado: mercado y línea exactos, Pinnacle a esa línea, precio real y respaldado, EV suficiente, datos vigentes.
ESPERAR     falta confirmar algo que se puede resolver antes del inicio (alineación, precio de una sola casa, Pinnacle, unas décimas de valor).
PASS        se revisó y no hay ventaja.
INVALIDADO  el pick registrado se apoyó en un dato que no existía o era falso. Deja de recomendarse, pero su registro no se toca y cuenta en el récord.

Las cifras de los umbrales salen del experimento 31 (lab/auditoria_motor.py). Ninguna fuerza una cantidad de picks: puede haber cero.
"""
from __future__ import annotations

import time

from .odds import am_to_dec, am_to_prob, devig

APROBADO, ESPERAR, PASS, INVALIDADO = "APROBADO", "ESPERAR", "PASS", "INVALIDADO"
DEC_MIN = 1.60           # cuota decimal mínima de una recomendación (−166 o mejor)
SEP_MAX = 0.03           # lo que la mejor casa puede pagar de más sobre la segunda; arriba de eso nadie respalda el precio
CASAS_MIN = 3            # casas a la misma línea para hablar de «respaldo»
EDAD_MAX = 90 * 60       # s: con un precio más viejo que esto no se recomienda
CERCA_PP = 1.5           # a esta distancia del valor exigido se dice ESPERAR (con el precio mínimo), no PASS
BRECHA_MAX = 0.12        # una casa a más de 12 pp del precio justo es un dato cruzado
# Action Network entrega el BetMGM con local y visitante cambiados o congelado días: 2,182 inversiones exactas en 344 partidos de NHL
# (la que sigue tiene 10). Contra una segunda fuente, 1 de sus 100 «valores» era real (exp. 31). Se guarda para medirlo, pero no se usa.
DUDOSAS = {"an75": "BetMGM (Action Network)"}
OTRO = {"home": "away", "away": "home", "over": "under", "under": "over"}


def dudosa(book_id):
    return book_id in DUDOSAS


def invertido(p_ref, p_casa):
    """¿La casa trae la probabilidad del lado CONTRARIO? Sólo se afirma si se puede distinguir: lejos de la referencia (4 pp o más) y casi
    igual a la del otro lado (2 pp). Cerca del 50 % una diferencia chica puede ser valor real, y de eso se encarga el respaldo de otras casas.
    (Exp. 31: fuera de BetMGM no apareció ningún caso; es una red de seguridad, no una señal probada.)"""
    if p_ref is None or p_casa is None: return False
    return abs(p_ref - p_casa) >= 0.04 and abs(p_ref - (1 - p_casa)) <= 0.02


def _celda(b, mkt, lado, linea):
    if mkt == "ml": return (b.get("ml") or {}).get(lado)
    x = (b.get(mkt) or {}).get(lado)
    if not x or linea is None or x.get("line") is None or abs(float(x["line"]) - float(linea)) > 1e-9: return None
    return x.get("price")


def _nv_casa(b, mkt, lado, linea):
    ls = (lado, OTRO.get(lado)) + (("draw",) if mkt == "ml" and "draw" in (b.get("ml") or {}) else ())
    if None in ls: return None
    ps = [_celda(b, mkt, s, (-float(linea) if mkt == "spread" and s != lado else linea) if linea is not None else None) for s in ls]
    if any(p is None for p in ps): return None
    return devig([am_to_prob(p) for p in ps])[0][0]


def elegir(ofertas, sep=SEP_MAX, minimo=CASAS_MIN):
    """ofertas = [(cuota americana, casa)] ya filtradas. Baja desde la mejor hasta una que otra casa respalde.
    -> dict(price, book, respaldo, n_casas, descartados) o None."""
    casa = lambda x: str(x[1]).split(" (")[0]
    ok = sorted(ofertas or [], key=lambda x: -am_to_dec(x[0])); fuera = []
    n = len({casa(x) for x in ok})
    while len({casa(x) for x in ok}) >= minimo:
        seg = next(x for x in ok if casa(x) != casa(ok[0]))
        if am_to_dec(ok[0][0]) <= am_to_dec(seg[0]) * (1 + sep): break
        fuera.append(dict(book=ok[0][1], price=int(ok[0][0]), por="una sola casa lo paga")); ok.pop(0)
    if not ok: return None
    if len({casa(x) for x in ok}) >= minimo: resp = True
    else:       # quedaron pocas: sólo vale si las que quitamos pagaban MÁS (respaldan éste) y sigue habiendo otra casa cerca
        seg = next((x for x in ok if casa(x) != casa(ok[0])), None)
        resp = bool(fuera and seg and am_to_dec(ok[0][0]) <= am_to_dec(seg[0]) * (1 + sep) and n >= minimo)
    return dict(price=int(ok[0][0]), book=ok[0][1], respaldo=resp, n_casas=n, descartados=fuera)


def mejor_precio(mk, mkt, lado, linea, ref=None):
    """Mejor cuota REAL entre las casas del comparador para exactamente esa apuesta. Descarta fuentes que fallan, lados cambiados y
    precios que nadie más respalda. `ref` = probabilidad justa. -> como elegir(), con los descartados y su motivo."""
    ofertas, fuera = [], []
    for b in (mk or {}).get("books") or []:
        if b.get("kind") not in ("book", "sharp"): continue
        pr = _celda(b, mkt, lado, linea)
        if pr is None: continue
        por = None
        if dudosa(b.get("id")): por = "fuente con lados cambiados"
        elif ref is not None and abs(am_to_prob(pr) - ref) > BRECHA_MAX: por = "a más de 12 pp del precio justo"
        elif b.get("kind") == "book" and invertido(ref, _nv_casa(b, mkt, lado, linea)): por = "lados cambiados"
        if por: fuera.append(dict(book=b.get("name"), price=int(pr), por=por))
        else: ofertas.append((int(pr), b.get("name")))
    r = elegir(ofertas)
    if r: r["descartados"] = fuera + r["descartados"]
    return r


def edad(mk, now=None):
    """Segundos del dato más viejo entre las fuentes que se comparan (Pinnacle y casas); None si no hay hora."""
    ts = [s.get("ts") for s in (mk or {}).get("sources") or [] if s.get("ts")]
    return max(0.0, (now or time.time()) - min(ts)) if ts else None


def revisar(c, need=2.0, ctx=None):
    """Candados de datos y precio de UN candidato (dict con price, ev_pin, nv_src, book_real, respaldo, edad_s…).
    -> None si cumple, o (estado, código, motivo). El orden va de lo que no se sabe a lo que sí se sabe y es malo."""
    ctx = ctx or {}
    if not c: return PASS, "sin_apuesta", "ningún mercado coincide con la predicción"
    if c.get("price") is None: return ESPERAR, "sin_cuota", "todavía no hay cuota de una casa"
    if c.get("ev_pin") is None or c.get("nv_src") != "Pinnacle":
        return ESPERAR, "sin_pinnacle", "sin precio de Pinnacle para este mercado y esta línea: no se puede comprobar si hay valor"
    if c.get("edad_s") is not None and c["edad_s"] > EDAD_MAX:
        return ESPERAR, "dato_viejo", f"el precio tiene {c['edad_s'] / 60:.0f} min: se espera uno nuevo"
    d = am_to_dec(c["price"])
    if c["ev_pin"] < need - CERCA_PP or c["ev_pin"] <= 0:
        return PASS, "sin_valor", f"contra Pinnacle el EV es {c['ev_pin']:+.1f}% (se exige {need:.1f}%)"
    if c.get("book_real") is not True:
        return ESPERAR, "sin_casa", "sin precio de una casa real (sólo el consenso de Action Network, que no se puede apostar)"
    if d < DEC_MIN - 1e-9: return PASS, "cuota_baja", f"paga {d:.2f}: se exige una cuota de {DEC_MIN:.2f} o más"
    if c["ev_pin"] < need: return ESPERAR, "precio_cerca", f"contra Pinnacle el EV es {c['ev_pin']:+.1f}% (se exige {need:.1f}%)"
    if ctx.get("key_doubt"):
        n = ", ".join((ctx.get("key_doubt_names") or [])[:3])
        return ESPERAR, "alineacion", f"jugador clave en duda{': ' + n if n else ''} (se espera a que se confirme)"
    if ctx.get("critical_missing"): return ESPERAR, "alineacion", ctx["critical_missing"]
    if c.get("respaldo") is False:
        return ESPERAR, "precio_solo", f"sólo {c.get('book') or 'una casa'} paga esa cuota: confírmala antes, nadie más la respalda"
    return None


def veredicto(picks, tiene_cuotas=True):
    """Estado del partido para la pantalla, a partir de picks = salida de quality.apply. -> dict(estado, codigo, motivo)."""
    if not picks: return dict(estado=PASS, codigo="sin_modelo", motivo="sin modelo para este partido: no se fuerza un pick")
    c = picks.get("lean") or picks.get("fallback")
    if picks.get("published") and c: return dict(estado=APROBADO, codigo="ok", motivo="cumple todo el contrato")
    if not tiene_cuotas: return dict(estado=ESPERAR, codigo="sin_cuota", motivo="todavía no hay cuotas")
    cod = picks.get("contrato") or {}
    if cod: return dict(estado=cod.get("estado", PASS), codigo=cod.get("codigo"), motivo=cod.get("motivo") or picks.get("discard_reason"))      # el motivo de esa misma apuesta
    return dict(estado=PASS, codigo="filtros", motivo=picks.get("discard_reason") or "no pasa los filtros de valor")
