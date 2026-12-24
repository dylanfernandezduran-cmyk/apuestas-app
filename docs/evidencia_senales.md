# Auditoría de la evidencia histórica (24-dic-2026)

Qué dicen de verdad los porcentajes que publicaba la app. Todo se reproduce con `lab/evidencia_senales.py` (experimento 32); números completos en `lab/resultados/evidencia.json` y cada derrota auditada en `lab/resultados/evidencia_errores_precio.csv`.

**Conclusión:** ninguna señal mejora a Pinnacle fuera de muestra. No se cambió ningún peso, mercado ni regla de decisión.

## 1. Por qué las barras sumaban 582 y las derrotas 574

Cada pick recibía un solo código con estas reglas, en este orden:

1. La cuota difiere más de 12 puntos de la probabilidad de referencia → «dato cruzado», **gane o pierda**.
2. Ganó → alguna de las tres clases de ganado.
3. Perdió con CLV mayor a +0.5 → «mala suerte». Con CLV menor a −0.5 → «error de precio».
4. Perdió sin CLV claro → «sorpresa» si tenía dos señales a favor y ninguna en contra; si no, «sin ventaja».

Las barras sumaban las cuatro clases de derrota (574) más «dato cruzado» (8). Siete de esos ocho picks **ganaron**. El total tampoco contaba la única derrota con dato cruzado, así que las derrotas reales eran 575. Hoy, con una calificada más, son 576.

Ya no pasa: las barras cuentan causas de picks perdidos y el total es uno solo.

## 2. Los 274 «errores de precio»

El CLV se calcula como probabilidad justa de cierre menos probabilidad implícita de la cuota, y esa cuota **incluye el margen de la casa**. Un pick a −110 en una moneda al aire nace con −2.4 puntos aunque la línea no se mueva nunca.

| Qué fue | Picks | % |
|---|---|---|
| Margen de la casa: sin él, el precio no empeoró | 165 | 60 |
| Movimiento posterior de Pinnacle | 62 | 23 |
| Sin Pinnacle comparable al registrar (20 sin publicar, 4 en otra línea) | 24 | 9 |
| Cuota desactualizada: la casa ya publicaba otra | 15 | 5 |
| Datos incorrectos: la probabilidad guardada no era la de Pinnacle | 8 | 3 |
| Mercado mal identificado | 0 | 0 |

- **No es la causa de perder.** Otros 249 picks tenían el mismo defecto y ganaron.
- **Variabilidad natural.** Con la probabilidad del cierre tocaba ganar 266 de 523 y se ganaron 249. La diferencia (−3.3 puntos, IC −7.6 a +1.1) cabe en el azar.
- **Cuánto costó.** En los 469 que se pueden separar, −55.6 u: −15.5 por margen, −5.1 por movimiento y −35.0 de azar.
- **Límite.** Ninguno de los 274 tenía una segunda fuente a esa hora, así que la cuota de la casa no se pudo contrastar.

## 3. Señales: acierto contra lo esperado

La vara vieja era fija: 55 % «ayuda», menos de 48 % «no ayuda». Un acierto sólo dice algo comparado con lo que ya decía el precio.

Además había un error de registro: las señales se guardaban una vez por partido y se copiaban a todos sus picks. **111 de 627 registros llevaban las señales de otro pick.** Se excluyen; no se reescribe el historial.

| Señal | Antes | En picks (limpio) | Esperado | p ajustado | En todos los partidos | Esperado | Ahora |
|---|---|---|---|---|---|---|---|
| Forma reciente | 46 % · no ayuda | 46.0 % (372) | 50.4 % | 0.35 | 50.7 % (1,859) | 51.8 % | Sin mejora demostrable |
| Modelo | 55.1 % · ayuda | 52.9 % (293) | 53.9 % | 0.73 | — | — | Sin mejora demostrable |
| Movimiento de línea | 53.5 % · neutra | 54.1 % (246) | 51.3 % | 0.54 | 52.2 % (1,462) | 49.0 % | Sin mejora demostrable |
| Dinero vs público | 55.2 % · ayuda | 59.7 % (129) | 48.9 % | 0.09 | 44.8 % (277) | 44.8 % | Sin mejora demostrable |
| Lesiones | 51.5 % · neutra | 53.5 % (101) | 50.7 % | 0.68 | 55.3 % (577) | 51.6 % | Sin mejora demostrable |
| Descanso | 51.8 % · neutra | 56.0 % (91) | 49.2 % | 0.47 | 52.9 % (361) | 52.5 % | Sin mejora demostrable |
| Contra el público | 37.9 % · no ayuda | 40.8 % (49) | 48.6 % | 0.48 | 55.3 % (1,920) | 55.8 % | Sin mejora demostrable |

«En todos los partidos» aplica las mismas reglas a 1,127 partidos, 3 horas antes, sin elegir picks. Es la prueba más limpia: no arrastra el sesgo de qué partidos escogió la app. Cuota, ROI, CLV e intervalos de cada lado están en la página Errores y en el JSON.

**Clases** (`server/evidencia.py`): *favorable* exige acertar más de lo esperado, pasar Benjamini-Hochberg al 5 % y mejorar partidos posteriores. *Desfavorable* exige lo mismo al revés. *Insuficiente*: menos de 200 lecturas o 100 partidos. *Posible error de datos*: al quitar los registros defectuosos cambia el sentido. *Sin mejora demostrable*: el resto.

## 4 y 5. Ablación e interacciones

Se parte de Pinnacle y se permite que las señales lo corrijan. Seis ventanas cronológicas, ajustando sólo con partidos terminados. Error del pronóstico (menos es mejor) en 1,738 casos de prueba: Pinnacle solo **0.66257**, con todas las señales **0.66596**. Ni agregar una sola ni quitar una sola pasa la corrección, en conjunto o por mercado.

