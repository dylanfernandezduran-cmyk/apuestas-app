"""Almacenamiento: revisión de integridad, archivo + compactación sin perder datos, poda de respaldos, CLV sin -999,
filtro de líneas principales de PropLine."""
import json
import os
import sqlite3

from server import almacen as A
from server import history, mantenimiento


def _db(p):
    c = sqlite3.connect(p)
    c.execute("CREATE TABLE picks(id INTEGER PRIMARY KEY, x)")
    c.execute("CREATE TABLE predictions(id INTEGER PRIMARY KEY)")
    c.execute("CREATE TABLE lines(league,eid,ts,book,market,side,line,price)")
    rows = []
    for eid, t0 in (("1", 1000), ("2", 10**9)):            # evento 1 viejo, evento 2 reciente
        for i in range(5):
            for book in ("pin", "an15"):
                rows.append(("nba", eid, t0 + i, book, "total", "over", 220.5, -110 - i))
    c.executemany("INSERT INTO lines VALUES(?,?,?,?,?,?,?,?)", rows)
    c.executemany("INSERT INTO picks(x) VALUES(?)", [(i,) for i in range(3)])
    c.commit(); c.close()


def test_check_detects_lost_protected_rows(tmp_path):
    p = str(tmp_path / "h.db"); _db(p)
    r0 = A.check(p)
    assert r0["ok"] and r0["conteos"]["picks"] == 3
    c = sqlite3.connect(p); c.execute("DELETE FROM picks WHERE id=1"); c.commit(); c.close()
    r1 = A.check(p, r0["conteos"])
    assert not r1["ok"] and any("picks perdió 1" in e for e in r1["errores"])


def test_check_rejects_unregistered_big_drop_but_accepts_allowed(tmp_path):
    p = str(tmp_path / "h.db"); _db(p)
    prev = A.check(p)["conteos"]
    c = sqlite3.connect(p); c.execute("DELETE FROM lines WHERE book='an15'"); c.commit(); c.close()
    assert not A.check(p, prev)["ok"]
    assert A.check(p, prev, {"lines": 10})["ok"]


def test_check_corrupt_file(tmp_path):
    p = tmp_path / "h.db"; p.write_bytes(b"SQLite format 3\x00" + b"\x00" * 8000)
    assert not A.check(str(p))["ok"]


def test_archive_then_compact_keeps_open_close_and_pinnacle(tmp_path):
    p = str(tmp_path / "h.db"); _db(p); d = str(tmp_path / "arch")
    man = A.archivar(p, d, dias=30, now=10**9 + 100)
    assert man["tablas"]["lines"]["filas"] == 5 and man["tablas"]["lines"]["eventos"] == [["nba", "1"]]
    out = A.compactar(p, d)
    assert out == {"lines": 3}
    c = sqlite3.connect(p)
    assert [r[0] for r in c.execute("SELECT price FROM lines WHERE eid='1' AND book='an15' ORDER BY ts")] == [-110, -114]   # apertura y cierre
    assert c.execute("SELECT COUNT(*) FROM lines WHERE book='pin'").fetchone()[0] == 10                                  # Pinnacle intacto
    assert c.execute("SELECT COUNT(*) FROM lines WHERE eid='2'").fetchone()[0] == 10                                     # reciente intacto
    a = sqlite3.connect(os.path.join(d, man["archivos"][0]))
    assert a.execute("SELECT COUNT(*) FROM lines").fetchone()[0] == 5                                                     # historial completo archivado
    # repetir no duplica el archivo ni borra más
    A.archivar(p, d, dias=30, now=10**9 + 100)
    assert a.execute("SELECT COUNT(*) FROM lines").fetchone()[0] == 5


def test_compact_skips_event_if_archive_incomplete(tmp_path):
    p = str(tmp_path / "h.db"); _db(p); d = str(tmp_path / "arch")
    man = A.archivar(p, d, dias=30, now=10**9 + 100)
    a = sqlite3.connect(os.path.join(d, man["archivos"][0])); a.execute("DELETE FROM lines WHERE ts=1002"); a.commit(); a.close()
    out = A.compactar(p, d)
    assert out == {"lines": 0, "lines:omitidos": 1}
    assert sqlite3.connect(p).execute("SELECT COUNT(*) FROM lines").fetchone()[0] == 20


def test_backup_roundtrip_and_verify(tmp_path):
    p = str(tmp_path / "h.db"); _db(p)
    f = str(tmp_path / "nrnm-2026-12-22.db.gz")
    assert A.respaldo(p, f) > 0
    r = A.verificar(f)
    assert r["ok"] and r["conteos"]["lines"] == 20
    open(f, "r+b").write(b"\x00" * 50)
    assert not A.verificar(f)["ok"]


