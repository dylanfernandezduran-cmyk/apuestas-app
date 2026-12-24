"""li-v1: impacto de alineación en props de NBA. Paridad con el laboratorio, sin mirar el futuro, reevaluación que no toca el original,
control de calidad y registro de errores."""
import json, random, re, shutil, subprocess, sys
from pathlib import Path

import pytest

from server import alineacion as A, errores_props as E, history, impacto as I

RAIZ = Path(__file__).resolve().parents[1]
SUGGS, WAGNER, ORL, CHA = "4432165", "4566434", "19", "30"
TS = 1798070400          # 2026-12-24 00:00 UTC, inicio de Charlotte en Orlando


@pytest.fixture(scope="module")
def H(): return A.Historia(A._semilla())


def _id(H, n): return next(k for k, v in H.nombre.items() if v == n)


def _fuera(H, team):
    pool = {p for (t, p) in H.pos if t == team}; return {p for p in pool if H.estado(team, H.eq[team][-1][1], p) == "fuera"}


# ---------- motor
def test_paridad_con_el_laboratorio(H):
    """La versión de producción (sin pandas) da la misma media que la evaluada en la prueba."""
    F = json.loads((RAIZ / "tests/fixtures/alineacion_paridad.json").read_text(encoding="utf-8"))["filas"]; assert len(F) == 40
    for r in F:
        fu = {p for (t, p) in H.pos if t == r["team"] and H.estado(r["team"], r["eid"], p) == "fuera"}; ti = {p for p, q in H.box[(r["team"], r["eid"])].items() if q["tit"]}
        for m, t in (("LI", None), ("LI-C", ti)):
            p = A.proyectar(A.variables(H, r["pid"], r["team"], r["opp"], r["ts"], r["local"], fu, titulares=t))
            for s in A.STATS:
                assert p["stats"][s]["mu"] == pytest.approx(r["mu"][m][s], rel=2e-5, abs=2e-5); assert p["stats"][s]["base"] == pytest.approx(r["mu"]["BASE"][s], rel=2e-5, abs=2e-5)


def test_no_mira_el_futuro(H):
    """Con el historial cortado en la fecha del partido salen las mismas variables que con el historial completo."""
    F = json.loads((RAIZ / "tests/fixtures/alineacion_paridad.json").read_text(encoding="utf-8"))["filas"]; S = A._semilla()
    for r in sorted(F, key=lambda x: x["ts"])[2::12]:
        t = r["team"]; H2 = A.Historia([f for f in S if f[1] < r["ts"]]); hoy = _fuera(H2, t)
        despues = {p for (q, p) in H.pos if q == t} - {p for (q, p) in H2.pos if q == t}          # llegaron al equipo más tarde: ese día no estaban
        a, b = A.variables(H, r["pid"], t, r["opp"], r["ts"], r["local"], hoy | despues), A.variables(H2, r["pid"], t, r["opp"], r["ts"], r["local"], hoy)
        num = lambda x: {k: v for k, v in x.items() if isinstance(v, (int, float))}
        assert num(a) == pytest.approx(num(b), abs=1e-9)          # el orden de la suma cambia el último decimal (4e-15) de una corrida a otra


def test_probabilidad_de_la_linea():
    for mu, r in ((.4, 3), (5.2, 14), (24.8, 20)):
        assert 0 < A.p_mas(mu, r, 5.5) < 1 and A.p_mas(mu, r, .5) > A.p_mas(mu, r, 5.5)
    pm = lambda k, mu=5.0, r=12.0: A.p_mas(mu, r, k - .5) - A.p_mas(mu, r, k + .5)
    assert sum(pm(k) for k in range(1, 60)) + (1 - A.p_mas(5.0, 12.0, .5)) == pytest.approx(1, abs=1e-9)
    assert A.p_mas(5.0, 12.0, 6) == pytest.approx(A.p_mas(5.0, 12.0, 6.5) / (1 - pm(6)))          # línea entera: el empate se devuelve


