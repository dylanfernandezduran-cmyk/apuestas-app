# Laboratorio NRNM

Experimentos reproducibles. Cada modelo se valida aquí antes de tocar la app. **Se registran también los experimentos que fallan.**

Reglas:
- Validación cronológica walk-forward: cada predicción usa sólo datos anteriores.
- Hiperparámetros elegidos sólo con las temporadas de entrenamiento.
- Criterios de aceptación fijados antes de ver la prueba.
- Comparación siempre contra un modelo básico y contra el mercado sin margen (Pinnacle).
- Intervalos de confianza por bootstrap.

## Matriz de fuentes (probadas el 17-dic-2026)

| Fuente | Estado | Qué aporta | Uso |
|---|---|---|---|
| ESPN (site/core API) | ✅ | Resultados, boxscore (córners, tarjetas, faltas, remates), gamelogs por jugador, alineaciones | Ya en uso |
| Pinnacle guest API | ✅ | Precio justo: ML, hándicap, totales, córners, tarjetas y props de NFL | Ya en uso |
| football-data.co.uk | ✅ CSV gratis | Resultados, árbitro, remates, faltas, córners y tarjetas por partido; momios de apertura y cierre de Pinnacle (hasta 2025-26) | Backtests de fútbol |
| Understat | ✅ | xG/xGA por equipo (5 grandes ligas) | Ya en uso (informativo) |
| StatsBomb Open Data | ✅ (GitHub) | Eventos detallados, sólo competiciones históricas liberadas | Investigación, no tiempo real |
| nflverse | ✅ (GitHub, licencia abierta) | Play-by-play con EPA, CPOE y air yards; stats semanales (targets, target share); snaps; lesiones | Fase NFL |
| PBP Stats API | ✅ | Totales NBA por equipo y jugador (posesiones, ritmo) | Fase NBA |
| Basketball Reference | ⚠️ responde, con límite estricto de uso automatizado | Avanzadas NBA | Sólo si no hay alternativa |
| Transfermarkt | ⚠️ responde, pero sus términos prohíben la extracción automatizada | Lesiones, valores | No se usa |
| FBref | ❌ 403 (Cloudflare) | — | No se usa |
| Sofascore | ❌ 403 | — | No se usa |
| FotMob | ❌ API firmada | — | No se usa |
| stats.nba.com | ❌ bloquea servidores en la nube (timeout) | — | No se usa |
| Reporte oficial de lesiones NBA (PDF) | ✅ desde el 24-dic-2026 (el 17 daba 403 desde la nube) | Estado de cada jugador, con la hora de cada cambio | `server/nba_reporte.py` |
| NFL Next Gen Stats | ❌ 401 | — | Parte disponible vía nflverse |
| Pro Football Reference | ❌ 403 | — | Se usa nflverse |
| Oddspedia | ❌ Cloudflare | — | No se evade |

## Experimentos

### 1. Fútbol · goles (1X2, Más/Menos 2.5) — `futbol_goles.py` — ❌ NO ACEPTADO (17-dic-2026)

- **Datos:** football-data.co.uk, 5 grandes ligas.
  - Entrenamiento: 2021-22 a 2023-24 (4,331 partidos).
  - Prueba: 2024-25 y 2025-26 (2,604 partidos).
- **Modelos comparados:**
  - M0: promedio de liga.
  - M1: Poisson ataque/defensa con decaimiento temporal (ξ elegido en entrenamiento: 0.003).
  - M2: M1 más corrección Dixon-Coles (ρ = −0.05).
  - Mezcla mercado + modelo.

| Prueba fuera de muestra | Log-loss 1X2 | RPS | Brier Más 2.5 |
|---|---|---|---|
| M0 promedio de liga | 1.0763 | 0.2317 | 0.2474 |
| M2 Dixon-Coles | 0.9936 | 0.2028 | 0.2484 |
| Apertura Pinnacle | 0.9678 | — | — |
| Cierre Pinnacle | 0.9660 | 0.1947 | 0.2386 |

**Resultado:**
- M2 está bien calibrado y es mucho mejor que el promedio de liga.
- Pero es claramente peor que Pinnacle, tanto en apertura como en cierre.
- La mezcla óptima (ajustada en entrenamiento) le da **peso 0** al modelo. La diferencia contra el mercado tiene IC 95% de [−0.0025, +0.0007], que incluye 0.
- El cierre **no** se mueve hacia el modelo (correlación −0.03), así que no genera CLV.

**Decisión:** no se integra como fuente de picks.

Es consistente con el récord real de la app: el valor que sale sólo del modelo no ha ganado (51-42, −0.3u). El que sale de comparar el precio de una casa contra Pinnacle sí ha ganado (18-10, +9.6u).

**Siguiente hipótesis a probar:** variables que el mercado podría tardar en incorporar. Ejemplos:
- alineaciones confirmadas y ausencias,
- xG en lugar de goles,
- árbitro, para el mercado de tarjetas.

Cada una se prueba con el mismo protocolo, contra la **apertura**.

### 2. Fútbol · córners y tarjetas — `server/esquinas.py` — 🧪 en simulación prospectiva

Backtest walk-forward contra el modelo básico:
- **Córners:** mejor en Brier y en log-loss (216 partidos; muestra chica).
- **Tarjetas:** mixto (178 partidos).

No hay momios históricos de córners para compararlo contra el mercado. Se registra prospectivamente contra Pinnacle (`cc_preds`).

### 3. NFL · props — `server/propmed.py` — 🧪 en simulación prospectiva

Modelo por jugador actual contra Pinnacle, registrado antes de cada juego (`pm_preds`).

Pendiente: versión por etapas (snaps → rutas → targets → recepciones → yardas) con nflverse, comparada contra este modelo.

### 4. Fútbol · tarjetas con árbitro — `lab/tarjetas_arbitro.py` — ❌ NO ACEPTADO

Walk-forward en 5 ligas (football-data.co.uk, 21-22 → hoy); prueba desde 24-25 (4,208 partidos). Puntos de tarjeta: amarilla 1, roja 2.

| Modelo | Log-verosimilitud Poisson | Error absoluto |
|---|---|---|
| M0 promedio de la liga | −2.2711 | 1.892 |
| M1 equipos (recibe/provoca, k=6) | −2.2564 | 1.869 |
| M2 M1 × factor del árbitro (k=8) | −2.2572 | 1.866 |

Mejora de M2 sobre M1: −0.04 % (IC 95 % −0.0048 a +0.0031). Criterio fijado antes: ≥ 0.5 % y el IC sin cruzar 0. **Decisión:** el árbitro no se agrega al modelo de tarjetas. Los equipos sí aportan sobre el promedio de la liga.

### 5. Fútbol · regla «visitante favorito» — ❌ sin cambio de regla

- Récord de la app (favoritos visitantes, ganador): 8-15. Con su probabilidad justa (~56 %), ir 8-15 o peor por azar tiene probabilidad de 3 %, con sólo 23 picks.
- Histórico al cierre de Pinnacle (`server/sistemas.py`, 2,812 partidos): +3.2 % de ROI (z 1.65); 1.6–2.2: +1.9 %; < 1.6: +1.3 %. El favorito local, en cambio, −1.3 % en 5,230.

