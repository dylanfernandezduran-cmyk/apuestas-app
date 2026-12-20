"""Comparación pareada NRNM vs Pinnacle sin margen (misma hora, misma línea) en TODA la muestra: Pinnacle no se entrena con estos
datos, así que no hay sobreajuste posible. Bootstrap 95 % de la diferencia de log loss y Brier. Excluye tenis hándicap/total."""
import json, math, random, sys
sys.path.insert(0, "lab")
from auditoria_modelo import build, metrics
EPS = 1e-4
ll = lambda p, y: -(y * math.log(min(max(p, EPS), 1 - EPS)) + (1 - y) * math.log(1 - min(max(p, EPS), 1 - EPS)))

rows, _ = build(sys.argv[1])
rows = [r for r in rows if r["pin"] is not None and not (r["sport"] == "tenis" and r["mk"] != "ganador")]
out = {}
groups = {}
for r in rows:
    groups.setdefault((r["sport"], r["mk"]), []).append(r); groups.setdefault(("todos", r["mk"]), []).append(r)
for k, rs in sorted(groups.items()):
    d = [ll(r["p"], r["y"]) - ll(r["pin"], r["y"]) for r in rs]          # > 0 = Pinnacle mejor
    random.seed(9); bs = sorted(sum(d[random.randrange(len(d))] for _ in d) / len(d) for _ in range(2000))
    a, b = metrics([r["p"] for r in rs], [r["y"] for r in rs]), metrics([r["pin"] for r in rs], [r["y"] for r in rs])
    out[f"{k[0]} · {k[1]}"] = dict(n=len(rs), nrnm=a, pinnacle=b, ll_pinnacle_mejor_por=round(sum(d) / len(d), 4), ic95=[round(bs[50], 4), round(bs[1950], 4)],
                                   veredicto=("Pinnacle mejor (significativo)" if bs[50] > 0 else "NRNM mejor (significativo)" if bs[1950] < 0 else "sin diferencia comprobada"))
print(json.dumps(out, indent=1, ensure_ascii=False))
json.dump(out, open("lab/resultados/nrnm_vs_pinnacle.json", "w"), indent=1, ensure_ascii=False)