def test_caso_suggs(H):
    """23-dic: con lo que se sabía al registrar, la condicionada bajaba el Menos de 5.5 de 61% a 54%. Con Wagner en la cancha, 66%."""
    fu = _fuera(H, ORL) | {_id(H, "Jase Richardson")}; w = _id(H, "Franz Wagner"); assert w in fu
    f = lambda q: A.proyectar(A.variables(H, SUGGS, ORL, CHA, TS, 1, q)); a, b = f(fu), f(fu - {w}); s, z = a["stats"]["ast"], b["stats"]["ast"]
    assert 1 - A.p_mas(s["base"], s["r_base"], 5.5) == pytest.approx(.615, abs=.01); assert 1 - A.p_mas(s["mu"], s["r"], 5.5) == pytest.approx(.536, abs=.01)
    assert 1 - A.p_mas(z["mu"], z["r"], 5.5) == pytest.approx(.658, abs=.012); assert a["minutos"] > a["min_base"] + 1.5


def test_una_baja_vieja_ya_esta_contada(H):
    """Banchero llevaba 26 partidos fuera: su hueco ya está en la ventana. Wagner (5 partidos), sólo en parte."""
    x = A.variables(H, SUGGS, ORL, CHA, TS, 1, _fuera(H, ORL))["vacantes"]
    assert x.get(_id(H, "Paolo Banchero"), {"cambio": 0})["cambio"] < .05; assert .3 < x[_id(H, "Franz Wagner")]["cambio"] < .9


def test_grafica_usa_la_misma_formula():
    if not shutil.which("node"): pytest.skip("sin node")
    js = (RAIZ / "static/alineacion.js").read_text(encoding="utf-8"); f = "\n".join(l for l in js.splitlines() if l.startswith(("function aliPmf", "function aliMas")))
    c = [(5.54, 13.2, 5.5), (24.8, 18.1, 24.5), (1.2, 4.4, 1.5), (7, 9, 7)]
    r = subprocess.run(["node", "-e", f + f"\nprocess.stdout.write(JSON.stringify({json.dumps(c)}.map(x=>aliMas(...x))),()=>process.exit(0))"], capture_output=True, text=True, timeout=30)
    assert json.loads(r.stdout) == pytest.approx([A.p_mas(*x) for x in c], abs=1e-9)


def test_boxscore_de_espn():
    j = {"header": {"season": {"year": 2027, "type": 2}, "competitions": [{"date": "2026-12-24T00:00Z", "status": {"type": {"completed": False}}, "competitors": []}]}, "boxscore": {"players": []}}
    assert not A.parse(j)          # un partido sin terminar no entra al historial


# ---------- reevaluación y calidad
@pytest.fixture()
def caso(db, H, monkeypatch):
    c = history._open(); now = TS - 3900
    from server import propvalor as PV, injuries as INJ, lineups as LU
    c.execute("""CREATE TABLE IF NOT EXISTS prop_picks(id INTEGER PRIMARY KEY, league TEXT, eid TEXT, aid TEXT, player TEXT, team TEXT, key TEXT, label TEXT, side TEXT, line REAL, price INTEGER, book TEXT, p_pin REAL, p_model REAL, ev REAL, mu REAL,
              units REAL, start_ts INTEGER, home TEXT, away TEXT, created_at INTEGER, close_p REAL, status TEXT, actual REAL, result_u REAL, graded_at INTEGER)""")
    for q in ("CREATE TABLE IF NOT EXISTS inj_cur(league TEXT, pid TEXT, team_id TEXT, name TEXT, pos TEXT, status TEXT, bucket TEXT, detail TEXT, since TEXT, seen INTEGER)",
              "CREATE TABLE IF NOT EXISTS inj_events(league TEXT, pid TEXT, team_id TEXT, ts INTEGER, kind TEXT, old TEXT, new TEXT)", "CREATE TABLE IF NOT EXISTS lineup_snap(league TEXT, eid TEXT, team_id TEXT, ts INTEGER, status TEXT, players TEXT)"): c.execute(q)
    for n in ("Franz Wagner", "Paolo Banchero", "Goga Bitadze", "Jase Richardson"):
        c.execute("INSERT INTO inj_cur(league,pid,team_id,name,pos,status,bucket,detail,since,seen) VALUES('nba',?,?,?,'F','Out','out','Tobillo','2026-12-20',?)", (_id(H, n), ORL, n, now - 300))
    c.execute("INSERT INTO prop_picks VALUES(1766,'nba','401910173',?,'Jalen Suggs','ORL','ast','Asistencias','under',5.5,-108,'DraftKings',.561,.5889,8.05,5.2,2.0,?,'Orlando Magic','Charlotte Hornets',?,.561,'PENDIENTE',NULL,NULL,NULL)", (SUGGS, TS, now - 60)); c.commit()
    g = dict(id="401910173", date="2026-12-24T00:00Z", home=dict(id=ORL, name="Orlando Magic"), away=dict(id=CHA, name="Charlotte Hornets"))
    pick = lambda: I._q("SELECT * FROM prop_picks WHERE id=1766")[0]
    return dict(c=c, now=now, g=g, pick=pick, ver=lambda t=0: I.reevaluar(H, [pick()], {"_juegos": [g]}, now + t)[1766])


