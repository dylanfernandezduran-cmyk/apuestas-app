/* Aviso de versión nueva (antes vivía al final de chat.js; el código es el mismo). */
// Versión nueva: NUNCA autorecargar en bucle (iOS Safari cachea el HTML y location.reload() vuelve al viejo → pantalla en blanco).
// Como mucho 1 recarga con cache-bust por sesión; si sigue desfasado, un banner pide tocar para actualizar.
(function(){
  const KEY='nrnm_ver_reloaded', BAN='nrnm_ver_banner';
  const vers=t=>{const o=[]; const re=/<script src="([^"]+\?v=\d+)"/g; let m; while((m=re.exec(t))) o.push(m[1]); return o;};
  // hay versión nueva si el HTML nuevo pide un script que esta página no tiene. No al revés: static/ia/* se carga bajo pedido, no viene en el
  // HTML, y al comparar las dos listas completas la app se recargaba sola 8 s después de abrir el asistente (y borraba la pregunta).
  const falta=vs=>{ const m=new Set([...document.scripts].map(s=>s.getAttribute('src')||'')); return vs.some(x=>!m.has(x)); };
  const ocupado=()=>{ const n=document.getElementById('nia'), a=document.activeElement; return !!(n&&!n.hidden)||!!(a&&/^(INPUT|TEXTAREA|SELECT)$/.test(a.tagName)); };   // nunca se recarga mientras escribes o usas el asistente
  function banner(){ if(document.getElementById(BAN)) return;
    const b=document.createElement('button'); b.id=BAN; b.type='button';
    b.textContent='Hay una versión nueva — toca para actualizar';
    b.setAttribute('style','position:fixed;left:12px;right:12px;top:calc(8px + env(safe-area-inset-top,0px));z-index:80;padding:12px 16px;border:0;border-radius:14px;background:var(--accent);color:var(--label);font:600 15px/1.3 system-ui,sans-serif;box-shadow:0 8px 24px rgba(0,0,0,.45)');
    b.onclick=()=>{ try{sessionStorage.removeItem(KEY);}catch(e){} location.href=location.pathname+(location.search?location.search+'&':'?')+'_='+Date.now()+location.hash; };
    document.body.appendChild(b); }
  async function chk(){ try{
      const r=await fetch(location.pathname.replace(/\/index\.html$/,'/')||'./',{cache:'no-store',headers:{'Cache-Control':'no-cache'}});
      if(!r.ok) return;
      const vs=vers(await r.text()); if(!vs.length) return;
      if(!falta(vs)){ try{sessionStorage.removeItem(BAN);}catch(e){} const b=document.getElementById(BAN); if(b) b.remove(); return; }     // al día: el aviso no se queda pegado
      if(sessionStorage.getItem(BAN)==='1'||sessionStorage.getItem(KEY)==='1'||ocupado()){ try{sessionStorage.setItem(BAN,'1');}catch(e){} banner(); return; }
      try{sessionStorage.setItem(KEY,'1');}catch(e){}
      location.href=location.pathname+(location.search?location.search+'&':'?')+'_='+Date.now()+location.hash;
    }catch(e){} }
  document.addEventListener('visibilitychange',()=>{ if(document.visibilityState==='visible') chk(); });
  setTimeout(chk, 8e3);
  setInterval(()=>{ if(document.visibilityState==='visible') chk(); }, 30*60e3);
})();
