# NRNM Intelligence: punto de avance (23 dic 2026)

Hecho
- Motor propio, 32 herramientas de sólo lectura, 6 modos y banco de 141 preguntas (#100).
- Interfaz nueva e historial (#101).
- Puente a modelos (`worker/`), agente con verificación (`static/ia/llm.js`) y lectura de capturas (`static/ia/vision.js`): rama `nrnm-intelligence-llm`.

Falta
1. Activar el puente: sólo lo puede hacer el usuario, con su cuenta de Cloudflare (pasos en `worker/README.md`). Mientras tanto `static/ia/config.json` está vacío y contesta el motor propio.
2. Comparación reproducible contra la versión anterior (`tests/ia/anterior/chat.js`) y documentación final.
