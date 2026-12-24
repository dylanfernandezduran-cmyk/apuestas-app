"""Registro de picks (pick principal y sugerencias) en SQLite + récord (G-P-E, %, unidades a 1u plano con la cuota registrada).

Reglas:
  · Sólo se registra un pick cuando se genera ANTES de que empiece el juego (estado 'pre' y hora de inicio futura).
  · Unicidad por juego + mercado + selección. Se guarda la línea/cuota de APERTURA (open_line/open_odds) y, mientras el juego no empiece,
    cada análisis re-evalúa el pick a la línea ACTUAL (pt90u): línea/cuota/probabilidades se actualizan (historial en `moves`, state=ACTUALIZADO);
    si el modelo ahora prefiere el lado contrario -> el pick viejo queda ANULADO con state=INVERTIDO y se registra el nuevo lado;
    si el mercado ya no tiene valor/lado del modelo -> ANULADO con state=CANCELADO (se reactiva si vuelve antes del inicio).
  · Al empezar el juego ya no se toca (línea de CIERRE bloqueada) y se califica contra esa línea.
  · Un juego tiene a lo sumo un pick 'main' (el primero registrado); un lean posterior distinto se guarda como 'suggestion'.
  · La calificación (ver grading.py) sólo escribe columnas de resultado; jamás toca línea/cuota/probabilidades.
  · Las filas con source != 'live' serían de relleno retroactivo (no se genera ninguna: no hay cuotas pre-juego de juegos pasados)."""
import time
from . import history
from .odds import am_to_dec, am_to_prob
from .config import FREEZE
INCL_WINDOW_H = 3      # inclinaciones y sugerencia segura: se registran en las últimas 3 h antes del juego

MKT = {"ML": "ml", "Spread": "spread", "Total": "total", "BTTS": "btts"}
DONE = ("GANADO", "PERDIDO", "PUSH", "MEDIO_GANADO", "MEDIO_PERDIDO")
STATUSES = DONE + ("ANULADO", "PENDIENTE")
_ready = False

COLS = ("sport,league,eid,start_ts,home,away,home_id,away_id,market,selection,line,label,odds,book,p_model,p_final,p_nv,edge,basis,type,created_at,source")

def _c():
    """Conexión compartida con history (misma base SQLite). Llamar con history._lock tomado."""
    global _ready
    c = history._open()
    if c is None: return None
    if not _ready or not _table_ok(c):
        c.execute("""CREATE TABLE IF NOT EXISTS picks(
            id INTEGER PRIMARY KEY AUTOINCREMENT, sport TEXT, league TEXT, eid TEXT, start_ts INTEGER, home TEXT, away TEXT, home_id TEXT, away_id TEXT,
            market TEXT, selection TEXT, line REAL, label TEXT, odds INTEGER, book TEXT, p_model REAL, p_final REAL, p_nv REAL, edge REAL, basis TEXT,
            type TEXT, created_at INTEGER, source TEXT DEFAULT 'live',
            status TEXT DEFAULT 'PENDIENTE', units REAL, graded_at INTEGER, score_text TEXT, final_home REAL, final_away REAL, note TEXT,
            UNIQUE(league, eid, market, selection))""")
        for col, typ in (("open_line", "REAL"), ("open_odds", "INTEGER"), ("state", "TEXT"), ("moves", "TEXT"), ("updated_at", "INTEGER"),
                         ("conf_level", "TEXT"), ("ev", "REAL"), ("signals_json", "TEXT"), ("why_json", "TEXT"),
                         ("close_line", "REAL"), ("close_odds", "INTEGER"), ("clv", "REAL"), ("tier", "TEXT"), ("stake", "REAL"),
                         ("clv_status", "TEXT"), ("clv_checked_at", "INTEGER")):
            try: c.execute(f"ALTER TABLE picks ADD COLUMN {col} {typ}")
            except Exception: pass
        c.execute("UPDATE picks SET open_line=line, open_odds=odds WHERE open_line IS NULL AND open_odds IS NULL")
        # CLV v2: el de ML de fútbol se había calculado sin el empate (inflado); se recalcula una vez
        try:
            c.execute("ALTER TABLE picks ADD COLUMN clv_v INTEGER")
            c.execute("UPDATE picks SET clv=NULL WHERE sport='futbol' AND market='ml'")
        except Exception: pass
        # CLV sin dato: antes se guardaba -999 como marca («ya se buscó y no hay cierre»). Ahora el valor es NULL y la razón
        # va en clv_status; así ningún promedio puede mezclar la marca con datos reales (auditoría 22-dic: 345 filas).
        c.execute("UPDATE picks SET clv=NULL, clv_status=COALESCE(clv_status,'sin_cierre') WHERE clv < -900")
        c.execute("UPDATE picks SET clv_status='ok' WHERE clv IS NOT NULL AND clv_status IS NULL")
        # auditoría ROI: unidades sólo con cuota registrada (ver profit)
        c.execute("UPDATE picks SET units=NULL WHERE odds IS NULL AND units IS NOT NULL")
        # bitácora inmutable de versiones de cada pick (alta, cambio de línea/cuota/lado, calificación). Sólo se inserta, nunca se edita.
        c.execute("""CREATE TABLE IF NOT EXISTS pick_versions(id INTEGER PRIMARY KEY AUTOINCREMENT, pick_id INTEGER, ts INTEGER, event TEXT,
                     market TEXT, selection TEXT, line REAL, odds INTEGER, label TEXT, status TEXT, p_final REAL, start_ts INTEGER)""")
        c.execute("CREATE INDEX IF NOT EXISTS ix_pv_pick ON pick_versions(pick_id, ts)")
        if c.execute("SELECT COUNT(*) FROM pick_versions").fetchone()[0] == 0:
            # punto de partida: apertura registrada de cada pick existente (línea/cuota de apertura y fecha de alta)
            c.execute("""INSERT INTO pick_versions(pick_id,ts,event,market,selection,line,odds,label,status,p_final,start_ts)
                         SELECT id, created_at, 'apertura', market, selection, COALESCE(open_line,line), COALESCE(open_odds,odds), label, 'PENDIENTE', p_final, start_ts FROM picks""")
        c.execute("""CREATE TRIGGER IF NOT EXISTS trg_pv_ins AFTER INSERT ON picks BEGIN
                     INSERT INTO pick_versions(pick_id,ts,event,market,selection,line,odds,label,status,p_final,start_ts)
                     VALUES(NEW.id,CAST(strftime('%s','now') AS INTEGER),'alta',NEW.market,NEW.selection,NEW.line,NEW.odds,NEW.label,NEW.status,NEW.p_final,NEW.start_ts); END""")
        c.execute("""CREATE TRIGGER IF NOT EXISTS trg_pv_upd AFTER UPDATE OF selection, line, odds, label, status ON picks
                     WHEN NEW.selection IS NOT OLD.selection OR NEW.line IS NOT OLD.line OR NEW.odds IS NOT OLD.odds OR NEW.label IS NOT OLD.label OR NEW.status IS NOT OLD.status BEGIN
                     INSERT INTO pick_versions(pick_id,ts,event,market,selection,line,odds,label,status,p_final,start_ts)
                     VALUES(NEW.id,CAST(strftime('%s','now') AS INTEGER),
                            CASE WHEN NEW.status IS NOT OLD.status THEN 'estado' WHEN NEW.selection IS NOT OLD.selection THEN 'lado' WHEN NEW.line IS NOT OLD.line THEN 'linea' ELSE 'cuota' END,
                            NEW.market,NEW.selection,NEW.line,NEW.odds,NEW.label,NEW.status,NEW.p_final,NEW.start_ts); END""")
        c.execute("CREATE TRIGGER IF NOT EXISTS trg_pv_noupd BEFORE UPDATE ON pick_versions BEGIN SELECT RAISE(ABORT,'pick_versions es inmutable'); END")
        c.execute("CREATE TRIGGER IF NOT EXISTS trg_pv_nodel BEFORE DELETE ON pick_versions BEGIN SELECT RAISE(ABORT,'pick_versions es inmutable'); END")
        c.execute("CREATE INDEX IF NOT EXISTS ix_picks_status ON picks(status, start_ts)")
        c.execute("CREATE INDEX IF NOT EXISTS ix_picks_game ON picks(league, eid)")
        c.execute("CREATE TABLE IF NOT EXISTS team_logos(league TEXT, team_id TEXT, logo TEXT, PRIMARY KEY(league, team_id))")
        # fútbol: el marcador guardado como "visitante X @ local Y" pasa a "local Y - X visitante" (local primero)
        c.execute("""UPDATE picks SET score_text = home || ' ' || CAST(final_home AS INTEGER) || ' - ' || CAST(final_away AS INTEGER) || ' ' || away
                     WHERE sport='futbol' AND score_text LIKE '% @ %' AND final_home IS NOT NULL AND final_away IS NOT NULL""")
        try:   # una sola vez por proceso: nombres de casa unificados en los picks ya guardados
            for bad, good in (("Draft Kings", "DraftKings"), ("Fan Duel", "FanDuel"), ("Bet MGM", "BetMGM"), ("Caesars Sportsbook", "Caesars")):
                c.execute("UPDATE picks SET book=? WHERE book=?", (good, bad))
        except Exception: pass
        c.commit(); _ready = True
    return c

