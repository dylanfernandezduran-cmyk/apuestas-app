"""Fuentes de cuotas (F4): estados del panel según el horario de cada proveedor, 403/429/tiempo agotado, saldo oficial que caduca,
OddsLink y SportsGameOdds con respuestas de ejemplo de su documentación pública, y una casa = un voto."""
import asyncio, json, time
from pathlib import Path
import httpx, pytest
from server import cache as HC, cuotas_ext as CX, history, mascasas as MC, nbanhl as NH, proveedores as PV

NOW = 1_798_140_000                                     # 24-dic-2026, 13:20 CDMX
H = 3600


@pytest.fixture
def db(tmp_path, monkeypatch):
    monkeypatch.setenv("APUESTAS_DB", str(tmp_path / "h.db"))
    history._conn = None; history._last_line.clear(); history._last_split.clear()
    CX._last.clear(); CX._seeded.clear(); NH._last.clear(); HC.STATS["by_host"] = {}; PV._persisted.clear(); HC._pausa.clear(); HC._seguidos.clear()
    monkeypatch.setattr(CX, "ESPERA_REINTENTO", 0)
    for p in CX.PROV.values(): monkeypatch.delenv(p["env"], raising=False)
    monkeypatch.delenv("ODDSPAPI_KEY", raising=False)
    yield
    history._conn = None; HC._pausa.clear(); HC._seguidos.clear()


class R:
    def __init__(self, code=200, data=None, headers=None, text=""): self.status_code, self._d, self.headers, self.text = code, data, headers or {}, text
    def json(self): return self._d


def _st(**x):
    base = dict(ok=0, fail=0, last_ok=None, last_err=None)
    return PV._state(dict(key=None), base, dict(last_ok=x.pop("last_ok", None)), NOW, x)


# ---------------------------------------------------------------- estados según el horario de cada fuente
def test_no_es_viejo_antes_de_su_siguiente_consulta():
    st, nota = _st(last_ok=NOW - 8 * H, every_h=12, next_run=NOW + 4 * H)            # The Odds API: cada 12 h
    assert st == "ok" and "cada 12 h" in nota and "17:20" in nota
    assert _st(last_ok=NOW - 5 * H, every_h=6, next_run=NOW + H)[0] == "ok"           # Betting Data: cada 6 h
    assert _st(last_ok=NOW - 20 * H, every_h=12)[0] == "viejo"                        # ya pasó 1.6 veces su intervalo
    assert _st(last_ok=NOW - 4 * H)[0] == "viejo"                                     # se consulta en cada corrida: 3 h


def test_pausa_dice_el_motivo_y_la_hora():
    st, nota = _st(last_ok=NOW - H, blocked_until=NOW + 2 * H, blocked_why="cupo")
    assert st == "pausa" and "cupo gratis" in nota and "15:20" in nota
    assert "más lento" in _st(last_ok=NOW - H, blocked_until=NOW + 60, blocked_why="ritmo")[1]


def test_oddspapi_en_espera_cuando_no_hay_futbol(db, monkeypatch):
    monkeypatch.setenv("ODDSPAPI_KEY", "x")
    MC._cache_put("last_day", "2026-12-24")
    with history._lock:
        c = MC._c(); c.execute("INSERT INTO oddspapi_calls VALUES('2026-12-20', 8)"); c.commit()
    op = next(p for p in PV.panel(NOW)["providers"] if p["id"] == "oddspapi")
    assert op["state"] == "en_espera" and "2026-12-20" in op["note"]
    MC._cache_put("last_day", "2026-12-23")                                           # hoy todavía no revisa y ya pasó su hora: no se disimula
    assert MC.espera(NOW) is None and next(p for p in PV.panel(NOW)["providers"] if p["id"] == "oddspapi")["state"] == "sin_datos"


