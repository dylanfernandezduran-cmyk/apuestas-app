// NRNM Intelligence · puente a los modelos de lenguaje (Cloudflare Workers, plan gratuito).
// Las claves viven aquí como secretos. La página sólo manda la conversación y los nombres de las herramientas; las instrucciones y los
// esquemas los pone este archivo. No ejecuta herramientas, no escribe en ningún lado y no guarda preguntas.
import { DurableObject } from 'cloudflare:workers';
import { REGLAS, MODOS, VISION } from './prompt.js';
import HERRAMIENTAS from './herramientas.js';

export const LIM = { cuerpo: 60000, imagen: 1000000, mensajes: 26, texto: 9000, total: 42000, herramientas: 32, salida: { rapido: 380, otro: 850 }, espera: 14000 };
const CF = { gemma: { m: '@cf/google/gemma-4-26b-a4b-it', n: 'Gemma 4', ent: 9091, sal: 27273, vista: true }, glm: { m: '@cf/zai-org/glm-4.7-flash', n: 'GLM 4.7 Flash', ent: 5500, sal: 36400 } };   // neuronas por millón de tokens
const POR_NOMBRE = new Map(HERRAMIENTAS.map(h => [h.name, h]));
class Falla extends Error { constructor(codigo, estado, reintentar) { super(codigo); this.codigo = codigo; this.estado = estado || 400; this.reintentar = !!reintentar; } }

// ---- quién puede llamar
export function origenOk(o, env) { if (!o) return false; const L = String(env.ORIGENES || '').split(',').map(s => s.trim()).filter(Boolean); return L.includes(o) || (env.DESARROLLO === '1' && /^http:\/\/(127\.0\.0\.1|localhost)(:\d+)?$/.test(o)); }
const cab = (o, x) => Object.assign({ 'access-control-allow-origin': o, 'access-control-expose-headers': 'x-nrnm-modelo', vary: 'Origin', 'cache-control': 'no-store', 'x-content-type-options': 'nosniff' }, x);
const json = (d, estado, o) => new Response(JSON.stringify(d), { status: estado || 200, headers: cab(o || 'null', { 'content-type': 'application/json; charset=utf-8' }) });

// ---- validación: todo lo que llega se reconstruye campo por campo
export function limpiarMensajes(L) {
  if (!Array.isArray(L) || !L.length || L.length > LIM.mensajes) throw new Falla('mensajes');
  let total = 0; const txt = v => { if (typeof v !== 'string' || v.length > LIM.texto) throw new Falla('texto'); total += v.length; if (total > LIM.total) throw new Falla('demasiado_largo', 413); return v; }, id = v => { if (typeof v !== 'string' || !/^[\w.:-]{1,80}$/.test(v)) throw new Falla('id'); return v; };
  const out = L.map(m => {
    if (!m || typeof m !== 'object') throw new Falla('mensaje');
    if (m.role === 'user') return { role: 'user', content: txt(m.content) };
    if (m.role === 'tool') return { role: 'tool', tool_call_id: id(m.tool_call_id), content: txt(m.content) };
    if (m.role === 'assistant') { const r = { role: 'assistant', content: m.content == null ? '' : txt(m.content) }; if (m.tool_calls != null) { if (!Array.isArray(m.tool_calls) || !m.tool_calls.length || m.tool_calls.length > 6) throw new Falla('llamadas'); r.tool_calls = m.tool_calls.map(c => { const f = (c || {}).function || {}; if (!POR_NOMBRE.has(f.name)) throw new Falla('herramienta'); return { id: id(c.id), type: 'function', function: { name: f.name, arguments: txt(f.arguments) } }; }); } return r; }
    throw new Falla('rol');   // «system» no se acepta: las instrucciones sólo las pone el servidor
  });
  if (out[0].role !== 'user' && out[0].role !== 'assistant') throw new Falla('orden'); if (!['user', 'tool'].includes(out[out.length - 1].role)) throw new Falla('orden'); return out;
}
export function elegirHerramientas(L) { if (L == null) return []; if (!Array.isArray(L) || L.length > LIM.herramientas) throw new Falla('herramientas'); return [...new Set(L)].map(n => { const h = POR_NOMBRE.get(n); if (!h) throw new Falla('herramienta'); return { type: 'function', function: h }; }); }
async function cuerpo(req, max) { if (+(req.headers.get('content-length') || 0) > max) throw new Falla('demasiado_grande', 413); const t = await req.text(); if (t.length > max) throw new Falla('demasiado_grande', 413); let d; try { d = JSON.parse(t); } catch { throw new Falla('json'); } if (!d || typeof d !== 'object' || Array.isArray(d)) throw new Falla('json'); return d; }

