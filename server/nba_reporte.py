"""Reporte OFICIAL de lesiones de la NBA (PDF público que la liga publica varias veces al día).

Fuente: https://ak-static.cms.nba.com/referee/injury/Injury-Report_AAAA-MM-DD_HH_MMPM.pdf  (enlazado por official.nba.com; sin llave).
Comprobado desde GitHub Actions el 24-dic-2026. Un 403 significa que ese archivo no existe (el CDN no usa 404).
Trae lo que ESPN no: Out / Doubtful / Questionable / Probable / Available por partido, el motivo (lesión, descanso, G League, suspensión,
decisión personal) y qué equipos aún NO entregan su reporte. Cada cambio de estado se guarda con su hora: nunca se reescribe lo anterior.
"""
from __future__ import annotations

import io
import re
import time
import unicodedata
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from . import history

URL = "https://ak-static.cms.nba.com/referee/injury/Injury-Report_{}_{}.pdf"
ET = ZoneInfo("America/New_York")
ESTADOS = {"Out": "out", "Doubtful": "doubtful", "Questionable": "questionable", "Probable": "probable", "Available": "available"}
NOMBRE = dict(out="Out", doubtful="Doubtful", questionable="Questionable", probable="Probable", available="Available", retirado="Available")
# Probabilidad de NO jugar según el último estado publicado 45+ min antes: frecuencia real de 2025-26 (lab/nba_reportes.py, 1,684 partidos); no es una opinión.
P_NO = dict(out=1.0, doubtful=1.0, questionable=.431, probable=.056, available=.144, retirado=0.0)
EQ = {"Atlanta Hawks": "1", "Boston Celtics": "2", "New Orleans Pelicans": "3", "Chicago Bulls": "4", "Cleveland Cavaliers": "5", "Dallas Mavericks": "6", "Denver Nuggets": "7", "Detroit Pistons": "8",
      "Golden State Warriors": "9", "Houston Rockets": "10", "Indiana Pacers": "11", "LA Clippers": "12", "Los Angeles Clippers": "12", "Los Angeles Lakers": "13", "Miami Heat": "14", "Milwaukee Bucks": "15",
      "Minnesota Timberwolves": "16", "Brooklyn Nets": "17", "New York Knicks": "18", "Orlando Magic": "19", "Philadelphia 76ers": "20", "Phoenix Suns": "21", "Portland Trail Blazers": "22",
      "Sacramento Kings": "23", "San Antonio Spurs": "24", "Oklahoma City Thunder": "25", "Utah Jazz": "26", "Washington Wizards": "27", "Toronto Raptors": "28", "Memphis Grizzlies": "29", "Charlotte Hornets": "30"}
TRI = dict(ATL="1", BOS="2", NOP="3", CHI="4", CLE="5", DAL="6", DEN="7", DET="8", GSW="9", HOU="10", IND="11", LAC="12", LAL="13", MIA="14", MIL="15", MIN="16", BKN="17", NYK="18", ORL="19", PHI="20", PHX="21",
           POR="22", SAC="23", SAS="24", OKC="25", UTA="26", WAS="27", TOR="28", MEM="29", CHA="30")


def norm(n):
    n = unicodedata.normalize("NFKD", n or "").encode("ascii", "ignore").decode().lower()
    n = re.sub(r"\b(jr|sr|ii|iii|iv|v)\b\.?", " ", n); return re.sub(r"[^a-z]", "", n)


def motivo(t):
    """Clase del motivo, tal como lo escribe la liga."""
    s = (t or "").lower()
    if "g league" in s or "two-way" in s: return "g_league"
    if "suspen" in s: return "suspension"
    if "rest" in s.split() or "- rest" in s: return "descanso"
    if "personal" in s: return "personal"
    if "coach" in s: return "entrenador"
    if "trade" in s: return "traspaso"
    if "not with team" in s: return "fuera_del_equipo"
    if "reconditioning" in s or "return to competition" in s: return "reacondicionamiento"
    if "injury" in s or "illness" in s: return "lesion"
    return "otro"


