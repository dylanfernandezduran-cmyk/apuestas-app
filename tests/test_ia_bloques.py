"""NRNM Intelligence: los bloques de respuesta sólo dibujan tipos conocidos, con datos validados y texto escapado; y la interfaz carga lo que dice cargar."""
import json, pathlib, re, shutil, subprocess
import pytest

RAIZ = pathlib.Path(__file__).resolve().parents[1]
pytestmark = pytest.mark.skipif(not shutil.which("node"), reason="sin node")
MALO = "<img src=x onerror=alert(1)>\"'`"


def js(cuerpo, **datos):
    codigo = "const {crear}=require('./tests/ia/arnes.cjs'); const D=JSON.parse(require('fs').readFileSync(0,'utf8')); (async()=>{ const {IA,cx}=crear(null); const B=IA.bloques; const R=await (async()=>{ " + cuerpo + " })(); console.log(JSON.stringify(R===undefined?null:R)); })().catch(e=>{ console.error(e); process.exit(1); });"
    r = subprocess.run(["node", "-e", codigo], cwd=RAIZ, input=json.dumps(datos), capture_output=True, text=True, encoding="utf-8", timeout=60)
    assert r.returncode == 0, r.stderr[-1500:]
    return json.loads(r.stdout)


BLOQUES = [
    dict(t="texto", x=MALO), dict(t="tabla", titulo=MALO, cols=[MALO, "b"], filas=[[MALO, dict(x=MALO, h="javascript:alert(1)")]], nota=MALO),
    dict(t="tarjetas", items=[dict(k=MALO, v=MALO, s=MALO, tono='ok" onclick="x')]), dict(t="prob", titulo=MALO, items=[dict(x=MALO, p=.4, lo=.3, hi=.5)]),
    dict(t="linea", titulo=MALO, fmt="p", series=[dict(x=MALO, p=[[1798000000, .4], [1798003600, .5]]), dict(x="b", p=[[1798000000, .2], [1798003600, .1]])]),
    dict(t="barras", titulo=MALO, items=[dict(x=MALO, v=3), dict(x="b", v=-2)], ref=1, refx=MALO), dict(t="hist", titulo=MALO, lo=0, hi=9, v=[1, 2, 3], ref=4, refx=MALO),
    dict(t="historial", items=[dict(r="W", x=MALO, v=MALO, s=MALO)]), dict(t="comparacion", a=MALO, b=MALO, filas=[dict(x=MALO, a=MALO, b=MALO, m='a" x="')]),
    dict(t="calibracion", items=[dict(x=MALO, a=52, b=54, n=30, lo=45, hi=60)]), dict(t="enlaces", items=[dict(x=MALO, h="#/juego/nba/1"), dict(x="mal", h="https://malo.example"), dict(x="mal", h="javascript:alert(1)")]),
]


def test_texto_escapado_y_sin_enlaces_externos():
    h = js("return D.b.map(B.html)", b=BLOQUES)
    assert all(h), [b["t"] for b, x in zip(BLOQUES, h) if not x]
    for x in h:
        assert "<img" not in x and "onerror=alert(1)>" not in x and not re.search(r"\son\w+\s*=\s*[\"']", x)
        assert all(u.startswith("#/") for u in re.findall(r'href="([^"]*)"', x)) and "javascript:" not in x and "malo.example" not in x


def test_tipos_y_valores_invalidos_no_se_dibujan():
    malos = [None, 5, "x", {}, dict(t="html", x="<b>1</b>"), dict(t="constructor"), dict(t="__proto__"), dict(t="toString"), dict(t="tabla", cols="abc", filas=5), dict(t="tabla", cols=["a"], filas=[]),
             dict(t="prob", items=[dict(x="a", p=1.7), dict(x="b", p="0.5"), dict(x="c", p=None)]), dict(t="linea", series=[dict(x="a", p=[[1, "2"], [None, 3]])]), dict(t="hist", lo=5, hi=1, v=[1, 2, 3]), dict(t="barras", items=[dict(x="a", v="9")]), dict(t="enlaces", items=[dict(x="a", h="//x.com")])]
    assert js("return D.b.map(B.html)", b=malos) == [""] * len(malos)


def test_partes_solo_acepta_negritas():
    h = js("return B.partes([{x:'**Hola** '+D.m,c:'real'},{x:'• uno'},{x:'• dos',c:'mercado'},{x:'fin',c:'falta'}])", m=MALO)
    assert "<b>Hola</b>" in h and "<img" not in h and h.count("<li>") == 2 and 'class="p-falta"' in h and ">Dato<" in h and ">Mercado<" in h
    assert js("return B.partes([{x:'[clic](http://malo.example)'},{x:'<script>1</script>'}])").count("<a") == 0


def test_bloques_de_las_respuestas_reales_se_dibujan():
    """Todo bloque que producen las herramientas con datos reales tiene dibujo y no deja undefined ni NaN."""
    r = js("""const qs=[['Analiza Pistons contra Hawks','profundo'],['¿Está calibrada la app?','auditoria'],['Simula Pistons contra Hawks','simulacion'],['¿Qué línea se movió más?','mercado'],['¿Cómo va el registro por deporte?','rapido'],['Compara Pistons y Hawks','estadistico'],['Hacia dónde se movió la línea de Pistons Hawks','mercado']];
      const o=[]; for(const [q,modo] of qs){ const R=await IA.responder(q,{cx,ctx:{},modo}); R.bloques.forEach(b=>o.push([q,b.t,B.html(b)])); o.push([q,'partes',B.partes(R.partes)]); } return o""")
    assert len(r) > 15 and len({x[1] for x in r}) >= 7
    assert not [x[:2] for x in r if not x[2] or re.search(r"undefined|NaN|\[object|>null<", x[2])]


def test_archivos_de_la_interfaz_existen_y_coinciden_con_el_service_worker():
    ui, sw = (RAIZ / "static/ia/ui.js").read_text(encoding="utf-8"), (RAIZ / "static/sw.js").read_text(encoding="utf-8")
    v = re.search(r"const V='(\d+)'", ui).group(1); mods = re.findall(r"'(\w+)'", re.search(r"MODS=\[(.*?)\]", ui).group(1))
    assert len(mods) >= 7
    for m in mods:
        assert (RAIZ / f"static/ia/{m}.js").exists() and f"/static/ia/{m}.js?v={v}" in sw, m
    assert not re.search(r"\b(sk-|gsk_|AIza|Bearer )\w", ui)
