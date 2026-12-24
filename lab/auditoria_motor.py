"""Experimento 31: auditoría del motor de recomendaciones (24-dic-2026).

Uso:  python lab/auditoria_motor.py <history.db> <parte>      partes: fuentes · precios · picks · confianza · calibracion · unir
Sólo lee la base (modo ro). Cada parte guarda lab/resultados/auditoria_motor_<parte>.json y «unir» las junta.

Reglas fijadas ANTES de mirar los resultados finales:
 - Un precio es «real» si la MISMA casa, por una segunda fuente (PropLine), publicó una cuota ≥ 99 % de ésa en ±90 min y a la misma línea.
 - Las reglas de precio se eligen en el primer 55 % del periodo y se validan en el resto.
 - Los segmentos llevan intervalo bootstrap por PARTIDO (los picks de un mismo partido no son independientes) y corrección de
   Benjamini-Hochberg al 5 % por la cantidad de segmentos probados. Un segmento con menos de 20 calificados se reporta, no se interpreta.
 - Cambiar los umbrales con estos mismos datos y volver a medir aquí NO cuenta como validación: la prueba es lo que se registre después.
"""
import json, math, os, random, sqlite3, statistics as st, sys
from collections import defaultdict

DST = os.path.join(os.path.dirname(os.path.abspath(__file__)), "resultados")
CASAS = {"an68": "draftkings", "an69": "fanduel", "an75": "betmgm", "an123": "caesars", "an71": "betrivers", "an79": "bet365", "an2988": "fanatics", "an247": "unibet"}
SEGUNDA = {"draftkings", "fanduel", "betmgm", "betrivers", "fanatics"}      # casas que también publica PropLine
OP = {"home": "away", "away": "home", "over": "under", "under": "over"}
dec = lambda a: 1 + (a / 100 if a > 0 else 100 / -a)


def con(p):
    c = sqlite3.connect(f"file:{p}?mode=ro", uri=True); c.row_factory = sqlite3.Row
    return c


def nv(cur, b, s):
    """Probabilidad sin margen de la casa b para el lado s; None si falta un lado (en fútbol el empate se incluye si está)."""
    a, o = cur.get((b, s)), cur.get((b, OP[s]))
    if not a or not o: return None
    x, y = 1 / dec(a[1]), 1 / dec(o[1]); d = cur.get((b, "draw")); z = 1 / dec(d[1]) if d else 0
    return x / (x + y + z)


# ------------------------------------------------------------------ 1) ¿alguna fuente entrega los lados invertidos?
def fuentes(c):
    P = defaultdict(dict)
    for r in c.execute("SELECT league,eid,book,ts,side,price FROM lines WHERE market='ml' AND league IN ('nba','nhl','nfl') ORDER BY ts"):
        P[(r["league"], r["eid"], r["book"])].setdefault(r["ts"], {})[r["side"]] = r["price"]
    S = defaultdict(lambda: dict(partidos=0, cambios=0, inversiones=0, partidos_con_inversion=0))
    for (lg, e, b), d in P.items():
        cur, pv, f = {}, None, 0; s = S[f"{CASAS.get(b, b)}·{lg}"]
        for t in sorted(d):
            cur.update(d[t]); x = (cur.get("home"), cur.get("away")); s["cambios"] += 1
            if None in x: continue
            if pv and x == (pv[1], pv[0]) and x[0] != x[1]: f += 1
            pv = x
        s["partidos"] += 1; s["inversiones"] += f; s["partidos_con_inversion"] += f > 0
    return dict(nota="«Inversión» = la casa publica (a, b) y en el siguiente cambio exactamente (b, a).",
                casas=dict(sorted(S.items(), key=lambda z: -z[1]["inversiones"])[:20]))


