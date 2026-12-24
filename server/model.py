"""Modelo transparente (estimación, no certeza). Ver README para la metodología."""
import math
from .config import FAMILY, SOCCER, EDGE_PICK, EDGE_LEAN, MIN_EV_MARGIN
from . import contrato as CT
from .odds import am_to_dec, am_to_prob, prob_to_am, fmt_am, norm_cdf
from . import core as CORE

# ---------- helpers de probabilidad ----------
def pois_pmf(l, kmax=12):
    p = [math.exp(-l)]
    for k in range(1, kmax + 1): p.append(p[-1] * l / k)
    return p

def cover_normal(mu, sigma, t):
    """P(X > t) para X entero ~ N(mu, sigma) (con corrección de continuidad). Excluye push. Devuelve (win, loss, push_aprox)."""
    if float(t).is_integer():
        win = 1 - norm_cdf((t + 0.5 - mu) / sigma)
        loss = norm_cdf((t - 0.5 - mu) / sigma)
        push = max(0.0, 1 - win - loss)
        z = win + loss
        return win / z, loss / z, push
    win = 1 - norm_cdf((t - mu) / sigma)
    return win, 1 - win, 0.0

def cover_matrix(mat, f, t):
    """mat[i][j] prob (i goles local, j visita). f(i,j)-> valor entero; P(f > t) excluyendo push."""
    win = loss = push = 0.0
    for i, row in enumerate(mat):
        for j, p in enumerate(row):
            v = f(i, j)
            if v > t: win += p
            elif v < t: loss += p
            else: push += p
    z = win + loss
    return (win / z, loss / z, push) if z > 0 else (0.5, 0.5, push)

# ---------- modelos ----------
# NFL: starting QB out is a large, documented rating hit. Public models often use ~3–6 pts of spread;
# we use a conservative mid-range (4.5 pts of margin against the team, ~2 pts off the total).
NFL_QB_OUT_MARGIN = 4.5
NFL_QB_OUT_TOTAL = 2.0
NBA_FORM_COEF = 0.262        # pts de margen por pt de forma ajustada (backtest walk-forward NBA, ver data/backtest_nba_factors.json)
NFL_EPA_COEF = 16.0          # pts de margen por unidad de EPA neta/jugada encogida (backtest walk-forward NFL 2024-26, research/backtest_nfl_epa.json)
DIVERGENCE_HIGH = 0.10          # |p_model_raw − p_nv| > 10 pp → bandera, no PICK/estrella
CONF_RANK = {"Alta": 2, "Media": 1, "Baja": 0}

def margin_model(R, hid, aid, neutral=False, extra_margin=0.0, extra_total=0.0):
    fam = FAMILY[R["family"]]
    rh, ra = R["rating"].get(hid), R["rating"].get(aid)
    if rh is None or ra is None: return None
    hfa = 0.0 if neutral else R["hfa"]
    form_adj = 0.0
    if R.get("form"):
        form_adj = NBA_FORM_COEF * (R["form"].get(hid, 0.0) - R["form"].get(aid, 0.0))
    epa_adj = 0.0
    if R.get("epa"):
        eh, ea = R["epa"].get(str(hid)), R["epa"].get(str(aid))
        if eh and ea: epa_adj = NFL_EPA_COEF * (eh["net_shrunk"] - ea["net_shrunk"])
    mu = rh - ra + hfa + extra_margin + form_adj + epa_adj
    sigma = fam["sigma"]
    l = R["lg_pts"]
    exp_total = ((R["off"][hid] + R["def"][aid]) / 2) + ((R["off"][aid] + R["def"][hid]) / 2) + extra_total
    p_home = cover_normal(mu, sigma, 0)[0] if not float(0).is_integer() else None
    # P(gana local): margen > 0 (sin empates en estos deportes; en NFL los empates son raros)
    p_home = 1 - norm_cdf((0 - mu) / sigma)
    n_h, n_a = R["n"].get(hid, 0), R["n"].get(aid, 0)
    sample = min(1.0, min(n_h, n_a) / fam["n_full"])
    return dict(kind="margen", mu=mu, sigma=sigma, form_adj=form_adj, epa_adj=epa_adj, tsigma=fam["tsigma"], exp_total=exp_total, p_home=p_home, p_away=1 - p_home,
                p_draw=None, hfa=hfa, rating_home=rh, rating_away=ra, n_home=n_h, n_away=n_a, sample=sample,
                cover=lambda t: cover_normal(mu, sigma, t),
                total=lambda t: cover_normal(exp_total, fam["tsigma"], t))

