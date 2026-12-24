"""Escáner y Mejores precios: un precio viejo o que nadie más respalda no se anuncia como valor; los nombres de casa salen de una sola lista."""
import sqlite3, time
import pytest
from server import cuotas_ext as CX, escaner as ESC, history, lineas as LN, movimientos as MV, precios as PR, proveedores as PV
from server.market import AN_BOOKS, BOOK_NAMES

NOW = 1_800_000_000


@pytest.fixture
def db(tmp_path, monkeypatch):
    monkeypatch.setenv("APUESTAS_DB", str(tmp_path / "h.db"))
    monkeypatch.setattr(history, "_conn", None); monkeypatch.setattr(history, "_last_line", {}); monkeypatch.setattr(history, "_last_split", {})
    monkeypatch.setattr(CX, "_last", {}); monkeypatch.setattr(CX, "_seeded", set())
    c = history._open(); CX._c()
    c.execute("CREATE TABLE IF NOT EXISTS predictions(league,eid,sport,start_ts,home,away)")
    yield c
    c.close()


def linea(c, book, side, price, ts, mk="ml", line=None):
    c.execute("INSERT INTO lines VALUES('nba','1',?,?,?,?,?,?)", (ts, book, mk, side, line, price))


def ext(c, book, price, ts, side="home", prov="propline"):
    c.execute("INSERT INTO ext_odds VALUES(?,'nba','1',?,'ml',?,NULL,?,?)", (prov, book, side, price, ts))


def base(c, ts=NOW - 600):
    for sd in ("home", "away"): linea(c, "pin", sd, -105, ts)


def local(c):
    r = [o for o in PR.game_prices(c, "nba", "1", "nba", NOW) if o["side"] == "home"]
    return r[0] if r else None


def test_precio_de_hace_tres_dias_no_cuenta(db):
    base(db); linea(db, "an69", "home", -110, NOW - 300); ext(db, "draftkings", 2.4, NOW - 3 * 86400, prov="theoddsapi")
    o = local(db)
    assert o["best"]["book"] == "FanDuel" and o["status"] == "sin_valor" and all("Odds API" not in b["book"] for b in o["books"])


def test_precio_sin_cambios_pero_visto_hoy_si_cuenta(db):
    base(db, NOW - 9 * 3600); ext(db, "fanduel", 2.1, NOW - 9 * 3600)
    assert local(db) is None                                   # sin registro de vista: 9 h es viejo
    history.mark_seen(db, "lines", [("nba", "1", "pin", "ml", s, None) for s in ("home", "away")], NOW - 300)
    assert local(db) is None                                   # Pinnacle vigente, pero la casa no
    history.mark_seen(db, "propline", [("nba", "1", "fanduel", "ml", "home", None)], NOW - 1200)
    o = local(db)
    assert o["best"]["book"] == "FanDuel (PropLine)" and o["best"]["age_min"] == 20 and o["pin_age_min"] == 5


def test_sin_pinnacle_vigente_no_hay_precio_justo(db):
    base(db, NOW - 3 * 3600); linea(db, "an69", "home", 110, NOW - 60)
    assert local(db) is None


def test_casa_sola_muy_arriba_queda_por_confirmar(db):
    base(db)
    for b, p in (("mozzart", 2.4), ("a", 2.02), ("b", 2.0), ("c", 1.98), ("d", 1.95)): ext(db, b, p, NOW - 60)
    o = local(db)
    assert o["best"]["book"] == "a (PropLine)" and [x["book"] for x in o["por_confirmar"]] == ["mozzart (PropLine)"]
    assert all(x["book"] != "mozzart (PropLine)" for x in o["books"])


def test_el_respaldo_lo_decide_el_contrato():
    """La pantalla usaba 5 % y cinco casas; el contrato que aprueba los picks, 3 % y tres. Ahora es la misma función."""
    B = lambda *x: [dict(book=b, price=p, ev=0) for b, p in x]
    ok, dud, r = PR._separar(B(("x", 140), ("y", 136), ("a", 102), ("b", 100)))
    assert ok[0]["book"] == "x" and dud == [] and r
    ok, dud, r = PR._separar(B(("DraftKings (The Odds API)", 140), ("DraftKings", 138), ("a", 102), ("b", 100), ("c", -102)))
    assert ok[0]["book"] == "a" and len(dud) == 2 and r       # la misma casa por dos fuentes no se respalda sola
    ok, dud, r = PR._separar(B(("x", 110), ("a", 102), ("b", 100), ("c", -102)))
    assert [x["book"] for x in dud] == ["x"] and ok[0]["book"] == "a"      # 4 % arriba: antes pasaba como valor
    assert PR._separar(B(("x", 104), ("a", 102)))[2] is False              # dos casas no bastan


def test_con_valor_exige_los_candados_de_precio_del_contrato(db):
    base(db)
    for b, p in (("a", 2.10), ("b", 2.09), ("c", 2.05)): ext(db, b, p, NOW - 60)
    o = local(db); assert o["status"] == "valor" and o["falta"] is None
    db.execute("DELETE FROM ext_odds WHERE book IN ('b','c')"); o = local(db)
    assert o["status"] == "confirmar" and "respalda" in o["falta"]
    db.execute("UPDATE ext_odds SET ts=?", (NOW - 100 * 60,)); assert local(db) is None      # más de 90 min: no se usa