# ------------------------------------------------------------------ 2) ¿el «valor» que se ve existe de verdad en esa casa?
def precios(c):
    X = defaultdict(list)
    for lg, e, b, m, s, l, p, t in c.execute("SELECT league,eid,book,market,side,line,price,ts FROM ext_odds WHERE provider='propline' AND market IN ('ml','spread','total') ORDER BY ts"):
        if b in SEGUNDA: X[(lg, e, b, m, s)].append((t, round(l or 0, 2), p))
    t0 = min(v[0][0] for v in X.values()); t1 = max(v[-1][0] for v in X.values()); ev = {k[:2] for k in X}
    ini = {(a, b): s for a, b, s in c.execute("SELECT league,eid,start_ts FROM predictions")}
    A = defaultdict(list)
    for lg, e, t, b, m, s, l, p in c.execute("SELECT league,eid,ts,book,market,side,line,price FROM lines WHERE market IN ('ml','spread','total') ORDER BY ts"):
        if (lg, e) in ev: A[(lg, e, m)].append((t, b, s, round(l or 0, 2), p))
    R = []
    for (lg, e, m), L in A.items():
        s0 = ini.get((lg, e))
        if not s0: continue
        lados = ("over", "under") if m == "total" else ("home", "away")
        for t in range(t0 + 3600, min(s0 - 600, t1), 3600):
            cur = {}
            for tt, b, s, l, p in L:
                if tt > t: break
                cur[(b, s)] = (l, p, tt)
            for s in lados:
                P = nv(cur, "pin", s)
                if P is None: continue
                ln = cur[("pin", s)][0]
                O = [(dec(cur[(b, s)][1]), b) for b in CASAS if (b, s) in cur and (m == "ml" or cur[(b, s)][0] == ln)]
                for d, b in O:
                    nm = CASAS[b]; x = X.get((lg, e, nm, m, s)) if nm in SEGUNDA else None
                    if not x: continue
                    z = [y for y in x if abs(y[0] - t) <= 5400] + [y for y in x if y[0] <= t][-1:]
                    z = [y for y in z if m == "ml" or y[1] == ln]
                    if not z: continue
                    n = nv(cur, b, s); otras = [o[0] for o in O if o[1] != b]
                    R.append(dict(t=t, eid=e, b=nm, real=max(y[2] for y in z) >= d * .99, ev=P * d - 1, sep=d / max(otras) - 1 if len(otras) >= 2 else None,
                                  inv=n is not None and abs(P - n) >= .04 and abs(P - (1 - n)) <= .02))
    corte = t0 + (t1 - t0) * .55
    def r(L): return dict(n=len(L), partidos=len({x["eid"] for x in L}), real_pct=round(100 * sum(x["real"] for x in L) / len(L), 1) if L else None)
    out = dict(periodo=[t0, t1], regla="fuera BetMGM de Action Network · fuera lados invertidos · ≥ 3 casas y la mejor ≤ 3 % sobre la segunda")
    for nm, L in (("desarrollo", [x for x in R if x["t"] < corte]), ("validacion", [x for x in R if x["t"] >= corte])):
        V = [x for x in L if x["ev"] >= .02]
        K = [x for x in V if x["b"] != "betmgm" and not x["inv"]]
        out[nm] = dict(todos_los_precios=r(L), valor_aparente=r(V), valor_por_casa={b: r([x for x in V if x["b"] == b]) for b in sorted(SEGUNDA)},
                       lados_invertidos=r([x for x in V if x["inv"]]), con_regla=r([x for x in K if x["sep"] is not None and x["sep"] <= .03]),
                       descartados_por_separacion=r([x for x in K if x["sep"] is None or x["sep"] > .03]))
    return out


# ------------------------------------------------------------------ 3) cada pick, reconstruido con lo que había al registrarlo
def _foto(c, r):
    cur = {}
    for x in c.execute("SELECT book,side,line,price,ts FROM lines WHERE league=? AND eid=? AND market=? AND ts<=? ORDER BY ts", (r["league"], r["eid"], r["market"], r["created_at"] + 90)):
        cur[(x["book"], x["side"])] = (x["line"], x["price"], x["ts"])
    s = r["selection"]; pin = nv(cur, "pin", s) if s in OP else None
    if pin is not None and r["market"] != "ml" and cur[("pin", s)][0] != r["line"]: pin = None
    if pin is not None and "." in r["league"] and r["market"] == "ml" and ("pin", "draw") not in cur: pin = None
    O = {CASAS[b]: dec(v[1]) for (b, x), v in cur.items() if b in CASAS and x == s and (r["market"] == "ml" or v[0] == r["line"])}
    return pin, O


def boot(G, f, B=2000, seed=31):
    """IC 95 % remuestreando PARTIDOS completos. G = {partido: [filas]}; f(filas) -> valor."""
    k = list(G); rnd = random.Random(seed)
    if len(k) < 5: return None
    v = sorted(f([x for _ in k for x in G[k[rnd.randrange(len(k))]]]) for _ in range(B))
    return [round(v[int(B * .025)], 2), round(v[int(B * .975)], 2)]


