"""Puente de Cloudflare y agente de NRNM Intelligence, con un modelo simulado: nada de esto usa red.
Comprueban las reglas (qué se envía, qué se rechaza, a qué se cae); no miden la calidad de un modelo real."""
import json, re, shutil, subprocess
from pathlib import Path
import pytest

RAIZ = Path(__file__).resolve().parents[1]
pytestmark = pytest.mark.skipif(not shutil.which("node"), reason="node no está instalado")


def corre(*a):
    r = subprocess.run(["node", "--no-warnings", *a], cwd=RAIZ, capture_output=True, text=True, encoding="utf-8", timeout=90)
    assert r.returncode == 0, r.stderr[-1500:]
    return r.stdout


@pytest.fixture(scope="module")
def P():
    return json.loads(corre("tests/ia/puente.mjs"))


@pytest.fixture(scope="module")
def M():
    d = json.loads(corre("tests/ia/modelo.cjs"))
    assert not [k for k, v in d.items() if "error" in v], d
    return d


# ---------- puente
def test_puente_solo_atiende_a_la_app(P):
    assert P["estado"]["s"] == 200 and P["estado"]["d"]["ok"]
    assert P["ajeno"]["s"] == 403 and P["sinOrigen"] == 403 and P["local"]["s"] == 403 and P["ruta"]["s"] == 404


def test_puente_pone_las_instrucciones_y_los_esquemas(P):
    e = P["enviado"]
    assert e["roles"] == ["system", "user"] and e["reglas"]          # el «system» que manda la página se ignora
    assert e["tools"] == ["cuotas", "partido"] and e["modelo"].startswith("@cf/") and e["max"] <= 400
    assert set(P["malos"].values()) <= {400, 413} and P["malosLlamadas"] == 0


def test_puente_cambia_de_proveedor_y_no_filtra_errores(P):
    assert P["cambia"]["m"].startswith("GLM") and len(P["cambiaLlamadas"]) == 3      # un reintento y al siguiente
    assert P["todosCaen"] == {"s": 503, "m": None, "o": P["estado"]["o"], "d": {"error": "sin_proveedor"}}
    assert P["groq"]["m"].endswith("(Groq)") and P["groqPed"]["auth"]


def test_puente_respeta_cupos(P):
    assert P["agotado"]["d"] == P["despues"]["d"] == {"error": "cupo"} and P["agotadoLlamadas"] == 1 and P["estadoAgotado"]["ok"] is False
    assert P["tope"]["s"] == 429 and P["topeLlamadas"] == 0          # se detiene antes de pasar el límite gratuito
    assert P["persona"] == [200] * 5 + [429] * 2 and P["personaOtra"] == 200
    assert P["rafaga"]["d"]["error"] == "muy_rapido" and P["rafagaLlamadas"] == 0
    if "cupo" in P:
        c = P["cupo"]
        assert c["a"] == [True, True, True, False] and c["otra"] and c["manana"] and not c["ipGuardada"] and c["filasViejas"] == 0


def test_puente_lee_imagenes_sin_direcciones_externas(P):
    assert P["vision"]["s"] == 200 and P["visionPed"] == {"temp": 0, "tipo": "image_url"} and P["visionMala"] == [400, 400, 413]


def test_esquemas_del_puente_al_dia():
    assert corre("tests/ia/esquemas.cjs", "--ver").replace("\r\n", "\n") == (RAIZ / "worker/src/herramientas.js").read_text(encoding="utf-8").replace("\r\n", "\n"), "corre: node tests/ia/esquemas.cjs"


def test_sin_claves_en_el_repo_ni_en_la_pagina():
    for f in [*RAIZ.glob("worker/**/*"), *RAIZ.glob("static/ia/*")]:
        if f.is_file() and "node_modules" not in f.parts:
            t = f.read_text(encoding="utf-8")
            assert not re.search(r"gsk_[A-Za-z0-9]{20}|AIza[\w-]{30}|sk-[A-Za-z0-9-]{24}|Bearer [A-Za-z0-9_-]{20}", t), f
    assert "GROQ_API_KEY" not in (RAIZ / "worker/wrangler.jsonc").read_text(encoding="utf-8")
    d = json.loads((RAIZ / "static/ia/config.json").read_text(encoding="utf-8"))
    assert set(d) == {"worker"} and re.fullmatch(r"(https://[a-z0-9.-]+)?", d["worker"])


