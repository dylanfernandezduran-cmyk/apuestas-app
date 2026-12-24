"""Evidencia de las señales, vigilancia continua y el candado: nada conocido después del partido puede decidir ese partido (exp. 32)."""
import ast, glob, json, os, random, time

import pytest

from server import autopsia as A, evidencia as EV, history, learn, quality as Q, record as R, vigilancia as VG

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
T0 = 1_797_000_000


def fila(i, gano, v="a_favor", p=.5, sel="home", **k):
    s = dict(p_final=p, verdicts=dict(movimiento=v)); return dict(dict(id=i, league="nba", eid=str(i), sport="nba", market="spread", selection=sel, line=-3.5, odds=100, units=1.0 if gano else -1.0, p_nv=p, p_final=p, clv=None, start_ts=T0 + i * 3600,
                                                                         status="GANADO" if gano else "PERDIDO", tier="valor", signals_json=json.dumps(s)), **k)


def mv(rows): return next(x for x in A.signal_accuracy(rows) if x["key"] == "movimiento")


# ---------- las cinco clases
def test_la_vara_es_lo_esperado_no_el_50(monkeypatch):
    monkeypatch.setattr(EV, "_laboratorio", dict); rnd = random.Random(3)
    x = mv([fila(i, rnd.random() < .58, p=.58) for i in range(400)]); assert x["pct"] > 54 and x["clase"] == "sin_mejora" and x["verdict"] == "Sin mejora demostrable"      # antes salía «ayuda»
    y = mv([fila(i, rnd.random() < .42, p=.42) for i in range(400)]); assert y["pct"] < 48 and y["clase"] == "sin_mejora"                                                  # antes salía «no ayuda»


def test_favorable_exige_ventaja_correccion_y_fuera_de_muestra(monkeypatch):
    monkeypatch.setattr(EV, "_laboratorio", dict); rnd = random.Random(5); R0 = []
    for i in range(1200): a = rnd.random() < .5; R0.append(fila(i, rnd.random() < (.65 if a else .35), "a_favor" if a else "en_contra"))
    assert mv(R0)["clase"] == "favorable"; assert mv(R0[:120])["clase"] == "insuficiente"
    malo = [dict(r, signals_json=r["signals_json"].replace("a_favor", "X").replace("en_contra", "a_favor").replace("X", "en_contra")) for r in R0]; assert mv(malo)["clase"] == "desfavorable"
    m = dict(n=500, partidos=500, dif=4.0, dif_ic95=[1.0, 7.0], p_bh=.01); assert EV.clasificar(m, dict(ic95=[-.01, .002])) == "sin_mejora"      # no basta con el pasado: tiene que mejorar partidos nuevos


def test_error_de_datos_cuando_los_registros_malos_cambian_el_sentido():
    m = dict(n=300, partidos=300, dif=3.0, dif_ic95=[-2, 8], p_bh=.5); assert EV.clasificar(m, None, dict(n=420, dif=-2.5)) == "datos" and EV.clasificar(m, None, dict(n=420, dif=2.0)) == "sin_mejora"
    assert set(EV.CLASES) == {"favorable", "desfavorable", "insuficiente", "sin_mejora", "datos"}


def test_varios_picks_del_mismo_partido_no_inflan_la_certeza():
    Z = [(str(i), float(i % 5 < 3), .5) for i in range(100)]; a, b = EV.grupo(Z), EV.grupo([z for z in Z for _ in range(4)])
    assert b["n"] == 4 * a["n"] and b["partidos"] == a["partidos"] and abs((b["dif_ic95"][1] - b["dif_ic95"][0]) - (a["dif_ic95"][1] - a["dif_ic95"][0])) < 1.5 and b["p"] > .02


