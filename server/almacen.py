"""Almacenamiento seguro de la base: integridad, conteos, archivo histórico y compactación.

Por qué existe (auditoría 22-dic):
  · la base del 21-dic pasó de 100 MB y GitHub dejó de guardarla 32 h (se perdieron esas horas de líneas);
  · la rama `estado` se sobrescribe en cada corrida y sólo había un respaldo manual;
  · nada revisaba que la base guardada estuviera sana antes de reemplazar la anterior.

Reglas:
  · NUNCA se borra una fila sin que antes exista una copia recuperable y verificada (archivo mensual en un release).
  · Pinnacle no se compacta nunca (`lines` book='pin', `prop_odds` src='pinnacle'): es la referencia de toda la
    investigación. Sólo se compactan las cuotas de otras casas de partidos de hace más de N días: se conservan en la
    base la primera y la última cuota de cada clave (apertura y cierre); el historial completo queda en el archivo.
  · Las cuotas de props y de proveedores (DIAS) se archivan al terminar el partido y, unos días después, salen de la base
    (FUERA): sólo si la tabla `archivadas` dice en qué archivo verificado quedaron y no llegaron filas después.
  · Las tablas protegidas (picks, predicciones, registros prospectivos) no pueden perder filas entre corridas.

CLI (lo usa .github/workflows/pages.yml):
  python -m server.almacen check     DB [--prev conteos.json] [--out conteos.json] [--allow allow.json]
  python -m server.almacen archivar  DB --dir DIR [--dias 30]      (escribe DIR/archivo-AAAA-MM.db y DIR/manifest.json)
  python -m server.almacen compactar DB --dir DIR [--out allow.json]  (sólo si el archivo tiene todas las filas)
  python -m server.almacen verificar ARCHIVO.db[.gz]               (integridad + conteos de un respaldo o archivo)
"""
from __future__ import annotations

import argparse
import gzip
import json
import os
import shutil
import sqlite3
import sys
import time

# tablas cuyo conteo NUNCA puede bajar (registros que no se recuperan si se pierden)
PROTEGIDAS = ("picks", "pick_versions", "predictions", "extra_picks", "prop_picks", "pm_preds", "cc_preds",
              "conf_log", "sim_preds", "lineup_snap", "inj_events", "splits", "fut_partido", "fut_jp", "fj_preds", "exp_preds", "nfl_jp", "revisiones", "nba_min_snap",
              "li_box", "prop_reeval", "prop_errores", "pick_estados", "clv_correcciones", "senales_log", "vigilancia")
# tablas que deben existir en una base sana
REQUERIDAS = ("picks", "lines", "predictions")
# tabla -> (filtro de filas compactables, columnas de la clave de una cuota, columnas del evento)
ARCHIVABLES = {
    "lines": ("book<>'pin'", ("league", "eid", "book", "market", "side", "line"), ("league", "eid")),
    "prop_odds": ("src<>'pinnacle'", ("league", "eid", "src", "book", "pkey", "key", "side", "line"), ("league", "eid")),
    "ext_odds": ("1=1", ("provider", "league", "eid", "book", "market", "side", "line"), ("league", "eid")),
}
# Plazos propios, en días desde la última cuota del partido. Las de props llegan a un millón de filas por día (24-dic: la mitad de
# la base comprimida en 4 días); con 30 días pasarían otra vez el límite de 100 MB de GitHub. Van a un archivo por corrida
# (archivo-cuotas-AAAA-MM-DD-HHMM.db): uno mensual acumulativo habría que bajarlo y subirlo completo cada día.
DIAS = {"prop_odds": 0.5, "ext_odds": 2}
FUERA = {"prop_odds": 2, "ext_odds": 5}
# partidos que se quedan completos: la segunda fuente comprueba el precio con que se registró un pick de BetMGM
CONSERVAR = {"ext_odds": "SELECT league || '|' || eid FROM picks WHERE book='BetMGM'"}


