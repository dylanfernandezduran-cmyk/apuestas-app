"""Exp. 25: el laboratorio lee lab/resultados/ablacion.json y crea sus filas."""
import json, os
from server import laboratorio as LAB


def test_ablacion_resultado_y_filas(monkeypatch):
    from server import montecarlo as MC
    monkeypatch.setattr(MC, "evaluate", lambda: {})          # no abre la base
    p = os.path.join(os.path.dirname(__file__), "..", "lab", "resultados", "ablacion.json")
    d = json.load(open(p, encoding="utf-8"))
    assert d["experimento"] == 25 and {"nfl", "futbol"} <= set(d)
    o = d["futbol"]["objetivos"]["shots"]
    assert "titular (alineación confirmada)" in o["ablacion"] and o["permutacion"]
    rows = [r for r in LAB.summary()["filas"] if r["market"].startswith("Ablación")]
    assert len(rows) == 3 and all("exp. 25" in r["nota"] for r in rows)


def test_exp26_27_filas(monkeypatch):
    from server import montecarlo as MC
    monkeypatch.setattr(MC, "evaluate", lambda: {})
    rows = LAB.summary()["filas"]
    assert any(r["market"].startswith("Jugador + equipo") for r in rows)
    assert any(r["market"].startswith("Remates por jugador") for r in rows)


def test_exp30_kaunitz(monkeypatch):
    from server import montecarlo as MC
    monkeypatch.setattr(MC, "evaluate", lambda: {})
    d = json.load(open(os.path.join(os.path.dirname(__file__), "..", "lab", "resultados", "kaunitz.json"), encoding="utf-8"))
    assert d["experimento"] == 30 and d["partidos"] > 10000
    assert any(r["market"].startswith("Kaunitz 2017") for r in LAB.summary()["filas"])
