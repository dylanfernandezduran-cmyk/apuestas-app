"""RotoWire (páginas públicas): alineaciones confirmadas/esperadas, jugadores en duda con % de jugar, porteros NHL, árbitros NBA,
abridores MLB, minutos proyectados NBA (gratis sólo para el visitante) y el feed de noticias por jugador de cada deporte.
RotoWire publica en minutos lo que reportan los periodistas de cada equipo (lo mismo que los «insiders» en redes)."""
import html as _html, json, re
from datetime import datetime
from . import fetch_parsed

BASE = "https://www.rotowire.com"
LINEUP_URL = {
    "nba": f"{BASE}/basketball/nba-lineups.php",
    "nhl": f"{BASE}/hockey/nhl-lineups.php",
    "mlb": f"{BASE}/baseball/daily-lineups.php",
    "eng.1": f"{BASE}/soccer/lineups.php?league=EPL", "esp.1": f"{BASE}/soccer/lineups.php?league=LIGA",
    "ita.1": f"{BASE}/soccer/lineups.php?league=SERI", "ger.1": f"{BASE}/soccer/lineups.php?league=BUND",
    "fra.1": f"{BASE}/soccer/lineups.php?league=FRAN", "mex.1": f"{BASE}/soccer/lineups.php?league=LMX",
    "usa.1": f"{BASE}/soccer/lineups.php?league=MLS", "uefa.champions": f"{BASE}/soccer/lineups.php?league=UCL",
}
NEWS_URL = {"nba": "basketball", "nfl": "football", "nhl": "hockey", "mlb": "baseball", "soccer": "soccer"}
INJ_ES = {"out": "Baja", "ofs": "Baja (temporada)", "ques": "Duda", "questionable": "Duda", "doubt": "Muy dudoso", "doubtful": "Muy dudoso",
          "gtd": "Decisión de último minuto", "prob": "Probable", "probable": "Probable", "susp": "Suspendido", "sus": "Suspendido", "il": "Lista de lesionados",
          "ir": "Reserva de lesionados", "dtd": "Día a día"}


def _txt(s):
    return re.sub(r"\s+", " ", _html.unescape(re.sub(r"<[^>]+>", " ", s or ""))).strip()


def inj_bucket(tag, pct=None):
    """'out' (no juega) · 'doubt' (en duda) · 'prob' · None. Usa la etiqueta y, si existe, el % de jugar de RotoWire."""
    t = (tag or "").strip().lower()
    if t in ("out", "ofs", "susp", "sus", "il", "ir", "inactive") or t.startswith(("ir-", "il-", "il1", "il6", "il7", "il10", "il15", "il60")) or (pct is not None and pct <= 0 and t):
        return "out"
    if t in ("ques", "questionable", "doubt", "doubtful", "gtd", "dtd") or (pct is not None and 0 < pct < 75):
        return "doubt"
    if t in ("prob", "probable"):
        return "prob"
    return None


def _player(li):
    a = re.search(r'<a[^>]*title="([^"]+)"[^>]*href="([^"]*)"', li) or re.search(r'<a[^>]*href="([^"]*)"[^>]*>([^<]+)</a>', li)
    if not a:
        return None
    if 'title="' in a.group(0):
        name, href = _html.unescape(a.group(1)), a.group(2)
    else:
        href, name = a.group(1), _html.unescape(a.group(2))
    pos = re.search(r'class="lineup__pos[^"]*"[^>]*>([^<]*)<', li)
    inj = re.search(r'class="lineup__inj">([^<]*)<', li)
    pct = re.search(r"is-pct-play-(\d+)", li)
    rid = re.search(r"-(\d+)$", href or "")
    tag = inj.group(1).strip() if inj else None
    p = dict(name=name.strip(), pos=(pos.group(1).strip() if pos else None), rw_id=(rid.group(1) if rid else None),
             inj=tag, pct=(int(pct.group(1)) if pct else None))
    p["bucket"] = inj_bucket(tag, p["pct"] if tag else None)
    if tag:
        p["inj_es"] = INJ_ES.get(tag.lower(), tag)
    return p


def _side(ul, family):
    st = re.search(r'class="lineup__status[^"]*is-([a-z]+)"', ul)
    status = st.group(1) if st else None                  # confirmed | expected | ...
    hl = re.search(r'class="lineup__player-highlight[^"]*".*?<a[^>]*>([^<]+)</a>(.*?)</li>', ul, re.S)
    lead = None
    if hl:
        conf = re.search(r'class="[^"]*is-(confirmed|expected|likely|unconfirmed)[^"]*"', hl.group(2))
        stats = _txt(re.search(r'lineup__player-highlight-stats[^>]*>(.*?)</div>', hl.group(2), re.S).group(1)) if 'highlight-stats' in hl.group(2) else None
        lead = dict(name=_html.unescape(hl.group(1)).strip(), status=(conf.group(1) if conf else None), stats=stats)
    parts = re.split(r'<li class="lineup__title[^"]*">', ul)
    starters, mnp = [], []
    for li in re.findall(r'<li class="lineup__player(?:"| [^"]*").*?</li>', parts[0], re.S):
        p = _player(li)
        if p: starters.append(p)
    for chunk in parts[1:]:
        title = _txt(chunk.split("</li>", 1)[0]).upper()
        for li in re.findall(r'<li class="lineup__player(?:"| [^"]*").*?</li>', chunk, re.S):
            p = _player(li)
            if not p: continue
            if "NOT PLAY" in title or "INJ" in title or p.get("inj"):
                mnp.append(p)
            elif family in ("hockey",):
                starters.append(p)
    # fútbol y MLB marcan la baja dentro del 11/orden: se separan
    for p in list(starters):
        if p.get("bucket") == "out" and family == "soccer":
            mnp.append(p)
    seen, uniq = set(), []
    for p in mnp:
        if p["name"] in seen: continue
        seen.add(p["name"]); uniq.append(p)
    return dict(status=status, lead=lead, starters=starters, may_not_play=uniq)


