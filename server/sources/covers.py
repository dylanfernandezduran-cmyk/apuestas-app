"""Covers: consenso de los concursantes con mejor récord en su concurso de picks («top consensus», sin costo).
Se usa como SEÑAL INFORMATIVA: se muestra y se registra para medir si acierta; no mueve el pick hasta que demuestre ventaja."""
import html as _html, re
from . import fetch_parsed

URL = "https://contests.covers.com/consensus/topconsensus/{lg}/overall"
LEAGUES = {"nba": "nba", "nfl": "nfl", "nhl": "nhl", "mlb": "mlb"}


def _cells(tr):
    return re.findall(r"<td[^>]*>(.*?)</td>", tr, re.S)


def _t(s):
    return re.sub(r"\s+", " ", _html.unescape(re.sub(r"<[^>]+>", " ", s or ""))).strip()


def parse(text):
    out = []
    i = text.find("<table"); j = text.find("</table>", i)
    if i < 0: return out
    for tr in re.findall(r"<tr.*?</tr>", text[i:j], re.S):
        td = _cells(tr)
        if len(td) < 5 or "teamBlock2" not in tr: continue
        names = re.findall(r'title="([^"]+)"[^>]*>\s*([^<]+?)\s*</a>', td[0])
        if len(names) < 2: continue
        pct = [int(x) for x in re.findall(r"(\d+)%", td[2])]
        lines = re.findall(r"[+-]?\d+(?:\.\d+)?|PK", _t(td[3]))
        picks = [int(x) for x in re.findall(r"\d+", _t(td[4]))]
        if len(pct) < 2: continue
        out.append(dict(away=_html.unescape(names[0][0]), away_abbr=names[0][1], home=_html.unescape(names[1][0]), home_abbr=names[1][1],
                        date=_t(td[1]), pct_away=pct[0], pct_home=pct[1], line_away=(lines[0] if lines else None), line_home=(lines[1] if len(lines) > 1 else None),
                        picks_away=(picks[0] if picks else None), picks_home=(picks[1] if len(picks) > 1 else None)))
    return out


async def consensus(league):
    lg = LEAGUES.get(league)
    if not lg: return None
    return await fetch_parsed(URL.format(lg=lg), parse, ttl=900)
