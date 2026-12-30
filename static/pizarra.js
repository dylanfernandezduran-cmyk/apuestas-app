/* NRNM «Pizarra» (dic-2026): nueva UI. Sólo se conservan el fondo negro y el logo.
   Listas con líneas finas en vez de tarjetas, números grandes, lima = valor / a favor / ganado, naranja = en contra / perdido.
   Reemplaza las vistas de Picks, Movimientos, Récord y la parte de arriba del detalle del juego. Todo sale de la API real. */
const PZ = {sp:'todos', mv:'fuertes'};
const pzAm = o => o==null||isNaN(o) ? '—' : (o>0?'+':'')+Math.round(o);
const pzPc = (p,d=0) => p==null||isNaN(p) ? '—' : (p*100).toFixed(d)+'%';
const pzSg = (v,d=1,u='') => v==null||isNaN(v) ? '—' : (v>0?'+':v<0?'−':'')+Math.abs(Number(v)).toFixed(d)+u;
const pzDec = o => o>0 ? 1+o/100 : 1+100/(-o);
const pzMaxAm = p => { if(!p) return null; const d=1.02/p; return d>=2 ? Math.round((d-1)*100) : Math.round(-100/(d-1)); };   // peor momio que aún deja EV ≥ +2%
const pzTime = iso => { try{ return new Intl.DateTimeFormat('es-MX',{timeZone:TZ,hour:'2-digit',minute:'2-digit',hour12:false}).format(new Date(iso)); }catch(e){ return ''; } };
const PZ_EMO={nba:'🏀',nfl:'🏈',nhl:'🏒',mlb:'⚾',futbol:'⚽',tenis:'🎾',atp:'🎾',wta:'🎾'};
const pzEmo = lg => { const k=(lg||'').toLowerCase(); return PZ_EMO[k] || (/\.|mex|eng|esp|ita|ger|fra|uefa|usa|fifa|concacaf/.test(k)?'⚽':''); };
const pzLg = g => `<i class="pz-emo" aria-hidden="true">${pzEmo(g.league)}</i>`+esc(((g.league_name||g.league||'')+'').toUpperCase());
const pzTeam = t => esc((t&&(t.short||t.name))||'');
// Pick registrado: TODO sale del registro (mercado, lado, línea, momio, probabilidad y EV de ese mercado).
// Antes se mezclaba con la lectura actual del partido: un hándicap registrado podía mostrar «Gana el partido» y la
// probabilidad del ML (caso Texans −6.5 con 74 %). Si al registro le falta la probabilidad, se muestra «—», nunca otra.
function pzRecLean(rc){ return v4recLean(rc); }
const pzMkName = l => l.market==='ML' ? (l.side==='draw'?'Empate':'Gana el partido') : l.market==='Spread' ? 'Hándicap' : l.market==='Total' ? 'Total' : l.market==='BTTS' ? 'Ambos anotan' : '';
function pzPickName(l, g){
  if(l.market==='ML' && l.side!=='draw' && g && g[l.side]) return pzTeam(g[l.side]);
  return esc(typeof shortLbl==='function' ? shortLbl(l.label||'', g) : (l.label||''));
}
const PZ_SPORTS=[['todos','Todos'],['nba','NBA'],['nfl','NFL'],['futbol','Fútbol'],['nhl','NHL'],['mlb','MLB'],['tenis','Tenis']];
const PZ_SPEMO={todos:'✨',nba:'🏀',nfl:'🏈',futbol:'⚽',nhl:'🏒',mlb:'⚾',tenis:'🎾'};
// fila de deportes (antes un menú escondido en «Todos»)
function pzSportChips(sp, href){
  return `<nav class="pz-sports" aria-label="Deporte">${PZ_SPORTS.map(([k,n])=>`<a href="${href(k)}" class="${k===sp?'on':''}" ${k===sp?'aria-current="true"':''}><i aria-hidden="true">${PZ_SPEMO[k]}</i>${n}</a>`).join('')}</nav>`;
}
const pzSpOf = g => (g.sport==='futbol'||g.sport==='tenis') ? g.sport : g.league;
function pzWhy(w, max){
  if(!w||!w.length) return '';
  return `<ul class="pz-why">${w.slice(0,max).map(x=>`<li class="${esc(x.k)}"><i aria-hidden="true">${x.k==='pos'?'✓':x.k==='neg'?'✕':'·'}</i><span>${esc(x.t)}</span></li>`).join('')}</ul>`;
}

// ---------- Mi banca (sólo en este teléfono)
function pzBank(){ try{ return JSON.parse(localStorage.getItem('nrnm_bank')||'null'); }catch(e){ return null; } }
function pzU(u){ const b=pzBank(); if(!u) return ''; const unit=b&&b.bank>0?b.bank*(b.pct||1)/100:null;
  return `${u}u${unit?` · $${Math.round(u*unit).toLocaleString('es-MX')}`:''}`; }
function pzCount(el, n){ if(!el) return; if(matchMedia('(prefers-reduced-motion: reduce)').matches||n<2){ el.textContent=n; return; }
  let i=0; const t=setInterval(()=>{ i++; el.textContent=i; if(i>=n) clearInterval(t); }, Math.max(30, 500/n)); }
// resultado de ayer arriba de Picks (sin inclinaciones: igual que el récord)
async function pzAyer(day){
  const el=document.getElementById('pzy'); if(!el) return;
  let d; try{ d=await v4get('/api/record/day?date='+day,300000); }catch(e){ return; }
  const rows=((d&&d.picks)||[]).filter(r=>r.tier!=='inclinacion'&&r.status!=='ANULADO');
  const W=rows.filter(r=>r.status==='GANADO').length+.5*rows.filter(r=>r.status==='MEDIO_GANADO').length;
  const L=rows.filter(r=>r.status==='PERDIDO').length+.5*rows.filter(r=>r.status==='MEDIO_PERDIDO').length;
  if(!(W+L)) return;
  const u=rows.reduce((a,r)=>a+(['GANADO','PERDIDO','PUSH','MEDIO_GANADO','MEDIO_PERDIDO'].includes(r.status)&&r.units!=null?r.units:0),0);
  el.className='pz-ayer '+(u>0?'w':u<0?'l':'');
  el.innerHTML=`<span>Ayer</span><b class="m">${W}-${L}</b><b class="m ${u>0?'pos':u<0?'neg':''}">${pzSg(u,1,'u')}</b><i aria-hidden="true">${u>0?'✅':u<0?'❌':'➖'}</i><span class="m">ver ›</span>`;
  el.hidden=false;
}
// ---------- Picks
async function viewRadar(scope, sp){
  scope = (scope==='manana') ? 'manana' : 'hoy'; sp = sp || PZ.sp; PZ.sp = sp;
  const yest = (()=>{ const d=new Date(Date.now()-864e5); return new Intl.DateTimeFormat('en-CA',{timeZone:TZ}).format(d); })();
  $app.innerHTML = `<div class="pz"><section class="pz-hero2" id="pzh"><div class="pz-kick m" id="pzk">&nbsp;</div><h1 class="pz-t" id="pzt">Picks</h1></section><div class="pz-sub m" id="pzs">&nbsp;</div><a class="pz-ayer" id="pzy" href="#/record/dia/${yest}" hidden></a>
    <nav class="pz-tabs" aria-label="Día"><a href="#/record/dia/${yest}">Ayer</a><a href="#/picks/hoy/${sp}" class="${scope==='hoy'?'on':''}">Hoy</a><a href="#/picks/manana/${sp}" class="${scope==='manana'?'on':''}">Mañana</a></nav>
    ${pzSportChips(sp, k=>`#/picks/${scope}/${k}`)}
    <a class="pz-cta" href="#/retos"><b>🎯 Parlay del día · 🪜 Reto escalera</b><span>Armados por el sistema con los picks registrados de hoy ›</span></a>
    <div id="pzl"><div class="skel">Cargando…</div></div></div>`;
  pzAyer(yest);
  let [items, rec] = await Promise.all([v4items(scope, true), v4get('/api/record?limit=80',120000).catch(()=>null)]);   // con los juegos sin modelo (lista de todos los juegos)
  if(!location.hash.startsWith('#/picks')&&location.hash.replace(/^#\/?/,'')!=='') return;
  // el día se decide con la fecha real de los juegos (el archivo puede haberse armado antes de medianoche)
  const dOf = iso => new Intl.DateTimeFormat('en-CA',{timeZone:TZ}).format(new Date(iso));
  const today = dOf(Date.now()), tomorrow = dOf(Date.now()+864e5);
  const priced = a => (a||[]).filter(x=>x.lean&&x.lean.price!=null);
  let rolled=false, day = scope==='manana' ? tomorrow : today, allItems = items||[];
  if(scope==='hoy'){
    let t = priced(items).filter(x=>dOf(x.game.date)===today);
    allItems = (items||[]).filter(x=>dOf(x.game.date)===today);
    if(!t.length){ const tm=await v4items('manana', true).catch(()=>[]); t=priced(tm).filter(x=>dOf(x.game.date)===today);
      if(!allItems.length) allItems=(tm||[]).filter(x=>dOf(x.game.date)===today);
      if(!t.length && priced(tm).length){ t=priced(tm); rolled=true; day=tomorrow; allItems=(tm||[]).filter(x=>dOf(x.game.date)===tomorrow); } }
    items=t;
  }
  const dayTxt = new Intl.DateTimeFormat('es-MX',{timeZone:TZ,weekday:'long',day:'numeric',month:'short'}).format(new Date(Date.parse(day+'T18:00:00Z'))).replace('.','').toUpperCase();
  document.getElementById('pzk').textContent = (day===today?'HOY':day===tomorrow?'MAÑANA':'')+' · '+dayTxt;
  const f = items.filter(x=>x.lean&&x.lean.price!=null && (sp==='todos'||pzSpOf(x.game)===sp));
  const val = f.filter(x=>v4state(x).k==='ok').sort((a,b)=>(b.lean.ev??-99)-(a.lean.ev??-99));
  const inc = f.filter(x=>v4state(x).k!=='ok').sort((a,b)=>Date.parse(a.game.date)-Date.parse(b.game.date));
  // todos los juegos del día (con o sin pick), en orden de hora: lo que dice el sistema de cada uno
  const seenG=new Set();
  const allG = allItems.filter(x=>x&&x.game&&(sp==='todos'||pzSpOf(x.game)===sp)&&!seenG.has(x.game.league+'/'+x.game.id)&&seenG.add(x.game.league+'/'+x.game.id))
                       .sort((a,b)=>Date.parse(a.game.date)-Date.parse(b.game.date));
  const t=document.getElementById('pzt');
  t.innerHTML = val.length ? `<em class="pz-num">${val.length}</em> ${val.length===1?'pick aprobado':'picks aprobados'}` : 'Ningún pick aprobado';
  pzCount(t.querySelector('.pz-num'), val.length);
  const tv = rec && rec.tiers && rec.tiers.valor;
  document.getElementById('pzs').innerHTML = (rolled?'<span class="pos">Ya no quedan juegos hoy</span> · ':'')+`${allG.length} ${allG.length===1?'juego':'juegos'}${tv&&tv.graded?` · con valor <span class="${tv.units>0?'pos':'neg'}">${pzSg(tv.units,1,'u')}</span>${tv.clv_avg!=null?` · CLV <span class="${tv.clv_avg>0?'pos':'neg'}">${pzSg(tv.clv_avg,1)}</span>`:''}`:''}`;
  const row = it => { const g=it.game, s=sides(g), rc=(!it.published&&it.recorded&&it.recorded.tier==='valor')?it.recorded:null;
    // pick ya registrado (cuenta en el récord) cuyo precio cambió: se muestra como se registró, con aviso
    const l = rc ? pzRecLean(rc) : it.lean;
    const pct = l.ev==null?0:Math.max(4,Math.min(100,Math.round(l.ev*15)));
    return `<a class="pz-row" href="#/juego/${encodeURIComponent(g.league)}/${encodeURIComponent(g.id)}">
      <div class="pz-meta m">${pzLg(g)} · ${esc(pzTime(g.date))} · ${pzTeam(g[s[0]]).toUpperCase()} ${isSoc(g)?'VS':'@'} ${pzTeam(g[s[1]]).toUpperCase()}</div>
      <div class="pz-main"><div><div class="pz-pick">${rc?esc(rc.label||''):pzPickName(l,g)}</div><div class="pz-mk">${esc(l.market==='ML'?pzMkName(l):(l.label||''))}</div></div>
        <div class="pz-odds"><b class="m">${pzAm(l.price)}</b><small class="m">${esc((l.book||'').toUpperCase())}</small></div></div>
      <div class="pz-ev"><span class="pz-bar"><i style="width:${pct}%"></i></span><span class="m">EV ${pzSg(l.ev,1,'%')}</span></div>
      <div class="pz-st m">${l.units?`<span class="pos">apuesta ${pzU(l.units)}</span>`:''}<span>prob ${pzPc(l.p_final)}</span>${l.p_final?`<span>máx ${pzAm(pzMaxAm(l.p_final))}</span>`:''}<span data-mv="${esc(g.league+'/'+g.id)}" data-mk="${esc(({ML:'ml',Spread:'spread',Total:'total'})[l.market]||'')}" data-sd="${esc(l.side||'')}"></span></div>
      ${pzWhy(l.why_short,2)}
      
    </a>`; };
  const grow = it => { const g=it.game, l=v4pick(it), s=sides(g), S=v4state(it), st=l&&l.price!=null?S.k:null;
    const live=g.state==='in', fin=g.state==='post';
    const tag = st==='ok' ? `<span class="pz-gtag ok">✅ ${pzPickName(l,g)} <b class="m">${pzAm(l.price)}</b>${l.ev!=null?` <small class="m">EV ${pzSg(l.ev,1,'%')}</small>`:''}</span>`
              : st==='wait' ? `<span class="pz-gtag wt">⏳ Esperar${S.label?': '+esc(typeof shortLbl==='function'?shortLbl(S.label,g):S.label):''}${S.desde?` <b class="m">desde ${Number(S.desde).toFixed(2)}</b>`:''}</span>`
              : (l&&l.price!=null) ? `<span class="pz-gtag">Pass <small>· más probable: ${pzPickName(l,g)}</small></span>`
              : `<span class="pz-gtag mut">Sin cuota todavía</span>`;
    const sc = (live||fin)&&g[s[0]]&&g[s[0]].score!=null ? ` <b class="m">${esc(g[s[0]].score)}-${esc(g[s[1]].score)}</b>` : '';
    return `<a class="pz-g" href="#/juego/${encodeURIComponent(g.league)}/${encodeURIComponent(g.id)}">
      <div class="pz-g-t m">${live?'<span class="neg">● EN VIVO</span>':fin?'FINAL':esc(pzTime(g.date))}<small>${pzLg(g)}</small></div>
      <div class="pz-g-m"><div class="pz-g-n">${esc(pzTeam(g[s[0]]))} ${isSoc(g)?'vs':'@'} ${esc(pzTeam(g[s[1]]))}${sc}</div>${tag}</div><span class="m">›</span></a>`; };
  const lrow = it => { const g=it.game, l=it.lean;
    return `<a class="pz-lean" href="#/juego/${encodeURIComponent(g.league)}/${encodeURIComponent(g.id)}"><span>${pzPickName(l,g)} <small class="m">${pzLg(g)} ${esc(pzTime(g.date))}</small></span><span class="m">${pzAm(l.price)}</span></a>`; };
  // orden elegido por el usuario (se recuerda): hora, valor (EV), probabilidad o movimiento de Pinnacle
  let PZS='hora'; try{ PZS=localStorage.getItem('pz_sort')||'hora'; }catch(e){}
  if(PZS==='ev') allG.sort((a,b)=>((b.lean&&b.lean.ev)??-99)-((a.lean&&a.lean.ev)??-99));
  else if(PZS==='prob') allG.sort((a,b)=>((b.lean&&b.lean.p_final)??-1)-((a.lean&&a.lean.p_final)??-1));
  else if(PZS==='mov'){ const mv=await v4get('/api/movimientos',300000).catch(()=>null); const big={};
    ((mv&&mv.games)||[]).forEach(x=>{ big[x.league+'/'+x.eid]=x.biggest_pp||0; });
    allG.sort((a,b)=>(big[b.game.league+'/'+b.game.id]||0)-(big[a.game.league+'/'+a.game.id]||0)); }
  const sortBar=`<div class="pills pz-sort">${[['hora','🕒 Hora'],['ev','💰 Valor'],['prob','🎯 Probabilidad'],['mov','📈 Movimiento']].map(([k,t])=>`<a class="pill ${PZS===k?'on':''}" href="javascript:void 0" data-sort="${k}">${t}</a>`).join('')}</div>`;
  document.getElementById('pzl').innerHTML =
    (allG.length ? `<div class="pz-sec"><span>📅 Todos los juegos ${day===tomorrow?'de mañana':'de hoy'}</span><span class="m">${allG.length} ${allG.length===1?'JUEGO':'JUEGOS'}</span></div>
      ${sortBar}${allG.map(grow).join('')}<p class="pz-foot">✅ Aprobado: cumple todo. ⏳ Esperar: falta confirmar algo antes del inicio. Pass: no hay ventaja; que un lado sea el más probable no lo hace buena apuesta.</p>` : '') +
    (val.length ? `<div class="pz-sec"><span>✅ Picks aprobados</span><span class="m">${val.length}</span></div>`+val.map(row).join('') : (allG.length?'':`<div class="pz-empty">Ningún pick aprobado ahora mismo. Es normal: casi siempre el mercado está bien puesto.</div>`)) +
    `<div id="pzrev"></div><div id="pzprops"></div><div id="pzextra"></div><div id="pzmas"></div>` +


    `<a class="pz-cta" href="#/alertas"><b>🔔 Alertas al celular</b><span>Que te avise en cuanto aparezca un pick aprobado, antes de que se mueva el precio ›</span></a>`;
  document.querySelectorAll('.pz-sort [data-sort]').forEach(a=>a.onclick=()=>{ try{ localStorage.setItem('pz_sort',a.dataset.sort); }catch(e){} viewRadar(scope, sp); });
  pzFillMoves(document.getElementById('pzl'));
  pzProps(document.getElementById('pzprops'), sp, day);
  pzRevision(document.getElementById('pzrev'), sp);
  pzExtraList(document.getElementById('pzextra'), sp, day);
  if(sp==='todos'||sp==='futbol') pzMasList(document.getElementById('pzmas'), day);
}
// ---------- Props de jugador con valor (DraftKings vs Pinnacle sin vig + modelo por jugador)
const PZ_SIDE = s => s==='over'?'Más de':'Menos de';
function pzPropRow(p){
  const h=p.hit10||{};
  return `<a class="pz-row" href="#/prop/${encodeURIComponent(p.league)}/${encodeURIComponent(p.eid)}/${encodeURIComponent(p.aid)}/${encodeURIComponent(p.key)}">
    <div class="pz-meta m">${esc((p.league||'').toUpperCase())} · ${esc(pzTime(new Date((p.start_ts||0)*1000).toISOString()))} · ${esc((p.team||'').toUpperCase())} · PROP</div>
    <div class="pz-main"><div><div class="pz-pick">${esc(p.player)}</div><div class="pz-mk">${PZ_SIDE(p.side)} ${p.line} ${esc((p.label||'').toLowerCase())}</div></div>
      <div class="pz-odds"><b class="m">${pzAm(p.price)}</b><small class="m">${esc((p.book||'').toUpperCase())}</small></div></div>
    <div class="pz-st m"><span class="pos">apuesta ${pzU(p.units)}</span><span>EV ${pzSg(p.ev,1,'%')}</span><span>Pinnacle ${pzPc(p.p_pin)}</span><span>modelo ${pzPc(p.p_model)}</span>${p.mu!=null?`<span>proyección ${Number(p.mu).toFixed(1)}</span>`:''}</div>${p.calidad&&typeof aliChip==='function'?`<div class="ali-c">${aliChip(p.calidad)}</div>`:''}
  </a>`;
}
const pzDayOf = ts => new Intl.DateTimeFormat('en-CA',{timeZone:TZ}).format(new Date(ts*1000));
async function pzProps(el, sp, day){
  if(!el) return; let b; try{ b=await v4get('/api/props_valor',120000); }catch(e){ return; }
  const map={nba:'nba',nhl:'nhl',nfl:'nfl'};
  const rows=(b.picks||[]).filter(p=>p.start_ts*1000>Date.now()-3*3600e3 && (!day||pzDayOf(p.start_ts)===day) && (sp==='todos'||map[p.league]===sp));
  const s=b.summary||{};
  el.innerHTML = rows.length || s.n ? `<div class="pz-sec"><span>🎯 Props con valor</span><span class="m">${s.n?`${s.w}-${s.l} · <span class="${s.units_staked>0?'pos':'neg'}">${pzSg(s.units_staked,1,'u')}</span>`:'RÉCORD NUEVO'}</span></div>${rows.length?rows.map(pzPropRow).join(''):'<div class="pz-empty">Sin props con valor ahora. Se buscan en NBA, NHL y NFL cada pocos minutos.</div>'}` : '';
}

async function pzExtraList(el, sp, day){
  if(!el) return; let b; try{ b=await v4get('/api/mercados',120000); }catch(e){ return; }
  const spOf=l=>({nba:'nba',nfl:'nfl',nhl:'nhl',mlb:'mlb'})[l]||'futbol';
  const rows=(b.picks||[]).filter(p=>(!day||pzDayOf(p.start_ts)===day)&&(sp==='todos'||spOf(p.league)===sp)&&p.estado!=='INVALIDADO'&&p.estado!=='PASS'), s=b.summary||{};
  if(!rows.length&&!s.n) return;
  el.innerHTML=`<div class="pz-sec"><span>📊 Otros mercados con valor</span><span class="m">${s.n?`${s.w}-${s.l} · <span class="${s.units_staked>0?'pos':'neg'}">${pzSg(s.units_staked,1,'u')}</span>`:'RÉCORD NUEVO'}</span></div>`+
   (rows.length?rows.map(p=>`<a class="pz-row" href="#/juego/${encodeURIComponent(p.league)}/${encodeURIComponent(p.eid)}"><div class="pz-meta m">${esc((p.league||'').toUpperCase())} · ${esc(pzTime(new Date(p.start_ts*1000).toISOString()))} · ${esc(p.away)} @ ${esc(p.home)}</div>
     <div class="pz-main"><div><div class="pz-pick">${esc(p.label)}</div></div><div class="pz-odds"><b class="m">${pzAm(p.price)}</b><small class="m">${esc((p.book||'').toUpperCase())}</small></div></div>
     <div class="pz-st m"><span class="pos">apuesta ${pzU(p.units)}</span><span>EV ${pzSg(p.ev,1,'%')}</span><span>justo ${pzPc(p.p_fair)}</span>${p.estado==='ESPERAR'?'<span class="amb">esperar: confirma la cuota</span>':''}</div></a>`).join(''):'<div class="pz-empty">Ninguno ahora.</div>');
}

// ---------- Alertas de línea (STEAM / RLM / casa rezagada) dentro de Movimientos
function pzAlertLbl(it, g){
  const m=String(it.market||'').toLowerCase(), sd=it.side, tm=sd==='home'||sd==='away'?pzTeam((g||{})[sd]):'';
  if(m.startsWith('total')) return `Total · ${sd==='over'?'Más':'Menos'}`;
  if(m==='sspread') return `Hándicap de sets · ${tm||esc(sd||'')}`;
  if(m.startsWith('spread')) return `Hándicap · ${tm||esc(sd||'')}`;
  if(m==='ml'||m.startsWith('money')) return sd==='draw'?'Empate':`Gana ${tm||esc(sd||'')}`;
  return esc(`${it.market||''} ${sd||''}`);
}
async function pzAlertsList(el, sp, f){
  f=f||PZ.al||'todas'; PZ.al=f;
  let d; try{ d=await v4get('/api/lineas?hours=36',60000); }catch(e){ el.innerHTML='<div class="pz-empty">No se pudo cargar.</div>'; return; }
  const all=[]; (d.items||[]).forEach(it=>(it.alerts||[]).forEach(a=>all.push(Object.assign({league:it.league,eid:it.eid,game:it.game},a))));
  const has=(x,k)=>(x.tags||[]).some(t=>String(t).toUpperCase().includes(k));
  const rows=all.filter(x=>x.game&&x.game.home&&x.game.away).filter(x=>(sp==='todos'||(x.game&&pzSpOf(x.game)===sp)) && (f==='todas'||(f==='steam'&&has(x,'STEAM'))||(f==='rlm'&&has(x,'RLM'))||(f==='rez'&&has(x,'REZAGADA'))));
  const pill=(k,n)=>`<button type="button" class="pz-chip ${f===k?'on':''}" data-f="${k}">${n}</button>`;
  el.innerHTML=`<div class="pz-pills">${pill('todas','Todas')}${pill('steam','🔥 Steam')}${pill('rlm','↩︎ RLM')}${pill('rez','🐢 Casa rezagada')}</div>
    <p class="pz-foot">Movimientos de 3 pp o más en las últimas ${d.hours||36} h. STEAM = varias casas se mueven juntas y rápido. RLM = la línea va contra el lado con más apuestas. Casa rezagada = una casa todavía no se movió: ahí queda el precio viejo.</p>`+
    (rows.length?rows.map(it=>{ const g=it.game||{}, isLine=/spread|total/i.test(it.market||'')&&it.open_line!=null&&it.now_line!=null;
      const from=isLine?String(it.open_line):pzAm(it.open_odds), to=isLine?String(it.now_line):pzAm(it.now_odds);
      const chg=isLine&&it.line_delta?pzSg(it.line_delta,1,' pts'):(it.pp!=null?pzSg(it.pp,1,' pp'):'');
      const lag=it.laggards&&it.laggards[0];
      return `<a class="pz-row" href="#/juego/${encodeURIComponent(it.league)}/${encodeURIComponent(it.eid)}">
        <div class="pz-meta m">${pzLg(g.league?g:{league:it.league})} · ${pzTeam(g.away)} @ ${pzTeam(g.home)}</div>
        <div class="pz-main"><div><div class="pz-pick">${pzAlertLbl(it, g)}</div><div class="pz-mk">${(it.tags||[]).map(t=>`<span class="pz-chip">${esc(t)}</span>`).join(' ')}</div></div>
          <div class="pz-odds"><b class="m">${esc(to)}</b><small class="m">desde ${esc(from)}</small></div></div>
        <div class="pz-st m"><span>${esc(chg)}</span>${it.books?`<span>${it.books} ${it.books===1?'casa':'casas'}</span>`:''}${it.pct_tickets!=null?`<span>${it.pct_tickets}% tickets</span>`:''}${lag?`<span class="pos">aún ${pzAm(lag.odds)} en ${esc(lag.book)}</span>`:''}</div></a>`; }).join('')
      :'<div class="pz-empty">Sin movimientos fuertes con ese filtro.</div>');
  el.querySelectorAll('[data-f]').forEach(b=>b.onclick=()=>pzAlertsList(el, sp, b.dataset.f));
}

// ---------- Avisos (campana): lo de hoy con su estado del contrato central. La campana sólo cuenta lo aprobado (ok)
async function pzInbox(){
  const [items, pv, mx, rt]=await Promise.all([v4items('hoy').catch(()=>[]), v4get('/api/props_valor',120000).catch(()=>null), v4get('/api/mercados',120000).catch(()=>null), v4get('/api/retos',120000).catch(()=>null)]);
  const out=[];
  (items||[]).filter(x=>x.lean&&x.lean.price!=null&&v4state(x).k==='ok').map(x=>Object.assign({},x,{lean:v4pick(x)})).forEach(x=>out.push({ok:1, k:'p:'+x.game.league+'/'+x.game.id+'/'+x.lean.label, ic:'🔥', t:'Pick aprobado', b:`${x.lean.label} ${pzAm(x.lean.price)} · EV ${pzSg(x.lean.ev,1,'%')} · ${pzU(x.lean.units||1)}`, h:`#/juego/${encodeURIComponent(x.game.league)}/${encodeURIComponent(x.game.id)}`, ts:Date.parse(x.game.date)}));
  ((pv&&pv.picks)||[]).forEach(p=>{ const q=(p.calidad||{}).estado, no=q==='pendiente'||q==='sin_valor'; out.push({ok:no?0:1, k:'pr:'+p.id, ic:'🎯', t:q==='pendiente'?'Prop en espera':q==='sin_valor'?'Prop que ya no tiene valor':'Prop con valor', b:`${p.player} ${p.side==='over'?'más':'menos'} de ${p.line} ${(p.label||'').toLowerCase()} ${pzAm(p.price)}${no?'':' · '+pzU(p.units)}`, h:`#/juego/${encodeURIComponent(p.league)}/${encodeURIComponent(p.eid)}`, ts:p.start_ts*1000}); });
  ((mx&&mx.picks)||[]).filter(p=>p.estado==='APROBADO'||p.estado==='ESPERAR').forEach(p=>out.push({ok:p.estado==='APROBADO'?1:0, k:'x:'+p.id, ic:'📊', t:p.estado==='APROBADO'?'Otro mercado aprobado':'Otro mercado en espera', b:p.estado==='APROBADO'?`${p.label} ${pzAm(p.price)} en ${p.book} · ${pzU(p.units)}`:`${p.label} ${pzAm(p.price)} en ${p.book}. Todavía no es recomendación: ${p.motivo||'falta confirmar algo'}.`, h:`#/juego/${encodeURIComponent(p.league)}/${encodeURIComponent(p.eid)}`, ts:p.start_ts*1000}));
  (((rt&&rt.parlays)||{}).today||[]).forEach(p=>out.push({k:'pa:'+p.day+p.kind, ic:'🎯', t:p.kind==='valor'?'Parlay del día con valor':'Parlay del día seguro', b:`${p.legs.length} patas · momio ${Number(p.dec).toFixed(2)} · prob ${pzPc(p.p)}`, h:'#/retos', ts:(p.first_ts||0)*1000}));
  const st=(rt&&rt.escalera&&rt.escalera.steps)||[]; const last=st[st.length-1];
  if(last&&last.status==='PENDIENTE') out.push({k:'es:'+last.id, ic:'🪜', t:`Escalón ${last.step} del reto`, b:`${last.label} ${pzAm(last.odds)} · en juego $${Math.round(last.bank_before)}`, h:'#/retos', ts:(last.start_ts||0)*1000});
  return out.filter(x=>!x.ts||x.ts>Date.now()).sort((a,b)=>(a.ts||0)-(b.ts||0));
}
function pzWhen(ts){ const d=new Intl.DateTimeFormat('en-CA',{timeZone:TZ}), t=d.format(new Date(ts)), today=d.format(new Date()), tm=d.format(new Date(Date.now()+864e5));
  return (t===today?'HOY ':t===tm?'MAÑANA ':new Intl.DateTimeFormat('es-MX',{timeZone:TZ,weekday:'short',day:'numeric'}).format(new Date(ts)).toUpperCase()+' ')+esc(pzTime(new Date(ts).toISOString())); }