def test_prune_keeps_recent_and_monthly():
    names = [f"nrnm-2026-{m:02d}-{d:02d}.db.gz" for m in (10, 11, 12) for d in range(1, 29)]
    drop = set(A.podar(names, keep_daily=14, keep_months=12))
    keep = set(names) - drop
    assert len([n for n in keep if n.startswith("nrnm-2026-12")]) == 15      # 14 recientes + el 1 de diciembre
    assert {"nrnm-2026-10-01.db.gz", "nrnm-2026-11-01.db.gz"} <= keep
    assert "nrnm-2026-11-02.db.gz" in drop


def test_dedupe_ext_odds_with_alternate_lines(tmp_path, monkeypatch):
    db = tmp_path / "m.db"
    c = sqlite3.connect(db)
    c.execute("CREATE TABLE prop_odds(league,eid,src,book,player,pkey,aid,key,side,line,price,ts)")
    c.execute("CREATE TABLE ext_odds(provider,league,eid,book,market,side,line,price,ts)")
    # dos líneas alternas intercaladas, sin cambios de precio: antes no se borraba ninguna
    rows = [(ln, 1.9, t) for t in (1, 2, 3) for ln in (220.5, 221.5)]
    c.executemany("INSERT INTO ext_odds VALUES('pl','nba','1','fd','total','over',?,?,?)", rows)
    c.commit()
    monkeypatch.setattr(history, "_open", lambda: sqlite3.connect(db))
    allow = tmp_path / "allow.json"; monkeypatch.setenv("ALMACEN_ALLOW", str(allow))
    assert mantenimiento.run(vacuum_min=10**9)["ext_odds"] == 4
    assert json.load(open(allow))["ext_odds:dedupe"] == 4


def test_propline_main_lines_only():
    from server.cuotas_ext import main_lines, main_prop_lines
    rows = [dict(book="fd", market="total", side=s, line=ln, price=p) for ln, po, pu in
            ((219.5, 1.70, 2.20), (220.5, 1.91, 1.91), (221.5, 2.10, 1.75), (225.5, 3.0, 1.35)) for s, p in (("over", po), ("under", pu))]
    rows.append(dict(book="fd", market="ml", side="home", line=None, price=1.5))
    kept = main_lines(rows, {("total", "over"): {225.5}})
    assert sorted({(r["line"]) for r in kept if r["line"]}) == [220.5, 225.5]
    assert any(r["market"] == "ml" for r in kept)
    pr = [dict(book="dk", player="Ana B", key="pts", side=s, line=ln, price=p) for ln, po, pu in
          ((18.5, -160, 130), (20.5, -110, -110), (22.5, 140, -170)) for s, p in (("over", po), ("under", pu))]
    assert {r["line"] for r in main_prop_lines(pr)} == {20.5}


def test_clv_sentinel_migrated_to_null(tmp_path, monkeypatch):
    from server import record as R
    db = tmp_path / "r.db"
    monkeypatch.setattr(history, "_open", lambda: sqlite3.connect(db))
    monkeypatch.setattr(R, "_ready", False, raising=False)
    c = R._c()
    c.execute("INSERT INTO picks(sport,league,eid,start_ts,market,selection,odds,status,graded_at,clv,tier,book,basis) "
              "VALUES('nba','nba','1',1,'ml','home',-110,'GANADO',2,-999,'valor','Pinnacle','modelo')")
    c.execute("INSERT INTO picks(sport,league,eid,start_ts,market,selection,odds,status,graded_at,clv,tier,book,basis) "
              "VALUES('nba','nba','2',1,'ml','home',-110,'PERDIDO',2,1.5,'valor','Pinnacle','modelo')")
    c.commit()
    monkeypatch.setattr(R, "_ready", False, raising=False)
    c = R._c()
    assert c.execute("SELECT COUNT(*) FROM picks WHERE clv<-900").fetchone()[0] == 0
    assert c.execute("SELECT clv_status FROM picks WHERE eid='1'").fetchone()[0] == "sin_cierre"
    s = R.summary(tier="valor")
    assert s["clv_avg"] == 1.5 and s["clv_n"] == 1
    b = R.clv_breakdown()
    assert b["total"]["n"] == 1 and b["sin_dato"] == {"sin_cierre": 1}
    assert b["casa"][0]["grupo"] == "Pinnacle"


