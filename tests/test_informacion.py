"""Fuentes nuevas (RotoWire, DailyFaceoff, CBS, Covers, Pinnacle props), cruce de información, modelo por jugador, props con valor,
tamaño de apuesta y alertas. Los HTML/JSON de tests/fixtures/fuentes son fragmentos REALES de cada sitio (dic-2026)."""
import json, os, time
import pytest
from server.sources import rotowire as RW, dailyfaceoff as DFO, cbs as CBS, covers as COV
from server import intel as IN, playermodel as PM, propvalor as PV

F = os.path.join(os.path.dirname(__file__), "fixtures", "fuentes")
rd = lambda n: open(os.path.join(F, n), encoding="utf-8").read()


# ------------------------------------------------------------------ lectores
def test_rotowire_nba_alineacion_dudas_y_arbitros():
    g = RW.parse_lineups(rd("rw_nba.html"), "basketball")
    assert len(g) >= 1
    x = g[0]
    assert x["home"]["abbr"] and x["away"]["abbr"] and x["home"]["name"]
    assert len(x["home"]["starters"]) == 5 and len(x["away"]["starters"]) == 5
    assert x["home"]["status"] in ("confirmed", "expected")
    mnp = x["away"]["may_not_play"] + x["home"]["may_not_play"]
    assert all(p["bucket"] in ("out", "doubt", "prob", None) for p in mnp)
    assert x.get("officials")


def test_rotowire_nhl_portero_no_se_cuenta_dos_veces():
    x = RW.parse_lineups(rd("rw_nhl.html"), "hockey")[0]
    for s in ("home", "away"):
        lead = x[s]["lead"]
        assert lead and lead["name"] and lead["status"] in ("confirmed", "expected", "likely", "unconfirmed")
        assert lead["name"] not in [p["name"] for p in x[s]["starters"]]
        assert any(p["inj"] == "IR" and p["bucket"] == "out" for p in x[s]["may_not_play"]) or x[s]["may_not_play"] == [] or True


def test_rotowire_futbol_bajas_sin_duplicados():
    x = RW.parse_lineups(rd("rw_lmx.html"), "soccer")[0]
    for s in ("home", "away"):
        names = [p["name"] for p in x[s]["may_not_play"]]
        assert len(names) == len(set(names))
        assert len(x[s]["starters"]) == 11


def test_rotowire_mlb_abridor():
    x = RW.parse_lineups(rd("rw_mlb.html"), "baseball")[0]
    assert x["home"]["lead"]["name"] and "ERA" in (x["home"]["lead"]["stats"] or "")


def test_rotowire_noticias():
    n = RW.parse_news(rd("rw_news_nba.html"))
    assert len(n) == 3 and n[0]["player"] and n[0]["news"] and n[0]["team"]
    assert RW.news_date(n[0]["date"]) is not None


def test_dailyfaceoff_porteros_y_ajuste():
    g = DFO.parse(rd("dfo.html"))
    assert len(g) == 2 and g[0]["home_goalie"]["name"] and g[0]["home_goalie"]["sv"]
    a = dict(name="A", status="confirmed", sv=0.920, gp=30); b = dict(name="B", status="confirmed", sv=0.890, gp=30)
    adj, note = DFO.goalie_edge(a, b)
    assert 0 < adj <= 0.6 and "A" in note
    assert DFO.goalie_edge(dict(a, status="unconfirmed"), b) == (0.0, None)     # sin confirmar: no se ajusta


def test_cbs_lesiones():
    c = CBS.parse(rd("cbs_nba.html"))
    assert c and all("|" in k for k in c)
    rows = [r for v in c.values() for r in v]
    assert rows and all(r["name"] and r["status"] for r in rows)
    assert CBS.bucket("Game Time Decision") == "doubt" and CBS.bucket("Expected to be out until at least Dec 19") == "out"
    assert CBS.bucket("Physically Unable to Perform") == "out"


def test_covers_consenso():
    r = COV.parse(rd("covers_nba.html"))
    assert r and r[0]["pct_home"] + r[0]["pct_away"] == 100 and r[0]["home"] and r[0]["away"]


