from server import lectura as L


def _out(lines, splits, sport="nfl"):
    return dict(game=dict(sport=sport, home=dict(name="WAS"), away=dict(name="ATL")),
                market=dict(history=dict(lines=lines, splits=splits), splits_src="AN"))


def test_movimiento_contra_el_publico():
    lines = {"spread": {"pin": {"home": [[1, -6.0, -110], [2, -5.5, -110]]}}}
    splits = {"spread": {"home": [[2, 72, 71]], "away": [[2, 28, 29]]}}
    r = L.read(_out(lines, splits))[0]
    assert r["to"] == "away" and r["public"] == "home" and r["rlm"] and r["side"] == "away"


def test_sin_movimiento_sin_direccion():
    lines = {"ml": {"pin": {"home": [[1, None, -150]], "away": [[1, None, 130]]}}}
    r = L.read(_out(lines, {}))[0]
    assert r["to"] is None and r["side"] is None and "sin dirección" in r["verdict"]


def test_total_dinero_grande():
    lines = {"total": {"pin": {"over": [[1, 40.5, -110], [3, 43.5, -110]]}}}
    splits = {"total": {"over": [[3, 77, 88]], "under": [[3, 23, 12]]}}
    r = L.read(_out(lines, splits))[0]
    assert r["to"] == "over" and r["big"] == "over" and r["side"] == "over" and not r["rlm"]


def test_sin_datos_no_inventa():
    assert L.read(_out({}, {})) is None
