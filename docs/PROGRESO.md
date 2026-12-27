# Progreso de NRNM — archivo para retomar sin repetir trabajo

## Auditoría de la evidencia histórica, 24-dic-2026 (noche)
Resultados y límites en `docs/evidencia_senales.md`; pruebas en `lab/README.md`, experimento 32.

- **Señales** (`server/evidencia.py`): se comparan con lo que esperaba Pinnacle, no con 50 %. Cinco clases estadísticas. Hoy ninguna mejora al precio.
- **Vigilancia** (`server/vigilancia.py`): detecta degradación y mide cinco cambios en simulación. Nada se activa solo.
- **Candado:** cambiar una regla de decisión cambia su firma y rompe `tests/test_evidencia.py`. Primero se registra en `CAMBIOS`, se simula y lo aprueba el usuario.
- **Señales guardadas:** cada pick lleva las suyas. Los registros viejos con señales de otro pick se excluyen con `evidencia.propia()`.

**Qué esperar:** los cambios en simulación piden 300 partidos como mínimo; quitar un bloqueo puede tardar meses en demostrarse.

## Auditoría del motor de recomendaciones, 24-dic-2026
Errores, reglas y resultados en `docs/auditoria_motor.md`; pruebas en `lab/README.md`, experimento 31. Versión anterior: etiqueta `antes-auditoria-motor`.

- **Un solo contrato** (`server/contrato.py`) decide en la lista, el reporte, el Simulador y el asistente. Sin Pinnacle, sin otra casa que respalde el precio o con cuota menor a 1.60 no hay recomendación.
- **Cuatro estados** en `server/revision.py`: APROBADO, ESPERAR, PASS, INVALIDADO. Toda lista nueva de picks debe pasar por `revision.candado()`.
- **BetMGM de Action Network (`an75`)** se guarda pero no se usa: trae los lados cambiados.
- **La confianza está desactivada** como señal. Sólo frena cuando faltan datos.

**Qué esperar:** pocos picks, y días sin ninguno. No cambiar umbrales antes de 150 picks calificados con la regla nueva.

## Impacto de alineación en props, 23-dic-2026 (noche)
Auditoría del pick de Jalen Suggs en `docs/auditoria_props_alineacion.md`; pruebas en `lab/README.md`, experimento 29.

- **NBA (`li-v1`).** Minutos y proyección según quién falta. Cumple en 7 de 10 estadísticas usando sólo bajas publicadas 60 minutos antes; robos, tapones y pérdidas no. No le gana a las casas: queda experimental y sin picks.
- **NFL (`nfl-ausencias-v1`).** Sólo acarreos. NHL, fútbol y MLB no cumplieron.
- **Revisión de picks.** El original no cambia; cada revisión se agrega aparte hasta el inicio. Cuatro estados: completo, con reservas, ya no tiene valor, pendiente de reevaluar.
- **Registro de errores.** 189 props de NBA revisados, ningún patrón comprobado.

**Qué esperar:** `li-v1`, `li-v1-act` y `nfl-ausencias-v1` se comparan solos contra Pinnacle en Modelos conforme se califiquen. No cambiar nada antes de 150 casos por versión.

## NRNM Intelligence, 23-dic-2026 (noche)
Reconstrucción de la IA en cuatro PR. Diseño y límites en `docs/ia_auditoria.md`; comparación con la versión anterior en `docs/ia_evaluacion.md`.

| PR | Contenido | Estado |
|---|---|---|
| #100 | Motor propio, 32 herramientas de sólo lectura, 6 modos, banco de 141 preguntas | Integrado |
| #101 | Interfaz nueva, historial, gráficas, botones de análisis según la pantalla; se retiró `static/chat.js` | Integrado y verificado en el sitio |
| #102 | Puente a modelos (`worker/`), agente con verificación, lectura de capturas | Integrado |
| 4/4 | 80 preguntas apartadas, comparación con el chat anterior, mejor comprensión y seguimiento, documentación | Esta ronda |