def test_reevaluacion_no_toca_el_original(caso, H):
    antes = caso["pick"](); q = caso["ver"](); assert q["estado"] in ("completo", "reservas") and len(q["historia"]) == 1 and q["historia"][0]["fase"] == "original"
    assert q["p_li"] < q["p_base"] and q["p_li"] == pytest.approx(.536, abs=.02)
    caso["ver"](300); assert I._q("SELECT COUNT(*) n FROM prop_reeval")[0]["n"] == 1          # sin cambios no se guarda otra fila
    caso["c"].execute("INSERT INTO inj_cur(league,pid,team_id,name,pos,status,bucket,detail,since,seen) VALUES('nba',?,?,'Desmond Bane','G','Out','out','Rodilla','2026-12-23',?)", (_id(H, "Desmond Bane"), ORL, caso["now"] + 500)); caso["c"].commit()
    q = caso["ver"](600); assert [h["fase"] for h in q["historia"]] == ["original", "actualizada"] and "Nueva baja: Desmond Bane" in q["historia"][1]["motivos"]
    assert q["historia"][0]["p_li"] != q["historia"][1]["p_li"]; assert caso["pick"]() == antes          # el pick registrado sigue idéntico


def test_datos_viejos_o_jugador_en_duda_quedan_pendientes(caso):
    c = caso["c"]; c.execute("UPDATE inj_cur SET seen=?", (caso["now"] - 6 * 3600,)); c.commit(); q = caso["ver"](); assert q["estado"] == "pendiente" and any(p["k"] == "datos" and p["ok"] == "falla" for p in q["puntos"])
    c.execute("UPDATE inj_cur SET seen=?", (caso["now"],)); c.execute("INSERT INTO inj_cur(league,pid,team_id,name,pos,status,bucket,detail,since,seen) VALUES('nba',?,?,'Jalen Suggs','G','Day-To-Day','dtd','Espalda','2026-12-23',?)", (SUGGS, ORL, caso["now"])); c.commit()
    q = caso["ver"](60); assert q["estado"] == "pendiente" and any(p["k"] == "jugador" and p["ok"] == "falla" for p in q["puntos"])


def test_precio_que_ya_no_paga(caso):
    c = caso["c"]; c.execute("UPDATE prop_picks SET close_p=.49"); c.commit(); q = caso["ver"](); assert q["estado"] == "sin_valor" and q["ev"] < 0
    assert I._estado([dict(k="precio", ok="falla"), dict(k="datos", ok="falla")]) == "pendiente" and I._estado([dict(k="x", ok="ok")]) == "completo" and I._estado([dict(k="x", ok="aviso")]) == "reservas"


def test_despues_del_inicio_no_se_reevalua(caso, H): assert I.reevaluar(H, [caso["pick"]()], {"_juegos": [caso["g"]]}, TS + 60) == {}


def test_payload_del_partido(caso, H):
    J = I.juego(H, caso["g"], {}, caso["now"]); assert J["experimental"] and {e["id"] for e in J["equipos"]} == {ORL, CHA}; o = next(e for e in J["equipos"] if e["id"] == ORL)
    assert "Franz Wagner" in [a["nombre"] for a in o["ausentes"]]; assert not {a["id"] for a in o["ausentes"]} & {j["id"] for j in o["jugadores"]}
    s = next(j for j in o["jugadores"] if j["id"] == SUGGS); assert set(s["stats"]) == set(A.STATS) and s["stats"]["ast"]["mu"] > s["stats"]["ast"]["base"]; assert "blk" in J["acepta"] and not J["acepta"]["blk"] and J["acepta"]["ast"]
    assert len(json.dumps(J)) < 90000


