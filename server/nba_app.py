"""Datos del centro NBA para la app: portada (/api/nba), partido (/api/nba/juego/{eid}) y equipo con todos sus jugadores (/api/nba/equipo/{id}).

Sólo junta lo que ya calculan alineacion, impacto, nba_lab, nba_ausencias y nba_sim. La ficha del jugador se filtra en el teléfono con las filas del
equipo (partido por partido): así cualquier combinación de filtros se cuenta con datos reales y siempre muestra su tamaño de muestra.
"""
from __future__ import annotations

import hashlib
import json
import math
import os
import time
import zlib
from statistics import NormalDist

from . import alineacion as A
from . import history
from . import impacto as I
from . import nba_ausencias as U
from . import nba_lab as L
from . import nba_modelos as N
from . import nba_sim as S
from .nba_reporte import TRI

ABB = {v: k for k, v in TRI.items()}
CAMPOS = ("min", "tit", "cd", "pts", "reb", "ast", "fg3", "stl", "blk", "tov", "fga", "fg3a", "fta", "oreb")
SIMV = f"{S.VERSION}.3"
_ST = dict(ts=0, R=[], reg=0, cal=0)
ppf = NormalDist().inv_cdf


def _lab(n):
    try: return json.load(open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "lab", "resultados", n), encoding="utf-8"))
    except Exception: return None


# ------------------------------------------------------------------ preparación (una vez por corrida)
async def preparar(now=None):
    """Registra, califica y deja listo el análisis de cada partido próximo."""
    now = int(now or time.time())
    if _ST["R"] and now - _ST["ts"] < 600: return _ST
    x = await I.contexto(now); H = x["H"]; R = []; err = []; Q = L._lineas([str(g["id"]) for g in x["juegos"]])
    for g in x["juegos"]:
        try:
            r = L.analizar(H, g, x["planteles"], Q.get(str(g["id"]), []), now, (x.get("oficial") or {}).get(str(g["id"])))
            if r and r["start_ts"] > now: R.append((g, r))
        except Exception as e: err.append(f"{g.get('id')}: {type(e).__name__}")
    _ST.update(ts=now, H=H, R=R, planteles=x["planteles"], oficial=x.get("oficial") or {}, reporte=x.get("reporte") or {}, err=err, cal=L.calificar(H, now), reg=L.registrar(H, [r for _, r in R], now)); return _ST


# ------------------------------------------------------------------ simulación con caché: sólo se repite si cambió algo que la mueve
def _cache(k, firma, f):
    with history._lock:
        c = history._open()
        if c is not None:
            c.execute("CREATE TABLE IF NOT EXISTS nba_sim_cache(eid TEXT PRIMARY KEY, firma TEXT, v BLOB, ts INTEGER)"); q = c.execute("SELECT firma, v FROM nba_sim_cache WHERE eid=?", (k,)).fetchone()
            if q and q[0] == firma: return json.loads(zlib.decompress(q[1]))
    v = f()
    if c is not None:
        with history._lock:
            c = history._open(); c.execute("INSERT OR REPLACE INTO nba_sim_cache VALUES(?,?,?,?)", (k, firma, zlib.compress(json.dumps(v, ensure_ascii=False).encode()), int(time.time()))); c.execute("DELETE FROM nba_sim_cache WHERE ts<?", (int(time.time()) - 4 * 86400,)); c.commit()
    return v


def ancla(r):
    """Margen y total con que se centra la simulación: Pinnacle si hay precio (es lo que mejor predice); si no, el modelo."""
    m = r["mercado"]; P = S.params()["partido"]; q = lambda p: ppf(min(max(p, .02), .98))
    if m.get("hcp") is not None and m.get("total") is not None: return -m["hcp"] + 13.8 * q(m["p_hcp"] or .5), m["total"] + 18.5 * q(m["p_mas"] or .5), "Pinnacle"
    return r["preds"][L.PROPIO][1], r["total"][0], "modelo"


