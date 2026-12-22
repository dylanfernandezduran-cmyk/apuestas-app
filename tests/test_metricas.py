"""Métricas: unidades, IC, calibración, separación por tipo, auditoría de fórmulas."""
import sqlite3

from server import history, metricas as M, record as R


def test_units_and_wilson():
    assert abs(M._units("GANADO", -110) - 100 / 110) < 1e-12 and M._units("PERDIDO", 150) == -1 and M._units("MEDIO_GANADO", 200) == 1.0
    lo, hi = M.wilson(55, 100)
    assert 45 < lo < 55 < hi < 65


def test_build_separates_types_and_audits(tmp_path, monkeypatch):
    db = tmp_path / "m.db"
    monkeypatch.setattr(history, "_open", lambda: sqlite3.connect(db))
    monkeypatch.setattr(R, "_ready", False, raising=False)
    c = R._c()
    rows = []
    for i in range(60):
        st = "GANADO" if i % 2 else "PERDIDO"
        u = (100 / 110) if st == "GANADO" else -1.0
        rows.append(("nba", "nba", str(i), 1_800_000_000 + i * 3600, "ml", "home", -110, 0.55, (0.55 * (1 + 100 / 110) - 1) * 100, st, 1, u,
                     "valor" if i < 30 else "seguro", "modelo", 100, 90 if st == "GANADO" else 110))
    c.executemany("INSERT INTO picks(sport,league,eid,start_ts,market,selection,odds,p_final,ev,status,graded_at,units,tier,basis,final_home,final_away) "
                  "VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", rows)
    c.commit()
    b = M.build()
    assert b["tipos"]["Comparación de precios"]["n"] == 30 and b["tipos"]["Probabilidad del mercado (seguro)"]["n"] == 30
    assert b["auditoria"]["unidades"]["diferencias"] == 0 and b["auditoria"]["ev"]["diferencias"] == 0
    assert b["auditoria"]["liquidacion_ml"]["diferencias"] == 0
    assert b["calibracion"]["oficial"][0]["n"] == 60 and b["temporal"]["estabilidad"]["primera_mitad"]["n"] == 30
    # una pata mal liquidada se detecta
    c = sqlite3.connect(db); c.execute("UPDATE picks SET status='GANADO' WHERE eid='0'"); c.commit()
    assert M.audit()["liquidacion_ml"]["diferencias"] == 1
