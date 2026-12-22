"""Props NFL en medición: registro congelado, calificación con gamelog real y validación."""
import asyncio, time
from server import propmed as PMED


def _item(now, p_model=0.6, p_pin=0.5, line=250.5):
    return dict(league="nfl", eid="G1", start_ts=now + 3600, home="H", away="A",
                rows=[dict(aid="7", player="QB Uno", team="H", key="pass_yds", label="Yardas de pase", line=line, p_model=p_model, mu=262.0,
                           p_pin=p_pin, over_price=-110, under_price=-110),
                      dict(aid="8", player="WR Dos", team="A", key="rec", label="Recepciones", line=4.5, p_model=None, mu=None, p_pin=0.5,
                           over_price=-110, under_price=-110)])


def test_registro_congelado_cierre_y_sin_modelo_no_se_guarda(db):
    from server import history
    now = int(time.time())
    PMED._record(_item(now), now)
    PMED._record(_item(now, p_model=0.9, p_pin=0.45), now + 60)
    with history._lock:
        rows = history._open().execute("SELECT aid, p_model, p_pin, close_p FROM pm_preds").fetchall()
    assert rows == [("7", 0.6, 0.5, 0.45)]


def test_califica_con_gamelog_y_anula_si_no_jugo(db, monkeypatch):
    from server import history, props as P
    now = int(time.time())
    PMED._record(_item(now), now)
    it = _item(now); it["eid"] = "G2"; PMED._record(it, now)
    with history._lock:
        c = history._open(); c.execute("UPDATE pm_preds SET start_ts=? WHERE eid='G1'", (now - 6 * 3600,))
        c.execute("UPDATE pm_preds SET start_ts=? WHERE eid='G2'", (now - 3 * 86400,)); c.commit()
    async def gl(league, aid, need=20): return [dict(eid="G1", s={"passingYards": "301"})]
    monkeypatch.setattr(P, "gamelog", gl)
    assert asyncio.run(PMED.grade(now)) == 1
    with history._lock:
        st = dict(history._open().execute("SELECT eid, status||':'||coalesce(result,'') FROM pm_preds").fetchall())
    assert st == {"G1": "CALIFICADO:over", "G2": "ANULADO:"}
    v = PMED.validation()
    assert v["n"] == 1 and v["estado"] == "en medición" and abs(v["brier_modelo"] - 0.16) < 1e-9 and abs(v["brier_pinnacle"] - 0.25) < 1e-9


def test_cuota_justa():
    assert PMED.fair_am(0.5) == 100 and PMED.fair_am(0.6) == -150 and PMED.fair_am(None) is None


def test_futbol_faltas_desde_el_gamelog():
    from server import props as P
    s = {"foulsCommitted": "2", "foulsSuffered": "3", "totalShots": "4"}
    assert P.stat_value("soccer", "fouls", s) == 2 and P.stat_value("soccer", "fouls_won", s) == 3
    assert P.stat_value("soccer", "fouls", {}) is None                 # sin dato real -> None (no se inventa)
    assert {"sot", "goals", "fouls", "fouls_won"} <= set(P.SOCCER_REF_EXTRA)


def test_td_oportunidades_usa_parametros_del_laboratorio():
    from server import propmed as PMd
    games = [dict(s=dict(rushingAttempts=15, receivingTargets=3))] * 6
    p_neutral = PMd.td_opportunity(games, 22.5); p_alto = PMd.td_opportunity(games, 30.0)
    assert 0.3 < p_neutral < 0.6 and p_alto > p_neutral          # más puntos esperados del equipo → más probabilidad
    assert PMd.td_opportunity(games, None) is None and PMd.td_opportunity([], 22.5) is None
