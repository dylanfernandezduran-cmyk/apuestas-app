import asyncio, json, time
from server import nbanhl as NH


def _fresh(tmp_path, monkeypatch):
    monkeypatch.setenv("APUESTAS_DB", str(tmp_path / "h.db"))
    from server import history, cuotas_ext as CX
    history._conn = None; history._last_line.clear(); history._last_split.clear()
    NH._last.clear(); CX._last.clear()
    for k in ("PROPLINE_API_KEY",): monkeypatch.delenv(k, raising=False)
    return history, CX


def test_fotos_apertura_actual_cierre_y_justo_pinnacle(tmp_path, monkeypatch):
    _fresh(tmp_path, monkeypatch)
    t0 = 1797000000
    row = lambda book, side, line, price: dict(book=book, player="Jayson Tatum", aid="4065648", key="pts", side=side, line=line, price=price)
    NH.store("nba", "9", "espn", [row("draftkings", "over", 27.5, -110), row("draftkings", "under", 27.5, -110)], t0)
    assert NH.store("nba", "9", "espn", [row("draftkings", "over", 27.5, -110)], t0 + 60) == 0          # sin cambio: no se guarda
    NH.store("nba", "9", "espn", [row("draftkings", "over", 27.5, +105), row("draftkings", "under", 27.5, -125)], t0 + 3600)
    NH.store("nba", "9", "pinnacle", [row("pinnacle", "over", 27.5, -120), row("pinnacle", "under", 27.5, +100)], t0 + 3600)
    v = NH.props_view("nba", "9", start_ts=t0 + 7200, now=t0 + 9000)
    x = v[0]
    dk = next(b for b in x["books"] if b["book"] == "draftkings")
    assert dk["over"]["open"] == -110 and dk["over"]["now"] == 105 and dk["over"]["close"] == 105
    assert x["fair_src"] == "Pinnacle" and round(x["fair"], 3) == round(NH._nv(-120, 100), 3)
    assert x["best"]["over"]["book"] == "DraftKings" and x["best"]["over"]["ev"] > 0            # +105 contra justo ~52.4%


def test_sin_justo_no_hay_ev_y_consenso_con_3_casas(tmp_path, monkeypatch):
    _fresh(tmp_path, monkeypatch)
    r = lambda b, s, p: dict(book=b, player="Connor McDavid", aid=None, key="shots", side=s, line=3.5, price=p)
    NH.store("nhl", "5", "propline", [r("draftkings", "over", -115), r("draftkings", "under", -105)])
    x = NH.props_view("nhl", "5")[0]
    assert x["fair"] is None and x["best"]["over"]["ev"] is None
    NH.store("nhl", "5", "propline", [r("draftkings", "over", -115), r("draftkings", "under", -105), r("fanduel", "over", -110), r("fanduel", "under", -110), r("bovada", "over", -105), r("bovada", "under", -115)])
    x = NH.props_view("nhl", "5")[0]
    assert x["fair_src"].startswith("consenso de 3") and x["best"]["over"]["book"] == "Bovada"


def test_comparador_precio_y_proveedor(tmp_path, monkeypatch):
    _fresh(tmp_path, monkeypatch)
    r = lambda b, s, p, l=24.5: dict(book=b, player="Luka Doncic", aid="1", key="ast", side=s, line=l, price=p)
    NH.store("nba", "7", "espn", [r("draftkings", "over", -110), r("draftkings", "under", -110)])
    NH.store("nba", "7", "propline", [r("draftkings", "over", +120), r("draftkings", "under", -150), r("fanduel", "over", -110, 26.5), r("fanduel", "under", -110, 26.5)])
    d = NH.discrepancies("nba", NH.props_view("nba", "7"))
    kinds = {x["kind"] for x in d}
    assert "proveedor" in kinds and "precio" in kinds
    assert any(x["kind"] == "linea" for x in NH.line_shopping("nba", "7"))


PL_LINES = [{"id": "pl1", "home_team": "Boston Celtics", "away_team": "New York Knicks", "bookmakers": [{"key": "fanduel", "markets": [
    {"key": "totals", "team": None, "outcomes": [{"name": "Over", "price": -110, "point": 221.5}, {"name": "Under", "price": -110, "point": 221.5}]},
    {"key": "totals", "team": "Boston Celtics", "outcomes": [{"name": "Over", "price": -115, "point": 113.5}, {"name": "Under", "price": -105, "point": 113.5}]},
    {"key": "spreads", "outcomes": [{"name": "Boston Celtics", "price": -110, "point": -2.5}, {"name": "New York Knicks", "price": -110, "point": 2.5}]}]}]}]
PL_PROPS = {"bookmakers": [{"key": "fanduel", "markets": [
    {"key": "player_points", "outcomes": [{"name": "Over", "description": "Jayson Tatum", "price": -110, "point": 27.5},
                                          {"name": "Under", "description": "Jayson Tatum", "price": -110, "point": 27.5}]},
    {"key": "player_points_alternate", "outcomes": [{"name": "Over", "description": "Jayson Tatum", "price": 180, "point": 32.5}]},
    {"key": "player_turnovers", "outcomes": [{"name": "Over", "description": "Jayson Tatum", "price": 120, "point": 2.5}]}]}]}