def leer(pdf):
    """bytes del PDF → dict(hora_reporte ISO, filas=[…], sin_entregar=[(partido, equipo)]). Usa la posición de cada palabra: columna = x, renglón = y."""
    import pypdf
    paginas = []
    for p in pypdf.PdfReader(io.BytesIO(pdf)).pages:
        W = []

        def v(t, cm, tm, fd, fs):
            if t.strip(): W.append((cm[4] + tm[4] * cm[0], cm[5] + tm[5] * cm[3], t.strip()))
        p.extract_text(visitor_text=v); paginas.append(W)
    enc = " ".join(w[2] for w in paginas[0][:12]); m = re.search(r"(\d\d)/(\d\d)/(\d\d)\s+(\d\d):(\d\d)\s*(AM|PM)", enc)
    if not m: raise ValueError("encabezado del reporte no reconocido")
    mes, dia, an, hh, mm, ap = m.groups(); hr = int(hh) % 12 + (12 if ap == "PM" else 0)
    hora = datetime(2000 + int(an), int(mes), int(dia), hr, int(mm), tzinfo=ET)
    col = {}
    for x, y, t in paginas[0]:
        for k in ("Matchup", "Team", "Player", "Current", "Reason"):
            if t == k and k not in col: col[k] = (x, y)
    if len(col) != 5: raise ValueError("columnas del reporte no reconocidas")
    X = {k: v[0] - 4 for k, v in col.items()}; y0 = col["Reason"][1]; hx = sorted(x for x, y, t in paginas[0] if t == "Game" and abs(y - y0) < 3); xh = (hx[1] if len(hx) > 1 else 110) - 4
    fecha = hora_j = partido = equipo = None; filas, sin = [], []
    for i, W in enumerate(paginas):
        W = [w for w in W if (w[1] < y0 - 3 if i == 0 else w[1] < col["Reason"][1] + 40) and not (w[1] < 60 and w[0] < 460 and w[0] > 380)]
        c = lambda a, b: [w for w in W if a <= w[0] < b]
        nom, est, raz, eqs = c(X["Player"], X["Current"]), c(X["Current"], X["Reason"]), c(X["Reason"], 1e9), c(X["Team"], X["Player"])
        ys = sorted({round(w[1], 1) for w in est if w[2] in ESTADOS} | {round(w[1], 1) for w in eqs} | {round(w[1], 1) for w in c(X["Matchup"], X["Team"])}, reverse=True); reng = []
        for y in ys:
            if not reng or reng[-1] - y > 4: reng.append(y)
        cerca = {y: [] for y in reng}
        for w in raz:
            if reng: cerca[min(reng, key=lambda y: abs(y - w[1]))].append(w)
        nombre_eq = {}
        for w in eqs: nombre_eq.setdefault(min(reng, key=lambda y: abs(y - w[1])), []).append(w)
        for y in reng:
            r = lambda L, tol=4: " ".join(w[2] for w in sorted((w for w in L if abs(w[1] - y) <= tol), key=lambda w: (-round(w[1]), w[0])))
            f = r(c(0, xh)); h = r(c(xh, X["Matchup"])); g = r(c(X["Matchup"], X["Team"]))
            if re.fullmatch(r"\d\d/\d\d/\d{4}", f): fecha = f"{f[6:]}-{f[:2]}-{f[3:5]}"
            if re.match(r"\d\d:\d\d", h): hora_j = h[:5]
            if "@" in g: partido = g.replace(" ", "")
            if y in nombre_eq: equipo = " ".join(w[2] for w in sorted(nombre_eq[y], key=lambda w: (-round(w[1]), w[0])))
            e = r(est); n = r(nom, 12 if e and "," not in r(nom) else 4); por = " ".join(w[2] for w in sorted(cerca[y], key=lambda w: (-round(w[1]), w[0])))
            if "NOT YET SUBMITTED" in por:
                sin.append((fecha, partido, equipo)); continue
            if e in ESTADOS and "," in n:
                ap_, no = n.split(",", 1); filas.append(dict(fecha=fecha, hora=hora_j, partido=partido, equipo=EQ.get(equipo), nombre=re.sub(r"-\s+", "-", f"{no.strip()} {ap_.strip()}"), estado=ESTADOS[e], razon=por[:120], motivo=motivo(por)))
    return dict(hora=hora.astimezone(timezone.utc).isoformat(timespec="seconds"), ts=int(hora.timestamp()), filas=filas, sin_entregar=[(f, p, EQ.get(e)) for f, p, e in sin])


def fecha_et(d):
    """Día del partido en hora del Este, que es como lo escribe la liga."""
    return d.astimezone(ET).strftime("%Y-%m-%d")


