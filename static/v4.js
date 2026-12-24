/* NRNM 4.0 · Intelligence Terminal: Inicio, Partidos, Picks, Movimientos de línea/momio y Rendimiento.
   Todo número sale de la API real (Probabilidad oficial NRNM, cuota, EV, candados). Sin dato => «—». */
const V4 = {cache:{}, legs:new Set(), stake:100, sport:'todos', sort:'ev'};
const v4d = v => v==null||isNaN(v) ? '—' : v;
const v4dec = o => o==null ? null : (o>0 ? 1+o/100 : 1+100/(-o));
const v4pc = (p,d=1) => p==null||isNaN(p) ? '—' : (p*100).toFixed(d)+'%';
const v4ev = e => e==null||isNaN(e) ? '—' : (e>0?'+':'')+Number(e).toFixed(1)+'%';
const v4sg = (v,d=1,u='') => v==null||isNaN(v) ? '—' : (v>0?'+':'')+Number(v).toFixed(d)+u;
async function v4get(path, ttl=60000){
  const c=V4.cache[path]; if(c&&Date.now()-c.t<ttl) return c.d;
  const d=await api(path); V4.cache[path]={t:Date.now(),d}; return d;
}
// Lo que se muestra como pick de un juego. Si está registrado con valor pero ya no se publica, TODO sale del registro
// (mercado, lado, línea, momio, probabilidad y EV de ese mercado); nunca se mezcla con la lectura actual (otro mercado).
function v4recLean(rc){
  const mk={ml:'ML',spread:'Spread',total:'Total',btts:'BTTS'}[String(rc.market||'').toLowerCase()]||null;
  return {label:rc.label, market:mk, side:rc.selection||null, line:rc.line, price:rc.odds, book:rc.book, tier:rc.tier, recorded:true,
          p_final:(rc.p_final!=null&&isFinite(rc.p_final))?rc.p_final:null, ev:(rc.ev!=null&&isFinite(rc.ev))?rc.ev:null, units:null,
          why_short:[{k:'info', t:`Registrado a ${v4am(rc.odds)} en ${rc.book||'—'}: cuenta en el récord. ${rc.motivo?rc.motivo[0].toUpperCase()+rc.motivo.slice(1)+'.':''}`}]};
}
function v4pick(it){
  if(!it) return {};
  if(!it.published&&!it.approved&&it.recorded&&it.recorded.tier==='valor'&&it.recorded.estado==='APROBADO') return v4recLean(it.recorded);
  return it.lean||{};
}
// Cuatro estados (server/contrato.py). Sólo APROBADO es recomendación. Un pick registrado que resultó INVALIDADO, o que hoy está en
// ESPERAR/PASS, no se enseña como activo: va aparte, con su motivo (pzRevision), y sigue contando en el récord.
const V4EST={APROBADO:{k:'ok',t:'APROBADO'},ESPERAR:{k:'wait',t:'ESPERAR'},PASS:{k:'no',t:'PASS'},INVALIDADO:{k:'bad',t:'INVALIDADO'}};
function v4state(it){
  const l=it.lean||{}, e=it.estado||{}, rc=it.recorded&&it.recorded.tier==='valor'?it.recorded:null;
  if(it.published) return Object.assign({why:'Cumple todos los requisitos'}, V4EST.APROBADO);
  if(rc&&rc.estado==='APROBADO') return Object.assign({rec:true, why:rc.motivo||''}, V4EST.APROBADO);
  if(e.estado&&e.estado!=='APROBADO'&&V4EST[e.estado]) return Object.assign({label:e.label||null, desde:e.min_dec||null, why:e.motivo||it.discard_reason||''}, V4EST[e.estado]);
  return Object.assign({why:it.discard_reason||it.block_reason||(l.price!=null?'No cumple los requisitos de valor':'Sin cuota disponible')}, V4EST.PASS);
}
// «por qué» del pick: renglones cortos con cifras reales (✓ a favor · ✕ en contra · • contexto)
function v4whyList(w, max){
  if(!w||!w.length) return '';
  const ic={pos:'✓',neg:'✕',info:'•'};
  return `<ul class="v4why2">${w.slice(0,max||3).map(x=>`<li class="${esc(x.k)}"><i aria-hidden="true">${ic[x.k]||'•'}</i><span>${esc(x.t)}</span></li>`).join('')}</ul>`;
}
const v4am = o => o==null||isNaN(o) ? '—' : (o>0?'+':'')+Math.round(o);
const V4MK = {ML:'ml', Spread:'spread', Total:'total'};
const V4ICO = {
  crown:'<path d="M3 8l4.5 4L12 5l4.5 7L21 8l-2 10H5z"/>',
  bell:'<path d="M6 16V11a6 6 0 0 1 12 0v5l1.5 2h-15z"/><path d="M10 20.5a2 2 0 0 0 4 0"/>',
  user:'<circle cx="12" cy="9" r="3.6"/><path d="M5 20c1.2-3.6 3.8-5.4 7-5.4s5.8 1.8 7 5.4"/>',
  cal:'<rect x="4" y="5.5" width="16" height="14" rx="2"/><path d="M4 10h16M8.5 3.5v4M15.5 3.5v4"/>',
  target:'<circle cx="12" cy="12" r="8"/><circle cx="12" cy="12" r="4.5"/><circle cx="12" cy="12" r="1.2"/>',
  medal:'<circle cx="12" cy="9" r="5"/><path d="M9 13.5 7.5 21l4.5-2.5 4.5 2.5-1.5-7.5"/>',
  coins:'<ellipse cx="12" cy="6.5" rx="6" ry="2.5"/><path d="M6 6.5v5c0 1.4 2.7 2.5 6 2.5s6-1.1 6-2.5v-5M6 11.5v5c0 1.4 2.7 2.5 6 2.5s6-1.1 6-2.5v-5"/>',
  shield:'<path d="M12 3.5 19 6v6c0 4.2-3 7.3-7 8.5-4-1.2-7-4.3-7-8.5V6z"/><path d="m8.8 12 2.2 2.2 4.4-4.4"/>',
  layers:'<path d="M12 4 3.5 8.5 12 13l8.5-4.5z"/><path d="m3.5 12.5 8.5 4.5 8.5-4.5M3.5 16.5 12 21l8.5-4.5"/>',
  warn:'<path d="M12 4 21 19.5H3z"/><path d="M12 10v4.5M12 17.2v.3"/>',
  bars:'<path d="M5 20v-6M10 20V9M15 20v-9M20 20V5"/>',
  trend:'<path d="M3 17l6-6 4 4 8-8"/><path d="M15 7h6v6"/>',
  arrow:'<path d="M7 17 17 7M9 7h8v8"/>'
};
const v4i = (k,c='') => `<svg class="v4i ${c}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${V4ICO[k]||''}</svg>`;
function v4spark(vals, cls=''){
  const v=(vals||[]).filter(x=>x!=null&&!isNaN(x)); if(v.length<2) return '<svg class="v4sp" viewBox="0 0 100 26"></svg>';
  const lo=Math.min(...v), hi=Math.max(...v), rg=(hi-lo)||1, X=i=>i*100/(v.length-1), Y=x=>23-(x-lo)/rg*20;
  const p=v.map((x,i)=>`${i?'L':'M'}${X(i).toFixed(1)},${Y(x).toFixed(1)}`).join(' ');
  return `<svg class="v4sp ${cls}" viewBox="0 0 100 26" preserveAspectRatio="none" aria-hidden="true"><path d="${p} L100,26 L0,26Z" class="a"/><path d="${p}" class="l"/></svg>`;
}
function v4bars(vals){
  const v=(vals||[]).filter(x=>x!=null); if(!v.length) return '<svg class="v4sp" viewBox="0 0 100 26"></svg>';
  const mx=Math.max(...v,1), w=100/v.length;
  return `<svg class="v4sp" viewBox="0 0 100 26" preserveAspectRatio="none" aria-hidden="true">${v.map((x,i)=>`<rect x="${(i*w+w*.18).toFixed(1)}" y="${(26-x/mx*24).toFixed(1)}" width="${(w*.64).toFixed(1)}" height="${(x/mx*24).toFixed(1)}" rx="1" class="b"/>`).join('')}</svg>`;
}
const v4tile = (ico,lab,val,spark,cls='') => `<div class="v4t glow"><div class="v4th">${v4i(ico)}<span>${lab}</span></div><b class="mono ${cls}">${val}</b>${spark||''}</div>`;
const v4hdr = (kick,title,sub,right='') => `<div class="v4ph"><div>${kick?`<small class="v4k">${kick}</small>`:''}<h1>${title}</h1>${sub?`<p>${sub}</p>`:''}</div>${right}</div>`;
const v4when = iso => { const d=new Date(iso), k=dayKey(iso), t=todayKey(); return (k===t?'Hoy':new Intl.DateTimeFormat('es-MX',{timeZone:TZ,weekday:'short',day:'numeric'}).format(d))+' '+new Intl.DateTimeFormat('es-MX',{timeZone:TZ,hour:'2-digit',minute:'2-digit',hour12:false}).format(d); };
const v4lg = g => esc((g.league_name||g.league||'').toUpperCase());
function v4team(t){ return `<div class="v4tm">${badge(t,40)}<b>${esc(t.abbr||t.short||(t.name||'').split(' ').slice(-1)[0])}</b><small>${esc((t.name||'').split(' ').slice(-1)[0])}</small></div>`; }
const v4nm = t => g4sp(t);
function g4sp(t){ const n=(t&&(t.name||t.short))||''; return /\s/.test(n)&&!/^(FC|CF|Real|Club|Atl)/.test(n)&&n.split(' ').length<=3&&(t.abbr||'').length<=4 ? n.split(' ').slice(-1)[0] : (t.short||n); }
function v4short(l,g){ return typeof shortLbl==='function'?shortLbl(l.label||'',g):(l.label||''); }

