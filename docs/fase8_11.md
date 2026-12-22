# Fases 8 a 11 · Investigación, consenso, validación prospectiva y métricas (22-dic-2026)

## Fase 8 · ¿Las señales sobreviven contra Pinnacle? (experimento 21)
- 919 registros prospectivos (córners/tarjetas y props NFL) contra el precio de Pinnacle del mismo momento; 40 segmentos (deporte, liga, mercado, local/visitante, rango de momio, rango de probabilidad, horas antes) con Benjamini-Hochberg.
- **Ninguno sobrevive.** En conjunto el modelo es peor que Pinnacle (Brier 0.2637 vs 0.2453).
- Córners del visitante: +7.9 % pero IC cruza 0; con la varianza observada harían falta ~1,560 registros para detectar una mejora de 2 %.
- Hándicap de córners, anotador de TD (#70) y jugadores de fútbol: 0 calificados todavía; quedan en seguimiento.
- No se eligió ningún segmento a posteriori: se reportan todos (`lab/resultados/senales_vs_pinnacle.json`).

## Fase 9 · Consenso de casas (experimento 20)
- Misma línea y mismo momento (última foto de cada casa en la hora antes del inicio), ML y totales de NBA/NHL/NFL, ≥ 3 casas. Pesos por calidad elegidos en la primera mitad y probados en la segunda.
- 182 partidos de prueba: Pinnacle log-loss 0.6407. Consenso 0.6417, mediana 0.6412, ponderado 0.6417, sin desactualizadas 0.6479, sin atípicos 0.6413, sin duplicados 0.6417, Pinnacle+consenso 0.6411. **Ninguna variante mejora a Pinnacle.**
- Dependencia entre casas: ningún par de casas fue idéntico en > 90 % de los partidos (la tabla de correlaciones está en el JSON).

## Fase 10 · Validación prospectiva
- PR #70 integrado: el hándicap de córners y el anotador de TD por oportunidades ya se registran; 0 calificados todavía.
- Cada registro lleva su **versión de modelo** (`cc-v1`, `cc-hcp-#70`, `pm-v1`, `pm-td-#70`, `fj-2026-12-22`, `mc-v1`). Los congelados no se tocaron.
- Tamaño de muestra necesario por mercado en `senales_vs_pinnacle.json` (`n_para_1pct`, `n_para_2pct`). 150 es sólo el punto de revisión.

## Fase 11 · Métricas (Récord → 📈 Métricas)
- Por tipo de decisión, sin mezclar: comparación de precios, props con valor, probabilidad del mercado (seguro / inclinación), histórico sin nivel, mercados experimentales.
- Desgloses de los picks oficiales por liga, mercado, base, rango de momio y rango de probabilidad, con IC 95 % (Wilson para acierto, t para ROI) y CLV.
- Curva de calibración (gráfica), ventanas móviles de 50 picks, semanas y estabilidad (1.ª vs 2.ª mitad).
- Modelos en evaluación contra Pinnacle (Brier y log-loss).
- **Auditoría de fórmulas** sobre la base real: unidades 0 diferencias en 1,179 picks; liquidación de ML 0 diferencias en 283; CLV 0 marcas inválidas; EV 57 diferencias de 709 (todas en picks históricos sin nivel: el EV se guardó con otra cuota de referencia).
- Hallazgo: las props con valor ganan +20.4u a 1u plano pero +11.7u con su tamaño de apuesta variable.
