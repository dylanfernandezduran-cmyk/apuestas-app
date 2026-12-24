"""Contrato de una recomendación (server/contrato.py) y revisión de picks abiertos (server/revision.py). Caso base: Houston Texans −6.5
del 19-dic-2026, publicado «con valor» sin Pinnacle para comparar, cuando su EV real era −4.3 %."""
import asyncio, json, os, time

import pytest

from server import confianza as CF, contrato as CT, grading as G, history, market as MK, mercados as ME, model as M, precios as PR, quality as Q, record as R, reporte as RP, revision as RV
from server.odds import am_to_dec, am_to_prob

DEPORTES = [("nfl", "football", "Spread", "home", -6.5), ("nba", "basketball", "Spread", "away", 4.5), ("nhl", "hockey", "ML", "home", None), ("mlb", "baseball", "Total", "over", 8.5),
            ("futbol", "soccer", "ML", "away", None), ("tenis", "tennis", "ML", "home", None)]


@pytest.fixture()
def db(tmp_path, monkeypatch):
    monkeypatch.setenv("APUESTAS_DB", str(tmp_path / "h.db")); monkeypatch.setattr(history, "_conn", None)
    monkeypatch.setattr(history, "_last_line", {}); monkeypatch.setattr(history, "_last_split", {}); R.reset_for_tests(); RP._SEG.update(ts=0) if hasattr(RP, "_SEG") else None
    yield history
    if history._conn: history._conn.close()
    monkeypatch.setattr(history, "_conn", None); R.reset_for_tests()


def bueno(**k):
    return dict(dict(market="Spread", side="home", line=-3.5, label="X", price=-105, book="DraftKings", ev=3.0, ev_pin=3.0, nv_src="Pinnacle", book_real=True, respaldo=True, edad_s=60, p_nv=.53, p_final=.53, status="PICK"), **k)


def libro(id, home, away, draw=None, kind="book", name=None):
    ml = dict(home=home, away=away); ml.update({} if draw is None else dict(draw=draw))
    return dict(id=id, name=name or id, kind=kind, ml=ml, spread={}, total={})


# ---------- falla cerrado
@pytest.mark.parametrize("sport,fam,mkt,side,line", DEPORTES)
def test_sin_comparador_nunca_hay_recomendacion(sport, fam, mkt, side, line):
    """El hueco de Texans −6.5: sin comparador el candidato conservaba la probabilidad de la misma casa + 3 pp y pasaba."""
    c = M._cand(mkt, side, "x", -115, .60, .512, .5, line=line); M.reprice([c], None, sport)
    c["ev"] = 1.33; why = Q.publish_reason(c, None, "Alta", "PICK", dict(family=fam))
    assert c["ev_pin"] is None and why and "sin precio de Pinnacle" in why
    assert Q.CT.revisar(c)[0] == CT.ESPERAR


@pytest.mark.parametrize("k,v,cod", [("ev_pin", None, "sin_pinnacle"), ("nv_src", "mercado", "sin_pinnacle"), ("nv_src", None, "sin_pinnacle"), ("book_real", None, "sin_casa"), ("book_real", False, "sin_casa"),
                                     ("respaldo", False, "precio_solo"), ("price", None, "sin_cuota"), ("edad_s", 3 * 3600, "dato_viejo"), ("price", -167, "cuota_baja"), ("ev_pin", 1.0, "precio_cerca"), ("ev_pin", -2.0, "sin_valor"), ("ev_pin", .3, "sin_valor")])
def test_cada_requisito_bloquea_solo(k, v, cod):
    assert CT.revisar(bueno()) is None
    r = CT.revisar(bueno(**{k: v})); assert r and r[1] == cod and r[0] in (CT.ESPERAR, CT.PASS) and r[2]


def test_cuota_minima_160():
    assert CT.revisar(bueno(price=-166)) is None and am_to_dec(-166) >= 1.60 > am_to_dec(-167)
    assert ME.PRICE_MIN == -166
    from server import propvalor as PV
    assert PV.PRICE_MIN == -166


def test_duda_de_jugador_es_esperar_pero_no_tapa_que_no_hay_valor():
    d = dict(key_doubt=True, key_doubt_names=["Fulano"])
    assert CT.revisar(bueno(), 2, d)[:2] == (CT.ESPERAR, "alineacion") and CT.revisar(bueno(ev_pin=-4), 2, d)[0] == CT.PASS


