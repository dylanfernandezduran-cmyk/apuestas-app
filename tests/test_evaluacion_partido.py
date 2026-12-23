"""fj-bayes-v1 se evalúa por partido (no por línea) y el precio de DraftKings no se presenta como Pinnacle."""
import sqlite3

from server import evaluacion as EV, experimentos as EX, futbol_jugadores as FJ, history

COLS = "model,version,league,eid,pid,name,key,line,p,mu,start_ts,created_at,result,y,graded_at,p_base"


def _db(tmp_path, monkeypatch):
    db = tmp_path / "e.db"; monkeypatch.setattr(history, "_open", lambda: sqlite3.connect(db, check_same_thread=False)); return db


def _rows(partidos, jugadores=10):
    """3 líneas por jugador; el modelo acierta más que la base."""
    out = []
    for e in range(partidos):
        for j in range(jugadores):
            for ln in EX.FJB_LINES:
                y = (e + j) % 2
                out.append((EX.FJB_MODEL, EX.FJB_VERSION, "eng.1", f"e{e}", str(j), "x", "shots", ln, 0.7 if y else 0.3, 1.0, 1, e, 3.0 * y, y, 1, 0.5))
    return out


def _run(db, rows):
    EX._c(); c = sqlite3.connect(db); c.executemany(f"INSERT INTO exp_preds({COLS}) VALUES({','.join('?' * 16)})", rows); c.commit()
    return EV.run(now=100)


def test_reviews_count_players_not_lines(tmp_path, monkeypatch):
    r = _run(_db(tmp_path, monkeypatch), _rows(6)); m = r["modelos"][f"{EX.FJB_MODEL} · {EX.FJB_VERSION}"]
    assert (m["n"], m["jugadores"], m["partidos"]) == (180, 60, 6)
    assert r["nuevas"] == [] and m["siguiente_revision"] == 150                    # 180 filas, pero sólo 60 jugadores: aún no toca revisión
    assert m["comparaciones"]["Modelo base"]["supera"] is True and m["veredicto"] == "sin precio de Pinnacle para comparar"


def test_review_fires_at_150_players(tmp_path, monkeypatch):
    r = _run(_db(tmp_path, monkeypatch), _rows(15))
    assert [x["umbral"] for x in r["nuevas"]] == [150]


def test_few_matches_give_no_interval(tmp_path, monkeypatch):
    m = _run(_db(tmp_path, monkeypatch), _rows(2))["modelos"][f"{EX.FJB_MODEL} · {EX.FJB_VERSION}"]
    assert m["comparaciones"]["Modelo base"] == dict(n=60, nota="sólo 2 partidos: faltan para un intervalo")


def test_interval_by_match_is_wider_when_matches_move_together():
    d = [(-1 if e % 2 else 0.8) for e in range(10) for _ in range(30)]; g = [e for e in range(10) for _ in range(30)]
    b = EV._por_grupo(d, g)
    assert len(b) == 10 and abs(sum(b) / 10 - sum(d) / 300) < 1e-12               # misma media
    a1, a2 = EV._boot(d); b1, b2 = EV._boot(b); assert (b2 - b1) > 3 * (a2 - a1)


def test_pending_and_leagues_without_history(tmp_path, monkeypatch):
    db = _db(tmp_path, monkeypatch); rows = _rows(1, 2)
    EX._c(); c = sqlite3.connect(db)
    c.executemany(f"INSERT INTO exp_preds({COLS}) VALUES({','.join('?' * 16)})", [(*r[:12], None, None, None, .5) for r in rows]); c.commit()
    r = EV.run(now=5, write_reviews=False)
    assert r["modelos"] == {} and r["pendientes"] == {f"{EX.FJB_MODEL} · {EX.FJB_VERSION}": dict(n=6, partidos=1, con_pinnacle=0)}
    fj = dict(equipos=dict(home=dict(jugadores=[dict(pid="1", name="x")])))
    assert EX.log_fj_bayes("eng.fa", "9", 2_000_000_000, fj, now=1) == 0 and EX.log_fj_bayes_line("eng.fa", "9", 2_000_000_000, "1", "x", 1.5, now=1) == 0


def test_draftkings_price_is_not_pinnacle(tmp_path, monkeypatch):
    db = _db(tmp_path, monkeypatch); c = sqlite3.connect(db); FJ._log_table(c)
    for i in range(40):
        c.execute("INSERT INTO fj_preds VALUES('eng.1',?,'1','x','shots',1.5,0.5,1,'M2',?,NULL,-110,-110,?,1,1,2,1,1)", (str(i), FJ.VERSION, "DraftKings" if i < 20 else "Pinnacle"))
    c.commit()
    m = EV.run(now=5, write_reviews=False)["modelos"][f"Jugadores de fútbol · {FJ.VERSION}"]
    assert m["n"] == 40 and m["comparaciones"]["Pinnacle al predecir"]["n"] == 20
