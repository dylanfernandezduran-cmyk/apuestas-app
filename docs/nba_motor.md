# Motor de predicción NBA (experimento 33, 24 a 26-dic-2026)

**Resultado: ningún modelo propio le gana al precio del mercado.** Los que usan bajas y descanso sí le ganan a Elo simple. Por eso Pinnacle sin margen sigue decidiendo los picks, y los 24 modelos quedan en laboratorio, registrándose antes de cada partido.

Los criterios se escribieron antes de ver resultados: `lab/criterios_nba_motor.md`.

## 1. Qué había y qué se encontró

| Área | Cómo estaba | Qué se hizo |
|---|---|---|
| Probabilidad oficial | Pinnacle sin margen, con respaldo de otra casa y cuota mínima 1.60 | Sin cambios. La huella de la regla sigue siendo `8302e40d5f07` |
| Modelo de partido | Elo simple, sólo informativo | 24 modelos congelados como `nba-v1` |
| Lesiones | ESPN, RotoWire y CBS | Se agrega el reporte oficial de la NBA, con la hora de cada cambio |
| Rotaciones | Efecto por jugador (li-v1), sin cuadrar el total del equipo | Minutos cuadrados a 240 y efecto de cada ausencia |
| Simulación | Resultado del partido | Partido por cuartos, prórroga y jugadores conectados |
| Props NBA/NHL en pantalla | **Error:** 3,612 de 13,817 props mostraban una app de fantasía como «mejor precio», con valor falso de hasta +31 %; 3,327 contaban dos veces la misma casa | Corregido. Sólo era de pantalla: nunca entró a los picks |
| Proveedores de cuotas | **Error:** uno con saldo bajo podía quedar apagado para siempre | Corregido. Ver `docs/fuentes_momios.md` |
| Fuga de datos | Reglas ya revisadas en la auditoría anterior | Prueba automática: ninguna variable del modelo contiene cierre, línea ni cuota |
| Historial | Protegido | Nada se reescribió. `nba_lab` sólo agrega versiones |

## 2. Fuentes de datos

Comprobadas desde GitHub Actions el 24-dic-2026.

| Fuente | Estado | Uso |
|---|---|---|
| ESPN | Operativa | Calendario, marcadores, boxscores, planteles, alineaciones |
| Reporte oficial de lesiones (PDF de la NBA) | Operativa | Estado de cada jugador. Se validó contra el lector de NBA_AI: 950 renglones en 11 fechas, coinciden |
| SportsDataverse (CC-BY-4.0) | Operativa | 14 temporadas de boxscores para entrenar |
| `stats.nba.com` | **Bloqueada**: 25 de 25 endpoints sin respuesta | No se usa |
| `cdn.nba.com` | **403** a un cliente que se identifica con honestidad | No se usa |

**Cuánto juega cada estado del reporte** (medido, no supuesto):

| Estado | 2025-26 | 2026-27 |
|---|---|---|
| Out | 0 de 10,997 | — |
| Doubtful | 0 de 91 | — |
| Questionable | 56.9 % de 476 | 61.8 % de 204 |
| Probable | 94.4 % de 178 | 88.4 % |
| Available | 85.6 % | 78.9 % |

## 3. Los modelos contra el mercado

Cada temporada se predice sólo con las anteriores. Menos log loss es mejor. Son 4,648 partidos en 2022-26 y 355 en la prueba final, que se miró una sola vez.

