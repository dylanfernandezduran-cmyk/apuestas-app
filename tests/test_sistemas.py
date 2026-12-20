import asyncio, time
from server import sistemas as S

CSV = """game_id,season,game_type,week,gameday,weekday,gametime,away_team,away_score,home_team,home_score,location,result,total,overtime,old_game_id,gsis,nfl_detail_id,pfr,pff,espn,ftn,away_rest,home_rest,away_moneyline,home_moneyline,spread_line,away_spread_odds,home_spread_odds,total_line,under_odds,over_odds,div_game,roof,surface,temp,wind,away_qb_id,home_qb_id,away_qb_name,home_qb_name,away_coach,home_coach,referee,stadium_id,stadium
2020_01_A_B,2020,REG,1,2020-09-13,Sunday,13:00,AAA,30,BBB,10,Home,-20,40,0,,,,,,1,,7,7,-150,130,-3,-110,-110,44,-110,-110,1,outdoors,grass,,20,,,,,,,,,
2020_02_B_C,2020,REG,2,2020-09-20,Sunday,13:00,CCC,20,BBB,24,Home,4,44,0,,,,,,2,,7,7,250,-300,-7.5,-110,-110,41,-110,-110,0,dome,turf,,,,,,,,,,,
2026_15_D_E,2026,REG,15,2099-01-01,Sunday,20:15,DDD,,EEE,,Home,,,,,,,,,401,,7,10,,,,,,,,,1,outdoors,grass,,,,,,,,,,,
"""


def test_nfl_lectura_y_previo_sin_mirar_el_futuro():
    G = S.load_nfl(CSV)
    g1, g2 = G[0], G[1]
    assert g1["h_prev"] is None and g2["h_prev"]["margin"] == -20          # BBB perdió por 20 en la semana 1
    # semana 2: BBB es favorito (spread −7.5 => visitante favorito? no: nflverse −7.5 = visitante CCC favorito)
    assert S._fav(g2) == "away" and S._ats_line(g2, "home") == 7.5
    assert S.grade_nfl(g2, "ats", "home") == ("W", 1 + 100 / 110 - 1)     # BBB ganó por 4 recibiendo 7.5
    assert S.grade_nfl(g1, "total", "under")[0] == "W"                       # 40 < 44


def test_sistemas_y_veredicto():
    G = S.load_nfl(CSV)
    s = next(x for x in S.NFL_SYSTEMS if x["id"] == "nfl_dog_after_blowout")
    assert s["pick"](G[1]) == "home"                                         # BBB recibe puntos tras perder por 20
    r = S.evaluate(S.NFL_SYSTEMS, G, S.grade_nfl, lambda g: g["season"] >= 2019)
    assert all(x["verdict"] == "MUESTRA CHICA" for x in r)                  # 2 partidos: nada se valida


def test_partidos_proximos_usan_linea_de_pinnacle():
    G = S.load_nfl(CSV)
    up = S.nfl_upcoming(G, now=time.mktime((2098, 12, 30, 0, 0, 0, 0, 0, 0)), live_spread={"401": 3.5}, live_total={"401": 47.5})
    assert len(up) == 1 and up[0]["spread"] == -3.5 and up[0]["total"] == 47.5      # local recibe 3.5
    m = S.matches(S.NFL_SYSTEMS, up, {})
    ids = {h["id"] for h in m[0]["hits"]}
    assert {"nfl_home_dog", "nfl_div_dog", "nfl_key3_dog", "nfl_rest_edge", "nfl_prime_dog"} <= ids


FD = """Div,Date,Time,HomeTeam,AwayTeam,FTHG,FTAG,FTR,Referee,PSCH,PSCD,PSCA,PC>2.5,PC<2.5
E0,10/08/2024,15:00,Arsenal,Wolves,2,0,H,X,1.30,6.0,11.0,1.6,2.4
E0,17/08/2024,15:00,Wolves,Chelsea,2,6,A,X,3.9,3.8,1.95,1.7,2.2
E0,24/08/2024,15:00,Chelsea,Wolves,1,1,D,X,1.40,5.0,8.0,1.5,2.6
"""


def test_futbol_cierre_pinnacle_y_racha():
    F = S.fd_prev(S.load_fd(FD, "E0", "2425"))
    w = F[2]
    assert w["a_last"] == "L" and w["a_lstreak"] == 2                       # Wolves llega con 2 derrotas
    assert S.grade_fd(F[1], "1x2", "away") == ("W", 0.95)
    assert S.grade_fd(F[2], "ou", "over") == ("L", -1.0)
    s = next(x for x in S.FD_SYSTEMS if x["id"] == "fd_away_fav")
    assert s["pick"](F[1]) == "away" and s["pick"](F[0]) is None


def test_puntaje_solo_cuenta_lo_validado():
    hits = [dict(market="ats", side="home", verdict="SIN VENTAJA"), dict(market="ats", side="home", verdict="TENDENCIA"),
            dict(market="ats", side="away", verdict="VALIDADO")]
    sc = S.score(hits)
    assert sc[("ats", "home")] == 8 and sc[("ats", "away")] == 30


