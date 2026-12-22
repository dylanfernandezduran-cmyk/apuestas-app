"""SGP Lab: conjunta exacta (fútbol), simulada (NBA/NFL), incompatibles, redundantes, sin EV y sin props."""
from server import sgp


def L(mk, sel, line=None, kind="game"):
    return dict(kind=kind, market=mk, selection=sel, line=line, label=f"{mk} {sel} {line}")


def test_soccer_btts_over_positive_correlation():
    r = sgp.soccer_joint([L("btts", "si"), L("total", "over", 2.5)], 1.5, 1.2)
    assert r["ok"] and r["p_conjunta"] > r["p_producto"] and r["correlacion"] == "positiva" and r["ev"] is None


def test_soccer_draw_under_and_incompatible_redundant():
    r = sgp.soccer_joint([L("ml", "draw"), L("total", "under", 2.5)], 1.4, 1.1)
    assert r["p_conjunta"] > r["p_producto"]                       # empate y pocos goles van juntos
    x = sgp.soccer_joint([L("cs_home", "si"), L("btts", "si")], 1.4, 1.1)
    assert x["p_conjunta"] == 0 and x["incompatibles"]
    y = sgp.soccer_joint([L("ml", "home"), L("dc", "1X")], 1.4, 1.1)
    assert y.get("redundante")
    z = sgp.soccer_joint([L("total", "over", 2.0)], 1.4, 1.1)      # línea entera (con devolución): no se combina
    assert not z["ok"]


def test_us_joint_fav_and_over():
    P = dict(sd_total=17.675, sd_margen=13.654, corr=0.05)
    r = sgp.us_joint([L("ml", "home"), L("spread", "home", -6.5)], P, 225.5, 6.5)
    assert r.get("redundante") is True and abs(r["p_conjunta"] - r["marginales"][1]) < 0.01      # cubrir −6.5 implica ganar
    t = sgp.us_joint([L("tt_home", "over", 116.5), L("total", "over", 225.5)], P, 225.5, 6.5)
    assert t["p_conjunta"] > t["p_producto"] * 1.2                  # puntos del local y total: muy correlacionados


def test_props_not_computed():
    r = sgp.joint_for_game("nba", "basketball", "1", [L("ml", "home"), L("pts", "over", 20.5, kind="prop")])
    assert not r["ok"] and "no se ha medido" in r["motivo"]