| Modelo | Log loss 22-26 | Contra el mercado (IC 95 %) | Acierto | Error margen | 2025-26 con reporte oficial | 2026-27 (prueba final) |
|---|---|---|---|---|---|---|
| Mercado (cierre) | 0.5891 | referencia | 68.6 % | 10.42 | 0.5691 | 0.6006 |
| M05 Logística | 0.6025 | +0.0135 (+0.0085 a +0.0182) | 66.8 % | 10.66 | 0.5851 | 0.6299 |
| M06 Ridge | 0.6036 | +0.0145 (+0.0098 a +0.0195) | 66.7 % | 10.67 | 0.5847 | 0.6270 |
| M21 Monte Carlo | 0.6044 | +0.0153 (+0.0103 a +0.0199) | 66.7 % | 10.67 | 0.5845 | 0.6267 |
| M24 Apilado | 0.6044 | +0.0153 (+0.0108 a +0.0200) | 66.5 % | 10.68 | 0.5833 | 0.6268 |
| M23 Mezcla ponderada | 0.6052 | +0.0161 (+0.0114 a +0.0208) | 66.8 % | 10.69 | 0.5855 | 0.6271 |
| M19 Impacto de bajas | 0.6061 | +0.0170 (+0.0116 a +0.0218) | 66.7 % | 10.7 | 0.5882 | 0.6242 |
| M11 CatBoost | 0.6072 | +0.0181 (+0.0130 a +0.0231) | 66.5 % | 10.72 | 0.5861 | 0.6307 |
| M10 LightGBM | 0.6080 | +0.0189 (+0.0138 a +0.0242) | 66.6 % | 10.72 | 0.5874 | 0.6300 |
| M09 XGBoost | 0.6082 | +0.0191 (+0.0139 a +0.0243) | 66.4 % | 10.72 | 0.5875 | 0.6272 |
| M20 Rotaciones | 0.6086 | +0.0196 (+0.0143 a +0.0247) | 66.8 % | 10.77 | 0.5826 | 0.6330 |
| M04 Elo + disponibilidad | 0.6093 | +0.0202 (+0.0151 a +0.0255) | 66.4 % | 10.75 | 0.5900 | 0.6276 |
| M13 Red neuronal | 0.6096 | +0.0205 (+0.0149 a +0.0260) | 66.9 % | 10.77 | 0.5932 | 0.6312 |
| M07 Bosque aleatorio | 0.6097 | +0.0207 (+0.0157 a +0.0261) | 66.6 % | 10.77 | 0.5861 | 0.6284 |
| M08 Extra Trees | 0.6118 | +0.0227 (+0.0171 a +0.0284) | 66.4 % | 10.81 | 0.5909 | 0.6311 |
| M14 Kalman | 0.6176 | +0.0286 (+0.0223 a +0.0348) | 66.2 % | 10.93 | 0.5994 | 0.6312 |
| M15 Bayesiano jerárquico | 0.6189 | +0.0298 (+0.0231 a +0.0364) | 65.3 % | 10.97 | 0.5979 | 0.6426 |
| M17 Posesiones | 0.6189 | +0.0298 (+0.0234 a +0.0362) | 65.9 % | 10.95 | 0.6002 | 0.6361 |
| M03 Elo | 0.6192 | +0.0301 (+0.0238 a +0.0366) | 65.8 % | 10.96 | 0.6002 | 0.6374 |
| M16 Cuatro factores | 0.6195 | +0.0305 (+0.0241 a +0.0369) | 65.7 % | 10.96 | 0.6019 | 0.6394 |
| M18 Jugadores disponibles | 0.6535 | +0.0644 (+0.0549 a +0.0746) | 61.1 % | 11.59 | 0.6562 | 0.6639 |
| M12 Bayes ingenuo | 0.6548 | +0.0657 (+0.0543 a +0.0775) | 65.3 % | 11.79 | 0.6363 | 0.6852 |

- **Con el precio de ese momento** (306 partidos de 2026-27, una hora antes): Pinnacle 0.6294, consenso de casas 0.6282, apertura 0.6313, movimiento de línea 0.6336. El mejor propio, XGBoost, 0.6392.
- **¿Agrega algo al precio?** No. El peso del modelo junto al mercado es 0.046, con intervalo de −0.161 a +0.262.
- **¿El movimiento de la línea agrega?** No demostrado (0.159, intervalo −0.412 a +1.021).
- **Total de puntos:** el mercado se equivoca por 14.19 y el mejor modelo por 14.64.

## 4. Apuesta simulada con cuota de 1.60 o más

Al precio de apertura, ventaja mínima de 3 % y una apuesta por partido, en 1,170 partidos. **Todos pierden.**