def test_nba_nhl_historial_propio(tmp_path, monkeypatch):
    monkeypatch.setenv("APUESTAS_DB", str(tmp_path / "h.db"))
    from server import history
    history._conn = None; history._last_line.clear(); history._last_split.clear()
    c = history._open()
    c.execute("""CREATE TABLE IF NOT EXISTS predictions(id INTEGER PRIMARY KEY AUTOINCREMENT, sport TEXT, league TEXT, eid TEXT, start_ts INTEGER,
                 home TEXT, away TEXT, home_id TEXT, away_id TEXT, payload TEXT, created_at INTEGER, updated_at INTEGER, status TEXT, graded_at INTEGER,
                 r_ml TEXT, r_total TEXT, r_spread TEXT, r_score TEXT, r_sets TEXT, r_corners TEXT, score_text TEXT, final_home REAL, final_away REAL,
                 note TEXT, r_btts TEXT, UNIQUE(league, eid))""")
    t0 = 1797000000
    # juego 1: BOS ayer; juego 2: BOS en back-to-back de visitante contra NY descansado; NY local no favorito +4.5 y gana
    c.execute("INSERT INTO predictions(league, eid, start_ts, home, away, final_home, final_away) VALUES('nba','1',?,'MIA','BOS',100,110)", (t0,))
    c.execute("INSERT INTO predictions(league, eid, start_ts, home, away, final_home, final_away) VALUES('nba','2',?,'NY','BOS',112,108)", (t0 + 86400,))
    c.commit()
    history.record("nba", "2", [dict(id="pin", ml=dict(home=170, away=-200), spread=dict(home=dict(line=4.5, price=-110), away=dict(line=-4.5, price=-110)),
                                     total=dict(over=dict(line=224.5, price=-110), under=dict(line=224.5, price=-110)))], {}, ts=t0 + 80000)
    G = S.load_own("nba")
    g = G[1]
    assert g["spread"] == -4.5 and S._dog(g) == "home" and g["a_rest"] == 1.0 and S._b2b(g, "away")
    sys = {x["id"]: x for x in S.own_systems("nba")}
    assert sys["nba_fade_b2b"]["pick"](g) == "home" and sys["nba_ml_home_dog"]["pick"](g) == "home"
    assert S.grade_nfl(g, "ml", "home")[0] == "W" and S.grade_nfl(g, "ats", "home")[0] == "W"
    P = S.own_panel("nba")
    assert P["n_games"] == 2 and all(x["verdict"] == "MUESTRA CHICA" for x in P["systems"])


def test_rendimiento_drawdown_y_calificacion():
    pf = S.perf([(2020, [1, -1, -1, -1, 2]), (2021, [-1, 1])])
    assert pf["max_dd"] == 3 and pf["seasons"] == 2 and pf["seasons_pos"] == 0 and pf["curve"] == [[2020, 0], [2021, 0]]
    a = dict(n=600, units=30.0); t2 = dict(z=3.0, units=10.0)
    assert S.system_score(a, t2, dict(seasons=10, seasons_pos=10, max_dd=0)) == 100
    assert S.system_score(dict(n=600, units=-5.0), t2, dict(seasons=10, seasons_pos=10, max_dd=0)) <= 30


def test_buscador_reconstruye_y_corrige_por_multiples_pruebas():
    s = S._auto_system("nfl", "total", "under", ["wind", "late"])
    g = dict(wind=12, type="REG", week=12, total=44, div=False, time="13:00", roof="outdoors")
    assert s["pick"](g) == "under" and s["id"] == "auto:nfl:total:under:wind+late"
    assert s["pick"](dict(g, wind=5)) is None
    # sin ninguna señal real, nada debe sobrevivir: datos con resultado aleatorio parejo
    import random
    random.seed(3)
    G = []
    for i in range(3000):
        sp = random.choice([-3.5, 3.5, -7.5, 7.5]); tot = 44.5
        m = sp + random.choice([-1, 1]) * random.choice([1, 2, 4, 6, 9])          # margen del local centrado en la línea (sin ventaja)
        t = tot + random.choice([-1, 1]) * random.choice([1, 3, 5, 8])            # total centrado en la línea (sin ventaja)
        hs = (t + m) / 2; as_ = (t - m) / 2
        G.append(dict(season=2010 + i % 14, week=1 + i % 17, type="REG", home="A", away="B", hs=hs, as_=as_,
                      spread=sp, total=tot, hso=None, aso=None, oo=None, uo=None, hml=None, aml=None, div=i % 3 == 0,
                      roof="outdoors", wind=float(i % 20), hrest=7, arest=7, neutral=False, time="13:00", h_prev=None, a_prev=None))
    f = S.finder("nfl", G, S.grade_nfl, lambda g: g["season"] >= 2019)
    assert f["tested"] > 500 and f["survived"] == 0
