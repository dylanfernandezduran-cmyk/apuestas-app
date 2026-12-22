"""Laboratorio NRNM · Experimento 21 · ¿Las señales prioritarias sobreviven contra Pinnacle? (no sólo contra promedios)

Usa SÓLO los registros prospectivos (guardados antes de cada partido, nunca editados): cc_preds (córners y tarjetas, con
hándicap), pm_preds (props NFL: TD, intercepciones, acarreos, yardas...), fj_preds (jugadores de fútbol, desde 22-dic).
Para cada registro: Brier del modelo vs Brier de Pinnacle sin margen, misma línea y mismo momento. Pushes y anulados fuera.

Se analiza TODO (no se eligen segmentos a posteriori): deporte/liga, mercado, local o visitante, rango de momio de Pinnacle,
rango de probabilidad del modelo, alineación (si el registro la tiene), horas antes del inicio. Cada segmento con n ≥ 15 es
una prueba; todas pasan juntas por Benjamini-Hochberg (q = 0.10). Un segmento sólo cuenta como «sobrevive» si pasa BH, el
modelo mejora a Pinnacle y el IC 95 % bootstrap no cruza 0. Además: tamaño de muestra necesario para detectar una mejora
de 1 % y 2 % del Brier con potencia 80 % (α = 0.05, una cola) usando la varianza observada de la diferencia.
"""
from __future__ import annotations

import json, math, os, sqlite3, sys

import numpy as np

sys.path.insert(0, os.path.dirname(__file__))
from futbol_mercados import boot  # noqa: E402

DB = os.environ.get("APUESTAS_DB", "/tmp/db/h.db")
OUT = os.path.join(os.path.dirname(__file__), "resultados", "senales_vs_pinnacle.json")
PRIORIDAD = ["hándicap de córners", "córners del visitante", "anotar TD (oportunidades)", "intercepciones NFL",
             "remates por jugador", "remates a puerta por jugador", "faltas cometidas", "goleador", "remates por equipo",
             "combinados NBA"]


def pval(d):
    se = d.std(ddof=1) / math.sqrt(len(d)); z = d.mean() / se if se else 0
    return 0.5 * math.erfc(-z / math.sqrt(2))


def n_needed(sd, base, rel):
    """n para detectar una mejora relativa `rel` del Brier (diferencia media = rel·base) con potencia 0.8, α=0.05 una cola."""
    delta = rel * base
    return int(math.ceil(((1.645 + 0.842) * sd / delta) ** 2)) if delta > 0 and sd > 0 else None