def horas(ahora):
    """Nombres de archivo posibles, del más reciente al más viejo (cada 15 min desde dic-2025; antes, cada hora)."""
    t = ahora.astimezone(ET); t = t.replace(minute=t.minute // 15 * 15, second=0, microsecond=0)
    for _ in range(4 * 20):
        yield t.strftime("%Y-%m-%d"), t.strftime("%I_%M%p"); t -= timedelta(minutes=15)


# ------------------------------------------------------------------ base y consulta
def _c():
    c = history._open()
    if c is None: return None
    c.execute("CREATE TABLE IF NOT EXISTS nba_reporte(fecha TEXT, partido TEXT, equipo TEXT, clave TEXT, nombre TEXT, estado TEXT, razon TEXT, motivo TEXT, ts INTEGER, visto INTEGER, "
              "PRIMARY KEY(fecha, partido, equipo, clave, ts))")
    c.execute("CREATE TABLE IF NOT EXISTS nba_reporte_meta(ts INTEGER PRIMARY KEY, archivo TEXT, filas INTEGER, sin_entregar TEXT, leido INTEGER)")
    return c


def _bajar(url):
    import httpx
    r = httpx.get(url, timeout=12, headers={"User-Agent": "nrnm/1.0"}); return r.content if r.status_code == 200 and r.content[:4] == b"%PDF" else None


def guardar(c, R, archivo, ahora):
    """Sólo se escribe un renglón cuando el estado o el motivo CAMBIA (o aparece). Quien desaparece del reporte queda como «retirado»."""
    import json
    if c.execute("SELECT 1 FROM nba_reporte_meta WHERE ts=?", (R["ts"],)).fetchone(): return 0
    ult = {}
    for f, p, e, k, est, ra, ts in c.execute("SELECT fecha, partido, equipo, clave, estado, razon, ts FROM nba_reporte WHERE fecha>=? ORDER BY ts", (min([x["fecha"] for x in R["filas"]] or ["9999"]),)): ult[(f, p, e, k)] = (est, ra, ts)
    if any(v[2] > R["ts"] for v in ult.values()): pass                              # llegó uno más viejo: se guarda con su hora, sin tocar lo demás
    n, hoy = 0, set()
    for x in R["filas"]:
        k = (x["fecha"], x["partido"], x["equipo"], norm(x["nombre"])); hoy.add(k); u = ult.get(k)
        if u and u[0] == x["estado"] and u[1] == x["razon"]: continue
        n += c.execute("INSERT OR IGNORE INTO nba_reporte VALUES(?,?,?,?,?,?,?,?,?,?)", (*k, x["nombre"], x["estado"], x["razon"], x["motivo"], R["ts"], ahora)).rowcount
    partidos = {(x["fecha"], x["partido"]) for x in R["filas"]}; pend = {(f, p, e) for f, p, e in R["sin_entregar"]}
    for k, u in ult.items():
        if k not in hoy and k[:2] in partidos and k[:3] not in pend and u[0] != "retirado" and u[2] < R["ts"]:
            nom = c.execute("SELECT nombre FROM nba_reporte WHERE fecha=? AND partido=? AND equipo=? AND clave=? LIMIT 1", k).fetchone()
            n += c.execute("INSERT OR IGNORE INTO nba_reporte VALUES(?,?,?,?,?,?,?,?,?,?)", (*k, nom[0] if nom else k[3], "retirado", "", "otro", R["ts"], ahora)).rowcount
    c.execute("INSERT OR IGNORE INTO nba_reporte_meta VALUES(?,?,?,?,?)", (R["ts"], archivo, len(R["filas"]), json.dumps(R["sin_entregar"]), ahora)); return n


def actualizar(getter=None, ahora=None, max_intentos=10):
    """Busca el reporte más reciente que aún no tengamos. → dict(ok, ts, nuevos, …). Si la fuente falla, lo dice y la app sigue con ESPN."""
    bajar = getter or _bajar; ya = ahora or datetime.now(timezone.utc); intentos = 0
    with history._lock:
        c = _c()
        if c is None: return dict(ok=False, error="sin base")
        tengo = {r[0] for r in c.execute("SELECT archivo FROM nba_reporte_meta ORDER BY ts DESC LIMIT 60")}
    for dia, h in horas(ya):
        arch = f"{dia}_{h}"
        if arch in tengo: return dict(ok=True, nuevos=0, archivo=arch, nota="sin reporte más nuevo")
        if intentos >= max_intentos: break
        intentos += 1
        try: b = bajar(URL.format(dia, h))
        except Exception as e: return dict(ok=False, error=f"{type(e).__name__}")
        if not b: continue
        try: R = leer(b)
        except Exception as e: return dict(ok=False, error=f"PDF no legible: {str(e)[:80]}", archivo=arch)
        with history._lock:
            c = _c(); n = guardar(c, R, arch, int(ya.timestamp())); c.commit()
        return dict(ok=True, nuevos=n, archivo=arch, ts=R["ts"], jugadores=len(R["filas"]), sin_entregar=len(R["sin_entregar"]))
    return dict(ok=False, error="ningún reporte publicado en las últimas horas")


def de_partido(c, fecha, h, a, hasta=None):
    """Estado de cada jugador para un partido (fecha del Este, ids de ESPN) → dict(equipo → {clave: dict}), entregado por equipo y hora. hasta: sólo lo publicado antes de ese ts."""
    import json
    inv = {v: k for k, v in TRI.items()}; par = f"{inv.get(str(a))}@{inv.get(str(h))}"; hasta = hasta or int(time.time()); out = {str(h): {}, str(a): {}}
    for e, k, nom, est, ra, mo, ts in c.execute("SELECT equipo, clave, nombre, estado, razon, motivo, ts FROM nba_reporte WHERE fecha=? AND partido=? AND ts<=? ORDER BY ts", (fecha, par, hasta)):
        if e in out:
            x = out[e].setdefault(k, dict(nombre=nom, historia=[])); x["historia"].append((ts, est)); x.update(estado=est, razon=ra, motivo=mo, ts=ts)
    m = c.execute("SELECT ts, sin_entregar FROM nba_reporte_meta WHERE ts<=? ORDER BY ts DESC LIMIT 1", (hasta,)).fetchone()
    pend = {str(x[2]) for x in json.loads(m[1]) if x[0] == fecha and x[1] == par} if m else set()
    return dict(equipos=out, entregado={t: bool(m) and t not in pend for t in out}, ts=m[0] if m else None)
