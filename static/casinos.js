/* NRNM · Casinos MX: momios de casinos mexicanos contra Pinnacle (vía OddsPapi). Sin inventar: si no hay pareja exacta, no hay EV.
   «Mis casinos» se guarda en este teléfono (localStorage). */
(function(){
'use strict';
const OPEN=new Set(); let LIM=10;   // juegos abiertos por completo · cuántos juegos se muestran (la página no debe pesar en el iPhone)
const KEY='nrnm_casinos';
const CASAS=[  // estado real verificado el 25-dic-2026 (ver docs/casinos_mx.md)
  {id:'winpot', slug:'winpot.mx', n:'Winpot', ok:true},
  {id:'caliente', slug:'caliente', n:'Caliente', ok:false, why:'OddsPapi no da acceso en el plan gratis'},
  {id:'playdoit', slug:'playdoit', n:'PlayDoIt', ok:false, why:'Sin fuente autorizada todavía'},
  {id:'novibet', slug:'novibet', n:'Novibet', ok:false, why:'Sin fuente autorizada todavía'}
];
const MK={ml:'Ganador', spread:'Hándicap', total:'Total', team_total_home:'Total del local', team_total_away:'Total del visitante', btts:'Ambos anotan', dc:'Doble oportunidad', dnb:'Empate no acción'};
const PROP={points:'Puntos', rebounds:'Rebotes', assists:'Asistencias', ptsreb:'Puntos + rebotes', ptsass:'Puntos + asistencias', assreb:'Asistencias + rebotes', ptsassreb:'P + R + A',
  '3pointers':'Triples', passyards:'Yardas de pase', rushyards:'Yardas terrestres', receivingyards:'Yardas por recepción', receptions:'Recepciones', rushrec:'Yardas terrestres + recepción',
  goals:'Goles', rushattempts:'Acarreos', passattempts:'Pases intentados', passcompletions:'Pases completos', longestreception:'Recepción más larga', longestrushyards:'Acarreo más largo', longestpasscomp:'Pase completo más largo', tdpasses:'Pases de TD', interceptions:'Intercepciones', steals:'Robos', blocks:'Bloqueos', turnovers:'Pérdidas', td:'Anota TD', rushtd:'TD terrestre', sacks:'Capturas', tacass:'Tacleadas', kickingpoints:'Puntos del pateador', fieldgoals:'Goles de campo', shotsongoal:'Tiros a puerta', shots:'Tiros', outs:'Outs', earnedruns:'Carreras limpias', walks:'Bases por bolas', shotsongoal:'Tiros a puerta', saves:'Atajadas', strikeouts:'Ponches', hits:'Hits', totalbases:'Bases totales'};
function cfg(){ let c={}; try{ c=JSON.parse(localStorage.getItem(KEY)||'{}')||{}; }catch(e){} return Object.assign({vista:'winpot', principal:'winpot', mis:['winpot'], fmt:'am', min160:true, solo:false}, c); }
function save(c){ try{ localStorage.setItem(KEY, JSON.stringify(c)); }catch(e){} }
const E=s=>String(s==null?'':s).replace(/[&<>"']/g,ch=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[ch]));
const am=d=>{ if(!d||d<=1) return '—'; const a=d>=2?Math.round((d-1)*100):Math.round(-100/(d-1)); return (a>0?'+':'')+a; };
const odd=(d,c)=>d==null?'—':(c.fmt==='dec'?Number(d).toFixed(2):am(d));
function spark(h,hp){ // movimiento observado: Winpot (sólido) y Pinnacle (punteado)
  const all=[...(h||[]),...(hp||[])]; if(all.length<3) return '';
  const t0=Math.min(...all.map(x=>x[0])), t1=Math.max(...all.map(x=>x[0])), v0=Math.min(...all.map(x=>x[1])), v1=Math.max(...all.map(x=>x[1])), W=70, H=20;
  const pth=a=>a.length<2?'':a.map((x,i)=>`${i?'L':'M'}${(t1>t0?(x[0]-t0)/(t1-t0)*W:0).toFixed(1)} ${(H-2-(v1>v0?(x[1]-v0)/(v1-v0)*(H-4):H/2)).toFixed(1)}`).join(' ');
  return `<svg class="cx-sp" viewBox="0 0 ${W} ${H}" width="${W}" height="${H}" aria-label="Movimiento observado del momio"><path d="${pth(hp||[])}" fill="none" stroke="currentColor" stroke-width="1" stroke-dasharray="2 2" opacity=".5"/><path d="${pth(h||[])}" fill="none" stroke="var(--blue)" stroke-width="1.5"/></svg>`;
}
const hora=ts=>new Date(ts*1000).toLocaleString('es-MX',{weekday:'short',hour:'numeric',minute:'2-digit'});
const age=m=>m==null?'—':m<60?`hace ${m} min`:`hace ${Math.round(m/60)} h`;
function selTxt(p,g){
  const t=p.selection==='home'?g.home:p.selection==='away'?g.away:p.selection==='draw'?'Empate':p.selection==='over'?'Más de':p.selection==='under'?'Menos de':p.selection==='yes'?'Sí':p.selection==='no'?'No':p.selection;
  const ln=p.line==null?'':(p.market==='spread'?` ${p.line>0?'+':''}${p.line}`:` ${p.line}`);
  return (p.player?E(p.player)+' · ':'')+E(t)+ln;
}
function mkTxt(p){ return p.market.startsWith('prop_')?(PROP[p.market.slice(5)]||p.market.slice(5)):(MK[p.market]||p.market); }

async function viewCasinos(){
  const app=document.getElementById('app'), c=cfg();
  app.innerHTML=(typeof dsSkeleton==='function')?dsSkeleton():'<p class="loading">Cargando…</p>';
  let d; try{ d=await api('/api/momios_mx'); }catch(e){ app.innerHTML=`<div class="err">No se pudo cargar: ${E(e.message||e)}</div>`; return; }
  const vistas=[['todas','Todas las casas'],['mis','Mis casinos'],...CASAS.map(x=>['solo_'+x.id,'Solo '+x.n])];
  const ver=c.vista||'winpot';
  const disponibles=CASAS.filter(x=>x.ok).map(x=>x.id);
  const activas=ver==='todas'?disponibles:ver==='mis'?c.mis.filter(x=>disponibles.includes(x)):[ver.replace('solo_','')].filter(x=>disponibles.includes(x));
  const bloqueada=ver.startsWith('solo_')?CASAS.find(x=>'solo_'+x.id===ver&&!x.ok):null;
  let juegos=(d.juegos||[]).map(g=>Object.assign({},g,{precios:g.precios.filter(p=>activas.includes(String(p.book).toLowerCase())&&(!c.min160||p.price>=1.6)&&(!c.solo||p.valor))})).filter(g=>g.precios.length);
  const chips=vistas.map(([k,t])=>`<button type="button" class="pill${ver===k||(k==='solo_winpot'&&ver==='winpot')?' on':''}" data-v="${k}">${E(t)}</button>`).join('');
  const tg=(k,t,on)=>`<button type="button" class="pill${on?' on':''}" data-t="${k}">${E(t)}</button>`;
  const fila=(p,g)=>`<tr class="${p.valor?'cx-val':''}${p.stale?' cx-old':''}">
      <td><div class="cx-sel">${selTxt(p,g)}</div><div class="cx-mk">${E(mkTxt(p))}${/90/.test(p.period)?' · 90 min':''}</div></td>
      <td class="m"><b>${odd(p.price,c)}</b>${p.opening&&p.opening!==p.price?`<small>abrió ${odd(p.opening,c)}</small>`:''}</td>
      <td class="m">${odd(p.pinnacle,c)}</td><td class="m">${p.fair_odds?odd(p.fair_odds,c):'—'}</td>
      <td class="m ${p.revisar?'amb':p.ev>0?'pos':p.ev<0?'neg':''}">${p.ev==null?'—':(p.ev>0?'+':'')+p.ev+'%'}${p.revisar?'<small>revisar: diferencia demasiado grande</small>':''}</td>
      <td class="m">${p.min_ok?odd(p.min_ok,c):'—'}</td><td class="m">${spark(p.hist,p.hist_pin)}<small>${age(p.age_min)}${p.stale?' · viejo':''}${p.active?'':' · suspendido'}</small></td></tr>`;
  const juego=g=>{ const todos=g.precios.slice().sort((a,b)=>(b.valor-a.valor)||(b.revisar-a.revisar)||((b.ev??-99)-(a.ev??-99))), abierto=OPEN.has(g.fixture), ps=abierto?todos:todos.slice(0,6);
    return `<section class="ds-card cx-g"><div class="cx-gh"><div><b>${E(g.away)} @ ${E(g.home)}</b><div class="ds-f">${E(String(g.league).toUpperCase())} · ${E(hora(g.start_ts))}</div></div>
      ${g.url?`<span class="ds-f">${g.precios.filter(p=>p.valor).length} con valor</span>`:''}</div>
      <div class="cx-scroll"><table class="cx-t"><thead><tr><th>Selección</th><th>Winpot</th><th>Pinnacle</th><th>Justa</th><th>EV</th><th>Mínimo</th><th>Precio</th></tr></thead><tbody>${ps.map(p=>fila(p,g)).join('')}</tbody></table></div>${todos.length>6?`<button type="button" class="cx-more" data-o="${E(g.fixture)}">${abierto?'Ver menos':`Ver los ${todos.length} precios`}</button>`:''}</section>`; };
  const salud=(d.salud&&d.salud.casas||[]).map(s=>`<div class="ds-li noic"><div class="tx"><div class="t">${E(s.casa)}</div><div class="d">${E(s.nota||(s.ultimo_exito?'Último dato '+new Date(s.ultimo_exito*1000).toLocaleString('es-MX',{day:'numeric',month:'short',hour:'numeric',minute:'2-digit'})+` · ${s.partidos} partidos · ${s.precios} precios`:'Sin consultas todavía'))}</div></div><span class="r ${s.estado==='ACTIVO'?'pos':s.estado==='ACCESO RESTRINGIDO'||s.estado==='SIN LLAVE'?'neg':''}">${E(s.estado)}</span></div>`).join('');
  const cons=d.salud&&d.salud.consumo;
  app.innerHTML=`<div class="ds-page ds-fade"><h1 class="ds-large">Casinos MX</h1><p class="ds-eyebrow">Momios de casinos mexicanos contra Pinnacle sin margen</p>
    <div class="cx-chips">${chips}</div>
    <div class="cx-chips">${tg('fmt',c.fmt==='dec'?'Decimal':'Americano',true)}${tg('min160','Cuota mínima 1.60',c.min160)}${tg('solo','Sólo con valor',c.solo)}</div>
    ${bloqueada?`<div class="note">${E(bloqueada.n)}: ${E(bloqueada.why)}. No se muestran precios de otra casa en su lugar.</div>`:''}
    <div class="ds-f" style="margin:6px 2px 12px">${d.n_precios||0} precios de Winpot · ${d.n_comparables||0} con pareja exacta en Pinnacle · ${d.n_valor||0} con valor${d.n_revisar?` · ${d.n_revisar} por revisar (EV &gt; 10 %: casi siempre precio viejo)`:''}. ${E(d.aviso||'')}</div>
    ${juegos.length?juegos.slice(0,LIM).map(juego).join('')+(juegos.length>LIM?`<button type="button" class="cx-more" data-lim="1">Ver ${Math.min(10,juegos.length-LIM)} juegos más (${juegos.length-LIM} restantes)</button>`:''):`<div class="ds-card ds-empty">${d.activo?'No hay precios comparables con estos filtros.':'Falta la llave de OddsPapi (secreto ODDSPAPI_KEY).'}</div>`}
    <div class="ds-sec"><h2>¿Otro casino?</h2></div>
    <a class="ds-card ds-li noic cx-wrap" href="#/ia"><div class="tx"><div class="t">Importar una captura</div><div class="d">Abre NRNM Intelligence y adjunta la captura del casino: se lee en tu teléfono, la revisas y corriges, y se compara contra Pinnacle en la misma línea.</div></div></a>
    <div class="ds-sec"><h2>Mis casinos</h2></div>
    <div class="ds-card"><div class="cx-chips">${CASAS.map(x=>`<button type="button" class="pill${c.mis.includes(x.id)?' on':''}" data-m="${x.id}" ${x.ok?'':'aria-disabled="true"'}>${E(x.n)}${x.ok?'':' · sin datos'}</button>`).join('')}</div>
      <div class="ds-f" style="margin-top:8px">Casino principal: <b>${E((CASAS.find(x=>x.id===c.principal)||CASAS[0]).n)}</b>. Se guarda en este teléfono.</div></div>
    <div class="ds-sec"><h2>Estado de las fuentes</h2></div><div class="ds-list cx-wrap">${salud}</div>
    ${cons?`<p class="ds-foot">OddsPapi: ${cons.dia}/${cons.tope_dia} consultas hoy · ${cons.mes}/${cons.tope_mes} este mes (plan gratis ${cons.plan_mes}). Revisiones: ${E((d.salud.proxima||[]).join(' y '))}.</p>`:''}
  </div>`;
  app.querySelectorAll('[data-v]').forEach(b=>b.onclick=()=>{ c.vista=b.dataset.v==='solo_winpot'?'winpot':b.dataset.v; save(c); viewCasinos(); });
  app.querySelectorAll('[data-t]').forEach(b=>b.onclick=()=>{ const k=b.dataset.t; if(k==='fmt') c.fmt=c.fmt==='dec'?'am':'dec'; else c[k]=!c[k]; save(c); viewCasinos(); });
  app.querySelectorAll('[data-o]').forEach(b=>b.onclick=()=>{ const f=b.dataset.o; OPEN.has(f)?OPEN.delete(f):OPEN.add(f); viewCasinos(); });
  app.querySelectorAll('[data-lim]').forEach(b=>b.onclick=()=>{ LIM+=10; viewCasinos(); });
  app.querySelectorAll('[data-m]').forEach(b=>b.onclick=()=>{ const id=b.dataset.m; c.mis=c.mis.includes(id)?c.mis.filter(x=>x!==id):[...c.mis,id]; save(c); viewCasinos(); });
}
window.viewCasinos=viewCasinos;
})();
