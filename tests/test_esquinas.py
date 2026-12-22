"""NRNM Corners & Cards: distribución, precio de Pinnacle, registro congelado, calificación y validación."""
import json, math, time
from server import esquinas as CC


def test_binomial_negativa_media_y_varianza():
    p = CC.nb_pmf(5.0, 1.5, kmax=80)
    m = sum(k * x for k, x in enumerate(p)); v = sum((k - m) ** 2 * x for k, x in enumerate(p))
    assert abs(sum(p) - 1) < 1e-6 and abs(m - 5.0) < 0.01 and abs(v - 7.5) < 0.05
    q = CC.nb_pmf(3.0, 1.0)                                   # phi≈1 -> Poisson
    assert abs(q[0] - math.exp(-3)) < 1e-9


def test_over_con_linea_entera_excluye_push():
    pmf = [0.0] * 20; pmf[9], pmf[10], pmf[11] = 0.3, 0.4, 0.3
    assert CC.p_over(pmf, 10.0) == 0.5                        # 0.3 / (1 − 0.4)
    assert abs(CC.p_over(pmf, 9.5) - 0.7) < 1e-9


def test_pinnacle_hijos_corners_y_bookings_linea_principal():
    ms = [dict(id=1, type="matchup", participants=[dict(name="A", alignment="home"), dict(name="B", alignment="away")]),
          dict(id=2, parentId=1, type="matchup", participants=[dict(name="A (Corners)"), dict(name="B (Corners)")]),
          dict(id=3, parentId=1, type="matchup", participants=[dict(name="A (Bookings)"), dict(name="B (Bookings)")])]
    P = lambda o, u, pts: [dict(designation="over", points=pts, price=o), dict(designation="under", points=pts, price=u)]
    ks = [dict(matchupId=2, type="total", period=0, isAlternate=False, status="open", prices=P(-118, -102, 10.5)),
          dict(matchupId=2, type="total", period=0, isAlternate=True, status="open", prices=P(105, -131, 11.0)),   # alterna: fuera
          dict(matchupId=2, type="total", period=1, isAlternate=False, status="open", prices=P(-109, -118, 5.0)),  # 1er tiempo: fuera
          dict(matchupId=2, type="team_total", side="home", period=0, isAlternate=False, status="open", prices=P(111, -148, 6.5)),
          dict(matchupId=3, type="total", period=0, isAlternate=False, status="open", prices=P(-122, 101, 4.5))]
    out = CC.pin_children(ms, ks)
    assert out[1]["corners"]["total"] == dict(line=10.5, over=-118, under=-102)
    assert out[1]["corners"]["tt_home"]["line"] == 6.5 and out[1]["cards"]["total"]["line"] == 4.5
    assert "tt_away" not in out[1]["corners"]


def _h(n, cf, ca, kf=2, ka=2):
    return [dict(home=i % 2, cf=cf, ca=ca, kf=kf, ka=ka, comp="eng.1") for i in range(n)]


BASE = dict(corners=dict(mean=5.0, home=1.1, away=0.9, phi=1.4), cards=dict(mean=2.0, home=0.95, away=1.05, phi=1.2))


def test_modelo_no_se_fuerza_sin_muestra_y_ordena_fuerzas():
    assert CC.model_game(_h(3, 6, 4), _h(12, 5, 5), BASE) is None
    m = CC.model_game(_h(12, 7, 3), _h(12, 3, 7), BASE)
    assert m["corners"]["mu_home"] > m["corners"]["mu_away"]
    assert abs(sum(m["corners"]["pmf_total"]) - 1) < 1e-3


def test_ligas_distintas_se_detectan():
    assert CC.main_comp(_h(8, 5, 5)) == "eng.1"
    assert CC.main_comp([dict(comp="uefa.champions")]) is None


