"""Alertas al teléfono vía ntfy (app gratis, sin cuenta): en cuanto se registra un pick CON VALOR o un prop con valor, se manda un aviso
para apostar antes de que el precio se mueva. Tema configurable con NTFY_TOPIC (vacío = desactivado). Cada pick se avisa una sola vez."""
import os, time
import httpx
from . import history
from .odds import fmt_am

NTFY = os.environ.get("NTFY_URL", "https://ntfy.sh")
SITE = os.environ.get("NRNM_SITE", "https://dylanfernandezduran-cmyk.github.io/apuestas-app/")


def _ensure(c):
    c.execute("CREATE TABLE IF NOT EXISTS alerts_sent(kind TEXT, ref INTEGER, ts INTEGER, PRIMARY KEY(kind, ref))")


def pending(now=None, window_h=2):
    """Picks de valor y props registrados en las últimas `window_h` horas, aún sin avisar y con el juego por empezar."""
    now = int(now or time.time())
    out = []
    with history._lock:
        c = history._open()
        if c is None: return out
        _ensure(c)
        from . import revision as RV
        RV._c()
        try:
            prow = c.execute("""SELECT id, sport, home, away, label, odds, line, book, ev, stake, start_ts FROM picks
                              WHERE tier='valor' AND type='main' AND status='PENDIENTE' AND created_at>=? AND start_ts>?
                              AND id NOT IN (SELECT ref FROM alerts_sent WHERE kind='pick') AND """ + RV.SIN_INVALIDOS, (now - window_h * 3600, now)).fetchall()
        except Exception:
            prow = []
        for r in prow:
            pid, sport, home, away, label, odds, line, book, ev, stake, st = r
            out.append(dict(kind="pick", ref=pid, title=f"Pick con valor · {away} @ {home}",
                            body=f"{label} {fmt_am(odds) if odds is not None else ''} en {book or 'la mejor casa'} · valor {ev or 0:+.1f}% · apuesta {stake or 1:g}u",
                            start=st))
        try:
            rows = c.execute("""SELECT id, player, label, side, line, price, book, ev, units, start_ts FROM prop_picks
                                WHERE status='PENDIENTE' AND created_at>=? AND start_ts>?
                                AND id NOT IN (SELECT ref FROM alerts_sent WHERE kind='prop')""", (now - window_h * 3600, now)).fetchall()
        except Exception:
            rows = []
        for pid, player, label, side, line, price, book, ev, units, st in rows:
            out.append(dict(kind="prop", ref=pid, title=f"Prop con valor · {player}",
                            body=f"{'Más' if side == 'over' else 'Menos'} de {line:g} {label.lower()} {fmt_am(price)} en {book} · valor {ev:+.1f}% · {units:g}u",
                            start=st))
        for kind, sql, fmt in (
            ("extra", """SELECT id, label, price, book, ev, units, home, away, start_ts FROM extra_picks WHERE status='PENDIENTE' AND created_at>=? AND start_ts>?
                         AND id NOT IN (SELECT ref FROM alerts_sent WHERE kind='extra')""",
             lambda r: (f"Otro mercado con valor · {r[7]} @ {r[6]}", f"{r[1]} {fmt_am(r[2])} en {r[3]} · valor {r[4]:+.1f}% · {r[5]:g}u", r[8])),
            ("parlay", """SELECT id, kind, dec, p, ev, legs, first_ts, 0, 0 FROM parlays WHERE status='PENDIENTE' AND created_at>=? AND first_ts>?
                          AND id NOT IN (SELECT ref FROM alerts_sent WHERE kind='parlay')""",
             lambda r: (f"Parlay del día ({'con valor' if r[1] == 'valor' else 'seguro'})",
                        " + ".join(l["label"] for l in __import__("json").loads(r[5])) + f" · momio {r[2]:.2f} · prob {r[3] * 100:.0f}%", r[6]))):
            try:
                rs = c.execute(sql, (now - window_h * 3600, now)).fetchall()
            except Exception:
                rs = []
            for r in rs:
                t, b, st = fmt(r)
                out.append(dict(kind=kind, ref=r[0], title=t, body=b, start=st))
    return out


def mark(items, now=None):
    now = int(now or time.time())
    with history._lock:
        c = history._open()
        if c is None: return
        _ensure(c)
        for it in items:
            c.execute("INSERT OR IGNORE INTO alerts_sent(kind, ref, ts) VALUES(?,?,?)", (it["kind"], it["ref"], now))
        c.commit()


def send(topic=None):
    """Manda las alertas pendientes. Devuelve cuántas salieron."""
    topic = (topic if topic is not None else os.environ.get("NTFY_TOPIC", "")).strip()
    items = pending()
    if not topic or not items:
        if items and not topic: mark(items)      # sin tema configurado: no se acumulan para después
        return 0
    sent = []
    for it in items[:12]:
        try:
            r = httpx.post(f"{NTFY}/{topic}", content=it["body"].encode("utf-8"), timeout=10,
                           headers={"Title": it["title"].encode("utf-8"), "Tags": "moneybag", "Click": SITE, "Priority": "high"})
            if r.status_code < 300: sent.append(it)
        except Exception:
            pass
    mark(sent)
    return len(sent)