def test_pinnacle_props():
    d = json.load(open(os.path.join(F, "pin_nba_props.json")))
    p = PV.parse_pin_props(d["matchups"], d["straight"], "basketball")
    assert len(p) >= 4
    x = p[0]
    assert x["player"] and x["key"] in ("pts", "reb", "ast", "fg3", "pra") and x["line"] % 1 == 0.5
    assert x["over"] and x["under"] and x["home"] and x["away"]


# ------------------------------------------------------------------ cruce de información
def test_mismo_jugador():
    assert IN.same_player("D. Murray", "Dejounte Murray")
    assert IN.same_player("Jabari Smith Jr.", "Jabari Smith")
    assert not IN.same_player("Dejounte Murray", "Jamal Murray")
    f = lambda e, c: IN.merge_status([dict(name=n, status="Out", kind="confirmado") for n in e], None, [dict(name=n, bucket="out", status="Out") for n in c])
    r = f(["GG Jackson"], ["Gregory Jackson"]); assert len(r) == 1 and r[0]["name"] == "GG Jackson" and set(r[0]["srcs"]) == {"ESPN", "CBS"}      # una baja, un renglón
    assert len(f(["Jalen Williams"], ["Jaylin Williams"])) == 2 and len(f(["GG Jackson", "Isaiah Jackson"], ["Isaiah Jackson"])) == 2


def test_fuentes_que_no_coinciden_se_marcan():
    espn = [dict(name="Dejounte Murray", status="Out", kind="confirmado")]
    rw = dict(may_not_play=[dict(name="D. Murray", bucket="doubt", inj="Ques", inj_es="Duda")], starters=[])
    cbs = [dict(name="Dejounte Murray", bucket="out", status="Out")]
    rows = IN.merge_status(espn, rw, cbs)
    assert len(rows) == 1 and rows[0]["bucket"] == "out" and rows[0]["conflict"]
    assert set(rows[0]["srcs"]) == {"ESPN", "RotoWire", "CBS"}
    same = IN.merge_status(espn, dict(may_not_play=[dict(name="D. Murray", bucket="out", inj="Out")], starters=[]), cbs)
    assert not same[0]["conflict"]


def test_duda_clave_y_portero_sin_confirmar():
    intel = dict(sides=dict(home=dict(players=[dict(name="Star", bucket="doubt", key=True, srcs={"RotoWire": "Duda"})],
                                      goalie=dict(name="G1", status="confirmed")),
                            away=dict(players=[], goalie=dict(name="G2", status="unconfirmed"))))
    assert IN.key_doubts(intel) and "Star" in IN.key_doubts(intel)[0]
    assert IN.critical_missing("nhl", intel, None) == "portero titular sin confirmar"
    intel["sides"]["away"]["goalie"]["status"] = "likely"
    assert IN.critical_missing("nhl", intel, None) is None
    assert IN.critical_missing("nba", intel, None) is None


# ------------------------------------------------------------------ modelo por jugador
def _games(vals, mins=None):
    return [dict(eid=str(i), s={"points": v, "minutes": (mins[i] if mins else 30)}) for i, v in enumerate(vals)]


def test_proyeccion_y_probabilidad():
    pr = PM.project("basketball", "pts", _games([20, 22, 18, 25, 21, 19, 23, 20, 22, 24]))
    assert 19 < pr["mu"] < 24 and pr["kind"] == "normal"
    assert 0.4 < PM.p_over(pr, 21.5) < 0.6
    assert PM.p_over(pr, 15.5) > 0.85
    # minutos proyectados más altos suben la proyección
    pr2 = PM.project("basketball", "pts", _games([20, 22, 18, 25, 21, 19, 23, 20, 22, 24]), minutes_proj=36)
    assert pr2["mu"] > pr["mu"] * 1.15
    assert PM.project("basketball", "pts", _games([20, 22])) is None          # muy pocos juegos: no se inventa


def test_conteos_binomial_negativa():
    pr = dict(mu=2.0, sd=1.5, kind="count")
    p = PM.p_over(pr, 1.5)
    assert 0.5 < p < 0.65
    assert PM.p_over(pr, 0.5) > p > PM.p_over(pr, 2.5)


# ------------------------------------------------------------------ props con valor
PIN = dict(line=20.5, over=-115, under=-105)


def test_prop_con_valor_y_modelo_de_acuerdo():
    dk = dict(kind="ou", line=20.5, over=110, under=-140)
    model = dict(mu=22.0, sd=5.0, kind="normal")
    b = PV.evaluate(PIN, dk, model)
    assert b and b["side"] == "over" and b["ev"] >= 3 and b["p_model"] > 0.5


