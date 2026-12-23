/* Aviso de versión nueva (antes vivía al final de chat.js; el código es el mismo). */
// Versión nueva: NUNCA autorecargar en bucle (iOS Safari cachea el HTML y location.reload() vuelve al viejo → pantalla en blanco).
// Como mucho 1 recarga con cache-bust por sesión; si sigue desfasado, un banner pide tocar para actualizar.
(function(){
  const KEY='nrnm_ver_reloaded', BAN='nrnm_ver_banner';
  const vers=t=>{const o=[]; const re=/<script src="([^"]+\?v=\d+)"/g; let m; while((m=re.exec(t))) o.push(m[1]); return o.sort().join('|');};
  const mine=()=>[...document.scripts].map(s=>s.getAttribute('src')||'').filter(x=>/\?v=/.test(x)).sort().join('|');
  function banner(){ if(document.getElementById(BAN)) return;
    const b=document.createElement('button'); b.id=BAN; b.type='button';
    b.textContent='Hay una versión nueva — toca para actualizar';
    b.setAttribute('style','position:fixed;left:12px;right:12px;top:calc(8px + env(safe-area-inset-top,0px));z-index:80;padding:12px 16px;border:0;border-radius:14px;background:var(--accent);color:var(--label);font:600 15px/1.3 system-ui,sans-serif;box-shadow:0 8px 24px rgba(0,0,0,.45)');
    b.onclick=()=>{ try{sessionStorage.removeItem(KEY);}catch(e){} location.href=location.pathname+(location.search?location.search+'&':'?')+'_='+Date.now()+location.hash; };
    document.body.appendChild(b); }
  async function chk(){ try{
      if(sessionStorage.getItem(BAN)==='1'){ banner(); return; }
      const r=await fetch(location.pathname.replace(/\/index\.html$/,'/')||'./',{cache:'no-store',headers:{'Cache-Control':'no-cache'}});
      if(!r.ok) return;
      const vs=vers(await r.text()); if(!vs||vs===mine()) return;
      if(sessionStorage.getItem(KEY)==='1'){ try{sessionStorage.setItem(BAN,'1');}catch(e){} banner(); return; }
      try{sessionStorage.setItem(KEY,'1');}catch(e){}
      location.href=location.pathname+(location.search?location.search+'&':'?')+'_='+Date.now()+location.hash;
    }catch(e){} }
  document.addEventListener('visibilitychange',()=>{ if(document.visibilityState==='visible') chk(); });
  setTimeout(chk, 8e3);
  setInterval(()=>{ if(document.visibilityState==='visible') chk(); }, 30*60e3);
})();
