"""Laboratorio NRNM · Experimento 17 · ¿El movimiento de línea, el RLM y el % de boletos/dinero predicen el resultado más allá del
precio de Pinnacle en ese momento? ¿Predicen hacia dónde se moverá hasta el cierre (CLV)?

Criterios: lab/criterios_mercados.md. Datos reales guardados por la app (tabla lines: Pinnacle; tabla splits: % boletos y % dinero de
Action Network) y resultados calificados (predictions). NBA, NHL y NFL (ganador, hándicap, total).
Momento de decisión T = 3 h antes del inicio. Lado evaluado: local / Más.
Variables a T: cambio de probabilidad de Pinnacle desde la apertura (misma línea), cambio de línea (puntos), % boletos y % dinero
del lado, dinero − boletos («dinero grande»), RLM (la línea va contra el lado con más boletos).
Modelo A: sólo logit(p_T) (recalibración). Modelo B: A + variables de mercado (logística regularizada).
Mitad cronológica para ajustar, mitad para probar. También: correlación de cada variable con el movimiento T → cierre.
También, con 8,500 partidos de fútbol (football-data, apertura y cierre de Pinnacle): ¿el movimiento apertura→cierre agrega
información sobre el resultado más allá del cierre? (prueba de eficiencia del cierre)
"""
from __future__ import annotations

import json, math, os, sqlite3, sys

import numpy as np

sys.path.insert(0, os.path.dirname(__file__))
from futbol_mercados import boot, devig, load as fd_load, ll  # noqa: E402

DB = os.environ.get("APUESTAS_DB", "/tmp/st/h4.db")
OUT = os.path.join(os.path.dirname(__file__), "resultados", "mercado_senales.json")


def dec(a):
    return 1 + a / 100 if a > 0 else 1 + 100 / -a


def nv(a, b):
    p, q = 1 / dec(a), 1 / dec(b); return p / (p + q)


def logit(p):
    p = np.clip(p, 1e-4, 1 - 1e-4); return np.log(p / (1 - p))


def fit_lr(X, y, l2=1.0):
    w = np.zeros(X.shape[1])
    for _ in range(60):
        p = 1 / (1 + np.exp(-X @ w)); g = X.T @ (p - y) + l2 * np.r_[0, w[1:]] * 0 + l2 * np.r_[np.zeros(1), w[1:]]
        H = (X * (p * (1 - p))[:, None]).T @ X + l2 * np.diag(np.r_[0, np.ones(X.shape[1] - 1)]) + 1e-8 * np.eye(X.shape[1])
        w -= np.linalg.solve(H, g)
    return w


def app_rows():
    c = sqlite3.connect(DB)
    games = {(lg, eid): (st, fh, fa) for lg, eid, st, fh, fa in c.execute(
        "SELECT league, eid, start_ts, final_home, final_away FROM predictions WHERE status='GRADED' AND league IN ('nba','nhl','nfl') AND final_home IS NOT NULL")}
    L = {}
    for lg, eid, ts, mk, side, line, price in c.execute("SELECT league, eid, ts, market, side, line, price FROM lines WHERE book='pin' AND league IN ('nba','nhl','nfl') ORDER BY ts"):
        if (lg, eid) in games: L.setdefault((lg, eid, mk), []).append((ts, side, line, price))
    S = {}
    for lg, eid, ts, mk, side, tk, mo in c.execute("SELECT league, eid, ts, market, side, tickets, money FROM splits WHERE league IN ('nba','nhl','nfl') ORDER BY ts"):
        if (lg, eid) in games: S.setdefault((lg, eid, mk), []).append((ts, side, tk, mo))
    rows = []
    for (lg, eid, mk), seq in L.items():
        st, fh, fa = games[(lg, eid)]; T = st - 3 * 3600
        s1, s2 = ("over", "under") if mk == "total" else ("home", "away")
        def state(upto):
            cur = {}
            for ts, side, line, price in seq:
                if ts > upto: break
                cur[side] = (line, price, ts)
            return cur
        o, t, cl = state(seq[0][0] + 1), state(T), state(st - 1)
        if s1 not in t or s2 not in t or s1 not in o or s2 not in o or s1 not in cl or s2 not in cl: continue
        lt = t[s1][0]; lo = o[s1][0]; lc = cl[s1][0]
        p_t = nv(t[s1][1], t[s2][1]); p_o = nv(o[s1][1], o[s2][1]); p_c = nv(cl[s1][1], cl[s2][1])
        if mk == "ml": y = 1 if fh > fa else 0 if fh < fa else None
        elif mk == "spread": m = fh - fa + lt; y = 1 if m > 0 else 0 if m < 0 else None
        else: m = fh + fa - lt; y = 1 if m > 0 else 0 if m < 0 else None
        if y is None: continue
        dprob = (p_t - p_o) if (mk == "ml" or lt == lo) else 0.0
        dline = 0.0 if mk == "ml" else ((lo - lt) if mk == "spread" else (lt - lo))   # + = el mercado se movió hacia local/Más
        sp = [x for x in S.get((lg, eid, mk), []) if x[0] <= T]
        tk = mo = None
        for ts, side, a, b in sp:
            if side == s1: tk, mo = a, b
        if tk is None: continue
        mv = dprob if mk == "ml" or dline == 0 else np.sign(dline) * 0.02
        rlm = 1.0 if (tk < 50 and mv > 0.005) else -1.0 if (tk > 50 and mv < -0.005) else 0.0
        dclose = (p_c - p_t) if (mk == "ml" or lc == lt) else np.nan
        rows.append(dict(lg=lg, mk=mk, st=st, y=y, p=p_t, dprob=dprob, dline=dline, tk=tk / 100, mo=mo / 100, sharp=(mo - tk) / 100, rlm=rlm, dclose=dclose))
    rows.sort(key=lambda r: r["st"])
    return rows


