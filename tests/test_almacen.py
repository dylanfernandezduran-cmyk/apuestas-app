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