| Modelo | Apuestas | Acierto | Cuota media | ROI (IC 95 %) |
|---|---|---|---|---|
| M12 Bayes ingenuo | 491 | 40.3 % | 2.7 | −10.2 % (−20.9 a +0.4) |
| M18 Jugadores disponibles | 1,007 | 28.3 % | 4.02 | −14.2 % (−23.9 a −4.2) |
| M13 Red neuronal | 853 | 27.2 % | 4.23 | −15.7 % (−26.5 a −4.7) |
| M07 Bosque aleatorio | 790 | 27.7 % | 4.2 | −17.2 % (−28.1 a −5.2) |
| M16 Cuatro factores | 799 | 28.5 % | 3.92 | −17.8 % (−27.5 a −7.4) |
| M15 Bayesiano jerárquico | 803 | 29.0 % | 3.91 | −18.0 % (−28.3 a −7.0) |
| M03 Elo | 794 | 28.2 % | 3.98 | −18.1 % (−28.2 a −7.3) |
| M04 Elo + disponibilidad | 820 | 26.8 % | 4.12 | −18.1 % (−27.7 a −7.9) |
| M17 Posesiones | 789 | 28.0 % | 3.93 | −18.8 % (−28.3 a −8.3) |
| M20 Rotaciones | 780 | 27.7 % | 4.08 | −19.2 % (−29.1 a −8.8) |
| M19 Impacto de bajas | 741 | 26.9 % | 4.1 | −19.4 % (−30.2 a −8.4) |
| M10 LightGBM | 776 | 26.7 % | 4.22 | −19.6 % (−30.5 a −8.2) |
| M11 CatBoost | 765 | 26.4 % | 4.21 | −19.6 % (−30.9 a −9.0) |
| M09 XGBoost | 758 | 26.8 % | 4.21 | −20.1 % (−30.8 a −8.6) |
| M14 Kalman | 766 | 28.5 % | 3.94 | −20.4 % (−30.0 a −10.3) |
| M06 Ridge | 742 | 27.0 % | 4.07 | −20.6 % (−31.0 a −9.3) |
| M08 Extra Trees | 821 | 26.2 % | 4.2 | −20.7 % (−30.9 a −9.7) |
| M21 Monte Carlo | 735 | 26.5 % | 4.14 | −21.0 % (−31.0 a −10.4) |
| M23 Mezcla ponderada | 742 | 25.9 % | 4.22 | −22.6 % (−32.8 a −11.3) |
| M24 Apilado | 672 | 26.3 % | 4.09 | −25.9 % (−36.2 a −14.9) |
| M05 Logística | 627 | 26.6 % | 3.94 | −28.3 % (−37.8 a −17.8) |

Por rango de cuota, con la mezcla (M23):

| Cuota | Apuestas | Acierto | Acierto necesario | ROI |
|---|---|---|---|---|
| 1.60–1.69 | 29 | 55.2 % | 60.6 % | −9.0 % |
| 1.70–1.79 | 29 | 62.1 % | 57.7 % | +8.0 % |
| 1.80–1.89 | 30 | 20.0 % | 54.5 % | −63.4 % |
| 1.90–1.99 | 23 | 56.5 % | 51.1 % | +10.6 % |
| 2.00–2.20 | 62 | 46.8 % | 47.5 % | −1.1 % |
| 2.21 o más | 454 | 18.7 % | 26.6 % | −35.2 % |

Los dos rangos en positivo tienen 29 y 23 apuestas: no prueban nada. **No hay evidencia de un acierto sostenible con ganancia en 1.60 o más usando sólo modelos propios.**

## 5. Qué variables sirven

Se quita cada grupo y se mide cuánto empeora el pronóstico (Ridge, 2022-26).

