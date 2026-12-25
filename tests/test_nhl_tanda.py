"""El historial registrado no se modifica retroactivamente: la recalificación de #116 se deshace (la regla nueva sólo aplica hacia adelante)."""
import sqlite3
from server import grading as G


def test_deshace_recalificacion(monkeypatch, tmp_path):
    c = sqlite3.connect(tmp_path / "t.db")
    c.execute("CREATE TABLE picks (id INTEGER PRIMARY KEY, odds REAL, status TEXT, units REAL, note TEXT, updated_at INT)")
    c.execute("INSERT INTO picks VALUES (1,-110,'GANADO',0.909,?,0)", (G.FIX_SO_NOTE + " (antes: PERDIDO)",))
    c.execute("INSERT INTO picks VALUES (2,-110,'PERDIDO',-1,'otra nota',0)")
    c.commit()
    monkeypatch.setattr(G.R, "_c", lambda: c)
    assert G._undo_shootout_regrade(1) == 1
    assert c.execute("SELECT status, units, note FROM picks WHERE id=1").fetchone() == ("PERDIDO", -1.0, G.OLD_SO_NOTE)
    assert G._undo_shootout_regrade(2) == 0
    assert c.execute("SELECT status FROM picks WHERE id=2").fetchone() == ("PERDIDO",)
