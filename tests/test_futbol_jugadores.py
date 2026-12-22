"""Fútbol: historial incremental de ESPN, modelos especializados por jugador y mercados derivados de la matriz."""
import math
import sqlite3

from server import futbol_datos as FD, futbol_jugadores as FJ, history


def _summary(eid, hs, as_, players_home, players_away, date="2026-12-01T15:00Z"):
    def roster(side, tid, name, pl):
        return dict(homeAway=side, team=dict(id=tid, displayName=name), roster=[
            dict(athlete=dict(id=pid, displayName=nm), starter=True, position=dict(abbreviation=pos),
                 stats=[dict(name="totalShots", value=sh), dict(name="shotsOnTarget", value=so), dict(name="totalGoals", value=g),
                        dict(name="foulsCommitted", value=fc), dict(name="foulsSuffered", value=fs), dict(name="yellowCards", value=yc)])
            for pid, nm, pos, sh, so, g, fc, fs, yc in pl])
    return dict(header=dict(competitions=[dict(date=date, status=dict(type=dict(completed=True)), competitors=[
        dict(homeAway="home", score=str(hs), team=dict(id="1", displayName="Local FC")),
        dict(homeAway="away", score=str(as_), team=dict(id="2", displayName="Visita FC"))])]),
        keyEvents=[dict(type=dict(type="goal"), scoringPlay=True, period=dict(number=1), team=dict(displayName="Local FC"))],
        commentary=[dict(play=dict(type=dict(type="corner-awarded"), period=dict(number=2), team=dict(displayName="Visita FC")))],
        rosters=[roster("home", "1", "Local FC", players_home), roster("away", "2", "Visita FC", players_away)])


def _db(tmp_path, monkeypatch):
    db = tmp_path / "f.db"
    monkeypatch.setattr(history, "_open", lambda: sqlite3.connect(db, check_same_thread=False))
    FJ._cache.clear()
    return db


def test_parse_summary():
    j = _summary("9", 2, 1, [("10", "Ana", "F", 4, 2, 1, 1, 2, 0)], [("20", "Bea", "D", 1, 0, 0, 3, 0, 1)])
    m, P = FD.parse("eng.1", "9", "2026-12-01", j)
    assert (m["hg"], m["ag"], m["hg1"], m["ag1"], m["ac2"]) == (2, 1, 1, 0, 1)
    a = next(p for p in P if p["pid"] == "10")
    assert (a["shots"], a["sot"], a["mins"], a["team_id"], a["opp_id"]) == (4.0, 2.0, 90.0, "1", "2")


def test_ingest_incremental_with_stub(tmp_path, monkeypatch):
    db = _db(tmp_path, monkeypatch)
    from datetime import date

    def getter(url):
        if "scoreboard" in url:
            return dict(events=[dict(id="9", status=dict(type=dict(completed=True)))]) if "eng.1" in url and "20261201" in url else dict(events=[])
        return _summary("9", 1, 0, [("10", "Ana", "F", 3, 1, 1, 0, 1, 0)], [("20", "Bea", "D", 0, 0, 0, 2, 0, 0)])
    r = FD.ingest(getter=getter, today=date(2026, 12, 3), days_back=3, leagues=("eng.1",), workers=2)
    assert r["nuevos"] == 1
    r2 = FD.ingest(getter=getter, today=date(2026, 12, 3), days_back=3, leagues=("eng.1",), workers=2)
    assert r2["nuevos"] == 0
    assert sqlite3.connect(db).execute("SELECT COUNT(*) FROM fut_jp").fetchone()[0] == 2