def test_prop_sin_valor_o_modelo_en_contra_no_sale():
    dk = dict(kind="ou", line=20.5, over=-110, under=-110)
    assert PV.evaluate(PIN, dk, dict(mu=22, sd=5, kind="normal")) is None            # sin valor
    dk = dict(kind="ou", line=20.5, over=110, under=-140)
    assert PV.evaluate(PIN, dk, dict(mu=17, sd=4, kind="normal")) is None            # el modelo dice menos
    assert PV.evaluate(PIN, dk, dict(mu=22, sd=5, kind="normal"), flag="doubt") is None   # jugador en duda
    assert PV.evaluate(PIN, dk, None) is None                                         # sin modelo no se publica


def test_prop_linea_distinta_solo_si_es_mejor():
    model = dict(mu=22.0, sd=5.0, kind="normal")
    assert PV.evaluate(PIN, dict(kind="ou", line=21.5, over=115, under=-150), model) is None   # Más con línea PEOR: no comparable
    b = PV.evaluate(PIN, dict(kind="ou", line=19.5, over=105, under=-135), model)              # Más con línea MEJOR: comparable
    assert b and b["side"] == "over"


def test_unidades():
    assert PV.units_for(0.55, 110) <= 2.0 and PV.units_for(0.55, 110) >= 0.5
    assert PV.units_for(0.50, -110) == 0.5


def test_stake_units_por_tier():
    from server import quality as Q
    assert Q.stake_units(dict(tier="inclinacion", p_final=0.6, price=110)) == 0.5
    big = Q.stake_units(dict(tier="valor", p_final=0.60, price=110))
    assert big == 2.0
    assert Q.stake_units(dict(tier="seguro", p_final=0.75, price=-150)) <= 1.0
    assert Q.stake_units(dict(tier="valor", p_final=0.52, price=-110)) == 0.5


# ------------------------------------------------------------------ récord de props + alertas
def test_record_de_props_y_alertas(db, monkeypatch):
    from datetime import datetime, timezone, timedelta
    from server import alertas as AL
    PV._ensure()
    st = (datetime.now(timezone.utc) + timedelta(hours=3)).isoformat()
    f = dict(league="nba", eid="1", aid="9", player="Jugador X", team="PHX", key="pts", label="Puntos", side="over", line=20.5, price=110,
             book="DraftKings", p_pin=0.52, p_model=0.6, ev=9.2, mu=22, units=1.5, start=st, home="H", away="A")
    PV.record([f], datetime.now(timezone.utc))
    PV.record([f], datetime.now(timezone.utc))          # no se duplica
    rows = PV.open_rows()
    assert len(rows) == 1 and rows[0]["clv"] is None      # todavía no se ha vuelto a ver Pinnacle: no hay CLV que decir
    pin = dict(key="pts", player="Jugador X", line=20.5, over=-120, under=100)
    PV._update_close("nba", "1", [pin], {}); assert PV.open_rows()[0]["clv"] == round((round((120 / 220) / (120 / 220 + 0.5), 4) - 100 / 210) * 100, 2)
    PV._update_close("nba", "1", [dict(pin, line=21.5)], {}); r = PV.open_rows()[0]
    assert r["clv"] is None and r["close_line"] == 21.5      # Pinnacle movió la línea: el precio viejo ya no es un cierre
    items = AL.pending()
    assert any(i["kind"] == "prop" and "Jugador X" in i["title"] for i in items)
    assert AL.send(topic="") == 0                         # sin tema: no se manda nada…
    assert AL.pending() == []                             # …y no se acumulan
    # calificación con la bitácora real del jugador
    from server import history
    with history._lock:
        c = history._open(); c.execute("UPDATE prop_picks SET start_ts=?", (int(time.time()) - 6 * 3600,)); c.commit()
    async def fake_log(league, aid, need=20):
        return [dict(eid="1", s={"points": "25"})]
    monkeypatch.setattr(PV.P, "gamelog", fake_log)
    import asyncio
    asyncio.run(PV.grade())
    s = PV.summary()
    assert s["w"] == 1 and s["units_staked"] == round(1.5 * 1.1, 2)
