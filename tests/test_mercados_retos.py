"""Más mercados (Pinnacle + Action Network reales), calificación por periodo, reto escalera y parlay del día."""
import json, os, time
from server import mercados as MX, retos as RT

F = os.path.join(os.path.dirname(__file__), "fixtures", "fuentes")
ld = lambda n: json.load(open(os.path.join(F, n)))
PAL = dict(name="Crystal Palace", short="Crystal Palace", id="1"); MUN = dict(name="Manchester United", short="Man United", id="2")
IND = dict(name="Indiana Pacers", short="Pacers", id="11"); MIA = dict(name="Miami Heat", short="Heat", id="14")


def test_futbol_doble_oportunidad_ambos_anotan_empate_no_apuesta():
    d = ld("pin_epl_game.json")
    mid = next(x["id"] for x in d["matchups"] if x.get("type") == "matchup")
    rows = MX.pin_rows(d["matchups"], d["straight"], mid, "soccer", PAL, MUN)
    mk = {(r["mkt"], r["sel"], r["per"]) for r in rows}
    assert ("btts", "yes", 0) in mk and ("btts", "no", 0) in mk
    assert ("dnb", "home", 0) in mk and ("dnb", "away", 0) in mk
    dc = [r["p"] for r in rows if r["mkt"] == "dc" and r["per"] == 0]
    if dc: assert abs(sum(dc) - 2) < 1e-6 and all(p > 0.25 for p in dc)
    # probabilidades sin vig suman 1 por mercado
    for m in ("btts", "dnb"):
        assert abs(sum(r["p"] for r in rows if r["mkt"] == m and r["per"] == 0) - 1) < 1e-6
    # 1ª mitad (ML/total) y totales por equipo cuando Pinnacle los publica
    assert any(r["per"] == 1 for r in rows) and any(r["mkt"].startswith("tt_") for r in rows)
    for r in rows: r["label"] = MX.label(r, PAL, MUN)
    assert any("Ambos anotan" in r["label"] for r in rows)


def test_seleccion_doble_oportunidad():
    assert MX._special_sel("dc", "Draw Or Crystal Palace", PAL, MUN) == "1X"
    assert MX._special_sel("dc", "Draw Or Manchester United", PAL, MUN) == "X2"
    assert MX._special_sel("dc", "Crystal Palace Or Manchester United", PAL, MUN) == "12"


def test_nba_totales_por_equipo_y_mejor_casa():
    d = ld("pin_nba_game.json"); an = ld("an_nba_game.json")["game"]
    mid = d["matchups"][0]["id"]
    rows = MX.pin_rows(d["matchups"], d["straight"], mid, "basketball", IND, MIA)
    tt = [r for r in rows if r["mkt"].startswith("tt_")]
    assert {r["mkt"] for r in tt} == {"tt_home", "tt_away"}
    bp = MX.an_prices(dict(markets=an["markets"], home_id=an["home_team_id"], away_id=an["away_team_id"]), "basketball")
    assert any(k[0] == 1 and k[1] == "total" for k in bp)          # 1ª mitad de FanDuel / consenso
    assert any(k[1].startswith("tt_") for k in bp)                   # totales por equipo
    assert not any(k[0] == 0 and k[1] in ("ml", "spread", "total") for k in bp)   # el partido completo no se duplica


def test_marcador_por_periodo():
    lh, la = [30, 25, 28, 27], [20, 31, 22, 30]
    assert MX.period_score("basketball", "h1", lh, la) == (55, 51)
    assert MX.period_score("basketball", "q1", lh, la) == (30, 20)
    assert MX.period_score("basketball", "h2", lh + [10], la + [8]) == (65, 60)      # la 2ª mitad incluye tiempo extra
    assert MX.period_score("soccer", "h1", [1, 1], [0, 2]) == (1, 0)
    assert MX.period_score("baseball", "f5", [0, 1, 0, 2, 0, 1], [1, 0, 0, 0, 0, 3]) == (3, 1)
    assert MX.period_score("hockey", "p1", [1], []) is None


def test_calificar_otros_mercados():
    st, sc = MX.settle_extra("basketball", dict(code="h1", mkt="total", sel="over", line=105.5), [30, 25], [20, 31], (110, 100))
    assert st == "GANADO" and sc == "55-51"
    st, _ = MX.settle_extra("basketball", dict(code="ft", mkt="tt_away", sel="over", line=104.5), [], [], (110, 100))
    assert st == "PERDIDO"
    st, _ = MX.settle_extra("soccer", dict(code="ft", mkt="dnb", sel="home", line=None), [], [], (1, 1))
    assert st == "PUSH"
    st, _ = MX.settle_extra("soccer", dict(code="ft", mkt="dc", sel="X2", line=None), [], [], (1, 1))
    assert st == "GANADO"


def test_momio_minimo_con_valor():
    assert MX._min_am(0.5) == 104 and MX._min_am(0.75) == -278


# ------------------------------------------------------------------ retos
def _picks(db_rows):
    from server import history, record
    with history._lock:
        c = record._c()
        for r in db_rows:
            c.execute("""INSERT INTO picks(sport,league,eid,start_ts,home,away,market,selection,line,label,odds,p_final,ev,type,tier,status,created_at,source)
                         VALUES('nba','nba',?,?,'H','A','ml',?,NULL,?,?,?,?,?,?,?,?, 'live')""",
                      (r["eid"], r["start"], r.get("sel", "home"), r["label"], r["odds"], r["p"], r["ev"], r.get("type", "main"), r["tier"], r.get("status", "PENDIENTE"), int(time.time())))
        c.commit()


