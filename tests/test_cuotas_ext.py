import asyncio, json, time

def _fresh(tmp_path, monkeypatch):
    monkeypatch.setenv("APUESTAS_DB", str(tmp_path / "h.db"))
    from server import history
    history._conn = None; history._last_line.clear(); history._last_split.clear()
    from server import cuotas_ext as CX, cache as HC
    CX._last.clear(); HC.STATS["by_host"] = {}
    for k in ("THE_ODDS_API_KEY", "RUNDOWN_API_KEY", "SPORTWIZZARD_API_KEY"): monkeypatch.delenv(k, raising=False)
    return history, CX

GAMES = [dict(id="401", home=dict(name="Boston Celtics"), away=dict(name="New York Knicks"), date="2026-12-21T00:30Z", state="pre")]
TOA = [{"id": "x", "commence_time": "2026-12-21T00:30:00Z", "home_team": "Boston Celtics", "away_team": "New York Knicks",
        "bookmakers": [{"key": "draftkings", "markets": [
            {"key": "h2h", "outcomes": [{"name": "Boston Celtics", "price": 1.5}, {"name": "New York Knicks", "price": 2.7}]},
            {"key": "spreads", "outcomes": [{"name": "Boston Celtics", "price": 1.91, "point": -6.5}, {"name": "New York Knicks", "price": 1.91, "point": 6.5}]},
            {"key": "totals", "outcomes": [{"name": "Over", "price": 1.87, "point": 221.5}, {"name": "Under", "price": 1.95, "point": 221.5}]}]},
                       {"key": "williamhill_us", "markets": [{"key": "h2h", "outcomes": [{"name": "Boston Celtics", "price": 1.52}, {"name": "New York Knicks", "price": 2.65}]}]}]}]
RD = {"events": [{"event_id": "e1", "event_date": "2026-12-21T00:30:00Z",
                  "teams": [{"team_id": 10, "name": "Boston", "mascot": "Celtics", "is_home": True}, {"team_id": 11, "name": "New York", "mascot": "Knicks", "is_away": True}],
                  "markets": [{"market_id": 1, "period_id": 0, "name": "moneyline", "participants": [
                      {"id": 10, "type": "TYPE_TEAM", "name": "Boston Celtics", "lines": [{"prices": {"19": {"price": -200}, "23": {"price": -195}}}]},
                      {"id": 11, "type": "TYPE_TEAM", "name": "New York Knicks", "lines": [{"prices": {"19": {"price": 170}}}]}]},
                              {"market_id": 3, "period_id": 0, "name": "totals", "participants": [
                      {"id": 1, "type": "TYPE_RESULT", "name": "Over", "lines": [{"value": "221.5", "prices": {"19": {"price": -110}}}]}]}]}]}


def test_parse_toa_y_guardar_sin_duplicar(tmp_path, monkeypatch):
    history, CX = _fresh(tmp_path, monkeypatch)
    p = CX.parse_toa(TOA)
    rows = p[0][1]
    assert dict(book="caesars", market="ml", side="home", line=None, price=1.52) in rows
    assert dict(book="draftkings", market="spread", side="away", line=6.5, price=1.91) in rows
    assert CX.store("theoddsapi", "nba", GAMES, p) == len(rows)
    assert CX.store("theoddsapi", "nba", GAMES, p) == 0                      # sin cambios: no se guarda otra vez
    lt = {(r["book"], r["market"], r["side"]): r for r in CX.latest("nba", "401")}
    assert lt[("draftkings", "total", "over")]["line"] == 221.5


def test_parse_rundown_americano_a_decimal(tmp_path, monkeypatch):
    history, CX = _fresh(tmp_path, monkeypatch)
    p = CX.parse_rundown(RD, {"19": "DraftKings", "23": "FanDuel"})
    rows = p[0][1]
    assert dict(book="draftkings", market="ml", side="home", line=None, price=1.5) in rows
    assert dict(book="fanduel", market="ml", side="home", line=None, price=round(1 + 100 / 195, 4)) in rows
    assert dict(book="draftkings", market="total", side="over", line=221.5, price=round(1 + 100 / 110, 4)) in rows