**Pendiente del dueño:** activar el puente con su cuenta gratuita de Cloudflare (5 minutos, pasos en `worker/README.md`) y poner su dirección pública en `static/ia/config.json`. Después: probar con el modelo real, medir neuronas reales por pregunta y correr las apartadas con el modelo.

## Auditoría y rediseño, 23-dic-2026 (tarde)
- **Correcciones de la auditoría (#97).** Sólo cuentan precios vistos en las últimas 2 h (tabla `seen`); un precio 5 % arriba de la segunda mejor casa queda «por confirmar» y no es valor. Partidos a más de 48 h abren una ficha. Un solo catálogo de casas (`BOOK_NAMES` en `server/market.py`: an71 = BetRivers, an2988 = Fanatics). STEAM exige que Pinnacle se haya movido. The Odds API sin créditos se muestra como «sin cupo».
- **Diseño negro + liquid glass.** `ds.css` §16–17: fondo #000, cuadros de vidrio pintado (sin `backdrop-filter`, para no frenar listas largas) y vidrio real en lo que flota (barra, encabezado, pestañas, chat, ticket). La refracción de la barra sólo existe en Chromium (`lens()` en `ui.js`); Safari usa desenfoque. No se probó en un iPhone físico.
- **Iconos.** `static/iconos.js`: una familia de línea fina en un color; los emojis de textos de la app y del servidor se cambian al pintarse. `tests/test_diseno_negro.py` falla si aparece un emoji sin icono.

## Ronda 23-dic-2026 (PR #90 a #96 — integrados con squash al pasar «NRNM Pruebas»)
- **T107 · fj-bayes-v1 (#90).** El Bayes jerárquico empírico de remates (exp. 27, Gamma–Poisson por posición, hiperparámetros congelados) quedó como versión prospectiva APARTE en `exp_preds` (`server/experimentos.py`). Se registra antes de cada partido de fútbol de las próximas 48 h (detalle del juego) para los jugadores que proyecta el modelo actual, en líneas 0.5/1.5/2.5 y en cualquier línea real de props (con precio de DraftKings si existe); guarda `p_base` = modelo actual `fj-2026-12-22`. Se califica sola con `fut_jp` (`grade_fj_bayes` en `build_static.py`) y aparece en Récord → Métricas («Remates jugador fútbol (Bayes) · fj-bayes-v1», columna «Modelo base»). El modelo actual no cambió.
  - Honesto: `fj_preds` está **vacía en producción** (no han llegado props de remates de fútbol con precio), y no hay precio de Pinnacle para remates por jugador en las fuentes autorizadas: la comparación contra Pinnacle quedará «sin precio» hasta que exista; la comparación útil por ahora es contra el modelo actual y el promedio histórico por línea.
  - **Corrección (#94).** La evaluación agrupa por partido y las revisiones (150/300/600/1200) cuentan jugadores distintos: las 3 líneas de un jugador no son datos independientes. El precio guardado en `fj_preds` es de DraftKings y ya no se presenta como Pinnacle. Las ligas sin historial no se registran. **El −14.3 % del exp. 27 es contra la media móvil: contra el modelo actual, en 118 partidos ya jugados (3,053 jugadores), fj-bayes-v1 salió 1.1 % peor en devianza (IC 95 % −2.0 a −0.3).** Se queda en papel; no hay motivo para cambiar el modelo actual.
- **T125 · SGP Lab con jugadores (#91, corregido en #95).** Patas «anota» y «remata 2+» (4 jugadores por equipo) en Simulación → SGP Lab, marcadas 🧪 EXPERIMENTAL. La dependencia medida (exp. 26) se aplica como **razón de momios** (exp. 28, `lab/sgp_jugador.py`): el lift directo exagera con equipos muy favoritos. Un jugador a la vez con: su equipo gana (o no), su equipo 2+ goles, más/menos de 2.5 goles y sus combinaciones. **Lo no medido no se calcula** (dos jugadores, ambos anotan, empate…): sale «Sin cálculo» y el motivo. «Remata 2+» con «3+ goles» no pasó el criterio: se multiplica y se dice. «Anota» = 0 si las patas exigen que su equipo no anote. Sin EV (no hay precio SGP).
- **Escáner (#92).** Chips de deporte y liga (`.pill` del sistema de diseño) con conteo; `/api/escaner` trae `filtros`. El número de cada chip es lo que se lista al tocarlo, con los demás filtros puestos (#96). Revisado en claro/oscuro, 400 px y escritorio.
- Registro de tareas: T107 85 % (datos futuros), T125 90 % (falta medir dos jugadores a la vez; precios SGP: externa), T193 95 %. `registro_tareas.md` se regeneró desde el `.json`.

### Pendiente después de esta ronda
1. fj-bayes-v1: esperar registros calificados (primer corte a 150 jugadores distintos). Primeros registros: 48 h antes de Leeds–Aston Villa (26-dic-2026). Si alguna vez hay precio de remates por jugador de Pinnacle, guardarlo en `p_ref`.
2. Las patas de jugador del SGP Lab dependen de `fut_jugadores`, que sólo existe para partidos de fútbol de las próximas 48 h (en fechas sin fútbol, como Navidad, no aparecen).
3. T125: medir la relación entre dos jugadores del mismo partido con `fut_jp` (ejecutable) antes de permitir dos patas de jugador.
4. T085 (minutos NBA en una versión nueva) y lo demás de «Pendientes ejecutables» abajo sigue igual.

Última actualización: 22-dic-2026 · rama `fase14-ejecucion` · PR #77 (se apila sobre #72 → #76).

## Estado de integración
| PR | Contenido | Estado |
|---|---|---|
| #71 | Fase 1: almacenamiento, respaldos, integridad, alertas | **Integrado y verificado en producción** (corrida 51051179446) |
| #72 | Fútbol especializado, historial ESPN, numpy | Abierto: el merge desde la sesión lo bloquea un control de seguridad; lo hace el dueño |
| #73 | NBA/NFL cuartos, props nuevas, exp. 18 | Abierto (después de #72) |
| #74 | SGP Lab, tickets sin descuentos | Abierto (después de #73) |
| #75 | Exps. 20-21, métricas | Abierto (después de #74) |
| #76 | Escáner, NRNM Live (doc) | Abierto (después de #75) |
| #77 | Esta ronda (abajo) | Abierto (después de #76) |

Pruebas: `.github/workflows/pruebas.yml` corre la suite completa con dependencias reales en cada push. Rama `fase14-ejecucion`: 439 pasan en GitHub Actions (4 saltadas); localmente 382 + 2 saltadas (httpx sin MockTransport en este entorno, corren en Actions).

## Hecho en esta ronda (#77)
- Pruebas automáticas en Actions; prueba vieja del detalle (fallaba en main desde #65) al día; las de `httpx.MockTransport` corren con el httpx real.
- `server/nflverse.py`: estadística semanal + jugada por jugada de nflverse, una vez al día, en la base (`nfl_jp`).
- `server/experimentos.py`: versiones independientes `nfl-acarreos-v2`, `nfl-tackles-v1`, `nfl-rec-larga-v1`, `nfl-car-larga-v1`, `nfl-pase-largo-v1`, registradas contra Pinnacle (`exp_preds`) y calificadas solas. pm-v1 y pm-td-#70 intactos.
- `server/evaluacion.py`: evaluación automática de todos los modelos y versiones contra promedio histórico (walk-forward), Pinnacle al predecir, Pinnacle al cierre y modelo base; BH; revisiones automáticas a 150/300/600/1200 con aviso (issue + celular). Visible en Récord → Métricas.
- `server/minutos.py`: minutos proyectados de NBA con historia (`nba_min_snap`).
- Cierre de Pinnacle en el detalle de la apuesta; probabilidad en vivo de ESPN (etiquetada, nunca pick).
- Precio de DraftKings del mismo momento guardado en `fj_preds` (jugadores de fútbol) para medir contra el mercado.
- Monte Carlo con incertidumbre de parámetros (χ² según n).
- Métricas: mercados extra por mercado y por periodo.
- Laboratorio: experimentos 18-24 en la página.
- **Exp. 22** (`lab/precio_historico.py`, 13,265 partidos): comparar precios contra Pinnacle NO gana a largo plazo en fútbol (mejor precio de cierre: ROI −1.1 %, IC −4.3 a +2.3; con más EV se pierde más). Momios ≥ 1.60: nada demostrado.
- **Exp. 23** (`lab/ml_gbm.py`, GitHub Actions `lab-ml.yml`): XGBoost, LightGBM y SHAP habilitados gratis; peores que la apertura y el cierre de Pinnacle.
- **Exp. 24** (`lab/suma_equipo.py`): sumar jugadores subestima los remates del equipo ~20 %; la app ahora muestra la media del equipo.

## Motor NBA (24 a 26-dic-2026)
- **Exp. 33:** 24 modelos congelados (`nba-v1`), ninguno le gana al mercado; quedan en laboratorio con registro antes de cada partido (`nba_lab`).
- Reporte oficial de lesiones, efecto de cada ausencia, minutos a 240 y simulador con jugadores: pantalla Más → NBA.
- Fuentes de momios corregidas y dos integraciones listas a falta de llave (`ODDSLINK_API_KEY`, `SPORTSGAMEODDS_API_KEY`).
- En vivo desde el 27-dic (UTC): #120, #121 y #122. Todas las fichas de props se generan (#119 cerrado) y el vigía diario revisa NBA, Casinos y una muestra de fichas.
- Documentos: `docs/nba_motor.md`, `docs/NBA_RESEARCH_AUDIT.md`, `docs/fuentes_momios.md`.

## Registro de las 210 tareas
`docs/registro_tareas.md` (y `.json`): identificador único T001-T210, estado, %, PR, evidencia, qué falta y tipo de pendiente.

## Pendientes ejecutables (siguiente acción exacta)
1. **T085** Alineaciones dentro de modelos NBA/NFL → con `nba_min_snap` acumulado, agregar minutos proyectados como variable en una versión nueva de props NBA (`server/experimentos.py`, clave `nba-min-v1`).
2. **T107** Bayes completo → workflow de Actions con PyMC (como `lab-ml.yml`) para el Poisson-gamma jerárquico del exp. 9.
3. **T117/T118** Córners y tarjetas en el motor → muestrear las binomiales negativas de `esquinas.py` en `montecarlo.soccer` y unirlas al SGP Lab.
4. **T121** Simulación PRA NBA en la app → llevar la cópula de `lab/nba_props.py` (marcar experimental: el modelo NBA pierde contra el mercado).
5. **T122** Yardas por jugador conjuntas → distribución empírica por jugador desde `nfl_jp`.
6. **T125** Dependencia jugador-equipo → medir con `fut_jp` (remates del jugador vs goles del equipo) y habilitar props en el SGP Lab si es estable.
7. **T130** Intervalo de incertidumbre para props y extras → error de calibración por mercado desde `evaluacion.py`.
8. **T157/T158** Ablación sistemática e importancia por permutación en NFL y fútbol → correr en `lab-ml.yml`.
9. **T189** Confirmar Simulación en el sitio → después del merge de #72.

## Pendientes que dependen de datos futuros (ya automatizados)
fj_preds, exp_preds, sim_preds, hándicap de córners y de tarjetas, anotador de TD (#70), récord por periodo y por mercado extra, minutos NBA. La evaluación corre sola en cada actualización y avisa al llegar a cada umbral.

## Bloqueos externos comprobados
Precios en vivo, precios SGP, precios de faltas/remates por equipo/mitades de fútbol/hándicap europeo, stats.nba.com, Understat, FBref/Sofascore (formaciones), suspensiones de fútbol, xA/pases clave: sin fuente gratuita y autorizada.
