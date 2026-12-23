/* NRNM · iconos (dic-2026): una sola familia de línea fina, 24×24, trazo 1.5, un solo color (currentColor).
   - NRNMIcons.ic(nombre, clase) → <svg>: lo usan la barra, Inicio y Más.
   - Los textos de la app y del servidor siguen escritos con emoji (sirven igual en avisos y en el chat); aquí se cambian por el icono
     en un solo lugar, al pintarse. Sólo cambia el dibujo: el dato y el texto no se tocan.
   - Sólo ✅ ❌ y las tarjetas/puntos de estado llevan color, porque el color es la información (ganado / perdido / tarjeta). */
(function(){
'use strict';
const dot=(x,y,r)=>`<circle cx="${x}" cy="${y}" r="${r||1}" fill="currentColor" stroke="none"/>`;
const C='<circle cx="12" cy="12" r="8"/>';
const CLOUD='<path d="M7.2 16.5a3.7 3.7 0 0 1-.3-7.4 5.2 5.2 0 0 1 10-.6 4 4 0 0 1-.4 8z"/>';
const CLOUD_UP='<path d="M7.2 13.8a3.6 3.6 0 0 1-.3-7.2 5.2 5.2 0 0 1 10-.4 3.8 3.8 0 0 1-.4 7.6z"/>';
const P={
  // navegación
  home:'<path d="M4.5 10.6 12 4.5l7.5 6.1v7.9a1 1 0 0 1-1 1h-13a1 1 0 0 1-1-1z"/>',
  games:'<rect x="4" y="5.2" width="16" height="14.8" rx="3"/><path d="M4 10.2h16M8.5 3.5v3.2M15.5 3.5v3.2"/>',
  scan:'<path d="M4 8V6.5A2.5 2.5 0 0 1 6.5 4H8M16 4h1.5A2.5 2.5 0 0 1 20 6.5V8M20 16v1.5a2.5 2.5 0 0 1-2.5 2.5H16M8 20H6.5A2.5 2.5 0 0 1 4 17.5V16M7.5 12h9"/>',
  picks:C+dot(12,12,2.4),
  // NRNM Intelligence
  plus:'<path d="M12 5.5v13M5.5 12h13"/>',
  close:'<path d="m7 7 10 10M17 7 7 17"/>',
  send:'<path d="M12 19V5.5M6.5 11 12 5.5l5.5 5.5"/>',
  stop:'<rect x="7.5" y="7.5" width="9" height="9" rx="2" fill="currentColor" stroke="none"/>',
  copy:'<rect x="8.5" y="8.5" width="11" height="11" rx="2.5"/><path d="M15.5 8.5V7A2.5 2.5 0 0 0 13 4.5H7A2.5 2.5 0 0 0 4.5 7v6A2.5 2.5 0 0 0 7 15.5h1.5"/>',
  trash:'<path d="M5 7h14M9.5 7V5.5a1 1 0 0 1 1-1h3a1 1 0 0 1 1 1V7M7 7l.7 11a1.5 1.5 0 0 0 1.5 1.5h5.6a1.5 1.5 0 0 0 1.5-1.5L17 7"/>',
  edit:'<path d="M5 19l.9-3.6L15.8 5.5a1.7 1.7 0 0 1 2.4 0l.3.3a1.7 1.7 0 0 1 0 2.4L8.6 18.1z"/>',
  save:'<path d="M12 4.5v10M8 11l4 4 4-4M5 19.5h14"/>',
  expand:'<path d="M14 5h5v5M19 5l-6 6M10 19H5v-5M5 19l6-6"/>',
  shrink:'<path d="M19 10h-5V5M14 10l5.5-5.5M5 14h5v5M10 14l-5.5 5.5"/>',
  side:'<rect x="4" y="5" width="16" height="14" rx="3"/><path d="M9.5 5v14"/>',
  image:'<rect x="4" y="5" width="16" height="14" rx="3"/><circle cx="9" cy="10" r="1.5"/><path d="m5 17 4.5-4 3 2.5L16 12l4 4"/>',
  gear:'<path d="M5 8h8M17 8h2M5 16h2M11 16h8"/><circle cx="15" cy="8" r="2"/><circle cx="9" cy="16" r="2"/>',
  more:dot(6,12,1.35)+dot(12,12,1.35)+dot(18,12,1.35),
  // herramientas
  chart:'<path d="M4.5 4.5v15h15"/><path d="m8 14.5 3.2-3.7 2.8 2.2 4.5-5.5"/>',
  bars:'<path d="M6 19.5v-5M12 19.5v-10M18 19.5v-15"/>',
  arrows:'<path d="M8 19V5M8 5 5 8M8 5l3 3M16 5v14M16 19l-3-3M16 19l3-3"/>',
  arrowsh:'<path d="M4.5 12h15M7.5 9l-3 3 3 3M16.5 9l3 3-3 3"/>',
  trophy:'<path d="M8 4.5h8v4.8a4 4 0 0 1-8 0zM12 13.3v3.2M8.5 19.5h7M8 6.2H5a3 3 0 0 0 3.3 3.8M16 6.2h3a3 3 0 0 1-3.3 3.8"/>',
  bell:'<path d="M6.5 16v-5a5.5 5.5 0 0 1 11 0v5l1.3 1.8H5.2zM10.3 20.3a1.9 1.9 0 0 0 3.4 0"/>',
  bolt:'<path d="M13 4 6 13.5h5.3L11 20l7-9.5h-5.3z"/>',
  person:'<circle cx="12" cy="8.7" r="3.5"/><path d="M5.5 19.5c.9-3.3 3.3-5 6.5-5s5.6 1.7 6.5 5"/>',
  flask:'<path d="M9.5 4h5M10.5 4v5.2l-5 8.6A1.5 1.5 0 0 0 6.8 20h10.4a1.5 1.5 0 0 0 1.3-2.2l-5-8.6V4"/>',
  tag:'<path d="M4.5 12V5.5a1 1 0 0 1 1-1H12l7.3 7.3a1.2 1.2 0 0 1 0 1.7l-5.8 5.8a1.2 1.2 0 0 1-1.7 0z"/>'+dot(8.5,8.5,1.1),
  shield:'<path d="M12 4 5.5 6.5v5c0 4 2.7 7.2 6.5 8.5 3.8-1.3 6.5-4.5 6.5-8.5v-5z"/>',
  layers:'<path d="m12 5 7.5 4L12 13 4.5 9zM4.5 14l7.5 4 7.5-4"/>',
  db:'<ellipse cx="12" cy="6.5" rx="6.5" ry="2.5"/><path d="M5.5 6.5v11c0 1.4 2.9 2.5 6.5 2.5s6.5-1.1 6.5-2.5v-11"/>',
  warn:'<path d="M12 5 4 19h16zM12 10.5v3.7"/>'+dot(12,16.6,.8),
  cal:'<rect x="4" y="5.2" width="16" height="14.8" rx="3"/><path d="M4 10.2h16M8.5 3.5v3.2M15.5 3.5v3.2"/>',
  list:'<path d="M9 7h11M9 12h11M9 17h11"/>'+dot(5,7,.9)+dot(5,12,.9)+dot(5,17,.9),
  book:'<path d="M5 6a2 2 0 0 1 2-2h12v13H7a2 2 0 0 0-2 2zM5 19a1.5 1.5 0 0 0 1.5 1.5H19V17"/>',
  doc:'<path d="M7 4h6.5L18 8.5V20H7zM13.5 4v4.5H18M10 13h5M10 16.5h5"/>',
  sparkle:'<path d="M12 4.5c.6 4.6 2.9 6.9 7.5 7.5-4.6.6-6.9 2.9-7.5 7.5-.6-4.6-2.9-6.9-7.5-7.5 4.6-.6 6.9-2.9 7.5-7.5z"/>',
  moon:'<path d="M19 14.5A7.7 7.7 0 0 1 9.5 5a7.7 7.7 0 1 0 9.5 9.5z"/>',
  clock:C+'<path d="M12 7.8V12l2.8 1.8"/>',
  live:dot(12,12,2)+'<path d="M8 8a5.6 5.6 0 0 0 0 8M16 8a5.6 5.6 0 0 1 0 8M5.3 5.3a9.5 9.5 0 0 0 0 13.4M18.7 5.3a9.5 9.5 0 0 1 0 13.4"/>',
  search:'<circle cx="11" cy="11" r="6"/><path d="m15.5 15.5 4.5 4.5"/>',
  target:C+'<circle cx="12" cy="12" r="3.5"/>',
  chip:'<rect x="7" y="7" width="10" height="10" rx="2"/><path d="M10 4v3M14 4v3M10 17v3M14 17v3M4 10h3M4 14h3M17 10h3M17 14h3"/>',
  trend:'<path d="m4 16 5-5 3.5 3.5L20 7M15.5 7H20v4.5"/>',
  up:'<path d="M12 19V5M6.5 10.5 12 5l5.5 5.5"/>',down:'<path d="M12 5v14M6.5 13.5 12 19l5.5-5.5"/>',
  chev:'<path d="m1.5 1.5 5 5.5-5 5.5"/>',
  refresh:'<path d="M19 12a7 7 0 1 1-2-4.9M19 4.5v3.5h-3.5"/>',
  lock:'<rect x="6" y="10.5" width="12" height="9.5" rx="2.5"/><path d="M8.5 10.5V8a3.5 3.5 0 0 1 7 0v2.5"/>',
  key:'<circle cx="8.5" cy="12" r="3.5"/><path d="M12 12h8M17 12v3"/>',
  check:'<path d="m5.5 12.5 4.2 4.2L18.5 7.5"/>',cross:'<path d="m7 7 10 10M17 7 7 17"/>',minus:'<path d="M6.5 12h11"/>',
  ban:C+'<path d="m6.5 6.5 11 11"/>',info:C+'<path d="M12 11.5v4.5"/>'+dot(12,8.3,.9),help:C+'<path d="M9.8 9.7a2.3 2.3 0 1 1 3.3 2.2c-.8.4-1.1.9-1.1 1.6"/>'+dot(12,16,.9),
  star:'<path d="m12 4.5 2.3 4.8 5.2.7-3.8 3.6.9 5.2-4.6-2.5-4.6 2.5.9-5.2L4.5 10l5.2-.7z"/>',
  circle:C, dot:dot(12,12,4),
  coin:C+'<path d="M14.3 9.5c-.4-.8-1.2-1.2-2.3-1.2-1.3 0-2.2.7-2.2 1.7 0 2.5 4.7 1.3 4.7 3.9 0 1.1-1 1.8-2.5 1.8-1.2 0-2.1-.5-2.6-1.4M12 6.8v10.4"/>',
  ticket:'<path d="M4 7.5h16v2.7a1.8 1.8 0 0 0 0 3.6v2.7H4v-2.7a1.8 1.8 0 0 0 0-3.6zM14 7.5v1.5M14 11.2v1.6M14 15v1.5"/>',
  steps:'<path d="M4 19h4v-4.5h4V10h4V5.5h4"/>',
  ruler:'<path d="M4 16.5 16.5 4 20 7.5 7.5 20zM8 12.5l1.8 1.8M11.5 9l1.8 1.8"/>',
  dice:'<rect x="4.5" y="4.5" width="15" height="15" rx="3.5"/>'+dot(9,9,1.1)+dot(15,15,1.1)+dot(12,12,1.1),
  flame:'<path d="M12.3 4c.4 3.3 4.7 5 4.7 9.6a5 5 0 0 1-10 0c0-2 .9-3.3 2-4.3.2 1.3.7 2 1.5 2.4-.3-3 .5-5.7 1.8-7.7z"/>',
  flag:'<path d="M6.5 20V4.5h10.5l-2 3.5 2 3.5H6.5"/>',
  scale:'<path d="M12 4.5V19M8 19.5h8M5.5 7.5h13M5.5 7.5 3.3 13h4.4zM18.5 7.5 16.3 13h4.4z"/>',
  medic:'<path d="M10 5h4v5h5v4h-5v5h-4v-5H5v-4h5z"/>',
  place:'<path d="M12 20s6-5.2 6-10a6 6 0 0 0-12 0c0 4.8 6 10 6 10z"/><circle cx="12" cy="10" r="2.1"/>',
  pin:'<path d="M9 4.5h6l-.7 5.5 2.7 3H7l2.7-3zM12 13v6.5"/>',
  compass:C+'<path d="m15 9-1.7 4.3L9 15l1.7-4.3z"/>',
  globe:C+'<path d="M4 12h16M12 4c-4.3 4.3-4.3 11.7 0 16M12 4c4.3 4.3 4.3 11.7 0 16"/>',
  leaf:'<path d="M5.5 18.5C5 10 10 5.5 19 5.5c0 9-4.5 13.5-13.5 13zM5.5 18.5 13 11"/>',
  tool:'<path d="M14.5 5.3a4.2 4.2 0 0 0-4.9 5.6L4.5 16l3.5 3.5 5.1-5.1a4.2 4.2 0 0 0 5.6-4.9L16 12l-2.5-.5L13 9z"/>',
  scissors:'<circle cx="7" cy="7.5" r="2.3"/><circle cx="7" cy="16.5" r="2.3"/><path d="M9 8.8 19 16M9 15.2 19 8"/>',
  card:'<rect x="8" y="5" width="8.5" height="14" rx="1.8" fill="currentColor" stroke="none"/>',
  // deportes
  soccer:C+'<path d="m12 8.8 3.1 2.2-1.2 3.6h-3.8L8.9 11zM12 4v4.8M19.6 9.5 15.1 11M16.7 18.5l-2.8-3.9M7.3 18.5l2.8-3.9M4.4 9.5 8.9 11"/>',
  basket:C+'<path d="M12 4v16M4 12h16M6.3 6.3c2.9 3.2 2.9 8.2 0 11.4M17.7 6.3c-2.9 3.2-2.9 8.2 0 11.4"/>',
  football:'<path d="M5 19c-1-8 4.5-14.5 14-14 .5 9.5-6 15-14 14zM9.5 14.5l5-5M10.5 11.5l2 2"/>',
  hockey:'<path d="M17 4.5 11.3 15.7a3 3 0 0 1-2.7 1.6H4.5"/><path d="M14 19.5h5.5"/>',
  baseball:C+'<path d="M7 5.8c2.1 3.7 2.1 8.7 0 12.4M17 5.8c-2.1 3.7-2.1 8.7 0 12.4"/>',
  tennis:C+'<path d="M4.2 10.3c5 .2 9.3 4.3 9.5 9.5M10.3 4.2c.2 5.2 4.5 9.3 9.5 9.5"/>',
  // clima
  thermo:'<path d="M10 13.3V6.5a2 2 0 0 1 4 0v6.8a3.7 3.7 0 1 1-4 0z"/>',
  wind:'<path d="M4 9.5h9.5A2.3 2.3 0 1 0 11.2 7M4 13.5h13a2.3 2.3 0 1 1-2.3 2.5"/>',
  sun:'<circle cx="12" cy="12" r="3.6"/><path d="M12 4v1.8M12 18.2V20M4 12h1.8M18.2 12H20M6.3 6.3l1.3 1.3M16.4 16.4l1.3 1.3M17.7 6.3l-1.3 1.3M7.6 16.4l-1.3 1.3"/>',
  cloud:CLOUD,
  rain:CLOUD_UP+'<path d="M8.5 17l-.8 2.5M12.4 17l-.8 2.5M16.3 17l-.8 2.5"/>',
  storm:CLOUD_UP+'<path d="m12.5 14-2.3 3.3h3L11 20.5"/>',
  snow:'<path d="M12 4v16M5 8l14 8M19 8 5 16"/>',
  drop:'<path d="M12 4.5c3 3.7 5 6.3 5 9.2a5 5 0 0 1-10 0c0-2.9 2-5.5 5-9.2z"/>',
  peak:'<path d="m3.5 18.5 6-10.5 3.5 6 2-3 5.5 7.5z"/>'
};
P.frame=P.scan; P.ball=P.soccer;
function ic(n, cls){ return `<svg class="${cls||''}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${P[n]||''}</svg>`; }

/* emoji → [icono, clase de estado, texto para lector de pantalla] */
const EMO={
  '✅':['check','ok','Sí'],'✔':['check','ok','Sí'],'❌':['cross','no','No'],'⛔':['ban'],'🚫':['ban'],'➖':['minus'],'⏳':['clock','','Pendiente'],'⏱':['clock'],'🕒':['clock'],'🕰':['clock'],
  '⚠':['warn','','Aviso'],'🔒':['lock'],'🔑':['key'],'ℹ':['info'],'❓':['help'],'⚪':['circle'],'🔹':['dot'],'🟢':['dot','ok'],'🟡':['dot','am'],'🔴':['dot','no'],'🕳':['circle'],
  '⚽':['soccer'],'🏀':['basket'],'🏈':['football'],'🏒':['hockey'],'⚾':['baseball'],'🎾':['tennis'],'🟨':['card','ye','Amarilla'],'🟥':['card','no','Roja'],'🚩':['flag'],'🥅':['shield'],'🧤':['shield'],
  '🎯':['target'],'📈':['trend'],'📊':['bars'],'🧮':['bars'],'🧪':['flask'],'🔬':['flask'],'🔥':['flame'],'💲':['coin'],'💰':['coin'],'🏦':['coin'],'🎟':['ticket'],'🏷':['tag'],
  '📒':['book'],'📘':['book'],'📚':['book'],'📖':['book'],'📋':['doc'],'📰':['doc'],'📅':['cal'],'🗓':['cal'],'📐':['ruler'],'📏':['ruler'],'★':['star'],'⭐':['star'],
  '🔍':['search'],'🔎':['search'],'🕵':['search'],'🩹':['medic'],'🎲':['dice'],'🔁':['refresh'],'🔄':['refresh'],'↻':['refresh'],'🪜':['steps'],'🔔':['bell'],'↔':['arrowsh'],'↩':['refresh'],
  '✨':['sparkle'],'👤':['person'],'👟':['person'],'🏟':['place'],'📡':['live'],'⚡':['bolt'],'🧠':['chip'],'🤖':['chip'],'⚖':['scale'],'✂':['scissors'],'🌐':['globe'],'🐢':['clock'],'🧭':['compass'],
  '🏆':['trophy'],'🏠':['home'],'🌱':['leaf'],'🤝':['arrowsh'],'⚔':['cross'],'🛠':['tool'],'📌':['pin'],'🧩':['layers'],
  '🌡':['thermo'],'💨':['wind'],'🌧':['rain'],'🌦':['rain'],'💧':['drop'],'⛈':['storm'],'🌨':['snow'],'❄':['snow'],'🥶':['snow'],'☀':['sun'],'🥵':['sun'],'🌤':['sun'],'⛅':['cloud'],'☁':['cloud'],'🌫':['cloud'],'⛰':['peak'],
  '👋':null,'🇲🇽':null,'🇪🇺':null          // adorno sin significado propio: el texto de al lado ya lo dice
};
const RE=/[\u{1F1E6}-\u{1F1FF}]{2}|(?:\p{Extended_Pictographic}|↻|★)(?:[\uFE0E\uFE0F]|\p{Emoji_Modifier}|\u200D\p{Extended_Pictographic})*/gu;
const base=s=>s.replace(/[\uFE0E\uFE0F]|\p{Emoji_Modifier}|\u200D.*$/gu,'');
const SKIP='script,style,textarea,svg,title,pre,code,[contenteditable],#splash';
const has=s=>{ RE.lastIndex=0; return RE.test(s); };
/* el espacio junto al icono se vuelve fijo: en un chip (flex) el espacio normal desaparece y el icono queda pegado */
const txt=(s,izq,der)=>{ if(izq) s=s.replace(/^ /,'\u00A0'); if(der&&s.trim()) s=s.replace(/ $/,'\u00A0'); return s; };
function swap(node){
  const p=node.parentElement, s=node.data;
  if(!p||!has(s)||p.closest(SKIP)) return;
  if(p.tagName==='OPTION'){ const t=s.replace(RE,m=>base(m) in EMO?'':m).trim(); if(t!==s) node.data=t; return; }   // dentro de un menú nativo no cabe un svg
  const f=document.createDocumentFragment(); let at=0, ic0=false; RE.lastIndex=0;
  for(const m of s.matchAll(RE)){
    const k=base(m[0]); if(!(k in EMO)) continue;
    const e=p.closest('h1')?null:EMO[k]; f.append(txt(s.slice(at,m.index),ic0,!!e)); at=m.index+m[0].length; ic0=!!e;
    if(!e) continue;
    const b=document.createElement('span'); b.innerHTML=ic(e[0],'ei'+(e[1]?' ei-'+e[1]:'')); const v=b.firstChild;
    if(e[2]){ v.removeAttribute('aria-hidden'); v.setAttribute('role','img'); v.setAttribute('aria-label',e[2]); }
    f.append(v);
  }
  if(!at) return;
  f.append(txt(s.slice(at),ic0,false)); node.replaceWith(f);
}
function iconize(root){
  if(root.nodeType===3) return swap(root);
  if(root.nodeType!==1||!has(root.textContent||'')) return;
  const w=document.createTreeWalker(root,NodeFilter.SHOW_TEXT), L=[]; while(w.nextNode()) L.push(w.currentNode);
  L.forEach(swap);
}
window.NRNMIcons={P, ic, EMO, iconize};
/* se ejecuta antes de que el navegador pinte: no hay parpadeo de emoji */
function start(){
  iconize(document.body);
  new MutationObserver(ms=>{ for(const m of ms){ if(m.type==='characterData') swap(m.target); else m.addedNodes.forEach(iconize); } })
    .observe(document.body,{childList:true,subtree:true,characterData:true});
}
if(document.body) start(); else document.addEventListener('DOMContentLoaded',start);
})();