def parse_lineups(text, family):
    """HTML de una página de alineaciones de RotoWire -> lista de juegos."""
    out = []
    blocks = re.split(r'<div class="lineup is-', text)[1:]
    for b in blocks:
        b = b.split('<div class="lineup is-', 1)[0]
        if "lineup__list" not in b:
            continue
        b = re.sub(r"<svg.*?</svg>", "", b, flags=re.S)
        tm = re.search(r'class="lineup__time">([^<]*)<', b)
        abbr = re.findall(r'class="lineup__team is-(home|visit)".*?class="lineup__abbr">([^<]*)<', b, re.S)
        names = re.findall(r'class="lineup__mteam is-(home|visit)[^"]*">\s*([^<]+?)\s*<', b, re.S)
        g = dict(time=(tm.group(1).strip() if tm else None), home={}, away={})
        for ha, ab in abbr:
            g["home" if ha == "home" else "away"]["abbr"] = ab.strip()
        for ha, nm in names:
            g["home" if ha == "home" else "away"]["name"] = _html.unescape(nm).strip()
        for ha in ("visit", "home"):
            m = re.search(r'<ul class="lineup__list is-%s">(.*?)</ul>' % ha, b, re.S)
            if m:
                g["home" if ha == "home" else "away"].update(_side(m.group(1), family))
        refs = re.search(r'class="lineup__umpire">(.*?)</div>', b, re.S)
        if refs:
            r = _txt(refs.group(1)).replace("Referees:", "").replace("Umpire:", "").strip(" ,")
            if r: g["officials"] = [x.strip() for x in r.split(",") if x.strip()]
        wx = re.search(r'class="lineup__weather[^"]*">(.*?)</div>\s*</div>', b, re.S)
        if wx:
            w = _txt(wx.group(1))
            if w: g["weather"] = w[:140]
        if g["home"].get("name") or g["home"].get("abbr"):
            out.append(g)
    return out


_MONTHS = {m: i for i, m in enumerate(["january", "february", "march", "april", "may", "june", "july", "august", "september", "october", "november", "december"], 1)}


def parse_news(text):
    """Feed de noticias por jugador -> [dict(player, team, team_abbr, pos, headline, news, date)] (más reciente primero)."""
    out = []
    for b in text.split('<div class="news-update">')[1:]:
        pl = re.search(r'news-update__player-link"[^>]*>([^<]+)<', b)
        hd = re.search(r'news-update__headline"[^>]*>([^<]+)<', b)
        nw = re.search(r'news-update__news">(.*?)</div>', b, re.S)
        if not (pl and nw):
            continue
        logo = re.search(r'news-update__logo"[^>]*alt="([^"]*)"', b)
        meta = re.search(r'news-update__meta"><div>(?:<b[^>]*>([^<]*)</b>)?([^<]*)<', b)
        ts = re.search(r'news-update__timestamp">([^<]*)<', b)
        out.append(dict(player=_html.unescape(pl.group(1)).strip(), headline=(_html.unescape(hd.group(1)).strip() if hd else None),
                        news=_txt(nw.group(1))[:400], team_abbr=(logo.group(1) if logo else None),
                        pos=(meta.group(1) if meta else None), team=(_html.unescape(meta.group(2)).strip() if meta else None),
                        date=(ts.group(1).strip() if ts else None)))
    return out


def news_date(s):
    try:
        mo, d, y = re.match(r"([A-Za-z]+) (\d+), (\d{4})", s or "").groups()
        return datetime(int(y), _MONTHS[mo.lower()], int(d)).date()
    except Exception:
        return None


async def lineups(league, family):
    url = LINEUP_URL.get(league)
    if not url:
        return None
    return await fetch_parsed(url, lambda t: parse_lineups(t, family), ttl=420)


async def news(sport_key):
    seg = NEWS_URL.get(sport_key)
    if not seg:
        return None
    return await fetch_parsed(f"{BASE}/{seg}/news.php", parse_news, ttl=420)


def parse_minutes(text):
    try:
        d = json.loads(text)
    except Exception:
        return None
    if not isinstance(d, list):
        return None
    return [dict(name=x.get("name"), proj=x.get("proj"), avg=x.get("avg"), lo=x.get("min"), hi=x.get("max"), inj=x.get("inj"), role=x.get("lineup"))
            for x in d if x.get("name")]


async def nba_minutes(team_abbr):
    """Minutos proyectados (RotoWire los da gratis sólo para el visitante; para el local devuelve error -> None)."""
    if not team_abbr:
        return None
    return await fetch_parsed(f"{BASE}/basketball/ajax/get-projected-minutes.php?team={team_abbr}", parse_minutes, ttl=900)