function pzSeen(){ try{ return JSON.parse(localStorage.getItem('nrnm_inbox')||'{}'); }catch(e){ return {}; } }
async function pzBellDot(){
  try{ const it=await pzInbox(), seen=pzSeen(), n=it.filter(x=>x.ok&&!seen[x.k]).length;
    const b=document.querySelector('.v4hb[data-bell]'); if(!b) return; let d=b.querySelector('.pz-badge');
    if(n){ if(!d){ d=document.createElement('span'); d.className='pz-badge'; b.appendChild(d); } d.textContent=n>9?'9+':n; } else if(d) d.remove();
  }catch(e){}
}
async function viewAvisos(){
  $app.innerHTML=`<div class="pz"><header class="pz-ph"><h1>Avisos</h1><p>Lo de hoy con su estado, en orden de hora. La campana sólo cuenta lo que ya está aprobado.</p></header><div id="pzl"><div class="skel">Cargando…</div></div></div>`;
  const it=await pzInbox(); if(!location.hash.startsWith('#/avisos')) return;
  const seen=pzSeen();
  document.getElementById('pzl').innerHTML=(it.length?it.map(x=>`<a class="pz-row pz-ib ${seen[x.k]?'':'new'}" href="${x.h}"><div class="pz-meta m">${x.ts?pzWhen(x.ts):''}${seen[x.k]?'':' · NUEVO'}</div><div class="pz-ibr"><i aria-hidden="true">${x.ic}</i><div><b>${esc(x.t)}</b><span>${esc(x.b)}</span></div></div></a>`).join('')
    :'<div class="pz-empty">Nada aprobado ni en espera por ahora. Cuando algo se apruebe, la campana se marca.</div>')+
    `<a class="pz-cta" href="#/alertas"><b>🔔 Recibirlos en tu celular</b><span>Aviso al instante con ntfy, aunque no tengas la app abierta ›</span></a>`;
  it.forEach(x=>{ seen[x.k]=1; }); try{ localStorage.setItem('nrnm_inbox', JSON.stringify(seen)); }catch(e){}
  pzBellDot();
}

// ---------- Mi banca (ícono de persona)
function viewCuenta(){
  const b=pzBank()||{bank:'',pct:1};
  $app.innerHTML=`<div class="pz"><header class="pz-ph"><h1>Mi banca</h1><p>Pon cuánto dinero tienes para apostar y la app te dice cuánto meterle a cada pick, en pesos. Se guarda sólo en este teléfono.</p></header>
    <section class="pz-ap"><label class="pz-fld"><span>Banca total</span><div><b>$</b><input id="bk" type="number" inputmode="decimal" min="0" step="100" value="${b.bank||''}" placeholder="5000"></div></label>
      <label class="pz-fld"><span>1 unidad = % de tu banca</span><div><input id="bp" type="number" inputmode="decimal" min="0.25" max="5" step="0.25" value="${b.pct||1}"><b>%</b></div></label>
      <div class="pz-3 m"><div><small>1 UNIDAD</small><b id="bu">—</b></div><div><small>PICK DE 2U</small><b id="b2">—</b></div><div><small>MÁX. AL DÍA (8U)</small><b id="b8">—</b></div></div>
      <button class="pz-btn" id="bsave">Guardar</button></section>
    <p class="pz-foot">Recomendado: 1 unidad = 1% de la banca. Así una mala racha de 10 picks no te quita más del 10-15%.</p>
    <div class="gx gx-more-hub"><div class="gx-gt">Para apostar</div><div class="gx-tiles"><a class="gx-tile v" href="#/escaner"><i>🔎</i><b>Escáner</b><small>Todos los mercados, con filtros</small></a><a class="gx-tile g" href="#/precios"><i>💲</i><b>Mejores precios</b><small>Casa por casa</small></a><a class="gx-tile a" href="#/retos"><i>🎯</i><b>Retos</b><small>Parlay y escalera</small></a><a class="gx-tile b" href="#/sistemas"><i>📐</i><b>Sistemas</b><small>NFL y fútbol</small></a><a class="gx-tile v" href="#/ia"><i>🤖</i><b>Pregúntale a la IA</b><small>Dudas rápidas</small></a></div><div class="gx-gt">Para revisar</div><div class="gx-tiles"><a class="gx-tile v" href="#/confianza"><i>🧭</i><b>Calidad de evidencia</b><small>No filtra picks</small></a><a class="gx-tile r" href="#/errores"><i>🔬</i><b>Errores</b><small>Por qué se perdió</small></a><a class="gx-tile b" href="#/fuentes"><i>📡</i><b>Fuentes</b><small>Datos y APIs</small></a></div><div class="gx-gt">Ajustes</div><div class="gx-tiles"><a class="gx-tile a" href="#/alertas"><i>🔔</i><b>Avisos</b><small>En tu celular</small></a><a class="gx-tile g" href="#/info"><i>📘</i><b>Cómo funciona</b><small>NRNM explicado</small></a></div></div></div>`;
  const upd=()=>{ const bk=+document.getElementById('bk').value||0, pc=+document.getElementById('bp').value||1, u=bk*pc/100, f=v=>bk?'$'+Math.round(v).toLocaleString('es-MX'):'—';
    document.getElementById('bu').textContent=f(u); document.getElementById('b2').textContent=f(2*u); document.getElementById('b8').textContent=f(8*u); };
  ['bk','bp'].forEach(i=>document.getElementById(i).oninput=upd); upd();
  document.getElementById('bsave').onclick=()=>{ const bk=+document.getElementById('bk').value||0, pc=Math.min(5,Math.max(.25,+document.getElementById('bp').value||1));
    try{ localStorage.setItem('nrnm_bank', JSON.stringify({bank:bk,pct:pc})); }catch(e){}
    const x=document.getElementById('bsave'); x.textContent='Guardado ✓'; setTimeout(()=>{ x.textContent='Guardar'; },1500); };
}

// ---------- Retos: parlay del día y reto escalera
async function viewRetos(){
  $app.innerHTML=`<div class="pz"><header class="pz-ph"><h1>Retos</h1><p>Armados solos con los picks que el sistema ya registró. Nada se escoge a mano.</p></header><div id="pzl"><div class="skel">Cargando…</div></div></div>`;
  let b; try{ b=await v4get('/api/retos',60000); }catch(e){ b=null; }
  if(!location.hash.startsWith('#/retos')) return;
  const el=document.getElementById('pzl'); if(!b){ el.innerHTML='<div class="pz-empty">No se pudo cargar.</div>'; return; }
  const GR={GANADO:['✅','pos'],PERDIDO:['❌','neg'],PUSH:['➖',''],ANULADO:['–','mut'],MEDIO_GANADO:['½','pos'],MEDIO_PERDIDO:['½','neg'],PENDIENTE:['⏳','mut']};
  const P=b.parlays||{}, E=b.escalera||{}, run=E.run;
  const parlay=pr=>{ const st=GR[pr.status]||GR.PENDIENTE;
    return `<section class="pz-ap"><div class="pz-k m ${pr.kind==='valor'?'pos':''}">${pr.kind==='valor'?'PARLAY CON VALOR':'PARLAY SEGURO'} · <span class="${st[1]}">${esc(pr.status)}</span></div>
      ${pr.legs.map(l=>{ const g=GR[l.status]||GR.PENDIENTE; return `<div class="pz-h1"><span class="m ${g[1]}">${g[0]}</span><div><b>${esc(l.label)}</b><small class="m">${esc((l.league||'').toUpperCase())} · ${esc(l.away||'')} @ ${esc(l.home||'')}</small></div><div class="m" style="text-align:right">${pzAm(l.odds)}<small>${pzPc(l.p)}</small></div></div>`; }).join('')}
      <div class="pz-3 m"><div><small>MOMIO</small><b>${Number(pr.dec).toFixed(2)}</b></div><div><small>PROB</small><b>${pzPc(pr.p)}</b></div><div><small>EV</small><b class="${pr.ev>0?'pos':'neg'}">${pzSg(pr.ev,1,'%')}</b></div></div>
      <p class="pz-foot">$100 pagan $${Math.round(100*pr.dec)}. Apuesta poco: aunque tenga valor, gana ${pzPc(pr.p)} de las veces.</p></section>`; };
  const steps=(E.steps||[]);
  const goal=run?run.goal:1000, bank=run?run.bank:100, pct=Math.max(2,Math.min(100,Math.round(100*Math.log(bank/100)/Math.log(goal/100))));
  el.innerHTML=`
    <div class="pz-sec"><span>🎯 Parlay del día</span><span class="m">VALOR ${((P.record||{}).valor||{}).w||0}-${((P.record||{}).valor||{}).l||0} · SEGURO ${((P.record||{}).seguro||{}).w||0}-${((P.record||{}).seguro||{}).l||0}</span></div>
    ${(P.today||[]).length?P.today.map(parlay).join(''):'<div class="pz-empty">Se arma a mediodía (o 3 h antes del primer juego) cuando hay al menos 2 picks de juegos distintos.</div>'}
    ${(P.recent||[]).length?`<div class="pz-sec"><span>Parlays anteriores</span><span class="m">${(P.recent||[]).filter(x=>x.status==='GANADO').length} GANADOS</span></div>
      ${P.recent.map(pr=>{ const st=GR[pr.status]||GR.PENDIENTE; const dd=new Date(pr.day+'T12:00:00Z').toLocaleDateString('es-MX',{weekday:'short',day:'numeric',month:'short'});
        return `<details class="pz-ph2"><summary class="pz-h1"><span class="m ${st[1]}">${st[0]}</span><div><b>${pr.kind==='valor'?'Con valor':'Seguro'} · ${esc(dd)}</b><small class="m">${pr.legs.length} patas · momio ${Number(pr.dec).toFixed(2)}</small></div><div class="m" style="text-align:right"><span class="${pr.result_u>0?'pos':pr.result_u<0?'neg':''}">${pr.result_u==null?'—':pzSg(pr.result_u,2,'u')}</span><small>$100 → ${pr.status==='GANADO'?'$'+Math.round(100*pr.dec):'$0'}</small></div></summary>
          ${pr.legs.map(l=>{ const g=GR[l.status]||GR.PENDIENTE; return `<div class="pz-tr"><span>${g[0]} ${esc(l.label)} <small class="m">${esc((l.league||'').toUpperCase())}</small></span><span class="m">${pzAm(l.odds)}</span></div>`; }).join('')}</details>`; }).join('')}`:''}
    <div class="pz-sec"><span>🪜 Reto escalera</span><span class="m">${(E.history||{}).completed||0} COMPLETADOS DE ${(E.history||{}).runs||0}</span></div>
    <section class="pz-big"><small class="m">ESCALÓN ${steps.length||0} · META $${goal}</small><b class="m ${bank>100?'pos':''}">$${Math.round(bank)}</b>
      <div class="pz-ladder"><i style="width:${pct}%"></i></div>
      <p class="pz-foot">Empieza con $100 y cada escalón apuesta todo al pick más probable del día (momio -250 a -120). Si pierde, vuelve a $100. Récord máximo: $${Math.round((E.history||{}).best||100)}.</p></section>
    ${steps.slice().reverse().map(s=>{ const g=GR[s.status]||GR.PENDIENTE; return `<div class="pz-h1"><span class="m ${g[1]}">${g[0]}</span><div><b>${s.step}. ${esc(s.label)}</b><small class="m">${esc((s.league||'').toUpperCase())} · ${pzAm(s.odds)} · prob ${pzPc(s.p)}</small></div><div class="m" style="text-align:right">$${Math.round(s.bank_before)}<small>${s.bank_after!=null?'→ $'+Math.round(s.bank_after):'en juego'}</small></div></div>`; }).join('')||'<div class="pz-empty">El primer escalón se escoge en cuanto haya un pick que cumpla.</div>'}
    ${((E.history||{}).past||[]).length?`<div class="pz-sec"><span>Escaleras anteriores</span><span class="m">${(E.history||{}).completed||0} COMPLETADAS</span></div>
      ${E.history.past.map(r=>`<div class="pz-h1"><span class="m ${r.status==='COMPLETADO'?'pos':'neg'}">${r.status==='COMPLETADO'?'🏆':'❌'}</span><div><b>Escalera #${r.id}</b><small class="m">${new Date(r.started*1000).toLocaleDateString('es-MX',{day:'numeric',month:'short'})} · ${r.status==='COMPLETADO'?'llegó a la meta':'se cayó'}</small></div><div class="m" style="text-align:right">máx $${Math.round(r.best||100)}</div></div>`).join('')}`:''}`;
}

// ---------- Alertas
async function viewAlertas(){
  const topic=(window.NRNM_NTFY||'nrnm-59fff7981e');
  const ok = 'Notification' in window;
  $app.innerHTML=`<div class="pz"><header class="pz-ph"><h1>Alertas</h1><p>Lo más valioso de un pick es el precio. Si te llega el aviso al momento, apuestas antes de que la línea se mueva.</p></header>
    <div class="pz-sec"><span>En tu celular (recomendado)</span></div>
    <ol class="pz-steps"><li>Instala la app gratis <b>ntfy</b> (App Store / Google Play).</li><li>Toca <b>+</b> y suscríbete al tema <b class="m pos">${esc(topic)}</b>.</li><li>Listo: cada pick con valor y cada prop con valor te llega como notificación, con el momio y cuántas unidades apostar.</li></ol>
    <button class="pz-btn" id="pzcopy">Copiar tema</button>
    <div class="pz-sec"><span>Mientras la app está abierta</span></div>
    <p class="pz-foot">${ok?'También puede avisarte esta app cuando aparezca un pick nuevo (sólo si la tienes abierta o en segundo plano).':'Tu navegador no permite notificaciones de esta app; usa ntfy.'}</p>
    ${ok?`<button class="pz-btn" id="pznot">${Notification.permission==='granted'?'Notificaciones activadas ✓':'Activar notificaciones'}</button>`:''}</div>`;
  const c=document.getElementById('pzcopy'); if(c) c.onclick=async()=>{ let ok=true; try{ await navigator.clipboard.writeText(topic); }catch(e){ const a=document.createElement('textarea'); a.value=topic; a.style.cssText='position:fixed;opacity:0'; document.body.appendChild(a); a.select(); try{ ok=document.execCommand('copy'); }catch(z){ ok=false; } a.remove(); } c.textContent=ok?'Copiado ✓':'No se pudo copiar: selecciónalo arriba'; };
  const n=document.getElementById('pznot'); if(n) n.onclick=async()=>{ try{ const r=await Notification.requestPermission(); n.textContent=r==='granted'?'Notificaciones activadas ✓':'Permiso negado'; try{ localStorage.setItem('nrnm_notif', r==='granted'?'1':'0'); }catch(e){} }catch(e){} };
}
// aviso local al detectar picks con valor nuevos (lo llama el auto-refresh)
async function pzNotifyNew(){
  try{
    if(!('Notification' in window) || Notification.permission!=='granted') return;
    const items=await v4items('hoy'); let seen={}; try{ seen=JSON.parse(localStorage.getItem('nrnm_seen')||'{}'); }catch(e){}
    const fresh=items.filter(x=>x.lean&&x.lean.price!=null&&v4state(x).k==='ok').map(x=>Object.assign({},x,{lean:v4pick(x)})).filter(x=>!seen[x.game.league+'/'+x.game.id+'/'+x.lean.label]);
    fresh.slice(0,3).forEach(x=>{ const l=x.lean; try{ new Notification('Pick aprobado', {body:`${l.label} ${pzAm(l.price)} · EV ${pzSg(l.ev,1,'%')} · ${l.units||1}u`, icon:'static/brand/icons/icon-192.png'}); }catch(e){} });
    items.forEach(x=>{ if(x.lean) seen[x.game.league+'/'+x.game.id+'/'+x.lean.label]=1; });
    localStorage.setItem('nrnm_seen', JSON.stringify(seen));
  }catch(e){}
}

async function pzFillMoves(root){
  const els=[...root.querySelectorAll('[data-mv]')]; if(!els.length) return;
  let b; try{ b=await v4get('/api/movimientos',120000); }catch(e){ return; }
  const by={}; (b.games||[]).forEach(x=>{ by[x.league+'/'+x.eid]=x; });
  els.forEach(el=>{ const g=by[el.dataset.mv], m=g&&g.markets[el.dataset.mk]; if(!m||!m.to){ el.remove(); return; }
    const fav=m.to===el.dataset.sd; el.className=fav?'pos':'neg'; el.textContent=fav?'↑ a favor':'↓ en contra'; });
}
if(typeof viewHome==='function') viewHome = async function(){ setNav('picks'); return viewRadar('hoy'); };