# ---------- registro de errores
def _graba(n, gana, hechos=("natural",), base=5000, eid=None, key=("Puntos", "over")):
    c = history._open(); E._c()
    for i in range(n):
        w = i < gana; k = base + i
        c.execute("INSERT INTO prop_picks(id,league,eid,aid,player,team,key,label,side,line,price,book,p_pin,p_model,ev,mu,units,start_ts,home,away,created_at,close_p,status,actual,result_u,graded_at) VALUES(?,'nba',?,'1','X','ORL','pts',?,?,10.5,-110,'DK',.55,.56,3,11,1,?, 'A','B',?,.55,?,?,0,0)", (k, eid or f"e{k}", key[0], key[1], TS + i, TS - 9000, "GANADO" if w else "PERDIDO", 12 if w else 8))
        c.execute("INSERT INTO prop_errores VALUES(?,?,?,?,?)", (k, E.VER, TS, json.dumps(list(hechos)), "{}"))
    c.commit()


def test_un_patron_necesita_muestra_y_evidencia(caso):
    _graba(20, 4, ("minutos",), 5000); _graba(60, 33, ("natural",), 6000); d = {h["nombre"]: h for h in E.tablero()["hechos"]}
    assert d["Minutos"]["pct"] == 20.0 and not d["Minutos"]["concluye"] and not d["Minutos"]["significativo"]          # 20 casos no alcanzan aunque se vean mal
    assert d["Variabilidad natural"]["concluye"] and not d["Variabilidad natural"]["significativo"]
    _graba(60, 15, ("rol",), 7000); d = {h["nombre"]: h for h in E.tablero()["hechos"]}; assert d["Cambios de rol"]["significativo"]          # 25% contra 55% en 60 casos sí


def test_props_del_mismo_partido_no_inflan_la_evidencia(caso):
    _graba(40, 12, ("rol",), 5000, eid="unico"); x = next(h for h in E.tablero()["hechos"] if h["nombre"] == "Cambios de rol"); assert x["n"] == 40 and not x["significativo"]


def test_analiza_igual_ganados_y_perdidos(caso, H):
    e = H.eq[ORL][-1]; b = H.box[(ORL, e[1])][SUGGS]; r = dict(caso["pick"](), eid=e[1], start_ts=e[0], created_at=e[0] - 3600, line=b["ast"] - .5, actual=float(b["ast"]), status="PERDIDO")
    a = E.analizar(H, r); g = E.analizar(H, dict(r, side="over", status="GANADO")); assert a["hechos"] == g["hechos"] and "liquidacion" not in a["hechos"]
    assert "liquidacion" in E.analizar(H, dict(r, actual=b["ast"] + 3.0))["hechos"]; assert "implementacion" in E.analizar(H, dict(r, p_pin=.80))["hechos"]


# ---------- integración
def test_tablas_protegidas_y_agrupacion_por_partido():
    from server import almacen; assert {"li_box", "prop_reeval", "prop_errores"} <= set(almacen.PROTEGIDAS)
    assert 'startswith("li-")' in (RAIZ / "server/evaluacion.py").read_text(encoding="utf-8")


def test_el_pick_publicado_no_cambia(caso, monkeypatch):
    import asyncio, copy
    async def ctx(now=None): return dict(H=A.Historia(A._semilla()), juegos=[caso["g"]], planteles={"_juegos": [caso["g"]]})
    monkeypatch.setattr(I, "contexto", ctx); b = dict(picks=[caso["pick"]()]); a = copy.deepcopy(b["picks"][0]); d = asyncio.run(I.enriquecer(b, caso["now"]))
    q = d["picks"][0].pop("calidad"); assert d["picks"][0] == a and q["estado"] in I_ESTADOS and "li_error" not in d


I_ESTADOS = ("completo", "reservas", "sin_valor", "pendiente")


def test_ruta_solo_nba():
    from fastapi.testclient import TestClient
    from server.main import app
    c = TestClient(app); assert c.get("/api/alineacion/nhl/401").status_code == 404 and c.get("/api/alineacion/nba/abc").status_code == 404


