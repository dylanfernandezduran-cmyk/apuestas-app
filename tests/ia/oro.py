"""Respuestas de referencia, calculadas en Python desde la foto de datos SIN pasar por el código de la IA.
Cada función devuelve los textos que la respuesta debe contener."""
import gzip, json, math, os, statistics as st

AQUI = os.path.dirname(os.path.abspath(__file__))
F = json.loads(gzip.open(os.path.join(AQUI, "foto.json.gz")).read())
IMP = lambda a: 100 / (a + 100) if a > 0 else -a / (-a + 100)
DEC = lambda a: 1 + a / 100 if a > 0 else 1 + 100 / -a
T95 = {9: 2.262}


def r1(x, d=1):
    """Redondeo como el que ve el usuario (mitad hacia arriba, igual que toFixed salvo empates binarios)."""
    return f"{x:.{d}f}"


def wilson(k, n, z=1.959964):
    p = k / n; q = 1 + z * z / n; c = (p + z * z / (2 * n)) / q; h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / q
    return c - h, c + h


def juego(eid):
    return next(v for k, v in F.items() if k.startswith("game/") and k.endswith(eid + ".json"))


def pin(eid):
    b = next(b for b in juego(eid)["market"]["books"] if b["name"].lower() == "pinnacle")["ml"]
    g = lambda x: x["price"] if isinstance(x, dict) else x
    h, a = IMP(g(b["home"])), IMP(g(b["away"]))
    return h / (h + a), a / (h + a), g(b["home"]), g(b["away"])


def favorito(eid):
    g = juego(eid)["game"]; h, a, *_ = pin(eid)
    return [g["home"]["name"] if h > a else g["away"]["name"], r1(max(h, a) * 100) + "%"]


def precios_pin(eid):
    h, a, ph, pa = pin(eid); m = lambda x: f"+{x}" if x > 0 else str(x)
    return [m(ph), m(pa), r1((IMP(ph) + IMP(pa)) * 100) + "%", r1(h * 100) + "%", r1(a * 100) + "%"]


def equipo(eid, lado):
    d = juego(eid); g = d["game"]; t = d["teams"][str(g[lado]["id"])]; rec = t["recent"][-10:] if len(t["recent"]) > 10 else t["recent"]
    f = lambda k: r1(st.mean(x[k] for x in rec))
    return [g[lado]["name"], t["last10"]["text"], f("pf"), f("pa")]


def bajas(eid, lado, estado="Out"):
    d = juego(eid); return [x["name"] for x in d["injuries"][str(d["game"][lado]["id"])] if x["status"] == estado]


def prop(nombre, stat, n=10):
    for k, v in F.items():
        if k.startswith("props/"):
            for p in v.get("players", []):
                for s in p["props"]:
                    if p["name"] == nombre and s["key"] == stat: return s
    raise KeyError(nombre)


def jugador(nombre, stat):
    s = prop(nombre, stat); L = s["last"][:10]
    linea = s["line"]; k = sum(v > linea for v in L); n = sum(v != linea for v in L); lo, hi = wilson(k, n)
    return [f"{linea:g}", f"{k} de sus últimos {n}", f"{100*k/n:.0f}%", f"{lo*100:.0f}%", f"{hi*100:.0f}%", r1(st.mean(L))]


def record():
    s = F["record@limit_80.json"]["summary"]
    return [f"{s['W']:g}-{s['L']:g}-{s['P']:g}", f"{s['win_pct']:.1f}%", f"{s['units']:.2f} u", f"{s['roi']:.1f}%", f"{s['clv_avg']:.2f} pp"]


def grupo(dim, clave):
    g = next(x for x in F["metricas.json"]["desglose"][dim] if x["grupo"] == clave)
    return [f"{g['n']} picks", f"{g['acierto']:.1f}%", f"{g['unidades']:+.2f} u"]


NFL = F["sistemas/datos@sport_nfl.json"]; FUT = F["sistemas/datos@sport_futbol.json"]


def filas(d):
    return [dict(zip(d["cols"], r)) for r in d["rows"]]


def nfl_cubre(filtro, lado="fav"):
    """¿Cuántas veces cubre el favorito (spread>0 = local favorito)?"""
    w = l = 0
    for r in filas(NFL):
        if r["hs"] is None or r["spread"] in (None, 0) or not filtro(r): continue
        m = r["hs"] - r["as"] - r["spread"]
        if m == 0: continue
        fav = (m > 0) == (r["spread"] > 0); w += fav if lado == "fav" else not fav; l += (not fav) if lado == "fav" else fav
    return tasa(w, w + l)


