"""Fase 2 de la auditoría: la probabilidad mostrada de un pick corresponde EXACTAMENTE a su mercado.

Caso real (dic-2026): «Houston Texans −6.5 · Gana el partido · −115 · 74 % · EV sin calcular». El pick registrado era un
hándicap (p 54 %), pero la tarjeta mezclaba el registro con la lectura ACTUAL del partido (ML, 74 %). Estas pruebas
cubren todos los deportes y mercados: un pick registrado se muestra sólo con los datos de su propio registro."""
import json, os, re, shutil, subprocess
import pytest

ROOT = os.path.join(os.path.dirname(__file__), "..")
NODE = shutil.which("node")


def _fn(src, name):
    i = src.index(f"function {name}(")
    depth, j = 0, src.index("{", i)
    for k in range(j, len(src)):
        depth += src[k] == "{"; depth -= src[k] == "}"
        if depth == 0: return src[i:k + 1]


def _run(items):
    src = open(os.path.join(ROOT, "static", "v4.js"), encoding="utf-8").read()
    js = "const v4am=o=>o==null||isNaN(o)?'—':(o>0?'+':'')+Math.round(o);\n" + _fn(src, "v4recLean") + "\n" + _fn(src, "v4pick") + \
         f"\nconsole.log(JSON.stringify({json.dumps(items)}.map(v4pick)));"
    return json.loads(subprocess.run([NODE, "-e", js], capture_output=True, text=True, check=True).stdout)


CASOS = [  # (liga, mercado registrado, lado, línea, momio, p del registro) · la lectura actual es SIEMPRE otro mercado con otra p
    ("nfl", "spread", "away", -6.5, -115, 0.542), ("nba", "spread", "home", -4.5, -105, 0.505), ("nhl", "spread", "home", 1.5, -268, 0.735),
    ("mlb", "spread", "away", -1.5, 140, 0.43), ("eng.1", "total", "over", 2.5, -110, 0.53), ("nba", "total", "under", 221.5, -108, 0.52),
    ("nfl", "ml", "home", None, 150, 0.41), ("esp.1", "btts", "yes", None, -120, 0.56),
]


@pytest.mark.skipif(not NODE, reason="sin node")
@pytest.mark.parametrize("lg,mk,side,line,odds,p", CASOS)
def test_pick_registrado_no_toma_probabilidad_de_otro_mercado(lg, mk, side, line, odds, p):
    actual = dict(market="ML", side="home", label="Equipo ML", price=-300, p_final=0.74, ev=None)        # lectura actual distinta
    it = dict(game=dict(league=lg), published=False, lean=actual,
              recorded=dict(label="registro", odds=odds, book="DK", tier="valor", line=line, market=mk, selection=side, p_final=p, ev=1.3, estado="APROBADO"))
    v = _run([it])[0]
    assert v["market"] == {"ml": "ML", "spread": "Spread", "total": "Total", "btts": "BTTS"}[mk]
    assert v["p_final"] == p and v["p_final"] != actual["p_final"]
    assert v["line"] == line and v["side"] == side and v["price"] == odds and v["ev"] == 1.3


@pytest.mark.skipif(not NODE, reason="sin node")
def test_sin_probabilidad_en_el_registro_se_muestra_vacia():
    it = dict(game={}, published=False, lean=dict(market="ML", p_final=0.74),
              recorded=dict(label="Houston Texans -6.5", odds=-115, tier="valor", line=-6.5, market="spread", selection="away", estado="APROBADO"))
    v = _run([it])[0]
    assert v["p_final"] is None and v["ev"] is None and v["market"] == "Spread"


def _estado(it):
    src = open(os.path.join(ROOT, "static", "v4.js"), encoding="utf-8").read(); i = src.index("const V4EST="); est = src[i:src.index("\n", i)]
    js = est + "\n" + _fn(src, "v4state") + f"\nconsole.log(JSON.stringify(v4state({json.dumps(it)})));"
    return json.loads(subprocess.run([NODE, "-e", js], capture_output=True, text=True, check=True, encoding="utf-8").stdout)


@pytest.mark.skipif(not NODE, reason="sin node")
@pytest.mark.parametrize("estado", [None, "INVALIDADO", "ESPERAR", "PASS"])
def test_registrado_que_no_sigue_aprobado_no_se_ensena_como_activo(estado):
    """Texans −6.5 quedó invalidado: la tarjeta enseña la lectura actual COMPLETA (nunca mezclada) y no dice que hay pick."""
    lean = dict(market="ML", side="away", label="Houston Texans ML", price=-287, p_final=0.72, ev=-2.8)
    it = dict(game={}, published=False, lean=lean, estado=dict(estado="PASS", motivo="contra Pinnacle el EV es -2.8%"),
              recorded=dict(label="Houston Texans -6.5", odds=-115, tier="valor", line=-6.5, market="spread", selection="away", p_final=.542, estado=estado))
    assert _run([it])[0] == lean and _estado(it)["k"] == "no"


@pytest.mark.skipif(not NODE, reason="sin node")
def test_los_cuatro_estados():
    l = dict(price=-110, tier="valor")      # el nivel del lean ya no basta: sólo cuenta lo publicado
    assert _estado(dict(lean=l, published=True))["t"] == "APROBADO" and _estado(dict(lean=l, published=False))["t"] == "PASS"
    e = _estado(dict(lean=l, published=False, estado=dict(estado="ESPERAR", motivo="m", label="X", min_dec=1.95))); assert (e["k"], e["desde"], e["why"]) == ("wait", 1.95, "m")
    assert _estado(dict(lean=l, published=False, estado=dict(estado="APROBADO")))["t"] == "PASS"      # datos que se contradicen: no se aprueba
    assert _estado({})["t"] == "PASS" and _estado(dict(lean=l, recorded=dict(tier="valor", estado="APROBADO")))["rec"] is True


@pytest.mark.skipif(not NODE, reason="sin node")
def test_pick_publicado_usa_su_lectura():
    lean = dict(market="Spread", side="away", line=-6.5, price=-115, p_final=0.542, ev=1.3, label="Houston Texans -6.5")
    v = _run([dict(game={}, published=True, lean=lean, recorded=dict(tier="valor", market="ml", p_final=0.74))])[0]
    assert v["p_final"] == 0.542 and v["market"] == "Spread"


def test_frontend_no_mezcla_registro_con_lectura():
    """Ningún archivo vuelve a construir el pick registrado encima de la lectura actual (Object.assign({}, it.lean ...rc...))."""
    for f in ("pizarra.js", "v4.js", "detalle.js", "ui.js"):
        s = open(os.path.join(ROOT, "static", f), encoding="utf-8").read()
        assert not re.search(r"Object\.assign\(\{\}\s*,\s*it\.lean[^)]*rc\.", s), f


def test_backend_envia_mercado_y_probabilidad_del_registro():
    s = open(os.path.join(ROOT, "server", "data.py"), encoding="utf-8").read()
    blk = s[s.index('r["recorded"] = dict('):][:600]
    for k in ("market=", "selection=", "line=", "p_final=", "ev="):
        assert k in blk


def test_evitar_dice_que_se_movio():
    from server import reporte as R
    assert R._motivo_contra("movimiento").startswith("Pinnacle bajó")
    assert "dinero" in R._motivo_contra("rlm")
