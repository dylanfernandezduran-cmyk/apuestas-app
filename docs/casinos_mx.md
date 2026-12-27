# Casinos mexicanos en NRNM — investigación e integración (25-dic-2026)

## Cómo se obtienen los momios

NRNM **no lee las páginas de los casinos**. Sus sitios cargan los momios con APIs internas que no están documentadas, y sus términos no autorizan automatizarlas. Las reglas del proyecto prohíben evadir protecciones o usar endpoints privados.

La vía autorizada es **OddsPapi**: un agregador con API documentada, llave propia (secreto `ODDSPAPI_KEY`) y plan gratis de 250 consultas al mes.

Se verificó con la llave real el 25-dic-2026 (workflow manual `NRNM OddsPapi sondeo`, run 51820197655). La primera llamada de Winpot devolvió 38 partidos de NBA, NFL y NHL, con 14,532 precios.

## Tabla de casinos

«OddsPapi» = vía el agregador. «Directo» = leer el sitio del casino.

| Casino | Dominio | Proveedor tecnológico | Vía OddsPapi (plan gratis) | Directo | Estado en NRNM |
|---|---|---|---|---|---|
| Winpot | winpot.mx | Altenar (desde 2023, según Altenar) | **Sí**: slug `winpot.mx`. OddsPapi lo marca como copia (`cloneOf`) del feed de Lottoland | No autorizado | **ACTIVO** (NBA, NFL, NHL, MLB, fútbol; ganador, hándicap, totales, totales por equipo y props) |
| Caliente | caliente.mx | — | Existe (`caliente`), pero **403 RESTRICTED_ACCESS** en el plan gratis | No autorizado | ACCESO RESTRINGIDO |
| PlayDoIt | playdoit.mx | — | No aparece en `/bookmakers` | No autorizado | SIN FUENTE |
| Novibet | novibet.mx | — | No aparece | No autorizado | SIN FUENTE |
| bet365 | bet365.mx | Propio | Sólo otras licencias (bet365, .de, .es…); no hay slug de México | No autorizado | NO COMPATIBLE (otra licencia ≠ México) |
| Betano | betano.mx | Kaizen (propio) | `betano.mx`, copia del feed general de Betano | No autorizado | Disponible en OddsPapi, aún no conectado |
| Codere | codere.mx | — | Sólo `codere.es` (España) | No autorizado | NO COMPATIBLE |
| Betway | betway.mx | Propio | `betway` (genérico, no específico de México) | No autorizado | Sin confirmar que sea el precio de México |
| Strendus | strendus.com.mx | — | No aparece | No autorizado | SIN FUENTE |
| Betcris | betcris.mx | — | `betcris`, copia de bookmaker.eu | No autorizado | Disponible en OddsPapi, aún no conectado |

## Qué hace NRNM con esos datos

1. **Revisión automática.** Dos veces al día en GitHub Actions: a las 9:00 corre todo; a las 16:00 sólo EE. UU. y Liga MX. En cada revisión se pide 1 consulta de Winpot y 1 de Pinnacle por cada grupo de hasta 5 torneos.
2. **Lectura de la respuesta.** Se usa un catálogo de mercados (`server/datos/oddspapi_mercados_v1.json`) generado de la respuesta real de `/v4/markets`.
   - Fútbol: se toman los mercados a 90 minutos.
   - EE. UU. y NHL: se toma el partido completo con tiempo extra, como liquidan las casas.
   - El participante 1 es el local; se verificó contra ESPN en los 9 partidos de Navidad.
3. **Comparación estricta.** Un precio de Winpot sólo se compara si Pinnacle tiene exactamente el mismo partido, mercado, periodo, línea, selección y jugador.
   - El margen se quita con el lado contrario. En 1X2 se quita con las tres salidas.
   - Sin la pareja exacta, el EV queda vacío.
4. **Criterio de «valor».** EV ≥ 2 % contra Pinnacle sin margen, momio ≥ 1.60, mercado activo y precio con menos de 3 horas.
5. **Historial.** Se guarda el momio de apertura observado, el actual, el mínimo y el máximo, y cada cambio con su hora (tabla `momios_mx_hist`). Se conserva 10 días.
6. **Salud.** Por casa se muestra el estado (ACTIVO, PARCIAL, SIN DATOS, DESACTUALIZADO, SIN LLAVE, ACCESO RESTRINGIDO, ERROR DE INTEGRACIÓN), la última consulta, el último éxito, el último error y el consumo del día y del mes.

## Limitaciones honestas

- **El precio de Winpot llega por un agregador**, que declara que es copia del feed de Lottoland. Puede diferir de lo que muestra winpot.mx: hay que confirmarlo antes de apostar.
- **Caliente** requiere un plan de pago de OddsPapi. PlayDoIt, Novibet y Strendus no tienen fuente autorizada gratuita.
- **Pocas actualizaciones.** Con 250 consultas al mes no se puede actualizar cada pocos minutos antes del partido.
- **Pendiente: importar capturas con OCR** (Tesseract.js en el navegador) para casinos sin fuente.

«—» en proveedor tecnológico = no verificado en esta investigación.
