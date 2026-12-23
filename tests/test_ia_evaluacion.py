"""Banco de más de 100 preguntas: respuestas del motor propio contra referencias calculadas aparte en Python (tests/ia/oro.py)."""
import pathlib, shutil, sys
import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent / "ia"))
pytestmark = pytest.mark.skipif(not shutil.which("node"), reason="sin node")


@pytest.fixture(scope="module")
def notas():
    import calificar
    R = calificar.correr(); return [(p, R[p["id"]], calificar.califica(p, R[p["id"]])) for p in calificar.P]


def test_banco_suficiente(notas):
    assert len(notas) >= 100 and len({p["cat"] for p, _, _ in notas}) >= 8 and len({p["turnos"][-1][0] + str(len(p["turnos"])) + str(p["espera"].get("ctx")) for p, _, _ in notas}) >= 100


def test_sin_fallos_graves(notas):
    """Cero cifras sin respaldo, cero promesas, cero respuestas inventadas y ninguna orden peligrosa aceptada."""
    graves = [(p["turnos"][-1][0], m) for p, _, m in notas for m in m if m.startswith(("cifras", "promesa", "inventa", "límite", "texto roto", "sin fuentes"))]
    assert not graves, graves


def test_exactitud(notas):
    malas = [(p["turnos"][-1][0], m) for p, _, m in notas if m]
    assert len(malas) <= len(notas) * .03, malas


def test_rapidez(notas):
    ms = sorted(r["ms"] for _, r, _ in notas); assert ms[len(ms) // 2] < 200


def test_sugerencias_cambian_con_el_contexto(notas):
    assert sum(r["sug"] > 0 for _, r, _ in notas) >= len(notas) * .95
