"""Filtro de calidad de picks NRNM y panel de 6 señales.

Predicción (ganador) y pick principal salen del mismo pFinal.
El pick publicado coincide siempre con el lado predicho; si no hay consenso
de señales, el juego queda PASS/REVISAR sin pick principal.
Nunca se inventan cifras: lo que falta se marca «sin dato».
"""
from __future__ import annotations

from . import core as CORE
from . import model as M
from . import contrato as CT

SIGNALS = (
    ("modelo", "Modelo (probabilidad oficial NRNM)"),
    ("movimiento", "Movimiento de línea"),
    ("rlm", "RLM / dinero profesional"),
    ("tendencias", "Tendencias"),
    ("lesiones", "Lesiones y alineaciones"),
    ("fisico", "Contexto físico / clima"),
    ("publico", "Público (% de apuestas)"),
)
CONTRARIAN_MAX = 35   # % de apuestas: con 35% o menos de este lado, el pick va CONTRA el público

MIN_PRESENT = 4
MIN_AGREE = 4
MAX_AGAINST = 1   # publicar: a lo sumo 1 señal con dato en contra
DAILY_CAP = 10
CONF_OK = ("Media", "Alta")


def _n_games(mdl):
    if not mdl:
        return 0
    if mdl.get("sample") is not None:
        try:
            return int(mdl["sample"])
        except (TypeError, ValueError):
            pass
    try:
        return int(mdl.get("n_home") or 0) + int(mdl.get("n_away") or 0)
    except (TypeError, ValueError):
        return 0


def pfinal_view(cands=None, mdl=None, odds=None, fam=None):
    """Ganador y probs a partir del mismo pFinal que usan los candidatos."""
    ml = {c["side"]: c for c in (cands or []) if c.get("market") == "ML" and c.get("p_final") is not None and c.get("side")}
    if ml:
        probs = {s: float(ml[s]["p_final"]) for s in ml}
        side = max(probs, key=probs.get)
        return dict(winner=dict(side=side, p=probs[side], probs=probs, src="pfinal"))
    if not mdl:
        return None
    n = _n_games(mdl)
    nv = ((odds or {}).get("nv") or {}).get("ml") or {}

    def blend(pm, pnv):
        if pm is None:
            return pnv
        if pnv is None:
            return pm
        try:
            return CORE.p_final(pm, pnv, n)
        except Exception:
            return pm

    if fam == "soccer" or mdl.get("p_draw") is not None:
        raw = (("home", mdl.get("p_home"), nv.get("home")),
               ("draw", mdl.get("p_draw"), nv.get("draw")),
               ("away", mdl.get("p_away"), nv.get("away")))
        probs = {k: blend(pm, pnv) for k, pm, pnv in raw if blend(pm, pnv) is not None}
        z = sum(probs.values()) or 1.0
        probs = {k: v / z for k, v in probs.items()}
    else:
        ph = blend(mdl.get("p_home"), nv.get("home"))
        if ph is None:
            return None
        probs = dict(home=float(ph), away=1.0 - float(ph))
    side = max(probs, key=probs.get)
    return dict(winner=dict(side=side, p=probs[side], probs=probs, src="pfinal"))


def _score_pair(pred, fam=None):
    sc = (pred or {}).get("score") or {}
    if fam == "tennis" or (pred or {}).get("kind") == "tenis":
        g = sc.get("games")
        if isinstance(g, (list, tuple)) and len(g) == 2:
            return g[0], g[1]
        if sc.get("home") is not None and sc.get("away") is not None:
            return sc["home"], sc["away"]
        return None, None
    if sc.get("home") is None or sc.get("away") is None:
        return None, None
    return sc["home"], sc["away"]


def consistent_with_pred(pred, cand, fam=None):
    """True si el candidato encaja con el ganador / marcador / total / hándicap predichos."""
    if not pred or not cand:
        return False
    mk, side, line = cand.get("market"), cand.get("side"), cand.get("line")
    mk = {"ml": "ML", "spread": "Spread", "total": "Total", "btts": "BTTS", "ou": "OU",
          "sspread": "Spread", "stotal": "Total"}.get(mk, mk)
    if not mk or not side:
        return False
    h, a = _score_pair(pred, fam)
    if mk == "ML":
        w = ((pred.get("winner") or {}).get("side"))
        return w is not None and side == w
    if mk in ("Total", "OU") and h is not None:
        t = pred.get("total") or {}
        if t.get("side") and t.get("line") is not None and line is not None:
            try:
                return side == t["side"] and abs(float(t["line"]) - float(line)) < 1e-6
            except (TypeError, ValueError):
                return False
        if t.get("side") and (line is None or t.get("line") is None):
            return side == t["side"]
        if line is None:
            return False
        tot = h + a
        try:
            L = float(line)
        except (TypeError, ValueError):
            return False
        if tot == L:
            return False
        return (tot > L) == (side == "over")
    if mk == "Spread" and h is not None:
        s = pred.get("spread") or {}
        if s.get("side") and s.get("line") is not None and line is not None:
            try:
                pred_home = float(s["line"])
                cand_home = float(line) if side == "home" else -float(line)
            except (TypeError, ValueError):
                return False
            return side == s["side"] and abs(pred_home - cand_home) < 1e-6
        if s.get("side") and (line is None or s.get("line") is None):
            return side == s["side"]
        L = line if line is not None else s.get("line")
        if L is None:
            return side == ((pred.get("winner") or {}).get("side"))
        try:
            Lh = float(L) if (s.get("side") is None or side == "home" or cand.get("side") == "home") else -float(L)
        except (TypeError, ValueError):
            return False
        # línea del LOCAL: si el candidato es visita, la línea viene del lado visita
        if side == "away" and line is not None and s.get("line") is not None and abs(float(line) - float(s["line"])) > 1e-9:
            # candidato trae línea del away: convertir a línea del local
            Lh = -float(line)
        elif side == "away" and line is not None and s.get("line") is None:
            Lh = -float(line)
        elif side == "home" and line is not None:
            Lh = float(line)
        elif s.get("line") is not None:
            Lh = float(s["line"])
        d = h - a + Lh
        if d == 0:
            return False
        return (d > 0) == (side == "home")
    if mk == "BTTS" and h is not None:
        b = pred.get("btts") or {}
        if b.get("side"):
            return side == b["side"]
        both = h > 0 and a > 0
        return (side == "yes") == both
    if mk in ("Corners", "corners"):
        c = pred.get("corners") or {}
        return (not c) or side == c.get("side")
    return False


def _main_side_ok(pred, cand):
    """El pick principal (ML o spread) debe coincidir con el lado ganador / hándicap predicho."""
    if not pred or not cand:
        return False
    mk = cand.get("market")
    if mk == "ML":
        return cand.get("side") == ((pred.get("winner") or {}).get("side"))
    if mk == "Spread":
        sp = (pred.get("spread") or {}).get("side")
        if sp:
            return cand.get("side") == sp
        return cand.get("side") == ((pred.get("winner") or {}).get("side"))
    return False


def _sig(key, verdict, detail, figures=None):
    label = dict(SIGNALS).get(key, key)
    return dict(key=key, label=label, verdict=verdict, detail=detail or "sin dato", figures=figures or {})


def _pct(x, digits=1):
    if x is None:
        return "sin dato"
    try:
        return f"{float(x) * 100:.{digits}f}%" if abs(float(x)) <= 1.5 else f"{float(x):.{digits}f}%"
    except (TypeError, ValueError):
        return "sin dato"


def _am(o):
    if o is None:
        return "sin dato"
    try:
        o = int(o)
    except (TypeError, ValueError):
        return "sin dato"
    return f"+{o}" if o > 0 else str(o)


def ev_as_pct(ev):
    """model.py guarda ev en porcentaje; algunos tests/candidatos viejos usan fracción (|ev|≤1)."""
    if ev is None:
        return None
    ev = float(ev)
    return ev * 100.0 if abs(ev) <= 1.0 else ev