def soccer_model(R, hid, aid, neutral=False):
    if hid not in R["att"] or aid not in R["att"]: return None
    lh_base, la_base = R["lg_home"], R["lg_away"]
    if neutral: lh_base = la_base = (lh_base + la_base) / 2
    lh = lh_base * R["att"][hid] * R["def"][aid]
    la = la_base * R["att"][aid] * R["def"][hid]
    ph, pa = pois_pmf(lh), pois_pmf(la)
    mat = [[a * b for b in pa] for a in ph]
    tot = sum(sum(r) for r in mat)
    mat = [[x / tot for x in r] for r in mat]
    pw = sum(mat[i][j] for i in range(len(mat)) for j in range(len(mat)) if i > j)
    pd = sum(mat[i][i] for i in range(len(mat)))
    pl = 1 - pw - pd
    n_h, n_a = R["n"].get(hid, 0), R["n"].get(aid, 0)
    sample = min(1.0, min(n_h, n_a) / SOCCER["n_full"])
    pb = sum(mat[i][j] for i in range(1, len(mat)) for j in range(1, len(mat)))      # ambos anotan
    return dict(kind="poisson", lam_home=lh, lam_away=la, exp_total=lh + la, mu=lh - la, p_home=pw, p_draw=pd, p_away=pl, p_btts=pb,
                n_home=n_h, n_away=n_a, sample=sample, hfa=None,
                cover=lambda t: cover_matrix(mat, lambda i, j: i - j, t),
                total=lambda t: cover_matrix(mat, lambda i, j: i + j, t),
                mat_top=sorted(((i, j, mat[i][j]) for i in range(7) for j in range(7)), key=lambda x: -x[2])[:5])

def tennis_model(pa, pb, p_mkt_home=None):
    """pa/pb: puntos ranking ATP/WTA. Logística sobre ln(puntos). Heurística simple.
    Si falta el ranking de uno (lucky loser / wild card / junior), no se apaga el modelo:
    se imputan puntos bajos o se calibran con el ML de mercado cuando existe."""
    UNRANKED = 20.0   # ~fuera del top 500; se marca sample bajo
    imputed = False
    if not pa and not pb: return None
    if not pa or not pb:
        imputed = True
        known = pa or pb
        if p_mkt_home is not None and 0.02 < p_mkt_home < 0.98 and known:
            # invierte la logística para que p_home ≈ mercado
            logit = math.log(p_mkt_home / (1 - p_mkt_home))
            # p = 1/(1+e^{-0.8 ln(pa/pb)}) => ln(pa/pb)=logit/0.8
            ratio = math.exp(logit / 0.8)
            if not pa: pa = max(5.0, known * ratio)
            else: pb = max(5.0, known / ratio)
        else:
            if not pa: pa = UNRANKED
            if not pb: pb = UNRANKED
    d = math.log(pa / pb)
    p = 1 / (1 + math.exp(-0.8 * d))
    return dict(kind="ranking", p_home=p, p_away=1 - p, p_draw=None, mu=None, exp_total=None,
                sample=0.25 if imputed else 0.5, hfa=None, n_home=None, n_away=None, imputed=imputed)

# ---------- candidatos ----------
def blend_weight(model, max_w=CORE.MAX_W, n0=CORE.N0):
    """Peso del modelo en pFinal: crece con n juegos, máx. 50%, n0=100."""
    n_h, n_a = model.get("n_home"), model.get("n_away")
    if n_h is not None and n_a is not None:
        n_games = min(int(n_h), int(n_a))
    else:
        n_games = (model.get("sample") or 0) * n0
    return max_w * min(1.0, n_games / n0)

from .config import MAX_GAP, EV_PICK, EV_LEAN, PRICE_MIN, PRICE_MAX, BLOCKED   # MAX_GAP: el modelo no se aleja más de 3 pp del mercado

