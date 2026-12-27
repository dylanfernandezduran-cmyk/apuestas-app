"""Laboratorio NBA en vivo: los 24 modelos de nba-v1 se registran ANTES de cada partido, junto al precio de Pinnacle de ese momento, y se califican solos.

  correr()     por cada partido próximo: situación (reporte oficial + ESPN), variables, 24 probabilidades, escenarios de lesiones y simulación
  nba_lab      una fila por versión. La n=1 es la original y nunca cambia; si cambia quién juega, quién está en duda o el historial, se AGREGA otra
  calificar()  resultado real (li_box) + autopsia: hechos comprobables en aciertos y fallos por igual
  evaluar()    cada modelo contra Pinnacle en los mismos partidos y a la misma hora, con intervalo por jornada
Estados: EXPERIMENTAL (hay diferencia con el precio, pero el modelo no le gana al mercado: no es recomendación), ESPERAR CONFIRMACIÓN (la lectura cambia
según juegue o no alguien en duda), EN OBSERVACIÓN (el modelo coincide con el mercado) y PASS (faltan datos o no hay cuota de 1.60 o más). Ningún estado de
aquí llega a la pantalla de picks: el dictamen oficial sigue siendo el de siempre.
"""
from __future__ import annotations

import json
import math
import time
from datetime import datetime, timezone

from . import alineacion as A
from . import history
from . import impacto as I
from . import nba_ausencias as U
from . import nba_modelos as N
from . import nba_motor as M
from . import nba_sim as S
from .nba_reporte import P_NO, fecha_et

HORAS = 36                       # se registra desde 36 h antes
CUOTA_MIN = 1.60
VENTAJA = .03                    # misma ventaja mínima que la prueba del laboratorio
PROPIO = "M23"                   # la mezcla de los deportivos: la que se usa para leer escenarios
FUERTE = 20                      # minutos para contar como jugador importante
VIEJO_H = 8                      # un reporte con más horas que esto antes del partido es dato viejo
NO_CASA = ("pin", "an15", "an30", "an75")        # an75 (BetMGM) publica lados cruzados: no entra al consenso

lg = lambda p: math.log(p / (1 - p))


def _c():
    c = history._open()
    if c is None: return None
    c.execute("CREATE TABLE IF NOT EXISTS nba_lab(eid TEXT, n INTEGER, ts INTEGER, start_ts INTEGER, h TEXT, a TEXT, version TEXT, motivo TEXT, insumos TEXT, preds TEXT, mercado TEXT, lectura TEXT, margen INTEGER, total INTEGER, "
              "graded_at INTEGER, hechos TEXT, PRIMARY KEY(eid, n))")
    c.execute("CREATE INDEX IF NOT EXISTS ix_nba_lab ON nba_lab(start_ts)"); return c


# ------------------------------------------------------------------ estado del motor (junio de 2026 + partidos de esta temporada)
_MOT = dict(k=None, m=None)


def motor(H):
    k = (id(H), H.hasta)
    if _MOT["k"] == k: return _MOT["m"]
    m = M.Motor.importa(N.modelos()["estado"]); corte = N.modelos()["estado"]["bay"][-1][0]; J = {}
    for (t, e), b in H.box.items():
        r = next(iter(b.values()))
        if r["ts"] > corte: J.setdefault((r["ts"], e), []).extend(b.values())
    for q in sorted(J): m.suma(J[q])
    _MOT.update(k=k, m=m); return m


# ------------------------------------------------------------------ mercado
def _imp(o): return -o / (100 - o) if o < 0 else 100 / (o + 100)
def _dec(o): return 1 + (o / 100 if o > 0 else 100 / -o)