**Decisión:** no se bloquea al visitante favorito: la historia grande no respalda castigarlo. Tampoco se premia: +3.2 % al cierre no pasa la validación del motor de sistemas en la prueba (queda como TENDENCIA). Se revisa de nuevo con 60+ picks propios.

### 6. NFL · props por etapas — `lab/nfl_props_etapas.py` — ❌ NO ACEPTADO

nflverse `stats_player_week` 2023→2026; cada jugador-semana se predice sólo con semanas previas de la misma temporada. Prueba: 2025 y 2026.

| Estadística | n prueba | MAE promedio (M1) | MAE etapas (M2) | Mejora | IC 95 % |
|---|---|---|---|---|---|
| Recepciones | 6,905 | 1.310 | 1.309 | +0.07 % | −0.003 a +0.005 |
| Yardas por recepción | 6,905 | 17.46 | 17.38 | +0.43 % | +0.02 a +0.13 |
| Yardas por tierra | 2,783 | 18.86 | 18.96 | −0.54 % | −0.18 a −0.01 |

Criterio fijado antes: ≥ 3 % de mejora con IC sin cruzar 0. **Decisión:** el modelo por etapas (volumen del equipo × participación × eficiencia) no se integra: con los mismos datos, casi no cambia la precisión del promedio encogido que ya usa la app. Sin líneas históricas de props gratis, esto mide precisión, no valor contra el mercado; eso sigue midiéndose en vivo contra Pinnacle (`pm_preds`).


### 7. Auditoría del modelo y calibración — `lab/auditoria_modelo.py`, `lab/calibracion_wf.py`, `lab/nrnm_vs_pinnacle.py` — ✅ CAMBIO APLICADO

Datos: 2,781 predicciones oficiales calificadas (8-nov → 20-dic-2026) contra Pinnacle sin margen a la misma hora y la misma línea.
Fuga de información: 0 predicciones actualizadas después del inicio. Tenis hándicap/total se excluye: el marcador guardado es de sets y la línea de juegos (se corrige aparte).

**Hallazgos**
- En 11 de 11 grupos deporte × mercado, Pinnacle tuvo menor log loss que la probabilidad oficial mezclada; en ganador (783) la diferencia es significativa.
- Sobreconfianza: cuando NRNM decía 60-70 %, acertó 51.7 % (n=298).
- Calibración walk-forward (Platt, isotónica, ensamble logístico NRNM+Pinnacle): ninguna mejora a NRNM de forma comprobable; el ensamble aprende peso ≈ 0 para el modelo y > 0.8 para Pinnacle.
- Confianza actual: no distingue. Valor «Alta» 64-62 (−5.9u), «Media» 21-14 (+5.6u).

**Cambio**: con precio de Pinnacle, la probabilidad oficial = Pinnacle sin margen (peso del modelo 0). Sin Pinnacle se mantiene la mezcla con tope ±3 pp. El modelo propio sigue como filtro y contexto.

**Informe comparativo (modelo anterior → modelo nuevo = Pinnacle sin margen, misma muestra, sin entrenamiento: fuera de muestra por construcción)**

| Grupo | n | Acierto | Brier | Log loss | ECE (pp) | Veredicto |
|---|---|---|---|---|---|---|
| futbol · total | 147 | 49.7% → 55.1% | 0.2624 → 0.2491 | 0.7193 → 0.6914 | 10.7 → 2.9 | sin diferencia comprobada |
| nba · ganador | 281 | 63.3% → 64.1% | 0.2213 → 0.2203 | 0.6331 → 0.6306 | 6.4 → 6.4 | sin diferencia comprobada |
| nba · hándicap | 173 | 54.9% → 51.4% | 0.2554 → 0.251 | 0.7059 → 0.6952 | 5.1 → 2.7 | sin diferencia comprobada |
| nba · total | 123 | 52.0% → 62.6% | 0.2517 → 0.248 | 0.6973 → 0.6892 | 3.5 → 11.8 | sin diferencia comprobada |
| nfl · ganador | 89 | 71.9% → 73.0% | 0.1924 → 0.1816 | 0.5661 → 0.5421 | 7.1 → 7.7 | Pinnacle mejor (significativo) |
| nfl · hándicap | 58 | 46.6% → 48.3% | 0.2598 → 0.2488 | 0.7128 → 0.6908 | 12.9 → 5.4 | sin diferencia comprobada |
| nfl · total | 54 | 53.7% → 59.3% | 0.2585 → 0.2462 | 0.7131 → 0.6856 | 22.2 → 14.6 | sin diferencia comprobada |
| nhl · ganador | 309 | 62.5% → 62.5% | 0.2337 → 0.2321 | 0.6598 → 0.6565 | 8.7 → 7.8 | sin diferencia comprobada |
| nhl · hándicap | 305 | 61.6% → 61.3% | 0.2341 → 0.2315 | 0.6616 → 0.6554 | 6.7 → 7.6 | sin diferencia comprobada |
| nhl · total | 203 | 51.7% → 53.2% | 0.2482 → 0.2488 | 0.6896 → 0.6907 | 2.4 → 2.0 | sin diferencia comprobada |
| tenis · ganador | 104 | 71.2% → 70.2% | 0.1914 → 0.1871 | 0.5607 → 0.5501 | 14.3 → 14.1 | sin diferencia comprobada |
| todos · ganador | 783 | 65.0% → 65.3% | 0.219 → 0.2161 | 0.6264 → 0.6201 | 5.0 → 4.3 | Pinnacle mejor (significativo) |
| todos · hándicap | 536 | 57.8% → 56.7% | 0.2437 → 0.2397 | 0.6814 → 0.6721 | 4.8 → 4.8 | sin diferencia comprobada |
| todos · total | 527 | 51.4% → 56.5% | 0.254 → 0.2484 | 0.7021 → 0.69 | 5.9 → 4.9 | sin diferencia comprobada |

ROI y CLV: los picks «con valor» ya se eligen con EV contra Pinnacle (desde el 11-dic), así que el cambio no altera cuáles salen como valor; afecta la probabilidad mostrada, las inclinaciones y la segura. No hay forma honesta de calcular el ROI del cambio hacia atrás (no existen esos picks contrafactuales): se mide desde hoy.

### 8. NFL · machine learning contra el mercado — `lab/nfl_ml_vs_mercado.py` — ❌ NO ACEPTADO

Walk-forward por temporada (2010→2025, 4,349 partidos). Variables sólo previas al partido (Elo propio, descanso, divisional, techo, diferencial de puntos, último margen, semana, playoffs) + momio de cierre sin margen.

| Modelo | Acierto | Brier | Log loss | Mejora vs mercado (IC 95 %) |
|---|---|---|---|---|
| Mercado (cierre sin margen) | 66.4 % | 0.2111 | 0.6096 | — |
| Logística + mercado | 66.1 % | 0.2124 | 0.6128 | −0.0031 (−0.0056 a −0.0005) |
| Gradient boosting + mercado | 64.1 % | 0.2178 | 0.6248 | −0.0152 (−0.0205 a −0.0095) |
| Sólo variables propias | 64.0 % | 0.2218 | 0.6338 | −0.0241 (−0.0300 a −0.0176) |

**Decisión**: no se integra. Con estadística de resultados, el mercado de cierre ya contiene esa información; agregar modelos empeora la predicción.

---

## Bloque «modelos especializados por mercado» (22-dic-2026)

