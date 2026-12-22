"""nflverse en la base (gratis, GitHub releases de nflverse-data): estadística semanal por jugador + jugada por jugada.

Una vez al día (en la corrida del sitio) descarga la temporada en curso y guarda por jugador y partido (tabla nfl_jp):
acarreos, targets, recepciones, yardas, tackles (solos + asistidos), TD y — desde la jugada por jugada — la recepción
más larga, la carrera más larga y el pase completo más largo, más la lista de yardas por jugada (para los modelos de
«más larga»). Con eso corren en la app los modelos del experimento 18 como versiones EXPERIMENTALES independientes
(server/experimentos.py); los modelos congelados de pm_preds no se tocan.
"""
from __future__ import annotations

import csv
import gzip
import io
import json
import time
import urllib.request
from datetime import datetime, timezone

from . import history

STATS = "https://github.com/nflverse/nflverse-data/releases/download/stats_player/stats_player_week_{y}.csv"
PBP = "https://github.com/nflverse/nflverse-data/releases/download/pbp/play_by_play_{y}.csv.gz"
COLS = ("season", "week", "game_id", "player_id", "name", "team", "opp", "position", "carries", "targets", "receptions", "rec_yds", "rush_yds",
        "tackles", "td", "long_rec", "long_rush", "long_pass", "rec_list", "rush_list", "pass_list", "completions", "loaded_at")


def _c():
    c = history._open()
    if c is None: return None
    c.execute(f"CREATE TABLE IF NOT EXISTS nfl_jp({', '.join(COLS)}, PRIMARY KEY(season, game_id, player_id))")
    c.execute("CREATE INDEX IF NOT EXISTS ix_nfl_jp_name ON nfl_jp(name, season, week)")
    c.execute("CREATE TABLE IF NOT EXISTS nfl_meta(k TEXT PRIMARY KEY, v TEXT)")
    return c


def season_now(now=None):
    d = datetime.fromtimestamp(now or time.time(), timezone.utc)
    return d.year if d.month >= 8 else d.year - 1


def _get(url, timeout=120):
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "nrnm"}), timeout=timeout) as r:
        return r.read()


def _f(v):
    try: return float(v)
    except (TypeError, ValueError): return 0.0


def parse(stats_csv, pbp_gz, season):
    """-> lista de filas nfl_jp. pbp_gz puede ser None (sin «más larga»)."""
    longs = {}       # (game_id, player_id) -> dict
    if pbp_gz:
        f = io.TextIOWrapper(gzip.GzipFile(fileobj=io.BytesIO(pbp_gz)), encoding="utf-8")
        for r in csv.DictReader(f):
            g = r.get("game_id"); yd = r.get("yards_gained")
            if not g or yd in (None, "", "NA"): continue
            y = _f(yd)
            if r.get("complete_pass") == "1":
                rid = r.get("receiver_player_id"); pid = r.get("passer_player_id")
                if rid and rid != "NA":
                    d = longs.setdefault((g, rid), {}); d["long_rec"] = max(d.get("long_rec", -99), y); d.setdefault("rec_list", []).append(y)
                if pid and pid != "NA":
                    d = longs.setdefault((g, pid), {}); d["long_pass"] = max(d.get("long_pass", -99), y); d.setdefault("pass_list", []).append(y)
            if r.get("rush_attempt") == "1":
                rid = r.get("rusher_player_id")
                if rid and rid != "NA":
                    d = longs.setdefault((g, rid), {}); d["long_rush"] = max(d.get("long_rush", -99), y); d.setdefault("rush_list", []).append(y)
    now = int(time.time()); out = []
    for r in csv.DictReader(io.StringIO(stats_csv.decode("utf-8") if isinstance(stats_csv, bytes) else stats_csv)):
        if r.get("season_type") not in ("REG", "POST"): continue
        g, pid = r.get("game_id"), r.get("player_id")
        if not g or not pid: continue
        L = longs.get((g, pid), {})
        out.append(dict(season=int(season), week=int(_f(r.get("week"))), game_id=g, player_id=pid, name=r.get("player_display_name") or r.get("player_name"),
                        team=r.get("team"), opp=r.get("opponent_team"), position=r.get("position"), carries=_f(r.get("carries")), targets=_f(r.get("targets")),
                        receptions=_f(r.get("receptions")), rec_yds=_f(r.get("receiving_yards")), rush_yds=_f(r.get("rushing_yards")),
                        tackles=_f(r.get("def_tackles_solo")) + _f(r.get("def_tackle_assists")),
                        td=_f(r.get("rushing_tds")) + _f(r.get("receiving_tds")),
                        long_rec=L.get("long_rec"), long_rush=L.get("long_rush"), long_pass=L.get("long_pass"),
                        rec_list=json.dumps(L.get("rec_list") or []), rush_list=json.dumps(L.get("rush_list") or []),
                        pass_list=json.dumps(L.get("pass_list") or []), completions=_f(r.get("completions")), loaded_at=now))
    return out


def load(now=None, force=False, getter=None, max_age_h=20):
    """Descarga y guarda la temporada en curso si la última carga tiene más de `max_age_h` horas. -> dict."""
    now = int(now or time.time()); y = season_now(now)
    with history._lock:
        c = _c()
        if c is None: return dict(ok=False, motivo="sin base")
        last = c.execute("SELECT v FROM nfl_meta WHERE k=?", (f"last_{y}",)).fetchone()
    if last and not force and now - int(last[0]) < max_age_h * 3600:
        return dict(ok=True, omitido="cargado hace menos de %d h" % max_age_h)
    get = getter or _get
    try:
        stats = get(STATS.format(y=y))
    except Exception as e:
        return dict(ok=False, motivo=f"estadística semanal no disponible: {type(e).__name__}")
    try:
        pbp = get(PBP.format(y=y))
    except Exception:
        pbp = None
    rows = parse(stats, pbp, y)
    with history._lock:
        c = _c()
        c.executemany(f"INSERT OR REPLACE INTO nfl_jp VALUES({', '.join('?' * len(COLS))})", [tuple(r[k] for k in COLS) for r in rows])
        c.execute("INSERT OR REPLACE INTO nfl_meta VALUES(?,?)", (f"last_{y}", str(now)))
        c.commit()
    return dict(ok=True, temporada=y, filas=len(rows), con_jugadas=pbp is not None)
