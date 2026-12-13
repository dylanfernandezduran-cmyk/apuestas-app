import json, os
from server import previa as PV

FX = os.path.join(os.path.dirname(__file__), "fixtures", "previa")
def load(n): return json.load(open(os.path.join(FX, n + ".json")))
def teams(d):
    comp = d["header"]["competitions"][0]["competitors"]
    s = lambda c: dict(id=str(c["team"]["id"]), name=c["team"]["displayName"], short=c["team"].get("shortDisplayName"))
    return dict(home=s(next(c for c in comp if c["homeAway"] == "home")), away=s(next(c for c in comp if c["homeAway"] == "away")))

def test_nfl_estadio_clima_estilo_duelo():
    d = load("nfl"); out = PV.build(d, teams(d), "football")
    v = out["venue"]
    assert v["name"] == "Hard Rock Stadium" and v["surface"] == "Pasto natural" and v["roof"] == "Al aire libre"
    assert v["weather"]["temp_c"] == 27 and v["weather"]["wind_kmh"] == 37 and "viento" in v["weather"]["note"]
    assert set(out["style"]) == {"home", "away"} and out["style"]["home"]["label"] in ("Juega por tierra", "Juega por aire", "Balanceado")
    assert 1 <= len(out["clashes"]) <= 2 and len({c["side"] for c in out["clashes"]}) == len(out["clashes"])
    assert [l["cat"] for l in out["leaders"]] == ["Pases", "Carrera", "Recepción"]
    assert any(r["label"] == "Puntos por juego" for r in out["stats"])

def test_forma_mas_reciente_primero_y_racha():
    d = load("nfl"); f = PV.build(d, teams(d), "football")["form"]
    a = f["away"]["games"]                                       # Chicago: 5 ganados
    assert a[0]["date"] >= a[-1]["date"] and f["away"]["record"] == "5-0" and f["away"]["streak"] == "Ganó 5 seguidos"
    assert f["home"]["streak"] == "Perdió 5 seguidos"

def test_nhl_serie_temporada():
    d = load("nhl"); out = PV.build(d, teams(d), "hockey")
    assert out["venue"]["roof"].startswith("Techado") and "surface" not in out["venue"]
    assert out["h2h"]["title"] == "Serie de la temporada" and out["h2h"]["games"][0]["winner"] == "CBJ"
    assert out["style"] is None

def test_futbol_empates_y_enfrentamientos_viejos():
    d = load("soc"); out = PV.build(d, teams(d), "soccer")
    assert "E" in out["form"]["home"]["record"]                 # formato G/E/P cuando hubo empate
    assert out["h2h"]["title"] == "Últimos enfrentamientos" and out["h2h"]["summary"] is None
    assert out["h2h"]["games"][0]["date"] > out["h2h"]["games"][-1]["date"]

def test_sin_datos_no_inventa():
    assert PV.build({}, dict(home=dict(id="1"), away=dict(id="2")), "football") is None
    assert PV.build({"gameInfo": {"venue": {}}}, dict(home=dict(id="1"), away=dict(id="2")), "basketball") is None
