# Criterios del experimento 33 · motor NBA de partido completo

Escritos el 24-dic-2026, **antes** de ver ningún resultado de los modelos.

## Datos
- Partidos de 2013-14 a 2026-27 (boxscores de SportsDataverse, origen ESPN, CC-BY-4.0). 2013-14 sólo calienta los estados.
- Momios: 2022-23 a 2024-25, cierre de SBR; 2025-26 y 2026-27, apertura y cierre de ESPN/DraftKings; 2026-27, además, Pinnacle de la app. Sólo se usan para comparar.
- Bajas: «real» = quién jugó de verdad (cota superior, no se puede apostar con eso). «pub» = último reporte oficial de la NBA al menos 45 min antes. **La que decide es «pub».**

## Reparto en el tiempo
| Temporadas | Uso |
|---|---|
| 2014-15 a 2017-18 | sólo entrenamiento |
| 2018-19 a 2021-22 | elegir hiperparámetros |
| 2022-23 a 2025-26 | comparación fuera de muestra (cada una se predice sólo con las anteriores) |
| 2026-27 hasta hoy | prueba final, se mira una vez |
| Desde el 25-dic-2026 | registro prospectivo en la app: es lo único que puede aprobar un modelo |

## Qué cuenta como mejorar
1. **Contra el mercado:** log loss de «gana el local» menor que el del mercado sin margen en los mismos partidos, con intervalo de 95 % por jornada (bootstrap de días) que no toque el cero, después de corregir por el número de modelos (Benjamini–Hochberg al 5 %), y con el mismo signo en 2026-27.
2. **Contra el modelo de la app:** igual, contra Elo simple.
3. **Una variable entra** si quitarla empeora el log loss fuera de muestra en 2022-23 a 2025-26; si el intervalo toca el cero se reporta como «no demostrada».
4. **Apuesta simulada:** al precio de **apertura**, cuota mínima 1.60, ventaja mínima de 3 %, una por partido, 1 unidad. El cierre nunca se usa para decidir; sólo para medir CLV.

Si nada cumple el punto 1, el mercado sigue como referencia y los modelos se quedan en experimentación. Un acierto alto en cuotas bajas no cuenta como ventaja.