| Variables | Cambio en log loss al quitarlas | IC 95 % | Lectura |
|---|---|---|---|
| Todo lo de alineación | +0.0099 | +0.0063 a +0.0134 | aporta |
| Continuidad, titulares que faltan y concentración | +0.0017 | +0.0005 a +0.0031 | aporta |
| Las tres fuerzas (Kalman, Bayes, Elo) | +0.0014 | +0.0006 a +0.0023 | aporta |
| Bajas netas (minutos y valor) | +0.0013 | +0.0001 a +0.0024 | aporta |
| Descanso y back-to-back | +0.0011 | +0.0000 a +0.0023 | no demostrada |
| Fuerza en casa del equipo | +0.0005 | −0.0001 a +0.0012 | no demostrada |
| Kalman | +0.0004 | +0.0001 a +0.0008 | aporta |
| Cuatro factores | +0.0002 | −0.0004 a +0.0008 | no demostrada |
| Bayesiano | +0.0002 | −0.0001 a +0.0004 | no demostrada |
| Forma últimos 5 y 10 | +0.0001 | −0.0002 a +0.0004 | no demostrada |
| Carga de 7 días | +0.0000 | −0.0003 a +0.0003 | no demostrada |
| Viaje y husos | +0.0000 | −0.0001 a +0.0002 | no demostrada |
| Eficiencia neta | −0.0000 | −0.0001 a +0.0000 | no demostrada |
| Altitud | −0.0000 | −0.0003 a +0.0003 | no demostrada |
| Talento disponible | −0.0001 | −0.0006 a +0.0005 | no demostrada |
| Elo | −0.0001 | −0.0005 a +0.0003 | no demostrada |
| Volatilidad | −0.0001 | −0.0003 a +0.0001 | no demostrada |
| Momento de la temporada | −0.0002 | −0.0004 a −0.0001 | estorba |

Dónde pierde menos y dónde más:

| Segmento | Partidos | Ridge | Mercado | Diferencia (IC 95 %) |
|---|---|---|---|---|
| Favorito claro (75 % o más) | 1,500 | 0.4659 | 0.4447 | +0.0213 (+0.0120 a +0.0302) |
| Favorito medio (60 a 75 %) | 2,023 | 0.6401 | 0.6311 | +0.0090 (+0.0019 a +0.0157) |
| Parejo (menos de 60 %) | 1,480 | 0.6987 | 0.6808 | +0.0179 (+0.0104 a +0.0253) |
| Alguien juega en días seguidos | 1,475 | 0.5977 | 0.5821 | +0.0156 (+0.0069 a +0.0246) |
| Sin días seguidos | 3,528 | 0.6084 | 0.5931 | +0.0152 (+0.0098 a +0.0204) |
| Bajas nuevas importantes | 1,141 | 0.5907 | 0.5861 | +0.0046 (−0.0076 a +0.0155) |
| Sin bajas nuevas importantes | 3,862 | 0.6095 | 0.5910 | +0.0185 (+0.0135 a +0.0234) |
| Primer cuarto de la temporada | 1,355 | 0.6189 | 0.6032 | +0.0157 (+0.0063 a +0.0254) |
| Resto de la temporada | 3,648 | 0.6001 | 0.5849 | +0.0152 (+0.0100 a +0.0204) |
| Local favorito | 3,047 | 0.5954 | 0.5823 | +0.0131 (+0.0076 a +0.0186) |
| Visita favorita | 1,956 | 0.6205 | 0.6017 | +0.0188 (+0.0108 a +0.0263) |

- **Calibración:** el ajuste de Platt mejora Ridge, bosque, XGBoost, Elo y la mezcla. La isotónica nunca lo demuestra.
- **Cuánta historia usar:** toda. Con sólo dos o tres temporadas empeora.

## 6. Lesiones y minutos

- **No todo lo que deja libre un ausente lo toman los de siempre.** Con 25 minutos o más vacantes, obligar a la rotación a sumar 240 empeora el error de 5.05 a 5.72 minutos (2025-26) y de 4.95 a 5.18 (2026-27). El resto se va a la banca.
- **Regla adoptada:** se reparte la mitad de lo que falta, con más peso a quien juega poco. El error de la banca bajó de 9.23 a 7.20 minutos en la temporada con que se eligió y de 6.71 a 5.74 en la siguiente; el de la rotación quedó igual.
- **Lo que no se puede asignar se dice.** Se muestra como «minutos para jugadores sin historial».

