"""T125: patas de jugador de fútbol en el SGP Lab con el lift medido jugador–equipo (exp. 26), experimental."""
import json, os, shutil, subprocess, pytest
from server import montecarlo as MC
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FJ = {"equipos": {"home": {"jugadores": [{"name": "Ana", "p_gol": {"p": 0.35}, "stats": {"shots": {"mu": 2.4, "r": None}}},
                                         {"name": "Por", "stats": {"saves": {"mu": 3}}}]},
                  "away": {"jugadores": [{"name": "Cris", "p_gol": {"p": 0.25}, "stats": {"shots": {"mu": 1.8, "r": None}}}]}}}


def test_server_players_and_lifts():
    pj = MC.sgp_players(FJ)
    assert [j["nombre"] for j in pj["jugadores"]] == ["Ana", "Cris"]               # el portero no entra
    assert pj["lifts"]["anota|tt2"]["lift"] == 1.743 and pj["lifts"]["anota|tt2"]["acepta"]
    assert pj["lifts"]["rem2|over25"]["acepta"] is False
    assert abs(pj["jugadores"][0]["rem2"] - 0.6916) < 1e-3                          # P(Poisson(2.4) ≥ 2)
    assert "Experimental" in pj["nota"]


@pytest.mark.skipif(not shutil.which("node"), reason="node no disponible")
def test_js_joint_uses_lift_and_flags():
    src = open(os.path.join(ROOT, "static", "pizarra.js"), encoding="utf-8").read()
    def grab(n):
        i = src.index("function " + n + "("); j = src.index("{", i); d = 0
        for k in range(j, len(src)):
            d += {"{": 1, "}": -1}.get(src[k], 0)
            if d == 0: return src[i:k + 1]
    js = "\n".join(grab(n) for n in ("sgpLegs", "sgpPlayerLegs", "sgpPlayerRel", "sgpMatrix", "sgpTest", "sgpCalc"))
    js += "\nconst s={tipo:'futbol',sgp:{lh:1.6,la:1.0,rho:-0.05,jugadores:" + json.dumps(MC.sgp_players(FJ)) + "}};const L=sgpLegs(s);const f=t=>L.find(l=>l[2]===t);"
    js += ("const R=[[f('Ana anota'),f('Local más de 1.5')],[f('Ana remata 2+'),f('Más de 2.5 goles')],[f('Ana anota'),f('Visitante sin recibir gol')],[f('Ambos anotan: sí'),f('Más de 2.5 goles')]]"
           ".map(x=>{const r=sgpCalc(s,x);return {pj:r.pj,prod:r.mg.reduce((a,b)=>a*b,1),notas:r.notas||[]};});console.log(JSON.stringify(R));")
    R = json.loads(subprocess.run(["node", "-e", js], capture_output=True, text=True, check=True).stdout)
    assert abs(R[0]["pj"] / R[0]["prod"] - 1.743) < 0.01                           # lift medido, no independencia
    assert abs(R[1]["pj"] - R[1]["prod"]) < 1e-9 and "casi no se relaciona" in R[1]["notas"][0]
    assert R[2]["pj"] == 0                                                           # anotar exige que su equipo anote
    assert R[3]["pj"] > R[3]["prod"] and R[3]["notas"] == []                       # patas de equipo: matriz exacta, sin cambios