def _hist(v, lo=0):
    """Cuántas de cada 10,000 simulaciones caen en cada entero desde `lo`: con esto el teléfono calcula cualquier línea."""
    import numpy as np
    v = np.asarray(v, int) - lo; return [int(x) for x in np.rint(np.bincount(np.maximum(v, 0)) * 1e4 / max(len(v), 1))] if len(v) else []


def simulacion(H, g, r, planteles):
    mar, tot, de = ancla(r); eq, lin = {}, I._pinnacle(r["eid"]); nom = {}
    for l, t, o in (("h", r["h"], r["a"]), ("a", r["a"], r["h"])):
        Rr = U.rotacion(H, t, o, r["start_ts"], l == "h", r["_Z"][t]); eq[l] = []
        for p, (x, q) in Rr.items():
            nom[p] = (H.nombre.get(p) or (planteles.get(t) or {}).get(p) or p, t); eq[l].append(dict(id=p, min=q["minutos"], sd=x["min_sd"], entra=S.entra(H, p, t, r["start_ts"]), p_juega=1 - r["_q"].get(p, 0.0), stats={s: (v["mu"], v["r"]) for s, v in q["stats"].items() if s != "pra"}))
    firma = hashlib.sha1(json.dumps([SIMV, round(mar, 1), round(tot, 1), [[j["id"], round(j["min"], 1), round(j["p_juega"], 2), round(j["entra"], 2)] for l in eq.values() for j in l], sorted((str(k), v["line"], round(v["p"], 3)) for k, v in lin.items())]).encode()).hexdigest()

    def f():
        z = S.simular(mar, tot, {l: v for l, v in eq.items() if len(v) >= 7} or None, seed=int(r["eid"]) % 10 ** 6); P = z["partido"]; rd = lambda d: {k: round(float(v), 2) for k, v in d.items()} if d else None; J = []
        for p, s in z["jugadores"].items():
            res = {k: rd(S.resumen(s[k])) for k in ("min", "pts", "reb", "ast", "fg3", "pra", "stl", "blk", "tov", "fga")}
            if not res["min"] or res["min"]["media"] < 12: continue
            pr = []
            for k in ("pts", "reb", "ast", "fg3", "pra", "stl", "blk", "tov"):
                q = lin.get((p, k))
                if q: m = S.pmas(s[k], q["line"]); pr.append(dict(k=k, linea=q["line"], mas=round(m[0], 3), menos=round(m[1], 3), empate=round(m[2], 3), pin=round(q["p"], 3), over=q["over"], under=q["under"]))
            J.append(dict(id=p, nombre=nom[p][0], equipo=nom[p][1], dist={k: _hist(s[k][s["min"] >= 0]) for k in ("pts", "reb", "ast", "fg3", "pra")}, juega=round(float((s["min"] >= 0).mean()), 3), res=res, dd=round(S.pmas(s["dd"], .5)[0], 3), td=round(S.pmas(s["td"], .5)[0], 3), props=pr))
        J.sort(key=lambda j: -j["res"]["min"]["media"]); m, t = P["h"] - P["a"], P["h"] + P["a"]; mk = r["mercado"]
        return dict(version=S.VERSION, n=z["n"], error=z["error"], ancla=de, margen=rd(S.resumen_simple(m)), total=rd(S.resumen_simple(t)), h=rd(S.resumen_simple(P["h"])), a=rd(S.resumen_simple(P["a"])), dist=dict(margen=[int(m.min()), _hist(m, int(m.min()))], total=[int(t.min()), _hist(t, int(t.min()))], h=[int(P["h"].min()), _hist(P["h"], int(P["h"].min()))], a=[int(P["a"].min()), _hist(P["a"], int(P["a"].min()))]), mercados=S.mercados(P, dict(hcp=mk.get("hcp"), total=mk.get("total"))), jugadores=J)
    return _cache(r["eid"], firma, f)


def _similar(cuota):
    """Qué pasó en la prueba con apuestas de la mezcla en el mismo rango de cuota."""
    for k, u in ((_lab("nba_motor.json") or {}).get("por_cuota") or {}).items():
        a, *b = k.replace(" o más", "").split("–")
        if cuota and float(a) <= round(cuota, 2) <= (float(b[0]) if b else 1e9): return dict(rango=k, **u)
    return None


