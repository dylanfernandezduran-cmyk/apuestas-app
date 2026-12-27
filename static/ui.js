/* NRNM · capa de interfaz del sistema de diseño (dic-2026, estilo Apple / Liquid Glass).
   - Tema: negro por omisión; claro y automático siguen en «Más» (se guarda en localStorage «nrnm_theme_v2»;
     la llave anterior no se lee, para que el negro llegue también a quien tenía «automático»).
   - Iconos: iconos.js.
   - Inicio (panel estilo Fitness/Salud) y «Más» (acceso a todas las herramientas).
   Sólo presenta datos reales que ya publica la app: no calcula probabilidades ni toca modelos. */
(function(){
'use strict';
const KEY='nrnm_theme_v2';
const mq=window.matchMedia?matchMedia('(prefers-color-scheme: light)'):null;
function pref(){ try{ return localStorage.getItem(KEY)||'dark'; }catch(e){ return 'dark'; } }
function resolved(p){ p=p||pref(); return p==='auto' ? (mq&&mq.matches?'light':'dark') : p; }
function applyTheme(p){
  const t=resolved(p), h=document.documentElement;
  h.dataset.theme=t; h.dataset.themePref=p||pref();
  const bg=t==='light'?'#f2f2f7':'#000000';
  document.querySelectorAll('meta[name="theme-color"]').forEach(m=>{ m.content=bg; });
}
function setTheme(p){ try{ localStorage.setItem(KEY,p); }catch(e){} applyTheme(p); }
if(mq){ const on=()=>{ if(pref()==='auto') applyTheme('auto'); }; mq.addEventListener?mq.addEventListener('change',on):mq.addListener(on); }
applyTheme();
window.NRNMTheme={get:pref, set:setTheme, resolved};

/* ---------- iconos: familia única de línea fina (iconos.js) ---------- */
const {P, ic}=window.NRNMIcons;
const CHEV='<svg class="chev" viewBox="0 0 8 14" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">'+P.chev+'</svg>';
window.dsIcon=ic;

/* ---------- barra inferior: iconos ---------- */
function decorateNav(){
  const nav=document.getElementById('bnav'); if(!nav) return;
  nav.querySelectorAll('a[data-ic]').forEach(a=>{ if(!a.querySelector('svg')) a.insertAdjacentHTML('afterbegin', ic(a.dataset.ic)); });
}
if(document.readyState==='loading') document.addEventListener('DOMContentLoaded',()=>{ decorateNav(); lens(); }); else { decorateNav(); lens(); };

/* ---------- lente de la barra: el vidrio desvía lo que pasa por su orilla (sólo Chromium; Safari no admite url() en backdrop-filter) ---------- */
function lens(){
  const nav=document.getElementById('bnav'), root=document.documentElement;
  if(!nav||!(window.chrome||navigator.userAgentData)||(window.matchMedia&&matchMedia('(prefers-reduced-transparency: reduce)').matches)) return;
  let last='';
  const build=()=>{
    const w=nav.offsetWidth, h=nav.offsetHeight; if(!w||!h||last===w+'x'+h) return; last=w+'x'+h;
    const cv=document.createElement('canvas'); cv.width=w; cv.height=h; const cx=cv.getContext('2d'); if(!cx) return;
    const im=cx.createImageData(w,h), r=h/2, D=Math.min(18,h*.32);            // D = ancho de la orilla curva
    for(let y=0;y<h;y++) for(let x=0;x<w;x++){
      const px=x+.5, py=y+.5, qx=px<r?r:px>w-r?w-r:px, dx=px-qx, dy=py-r, len=Math.hypot(dx,dy)||1, d=r-len;   // distancia a la orilla de la cápsula
      const t=d<D?1-Math.max(0,d)/D:0, m=t?1-Math.sqrt(1-t*t):0, i=(y*w+x)*4;                                  // perfil de media caña
      im.data[i]=128-127*m*dx/len; im.data[i+1]=128-127*m*dy/len; im.data[i+2]=128; im.data[i+3]=255;
    }
    cx.putImageData(im,0,0);
    let s=document.getElementById('lg-defs'); if(!s){ s=document.createElement('div'); s.id='lg-defs'; s.setAttribute('aria-hidden','true'); s.style.cssText='position:absolute;width:0;height:0;overflow:hidden'; document.body.append(s); }
    s.innerHTML=`<svg width="0" height="0"><filter id="lg-nav" x="0" y="0" width="${w}" height="${h}" filterUnits="userSpaceOnUse" color-interpolation-filters="sRGB"><feImage href="${cv.toDataURL()}" x="0" y="0" width="${w}" height="${h}" preserveAspectRatio="none" result="m"/><feDisplacementMap in="SourceGraphic" in2="m" scale="46" xChannelSelector="R" yChannelSelector="G"/></filter></svg>`;
    root.classList.add('lg-lens');
  };
  build(); if(window.ResizeObserver) new ResizeObserver(build).observe(nav); else addEventListener('resize',build);
}

/* ---------- utilidades ---------- */
const E=s=>String(s==null?'':s).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const num=(v,d)=>(v==null||!isFinite(v))?'—':Number(v).toLocaleString('es-MX',{minimumFractionDigits:d||0,maximumFractionDigits:d||0});
const sgn=(v,d)=>(v==null||!isFinite(v))?'—':(v>0?'+':v<0?'−':'')+num(Math.abs(v),d);
function ring(p, opts){
  opts=opts||{}; const sz=opts.size||120, sw=opts.stroke||12, r=(sz-sw)/2, c=2*Math.PI*r;
  const v=(p==null||!isFinite(p))?0:Math.max(0,Math.min(1,p));
  const mark=opts.mark!=null?`<line x1="${sz/2}" y1="${sw/2-6+3}" x2="${sz/2}" y2="${sw/2+6+3}" stroke="var(--label)" stroke-width="2.4" stroke-linecap="round" transform="rotate(${opts.mark*360} ${sz/2} ${sz/2})"/>`:'';
  const txt=opts.text!=null?`<text x="50%" y="50%" text-anchor="middle" dominant-baseline="central" font-size="${opts.fs||sz*0.22}">${E(opts.text)}</text>`:'';
  return `<svg class="ds-ring" width="${sz}" height="${sz}" viewBox="0 0 ${sz} ${sz}" role="img" aria-label="${E(opts.label||'')}">
    <circle class="trk" cx="${sz/2}" cy="${sz/2}" r="${r}" stroke-width="${sw}"/>
    <circle class="val" cx="${sz/2}" cy="${sz/2}" r="${r}" stroke-width="${sw}" stroke="${opts.color||'var(--accent)'}" stroke-dasharray="${c}" stroke-dashoffset="${c*(1-v)}" transform="rotate(-90 ${sz/2} ${sz/2})"/>
    ${mark}${txt}</svg>`;
}
window.dsRing=ring;
function weekBars(rows){
  rows=(rows||[]).filter(r=>r&&isFinite(r.unidades)).slice(-10); if(!rows.length) return '<div class="ds-empty">Aún no hay semanas cerradas.</div>';
  const W=320,H=130,pad=18,max=Math.max(1,...rows.map(r=>Math.abs(r.unidades))),bw=(W-8)/rows.length, mid=(H-pad)/2;
  const bars=rows.map((r,i)=>{ const h=Math.max(2,Math.abs(r.unidades)/max*(mid-6)), x=4+i*bw+bw*0.18, y=r.unidades>=0?mid-h:mid;
    return `<rect x="${x.toFixed(1)}" y="${y.toFixed(1)}" width="${(bw*0.64).toFixed(1)}" height="${h.toFixed(1)}" rx="3" fill="${r.unidades>=0?'var(--green)':'var(--red)'}"><title>${E(r.semana)}: ${sgn(r.unidades,2)} u · ${num(r.n)} picks</title></rect>`;}).join('');
  const lbl=rows.map((r,i)=> (i%2===rows.length%2||rows.length<6)?`<text x="${(4+i*bw+bw/2).toFixed(1)}" y="${H-4}" text-anchor="middle">${E(String(r.semana).replace(/^\d{4}-S/,'S'))}</text>`:'').join('');
  return `<svg class="ds-chart" viewBox="0 0 ${W} ${H}" role="img" aria-label="Unidades por semana"><line class="axis" x1="0" x2="${W}" y1="${mid}" y2="${mid}"/>${bars}${lbl}</svg>`;
}
function settle(p){ return p.then(v=>v,()=>null); }
function hhmm(iso){ try{ return new Date(iso).toLocaleTimeString('es-MX',{hour:'numeric',minute:'2-digit'}); }catch(e){ return ''; } }
function agoMin(ts){ if(!ts) return null; return Math.max(0,Math.round((Date.now()/1000-ts)/60)); }
function agoTxt2(m){ if(m==null) return '—'; if(m<1) return 'hace instantes'; if(m<60) return `hace ${m} min`; const h=Math.round(m/60); return h<48?`hace ${h} h`:`hace ${Math.round(h/24)} d`; }
function skeleton(){ return `<div class="ds-skel" aria-busy="true" aria-label="Cargando"><i class="s"></i><i class="h"></i><div class="ds-grid"><i class="m"></i><i class="m"></i><i class="m"></i><i class="m"></i></div><i class="h"></i></div>`; }
window.dsSkeleton=skeleton;

/* ---------- Inicio: «Resumen del día» (vidrio) ---------- */
function spark(days){
  // unidades acumuladas día a día (sólo días con picks calificados); devuelve SVG con línea y relleno
  const pts=[]; let acc=0; days.forEach(d=>{ acc+=d.units||0; pts.push(acc); });
  if(pts.length<2) return '';
  const W=300,H=110,mn=Math.min(0,...pts),mx=Math.max(0,...pts),rg=(mx-mn)||1;
  const xy=pts.map((v,i)=>[i/(pts.length-1)*(W-8)+2, H-8-(v-mn)/rg*(H-22)]);
  let d=`M${xy[0][0].toFixed(1)} ${xy[0][1].toFixed(1)}`;
  for(let i=1;i<xy.length;i++){ const [x0,y0]=xy[i-1],[x1,y1]=xy[i],cx=(x0+x1)/2; d+=` C${cx.toFixed(1)} ${y0.toFixed(1)} ${cx.toFixed(1)} ${y1.toFixed(1)} ${x1.toFixed(1)} ${y1.toFixed(1)}`; }
  const last=xy[xy.length-1], col=acc>=0?'var(--accent)':'var(--red)';
  return `<svg class="hx-spark" viewBox="0 0 ${W} ${H}" preserveAspectRatio="none" aria-hidden="true"><defs><linearGradient id="hxg" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="${acc>=0?'#0A84FF':'#FF453A'}" stop-opacity=".35"/><stop offset="1" stop-color="${acc>=0?'#0A84FF':'#FF453A'}" stop-opacity="0"/></linearGradient></defs>
    <path d="${d} L${last[0].toFixed(1)} ${H} L${xy[0][0].toFixed(1)} ${H} Z" fill="url(#hxg)"/><path d="${d}" fill="none" stroke="${col}" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" style="filter:drop-shadow(0 0 6px ${col})" vector-effect="non-scaling-stroke"/>
    <circle cx="${last[0].toFixed(1)}" cy="${last[1].toFixed(1)}" r="4" fill="${col}" style="filter:drop-shadow(0 0 6px ${col})"/></svg>`;
}
function am(p){ return p==null||!isFinite(p)?'—':(p>0?'+':'')+p; }
async function viewInicio(){
  const seq=(typeof ROUTE_SEQ!=='undefined')?ROUTE_SEQ:0, app=document.getElementById('app');
  try{ document.body.dataset.r='inicio'; }catch(e){}
  app.innerHTML=skeleton();
  const [home,picks,esc,ev,day]=await Promise.all([settle(api('/api/home')),settle(api('/api/picks?scope=hoy')),settle(api('/api/escaner')),settle(api('/api/evaluacion')),settle(api('/api/record/day'))]);
  if(typeof ROUTE_SEQ!=='undefined' && seq!==ROUTE_SEQ) return;
  if(!home && !picks){ app.innerHTML=(typeof errBox==='function'?errBox('No se pudieron cargar los datos.'):'<div class="err">No se pudieron cargar los datos.</div>'); const b=document.getElementById('retry'); if(b) b.onclick=()=>route(); return; }
  const rm=(home&&(home.record_all||home.record_main))||{}, today=(home&&home.today)||[], live=(home&&home.live)||[], items=(picks&&picks.items)||[];
  const nMk=esc&&esc.rows?esc.rows.length:null, nMod=ev&&ev.modelos?Object.keys(ev.modelos).length:null;
  const d=new Date(), fecha=(x=>x.charAt(0).toUpperCase()+x.slice(1))(d.toLocaleDateString('es-MX',{weekday:'long',day:'numeric',month:'long'}));
  // rendimiento 30 días: récord diario publicado (todos los picks registrados), sólo días ya pasados
  const todayS=(day&&day.today)||d.toISOString().slice(0,10), from=new Date(Date.parse(todayS)-30*864e5).toISOString().slice(0,10);
  const dd=((day&&day.days)||[]).filter(x=>x.date<=todayS&&x.date>from&&(x.W+x.L+x.P)>0).sort((a,b)=>a.date.localeCompare(b.date));
  const u30=dd.reduce((a,x)=>a+(x.units||0),0), n30=dd.reduce((a,x)=>a+(x.n_priced||0),0), roi30=n30?u30/n30*100:null;
  const perf=`<div class="ds-card hx-perf"><div class="hx-pl"><div class="k">Rendimiento · 30 días</div>
      <div class="v">${dd.length?sgn(u30,2):'—'}<small>u</small></div>
      ${roi30!=null?`<span class="hx-badge ${roi30>=0?'up':'dn'}">${ic(roi30>=0?'up':'down')}${sgn(roi30,1)}% ROI</span>`:''}</div>
      <div class="hx-pr">${spark(dd)}</div>
      <div class="hx-foot">${dd.length?`Todos los picks registrados · ${num(n30)} con precio · stake plano`:'Sin días calificados todavía.'}</div></div>`;
  const st=(icn,v,t,h)=>`<a class="ds-card hx-stat" href="${h}">${ic(icn)}<b>${v}</b><span>${t}</span></a>`;
  const stats=`<div class="hx-stats">${st('target',rm.win_pct!=null?num(rm.win_pct,1)+'%':'—','Acierto','#/rendimiento')}${st('layers',num(nMk),'Mercados','#/escaner')}${st('bars',num(today.length),'Partidos','#/partidos')}${st('chip',num(nMod),'Modelos','#/laboratorio')}</div>`;
  // próximos encuentros con probabilidades y líneas publicadas
  const byG={}; items.forEach(x=>{ if(x&&x.game) byG[x.game.league+'/'+x.game.id]=x; });
  const up=[...live,...today.filter(g=>g.state==='pre')].sort((a,b)=>String(a.date).localeCompare(String(b.date))).slice(0,4);
  const logo=t=>t&&t.logo?`<img src="${E(typeof imgSrc==='function'?imgSrc(t.logo,88):t.logo)}" alt="" loading="lazy" width="44" height="44">`:'';
  const nm=t=>E((t&&(t.short||t.name||t.abbr))||'');
  const match=g=>{
    const it=byG[g.league+'/'+g.id], pr=it&&it.pred, pw=pr&&pr.winner&&pr.winner.probs, href=`#/juego/${encodeURIComponent(g.league)}/${encodeURIComponent(g.id)}`;
    const pa=pw&&pw.away!=null?pw.away:null, ph=pw&&pw.home!=null?pw.home:null;
    const mlTop=it&&(it.top||[]).find(x=>x.market==='ML'&&pr&&pr.winner&&x.side===pr.winner.side);
    const favAb=mlTop?E(((mlTop.side==='home'?g.home:g.away)||{}).abbr||''):'';
    const sp=pr&&pr.spread&&pr.spread.line!=null&&pr.spread.line_src==='mercado'?pr.spread:null, tt=pr&&pr.total&&pr.total.line!=null&&pr.total.line_src==='mercado'?pr.total:null;
    const odds=(mlTop||sp||tt)?`<div class="hx-odds"><div class="ds-odd"><small>Ganador${favAb?' '+favAb:''}</small><b>${mlTop?E(mlTop.price_txt||am(mlTop.price)):'—'}</b></div>
        <div class="ds-odd"><small>Hánd.${sp?' '+E((g.home||{}).abbr||''):''}</small><b>${sp?(sp.line>0?'+':'')+sp.line:'—'}</b></div><div class="ds-odd"><small>Total</small><b>${tt?tt.line:'—'}</b></div></div>`:'';
    const isLive=g.state==='in';
    return `<a class="ds-card hx-match" href="${href}"><div class="hx-mh"><span>${E(g.league_name||g.league)}${isLive?' · <span class="neg">En vivo</span>':''}</span><b>${isLive?E(g.status||''):E(hhmm(g.date))}</b></div>
      <div class="hx-teams"><div class="hx-team">${logo(g.away)}<div style="min-width:0"><div class="n">${nm(g.away)}</div>${g.away&&g.away.record?`<div class="rc">(${E(g.away.record)})</div>`:''}</div></div>
        <span class="hx-vs">@</span>
        <div class="hx-team r"><div style="min-width:0"><div class="n">${nm(g.home)}</div>${g.home&&g.home.record?`<div class="rc">(${E(g.home.record)})</div>`:''}</div>${logo(g.home)}</div></div>
      ${pa!=null&&ph!=null?`<div class="hx-prob"><span>${num(pa*100,0)}%</span><div class="hx-pbar" role="img" aria-label="Probabilidad visitante ${num(pa*100,0)}%"><i style="width:${(pa*100).toFixed(1)}%"></i></div><span>${num(ph*100,0)}%</span></div>`:''}
      ${odds}${pw?`<div class="hx-src">Probabilidad: ${E(pr.winner.src==='pfinal'?'Pinnacle sin margen':'modelo')}${it&&it.lean&&it.lean.book?' · momio '+E(it.lean.book):''}</div>`:''}</a>`;
  };
  const games=up.length?up.map(match).join(''):`<div class="ds-card ds-empty">No hay partidos por empezar hoy.</div>`;
  const q=(icn,t,h)=>`<a class="ds-card" href="${h}">${ic(icn)}${t}</a>`;
  const quick=`<div class="hx-quick">${q('trend','Picks','#/picks')}${q('frame','Escáner','#/escaner')}${q('flask','Laboratorio','#/laboratorio')}${q('arrows','Movimientos','#/movimientos')}</div>`;
  const built=(window.NRNM_STATIC&&window.NRNM_STATIC.built)?Date.parse(window.NRNM_STATIC.built)/1000:(home&&home.now);
  const fm=agoMin(built), srcs=(esc&&esc.fuentes)||[], stale=srcs.filter(f=>f.hace_min!=null&&f.hace_min>180).length;
  const unread=document.querySelector('.v4hb[data-bell] .pz-badge');
  app.innerHTML=`<div class="ds-page ds-fade">
    <div class="hx-top"><div><div class="hx-brand"><img class="hx-logo" src="${(window.NRNM_STATIC?'':'/')}static/brand/nrnm_ojo/logo-256-t.png?v=2" alt="" width="40" height="40"><span>NRNM<i>.</i></span></div><div class="hx-tag">Inteligencia deportiva</div></div>
      <div class="hx-btns"><a class="hx-btn" href="#/deportes" aria-label="Buscar">${ic('search')}</a><a class="hx-btn" href="#/avisos" aria-label="Avisos">${ic('bell')}${unread?'<i class="dot"></i>':''}</a></div></div>
    <p class="hx-date">${E(fecha)}</p><h1 class="hx-title">Resumen del día</h1>
    ${perf}${stats}
    <div class="ds-sec"><h2>Próximos encuentros</h2><a href="#/partidos">Ver todos ›</a></div><div class="hx-cols">${games}</div>
    <div class="ds-sec"><h2>Accesos rápidos</h2></div>${quick}
    <div class="ds-sec"><h2>Estado de los datos</h2></div><div class="ds-card"><div class="ds-fresh"><i class="${fm!=null&&fm>45?'old':''}"></i>Datos actualizados ${agoTxt2(fm)}${srcs.length?` · ${srcs.length-stale}/${srcs.length} fuentes al día`:''}</div></div>
    <p class="ds-foot">Probabilidades de referencia: Pinnacle sin margen. Estimaciones, no garantía. Ningún modelo propio ha superado al mercado todavía.</p>
  </div>`;
}
window.viewInicio=viewInicio;

/* ---------- Más: todas las herramientas ---------- */
const MORE=[
  ['Seguimiento',[
    ['trophy','Récord','Rendimiento de los picks','#/rendimiento'],
    ['chart','Métricas','Acierto, ROI, CLV y calibración','#/record/metricas'],
    ['cal','Calendario','Récord día por día','#/record/cal'],
    ['list','Récord completo','Todos los picks calificados','#/record/total'],
    ['arrows','Movimientos','Líneas y momios que se mueven','#/movimientos'],
    ['flask','Laboratorio','Experimentos y modelos en prueba','#/laboratorio']]],
  ['Herramientas',[
    ['scan','Escáner','Todos los mercados contra Pinnacle','#/escaner'],
    ['tag','Casinos MX','Winpot contra Pinnacle · Mis casinos','#/casinos'],
    ['games','Partidos','Juegos de hoy y próximos','#/partidos'],
    ['ball','NBA','Jugadores, lesiones, minutos y modelos','#/nba'],
    ['search','Deportes','Ligas y búsqueda','#/deportes'],
    ['tag','Precios','Comparador de casas','#/precios'],
    ['shield','Confianza','Calidad de cada lectura','#/confianza'],
    ['layers','Sistemas','Reglas históricas NFL y fútbol','#/sistemas'],
    ['bolt','Retos','Retos y rachas','#/retos'],
    ['sparkle','NRNM Intelligence','Pregunta con datos reales','#/ia']]],
  ['Alertas y cuenta',[
    ['bell','Alertas','Cambios de línea vigilados','#/alertas'],
    ['bell','Avisos','Notificaciones de la app','#/avisos'],
    ['person','Mi banca','Banca y tamaño de apuesta','#/cuenta']]],
  ['Transparencia',[
    ['db','Fuentes','De dónde sale cada dato','#/fuentes'],
    ['warn','Errores','Fallos y datos faltantes','#/errores'],
    ['book','Método','Cómo se calcula todo','#/info']]]
];
function viewMas(){
  const app=document.getElementById('app'), p=pref();
  const seg=`<div class="ds-seg" role="group" aria-label="Apariencia">${[['dark','Negro'],['light','Claro'],['auto','Automático']].map(([k,t])=>`<button type="button" data-th="${k}" aria-pressed="${p===k}">${t}</button>`).join('')}</div>`;
  app.innerHTML=`<div class="ds-page ds-fade"><h1 class="ds-large">Más</h1><p class="ds-eyebrow">Todas las secciones de NRNM</p>
    <div class="ds-sec" style="margin-top:14px"><h2>Apariencia</h2></div><div class="ds-card">${seg}<div class="ds-f" style="margin-top:8px">Automático sigue el modo del sistema.</div></div>
    ${MORE.map(([h,rows])=>`<div class="ds-sec"><h2>${E(h)}</h2></div><div class="ds-list">${rows.map(([i,t,dd,href])=>`<a class="ds-li" href="${href}"><span class="ic">${ic(i)}</span><div class="tx"><div class="t">${E(t)}</div><div class="d">${E(dd)}</div></div>${CHEV}</a>`).join('')}</div>`).join('')}
    <p class="ds-foot">NRNM · estimaciones, no garantía. Juega con responsabilidad.</p></div>`;
  app.querySelectorAll('[data-th]').forEach(b=>b.onclick=()=>{ setTheme(b.dataset.th); app.querySelectorAll('[data-th]').forEach(x=>x.setAttribute('aria-pressed',String(x===b))); });
}
window.viewMas=viewMas;

/* Inicio = panel del día (antes: Picks) */
try{ viewHome = viewInicio; }catch(e){}
})();