Los criterios de aceptación se fijaron antes de correr nada: [`criterios_mercados.md`](criterios_mercados.md). Ningún modelo nuevo genera picks.

### Matriz de disponibilidad de datos por mercado

| Mercado | Datos reales que hay | Fuente | Lo que falta | Precio histórico para validar contra el mercado |
|---|---|---|---|---|
| Fútbol: 1X2, Más/Menos 2.5, hándicap asiático | Goles, remates, a puerta, córners, tarjetas, árbitro por partido (2021 → hoy) | football-data.co.uk | xG por partido histórico (Understat sólo 5 ligas), PPDA, alineaciones históricas | ✅ Pinnacle apertura y cierre |
| Fútbol: ambos anotan | Goles | football-data.co.uk | — | ❌ |
| Fútbol: córners, remates, a puerta, tarjetas (equipo y total) | Conteos por equipo y partido | football-data.co.uk, ESPN | Centros, ataques por banda, despejes, duelos (FBref/Sofascore bloqueados) | ❌ (desde nov-2026 se guarda Pinnacle en vivo: `cc_preds`) |
| Fútbol: tarjetas por jugador, goleadores, asistencias, atajadas | Sólo eventos de ESPN del partido | ESPN | Minutos y xG/xA por jugador con historia (FBref bloqueado) | ❌ — **no se modela** |
| NBA: puntos, rebotes, asistencias, triples, robos, bloqueos, pérdidas, combinados | Boxscore por jugador (2025-26 y 2026-27): minutos, tiros, triples, tiros libres, rebotes ofensivos y defensivos | ESPN | Usage, potential assists, tracking (stats.nba.com bloquea la nube), lesiones históricas por partido | ✅ parcial: props de DraftKings y Pinnacle desde el 20-dic (10 partidos) |
| NBA: equipo, mitades, cuartos | Marcador por periodo | ESPN | — | ✅ parcial (`lines`, desde nov-2026) |
| NFL: yardas, recepciones, acarreos, TD, pases | Stats semanales por jugador, snaps, EPA, CPOE, air yards | nflverse | Rutas corridas, presión, cobertura (NGS 401) | ✅ parcial: Pinnacle props en vivo (`pm_preds`, 637) |

### 9. Fútbol · distribución completa de marcadores — `lab/futbol_mercados.py` — ❌ NO ACEPTADO como fuente de picks

- **Datos:** 5 ligas.
  - Entrenamiento: 2021-22 → 2023-24 (4,367 partidos).
  - Prueba: 16-ago-2024 → 14-dic-2026 (4,179 partidos).
- **Modelos:**
  - M0: promedio de la liga.
  - M1: Poisson con decaimiento.
  - M2: Dixon-Coles.
  - M3: Poisson bivariado.
  - M4: jerárquico Poisson-gamma, con encogimiento hacia la liga.
- **Hiperparámetros (sólo entrenamiento):**
  - Ventana: vida media de 347 días. La rejilla probó ∞ / 693 / 347 / 231 / 139.
  - ρ = −0.05.
  - λ3 = 0: el Poisson bivariado no encontró correlación positiva entre los goles de los dos equipos.
  - Encogimiento k = 12 pseudo-partidos.

**Contra el modelo simple (M0):**

| Mercado | Mejor modelo | Log loss | M0 | Mejora | IC 95 % | ¿Acepta? |
|---|---|---|---|---|---|---|
| 1X2 | M2 Dixon-Coles | 0.9938 | 1.0741 | +7.5 % | −0.092 a −0.069 | ✅ |
| Más/Menos 2.5 | M4 jerárquico | 0.6798 | 0.6867 | +1.0 % | −0.013 a −0.001 | ✅ |
| Ambos anotan | M4 jerárquico | 0.6872 | 0.6883 | +0.2 % | −0.006 a +0.004 | ❌ |

**Contra Pinnacle sin margen.** Para medir información nueva, la mezcla mercado + modelo se compara contra el **mercado recalibrado solo**, sin el modelo. Así no se confunde «el modelo sabe algo» con «el precio se puede recalibrar un poco».

| Prueba | n | Pinnacle | Modelo | Mezcla | Peso del modelo | IC mezcla − mercado recalibrado |
|---|---|---|---|---|---|---|
| Más/Menos 2.5 · apertura | 2,606 | 0.6736 | 0.6823 | 0.6744 | −0.11 | −0.0005 a +0.0005 |
| Más/Menos 2.5 · cierre | 2,605 | 0.6699 | 0.6823 | 0.6701 | −0.08 | −0.0005 a +0.0002 |
| Gana el local · apertura | 2,635 | 0.5920 | 0.6115 | 0.5900 | −0.25 | −0.0023 a +0.0008 |
| Gana el visitante · apertura | 2,635 | 0.5466 | 0.5652 | 0.5448 | −0.25 | −0.0022 a +0.0006 |
| Hándicap asiático · apertura | 3,478 | 0.6915 | 0.7081 | 0.6902 | +0.20 | −0.0022 a +0.0008 |
| Hándicap asiático · cierre | 3,441 | 0.6920 | 0.7105 | 0.6908 | +0.17 | −0.0020 a +0.0007 |

- En 1X2 y Más/Menos el modelo recibe peso **negativo**. Es una corrección del precio de Pinnacle, no información del modelo.
- En hándicap asiático el peso es positivo, pero el IC cruza 0.
- Ninguna de las 10 pruebas pasa Benjamini-Hochberg.
- El cierre no se mueve hacia el modelo (correlación −0.04), así que no hay fuente de CLV.

**Decisión:** el modelo de marcadores queda como contexto (marcador más probable, ambos anotan). No genera valor contra Pinnacle en ningún mercado derivado.

### 10. Fútbol · córners, remates, remates a puerta y tarjetas — `lab/futbol_conteos.py` — 🧪 por equipo sí; total de córners no

- **Datos:** 4,178 partidos de prueba, mismo corte que el experimento 9.
- **Modelos:**
  - M0: promedio de la liga.
  - M1: genera × concede, Poisson.
  - M2: M1 con binomial negativa.
  - M3: M2 × ventaja esperada en goles.
  - M4: a puerta = volumen × precisión, beta-binomial.
  - M5: total directo con su propia dispersión.

| Estadística | Por equipo: mejora sobre M0 (IC 95 %) | Total: mejor modelo (mejora) | Ventana elegida | Dispersión |
|---|---|---|---|---|
| Córners | M2 +4.3 % (−0.24 a −0.18) ✅ | ninguno: M5 +0.09 % ❌ | 347 días | r = 12 |
| Remates | M2 +8.8 % ✅ | M5 +1.4 % ✅ | 139 días | r = 20 |
| Remates a puerta | M2 +4.2 % ✅ | M5 +0.5 % ✅ | 347 días | r = 35 |
| Tarjetas | M1 +0.6 % ✅ | M5 +0.6 % ✅ | 347 días | Poisson |