def revisados(H, n=20):
    """Los últimos partidos ya calificados del laboratorio, con sus hechos: ganados y perdidos se revisan igual."""
    F = {}
    for f in I._q("SELECT * FROM nba_lab WHERE graded_at IS NOT NULL ORDER BY start_ts DESC, eid, n LIMIT 400"): F[f["eid"]] = f
    out = []
    for f in sorted(F.values(), key=lambda f: -f["start_ts"])[:n]:
        p, m = json.loads(f["preds"]), json.loads(f["mercado"]); q = p[L.PROPIO][0]
        out.append(dict(eid=f["eid"], ts=f["start_ts"], h=ABB.get(f["h"]), a=ABB.get(f["a"]), margen=f["margen"], total=f["total"], p=q, mu=p[L.PROPIO][1], pin=m.get("pin"), acierto=(q > .5) == (f["margen"] > 0), hechos=[[L.CAUSAS[c][0], L.CAUSAS[c][1], d] for c, d in json.loads(f["hechos"] or "[]") if c in L.CAUSAS]))
    return out


# ------------------------------------------------------------------ partido
def _of(Z, planteles, H, t):
    return sorted([dict(id=p, nombre=x["nombre"].replace("- ", "-"), estado=x["estado"], razon=x["razon"], motivo=x["motivo"], cambios=[[a, b] for a, b in x["historia"]][-5:]) for p, x in Z["oficial"].items()], key=lambda d: ("out doubtful questionable probable available retirado".split().index(d["estado"]), d["nombre"]))


def juego(st, eid):
    g, r = next(((g, r) for g, r in st["R"] if r["eid"] == str(eid)), (None, None))
    if not r: return None
    H, ts = st["H"], r["start_ts"]; E = []
    for l, t, o in (("home", r["h"], r["a"]), ("away", r["a"], r["h"])):
        Z = r["_Z"][t]; R = U.rotacion(H, t, o, ts, l == "home", Z); m, libre = U.suma240(H, R, t, ts); nom = lambda p: H.nombre.get(p) or (st["planteles"].get(t) or {}).get(p) or p
        im = [p for p in Z["fuera"] | Z["duda"] if (H.papel(p, ts) or {"min": 0})["min"] >= U.MIN_ROT and H.equipo_de(p) == t and (p in Z["lesiones"] or p in Z["oficial"])]
        ef = [e for p in sorted(im, key=lambda p: -H.papel(p, ts)["min"])[:6] if (e := U.efecto(H, p, t, o, ts, l == "home", Z, R))]
        for e in ef: e.update(estado=(Z["lesiones"].get(e["id"]) or {}).get("status") or "Out", detalle=(Z["lesiones"].get(e["id"]) or {}).get("detail"), nombre=I._nom(H, e["id"], Z))
        ju = [z for z in H.eq.get(t, []) if z[0] < ts]; ult = H.box.get((t, ju[-1][1]), {}) if ju else {}
        E.append(dict(id=t, abbr=g[l].get("abbr") or ABB.get(t), nombre=g[l].get("name"), local=l == "home", confirmada=Z["confirmada"], quinteto=[dict(id=p, nombre=nom(p), fuera=not Z["titulares"] and p in Z["fuera"]) for p in (sorted(Z["titulares"]) if Z["titulares"] else [p for p, b in ult.items() if b["tit"]])], entregado=Z["entregado"], reporte_ts=Z["reporte_ts"],
                      reporte=_of(Z, st["planteles"], H, t), rotacion=[dict(id=p, nombre=nom(p), min=round(m[p], 1), si_juega=round(R[p][1]["minutos"], 1), antes=round(R[p][0]["mu_min"], 1), sd=round(R[p][0]["min_sd"], 1), tit=round(100 * R[p][0]["tit_w"]), entra=round(S.entra(H, p, t, ts), 2), duda=p in Z["duda"], pts=round(R[p][1]["stats"]["pts"]["mu"], 1), reb=round(R[p][1]["stats"]["reb"]["mu"], 1), ast=round(R[p][1]["stats"]["ast"]["mu"], 1), n=R[p][0]["n_prev"]) for p in sorted(m, key=lambda p: -m[p]) if m[p] >= 1],
                      sin_asignar=round(libre, 1), ausencias=ef, quintetos=U.quintetos(H, t, ts), b2b=bool(r["variables"]["b2b_h" if l == "home" else "b2b_a"])))
    inv = [f"Que se confirme si juega {j['nombre']}" for j in r["impacto"] if j["id"] in r["insumos"][j["equipo"]]["duda"]] + [f"Que cambie el quinteto de {e['abbr']} (aún sin confirmar)" for e in E if not e["confirmada"]] + [f"Que {e['abbr']} entregue su reporte oficial" for e in E if not e["entregado"]] + ["Que la cuota baje de la que se usó aquí"]
    lec = dict(r["lectura"], invalida=inv if r["lectura"].get("lado") else [], similar=_similar(r["lectura"].get("cuota")))
    vs = [dict(n=f["n"], ts=f["ts"], motivo=json.loads(f["motivo"]), p=json.loads(f["preds"])[L.PROPIO][0], pin=json.loads(f["mercado"]).get("pin"), estado=json.loads(f["lectura"]).get("estado")) for f in I._q("SELECT n,ts,motivo,preds,mercado,lectura FROM nba_lab WHERE eid=? ORDER BY n", (r["eid"],))]
    try: sim = simulacion(H, g, r, st["planteles"])
    except Exception as e: sim = dict(error_sim=type(e).__name__)
    return dict(eid=r["eid"], inicio=ts, ts=r["ts"], version=N.VERSION, equipos=E, modelos=[dict(id=k, nombre=N.NOMBRES[k], p=v[0], mu=v[1], mercado=k in N.MERCADO) for k, v in r["preds"].items()], faltan=[N.NOMBRES[k] for k in N.NOMBRES if k not in r["preds"]], total=r["total"], mercado=r["mercado"], escenarios=r["escenarios"],
                impacto=r["impacto"], lectura=lec, variables=r["variables"], versiones=vs, sim=sim)


