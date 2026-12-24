"""Precisión (dic-2026): base Pinnacle sin vig, mejor cuota entre casas, candados de precio, pick congelado y CLV."""
from server import model as M, quality as Q, record as R
from server.odds import am_to_prob

def _mk(pin_home=-120, pin_away=+100, dk_home=-105, dk_away=-115, spread_line=-3.5):
    pin = dict(id="pin", name="Pinnacle", kind="sharp", ml=dict(home=pin_home, away=pin_away),
               spread=dict(home=dict(line=spread_line, price=-110), away=dict(line=-spread_line, price=-110)))
    dk = dict(id="dk", name="DraftKings", kind="book", ml=dict(home=dk_home, away=dk_away),
              spread=dict(home=dict(line=spread_line, price=-102), away=dict(line=-spread_line, price=-118)))
    fd = dict(id="fd", name="FanDuel", kind="book", ml=dict(home=dk_home - 3, away=dk_away - 3))      # respalda el precio de DraftKings
    cons = dict(id="cons", name="Consenso", kind="consensus", ml=dict(home=-130, away=+110))
    from server.market import nv_of
    return dict(books=[pin, dk, fd, cons], sharp_nv=nv_of(pin))

def _c(market="ML", side="home", price=-130, p_model=0.60, p_nv=0.55, line=None, w=0.5):
    return M._cand(market, side, f"x {side}", price, p_model, p_nv, w, line=line)

CUMPLE = dict(ev_pin=3.0, nv_src="Pinnacle", book_real=True, respaldo=True)      # lo que pide server/contrato.py

def test_reprice_usa_pinnacle_y_mejor_cuota():
    mk = _mk()
    c = _c()
    M.reprice([c], mk)
    a, b = am_to_prob(-120), am_to_prob(100)
    pin = a / (a + b)
    assert abs(c["p_nv"] - pin) < 1e-9 and c["nv_src"] == "Pinnacle"
    assert c["price"] == -105 and c["book"] == "DraftKings"          # mejor que el −120 de Pinnacle
    # con Pinnacle, el peso del modelo es 0 (auditoría 20-dic: Pinnacle tuvo menor log loss en 11 de 11 grupos)
    assert abs(c["p_final"] - pin) < 1e-9 and c["w"] == 0.0
    assert c["status"] == M.status_for(c["edge"], c["ev"])

def test_reprice_spread_solo_con_la_misma_linea():
    mk = _mk(spread_line=-3.5)
    same = _c("Spread", "home", -110, 0.52, 0.50, line=-3.5)
    other = _c("Spread", "home", -110, 0.52, 0.50, line=-2.5)
    M.reprice([same, other], mk)
    assert same["nv_src"] == "Pinnacle" and abs(same["p_nv"] - 0.5) < 1e-9 and same["price"] == -102
    assert other["nv_src"] == "mercado" and other["price"] == -110 and abs(other["p_nv"] - 0.5) < 1e-9   # Pinnacle no tiene −2.5: referencia anterior
    assert other["p_final"] != other["p_nv"]                                    # sin Pinnacle se mantiene la mezcla con el modelo (±3 pp)

def test_status_por_ev_no_por_edge():
    assert M.status_for(10.0, 0.3) == "PASS"       # mucho edge del modelo pero el precio no paga
    assert M.status_for(0.2, 0.6) == "LEAN"
    assert M.status_for(0.2, 2.5) == "PICK"
    assert M.status_for(None, 5) == "SIN_LINEA"

def test_candados_de_precio_y_mercado():
    dog = _c(price=+180); fav = _c(price=-250); ok = _c(price=-150); nfl = _c(price=-110)
    for x in (dog, fav, ok): x["status"] = "PICK"
    M.apply_blocks([dog, fav, ok], "nba")
    assert dog["status"] == "PASS" and "+150" in dog["blocked"]
    assert fav["status"] == "PASS" and "-200" in fav["blocked"]
    assert ok["status"] == "PICK" and not ok.get("blocked")
    M.apply_blocks([nfl], "nfl")
    assert nfl.get("blocked")
    nfl_sp = _c("Spread", price=-110, line=-3.5); M.apply_blocks([nfl_sp], "nfl")
    assert not nfl_sp.get("blocked")                                  # sólo ML de NFL

def test_bloqueado_no_se_publica():
    c = _c(price=+200); c["ev"] = 8.0; M.apply_blocks([c], "nba")
    why = Q.publish_reason(c, dict(n_present=6, n_agree=6), dict(level="Alta"), "PICK")
    assert why and "+150" in why

# ---- pick congelado
import sys, os
sys.path.insert(0, os.path.dirname(__file__))
from test_record import analysis, NOW

