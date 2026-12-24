# Criterios de aceptación — Lineup Impact Engine (NBA)

Fijados el 23-dic-2026, **antes** de entrenar o probar cualquier modelo condicionado. No se cambian después de ver resultados.

## Qué se sabía al fijarlos
- El caso que motivó la investigación (Jalen Suggs, Menos de 5.5 asistencias, 23-dic-2026) **no** se usa para elegir variables, ni hiperparámetros, ni umbrales. El partido no está en los datos (terminan el 22-dic).
- La temporada 2026-27 ya se usó como prueba en el experimento 11 con otros modelos (sin ausencias). Aquí es prueba para variables nuevas.
- Sí se miraron los promedios de Suggs con y sin Wagner (parte de la auditoría) antes de escribir esto.

## Datos
- Boxscores y jugada por jugada de SportsDataverse (origen ESPN, licencia CC-BY-4.0), temporadas 2022-23 a 2026-27.
- Quintetos reconstruidos con los cambios de la jugada por jugada.
- Líneas de **apertura** de DraftKings (vía ESPN) de 2026-27. Las líneas finales de ESPN se actualizan en vivo y no se usan.
- Cierre de Pinnacle: sólo lo guardado por la app (20 al 22-dic). Es muestra chica y se reporta como tal.

## División
- Ajuste: 2022-23, 2023-24 y 2024-25. Elección de hiperparámetros: 2025-26. Reajuste con las cuatro. **Prueba única: 2026-27 al 22-dic.**
- Cada predicción usa sólo partidos anteriores.
- **Ausencia** = jugador de la rotación que no aparece en el boxscore o que no jugó por una razón distinta a «decisión del entrenador». Si no jugó por decisión del entrenador, se trata como disponible (antes del partido no se sabía).
- **Limitación:** se supone que la ausencia se conocía antes del inicio. No hay historial gratuito de la hora exacta de cada anuncio.
- Población: jugadores con ≥ 6 partidos previos de ≥ 6 minutos y ≥ 15 minutos esperados.

## Modelos
| Clave | Qué es |
|---|---|
| ACTUAL | El que usa la app hoy (`server/playermodel.py`): ritmo de los últimos 10/20 × minutos recientes, sin compañeros |
| BASE | Ritmo encogido × minutos recientes, binomial negativa con dispersión de liga. Separa la mejora de la distribución de la mejora por alineación |
| AUSENCIAS | BASE × efecto de los compañeros que faltan o regresan |
| MINUTOS | BASE con minutos esperados por un modelo |
| ROL | BASE × desempeño con y sin cada compañero en cancha, encogido, y cambios recientes de rol |
| COMBINADO | Todo lo anterior, con la alineación proyectada (la del partido previo) |
| COMBINADO-C | Lo mismo con la alineación confirmada |
| MERCADO | Apertura de DraftKings sin margen; Pinnacle sin margen donde exista |

## Métricas y decisión
- Principal: log-verosimilitud del conteo observado. Complementarias: MAE, Brier y log loss en la línea real, calibración (ECE), cobertura del intervalo de 80 %.
- IC 95 % por bootstrap pareado **por partido** (2,000 remuestreos). Corrección Benjamini-Hochberg (q = 0.10) por estadística.
- **Mejora por alineación:** el modelo supera a BASE en ≥ 0.5 % de log-verosimilitud con IC que no cruza 0. También se reporta el subgrupo «afectados» (cuarto con mayor cambio de minutos vacantes).
- **Información adicional al mercado:** la mezcla mercado + modelo, ajustada en la primera mitad de la prueba, mejora el log loss del mercado en la segunda mitad con IC totalmente por debajo de 0.
- **Puede generar picks:** las dos anteriores, ROI con IC por encima de 0 y CLV medio > 0.
- Lo que sólo cumpla la primera queda como **experimental**: se muestra como contexto y se registra antes de cada partido. No genera ni bloquea picks por su probabilidad.
- Se reportan también los que fallen.

## Anexo 1 (23-dic-2026, después de la prueba): bajas publicadas a tiempo
Corrección: sí existe un archivo gratuito del reporte oficial de lesiones de la NBA con hora (SportsDataverse, `nba_stats_injury_report`). Se agregó una comprobación sin reajustar nada: usar sólo lo publicado ≥ 60 minutos antes del inicio. **Regla:** una estadística se da por validada sólo si cumple el criterio (≥ 0.5 % con IC > 0) también con esa información. Esto sólo puede quitar estadísticas, no agregar.

La prueba principal dejó fuera las apariciones de menos de 6 minutos en el partido predicho. No estaba escrito arriba; se reportan las dos poblaciones.

## Anexo 2: otros deportes (fijado antes de correr `lab/ausencias_otros_deportes.py`)
Pregunta: ¿saber qué compañeros faltan mejora la predicción de un jugador contra el mismo modelo sin ese dato?
- **NFL** (nflverse, CC-BY-4.0): targets, recepciones, yardas de recepción, acarreos y yardas por tierra. Ajuste 2019-2023, elección 2024, prueba 2025 y 2026 a la fecha.
- **NHL** (boxscores de la NHL vía SportsDataverse): tiros a puerta, puntos, asistencias y goles de patinadores. Ajuste 2021-22 a 2023-24, elección 2024-25, prueba 2025-26 y 2026-27 a la fecha.
- **Fútbol** (ESPN, tabla propia `fut_jp`, 9 ligas): remates y remates a puerta de titulares confirmados. Ajuste ago-2025 a feb-2026, elección mar a jun-2026, prueba jul-2026 a la fecha.
- **MLB** (Statcast vía SportsDataverse): la temporada está en receso. Sólo se mide el mecanismo: lugar en el orden al bat → turnos al bat. Ajuste primer 60 % de 2026, prueba el resto.
- SIN: conteo esperado con sus últimos partidos, encogido a su posición y recalibrado. CON: SIN × efecto del hueco **nuevo** de compañeros (misma posición, otras posiciones, cambio de mariscal en NFL). Regresión de Poisson con regularización; binomial negativa para la verosimilitud.
- Criterio igual que en NBA: ≥ 0.5 % de log-verosimilitud con IC 95 % por partido > 0, y Benjamini-Hochberg (q = 0.10) dentro de cada deporte. Se reporta el cuarto con más cambio.
- Cumplir sólo autoriza a desarrollar un motor de ese deporte como experimental. No publica nada ni genera picks: faltan líneas históricas de props para compararlo con el mercado.

## Anexo 3: NFL con lo que la app puede saber (fijado antes de correr `lab/nfl_ausencias.py`)
- Sólo corredores (RB), acarreos y yardas por tierra: son las dos que cumplieron el anexo 2 y tienen línea en Pinnacle. Targets también cumplió, pero no tiene mercado.
- Historial sólo de la temporada en curso, que es lo que guarda la app (`nfl_jp`).
- **Conocido:** fuera = Out o Doubtful en el reporte oficial de la semana, o sin jugar los dos partidos previos y sin aparecer como Questionable. El resto juega.
- Mismo ajuste (2019-2023, regularización en 2024) y misma prueba (2025 y 2026). **Regla:** se registra como experimental en la app sólo lo que mejore ≥ 0.5 % con IC > 0 usando «conocido».
- Aunque cumpla, no genera picks: falta medirlo contra Pinnacle, y eso lo hará el registro previo a cada partido.
- Nota agregada después de la primera corrida: el cambio de mariscal se mide con pases completos × 1.55 (la app no guarda intentos). Se volvió a correr sólo por eso; el resultado está en `lab/resultados/nfl_ausencias.json`.