def resumen(L, B=2000):
    g = [x for x in L if x["u"] is not None and x["st"] in ("GANADO", "PERDIDO", "MEDIO_GANADO", "MEDIO_PERDIDO", "PUSH")]
    if not g: return dict(n=len(L), calificados=0)
    G = defaultdict(list)
    for x in g: G[(x["lg"], x["eid"])].append(x)
    roi = lambda F: 100 * sum(x["u"] for x in F) / len(F)
    d = [x for x in g if x["st"] in ("GANADO", "PERDIDO")]; e = [x for x in d if x["pj"] is not None]; v = [x["clv"] for x in g if x["clv"] is not None]
    o = dict(n=len(L), calificados=len(g), ganados=sum(x["st"] == "GANADO" for x in d), perdidos=sum(x["st"] == "PERDIDO" for x in d),
             acierto=round(100 * sum(x["st"] == "GANADO" for x in d) / len(d), 1) if d else None,
             equilibrio=round(100 * sum(1 / x["d"] for x in d) / len(d), 1) if d else None,
             unidades=round(sum(x["u"] for x in g), 2), roi=round(roi(g), 1), roi_ic95=boot(G, roi, B),
             clv_pp=round(sum(v) / len(v), 2) if v else None, clv_n=len(v))
    if e:
        cl = lambda p: min(max(p, 1e-4), 1 - 1e-4)
        o["prob_media"] = round(100 * sum(x["pj"] for x in e) / len(e), 1)
        o["brier"] = round(sum((x["pj"] - (x["st"] == "GANADO")) ** 2 for x in e) / len(e), 4)
        o["logloss"] = round(-sum(math.log(cl(x["pj"] if x["st"] == "GANADO" else 1 - x["pj"])) for x in e) / len(e), 4)
    z = [roi([x for x in G[k]]) * len(G[k]) for k in G]      # aporte por partido, para el valor p
    if len(z) >= 20 and st.pstdev(z) > 0:
        t = (sum(z) / len(z)) / (st.stdev(z) / math.sqrt(len(z))); o["p"] = round(math.erfc(abs(t) / math.sqrt(2)), 4)
    return o


def bh(T, q=.05):
    v = sorted(((x["p"], k) for k, x in T.items() if x.get("p") is not None and x["calificados"] >= 20)); m = len(v); ok = 0
    for i, (p, _) in enumerate(v, 1):
        if p <= q * i / m: ok = i
    for i, (_, k) in enumerate(v, 1): T[k]["sobrevive_bh"] = i <= ok
    return m


def corte(x, B, f="{}"):
    for a, b in zip(B, B[1:]):
        if a <= x < b: return f"{a:g}–{b:g}"
    return None