def _hist(db, n=8):
    c = FD._c()
    rows = []
    for i in range(n):
        ts = 1_700_000_000 + i * 7 * 86400
        rows.append(("eng.1", f"e{i}", "d", ts, "home", "Local FC", "Visita FC", "1", "2", "10", "Ana", "F", 1, 90.0,
                     3.0, 1.0, (1.0 if i % 3 == 0 else 0.0), 0.0, 1.0, 2.0, (1.0 if i == 2 else 0.0), 0.0, 0.0, 0.0, 0))
        rows.append(("eng.1", f"e{i}", "d", ts, "away", "Visita FC", "Local FC", "2", "1", "20", "Bea", "D", 1, 90.0,
                     0.5, 0.0, 0.0, 0.0, 2.0, 1.0, 0.0, 0.0, 0.0, 0.0, 0))
    c.executemany(f"INSERT INTO fut_jp VALUES({','.join('?' * 25)})", rows); c.commit()


def test_project_player_and_probs(tmp_path, monkeypatch):
    db = _db(tmp_path, monkeypatch); _hist(db)
    before = 1_700_000_000 + 9 * 7 * 86400
    pr = FJ.project_player("10", "2", True, before)
    assert pr and pr["posicion"] == "DEL" and pr["apariciones"] == 8
    # tasa 3 por partido × (lo que concede el rival 3 vs promedio 1.75)^0.5 ≈ 3.93
    assert 3.8 < pr["stats"]["shots"]["mu"] < 4.1
    assert pr["stats"]["shots"]["validado"] is True and "saves" not in pr["stats"]
    assert 0 < pr["p_gol"]["p"] < 1 and pr["p_asistencia"]["validado"] is False and pr["p_gol_o_asistencia"]["validado"] is False
    p = FJ.prob(pr, "shots", 2.5)
    assert abs(p["p_over"] - FJ.nb_sf(2.5, pr["stats"]["shots"]["mu"], pr["stats"]["shots"]["r"])) < 1e-4
    assert FJ.project_player("10", "2", True, 1_700_000_000 + 1) is None      # < 3 apariciones previas: sin modelo
    # alineación confirmada: minutos de su papel
    assert FJ.project_player("10", "2", True, before, starter=True)["alineacion"] is True


def test_nb_sf_matches_poisson_for_large_r():
    lam = 1.7
    pois = 1 - sum(math.exp(-lam) * lam ** k / math.factorial(k) for k in range(2))
    assert abs(FJ.nb_sf(1.5, lam, None) - pois) < 1e-12
    assert abs(FJ.nb_sf(1.5, lam, 1e7) - pois) < 1e-3


def test_log_only_before_kickoff_and_grade(tmp_path, monkeypatch):
    db = _db(tmp_path, monkeypatch); _hist(db)
    pr = dict(p_over=0.6, mu=2.8, modelo="M2")
    assert FJ.log("eng.1", "e7", 1_700_000_000 + 7 * 7 * 86400, "10", "Ana", "shots", 2.5, pr, now=1_700_000_000 + 7 * 7 * 86400 - 60)
    assert not FJ.log("eng.1", "e7", 1_700_000_000, "10", "Ana", "shots", 3.5, pr, now=1_700_000_000 + 10)   # ya empezó
    assert FJ.grade() == 1
    r = sqlite3.connect(db).execute("SELECT result, y FROM fj_preds").fetchone()
    assert r == (3.0, 1)
    v = FJ.validation()
    assert v["shots"]["n"] == 1 and v["shots"]["estado"] == "en simulación"


def test_derived_soccer_markets_sum_to_100(tmp_path, monkeypatch):
    _db(tmp_path, monkeypatch)
    from server import montecarlo as MC
    d = dict(kind="team", game=dict(league="eng.1", id="1"),
             market=dict(books=[dict(id="pin", nv=dict(ml=dict(home=0.48, draw=0.27, away=0.25)))]))
    s = MC.soccer(d)
    for h in s["handicap_europeo"]:
        assert abs(h["local"] + h["empate"] + h["visitante"] - 100) < 0.3
    m = s["mitades"]
    assert m["reparto_1er_tiempo"] == 0.45 and m["partidos_medidos"] == 0
    assert m["segundo_tiempo"]["total"]["más 0.5"] > m["primer_tiempo"]["total"]["más 0.5"]
    assert 0 < s["porteria_cero"]["local"] < 100
    assert any(k[0] == "cs_home" for k in s["congelar"])