# ------------------------------------------------------------------ equipo y jugadores
def equipo(st, t):
    """Partidos de la temporada actual y la anterior con la línea de cada jugador del plantel. Las filas de otro equipo van con su propio partido."""
    H = st["H"]; J = [p for p in {p for (q, p) in H.pos if q == t} | set(st["planteles"].get(t) or {}) if H.equipo_de(p) == t]; P, ix = [], {}

    def par(q, e):
        if (q, e) not in ix:
            g = next(g for g in H.eq[q] if g[1] == e); a, b = (sum(r["pts"] for r in H.box.get(k, {}).values()) for k in ((q, e), (g[3], e))); ix[(q, e)] = len(P); P.append([e, g[0], g[2], q, g[3], g[4], a, b])
        return ix[(q, e)]
    for g in H.eq.get(t, []): par(t, g[1])
    filas = {p: [[par(r["team"], r["eid"]), *(r[c] for c in CAMPOS)] for r in sorted((b[p] for b in H.box.values() if p in b), key=lambda r: r["ts"])] for p in J}; prox = next(((g, r) for g, r in st["R"] if t in (r["h"], r["a"])), None); lin = I._pinnacle(prox[1]["eid"]) if prox else {}
    todos = {p for (q, p) in H.pos if q == t}; n = lambda p: H.nombre.get(p) or (st["planteles"].get(t) or {}).get(p) or p
    # quién estuvo en cada partido del equipo (para «con» y «sin»): sólo quienes han sido de rotación
    rot = [p for p in todos if sum(1 for r in H.jug.get(p, []) if r["team"] == t and r["min"] >= 12) >= 5]; est = {p: "".join({"jugo": "1", "banca": "0", "fuera": "x"}[H.estado(t, g[1], p)] for g in H.eq.get(t, [])) for p in rot}
    return dict(id=t, abbr=ABB.get(t), ts=st["ts"], campos=["i", *CAMPOS], partidos=P, propios=len(H.eq.get(t, [])), temporada=H.temp, jugadores={p: dict(nombre=n(p), pos=H.pos.get((t, p)), filas=f) for p, f in filas.items() if f}, companeros=[dict(id=p, nombre=n(p), activo=H.equipo_de(p) == t, est=est[p]) for p in sorted(rot, key=lambda p: -sum(r["min"] for r in H.jug[p] if r["team"] == t))],
                proximo=dict(eid=prox[1]["eid"], inicio=prox[1]["start_ts"], rival=prox[1]["a"] if t == prox[1]["h"] else prox[1]["h"], local=t == prox[1]["h"]) if prox else None, lineas={f"{p}:{k}": [v["line"], round(v["p"], 4)] for (p, k), v in lin.items() if p in filas})