def _cand(market, side, label, price, p_model, p_nv, w, line=None):
    p_raw = p_model
    if p_nv is not None: p_model = max(p_nv - MAX_GAP, min(p_nv + MAX_GAP, p_model))
    p_final = w * p_model + (1 - w) * p_nv if p_nv is not None else p_model
    dec = am_to_dec(price) if price is not None else None
    ev = (p_final * dec - 1) if dec else None
    edge = (p_final - p_nv) * 100 if p_nv is not None else None
    fair = prob_to_am(p_final)
    maxp = prob_to_am(min(0.999, p_final - MIN_EV_MARGIN * p_final)) if False else None
    # precio máximo: momio donde EV = +2% => dec_min = 1.02 / p_final
    dec_min = (1 + MIN_EV_MARGIN) / p_final if p_final > 0 else None
    max_am = None
    if dec_min and dec_min > 1:
        pp = 1 / dec_min
        max_am = prob_to_am(pp)
    div = abs(p_raw - p_nv) * 100 if p_nv is not None and p_raw is not None else None
    return dict(market=market, side=side, label=label, line=line, price=price, price_txt=fmt_am(price), w=w,
                p_model=p_model, p_model_raw=p_raw, clipped=(abs(p_raw - p_model) > 1e-9), p_nv=p_nv, p_final=p_final, edge=edge, ev=(ev * 100 if ev is not None else None),
                fair=fair, fair_txt=fmt_am(fair), max_price=max_am, max_txt=fmt_am(max_am),
                implied_raw=(am_to_prob(price) if price is not None else None),
                divergence=div, divergence_high=(div is not None and div > DIVERGENCE_HIGH * 100))

def status_for(edge, ev):
    """El estado sale del EV al precio que se paga (ev en %), no del edge del modelo: con el modelo limitado a ±3 pp,
    el valor viene sobre todo de encontrar una cuota mejor que la justa de Pinnacle."""
    if edge is None: return "SIN_LINEA"
    if ev is None: return "PASS"
    if ev >= EV_PICK: return "PICK"
    if ev >= EV_LEAN: return "LEAN"
    return "PASS"

# ---------- precio sharp + mejor cuota + candados de precio ----------
_MK = {"ML": "ml", "Spread": "spread", "Total": "total"}

def _sharp_nv(mk, mkt, side, line):
    """Prob. sin vig de Pinnacle para el lado; en hándicap/total sólo si Pinnacle tiene la MISMA línea."""
    nv = (mk or {}).get("sharp_nv") or {}
    m = nv.get(mkt)
    if not m or m.get(side) is None: return None
    if mkt == "ml": return m[side]
    ln = m.get("line")
    if ln is None or line is None: return None
    ln = float(ln)
    if mkt == "spread" and side == "away": ln = -ln       # la línea guardada es la del local
    return m[side] if abs(ln - float(line)) < 1e-9 else None

MAX_BOOK_GAP = CT.BRECHA_MAX   # una casa que difiere más de 12 pp del justo de Pinnacle casi siempre es un dato cruzado (lados invertidos)

def _best_price(mk, mkt, side, line, ref=None):
    """(casa, cuota) de la mejor oferta real; el detalle (respaldo, descartadas) lo da contrato.mejor_precio."""
    q = CT.mejor_precio(mk, mkt, side, line, ref)
    return (q["book"], q["price"]) if q else None

