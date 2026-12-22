"""Cuotas: no se repiten entre corridas y la limpieza sólo quita filas idénticas a la anterior."""
import sqlite3

from server import history, mantenimiento, nbanhl


def test_dedupe_keeps_changes(tmp_path, monkeypatch):
    db = tmp_path / "m.db"
    c = sqlite3.connect(db)
    c.execute("CREATE TABLE prop_odds(league,eid,src,book,player,pkey,aid,key,side,line,price,ts)")
    c.execute("CREATE TABLE ext_odds(provider,league,eid,book,market,side,line,price,ts)")
    P = [(-110, 1), (-110, 2), (-115, 3), (-115, 4), (-110, 5)]
    c.executemany("INSERT INTO prop_odds VALUES('nba','1','dk','dk','A','a',NULL,'pts','over',20.5,?,?)", P)
    c.executemany("INSERT INTO ext_odds VALUES('p','nba','1','fd','total','over',?,?,?)", [(220.5, 1.9, 1), (220.5, 1.9, 2), (221.5, 1.9, 3), (None, 1.9, 4), (None, 1.9, 5)])
    c.commit()
    monkeypatch.setattr(history, "_open", lambda: sqlite3.connect(db))
    out = mantenimiento.run(vacuum_min=10**9)
    assert out == {"prop_odds": 2, "ext_odds": 2}
    c = sqlite3.connect(db)
    assert [r[0] for r in c.execute("SELECT price FROM prop_odds ORDER BY ts")] == [-110, -115, -110]
    assert [r[0] for r in c.execute("SELECT ts FROM ext_odds ORDER BY ts")] == [1, 3, 4]


def test_store_does_not_repeat_across_processes(tmp_path, monkeypatch):
    db = tmp_path / "s.db"
    monkeypatch.setattr(history, "_open", lambda: sqlite3.connect(db))
    row = dict(book="dk", player="Ana B", aid=None, key="pts", side="over", line=20.5, price=-110)
    assert nbanhl.store("nba", "1", "dk", [row], ts=1) == 1
    nbanhl._last.clear(); nbanhl._seeded.clear()            # corrida nueva = proceso nuevo
    assert nbanhl.store("nba", "1", "dk", [row], ts=2) == 0
    assert nbanhl.store("nba", "1", "dk", [dict(row, price=-120)], ts=3) == 1