**Prueba con Franz Wagner (Orlando, 24-dic):**

| | Minutos | Tiros | Puntos |
|---|---|---|---|
| Deja libres | 33.9 | 19.7 | 25.4 |
| La rotación toma | 20.3 | 15.0 | 18.2 |

Los que más suben: Suggs +2.4 puntos, Vucevic +2.0, da Silva +1.9 y Black +1.8. Banchero también estaba fuera ese día; si jugara, subiría +2.5. En los partidos completos sin Wagner, Banchero promedió 23.8 puntos (48 partidos) contra 19.4 con él (26). El modelo toma sólo una parte de esos 4.4 puntos, porque la diferencia también trae rivales y minutos distintos. La prueba automática está en `tests/test_nba_motor.py`.

## 7. Simulador

Entre 10,000 y 60,000 simulaciones por partido, hasta que el error baja de 0.3 puntos. Se centra en Pinnacle cuando hay precio.

- **Parámetros** de 5,245 partidos: desviación del margen 13.8, del total 18.6, prórroga 5.1 %.
- **Props:** igual o mejor que la fórmula anterior en 9 de 10 estadísticas. En dobles-dobles, 0.196 contra 0.218 de usar la frecuencia reciente; en triples-dobles, 0.020 contra 0.063.
- **Poisson no sirve** para puntos ni PRA. La curva normal es la peor en casi todos los conteos.
- **Conexión entre selecciones:** puntos de un jugador junto con total alto ocurre 24.9 % de las veces; el simulador dice 25.7 %, y tratarlos por separado, 23.2 %.

## 8. Registro y autopsia

- Cada partido se registra desde 36 horas antes. Si cambia una baja, una duda, el quinteto o el historial, se **agrega** otra versión; la original no cambia.
- Al terminar se guardan hechos comprobables (reporte viejo, baja de última hora, prórroga, triples fuera de lo normal) en aciertos y fallos por igual.
- Ningún modelo se declara mejor con menos de 150 partidos registrados y un intervalo que excluya el cero.

| Lectura en pantalla | Significa |
|---|---|
| EXPERIMENTAL | El modelo ve más probabilidad que el precio. No es recomendación |
| ESPERAR CONFIRMACIÓN | La lectura cambia según juegue o no alguien en duda |
| EN OBSERVACIÓN | El modelo coincide con el mercado |
| PASS | Falta precio o no hay cuota de 1.60 o más |

## 9. Base histórica y formatos

Medido con 446,059 renglones de 14 temporadas de boxscores:

| Formato | Tamaño | Consulta de un jugador | Promedios por equipo |
|---|---|---|---|
| CSV comprimido | 9.7 MB | hay que leerlo todo (0.4 s) | — |
| SQLite | 44.2 MB | 5 ms | 255 ms |
| SQLite comprimido | 13.1 MB | 0.2 s para abrir, luego igual | igual |
| Parquet | **4.2 MB** | 35 ms (con DuckDB) | 45 ms |
| Parquet por temporada | 4.7 MB | 36 ms | 41 ms |
| DuckDB | 8.4 MB | 31 ms | 33 ms |

**Decisión:** la app sigue con SQLite comprimido, que ya funciona, no pide instalar nada y es el más rápido por jugador. El laboratorio usa Parquet. DuckDB no entra a producción: agrega 46 MB de instalación en cada corrida sin que haga falta.

La base de NBA_AI (2.0 GB) **no se subió al repositorio**: sirve para contrastar, repite datos que ya se tienen y trae datos de terceros. En el repositorio sólo hay archivos chicos: 0.8 MB de boxscores recientes y 0.9 MB de modelos.

## 10. Límites

- No hay jugada por jugada en la app, así que no se afirma nada de «minutos compartidos en cancha». Con y sin compañero son partidos completos.
- Sólo hay 355 partidos de esta temporada en la prueba final.
- Los precios de 2022 a 2025 vienen de SBR y los siguientes de DraftKings: no son la misma casa.
- El registro prospectivo empieza al publicarse esta versión. Es lo único que puede aprobar un modelo.