def _table_ok(c):
    try: c.execute("SELECT 1 FROM picks LIMIT 1"); return True
    except Exception: return False

def reset_for_tests():
    global _ready
    _ready = False

# ------------------------------------------------------------------ extracción desde el análisis de un juego
def extract(a, now=None):
    """a: salida de data.analyze(). Devuelve lista de dicts de picks (main primero) o [] si no aplica (juego iniciado / sin picks)."""
    now = now or time.time()
    if not a or not a.get("picks"): return []
    g = a["game"]
    if g.get("state") != "pre": return []
    from .data import parse_dt
    d = parse_dt(g.get("date"))
    if not d or d.timestamp() <= now: return []
    start = int(d.timestamp())
    base = dict(sport=g["sport"], league=g["league"], eid=str(g["id"]), start_ts=start, home=g["home"]["name"], away=g["away"]["name"],
                home_id=str(g["home"].get("id") or ""), away_id=str(g["away"].get("id") or ""), created_at=int(now), source="live")
    book = (a.get("odds") or {}).get("book")
    out = []
    def mk(**kw):
        r = dict(base); r.update(kw); return r
    if True:
        # 1 principal (si el filtro de calidad lo publicó) + sugerencias coherentes con la predicción.
        # Sólo picks con modelo: los resultados que son puro mercado (p. ej. sets de tenis) ya no se registran.
        pk = a["picks"]
        lean = pk.get("lean")
        pred = a.get("pred")
        # si quality.apply ya corrió, respeta published; si no (tests/legado), se registra el lean como antes
        published = pk["published"] if "published" in pk else True
        def _fam():
            fam = (a.get("kind") == "tennis" and "tennis") or (a.get("game") or {}).get("sport")
            return "soccer" if fam == "futbol" else ("tennis" if fam == "tenis" else fam)
        def _coherent(c):
            # sin predicción no se registra (antes se aceptaba todo y nacían contradicciones)
            if not pred or not c:
                return False
            try:
                from . import quality as Q
                return Q.same_pick(pred, c, _fam())
            except Exception:
                return False
        if "tier" in pk:
            # 1 pick por juego (CON VALOR o INCLINACIÓN) + a lo sumo 1 sugerencia SEGURA. Las inclinaciones y la sugerencia
            # sólo se registran en las últimas INCL_WINDOW_H horas antes del juego (precio más cercano al cierre, menos cambios).
            near = (start - now) <= INCL_WINDOW_H * 3600
            def row(c, typ, tier):
                return mk(market=MKT[c["market"]], selection=c["side"], line=c.get("line"), label=c["label"], odds=c.get("price"),
                          book=(c.get("book") or book), p_model=c.get("p_model"), p_final=c.get("p_final"), p_nv=c.get("p_nv"),
                          edge=c.get("edge"), basis="modelo", type=typ, tier=tier, ev=c.get("ev"), stake=c.get("units"))
            ok = lambda c: c and MKT.get(c.get("market")) and c.get("side") and c.get("price") is not None and _coherent(c)
            if ok(lean):
                tier = "valor" if published else "inclinacion"
                if tier == "valor" or (near and not lean.get("blocked")): out.append(row(lean, "main", tier))
            for c in (pk.get("suggestions") or [])[:1]:
                if ok(c) and near and not (lean and c.get("market") == lean.get("market") and c.get("side") == lean.get("side")):
                    out.append(row(c, "suggestion", "seguro"))
            _stamp_conf_ev(out, a)
            return out
        if published and lean and MKT.get(lean.get("market")) and lean.get("side") and lean.get("price") is not None and _coherent(lean):
            out.append(mk(market=MKT[lean["market"]], selection=lean["side"], line=lean.get("line"), label=lean["label"], odds=lean.get("price"),
                          book=((lean.get("book") or book) if lean.get("price") is not None else None), p_model=lean.get("p_model"), p_final=lean.get("p_final"), p_nv=lean.get("p_nv"),
                          edge=lean.get("edge"), basis="modelo", type="main"))
        elif pk.get("policy_block") and lean and MKT.get(lean.get("market")) and lean.get("side") and lean.get("price") is not None and _coherent(lean):
            # bloqueado por política: queda en la base y se califica (auditoría), nunca como principal
            out.append(mk(market=MKT[lean["market"]], selection=lean["side"], line=lean.get("line"), label=lean["label"], odds=lean.get("price"),
                          book=(lean.get("book") or book), p_model=lean.get("p_model"), p_final=lean.get("p_final"), p_nv=lean.get("p_nv"),
                          edge=lean.get("edge"), basis="modelo", type="suggestion"))
        # sugerencias 1: del filtro (ya coherentes) o candidatos PICK/LEAN distintos del principal
        sugg = list(pk.get("suggestions") or [])
        if not sugg:
            sugg = [c for c in (pk.get("candidates") or []) if c is not lean and MKT.get(c.get("market")) and c.get("status") in ("PICK", "LEAN")]
        for c in sugg:
            if c is lean or not MKT.get(c.get("market")) or c.get("status") not in ("PICK", "LEAN"): continue
            if c.get("price") is None: continue   # sin cuota no es pick
            if not _coherent(c): continue
            out.append(mk(market=MKT[c["market"]], selection=c["side"], line=c.get("line"), label=c["label"], odds=c.get("price"), book=((c.get("book") or book) if c.get("price") is not None else None),
                          p_model=c.get("p_model"), p_final=c.get("p_final"), p_nv=c.get("p_nv"), edge=c.get("edge"), basis="modelo", type="suggestion"))
        # sugerencias 2 (legado / sin filtro): briefs, sólo si no se filtró calidad, son coherentes y TIENEN modelo
        # (los resultados de puro mercado, p. ej. hándicap/total de sets de tenis, ya no se registran: no hay ventaja que medir)
        if "published" not in pk:
            from . import probs as PR
            for b in PR.brief(a.get("probs")):
                if not b.get("side") or not b.get("market") or b.get("p_model") is None: continue
                best = b.get("best") or {}
                row = dict(market=b["market"], side=b["side"], line=b.get("line"), status="LEAN")
                if pred and not _coherent(row): continue
                out.append(mk(market=b["market"], selection=b["side"], line=b.get("line"), label=b["label"], odds=best.get("price"), book=best.get("book"),
                              p_model=b.get("p_model"), p_final=b.get("p_final"), p_nv=b.get("p_nv"), edge=b.get("edge"),
                              basis="modelo", type="suggestion"))
        _stamp_conf_ev(out, a)
        return out

