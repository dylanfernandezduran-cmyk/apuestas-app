"""Experimento 32: auditoría de la evidencia histórica (24-dic-2026).

Uso:  python lab/evidencia_senales.py <history.db> <parte>     partes: causas · precio · senales · universo · interacciones · nba · mercados · unir
Sólo lee la base (modo ro). Cada parte guarda lab/resultados/evidencia_<parte>.json; «unir» las junta en lab/resultados/evidencia.json y borra las partes.

Reglas fijadas ANTES de mirar los resultados:
 - La vara no es 50 %: es la probabilidad de Pinnacle sin margen cuando se registró el pick. Una señal sirve sólo si acierta MÁS que eso.
 - Picks de un mismo partido no son independientes: intervalos y valores p por partido (bootstrap de partidos y varianza robusta).
 - Todas las pruebas de una misma tabla pasan juntas por Benjamini-Hochberg (5 %).
 - Fuera de muestra = cronológico: se ajusta con lo anterior y se mide en lo siguiente. Las señales entran como a favor +1, en contra −1, nada 0.
 - El mercado es el punto de partida: logit(p de Pinnacle) entra con coeficiente 1. Las señales sólo pueden corregirlo (ridge λ = 10, fijo).
 - Interacciones: se prueban TODOS los pares, no los que se ven bien, y se compara el mejor par con lo que daría el puro azar.
 - Ningún dato conocido después del inicio entra como variable. Las causas asignadas al calificar (autopsia, prop_errores) sólo se describen.
"""
import csv, json, math, os, random, sqlite3, sys
from collections import Counter, defaultdict

import numpy as np

DST = os.path.join(os.path.dirname(os.path.abspath(__file__)), "resultados")
OP = {"home": "away", "away": "home", "over": "under", "under": "over"}
AN = {"DraftKings": "an68", "FanDuel": "an69", "BetMGM": "an75", "Caesars": "an123", "BetRivers": "an71", "bet365": "an79", "Fanatics": "an2988", "Unibet": "an247", "Pinnacle": "pin"}
GAN, PER = ("GANADO", "MEDIO_GANADO"), ("PERDIDO", "MEDIO_PERDIDO")
SEN = {"modelo": "Modelo", "movimiento": "Movimiento de línea", "rlm": "Dinero vs público", "publico": "Contra el público", "lesiones": "Lesiones", "tendencias": "Forma reciente", "fisico": "Descanso"}
imp = lambda a: 100 / (a + 100) if a > 0 else -a / (-a + 100)
dec = lambda a: 1 + (a / 100 if a > 0 else 100 / -a)
logit = lambda p: np.log(np.clip(p, 1e-4, 1 - 1e-4) / (1 - np.clip(p, 1e-4, 1 - 1e-4)))
sig = lambda z: 1 / (1 + np.exp(-z))
r1 = lambda x: None if x is None else round(100 * float(x), 1)


def con(p):
    c = sqlite3.connect(f"file:{p}?mode=ro", uri=True); c.row_factory = sqlite3.Row
    return c


class Lineas:
    """Precios guardados (tabla lines) por partido y mercado; `en(t)` = lo vigente en el momento t."""
    def __init__(s, c, partidos=None, libros=None):
        s.d = defaultdict(list)
        q = "SELECT league,eid,market,book,side,line,price,ts FROM lines" + (f" WHERE book IN ({','.join('?' * len(libros))})" if libros else "") + " ORDER BY ts"
        for lg, e, m, b, sd, ln, pr, ts in c.execute(q, libros or ()):
            if partidos is None or (lg, e) in partidos: s.d[(lg, e, m)].append((ts, b, sd, ln, pr))

    def en(s, lg, e, m, t):
        u = {}
        for ts, b, sd, ln, pr in s.d.get((lg, e, m), ()):
            if ts > t: break
            u[(b, sd)] = (ln, pr, ts)
        return u

    @staticmethod
    def nv(u, lg, m, sd, ln):
        """Pinnacle sin margen para exactamente esa apuesta. None si falta un lado, si la línea es otra o si en fútbol falta el empate."""
        L = [sd, OP.get(sd)] + (["draw"] if m == "ml" and "." in lg else [])
        if any(("pin", x) not in u or u[("pin", x)][1] is None for x in L): return None
        if m != "ml":
            a, b = u[("pin", sd)][0], u[("pin", OP[sd])][0]
            if a is None or b is None or ln is None or abs(a - float(ln)) > 1e-9 or abs(a + b if m == "spread" else a - b) > 1e-9: return None
        return imp(u[("pin", sd)][1]) / sum(imp(u[("pin", x)][1]) for x in L)


def cargar(c):
    """Picks calificados con su precio y Pinnacle al registrarse y al cierre, y si las señales guardadas son de ESE pick."""
    R = [dict(r) for r in c.execute("SELECT * FROM picks WHERE status IN ('GANADO','PERDIDO','MEDIO_GANADO','MEDIO_PERDIDO') ORDER BY start_ts,id")]
    L = Lineas(c, {(r["league"], r["eid"]) for r in R})
    for r in R:
        mv = [x for x in json.loads(r["moves"] or "[]") if not x.get("seen")]
        r["t"] = int(mv[-1]["t"]) if mv and mv[-1].get("odds") == r["odds"] else r["created_at"]
        r["t"] = min(r["t"], r["start_ts"] - 1); r["w"] = r["status"] in GAN
        r["u0"] = L.en(r["league"], r["eid"], r["market"], r["t"] + 90); r["u1"] = L.en(r["league"], r["eid"], r["market"], r["start_ts"] - 1)
        ok = r["market"] in ("ml", "spread", "total") and r["selection"] in OP
        r["pr"] = L.nv(r["u0"], r["league"], r["market"], r["selection"], r["line"]) if ok else None
        r["pc"] = L.nv(r["u1"], r["league"], r["market"], r["selection"], r["line"]) if ok else None
        r["q"] = imp(r["odds"]) if r["odds"] is not None else None; r["d"] = dec(r["odds"]) if r["odds"] is not None else None
        r["p0"] = r["pr"] if r["pr"] is not None else r["p_nv"]
        r["clv0"] = r["clv"] if r["clv"] is not None and r["clv"] > -900 else None
        r["clv1"] = (r["pc"] - r["q"]) * 100 if r["pc"] is not None and r["q"] is not None else None
        j = json.loads(r["signals_json"]) if r["signals_json"] else {}
        r["v"] = j.get("verdicts") or {}
        r["propia"] = bool(j) and j.get("p_final") is not None and r["p_final"] is not None and abs(j["p_final"] - r["p_final"]) < 1e-6
        r["cruzado"] = r["q"] is not None and r["p_nv"] is not None and abs(r["q"] - r["p_nv"]) > .12
    return R, L


