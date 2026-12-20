"""Experimento 3: props de NFL por ETAPAS contra el modelo de promedio del jugador.

Datos: nflverse stats_player_week (2023 → 2026), temporada regular y playoffs.
Protocolo (fijo antes de ver resultados):
- Cada jugador-semana se predice SÓLO con semanas anteriores de la misma temporada (mín. 3 juegos previos).
- M1 (lo que hace hoy la app): promedio de sus últimos 8 juegos, encogido al promedio de su posición (k=3).
- M2 (etapas): volumen del equipo × participación del jugador × eficiencia.
    recepción: pases del equipo por juego × % de targets del jugador → targets; × % de atrapadas → recepciones; × yardas por recepción → yardas.
    tierra:    acarreos del equipo por juego × % de acarreos del jugador → acarreos; × yardas por acarreo → yardas.
  Cada tasa se encoge al promedio de su posición (targets/acarreos k=3, % atrapadas k=20 targets, yardas por recepción k=10, por acarreo k=30).
- Evaluación en 2025 y 2026 (prueba). Métrica: error absoluto medio (MAE). Aceptación: M2 baja el MAE ≥ 3 % y el IC 95 % bootstrap
  de la mejora no cruza 0.
- Sin líneas históricas de props gratis: esto mide precisión del modelo, NO valor contra el mercado (eso lo mide pm_preds en vivo).
Uso: python lab/nfl_props_etapas.py /ruta/con/stats_2023.csv...
"""
import csv, glob, json, os, random, sys
from collections import defaultdict

TEST = {2025, 2026}
STATS = {"receptions": ("WR", "TE", "RB"), "receiving_yards": ("WR", "TE", "RB"), "rushing_yards": ("RB", "QB")}


def f(x):
    try: return float(x)
    except Exception: return 0.0


def load(folder):
    rows = []
    for fn in sorted(glob.glob(os.path.join(folder, "stats_*.csv"))):
        for r in csv.DictReader(open(fn, encoding="utf-8")):
            if r.get("season_type") not in ("REG", "POST"): continue
            rows.append(dict(pid=r["player_id"], pos=r.get("position") or "", season=int(r["season"]), week=int(r["week"]), team=r.get("team"),
                             att=f(r.get("attempts")), tgt=f(r.get("targets")), rec=f(r.get("receptions")), recy=f(r.get("receiving_yards")),
                             car=f(r.get("carries")), rushy=f(r.get("rushing_yards"))))
    rows.sort(key=lambda x: (x["season"], x["week"]))
    return rows


def shrink(s, n, prior, k):
    return (s + k * prior) / (n + k)


def run(rows):
    # volumen del equipo por semana (sumando jugadores)
    team_wk = defaultdict(lambda: dict(att=0.0, tgt=0.0, car=0.0))
    for r in rows:
        t = team_wk[(r["season"], r["week"], r["team"])]
        t["att"] += r["att"]; t["tgt"] += r["tgt"]; t["car"] += r["car"]
    hist = defaultdict(list)            # (season, pid) -> filas previas
    thist = defaultdict(list)           # (season, team) -> volúmenes previos
    pos_acc = defaultdict(lambda: defaultdict(float))   # posición -> sumas (para priors, sólo pasado)
    preds = []
    by_week = defaultdict(list)
    for r in rows: by_week[(r["season"], r["week"])].append(r)
    for key in sorted(by_week):
        wk = by_week[key]
        for r in wk:
            h = hist[(r["season"], r["pid"])]
            th = thist[(r["season"], r["team"])]
            P = pos_acc[r["pos"]]
            if len(h) >= 3 and len(th) >= 3 and P["n"] >= 50:
                last = h[-8:]
                for st, poss in STATS.items():
                    if r["pos"] not in poss: continue
                    col = {"receptions": "rec", "receiving_yards": "recy", "rushing_yards": "rushy"}[st]
                    pm = P[col] / P["n"]
                    m1 = shrink(sum(x[col] for x in last), len(last), pm, 3)
                    team_tgt = sum(x["tgt"] for x in th[-8:]) / len(th[-8:]); team_car = sum(x["car"] for x in th[-8:]) / len(th[-8:])
                    sh_t = shrink(sum(x["tgt"] for x in last), sum(x["team_tgt"] for x in last), P["tgt"] / max(1, P["team_tgt"]), 3 * team_tgt)
                    sh_c = shrink(sum(x["car"] for x in last), sum(x["team_car"] for x in last), P["car"] / max(1, P["team_car"]), 3 * team_car)
                    tg = sum(x["tgt"] for x in h); rc = sum(x["rec"] for x in h); ry = sum(x["recy"] for x in h)
                    cr = shrink(rc, tg, P["rec"] / max(1, P["tgt"]), 20)
                    ypr = shrink(ry, rc, P["recy"] / max(1, P["rec"]), 10)
                    ca = sum(x["car"] for x in h); ru = sum(x["rushy"] for x in h)
                    ypc = shrink(ru, ca, P["rushy"] / max(1, P["car"]), 30)
                    if st == "receptions": m2 = team_tgt * sh_t * cr
                    elif st == "receiving_yards": m2 = team_tgt * sh_t * cr * ypr
                    else: m2 = team_car * sh_c * ypc
                    preds.append(dict(season=r["season"], stat=st, y=r[col], m1=m1, m2=m2))
        # actualizar después de predecir toda la semana
        for r in wk:
            t = team_wk[(r["season"], r["week"], r["team"])]
            hist[(r["season"], r["pid"])].append(dict(r, team_tgt=t["tgt"], team_car=t["car"]))
            P = pos_acc[r["pos"]]
            P["n"] += 1; P["rec"] += r["rec"]; P["recy"] += r["recy"]; P["rushy"] += r["rushy"]; P["tgt"] += r["tgt"]; P["car"] += r["car"]
            P["team_tgt"] += t["tgt"]; P["team_car"] += t["car"]
        for t in {r["team"] for r in wk}:
            thist[(key[0], t)].append(team_wk[(key[0], key[1], t)])
    return preds


def summary(preds):
    out = {}
    for st in STATS:
        te = [p for p in preds if p["stat"] == st and p["season"] in TEST]
        if not te: continue
        mae1 = sum(abs(p["y"] - p["m1"]) for p in te) / len(te)
        mae2 = sum(abs(p["y"] - p["m2"]) for p in te) / len(te)
        d = [abs(p["y"] - p["m1"]) - abs(p["y"] - p["m2"]) for p in te]
        random.seed(11); bs = []
        for _ in range(1000):
            s = [d[random.randrange(len(d))] for _ in d]; bs.append(sum(s) / len(s))
        bs.sort()
        gain = 100 * (mae1 - mae2) / mae1
        out[st] = dict(n_test=len(te), mae_m1=round(mae1, 3), mae_m2=round(mae2, 3), mejora_pct=round(gain, 2),
                       ic95=[round(bs[25], 4), round(bs[975], 4)], aceptado=gain >= 3 and bs[25] > 0)
    return out


if __name__ == "__main__":
    folder = sys.argv[1] if len(sys.argv) > 1 else "/tmp/nflv"
    s = summary(run(load(folder)))
    print(json.dumps(s, indent=1))
    os.makedirs(os.path.join(os.path.dirname(__file__), "resultados"), exist_ok=True)
    json.dump(s, open(os.path.join(os.path.dirname(__file__), "resultados", "nfl_props_etapas.json"), "w"), indent=1)