def _stamp_conf_ev(rows, a):
    """Nivel de datos, EV, señales y explicación de cada fila. Las señales son de ESA apuesta: antes se copiaban las del pick principal
    a todos los picks del partido (111 de 627 registros hasta el 24-dic-2026 llevaban las de otro mercado o del lado contrario)."""
    pk = ((a or {}).get("picks") or {})
    conf = pk.get("confidence") or {}
    level = conf.get("level")
    import json as _json
    from . import evidencia as EV
    ld = pk.get("lean") or {}; cands = [c for c in (pk.get("suggestions") or []) + (pk.get("candidates") or []) if c]
    es = lambda c, r: MKT.get(c.get("market")) == r.get("market") and c.get("side") == r.get("selection") and (r.get("market") == "ml" or c.get("line") == r.get("line"))
    def _propias(r):
        """(señales, explicación) de la fila: las del principal si es él; si no, se calculan para su propio candidato. Sin candidato, nada."""
        why = pk.get("why"); sig = pk.get("signals_json") or ((why or {}).get("signals") if isinstance(why, dict) else None)
        if ld and es(ld, r): return (dict(sig, de=EV.clave(r)) if isinstance(sig, dict) else sig), why
        c = next((c for c in cands if es(c, r)), None)
        if c is None: return None, None
        try:
            from . import learn, quality as Q
            s = dict(learn.snapshot_signals(Q.panel(a, c, a.get("pred")), c, conf), de=EV.clave(r))
        except Exception: s = None
        return s, (dict(why, signals=s, lines=c.get("why_short") or []) if isinstance(why, dict) else None)
    for r in rows:
        sig, why = _propias(r)
        if r.get("conf_level") is None: r["conf_level"] = level
        if r.get("ev") is None:
            ev = None
            lean = pk.get("lean") or {}
            if lean.get("side") == r.get("selection") and MKT.get(lean.get("market")) == r.get("market"):
                ev = lean.get("ev")
            if ev is None:
                for c in pk.get("candidates") or []:
                    if c.get("side") == r.get("selection") and MKT.get(c.get("market")) == r.get("market"):
                        ev = c.get("ev"); break
            r["ev"] = ev
        if r.get("signals_json") is None and sig is not None:
            r["signals_json"] = _json.dumps(sig, ensure_ascii=False) if not isinstance(sig, str) else sig
        if r.get("why_json") is None and why is not None:
            r["why_json"] = _json.dumps(why, ensure_ascii=False) if not isinstance(why, str) else why

def record_analysis(a, now=None):
    """Persiste los picks de un análisis y alinea pendientes pre-saque a la predicción vigente.

    Se corre en cada refresh (no sólo al publicar). Los juegos ya iniciados no se tocan.
    """
    now = now or time.time()
    rows = extract(a, now)
    g = (a or {}).get("game") or {}
    key = (g["league"], str(g["id"])) if g.get("league") is not None and g.get("id") is not None else None
    pre = g.get("state") == "pre"
    n = 0
    if rows:
        try: reconcile(rows, now, pred=(a or {}).get("pred"))
        except Exception: pass
        n = record_rows(rows)
    if pre and key:
        try: _reprogramado(key, g, now)
        except Exception: pass
    if pre and key and a:
        try: enforce_pred(a.get("pred"), key, now, sport=g.get("sport"))
        except Exception: pass
    return n


def _reprogramado(key, g, now):
    """Si el partido cambió de hora, los picks abiertos se quedaban con la vieja: se cerraba mal el CLV y se calificaba antes de tiempo."""
    from .data import parse_dt
    d = parse_dt(g.get("date")); st = int(d.timestamp()) if d else 0
    if st <= now: return
    with history._lock:
        c = _c()
        if c is None: return
        c.execute("UPDATE picks SET start_ts=?, updated_at=? WHERE league=? AND eid=? AND status='PENDIENTE' AND ABS(start_ts-?)>300", (st, int(now), *key, st)); c.commit()


def _fam_sport(sport):
    if sport in ("futbol", "soccer"):
        return "soccer"
    if sport in ("tenis", "tennis"):
        return "tennis"
    return sport


def enforce_pred(pred, key, now=None, sport=None):
    """Cancela o actualiza (misma cara, línea nueva) cualquier PENDIENTE pre-saque que no coincida con la predicción.

    No toca picks cuyo start_ts ya pasó ni filas calificadas. Mercados de sets (tenis) se omiten.
    """
    import json
    from . import consistency as C
    now = int(now or time.time())
    cnt = dict(cancelled=0, updated=0)
    if FREEZE or not pred or not key:      # congelado: el pick registrado no se cancela ni se re-alinea
        return cnt
    lg, eid = key
    with history._lock:
        c = _c()
        if c is None:
            return cnt
        cur = c.execute(
            "SELECT id, market, selection, line, odds, open_line, open_odds, status, state, moves, label "
            "FROM picks WHERE league=? AND eid=? AND status='PENDIENTE' AND start_ts>?",
            (lg, str(eid), now),
        )
        for pid, mk, sel, line, odds, oline, oodds, status, state, moves, label in cur.fetchall():
            row = dict(market=mk, selection=sel, line=line, label=label, odds=odds)
            kind, reason = C.classify_pick(pred, row)
            if kind != "mismatch":
                continue
            tgt = C.pred_target(pred, mk, sel)
            mv = json.loads(moves) if moves else []
            # misma cara, sólo cambió la línea: se actualiza a la línea de la predicción (ACTUALIZADO)
            if tgt and sel == tgt.get("side") and reason == "línea" and tgt.get("line") is not None:
                new_line = tgt["line"]
                if mk in ("spread", "Spread") and tgt.get("home_line") is not None:
                    new_line = float(tgt["home_line"]) if sel == "home" else -float(tgt["home_line"])
                new_label = C.updated_label(dict(label=label, line=line), dict(tgt, line=new_line))
                mv.append(dict(t=now, line=new_line, odds=odds, reason="alineado a predicción"))
                moved = (new_line != oline) or (odds != oodds)
                new_state = "ACTUALIZADO" if moved else "ACTIVO"
                c.execute(
                    "UPDATE picks SET line=?, label=?, state=?, moves=?, updated_at=?, "
                    "note=? WHERE id=?",
                    (new_line, new_label, new_state, json.dumps(mv), now,
                     "Línea alineada a la Predicción NRNM (mismo lado) antes del inicio", pid),
                )
                # re-chequeo: si aún no coincide, se cancela
                kind2, _ = C.classify_pick(pred, dict(market=mk, selection=sel, line=new_line, label=new_label))
                if kind2 == "mismatch":
                    c.execute(
                        "UPDATE picks SET status='ANULADO', state='CONTRADICE', updated_at=?, note=? WHERE id=?",
                        (now, "Cancelado antes del inicio: tras alinear la línea sigue sin coincidir con la Predicción NRNM", pid),
                    )
                    cnt["cancelled"] += 1
                else:
                    cnt["updated"] += 1
                continue
            c.execute(
                "UPDATE picks SET status='ANULADO', state='CONTRADICE', updated_at=?, note=? WHERE id=?",
                (now, "Cancelado antes del inicio: contradice la Predicción NRNM (lado o línea)", pid),
            )
            cnt["cancelled"] += 1
        c.commit()
    return cnt