def picks(c):
    out = []
    for r in c.execute("SELECT * FROM picks WHERE odds IS NOT NULL AND status NOT IN ('ANULADO','CANCELADO','PENDIENTE')"):
        pin, O = _foto(c, r)
        d = dec(r["odds"]); ot = sorted(O.values(), reverse=True)
        sep = d / ot[1] - 1 if len(ot) >= 2 and d >= ot[0] - 1e-9 else (d / ot[0] - 1 if ot else None)
        out.append(dict(id=r["id"], lg=r["league"], eid=r["eid"], sp=r["sport"], mk=r["market"], tier=r["tier"] or "sin nivel (legado)", tipo=r["type"], book=r["book"], d=d, u=r["units"], st=r["status"],
                        clv=r["clv"], pj=pin if pin is not None else r["p_nv"], pin=pin, p_reg=r["p_nv"], pf=r["p_final"], conf=r["conf_level"], h=(r["start_ts"] - r["created_at"]) / 3600, sep=sep, nc=len(O)))
    raros = [x["id"] for x in out if x["p_reg"] is not None and abs(1 / x["d"] - x["p_reg"]) > .10]
    B = [x for x in out if x["id"] not in set(raros)]
    def clase(x):
        if x["pin"] is None: return "a · sin Pinnacle a esa línea al registrarlo"
        e = x["pin"] * x["d"] - 1
        if e <= 0: return "b · EV real ≤ 0 contra Pinnacle"
        if x["book"] == "BetMGM": return "c · EV > 0 sólo con el precio de BetMGM (fuente que falla)"
        if e < .02: return "d · EV real entre 0 y 2 %"
        if x["nc"] < 3 or x["sep"] is None or x["sep"] > .03: return "e · EV ≥ 2 % sin respaldo de otra casa"
        return "f · cumple el contrato nuevo (EV ≥ 2 %, precio respaldado)"
    seg = {}
    for dim, f in (("deporte", lambda x: x["sp"]), ("liga", lambda x: x["lg"]), ("mercado", lambda x: x["mk"]), ("deporte × mercado", lambda x: f"{x['sp']} · {x['mk']}"), ("nivel", lambda x: x["tier"]),
                   ("casa", lambda x: x["book"]), ("cuota decimal", lambda x: corte(x["d"], [1, 1.4, 1.6, 1.8, 2, 2.3, 3, 99])),
                   ("probabilidad del mercado", lambda x: corte(100 * x["pj"], [0, 40, 45, 50, 55, 60, 65, 101]) if x["pj"] is not None else None),
                   ("confianza registrada", lambda x: x["conf"]), ("anticipación (h)", lambda x: corte(x["h"], [0, 2, 6, 12, 24, 72, 999])),
                   ("movimiento hasta el cierre", lambda x: None if x["clv"] is None else "a favor (CLV > 0.5)" if x["clv"] > .5 else "en contra (CLV < −0.5)" if x["clv"] < -.5 else "sin cambio"),
                   ("calidad del precio", clase)):
        g = defaultdict(list)
        for x in B:
            k = f(x)
            if k is not None: g[k].append(x)
        for k, L in g.items(): seg[f"{dim} | {k}"] = resumen(L, 800)
    m = bh({k: v for k, v in seg.items() if not k.startswith("movimiento")})
    V = [x for x in B if x["tier"] == "valor" and x["tipo"] == "main"]; g = defaultdict(list)
    for x in V: g[clase(x)].append(x)
    ok = [x for x in V if clase(x)[0] == "f" and x["d"] >= 1.6]
    # 1u a todo lo del pick contra dos alternativas tontas en los mismos partidos: el favorito de Pinnacle y el lado contrario
    alt = []
    for x in B:
        if x["pin"] is not None: alt.append(dict(x, u=None))
    return dict(total=resumen(out), excluidos_dato_imposible=raros, sin_dato_imposible=resumen(B), segmentos_probados=m, segmentos=seg,
                valor_por_calidad={k: resumen(v) for k, v in sorted(g.items())},
                antes_vs_despues=dict(antes=resumen(V), despues=resumen(ok), nota="«Después» = los mismos picks con valor que habrían pasado el contrato nuevo. Es un re-corte del pasado: sirve para ver qué se habría bloqueado, no como prueba de ganancia."))


# ------------------------------------------------------------------ 4) ¿la confianza separa mejores de peores picks?
def auc(P, Y):
    a = [p for p, y in zip(P, Y) if y]; b = [p for p, y in zip(P, Y) if not y]
    return sum((x > y) + .5 * (x == y) for x in a for y in b) / (len(a) * len(b)) if a and b else None


