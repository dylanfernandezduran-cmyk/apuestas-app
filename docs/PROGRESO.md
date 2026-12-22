# Progreso de NRNM — archivo para retomar sin repetir trabajo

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
