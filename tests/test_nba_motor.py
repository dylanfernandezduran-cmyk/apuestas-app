"""Motor NBA (experimento 33): reporte oficial, ausencias con 240 minutos (caso Franz Wagner), modelos congelados, simulador, registro que nunca
se reescribe, autopsia y pantalla. Todo con la semilla real de partidos del repositorio y sin red."""
import json, re, shutil, subprocess, sys
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pytest

from server import alineacion as A, history, impacto as I, nba_app as NB, nba_ausencias as U, nba_lab as L, nba_modelos as N, nba_motor as M, nba_reporte as REP, nba_sim as S

RAIZ = Path(__file__).resolve().parents[1]
ORL, CHA, TS = "19", "30", 1798070400                       # Charlotte en Orlando, 24-dic-2026 00:00 UTC


@pytest.fixture(scope="module")
def H(): return A.Historia(A._semilla())


@pytest.fixture
def db(tmp_path, monkeypatch):
    monkeypatch.setenv("APUESTAS_DB", str(tmp_path / "h.db")); history._conn = None; yield; history._conn = None


def _id(H, n): return next(k for k, v in H.nombre.items() if v == n)


# ---------------------------------------------------------------- reporte oficial de lesiones (PDF armado con el mismo acomodo que publica la liga)
def _pdf(textos):
    f = "\n".join(f"BT /F1 8 Tf 1 0 0 1 {x} {y} Tm ({t.replace('(', chr(92) + '(').replace(')', chr(92) + ')')}) Tj ET" for x, y, t in textos).encode("latin-1")
    ob = [b"<</Type/Catalog/Pages 2 0 R>>", b"<</Type/Pages/Kids[3 0 R]/Count 1>>", b"<</Type/Page/Parent 2 0 R/MediaBox[0 0 842 595]/Resources<</Font<</F1 5 0 R>>>>/Contents 4 0 R>>",
          b"<</Length %d>>stream\n" % len(f) + f + b"\nendstream", b"<</Type/Font/Subtype/Type1/BaseFont/Helvetica>>"]
    s, pos = b"%PDF-1.4\n", []
    for i, o in enumerate(ob, 1): pos.append(len(s)); s += b"%d 0 obj" % i + o + b"endobj\n"
    x = len(s); s += b"xref\n0 6\n0000000000 65535 f \n" + b"".join(b"%010d 00000 n \n" % p for p in pos) + b"trailer<</Size 6/Root 1 0 R>>\nstartxref\n%d\n%%%%EOF" % x
    return s


def _reporte(hora="05:30 PM", filas=(("Magic", "Orlando Magic", "Wagner, Franz", "Out", "Injury/Illness - Left Ankle; Sprain"), (None, None, "Suggs, Jalen", "Questionable", "Injury/Illness - Low Back; Spasms")), pend=True):
    T = [(50, 560, "Injury"), (80, 560, "Report:"), (120, 560, "12/23/26"), (160, 560, hora)]
    T += [(20, 520, "Game"), (45, 520, "Date"), (100, 520, "Game"), (125, 520, "Time"), (180, 520, "Matchup"), (260, 520, "Team"), (400, 520, "Player"), (430, 520, "Name"), (540, 520, "Current"), (580, 520, "Status"), (640, 520, "Reason")]
    y = 500; T += [(20, y, "12/23/2026"), (100, y, "07:00 (ET)"), (180, y, "CHA@ORL"), (260, y, "Charlotte Hornets")]
    if pend: T.append((640, y, "NOT YET SUBMITTED")); y -= 20
    for _, eq, n, e, r in filas:
        if eq: T.append((260, y, eq))
        T += [(400, y, n), (540, y, e), (640, y, r)]; y -= 20
    return _pdf(T)


