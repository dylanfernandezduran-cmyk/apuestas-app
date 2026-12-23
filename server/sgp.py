"""NRNM SGP Lab: probabilidad conjunta de varias patas del MISMO partido (experimental, nunca es pick).

No se multiplican probabilidades de mercados correlacionados (experimento 19: en fútbol, multiplicar subestima
«ambos anotan y más de 2.5» — 26 % contra 42 % real — y «empate y menos de 2.5» — 12.5 % contra 18 %; la matriz de
marcadores da 37 % y 20 %). En su lugar:
  · Fútbol: matriz de marcadores Dixon-Coles ajustada al 1X2 sin margen de Pinnacle → probabilidad conjunta EXACTA de
    cualquier combinación de 1X2, doble oportunidad, total, goles por equipo, ambos anotan, hándicap y portería a cero.
    Captura correlación positiva y negativa, dependencia del marcador, mercados incompatibles (prob. 0) y redundantes
    (una pata implica la otra).
  · NBA / NFL: total y margen del partido ~ normal bivariada centrada en el cierre de Pinnacle con desviaciones y
    correlación MEDIDAS (lab/montecarlo_params.py) → conjunta por simulación de ganador, hándicap, total y puntos por equipo.
  · Fútbol, UN jugador (anota / remata 2+) con su equipo: experimental. Usa los lifts medidos en el experimento 26, llevados como
    razón de momios (experimento 28: multiplicar por el lift pasa de 100 % con equipos muy favoritos; la razón de momios no).
    Sólo se calculan las combinaciones medidas; el resto se dice «no medido» en vez de inventar una correlación.
  · Props de NBA/NFL, o dos jugadores a la vez: la dependencia (ritmo, minutos, oportunidades) NO se ha medido → no se calcula.
Sin precios SGP verificables de las casas no se declara valor esperado: sólo la probabilidad conjunta y su cuota justa.
"""
from __future__ import annotations

import json
import math
import os

import numpy as np

from . import history
from . import montecarlo as MC

G = MC.G
I, J = MC.I, MC.J


def _mask_soccer(leg):
    """Pata -> máscara booleana sobre la matriz (local=I, visitante=J). None si el mercado no se puede expresar."""
    mk, sel, ln = leg.get("market"), leg.get("selection"), leg.get("line")
    D, T = I - J, I + J
    if mk == "ml": return {"home": D > 0, "draw": D == 0, "away": D < 0}.get(sel)
    if mk == "dc": return {"1X": D >= 0, "X2": D <= 0, "12": D != 0}.get(sel)
    if mk == "btts": return {"si": (I > 0) & (J > 0), "no": (I == 0) | (J == 0)}.get(sel)
    if mk == "cs_home": return J == 0
    if mk == "cs_away": return I == 0
    if ln is None: return None
    ln = float(ln)
    if abs(ln - math.floor(ln) - 0.5) > 1e-9: return None              # líneas enteras o de cuarto: con devolución, no se combinan aquí
    if mk == "total": return {"over": T > ln, "under": T < ln}.get(sel)
    if mk == "tt_home": return {"over": I > ln, "under": I < ln}.get(sel)
    if mk == "tt_away": return {"over": J > ln, "under": J < ln}.get(sel)
    if mk == "spread": return {"home": D + ln > 0, "away": D - ln < 0}.get(sel)
    return None


def soccer_joint(legs, lh, la, rho=-0.05):
    M = MC._dc(lh, la, rho)
    masks = [_mask_soccer(l) for l in legs]
    if any(m is None for m in masks):
        bad = [l.get("label") or l.get("market") for l, m in zip(legs, masks) if m is None]
        return dict(ok=False, motivo=f"No se puede expresar en la matriz de marcadores: {', '.join(map(str, bad))}")
    allm = np.ones_like(M, dtype=bool)
    for m in masks: allm &= m
    marg = [float(M[m].sum()) for m in masks]
    return _result(float(M[allm].sum()), marg, "matriz de marcadores (exacta)")


# ------------------------------------------------------------------ jugador de fútbol + su equipo (experimentos 26 y 28)
_LAB = os.path.join(os.path.dirname(os.path.dirname(__file__)), "lab", "resultados")
_E26 = {"rem": "jugador remata 2+", "gol": "jugador anota", "T2": "equipo anota 2+", "W": "equipo gana", "G3": "partido 3+ goles"}
_DEP = None


def player_dep():
    """{'gol|W': dict(o=razón de momios, ok=pasó el criterio)}. Lift de cada par: exp. 26; frecuencias base y conjuntos de 2-3 patas: exp. 28."""
    global _DEP
    if _DEP is None:
        try:
            e26 = json.load(open(os.path.join(_LAB, "jugador_equipo.json"), encoding="utf-8"))["pares"]
            e28 = json.load(open(os.path.join(_LAB, "sgp_jugador.json"), encoding="utf-8"))["pares"]
        except Exception:
            return {}
        _DEP = {}
        for k, v in e28.items():
            a, b = k.split("|"); one = e26.get(f"{_E26[a]} + {_E26.get(b)}")
            lift, ok = (one["lift_entrena"], one["acepta"]) if one else (v["lift"], v["acepta"])
            pa, pb = v["p_a"], v["p_b"]; ab = pa * pb * lift
            _DEP[k] = dict(o=round(ab * (1 - pa - pb + ab) / ((pa - ab) * (pb - ab)), 3), ok=bool(ok))
    return _DEP


