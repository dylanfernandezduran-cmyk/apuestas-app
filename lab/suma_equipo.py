"""Laboratorio NRNM · Experimento 24 · ¿La suma de jugadores (app) predice los remates del EQUIPO mejor que lo simple?

La app suma las proyecciones de los jugadores para dar remates y remates a puerta por equipo (marcado como no validado).
Aquí se compara, en 500 equipo-partido al azar de la temporada de prueba (desde 2026-07-01), contra la media exponencial de
remates del propio equipo (vida media 8, sólo partidos anteriores). Métrica: error absoluto y log-verosimilitud binomial
negativa (r = 8). Datos: historial de ESPN (fut_jp) en una base de prueba (APUESTAS_DB). IC 95 % bootstrap.
"""
import json, math, os, random, sqlite3, sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from server import futbol_jugadores as FJ  # noqa: E402

OUT = os.path.join(os.path.dirname(__file__), "resultados", "suma_equipo.json")


def nbll(y, mu, r=8.0):
    q = r / (r + mu); return math.lgamma(y + r) - math.lgamma(r) - math.lgamma(y + 1) + r * math.log(q) + y * math.log(1 - q)


def main():
    c = sqlite3.connect(os.environ["APUESTAS_DB"])
    tm = c.execute("SELECT eid, start_ts, team_id, opp_id, SUM(shots), SUM(sot), MAX(side) FROM fut_jp WHERE date>='2026-07-01' GROUP BY eid, team_id").fetchall()
    random.seed(4); S = random.sample(tm, min(500, len(tm)))
    res = {"shots": [], "sot": []}
    for eid, st, tid, oid, sh, so, side in S:
        prev = c.execute("SELECT SUM(shots), SUM(sot) FROM fut_jp WHERE team_id=? AND start_ts<? GROUP BY eid ORDER BY MAX(start_ts)", (tid, st)).fetchall()
        if len(prev) < 5: continue
        m = FJ.match("x", eid, tid if side == "home" else oid, oid if side == "home" else tid, st)
        e = m["equipos"]["home" if side == "home" else "away"]
        if not e["jugadores"]: continue
        for k, y, idx in (("shots", sh, 0), ("sot", so, 1)):
            base = FJ.ewm([p[idx] or 0 for p in prev], 8)
            mu = sum(p["stats"].get(k, {}).get("mu", 0) * min(1.0, p["minutos_proyectados"] / 90) for p in e["jugadores"])   # la suma que usaba la app
            if not mu: continue
            res[k].append((y, mu, base))
    out = {}
    for k, v in res.items():
        d = [nbll(y, mu) - nbll(y, b) for y, mu, b in v]          # > 0: la suma es mejor (log-verosimilitud mayor)
        bs = sorted(sum(random.choice(d) for _ in d) / len(d) for _ in range(1000))
        out[k] = dict(n=len(v), mae_suma=round(sum(abs(y - mu) for y, mu, _ in v) / len(v), 3), mae_equipo=round(sum(abs(y - b) for y, _, b in v) / len(v), 3),
                      mejora_logverosimilitud=round(sum(d) / len(d), 4), ic95=[round(bs[25], 4), round(bs[975], 4)],
                      pred_media_suma=round(sum(mu for _, mu, _ in v) / len(v), 2), pred_media_equipo=round(sum(b for _, _, b in v) / len(v), 2),
                      real_media=round(sum(y for y, _, _ in v) / len(v), 2))
        out[k]["veredicto"] = "la suma es mejor" if out[k]["ic95"][0] > 0 else "la suma es peor" if out[k]["ic95"][1] < 0 else "sin diferencia demostrada"
    json.dump(out, open(OUT, "w"), ensure_ascii=False, indent=1); print(json.dumps(out, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
