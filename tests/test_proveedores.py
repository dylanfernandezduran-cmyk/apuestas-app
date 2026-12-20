import json, os, time, importlib

def _fresh(tmp_path, monkeypatch):
    monkeypatch.setenv("APUESTAS_DB", str(tmp_path / "h.db"))
    from server import history
    history._conn = None; history._last_line.clear(); history._last_split.clear()
    from server import cache as HC, proveedores as PV
    HC.STATS["by_host"] = {}; PV._persisted.clear()
    return history, HC, PV

def test_no_expone_llaves(tmp_path, monkeypatch):
    history, HC, PV = _fresh(tmp_path, monkeypatch)
    monkeypatch.setenv("ODDSPAPI_KEY", "SECRETO-123")
    d = PV.panel()
    assert "SECRETO-123" not in json.dumps(d)
    op = next(p for p in d["providers"] if p["id"] == "oddspapi")
    assert op["key_ok"] is True and op["key_name"] == "ODDSPAPI_KEY"
    monkeypatch.delenv("ODDSPAPI_KEY")
    op = next(p for p in PV.panel()["providers"] if p["id"] == "oddspapi")
    assert op["state"] == "sin_llave"

def test_estado_y_persistencia_sin_duplicar(tmp_path, monkeypatch):
    history, HC, PV = _fresh(tmp_path, monkeypatch)
    HC.host_event("guest.api.arcadia.pinnacle.com", True)
    HC.host_event("api.actionnetwork.com", False, "HTTP 500")
    d = PV.panel(); PV.panel()     # dos llamadas en la misma corrida no duplican el conteo
    st = {p["id"]: p for p in d["providers"]}
    assert st["pinnacle"]["state"] == "ok"
    assert st["actionnetwork"]["state"] == "error" and "500" in st["actionnetwork"]["last_err"]
    assert st["espn"]["state"] == "sin_datos"
    days = next(p for p in PV.panel()["providers"] if p["id"] == "pinnacle")["days"]
    assert days[0]["ok"] == 1

def test_cruce_entre_fuentes(tmp_path, monkeypatch):
    history, HC, PV = _fresh(tmp_path, monkeypatch)
    now = time.time(); t0 = int(now - 3600)
    # Pinnacle directo (americano) y DraftKings vía Action Network
    history.record("eng.1", "1", [dict(id="pin", ml=dict(home=-200, draw=+350, away=+600)),
                                   dict(id="an68", ml=dict(home=-190, draw=+320, away=+500))], {}, ts=t0)
    from server import mascasas as MC
    c = MC._c()
    books = {"pinnacle": {"home": 1.5, "draw": 4.5, "away": 7.0}, "draftkings": {"home": 1.53, "draw": 4.2, "away": 8.5}}
    c.execute("INSERT INTO mas_casas VALUES(?,?,?,?,?,?,?)", ("eng.1", "1", "Arsenal", "United", int(now + 3600), json.dumps(books), int(now)))
    c.commit()
    cx = PV.cross_check(now)
    assert cx["pairs"] == 6
    # DraftKings visitante: 8.5 (OddsPapi) vs 6.0 (Action Network) -> desfase marcado
    assert any(x["book"] == "draftkings" and x["side"] == "away" for x in cx["items"])
    assert not any(x["book"] == "Pinnacle" for x in cx["items"])

def test_cobertura(tmp_path, monkeypatch):
    history, HC, PV = _fresh(tmp_path, monkeypatch)
    history.record("nba", "a", [dict(id="pin", ml=dict(home=-110, away=-110)), dict(id="an68", ml=dict(home=-105, away=-115))], {})
    history.record("nba", "b", [dict(id="an69", ml=dict(home=-105, away=-115))], {})
    cov = {x["league"]: x for x in PV.coverage()}
    assert cov["nba"] == dict(league="nba", games=2, pin=1, an=2, both=1, no_fair=1)
