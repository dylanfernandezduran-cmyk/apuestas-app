"""Casinos MX vía OddsPapi: lectura de la respuesta real (estructura del sondeo del 25-dic-2026) y comparación estricta."""
import json, sqlite3, time
import pytest
from server import momios_mx as M, history


def _fx(book, price_home, price_away, hcap_mid="11431", h=-6.5, ml=(1.5, 2.6), total=(1.9, 1.9), tid=132):
    """Fixture mínimo con los ids reales del catálogo: 11431/11430 = hándicap NBA −6.5 (incl. tiempo extra)."""
    cat = M.catalog()
    ml_id = next(k for k, v in cat.items() if v[0] == "nba" and v[1] == "moneyline" and v[2] == "result")
    sp_id = next(k for k, v in cat.items() if v[0] == "nba" and v[1] == "spreads" and v[2] == "result" and v[3] == h)
    to_id = next(k for k, v in cat.items() if v[0] == "nba" and v[1] == "totals" and v[2] == "result" and v[3] == 221.5)
    def oc(mid, prices):
        outs = list(cat[mid][4].keys())
        return {"marketActive": True, "outcomes": {o: {"players": {"0": {"active": True, "price": p, "priceAmerican": "x", "changedAt": "2026-12-25T10:00:00Z"}}} for o, p in zip(outs, prices)}}
    return {"fixtureId": "fx1", "tournamentId": tid, "startTime": "2099-12-25T19:30:00.000Z", "participant1Name": "Boston Celtics", "participant2Name": "Miami Heat",
            "bookmakerOdds": {book: {"bookmakerIsActive": True, "fixturePath": "https://x", "suspended": False,
                                     "markets": {ml_id: oc(ml_id, ml), sp_id: oc(sp_id, (price_home, price_away)), to_id: oc(to_id, total)}}}}


@pytest.fixture
def db(tmp_path, monkeypatch):
    c = sqlite3.connect(tmp_path / "t.db", check_same_thread=False)
    monkeypatch.setattr(history, "_open", lambda: c)
    return c


def test_lectura_participante1_es_local_y_lineas_por_lado():
    rows = M.parse([_fx("winpot.mx", 1.833, 1.833)], "winpot.mx")
    sp = {r["selection"]: r for r in rows if r["market"] == "spread"}
    assert sp["home"]["line"] == -6.5 and sp["away"]["line"] == 6.5
    assert sp["home"]["home_team"] == "Boston Celtics" and sp["home"]["away_team"] == "Miami Heat"
    assert {r["selection"] for r in rows if r["market"] == "total"} == {"over", "under"}
    assert all(r["period"].startswith("partido") for r in rows)


def test_comparacion_exacta_y_ev(db):
    now = time.time()
    M.save(M.parse([_fx("winpot.mx", 2.10, 1.75)], "winpot.mx", now), now)
    M.save(M.parse([_fx("pinnacle", 1.95, 1.95)], "pinnacle", now), now)     # justo 50/50
    rows = {(r["market"], r["selection"]): r for r in M.compare(now)}
    h = rows[("spread", "home")]
    assert h["fair_p"] == 0.5 and h["ev"] == 5.0 and h["valor"] is True        # 0.5 × 2.10 − 1 = +5 %
    assert rows[("spread", "away")]["ev"] == -12.5 and rows[("spread", "away")]["valor"] is False


def test_sin_pareja_exacta_no_hay_ev(db):
    now = time.time()
    M.save(M.parse([_fx("winpot.mx", 2.10, 1.75, h=-6.5)], "winpot.mx", now), now)
    M.save(M.parse([_fx("pinnacle", 1.95, 1.95, h=-7.0)], "pinnacle", now), now)   # otra línea: no se compara
    r = next(x for x in M.compare(now) if x["market"] == "spread" and x["selection"] == "home")
    assert r["ev"] is None and r["fair_p"] is None and "no ofrece exactamente" in r["why"]


def test_precio_viejo_no_es_valor(db):
    now = time.time()
    M.save(M.parse([_fx("winpot.mx", 2.10, 1.75)], "winpot.mx", now - 5 * 3600), now - 5 * 3600)
    M.save(M.parse([_fx("pinnacle", 1.95, 1.95)], "pinnacle", now), now)
    r = next(x for x in M.compare(now) if x["market"] == "spread" and x["selection"] == "home")
    assert r["stale"] and not r["valor"]


def test_cuota_minima_160(db):
    now = time.time()
    M.save(M.parse([_fx("winpot.mx", 1.833, 1.833, ml=(1.55, 2.8))], "winpot.mx", now), now)
    M.save(M.parse([_fx("pinnacle", 1.95, 1.95, ml=(1.45, 3.0))], "pinnacle", now), now)
    r = next(x for x in M.compare(now) if x["market"] == "ml" and x["selection"] == "home")
    assert r["ev"] is not None and r["ev"] > 2 and r["valor"] is False           # EV positivo pero momio < 1.60


def test_historial_de_movimiento(db):
    t0 = time.time()
    M.save(M.parse([_fx("winpot.mx", 2.0, 1.8)], "winpot.mx", t0), t0)
    M.save(M.parse([_fx("winpot.mx", 2.2, 1.7)], "winpot.mx", t0 + 60), t0 + 60)
    r = next(x for x in M.compare(t0 + 61) if x["market"] == "spread" and x["selection"] == "home")
    assert r["opening"] == 2.0 and r["price"] == 2.2 and r["changes"] == 1 and r["high"] == 2.2


def test_caliente_restringido_y_sin_llave(db, monkeypatch):
    monkeypatch.delenv("ODDSPAPI_KEY", raising=False)
    h = M.health()
    est = {c["slug"]: c["estado"] for c in h["casas"]}
    assert est["caliente"] == "ACCESO RESTRINGIDO" and est["winpot.mx"] == "SIN LLAVE"
    assert M.refresh(force=True)["estado"] == "SIN LLAVE"


def test_ev_enorme_se_marca_revisar_no_valor(db):
    now = time.time()
    M.save(M.parse([_fx("winpot.mx", 2.60, 1.40)], "winpot.mx", now), now)
    M.save(M.parse([_fx("pinnacle", 1.95, 1.95)], "pinnacle", now), now)
    r = next(x for x in M.compare(now) if x["market"] == "spread" and x["selection"] == "home")
    assert r["ev"] == 30.0 and r["revisar"] and not r["valor"]


def test_movimiento_en_lo_destacado(db):
    t0 = time.time()
    M.save(M.parse([_fx("winpot.mx", 2.05, 1.8)], "winpot.mx", t0), t0)
    M.save(M.parse([_fx("winpot.mx", 2.10, 1.75)], "winpot.mx", t0 + 60), t0 + 60)
    M.save(M.parse([_fx("pinnacle", 1.95, 1.95)], "pinnacle", t0 + 60), t0 + 60)
    r = next(x for x in M.compare(t0 + 61) if x["market"] == "spread" and x["selection"] == "home")
    assert r["valor"] and [p for _, p in r["hist"]] == [2.05, 2.10] and len(r["hist_pin"]) == 1