# ---------------------------------------------------------------- estadística
def _grupos(g): return np.unique(np.asarray(g), return_inverse=True)[1]


def boot_media(x, g, B=2000, seed=32):
    """IC 95 % de la media de x remuestreando PARTIDOS completos."""
    x = np.asarray(x, float); k = _grupos(g); m = k.max() + 1 if len(k) else 0
    if m < 8: return None
    s, n = np.bincount(k, x, m), np.bincount(k, None, m); ix = np.random.default_rng(seed).integers(0, m, (B, m))
    v = s[ix].sum(1) / n[ix].sum(1); return [float(np.quantile(v, .025)), float(np.quantile(v, .975))]


def p_media(x, g, var=None):
    """Valor p (dos colas) de «la media es 0», robusto a que haya varios picks por partido."""
    x = np.asarray(x, float)
    if len(x) < 8: return None
    D = np.bincount(_grupos(g), x); v = max((D ** 2).sum(), var or 0)
    return math.erfc(abs(x.sum()) / math.sqrt(v) / math.sqrt(2)) if v > 0 else None


def bh(L, q=.05, campo="p"):
    """Agrega p_bh (valor p ajustado) y pasa_bh a cada fila con valor p."""
    M = sorted([x for x in L if x.get(campo) is not None], key=lambda x: x[campo]); m = len(M); prev = 1.0
    for i in range(m - 1, -1, -1):
        prev = min(prev, M[i][campo] * m / (i + 1)); M[i]["p_bh"] = round(prev, 4); M[i]["pasa_bh"] = prev <= q
    return m


def medir(R, dir_=1):
    """Acierto contra lo esperado por Pinnacle, cuota, ROI y CLV de un grupo de picks. dir_ = −1: acertar es que el pick pierda."""
    R = [r for r in R if r["p0"] is not None]
    if not R: return dict(n=0)
    y = np.array([r["w"] if dir_ > 0 else not r["w"] for r in R], float); p = np.array([r["p0"] if dir_ > 0 else 1 - r["p0"] for r in R]); g = [f"{r['league']}|{r['eid']}" for r in R]
    d = [r["d"] for r in R if r["d"]]; ug = [(r["units"], k) for r, k in zip(R, g) if r["units"] is not None and r["d"]]; cv = [(r["clv1"], k) for r, k in zip(R, g) if r["clv1"] is not None]
    mv = [((r["pc"] - r["pr"]) * 100, k) for r, k in zip(R, g) if r["pc"] is not None and r["pr"] is not None]
    ic = boot_media(y - p, g); pv = p_media(y - p, g, float((p * (1 - p)).sum()))
    o = dict(n=len(R), partidos=len(set(g)), aciertos=int(y.sum()), acierto=r1(y.mean()), esperado=r1(p.mean()), dif=r1((y - p).mean()), dif_ic95=[r1(a) for a in ic] if ic else None,
             p=round(pv, 4) if pv is not None else None, cuota=round(sum(d) / len(d), 2) if d else None)
    if ug:
        u = [a for a, _ in ug]; b = boot_media(u, [k for _, k in ug]); o.update(roi=r1(np.mean(u)), roi_ic95=[r1(a) for a in b] if b else None, unidades=round(sum(u), 2))
    if cv:
        b = boot_media([a for a, _ in cv], [k for _, k in cv]); o.update(clv=round(float(np.mean([a for a, _ in cv])), 2), clv_ic95=[round(a, 2) for a in b] if b else None, clv_n=len(cv))
    if mv:
        b = boot_media([a for a, _ in mv], [k for _, k in mv]); o.update(mov=round(float(np.mean([a for a, _ in mv])), 2), mov_ic95=[round(a, 2) for a in b] if b else None)
    return o


# ---------------------------------------------------------------- 1) por qué las barras suman más que las derrotas
def causas(c):
    R, _ = cargar(c)
    def vieja(r):
        """Reglas publicadas hasta el 24-dic (autopsia.classify): un solo código por pick."""
        if r["cruzado"]: return "dato_cruzado"
        if r["w"]: return "ganada"
        v = r["clv0"]
        if v is not None and v > .5: return "mala_suerte"
        if v is not None and v < -.5: return "error_precio"
        f = [x for x in r["v"].values()]
        return "sorpresa" if f.count("a_favor") >= 2 and "en_contra" not in f else "sin_ventaja"
    C = Counter(vieja(r) for r in R); X = [r for r in R if vieja(r) == "dato_cruzado"]; der = sum(not r["w"] for r in R)
    bar = sum(v for k, v in C.items() if k != "ganada"); tot = sum(C[k] for k in ("mala_suerte", "error_precio", "sorpresa", "sin_ventaja"))
    EP = [r for r in R if r["clv0"] is not None and r["clv0"] < -.5]
    return dict(calificados=len(R), derrotas_reales=der, total_que_se_mostraba=tot, suma_de_las_barras=bar, por_codigo=dict(C),
                cruzados=dict(total=len(X), ganados=sum(r["w"] for r in X), perdidos=sum(not r["w"] for r in X), detalle=[dict(id=r["id"], liga=r["league"], pick=r["label"], cuota=r["odds"], p=round(r["p_nv"], 3), resultado=r["status"]) for r in X]),
                explicacion=f"Las barras sumaban los 4 códigos de derrota ({tot}) más «dato cruzado» ({len(X)}), que se asigna sin mirar el resultado: {sum(r['w'] for r in X)} de esos {len(X)} picks GANARON. "
                            f"El total además omitía {sum(not r['w'] for r in X)} derrota real con dato cruzado. Derrotas reales: {der}.",
                sin_ventaja=dict(Counter("sin CLV: " + (r["clv_status"] or "—") if r["clv0"] is None else "CLV entre −0.5 y +0.5" for r in R if vieja(r) == "sin_ventaja")),
                clv_malo_tambien_gana=dict(n=len(EP), ganados=sum(r["w"] for r in EP), perdidos=sum(not r["w"] for r in EP), nota="El mismo defecto (CLV < −0.5) aparece casi igual en ganados y perdidos: no es la causa de la derrota, es una mala compra."))


