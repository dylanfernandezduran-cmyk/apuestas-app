"""Laboratorio NRNM · Experimento 27 · Bayes jerárquico (empírico) para la tasa de remates del jugador (T107).

Pregunta: ¿encoger la tasa de cada jugador hacia la de su posición (Gamma–Poisson) predice mejor que la media móvil?
Modelo: remates ~ Poisson(tasa × minutos/90); tasa ~ Gamma(α, β) por posición (D, M, F), con α y β estimados por momentos
en el ENTRENAMIENTO (primer 70 %, cronológico). Predicción para cada partido de prueba: tasa posterior
(α + remates previos) / (β + minutos previos/90), con todo el historial ANTERIOR del jugador, × minutos esperados (media
móvil de sus minutos). Controles: M0 = media móvil de remates (vida media 4); M1 = tasa cruda sin encoger × minutos esperados.
Métrica: devianza de Poisson en la prueba; IC 95 % bootstrap por partido. Criterio: mejora ≥ 0.5 % con IC > 0.
(Bayes «completo» con MCMC requiere paquetes que no hay sin costo aquí; el empírico es la versión exacta del mismo modelo
con hiperparámetros fijos estimados de los datos.)
"""
from __future__ import annotations

import json, os, sqlite3
import numpy as np
import pandas as pd

OUT = os.path.join(os.path.dirname(__file__), "resultados", "bayes_jugador.json")
RNG = np.random.default_rng(27)


def dev(y, mu):
    mu = np.clip(mu, 1e-6, None)
    with np.errstate(divide="ignore", invalid="ignore"):
        t = np.where(y > 0, y * np.log(y / mu), 0.0)
    return 2 * (t - (y - mu))


def main():
    c = sqlite3.connect(os.environ["APUESTAS_DB"])
    df = pd.read_sql("SELECT eid, start_ts, pid, pos, mins, shots FROM fut_jp WHERE pos != 'G' AND mins > 0", c).sort_values("start_ts").reset_index(drop=True)
    def grp(p):          # posiciones de ESPN -> defensa / medio / delantero
        p = str(p or "").upper()
        if p in ("SUB", ""): return None
        if p.startswith("CD") or p in ("RB", "LB", "LWB", "RWB", "D", "SW"): return "D"
        if p.startswith("CF") or p in ("F", "ST", "LW", "RW", "LF", "RF", "SS"): return "F"
        return "M"
    df["g"] = df["pos"].map(grp)
    main = df.dropna(subset=["g"]).groupby("pid")["g"].agg(lambda s: s.mode().iat[0])   # suplentes: su posición habitual
    df["pos"] = df["g"].fillna(df["pid"].map(main)); df = df.dropna(subset=["pos"]).drop(columns="g")
    df[["mins", "shots"]] = df[["mins", "shots"]].fillna(0)
    g = df.groupby("pid")
    df["cum_sh"] = g["shots"].cumsum() - df["shots"]; df["cum_90"] = (g["mins"].cumsum() - df["mins"]) / 90.0
    df["n_prev"] = g.cumcount()
    df["ew_sh"] = g["shots"].transform(lambda s: s.shift(1).ewm(halflife=4, min_periods=1).mean())
    df["ew_min"] = g["mins"].transform(lambda s: s.shift(1).ewm(halflife=4, min_periods=1).mean())
    n = len(df); cut = int(n * 0.7)
    tr = df.iloc[:cut]
    hyper = {}
    for pos, x in tr.groupby("pos"):
        pl = x.groupby("pid").agg(sh=("shots", "sum"), m90=("mins", lambda m: m.sum() / 90)); pl = pl[pl["m90"] >= 3]
        r = pl["sh"] / pl["m90"]; w = pl["m90"]
        mean = float(np.average(r, weights=w)); var = float(np.average((r - mean) ** 2, weights=w)) - mean / float(w.mean())   # quita el ruido de Poisson
        var = max(var, 1e-4); beta = mean / var; alpha = mean * beta
        hyper[pos] = dict(alpha=round(alpha, 3), beta=round(beta, 3), tasa_media_90=round(mean, 3), jugadores=int(len(pl)))
    te = df.iloc[cut:]; te = te[te["n_prev"] >= 3].dropna(subset=["ew_sh", "ew_min"])
    y = te["shots"].values.astype(float); em = te["ew_min"].values / 90.0
    a = te["pos"].map(lambda p: hyper[p]["alpha"]).values; b = te["pos"].map(lambda p: hyper[p]["beta"]).values
    mu_eb = (a + te["cum_sh"].values) / (b + te["cum_90"].values) * em
    mu_raw = np.where(te["cum_90"].values > 0, te["cum_sh"].values / np.maximum(te["cum_90"].values, 1e-6), 0) * em
    mu_m0 = te["ew_sh"].values
    D = {"M0 media móvil": dev(y, mu_m0), "M1 tasa cruda": dev(y, mu_raw), "Bayes (Gamma–Poisson)": dev(y, mu_eb)}
    eids = te["eid"].astype(str).values; u = np.unique(eids); idx = {k: np.where(eids == k)[0] for k in u}
    res = {}
    for k in ("M1 tasa cruda", "Bayes (Gamma–Poisson)"):
        base, alt = D["M0 media móvil"], D[k]
        imp = (base.mean() - alt.mean()) / base.mean() * 100; bs = []
        for _ in range(1000):
            ii = np.concatenate([idx[e] for e in RNG.choice(u, size=len(u), replace=True)])
            bs.append((base[ii].mean() - alt[ii].mean()) / base[ii].mean() * 100)
        ic = [round(float(np.percentile(bs, 2.5)), 2), round(float(np.percentile(bs, 97.5)), 2)]
        res[k] = dict(devianza=round(float(alt.mean()), 4), mejora_vs_M0_pct=round(float(imp), 2), ic95=ic, acepta=bool(imp >= 0.5 and ic[0] > 0))
    # ¿cuánto encoge? jugadores con poca muestra (< 5 partidos de 90') vs el resto
    few = te["cum_90"].values < 5
    sub = {}
    for nm, msk in (("poca muestra (<5×90')", few), ("muestra amplia", ~few)):
        if msk.sum() > 50:
            sub[nm] = dict(n=int(msk.sum()), M0=round(float(D["M0 media móvil"][msk].mean()), 4), bayes=round(float(D["Bayes (Gamma–Poisson)"][msk].mean()), 4),
                           cruda=round(float(D["M1 tasa cruda"][msk].mean()), 4))
    out = dict(experimento=27, n_prueba=int(len(te)), devianza_M0=round(float(D["M0 media móvil"].mean()), 4), hiperparametros=hyper, modelos=res, por_muestra=sub)
    json.dump(out, open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(json.dumps(out, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
