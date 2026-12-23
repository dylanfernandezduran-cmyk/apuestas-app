"""Fase 14: nflverse en la base, versiones experimentales NFL independientes, evaluación automática con revisiones."""
import gzip, io, json, sqlite3

from server import evaluacion as EV, experimentos as EX, history, nflverse as NV

STATS = """player_id,player_name,player_display_name,position,season,week,season_type,game_id,team,opponent_team,carries,targets,receptions,receiving_yards,rushing_yards,def_tackles_solo,def_tackle_assists,rushing_tds,receiving_tds
P1,A.Uno,Ana Uno,RB,2026,{w},REG,G{w},KC,NE,{car},2,2,15,60,0,0,0,0
P2,B.Dos,Beto Dos,LB,2026,{w},REG,G{w},NE,KC,0,0,0,0,0,{tk},2,0,0
"""


def _pbp(weeks):
    rows = ["game_id,yards_gained,complete_pass,receiver_player_id,passer_player_id,rush_attempt,rusher_player_id"]
    for w in weeks:
        rows += [f"G{w},{y},0,NA,NA,1,P1" for y in (3, 8, 25, 2)] + [f"G{w},30,1,P1,P9,0,NA"]
    b = io.BytesIO(); g = gzip.GzipFile(fileobj=b, mode="w"); g.write("\n".join(rows).encode()); g.close(); return b.getvalue()


def _db(tmp_path, monkeypatch):
    db = tmp_path / "n.db"; monkeypatch.setattr(history, "_open", lambda: sqlite3.connect(db)); EX._NAMES.clear(); return db


def test_nflverse_parse_and_load(tmp_path, monkeypatch):
    _db(tmp_path, monkeypatch)
    hdr, *_ = STATS.split("\n", 1)
    csv_ = hdr + "\n" + "".join(STATS.split("\n", 1)[1].format(w=w, car=10 + w, tk=5 + w) for w in range(1, 6))
    got = {"s": 0}
    def getter(url):
        got["s"] += 1
        return csv_.encode() if "stats_player" in url else _pbp(range(1, 6))
    r = NV.load(now=1_797_000_000, getter=getter)
    assert r["ok"] and r["filas"] == 10 and r["con_jugadas"]
    assert NV.load(now=1_797_000_100, getter=getter)["omitido"]           # una vez al día
    c = history._open()
    row = c.execute("SELECT carries, long_rush, long_rec, tackles FROM nfl_jp WHERE player_id='P1' AND week=3").fetchone()
    assert row == (13.0, 25.0, 30.0, 0.0)
    assert c.execute("SELECT tackles FROM nfl_jp WHERE player_id='P2' AND week=2").fetchone()[0] == 9.0


def test_experimental_predictions_and_independent_log(tmp_path, monkeypatch):
    test_nflverse_parse_and_load(tmp_path, monkeypatch)
    c = history._open(); EX._c()
    a = EX.predict(c, "rush_att", "Ana Uno", 12.5); t = EX.predict(c, "tackles", "Beto Dos", 9.5); l = EX.predict(c, "long_rush", "Ana Uno", 14.5)
    assert a["version"] == "nfl-acarreos-v2" and 10 < a["mu"] < 16 and 0 < a["p"] < 1
    assert t["version"] == "nfl-tackles-v1" and 0 < t["p"] < 1
    assert l["version"] == "nfl-car-larga-v1" and 0.5 < l["p"] < 1            # 1 de cada 4 carreras pasa 14.5 y tiene 4 por partido
    item = dict(league="nfl", eid="9", start_ts=2_000_000_000)
    rows = [dict(key="rush_att", line=12.5, player="Ana Uno", aid="77", p_pin=0.5, over_price=-110, under_price=-110)]
    assert EX.log_nfl(item, rows, now=1_999_999_000) == 1
    assert EX.log_nfl(dict(item, start_ts=10), rows, now=20) == 0             # ya empezó: no se registra
    assert c.execute("SELECT version, p_ref FROM exp_preds").fetchone() == ("nfl-acarreos-v2", 0.5)