# ---------- cuotas de props y de proveedores: archivo por corrida y salida de la base
def _cuotas(p, t0):
    c = sqlite3.connect(p)
    c.execute("CREATE TABLE prop_odds(league TEXT, eid TEXT, src TEXT, book TEXT, player TEXT, pkey TEXT, aid TEXT, key TEXT, side TEXT, line REAL, price INTEGER, ts INTEGER)")
    c.execute("CREATE TABLE ext_odds(provider TEXT, league TEXT, eid TEXT, book TEXT, market TEXT, side TEXT, line REAL, price INTEGER, ts INTEGER)")
    try: c.execute("ALTER TABLE picks ADD COLUMN league TEXT"); c.execute("ALTER TABLE picks ADD COLUMN eid TEXT"); c.execute("ALTER TABLE picks ADD COLUMN book TEXT")
    except sqlite3.OperationalError: pass
    for src in ("propline", "pinnacle"):
        c.executemany("INSERT INTO prop_odds VALUES('nba','9',?,'x','J','j','1','pts','over',20.5,?,?)", [(src, -110 - i, t0 + i) for i in range(6)])
    for e in ("9", "8"): c.executemany("INSERT INTO ext_odds VALUES('propline','nba',?,'betmgm','ml','home',NULL,?,?)", [(e, -120 - i, t0 + i) for i in range(6)])
    c.execute("UPDATE picks SET league='nba', eid='8', book='BetMGM' WHERE id=1"); c.commit(); c.close()


def _noche(p, d, now):
    man = A.archivar(p, d, now=now); json.dump(man, open(os.path.join(d, "manifest.json"), "w")); return man, A.compactar(p, d)


def test_cuotas_de_props_salen_de_la_base_solo_despues_de_archivarse(tmp_path):
    p = str(tmp_path / "h.db"); _db(p); t0 = 2 * 10**9; _cuotas(p, t0); h = 3600; D = 24 * h
    q = lambda s: sqlite3.connect(p).execute(s).fetchone()[0]
    man, out = _noche(p, str(tmp_path / "n0"), t0 + 6 * h); assert "prop_odds" not in man["tablas"]             # el partido acaba de terminar: no se toca
    man, out = _noche(p, str(tmp_path / "n1"), t0 + 20 * h); f = [x for x in man["archivos"] if "cuotas" in x]
    assert len(f) == 1 and out["prop_odds"] == 4 and q("SELECT COUNT(*) FROM prop_odds WHERE src='propline'") == 2                # apertura y cierre
    a = sqlite3.connect(str(tmp_path / "n1" / f[0])); assert a.execute("SELECT COUNT(*) FROM prop_odds").fetchone()[0] == 6    # completo en el archivo
    man, out = _noche(p, str(tmp_path / "n2"), t0 + 40 * h)
    assert q("SELECT COUNT(*) FROM prop_odds WHERE src='propline'") == 2 and "prop_odds" not in man["tablas"]        # nada nuevo que archivar
    man, out = _noche(p, str(tmp_path / "n3"), t0 + 6 * D)
    assert q("SELECT COUNT(*) FROM prop_odds WHERE src='propline'") == 0 and q("SELECT COUNT(*) FROM prop_odds WHERE src='pinnacle'") == 6
    assert q("SELECT COUNT(*) FROM ext_odds WHERE eid='9'") == 0 and q("SELECT COUNT(*) FROM ext_odds WHERE eid='8'") == 6        # tiene un pick de BetMGM: se queda entero


def test_si_llegan_cuotas_despues_de_archivar_no_se_pierden(tmp_path):
    p = str(tmp_path / "h.db"); _db(p); t0 = 2 * 10**9; _cuotas(p, t0); D = 86400
    _noche(p, str(tmp_path / "n1"), t0 + D); c = sqlite3.connect(p)
    c.execute("INSERT INTO prop_odds VALUES('nba','9','propline','x','J','j','1','pts','over',20.5,150,?)", (t0 + 3 * D,)); c.commit()
    A.retirar(c, t0 + 9 * D); assert c.execute("SELECT COUNT(*) FROM prop_odds WHERE src='propline'").fetchone()[0] == 3; c.rollback(); c.close()
    man, _ = _noche(p, str(tmp_path / "n2"), t0 + 4 * D); f = next(x for x in man["archivos"] if "cuotas" in x)      # primero se archiva la nueva
    assert sqlite3.connect(str(tmp_path / "n2" / f)).execute("SELECT MAX(price) FROM prop_odds").fetchone()[0] == 150


def test_archivo_incompleto_no_autoriza_a_retirar(tmp_path):
    p = str(tmp_path / "h.db"); _db(p); t0 = 2 * 10**9; _cuotas(p, t0); d = str(tmp_path / "n1")
    man = A.archivar(p, d, now=t0 + 6 * 86400); f = next(x for x in man["archivos"] if "cuotas" in x)
    a = sqlite3.connect(os.path.join(d, f)); a.execute("DELETE FROM prop_odds WHERE price=-112"); a.commit(); a.close()
    out = A.compactar(p, d); c = sqlite3.connect(p)
    assert out["prop_odds"] == 0 and out["prop_odds:omitidos"] == 1 and c.execute("SELECT COUNT(*) FROM prop_odds").fetchone()[0] == 12
    assert not c.execute("SELECT 1 FROM archivadas WHERE tabla='prop_odds'").fetchone()
