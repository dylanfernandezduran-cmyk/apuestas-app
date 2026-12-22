"""Migración única al sistema de diseño (static/ds.css): cambia los colores fijos de style.css y de los estilos en línea del JS
por variables (tokens) según la PROPIEDAD donde aparecen (texto, fondo o borde), para que el modo claro y el oscuro funcionen.
Idempotente: correrlo dos veces no cambia nada más. Uso: python scripts/ds_migrar.py"""
import os, re, sys

ROOT = os.path.join(os.path.dirname(__file__), "..", "static")
LIGHT_TX = {"fff", "ffffff", "e8e8e8", "f2f2f2", "e6ebf2", "f5f5f7", "eaf3fa"}
GREY = {"7d8591", "9aa3b0", "6b7280", "8b93a0", "8c8c8c", "8a8a8a", "a3adbb", "cbbdc5", "c9ced6", "cfd6e0", "8e8e93", "7d8ba1", "4b5563", "999", "aaa", "888", "777", "666"}
DARK = {"000", "000000", "0d0d0d", "111", "111111", "141414", "1a1a1a", "1e1e1e", "1f1f1f", "0a0a0a", "121212", "161616", "181818", "0b0b0b"}
DARK2 = {"2a2a2a", "333", "333333", "3a3036", "222", "262626", "2c2c2e", "3a3a3c", "444"}
SEM = {"d4ff3a": "accent", "5cf08a": "green", "30d158": "green", "22c55e": "green", "34c759": "green",
       "ff7a72": "red", "ff453a": "red", "e5484d": "red", "ff8a3d": "red", "ff6482": "pink",
       "f5b942": "orange", "ffd60a": "yellow", "ffe14d": "yellow", "ff9f0a": "orange",
       "5ac8fa": "blue", "7fd1ff": "blue", "0a84ff": "blue", "bf5af2": "purple", "e0b3ff": "purple"}


def kind(prop):
    p = prop.strip().lower()
    if p in ("color", "fill", "stroke", "caret-color", "-webkit-text-fill-color", "text-decoration-color", "stop-color"): return "tx"
    if p.startswith("background"): return "bg"
    if p.startswith("border") or p.startswith("outline") or "shadow" in p: return "bd"
    return None


def _hue(h):
    """Respaldo para colores no listados: grises -> etiquetas por luminancia; colores -> color funcional por tono."""
    import colorsys
    if len(h) == 3: h = "".join(c * 2 for c in h)
    r, g, b = (int(h[i:i + 2], 16) / 255 for i in (0, 2, 4))
    hh, l, sat = colorsys.rgb_to_hls(r, g, b)
    return hh * 360, l, sat


def tok_fallback(h, k):
    hue, l, sat = _hue(h)
    if sat < 0.18 or l > 0.93 or l < 0.08:
        if k == "tx": return "var(--label)" if l > 0.85 else ("var(--label-2)" if l > 0.45 else "var(--label-3)") if l > 0.25 else None
        if k == "bg": return "var(--surface-2)" if l < 0.35 else None
        if k == "bd": return "var(--sep)"
        return None
    if hue < 20 or hue >= 330: return "var(--red)"
    if hue < 50: return "var(--orange)"
    if hue < 70: return "var(--yellow)"
    if hue < 170: return "var(--green)"
    if hue < 260: return "var(--blue)"
    return "var(--purple)"


def tok(h, k):
    t = _tok(h, k)
    return t if t else tok_fallback(h, k)


def _tok(h, k):
    h = h.lower()
    if h in SEM: return f"var(--{SEM[h]})"
    if k == "tx":
        if h in LIGHT_TX: return "var(--label)"
        if h in GREY: return "var(--label-2)"
        if h in DARK or h in DARK2: return "var(--accent-contrast)"
    if k == "bg":
        if h in ("000", "000000"): return "var(--bg)"
        if h in DARK: return "var(--surface)"
        if h in DARK2: return "var(--surface-2)"
        if h in LIGHT_TX: return "var(--accent)"
        if h in GREY: return "var(--fill-strong)"
    if k == "bd":
        if h in DARK or h in DARK2: return "var(--sep)"
        if h in GREY: return "var(--sep-strong)"
        if h in LIGHT_TX: return "var(--label-3)"
    return None


HEX = re.compile(r"#([0-9a-fA-F]{6}|[0-9a-fA-F]{3})\b")
DECL = re.compile(r"(?<![\w-])((?:-webkit-)?[a-z-]+)\s*:\s*([^;{}\"'`]*)")


def fix_value(prop, val):
    k = kind(prop)
    if not k: return val
    v = HEX.sub(lambda m: tok(m.group(1), k) or m.group(0), val)
    v = re.sub(r"rgba\(\s*255\s*,\s*255\s*,\s*255\s*,", "rgba(var(--fg-rgb),", v)
    v = re.sub(r"rgba\(\s*212\s*,\s*255\s*,\s*58\s*,", "rgba(var(--accent-rgb),", v)
    if k == "bg": v = re.sub(r"rgba\(\s*0\s*,\s*0\s*,\s*0\s*,", "rgba(var(--bg-rgb),", v)
    return v


def migrate_css(text):
    return DECL.sub(lambda m: f"{m.group(1)}:{fix_value(m.group(1), m.group(2))}", text)


def migrate_js(text):
    # sólo dentro de style="..." y de bloques de CSS en cadenas: patrón «propiedad:valor» con color fijo
    out = DECL.sub(lambda m: f"{m.group(1)}:{fix_value(m.group(1), m.group(2))}" if kind(m.group(1)) and ("#" in m.group(2) or "rgba(" in m.group(2)) else m.group(0), text)
    # atributos SVG con el acento neón -> azul de información (no hay var() en atributos de presentación)
    return re.sub(r'(fill|stroke|stop-color)="#D4FF3A"', r'\1="#0A84FF"', out, flags=re.I)


if __name__ == "__main__":
    n = 0
    for f in sorted(os.listdir(ROOT)):
        p = os.path.join(ROOT, f)
        if f == "style.css": new = migrate_css(open(p, encoding="utf-8").read())
        elif f.endswith(".js") and f not in ("sw.js",): new = migrate_js(open(p, encoding="utf-8").read())
        else: continue
        old = open(p, encoding="utf-8").read()
        if new != old:
            open(p, "w", encoding="utf-8").write(new); n += 1; print("migrado", f)
    print(n, "archivos")