def reconcile_open_to_pred(now=None):
    """Recorre todos los PENDIENTE que aún no empiezan y los alinea a la predicción guardada.

    Se invoca en cada ciclo de calificación y puede correrse al arranque. No reescribe historia ni saques ya ocurridos.
    """
    now = int(now or time.time())
    from . import prediction as PRED
    keys = []
    seen = set()
    for r in _rows("SELECT DISTINCT league, eid, sport FROM picks WHERE status='PENDIENTE' AND start_ts>?", (now,)):
        k = (r["league"], str(r["eid"]))
        if k not in seen:
            seen.add(k)
            keys.append((r["league"], str(r["eid"]), r.get("sport")))
    cnt = dict(games=0, cancelled=0, updated=0, skipped_no_pred=0)
    for lg, eid, sport in keys:
        try:
            row = PRED.get(lg, eid)
        except Exception:
            row = None
        pred = (row or {}).get("pred")
        if not pred:
            cnt["skipped_no_pred"] += 1
            continue
        r = enforce_pred(pred, (lg, eid), now, sport=sport)
        cnt["games"] += 1
        cnt["cancelled"] += r.get("cancelled", 0)
        cnt["updated"] += r.get("updated", 0)
    return cnt

def _fresh_by_market(rows):
    out = {}
    for r in rows:
        if r.get("type") == "main":
            out.setdefault(r["market"], r)
    for r in rows:
        if r.get("type") != "main":
            out.setdefault(r["market"], r)
    return out

def reconcile(rows, now=None, key=None, pred=None):
    """Re-evalúa los picks YA registrados de este juego contra el análisis actual (sólo antes del inicio). Devuelve dict de conteos."""
    import json
    from . import consistency as C
    now = int(now or time.time())
    if not rows and not key: return {}
    lg, eid = (rows[0]["league"], rows[0]["eid"]) if rows else key
    fresh = _fresh_by_market(rows)
    cnt = dict(updated=0, flipped=0, cancelled=0, reactivated=0)
    with history._lock:
        c = _c()
        if c is None: return cnt
        cur = c.execute("SELECT id, market, selection, line, odds, open_line, open_odds, status, state, moves, label FROM picks WHERE league=? AND eid=? AND start_ts>? "
                        "AND (status='PENDIENTE' OR (status='ANULADO' AND state IN ('CANCELADO','INVERTIDO')))", (lg, eid, now))
        for pid, mk, sel, line, odds, oline, oodds, status, state, moves, label in cur.fetchall():
            mv = json.loads(moves) if moves else []
            f = fresh.get(mk)
            if FREEZE:
                # pick CONGELADO: se califica a la línea/cuota con la que se registró. Sólo se anota la última cuota vista
                # del mismo lado (close_line/close_odds, para ver el movimiento); nunca se invierte, cancela ni reactiva.
                if status == "PENDIENTE" and f and f["selection"] == sel:
                    last = (mv[-1].get("line"), mv[-1].get("odds")) if mv else (line, odds)
                    if (f.get("line"), f.get("odds")) != last:
                        mv.append(dict(t=now, line=f.get("line"), odds=f.get("odds"), seen=True))
                    c.execute("UPDATE picks SET close_line=?, close_odds=?, moves=?, updated_at=? WHERE id=?",
                              (f.get("line"), f.get("odds"), json.dumps(mv), now, pid))
                continue
            if f and f["selection"] == sel:
                changed = (f.get("line") != line) or (f.get("odds") != odds)
                if changed: mv.append(dict(t=now, line=f.get("line"), odds=f.get("odds")))
                moved = (f.get("line") != oline) or (f.get("odds") != oodds)
                new_state = "ACTUALIZADO" if moved else "ACTIVO"
                if status == "ANULADO": cnt["reactivated"] += 1
                elif changed: cnt["updated"] += 1
                c.execute("UPDATE picks SET line=?, odds=?, label=?, book=COALESCE(?, book), p_model=?, p_final=?, p_nv=?, edge=?, ev=?, conf_level=COALESCE(?, conf_level), signals_json=COALESCE(?, signals_json), why_json=COALESCE(?, why_json), status='PENDIENTE', state=?, moves=?, updated_at=?, "
                          "note=CASE WHEN ?='ANULADO' THEN NULL ELSE note END WHERE id=?",
                          (f.get("line"), f.get("odds"), f["label"], f.get("book"), f.get("p_model"), f.get("p_final"), f.get("p_nv"), f.get("edge"),
                           f.get("ev"), f.get("conf_level"), f.get("signals_json"), f.get("why_json"), new_state,
                           json.dumps(mv), now, status, pid))
            elif status == "PENDIENTE":
                if f and f.get("type") == "main":
                    c.execute("UPDATE picks SET status='ANULADO', state='INVERTIDO', updated_at=?, note=? WHERE id=?",
                              (now, f"Invertido antes del inicio: a la línea actual el modelo prefiere {f['label']}", pid)); cnt["flipped"] += 1
                elif f:
                    c.execute("UPDATE picks SET status='ANULADO', state='CANCELADO', updated_at=?, note=? WHERE id=?",
                              (now, "Cancelado antes del inicio: a la línea actual ya no pasa el filtro de pick oficial (edge/probabilidad/señales/coherencia)", pid)); cnt["cancelled"] += 1
                elif pred is not None:
                    # sin candidato fresco de este mercado: no se cancela si sigue coincidiendo (o sólo cambió la línea: lo alinea enforce_pred)
                    kind, reason = C.classify_pick(pred, dict(market=mk, selection=sel, line=line, label=label))
                    if kind == "mismatch" and reason == "lado":
                        c.execute("UPDATE picks SET status='ANULADO', state='CONTRADICE', updated_at=?, note=? WHERE id=?",
                                  (now, "Cancelado antes del inicio: contradice la Predicción NRNM (lado o línea)", pid)); cnt["cancelled"] += 1
                    # kind ok/skip/línea: se deja; enforce_pred ajusta la línea
                else:
                    c.execute("UPDATE picks SET status='ANULADO', state='CANCELADO', updated_at=?, note=? WHERE id=?",
                              (now, "Cancelado antes del inicio: a la línea actual ya no pasa el filtro de pick oficial (edge/probabilidad/señales/coherencia)", pid)); cnt["cancelled"] += 1
        c.commit()
    return cnt

BOOK_FIX = {"draft kings": "DraftKings", "draftkings": "DraftKings", "fan duel": "FanDuel", "fanduel": "FanDuel", "bet mgm": "BetMGM",
            "betmgm": "BetMGM", "caesars sportsbook": "Caesars", "bet rivers": "BetRivers", "betrivers": "BetRivers", "bet365": "bet365"}