// ---- cupo diario: total y por persona. La IP se resume con una sal que cambia cada día y no se guarda.
export class Cupo extends DurableObject {
  constructor(ctx, env) { super(ctx, env); this.sql = ctx.storage.sql; this.sql.exec('CREATE TABLE IF NOT EXISTS uso(dia TEXT, k TEXT, n INTEGER, c REAL, PRIMARY KEY(dia,k)); CREATE TABLE IF NOT EXISTS conf(k TEXT PRIMARY KEY, v TEXT)'); }
  dia() { return new Date().toISOString().slice(0, 10); }   // la asignación gratuita se reinicia a las 00:00 UTC
  sal(d) { const r = this.sql.exec('SELECT v FROM conf WHERE k=?', 'sal:' + d).toArray()[0]; if (r) return r.v; const v = crypto.randomUUID(); this.sql.exec('DELETE FROM conf'); this.sql.exec('DELETE FROM uso WHERE dia<>?', d); this.sql.exec('INSERT INTO conf VALUES(?,?)', 'sal:' + d, v); return v; }
  lee(d, k) { return this.sql.exec('SELECT n,c FROM uso WHERE dia=? AND k=?', d, k).toArray()[0] || { n: 0, c: 0 }; }
  suma(d, k, c) { this.sql.exec('INSERT INTO uso VALUES(?,?,1,?) ON CONFLICT(dia,k) DO UPDATE SET n=n+1,c=c+excluded.c', d, k, c); }
  async tomar(ip, max) { const d = this.dia(), s = this.sal(d), h = [...new Uint8Array(await crypto.subtle.digest('SHA-256', new TextEncoder().encode(s + ip)))].slice(0, 12).map(b => b.toString(16).padStart(2, '0')).join(''); if (this.lee(d, 'p:' + h).n >= max) return { ok: false }; this.suma(d, 'p:' + h, 0); return { ok: true, neuronas: this.lee(d, 'cf').c, agotado: this.lee(d, 'agotado').n > 0 }; }
  async gasto(c) { this.suma(this.dia(), 'cf', c); }
  async agotar() { this.suma(this.dia(), 'agotado', 0); }
  async estado() { const d = this.dia(); return { neuronas: Math.round(this.lee(d, 'cf').c), consultas: this.lee(d, 'cf').n, agotado: this.lee(d, 'agotado').n > 0 }; }
}
const cupo = env => env.CUPO.get(env.CUPO.idFromName('global'));

// ---- proveedores
const limite = (p, ms) => { let t; return Promise.race([p, new Promise((_, no) => { t = setTimeout(() => no(new Falla('lento', 504)), ms); })]).finally(() => clearTimeout(t)); };
export const costo = (P, car, sal) => (car / 3.6 * P.ent + sal * P.sal) / 1e6;
async function cloudflare(env, P, d) {
  const pet = { messages: d.messages, max_completion_tokens: d.max, temperature: d.temp, stream: d.stream }; if (d.tools.length) { pet.tools = d.tools; pet.tool_choice = 'auto'; }
  const va = x => env.AI.run(P.m, x);
  try { return await va(Object.assign({ chat_template_kwargs: { enable_thinking: false } }, pet)); }
  catch (e) { const m = String((e && e.message) || e); if (/\b4006\b|daily free allocation|neurons/i.test(m)) throw new Falla('agotado', 429); if (/\b(5004|5006|5023)\b|invalid|schema|chat_template/i.test(m)) return va(pet); throw new Falla('proveedor', 502, true); }
}
async function groq(env, d) {
  const pet = { model: env.GROQ_MODELO || 'openai/gpt-oss-120b', messages: d.messages, max_completion_tokens: d.max + 300, temperature: d.temp, stream: d.stream, reasoning_effort: 'low' }; if (d.tools.length) { pet.tools = d.tools; pet.tool_choice = 'auto'; }
  const r = await fetch('https://api.groq.com/openai/v1/chat/completions', { method: 'POST', headers: { authorization: 'Bearer ' + env.GROQ_API_KEY, 'content-type': 'application/json' }, body: JSON.stringify(pet) });
  if (!r.ok) throw new Falla(r.status === 429 ? 'agotado' : 'proveedor', 502, r.status >= 500); return d.stream ? r.body : r.json();
}
const NOMBRE = (k, env) => k === 'groq' ? String(env.GROQ_MODELO || 'gpt-oss-120b').split('/').pop() + ' (Groq)' : CF[k].n + ' (Cloudflare)';
const disponibles = (env, vista) => String(env.ORDEN || 'gemma,glm,groq').split(',').map(s => s.trim()).filter(k => k === 'groq' ? !!env.GROQ_API_KEY && !vista : !!CF[k] && !!env.AI && (!vista || CF[k].vista));
async function pedir(env, d, u, vista) {   // un proveedor tras otro; un reintento corto si el fallo es pasajero
  const car = d.messages.reduce((a, m) => a + (typeof m.content === 'string' ? m.content.length : 4000) + JSON.stringify(m.tool_calls || '').length, 0) + JSON.stringify(d.tools).length; let sinCupo = false, ult = null;
  for (const k of disponibles(env, vista)) { const P = CF[k], c = P ? costo(P, car, d.max * .6) : 0; if (P && (u.agotado || u.neuronas + c > +(env.MAX_NEURONAS || 9000))) { sinCupo = true; continue; }
    for (let i = 0; i < 2; i++) try { const r = await limite(P ? cloudflare(env, P, d) : groq(env, d), LIM.espera); if (!r) throw new Falla('vacio', 502, true); if (P) await cupo(env).gasto(c); return { r, k }; }
      catch (e) { ult = e; if (e.codigo === 'agotado' && P) { sinCupo = u.agotado = true; await cupo(env).agotar(); } if (!e.reintentar || i) break; await new Promise(s => setTimeout(s, 350)); } }
  throw sinCupo && (!ult || ult.codigo === 'agotado') ? new Falla('cupo', 429) : new Falla('sin_proveedor', 503);
}
export function textoDe(r) { if (typeof r === 'string') return r; const m = (((r || {}).choices || [])[0] || {}).message; return m ? String(m.content || '') : typeof (r || {}).response === 'string' ? r.response : (r || {}).response ? JSON.stringify(r.response) : ''; }

