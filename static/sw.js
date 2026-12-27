/* Service worker local (LAN). En GitHub Pages NO se registra (NRNM_STATIC). Network-first HTML y JSON de datos. */
const V = 'shell-v162';
const SHELL = ['/', '/static/style.css?v=95', '/static/ds.css?v=14', '/static/ia/ia.css?v=2', '/static/nrnm-core.js?v=3', '/static/extras.js?v=25', '/static/lab.js?v=5', '/static/detalle.js?v=29', '/static/props.js?v=7', '/static/alineacion.js?v=2', '/static/lineas.js?v=3', '/static/app.js?v=70', '/static/board.js?v=13', '/static/recdia.js?v=12', '/static/metricas.js?v=5', '/static/escaner.js?v=7', '/static/ticket.js?v=11', '/static/casinos.js?v=3', '/static/v4.js?v=9', '/static/pizarra.js?v=69', '/static/nba.js?v=2', '/static/version.js?v=2', '/static/iconos.js?v=2', '/static/ui.js?v=12', '/static/ia/ui.js?v=8', '/static/ia/calc.js?v=8', '/static/ia/datos.js?v=8', '/static/ia/entidades.js?v=8', '/static/ia/herramientas.js?v=8', '/static/ia/herramientas_datos.js?v=8', '/static/ia/motor.js?v=8', '/static/ia/bloques.js?v=8', '/static/ia/llm.js?v=8', '/static/ia/vision.js?v=8', '/static/brand/icons/icon-192.png', '/manifest.webmanifest'];
self.addEventListener('install', e => {
  e.waitUntil(caches.open(V).then(c => Promise.all(SHELL.map(u => c.add(u).catch(()=>null)))).then(() => self.skipWaiting()));
});
self.addEventListener('activate', e => {
  e.waitUntil(caches.keys().then(ks => Promise.all(ks.filter(k => k !== V && k !== 'api-v1' && k !== 'data-v1').map(k => caches.delete(k)))).then(() => self.clients.claim()));
});
self.addEventListener('fetch', e => {
  const r = e.request, u = new URL(r.url);
  if (r.method !== 'GET' || u.origin !== location.origin) return;
  const isDataJson = /\/data\/.*\.json$/.test(u.pathname);
  if (u.pathname.startsWith('/api/') || isDataJson) {
    if (u.pathname === '/api/live' || u.pathname === '/api/health') return;
    const bag = isDataJson ? 'data-v1' : 'api-v1';
    e.respondWith(fetch(r, {cache: 'no-store'}).then(res => { if (res.ok) { const c = res.clone(); caches.open(bag).then(ch => ch.put(r, c)); } return res; })
      .catch(() => caches.match(r).then(m => m || new Response(JSON.stringify({detail: 'Sin conexión y sin datos guardados'}), {status: 503, headers: {'Content-Type': 'application/json'}}))));
    return;
  }
  // HTML / navegación: red primero (nunca servir un index viejo que dispare bucles de recarga)
  if (r.mode === 'navigate' || u.pathname === '/' || /\.html$/.test(u.pathname)) {
    e.respondWith(fetch(r).then(res => { if (res.ok) { const c = res.clone(); caches.open(V).then(ch => ch.put(r, c)); } return res; })
      .catch(() => caches.match(r).then(m => m || caches.match('/'))));
    return;
  }
  e.respondWith(caches.match(r).then(m => {
    const net = fetch(r).then(res => { if (res.ok) { const c = res.clone(); caches.open(V).then(ch => ch.put(r, c)); } return res; }).catch(() => m);
    return m || net;
  }));
});
