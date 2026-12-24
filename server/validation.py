"""Calidad de datos, incertidumbre y estado de validación de cada pick.

Estados: VALIDADO · ESPERAR · PASAR son los del contrato (server/contrato.py) con el nombre que ya usan estas pantallas: no se deciden aquí.
Sólo usa lo que trae el análisis (ESPN, Action Network, Pinnacle, Open-Meteo). No inventa nada.
"""
from __future__ import annotations
import time

LAST: dict = {}     # (league, eid) -> {"dq": ..., "validation": ...} (lo lee el tablero de inicio)
OUTDOOR = {"football", "baseball", "soccer"}


def data_quality(a):
    g = a.get("game") or {}
    fam = a.get("_fam") or {"nba": "basketball", "nfl": "football", "nhl": "hockey", "mlb": "baseball", "futbol": "soccer", "tenis": "tennis"}.get(g.get("sport"), "")
    m = a.get("model") or {}
    checks = []
    def add(key, label, ok, weight, detail=None):
        checks.append(dict(key=key, label=label, ok=ok, weight=weight, detail=detail))
    add("odds", "Cuotas", bool(a.get("odds")), 25)
    mk = a.get("market") or {}
    add("splits", "% apuestas / % dinero", bool(mk.get("splits")), 10)
    add("books", "Comparador de casas", bool(mk), 5)
    samp = m.get("sample")
    add("sample", "Muestra del modelo", samp is not None and samp >= 0.75, 20, f"{round((samp or 0) * 100)}%" if samp is not None else None)
    if fam != "tennis":
        inj = a.get("injuries_full") or {}
        add("injuries", "Reporte de lesiones", bool(inj.get("supported")), 15)
        lu = (a.get("lineups") or {}).get("sides") or {}
        sts = [v.get("status") for v in lu.values()]
        conf = bool(sts) and all(s == "confirmado" for s in sts)
        proj = bool(sts) and all(s in ("confirmado", "proyectado", "profundidad") for s in sts)
        add("lineups", "Alineaciones", conf or proj, 15, "confirmadas" if conf else ("proyectadas" if proj else "sin publicar"))
    if fam in OUTDOOR:
        wx = a.get("weather") or {}
        add("weather", "Clima", wx.get("status") in ("ok", "techado", "retractil"), 10)
    tot = sum(c["weight"] for c in checks) or 1
    score = round(sum(c["weight"] for c in checks if c["ok"]) / tot * 100)
    # incertidumbre: desviación del margen (o total) ampliada si la muestra es corta
    unc = None
    if m.get("sigma"):
        unc = round(float(m["sigma"]) * (1 + (1 - min(1.0, samp or 0)) * 0.5), 2)
    level = "alta" if score >= 80 else ("media" if score >= 55 else "baja")
    return dict(score=score, level=level, checks=checks, sigma_eff=unc,
                missing=[c["label"] for c in checks if not c["ok"]])


DE_CONTRATO = dict(APROBADO="VALIDADO", ESPERAR="ESPERAR", PASS="PASAR", INVALIDADO="INVALIDADO")


def validate(a, dq=None):
    """Estado del pick principal: el mismo que decide la publicación (antes se calculaba aparte, con la «confianza», y podía contradecirlo)."""
    from . import contrato as CT
    v = CT.veredicto(a.get("picks") or None, bool(a.get("odds")))
    return dict(state=DE_CONTRATO[v["estado"]], reasons=[v["motivo"]] if v.get("motivo") else [])


def _approve(a, dq):
    """picks.approved = el pick principal pasa TODOS los candados (server/policy.py). Sólo entonces la UI dice «PICK»."""
    pk = a.get("picks") or {}; lean = pk.get("lean") or {}
    if not pk: return
    if not lean or not pk.get("published"):
        pk["approved"] = False
        pk["locks"] = [dict(key="consistency" if lean else "value", label="Publicación",
                            reason=pk.get("policy_block") or pk.get("discard_reason") or "Sin pick publicado")]
        return
    from . import policy as POL, consistency as CS
    from .record import MKT
    g = a.get("game") or {}
    it = dict(p_final=lean.get("p_final"), ev_pct=lean.get("ev"), sport=g.get("sport"), market=MKT.get(lean.get("market"), str(lean.get("market") or "").lower()),
              live=g.get("state") not in (None, "pre"), divergence_high=lean.get("divergence_high"))
    c = POL.check(it, POL.history(CS._rows), dq=dq.get("score") if dq else None)
    if lean.get("divergence_high"):
        c["locks"].append(dict(key="consistency", label="Consistencia", reason="Divergencia alta modelo vs mercado (>10 pp)")); c["approved"] = False
    pk["approved"] = c["approved"]; pk["locks"] = c["locks"]; pk["tier"] = c["tier"]


def approve_light(a):
    """Aprobación del pick principal sin datos de enriquecimiento (listas). dict(approved, label, market, side, line, ev, reason)."""
    a2 = dict(a); a2["picks"] = dict(a.get("picks") or {})
    try: dq = data_quality(a2)
    except Exception: dq = {"score": None}
    _approve(a2, dict(dq, score=None))
    pk = a2["picks"]; lean = pk.get("lean") or {}
    return dict(approved=bool(pk.get("approved")), label=lean.get("label"), market=str(lean.get("market") or "").lower(), side=lean.get("side"),
                line=lean.get("line"), ev=lean.get("ev"), p_final=lean.get("p_final"),
                reason="; ".join(l["reason"] for l in pk.get("locks") or []) or None)


def approve_row(r):
    """Aprobación de un pick registrado (fila de picks) con la política vigente."""
    from . import policy as POL, consistency as CS, board as BD
    m = BD.metrics(r.get("odds"), r.get("p_final"), r.get("p_nv"), r.get("p_model"))
    if not m:
        return dict(approved=False, ev_pct=None, block_reason="Sin cuota: no es pick")
    it = dict(p_final=m["p_final"], ev_pct=m["ev_pct"], sport=r.get("sport"), market=r.get("market"), live=False)
    c = POL.check(it, POL.history(CS._rows))
    if m.get("divergence_high"):
        c["locks"].append(dict(key="consistency", label="Consistencia", reason="Divergencia alta modelo vs mercado (>10 pp)")); c["approved"] = False
    from . import revision as RV
    k = RV.candado(r)      # un pick invalidado o en espera nunca sale como recomendación, aunque su EV registrado se vea bien
    if k: c["locks"].insert(0, k); c["approved"] = False
    return dict(approved=c["approved"], ev_pct=m["ev_pct"], block_reason="; ".join(l["reason"] for l in c["locks"]) or None, **(dict(estado=k["estado"]) if k and k["estado"] else {}))


def attach(a, league, eid):
    try:
        dq = data_quality(a)
        v = validate(a, dq)
        a["data_quality"] = dq; a["validation"] = v
        _approve(a, dq)
        LAST[(league, str(eid))] = dict(dq=dq, validation=v, lean=((a.get("picks") or {}).get("lean") or {}).get("label"), ts=time.time())
    except Exception:
        pass
    return a
