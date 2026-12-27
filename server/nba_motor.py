"""Motor NBA de partido completo: estado de cada equipo antes de cada partido (nba-v1, experimento 33).

Recorre los partidos en orden y, ANTES de sumar cada resultado, calcula las variables previas. El laboratorio (lab/nba_modelos.py) y la app usan
esta misma clase, así que no puede haber una variable en el entrenamiento que en producción se calcule distinto.
Entrada: filas de li_box (una por jugador listado). De ahí salen puntos, posesiones, cuatro factores, descanso, viaje, quién juega y quién falta.

«Ausencias netas»: no cuenta quién falta hoy, sino qué cambió contra los últimos 20 partidos del equipo. Una baja de hace un mes ya está en su
rendimiento reciente. Un jugador traspasado cuenta como baja en su equipo viejo y como alta en el nuevo.
Nada de esto es una recomendación: son probabilidades de modelos en evaluación contra Pinnacle.
"""
from __future__ import annotations

import math
from collections import defaultdict, deque

import numpy as np

# equipo (id de ESPN): latitud, longitud, huso (horas contra el Este), altitud en metros
SEDE = {"1": (33.76, -84.40, 0, 320), "2": (42.37, -71.06, 0, 5), "3": (29.95, -90.08, -1, 0), "4": (41.88, -87.67, -1, 180), "5": (41.50, -81.69, 0, 200), "6": (32.79, -96.81, -1, 130),
        "7": (39.75, -105.01, -2, 1600), "8": (42.34, -83.06, 0, 180), "9": (37.77, -122.39, -3, 5), "10": (29.75, -95.36, -1, 15), "11": (39.76, -86.16, 0, 220), "12": (33.94, -118.34, -3, 30),
        "13": (34.04, -118.27, -3, 80), "14": (25.78, -80.19, 0, 2), "15": (43.05, -87.92, -1, 190), "16": (44.98, -93.28, -1, 250), "17": (40.68, -73.98, 0, 10), "18": (40.75, -73.99, 0, 10),
        "19": (28.54, -81.38, 0, 30), "20": (39.90, -75.17, 0, 5), "21": (33.45, -112.07, -2, 330), "22": (45.53, -122.67, -3, 10), "23": (38.58, -121.50, -3, 10), "24": (29.43, -98.44, -1, 200),
        "25": (35.46, -97.52, -1, 365), "26": (40.77, -111.90, -2, 1300), "27": (38.90, -77.02, 0, 10), "28": (43.64, -79.38, 0, 80), "29": (35.14, -90.05, -1, 80), "30": (35.23, -80.84, 0, 230)}
MEDIA = 112.0                                             # puntos por equipo con que arranca la liga; se actualiza sola
VENT = 20                                                 # partidos del equipo que definen «lo normal»
HL = 14.0                                                 # vida media (partidos) de los promedios de equipo
ARRASTRE = 0.65                                           # cuánto de lo aprendido pasa a la temporada siguiente
REPL = 0.32                                               # valor por minuto de un suplente de reemplazo
FACT = ("ort", "ritmo", "tiro", "per", "reo", "tl")       # propios; con «_c» lo que permite
VARS = ("elo_d", "kal_d", "bay_d", "net_d", "l5_d", "l10_d", "tiro_d", "per_d", "reo_d", "tl_d", "tiroc_d", "perc_d", "reoc_d", "tlc_d", "casa_d", "desc_d", "b2b_h", "b2b_a", "carga_d",
        "viaje_a", "huso_a", "altura", "vmin_d", "vval_d", "talento_d", "cont_d", "tit_d", "hhi_d", "sd_s", "fase")
VARS_T = ("pts_bay", "ritmo_s", "ort_s", "ortc_s", "l10_tot", "tiro_s", "tiroc_s", "per_s", "tl_s", "b2b_h", "b2b_a", "vval_s", "vmin_s", "altura", "fase")


def km(a, b):
    (x, y), (u, v) = (SEDE[a][:2], SEDE[b][:2]) if a in SEDE and b in SEDE else ((0, 0), (0, 0))
    x, y, u, v = map(math.radians, (x, y, u, v)); h = math.sin((u - x) / 2) ** 2 + math.cos(x) * math.cos(u) * math.sin((v - y) / 2) ** 2
    return 12742 * math.asin(math.sqrt(min(1, h)))


def valor(r):
    """Aporte de un jugador en un partido con lo que trae el boxscore (tipo «game score»; el modelo aprende cuánto pesa)."""
    return r["pts"] - .62 * r["fga"] - .33 * r["fta"] + .7 * r["oreb"] + .3 * (r["reb"] - r["oreb"]) + r["stl"] + .7 * r["ast"] + .7 * r["blk"] - r["tov"]


