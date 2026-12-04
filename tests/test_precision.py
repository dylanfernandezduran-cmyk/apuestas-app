"""Precisión (dic-2026): base Pinnacle sin vig, mejor cuota entre casas, candados de precio, pick congelado y CLV."""
from server import model as M, quality as Q, record as R
from server.odds import am_to_prob

def _mk(pin_home=-120, pin_away=+100, dk_home=-105, dk_away=-115, spread_line=-3.5):
    pin = dict(id="pin", name="Pinnacle", kind="sharp", ml=dict(home=pin_home, away=pin_away),
               spread=dict(home=dict(line=spread_line, price=-110), away=dict(line=-spread_line, price=-110)))
    dk = dict(id="dk", name="DraftKings", kind="book", ml=dict(home=dk_home, away=dk_away),
              spread=dict(home=dict(line=spread_line, price=-102), away=dict(line=-spread_line, price=-118)))
    cons = dict(id="cons", name="Consenso", kind="consensus", ml=dict(home=-130, away=+110))
    from server.market import nv_of
    return dict(books=[pin, dk, cons], sharp_nv=nv_of(pin))

def _c(market="ML", side="home", price=-130, p_model=0.60, p_nv=0.55, line=None, w=0.5):
    return M._cand(market, side, f"x {side}", price, p_model, p_nv, w, line=line)

def test_reprice_usa_pinnacle_y_mejor_cuota():
    mk = _mk()
    c = _c()
    M.reprice([c], mk)
    a, b = am_to_prob(-120), am_to_prob(100)
    pin = a / (a + b)
    assert abs(c["p_nv"] - pin) < 1e-9 and c["nv_src"] == "Pinnacle"
    assert c["price"] == -105 and c["book"] == "DraftKings"          # mejor que el −120 de Pinnacle
    # modelo 60% recortado a pin + 3 pp, mezcla w = 0.5
    assert abs(c["p_final"] - (0.5 * (pin + 0.03) + 0.5 * pin)) < 1e-9
    assert c["status"] == M.status_for(c["edge"], c["ev"])

def test_reprice_spread_solo_con_la_misma_linea():
    mk = _mk(spread_line=-3.5)
    same = _c("Spread", "home", -110, 0.52, 0.50, line=-3.5)
    other = _c("Spread", "home", -110, 0.52, 0.50, line=-2.5)
    M.reprice([same, other], mk)
    assert same["nv_src"] == "Pinnacle" and abs(same["p_nv"] - 0.5) < 1e-9 and same["price"] == -102
    assert other["nv_src"] == "mercado" and other["price"] == -110 and abs(other["p_nv"] - 0.5) < 1e-9   # Pinnacle no tiene −2.5: referencia anterior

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
    c = _c(price=-110); c["ev"] = 3.0
    ok = dict(n_present=6, n_agree=6)
    assert Q.publish_reason(c, ok, dict(level="Alta"), "PICK", dict(key_doubt=True, key_doubt_names=["J. Doe (Questionable)"])).startswith("jugador clave en duda")
    assert Q.publish_reason(c, ok, dict(level="Alta"), "PICK", dict(critical_missing="abridor de MLB sin confirmar")) == "abridor de MLB sin confirmar"
    assert Q.publish_reason(c, ok, dict(level="Alta"), "PICK", {}) is None

def test_no_se_registran_resultados_sin_modelo(db):
    a = analysis()
    a["probs"]["markets"].append(dict(key="sspread", title="Hándicap de sets", unit=None, outcomes=[dict(key="sspread.home", side="home", p_model=None, p_final=None, p_nv=.6, p_pin=.6, edge=None, best=dict(price=-150, book="Pinnacle"), clipped=False, label="Utah -1.5 sets", line=-1.5)]))
    R.record_analysis(a, now=NOW)
    assert all(r["basis"] == "modelo" and r["market"] != "sspread" for r in R.game_rows("nba", "1"))
