"""Genera server/datos/oddspapi_mercados_v1.json desde la respuesta real de GET /v4/markets (23 MB) — sólo los mercados que
NRNM compara: partido completo (incl. tiempo extra = «result»; tiempo regular = «fulltime») en fútbol, NBA, MLB, NFL y NHL.
Uso: python scripts/oddspapi_catalogo.py markets.json"""
import json, sys
SPORTS = {10: "futbol", 11: "nba", 13: "mlb", 14: "nfl", 15: "nhl"}
TYPES = {"moneyline", "1x2", "spreads", "totals", "teamtotals-team1", "teamtotals-team2", "bothteamsscore", "doublechance", "drawnobet"}
PERIODS = {"result", "fulltime"}
src = json.load(open(sys.argv[1]))
out = {}
for m in src:
    if m["sportId"] not in SPORTS or m["period"] not in PERIODS: continue
    t = m["marketType"]
    if not (t in TYPES or (m.get("playerProp") and t.startswith("playertotals-"))): continue
    out[str(m["marketId"])] = [SPORTS[m["sportId"]], t, m["period"], m.get("handicap"), {str(o["outcomeId"]): o["outcomeName"] for o in m["outcomes"]}]
json.dump(dict(fuente="OddsPapi GET /v4/markets (25-dic-2026)", mercados=out), open("server/datos/oddspapi_mercados_v1.json", "w"), separators=(",", ":"), ensure_ascii=False)
print(len(out))