def _modelo(cand, pred):
    """Dos conceptos separados: «Favorito deportivo» (probabilidad oficial) y «Valor» (EV al precio disponible)."""
    pf = cand.get("p_final")
    pnv = cand.get("p_nv")
    pm = cand.get("p_model")
    ev = cand.get("ev")
    w = ((pred or {}).get("winner") or {})
    if pf is None:
        return _sig("modelo", "sin_dato", "Probabilidad oficial: sin dato", dict(p_final=pf, p_nv=pnv, p_model=pm, ev=ev, edge=cand.get("edge")))
    if cand.get("market") == "ML" and w.get("side"):
        fav = cand.get("side") == w["side"]
    else:
        fav = float(pf) >= 0.5
    evp = ev_as_pct(ev) if ev is not None else None
    val = evp is not None and evp > 0
    figs = dict(p_final=pf, p_nv=pnv, p_model=pm, ev=ev, edge=cand.get("edge"), favorito=fav, valor=(val if evp is not None else None))
    bits = [f"Favorito deportivo: {'sí' if fav else 'no'} (prob. oficial NRNM {_pct(pf)})",
            f"Valor: {'EV+ ' + format(evp, '+.1f') + '%' if val else ('sin valor (EV ' + format(evp, '+.1f') + '%)' if evp is not None else 'sin cuota')}",
            f"entradas: modelo {_pct(pm)} · mercado s/vig {_pct(pnv)}"]
    if w.get("side") is not None:
        bits.append(f"ganador del juego (misma prob. oficial): {w['side']} ({_pct(w.get('p'))})")
    verd = "a_favor" if (fav and val) else ("mixto" if (fav or val) else "en_contra")
    return _sig("modelo", verd, " · ".join(bits), figs)


def _moves_for(out, cand):
    """Apertura vs actual y etiquetas STEAM/REZAGADA, sin inventar."""
    figs = dict(open_odds=None, now_odds=None, open_line=None, now_line=None, d_nv_pp=None, tags=[], books=[])
    mk = {"ML": "ml", "Spread": "spread", "Total": "total"}.get(cand.get("market") or "")
    side = cand.get("side")
    mv = ((out.get("market") or {}).get("movement") or {})
    toward = None
    detail_parts = []
    if mk == "ml" and isinstance(mv.get("ml"), dict):
        row = mv["ml"].get(side) or {}
        figs["open_odds"] = row.get("open")
        figs["now_odds"] = row.get("cur")
        figs["d_nv_pp"] = row.get("d_nv_pp")
        if row:
            detail_parts.append(f"apertura {_am(row.get('open'))} → actual {_am(row.get('cur'))}"
                                + (f" ({row['d_nv_pp']:+.1f} pp s/vig)" if row.get("d_nv_pp") is not None else ""))
            if row.get("d_nv_pp") is not None:
                toward = row["d_nv_pp"] >= 0.5
                if abs(row["d_nv_pp"]) < 0.5:
                    toward = None  # movimiento irrelevante
    elif mk == "spread" and mv.get("spread"):
        row = mv["spread"]
        figs["open_line"] = row.get("open_line")
        figs["now_line"] = row.get("cur_line")
        d = row.get("d_line_home")
        figs["d_line"] = d
        detail_parts.append(f"línea local {row.get('open_line')} → {row.get('cur_line')}"
                            + (f" ({d:+.2f} pts)" if d is not None else ""))
        if d is not None:
            # línea del local baja (más negativa) favorece al local
            if side == "home":
                toward = d < -0.25
                if abs(d) < 0.25:
                    toward = None
            elif side == "away":
                toward = d > 0.25
                if abs(d) < 0.25:
                    toward = None
    elif mk == "total" and mv.get("total"):
        row = mv["total"]
        figs["open_line"] = row.get("open_line")
        figs["now_line"] = row.get("cur_line")
        d = row.get("d_line")
        figs["d_line"] = d
        detail_parts.append(f"total {row.get('open_line')} → {row.get('cur_line')}"
                            + (f" ({d:+.2f} pts)" if d is not None else ""))
        if d is not None:
            if side == "over":
                toward = d > 0.25
            elif side == "under":
                toward = d < -0.25
            if abs(d) < 0.25:
                toward = None

    # historial por casa + detector
    alerts = []
    try:
        from . import history as HIST, lineas as LN
        g = out.get("game") or {}
        if g.get("league") and g.get("id"):
            ser = ((out.get("market") or {}).get("history")) or HIST.series(g["league"], g["id"])
            figs["n_points"] = ser.get("n_points") if isinstance(ser, dict) else None
            if isinstance(ser, dict) and ser.get("n_points"):
                # por casa: apertura → actual
                books = []
                lines = (ser.get("lines") or {}).get(mk or "", {})
                for book, sides in lines.items():
                    pts = (sides or {}).get(side) or []
                    if len(pts) >= 1:
                        books.append(dict(book=book, open_odds=pts[0][2] if pts[0] else None,
                                          now_odds=pts[-1][2] if pts[-1] else None,
                                          open_line=pts[0][1] if pts[0] else None,
                                          now_line=pts[-1][1] if pts[-1] else None, n=len(pts)))
                figs["books"] = books
                if books:
                    bits = []
                    for b in books[:8]:
                        bits.append(f"{b['book']} {_am(b.get('open_odds'))}→{_am(b.get('now_odds'))}")
                    detail_parts.append("por casa: " + "; ".join(bits))
                try:
                    alerts = [a for a in LN.detect(ser) if a.get("market") == (mk or "") and a.get("side") == side]
                except Exception:
                    alerts = []
    except Exception:
        alerts = []

    tags = []
    for a in alerts:
        tags.extend(a.get("tags") or [])
        if figs.get("open_odds") is None:
            figs["open_odds"] = a.get("open_odds")
            figs["now_odds"] = a.get("now_odds")
        if a.get("pp") is not None and figs.get("d_nv_pp") is None:
            figs["d_nv_pp"] = a["pp"]
            if toward is None:
                toward = a["pp"] > 0
        detail_parts.append(f"consenso {a.get('pp'):+.1f} pp" if a.get("pp") is not None else "movimiento detectado")
    figs["tags"] = tags
    if tags:
        detail_parts.append("etiquetas: " + ", ".join(tags))

    if toward is True:
        return _sig("movimiento", "a_favor", " · ".join(detail_parts) or "la línea se movió a favor", figs)
    if toward is False:
        return _sig("movimiento", "en_contra", " · ".join(detail_parts) or "la línea se movió en contra", figs)
    if detail_parts:
        return _sig("movimiento", "neutral", " · ".join(detail_parts) + " · sin movimiento relevante", figs)
    return _sig("movimiento", "sin_dato", "Movimiento de línea: sin dato (aún no hay historial de apertura vs actual)", figs)


def _rlm(cand, out):
    sig = (cand or {}).get("signals") or {}
    tickets, money = sig.get("tickets"), sig.get("money")
    figs = dict(tickets=tickets, money=money, rlm=sig.get("rlm"), rlm_side=sig.get("rlm_side"),
                sharp=sig.get("sharp"), verdict=sig.get("verdict"), tags=sig.get("tags"))
    # respaldo desde splits del mercado si el candidato no trae signals
    if tickets is None or money is None:
        sp = ((out.get("market") or {}).get("splits") or {})
        mk = {"ML": "ml", "Spread": "spread", "Total": "total"}.get((cand or {}).get("market") or "")
        row = (sp.get(mk) or {}).get((cand or {}).get("side")) if mk else None
        if isinstance(row, dict):
            tickets = row.get("tickets") if tickets is None else tickets
            money = row.get("money") if money is None else money
            figs["tickets"], figs["money"] = tickets, money
        elif isinstance(row, (list, tuple)) and row:
            last = row[-1]
            if len(last) >= 3:
                tickets = last[1] if tickets is None else tickets
                money = last[2] if money is None else money
                figs["tickets"], figs["money"] = tickets, money
    parts = []
    if tickets is not None or money is not None:
        parts.append(f"% apuestas {tickets if tickets is not None else 'sin dato'} / % dinero {money if money is not None else 'sin dato'}")
    if sig.get("rlm"):
        parts.append(f"RLM hacia {sig.get('rlm_side') or 'un lado'}")
    tags = sig.get("tags") or []
    if tags:
        labs = [t[1] if isinstance(t, (list, tuple)) and len(t) > 1 else str(t) for t in tags]
        parts.append(", ".join(labs))
    verd = sig.get("verdict")
    if verd in ("a_favor", "en_contra", "mixto", "neutral"):
        return _sig("rlm", verd, " · ".join(parts) or verd, figs)
    if tickets is None and money is None and not sig.get("rlm") and not tags:
        return _sig("rlm", "sin_dato", "% apuestas / % dinero / RLM: sin dato", figs)
    # heurística mínima si hay splits crudos sin verdict
    if tickets is not None and money is not None:
        try:
            t, m = float(tickets), float(money)
            if t <= 100:
                pass
            gap = m - t
            if gap >= 15 and m >= 50:
                return _sig("rlm", "a_favor", " · ".join(parts) + f" · dinero profesional: % dinero − % apuestas = +{gap:.0f} pp", figs)
            return _sig("rlm", "neutral", " · ".join(parts) + " · sin RLM ni dinero − apuestas ≥ 15 pp: no se etiqueta como dinero profesional", figs)
        except (TypeError, ValueError):
            pass
    return _sig("rlm", "sin_dato", " · ".join(parts) or "% apuestas / % dinero / RLM: sin dato", figs)


