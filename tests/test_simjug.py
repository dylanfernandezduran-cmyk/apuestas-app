"""T121/T122: simulación conjunta por jugador (cópula gaussiana sobre las marginales de playermodel)."""
import random
from server import simjug as SJ


def _nba(n=20, seed=1):
    random.seed(seed); out = []
    for _ in range(n):
        m = 30 + random.random() * 8; p = max(0, int(m * .8 + random.gauss(0, 5)))
        out.append({"s": {"minutes": str(int(m)), "points": str(p), "totalRebounds": str(max(0, int(m * .25 + random.gauss(0, 2)))),
                          "assists": str(max(0, int(m * .2 + random.gauss(0, 2)))), "threePointFieldGoalsMade-threePointFieldGoalsAttempted": f"{random.randint(0, 5)}-8"}})
    return out


def test_nba_combos_y_lineas():
    sm = SJ.simulate("basketball", _nba(), want=("pts", 24.5))
    keys = {s["key"]: s for s in sm["stats"]}
    assert {"pts", "reb", "ast", "pr", "pa", "ar", "pra"} <= set(keys)
    assert abs(keys["pra"]["media"] - (keys["pts"]["media"] + keys["reb"]["media"] + keys["ast"]["media"])) < 1.0   # combos = suma de simulaciones
    for s in sm["stats"]:
        ps = [l["mas"] for l in s["lineas"]]
        assert ps == sorted(ps, reverse=True)
    assert SJ.p_over(sm, "pts", 24.5) is not None                     # la línea de la casa siempre se calcula
    assert 0 <= sm["triple_doble"] <= sm["doble_doble"] <= 100


def test_pocos_juegos_y_deporte_sin_soporte():
    assert SJ.simulate("basketball", _nba(5)) is None
    assert SJ.simulate("hockey", _nba()) is None


def test_nfl_receptor():
    random.seed(2); g = []
    for _ in range(12):
        rec = random.randint(2, 9)
        g.append({"s": {"receptions": str(rec), "receivingYards": str(rec * 11 + random.randint(-15, 20)), "rushingAttempts": "0", "rushingYards": "0"}})
    sm = SJ.simulate("football", g)
    keys = {s["key"] for s in sm["stats"]}
    assert {"rec", "rec_yds"} <= keys and "rush_yds" not in keys        # sin acarreos: no se inventa esa estadística
