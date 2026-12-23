"""Escáner: chips de deporte y liga (sólo lo que existe en las filas, con nombre y cantidad)."""
import json, os, shutil, subprocess

import pytest

from server import escaner as E
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def test_filtros_from_rows():
    rows = [dict(sport="futbol", league="eng.1"), dict(sport="futbol", league="esp.1"), dict(sport="futbol", league="eng.1"), dict(sport="nba", league="nba")]
    f = E.filtros(rows)
    assert [(d["key"], d["label"], d["n"]) for d in f["deportes"]] == [("futbol", "Fútbol", 3), ("nba", "NBA", 1)]
    assert [(l["key"], l["label"], l["sport"], l["n"]) for l in f["ligas"]][:2] == [("eng.1", "Premier League", "futbol", 2), ("esp.1", "LaLiga", "futbol", 1)]
    assert E.filtros([]) == dict(deportes=[], ligas=[])


def test_js_uses_design_system_chips():
    js = open(os.path.join(ROOT, "static", "escaner.js"), encoding="utf-8").read()
    assert "function escChips" in js and 'class="pill' in js and "aria-pressed" in js and "ESC.f.league=''" in js


@pytest.mark.skipif(not shutil.which("node"), reason="node no disponible")
def test_chip_numbers_match_what_is_listed():
    """El número de cada chip es lo que se lista al tocarlo, con los demás filtros puestos."""
    src = open(os.path.join(ROOT, "static", "escaner.js"), encoding="utf-8").read()
    fns = src[src.index("const ESC="):src.index("function escOpts(")]
    mk = lambda sp, lg, est, n: [dict(sport=sp, league=lg, estado=est, tipo="ml", p=.5, ev=1.0)] * n
    rows = mk("nba", "nba", "operativo", 3) + mk("nba", "nba", "experimental", 2) + mk("futbol", "eng.1", "operativo", 4) + mk("futbol", "esp.1", "experimental", 1)
    js = "const esc=x=>String(x??'');" + fns + f"""
const d={json.dumps(dict(rows=rows, filtros=E.filtros(rows)), ensure_ascii=False)}, num=h=>[...h.matchAll(/escChip\\('(\\w+)','([^']*)'\\)">(?:(?!<.button>).)*?esc-n">(\\d+)</g)].map(m=>[m[1],m[2],+m[3]]);
const out=[]; for(const [sp,es] of [['','operativo'],['futbol','operativo'],['','']]){{ ESC.f.sport=sp; ESC.f.estado=es; ESC.f.league='';
  out.push(num(escChips(d)).map(([k,v,n])=>{{ const g={{...ESC.f,[k]:v}}; if(k==='sport') g.league=''; return [k,v,n,escFilter(d.rows,g).length]; }})); }}
console.log(JSON.stringify(out));"""
    R = json.loads(subprocess.run(["node", "-e", js], capture_output=True, text=True, check=True, encoding="utf-8").stdout)
    assert all(n == real for r in R for _, _, n, real in r)
    assert {(k, v): n for k, v, n, _ in R[1]} == {("sport", ""): 7, ("sport", "nba"): 3, ("sport", "futbol"): 4, ("league", "eng.1"): 4, ("league", "esp.1"): 0}
    assert {(k, v): n for k, v, n, _ in R[2]}[("sport", "")] == 10
