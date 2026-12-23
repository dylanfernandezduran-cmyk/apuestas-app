"""fj-bayes-v1 (T107): hiperparámetros congelados, registro antes del partido junto al modelo actual, calificación y evaluación por partido."""
import json, os, sqlite3

from server import evaluacion as EV, experimentos as EX, futbol_datos as FD, futbol_jugadores as FJ, history

WEEK, T0 = 7 * 86400, 1_700_000_000
KICK = T0 + 9 * WEEK


def _db(tmp_path, monkeypatch):
    db = tmp_path / "b.db"; FJ._cache.clear()
    monkeypatch.setattr(history, "_open", lambda: sqlite3.connect(db, check_same_thread=False)); return db


def _jp(eid, ts, side, pid, name, pos, mins, shots, lg="eng.1"):
    t, o = (("Local FC", "1"), ("Visita FC", "2")) if side == "home" else (("Visita FC", "2"), ("Local FC", "1"))
    return (lg, eid, "d", ts, side, t[0], o[0], t[1], o[1], pid, name, pos, 1, mins, shots, 1.0, 0.0, 0.0, 1.0, 1.0, 0.0, 0.0, 0.0, 0.0, 0)


def _hist(c, n=8):
    rows = []
    for i in range(n):
        ts = T0 + i * WEEK
        rows += [_jp(f"e{i}", ts, "home", "10", "Ana", "F", 90.0, 3.0), _jp(f"e{i}", ts, "away", "20", "Bea", "CD-L", 90.0, 0.0),
                 _jp(f"e{i}", ts, "home", "1", "Porta", "G", 90.0, 0.0)]
    c.executemany(f"INSERT INTO fut_jp VALUES({','.join('?' * 25)})", rows); c.commit()


def test_frozen_hyperparameters_match_experiment_27():
    p = os.path.join(os.path.dirname(os.path.dirname(__file__)), "lab", "resultados", "bayes_jugador.json")
    h = json.load(open(p, encoding="utf-8"))["hiperparametros"]
    assert EX.FJB_HYPER == {k: (v["alpha"], v["beta"]) for k, v in h.items()}


def test_posterior_formula_and_minimum_history():
    H = [(90, 3, "F"), (90, 1, "CF-R"), (45, 2, "SUB")]
    b = EX.fjb_predict(H)
    em = FJ.ewm([90, 90, 45], 4)
    assert b["grupo"] == "F" and abs(b["mu"] - (15.42 + 6) / (6.091 + 2.5) * em / 90) < 1e-3
    assert b["p"] == round(FJ.nb_sf(1.5, (15.42 + 6) / (6.091 + 2.5) * em / 90, 21.42), 4)
    assert EX.fjb_predict(H[:2]) is None                                  # < 3 apariciones
    assert EX.fjb_predict([(20, 1, "SUB")] * 5) is None                    # posición desconocida: no se adivina
    assert EX.fjb_predict([(90, 0, "G")] * 5) is None


def test_log_is_frozen_paired_and_does_not_touch_current_model(tmp_path, monkeypatch):
    _db(tmp_path, monkeypatch); c = FD._c(); _hist(c)
    proj = FJ.match("eng.1", "x1", "1", "2", KICK)
    assert EX.log_futbol("eng.1", "x1", KICK, proj, now=KICK - 3600) == 2                 # Ana y Bea; la portera no
    assert EX.log_futbol("eng.1", "x1", KICK, proj, now=KICK - 60) == 0                   # ya congeladas
    assert EX.log_futbol("eng.1", "x2", KICK, proj, now=KICK) == 0                        # ya empezó
    assert EX.log_futbol("eng.fa", "x3", KICK, proj, now=KICK - 60) == 0                  # liga sin historial: no se podría calificar
    r = c.execute("SELECT version, p, mu, p_ref, line, created_at FROM exp_preds WHERE pid='10' ORDER BY version").fetchall()
    assert [x[0] for x in r] == [FJ.VERSION + "~control", "fj-bayes-v1"] and all(x[3] is None and x[4] == 1.5 and x[5] < KICK for x in r)
    ana = next(j for j in proj["equipos"]["home"]["jugadores"] if j["pid"] == "10")
    assert r[0][1] == FJ.prob(ana, "shots", 1.5)["p_over"]                                # control = lo que muestra la app
    assert not c.execute("SELECT 1 FROM sqlite_master WHERE name='fj_preds'").fetchone()   # el registro del modelo actual no se toca


