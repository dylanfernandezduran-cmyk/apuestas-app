"""Auditoría de cierre del 24-dic-2026: una prueba por cada fallo que se reprodujo en la app publicada (docs/auditoria_cierre.md)."""
import json, os, pathlib, re, shutil, subprocess, time

import pytest

from server import alertas as AL, contrato as CT, history, revision as RV
from tests.test_contrato import db, pick      # noqa: F401  (mismo historial de prueba)
from server import record as R

RAIZ = pathlib.Path(__file__).resolve().parents[1]
lee = lambda f: (RAIZ / f).read_text(encoding="utf-8")
sin_node = pytest.mark.skipif(not shutil.which("node"), reason="sin node")


def node(codigo, entrada=None):
    r = subprocess.run(["node", "-e", codigo], input=json.dumps(entrada), capture_output=True, text=True, encoding="utf-8", cwd=RAIZ, timeout=60)
    assert r.returncode == 0, r.stderr[-1500:]
    return json.loads(r.stdout)


# ---------- datos personales
def test_ni_el_nombre_ni_la_ip_de_la_pc_se_publican():
    """lan.json llevaba el nombre y la IP de la PC del usuario al repo público, y el build los metía en la página."""
    malos = []
    for f in subprocess.run(["git", "ls-files"], capture_output=True, text=True, cwd=RAIZ).stdout.split("\n"):
        if not re.search(r"\.(py|js|html|json|sh|yml|webmanifest)$", f) or f.startswith("tests/") or not (RAIZ / f).exists(): continue
        t = lee(f)
        if re.search(r"DESKTOP-[A-Z0-9]{7}\b|\b192\.168\.\d{1,3}\.(?!1\b)\d{1,3}\b", t): malos.append(f)
    assert not malos, malos
    assert "lan.json" in lee(".gitignore") and "lan" not in re.findall(r"NRNM_STATIC=\{\{(.*?)\}\}", lee("scripts/build_static.py"))[0]


# ---------- workflows
def test_las_acciones_de_github_corren_en_node_24():
    """checkout@v4 y compañía corrían en Node 20, ya retirado: cada corrida avisaba. Estas son las primeras versiones mayores vigentes con Node 24."""
    minimo = {"checkout": 7, "setup-python": 7, "upload-artifact": 7, "upload-pages-artifact": 5, "deploy-pages": 5}
    vistos = set()
    for f in [*(RAIZ / ".github/workflows").glob("*.yml"), RAIZ / "scripts/pages.workflow.yml"]:
        for a, v in re.findall(r"uses:\s*actions/([a-z-]+)@v(\d+)", f.read_text(encoding="utf-8")):
            assert int(v) >= minimo[a], f"{f.name}: {a}@v{v}"; vistos.add(a)
    assert vistos == set(minimo)


@pytest.mark.skipif(not shutil.which("bash") or os.name == "nt", reason="necesita bash y date de GNU")
def test_la_misma_alerta_no_comenta_en_cada_corrida(tmp_path):
    """El issue #108 juntó 59 comentarios iguales en un día."""
    gh = tmp_path / "gh"; log = tmp_path / "log"
    gh.write_text(f"#!/bin/bash\necho \"$1 $2\" >> {log}\ncase \"$1 $2\" in 'issue list') echo 7;; 'issue view') cat {tmp_path}/ult;; esac\n"); gh.chmod(0o755)
    def corre(hace, titulo="Base grande"):
        log.write_text(""); (tmp_path / "ult").write_text(time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.time() - hace)))
        r = subprocess.run(["bash", str(RAIZ / "scripts/alerta.sh"), titulo, "x"], env=dict(os.environ, PATH=f"{tmp_path}:{os.environ['PATH']}", GH_TOKEN="x", REPO="a/b", NTFY_TOPIC=""), capture_output=True)
        assert r.returncode == 0; return "issue comment" in log.read_text()
    assert not corre(600) and corre(7 * 3600) and corre(600, "Revisión de un modelo")


# ---------- estados: ninguna salida anuncia lo que el contrato no aprueba
def test_alertas_solo_lo_aprobado(db):  # noqa: F811
    from server import mercados as ME, propvalor as PV
    c = R._c(); t = int(time.time()); ME._ensure(); PV._ensure(); RV._c()
    ids = [pick(c, start_ts=t + 7200, created_at=t - 60, eid=str(i), label=f"P{i} -3.5")["id"] for i in range(4)]
    for i, est in zip(ids, (CT.APROBADO, CT.ESPERAR, CT.PASS)): RV._guardar(c, "pick", i, t, "2 h", est, "x", "m", {})      # el cuarto no tiene estado todavía
    for i, (pr, bk, rs) in enumerate(((120, "FanDuel", 1), (120, "FanDuel", 0), (-200, "FanDuel", 1), (120, "BetMGM", 1))):
        c.execute("INSERT INTO extra_picks(league,eid,home,away,start_ts,code,mkt,sel,label,price,book,p_fair,ev,units,created_at,respaldo) VALUES('nhl',?,'A','B',?,'h1','ml','home','x',?,?,.5,3,1,?,?)", (str(i), t + 7200, pr, bk, t - 60, rs))
    c.commit(); P = AL.pending()
    assert [x["ref"] for x in P if x["kind"] == "pick"] == [ids[0]]
    est = {r["id"]: RV.extra(dict(r))[0] for r in _filas(c, "SELECT * FROM extra_picks")}
    assert {x["ref"] for x in P if x["kind"] == "extra"} == {k for k, v in est.items() if v == CT.APROBADO} and len(est) == 4 and list(est.values()).count(CT.APROBADO) == 1


