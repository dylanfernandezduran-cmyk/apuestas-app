# Auditoría del motor de recomendaciones, 24-dic-2026

Versión anterior recuperable: etiqueta `antes-auditoria-motor` (commit 77f336c). Datos: copia de la base de producción del 24-dic-2026. Experimento 31 en `lab/auditoria_motor.py`; resultados en `lab/resultados/auditoria_motor.json`.

## Qué estaba mal

| # | Error | Gravedad | Estado |
|---|---|---|---|
| 1 | Sin Pinnacle para comparar, la casa se comparaba consigo misma y salía «valor». Así se publicó Houston Texans −6.5 a −115 | Crítica | Corregido: sin Pinnacle en ese mercado y esa línea no hay recomendación |
| 2 | BetMGM llegaba de Action Network con local y visitante cambiados: 2,182 inversiones exactas en 344 partidos de NHL (la siguiente casa, 10). De sus precios con valor, 0 de 79 eran reales | Crítica | Fuente excluida de precios y consenso |
| 3 | Picks invalidados seguían marcados como aprobados en `picks/agreeing`, `/api/games`, el tablero, precios y movimientos | Crítica | Corregido: todas las listas preguntan el estado vigente |
| 4 | CLV mal guardado en 29 picks y faltante en 46 que se podían calcular | Alta | Corregido; el valor original queda en `clv_correcciones` |
| 5 | CLV de props sin calcular por esperar un cierre que no llegaba (80 de 220 en NBA, 20 de 48 en NHL) | Alta | Corregido |
| 6 | El reporte del partido podía decir APOSTAR y la lista no publicar, porque decidían con reglas distintas | Alta | Un solo contrato para todos |
| 7 | El reporte podía colgarse por pedir dos veces el mismo candado de la base | Alta | Corregido |
| 8 | La «confianza» y el indicador 0–100 no distinguen aciertos de fallos | Alta | Desactivados |
| 9 | Partidos reprogramados conservaban la hora vieja (3 casos) | Media | Corregido hacia adelante |
| 10 | 8 picks de Next Gen ATP sin calificar por su formato de sets | Media | Corregido |
| 11 | El Simulador tenía sus propios estados (VALIDADO, INCIERTO, PASAR), calculados con la confianza | Media | Usa los del contrato |
| 12 | 13 picks antiguos con precio imposible y 61 con EV que no cuadra con su cuota | Media | No se tocan; quedan fuera del análisis y contados |
| 13 | La cuenta de «mala suerte» aparecía dos veces con números distintos en Errores | Baja | Una sola cuenta |

Comprobado sin errores: 1,010 picks de equipo recalificados, 147 de mercados extra, 222 props de NBA; ningún pick registrado después del inicio; sin duplicados; base íntegra.

## El contrato (`server/contrato.py`)

Una apuesta sólo se aprueba si cumple todo. Lo que falta, bloquea.

1. Pinnacle cotiza ese mercado, ese lado y esa línea.
2. La cuota es de una casa donde se puede apostar, tiene menos de 90 minutos y hay al menos 3 casas; la mejor no paga más de 3 % sobre la segunda.
3. Cuota decimal de 1.60 o más.
4. Valor contra Pinnacle de 2 % o más (fútbol 4 %).
5. Sin jugador clave en duda, sin mercado movido en contra y sin bloqueo del récord.

| Estado | Significa |
|---|---|
| APROBADO | Cumple todo ahora |
| ESPERAR | Falta algo que se puede resolver antes del inicio: alineación, precio de Pinnacle, confirmar la cuota |
| PASS | Ya se comparó y no conviene |
| INVALIDADO | Un pick ya registrado nació de un dato equivocado. Su registro no se borra ni se edita |

`server/revision.py` revisa los picks abiertos en cada corrida y agrega una fila a `pick_estados` cuando cambia algo. Las etapas son 24 h, 6 h, 2 h, 60, 30, 15 y 5 minutos.

## Resultados

**Récord completo** (1,154 calificados): 593-557, 51.6 % contra 53.3 % de equilibrio, ROI −4.2 % (IC 95 % −10.2 a 1.8), CLV −0.91 pp, Brier 0.2374, Log Loss 0.6664. No hay ventaja demostrada.

**Precios con valor, ¿eran reales?** Se comparó cada precio con el de la misma casa en otra fuente.

| Periodo | Antes | Con la regla nueva |
|---|---|---|
| Desarrollo | 9.1 % reales (22) | 100 % (1) |
| Validación | 33.1 % (124) | 94.7 % (19, en 5 partidos) |

El costo: la regla del 3 % también frena precios buenos. En validación, 88.5 % de los 26 descartados por esa causa eran reales. Por eso salen como ESPERAR («confírmala antes») y no como PASS.

**Picks con valor, antes y después**

| | Picks | Récord | ROI (IC 95 %) | CLV | Brier | Log Loss |
|---|---|---|---|---|---|---|
| Regla anterior | 153 | 81-71 | +0.1 % (−14.2 a 15.4) | −0.16 | 0.2528 | 0.6989 |
| Los que pasarían hoy | 7 | 6-1 | +61.1 % (4.0 a 94.8) | +1.88 | 0.2140 | 0.6202 |

Siete picks no prueban nada, y es un recorte del pasado. En contra del cambio: 25 picks sin valor real contra Pinnacle, que hoy se bloquean, fueron 19-6. Su CLV es −0.26, así que lo más probable es suerte; no sobrevive a la corrección por haber mirado 77 grupos.

**¿Algún modelo le gana a Pinnacle?** Log Loss con validación hacia adelante (menos es mejor):

| Mercado | n | NRNM | Pinnacle | Platt | Isotónica | Ensamble |
|---|---|---|---|---|---|---|
| Ganador | 509 | 0.6473 | **0.6470** | 0.6492 | 0.6658 | 0.6496 |
| Hándicap | 356 | 0.6655 | **0.6655** | 0.6690 | 0.6675 | 0.6755 |
| Total | 344 | 0.6968 | **0.6880** | 0.6927 | 0.6983 | 0.6902 |

Ninguno. La referencia sigue siendo Pinnacle sin margen. Movimiento de línea, dinero contra boletos y RLM tampoco agregan nada sobre su precio.

**Confianza.** La etiqueta tiene AUC 0.524 (el mercado, 0.574) y su ventaja cambia de signo en la segunda mitad (+8.0 a −7.4 pp). El indicador 0–100, AUC 0.519 contra 0.594. En su lugar la ficha separa cinco cosas: probabilidad, calidad de datos, incertidumbre, ventaja sobre la cuota y rendimiento comparable.

**Segmentos.** De 77 probados, dos sobreviven a la corrección por comparaciones múltiples, los dos negativos: ganador en NFL (4-19, ROI −61 %) y cuotas de 3.00 o más (6-43, −57 %). Siguen bloqueados.

## Límites

- GitHub no garantiza la hora de cada corrida: las revisiones de 15 y 5 minutos antes pueden no ocurrir. La página muestra la hora real de cada fuente.
- En NFL la alineación pública es sólo el orden de la plantilla hasta que salen los inactivos.
- La causa «lesión» sólo se mide en NBA (24 minutos o más) y en el quarterback de NFL.
- El historial de Pinnacle empieza el 7-nov-2026.
- Con reglas más estrictas habrá días sin ningún pick. Es lo esperado.
- Hacen falta unos 150 picks nuevos calificados para juzgar la regla. No ajustarla antes.