// ---- tarjeta de juego (Radar / Cartelera)
function v4card(it, compact){
  const g=it.game, l=v4pick(it), st=v4state(it), [s0,s1]=sides(g), sc=(it.pred||{}).score;
  const href=`#/juego/${encodeURIComponent(g.league)}/${encodeURIComponent(g.id)}`;
  const dec=v4dec(l.price);
  const proj=sc&&sc[s0]!=null?`${sc[s0]} - ${sc[s1]}`:'—';
  const ttl=st.k==='ok'?'Pick aprobado':'Lado más probable (no es recomendación)';
  const sg=(it.suggestions||[])[0];
  const sgHtml=sg?`<div class="v4sg"><span class="v4sgk">${v4i('shield')} Favorito (sin valor comprobado)</span><b>${esc(v4short(sg,g))}</b><span class="mono">${v4am(sg.price)}${sg.book?' · '+esc(sg.book):''}</span><span class="mono v4pkc">${v4pc(sg.p_final)}</span>${(sg.why_short&&sg.why_short[1])?`<small class="v4sgw">${esc(sg.why_short[1].t)}</small>`:''}</div>`:'';
  return `<article class="v4g glow ${compact?'cmp':''}"><div class="v4gh"><span>${v4lg(g)} · ${esc(v4when(g.date))}</span><span class="v4b v4b-${st.k}" title="${esc(st.why)}">${st.k==='ok'?v4i('crown'):''}${st.t}</span></div>
    <div class="v4gm">${v4team(g[s0])}<div class="v4pj"><small>Proyección</small><b class="mono">${proj}</b></div>${v4team(g[s1])}</div>
    <div class="v4pk"><div class="v4pl"><small class="${st.k==='ok'?'v4pkc':''}">${ttl}</small><b>${esc(v4short(l,g)||'—')}</b></div>
      <div class="v4c"><small>Probabilidad</small><b class="mono">${v4pc(l.p_final)}</b></div>
      <div class="v4c"><small>Momio</small><b class="mono">${v4am(l.price)}</b><em class="mono">${l.book?esc(l.book):(dec?dec.toFixed(2):'')}</em></div>
      <div class="v4c"><small>EV</small><b class="mono ${l.ev>0?'pos':l.ev<0?'neg':''}">${v4ev(l.price!=null?l.ev:null)}</b></div></div>
    <div class="v4bar"><i style="width:${l.p_final!=null?Math.round(l.p_final*100):0}%"></i></div>
    ${v4whyList(l.why_short, compact?2:3)}
    <div class="v4mvl" data-mv="${esc(g.league+'/'+g.id)}" data-mk="${esc(V4MK[l.market]||'')}" data-sd="${esc(l.side||'')}"></div>
    ${sgHtml}
    <div class="v4gf"><span class="v4why">${st.k==='ok'?'✓ Cumple todos los requisitos':'ⓘ '+esc(st.why)}</span><a class="v4btn" href="${href}">Análisis ${v4i('arrow')}</a></div></article>`;
}
// movimiento de la línea/momio del mercado del pick, en la tarjeta (de /api/movimientos)
async function v4fillMoves(root){
  const els=[...(root||document).querySelectorAll('[data-mv]')]; if(!els.length) return;
  let b; try{ b=await v4get('/api/movimientos',120000); }catch(e){ return; }
  const by={}; (b.games||[]).forEach(x=>{ by[x.league+'/'+x.eid]=x; });
  els.forEach(el=>{ const g=by[el.dataset.mv], m=g&&g.markets[el.dataset.mk]; if(!m){ el.remove(); return; }
    el.innerHTML=v4mvLine(m, el.dataset.sd, g.sport, true); });
}
function v4mvLine(m, side, sport, short){
  const o=m.open, n=m.now, first=m.market==='total'?'over':'home', sd=side||first;
  const pr=x=> sd===first ? x.a : x.b;
  const ln=x=> x.line==null?null:(m.market==='spread'&&sd!==first? -x.line : x.line);
  const fl=v=> v==null?'—':(m.market==='total'?String(v):(v>0?'+':'')+v);
  const lineTxt = m.market==='ml' ? '' : `Línea <b class="mono">${fl(ln(o))}</b> → <b class="mono">${fl(ln(n))}</b> · `;
  const momio = `Momio <b class="mono">${v4am(pr(o))}</b> → <b class="mono">${v4am(pr(n))}</b>`;
  let dir='';
  if(m.to){ const fav = !side || m.to===side;
    const amt = m.d_nv_pp!=null ? ' '+Math.abs(m.d_nv_pp).toFixed(1)+' pp' : (m.d_line ? ' '+Math.abs(m.d_line)+(m.market==='total'?'':' pts') : '');
    dir=`<span class="v4mvd ${side?(fav?'pos':'neg'):''}">${fav?'▲':'▼'} ${side?(fav?'a favor':'en contra'):'hacia '+esc(V4SD[m.to]||m.to)}${amt}</span>`; }
  const tags=short?(m.tags||[]).map(t=>`<i class="v4tg ${t==='FUERTE'?'hot':''}">${esc(t)}</i>`).join(''):'';
  return `${v4i('trend')}<span>${lineTxt}${momio}</span>${dir}${tags}`;
}
const V4SD={home:'local',away:'visita',over:'Over',under:'Under'};
async function v4items(scope='hoy', all=false){ const d=await v4get('/api/picks?scope='+scope); return (d.items||[]).filter(it=>it.game&&it.game.state==='pre'&&(all||it.lean)); }
async function v4nrnm(){ try{ return await v4get('/api/nrnm',120000); }catch(e){ return null; } }
function v4kpis(items, nr){
  const r=(nr&&nr.record)||{}, mn=r.main||{}, D=r.daily||[];
  let cu=0; const cum=D.map(x=>(cu+=x.units||0)); const hits=D.map(x=>x.hit);
  const appr=items.filter(x=>v4state(x).k==='ok').length;
  const bySp={}; items.forEach(x=>{ bySp[x.game.league]=(bySp[x.game.league]||0)+1; });
  return [v4tile('cal','Eventos hoy',String(items.length),v4bars(Object.values(bySp))),
    v4tile('target','Picks aprobados',String(appr),v4bars(items.map(x=>v4state(x).k==='ok'?1:0.08))),
    v4tile('medal','Precisión histórica',mn.n?mn.hit_pct.toFixed(1)+'%':'—',v4spark(hits),mn.hit_pct>=52.4?'pos':''),
    v4tile('coins','ROI verificado',mn.n?v4sg(mn.roi,1,'%'):'—',v4spark(cum),mn.roi>0?'pos':mn.roi<0?'neg':'')].join('');
}