def test_local_y_visita_al_reves_se_voltea(tmp_path, monkeypatch):
    history, CX = _fresh(tmp_path, monkeypatch)
    g = [dict(GAMES[0], home=dict(name="New York Knicks"), away=dict(name="Boston Celtics"))]
    CX.store("theoddsapi", "nba", g, CX.parse_toa(TOA))
    lt = {(r["book"], r["market"], r["side"]): r for r in CX.latest("nba", "401")}
    assert lt[("draftkings", "ml", "away")]["price"] == 1.5                 # Boston es visitante en ESPN


def test_sportwizzard_solo_lo_reconocido(tmp_path, monkeypatch):
    history, CX = _fresh(tmp_path, monkeypatch)
    ev = {"success": True, "data": [{"id": "s1", "startTime": "2026-12-21T00:30:00Z", "participants": [
        {"side": "home", "name": "Boston Celtics"}, {"side": "away", "name": "New York Knicks"}]}]}
    od = {"success": True, "data": [
        {"eventId": "s1", "market": "moneyline", "side": "home", "sportsbook": "DraftKings", "phase": "PRE", "selectionPrice": {"priceDecimal": 1.5}},
        {"eventId": "s1", "market": "rebounds", "side": "over", "sportsbook": "PrizePicks", "phase": "PRE", "selectionPrice": {"priceDecimal": 1.8}},
        {"eventId": "s1", "market": "moneyline", "side": "away", "sportsbook": "DraftKings", "phase": "LIVE", "selectionPrice": {"priceDecimal": 3.0}}]}
    rows = CX.parse_sportwizzard(ev, od)[0][1]
    assert rows == [dict(book="draftkings", market="ml", side="home", line=None, price=1.5)]


class R:
    def __init__(self, code, data, headers=None): self.status_code, self._d, self.headers = code, data, headers or {}
    def json(self): return self._d


def test_sin_llave_no_consulta_y_presupuesto(tmp_path, monkeypatch):
    history, CX = _fresh(tmp_path, monkeypatch)
    calls = []
    getter = lambda url, **k: calls.append(url) or R(200, [])
    asyncio.run(CX.run_toa(getter=getter)); assert calls == []           # sin llave: cero consultas
    monkeypatch.setenv("THE_ODDS_API_KEY", "SECRETO-TOA-999")
    from server import cuotas_ext
    async def fake_games(lg): return GAMES if lg == "nba" else []
    monkeypatch.setattr(cuotas_ext, "_games", fake_games)
    def getter2(url, params=None, headers=None, timeout=None):
        calls.append(url)
        if url.endswith("/sports"): return R(200, [{"key": "basketball_nba", "active": True}])
        return R(200, TOA, {"x-requests-remaining": "480"})
    n = asyncio.run(CX.run_toa(now=time.time(), getter=getter2))
    assert n > 0 and CX.usage("theoddsapi")["day"] == 3                    # 3 mercados = 3 créditos
    assert asyncio.run(CX.run_toa(now=time.time() + 60, getter=getter2)) == 0   # cada 12 h, no cada corrida
    assert "SECRETO-TOA-999" not in json.dumps(CX.status())


def test_429_apaga_el_proveedor(tmp_path, monkeypatch):
    history, CX = _fresh(tmp_path, monkeypatch)
    assert CX._http("therundown", "https://therundown.io/api/v2/x", getter=lambda *a, **k: R(429, {})) is None
    assert CX.can_spend("therundown") is False