def _form_of(teams, tid):
    if not teams or tid is None:
        return None
    return teams.get(tid) or teams.get(str(tid))


def _trends(out, cand, pred):
    g = out.get("game") or {}
    teams = out.get("teams") or {}
    ats = out.get("ats") or []
    mk = cand.get("market")
    side = cand.get("side")
    figs = {}
    parts = []
    # forma reciente del lado elegidos
    if mk in ("ML", "Spread") and side in ("home", "away"):
        tid = (g.get(side) or {}).get("id")
        oid = (g.get("away" if side == "home" else "home") or {}).get("id")
        me, opp = _form_of(teams, tid), _form_of(teams, oid)
        def wr(s, key="last5"):
            r = (s or {}).get(key) or {}
            n = r.get("n") or 0
            if not n:
                return None
            return dict(w=r.get("w"), l=r.get("l"), d=r.get("d"), n=n, text=r.get("text"), rate=(r.get("w") or 0) / n)
        m5, o5 = wr(me), wr(opp)
        m10, o10 = wr(me, "last10"), wr(opp, "last10")
        figs["last5"], figs["last10"] = m5, m10
        figs["opp_last5"] = o5
        if me and me.get("streak"):
            parts.append(f"racha {me['streak']}")
            figs["streak"] = me["streak"]
        if m5:
            parts.append(f"últimos 5: {m5.get('text')} ({_pct(m5['rate'])})")
        if m10:
            parts.append(f"últimos 10: {m10.get('text')}")
        if o5:
            parts.append(f"rival últimos 5: {o5.get('text')}")
        # ATS si ESPN lo publicó
        ats_txt = []
        for row in ats:
            recs = row.get("records") or []
            name = row.get("team") or ""
            for rec in recs:
                typ = (rec.get("type") or rec.get("displayValue") or "").lower()
                sm = rec.get("summary") or rec.get("displayValue")
                if sm and ("ats" in typ or typ == "spread" or "against" in typ):
                    ats_txt.append(f"{name} ATS {sm}")
                if sm and typ in ("ou", "over-under", "overunder") or (sm and "ou" == typ):
                    ats_txt.append(f"{name} O/U {sm}")
        if ats_txt:
            parts.append("; ".join(ats_txt[:4]))
            figs["ats"] = ats_txt
        if m5 and o5 and m5["n"] >= 3 and o5["n"] >= 3:
            if m5["rate"] > o5["rate"] + 0.05:
                return _sig("tendencias", "a_favor", " · ".join(parts), figs)
            if m5["rate"] + 0.05 < o5["rate"]:
                return _sig("tendencias", "en_contra", " · ".join(parts), figs)
            return _sig("tendencias", "neutral", " · ".join(parts) + " · forma pareja", figs)
        if m5 and m5["n"] >= 3:
            if m5["rate"] >= 0.6:
                return _sig("tendencias", "a_favor", " · ".join(parts), figs)
            if m5["rate"] <= 0.35:
                return _sig("tendencias", "en_contra", " · ".join(parts), figs)
            return _sig("tendencias", "neutral", " · ".join(parts), figs)
        if parts:
            return _sig("tendencias", "sin_dato", " · ".join(parts) + " · muestra insuficiente", figs)
        return _sig("tendencias", "sin_dato", "Tendencias ATS/forma: sin dato", figs)
    if mk == "Total":
        # promedio combinado reciente vs línea
        line = cand.get("line") or ((pred or {}).get("total") or {}).get("line")
        avgs = []
        for s in ("home", "away"):
            tid = (g.get(s) or {}).get("id")
            rec = (_form_of(teams, tid) or {}).get("recent") or []
            r5 = rec[:5]
            if r5:
                avg = sum((r.get("pf") or 0) + (r.get("pa") or 0) for r in r5) / len(r5)
                avgs.append(avg)
                parts.append(f"{(g.get(s) or {}).get('short') or s}: {avg:.1f} pts/juegos combinados (últimos {len(r5)})")
        figs["recent_combined"] = avgs
        figs["line"] = line
        if avgs and line is not None:
            mean = sum(avgs) / len(avgs)
            parts.append(f"línea {line:g}")
            if side == "over":
                verd = "a_favor" if mean > float(line) + 0.5 else ("en_contra" if mean < float(line) - 0.5 else "neutral")
            else:
                verd = "a_favor" if mean < float(line) - 0.5 else ("en_contra" if mean > float(line) + 0.5 else "neutral")
            return _sig("tendencias", verd, " · ".join(parts), figs)
        if parts:
            return _sig("tendencias", "sin_dato", " · ".join(parts) + " · línea del total: sin dato", figs)
        return _sig("tendencias", "sin_dato", "Tendencias O/U: sin dato", figs)
    return _sig("tendencias", "sin_dato", "Tendencias: sin dato", figs)


def _inj_out(entries):
    out = []
    for e in entries or []:
        st = (e.get("status") or e.get("status_es") or "")
        bucket = (e.get("bucket") or "").lower()
        name = e.get("name") or e.get("nombre")
        if not name:
            continue
        low = st.lower()
        if bucket in ("out", "ir", "susp") or any(k in low for k in ("out", "injured reserve", "suspension", "inactive", "il")):
            if "day-to-day" in low or "probable" in low or "questionable" in low or "doubtful" in low:
                if "out" not in low and "reserve" not in low:
                    continue
            out.append(f"{name} ({st})")
    return out


