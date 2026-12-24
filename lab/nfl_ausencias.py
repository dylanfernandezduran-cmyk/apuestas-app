"""Experimento 29c · NFL: acarreos y yardas por tierra de corredores con las ausencias que la app puede conocer antes del partido.
Criterios: lab/criterios_alineaciones.md, anexo 3. Escribe lab/resultados/nfl_ausencias.json y server/datos/nfl_ausencias_v1.json (coeficientes congelados).
Uso: python lab/nfl_ausencias.py nfl CARPETA     (w2019..w2026.parquet de nflverse stats_player_week; i2025, i2026.parquet de nflverse injuries)"""
import json, os, sys
import numpy as np, pandas as pd
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ausencias_otros_deportes as L

ST = {"carries": 5, "rush_yds": 20}; C = L.CFG["nfl"]


def main():
    D = L.lee().reset_index(drop=True); y = (D.t // 100).astype(str); D["team"], D["pid"] = y + "_" + D.team, y + "_" + D.pid          # sólo la temporada en curso
    D["pases"] = D.completos * 1.55; D = D[(D.targets + D.carries + D.pases) > 0].reset_index(drop=True)          # la app guarda pases completos, no intentos: aquí se usa lo mismo
    I = pd.concat([pd.read_parquet(f"{L.ENT}/i{a}.parquet") for a in (2025, 2026)]); rep = {}
    for a, w, t, p, s in zip(I.season, I.week, I.team, I.gsis_id, I.report_status): rep[(f"{a}_{t}", int(a) * 100 + int(w), f"{a}_{p}")] = s

    def conoc(team, gs, ps, J):
        M = np.zeros(J.shape); ts = gs.t.to_numpy()
        for g in range(len(ts)):
            for j, p in enumerate(ps):
                s = rep.get((team, int(ts[g]), p)); M[g, j] = 1.0 if s in ("Out", "Doubtful") else 0.0 if s == "Questionable" else float(g >= 2 and not J[g - 1, j] and not J[g - 2, j])
        return M

    X = L.variables(D, C, "RB"); K = L.variables(D[D.fase == "pr"], C, "RB", conoc); cols = [k for k in X if k != "n"]; out, cong = {}, dict(version="nfl-ausencias-v1", K=C["K"], k=C["k"], minp=C["minp"], esc=C["esc"], rol=C["rol"], cols=cols, stats={})
    for s, mn in ST.items():
        Z = X.join(D).join(L.historia(D, C, s)); Z = Z[Z.mu0 >= mn]; f = Z.fase.to_numpy(); aj, va, pr = f == "aj", f == "val", f == "pr"; yv = Z[s].to_numpy(float); lg = np.log(Z.mu0).to_numpy(); b0 = np.column_stack([np.ones(len(Z)), lg]); b1 = np.column_stack([b0, Z[cols].clip(-3, 3)]); m = lambda A, b: np.exp(np.clip(A @ b, -9, 7))
        def corre(A, a, tr, te, B=None): b = L.ajusta(A[tr], yv[tr], a); r = L.disp(yv[tr], m(A[tr], b)); q = m((A if B is None else B)[te], b); return L.ll(yv[te], q, r), q, b, r
        best = max((10., 100., 1000.), key=lambda a: corre(b1, a, aj, va)[0].sum()); l0, m0, c0, r0 = corre(b0, best, aj | va, pr); l1, m1, b, r = corre(b1, best, aj | va, pr); bk = b1.copy(); bk[pr, 2:] = K[cols].reindex(Z.index[pr]).clip(-3, 3).to_numpy(); l2, m2, *_ = corre(b1, best, aj | va, pr, bk); g = Z.g.to_numpy()[pr]
        v = np.abs(bk[pr, 2:]).sum(1); af = v >= np.quantile(v, .75); o = out[s] = dict(real=L.compara(yv[pr], l0, l1, m0, m1, g, af), conocido=L.compara(yv[pr], l0, l2, m0, m2, g, af), regularizacion=best)
        o["por_temporada"] = {a: round(float(100 * (l2 - l0)[q].sum() / -l0[q].sum()), 2) for a, q in ((a, Z.t.to_numpy()[pr] // 100 == a) for a in (2025, 2026))}; o["cumple"] = bool(o["conocido"]["mejora_pct"] >= .5 and o["conocido"]["ic_pct"][0] > 0); aj0 = D[(D.fase == "aj") & (D.grp == "RB")]
        cong["stats"][s] = dict(media=float(aj0[s].mean()), min=mn, base=[float(v) for v in c0], r_base=r0, coef=[float(v) for v in b], r=r, cumple=o["cumple"], prueba=dict(n=o["conocido"]["n"], mejora=o["conocido"]["mejora_pct"], ic=o["conocido"]["ic_pct"], mae_sin=o["conocido"]["mae_sin"], mae_con=o["conocido"]["mae_con"])); print(s, json.dumps(o), "\n   coef", dict(zip(["1", "ln mu0"] + cols, np.round(b, 3))), "r", round(r, 2))
    R = os.path.dirname(L.AQUI); json.dump(out, open(os.path.join(L.AQUI, "resultados", "nfl_ausencias.json"), "w"), indent=1); json.dump(cong, open(os.path.join(R, "server", "datos", "nfl_ausencias_v1.json"), "w"), indent=1)
    # muestra para la prueba de paridad con producción (2026, mitad de temporada)
    Z = X.join(D).join(L.historia(D, C, "carries")); Z = Z[(Z.t >= 202610) & (Z.mu0 >= 5)].iloc[::9]; Z[["g", "team", "pid", "mu0"] + cols].to_json(os.path.join(L.ENT, "paridad.json"), orient="records")


if __name__ == "__main__": main()
