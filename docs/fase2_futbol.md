# Fase 2 · Mercados de fútbol (22-dic-2026)

| Mercado | Antes | Ahora | Qué es | Precio verificable |
|---|---|---|---|---|
| Remates por jugador | 🧪 genérico | 🧪 modelo especializado M2 en la app (M4 con alineación confirmada) | Modelo propio | DraftKings (ESPN) cuando lo publica |
| Remates a puerta por jugador | 🧪 genérico | 🧪 M2 / M4 | Modelo propio | DraftKings |
| Faltas cometidas | 🟡 sólo lab | 🧪 M1 / M4 en la app | Modelo propio | no hay fuente gratis |
| Faltas recibidas | 🟡 sin probar | 🧪 probado (+5.4 %, +9.2 % con alineación) y en la app | Modelo propio | no hay fuente gratis |
| Atajadas | 🟡 sólo lab | 🧪 M1 en la app | Modelo propio | no hay fuente gratis |
| Goleador | 🧪 genérico | 🧪 M3 en la app | Modelo propio | DraftKings |
| Tarjetas por jugador | 🟡 sólo lab | 🧪 M5 (logística) en la app | Modelo propio | DraftKings |
| Asistencias | 🟡 | 🟡 experimental M1: ningún modelo superó al simple | Modelo propio (no validado) | DraftKings |
| Anota o asiste | 🔴 | 🟡 experimental: goleador × asistencias, supuestos independientes | Experimental | — |
| Remates / a puerta por equipo | 🟡 sólo lab | 🧪 suma de jugadores (no validada como total de equipo) | Experimental | no hay fuente gratis |
| Hándicap europeo 3 vías | 🔴 | 🧪 desde la matriz Dixon-Coles | Derivado de Pinnacle | ninguna fuente gratis lo publica |
| Goles 2.º tiempo | 🔴 | 🧪 matriz por mitad con el reparto medido | Derivado de Pinnacle | no hay precio de 2.º tiempo |
| ML y hándicap 2.º tiempo | 🔴 | 🧪 igual | Derivado de Pinnacle | no hay precio |
| Portería a cero | 🟡 | 🧪 desde la matriz, se congela y se califica | Derivado de Pinnacle | — |
| Córners / tarjetas por mitades | ⛔ | ⛔ sin cambios: no hay datos nuevos que justifiquen repetir el experimento | — | — |

**Infraestructura nueva**
- `server/futbol_datos.py`: historial de ESPN por jugador y partido en la base (tablas `fut_partido`, `fut_jp`), incremental (~400 partidos por corrida hasta completar desde ago-2025), con hora de ingreso para saber qué se sabía antes de cada partido. 9 ligas.
- `server/futbol_jugadores.py`: los modelos del experimento 14 en Python puro. `lab/resultados/futbol_jugadores_app_check.json` muestra que reproduce al laboratorio.
- `fj_preds`: cada predicción de jugador se congela antes del partido (versión `fj-2026-12-22`) y se califica con el resultado de ESPN.
- Pestaña «👟 Jugadores (modelo)» en el juego (partidos de las próximas 48 h) y en Simulación: hándicap europeo, portería a cero y mitades.

**Error encontrado y corregido**: el motor Monte Carlo usaba `numpy`, que no estaba en `requirements.txt`. En GitHub Actions la importación fallaba sin aviso: la pestaña Simulación nunca apareció en el sitio y `sim_preds` no existe en la base. Se agregó `numpy`.
