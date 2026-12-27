"""Construye el sitio ESTÁTICO de NRNM para GitHub Pages (pt90u): corre el mismo backend en proceso (sin servidor),
consulta los mismos endpoints que usa la app y guarda cada respuesta como JSON en site/data/. El frontend, al detectar
window.NRNM_STATIC, lee esos archivos en lugar de /api. Datos reales de las mismas fuentes; nada se inventa.

uso: python scripts/build_static.py [carpeta_salida=site] [horas_adelante=48]
La base SQLite (picks, líneas de apertura/cierre, récord, predicciones) se toma de APUESTAS_DB (el workflow la conserva en la rama `estado`)."""
import asyncio, hashlib, json, os, re, shutil, sys, time
from datetime import datetime, timedelta, timezone
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, ROOT); sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, "site"))
HOURS = float(sys.argv[2]) if len(sys.argv) > 2 else 48
import httpx
from server import record as REC
from server import main, data
from server.config import LEAGUES
from server import cache as HTTPCACHE
from site_hash import content_hash

def key_for(path):
    """MISMA regla que staticUrl() en static/app.js: /api/x/y?b=2&a=1 -> data/x/y@a=1_b=2.json"""
    p, _, q = path.partition("?")
    p = p[len("/api/"):] if p.startswith("/api/") else p.lstrip("/")
    if q:
        q = "&".join(sorted(x for x in q.split("&") if x))
        p += "@" + re.sub(r"[^A-Za-z0-9._-]", "_", q)
    return "data/" + p + ".json"

STATS = dict(ok=0, err=0, files=0, errors=[])