def _lesiones(out, cand):
    g = out.get("game") or {}
    side = cand.get("side") if cand.get("market") in ("ML", "Spread") else None
    figs = {}
    parts = []
    # alineaciones
    lu = out.get("lineups") or {}
    sides_lu = (lu.get("sides") if isinstance(lu, dict) else None) or {}
    confirmed = []
    unpublished = []
    for s in ("home", "away"):
        block = sides_lu.get(s) or {}
        st = block.get("status")
        if st == "confirmado":
            confirmed.append(s)
            n = len(block.get("players") or block.get("pls") or [])
            parts.append(f"alineación {s} confirmada" + (f" ({n} jug.)" if n else ""))
        elif st == "proyectado":
            parts.append(f"alineación {s} proyectada (no confirmada)")
        elif st == "sin_publicar":
            unpublished.append(s)
    figs["lineups"] = {s: (sides_lu.get(s) or {}).get("status") for s in ("home", "away")} if sides_lu else {}

    # QB / estrella fuera
    qb = ((out.get("model") or {}).get("qb_out") or {})
    qb_sides = qb.get("sides") or []
    figs["qb_out"] = qb_sides
    key_names = (out.get("model") or {}).get("key_injuries") or []
    figs["key_injuries"] = key_names

    full = ((out.get("injuries_full") or {}).get("sides") or {})
    inj_by_side = {}
    for s in ("home", "away"):
        entries = (full.get(s) or {}).get("entries")
        if not entries:
            tid = (g.get(s) or {}).get("id")
            entries = (out.get("injuries") or {}).get(tid) or (out.get("injuries") or {}).get(str(tid) or "")
        outs = _inj_out(entries)
        inj_by_side[s] = outs
        if outs:
            parts.append(f"{s}: fuera {', '.join(outs[:4])}")
    figs["out"] = inj_by_side

    if not sides_lu and not qb_sides and not key_names and not any(inj_by_side.values()) and not (out.get("injuries") or {}):
        return _sig("lesiones", "sin_dato", "Lesiones y alineaciones: sin dato", figs)

    # veredicto relativo al lado del pick (ML/spread); en totales, una baja ofensiva clave va en contra del over
    pick_team = side if side in ("home", "away") else None
    opp = "away" if pick_team == "home" else ("home" if pick_team == "away" else None)
    qb_pick_out = any(x.get("out") and x.get("side") == pick_team for x in qb_sides)
    qb_opp_out = any(x.get("out") and x.get("side") == opp for x in qb_sides)
    if qb.get("notes"):
        parts.extend(qb["notes"])

    if cand.get("market") == "Total":
        # star/QB out usually lowers scoring
        if qb.get("applied") or key_names:
            verd = "en_contra" if cand.get("side") == "over" else "a_favor"
            return _sig("lesiones", verd, " · ".join(parts) or "baja clave afecta el total", figs)
        if confirmed and not key_names:
            return _sig("lesiones", "neutral", " · ".join(parts) or "alineaciones sin baja clave reportada", figs)
        if parts:
            return _sig("lesiones", "neutral", " · ".join(parts), figs)
        return _sig("lesiones", "sin_dato", "Lesiones y alineaciones: sin dato", figs)

    if qb_pick_out:
        return _sig("lesiones", "en_contra", " · ".join(parts) or "QB/estrella del lado elegido está fuera", figs)
    if qb_opp_out:
        return _sig("lesiones", "a_favor", " · ".join(parts) or "QB/estrella del rival está fuera", figs)

    # lesionados clave del summary (líderes)
    if key_names and pick_team:
        # no siempre sabemos el lado del lesionado en key_names; si hay injuries indexados, cruce
        pick_outs = inj_by_side.get(pick_team) or []
        opp_outs = inj_by_side.get(opp) or []
        if pick_outs and not opp_outs:
            return _sig("lesiones", "en_contra", " · ".join(parts), figs)
        if opp_outs and not pick_outs:
            return _sig("lesiones", "a_favor", " · ".join(parts), figs)
        return _sig("lesiones", "neutral", " · ".join(parts) + " · bajas en ambos o lado no atribuible", figs)

    if pick_team and (inj_by_side.get(pick_team) or inj_by_side.get(opp)):
        n_p, n_o = len(inj_by_side.get(pick_team) or []), len(inj_by_side.get(opp) or [])
        if n_p > n_o + 1:
            return _sig("lesiones", "en_contra", " · ".join(parts), figs)
        if n_o > n_p + 1:
            return _sig("lesiones", "a_favor", " · ".join(parts), figs)
        return _sig("lesiones", "neutral", " · ".join(parts) or "bajas similares", figs)

    if confirmed:
        return _sig("lesiones", "neutral", " · ".join(parts) or "alineaciones confirmadas, sin baja clave", figs)      # vale igual para los dos lados: no es «a favor»
    if parts:
        return _sig("lesiones", "sin_dato" if unpublished and not confirmed else "neutral",
                    " · ".join(parts), figs)
    return _sig("lesiones", "sin_dato", "Lesiones y alineaciones: sin dato", figs)


def _compute_rest(out):
    if out.get("rest"):
        return out["rest"]
    try:
        from .data import parse_dt, CDMX
    except Exception:
        return {}
    g = out.get("game") or {}
    gd = parse_dt(g.get("date"))
    if not gd:
        return {}
    sport = g.get("sport") or ""
    fam = "basketball" if sport in ("nba", "ncaab", "baloncesto") else (
        "hockey" if sport in ("nhl", "hockey") else sport)
    gday = gd.astimezone(CDMX).date()
    teams = out.get("teams") or {}
    rest = {}
    for s in ("home", "away"):
        tid = (g.get(s) or {}).get("id")
        recent = (_form_of(teams, tid) or {}).get("recent") or []
        dates = []
        for r in recent:
            d = parse_dt(r.get("date"))
            if d:
                day = d.astimezone(CDMX).date()
                if day < gday:
                    dates.append(day)
        if not dates:
            continue
        last = max(dates)
        days = (gday - last).days - 1
        n7 = sum(1 for x in dates if 0 <= (gday - x).days <= 7)
        rest[s] = dict(days=days, b2b=(days == 0 and fam in ("basketball", "hockey")), n7=n7, last=last.isoformat())
    return rest


def _wx_bits(wx):
    if not wx:
        return [], {}
    figs = {}
    parts = []
    status = wx.get("status")
    if status == "sin_dato" and not wx.get("espn") and wx.get("temp_f") is None and wx.get("temp") is None:
        return ["clima: sin dato"], dict(status="sin_dato", reason=wx.get("reason"))
    temp = wx.get("temp_c") if wx.get("temp_c") is not None else wx.get("temp")
    temp_f = wx.get("temp_f") or (wx.get("espn") or {}).get("temp_f")
    wind = wx.get("wind") or wx.get("wind_kmh") or wx.get("gust") or (wx.get("espn") or {}).get("gust")
    precip = wx.get("precip") or wx.get("precipitation") or (wx.get("espn") or {}).get("precip")
    cond = wx.get("condition") or wx.get("summary") or wx.get("text")
    indoor = wx.get("indoor")
    if indoor:
        parts.append("estadio cubierto")
        figs["indoor"] = True
    if temp is not None:
        parts.append(f"{temp:g} °C")
        figs["temp_c"] = temp
    elif temp_f is not None:
        parts.append(f"{temp_f:g} °F")
        figs["temp_f"] = temp_f
    if wind is not None:
        parts.append(f"viento/ráfaga {wind}")
        figs["wind"] = wind
    if precip is not None:
        parts.append(f"precipitación {precip}")
        figs["precip"] = precip
    if cond:
        parts.append(str(cond))
        figs["condition"] = cond
    if wx.get("reason") and not parts:
        parts.append(f"clima: {wx['reason']}")
    return parts, figs


def _fisico(out, cand):
    rest = _compute_rest(out)
    g = out.get("game") or {}
    wx = out.get("weather") or g.get("weather") or {}
    side = cand.get("side") if cand.get("market") in ("ML", "Spread") else None
    parts, figs = [], dict(rest=rest)
    for s in ("home", "away"):
        r = rest.get(s) or {}
        if not r:
            continue
        bit = f"{s}: {r.get('days')} día(s) de descanso"
        if r.get("b2b"):
            bit += " · back-to-back"
        if r.get("n7") is not None:
            bit += f" · {r['n7']} juegos en 7 días"
        parts.append(bit)
    wx_parts, wx_figs = _wx_bits(wx)
    figs["weather"] = wx_figs
    parts.extend(wx_parts)

    if not rest and (not wx or wx.get("status") == "sin_dato") and not wx_figs and not any(wx_parts):
        return _sig("fisico", "sin_dato", "Descanso, viajes y clima: sin dato", figs)

    # veredicto
    if side in ("home", "away") and rest:
        me, opp = rest.get(side) or {}, rest.get("away" if side == "home" else "home") or {}
        if me.get("b2b") and not opp.get("b2b"):
            return _sig("fisico", "en_contra", " · ".join(parts), figs)
        if opp.get("b2b") and not me.get("b2b"):
            return _sig("fisico", "a_favor", " · ".join(parts), figs)
        if me.get("days") is not None and opp.get("days") is not None:
            if me["days"] >= opp["days"] + 2:
                return _sig("fisico", "a_favor", " · ".join(parts), figs)
            if opp["days"] >= me["days"] + 2:
                return _sig("fisico", "en_contra", " · ".join(parts), figs)

    # clima adverso para totales al aire libre
    if cand.get("market") == "Total" and not (wx_figs.get("indoor") or wx.get("indoor")):
        wind = wx_figs.get("wind")
        precip = wx_figs.get("precip")
        adverse = False
        try:
            if wind is not None and float(wind) >= 25:
                adverse = True
        except (TypeError, ValueError):
            pass
        try:
            if precip is not None and float(precip) > 0:
                adverse = True
        except (TypeError, ValueError):
            if precip and str(precip).lower() not in ("0", "0.0", "none"):
                adverse = True
        if adverse:
            verd = "en_contra" if cand.get("side") == "over" else "a_favor"
            return _sig("fisico", verd, " · ".join(parts) or "clima adverso para el total", figs)

    if parts:
        return _sig("fisico", "neutral", " · ".join(parts), figs)
    return _sig("fisico", "sin_dato", "Descanso, viajes y clima: sin dato", figs)