# ---------------------------------------------------------------- errores HTTP y saldo oficial
def test_429_por_ritmo_y_por_cupo(db):
    assert CX._http("oddslink", "u", now=NOW, getter=lambda *a, **k: R(429, headers={"Retry-After": "2"}, text='{"error":{"code":"SPEED_LIMIT"}}')) is None
    assert CX._meta("oddslink:blocked_until") == NOW + CX.PAUSA_RITMO_S and CX._meta("oddslink:blocked_why") == "ritmo"
    CX._http("bettingdata", "u", now=NOW, getter=lambda *a, **k: R(429, text='{"error":{"code":"ALLOWANCE_SPENT"}}'))
    assert CX._meta("bettingdata:blocked_until") == NOW + CX.PAUSA_CUPO_H * H and CX._meta("bettingdata:blocked_why") == "cupo"
    assert not CX.can_spend("bettingdata", 1, NOW + H) and CX.can_spend("bettingdata", 1, NOW + 7 * H)


def test_403_por_cupo_no_se_confunde_con_llave_rechazada(db):
    CX._http("propline", "u", now=NOW, getter=lambda *a, **k: R(403, text='{"error":"OUT_OF_USAGE_CREDITS"}'))
    assert "cupo" in HC.STATS["by_host"]["api.prop-line.com"]["last_err"]
    CX._meta("propline:blocked_until", 0)
    CX._http("propline", "u", now=NOW, getter=lambda *a, **k: R(403, text="forbidden"))
    assert "llave" in HC.STATS["by_host"]["api.prop-line.com"]["last_err"] and not CX._meta("propline:blocked_until")


def test_un_reintento_si_el_servidor_falla_y_gasta_una_vez(db):
    seq = [R(503), R(200, [1])]
    assert CX._http("oddslink", "u", now=NOW, getter=lambda *a, **k: seq.pop(0)) == [1] and CX.usage("oddslink", NOW)["day"] == 1
    n = []
    def tarda(*a, **k): n.append(1); raise httpx.ReadTimeout("x")
    assert CX._http("oddslink", "u", now=NOW, getter=tarda) is None and len(n) == 2
    assert HC.STATS["by_host"]["oddslink.app"]["last_err"] == "ReadTimeout"


def test_saldo_oficial_caduca_y_no_apaga_para_siempre(db):
    CX._http("theoddsapi", "u", cost=3, now=NOW, getter=lambda *a, **k: R(200, [], headers={"x-requests-remaining": "5", "x-requests-used": "495"}))
    u = CX.status(NOW)["theoddsapi"]
    assert u["remaining"] == 5 and u["used_official"] == 495 and u["sin_creditos"] and not CX.can_spend("theoddsapi", 3, NOW + H)
    assert CX.can_spend("theoddsapi", 3, NOW + 25 * H)                                # al día siguiente se permite volver a preguntar
    ene = NOW + 9 * 86400
    assert not CX.sin_creditos("theoddsapi", ene) and CX.can_spend("theoddsapi", 3, ene)      # el mes nuevo renueva los créditos


class Cliente:
    def __init__(self, resp): self.resp, self.n = list(resp), 0
    async def get(self, *a, **k):
        self.n += 1; r = self.resp.pop(0) if len(self.resp) > 1 else self.resp[0]
        if isinstance(r, Exception): raise r
        return r


def _get(monkeypatch, resp, urls):
    cl = Cliente(resp); monkeypatch.setattr(HC, "client", lambda: cl); monkeypatch.setattr(HC, "_sem", asyncio.Semaphore(4))
    async def rapido(s): return None
    monkeypatch.setattr(HC.asyncio, "sleep", rapido)
    async def corre(): return [await HC.get_json(u, ttl=0) for u in urls]
    return cl, asyncio.run(corre())


def test_403_de_pinnacle_se_respeta_y_se_deja_de_insistir(db, monkeypatch):
    async def curl(*a, **k): raise AssertionError("no se debe probar con otro cliente")
    monkeypatch.setattr(HC, "_curl_get", curl); monkeypatch.setattr(HC, "_curl_until", time.time() + 600)
    b = "https://guest.api.arcadia.pinnacle.com/"
    cl, out = _get(monkeypatch, [R(403)], [b + str(i) for i in range(6)])
    assert out == [None] * 6 and cl.n == HC.FRENO_403 and HC.pausado("guest.api.arcadia.pinnacle.com") == "HTTP 403"
    assert HC.STATS["by_host"]["guest.api.arcadia.pinnacle.com"]["fail"] == 3