def test_pick_congelado_no_cambia_linea_ni_cuota(db):
    R.record_analysis(analysis(), now=NOW)
    R.record_analysis(analysis(lean_odds=-130, spread_line=-5.5, spread_price=-120), now=NOW + 600)
    rows = R.game_rows("nba", "1")
    ml = next(r for r in rows if r["market"] == "ml")
    assert ml["odds"] == -110 and ml["status"] == "PENDIENTE"          # se califica a la cuota con la que se registró
    assert ml["close_odds"] == -130                                    # sólo se anota la última cuota vista

def test_pick_congelado_no_se_invierte(db):
    R.record_analysis(analysis(lean_side="home"), now=NOW)
    R.record_analysis(analysis(lean_side="away"), now=NOW + 600)
    ml = [r for r in R.game_rows("nba", "1") if r["market"] == "ml"]
    assert len(ml) == 1 and ml[0]["selection"] == "home" and ml[0]["status"] == "PENDIENTE"

def test_clv_futbol_1x2_incluye_empate(db):
    from server import history
    with history._lock:
        c = R._c()
        for side, pr in (("home", +150), ("draw", +230), ("away", +190)):
            c.execute("INSERT INTO lines VALUES (?,?,?,?,?,?,?,?)", ("eng.1", "9", 100, "pin", "ml", side, None, pr))
        v = R.clv_pp(c, "eng.1", "9", 200, "ml", "home", None, +160)
    ps = [am_to_prob(x) for x in (150, 230, 190)]
    assert abs(v - round((ps[0] / sum(ps) - am_to_prob(160)) * 100, 2)) < 1e-9
    assert v < 1      # sin el empate salía ~+17 pp

def test_jugador_en_duda_y_abridor_sin_confirmar_no_se_publican():
    from server.data import _is_doubt
    assert _is_doubt("Questionable") and _is_doubt("Day-To-Day") and _is_doubt("Doubtful")
    assert not _is_doubt("Out") and not _is_doubt("Probable")       # el OUT ya está en el precio de Pinnacle
    c = dict(_c(price=-110), ev=3.0, **CUMPLE)
    ok = dict(n_present=6, n_agree=6)
    assert Q.publish_reason(c, ok, dict(level="Alta"), "PICK", dict(key_doubt=True, key_doubt_names=["J. Doe (Questionable)"])).startswith("jugador clave en duda")
    assert Q.publish_reason(c, ok, dict(level="Alta"), "PICK", dict(critical_missing="abridor de MLB sin confirmar")) == "abridor de MLB sin confirmar"
    assert Q.publish_reason(c, ok, dict(level="Alta"), "PICK", {}) is None

def test_no_se_registran_resultados_sin_modelo(db):
    a = analysis()
    a["probs"]["markets"].append(dict(key="sspread", title="Hándicap de sets", unit=None, outcomes=[dict(key="sspread.home", side="home", p_model=None, p_final=None, p_nv=.6, p_pin=.6, edge=None, best=dict(price=-150, book="Pinnacle"), clipped=False, label="Utah -1.5 sets", line=-1.5)]))
    R.record_analysis(a, now=NOW)
    assert all(r["basis"] == "modelo" and r["market"] != "sspread" for r in R.game_rows("nba", "1"))

# ---- 1 pick por juego + sugerencia segura + niveles
def test_safe_pick_favorito_coherente():
    pred = dict(winner=dict(side="home", p=.62, probs=dict(home=.62, away=.38), src="pfinal"), score=dict(home=27, away=20),
                spread=dict(side="home", line=-3.5), total=dict(side="over", line=44.5))
    lean = dict(market="Spread", side="home", line=-3.5, price=-110, p_final=.53, ev=1.0, label="H -3.5")
    fav = dict(market="ML", side="home", line=None, price=-160, p_final=.62, ev=-0.5, label="H ML")
    caro = dict(market="ML", side="home", line=None, price=-260, p_final=.70, ev=0, label="H ML caro")
    assert Q.safe_pick([lean, fav], lean, pred, "football") is fav and fav["tier"] == "seguro"
    assert Q.safe_pick([lean, caro], lean, pred, "football") is None          # más caro que −200

def _a(lean_tier, start, sugg=None, eid="7"):
    a = analysis(start=start, eid=eid)
    a["picks"]["published"] = lean_tier == "valor"; a["picks"]["tier"] = lean_tier
    a["picks"]["suggestions"] = sugg or []
    return a

def test_registro_por_nivel_y_ventana(db):
    # inclinación lejos del juego: no se registra todavía; cerca (≤3 h): sí, como main/inclinacion
    R.record_analysis(_a("inclinacion", NOW + 10 * 3600), now=NOW)
    assert R.game_rows("nba", "7") == []
    R.record_analysis(_a("inclinacion", NOW + 2 * 3600), now=NOW)
    rows = R.game_rows("nba", "7")
    assert len(rows) == 1 and rows[0]["type"] == "main" and rows[0]["tier"] == "inclinacion"