// ---- Inicio
if(typeof viewHome==='function' && !window.__v4home){
  window.__v4home=viewHome;
  viewHome = async function(){
    await window.__v4home();
    const h=document.querySelector('#app .hm-h'); if(h) h.remove();
    const top=document.createElement('div'); top.id='v4home';
    top.innerHTML=`<section class="v4hero glow"><span class="v4mode">● PAPER TRADING</span><div class="v4hx"><h1>Inteligencia<br>deportiva.</h1><p>El dato antes que la intuición.</p><small>MODELO · MERCADO · RIESGO · CALIBRACIÓN</small><a class="v4cta" href="#/partidos">${v4i('bars')} Explorar partidos ›</a></div></section>
      <div class="v4tiles" id="v4k">${v4tile('cal','Eventos hoy','…')}${v4tile('target','Picks aprobados','…')}${v4tile('medal','Precisión histórica','…')}${v4tile('coins','ROI verificado','…')}</div>
      <div class="v4sh"><div><h2>Radar NBA</h2><p>Partidos de hoy con análisis NRNM</p></div><a href="#/partidos/nba">Ver todo ›</a></div><div class="v4car" id="v4car"><div class="skel">Cargando…</div></div>`;
    $app.prepend(top);
    try{
      const [items,nr]=await Promise.all([v4items('hoy'),v4nrnm()]);
      const k=document.getElementById('v4k'); if(k) k.innerHTML=v4kpis(items,nr);
      let nba=items.filter(x=>x.game.league==='nba'); const c=document.getElementById('v4car');
      if(c) c.innerHTML=nba.length?nba.map(x=>v4card(x,true)).join(''):`<div class="card mut">Sin juegos de NBA pendientes hoy.</div>`;
      if(c) v4fillMoves(c);
    }catch(e){ const c=document.getElementById('v4car'); if(c) c.innerHTML=`<div class="card mut">—: ${esc(e.message)}</div>`; }
  };
}