def test_cuota_baja_o_movimiento_en_contra_no_es_valor():
    b = lambda p: dict(price=p, book="a")
    assert "1.60" in PR._falta(b(-170), True, None) and PR._falta(b(-160), True, None) is None
    assert "en contra" in PR._falta(b(110), True, -2.4) and PR._falta(b(110), True, -1.0) is None


def test_seen_una_fila_por_precio_y_se_limpia(db):
    r = [("nba", "1", "fanduel", "ml", "home", None), ("nba", "1", "fanduel", "q1:ml", "home", None)]
    assert history.mark_seen(db, "propline", r, NOW) == 1      # periodos no: no los usa el comparador
    history.mark_seen(db, "propline", r, NOW + 60); history.mark_seen(db, "propline", r, NOW - 60)
    assert db.execute("SELECT COUNT(*), MAX(ts) FROM seen").fetchone() == (1, NOW + 60)
    db.commit(); history._conn = None
    assert history._open().execute("SELECT COUNT(*) FROM seen").fetchone()[0] in (0, 1)


def test_record_anota_lo_visto_aunque_no_cambie(db):
    b = [dict(id="an69", ml=dict(home=-110, away=-110))]
    history.record("nba", "1", b, {}, ts=NOW - 7200); history.record("nba", "1", b, {}, ts=NOW)
    assert db.execute("SELECT COUNT(*) FROM lines").fetchone()[0] == 2
    assert {r[0] for r in db.execute("SELECT ts FROM seen")} == {NOW}


def test_nombres_de_casa_unicos(db):
    assert ESC.BOOK_NAMES is BOOK_NAMES and BOOK_NAMES["an71"] == "BetRivers" and BOOK_NAMES["an2988"] == "Fanatics"
    for k, (n, kind) in AN_BOOKS.items():
        if kind == "book": assert MV.BOOK_NAMES[f"an{k}"] == PR.BOOKS[f"an{k}"] == n
    for k, v in CX.AN_OF.items(): assert BOOK_NAMES[v].lower().replace(" ", "") == k


def test_alertas_con_nombre_y_sin_consenso():
    t = NOW - 3600
    serie = lambda a, z: dict(home=[[t, None, a], [NOW, None, z]])
    al = LN.detect(dict(lines=dict(ml=dict(pin=serie(120, -120), an68=serie(118, -118), an69=serie(119, -121), an71=serie(120, 119), an15=serie(120, 130))), splits={}))
    assert al and [x["book"] for x in al[0]["laggards"]] == ["BetRivers"]


def test_extra_record_en_vivo(db):
    from server import mercados as MK
    MK._ensure()
    for i, (st, pr) in enumerate((("GANADO", 150), ("PERDIDO", -110), ("PERDIDO", 100), ("PUSH", 100))):
        db.execute("INSERT INTO extra_picks(league,eid,start_ts,code,mkt,sel,label,price,book,p_fair,ev,units,created_at,status) VALUES('nba',?,?, 'h1','ml','home','x',?,'FanDuel',0.5,3,1,0,?)", (str(i), NOW, pr, st))
    assert ESC._record_extra(db) == "mercados extra: 1-2, −0.5u"


def test_proveedor_sin_creditos_no_sale_como_activo(db, monkeypatch):
    CX._meta("theoddsapi:remaining", 20.0); assert CX.sin_creditos("theoddsapi")
    CX._meta("theoddsapi:remaining", 23.0); assert not CX.sin_creditos("theoddsapi")
    monkeypatch.setattr(PV, "has_key", lambda k: True)
    st, nota = PV._state(dict(key="X"), dict(ok=1, fail=0, last_ok=NOW, last_err=None), dict(last_ok=NOW), NOW, dict(sin_creditos=True))
    assert st == "sin_cupo" and "agotados" in nota


def test_escaner_dice_la_antiguedad_del_precio_registrado(db):
    """Props y mercados extra guardan el precio de cuando se registraron: la fila lleva cuántos minutos hace."""
    now = 1_800_000_000
    with history._lock:
        c = history._open()
        c.execute("CREATE TABLE IF NOT EXISTS prop_picks(league TEXT, eid TEXT, player TEXT, team TEXT, label TEXT, side TEXT, line REAL, price INTEGER, "
                  "book TEXT, p_pin REAL, ev REAL, start_ts INTEGER, home TEXT, away TEXT, created_at INTEGER, status TEXT)")
        c.execute("INSERT INTO prop_picks(league,eid,player,team,label,side,line,price,book,p_pin,ev,start_ts,home,away,created_at,status) "
                  "VALUES('nba','1','Jugador','DEN','Puntos','over',15.5,-110,'DraftKings',0.53,2.1,?,'A','B',?,'PENDIENTE')", (now + 3600, now - 8 * 3600))
        c.commit()
    r = [x for x in ESC.build(now)["rows"] if x["tipo"] == "prop"]
    assert [x["reg_min"] for x in r] == [480]
    assert ESC._hace(now, None) is None and ESC._hace(now, now + 60) == 0
