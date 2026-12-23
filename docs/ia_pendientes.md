# NRNM Intelligence: punto de avance (23 dic 2026)

Hecho
- Motor propio, 32 herramientas de sólo lectura, 6 modos y banco de 141 preguntas (#100, en `main`).
- Interfaz nueva (`static/ia/ui.js`, `bloques.js`, `ia.css`): rama `nrnm-intelligence-ui`, sin PR todavía.

Falta
1. PR de la interfaz: retirar `static/chat.js` y sus pruebas (`test_chat_js.py`, partes de `test_spec_redesign.py` y `test_v3_lab.py`); guardar una copia en `tests/ia/anterior/` para comparar versiones; añadir pruebas de `bloques.js`; revisar claro en computadora y oscuro en teléfono; CI, merge y revisar el sitio publicado.
2. Modelo de lenguaje: Worker de Cloudflare (`worker/`), `static/ia/llm.js` y `static/ia/config.json`. Sin llaves en el repo: las pone el usuario como secretos del Worker.
3. Capturas de pantalla: `static/ia/vision.js` (la interfaz ya tiene el botón, oculto mientras no exista `IA.vision`).
4. Comparación reproducible contra la versión anterior y documentación final.