def test_403_aislados_no_apagan_la_fuente(db, monkeypatch):
    b = "https://api.actionnetwork.com/"
    cl, out = _get(monkeypatch, [R(403), R(200, 1), R(403), R(200, 2), R(403), R(200, 3)], [b + str(i) for i in range(6)])
    assert out == [None, 1, None, 2, None, 3] and not HC.pausado("api.actionnetwork.com")


def test_cache_registra_429_5xx_y_tiempo_agotado(db, monkeypatch):
    _get(monkeypatch, [R(500)], ["https://a.test/x"]); assert HC.STATS["by_host"]["a.test"]["last_err"] == "HTTP 500"
    cl, _ = _get(monkeypatch, [httpx.ConnectTimeout("x")], ["https://b.test/x"]); assert cl.n == 2 and HC.STATS["by_host"]["b.test"]["last_err"] == "ConnectTimeout"
    cl, _ = _get(monkeypatch, [R(429, headers={"retry-after": "90"})], ["https://c.test/1", "https://c.test/2"])
    assert cl.n == 1 and HC.pausado("c.test") == "HTTP 429"


# ---------------------------------------------------------------- integraciones preparadas (faltan las llaves)
G = [dict(id="401", home=dict(name="Boston Celtics"), away=dict(name="New York Knicks"), date="2026-12-24T23:00Z", state="pre")]
_o = lambda n, p, pt=None: dict(name=n, price=p, **({} if pt is None else dict(point=pt, main=True)))
OL = [{"id": "nba:x", "sport_key": "nba", "commence_time": "2026-12-24T23:00:00.000Z", "is_live": False, "home_team": "Boston Celtics", "away_team": "New York Knicks",
       "bookmakers": [{"key": "pinnacle", "last_update": None, "markets": [
           {"key": "h2h", "outcomes": [_o("New York Knicks", 2.75), _o("Boston Celtics", 1.5)]},
           {"key": "totals", "outcomes": [_o("Over", 1.9, 221.5), _o("Under", 1.95, 221.5)]},
           {"key": "totals", "period": "1h", "outcomes": [_o("Over", 1.9, 110.5), _o("Under", 1.9, 110.5)]}]}]},
      {"id": "nba:y", "commence_time": "2026-12-24T23:00:00.000Z", "is_live": True, "home_team": "Boston Celtics", "away_team": "New York Knicks", "bookmakers": []}]


def _con_llave(monkeypatch, pid):
    monkeypatch.setenv(CX.PROV[pid]["env"], "x")
    async def juegos(lg): return G if lg == "nba" else []
    monkeypatch.setattr(CX, "_games", juegos)


def test_oddslink_lee_pinnacle_y_descarta_periodos_y_en_vivo(db, monkeypatch):
    _con_llave(monkeypatch, "oddslink"); ped = []
    def getter(url, params=None, headers=None, timeout=None): ped.append((url, headers)); return R(200, OL, {"x-requests-remaining": "999", "x-requests-used": "1"})
    assert asyncio.run(CX.run_oddslink(NOW, getter)) == 4
    assert ped == [("https://oddslink.app/v1/sports/nba/odds", {"X-API-Key": "x"})]                 # la llave va en el encabezado, nunca en la dirección
    L = {(r["book"], r["market"], r["side"]): (r["line"], r["price"]) for r in CX.latest("nba", "401")}
    assert L[("pinnacle", "ml", "home")] == (None, 1.5) and L[("pinnacle", "total", "over")] == (221.5, 1.9)
    assert asyncio.run(CX.run_oddslink(NOW + H, getter)) == 0 and len(ped) == 1                     # todavía no toca


