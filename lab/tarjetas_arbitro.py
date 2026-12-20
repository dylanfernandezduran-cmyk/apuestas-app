"""Experimento 2: ¿saber quién arbitra mejora la predicción de tarjetas en fútbol?

Datos: football-data.co.uk (5 ligas, 21-22 → hoy): tarjetas amarillas/rojas por equipo y árbitro.
Puntos de tarjeta = amarilla 1, roja 2 (como en el módulo de córners y tarjetas).
Protocolo (decidido antes de ver resultados):
- Walk-forward: cada partido se predice SÓLO con partidos anteriores.
- M0: promedio de la liga.  M1: equipos (lo que cada uno recibe y provoca, encogido a la liga con k=6).
- M2: M1 × factor del árbitro (su promedio / el de la liga, encogido con k=8, sólo partidos previos, todas las temporadas).
- Se evalúa en temporadas de prueba (24-25 →) con log-verosimilitud Poisson y error absoluto.
- Criterio de aceptación: M2 mejora la log-verosimilitud de M1 en ≥ 0.5% y el intervalo bootstrap 95% de la mejora no cruza 0.
Uso: python lab/tarjetas_arbitro.py /ruta/a/csvs  (archivos E0_2425.csv, etc.)
"""
import csv, glob, json, math, os, random, sys
from datetime import datetime

LEAGUES = {"E0": "eng.1", "SP1": "esp.1", "I1": "ita.1", "D1": "ger.1", "F1": "fra.1"}
TEST_FROM = "2425"
K_TEAM, K_REF = 6, 8


def load(folder):
    rows = []
    for f in glob.glob(os.path.join(folder, "*.csv")):
        code, season = os.path.basename(f)[:-4].split("_")
        if code not in LEAGUES: continue
        for r in csv.DictReader(open(f, encoding="latin-1")):
            try:
                d = r["Date"]; dt = datetime.strptime(d, "%d/%m/%Y" if len(d) > 8 else "%d/%m/%y")
                hc = int(r["HY"]) + 2 * int(r["HR"]); ac = int(r["AY"]) + 2 * int(r["AR"])
            except Exception:
                continue
            rows.append(dict(lg=code, season=season, date=dt, home=r["HomeTeam"], away=r["AwayTeam"], ref=(r.get("Referee") or "").strip(),
                             hc=hc, ac=ac))
    rows.sort(key=lambda x: (x["date"], x["lg"]))
    return rows


def pois_ll(y, lam):
    lam = max(lam, 0.05)
    return y * math.log(lam) - lam - math.lgamma(y + 1)


def run(rows):
    lg_sum, lg_n = {}, {}
    team = {}          # (lg, season, team) -> [recibe, provoca, n]
    ref = {}           # (lg, ref) -> [suma total, n]
    out = []
    for g in rows:
        L = (g["lg"], g["season"])
        mu_lg = lg_sum.get(L, 0) / lg_n[L] if lg_n.get(L, 0) >= 20 else None
        if mu_lg is None:
            prev = [lg_sum[k] / lg_n[k] for k in lg_sum if k[0] == g["lg"] and lg_n[k] >= 100]
            mu_lg = prev[-1] if prev else None
        if mu_lg is not None:
            half = mu_lg / 2
            def rate(t, i):
                s = team.get((g["lg"], g["season"], t))
                n = s[2] if s else 0
                v = s[i] if s else 0
                return (v + K_TEAM * half) / (n + K_TEAM)
            # tarjetas del local = lo que recibe el local y lo que provoca el visitante (promediado)
            lh = (rate(g["home"], 0) + rate(g["away"], 1)) / 2
            la = (rate(g["away"], 0) + rate(g["home"], 1)) / 2
            m1 = lh + la
            r = ref.get((g["lg"], g["ref"]))
            f = ((r[0] + K_REF * mu_lg) / (r[1] + K_REF)) / mu_lg if r and g["ref"] else 1.0
            m2 = m1 * f
            y = g["hc"] + g["ac"]
            out.append(dict(season=g["season"], y=y, m0=mu_lg, m1=m1, m2=m2, ref_n=r[1] if r else 0))
        # actualizar con el resultado (después de predecir)
        lg_sum[L] = lg_sum.get(L, 0) + g["hc"] + g["ac"]; lg_n[L] = lg_n.get(L, 0) + 1
        for t, rec, prov in ((g["home"], g["hc"], g["ac"]), (g["away"], g["ac"], g["hc"])):
            s = team.setdefault((g["lg"], g["season"], t), [0, 0, 0]); s[0] += rec; s[1] += prov; s[2] += 1
        if g["ref"]:
            s = ref.setdefault((g["lg"], g["ref"]), [0, 0]); s[0] += g["hc"] + g["ac"]; s[1] += 1
    return out


def summary(preds):
    test = [p for p in preds if p["season"] >= TEST_FROM]
    res = {}
    for m in ("m0", "m1", "m2"):
        res[m] = dict(ll=round(sum(pois_ll(p["y"], p[m]) for p in test) / len(test), 5),
                      mae=round(sum(abs(p["y"] - p[m]) for p in test) / len(test), 4))
    diffs = [pois_ll(p["y"], p["m2"]) - pois_ll(p["y"], p["m1"]) for p in test]
    random.seed(7); bs = []
    for _ in range(1000):
        s = [diffs[random.randrange(len(diffs))] for _ in diffs]; bs.append(sum(s) / len(s))
    bs.sort()
    gain = sum(diffs) / len(diffs)
    rel = 100 * gain / abs(res["m1"]["ll"])
    ok = rel >= 0.5 and bs[25] > 0
    return dict(n_test=len(test), models=res, gain_ll=round(gain, 5), gain_pct=round(rel, 2), ci95=[round(bs[25], 5), round(bs[975], 5)],
                accepted=ok)


if __name__ == "__main__":
    folder = sys.argv[1] if len(sys.argv) > 1 else "/tmp/fd"
    s = summary(run(load(folder)))
    print(json.dumps(s, indent=1))
    os.makedirs(os.path.join(os.path.dirname(__file__), "resultados"), exist_ok=True)
    json.dump(s, open(os.path.join(os.path.dirname(__file__), "resultados", "tarjetas_arbitro.json"), "w"), indent=1)