def _box(hc, ac, hy, ay, hr=0, ar=0, done=True):
    st = lambda c, y, r: [dict(name="wonCorners", displayValue=str(c)), dict(name="yellowCards", displayValue=str(y)), dict(name="redCards", displayValue=str(r))]
    return dict(header=dict(competitions=[dict(status=dict(type=dict(completed=done)), competitors=[dict(id="1", homeAway="home"), dict(id="2", homeAway="away")])]),
                boxscore=dict(teams=[dict(team=dict(id="1"), statistics=st(hc, hy, hr)), dict(team=dict(id="2"), statistics=st(ac, ay, ar))]))


def test_registro_congelado_y_calificacion(db, monkeypatch):
    import asyncio
    now = int(time.time())
    it = dict(league="eng.1", eid="E1", start_ts=now + 3600, home="H", away="A", n_home=12, n_away=12,
              rows=[dict(kind="corners", mkt="total", line=10.5, p_model=0.55, mu=10.9, p_pin=0.5, over_price=-110, under_price=-110),
                    dict(kind="cards", mkt="total", line=3.5, p_model=0.40, mu=3.2, p_pin=0.5, over_price=-110, under_price=-110),
                    dict(kind="corners", mkt="tt_home", line=5.5, p_model=None, mu=None, p_pin=0.5, over_price=-110, under_price=-110)])
    CC._record(it, now)
    it["rows"][0] = dict(it["rows"][0], p_model=0.99, p_pin=0.47)        # 2a vista: no cambia el modelo, sólo el cierre
    CC._record(it, now + 60)
    from server import history
    with history._lock:
        r = history._open().execute("SELECT p_model, p_pin, close_p FROM cc_preds WHERE kind='corners' AND mkt='total'").fetchone()
        n = history._open().execute("SELECT count(*) FROM cc_preds").fetchone()[0]
    assert r == (0.55, 0.5, 0.47) and n == 2                              # la fila sin modelo no se registra
    with history._lock:
        history._open().execute("UPDATE cc_preds SET start_ts=?", (now - 4 * 3600,)); history._open().commit()
    async def fake(comp, eid): return _box(7, 5, 2, 1, ar=1)            # 12 córners; hubo roja
    monkeypatch.setattr(CC, "_summary", fake)
    assert asyncio.run(CC.grade(now)) == 1
    with history._lock:
        st = dict(history._open().execute("SELECT kind, status||':'||coalesce(result,'') FROM cc_preds").fetchall())
    assert st == {"corners": "CALIFICADO:over", "cards": "ANULADO:"}        # con roja, tarjetas no se califican
    v = CC.validation()
    assert v["corners"]["n"] == 1 and v["corners"]["estado"] == "en medición" and v["cards"]["n"] == 0


def test_handicap_de_corners_pinnacle_modelo_y_calificacion():
    from server import esquinas as E
    mm = [dict(id=10, parentId=1, type="matchup", participants=[dict(name="A (Corners)"), dict(name="B (Corners)")])]
    mk = [dict(matchupId=10, period=0, status="open", type="spread", prices=[dict(designation="home", points=-1.5, price=-105), dict(designation="away", points=1.5, price=-115)])]
    ch = E.pin_children(mm, mk)
    assert ch[1]["corners"]["hcp"] == dict(line=-1.5, over=-105, under=-115)
    mdl = {"corners": dict(mu_home=6.0, mu_away=4.0, pmf_home=E.nb_pmf(6.0, 1.3), pmf_away=E.nb_pmf(4.0, 1.3)), "cards": None}
    r = [x for x in E._rows_for({}, ch[1], mdl, False) if x["mkt"] == "hcp"][0]
    assert r["line"] == -1.5 and 0.4 < r["p_model"] < 0.75 and r["mu"] == 2.0
    rf = [x for x in E._rows_for({}, ch[1], mdl, True) if x["mkt"] == "hcp"][0]
    assert rf["line"] == 1.5 and rf["over_price"] == -115          # Pinnacle al revés: línea y precios del local de ESPN
