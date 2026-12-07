"""Fuentes especializadas fuera de ESPN (RotoWire, DailyFaceoff, CBS Sports, Pinnacle props).
Todas son páginas o endpoints públicos (sin cuenta, sin llave). Se guarda en caché el RESULTADO ya interpretado (no el HTML),
para no inflar el caché persistente. Si una fuente falla se devuelve None y la app sigue con lo demás: nunca se inventa un dato."""
import time
from ..cache import fetch_bytes, _store, _key

UA = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124 Safari/537.36",
      "Accept": "text/html,application/xhtml+xml,application/json;q=0.9,*/*;q=0.8", "Accept-Language": "en-US,en;q=0.9"}
STATUS = {}   # url -> dict(ok, ts, n) para el panel de fuentes


async def fetch_parsed(url, parser, ttl=600, headers=None):
    """Descarga `url`, la interpreta con `parser(texto)` y guarda el resultado `ttl` segundos. None si falla (o el último bueno)."""
    k = _key(url, {"_parsed": "1"})
    ent = _store.get(k)
    if ent and time.time() - ent[0] < ttl:
        return ent[1]
    res = None
    try:
        got = await fetch_bytes(url, headers=headers or UA, accept="text/html,application/json,*/*")
        if got:
            res = parser(got[0].decode("utf-8", "replace"))
    except Exception:
        res = None
    if res:
        _store[k] = (time.time(), res)
        STATUS[url] = dict(ok=True, ts=time.time(), n=len(res) if hasattr(res, "__len__") else 1)
        return res
    STATUS[url] = dict(ok=False, ts=time.time(), n=0)
    return ent[1] if ent else None