- **El contexto no aporta:** β = 0 en todas las estadísticas. «El favorito ataca más» no mejora la predicción.
- **Volumen × precisión** (M4, lo que pide el documento para remates a puerta) es **peor** que modelar el conteo directo: +2.6 % contra +4.2 % por equipo, y −1.4 % en el total.
- **El total de córners no se puede predecir** mejor que con el promedio de la liga. Sumar los dos equipos como independientes ensancha demasiado la distribución, porque los córners de uno y otro se compensan.
- **Contra Pinnacle en vivo** (`cc_preds`), con muestra todavía chica:

  | Mercado | n | Brier del modelo | Brier de Pinnacle |
  |---|---|---|---|
  | Córners | 112 | 0.2528 | 0.2557 |
  | Tarjetas | 80 | 0.2528 | 0.2487 |

  Sigue en medición.

**Decisión:** córners por equipo, remates y tarjetas quedan en simulación prospectiva. El total de córners se marca como «no modelable con estos datos».

### 11. NBA · props por jugador — `lab/nba_props.py` — ❌ NO ACEPTADO contra el mercado

- **Datos:** boxscores de ESPN.
  - Entrenamiento: 2025-26 (23,804 jugador-partido).
  - Prueba: 2026-27 a la fecha (7,163).
  - Sólo se predice con ≥ 5 partidos previos.
- **Modelos:**
  - M0: promedio de la temporada.
  - M1: últimos N partidos.
  - M2: minutos proyectados × tasa por minuto, encogida, binomial negativa.
  - M3: M2 × rival, ritmo, local, dos días seguidos.
  - M4: gradient boosting (HistGradientBoosting, pérdida Poisson). LightGBM y XGBoost no están instalados; este es equivalente.
- **Ventanas** (log loss en entrenamiento):
  - Puntos y asistencias: 20 partidos.
  - Rebotes, triples, robos, bloqueos y pérdidas: 30 partidos o la temporada.
  - **Los últimos 5 partidos siempre fueron la peor ventana.**

| Estadística | Elegido | Mejora sobre M0 (log-verosimilitud) | MAE M0 → elegido | Brier en la línea |
|---|---|---|---|---|
| Puntos | M3 | +16.9 % | 4.60 → 4.63 | 0.2532 → 0.2467 |
| Rebotes | M4 | +2.7 % | 1.87 → 1.89 | 0.2451 → 0.2431 |
| Asistencias | M4 | +2.3 % | 1.35 → 1.36 | 0.2421 → 0.2370 |
| Triples | M4 | +1.8 % | 0.92 → 0.92 | 0.2125 → 0.2099 |
| Robos | M4 | +3.4 % | 0.72 → 0.72 | 0.2244 → 0.2169 |
| Bloqueos | M3 | +1.9 % | 0.51 → 0.53 | 0.1892 → 0.1867 |
| Pérdidas | M3 | +2.1 % | 0.92 → 0.91 | 0.2385 → 0.2310 |

**Lectura honesta:** casi toda la mejora sale de usar la **dispersión correcta** (binomial negativa contra Poisson). La **media no mejora**: el error absoluto es igual o un poco peor que el promedio de temporada. El rival y el ritmo casi no pesan; en la importancia por permutación, la proyección minutos × tasa domina en todas las estadísticas.

**Combinados:**
- La correlación entre estadísticas es real en los residuos: puntos-rebotes 0.39, puntos-asistencias 0.28, rebotes-asistencias 0.28.
- Modelarla mejora a la suma independiente:
  - P+R+A: +1.2 % ✅
  - P+R: +0.7 % ✅
  - R+A: +0.5 % ✅
  - P+A: +0.3 % ❌
- **Doble-doble** (Monte Carlo, 10,000 simulaciones; error estándar ≤ 0.5 pp): la cópula correlacionada no mejora de forma comprobable a la independiente (IC −0.007 a +0.002).

**Contra el mercado real** (props guardadas antes del inicio, 20 y 21-dic):

| Casa | Props | Log loss de la casa (sin margen) | Log loss del modelo | IC modelo − casa | Apuestas con EV>0 según el modelo | ROI simulado |
|---|---|---|---|---|---|---|
| DraftKings | 611 | 0.6826 | 0.7268 | +0.028 a +0.059 | 433 | **−23.0 %** (IC −31.7 a −14.1) |
| Pinnacle | 349 | 0.6863 | 0.7243 | +0.019 a +0.057 | 239 | **−19.1 %** (IC −30.8 a −7.1) |

**Decisión:** el modelo de props de NBA **no se usa** para elegir apuestas: el mercado es claramente mejor. Una explicación probable es que las casas ya saben quién juega y cuántos minutos, y nosotros no tenemos ese dato con historia. Las props siguen saliendo sólo por **precio de una casa contra Pinnacle** (price shopping).

### 12. Motor Monte Carlo

Se usó en el doble-doble: 10,000 simulaciones con cópula gaussiana y control de convergencia. La diferencia máxima entre 2,000 y 10,000 simulaciones fue de 2.4 pp, y el error estándar es ≤ 0.5 pp. Como ningún modelo del bloque supera al mercado, el motor **no se integra a la app** todavía: simular más veces un modelo que no le gana al mercado no lo vuelve útil.

### Resumen del bloque

| Mercado | Mejor que el modelo simple | Mejor que el mercado | Estado |
|---|---|---|---|
| Fútbol 1X2 / Más-Menos / hándicap asiático | ✅ | ❌ | contexto |
| Fútbol ambos anotan | ❌ | sin precio | contexto |
| Fútbol córners por equipo, remates, tarjetas | ✅ | en medición | 🧪 simulación prospectiva |
| Fútbol total de córners | ❌ | en medición (cc_preds) | no modelable con estos datos |
| NBA props individuales y combinados | ✅ (por la dispersión) | ❌ (ROI −23 %) | no se usa |
| NFL props (experimentos 3 y 6) | ❌ | ❌ | no se usa |

Conclusión: con datos públicos y gratis, **el valor de NRNM sigue estando en el precio** (casa contra Pinnacle sin margen), no en pronosticar mejor que el mercado.

### 13. Fútbol · xG — `lab/futbol_xg.py`, `lab/statsbomb_xg.py` — ❌ no mejora de forma comprobada

- **Fuente.** Understat (xG actual) hoy responde desde la nube con una página vacía. Se usó **StatsBomb Open Data**: xG por remate de la temporada 2015-16 completa de Premier, LaLiga, Serie A y Ligue 1 (1,517 partidos, emparejados con los momios de Pinnacle de football-data). La Bundesliga abierta sólo trae 34 partidos y quedó fuera.
- **Ajuste en ago-dic 2015:** el peso de xG que mejor funcionó fue 1.0 (xG puro en lugar de goles).
- **Prueba en ene-may 2016** (800 partidos):

| Modelo vs goles | Mercado | Mejora | IC 95 % | ¿Acepta? |
|---|---|---|---|---|
| S | 1X2 | -0.65% | -0.00794 a 0.01981 | ❌ |
| S | Más/Menos 2.5 | +1.71% | -0.02156 a -0.0023 | ✅ |
| GX | 1X2 | +0.34% | -0.01309 a 0.00695 | ❌ |
| GX | Más/Menos 2.5 | +0.6% | -0.01285 a 0.00435 | ❌ |

- GX = ratings con xG; S = remates a puerta × conversión de la liga (aproxima el xG y existe en todas las temporadas).
- **Contra Pinnacle:** ninguna variante aporta información (9 pruebas; IC de mezcla − mercado recalibrado siempre cruzan 0).
- En la muestra grande (2021→2026), el modelo de remates a puerta (M5 del experimento 9) es el mejor en Más/Menos contra el simple (+1.05 %, IC −0.012 a −0.003), pero contra Pinnacle recibe peso negativo.

