"""Foto comprimida de los datos que publica el sitio, para que las pruebas de NRNM Intelligence sean reproducibles.
Uso: python tests/ia/hacer_foto.py <carpeta con site/data> [salida]
No inventa ni modifica valores: sólo quita bloques que la IA no lee (para que el archivo pese poco)."""
import gzip, json, os, sys

QUITAR_PICK = {"analysis", "top", "brief", "model", "suggestions"}
QUITAR_JUEGO = {"analysis", "reporte", "h2h", "validation", "picks"}
OMITIR = ("nbanhl/", "chat/", "live.json", "lineas", "mas_casas.json", "cuotas_ext.json", "retos.json")


def recorta(ruta, d):
    if ruta.startswith("picks") and isinstance(d, dict) and "items" in d:
        lesiones = lambda i: {"analysis": {"signals": s}} if (s := [x for x in ((i.get("analysis") or {}).get("signals") or []) if x.get("key") == "lesiones"]) else {}
        d["items"] = [{**{k: v for k, v in i.items() if k not in QUITAR_PICK}, **lesiones(i)} for i in d["items"]]
    if ruta.startswith("game/"):
        d = {k: v for k, v in d.items() if k not in QUITAR_JUEGO}
    return d


def main(origen, salida):
    foto = {}
    for raiz, _, archivos in os.walk(origen):
        for a in sorted(archivos):
            f = os.path.join(raiz, a); ruta = os.path.relpath(f, origen).replace(os.sep, "/")
            if ruta.endswith(".json") and not ruta.startswith(OMITIR):
                with open(f, encoding="utf-8") as h:
                    foto[ruta] = recorta(ruta, json.load(h))
    crudo = json.dumps(dict(sorted(foto.items())), ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    with open(salida, "wb") as h:
        with gzip.GzipFile(filename="", mode="wb", fileobj=h, compresslevel=9, mtime=0) as z:
            z.write(crudo)
    print(len(foto), "archivos,", len(crudo) // 1024, "KB,", os.path.getsize(salida) // 1024, "KB comprimidos")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else os.path.join(os.path.dirname(os.path.abspath(__file__)), "foto.json.gz"))
