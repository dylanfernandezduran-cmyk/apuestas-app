"""T117/T118: córners y tarjetas dentro de la simulación de fútbol (mismo modelo de esquinas.py, sólo lectura)."""
import numpy as np
from server import montecarlo as MC, esquinas as CC


def test_corners_cards_block(monkeypatch):
    hist = [dict(ts=i, home=i % 2, cf=5 + i % 3, ca=4 + i % 2, kf=2, ka=2, comp="eng.1") for i in range(10)]
    monkeypatch.setattr(CC, "stored_history", lambda tid, ts: hist)
    monkeypatch.setattr(CC, "league_base", lambda ts: {"corners": dict(mean=5.0, home=1.05, away=0.95, phi=1.3), "cards": dict(mean=2.0, home=0.95, away=1.05, phi=1.1)})
    out = MC.corners_cards({"game": {"league": "eng.1", "date": "2026-12-26T15:00Z", "home": {"id": "1"}, "away": {"id": "2"}}})
    assert out and set(out) >= {"corners", "tarjetas", "muestra", "nota"}
    c = out["corners"]
    vals = list(c["total"].values())
    assert all(a >= b for a, b in zip(vals, vals[1:]))           # más líneas altas = menos probable
    for h in c["handicap"]:
        assert h["local"] + h["visitante"] <= 100.05             # sin empate en .5
    assert out["muestra"] == {"local": 10, "visitante": 10}


def test_corners_cards_sin_muestra(monkeypatch):
    monkeypatch.setattr(CC, "stored_history", lambda tid, ts: [])
    assert MC.corners_cards({"game": {"league": "eng.1", "date": "2026-12-26T15:00Z", "home": {"id": "1"}, "away": {"id": "2"}}}) is None
    assert MC.corners_cards({"game": {}}) is None
