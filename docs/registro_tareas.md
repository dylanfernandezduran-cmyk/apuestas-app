# Registro de tareas NRNM (210, con identificador único)

Actualizado: 24-dic-2026 (auditoría de cierre; generado desde `registro_tareas.json`). Desarrollo técnico promedio: **80.2 %**. El porcentaje mide desarrollo, no capacidad de ganarle al mercado.

| Estado | Tareas |
|---|---|
| ✅ | 125 |
| 🧪 | 63 |
| 🟡 | 13 |
| ⛔ | 9 |

✅ completa · 🧪 funciona, sin validar contra el mercado · 🟡 parcial · ⛔ descartada con evidencia o bloqueada · 🔴 sin hacer

| Qué falta (tipo) | Tareas |
|---|---|
| ninguna | 134 |
| datos futuros | 44 |
| externa (sin fuente gratis) | 20 |
| científico | 8 |
| externa | 1 |
| externa (recursos) | 1 |
| ejecutable | 1 |
| — | 1 |

«datos futuros» = la infraestructura ya registra y califica sola; falta que pasen partidos. «externa» = no existe fuente gratuita y autorizada (comprobado).

| ID | Sección | Tarea | Estado | % | PR | Evidencia | Falta | Tipo | Comprobado el 24-dic |
|---|---|---|---|---|---|---|---|---|---|
| T001 | 1 | Moneyline (1X2) | ✅ | 90 % | sin cambio | — | — | ninguna | 1,213 picks vueltos a liquidar desde cero: 0 diferencias de unidades; 1 de regla (#304477, penales NHL) |
| T002 | 1 | Doble oportunidad | ✅ | 85 % | #77 | Rendimiento por mercado extra en Métricas (doble oportunidad, DNB…) | Significancia: datos futuros | datos futuros | 153 de 153 mercados extra recalculados igual |
| T003 | 1 | Empate no apuesta (DNB) | ✅ | 85 % | #77 | Igual | Significancia: datos futuros | datos futuros | 153 de 153 mercados extra recalculados igual |
| T004 | 1 | Hándicap asiático | ✅ | 85 % | sin cambio | — | — | ninguna | 1,213 picks vueltos a liquidar desde cero: 0 diferencias de unidades; 1 de regla (#304477, penales NHL) |
| T005 | 1 | Hándicap europeo (3 vías) | 🧪 | 70 % | #72 | — | Precio verificable | externa (sin fuente gratis) | Pantalla abierta y sin errores en 8 combinaciones de navegador y tema |
| T006 | 1 | Ambos anotan | ✅ | 80 % | #77 | Ambos anotan con su récord propio en Métricas (extras por mercado) | Significancia: datos futuros | datos futuros | 153 de 153 mercados extra recalculados igual |
| T007 | 1 | Goles totales | ✅ | 90 % | sin cambio | — | — | ninguna | 1,213 picks vueltos a liquidar desde cero: 0 diferencias de unidades; 1 de regla (#304477, penales NHL) |
| T008 | 1 | Goles por equipo | ✅ | 75 % | #77 | Goles/puntos por equipo con récord propio en Métricas | Significancia: datos futuros | datos futuros | 153 de 153 mercados extra recalculados igual |
| T009 | 1 | Goles por mitades | 🧪 | 75 % | #72 | — | Precio; 200 partidos para el reparto | externa (sin fuente gratis) | 153 de 153 mercados extra recalculados igual |
| T010 | 1 | Córners totales | 🧪 | 70 % | sin cambio | — | Llegar a 150 calificados | datos futuros | 118 calificados en 40 partidos; contra Pinnacle: sin diferencia demostrada (IC −0.022 a +0.020 de Brier) |
| T011 | 1 | Córners por equipo | 🧪 | 70 % | sin cambio | — | 150 calificados | datos futuros | 118 calificados en 40 partidos; contra Pinnacle: sin diferencia demostrada (IC −0.022 a +0.020 de Brier) |
| T012 | 1 | Hándicap de córners | 🧪 | 40 % | sin cambio | — | Que Pinnacle publique la línea y se acumulen partidos | datos futuros | 0 calificados: Pinnacle no ha publicado la línea en partidos seguidos |
| T013 | 1 | Córners por mitades | ⛔ | 0 % | sin cambio | — | — | científico | Pantalla abierta y sin errores en 8 combinaciones de navegador y tema |
| T014 | 1 | Tarjetas totales | 🧪 | 65 % | sin cambio | — | 150 calificados | datos futuros | 80 calificados en 28 partidos; sin diferencia demostrada contra Pinnacle |
| T015 | 1 | Tarjetas por equipo | 🧪 | 65 % | sin cambio | — | 150 calificados | datos futuros | 80 calificados en 28 partidos; sin diferencia demostrada contra Pinnacle |
| T016 | 1 | Hándicap de tarjetas | 🧪 | 30 % | sin cambio | — | Probarlo y acumular datos | datos futuros | 0 calificados: Pinnacle no ha publicado la línea en partidos seguidos |
| T017 | 1 | Tarjetas por jugador | 🧪 | 70 % | #72 | — | 0 registros en producción: no ha habido partidos de las ligas seguidas desde el 22-dic. Empieza solo 30 h antes de cada partido (26-dic) | datos futuros | Ruta completa ejecutada en una copia (predice, guarda precio, califica); fj_preds vacía en producción |
| T018 | 1 | Tarjetas por mitades | ⛔ | 0 % | sin cambio | — | — | científico | Pantalla abierta y sin errores en 8 combinaciones de navegador y tema |
| T019 | 1 | Remates por jugador | 🧪 | 85 % | #77 | El precio de DraftKings del mismo momento se guarda en fj_preds y la evaluación automática lo compara | 0 registros en producción: no ha habido partidos de las ligas seguidas desde el 22-dic. Empieza solo 30 h antes de cada partido (26-dic) | datos futuros | Ruta completa ejecutada en una copia (predice, guarda precio, califica); fj_preds vacía en producción |
| T020 | 1 | Remates a puerta por jugador | 🧪 | 85 % | #77 | Igual | 0 registros en producción: no ha habido partidos de las ligas seguidas desde el 22-dic. Empieza solo 30 h antes de cada partido (26-dic) | datos futuros | Ruta completa ejecutada en una copia (predice, guarda precio, califica); fj_preds vacía en producción |
| T021 | 1 | Remates por equipo | 🧪 | 70 % | #77 | Exp. 24: la suma de jugadores es peor que la media del equipo; la app ahora muestra la media del equipo | Precio de remates por equipo: sin fuente gratis (externa) | externa (sin fuente gratis) | Pantalla abierta y sin errores en 8 combinaciones de navegador y tema |
| T022 | 1 | Remates a puerta por equipo | 🧪 | 70 % | #77 | Igual | Igual | externa (sin fuente gratis) | Pantalla abierta y sin errores en 8 combinaciones de navegador y tema |
| T023 | 1 | Goleadores | 🧪 | 85 % | #77 | Igual | 0 registros en producción: no ha habido partidos de las ligas seguidas desde el 22-dic. Empieza solo 30 h antes de cada partido (26-dic) | datos futuros | Ruta completa ejecutada en una copia (predice, guarda precio, califica); fj_preds vacía en producción |
| T024 | 1 | Asistencias | 🟡 | 45 % | #72 | — | Datos de creación de ocasiones | externa (sin fuente gratis) | Pantalla abierta y sin errores en 8 combinaciones de navegador y tema |
| T025 | 1 | Jugador anota o asiste | 🟡 | 40 % | #72 | — | Modelo de asistencias | externa (sin fuente gratis) | Pantalla abierta y sin errores en 8 combinaciones de navegador y tema |
| T026 | 1 | Faltas cometidas y recibidas | 🧪 | 75 % | #72 | — | Precio | externa (sin fuente gratis) | Pantalla abierta y sin errores en 8 combinaciones de navegador y tema |
| T027 | 1 | Atajadas de porteros | 🧪 | 70 % | #72 | — | Precio | externa (sin fuente gratis) | Pantalla abierta y sin errores en 8 combinaciones de navegador y tema |
| T028 | 1 | Porterías a cero | 🧪 | 70 % | #72 | — | Calificar | datos futuros | Pantalla abierta y sin errores en 8 combinaciones de navegador y tema |
| T029 | 2 | Puntos por jugador | ✅ | 80 % | sin cambio | — | — | ninguna | 268 de 268 props recalculadas igual; 220 de 220 contra el boxscore de NBA |
| T030 | 2 | Rebotes | ✅ | 80 % | sin cambio | — | — | ninguna | 268 de 268 props recalculadas igual; 220 de 220 contra el boxscore de NBA |
| T031 | 2 | Asistencias | ✅ | 80 % | sin cambio | — | — | ninguna | 268 de 268 props recalculadas igual; 220 de 220 contra el boxscore de NBA |
| T032 | 2 | Puntos + rebotes + asistencias | ✅ | 85 % | #77 | La correlación ya entra: el modelo proyecta la suma juego por juego (varianza real del combinado) | — | ninguna | 268 de 268 props recalculadas igual; 220 de 220 contra el boxscore de NBA |
| T033 | 2 | Puntos + rebotes | ✅ | 80 % | sin cambio | — | — | ninguna | 268 de 268 props recalculadas igual; 220 de 220 contra el boxscore de NBA |
| T034 | 2 | Puntos + asistencias | ✅ | 80 % | sin cambio | — | — | ninguna | 268 de 268 props recalculadas igual; 220 de 220 contra el boxscore de NBA |
| T035 | 2 | Rebotes + asistencias | ✅ | 80 % | sin cambio | — | — | ninguna | 268 de 268 props recalculadas igual; 220 de 220 contra el boxscore de NBA |
| T036 | 2 | Triples anotados | ✅ | 80 % | sin cambio | — | — | ninguna | 268 de 268 props recalculadas igual; 220 de 220 contra el boxscore de NBA |
| T037 | 2 | Intentos de triples | 🟡 | 40 % | #73 | — | Precio y validación | externa (sin fuente gratis) | Pantalla abierta y sin errores en 8 combinaciones de navegador y tema |
| T038 | 2 | Intentos de tiros de campo | 🟡 | 40 % | #73 | — | Igual | externa (sin fuente gratis) | Pantalla abierta y sin errores en 8 combinaciones de navegador y tema |
| T039 | 2 | Robos | ✅ | 75 % | sin cambio | — | — | ninguna | 268 de 268 props recalculadas igual; 220 de 220 contra el boxscore de NBA |
| T040 | 2 | Bloqueos | ✅ | 75 % | sin cambio | — | — | ninguna | 268 de 268 props recalculadas igual; 220 de 220 contra el boxscore de NBA |
| T041 | 2 | Pérdidas | ✅ | 75 % | sin cambio | — | — | ninguna | 268 de 268 props recalculadas igual; 220 de 220 contra el boxscore de NBA |
| T042 | 2 | Doble-doble | 🟡 | 40 % | #73 | — | Modelo en la app y precio | externa (sin fuente gratis) | Pantalla abierta y sin errores en 8 combinaciones de navegador y tema |
| T043 | 2 | Triple-doble | 🟡 | 35 % | #73 | — | Muestra | datos futuros | Pantalla abierta y sin errores en 8 combinaciones de navegador y tema |
| T044 | 2 | Puntos totales por equipo | ✅ | 75 % | sin cambio | — | — | ninguna | Pantalla abierta y sin errores en 8 combinaciones de navegador y tema |
| T045 | 2 | Moneyline por mitades y cuartos | 🧪 | 85 % | #77 | Récord por periodo (mitades, cuartos) en Métricas | Significancia: datos futuros | datos futuros | 153 de 153 mercados extra recalculados igual |
| T046 | 2 | Hándicaps por mitades y cuartos | 🧪 | 85 % | #77 | Igual | Significancia: datos futuros | datos futuros | 153 de 153 mercados extra recalculados igual |
| T047 | 2 | Over/Under por mitades y cuartos | 🧪 | 85 % | #77 | Igual | Significancia: datos futuros | datos futuros | 153 de 153 mercados extra recalculados igual |
| T048 | 3 | Yardas de pase | 🧪 | 60 % | sin cambio | — | — | ninguna | 721 props calificadas en 15 partidos: el modelo es PEOR que Pinnacle (IC +0.009 a +0.037 de Brier) |
| T049 | 3 | Yardas terrestres | 🧪 | 60 % | sin cambio | — | — | ninguna | 721 props calificadas en 15 partidos: el modelo es PEOR que Pinnacle (IC +0.009 a +0.037 de Brier) |
| T050 | 3 | Yardas de recepción | 🧪 | 60 % | sin cambio | — | — | ninguna | 721 props calificadas en 15 partidos: el modelo es PEOR que Pinnacle (IC +0.009 a +0.037 de Brier) |
| T051 | 3 | Recepciones | 🧪 | 60 % | sin cambio | — | — | ninguna | 721 props calificadas en 15 partidos: el modelo es PEOR que Pinnacle (IC +0.009 a +0.037 de Brier) |
| T052 | 3 | Pases completados | 🧪 | 60 % | sin cambio | — | — | ninguna | 721 props calificadas en 15 partidos: el modelo es PEOR que Pinnacle (IC +0.009 a +0.037 de Brier) |
| T053 | 3 | Intentos de pase | 🧪 | 60 % | sin cambio | — | — | ninguna | 721 props calificadas en 15 partidos: el modelo es PEOR que Pinnacle (IC +0.009 a +0.037 de Brier) |
| T054 | 3 | Intentos de carrera | 🧪 | 85 % | #77 | Versión independiente nfl-acarreos-v2 en la app (nflverse diario), registrada contra Pinnacle en exp_preds y calificada sola; pm-v1 sin tocar | — | ninguna | 721 props calificadas en 15 partidos: el modelo es PEOR que Pinnacle (IC +0.009 a +0.037 de Brier) |
| T055 | 3 | Yardas terrestres + recepción | 🟡 | 60 % | #77 | Nombres de Pinnacle mapeados: si la publica, entra en pm_preds | Que Pinnacle la publique (externa) | externa (sin fuente gratis) | Pantalla abierta y sin errores en 8 combinaciones de navegador y tema |
| T056 | 3 | Touchdowns de pase | 🧪 | 60 % | sin cambio | — | — | ninguna | 721 props calificadas en 15 partidos: el modelo es PEOR que Pinnacle (IC +0.009 a +0.037 de Brier) |
| T057 | 3 | Anotador de touchdown | 🧪 | 60 % | #70 (congelado) | — | 150 calificados | datos futuros | 32 registradas con la versión congelada, 0 calificadas |
| T058 | 3 | Intercepciones | 🧪 | 60 % | sin cambio | — | — | ninguna | 721 props calificadas en 15 partidos: el modelo es PEOR que Pinnacle (IC +0.009 a +0.037 de Brier) |
| T059 | 3 | Tackles | 🧪 | 80 % | #77 | nfl-tackles-v1 en la app con nflverse diario; registro contra Pinnacle cuando publique la prop | Precio: Pinnacle casi no publica tackles | externa (sin fuente gratis) | Pantalla abierta y sin errores en 8 combinaciones de navegador y tema |
| T060 | 3 | Recepción más larga | 🧪 | 80 % | #77 | nfl-rec-larga-v1 (máximo de n recepciones) en la app con jugada por jugada diaria | Calificados contra Pinnacle (datos futuros) | datos futuros | Pantalla abierta y sin errores en 8 combinaciones de navegador y tema |
| T061 | 3 | Carrera más larga | 🧪 | 80 % | #77 | nfl-car-larga-v1 en la app | Calificados contra Pinnacle (datos futuros) | datos futuros | Pantalla abierta y sin errores en 8 combinaciones de navegador y tema |
| T062 | 3 | Pase completo más largo | 🧪 | 70 % | #77 | nfl-pase-largo-v1 en la app (jugada por jugada), registrado contra Pinnacle | Calificados (datos futuros) | datos futuros | Pantalla abierta y sin errores en 8 combinaciones de navegador y tema |
| T063 | 3 | Puntos por equipo | ✅ | 70 % | sin cambio | — | — | ninguna | Pantalla abierta y sin errores en 8 combinaciones de navegador y tema |
| T064 | 3 | Touchdowns por equipo | 🧪 | 70 % | #73 | — | Precio | externa (sin fuente gratis) | Pantalla abierta y sin errores en 8 combinaciones de navegador y tema |
| T065 | 3 | Moneyline por mitades | 🟡 | 60 % | sin cambio | — | — | ninguna | 153 de 153 mercados extra recalculados igual |
| T066 | 3 | Hándicaps por mitades | 🟡 | 60 % | sin cambio | — | — | ninguna | 153 de 153 mercados extra recalculados igual |
| T067 | 3 | Totales por mitades y cuartos | 🧪 | 75 % | #73 | — | — | ninguna | 153 de 153 mercados extra recalculados igual |
| T068 | 4 | NRNM Core | ✅ | 90 % | sin cambio | — | — | ninguna | Pantalla abierta y sin errores en 8 combinaciones de navegador y tema |
| T069 | 4 | NRNM Goals | 🧪 | 60 % | sin cambio | — | — | ninguna | Pantalla abierta y sin errores en 8 combinaciones de navegador y tema |
| T070 | 4 | NRNM Corners | 🧪 | 70 % | sin cambio | — | 150 calificados | datos futuros | 118 calificados en 40 partidos; contra Pinnacle: sin diferencia demostrada (IC −0.022 a +0.020 de Brier) |
| T071 | 4 | NRNM Cards | 🧪 | 65 % | sin cambio | — | 150 calificados | datos futuros | 80 calificados en 28 partidos; sin diferencia demostrada contra Pinnacle |
| T072 | 4 | NRNM Shots | 🧪 | 80 % | #77 | Igual | 0 registros en producción: no ha habido partidos de las ligas seguidas desde el 22-dic. Empieza solo 30 h antes de cada partido (26-dic) | datos futuros | Ruta completa ejecutada en una copia (predice, guarda precio, califica); fj_preds vacía en producción |
| T073 | 4 | NRNM NBA Props | 🧪 | 70 % | #104 | li-v1 y li-v1-act registran cada línea antes del partido | 150 jugadores calificados | datos futuros | 272 predicciones li-v1, 107 calificadas, 0 creadas después del inicio; caso Suggs/Wagner reproducido |
| T074 | 4 | NRNM NFL Props | 🧪 | 55 % | sin cambio | — | — | ninguna | 721 props calificadas en 15 partidos: el modelo es PEOR que Pinnacle (IC +0.009 a +0.037 de Brier) |
| T075 | 4 | NRNM Team Totals | 🟡 | 60 % | sin cambio | — | — | ninguna | Pantalla abierta y sin errores en 8 combinaciones de navegador y tema |
| T076 | 4 | NRNM Periods | 🧪 | 75 % | #72, #73 | — | — | ninguna | Pantalla abierta y sin errores en 8 combinaciones de navegador y tema |
| T077 | 4 | NRNM Live | 🟡 | 45 % | #77 | Probabilidad en vivo de ESPN (etiquetada, nunca pick) | Precios en vivo: sin fuente gratis autorizada (externa) | externa (sin fuente gratis) | Pantalla abierta y sin errores en 8 combinaciones de navegador y tema |
| T078 | 4 | NRNM SGP | 🧪 | 70 % | #74 | — | Precios SGP | externa (sin fuente gratis) | Pantalla abierta y sin errores en 8 combinaciones de navegador y tema |
| T079 | 4 | Híbridos Pinnacle + propias | ⛔ | 100 % | sin cambio | — | — | científico | Pantalla abierta y sin errores en 8 combinaciones de navegador y tema |
| T080 | 4 | Consenso de probabilidades entre casas | ⛔ | 100 % | #75 | — | Repetir con más datos | científico | Pantalla abierta y sin errores en 8 combinaciones de navegador y tema |
| T081 | 5 | Últimos 5, 10, 20 y 30 partidos | ✅ | 85 % | #77 | Modelos nuevos usan EWMA (vida media 20 en fútbol, 4 en NFL); el genérico de NBA/NFL no se cambia porque pm-v1 está congelado en evaluación | — | ninguna | Pantalla abierta y sin errores en 8 combinaciones de navegador y tema |
| T082 | 5 | Rendimiento durante la temporada | ✅ | 90 % | sin cambio | — | — | ninguna | Pantalla abierta y sin errores en 8 combinaciones de navegador y tema |
| T083 | 5 | Rendimiento local y visitante | ✅ | 85 % | sin cambio | — | — | ninguna | Pantalla abierta y sin errores en 8 combinaciones de navegador y tema |
| T084 | 5 | Calidad de los rivales | ✅ | 75 % | sin cambio | — | — | ninguna | Pantalla abierta y sin errores en 8 combinaciones de navegador y tema |
| T085 | 5 | Alineaciones confirmadas y proyectadas | ✅ | 90 % | #88 | Exp. 25: la alineación confirmada (titular) es la variable que más aporta al modelo de remates (−8.9 % de devianza sin ella); el modelo de fútbol por jugador ya la usa | Alineaciones proyectadas en NBA/NFL dentro de los modelos | externa | 51 partidos y 99 lesiones contra ESPN en vivo: 1 diferencia (ESPN la cambió después) |
| T086 | 5 | Lesiones y suspensiones | ✅ | 80 % | sin cambio | — | Suspensiones de fútbol | externa (sin fuente gratis) | 51 partidos y 99 lesiones contra ESPN en vivo: 1 diferencia (ESPN la cambió después) |
| T087 | 5 | Descanso y fatiga | ✅ | 80 % | sin cambio | — | — | ninguna | Pantalla abierta y sin errores en 8 combinaciones de navegador y tema |
| T088 | 5 | Cambios tácticos | ⛔ | 0 % | sin cambio | — | — | externa (recursos) | Pantalla abierta y sin errores en 8 combinaciones de navegador y tema |
| T089 | 5 | Cambios de rol de jugadores | 🧪 | 75 % | #77, #104 | li-v1 reparte minutos y uso según quién falta | Validación prospectiva | datos futuros | 272 predicciones li-v1, 107 calificadas, 0 creadas después del inicio; caso Suggs/Wagner reproducido |
| T090 | 5 | Regresión a la media | ✅ | 85 % | sin cambio | — | — | ninguna | Pantalla abierta y sin errores en 8 combinaciones de navegador y tema |
| T091 | 5 | Contexto del marcador | 🟡 | 25 % | sin cambio | — | — | ninguna | Pantalla abierta y sin errores en 8 combinaciones de navegador y tema |
| T092 | 5 | Estadísticas avanzadas por deporte | 🧪 | 70 % | #77 | nflverse jugada por jugada diaria en la base (nfl_jp) | NBA avanzada: stats.nba.com bloqueado (externa) | externa (sin fuente gratis) | Pantalla abierta y sin errores en 8 combinaciones de navegador y tema |
| T093 | 5 | Movimiento de líneas | ✅ | 90 % | sin cambio | — | — | ninguna | 577,303 líneas y 84,774 repartos guardados; 34 cuotas de DraftKings contra ESPN: 0 invertidas |
| T094 | 5 | Movimiento de momios | ✅ | 90 % | sin cambio | — | — | ninguna | 577,303 líneas y 84,774 repartos guardados; 34 cuotas de DraftKings contra ESPN: 0 invertidas |
| T095 | 5 | Reverse Line Movement | ✅ | 80 % | sin cambio | — | — | ninguna | 577,303 líneas y 84,774 repartos guardados; 34 cuotas de DraftKings contra ESPN: 0 invertidas |
| T096 | 5 | Porcentaje de tickets | ✅ | 85 % | sin cambio | — | — | ninguna | 577,303 líneas y 84,774 repartos guardados; 34 cuotas de DraftKings contra ESPN: 0 invertidas |
| T097 | 5 | Porcentaje de dinero | ✅ | 85 % | sin cambio | — | — | ninguna | 577,303 líneas y 84,774 repartos guardados; 34 cuotas de DraftKings contra ESPN: 0 invertidas |
| T098 | 5 | Consenso del mercado | ✅ | 75 % | sin cambio | — | — | ninguna | 577,303 líneas y 84,774 repartos guardados; 34 cuotas de DraftKings contra ESPN: 0 invertidas |
| T099 | 5 | Comparación entre casas | ✅ | 90 % | sin cambio | — | — | ninguna | 577,303 líneas y 84,774 repartos guardados; 34 cuotas de DraftKings contra ESPN: 0 invertidas |
| T100 | 6 | Poisson | ✅ | 100 % | sin cambio | — | — | ninguna | Pantalla abierta y sin errores en 8 combinaciones de navegador y tema |
| T101 | 6 | Poisson bivariado | ⛔ | 100 % | sin cambio | — | — | científico | Pantalla abierta y sin errores en 8 combinaciones de navegador y tema |
| T102 | 6 | Dixon-Coles | ✅ | 100 % | sin cambio | — | — | ninguna | Pantalla abierta y sin errores en 8 combinaciones de navegador y tema |
| T103 | 6 | Binomial negativa | ✅ | 100 % | sin cambio | — | — | ninguna | Pantalla abierta y sin errores en 8 combinaciones de navegador y tema |
| T104 | 6 | Beta-binomial | ⛔ | 100 % | sin cambio | — | — | científico | Pantalla abierta y sin errores en 8 combinaciones de navegador y tema |
| T105 | 6 | Regresión logística | ✅ | 100 % | #77 | Logística M5 integrada en la app (#72) | — | ninguna | Pantalla abierta y sin errores en 8 combinaciones de navegador y tema |
| T106 | 6 | Regresión regularizada | 🧪 | 100 % | sin cambio | — | — | ninguna | Pantalla abierta y sin errores en 8 combinaciones de navegador y tema |
| T107 | 6 | Modelos bayesianos | 🧪 | 85 % | #90, #94 | Exp. 27 registrado como versión prospectiva aparte fj-bayes-v1 (exp_preds): se guarda antes de cada partido (48 h) en líneas 0.5/1.5/2.5 y en líneas reales, con el modelo actual al lado (p_base); se califica solo con fut_jp y se evalúa por partido y por jugador, no por línea (#94). Honesto: el −14.3 % es contra la media móvil; contra el modelo actual salió 1.1 % peor en 118 partidos ya jugados (IC 95 % −2.0 a −0.3). Modelo actual intacto | Acumular registros (revisión automática a 150 jugadores calificados); contra Pinnacle no hay precio de remates por jugador de fútbol en las fuentes autorizadas. MCMC completo no disponible sin costo | datos futuros | Pantalla abierta y sin errores en 8 combinaciones de navegador y tema |
| T108 | 6 | XGBoost | ✅ | 100 % | #77 | Habilitado gratis en GitHub Actions (lab-ml.yml). Exp. 23: peor que Pinnacle (−1.0 % log-loss) | — | ninguna | Pantalla abierta y sin errores en 8 combinaciones de navegador y tema |
| T109 | 6 | LightGBM | ✅ | 100 % | #77 | Habilitado en Actions. Exp. 23: peor que Pinnacle (−1.6 %) | — | ninguna | Pantalla abierta y sin errores en 8 combinaciones de navegador y tema |
| T110 | 6 | Modelos multivariados | 🧪 | 100 % | #74 | — | — | ninguna | Pantalla abierta y sin errores en 8 combinaciones de navegador y tema |
| T111 | 6 | Monte Carlo | ✅ | 100 % | sin cambio | — | — | ninguna | Pantalla abierta y sin errores en 8 combinaciones de navegador y tema |
| T112 | 6 | Distribuciones empíricas | 🧪 | 75 % | #73 | — | — | ninguna | Pantalla abierta y sin errores en 8 combinaciones de navegador y tema |
| T113 | 6 | Isotonic Regression | ⛔ | 100 % | sin cambio | — | — | científico | Pantalla abierta y sin errores en 8 combinaciones de navegador y tema |
| T114 | 6 | Platt Scaling | ⛔ | 100 % | sin cambio | — | — | científico | Pantalla abierta y sin errores en 8 combinaciones de navegador y tema |
| T115 | 7 | Simulación de marcadores | ✅ | 90 % | sin cambio | — | — | ninguna | Pestaña Simulación abierta en partidos de NFL, NBA y fútbol; 328 simulaciones registradas |
| T116 | 7 | Simulación de goles | ✅ | 90 % | sin cambio | — | — | ninguna | Pestaña Simulación abierta en partidos de NFL, NBA y fútbol; 328 simulaciones registradas |
| T117 | 7 | Simulación de córners | 🧪 | 80 % | #86 | Córners (total, por equipo, hándicap) y tarjetas en la pestaña Simulación de cada partido de fútbol, con el modelo cc-v1 sobre cc_games | Validación prospectiva cc-v1 (≥150 calificadas) | datos futuros | Pestaña Simulación abierta en partidos de NFL, NBA y fútbol; 328 simulaciones registradas |
| T118 | 7 | Simulación de tarjetas | 🧪 | 80 % | #86 | Córners (total, por equipo, hándicap) y tarjetas en la pestaña Simulación de cada partido de fútbol, con el modelo cc-v1 sobre cc_games | Validación prospectiva cc-v1 (≥150 calificadas) | datos futuros | Pestaña Simulación abierta en partidos de NFL, NBA y fútbol; 328 simulaciones registradas |
| T119 | 7 | Simulación de remates | 🧪 | 60 % | #72 | — | — | ninguna | Pestaña Simulación abierta en partidos de NFL, NBA y fútbol; 328 simulaciones registradas |
| T120 | 7 | Simulación de minutos de jugadores | 🧪 | 70 % | #77, #104 | Minutos por jugador con ausencias (li-v1) y foto con hora (nba_min_snap) | Validación prospectiva | datos futuros | 272 predicciones li-v1, 107 calificadas, 0 creadas después del inicio; caso Suggs/Wagner reproducido |
| T121 | 7 | Simulación de puntos, rebotes y asistencias | 🧪 | 80 % | #87 | Simulación conjunta por jugador (cópula gaussiana: marginales de playermodel + correlación de rangos de sus juegos) en la pantalla de cada prop: líneas, combos, doble-doble | Validación prospectiva contra el mercado | datos futuros | Pantalla abierta y sin errores en 8 combinaciones de navegador y tema |
| T122 | 7 | Simulación de yardas, recepciones y TD | 🧪 | 80 % | #87 | Simulación conjunta por jugador (cópula gaussiana: marginales de playermodel + correlación de rangos de sus juegos) en la pantalla de cada prop: líneas, combos, doble-doble | Validación prospectiva contra el mercado | datos futuros | Pantalla abierta y sin errores en 8 combinaciones de navegador y tema |
| T123 | 7 | Simulación por mitades y cuartos | 🧪 | 85 % | #72, #73 | — | Calificar | datos futuros | Pantalla abierta y sin errores en 8 combinaciones de navegador y tema |
| T124 | 7 | Escenarios alternativos de alineaciones | 🧪 | 85 % | #104, #105 | Lineup Impact Engine (li-v1): proyección con y sin cada ausente, por minutos; el usuario elige quién falta | Validación prospectiva contra Pinnacle | datos futuros | 272 predicciones li-v1, 107 calificadas, 0 creadas después del inicio; caso Suggs/Wagner reproducido |
| T125 | 7 | Correlación entre mercados | ✅ | 90 % | #91, #95 | Exp. 26 y 28: dependencia jugador–equipo medida y usada en el SGP Lab (patas «anota» y «remata 2+» de un jugador de fútbol, EXPERIMENTAL) como razón de momios: en «anota + su equipo 2+» con equipos favoritos da 14.2 % cuando pasó 14.1 % (lift directo 15.8 %, multiplicar 10.8 %). Lo no medido no se calcula | Medir la relación entre dos jugadores del mismo partido (se puede con fut_jp). Precios SGP para medir EV: sin fuente gratis | ejecutable | Pantalla abierta y sin errores en 8 combinaciones de navegador y tema |
| T126 | 7 | Probabilidades conjuntas para SGP | 🧪 | 70 % | #74 | — | Precios SGP | externa (sin fuente gratis) | Pantalla abierta y sin errores en 8 combinaciones de navegador y tema |
| T127 | 7 | Pruebas de convergencia | ✅ | 100 % | sin cambio | — | — | ninguna | Pantalla abierta y sin errores en 8 combinaciones de navegador y tema |
| T128 | 7 | Incertidumbre de parámetros | ✅ | 90 % | #77 | Monte Carlo re-muestrea las desviaciones según su n (χ²) | — | ninguna | Pantalla abierta y sin errores en 8 combinaciones de navegador y tema |
| T129 | 8 | Probabilidad estimada | ✅ | 95 % | sin cambio | — | — | ninguna | 951 cifras del asistente rastreadas a su dato; fórmulas recalculadas aparte |
| T130 | 8 | Intervalo de incertidumbre | ✅ | 95 % | #87 | Intervalo del 80 % (p10–p90) por estadística en la simulación del jugador (#87); córners y tarjetas con distribución (#86) | — | — | Pantalla abierta y sin errores en 8 combinaciones de navegador y tema |
| T131 | 8 | Probabilidad implícita | ✅ | 95 % | sin cambio | — | — | ninguna | 951 cifras del asistente rastreadas a su dato; fórmulas recalculadas aparte |
| T132 | 8 | Probabilidad sin margen | ✅ | 95 % | sin cambio | — | — | ninguna | 951 cifras del asistente rastreadas a su dato; fórmulas recalculadas aparte |
| T133 | 8 | Cuota justa | ✅ | 95 % | sin cambio | — | — | ninguna | 951 cifras del asistente rastreadas a su dato; fórmulas recalculadas aparte |
| T134 | 8 | Edge | ✅ | 90 % | sin cambio | — | — | ninguna | 951 cifras del asistente rastreadas a su dato; fórmulas recalculadas aparte |
| T135 | 8 | EV | ✅ | 95 % | sin cambio | — | — | ninguna | 951 cifras del asistente rastreadas a su dato; fórmulas recalculadas aparte |
| T136 | 8 | Calidad de la evidencia | 🧪 | 80 % | sin cambio | — | Semanas de datos | datos futuros | Pantalla abierta y sin errores en 8 combinaciones de navegador y tema |
| T137 | 8 | Calidad de los datos | ✅ | 85 % | sin cambio | — | — | ninguna | Pantalla abierta y sin errores en 8 combinaciones de navegador y tema |
| T138 | 8 | Línea de apertura | ✅ | 85 % | sin cambio | — | — | ninguna | 577,303 líneas y 84,774 repartos guardados; 34 cuotas de DraftKings contra ESPN: 0 invertidas |
| T139 | 8 | Línea actual | ✅ | 90 % | sin cambio | — | — | ninguna | 577,303 líneas y 84,774 repartos guardados; 34 cuotas de DraftKings contra ESPN: 0 invertidas |
| T140 | 8 | Línea de cierre real | ✅ | 90 % | #77 | Cierre de Pinnacle visible en el detalle de la apuesta | — | ninguna | 577,303 líneas y 84,774 repartos guardados; 34 cuotas de DraftKings contra ESPN: 0 invertidas |
| T141 | 8 | Momio de apertura | ✅ | 85 % | sin cambio | — | — | ninguna | 577,303 líneas y 84,774 repartos guardados; 34 cuotas de DraftKings contra ESPN: 0 invertidas |
| T142 | 8 | Momio actual | ✅ | 90 % | sin cambio | — | — | ninguna | 577,303 líneas y 84,774 repartos guardados; 34 cuotas de DraftKings contra ESPN: 0 invertidas |
| T143 | 8 | Momio de cierre real | ✅ | 90 % | #77 | Cierre de Pinnacle (línea y momio) en el detalle | — | ninguna | 577,303 líneas y 84,774 repartos guardados; 34 cuotas de DraftKings contra ESPN: 0 invertidas |
| T144 | 8 | Argumentos a favor | ✅ | 85 % | sin cambio | — | — | ninguna | Pantalla abierta y sin errores en 8 combinaciones de navegador y tema |
| T145 | 8 | Argumentos en contra | ✅ | 85 % | sin cambio | — | — | ninguna | Pantalla abierta y sin errores en 8 combinaciones de navegador y tema |
| T146 | 8 | Fuentes utilizadas | ✅ | 85 % | sin cambio | — | — | ninguna | Pantalla abierta y sin errores en 8 combinaciones de navegador y tema |
| T147 | 8 | Explicación de cómo se obtuvo | ✅ | 90 % | sin cambio | — | — | ninguna | Pantalla abierta y sin errores en 8 combinaciones de navegador y tema |
| T148 | 8 | Estado de validación del modelo | ✅ | 85 % | sin cambio | — | — | ninguna | Pantalla abierta y sin errores en 8 combinaciones de navegador y tema |
| T149 | 8 | Clasificación CON VALOR / INCLINACIÓN / PASS | ✅ | 95 % | sin cambio | — | — | ninguna | Contrato central: 24 picks con estado (8 ESPERAR, 16 INVALIDADO, 0 APROBADO) |
| T150 | 9 | Backtesting cronológico | ✅ | 100 % | sin cambio | — | — | ninguna | Pantalla abierta y sin errores en 8 combinaciones de navegador y tema |
| T151 | 9 | Walk-forward validation | ✅ | 100 % | sin cambio | — | — | ninguna | Pantalla abierta y sin errores en 8 combinaciones de navegador y tema |
| T152 | 9 | Pruebas fuera de muestra | ✅ | 100 % | sin cambio | — | — | ninguna | Pantalla abierta y sin errores en 8 combinaciones de navegador y tema |
| T153 | 9 | Simulación prospectiva | ✅ | 100 % | #77 | Evaluación automática con revisiones a 150/300/600/1200 y alertas | — | ninguna | Ningún modelo propio supera a Pinnacle; Métricas ya no dice «mejor» sin un intervalo que lo respalde |
| T154 | 9 | Predicciones congeladas antes del partido | ✅ | 95 % | sin cambio | — | — | ninguna | Datos futuros corrompidos a propósito: 191 proyecciones previas, 0 cambiaron |
| T155 | 9 | Prevención de data leakage | ✅ | 95 % | sin cambio | — | — | ninguna | Datos futuros corrompidos a propósito: 191 proyecciones previas, 0 cambiaron |
| T156 | 9 | Prevención de sobreajuste | ✅ | 90 % | sin cambio | — | — | ninguna | Pantalla abierta y sin errores en 8 combinaciones de navegador y tema |
| T157 | 9 | Ablation testing | ✅ | 90 % | #88 | Exp. 25 (lab/ablacion.py): ablación por grupo de variables con IC bootstrap en NFL y fútbol | Repetir en NBA cuando haya bitácoras guardadas | datos futuros | Pantalla abierta y sin errores en 8 combinaciones de navegador y tema |
| T158 | 9 | Permutation Importance | ✅ | 90 % | #88 | Exp. 25: permutation importance en NFL (yardas, recepciones) y fútbol (remates) | NBA y NHL con más datos | datos futuros | Pantalla abierta y sin errores en 8 combinaciones de navegador y tema |
| T159 | 9 | SHAP | ✅ | 100 % | #77 | Habilitado en Actions. Exp. 23: la variable dominante es la apertura de Pinnacle | — | ninguna | Pantalla abierta y sin errores en 8 combinaciones de navegador y tema |
| T160 | 9 | Calibración de probabilidades | ✅ | 90 % | sin cambio | — | — | ninguna | Pantalla abierta y sin errores en 8 combinaciones de navegador y tema |
| T161 | 9 | Corrección por comparaciones múltiples | ✅ | 100 % | sin cambio | — | — | ninguna | Pantalla abierta y sin errores en 8 combinaciones de navegador y tema |
| T162 | 9 | Comparación contra modelos básicos | ✅ | 100 % | sin cambio | — | — | ninguna | Pantalla abierta y sin errores en 8 combinaciones de navegador y tema |
| T163 | 9 | Comparación contra Pinnacle | ✅ | 100 % | sin cambio | — | — | ninguna | Ningún modelo propio supera a Pinnacle; Métricas ya no dice «mejor» sin un intervalo que lo respalde |
| T164 | 9 | Registro de experimentos exitosos y fallidos | ✅ | 100 % | sin cambio | — | — | ninguna | Pantalla abierta y sin errores en 8 combinaciones de navegador y tema |
| T165 | 10 | Porcentaje de acierto | ✅ | 100 % | sin cambio | — | — | ninguna | Recalculado aparte: ROI −4.23 % (1,162 con precio), intervalos de Wilson iguales |
| T166 | 10 | ROI simulado | ✅ | 90 % | sin cambio | — | — | ninguna | Recalculado aparte: ROI −4.23 % (1,162 con precio), intervalos de Wilson iguales |
| T167 | 10 | CLV | ✅ | 95 % | #71 | — | — | ninguna | 78 cierres corregidos con el original guardado en clv_correcciones |
| T168 | 10 | Brier Score | ✅ | 90 % | sin cambio | — | — | ninguna | Recalculado aparte: ROI −4.23 % (1,162 con precio), intervalos de Wilson iguales |
| T169 | 10 | Log Loss | ✅ | 90 % | sin cambio | — | — | ninguna | Recalculado aparte: ROI −4.23 % (1,162 con precio), intervalos de Wilson iguales |
| T170 | 10 | MAE | ✅ | 90 % | sin cambio | — | — | ninguna | Recalculado aparte: ROI −4.23 % (1,162 con precio), intervalos de Wilson iguales |
| T171 | 10 | RMSE | ✅ | 80 % | sin cambio | — | — | ninguna | Recalculado aparte: ROI −4.23 % (1,162 con precio), intervalos de Wilson iguales |
| T172 | 10 | Drawdown máximo | ✅ | 90 % | sin cambio | — | — | ninguna | Recalculado aparte: ROI −4.23 % (1,162 con precio), intervalos de Wilson iguales |
| T173 | 10 | Intervalos de confianza | ✅ | 90 % | sin cambio | — | — | ninguna | Recalculado aparte: ROI −4.23 % (1,162 con precio), intervalos de Wilson iguales |
| T174 | 10 | Rendimiento por deporte | ✅ | 90 % | sin cambio | — | — | ninguna | Recalculado aparte: ROI −4.23 % (1,162 con precio), intervalos de Wilson iguales |
| T175 | 10 | Rendimiento por liga | ✅ | 90 % | #75 | — | — | ninguna | Recalculado aparte: ROI −4.23 % (1,162 con precio), intervalos de Wilson iguales |
| T176 | 10 | Rendimiento por mercado | ✅ | 85 % | sin cambio | — | — | ninguna | Recalculado aparte: ROI −4.23 % (1,162 con precio), intervalos de Wilson iguales |
| T177 | 10 | Rendimiento por modelo | ✅ | 95 % | #77 | Evaluación automática por modelo y versión en Métricas | — | ninguna | Ningún modelo propio supera a Pinnacle; Métricas ya no dice «mejor» sin un intervalo que lo respalde |
| T178 | 10 | Rendimiento por rango de momios | ✅ | 90 % | #75 | — | — | ninguna | Recalculado aparte: ROI −4.23 % (1,162 con precio), intervalos de Wilson iguales |
| T179 | 10 | Rendimiento por rango de probabilidad | ✅ | 90 % | #75 | — | — | ninguna | Recalculado aparte: ROI −4.23 % (1,162 con precio), intervalos de Wilson iguales |
| T180 | 10 | Curvas de calibración | ✅ | 90 % | #75 | — | — | ninguna | Recalculado aparte: ROI −4.23 % (1,162 con precio), intervalos de Wilson iguales |
| T181 | 10 | Tamaño de muestra | ✅ | 100 % | sin cambio | — | — | ninguna | Recalculado aparte: ROI −4.23 % (1,162 con precio), intervalos de Wilson iguales |
| T182 | 10 | Estabilidad temporal | ✅ | 85 % | #75 | — | — | ninguna | Recalculado aparte: ROI −4.23 % (1,162 con precio), intervalos de Wilson iguales |
| T183 | 11 | Escáner integral de mercados | ✅ | 85 % | #76 | — | — | ninguna | Filtros y orden pulsados uno por uno; el Escáner ahora lleva el estado del contrato |
| T184 | 11 | Player Props | ✅ | 85 % | sin cambio | — | — | ninguna | Pantalla abierta y sin errores en 8 combinaciones de navegador y tema |
| T185 | 11 | Mercados por equipo | ✅ | 75 % | sin cambio | — | — | ninguna | Pantalla abierta y sin errores en 8 combinaciones de navegador y tema |
| T186 | 11 | Movimientos | ✅ | 90 % | sin cambio | — | — | ninguna | 577,303 líneas y 84,774 repartos guardados; 34 cuotas de DraftKings contra ESPN: 0 invertidas |
| T187 | 11 | SGP Lab | 🧪 | 70 % | #74 | — | Precios | externa (sin fuente gratis) | Pantalla abierta y sin errores en 8 combinaciones de navegador y tema |
| T188 | 11 | Laboratorio de modelos | ✅ | 100 % | #77 | Experimentos 18-23 en la página | — | ninguna | Pantalla abierta y sin errores en 8 combinaciones de navegador y tema |
| T189 | 11 | Simulación por partido | ✅ | 95 % | #72 | — | — | ninguna | Pestaña Simulación abierta en partidos de NFL, NBA y fútbol; 328 simulaciones registradas |
| T190 | 11 | Récord histórico | ✅ | 95 % | sin cambio | — | — | ninguna | Pantalla abierta y sin errores en 8 combinaciones de navegador y tema |
| T191 | 11 | Rendimiento por mercado | ✅ | 80 % | sin cambio | — | — | ninguna | Pantalla abierta y sin errores en 8 combinaciones de navegador y tema |
| T192 | 11 | Comparador de momios entre casas | ✅ | 90 % | sin cambio | — | — | ninguna | 577,303 líneas y 84,774 repartos guardados; 34 cuotas de DraftKings contra ESPN: 0 invertidas |
| T193 | 11 | Filtros (deporte, liga, mercado, jugador, prob., EV) | ✅ | 95 % | #92, #96 | Chips de deporte y liga del sistema de diseño en el Escáner; el número de cada chip es lo que se lista al tocarlo (#96); revisado claro/oscuro, 400 px y escritorio | — | ninguna | Filtros y orden pulsados uno por uno; el Escáner ahora lleva el estado del contrato |
| T194 | 11 | Ordenar por probabilidad de acierto | ✅ | 90 % | #76 | — | — | ninguna | Filtros y orden pulsados uno por uno; el Escáner ahora lleva el estado del contrato |
| T195 | 11 | Ordenar por valor esperado | ✅ | 90 % | #76 | — | — | ninguna | Filtros y orden pulsados uno por uno; el Escáner ahora lleva el estado del contrato |
| T196 | 11 | Mercado mejor evaluado de cada partido | ✅ | 90 % | sin cambio | — | — | ninguna | Filtros y orden pulsados uno por uno; el Escáner ahora lleva el estado del contrato |
| T197 | 11 | Actualizaciones automáticas | ✅ | 95 % | sin cambio | — | — | ninguna | 99 de 99 corridas buenas; publicación cada 12.3 min (p95 13.4) |
| T198 | 11 | Persistencia de la base de datos | ✅ | 95 % | #71 | — | — | ninguna | Respaldo del 24-dic: huella e integridad correctas, restaurado en 7 s, 0 filas perdidas |
| T199 | 11 | Respaldos y recuperación | ✅ | 95 % | #71 | — | — | ninguna | Respaldo del 24-dic: huella e integridad correctas, restaurado en 7 s, 0 filas perdidas |
| T200 | 11 | Funcionamiento sin tu computadora | ✅ | 100 % | sin cambio | — | — | ninguna | 99 de 99 corridas buenas; publicación cada 12.3 min (p95 13.4) |
| T201 | 12 | Explicar por qué ningún experimento superó a Pinnacle | 🟡 | 60 % | sin cambio | — | Prueba directa con alineaciones | datos futuros | Pantalla abierta y sin errores en 8 combinaciones de navegador y tema |
| T202 | 12 | Variables que sí aportaron | ✅ | 85 % | sin cambio | — | — | ninguna | Pantalla abierta y sin errores en 8 combinaciones de navegador y tema |
| T203 | 12 | Datos que faltan | ✅ | 90 % | sin cambio | — | — | ninguna | Pantalla abierta y sin errores en 8 combinaciones de navegador y tema |
| T204 | 12 | Segmentos donde el modelo propio fue mejor | ✅ | 90 % | #75 | — | Más registros | datos futuros | Pantalla abierta y sin errores en 8 combinaciones de navegador y tema |
| T205 | 12 | Modelos híbridos | ✅ | 100 % | sin cambio | — | — | ninguna | Pantalla abierta y sin errores en 8 combinaciones de navegador y tema |
| T206 | 12 | Consenso entre casas | ✅ | 90 % | #75 | — | Repetir | datos futuros | Pantalla abierta y sin errores en 8 combinaciones de navegador y tema |
| T207 | 12 | Validar hándicap de córners | 🧪 | 20 % | sin cambio | — | Semanas | datos futuros | 0 calificados: Pinnacle no ha publicado la línea en partidos seguidos |
| T208 | 12 | Validar anotador de TD | 🧪 | 20 % | sin cambio | — | Semanas | datos futuros | 32 registradas con la versión congelada, 0 calificadas |
| T209 | 12 | ¿Comparar contra Pinnacle genera rentabilidad? | ✅ | 95 % | #77 | Exp. 22 con 13,265 partidos: NO demostrado; más EV = más pérdida | — | ninguna | Pantalla abierta y sin errores en 8 combinaciones de navegador y tema |
| T210 | 12 | Confirmar integración del PR #70 | ✅ | 100 % | sin cambio | — | — | ninguna | Pantalla abierta y sin errores en 8 combinaciones de navegador y tema |