# ---------- mercado, lado y línea exactos
def test_no_reutiliza_la_probabilidad_de_otro_mercado_ni_de_otra_linea():
    pin = dict(libro("pin", -260, 220, kind="sharp", name="Pinnacle"), spread=dict(home=dict(line=-6.5, price=-104), away=dict(line=6.5, price=-114)))
    mk = dict(books=[pin], sharp_nv=MK.nv_of(pin))
    a = M._cand("Spread", "home", "Texans −6.5", -115, .54, .51, .5, line=-6.5); b = M._cand("Spread", "home", "Texans −7.5", -105, .5, .5, .5, line=-7.5); ml = M._cand("ML", "home", "Texans ML", -260, .72, .7, .5)
    M.reprice([a, b, ml], mk, "nfl")
    assert .47 < a["p_nv"] < .50 and ml["p_nv"] > .69 and a["nv_src"] == "Pinnacle"      # el 74 % del ganador no es la probabilidad del −6.5
    assert b["nv_src"] != "Pinnacle" and CT.revisar(b)[1] == "sin_pinnacle"


def test_1x2_sin_empate_no_da_probabilidad():
    pin = libro("pin", 105, 270, kind="sharp"); mk = dict(books=[pin], sharp_nv=MK.nv_of(pin)); c = M._cand("ML", "home", "Local", 110, .5, .5, .5)
    M.reprice([c], mk, "futbol"); assert c["nv_src"] != "Pinnacle" and CT.revisar(c)[1] == "sin_pinnacle"
    mdl = dict(p_home=.45, p_away=.28, p_draw=.27); od = dict(ml=dict(home=105, away=270), spread={}, total={}, nv=dict(ml=dict(home=.64, away=.36)))
    assert all(x["p_nv"] is None for x in M.build_candidates(mdl, od, "A", "B"))


def test_handicap_con_lineas_que_no_son_espejo_se_descarta():
    mdl = dict(p_home=.5, p_away=.5, cover=lambda t: (.5, .5, 0), total=lambda t: (.5, .5, 0)); sp = lambda h, a: dict(ml={}, total={}, spread=dict(home=dict(line=h, price=-110), away=dict(line=a, price=-110)), nv=dict(spread=dict(home=.5, away=.5)))
    assert len(M.build_candidates(mdl, sp(-3.5, 3.5), "A", "B")) == 2 and not M.build_candidates(mdl, sp(-3.5, 2.5), "A", "B")


# ---------- precio real
def test_betmgm_de_action_network_no_da_precio_ni_consenso():
    """24-dic: Panthers a +105 en BetMGM; las otras siete casas y la segunda fuente lo tenían en −125."""
    B = [libro("pin", -117, 106, kind="sharp", name="Pinnacle"), libro("an75", 105, -130, kind=MK.AN_BOOKS[75][1], name="BetMGM"), libro("an68", -125, 105, name="DraftKings"), libro("an69", -122, 102, name="FanDuel")]
    q = CT.mejor_precio(dict(books=B), "ml", "home", None, .52); assert q["book"] != "BetMGM" and q["price"] < 0
    assert "BetMGM" not in ME.BOOKS.values() and "an75" not in PR.BOOKS
    assert MK._consensus_nv(B, None)["ml"]["n"] == 2


def test_lados_cambiados_en_cualquier_casa():
    B = [libro("pin", -150, 135, kind="sharp", name="Pinnacle"), libro("a", 130, -160, name="Rara"), libro("b", -152, 128, name="B"), libro("c", -155, 130, name="C")]
    q = CT.mejor_precio(dict(books=B), "ml", "home", None, .585)
    assert q["book"] in ("Pinnacle", "B") and [x["por"] for x in q["descartados"]][0] in ("lados cambiados", "a más de 12 pp del precio justo")
    assert CT.invertido(.55, .45) and not CT.invertido(.55, .54) and not CT.invertido(.505, .50)
    assert not CT.invertido(.514, .48)      # cerca del 50 % puede ser valor de verdad: decide el respaldo, no esta regla