# ---------- cada pick guarda sus señales
def test_las_senales_de_otro_pick_no_cuentan():
    ajena = fila(1, True, p_final=.7); assert not EV.propia(ajena) and EV.lecturas(ajena) == {} and A._verdicts(ajena) == {} and "steam" not in learn.features(dict(ajena, signals_json=json.dumps(dict(p_final=.5, steam=True))))
    r = fila(2, True); assert EV.propia(r); d = json.loads(r["signals_json"]); assert not EV.propia(dict(r, signals_json=json.dumps(dict(d, de="total|over|220"))))
    assert EV.propia(dict(r, signals_json=json.dumps(dict(d, de=EV.clave(r), p_final=.9))))


def test_la_sugerencia_se_guarda_con_su_propio_panel(monkeypatch):
    monkeypatch.setattr(Q, "panel", lambda out, c, pred=None: dict(signals=[dict(key="movimiento", verdict="en_contra" if c["market"] == "Total" else "a_favor", figures={})], n_present=1, n_agree=0, n_against=1))
    ml = dict(market="ML", side="home", line=None, p_final=.6); tot = dict(market="Total", side="over", line=5.5, p_final=.55, why_short=[dict(t="suyo", k="pos")])
    a = dict(picks=dict(lean=ml, candidates=[ml, tot], confidence=dict(level="Alta"), signals_json=dict(p_final=.6, verdicts=dict(movimiento="a_favor")), why=dict(published=True, reason=None, lines=[dict(t="del principal", k="pos")])))
    f = [dict(market="ml", selection="home", line=None, p_final=.6), dict(market="total", selection="over", line=5.5, p_final=.55), dict(market="spread", selection="away", line=1.5, p_final=.7)]; R._stamp_conf_ev(f, a)
    v = [json.loads(x["signals_json"]) if x.get("signals_json") else None for x in f]
    assert v[0]["verdicts"]["movimiento"] == "a_favor" and v[1]["verdicts"]["movimiento"] == "en_contra" and v[1]["p_final"] == .55 and v[2] is None and all(EV.propia(x) for x in f[:2])
    assert json.loads(f[1]["why_json"])["lines"][0]["t"] == "suyo" and json.loads(f[0]["why_json"])["lines"][0]["t"] == "del principal"


def test_alineaciones_confirmadas_no_favorecen_a_un_lado():
    o = dict(game=dict(home=dict(id=1), away=dict(id=2)), lineups=dict(sides=dict(home=dict(status="confirmado", players=[1]), away=dict(status="confirmado", players=[1]))))
    assert {Q._lesiones(o, dict(market="ML", side=s))["verdict"] for s in ("home", "away")} == {"neutral"}


# ---------- causas: lo que se sabía antes contra lo que pasó después
def test_clv_se_separa_en_margen_y_movimiento():
    r = dict(status="PERDIDO", odds=-110, p_nv=.50)
    c, j = A.causas(dict(r, clv=-2.38), dict(ok=True)); assert [x["code"] for x in c] == ["pago_de_mas"] and j == "error"                       # la línea no se movió: es margen
    c, j = A.causas(dict(r, odds=102, clv=-3.0), dict(ok=True)); assert [x["code"] for x in c] == ["mercado_en_contra"] and j == "bien_perdida"  # pagaba bien; lo de después no se sabía
    c, j = A.causas(dict(r, clv=-6.0), dict(ok=True)); assert [x["code"] for x in c] == ["pago_de_mas", "mercado_en_contra"]


def test_las_barras_no_suman_picks_ganados(db):
    c = R._c()
    for i, (st, od, p) in enumerate((("PERDIDO", -110, .5), ("PERDIDO", 105, .5), ("GANADO", -110, .5), ("GANADO", 300, .69), ("PERDIDO", 145, .616))):
        c.execute("INSERT INTO picks(sport,league,eid,start_ts,home,away,market,selection,label,odds,p_nv,type,created_at,status,units,graded_at) VALUES('nhl','nhl',?,?,'A','B','ml','home','A',?,?,'main',?,?,?,?)", (str(i), T0, od, p, T0 - 99, st, 1.0 if st == "GANADO" else -1.0, T0 + 9))
    c.commit(); b = A.board(); assert b["lost"] == 3 == sum(b["juicio"].values()) and all(x["n"] <= 3 for x in b["causas"]) and b["counts"]["dato_cruzado"] == 2      # uno de los dos cruzados ganó: por eso ya no entra en las barras
    assert b["compra"]["de_mas"] == dict(ganados=1, perdidos=1) and set(b["clases"]) == set(EV.CLASES)