def _sgo(odds): return {"success": True, "data": [{"eventID": "e", "leagueID": "NBA", "teams": {"home": {"names": {"long": "Boston Celtics"}}, "away": {"names": {"long": "New York Knicks"}}},
                         "status": {"startsAt": "2026-12-24T23:00:00.000Z", "started": False, "live": False}, "players": {"JT": {"name": "Jayson Tatum"}}, "odds": odds}]}
def _odd(side, books, stat="points", per="game"): return dict(statID=stat, playerID="JT", periodID=per, betTypeID="ou", sideID=side, started=False, ended=False, cancelled=False, byBookmaker=books)
_b = lambda o, l="27.5", av=True: dict(odds=o, overUnder=l, available=av)


def test_sportsgameodds_solo_props_vigentes(db, monkeypatch):
    _con_llave(monkeypatch, "sportsgameodds")
    pl = _sgo({"a": _odd("over", {"betmgm": _b("-118"), "caesars": _b("+100", av=False)}), "b": _odd("under", {"betmgm": _b("-108")}),
               "c": _odd("over", {"betmgm": _b("-110")}, per="1h"), "d": _odd("over", {"betmgm": _b("-110")}, stat="dunks")})
    ped = []
    def getter(url, params=None, headers=None, timeout=None): ped.append(params); return R(200, pl)
    assert asyncio.run(CX.run_sportsgameodds(NOW, getter)) == 2 and ped[0]["limit"] == 1 and CX.usage("sportsgameodds", NOW)["day"] == 1
    x = NH.props_view("nba", "401", now=NOW + 60)[0]
    assert x["key"] == "pts" and [b["book"] for b in x["books"]] == ["betmgm"]                      # el precio no disponible de Caesars no entra


def test_formato_no_reconocido_se_reporta_y_no_inventa(db, monkeypatch):
    _con_llave(monkeypatch, "sportsgameodds")
    assert asyncio.run(CX.run_sportsgameodds(NOW, lambda *a, **k: R(200, {"data": [{"otra": 1}]}))) == 0
    assert "no reconocido" in HC.STATS["by_host"]["api.sportsgameodds.com"]["last_err"]


def test_sin_llave_no_consultan_y_dicen_que_secreto_falta(db):
    def nunca(*a, **k): raise AssertionError("sin llave no se consulta")
    assert asyncio.run(CX.run_oddslink(NOW, nunca)) == 0 and asyncio.run(CX.run_sportsgameodds(NOW, nunca)) == 0
    P = {p["id"]: p for p in PV.panel(NOW)["providers"]}
    for pid in ("oddslink", "sportsgameodds"): assert P[pid]["state"] == "sin_llave" and P[pid]["key_name"] == CX.PROV[pid]["env"]
    yml = open(".github/workflows/pages.yml", encoding="utf-8").read()
    assert all(f"secrets.{p['env']}" in yml for p in CX.PROV.values())                              # el nombre del panel es el que lee la automatización


# ---------------------------------------------------------------- una casa = un voto; fantasía e intercambios no son casas
def _p(b, s, pr, l=2.5, who="Jayson Tatum"): return dict(book=b, player=who, aid="1", key="stl", side=s, line=l, price=pr)
def _par(b, o, u): return [_p(b, "over", o), _p(b, "under", u)]


def test_fantasia_e_intercambio_nunca_son_mejor_precio_ni_votan(db):
    NH.store("nba", "1", "propline", _par("draftkings", -190, 145) + _par("fanduel", -185, 142) + _par("bovada", -188, 140)
             + _par("prizepicks", 100, 100) + _par("pick6", 100, 100) + _par("novig", 400, -900) + _par("fliff", 150, -200), NOW)
    x = NH.props_view("nba", "1", now=NOW)[0]
    assert x["fair_src"] == "consenso de 3 casas" and x["n_books"] == 3 and .60 < x["fair"] < .62
    assert x["best"]["over"]["book"] == "FanDuel" and x["best"]["over"]["ev"] < 0                   # antes: PrizePicks +100 con +22 % falso


