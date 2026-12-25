"""Auditoría: en NHL la tanda de penales cuenta como un gol para el ganador también en el TOTAL (regla de Pinnacle, DraftKings y demás).
Caso real: Sharks 4 @ Golden Knights 3 (tanda), Over 6.5 quedó PERDIDO con la regla anterior; con la de las casas es GANADO."""
import sqlite3
from server import grading as G


def test_correccion_historica_idempotente(monkeypatch, tmp_path):
    c = sqlite3.connect(tmp_path / "t.db")
    c.execute("CREATE TABLE picks (id INTEGER PRIMARY KEY, market TEXT, selection TEXT, line REAL, odds REAL, final_home REAL, final_away REAL, status TEXT, units REAL, note TEXT, updated_at INT)")
    c.execute("INSERT INTO picks VALUES (1,'total','over',6.5,-110,3,4,'PERDIDO',-1,?,0)", (G.OLD_SO_NOTE,))
    c.execute("INSERT INTO picks VALUES (2,'total','under',6.5,-110,3,4,'GANADO',0.909,?,0)", (G.OLD_SO_NOTE,))
    c.commit()
    monkeypatch.setattr(G.R, "_c", lambda: c)
    assert G._fix_shootout_totals(1) == 2
    rows = c.execute("SELECT status, round(units,3), note FROM picks ORDER BY id").fetchall()
    assert rows[0][:2] == ("GANADO", 0.909) and rows[1][:2] == ("PERDIDO", -1.0) and "antes: PERDIDO" in rows[0][2]
    assert G._fix_shootout_totals(2) == 0                  # ya corregido: no se repite