def test_una_sola_casa_no_respalda():
    assert CT.elegir([(120, "A"), (105, "B"), (104, "C"), (102, "D")])["book"] == "B"      # nadie respalda el +120
    assert CT.elegir([(106, "A"), (105, "B"), (104, "C")])["respaldo"] is True
    assert CT.elegir([(106, "A"), (105, "B")])["respaldo"] is False and CT.elegir([]) is None
    assert CT.elegir([(120, "A"), (119, "A (otra fuente)"), (105, "B")])["respaldo"] is False      # la misma casa por dos fuentes no se respalda sola


# ---------- estados del partido
def test_veredicto_nunca_aprueba_de_oficio():
    assert CT.veredicto(None)["estado"] == CT.PASS and CT.veredicto(dict(published=False, lean=bueno(), discard_reason="x"))["estado"] == CT.PASS
    assert CT.veredicto(dict(published=True, lean=bueno()))["estado"] == CT.APROBADO and CT.veredicto(dict(published=False), False)["estado"] == CT.ESPERAR
    assert CT.veredicto(dict(published=False, lean=bueno(), contrato=dict(estado=CT.ESPERAR, codigo="alineacion", motivo="m")))["codigo"] == "alineacion"


# ---------- picks abiertos
AHORA = 1_800_000_000


def pon(c, book, ts, home, away, market="spread", line=-6.5, draw=None):
    for s, p in (("home", home), ("away", away), ("draw", draw)):
        if p is not None: c.execute("INSERT INTO lines VALUES('nfl','1',?,?,?,?,?,?)", (ts, book, market, s, None if market == "ml" else (line if s == "home" else -line), p))
        if p is not None: c.execute("INSERT OR REPLACE INTO seen VALUES('lines','nfl','1',?,?,?,?,?)", (book, market, s, 0.0 if market == "ml" else (line if s == "home" else -line), ts))


def pick(c, **k):
    r = dict(dict(sport="nfl", league="nfl", eid="1", start_ts=AHORA + 7000, home="Texans", away="Colts", market="spread", selection="home", line=-6.5, label="Texans -6.5", odds=-115, book="DraftKings", p_final=.542, p_nv=.512, ev=1.33, tier="valor", type="main",
                  status="PENDIENTE", created_at=AHORA - 90000), **k)
    c.execute(f"INSERT INTO picks({','.join(r)}) VALUES({','.join('?' * len(r))})", tuple(r.values())); return dict(r, id=c.execute("SELECT last_insert_rowid()").fetchone()[0])


def corre(monkeypatch, ctx=None):
    from server import data
    async def an(lg, eid): return dict(picks=dict(ctx=ctx or {}), lineups=dict(sides=dict(home=dict(status="proyectado"))))
    monkeypatch.setattr(data, "analyze", an); return asyncio.run(RV.board(AHORA))


def test_texans_queda_invalidado_y_su_registro_intacto(db, monkeypatch):
    c = R._c(); pick(c); pon(c, "an68", AHORA - 90000, -115, -105); antes = c.execute("SELECT * FROM picks").fetchall(); c.commit()
    b = corre(monkeypatch); x = b["picks"][0]
    assert x["estado"] == CT.INVALIDADO and x["codigo"] == "sin_pinnacle" and x["fase"] == "2 h" and b["counts"][CT.INVALIDADO] == 1
    assert c.execute("SELECT * FROM picks").fetchall() == antes      # ni la cuota, ni la probabilidad, ni el estado de calificación
    assert RV.ultimos()[x["id"]]["estado"] == CT.INVALIDADO and [i["id"] for i in b["invalidados"]] == [x["id"]]


