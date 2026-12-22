# Fases 3 y 4 · NBA y NFL (22-dic-2026)

## NBA
| Tarea | Antes | Ahora | Qué es |
|---|---|---|---|
| Intentos de triples / de tiros de campo | 🔴 | 🟡 historial y modelo genérico (`fg3a`, `fga` desde «hechos-intentos» de ESPN); se guardan precios si DraftKings o PropLine los publican | Modelo propio genérico |
| Doble-doble / triple-doble | 🟡 sólo lab | 🟡 definidos en la app (`dd`, `td3`) y se guardan precios de PropLine si existen; el Monte Carlo correlacionado sigue en el laboratorio (no superó al independiente) | — |
| ML / hándicap / total de 2.º, 3.º y 4.º cuarto | 🟡 | 🧪 Pinnacle + Action Network por periodo (4-6) en Más mercados y calificación (el 4.º incluye tiempo extra, como Pinnacle); PropLine ya guardaba q2-q4. Simulación con reparto y desviación medidos por cuarto (n=291) | Derivado de Pinnacle |
| Combinados (PRA, PR, PA, RA) | ✅ precio | ✅ sin cambio: el modelo proyecta la suma juego por juego, así que la correlación ya está en su varianza (por eso la cópula del laboratorio sólo añadió +0.5 a +1.2 %) | Derivado de Pinnacle |
| Partido desequilibrado | 🔴 | 🧪 P(diferencia ≥ 15) desde el hándicap y la desviación medida | Derivado de Pinnacle |

**Qué haría falta para mejorar el modelo propio de NBA (ROI −23 % contra DraftKings; NO es un modelo validado):**
1. Minutos proyectados con historia: RotoWire da la proyección del día pero no se guardaba hacia atrás → empezar a guardarla por partido (como `lineup_snap`).
2. Titulares confirmados y ausencias de compañeros con hora: `inj_events` ya guarda cambios de estado; falta unirlos al reparto de minutos y uso del equipo.
3. Ritmo (posesiones) y eficiencia por alineación: stats.nba.com está bloqueado desde la nube; ESPN no da posesiones. Sin fuente gratis autorizada.
4. Contra el mercado: comparar contra el cierre de Pinnacle de cada prop (ya se guarda en `prop_odds`), no contra promedios.

## NFL
| Tarea | Antes | Ahora | Validación (exp. 18, prueba 2025-26 vs modelo simple) |
|---|---|---|---|
| Acarreos (prueba específica) | 🧪 sin prueba | ✅ probado: EWMA encogida +11.5 % (IC sin cruzar 0); los puntos implícitos no añaden (β=0) | `lab/resultados/nfl_extra.json` |
| Tackles | 🔴 | 🟡 probado en lab (+7.6 %); en la app clave `tackles` con modelo genérico | contra media de la posición |
| Recepción más larga | 🔴 | 🟡 lab: máximo de n recepciones con la distribución de yardas del jugador, Brier +8.6 a +13.6 % en 15.5/20.5/25.5 yd; en la app sólo genérico (el modelo necesita jugada por jugada) | calibrado: 19.7 % pred vs 19.7 % real en 25.5 |
| Carrera más larga | 🔴 | 🟡 igual (+3.6 a +14.2 %) | |
| Pase completo más largo | 🔴 | 🟡 clave en la app (genérico); sin prueba de laboratorio | — |
| Touchdowns por equipo | 🔴 | 🧪 Poisson con λ = 0.115 × puntos implícitos (+3.8 %; P(≥3) pred 47.3 % vs real 48.5 %) en Simulación | Derivado de Pinnacle + medido |
| Yardas tierra + recepción | 🟡 | 🟡 sin cambio (clave existente, sin validación propia) | — |
| Cuartos 2-4 | 🔴 | 🧪 igual que NBA (n=1,079 partidos) | Derivado de Pinnacle |

**Modelo congelado**: el anotador de TD del PR #70 (`pm_preds.p_model2`) no se tocó; sus resultados siguen separados del modelo anterior. Tampoco se cambió el modelo de acarreos de `pm_preds` aunque el EWMA del laboratorio es mejor: está en evaluación prospectiva y cambiarlo mezclaría versiones.

**nflverse jugada por jugada**: disponible gratis (`play_by_play_AAAA.csv.gz`, ~20 MB por temporada, GitHub releases de nflverse-data), con yardas por jugada, receptor/corredor, TD y equipo. Es lo que haría falta para llevar «más larga» a la app: una carga semanal a la base.
