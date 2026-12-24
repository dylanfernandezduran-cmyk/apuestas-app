# Auditoría independiente de cierre · 24-dic-2026

Versión auditada: `main` fc06179 (PR #111, shell-v155). Base de datos: copia de producción del 24-dic 16:07 CDMX. Todo lo que dice «producción» se midió
en la app publicada, no en el código. WebKit de Playwright es el motor de Safari; **no se probó en un iPhone físico**.

**Pruebas que pasan no significan capacidad de predecir.** El historial sigue perdiendo (ROI −4.23 % en 1,162 pronósticos con precio), ningún modelo propio
supera a Pinnacle y hoy hay 0 picks aprobados.

## Matriz

| Funcionalidad | Estado real | Archivo responsable | Evidencia | Prueba ejecutada | Error detectado | Corrección aplicada | PR | Estado en producción | Limitación pendiente |
|---|---|---|---|---|---|---|---|---|---|
| PR integrados y desplegados | Completa | `pages.yml`, `scripts/build_static.py` | 107 PR son ancestros de `main`; 33 archivos publicados idénticos | Comparación byte a byte con el sitio | Ninguno | — | #1–#111 | Desplegado | — |
| Fallo de pruebas del #110 | Resuelto | `tests/test_alineacion.py` | Comparaba decimales exactos (diferencia 4e-15 según el orden) | 60 corridas: 0 fallos (antes 6 de 60) | Prueba inestable, no la app | Comparación con tolerancia | #110 | No aplica | — |
| Pantallas (46) | Completa | `static/*.js` | 0 errores de JS, 0 desbordes | 8 combinaciones de iPhone, iPad, Safari, Android, Chrome y Firefox | Métricas decía «mejor» que Pinnacle sin evidencia | Sólo si el intervalo de 95 % por partido no toca el cero | este | Tras este PR | iPhone físico sin probar |
| Botones, filtros y menús | Completa | `static/pizarra.js`, `props.js` | 273–277 controles pulsados por pasada | `botones.py` en iPhone y escritorio | «Copiar» decía «Copiado» aunque fallara; «20» pedía un archivo inexistente | Copia con respaldo y aviso real; no pide lo que no existe | este | Tras este PR | — |
| Enlaces del récord a partidos viejos | Corregida | `static/app.js` `gameRecord` | Terminaban en «Sin datos… Reintentar» | Clic desde el récord del 13-dic | Callejón sin salida | Enseña marcador y picks registrados | este | Tras este PR | El análisis completo sólo se publica cerca del partido |
| Recarga sola al abrir el asistente | Corregida | `static/version.js` | A los 8 s la página se recargaba y borraba la pregunta | Reproducido en producción; 5 casos de regresión | Comparaba también los módulos cargados después | Sólo mira si falta un script; nunca recarga mientras escribes | este | Tras este PR | — |
| Modo claro, oscuro y automático; Liquid Glass | Completa | `static/ds.css` | 92 capturas; misma barra y mismas tarjetas | Barrido por tema | Ninguno | — | #100–#103 | Verificado | Firefox usa desenfoque simple |
| PWA | Parcial | `static/sw.js`, `manifest` | Se instala y abre a pantalla completa | `pwa.py` | Ninguno | — | — | Verificado | La versión publicada no abre sin conexión |
| NRNM Intelligence | Completa | `static/ia/*` | 78 preguntas de auditoría y 60 nuevas; 951 cifras rastreadas a su dato: 0 inventadas | `tests/ia/comparar.py`: 0 equivocadas en 221 | «¿Debo apostar en X?» no daba el estado central; 1.95 se calculaba como −105 | Siempre da el estado; decimal exacto; mercados por mitad y equipo | este | Tras este PR | No tiene herramienta de rachas |
| Récord que cita el asistente | Corregida | `static/ia/herramientas_datos.js` | Decía «Todos los picks» y excluía 334 inclinaciones | Comparación con la base | Etiqueta engañosa | Nombre correcto y también la cifra completa | este | Tras este PR | — |
| Fuentes, cuotas y equipos | Parcial | `server/market.py`, `cuotas_ext.py` | 51 partidos contra ESPN: 0 diferencias; 34 cuotas de DraftKings: 0 invertidas | `fuentes.py`, `dk.py`, `jug.py` | 5 de 10 proveedores caídos (llave o cupo) | Pendiente (ver motor NBA) | — | 5 de 10 activos | Pinnacle sale de una API sin documentar |
| Retraso real | Completa | `pages.yml` | Recolección → publicado: mediana 2.2 min; entre publicaciones: 12.3 (p95 13.4) | 99 corridas | Los 12–15 min son la espera programada (545 s) | Ninguna: es el diseño gratuito | — | 99 de 99 buenas | Edad máxima ≈ 17 min |
| Estados centrales | Completa | `server/contrato.py`, `revision.py` | 0 APROBADO, 8 ESPERAR, 0 PASS, 16 INVALIDADO | Recalculados uno por uno | Ninguno en el contrato | — | #109–#111 | Verificado | — |
| Pantallas que ignoraban el contrato | Corregida | `server/precios.py`, `escaner.py`, `alertas.py`, `pizarra.js` | «Mejores precios» usaba 5 %, 2 h y sin cuota mínima; Avisos y las alertas anunciaban lo que estaba en ESPERAR | Regresiones nuevas | 4 salidas con reglas propias | Usan las constantes del contrato; sólo se avisa lo APROBADO | este | Tras este PR | — |
| Lineup Impact Engine | Experimental | `server/alineacion.py` | 272 predicciones, 107 calificadas, 0 después del inicio | Con y sin cada ausente | Ninguno | — | #104, #105 | Verificado | Sin ventaja demostrada; la probabilidad oficial es Pinnacle |
| Jalen Suggs y Franz Wagner | Auditado | `server/prop_auditoria.py` | Wagner fuera desde el 13-dic. Sin él: 29.7 min, 17.0 pts, 5.3 ast; con él: 28.5, 14.6 y 4.5 | Base de producción | Pick #1766 perdido: el rol sí cambia | Ninguna sobre el registro | #104 | Verificado | Intervalos anchos |
| Causas posteriores | Completa | `server/prop_auditoria.py` | Con datos futuros corrompidos a propósito, 0 de 191 proyecciones cambiaron | `fuga.py` | Ninguno | — | #105 | Verificado | — |
| Liquidaciones | Corregida | `server/grading.py` | 1,213 picks, 268 props y 153 extras liquidados aparte | `liq.py`, `liq2.py` | NHL en penales: descontaba el gol del ganador del total; las casas lo cuentan | Se usa el marcador final | este | Tras este PR | **#304477** quedó PERDIDO y debió ser GANADO (+1.08 u). No se reescribió |
| Métricas y CLV | Completa | `server/metricas.py` | ROI −4.23 % y Wilson recalculados iguales; 78 correcciones de CLV con su original | `grupos.py` | Ninguno en las cifras | — | #111 | Verificado | 274 y 111 son una foto; al calificar más cambian |
| Exclusión de BetMGM | Justificada | `server/contrato.py` | Lados invertidos en 51 de 344 partidos de NHL; otras casas, 0 a 3 | Contra el resto de las casas | Fuente cruzada | Excluida | #109 | Verificado | Volver a medir si cambia la fuente |
| Respaldos y restauración | Completa | `server/almacen.py`, `scripts/diario.sh` | Huella e integridad correctas; restaurado en 7 s; 0 filas perdidas | Restauración real y simulación de la compactación | Ninguno | — | #71, #111 | Verificado | — |
| Alertas repetidas | Corregida | `scripts/alerta.sh`, `evaluacion.py` | 59 comentarios iguales en el issue #108 | `gh` simulado | Un comentario por corrida | Uno cada 6 h; una revisión por modelo | este | Tras este PR | — |
| Datos de la PC del usuario | Corregida | `lan.json`, `build_static.py` | El nombre y la IP local salían en la página pública | Búsqueda en todo el repo | Fuga de datos personales | Fuera del repo y de la página, con prueba | este | Tras este PR | Siguen en el historial de git |
| GitHub Actions | Corregida | `.github/workflows/*` | checkout v7, setup-python v7, upload-artifact v7, Pages v5 | Prueba de versiones mínimas | Acciones en Node 20 | Versiones con Node 24 | este | Tras este PR | — |
| Vigilancia de la app publicada | Nueva | `tests/e2e_produccion.py`, `vigia.yml` | Detecta en producción la recarga sola y la fuga | iPhone (WebKit) y escritorio, 36 pantallas | Ninguna prueba abría producción | Revisión diaria gratuita | este | Tras este PR | — |
| Registro de jugadores de fútbol | Sin ejecutar | `server/futbol_jugadores.py` | `fj_preds` tiene 0 filas | Ruta completa en una copia | Se daba por hecho | Registro de tareas corregido | — | Empieza con los partidos del 26-dic | Sin datos todavía |
| 210 tareas | Revisadas | `docs/registro_tareas.md` | 125 completas, 63 experimentales, 13 parciales, 9 descartadas | Columna «Comprobado el 24-dic» | T124 seguía en 0 % | Actualizado | este | — | «Completa» no es «rentable» |

## Lo que decide el usuario

1. **#304477** (Over 6.5, Sharks 4–3 Knights en penales): corregirlo subiría el ROI de −4.23 % a ≈ −4.05 %. No se tocó porque la regla es no alterar el historial.
2. **Pinnacle** se lee de una API pública sin documentar, con la llave de invitado de su propio sitio (`server/market.py`). Roza la regla de «sólo fuentes autorizadas» y toda la app depende de ella.

## Reglas de penales en NHL

«The shootout adds one goal to the winner» (Action Network, *NHL betting rules: overtimes and shootouts*). Aplica al total del partido; en el total por equipo la regla cambia de casa a casa.