def test_estado_actual_y_su_historia(db, monkeypatch):
    c = R._c(); pick(c, odds=100, created_at=AHORA - 5000)
    for b, h, a in (("pin", -112, 100), ("an68", 100, -118), ("an69", -101, -115), ("an71", -102, -114)): pon(c, b, AHORA - 5000, h, a)
    c.commit(); x = corre(monkeypatch)["picks"][0]
    assert x["origen"]["ok"] and x["estado"] == CT.APROBADO and x["ahora"]["casa"] == "DraftKings" and x["ahora"]["min_dec"] >= 1.6
    assert corre(monkeypatch, dict(key_doubt=True, key_doubt_names=["C.J. Stroud"]))["picks"][0]["codigo"] == "alineacion"
    for b, h, a in (("an68", -125, 105), ("an69", -125, 105), ("an71", -126, 104)): pon(c, b, AHORA - 60, h, a)
    c.commit(); x = corre(monkeypatch)["picks"][0]; assert x["estado"] == CT.PASS and x["codigo"] == "sin_valor" and "hoy la mejor cuota real" in x["motivo"]
    pon(c, "pin", AHORA - 30, -110, -110, line=-7.5); c.commit(); x = corre(monkeypatch)["picks"][0]; assert x["codigo"] == "linea_movida"
    assert [h["estado"] for h in x["historia"]] == [CT.APROBADO, CT.ESPERAR, CT.PASS, CT.PASS]
    n = len(x["historia"]); assert len(corre(monkeypatch)["picks"][0]["historia"]) == n      # sin cambios no se escribe otra vez


def test_betmgm_sin_segunda_fuente_se_invalida(db, monkeypatch):
    c = R._c(); r = pick(c, market="ml", line=None, odds=105, book="BetMGM", label="Panthers ML", created_at=AHORA - 5000); pon(c, "pin", AHORA - 5000, -120, 109, "ml"); c.commit()
    c.execute("CREATE TABLE IF NOT EXISTS ext_odds(provider TEXT, league TEXT, eid TEXT, book TEXT, market TEXT, side TEXT, line REAL, price REAL, ts INTEGER)")
    assert RV.origen(c, r)["codigo"] == "precio_falso"
    c.execute("INSERT INTO ext_odds(provider,league,eid,book,market,side,price,ts) VALUES('propline','nfl','1','betmgm','ml','home',2.05,?)", (AHORA - 4000,)); assert RV.origen(c, r)["ok"]
    c.execute("UPDATE ext_odds SET price=1.77"); o = RV.origen(c, r); assert not o["ok"] and "1.77" in o["motivo"]


def test_precio_viejo_no_cuenta_como_vigente(db, monkeypatch):
    c = R._c(); pick(c, odds=100, created_at=AHORA - 9000)
    for b, h, a in (("pin", -112, 100), ("an68", 100, -118), ("an69", -101, -115), ("an71", -102, -114)): pon(c, b, AHORA - 9000, h, a)
    c.commit(); b = corre(monkeypatch); assert b["picks"][0]["origen"]["ok"] and b["picks"][0]["codigo"] == "sin_cuota"
    assert next(f for f in b["fuentes"] if f["fuente"] == "Pinnacle")["estado"] == "vieja" and next(f for f in b["fuentes"] if f["fuente"] == "PropLine")["estado"] == "sin dato"


def test_fases():
    assert [RV.fase(1000 * 60, 1000 * 60 - m * 60) for m in (3000, 1440, 361, 360, 121, 60, 31, 30, 15, 5, 1)] == ["antes", "24 h", "24 h", "6 h", "6 h", "60 min", "60 min", "30 min", "15 min", "5 min", "5 min"]


# ---------- cierre, calificación y reportes
def test_cierre_usa_el_ultimo_precio_de_cada_lado(db):
    c = R._c(); L = lambda lg, s, ln, p, t, m="ml": c.execute("INSERT INTO lines VALUES(?,'9',?,'pin',?,?,?,?)", (lg, t, m, s, ln, p))
    for s, p in (("home", 120), ("draw", 240), ("away", 220)): L("mex.1", s, None, p, 10)
    L("mex.1", "home", None, 115, 20); L("mex.1", "away", None, 230, 20)                # el último cambio no trae el empate
    p = history.cierre_pin(c, "mex.1", "9", "ml", "home", None, 100); t = [am_to_prob(x) for x in (115, 230, 240)]
    assert abs(p - t[0] / sum(t)) < 1e-9 and abs(R.clv_pp(c, "mex.1", "9", 100, "ml", "home", None, 130) - round((p - am_to_prob(130)) * 100, 2)) < 1e-9
    assert history.cierre_pin(c, "mex.1", "9", "ml", "home", None, 5) is None
    L("nba", "home", -3.5, -110, 10, "spread"); L("nba", "away", 3.5, -110, 10, "spread"); L("nba", "home", -3.5, -115, 20, "spread")
    assert history.cierre_pin(c, "nba", "9", "spread", "home", -3.5, 100) > .5      # sólo cambió un lado: antes se perdía el cierre
    L("nba", "home", -4.5, -110, 30, "spread"); assert history.cierre_pin(c, "nba", "9", "spread", "home", -3.5, 100) is None


