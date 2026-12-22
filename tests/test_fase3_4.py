"""NBA/NFL: cuartos 2-4 (calificación y simulación), intentos y doble-doble, TD por equipo, partido desequilibrado."""
from server import mercados as MK, montecarlo as MC, props as P


def test_period_score_quarters_2_to_4():
    lh, la = [28, 30, 25, 27, 8], [22, 31, 26, 20, 10]       # con tiempo extra
    assert MK.period_score("basketball", "q2", lh, la) == (30, 31)
    assert MK.period_score("basketball", "q3", lh, la) == (25, 26)
    assert MK.period_score("basketball", "q4", lh, la) == (35, 30)      # el 4.º incluye el tiempo extra (regla de Pinnacle)
    assert MK.period_score("basketball", "q3", lh[:2], la[:2]) is None


def test_attempts_and_double_double():
    s = {"threePointFieldGoalsMade-threePointFieldGoalsAttempted": "4-11", "fieldGoalsMade-fieldGoalsAttempted": "9-20",
         "points": "22", "totalRebounds": "11", "assists": "10", "steals": "1", "blocks": "0"}
    assert P.stat_value("basketball", "fg3a", s) == 11 and P.stat_value("basketball", "fga", s) == 20
    assert P.stat_value("basketball", "fg3", s) == 4
    assert P.stat_value("basketball", "dd", s) == 1 and P.stat_value("basketball", "td3", s) == 1
    assert P.stat_value("basketball", "dd", {"points": "22"}) is None


def _us(league, tot, sp):
    return dict(game=dict(league=league, id="1"), market=dict(books=[dict(id="pin", nv=dict(total=dict(line=tot), spread=dict(line=sp)))]))


def test_nba_quarters_and_blowout():
    m = {x["nombre"]: x for x in MC.us(_us("nba", 225.5, -6.5), "nba")["mercados"]}
    for q in ("2.º cuarto", "3.er cuarto", "4.º cuarto"):
        assert 40 < m[f"{q} · total"]["p"] < 60 and m[f"{q} · gana el local"]["p"] > 50
    assert 20 < m["Partido desequilibrado"]["p"] < 45
    even = {x["nombre"]: x for x in MC.us(_us("nba", 225.5, 0.0), "nba")["mercados"]}
    assert even["Partido desequilibrado"]["p"] < m["Partido desequilibrado"]["p"]


def test_nfl_team_touchdowns():
    m = [x for x in MC.us(_us("nfl", 44.5, -3.5), "nfl")["mercados"] if x["nombre"].startswith("TD del")]
    loc = {x["linea"]: x["p"] for x in m if "local" in x["nombre"]}
    vis = {x["linea"]: x["p"] for x in m if "visitante" in x["nombre"]}
    assert loc["2 o más"] > loc["3 o más"] > loc["4 o más"] and loc["3 o más"] > vis["3 o más"]
