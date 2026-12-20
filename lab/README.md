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
| Reporte oficial de lesiones NBA (PDF) | ❌ 403 desde la nube | — | Se usan CBS y RotoWire (ya en uso) |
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