def test_app(rows):
    out = {}
    groups = {"todos": rows}
    for mk in ("ml", "spread", "total"): groups[mk] = [r for r in rows if r["mk"] == mk]
    for name, R in groups.items():
        if len(R) < 150: out[name] = dict(n=len(R), nota="muestra insuficiente"); continue
        y = np.array([r["y"] for r in R], float); p = np.array([r["p"] for r in R])
        F = np.array([[r["dprob"] * 10, r["dline"], r["tk"] - 0.5, r["sharp"], r["rlm"]] for r in R])
        h = len(R) // 2
        XA = np.column_stack([np.ones(len(R)), logit(p)]); XB = np.column_stack([XA, F])
        wa = fit_lr(XA[:h], y[:h], 0.0); wb = fit_lr(XB[:h], y[:h], 2.0)
        pa = 1 / (1 + np.exp(-XA[h:] @ wa)); pb = 1 / (1 + np.exp(-XB[h:] @ wb))
        lp = np.array([ll(q, t) for q, t in zip(p[h:], y[h:])]); la = np.array([ll(q, t) for q, t in zip(pa, y[h:])]); lb = np.array([ll(q, t) for q, t in zip(pb, y[h:])])
        lo, hi = boot(lb - la)
        o = dict(n=len(R), n_prueba=int(len(R) - h), logloss_pinnacle_T=round(float(lp.mean()), 4), logloss_recal=round(float(la.mean()), 4),
                 logloss_con_senales=round(float(lb.mean()), 4), ic95_senales_menos_recal=[round(lo, 5), round(hi, 5)], aporta=bool(hi < 0),
                 coeficientes=dict(zip(["mov_prob(x10)", "mov_linea", "boletos−50%", "dinero−boletos", "RLM"], [round(float(v), 3) for v in wb[2:]])))
        # ¿predicen el movimiento T→cierre? (correlación, con IC bootstrap)
        cl = np.array([r["dclose"] for r in R]); ok = ~np.isnan(cl)
        cors = {}
        for j, nm in enumerate(["mov_prob", "mov_linea", "boletos", "dinero−boletos", "RLM"]):
            x = F[ok, j]
            if np.std(x) == 0: continue
            rng = np.random.default_rng(5); bs = []
            for _ in range(1000):
                ii = rng.integers(0, ok.sum(), ok.sum()); xx, yy = x[ii], cl[ok][ii]
                if np.std(xx) > 0 and np.std(yy) > 0: bs.append(np.corrcoef(xx, yy)[0, 1])
            cors[nm] = dict(r=round(float(np.corrcoef(x, cl[ok])[0, 1]), 3), ic95=[round(float(np.quantile(bs, 0.025)), 3), round(float(np.quantile(bs, 0.975)), 3)])
        o["predice_movimiento_al_cierre"] = cors
        out[name] = o
    return out


def test_soccer():
    rows = fd_load(); res = {}
    for kind in ("local", "Más 2.5"):
        y, pc, mv = [], [], []
        for r in rows:
            if kind == "local":
                a, b = devig(r["o1"]), devig(r["c1"])
                if a is None or b is None: continue
                y.append(int(r["hg"] > r["ag"])); pc.append(b[0]); mv.append(b[0] - a[0])
            else:
                a, b = devig(r["oou"]), devig(r["cou"])
                if a is None or b is None: continue
                y.append(int(r["hg"] + r["ag"] > 2)); pc.append(b[0]); mv.append(b[0] - a[0])
        y, pc, mv = np.array(y, float), np.array(pc), np.array(mv)
        h = len(y) // 2
        XA = np.column_stack([np.ones(len(y)), logit(pc)]); XB = np.column_stack([XA, mv * 10])
        wa = fit_lr(XA[:h], y[:h], 0.0); wb = fit_lr(XB[:h], y[:h], 0.0)
        la = np.array([ll(q, t) for q, t in zip(1 / (1 + np.exp(-XA[h:] @ wa)), y[h:])]); lb = np.array([ll(q, t) for q, t in zip(1 / (1 + np.exp(-XB[h:] @ wb)), y[h:])])
        lo, hi = boot(lb - la)
        res[kind] = dict(n=int(len(y)), coef_movimiento=round(float(wb[2]), 3), logloss_cierre_recal=round(float(la.mean()), 5), logloss_con_movimiento=round(float(lb.mean()), 5),
                         ic95=[round(lo, 5), round(hi, 5)], aporta=bool(hi < 0))
    return res


if __name__ == "__main__":
    rows = app_rows()
    R = dict(app=test_app(rows), futbol_eficiencia_cierre=test_soccer(), n_filas_app=len(rows))
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    json.dump(R, open(OUT, "w"), ensure_ascii=False, indent=1, default=float)
    print(json.dumps(R, ensure_ascii=False, indent=1, default=float))
