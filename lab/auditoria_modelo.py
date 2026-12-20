"""Auditoría del modelo NRNM con el historial real (tabla predictions + líneas de Pinnacle de la tabla lines).

Para cada predicción calificada (ganador, hándicap, total) compara la probabilidad OFICIAL de NRNM contra:
- Pinnacle sin margen a la MISMA hora de la predicción (último precio <= updated_at) y a la MISMA línea;
- Pinnacle sin margen al CIERRE (último precio antes del inicio).
Métricas: acierto, Brier, log loss, ECE (error de calibración esperado, 10 cubetas). Sin cuota de Pinnacle a la misma línea, ese caso
no entra a la comparación (se cuenta aparte). Fuga de información: predicciones actualizadas después del inicio.
Uso: python lab/auditoria_modelo.py /ruta/history.db
"""
import json, math, sqlite3, sys
from collections import defaultdict


def am_p(a):
    a = float(a); return 100 / (a + 100) if a > 0 else -a / (-a + 100)


def nv(pa, pb):
    a, b = am_p(pa), am_p(pb); return a / (a + b)


def metrics(ps, ys):
    n = len(ps)
    if not n: return None
    acc = sum((p >= .5) == bool(y) for p, y in zip(ps, ys)) / n
    br = sum((p - y) ** 2 for p, y in zip(ps, ys)) / n
    ll = -sum(y * math.log(min(max(p, 1e-4), 1 - 1e-4)) + (1 - y) * math.log(1 - min(max(p, 1e-4), 1 - 1e-4)) for p, y in zip(ps, ys)) / n
    bins = defaultdict(list)
    for p, y in zip(ps, ys): bins[min(9, int(p * 10))].append((p, y))
    ece = sum(len(v) / n * abs(sum(p for p, _ in v) / len(v) - sum(y for _, y in v) / len(v)) for v in bins.values())
    return dict(n=n, acc=round(100 * acc, 1), brier=round(br, 4), logloss=round(ll, 4), ece=round(100 * ece, 1))


def build(db):
    c = sqlite3.connect(db)
    L = defaultdict(list)
    for lg, eid, mk, side, line, price, ts in c.execute("SELECT league,eid,market,side,line,price,ts FROM lines WHERE book='pin' AND market IN ('ml','spread','total') ORDER BY ts"):
        L[(lg, eid, mk)].append((ts, side, line, price))
    rows, leak, nomkt = [], 0, defaultdict(int)
    try:
        q = c.execute("SELECT sport,league,eid,start_ts,updated_at,payload,final_home,final_away,games_home,games_away,score_text FROM predictions "
                      "WHERE final_home IS NOT NULL AND final_away IS NOT NULL").fetchall()
    except Exception:
        q = [r[:8] + (None, None, r[8]) for r in c.execute("SELECT sport,league,eid,start_ts,updated_at,payload,final_home,final_away,score_text FROM predictions "
                                                             "WHERE final_home IS NOT NULL AND final_away IS NOT NULL").fetchall()]
    import re
    for sport, lg, eid, st, upd, payload, fh, fa, gh, ga, stxt in q:
        p = json.loads(payload or "{}")
        sfh, sfa = fh, fa                                  # para el ganador (en tenis, sets)
        if sport == "tenis":                               # hándicap y total de tenis se miden en JUEGOS
            if gh is None and stxt:
                sets = re.findall(r"(\d+)-(\d+)", stxt)
                if sets: gh, ga = sum(int(x) for x, _ in sets), sum(int(y) for _, y in sets)
            if gh is None: continue
            fh, fa = gh, ga
        if upd and st and upd > st: leak += 1
        t_pred = min(upd or st, st)
        def pin_at(mk, s1, s2, line, t):
            last = {}
            for ts, side, ln, price in L.get((lg, eid, mk), []):
                if ts > t: break
                if mk == "ml" or (line is not None and ln is not None and abs((ln if side in ("home", "over") else (-ln if mk == "spread" else ln)) - line) < 1e-6):
                    last[side] = price
            if s1 in last and s2 in last: return nv(last[s1], last[s2])
            return None
        w = p.get("winner") or {}
        soccer = sport == "futbol"
        if w.get("probs") and not soccer:
            y = 1 if sfh > sfa else 0 if sfh < sfa else None
            if y is not None:
                rows.append(dict(sport=sport, lg=lg, mk="ganador", ts=st, p=w["probs"]["home"], y=y,
                                 pin=pin_at("ml", "home", "away", None, t_pred), pin_close=pin_at("ml", "home", "away", None, st)))
        sp = p.get("spread") or {}
        if sp.get("p_home") is not None and sp.get("line") is not None and not soccer:
            m = fh - fa + sp["line"]
            if m != 0:
                rows.append(dict(sport=sport, lg=lg, mk="hándicap", ts=st, p=sp["p_home"], y=int(m > 0),
                                 pin=pin_at("spread", "home", "away", sp["line"], t_pred), pin_close=pin_at("spread", "home", "away", sp["line"], st)))
        tt = p.get("total") or {}
        if tt.get("p_over") is not None and tt.get("line") is not None:
            tot = fh + fa
            if tot != tt["line"]:
                rows.append(dict(sport=sport, lg=lg, mk="total", ts=st, p=tt["p_over"], y=int(tot > tt["line"]),
                                 pin=pin_at("total", "over", "under", tt["line"], t_pred), pin_close=pin_at("total", "over", "under", tt["line"], st)))
    return rows, leak


def report(rows):
    out = {}
    groups = defaultdict(list)
    for r in rows:
        groups[(r["sport"], r["mk"])].append(r); groups[("TODOS", r["mk"])].append(r)
    for k, rs in sorted(groups.items()):
        both = [r for r in rs if r["pin"] is not None]
        bc = [r for r in rs if r["pin_close"] is not None]
        out[f"{k[0]} · {k[1]}"] = dict(
            n_total=len(rs), n_con_pinnacle=len(both),
            nrnm=metrics([r["p"] for r in both], [r["y"] for r in both]),
            pinnacle_misma_hora=metrics([r["pin"] for r in both], [r["y"] for r in both]),
            nrnm_vs_cierre=metrics([r["p"] for r in bc], [r["y"] for r in bc]),
            pinnacle_cierre=metrics([r["pin_close"] for r in bc], [r["y"] for r in bc]))
    return out


def calib_table(rows, key="p"):
    bins = defaultdict(list)
    for r in rows:
        p = r[key]
        if p is None: continue
        bins[min(9, int(p * 10))].append((p, r["y"]))
    return [dict(rango=f"{10 * b}-{10 * b + 10}%", n=len(v), predicho=round(100 * sum(p for p, _ in v) / len(v), 1),
                 real=round(100 * sum(y for _, y in v) / len(v), 1)) for b, v in sorted(bins.items())]


if __name__ == "__main__":
    rows, leak = build(sys.argv[1])
    print(json.dumps(dict(predicciones=len(rows), actualizadas_despues_del_inicio=leak, por_grupo=report(rows),
                          calibracion_nrnm=calib_table([r for r in rows if r["pin"] is not None]),
                          calibracion_pinnacle=calib_table([r for r in rows if r["pin"] is not None], "pin")), indent=1, ensure_ascii=False))
