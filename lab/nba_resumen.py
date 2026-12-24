"""Laboratorio NRNM · Experimento 33 · 13) junta los resultados en lab/resultados/nba_motor.json, que es lo que enseña la app.   Uso: … CARPETA_CON_JSON"""
import json, os, sys

d = sys.argv[1]; j = lambda n: json.load(open(os.path.join(d, n), encoding="utf-8")); C, A, D, M, K, B, S = (j(n) for n in ("comparar.json", "ablacion.json", "dist.json", "m240.json", "calibracion.json", "mercado_propio.json", "sim_params.json")); mod = {}
for per, X in C["modelos"].items():
    for n, u in X.items(): mod.setdefault(n, {})[per] = {k: v for k, v in u.items()}
apu = {n: {k: (None if v is None else round(float(v), 2) if isinstance(v, float) else v) for k, v in u.items()} for n, u in C["apuesta"].items()}
out = dict(experimento=33, generado=C["generado"], version="nba-v1", conclusion="Ningún modelo propio le gana al precio del mercado. Los que usan bajas y descanso sí le ganan a Elo. Se quedan en laboratorio y se registran antes de cada partido.",
           periodos={"2022-23 a 2025-26": "comparación fuera de muestra", "2025-26": "con las bajas publicadas 45 min antes", "2026-27": "prueba final"}, modelos=mod, apuesta=apu, por_cuota={k.replace("–98.99", "+").replace("2.21+", "2.21 o más"): v for k, v in C["por_cuota"].items()}, agrega_al_precio=C["agrega_al_precio"], movimiento=C["movimiento"], total=C["total"], ablacion=A,
           distribuciones=D, minutos240=M, calibracion=K, mercado_propio=B, simulador=dict(partidos=S["n"], sd_margen=S["residual_margen"], sd_total=S["residual_total"], prorroga=S["prorroga"]))
f = os.path.join(os.path.dirname(os.path.abspath(__file__)), "resultados", "nba_motor.json"); json.dump(out, open(f, "w", encoding="utf-8", newline="\n"), ensure_ascii=False, indent=1); print(os.path.getsize(f) // 1000, "KB", list(mod)[:3], json.dumps(mod["M06 Ridge"], ensure_ascii=False)[:700])
