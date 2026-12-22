"""Motor Monte Carlo y campos por apuesta: reproduce a Pinnacle, converge, congela sólo antes del inicio, no inventa."""
import sqlite3
import time
from datetime import datetime, timezone

import numpy as np

from server import detalle_apuesta as DA
from server import history
from server import montecarlo as MC


def _soccer(ph=0.45, pd=0.28, pa=0.27, start=None):
    iso = datetime.fromtimestamp(start or time.time() + 7200, timezone.utc).strftime("%Y-%m-%dT%H:%MZ")
    return dict(kind="team", game=dict(league="esp.1", id="1", date=iso), market=dict(books=[dict(id="pin", nv=dict(ml=dict(home=ph, draw=pd, away=pa)))]))


def test_soccer_reproduces_pinnacle():
    s = MC.soccer(_soccer())
    lh, la = s["lambdas"]["local"], s["lambdas"]["visitante"]
    M = MC._dc(lh, la, -0.05)
    assert abs(M[MC.I > MC.J].sum() - 0.45) < 1e-4 and abs(M[MC.I < MC.J].sum() - 0.27) < 1e-4
    h = {x["linea"]: x for x in s["handicap"]}
    assert abs(h[-0.5]["gana"] - 45.0) < 0.2                      # −0.5 del local = gana el local
    assert abs(h[0.0]["devuelve"] - 28.0) < 0.3                    # 0 = devuelve con el empate
    assert h[-0.25]["devuelve"] == round(h[0.0]["devuelve"] / 2, 1) or abs(h[-0.25]["devuelve"] - h[0.0]["devuelve"] / 2) < 0.11


def test_no_market_no_simulation():
    d = _soccer(); d["market"]["books"] = []
    assert MC.for_game(d) is None


def test_us_converges_and_centers_on_line():
    d = dict(kind="team", game=dict(league="nba", id="9", date="2030-01-01T00:00Z"),
             market=dict(books=[dict(id="pin", nv=dict(total=dict(line=220.5), spread=dict(line=-6.0)))]))
    s = MC.us(d, "nba")
    assert s["simulaciones"] >= 10000 and s["error_estandar_max_pp"] <= 0.25
    tot = [m for m in s["mercados"] if m["nombre"].startswith("Total")][0]
    assert abs(tot["p"] - 50) < 1.5                                 # centrado en el cierre
    home = [m for m in s["mercados"] if m["nombre"] == "Puntos local"][0]
    assert home["linea"] == "más de 113.5"                          # (220.5 + 6) / 2 = 113.25 → 113.5


def test_freeze_only_before_start(tmp_path, monkeypatch):
    db = tmp_path / "m.db"
    monkeypatch.setattr(history, "_open", lambda: sqlite3.connect(db))
    fut = _soccer(); assert MC.log(fut, MC.soccer(fut)) == 9      # btts, portería a cero ×2, 2.º tiempo ×2, goles por equipo ×4
    past = _soccer(start=time.time() - 600); past["game"]["id"] = "2"
    assert MC.log(past, MC.soccer(past)) == 0


def test_detalle_interval_uses_measured_calibration():
    e, grp = DA.ece("nba", "Ganador")
    assert e is not None and grp["grupo"] == "nba · ganador"
    o = dict(market="Ganador", side="home", p_nv=0.55, price=110, ev_pin=15.5, need=2.0, fails=[], segment={})
    r = DA.enrich(dict(game=dict(league="nba", id="x")), o)
    assert r["intervalo"]["bajo"] < 55 < r["intervalo"]["alto"]
    lo = (0.55 - e) * 2.1 - 1
    assert r["ev_robusto"] == (lo > 0)
    assert r["como"] and r["fuentes"][0].startswith("Pinnacle")