def test_lee_el_reporte_oficial_de_la_liga():
    R = REP.leer(_reporte())
    assert R["hora"] == "2026-12-23T22:30:00+00:00"                                            # 5:30 pm del Este
    assert [(x["partido"], x["equipo"], x["nombre"], x["estado"]) for x in R["filas"]] == [("CHA@ORL", ORL, "Franz Wagner", "out"), ("CHA@ORL", ORL, "Jalen Suggs", "questionable")]
    assert R["filas"][0]["fecha"] == "2026-12-23" and R["sin_entregar"] == [("2026-12-23", "CHA@ORL", CHA)]
    with pytest.raises(ValueError): REP.leer(_pdf([(50, 560, "Otra cosa")]))
    g = REP.leer(_reporte(filas=(("Magic", "Orlando Magic", "Jackson- Davis, Trayce", "Out", "Injury/Illness - Low Back; Spasms"),)))["filas"][0]["nombre"]; assert g == "Trayce Jackson-Davis"      # apellido partido en dos renglones
    v = NB._of(dict(oficial={"1": dict(nombre="Trayce Jackson- Davis", estado="out", razon="", motivo="otro", historia=[])}), {}, None, ORL); assert v[0]["nombre"] == "Trayce Jackson-Davis"        # y lo ya guardado se muestra bien


def test_reporte_guarda_cada_cambio_y_no_mira_el_futuro(db):
    c = REP._c(); a = REP.leer(_reporte()); assert REP.guardar(c, a, "a", a["ts"]) == 2 and REP.guardar(c, a, "a", a["ts"]) == 0
    b = REP.leer(_reporte("06:30 PM", ((None, "Orlando Magic", "Suggs, Jalen", "Available", "Injury/Illness - Low Back; Spasms"),)))
    assert REP.guardar(c, b, "b", b["ts"]) == 2                                                 # Suggs cambió; Wagner desapareció del reporte
    v = lambda hasta: {k: x["estado"] for k, x in REP.de_partido(c, "2026-12-23", ORL, CHA, hasta)["equipos"][ORL].items()}
    assert v(a["ts"]) == {"franzwagner": "out", "jalensuggs": "questionable"}                 # a las 5:30 no se sabía lo de las 6:30
    assert v(b["ts"]) == {"franzwagner": "retirado", "jalensuggs": "available"}
    z = REP.de_partido(c, "2026-12-23", ORL, CHA, b["ts"]); assert z["entregado"] == {ORL: True, CHA: False}
    assert [e for _, e in z["equipos"][ORL]["jalensuggs"]["historia"]] == ["questionable", "available"]


def test_si_la_fuente_falla_se_dice_y_no_se_inventa(db):
    ya = datetime(2026, 12, 23, 22, 40, tzinfo=timezone.utc)
    def cae(u): raise TimeoutError()
    assert REP.actualizar(cae, ya) == dict(ok=False, error="TimeoutError")
    r = REP.actualizar(lambda u: b"%PDF-roto", ya); assert not r["ok"] and "no legible" in r["error"]
    assert not REP.actualizar(lambda u: None, ya)["ok"] and REP._c().execute("SELECT COUNT(*) FROM nba_reporte").fetchone()[0] == 0
    r = REP.actualizar(lambda u: _reporte(), ya); assert r["ok"] and r["nuevos"] == 2


def _of(ests, entregado=True): return dict(ts=TS - 3600, entregado={ORL: entregado, CHA: True}, equipos={ORL: {REP.norm(n): dict(nombre=n, estado=e, razon="", motivo="otro", ts=TS - 3600, historia=[]) for n, e in ests.items()}, CHA: {}})


def test_el_reporte_oficial_manda_sobre_espn(H, db):
    w, s = _id(H, "Franz Wagner"), _id(H, "Jalen Suggs"); espn = lambda p, b: dict(pid=p, name=H.nombre[p], pos="G", status=b, bucket=b, detail="", since=None, seen=TS)
    sit = lambda of, les: I.situacion(H, ORL, "x", TS, lesiones=les, eventos=[], snap=None, oficial=of)
    z = sit(_of({"Franz Wagner": "out", "Jalen Suggs": "available"}), [espn(s, "out")]); assert w in z["fuera"] and s not in z["fuera"] | z["duda"]
    z = sit(_of({"Franz Wagner": "questionable"}), []); assert w in z["duda"] and w not in z["fuera"]
    z = sit(_of({"Franz Wagner": "out"}, entregado=False), [espn(s, "out")]); assert s in z["fuera"]          # el equipo no ha entregado: se conserva lo de ESPN
    z = sit(None, [espn(s, "out")]); assert s in z["fuera"] and z["reporte_ts"] is None


