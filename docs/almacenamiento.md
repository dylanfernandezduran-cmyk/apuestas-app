# Almacenamiento de la base (Fase 1, 22-dic-2026)

## Qué se arregló

| Problema (auditoría 22-dic) | Arreglo | Evidencia |
|---|---|---|
| 345 picks con CLV = −999 (marca de «sin dato») | `clv` queda NULL y la razón va en `clv_status` (`sin_cierre`, `sin_precio`, `mercado_sin_cierre`). Migración automática al abrir la base. Los promedios ya no pueden mezclar la marca. | `tests/test_almacen.py::test_clv_sentinel_migrated_to_null`; base real: 0 filas con −999 tras migrar |
| CLV sólo como promedio global | `record.clv_breakdown()` → por deporte, liga, mercado, modelo (basis), nivel y casa, con IC 95 % y % que le ganó al cierre; en `/api/record` (`clv`) | `lab/resultados/clv_desglose.json` |
| `ext_odds` no quitaba repetidas con líneas alternas | la línea entra en la clave de la limpieza y del «sólo lo que cambió» | 50 944 filas repetidas quitadas en la base real (28 %) |
| PropLine guardaba todas las líneas alternas | sólo la línea principal de cada casa y las que Pinnacle también publica | última corrida real: líneas 51 132 → 8 533 filas; props 23 226 → 13 933 |
| Rama `estado` se sobrescribe y sólo había un respaldo manual | respaldo diario completo en el release **respaldos** (14 diarios + el 1.º de cada mes, 12 meses), descargado de vuelta y verificado con `integrity_check` (prueba real de restauración) | `scripts/diario.sh`, prueba local con gh simulado |
| Nada impedía guardar una base dañada | antes de guardar: `PRAGMA quick_check`, tablas requeridas, las tablas protegidas no pueden perder filas y las demás sólo pueden bajar lo registrado (limpieza o compactación archivada). Si falla: no se toca `estado`, la base va al release **cuarentena** y se avisa | `server/almacen.py check` |
| Sin restauración automática | si la base de `estado` falla la revisión, se restaura el último respaldo diario | `pages.yml`, paso «Restaurar base» |
| Crecimiento sin límite | archivo mensual (release **archivo**) con el historial completo de cuotas de casas que no son Pinnacle de partidos de hace más de 30 días; en la base quedan apertura y cierre. Pinnacle nunca se compacta. La compactación sólo borra un evento si el archivo descargado de vuelta tiene todas sus filas | `tests/test_almacen.py::test_archive_then_compact_*`, `test_compact_skips_event_if_archive_incomplete` |
| Fallos silenciosos | `scripts/alerta.sh`: aviso al celular (ntfy) + issue con etiqueta «alerta» (GitHub manda correo). Avisa: base dañada, filas perdidas, respaldo fallido, base > 60 MB comprimida, push fallido, más de 90 min sin guardar | `pages.yml`, `vigia.yml` |
| La cadena podía morir sin que nadie se enterara | `vigia.yml`: cada hora revisa la última corrida exitosa; si pasa de 75 min avisa y relanza. Los lunes prueba la restauración completa del último respaldo | `.github/workflows/vigia.yml` |

## Tablas protegidas (su conteo nunca puede bajar)
picks, pick_versions, predictions, extra_picks, prop_picks, pm_preds, cc_preds, conf_log, sim_preds, lineup_snap, inj_events, splits.

## Restaurar a mano
1. Releases → **respaldos** → descargar `nrnm-AAAA-MM-DD.db.gz`.
2. `gunzip` y `python -m server.almacen verificar history.db`.
3. Para investigación con historial completo: descargar `archivo-AAAA-MM.db.gz` del release **archivo** y hacer `ATTACH`.

## Pérdida conocida
Del 21-dic 02:16 al 22-dic 10:24 UTC la base no se guardó (pasaba de 100 MB): esas ~32 h de cuotas no existen. No se pueden recuperar.

## Cuotas de props y proveedores (24-dic-2026)

En dos días la base comprimida pasó de 20 a 65 MB, camino otra vez al límite de 100 MB. La mitad eran cuotas de props, que llegan a un millón de filas por día.

| Tabla | Se archiva completa | Sale de la base |
|---|---|---|
| `prop_odds` (sin Pinnacle) | 12 h después de la última cuota; quedan apertura y cierre | a los 2 días |
| `ext_odds` | a los 2 días; quedan apertura y cierre | a los 5 días |

- Van al release **archivo**, un `archivo-cuotas-AAAA-MM-DD-HHMM.db.gz` por noche. Para una investigación con cuotas viejas, descargarlos de ahí.
- Una fila sólo sale si la tabla `archivadas` dice en qué archivo verificado quedó y no llegaron cuotas después.
- Se quedan completas las cuotas de Pinnacle y las de partidos con un pick de BetMGM.
- Medido en una copia de producción: 64 MB → 43 MB la primera noche → 28 MB tres noches después.
- La alerta de tamaño ahora avisa a los 75 MB.