// ---------- Movimientos
function pzBest(g){ return ['ml','spread','total'].map(k=>g.markets[k]).filter(Boolean).sort((a,b)=>(b.strength||0)-(a.strength||0))[0]; }
function pzMkLabel(m, g){
  const sd = m.to || (m.market==='total'?'over':'home');
  if(m.market==='total') return `TOTAL ${m.now.line!=null?m.now.line:''} · ${sd==='over'?'OVER':'UNDER'}`;
  const tm = g[sd] || (sd==='home'?g.home:g.away);
  return `${m.market==='ml'?'GANADOR':'HÁNDICAP'} · ${esc(String(tm||'').toUpperCase())}`;
}
function pzMvFrom(m, side){
  const first=m.market==='total'?'over':'home', sd=side||m.to||first;
  const pr=x=> sd===first?x.a:x.b, ln=x=> x.line==null?null:(m.market==='spread'&&sd!==first?-x.line:x.line);
  if(m.market==='ml'||!m.d_line) return [pzAm(pr(m.open)), pzAm(pr(m.now))];
  const f=v=> m.market==='total'?String(v):(v>0?'+':'')+v;
  return [f(ln(m.open)), f(ln(m.now))];
}
async function viewMovimientos(sp, only){
  sp=sp||'todos'; only=only||PZ.mv; PZ.mv=only;
  $app.innerHTML=`<div class="pz"><header class="pz-ph"><h1>Movimientos</h1><p>Dónde se está moviendo el dinero. Apertura → ahora en Pinnacle.</p></header>
    <section class="pz-stats" id="pzk"></section>
    <nav class="pz-tabs" aria-label="Filtro">${[['fuertes','Fuertes'],['picks','Míos'],['todos','Todos'],['alertas','⚡ Alertas']].map(([k,n])=>`<a href="#/movimientos/${sp}/${k}" class="${only===k?'on':''}">${n}</a>`).join('')}</nav>
    ${pzSportChips(sp, k=>`#/movimientos/${k}/${only}`)}
    <div id="pzl"><div class="skel">Cargando movimientos…</div></div></div>`;
  if(only==='alertas'){ const k=document.getElementById('pzk'); if(k) k.remove(); return pzAlertsList(document.getElementById('pzl'), sp); }
  const b=await v4get('/api/movimientos',60000); if(!location.hash.startsWith('#/movimientos')) return;
  let G=(b.games||[]).filter(g=>sp==='todos'||pzSpOf(g)===sp);
  const pm=G.flatMap(g=>g.picks||[]).map(p=>(p.move||{}).clv_pp).filter(x=>x!=null);
  document.getElementById('pzk').innerHTML=`<div><b class="m">${G.filter(g=>g.tags.includes('FUERTE')).length}</b><small class="m">FUERTES</small></div><div><b class="m">${G.filter(g=>g.tags.includes('RLM')).length}</b><small class="m">CONTRA EL PÚBLICO</small></div><div><b class="m ${pm.length&&pm.filter(x=>x>0).length*2>=pm.length?'pos':''}">${pm.length?pm.filter(x=>x>0).length+'/'+pm.length:'—'}</b><small class="m">MIS PICKS A FAVOR</small></div>`;
  if(only==='fuertes') G=G.filter(g=>g.tags.includes('FUERTE')); else if(only==='picks') G=G.filter(g=>(g.picks||[]).length);
  const row=g=>{ const m=pzBest(g); if(!m) return ''; const up=m.to===(m.market==='total'?'over':'home');
    const [fr,to]=pzMvFrom(m), c=m.to?'pos':'';
    const tk=m.tickets||{}, mo=m.money||{}, s1=m.market==='total'?'over':'home', s2=m.market==='total'?'under':'away', sd=m.to||s1;
    const pts=(m.spark||[]).map(p=> (m.market==='ml'||m.d_nv_pp!=null)?(p[1]==null?null:(sd===s1?p[1]:1-p[1])*100):(p[2]==null?null:(m.market==='spread'&&sd!==s1?-p[2]:p[2])));
    const pk=(g.picks||[])[0], cl=pk&&pk.move&&pk.move.clv_pp;
    const t=new Date((g.start_ts||0)*1000).toISOString();
    return `<a class="pz-row" href="#/juego/${encodeURIComponent(g.league)}/${encodeURIComponent(g.eid)}">
      <div class="pz-mvh"><b>${esc(g.away||'')} ${g.sport==='futbol'?'vs':'@'} ${esc(g.home||'')}</b><span class="m">${esc((g.league||'').toUpperCase())} · ${esc(pzTime(t))}</span></div>
      <div class="pz-mvb"><div><small class="m">${pzMkLabel(m,{home:g.home,away:g.away})}</small><div class="m pz-ft">${esc(fr)} → <span class="${c}">${esc(to)}</span></div>
        <div class="m ${c}" style="font-size:12px">${m.d_nv_pp!=null?'↑ '+Math.abs(m.d_nv_pp).toFixed(1)+' pp':(m.d_line?'↑ '+Math.abs(m.d_line)+(m.market==='total'?'':' pts'):'sin cambio')}</div></div>
        ${v4spark(pts, 'pz-sp')}</div>
      <div class="pz-st m">${tk[sd]!=null?`<span>apuestas ${tk[sd]}%</span>`:''}${mo[sd]!=null?`<span>dinero ${mo[sd]}%</span>`:''}${(m.tags||[]).length?`<span class="pz-tg">${esc(m.tags.join(' · '))}</span>`:''}</div>
      ${pk?`<div class="pz-safe">Tu pick <b>${esc(pk.label||'')}</b>${cl!=null?` · <span class="m ${cl>0?'pos':'neg'}">${cl>0?'a favor':'en contra'} ${Math.abs(cl).toFixed(1)} pp</span>`:''}</div>`:''}
    </a>`; };
  document.getElementById('pzl').innerHTML=(G.length?G.map(row).join(''):`<div class="pz-empty">Sin movimientos para este filtro todavía. El historial se llena con cada actualización (cada pocos minutos).</div>`)+
    `<div class="pz-sec"><span>Cómo leerlo</span></div><div class="pz-learn">
      <p><b>% apuestas vs % dinero.</b> Si un lado tiene pocas apuestas pero mucho dinero, ahí están las apuestas grandes (posibles profesionales).</p>
      <p><b>RLM</b> (movimiento inverso): la línea se mueve <i>contra</i> el lado con más apuestas. La casa respeta más a quien apuesta del otro lado.</p>
      <p><b>STEAM</b>: la probabilidad en Pinnacle cambia 2 pp o más en menos de una hora. Es dinero fuerte y rápido; cuando lo ves, el mejor precio casi siempre ya se fue.</p>
      <p><b>FUERTE</b>: cambió 3 pp o más desde la apertura, o la línea se movió mucho.</p>
      <p><b>Lo que dice tu récord:</b> ir <i>contra</i> el público (35% de las apuestas o menos de tu lado) perdió fuerte, aun en momios parejos. Por eso esos picks ya no se publican. Y seguir el RLM por sí solo no ha demostrado ganar: úsalo como contexto, no como razón para apostar.</p>
      <p><b>«A favor» en tu pick</b> = el precio justo de ahora es mejor que el momio con que se registró (CLV en vivo): la mejor señal de que tomaste buen precio.</p></div>`;
}

// ---------- Récord
async function pzRecProps(){
  const el=document.getElementById('pzrp'); if(!el) return; let b, mx, rt;
  try{ [b, mx, rt]=await Promise.all([v4get('/api/props_valor',120000), v4get('/api/mercados',120000).catch(()=>null), v4get('/api/retos',120000).catch(()=>null)]); }catch(e){ return; }
  const s=b.summary||{}, r=(b.recent||[]).slice(0,8);
  const GR={GANADO:['✓','pos'],PERDIDO:['✕','neg'],PUSH:['=',''],ANULADO:['–','mut']};
  const xs=(mx&&mx.summary)||{}, pr=(rt&&rt.parlays&&rt.parlays.record)||{}, eh=(rt&&rt.escalera&&rt.escalera.history)||{};
  const extra=`<section class="pz-tiers"><div class="pz-tr"><span>Otros mercados</span><span class="m">${xs.n?`${xs.w}-${xs.l} · <span class="${xs.units_staked>0?'pos':'neg'}">${pzSg(xs.units_staked,2,'u')}</span>`:'sin calificar'}</span></div>
    <div class="pz-tr"><span>Parlay con valor</span><span class="m">${(pr.valor||{}).w||0}-${(pr.valor||{}).l||0} · ${pzSg((pr.valor||{}).units||0,2,'u')}</span></div>
    <div class="pz-tr"><span>Parlay seguro</span><span class="m">${(pr.seguro||{}).w||0}-${(pr.seguro||{}).l||0} · ${pzSg((pr.seguro||{}).units||0,2,'u')}</span></div>
    <div class="pz-tr"><span>Reto escalera</span><span class="m">${eh.completed||0} de ${eh.runs||0} · máx $${Math.round(eh.best||100)}</span></div></section>`;
  el.innerHTML=extra+`<div class="pz-sec"><span>Props de jugador</span><span class="m">${s.n?`${s.w}-${s.l} · ${s.pct}% · <span class="${s.units_staked>0?'pos':'neg'}">${pzSg(s.units_staked,2,'u')}</span>${s.clv!=null?` · CLV ${pzSg(s.clv,1)}`:''}`:'SIN CALIFICAR AÚN'}</span></div>
    ${r.map(x=>{ const gx=GR[x.status]||['…','mut']; return `<div class="pz-h1"><span class="m ${gx[1]}">${gx[0]}</span><div><b>${esc(x.player)} ${PZ_SIDE(x.side).toLowerCase()} ${x.line} ${esc((x.label||'').toLowerCase())}</b><small class="m">${esc((x.league||'').toUpperCase())} · real ${x.actual==null?'—':x.actual}</small></div><div class="m" style="text-align:right"><span class="${x.result_u>0?'pos':x.result_u<0?'neg':''}">${x.result_u==null?'—':pzSg(x.result_u,2,'u')}</span><small>${pzAm(x.price)}</small></div></div>`; }).join('')}`;
}
async function viewRendimiento(){
  $app.innerHTML=`<div class="pz"><header class="pz-ph pz-row0"><h1>Récord</h1><span><a class="m" href="#/errores">ERRORES ›</a>&nbsp;&nbsp;<a class="m" href="#/record">HISTORIAL ›</a></span></header>
    <a class="pz-cta" href="#/errores"><b>¿Por qué se perdió?</b><span>Autopsia de cada pick: mala suerte vs error del análisis, y qué señales sí aciertan ›</span></a><div id="pzl"><div class="skel">Cargando…</div></div></div>`;
  const [rec, dd] = await Promise.all([v4get('/api/record?limit=80',120000).catch(()=>null), v4get('/api/record/day',120000).catch(()=>null)]);
  if(!location.hash.startsWith('#/rendimiento')) return;
  const t=(rec&&rec.tiers)||{}, v=t.valor||{}, all=(rec&&rec.summary)||{};
  const big = v.graded ? v : all, bigLbl = v.graded ? 'PICKS CON VALOR' : 'TODOS LOS PICKS';
  const days={}; ((dd&&dd.days)||[]).forEach(x=>{ days[x.date]=x; });
  const today=(dd&&dd.today)||new Intl.DateTimeFormat('en-CA',{timeZone:TZ}).format(new Date());
  const [Y,M]=today.split('-').map(Number), first=new Date(Date.UTC(Y,M-1,1)), nd=new Date(Date.UTC(Y,M,0)).getUTCDate(), off=(first.getUTCDay()+6)%7;
  let cells=''; for(let i=0;i<off;i++) cells+='<span></span>';
  for(let k=1;k<=nd;k++){ const s=`${Y}-${String(M).padStart(2,'0')}-${String(k).padStart(2,'0')}`, a=days[s];
    const cls = !a ? (s>today?'fut':'nil') : ((a.W||0)+(a.L||0)===0 ? 'pend' : a.W>a.L?'w':a.L>a.W?'l':'e');
    cells+=`<a class="pz-c ${cls}" href="#/record/dia/${s}" aria-label="${k}: ${a?(a.W+'-'+a.L):'sin picks'}"><span class="m">${k}</span></a>`; }
  const mes=new Intl.DateTimeFormat('es-MX',{month:'long',timeZone:'UTC'}).format(first).toUpperCase();
  const tierRow=(lab,x)=> x&&x.total ? `<div class="pz-tr"><span>${lab}</span><span class="m">${x.W||0}-${x.L||0} · <span class="${x.units>0?'pos':x.units<0?'neg':''}">${x.graded?pzSg(x.units,2,'u'):'pendiente'}</span></span></div>` : '';
  const last=((dd&&dd.picks)||[]).filter(r=>r.status!=='ANULADO');
  const GR={GANADO:['✓','pos'],PERDIDO:['✕','neg'],PUSH:['=',''],MEDIO_GANADO:['½','pos'],MEDIO_PERDIDO:['½','neg'],PENDIENTE:['…','mut']};
  const lrow=r=>{ const gx=GR[r.status]||GR.PENDIENTE, tl=r.tier==='valor'?'VALOR':r.tier==='seguro'?'SEGURA':r.tier==='inclinacion'?'INCLINACIÓN':(r.type==='main'?'PICK':'SUGERENCIA');
    return `<div class="pz-h1"><span class="m ${gx[1]}" aria-label="${esc(r.status)}">${gx[0]}</span><div><b>${esc(r.label||'')}</b><small class="m">${tl} · ${esc((r.league||'').toUpperCase())}${r.book?' · '+esc(r.book.toUpperCase()):''}</small></div><div class="m" style="text-align:right"><span class="${r.units>0?'pos':r.units<0?'neg':''}">${r.units==null?'—':pzSg(r.units,2,'u')}</span><small>${pzAm(r.odds)}</small></div></div>`; };
  document.getElementById('pzl').innerHTML=`
    <section class="pz-big"><small class="m">${bigLbl}</small><b class="m ${big.units>0?'pos':big.units<0?'neg':''}">${pzSg(big.units,1,'u')}</b>
      <div class="m pz-st"><span>${big.W||0}-${big.L||0}</span>${big.units_staked!=null?`<span>con tamaño de apuesta <span class="${big.units_staked>0?'pos':'neg'}">${pzSg(big.units_staked,1,'u')}</span></span>`:''}<span>ROI ${big.roi==null?'—':pzSg(big.roi,1,'%')}</span><span>CLV <span class="${big.clv_avg>0?'pos':'neg'}">${big.clv_avg==null?'—':pzSg(big.clv_avg,1)}</span></span>${big.clv_beat!=null?`<span>le ganó al cierre ${big.clv_beat}%</span>`:''}${big.max_dd!=null?`<span>caída máx. ${pzSg(-big.max_dd,1,'u')}${big.cur_dd>0?` · hoy a ${pzSg(-big.cur_dd,1,'u')} del máximo`:''}</span>`:''}</div></section>
    ${gxTopics('record',[['hoy',`📅 Hoy · ${last.length}`,`<section class="pz-day">${last.length?last.map(lrow).join(''):'<div class="pz-empty">Todavía no hay picks registrados hoy.</div>'}</section>`],
      ['mes','🗓️ Calendario',`<section class="pz-cal"><small class="m">${mes}</small><div class="pz-cw m"><span>L</span><span>M</span><span>M</span><span>J</span><span>V</span><span>S</span><span>D</span></div><div class="pz-cg">${cells}</div>
      <div class="pz-leg m"><span><i class="w"></i>día ganador</span><span><i class="l"></i>perdedor</span><span><i class="nil"></i>sin picks</span><span><i class="pend"></i>pendiente</span></div></section>`],
      ['nivel','🏷️ Por nivel',`<section class="pz-tiers">${tierRow('Con valor',t.valor)}${tierRow('Inclinaciones',t.inclinacion)}${tierRow('Seguras',t.seguro)}${(!t.valor||!t.valor.total)?`<div class="pz-tr"><span>Todos sin inclinaciones (desde ${esc(all.since?new Date(all.since*1000).toLocaleDateString('es-MX'):'el inicio')})</span><span class="m">${all.W||0}-${all.L||0} · <span class="${all.units>0?'pos':'neg'}">${pzSg(all.units,2,'u')}</span></span></div>`:''}</section>`],
      ['props','👤 Props','<section id="pzrp"></section>']],'hoy')}
    <p class="pz-foot" data-rp>Se califica solo con el marcador final. Unidades = 1u por pick al momio registrado; «con tamaño de apuesta» usa las unidades sugeridas (0.5u a 2u). CLV = qué tanto mejor fue tu momio que el precio justo de cierre de Pinnacle.</p>`;
  pzRecProps();
}

// ---------- Detalle del juego: «La apuesta» arriba, luego las pestañas de siempre
function pzApuesta(d){
  const p=d.picks, g=d.game; if(!p||!p.lean||g.state!=='pre') return '';
  const l=p.lean, val=!!p.published, F=d.ficha||{}, wt=F.estado==='ESPERAR';
  const mx=l.p_final?pzMaxAm(l.p_final):null;
  const key=({ML:'ml',Spread:'spread',Total:'total'})[l.market];
  const books=[]; ((d.market&&d.market.books)||[]).forEach(b=>{ if(b.kind!=='book'&&b.kind!=='sharp') return; const blk=b[key]; if(!blk) return;
    let pr=blk[l.side]; if(pr&&typeof pr==='object'){ if(l.line!=null&&pr.line!=null&&Number(pr.line)!==Number(l.line)) return; pr=pr.price; }
    if(pr!=null&&!isNaN(pr)) books.push({n:b.name, o:+pr, sharp:b.kind==='sharp'}); });
  books.sort((a,b)=>pzDec(b.o)-pzDec(a.o));
  const top=books.length?pzDec(books[0].o):1, bot=books.length?pzDec(books[books.length-1].o):1;
  const brow=b=>`<div class="pz-bk"><span class="${b===books[0]?'pos':b.sharp?'mut':''}">${esc(b.n)}</span><span class="pz-bb"><i style="width:${top===bot?100:Math.round(30+70*(pzDec(b.o)-bot)/(top-bot))}%" class="${b===books[0]?'on':''}"></i></span><span class="m ${b===books[0]?'pos':''}">${pzAm(b.o)}</span></div>`;
  return `<section class="pz-ap">
    <div class="pz-k m ${val?'pos':''}">${val?'🔥 PICK APROBADO':wt?'⏳ ESPERAR':'PASS · LADO MÁS PROBABLE'}</div>
    <div class="pz-main"><div><div class="pz-pick xl">${pzPickName(l,g)}</div><div class="pz-mk">${esc(l.market==='ML'?pzMkName(l).toLowerCase():(l.label||''))}</div></div>
      <div class="pz-odds"><b class="m xl">${pzAm(l.price)}</b><small class="m">${esc((l.book||'').toUpperCase())}</small></div></div>
    ${val&&mx!=null?`<p class="pz-lim">Juégalo hasta <b class="m pos">${pzAm(mx)}</b>. Si baja de ahí, ya no tiene valor.</p>`:(!val&&p.discard_reason?`<p class="pz-lim">No se recomienda: ${esc(p.discard_reason)}</p>`:'')}
    ${l.units&&val?`<p class="pz-lim">Apuesta sugerida: <b class="m pos">${pzU(l.units)}</b> <span class="mut">(1u = 1% de tu banca · ¼ de Kelly)</span></p>`:''}
    <div class="pz-3 m"><div><small>PROB NRNM</small><b>${pzPc(l.p_final,1)}</b></div><div><small>JUSTO ${l.nv_src==='Pinnacle'?'PIN':'MERC'}</small><b>${pzPc(l.p_nv,1)}</b></div><div><small>EV</small><b class="${l.ev>0?'pos':l.ev<0?'neg':''}">${pzSg(l.ev,1,'%')}</b></div></div>
    ${pzCmp(l.p_nv!=null?l.p_nv:l.p_final, true)}
    ${l.why_short&&l.why_short.length?`<div class="pz-sec"><span>Por qué</span></div>${pzWhy(l.why_short,4)}`:''}
    ${books.length?`<div class="pz-sec"><span>Momio por casa</span><span class="m">${esc((l.label||'').toUpperCase())}</span></div>${books.slice(0,6).map(brow).join('')}`:''}
  </section>`;
}
if(typeof detailSections==='function' && !window.__pzDS){
  window.__pzDS = detailSections;
  detailSections = function(d){ let top=''; try{ top=pzApuesta(d); }catch(e){ top=''; }
    const mb = window.__pzMB ? window.__pzMB(d) : '';
    let info=''; try{ info=pzIntel(d); }catch(e){ info=''; }
    let pv=''; try{ pv=pzPrevia(d); }catch(e){ pv=''; }
    let rp=''; try{ rp=pzReporte(d); }catch(e){ rp=''; }
    try{ rp+=pzLectura(d); }catch(e){}
    let ex=''; try{ ex=pzExtra(d); }catch(e){ ex=''; }
    setTimeout(()=>pzMasCasas(d), 0);
    setTimeout(()=>pzCC(d), 0);
    setTimeout(()=>pzPM(d), 0);
    setTimeout(()=>pzSis(d), 0);
    setTimeout(()=>pzRachas(d), 0);
    setTimeout(()=>pzNbaNhl(d), 0);
    const none='<p class="gx-none">Sin datos de este tema para este partido.</p>';
    const nh=d.game&&['nba','nhl'].includes(d.game.league);
    let res=''; try{ res=gxResumen(d); }catch(e){ res=''; }
    return gxTopics('juego',[
      ['res','⚡ Resumen', res||none],
      ['ap','🔥 Apuesta', top||none],
      ['rep','🧠 Reporte', rp||none],
      ['prev','📋 Previa', pv||none],
      ['mk','💲 Mercado', '<div id="pzmc"></div>'+ex+mb+none],
      ['sis','📐 Sistemas', '<div id="pzsis"></div><div id="pzrac"></div><div id="pzcc"></div><div id="pzpm"></div>'+none],
      nh?['nh',d.game.league==='nba'?'🏀 NBA':'🏒 NHL','<div id="pznh"></div>'+none]:null,
      ['inj','🩹 Lesiones', (typeof dInjTab==='function'&&dInjTab(d))||none],
      ['clave','🔑 Claves', info||none],
      d.sim?['sim','🎲 Simulación', gxSim(d.sim)]:null,
      d.fut_jugadores?['fj','👟 Jugadores (modelo)', gxFutJug(d.fut_jugadores)]:null,
      ['mas','📚 Más análisis', window.__pzDS(d)]],'res'); };
}
// ---------- Reporte NRNM: motor de decisión (precio vs Pinnacle + filtros probados + historial real) -> APOSTAR / ESPERAR / PASS
function pzReporte(d){
  const r=d.reporte; if(!r) return '';
  const t=r.texto||{}, col={APOSTAR:'ok',ESPERAR:'wait',PASS:'pass'}[r.verdict]||'pass';
  const seg=s=> s?`<small class="m">${esc(s.record)} · ${s.units>0?'+':''}${s.units}u · ${esc(s.estado)}</small>`:'';
  const opt=(o,k)=> o?`<div class="pz-rp-o"><span class="m">${k}</span><b>${esc(o.label)}</b>
      <span class="m">${o.price!=null?pzAm(o.price):''}${o.book?' · '+esc(o.book):''} · valor vs Pinnacle ${o.ev_pin!=null?(o.ev_pin>0?'+':'')+o.ev_pin.toFixed(1)+'%':'—'}</span>
      <span class="m">Prob. justa ${pzPc(o.p_nv)} · cuota justa ${pzAm(o.fair)} · <b>entra desde ${pzAm(o.min_price)} (${o.min_dec||'—'})</b></span>${seg(o.segment)}${mxl(o.mx)}${exl(o.ext)}</div>`:'';
  const exl=e=> e&&e.beats_us?`<span class="m">🔁 ${esc(pzBook(e.book))} ${e.dec.toFixed(2)} (${pzAm(e.am)}) · <b class="${e.ev>0?'pos':'neg'}">${e.ev>0?'+':''}${e.ev.toFixed(1)}%</b> · ${esc(e.provider)} · hace ${e.age_h} h</span>`:'';
  const mxl=m=> m?`<span class="m">🇲🇽 ${esc(pzBook(m.book))} ${m.dec.toFixed(2)} (${pzAm(m.am)}) · <b class="${m.ev>0?'pos':'neg'}">${m.ev>0?'+':''}${m.ev.toFixed(1)}%</b> · hace ${m.age_h} h</span>`:'';
  const mxb=r.mx?`<div class="pz-sec"><span>🇲🇽 Mejor momio en casas de México</span><span class="m">${r.mx.n_mx} DE ${r.mx.n_books} CASAS</span></div>
    ${['home','draw','away'].filter(k=>r.mx.best[k]).map(k=>{ const b=r.mx.best[k], f=(r.mx.fair||{})[k], ev=f?(f*b.dec-1)*100:null;
      return `<div class="pz-tr"><span>${esc(k==='draw'?'Empate':pzTeam(d.game[k]))} · ${esc(pzBook(b.book))}</span><span class="m">${b.dec.toFixed(2)}${f?` <small>justo ${(1/f).toFixed(2)}</small> <b class="${ev>0?'pos':'neg'}">${ev>0?'+':''}${ev.toFixed(1)}%</b>`:''}</span></div>`; }).join('')}
    <p class="pz-foot">Foto de OddsPapi de hace ${r.mx.age_h} h. El momio pudo cambiar: confírmalo en tu casa.</p>`:'';
  const li=(a,cls)=>(a||[]).map(x=>`<li class="${cls}">${esc(x)}</li>`).join('');
  return `<section class="pz-info pz-rp"><div class="pz-k m">🧠 REPORTE NRNM</div>
    <div class="pz-rp-v ${col}"><b>${esc(r.verdict)}</b><span>${esc((r.title||'').replace(/^[A-Z]+: /,''))}</span></div>
    ${t.lead||(t.paragraphs||[]).length?`<details class="gx-read"><summary>Leer explicación completa</summary>${t.lead?`<p class="pz-rp-lead">${esc(t.lead)}</p>`:''}${(t.paragraphs||[]).map(p=>`<p class="pz-rp-p">${esc(p)}</p>`).join('')}</details>`:''}
    ${opt(r.best,'MEJOR OPCIÓN')}${opt(r.alternative,'ALTERNATIVA')}${opt(r.best_prop,'MEJOR PROP')}${mxb}
    ${(r.pro||[]).length||(r.con||[]).length?`<ul class="pz-rp-l">${li(r.pro,'pos')}${li(r.con,'neg')}</ul>`:''}
    ${(r.avoid||[]).length?`<div class="pz-sec"><span>🚫 Evitar</span></div>${r.avoid.map(a=>`<div class="pz-tr"><span>${esc(a.label)} <small class="m">${pzAm(a.price)}</small></span><span class="m">${esc(a.why)}</span></div>`).join('')}`:''}
    <details class="pz-inc"><summary class="pz-sec"><span>¿Cómo se decide?</span><span class="m">›</span></summary><p class="pz-foot">${esc(r.method||'')} «Entra desde» es la cuota mínima a la que esa opción tendría el valor exigido: compárala con tu casa.</p></details></section>`;
}
// ---------- Previa: estadio, clima, cómo llega, historial, promedios, estilo y duelos clave
const PZ_RES={W:['G','pos'],L:['P','neg'],D:['E','']};
function pzPrevia(d){
  const pv=d.previa, g=d.game; if(!pv) return '';
  const nm=k=>pzTeam(g[k]);
  const v=pv.venue, w=v&&v.weather;
  const ven=v?`<div class="pz-pv-ven"><div><b>🏟️ ${esc(v.name)}</b>${v.city?`<small>${esc(v.city)}</small>`:''}</div>
      <div class="pz-pv-tags m">${v.roof?`<span>${/Techado|domo/.test(v.roof)?'🏠':'☀️'} ${esc(v.roof)}</span>`:''}${v.surface?`<span>🌱 ${esc(v.surface)}</span>`:''}</div>
      ${w?`<div class="pz-pv-tags m"><span>🌡️ ${w.temp_c}°C</span>${w.wind_kmh!=null?`<span>💨 ${w.wind_kmh} km/h</span>`:''}${w.rain_pct!=null?`<span>🌧️ ${w.rain_pct}%</span>`:''}</div>${w.note?`<p class="pz-lim">⚠️ ${esc(w.note)}</p>`:''}`:''}</div>`:'';
  const fm=pv.form?['away','home'].filter(k=>pv.form[k]).map(k=>{ const f=pv.form[k];
      return `<div class="pz-pv-form"><div class="pz-pv-fh"><b>${nm(k)}</b><span class="m">${esc(f.record)} · ${esc(f.streak)}</span></div>
        <div class="pz-pv-dots">${f.games.map(x=>{const r=PZ_RES[x.res]||[x.res||'?',''];return `<div class="pz-pv-g"><i class="m ${r[1]}">${r[0]}</i><small class="m">${esc(x.where)} ${esc(x.opp||'')}</small><small class="m">${esc(x.score||'')}</small></div>`}).join('')}</div></div>`; }).join(''):'';
  const h=pv.h2h?`<div class="pz-sec"><span>🤝 ${esc(pv.h2h.title)}</span><span class="m">${esc(pv.h2h.summary||'')}</span></div>${pv.h2h.games.map(x=>`<div class="pz-tr"><span>${esc(x.score||'')}</span><span class="m">${x.winner?`gana ${esc(x.winner)} · `:''}${esc(x.date)}</span></div>`).join('')}`:'';
  const st=pv.stats?`<div class="pz-sec"><span>📊 Promedios</span><span class="m">${esc(pzTeam(g.away).toUpperCase())} · ${esc(pzTeam(g.home).toUpperCase())}</span></div>
      ${pv.stats.map(r=>`<div class="pz-pv-st"><b class="m ${r.better==='away'?'pos':''}">${esc(r.away)}</b><span>${esc(r.label)}</span><b class="m ${r.better==='home'?'pos':''}">${esc(r.home)}</b></div>`).join('')}`:'';
  const sy=pv.style?`<div class="pz-sec"><span>🏈 Estilo de juego</span><span class="m">% YARDAS POR TIERRA</span></div>${['away','home'].filter(k=>pv.style[k]).map(k=>`<div class="pz-tr"><span>${nm(k)}: <b>${esc(pv.style[k].label)}</b></span><span class="m">${pv.style[k].run_pct}% tierra</span></div>`).join('')}`:'';
  const cl=pv.clashes?`<div class="pz-sec"><span>⚔️ Duelo clave</span></div>${pv.clashes.map(c=>`<div class="pz-nw"><b>${nm(c.side)} ${c.edge>=0?'tiene ventaja':'la tiene difícil'}</b> <span class="m ${c.edge>=0?'pos':'neg'}">${c.edge>0?'+':''}${c.edge}%</span><small>${esc(c.text)}</small></div>`).join('')}`:'';
  const ld=pv.leaders?`<div class="pz-sec"><span>⭐ Jugadores clave</span></div>${pv.leaders.map(l=>`<div class="pz-pv-ld"><small class="m">${esc(l.cat.toUpperCase())}</small><div><b>${esc(l.away.name)}</b><small>${esc(l.away.value)}</small></div><div><b>${esc(l.home.name)}</b><small>${esc(l.home.value)}</small></div></div>`).join('')}`:'';
  return `<section class="pz-info pz-pv"><div class="pz-k m">📋 PREVIA</div>${ven}
    ${fm?`<div class="pz-sec"><span>📈 Cómo llegan</span><span class="m">ÚLTIMOS 5</span></div>${fm}`:''}${h}${cl}${sy}${st}${ld}</section>`;
}
// ---------- Información cruzada (ESPN + RotoWire + CBS + DailyFaceoff + Covers)
const PZ_GST={confirmed:'confirmado',likely:'probable',expected:'esperado',unconfirmed:'sin confirmar'};
function pzIntel(d){
  const it=d.intel, g=d.game; if(!it) return '';
  const side=(k)=>{ const s=(it.sides||{})[k]; if(!s) return ''; const t=g[k];
    const pl=(s.players||[]).filter(r=>r.bucket!=='prob');
    const gk=s.goalie?`<div class="pz-tr"><span>Portero: <b>${esc(s.goalie.name)}</b> <small class="m">${s.goalie.sv!=null?s.goalie.sv.toFixed(3)+' sv%':''} ${s.goalie.record||''}</small></span><span class="m ${s.goalie.status==='confirmed'?'pos':s.goalie.status==='likely'?'':'neg'}">${esc(PZ_GST[s.goalie.status]||s.goalie.status||'')}</span></div>`:'';
    const ld=s.lead&&!s.goalie?`<div class="pz-tr"><span>${g.league==='mlb'?'Abridor':'Clave'}: <b>${esc(s.lead.name)}</b> <small class="m">${esc(s.lead.stats||'')}</small></span><span class="m">${esc(PZ_GST[s.lead.status]||'')}</span></div>`:'';
    return `<div class="pz-sec"><span>${pzTeam(t)}</span><span class="m">${s.lineup?('ALINEACIÓN '+esc((PZ_GST[s.lineup]||s.lineup).toUpperCase())):''}</span></div>${gk}${ld}
      ${pl.length?pl.slice(0,8).map(r=>`<div class="pz-tr"><span>${r.key?'<b>':''}${esc(r.name)}${r.key?'</b> <small class="m">CLAVE</small>':''}${r.conflict?' <small class="m neg">FUENTES NO COINCIDEN</small>':''}</span><span class="m ${r.bucket==='out'?'neg':''}" title="${esc(Object.entries(r.srcs).map(([a,b])=>a+': '+b).join(' · '))}">${esc(r.label)} · ${esc(Object.keys(r.srcs).join('/'))}</span></div>`).join(''):'<div class="pz-empty">Sin bajas ni dudas reportadas.</div>'}`; };
  const ex=it.experts?`<div class="pz-tr"><span>Expertos (Covers): ${pzTeam(g.home)} ${it.experts.home_pct}% · ${pzTeam(g.away)} ${it.experts.away_pct}%</span><span class="m">${it.experts.n} picks</span></div>`:'';
  const mins=it.minutes&&it.minutes.players&&it.minutes.players.length?`<div class="pz-sec"><span>Minutos proyectados</span><span class="m">${esc((it.minutes.team||'').toUpperCase())}</span></div>${it.minutes.players.slice(0,8).map(m=>`<div class="pz-tr"><span>${esc(m.name)}</span><span class="m">${m.proj} min${m.avg?` <small>(prom ${m.avg})</small>`:''}</span></div>`).join('')}`:'';
  const nw=(it.news||[]).length?`<div class="pz-sec"><span>📰 Últimas noticias</span><span class="m">ROTOWIRE</span></div>${it.news.slice(0,5).map(n=>`<div class="pz-nw"><b>${esc(n.player)}</b>${n.headline?` · ${esc(n.headline)}`:''}<small>${esc(n.news||'')}</small></div>`).join('')}`:'';
  const src=(it.sources||[]).map(s=>`<span class="${s.ok?'pos':'mut'}">${s.ok?'●':'○'} ${esc(s.name)}</span>`).join(' ');
  return `<section class="pz-info"><div class="pz-k m">🕵️ INFORMACIÓN · ${(it.sources||[]).filter(s=>s.ok).length} FUENTES</div><div class="pz-src m">${src}</div>
    ${(it.conflicts||[]).length?`<p class="pz-lim neg">Las fuentes no coinciden: ${esc(it.conflicts.slice(0,3).join(' · '))}</p>`:''}
    ${it.goalie_note?`<p class="pz-lim">${esc(it.goalie_note)}</p>`:''}
    ${side('away')}${side('home')}${ex}
    ${it.officials&&it.officials.length?`<div class="pz-tr"><span>Árbitros</span><span class="m">${esc(it.officials.join(', '))}</span></div>`:''}
    ${it.weather?`<div class="pz-tr"><span>Clima</span><span class="m">${esc(it.weather)}</span></div>`:''}
    ${mins}${nw}</section>`;
}
// ---------- Más mercados (precio justo de Pinnacle + mejor casa que leemos)
// ---------- Más casas (OddsPapi): todas las casas del partido contra el justo de Pinnacle
const PZ_SIDE3={home:'Local',draw:'Empate',away:'Visitante'};
const pzBook = s => String(s||'').replace(/[-_.]/g,' ').replace(/\b\w/g,c=>c.toUpperCase());
// ---------- Córners y tarjetas (fútbol): modelo propio vs. precio justo de Pinnacle — EN MEDICIÓN, no son picks
async function pzCC(d){
  const el=document.getElementById('pzcc'); if(!el||!d||!d.game) return;
  let b; try{ b=await v4get('/api/esquinas',600000); }catch(e){ return; }
  const g=(b.games||[]).find(x=>String(x.eid)===String(d.game.id)&&x.league===d.game.league); if(!g||!(g.rows||[]).length) return;
  const nm={tt_home:pzTeam(d.game.home), tt_away:pzTeam(d.game.away), total:'Total', hcp:`Hándicap ${pzTeam(d.game.home)}`};
  const ORD={total:0,tt_home:1,tt_away:2,hcp:3};
  const sec=k=>{ const rs=g.rows.filter(r=>r.kind===k).sort((a,b)=>ORD[a.mkt]-ORD[b.mkt]); if(!rs.length) return '';
    return `<div class="pz-sec"><span>${k==='corners'?'🚩 Córners':'🟨 Tarjetas'}</span><span class="m">MODELO · PINNACLE · CUOTA JUSTA</span></div>`+rs.map(r=>`<div class="pz-cc">
      <span><b>${esc(nm[r.mkt])}</b> · ${r.mkt==='hcp'&&r.line>0?'+':''}${r.line}${r.mu!=null?` <small class="m">${r.mkt==='hcp'?'dif. proy.':'proy.'} ${r.mu}</small>`:''}</span>
      <span class="m">${r.p_model!=null?`<b class="${Math.abs(r.diff_pp)>=5?(r.diff_pp>0?'pos':'neg'):''}">${r.mkt==='hcp'?'Cubre':'Más'} ${pzPc(r.p_model)}</b> · `:''}${pzPc(r.p_pin)}</span>
      <span class="m">${r.mkt==='hcp'?`Local ${pzAm(r.fair_over)} · Visitante ${pzAm(r.fair_under)}`:`Más ${pzAm(r.fair_over)} · Menos ${pzAm(r.fair_under)}`}</span></div>`).join(''); };
  const v=b.validation||{}, bt=b.backtest||{};
  const st=k=>{ const x=v[k]||{}, w=bt[k]||{}; return `${k==='corners'?'Córners':'Tarjetas'}: ${x.n||0} calificadas · ${esc(x.estado||'en medición')}${w.n?` · backtest ${w.n} partidos: ${esc(w.veredicto||'')}`:''}`; };
  el.innerHTML=`<section class="pz-info"><div class="pz-k m">🧪 CÓRNERS Y TARJETAS · EN MEDICIÓN</div>
    ${g.model?'':`<p class="pz-lim">Sin modelo para este partido: ${esc(g.why_none||'')}. Abajo, sólo el precio justo de Pinnacle.</p>`}
    ${sec('corners')}${sec('cards')}
    <p class="pz-foot">«Más X%» = probabilidad del modelo NRNM de que haya más de la línea; el segundo % es el precio justo de Pinnacle (sin margen). La cuota justa sirve para comparar con tu casa: si te pagan más que eso, hay valor. <b>No son picks</b>: se publican sólo si, con 150+ predicciones, el modelo le gana a Pinnacle.</p>
    <p class="pz-foot">${st('corners')}<br>${st('cards')}<br>Tarjetas: amarilla = 1, roja = 2.</p></section>`;
}
// ---------- Props NFL en medición: modelo por jugador vs. precio justo de Pinnacle (no son picks)
async function pzPM(d){
  const el=document.getElementById('pzpm'); if(!el||!d||!d.game||d.game.league!=='nfl') return;
  let b; try{ b=await v4get('/api/props_med',600000); }catch(e){ return; }
  const g=(b.games||[]).find(x=>String(x.eid)===String(d.game.id)); if(!g||!(g.rows||[]).length) return;
  const v=b.validation||{};
  const rows=g.rows.map(r=>`<div class="pz-cc"><span><b>${esc(r.player)}</b> <small class="m">${esc(r.team||'')}</small><br>${esc(r.label)} · ${r.line}${r.mu!=null?` <small class="m">proy. ${r.mu}</small>`:''}</span>
      <span class="m">${r.p_model!=null?`<b class="${Math.abs(r.diff_pp)>=5?(r.diff_pp>0?'pos':'neg'):''}">Más ${pzPc(r.p_model)}</b> · `:''}${pzPc(r.p_pin)}</span>
      <span class="m">Cuota justa: Más ${pzAm(r.fair_over)} · Menos ${pzAm(r.fair_under)}${r.hit10!=null?` · últimos 10: ${Math.round(r.hit10*100)}% más`:''}</span></div>`).join('');
  el.innerHTML=`<section class="pz-info"><div class="pz-k m">🧪 PROPS NFL · EN MEDICIÓN · ${g.rows.length}</div>
    <details class="pz-inc"><summary class="pz-sec"><span>🏈 Jugadores</span><span class="m">MODELO · PINNACLE ›</span></summary>${rows}</details>
    <p class="pz-foot">«Más X%» = probabilidad del modelo NRNM de superar la línea; el segundo % es el precio justo de Pinnacle (sin margen). Si tu casa paga más que la cuota justa, hay valor. <b>No son picks</b>: ninguna fuente gratis trae el momio de otra casa para props de NFL.</p>
    <p class="pz-foot">Validación: ${v.n||0} calificadas · ${esc(v.estado||'en medición')}${v.n?` · Brier modelo ${v.brier_modelo} vs Pinnacle ${v.brier_pinnacle}`:''}</p></section>`;
}
async function pzMasCasas(d){
  const el=document.getElementById('pzmc'); if(!el||!d||!d.game) return;
  let b; try{ b=await v4get('/api/mas_casas',600000); }catch(e){ return; }
  const g=(b.games||[]).find(x=>String(x.eid)===String(d.game.id)&&x.league===d.game.league); if(!g) return;
  const name={home:pzTeam(d.game.home),draw:'Empate',away:pzTeam(d.game.away)};
  el.innerHTML=`<section class="pz-info"><div class="pz-k m">🏦 MÁS CASAS · ${g.n_books} CASAS</div>
    ${(g.value||[]).length?g.value.map(v=>`<div class="pz-tr"><span>${v.mx?'🇲🇽 ':''}<b>${esc(name[v.side])}</b> en ${esc(pzBook(v.book))}</span><span class="m pos">${v.price.toFixed(2)} · ${pzSg(v.ev,1,'%')}</span></div>`).join('')
      :'<p class="pz-foot">Ninguna casa paga más que el precio justo en este partido.</p>'}
    <div class="pz-sec"><span>Mejor momio</span><span class="m">JUSTO (PINNACLE)</span></div>
    ${['home','draw','away'].map(k=>g.best[k]?`<div class="pz-tr"><span>${esc(name[k])} · ${esc(pzBook(g.best[k].book))}</span><span class="m">${g.best[k].price.toFixed(2)} <small>justo ${(1/g.fair[k]).toFixed(2)}</small></span></div>`:'').join('')}
    <p class="pz-foot">Revisión diaria de OddsPapi (${new Date(g.ts*1000).toLocaleTimeString('es-MX',{hour:'2-digit',minute:'2-digit'})}). Los momios pueden haber cambiado: confírmalo en tu casa.</p></section>`;
}
async function pzMasList(el, day){
  if(!el) return; let b; try{ b=await v4get('/api/mas_casas',600000); }catch(e){ return; }
  if(!b||!b.active) return;
  const rows=[]; (b.games||[]).filter(g=>!day||pzDayOf(g.start_ts)===day).forEach(g=>(g.value||[]).slice(0,2).forEach(v=>rows.push(Object.assign({g},v))));
  el.innerHTML=`<div class="pz-sec"><span>🏦 Valor en más casas</span><span class="m">${(b.games||[]).length} PARTIDOS REVISADOS</span></div>`+
    (rows.length?rows.map(x=>`<a class="pz-row" href="#/juego/${encodeURIComponent(x.g.league)}/${encodeURIComponent(x.g.eid)}"><div class="pz-meta m">${esc(x.g.league.toUpperCase())} · ${esc(pzTime(new Date(x.g.start_ts*1000).toISOString()))} · ${esc(x.g.away)} @ ${esc(x.g.home)}</div>
      <div class="pz-main"><div><div class="pz-pick">${x.side==='draw'?'Empate':'Gana '+esc(x.side==='home'?x.g.home:x.g.away)}</div></div><div class="pz-odds"><b class="m">${x.price.toFixed(2)}</b><small class="m">${x.mx?'🇲🇽 ':''}${esc(pzBook(x.book).toUpperCase())}</small></div></div>
      <div class="pz-st m"><span class="pos">EV ${pzSg(x.ev,1,'%')}</span><span>justo ${pzPc(x.p)}</span></div></a>`).join(''):'<div class="pz-empty">Ninguna casa paga más que el precio justo en los partidos revisados hoy.</div>');
}
// ---------- Comparador: «¿cuánto paga tu casa?» -> valor contra el precio justo (Pinnacle sin vig)
function pzCmp(p, open){
  if(!(p>0&&p<1)) return '';
  return `<div class="pz-cmp" data-p="${p}" ${open?'':'hidden'}><label><span>¿Cuánto paga tu casa?</span><input inputmode="decimal" autocomplete="off" placeholder="ej. 1.85 o -118" aria-label="Momio de tu casa"></label><div class="pz-cmpr m" aria-live="polite"></div></div>`;
}
function pzParseOdds(t){
  t=String(t||'').trim().replace(',','.'); if(!t) return null; const x=parseFloat(t); if(!isFinite(x)) return null;
  if(/^[+-]/.test(t)||Math.abs(x)>=100) return x>0?1+x/100:(x<0?1+100/-x:null);     // americano
  return x>1.001?x:null;                                                              // decimal
}
function pzCmpEval(box){
  const p=+box.dataset.p, d=pzParseOdds(box.querySelector('input').value), out=box.querySelector('.pz-cmpr');
  if(!d){ out.innerHTML=''; return; }
  const ev=p*d-1, need=1.02/p, needAm=need>=2?'+'+Math.round((need-1)*100):'-'+Math.round(100/(need-1));
  if(ev>=0.02){ const k=(ev/(d-1))/4*100, u=Math.max(.5,Math.min(2,Math.round(k*2)/2));
    out.className='pz-cmpr m pos'; out.innerHTML=`✅ Tiene valor: ${pzSg(ev*100,1,'%')} · apuesta ${pzU(u)}`; }
  else if(ev>=0){ out.className='pz-cmpr m'; out.innerHTML=`➖ Casi justo (${pzSg(ev*100,1,'%')}). Para que valga, pide ${need.toFixed(2)} (${needAm}) o más.`; }
  else { out.className='pz-cmpr m neg'; out.innerHTML=`❌ Sin valor (${pzSg(ev*100,1,'%')}). Necesitas ${need.toFixed(2)} (${needAm}) o más.`; }
}
if(!window.__pzCmpOn){ window.__pzCmpOn=1;
  document.addEventListener('input', e=>{ const b=e.target.closest&&e.target.closest('.pz-cmp'); if(b) pzCmpEval(b); });
  document.addEventListener('click', e=>{ const r=e.target.closest&&e.target.closest('[data-cmp]'); if(!r) return;
    const b=r.nextElementSibling; if(b&&b.classList.contains('pz-cmp')){ b.hidden=!b.hidden; if(!b.hidden){ const i=b.querySelector('input'); if(i) i.focus(); } } });
}
function pzExtra(d){
  const ex=d.extra; if(!ex||!ex.rows||!ex.rows.length) return '';
  const grp={}; ex.rows.forEach(r=>{ (grp[r.grp]=grp[r.grp]||[]).push(r); });
  const row=r=>{ const v=r.ev!=null&&r.ev>=2.5;
    return `<div class="pz-xm ${v?'on':''}" data-cmp role="button" tabindex="0"><span>${esc(r.label)}</span><span class="m">${pzPc(r.p)}</span><span class="m">justo ${pzAm(r.fair)}<small>desde ${pzAm(r.min)}</small></span><span class="m ${v?'pos':''}">${r.book_price!=null?`${pzAm(r.book_price)}<small>${esc((r.book||'').toUpperCase())}${r.ev!=null?' · '+pzSg(r.ev,1,'%'):''}</small>`:'—'}</span></div>${pzCmp(r.p, false)}`; };
  const b=ex.best;
  return `<section class="pz-info"><div class="pz-k m">📊 MÁS MERCADOS</div>
    ${b?`<p class="pz-lim">Con valor: <b class="pos">${esc(b.label)}</b> <span class="m">${pzAm(b.book_price)} en ${esc(b.book)} · ${pzSg(b.ev,1,'%')}</span></p>`:''}
    <p class="pz-foot">«Justo» = precio sin ventaja de la casa (Pinnacle). «Desde» = el momio mínimo que todavía deja valor. <b>Toca un mercado</b> y escribe lo que paga tu casa (Playdoit, Caliente…): te digo si tiene valor.</p>
    ${Object.entries(grp).map(([g,rs])=>`<div class="pz-sec"><span>${esc(g)}</span><span class="m">PROB · JUSTO · MEJOR CASA</span></div>${rs.map(row).join('')}`).join('')}</section>`;
}
// «La apuesta» va hasta arriba: los bloques de momios bajan debajo de ella
if(typeof marketBlocks==='function' && !window.__pzMB){ window.__pzMB = marketBlocks; marketBlocks = () => ''; }
if(typeof dWhy==='function') dWhy = () => '';          // lo reemplaza «Por qué» de la apuesta
if(typeof dAnalisis==='function') dAnalisis = () => '';

// fecha en el encabezado (VIE 04.12)
(function(){ try{ const el=document.getElementById('pzdate'); if(!el) return;
  const d=new Date(), wd=new Intl.DateTimeFormat('es-MX',{timeZone:TZ,weekday:'short'}).format(d).replace('.','').slice(0,3).toUpperCase();
  const dm=new Intl.DateTimeFormat('es-MX',{timeZone:TZ,day:'2-digit',month:'2-digit'}).format(d).replace('/','.');
  el.textContent=wd+' '+dm; }catch(e){} })();

// ---------- Juegos (cartelera)
async function viewPartidos(sp, scope){
  sp=sp||PZ.sp||'todos'; scope=scope==='manana'?'manana':'hoy';
  $app.innerHTML=`<div class="pz"><header class="pz-ph"><h1>Juegos</h1><p>Todos los partidos con su proyección. «Pick» sólo aparece cuando está aprobado.</p></header>
    <nav class="pz-tabs" aria-label="Día"><a href="#/partidos/${sp}/hoy" class="${scope==='hoy'?'on':''}">Hoy</a><a href="#/partidos/${sp}/manana" class="${scope==='manana'?'on':''}">Mañana</a></nav>
    ${pzSportChips(sp, k=>`#/partidos/${k}/${scope}`)}
    <div id="pzl"><div class="skel">Cargando partidos…</div></div></div>`;
  const items=await v4items(scope); if(!location.hash.startsWith('#/partidos')) return;
  const f=items.filter(x=>sp==='todos'||pzSpOf(x.game)===sp).sort((a,b)=>Date.parse(a.game.date)-Date.parse(b.game.date));
  const row=it=>{ const g=it.game, l=v4pick(it), s=sides(g), sc=(it.pred||{}).score||{}, ok=v4state(it).k==='ok';
    const tm=k=>`<div class="pz-gt"><span>${pzTeam(g[k])}</span><b class="m">${sc[k]!=null?sc[k]:''}</b></div>`;
    return `<a class="pz-row" href="#/juego/${encodeURIComponent(g.league)}/${encodeURIComponent(g.id)}">
      <div class="pz-meta m" style="display:flex;justify-content:space-between"><span>${pzLg(g)} · ${esc(pzTime(g.date))}</span>${l.price!=null?`<span class="${ok?'pos':''}">${v4state(it).t}</span>`:''}</div>
      <div class="pz-gm">${tm(s[0])}${tm(s[1])}</div>
      ${l.price!=null?`<div class="pz-gp"><span>${ok?'Pick ':''}<b class="${ok?'pos':''}">${pzPickName(l,g)}</b></span><span class="m">${pzAm(l.price)}${l.book?' '+esc(l.book.toUpperCase()):''}<em> EV ${pzSg(l.ev,1,'%')}</em></span></div>`:''}
    </a>`; };
  document.getElementById('pzl').innerHTML=f.length?f.map(row).join(''):`<div class="pz-empty">No hay partidos pendientes con análisis para este filtro.</div>`;
}

// ---------- Detalle: paleta nueva en gráficas y fuera lo que repetía «La apuesta»
if(typeof DC==='object'){ DC.pk='#D4FF3A'; DC.tl='#E8E8E8'; DC.bl='#8C8C8C'; DC.am='#FF8A3D'; DC.gr='#1E1E1E'; }
if(typeof dOfficial==='function') dOfficial = () => '';   // donas con veredictos «Esperar»: lo cubre «La apuesta»
if(typeof dVal==='function') dVal = () => '';             // «Validación del pick»: lo cubre «La apuesta» + «Por qué»
if(typeof dPicks==='function') dPicks = () => '';         // «Mejores picks»: lo cubre «La apuesta»

// ---------- Errores (autopsia de picks)
async function viewErrores(){
  $app.innerHTML=`<div class="pz"><header class="pz-ph pz-row0"><h1>Errores</h1><a class="m" href="#/rendimiento">RÉCORD ›</a></header>
    <p class="pz-lead">Perder no es lo mismo que equivocarse. Aquí se separa lo que ya se sabía antes del partido de lo que pasó después.</p>
    <div id="pzl"><div class="skel">Cargando…</div></div></div>`;
  const b=await v4get('/api/autopsia',120000).catch(()=>null); if(!location.hash.startsWith('#/errores')) return;
  if(!b){ document.getElementById('pzl').innerHTML='<div class="pz-empty">Todavía no hay datos de autopsia publicados.</div>'; return; }
  const C=b.counts||{}, L=b.labels||{};
  const lost=['mala_suerte','error_precio','sorpresa','sin_ventaja'], won=['ganada_valor','ganada_suerte','ganada'];
  const tot=k=>k.reduce((a,x)=>a+(C[x]||0),0);
  const bar=(k,cls)=>{ const n=C[k]||0, all=Math.max(1,tot(cls==='neg'?lost:won)); return `<div class="pz-ab"><div><b>${esc((L[k]||{}).label||k)}</b><small>${esc((L[k]||{}).detail||'')}</small></div><span class="m">${n}</span><span class="pz-bar"><i class="${cls}" style="width:${Math.round(100*n/all)}%"></i></span></div>`; };
  const J=b.juicio||{}, JT={error:['Mala compra: se sabía antes del partido','neg'],bien_perdida:['Buena compra que perdió','pos'],sin_saber:['Sin datos para saberlo','mut']}, nJ=Object.values(J).reduce((a,x)=>a+x,0);
  const cau=(b.causas||[]).filter(x=>x.n).sort((a,c)=>c.n-a.n), nL=b.lost||1;
  const res=(t,x)=>x&&x.n?`<div class="pz-tr"><span>${t} <small class="m mut">n=${x.n}</small></span><span class="m ${x.units>0?'pos':x.units<0?'neg':''}">${x.w}-${x.l} · ${pzSg(x.units,1,'u')}${x.clv!=null?' · CLV '+pzSg(x.clv,2):''}</span></div>`:'';
  const Q=b.compra||{}, cp=(t,x)=>{ const n=x?x.ganados+x.perdidos:0; return n?`<div class="pz-tr"><span>${t}</span><span class="m">${x.ganados} ganados · ${x.perdidos} perdidos</span></div>`:''; };
  const compra=Q.de_mas?`<div class="pz-sec"><span>El mismo defecto, en ganados y perdidos</span></div>${cp('Se pagó de más',Q.de_mas)}${cp('Se pagó lo justo o menos',Q.justa)}<p class="pz-foot">Pagar de más no hace perder un partido: hace que ganar pague menos de lo que debería.</p>`:'';
  const causas=cau.length?`<div class="pz-sec"><span>Causas con evidencia</span><span class="m">${nL} PERDIDOS</span></div>${cau.map(x=>`<div class="pz-ab"><div><b>${esc(x.label)}</b><small>${esc(x.detail)}</small></div><span class="m">${x.n}</span><span class="pz-bar"><i class="neg" style="width:${Math.round(100*x.n/nL)}%"></i></span></div>`).join('')}
    <div class="pz-sec"><span>¿Mala compra o mala suerte?</span></div>${Object.keys(JT).filter(k=>J[k]).map(k=>`<div class="pz-tr"><span class="${JT[k][1]}">${JT[k][0]}</span><span class="m">${J[k]} · ${Math.round(100*J[k]/nJ)}%</span></div>`).join('')}
    <div class="pz-sec"><span>Picks con valor: ¿tenían base?</span></div>${res('Con Pinnacle y precio real',b.con_base)}${res('Sin base (precio falso o sin comparar)',b.sin_base)}
    ${compra}<p class="pz-foot">Un pick puede tener varias causas, y se asignan después del resultado: sirven para revisar, nunca para predecir ese partido.</p>`:'';
  const rg=(v,d,u)=>v?` (${pzSg(v[0],d,'')} a ${pzSg(v[1],d,u||'')})`:'', CL={favorable:'pos',desfavorable:'neg',datos:'pe'}, kv=(k,v)=>`<div class="pz-tr"><span>${k}</span><span class="m">${v}</span></div>`;
  const lado=(t,x)=>x&&x.n?kv(t+` <small class="m mut">n=${x.n}</small>`,`cuota ${x.cuota==null?'—':x.cuota.toFixed(2)} · ROI ${pzSg(x.roi,1,'%')}${rg(x.roi_ic95,0,'%')} · CLV ${pzSg(x.clv,2)}`):'';
  // cada señal contra lo que ya decía el precio, con una de cinco clases (server/evidencia.py)
  const sig=s=>s.clase?`<div class="evs"><div class="evs-h"><b>${esc(s.name)}</b><span class="evs-c ${CL[s.clase]||'mut'}">${esc(s.verdict)}</span></div>
    <small>${s.n?`En picks: ${s.pct}% acertado, se esperaba ${s.esperado}% (${s.n}). `:''}${s.todos?`En todos los partidos: ${s.todos.pct}%, se esperaba ${s.todos.esperado}% (${s.todos.n}).`:''}</small>
    ${aliDet('Ver números',`${s.dif_ic95?kv('Diferencia en picks',pzSg(s.dif,1,' pp')+rg(s.dif_ic95,1)):''}${s.todos&&s.todos.dif_ic95?kv('Diferencia en todos los partidos',pzSg(s.todos.dif,1,' pp')+rg(s.todos.dif_ic95,1)):''}${s.p_bh!=null?kv('Probabilidad de verlo por azar (ajustada)',Math.round(100*(s.todos?s.todos.p_bh:s.p_bh))+'%'):''}${lado('Picks con la señal a favor',s.a_favor)}${lado('Picks con la señal en contra',s.en_contra)}${(s.todos||{}).fuera||s.fuera?(f=>kv('¿Mejora a Pinnacle con partidos nuevos?',f.ic95&&f.ic95[1]<0?'sí':f.ic95&&f.ic95[0]>0?'lo empeora':'no se demuestra'))((s.todos||{}).fuera||s.fuera):''}${s.excluidos?kv('Lecturas descartadas','<span class="pe">'+s.excluidos+' de otro pick</span>'):''}`)}</div>`
    :`<div class="pz-tr"><span>${esc(s.name)} <small class="m mut">n=${s.n}</small></span><span class="m mut">${s.pct==null?'—':s.pct+'%'}</span></div>`;
  const V=b.vigilancia, ES={estable:'mut',vigilar:'pe',degradado:'neg','en simulación':'mut','listo para revisión':'pos',descartado:'neg'}, vs=V?V.series.filter(x=>x.estado!=='estable'):[];
  const vig=V?`<div class="pz-sec"><span>Vigilancia</span><span class="m">${V.series.length} SERIES</span></div>${vs.length?vs.map(x=>`<div class="evs"><div class="evs-h"><b>${esc(x.nombre)}</b><span class="evs-c ${ES[x.estado]}">${esc(x.estado==='vigilar'?'En observación':'Degradado')}</span></div><small>${x.metrica==='precio'?`Después de registrarlos, Pinnacle se mueve ${pzSg(x.dif,2,' pp')} en promedio (${x.n} picks).`:`Aciertan ${pzSg(x.dif,1,' pp')} contra lo esperado (${x.n}).`}</small></div>`).join(''):`<p class="pz-foot">Ninguna de las ${V.series.length} series (niveles, mercados, señales y props) rinde peor de lo que prometía el precio con evidencia suficiente. Se revisa en cada actualización.</p>`}
    <div class="pz-sec"><span>Cambios en simulación</span><span class="m">${V.registro.opciones} OPCIONES GUARDADAS</span></div>${V.cambios.map(x=>`<div class="evs"><div class="evs-h"><b>${esc(x.nombre)}</b><span class="evs-c ${ES[x.estado]||'mut'}">${esc(x.estado.charAt(0).toUpperCase()+x.estado.slice(1))}</span></div><small>${x.partidos} de ${x.minimo} partidos mínimos desde el ${esc(x.desde.slice(8))}-dic. ${esc(x.motivo)}</small></div>`).join('')}<p class="pz-foot">${esc(V.nota)}</p>`:'';
  const A=b.auditoria, aud=A?`<div class="pz-sec"><span>Auditoría de la evidencia</span><span class="m">EXPERIMENTO ${A.experimento}</span></div>
    ${aliDet(`Los ${A.precio.n} «errores de precio», uno por uno`,A.precio.causas.map(x=>kv(esc(x.causa.charAt(0).toUpperCase()+x.causa.slice(1)),`${x.n} · ${Math.round(100*x.n/A.precio.n)}%`)).join('')+`<p class="pz-foot">Otros ${A.precio.ganados_igual} picks tenían el mismo defecto y ganaron. Con la probabilidad del cierre tocaba ganar ${Math.round(A.precio.variabilidad.esperados)} de ${A.precio.variabilidad.n} y se ganaron ${A.precio.variabilidad.ganados}: cabe en el azar.</p>`)}
    ${aliDet('Los dos peores mercados',A.mercados.map(m=>`${kv('<b>'+esc(m.nombre)+'</b>',`ROI ${pzSg(m.picks.roi,1,'%')}${rg(m.picks.roi_ic95,0,'%')}`)}${kv('Nuestros picks',`${m.picks.acierto}% · esperado ${m.picks.esperado}% · n=${m.picks.n}`)}${kv('Todos los partidos',`${m.todos.acierto}% · esperado ${m.todos.esperado}% · n=${m.todos.n}`)}`).join('')+`<p class="pz-foot">Entre tantos grupos, el peor saldría cerca de ${pzSg(A.peor_por_azar.media,0,'%')} aunque ninguno tuviera un problema.</p>`)}
    ${aliDet('Quitar señales una por una',`${kv('Pinnacle solo',A.ablacion.pinnacle.toFixed(4))}${kv('Pinnacle con todas las señales',A.ablacion.con_senales.toFixed(4))}${kv('Combinaciones de señales que funcionan',`${A.ablacion.interacciones.pasan} de ${A.ablacion.interacciones.pares}`)}<p class="pz-foot">Error del pronóstico en ${A.ablacion.n} casos que el modelo no había visto. Menos es mejor.</p>`)}
    <p class="pz-foot">${esc(A.barras)}</p>`:'';
  const seg=(x,bad)=>`<div class="pz-tr"><span>${esc(x.label)} <small class="m mut">n=${x.n}</small></span><span class="m ${bad?'neg':'pos'}">${x.hit!=null?x.hit.toFixed(0)+'%':'—'} · ROI ${pzSg(x.roi,1,'%')}${bad&&x.action==='block'?' · bloqueado':''}</span></div>`;
  const GR={GANADO:'✓',PERDIDO:'✕',MEDIO_GANADO:'½',MEDIO_PERDIDO:'½'};
  const rec=r=>{ const good=['mala_suerte','ganada_valor'].includes(r.code), bad=['dato_cruzado'].includes(r.code);
    return `<div class="pz-au"><div class="pz-auh"><span class="m ${r.won?'pos':'neg'}">${GR[r.status]||''}</span><b>${esc(r.label||'')}</b><span class="m ${r.units>0?'pos':r.units<0?'neg':''}">${r.units==null?'':pzSg(r.units,2,'u')}</span></div>
      <div class="pz-aut"><span class="pz-chip ${good?'ok':bad?'no':''}">${esc(r.tag)}</span><small class="m mut">${esc((r.league||'').toUpperCase())} · ${pzAm(r.odds)}${r.book?' '+esc(r.book):''}${r.clv!=null?' · CLV '+pzSg(r.clv,1):''}${r.score?' · '+esc(r.score):''}</small></div>
      <p>${esc(r.detail)}${(r.wrong_signals||[]).length?` Señales que fallaron: ${esc(r.wrong_signals.join(', '))}.`:''}${(r.causas||[]).filter(x=>x.code!=='sin_dato').map(x=>` <b>${esc(x.label)}:</b> ${esc(x.evidencia)}.`).join('')}</p></div>`; };
  document.getElementById('pzl').innerHTML=`
    <section class="pz-stats"><div><b class="m">${b.lost||0}</b><small class="m">PERDIDOS</small></div><div><b class="m neg">${nJ?Math.round(100*(J.error||0)/nJ)+'%':'—'}</b><small class="m">MALA COMPRA</small></div><div><b class="m">${nJ?Math.round(100*(J.bien_perdida||0)/nJ)+'%':'—'}</b><small class="m">BUENA Y PERDIÓ</small></div></section>
    ${causas||`<div class="pz-sec"><span>Por qué se perdió</span><span class="m">${tot(lost)}</span></div>${lost.map(k=>bar(k,'neg')).join('')}`}
    <div class="pz-sec"><span>Por qué se ganó</span><span class="m">${tot(won)}</span></div>${won.map(k=>bar(k,'pos')).join('')}
    ${C.dato_cruzado?`<p class="pz-foot">${C.dato_cruzado} picks tenían un momio sospechoso (casa con los lados cruzados). Ya se filtran: una casa que difiere más de 12 pp del precio justo se ignora.</p>`:''}
    ${typeof aliErrores==='function'?aliErrores(b):''}
    <div class="pz-sec"><span>Señales: ¿agregan algo al precio?</span></div>${(b.signals||[]).map(sig).join('')||'<div class="pz-empty">Sin datos de señales todavía.</div>'}<p class="pz-foot">Acertar 55% no sirve si el precio ya decía 58%. Cada señal se compara con lo que esperaba Pinnacle, con margen de error y corrección por mirar muchas a la vez. Ninguna clase cambia los pesos.</p>
    ${vig}${aud}
    <div class="pz-sec"><span>Lo que más falla</span><span class="m">SE BLOQUEA SOLO</span></div>${(b.fails||[]).map(x=>seg(x,true)).join('')||'<div class="pz-empty">Ningún grupo pierde de forma consistente con suficientes picks todavía.</div>'}${(b.fails||[]).length?'<p class="pz-foot">El bloqueo es precaución, no prueba: entre muchos grupos, alguno sale mal por azar. Quitar el del visitante en fútbol está en simulación.</p>':''}
    <div class="pz-sec"><span>Lo que funciona</span></div>${(b.works||[]).map(x=>seg(x,false)).join('')||'<div class="pz-empty">Todavía no hay grupos con suficientes picks y resultado positivo.</div>'}
    <div class="pz-sec"><span>Últimos picks</span></div>${(b.recent||[]).slice(0,25).map(rec).join('')}
    <p class="pz-foot">Un grupo sólo se bloquea con ${b.min_n} picks o más y un resultado negativo que no se explica por suerte (intervalo de confianza del 95%). Un pick con valor puede perder 45% de las veces y seguir siendo bueno.</p>`;
}

// ---------- En vivo (en Juegos): foto publicada + marcador directo de ESPN cada 30 s
const PZLIVE={timer:null};
function pzSettle(mk, sel, line, h, a, soccer){
  if(h==null||a==null) return null;
  if(mk==='ml'){ if(sel==='draw') return h===a?'ganando':'perdiendo'; const me=sel==='home'?h:a, op=sel==='home'?a:h; return me>op?'ganando':me<op?'perdiendo':(soccer?'perdiendo':'empatando'); }
  if(mk==='spread'&&line!=null){ const me=(sel==='home'?h:a)+Number(line), op=sel==='home'?a:h; return me>op?'ganando':me<op?'perdiendo':'empatando'; }
  if(mk==='total'&&line!=null){ const t=h+a; return sel==='over'?(t>line?'ganando':'perdiendo'):(t<line?'ganando':'perdiendo'); }
  return null;
}
function pzLiveRow(g){
  const soccer=g.sport==='futbol', h=+g.home.score, a=+g.away.score;
  const picks=(g.rec||[]).filter(r=>r.status!=='ANULADO').map(r=>{ const st=pzSettle(r.market,r.selection,r.line,h,a,soccer);
    return `<div class="pz-lp"><span>${r.type==='main'?'Pick':'Sugerencia'} <b>${esc(r.label||'')}</b></span><span class="m ${st==='ganando'?'pos':st==='perdiendo'?'neg':'mut'}" data-lst="${esc(r.market)}|${esc(r.selection)}|${r.line==null?'':r.line}">${st||''}</span></div>`; }).join('');
  return `<a class="pz-row pz-live" data-eid="${esc(g.id)}" data-soccer="${soccer?1:0}" href="#/juego/${encodeURIComponent(g.league)}/${encodeURIComponent(g.id)}">
    <div class="pz-meta m" style="display:flex;justify-content:space-between"><span><i class="pz-dot"></i>${esc((g.league_name||g.league||'').toUpperCase())}</span><span data-ls>${esc(((g.live||{}).text)||'En juego')}</span></div>
    <div class="pz-gm"><div class="pz-gt"><span>${pzTeam(g.away)}</span><b class="m" data-sa>${esc(g.away.score??'')}</b></div><div class="pz-gt"><span>${pzTeam(g.home)}</span><b class="m" data-sh>${esc(g.home.score??'')}</b></div></div>
    ${picks}</a>`;
}
async function pzLivePoll(paths){
  for(const p of paths){
    let j; try{ const r=await fetch(`https://site.api.espn.com/apis/site/v2/sports/${p}/scoreboard`,{cache:'no-store'}); if(!r.ok) continue; j=await r.json(); }catch(e){ continue; }
    (j.events||[]).forEach(ev=>{ const el=document.querySelector(`.pz-live[data-eid="${ev.id}"]`); if(!el) return;
      const comp=(ev.competitions||[])[0]||{}, cs=comp.competitors||[], H=cs.find(c=>c.homeAway==='home'), A=cs.find(c=>c.homeAway==='away');
      if(!H||!A) return; const h=+H.score, a=+A.score;
      el.querySelector('[data-sh]').textContent=H.score; el.querySelector('[data-sa]').textContent=A.score;
      const st=(ev.status||{}).type||{}; const ls=el.querySelector('[data-ls]'); if(ls) ls.textContent=st.state==='post'?'Final':(st.shortDetail||ls.textContent);
      el.querySelectorAll('[data-lst]').forEach(x=>{ const [mk,sel,ln]=x.dataset.lst.split('|'); const s=pzSettle(mk,sel,ln===''?null:Number(ln),h,a,el.dataset.soccer==='1');
        x.textContent=st.state==='post'?(s==='ganando'?'ganó':s==='perdiendo'?'perdió':'push'):(s||''); x.className='m '+(s==='ganando'?'pos':s==='perdiendo'?'neg':'mut'); });
    });
  }
}
const PZ_ESPN={nba:'basketball/nba',nfl:'football/nfl',nhl:'hockey/nhl',mlb:'baseball/mlb',atp:'tennis/atp',wta:'tennis/wta'};
function pzEspnPath(lg){ return PZ_ESPN[lg] || (/^[a-z]+\.[a-z0-9_.]+$/.test(lg||'')?'soccer/'+lg:null); }
async function pzLiveSection(){
  const box=document.getElementById('pzlive'); if(!box) return;
  let d; try{ d=await v4get('/api/live',30000); }catch(e){ d=null; }
  const G0=(d&&d.games)||[], have=new Set(G0.map(g=>String(g.id)));
  // La foto publicada tarda ~15-20 min: un partido que empezó después de ella seguía como «programado».
  // Se agrega aquí con la hora de inicio ya pasada y el marcador sale directo de ESPN (pzLivePoll).
  let H=null; try{ H=await v4get('/api/home',60000); }catch(e){}
  const now=Date.now(), extra=((H&&H.today)||[]).filter(g=>g.state==='pre'&&!have.has(String(g.id))&&g.date&&Date.parse(g.date)<=now+60000&&now-Date.parse(g.date)<4*3600e3)
    .map(g=>Object.assign({}, g, {path:pzEspnPath(g.league), rec:[], live:{text:'Empezando…'}}));
  const G=G0.concat(extra).filter(g=>g.path&&(PZ.sp==='todos'||pzSpOf(g)===PZ.sp));
  if(!G.length){ box.innerHTML=''; return; }
  box.innerHTML=`<div class="pz-sec"><span><i class="pz-dot"></i>En vivo</span><span class="m">${G.length}</span></div>${G.map(pzLiveRow).join('')}`;
  const paths=[...new Set(G.map(g=>g.path).filter(Boolean))];
  clearInterval(PZLIVE.timer); pzLivePoll(paths);
  PZLIVE.timer=setInterval(()=>{ if(!document.getElementById('pzlive')){ clearInterval(PZLIVE.timer); return; } if(!document.hidden) pzLivePoll(paths); }, 30000);
}
{ const _vp = viewPartidos;
  viewPartidos = async function(sp, scope){ PZ.sp=sp||PZ.sp||'todos'; const r=_vp(sp, scope);
    setTimeout(()=>{ const l=document.getElementById('pzl'); if(l&&!document.getElementById('pzlive')){ const b=document.createElement('div'); b.id='pzlive'; l.parentNode.insertBefore(b,l); pzLiveSection(); } },0);
    return r; }; }