# ------------------------------------------------------------------ calidad de datos
def calidad(st, now):
    H = st["H"]; ch = []; add = lambda k, t, ok, d: ch.append(dict(k=k, t=t, ok=ok, d=d)); act = [(t, e, b) for (t, e), b in H.box.items() if next(iter(b.values()))["temp"] == H.temp]
    r = st["reporte"]; v = max((x["ts"] for x in st["oficial"].values()), default=None); add("reporte", "Reporte oficial de lesiones", "ok" if v and now - v < 6 * 3600 else "aviso" if v else "falla", f"Publicado hace {(now - v) / 3600:.1f} h" if v else (r.get("error") or "Sin reporte vigente") + ". Se usa ESPN")
    h = (now - H.hasta) / 3600 if H.hasta else None; add("box", "Último partido guardado", "ok" if h is not None and h < 72 else "aviso", f"Empezó hace {h:.0f} h; {len({e for _, e, _ in act})} partidos esta temporada" if h is not None else "Sin partidos")
    mal = [(t, e) for t, e, b in act if not 230 <= sum(x["min"] for x in b.values()) <= 320]; add("minutos", "Los minutos de cada equipo suman 240 o más", "ok" if not mal else "aviso", f"{len(act) - len(mal)} de {len(act)} bien")
    q5 = [1 for _, _, b in act if sum(x["tit"] for x in b.values()) != 5]; add("titulares", "Cinco titulares por equipo", "ok" if not q5 else "aviso", f"{len(act) - len(q5)} de {len(act)} bien")
    par = {}; [par.setdefault(e, set()).add(t) for t, e, _ in act]; im = [e for e, s in par.items() if len(s) != 2]; add("pares", "Cada partido con sus dos equipos", "ok" if not im else "falla", f"{len(par) - len(im)} de {len(par)} bien")
    n = [len(rr["mercado"]) and rr["mercado"].get("pin") for _, rr in st["R"]]; add("pinnacle", "Precio de Pinnacle en los próximos partidos", "ok" if n and all(n) else "aviso", f"{sum(1 for x in n if x)} de {len(n)}" if n else "Sin partidos próximos")
    if st.get("err"): add("errores", "Partidos que no se pudieron analizar", "falla", "; ".join(st["err"][:4]))
    return ch


FUENTES = [dict(n="Reporte oficial de la NBA (PDF)", u="Lesiones, descanso, G League, suspensiones", e="en uso"), dict(n="ESPN", u="Marcadores, boxscores, plantel, lesiones de respaldo", e="en uso"), dict(n="SportsDataverse (CC-BY-4.0)", u="Historial 2013-14 a 2026-27 para entrenar", e="en uso"),
           dict(n="stats.nba.com (nba_api)", u="25 endpoints probados desde GitHub", e="bloqueada", d="No responde a servidores en la nube: 25 de 25 sin respuesta"), dict(n="cdn.nba.com (nba_api.live)", u="Boxscore y jugada por jugada en vivo", e="no se usa", d="Rechaza (403) a un cliente que se identifica; sólo contesta si uno se hace pasar por navegador")]


