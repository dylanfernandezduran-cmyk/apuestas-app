"""Laboratorio NRNM · Experimento 33 · 2) qué se sabía de cada jugador ~45 min antes de cada partido (reporte oficial de la NBA).

Uso: python lab/nba_reportes.py CARPETA_BOX CARPETA_PDF SALIDA.parquet [segundos_máx]
Baja una sola vez cada PDF que hace falta (2025-26 y 2026-27) y lo lee con server/nba_reporte.py. Si se corta, sigue donde iba.
Salida: una fila por jugador reportado con el ÚLTIMO estado publicado antes de su partido y si al final jugó. Con eso se mide cuánto vale cada estado.
"""
from __future__ import annotations

import os, sys, time, urllib.error, urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from lab.nba_modelos_datos import filas
from server import nba_reporte as R

NUEVO = datetime(2025, 12, 22, tzinfo=R.ET)


def bajar(carp, dia, h):
    f = os.path.join(carp, f"{dia}_{h}.pdf")
    if os.path.exists(f): b = open(f, "rb").read(); return b or None
    try: b = urllib.request.urlopen(urllib.request.Request(R.URL.format(dia, h), headers={"User-Agent": "nrnm-lab/1.0"}), timeout=20).read()
    except urllib.error.HTTPError as e:
        if e.code == 403: open(f, "wb").close()
        return None
    except Exception: return None
    open(f, "wb").write(b); return b


def previo(carp, ts):
    """El último reporte publicado al menos 45 min antes del inicio."""
    t = datetime.fromtimestamp(ts, R.ET) - timedelta(minutes=45); t = t.replace(minute=t.minute // 30 * 30, second=0, microsecond=0)
    for _ in range(9):
        hs = [t.strftime("%I_%M%p")] if t >= NUEVO else ([t.strftime("%I%p")] if t.minute == 0 else [])
        for h in hs:
            b = bajar(carp, t.strftime("%Y-%m-%d"), h)
            if b:
                try: return R.leer(b)
                except Exception: pass
        t -= timedelta(minutes=30)
    return None


def main(d, carp, sal, tope=3000):
    os.makedirs(carp, exist_ok=True); t0 = time.time(); X = pd.concat([filas(d, 2026), filas(d, 2027)]); X = X[X.tipo == 2]
    P = X.groupby("eid").agg(ts=("ts", "first")).reset_index(); P["cubo"] = P.ts // 1800; cubos = sorted(P.cubo.unique()); rep = {}
    def f(q): return q, (previo(carp, int(q) * 1800) if time.time() - t0 < tope else None)
    with ThreadPoolExecutor(4) as ex:
        for q, r in ex.map(f, cubos): rep[q] = r
    out = []; inv = {v: k for k, v in R.TRI.items()}
    for eid, g in X.groupby("eid"):
        r0 = g.iloc[0]; r = rep.get(r0.ts // 1800); h = g[g["loc"] == 1].team.iloc[0]; a = g[g["loc"] == 0].team.iloc[0]
        if not r: continue
        par, fe = f"{inv[a]}@{inv[h]}", datetime.fromtimestamp(r0.ts, R.ET).strftime("%Y-%m-%d"); jug = {R.norm(n): (p, m, t) for n, p, m, t in zip(g.nombre, g.pid, g["min"], g.team)}
        pend = {e for f_, p, e in r["sin_entregar"] if p == par and f_ == fe}
        for t in (h, a): out.append(dict(eid=eid, ts=r0.ts, temp=r0.temp, equipo=t, clave="", nombre="", pid="", estado="sin_entregar" if t in pend else "entregado", motivo="", min=0, antes=r0.ts - r["ts"]))
        for z in r["filas"]:
            if z["partido"] == par and z["fecha"] == fe:
                k = R.norm(z["nombre"]); j = jug.get(k); out.append(dict(eid=eid, ts=r0.ts, temp=r0.temp, equipo=z["equipo"], clave=k, nombre=z["nombre"], pid=j[0] if j else "", estado=z["estado"], motivo=z["motivo"], min=int(j[1]) if j else 0, antes=r0.ts - r["ts"]))
    o = pd.DataFrame(out); o.to_parquet(sal); j = o[o.clave != ""]
    print("partidos con reporte", o.eid.nunique(), "de", X.eid.nunique(), "· archivos", sum(1 for f in os.listdir(carp)), "·", round(time.time() - t0), "s")
    print(j.assign(jugo=j["min"] > 0).groupby(["temp", "estado"]).jugo.agg(["size", "mean"]).round(3)); print(o[o.clave == ""].groupby(["temp", "estado"]).size())


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2], sys.argv[3], float(sys.argv[4]) if len(sys.argv) > 4 else 3000)
