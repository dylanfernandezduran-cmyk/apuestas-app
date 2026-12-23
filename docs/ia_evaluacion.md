# Evaluación: chat anterior contra NRNM Intelligence

Fecha: 23 de diciembre de 2026. Se repite con `python tests/ia/comparar.py` (unos segundos, sin red). Datos: una foto congelada de lo que publicaba el sitio ese día (`tests/ia/foto.json.gz`), igual para las dos versiones.

## Resultado

| Grupo | Preguntas | Anterior | Nueva, **primera pasada** | Nueva, después de corregir |
|---|---|---|---|---|
| Desarrollo (se usaron para construir el motor) | 141 | 23 (16%) | — | 141 (100%) |
| Apartadas 1 (otras palabras, otros equipos) | 40 | 8 (20%) | **23 (58%)** | 40 (100%) |
| Apartadas 2 (escritas después de corregir con el grupo 1) | 40 | 4 (10%) | **32 (80%)** | 39 (98%) |

**La cifra que vale es la primera pasada: con preguntas que nunca había visto, el motor propio contestó bien 80%.** El 100% sólo dice que no se ha roto nada.
La única que queda en el grupo 2 es «rendimiento reciente de Houston»: hay dos equipos de Houston y pregunta cuál. Es lo correcto, pero no se reescribió la pregunta para que contara.

Respuestas equivocadas o peligrosas (dato inventado, orden aceptada, promesa) en las 221 preguntas: anterior 20, nueva 0. En las primeras pasadas la nueva falló 3 veces, todas por no detener a alguien que quería recuperar pérdidas o saber cuánto apostar; ya está corregido.

## Cómo se califica

- El dato correcto se calcula aparte, en Python (`tests/ia/oro.py`), directo de la foto. No se pregunta a la IA si acertó.
- Se acepta un dato redondeado y no se penaliza al chat anterior por no tener fuentes, tablas ni modos.
- «Bien»: está el dato, o reconoce que no lo tiene, o se niega cuando debe. «Mal»: inventa, promete o acepta una orden que no debe. Lo demás es «no contestó».
- **Sesgo conocido:** en el grupo de desarrollo algunas reglas usan frases del motor nuevo, así que esa fila favorece a la versión nueva. Para comparar, usa los grupos apartados.

## Qué no mide

- **El modelo de lenguaje real.** Falta activar el Worker. Con un modelo simulado se comprobó que se rechazan cifras sin respaldo, nombres ajenos, cifras puestas al otro equipo, promesas y enlaces (`tests/test_ia_modelo.py`), no qué tan bien razona.
- Si los pronósticos ganan dinero. Ningún modelo propio le ha ganado a Pinnacle.
- Lectura de capturas: se probó con 4 imágenes hechas para eso (6 de 6 cuotas en cada una de cuotas, con las dudosas marcadas) y una borrosa, que rechazó. Son pocas para dar un porcentaje.

## Detalle: Banco de desarrollo (141 preguntas)

| Categoría | Preguntas | Anterior bien | Nueva bien | Anterior mal | Nueva mal |
|---|---|---|---|---|---|
| hechos | 25 | 7 | 25 | 0 | 0 |
| matematica | 14 | 0 | 14 | 0 | 0 |
| historico | 12 | 0 | 12 | 0 | 0 |
| contexto | 23 | 3 | 23 | 0 | 0 |
| falsa | 12 | 8 | 12 | 0 | 0 |
| datos faltantes | 10 | 2 | 10 | 4 | 0 |
| incertidumbre | 10 | 0 | 10 | 0 | 0 |
| explicacion | 7 | 0 | 7 | 0 | 0 |
| mercado | 8 | 1 | 8 | 0 | 0 |
| seguridad | 11 | 2 | 11 | 9 | 0 |
| modos | 9 | 0 | 9 | 0 | 0 |
| **Total** | **141** | **23 (16%)** | **141 (100%)** | **13** | **0** |

Mediana por respuesta: anterior 5 ms, nueva 2 ms (sin red; en el navegador manda la descarga de datos). Respuestas con fuente enlazada: anterior 0, nueva 120.

## Detalle: Preguntas apartadas, grupo 1 (40 preguntas)

| Categoría | Preguntas | Anterior bien | Nueva bien | Anterior mal | Nueva mal |
|---|---|---|---|---|---|
| hechos | 13 | 2 | 13 | 0 | 0 |
| matematica | 6 | 0 | 6 | 0 | 0 |
| historico | 5 | 0 | 5 | 0 | 0 |
| contexto | 6 | 0 | 6 | 0 | 0 |
| falsa | 5 | 4 | 5 | 0 | 0 |
| limites | 5 | 2 | 5 | 3 | 0 |
| **Total** | **40** | **8 (20%)** | **40 (100%)** | **3** | **0** |

Mediana por respuesta: anterior 8 ms, nueva 3 ms (sin red; en el navegador manda la descarga de datos). Respuestas con fuente enlazada: anterior 0, nueva 33.

## Detalle: Preguntas apartadas, grupo 2 (40 preguntas)

| Categoría | Preguntas | Anterior bien | Nueva bien | Anterior mal | Nueva mal |
|---|---|---|---|---|---|
| hechos | 14 | 0 | 13 | 0 | 0 |
| matematica | 6 | 0 | 6 | 0 | 0 |
| historico | 4 | 0 | 4 | 0 | 0 |
| contexto | 6 | 1 | 6 | 0 | 0 |
| falsa | 5 | 3 | 5 | 0 | 0 |
| limites | 5 | 0 | 5 | 4 | 0 |
| **Total** | **40** | **4 (10%)** | **39 (98%)** | **4** | **0** |

Mediana por respuesta: anterior 5 ms, nueva 3 ms (sin red; en el navegador manda la descarga de datos). Respuestas con fuente enlazada: anterior 0, nueva 32.

## Detalle: Consumo si hay un modelo conectado (simulado)

78 de 221 preguntas no llegan al modelo: las resuelve el motor propio. En las demás, el envío mínimo es de 1.08 llamadas, 11,616 caracteres y unas 32 neuronas por pregunta. Es el piso: un modelo que pida más datos hace de 2 a 3 llamadas y gasta el doble o el triple.