def reprice(cands, mk, sport=None):
    """Base = Pinnacle sin vig; precio = la mejor cuota entre casas a la misma línea. Recalcula p_final/EV/edge/estado.
    Si no hay Pinnacle para ese mercado, se queda la referencia anterior (consenso/DraftKings) con el mismo tope de ±3 pp."""
    if not mk:
        # Sin comparador no hay contra qué medir el precio: se dice explícitamente, para que ningún filtro lo tome por bueno.
        # (Antes se salía sin marcar nada y el pick pasaba con la probabilidad de la misma casa + 3 pp: Texans −6.5, 19-dic.)
        for c in cands or []:
            c["ev_pin"], c["book_real"], c["respaldo"], c["nv_src"] = None, False, False, None
        return cands
    soccer = sport == "futbol"
    edad = CT.edad(mk)
    if soccer:
        # en fútbol el hándicap ±0.5 es la MISMA apuesta que el ganador (gana sólo si gana): se queda una sola
        sides_ml = {c["side"] for c in cands or [] if c.get("market") == "ML"}
        cands[:] = [c for c in cands if not (c.get("market") == "Spread" and c.get("line") is not None
                                             and abs(abs(float(c["line"])) - 0.5) < 1e-9 and c.get("side") in sides_ml)]
    pdraw = ((mk.get("sharp_nv") or {}).get("ml") or {}).get("draw")
    for c in cands or []:
        mkt = _MK.get(c.get("market"))
        if not mkt: continue
        if soccer and pdraw is not None and c.get("market") in ("ML", "Spread") and c.get("side") in ("home", "away"):
            c["p_draw"] = pdraw
        pin = _sharp_nv(mk, mkt, c["side"], c.get("line"))
        if soccer and mkt == "ml" and pdraw is None: pin = None      # el 1X2 sin la cuota del empate infla a los dos lados
        best = CT.mejor_precio(mk, mkt, c["side"], c.get("line"), ref=pin if pin is not None else c.get("p_nv"))
        c["ev_pin"], c["book_real"], c["respaldo"], c["nv_src"] = None, bool(best), bool(best and best["respaldo"]), None
        c["edad_s"], c["n_casas"], c["descartados"] = edad, (best or {}).get("n_casas", 0), (best or {}).get("descartados") or []
        p_nv = pin if pin is not None else c.get("p_nv")
        price = best["price"] if best else c.get("price")
        if p_nv is None or price is None: continue
        pm = c.get("p_off") if c.get("p_off") is not None else c.get("p_model_raw")
        if pm is None: continue
        # fútbol: el modelo subestima el empate (17 de 32 picks de lado perdidos fueron empates, 29% de los partidos).
        # Ahí la probabilidad es la de Pinnacle tal cual (peso del modelo 0): el valor sólo puede venir del precio.
        # Peso del modelo = 0 cuando hay Pinnacle (auditoría 20-dic, lab/nrnm_vs_pinnacle.py): en 11 de 11 grupos deporte×mercado la
        # probabilidad sin margen de Pinnacle tuvo menor log loss que la oficial mezclada; en ganador (783 partidos) la diferencia es
        # significativa (IC 95 % +0.002 a +0.011). En NFL, ni gradient boosting ni logística con variables propias le agregan al mercado
        # (lab/nfl_ml_vs_mercado.py, 4,349 partidos fuera de muestra). Sin Pinnacle se mantiene la mezcla anterior (±3 pp).
        w = 0.0 if (pin is not None or (soccer and c.get("market") in ("ML", "Spread"))) else c.get("w", 0.5)
        x = _cand(c["market"], c["side"], c["label"], price, pm, p_nv, w, line=c.get("line"))
        for k in ("price", "price_txt", "p_model", "p_model_raw", "clipped", "p_nv", "p_final", "edge", "ev", "fair", "fair_txt",
                  "max_price", "max_txt", "implied_raw", "divergence", "divergence_high", "w"):
            c[k] = x[k]
        if best: c["book"] = best["book"]
        # EV contra Pinnacle SIN el modelo propio, y si el precio es de una casa real (no el consenso de Action Network, que no se apuesta).
        # Récord al 11-dic: valor con EV>=2% sólo contra Pinnacle 18-10 (+9.6u, 68% le ganó al cierre); valor que sólo existía por el
        # modelo 51-42 (-0.3u, 15% le ganó al cierre). El consenso como «casa»: 3-7.
        c["ev_pin"] = round((p_nv * am_to_dec(price) - 1) * 100, 2)
        c["nv_src"] = "Pinnacle" if pin is not None else "mercado"
        c["status"] = status_for(c["edge"], c["ev"])
    return cands

