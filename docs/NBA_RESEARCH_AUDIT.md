# Auditoría de nueve repositorios de NBA (24 a 26-dic-2026)

Se leyó el código de los nueve antes de decidir nada. **No se ejecutó ningún archivo, modelo guardado ni programa de ellos**: los `.pkl` pueden correr código al abrirse y `cmunch1` trae un `chromedriver.exe`. Tampoco se dio acceso a secretos.

**Regla de licencias.** Un repositorio sin licencia no se puede copiar, aunque sea público. De los seis que no tienen licencia sólo se tomaron ideas generales (qué variables o modelos probar) y todo se escribió desde cero. Los únicos con licencia MIT son `NBA_AI`, `Pirkn` y `nba_api`; tampoco se copió código de ellos.

## Resumen

| Repositorio | Commit leído | Licencia | ¿Sirve para predecir? | Qué quedó en NRNM |
|---|---|---|---|---|
| [NBA-Betting/NBA_AI](https://github.com/NBA-Betting/NBA_AI) | 84445cb | MIT | El más serio | Contraste de resultados y de nuestro lector del reporte de lesiones |
| [kyleskom/NBA-Machine-Learning-Sports-Betting](https://github.com/kyleskom/NBA-Machine-Learning-Sports-Betting) | 61ab6c6 | Sin licencia | Sí, con reservas | XGBoost, red neuronal y logística se probaron con código propio |
| [cmunch1/nba-prediction](https://github.com/cmunch1/nba-prediction) | 3868804 | Sin licencia | Sí | LightGBM propio; su lección sobre fuga de datos |
| [Pirkn/NBA-Game-Outcome-Prediction](https://github.com/Pirkn/NBA-Game-Outcome-Prediction) | b9fcd62 | MIT | Sí | Elo más promedios móviles, con código propio |
| [luke-lite/NBA-Prediction-Modeling](https://github.com/luke-lite/NBA-Prediction-Modeling) | 5af5465 | Sin licencia | Poco | Bayes ingenuo propio (M12) |
| [swar/nba_api](https://github.com/swar/nba_api) | e077ba5 | MIT | Es una fuente | Nada: NBA.com bloquea a GitHub Actions |
| [zostaff/basketball-analysis](https://github.com/zostaff/basketball-analysis) | 59a2ad4 | Sin licencia | No, es video | Nada |
| [CyrilleAD/basketball-analysis-system](https://github.com/CyrilleAD/basketball-analysis-system) | 33c6b6e | Sin licencia | No, es video | Nada |
| [avishah3/AI-Basketball-Shot-Detection-Tracker](https://github.com/avishah3/AI-Basketball-Shot-Detection-Tracker) | 4eb0044 | Sin licencia | No, es video | Nada |

## Uno por uno

### NBA-Betting/NBA_AI

| Pregunta | Respuesta |
|---|---|
| Qué aporta | Base SQLite pública (2.0 GB abierta, 129 MB comprimida) con partidos, boxscores, 17,582 reportes de lesiones, 1,689 líneas y **sus propias predicciones guardadas**. Modelos Ridge, XGBoost, red neuronal, Transformer y GAT |
| Qué ya teníamos | Boxscores, líneas y Elo |
| Qué nos faltaba | Leer el reporte oficial de lesiones |
| Qué se implementó | Lector propio del PDF oficial (`server/nba_reporte.py`) |
| Reutilización legal | La licencia MIT cubre su código. La base trae datos de NBA.com y ESPN, que esa licencia no cubre: sólo se usó para contrastar y no se publica |
| Desarrollado aparte | Motor de estados, 24 modelos, simulador |
| Resultados reproducidos | Con sus predicciones guardadas: en 169 a 172 partidos, error de margen 10.47 (Baseline) y 10.57 (Ensemble) contra 10.61 del cierre, diferencia no significativa (IC −0.77 a +0.46). En 394 a 434 partidos, 11.55 contra 10.83 del cierre, **peor** (IC +0.32 a +1.11). Contra el hándicap, 46 a 52 % |
| Limitaciones | El propio autor escribe que ningún modelo le gana a la línea de cierre |
| Descartado y por qué | Transformer y GAT: piden PyTorch y mucho cómputo, no caben en $0 y su autor no demuestra que ganen |

### kyleskom/NBA-Machine-Learning-Sports-Betting

| Pregunta | Respuesta |
|---|---|
| Qué aporta | XGBoost, red neuronal y logística con estadísticas de equipo; líneas de SBR desde 2007-08; criterio de Kelly |
| Qué ya teníamos | Kelly y comparación contra el precio |
| Qué se implementó | M05 Logística, M09 XGBoost y M13 Red neuronal, propios |
| Reutilización legal | Ninguna: no tiene licencia |
| Resultados reproducidos | No se ejecutó. Las mismas familias, entrenadas aquí en orden cronológico, pierden contra el mercado (`docs/nba_motor.md`) |
| Limitaciones | Prueba con el último 10 % de los datos y no compara contra el cierre partido por partido |
| Descartado y por qué | Sus modelos guardados: archivos de terceros que no se pueden verificar |

### cmunch1/nba-prediction

| Pregunta | Respuesta |
|---|---|
| Qué aporta | LightGBM y XGBoost con promedios móviles; publica su acierto en vivo |
| Qué ya teníamos | Promedios móviles |
| Qué se implementó | M10 LightGBM propio y prueba automática de fuga de datos |
| Reutilización legal | Ninguna: no tiene licencia |
| Resultados reproducidos | No se ejecutó. Su autor reporta 58 % de acierto (AUC 0.64) y 61.5 % en vivo en 2022-23. Nuestro LightGBM acierta 66.6 % en otros años, y aun así pierde contra el mercado (68.6 %) |
| Limitaciones | No usa lesiones ni compara contra cuotas |
| Descartado y por qué | `chromedriver.exe` y la extracción de NBA.com con navegador: programa sin verificar y sitio que bloquea servidores |

### Pirkn/NBA-Game-Outcome-Prediction

| Pregunta | Respuesta |
|---|---|
| Qué aporta | Elo más promedios móviles, con Ridge, XGBoost y red neuronal |
| Qué ya teníamos | Elo |
| Qué se implementó | M06 Ridge con Elo, Kalman y bajas, propio |
| Reutilización legal | MIT permite copiar con aviso; no hizo falta |
| Resultados reproducidos | No se ejecutó. Nuestro Ridge le gana a Elo (IC −0.0197 a −0.0111) y pierde contra el mercado |
| Limitaciones | No usa lesiones ni cuotas |
| Descartado y por qué | Nada en particular: lo útil ya está cubierto |

### luke-lite/NBA-Prediction-Modeling

| Pregunta | Respuesta |
|---|---|
| Qué aporta | Bayes ingenuo con reducción de variables (PCA) sobre los últimos 20 partidos |
| Qué se implementó | M12 Bayes ingenuo, como referencia simple |
| Reutilización legal | Ninguna: no tiene licencia |
| Resultados reproducidos | No se ejecutó. Su meta era 68 % de acierto y reconoce que no llegó: 63.5 % con Bayes ingenuo y 65.3 % con Elo. Nuestro Bayes ingenuo acierta 65.3 %, pero sus probabilidades son las peores de los 24 (log loss 0.6548) |
| Descartado y por qué | PCA: no se probó; la regularización ya cumple esa función |

### swar/nba_api

| Pregunta | Respuesta |
|---|---|
| Qué aporta | Cliente de Python para las estadísticas de NBA.com |
| Reutilización legal | MIT para el cliente. Los datos tienen los términos de NBA.com |
| Resultados reproducidos | Sonda desde GitHub Actions el 24-dic: los 25 endpoints de `stats.nba.com` agotaron el tiempo de espera; `cdn.nba.com` devolvió 403 a un cliente que se identifica con honestidad |
| Limitaciones | Su propia documentación avisa que NBA.com bloquea direcciones de nube |
| Descartado y por qué | No funciona sin una computadora encendida o sin disfrazar el cliente. No se evade el bloqueo. Alternativa en uso: ESPN, SportsDataverse (CC-BY-4.0) y el PDF oficial de lesiones |

### zostaff, CyrilleAD y avishah3 (visión por computadora)

| Pregunta | Respuesta |
|---|---|
| Qué aportan | Detectan jugadores, balón y tiros en video (YOLO y seguimiento) |
| Reutilización legal | Ninguna: no tienen licencia, y el video de los partidos tiene derechos |
| Resultados reproducidos | Ninguno: no publican pronósticos de partidos |
| Descartado y por qué | No predicen resultados. Necesitan video con derechos y tarjeta gráfica, fuera de $0. La información de tiros que darían ya viene en el boxscore y en la jugada por jugada |

## Conclusión

Ninguno de los nueve demuestra que le gana al precio de cierre. El único que lo mide bien, NBA_AI, concluye que no. Nuestros 24 modelos tampoco lo logran: detalle en `docs/nba_motor.md`.
