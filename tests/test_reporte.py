"""Motor de decisión: APOSTAR / ESPERAR / PASS con cuota mínima, filtros probados e historial del segmento."""
from server import reporte as R, quality as Q


def _out(cands, league="nba"):
    return dict(game=dict(league=league, id="1", home=dict(name="Home"), away=dict(name="Away")), picks=dict(candidates=cands), odds={}, pred=None)


def _c(label, ev_pin, p_nv, price=-110, market="Spread", side="home", book_real=True):
    return dict(label=label, market=market, side=side, price=price, book="BetMGM", ev_pin=ev_pin, p_nv=p_nv, p_final=p_nv, book_real=book_real)


def _patch(monkeypatch, against=None, seg="probado"):
    monkeypatch.setattr(Q, "panel", lambda out, c, pred: dict(signals=[dict(key="movimiento", verdict="en_contra" if against and c["label"] in against else "a_favor")]))
    monkeypatch.setattr(R, "seg_view", lambda k: dict(record="60-40", n=100, units=(8.0 if seg != "negativo" else -9.0), roi=8.0, estado=seg))
    monkeypatch.setattr(R, "_recorded_options", lambda lg, eid: [])


def test_apostar_cuando_hay_valor_real(monkeypatch):
    _patch(monkeypatch)
    r = R.build(_out([_c("Home -3", 3.1, 0.54), _c("Away +3", -6.0, 0.46, side="away")]))
    assert r["verdict"] == "APOSTAR" and r["best"]["label"] == "Home -3" and r["best"]["min_price"] is not None


def test_valor_contra_el_mercado_no_se_apuesta(monkeypatch):
    _patch(monkeypatch, against={"Home -3"})
    r = R.build(_out([_c("Home -3", 5.0, 0.55), _c("Away +3", -1.5, 0.51, side="away")]))
    assert r["verdict"] in ("ESPERAR", "PASS") and r["best"]["label"] == "Away +3"
    assert any(a["label"] == "Home -3" for a in r["avoid"])


def test_esperar_da_cuota_minima(monkeypatch):
    _patch(monkeypatch)
    r = R.build(_out([_c("Home -3", 0.5, 0.52)]))
    assert r["verdict"] == "ESPERAR" and r["best"]["min_price"] == R.dec_am((1.02) / 0.52)


def test_segmento_negativo_no_se_apuesta(monkeypatch):
    _patch(monkeypatch, seg="negativo")
    r = R.build(_out([_c("Home -3", 6.0, 0.55)]))
    assert r["verdict"] != "APOSTAR"


def test_futbol_exige_mas_valor():
    assert R.need_ev("eng.1", "ML", "home") == 4.0 and R.need_ev("nba", "Spread", "home") == 2.0
    assert R.need_ev("nba", "Total", "under") == 1.5


def test_sin_momios_es_pass(monkeypatch):
    _patch(monkeypatch)
    assert R.build(_out([]))["verdict"] == "PASS"


def _mx(monkeypatch, books, age_s=600):
    import time
    from server import mascasas as MC
    monkeypatch.setattr(MC, "snapshot", lambda lg, eid, max_age_h=36, now=None: (books, time.time() - age_s))


def test_casa_de_mexico_con_valor_pide_confirmar(monkeypatch):
    _patch(monkeypatch)
    # EE. UU. no llega (-1.0%), pero Betano MX paga 1.95 con prob. justa 0.55 -> +7.25% (exige 4% en fútbol)
    _mx(monkeypatch, {"pinnacle": {"home": 1.75, "draw": 4.0, "away": 5.0}, "betano.mx": {"home": 1.95, "draw": 3.5, "away": 4.4},
                      "bet365.de": {"home": 2.30, "draw": 3.0, "away": 4.0}})
    r = R.build(_out([_c("Home ML", -1.0, 0.55, price=-125, market="ML")], league="eng.1"))
    assert r["verdict"] == "ESPERAR" and "Betano MX" in r["title"] and "confirma" in r["title"]      # una sola casa sin respaldo no aprueba
    assert r["best"]["mx"]["book"] == "betano.mx"          # bet365.de paga más, pero no es una casa de México
    assert r["mx"]["n_mx"] == 1


def test_foto_vieja_de_mexico_no_da_apostar(monkeypatch):
    _patch(monkeypatch)
    _mx(monkeypatch, {"pinnacle": {"home": 1.75, "draw": 4.0, "away": 5.0}, "betano.mx": {"home": 1.95, "draw": 3.5, "away": 4.4}}, age_s=8 * 3600)
    r = R.build(_out([_c("Home ML", -1.0, 0.55, price=-125, market="ML")], league="eng.1"))
    assert r["verdict"] != "APOSTAR" and "foto vieja" in r["summary"]


def test_sin_foto_no_cambia_nada(monkeypatch):
    _patch(monkeypatch)
    from server import mascasas as MC
    monkeypatch.setattr(MC, "snapshot", lambda *a, **k: None)
    r = R.build(_out([_c("Home ML", -1.0, 0.55, price=-125, market="ML")], league="eng.1"))
    assert r["mx"] is None and r["verdict"] in ("ESPERAR", "PASS")


def test_record_drawdown(tmp_path, monkeypatch):
    monkeypatch.setenv("APUESTAS_DB", str(tmp_path / "h.db"))
    from server import history, record as RC
    history._conn = None; history._last_line.clear(); history._last_split.clear()
    RC._ready = False
    with history._lock: c = RC._c()
    for i, st in enumerate(["GANADO", "PERDIDO", "PERDIDO", "PERDIDO", "GANADO"]):
        c.execute("INSERT INTO picks(sport, league, eid, start_ts, market, selection, odds, status, created_at, tier) VALUES('nba','nba',?,?, 'ml','home',100,?,?, 'valor')",
                  (str(i), 1000 + i, st, 1000 + i))
    c.commit()
    s = RC.summary(tier="valor")
    assert s["max_dd"] == 3.0 and s["cur_dd"] == 2.0