// ---- Partidos (Cartelera deportiva)
const V4SP=[['todos','Todos'],['nba','NBA'],['nfl','NFL'],['futbol','Fútbol'],['tenis','Tenis'],['mlb','MLB'],['nhl','NHL']];
const v4chips = (cur, base) => `<div class="v4chips">${V4SP.map(([k,n])=>`<a class="v4chip ${cur===k?'on':''}" href="${base}/${k}">${k!=='todos'&&typeof spIcon==='function'?spIcon(k):''}${n}</a>`).join('')}</div>`;
const v4spOf = it => it.game.sport==='futbol'||it.game.sport==='tenis' ? it.game.sport : it.game.league;
async function viewPartidos(sp, scope){
  sp=sp||'todos'; scope=scope||'hoy';
  const dayTxt=new Intl.DateTimeFormat('es-MX',{timeZone:TZ,day:'numeric',month:'short',year:'numeric'}).format(scope==='manana'?new Date(Date.now()+864e5):new Date());
  $app.innerHTML=`${v4hdr('','Cartelera deportiva','Análisis, probabilidades y valor por partido.',`<label class="v4date">${v4i('cal')}<select id="v4day"><option value="hoy" ${scope==='hoy'?'selected':''}>Hoy, ${esc(dayTxt)}</option><option value="manana" ${scope==='manana'?'selected':''}>Mañana</option></select></label>`)}
    <span class="v4mode" style="margin-bottom:10px">● PAPER TRADING</span>${v4chips(sp,'#/partidos')}<div class="v4tiles" id="v4k"></div><div id="v4list"><div class="skel">Cargando partidos…</div></div>`;
  document.getElementById('v4day').onchange=e=>{ location.hash=`#/partidos/${sp}/${e.target.value}`; };
  const [items,nr]=await Promise.all([v4items(scope),v4nrnm()]);
  if(!location.hash.startsWith('#/partidos')) return;
  const f=items.filter(x=>sp==='todos'||v4spOf(x)===sp).sort((a,b)=>Date.parse(a.game.date)-Date.parse(b.game.date));
  document.getElementById('v4k').innerHTML=v4kpis(f,nr);
  document.getElementById('v4list').innerHTML=f.length?f.map(x=>v4card(x)).join(''):`<div class="card mut">No hay partidos pendientes con análisis para este filtro.</div>`;
  v4fillMoves(document.getElementById('v4list'));
}

