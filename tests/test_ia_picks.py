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
