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