def test_correccion_de_clv_deja_rastro_y_corre_una_vez(db):
    c = R._c(); pick(c, league="mex.1", sport="futbol", market="ml", line=None, odds=130, status="GANADO", start_ts=100, created_at=5); c.execute("UPDATE picks SET clv=17.0, clv_status='ok', graded_at=200")
    for s, p, t in (("home", 120, 10), ("draw", 240, 10), ("away", 220, 10), ("home", 115, 20), ("away", 230, 20)): c.execute("INSERT INTO lines VALUES('mex.1','1',?,'pin','ml',?,NULL,?)", (t, s, p))
    c.commit(); assert R.corregir_clv() == 1 and R.corregir_clv() == 0
    a, d = c.execute("SELECT antes, despues FROM clv_correcciones").fetchone(); assert a == 17.0 and abs(d) < 3 and c.execute("SELECT clv, odds, status FROM picks").fetchone() == (d, 130, "GANADO")


def test_empate_en_futbol_es_derrota_en_la_evaluacion():
    assert CF.outcome("ml", "home", None, 1, 1, True) == 0 and CF.outcome("ml", "draw", None, 1, 1, True) == 1 and CF.outcome("ml", "draw", None, 2, 1, True) == 0
    assert CF.outcome("ml", "home", None, 1, 1) is None and CF.outcome("ml", "away", None, 0, 2, True) == 1


def test_sets_a_cuatro_juegos_califican_el_ganador():
    comp = lambda sh, sa, w: dict(status=dict(type=dict(name="STATUS_FINAL", state="post")), competitors=[dict(id="1", winner=w == 1, linescores=[dict(value=x) for x in sh]), dict(id="2", winner=w == 2, linescores=[dict(value=x) for x in sa])])
    r = G.parse_tennis_event(comp([4, 4, 2, 4], [3, 3, 4, 1], 1), "1", "2"); assert r["state"] == "retired" and r["winner"] == "home"
    f = lambda m, s: G.grade_row(dict(market=m, selection=s, line=20.5, odds=-110, home="A", away="B", start_ts=0, sport="tenis"), r)[0]
    assert f("ml", "home") == "GANADO" and f("ml", "away") == "PERDIDO" and f("total", "over") == "ANULADO"
    assert G.parse_tennis_event(comp([4, 4, 4], [1, 1, 1], 2), "1", "2")["state"] == "pending"      # el ganador no cuadra: no se adivina
    assert G.parse_tennis_event(comp([6, 6], [4, 3], 1), "1", "2")["state"] == "final"


def test_reporte_incluye_mercados_extra_y_no_se_cuelga(db, monkeypatch):
    """seg_view bloquea la base; llamarla con la base ya bloqueada dejaba la corrida colgada para siempre."""
    ME._ensure(); c = history._open()
    c.execute("INSERT INTO extra_picks(league,eid,start_ts,code,mkt,sel,line,label,price,book,p_fair,ev,units) VALUES('nba','7',1,'h1','total','over',110.5,'1ª mitad Más de 110.5',105,'FanDuel',.51,4.5,1)"); c.commit()
    monkeypatch.setattr(RP, "seg_view", lambda k: (history._lock.acquire(timeout=1) and not history._lock.release(), dict(estado="sin prueba", record="0-0", n=0, units=0))[1] if not history._lock.locked() else pytest.fail("la base sigue bloqueada"))
    o = RP._recorded_options("nba", "7"); assert [x["label"] for x in o] == ["1ª mitad Más de 110.5"] and o[0]["ok"] and o[0]["p_nv"] == .51


def test_partido_reprogramado_mueve_el_inicio(db):
    c = R._c(); st = int(time.time()) + 90000; pick(c, start_ts=st - 7200); c.commit()
    R._reprogramado(("nfl", "1"), dict(date=time.strftime("%Y-%m-%dT%H:%MZ", time.gmtime(st))), time.time()); assert abs(c.execute("SELECT start_ts FROM picks").fetchone()[0] - st) < 60