# ---------- nada de lo que se sabe después decide el mismo partido
DECIDEN = ("quality", "reporte", "contrato", "revision", "confianza", "learn", "record", "model", "prediction", "official", "market", "mercados", "propvalor", "alineacion", "impacto", "retos", "sgp", "parlays", "nrnm")
PROHIBIDO = ("autopsia", "errores_props", "prop_errores", "vigilancia", "auditoria")


def test_ningun_modulo_que_decide_lee_causas_posteriores():
    malos = []
    for m in DECIDEN:
        f = os.path.join(RAIZ, "server", m + ".py")
        if not os.path.exists(f): continue
        for n in ast.walk(ast.parse(open(f, encoding="utf-8").read())):
            nom = [a.name for a in n.names] + [getattr(n, "module", None) or ""] if isinstance(n, (ast.Import, ast.ImportFrom)) else []
            sql = n.value if isinstance(n, ast.Constant) and isinstance(n.value, str) and "select" in n.value.lower() else ""
            for p in PROHIBIDO:
                if any(p == x.split(".")[-1] for x in nom) and not (m == "reporte" and p == "vigilancia") or p in sql.lower(): malos.append((m, p, n.lineno))
    assert not malos, malos
    s = open(os.path.join(RAIZ, "server", "reporte.py"), encoding="utf-8").read(); assert s.count("VG.") == 1 and "VG.log(out, main)" in s      # reporte sólo ESCRIBE en el registro


def test_las_senales_no_cambian_cuando_se_conoce_el_resultado(db):
    out = _out("77", T0); assert VG.log(out, [_op()], now=T0 - 600) == 1; q = "SELECT p_nv,v,ts FROM senales_log"
    a = history._open().execute(q).fetchall(); assert VG.log(out, [_op(p=.9, v="en_contra")], now=T0 + 1) == 0      # ya empezó
    VG.log(_out("77", T0 + 7200), [_op(p=.9, v="en_contra")], now=T0 + 60); assert history._open().execute(q).fetchall() == a      # aunque ESPN cambie la hora, lo congelado no se toca


# ---------- vigilancia
def _out(eid, ts): return dict(game=dict(league="nba", id=eid, date=time.strftime("%Y-%m-%dT%H:%MZ", time.gmtime(ts))))
def _op(mk="Total", sd="over", p=.5, v="a_favor", s="movimiento"): return dict(market=mk, side=sd, line=220.5, p_nv=p, price=-110, book="X", ev_pin=-4.0, ok=False, analysis=dict(signals=[dict(key=s, verdict=v)]))


def test_detector_calla_si_todo_va_como_se_prometio_y_avisa_si_se_rompe():
    falsas = 0
    for s in range(200):
        rnd = random.Random(s); falsas += max(VG.detector([(i, .52 - (rnd.random() < .52)) for i in range(n)])[0] for n in (300,)) >= VG.AVISO * 20
    assert falsas <= 3
    rnd = random.Random(1); P = [(i, .52 - (rnd.random() < (.55 if i < 300 else .30))) for i in range(600)]; e, d = VG.detector(P); assert e > VG.AVISO * 20 and d > 200 and VG.detector(P[:300])[0] < VG.AVISO


def test_e_valor_es_valido_aunque_se_mire_siempre():
    n = 0
    for s in range(300):
        rnd = random.Random(s); xs = [rnd.random() < .5 for _ in range(200)]; n += any(VG.e_final([.5 - x for x in xs[:k]]) >= 20 for k in range(10, 201, 10))
    assert n / 300 <= .05


