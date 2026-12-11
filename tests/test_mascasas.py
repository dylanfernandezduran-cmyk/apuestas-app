"""Más casas (OddsPapi): lectura del 1X2, justo de Pinnacle, valor, presupuesto de consultas y que sin llave no hace nada."""
import asyncio
from server import mascasas as MC


def _payload():
    def mk(h, d, a, act=True):
        o = lambda p: {"players": {"0": {"price": p, "active": act}}}
        return {"markets": {"101": {"outcomes": {"101": o(h), "102": o(d), "103": o(a)}}}}
    return {"bookmakerOdds": {"pinnacle": mk(2.10, 3.40, 3.70), "caliente.mx": mk(2.30, 3.30, 3.40), "bet365": mk(2.05, 3.30, 3.60),
                              "demo": mk(9, 9, 9), "x+y": mk(9, 9, 9), "apagada": mk(5, 5, 5, act=False)}}


def test_lectura_y_valor():
    b = MC.parse_1x2(_payload())
    assert set(b) == {"pinnacle", "caliente.mx", "bet365"}
    f = MC.fair(b)
    assert abs(sum(f.values()) - 1) < 1e-9
    v = MC.value_finds(b)
    assert v and v[0]["book"] == "caliente.mx" and v[0]["side"] == "home" and v[0]["ev"] > 2 and v[0]["mx"]
    assert all(x["book"] != "bet365" for x in v)
    assert MC.best_prices(b)["home"] == ("caliente.mx", 2.30)


def test_sin_pinnacle_no_hay_valor():
    b = MC.parse_1x2(_payload()); b.pop("pinnacle")
    assert MC.fair(b) is None and MC.value_finds(b) == []


def test_torneos():
    t = [{"tournamentId": 1, "categoryName": "England", "tournamentName": "Premier League"},
         {"tournamentId": 2, "categoryName": "Mexico", "tournamentName": "Liga MX, Apertura"},
         {"tournamentId": 3, "categoryName": "Wales", "tournamentName": "Premier League"}]
    ids = MC.tournament_ids(t)
    assert ids["eng.1"] == 1 and ids["mex.1"] == 2


def test_sin_llave_no_consulta(db, monkeypatch):
    monkeypatch.delenv("ODDSPAPI_KEY", raising=False)
    assert asyncio.run(MC.daily()) == 0
    assert MC.board()["active"] is False


def test_presupuesto(db, monkeypatch):
    monkeypatch.setenv("ODDSPAPI_KEY", "x")
    for _ in range(MC.MAX_DAY): MC._spend()
    assert MC._can_spend() is False
    assert MC._get("/sports", {}) is None          # sin presupuesto ya no consulta