def test_interfaz_conectada():
    h, sw, pr, pz = ((RAIZ / "static" / f).read_text(encoding="utf-8") for f in ("index.html", "sw.js", "props.js", "pizarra.js"))
    v = re.search(r"alineacion\.js\?v=\d+", h)[0]; assert v in sw and 'id="pimp"' in pr and "pImpacto()" in pr and "aliChip(p.calidad)" in pz and "aliErrores(b)" in pz


def _ia(*q):
    r = subprocess.run(["node", "--no-warnings", "-e", "const {crear}=require('./tests/ia/arnes.cjs');(async()=>{const {IA,cx}=crear(null),o=[];for(const q of JSON.parse(process.argv[1])){const R=await IA.responder(q,{cx,ctx:{},modo:'rapido'}),t=IA.textoPlano(R);o.push({t,i:R.intent,h:R.pasos.map(p=>p.n),av:R.avisos.join(' '),malas:IA.verificar(t,R.resultados,[q]).malas})}process.stdout.write(JSON.stringify(o),()=>process.exit(0))})()", json.dumps(q, ensure_ascii=False)],
                       cwd=RAIZ, capture_output=True, text=True, encoding="utf-8", timeout=60)
    assert r.returncode == 0, r.stderr[-800:]; return json.loads(r.stdout)


@pytest.mark.skipif(not shutil.which("node"), reason="sin node")
def test_asistente_explica_las_ausencias():
    a, b, c, d, e = _ia("¿Cómo afecta la baja de Franz Wagner a las asistencias de Jalen Suggs?", "¿Cuántas asistencias da Suggs sin Wagner?", "¿Quién absorbe la baja de Franz Wagner?", "¿Por qué se pierden los props?", "¿Cuánto cambia el partido si no juega Franz Wagner?")
    for x in (a, b): assert x["i"] == "impacto" and "impacto_alineacion" in x["h"] and "Sin Franz Wagner promedia" in x["t"] and "en 35 partidos" in x["t"] and "No encuentro" not in x["t"] and "experimental" in x["av"]
    assert "Los que más suben" in c["t"] and "Jalen Suggs" in c["t"]; assert "patrón comprobado" in d["t"] and "props de NBA" in d["t"]; assert "no mide" in e["t"]
    assert not any(x["malas"] for x in (a, b, c, d, e))


def test_el_worker_acepta_todas_las_herramientas():
    """El relevo rechaza la petición si la app manda más herramientas que su tope."""
    n = len(re.findall(r'^  \{"name"', (RAIZ / "worker/src/herramientas.js").read_text(encoding="utf-8"), re.M)); t = int(re.search(r"herramientas: (\d+), salida", (RAIZ / "worker/src/index.js").read_text(encoding="utf-8"))[1]); assert 0 < n <= t


@pytest.mark.skipif(not shutil.which("node"), reason="sin node")
def test_ia_explica_acarreos_de_nfl_y_no_inventa_otras_estadisticas():
    a, b = _ia("¿Cómo afectan las bajas a los acarreos de D'Andre Swift?", "¿Cómo afectan las lesiones de los Packers a los acarreos de Josh Jacobs?")
    for r, n in ((a, "Swift"), (b, "Jacobs")): assert n in r["t"] and "acarreos con quien juega hoy" in r["t"] and "Pinnacle sin margen" in r["t"] and not r["malas"], r


@pytest.mark.skipif(not shutil.which("node"), reason="sin node")
def test_ia_habla_del_equipo_por_el_que_se_pregunta():
    """En el sitio, «las bajas de los Hornets» empezaba con Franz Wagner, que es de Orlando."""
    a, b, c = _ia("¿Cómo afectan las lesiones de los Hornets?", "¿Quién absorbe las bajas de Orlando?", "¿Cómo afectan las bajas al partido Hornets Magic?")
    assert "Wagner" not in a["t"] and "Charlotte Hornets" in a["t"] and "Orlando Magic: bajas" not in a["t"]; assert "Franz Wagner" in b["t"] and "Charlotte Hornets: " not in b["t"]
    assert "Orlando Magic" in c["t"] and "Charlotte Hornets" in c["t"]; assert not any(x["malas"] for x in (a, b, c))