class Equipo:
    __slots__ = ("elo", "k_m", "k_v", "ew", "juegos", "margen", "totales", "sede", "ult", "temp", "casa", "cajas", "tit")

    def __init__(self):
        self.elo, self.k_m, self.k_v = 1500.0, 0.0, 36.0
        self.ew = {}; self.juegos = 0; self.margen = deque(maxlen=20); self.totales = deque(maxlen=20)
        self.sede, self.ult, self.temp, self.casa = None, deque(maxlen=8), None, [0.0, 0]
        self.cajas = deque(maxlen=VENT)                     # [{pid: minutos o −1 si fue decisión del entrenador}]
        self.tit = ()


class Motor:
    """m = Motor(); para cada partido en orden: x = m.variables(...) y luego m.suma(filas)."""

    def __init__(self):
        self.eq = defaultdict(Equipo); self.jug = {}; self.liga = dict(pts=MEDIA, ort=112.0, ritmo=99.0, tiro=.575, per=.135, reo=.235, tl=.25); self.local = 2.6
        self.bay = []                                       # (ts, local, visita, puntos local, puntos visita, neutral)
        self._bay_c = None; self.temp = None

    # -------------------------------------------------------------- guardar y recuperar el estado (para no recorrer 13 temporadas en cada corrida)
    def exporta(self):
        r = lambda v: [round(float(z), 5) for z in v]
        return dict(liga={k: round(v, 6) for k, v in self.liga.items()}, local=round(self.local, 5), temp=self.temp, jug={p: [r(x) for x in q] for p, q in self.jug.items() if q}, bay=[[int(g[0]), g[1], g[2], int(g[3]), int(g[4]), int(g[5])] for g in self.bay[-1400:]],
                    eq={t: dict(elo=round(E.elo, 4), k_m=round(E.k_m, 5), k_v=round(E.k_v, 5), ew={k: [round(v[0], 6), v[1]] for k, v in E.ew.items()}, juegos=E.juegos, margen=list(E.margen), totales=list(E.totales), sede=E.sede, ult=list(E.ult), temp=E.temp, casa=r(E.casa), cajas=list(E.cajas), tit=list(E.tit)) for t, E in self.eq.items()})

    @classmethod
    def importa(cls, d):
        m = cls(); m.liga, m.local, m.temp, m.bay = dict(d["liga"]), d["local"], d["temp"], [tuple(g) for g in d["bay"]]
        for p, q in d["jug"].items(): m.jug[p] = deque((tuple(x) for x in q), maxlen=12)
        for t, e in d["eq"].items():
            E = m.eq[t]; E.elo, E.k_m, E.k_v, E.juegos, E.sede, E.temp = e["elo"], e["k_m"], e["k_v"], e["juegos"], e["sede"], e["temp"]; E.ew = {k: tuple(v) for k, v in e["ew"].items()}
            E.margen, E.totales, E.ult, E.cajas = deque(e["margen"], maxlen=20), deque(e["totales"], maxlen=20), deque(e["ult"], maxlen=8), deque(e["cajas"], maxlen=VENT); E.casa, E.tit = list(e["casa"]), tuple(e["tit"])
        return m

    # -------------------------------------------------------------- jugadores
    def papel(self, pid):
        h = self.jug.get(pid)
        if not h or len(h) < 3: return None
        n = len(h); m = sum(x[0] for x in h) / n; t = sum(x[0] for x in h)
        return m, (sum(x[1] for x in h) + 60 * .40) / (t + 60)          # minutos y valor por minuto (encogido a la liga)

    def _alineacion(self, team, juegan, fuera):
        """juegan: ids que hoy están; si es None se usa fuera = {id: probabilidad de NO jugar}. → ausencias netas, talento, continuidad."""
        E = self.eq[team]; C = list(E.cajas); n = len(C); r = dict(vmin=0.0, vval=0.0, talento=0.0, cont=1.0, tit=0.0, hhi=0.0, det={})
        if n < 5: return r
        w = [.5 ** ((n - 1 - i) / 8) for i in range(n)]; s = sum(w); pool = {p for b in C for p in b} | set(juegan or ()); hoy = {}
        for p in pool:
            falta = float(fuera.get(p, 0.0)) if juegan is None else float(p not in juegan and p not in self._cd)       # probabilidad de no jugar
            f = sum(wi for wi, b in zip(w, C) if p not in b) / s; pj = self.papel(p)
            if not pj: continue
            if falta < 1 and pj[0] >= 3: hoy[p] = (pj[0] * (1 - falta), pj[1])
            d = falta - f
            if abs(d) < 1e-9: continue
            v = d * pj[0]; r["vmin"] += v; r["vval"] += v * (pj[1] - REPL); r["det"][p] = (d, *pj)
        top = sorted(hoy.items(), key=lambda kv: -kv[1][0])[:10]; tot = sum(v[0] for _, v in top)
        if tot > 60:
            r["talento"] = 240 * sum(v[0] * v[1] for _, v in top) / tot; r["hhi"] = sum((v[0] / tot) ** 2 for _, v in top) * 10
            u = [b for b in C[-5:]]; mm = sum(m for b in u for m in b.values() if m > 0); r["cont"] = sum(m for b in u for p, m in b.items() if m > 0 and p in hoy) / max(mm, 1)
        r["tit"] = float(sum(1 - (hoy[p][0] / max(self.papel(p)[0], 1e-9) if p in hoy else 0) for p in E.tit if self.papel(p))); return r

    # -------------------------------------------------------------- bayesiano jerárquico (ataque y defensa por equipo)
    def _bayes(self, ts):
        """Puntos = liga + ataque − defensa + local. Efectos con distribución previa normal: solución cerrada, con peso por antigüedad."""
        dia = (int(ts - 36000) // 86400) * 86400 + 36000; G = [g for g in self.bay if g[0] < dia and ts - g[0] < 400 * 86400]
        if len(G) < 60: return None
        key = (int(ts - 36000) // 86400, self.temp)                # una solución por día: los partidos de la misma noche no se conocen entre sí
        if self._bay_c and self._bay_c[0] == key: return self._bay_c[1]
        A = np.zeros((62, 62)); b = np.zeros(62); ix = lambda t: int(t) - 1
        ult = G[-1][0]; arr = np.array([(ix(h), ix(a), ph, pa, .5 ** ((ult - t) / 86400 / 45), 1 - ne) for t, h, a, ph, pa, ne in G])
        h, a = arr[:, 0].astype(int), arr[:, 1].astype(int); w = arr[:, 4]; X = np.zeros((2 * len(G), 62)); f = np.arange(len(G))
        X[f, h] = 1; X[f, 30 + a] = -1; X[f, 60] = 1; X[f, 61] = arr[:, 5] / 2
        g = f + len(G); X[g, a] = 1; X[g, 30 + h] = -1; X[g, 60] = 1; X[g, 61] = -arr[:, 5] / 2
        y = np.concatenate([arr[:, 2], arr[:, 3]]) - self.liga["pts"]; W = np.concatenate([w, w]) / 144.0
        A = (X * W[:, None]).T @ X; P = np.r_[np.full(60, 1 / 16.0), 1 / 25.0, 1 / 4.0]; m0 = np.zeros(62); m0[61] = 2.4
        A[np.diag_indices(62)] += P; b = (X * W[:, None]).T @ y + P * m0
        V = np.linalg.inv(A); r = (V @ b, V); self._bay_c = (key, r); return r

    # -------------------------------------------------------------- variables previas
    def variables(self, h, a, ts, juegan=None, fuera=None, cd=(), neutral=False):
        """juegan: {equipo: set(ids)} si se conoce; si no, fuera = {id: probabilidad de no jugar}. None si algún equipo tiene menos de 5 partidos."""
        H, A = self.eq[h], self.eq[a]; self._cd = set(cd); L = self.liga
        if len(H.margen) < 5 or len(A.margen) < 5: return None
        j = juegan or {}; f = fuera if isinstance(fuera, dict) else dict.fromkeys(fuera or (), 1.0); lh, la = self._alineacion(h, j.get(h), f), self._alineacion(a, j.get(a), f)
        e = lambda E, k: (E.ew.get(k, (L[k.split("_")[0]], 0)))[0] - L[k.split("_")[0]]
        prom = lambda q, n: sum(list(q)[-n:]) / min(len(q), n)
        x = dict(elo_d=(H.elo - A.elo) / 28.0, kal_d=H.k_m - A.k_m, kal_v=H.k_v + A.k_v, net_d=(e(H, "ort") - e(H, "ort_c")) - (e(A, "ort") - e(A, "ort_c")))
        x["l5_d"], x["l10_d"] = prom(H.margen, 5) - prom(A.margen, 5), prom(H.margen, 10) - prom(A.margen, 10)
        for k in FACT[2:]: x[k + "_d"], x[k + "c_d"] = 100 * (e(H, k) - e(A, k)), 100 * (e(H, k + "_c") - e(A, k + "_c"))
        c = lambda E: E.casa[0] / (E.casa[1] + 20)
        x["casa_d"] = 0.0 if neutral else c(H) + c(A)
        d = lambda E: min((ts - E.ult[-1]) / 86400, 7) if E.ult else 7
        dh, da = d(H), d(A); x["desc_d"] = min(dh, 4) - min(da, 4); x["b2b_h"], x["b2b_a"] = float(dh < 1.6), float(da < 1.6)
        n7 = lambda E: sum(1 for t in E.ult if ts - t < 7 * 86400); x["carga_d"] = float(n7(H) - n7(A))
        x["viaje_a"] = (km(A.sede or a, h) - km(H.sede or h, h)) / 1000; x["huso_a"] = float(abs(SEDE.get(h, (0, 0, 0, 0))[2] - SEDE.get(A.sede or a, (0, 0, 0, 0))[2]))
        x["altura"] = 0.0 if neutral else max(SEDE.get(h, (0, 0, 0, 0))[3] - max(SEDE.get(a, (0, 0, 0, 0))[3], 300), 0) / 1000
        x["vmin_d"], x["vval_d"], x["talento_d"] = (la["vmin"] - lh["vmin"]) / 10, la["vval"] - lh["vval"], lh["talento"] - la["talento"]
        x["cont_d"], x["tit_d"], x["hhi_d"] = lh["cont"] - la["cont"], la["tit"] - lh["tit"], lh["hhi"] - la["hhi"]
        sd = lambda q: math.sqrt(sum((v - sum(q) / len(q)) ** 2 for v in q) / len(q)); x["sd_s"] = (sd(H.margen) + sd(A.margen)) / 2; x["fase"] = min(H.juegos, A.juegos) / 82
        B = self._bayes(ts); x["local"] = 0.0 if neutral else self.local
        if B:
            m, V = B; i, k = int(h) - 1, int(a) - 1; z = np.zeros((2, 62)); s = 0.0 if neutral else .5
            z[0, [i, 30 + k, 60, 61]] = 1, -1, 1, s; z[1, [k, 30 + i, 60, 61]] = 1, -1, 1, -s; mu = z @ m + L["pts"]; S = z @ V @ z.T
            x["bay_d"], x["pts_bay"], x["bay_v"] = float(mu[0] - mu[1]) - x["local"], float(mu.sum()), float(S[0, 0] + S[1, 1] - 2 * S[0, 1])
        else: x["bay_d"], x["pts_bay"], x["bay_v"] = x["kal_d"], 2 * L["pts"], 8.0
        # total: ritmo y eficiencia de ambos
        for k, n in (("ritmo", "ritmo_s"), ("ort", "ort_s")): x[n] = e(H, k) + e(A, k)
        x["ortc_s"] = e(H, "ort_c") + e(A, "ort_c"); x["l10_tot"] = prom(H.totales, 10) + prom(A.totales, 10) - 4 * L["pts"]
        for k in ("tiro", "per", "tl"): x[k + "_s"] = 100 * (e(H, k) + e(A, k))
        x["tiroc_s"] = 100 * (e(H, "tiro_c") + e(A, "tiro_c")); x["vval_s"], x["vmin_s"] = lh["vval"] + la["vval"], (lh["vmin"] + la["vmin"]) / 10
        # puntos por posesión con el cruce de ataque y defensa (M17)
        po = L["ritmo"] + e(H, "ritmo") + e(A, "ritmo"); oh, oa = L["ort"] + e(H, "ort") + e(A, "ort_c"), L["ort"] + e(A, "ort") + e(H, "ort_c")
        x["pos_ritmo"], x["pos_h"], x["pos_a"] = po, po * oh / 100 + x["local"] / 2, po * oa / 100 - x["local"] / 2
        x["_ali"] = {h: lh, a: la}; return x

    # -------------------------------------------------------------- resultado
    def _nueva(self, t):
        E = self.eq[t]; E.elo = 1500 + ARRASTRE * (E.elo - 1500); E.k_m *= ARRASTRE; E.k_v = E.k_v * ARRASTRE ** 2 + 14
        E.ew = {k: (self.liga[k.split("_")[0]] + ARRASTRE * (v - self.liga[k.split("_")[0]]), min(n, 8)) for k, (v, n) in E.ew.items()}; E.juegos = 0; E.ult.clear(); E.sede = None

    def cambia_temporada(self, temp, *equipos):
        for t in equipos:
            if self.eq[t].temp != temp:
                if self.eq[t].temp is not None: self._nueva(t)
                self.eq[t].temp = temp

    def suma(self, filas, neutral=False):
        """filas: las de UN partido terminado (dict con las columnas de li_box)."""
        F = {}
        for r in filas: F.setdefault(r["team"], []).append(r)
        if len(F) != 2: return None
        h = next((t for t, L in F.items() if L[0]["loc"]), None)
        if h is None: return None
        a = next(t for t in F if t != h); ts, temp = filas[0]["ts"], filas[0]["temp"]; S = {}
        for t, L in F.items():
            s = {k: sum(r[k] for r in L) for k in ("pts", "fga", "fta", "tov", "oreb", "reb", "min")}
            if s["fga"] < 40: return None
            S[t] = s
        self.cambia_temporada(temp, h, a)
        mar, tot = S[h]["pts"] - S[a]["pts"], S[h]["pts"] + S[a]["pts"]
        po = sum(s["fga"] + .44 * s["fta"] + s["tov"] - s["oreb"] for s in S.values()) / 2; mins = max(max(s["min"] for s in S.values()) / 5, 48)
        H, A = self.eq[h], self.eq[a]; loc = 0.0 if neutral else self.local
        # Elo con margen de victoria
        dif = H.elo - A.elo + loc * 28; p = 1 / (1 + 10 ** (-dif / 400)); g = float(mar > 0); k = 20 * ((abs(mar) + 3) ** .8) / (7.5 + .006 * (dif if g else -dif))
        H.elo += k * (g - p); A.elo -= k * (g - p)
        # Kalman: fuerza de cada equipo como caminata aleatoria, observada por el margen (recortado: una paliza no enseña el triple)
        m = max(-28, min(28, mar)); v = H.k_v + A.k_v + 150.0; r = m - (H.k_m - A.k_m + loc); kh, ka = H.k_v / v, A.k_v / v
        H.k_m += kh * r; A.k_m -= ka * r; H.k_v = H.k_v * (1 - kh) + .12; A.k_v = A.k_v * (1 - ka) + .12
        al = 1 - .5 ** (1 / HL); L = self.liga
        for t, o in ((h, a), (a, h)):
            s, q, E = S[t], S[o], self.eq[t]
            pr = dict(ort=100 * s["pts"] / po, ritmo=48 * po / mins, tiro=s["pts"] / (2 * (s["fga"] + .44 * s["fta"])), per=s["tov"] / po, reo=s["oreb"] / max(s["oreb"] + q["reb"] - q["oreb"], 1), tl=s["fta"] / s["fga"])
            for k_, v_ in pr.items():
                for quien, suf, rival in ((E, "", self.eq[o]), (self.eq[o], "_c", E)):
                    n = k_ + suf; ot = k_ + ("_c" if not suf else ""); riv = rival.ew.get(ot, (L[k_], 0))[0] - L[k_]       # se descuenta el rival
                    aj = v_ - (.7 * riv if k_ != "ritmo" else .5 * riv); m0, n0 = quien.ew.get(n, (L[k_], 0)); q0 = max(al, 1 / (n0 + 6)); quien.ew[n] = (m0 + q0 * (aj - m0), n0 + 1)
                L[k_] += .0006 * (v_ - L[k_])
        L["pts"] += .0008 * (tot / 2 - L["pts"])
        if not neutral: self.local += .0012 * (mar - (H.k_m - A.k_m) - self.local); H.casa[0] = H.casa[0] * .99 + r; H.casa[1] = H.casa[1] * .99 + 1
        for t, mg in ((h, mar), (a, -mar)):
            E = self.eq[t]; E.margen.append(mg); E.totales.append(tot); E.juegos += 1; E.ult.append(ts); E.sede = h
            E.cajas.append({r["pid"]: r["min"] for r in F[t] if r["min"] > 0 or r["cd"]}); E.tit = tuple(r["pid"] for r in F[t] if r["tit"])
            for r in F[t]:
                if r["min"] >= 6: self.jug.setdefault(r["pid"], deque(maxlen=12)).append((r["min"], valor(r)))
        self.bay.append((ts, h, a, S[h]["pts"], S[a]["pts"], float(neutral)))
        if len(self.bay) > 2600: del self.bay[:600]
        self.temp = temp; return dict(h=h, a=a, margen=mar, total=tot, pos=po, ph=S[h]["pts"], pa=S[a]["pts"], pr=mins > 49)
