"""Revisión de la app PUBLICADA con un navegador de verdad (Vigía, una vez al día; también a mano):
    python tests/e2e_produccion.py [url]
Las pruebas unitarias no abren producción: esto recorre todas las pantallas en iPhone (WebKit, tema oscuro) y escritorio (Chromium, claro), un
partido por liga, un prop y el asistente, y comprueba que ningún pick publicado ignore el estado del contrato central. Sale con 1 si algo falla.
WebKit de Playwright es el motor de Safari, no un iPhone físico."""
import asyncio, json, re, sys, time, urllib.request

from playwright.async_api import async_playwright

URL = (sys.argv[1] if len(sys.argv) > 1 else "https://dylanfernandezduran-cmyk.github.io/apuestas-app/").rstrip("/") + "/"
RUTAS = ["", "picks", "picks/manana", "picks/clasica", "partidos", "partidos/nba", "partidos/nfl", "partidos/nhl", "partidos/futbol", "partidos/tenis", "escaner", "mas", "retos", "alertas", "avisos",
         "cuenta", "laboratorio", "precios", "confianza", "sistemas", "fuentes", "errores", "movimientos", "rendimiento", "record", "record/total", "record/metricas", "record/cal", "info", "ia"]
NORMAL = re.compile(r"/data/(game|props|alineacion)/")      # partido a más de 48 h: la app enseña a propósito una vista previa (lo juzga lo que se ve, no el 404)
PERFILES = (("webkit", "iPhone 15", "dark"), ("chromium", "Desktop Chrome", "light"))
MIRA = r"""(()=>{ const vw=document.documentElement.clientWidth, t=document.body.innerText||'', A=document.getElementById('app');
 return {ancho:document.documentElement.scrollWidth>vw+1, basura:(t.match(/[^\n]{0,30}(\bundefined\b|\bNaN\b|\[object |Infinity)[^\n]{0,30}/g)||[]).slice(0,3), vacia:(A.innerText||'').length<40&&!(document.querySelector('#nia:not([hidden])')),
  error:/Algo falló|Error al cargar|Sin datos publicados para esto/.test(A.innerText), enlaces:[...document.querySelectorAll('#app a[href^="#/"]')].map(a=>a.getAttribute('href'))}; })()"""


def datos(f):
    with urllib.request.urlopen(f"{URL}data/{f}?_={int(time.time())}", timeout=30) as r: return json.load(r)


def contrato():
    """Ningún pick publicado sin APROBADO vigente; nada personal en la página; publicación reciente."""
    m = []
    est = {(x["league"], str(x["eid"]), x["label"]): x["estado"] for x in datos("estados.json")["picks"] if x.get("src") == "pick"}
    for sc in ("24h", "hoy", "manana", "72h"):
        for x in datos(f"picks@scope_{sc}.json").get("items") or []:
            k = (x["game"]["league"], str(x["game"]["id"]), (x.get("lean") or {}).get("label"))
            if x.get("published") and est.get(k, "APROBADO") != "APROBADO": m.append(f"picks {sc}: {k} publicado y el contrato dice {est[k]}")
    for p in datos("mercados.json").get("picks") or []:
        if p.get("estado") not in ("APROBADO", "ESPERAR", "PASS", "INVALIDADO"): m.append(f"mercado extra {p['id']} sin estado")
    h = urllib.request.urlopen(URL, timeout=30).read().decode("utf-8")
    if re.search(r"DESKTOP-[A-Z0-9]{7}|192\.168\.\d+\.\d+", h): m.append("la página lleva datos de la red local")
    b = datos("build.json")["built"]; edad = (time.time() - __import__("calendar").timegm(time.strptime(b, "%Y-%m-%dT%H:%M:%SZ"))) / 60
    if edad > 60: m.append(f"publicación de hace {edad:.0f} min")
    return m


async def perfil(p, motor, equipo, tema):
    malos = {}; b = await getattr(p, motor).launch()
    ctx = await b.new_context(**p.devices[equipo], color_scheme=tema, locale="es-MX", timezone_id="America/Mexico_City"); sem = asyncio.Semaphore(4); links = set()
    await ctx.add_init_script("sessionStorage.setItem('splash_seen','1')")

    async def ver(r):
        for intento in (1, 2):      # una red lenta no es un fallo: sólo cuenta lo que pasa dos veces
            f = []; pg = await ctx.new_page()
            pg.on("pageerror", lambda e: f.append("JS " + str(e)[:160])); pg.on("response", lambda x: f.append(f"{x.status} {x.url[len(URL):]}") if x.status >= 400 and x.url.startswith(URL) and not NORMAL.search(x.url) else None)
            try:
                await pg.goto(URL + "#/" + r, wait_until="load", timeout=30000)
                try: await pg.wait_for_function("document.getElementById('app').innerText.length>40&&!document.querySelector('#app .skel,#app .loading')", timeout=12000)
                except Exception: pass
                await pg.wait_for_timeout(500); o = await pg.evaluate(MIRA); links.update(o["enlaces"])
                f += [k for k in ("ancho", "vacia", "error") if o[k]] + [f"texto «{x}»" for x in o["basura"]]
            except Exception as e: f.append(type(e).__name__)
            await pg.close()
            if not f: return
        malos[r or "inicio"] = f[:5]

    async def limitada(r):
        async with sem: await ver(r)
    await asyncio.gather(*[limitada(r) for r in RUTAS])
    una = {}
    for h in sorted(links):
        m = re.match(r"#/juego/([^/]+)/[^/?]+$", h)
        if m: una.setdefault(m[1], h[2:])
    await asyncio.gather(*[limitada(r) for r in una.values()]); prop = next((h[2:] for h in sorted(links) if h.startswith("#/prop/")), None)
    if prop: await ver(prop)
    # el asistente contesta, y la página no se recarga sola con la pregunta puesta (fallo del 24-dic-2026)
    pg = await ctx.new_page(); cargas = []; pg.on("load", lambda _: cargas.append(1))
    try:
        await pg.goto(URL + "#/ia", wait_until="load", timeout=30000); await pg.wait_for_selector("#nia-q", timeout=15000)
        await pg.fill("#nia-q", "¿Cómo va nuestro récord?"); await pg.keyboard.press("Enter")
        await pg.wait_for_function("document.querySelector('#nia .nia-msgs').innerText.includes('ROI')", timeout=25000); await pg.wait_for_timeout(9000)
        if len(cargas) > 1: malos["asistente"] = [f"la página se recargó {len(cargas) - 1} vez"]
        elif not await pg.evaluate("document.querySelector('#nia .nia-msgs').innerText.includes('ROI')"): malos["asistente"] = ["la respuesta desapareció"]
    except Exception as e: malos["asistente"] = [type(e).__name__ + ": " + str(e)[:140]]
    await b.close(); n = len(RUTAS) + len(una) + bool(prop) + 1
    print(f"{equipo} ({tema}): {n - len(malos)} de {n} bien", malos or ""); return [f"{equipo} · {k}: {'; '.join(v)}" for k, v in malos.items()]


async def main():
    async with async_playwright() as p: R = await asyncio.gather(*[perfil(p, *x) for x in PERFILES])
    m = [x for r in R for x in r] + contrato()
    print("contrato y publicación: " + ("; ".join(m[-5:]) if m else "bien"))
    if m: open("/tmp/e2e.txt" if sys.platform != "win32" else "e2e.txt", "w", encoding="utf-8").write("\n".join(m)[:3000]); sys.exit(1)


if __name__ == "__main__": asyncio.run(main())
