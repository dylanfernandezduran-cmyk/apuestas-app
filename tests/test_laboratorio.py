"""El laboratorio sólo resume resultados guardados; los estados siguen la regla fijada antes."""
from server import laboratorio as L


def test_estados():
    assert L._st(True, True, True) == "valida"
    assert L._st(True, False, True) == "contexto"
    assert L._st(True, False, False) == "simulacion"
    assert L._st(False, False, True) == "no"


def test_summary_from_committed_results():
    s = L.summary()
    assert s["filas"], "lab/resultados debe tener los experimentos 9-11"
    assert all(r["estado"] in ("valida", "simulacion", "contexto", "no") for r in s["filas"])
    assert not any(r["estado"] == "valida" for r in s["filas"])      # hoy ningún modelo le gana al mercado
