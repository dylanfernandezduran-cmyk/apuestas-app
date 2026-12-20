from server import rachas as R, sistemas as S
from test_sistemas import CSV


def test_nfl_ats_y_ou_temporada():
    G = S.load_nfl(CSV)
    t = R.nfl_table(G, season=2020)["teams"]
    # BBB: perdió 10-30 recibiendo 3 (no cubre) y ganó 24-20 recibiendo 7.5 (cubre)
    assert t["BBB"]["record"] == "1-1" and t["BBB"]["ats"] == "1-1" and t["BBB"]["home_ats"] == "1-1"
    assert t["BBB"]["dog_ats"] == "1-1" and t["AAA"]["fav_ats"] == "1-0"
    assert t["BBB"]["last5"][0]["ats"] == "✓"


def test_tabla_futbol():
    from test_sistemas import FD
    F = S.fd_prev(S.load_fd(FD, "E0", "2425"))
    tab = R.fd_tables(F, "2425")["eng.1"]
    top = tab[0]
    assert top["team"] == "Chelsea" and top["pts"] == 4 and top["rec"] == "1-1-0"
    w = next(x for x in tab if x["team"] == "Wolves")
    assert w["pts"] == 1 and w["form"] == "PPE" and w["o25"] == 33


def test_tabla_espn():
    js = {"children": [{"name": "Eastern Conference", "standings": {"entries": [
        {"team": {"id": "2", "displayName": "Boston Celtics", "abbreviation": "BOS"},
         "stats": [{"name": "wins", "displayValue": "20"}, {"name": "losses", "displayValue": "8"}, {"name": "streak", "displayValue": "W3"},
                   {"name": "Home", "type": "home", "summary": "11-3"}, {"name": "Last Ten Games", "type": "lasttengames", "summary": "7-3"}]}]}}]}
    r = R.parse_espn_standings(js)[0]
    assert r["abbr"] == "BOS" and r["w"] == "20" and r["home"] == "11-3" and r["l10"] == "7-3" and r["group"] == "Eastern Conference"