// ---- rutas
async function entrar(req, env) { const ip = req.headers.get('cf-connecting-ip') || 'local'; if (env.RAFAGA && !(await env.RAFAGA.limit({ key: ip })).success) throw new Falla('muy_rapido', 429); const u = await cupo(env).tomar(ip, +(env.MAX_POR_PERSONA || 80)); if (!u.ok) throw new Falla('cupo_persona', 429); return u; }
async function chat(req, env, o) {
  const b = await cuerpo(req, LIM.cuerpo), modo = Object.prototype.hasOwnProperty.call(MODOS, b.modo) ? b.modo : 'rapido', mensajes = limpiarMensajes(b.mensajes), tools = elegirHerramientas(b.herramientas), u = await entrar(req, env);
  const { r, k } = await pedir(env, { messages: [{ role: 'system', content: REGLAS + '\n\n' + MODOS[modo] }, ...mensajes], tools, max: modo === 'rapido' ? LIM.salida.rapido : LIM.salida.otro, temp: .3, stream: true }, u);
  return new Response(r instanceof ReadableStream ? r : 'data: ' + JSON.stringify(r) + '\n\ndata: [DONE]\n\n', { headers: cab(o, { 'content-type': 'text/event-stream; charset=utf-8', 'x-nrnm-modelo': NOMBRE(k, env) }) });
}
async function vision(req, env, o) {
  const b = await cuerpo(req, LIM.imagen); if (typeof b.imagen !== 'string' || !/^data:image\/(jpeg|png|webp);base64,[A-Za-z0-9+/=]{4}/.test(b.imagen)) throw new Falla('imagen'); if (!disponibles(env, true).length) throw new Falla('sin_vision', 503); const u = await entrar(req, env);
  const { r, k } = await pedir(env, { messages: [{ role: 'user', content: [{ type: 'text', text: VISION }, { type: 'image_url', image_url: { url: b.imagen } }] }], tools: [], max: 2200, temp: 0, stream: false }, u, true);
  return json({ texto: textoDe(r).slice(0, 20000), modelo: NOMBRE(k, env) }, 200, o);
}
export default {
  async fetch(req, env) {
    const o = req.headers.get('origin'), p = new URL(req.url).pathname; if (!origenOk(o, env)) return json({ error: 'origen' }, 403);
    if (req.method === 'OPTIONS') return new Response(null, { status: 204, headers: cab(o, { 'access-control-allow-methods': 'GET, POST', 'access-control-allow-headers': 'content-type', 'access-control-max-age': '86400' }) });
    try {
      if (req.method === 'GET' && p === '/v1/estado') { const e = await cupo(env).estado(), P = disponibles(env), cf = P.filter(k => k !== 'groq' && !e.agotado && e.neuronas < +(env.MAX_NEURONAS || 9000)), L = P.filter(k => k === 'groq' || cf.includes(k)); return json({ ok: L.length > 0, modelo: L.length ? NOMBRE(L[0], env) : null, vision: disponibles(env, true).some(k => cf.includes(k)), usado: Math.min(1, e.neuronas / +(env.MAX_NEURONAS || 9000)), herramientas: HERRAMIENTAS.length }, 200, o); }
      if (req.method === 'POST' && p === '/v1/chat') return await chat(req, env, o);
      if (req.method === 'POST' && p === '/v1/vision') return await vision(req, env, o);
      return json({ error: 'ruta' }, 404, o);
    } catch (e) { return json({ error: e instanceof Falla ? e.codigo : 'interno' }, e instanceof Falla ? e.estado : 500, o); }   // nunca se devuelve el mensaje del proveedor
  }
};
