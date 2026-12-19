"""Configuración de deportes/ligas. Todas las fuentes son públicas y sin llave."""
ESPN = "https://site.api.espn.com/apis/site/v2/sports"
MLB_API = "https://statsapi.mlb.com/api/v1"

# league key -> dict
LEAGUES = {
    "mlb": dict(path="baseball/mlb", family="baseball", name="MLB", sport="mlb", days=3),
    "nfl": dict(path="football/nfl", family="football", name="NFL", sport="nfl", days=7),
    "nba": dict(path="basketball/nba", family="basketball", name="NBA", sport="nba", days=3),
    "nhl": dict(path="hockey/nhl", family="hockey", name="NHL", sport="nhl", days=3),
    "atp": dict(path="tennis/atp", family="tennis", name="ATP", sport="tenis", days=0),
    "wta": dict(path="tennis/wta", family="tennis", name="WTA", sport="tenis", days=0),
    "mex.1": dict(path="soccer/mex.1", family="soccer", name="Liga MX", sport="futbol", days=7),
    "eng.1": dict(path="soccer/eng.1", family="soccer", name="Premier League", sport="futbol", days=7),
    "esp.1": dict(path="soccer/esp.1", family="soccer", name="LaLiga", sport="futbol", days=7),
    "ita.1": dict(path="soccer/ita.1", family="soccer", name="Serie A", sport="futbol", days=7),
    "ger.1": dict(path="soccer/ger.1", family="soccer", name="Bundesliga", sport="futbol", days=7),
    "uefa.champions": dict(path="soccer/uefa.champions", family="soccer", name="Champions League", sport="futbol", days=7),
    "fra.1": dict(path="soccer/fra.1", family="soccer", name="Ligue 1", sport="futbol", days=7),
    "uefa.europa": dict(path="soccer/uefa.europa", family="soccer", name="Europa League", sport="futbol", days=7),
    "uefa.europa.conf": dict(path="soccer/uefa.europa.conf", family="soccer", name="Conference League", sport="futbol", days=7),
    "usa.1": dict(path="soccer/usa.1", family="soccer", name="MLS", sport="futbol", days=7),
    "fra.coupe_de_france": dict(path="soccer/fra.coupe_de_france", family="soccer", name="Copa de Francia", sport="futbol", days=7, intl=True, cup=True),
    "esp.copa_del_rey": dict(path="soccer/esp.copa_del_rey", family="soccer", name="Copa del Rey", sport="futbol", days=7, intl=True, cup=True),
    "eng.fa": dict(path="soccer/eng.fa", family="soccer", name="FA Cup", sport="futbol", days=7, intl=True, cup=True),
    "eng.league_cup": dict(path="soccer/eng.league_cup", family="soccer", name="Carabao Cup", sport="futbol", days=7, intl=True, cup=True),
    "ita.coppa_italia": dict(path="soccer/ita.coppa_italia", family="soccer", name="Coppa Italia", sport="futbol", days=7, intl=True, cup=True),
    "ger.dfb_pokal": dict(path="soccer/ger.dfb_pokal", family="soccer", name="DFB-Pokal", sport="futbol", days=7, intl=True, cup=True),
    # internaciones (ventana FIFA/UEFA): no estaban en la lista; ESPN slug real, sin The Odds API
    "uefa.nations": dict(path="soccer/uefa.nations", family="soccer", name="Liga de Naciones UEFA", sport="futbol", days=7, intl=True),
    "concacaf.nations.league": dict(path="soccer/concacaf.nations.league", family="soccer", name="Liga de Naciones CONCACAF", sport="futbol", days=7, intl=True),
    "fifa.friendly": dict(path="soccer/fifa.friendly", family="soccer", name="Amistosos internacionales", sport="futbol", days=7, intl=True),
}

