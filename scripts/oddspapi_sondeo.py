"""Sondeo de OddsPapi (manual, workflow_dispatch): guarda respuestas reales SIN la llave para diseñar el lector.
Gasta como máximo ~10 consultas del plan gratis. Uso: ODDSPAPI_KEY=... python scripts/oddspapi_sondeo.py salida/"""
import json, os, sys, time
import httpx

BASE = "https://api.oddspapi.io/v4"
KEY = (os.environ.get("ODDSPAPI_KEY") or "").strip()
OUT = sys.argv[1] if len(sys.argv) > 1 else "sondeo"
os.makedirs(OUT, exist_ok=True)
log = []


def get(name, path, **params):
    t = time.time()
    try:
        r = httpx.get(BASE + path, params=dict(params, apiKey=KEY), timeout=30)
        body = r.text
        log.append(dict(name=name, path=path, params=params, status=r.status_code, ms=round((time.time() - t) * 1000), bytes=len(body)))
        open(os.path.join(OUT, name + ".json"), "w").write(body.replace(KEY, "***") if KEY else body)
        time.sleep(1.2)
        return r.json() if r.status_code == 200 else None
    except Exception as e:
        log.append(dict(name=name, path=path, error=type(e).__name__)); time.sleep(1.2); return None


if not KEY:
    print("sin ODDSPAPI_KEY"); sys.exit(0)
get("sports", "/sports")
get("bookmakers", "/bookmakers")
get("markets", "/markets")
tids = {}
for sid in (11, 14, 15, 13):
    tl = get(f"tournaments_{sid}", "/tournaments", sportId=sid) or []
    want = {11: "NBA", 14: "NFL", 15: "NHL", 13: "MLB"}[sid]
    for t in tl:
        if (t.get("tournamentName") or "").strip().upper() == want:
            tids[sid] = t.get("tournamentId")
get("participants_11", "/participants", sportId=11)
ids = ",".join(str(v) for v in [tids.get(11), tids.get(14), tids.get(15)] if v)
if ids:
    get("obt_winpot", "/odds-by-tournaments", tournamentIds=ids, bookmaker="winpot.mx", verbosity=3)
    get("obt_caliente", "/odds-by-tournaments", tournamentIds=ids, bookmaker="caliente", verbosity=3)
json.dump(dict(tournament_ids=tids, calls=log), open(os.path.join(OUT, "_resumen.json"), "w"), indent=1)
print(json.dumps(dict(tournament_ids=tids, calls=log), indent=1))