**Decisión:** xG y remates a puerta ayudan algo contra el modelo simple en Más/Menos, pero no le agregan nada al precio de Pinnacle.

### 14. Fútbol · jugadores, mitades y hándicap de córners — `lab/futbol_espn.py`, `lab/futbol_jugadores.py` — 🧪 jugadores en simulación; mitades ❌

- **Datos:** ESPN, 5 ligas.
  - Entrenamiento: 2025-26.
  - Prueba: 2026-27 a la fecha.
  - En total, 2,495 partidos y 77,625 jugador-partido.
  - Minutos calculados con los cambios y su minuto.
  - Córners y tarjetas por tiempo desde los eventos del partido.
- **Ventana elegida:** vida media de 20 apariciones, encogimiento 450 min.

| Mercado (jugador) | n | Elegido | Mejora sobre M0 | IC 95 % | Con alineación confirmada |
|---|---|---|---|---|---|
| remates | 19,909 | M2 | +7.33% | -0.10811 a -0.09385 | +10.48% |
| remates a puerta | 19,909 | M2 | +4.23% | -0.03542 a -0.02647 | +6.35% |
| faltas cometidas | 19,909 | M1 | +2.76% | -0.03819 a -0.02951 | +5.47% |
| atajadas (porteros) | 1,382 | M1 | +1.05% | -0.04097 a -0.00421 | +1.31% |
| anota (goleador) | 19,909 | M3 | +2.15% | -0.00914 a -0.00333 | +3.68% |
| asistencia | 19,909 | — | — | — | +1.23% |
| tarjeta | 19,909 | M5 | +1.5% | -0.00745 a -0.00437 | -0.59% |

Hallazgos:
- **Saber la alineación confirmada es lo que más mejora:**
  - Remates: +7.3 % → +10.5 %.
  - Remates a puerta: +4.2 % → +6.4 %.
  - Faltas: +2.8 % → +5.5 %.
  - Goleador: +2.0 % → +3.7 %.
- **Goleador:** volumen → precisión (M3) es el mejor modelo sin alineación, +2.2 %.
- **Asistencias:** ningún modelo supera al simple.
- **Tarjetas por jugador:**
  - La tasa propia **empeora** (−0.7 %).
  - Sólo la regresión logística (tasa de tarjetas, faltas, posición, localía) mejora: +1.5 %.
  - El rival casi no pesa (coeficiente −0.04).

| Mitad | n | Mejora vs promedio de la liga | IC 95 % |
|---|---|---|---|
| córners 1.er tiempo | 744 | -2.85% | 0.03225 a 0.10169 |
| córners 2.º tiempo | 744 | -2.9% | 0.03353 a 0.1046 |
| tarjetas 1.er tiempo | 744 | +0.05% | -0.0157 a 0.01447 |
| tarjetas 2.º tiempo | 744 | +0.22% | -0.02543 a 0.01841 |

Los córners y tarjetas **por mitad** no se predicen mejor que con el promedio de la liga. Esto confirma el experimento 10 (el total tampoco).

**Hándicap de córners** (local − visitante, dos binomiales negativas por equipo) contra el promedio de la liga:

| Línea del local | Mejora | IC 95 % |
|---|---|---|
| -2.5 | +11.09% | -0.11046 a -0.04546 |
| -1.5 | +8.6% | -0.09146 a -0.03201 |
| -0.5 | +6.52% | -0.07441 a -0.01715 |
| +0.5 | +5.38% | -0.06221 a -0.00873 |
| +1.5 | +7.32% | -0.06908 a -0.01754 |

El hándicap de córners **sí es predecible**: depende de qué equipo genera más. Queda en simulación hasta tener precios de Pinnacle para compararlo.

**Reglas de liquidación de tarjetas:** varían según la casa.
- **Booking points:** amarilla 10, roja 25. La doble amarilla vale 35 (la 2.ª amarilla no cuenta aparte).
- **Conteo de tarjetas:** en algunas casas la roja vale 2 (máximo 3 por jugador); en otras, como bet365 según guías públicas, amarilla y roja valen 1 cada una y la doble amarilla 2.
- Hay que revisar las reglas de la casa antes de comparar. El modelo predice tarjetas (amarillas + rojas).

### 15. NBA · equipo, mitades, cuartos y triple-doble — `lab/nba_equipos.py` — ❌ contra Pinnacle

- **Puntos por equipo** (prueba 2026-27: 720 equipo-partido):
  - M1, promedios propios: +1.13%.
  - M2, ritmo × eficiencia: +1.0%.
  - M3, + localía y descanso: +1.07%.
  - **El modelo de ritmo × eficiencia no supera a los promedios simples.**
  - Ajustes medidos: localía 1.61 puntos; 2 días seguidos -0.83 propio / +0.86 rival.
- 1.er cuarto: +0.43% (IC -0.02776 a 0.00155) ❌
- 1.ª mitad: +1.1% (IC -0.05815 a -0.02004) ✅
- 2.ª mitad: +0.76% (IC -0.04555 a -0.00714) ✅
- 4.º cuarto: +0.44% (IC -0.02654 a -0.00043) ❌
- **Contra Pinnacle:**
  - Total: log loss 0.7179 contra 0.6913 (291 partidos; peor, IC [0.00068, 0.05129]).
  - Hándicap: 0.7018 contra 0.6934. La mezcla no mejora.
- **Triple-doble** (Monte Carlo correlacionado):
  - Predice 0.549%; tasa real 0.667%.
  - Asumiendo independencia: 0.276%.
  - Sólo 10 casos: no se puede validar, pero la independencia lo subestima a la mitad.

### 16. NFL · QB, anotar TD, puntos por equipo y periodos — `lab/nfl_mercados.py` — ❌ contra el cierre

- **Datos:** nflverse stats_player_week 2023-2026 y games.csv, con líneas y momios de cierre reales. Entrenamiento 2023-24; prueba 2025-26.

| Mercado | n | Mejor | Mejora sobre M0 | IC 95 % | ¿Acepta? |
|---|---|---|---|---|---|
| QB · intentos de pase | 974 | M2 | +0.26% | -0.07053 a 0.05102 | ❌ |
| QB · pases completos | 974 | M2 | +0.41% | -0.06096 a 0.03483 | ❌ |
| QB · yardas de pase | 974 | M1 | -0.29% | -0.00473 a 0.03804 | ❌ |
| QB · TD de pase | 974 | M2 | +2.11% | -0.05095 a -0.015 | ✅ |
| QB · intercepciones | 974 | M2 | +4.31% | -0.07292 a -0.02545 | ✅ |
| Anota TD (RB/WR/TE) | 9,502 | M2 | +11.49% | -0.06281 a -0.04948 | ✅ |
| Puntos por equipo | 1018 | M3 | +1.29% | -0.06826 a -0.02909 | ✅ |

