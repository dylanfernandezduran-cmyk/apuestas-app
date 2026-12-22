# Fase 13 · NRNM Live: viabilidad (22-dic-2026)

| Componente | Fuente gratuita y autorizada | Estado en NRNM | Decisión |
|---|---|---|---|
| Marcador en vivo | ESPN (API pública del sitio; la app ya la usa) | ✅ `server/live.py`, la app lo consulta cada 30 s | Se mantiene |
| Estadísticas en vivo | ESPN summary (boxscore y jugadas) | ✅ parcial: jugadas y estadísticas de equipo | Se mantiene |
| Calificación provisional | Marcador de ESPN + reglas de liquidación de NRNM | ✅ ya se muestra («va ganando / perdiendo») | Se mantiene, marcada como provisional |
| Probabilidades actualizadas | ESPN publica una probabilidad de victoria en vivo para algunos partidos de NFL y NBA; es de ESPN, no de NRNM | 🔴 no integrada | Se podría mostrar como «probabilidad de ESPN», nunca como de NRNM ni como base de un pick |
| Precios en vivo | Ninguna fuente gratuita y autorizada: Action Network y The Odds API dan sólo antes del partido en el plan gratis; PropLine/OddsPapi tienen cupo diario que no alcanza para vivo; las casas no tienen API pública | ⛔ | Sin precios en vivo **no se muestran recomendaciones de valor en vivo** |

**Conclusión**: con $0 de presupuesto, NRNM Live sólo puede ser marcador, estadísticas y calificación provisional. Cualquier «valor en vivo» necesitaría un precio en vivo verificable, y hoy no existe una fuente gratuita y autorizada. No se programa nada que lo simule.
