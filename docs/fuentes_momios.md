# Fuentes de momios (24 a 26-dic-2026)

## Qué se corrigió

| Problema | Causa | Arreglo |
|---|---|---|
| Fuentes marcadas como inactivas sin estarlo | El panel esperaba respuesta en cada corrida, aunque la fuente se consulta cada 2 a 12 horas | El estado toma en cuenta cada cuánto toca y muestra la hora de la siguiente consulta |
| Un proveedor podía quedar apagado para siempre | Con saldo bajo guardado, nunca se volvía a preguntar | El saldo caduca al cambiar el mes o después de 24 horas |
| 403 de Pinnacle y Action Network | Se reintentaba con otro cliente, lo que podía parecer evasión | Sin segundo intento. Tras tres 403 seguidos, pausa de 15 minutos |
| 429 | Se leía siempre como «cupo agotado» | Se separa cupo de ritmo y se respeta `Retry-After` |
| Consumo que no cuadra | Sólo se contaba el propio | Se muestra también lo que reporta el proveedor. En The Odds API quedan 20 de 500, aunque la app contó 9 usados: el resto se gastó fuera de la app |
| Errores que no quedaban registrados | Los 429, 5xx y tiempos agotados no se anotaban | Se anotan y salen en el panel |
| Mercados mal identificados | BetMGM de Action Network publica los lados cruzados | Ya estaba excluido; se mantiene |
| Apps de fantasía como casa | PrizePicks y Pick6 publican +100 fijo | Se clasifican casas, fantasía, intercambio y sorteo. Sólo las casas dan «mejor precio» |
| Casas repetidas | Kambi surte a Unibet, BetRivers, betPARX y Bally Bet con el mismo precio | Cuentan como una sola familia para el consenso |
| Props retirados que seguían en pantalla | Se guardaba el último precio aunque ya no se publicara | Antes del partido sólo sale lo que la casa sigue publicando |

**Casas que copian a otra** (medido en 8 partidos): Pick6 = PrizePicks 100 %, betPARX = Unibet 96 %, bet99 = elabet 94 %, BetRivers = Unibet 91 %, Courtside = DraftKings 80 %. Cinco proveedores con el mismo momio de FanDuel siguen siendo una sola casa.

## Llaves que faltan

Se agregan en GitHub → Settings → Secrets and variables → Actions. **Nunca en el chat ni en el código.** No se creó ninguna cuenta.

| Orden | Secreto | Proveedor | Qué daría | Estado de la integración |
|---|---|---|---|---|
| 1 | `ODDSLINK_API_KEY` | [OddsLink](https://oddslink.app/pricing/) | Pinnacle por vía autorizada y otras 67 casas | Lista y probada con datos de ejemplo |
| 2 | `SPORTSGAMEODDS_API_KEY` | [SportsGameOdds](https://sportsgameodds.com/pricing) | Props de NBA en cuatro casas grandes | Lista y probada con datos de ejemplo |
| 3 | `RUNDOWN_API_KEY` | TheRundown | Segunda lectura de DraftKings, FanDuel y BetMGM | Lista |
| 4 | `SPORTWIZZARD_API_KEY` | SportWizzard | Props | Lista |

«Probada con datos de ejemplo» no es «operativa». Se dará por operativa cuando responda con la llave real.

## Los 14 proveedores revisados

Leído en sus páginas públicas de precios, documentación y términos el 24-dic-2026. No se abrió ninguna cuenta.

| Proveedor | Plan gratis | Cobertura | Derechos | Decisión |
|---|---|---|---|---|
| [OddsLink](https://oddslink.app/pricing/) | 1,000 consultas/mes, sin tarjeta | 68 casas, incluida Pinnacle | Permite mostrar en app propia, no revender | ✅ Integrado, falta llave |
| [SportsGameOdds](https://sportsgameodds.com/pricing) | 2,500 partidos/mes | 9 casas y props | Permite mostrar con valor propio, no redistribuir | ✅ Integrado, falta llave |
| [PulseScore](https://pulsescore.net/pricing) | 500 consultas/mes | 85 casas, una por consulta | Permite productos propios | Reserva: OddsLink rinde más por consulta |
| [MoviOdds](https://moviodds.com/pricing/) | 5,000 consultas/mes | Sólo bet365 | Permite apps propias | No: bet365 ya se tiene |
| [SharpAPI](https://docs.sharpapi.io/en/pricing/) | 12 por minuto | 2 casas, 60 s de retraso | Permite mostrar si se marca el retraso | No: aporta poco |
| [ParlayAPI](https://parlay-api.com/pricing) | 1,000 créditos/mes | Amplia | El plan gratis **prohíbe** mostrar en público y entrenar modelos | ❌ |
| [InferSports](https://infersports.dev/pricing) | 5,000 al día | Fútbol en 6 casas asiáticas | — | No: sin NBA ni Pinnacle gratis |
| [Football Odds API](https://footballoddsapi.com/pricing) | Sólo demo; desde 29 USD/mes | Fútbol | No redistribuir | ❌ De pago |
| [Sportsbook API](https://sportsbookapi.com/) | 50 al día por RapidAPI | Casas de EE. UU. | Por revisar | Reserva |
| [RapidOddsAPI](https://rapidoddsapi.com/) | 250 créditos en total | Australia | — | ❌ |
| [GetOdds API](https://getoddsapi.com/pricing) | 25 consultas/mes | — | Pide dar crédito | ❌ Insuficiente |
| [sportdb.io](https://sportdb.io/pricing) | 100 al día | Sólo una muestra del mejor precio | — | ❌ |
| [RealTimeSportsAPI](https://realtimesportsapi.com/pricing) | 125/mes después del primer mes | Sin cuotas | — | ❌ |
| [API-Sports](https://api-sports.io/sports/nba) | 100 al día | NBA | La página respondió 403: **no se verificó** | Sin decidir |

**México:** ninguno de los 14 publica Caliente, Codere ni PlayDoIt. Winpot llega por OddsPapi (`docs/casinos_mx.md`).

## Pinnacle

El precio justo sale de la API de invitado de Pinnacle, que es pública pero **no está documentada**. Desde esta versión no se insiste si la rechaza. La vía autorizada es OddsLink: con la llave puesta, primero se compara que ambos precios coincidan y luego se decide el cambio. No se hará solo, porque mueve la referencia de todos los picks.

ESPN conserva un segundo intento con otro cliente cuando da 403. Es una fuente pública de marcadores, no de cuotas, pero queda dicho.