def norm_book(b):
    """Un solo nombre por casa: ESPN escribe «Draft Kings» y Action Network «DraftKings» (partía las estadísticas en dos)."""
    if not b: return b
    return BOOK_FIX.get(str(b).strip().lower(), str(b).strip())


def record_rows(rows):
    n = 0
    with history._lock:
        c = _c()
        if c is None: return 0
        for r in rows:
            if r.get("book"): r["book"] = norm_book(r["book"])
            # una sola selección por juego+mercado (la primera registrada): si luego el modelo prefiere el lado contrario (la línea se movió),
            # NO se registra para no contar ambos lados de un mismo mercado como dos picks
            if r.get("tier") == "valor" and r["type"] == "main":
                # un pick CON VALOR desplaza a la INCLINACIÓN que el juego tenía (las inclinaciones no son recomendación)
                cur_main = c.execute("SELECT id, market, selection FROM picks WHERE league=? AND eid=? AND type='main' AND status='PENDIENTE' AND tier='inclinacion' AND start_ts>?",
                                     (r["league"], r["eid"], r["created_at"])).fetchone()
                if cur_main and (cur_main[1], cur_main[2]) == (r["market"], r["selection"]):
                    c.execute("UPDATE picks SET tier='valor', line=?, odds=?, open_line=?, open_odds=?, book=?, label=?, p_model=?, p_final=?, p_nv=?, edge=?, ev=?, updated_at=? WHERE id=?",
                              (r["line"], r["odds"], r["line"], r["odds"], r["book"], r["label"], r["p_model"], r["p_final"], r["p_nv"], r["edge"], r.get("ev"), r["created_at"], cur_main[0]))
                    n += 1; continue
                if cur_main:
                    c.execute("UPDATE picks SET status='ANULADO', state='REEMPLAZADO', updated_at=?, note=? WHERE id=?",
                              (r["created_at"], "Inclinación reemplazada antes del inicio por un pick con valor", cur_main[0]))
            if c.execute("SELECT 1 FROM picks WHERE league=? AND eid=? AND market=? AND selection<>? AND status<>'ANULADO'", (r["league"], r["eid"], r["market"], r["selection"])).fetchone():
                continue
            if r["type"] == "suggestion" and r.get("tier") == "seguro" and c.execute(
                    "SELECT 1 FROM picks WHERE league=? AND eid=? AND type='suggestion' AND status<>'ANULADO'", (r["league"], r["eid"])).fetchone():
                continue                                   # a lo sumo 1 sugerencia por juego
            has_main = c.execute("SELECT 1 FROM picks WHERE league=? AND eid=? AND type='main' AND status<>'ANULADO'", (r["league"], r["eid"])).fetchone()
            if r.get("tier") and r["type"] == "main" and has_main:
                continue          # 1 pick por juego: un segundo «principal» ya NO se convierte en sugerencia (eso daba 3 picks por juego)
            typ = r["type"] if not (r["type"] == "main" and has_main) else "suggestion"
            vals = (r["sport"], r["league"], r["eid"], r["start_ts"], r["home"], r["away"], r["home_id"], r["away_id"], r["market"], r["selection"], r["line"], r["label"],
                    r["odds"], r["book"], r["p_model"], r["p_final"], r["p_nv"], r["edge"], r["basis"], typ, r["created_at"], r["source"])
            cur = c.execute(f"INSERT OR IGNORE INTO picks({COLS}) VALUES ({','.join('?' * 22)})", vals)
            if cur.rowcount:
                n += 1
                c.execute("UPDATE picks SET open_line=line, open_odds=odds, state='ACTIVO', conf_level=?, ev=?, signals_json=?, why_json=?, tier=?, stake=? WHERE id=?",
                          (r.get("conf_level"), r.get("ev"), r.get("signals_json"), r.get("why_json"), r.get("tier"), r.get("stake"), cur.lastrowid))
            elif typ == "main" and not has_main:
                # el pick ya existía como sugerencia y el juego aún no tenía principal: se asciende (línea/cuota registradas NO cambian)
                c.execute("UPDATE picks SET type='main' WHERE league=? AND eid=? AND market=? AND selection=? AND type='suggestion' AND status='PENDIENTE'",
                          (r["league"], r["eid"], r["market"], r["selection"]))
        c.commit()
    return n

# ------------------------------------------------------------------ consultas
def _rows(sql, args=()):
    with history._lock:
        c = _c()
        if c is None: return []
        cur = c.execute(sql, args)
        names = [d[0] for d in cur.description]
        return [dict(zip(names, r)) for r in cur.fetchall()]

def game_rows(league, eid):
    activate_started()
    return _rows("SELECT * FROM picks WHERE league=? AND eid=? ORDER BY (type='main') DESC, id", (league, str(eid)))

def games_rows(league, eids):
    eids = [str(e) for e in eids]
    if not eids: return {}
    activate_started()
    out = {}
    for r in _rows(f"SELECT * FROM picks WHERE league=? AND eid IN ({','.join('?' * len(eids))}) ORDER BY (type='main') DESC, id", (league, *eids)):
        out.setdefault(r["eid"], []).append(r)
    return out

def activate_started(now=None):
    """En cuanto el juego empieza: reactiva SÓLO CANCELADO sin otro pick vivo del mismo mercado (no hubo reemplazo).
    Los INVERTIDO se quedan anulados: cuenta el pick actualizado que quedó en vigor al inicio."""
    now = int(now or time.time())
    with history._lock:
        c = _c()
        if c is None: return 0
        # no se reactivan CONTRADICE (anulados por ir contra la predicción) ni INVERTIDO
        cand = c.execute(
            "SELECT p.id, p.league, p.eid, p.market, p.selection, p.line FROM picks p "
            "WHERE p.start_ts<=? AND p.status='ANULADO' AND p.state='CANCELADO' AND p.graded_at IS NULL "
            "AND NOT EXISTS (SELECT 1 FROM picks q WHERE q.league=p.league AND q.eid=p.eid AND q.market=p.market AND q.id<>p.id AND q.status<>'ANULADO')",
            (now,)).fetchall()
        revive = []
        if cand:
            import json
            from . import consistency as C
            pred_cache = {}
            for pid, lg, eid, mk, sel, line in cand:
                if (lg, str(eid)) not in pred_cache:
                    try:
                        row = c.execute("SELECT payload FROM predictions WHERE league=? AND eid=?", (lg, str(eid))).fetchone()
                        pred_cache[(lg, str(eid))] = json.loads(row[0]) if row and row[0] else None
                    except Exception:
                        pred_cache[(lg, str(eid))] = None
                pred = pred_cache[(lg, str(eid))]
                kind, _ = C.classify_pick(pred, dict(market=mk, selection=sel, line=line)) if pred else ("skip", None)
                if kind == "mismatch":
                    # se quedó cancelado por coherencia; no revivir al saque
                    c.execute("UPDATE picks SET state='CONTRADICE', updated_at=?, note=? WHERE id=?",
                              (now, "No se reactiva al inicio: contradice la Predicción NRNM", pid))
                    continue
                revive.append(pid)
        n = 0
        if revive:
            n = c.execute(
                "UPDATE picks SET status='PENDIENTE', state='ACTIVO', updated_at=?, "
                "note='Cancelado antes del inicio; se mantiene activo y se califica con el resultado real' "
                f"WHERE id IN ({','.join('?'*len(revive))})",
                (now, *revive)).rowcount
        c.commit()
    return n