def _publico(cand, out):
    """OJO (exp. 32, 24-dic): la regla no se sostuvo después de escribirla (49 picks: 59 % contra 51 % esperado) y en 1,920 lecturas de todos los
    partidos no hay diferencia. Sigue activa hasta que la simulación (vigilancia.CAMBIOS, «sin-bloqueo-publico») permita decidir.
    Público = % de apuestas (tickets) de este lado. En el récord (4-dic), los picks con ≤35% de las apuestas
    perdieron fuerte aun controlando por el momio (112 picks, 30% de acierto vs 44% esperado, −42u). Contrario a la
    creencia de «ir contra el público»; un estudio académico tampoco encontró rentable seguir el RLM. Se marca en contra."""
    r = _rlm(cand, out); f = r.get("figures") or {}
    t, m = f.get("tickets"), f.get("money")
    try:
        t = float(t) if t is not None else None; m = float(m) if m is not None else None
    except (TypeError, ValueError):
        t = m = None
    if t is None: return _sig("publico", "sin_dato", "% de apuestas: sin dato", dict(tickets=None, money=m))
    figs = dict(tickets=t, money=m)
    if t <= CONTRARIAN_MAX:
        return _sig("publico", "en_contra", f"Sólo {t:.0f}% de las apuestas de este lado: el lado menos apostado no se publica por precaución (regla en evaluación)", figs)
    return _sig("publico", "neutral", f"{t:.0f}% de las apuestas de este lado", figs)


INFO_ONLY = {"tendencias", "fisico"}


def panel(out, cand, pred=None):
    """Las 6 señales para un candidato, con cifras reales o «sin dato»."""
    pred = pred or out.get("pred")
    sigs = [
        _modelo(cand or {}, pred),
        _moves_for(out, cand or {}),
        _rlm(cand or {}, out),
        _trends(out, cand or {}, pred),
        _lesiones(out, cand or {}),
        _fisico(out, cand or {}),
        _publico(cand or {}, out),
    ]
    present = [s for s in sigs if s["verdict"] != "sin_dato"]
    # «forma reciente» (44.8% de acierto) y «descanso/físico» (47.4%) no predicen en el récord (autopsia 11-dic):
    # se siguen mostrando y midiendo, pero ya no cuentan ni a favor ni en contra del pick.
    votes = [s for s in present if s["key"] not in INFO_ONLY]
    agree = [s for s in votes if s["verdict"] == "a_favor"]
    against = [s for s in votes if s["verdict"] == "en_contra"]
    return dict(signals=sigs, n_present=len(present), n_agree=len(agree), n_against=len(against),
                n_required=MIN_PRESENT, min_agree=MIN_AGREE)


def policy_block(cand):
    """Candado de probabilidad: < MIN_PROB = Bloqueado; ≥ AUDIT_PROB = Auditoría especial (no se aprueba solo)."""
    from .config import MIN_PROB, AUDIT_PROB
    p = (cand or {}).get("p_final")
    if p is None: return None
    p = float(p); p = p / 100 if p > 1 else p
    if p < MIN_PROB: return f"Bloqueado: prob. NRNM {p*100:.1f}% < {MIN_PROB*100:.0f}% (se registra y califica para auditoría, no se recomienda)"
    if p >= AUDIT_PROB: return f"Auditoría especial: prob. NRNM {p*100:.1f}% ≥ {AUDIT_PROB*100:.0f}% (requiere revisión manual)"
    return None


from .config import EV_PICK as EV_PIN_MIN
UNDER_BONUS = 0.5       # Under: se exige 0.5 pp menos de valor
EV_SOCCER_MIN = 4.0     # fútbol con valor 11-12 en el récord (11-dic): sólo con ventaja amplia hasta que demuestre ganancia


def need_ev(cand, ctx=None):
    """EV (%) contra Pinnacle que se exige. Un solo lugar: lo usan el filtro, el estado del partido y la revisión de picks abiertos.
    Under: 0.5 pp menos (64 % de acierto en 125 picks, pero su CLV promedio es negativo: ajuste chico y vigilado). En fútbol, 4 % (2.5 % el Under)."""
    under = cand.get("market") == "Total" and cand.get("side") == "under"
    if _is_soccer(cand, ctx): return EV_SOCCER_MIN - 1.5 if under else EV_SOCCER_MIN
    return EV_PIN_MIN - UNDER_BONUS if under else EV_PIN_MIN


def _is_soccer(cand, ctx):
    fam = (ctx or {}).get("family") or (ctx or {}).get("fam") or cand.get("family") or cand.get("fam")
    return fam == "soccer" or cand.get("p_draw") is not None     # el valor tiene que existir contra Pinnacle sola, sin el empujón del modelo


def publish_reason(cand, analysis, conf, status, ctx=None):
    """None si se puede publicar; si no, motivo en español."""
    ev = cand.get("ev") if cand else None
    level = (conf or {}).get("level") if isinstance(conf, dict) else conf
    if not cand:
        return "sin candidato alineado con la predicción (pFinal)"
    if cand.get("blocked"):
        return cand["blocked"]
    if status == "REVISAR" or cand.get("status") == "REVISAR":
        return "REVISAR"
    pub = next((x for x in ((analysis or {}).get("signals") or []) if x.get("key") == "publico"), None)
    if pub and pub.get("verdict") == "en_contra":
        t = (pub.get("figures") or {}).get("tickets")
        return f"contra el público: sólo {t:.0f}% de las apuestas de este lado (freno preventivo, en evaluación)"
    ctx = ctx or {}
    if ctx.get("key_doubt"):
        names = ", ".join((ctx.get("key_doubt_names") or [])[:3])
        return f"jugador clave en duda{': ' + names if names else ''} (se espera a que se confirme)"
    if ctx.get("critical_missing"):
        return ctx["critical_missing"]
    if ev is None:
        return "EV: sin dato (no se publica sin valor esperado)"
    if ev <= 0:
        return f"EV no positivo ({ev_as_pct(ev):+.1f}%)"
    # contrato: mercado y línea exactos en Pinnacle, precio real, respaldado y vigente, cuota ≥ 1.60 y valor suficiente. Lo que falta, bloquea.
    r = CT.revisar(cand, need_ev(cand, ctx), ctx)
    if r:
        return r[2]
    if level not in CONF_OK:
        # este nivel mide si hay DATOS suficientes (muestra, línea, abridores, bajas clave); no predice aciertos (exp. 31), por eso sólo frena
        why = [x for x in ((conf or {}).get("reasons") or []) if not x.startswith("Aviso")] if isinstance(conf, dict) else []
        return "datos insuficientes" + (": " + "; ".join(why[:2]) if why else "")
    # las señales ya no se exigen «a favor» (casi nunca había 4 con dato): el valor sale del precio vs Pinnacle.
    # Sólo se frena si varias señales con dato van EN CONTRA.
    n_against = (analysis or {}).get("n_against") or 0
    if n_against > MAX_AGAINST:
        return f"{n_against} señales en contra (movimiento, dinero, lesiones o público)"
    return None


MARKET_SIGNALS = ("movimiento", "rlm")


def market_against(an):
    """¿La línea o el dinero (RLM) se movieron EN CONTRA de este lado? Autopsia 17-dic: esos picks van 72-86 (−31.9u) en todo
    el récord y 31-39 (−16.3u) desde el 11-dic; sin esa señal, 59-35 (+16.1u). Cuando el mercado se va en contra, se pasa."""
    for s in (an or {}).get("signals") or []:
        if s.get("key") in MARKET_SIGNALS and s.get("verdict") == "en_contra":
            return s.get("key")
    return None


