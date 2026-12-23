# Puente de NRNM Intelligence (Cloudflare Workers, gratis)

La app se publica como páginas estáticas, así que no puede guardar claves ni llamar a un modelo directamente.
Este Worker es el único punto que habla con los modelos. Sin él, la app funciona igual con su motor propio.

## Activarlo (una vez, unos 5 minutos)

1. Crea una cuenta gratuita en <https://dash.cloudflare.com/sign-up>. No pide tarjeta.
2. En **Workers & Pages → Create application → GitHub**, elige el repositorio `apuestas-app`.
3. Pon **Root directory** = `worker`. Deja el nombre `nrnm-ia` y **Deploy command** = `npx wrangler deploy`. Guarda.
   Luego, en *Settings → Builds → Build watch paths*, deja sólo `worker/*` para que no se vuelva a desplegar con cada cambio de la app.
4. Al terminar, copia la dirección pública (`https://nrnm-ia.<tu-cuenta>.workers.dev`).
5. Ponla en `static/ia/config.json` → `{"worker":"https://nrnm-ia.<tu-cuenta>.workers.dev"}`. Es una dirección pública, no una clave.

Desde ahí, cada cambio en `worker/` se despliega solo. No hace falta una computadora encendida.

**Opcional, más cupo:** crea una clave gratuita en <https://console.groq.com> y agrégala en Cloudflare:
*Worker → Settings → Variables and Secrets → Add → Secret*, con el nombre `GROQ_API_KEY`.
Nunca la pongas en el repositorio, en la página ni en un chat.

## Qué hace

| Ruta | Para qué |
|---|---|
| `GET /v1/estado` | Dice si hay modelo y cuánto cupo se usó hoy |
| `POST /v1/chat` | Conversación con herramientas; responde poco a poco (SSE) |
| `POST /v1/vision` | Lee una captura y devuelve JSON para que la persona lo revise |

- **Orden de modelos** (`ORDEN`): Gemma 4 26B → GLM 4.7 Flash → Groq si hay clave. Un reintento corto y pasa al siguiente.
- **Instrucciones y esquemas** viven aquí. La página sólo manda la conversación y los *nombres* de las herramientas; un mensaje `system` se rechaza.
- **No ejecuta herramientas.** Las consultas corren en el navegador, son de sólo lectura y usan los datos ya publicados.
- **No guarda preguntas** y los registros están apagados. Para el límite por persona guarda un resumen de la IP con una sal que cambia y se borra cada día.
- Los errores del proveedor no se reenvían: sólo un código corto.

## Límites

| Variable | Valor | Qué limita |
|---|---|---|
| `RAFAGA` | 15 por minuto | Consultas seguidas de una misma IP |
| `MAX_POR_PERSONA` | 80 al día | Llamadas al modelo por persona (una pregunta usa de 1 a 6) |
| `MAX_NEURONAS` | 9 000 al día | Se detiene antes de las 10 000 gratuitas de Workers AI |

Con esos topes caben unas 60 a 120 preguntas al día entre todos los usuarios (estimación: unas 32 neuronas como mínimo y de 60 a 100 cuando el modelo pide más datos; un tercio de las preguntas ni siquiera lo usa).
Al agotarse, la app avisa y contesta con el motor propio hasta las 00:00 UTC. En el plan gratuito, Cloudflare rechaza el exceso; no lo cobra.

El control de origen evita que otras páginas usen el puente desde un navegador, pero no detiene a quien falsifique la cabecera; para eso están los topes.

## Desarrollo

```
node tests/ia/esquemas.cjs     # regenera src/herramientas.js desde las herramientas de la app
pytest -q tests/test_ia_modelo.py
```