- **Intentos, completos y yardas de pase:** las etapas y el guion del partido **no superan** al promedio del QB.
- **TD e intercepciones:** las tasas encogidas sí lo superan.
- **Anotar TD:** oportunidades × TD esperados del equipo (según el cierre) es el mejor resultado del bloque contra el modelo simple (+11.5 %).
- **Contra el cierre real** (total, n=509): modelo 0.7263 contra cierre 0.6936. Peor. El hándicap tampoco aporta.
- **Coeficientes:** EPA del ataque 35.09, localía 2.55, frío -1.31 puntos.
- **Props en vivo contra Pinnacle** (`pm_preds`, 532 calificadas): Brier 0.2603 del modelo contra 0.2449 de Pinnacle.

### 17. Señales de mercado — `lab/mercado_senales.py` — ❌ no aportan

- **Pregunta:** a 3 h del inicio, ¿el movimiento de Pinnacle desde la apertura, el cambio de línea, el % de boletos, dinero − boletos o el RLM mejoran la predicción sobre el precio de Pinnacle de ese momento?

| Grupo | n | Pinnacle recalibrado | Con señales | IC 95 % | ¿Aporta? |
|---|---|---|---|---|---|
| Todos | 1988 | 0.6708 | 0.6731 | -0.00153 a 0.00625 | ❌ |
| Ganador | 688 | 0.6447 | 0.6435 | -0.00767 a 0.0045 | ❌ |
| Hándicap | 635 | 0.6783 | 0.6871 | -0.0014 a 0.01954 | ❌ |
| Total | 665 | 0.6878 | 0.6916 | -0.00725 a 0.01512 | ❌ |

- **¿Predicen el movimiento hasta el cierre?** Sólo una de 20 correlaciones sale distinta de 0: en hándicap, el % de boletos va en contra del lado público (r = −0.11). Con 20 pruebas puede ser azar.
- **Eficiencia del cierre en fútbol:** con 8,052 partidos, el movimiento apertura → cierre no agrega nada sobre el cierre (IC [-0.00053, 0.00022]).
- **Nota sobre Confianza v2:** su reconstrucción histórica mostraba «movimiento a favor» con +5.2 pp. Medido bien, contra el precio de ese momento, no se sostiene.

### Motor Monte Carlo y campos por apuesta (en la app)

- **`server/montecarlo.py`:**
  - Fútbol: matriz exacta de marcadores ajustada al 1X2 de Pinnacle (Dixon-Coles, ρ = -0.05) → marcadores, ambos anotan, goles por equipo, hándicap asiático con push y cuartos de línea.
  - NBA/NFL: Monte Carlo por lotes de 10,000 hasta un error estándar < 0.25 pp (tope 100,000), centrado en el cierre de Pinnacle.
  - Desviaciones medidas con datos reales (`lab/montecarlo_params.py`):
    - NBA: total 17.675, margen 13.654, n=291.
    - NFL: total 12.98, margen 12.55, n=1079.
  - Se marca como EXPERIMENTAL. Se congela antes del partido en `sim_preds` y se califica después.
- **`server/detalle_apuesta.py`**, por apuesta:
  - Rango de probabilidad ± el error de calibración real de Pinnacle (ECE de la auditoría).
  - EV en los dos extremos: «robusto» si sigue positivo en el peor caso.
  - Apertura → actual de Pinnacle y antigüedad del dato.
  - A favor / en contra, fuentes, estado de validación y «¿Cómo se obtuvo?».
- **SHAP:** no está instalado y no se pueden instalar paquetes. La importancia de variables se midió con permutación, ablación y regularización.

### Resumen final (experimentos 1-17)

Con todos los datos públicos y gratis disponibles hoy:
- **Ningún modelo propio le gana al precio sin margen de Pinnacle** en ningún mercado con precio histórico: 1X2, Más/Menos, hándicap asiático, totales y hándicaps de NBA y NFL, props de NBA y NFL.
- Sí hay modelos mejores que lo simple para mercados sin precio histórico: jugadores de fútbol, hándicap de córners, anotar TD en NFL. Quedan en simulación prospectiva.
- **El valor de NRNM está en el precio:** comparar cada casa contra Pinnacle sin margen. Es lo único con ganancia en el récord real.

### Experimentos 18-21 (22-dic, segunda fase)