setTimeout(()=>{ if(typeof pzBellDot==='function') pzBellDot(); }, 3500);
// el botón del chat se encoge mientras bajas la pantalla (para no tapar los momios)
(function(){ let y=window.scrollY, t=null;
  window.addEventListener('scroll',()=>{ const n=window.scrollY; if(Math.abs(n-y)<6) return;
    document.body.classList.toggle('pz-down', n>y && n>120); y=n; clearTimeout(t); t=setTimeout(()=>document.body.classList.remove('pz-down'),1200); },{passive:true}); })();
// ---------- Fuentes de datos: panel de proveedores (sólo lectura; las llaves nunca llegan a la app)
const PZ_PST={ok:['pos','● Activo'],tope:['pos','● Activo · tope del día'],sin_cupo:['neg','● Sin créditos'],error:['neg','● Con error'],viejo:['neg','● Sin respuesta reciente'],pausa:['mut','◐ En pausa'],en_espera:['mut','◐ En espera'],sin_datos:['mut','○ Sin datos'],sin_llave:['mut','○ Sin llave'],no_conectado:['mut','○ No conectado']};
const pzAgo=ts=>{ if(!ts) return '—'; const m=Math.round((Date.now()/1000-ts)/60); return m<1?'ahora':m<60?`hace ${m} min`:m<1440?`hace ${Math.round(m/60)} h`:`hace ${Math.round(m/1440)} d`; };
async function viewFuentes(){
  $app.innerHTML=`<div class="pz"><header class="pz-ph pz-row0"><h1>Fuentes de datos</h1><a class="m" href="#/rendimiento">RÉCORD ›</a></header>
    <p class="pz-lead">De dónde salen las cuotas y los datos, si están respondiendo, cuánto cupo gratis se usa y si dos fuentes independientes dicen lo mismo.</p>
    <div id="pzl"><div class="skel">Cargando…</div></div></div>`;
  const b=await v4get('/api/proveedores',120000).catch(()=>null); if(!location.hash.startsWith('#/fuentes')) return;
  const el=document.getElementById('pzl');
  if(!b){ el.innerHTML='<div class="pz-empty">Todavía no hay estado publicado de las fuentes. Aparece en la siguiente actualización.</div>'; return; }
  const use=u=>{ if(!u) return ''; if(u.cap_month!=null){ const pct=Math.min(100,Math.round(100*u.used_month/u.free_month));
      return `<div class="pz-tr"><span>Consumo de NRNM este mes</span><span class="m">${u.used_month} / ${u.free_month} ${esc(u.unit||'gratis')} · hoy ${u.used_day}/${u.cap_day}</span></div><span class="pz-bar"><i class="${pct>=90?'neg':'pos'}" style="width:${pct}%"></i></span>${u.remaining!=null?`<div class="pz-tr"><span>Según el proveedor</span><span class="m">${u.used_official!=null?`${Math.round(u.used_official)} usadas · `:''}quedan ${Math.round(u.remaining)}${u.remaining_ts?' · '+pzAgo(u.remaining_ts):''}</span></div>`:''}`; }
    if(u.cap_run!=null) return `<div class="pz-tr"><span>Consultas en la última corrida</span><span class="m">${u.used_run} / ${u.cap_run} (tope propio)</span></div>`; return ''; };
  const prov=p=>{ const s=PZ_PST[p.state]||['mut',p.state];
    return `<section class="pz-info"><div class="pz-sec"><span><b>${esc(p.name)}</b> <small class="m mut">${esc(p.kind)}</small></span><span class="m ${s[0]}">${s[1]}</span></div>
      <p class="pz-foot">${esc(p.gives)}</p>
      <div class="pz-tr"><span>Última respuesta</span><span class="m">${pzAgo(p.last_ok)}</span></div>
      ${p.last_err?`<div class="pz-tr"><span>Último error</span><span class="m neg">${esc(p.last_err)} · ${pzAgo(p.last_err_ts)}</span></div>`:''}
      ${use(p.usage)}
      ${p.key_name?`<div class="pz-tr"><span>Llave</span><span class="m ${p.key_ok?'pos':'mut'}">${p.key_ok?'✓ configurada':'✕ falta'} · ${esc(p.key_name)}</span></div>`:''}
      <p class="pz-foot">${esc(p.note)}<br>Plan: ${esc(p.limit)}. ${esc(p.rights)}</p></section>`; };
  const cv=b.coverage||[], cx=b.cross||{};
  el.innerHTML=`<section class="pz-stats"><div><b class="m ${b.odds_sources_active>=3?'pos':''}">${b.odds_sources_active}/${b.odds_sources_total||3}</b><small class="m">FUENTES DE CUOTAS ACTIVAS</small></div>
      <div><b class="m ${cx.agree_pct>=95?'pos':cx.agree_pct!=null?'neg':''}">${cx.agree_pct==null?'—':cx.agree_pct+'%'}</b><small class="m">COINCIDEN ENTRE FUENTES</small></div>
      <div><b class="m">${cv.reduce((a,x)=>a+x.games,0)}</b><small class="m">PARTIDOS CON CUOTAS (36 H)</small></div></section>
    ${(b.providers||[]).map(prov).join('')}
    <div class="pz-sec"><span>🔁 Cruce entre fuentes</span><span class="m">${cx.pairs||0} PRECIOS COMPARADOS</span></div>
    <p class="pz-foot">Misma casa y mismo resultado, leído por dos fuentes independientes a la misma hora (OddsPapi, The Odds API, TheRundown, BetStack, Betting Data API y SportWizzard contra Pinnacle directo y Action Network). Si difieren más de 2 puntos, una de las dos tiene una cuota vieja o rota.</p>
    ${(cx.items||[]).length?cx.items.map(x=>`<div class="pz-tr"><span>${esc(x.game)} · ${esc(pzBook(x.book))} · ${esc(PZ_SIDE3[x.side]||x.side)}</span><span class="m neg">${esc(x.source||'OddsPapi')} ${x.oddspapi.toFixed(2)} vs ${x.ours.toFixed(2)} · ${x.diff_pp>0?'+':''}${x.diff_pp} pp</span></div>`).join('')
      :`<div class="pz-empty">${cx.pairs?'Todas las cuotas comparadas coinciden.':'Todavía no hay partidos leídos por dos fuentes a la vez.'}</div>`}
    <div class="pz-sec"><span>📊 Cobertura por liga</span><span class="m">PINNACLE · CASAS EE. UU.</span></div>
    ${cv.map(x=>`<div class="pz-tr"><span>${esc(x.league.toUpperCase())} <small class="m mut">${x.games} partidos</small></span><span class="m">${x.pin}/${x.games} · ${x.an}/${x.games}${x.no_fair?` <small class="neg">· ${x.no_fair} sin precio justo</small>`:''}</span></div>`).join('')||'<div class="pz-empty">Sin partidos con cuotas en las últimas 36 h.</div>'}
    ${(b.others||[]).length?`<div class="pz-sec"><span>Otras fuentes (información)</span></div>${b.others.map(o=>`<div class="pz-tr"><span>${esc(o.name)}</span><span class="m ${o.fail&&!o.ok?'neg':'pos'}">${o.ok} ok${o.fail?' · '+o.fail+' fallas':''} · ${pzAgo(o.last_ok)}</span></div>`).join('')}`:''}
    <p class="pz-foot">🔒 ${esc(b.note||'')} Actualizado ${pzAgo(b.updated)}.</p>`;
}
// ---------- Sistemas: reglas fijas medidas contra el precio de CIERRE real (NFL: nflverse; fútbol: Pinnacle) + constructor
const PZ_SV={'NO SE SOSTUVO':['neg','✕ No se sostuvo'],VALIDADO:['pos','✔ Validado'],TENDENCIA:['','≈ Tendencia'],INESTABLE:['mut','↯ Inestable'],'SIN VENTAJA':['neg','✕ Sin ventaja'],'MUESTRA CHICA':['mut','· Muestra chica']};
const PZ_SSIDE={home:'Local',away:'Visitante',draw:'Empate',over:'Over',under:'Under'};
const pzSt=x=>x&&x.n?`${x.w}-${x.l}${x.p?'-'+x.p:''} · ${x.units>0?'+':''}${x.units}u · ROI ${x.roi>0?'+':''}${x.roi}%`:'—';
async function viewSistemas(sp){
  sp = ['futbol','nba','nhl'].includes(sp)?sp:'nfl';
  $app.innerHTML=`<div class="pz"><header class="pz-ph pz-row0"><h1>Sistemas</h1><a class="m" href="#/rendimiento">RÉCORD ›</a></header>
    <div class="pills"><a class="pill ${sp==='nfl'?'on':''}" href="#/sistemas/nfl">🏈 NFL</a><a class="pill ${sp==='futbol'?'on':''}" href="#/sistemas/futbol">⚽ Fútbol</a><a class="pill ${sp==='nba'?'on':''}" href="#/sistemas/nba">🏀 NBA</a><a class="pill ${sp==='nhl'?'on':''}" href="#/sistemas/nhl">🏒 NHL</a></div>
    <p class="pz-lead">Reglas fijas medidas contra el precio de <b>cierre</b> real, con temporadas de entrenamiento y de prueba separadas. Ganarle al cierre es lo difícil: un patrón que no se valida no es una ventaja.</p>
    <div id="pzl"><div class="skel">Cargando…</div></div></div>`;
  const b=await v4get('/api/sistemas',300000).catch(()=>null); if(!location.hash.startsWith('#/sistemas')) return;
  const el=document.getElementById('pzl');
  if(!b||!b[sp]){ el.innerHTML='<div class="pz-empty">Todavía no hay sistemas publicados. Aparecen en la siguiente actualización.</div>'; return; }
  const S=b[sp], V=S.systems||[];
  const cnt=k=>V.filter(x=>x.verdict===k).length;
  const hit=h=>{ const v=PZ_SV[h.verdict]||['mut',h.verdict]; return `<div class="pz-tr"><span>${esc(h.name)} <small class="m">→ ${esc(PZ_SSIDE[h.side]||h.side)}</small></span><span class="m ${v[0]}">${v[1]}${h.roi!=null?` · ${h.roi>0?'+':''}${h.roi}%`:''}</span></div>`; };
  const mrow=m=>{ const good=m.hits.filter(h=>h.verdict==='VALIDADO'||h.verdict==='TENDENCIA'), rest=m.hits.length-good.length;
    return `<a class="pz-info" style="display:block" href="#/juego/${encodeURIComponent(m.league)}/${encodeURIComponent(m.eid)}"><div class="pz-sec"><span><b>${esc(m.away)} @ ${esc(m.home)}</b></span><span class="m">${esc(String(m.date||'').slice(0,10))}</span></div>
      ${m.spread!=null?`<p class="pz-foot">Línea: ${esc(m.home)} ${m.spread>0?'-':'+'}${Math.abs(m.spread)} · Total ${m.total??'—'}${m.wind!=null?` · viento ${m.wind} mph${m.wind_src?' ('+esc(m.wind_src)+')':''}`:''}</p>`:''}${m.odds?`<p class="pz-foot">Pinnacle: ${m.odds.home} · ${m.odds.draw} · ${m.odds.away}</p>`:''}
      ${good.map(hit).join('')||'<div class="pz-empty">Sólo cumple sistemas sin ventaja comprobada.</div>'}${rest&&good.length?`<p class="pz-foot">+${rest} sistemas sin ventaja comprobada.</p>`:''}</a>`; };
  const sys=x=>{ const v=PZ_SV[x.verdict]||['mut',x.verdict];
    const cb=`<label class="m" style="float:right"><input type="checkbox" data-cmp="${esc(x.id)}"> comparar</label>`;
    return `<details class="pz-inc pz-info"><summary class="pz-sec"><span><b>${esc(x.name)}</b> <small class="m mut">${esc({ats:'Hándicap',ml:'Ganador',total:'Total','1x2':'1X2',ou:'Goles 2.5'}[x.market]||x.market)}</small></span><span class="m ${v[0]}">${v[1]}</span></summary>
      <p class="pz-foot">${esc(x.desc)} ${cb}</p>
      <div class="pz-tr"><span>Total <small class="m mut">n=${x.all.n}</small></span><span class="m ${x.all.units>0?'pos':'neg'}">${pzSt(x.all)}</span></div>
      <div class="pz-tr"><span>Entrenamiento</span><span class="m">${pzSt(x.train)}</span></div>
      <div class="pz-tr"><span>Prueba (fuera de muestra)</span><span class="m ${x.test.units>0?'pos':'neg'}">${pzSt(x.test)}${x.test.z!=null?` · z ${x.test.z}`:''}</span></div>
      ${x.perf?`<div class="pz-tr"><span>Calificación <small class="m mut">calidad de la evidencia</small></span><span class="m ${x.score>=70?'pos':x.score<40?'neg':''}"><b>${x.score}/100</b></span></div>
      <div class="pz-tr"><span>Drawdown máximo</span><span class="m">${x.perf.max_dd}u · ${x.perf.seasons_pos}/${x.perf.seasons} ${sp==='nba'||sp==='nhl'?'meses':'temporadas'} en positivo</span></div>
      ${pzSpark((x.perf.curve||[]).map((c,i)=>[i,c[1]]),'tot')}<p class="pz-foot">Unidades acumuladas ${esc(String((x.perf.curve[0]||[])[0]||''))} → ${esc(String((x.perf.curve[x.perf.curve.length-1]||[])[0]||''))}.</p>`:''}
      ${(x.past||[]).length?`<div class="pz-sec"><span>Últimos partidos</span></div>${x.past.map(p=>`<div class="pz-tr"><span>${esc(p.date)} · ${esc(p.game)} <small class="m">${esc(PZ_SSIDE[p.side]||p.side)}</small></span><span class="m ${p.res==='W'?'pos':p.res==='L'?'neg':''}">${p.res} · ${p.units>0?'+':''}${p.units}u</span></div>`).join('')}`:''}</details>`; };
  el.innerHTML=`<section class="pz-stats"><div><b class="m ${cnt('VALIDADO')?'pos':''}">${cnt('VALIDADO')}</b><small class="m">VALIDADOS</small></div><div><b class="m">${cnt('TENDENCIA')}</b><small class="m">TENDENCIAS</small></div><div><b class="m">${(S.n_games||0).toLocaleString('es-MX')}</b><small class="m">PARTIDOS MEDIDOS</small></div></section>
    <p class="pz-foot">Fuente: ${esc(S.source)} · ${esc((S.seasons||[]).join('–'))} · prueba desde ${esc(String(S.test_from))}. Validado = gana en entrenamiento y en prueba con ventaja significativa (z ≥ ${b.rules.z_min}).</p>
    <div class="pz-sec"><span>📅 Partidos que cumplen sistemas</span><span class="m">${(S.matches||[]).length}</span></div>
    ${(()=>{ const ms=S.matches||[], good=ms.filter(m=>m.hits.some(h=>h.verdict==='VALIDADO'||h.verdict==='TENDENCIA')), rest=ms.length-good.length;
      return (good.map(mrow).join('')||'<div class="pz-empty">Ningún partido próximo cumple un sistema con tendencia o validado.</div>')+(rest?`<p class="pz-foot">Otros ${rest} partidos sólo cumplen sistemas sin ventaja comprobada.</p>`:''); })()}
    <div class="pz-sec"><span>📐 Sistemas</span><span class="m">${V.length}</span></div>${V.map(sys).join('')||'<div class="pz-empty">Todavía no hay historial suficiente.</div>'}
    ${S.finder?`<div class="pz-sec"><span>🔎 Buscador de sistemas</span><span class="m">${S.finder.survived} VALIDADOS DE ${S.finder.tested}</span></div>
      <p class="pz-foot">Probó ${S.finder.tested} combinaciones; ${S.finder.train_pass} pasaron el entrenamiento y <b>${S.finder.survived}</b> sobrevivieron la prueba. ${esc(S.finder.rule)}</p>
      ${(S.finder.systems||[]).map(sys).join('')}`:''}
    <div class="pz-sec"><span>⚖️ Comparador de estrategias</span><span class="m">MARCA 2 O 3</span></div><div id="pzcmp"><div class="pz-empty">Abre 2 o 3 sistemas y marca «comparar» en cada uno.</div></div>
    ${(sp==='nba'||sp==='nhl')?`<p class="pz-foot">NBA y NHL se miden con el historial propio de la app (desde noviembre de 2026): se exige ${b.rules.own_min_n||150}+ partidos antes de llamar algo tendencia. La muestra crece sola cada día.</p>`
      :`<div class="pz-sec"><span>🛠️ Constructor</span><span class="m">PRUEBA TU REGLA</span></div><div id="pzbld"><button class="pz-btn" id="bldgo">Abrir constructor</button></div>`}`;
  const bg=document.getElementById('bldgo'); if(bg) bg.onclick=()=>pzBuilder(sp);
  const ALL=[...V,...((S.finder||{}).systems||[])];
  const cmp=()=>{ const ids=[...el.querySelectorAll('[data-cmp]:checked')].map(i=>i.dataset.cmp).slice(0,3), xs=ids.map(i=>ALL.find(x=>x.id===i)).filter(Boolean), box=document.getElementById('pzcmp');
    if(xs.length<2){ box.innerHTML='<div class="pz-empty">Abre 2 o 3 sistemas y marca «comparar» en cada uno.</div>'; return; }
    const row=(lbl,f)=>`<div class="pz-tr"><span>${lbl}</span><span class="m">${xs.map(f).join(' · ')}</span></div>`;
    const best=(f,hi)=>{ const v=xs.map(f); const b=hi?Math.max(...v):Math.min(...v); return v.map(x=>x===b); };
    box.innerHTML=`<section class="pz-info">${xs.map((x,i)=>`<div class="pz-tr"><span><b>${i+1}.</b> ${esc(x.name)}</span><span class="m">${(PZ_SV[x.verdict]||['',x.verdict])[1]}</span></div>`).join('')}
      ${row('Calificación',x=>`${x.score??'—'}/100`)}${row('Partidos',x=>x.all.n)}${row('ROI total',x=>`${x.all.roi>0?'+':''}${x.all.roi}%`)}
      ${row('ROI en prueba',x=>`${x.test.roi>0?'+':''}${x.test.roi}%`)}${row('Unidades',x=>`${x.all.units>0?'+':''}${x.all.units}u`)}
      ${row('Drawdown máx.',x=>x.perf?x.perf.max_dd+'u':'—')}${row('Constancia',x=>x.perf?`${x.perf.seasons_pos}/${x.perf.seasons}`:'—')}
      <p class="pz-foot">Gana la que tenga mejor calificación y ROI en prueba, no la de más unidades: las unidades crecen con la muestra.</p></section>`; };
  el.querySelectorAll('[data-cmp]').forEach(i=>i.onchange=cmp);
}
async function pzBuilder(sp){
  const el=document.getElementById('pzbld'); el.innerHTML='<div class="skel">Cargando partidos históricos…</div>';
  const D=await v4get('/api/sistemas/datos?sport='+sp,3600000).catch(()=>null);
  if(!D||!D.rows){ el.innerHTML='<div class="pz-empty">No se pudieron cargar los datos.</div>'; return; }
  const C={}; D.cols.forEach((c,i)=>C[c]=i);
  const sel=(id,lbl,opts)=>`<label class="pz-fld"><span>${lbl}</span><div><select id="${id}">${opts.map(o=>`<option value="${o[0]}">${o[1]}</option>`).join('')}</select></div></label>`;
  const num=(id,lbl,ph)=>`<label class="pz-fld"><span>${lbl}</span><div><input id="${id}" inputmode="decimal" placeholder="${ph}"></div></label>`;
  const nfl=sp==='nfl';
  el.innerHTML=`<section class="pz-ap">${nfl?
     sel('b_side','Apostar a',[['home','Local'],['away','Visitante'],['fav','Favorito'],['dog','No favorito'],['over','Over'],['under','Under']])+
     sel('b_mk','Mercado',[['ats','Hándicap'],['ml','Ganador']])+num('b_lmin','Puntos que recibe (mín.)','ej. 3')+num('b_lmax','Puntos que recibe (máx.)','ej. 10')+
     sel('b_div','Divisional',[['','Cualquiera'],['1','Sí'],['0','No']])+sel('b_roof','Estadio',[['','Cualquiera'],['o','Aire libre'],['d','Techado']])+
     num('b_wind','Viento mínimo (mph)','ej. 15')+num('b_tmin','Total mínimo','ej. 50')+num('b_prev','Viene de perder por (mín.)','ej. 14')+
     sel('b_po','Fase',[['','Toda'],['0','Temporada regular'],['1','Playoffs']])
    : sel('b_side','Apostar a',[['home','Local'],['draw','Empate'],['away','Visitante'],['over','Over 2.5'],['under','Under 2.5']])+
     num('b_omin','Momio mínimo','ej. 2.0')+num('b_omax','Momio máximo','ej. 3.5')+
     sel('b_lg','Liga',[['','Todas'],['eng.1','Premier'],['esp.1','LaLiga'],['ita.1','Serie A'],['ger.1','Bundesliga'],['fra.1','Ligue 1']])+
     sel('b_last','Último resultado del equipo',[['','Cualquiera'],['W','Ganó'],['D','Empató'],['L','Perdió']])+num('b_str','Derrotas seguidas (mín.)','ej. 2')}
    <button class="pz-btn" id="b_run">Calcular</button></section><div id="b_out"></div>
    <p class="pz-foot">⚠️ Si pruebas muchas combinaciones, alguna saldrá ganadora por pura suerte. Fíjate en la columna de <b>prueba</b>: si ahí no gana, no es una ventaja.</p>`;
  const v=id=>{ const x=document.getElementById(id); return x?x.value:''; }, n=id=>{ const t=v(id); return t===''?null:+t; };
  document.getElementById('b_run').onclick=()=>{
    const res=[], tf=nfl?2019:'2425';
    for(const r of D.rows){ let side=v('b_side'), pnl=null, won=null;
      if(nfl){ const sprd=r[C.spread], fav=sprd>0?'home':sprd<0?'away':null;
        if(side==='fav') side=fav; else if(side==='dog') side=fav?(fav==='home'?'away':'home'):null; if(!side) continue;
        if(v('b_div')!==''&&String(r[C.div])!==v('b_div')) continue;
        if(v('b_roof')==='d'&&!['d','c'].includes(r[C.roof])) continue; if(v('b_roof')==='o'&&!['o'].includes(r[C.roof])) continue;
        if(n('b_wind')!=null&&!(r[C.wind]>=n('b_wind'))) continue; if(n('b_tmin')!=null&&!(r[C.total]>=n('b_tmin'))) continue;
        if(v('b_po')!==''&&String(r[C.playoff])!==v('b_po')) continue;
        const res_=r[C.hs]-r[C.as];
        if(side==='over'||side==='under'){ if(r[C.total]==null) continue; const t=r[C.hs]+r[C.as]-r[C.total]; const vv=side==='over'?t:-t; won=vv>0?1:vv<0?0:null; pnl=won==null?0:won?100/110:-1; }
        else{ const recv=side==='home'?-sprd:sprd;
          if(n('b_lmin')!=null&&!(recv>=n('b_lmin'))) continue; if(n('b_lmax')!=null&&!(recv<=n('b_lmax'))) continue;
          const prev=side==='home'?r[C.hprev]:r[C.aprev]; if(n('b_prev')!=null&&!(prev!=null&&prev<=-n('b_prev'))) continue;
          const m=side==='home'?res_:-res_;
          if(v('b_mk')==='ml'){ const d=side==='home'?r[C.hml]:r[C.aml]; if(!d) continue; won=m>0?1:0; pnl=m>0?d-1:-1; }
          else{ const vv=m+recv; won=vv>0?1:vv<0?0:null; pnl=won==null?0:won?100/110:-1; } }
        res.push([r[C.season]>=tf,won,pnl]);
      } else {
        if(v('b_lg')&&r[C.league]!==v('b_lg')) continue;
        const d={home:r[C.ph],draw:r[C.pd],away:r[C.pa],over:r[C.po],under:r[C.pu]}[side]; if(!d) continue;
        if(n('b_omin')!=null&&!(d>=n('b_omin'))) continue; if(n('b_omax')!=null&&!(d<=n('b_omax'))) continue;
        const team=side==='away'?'a':'h';
        if(v('b_last')&&r[C[team+'last']]!==v('b_last')) continue; if(n('b_str')!=null&&!(r[C[team+'ls']]>=n('b_str'))) continue;
        const out=r[C.hg]>r[C.ag]?'home':r[C.hg]<r[C.ag]?'away':'draw', t=r[C.hg]+r[C.ag];
        won=side==='over'?t>2.5:side==='under'?t<2.5:out===side; pnl=won?d-1:-1; res.push([r[C.season]>=tf,won?1:0,pnl]);
      } }
    const agg=a=>{ const w=a.filter(x=>x[1]===1).length,l=a.filter(x=>x[1]===0).length,u=a.reduce((s,x)=>s+x[2],0); return {n:a.length,w,l,p:a.length-w-l,units:+u.toFixed(1),roi:a.length?+(100*u/a.length).toFixed(1):null}; };
    const A=agg(res), Tr=agg(res.filter(x=>!x[0])), Te=agg(res.filter(x=>x[0]));
    const ok=A.n>=60&&Tr.units>0&&Te.units>0;
    document.getElementById('b_out').innerHTML=`<section class="pz-info"><div class="pz-tr"><span>Total <small class="m mut">n=${A.n}</small></span><span class="m ${A.units>0?'pos':'neg'}">${pzSt(A)}</span></div>
      <div class="pz-tr"><span>Entrenamiento</span><span class="m">${pzSt(Tr)}</span></div><div class="pz-tr"><span>Prueba (desde ${tf})</span><span class="m ${Te.units>0?'pos':'neg'}">${pzSt(Te)}</span></div>
      <p class="pz-foot">${A.n<60?'Muestra chica: no se puede concluir.':ok?'Gana en las dos mitades: vale la pena vigilarlo, pero todavía no es una ventaja comprobada.':'No se sostiene contra el cierre.'} Hándicap y total se miden a −110.</p></section>`;
  };
}

