# Registro de tareas NRNM (210, con identificador único)

Actualizado: 23-dic-2026 (PR #90–#96; generado desde `registro_tareas.json`). Desarrollo técnico promedio: **79.3 %**.

| Estado | Tareas |
|---|---|
| ✅ | 124 |
| 🧪 | 61 |
| 🟡 | 15 |
| ⛔ | 9 |
| 🔴 | 1 |

| Qué falta (tipo) | Tareas |
|---|---|
| ninguna | 134 |
| datos futuros | 42 |
| externa (sin fuente gratis) | 21 |
| científico | 8 |
| externa | 1 |
| externa (recursos) | 1 |
| ejecutable | 1 |
| — | 1 |
| merge pendiente (usuario) | 1 |

«datos futuros» = la infraestructura ya registra y califica sola; falta que pasen partidos. «externa» = no existe fuente gratuita y autorizada (comprobado). «ejecutable» = trabajo que todavía se puede hacer con lo disponible.

| ID | Sección | Tarea | Estado | % | PR | Evidencia | Falta | Tipo |
|---|---|---|---|---|---|---|---|---|
| T001 | 1 | Moneyline (1X2) | ✅ | 90 % | sin cambio | — | — | ninguna |
| T002 | 1 | Doble oportunidad | ✅ | 85 % | #77 | Rendimiento por mercado extra en Métricas (doble oportunidad, DNB…) | Significancia: datos futuros | datos futuros |
| T003 | 1 | Empate no apuesta (DNB) | ✅ | 85 % | #77 | Igual | Significancia: datos futuros | datos futuros |
| T004 | 1 | Hándicap asiático | ✅ | 85 % | sin cambio | — | — | ninguna |
| T005 | 1 | Hándicap europeo (3 vías) | 🧪 | 70 % | #72 | — | Precio verificable | externa (sin fuente gratis) |
| T006 | 1 | Ambos anotan | ✅ | 80 % | #77 | Ambos anotan con su récord propio en Métricas (extras por mercado) | Significancia: datos futuros | datos futuros |
| T007 | 1 | Goles totales | ✅ | 90 % | sin cambio | — | — | ninguna |
| T008 | 1 | Goles por equipo | ✅ | 75 % | #77 | Goles/puntos por equipo con récord propio en Métricas | Significancia: datos futuros | datos futuros |
| T009 | 1 | Goles por mitades | 🧪 | 75 % | #72 | — | Precio; 200 partidos para el reparto | externa (sin fuente gratis) |
| T010 | 1 | Córners totales | 🧪 | 70 % | sin cambio | — | Llegar a 150 calificados | datos futuros |
| T011 | 1 | Córners por equipo | 🧪 | 70 % | sin cambio | — | 150 calificados | datos futuros |
| T012 | 1 | Hándicap de córners | 🧪 | 40 % | sin cambio | — | Que Pinnacle publique la línea y se acumulen partidos | datos futuros |
| T013 | 1 | Córners por mitades | ⛔ | 0 % | sin cambio | — | — | científico |
| T014 | 1 | Tarjetas totales | 🧪 | 65 % | sin cambio | — | 150 calificados | datos futuros |
| T015 | 1 | Tarjetas por equipo | 🧪 | 65 % | sin cambio | — | 150 calificados | datos futuros |
| T016 | 1 | Hándicap de tarjetas | 🧪 | 30 % | sin cambio | — | Probarlo y acumular datos | datos futuros |
| T017 | 1 | Tarjetas por jugador | 🧪 | 70 % | #72 | — | Registros contra precio (fj_preds) | externa (sin fuente gratis) |
| T018 | 1 | Tarjetas por mitades | ⛔ | 0 % | sin cambio | — | — | científico |
| T019 | 1 | Remates por jugador | 🧪 | 85 % | #77 | El precio de DraftKings del mismo momento se guarda en fj_preds y la evaluación automática lo compara | Calificados (datos futuros) | datos futuros |
| T020 | 1 | Remates a puerta por jugador | 🧪 | 85 % | #77 | Igual | Calificados (datos futuros) | datos futuros |
| T021 | 1 | Remates por equipo | 🧪 | 70 % | #77 | Exp. 24: la suma de jugadores es peor que la media del equipo; la app ahora muestra la media del equipo | Precio de remates por equipo: sin fuente gratis (externa) | externa (sin fuente gratis) |
| T022 | 1 | Remates a puerta por equipo | 🧪 | 70 % | #77 | Igual | Igual | externa (sin fuente gratis) |
| T023 | 1 | Goleadores | 🧪 | 85 % | #77 | Igual | Calificados (datos futuros) | datos futuros |
| T024 | 1 | Asistencias | 🟡 | 45 % | #72 | — | Datos de creación de ocasiones | externa (sin fuente gratis) |
| T025 | 1 | Jugador anota o asiste | 🟡 | 40 % | #72 | — | Modelo de asistencias | externa (sin fuente gratis) |
| T026 | 1 | Faltas cometidas y recibidas | 🧪 | 75 % | #72 | — | Precio | externa (sin fuente gratis) |
| T027 | 1 | Atajadas de porteros | 🧪 | 70 % | #72 | — | Precio | externa (sin fuente gratis) |
| T028 | 1 | Porterías a cero | 🧪 | 70 % | #72 | — | Calificar | datos futuros |
| T029 | 2 | Puntos por jugador | ✅ | 80 % | sin cambio | — | — | ninguna |
| T030 | 2 | Rebotes | ✅ | 80 % | sin cambio | — | — | ninguna |
| T031 | 2 | Asistencias | ✅ | 80 % | sin cambio | — | — | ninguna |
| T032 | 2 | Puntos + rebotes + asistencias | ✅ | 85 % | #77 | La correlación ya entra: el modelo proyecta la suma juego por juego (varianza real del combinado) | — | ninguna |
| T033 | 2 | Puntos + rebotes | ✅ | 80 % | sin cambio | — | — | ninguna |
| T034 | 2 | Puntos + asistencias | ✅ | 80 % | sin cambio | — | — | ninguna |
| T035 | 2 | Rebotes + asistencias | ✅ | 80 % | sin cambio | — | — | ninguna |
| T036 | 2 | Triples anotados | ✅ | 80 % | sin cambio | — | — | ninguna |
| T037 | 2 | Intentos de triples | 🟡 | 40 % | #73 | — | Precio y validación | externa (sin fuente gratis) |
| T038 | 2 | Intentos de tiros de campo | 🟡 | 40 % | #73 | — | Igual | externa (sin fuente gratis) |
| T039 | 2 | Robos | ✅ | 75 % | sin cambio | — | — | ninguna |
| T040 | 2 | Bloqueos | ✅ | 75 % | sin cambio | — | — | ninguna |
| T041 | 2 | Pérdidas | ✅ | 75 % | sin cambio | — | — | ninguna |
| T042 | 2 | Doble-doble | 🟡 | 40 % | #73 | — | Modelo en la app y precio | externa (sin fuente gratis) |
| T043 | 2 | Triple-doble | 🟡 | 35 % | #73 | — | Muestra | datos futuros |
| T044 | 2 | Puntos totales por equipo | ✅ | 75 % | sin cambio | — | — | ninguna |
| T045 | 2 | Moneyline por mitades y cuartos | 🧪 | 85 % | #77 | Récord por periodo (mitades, cuartos) en Métricas | Significancia: datos futuros | datos futuros |
| T046 | 2 | Hándicaps por mitades y cuartos | 🧪 | 85 % | #77 | Igual | Significancia: datos futuros | datos futuros |
| T047 | 2 | Over/Under por mitades y cuartos | 🧪 | 85 % | #77 | Igual | Significancia: datos futuros | datos futuros |
| T048 | 3 | Yardas de pase | 🧪 | 60 % | sin cambio | — | — | ninguna |
| T049 | 3 | Yardas terrestres | 🧪 | 60 % | sin cambio | — | — | ninguna |
| T050 | 3 | Yardas de recepción | 🧪 | 60 % | sin cambio | — | — | ninguna |
| T051 | 3 | Recepciones | 🧪 | 60 % | sin cambio | — | — | ninguna |
| T052 | 3 | Pases completados | 🧪 | 60 % | sin cambio | — | — | ninguna |
| T053 | 3 | Intentos de pase | 🧪 | 60 % | sin cambio | — | — | ninguna |
| T054 | 3 | Intentos de carrera | 🧪 | 85 % | #77 | Versión independiente nfl-acarreos-v2 en la app (nflverse diario), registrada contra Pinnacle en exp_preds y calificada sola; pm-v1 sin tocar | — | ninguna |
| T055 | 3 | Yardas terrestres + recepción | 🟡 | 60 % | #77 | Nombres de Pinnacle mapeados: si la publica, entra en pm_preds | Que Pinnacle la publique (externa) | externa (sin fuente gratis) |
| T056 | 3 | Touchdowns de pase | 🧪 | 60 % | sin cambio | — | — | ninguna |
| T057 | 3 | Anotador de touchdown | 🧪 | 60 % | #70 (congelado) | — | 150 calificados | datos futuros |
| T058 | 3 | Intercepciones | 🧪 | 60 % | sin cambio | — | — | ninguna |
| T059 | 3 | Tackles | 🧪 | 80 % | #77 | nfl-tackles-v1 en la app con nflverse diario; registro contra Pinnacle cuando publique la prop | Precio: Pinnacle casi no publica tackles | externa (sin fuente gratis) |
| T060 | 3 | Recepción más larga | 🧪 | 80 % | #77 | nfl-rec-larga-v1 (máximo de n recepciones) en la app con jugada por jugada diaria | Calificados contra Pinnacle (datos futuros) | datos futuros |
| T061 | 3 | Carrera más larga | 🧪 | 80 % | #77 | nfl-car-larga-v1 en la app | Calificados contra Pinnacle (datos futuros) | datos futuros |
| T062 | 3 | Pase completo más largo | 🧪 | 70 % | #77 | nfl-pase-largo-v1 en la app (jugada por jugada), registrado contra Pinnacle | Calificados (datos futuros) | datos futuros |
| T063 | 3 | Puntos por equipo | ✅ | 70 % | sin cambio | — | — | ninguna |
| T064 | 3 | Touchdowns por equipo | 🧪 | 70 % | #73 | — | Precio | externa (sin fuente gratis) |
| T065 | 3 | Moneyline por mitades | 🟡 | 60 % | sin cambio | — | — | ninguna |
| T066 | 3 | Hándicaps por mitades | 🟡 | 60 % | sin cambio | — | — | ninguna |
| T067 | 3 | Totales por mitades y cuartos | 🧪 | 75 % | #73 | — | — | ninguna |
| T068 | 4 | NRNM Core | ✅ | 90 % | sin cambio | — | — | ninguna |
| T069 | 4 | NRNM Goals | 🧪 | 60 % | sin cambio | — | — | ninguna |
| T070 | 4 | NRNM Corners | 🧪 | 70 % | sin cambio | — | 150 calificados | datos futuros |
| T071 | 4 | NRNM Cards | 🧪 | 65 % | sin cambio | — | 150 calificados | datos futuros |
| T072 | 4 | NRNM Shots | 🧪 | 80 % | #77 | Igual | Calificados (datos futuros) | datos futuros |
| T073 | 4 | NRNM NBA Props | 🧪 | 50 % | sin cambio | — | Minutos/alineación históricos | datos futuros |
| T074 | 4 | NRNM NFL Props | 🧪 | 55 % | sin cambio | — | — | ninguna |
| T075 | 4 | NRNM Team Totals | 🟡 | 60 % | sin cambio | — | — | ninguna |
| T076 | 4 | NRNM Periods | 🧪 | 75 % | #72, #73 | — | — | ninguna |
| T077 | 4 | NRNM Live | 🟡 | 45 % | #77 | Probabilidad en vivo de ESPN (etiquetada, nunca pick) | Precios en vivo: sin fuente gratis autorizada (externa) | externa (sin fuente gratis) |
| T078 | 4 | NRNM SGP | 🧪 | 70 % | #74 | — | Precios SGP | externa (sin fuente gratis) |
| T079 | 4 | Híbridos Pinnacle + propias | ⛔ | 100 % | sin cambio | — | — | científico |
| T080 | 4 | Consenso de probabilidades entre casas | ⛔ | 100 % | #75 | — | Repetir con más datos | científico |
| T081 | 5 | Últimos 5, 10, 20 y 30 partidos | ✅ | 85 % | #77 | Modelos nuevos usan EWMA (vida media 20 en fútbol, 4 en NFL); el genérico de NBA/NFL no se cambia porque pm-v1 está congelado en evaluación | — | ninguna |
| T082 | 5 | Rendimiento durante la temporada | ✅ | 90 % | sin cambio | — | — | ninguna |
| T083 | 5 | Rendimiento local y visitante | ✅ | 85 % | sin cambio | — | — | ninguna |
| T084 | 5 | Calidad de los rivales | ✅ | 75 % | sin cambio | — | — | ninguna |
| T085 | 5 | Alineaciones confirmadas y proyectadas | ✅ | 90 % | #88 | Exp. 25: la alineación confirmada (titular) es la variable que más aporta al modelo de remates (−8.9 % de devianza sin ella); el modelo de fútbol por jugador ya la usa | Alineaciones proyectadas en NBA/NFL dentro de los modelos | externa |
| T086 | 5 | Lesiones y suspensiones | ✅ | 80 % | sin cambio | — | Suspensiones de fútbol | externa (sin fuente gratis) |
| T087 | 5 | Descanso y fatiga | ✅ | 80 % | sin cambio | — | — | ninguna |
| T088 | 5 | Cambios tácticos | ⛔ | 0 % | sin cambio | — | — | externa (recursos) |
| T089 | 5 | Cambios de rol de jugadores | 🟡 | 50 % | #77 | Minutos proyectados de NBA guardados con hora (nba_min_snap) | Acumular partidos (datos futuros) | datos futuros |
| T090 | 5 | Regresión a la media | ✅ | 85 % | sin cambio | — | — | ninguna |
| T091 | 5 | Contexto del marcador | 🟡 | 25 % | sin cambio | — | — | ninguna |
| T092 | 5 | Estadísticas avanzadas por deporte | 🧪 | 70 % | #77 | nflverse jugada por jugada diaria en la base (nfl_jp) | NBA avanzada: stats.nba.com bloqueado (externa) | externa (sin fuente gratis) |
| T093 | 5 | Movimiento de líneas | ✅ | 90 % | sin cambio | — | — | ninguna |
| T094 | 5 | Movimiento de momios | ✅ | 90 % | sin cambio | — | — | ninguna |
| T095 | 5 | Reverse Line Movement | ✅ | 80 % | sin cambio | — | — | ninguna |
| T096 | 5 | Porcentaje de tickets | ✅ | 85 % | sin cambio | — | — | ninguna |
| T097 | 5 | Porcentaje de dinero | ✅ | 85 % | sin cambio | — | — | ninguna |
| T098 | 5 | Consenso del mercado | ✅ | 75 % | sin cambio | — | — | ninguna |
| T099 | 5 | Comparación entre casas | ✅ | 90 % | sin cambio | — | — | ninguna |
| T100 | 6 | Poisson | ✅ | 100 % | sin cambio | — | — | ninguna |
| T101 | 6 | Poisson bivariado | ⛔ | 100 % | sin cambio | — | — | científico |
| T102 | 6 | Dixon-Coles | ✅ | 100 % | sin cambio | — | — | ninguna |
| T103 | 6 | Binomial negativa | ✅ | 100 % | sin cambio | — | — | ninguna |
| T104 | 6 | Beta-binomial | ⛔ | 100 % | sin cambio | — | — | científico |
| T105 | 6 | Regresión logística | ✅ | 100 % | #77 | Logística M5 integrada en la app (#72) | — | ninguna |
| T106 | 6 | Regresión regularizada | 🧪 | 100 % | sin cambio | — | — | ninguna |
| T107 | 6 | Modelos bayesianos | 🧪 | 85 % | #90, #94 | Exp. 27 registrado como versión prospectiva aparte fj-bayes-v1 (exp_preds): se guarda antes de cada partido (48 h) en líneas 0.5/1.5/2.5 y en líneas reales, con el modelo actual al lado (p_base); se califica solo con fut_jp y se evalúa por partido y por jugador, no por línea (#94). Honesto: el −14.3 % es contra la media móvil; contra el modelo actual salió 1.1 % peor en 118 partidos ya jugados (IC 95 % −2.0 a −0.3). Modelo actual intacto | Acumular registros (revisión automática a 150 jugadores calificados); contra Pinnacle no hay precio de remates por jugador de fútbol en las fuentes autorizadas. MCMC completo no disponible sin costo | datos futuros |
| T108 | 6 | XGBoost | ✅ | 100 % | #77 | Habilitado gratis en GitHub Actions (lab-ml.yml). Exp. 23: peor que Pinnacle (−1.0 % log-loss) | — | ninguna |
| T109 | 6 | LightGBM | ✅ | 100 % | #77 | Habilitado en Actions. Exp. 23: peor que Pinnacle (−1.6 %) | — | ninguna |
| T110 | 6 | Modelos multivariados | 🧪 | 100 % | #74 | — | — | ninguna |
| T111 | 6 | Monte Carlo | ✅ | 100 % | sin cambio | — | — | ninguna |
| T112 | 6 | Distribuciones empíricas | 🧪 | 75 % | #73 | — | — | ninguna |
| T113 | 6 | Isotonic Regression | ⛔ | 100 % | sin cambio | — | — | científico |
| T114 | 6 | Platt Scaling | ⛔ | 100 % | sin cambio | — | — | científico |
| T115 | 7 | Simulación de marcadores | ✅ | 90 % | sin cambio | — | — | ninguna |
| T116 | 7 | Simulación de goles | ✅ | 90 % | sin cambio | — | — | ninguna |
| T117 | 7 | Simulación de córners | 🧪 | 80 % | #86 | Córners (total, por equipo, hándicap) y tarjetas en la pestaña Simulación de cada partido de fútbol, con el modelo cc-v1 sobre cc_games | Validación prospectiva cc-v1 (≥150 calificadas) | datos futuros |
| T118 | 7 | Simulación de tarjetas | 🧪 | 80 % | #86 | Córners (total, por equipo, hándicap) y tarjetas en la pestaña Simulación de cada partido de fútbol, con el modelo cc-v1 sobre cc_games | Validación prospectiva cc-v1 (≥150 calificadas) | datos futuros |
| T119 | 7 | Simulación de remates | 🧪 | 60 % | #72 | — | — | ninguna |
| T120 | 7 | Simulación de minutos de jugadores | 🟡 | 35 % | #77 | Historia de minutos proyectados de NBA guardándose | Acumular partidos (datos futuros) | datos futuros |
| T121 | 7 | Simulación de puntos, rebotes y asistencias | 🧪 | 80 % | #87 | Simulación conjunta por jugador (cópula gaussiana: marginales de playermodel + correlación de rangos de sus juegos) en la pantalla de cada prop: líneas, combos, doble-doble | Validación prospectiva contra el mercado | datos futuros |
| T122 | 7 | Simulación de yardas, recepciones y TD | 🧪 | 80 % | #87 | Simulación conjunta por jugador (cópula gaussiana: marginales de playermodel + correlación de rangos de sus juegos) en la pantalla de cada prop: líneas, combos, doble-doble | Validación prospectiva contra el mercado | datos futuros |
| T123 | 7 | Simulación por mitades y cuartos | 🧪 | 85 % | #72, #73 | — | Calificar | datos futuros |
| T124 | 7 | Escenarios alternativos de alineaciones | 🔴 | 0 % | sin cambio | — | — | ninguna |
| T125 | 7 | Correlación entre mercados | ✅ | 90 % | #91, #95 | Exp. 26 y 28: dependencia jugador–equipo medida y usada en el SGP Lab (patas «anota» y «remata 2+» de un jugador de fútbol, EXPERIMENTAL) como razón de momios: en «anota + su equipo 2+» con equipos favoritos da 14.2 % cuando pasó 14.1 % (lift directo 15.8 %, multiplicar 10.8 %). Lo no medido no se calcula | Medir la relación entre dos jugadores del mismo partido (se puede con fut_jp). Precios SGP para medir EV: sin fuente gratis | ejecutable |
| T126 | 7 | Probabilidades conjuntas para SGP | 🧪 | 70 % | #74 | — | Precios SGP | externa (sin fuente gratis) |
| T127 | 7 | Pruebas de convergencia | ✅ | 100 % | sin cambio | — | — | ninguna |
| T128 | 7 | Incertidumbre de parámetros | ✅ | 90 % | #77 | Monte Carlo re-muestrea las desviaciones según su n (χ²) | — | ninguna |
| T129 | 8 | Probabilidad estimada | ✅ | 95 % | sin cambio | — | — | ninguna |
| T130 | 8 | Intervalo de incertidumbre | ✅ | 95 % | #87 | Intervalo del 80 % (p10–p90) por estadística en la simulación del jugador (#87); córners y tarjetas con distribución (#86) | — | — |
| T131 | 8 | Probabilidad implícita | ✅ | 95 % | sin cambio | — | — | ninguna |
| T132 | 8 | Probabilidad sin margen | ✅ | 95 % | sin cambio | — | — | ninguna |
| T133 | 8 | Cuota justa | ✅ | 95 % | sin cambio | — | — | ninguna |
| T134 | 8 | Edge | ✅ | 90 % | sin cambio | — | — | ninguna |
| T135 | 8 | EV | ✅ | 95 % | sin cambio | — | — | ninguna |
| T136 | 8 | Calidad de la evidencia | 🧪 | 80 % | sin cambio | — | Semanas de datos | datos futuros |
| T137 | 8 | Calidad de los datos | ✅ | 85 % | sin cambio | — | — | ninguna |
| T138 | 8 | Línea de apertura | ✅ | 85 % | sin cambio | — | — | ninguna |
| T139 | 8 | Línea actual | ✅ | 90 % | sin cambio | — | — | ninguna |
| T140 | 8 | Línea de cierre real | ✅ | 90 % | #77 | Cierre de Pinnacle visible en el detalle de la apuesta | — | ninguna |
| T141 | 8 | Momio de apertura | ✅ | 85 % | sin cambio | — | — | ninguna |
| T142 | 8 | Momio actual | ✅ | 90 % | sin cambio | — | — | ninguna |
| T143 | 8 | Momio de cierre real | ✅ | 90 % | #77 | Cierre de Pinnacle (línea y momio) en el detalle | — | ninguna |
| T144 | 8 | Argumentos a favor | ✅ | 85 % | sin cambio | — | — | ninguna |
| T145 | 8 | Argumentos en contra | ✅ | 85 % | sin cambio | — | — | ninguna |
| T146 | 8 | Fuentes utilizadas | ✅ | 85 % | sin cambio | — | — | ninguna |
| T147 | 8 | Explicación de cómo se obtuvo | ✅ | 90 % | sin cambio | — | — | ninguna |
| T148 | 8 | Estado de validación del modelo | ✅ | 85 % | sin cambio | — | — | ninguna |
| T149 | 8 | Clasificación CON VALOR / INCLINACIÓN / PASS | ✅ | 95 % | sin cambio | — | — | ninguna |
| T150 | 9 | Backtesting cronológico | ✅ | 100 % | sin cambio | — | — | ninguna |
| T151 | 9 | Walk-forward validation | ✅ | 100 % | sin cambio | — | — | ninguna |
| T152 | 9 | Pruebas fuera de muestra | ✅ | 100 % | sin cambio | — | — | ninguna |
| T153 | 9 | Simulación prospectiva | ✅ | 100 % | #77 | Evaluación automática con revisiones a 150/300/600/1200 y alertas | — | ninguna |
| T154 | 9 | Predicciones congeladas antes del partido | ✅ | 95 % | sin cambio | — | — | ninguna |
| T155 | 9 | Prevención de data leakage | ✅ | 95 % | sin cambio | — | — | ninguna |
| T156 | 9 | Prevención de sobreajuste | ✅ | 90 % | sin cambio | — | — | ninguna |
| T157 | 9 | Ablation testing | ✅ | 90 % | #88 | Exp. 25 (lab/ablacion.py): ablación por grupo de variables con IC bootstrap en NFL y fútbol | Repetir en NBA cuando haya bitácoras guardadas | datos futuros |
| T158 | 9 | Permutation Importance | ✅ | 90 % | #88 | Exp. 25: permutation importance en NFL (yardas, recepciones) y fútbol (remates) | NBA y NHL con más datos | datos futuros |
| T159 | 9 | SHAP | ✅ | 100 % | #77 | Habilitado en Actions. Exp. 23: la variable dominante es la apertura de Pinnacle | — | ninguna |
| T160 | 9 | Calibración de probabilidades | ✅ | 90 % | sin cambio | — | — | ninguna |
| T161 | 9 | Corrección por comparaciones múltiples | ✅ | 100 % | sin cambio | — | — | ninguna |
| T162 | 9 | Comparación contra modelos básicos | ✅ | 100 % | sin cambio | — | — | ninguna |
| T163 | 9 | Comparación contra Pinnacle | ✅ | 100 % | sin cambio | — | — | ninguna |
| T164 | 9 | Registro de experimentos exitosos y fallidos | ✅ | 100 % | sin cambio | — | — | ninguna |
| T165 | 10 | Porcentaje de acierto | ✅ | 100 % | sin cambio | — | — | ninguna |
| T166 | 10 | ROI simulado | ✅ | 90 % | sin cambio | — | — | ninguna |
| T167 | 10 | CLV | ✅ | 95 % | #71 | — | — | ninguna |
| T168 | 10 | Brier Score | ✅ | 90 % | sin cambio | — | — | ninguna |
| T169 | 10 | Log Loss | ✅ | 90 % | sin cambio | — | — | ninguna |
| T170 | 10 | MAE | ✅ | 90 % | sin cambio | — | — | ninguna |
| T171 | 10 | RMSE | ✅ | 80 % | sin cambio | — | — | ninguna |
| T172 | 10 | Drawdown máximo | ✅ | 90 % | sin cambio | — | — | ninguna |
| T173 | 10 | Intervalos de confianza | ✅ | 90 % | sin cambio | — | — | ninguna |
| T174 | 10 | Rendimiento por deporte | ✅ | 90 % | sin cambio | — | — | ninguna |
| T175 | 10 | Rendimiento por liga | ✅ | 90 % | #75 | — | — | ninguna |
| T176 | 10 | Rendimiento por mercado | ✅ | 85 % | sin cambio | — | — | ninguna |
| T177 | 10 | Rendimiento por modelo | ✅ | 95 % | #77 | Evaluación automática por modelo y versión en Métricas | — | ninguna |
| T178 | 10 | Rendimiento por rango de momios | ✅ | 90 % | #75 | — | — | ninguna |
| T179 | 10 | Rendimiento por rango de probabilidad | ✅ | 90 % | #75 | — | — | ninguna |
| T180 | 10 | Curvas de calibración | ✅ | 90 % | #75 | — | — | ninguna |
| T181 | 10 | Tamaño de muestra | ✅ | 100 % | sin cambio | — | — | ninguna |
| T182 | 10 | Estabilidad temporal | ✅ | 85 % | #75 | — | — | ninguna |
| T183 | 11 | Escáner integral de mercados | ✅ | 85 % | #76 | — | — | ninguna |
| T184 | 11 | Player Props | ✅ | 85 % | sin cambio | — | — | ninguna |
| T185 | 11 | Mercados por equipo | ✅ | 75 % | sin cambio | — | — | ninguna |
| T186 | 11 | Movimientos | ✅ | 90 % | sin cambio | — | — | ninguna |
| T187 | 11 | SGP Lab | 🧪 | 70 % | #74 | — | Precios | externa (sin fuente gratis) |
| T188 | 11 | Laboratorio de modelos | ✅ | 100 % | #77 | Experimentos 18-23 en la página | — | ninguna |
| T189 | 11 | Simulación por partido | 🧪 | 85 % | #72 | — | Confirmar en el sitio tras el merge | merge pendiente (usuario) |
| T190 | 11 | Récord histórico | ✅ | 95 % | sin cambio | — | — | ninguna |
| T191 | 11 | Rendimiento por mercado | ✅ | 80 % | sin cambio | — | — | ninguna |
| T192 | 11 | Comparador de momios entre casas | ✅ | 90 % | sin cambio | — | — | ninguna |
| T193 | 11 | Filtros (deporte, liga, mercado, jugador, prob., EV) | ✅ | 95 % | #92, #96 | Chips de deporte y liga del sistema de diseño en el Escáner; el número de cada chip es lo que se lista al tocarlo (#96); revisado claro/oscuro, 400 px y escritorio | — | ninguna |
| T194 | 11 | Ordenar por probabilidad de acierto | ✅ | 90 % | #76 | — | — | ninguna |
| T195 | 11 | Ordenar por valor esperado | ✅ | 90 % | #76 | — | — | ninguna |
| T196 | 11 | Mercado mejor evaluado de cada partido | ✅ | 90 % | sin cambio | — | — | ninguna |
| T197 | 11 | Actualizaciones automáticas | ✅ | 95 % | sin cambio | — | — | ninguna |
| T198 | 11 | Persistencia de la base de datos | ✅ | 95 % | #71 | — | — | ninguna |
| T199 | 11 | Respaldos y recuperación | ✅ | 95 % | #71 | — | — | ninguna |
| T200 | 11 | Funcionamiento sin tu computadora | ✅ | 100 % | sin cambio | — | — | ninguna |
| T201 | 12 | Explicar por qué ningún experimento superó a Pinnacle | 🟡 | 60 % | sin cambio | — | Prueba directa con alineaciones | datos futuros |
| T202 | 12 | Variables que sí aportaron | ✅ | 85 % | sin cambio | — | — | ninguna |
| T203 | 12 | Datos que faltan | ✅ | 90 % | sin cambio | — | — | ninguna |
| T204 | 12 | Segmentos donde el modelo propio fue mejor | ✅ | 90 % | #75 | — | Más registros | datos futuros |
| T205 | 12 | Modelos híbridos | ✅ | 100 % | sin cambio | — | — | ninguna |
| T206 | 12 | Consenso entre casas | ✅ | 90 % | #75 | — | Repetir | datos futuros |
| T207 | 12 | Validar hándicap de córners | 🧪 | 20 % | sin cambio | — | Semanas | datos futuros |
| T208 | 12 | Validar anotador de TD | 🧪 | 20 % | sin cambio | — | Semanas | datos futuros |
| T209 | 12 | ¿Comparar contra Pinnacle genera rentabilidad? | ✅ | 95 % | #77 | Exp. 22 con 13,265 partidos: NO demostrado; más EV = más pérdida | — | ninguna |
| T210 | 12 | Confirmar integración del PR #70 | ✅ | 100 % | sin cambio | — | — | ninguna |
