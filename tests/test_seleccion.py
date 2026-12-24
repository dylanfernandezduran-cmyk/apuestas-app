"""Tenis en games, Confidence Score v2 (componentes, registro solo antes del inicio, evaluación) y price shopping."""
import sqlite3
import time

import pytest

from server import confianza as CF
from server import precios as PR
from server.prediction import tennis_games


def test_tennis_games_parsing():
    assert tennis_games("6-3 5-7 1-6") == (12, 16)
    assert tennis_games("7-6(5) 6-4") == (13, 10)
    assert tennis_games("") is None
    assert tennis_games(None) is None
    assert tennis_games("RET") is None


def test_outcome_by_market():
    assert CF.outcome("ml", "home", None, 3, 1) == 1
    assert CF.outcome("ml", "away", None, 3, 1) == 0
    assert CF.outcome("spread", "home", -1.5, 3, 1) == 1
    assert CF.outcome("spread", "away", 1.5, 3, 1) == 0
    assert CF.outcome("total", "over", 3.5, 3, 1) == 1
    assert CF.outcome("total", "under", 4.0, 3, 1) is None      # push
    # tenis en games: 12-16 → Más de 22.5 gana; hándicap +3.5 del local pierde (−4)
    assert CF.outcome("total", "over", 22.5, 12, 16) == 1
    assert CF.outcome("spread", "home", 3.5, 12, 16) == 0


def _opt(**k):
    o = dict(market="Ganador", side="home", line=None, p_nv=0.55, price=-110, ev_pin=4.0, need=2.0, nv_src="pin", book_real="DraftKings",
             market_against=False, segment={"estado": "ok"}, tier="valor")
    o.update(k); return o


def test_score_bounds_and_components():
    out = dict(league="nba", id="1", sport="baloncesto", start_ts=time.time() + 7200, intel={})
    s = CF.score(out, _opt())
    assert 0 <= s["score"] <= 100 and s["bucket"] in ("alta", "media", "baja")
    keys = {c["key"] for c in s["comps"]}
    assert {"pinnacle", "precio_real", "valor", "mercado", "alineaciones", "historial", "datos"} <= keys
    assert all(0 <= c["points"] <= c["max"] for c in s["comps"])
    # sin Pinnacle y sin valor el puntaje baja, la probabilidad NO entra al puntaje
    lo = CF.score(out, _opt(nv_src=None, ev_pin=-3.0, market_against=True, segment={"estado": "mal"}))
    assert lo["score"] < s["score"]
    a = CF.score(out, _opt(p_nv=0.30)); b = CF.score(out, _opt(p_nv=0.80))
    assert a["score"] == b["score"]          # confianza ≠ probabilidad de ganar


def test_log_only_before_start(tmp_path, monkeypatch):
    from server import history
    db = tmp_path / "t.db"
    monkeypatch.setattr(history, "_open", lambda: sqlite3.connect(db))
    from datetime import datetime, timezone
    iso = lambda t: datetime.fromtimestamp(t, timezone.utc).strftime("%Y-%m-%dT%H:%MZ")
    fut = dict(game=dict(league="nba", id="9", date=iso(time.time() + 3600)), intel={})
    past = dict(game=dict(league="nba", id="10", date=iso(time.time() - 600)), intel={})
    o = _opt(); o["conf"] = CF.score(fut, o)
    CF.log(fut, [o]); CF.log(past, [dict(o)])
    n = sqlite3.connect(db).execute("SELECT eid FROM conf_log").fetchall()
    assert n == [("9",)]


def test_stats_ci_and_metrics():
    rows = [dict(p=0.5, y=i % 2, price=100, clv=0.01) for i in range(200)]
    st = CF._stats(rows)
    assert st["n"] == 200 and abs(st["acierto"] - 50) < 1e-6
    assert st["roi"] == 0.0 and st["ic95_roi"][0] <= 0 <= st["ic95_roi"][1] and st["clv_pp"] == 1.0
    assert abs(st["brier"] - 0.25) < 1e-6


def test_precios_ev_and_min_price(tmp_path, monkeypatch):
    from server import history
    db = tmp_path / "p.db"; c = sqlite3.connect(db)
    c.execute("CREATE TABLE lines(league,eid,ts,book,market,side,line,price)")
    c.execute("CREATE TABLE predictions(league,eid,sport,start_ts,home,away)")
    now = time.time()
    c.execute("INSERT INTO predictions VALUES('nba','1','baloncesto',?,'A','B')", (now + 3600,))
    for book, side, pr, ts in (("pin", "home", -110, now - 600), ("pin", "away", -110, now - 600), ("pin", "home", -120, now - 7200),
                               ("pin", "away", 100, now - 7200), ("an68", "home", 110, now - 300), ("an69", "home", -105, now - 300),
                               ("an79", "home", 900, now - 300)):
        c.execute("INSERT INTO lines VALUES('nba','1',?,?,?,?,?,?)", (ts, book, "ml", side, None, pr))
    c.commit()
    monkeypatch.setattr(history, "_open", lambda: sqlite3.connect(db))
    b = PR.board(now=now)
    o = [x for x in b["top"] if x["market"] == "ml" and x["side"] == "home"][0]
    assert abs(o["p_fair"] - 0.5) < 1e-6 and o["fair"] == 100
    assert o["best"]["book"] == "DraftKings" and o["best"]["ev"] == pytest.approx(5.0, abs=0.01)
    assert all(x["book"] != "bet365" for x in o["books"])           # +900 a 50 %: dato cruzado, descartado
    assert o["min_price"] >= 102 and o["status"] == "confirmar" and "respalda" in o["falta"]      # sólo dos casas: paga más que el mínimo, pero el contrato exige tres
    assert o["pin_move_pp"] is not None and o["pin_move_pp"] < 0     # abrió más favorito: se movió en contra