# ---------------------------------------------------------------- 2) cada «error de precio», uno por uno
def precio(c):
    R, L = cargar(c); ext = defaultdict(list)
    for lg, e, b, m, s, ln, pr, ts in c.execute("SELECT league,eid,book,market,side,line,price,ts FROM ext_odds WHERE provider='propline' ORDER BY ts"): ext[(lg, e, b, m, s)].append((ts, ln, pr))
    def respaldo(r):
        """¿La MISMA casa, por una segunda fuente, publicó en ±90 min un precio ≥ 99 % del registrado? None = no hay con qué comparar."""
        if r["book"] not in AN or r["book"] == "Pinnacle": return None
        X = [p for ts, ln, p in ext.get((r["league"], r["eid"], r["book"].lower(), r["market"], r["selection"]), ()) if abs(ts - r["t"]) <= 5400 and (r["market"] == "ml" or ln == r["line"])]
        return None if not X else any(dec(p) >= .99 * r["d"] for p in X)
    def vigente(r):
        """¿La casa todavía tenía ese precio al registrarlo? None = la casa no está en la tabla de líneas."""
        b = AN.get(r["book"]); u = r["u0"].get((b, r["selection"])) if b else None
        if not u: return None
        return (r["market"] == "ml" or u[0] == r["line"]) and abs(dec(u[1]) / r["d"] - 1) <= .01
    def causa(r):
        if respaldo(r) is False or (r["clv1"] is not None and r["clv1"] >= -.5) or (r["pr"] is not None and r["p_nv"] is not None and abs(r["pr"] - r["p_nv"]) > .015): return "datos incorrectos"
        if r["pc"] is None: return "identificación de mercado"
        if vigente(r) is False: return "cuota desactualizada"
        if r["pr"] is None: return "sin Pinnacle comparable al registrar"
        return "margen de la casa" if (r["pc"] - r["pr"]) * 100 >= -.5 else "movimiento posterior"
    def det(r):
        if respaldo(r) is False: return "la segunda fuente no respalda esa cuota"
        if r["clv1"] is not None and r["clv1"] >= -.5: return "el cierre estaba mal calculado: con el correcto ya no hay CLV negativo"
        if r["pr"] is not None and r["p_nv"] is not None and abs(r["pr"] - r["p_nv"]) > .015: return "la probabilidad guardada no era la de Pinnacle a esa hora"
        if r["pc"] is None: return "el cierre que se usó era de otra línea o de un 1X2 sin empate"
        if vigente(r) is False: return "la casa ya publicaba otro precio"
        if r["pr"] is None:
            a = r["u0"].get(("pin", r["selection"])); return "Pinnacle tenía otra línea" if a and r["market"] != "ml" and a[0] != r["line"] else "Pinnacle todavía no publicaba ese mercado"
        return "sin contar el margen, el precio no empeoró" if (r["pc"] - r["pr"]) * 100 >= -.5 else "Pinnacle se movió en contra después de registrar"
    M = [r for r in R if r["clv0"] is not None and r["clv0"] < -.5 and not r["cruzado"]]; E = [r for r in M if not r["w"]]
    for r in M: r["causa"], r["det"] = causa(r), det(r); r["margen"] = (r["pr"] - r["q"]) * 100 if r["pr"] is not None else None; r["mov"] = (r["pc"] - r["pr"]) * 100 if r["pr"] is not None and r["pc"] is not None else None
    with open(os.path.join(DST, "evidencia_errores_precio.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f); w.writerow("id fecha_utc liga mercado pick casa cuota_americana prob_implicita pinnacle_al_registrar pinnacle_al_cierre clv_publicado clv_corregido margen_pagado movimiento_posterior causa detalle prob_de_perder_al_cierre".split())
        import time
        for r in E: w.writerow([r["id"], time.strftime("%Y-%m-%d %H:%M", time.gmtime(r["start_ts"])), r["league"], r["market"], r["label"], r["book"], r["odds"], *(None if x is None else round(100 * x, 2) for x in (r["q"], r["pr"], r["pc"])),
                                *(None if x is None else round(x, 2) for x in (r["clv0"], r["clv1"], r["margen"], r["mov"])), r["causa"], r["det"], None if r["pc"] is None else round(100 * (1 - r["pc"]), 1)])
    def tabla(X): n = len(X); return {k: dict(n=v, pct=r1(v / n)) for k, v in Counter(r["causa"] for r in X).most_common()}
    def fila(X):
        Y = [r for r in X if r["pc"] is not None]; y = np.array([r["w"] for r in Y], float); p = np.array([r["pc"] for r in Y]); g = [r["league"] + r["eid"] for r in Y]
        return dict(n=len(Y), ganados=int(y.sum()), esperados=round(float(p.sum()), 1), dif_pp=r1((y - p).mean()), dif_ic95=[r1(a) for a in boot_media(y - p, g)], p=round(p_media(y - p, g, float((p * (1 - p)).sum())), 4))
    A = [r for r in R if r["pr"] is not None and r["pc"] is not None and not r["cruzado"]]; mv = np.array([(r["pc"] - r["pr"]) * 100 for r in A]); mg = np.array([(r["pr"] - r["q"]) * 100 if r["q"] else np.nan for r in A]); g = [r["league"] + r["eid"] for r in A]
    U = [r for r in M if r["units"] is not None and r["pr"] is not None and r["pc"] is not None]
    cm, cv = sum(r["pr"] * r["d"] - 1 for r in U), sum((r["pc"] - r["pr"]) * r["d"] for r in U); real = sum(r["units"] for r in U)
    X = [r for r in E if r["mov"] is not None and r["margen"] is not None]
    return dict(auditados=len(E), por_causa=tabla(E), ganados_con_el_mismo_defecto=dict(n=len(M) - len(E), por_causa=tabla([r for r in M if r["w"]])), casa=dict(Counter(r["book"] for r in E).most_common(8)),
                subcausas=dict(Counter(r["det"] for r in E).most_common()), identificacion_de_mercado=sum(r["causa"] == "identificación de mercado" for r in E),
                segunda_fuente=dict(Counter({None: "sin segunda fuente a esa hora", True: "respaldada", False: "no respaldada"}[respaldo(r)] for r in E)),
                descomposicion=dict(n=len(X), clv_medio=round(float(np.mean([r["clv1"] for r in X])), 2), margen_medio=round(float(np.mean([r["margen"] for r in X])), 2), movimiento_medio=round(float(np.mean([r["mov"] for r in X])), 2),
                                    nota="CLV = margen pagado + movimiento posterior, exacto y en puntos porcentuales."),
                variabilidad=dict(todos_con_el_defecto=fila(M), nota="Con la probabilidad del CIERRE (que ya trae el movimiento en contra), ¿ganaron menos de lo que tocaba? Si el intervalo cruza 0, perder fue azar y el precio sólo cambió cuánto se pagó."),
                costo_en_unidades=dict(n=len(U), resultado_real=round(real, 2), por_margen=round(cm, 2), por_movimiento=round(cv, 2), resto_azar=round(real - cm - cv, 2)),
                todos_los_picks=dict(n=len(A), movimiento_medio=round(float(mv.mean()), 3), ic95=[round(a, 3) for a in boot_media(mv, g)], en_contra=int((mv < -.5).sum()), a_favor=int((mv > .5).sum()), igual=int((abs(mv) <= .5).sum()),
                                     margen_medio=round(float(np.nanmean(mg)), 2), nota="Incluye ganados y perdidos: si el movimiento medio es negativo, los picks llegan tarde al mercado de forma sistemática."))


# ---------------------------------------------------------------- 3) cada señal en los picks registrados
def _dir(r, k): return {"a_favor": 1, "en_contra": -1}.get(r["v"].get(k), 0)


def senales(c):
    R, _ = cargar(c); S = [r for r in R if r["v"]]; limpio = [r for r in S if r["propia"] and not r["cruzado"]]; o = dict(con_senales=len(S), sin_senales=len(R) - len(S), ajenas=sum(not r["propia"] for r in S), limpios=len(limpio),
        ajenas_por_nivel=dict(Counter(f"{r['type']}·{r['tier'] or 'legado'}" for r in S if not r["propia"])), nota_ajenas="Las señales se guardaban una vez por partido (las del pick principal) y se copiaban a todos los picks de ese partido, aunque fueran de otro mercado o del lado contrario.")
    def junta(X, k):
        A, B = [r for r in X if _dir(r, k) == 1], [r for r in X if _dir(r, k) == -1]
        Z = [dict(r, w=r["w"] if _dir(r, k) == 1 else not r["w"], p0=None if r["p0"] is None else r["p0"] if _dir(r, k) == 1 else 1 - r["p0"]) for r in A + B]; t = medir(Z)
        for z in ("roi", "roi_ic95", "unidades", "clv", "clv_ic95", "clv_n", "cuota", "mov", "mov_ic95"): t.pop(z, None)
        return dict(total=t, a_favor=medir(A), en_contra=medir(B, -1))
    for nom, X in (("publicado", S), ("limpio", limpio)):
        T = {k: junta(X, k) for k in SEN}; bh([T[k][z] for k in SEN for z in ("total", "a_favor", "en_contra")]); o[nom] = T
    o["pruebas"] = 3 * len(SEN); X = [r for r in limpio if r["p0"] is not None]
    o["ablacion"] = ablacion([dict(y=float(r["w"]), p=r["p0"], g=r["league"] + r["eid"], t=r["start_ts"], s=[_dir(r, k) for k in SEN], u=r["units"]) for r in X], list(SEN))
    # la regla «contra el público»: ¿se sostuvo después de escribirla? (4-dic-2026 00:00 UTC)
    corte = 1796342400; P = [r for r in limpio if _dir(r, "publico") == -1]
    o["regla_publico"] = dict(antes=medir([r for r in P if r["created_at"] < corte]), despues=medir([r for r in P if r["created_at"] >= corte]), nota="La regla se escribió mirando el récord hasta el 4-dic (30 % de acierto contra 44 % esperado). Lo que cuenta es lo de después.")
    return o


# ---------------------------------------------------------------- ablación cronológica (se usa con picks y con todos los partidos)
def ajustar(X, y, off, lam=10.0):
    w = np.zeros(X.shape[1])
    for _ in range(40):
        p = sig(off + X @ w); H = (X * (p * (1 - p))[:, None]).T @ X + lam * np.eye(X.shape[1]); d = np.linalg.solve(H, X.T @ (p - y) + lam * w); w -= d
        if abs(d).max() < 1e-9: break
    return w


def ll(p, y): p = np.clip(p, 1e-6, 1 - 1e-6); return -(y * np.log(p) + (1 - y) * np.log(1 - p))


def fuera(F, cols, extra=None, ini=.4, k=6):
    """Pérdida logarítmica por fila en ventanas que avanzan en el tiempo: sólo se ajusta con partidos ya terminados."""
    F = sorted(F, key=lambda r: r["t"]); y = np.array([r["y"] for r in F]); p = np.array([r["p"] for r in F]); X = np.array([[r["s"][j] for j in cols] + ([e(r) for e in extra] if extra else []) for r in F], float).reshape(len(F), -1); t = np.array([r["t"] for r in F])
    n = len(F); cor = [int(n * (ini + (1 - ini) * i / k)) for i in range(k + 1)]; out, idx = [], []
    for a, b in zip(cor, cor[1:]):
        tr = np.where(t[:a] + 6 * 3600 < t[a])[0]
        w = ajustar(X[tr], y[tr], logit(p[tr])) if X.shape[1] else None
        q = sig(logit(p[a:b]) + X[a:b] @ w) if w is not None else p[a:b]; out.append(ll(q, y[a:b])); idx += range(a, b)
    return np.concatenate(out), [F[i]["g"] for i in idx]


def ablacion(F, noms):
    if len(F) < 150: return dict(n=len(F), nota="muestra insuficiente para separar entrenamiento y prueba")
    J = list(range(len(noms))); base, g = fuera(F, []); todo, _ = fuera(F, J); T = []
    def cmp(a, b, nom, tipo):
        d = a - b; ic = boot_media(d, g); T.append(dict(senal=nom, tipo=tipo, delta=round(float(d.mean()), 5), ic95=[round(x, 5) for x in ic], p=round(p_media(d, g), 4) if abs(d).sum() > 0 else None, activa=None)); return T[-1]
    cmp(todo, base, "todas juntas", "contra Pinnacle")
    for j, k in enumerate(noms):
        x = cmp(fuera(F, [j])[0], base, k, "agregar sólo ésta"); x["activa"] = sum(1 for r in F if r["s"][j])
        x = cmp(fuera(F, [i for i in J if i != j])[0], todo, k, "quitar ésta"); x["activa"] = sum(1 for r in F if r["s"][j])
    m = bh(T); return dict(n=len(F), partidos=len({r["g"] for r in F}), n_prueba=len(base), logloss_pinnacle=round(float(base.mean()), 5), logloss_con_todas=round(float(todo.mean()), 5), pruebas=m, filas=T,
                           lectura="«agregar»: negativo = mejora a Pinnacle. «quitar»: positivo = la señal ayudaba, negativo = estorbaba.")


# ---------------------------------------------------------------- 4) las mismas señales en TODOS los partidos (sin elegir picks)
def filas_universo(c, h=3):
    """Una fila por partido y mercado, h horas antes: Pinnacle de ese momento y las señales con las reglas de la app. Lado: local / Más."""
    G = [dict(r) for r in c.execute("SELECT league,eid,start_ts,home,away,home_id,away_id,final_home,final_away,sport FROM predictions WHERE status='GRADED' AND final_home IS NOT NULL AND sport<>'tenis' AND league NOT IN ('atp','wta') ORDER BY start_ts")]
    L = Lineas(c, {(g["league"], g["eid"]) for g in G}, ["pin"]); SP = defaultdict(list)
    for lg, e, m, s, tk, mo, ts in c.execute("SELECT league,eid,market,side,tickets,money,ts FROM splits ORDER BY ts"): SP[(lg, e, m)].append((ts, s, tk, mo))
    H = defaultdict(list)                       # historial por equipo: (ts, a favor, en contra)
    for g in G: H[(g["league"], g["home"])].append((g["start_ts"], g["final_home"], g["final_away"])); H[(g["league"], g["away"])].append((g["start_ts"], g["final_away"], g["final_home"]))
    for lg, st, a, b, x, y in c.execute("SELECT league,start_ts,home,away,hg,ag FROM fut_partido WHERE hg IS NOT NULL"): H[(lg, a)].append((st, x, y)); H[(lg, b)].append((st, y, x))
    for k in H: H[k] = sorted(set(H[k]))
    INJ = defaultdict(list)
    for lg, pid, tm, ts, kd, nw in c.execute("SELECT league,pid,team_id,ts,kind,new FROM inj_events ORDER BY ts"): INJ[(lg, tm)].append((ts, pid, kd, nw))
    def bajas(lg, tm, t):
        d = {}
        for ts, pid, kd, nw in INJ.get((lg, str(tm)), ()):
            if ts > t: break
            if kd == "salio": d.pop(pid, None)
            else: d[pid] = nw
        return sum(1 for v in d.values() if (v or "").lower() in ("out", "injured reserve", "suspension")) if (lg, str(tm)) in INJ else None
    F = []
    for g in G:
        lg, e, T = g["league"], g["eid"], g["start_ts"] - h * 3600; pv = {s: [x for x in H[(lg, g[s])] if x[0] < T - 3 * 3600] for s in ("home", "away")}
        def forma(s): u = pv[s][-5:]; return sum(a > b for _, a, b in u) / len(u) if len(u) >= 3 else None
        fh, fa = forma("home"), forma("away"); fo = 0 if fh is None or fa is None else 1 if fh > fa + .05 else -1 if fh + .05 < fa else 0
        dd = [None if not pv[s] else int((g["start_ts"] - 6 * 3600) // 86400 - (pv[s][-1][0] - 6 * 3600) // 86400) - 1 for s in ("home", "away")]; de = 0
        if None not in dd and lg in ("nba", "nhl", "nfl") and max(dd) < 15: de = -1 if dd[0] == 0 and dd[1] > 0 and lg != "nfl" else 1 if dd[1] == 0 and dd[0] > 0 and lg != "nfl" else 1 if dd[0] >= dd[1] + 2 else -1 if dd[1] >= dd[0] + 2 else 0
        bh_, ba = bajas(lg, g["home_id"], T), bajas(lg, g["away_id"], T); le = 0 if bh_ is None or ba is None else -1 if bh_ > ba + 1 else 1 if ba > bh_ + 1 else 0
        for m in ("ml", "spread", "total"):
            seq = L.d.get((lg, e, m))
            if not seq: continue
            s1, s2 = ("over", "under") if m == "total" else ("home", "away"); u, o = L.en(lg, e, m, T), L.en(lg, e, m, seq[0][0] + 1); cl = L.en(lg, e, m, g["start_ts"] - 1)
            if ("pin", s1) not in u or ("pin", s2) not in u: continue
            ln = u[("pin", s1)][0]; p = L.nv(u, lg, m, s1, ln); p2 = L.nv(u, lg, m, s2, u[("pin", s2)][0])
            if p is None or p2 is None or T - max(u[("pin", s1)][2], u[("pin", s2)][2]) > 36 * 3600: continue
            x = g["final_home"] - g["final_away"] if m != "total" else g["final_home"] + g["final_away"]; mrg = x if m == "ml" else x + ln if m == "spread" else x - ln
            if m != "ml" and (mrg == 0 or abs(ln * 2 - round(ln * 2)) > 1e-9): continue            # push o cuartos de línea
            if m == "ml" and mrg == 0 and "." not in lg: continue
            po = L.nv(o, lg, m, s1, o[("pin", s1)][0]) if ("pin", s1) in o else None; mo = 0
            if ("pin", s1) in o:
                if m == "ml": mo = 0 if po is None else 1 if p - po >= .005 else -1 if p - po <= -.005 else 0
                else: dl = (o[("pin", s1)][0] - ln) if m == "spread" else (ln - o[("pin", s1)][0]); mo = 1 if dl > .25 else -1 if dl < -.25 else 0
            sp = {}
            for ts, s, tk, mn in SP.get((lg, e, m), ()):
                if ts <= T: sp[s] = (tk, mn)
            rl = pu = 0
            for s, sg in ((s1, 1), (s2, -1)):
                tk, mn = sp.get(s, (None, None))
                if tk is not None and mn is not None and mn - tk >= 15 and mn >= 50: rl = sg
                if tk is not None and tk <= 35: pu = -sg
            if sp.get(s1, (None,))[0] is not None and sp.get(s2, (None,))[0] is not None and sp[s1][0] <= 35 and sp[s2][0] <= 35: pu = 0
            fr = fo
            if m == "total":
                a = [sum(x1 + x2 for _, x1, x2 in pv[s][-5:]) / len(pv[s][-5:]) for s in ("home", "away") if pv[s][-5:]]; z = sum(a) / len(a) if len(a) == 2 else None
                fr = 0 if z is None else 1 if z > ln + .5 else -1 if z < ln - .5 else 0
            F.append(dict(ln=ln, y=float(mrg > 0), p=p, p2=p2, y2=float(mrg < 0), g=lg + e, lg=lg, m=m, t=g["start_ts"], d1=dec(u[("pin", s1)][1]), d2=dec(u[("pin", s2)][1]), pc=L.nv(cl, lg, m, s1, ln), s=[mo, rl, pu, le if m != "total" else 0, fr, de if m != "total" else 0]))
    return F


USEN = ["movimiento", "rlm", "publico", "lesiones", "tendencias", "fisico"]


def universo(c):
    F = filas_universo(c); o = dict(n=len(F), partidos=len({r["g"] for r in F}), por_liga=dict(Counter(r["lg"] if "." not in r["lg"] else "fútbol" for r in F)), horas_antes=3); T = []
    for j, k in enumerate(USEN):
        for m in ("todos", "ml", "spread", "total"):
            X = [r for r in F if r["s"][j] and (m == "todos" or r["m"] == m)]
            if len(X) < 30: continue
            y = np.array([r["y"] if r["s"][j] > 0 else r["y2"] for r in X]); p = np.array([r["p"] if r["s"][j] > 0 else r["p2"] for r in X]); d = np.array([r["d1"] if r["s"][j] > 0 else r["d2"] for r in X]); g = [r["g"] for r in X]; ic = boot_media(y - p, g); u = y * d - 1; b = boot_media(u, g)
            q = [((r["pc"] - r["p"]) * 100 * (1 if r["s"][j] > 0 else -1), r["g"]) for r in X if r["pc"] is not None and "." not in r["lg"]]
            T.append(dict(senal=k, mercado=m, n=len(X), partidos=len(set(g)), acierto=r1(y.mean()), esperado=r1(p.mean()), dif=r1((y - p).mean()), dif_ic95=[r1(a) for a in ic], p=round(p_media(y - p, g, float((p * (1 - p)).sum())), 4), cuota=round(float(d.mean()), 2),
                          roi=r1(u.mean()), roi_ic95=[r1(a) for a in b], mov_cierre=round(float(np.mean([a for a, _ in q])), 2) if q else None))
    o["pruebas"] = bh(T); o["senales"] = T; o["ablacion"] = dict(todos=ablacion(F, USEN), **{m: ablacion([r for r in F if r["m"] == m], USEN) for m in ("ml", "spread", "total")})
    return o


# ---------------------------------------------------------------- 5) interacciones, sin escoger ganadoras
def interacciones(c):
    F = sorted(filas_universo(c), key=lambda r: r["t"]); n = len(F); h = int(n * .6); J = range(len(USEN)); pares = [(i, j) for i in J for j in J if i < j]
    S = np.array([r["s"] for r in F], float); y = np.array([r["y"] for r in F]); p = np.array([r["p"] for r in F]); g = [r["g"] for r in F]
    Z = np.array([[r["s"][i] if r["s"][i] and r["s"][i] == r["s"][j] else 0 for i, j in pares] for r in F], float)       # las dos señales apuntan al mismo lado
    tr = np.array([r["t"] + 6 * 3600 < F[h]["t"] for r in F]); te = np.arange(n) >= h; T = []
    wa = ajustar(S[tr], y[tr], logit(p[tr])); la = ll(sig(logit(p[te]) + S[te] @ wa), y[te]); lp = ll(p[te], y[te]); gt = [g[i] for i in np.where(te)[0]]
    def lado(k, ix): z = Z[ix, k]; a = z != 0; return a, np.where(z > 0, y[ix], 1 - y[ix]) - np.where(z > 0, p[ix], 1 - p[ix])      # acierto − esperado (en fútbol 1X2 el lado visitante se aproxima con 1 − p)
    for k, (i, j) in enumerate(pares):
        a, e = lado(k, tr); b, f = lado(k, te); X = np.column_stack([S, Z[:, k]]); w = ajustar(X[tr], y[tr], logit(p[tr])); l = ll(sig(logit(p[te]) + X[te] @ w), y[te]); d = l - la
        T.append(dict(par=f"{USEN[i]} + {USEN[j]}", n_ajuste=int(a.sum()), n_prueba=int(b.sum()), dif_ajuste=r1(e[a].mean()) if a.any() else None, dif_prueba=r1(f[b].mean()) if b.any() else None, delta=round(float(d.mean()), 5), ic95=[round(x, 5) for x in boot_media(d, gt)], p=round(p_media(d, gt), 4) if abs(d).sum() > 1e-9 else None))
    m = bh(T); V = [t for t in T if t["n_ajuste"] >= 30]; mejor = max(V, key=lambda t: t["dif_ajuste"]) if V else None
    rng = np.random.default_rng(32); U = rng.random((1000, n)) < p; ok = [k for k, t in enumerate(T) if t["n_ajuste"] >= 30]; sim = np.max([np.where(Z[tr][:, k] > 0, U[:, tr], ~U[:, tr])[:, Z[tr][:, k] != 0].mean(1) - np.where(Z[tr][:, k] > 0, p[tr], 1 - p[tr])[Z[tr][:, k] != 0].mean() for k in ok], axis=0)
    r = [(t["dif_ajuste"], t["dif_prueba"]) for t in T if t["n_ajuste"] >= 30 and t["n_prueba"] >= 20]
    return dict(n=n, n_ajuste=int(tr.sum()), n_prueba=int(te.sum()), pares=len(pares), pruebas=m, filas=T, pasan_bh=[t["par"] for t in T if t.get("pasa_bh") and t["delta"] < 0], logloss=dict(pinnacle=round(float(lp.mean()), 5), senales_sumadas=round(float(la.mean()), 5)),
                mejor_en_ajuste=mejor, azar=dict(mejor_par_por_azar_media=r1(sim.mean()), p95=r1(np.quantile(sim, .95)), nota="Mejor de todos los pares si NINGUNA señal sirviera (1,000 simulaciones con la probabilidad de Pinnacle)."),
                correlacion_ajuste_prueba=round(float(np.corrcoef(*zip(*r))[0, 1]), 2) if len(r) > 3 else None)


# ---------------------------------------------------------------- 6) rotaciones y cambios de rol en la NBA
def nba(c):
    R = [dict(r) for r in c.execute("SELECT p.*,e.hechos,e.detalle FROM prop_picks p JOIN prop_errores e ON e.pick_id=p.id WHERE p.status IN ('GANADO','PERDIDO') ORDER BY p.start_ts")]
    B = defaultdict(dict); jue = {}
    for r in c.execute("SELECT * FROM li_box"): B[(r["team"], r["eid"])][r["pid"]] = dict(r); jue[(r["team"], r["eid"])] = r["ts"]
    HP = defaultdict(list)
    for (t, e), b in B.items():
        for p, z in b.items():
            if (z["min"] or 0) > 0: HP[p].append((z["ts"], z["min"], t, (z["fga"] or 0) + .44 * (z["fta"] or 0) + (z["tov"] or 0), z["tit"]))
    for p in HP: HP[p].sort()
    prev = lambda p, ts: [x for x in HP[p] if x[0] < ts][-10:]
    # tasa base: ¿con qué frecuencia pasa en CUALQUIER partido, haya pick o no?
    nr = tot = 0; um = [0, 0]; T0 = min(r["start_ts"] for r in R)
    for (t, e), b in B.items():
        if jue[(t, e)] < T0: continue
        k = False
        for p, z in b.items():
            v = prev(p, z["ts"])
            if len(v) < 10 or (z["min"] or 0) <= 0: continue
            mm = sum(x[1] for x in v) / len(v)
            if mm >= 20 and z["min"] < .5 * mm: k = True
            if mm >= 12 and z["min"] >= 12:
                us = sum(x[3] for x in v) / max(sum(x[1] for x in v), 1); u = (z["fga"] + .44 * z["fta"] + z["tov"]) / z["min"] / max(us, 1e-6); um[0] += not .64 <= u <= 1.40; um[1] += 1
        tot += 1; nr += k
    INJ = defaultdict(list)
    for pid, tm, ts, kd, nw in c.execute("SELECT pid,team_id,ts,kind,new FROM inj_events WHERE league='nba' ORDER BY ts"): INJ[tm].append((ts, pid, kd, nw))
    def duda(tm, t, yo):
        d = {}
        for ts, pid, kd, nw in INJ.get(tm, ()):
            if ts > t: break
            if kd == "salio": d.pop(pid, None)
            else: d[pid] = nw
        q = [p for p, v in d.items() if (v or "").lower() in ("questionable", "doubtful", "day-to-day")]; return sum(1 for p in q if p != yo and len(prev(p, t)) >= 5 and sum(x[1] for x in prev(p, t)) / len(prev(p, t)) >= 20)
    L = Lineas(c, {("nba", r["eid"]) for r in R}, ["pin"]); X = []
    for r in R:
        h = json.loads(r["hechos"]); d = json.loads(r["detalle"] or "{}"); tm = next((t for (t, e), b in B.items() if e == r["eid"] and str(r["aid"]) in b), None)
        if not tm: continue
        ts = r["start_ts"]; v = [g for (t, e), g in jue.items() if t == tm and g < ts - 3600]; u = L.en("nba", r["eid"], "spread", r["created_at"]); sp = u.get(("pin", "home")); yo = str(r["aid"]); p = prev(yo, ts)
        X.append(dict(r, h=h, w=r["status"] == "GANADO", p0=r["p_pin"], dv=dict(duda=duda(tm, r["created_at"], yo) > 0, duda_final=duda(tm, ts, yo) > 0, seguido=bool(v) and (ts - max(v)) < 36 * 3600, paliza=None if not sp else abs(sp[0]) >= 8, minutos_inestables=len(p) >= 5 and float(np.std([x[1] for x in p])) >= 6,
                 suplente=len(p) >= 5 and sum(x[4] or 0 for x in p) / len(p) < .5), real=d))
    def g(Y):
        if not Y: return dict(n=0)
        y = np.array([x["w"] for x in Y], float); p = np.array([x["p0"] for x in Y]); k = [x["eid"] for x in Y]; ic = boot_media(y - p, k); pv = p_media(y - p, k, float((p * (1 - p)).sum()))
        return dict(n=len(Y), partidos=len(set(k)), acierto=r1(y.mean()), esperado=r1(p.mean()), dif=r1((y - p).mean()), dif_ic95=[r1(a) for a in ic] if ic else None, p=round(pv, 4) if pv is not None else None)
    DESP = {k: g([x for x in X if k in x["h"]]) for k in ("rotaciones", "rol", "minutos", "lesiones", "alineaciones")}; DESP["ninguno"] = g([x for x in X if x["h"] == ["natural"]])
    ANT = {k: dict(si=g([x for x in X if x["dv"][k]]), no=g([x for x in X if x["dv"][k] is False or x["dv"][k] == False])) for k in ("duda", "seguido", "paliza", "minutos_inestables", "suplente")}
    bh([DESP[k] for k in DESP] + [ANT[k]["si"] for k in ANT])
    PRE = {}
    for ev in ("rotaciones", "rol"):
        PRE[ev] = {}
        for k in ANT:
            a, b = [ev in x["h"] for x in X if x["dv"][k]], [ev in x["h"] for x in X if x["dv"][k] is not None and not x["dv"][k]]
            if min(len(a), len(b)) < 10: PRE[ev][k] = dict(n_si=len(a), n_no=len(b), nota="muestra insuficiente"); continue
            pa, pb = np.mean(a), np.mean(b); q = (sum(a) + sum(b)) / (len(a) + len(b)); se = math.sqrt(q * (1 - q) * (1 / len(a) + 1 / len(b))); PRE[ev][k] = dict(n_si=len(a), n_no=len(b), con=r1(pa), sin=r1(pb), p=round(math.erfc(abs(pa - pb) / se / math.sqrt(2)), 4) if se else None)
    bh([PRE[e][k] for e in PRE for k in PRE[e]])
    DIR = defaultdict(lambda: [0, 0])                      # el uso por minuto casi ES el resultado: uso alto llena la línea, uso bajo la deja corta
    for x in X:
        if "rol" in x["h"]:
            u = float(next(w for w in x["real"]["rol"].split() if "%" in w).rstrip("%")); k = ("a favor del pick" if (u > 100) == (x["side"] == "over") else "en contra del pick"); DIR[k][0] += x["w"]; DIR[k][1] += 1
    lados = {ev: {l: g([x for x in X if ev in x["h"] and x["side"] == s]) for l, s in (("Más", "over"), ("Menos", "under"))} for ev in ("rotaciones", "rol")}
    return dict(n=len(X), partidos=len({x["eid"] for x in X}), conocido_despues=DESP, conocido_antes=ANT, por_lado=lados, rol_por_direccion={k: dict(ganados=a, n=b) for k, (a, b) in DIR.items()}, prediccion_del_evento=PRE, tasa_base=dict(equipos_partido=tot, con_rotacion_rara=r1(nr / tot), jugadores=um[1], uso_fuera_de_rango=r1(um[0] / um[1])),
                disponibilidad=dict(antes=["reporte de lesiones con hora (inj_events)", "alineación proyectada o confirmada con hora (lineup_snap)", "minutos y uso de partidos ANTERIORES (li_box con ts menor al inicio)", "descanso", "hándicap de Pinnacle"],
                                    despues=["minutos que jugó cada compañero (define «Rotaciones»)", "tiros, libres y pérdidas por minuto del jugador (define «Cambios de rol»)", "minutos reales del jugador", "quinteto real si no se había confirmado"]),
                nota="«Rotaciones» y «Cambios de rol» se calculan con el boxscore final. Describen lo que pasó; no pueden usarse para predecir ese mismo partido.")


# ---------------------------------------------------------------- 7) los mercados con peor rendimiento
def mercados(c):
    R, _ = cargar(c); K = defaultdict(list)
    for r in R:
        if r["units"] is None or not r["d"] or r["cruzado"]: continue
        K[("fútbol" if "." in r["league"] else r["league"], r["market"], r["selection"])].append(r)
    T = {" · ".join(k): medir(v) for k, v in K.items() if len(v) >= 20}; m = bh(list(T.values())); o = dict(segmentos=len(T), pruebas=m, tabla=dict(sorted(T.items(), key=lambda z: z[1].get("roi", 0))))
    for nom, k in (("futbol_ml_visitante", ("fútbol", "ml", "away")), ("nhl_spread_local", ("nhl", "spread", "home"))):
        X = K[k]; h = len(X) // 2; q = lambda f: {a: medir(Y) for a in dict.fromkeys(f(r) for r in X) if a is not None for Y in [[r for r in X if f(r) == a]]}
        esp = [r["p0"] * r["d"] - 1 for r in X if r["p0"] is not None]
        o[nom] = dict(total=medir(X), roi_que_tocaba=r1(np.mean(esp)), primera_mitad=medir(X[:h]), segunda_mitad=medir(X[h:]), por_nivel=q(lambda r: r["tier"] or "legado"), por_cuota=q(lambda r: "< 2.00" if r["d"] < 2 else "2.00–2.99" if r["d"] < 3 else "≥ 3.00"),
                      por_linea=q(lambda r: str(r["line"])) if k[1] == "spread" else None, sin_pinnacle_al_registrar=sum(r["pr"] is None for r in X), fechas=[min(r["created_at"] for r in X), max(r["created_at"] for r in X)])
        rng = np.random.default_rng(7); Y = [r for r in X if r["p0"] is not None]; p = np.array([r["p0"] for r in Y]); d = np.array([r["d"] for r in Y]); S = ((rng.random((20000, len(Y))) < p) * d - 1).mean(1); real = float(np.mean([r["units"] for r in Y]))
        o[nom]["azar"] = dict(prob_de_un_roi_asi_o_peor=r1((S <= real).mean()), rango95=[r1(np.quantile(S, .025)), r1(np.quantile(S, .975))], nota="20,000 repeticiones con la probabilidad de Pinnacle y las mismas cuotas.")
    # el peor de N segmentos, si todos fueran iguales a su probabilidad
    rng = np.random.default_rng(8); mn = np.full(4000, 9.0)
    for k, v in K.items():
        Y = [r for r in v if r["p0"] is not None]
        if len(Y) < 20: continue
        p = np.array([r["p0"] for r in Y]); d = np.array([r["d"] for r in Y]); mn = np.minimum(mn, ((rng.random((4000, len(Y))) < p) * d - 1).mean(1))
    o["peor_segmento_por_azar"] = dict(media=r1(mn.mean()), rango95=[r1(np.quantile(mn, .025)), r1(np.quantile(mn, .975))], nota="ROI del PEOR segmento de la tabla si ninguno tuviera un problema: eso es lo que se ve por mirar muchos a la vez.")
    F = filas_universo(c); U = {}
    # ¿lados cambiados o resultados mal puestos? Local −x debe ser menos probable que ganar; local +x, más probable
    PL = {r["g"]: r["p"] for r in F if r["m"] == "ml"}; H = [r for r in F if r["m"] == "spread" and r["g"] in PL and "." not in r["lg"]]; g2 = {x["league"] + x["eid"]: x["final_home"] - x["final_away"] for x in c.execute("SELECT league,eid,final_home,final_away FROM predictions WHERE final_home IS NOT NULL")}
    def mal(r):
        x = g2.get(r["league"] + r["eid"])
        if x is None: return False
        x = x if r["selection"] == "home" else -x; return ((x + (r["line"] or 0 if r["market"] == "spread" else 0)) > 0) != r["w"]
    DOS = K[("fútbol", "ml", "away")] + K[("nhl", "spread", "home")]
    o["revision_de_datos"] = dict(picks_recalificados=len(DOS), resultados_mal_puestos=sum(mal(r) for r in DOS), handicaps_revisados=Counter(r["lg"] for r in H), lados_cambiados=Counter(r["lg"] for r in H if (r["ln"] < 0 and r["p"] > PL[r["g"]] + .005) or (r["ln"] > 0 and r["p"] < PL[r["g"]] - .005)))
    for nom, f in (("futbol_ml_visitante", lambda r: "." in r["lg"] and r["m"] == "ml"), ("nhl_spread_local", lambda r: r["lg"] == "nhl" and r["m"] == "spread")):
        X = [r for r in F if f(r)]; vis = nom.startswith("fut"); y = np.array([r["y2"] if vis else r["y"] for r in X]); p = np.array([r["p2"] if vis else r["p"] for r in X]); d = np.array([r["d2"] if vis else r["d1"] for r in X]); g = [r["g"] for r in X]
        U[nom] = dict(n=len(X), acierto=r1(y.mean()), esperado=r1(p.mean()), dif=r1((y - p).mean()), dif_ic95=[r1(a) for a in boot_media(y - p, g)], roi_pinnacle=r1((y * d - 1).mean()), roi_ic95=[r1(a) for a in boot_media(y * d - 1, g)])
    o["todos_los_partidos"] = U
    return o


PARTES = dict(causas=causas, precio=precio, senales=senales, universo=universo, interacciones=interacciones, nba=nba, mercados=mercados)
if __name__ == "__main__":
    os.makedirs(DST, exist_ok=True); db, parte = sys.argv[1], sys.argv[2]
    if parte == "unir":
        o = {k: json.load(open(os.path.join(DST, f"evidencia_{k}.json"), encoding="utf-8")) for k in PARTES}; f = "evidencia.json"
        o = dict(experimento=32, base="picks calificados del 7-nov al 24-dic de 2026", **o)
    else:
        o = PARTES[parte](con(db)); f = f"evidencia_{parte}.json"
    json.dump(o, open(os.path.join(DST, f), "w", encoding="utf-8"), ensure_ascii=False, indent=1, default=float)
    if parte == "unir":
        for k in PARTES: os.remove(os.path.join(DST, f"evidencia_{k}.json"))
    else: print(json.dumps(o, ensure_ascii=False, default=float))
