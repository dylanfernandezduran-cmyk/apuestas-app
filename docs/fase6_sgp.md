# Fase 6 · NRNM SGP Lab (22-dic-2026)

**Evidencia (experimento 19, `lab/sgp_futbol.py`, 2,623 partidos de prueba con cierre de Pinnacle):** multiplicar patas del mismo partido se equivoca de forma sistemática.

| Combinación | Real | Multiplicar | Matriz | Mejora log-loss | Pasa criterios |
|---|---|---|---|---|---|
| Ambos anotan y más de 2.5 | 41.9 % | 26.2 % | 37.2 % | +7.6 % | sí |
| Empate y menos de 2.5 | 18.3 % | 12.5 % | 20.2 % | +2.5 % | sí |
| Local y más de 2.5 | 26.2 % | 23.3 % | 25.9 % | +0.5 % | no (IC cruza 0) |
| Visitante y más de 2.5 | 19.3 % | 16.2 % | 17.4 % | +0.5 % | no |
| Local y menos de 2.5 | 16.5 % | 20.3 % | 17.8 % | +0.5 % | no |
| Local y ambos anotan | 20.2 % | 21.4 % | 18.5 % | −0.3 % | no |

**Qué se construyó**
- `server/sgp.py`: probabilidad conjunta exacta en fútbol (matriz de marcadores) y simulada en NBA/NFL (normal bivariada con desviaciones y correlación medidas). Detecta patas incompatibles (prob. 0) y redundantes (una implica a la otra). Las props de jugador con mercados de equipo NO se calculan: esa dependencia no se ha medido.
- SGP Lab en la pestaña Simulación: eliges patas y muestra conjunta, producto y tipo de correlación. Misma matemática en el navegador (comprobada contra Python).
- Sin precios SGP verificables: nunca se muestra EV, sólo probabilidad y cuota justa.

**Retos y tickets corregidos**
- Tickets aplicaban un descuento fijo de 12 % por pata (25 % si eran del mismo partido): era una ponderación arbitraria. Ahora: partidos distintos = producto exacto (eventos independientes); mismo partido = SGP Lab o «no calculable», y nunca EV.
- Retos (parlay y escalera) sólo usa patas de partidos distintos; ahora lo dice explícitamente.