def test_valor_reemplaza_inclinacion(db):
    R.record_analysis(_a("inclinacion", NOW + 2 * 3600, eid="8"), now=NOW)
    a = _a("valor", NOW + 2 * 3600, eid="8")
    a["picks"]["lean"] = dict(a["picks"]["lean"], price=-105)        # mismo lado, ahora con valor y mejor precio
    R.record_analysis(a, now=NOW + 600)
    rows = [r for r in R.game_rows("nba", "8") if r["type"] == "main"]
    assert len(rows) == 1 and rows[0]["tier"] == "valor" and rows[0]["odds"] == -105
    s = R.summary(tier="valor")
    assert s["total"] == 1

# ---- movimientos
def test_movimientos_apertura_ahora_y_pick(db):
    from server import history, movimientos as MV
    with history._lock:
        c = R._c(); history._open()
        c.execute("CREATE TABLE IF NOT EXISTS predictions(id INTEGER PRIMARY KEY, sport TEXT, league TEXT, eid TEXT, start_ts INTEGER, home TEXT, away TEXT)")
        c.execute("INSERT INTO predictions(sport,league,eid,start_ts,home,away) VALUES ('nba','nba','55',?, 'Lakers','Celtics')", (NOW + 7200,))
        L = [(NOW - 5000, "ml", "home", None, -120), (NOW - 5000, "ml", "away", None, 100),
             (NOW - 100, "ml", "home", None, -160), (NOW - 100, "ml", "away", None, 135),
             (NOW - 5000, "spread", "home", -2.5, -110), (NOW - 5000, "spread", "away", 2.5, -110),
             (NOW - 100, "spread", "home", -4.5, -110), (NOW - 100, "spread", "away", 4.5, -110)]
        for ts, mk, sd, ln, pr in L:
            c.execute("INSERT INTO lines VALUES (?,?,?,?,?,?,?,?)", ("nba", "55", ts, "pin", mk, sd, ln, pr))
        c.execute(f"INSERT INTO picks({R.COLS}) VALUES ({','.join('?'*22)})", ("nba", "nba", "55", NOW + 7200, "Lakers", "Celtics", "1", "2", "ml", "home", None,
                  "Lakers ML", -125, "FanDuel", .55, .55, .54, 0, "modelo", "main", NOW - 4000, "live"))
        c.commit()
    b = MV.board(hours=24, now=NOW)
    g = b["games"][0]
    ml, sp = g["markets"]["ml"], g["markets"]["spread"]
    assert ml["d_nv_pp"] > 3 and ml["to"] == "home" and "FUERTE" in ml["tags"]
    assert sp["d_line"] == -2.0 and sp["d_nv_pp"] is None and sp["to"] == "home"     # cambió la línea: el movimiento es la línea
    assert g["picks"][0]["move"]["verdict"] == "a_favor"                              # el precio justo de ahora es mejor que −125

# ---- «por qué» de cada pick
def test_explicacion_pick_con_valor_y_sin_valor():
    from server import explain as EX
    an = dict(signals=[dict(key="movimiento", verdict="a_favor", figures=dict(open_odds=130, now_odds=118, d_nv_pp=2.1)),
                       dict(key="rlm", verdict="a_favor", figures=dict(tickets=38, money=55)),
                       dict(key="lesiones", verdict="neutral", figures={})])
    c = dict(market="ML", side="home", price=124, book="FanDuel", p_nv=0.442, p_model_raw=0.50, p_final=0.46, ev=3.0, nv_src="Pinnacle")
    w = EX.explain(c, an, {}, "valor")
    txt = " | ".join(x["t"] for x in w)
    assert len(w) <= 4 and w[0]["k"] == "pos"
    assert "FanDuel paga +124" in txt and "Pinnacle" in txt and "+130 → +118" in txt and "38% de las apuestas" in txt
    bad = dict(c, price=110, ev=-2.0)
    w2 = EX.explain(bad, an, {}, "inclinacion", "EV no positivo (-2.0%)")
    assert w2[0]["k"] == "neg" and "no paga" in w2[0]["t"]
    w3 = EX.explain(dict(c, price=-160, p_final=0.62), an, {}, "seguro")
    assert "62%" in w3[0]["t"] and "−160" in w3[1]["t"] or "-160" in w3[1]["t"]

def test_explicacion_sin_datos_no_inventa():
    from server import explain as EX
    assert EX.explain(dict(market="ML", side="home", price=None, p_nv=None), {}, {}, "valor") == []

def test_casa_con_lados_cruzados_se_ignora():
    # Pinnacle: local −200 (favorito). Una casa con el local a +170 es un dato cruzado: no puede ser «el mejor precio»
    mk = _mk(pin_home=-200, pin_away=+178, dk_home=+170, dk_away=-210)
    c = _c(price=-205, p_model=0.66, p_nv=0.65)
    M.reprice([c], mk)
    assert c["price"] == -200 and c["book"] == "Pinnacle"