def mercado(L, hasta):
    """L: filas de `lines` del partido (ts, book, market, side, line, price) en orden. → precios vigentes en `hasta`, sin margen. Un precio nunca se mezcla con otro de más de 6 h."""
    V, P0 = {}, {}
    for ts, b, mk, sd, ln, pr in L:
        if ts > hasta or pr is None: continue
        V.setdefault((b, mk), {})[sd] = (ts, ln, pr)
        q = V[(b, mk)]
        if b == "pin" and mk == "ml" and len(q) == 2 and "ap" not in P0: x, y = _imp(q["home"][2]), _imp(q["away"][2]); P0["ap"] = x / (x + y)
    nv = lambda q, a, b: None if not q or a not in q or b not in q or abs(q[a][0] - q[b][0]) > 6 * 3600 else _imp(q[a][2]) / (_imp(q[a][2]) + _imp(q[b][2]))
    casas = {b: p for (b, mk), q in V.items() if mk == "ml" and b not in NO_CASA and (p := nv(q, "home", "away"))}; v = sorted(casas.values()); r = dict(pin=nv(V.get(("pin", "ml")), "home", "away"), apertura=P0.get("ap"))
    r["consenso"] = (v[(len(v) - 1) // 2] + v[len(v) // 2]) / 2 if len(v) >= 3 else None; r["casas"] = len(v)
    s, t = V.get(("pin", "spread")) or {}, V.get(("pin", "total")) or {}; r["hcp"] = s["home"][1] if "home" in s else None; r["total"] = t["over"][1] if "over" in t else None; r["p_hcp"], r["p_mas"] = nv(s, "home", "away"), nv(t, "over", "under")
    for lado in ("home", "away"):                                        # mejor cuota vigente en una casa (nunca Pinnacle ni consensos)
        o = [(_dec(q[lado][2]), b, q[lado][0]) for (b, mk), q in V.items() if mk == "ml" and b not in NO_CASA and lado in q and hasta - q[lado][0] < 12 * 3600]
        o = [x for x in o if r["pin"] is None or x[0] * (r["pin"] if lado == "home" else 1 - r["pin"]) < 1.12]      # más de 12 % sobre el precio justo = momio cruzado o viejo
        r["mejor_" + lado] = max(o) if o else None
    return {k: (round(v, 4) if isinstance(v, float) else v) for k, v in r.items()}


def _lineas(eids):
    out = {}
    for i in range(0, len(eids), 200):
        q = eids[i:i + 200]
        for r in I._q(f"SELECT eid,ts,book,market,side,line,price FROM lines WHERE league='nba' AND market IN ('ml','spread','total') AND eid IN ({','.join('?' * len(q))}) ORDER BY ts", tuple(q)): out.setdefault(r["eid"], []).append((r["ts"], r["book"], r["market"], r["side"], r["line"], r["price"]))
    return out


# ------------------------------------------------------------------ situación → probabilidad de no jugar
def p_no(H, team, S_, plantel):
    """{pid: probabilidad de NO jugar}. Oficial si existe (frecuencia real por estado); si no, ESPN. Quien ya no está en el plantel no juega."""
    q = {p: 1.0 for p in S_["fuera"]} | {p: P_NO["questionable"] for p in S_["duda"]}
    q.update({p: P_NO[x["estado"]] for p, x in S_["oficial"].items()})
    if plantel: q.update({p: 1.0 for (t, p) in H.pos if t == team and p not in plantel})
    return q | {p: 0.0 for p in S_["titulares"] or ()}


def _num(r): return {k: [round(v["p"], 4), None if v["mu"] is None else round(v["mu"], 2)] for k, v in r.items()}


def analizar(H, g, planteles, L, now, oficial=None):
    """Un partido próximo → dict con todo lo necesario para registrar y publicar. None si no hay historial suficiente."""
    from .data import parse_dt
    ts = int(parse_dt(g["date"]).timestamp()); eid = str(g["id"]); h, a = str(g["home"]["id"]), str(g["away"]["id"]); m = motor(H)
    if not (h.isdigit() and a.isdigit() and int(h) <= 30 and int(a) <= 30): return None
    Z = {t: I.situacion(H, t, eid, ts, planteles.get(t), oficial=oficial) for t in (h, a)}; q = {}
    for t in (h, a): q.update(p_no(H, t, Z[t], planteles.get(t)))
    x = m.variables(h, a, ts, fuera=q)
    if x is None: return None
    mk = mercado(L, now); preds = N.predecir(x, mk); tot, sdt = N.total(x); preds["M21"] = N.monte_carlo(preds["M06"]["mu"], tot, int(eid) % 10 ** 6); preds = dict(sorted(preds.items())); preds_n = _num(preds); esc = []
    # escenarios: cada jugador importante en duda, juegue o no
    dud = sorted([(p, t) for t in (h, a) for p in Z[t]["duda"] if (H.papel(p, ts) or {"min": 0})["min"] >= U.MIN_ROT], key=lambda k: -H.papel(k[0], ts)["min"])[:6]
    def con(cambio): y = m.variables(h, a, ts, fuera={**q, **cambio}); r = N.predecir(y)[PROPIO]; return dict(p=round(r["p"], 4), mu=round(r["mu"], 1), total=round(N.total(y)[0], 1))
    if dud: esc = [dict(k="A", t="Juegan todos los que están en duda", **con({p: 0.0 for p, _ in dud})), dict(k="B", t="No juega ninguno de los que están en duda", **con({p: 1.0 for p, _ in dud})), dict(k="C", t="Promedio según su estado publicado", p=preds_n[PROPIO][0], mu=round(preds[PROPIO]["mu"], 1), total=round(tot, 1))]
    ind = [dict(id=p, equipo=t, nombre=I._nom(H, p, Z[t]), estado=(Z[t]["lesiones"].get(p) or {}).get("status"), min=round(H.papel(p, ts)["min"], 1), juega=con({p: 0.0}), falta=con({p: 1.0})) for p, t in dud]
    # impacto de cada baja ya conocida: cuánto cambiaría el margen si jugara
    baj = sorted([(p, t) for t in (h, a) for p in Z[t]["fuera"] if (H.papel(p, ts) or {"min": 0})["min"] >= FUERTE and (H.equipo_de(p) == t) and (p in Z[t]["lesiones"])], key=lambda k: -H.papel(k[0], ts)["min"])[:8]
    ind += [dict(id=p, equipo=t, nombre=I._nom(H, p, Z[t]), estado=(Z[t]["lesiones"].get(p) or {}).get("status") or "Out", min=round(H.papel(p, ts)["min"], 1), juega=con({p: 0.0}), falta=dict(p=preds_n[PROPIO][0], mu=round(preds[PROPIO]["mu"], 1), total=round(tot, 1))) for p, t in baj]
    lec = lectura(preds, mk, esc, Z, now, ts); r3 = lambda v: round(v, 3); rot = lambda s, t: sorted(p for p in s if (H.papel(p, ts) or {"min": 0})["min"] >= U.MIN_ROT and H.equipo_de(p) == t)      # sólo los de hoy: un traspasado no es una baja
    # «baja» = sigue en el plantel (o en el reporte) y no juega. Quien ya no es del equipo tampoco juega, pero va aparte: no es una baja
    es = lambda t, p: not planteles.get(t) or p in planteles[t] or p in Z[t]["lesiones"]; F = {t: rot(Z[t]["fuera"], t) for t in (h, a)}
    ins = {t: dict(fuera=[p for p in F[t] if es(t, p)], ya_no=[p for p in F[t] if not es(t, p)], duda=rot(Z[t]["duda"], t), titulares=sorted(Z[t]["titulares"]) if Z[t]["titulares"] else None, reporte=Z[t]["reporte_ts"], entregado=Z[t]["entregado"], ultimo=Z[t]["ultimo"][1] if Z[t]["ultimo"] else None) for t in (h, a)}
    var = {k: r3(x[k]) for k in ("elo_d", "kal_d", "bay_d", "net_d", "talento_d", "vmin_d", "vval_d", "desc_d", "b2b_h", "b2b_a", "viaje_a", "huso_a", "altura", "casa_d", "l10_d", "cont_d", "tit_d")}
    return dict(eid=eid, ts=now, start_ts=ts, h=h, a=a, preds=preds_n, total=[round(tot, 1), round(sdt, 1)], mercado=mk, escenarios=esc, impacto=ind, lectura=lec, insumos=ins, variables=var, _Z=Z, _q=q)


def lectura(preds, mk, esc, Z, now, ts):
    """Qué dice el modelo contra el precio. No es una recomendación: ningún modelo propio le gana al mercado todavía."""
    p = preds[PROPIO]["p"]
    if mk.get("pin") is None: return dict(estado="PASS", motivo="Sin precio de Pinnacle para comparar")
    lados = [(q * o[0] - 1, lado, o[0], o[1], q) for lado, q in (("home", p), ("away", 1 - p)) if (o := mk.get("mejor_" + lado)) and o[0] >= CUOTA_MIN]
    if not lados: return dict(estado="PASS", motivo="No hay cuota vigente de 1.60 o más")
    ev, lado, cuota, casa, q = max(lados); pin = mk["pin"] if lado == "home" else 1 - mk["pin"]; r = dict(lado=lado, cuota=round(cuota, 3), casa=casa, p_modelo=round(q, 4), p_pinnacle=round(pin, 4), implicita=round(1 / cuota, 4), justa=round(1 / q, 3), ev_modelo=round(100 * ev, 1), ev_pinnacle=round(100 * (pin * cuota - 1), 1))
    if len(esc) >= 2:
        e = [(s["p"] if lado == "home" else 1 - s["p"]) * cuota - 1 for s in esc[:2]]; r["ev_escenarios"] = [round(100 * v, 1) for v in e]
        if (min(e) >= VENTAJA) != (max(e) >= VENTAJA): return dict(r, estado="ESPERAR CONFIRMACIÓN", motivo="La lectura cambia según jueguen o no los que están en duda")
    if ev < VENTAJA: return dict(r, estado="EN OBSERVACIÓN", motivo="El modelo coincide con el mercado: no hay diferencia que mirar")
    return dict(r, estado="EXPERIMENTAL", motivo="El modelo ve más probabilidad que el precio, pero en 1,170 partidos de prueba seguir esa diferencia perdió dinero. No es una recomendación")


# ------------------------------------------------------------------ registro
def _cambios(H, a, b):
    m = []
    for t in b:
        x, y = a.get(t) or {}, b[t]; f = lambda k: (set(x.get(k) or []), set(y.get(k) or [])); (u, v), (d, e) = f("fuera"), f("duda"); n = lambda p: H.nombre.get(p) or p
        m += [f"Nueva baja: {n(p)}" for p in sorted(v - u)] + [f"Disponible: {n(p)}" for p in sorted(((u - v - e) | (d - e - v)) - set(y.get("ya_no") or []))] + [f"En duda: {n(p)}" for p in sorted(e - d)]
        if y.get("titulares") and y["titulares"] != x.get("titulares"): m.append("Quinteto confirmado" if not x.get("titulares") else "Cambió el quinteto")
        if y.get("ultimo") != x.get("ultimo"): m.append("Un equipo jugó otro partido")
        if y.get("entregado") and not x.get("entregado"): m.append("El equipo entregó su reporte oficial")
    return list(dict.fromkeys(m))


def registrar(H, R, now):
    """R: lista de analizar(). Agrega versión sólo si cambió algo que importa. Nunca reescribe una anterior."""
    n = 0
    with history._lock:
        c = _c()
        if c is None: return 0
        for r in R:
            if r["start_ts"] <= now or r["start_ts"] - now > HORAS * 3600: continue
            u = c.execute("SELECT n, insumos, ts FROM nba_lab WHERE eid=? ORDER BY n DESC LIMIT 1", (r["eid"],)).fetchone(); mot = _cambios(H, json.loads(u[1]), r["insumos"]) if u else ["Primera proyección"]
            falta = r["start_ts"] - now
            if u and not mot and falta < 5400 and u[2] < r["start_ts"] - 5400: mot = ["Última antes del inicio"]           # siempre queda una foto de la última hora y media
            if not mot: continue
            j = lambda v: json.dumps(v, ensure_ascii=False, separators=(",", ":"))
            c.execute("INSERT INTO nba_lab(eid,n,ts,start_ts,h,a,version,motivo,insumos,preds,mercado,lectura) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)", (r["eid"], (u[0] if u else 0) + 1, now, r["start_ts"], r["h"], r["a"], N.VERSION, j(mot), j(r["insumos"]), j(dict(r["preds"], T=r["total"])), j(r["mercado"]), j(r["lectura"]))); n += 1
        c.commit()
    return n


# ------------------------------------------------------------------ resultado y autopsia
CAUSAS = {   # código: (nombre, clase)   evitable = se podía saber antes · incertidumbre = se sabía que era posible · imprevisible = pasó durante el partido
    "reporte_viejo": ("El reporte de lesiones estaba viejo", "evitable"), "sin_reporte": ("Un equipo no había entregado su reporte oficial", "evitable"), "baja_posterior": ("Faltó alguien importante que se daba por disponible", "incertidumbre"),
    "alta_posterior": ("Jugó alguien importante que se daba por ausente", "incertidumbre"), "quinteto": ("Cambió el quinteto", "incertidumbre"), "mercado": ("El precio se movió en contra después del registro", "incertidumbre"),
    "salida": ("Un jugador importante jugó menos de la mitad de lo normal", "imprevisible"), "triples": ("Acierto en triples muy fuera de lo normal", "imprevisible"), "paliza": ("El partido se rompió: 20 puntos o más", "imprevisible"),
    "prorroga": ("Hubo prórroga", "imprevisible"), "ritmo": ("Ritmo muy distinto al esperado", "imprevisible"), "error_grande": ("El margen quedó a más de dos desviaciones de lo proyectado", "imprevisible"), "natural": ("Nada fuera de lo normal: variación del juego", "imprevisible")}
SD_M, SD_POS = 13.8, 4.4        # desviación real del margen contra una buena proyección y del número de posesiones (2022-23 a 2025-26)


def hechos(H, f, cierre=None):
    """f: fila de nba_lab (la última antes del inicio). → [(código, evidencia)]. Los mismos hechos se revisan en aciertos y en fallos."""
    e, h, a = f["eid"], f["h"], f["a"]; B = {t: H.box.get((t, e)) for t in (h, a)}
    if not all(B.values()): return None
    ins = json.loads(f["insumos"]) if isinstance(f["insumos"], str) else f["insumos"]; pr = json.loads(f["preds"]) if isinstance(f["preds"], str) else f["preds"]; ts = f["start_ts"]; out = []; n = lambda p: H.nombre.get(p) or p; pap = lambda p: (H.papel(p, ts) or {"min": 0})["min"]
    s = {t: {k: sum(r[k] for r in b.values()) for k in ("pts", "min", "fga", "fta", "tov", "oreb", "fg3", "fg3a")} for t, b in B.items()}; mar = s[h]["pts"] - s[a]["pts"]; mu = pr[PROPIO][1]
    for t in (h, a):
        i = ins[t]; ab = f["ts"] - i["reporte"] if i.get("reporte") else None
        if ab is not None and ab > VIEJO_H * 3600: out.append(("reporte_viejo", f"El reporte tenía {ab / 3600:.0f} h"))
        if i.get("reporte") and not i.get("entregado"): out.append(("sin_reporte", "Al registrar todavía no estaba"))
        jug = {p for p, r in B[t].items() if r["min"] > 0}; act = {p for g in [g for g in H.eq.get(t, []) if g[0] < ts][-3:] for p, r in H.box[(t, g[1])].items() if r["min"] > 0}
        nb = [p for p in act - jug - set(i["fuera"]) - set(i["duda"]) - set(i.get("ya_no") or []) if pap(p) >= FUERTE and H.estado(t, e, p) == "fuera"]; al = [p for p in jug & set(i["fuera"]) if pap(p) >= FUERTE]
        if nb: out.append(("baja_posterior", ", ".join(map(n, nb))))
        if al: out.append(("alta_posterior", ", ".join(map(n, al))))
        cor = [p for p in jug if pap(p) >= 24 and B[t][p]["min"] < .5 * pap(p)]
        if cor: out.append(("salida", ", ".join(f"{n(p)} ({B[t][p]['min']} min)" for p in cor)))
        if i.get("titulares") and set(i["titulares"]) != {p for p, r in B[t].items() if r["tit"]}: out.append(("quinteto", "El quinteto final no fue el confirmado"))
        if s[t]["fg3a"] >= 15:
            z = (s[t]["fg3"] - .36 * s[t]["fg3a"]) / math.sqrt(.36 * .64 * s[t]["fg3a"])
            if abs(z) > 1.96: out.append(("triples", f"{s[t]['fg3']} de {s[t]['fg3a']}"))
    if max(v["min"] for v in s.values()) > 250: out.append(("prorroga", ""))
    if abs(mar) >= 20: out.append(("paliza", f"Diferencia de {abs(mar)}"))
    po = sum(v["fga"] + .44 * v["fta"] + v["tov"] - v["oreb"] for v in s.values()) / 2 * 240 / max(v["min"] for v in s.values()); es = pr.get("T", [None])[0]
    if es and abs(po - 99.5) > 2.2 * SD_POS: out.append(("ritmo", f"{po:.0f} posesiones"))
    if mu is not None and abs(mar - mu) > 2 * SD_M: out.append(("error_grande", f"Proyectado {mu:+.1f}, real {mar:+d}"))
    lec = json.loads(f["lectura"]) if isinstance(f["lectura"], str) else f["lectura"]
    if cierre and lec.get("lado"):
        d = (cierre if lec["lado"] == "home" else 1 - cierre) - lec["p_pinnacle"]
        if d < -.02: out.append(("mercado", f"{100 * d:+.1f} puntos"))
    return out or [("natural", "")]


def calificar(H, now=None):
    now = int(now or time.time()); F = I._q("SELECT * FROM nba_lab WHERE graded_at IS NULL AND start_ts<? ORDER BY eid,n", (now - 3 * 3600,)); G = {}; n = 0
    for f in F: G.setdefault(f["eid"], []).append(f)
    L = _lineas(list(G)) if G else {}
    for e, v in G.items():
        b = {t: H.box.get((t, e)) for t in (v[-1]["h"], v[-1]["a"])}
        if not all(b.values()): continue
        s = [sum(r["pts"] for r in b[t].values()) for t in (v[-1]["h"], v[-1]["a"])]; h = hechos(H, v[-1], mercado(L.get(e, []), v[-1]["start_ts"]).get("pin"))
        with history._lock:
            c = _c()
            for f in v: c.execute("UPDATE nba_lab SET margen=?, total=?, graded_at=?, hechos=? WHERE eid=? AND n=?", (s[0] - s[1], sum(s), now, json.dumps(h, ensure_ascii=False) if f is v[-1] else None, e, f["n"])); n += 1
            c.commit()
    return n


# ------------------------------------------------------------------ evaluación prospectiva
def evaluar(semilla=33):
    """Última versión antes de cada partido: cada modelo contra Pinnacle a la misma hora. Sin muestra suficiente no se concluye nada."""
    import numpy as np
    F = {}
    for f in I._q("SELECT * FROM nba_lab WHERE graded_at IS NOT NULL ORDER BY eid,n"): F[f["eid"]] = f
    P = [(f, json.loads(f["preds"]), json.loads(f["mercado"])) for f in F.values()]; P = [x for x in P if x[2].get("pin") and x[0]["margen"]]; out = dict(partidos=len(F), comparables=len(P), modelos=[], minimo=150)
    pend = I._q("SELECT COUNT(DISTINCT eid) n, MIN(ts) t FROM nba_lab"); out.update(registrados=pend[0]["n"] if pend else 0, desde=pend[0]["t"] if pend else None)
    if not P: return out
    y = np.array([f["margen"] > 0 for f, *_ in P]); pin = np.array([m["pin"] for *_, m in P]); dia = np.array([(f["start_ts"] - 36000) // 86400 for f, *_ in P]); ll = lambda p: -np.log(np.where(y, p, 1 - p)); u, ix = np.unique(dia, return_inverse=True); rng = np.random.default_rng(semilla); Q = rng.integers(0, len(u), (1000, len(u)))
    for k in N.NOMBRES:
        p = np.array([(q.get(k) or [np.nan])[0] or np.nan for _, q, _ in P], float); z = ~np.isnan(p)
        if z.sum() < 5: continue
        d = np.where(z, ll(np.where(z, p, .5)) - ll(pin), 0.0); s, c = np.bincount(ix, d, len(u)), np.bincount(ix, z, len(u)); b = np.sort(s[Q].sum(1) / np.maximum(c[Q].sum(1), 1)); mu = [(q.get(k) or [0, None])[1] for _, q, _ in P]; e = [abs(m - f["margen"]) for m, (f, *_) in zip(mu, P) if m is not None]
        out["modelos"].append(dict(id=k, n=int(z.sum()), acierto=round(100 * float(((p > .5) == y)[z].mean()), 1), logloss=round(float(ll(np.where(z, p, .5))[z].mean()), 4), brier=round(float(((p - y) ** 2)[z].mean()), 4), dif=round(float(d.sum() / z.sum()), 4), ic=[round(float(b[25]), 4), round(float(b[974]), 4)],
                                   mae=round(sum(e) / len(e), 2) if e else None, veredicto="muestra insuficiente" if z.sum() < 150 else "supera al mercado" if b[974] < 0 else "peor que el mercado" if b[25] > 0 else "sin diferencia demostrada"))
    A_ = {}
    for f, q, _ in P:
        ok = (q[PROPIO][0] > .5) == (f["margen"] > 0)
        for k, _e in json.loads(f["hechos"] or "[]"): A_.setdefault(k, [0, 0])[0 if ok else 1] += 1
    out["hechos"] = [dict(k=k, t=CAUSAS[k][0], clase=CAUSAS[k][1], aciertos=v[0], fallos=v[1]) for k, v in sorted(A_.items(), key=lambda t: -sum(t[1]))]; out["aciertos"], out["fallos"] = [sum(((q[PROPIO][0] > .5) == (f["margen"] > 0)) == w for f, q, _ in P) for w in (True, False)]
    return out