# ---------- ficha del pick
def _juego(**k):
    c = dict(bueno(label="Texans -3.5", market="Spread"), descartados=[], n_casas=5, **k)
    return dict(game=dict(id="1", league="nfl", sport="nfl", state="pre", date="2027-01-15T18:00Z", home=dict(id="34", name="Texans"), away=dict(id="11", name="Colts")), odds=dict(ml={}), pred=None, market=dict(sources=[dict(name="Pinnacle", ts=time.time() - 60)]),
                intel=dict(sides=dict(home=dict(players=[dict(name="C.J. Stroud", bucket="doubt", key=True, label="Duda", srcs=dict(ESPN="Questionable")), dict(name="N. Dell", bucket="out", key=False, label="Baja", srcs=dict(CBS="IR"))]))),
                lineups=dict(sides=dict(home=dict(status="profundidad"))), picks=dict(lean=c, candidates=[c], published=False, ctx={}, discard_reason="x", contrato=dict(estado="PASS", codigo="sin_valor", motivo="x")), record=[])


def test_ficha_separa_los_cinco_conceptos(db):
    from server import ficha as FI
    f = FI.build(_juego()); d = am_to_dec(-105)
    assert f["probabilidad"]["p"] == .53 and f["probabilidad"]["implicita"] == round(am_to_prob(-105), 4) and f["cuota"]["justa"] == round(1 / .53, 3) and f["cuota"]["disponible"] == round(d, 3)
    assert f["ventaja"]["ev"] == 3.0 and f["ventaja"]["exige"] == 2.0 and f["datos"]["ok"] <= f["datos"]["de"] == 5 and f["historico"] is None
    assert f["lados"]["home"]["duda"][0]["nombre"] == "C.J. Stroud" and f["lados"]["home"]["fuera"][0]["estado"] == "Baja" and "si juega C.J. Stroud" in f["falta"]
    assert f["estado"] == CT.PASS and "confianza" not in json.dumps(f).lower()


def test_ficha_sin_pinnacle_no_inventa_probabilidad(db):
    from server import ficha as FI
    f = FI.build(_juego(**{}) | dict(picks=dict(lean=bueno(nv_src="mercado", ev_pin=None, label="T"), candidates=[], published=False, contrato=dict(estado="ESPERAR", codigo="sin_pinnacle", motivo="m"))))
    assert f["probabilidad"]["p"] is None and f["probabilidad"]["nota"] and f["cuota"]["justa"] is None and f["ventaja"]["ev"] is None and f["estado"] == CT.ESPERAR and f["falta"][0].startswith("precio de Pinnacle")


# ---------- causas de una derrota
def test_causas_distinguen_error_de_mala_suerte():
    from server import autopsia as A
    r = dict(status="PERDIDO", clv=1.8, p_nv=.55); c, j = A.causas(r, dict(ok=True)); assert [x["code"] for x in c] == ["variacion"] and j == "bien_perdida"
    c, j = A.causas(dict(r, clv=-2.0, odds=-122), dict(ok=True)); assert [x["code"] for x in c] == ["mercado_en_contra"] and j == "bien_perdida"      # se pagó lo justo y la línea se movió después: no se podía saber
    c, j = A.causas(dict(r, clv=None), dict(ok=False, motivo="precio falso"), ["Fulano"]); assert [x["code"] for x in c] == ["dato_equivocado", "lesion"] and j == "error"
    c, j = A.causas(dict(r, clv=None), None); assert [x["code"] for x in c] == ["sin_dato"] and j == "sin_saber"
    assert A.causas(dict(r, status="GANADO")) == ([], None) and A.causas(dict(r, p_nv=.8))[0][0]["code"] == "poco_probable"


