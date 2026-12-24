# NRNM — «No Risk No Money» · instrucciones para Claude Code

App de picks deportivos. Backend Python/FastAPI (`server/`), frontend JS sin framework (`static/`). Cada ~15 min, `.github/workflows/pages.yml` publica una versión estática en GitHub Pages.
La base SQLite vive comprimida (`history.db.gz`) en la rama `estado`. El usuario escribe en español (hora de Ciudad de México): responde en español, corto y directo.

## Reglas fijas (no negociables)
- No inventar datos, cuotas ni resultados. Si falta un dato se muestra «—».
- No modificar modelos congelados ni fórmulas o probabilidades validadas. Los modelos no validados se quedan en simulación (papel).
- La probabilidad oficial de referencia es la de Pinnacle sin margen. No confundir trabajo técnico con capacidad predictiva: ningún modelo propio le ha ganado al mercado todavía.
- No exponer llaves de API en el frontend ni en Pages. Las llaves sólo van como secretos del repo y las agrega el usuario. Nunca uses credenciales que el usuario pegue en el chat.
- No evadir restricciones de acceso (ni Cloudflare ni APIs no documentadas de casas de apuestas). Sólo fuentes autorizadas.
- Presupuesto $0: no contratar servicios. No depender de la computadora del usuario.
- No borrar datos históricos sin respaldo (respaldos diarios en la release `respaldos`).
- No habilitar apuestas automáticas.
- No romper funciones existentes ni el funcionamiento de GitHub Actions.
- No declarar terminada una tarea hecha a medias.

## Flujo de trabajo
- Rama desde `origin/main`. PR con `gh api repos/dylanfernandezduran-cmyk/apuestas-app/pulls` (REST; GraphQL no está disponible).
- El usuario aprobó de forma permanente el merge de cada actualización. Cuando las pruebas de CI (`NRNM Pruebas`) pasan, haz merge con squash y verifica en el sitio publicado.
- No le pidas permiso para cada paso: avanza por tu cuenta.
- Pruebas: `python -m pytest -q tests/ --ignore-glob='tests/e2e*'`. Algunas pruebas necesitan httpx; en CI corren todas.
- Cambios de frontend: sube `?v=` del archivo en `static/index.html` y en `SHELL` de `static/sw.js` (deben coincidir; hay pruebas), y sube la constante `shell-vNNN`.
- En `ui.js` y otros JS, las rutas a imágenes deben ser relativas en el sitio estático (Pages vive bajo `/apuestas-app/`). Usa `window.NRNM_STATIC` para decidir.
- Revisa visualmente en modo claro y oscuro, móvil (400 px) y escritorio, antes de publicar cambios de interfaz.

## Diseño (ver `docs/diseno.md`)
- Sistema de diseño: `static/ds.css` (tokens y Liquid Glass), `static/ui.js` (tema, lente de la barra, Inicio y Más) y `static/iconos.js` (iconos).
- Fondo negro puro por omisión; claro y automático se eligen en «Más». Iconos: una sola familia de línea fina y un solo color. Un emoji escrito en la app o en el servidor se dibuja como icono al pintarse: si usas uno nuevo, agrégalo al mapa `EMO` (hay prueba que lo exige).
- Colores funcionales: verde = positivo, rojo = negativo, azul = información/acción, naranja = advertencia. Fuente del sistema (SF Pro).
- Logo: `static/brand/nrnm_ojo/` (imagen que dio el usuario: emoji 👁️ sobre triángulo blanco). No cambiarlo.

## Mapa rápido
- Experimentos prospectivos: `server/experimentos.py`, tablas `cc_preds`, `pm_preds`, `fj_preds`, `exp_preds`, `sim_preds`. Evaluación automática en `server/evaluacion.py`.
- Alineación en props (exp. 29, experimental, no genera picks): NBA `server/alineacion.py` (motor `li-v1`, tabla `li_box`), `server/impacto.py` (pantalla, revisión de picks en `prop_reeval`, control de calidad); NFL acarreos `server/nfl_ausencias.py`. Coeficientes congelados en `server/datos/*_v1.json`: una versión nueva lleva otro nombre. `/api/alineacion/{nba|nfl}/{eid}`, pantalla en `static/alineacion.js`.
- Errores de props: `server/errores_props.py` (tabla `prop_errores`). Clasifica hechos en ganados y perdidos por igual; no cambies un modelo por un grupo con menos de 30 casos o sin señal estadística.
- Monte Carlo: `server/montecarlo.py`. Escáner: `server/escaner.py`. Métricas: `server/metricas.py`.
- Avance y pendientes: `docs/PROGRESO.md` y `docs/registro_tareas.json`.

## NRNM Intelligence (`static/ia/`, `worker/`)
- El motor propio contesta siempre; el modelo sólo razona sobre sus datos. Toda cifra debe salir de una herramienta o de `calc.js`: no relajes la verificación de `llm.js` para que pase una respuesta.
- Las herramientas son de sólo lectura. Si cambias sus argumentos, corre `node tests/ia/esquemas.cjs` para actualizar `worker/src/herramientas.js`.
- Al cambiar un archivo de `static/ia/`, sube `V` en `ui.js`, `ui.js?v=` en `index.html` y todas las versiones `ia/` de `sw.js`.
- Antes de dar por buena una mejora: `python tests/ia/comparar.py`. No reescribas las preguntas apartadas (`tests/ia/apartadas.py`) para que pasen; si hacen falta más, escribe un grupo nuevo antes de probarlo.