Interacciones: se probaron los 15 pares, no los que se veían bien. Pasan **0**. El mejor par al ajustar (lesiones + forma, +7.5 puntos) dio **−3.8** en la prueba; si ninguna señal sirviera, el mejor de 15 pares saldría en +8.5 por puro azar.

## 6. Rotaciones y cambios de rol en la NBA (220 props)

| Hecho | n | Acierto | Esperado | IC de la diferencia | p ajustado |
|---|---|---|---|---|---|
| Rotaciones | 69 | 46.4 % | 53.4 % | −19.0 a +4.8 | 0.86 |
| Cambios de rol | 25 | 32.0 % | 53.7 % | −37.2 a −1.9 | 0.43 |

- **Los dos se conocen sólo después.** Salen de los minutos y tiros del boxscore final.
- **«Cambios de rol» es casi circular.** El uso por minuto casi es el resultado: en contra del pick va 1-11, a favor va 7-6.
- **Disponible antes:** reporte de lesiones con hora, alineación proyectada o confirmada, minutos de partidos anteriores, descanso y hándicap de Pinnacle. Con ninguno de los cinco indicadores previos (compañero en duda, partidos seguidos, posible paliza, minutos inestables, suplente) los picks aciertan distinto a lo esperado.
- **Las rotaciones raras no se pudieron anticipar** con esos indicadores. Pasan en 19 % de los partidos de equipo. Los cambios de rol fueron menos frecuentes con un compañero en duda (1.3 % contra 16.9 %), pero eso no movió el acierto (53.8 % contra 53.5 %).

## 7. Nada posterior decide el mismo partido

`tests/test_evidencia.py` falla si un módulo que decide picks importa la autopsia, el registro de errores de props o la vigilancia, o los consulta en la base. El registro de señales se congela al empezar el partido.

## 8. Los dos peores mercados

| | Picks | ROI (IC 95 %) | Acierto | Esperado | p ajustado | Todos los partidos |
|---|---|---|---|---|---|---|
| Fútbol, ganador visitante | 61 | −29.7 % (−54 a −2) | 32.8 % | 45.9 % | 0.45 | 28.9 % contra 31.3 % (394) |
| NHL, hándicap local | 40 | −25.6 % (−52 a +1) | 45.0 % | 60.4 % | 0.45 | 41.9 % contra 47.4 % (327) |

- Se recalificaron los 101: ningún resultado mal puesto, y en 726 partidos (327 de la NHL) el hándicap de Pinnacle concuerda siempre con su ganador. No hay lados cambiados.
- Entre 19 grupos sin ningún problema, el peor saldría en −32 % en promedio. Mirar muchos y señalar el peor produce esto.
- En la NHL todos los locales cubrieron menos de lo esperado en el periodo: no es algo de nuestros picks.
- **Decisión:** no se cambia nada. La NHL queda en vigilancia. El visitante de fútbol **ya estaba bloqueado** por una regla anterior (`learn.py`), que veta un grupo cuando el intervalo de su ROI queda bajo cero sin corregir por cuántos grupos se miran. La evidencia que lo sostiene es débil, así que quitar ese bloqueo entra a simulación. Mientras tanto se conserva: es preferible no recomendar.

## 9 y 10. Lo que cambió en la app

- **Cinco clases** en lugar de «ayuda / neutra / no ayuda», en la página Errores y en el asistente.
- **Causas separadas:** «Se pagó de más» (se sabía antes) y «La línea se movió después» (no se sabía). La primera se muestra también en los ganados.
- **Cada pick guarda sus propias señales.**
- **«Alineaciones confirmadas» ya no cuenta como lesión a favor:** vale igual para los dos lados.
- **Textos sin promesas.** Decían que ir contra el público «ha perdido en el récord». La regla sigue, marcada como freno preventivo en evaluación.

**Vigilancia continua** (`server/vigilancia.py`), en cada actualización del sitio:

- **Degradación.** Niveles, mercados, señales y props contra lo que prometía el precio. Se usa un detector de e-valores porque se revisa muchas veces al día y un valor p normal acabaría dando falsas alarmas. Avisa por el mismo canal que las revisiones de modelos.
- **Primera lectura.** De 42 series, ninguna está degradada. Dos quedan en observación por precio: en los 112 picks «con valor» Pinnacle bajó 0.9 puntos en promedio después de registrarlos, es decir, parte del valor era un precio que aún no se acomodaba. Casi todos son anteriores a la regla de precios del 24-dic-2026.
- **Simulación.** Antes de cada partido se guardan todas las opciones evaluadas con lo que decía cada señal, no sólo los picks. Hay cinco cambios candidatos escritos con su criterio antes de tener datos: quitar el bloqueo «contra el público», quitar el de «línea o dinero en contra», quitar el del visitante en fútbol, ajustar totales con el movimiento y ajustar hándicaps con las bajas. Sólo cuentan partidos desde el 25-dic-2026.
- **Candado.** Cumplir el criterio deja el cambio en «listo para revisión». Las reglas vigentes tienen una firma y las pruebas fallan si alguien las cambia sin pasar por aquí.

## Límites

- 48 días de datos. Para detectar una ventaja real de 3 puntos hacen falta unas 2,200 lecturas por señal.
- Los pesos de los dos ajustes en simulación salieron de estos mismos partidos: por eso su prueba empieza de cero.
- «Modelo» sólo se puede medir en los picks: no se guardaba para el resto de los partidos. Desde hoy sí.
- El aviso de degradación es exigente a propósito: tarda en saltar, pero casi no da falsas alarmas.