def test_invalidado_no_entra_a_parlays_ni_alertas(db):
    from server import alertas as AL, retos as RE
    c = R._c(); t = int(time.time()); a = pick(c, start_ts=t + 7200, created_at=t - 60, eid="1", odds=-180); b = pick(c, odds=-180, start_ts=t + 7200, created_at=t - 60, eid="2", label="Bueno -3.5"); RV._c()
    RV._guardar(c, "pick", a["id"], t, "2 h", CT.INVALIDADO, "sin_pinnacle", "m", {}); RV._guardar(c, "pick", b["id"], t, "2 h", CT.APROBADO, "ok", "m", {}); c.commit()
    assert [x["ref"] for x in AL.pending() if x["kind"] == "pick"] == [b["id"]] and [x["id"] for x in RE._candidates(c, t)] == [b["id"]]


# ---------- estado, etiqueta y motivo son de la MISMA apuesta
def _est(monkeypatch, mains, lean, contra=(), porque=None):
    monkeypatch.setattr(Q, "panel", lambda out, c, pred: dict(signals=[dict(key="movimiento", verdict="en_contra")] if c["label"] in contra else []))
    return Q._estado(mains, lean, {}, {}, {}, "motivo de otra apuesta", porque or (lambda c, an: None))


def test_estado_no_mezcla_el_motivo_de_otro_mercado(monkeypatch):
    """Caso real del 24-dic: «Chicago Bears −3 · NFL ML: bloqueado por el récord» (la etiqueta de un mercado con el motivo de otro)."""
    ml = bueno(label="Bears ML", market="ML", ev_pin=.4); sp = bueno(label="Bears -3", ev_pin=None, nv_src="mercado")
    e = _est(monkeypatch, [ml, sp], ml); assert (e["estado"], e["codigo"], e["label"]) == (CT.PASS, "sin_valor", "Bears ML") and "+0.4%" in e["motivo"]
    e = _est(monkeypatch, [sp, ml], None); assert (e["estado"], e["codigo"], e["label"]) == (CT.ESPERAR, "sin_pinnacle", "Bears -3")
    # una secundaria CON valor a la que sólo le falta respaldo sí merece esperar, con su propia etiqueta
    ot = bueno(label="Bears -2.5", respaldo=False); e = _est(monkeypatch, [ml, ot], ml); assert (e["estado"], e["codigo"], e["label"]) == (CT.ESPERAR, "precio_solo", "Bears -2.5") and e["min_dec"] >= CT.DEC_MIN
    # …salvo que el mercado ya se haya movido en contra
    e = _est(monkeypatch, [ot], ot, contra=("Bears -2.5",)); assert e["estado"] == CT.PASS and "en contra" in e["motivo"]
    e = _est(monkeypatch, [bueno(label="X")], None, porque=lambda c, an: "datos insuficientes"); assert (e["estado"], e["codigo"], e["motivo"]) == (CT.PASS, "filtros", "datos insuficientes")
    v = CT.veredicto(dict(published=False, lean=ml, discard_reason="motivo de otra apuesta", contrato=dict(estado=CT.PASS, codigo="sin_valor", motivo="el suyo", label="Bears ML"))); assert v["motivo"] == "el suyo"


def test_no_hay_nombres_sin_definir():
    """/api/nbanhl/nba caía con NameError (faltaba un import) y ninguna prueba lo veía: todo nombre usado en server/ debe existir."""
    import ast, builtins, glob
    raiz = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); malos = []
    for f in glob.glob(os.path.join(raiz, "server", "*.py")) + glob.glob(os.path.join(raiz, "scripts", "*.py")):
        t = ast.parse(open(f, encoding="utf-8").read()); d = set(dir(builtins)) | {"__file__"}
        for n in ast.walk(t):
            if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)): d.add(n.name)
            elif isinstance(n, (ast.Import, ast.ImportFrom)): d |= {(a.asname or a.name).split(".")[0] for a in n.names}
            elif isinstance(n, ast.Name) and not isinstance(n.ctx, ast.Load): d.add(n.id)
            elif isinstance(n, ast.arg): d.add(n.arg)
            elif isinstance(n, ast.ExceptHandler) and n.name: d.add(n.name)
        malos += [f"{os.path.basename(f)}:{n.lineno} {n.id}" for n in ast.walk(t) if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Load) and n.id not in d]
    assert not malos, malos