def _tables(c):
    return {r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table'")}


def conteos(c):
    t = _tables(c)
    return {n: c.execute(f"SELECT COUNT(*) FROM {n}").fetchone()[0] for n in sorted(t) if not n.startswith("sqlite_")}


def check(path, prev=None, allow=None, full=False):
    """-> dict(ok, errores, avisos, conteos). `prev` = conteos de la corrida anterior; `allow` = {tabla: filas que se
    pudieron quitar legítimamente en esta corrida (compactación ya archivada)}."""
    errores, avisos = [], []
    if not os.path.isfile(path) or os.path.getsize(path) < 4096:
        return dict(ok=False, errores=["la base no existe o está vacía"], avisos=[], conteos={})
    try:
        c = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
        r = c.execute("PRAGMA integrity_check" if full else "PRAGMA quick_check").fetchall()
        if [x[0] for x in r] != ["ok"]:
            errores.append("integridad: " + "; ".join(str(x[0]) for x in r[:5]))
        tabs = _tables(c)
        for t in REQUERIDAS:
            if t not in tabs: errores.append(f"falta la tabla {t}")
        cnt = conteos(c)
        c.close()
    except sqlite3.DatabaseError as e:
        return dict(ok=False, errores=[f"no se puede leer la base: {e}"], avisos=[], conteos={})
    allow = allow or {}
    for t, n0 in (prev or {}).items():
        n1 = cnt.get(t)
        if n1 is None:
            (errores if t in PROTEGIDAS or t in REQUERIDAS else avisos).append(f"desapareció la tabla {t} (tenía {n0})")
            continue
        drop = n0 - n1
        if drop <= 0: continue
        if t in PROTEGIDAS:
            errores.append(f"{t} perdió {drop} filas ({n0} -> {n1})")
        elif t in ARCHIVABLES or t == "lines":
            # la limpieza de repetidas (mantenimiento.dedupe) y la compactación archivada pueden bajar el conteo
            ok_drop = int(allow.get(t, 0)) + int(allow.get(f"{t}:dedupe", 0))
            if drop > ok_drop and drop > 0.02 * n0:
                errores.append(f"{t} perdió {drop} filas sin respaldo registrado ({n0} -> {n1})")
            elif drop > ok_drop:
                avisos.append(f"{t} bajó {drop} filas (permitido {ok_drop})")
    return dict(ok=not errores, errores=errores, avisos=avisos, conteos=cnt)


# ------------------------------------------------------------------ archivo + compactación
def _month(ts):
    return time.strftime("%Y-%m", time.gmtime(int(ts)))


def _candidates(c, table, cutoff):
    """Eventos con cuotas compactables cuya última cuota es anterior a `cutoff` y que todavía tienen filas intermedias."""
    filt, key, ev = ARCHIVABLES[table]
    k = ", ".join(key); e = ", ".join(ev)
    q = f"""SELECT {e}, MAX(ts) AS last, COUNT(*) AS n, COUNT(DISTINCT {" || '|' || ".join(f"COALESCE({x},'')" for x in key)}) AS nk
            FROM {table} WHERE {filt} GROUP BY {e} HAVING MAX(ts) < ? AND ({'1' if table in FUERA else 'COUNT(*) > 2 * nk'})"""
    quedan = _conservar(c, table); listos = _archivadas(c, table)
    return [r for r in c.execute(q, (int(cutoff),)).fetchall() if f"{r[0]}|{r[1]}" not in quedan and listos.get((r[0], str(r[1])), -1) < r[2]]


def _conservar(c, table):
    try: return {r[0] for r in c.execute(CONSERVAR[table])} if table in CONSERVAR else set()
    except sqlite3.OperationalError: return set()


def _archivadas(c, table):
    """{(liga, partido): última cuota que ya está en un archivo verificado}"""
    if "archivadas" not in _tables(c): return {}
    return {(r[0], str(r[1])): r[2] for r in c.execute("SELECT league, eid, MAX(hasta) FROM archivadas WHERE tabla=? GROUP BY 1, 2", (table,))}


def retirar(c, now):
    """Saca de la base las cuotas que ya están completas en un archivo y son de partidos viejos (FUERA). -> {tabla: filas}"""
    out = {}
    for t, dias in FUERA.items():
        if t not in _tables(c): continue
        filt = ARCHIVABLES[t][0]; quedan = _conservar(c, t)
        for (lg, eid), hasta in _archivadas(c, t).items():
            if hasta >= now - dias * 86400 or f"{lg}|{eid}" in quedan: continue
            ult = c.execute(f"SELECT MAX(ts) FROM {t} WHERE league=? AND eid=? AND {filt}", (lg, eid)).fetchone()[0]
            if ult is None or ult > hasta: continue      # nada que quitar, o llegaron cuotas después de archivar
            out[t] = out.get(t, 0) + (c.execute(f"DELETE FROM {t} WHERE league=? AND eid=? AND {filt}", (lg, eid)).rowcount or 0)
    return out


def archivar(db, out_dir, dias=30, now=None):
    """Copia TODAS las filas (de casas que no son Pinnacle) de los eventos viejos a archivos mensuales
    out_dir/archivo-AAAA-MM.db (acumulativos: si el archivo ya existe se le agregan filas sin repetir).
    Escribe out_dir/manifest.json con los eventos y filas esperadas. No borra nada de la base."""
    now = int(now or time.time()); cutoff = now - int(dias) * 86400; corrida = time.strftime("%Y-%m-%d-%H%M", time.gmtime(now))
    os.makedirs(out_dir, exist_ok=True)
    c = sqlite3.connect(db)
    tabs = _tables(c)
    man = dict(cutoff=cutoff, dias=dias, creado=now, tablas={}, archivos=[])
    files = set()
    for t, (filt, key, ev) in ARCHIVABLES.items():
        if t not in tabs: continue
        cand = _candidates(c, t, now - min(dias, DIAS.get(t, dias)) * 86400)
        if not cand: continue
        cols = [r[1] for r in c.execute(f"PRAGMA table_info({t})")]
        evs = []
        by_month = {}
        for row in cand:
            lg, eid, last = row[0], row[1], row[2]
            by_month.setdefault(f"cuotas-{corrida}" if t in DIAS else _month(last), []).append((lg, eid))
            evs.append([lg, eid])
        total = 0
        for mon, lst in by_month.items():
            fn = os.path.join(out_dir, f"archivo-{mon}.db")
            files.add(os.path.basename(fn))
            a = sqlite3.connect(fn)
            a.execute(f"CREATE TABLE IF NOT EXISTS {t}({', '.join(cols)})")
            if t in DIAS: a.execute(f"CREATE INDEX IF NOT EXISTS ix_{t} ON {t}(league, eid)")      # archivo nuevo: no hay con qué repetirse
            else: a.execute(f"CREATE UNIQUE INDEX IF NOT EXISTS ux_{t} ON {t}({', '.join(cols)})")
            for lg, eid in lst:
                rows = c.execute(f"SELECT {', '.join(cols)} FROM {t} WHERE league=? AND eid=? AND {filt}", (lg, eid)).fetchall()
                a.executemany(f"INSERT OR IGNORE INTO {t} VALUES({', '.join('?' * len(cols))})", rows)
                total += len(rows)
            a.commit(); a.close()
        man["tablas"][t] = dict(eventos=evs, filas=total)
    c.close()
    man["archivos"] = sorted(files)
    json.dump(man, open(os.path.join(out_dir, "manifest.json"), "w"))
    return man


def _archived_count(out_dir, files, table, cols, lg, eid):
    n = 0
    for f in files:
        p = os.path.join(out_dir, f)
        if not os.path.isfile(p): continue
        a = sqlite3.connect(f"file:{p}?mode=ro", uri=True)
        try:
            if table in _tables(a):
                n += a.execute(f"SELECT COUNT(*) FROM {table} WHERE league=? AND eid=?", (lg, eid)).fetchone()[0]
        finally:
            a.close()
    return n


def compactar(db, out_dir):
    """Para cada evento del manifest: si el archivo tiene al menos tantas filas como la base, borra de la base las filas
    intermedias (deja la primera y la última de cada clave). Si a un evento le falta algo en el archivo, NO se toca.
    -> {tabla: filas borradas, '<tabla>:omitidos': eventos sin respaldo completo}"""
    man = json.load(open(os.path.join(out_dir, "manifest.json")))
    files = man.get("archivos") or []
    c = sqlite3.connect(db)
    c.execute("CREATE TABLE IF NOT EXISTS archivadas(tabla TEXT, league TEXT, eid TEXT, hasta INTEGER, filas INTEGER, archivo TEXT)")
    out = {}
    for t, info in (man.get("tablas") or {}).items():
        filt, key, _ = ARCHIVABLES[t]
        cols = [r[1] for r in c.execute(f"PRAGMA table_info({t})")]
        part = ", ".join(key)
        borr = omit = 0
        for lg, eid in info["eventos"]:
            n_db, hasta = c.execute(f"SELECT COUNT(*), MAX(ts) FROM {t} WHERE league=? AND eid=? AND {filt}", (lg, eid)).fetchone()
            if _archived_count(out_dir, files, t, cols, lg, eid) < n_db:
                omit += 1; continue
            if t in FUERA: c.execute("INSERT INTO archivadas VALUES(?,?,?,?,?,?)", (t, lg, eid, hasta, n_db, next((f for f in files if "cuotas" in f), None)))
            cur = c.execute(f"""DELETE FROM {t} WHERE rowid IN (
                    SELECT rowid FROM (SELECT rowid,
                        ROW_NUMBER() OVER (PARTITION BY {part} ORDER BY ts, rowid) AS a,
                        ROW_NUMBER() OVER (PARTITION BY {part} ORDER BY ts DESC, rowid DESC) AS b
                      FROM {t} WHERE league=? AND eid=? AND {filt}) WHERE a > 1 AND b > 1)""", (lg, eid))
            borr += cur.rowcount or 0
        out[t] = borr
        if omit: out[f"{t}:omitidos"] = omit
    for t, n in retirar(c, man.get("creado") or time.time()).items(): out[t] = out.get(t, 0) + n
    c.commit(); c.close()
    return out


def gz(src, dst):
    with open(src, "rb") as f, gzip.open(dst, "wb", compresslevel=6) as g: shutil.copyfileobj(f, g, 1 << 20)


def gunz(src, dst):
    with gzip.open(src, "rb") as f, open(dst, "wb") as g: shutil.copyfileobj(f, g, 1 << 20)


def verificar(path):
    """Integridad completa de un respaldo o archivo (.db o .db.gz) -> dict(ok, errores, conteos)."""
    tmp = None
    if path.endswith(".gz"):
        tmp = path[:-3] + ".verif"
        try: gunz(path, tmp)
        except Exception as e: return dict(ok=False, errores=[f"gzip dañado: {e}"], conteos={})
        path = tmp
    try:
        c = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
        r = [x[0] for x in c.execute("PRAGMA integrity_check").fetchall()]
        cnt = conteos(c); c.close()
        return dict(ok=r == ["ok"], errores=[] if r == ["ok"] else r[:5], conteos=cnt)
    except sqlite3.DatabaseError as e:
        return dict(ok=False, errores=[str(e)], conteos={})
    finally:
        if tmp and os.path.exists(tmp): os.remove(tmp)


def podar(names, keep_daily=14, keep_months=12):
    """Respaldos nrnm-AAAA-MM-DD.db.gz -> los que se pueden borrar: se quedan los `keep_daily` más recientes y el primero
    de cada uno de los últimos `keep_months` meses."""
    import re
    ds = sorted({m.group(1) for n in names for m in [re.fullmatch(r"nrnm-(\d{4}-\d{2}-\d{2})\.db\.gz", n)] if m}, reverse=True)
    keep = set(ds[:keep_daily])
    first = {}
    for d in sorted(ds): first.setdefault(d[:7], d)
    for mon in sorted(first, reverse=True)[:keep_months]: keep.add(first[mon])
    return [f"nrnm-{d}.db.gz" for d in ds if d not in keep]


def respaldo(db, dst):
    """Copia consistente (API de respaldo de SQLite, aunque la base esté abierta) comprimida en `dst`."""
    tmp = dst + ".tmp.db"
    s = sqlite3.connect(db); d = sqlite3.connect(tmp)
    s.backup(d); d.close(); s.close()
    gz(tmp, dst); os.remove(tmp)
    return os.path.getsize(dst)


def _load(p):
    if not p or not os.path.isfile(p): return None
    try: return json.load(open(p))
    except Exception: return None


def main(argv=None):
    ap = argparse.ArgumentParser(prog="server.almacen")
    sp = ap.add_subparsers(dest="cmd", required=True)
    a = sp.add_parser("check"); a.add_argument("db"); a.add_argument("--prev"); a.add_argument("--out"); a.add_argument("--allow"); a.add_argument("--full", action="store_true")
    b = sp.add_parser("archivar"); b.add_argument("db"); b.add_argument("--dir", required=True); b.add_argument("--dias", type=int, default=30)
    d = sp.add_parser("compactar"); d.add_argument("db"); d.add_argument("--dir", required=True); d.add_argument("--out")
    v = sp.add_parser("verificar"); v.add_argument("path")
    r_ = sp.add_parser("respaldo"); r_.add_argument("db"); r_.add_argument("dst")
    p_ = sp.add_parser("podar"); p_.add_argument("names", nargs="*")
    x = ap.parse_args(argv)
    if x.cmd == "check":
        r = check(x.db, _load(x.prev), _load(x.allow), full=x.full)
        for m in r["avisos"]: print(f"::warning::{m}")
        for m in r["errores"]: print(f"::error::{m}")
        if r["ok"] and x.out: json.dump(r["conteos"], open(x.out, "w"), indent=1, sort_keys=True)
        print(json.dumps(dict(ok=r["ok"], tablas=len(r["conteos"]), picks=r["conteos"].get("picks"), lines=r["conteos"].get("lines"))))
        return 0 if r["ok"] else 1
    if x.cmd == "archivar":
        m = archivar(x.db, x.dir, x.dias)
        print(json.dumps(dict(archivos=m["archivos"], tablas={k: dict(eventos=len(v["eventos"]), filas=v["filas"]) for k, v in m["tablas"].items()})))
        return 0
    if x.cmd == "compactar":
        r = compactar(x.db, x.dir)
        if x.out:
            prev = _load(x.out) or {}
            for k, val in r.items():
                if ":" not in k: prev[k] = prev.get(k, 0) + val
            json.dump(prev, open(x.out, "w"))
        print(json.dumps(r)); return 0
    if x.cmd == "respaldo":
        print(respaldo(x.db, x.dst)); return 0
    if x.cmd == "podar":
        print("\n".join(podar(x.names))); return 0
    if x.cmd == "verificar":
        r = verificar(x.path); print(json.dumps(dict(ok=r["ok"], errores=r["errores"], picks=r["conteos"].get("picks"), lines=r["conteos"].get("lines"))))
        return 0 if r["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
