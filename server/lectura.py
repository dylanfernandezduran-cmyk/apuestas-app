"""Lectura del mercado por partido: cruza el MOVIMIENTO de Pinnacle (la casa que mejor refleja el dinero fuerte) con los % de
boletos y de dinero de Action Network, y dice hacia dónde va el dinero que mueve la línea. Sólo con datos reales; sin dato, no hay lectura.

Reglas (las mismas señales que el récord ya midió):
- Movimiento de Pinnacle ≥ 2 pp de probabilidad sin margen (ganador) o ≥ 0.5 punto (hándicap/total) = la línea se movió.
- Dinero − boletos ≥ 10 pp en un lado = el dinero grande va más que el público en ese lado.
- RLM (movimiento contra el público): la mayoría de boletos en un lado y la línea se mueve hacia el otro.
- En el récord, apostar CONTRA el movimiento/RLM fue 72-86 (−32u): por eso el Reporte lo bloquea; aquí se explica.
"""
from __future__ import annotations

MOVE_PP = 2.0
MOVE_PTS = 0.5
GAP = 10


def _dec(a):
    if a is None: return None
    a = float(a)
    return 1 + a / 100 if a >= 100 else 1 + 100 / -a if a <= -100 else None


def _nv_series(book_sides, s1="home", s2="away", s3=None):
    """Probabilidad sin margen de `s1` en cada cambio, usando el último precio conocido de cada lado."""
    ev = []
    for side, pts in book_sides.items():
        for ts, line, price in pts: ev.append((ts, side, price))
    ev.sort()
    last, out = {}, []
    for ts, side, price in ev:
        last[side] = _dec(price)
        sides = [s1, s2] + ([s3] if s3 else [])
        if all(last.get(s) for s in sides):
            imp = {s: 1 / last[s] for s in sides}; t = sum(imp.values())
            v = round(imp[s1] / t, 4)
            if not out or out[-1][1] != v: out.append([ts, v])
    return out


def _line_series(pts):
    out = []
    for ts, line, price in pts:
        if line is None: continue
        if not out or out[-1][1] != line: out.append([ts, line])
    return out


def read(out):
    g = out.get("game") or {}
    mk = out.get("market") or {}
    hist = mk.get("history") or {}
    lines, spl = hist.get("lines") or {}, hist.get("splits") or {}
    soccer = g.get("sport") == "futbol"
    hn = (g.get("home") or {}).get("short") or (g.get("home") or {}).get("name") or "Local"
    an = (g.get("away") or {}).get("short") or (g.get("away") or {}).get("name") or "Visitante"
    res = []
    for m in ("ml", "spread", "total"):
        pin = (lines.get(m) or {}).get("pin") or {}
        if m == "ml":
            ser = _nv_series(pin, "home", "away", "draw" if soccer and pin.get("draw") else None)
            unit, thr = "prob", MOVE_PP / 100
            s1, s2, n1, n2 = "home", "away", hn, an
        elif m == "spread":
            ser = _line_series(pin.get("home") or [])
            unit, thr = "pts", MOVE_PTS
            s1, s2, n1, n2 = "home", "away", hn, an
        else:
            ser = _line_series(pin.get("over") or [])
            unit, thr = "pts", MOVE_PTS
            s1, s2, n1, n2 = "over", "under", "Over", "Under"
        sp = spl.get(m) or {}
        tk = {s: (sp.get(s) or [[None, None, None]])[-1][1] for s in (s1, s2)}
        mo = {s: (sp.get(s) or [[None, None, None]])[-1][2] for s in (s1, s2)}
        if len(ser) < 1 and tk[s1] is None: continue
        open_v, now_v = (ser[0][1], ser[-1][1]) if ser else (None, None)
        move = None if open_v is None else round(now_v - open_v, 4)
        # hacia qué lado se movió el dinero de Pinnacle
        to = None
        if move is not None and abs(move) >= thr:
            if m == "ml": to = s1 if move > 0 else s2                          # sube la prob. del local -> dinero al local
            elif m == "spread": to = s1 if move < 0 else s2                     # local de −3 a −4.5 -> dinero al local
            else: to = s1 if move > 0 else s2                                   # total sube -> dinero al over
        pub = None
        if tk[s1] is not None and tk[s2] is not None:
            pub = s1 if tk[s1] > tk[s2] else s2 if tk[s2] > tk[s1] else None
        big = None
        for s in (s1, s2):
            if tk[s] is not None and mo[s] is not None and mo[s] - tk[s] >= GAP: big = s
        rlm = bool(to and pub and to != pub and (tk[pub] or 0) >= 55)
        nm = {s1: n1, s2: n2}
        txt = []
        if to:
            mv_txt = (f"de {round(100 * open_v)}% a {round(100 * now_v)}% para {n1}" if m == "ml" else
                      f"de {open_v:+g} a {now_v:+g} ({n1})" if m == "spread" else f"de {open_v:g} a {now_v:g}")
            txt.append(f"Pinnacle se movió {mv_txt}: el dinero que mueve la línea fue a {nm[to]}.")
        elif ser:
            txt.append("Pinnacle casi no se ha movido desde que abrió.")
        if pub:
            txt.append(f"El público ({tk[pub]}% de los boletos) está con {nm[pub]}" +
                       (f"; el dinero, {mo[pub]}%." if mo[pub] is not None else "."))
        if big:
            txt.append(f"En {nm[big]} el dinero ({mo[big]}%) supera a los boletos ({tk[big]}%): apuestas más grandes de ese lado.")
        if rlm:
            txt.append(f"Movimiento contra el público: la mayoría apuesta a {nm[pub]} y aun así la línea fue hacia {nm[to]}.")
        side = to if (to and (rlm or big == to or not big)) else (big if not to else None)
        if to and big and big != to: txt.append("El dinero grande y el movimiento no coinciden: señal mixta.")
        verdict = (f"Lectura: el mercado fuerte está con {nm[side]}." if side else "Lectura: sin dirección clara del mercado.")
        res.append(dict(market=m, unit=unit, series=ser[-60:], open=open_v, now=now_v, move=move, to=to, public=pub,
                        tickets=tk, money=mo, big=big, rlm=rlm, side=side, names=nm, text=txt, verdict=verdict,
                        splits_src=mk.get("splits_src")))
    return res or None