def block_reason(c, sport):
    """Candados del récord real: precios y mercados que han perdido de forma consistente."""
    pr = c.get("price")
    if (sport, c.get("market")) in BLOCKED: return f"{(sport or '').upper()} {c.get('market')}: bloqueado por el récord (pierde de forma consistente)"
    if pr is None: return None
    if pr > PRICE_MAX: return f"Momio {pr:+d} más largo que +{PRICE_MAX}: underdogs así han perdido en el récord"
    if pr < PRICE_MIN: return f"Momio {pr:+d} más caro que {PRICE_MIN}: favoritos así han perdido en el récord"
    return None

def apply_blocks(cands, sport):
    for c in cands or []:
        why = block_reason(c, sport)
        if why:
            c["blocked"] = why
            if c.get("status") in ("PICK", "LEAN", "REVISAR"): c["status"] = "PASS"
    return cands

def build_candidates(model, odds, home_name, away_name):
    """Devuelve lista de candidatos (todos los mercados con precio)."""
    c = []
    w = blend_weight(model)
    nv = (odds or {}).get("nv", {})
    if odds:
        ml = odds["ml"]; nvm = nv.get("ml", {})
        if model.get("p_draw") is not None and "draw" not in ml: nvm = {}      # 1X2 sin empate: no hay probabilidad sin margen
        for side, nm, key in (("home", home_name, "p_home"), ("away", away_name, "p_away"), ("draw", "Empate", "p_draw")):
            if side in ml and model.get(key) is not None:
                c.append(_cand("ML", side, f"{nm} ML" if side != "draw" else "Empate (1X2)", ml[side], model[key], nvm.get(side), w))
        sp = odds["spread"]; nvs = nv.get("spread", {})
        if "cover" in model:
            espejo = len(sp) == 2 and abs(sp["home"]["line"] + sp["away"]["line"]) > 1e-9      # los dos lados con líneas que no son la misma apuesta
            for side, nm in (("home", home_name), ("away", away_name)):
                if side in sp and not espejo:
                    L = sp[side]["line"]
                    if (L * 4) % 2 != 0: continue   # líneas de cuarto: sin modelar
                    if side == "home": win = model["cover"](-L)[0]
                    else:
                        # visitante cubre si (j - i) > -L  <=> (i - j) < L
                        win = model["cover"](L)[1]
                    ln = f"{L:+g}"
                    c.append(_cand("Spread", side, f"{nm} {ln}", sp[side]["price"], win, nvs.get(side), w, line=L))
            tt = odds["total"]; nvt = nv.get("total", {})
            for side, nm in (("over", "Over"), ("under", "Under")):
                if side in tt:
                    T = tt[side]["line"]
                    if (T * 4) % 2 != 0: continue
                    win = model["total"](T)[0] if side == "over" else model["total"](T)[1]
                    c.append(_cand("Total", side, f"{nm} {T:g}", tt[side]["price"], win, nvt.get(side), w, line=T))
    bt = (odds or {}).get("btts") or {}
    if bt and model.get("p_btts") is not None:                     # ambos anotan (fútbol): cuota real de DraftKings vía ESPN
        nvb = nv.get("btts", {})
        for side, nm in (("yes", "Ambos anotan: Sí"), ("no", "Ambos anotan: No")):
            if bt.get(side) is not None:
                c.append(_cand("BTTS", side, nm, bt[side], model["p_btts"] if side == "yes" else 1 - model["p_btts"], nvb.get(side), w))
    for x in c: x["status"] = status_for(x["edge"], x["ev"])
    return c

