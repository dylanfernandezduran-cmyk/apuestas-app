"""Auditoría 19-dic: tenis sin resultado se anula a los 5 días; pick registrado con valor se sigue mostrando."""
import time
from server import grading as G


def _row(days_ago):
    return dict(league="atp", sport="tenis", market="ml", selection="home", odds=-150, home="A", away="B",
                start_ts=int(time.time() - days_ago * 86400), eid="187751")


def test_tenis_sin_resultado_se_anula_a_los_5_dias():
    res = dict(state="pending", missing=True, note="ya no aparece")
    assert G.grade_row(_row(2), res) is None                       # todavía espera
    g = G.grade_row(_row(6), res)
    assert g[0] == "ANULADO" and "5 días" in g[5]
    assert G.grade_row(_row(6), dict(state="pending", note="Fuente sin respuesta")) is None   # si la fuente no responde, no se anula


def test_pantalla_muestra_pick_registrado():
    import os
    js = open(os.path.join(os.path.dirname(__file__), "..", "static", "v4.js"), encoding="utf-8").read()
    assert "it.recorded&&it.recorded.tier==='valor'" in js
    d = open(os.path.join(os.path.dirname(__file__), "..", "server", "data.py"), encoding="utf-8").read()
    assert 'r["recorded"] = dict(' in d