def portada(st, now=None):
    now = int(now or time.time()); H = st["H"]; m = L.motor(H); T = [t for t in ABB if t in m.eq and len(m.eq[t].margen) >= 5]; li = m.liga; ew = lambda t, k: m.eq[t].ew.get(k, (li[k.split("_")[0]], 0))[0]; rk = lambda f, rev: {t: i + 1 for i, t in enumerate(sorted(T, key=f, reverse=rev))}
    ro, rd, rr, rf = rk(lambda t: ew(t, "ort"), True), rk(lambda t: ew(t, "ort_c"), False), rk(lambda t: ew(t, "ritmo"), True), rk(lambda t: m.eq[t].k_m, True); EQ = []
    for t in T:
        g = [z for z in H.eq.get(t, []) if z[2] == H.temp]; w = sum(sum(r["pts"] for r in H.box[(t, z[1])].values()) > sum(r["pts"] for r in H.box.get((z[3], z[1]), {}).values()) for z in g)
        EQ.append(dict(id=t, abbr=ABB[t], g=w, p=len(g) - w, ataque=round(ew(t, "ort"), 1), defensa=round(ew(t, "ort_c"), 1), ritmo=round(ew(t, "ritmo"), 1), fuerza=round(m.eq[t].k_m, 1), elo=round(m.eq[t].elo), r=[ro[t], rd[t], rr[t], rf[t]]))
    P = [dict(eid=r["eid"], inicio=r["start_ts"], h=ABB[r["h"]], a=ABB[r["a"]], hn=g["home"].get("name"), an=g["away"].get("name"), p=r["preds"][L.PROPIO][0], mu=r["preds"][L.PROPIO][1], pin=r["mercado"].get("pin"), estado=r["lectura"]["estado"], bajas=[len(r["insumos"][t]["fuera"]) for t in (r["h"], r["a"])], dudas=[len(r["insumos"][t]["duda"]) for t in (r["h"], r["a"])], confirmada=[bool(r["insumos"][t]["titulares"]) for t in (r["h"], r["a"])], entregado=[r["insumos"][t]["entregado"] for t in (r["h"], r["a"])]) for g, r in sorted(st["R"], key=lambda k: k[1]["start_ts"])]
    Jj = []
    for p, u in H.ult.items():
        h = [x for x in H.jug.get(p, []) if x["temp"] == H.temp][-10:]
        if len(h) >= 3 and now - u["ts"] < 45 * 86400: Jj.append([p, H.nombre[p], u["team"], u["g3"], *(round(sum(x[k] for x in h) / len(h), 1) for k in ("min", "pts", "reb", "ast"))])
    LS, vis = [], set()
    for g, r in sorted(st["R"], key=lambda k: k[1]["start_ts"]):
        for t in (r["h"], r["a"]):
            if t in vis: continue
            vis.add(t); Z = r["_Z"][t]; f = []
            for p, x in Z["lesiones"].items():
                if x.get("bucket") == "prob" and x.get("status") == "Available": continue
                o = Z["oficial"].get(p); pp = H.papel(p, r["start_ts"]); f.append(dict(id=p, nombre=x.get("name") or H.nombre.get(p), estado=x.get("status"), detalle=x.get("detail"), motivo=(o or {}).get("motivo"), min=round(pp["min"], 1) if pp else None, pts=round(pp["pts"], 1) if pp else None, oficial=bool(o), cambios=[[a, b] for a, b in o["historia"]][-4:] if o else None))
            f.sort(key=lambda d: -(d["min"] or 0)); LS.append(dict(equipo=t, abbr=ABB[t], eid=r["eid"], inicio=r["start_ts"], entregado=Z["entregado"], reporte_ts=Z["reporte_ts"], jugadores=f))
    lab = _lab("nba_motor.json")
    return dict(ts=st["ts"], temporada=H.temp, version=N.VERSION, partidos=P, equipos=sorted(EQ, key=lambda e: e["r"][3]), jugadores=sorted(Jj, key=lambda j: -j[4]), lesiones=LS, nombres=N.NOMBRES, mercado=list(N.MERCADO), vivo=L.evaluar(), lab=lab, revisados=revisados(H), calidad=calidad(st, now), fuentes=FUENTES, reporte={k: st["reporte"].get(k) for k in ("ok", "archivo", "error", "nuevos")}, registro=dict(nuevas=st["reg"], calificadas=st["cal"]))