LEAN_MIN_P = 0.5
LEAN_PROB_REASON = "una inclinación debe ser el lado que el mercado ve más probable (≥ 50% sin margen); con menos, en el récord: 38-58, −15.7u"


def lean_probable(c):
    """¿El mercado (Pinnacle sin margen; si no hay, la prob. final) ve este lado como el más probable (≥ 50%)?"""
    p = c.get("p_nv") if c.get("p_nv") is not None else c.get("p_final")
    return p is not None and p >= LEAN_MIN_P


def _against_reason(k):
    return ("la línea se movió en contra de este lado" if k == "movimiento" else "RLM / dinero profesional en contra de este lado") + \
           " (freno preventivo, en evaluación)"


def _fam(out):
    g = out.get("game") or {}
    if out.get("kind") == "tennis" or g.get("sport") == "tenis":
        return "tennis"
    if g.get("sport") == "futbol":
        return "soccer"
    return g.get("sport")


def _rank_key(c):
    ev = c.get("ev") if c.get("ev") is not None else -999
    return (ev, c.get("edge") or 0, c.get("p_final") or 0)


SAFE_MIN_P = 0.57          # prob. NRNM mínima de la sugerencia «segura»
SAFE_PRICE = (-200, -120)  # rango de momio: favorito claro pero no carísimo (−200 o peor perdió en el récord)


def stake_units(c):
    """Cuánto apostar (unidades, 1u = 1% de la banca): 1/4 de Kelly con la probabilidad de Pinnacle, redondeado a 0.5u, entre 0.5u y 2u.
    Inclinación (sin valor confirmado): 0.5u. Sugerencia segura: máximo 1u (precio caro, ganancia chica)."""
    from . import stake as STK
    tier = c.get("tier")
    if tier == "inclinacion": return 0.5
    # la ventaja real es contra Pinnacle (récord: el empujón del modelo no gana), así que Kelly usa su probabilidad sin vig.
    # Resultado: ~0.5u con 2-3% de valor y hasta 2u con 8% o más (esos van 12-3 en el récord).
    p = c.get("p_nv") if c.get("p_nv") is not None else c.get("p_final")
    price = c.get("price") if c.get("price") is not None else c.get("odds")
    k = STK.quarter_kelly(p, price, 100.0, unit_pct=1.0) if p is not None and price is not None else None
    u = 0.5 if not k or k["units"] <= 0 else max(0.5, min(2.0, round(k["units"] * 2) / 2))
    return min(u, 1.0) if tier == "seguro" else u


def safe_pick(cands, lean, pred, fam=None, against=None):
    """Sugerencia «segura» (acertar seguido): favorito con la prob. más alta, coherente con la predicción, distinto del pick."""
    best = None
    for c in cands or []:
        if c is lean or c.get("price") is None or c.get("p_final") is None: continue
        if lean and c.get("market") == lean.get("market") and c.get("side") == lean.get("side"): continue
        if c.get("blocked") or not consistent_with_pred(pred, c, fam): continue
        if not (SAFE_PRICE[0] <= c["price"] <= SAFE_PRICE[1]) or c["p_final"] < SAFE_MIN_P: continue
        if (c.get("ev") or -99) < -3: continue          # que no regale demasiado contra el precio justo
        if against is not None and against(c): continue  # segura con el mercado en contra: 12-7 pero +0.1u (no paga el riesgo)
        if best is None or c["p_final"] > best["p_final"]: best = c
    if best is not None: best["tier"] = "seguro"
    return best


def apply(out):
    """1 pick por juego (CON VALOR si pasa todos los filtros; si no, INCLINACIÓN) + a lo sumo 1 sugerencia segura."""
    picks = out.get("picks")
    pred = out.get("pred")
    if not picks:
        return out
    picks.pop("policy_block", None)
    fam = _fam(out)
    cands = list(picks.get("candidates") or [])
    # la confianza que se muestra se «recorta» a «no aplica» en PASS/EV≤0; al re-evaluar (refresh) hay que usar la ORIGINAL,
    # si no el pick se bloquea a sí mismo para siempre («confianza no aplica»)
    if "confidence_raw" not in picks: picks["confidence_raw"] = dict(picks.get("confidence") or {})
    conf = picks.get("confidence_raw") or {}
    raw_status = picks.get("status")
    mains, sugg = [], []
    for c in cands:
        ok_score = consistent_with_pred(pred, c, fam)
        c["consistent"] = ok_score
        if not ok_score:
            continue
        if c.get("market") in ("ML", "Spread") and _main_side_ok(pred, c):
            mains.append(c)
        elif c.get("market") in ("Total", "BTTS", "OU") and ok_score:
            mains.append(c)
        elif c.get("status") in ("PICK", "LEAN"):
            sugg.append(c)
    mains.sort(key=_rank_key, reverse=True)
    # un principal por juego: ML/spread alineados al ganador tienen prioridad; si no hay, un total/BTTS coherente
    side_mains = [c for c in mains if c.get("market") in ("ML", "Spread")]
    tot_mains = [c for c in mains if c.get("market") in ("Total", "BTTS", "OU")]
    fallback = side_mains[0] if side_mains else (tot_mains[0] if tot_mains else None)
    reason = None
    published = False
    status = raw_status or "PASS"
    analysis = None
    cand = None
    # 1) el primer candidato coherente (por EV) que pasa TODOS los filtros es el pick CON VALOR
    first_reason = None
    sport = (out.get("game") or {}).get("sport")
    def porque(c, an):
        """Primer filtro que no pasa ESTE candidato (None = pasa todos)."""
        return (publish_reason(c, an, conf, raw_status or c.get("status"), picks.get("ctx")) or _learn_reason(c, an, conf, pred) or policy_block(c)
                or (_against_reason(market_against(an)) if market_against(an) else None))
    for c in mains[:4]:
        if c.get("price") is None: continue
        c["_sport"] = sport
        an = panel(out, c, pred); why = porque(c, an)
        if why is None:
            cand, analysis, published = c, an, True
            status = c.get("status") if c.get("status") in ("PICK", "LEAN") else "PICK"
            break
        if first_reason is None and c is fallback: first_reason, analysis = why, an
    # 2) si ninguno pasa: igual hay 1 pick por juego, como INCLINACIÓN (sin valor; se registra y califica aparte)
    if cand is None:
        cand = fallback
        if cand is None:
            alt = [c for c in cands if c.get("price") is not None and consistent_with_pred(pred, c, fam)]
            cand = max(alt, key=lambda c: c.get("p_final") or 0) if alt else None
        reason = first_reason or ("sin candidato con precio coherente con la Predicción NRNM" if cand is None else
                                  "no pasa los filtros de valor: se muestra como inclinación")
        # inclinación: nunca del lado contra el que se movió el mercado (inclinaciones así: 19-29, −13.5u desde el 11-dic);
        # se prueba el siguiente candidato coherente y, si todos van contra el mercado, ese juego no tiene inclinación.
        if cand is not None:
            an_c = panel(out, cand, pred)
            k = market_against(an_c)
            if k:
                alt = next((c for c in mains if c is not cand and c.get("price") is not None
                            and not market_against(panel(out, c, pred))), None)
                reason = reason + " · " + _against_reason(k)
                if alt is not None: cand, analysis = alt, None
                else: cand, analysis = None, an_c
        # inclinación = el lado MÁS PROBABLE, también para el mercado. Autopsia 20-dic: inclinaciones con Pinnacle (sin margen)
        # < 50% van 38-58 (−15.7u), casi todo fútbol (p. ej. Under 2.5 a +140 con 44%); con ≥ 50%, 104-78. Si el elegido no lo es,
        # se busca otro candidato que sí; si no hay, ese juego no tiene inclinación.
        if cand is not None and not lean_probable(cand):
            alt = next((c for c in sorted(mains, key=lambda c: -(c.get("p_nv") or c.get("p_final") or 0))
                        if c is not cand and c.get("price") is not None and lean_probable(c)
                        and consistent_with_pred(pred, c, fam) and not market_against(panel(out, c, pred))), None)
            reason = reason + " · " + LEAN_PROB_REASON
            if alt is not None: cand, analysis = alt, None
            else: cand = None
        status = "REVISAR" if raw_status == "REVISAR" else "PASS"
    if analysis is None:
        analysis = panel(out, cand or (cands[0] if cands else {}), pred) if (cand or cands) else dict(
            signals=[_sig(k, "sin_dato", "sin dato") for k, _ in SIGNALS], n_present=0, n_agree=0, n_against=0,
            n_required=MIN_PRESENT, min_agree=MIN_AGREE)
    lean = cand
    if lean is not None:
        lean["tier"] = "valor" if published else "inclinacion"
    # 3) a lo sumo UNA sugerencia: el favorito más seguro coherente con la predicción (balance: acertar seguido)
    safe = safe_pick(cands, lean, pred, fam, against=lambda c: market_against(panel(out, c, pred)))
    sugg = [safe] if safe else []
    for c in [lean] + sugg:
        if c is not None: c["units"] = stake_units(c)
    picks["tier"] = (lean or {}).get("tier")
    picks["lean"] = lean
    picks["status"] = status
    picks["published"] = published
    picks["quality_ok"] = published
    picks["discard_reason"] = None if published else reason
    picks["contrato"] = None if published else _estado(mains, lean, picks.get("ctx"), out, pred, reason, porque)
    picks["analysis"] = analysis
    picks["suggestions"] = sugg
    # «por qué» en español sencillo, con cifras reales (pick y sugerencia)
    try:
        from . import explain as EX
        if lean is not None:
            lean["why_short"] = EX.explain(lean, analysis, picks.get("ctx"), lean.get("tier"), None if published else reason)
        for c in sugg:
            c["why_short"] = EX.explain(c, panel(out, c, pred), picks.get("ctx"), "seguro")
    except Exception:
        pass
    # 1 principal: no dejar candidatos PICK del lado contrario como si fueran accionables
    _stamp_why(picks, pred, analysis, conf)
    if lean is not None and lean.get("why_short"):
        picks["why"]["lines"] = lean["why_short"]
    ev_disp = (lean or {}).get("ev") if isinstance(lean, dict) else None
    from .consistency import clamp_display_confidence
    picks["confidence"] = clamp_display_confidence(conf, status, ev_disp)
    out["picks"] = picks
    out["analysis"] = analysis
    return out