def test_los_cambios_se_miden_solo_con_partidos_posteriores_y_nunca_se_activan(db):
    t = VG._utc("2026-12-25"); c = R._c(); rnd = random.Random(2)
    c.execute("CREATE TABLE IF NOT EXISTS predictions(league TEXT, eid TEXT, sport TEXT, final_home REAL, final_away REAL, games_home REAL, games_away REAL, status TEXT)")
    for i in range(-40, 420):
        st = t + i * 3600 + 60; VG.log(_out(str(i), st), [_op()], now=st - 300); y = rnd.random() < .70
        c.execute("INSERT INTO predictions(league,eid,sport,start_ts,home,away,payload,created_at,updated_at,status,final_home,final_away) VALUES('nba',?,'nba',?,'A','B','{}',1,1,'GRADED',?,?)" if "start_ts" in {x[1] for x in c.execute("PRAGMA table_info(predictions)")} else "INSERT INTO predictions(league,eid,sport,games_home,final_home,final_away) VALUES('nba',?,'nba',?,?,?)", (str(i), st, 120 if y else 100, 110))
    c.commit(); firma = VG.huella(); b = VG.run(now=t + 500 * 3600); x = next(x for x in b["cambios"] if x["id"] == "totales-movimiento")
    assert x["n"] == 420 and x["estado"] == "listo para revisión" and VG.huella() == firma      # los 40 de antes no cuentan; cumplir no cambia ninguna regla
    assert next(z for z in b["cambios"] if z["id"] == "handicap-lesiones")["n"] == 0 and next(z for z in b["cambios"] if z["id"] == "sin-bloqueo-visitante")["n"] == 0
    assert VG.run(now=t + 501 * 3600)["nuevas"] == [] and history._open().execute("SELECT COUNT(*) FROM vigilancia WHERE clave='cambio|totales-movimiento'").fetchone()[0] == 1


def test_el_bloqueo_por_record_tambien_se_simula(db):
    t = VG._utc("2026-12-25"); c = R._c(); c.execute("CREATE TABLE IF NOT EXISTS predictions(league TEXT, eid TEXT, sport TEXT, final_home REAL, final_away REAL, games_home REAL, games_away REAL, status TEXT)")
    st = t + 7200; o = dict(game=dict(league="eng.1", id="9", date=time.strftime("%Y-%m-%dT%H:%MZ", time.gmtime(st)))); VG.log(o, [dict(_op("ML", s, .3, "neutral"), line=None) for s in ("home", "away")], now=st - 300)
    k = {x[1] for x in c.execute("PRAGMA table_info(predictions)")}; v = dict(league="eng.1", eid="9", sport="futbol", start_ts=st, home="A", away="B", payload="{}", created_at=1, updated_at=1, status="GRADED", final_home=0, final_away=1); v = {a: b for a, b in v.items() if a in k}
    c.execute(f"INSERT INTO predictions({','.join(v)}) VALUES({','.join('?' * len(v))})", tuple(v.values())); c.commit()
    assert next(z for z in VG.run(now=st + 9999)["cambios"] if z["id"] == "sin-bloqueo-visitante")["n"] == 1


def test_cambiar_una_regla_exige_pasar_por_la_simulacion():
    assert VG.huella() == VG.HUELLA, "Cambiaste una regla de decisión. Regístrala en vigilancia.CAMBIOS, déjala en simulación, enséñale el resultado al usuario y sólo entonces actualiza HUELLA."
    for x in VG.CAMBIOS: assert x["hipotesis"] and x["motivo"] and x["desde"] and x["tipo"] in ("regla", "peso")


def test_tablas_nuevas_protegidas():
    from server import almacen as AL
    assert {"senales_log", "vigilancia"} <= set(AL.PROTEGIDAS)


def test_el_laboratorio_publicado_coincide_con_lo_que_se_explica():
    x = EV.auditoria(); assert x and x["experimento"] == 32 and x["precio"]["n"] == sum(c["n"] for c in x["precio"]["causas"]) == 274 and x["ablacion"]["interacciones"]["pasan"] == 0
    f = open(os.path.join(RAIZ, "lab", "resultados", "evidencia_errores_precio.csv"), encoding="utf-8").read().splitlines(); assert len(f) == 275
