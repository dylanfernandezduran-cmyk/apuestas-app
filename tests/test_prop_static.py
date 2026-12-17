import os, re
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

def test_detalle_de_prop_se_publica_en_github():
    js = open(os.path.join(ROOT, "static", "app.js"), encoding="utf-8").read()
    nostatic = re.search(r"const NOSTATIC = \[(.*?)\];", js).group(1)
    assert "prop" not in nostatic                      # ya no dice «Esto necesita el servidor»
    b = open(os.path.join(ROOT, "scripts", "build_static.py"), encoding="utf-8").read()
    assert '/api/prop/{l}/{e}/{a}/{k}?hist=10' in b    # misma URL que pide props.js (PDET.n = 10)
    p = open(os.path.join(ROOT, "static", "props.js"), encoding="utf-8").read()
    assert "PDET = {n:10" in p and "?hist=${PDET.n}" in p
