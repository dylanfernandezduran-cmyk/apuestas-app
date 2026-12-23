"""Diseño negro + liquid glass e iconos de línea (dic-2026)."""
import glob
import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def leer(p):
    with open(os.path.join(ROOT, p), encoding="utf-8") as f:
        return f.read()


def mapa():
    js = leer("static/iconos.js")
    cuerpo = js[js.index("const EMO={"):js.index("const RE=")]
    iconos = set(re.findall(r"^\s{2}([a-z]+):", js, re.M)) | set(re.findall(r"[,'}]\s*([a-z]+):'?<", js)) | {
        m for m in re.findall(r"\b([a-z]+):(?:C|dot|CLOUD)", js)}
    return dict(re.findall(r"'([^'a-z]+)':(?:\['([a-z]+)'|null)", cuerpo)), iconos


def test_cada_emoji_de_la_app_tiene_icono():
    """Si alguien escribe un emoji nuevo sin icono, aquí se ve (no en la pantalla del usuario)."""
    emo, _ = mapa()
    # pictogramas: bloque emoji + símbolos con presentación de emoji; las flechas y signos tipográficos (→ ≥ ✓ ▲) no cuentan
    pat = re.compile("[\U0001F300-\U0001FAFF\u2600-\u2604\u26a0-\u26ff\u2705\u2728\u274c\u2753\u2744\u2795-\u2797\u23f0-\u23f3\u2b50\u2b55\u2694-\u2697]")
    tono = {chr(c) for c in range(0x1F3FB, 0x1F400)}
    falta = {}
    for f in glob.glob(os.path.join(ROOT, "static", "*.js")) + glob.glob(os.path.join(ROOT, "server", "*.py")):
        with open(f, encoding="utf-8") as h:
            for ch in set(pat.findall(h.read())) - tono - set(emo):
                falta.setdefault(ch, []).append(os.path.basename(f))
    assert not falta, falta


def test_cada_entrada_apunta_a_un_icono_que_existe():
    emo, iconos = mapa()
    assert len(emo) > 90
    assert not {k: v for k, v in emo.items() if v and v not in iconos}


def test_iconos_de_un_solo_color_y_trazo_fino():
    js = leer("static/iconos.js")
    dibujos = js[js.index("const P={"):js.index("P.frame=")]
    assert not re.search(r"#[0-9a-fA-F]{3,6}\b|rgb\(", dibujos)
    assert 'stroke="currentColor" stroke-width="1.5"' in js


def test_iconos_carga_antes_que_ui_y_esta_en_el_cache():
    html, sw = leer("static/index.html"), leer("static/sw.js")
    assert html.index("/static/iconos.js") < html.index("/static/ui.js")
    v = re.search(r"iconos\.js\?v=\d+", html).group(0)
    assert v in sw


def test_negro_por_omision_en_los_dos_lugares():
    html, ui = leer("static/index.html"), leer("static/ui.js")
    assert 'localStorage.getItem("nrnm_theme_v2")||"dark"' in html
    assert "KEY='nrnm_theme_v2'" in ui and "localStorage.getItem(KEY)||'dark'" in ui
    assert 'name="theme-color" content="#000000"' in html


def test_barra_de_vidrio_con_respaldo():
    css, ui = leer("static/ds.css"), leer("static/ui.js")
    s = css[css.index("16. NEGRO + LIQUID GLASS"):]
    assert "-webkit-backdrop-filter:blur" in s            # iPhone
    assert "html.lg-lens .ds-nav" in s and "lg-lens" in ui  # refracción sólo donde el navegador la soporta
    assert "prefers-reduced-transparency" in ui
    assert 'html[data-theme="dark"] body.pzui::before{background:#000}' in s


def test_dona_no_pisa_el_color_de_dia_perdido():
    css = leer("static/style.css")
    assert not re.search(r"(^|})\.dn\{display", css, re.M)