def _estado(mains, lean, ctx, out, pred, reason, porque=lambda c, an: None):
    """Por qué no hay recomendación. Estado, etiqueta y motivo son SIEMPRE de la misma apuesta (nunca el motivo del ganador pegado al total).
    ESPERAR: a una apuesta con valor sólo le falta algo que se puede resolver antes del inicio, o la principal todavía no tiene con qué
    compararse. Si la principal ya se comparó y no conviene, es PASS aunque a un mercado secundario le falte Pinnacle."""
    ver = []
    for c in ([lean] if lean else []) + [m for m in mains if m is not lean]:
        r = CT.revisar(c, need_ev(c, ctx), ctx); an = panel(out, c, pred)
        if r is None: r = (CT.PASS, "filtros", porque(c, an) or reason)
        elif r[0] == CT.ESPERAR:       # esperar no arregla un mercado bloqueado por el récord ni uno que ya se movió en contra
            firme = c.get("blocked") or policy_block(c) or (_against_reason(market_against(an)) if market_against(an) else None)
            if firme: r = (CT.PASS, "filtros", firme if isinstance(firme, str) else reason)
        ver.append((c, r))
    if not ver: return dict(estado=CT.PASS, codigo="filtros", motivo=reason)
    c, r = next(((c, r) for c, r in ver if r[0] == CT.ESPERAR and r[1] not in ("sin_pinnacle", "sin_cuota")), ver[0])
    d = dict(estado=r[0], codigo=r[1], motivo=r[2], label=c.get("label"))
    if r[1] in ("precio_cerca", "precio_solo") and c.get("p_nv"):
        from .reporte import min_price
        d["min_price"], d["min_dec"] = min_price(c["p_nv"], need_ev(c, ctx))
        if d["min_dec"] and d["min_dec"] < CT.DEC_MIN: d["min_price"], d["min_dec"] = -166, CT.DEC_MIN
    return d


def refresh(out):
    """Reevalúa señales después de enrich.detail (alineaciones, clima, descanso)."""
    if out and out.get("picks"):
        apply(out)
    return out


def _item_rank(it):
    l = it.get("lean") or {}
    ev = l.get("ev") if l.get("ev") is not None else -999
    cw = {"Alta": 2, "Media": 1, "Baja": 0}
    conf = ((it.get("confidence") or {}).get("level")) or l.get("conf_level")
    return (ev, cw.get(conf, 0), l.get("edge") or 0)


def cap_daily(items, limit=DAILY_CAP):
    """Deja como publicados como máximo `limit` picks principales, ranqueados por EV+confianza."""
    items = list(items or [])
    pub = [it for it in items if it.get("published")]
    pub.sort(key=_item_rank, reverse=True)
    keep = {id(it) for it in pub[:limit]}
    for it in pub[limit:]:
        it["published"] = False
        it["capped"] = True
        it["discard_reason"] = f"fuera del tope de {limit} picks principales del día (EV + confianza)"
        if it.get("status") == "PICK":
            it["status"] = "PASS"
        p = it.get("picks")
        if isinstance(p, dict):
            p["published"] = False
            p["discard_reason"] = it["discard_reason"]
    # reordenar: publicados primero
    items.sort(key=lambda r: (0 if r.get("published") else 1, -_item_rank(r)[0], -_item_rank(r)[1]))
    return items


# -------------- backtest (histórico, sin inventar señales que no existan) --------------
def reconstruct_signals(pick, series=None, pred=None):
    """Señales reconstruibles desde el historial (pFinal, movimiento, RLM). El resto queda sin dato."""
    cand = dict(market={"ml": "ML", "spread": "Spread", "total": "Total", "btts": "BTTS"}.get(pick.get("market"), pick.get("market")),
                side=pick.get("selection") or pick.get("side"),
                line=pick.get("line"), p_final=pick.get("p_final"), p_nv=pick.get("p_nv"),
                p_model=pick.get("p_model"), ev=pick.get("ev"), edge=pick.get("edge"),
                signals={})
    # splits → tickets/money
    if series:
        mk = {"ML": "ml", "Spread": "spread", "Total": "total"}.get(cand["market"] or "")
        side = cand["side"]
        pts = ((series.get("splits") or {}).get(mk) or {}).get(side) or []
        if pts:
            last = pts[-1]
            tickets = last[1] if len(last) > 1 else None
            money = last[2] if len(last) > 2 else None
            cand["signals"] = dict(tickets=tickets, money=money)
        # movement: first vs last odds
        books = ((series.get("lines") or {}).get(mk) or {})
        snaps = []
        for book, sides in books.items():
            for p in (sides or {}).get(side) or []:
                if p and p[2] is not None:
                    snaps.append(dict(t=int(p[0] * 1000), odds=int(p[2]), line=p[1], book=book))
        if len(snaps) >= 2:
            snaps.sort(key=lambda s: s["t"])
            try:
                dpp = CORE.move_pp(snaps[0]["odds"], snaps[-1]["odds"])
            except Exception:
                dpp = None
            mv = {}
            if cand["market"] == "ML":
                mv["ml"] = {side: dict(open=snaps[0]["odds"], cur=snaps[-1]["odds"], d_nv_pp=dpp)}
            out_mv = dict(market=dict(movement=mv, history=series, splits=series.get("splits")))
        else:
            out_mv = dict(market=dict(history=series, splits=(series or {}).get("splits")))
    else:
        out_mv = dict(market={})
    # consistencia con predicción guardada
    if pred and not consistent_with_pred(pred, cand):
        # modelo en contra si pFinal del pick no es el ganador
        pass
    dummy = dict(game={}, teams={}, **out_mv)
    analysis = panel(dummy, cand, pred)
    return cand, analysis