def test_evaluation_reviews_once_per_threshold(tmp_path, monkeypatch):
    db = _db(tmp_path, monkeypatch); EX._c()
    c = sqlite3.connect(db)
    rows = [("Prueba", "v1", "nfl", str(i), "1", "x", "rush_att", 10.5, 0.6 if i % 2 else 0.4, 1, 0.5, -110, -110, 0.5, 1, i, 1, i % 2, 1, None) for i in range(160)]
    cols = "model,version,league,eid,pid,name,key,line,p,mu,p_ref,price_over,price_under,p_close,start_ts,created_at,result,y,graded_at,note"
    c.executemany(f"INSERT INTO exp_preds({cols}) VALUES(" + ",".join("?" * 20) + ")", rows); c.commit()
    monkeypatch.setenv("ALMACEN_REVISIONES", str(tmp_path / "rev.json"))
    r = EV.run(now=100)
    m = r["modelos"]["Prueba · v1"]
    assert m["n"] == 160 and m["comparaciones"]["Pinnacle al predecir"]["supera"] is True
    assert m["comparaciones"]["Consenso de casas"]["nota"].startswith("no se guarda")
    assert [x["umbral"] for x in r["nuevas"]] == [150] and json.load(open(tmp_path / "rev.json"))[0]["umbral"] == 150
    assert EV.run(now=200)["nuevas"] == []                                     # no se repite


def test_nba_minutes_history_only_changes_and_before_start(tmp_path, monkeypatch):
    _db(tmp_path, monkeypatch)
    from server import minutos as MN
    p = [dict(name="Ana", proj=32, lo=28, hi=36)]
    assert MN.track("nba", "1", "Jazz", 2000, p, now=1000)
    assert not MN.track("nba", "1", "Jazz", 2000, p, now=1100)                 # igual: no se repite
    assert MN.track("nba", "1", "Jazz", 2000, [dict(p[0], proj=20)], now=1200)
    assert not MN.track("nba", "1", "Jazz", 2000, p, now=2500)                 # ya empezó
    assert MN.last_before_start("nba", "1", "Jazz")[0]["proj"] == 20


def test_fj_bayes_v1_registro_antes_del_partido_y_calificacion(tmp_path, monkeypatch):
    """T107: fj-bayes-v1 (exp. 27) se registra aparte, antes del inicio, con el modelo actual como base, y se califica con fut_jp."""
    from server import futbol_datos as FD
    db = _db(tmp_path, monkeypatch); FD._c()
    c = sqlite3.connect(db)
    J = [("eng.1", f"e{i}", "", 1000 + i, "home", "A", "B", "1", "2", "9", "Ana", "CF-L", 1, 90, 3, 1, 0, 0, 1, 1, 0, 0, 0, 0, 0) for i in range(5)]
    c.executemany("INSERT INTO fut_jp VALUES(" + ",".join("?" * 25) + ")", J); c.commit()
    pr = EX.fj_bayes_predict(sqlite3.connect(db), "9", 2000)
    a, b = EX.FJB_HYPER["F"]
    assert pr["pos"] == "F" and abs(pr["mu"] - (a + 15) / (b + 5) * 1.0) < 1e-3 and pr["r"] == a + 15
    assert EX.fj_bayes_predict(sqlite3.connect(db), "9", 1002) is None            # < 3 apariciones previas
    m = dict(equipos=dict(home=dict(jugadores=[dict(pid="9", name="Ana", alineacion=None, stats=dict(shots=dict(mu=2.5, r=None)))]), away=dict(jugadores=[])))
    assert EX.log_fj_bayes("eng.1", "nuevo", 5000, m, now=4000) == 3
    assert EX.log_fj_bayes("eng.1", "nuevo", 5000, m, now=4500) == 0               # una sola vez
    assert EX.log_fj_bayes("eng.1", "otro", 5000, m, now=5001) == 0                # nunca después del inicio
    c.execute("INSERT INTO fut_jp VALUES(" + ",".join("?" * 25) + ")", ("eng.1", "nuevo", "", 5000, "home", "A", "B", "1", "2", "9", "Ana", "CF-L", 1, 90, 2, 1, 0, 0, 1, 1, 0, 0, 0, 0, 0))
    c.execute("INSERT INTO fut_partido(league, eid) VALUES('eng.1','nuevo')"); c.commit()
    assert EX.grade_fj_bayes(now=5000 + 4 * 3600) == 3
    got = dict(sqlite3.connect(db).execute("SELECT line, y FROM exp_preds WHERE version='fj-bayes-v1'").fetchall())
    assert got == {0.5: 1, 1.5: 1, 2.5: 0}
    base = sqlite3.connect(db).execute("SELECT p_base FROM exp_preds WHERE line=0.5").fetchone()[0]
    assert abs(base - (1 - __import__("math").exp(-2.5))) < 1e-3
    rows = EV.fuentes(sqlite3.connect(db))["Remates jugador fútbol (Bayes) · fj-bayes-v1"]
    assert len(rows) == 3 and all(r["base"] is not None and r["pin"] is None for r in rows)
