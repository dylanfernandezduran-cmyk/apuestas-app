# Criterios de aceptación — modelos especializados por mercado

Fijados el 22-dic-2026, **antes** de correr las pruebas de este bloque (experimentos 9 a 12). No se cambian después de ver resultados.

## Protocolo común
- Validación cronológica walk-forward: cada predicción usa sólo datos con fecha anterior al partido.
- Los hiperparámetros (ventanas, decaimiento, dispersión, regularización, ρ, λ3) se eligen **sólo** con el bloque de entrenamiento. La prueba se corre una vez.
- Siempre hay una comparación contra un modelo simple (M0). Donde existe un precio histórico, también contra el mercado sin margen de Pinnacle.
- Los intervalos de confianza son del 95 %, por bootstrap pareado por partido (2,000 remuestreos).
- Si se prueban varias variantes en un mismo mercado, se corrige por comparaciones múltiples (Benjamini-Hochberg, q = 0.10).
- Se registran todos los resultados, también los que fallan.

## Criterios
| Nivel | Qué tiene que cumplir |
|---|---|
| **Mejora sobre el modelo simple** | En prueba, la mejora de la métrica principal es ≥ 0.5 % y su IC 95 % no cruza 0 (después de la corrección BH). |
| **Información adicional al mercado** | Una mezcla mercado + modelo, ajustada sólo en entrenamiento, mejora el log loss del mercado sin margen con el IC 95 % de la diferencia totalmente por debajo de 0. |
| **Puede generar picks** | Las dos anteriores, y además ROI simulado con IC 95 % por encima de 0 y CLV medio > 0 en prueba. |

- Un mercado **sin** precio histórico sólo puede llegar a «mejora sobre el modelo simple». En ese caso queda en **simulación prospectiva**: se guardan predicciones congeladas antes del partido y se comparan después contra Pinnacle.
- Ningún modelo nuevo genera picks reales en este bloque.

## Métricas principales por mercado
| Mercado | Métrica principal | Complementarias |
|---|---|---|
| 1X2 | log loss | RPS, Brier, calibración |
| Más/Menos 2.5, ambos anotan, hándicap asiático | log loss binaria (el push cuenta como mitad, sin peso) | Brier, ECE |
| Conteos (córners, remates, remates a puerta, tarjetas, puntos, rebotes, asistencias, triples) | log-verosimilitud predictiva del conteo observado | MAE, RMSE, Brier en la línea típica, cobertura del intervalo 80 % |
| Combinados (P+R+A, doble-doble) | log-verosimilitud del total / log loss del evento | calibración |
