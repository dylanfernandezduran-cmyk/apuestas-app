"""Escáner: chips de deporte y liga (sólo lo que existe en las filas, con nombre y cantidad)."""
import os
from server import escaner as E
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def test_filtros_from_rows():
    rows = [dict(sport="futbol", league="eng.1"), dict(sport="futbol", league="esp.1"), dict(sport="futbol", league="eng.1"), dict(sport="nba", league="nba")]
    f = E.filtros(rows)
    assert [(d["key"], d["label"], d["n"]) for d in f["deportes"]] == [("futbol", "Fútbol", 3), ("nba", "NBA", 1)]
    assert [(l["key"], l["label"], l["sport"], l["n"]) for l in f["ligas"]][:2] == [("eng.1", "Premier League", "futbol", 2), ("esp.1", "LaLiga", "futbol", 1)]
    assert E.filtros([]) == dict(deportes=[], ligas=[])


def test_js_uses_design_system_chips():
    js = open(os.path.join(ROOT, "static", "escaner.js"), encoding="utf-8").read()
    assert "function escChips" in js and 'class="pill' in js and "aria-pressed" in js and "ESC.f.league=''" in js