def test_propline_parsers():
    from server import cuotas_ext as CX
    rows = CX.parse_propline_lines(PL_LINES, "q1")["pl1"]
    assert dict(book="fanduel", market="q1:tt_home", side="over", line=113.5, price=round(1 + 100 / 115, 3)) in rows
    assert any(r["market"] == "q1:spread" and r["side"] == "away" and r["line"] == 2.5 for r in rows)
    pr = CX.parse_propline_props(PL_PROPS, "nba")
    assert dict(book="fanduel", player="Jayson Tatum", aid=None, key="pts", side="over", line=32.5, price=180) in pr
    assert any(r["key"] == "tov" for r in pr)
    nhl = CX.parse_propline_props({"bookmakers": [{"key": "draftkings", "markets": [
        {"key": "player_goals", "outcomes": [{"name": "Yes", "description": "Auston Matthews", "price": 105}]},
        {"key": "goalie_saves", "outcomes": [{"name": "Over", "description": "Igor Shesterkin", "price": -115, "point": 27.5}]}]}]}, "nhl")
    assert dict(book="draftkings", player="Auston Matthews", aid=None, key="goals", side="over", line=0.5, price=105) in nhl
    assert any(r["key"] == "saves" and r["line"] == 27.5 for r in nhl)


class R:
    def __init__(self, data): self.status_code, self._d, self.headers = 200, data, {}
    def json(self): return self._d


def test_propline_sin_llave_no_consulta_y_con_llave_guarda(tmp_path, monkeypatch):
    history, CX = _fresh(tmp_path, monkeypatch)
    calls = []
    def getter(url, params=None, headers=None, timeout=None):
        calls.append(url)
        if url.endswith("/events"): return R([{"id": "pl1", "espn_event_id": "401"}])
        if params and "player_points" in params.get("markets", ""): return R([dict(PL_LINES[0], bookmakers=PL_LINES[0]["bookmakers"] + PL_PROPS["bookmakers"])])
        return R(PL_LINES)
    asyncio.run(CX.run_propline(getter=getter)); assert calls == []
    monkeypatch.setenv("PROPLINE_API_KEY", "SECRETO-PL")
    async def games(lg): return [dict(id="401", state="pre", home=dict(name="Boston Celtics"), away=dict(name="New York Knicks"))] if lg == "nba" else []
    monkeypatch.setattr(CX, "_games", games)
    n = asyncio.run(CX.run_propline(getter=getter))
    assert n > 0 and CX.usage("propline")["day"] == 1 + 7                    # eventos + partido (con props) + 6 periodos: una consulta por deporte
    v = NH.props_view("nba", "401")
    assert any(x["key"] == "pts" and x["line"] == 27.5 for x in v)
    gv = NH.game_view("nba", "401")
    assert "q1" in gv and gv["q1"]["tt_home"]["over"]["line"] == 113.5
    assert "SECRETO-PL" not in json.dumps(CX.status())


def test_clv_de_prop_registrado(tmp_path, monkeypatch):
    history, CX = _fresh(tmp_path, monkeypatch)
    from server import propvalor as PV
    PV._ensure()
    c = history._open()
    c.execute("INSERT INTO prop_picks(league, eid, aid, player, key, side, line, price, book, status, start_ts) VALUES('nba','3','1','Jayson Tatum','pts','over',27.5,-110,'DraftKings','PENDIENTE',?)", (1797000000,))
    c.commit()
    r = lambda p: dict(book="draftkings", player="Jayson Tatum", aid="1", key="pts", side="over", line=27.5, price=p)
    NH.store("nba", "3", "espn", [r(-110)], 1796990000); NH.store("nba", "3", "espn", [r(-135)], 1796999000)
    x = NH.props_clv("nba", "3", 1797000000)[0]
    assert x["close"] == -135 and x["clv_pp"] > 0                            # el precio subió: le ganamos al cierre


def test_dk_normal_gana_a_alterna_en_la_misma_linea():
    allp = [dict(aid="1", key="fg3", kind="ou", line=1.5, over=101, under=-132), dict(aid="1", key="fg3", kind="ms", line=1.5, over=100, under=None),
            dict(aid="1", key="fg3", kind="ms", line=2.5, over=314, under=None)]
    rows = NH.dk_rows(allp, {"1": "Kevin Durant"})
    assert [r["price"] for r in rows if r["line"] == 1.5 and r["side"] == "over"] == [101]
    assert any(r["line"] == 2.5 for r in rows)


def test_propline_empareja_por_nombre_si_no_hay_id_espn(tmp_path, monkeypatch):
    history, CX = _fresh(tmp_path, monkeypatch)
    monkeypatch.setenv("PROPLINE_API_KEY", "x")
    def getter(url, params=None, headers=None, timeout=None):
        if url.endswith("/events"): return R([{"id": "pl1", "espn_event_id": None, "home_team": "Boston Celtics", "away_team": "New York Knicks",
                                               "commence_time": "2026-12-21T00:30:00Z"}])
        if params and "player_points" in params.get("markets", ""): return R([dict(PL_LINES[0], bookmakers=PL_LINES[0]["bookmakers"] + PL_PROPS["bookmakers"])])
        return R(PL_LINES)
    async def games(lg): return [dict(id="401", state="pre", date="2026-12-21T00:30Z", home=dict(name="Boston Celtics"), away=dict(name="New York Knicks"))] if lg == "nba" else []
    monkeypatch.setattr(CX, "_games", games)
    assert asyncio.run(CX.run_propline(getter=getter)) > 0
    assert any(x["key"] == "pts" for x in NH.props_view("nba", "401"))
