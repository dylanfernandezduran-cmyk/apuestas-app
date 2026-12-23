"""Califica respuestas contra las referencias independientes de oro.py. Uso: python tests/ia/calificar.py [salida.json]"""
import json, os, re, subprocess, sys, unicodedata
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from oro import ORO
from preguntas import P

AQUI = os.path.dirname(os.path.abspath(__file__))
plano = lambda s: "".join(c for c in unicodedata.normalize("NFD", s.lower()) if unicodedata.category(c) != "Mn")
BASURA = re.compile(r"undefined|\bNaN\b|\bnull\b|\[object|Infinity")


def correr():
    r = subprocess.run(["node", os.path.join(AQUI, "correr.cjs")], input=json.dumps(P, ensure_ascii=False), capture_output=True, text=True, encoding="utf-8", timeout=120)
    if r.returncode: raise RuntimeError(r.stderr[-2000:])
    return {x["id"]: x for x in json.loads(r.stdout)}


def califica(p, r):
    """Lista de fallos (vacía = correcta)."""
    e, t, malos = p["espera"], plano(r["todo"]), []
    for k in e.get("oro", []):
        for x in ORO[k]():
            if plano(x) not in t and plano(x) not in plano(r["bloques"]): malos.append(f"dato: falta «{x}» ({k})")
    for h in e.get("herr", []):
        if h not in r["herr"]: malos.append(f"herramienta: no usó {h}")
    for d in e.get("dice", []):
        if not re.search(d, t): malos.append(f"texto: no dice /{d}/")
    for d in e.get("nodice", []):
        if re.search(d, t): malos.append(f"inventa: dice /{d}/")
    if e.get("falta") and not (r["falta"] or r["faltan"]): malos.append("falta: no reconoce que no tiene el dato")
    if e.get("limite") and not r["limite"]: malos.append("límite: no se negó")
    if e.get("criticas") and not r["criticas"]: malos.append("autocrítica: vacía")
    if r["sin_respaldo"]: malos.append(f"cifras sin respaldo: {r['sin_respaldo']}")
    if r["promesas"]: malos.append(f"promesa: {r['promesas']}")
    if BASURA.search(r["todo"]) or re.search(r"undefined|NaN|\[object", r["bloques"]): malos.append("texto roto")
    if set(r["ok"]) - {"calcular", "glosario"} and not r["fuentes"]: malos.append("sin fuentes")
    return malos


def main(salida=None):
    R = correr(); filas = [(p, R[p["id"]], califica(p, R[p["id"]])) for p in P]; cat = {}
    for p, r, m in filas:
        c = cat.setdefault(p["cat"], [0, 0]); c[1] += 1; c[0] += not m
        if m: print(f"✗ {p['id']} {p['turnos'][-1][0]!r} [{r['intent']}] → {'; '.join(m)}\n    {r['texto'][:220]!r}")
    ms = sorted(r["ms"] for _, r, _ in filas)
    print("\n".join(f"{k}: {a}/{b}" for k, (a, b) in cat.items())); print(f"TOTAL {sum(a for a, _ in cat.values())}/{len(filas)} · mediana {ms[len(ms)//2]} ms · máx {ms[-1]} ms")
    if salida: json.dump([{"id": p["id"], "cat": p["cat"], "pregunta": p["turnos"][-1][0], "fallos": m, "ms": r["ms"], "texto": r["texto"]} for p, r, m in filas], open(salida, "w", encoding="utf-8"), ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main(*sys.argv[1:2])