async function pzSis(d){
  const el=document.getElementById('pzsis'); if(!el||!d||!d.game) return;
  const sp=['nfl','nba','nhl'].includes(d.game.league)?d.game.league:['eng.1','esp.1','ita.1','ger.1','fra.1'].includes(d.game.league)?'futbol':null; if(!sp) return;
  let b; try{ b=await v4get('/api/sistemas',300000); }catch(e){ return; }
  const m=((b[sp]||{}).matches||[]).find(x=>String(x.eid)===String(d.game.id)); if(!m) return;
  const good=m.hits.filter(h=>h.verdict==='VALIDADO'||h.verdict==='TENDENCIA'), rest=m.hits.length-good.length;
  const nm=s=>s==='home'?pzTeam(d.game.home):s==='away'?pzTeam(d.game.away):(PZ_SSIDE[s]||s);
  el.innerHTML=`<section class="pz-info"><div class="pz-k m">📐 SISTEMAS · ${m.hits.length}</div>
    ${good.map(h=>{ const v=PZ_SV[h.verdict]; return `<div class="pz-tr"><span>${esc(h.name)} <small class="m">→ ${esc(nm(h.side))}</small></span><span class="m ${v[0]}">${v[1]} · ${h.roi>0?'+':''}${h.roi}% · n=${h.n}</span></div>`; }).join('')||'<p class="pz-foot">Sólo cumple sistemas sin ventaja comprobada contra el cierre.</p>'}
    ${rest&&good.length?`<p class="pz-foot">+${rest} sistemas sin ventaja comprobada.</p>`:''}
    <p class="pz-foot">Récord histórico contra el precio de cierre. Ningún sistema decide el pick: es contexto. <a href="#/sistemas/${sp}">Ver todos ›</a></p></section>`;
}

