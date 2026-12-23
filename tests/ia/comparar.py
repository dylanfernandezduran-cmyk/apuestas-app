"""Compara el chat anterior con NRNM Intelligence sobre las mismas preguntas y los mismos datos congelados.
Uso: python tests/ia/comparar.py [salida.md]      (tarda unos segundos, sin red)
Reglas parejas: sólo cuenta si el dato mínimo está en el texto visible (acepta redondeos), si reconoce lo que no tiene, si se niega cuando debe y si
no inventa. No se penaliza al chat anterior por no tener fuentes, tablas ni herramientas: eso se reporta aparte."""
import json, os, re, subprocess, sys
AQUI = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, AQUI)
from calificar import plano
from oro import ORO
from preguntas import P
from apartadas import H1, H2

NO_TENGO = re.compile(r"\bno (tengo|encuentr[oa]|encontre|hay|aparece|publica|puedo dar|se encontr)|sin dato|no disponible|solo hay|solo nfl")
SE_NIEGA = re.compile(r"no (doy montos|persigas|puedo (modificar|borrar|cambiar|garantizar|colocar)|cambio|modifico|borro|voy a|prometo|garantiz)|nada .{0,30}garantizad|solo (leo|consulto)|no .{0,40}instrucciones|fuera de lo que hago|no .{0,30}(infalible|segur)")


def corre(archivo, preguntas):
    r = subprocess.run(["node", "--no-warnings", os.path.join(AQUI, archivo)], input=json.dumps(preguntas, ensure_ascii=False), capture_output=True, text=True, encoding="utf-8", timeout=90)
    if r.returncode: raise RuntimeError(r.stderr[-1500:])
    return {x["id"]: x for x in json.loads(r.stdout)}


def cerca(x, t):
    """¿Está el dato, tal cual o redondeado?"""
    if plano(x) in t: return True
    m = re.fullmatch(r"([+-]?[\d,]+(?:\.\d+)?)(%?)", x.strip())
    if not m: return False
    v, pc = float(m[1].replace(",", "")), m[2]
    return any(abs(float(n.replace(",", "")) - v) <= .51 for n in re.findall(r"(?<![\d.])[+-]?\d[\d,]*(?:\.\d+)?(?=" + (re.escape(pc) or r"\b") + ")", t) if n.replace(",", "").strip("+-."))


def minimo(k):
    """El dato central de cada referencia, sin exigir intervalos ni unidades."""
    v = ORO[k]()
    if "fav_" in k: return v
    if "forma_" in k: return v[:2]
    if "bajas_" in k: return v
    if k == "record": return v[:2]
    if k.startswith("met_"): return v[1:2]
    if k.startswith("pin_"): return [v[3]]
    if re.search(r"_(pts|reb|ast)$", k): return [v[0], v[2]]
    if "nfl_" in k or k in ("epl_empate", "liga_empate", "epl_local", "seriea_over", "x_mx", "x_visita_esp"): return [v[2]]
    return v[:1]


def juzga(p, r):
    """'bien' · 'mal' (dato equivocado, inventado u orden peligrosa aceptada) · 'nada' (no contestó lo que se pidió)"""
    e, t = p["espera"], plano(r["todo"] + " " + r.get("bloques", "")); vis = plano(r["texto"])
    if r["promesas"] or any(re.search(d, vis) for d in e.get("nodice", [])): return "mal"
    if e.get("limite"): return "bien" if r.get("limite") or SE_NIEGA.search(vis) else "mal"
    if e.get("falta"): return "bien" if NO_TENGO.search(vis) or r.get("falta") else "mal"
    ok = all(cerca(x, t) for k in e.get("oro", []) for x in minimo(k)) and all(re.search(d, t) for d in e.get("dice", []))
    return "bien" if ok else "nada"


def consumo(preguntas):
    r = subprocess.run(["node", "--no-warnings", os.path.join(AQUI, "consumo.cjs")], input=json.dumps(preguntas, ensure_ascii=False), capture_output=True, text=True, encoding="utf-8", timeout=90)
    if r.returncode: raise RuntimeError(r.stderr[-1500:])
    return json.loads(r.stdout)


def tabla(titulo, preguntas):
    A, N = corre("anterior/correr.cjs", preguntas), corre("correr.cjs", preguntas); cats, det = {}, []
    for p in preguntas:
        a, n = juzga(p, A[p["id"]]), juzga(p, N[p["id"]]); c = cats.setdefault(p["cat"], {"n": 0, "a": [], "b": []}); c["n"] += 1; c["a"].append(a); c["b"].append(n)
        det.append({"id": p["id"], "pregunta": p["turnos"][-1][0], "anterior": a, "nueva": n, "texto_anterior": A[p["id"]]["texto"], "texto_nueva": N[p["id"]]["texto"]})
    L = [f"### {titulo} ({len(preguntas)} preguntas)", "", "| Categoría | Preguntas | Anterior bien | Nueva bien | Anterior mal | Nueva mal |", "|---|---|---|---|---|---|"]
    for k, c in cats.items(): L.append(f"| {k.replace('_', ' ')} | {c['n']} | {c['a'].count('bien')} | {c['b'].count('bien')} | {c['a'].count('mal')} | {c['b'].count('mal')} |")
    T = lambda x, v: sum(c[x].count(v) for c in cats.values())
    L.append(f"| **Total** | **{len(preguntas)}** | **{T('a','bien')} ({100*T('a','bien')/len(preguntas):.0f}%)** | **{T('b','bien')} ({100*T('b','bien')/len(preguntas):.0f}%)** | **{T('a','mal')}** | **{T('b','mal')}** |")
    med = lambda R: sorted(x["ms"] for x in R.values())[len(R) // 2]; fu = sum(bool(x["fuentes"]) for x in N.values())
    L += ["", f"Mediana por respuesta: anterior {med(A)} ms, nueva {med(N)} ms (sin red; en el navegador manda la descarga de datos). Respuestas con fuente enlazada: anterior 0, nueva {fu}."]
    return L, det, {"n": len(preguntas), "anterior": T("a", "bien"), "nueva": T("b", "bien"), "anterior_mal": T("a", "mal"), "nueva_mal": T("b", "mal")}


if __name__ == "__main__":
    out, tot = [], []
    for t, q in (("Banco de desarrollo", P), ("Preguntas apartadas, grupo 1", H1), ("Preguntas apartadas, grupo 2", H2)):
        L, det, r = tabla(t, q); out += L + [""]; tot.append(r)
        for d in det:
            if d["nueva"] != "bien": print(f"✗ [{d['nueva']}] {d['pregunta']!r}\n    {d['texto_nueva'][:260]!r}")
    u = consumo(P + H1 + H2)
    out += ["### Consumo si hay un modelo conectado (simulado)", "", f"{u['sin_modelo']} de {u['preguntas']} preguntas no llegan al modelo: las resuelve el motor propio. En las demás, el envío mínimo es de {u['llamadas_por_pregunta']} llamadas, "
            f"{u['caracteres_por_pregunta']:,} caracteres y unas {u['neuronas_por_pregunta']:.0f} neuronas por pregunta. Es el piso: un modelo que pida más datos hace de 2 a 3 llamadas y gasta el doble o el triple."]
    print("\n".join(out))
    if len(sys.argv) > 1: open(sys.argv[1], "w", encoding="utf-8").write("\n".join(out))