// ---- Picks: 1 pick por juego (CON VALOR primero) + a lo sumo 1 sugerencia segura
async function viewRadar(sp, sort){
  sp=sp||'todos'; sort=sort||V4.sort; V4.sort=sort;
  $app.innerHTML=`${v4hdr('PICK ENGINE','Picks del día','Aprobado = cumple todo. Esperar = falta confirmar algo. Pass = no hay ventaja.','<span class="v4mode">● PAPER TRADING</span>')}
    <div class="v4strict glow">${v4i('shield','big')}<div><b>Cómo leerlo</b><span>Sólo los APROBADOS son recomendación, en la casa y al momio que dice la tarjeta. Que un equipo sea favorito no lo hace buena apuesta.</span></div></div>
    ${v4chips(sp,'#/picks/radar')}<div class="v4sort"><label>Ordenar por: <select id="v4sort"><option value="ev" ${sort==='ev'?'selected':''}>Valor (EV)</option><option value="p" ${sort==='p'?'selected':''}>Probabilidad</option><option value="t" ${sort==='t'?'selected':''}>Hora</option></select></label><a class="v4lnk" href="#/picks/clasica">Vista detallada ›</a></div>
    <div id="v4list"><div class="skel">Cargando…</div></div>`;
  document.getElementById('v4sort').onchange=e=>{ V4.sort=e.target.value; location.hash=`#/picks/radar/${sp}/${e.target.value}`; };
  const items=await v4items('24h'); if(!location.hash.startsWith('#/picks')) return;
  const by=(a,b)=> sort==='p'?((b.lean.p_final||0)-(a.lean.p_final||0)): sort==='t'?(Date.parse(a.game.date)-Date.parse(b.game.date)) : ((b.lean.ev??-999)-(a.lean.ev??-999));
  const f=items.filter(x=>x.lean&&x.lean.price!=null&&(sp==='todos'||v4spOf(x)===sp));
  const val=f.filter(x=>v4state(x).k==='ok').sort(by), inc=f.filter(x=>v4state(x).k!=='ok').sort(by);
  const sec=(t,sub,arr)=>arr.length?`<div class="v4sh"><div><h2>${t} <span class="mono mut">${arr.length}</span></h2><p>${sub}</p></div></div>${arr.map(x=>v4card(x)).join('')}`:'';
  document.getElementById('v4list').innerHTML=(f.length?sec('Aprobados','Cumplen todos los requisitos.',val)+(val.length?'':`<div class="card mut">Ningún pick aprobado ahora mismo. Es normal: el mercado suele estar bien puesto.</div>`)+sec('Esperar o pass','No son recomendación. El lado más probable se registra aparte sólo para medirlo.',inc):`<div class="card mut">Sin juegos con cuota para este filtro.</div>`)+
    `<p class="nb-foot">Probabilidad = Probabilidad oficial NRNM (Pinnacle sin vig ± modelo). Momio = mejor precio entre casas. EV = valor esperado a ese momio. El movimiento compara apertura vs ahora en Pinnacle.</p>`;
  v4fillMoves(document.getElementById('v4list'));
}

