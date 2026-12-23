"""Lectura de capturas: el texto que sale del lector (con sus errores típicos) se vuelve filas para revisar.
Nada se compara sin que la persona lo confirme, y la comparación es aritmética sobre datos publicados."""
import json, shutil, subprocess
from pathlib import Path
import pytest

RAIZ = Path(__file__).resolve().parents[1]
pytestmark = pytest.mark.skipif(not shutil.which("node"), reason="node no está instalado")
PRE = """const {crear}=require('./tests/ia/arnes.cjs'), {IA,cx}=crear(null), V=IA.vision; (async()=>{ const ind=await IA.indice(cx), eqs=IA.equiposDe(ind); ind.ahora=cx.datos.ahora();
const lee=t=>V.sospechas(V.ubicar(V.analizar(t.trim().split('\\n').map(l=>l.trim().split(/\\s+/).map(w=>({t:w,c:90}))),eqs),ind,{})), corta=L=>L.map(f=>[f.mercado,f.lado,f.linea,f.momio,!!f.dudoso]);
const compara=(filas,otros,x)=>IA.contestar('¿vale la pena?',Object.assign({captura:{casa:'Casa de prueba',filas:filas||[],otros:otros||[]},modo:'profundo',ctx:{},cx,hist:[],pref:{modelo:false}},x||{})); const r=await (async()=>{ %s })(); process.stdout.write(JSON.stringify(r),()=>process.exit(0)); })().catch(e=>{ console.error(e); process.exit(1); });"""
LIMPIA = "Detroit Pistons +2.5 -102 +123 O 219.5 -110\\nAtlanta Hawks -2.5 -118 -139 U 219.5 -110"


def js(c):
    r = subprocess.run(["node", "--no-warnings", "-e", PRE % c], cwd=RAIZ, capture_output=True, text=True, encoding="utf-8", timeout=60)
    assert r.returncode == 0, r.stderr[-1500:]
    return json.loads(r.stdout)


BUENAS = [["spread", "visita", 2.5, -102], ["ml", "visita", None, 123], ["total", "over", 219.5, -110], ["spread", "local", -2.5, -118], ["ml", "local", None, -139], ["total", "under", 219.5, -110]]


def test_lee_cuotas_en_varios_formatos():
    r = js(f"return {{limpia:corta(lee('{LIMPIA}')),abrev:corta(lee('DET +7 -110 +240\\nATL -7 -110 -300')),decimal:corta(lee('Pistons 2.23 Hawks 1.72')),partido:[...new Set(lee('{LIMPIA}').map(f=>f.eid))]}}")
    assert [x[:4] for x in r["limpia"]] == BUENAS and not any(x[4] for x in r["limpia"]) and r["partido"] == ["401910172"]
    assert [x[:4] for x in r["abrev"]] == [["spread", "visita", 7, -110], ["ml", "visita", None, 240], ["spread", "local", -7, -110], ["ml", "local", None, -300]]
    assert [x[3] for x in r["decimal"]] == [123, -139]


def test_reconstruye_puntos_y_signos_perdidos_pero_los_marca():
    r = js("return corta(lee('Detroit Pistons +25 102 +123 02195 110\\nAtlanta Hawks 25 118 -139 U2195 -110'))")
    assert [x[:4] for x in r] == BUENAS
    assert [x[4] for x in r] == [True, False, True, True, False, True]      # sólo lo que se leyó completo queda sin marca


def test_lo_que_no_cuadra_queda_marcado():
    r = js("return {suma:lee('Detroit Pistons -300\\nAtlanta Hawks -300'),doble:lee('Detroit Pistons +123\\nAtlanta Hawks -118 -139'),nadie:lee('Fulanos FC -110'),basura:lee('Promo +100000 gana ya'),nada:lee('hola mundo sin cifras')}")
    assert all(f["dudoso"] and "cuadra" in f["nota"] for f in r["suma"])
    assert [f["dudoso"] for f in r["doble"]] == [False, True, True] or all(f["dudoso"] for f in r["doble"][1:])
    assert r["nadie"][0]["dudoso"] and r["nadie"][0]["eid"] is None and r["basura"] == [] and r["nada"] == []