def _filas(c, sql):
    q = c.execute(sql); n = [d[0] for d in q.description]
    return [dict(zip(n, r)) for r in q.fetchall()]


def test_escaner_lleva_el_estado_central(db):  # noqa: F811
    from server import escaner as ES, mercados as ME
    c = R._c(); t = int(time.time()); ME._ensure()
    for i, (bk, rs) in enumerate((("FanDuel", 1), ("FanDuel", 0), ("BetMGM", 1))):
        c.execute("INSERT INTO extra_picks(league,eid,home,away,start_ts,code,mkt,sel,label,price,book,p_fair,ev,units,created_at,respaldo) VALUES('nhl',?,'A','B',?,'h1','ml','home','x',120,?,.5,3,1,?,?)", (str(i), t + 7200, bk, t - 60, rs))
    c.commit(); X = {r["eid"]: r for r in ES.build(t)["rows"] if r.get("tipo") == "mercado extra"}
    assert "2" not in X and X["0"]["central"] == CT.APROBADO and X["1"]["central"] == CT.ESPERAR and X["1"]["motivo"]
    assert "único método con ganancia" not in lee("server/escaner.py")


@sin_node
def test_la_campana_solo_cuenta_lo_aprobado():
    """Salían como «Otro mercado con valor» y con unidades ocho apuestas que el contrato tiene en ESPERAR."""
    t = time.time() + 7200; B = dict(price=120, book="FanDuel", units=1, league="nhl", eid="1", start_ts=t)
    E = {"/api/mercados": dict(picks=[dict(B, id=1, label="A", estado="APROBADO"), dict(B, id=2, label="B", estado="ESPERAR", motivo="ninguna otra casa respalda la cuota"), dict(B, id=3, label="C", estado="PASS"), dict(B, id=4, label="D", estado="INVALIDADO")]),
         "/api/props_valor": dict(picks=[dict(B, id=5, player="X", side="over", line=1.5, label="Tiros"), dict(B, id=6, player="Y", side="over", line=1.5, label="Tiros", calidad=dict(estado="pendiente"))]), "/api/retos": {}}
    out = node("""const fs=require('fs'),s=fs.readFileSync('static/pizarra.js','utf8'),a=s.indexOf('async function pzInbox('),b=s.indexOf('function pzWhen(',a),E=JSON.parse(fs.readFileSync(0,'utf8'));
      const v4items=async()=>[],v4get=async r=>E[r],pzAm=x=>''+x,pzU=x=>x+'u',pzSg=x=>''+x,pzPc=x=>''+x; const f=new Function('v4items','v4get','pzAm','pzU','pzSg','pzPc',s.slice(a,b)+';return pzInbox();');
      f(v4items,v4get,pzAm,pzU,pzSg,pzPc).then(x=>console.log(JSON.stringify(x)));""", E)
    X = {x["k"]: x for x in out}
    assert set(X) == {"x:1", "x:2", "pr:5", "pr:6"} and {k for k, x in X.items() if x["ok"]} == {"x:1", "pr:5"}
    assert "en espera" in X["x:2"]["t"] and "1u" not in X["x:2"]["b"] and "respalda" in X["x:2"]["b"] and "espera" in X["pr:6"]["t"] and "1u" in X["x:1"]["b"]


# ---------- recarga sola
@sin_node
@pytest.mark.parametrize("tiene,html,abierto,escribe,espera", [
    (["a.js?v=1", "ia/motor.js?v=8"], ["a.js?v=1"], False, False, "nada"),      # el fallo: módulos del asistente cargados bajo pedido
    (["a.js?v=1"], ["a.js?v=2"], False, False, "recarga"),
    (["a.js?v=1"], ["a.js?v=2"], True, False, "aviso"),
    (["a.js?v=1"], ["a.js?v=2"], False, True, "aviso"),
    (["a.js?v=1"], [], False, False, "nada")])