def test_autopsia_separa_suerte_de_error():
    from server import autopsia as AU
    base = dict(status="PERDIDO", signals_json='{"verdicts":{"movimiento":"a_favor","rlm":"a_favor"}}')
    assert AU.classify(dict(base, clv=2.0))["code"] == "mala_suerte"
    assert AU.classify(dict(base, clv=-3.0))["code"] == "error_precio"
    assert AU.classify(dict(base, clv=None))["code"] == "sorpresa"
    assert AU.classify(dict(status="GANADO", clv=-2.0))["code"] == "ganada_suerte"
    assert AU.classify(dict(status="PENDIENTE")) is None
    pick = dict(market="ml", selection="home", odds=100, p_nv=.5, p_final=.5, signals_json='{"p_final":0.5,"verdicts":{"movimiento":"a_favor"}}')
    acc = AU.signal_accuracy([dict(pick, id=1, status="PERDIDO", clv=1), dict(pick, id=2, status="GANADO")])
    mv = next(x for x in acc if x["key"] == "movimiento")
    assert mv["n"] == 2 and mv["hit"] == 1 and mv["esperado"] == 50.0 and mv["clase_picks"] == "insuficiente"

def test_segundo_principal_no_se_vuelve_sugerencia_y_inclinaciones_fuera_del_record(db):
    a = _a("valor", NOW + 2 * 3600, eid="9")
    R.record_analysis(a, now=NOW)
    b = _a("valor", NOW + 2 * 3600, eid="9")
    b["picks"]["lean"] = dict(b["picks"]["lean"], market="Total", side="over", line=220.5, label="Over 220.5")
    R.record_analysis(b, now=NOW + 600)
    rows = R.game_rows("nba", "9")
    assert len(rows) == 1 and rows[0]["type"] == "main"
    R.record_analysis(_a("inclinacion", NOW + 2 * 3600, eid="10"), now=NOW)
    assert R.summary()["total"] == 1                       # la inclinación no cuenta en el récord
    assert R.summary(tier="inclinacion")["total"] == 1 and R.summary(tier="all")["total"] == 2

def test_futbol_sin_modelo_en_lado_y_sin_duplicar_menos_medio():
    from server.market import nv_of
    pin = dict(id="pin", name="Pinnacle", kind="sharp", ml=dict(home=-120, draw=260, away=330),
               spread=dict(home=dict(line=-0.5, price=-120), away=dict(line=0.5, price=100)))
    mk = dict(books=[pin], sharp_nv=nv_of(pin))
    ml = _c("ML", "home", -120, 0.60, 0.50)
    sp = _c("Spread", "home", -120, 0.60, 0.50, line=-0.5)
    tot = _c("Total", "under", -110, 0.56, 0.52, line=2.5)
    cands = [ml, sp, tot]
    M.reprice(cands, mk, "futbol")
    assert sp not in cands and ml in cands                        # −0.5 = ganador: queda uno solo
    assert abs(ml["p_final"] - ml["p_nv"]) < 1e-9                 # fútbol: sin peso del modelo en el lado
    assert ml.get("p_draw") and 0.2 < ml["p_draw"] < 0.3
    from server import explain as EX
    w = EX.explain(dict(ml, book="Pinnacle", nv_src="Pinnacle"), {}, {}, "inclinacion")
    assert any("empatan" in x["t"] for x in w)

# ---- público / sharp
def test_contra_el_publico_no_se_publica_y_se_explica():
    c = dict(_c(price=-110), ev=3.0, **CUMPLE); c["signals"] = dict(tickets=28, money=40)
    an = Q.panel(dict(market={}), c, None)
    pub = next(x for x in an["signals"] if x["key"] == "publico")
    assert pub["verdict"] == "en_contra"
    why = Q.publish_reason(c, an, dict(level="Alta"), "PICK", {})
    assert why and "contra el público" in why
    c2 = dict(c, signals=dict(tickets=55, money=60)); an2 = Q.panel(dict(market={}), c2, None)
    assert Q.publish_reason(c2, an2, dict(level="Alta"), "PICK", {}) is None

def test_steam_en_movimientos():
    from server import movimientos as MV
    pts = [dict(ts=0, line=None, nv=0.50), dict(ts=1800, line=None, nv=0.515), dict(ts=3000, line=None, nv=0.53), dict(ts=9000, line=None, nv=0.535)]
    st = MV._steam(pts)
    assert st and st["pp"] == 3.0 and st["minutes"] == 50
    assert MV._steam([dict(ts=0, line=None, nv=0.5), dict(ts=7200, line=None, nv=0.53)]) is None   # lento: no es steam