# ---------------------------------------------------------------- caso Franz Wagner: qué deja libre y quién lo absorbe
@pytest.fixture(scope="module")
def wag(H):
    w = _id(H, "Franz Wagner"); base = {p for (t, p) in H.pos if t == ORL and H.estado(ORL, H.eq[ORL][-1][1], p) == "fuera"} - {w}
    Z = lambda f: dict(fuera=set(f), nuevos=set(), titulares=None, duda=set(), oficial={}); return w, Z(base), Z(base | {w})


def test_wagner_libera_minutos_tiros_y_puntos(H, wag):
    w, con, sin = wag; e = U.efecto(H, w, ORL, CHA, TS, True, sin)
    assert 30 < e["libera"]["min"] < 37 and e["libera"]["fga"] > 15 and e["libera"]["pts"] > 20
    assert e["sube"] and all(r["id"] != w for r in e["sube"]) and 0 < e["absorbe"]["pts"] < e["libera"]["pts"]           # nadie recibe «todo» lo que deja
    b = next(r for r in e["sube"] + e["baja"] if r["nombre"] == "Paolo Banchero") if any(r["nombre"] == "Paolo Banchero" for r in e["sube"] + e["baja"]) else None
    assert b is None or abs(b["pts"]) < 4                                                                             # con pocos partidos sin él, el efecto se encoge


def test_wagner_los_240_minutos_cuadran_en_los_dos_escenarios(H, wag):
    w, con, sin = wag; tot = {}
    for k, Z in (("juega", con), ("falta", sin)):
        R = U.rotacion(H, ORL, CHA, TS, True, Z); m, resto = U.suma240(H, R, ORL, TS); tot[k] = m
        assert sum(m.values()) + resto == pytest.approx(240) and max(m.values()) <= 42 and min(m.values()) >= 0 and resto >= 0
    assert w in tot["juega"] and w not in tot["falta"]
    comun = tot["juega"].keys() & tot["falta"].keys(); sube = sum(tot["falta"][p] - tot["juega"][p] for p in comun); assert sube > 0


def test_wagner_cambia_la_proyeccion_del_equipo_no_la_del_rival(H, wag):
    w, con, sin = wag; m = L.motor(H); f = lambda fuera: m.variables(ORL, CHA, TS, fuera={p: 1.0 for p in fuera}); a, b = N.predecir(f(con["fuera"])), N.predecir(f(sin["fuera"]))
    assert a["M23"]["p"] > b["M23"]["p"] and a["M06"]["mu"] - b["M06"]["mu"] > .3 and a["M03"]["mu"] == b["M03"]["mu"]          # Elo no sabe de lesiones: no cambia


# ---------------------------------------------------------------- modelos congelados
def test_modelos_congelados_dan_lo_mismo_que_al_entrenarlos():
    """Reproducción sin scikit-learn ni XGBoost. Si alguien cambia un peso, esto falla: una versión nueva lleva otro nombre."""
    F = json.loads((RAIZ / "tests/datos_nba_modelos.json").read_text(encoding="utf-8")); assert len(F) == 6 and N.VERSION == "nba-v1"
    for f in F:
        r = N.predecir(f["x"])
        for k, v in f["mu"].items():
            if k.endswith("p"): continue
            assert r[k]["mu"] == pytest.approx(v, abs=4e-3), k
        assert all(0 < q["p"] < 1 for q in r.values() if q["p"] is not None)