def pending(now=None, limit=500):
    """Picks PENDIENTE cuyo juego ya empezó. Los INVERTIDO no se reactivan (cuenta el actualizado)."""
    now = int(now or time.time())
    return _rows("SELECT * FROM picks WHERE status='PENDIENTE' AND start_ts<=? ORDER BY start_ts LIMIT ?", (now, limit))

def dedupe_market(league, eid, market, now=None):
    """Si un mismo juego+mercado tiene dos picks no anulados, conserva el MÁS RECIENTE (en vigor al inicio)
    y deja los anteriores como ANULADO/INVERTIDO sin contarlos."""
    now = int(now or time.time())
    with history._lock:
        c = _c()
        if c is None: return 0
        rows = c.execute(
            "SELECT id, selection, status FROM picks WHERE league=? AND eid=? AND market=? "
            "AND status IN ('GANADO','PERDIDO','PUSH','MEDIO_GANADO','MEDIO_PERDIDO','PENDIENTE') ORDER BY id",
            (league, str(eid), market)).fetchall()
        if len(rows) < 2: return 0
        keep = rows[-1][0]
        n = 0
        for pid, sel, status in rows[:-1]:
            c.execute(
                "UPDATE picks SET status='ANULADO', state='INVERTIDO', units=NULL, graded_at=NULL, score_text=NULL, "
                "final_home=NULL, final_away=NULL, updated_at=?, note=? WHERE id=?",
                (now, f"Invertido antes del inicio: se cuenta el pick #{keep} (actualizado, en vigor al saque)", pid))
            n += 1
        c.commit()
        return n

def set_grade(pid, status, units, score_text, fh, fa, note, now=None):
    """Escribe SÓLO columnas de resultado (y el CLV contra el cierre de Pinnacle)."""
    with history._lock:
        c = _c()
        if c is None: return
        c.execute("UPDATE picks SET status=?, units=?, graded_at=?, score_text=?, final_home=?, final_away=?, note=? WHERE id=?",
                  (status, units, int(now or time.time()), score_text, fh, fa, note, pid))
        try:
            r = c.execute("SELECT league, eid, start_ts, market, selection, line, odds FROM picks WHERE id=?", (pid,)).fetchone()
            v = clv_pp(c, *r) if r else None
            _set_clv(c, pid, v, r)
        except Exception: pass
        c.commit()

_OTHER = {"home": "away", "away": "home", "over": "under", "under": "over"}

def clv_pp(c, league, eid, start_ts, market, selection, line, odds):
    """CLV en puntos porcentuales: prob. sin vig de Pinnacle al CIERRE (última foto antes del inicio) − prob. implícita de la cuota
    registrada. Positivo = se consiguió mejor precio que el justo de cierre (la señal más confiable de que hay ventaja).
    En hándicap/total sólo si Pinnacle cerró en la misma línea. None si no hay dato (nunca se estima)."""
    if odds is None or market not in ("ml", "spread", "total") or selection not in _OTHER: return None
    p = history.cierre_pin(c, league, eid, market, selection, line, start_ts)
    return None if p is None else round((p - am_to_prob(int(odds))) * 100, 2)

def clv_reason(market, selection, odds):
    """Por qué un pick no puede tener CLV (None = sí podría tenerlo si hay cierre de Pinnacle)."""
    if odds is None: return "sin_precio"
    if market not in ("ml", "spread", "total") or selection not in _OTHER: return "mercado_sin_cierre"
    return None


def _set_clv(c, pid, v, r=None):
    """Guarda el CLV o, si no hay dato, NULL con la razón. Nunca una marca numérica."""
    now = int(time.time())
    if v is not None:
        c.execute("UPDATE picks SET clv=?, clv_status='ok', clv_checked_at=? WHERE id=?", (v, now, pid)); return
    why = clv_reason(r[3], r[4], r[6]) if r else None
    c.execute("UPDATE picks SET clv=NULL, clv_status=?, clv_checked_at=? WHERE id=?", (why or "sin_cierre", now, pid))


def backfill_clv(limit=2000, recheck_days=3):
    """Calcula el CLV de picks calificados que aún no lo tienen. Si no hay cierre se guarda NULL + clv_status
    (no se vuelve a buscar salvo que el partido sea de los últimos `recheck_days` días: el cierre pudo llegar tarde)."""
    n = corregir_clv()
    with history._lock:
        c = _c()
        if c is None: return 0
        cut = int(time.time() - recheck_days * 86400)
        rows = c.execute("SELECT id, league, eid, start_ts, market, selection, line, odds FROM picks WHERE clv IS NULL AND graded_at IS NOT NULL "
                         "AND (clv_status IS NULL OR (clv_status='sin_cierre' AND start_ts>=?)) ORDER BY id DESC LIMIT ?", (cut, limit)).fetchall()
        for pid, *r in rows:
            try: v = clv_pp(c, *r) if clv_reason(r[3], r[4], r[6]) is None else None
            except Exception: v = None
            _set_clv(c, pid, v, r); n += 1
        c.commit()
    return n


def corregir_clv():
    """Una sola vez: recalcula el CLV guardado con history.cierre_pin (exp. 31). Es una MEDICIÓN sobre el cierre, no una predicción:
    el pick, su cuota, su línea y su resultado no se tocan, y el valor anterior queda en `clv_correcciones`."""
    n = 0
    with history._lock:
        c = _c()
        if c is None or c.execute("SELECT 1 FROM meta WHERE k='clv_v3'").fetchone(): return 0
        c.execute("CREATE TABLE IF NOT EXISTS clv_correcciones(pick_id INTEGER, ts INTEGER, antes REAL, despues REAL, motivo TEXT)")
        now = int(time.time())
        for pid, lg, eid, st, mk, sel, ln, od, v0 in c.execute("SELECT id, league, eid, start_ts, market, selection, line, odds, clv FROM picks WHERE graded_at IS NOT NULL").fetchall():
            if clv_reason(mk, sel, od): continue
            v = clv_pp(c, lg, eid, st, mk, sel, ln, od)
            if (v is None and v0 is None) or (v is not None and v0 is not None and abs(v - v0) <= 0.05): continue
            c.execute("INSERT INTO clv_correcciones VALUES(?,?,?,?,?)", (pid, now, v0, v, "cierre por lado y 1X2 con empate"))
            _set_clv(c, pid, v, (lg, eid, st, mk, sel, ln, od)); n += 1
        c.execute("INSERT INTO meta VALUES('clv_v3', ?)", (str(now),)); c.commit()
    return n


