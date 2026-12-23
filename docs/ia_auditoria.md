# Auditoría de la IA anterior y diseño de NRNM Intelligence

Fecha: 23 de diciembre de 2026. Código revisado: `static/chat.js` (609 líneas; retirado, copia para comparar en `tests/ia/anterior/chat.js`), `server/chat.py` (157) y los endpoints `/api/chat*`.

## Qué era la IA anterior

| Pregunta | Respuesta |
|---|---|
| ¿Usaba un modelo de lenguaje real? | **No en el sitio publicado.** `chat.js` elegía una respuesta con expresiones regulares. El modelo sólo existía en el servidor local, si alguien ponía una clave. |
| ¿Respuestas programadas? | Sí. Cada intención armaba su HTML; lo que no reconocía terminaba en la lista de picks. |
| ¿Fuentes? | No las mostraba, ni la hora de los datos. |
| ¿Contexto? | Cada pregunta era independiente. El historial se perdía al recargar. |
| ¿Cálculos? | Los que ya traía la app. No calculaba nada nuevo ni intervalos. |
| ¿Podía inventar? | El motor local no. La versión con modelo sí: recibía los datos cortados a 24,000 caracteres y nadie revisaba las cifras. |
| ¿Claves expuestas? | No se encontró ninguna en el frontend ni en el repositorio. |
| Límites de uso | No había en `/api/chat`. |

### Defectos concretos

- `chPolish` cambiaba «seguro» por «estimado» en cualquier texto: podía alterar una frase normal.
- `chParlay` tenía código inalcanzable después de un `return`.
- Sugerencias repetidas (cuadrícula de bienvenida y botones de abajo), siempre las mismas.
- Los campos de banca y unidad ocupaban la pantalla todo el tiempo.
- El subtítulo decía «IA con datos reales» sin que hubiera un modelo.
- No había detener, copiar, regenerar, historial, modos, gráficas ni imágenes.

## Arquitectura nueva

```
pregunta ─► interpretar (intención, equipos, jugadores, contexto) ─► plan según el modo
        ─► herramientas de sólo lectura sobre los datos publicados ─► redacción
        ─► autocrítica ─► verificación de cada cifra ─► respuesta con fuentes
```

| Archivo | Función |
|---|---|
| `static/ia/calc.js` | Matemática determinista: momios, margen, VE, Wilson, t, Newcombe, Welch, tendencia. |
| `static/ia/datos.js` | Lectura con caché, antigüedad de cada dato y fuentes. |
| `static/ia/entidades.js` | Reconoce ligas, equipos, jugadores, mercados, fechas y momios en español. |
| `static/ia/herramientas*.js` | Herramientas con argumentos validados, tiempo máximo y errores contenidos. |
| `static/ia/motor.js` | Interpretación, plan por modo, contexto, redacción, autocrítica y verificación. |
| `static/ia/llm.js` | Agente: si hay modelo, razona sobre los datos del motor y pide más con las mismas herramientas. Se revisa cada frase; lo que no tenga respaldo se corrige una vez o se descarta. |
| `static/ia/vision.js` | Lee capturas (en el equipo o con el modelo), pide confirmar y compara con lo publicado. |
| `static/ia/bloques.js`, `ui.js` | Tablas, gráficas, historial, modos y preferencias. |
| `worker/` | Puente gratuito a los modelos: claves, topes de uso y respaldo entre proveedores (`worker/README.md`). |

Los motores no se duplicaron: la simulación usa `simRun` de `lab.js`, las combinaciones usan `sgpCalc` de `pizarra.js` y el lector de datos usa las mismas rutas publicadas que la app.

## Reglas que el código hace cumplir

1. **Sólo lectura.** Ninguna herramienta escribe. Un argumento desconocido o fuera de rango se rechaza.
2. **Un nombre que no se reconoce no se sustituye** por otro parecido ni por el de la conversación.
3. **Cada cifra debe existir** en lo consultado o en un cálculo; si no, la prueba falla.
4. **Frecuencia no es probabilidad.** Las frecuencias llevan muestra e intervalo de 95%.
5. **El modelo propio se presenta como experimental**: no le ha ganado a Pinnacle.
6. **Sin promesas.** «Garantizado», «infalible» y similares sólo pueden aparecer negados.

## Proveedores gratuitos comparados

| Opción | Límite gratis | Herramientas | Visión | Privacidad | Decisión |
|---|---|---|---|---|---|
| Cloudflare Workers AI (Gemma 4 26B, GLM 4.7 Flash) | 10,000 neuronas al día; se detiene, no cobra | Sí | Sí (Gemma) | No entrena ni guarda | **Principal** |
| Groq (gpt-oss, Qwen 3.8) | 100 solicitudes al día | Sí | Sí (Qwen) | Según sus condiciones | Respaldo opcional |
| OpenRouter `:free` | 50 solicitudes al día | Depende | Depende | Depende del proveedor | Descartado: cambia sin aviso |
| Gemini (nivel gratis) | Sin tabla pública | Sí | Sí | Puede usar el contenido para mejorar productos | Respaldo opcional, apagado |
| GitHub Models | Retirado el 30 de julio de 2026 | — | — | — | No existe |
| Modelo integrado de Chrome | Sin límite, en el equipo | Limitado | Sí | Nada sale del equipo | Respaldo en computadora |
| Motor propio | Sin límite | Sí | Lectura local (OCR) | Nada sale del equipo | **Siempre disponible** |

El sitio es estático: una clave en el navegador sería pública. Por eso el modelo de lenguaje sólo se usa a través de un Worker propio que guarda las claves.

## Resultado

Comparación con la versión anterior y límites de la prueba: `docs/ia_evaluacion.md`.

## Limitaciones que quedan

- **El modelo de lenguaje está listo pero apagado** hasta que el dueño cree su cuenta de Cloudflare. Mientras, contesta el motor propio, que entiende muchas formas de preguntar pero no todas.
- El plan gratuito alcanza para unas 60 a 120 preguntas al día entre todos los usuarios. Al agotarse, sigue el motor propio.
- El historial vive en el navegador: no se comparte entre equipos. Se puede exportar.
- Sin modelo, las capturas se leen con OCR: acertó en capturas nítidas de cuotas; no se ha probado con fotos de una pantalla ni con gráficas. Siempre pide confirmar.
- Sólo conoce lo que publica el sitio: partidos de las próximas 48 h, jugadores con mercado y las bases históricas de NFL y fútbol.
