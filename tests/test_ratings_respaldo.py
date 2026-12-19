"""Si el calendario por equipo llega sin partidos (Serie A / Ligue 1 en el build del 19-dic), se usan los marcadores diarios."""
import asyncio
from server import ratings as R


def _ev(i, h, a, hs, as_):
    return dict(id=str(i), date=f"2026-12-{10 + i % 9:02d}T20:00Z", seasonType=dict(type=1),
                competitions=[dict(status=dict(type=dict(completed=True)), competitors=[
                    dict(homeAway="home", score=str(hs), team=dict(id=h, displayName="H" + h)),
                    dict(homeAway="away", score=str(as_), team=dict(id=a, displayName="A" + a))])])


def test_respaldo_por_marcadores_diarios(monkeypatch):
    teams = [str(i) for i in range(1, 11)]
    async def fake(url, ttl=0, params=None, headers=None):
        if url.endswith("/teams"):
            return dict(sports=[dict(leagues=[dict(teams=[dict(team=dict(id=t, displayName="T" + t)) for t in teams])])])
        if "/schedule" in url:
            return dict(events=[])                                  # calendario vacío (el fallo real)
        if url.endswith("/scoreboard"):
            n = int(params["dates"][-2:])
            return dict(events=[_ev(n * 10 + k, teams[k], teams[9 - k], 2, 1) for k in range(5)])
        return None
    monkeypatch.setattr(R, "get_json", fake)
    r = asyncio.run(R.build("ita.1"))
    assert r["n_games"] >= 100 and R.BUILD_LOG["ita.1"]["fuente"] == "marcadores diarios"