SPORTS = [
    dict(key="mlb", name="MLB", emoji="⚾", leagues=["mlb"]),
    dict(key="nfl", name="NFL", emoji="🏈", leagues=["nfl"]),
    dict(key="nba", name="NBA", emoji="🏀", leagues=["nba"]),
    dict(key="nhl", name="NHL", emoji="🏒", leagues=["nhl"]),
    dict(key="tenis", name="Tenis", emoji="🎾", leagues=["atp", "wta"]),
    dict(key="futbol", name="Fútbol", emoji="⚽", leagues=["mex.1", "uefa.nations", "concacaf.nations.league", "fifa.friendly", "eng.1", "esp.1", "ita.1", "ger.1", "fra.1", "uefa.champions", "uefa.europa", "uefa.europa.conf", "usa.1",
                                                          "fra.coupe_de_france", "esp.copa_del_rey", "eng.fa", "eng.league_cup", "ita.coppa_italia", "ger.dfb_pokal"]),
]

# Parámetros del modelo por familia (supuestos a priori, documentados en README)
FAMILY = {
    #            HFA prior, w(HFA), sigma margen, sigma total, k (shrink juegos), n_full
    "football":   dict(hfa=1.8, hfa_w=60, sigma=13.5, tsigma=10.5, k=6,  n_full=8),
    "basketball": dict(hfa=2.3, hfa_w=100, sigma=12.5, tsigma=18.0, k=12, n_full=20),
    "hockey":     dict(hfa=0.20, hfa_w=100, sigma=2.35, tsigma=2.40, k=14, n_full=20),
    "baseball":   dict(hfa=0.25, hfa_w=200, sigma=4.30, tsigma=4.50, k=40, n_full=60),
}
SOCCER = dict(home_prior=1.50, away_prior=1.20, prior_w=10, k=5, n_full=10)
EDGE_PICK = 3.0   # puntos porcentuales para PICK
EDGE_LEAN = 1.0   # puntos porcentuales para lean ligero
MIN_EV_MARGIN = 0.02  # margen de seguridad para "precio máximo"
TZ = "America/Mexico_City"

# Política de publicación (candados). Configurable por variable de entorno.
import os as _os
MIN_PROB = float(_os.environ.get("NRNM_MIN_PROB", "0.50"))      # prob. NRNM mínima para recomendar (debajo: Bloqueado)
AUDIT_PROB = float(_os.environ.get("NRNM_AUDIT_PROB", "0.90"))  # desde aquí: Auditoría especial (no se aprueba solo)
MIN_HIST = int(_os.environ.get("NRNM_MIN_HIST", "30"))          # picks calificados mínimos por deporte+mercado
CAL_OVER_PP = float(_os.environ.get("NRNM_CAL_OVER_PP", "3.0")) # cubeta sobreestimada si real − predicha < −X pp (n ≥ MIN_HIST)
STALE_H = float(_os.environ.get("NRNM_STALE_H", "6"))           # cuota sin refrescar en más de X horas = dato viejo
MIN_DQ = int(_os.environ.get("NRNM_MIN_DQ", "40"))              # calidad de datos mínima

# Precisión (pt-precision, dic-2026). Con el récord real (595 picks) el modelo tuvo PEOR Brier que el precio sin vig del
# mercado en los 5 deportes, así que el mercado sharp (Pinnacle) es la base y el modelo sólo puede moverlo poquito.
MAX_GAP = float(_os.environ.get("NRNM_MAX_GAP", "0.03"))        # el modelo no se aleja más de 3 pp del precio sin vig (antes 20 pp)
EV_PICK = float(_os.environ.get("NRNM_EV_PICK", "2.0"))         # % EV al MEJOR precio entre casas para PICK
EV_LEAN = float(_os.environ.get("NRNM_EV_LEAN", "0.5"))         # % EV para LEAN
PRICE_MIN = int(_os.environ.get("NRNM_PRICE_MIN", "-200"))      # favoritos más caros que esto: bloqueados (récord: −19% ROI)
PRICE_MAX = int(_os.environ.get("NRNM_PRICE_MAX", "150"))       # underdogs más largos que esto: bloqueados (récord: −28% ROI)
BLOCKED = {("nfl", "ML")}                                       # deporte+mercado bloqueados (NFL ML: 4-19 en el récord)
FREEZE = _os.environ.get("NRNM_FREEZE", "1") == "1"            # el pick registrado ya no se invierte, cancela ni cambia de línea/cuota