def test_los_24_modelos_existen_y_sin_mercado_no_se_inventa_precio(H):
    m = L.motor(H); x = m.variables(ORL, CHA, TS, fuera={}); r = N.predecir(x); assert len(N.NOMBRES) == 24 and list(N.NOMBRES) == [f"M{i:02d}" for i in range(1, 25)]
    assert not {"M01", "M02", "M22"} & set(k for k, v in r.items() if v["p"] is not None)                               # los de mercado sólo existen con precio
    c = N.predecir(x, dict(pin=.6, consenso=.58, apertura=.55, casas=6)); assert c["M01"]["p"] == pytest.approx(.6)
    assert 0 < N.monte_carlo(4.0, 230.0, 1)["p"] < 1 and N.monte_carlo(4.0, 230.0, 1) == N.monte_carlo(4.0, 230.0, 1)      # con semilla fija se repite


def test_el_cierre_nunca_entra_a_los_modelos():
    assert not [v for v in (*M.VARS, *M.VARS_T) if re.search("cierre|close|pin|mercado|linea|cuota", v)]


# ---------------------------------------------------------------- precio de referencia
def test_mercado_solo_usa_lo_que_ya_se_sabia_y_descarta_betmgm():
    f = lambda ts, b, h, a: [(ts, b, "ml", "home", None, h), (ts, b, "ml", "away", None, a)]
    L_ = sorted(f(100, "pin", -110, -110) + f(100, "an68", -120, 100) + f(100, "an69", -118, -102) + f(100, "an75", 300, -400) + f(100, "an123", -115, -105) + f(900, "pin", -300, 250))
    m = L.mercado(L_, 500); assert m["pin"] == .5 and m["casas"] == 3 and m["mejor_away"][1] == "an68"                  # an75 (lados cruzados) no vota ni da precio
    assert L.mercado(L_, 1000)["pin"] > .7 and L.mercado([], 500)["pin"] is None and L.mercado(f(100, "pin", -110, -110)[:1], 500)["pin"] is None


def test_lectura_es_experimental_y_respeta_160():
    P = {L.PROPIO: dict(p=.70)}; f = lambda mk, esc=(): L.lectura(P, mk, list(esc), {}, 0, 0)
    assert f(dict(pin=None))["estado"] == "PASS" and f(dict(pin=.7, mejor_home=(1.45, "an68", 0), mejor_away=(1.5, "an68", 0)))["estado"] == "PASS"
    r = f(dict(pin=.55, mejor_home=(1.75, "an68", 0), mejor_away=(2.1, "an69", 0))); assert r["estado"] == "EXPERIMENTAL" and "No es una recomendación" in r["motivo"] and r["cuota"] >= 1.6
    assert f(dict(pin=.55, mejor_home=(1.75, "an68", 0), mejor_away=None), [dict(p=.72), dict(p=.5)])["estado"] == "ESPERAR CONFIRMACIÓN"


def test_el_laboratorio_no_llega_a_los_picks():
    """Ningún módulo que decide picks conoce al motor NBA; sólo la ruta de su propia pantalla."""
    dep = [p.name for p in (RAIZ / "server").glob("*.py") if p.name not in ("nba_app.py", "nba_lab.py") and re.search(r"\bnba_(lab|app)\b", p.read_text(encoding="utf-8"))]
    assert dep == ["main.py"]


# ---------------------------------------------------------------- registro prospectivo: se agrega, nunca se reescribe
@pytest.fixture
def partido(H, db):
    g = H.eq[ORL][-2]; ts, eid, opp = g[0], g[1], g[3]; return ts, eid, opp, dict(id=eid, date=datetime.fromtimestamp(ts, timezone.utc).strftime("%Y-%m-%dT%H:%MZ"), home=dict(id=ORL), away=dict(id=opp))