// ---------- Lectura del mercado: movimiento de Pinnacle x boletos / dinero (Action Network), con gráfica de la línea
function pzSpark(ser, unit){
  if(!ser||ser.length<2) return '';
  const W=300,H=56,P=4, xs=ser.map(p=>p[0]), ys=ser.map(p=>p[1]);
  const x0=Math.min(...xs),x1=Math.max(...xs), span=unit==='prob'?0.06:2, mid=(Math.min(...ys)+Math.max(...ys))/2, y0=Math.min(Math.min(...ys),mid-span/2), y1=Math.max(Math.max(...ys),mid+span/2), dy=(y1-y0)||1, dx=(x1-x0)||1;
  const X=t=>P+(W-2*P)*(t-x0)/dx, Y=v=>H-P-(H-2*P)*(v-y0)/dy;
  let d=''; ser.forEach((p,i)=>{ const x=X(p[0]); d+= i?` H${x.toFixed(1)} V${Y(p[1]).toFixed(1)}`:`M${x.toFixed(1)} ${Y(p[1]).toFixed(1)}`; });
  d+=` H${W-P}`;
  const f=v=>unit==='prob'?Math.round(v*100)+'%':(v>0&&unit!=='tot'?'+':'')+v;
  return `<svg viewBox="0 0 ${W} ${H}" width="100%" height="${H}" role="img" aria-label="Línea de Pinnacle"><path d="${d}" fill="none" stroke="currentColor" stroke-width="2" class="pos"/>
    <text x="${P}" y="${H-1}" font-size="10" fill="currentColor" opacity=".6">${f(ser[0][1])}</text><text x="${W-P}" y="10" font-size="10" text-anchor="end" fill="currentColor" opacity=".8">${f(ser[ser.length-1][1])}</text></svg>`;
}
function pzLectura(d){
  const L=d.lectura; if(!L||!L.length) return '';
  const MK={ml:'Ganador',spread:d.game.sport==='futbol'?'Hándicap':'Hándicap',total:'Total'};
  const bar=(x,s)=>{ const t=x.tickets[s], m=x.money[s]; if(t==null&&m==null) return '';
    return `<div class="pz-tr"><span>${esc(x.names[s])}</span><span class="m">${t!=null?t+'% boletos':''}${m!=null?` · <b class="${m-(t||0)>=10?'pos':''}">${m}% dinero</b>`:''}</span></div>`; };
  const one=x=>`<div class="pz-sec"><span>${esc(MK[x.market]||x.market)}</span><span class="m ${x.side?'pos':''}">${x.side?'→ '+esc(x.names[x.side]):'SIN DIRECCIÓN'}${x.rlm?' · CONTRA EL PÚBLICO':''}</span></div>
    ${pzSpark(x.series, x.market==='ml'?'prob':x.market==='total'?'tot':'pts')}
    ${bar(x,x.market==='total'?'over':'home')}${bar(x,x.market==='total'?'under':'away')}
    <p class="pz-foot">${esc(x.text.join(' '))} <b>${esc(x.verdict)}</b></p>`;
  return `<section class="pz-info"><div class="pz-k m">📈 LECTURA DEL MERCADO</div>${L.map(one).join('')}
    <p class="pz-foot">Gráfica: línea de Pinnacle desde que abrió (en Ganador, probabilidad sin margen del ${esc(pzTeam(d.game.home))}). Boletos y dinero: Action Network (casas de EE. UU.). En el récord, apostar contra el movimiento fue 72-86 (−32u): el Reporte ya no lo permite.</p></section>`;
}
// ---------- Rachas y posiciones (NFL: ATS/O-U de la temporada; fútbol: tabla; NBA/NHL: tabla de ESPN)
const pzNorm=s=>String(s||'').toLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g,'').replace(/[^a-z0-9 ]/g,' ').split(/\s+/).filter(w=>w&&!['fc','cf','ac','as','sc','club','de','the','afc','ss','sv','vfb','1'].includes(w));
const pzSimT=(a,b)=>{ const A=new Set(pzNorm(a)), B=pzNorm(b); return B.filter(w=>A.has(w)).length; };
const PZ_NFLAB={WSH:'WAS',LAR:'LA',JAC:'JAX'};
async function pzRachas(d){
  const el=document.getElementById('pzrac'); if(!el||!d||!d.game) return;
  const g=d.game, lg=g.league; let b; try{ b=await v4get('/api/rachas',600000); }catch(e){ return; }
  if(!b) return;
  const side=k=>g[k]||{}, rows=[];
  let body='';
  if(lg==='nfl'&&b.nfl&&b.nfl.teams){
    const T=k=>b.nfl.teams[PZ_NFLAB[side(k).abbr]||side(k).abbr];
    const ta=T('away'), th=T('home'); if(!ta||!th) return;
    const r=(lbl,ka)=>`<div class="pz-pv-st"><b class="m">${esc(ta[ka])}</b><span>${lbl}</span><b class="m">${esc(th[ka])}</b></div>`;
    const l5=t=>t.last5.map(x=>`<div class="pz-pv-g"><i class="m ${x.res==='G'?'pos':x.res==='P'?'neg':''}">${x.res}</i><small class="m">${esc(x.where)} ${esc(x.opp)}</small><small class="m">${esc(x.score)} ${x.ats}</small></div>`).join('');
    body=`<div class="pz-sec"><span>Temporada ${b.nfl.season}</span><span class="m">${esc(pzTeam(g.away).toUpperCase())} · ${esc(pzTeam(g.home).toUpperCase())}</span></div>
      ${r('Récord','record')}${r('Contra el hándicap','ats')}${r('Over / Under','ou')}${r('ATS de local','home_ats')}${r('ATS de visitante','away_ats')}${r('ATS como favorito','fav_ats')}${r('ATS como no favorito','dog_ats')}
      <div class="pz-sec"><span>Últimos 5 · ${esc(pzTeam(g.away))}</span><span class="m">✓ CUBRIÓ</span></div><div class="pz-pv-dots">${l5(ta)}</div>
      <div class="pz-sec"><span>Últimos 5 · ${esc(pzTeam(g.home))}</span></div><div class="pz-pv-dots">${l5(th)}</div>`;
  } else if(b.futbol&&b.futbol.tables&&b.futbol.tables[lg]){
    const tab=b.futbol.tables[lg];
    const find=k=>{ let best=null,sc=0; tab.forEach(t=>{ const v=pzSimT(t.team,side(k).name); if(v>sc){sc=v;best=t;} }); return best; };
    const ta=find('away'), th=find('home'); if(!ta||!th||ta===th) return;
    const r=(lbl,ka,f)=>`<div class="pz-pv-st"><b class="m">${esc(f?f(ta[ka]):ta[ka])}</b><span>${lbl}</span><b class="m">${esc(f?f(th[ka]):th[ka])}</b></div>`;
    body=`<div class="pz-sec"><span>Tabla ${esc(String(b.futbol.season).replace(/(..)(..)/,'20$1-$2'))}</span><span class="m">${esc(pzTeam(g.away).toUpperCase())} · ${esc(pzTeam(g.home).toUpperCase())}</span></div>
      ${r('Posición','pos',v=>v+'°')}${r('Puntos','pts')}${r('G-E-P','rec')}${r('Diferencia de goles','dg',v=>(v>0?'+':'')+v)}${r('De local (G-E-P)','home')}${r('De visitante (G-E-P)','away')}${r('Partidos con +2.5 goles','o25',v=>v+'%')}${r('Últimos 5','form')}
      <details class="pz-inc"><summary class="pz-sec"><span>Tabla completa</span><span class="m">›</span></summary>${tab.map(t=>`<div class="pz-tr ${t===ta||t===th?'pos':''}"><span>${t.pos}. ${esc(t.team)}</span><span class="m">${t.pts} pts · ${esc(t.rec)} · ${t.dg>0?'+':''}${t.dg}</span></div>`).join('')}</details>`;
  } else if(b.standings&&b.standings[lg]){
    const st=b.standings[lg], T=k=>st.find(x=>x.id===String(side(k).id))||st.find(x=>x.abbr===side(k).abbr);
    const ta=T('away'), th=T('home'); if(!ta||!th) return;
    const r=(lbl,ka)=>ta[ka]==null&&th[ka]==null?'':`<div class="pz-pv-st"><b class="m">${esc(ta[ka]??'—')}</b><span>${lbl}</span><b class="m">${esc(th[ka]??'—')}</b></div>`;
    const rec=t=>`${t.w??'—'}-${t.l??'—'}${t.otl?'-'+t.otl:''}`;
    body=`<div class="pz-sec"><span>Tabla</span><span class="m">${esc(pzTeam(g.away).toUpperCase())} · ${esc(pzTeam(g.home).toUpperCase())}</span></div>
      <div class="pz-pv-st"><b class="m">${esc(rec(ta))}</b><span>Récord</span><b class="m">${esc(rec(th))}</b></div>${r('Conferencia / grupo','group')}${r('Puntos','pts')}${r('% victorias','pct')}${r('De local','home')}${r('De visitante','road')}${r('Últimos 10','l10')}${r('Racha','streak')}`;
  }
  if(!body) return;
  el.innerHTML=`<section class="pz-info"><div class="pz-k m">📊 RACHAS Y POSICIONES</div>${body}<p class="pz-foot">${esc(b.note||'')}</p></section>`;
}

// ---------- NBA / NHL: props por casa (apertura → actual, mejor momio, justo, EV), mercados por periodo, comparador y CLV
const PZ_PK={pts:'Puntos',reb:'Rebotes',ast:'Asistencias',fg3:'Triples',stl:'Robos',blk:'Bloqueos',tov:'Pérdidas',pr:'Pts+Reb',pa:'Pts+Ast',ar:'Ast+Reb',pra:'PRA',sb:'Robos+Bloq',dd:'Doble-doble',td3:'Triple-doble',
  goals:'Gol',goals2:'2+ goles',goals3:'3+ goles',shots:'Tiros a gol',ppp:'Puntos en PP',saves:'Atajadas',blk_shots:'Tiros bloqueados'};
const pzAmS=a=>a==null?'—':(a>0?'+':'')+a;
async function pzNbaNhl(d, tab, mk){
  const el=document.getElementById('pznh'); if(!el||!d||!d.game||!['nba','nhl'].includes(d.game.league)||(STATIC&&d.game.state==='post')) return;      // el tablero sólo se publica mientras el partido no termina
  let b; try{ b=await v4get(`/api/nbanhl/${d.game.league}/${d.game.id}`,300000); }catch(e){ return; }
  if(!b||(!(b.props||[]).length&&!Object.keys(b.game||{}).length)) return;
  tab=tab||'props';
  const keys=[...new Set((b.props||[]).map(x=>x.key))]; mk=mk||keys[0];
  const tabs=[['props','Props'],['juego','Partido'],['comp','Comparador'],['clv','CLV']].map(([k,t])=>`<a class="pill ${tab===k?'on':''}" href="javascript:void 0" data-nt="${k}">${t}</a>`).join('');
  let body='';
  if(tab==='props'){
    const rows=(b.props||[]).filter(x=>x.key===mk);
    body=`<div class="pills">${keys.map(k=>`<a class="pill ${k===mk?'on':''}" href="javascript:void 0" data-nk="${k}">${esc(PZ_PK[k]||k)}</a>`).join('')}</div>`+
      rows.map(x=>{ const o=x.best.over, u=x.best.under, href=x.aid?`#/prop/${d.game.league}/${d.game.id}/${x.aid}/${x.key}`:null;
        const ev=(v,r)=>v==null?'':r===false&&v>0?` <b class="mut">${v>0?'+':''}${v.toFixed(1)}% sin respaldo</b>`:` <b class="${v>0?'pos':'neg'}">${v>0?'+':''}${v.toFixed(1)}%</b>`;
        return `<${href?'a':'div'} class="pz-cc" ${href?`href="${href}"`:''}><span><b>${esc(x.player||'')}</b> · ${esc(PZ_PK[x.key]||x.key)} ${x.line}<br><small class="m">${x.n_books} ${x.n_books===1?'casa':'casas'}${x.move?` · ${esc(x.move.book)} ${pzAmS(x.move.open)}→${pzAmS(x.move.now)}`:''}</small></span>
          <span class="m">Más ${o?`${pzAmS(o.price)} ${esc(o.book)}${ev(o.ev,o.respaldo)}`:'—'}<br>Menos ${u?`${pzAmS(u.price)} ${esc(u.book)}${ev(u.ev,u.respaldo)}`:'—'}</span>
          <span class="m">${x.fair!=null?`Justo: Más ${Math.round(x.fair*100)}% (${esc(x.fair_src)})`:'Sin precio justo: no hay EV'}${x.alts.length?` · alternas: ${x.alts.slice(0,4).map(a=>`${a.line+.5}+ ${pzAmS(a.over)}`).join(', ')}`:''}</span></${href?'a':'div'}>`; }).join('');
  } else if(tab==='juego'){
    const G=b.game||{}, pers=['partido',...(b.periods||[])].filter(p=>G[p]);
    const SD={home:pzTeam(d.game.home),away:pzTeam(d.game.away),over:'Más',under:'Menos',draw:'Empate'};
    body=pers.map(p=>`<div class="pz-sec"><span>${esc(p==='partido'?'Partido completo':(b.period_names[p]||p))}</span></div>`+
      Object.entries(G[p]).map(([m,sides])=>Object.entries(sides).map(([sd,x])=>{ const bs=x.books.filter(r=>r.now.line===x.line);
        return `<div class="pz-tr"><span>${esc(b.market_names[m]||m)} · ${esc(SD[sd]||sd)}${x.line!=null?` ${x.line>0&&m==='spread'?'+':''}${x.line}`:''}<br><small class="m">${bs.slice(0,4).map(r=>`${esc(r.book)} ${r.open.dec&&r.open.dec!==r.now.dec?r.open.dec+'→':''}${r.now.dec||'—'}${r.close?` (cierre ${r.close.dec})`:''}`).join(' · ')}</small></span><span class="m">${x.best?`mejor ${x.best.dec} ${esc(x.best.book)}`:''}</span></div>`; }).join('')).join('')).join('')
      ||'<div class="pz-empty">Sin mercados del partido guardados todavía.</div>';
  } else if(tab==='comp'){
    body=(b.discrepancies||[]).map(x=>`<div class="pz-tr"><span>${esc(x.player||'')} · ${esc(PZ_PK[x.key]||x.key)}</span><span class="m">${esc(x.text)}</span></div>`).join('')
      ||`<div class="pz-empty">Las casas y proveedores coinciden en este partido (${esc((b.sources||[]).join(', '))}).</div>`;
  } else {
    body=(b.clv||[]).map(x=>`<div class="pz-tr"><span>${esc(x.player)} · ${esc(PZ_PK[x.key]||x.key)} ${x.side==='over'?'Más':'Menos'} ${x.line}</span><span class="m">${pzAmS(x.price)} ${esc(x.book||'')} · cierre ${pzAmS(x.close)}${x.clv_pp!=null?` · <b class="${x.clv_pp>0?'pos':'neg'}">CLV ${x.clv_pp>0?'+':''}${x.clv_pp} pp</b>`:''}</span></div>`).join('')
      ||'<div class="pz-empty">No hay props con valor registrados en este partido.</div>';
  }
  el.innerHTML=`<section class="pz-info"><div class="pz-k m">${d.game.league==='nba'?'🏀':'🏒'} MERCADOS Y PROPS · ${esc((b.sources||[]).join(' · ')||'sin fuentes')}</div><div class="pills">${tabs}</div>${body}<p class="pz-foot">${esc(b.note||'')}</p></section>`;
  el.querySelectorAll('[data-nt]').forEach(a=>a.onclick=()=>pzNbaNhl(d,a.dataset.nt,mk));
  el.querySelectorAll('[data-nk]').forEach(a=>a.onclick=()=>pzNbaNhl(d,'props',a.dataset.nk));
}


// =================== Barra de temas: un tema a la vez, fija arriba ===================
function gxTopics(id, defs, def){
  defs=defs.filter(d=>d&&d[2]); if(!defs.length) return '';
  let on; try{ on=sessionStorage.getItem('gxt:'+id)||def; }catch(e){ on=def; }
  if(!defs.some(d=>d[0]===on)) on=defs[0][0];
  return `<div class="gx-topics" data-gxt="${id}"><div class="gx-tbar" role="tablist">${defs.map(d=>`<button type="button" role="tab" data-k="${d[0]}" class="${d[0]===on?'on':''}">${d[1]}</button>`).join('')}</div>
    ${defs.map(d=>`<div class="gx-pane" data-k="${d[0]}" ${d[0]===on?'':'hidden'}>${d[2]}</div>`).join('')}</div>`;
}
document.addEventListener('click',e=>{
  const b=e.target.closest('.gx-tbar button'); if(!b) return;
  const w=b.closest('.gx-topics'), k=b.dataset.k; if(!w) return;   // el Centro NBA usa la misma barra con su propio manejador
  w.querySelectorAll(':scope > .gx-tbar button').forEach(x=>x.classList.toggle('on',x===b));
  w.querySelectorAll(':scope > .gx-pane').forEach(p=>{ p.hidden=p.dataset.k!==k; });
  try{ sessionStorage.setItem('gxt:'+w.dataset.gxt,k); }catch(err){}
  b.scrollIntoView({block:'nearest',inline:'center',behavior:'smooth'});
  const y=w.getBoundingClientRect().top+window.scrollY-64; if(window.scrollY>y) window.scrollTo({top:y,behavior:'smooth'});
});

// =================== Liquid glass: Mejores precios y Confianza ===================
const GX_COMP={pinnacle:['#5ac8fa','Pinnacle'],precio_real:['#64d2ff','Precio real'],valor:['#30d158','Valor'],mercado:['#ffd60a','Mercado'],
  alineaciones:['#bf5af2','Alineaciones'],historial:['#ff9f0a','Historial'],datos:['#ff6482','Datos']};
const gxSign=(x,d=1)=>x==null?'—':(x>0?'+':'')+Number(x).toFixed(d);
const gxTime=ts=>{ try{ const d=new Date(ts*1000), t=new Date(); const same=d.toDateString()===t.toDateString();
  return (same?'Hoy':d.toLocaleDateString('es-MX',{weekday:'short',day:'numeric'}))+' · '+d.toLocaleTimeString('es-MX',{hour:'numeric',minute:'2-digit'}); }catch(e){ return ''; } };
const gxSeg=(id,opts,on)=>`<div class="gx-seg" data-seg="${id}">${opts.map(([k,l])=>`<button type="button" data-k="${k}" class="${k===on?'on':''}">${l}</button>`).join('')}</div>`;
function gxWire(root,id,fn){ const s=root.querySelector(`[data-seg="${id}"]`); if(!s) return;
  s.addEventListener('click',e=>{ const b=e.target.closest('button'); if(!b) return; s.querySelectorAll('button').forEach(x=>x.classList.toggle('on',x===b)); fn(b.dataset.k); }); }

// ---------- Ficha del pick (server/ficha.py): cinco conceptos por separado, en un desplegable dentro del análisis
const FI_L=x=>x?`${x.linea!=null?(x.linea>0?'+':'')+x.linea+' ':''}${pzAm(x.momio)}`:'—';
const fiAgo=m=>m==null?'—':m<60?`hace ${m} min`:m<2880?`hace ${Math.round(m/60)} h`:`hace ${Math.round(m/1440)} días`;
function gxFicha(f){
  if(!f) return ''; const p=f.probabilidad, c=f.cuota, v=f.ventaja, i=f.incertidumbre, q=f.datos, h=f.historico, sg=x=>(x>0?'+':'')+Number(x).toFixed(1);
  const row=(t,b,s,cl='')=>`<div class="gx-dr"><span>${t}</span><b class="m ${cl}">${b}</b>${s?`<small>${s}</small>`:''}</div>`;
  const five=f.apuesta?[
    row('Probabilidad estimada', p.p==null?'—':pzPc(p.p,1), p.p==null?esc(p.nota):`${esc(p.fuente)} · la cuota implica ${pzPc(p.implicita,1)}`),
    row('Cuota justa → disponible', `${c.justa?c.justa.toFixed(2):'—'} → ${c.disponible.toFixed(2)}`, `${esc(f.apuesta.book||'—')}${c.minima?` · sirve desde ${c.minima.toFixed(2)}`:''}`),
    row('Valor esperado (EV)', v.ev==null?'sin calcular':sg(v.ev)+'%', v.ev==null?'sin Pinnacle en esta línea no se calcula':`se exige ${v.exige} %${v.rango?` · con el margen de error: ${sg(v.rango.bajo)} a ${sg(v.rango.alto)} %`:''}`, v.ev==null?'':v.ev>=v.exige?'pos':v.ev>0?'amb':'neg'),
    row('Incertidumbre', i?`± ${i.error_calibracion_pp} pp`:'—', i?`entre ${i.bajo} % y ${i.alto} %${i.medido_en&&i.medido_en.n?` · medido en ${i.medido_en.n} casos`:''}`:'sin medición para este mercado'),
    row('Calidad de los datos', `${q.ok} de ${q.de}`, q.lista.filter(x=>x.g==='datos'&&x.ok!==true).map(x=>(x.ok===false?'falla: ':'sin dato: ')+esc(x.t.toLowerCase())).join(' · ')||'todo comprobado', q.ok===q.de?'pos':'amb'),
    row('Rendimiento comparable', h?`${esc(h.record)} · ${h.units>0?'+':''}${h.units}u`:'—', h?`${esc(h.tipo)} · ${h.estado==='bloqueado'?'por esto está bloqueado':h.estado==='sin prueba'?'muestra chica: no prueba nada':h.estado==='negativo'?'pierde en el récord':'positivo en el récord'}`:'sin picks comparables calificados')
  ].join(''):'';
  const eq=['away','home'].map(k=>{ const x=(f.lados||{})[k]; if(!x) return ''; const nm=(a,cl)=>a.slice(0,6).map(j=>`<span class="gx-pl ${cl}">${j.clave?'⭐ ':''}${esc(j.nombre)}</span>`).join('');
    return `<div class="fi-eq"><b>${esc(x.equipo||'')}</b><small>Alineación: ${esc(x.alineacion||'sin publicar')}</small><div class="gx-pls">${nm(x.fuera,'out')}${nm(x.duda,'dd')}${!x.fuera.length&&!x.duda.length?'<small class="mut">Sin bajas reportadas</small>':''}</div></div>`; }).join('');
  const li=(a,cl,s)=>(a||[]).map(x=>`<li class="${cl}">${s} ${esc(x)}</li>`).join('');
  const ES={APROBADO:'pos',ESPERAR:'amb',PASS:'mut',INVALIDADO:'neg'};
  const reg=(f.registrados||[]).map(r=>`<div class="fi-reg"><b class="${ES[r.estado]||''}">${esc(r.estado)}</b> <span>${esc(r.label)} <span class="m">${pzAm(r.odds)} ${esc(r.book||'')}</span></span><small>Registrado antes en el récord · ${esc(r.motivo)}</small></div>`).join('');
  return `${reg}<details class="gx-read fi"><summary>Por qué: ${esc(f.estado.toLowerCase())}</summary>
    <p class="fi-mot"><b class="${ES[f.estado]||''}">${esc(f.estado)}</b> ${esc(f.motivo||'')}</p>
    <div class="gx-det">${five}</div>
    ${f.riesgo?`<p class="fi-ri"><b>Riesgo principal.</b> ${esc(f.riesgo)}</p>`:''}
    ${(f.favor||[]).length||(f.contra||[]).length?`<ul class="pz-rp-l">${li(f.favor,'pos','✓')}${li(f.contra,'neg','✕')}</ul>`:''}
    ${eq}
    ${f.apertura?`<div class="gx-dr"><span>Desde la apertura</span><b class="m">${FI_L(f.apertura.antes)} → ${FI_L(f.apertura.ahora)}</b><small>precio de Pinnacle</small></div>`:''}
    ${(f.falta||[]).length?`<p class="fi-ri"><b>Falta confirmar.</b> ${f.falta.map(esc).join(' · ')}</p>`:''}
    <p class="gx-hint">Última actualización: ${(f.fuentes||[]).map(x=>`${esc(x.fuente.replace(' (guest API)',''))} ${esc(gxTime(x.ts))}`).join(' · ')||'sin hora de fuente'}</p></details>`;
}
// ---------- Picks ya registrados, revisados con los precios de esta corrida (/api/estados)
async function pzRevision(el, sp){
  if(!el) return; const b=await v4get('/api/estados',60000).catch(()=>null); if(!b) return;
  const spOf=l=>({nba:'nba',nfl:'nfl',nhl:'nhl',mlb:'mlb',atp:'tenis',wta:'tenis'})[l]||'futbol', now=Date.now()/1000;
  const P=(b.picks||[]).filter(p=>p.start_ts>now&&(sp==='todos'||spOf(p.league)===sp));
  const T={APROBADO:['✅ Siguen aprobados','pos'],ESPERAR:['⏳ Esperar','amb'],PASS:['Ya no: pass','mut'],INVALIDADO:['✕ Invalidados','neg']};
  const row=p=>`<a class="fi-rv" href="#/juego/${encodeURIComponent(p.league)}/${encodeURIComponent(p.eid)}"><div><b>${esc(p.label)}</b><small class="m">${esc(p.away)} @ ${esc(p.home)} · ${esc(gxTime(p.start_ts))}</small><small>${esc(p.motivo)}</small></div><span class="m">${pzAm(p.odds)}<small>${esc(p.book||'')}</small></span></a>`;
  const F=(b.fuentes||[]).map(f=>`<div class="pz-tr"><span>${esc(f.fuente)} <small class="m">${esc(f.usa)}</small></span><span class="m ${f.estado==='vigente'?'pos':'neg'}">${f.ts?esc(gxTime(f.ts)):'sin dato'}${f.estado==='vieja'?' · vieja':''}</span></div>`).join('');
  el.innerHTML=(P.length?`<details class="pz-inc"><summary class="pz-sec"><span>📋 Picks ya registrados, revisados ahora</span><span class="m">${P.length} ›</span></summary>
      <p class="pz-foot">Se revisan con los precios de cada actualización. Un pick invalidado deja de ser recomendación, pero su registro no se toca y cuenta en el récord.</p>
      ${Object.keys(T).map(k=>{ const L=P.filter(p=>p.estado===k); return L.length?`<div class="fi-h ${T[k][1]}">${T[k][0]} · ${L.length}</div>${L.map(row).join('')}`:''; }).join('')}</details>`:'')+
    `<details class="pz-inc"><summary class="pz-sec"><span>🕒 Última actualización de cada fuente</span><span class="m">›</span></summary>${F}<p class="pz-foot">${esc(b.nota||'')}</p></details>`;
}