def clv_breakdown(tier=None, min_n=1):
    """CLV real (pp contra el cierre sin vig de Pinnacle) por deporte, liga, mercado, modelo (basis/nivel) y casa,
    con media, IC 95 % (t aprox.), % que le ganó al cierre y cobertura (cuántos picks calificados no tienen dato y por qué)."""
    w, a = ["graded_at IS NOT NULL", "status<>'ANULADO'"], []
    if tier: w.append("tier=?"); a.append(tier)
    rows = _rows(f"SELECT sport, league, market, basis, tier, book, clv, clv_status FROM picks WHERE {' AND '.join(w)}", tuple(a))
    def stat(vals):
        n = len(vals)
        if not n: return dict(n=0, avg=None, lo=None, hi=None, beat=None)
        m = sum(vals) / n
        sd = (sum((x - m) ** 2 for x in vals) / (n - 1)) ** 0.5 if n > 1 else None
        h = 1.96 * sd / n ** 0.5 if sd is not None else None
        return dict(n=n, avg=round(m, 2), lo=(round(m - h, 2) if h is not None else None), hi=(round(m + h, 2) if h is not None else None),
                    beat=round(100 * sum(1 for x in vals if x > 0) / n, 1))
    out = dict(total=stat([r["clv"] for r in rows if r["clv"] is not None]), n_picks=len(rows),
               sin_dato={k: sum(1 for r in rows if r["clv"] is None and (r["clv_status"] or "pendiente") == k)
                         for k in sorted({(r["clv_status"] or "pendiente") for r in rows if r["clv"] is None})})
    dims = dict(deporte="sport", liga="league", mercado="market", modelo="basis", nivel="tier", casa="book")
    for name, col in dims.items():
        g = {}
        for r in rows:
            if r["clv"] is not None: g.setdefault(r[col] or "—", []).append(r["clv"])
        out[name] = sorted(({"grupo": k, **stat(v)} for k, v in g.items() if len(v) >= min_n), key=lambda x: -x["n"])
    return out


def set_note(pid, note):
    with history._lock:
        c = _c()
        if c is None: return
        c.execute("UPDATE picks SET note=? WHERE id=? AND status='PENDIENTE'", (note, pid)); c.commit()

def profit(status, odds):
    """Unidades ganadas/perdidas a 1u plano con la cuota registrada. None si no hay cuota (o es anulado/pendiente)."""
    if status in ("PENDIENTE", "ANULADO"): return None
    # sin cuota no hay unidades: antes un perdido sin cuota restaba -1u y un ganado sin cuota sumaba 0 (sesgo del ROI)
    if odds is None: return None
    if status == "PUSH": return 0.0
    if status == "PERDIDO": return -1.0
    if status == "MEDIO_PERDIDO": return -0.5
    if odds is None: return None
    d = am_to_dec(odds) - 1
    return round(d if status == "GANADO" else d / 2, 4)

def query(sport=None, typ=None, days=None, limit=60, league=None, basis=None):
    w, a = ["status IN ('GANADO','PERDIDO','PUSH','MEDIO_GANADO','MEDIO_PERDIDO')"], []
    if sport: w.append("sport=?"); a.append(sport)
    if league: w.append("league=?"); a.append(league)
    if typ in ("main", "suggestion"): w.append("type=?"); a.append(typ)
    if basis in ("modelo", "mercado"): w.append("basis=?"); a.append(basis)
    if days: w.append("start_ts>=?"); a.append(int(time.time() - days * 86400))
    return _rows(f"SELECT p.*, (SELECT logo FROM team_logos t WHERE t.league=p.league AND t.team_id=p.home_id) AS home_logo, "
                 f"(SELECT logo FROM team_logos t WHERE t.league=p.league AND t.team_id=p.away_id) AS away_logo "
                 f"FROM picks p WHERE {' AND '.join(w)} ORDER BY start_ts DESC, id DESC LIMIT ?", (*a, limit))

# ------------------------------------------------------------------ logos de equipos (para el récord: los picks sólo guardan ids)
_LOGO_SEEN = {}

def remember_logos(league, games):
    """Guarda (liga, id de equipo) -> logo/foto vistos en los marcadores, para mostrarlos en el historial. Sólo escribe si cambió."""
    new = []
    for g in games or []:
        for sd in ("home", "away"):
            t = g.get(sd) or {}
            tid, lg = str(t.get("id") or ""), t.get("logo")
            if tid and lg and _LOGO_SEEN.get((league, tid)) != lg:
                _LOGO_SEEN[(league, tid)] = lg; new.append((league, tid, lg))
    if not new: return 0
    with history._lock:
        c = _c()
        if c is None: return 0
        c.execute("CREATE TABLE IF NOT EXISTS team_logos(league TEXT, team_id TEXT, logo TEXT, PRIMARY KEY(league, team_id))")
        c.executemany("INSERT OR REPLACE INTO team_logos(league, team_id, logo) VALUES (?,?,?)", new)
        c.commit()
    return len(new)

def summary(sport=None, typ=None, days=None, basis=None, tier=None):
    """Récord agregado. Medio ganado = 0.5 G + 0.5 E; medio perdido = 0.5 P + 0.5 E (se muestran como decimales sólo si existen)."""
    w, a = ["1=1"], []
    if sport: w.append("sport=?"); a.append(sport)
    if typ in ("main", "suggestion"): w.append("type=?"); a.append(typ)
    if basis in ("modelo", "mercado"): w.append("basis=?"); a.append(basis)
    if tier in ("valor", "inclinacion", "seguro"): w.append("tier=?"); a.append(tier)
    elif tier != "all": w.append("(tier IS NULL OR tier<>'inclinacion')")    # las inclinaciones (sin valor) no cuentan en el récord
    if days: w.append("start_ts>=?"); a.append(int(time.time() - days * 86400))
    since = _rows("SELECT MIN(created_at) m FROM picks")[0]["m"]
    try: backfill_clv()
    except Exception: pass
    rows = _rows(f"SELECT status, odds, open_odds, units, source, clv, stake, start_ts FROM picks WHERE {' AND '.join(w)} ORDER BY start_ts", tuple(a))
    cnt = {s: 0 for s in STATUSES}
    units = 0.0; n_priced = 0; n_unpriced = 0; clvs = []; u_st = 0.0; risk_st = 0.0
    imps = []
    cum = peak = max_dd = 0.0       # drawdown: peor caída desde un máximo, en unidades (1u por pick), en orden de juego
    pc = {s: 0 for s in STATUSES}   # sólo picks con cuota: misma muestra para acierto y ROI
    for r in rows:
        cnt[r["status"]] = cnt.get(r["status"], 0) + 1
        if r["status"] in DONE:
            u = profit(r["status"], r.get("odds"))
            if u is None: n_unpriced += 1
            else:
                units += u; n_priced += 1; pc[r["status"]] += 1
                cum += u; peak = max(peak, cum); max_dd = max(max_dd, peak - cum)
                stv = r.get("stake") or 1.0
                u_st += u * stv; risk_st += stv if r["status"] != "PUSH" else 0
                if r["status"] in ("GANADO", "PERDIDO"): imps.append(1.0 / am_to_dec(int(r["odds"])))
            v = r.get("clv")
            if v is not None: clvs.append(v)
    W = pc["GANADO"] + 0.5 * pc["MEDIO_GANADO"]
    L = pc["PERDIDO"] + 0.5 * pc["MEDIO_PERDIDO"]
    P = pc["PUSH"] + 0.5 * (pc["MEDIO_GANADO"] + pc["MEDIO_PERDIDO"])
    Wa = cnt["GANADO"] + 0.5 * cnt["MEDIO_GANADO"]; La = cnt["PERDIDO"] + 0.5 * cnt["MEDIO_PERDIDO"]
    graded = sum(cnt[s] for s in DONE)
    return dict(total=len(rows), graded=graded, pending=cnt["PENDIENTE"], void=cnt["ANULADO"], counts=cnt, W=W, L=L, P=P,
                W_all=Wa, L_all=La, breakeven=(sum(imps) / len(imps) * 100 if imps else None), win_pct_all=(Wa / (Wa + La) * 100 if (Wa + La) else None),
                win_pct=(W / (W + L) * 100 if (W + L) else None), units=round(units, 2), n_priced=n_priced, n_unpriced=n_unpriced,
                roi=(units / n_priced * 100 if n_priced else None),
                units_staked=round(u_st, 2), roi_staked=(round(u_st / risk_st * 100, 1) if risk_st else None),
                max_dd=round(max_dd, 2), cur_dd=round(peak - cum, 2), yield_pct=(units / n_priced * 100 if n_priced else None),
                clv_avg=(round(sum(clvs) / len(clvs), 2) if clvs else None), clv_n=len(clvs),
                clv_beat=(round(100 * sum(1 for v in clvs if v > 0) / len(clvs), 1) if clvs else None),
                backfilled=sum(1 for r in rows if r["source"] != "live"), since=since)