def test_registro_agrega_versiones_y_la_original_no_cambia(H, partido):
    ts, eid, opp, g = partido; now = ts - 20 * 3600
    ln = [(now - 60, b, "ml", lado, None, pr) for b, x, y in (("pin", -150, 130), ("an68", -145, 125), ("an69", -148, 126), ("an123", -150, 128)) for lado, pr in (("home", x), ("away", y))]
    r = L.analizar(H, g, {}, ln, now); assert len(r["preds"]) == 24 and r["mercado"]["pin"] is not None
    assert L.registrar(H, [r], now) == 1 and L.registrar(H, [r], now + 600) == 0                                       # nada cambió: no se repite
    antes = I._q("SELECT * FROM nba_lab WHERE n=1")[0]; p = next(q for q in H.box[(ORL, eid)] if q not in r["insumos"][ORL]["fuera"])
    r2 = dict(r, insumos=json.loads(json.dumps(r["insumos"]))); r2["insumos"][ORL]["fuera"].append(p)
    assert L.registrar(H, [r2], now + 3600) == 1 and L.registrar(H, [r2], ts + 5) == 0                                 # ya empezó: no se registra
    F = I._q("SELECT * FROM nba_lab ORDER BY n"); assert [f["n"] for f in F] == [1, 2] and F[0] == antes and json.loads(F[1]["motivo"])[0].startswith("Nueva baja")
    assert L.calificar(H, ts + 3600) == 0 and L.calificar(H, ts + 5 * 3600) == 2                                      # sólo después de terminar
    F = I._q("SELECT * FROM nba_lab ORDER BY n"); real = sum(q["pts"] for q in H.box[(ORL, eid)].values()) - sum(q["pts"] for q in H.box[(opp, eid)].values())
    assert {f["margen"] for f in F} == {real} and all(F[0][k] == antes[k] for k in ("preds", "mercado", "insumos", "ts", "lectura"))
    assert F[0]["hechos"] is None and set(k for k, _ in json.loads(F[1]["hechos"])) <= set(L.CAUSAS)
    v = L.evaluar(); assert v["partidos"] == 1 and all(m["veredicto"] == "muestra insuficiente" for m in v["modelos"])   # con un partido no se concluye nada


def test_quien_ya_no_es_del_equipo_no_cuenta_como_baja(H, partido):
    ts, eid, opp, g = partido; Z = I.situacion(H, ORL, eid, ts, None); F = [p for p in Z["fuera"] if (H.papel(p, ts) or {"min": 0})["min"] >= U.MIN_ROT and H.equipo_de(p) == ORL]; assert len(F) >= 2
    plantel = {p: H.nombre[p] for (t, p) in H.pos if t == ORL and p != F[0]}; r = L.analizar(H, g, {ORL: plantel}, [], ts - 7200)["insumos"][ORL]
    assert F[0] in r["ya_no"] and F[0] not in r["fuera"] and F[1] in r["fuera"]
    a = {ORL: dict(r, fuera=r["fuera"] + [F[0]], ya_no=[])}; assert L._cambios(H, a, {ORL: r}) == [] and L._cambios(H, a, {ORL: dict(r, ya_no=[])}) == [f"Disponible: {H.nombre[F[0]]}"]      # lo soltaron: no es «disponible»


def test_escenarios_separan_juega_y_no_juega(H, partido):
    ts, eid, opp, g = partido; w = max((p for p in H.box[(ORL, eid)] if H.papel(p, ts)), key=lambda p: H.papel(p, ts)["min"]); of = _of({H.nombre[w]: "questionable"}); of["equipos"][opp] = {}; of["entregado"][opp] = True
    r = L.analizar(H, g, {}, [], ts - 7200, of); assert [e["k"] for e in r["escenarios"]] == ["A", "B", "C"]
    a, b, c = (e["p"] for e in r["escenarios"]); assert min(a, b) - 1e-3 <= c <= max(a, b) + 1e-3 and r["impacto"][0]["id"] == w
    assert r["lectura"]["estado"] == "PASS"                                                                            # sin precio no hay lectura