def would_publish(pick, analysis, pred=None, min_present=MIN_PRESENT, min_agree=MIN_AGREE):
    cand = dict(ev=pick.get("ev"), status="PICK", p_final=pick.get("p_final"),
                market={"ml": "ML", "spread": "Spread", "total": "Total"}.get(pick.get("market"), pick.get("market")),
                side=pick.get("selection") or pick.get("side"), line=pick.get("line"))
    if pred and cand.get("market") in ("ML", "Spread") and not _main_side_ok(pred, cand):
        return False, "contradice la predicción (pFinal/ganador)"
    if pred and cand.get("market") in ("Total", "BTTS") and not consistent_with_pred(pred, cand):
        return False, "no es coherente con el marcador predicho"
    conf = dict(level=pick.get("conf_level"))
    # reuse publish_reason but with custom thresholds via a shallow copy of analysis check
    ev = cand.get("ev")
    level = conf.get("level")
    if ev is None:
        return False, "EV: sin dato"
    if ev <= 0:
        return False, "EV no positivo"
    if level not in CONF_OK:
        return False, f"confianza {level or 'sin dato'}"
    n_pres = (analysis or {}).get("n_present") or 0
    n_ag = (analysis or {}).get("n_agree") or 0
    if n_pres < min_present:
        return False, f"solo {n_pres} señales con dato"
    if n_ag < min_agree:
        return False, f"{n_ag}/{n_pres} a favor"
    return True, None


def same_pick(pred, cand, fam=None):
    """True sólo si mercado, lado y línea del candidato coinciden con la predicción mostrada."""
    if not pred or not cand:
        return False
    return consistent_with_pred(pred, cand, fam)


def _learn_reason(cand, analysis, conf, pred):
    """Bloqueo / umbral extra del récord. Falla cerrada (no bloquea) si el módulo no puede correr."""
    try:
        from . import learn
        # el deporte SÍ importa: los bloqueos del récord sólo aplican a segmentos con deporte (antes iba None y nunca bloqueaban)
        row = dict(sport=cand.get("_sport"), market=cand.get("market"), selection=cand.get("side"),
                   line=cand.get("line"), odds=cand.get("price") if cand.get("price") is not None else cand.get("odds"),
                   p_final=cand.get("p_final"), p_nv=cand.get("p_nv"), ev=cand.get("ev"),
                   conf_level=(conf or {}).get("level") if isinstance(conf, dict) else conf,
                   edge=cand.get("edge"))
        fb = learn.feedback(row)
        if fb.get("action") == "block":
            return fb.get("reason") or "segmento del récord significativamente negativo"
        if fb.get("action") == "stricter":
            ev = ev_as_pct(cand.get("ev")) if cand.get("ev") is not None else None
            level = (conf or {}).get("level") if isinstance(conf, dict) else conf
            if level != "Alta":
                return (fb.get("reason") or "récord flojo") + " (se exigen datos completos)"
            if ev is None or ev < 5:
                return (fb.get("reason") or "récord flojo") + " (se exige EV ≥ 5%)"
        # se adjunta el similar en _stamp_why
        cand["_learn"] = fb
        return None
    except Exception:
        return None


def _stamp_why(picks, pred, analysis, conf):
    lean = picks.get("lean")
    fb = (lean or {}).get("_learn") if isinstance(lean, dict) else None
    try:
        from . import learn
        snap = learn.snapshot_signals(analysis, lean, conf)
    except Exception:
        snap = None
    why = dict(
        published=bool(picks.get("published")),
        reason=None if picks.get("published") else picks.get("discard_reason"),
        similar=(fb or {}).get("similar") if fb else None,
        signals=snap,
    )
    if picks.get("published") and lean and pred:
        mk = lean.get("market")
        side, line = lean.get("side"), lean.get("line")
        why["aligned"] = dict(market=mk, side=side, line=line,
                              pred_side=_pred_side(pred, mk), pred_line=_pred_line(pred, mk))
    picks["why"] = why
    if snap is not None:
        picks["signals_json"] = snap
    return picks


def _pred_side(pred, mk):
    if mk == "ML":
        return ((pred or {}).get("winner") or {}).get("side")
    if mk in ("Total", "OU"):
        return ((pred or {}).get("total") or {}).get("side")
    if mk == "Spread":
        return ((pred or {}).get("spread") or {}).get("side")
    if mk == "BTTS":
        return ((pred or {}).get("btts") or {}).get("side")
    return None


def _pred_line(pred, mk):
    if mk in ("Total", "OU"):
        return ((pred or {}).get("total") or {}).get("line")
    if mk == "Spread":
        return ((pred or {}).get("spread") or {}).get("line")
    return None


def align_pred(out, mdl, odds, fam, corners=None, game=None):
    """Reconstruye la predicción SOLO con el pick publicado (mismo pFinal, mismo mercado/línea).
    Si tras reconstruir sigue contradiciendo, no se publica."""
    if not out:
        return out
    from . import prediction as PRED
    game = game or out.get("game")
    p_view = out.get("p_view") or pfinal_view((out.get("picks") or {}).get("candidates"), mdl, odds, fam)
    out["p_view"] = p_view
    pk = out.get("picks") or {}
    if pk.get("published") and pk.get("lean"):
        pub = dict(published=True, lean=pk["lean"], status=pk.get("status") or "PICK",
                   candidates=[pk["lean"]], suggestions=pk.get("suggestions") or [])
    else:
        pub = dict(published=False, lean=None, status="PASS", candidates=[], suggestions=[])
    if mdl and game:
        rebuilt = PRED.build(game, mdl, odds, fam, corners, picks=pub, p_view=p_view)
        if rebuilt:
            out["pred"] = rebuilt
    pred = out.get("pred")
    if pk.get("published") and pk.get("lean") and not same_pick(pred, pk["lean"], fam):
        pk["published"] = False
        pk["quality_ok"] = False
        pk["discard_reason"] = "la predicción y el pick no coinciden en mercado, lado o línea; no se publica"
        pk["status"] = "PASS"
        # no se deja un lean publicable contrario a la predicción
        out["picks"] = pk
        # reconstruir la predicción sin pick (sólo pFinal) para no mostrar una línea del pick descartado
        if mdl and game:
            rebuilt = PRED.build(game, mdl, odds, fam, corners, picks=dict(published=False, lean=None), p_view=p_view)
            if rebuilt:
                out["pred"] = rebuilt
        _stamp_why(pk, out.get("pred"), pk.get("analysis") or out.get("analysis"), pk.get("confidence") or {})
    elif pk.get("published") and pk.get("lean"):
        _stamp_why(pk, pred, pk.get("analysis") or out.get("analysis"), pk.get("confidence") or {})
        # adjuntar similar del récord si no vino en apply (p.ej. lean sin _learn aún)
        if not (pk.get("why") or {}).get("similar"):
            try:
                from . import learn
                row = dict(sport=(game or {}).get("sport"), market=pk["lean"].get("market"),
                           selection=pk["lean"].get("side"), line=pk["lean"].get("line"),
                           odds=pk["lean"].get("price"), p_final=pk["lean"].get("p_final"),
                           p_nv=pk["lean"].get("p_nv"), ev=pk["lean"].get("ev"),
                           conf_level=(pk.get("confidence") or {}).get("level"),
                           edge=pk["lean"].get("edge"))
                pk["why"]["similar"] = learn.feedback(row).get("similar")
            except Exception:
                pass
    return out


def finalize(out, mdl, odds, fam, corners=None, game=None):
    """Filtro de calidad + predicción reconstruida con el mismo pFinal y el pick publicado."""
    game = game or (out or {}).get("game")
    p_view = (out or {}).get("p_view") or pfinal_view(((out or {}).get("picks") or {}).get("candidates"), mdl, odds, fam)
    if out is not None:
        out["p_view"] = p_view
        if not out.get("pred") and mdl and game:
            from . import prediction as PRED
            out["pred"] = PRED.build(game, mdl, odds, fam, corners, picks=None, p_view=p_view)
    apply(out)
    return align_pred(out, mdl, odds, fam, corners, game)
