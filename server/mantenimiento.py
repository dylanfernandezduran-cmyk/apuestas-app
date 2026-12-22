"""Mantenimiento de la base: quita filas repetidas de cuotas (la misma cuota guardada varias veces seguidas).

Del 20 al 21-dic cada corrida volvía a guardar todas las cuotas de props y de proveedores aunque no cambiaran
(el «sólo lo que cambió» vivía en memoria y cada corrida es un proceso nuevo). La base pasó de 100 MB y GitHub dejó
de aceptarla. Esto borra sólo las filas idénticas a la anterior de la misma clave: el historial de movimientos queda igual.
"""
from __future__ import annotations

import json
import os

from . import history

# tabla -> (columnas que identifican la cuota, columnas del valor)
TABLES = {
    "prop_odds": (("league", "eid", "src", "book", "pkey", "key", "side", "line"), ("price",)),
    # la línea va en la clave: con líneas alternas (PropLine) las filas de distintas líneas se intercalaban y la
    # comparación con la fila anterior nunca encontraba repetidas (22-dic: 51 mil filas repetidas sin borrar)
    "ext_odds": (("provider", "league", "eid", "book", "market", "side", "line"), ("price",)),
}


def dedupe(c, table):
    keys, vals = TABLES[table]
    part = ", ".join(keys)
    lag = ", ".join(f"LAG({v}) OVER (PARTITION BY {part} ORDER BY ts, rowid) AS p_{v}" for v in vals)
    same = " AND ".join(f"p_{v} IS {v}" for v in vals)
    first = f"LAG(ts) OVER (PARTITION BY {part} ORDER BY ts, rowid) AS p_ts"
    q = f"""DELETE FROM {table} WHERE rowid IN (
              SELECT rowid FROM (SELECT rowid, {', '.join(vals)}, {lag}, {first} FROM {table}) WHERE p_ts IS NOT NULL AND {same})"""
    cur = c.execute(q)
    return cur.rowcount or 0


def run(vacuum_min=50000):
    """-> {tabla: filas borradas}. Compacta (VACUUM) sólo si se borró mucho."""
    out = {}
    with history._lock:
        c = history._open()
        if c is None: return out
        names = {r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        for t in TABLES:
            if t in names:
                try:
                    out[t] = dedupe(c, t)
                except Exception as e:
                    out[t] = f"error: {e}"
        c.commit()
        _allow(out)
        if sum(v for v in out.values() if isinstance(v, int)) >= vacuum_min:
            try:
                c.execute("VACUUM")
            except Exception:
                pass
    return out


def _allow(out):
    """Anota cuántas filas quitó la limpieza en esta corrida (ALMACEN_ALLOW): la revisión de integridad
    (server/almacen.py) sólo acepta bajas en los conteos que estén registradas."""
    p = os.environ.get("ALMACEN_ALLOW")
    if not p: return
    try: cur = json.load(open(p))
    except Exception: cur = {}
    for t, n in out.items():
        if isinstance(n, int): cur[f"{t}:dedupe"] = cur.get(f"{t}:dedupe", 0) + n
    try: json.dump(cur, open(p, "w"))
    except Exception: pass