def _set(pid, status):
    from server import history
    with history._lock:
        c = history._open(); c.execute("UPDATE picks SET status=? WHERE id=?", (status, pid)); c.commit()


def test_escalera_sube_y_se_reinicia(db):
    now = int(time.time()); t = now + 5 * 3600
    _picks([dict(eid="1", start=t, label="A", odds=-150, p=0.64, ev=1, tier="valor"),
            dict(eid="2", start=t, label="B", odds=-130, p=0.58, ev=2, tier="seguro"),
            dict(eid="3", start=t, label="C", odds=+120, p=0.50, ev=5, tier="valor")])       # fuera del rango de momio
    RT.ladder_advance(now)
    v = RT.ladder_view()
    assert len(v["steps"]) == 1 and v["steps"][0]["label"] == "A" and v["steps"][0]["bank_before"] == 100
    _set(v["steps"][0]["pick_id"], "GANADO")
    RT.ladder_advance(now)
    v = RT.ladder_view()
    assert v["steps"][0]["bank_after"] == round(100 * (1 + 100 / 150), 2)
    assert len(v["steps"]) == 2 and v["steps"][1]["label"] == "B"
    _set(v["steps"][1]["pick_id"], "PERDIDO")
    RT.ladder_advance(now)
    v = RT.ladder_view()
    assert v["history"]["runs"] == 1 and v["history"]["completed"] == 0


def test_parlay_del_dia(db):
    now = int(time.time()); t = now + 2 * 3600
    _picks([dict(eid="1", start=t, label="A", odds=110, p=0.52, ev=9, tier="valor"),
            dict(eid="2", start=t, label="B", odds=-120, p=0.58, ev=6, tier="valor"),
            dict(eid="2", start=t, label="B2", odds=-200, p=0.70, ev=1, tier="seguro", type="suggestion", sel="away"),
            dict(eid="3", start=t, label="C", odds=-150, p=0.66, ev=3, tier="seguro", type="suggestion")])
    RT.parlay_build(now)
    v = RT.parlay_view(now)
    kinds = {p["kind"]: p for p in v["today"]}
    assert "valor" in kinds and len({(l["label"]) for l in kinds["valor"]["legs"]}) == len(kinds["valor"]["legs"])
    assert len(kinds["valor"]["legs"]) == 2                    # sólo hay 2 juegos con valor
    assert "seguro" in kinds and all(l["p"] >= 0.6 for l in kinds["seguro"]["legs"])
    pv = kinds["valor"]
    for l in pv["legs"]: _set(l["id"], "GANADO")
    RT.parlay_grade(now)
    v = RT.parlay_view(now)
    pv = next(p for p in v["today"] if p["kind"] == "valor")
    assert pv["status"] == "GANADO" and abs(pv["result_u"] - (pv["dec"] - 1)) < 0.01
    assert RT.pick_legs([], "valor") == []


def test_ganador_de_periodo_2_vs_3_opciones_no_se_compara():
    # Pinnacle: 1er periodo de 2 opciones (sin empate); Unibet: 3 opciones (con empate) -> no comparable (era el +38.9% falso)
    rows = [dict(per=1, mkt="ml", sel="away", line=None, p=0.6369, fam="basketball"), dict(per=1, mkt="ml", sel="home", line=None, p=0.3631, fam="basketball")]
    bp = {(1, "ml", "away", None): [(118, "Unibet")], (1, "ml", "home", None): [(290, "Unibet")], ("_draw", 1): {"Unibet"}}
    assert MX.book_cands(rows[0], rows, bp) == []
    # misma casa de 2 opciones sí se compara (si el precio no es absurdo)
    bp2 = {(1, "ml", "away", None): [(-180, "FanDuel")]}
    assert MX.book_cands(rows[0], rows, bp2) == [(-180, "FanDuel")]


def test_precio_absurdo_se_ignora():
    r = dict(per=0, mkt="tt_home", sel="over", line=2.5, p=0.48)
    assert MX.book_cands(r, [r], {(0, "tt_home", "over", 2.5): [(250, "X")]}) == []      # 29% implícito vs 48% justo


def test_ganador_de_periodo_hockey_futbol_nunca_se_compara():
    rows = [dict(per=1, mkt="ml", sel="home", line=None, p=0.5459, fam="hockey"), dict(per=1, mkt="ml", sel="away", line=None, p=0.4541, fam="hockey")]
    bp = {(1, "ml", "home", None): [(110, "BetMGM")]}          # BetMGM no reporta el empate: era el +14.6% falso
    assert MX.book_cands(rows[0], rows, bp) == []
    nba = dict(per=1, mkt="ml", sel="home", line=None, p=0.55, fam="basketball")
    assert MX.book_cands(nba, [nba], {(1, "ml", "home", None): [(-115, "FanDuel")]}) == [(-115, "FanDuel")]


def test_ganador_de_periodo_nfl_mlb_tampoco():
    for fam in ("football", "baseball"):
        r = dict(per=1, mkt="ml", sel="home", line=None, p=0.52, fam=fam)
        assert MX.book_cands(r, [r], {(1, "ml", "home", None): [(-104, "BetRivers")]}) == []