def test_cruce_y_reporte_con_otra_fuente(tmp_path, monkeypatch):
    history, CX = _fresh(tmp_path, monkeypatch)
    from server import proveedores as PV, reporte as Rp, quality as Q
    now = time.time()
    # Action Network: DraftKings Boston -200 (1.5) -> coincide; Caesars -150 (1.667) vs 1.52 de The Odds API -> desfase
    history.record("nba", "401", [dict(id="an68", ml=dict(home=-200, away=170)), dict(id="an123", ml=dict(home=-150, away=130))], {}, ts=int(now - 600))
    CX.store("theoddsapi", "nba", GAMES, CX.parse_toa(TOA), now)
    cx = PV.cross_check(now)
    assert cx["pairs"] >= 3 and any(x["book"] == "caesars" and x["source"] == "theoddsapi" for x in cx["items"])
    # Reporte: Knicks ML a 2.7 en DraftKings (otra fuente) con prob. justa 0.40 -> +8%
    monkeypatch.setattr(Q, "panel", lambda out, c, pred: dict(signals=[]))
    monkeypatch.setattr(Rp, "seg_view", lambda k: dict(record="1-1", n=2, units=0, roi=0, estado="sin prueba"))
    monkeypatch.setattr(Rp, "_recorded_options", lambda lg, eid: [])
    out = dict(game=dict(league="nba", id="401", home=dict(name="Boston"), away=dict(name="NY")), odds={}, pred=None,
               picks=dict(candidates=[dict(label="Knicks ML", market="ML", side="away", price=150, book="BetMGM", ev_pin=0.0, p_nv=0.40, p_final=0.40)]))
    r = Rp.build(out)
    e = r["options"][0]["ext"]
    assert e["book"] == "draftkings" and e["dec"] == 2.7 and e["beats_us"] and round(e["ev"], 1) == 8.0
    assert r["ext"]["providers"] == ["theoddsapi"]


BS = [{"id": 1, "event_id": 9, "event": {"commence_time": "2026-12-21T00:30:00Z", "home_team": {"name": "Boston Celtics"}, "away_team": {"name": "New York Knicks"}},
       "bookmaker": {"key": "draftkings"}, "moneyline": {"home": -200, "away": 170, "draw": None},
       "spread": {"home": {"point": -6.5, "price": -110}, "away": {"point": 6.5, "price": -110}}, "total": {"number": 221.5, "over": -105, "under": -115}}]


def test_betstack_parse_y_rotacion(tmp_path, monkeypatch):
    history, CX = _fresh(tmp_path, monkeypatch)
    rows = CX.parse_betstack(BS)[0][1]
    assert dict(book="draftkings", market="ml", side="home", line=None, price=1.5) in rows
    assert dict(book="draftkings", market="total", side="under", line=221.5, price=round(1 + 100 / 115, 4)) in rows
    monkeypatch.setenv("BETSTACK_API_KEY", "x")
    from server import cuotas_ext
    async def fake_games(lg): return GAMES if lg == "nba" else []
    monkeypatch.setattr(cuotas_ext, "_games", fake_games)
    seen = []
    def getter(url, params=None, headers=None, timeout=None):
        seen.append(params.get("bookmaker_key", "betstack")); return R(200, BS)
    for i in range(3): asyncio.run(CX.run_betstack(now=time.time() + i, getter=getter))
    assert seen == ["betstack", "draftkings", "fanduel"]                   # una consulta por corrida, rotando casa
    assert CX.usage("betstack")["day"] == 3


def test_bettingdata_usa_formato_odds_api(tmp_path, monkeypatch):
    history, CX = _fresh(tmp_path, monkeypatch)
    monkeypatch.setenv("BETTINGDATA_API_KEY", "x")
    from server import cuotas_ext
    async def fake_games(lg): return GAMES if lg == "nba" else []
    monkeypatch.setattr(cuotas_ext, "_games", fake_games)
    asked = []
    def getter(url, params=None, headers=None, timeout=None):
        asked.append((params["sport_key"], headers.get("x-api-key"))); return R(200, TOA)
    assert asyncio.run(CX.run_bettingdata(now=time.time(), getter=getter)) > 0
    assert asked == [("basketball_nba", "x")] and CX.usage("bettingdata")["day"] == 1


def test_betstack_formatos_alternos():
    from server import cuotas_ext as CX
    alt = {"data": [{"event_id": 3, "home_team": "Boston Celtics", "away_team": "New York Knicks", "commence_time": "2026-12-21T00:30:00Z",
                     "bookmaker": "draftkings", "moneyline": {"home": -150, "away": 130}, "spread": None, "total": None}]}
    rows = CX.parse_betstack(alt)[0][1]
    assert dict(book="draftkings", market="ml", side="home", line=None, price=round(1 + 100 / 150, 4)) in rows
    assert CX._shape({"data": [{"a": 1, "b": "x"}]}) == {"data": [{"a": "int", "b": "str"}, "n=1"]}