def joint_or(pa, pb, o):
    """P(A y B) con marginales pa y pb y razón de momios o: nunca sale de los límites posibles."""
    if abs(o - 1) < 1e-9: return pa * pb
    s = 1 + (pa + pb) * (o - 1)
    return (s - math.sqrt(s * s - 4 * o * (o - 1) * pa * pb)) / (2 * (o - 1))


def us_joint(legs, P, tot, mu_m, n=200000, seed=7):
    sd_t, sd_m, c = P["sd_total"], P["sd_margen"], P["corr"]
    rng = np.random.default_rng(seed)
    z1 = rng.standard_normal(n); z2 = c * z1 + math.sqrt(1 - c * c) * rng.standard_normal(n)
    T = tot + sd_t * z1; Mg = mu_m + sd_m * z2; H = (T + Mg) / 2; A = (T - Mg) / 2
    masks = []
    for l in legs:
        mk, sel, ln = l.get("market"), l.get("selection"), l.get("line")
        ln = None if ln is None else float(ln)
        m = None
        if mk == "ml": m = {"home": Mg > 0, "away": Mg < 0}.get(sel)
        elif mk == "spread" and ln is not None: m = {"home": Mg + ln > 0, "away": Mg - ln < 0}.get(sel)
        elif mk == "total" and ln is not None: m = {"over": T > ln, "under": T < ln}.get(sel)
        elif mk == "tt_home" and ln is not None: m = {"over": H > ln, "under": H < ln}.get(sel)
        elif mk == "tt_away" and ln is not None: m = {"over": A > ln, "under": A < ln}.get(sel)
        if m is None:
            return dict(ok=False, motivo=f"Mercado no soportado en la simulación conjunta: {l.get('label') or mk}")
        masks.append(m)
    allm = np.ones(n, dtype=bool)
    for m in masks: allm &= m
    return _result(float(allm.mean()), [float(m.mean()) for m in masks], f"normal bivariada (total y margen, corr. {c}) · {n:,} simulaciones",
                   se=math.sqrt(max(allm.mean() * (1 - allm.mean()), 1e-12) / n))


def _result(pj, marg, metodo, se=None):
    prod = float(np.prod(marg)) if marg else None
    out = dict(ok=True, p_conjunta=round(pj, 4), p_producto=round(prod, 4) if prod is not None else None, marginales=[round(x, 4) for x in marg],
               metodo=metodo, justa=MC._fair(pj) if 0 < pj < 1 else None, ev=None,
               aviso="Sin precio SGP verificable de una casa: no se declara valor esperado. El momio combinado que muestra una casa "
                     "para el mismo partido no es el producto de los momios individuales.")
    if se is not None: out["error_estandar_pp"] = round(se * 100, 2)
    if pj <= 1e-9: out["incompatibles"] = True; out["nota"] = "Patas incompatibles: no pueden ganar juntas."
    elif marg and abs(pj - min(marg)) < 1e-6: out["redundante"] = True; out["nota"] = "Una pata ya implica a la otra: combinarlas no cambia la probabilidad."
    elif prod:
        out["correlacion"] = "positiva" if pj > prod * 1.02 else "negativa" if pj < prod * 0.98 else "casi nula"
        out["factor"] = round(pj / prod, 3)
    return out


# ------------------------------------------------------------------ parámetros del partido desde Pinnacle (tabla lines)
def _pin_latest(league, eid):
    with history._lock:
        c = history._open()
        if c is None: return {}
        rows = c.execute("""SELECT market, side, line, price FROM lines l WHERE league=? AND eid=? AND book='pin' AND ts=(SELECT MAX(ts) FROM lines
                            WHERE league=l.league AND eid=l.eid AND book='pin' AND market=l.market)""", (league, str(eid))).fetchall()
    out = {}
    for mk, side, ln, pr in rows:
        if pr is not None: out.setdefault(mk, {})[side] = (ln, int(pr))
    return out


def _imp(am):
    return (-am / (-am + 100)) if am < 0 else (100 / (am + 100))


def joint_for_game(league, family, eid, legs):
    """Probabilidad conjunta de patas del mismo partido con el precio actual de Pinnacle. -> dict (ok=False con motivo si no)."""
    if any(l.get("kind", "game") != "game" for l in legs):
        return dict(ok=False, motivo="Incluye props de jugador: la dependencia entre jugador y equipo (ritmo, minutos, oportunidades) no se ha medido; no se calcula.")
    pin = _pin_latest(league, eid)
    if family == "soccer":
        ml = pin.get("ml") or {}
        if not all(k in ml for k in ("home", "draw", "away")): return dict(ok=False, motivo="Sin 1X2 de Pinnacle para este partido.")
        ps = {k: _imp(v[1]) for k, v in ml.items() if k in ("home", "draw", "away")}; s = sum(ps.values())
        lam = MC.fit_lambdas(ps["home"] / s, ps["away"] / s, (MC.params().get("futbol") or {}).get("rho", -0.05))
        if not lam: return dict(ok=False, motivo="No se pudo ajustar la matriz al precio de Pinnacle.")
        return soccer_joint(legs, *lam, (MC.params().get("futbol") or {}).get("rho", -0.05))
    if league in ("nba", "nfl"):
        P = MC.params().get(league)
        tot = (pin.get("total") or {}).get("over"); sp = (pin.get("spread") or {}).get("home")
        if not P or not tot or not sp: return dict(ok=False, motivo="Sin total y hándicap de Pinnacle para este partido.")
        return us_joint(legs, P, float(tot[0]), -float(sp[0]))
    return dict(ok=False, motivo="Liga sin modelo conjunto (sólo fútbol, NBA y NFL).")