# ---------------------------------------------------------------- simulador
def test_simulador_cuadra_con_lo_esperado():
    P = S.partido(3.0, 228.0, 60000, np.random.default_rng(5)); t, m = P["h"] + P["a"], P["h"] - P["a"]
    assert t.mean() == pytest.approx(228, abs=.6) and m.mean() == pytest.approx(3, abs=.35) and not (m == 0).any()      # la prórroga ya no se cuenta dos veces
    assert .035 < (P["ot"] > 0).mean() < .075 and .46 < (t > 228).mean() < .52 and 12 < m.std() < 15.5
    k = {(x["mercado"], x["seleccion"], x["linea"]): x for x in S.mercados(P, dict(hcp=-3.0, total=228.5))}; c = k[("Hándicap", "local", -3.0)]; f = k[("Hándicap", "visita", 3.0)]
    assert c["empate"] > .02 and c["p"] + f["p"] + c["empate"] == pytest.approx(1, abs=2e-4)                            # el empate se devuelve, no se gana


def test_simulador_reparte_240_minutos_y_respeta_a_quien_no_juega():
    J = lambda n, pj=1.0: [dict(id=f"{n}{i}", min=v, sd=4.0, entra=.98, p_juega=pj if i == 0 else 1.0, stats=dict(pts=(v * .45, 12), reb=(v * .16, 9), ast=(v * .1, 7), fg3=(v * .05, 6), stl=(v * .03, 6), blk=(v * .02, 6), tov=(v * .05, 6), fga=(v * .37, 20), fg3a=(v * .14, 12))) for i, v in enumerate((35, 33, 32, 30, 27, 24, 21, 18, 14, 6))]
    z = S.simular(2.0, 226.0, dict(h=J("h", .5), a=J("a")), seed=3, lote=4000, tope=8000); s = z["jugadores"]
    mi = np.stack([np.maximum(s[f"h{i}"]["min"], 0) for i in range(10)]).sum(0); sale = s["h0"]["min"] >= 0
    assert abs(mi[sale].mean() - 240) < 6 and 205 < mi[~sale].mean() < 235                    # sin él, la mitad de su hueco es de gente sin historial: no se infla a nadie
    ju = (s["h0"]["min"] >= 0).mean(); assert .4 < ju < .56 and S.pmas(s["h0"]["pts"], 5.5)[0] > .8                      # la prop se calcula sólo si juega
    assert z["partido"]["h"].mean() == pytest.approx(114, abs=1.2)
    q = S.conjunta(z, [("jug", "a0", "pts", "mas", 15.5), ("total", "mas", 226.5)]); assert q["p"] > q["independiente"]     # puntos altos y total alto van juntos


# ---------------------------------------------------------------- pantalla
def test_rutas_de_la_pantalla(H, partido, monkeypatch):
    from fastapi.testclient import TestClient
    from server import main
    ts, eid, opp, g = partido; now = ts - 7200; g = dict(g, home=dict(id=ORL, name="Orlando Magic", abbr="ORL"), away=dict(id=opp, name="Rival", abbr=NB.ABB[opp]))
    async def ctx(n=None): return dict(H=H, juegos=[g], planteles={}, oficial={}, reporte={})
    monkeypatch.setattr(I, "contexto", ctx); monkeypatch.setattr(NB.time, "time", lambda: now); NB._ST.update(ts=0, R=[])
    c = TestClient(main.app); p = c.get("/api/nba").json(); assert [j["eid"] for j in p["partidos"]] == [eid] and len(p["nombres"]) == 24
    j = c.get(f"/api/nba/juego/{eid}"); assert j.status_code == 200 and j.json()["sim"]["n"] >= 10000 and c.get("/api/nba/juego/999").status_code == 404
    e = c.get(f"/api/nba/equipo/{ORL}"); assert e.status_code == 200 and c.get("/api/nba/equipo/abc").status_code == 404
    NB._ST.update(ts=0, R=[])


def test_la_pantalla_esta_conectada():
    t = lambda f: (RAIZ / f).read_text(encoding="utf-8"); idx, sw = t("static/index.html"), t("static/sw.js")
    v = re.search(r"nba\.js\?v=(\d+)", idx); assert v and f"nba.js?v={v[1]}" in sw and "viewNba" in t("static/app.js") and "#/nba" in t("static/ui.js")
    if shutil.which("node"): subprocess.run(["node", "--check", str(RAIZ / "static/nba.js")], check=True)