def confianza(c):
    O = {"Baja": 0, "Media": 1, "Alta": 2}; out = {}
    R = [dict(k=(r["league"], r["eid"]), s=O[r["conf_level"]], y=r["status"] == "GANADO", d=dec(r["odds"]), u=r["units"], p=r["p_nv"], tier=r["tier"], ts=r["start_ts"], clv=r["clv"])
         for r in c.execute("SELECT * FROM picks WHERE status IN ('GANADO','PERDIDO') AND conf_level IN ('Alta','Media','Baja') AND odds IS NOT NULL AND p_nv IS NOT NULL ORDER BY start_ts") if abs(1 / dec(r["odds"]) - r["p_nv"]) <= .1]
    def bloque(L):
        # residuo = resultado − probabilidad del mercado: así la etiqueta no gana puntos sólo por ir con favoritos
        G = defaultdict(list)
        for x in L: G[x["k"]].append(x)
        niv = {}
        for nm, v in O.items():
            S = [x for x in L if x["s"] == v]
            if S: niv[nm] = dict(n=len(S), acierto=round(100 * sum(x["y"] for x in S) / len(S), 1), esperado=round(100 * sum(x["p"] for x in S) / len(S), 1), roi=round(100 * sum(x["u"] for x in S) / len(S), 1))
        def dif(F):
            a = [x["y"] - x["p"] for x in F if x["s"] == 2]; b = [x["y"] - x["p"] for x in F if x["s"] < 2]
            return 100 * (sum(a) / len(a) - sum(b) / len(b)) if a and b else 0
        return dict(n=len(L), niveles=niv, auc_etiqueta=round(auc([x["s"] for x in L], [x["y"] for x in L]) or 0, 3), auc_mercado=round(auc([x["p"] for x in L], [x["y"] for x in L]) or 0, 3),
                    alta_menos_resto_pp=round(dif(L), 1), ic95=boot(G, dif, 1500))
    m = int(len(R) * .5)
    out["etiqueta_registrada"] = dict(todo=bloque(R), primera_mitad=bloque(R[:m]), segunda_mitad=bloque(R[m:]))
    a, b = out["etiqueta_registrada"]["primera_mitad"], out["etiqueta_registrada"]["segunda_mitad"]
    out["discrimina_fuera_de_muestra"] = bool(b["ic95"] and b["ic95"][0] > 0 and a["alta_menos_resto_pp"] > 0)
    # indicador 0–100: un solo lado por partido y mercado (los dos lados del mismo mercado no son dos pruebas)
    fin = {(r[0], r[1]): (r[2], r[3]) for r in c.execute("SELECT league,eid,final_home,final_away FROM predictions WHERE final_home IS NOT NULL AND final_away IS NOT NULL")}
    try: filas = [dict(r) for r in c.execute("SELECT * FROM conf_log ORDER BY start_ts, ts")]
    except sqlite3.Error: filas = []
    U = {}
    for r in filas:
        f = fin.get((r["league"], str(r["eid"])))
        if not f or r["p_nv"] is None or r["price"] is None or (r["league"] in ("atp", "wta") and r["market"] != "ml"): continue
        mk, sd, ln = r["market"], r["side"], r["line"]; h, a_ = f
        if mk == "ml": v = 0 if sd == "draw" and h != a_ else 1 if sd == "draw" else h - a_ if sd == "home" else a_ - h
        elif mk == "spread": v = (h - a_ if sd == "home" else a_ - h) + ln
        elif mk == "total": v = h + a_ - ln if sd == "over" else ln - h - a_
        else: continue
        if v == 0 and not (mk == "ml" and "." in r["league"]): continue
        k = (r["league"], r["eid"], mk)
        if k in U and U[k]["score"] >= r["score"]: continue
        U[k] = dict(score=r["score"], y=v > 0, p=r["p_nv"], u=dec(r["price"]) - 1 if v > 0 else -1, k=(r["league"], r["eid"]))
    L = list(U.values())
    if len(L) >= 60:
        q = sorted(x["score"] for x in L); c1, c2 = q[len(q) // 3], q[2 * len(q) // 3]; g = defaultdict(list)
        for x in L: g["bajo" if x["score"] < c1 else "medio" if x["score"] < c2 else "alto"].append(x)
        G = defaultdict(list)
        for x in L: G[x["k"]].append(dict(x, z=2 if x["score"] >= c2 else 0))
        def dif(F):
            a = [x["y"] - x["p"] for x in F if x["z"]]; b = [x["y"] - x["p"] for x in F if not x["z"]]
            return 100 * (sum(a) / len(a) - sum(b) / len(b)) if a and b else 0
        out["indicador_0_100"] = dict(n=len(L), partidos=len(G), tercios={k: dict(n=len(v), acierto=round(100 * sum(x["y"] for x in v) / len(v), 1), esperado=round(100 * sum(x["p"] for x in v) / len(v), 1), roi=round(100 * sum(x["u"] for x in v) / len(v), 1)) for k, v in g.items()},
                                      auc_indicador=round(auc([x["score"] for x in L], [x["y"] for x in L]), 3), auc_mercado=round(auc([x["p"] for x in L], [x["y"] for x in L]), 3),
                                      alto_menos_resto_pp=round(dif([x for v in G.values() for x in v]), 1), ic95=boot(G, dif, 1500))
        out["indicador_0_100"]["discrimina"] = out["indicador_0_100"]["ic95"][0] > 0
    return out


# ------------------------------------------------------------------ 5) calibración: Pinnacle, consenso, NRNM, mezclas (walk-forward)
def calibracion(c, db):
    import calibracion_wf as W
    from auditoria_modelo import build
    rows, _ = build(db)
    return {mk: W.run(rows, mk) for mk in ("ganador", "hándicap", "total")}


if __name__ == "__main__":
    db, parte = sys.argv[1], sys.argv[2]; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    if parte == "unir":
        r = {}
        for k in ("fuentes", "precios", "picks", "confianza", "calibracion"):
            f = os.path.join(DST, f"auditoria_motor_{k}.json"); r[k] = json.load(open(f, encoding="utf-8")); os.remove(f)
        json.dump(r, open(os.path.join(DST, "auditoria_motor.json"), "w", encoding="utf-8"), indent=1, ensure_ascii=False)
    else:
        c = con(db); r = calibracion(c, db) if parte == "calibracion" else globals()[parte](c)
        json.dump(r, open(os.path.join(DST, f"auditoria_motor_{parte}.json"), "w", encoding="utf-8"), indent=1, ensure_ascii=False)
        print(parte, "ok")
