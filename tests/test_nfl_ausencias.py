"""nfl-ausencias-v1: paridad con el laboratorio, sin mirar el futuro, registro que no toca otros modelos y sólo acarreos."""
import json, sqlite3
from pathlib import Path

import pytest

from server import history, nfl_ausencias as N

F = json.loads((Path(__file__).parent / "fixtures" / "nfl_ausencias_paridad.json").read_text(encoding="utf-8")); FILAS, W, PID = [tuple(f) for f in F["filas"]], F["semana"], F["pid"]
HOY = {f[1] for f in FILAS if f[0] == W and f[4] + f[5] + f[6] > 0}


def _v(filas=FILAS, conoc=lambda p, n: p not in HOY): return N.variables(filas, PID, conoc, W)


def test_paridad_con_el_laboratorio():
    x = _v()["x"]; assert x == pytest.approx(F["esperado"], abs=1e-9)
    S = N.coef()["stats"]["carries"]; h = F["previos"][-8:]; assert (sum(h) + 2 * S["media"]) / (len(h) + 2) == pytest.approx(F["mu0"], abs=1e-9)


def test_no_mira_el_futuro():
    sin = [f for f in FILAS if f[0] < W]; assert len(sin) < len(FILAS) and _v(sin)["x"] == _v()["x"]


def test_una_baja_de_corredor_sube_los_acarreos():
    prev = F["previos"]; otro = next(f for f in _v()["faltan"] if f["pos"] == "RB"); ids = {f[2]: f[1] for f in FILAS}
    fuera, juega = (N.proyectar(_v(conoc=lambda p, n, k=k: k if p == ids[otro["nombre"]] else False)["x"], prev, 12.5) for k in (True, False))
    assert fuera["mu_con"] > juega["mu_con"] and fuera["p_con"] > juega["p_con"] and fuera["mu_sin"] == juega["mu_sin"]


def test_sin_noticia_cuenta_como_fuera_si_falto_a_los_dos_ultimos():
    a, b = _v(conoc=lambda p, n: None), _v(conoc=lambda p, n: False); ult = sorted({f[0] for f in FILAS if f[0] < W})[-2:]
    jugo = {f[1] for f in FILAS if f[0] in ult and f[4] + f[5] + f[6] > 0}; nom = {f[2]: f[1] for f in FILAS}
    assert {nom[f["nombre"]] for f in a["faltan"] if f["fuera"]}.isdisjoint(jugo) and not any(f["fuera"] for f in b["faltan"])


def test_poco_historial_no_proyecta():
    assert N.variables([f for f in FILAS if f[0] < 3], PID, lambda p, n: None) is None and N.proyectar(_v()["x"], [1, 0, 2, 1], 5.5) is None


def test_solo_acarreos_cumple_el_criterio():
    S = N.coef()["stats"]; assert S["carries"]["cumple"] and S["carries"]["prueba"]["ic"][0] > 0 and not S["rush_yds"]["cumple"]


def test_registro_antes_del_partido_sin_tocar_pm_preds(tmp_path, monkeypatch):
    from server import nflverse
    monkeypatch.setenv("APUESTAS_DB", str(tmp_path / "h.db"))
    c = sqlite3.connect(":memory:", check_same_thread=False); monkeypatch.setattr(history, "_open", lambda: c); nflverse._c()
    ix = {k: i for i, k in enumerate(nflverse.COLS)}
    for w, p, nm, pos, ca, ta, co in FILAS:
        if w >= W: continue
        v = [None] * len(nflverse.COLS); v[ix["season"]], v[ix["week"]], v[ix["game_id"]], v[ix["player_id"]], v[ix["name"]], v[ix["team"]], v[ix["position"]], v[ix["carries"]], v[ix["targets"]], v[ix["completions"]] = 2026, w, f"g{w}", p, nm, "WAS", pos, ca, ta, co
        c.execute(f"INSERT INTO nfl_jp VALUES({','.join('?' * len(v))})", v)
    c.execute("CREATE TABLE inj_cur(league TEXT, name TEXT, bucket TEXT)"); nm = next(f[2] for f in FILAS if f[1] == PID); fila = dict(aid="1", player=nm, team="WSH", key="rush_att", line=12.5, p_pin=.5, over_price=-110, under_price=-110)
    it = dict(league="nfl", eid="9", start_ts=10_000, rows=[fila, dict(fila, key="rush_yds", line=60.5)])
    assert N.anotar(it, 5_000) == 1 and N.anotar(dict(it, rows=[dict(fila, p_pin=.55)]), 6_000) == 0          # una sola vez; después sólo se mueve el cierre
    p0, base, ref, cierre, ver = c.execute("SELECT p, p_base, p_ref, p_close, version FROM exp_preds").fetchone(); assert (ref, cierre, ver) == (.5, .55, N.VERSION) and 0 < p0 < 1 and 0 < base < 1 and "aus" in it["rows"][0] and "aus" not in it["rows"][1]
    assert N.anotar(dict(it, start_ts=5_000), 5_000) == 0 and not c.execute("SELECT 1 FROM sqlite_master WHERE name='pm_preds'").fetchone()


def test_estados_usa_el_plantel_cuando_el_reporte_se_queda_corto():
    """Caso real del 23-dic-2026: ESPN corta el reporte en 25 movimientos y Stephen Carlson (reserva de lesionados) no aparecía. «Active» no prueba que juegue."""
    at = lambda *n: [dict(displayName=x) for x in n]; inj = lambda n, s, d: dict(athlete=dict(displayName=n, id=n), status=s, date=d)
    pl = dict(athletes=[dict(position="offense", items=at("Colston Loveland", "Kyle Monangai", "Roschon Johnson", "Dudoso Uno", "Baja Uno")), dict(position="injuredReserveOrOut", items=at("Stephen Carlson")), dict(position="practiceSquad", items=at("Dameon Pierce"))])
    rep = [inj("Colston Loveland", "Active", "2026-12-23T19:35Z"), inj("Kyle Monangai", "Active", "2026-12-01T00:00Z"), inj("Dudoso Uno", "Questionable", "2026-12-23T00:00Z"), inj("Baja Uno", "Doubtful", "2026-12-23T00:00Z")]
    R, nom = N.estados(pl, rep); assert R == {"dudoso uno": False, "baja uno": True, "stephen carlson": True, "dameon pierce": True} and "roschon johnson" in nom
