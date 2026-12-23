"""T125: patas de jugador de fútbol en el SGP Lab. Dependencia medida (exp. 26 y 28) como razón de momios; lo no medido no se calcula."""
import json, pathlib, shutil, subprocess

import pytest

from server import montecarlo as MC, sgp

ROOT = pathlib.Path(__file__).resolve().parents[1]
E26 = json.load(open(ROOT / "lab/resultados/jugador_equipo.json", encoding="utf-8"))["pares"]
E28 = json.load(open(ROOT / "lab/resultados/sgp_jugador.json", encoding="utf-8"))["pares"]
FJ = {"equipos": {"home": {"jugadores": [{"name": "Ana", "p_gol": {"p": 0.35}, "stats": {"shots": {"mu": 2.4, "r": None}}},
                                         {"name": "Por", "stats": {"saves": {"mu": 3}}}]},
                  "away": {"jugadores": [{"name": "Cris", "p_gol": {"p": 0.25}, "stats": {"shots": {"mu": 1.8, "r": None}}}]}}}


def test_server_players_and_dependency():
    pj = MC.sgp_players(FJ)
    assert [j["nombre"] for j in pj["jugadores"]] == ["Ana", "Cris"]               # el portero no entra
    assert abs(pj["jugadores"][0]["rem2"] - 0.6916) < 1e-3                          # P(Poisson(2.4) ≥ 2)
    assert "Experimental" in pj["nota"] and pj["dep"] == sgp.player_dep()
    assert pj["dep"]["rem|G3"]["ok"] is False and pj["dep"]["gol|W"]["ok"] is True
    assert MC.sgp_players(None) is None


def test_dependency_comes_from_measured_lifts():
    D = sgp.player_dep()
    for k, v in E28.items():
        a, b = k.split("|"); one = E26.get(f"{sgp._E26[a]} + {sgp._E26.get(b)}")
        lift = one["lift_entrena"] if one else v["lift"]
        assert abs(sgp.joint_or(v["p_a"], v["p_b"], D[k]["o"]) / (v["p_a"] * v["p_b"]) - lift) < 0.002        # recupera el lift medido
        if one: assert abs(one["lift_entrena"] - v["lift"]) <= 0.002 and D[k]["ok"] == one["acepta"]           # exp. 28 reproduce el 26


def test_joint_or_stays_inside_bounds():
    for pa in (0.02, 0.16, 0.6):
        for pb in (0.1, 0.69, 0.95):
            for d in sgp.player_dep().values():
                x = sgp.joint_or(pa, pb, d["o"]); assert max(0, pa + pb - 1) < x < min(pa, pb) and x >= pa * pb


@pytest.mark.skipif(not shutil.which("node"), reason="node no disponible")
def test_browser_math_matches_server_and_refuses_unmeasured():
    src = (ROOT / "static/pizarra.js").read_text(encoding="utf-8")
    fns = src[src.index("function sgpLegs("):src.index("function sgpRender(")]
    J = dict(MC.sgp_players(FJ), jugadores=[dict(nombre="Ana", lado="home", anota=.3, rem2=.5), dict(nombre="Bea", lado="away", anota=.2, rem2=.4)])
    js = fns + f"""
const s={json.dumps(dict(tipo="futbol", sgp=dict(lh=1.6, la=1.1, rho=-0.05, jugadores=J)))}, L=sgpLegs(s), leg=n=>{{ const l=L.find(x=>x[2]===n); if(!l) throw n; return l; }}, f=(...n)=>sgpCalc(s,n.map(leg));
console.log(JSON.stringify({{w:f('Ana anota','Gana el local'), three:f('Ana anota','Gana el local','Más de 2.5 goles'), notw:f('Ana anota','Visitante o empate'), under:f('Bea anota','Menos de 2.5 goles'),
  inc:f('Ana anota','Visitante sin recibir gol'), red:f('Bea anota','Visitante más de 0.5'), away:f('Bea remata 2+','Visitante más de 1.5'), ind:f('Ana remata 2+','Más de 2.5 goles'),
  no1:f('Ana anota','Empate'), no2:f('Ana anota','Ambos anotan: sí'), no3:f('Ana anota','Bea anota'), no4:f('Ana anota','Visitante o empate','Menos de 2.5 goles'), no5:f('Ana anota','Ana remata 2+','Gana el local'),
  imp:f('Ana anota','Gana el local','Empate'), team:f('Ambos anotan: sí','Más de 2.5 goles')}}));"""
    r = json.loads(subprocess.run(["node", "-e", js], capture_output=True, text=True, check=True, encoding="utf-8").stdout)
    M = lambda *l: sgp.soccer_joint([dict(market=m, selection=x, line=n) for m, x, n in l], 1.6, 1.1)["p_conjunta"]
    D = sgp.player_dep(); W, G3 = ("ml", "home", None), ("total", "over", 2.5)
    near = lambda x, y: abs(x - y) < 2e-4
    assert near(r["w"]["pj"], sgp.joint_or(.3, M(W), D["gol|W"]["o"])) and r["w"]["pj"] > .3 * M(W)
    assert near(r["three"]["pj"], sgp.joint_or(.3, M(W, G3), D["gol|W+G3"]["o"]))
    assert near(r["notw"]["pj"] + r["w"]["pj"], .3) and r["notw"]["pj"] < .3 * (1 - M(W))                # complemento exacto, correlación negativa
    assert near(r["under"]["pj"], .2 - sgp.joint_or(.2, M(G3), D["gol|G3"]["o"]))
    assert r["inc"]["pj"] == 0 and r["imp"]["pj"] == 0 and r["red"]["pj"] == .2
    assert near(r["away"]["pj"], sgp.joint_or(.4, M(("tt_away", "over", 1.5)), D["rem|T2"]["o"]))
    assert near(r["ind"]["pj"], .5 * M(G3)) and "no pasó el criterio" in r["ind"]["notas"][0]
    assert all("no" in r[k] and "pj" not in r[k] for k in ("no1", "no2", "no3", "no4", "no5"))
    assert "EXPERIMENTAL" in r["w"]["metodo"] and "notas" not in r["team"] and r["team"]["pj"] > r["team"]["mg"][0] * r["team"]["mg"][1]   # patas de equipo: sin cambios