# ---------- agente
def test_sin_puente_contesta_el_motor_propio(M):
    assert M["sinPuente"]["motor"] == "propio" and M["sinPuente"]["peticiones"] == 0 and len(M["sinPuente"]["urls"]) == 1
    assert M["apagado"]["motor"] == "propio" and M["apagado"]["urls"] == []            # con el modelo apagado no sale ni una petición


def test_respuesta_con_respaldo_conserva_fuentes_y_tipos(M):
    r = M["buena"]
    assert r["motor"] == "modelo" and r["modelo"] == "Modelo de prueba" and r["peticiones"] == 1
    assert r["clases"][:2] == ["mercado", "real"] and r["bloques"] >= 3 and r["fuentes"] >= 3
    assert r["vivo"] and "56.5%" in r["vivo"][-1]


@pytest.mark.parametrize("caso", ["inventaSiempre", "inventaNombre", "equipoEquivocado", "promete", "enlace"])
def test_lo_que_no_tiene_respaldo_se_descarta(M, caso):
    r = M[caso]
    assert r["motor"] == "propio" and r["descartado"] == "sin_respaldo" and r["peticiones"] == 2
    assert any("descarté" in a for a in r["avisos"])
    assert not any(x in " ".join(r["vivo"]) for x in ["73.4", "LeBron", "segura", "https", "Pistons es favorito"])     # tampoco se alcanza a ver


def test_corrige_una_vez(M):
    r = M["inventaYcorrige"]
    assert r["motor"] == "modelo" and r["corregido"] and "73.4" in r["correccion"] and r["sinHerramientas"] and "73.4" not in r["texto"]


def test_pide_mas_datos_con_herramientas(M):
    r = M["herramientas"]
    assert r["motor"] == "modelo" and r["roles"][-3:] == ["assistant", "tool", "tool"] and r["ids"] == ["c0", "c1"] and r["largo"] <= 2600
    a = M["preguntaAbierta"]
    assert a["motor"] == "modelo" and a["pasos"] == ["buscar", "partido"] and a["todas"] == 34 and a["ctx"]["juego"]["eid"]
    m = M["argumentosMalos"]
    assert m["motor"] == "modelo" and all("no_disponible" in t for t in m["tool"])


@pytest.mark.parametrize("caso", ["herramientaFalsa", "nuncaTermina", "red", "cortado", "cupo"])
def test_si_el_modelo_falla_queda_el_motor_propio(M, caso):
    r = M[caso]
    assert r["motor"] == "propio" and "56.5%" in r["texto"] and r["peticiones"] <= 6


def test_sin_cupo_no_insiste_y_detener_detiene(M):
    assert M["cupo"]["peticiones"] == 1 and M["cupo"]["segundo"] == "propio" and "agotado" in M["cupo"]["estado"]
    assert M["detener"]["nulo"]


def test_no_gasta_modelo_en_limites_ni_en_datos_directos(M):
    assert set(M["limite"]["o"]) == {"propio"} and M["limite"]["peticiones"] == 0
    assert M["rapidoDato"]["peticiones"] == 0
    assert M["cache"] == {"n": 1, "deCache": True, "tras": 2}


def test_manda_lo_minimo_y_marcado_como_datos(M):
    h = M["historial"]
    assert h["claves"] == ["modo", "mensajes", "herramientas"] and h["turnos"] <= 7 and h["caracteres"] < 20000 and not h["bloques"] and h["cierres"] == 1
    assert "<" not in M["inyeccionEnDatos"]["s"]


def test_nombres_ajenos(M):
    n = M["nombres"]
    assert n["Vuelve Stephen Curry hoy."] and n["Los Angeles Lakers ganan."]
    assert not any(v for k, v in n.items() if "Curry" not in k and "Lakers" not in k)


def test_modelo_local_de_chrome_solo_redacta(M):
    assert M["chrome"]["motor"] == "modelo" and M["chrome"]["conDatos"] and "Chrome" in M["chrome"]["modelo"]