// ---- Movimientos de línea y momio (reemplaza Parlay Lab)
const V4MV={only:'todos'};
const V4MKN={ml:'Ganador',spread:'Hándicap',total:'Total'};
function v4mvSpark(m){
  const pts=(m.spark||[]).map(p=> m.market==='ml'||m.d_nv_pp!=null ? (p[1]==null?null:p[1]*100) : p[2]);
  return v4spark(pts, (m.to===(m.market==='total'?'over':'home'))?'up':'dn');
}
function v4mvCard(g){
  const t=new Date((g.start_ts||0)*1000).toISOString(), href=`#/juego/${encodeURIComponent(g.league)}/${encodeURIComponent(g.eid)}`;
  const rows=['ml','spread','total'].filter(k=>g.markets[k]).map(k=>{ const m=g.markets[k];
    const tk=m.tickets||{}, mo=m.money||{}, f1=k==='total'?'over':'home', f2=k==='total'?'under':'away';
    if((m.strength||0)<0.5 && !(m.tags||[]).length){   // sin movimiento relevante: una sola línea
      const n=m.now, ln=k==='ml'?'':(k==='total'?n.line:(n.line>0?'+':'')+n.line)+' · ';
      return `<div class="v4mq"><b>${V4MKN[k]}</b><span class="mono">sin cambios · ${ln}${v4am(n.a)} / ${v4am(n.b)}</span></div>`; }
    const pct=(o,a,b)=>{ const r=(100-(a||0)-(b||0)); return `${a}% / ${b}%`+(k==='ml'&&r>2?` / empate ${r}%`:''); };
    const split=(tk[f1]!=null)?`<small class="mut">Apuestas ${pct(tk,tk[f1],tk[f2])} · Dinero ${mo[f1]!=null?pct(mo,mo[f1],mo[f2]):'—'} (${k==='total'?'O/U':'local/visita'})</small>`:'';
    const best=m.best||{}, bb=[f1,f2].filter(s=>best[s]).map(s=>`${esc(V4SD[s])} <b class="mono">${v4am(best[s].price)}</b> ${esc(best[s].book)}`).join(' · ');
    return `<div class="v4mr"><div class="v4mrh"><b>${V4MKN[k]}</b><span class="mono mut">${esc(m.src)} · ${m.n_points} cambios</span></div>
      <div class="v4mvl">${v4mvLine(m, null, g.sport, true)}</div>${v4mvSpark(m)}${split}${bb?`<small class="mut">Mejor momio: ${bb}</small>`:''}</div>`; }).join('');
  const pk=(g.picks||[]).map(p=>{ const mv=p.move||{}, cl=mv.clv_pp;
    return `<div class="v4mp"><span class="v4b v4b-${p.tier==='valor'?'ok':'wait'} sm">${p.type==='main'?(p.tier==='valor'?'PICK':'INCLINACIÓN'):'SUGERENCIA'}</span><b>${esc(p.label||'')}</b><span class="mono">${v4am(p.odds)}${p.book?' · '+esc(p.book):''}</span>${cl!=null?`<span class="mono ${cl>0?'pos':cl<0?'neg':''}">${cl>0?'▲ a favor':'▼ en contra'} ${Math.abs(cl).toFixed(1)} pp</span>`:(mv.note?`<small class="mut">${esc(mv.note)}</small>`:'')}</div>`; }).join('');
  const tags=(g.tags||[]).map(x=>`<i class="v4tg ${x==='FUERTE'?'hot':''}">${esc(x)}</i>`).join('');
  return `<article class="v4g glow v4mv"><div class="v4gh"><span>${esc((g.league||'').toUpperCase())} · ${esc(v4when(t))}${g.started?' · <b class="live">empezó</b>':''}</span><span>${tags}</span></div>
    <a class="v4mvt" href="${href}"><b>${esc(g.away||'')}</b><i>@</i><b>${esc(g.home||'')}</b></a>${rows}${pk?`<div class="v4mps">${pk}</div>`:''}</article>`;
}
async function viewMovimientos(sp, only){
  sp=sp||'todos'; only=only||V4MV.only; V4MV.only=only;
  $app.innerHTML=`${v4hdr(`${v4i('trend')} MERCADO`,'Movimientos de línea y momio','Apertura → ahora en Pinnacle (la casa sharp). Cuando la línea se mueve fuerte o contra el público, alguien con información está apostando.')}
    ${v4chips(sp,'#/movimientos')}<div class="v4sort"><label>Mostrar: <select id="v4only"><option value="todos" ${only==='todos'?'selected':''}>Todos los juegos</option><option value="fuertes" ${only==='fuertes'?'selected':''}>Sólo movimientos fuertes</option><option value="rlm" ${only==='rlm'?'selected':''}>Sólo RLM</option><option value="picks" ${only==='picks'?'selected':''}>Sólo con pick</option></select></label></div>
    <div class="v4tiles" id="v4k"></div><div id="v4list"><div class="skel">Cargando movimientos…</div></div>`;
  document.getElementById('v4only').onchange=e=>{ V4MV.only=e.target.value; location.hash=`#/movimientos/${sp}/${e.target.value}`; };
  const b=await v4get('/api/movimientos',60000); if(!location.hash.startsWith('#/movimientos')) return;
  const spOf=g=> (g.sport==='futbol'||g.sport==='tenis')?g.sport:g.league;
  let G=(b.games||[]).filter(g=>sp==='todos'||spOf(g)===sp);
  const nStrong=G.filter(g=>g.tags.includes('FUERTE')).length, nRlm=G.filter(g=>g.tags.includes('RLM')).length;
  const pm=G.flatMap(g=>g.picks||[]).map(p=>(p.move||{}).clv_pp).filter(x=>x!=null);
  document.getElementById('v4k').innerHTML=[v4tile('bars','Juegos con datos',String(G.length)),v4tile('trend','Movimientos fuertes',String(nStrong)),v4tile('warn','RLM',String(nRlm)),
    v4tile('target','Picks a favor',pm.length?`${pm.filter(x=>x>0).length}/${pm.length}`:'—','',pm.length&&pm.filter(x=>x>0).length*2>=pm.length?'pos':'')].join('');
  if(only==='fuertes') G=G.filter(g=>g.tags.includes('FUERTE')); else if(only==='rlm') G=G.filter(g=>g.tags.includes('RLM')); else if(only==='picks') G=G.filter(g=>(g.picks||[]).length);
  document.getElementById('v4list').innerHTML=(G.length?G.map(v4mvCard).join(''):`<div class="card mut">Sin movimientos registrados para este filtro todavía. El historial se llena cada vez que se actualiza la app (~15 min).</div>`)+
    `<p class="nb-foot">FUERTE = la prob. sin vig cambió 3 pp o más, o la línea se movió mucho (1.5 pts en NBA/NFL, 0.5 en NHL/MLB/fútbol). RLM = la línea va contra el lado que tiene más apuestas (dinero profesional). NÚMERO CLAVE = en NFL la línea cruzó 3 o 7. «A favor» en tu pick = el precio justo de ahora es mejor que el momio con que se registró (CLV en vivo).</p>`;
}