def test_pinnacle_line_and_close(tmp_path, monkeypatch):
    _db(tmp_path, monkeypatch); c = FD._c(); _hist(c)
    proj = FJ.match("eng.1", "x1", "1", "2", KICK)
    pin = lambda p: {"10": dict(line=2.5, p=p, over=-110, under=-110)}
    EX.log_futbol("eng.1", "x1", KICK, proj, pin(0.5), now=KICK - 3600)
    EX.log_futbol("eng.1", "x1", KICK, proj, pin(0.56), now=KICK - 600)
    q = "SELECT line, p_ref, p_close FROM exp_preds WHERE pid='10' AND version='fj-bayes-v1' ORDER BY line"
    assert c.execute(q).fetchall() == [(1.5, None, None), (2.5, 0.5, 0.56)]


def test_grade_from_real_results(tmp_path, monkeypatch):
    _db(tmp_path, monkeypatch); c = FD._c(); _hist(c)
    EX.log_futbol("eng.1", "x1", KICK, FJ.match("eng.1", "x1", "1", "2", KICK), now=KICK - 3600)
    assert EX.grade_futbol(now=KICK + 4 * 3600) == 0                                      # aún no se descarga el partido
    c.execute(f"INSERT INTO fut_jp VALUES({','.join('?' * 25)})", _jp("x1", KICK, "home", "10", "Ana", "F", 80.0, 2.0))
    c.execute(f"INSERT INTO fut_partido(league, eid) VALUES('eng.1','x1')"); c.commit()
    assert EX.grade_futbol(now=KICK + 4 * 3600) == 2
    assert c.execute("SELECT DISTINCT result, y FROM exp_preds WHERE pid='10'").fetchall() == [(2.0, 1)]
    assert c.execute("SELECT DISTINCT y, note FROM exp_preds WHERE pid='20'").fetchall() == [(None, "no jugó")]


def test_evaluation_pairs_with_control_and_clusters_by_match(tmp_path, monkeypatch):
    db = _db(tmp_path, monkeypatch); EX._c(); c = sqlite3.connect(db)
    ctl = FJ.VERSION + "~control"; rows = []
    for e in range(12):
        for j in range(10):
            y = (e + j) % 2
            for v, p, mu in (("fj-bayes-v1", 0.7 if y else 0.3, 2.0 if y else 1.0), (ctl, 0.5, 1.5)):
                rows.append((EX.FJB_MODEL, v, "eng.1", f"e{e}", str(j), "x", "shots", 1.5, p, mu, None, None, None, None, 1, e, 2.0 if y else 1.0, y, 1, None))
    rows.append((EX.FJB_MODEL, "fj-bayes-v1", "eng.1", "zz", "1", "x", "shots", 1.5, .5, 1, None, None, None, None, 9e9, 1, None, None, None, None))
    c.executemany("INSERT INTO exp_preds VALUES(" + ",".join("?" * 20) + ")", rows); c.commit()
    r = EV.run(now=100, write_reviews=False)
    assert list(r["modelos"]) == ["Remates por jugador (Bayes) · fj-bayes-v1"]            # el control no cuenta como otro modelo
    m = r["modelos"]["Remates por jugador (Bayes) · fj-bayes-v1"]
    assert m["n"] == 120 and m["comparaciones"]["Modelo base"]["supera"] is True and m["devianza"]["partidos"] == 12 and m["devianza"]["mejora_pct"] == 100.0
    assert m["veredicto"] == "sin precio de Pinnacle para comparar"
    assert r["pendientes"] == {"Remates por jugador (Bayes) · fj-bayes-v1": dict(n=1, partidos=1, con_pinnacle=0)}


def test_draftkings_price_is_not_labeled_pinnacle(tmp_path, monkeypatch):
    db = _db(tmp_path, monkeypatch); c = sqlite3.connect(db); FJ._log_table(c)
    for i in range(20):
        c.execute("INSERT INTO fj_preds VALUES('eng.1',?,'1','x','shots',1.5,0.5,1,'M2',?,NULL,-110,-110,'DraftKings',1,1,2,1,1)", (str(i), FJ.VERSION))
    c.commit()
    m = EV.run(now=5, write_reviews=False)["modelos"][f"Jugadores de fútbol · {FJ.VERSION}"]
    assert m["comparaciones"]["Pinnacle al predecir"]["n"] == 0 and m["veredicto"] == "sin precio de Pinnacle para comparar"