def test_misma_casa_por_varias_fuentes_o_misma_plataforma_vale_un_voto(db):
    NH.store("nba", "1", "espn", _par("draftkings", -110, -110), NOW)
    NH.store("nba", "1", "propline", _par("draftkings", -110, -110) + _par("unibet", -110, -110) + _par("betrivers", -110, -110) + _par("betparx", -110, -110), NOW)
    x = NH.props_view("nba", "1", now=NOW)[0]
    assert x["n_books"] == 2 and x["fair"] is None and x["best"]["over"]["ev"] is None              # DraftKings + Kambi = 2 voces, no 5


def test_prop_retirado_o_foto_vieja_deja_de_mostrarse(db):
    NH.store("nba", "1", "propline", _par("draftkings", -110, -110) + _par("fanduel", -110, -110), NOW)
    NH.store("nba", "1", "propline", _par("fanduel", -110, -110), NOW + 600)                        # DraftKings lo quitó
    assert [b["book"] for b in NH.props_view("nba", "1", now=NOW + 700)[0]["books"]] == ["fanduel"]
    assert NH.props_view("nba", "1", now=NOW + 5 * H) == []                                         # nadie lo confirma desde hace 5 h
    v = NH.props_view("nba", "1", start_ts=NOW + H, now=NOW + 5 * H)[0]                             # ya empezó: se conservan apertura y cierre
    assert {b["book"] for b in v["books"]} == {"draftkings", "fanduel"} and v["books"][0]["over"]["close"] == -110


def test_precio_que_nadie_mas_paga_no_es_el_mejor(db):
    NH.store("nba", "1", "propline", _par("draftkings", -110, -110) + _par("fanduel", -112, -108) + _par("bovada", -108, -112) + _par("bet99", 130, -160), NOW)
    b = NH.props_view("nba", "1", now=NOW)[0]["best"]["over"]
    assert b["book"] == "Bovada" and b["respaldo"] is True


# ---------------------------------------------------------------- enlaces a props que no existían (issue #119)
def test_todo_prop_publicado_lleva_a_una_ficha(monkeypatch):
    """Sólo se generaban 700 fichas y el 26-dic-2026 había 2,591 props con enlace: el 73 % abría una página de error. El resto va sin historia de líneas."""
    s = (Path(__file__).resolve().parents[1] / "scripts/build_static.py").read_text(encoding="utf-8")
    assert "ligeros(want[PMAX:]" in s and "ligeros(want[ya:]" in s and "hist=0" in s
    import importlib.util, sys
    raiz = Path(__file__).resolve().parents[1]; monkeypatch.setattr(sys, "argv", ["x", "site", "48"]); monkeypatch.syspath_prepend(str(raiz / "scripts")); monkeypatch.syspath_prepend(str(raiz))
    m = importlib.util.spec_from_file_location("bs", raiz / "scripts/build_static.py"); bs = importlib.util.module_from_spec(m); m.loader.exec_module(bs)
    assert bs.key_for("/api/prop/nba/1/2/pts?hist=10") == "data/prop/nba/1/2/pts@hist_10.json"          # el nombre que pide la página


def test_phi_rapida_es_identica():
    import math
    import numpy as np
    from server import simjug
    z = np.random.default_rng(7).standard_normal((500, 4)); v = 0.5 * (1 + np.vectorize(math.erf)(z / math.sqrt(2)))
    assert (simjug._phi(z) == v).all()


def test_partido_terminado_no_pide_un_tablero_que_no_se_publica():
    raiz = Path(__file__).parents[1]; js = (raiz / "static" / "pizarra.js").read_text(encoding="utf-8"); b = (raiz / "scripts" / "build_static.py").read_text(encoding="utf-8")
    assert "STATIC&&d.game.state==='post'" in js and 'l in ("nba", "nhl") and g["state"] != "post"' in b      # la app y la publicación usan la misma condición
