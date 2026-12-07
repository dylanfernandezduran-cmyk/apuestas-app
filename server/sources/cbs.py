"""CBS Sports: reporte de lesiones por equipo (NFL, NBA, NHL, MLB) con la fecha de la última actualización y el estado en texto.
Segunda fuente independiente de ESPN para cruzar quién juega y quién no."""
import html as _html, re
from . import fetch_parsed

URL = "https://www.cbssports.com/{lg}/injuries/"
LEAGUES = {"nfl", "nba", "nhl", "mlb"}


def _t(s):
    return re.sub(r"\s+", " ", _html.unescape(re.sub(r"<[^>]+>", " ", s or ""))).strip()


def bucket(status):
    s = (status or "").lower()
    if not s: return None
    if any(k in s for k in ("game time decision", "questionable", "doubtful", "day-to-day", "day to day")):
        return "doubt"
    if "probable" in s:
        return "prob"
    if any(k in s for k in ("out", "inactive", "physically unable", "nfi", "pup", "injured reserve", " ir", "suspend", "season", "expected to be out", "il ")) or s.startswith("ir"):
        return "out"
    return None


def parse(text):
    """-> {"ABBR|nombre del equipo": [dict(name, pos, updated, injury, status, bucket)]}"""
    out = {}
    for blk in text.split('class="TableBase-title')[1:]:
        m = re.search(r'/teams/([A-Z0-9]+)/([a-z0-9-]+)/', blk)
        if not m:
            continue
        abbr = m.group(1) + "|" + m.group(2).replace("-", " ")
        rows = []
        for tr in re.findall(r'<tr class="TableBase-bodyTr.*?</tr>', blk, re.S):
            tds = re.findall(r'<td[^>]*>(.*?)</td>', tr, re.S)
            if len(tds) < 5:
                continue
            nm = re.search(r'CellPlayerName--long">.*?<a[^>]*>([^<]+)</a>', tds[0], re.S)
            name = _html.unescape(nm.group(1)).strip() if nm else _t(tds[0])
            st = _t(tds[4])
            rows.append(dict(name=name, pos=_t(tds[1]), updated=_t(tds[2]), injury=_t(tds[3]), status=st, bucket=bucket(st)))
        if rows:
            out.setdefault(abbr, []).extend(rows)
    return out


async def injuries(league):
    if league not in LEAGUES:
        return None
    return await fetch_parsed(URL.format(lg=league), parse, ttl=600)