def clv_of(r):
    """CLV (pp contra el cierre sin vig de Pinnacle) guardado en la fila; None si no hay dato."""
    v = (r or {}).get("clv")
    return float(v) if v is not None else None

def clv_pct(open_odds, close_odds):
    """CLV en %: (dec_apertura / dec_cierre - 1) * 100. Positivo si la cuota de cierre se acortó (el mercado se movió a favor)."""
    try:
        if open_odds is None or close_odds is None: return None
        do, dc = am_to_dec(int(open_odds)), am_to_dec(int(close_odds))
        if not do or not dc: return None
        return (do / dc - 1.0) * 100.0
    except Exception:
        return None

# ------------------------------------------------------------------ récord por día (pt92u): días en hora de CDMX (UTC-6 fijo, México sin horario de verano)
CDMX_OFF = -6 * 3600
_DAY_SQL = f"date(start_ts + ({CDMX_OFF}), 'unixepoch')"

def cdmx_date(ts=None):
    return time.strftime("%Y-%m-%d", time.gmtime((ts if ts is not None else time.time()) + CDMX_OFF))

def _agg(rows):
    W = L = P = 0.0; u = 0.0; npr = 0; pend = void = 0; clvs = []
    for r in rows:
        s = r["status"]
        if s == "GANADO": W += 1
        elif s == "PERDIDO": L += 1
        elif s == "PUSH": P += 1
        elif s == "MEDIO_GANADO": W += .5; P += .5
        elif s == "MEDIO_PERDIDO": L += .5; P += .5
        elif s == "PENDIENTE": pend += 1
        elif s == "ANULADO": void += 1
        if s in DONE and r.get("odds") is not None and r.get("units") is not None: u += r["units"]; npr += 1
        if s in DONE:
            v = r.get("clv")
            if v is not None: clvs.append(v)
    return dict(W=W, L=L, P=P, pending=pend, void=void, n=len(rows), units=round(u, 2), n_priced=npr,
                win_pct=(W / (W + L) * 100 if W + L else None), roi=(u / npr * 100 if npr else None),
                clv_avg=(round(sum(clvs) / len(clvs), 2) if clvs else None), clv_n=len(clvs))

def days(sport=None, typ=None):
    """Lista de días con picks: [{date, W, L, P, pending, void, units, ...}] (más reciente primero)."""
    w, a = ["1=1"], []
    if sport: w.append("sport=?"); a.append(sport)
    if typ in ("main", "suggestion"): w.append("type=?"); a.append(typ)
    by = {}
    for r in _rows(f"SELECT {_DAY_SQL} AS d, status, units, odds, open_odds, clv FROM picks WHERE {' AND '.join(w)}", tuple(a)):
        by.setdefault(r["d"], []).append(r)
    return [dict(date=d, **_agg(rs)) for d, rs in sorted(by.items(), reverse=True)]

def day(date):
    """Todos los picks (cualquier estado) cuyo juego es en `date` (YYYY-MM-DD, CDMX) + resumen total y por deporte."""
    rows = _rows("SELECT p.*, (SELECT logo FROM team_logos t WHERE t.league=p.league AND t.team_id=p.home_id) AS home_logo, "
                 "(SELECT logo FROM team_logos t WHERE t.league=p.league AND t.team_id=p.away_id) AS away_logo "
                 f"FROM picks p WHERE {_DAY_SQL}=? ORDER BY start_ts, eid, (type='main') DESC, id", (date,))
    if any(r["status"] == "PENDIENTE" for r in rows):      # el registro no cambia; sólo se dice cómo está hoy cada pick abierto
        from . import revision as RV
        est = RV.ultimos()
        for r in rows:
            e = est.get(r["id"]) if r["status"] == "PENDIENTE" else None
            if e: r["estado"], r["estado_motivo"] = e["estado"], e["motivo"]
    sp = {}
    for r in rows: sp.setdefault(r["sport"], []).append(r)
    return dict(summary=_agg(rows), by_sport={k: _agg(v) for k, v in sp.items()}, picks=rows)


def pending_mismatches(now=None, since_ts=None, only_open=True, date=None):
    """Delegado a consistency: pendientes que no coinciden con la predicción guardada."""
    from . import consistency as C
    return C.pending_mismatches(now=now, since_ts=since_ts, only_open=only_open, date=date)

GOALIE_RETIRE_H = 3   # ventana antes del inicio en la que se revisa el portero


def _goalies(c, league, eid, team_id, ts=None):
    """Porteros de la foto de alineación vigente en `ts` (o la última). None si no hay foto."""
    try:
        if ts is None:
            r = c.execute("SELECT players FROM lineup_snap WHERE league=? AND eid=? AND team_id=? ORDER BY ts DESC LIMIT 1",
                          (league, str(eid), str(team_id))).fetchone()
        else:
            r = c.execute("SELECT players FROM lineup_snap WHERE league=? AND eid=? AND team_id=? AND ts<=? ORDER BY ts DESC LIMIT 1",
                          (league, str(eid), str(team_id), int(ts))).fetchone() or \
                c.execute("SELECT players FROM lineup_snap WHERE league=? AND eid=? AND team_id=? ORDER BY ts LIMIT 1",
                          (league, str(eid), str(team_id))).fetchone()
    except Exception:
        return None
    if not r: return None
    import json
    pl = [p for p in json.loads(r[0] or "[]") if (p.get("pos") or "G") == "G"]
    return {p["id"]: p.get("name") for p in pl} or None


def retire_goalie_changes(now=None):
    """NHL: si ANTES del inicio cambia el portero titular de cualquiera de los dos equipos respecto al que había cuando se
    dio el pick, el pick se RETIRA (ANULADO, no cuenta). Autopsia 17-dic: picks con el portero cambiado van 13-21 (−13u);
    la premisa del pick ya no existe. Sólo antes del inicio: nunca se toca un pick con el juego empezado."""
    now = int(now or time.time())
    out = []
    with history._lock:
        c = _c()
        if c is None: return out
        rows = c.execute("SELECT id, league, eid, home_id, away_id, created_at, label FROM picks WHERE league='nhl' AND status='PENDIENTE' "
                         "AND start_ts>? AND start_ts<=?", (now, now + GOALIE_RETIRE_H * 3600)).fetchall()
        for pid, lg, eid, hid, aid, created, label in rows:
            for tid in (hid, aid):
                if not tid: continue
                before, cur = _goalies(c, lg, eid, tid, created), _goalies(c, lg, eid, tid)
                if before and cur and set(before) != set(cur):
                    note = (f"Retirado antes del inicio: cambió el portero ({', '.join(before.values())} → {', '.join(cur.values())}); "
                            "la premisa del pick ya no existe")
                    c.execute("UPDATE picks SET status='ANULADO', state='RETIRADO', updated_at=?, note=? WHERE id=?", (now, note, pid))
                    out.append(dict(id=pid, label=label, note=note))
                    break
        c.commit()
    return out
