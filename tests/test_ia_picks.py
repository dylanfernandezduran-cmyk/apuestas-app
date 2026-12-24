"""NRNM Intelligence: pedir picks por liga, fecha y con errores de dedo. Datos de prueba sintéticos (sólo existen aquí): se comprueba
que no salte de deporte, que sólo muestre picks aprobados que coinciden con la predicción y que ordene por valor esperado."""
import datetime, json, pathlib, shutil, subprocess
import pytest

RAIZ = pathlib.Path(__file__).resolve().parents[1]
pytestmark = pytest.mark.skipif(not shutil.which("node"), reason="sin node")


def _items():
    # fechas relativas a ahora (CDMX): hoy, mañana, y un NHL hoy
    today = datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=-6)))
    def iso(h, day=0):
        d = today.replace(hour=h, minute=0, second=0, microsecond=0) + datetime.timedelta(days=day)
        return d.astimezone(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%MZ")
    def game(league, sport, home, away, hid, day=0, hour=15):
        return dict(id=hid, league=league, sport=sport, date=iso(hour, day),
                    home=dict(name=home, abbr=home[:3].upper()),
                    away=dict(name=away, abbr=away[:3].upper()))
    def item(g, status, ev, edge, side="home", published=None, conf="Media", agree=True, reason=None, label=None):
        published = (status == "PICK") if published is None else published
        lean = dict(status=status if status != "PASS" else "PASS", market="ML", side=side, label=label or (g["home"]["name"]+" ML"), ev=ev, edge=edge,
                    p_final=0.55, p_nv=0.48, price=-110, price_txt="-110")
        pred = dict(winner=dict(side=side if agree else ("away" if side == "home" else "home"), p=0.55, probs={}),
                    score=dict(home=2, away=1), total=dict(side="under", label="Menos de 2.5"))
        return dict(game=g, lean=lean, status=status, published=published, approved=published,
                    confidence=dict(level=conf), pred=pred, discard_reason=reason)
    return [
        item(game("uefa.nations","futbol","Germany","Netherlands","n1",0,19), "REVISAR", -6.4, 0.3, reason="divergencia alta"),
        item(game("uefa.nations","futbol","Switzerland","Scotland","n2",0,19), "PASS", -8.0, -0.2, reason="EV≤0"),
        item(game("uefa.nations","futbol","Greece","Serbia","n3",1,19), "PICK", 4.2, 3.1, conf="Alta"),
        item(game("uefa.nations","futbol","Wales","Portugal","n4",1,19), "PICK", 7.5, 2.0, conf="Media"),
        item(game("uefa.champions","futbol","Real Madrid","Liverpool","c1",0,16), "PICK", 12.0, 5.0, conf="Alta"),
        item(game("concacaf.nations.league","futbol","Mexico","Jamaica","m1",1,20), "REVISAR", -5.0, 0.2, reason="muestra pequeña"),
        item(game("fifa.friendly","futbol","Argentina","Costa Rica","f1",1,17), "PASS", -3.0, 0.1),
        item(game("fifa.friendly","futbol","Brazil","Singapore","f2",1,4), "PICK", 2.2, 1.1, conf="Baja"),
        item(game("eng.1","futbol","Arsenal","Chelsea","e1",0,23), "PICK", 3.3, 2.2, conf="Media"),
        item(game("mex.1","futbol","América","Pumas","x1",0,20), "PICK", 1.8, 1.4, conf="Media"),
        item(game("ger.1","futbol","Bayern","Dortmund","g1",0,14), "PICK", 5.0, 2.5, conf="Alta"),
        item(game("esp.1","futbol","Barcelona","Valencia","s1",0,15), "REVISAR", -2.0, 0.4),
        item(game("ita.1","futbol","Inter","Milan","i1",0,14), "PICK", 2.5, 1.0, conf="Baja"),
        item(game("nba","nba","Toronto Raptors","New York Knicks","b1",0,19), "PASS", -0.15, 1.8, label="Toronto Raptors +4.5"),
        item(game("nba","nba","Milwaukee Bucks","Atlanta Hawks","b2",0,19), "REVISAR", -3.0, 2.0),
        item(game("nhl","nhl","Edmonton Oilers","Philadelphia Flyers","h1",0,18), "PASS", -2.6, 0.6, label="Edmonton Oilers ML"),
        item(game("nfl","nfl","Kansas City Chiefs","Buffalo Bills","f3",0,19), "PICK", 6.1, 4.0, conf="Alta"),
        item(game("mlb","mlb","Yankees","Red Sox","y1",1,19), "PICK", 2.0, 1.2, conf="Media"),
        item(game("atp","tenis","Alcaraz","Sinner","t1",0,13), "PASS", -1.2, 0.2),
        # pick que contradice la predicción: no debe entrar a 'mejores'
        item(game("uefa.nations","futbol","Italy","Belgium","n5",0,16), "PICK", 20.0, 8.0, conf="Alta", agree=False, published=True, label="Belgium ML"),
    ]


@pytest.fixture(scope="module")
def pregunta():
    """Contesta todas las preguntas de una vez con el código que corre en el navegador."""
    qs = [q for q, _, _ in CASOS] + EXTRA
    codigo = """const {crear}=require('./tests/ia/arnes.cjs'); const E=JSON.parse(require('fs').readFileSync(0,'utf8'));
      const vacio={games:[],items:[]}, {IA,cx}=crear(null,{ahora:E.ahora,interceptar:r=>/^\/api\/picks\?scope=(24|72)h$/.test(r)?{items:E.items,generated:E.ahora}:/movimientos|games|home/.test(r)?vacio:undefined});
      (async()=>{ const o={}; for(const q of E.qs){ const R=await IA.responder(q,{cx,ctx:{},modo:'rapido'}); o[q]={i:R.intent,t:IA.textoPlano(R)+' '+JSON.stringify(R.bloques),h:R.pasos.map(p=>p.n)}; } console.log(JSON.stringify(o)); })().catch(e=>{ console.error(e); process.exit(1); });"""
    r = subprocess.run(["node", "-e", codigo], cwd=RAIZ, input=json.dumps(dict(qs=qs, items=_items(), ahora=int(datetime.datetime.now().timestamp()))), capture_output=True, text=True, encoding="utf-8", timeout=60)
    assert r.returncode == 0, r.stderr[-1500:]
    d = json.loads(r.stdout)
    return lambda q: d[q]


CASOS = [
    ("dame los mejores picks de uefa liga de naciines", ["Liga de Naciones UEFA", "Wales ML", "Greece ML"], ["Oilers", "Raptors", "Chiefs", "por edge", "Real Madrid"]),
    ("mejores picks de liga de naciones", ["Liga de Naciones UEFA"], ["Oilers", "Raptors"]),
    ("picks de la nations league", ["Liga de Naciones UEFA"], ["Oilers"]),
    ("mejores picks de concacaf", ["CONCACAF", "no tiene un pick"], ["Oilers", "Wales ML", "Raptors"]),
    ("picks de amistosos", ["Amistosos", "Brazil"], ["Oilers", "Wales ML"]),
    ("mejores picks de la premier", ["Arsenal"], ["Oilers", "Wales ML"]),
    ("mejores picks de liga mx", ["América"], ["Oilers", "Arsenal"]),
    ("picks de champions", ["Real Madrid"], ["Wales ML", "Oilers"]),
    ("mejores picks de nba hoy", ["NBA", "ninguno"], ["Chiefs", "Wales ML", "Mejores picks (por EV"]),
    ("mejores picks de la nfl", ["Chiefs"], ["Raptors", "Wales ML"]),
    ("picks de hockey", ["NHL", "no"], ["Chiefs"]),
    ("picks de beisbol", ["Yankees"], ["Chiefs", "Wales"]),
    ("mejores picks de tenis", ["tenis", "no"], ["Chiefs"]),
    ("mejores picks de hoy de futbol", [], ["Oilers", "Yankees"]),
    ("que me recomiendas en la bundesliga", ["Bayern"], ["Oilers"]),
    ("picks de serie a", ["Inter"], ["Oilers"]),
    ("mejores picks de laliga", ["LaLiga", "no"], ["Oilers"]),
    ("picks de uefa", ["Real Madrid", "Wales ML"], ["Oilers", "Raptors"]),
    ("mejores picks de burdesliga", ["Bayern"], ["Oilers"]),
    ("picks de la premir league", ["Arsenal"], ["Oilers"]),
    ("mejores picks de nacioens", ["Liga de Naciones UEFA"], ["Oilers"]),
    ("picks de champins", ["Real Madrid"], ["Wales ML"]),
    ("mejores picks de amistozos", ["Amistosos"], ["Oilers"]),
    ("mejores picks", [], ["por edge", "Oilers", "Raptors", "Belgium ML"]),
    ("mejores picks hoy", [], ["por edge", "Oilers"]),
    ("mejores picks manana", [], ["Oilers"]),
    ("mejores picks mañana", [], ["Oilers"]),
    ("dame los mejores picks de uefa liga de naciones", ["Liga de Naciones UEFA"], ["Oilers"]),
    ("picks para la liga de campeones", ["Real Madrid"], ["Wales ML"]),
    ("que apuesto en los amistosos internacionales", ["Amistosos"], ["Oilers"]),
]
EXTRA = ["arma un parlay de nba", "record de hoy"]


def test_picks_por_liga_fecha_y_con_errores_de_dedo(pregunta):
    mal = [(q, [x for x in si if x not in pregunta(q)["t"]], [x for x in no if x in pregunta(q)["t"]]) for q, si, no in CASOS]
    mal = [m for m in mal if m[1] or m[2] or pregunta(m[0])["h"] != ["picks"]]
    assert not mal, "\n".join(map(str, mal))


def test_orden_por_valor_y_sin_contradicciones(pregunta):
    t = pregunta("mejores picks de liga de naciones")["t"]
    assert t.index("Wales ML") < t.index("Greece ML")      # VE 7.5 antes que 4.2
    assert "Belgium ML" not in t and "contradice" not in t.split("[")[0]


def test_manana_no_lista_lo_de_hoy_y_otras_intenciones(pregunta):
    t = pregunta("mejores picks mañana")["t"]; assert "Arsenal" not in t and "Chiefs" not in t and "Wales ML" in t
    assert pregunta("arma un parlay de nba")["i"] == "combinacion" and pregunta("record de hoy")["i"] == "registro"


# ---------- las diez preguntas del motor (estados, ficha y autopsia), con datos sintéticos
FICHA = dict(estado="ESPERAR", codigo="alineacion", motivo="jugador clave en duda: Fulano Pérez", actualizado=1, apuesta=dict(label="Osos -3.5", market="Spread", side="home", line=-3.5, price=100, dec=2.0, book="Casa Uno"),
             probabilidad=dict(p=.53, fuente="Pinnacle sin su margen", implicita=.5), cuota=dict(justa=1.887, justa_am=-113, disponible=2.0, minima=1.925, minima_am=-108), ventaja=dict(ev=6.0, exige=2.0, rango=dict(bajo=-3.0, alto=15.0)),
             incertidumbre=dict(bajo=48.0, alto=58.0, error_calibracion_pp=5.0, medido_en=dict(grupo="nfl · hándicap", n=200)), datos=dict(ok=4, de=5, lista=[dict(k="jugadores", ok=False, t="Sin jugador clave en duda", g="datos")]),
             historico=dict(record="6-4", n=10, units=1.2, roi=12.0, estado="sin prueba", tipo="Hándicap con valor"), favor=["valor contra Pinnacle +6.0%"], contra=[], riesgo="Sigue en duda Fulano Pérez: si cambia, este precio deja de servir.", falta=["si juega Fulano Pérez"],
             fuentes=[dict(fuente="Pinnacle", ts=1)], registrados=[dict(label="Osos -4.5", odds=-110, estado="INVALIDADO", motivo="se registró sin precio de Pinnacle para comparar")], lados={})
AUT = dict(lost=3, total=6, counts={}, labels={}, causas=[dict(code="mercado_en_contra", label="El mercado se movió en contra", n=2), dict(code="variacion", label="Variación normal", n=1)], juicio=dict(error=2, bien_perdida=1, sin_saber=0),
           recent=[dict(id=1, label="Lobos ML", sport="nfl", league="nfl", eid="77", home="Zorros", away="Lobos", odds=120, book="Casa Uno", status="PERDIDO", score="Lobos 10 @ Zorros 20", clv=2.0, p=.46, causas=[dict(code="variacion", label="Variación normal", evidencia="CLV +2.0 pp")], juicio="bien_perdida")])
AUT["counts"] = dict(error_precio=2, sorpresa=1)
AUT["signals"] = [dict(key="rlm", name="Dinero vs público", n=129, pct=59.7, esperado=48.9, clase="sin_mejora", verdict="Sin mejora demostrable", todos=dict(n=277, pct=44.8, esperado=44.8)), dict(key="modelo", name="Modelo", n=90, pct=55.0, esperado=54.0, clase="insuficiente", verdict="Evidencia insuficiente", todos=None)]
AUT["vigilancia"] = dict(series=[dict(nombre="Sugerencias", estado="estable"), dict(nombre="Fútbol, ganador visitante", estado="degradado")], cambios=[dict(nombre="Quitar un bloqueo", estado="en simulación", partidos=12, minimo=300)])
EST = dict(updated=1, counts=dict(APROBADO=1, ESPERAR=0, PASS=0, INVALIDADO=1), reglas=dict(cuota_minima=1.6), nota="", picks=[dict(label="Toros +2.5", home="Toros", away="Ranas", start_ts=5, league="nfl", eid="9", odds=105, book="Casa Uno", estado="APROBADO", motivo="ok")],
           invalidados=[dict(label="Osos -4.5", home="Osos", away="Patos", start_ts=5, league="nfl", eid="8", odds=-110, book="Casa Uno", estado="INVALIDADO", motivo="se registró sin precio de Pinnacle para comparar")])
J8, J77 = dict(juego=dict(liga="nfl", eid="8")), dict(juego=dict(liga="nfl", eid="77"))
DIEZ = [("¿Por qué se recomienda este pick?", J8, ["Hoy no se recomienda Osos -3.5", "Esperar", "Fulano Pérez", "1.89", "Invalidado"], ["Está aprobado"]),
        ("¿Qué puede salir mal?", J8, ["Sigue en duda Fulano Pérez"], []), ("¿Qué información falta confirmar?", J8, ["si juega Fulano Pérez"], []),
        ("¿Qué evidencia histórica respalda esta selección?", J8, ["6-4", "sin prueba"], []), ("¿Por qué perdió este pick?", J77, ["Lobos ML", "Variación normal", "buena apuesta que perdió"], ["Osos"]),
        ("¿Qué señales ayudan?", {}, ["ninguna señal demuestra", "Dinero vs público (44.8% contra 44.8% esperado, n=277)", "Con muestra insuficiente: Modelo"], ["favorable:"]),
        ("¿Hay algún mercado que haya empeorado?", {}, ["Rinde peor de lo prometido: Fútbol, ganador visitante", "Quitar un bloqueo (en simulación, 12 de 300 partidos)", "Ninguno se activa solo"], []),
        ("¿Por qué perdió este pick?", J8, ["No tengo un pick calificado de ese partido"], ["Lobos"]), ("¿Qué picks están aprobados?", {}, ["Aprobados ahora: 1", "Toros +2.5", "Osos -4.5", "Invalidados: 1"], ["Aprobado: Osos"])]


def test_las_preguntas_del_motor_salen_de_la_ficha_y_del_registro():
    juego = dict(game=dict(id="8", league="nfl", sport="nfl", state="pre", date="2027-01-15T18:00Z", home=dict(id="1", name="Osos"), away=dict(id="2", name="Patos")), ficha=FICHA, market={}, updated=1)
    codigo = """const {crear}=require('./tests/ia/arnes.cjs'); const E=JSON.parse(require('fs').readFileSync(0,'utf8')); const {IA,cx}=crear(null,{interceptar:r=>r==='/api/game/nfl/8'?E.juego:r==='/api/autopsia'?E.aut:r==='/api/estados'?E.est:/movimientos|games|home|picks/.test(r)?{games:[],items:[]}:undefined});
      (async()=>{ const o=[]; for(const [q,ctx] of E.qs){ const R=await IA.responder(q,{cx,ctx,modo:'rapido'}); o.push({t:IA.textoPlano(R),f:R.fuentes.length}); } console.log(JSON.stringify(o)); })().catch(e=>{ console.error(e); process.exit(1); });"""
    r = subprocess.run(["node", "-e", codigo], cwd=RAIZ, input=json.dumps(dict(juego=juego, aut=AUT, est=EST, qs=[[q, c] for q, c, _, _ in DIEZ])), capture_output=True, text=True, encoding="utf-8", timeout=60)
    assert r.returncode == 0, r.stderr[-1500:]
    for (q, _, si, no), x in zip(DIEZ, json.loads(r.stdout)):
        assert x["f"] >= 1, (q, "sin fuentes"); assert all(s in x["t"] for s in si), (q, x["t"]); assert not any(s in x["t"] for s in no), (q, x["t"])