def rows():
    c = sqlite3.connect(DB)
    tabs = {r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    R = []
    if "cc_preds" in tabs:
        for lg, kind, mkt, line, pm, pp, res, st, cr in c.execute(
                "SELECT league, kind, mkt, line, p_model, p_pin, result, start_ts, created_at FROM cc_preds WHERE status='CALIFICADO' AND result IN ('over','under') AND p_pin IS NOT NULL"):
            name = {"corners": "córners", "cards": "tarjetas"}[kind]
            side = "local" if mkt == "tt_home" else "visitante" if mkt == "tt_away" else "partido"
            R.append(dict(src="cc", deporte="fútbol", liga=lg, mercado=f"{name} {('hándicap' if mkt == 'hcp' else mkt)}", lado=side, line=line,
                          pm=pm, pp=pp, y=int(res == "over"), h=(st - cr) / 3600 if st and cr else None))
    if "pm_preds" in tabs:
        for key, pm, pm2, pp, res, st, cr in c.execute(
                "SELECT key, p_model, p_model2, p_pin, result, start_ts, created_at FROM pm_preds WHERE status='CALIFICADO' AND result IN ('over','under') AND p_pin IS NOT NULL"):
            R.append(dict(src="pm", deporte="NFL", liga="nfl", mercado=f"NFL {key}", lado="jugador", line=None, pm=pm, pp=pp, y=int(res == "over"),
                          h=(st - cr) / 3600 if st and cr else None))
            if key == "td" and pm2 is not None:
                R.append(dict(src="pm2", deporte="NFL", liga="nfl", mercado="NFL td (oportunidades, #70)", lado="jugador", line=None, pm=pm2, pp=pp,
                              y=int(res == "over"), h=(st - cr) / 3600 if st and cr else None))
    if "fj_preds" in tabs:
        for st_, pm, po, pu, y, st, cr in c.execute("SELECT stat, p_over, price_over, price_under, y, start_ts, created_at FROM fj_preds WHERE y IS NOT NULL AND price_over IS NOT NULL AND price_under IS NOT NULL"):
            a = (-po / (-po + 100)) if po < 0 else (100 / (po + 100)); b = (-pu / (-pu + 100)) if pu < 0 else (100 / (pu + 100))
            R.append(dict(src="fj", deporte="fútbol", liga="—", mercado=f"jugador {st_}", lado="jugador", line=None, pm=pm, pp=a / (a + b), y=y, h=(st - cr) / 3600))
    return [r for r in R if r["pm"] is not None]


def seg_tests(R):
    def band(p, cuts): return next((f"{a:.0%}-{b:.0%}" for a, b in zip(cuts[:-1], cuts[1:]) if a <= p < b), f"≥{cuts[-1]:.0%}")
    dims = {
        "total": lambda r: "todo",
        "deporte": lambda r: r["deporte"], "liga": lambda r: r["liga"], "mercado": lambda r: r["mercado"], "lado": lambda r: r["lado"],
        "momio_pinnacle": lambda r: band(r["pp"], [0, .35, .45, .55, .65, 1.01]), "prob_modelo": lambda r: band(r["pm"], [0, .35, .45, .55, .65, 1.01]),
        "horas_antes": lambda r: "sin dato" if r["h"] is None else ("< 3 h" if r["h"] < 3 else "3-12 h" if r["h"] < 12 else "≥ 12 h"),
    }
    out = []
    for dim, f in dims.items():
        groups = {}
        for r in R: groups.setdefault(f(r), []).append(r)
        for g, rs in groups.items():
            if len(rs) < 15: continue
            pm = np.array([r["pm"] for r in rs]); pp = np.array([r["pp"] for r in rs]); y = np.array([r["y"] for r in rs], float)
            bm, bp = (pm - y) ** 2, (pp - y) ** 2; d = bm - bp; lo, hi = boot(d)
            out.append(dict(dimension=dim, grupo=g, n=len(rs), brier_modelo=round(float(bm.mean()), 4), brier_pinnacle=round(float(bp.mean()), 4),
                            mejora_pct=round(float(-d.mean() / bp.mean() * 100), 2), ic95=[round(lo, 5), round(hi, 5)], p=pval(d),
                            n_para_1pct=n_needed(float(d.std(ddof=1)), float(bp.mean()), 0.01), n_para_2pct=n_needed(float(d.std(ddof=1)), float(bp.mean()), 0.02)))
    t = sorted(out, key=lambda x: x["p"]); kmax = 0
    for i, x in enumerate(t, 1):
        if x["p"] <= 0.10 * i / len(t): kmax = i
    ok = {id(x) for x in t[:kmax]}
    for x in out:
        x["bh_pasa"] = id(x) in ok; x["sobrevive"] = bool(x["bh_pasa"] and x["mejora_pct"] > 0 and x["ic95"][1] < 0); x["p"] = round(x["p"], 5)
    return out


def main():
    R = rows()
    T = seg_tests(R)
    out = dict(n_registros=len(R), por_fuente={s: sum(1 for r in R if r["src"] == s) for s in ("cc", "pm", "pm2", "fj")}, pruebas=len(T),
               sobreviven=[x for x in T if x["sobrevive"]], segmentos=T,
               prioridades=dict(zip(PRIORIDAD, [
                   "cc_preds hcp: 0 calificados todavía (empezó con #70)", "ver mercado «córners tt_away»", "ver «NFL td (oportunidades, #70)»",
                   "ver «NFL int»", "fj_preds: empezó 22-dic, sin precios ni calificados todavía", "igual", "sin precio de faltas en ninguna fuente gratis",
                   "fj_preds", "sin precio de remates por equipo", "precio de PropLine guardado; modelo correlacionado sólo en lab"])),
               nota="Registros prospectivos contra el precio de Pinnacle del mismo momento. Ningún segmento se eligió después de ver resultados.")
    json.dump(out, open(OUT, "w"), ensure_ascii=False, indent=1)
    print(json.dumps({k: out[k] for k in ("n_registros", "por_fuente", "pruebas")}, ensure_ascii=False))
    for x in sorted(T, key=lambda x: (x["dimension"] != "mercado", x["dimension"], -x["n"])):
        if x["dimension"] in ("total", "mercado", "lado"):
            print(x["dimension"], x["grupo"], x["n"], x["brier_modelo"], x["brier_pinnacle"], x["mejora_pct"], x["ic95"], "BH" if x["bh_pasa"] else "", "SOBREVIVE" if x["sobrevive"] else "", x["n_para_2pct"])


if __name__ == "__main__":
    main()