def test_json_del_modelo_se_valida_campo_por_campo():
    r = js("""const m=V.deModelo('```json\\n'+JSON.stringify({tipo:'cuotas',casa:'<b>Casa</b>',filas:[{etiqueta:'Atlanta Hawks',mercado:'ml',lado:'Hawks',momio:'-139',confianza:.95},{etiqueta:'Detroit Pistons',mercado:'ml',lado:'Pistons',momio:'1 2 3',confianza:.9},{etiqueta:'Detroit Pistons',mercado:'spread',lado:'Pistons',momio:'+120',linea:'dos',confianza:.99},{etiqueta:'Total de rebotes',mercado:'otro',valor:'<img src=x>44'},7,null],ilegible:['esquina',5]})+'\\n```',eqs);
      return {casa:m.casa,f:m.filas.map(f=>[f.mercado,f.linea,f.momio,f.dudoso]),o:m.otros,no:V.deModelo('no hay json',eqs),raro:V.deModelo('{"filas":"x"}',eqs)}""")
    assert "<" not in r["casa"] and r["f"] == [["ml", None, -139, False], ["ml", None, None, True], ["spread", None, 120, True]]
    assert r["o"] == [{"k": "Total de rebotes", "v": "img src=x44", "dudoso": True}] and r["no"] is None and r["raro"] is None


def test_compara_con_pinnacle_y_no_afirma_de_mas():
    r = js(f"""const f=lee('{LIMPIA}'), R=await compara(f), v=IA.verificar(IA.textoPlano(R),R.resultados,[]), G=(await cx.datos.get('/api/game/nba/401910172')).d.market.sharp_nv; return {{t:IA.textoPlano(R),malas:v.malas,prom:IA.promesas(IA.textoPlano(R)+R.avisos.join(' ')),tipos:R.bloques.map(b=>b.t),filas:R.resultados[0].datos.filas,ml:[G.ml.home,G.ml.away],eid:R.ctx.juego.eid,fu:R.fuentes.length,av:R.avisos}}""")
    assert r["malas"] == [] and r["prom"] == [] and r["tipos"] == ["tabla"] and r["eid"] == "401910172" and r["fu"] == 1
    v, l = r["filas"][1], r["filas"][4]
    assert v["pinnacle_sin_margen_pct"] == pytest.approx(r["ml"][1] * 100, abs=.06) and v["ve_pct"] == pytest.approx((r["ml"][1] * 2.23 - 1) * 100, abs=.1)
    assert l["ve_pct"] == pytest.approx((r["ml"][0] * (1 + 100 / 139) - 1) * 100, abs=.1)
    assert all(f["ve_pct"] is None for f in r["filas"] if f["pinnacle_sin_margen_pct"] is None)      # sin la misma línea no hay valor esperado
    assert "es una estimación" in r["t"] and "margen de la casa" in r["t"] and any("línea pudo moverse" in a for a in r["av"])


def test_compara_records_y_bajas_sin_confundir_personas():
    r = js("const R=await compara([],[{k:'Detroit Pistons',v:'20-9'},{k:'Atlanta Hawks',v:'17-11'},{k:'Jalen Duren',v:'C titular'},{k:'Jalen Green',v:'titular'},{k:'Clima',v:'22 grados'}]); return {t:IA.textoPlano(R),f:R.bloques[0].filas}")
    assert "no coincide: tu captura dice 20-9 y el publicado es 17-12" in r["t"] and "Atlanta Hawks coincide: 17-11" in r["t"]
    f = {x[0]: x[2] for x in r["f"]}
    assert f["Jalen Duren"].startswith("Jalen Duren: Out") and f["Jalen Green"] == "—" and f["Clima"] == "—"


def test_formulario_escapa_y_no_sale_nada_sin_confirmar():
    r = js("""const h=V.formulario({fo:{filas:[{mercado:'ml',lado:'local',momio:-110,local:'<img src=x onerror=1>',visita:'"><script>',eid:'1',dudoso:true}],otros:[{k:'<b>a</b>',v:'"x'}]}},0), R=V.respuesta({filas:[],otros:[{k:'a b c',v:'1'}],casa:'',tipo:'otro',ilegible:[]},'x',ind,'q',{ctx:{},modo:'rapido'},Date.now(),[]); return {h,fo:!!R.fo,b:R.bloques.length,r:R.resultados.length,p:R.partes[0].c}""")
    assert "<img" not in r["h"] and "<script" not in r["h"] and "<b>" not in r["h"] and "Está bien, comparar" in r["h"]
    assert r["fo"] and r["b"] == 0 and r["r"] == 0 and r["p"] == "pregunta"


def test_lector_con_version_fija_e_integridad():
    t = (RAIZ / "static/ia/vision.js").read_text(encoding="utf-8")
    assert "tesseract.js@7.0.0/" in t and "tesseract.js-core@7.0.0" in t and "eng@1.0.0/" in t and t.count("sha384-") == 2