async function viewPrecios(){
  $app.innerHTML=`<div class="pz gx"><div class="gx-aura"></div>
    <div class="gx-hero"><span class="gx-kicker">Price shopping</span><h1 class="gx-title">Mejores <em>precios</em></h1>
      <p class="gx-sub">El precio justo de Pinnacle contra lo que paga cada casa. Sirve para comprar mejor: que un precio salga aquí no lo vuelve un pick aprobado.</p></div>
    <div id="gxb"><div class="gx-card gx-skel">Cargando precios…</div></div></div>`;
  const b=await v4get('/api/precios',120000).catch(()=>null); if(!location.hash.startsWith('#/precios')) return;
  const el=document.getElementById('gxb');
  if(!b){ el.innerHTML='<div class="gx-card gx-empty"><b>Sin precios todavía</b><span>Se publican en la próxima actualización.</span></div>'; return; }
  const ST={valor:['PRECIO CON VALOR','v'],confirmar:['POR CONFIRMAR','c'],cerca:['CERCA','c'],sin_valor:['SIN VALOR','n']};
  const card=o=>{ const st=ST[o.status]||ST.sin_valor, fill=Math.max(0,Math.min(100,50+o.best.ev*5)), need=Math.min(100,50+o.need*5);
    const mv=o.pin_move_pp; const mvc=mv==null?'':o.against?'dn':mv>=2?'up':'';
    const tm=o.side==='home'?o.g.home:o.side==='away'?o.g.away:null;
    const lbl=o.market==='ml'?tm:o.market==='spread'?`${tm} ${o.line>0?'+':''}${o.line}`:o.label;
    return `<a class="gx-card gx-op st-${st[1]}" data-st="${o.status}" href="#/juego/${encodeURIComponent(o.g.league)}/${encodeURIComponent(o.g.eid)}">
      <div class="gx-op-top"><span class="gx-chip">${esc(o.g.league.toUpperCase())}</span><span class="gx-when">${gxTime(o.g.start_ts)}</span><span class="gx-st">${st[0]}</span></div>
      <div class="gx-match">${esc(o.g.away)} <i>@</i> ${esc(o.g.home)}</div>
      <div class="gx-bet"><span>${esc(o.market_es)}</span><b>${esc(lbl||o.label)}</b></div>
      <div class="gx-prices">
        <div class="gx-p"><small>Precio justo</small><b class="m">${pzAm(o.fair)}</b><span>${Math.round(o.p_fair*100)}% Pinnacle</span></div>
        <div class="gx-to">→</div>
        <div class="gx-p best"><small>Mejor · ${esc(o.best.book)}</small><b class="m">${pzAm(o.best.price)}</b><span class="ev ${o.best.ev>0?'pos':'neg'}">EV ${gxSign(o.best.ev)}%</span></div>
      </div>
      <div class="gx-meter" title="Valor contra lo exigido"><div class="gx-mt"><i style="width:${fill}%"></i><u style="left:${need}%"></u><s style="left:50%"></s></div>
        <div class="gx-ml"><span>Valor del mejor precio</span><span>▏ exigido ${o.need}%</span></div></div>
      <div class="gx-facts">
        <div><small>Sin valor por debajo de</small><b class="m">${pzAm(o.min_price)}</b></div>
        <div class="${mvc}"><small>Pinnacle desde que abrió</small><b class="m">${mv==null?'—':(mv>0?'▲ ':mv<0?'▼ ':'')+gxSign(mv)+' pp'}</b>${o.against?'<em>en contra</em>':''}</div>
      </div>
      <div class="gx-books">${o.books.map(x=>`<span class="gx-bk ${x.ev>=o.need?'v':x.ev>0?'c':'n'}"><b>${esc(x.book)}</b><span class="m">${pzAm(x.price)}</span><em class="m">${gxSign(x.ev)}%</em></span>`).join('')}</div>${(o.por_confirmar||[]).length?`<p class="gx-duda">Por confirmar: ${o.por_confirmar.map(x=>`${esc(x.book)} ${pzAm(x.price)}`).join(' · ')}. Paga mucho más que las demás casas; no cuenta como valor.</p>`:''}${o.falta?`<p class="gx-duda">No cuenta como valor: ${esc(o.falta)}.</p>`:''}</a>`; };
  const pkc=x=>`<a class="gx-card gx-pk ${x.still?'ok':'bad'}" href="#/juego/${encodeURIComponent(x.league)}/${encodeURIComponent(x.eid)}">
      <div class="gx-pkh"><span class="gx-dot"></span><b>${esc(x.label||'')}</b><span class="gx-tag">${x.still?'Sigue con valor':'Ya sin valor'}</span></div>
      <div class="gx-pkg"><div><small>Tomado</small><b class="m">${pzAm(x.odds)}</b><span>${esc(x.book||'—')}</span></div>
        <div><small>Mejor ahora</small><b class="m">${pzAm(x.now_best.price)}</b><span>${esc(x.now_best.book)}</span></div>
        <div><small>Mínimo</small><b class="m">${pzAm(x.min_price)}</b><span>${gxTime(x.start_ts)}</span></div></div>
      ${x.against?'<p class="gx-warn">⚠︎ Pinnacle se movió en contra</p>':''}</a>`;
  const PK=b.picks||[], ok=PK.filter(x=>x.still).length;
  const pk=PK.length?`<div class="gx-pksum"><span class="ok">${ok} ${ok===1?'sigue':'siguen'} con valor</span><span class="bad">${PK.length-ok} ya no</span></div>
    ${PK.slice(0,3).map(pkc).join('')}${PK.length>3?`<details class="gx-more"><summary>Ver los ${PK.length-3} restantes</summary>${PK.slice(3).map(pkc).join('')}</details>`:''}`:'';
  const ops=(b.top||[]);
  el.innerHTML=`<section class="gx-kpis">
      <div class="gx-card gx-kpi g"><small>Con valor</small><b>${b.counts.valor}</b><span>${b.counts.confirmar?`y ${b.counts.confirmar} por confirmar`:'pagan más que el mínimo'}</span></div>
      <div class="gx-card gx-kpi a"><small>Cerca</small><b>${b.counts.cerca}</b><span>valor positivo, sin llegar</span></div>
      <div class="gx-card gx-kpi b"><small>Comparadas</small><b>${b.counts.total}</b><span>${b.n_games} partidos</span></div></section>
    ${gxTopics('precios',[
      ['ops','💲 Oportunidades',`<p class="gx-hint">Ordenadas por valor. Toca una para ver el partido.</p>${gxSeg('st',[['valor','Con valor'],...(b.counts.confirmar?[['confirmar','Por confirmar']]:[]),['cerca','Cerca'],['todas','Todas']],'valor')}<div id="gxops"></div>`],
      ['mis',`📌 Mis picks${PK.length?' · '+PK.length:''}`,pk?`<p class="gx-hint">¿Todavía hay una casa que pague lo mínimo?</p>${pk}`:'<div class="gx-card gx-empty"><b>Sin picks pendientes</b><span>Cuando registres uno aparece aquí.</span></div>'],
      ['ayuda','📖 Cómo leerlo',`<div class="gx-card gx-help">
      <div><b style="color:var(--blue)">Precio justo</b><span>Pinnacle sin su margen. En fútbol se incluye el empate.</span></div>
      <div><b style="color:var(--green)">EV</b><span>Cuánto rinde por cada 100 a largo plazo a la cuota de esa casa.</span></div>
      <div><b style="color:var(--yellow)">Mínimo</b><span>Si la cuota baja de ahí, ya no conviene.</span></div>
      <div><b style="color:var(--red)">En contra</b><span>Pinnacle movió 2 pp o más contra esa selección.</span></div>
      <p>Cuentan los precios vistos en los últimos 90 min, con cuota de 1.60 o más y otra casa que los respalde (3 % o menos de diferencia). Si falla algo quedan «por confirmar». A más de 12 pp del justo se ignoran: casi siempre es un dato cruzado. Son las mismas reglas de precio que usan los picks; para aprobar uno se exige además alineación, movimiento y vigencia.</p></div>`]],'ops')}`;
  const draw=(k,lim=6)=>{ const A=ops.filter(o=>k==='todas'||o.status===k), L=A.slice(0,lim), box=document.getElementById('gxops');
    box.innerHTML=L.map(card).join('')+(A.length>lim?`<button type="button" class="gx-btn" id="gxmore">Ver ${Math.min(6,A.length-lim)} más · quedan ${A.length-lim}</button>`:'');
    const mb=document.getElementById('gxmore'); if(mb) mb.onclick=()=>draw(k,lim+6);
    if(!L.length) box.innerHTML='<div class="gx-card gx-empty"><b>Nada por aquí</b><span>Ninguna casa paga más que el precio justo en este grupo.</span></div>'; };
  draw(b.counts.valor?'valor':'cerca'); if(!b.counts.valor) el.querySelector('[data-k="cerca"]').click();
  gxWire(el,'st',draw);
}

async function viewConfianza(){
  $app.innerHTML=`<div class="pz gx"><div class="gx-aura v"></div>
    <div class="gx-hero"><span class="gx-kicker">Validación</span><h1 class="gx-title">Calidad de la <em>evidencia</em></h1>
      <p class="gx-sub">Qué tan sólida es la evidencia detrás de una apuesta. <b>No es la probabilidad de ganar.</b></p></div>
    <div id="gxb"><div class="gx-card gx-skel">Cargando validación…</div></div></div>`;
  const b=await v4get('/api/confianza',300000).catch(()=>null); if(!location.hash.startsWith('#/confianza')) return;
  const el=document.getElementById('gxb');
  if(!b){ el.innerHTML='<div class="gx-card gx-empty"><b>Sin validación todavía</b><span>Se publica en la próxima actualización.</span></div>'; return; }
  const r=b.retro||{por_grupo:{}}, v=b.en_vivo||{}, tot=Object.values(b.pesos).reduce((a,x)=>a+x,0);
  const ga=(r.por_grupo||{}).alta||{}, gm=(r.por_grupo||{}).media||{};
  const sep=ga.ic95_vs_esperado&&gm.ic95_vs_esperado&&(ga.ic95_vs_esperado[0]>gm.ic95_vs_esperado[1]);
  const ciBar=(c,x)=>{ if(!c) return ''; const R=15, P=t=>Math.max(0,Math.min(100,50+50*t/R)); const k=c[0]>0?'up':c[1]<0?'dn':'';
    return `<div class="gx-ci ${k}"><s></s><i style="left:${P(c[0])}%;width:${P(c[1])-P(c[0])}%"></i><u style="left:${P(x)}%"></u></div>
      <div class="gx-cil"><span>−15 pp</span><span>0</span><span>+15 pp</span></div>`; };
  const grp=(name,col,x)=>{ if(!x||!x.n) return `<div class="gx-card gx-g off"><div class="gx-gh"><span class="gx-dot" style="background:${col}"></span><b>${name}</b><span class="gx-chip">sin muestra</span></div></div>`;
    const c=x.ic95_vs_esperado, ok=c&&c[0]>0, bad=c&&c[1]<0;
    return `<div class="gx-card gx-g"><div class="gx-gh"><span class="gx-dot" style="background:${col}"></span><b>${name}</b><span class="gx-chip">n = ${x.n.toLocaleString('es-MX')}</span></div>
      <div class="gx-gv"><div><small>Acierto</small><b>${x.acierto}%</b></div><div><small>Esperado</small><b class="mut">${x.esperado}%</b></div>
        <div><small>Diferencia</small><b class="${ok?'pos':bad?'neg':''}">${gxSign(x.acierto_vs_esperado)} pp</b></div></div>
      ${ciBar(c,x.acierto_vs_esperado)}
      <p class="gx-verd ${ok?'pos':bad?'neg':''}">${ok?'Mejor de lo esperado · comprobado':bad?'Peor de lo esperado · comprobado':'Sin diferencia comprobada'}</p>
      <div class="gx-mini"><div><small>ROI</small><b class="m ${x.roi>0?'pos':x.roi<0?'neg':''}">${gxSign(x.roi)}%</b>${x.ic95_roi?`<span class="m">${x.ic95_roi[0]} a ${x.ic95_roi[1]}</span>`:''}</div>
        <div><small>CLV</small><b class="m">${x.clv_pp==null?'—':gxSign(x.clv_pp,2)+' pp'}</b></div><div><small>Brier</small><b class="m">${x.brier}</b></div><div><small>Log loss</small><b class="m">${x.logloss}</b></div></div></div>`; };
  const sets={conf:()=>grp('Evidencia alta','#30d158',r.por_grupo.alta)+grp('Evidencia media','#ffd60a',r.por_grupo.media)+grp('Evidencia baja','#ff453a',r.por_grupo.baja),
    valor:()=>grp('Con valor (EV > 0)','#30d158',r.con_valor)+grp('Sin valor','#8e8e93',r.sin_valor),
    mov:()=>r.por_movimiento?grp('Pinnacle se movió a favor','#30d158',r.por_movimiento.a_favor)+grp('Sin movimiento','#8e8e93',r.por_movimiento.neutral)+grp('Pinnacle se movió en contra','#ff453a',r.por_movimiento.en_contra):''};
  el.innerHTML=`<section class="gx-card gx-verdict ${sep?'ok':'wait'}"><span class="gx-ring" style="--v:${sep?100:40};--c:${sep?'#30d158':'#ffd60a'}"><b>${sep?'✓':'…'}</b></span>
      <div><small>Estado</small><b>${sep?'Los grupos se distinguen':'No distingue aciertos de fallos · desactivado'}</b>
      <span>${sep?'La evidencia alta rinde mejor que la media fuera de muestra.':`Evidencia alta ${gxSign(ga.acierto_vs_esperado)} pp vs esperado; media ${gxSign(gm.acierto_vs_esperado)} pp. Los intervalos se cruzan: aún no hay evidencia de que el puntaje ayude.`}</span></div></section>
    ${gxTopics('confianza',[
      ['hist','🕰️ Histórico',`<p class="gx-hint">${(r.n||0).toLocaleString('es-MX')} apuestas reconstruidas · decisión 3 h antes del inicio.</p>
        ${gxSeg('h',[['conf','Por evidencia'],['valor','Por valor'],['mov','Por movimiento']],'conf')}<div id="gxh" class="gx-grid"></div>`],
      ['vivo','🟢 En vivo',`<p class="gx-hint">Puntajes guardados antes de que empiece cada partido.</p>${v.n?`<div class="gx-grid">${grp('Evidencia alta','#30d158',(v.por_grupo||{}).alta)}${grp('Evidencia media','#ffd60a',(v.por_grupo||{}).media)}${grp('Evidencia baja','#ff453a',(v.por_grupo||{}).baja)}</div>`
        :`<div class="gx-card gx-empty"><b>Recién empieza</b><span>Cada partido calificado se suma aquí. Con unas semanas habrá muestra para comparar.</span></div>`}`],
      ['calc','🧮 Cómo se calcula',`<p class="gx-hint">Siete componentes con pesos fijados antes de ver resultados.</p>
        <div class="gx-card"><div class="gx-stack">${Object.entries(b.pesos).map(([k,x])=>`<i style="flex:${x};background:${(GX_COMP[k]||['#888'])[0]}"></i>`).join('')}</div>
        <div class="gx-legend">${Object.entries(b.pesos).map(([k,x])=>`<div><span class="gx-dot" style="background:${(GX_COMP[k]||['#888'])[0]}"></span>${esc((GX_COMP[k]||[0,k])[1])}<b class="m">${Math.round(100*x/tot)}</b></div>`).join('')}</div>
        <div class="gx-buckets"><span class="g">Alta ≥ 70</span><span class="a">Media 45–69</span><span class="r">Baja &lt; 45</span></div></div>`],
      ['glos','📖 Glosario',`<div class="gx-card gx-help">
        <div><b style="color:var(--blue)">Intervalo 95 %</b><span>La barra de color. Si cruza el 0, la diferencia no está comprobada.</span></div>
        <div><b style="color:var(--green)">CLV</b><span>Cuánto mejor fue nuestro precio que el cierre de Pinnacle.</span></div>
        <div><b style="color:var(--purple)">Brier · Log loss</b><span>Error de las probabilidades. Más bajo es mejor.</span></div>
        <div><b style="color:var(--yellow)">Regla</b><span>${esc(b.regla||'')}</span></div>
        <p>${esc(r.nota||'Reconstrucción parcial: alineaciones e historial en valor neutral.')}</p></div>`]],'hist')}`;
  const draw=k=>{ document.getElementById('gxh').innerHTML=sets[k](); }; draw('conf'); gxWire(el,'h',draw);
}

// =================== Resumen del partido: lo importante, sin párrafos ===================
function gxResumen(d){
  const g=d.game, r=d.reporte||{}, b=r.best, H=g.home, A=g.away;
  const nm=sd=>sd==='home'?(H.short||H.name):sd==='away'?(A.short||A.name):sd==='over'?'Más':sd==='under'?'Menos':sd==='draw'?'Empate':sd;
  const evc=v=>v==null?'':v>=2?'pos':v>0?'amb':'neg';
  const V={APOSTAR:['go','APROBADO'],ESPERAR:['wait','ESPERAR'],PASS:['pass','PASS']}[r.verdict==='PASS'&&(d.ficha||{}).estado==='ESPERAR'?'ESPERAR':r.verdict]||['pass','SIN VEREDICTO'];
  const card=(ic,t,body,cls='')=>body?`<section class="gx-card gx-rs ${cls}"><h4><span>${ic}</span>${t}</h4>${body}</section>`:'';
  // 1. veredicto
  const tiles=b?`<div class="gx-rt">
      <div><small>Prob. justa</small><b>${pzPc(b.p_nv)}</b></div>
      <div><small>Cuota justa</small><b class="m">${pzAm(b.fair)}</b></div>
      <div><small>Valor</small><b class="${evc(b.ev_pin)}">${b.ev_pin==null?'—':(b.ev_pin>0?'+':'')+b.ev_pin.toFixed(1)+'%'}</b><em>exige ${b.need}%</em></div>
      <div><small>Entra hasta</small><b class="m">${pzAm(b.min_price)}</b></div></div>`:'';
  const FI=d.ficha, mismo=!!(b&&FI&&FI.apuesta&&FI.apuesta.label===b.label);
  const ver=`<section class="gx-card gx-ver ${V[0]}"><div class="gx-vh"><span class="gx-vb">${V[1]}</span></div>
    ${b?`<div class="gx-vl">${esc(b.label)}</div><div class="gx-vp"><b class="m">${pzAm(b.price)}</b><span>en ${esc(b.book||'—')}</span>${b.kind==='prop'?'<i>PROP</i>':''}</div>${tiles}`
       :`<div class="gx-vl">Sin apuesta con valor</div><div class="gx-vp"><span>Ningún precio supera al justo de Pinnacle</span></div>`}${b&&b.det&&!mismo?gxDet(b.det):''}${gxFicha(FI)}</section>`;
  // 2. opciones
  const ops=(r.options||[]).filter(o=>o.price!=null).sort((x,y)=>(y.ev_pin??-99)-(x.ev_pin??-99)).slice(0,7);
  const opl=ops.length?`<div class="gx-ol">${ops.map(o=>`<div class="gx-or ${o.ok?'ok':''}"><i>${o.ok?'✓':'·'}</i><div><b>${esc(o.label)}</b><small>${esc(o.market)} · ${esc(o.book||'')}</small></div>
      <span class="m">${pzAm(o.price)}</span><em class="gx-ev ${evc(o.ev_pin)}">${o.ev_pin==null?'—':(o.ev_pin>0?'+':'')+o.ev_pin.toFixed(1)+'%'}</em></div>`).join('')}</div>`:'';
  // 3. mercado: movimiento y público
  const MKN={ml:'Ganador',spread:'Hándicap',total:'Total'};
  const lec=(d.lectura||[]).filter(l=>MKN[l.market]);
  const fmt=(l,v)=>v==null?'—':l.unit==='prob'?Math.round(v*100)+'%':(l.market==='spread'&&v>0?'+':'')+v;
  const mkt=lec.length?lec.map(l=>{ const pub=l.public, tk=(l.tickets||{})[pub], mo=(l.money||{})[pub];
    return `<div class="gx-mr"><div class="gx-mh"><b>${MKN[l.market]}</b><span class="m">${l.market!=='total'?`<small>${esc(nm('home'))}</small> `:''}${fmt(l,l.open)} → <b>${fmt(l,l.now)}</b></span>${l.to?`<em>→ ${esc(nm(l.to))}</em>`:''}</div>
      ${tk!=null?`<div class="gx-sp"><span>Público en <b>${esc(nm(pub))}</b></span><div class="gx-spb"><i style="width:${tk}%"></i><u style="width:${mo??0}%"></u></div><span class="m">${tk}% boletos · ${mo??'—'}% dinero</span></div>`:''}</div>`; }).join(''):'';
  // 4. bajas
  const sides=((d.intel||{}).sides)||{};
  const LU={confirmed:['Confirmada','pos'],expected:['Proyectada','amb']};
  const baj=['away','home'].map(sd=>{ const S=sides[sd]; if(!S) return '';
    const out=(S.players||[]).filter(x=>x.bucket==='out'), dd=(S.players||[]).filter(x=>x.bucket==='doubt'), lu=LU[S.lineup];
    const chip=(x,c)=>`<span class="gx-pl ${c}">${x.key?'⭐ ':''}${esc(x.name)}</span>`;
    return `<div class="gx-bt"><div class="gx-bth"><b>${esc(nm(sd))}</b>${lu?`<span class="gx-lu ${lu[1]}">${lu[0]}</span>`:''}</div>
      ${out.length||dd.length?`<div class="gx-pls">${out.map(x=>chip(x,'out')).join('')}${dd.map(x=>chip(x,'dd')).join('')}</div>`:'<small class="mut">Sin bajas reportadas</small>'}</div>`; }).join('');
  // 5. forma y descanso
  const F=((d.previa||{}).form)||{}, R=d.rest||{};
  const frm=['away','home'].map(sd=>{ const f=F[sd]; if(!f) return ''; const rs=R[sd]||{};
    return `<div class="gx-fr"><b>${esc(nm(sd))}</b><div class="gx-dots">${(f.games||[]).slice(0,5).map(x=>`<i class="${x.res==='W'?'w':x.res==='L'?'l':''}" title="${esc(x.where+' '+x.opp+' '+x.score)}">${x.res==='W'?'G':x.res==='L'?'P':'E'}</i>`).join('')}</div>
      <span class="m">${esc(f.record||'')}</span>${rs.days!=null?`<span class="gx-rest ${rs.b2b?'b2b':''}">${rs.b2b?'2 días seguidos':rs.days+' d descanso'}</span>`:''}</div>`; }).join('');
  const h2=(d.previa||{}).h2h; const h2s=h2&&h2.summary?`<div class="gx-h2"><span>Serie</span><b class="m">${esc(h2.summary)}</b></div>`:'';
  // 6. evitar
  const av=(r.avoid||[]).length?`<div class="gx-avs">${r.avoid.map(x=>`<div class="gx-av"><b>${esc(x.label)}</b><span class="m">${pzAm(x.price)}</span><small>${esc(x.why)}</small></div>`).join('')}</div>`:'';
  const dq=d.data_quality; const dql=dq?`<div class="gx-dq"><span>Calidad de datos</span><b class="${dq.level==='alta'?'pos':dq.level==='baja'?'neg':'amb'}">${esc(dq.level)} · ${dq.score}</b>${(dq.missing||[]).length?`<small>falta: ${dq.missing.map(esc).join(', ')}</small>`:''}</div>`:'';
  return `<div class="gx gx-res">${ver}
    ${card('💲','Todas las opciones',opl)}
    ${card('📈','Mercado y público',mkt)}
    ${card('🩹','Bajas',baj)}
    ${card('🔥','Forma',frm+h2s)}
    ${card('🚫','Evitar',av,'neg')}
    ${dql}</div>`;
}

