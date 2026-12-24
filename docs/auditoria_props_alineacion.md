# Auditoría: Jalen Suggs, Menos de 5.5 asistencias (23-dic-2026)

Charlotte en Orlando, ESPN 401910173, inicio 18:00 (hora del centro de México). El registro original **no se modificó**. Todo sale de la base de la app, del boxscore de ESPN y del archivo por hora del reporte oficial de lesiones de la NBA (SportsDataverse).

**Resultado:** perdido. Llegó a 6 en 12 minutos y llevaba 8 en 23 minutos al cerrar el tercer cuarto (escrito con el partido en juego; el total final queda en el registro de la app).

## Conclusión
**No hubo error de datos, de implementación ni de liquidación. Hubo una limitación del modelo propio, y el resultado cabe en una distribución válida.**

- La hipótesis de Wagner se sostiene **en parte**. Las bajas de Orlando suben la proyección de Suggs media asistencia (5.0 → 5.5).
- El modelo propio exageraba el «Menos» unos 5 puntos porque no miraba a los compañeros. Pero no fue la fuente de la probabilidad: ésa fue Pinnacle, que ya había puesto las bajas en su precio.
- Con cualquiera de los dos cálculos, llegar a 6 asistencias tenía entre 44 % y 46 % de probabilidad. Es casi una moneda al aire.

## Lo que pedía saber la auditoría
| Pregunta | Respuesta |
|---|---|
| Registro | `prop_picks` 1766, creado 16:55:10, 65 minutos antes del inicio |
| Precio registrado | DraftKings −108 (1.93), 2 unidades, EV +8.0 % |
| De dónde salió la probabilidad | **Pinnacle sin margen: 56.1 %.** El modelo propio (`playermodel.py`: 58.9 %, media 5.2) sólo confirma el lado, no pone el número |
| Datos disponibles | Lesiones y líneas al día. Alineación proyectada del 22-dic 04:24; la confirmada llegó 18:19, ya empezado el partido |
| Minutos proyectados | El modelo usaba sus minutos recientes, sin ajustar por bajas |
| ¿Sabía de Wagner? | Sí. La app lo tenía Out desde el 12-dic y ya había faltado 5 partidos |
| ¿Cuándo fue oficial? | En el reporte oficial aparece Out para este partido desde el 22-dic 14:15, un día antes |
| ¿Las lesiones entraban en el cálculo? | **No.** Sólo se mostraban como contexto |
| Otras bajas | Banchero (26 partidos), Bitadze (desde el 19-dic) y Jase Richardson, nueva, el 23-dic 11:32: 5 horas antes del pick |
| Señales contrarias | Pinnacle daba 51–53 % al «Menos» toda la mañana y subió a 56.1 % a la hora del pick; cerró en 54.6 %. Había EV positivo también al cierre (+5 %) |
| Cuota 1.76 | No es la registrada. A 1.76 hace falta acertar 56.8 %: a ese precio la apuesta **no tenía valor** (EV ≈ −1.3 %) |

## Suggs con y sin Wagner
| Muestra | Sin Wagner | Con Wagner |
|---|---|---|
| Esta temporada | 7.0 asistencias en 5 partidos | 4.2 en 13 |
| Tres temporadas, mismo equipo | 5.7 en 35 (28.7 min) | 5.0 en 42 (27.0 min) |

Cinco partidos son muy pocos y Banchero también faltaba. La muestra larga da +0.7.

## Qué habría dicho el motor nuevo a las 16:55
Congelado antes de mirar este caso y con la información de esa hora:

| Escenario | P(Menos de 5.5) |
|---|---|
| Sin contar compañeros | 61.5 % |
| **Con las bajas reales** (5.54 asistencias, 30.6 min) | **53.6 %** |
| Si Wagner jugara | 65.8 % |
| Si jugaran Wagner y Banchero | 75.0 % |

El lado no cambia: el «Menos» seguía arriba del 51.9 % que pedía el precio, con mucho menos margen. El control de calidad nuevo lo habría marcado **completo**: las bajas ya entraban en la proyección y el precio seguía teniendo valor. **El motor nuevo no habría evitado esta apuesta**, y decir lo contrario sería ajustar la historia al resultado.

## Qué cambió en la app
1. Motor de alineación para NBA (`li-v1`, `server/alineacion.py`), experimental: registra su proyección antes de cada partido y no genera picks.
2. Cada pick de prop de NBA se revisa hasta el inicio (`prop_reeval`): el original y la revisión se guardan por separado.
3. Control de calidad de 4 estados: completo, con reservas, ya no tiene valor, pendiente de reevaluar.
4. Registro de errores (`prop_errores`): los mismos hechos se revisan en ganados y perdidos. Una derrota sola nunca cuenta como fallo.
5. NFL: acarreos con ausencias (`nfl-ausencias-v1`), experimental.

Resultados de las pruebas: `lab/README.md`, experimento 29.

## ¿Hay un patrón de error?
En los 189 props de NBA calificados hasta hoy: 55.0 % acertados contra 53.5 % esperado (p = 0.68). Ningún grupo se separa de lo esperado con muestra suficiente. El más bajo, cambios de rol (36.8 %), tiene 19 casos. **Todavía no hay evidencia para corregir nada**, y ajustar por un solo partido sería improvisar.

## Límites
- No hay fuente gratuita y autorizada de asistencias potenciales, toques ni tiempo de posesión por partido. Se usan sustitutos: jugadas usadas, asistencias por minuto y producción con y sin cada compañero.
- El modelo de alineación mejora a uno sin alineación, pero **no le gana a las líneas de las casas**.