async def main_():
    t0 = time.time()
    try:   # cuotas repetidas fuera (la base debe caber en GitHub; ver server/mantenimiento.py)
        from server import mantenimiento
        print("mantenimiento:", mantenimiento.run())
    except Exception as e:
        print("mantenimiento falló:", e)
    try:   # historial de fútbol por jugador (ESPN) para los modelos especializados; incremental, con tope de tiempo
        from server import futbol_datos, futbol_jugadores
        print("fútbol (historial):", futbol_datos.ingest(max_new=400, budget_s=150))
        print("fútbol (calificar modelos de jugador):", futbol_jugadores.grade())
        try:
            from server import experimentos as _EXP
            print("fútbol (calificar fj-bayes-v1):", _EXP.grade_fj_bayes())
        except Exception as e: print("fj-bayes-v1:", type(e).__name__)
    except Exception as e:
        print("fútbol (historial) falló:", e)
    try:   # nflverse una vez al día (estadística semanal + jugada por jugada) para los modelos experimentales de NFL
        from server import nflverse
        print("nflverse:", nflverse.load())
    except Exception as e:
        print("nflverse falló:", e)
    try:   # boxscores de NBA (ESPN) para el impacto de alineación; incremental, con tope de tiempo
        from server import alineacion
        print("alineación NBA (boxscores):", alineacion.ingest())
    except Exception as e:
        print("alineación NBA falló:", type(e).__name__)
    cache_file = os.environ.get("APUESTAS_HTTP_CACHE") or os.path.join(os.path.dirname(os.environ.get("APUESTAS_DB") or ""), "http-cache.json")
    if cache_file and os.path.isfile(cache_file):
        n = HTTPCACHE.load_store(cache_file)
        print(f"http-cache restaurada: {n} entradas de {cache_file}")
    if os.path.isdir(OUT): shutil.rmtree(OUT)
    os.makedirs(OUT)
    shutil.copytree(os.path.join(ROOT, "static"), os.path.join(OUT, "static"))
    tr = httpx.ASGITransport(app=main.app)
    async with httpx.AsyncClient(transport=tr, base_url="http://nrnm", timeout=180) as c:
        sem = asyncio.Semaphore(6)
        async def get(path, save=True, como=None):        # como: guardar con el nombre de otra ruta
            async with sem:
                try: r = await c.get(path)
                except Exception as e:
                    STATS["err"] += 1; STATS["errors"].append(f"{path}: {type(e).__name__}"); return None
            if r.status_code != 200:
                STATS["err"] += 1; STATS["errors"].append(f"{path}: HTTP {r.status_code}"); return None
            STATS["ok"] += 1
            if save:
                fn = os.path.join(OUT, key_for(como or path)); os.makedirs(os.path.dirname(fn), exist_ok=True)
                open(fn, "wb").write(r.content); STATS["files"] += 1
            return r
        # 1) calificar lo pendiente primero (récord al día)
        try: await c.post("/api/grade")
        except Exception: pass
        # 2) índice, manifest
        r = await get("/", save=False)
        html = r.text if r else open(os.path.join(ROOT, "static", "index.html"), encoding="utf-8").read()
        html = html.replace('"/static/', '"static/').replace('"/manifest.webmanifest"', '"manifest.webmanifest"')
        built = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        html = html.replace("<head>", f"<head><script>window.NRNM_STATIC={{built:'{built}',hours:{HOURS:g}}};</script>", 1)
        open(os.path.join(OUT, "index.html"), "w", encoding="utf-8").write(html)
        m = await get("/manifest.webmanifest", save=False)
        if m:
            mf = m.json(); mf["start_url"] = "./"; mf["scope"] = "./"
            for ic in mf.get("icons", []): ic["src"] = ic["src"].lstrip("/")
            json.dump(mf, open(os.path.join(OUT, "manifest.webmanifest"), "w"))
        # 3) listas por liga
        sports = (await get("/api/sports")).json()
        leagues = [l["key"] for s in sports for l in s["leagues"]]
        lists = await asyncio.gather(*[get(f"/api/games?league={l}") for l in leagues])
        await asyncio.gather(*[get(f"/api/league_wx?league={l}") for l in leagues], *[get(f"/api/league_brief?league={l}") for l in leagues])
        # 4) detalle de cada juego relevante (en vivo, próximas HOURS h, terminados de hoy) + props de jugadores
        now = datetime.now(timezone.utc); lim = now + timedelta(hours=HOURS); since = now - timedelta(hours=20)
        jobs = []
        for l, r in zip(leagues, lists):
            if not r: continue
            for g in r.json().get("games", []):
                d = data.parse_dt(g.get("date"))
                if g["state"] == "in" or (d and since <= d <= lim):
                    jobs.append((l, g))
        await asyncio.gather(*[get(f"/api/game/{l}/{g['id']}") for l, g in jobs])
        pjobs = sorted([(l, g) for l, g in jobs if LEAGUES[l]["family"] != "tennis" and g["state"] != "post"
                        and (data.parse_dt(g.get("date")) or now) <= now + timedelta(hours=30)],
                       key=lambda x: data.parse_dt(x[1].get("date")) or now)
        plists = await asyncio.gather(*[get(f"/api/props/{l}/{g['id']}") for l, g in pjobs])
        await asyncio.gather(*[get(f"/api/alineacion/{l}/{g['id']}") for l, g in jobs if l in ("nba", "nfl") and g["state"] == "pre"])
        # 4b) detalle de cada prop (pantalla #/prop/...): antes sólo existía con el servidor local. Primero los props con
        #     valor, luego los juegos que empiezan antes; tope PROP_DET_MAX para no alargar el ciclo (cachés de ESPN ayudan).
        want, seen = [], set()
        def add(l, e, aid, k):
            t = (str(l), str(e), str(aid), str(k))
            if t not in seen: seen.add(t); want.append(t)
        try:
            pv = await get("/api/props_valor", save=False)
            for x in (pv.json().get("picks") or []) if pv else []:
                if x.get("status") == "PENDIENTE": add(x["league"], x["eid"], x["aid"], x["key"])
        except Exception: pass
        for (l, g), r in zip(pjobs, plists):
            if not r: continue
            try:
                for pl in r.json().get("players") or []:
                    for pr in pl.get("props") or []: add(l, g["id"], pl["id"], pr["key"])
            except Exception: continue
        PMAX = int(os.environ.get("PROP_DET_MAX", "700"))
        await asyncio.gather(*[get(f"/api/prop/{l}/{e}/{a}/{k}?hist=10") for l, e, a, k in want[:PMAX]])
        # el resto, sin la línea que tuvo en sus 10 partidos anteriores (es lo caro): antes no se publicaban y su enlace abría una página de error (issue #119)
        async def ligeros(resto, seg):
            t1, n = time.time(), 0
            while n < len(resto) and time.time() - t1 < seg:
                q = resto[n:n + 60]; await asyncio.gather(*[get(f"/api/prop/{l}/{e}/{a}/{k}?hist=0", como=f"/api/prop/{l}/{e}/{a}/{k}?hist=10") for l, e, a, k in q]); n += len(q)
            return f"{n} de {len(resto)} sin historia de líneas ({time.time() - t1:.0f} s)"
        PSEG = float(os.environ.get("PROP_DET_SEG", "120"))
        print(f"detalle de props: {min(len(want), PMAX)} completos y", await ligeros(want[PMAX:], PSEG))
        try:
            from server import ratings as RT
            print("ratings:", {k: f"{v['n']} ({v['fuente']})" for k, v in RT.BUILD_LOG.items()})
        except Exception: pass
        try:
            ret = REC.retire_goalie_changes()
            if ret: print("retirados por cambio de portero:", [r["label"] for r in ret])
        except Exception as e: print("retiro por portero:", type(e).__name__)
        # 5) resúmenes (después de analizar: picks registrados/actualizados en este ciclo)
        await get("/api/estados")      # antes que las listas: un pick invalidado no puede salir como recomendación
        for sc in ("24h", "hoy", "manana", "72h"): await get(f"/api/picks?scope={sc}")
        await get("/api/picks/agreeing")
        await get("/api/nrnm")
        await get("/api/picks/agreeing?include_live=1")
        await get("/api/picks/agreeing?include_live=0")
        await get("/api/home"); await get("/api/record?limit=80")
        # récord por día (pt92u): hoy + cada día con picks (máx. 120 días)
        for dd in [x["date"] for x in REC.days()][:120]: await get(f"/api/record/day?date={dd}")
        await get("/api/record/day")
        await get("/api/chat/status")
        await get("/api/movimientos")
        await get("/api/props_valor")
        await get("/api/mercados")
        await get("/api/retos")
        await get("/api/momios_mx")      # antes que mas_casas: Winpot + Pinnacle por torneo (comparte el tope de OddsPapi)
        await get("/api/mas_casas")
        await get("/api/cuotas_ext")
        # NBA / NHL: fotos propias de props (DraftKings vía ESPN + Pinnacle) y tablero por partido
        await get("/api/nbanhl/snap", save=False)
        nh = [(l, str(g["id"])) for l, g in jobs if l in ("nba", "nhl") and g["state"] != "post"]; ya = len(want); cerca = {(l, str(g["id"])) for l, g in pjobs}
        for (l, e), r in zip(nh, await asyncio.gather(*[get(f"/api/nbanhl/{l}/{e}") for l, e in nh])):
            for x in (r.json().get("props") or []) if r and (l, e) in cerca else []:
                if x.get("aid"): add(l, e, x["aid"], x["key"])
        print("detalle de props del comparador NBA/NHL:", await ligeros(want[ya:], PSEG / 2))
        # centro NBA (laboratorio): si falla, el resto del sitio sale igual
        r = await get("/api/nba")
        if r:
            b = r.json(); await asyncio.gather(*[get(f"/api/nba/juego/{x['eid']}") for x in b.get("partidos") or []], *[get(f"/api/nba/equipo/{x['id']}") for x in b.get("equipos") or []])
            print("NBA:", {k: b.get(k) for k in ("reporte", "registro")}, "partidos", len(b.get("partidos") or []))
        await get("/api/sistemas")
        await get("/api/rachas")
        await get("/api/precios")
        await get("/api/confianza")
        await get("/api/laboratorio")
        await get("/api/metricas")
        await get("/api/escaner")
        await get("/api/sistemas/datos?sport=nfl")
        await get("/api/sistemas/datos?sport=futbol")
        await get("/api/esquinas")
        await get("/api/props_med")
        await get("/api/fuentes")
        await get("/api/autopsia")
        await get("/api/live")
        await get("/api/lineas")
        await get("/api/lineas?hours=36")
        try:   # calificar las versiones experimentales y evaluar TODO automáticamente (revisiones al llegar a 150/300/600/1200)
            from server import experimentos
            print("experimentales calificados:", await experimentos.grade())
        except Exception as e:
            print("experimentales falló:", e)
        await get("/api/evaluacion")
        await get("/api/proveedores")       # al final: resume las consultas reales de toda la corrida
    try:
        from server import alertas as ALR
        print(f"alertas enviadas: {ALR.send()}")
    except Exception as e:
        print(f"alertas: {type(e).__name__}")
    digest = content_hash(OUT)
    http = {k: HTTPCACHE.STATS[k] for k in ("hits", "misses", "errors", "curl", "stale_budget") if k in HTTPCACHE.STATS}
    http["by_host"] = HTTPCACHE.STATS.get("by_host") or {}
    meta = dict(built=built, seconds=round(time.time() - t0, 1), games=len(jobs), ok=STATS["ok"], err=STATS["err"],
                errors=STATS["errors"][:40], hash=digest, http=http)
    prev = (os.environ.get("PREV_SITE_HASH") or "").strip()
    meta["changed"] = (not prev) or prev != digest
    meta["props"] = [f"{l}/{g['id']}" for (l, g), r in zip(pjobs, plists) if r is not None]      # el asistente sólo pide los que existen
    json.dump(meta, open(os.path.join(OUT, "data", "build.json"), "w"), indent=1)
    open(os.path.join(OUT, ".content-hash"), "w").write(digest + "\n")
    open(os.path.join(OUT, ".nojekyll"), "w").close()
    if cache_file:
        n = HTTPCACHE.dump_store(cache_file)
        print(f"http-cache guardada: {n} entradas en {cache_file}")
    print(json.dumps(meta, indent=1))

if __name__ == "__main__":
    asyncio.run(main_())