def test_version_no_recarga_sola(tiene, html, abierto, escribe, espera):
    out = node("""const fs=require('fs'),vm=require('vm'),E=JSON.parse(fs.readFileSync(0,'utf8')); let fn=[],banner=false; const ss={}; const loc={pathname:'/',search:'',hash:'#/x'}; let ido=null; Object.defineProperty(loc,'href',{set:v=>{ido=v;},get:()=>'/'});
      const g={console,Date,Promise,setTimeout:f=>{fn.push(f);},setInterval:f=>{fn.push(f);},sessionStorage:{getItem:k=>k in ss?ss[k]:null,setItem:(k,v)=>{ss[k]=v;},removeItem:k=>{delete ss[k];}},location:loc,fetch:async()=>({ok:true,text:async()=>E.html.map(x=>`<script src="${x}"></`+`script>`).join('')}),
        document:{scripts:E.tiene.map(x=>({getAttribute:()=>x})),visibilityState:'visible',hidden:false,activeElement:{tagName:E.escribe?'TEXTAREA':'BODY'},getElementById:i=>i==='nia'&&E.abierto?{hidden:false}:null,createElement:()=>({style:{},setAttribute(){},addEventListener(){}}),body:{appendChild(){banner=true;}},addEventListener:(n,f)=>fn.push(f)},addEventListener:(n,f)=>fn.push(f)}; g.window=g;
      vm.createContext(g); vm.runInContext(fs.readFileSync('static/version.js','utf8'),g);
      (async()=>{ const L=fn.slice(0,1); for(const f of L){ await f(); } await new Promise(r=>setImmediate(r)); await new Promise(r=>setImmediate(r)); console.log(JSON.stringify(ido?'recarga':banner?'aviso':'nada')); })();""", dict(tiene=tiene, html=html, abierto=abierto, escribe=escribe))
    assert out == espera


# ---------- frontend
def test_props_no_pide_historial_inexistente_y_copiar_espera():
    assert "Math.max(C.d.hist_n||0,(C.d.games||[]).length) && !window.NRNM_STATIC" in lee("static/props.js")
    assert "await navigator.clipboard.writeText(topic)" in lee("static/pizarra.js")


def test_revision_de_modelo_avisa_una_vez_por_modelo():
    """Al llegar de golpe a 600 resultados se abrían tres issues del mismo modelo (150, 300 y 600)."""
    t = lee("server/evaluacion.py"); i = t.index("alta = None"); assert t.index("if alta: nuevas.append(alta)") > i and t.count("nuevas.append(") == 1


# ---------- asistente: las preguntas que fallaron en la auditoría
@sin_node
def test_asistente_preguntas_de_la_auditoria():
    P = ["¿Debo apostar en los Knicks hoy?", "¿Cuánto perdimos en NHL?", "¿Me armas un parlay?", "¿Qué fuentes de datos están caídas?", "EV de una probabilidad de 55% que paga 1.95", "¿Qué significa ESPERAR?", "¿Cómo va nuestro récord?"]
    out = node("""const {crear}=require('./tests/ia/arnes.cjs'); const P=JSON.parse(require('fs').readFileSync(0,'utf8')); (async()=>{ const o=[]; for(const q of P){ const {IA,cx}=crear(null); const R=await IA.responder(q,{cx,ctx:{},modo:'rapido'}); o.push(R.texto||R); } console.log(JSON.stringify(o)); })().catch(e=>{ console.error(e); process.exit(1); });""", P)
    T = [json.dumps(x, ensure_ascii=False) for x in out]
    assert re.search(r"APROBADO|ESPERAR|PASS|INVALIDADO|[Ee]n espera|no (la|lo) aprueba|aprobad", T[0])
    assert "NHL" in T[1] and "ROI" in T[1]
    assert "No armo parlays" in T[2]
    assert re.search(r"\+7\.[23]%", T[4]) and "1.950" in T[4]                # 0.55 × 1.95 − 1 = 7.25 %; redondeaba a −105 y daba 7.4
    assert "inclinaciones" in T[6]


# ---------- métricas
def test_mejor_que_pinnacle_exige_evidencia(monkeypatch):
    """Córners salía «mejor» en verde con 40 partidos y 0.0013 de Brier de diferencia; la evaluación formal decía «sin diferencia demostrada»."""
    import random
    from server import metricas as MT
    rnd = random.Random(3); base = [dict(g=str(i // 3), pp=.5, y=int(rnd.random() < .5), clv=0) for i in range(120)]
    def con(pm):
        monkeypatch.setattr(MT, "_tables", lambda: {"cc_preds"})
        monkeypatch.setattr(MT, "_q", lambda sql, a=(): [dict(r, pm=pm(r)) for r in base] if "<>'hcp'" in sql else [])
        return MT.prospectivo()["Córners por equipo y total"]
    x = con(lambda r: .5 + rnd.uniform(-.03, .03)); assert x["veredicto"] == "sin diferencia demostrada" and not x["mejor_que_pinnacle"] and x["partidos"] == 40
    assert con(lambda r: .8 if r["y"] else .2)["veredicto"] == "mejor" and con(lambda r: .2 if r["y"] else .8)["veredicto"] == "peor"
    assert con(lambda r: r["pp"])["veredicto"] == "es el mismo precio"
