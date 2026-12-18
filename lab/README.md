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