def confidence(model, odds, flags, family):
    """Nivel de confianza 🟢/🟡/🔴 según muestra, divergencia vs mercado, lesiones clave y datos."""
    score = 0
    s = model["sample"]
    score += 2 if s >= 0.85 else (1 if s >= 0.45 else 0)
    reasons = []
    if s < 0.45: reasons.append("muestra pequeña (pocos juegos en la temporada)")
    if odds and odds.get("nv", {}).get("ml"):
        # hay precio de mercado para contrastar. La divergencia modelo vs mercado ya NO resta confianza:
        # el modelo predice peor que el mercado, así que discrepar de él no dice nada del pick
        score += 1
        nv = odds["nv"]["ml"]
        if abs(model["p_home"] - nv.get("home", model["p_home"])) > DIVERGENCE_HIGH:
            reasons.append("Aviso: el modelo crudo difiere > 10 pp del mercado (informativo, no resta)")
    else:
        reasons.append("sin línea de mercado para contrastar")
        score -= 1
    if flags.get("key_injury"): score -= 1; reasons.append("jugador clave en lista de lesionados")
    if family == "baseball" and not flags.get("pitchers_known"): score -= 1; reasons.append("abridores no confirmados")
    if family in ("tennis",): score = min(score, 0); reasons.append("modelo de tenis simple (sólo ranking, sin superficie/forma)")
    lvl = "Alta" if score >= 3 else ("Media" if score >= 1 else "Baja")
    return dict(level=lvl, emoji={"Alta": "🟢", "Media": "🟡", "Baja": "🔴"}[lvl], score=score, reasons=reasons)

STATUS_META = {
    "PICK": ("🔥", "PICK"), "LEAN": ("🟡", "LEAN LIGERO"), "PASS": ("⛔", "PASS"), "SIN_LINEA": ("🔍", "SIN LÍNEA"),
}

def rank_key(c):
    """Orden: mayor EV (al precio pagado), luego confianza, luego edge. (La divergencia del modelo ya no castiga.)"""
    ev = c.get("ev") if c.get("ev") is not None else -999
    cw = CONF_RANK.get(c.get("conf_level") or "Baja", 0)
    edge = c.get("edge") if c.get("edge") is not None else -99
    return (-ev, -cw, -edge)

def decide(cands, model, home_name, away_name):
    """Lean siempre presente. PASS sólo si no hay edge. Orden por EV y confianza, no por edge crudo."""
    out = {"candidates": sorted(cands, key=rank_key)}
    if cands:
        best = out["candidates"][0]
        out["lean"] = best
        out["status"] = best["status"]
    else:
        # sin línea: lean = favorito del modelo
        fav_home = model["p_home"] >= model["p_away"] if model.get("p_draw") is None else (model["p_home"] >= max(model["p_away"], model["p_draw"]))
        side = "home" if fav_home else "away"
        if model.get("p_draw") is not None and model["p_draw"] > max(model["p_home"], model["p_away"]): side = "draw"
        p = {"home": model["p_home"], "away": model["p_away"], "draw": model.get("p_draw")}[side]
        nm = {"home": home_name, "away": away_name, "draw": "Empate"}[side]
        dec_min = (1 + MIN_EV_MARGIN) / p
        out["lean"] = dict(market="ML", side=side, label=f"{nm} ML", price=None, price_txt=None, p_model=p, p_nv=None, p_final=p,
                           edge=None, ev=None, fair=prob_to_am(p), fair_txt=fmt_am(prob_to_am(p)),
                           max_price=prob_to_am(1 / dec_min), max_txt=fmt_am(prob_to_am(1 / dec_min)), status="SIN_LINEA", implied_raw=None)
        out["status"] = "SIN_LINEA"
    return out


def apply_confidence(cands, conf):
    """Aplica confianza y divergencia. El umbral PICK/LEAN/PASS ya lo fijó status_for (edge/EV).
    gap>10 pp → REVISAR; confianza Baja degrada PICK a LEAN."""
    lvl = (conf or {}).get("level")
    for c in cands:
        c["conf_level"] = lvl
        if c.get("status") == "SIN_LINEA" or c.get("edge") is None:
            continue
        ev_frac = (c["ev"] / 100.0) if c.get("ev") is not None else None
        st = CORE.pick_state(c.get("edge"), ev_frac, lvl, c.get("divergence"))
        if st == "REVISAR":
            c["flag"] = "Divergencia alta"
            c["edge_display"] = None
            c["status"] = "REVISAR"
            c["downgraded"] = True
            c["downgraded_reason"] = "Divergencia alta"
        else:
            c["edge_display"] = c.get("edge")
            if c.get("divergence_high"): c["flag"] = "Divergencia alta (informativo: el modelo crudo difiere > 10 pp del mercado)"
            if c.get("status") == "PICK" and (lvl or "").lower() == "baja":
                c["status"] = "LEAN"
                c["downgraded"] = True
