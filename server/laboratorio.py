"""Estado de validación de los modelos por mercado, leído de lab/resultados/*.json (experimentos reproducibles del laboratorio).
Nada se calcula aquí: sólo se resume lo que ya se probó. Si falta un archivo, ese bloque no aparece."""
from __future__ import annotations

import json, os

DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "lab", "resultados")


def _j(name):
    try:
        return json.load(open(os.path.join(DIR, name), encoding="utf-8"))
    except Exception:
        return None


def _st(ok_m0, ok_mkt, con_precio):
    if ok_mkt: return "valida"
    if ok_m0 and con_precio: return "contexto"      # mejor que lo simple, pero pierde contra el mercado
    if ok_m0: return "simulacion"                   # sin precio histórico: se mide en vivo
    return "no"


def summary():
    rows = []
    F = _j("futbol_mercados.json")
    if F:
        vm = F.get("vs_M0", {}); vk = F.get("vs_mercado", {})
        def best(mkt):
            c = {k.split(":")[1]: v for k, v in vm.items() if k.startswith(mkt + ":")}
            if not c: return None, None
            n = min(c, key=lambda k: c[k]["logloss"]); return n, c[n]
        for mkt, label, mk_keys in (("1x2", "Fútbol · 1X2", ("home:", "away:")), ("ou", "Fútbol · Más/Menos 2.5", ("ou:",)), ("btts", "Fútbol · ambos anotan", ())):
            n, v = best(mkt)
            if not v: continue
            info = [x for k, x in vk.items() if k.startswith(mk_keys)] if mk_keys else []
            rows.append(dict(sport="futbol", market=label, model=n, n=v["n"], mejora=v["mejora_pct"], ic=v["ic95"], ok_m0=v["acepta_vs_M0"],
                             mercado=(min(x["logloss_mercado"] for x in info) if info else None), modelo=(min(x["logloss_modelo"] for x in info) if info else None),
                             ok_mkt=any(x["aporta_info"] for x in info), con_precio=bool(info)))
        ah = [x for k, x in vk.items() if k.startswith("ah:")]
        if ah:
            rows.append(dict(sport="futbol", market="Fútbol · hándicap asiático", model="M2", n=ah[0]["n"], mejora=None, ic=None, ok_m0=None,
                             mercado=ah[0]["logloss_mercado"], modelo=ah[0]["logloss_modelo"], ok_mkt=any(x["aporta_info"] for x in ah), con_precio=True))
    C = _j("futbol_conteos.json")
    NAMES = {"corners": "córners", "remates": "remates", "a_puerta": "remates a puerta", "tarjetas": "tarjetas"}
    if C:
        for st, o in C.items():
            e = o.get("elegido"); v = o["modelos"].get(e) if e else None
            rows.append(dict(sport="futbol", market=f"Fútbol · {NAMES.get(st, st)} por equipo", model=e, n=o["n_test"], mejora=v["mejora_equipos_pct"] if v else None,
                             ic=v["ic95_equipos"] if v else None, ok_m0=bool(e), ok_mkt=False, con_precio=False))
            et = o.get("elegido_total"); vt = o["modelos"].get(et) if et else o["modelos"].get("M5")
            rows.append(dict(sport="futbol", market=f"Fútbol · {NAMES.get(st, st)} total", model=et, n=o["n_test"], mejora=vt["mejora_total_pct"] if vt else None,
                             ic=vt["ic95_total"] if vt else None, ok_m0=bool(et), ok_mkt=False, con_precio=False))
    N = _j("nba_props.json")
    NB = {"pts": "puntos", "reb": "rebotes", "ast": "asistencias", "fg3m": "triples", "stl": "robos", "blk": "bloqueos", "tov": "pérdidas"}
    if N:
        mk = N.get("mercado") or {}
        dk = mk.get("draftkings") or {}
        for st, o in N["estadisticas"].items():
            e = o.get("elegido"); v = o["modelos"].get(e) if e else None
            rows.append(dict(sport="nba", market=f"NBA · {NB.get(st, st)}", model=e, n=o["n"], mejora=v["mejora_pct"] if v else None, ic=v["ic95"] if v else None,
                             ok_m0=bool(e), ok_mkt=False, con_precio=bool(dk), mercado=dk.get("logloss_mercado"), modelo=dk.get("logloss_modelo"),
                             mae=(o["modelos"]["M0"]["mae"], v["mae"]) if v else None))
        for name, c in (N.get("combinados") or {}).items():
            rows.append(dict(sport="nba", market=f"NBA · {name.upper()} (correlacionado)", model="B", n=c["n"], mejora=c["mejora_pct"], ic=c["ic95"],
                             ok_m0=c["acepta"], ok_mkt=False, con_precio=False))
    X = _j("futbol_xg.json")
    if X:
        for k, lab in (("GX:1x2", "Fútbol · xG en 1X2 (vs goles)"), ("GX:ou", "Fútbol · xG en Más/Menos (vs goles)"), ("S:ou", "Fútbol · remates a puerta en Más/Menos (vs goles)")):
            v = X["vs_goles"].get(k)
            if v:
                mk = [x for kk, x in X["vs_mercado"].items() if kk.startswith(k.split(":")[0] + ":")]
                rows.append(dict(sport="futbol", market=lab, model=k.split(":")[0], n=v["n"], mejora=v["mejora_pct"], ic=v["ic95"], ok_m0=v["acepta"],
                                 ok_mkt=any(x["aporta_info"] for x in mk), con_precio=bool(mk)))
    FJ = _j("futbol_jugadores.json")
    if FJ:
        for c, o in FJ["jugadores"].items():
            e = o.get("elegido_sin_alineacion"); v = o["modelos"].get(e) if e else None
            rows.append(dict(sport="futbol", market=f"Fútbol · jugador: {o['nombre']}", model=e, n=o["n"], mejora=v["mejora_pct"] if v else None,
                             ic=v["ic95"] if v else None, ok_m0=bool(e), ok_mkt=False, con_precio=False,
                             nota=(f"con alineación confirmada: {o['modelos']['M4']['mejora_pct']:+}%" if "M4" in o["modelos"] else None)))
        for st, o in FJ["mitades"].items():
            for h in ("1.er tiempo", "2.º tiempo"):
                v = o[h]
                rows.append(dict(sport="futbol", market=f"Fútbol · {st} {h}", model="equipo×reparto", n=v["n"], mejora=v["mejora_pct"], ic=v["ic95"], ok_m0=v["acepta"], ok_mkt=False, con_precio=False))
            for L, v in (o.get("handicap") or {}).items():
                rows.append(dict(sport="futbol", market=f"Fútbol · hándicap de córners {L}", model="NB por equipo", n=v["n"], mejora=v["mejora_pct"], ic=v["ic95"], ok_m0=v["acepta"], ok_mkt=False, con_precio=False))
    NE = _j("nba_equipos.json")
    if NE:
        v = NE["puntos_equipo"].get(NE.get("elegido"))
        vp = NE.get("vs_pinnacle") or {}
        rows.append(dict(sport="nba", market="NBA · puntos por equipo", model=NE.get("elegido"), n=v["n"], mejora=v["mejora_pct"], ic=v["ic95"], ok_m0=v["acepta"],
                         ok_mkt=any(x.get("aporta_info") for x in vp.values()), con_precio=bool(vp),
                         mercado=(vp.get("total") or {}).get("logloss_pinnacle"), modelo=(vp.get("total") or {}).get("logloss_modelo")))
        for nm, v in NE["periodos_equipo"].items():
            rows.append(dict(sport="nba", market=f"NBA · {nm} (equipo)", model="reparto", n=v["n"], mejora=v["mejora_pct"], ic=v["ic95"], ok_m0=v["acepta"], ok_mkt=False, con_precio=False))
    NB2 = _j("nba_props.json") or {}
    if NB2.get("triple_doble"):
        t = NB2["triple_doble"]
        rows.append(dict(sport="nba", market="NBA · triple-doble (correlacionado)", model="Monte Carlo", n=t["n"], mejora=None, ic=t["ic95_corr_menos_ind"],
                         ok_m0=False, ok_mkt=False, con_precio=False, nota=f"{t['casos']} casos: muestra insuficiente"))
    NF = _j("nfl_mercados.json")
    if NF:
        for c, o in NF["qb"].items():
            if c == "guion_intentos": continue
            best = min((k for k in o["modelos"] if k != "M0"), key=lambda k: o["modelos"][k]["nll"]); v = o["modelos"][best]
            rows.append(dict(sport="nfl", market=f"NFL · QB {o['nombre']}", model=best, n=o["n"], mejora=v["mejora_pct"], ic=v["ic95"], ok_m0=v.get("acepta_vs_M0"), ok_mkt=False, con_precio=False))
        o = NF["anota_td"]; v = o["modelos"]["M2"]
        rows.append(dict(sport="nfl", market="NFL · anota TD (RB/WR/TE)", model="M2", n=o["n"], mejora=v["mejora_pct"], ic=v["ic95"], ok_m0=v.get("acepta_vs_M0"), ok_mkt=False, con_precio=False))
        e = NF["equipo"]; v = e["modelos"]["M3"]; vc = e.get("vs_cierre") or {}
        rows.append(dict(sport="nfl", market="NFL · puntos por equipo / total / hándicap", model="M3", n=e["n"], mejora=v["mejora_pct"], ic=v["ic95"], ok_m0=v.get("acepta_vs_M0"),
                         ok_mkt=any(x.get("aporta_info") for x in vc.values()), con_precio=bool(vc),
                         mercado=(vc.get("total") or {}).get("logloss_cierre"), modelo=(vc.get("total") or {}).get("logloss_modelo")))
        for nm, v in e["periodos_equipo"].items():
            rows.append(dict(sport="nfl", market=f"NFL · {nm} (equipo)", model="reparto", n=v["n"], mejora=v["mejora_pct"], ic=v["ic95"], ok_m0=v.get("acepta"), ok_mkt=False, con_precio=False))
    MS = _j("mercado_senales.json")
    if MS:
        for k, o in (MS.get("app") or {}).items():
            if "logloss_recal" not in o: continue
            rows.append(dict(sport="mercado", market=f"Señales de mercado · {dict(todos='todos', ml='ganador', spread='hándicap', total='total').get(k, k)}", model="mov.+RLM+boletos/dinero",
                             n=o["n"], mejora=round((o["logloss_recal"] - o["logloss_con_senales"]) / o["logloss_recal"] * 100, 2), ic=o["ic95_senales_menos_recal"],
                             ok_m0=False, ok_mkt=o["aporta"], con_precio=True, mercado=o["logloss_recal"], modelo=o["logloss_con_senales"]))
    # experimentos 18-23 (segunda fase)
    X = _j("nfl_extra.json")
    if X:
        for k, o in X.items():
            for nm, v in o["modelos"].items():
                if "mejora_pct" not in v: continue
                rows.append(dict(sport="nfl", market=f"NFL · {o['nombre']} ({nm.replace('M1_', 'línea ')})", model=nm.split("_")[0], n=o.get("n_prueba"),
                                 mejora=v["mejora_pct"], ic=v["ic95"], ok_m0=v.get("acepta_vs_M0"), ok_mkt=False, con_precio=False, nota="exp. 18"))
    G = _j("sgp_futbol.json")
    if G:
        for k, v in G["combinaciones"].items():
            rows.append(dict(sport="futbol", market=f"SGP · {k}", model="matriz vs multiplicar", n=v["n"], mejora=v["mejora_pct"], ic=v["ic95"], ok_m0=v.get("acepta"),
                             ok_mkt=False, con_precio=True, nota=f"real {v['real']} % · multiplicar {v['pred_producto']} % · matriz {v['pred_matriz']} % (exp. 19)"))
    C = _j("consenso_casas.json")
    if C:
        for k, v in C["variantes"].items():
            rows.append(dict(sport="mercado", market=f"Consenso de casas · {k}", model=k, n=C["n_prueba"], mejora=v["mejora_vs_pin_pct"], ic=v["ic95"], ok_m0=False,
                             ok_mkt=v.get("supera_a_pinnacle"), con_precio=True, nota="exp. 20: contra Pinnacle"))
    PH = _j("precio_historico.json")
    if PH:
        for k, o in PH["estrategias"].items():
            t = o["total"]
            if "roi" not in t: continue
            rows.append(dict(sport="mercado", market=f"Precio histórico · {k}", model="EV vs Pinnacle", n=t["n"], mejora=t["roi"], ic=[x / 100 for x in t["ic95"]],
                             ok_m0=False, ok_mkt=t.get("rentable_demostrado"), con_precio=True, nota="exp. 22: «mejora» = ROI % (no log-loss)"))
    ML = _j("ml_gbm.json")
    if ML:
        for k, v in ML["resultados"].items():
            vc = v["vs_cierre"]
            rows.append(dict(sport="futbol", market=f"ML · {k.replace('home', 'gana el local').replace('over', 'Más de 2.5')}", model=k.split(" · ")[1], n=v["n"],
                             mejora=vc["mejora_pct"], ic=vc["ic95"], ok_m0=False, ok_mkt=vc.get("supera"), con_precio=True,
                             mercado=v["logloss_cierre"], modelo=v["logloss_modelo"], nota="exp. 23 (GitHub Actions): contra el cierre de Pinnacle"))
    AB = _j("ablacion.json")
    if AB:
        for sp in ("nfl", "futbol"):
            for y, o in ((AB.get(sp) or {}).get("objetivos") or {}).items():
                top = [k for k, v in o["ablacion"].items() if v.get("aporta")]
                rows.append(dict(sport=sp, market=f"Ablación · {dict(rec_yds='yardas por recepción', receptions='recepciones', shots='remates del jugador').get(y, y)}",
                                 model="árboles (Poisson)", n=AB[sp]["n_prueba"], mejora=o["mejora_vs_M0_pct"], ic=[x / 100 for x in o["ic95_vs_M0"]],
                                 ok_m0=o["mejora_vs_M0_pct"] >= 0.5 and o["ic95_vs_M0"][0] > 0, ok_mkt=False, con_precio=False,
                                 nota="exp. 25: aportan " + (", ".join(top) if top else "ninguna variable") + " · «mejora» vs media móvil del jugador"))
    JE = _j("jugador_equipo.json")
    if JE:
        for k, v in JE["pares"].items():
            rows.append(dict(sport="futbol", market=f"Jugador + equipo · {k}", model="producto × lift", n=JE["n_prueba"], mejora=v["mejora_brier_pct"], ic=[x / 100 for x in v["ic95"]],
                             ok_m0=v.get("acepta"), ok_mkt=False, con_precio=False, nota=f"exp. 26: real {v['p_conjunta_real']} % vs multiplicar {v['p_producto']} % (lift {v['lift_prueba']})"))
    SJ = _j("sgp_jugador.json")
    if SJ:
        for k, v in SJ["pares"].items():
            if "+" not in k: continue                              # los pares sueltos ya salen del exp. 26
            rows.append(dict(sport="futbol", market=f"SGP Lab · {v['nombre']}", model="razón de momios", n=SJ["n_prueba"], mejora=v["mejora_brier_pct"], ic=[x / 100 for x in v["ic95"]],
                             ok_m0=v.get("acepta"), ok_mkt=False, con_precio=False, nota=f"exp. 28: error medio {v['error_pp']['razon_momios']} pp vs {v['error_pp']['multiplicar']} pp al multiplicar"))
    BY = _j("bayes_jugador.json")
    if BY:
        for k, v in BY["modelos"].items():
            rows.append(dict(sport="futbol", market=f"Remates por jugador · {k}", model=k, n=BY["n_prueba"], mejora=v["mejora_vs_M0_pct"], ic=[x / 100 for x in v["ic95"]],
                             ok_m0=v.get("acepta"), ok_mkt=False, con_precio=False, nota="exp. 27: contra la media móvil del jugador" + (" · en registro prospectivo como fj-bayes-v1" if k.startswith("Bayes") else "")))
    AL = _j("nba_alineaciones_conocido.json")
    if AL:
        nm = dict(pts="puntos", reb="rebotes", ast="asistencias", fg3="triples", pra="P+R+A", stl="robos", blk="tapones", tov="pérdidas", fga="tiros intentados", fg3a="triples intentados")
        for k, v in AL["jugo_6_o_mas"]["stats"].items():
            m, lo, hi = v["conocido"]
            rows.append(dict(sport="nba", market=f"Alineación · {nm.get(k, k)}", model="li-v1", n=AL["jugo_6_o_mas"]["n"], mejora=m, ic=[lo / 100, hi / 100], ok_m0=m >= .5 and lo > 0, ok_mkt=False, con_precio=False,
                             nota="exp. 29: contra el mismo modelo sin compañeros, con las bajas publicadas 60 min antes · no le gana a las líneas de las casas"))
    for dep, sp in (("nfl", "nfl"), ("nhl", "nhl"), ("futbol", "futbol"), ("mlb", "mlb")):
        nm = dict(targets="targets", receptions="recepciones", rec_yds="yardas por recepción", carries="acarreos", rush_yds="yardas por tierra", sog="tiros a puerta", pts="puntos", ast="asistencias", goles="goles", shots="remates",
                  sot="remates a puerta", hits="hits (lugar al bat)", bases="bases totales (lugar al bat)")
        fin = _j("nfl_ausencias.json") or {} if dep == "nfl" else {}
        for k, v in (_j(f"ausencias_otros_deportes_{dep}.json") or {}).items():
            if "mejora_pct" not in v: continue
            v = (fin.get(k) or {}).get("conocido") or v; ok = v["mejora_pct"] >= .5 and v["ic_pct"][0] > 0
            rows.append(dict(sport=sp, market=f"Ausencias · {nm.get(k, k)}", model="hueco nuevo", n=v["n"], mejora=v["mejora_pct"], ic=[x / 100 for x in v["ic_pct"]], ok_m0=ok, ok_mkt=False, con_precio=False,
                             nota="exp. 29: con lo que se sabe antes del partido" if k in fin else "exp. 29: con las ausencias reales"))
    KZ = _j("kaunitz.json")
    if KZ:
        for k, v in KZ["resultados"].items():
            if not v.get("n") or "α=0.08" in k: continue
            rows.append(dict(sport="mercado", market=f"Kaunitz 2017 · {k}", model="consenso vs mejor momio", n=v["n"], mejora=v["roi"], ic=[x / 100 for x in v["ic95"]],
                             ok_m0=False, ok_mkt=v.get("rentable_demostrado"), con_precio=True, nota="exp. 30: réplica de arXiv:1710.02824 · «mejora» = ROI %"))
    AM = (_j("auditoria_motor.json") or {}).get("calibracion") or {}
    for mk, v in AM.items():
        ref = (v.get("pinnacle") or {}).get("logloss")
        for k, nm in (("platt", "Platt"), ("isotonica", "isotónica"), ("ensamble", "ensamble con Pinnacle")):
            x = v.get(k) or {}
            if not ref or x.get("logloss") is None: continue
            rows.append(dict(sport="mercado", market=f"Calibración · {mk}", model=nm, n=x["n"], mejora=round(100 * (ref - x["logloss"]) / ref, 2), ic=None, ok_m0=False, ok_mkt=False, con_precio=True,
                             nota="exp. 31: Log Loss contra Pinnacle sin margen, validación hacia adelante"))
    for r in rows:
        r["estado"] = _st(r.get("ok_m0"), r.get("ok_mkt"), r.get("con_precio"))
        if r.get("ic"): r["ic"] = [round(x, 3) for x in r["ic"]]
    mkt = (N or {}).get("mercado") or {}
    try:
        from . import montecarlo as MC
        sim = MC.evaluate()
    except Exception:
        sim = {}
    return dict(
        simulacion_prospectiva=sim,
        filas=rows,
        nba_mercado=[dict(casa=k, **v) for k, v in mkt.items()],
        conclusion="Con datos públicos, ningún modelo propio le gana al precio sin margen de Pinnacle. El valor sigue en comparar el precio de cada casa contra Pinnacle.",
        criterios="Fijados antes de probar: mejora ≥ 0.5 % con IC 95 % que no cruza 0 (corrección BH) y, para generar picks, aportar información sobre el mercado recalibrado.",
        fuente="lab/README.md · experimentos 9–29 (23-dic-2026)")
