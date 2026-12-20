"""Correcciones de la autopsia del 17-dic (cada pick perdido revisado contra el récord real)."""
import json, time
from server import quality as Q, mercados as MX


def _an(**v):
    return dict(signals=[dict(key=k, verdict=x) for k, x in v.items()])


def test_mercado_en_contra_se_detecta():
    assert Q.market_against(_an(movimiento="en_contra", rlm="a_favor")) == "movimiento"
    assert Q.market_against(_an(movimiento="neutral", rlm="en_contra")) == "rlm"
    assert Q.market_against(_an(movimiento="a_favor", rlm="sin_dato", tendencias="en_contra")) is None   # tendencias no cuenta
    assert Q.market_against(None) is None


def test_segura_no_va_contra_el_mercado(monkeypatch):
    monkeypatch.setattr(Q, "consistent_with_pred", lambda *a, **k: True)
    a = dict(market="ML", side="home", price=-150, p_final=0.62, ev=1.0)
    b = dict(market="ML", side="away", price=-140, p_final=0.60, ev=1.0)
    best = Q.safe_pick([a, b], None, None, against=lambda c: c is a)
    assert best is b
    assert Q.safe_pick([a], None, None, against=lambda c: True) is None


def test_mercados_extra_con_valor_inflado_no_se_publican():
    assert MX.EV_MAX_PUB == 5.0 and MX.EV_MIN < MX.EV_MAX_PUB


def _snap(c, eid, tid, ts, goalie):
    c.execute("CREATE TABLE IF NOT EXISTS lineup_snap(league TEXT, eid TEXT, team_id TEXT, ts INTEGER, status TEXT, players TEXT)")
    c.execute("INSERT INTO lineup_snap VALUES('nhl',?,?,?,?,?)", (eid, tid, ts, "proyectado", json.dumps([dict(id=goalie, name="G" + goalie, pos="G")])))


def _pick(c, eid, start, created):
    c.execute("""INSERT INTO picks(sport,league,eid,start_ts,home,away,home_id,away_id,market,selection,label,odds,type,tier,status,created_at,source)
                 VALUES('nhl','nhl',?,?,'H','A','1','2','ml','home','H ML',-120,'main','valor','PENDIENTE',?,'live')""", (eid, start, created))


def test_nhl_se_retira_si_cambia_el_portero_antes_del_inicio(db):
    from server import history, record
    now = int(time.time())
    with history._lock:
        c = record._c()
        _pick(c, "g1", now + 3600, now - 3600)      # cambió el portero rival -> se retira
        _snap(c, "g1", "1", now - 4000, "10"); _snap(c, "g1", "2", now - 4000, "20"); _snap(c, "g1", "2", now - 60, "21")
        _pick(c, "g2", now + 3600, now - 3600)      # mismo portero -> sigue
        _snap(c, "g2", "1", now - 4000, "30"); _snap(c, "g2", "2", now - 4000, "40")
        _pick(c, "g3", now - 600, now - 9000)       # ya empezó -> nunca se toca
        _snap(c, "g3", "1", now - 9500, "50"); _snap(c, "g3", "1", now - 700, "51")
        c.commit()
    out = record.retire_goalie_changes(now)
    assert [o["label"] for o in out] == ["H ML"] and "G20 → G21" in out[0]["note"]
    with history._lock:
        st = dict(record._c().execute("SELECT eid, status FROM picks").fetchall())
    assert st == {"g1": "ANULADO", "g2": "PENDIENTE", "g3": "PENDIENTE"}
    with history._lock:   # no revive al inicio (sólo CANCELADO revive)
        assert record._c().execute("SELECT state FROM picks WHERE eid='g1'").fetchone()[0] == "RETIRADO"


def test_inclinacion_solo_lado_probable():
    assert Q.lean_probable(dict(p_nv=0.53, p_final=0.45))          # manda el mercado
    assert not Q.lean_probable(dict(p_nv=0.41, p_final=0.56))      # p. ej. Under 2.5 a +140
    assert Q.lean_probable(dict(p_nv=None, p_final=0.5)) and not Q.lean_probable(dict())