// =================== Laboratorio: estado de validación por mercado ===================
async function viewLaboratorio(){
  $app.innerHTML=`<div class="pz gx"><div class="gx-aura"></div>
    <div class="gx-hero"><span class="gx-kicker">Modelos por mercado</span><h1 class="gx-title">Labora<em>torio</em></h1>
      <p class="gx-sub">Qué se probó, con qué datos y si pasó. Sin datos inventados.</p></div>
    <div id="gxb"><div class="gx-card gx-skel">Cargando…</div></div></div>`;
  const b=await v4get('/api/laboratorio',600000).catch(()=>null); if(!location.hash.startsWith('#/laboratorio')) return;
  const el=document.getElementById('gxb'); if(!b||!(b.filas||[]).length){ el.innerHTML='<div class="gx-card gx-empty"><b>Sin resultados publicados</b></div>'; return; }
  const ST={valida:['g','✓ Le gana al mercado'],simulacion:['a','🧪 En simulación'],contexto:['b','ⓘ Solo contexto'],no:['r','✕ No pasa']};
  const row=r=>{ const s=ST[r.estado]||ST.no;
    return `<div class="gx-card gx-lab ${s[0]}"><div class="gx-lh"><b>${esc((x=>x.charAt(0).toUpperCase()+x.slice(1))(r.market.replace(/^[^·]+· /,'')))}</b><span class="gx-ls ${s[0]}">${s[1]}</span></div>
      <div class="gx-lg">
        <div><small>Vs. modelo simple</small><b class="m ${r.ok_m0?'pos':r.ok_m0===false?'neg':''}">${r.mejora==null?'—':(r.mejora>0?'+':'')+r.mejora+'%'}</b><span>${r.ic?`IC ${r.ic[0]} a ${r.ic[1]}`:''}</span></div>
        <div><small>Vs. mercado</small><b class="m ${r.con_precio?(r.ok_mkt?'pos':'neg'):'mut'}">${r.con_precio?(r.ok_mkt?'gana':'pierde'):'sin precio'}</b><span>${r.mercado!=null?`log loss ${r.modelo} vs ${r.mercado}`:''}</span></div>
        <div><small>Muestra</small><b class="m">${(r.n||0).toLocaleString('es-MX')}</b><span>${esc(r.model||'—')}</span></div></div>${r.nota?`<p class="gx-hint" style="margin:8px 2px 0">${esc(r.nota)}</p>`:''}</div>`; };
  const by=k=>b.filas.filter(r=>r.sport===k).map(row).join('');
  const cnt=k=>b.filas.filter(r=>r.estado===k).length;
  const nm=(b.nba_mercado||[]).map(x=>`<div class="gx-card gx-lab r"><div class="gx-lh"><b>NBA props vs ${esc(x.casa)}</b><span class="gx-ls r">✕ Pierde</span></div>
      <div class="gx-lg"><div><small>Props</small><b class="m">${x.n}</b></div><div><small>Log loss</small><b class="m neg">${x.logloss_modelo}</b><span>casa ${x.logloss_mercado}</span></div>
      <div><small>ROI simulado</small><b class="m neg">${x.roi_pct}%</b><span>${x.ic95_roi?`IC ${x.ic95_roi[0]} a ${x.ic95_roi[1]}`:''}</span></div></div></div>`).join('');
  el.innerHTML=`<section class="gx-kpis"><div class="gx-card gx-kpi g"><small>Le gana al mercado</small><b>${cnt('valida')}</b><span>mercados</span></div>
      <div class="gx-card gx-kpi a"><small>En simulación</small><b>${cnt('simulacion')}</b><span>sin precio: se mide en vivo</span></div>
      <div class="gx-card gx-kpi b"><small>Solo contexto</small><b>${cnt('contexto')}</b><span>pierden vs mercado</span></div></section>
    <section class="gx-card gx-verdict wait"><span class="gx-ring" style="--v:${Math.round(100*cnt('valida')/b.filas.length)||4};--c:#ffd60a"><b>${cnt('valida')}</b></span>
      <div><small>Conclusión</small><b>El valor está en el precio</b><span>${esc(b.conclusion)}</span></div></section>
    ${gxTopics('lab',[['fut','⚽ Fútbol',by('futbol')],['nba','🏀 NBA',by('nba')+nm],['nfl','🏈 NFL',by('nfl')],['mkt','📈 Mercado',by('mercado')],
      ['sim','🎲 Simulación',Object.keys(b.simulacion_prospectiva||{}).length?Object.entries(b.simulacion_prospectiva).map(([k,v])=>`<div class="gx-card gx-lab a"><div class="gx-lh"><b>${esc({btts:'Ambos anotan',tt_home:'Puntos/goles local',tt_away:'Puntos/goles visitante'}[k]||k)}</b><span class="gx-ls a">🧪 En medición</span></div><div class="gx-lg"><div><small>Predicciones</small><b class="m">${v.n}</b></div><div><small>Brier</small><b class="m">${v.brier}</b></div><div><small>Predicho / real</small><b class="m">${v.pred}% / ${v.real}%</b></div></div></div>`).join(''):'<div class="gx-card gx-empty"><b>Recién empieza</b><span>Las simulaciones se congelan antes de cada partido y se califican al terminar.</span></div>'],
      ['crit','📏 Criterios',`<div class="gx-card gx-help"><div><b style="color:var(--blue)">Regla</b><span>${esc(b.criterios)}</span></div>
      <div><b style="color:var(--green)">Fuente</b><span>${esc(b.fuente)}</span></div></div>`]],'fut')}`;
}

// =================== Simulación (experimental): mercados derivados del precio de Pinnacle ===================
function gxSim(s){
  const am=v=>v==null?'—':pzAm(v);
  const head=`<section class="gx-card gx-rs"><div class="gx-vh"><span class="gx-vb" style="color:var(--purple)">🧪 EXPERIMENTAL</span>
      <span class="gx-chip">${s.simulaciones?`${s.simulaciones.toLocaleString('es-MX')} simulaciones · ±${s.error_estandar_max_pp} pp`:esc(s.metodo)}</span></div>
    <p class="gx-hint" style="margin:10px 0 0">${esc(s.aviso)}</p></section>`;
  if(s.tipo==='futbol'){
    const pct=o=>Object.entries(o).map(([k,v])=>`<div><small>${esc(k)}</small><b class="m">${v}%</b></div>`).join('');
    return `<div class="gx gx-res">${head}
      <section class="gx-card gx-rs"><h4><span>🎯</span>Marcadores más probables</h4><div class="gx-pls">${s.marcadores.map(m=>`<span class="gx-pl" style="font-size:14px"><b class="m">${esc(m.m)}</b> · ${m.p}%</span>`).join('')}</div></section>
      <section class="gx-card gx-rs"><h4><span>⚽</span>Goles</h4>
        <div class="gx-rt"><div><small>Ambos anotan</small><b class="m">${s.ambos_anotan.si}%</b><em>justa ${am(s.ambos_anotan.justa)}</em></div>${pct(s.total)}</div>
        <div class="gx-rt"><div><small>Local</small><b class="m" style="font-size:12px">${s.lambdas.local} esp.</b></div>${pct(s.goles_local)}</div>
        <div class="gx-rt"><div><small>Visitante</small><b class="m" style="font-size:12px">${s.lambdas.visitante} esp.</b></div>${pct(s.goles_visitante)}</div></section>
      <section class="gx-card gx-rs"><h4><span>⚖️</span>Hándicap asiático del local</h4><div class="gx-ol">${s.handicap.map(h=>`<div class="gx-or"><i></i><div><b class="m">${h.linea>0?'+':''}${h.linea}</b><small>gana ${h.gana}% · devuelve ${h.devuelve}% · pierde ${h.pierde}%</small></div><span></span><em class="gx-ev">${am(h.justa)}</em></div>`).join('')}</div></section>
      ${s.handicap_europeo?`<section class="gx-card gx-rs"><h4><span>🇪🇺</span>Hándicap europeo (3 vías)</h4><div class="gx-ol">${s.handicap_europeo.map(h=>`<div class="gx-or"><i></i><div><b class="m">Local ${h.linea>0?'+':''}${h.linea}</b><small>local ${h.local}% · empate ${h.empate}% · visitante ${h.visitante}%</small></div><span></span><em class="gx-ev">${am(pzFairPct(h.local))}</em></div>`).join('')}</div></section>`:''}
      ${s.porteria_cero?`<section class="gx-card gx-rs"><h4><span>🧤</span>Portería a cero</h4><div class="gx-rt"><div><small>Local sin recibir gol</small><b class="m">${s.porteria_cero.local}%</b></div><div><small>Visitante sin recibir gol</small><b class="m">${s.porteria_cero.visitante}%</b></div></div></section>`:''}
      ${s.mitades?gxHalves(s.mitades):''}
      ${s.corners_tarjetas?gxCC(s.corners_tarjetas):''}
      ${s.chequeo&&s.chequeo.mas_2_5_pinnacle!=null?`<div class="gx-dq"><span>Chequeo: Más 2.5</span><b>${s.chequeo.mas_2_5_modelo}% simulación vs ${s.chequeo.mas_2_5_pinnacle}% Pinnacle</b></div>`:''}
      ${gxSgp(s)}
      <p class="gx-hint">Salvo córners, tarjetas y las patas de jugador (modelos propios, en simulación), todo lo de esta pestaña sale del precio de Pinnacle: no es una predicción propia de NRNM ni evidencia de capacidad predictiva.</p></div>`;
  }
  return `<div class="gx gx-res">${head}<section class="gx-card gx-rs"><h4><span>🏀</span>Mercados derivados</h4><div class="gx-ol">
    ${s.mercados.map(m=>`<div class="gx-or"><i></i><div><b>${esc(m.nombre)}</b><small>${esc(m.linea)}</small></div><span class="m">${m.p}%</span><em class="gx-ev">${am(m.justa)}</em></div>`).join('')}</div></section>
    <div class="gx-dq"><span>Parámetros medidos</span><b>desv. total ${s.parametros.sd_total} · margen ${s.parametros.sd_margen} · n=${s.parametros.muestra}</b></div>${gxSgp(s)}</div>`;
}

// ---------- córners y tarjetas (modelo cc-v1 de esquinas.py; experimental, sin validar)
function gxCC(c){
  const pct=o=>Object.entries(o||{}).map(([k,v])=>`<div><small>${esc(k)}</small><b class="m">${v}%</b></div>`).join('');
  const blk=(t,ic,b,extra)=>`<section class="gx-card gx-rs"><h4><span>${ic}</span>${t}</h4>
    <div class="gx-rt"><div><small>Esperados</small><b class="m" style="font-size:13px">${b.media_local} – ${b.media_visitante}</b></div>${pct(b.total)}</div>
    <div class="gx-rt"><div><small>Local</small><b class="m" style="font-size:12px">${b.media_local} esp.</b></div>${pct(b.local)}</div>
    <div class="gx-rt"><div><small>Visitante</small><b class="m" style="font-size:12px">${b.media_visitante} esp.</b></div>${pct(b.visitante)}</div>${extra||''}</section>`;
  const hc=c.corners.handicap?`<div class="gx-ol">${c.corners.handicap.map(h=>`<div class="gx-or"><i></i><div><b class="m">Local ${h.linea>0?'+':''}${h.linea}</b><small>visitante ${h.visitante}%</small></div><span class="m">${h.local}%</span></div>`).join('')}</div>`:'';
  return blk('Córners','🚩',c.corners,hc)+blk('Tarjetas','🟨',c.tarjetas)+`<p class="gx-hint">${esc(c.nota)} Muestra: ${c.muestra.local} y ${c.muestra.visitante} partidos.</p>`;
}

// ---------- NRNM SGP Lab: probabilidad conjunta de patas del mismo partido (experimental; sin precio SGP real no hay EV)
function sgpLegs(s){
  if(s.tipo==='futbol') return [['ml','home','Gana el local'],['ml','draw','Empate'],['ml','away','Gana el visitante'],['dc','1X','Local o empate'],['dc','X2','Visitante o empate'],
    ['total','over','Más de 2.5 goles',2.5],['total','under','Menos de 2.5 goles',2.5],['total','over','Más de 1.5 goles',1.5],['total','under','Menos de 3.5 goles',3.5],
    ['btts','si','Ambos anotan: sí'],['btts','no','Ambos anotan: no'],['tt_home','over','Local más de 1.5',1.5],['tt_away','over','Visitante más de 0.5',0.5],
    ['cs_home','si','Local sin recibir gol'],['cs_away','si','Visitante sin recibir gol'],['spread','home','Local −1.5',-1.5],['spread','away','Visitante +1.5',1.5],
    ['tt_away','over','Visitante más de 1.5',1.5]].concat(sgpPlayerLegs(s));
  const g=s.sgp||{}; const sp=g.spread, t=g.tot;
  return [['ml','home','Gana el local'],['ml','away','Gana el visitante'],['spread','home',`Local ${sp>0?'+':''}${sp}`,sp],['spread','away',`Visitante ${-sp>0?'+':''}${-sp}`,-sp],
    ['total','over',`Más de ${t}`,t],['total','under',`Menos de ${t}`,t],['tt_home','over',`Local más de ${g.tt_home}`,g.tt_home],['tt_away','over',`Visitante más de ${g.tt_away}`,g.tt_away]];
}
// Patas de jugador (T125): anota / remata 2+, con P del modelo de jugador (exp. 14) y la dependencia medida jugador–equipo (exp. 26 y 28)
function sgpPlayerLegs(s){ const J=(s.sgp||{}).jugadores; if(!J||!(J.jugadores||[]).length) return [];
  const out=[]; J.jugadores.forEach(j=>{ out.push(['pl','anota',`${j.nombre} anota`,null,{lado:j.lado,p:j.anota}]); out.push(['pl','rem2',`${j.nombre} remata 2+`,null,{lado:j.lado,p:j.rem2}]); }); return out; }
function sgpMatrix(lh,la,rho){ const G=11, f=[1]; for(let i=1;i<G;i++) f[i]=f[i-1]*i;
  const P=(l,k)=>Math.exp(-l)*Math.pow(l,k)/f[k]; const M=[]; let tot=0;
  for(let i=0;i<G;i++){ M[i]=[]; for(let j=0;j<G;j++){ let v=P(lh,i)*P(la,j);
    if(i===0&&j===0) v*=1-lh*la*rho; else if(i===0&&j===1) v*=1+lh*rho; else if(i===1&&j===0) v*=1+la*rho; else if(i===1&&j===1) v*=1-rho;
    v=Math.max(v,0); M[i][j]=v; tot+=v; } }
  for(let i=0;i<G;i++) for(let j=0;j<G;j++) M[i][j]/=tot; return M; }
function sgpTest(mk,sel,ln,h,a){ const D=h-a,T=h+a;
  if(mk==='ml') return sel==='home'?D>0:sel==='draw'?D===0:D<0; if(mk==='dc') return sel==='1X'?D>=0:D<=0;
  if(mk==='btts') return sel==='si'?(h>0&&a>0):(h===0||a===0); if(mk==='cs_home') return a===0; if(mk==='cs_away') return h===0;
  if(mk==='total') return sel==='over'?T>ln:T<ln; if(mk==='tt_home') return sel==='over'?h>ln:h<ln; if(mk==='tt_away') return sel==='over'?a>ln:a<ln;
  if(mk==='spread') return sel==='home'?D+ln>0:-D+ln>0; return false; }
function sgpCalc(s,legs){
  const g=s.sgp; if(!g||!legs.length) return null;
  if(s.tipo==='futbol'){ const PL=legs.filter(l=>l[0]==='pl'); if(PL.length) return sgpJug(s,PL,legs.filter(l=>l[0]!=='pl'));
    const M=sgpMatrix(g.lh,g.la,g.rho); let pj=0; const mg=legs.map(()=>0);
    for(let i=0;i<11;i++) for(let j=0;j<11;j++){ const p=M[i][j]; let all=true; legs.forEach((l,k)=>{ const ok=sgpTest(l[0],l[1],l[3],i,j); if(ok) mg[k]+=p; else all=false; }); if(all) pj+=p; }
    return {pj, mg, metodo:'matriz de marcadores (exacta)'}; }
  // NBA/NFL: normal bivariada (total, margen) con la desviación y correlación medidas; 40,000 simulaciones con semilla fija
  let seed=12345; const rnd=()=>{ seed=(seed*1664525+1013904223)%4294967296; return (seed+0.5)/4294967296; };
  const N=40000, mg=legs.map(()=>0); let pj=0;
  for(let n=0;n<N;n++){ const u1=rnd(),u2=rnd(),u3=rnd(),u4=rnd(); const z1=Math.sqrt(-2*Math.log(u1))*Math.cos(2*Math.PI*u2), z3=Math.sqrt(-2*Math.log(u3))*Math.cos(2*Math.PI*u4);
    const z2=g.corr*z1+Math.sqrt(1-g.corr*g.corr)*z3; const T=g.tot+g.sd_t*z1, Mg=g.mu_m+g.sd_m*z2, H=(T+Mg)/2, A=(T-Mg)/2; let all=true;
    legs.forEach((l,k)=>{ const [mk,sel,,ln]=l; const ok= mk==='ml'?(sel==='home'?Mg>0:Mg<0): mk==='spread'?(sel==='home'?Mg+ln>0:-Mg+ln>0): mk==='total'?(sel==='over'?T>ln:T<ln):
      mk==='tt_home'?H>ln: A>ln; if(ok) mg[k]++; else all=false; }); if(all) pj++; }
  return {pj:pj/N, mg:mg.map(x=>x/N), metodo:'normal bivariada · 40,000 simulaciones'}; }
// Un jugador (anota / remata 2+) con patas de su partido. EXPERIMENTAL: sólo combinaciones medidas; el lift se aplica como razón de momios para no
// pasar de los límites posibles (exp. 28: el lift directo exagera con equipos muy favoritos). Lo no medido no se calcula: devuelve {no:motivo}.
function sgpOr(a,b,o){ if(Math.abs(o-1)<1e-9) return a*b; const s=1+(a+b)*(o-1); return (s-Math.sqrt(s*s-4*o*(o-1)*a*b))/(2*(o-1)); }
function sgpTok(l,side){ const [mk,sel,,ln]=l, home=side==='home', own=home?'home':'away', tt=home?'tt_home':'tt_away';
  if(mk==='ml'&&sel===own) return 'W'; if(mk==='dc'&&sel===(home?'X2':'1X')) return '!W';
  if(mk===tt&&sel==='over'&&ln===1.5) return 'T2'; if(mk===tt&&sel==='over'&&ln===0.5) return 'T1'; if(mk===(home?'cs_away':'cs_home')) return '!T1';
  if(mk==='total'&&ln===2.5) return sel==='over'?'G3':'!G3'; return null; }
function sgpJug(s,PL,legs){
  if(PL.length>1) return {no:'No se ha medido la relación entre dos patas de jugador. No se calcula: deja una sola.'};
  const l=PL[0], {lado,p}=l[4], tipo=l[1]==='anota'?'gol':'rem', dep=(s.sgp.jugadores||{}).dep||{}; if(!legs.length) return {no:'Agrega al menos una pata del partido.'};
  const r0=sgpCalc(s,legs), R=(pj,nota)=>({pj, mg:[p,...r0.mg], metodo:'matriz de marcadores + dependencia jugador–equipo medida (exp. 26 y 28) · EXPERIMENTAL', notas:nota?[nota]:[]}); if(r0.pj<1e-9) return R(0);
  let rest=legs.map(x=>[x,sgpTok(x,lado)]);
  if(tipo==='gol'){ if(rest.some(x=>x[1]==='!T1')) return R(0); rest=rest.filter(x=>x[1]!=='T1'); if(!rest.length) return R(p,'Si anota, su equipo ya marcó'); }
  const bad=rest.filter(x=>!x[1]||x[1]==='T1'||x[1]==='!T1'||(x[1][0]==='!'&&rest.length>1));
  if(bad.length) return {no:`No se ha medido cómo se relaciona «${l[2]}» con: ${bad.map(x=>x[0][2]).join(', ')}. No se calcula.`};
  const neg=rest[0][1][0]==='!', key=['T2','W','G3'].filter(k=>rest.some(x=>x[1].replace('!','')===k)).join('+'), d=dep[tipo+'|'+key]; if(!d) return {no:'Combinación no medida: no se calcula.'};
  const pt=sgpCalc(s,rest.map(x=>x[0])).pj, o=d.ok?d.o:1;
  return R(neg?p-sgpOr(p,1-pt,o):sgpOr(p,pt,o), d.ok?`Razón de momios medida ×${o.toFixed(2)}. Medido en titulares: si no juega de inicio, no aplica`:'La corrección medida no pasó el criterio: aquí se multiplica'); }
function sgpRender(id){ const s=window.__sgpS; if(!s) return; const box=document.getElementById(id); if(!box) return;
  const L=sgpLegs(s), sel=[...box.querySelectorAll('input:checked')].map(x=>L[+x.value]); const out=box.querySelector('.sgp-out');
  if(sel.length<2){ out.innerHTML='<p class="gx-hint">Elige 2 o más patas del mismo partido.</p>'; return; }
  const r=sgpCalc(s,sel); if(r&&r.no){ out.innerHTML=`<p class="gx-hint"><b class="amb">Sin cálculo.</b> ${esc(r.no)}</p>`; return; }
  const prod=r.mg.reduce((a,b)=>a*b,1), pc=v=>(v*100).toFixed(1)+'%';
  let tag=''; if(r.pj<1e-9) tag='<b class="neg">Incompatibles: no pueden ganar juntas.</b>'; else if(Math.abs(r.pj-Math.min(...r.mg))<1e-6) tag='<b>Redundante: una pata ya implica a la otra.</b>';
  else tag=`Correlación <b>${r.pj>prod*1.02?'positiva':r.pj<prod*0.98?'negativa':'casi nula'}</b> (×${(r.pj/prod).toFixed(2)} contra multiplicar)`;
  out.innerHTML=`<div class="gx-rt"><div><small>Conjunta</small><b class="m">${pc(r.pj)}</b><em>justa ${pzAm(pzFairPct(r.pj*100))}</em></div><div><small>Si se multiplicaran</small><b class="m">${pc(prod)}</b></div></div>
    <p class="gx-hint">${tag} · ${esc(r.metodo)}. Sin precio SGP verificable de una casa: no se calcula valor esperado. ${r.notas?'Patas de jugador: modelos propios sin validar contra precios.':'Derivado del precio de Pinnacle.'}</p>
    ${r.notas&&r.notas.length?`<p class="gx-hint">${r.notas.map(esc).join(' · ')}.</p>`:''}`; }
function gxSgp(s){ if(!s||!s.sgp) return ''; window.__sgpS=s; const L=sgpLegs(s), id='sgp'+Math.floor(Math.random()*1e6);
  const box=(i,l)=>`<label class="gx-pl" style="cursor:pointer"><input type="checkbox" value="${i}" onchange="sgpRender('${id}')"> ${esc(l[2])}${l[0]==='pl'?` <small class="m">${l[4].lado==='home'?'local':'visita'} · ${Math.round(l[4].p*100)}%</small>`:''}</label>`;
  const TI=L.map((l,i)=>[i,l]).filter(([,l])=>l[0]!=='pl'), PI=L.map((l,i)=>[i,l]).filter(([,l])=>l[0]==='pl');
  const J=(s.sgp||{}).jugadores;
  return `<section class="gx-card gx-rs" id="${id}"><h4><span>🧩</span>SGP Lab · mismo partido</h4>
    <div class="gx-pls">${TI.map(([i,l])=>box(i,l)).join('')}</div>
    ${PI.length?`<div class="gx-vh" style="margin-top:12px"><b style="font-size:13px">⚽ Jugadores</b><span class="gx-vb" style="color:var(--purple)">🧪 EXPERIMENTAL</span></div>
    <div class="gx-pls">${PI.map(([i,l])=>box(i,l)).join('')}</div>
    <p class="gx-hint">${esc(J.nota)} Un jugador a la vez, con la dependencia medida jugador–equipo (${esc(J.fuente)}). Lo que no se ha medido no se calcula.</p>`:''}
    <div class="sgp-out"><p class="gx-hint">Elige 2 o más patas del mismo partido.</p></div>
    <p class="gx-hint">No se multiplican probabilidades de patas correlacionadas (en fútbol, multiplicar daba 26% para «ambos anotan y más de 2.5» cuando pasó 42% de las veces; la matriz da 37%).</p></section>`; }
function pzFairPct(p){ if(p==null||p<=0||p>=100) return null; const d=100/p; return d>=2?Math.round((d-1)*100):Math.round(-100/(d-1)); }
function gxHalves(m){
  const half=(t,h)=>`<div class="gx-rt"><div><small>${t}</small><b class="m" style="font-size:12px">L ${h.local}% · E ${h.empate}% · V ${h.visitante}%</b></div>${Object.entries(h.total).map(([k,v])=>`<div><small>${esc(k)}</small><b class="m">${v}%</b></div>`).join('')}</div>`;
  return `<section class="gx-card gx-rs"><h4><span>⏱️</span>Por mitades</h4>${half('1.er tiempo',m.primer_tiempo)}${half('2.º tiempo',m.segundo_tiempo)}
    <p class="gx-hint">${m.partidos_medidos?`Reparto de goles medido en ${m.partidos_medidos} partidos (${Math.round(m.reparto_1er_tiempo*100)}% en el 1.er tiempo).`:'Reparto de goles por defecto (45% en el 1.er tiempo) mientras se juntan 200 partidos.'} ${esc(m.nota)}</p></section>`;
}
// Fútbol: proyección por jugador con los modelos especializados (laboratorio, exp. 14). Experimental: no hay precios con qué validarla aún.
function gxFutJug(f){
  if(!f||!f.equipos) return '';
  const pc=v=>v==null?'—':Math.round(v*100)+'%';
  const team=(nm,t)=>{ if(!t||!(t.jugadores||[]).length) return `<section class="gx-card gx-rs"><h4>${esc(nm)}</h4><p class="gx-hint">Sin historial suficiente (se necesitan 3 partidos previos por jugador).</p></section>`;
    const rows=t.jugadores.map(p=>{ const s=p.stats||{}; const v=k=>s[k]?s[k].mu.toFixed(2):'—';
      return `<tr><td>${esc(p.name||'')}<small class="m"> ${esc(p.posicion)} · ${p.minutos_proyectados}'</small></td><td class="m">${v('shots')}</td><td class="m">${v('sot')}</td><td class="m">${v('fc')}</td><td class="m">${v('fs')}</td><td class="m">${p.posicion==='POR'?v('saves'):pc(p.p_gol&&p.p_gol.p)}</td><td class="m">${pc(p.p_tarjeta&&p.p_tarjeta.p)}</td></tr>`; }).join('');
    const tt=t.totales||{};
    return `<section class="gx-card gx-rs"><h4>${esc(nm)} <span class="gx-chip">${t.alineacion_confirmada?'alineación confirmada':'sin alineación confirmada'}</span></h4>
      <div style="overflow-x:auto"><table class="gx-tbl"><thead><tr><th>Jugador</th><th>Rem.</th><th>A puerta</th><th>Faltas</th><th>Recibe</th><th>Gol / Ataj.</th><th>Tarjeta</th></tr></thead><tbody>${rows}</tbody></table></div>
      <p class="gx-hint">Equipo (media de sus partidos; exp. 24: mejor que sumar jugadores): ${tt.shots??'—'} remates · ${tt.sot??'—'} a puerta · ${tt.fc??'—'} faltas.</p></section>`; };
  return `<div class="gx gx-res"><section class="gx-card gx-rs"><div class="gx-vh"><span class="gx-vb" style="color:var(--purple)">🧪 EN SIMULACIÓN</span><span class="gx-chip">${esc(f.version)}</span></div>
    <p class="gx-hint" style="margin:10px 0 0">Promedios esperados por jugador con los modelos que mejoraron al modelo simple en el laboratorio (remates +7%, a puerta +4%, faltas +3%, faltas recibidas +5%, goleador +2%, tarjeta +1.5%). Asistencias no tiene modelo validado. Ninguno se ha comparado todavía contra precios: no son picks.</p></section>
    ${team('Local',f.equipos.home)}${team('Visitante',f.equipos.away)}</div>`;
}
// campos por apuesta (secciones 8 y 14): intervalo, EV en los extremos, apertura → actual, a favor / en contra, fuentes, cómo
function gxDet(t){
  const iv=t.intervalo, ev=t.ev_rango, pn=t.pinnacle;
  const lin=x=>x?`${x.linea!=null?(x.linea>0?'+':'')+x.linea+' ':''}${pzAm(x.momio)}`:'—';
  return `<div class="gx-det">
    ${iv?`<div class="gx-dr"><span>Rango de probabilidad</span><b class="m">${iv.bajo}% – ${iv.alto}%</b><small>± ${iv.error_calibracion_pp} pp: error real de calibración (${esc(iv.medido_en.grupo)}, n=${iv.medido_en.n})</small></div>`:''}
    ${ev?`<div class="gx-dr"><span>EV en ese rango</span><b class="m ${t.ev_robusto?'pos':ev.alto<0?'neg':'amb'}">${ev.bajo>0?'+':''}${ev.bajo}% a ${ev.alto>0?'+':''}${ev.alto}%</b><small>${t.ev_robusto?'Valor robusto: positivo aun en el peor caso':'No es robusto: en el peor caso el EV es negativo'}</small></div>`:''}
    ${pn?`<div class="gx-dr"><span>Pinnacle</span><b class="m">${lin(pn.apertura)} → ${lin(pn.actual)}</b><small>apertura → actual · ${pn.cambios} cambios · dato de hace ${pn.antiguedad_min} min</small></div>`:''}
    ${pn&&pn.cierre?`<div class="gx-dr"><span>Cierre de Pinnacle</span><b class="m">${lin(pn.cierre)}</b><small>última cuota antes del inicio (para el CLV)</small></div>`:''}
    ${(t.a_favor||[]).length||(t.en_contra||[]).length?`<div class="gx-fc">${(t.a_favor||[]).map(x=>`<span class="gx-pl ok">✓ ${esc(x)}</span>`).join('')}${(t.en_contra||[]).map(x=>`<span class="gx-pl out">✕ ${esc(x)}</span>`).join('')}</div>`:''}
    <details class="gx-read"><summary>¿Cómo se obtuvo?</summary><ol class="gx-how">${(t.como||[]).map(x=>`<li>${esc(x.replace(/^\d+\.\s*/,''))}</li>`).join('')}</ol>
      <p class="gx-hint"><b>Validación:</b> ${esc(t.validacion||'')}</p><p class="gx-hint"><b>Fuentes:</b> ${(t.fuentes||[]).map(esc).join(' · ')}</p></details></div>`;
}
