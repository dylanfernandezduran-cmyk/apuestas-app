import asyncio
from server import props as P


def test_ventanas_y_mercado():
    vals = [30, 20, 25, 28, 18, 22, 27, 31, 19, 24] + [26] * 10
    w = P._win(vals, 24.5, 5)
    assert w == dict(n=5, avg=24.2, med=25, hit=3, push=0, pct=60)
    assert round(P._nv_over(-110, -110), 3) == 0.5


def test_lectura_sin_pinnacle_no_es_pick(monkeypatch):
    from server import data, playermodel as PM
    async def lg(league): return [dict(id="9", home=dict(abbr="BOS"), away=dict(abbr="NY"))]
    async def mf(*a, **k): return dict(mu=26.0, p_over=0.6)
    monkeypatch.setattr(data, "list_games", lg); monkeypatch.setattr(PM, "model_for", mf)
    log = [dict(opp="NY" if i % 4 == 0 else "MIA", date=f"2026-12-{20 - i:02d}", s={"minutes": str(36 if i < 5 else 30)}) for i in range(20)]
    vals = [30, 20, 25, 28, 18] + [26] * 15
    info = dict(team=dict(abbr="BOS"))
    r = asyncio.run(P.lectura("nba", "9", "1", "pts", info, log, vals, 24.5, dict(kind="ou", over=-110, under=-110)))
    assert r["vs_opp"]["opp"] == "NY" and r["vs_opp"]["n"] == 5
    assert r["minutes"]["diff"] > 0 and r["model"]["p_over"] == 0.6 and r["market"]["p_over"] == 0.5
    assert any("no un pick" in t for t in r["text"])