def nfl_total(filtro, menos=False):
    w = l = 0
    for r in filas(NFL):
        if r["hs"] is None or r["total"] is None or not filtro(r): continue
        x = r["hs"] + r["as"] - r["total"]
        if x: w += (x < 0) == menos; l += (x < 0) != menos
    return tasa(w, w + l)


def tasa(w, n):
    lo, hi = wilson(w, n); return [f"{w:,}", f"{n:,}", r1(100 * w / n) + "%", r1(100 * lo) + "%", r1(100 * hi) + "%"]


def futbol(filtro, gana):
    L = [r for r in filas(FUT) if r["hg"] is not None and filtro(r)]; return tasa(sum(gana(r) for r in L), len(L))


def lab():
    e = F["laboratorio.json"]["filas"]; return [f"{len(e)} experimentos"]


def calib():
    b = F["metricas.json"]["calibracion"]["oficial"]; n = sum(x["n"] for x in b)
    return [f"{n} picks", f"{sum(x['n'] * abs(x['pred'] - x['real']) for x in b) / n:.1f} pp"]


ORO = {
    "fav_bos": lambda: favorito("401910175"), "fav_atl": lambda: favorito("401910172"), "fav_orl": lambda: favorito("401910173"), "fav_was": lambda: favorito("401910174"),
    "fav_phi": lambda: favorito("401873140"), "fav_chi": lambda: favorito("401873141"), "pin_bos": lambda: precios_pin("401910175"), "pin_chi": lambda: precios_pin("401873141"),
    "forma_bos": lambda: equipo("401910175", "home"), "forma_por": lambda: equipo("401910175", "away"), "forma_gb": lambda: equipo("401873141", "away"), "forma_orl": lambda: equipo("401910173", "home"),
    "bajas_por": lambda: bajas("401910175", "away"), "bajas_orl": lambda: bajas("401910173", "home"), "bajas_atl": lambda: bajas("401910172", "home"),
    "white_pts": lambda: jugador("Derrick White", "pts"), "white_reb": lambda: jugador("Derrick White", "reb"), "tatum_pts": lambda: jugador("Jayson Tatum", "pts"), "tatum_ast": lambda: jugador("Jayson Tatum", "ast"),
    "harden_ast": lambda: jugador("James Harden", "ast"), "bane_pts": lambda: jugador("Desmond Bane", "pts"), "record": record,
    "met_nba": lambda: grupo("deporte", "nba"), "met_nfl": lambda: grupo("deporte", "nfl"),
    "nfl_fav7": lambda: nfl_cubre(lambda r: abs(r["spread"]) >= 7), "nfl_fav7_2015": lambda: nfl_cubre(lambda r: abs(r["spread"]) >= 7 and r["season"] >= 2015), "nfl_dog": lambda: nfl_cubre(lambda r: True, "dog"),
    "nfl_div": lambda: nfl_cubre(lambda r: bool(r["div"])), "nfl_casa_po": lambda: nfl_cubre(lambda r: bool(r["playoff"]) and r["spread"] > 0),
    "nfl_under_viento": lambda: nfl_total(lambda r: (r["wind"] or 0) >= 15, True), "nfl_over_viento": lambda: nfl_total(lambda r: (r["wind"] or 0) >= 15), "nfl_under_v20": lambda: nfl_total(lambda r: (r["wind"] or 0) >= 20, True),
    "epl_empate": lambda: futbol(lambda r: r["league"] == "eng.1", lambda r: r["hg"] == r["ag"]), "liga_empate": lambda: futbol(lambda r: r["league"] == "esp.1", lambda r: r["hg"] == r["ag"]),
    "epl_local": lambda: futbol(lambda r: r["league"] == "eng.1", lambda r: r["hg"] > r["ag"]), "seriea_over": lambda: futbol(lambda r: r["league"] == "ita.1", lambda r: r["hg"] + r["ag"] > 2.5), "lab": lab, "calib": calib,
}

if __name__ == "__main__":
    for k, f in ORO.items():
        try: print(k, f())
        except Exception as e: print(k, "ERROR", type(e).__name__, e)