// ---- Rendimiento
function v4tierRows(t){
  if(!t) return '';
  if(['valor','inclinacion','seguro'].every(k=>!t[k]||!(t[k].total))) return `<div class="nb-rec"><div class="nb-h2">Récord por nivel <a class="more" href="#/record">Historial día por día →</a></div><p class="mut" style="margin:6px 0 0">Empieza a contar con los primeros picks del nuevo sistema (1 por juego: con valor / inclinación / sugerencia segura). Se califican solos con el marcador final.</p></div>`;
  const row=(lab,sub,x)=>{ if(!x) return ''; const n=(x.W||0)+(x.L||0);
    return `<div class="nb-rrow"><div class="nb-rl">${lab}<small>${sub} · ${x.graded||0} calificados, ${x.pending||0} pendientes</small></div>
      <div class="nb-k"><span>G-P</span><b class="mono">${n?`${x.W}-${x.L}${x.P?'-'+x.P:''}`:'—'}</b></div>
      <div class="nb-k"><span>Acierto</span><b class="mono ${x.win_pct>=52.4?'pos':x.win_pct!=null?'neg':''}">${x.win_pct==null?'—':x.win_pct.toFixed(1)+'%'}</b></div>
      <div class="nb-k"><span>Unidades</span><b class="mono ${x.units>0?'pos':x.units<0?'neg':''}">${n?v4sg(x.units,2,'u'):'—'}</b></div>
      <div class="nb-k"><span>ROI</span><b class="mono ${x.roi>0?'pos':x.roi<0?'neg':''}">${x.roi==null?'—':v4sg(x.roi,1,'%')}</b></div>
      <div class="nb-k"><span>CLV</span><b class="mono ${x.clv_avg>0?'pos':x.clv_avg<0?'neg':''}">${x.clv_avg==null?'—':v4sg(x.clv_avg,2,' pp')}</b></div></div>`; };
  return `<div class="nb-rec"><div class="nb-h2">Récord por nivel <a class="more" href="#/record">Historial día por día →</a></div>
    ${row('Picks con valor','los que hay que jugar',t.valor)}${row('Inclinaciones','1 por juego sin valor',t.inclinacion)}${row('Sugerencias seguras','favoritos −120 a −200',t.seguro)}
    <p class="nb-foot">Los picks se califican solos con el marcador final (cada ~15 min). Los niveles empezaron a registrarse el 4-dic-2026; lo anterior está en el récord total.</p></div>`;
}
async function viewRendimiento(){
  $app.innerHTML=`${v4hdr('PERFORMANCE LAB','Rendimiento','Récord real calificado con el marcador final. Paper trading.')}<div class="v4tiles" id="v4k"></div><div id="v4tier"></div><div id="v4perf"><div class="skel">Cargando…</div></div>`;
  const [items,nr,rec]=await Promise.all([v4items('hoy').catch(()=>[]),v4nrnm(),v4get('/api/record?limit=80',120000).catch(()=>null)]); if(!location.hash.startsWith('#/rendimiento')) return;
  document.getElementById('v4k').innerHTML=v4kpis(items,nr);
  document.getElementById('v4tier').innerHTML=v4tierRows(rec&&rec.tiers);
  document.getElementById('v4perf').innerHTML=(nr&&typeof nbRec==='function'?nbRec(nr.record):'<div class="card mut">—</div>')+`<p><a class="v4lnk" href="#/record">Historial día por día ›</a> · <a class="v4lnk" href="#/record/total">Récord completo ›</a></p>`;
}

/* Parlays y tickets se quitaron de la app (pedido del usuario, dic-2026): los botones quedan inertes y ocultos. */
window.tkBtn = () => ''; window.tkAddProp = () => {}; window.tkLoad = () => {};