| # | Script | Pregunta | Resultado |
|---|---|---|---|
| 18 | `nfl_extra.py` | NFL: acarreos, tackles, jugada más larga, TD por equipo (vs modelo simple) | Todos mejoran al simple (acarreos +11.5 %, tackles +7.6 %, recepción más larga +8.6 a +13.6 % Brier, carrera más larga +3.6 a +14.2 %, TD por equipo +3.8 %). Sin precios históricos: no se sabe si le ganan al mercado. |
| 19 | `sgp_futbol.py` | Mismo partido: ¿matriz de marcadores o multiplicar patas? | Multiplicar se equivoca: «ambos anotan y más de 2.5» 26 % vs 42 % real (matriz 37 %); «empate y menos de 2.5» 12.5 % vs 18 % (matriz 20 %). Base del SGP Lab. |
| 20 | `consenso_casas.py` | ¿El consenso de casas (promedio, mediana, ponderado, sin desactualizadas, sin atípicos, sin duplicados) predice mejor que Pinnacle? | No. 182 partidos de prueba (NBA/NHL/NFL, misma línea y mismo momento): todas las variantes quedan igual o peor que Pinnacle, ninguna pasa BH. Muestra chica; se repetirá con más datos. |
| 21 | `senales_vs_pinnacle.py` | ¿Las señales prioritarias sobreviven contra Pinnacle en los registros prospectivos? | No. 919 registros, 40 segmentos con BH: ninguno sobrevive. En conjunto el modelo es peor que Pinnacle (Brier −7.5 %, IC sin cruzar 0). El mejor segmento (córners del visitante, +7.9 %) no es significativo: harían falta ~1,560 registros para detectar una mejora de 2 %. |
| 22 | `precio_historico.py` | ¿Comparar precios contra Pinnacle gana a largo plazo? 13,265 partidos (5 ligas, 2014-2027) con cierre de Pinnacle, Bet365 y el mejor precio del mercado | **No.** Mejor precio de cierre con EV ≥ 0: 12,441 apuestas, ROI −1.1 % (IC −4.3 a +2.3). Con más «EV» se pierde MÁS (EV ≥ 4 %: −5.9 %): los precios que más se separan de Pinnacle suelen ser los equivocados. Bet365 con EV ≥ 2 %: −23.9 %. Más/Menos 2.5 con EV ≥ 2-4 %: +1.2 a +2.3 % pero IC cruza 0. Momios ≥ 1.60: igual, nada demostrado. Pinnacle cierre bien calibrado; las sorpresas (≥ 5.00) ganan menos de lo que dice (−0.8 pp, IC −1.6 a 0.0). |
| 23 | `ml_gbm.py` (GitHub Actions) | XGBoost y LightGBM con forma previa (EWMA de goles, remates, a puerta, córners) + apertura de Pinnacle, walk-forward por temporada; SHAP | **Peor que Pinnacle**: gana el local log-loss 0.6068 (XGB) / 0.6108 (LGBM) vs cierre 0.6010 y apertura 0.6024; Más 2.5: 0.6757 / 0.6818 vs 0.6694 / 0.6720. IC sin cruzar 0. SHAP: la variable dominante es la propia apertura de Pinnacle; la forma aporta poco. XGBoost, LightGBM y SHAP ya corren gratis en Actions (`lab-ml.yml`). |
| 24 | `suma_equipo.py` | ¿Sumar las proyecciones de los jugadores predice los remates del equipo mejor que la media del equipo? | **No: la suma es peor** (subestima ~20 %: 11.1 vs 14.1 remates reales; log-verosimilitud −0.14, IC sin cruzar 0). La app ahora muestra la media exponencial del equipo. |
| 25 | `ablacion.py` | Ablación sistemática (quitar cada grupo de variables y reentrenar) y permutation importance, en NFL (yardas y recepciones de receptores, nflverse) y fútbol (remates por jugador, ESPN). Árboles con pérdida Poisson; prueba cronológica 20 %; bootstrap por partido | **Fútbol:** el modelo mejora 17.3 % la devianza contra la media móvil del jugador (IC 15.4 a 19.1; 17,691 jugador-partido). Lo que más aporta es **ser titular** (alineación confirmada: quitarlo empeora 8.9 %, IC 8.0 a 9.7), luego la forma de remates (3.7 %), los minutos (2.0 %), local (1.2 %) y lo que concede el rival (0.7 %). Los remates a puerta y los del equipo no aportan. **NFL:** con 532 juegos de prueba, los árboles son peores que la media móvil (−8.9 % yardas, −7.4 % recepciones; IC sin cruzar 0) y ninguna variable aporta en la ablación: con una temporada de datos, más variables sobreajustan. |
| 26 | `jugador_equipo.py` | ¿Se puede multiplicar un mercado de jugador por uno del equipo en la misma combinada? (titulares, fut_jp + fut_partido) | **No: están correlacionados.** Que el jugador anote y su equipo meta 2+ goles pasa 9.1 % de las veces contra 4.8 % si se multiplica (lift 1.64); con «equipo gana» 7.2 % vs 4.3 %. Corregir con el lift del entrenamiento mejora el Brier 0.6–2.1 % (IC > 0, BH) en 5 de 6 pares. Rematar 2+ y «3+ goles en el partido» casi no se relacionan (lift 1.03). Los lifts se usan en el SGP Lab para patas de jugador (#91, experimental). |
| 27 | `bayes_jugador.py` | Bayes jerárquico empírico (Gamma–Poisson por posición) para la tasa de remates del jugador, contra la media móvil | **Sí mejora:** −14.3 % de devianza (IC 12.5 a 16.1; 31,083 jugador-partido). La ganancia está sobre todo en jugadores con poca muestra (devianza 2.49 → 1.39). La tasa cruda sin encoger apenas mejora (2.5 %). Registrado aparte como versión prospectiva **fj-bayes-v1** (#90, `server/experimentos.py`): se valida en papel contra el modelo actual y, si hay precio, contra el mercado. |
| 28 | `sgp_jugador.py` | ¿Cómo llevar los lifts del exp. 26 al SGP Lab? Lift directo contra razón de momios, por fuerza previa del equipo, y conjuntos de 2-3 patas del equipo con un jugador | **Como razón de momios.** Multiplicar por el lift promedio falla con equipos muy favoritos (diría que si el jugador anota, su equipo anota 2+ el 100 % de las veces; pasa ~89 %). Error medio en «anota + equipo 2+»: 0.06 pp con razón de momios, 0.83 pp con lift y 3.19 pp al multiplicar. Los conjuntos (gana + 3+ goles, etc.) también mejoran a multiplicar (0.6–2.0 % de Brier, IC > 0). «Remata 2+ + 3+ goles» no pasa el criterio: se multiplica. |

### Experimento 29 · impacto de alineación en props (23-dic-2026)
Pregunta: ¿saber quién falta mejora la proyección de un jugador? Criterios fijados antes en `lab/criterios_alineaciones.md`. Nació del caso Suggs (`docs/auditoria_props_alineacion.md`), que **no** se usó para ajustar nada.

**29 · NBA** (`nba_alineaciones_datos.py`, `nba_alineaciones.py`, `nba_alineaciones_conocido.py`). Ajuste 2022-23 a 2025-26, prueba única 2026-27 al 22-dic, 7,747 jugador-partido. Mejora en log-verosimilitud contra el mismo modelo sin compañeros, IC 95 % por partido:

| Estadística | Modelo actual de la app | Con las ausencias reales | Sólo con las publicadas 60 min antes | Cumple |
|---|---|---|---|---|
| Puntos | -2.9 % | +1.14 % (0.94 a 1.34) | +1.00 % (0.74 a 1.25) | ✅ |
| Rebotes | -0.9 % | +0.99 % (0.74 a 1.23) | +0.70 % (0.39 a 0.99) | ✅ |
| Asistencias | -1.0 % | +1.27 % (1.00 a 1.54) | +0.93 % (0.60 a 1.24) | ✅ |
| Triples | -0.8 % | +0.75 % (0.52 a 0.97) | +0.61 % (0.32 a 0.88) | ✅ |
| P+R+A | -3.8 % | +1.52 % (1.28 a 1.76) | +1.26 % (0.94 a 1.55) | ✅ |
| Robos | -2.6 % | +0.53 % (0.35 a 0.73) | +0.45 % (0.22 a 0.67) | ❌ |
| Tapones | -4.0 % | +0.20 % (-0.02 a 0.41) | +0.09 % (-0.15 a 0.34) | ❌ |
| Pérdidas | -9.6 % | +0.84 % (0.58 a 1.08) | +0.48 % (0.17 a 0.78) | ❌ |
| Tiros intentados | -4.9 % | +2.66 % (2.30 a 3.02) | +2.28 % (1.86 a 2.68) | ✅ |
| Triples intentados | -8.1 % | +1.70 % (1.38 a 2.03) | +1.29 % (0.89 a 1.67) | ✅ |

- **Minutos:** el error medio baja de 4.77 a 4.32 (4.42 con lo publicado a tiempo, 4.14 con el quinteto confirmado).
- **A tiempo se conoce 63 % de las bajas nuevas** (472 de 746; sólo 3 falsas alarmas). Por eso la columna que decide es la segunda. Robos y pérdidas cumplían con las ausencias reales y dejaron de cumplir.
- **Dónde ayuda:** en el cuarto de casos con más bajas nuevas, asistencias mejora 2.6 % y tiros intentados 5.1 %.
- **Qué se probó y no quedó:** Poisson (18 % peor que la binomial negativa en puntos y PRA), árboles (igual que la regresión), y con/sin en cancha (aporta 0.03 a 0.09 puntos).
- **Contra el mercado: no le gana.** La apertura de DraftKings es más precisa en casi todo. Mezclado con ella sólo agrega algo en rebotes (−0.0024 de log loss, p = 0.012), y no está probado contra el cierre. Ningún ROI tiene IC arriba de 0. **No genera picks.**

**29b · otros deportes** (`ausencias_otros_deportes.py`). La misma idea, con ausencias reales:

| Deporte | Estadística | Casos | Mejora | IC 95 % | Cumple |
|---|---|---|---|---|---|
| NFL | Acarreos | 1,646 | +2.02 % | 1.50 a 2.52 | ✅ |
| NFL | Yardas por tierra | 1,667 | +0.54 % | 0.35 a 0.73 | ✅ |
| NFL | Targets | 5,094 | +0.51 % | 0.34 a 0.69 | ✅ |
| NFL | Recepciones | 4,831 | +0.39 % | 0.23 a 0.55 | ❌ |
| NFL | Yardas por recepción | 4,440 | +0.09 % | 0.05 a 0.12 | ❌ |
| NHL | Tiros a puerta | 51,721 | +0.04 % | 0.02 a 0.06 | ❌ |
| NHL | Puntos | 51,721 | +0.02 % | -0.00 a 0.04 | ❌ |
| NHL | Asistencias | 51,721 | +0.01 % | -0.01 a 0.04 | ❌ |
| NHL | Goles | 51,721 | +0.01 % | -0.01 a 0.03 | ❌ |
| Fútbol | Remates | 22,443 | +0.01 % | 0.00 a 0.01 | ❌ |
| Fútbol | Remates a puerta | 22,443 | +0.01 % | -0.01 a 0.04 | ❌ |
| MLB | Hits según lugar al bat | 16,392 | +0.05 % | -0.00 a 0.10 | ❌ |
| MLB | Bases totales según lugar al bat | 16,392 | +0.03 % | -0.02 a 0.07 | ❌ |

- **NHL y fútbol:** el efecto existe pero es diminuto. Nada que integrar.
- **MLB:** el lugar en el orden al bat sí cambia los turnos (4.5 el primero, 3.5 el noveno), pero la app ya acierta los turnos con el historial: el error baja de 0.581 a 0.573. En hits y bases totales no cumple. Está en receso; revisar con la temporada 2027.

**29c · NFL con lo que se sabe antes del partido** (`nfl_ausencias.py`): acarreos +1.56 % (IC 0.87 a 2.25) ✅; yardas por tierra +0.47 %, no llega al 0.5 % ❌. Sólo acarreos quedó en la app, como `nfl-ausencias-v1`, registrándose contra Pinnacle.

En la app, quién falta sale del plantel de ESPN (reserva de lesionados, equipo de práctica) y del reporte de lesiones. El reporte solo no basta: ESPN lo corta en 25 movimientos por equipo. «Active» no cuenta como que juega, porque también lo lleva quien el entrenador deja fuera.

Datos: SportsDataverse (origen ESPN y NHL) y nflverse, ambos CC-BY-4.0.

### Experimento 30 · réplica de «Beating the bookies with their own numbers» (23-dic-2026)

`kaunitz.py` replica la estrategia de Kaunitz, Zhong y Kreiner (arXiv:1710.02824): probabilidad de consenso = 1/momio promedio − ajuste (0.034 / 0.057 / 0.037); apostar si el mejor momio supera 1/(consenso − α), con α = 0.05. Se prueba en 13,265 partidos de las 5 ligas grandes (football-data.co.uk, 2014-2027), antes del partido y al cierre, y con la misma regla usando Pinnacle sin margen. Corrección Benjamini-Hochberg sobre las 12 variantes.

**Resultado: no se puede confirmar en ligas grandes.** Con α = 0.05 la regla casi no encuentra apuestas: 12 antes del partido y 28 al cierre en 13 mil partidos. El consenso y el mejor precio rara vez se separan tanto en mercados líquidos. Los ROI altos salen de muestras diminutas (IC de −58 % a +133 %) y ninguna variante con ≥ 100 apuestas queda demostrada. La más interesante es Pinnacle sin margen con α = 0.02 antes del partido: 399 apuestas, +12.5 % (IC −2.2 a +28.5). No es significativa y contrasta con el exp. 22 (12,441 apuestas al cierre, −1.1 %); queda sólo como candidata a seguimiento en papel. El artículo obtuvo 56 mil apuestas en 818 ligas, sobre todo ligas chicas con líneas lentas, y las casas limitaron sus cuentas al ganar.

### Experimento 31 · auditoría del motor de recomendaciones (24-dic-2026)

`auditoria_motor.py <base> <parte>` lee la base en modo sólo lectura. Partes: `fuentes`, `precios`, `picks`, `confianza`, `calibracion`; `unir` las junta en `resultados/auditoria_motor.json`. La regla de precios se fijó con el periodo de desarrollo y se midió en el siguiente.

- **Precios:** de los que parecían tener valor, sólo 33.1 % eran reales en validación (124). BetMGM de Action Network: 0 de 79. Con la regla nueva, 94.7 % (19, en 5 partidos).
- **Calibración:** Platt, isotónica y ensamble no mejoran a Pinnacle en ganador, hándicap ni total. No se activan.
- **Confianza:** no distingue aciertos de fallos fuera de muestra. Se desactiva.
- **Segmentos:** 77 probados con corrección BH; sólo quedan dos, ambos negativos.

Detalle y límites en `docs/auditoria_motor.md`.

### Experimento 32 · auditoría de la evidencia histórica (24-dic-2026)

`evidencia_senales.py <base> <parte>`, sólo lectura. Partes: `causas`, `precio`, `senales`, `universo`, `interacciones`, `nba`, `mercados`; `unir` las junta en `resultados/evidencia.json`. Los 274 «errores de precio», uno por uno, en `resultados/evidencia_errores_precio.csv`.

- **Error de precio:** 60 % era el margen de la casa, 23 % movimiento posterior. Otros 249 picks con el mismo defecto ganaron.
- **Señales:** ninguna mejora a Pinnacle, ni en los picks ni en 1,127 partidos sin elegir. Todas juntas empeoran el pronóstico (0.66596 contra 0.66257).
- **Interacciones:** 15 pares probados, 0 pasan. El mejor al ajustar (+7.5 pp) dio −3.8 pp en la prueba.
- **NBA:** «Rotaciones» y «Cambios de rol» sólo se conocen después del partido.
- **Registro:** 111 de 627 picks llevaban las señales de otro pick del mismo partido. Corregido hacia adelante; los viejos se excluyen.

Detalle y límites en `docs/evidencia_senales.md`.

### Experimento 33 · motor NBA de partido completo (24-dic-2026)

24 modelos (Elo, Kalman, regresiones, árboles, red neuronal, bayesianos, Monte Carlo y mezclas) con bajas publicadas, descanso y viajes. Criterios escritos antes de ver resultados en `criterios_nba_motor.md`. Orden: `nba_modelos_datos.py` → `nba_modelos.py` → `nba_comparar.py` → `nba_ablacion.py`, `nba_calibracion.py`, `nba_distribuciones.py`, `nba_minutos240.py`, `nba_mercado_propio.py` → `nba_exportar.py`; `nba_resumen.py` los junta en `resultados/nba_motor.json`.

- **Contra el mercado: ninguno gana.** El mejor (logística) queda 0.0135 de log loss atrás en 4,648 partidos (IC 0.0085 a 0.0182) y 0.0293 atrás en la prueba final de 355.
- **Contra Elo: sí mejoran.** Ridge, IC −0.0197 a −0.0111.
- **Apuesta simulada (cuota 1.60 o más):** los 21 modelos pierden, de −10 % a −28 %.
- **Lo que más aporta:** las bajas y la continuidad del quinteto. El momento de la temporada estorba.
- **Simulador:** mejora a la fórmula anterior en 9 de 10 estadísticas de jugador; no está probado contra cuotas.
- **Estado:** congelado como `nba-v1` y registrándose antes de cada partido. No genera picks.

Detalle en `docs/nba_motor.md`; repositorios revisados en `docs/NBA_RESEARCH_AUDIT.md`; fuentes de momios en `docs/fuentes_momios.md`.
