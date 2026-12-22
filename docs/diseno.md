# Sistema de diseño NRNM (dic-2026) — estilo Apple / Liquid Glass

- **Archivos:** `static/ds.css` (tokens y componentes, se carga después de `style.css`) y `static/ui.js` (tema, iconos, Inicio y Más).
- **Temas:** automático / claro / oscuro. La preferencia se guarda en `localStorage["nrnm_theme"]`. Un script en `<head>` la aplica antes de pintar, así no hay parpadeo. El selector está en **Más → Apariencia**.
- **Tokens:** `--bg`, `--card`, `--card-2`, `--label`, `--label-2`, `--label-3`, `--sep`, `--fill`, `--glass`, `--accent`, más radios (`--rad-*`), espacios (`--sp-*`), tipografía (`--fs-*`) y movimiento (`--ease`, `--dur-*`).
- **Colores funcionales:** `--green` es positivo, `--red` es negativo, `--blue` es información/acción y `--orange` es advertencia. No hay colores decorativos.
- **Variables antiguas:** `--tx`, `--mut`, `--pz-*`, `--v4*`, `--grn`, `--acc` y demás se traducen a los tokens en `ds.css` (sección 2). Las pantallas viejas cambian sin tocar su código.
- **Colores fijos:** `scripts/ds_migrar.py` cambió los colores escritos a mano en `style.css` y en los estilos en línea del JS por tokens. Lo hace según la propiedad (texto, fondo o borde). Es idempotente.
- **Tipografía:** fuente del sistema (`-apple-system`, SF Pro). Ya no se descargan Inter, Geist, Space Grotesk ni Instrument Serif. Los números son tabulares.
- **Vidrio:** se usa sólo en el encabezado, la barra inferior flotante, la barra de temas fija, la barra del ticket y el botón del asistente. Las tarjetas son sólidas, por rendimiento. Si el navegador no soporta `backdrop-filter`, o el usuario pidió menos transparencia, se usa un fondo sólido.
- **Navegación:** Inicio · Partidos · Escáner · Picks · Más. Todas las demás secciones siguen disponibles desde Más; no se quitó ninguna.
- **Inicio:** muestra sólo datos publicados por la app: récord oficial, unidades por semana, partidos, picks, mercados, modelos, CLV y frescura de los datos. Si falta un dato se muestra «—»; nunca se rellena.
- **Accesibilidad:** foco visible, `prefers-reduced-motion`, contraste AA en modo claro (los verdes y rojos se oscurecen) y áreas táctiles de 44 px.
