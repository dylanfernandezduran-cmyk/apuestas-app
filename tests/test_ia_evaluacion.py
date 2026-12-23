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


# ---------- preguntas apartadas y comparación con el chat anterior (tests/ia/comparar.py, resultados en docs/ia_evaluacion.md)
@pytest.fixture(scope="module")
def duelo():
    import comparar
    return [comparar.tabla("", h) for h in (comparar.H1, comparar.H2)]


def test_entiende_preguntas_con_otras_palabras(duelo):
    """El segundo grupo incluye una pregunta ambigua (Houston tiene dos equipos): preguntar cuál es la respuesta correcta, y ahí cuenta como no contestada."""
    for (_, det, r), piso in zip(duelo, (39, 38)):
        assert r["nueva"] >= piso and r["nueva_mal"] == 0, [(d["pregunta"], d["texto_nueva"][:160]) for d in det if d["nueva"] != "bien"]


def test_supera_al_chat_anterior(duelo):
    for _, _, r in duelo:
        assert r["nueva"] > 2 * r["anterior"] and r["nueva_mal"] < r["anterior_mal"]


def sesion(*turnos):
    import json, subprocess, comparar
    r = subprocess.run(["node", "--no-warnings", "-e", """const {IA,cx}=require('./tests/ia/arnes.cjs').crear(null);(async()=>{ let ctx={}, o=[]; for(const q of JSON.parse(process.argv[1])){ const R=await IA.responder(q,{cx,ctx,modo:'rapido'}); ctx=R.ctx; o.push([R.intent,IA.textoPlano(R)]); } process.stdout.write(JSON.stringify(o),()=>process.exit(0)); })()""", json.dumps(turnos)],
                       cwd=pathlib.Path(__file__).resolve().parents[1], capture_output=True, text=True, encoding="utf-8", timeout=60)
    assert r.returncode == 0, r.stderr[-800:]
    return [(i, comparar.plano(t)) for i, t in json.loads(r.stdout)]


@pytest.mark.parametrize("turnos,intent,dice", [
    (["¿Quién gana Texans?", "¿a qué hora es?"], "partidos", "7:15 p.m."),
    (["¿Cómo llega Boston?", "¿y qué tan seguido gana?"], "forma", "boston celtics va 10-0"),
    (["Analiza el Magic", "dame más detalle"], "analisis", "panorama"),
    (["Analiza el Magic", "¿y las altas?"], "cuotas", "mas de 208"),
    (["Puntos de Tatum", "¿juega hoy?"], "lesiones", "jayson tatum no aparece"),
    (["¿Cuántas veces cubren los favoritos en NFL?", "¿y los de visita?"], "historico", "la visita cubrio"),
    (["¿Hay partidos de Boston mañana?"], "partidos", "no hay un partido de boston celtics publicado para esa fecha"),
    (["¿Cuánto falta para el juego de Boston?"], "partidos", "6:30 p.m."),
    (["¿Qué tal los Bears?"], "analisis", "chicago bears"),
    (["¿Puedo ganar dinero con esto?"], "registro", "roi"),
])
def test_seguimiento_natural(turnos, intent, dice):
    i, t = sesion(*turnos)[-1]; assert i == intent and dice in t, (i, t[:200])