def test_ninguna_lista_ensena_un_invalidado_como_activo(db, monkeypatch):
    """24-dic: picks/agreeing, /api/games, el tablero, precios y movimientos seguían marcando «aprobado» al Texans −6.5 ya invalidado."""
    from server import board as B, consistency as C, movimientos as MV, policy as POL, validation as VAL
    monkeypatch.setattr(POL, "check", lambda it, H, **k: dict(approved=True, locks=[], tier="valor"))      # la política vieja lo daba por bueno
    c = R._c(); t = int(time.time()); mal = pick(c, start_ts=t + 7200, created_at=t - 60, eid="1"); bien = pick(c, start_ts=t + 7200, created_at=t - 60, eid="2", label="Bueno -3.5")
    nuevo = pick(c, start_ts=t + 7200, created_at=t - 60, eid="3", label="Nuevo -2.5"); incl = pick(c, start_ts=t + 7200, created_at=t - 60, eid="4", label="Inclinado -1.5", tier="inclinacion"); RV._c()
    RV._guardar(c, "pick", mal["id"], t, "2 h", CT.INVALIDADO, "sin_pinnacle", "sin Pinnacle", {}); RV._guardar(c, "pick", bien["id"], t, "2 h", CT.APROBADO, "ok", "m", {}); c.commit()
    assert RV.candado(bien) is None and "Invalidado" in RV.candado(mal)["reason"] and "sin revisar" in RV.candado(nuevo)["reason"] and "sólo para medir" in RV.candado(incl)["reason"]
    assert RV.candado(dict(mal, status="PERDIDO")) is None                                                        # el historial no se toca
    assert [VAL.approve_row(r)["approved"] for r in (mal, bien, nuevo, incl)] == [False, True, False, False] and "Invalidado" in VAL.approve_row(mal)["block_reason"]
    monkeypatch.setattr(C, "_load_pred", lambda *a, **k: dict(x=1)); monkeypatch.setattr(C, "classify_pick", lambda p, r: ("ok", None))
    A = {it["eid"]: it for it in C.agreeing_picks(now=t, include_live=True, date=time.strftime("%Y-%m-%d", time.gmtime(t + 7200 - 6 * 3600)))["items"]}
    assert A["2"]["approved"] is True and not any(A[k]["approved"] for k in "134") and "Invalidado" in A["1"]["locks"][0]["reason"] and "_r" not in A["1"]
    d = R.day(time.strftime("%Y-%m-%d", time.gmtime(t + 7200 - 6 * 3600))); E = {r["eid"]: r.get("estado") for r in d["picks"]}; assert E["1"] == CT.INVALIDADO and E["2"] == CT.APROBADO and len(d["picks"]) == 4
    RV._guardar(c, "pick", bien["id"], t + 1, "2 h", CT.ESPERAR, "alineacion", "falta alineación", {}); c.commit(); assert "Esperar" in RV.candado(bien)["reason"]      # el último estado manda


def test_validacion_dice_lo_mismo_que_el_contrato():
    from server import validation as VAL
    for e, s in ((CT.ESPERAR, "ESPERAR"), (CT.PASS, "PASAR")):
        v = VAL.validate(dict(odds={"ml": 1}, picks=dict(published=False, lean=bueno(), contrato=dict(estado=e, codigo="x", motivo="m")))); assert v == dict(state=s, reasons=["m"])
    assert VAL.validate(dict(odds={"ml": 1}, picks=dict(published=True, lean=bueno())))["state"] == "VALIDADO" and VAL.validate(dict(picks=None))["state"] == "PASAR"


def test_ficha_explica_el_bloqueo_y_la_cuota_minima(db, monkeypatch):
    """Si el mercado está bloqueado por el récord, la ficha enseña ese récord; y si la cuota no llega al mínimo, lo dice."""
    from server import ficha as FI, reporte as RP
    monkeypatch.setattr(RP, "segments", lambda: {("main", "nfl", "spread", "inclinacion"): [3, 10, -7.0], ("main", "nfl", "spread", "seguro"): [1, 9, -8.0], ("main", "nba", "spread", "seguro"): [9, 0, 8.0]})
    g = _juego(); g["picks"]["lean"]["price"] = -285; g["picks"]["candidates"] = [g["picks"]["lean"]]
    f = FI.build(g); assert f["historico"]["record"] == "4-19" and f["historico"]["n"] == 23 and "todos los niveles" in f["historico"]["tipo"]
    assert any("mínima de 1.60" in x for x in f["contra"])
