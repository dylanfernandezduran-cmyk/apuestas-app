/* Impacto de alineación en props de NBA (li-v1, experimental) + control de calidad de los props registrados.
   Lee /api/alineacion/nba/{eid} y el campo `calidad` de /api/props_valor. Nada se calcula sin datos publicados. */
const ALI={ver:{completo:['ok','Revisión completa'],reservas:['','Con reservas'],sin_valor:['no','Ya no tiene valor'],pendiente:['pe','Pendiente de reevaluación']}, n1:v=>v==null?'—':(Math.round(v*10)/10).toFixed(1), pc:v=>v==null?'—':Math.round(v*100)+'%'};
// binomial negativa: P(X=k) con media mu y dispersión r
function aliPmf(mu,r,K){ const p=r/(r+mu), o=[]; let t=Math.pow(p,r); for(let k=0;k<=K;k++){ o.push(t); t*=(k+r)/(k+1)*(1-p); } return o; }
function aliMas(mu,r,l){ const k=Math.floor(l), f=aliPmf(mu,r,k), c=f.reduce((a,b)=>a+b,0); return Number.isInteger(l)?(1-c)/(1-f[k]):1-c; }
function aliChip(q){ if(!q||!ALI.ver[q.estado]) return ''; const v=ALI.ver[q.estado]; return `<span class="pz-chip ${v[0]}">${v[1]}</span>`; }
function aliGraf(s,l,lado){ // distribución del valor: qué tan seguido cae en cada resultado
  const K=Math.max(4,Math.ceil(s.mu+2.6*Math.sqrt(s.mu+s.mu*s.mu/s.r)),l==null?0:Math.ceil(l)+1), paso=Math.max(1,Math.ceil((K+1)/18)), f=aliPmf(s.mu,s.r,K), g=[];
  for(let k=0;k<=K;k+=paso){ let p=0; for(let i=k;i<k+paso&&i<=K;i++) p+=f[i]; const c=l==null?null:k+paso-1<l?'under':k>l?'over':null; g.push({k,p,c}); }
  const m=Math.max(...g.map(x=>x.p)); const rot=x=>paso>1?`${x.k}–${x.k+paso-1}`:x.k;
  return `<div class="ali-g" role="img" aria-label="Distribución: media ${ALI.n1(s.mu)}">${g.map(x=>`<span title="${rot(x)}: ${(x.p*100).toFixed(1)}%"><em><i class="${x.c&&x.c===lado?'on':''}" style="height:${Math.max(1.5,100*x.p/m).toFixed(1)}%"></i></em><small class="mono">${x.k}</small></span>`).join('')}</div>
    ${l==null?'':`<div class="pp-leg"><span><i class="ali-on"></i>${lado==='over'?'Más':'Menos'} de ${pNum(l)}: ${ALI.pc(lado==='over'?aliMas(s.mu,s.r,l):1-aliMas(s.mu,s.r,l))}</span><span><i class="ali-off"></i>El otro lado</span></div>`}`;
}
function aliDet(t,h,ab){ return h?`<details class="ali-d"${ab?' open':''}><summary>${t}</summary><div>${h}</div></details>`:''; }
function aliRevision(q){ // 10 puntos + historia de reevaluaciones
  if(!q||!(q.puntos||[]).length) return ''; const M={ok:['✓','pos','Bien'],aviso:['!','amb','Aviso'],falla:['✕','neg','Sin resolver']};
  const pt=L=>`<div class="ali-q">${L.map(p=>{ const m=M[p.ok]||M.aviso; return `<div><b class="${m[1]}" aria-label="${m[2]}">${m[0]}</b><span><b>${esc(p.t)}</b><small>${esc(p.d)}</small></span></div>`; }).join('')}</div>`;
  const mal=q.puntos.filter(p=>p.ok!=='ok'), bien=q.puntos.filter(p=>p.ok==='ok');
  return `${mal.length?pt(mal):''}${bien.length?aliDet(`${bien.length} de ${q.puntos.length} puntos en orden`,pt(bien)):''}
    ${(q.historia||[]).length?`<div class="pp-cap">Pronóstico original y cambios</div><div class="ali-h">${q.historia.map(x=>`<div><small class="mono">${esc(pzTime(new Date(x.ts*1000).toISOString()))}</small><span><b>${x.fase==='original'?'Original':'Actualizado'}</b> · condicionada ${ALI.pc(x.p_li)} · Pinnacle ${ALI.pc(x.p_pin)}${(x.motivos||[]).length?`<small>${esc(x.motivos.join('; '))}</small>`:''}</span></div>`).join('')}</div>`:''}`;
}
async function pImpacto(){
  const C=(typeof PDET==='object'&&PDET.cur)||null, el=document.getElementById('pimp'); if(!C||!el) return;
  if(C.league==='nfl') return aliNfl(C,el);
  const mia=`${C.league}/${C.eid}/${C.aid}/${C.key}`, [A,P]=await Promise.all([C.league==='nba'?v4get(`/api/alineacion/nba/${encodeURIComponent(C.eid)}`,120000).catch(()=>null):null, v4get('/api/props_valor',120000).catch(()=>null)]);
  const D=PDET.cur, e2=document.getElementById('pimp'); if(!D||!e2||`${D.league}/${D.eid}/${D.aid}/${D.key}`!==mia) return;
  const pk=((P&&P.picks)||[]).find(p=>p.league===C.league&&String(p.eid)===C.eid&&String(p.aid)===C.aid&&p.key===C.key&&p.status==='PENDIENTE'), q=pk&&pk.calidad;
  const T=A&&(A.equipos||[]).find(t=>t.jugadores.some(j=>j.id===C.aid)), J=T&&T.jugadores.find(j=>j.id===C.aid), s=J&&J.stats[C.key], ln=(D.d.line||{}).value, lado=PDET.side;
  let h='';
  if(s){
    const V=x=>({mu:x.base,r:x.rb}), pb=ln==null?null:aliMas(s.base,s.rb,ln), pl=ln==null?null:aliMas(s.mu,s.r,ln), L=p=>p==null?null:lado==='over'?p:1-p, dif=s.mu-s.base, lbl=(D.d.label||'').toLowerCase();
    const nv=a=>{ const c=J.cambios.find(x=>x.id===a.id); return c?c.cambio:0; }, viejas=T.ausentes.filter(a=>nv(a)<=.05);
    const aus=T.ausentes.filter(a=>nv(a)>.05).map(a=>{ const nue=nv(a); return `<div class="ali-r"><span><b>${esc(a.nombre)}</b><small>${a.partidos_fuera?`${a.partidos_fuera} ${a.partidos_fuera===1?'partido':'partidos'} fuera`:'Baja nueva'} · ${ALI.n1(a.min)} min, ${ALI.n1(a.uso)} jugadas usadas, ${ALI.n1(a.ast)} ast</small></span><b class="mono">${nue>=.95?'todo nuevo':Math.round(nue*100)+'% nuevo'}</b></div>`; }).join('');
    const K={pts:'pts',reb:'reb',ast:'ast',fg3:'fg3',tov:'tov',fga:'fga'}[C.key];
    const cs=(J.con_sin||[]).filter(x=>x.sin.n>=3&&x.con.n>=3).slice(0,4).map(x=>`<div class="ali-r"><span><b>Sin ${esc(x.nombre)}</b><small>${x.sin.n} sin · ${x.con.n} con${Math.min(x.sin.n,x.con.n)<10?' · muestra chica':''}</small></span><span class="mono ali-2"><small>min</small><span>${ALI.n1(x.sin.min)} / ${ALI.n1(x.con.min)}</span>${K?`<small>${esc(lbl)}</small><span>${ALI.n1(x.sin[K])} / ${ALI.n1(x.con[K])}</span>`:''}</span></div>`).join('');
    const ab=T.jugadores.filter(j=>j.stats[C.key]).map(j=>({j,d:j.stats[C.key].mu-j.stats[C.key].base,m:j.min.li-j.min.base})).sort((a,b)=>b.d-a.d).slice(0,5).filter(x=>x.d>=.05).map(x=>`<div class="ali-r"><span><b>${esc(x.j.nombre)}</b><small>${ALI.n1(x.j.min.base)} → ${ALI.n1(x.j.min.li)} min</small></span><b class="mono">+${x.d.toFixed(1)}</b></div>`).join('');
    const du=(T.dudas||[]).filter(x=>x.min>=12&&x.id!==C.aid), t=(A.prueba||{})[C.key]||{};
    h=`<div class="pp-lc2 ali-3"><div><small>Sin el cambio</small><b class="mono">${ALI.n1(s.base)}</b></div><div><small>Con quien juega hoy</small><b class="mono ${Math.abs(dif)<.05?'':dif>0?'pos':'neg'}">${ALI.n1(s.mu)}</b></div><div><small>Minutos</small><b class="mono">${ALI.n1(J.min.base)} → ${ALI.n1(J.min.li)}</b></div>
      ${ln==null?'':`<div><small>${lado==='over'?'Más':'Menos'} de ${pNum(ln)}</small><b class="mono">${ALI.pc(L(pb))} → ${ALI.pc(L(pl))}</b></div>`}</div>
      ${aliGraf(s,ln,lado)}
      ${s.dudas&&s.dudas[1]-s.dudas[0]>=.1?`<div class="pp-note">Según las dudas (${esc(du.map(x=>x.nombre).join(', '))}), la proyección va de ${ALI.n1(s.dudas[0])} a ${ALI.n1(s.dudas[1])}.</div>`:du.length?`<div class="pp-note">En duda: ${esc(du.map(x=>x.nombre).join(', '))}.</div>`:''}
      <div class="pp-cap">Quién falta en ${esc(T.nombre)}</div>${aus||`<div class="pp-note">${viejas.length?'Ninguna baja nueva.':'Sin bajas de rotación.'}</div>`}
      ${viejas.length?`<div class="pp-note">Ya contados en sus promedios: ${esc(viejas.slice(0,6).map(a=>a.nombre).join(', '))}${viejas.length>6?` y ${viejas.length-6} más`:''}.</div>`:''}
      <div class="pp-note">${aus?'«Nuevo» es la parte de la baja que todavía no está en sus últimos 20 partidos. ':''}Alineación ${T.alineacion}${T.lesiones_vistas?`, lesiones revisadas ${pzAgo(T.lesiones_vistas)}`:''}.</div>
      ${aliDet('Con y sin cada compañero',cs&&cs+'<div class="pp-note">Promedios simples «sin / con», de esta temporada y la pasada. No separan otros cambios que ocurrieron al mismo tiempo.</div>')}
      ${aliDet('Quién absorbe la producción',ab||'<div class="pp-note">Nadie cambia de forma clara en esta estadística.</div>')}
      ${aliDet('Qué tan confiable es',`<div class="pp-note">Muestra: sus últimos ${J.n20} partidos. ${t.n?`Probado en ${t.n.toLocaleString('es-MX')} casos de 2026-27 que no usó para aprender, con las bajas publicadas 60 minutos antes: predijo ${A.acepta&&A.acepta[C.key]?t.mejora.toFixed(1)+'% mejor':'sin mejora suficiente comprobada, comparado con'} ${A.acepta&&A.acepta[C.key]?'que ':''}el mismo modelo sin alineación${t.ic&&t.ic[0]>0?` (IC 95%: ${t.ic[0].toFixed(1)} a ${t.ic[1].toFixed(1)})`:''}.`:''} ${t.lineas?(t.ll_li>t.ll_casa?'Las líneas de DraftKings siguen siendo más precisas.':'Quedó a la par de las líneas de DraftKings, sin ventaja comprobada.'):''} No genera picks.</div><div class="pp-note">Fuentes: ${esc((A.fuentes||[]).join(' · '))}</div>`)}`;
  } else if(C.league==='nba'&&A) h='<div class="pp-note">Sin proyección de alineación para este jugador: está fuera o juega menos de 15 minutos por partido.</div>';
  const rev=aliRevision(q); if(!h&&!rev){ e2.innerHTML=''; return; }
  e2.innerHTML=`${h?`<section class="ds"><h3 class="dh"><span class="ttl2">Impacto de alineación</span><span class="dr">${tag2('EXPERIMENTAL','mod')}</span></h3><div class="db">${h}</div></section>`:''}
    ${rev?`<section class="ds"><h3 class="dh"><span class="ttl2">Revisión del pick</span><span class="dr">${aliChip(q)}</span></h3><div class="db"><div class="pp-note ali-n0">${PZ_SIDE(pk.side)} ${pNum(pk.line)} registrado a ${pzAm(pk.price)}. El registro original no cambia.</div>${rev}</div></section>`:''}`;
}
// NFL: sólo acarreos de corredores (nfl-ausencias-v1); las demás estadísticas no mejoraron en la prueba
async function aliNfl(C,el){
  if(C.key!=='rush_att') return; const mia=`${C.eid}/${C.aid}`, A=await v4get(`/api/alineacion/nfl/${encodeURIComponent(C.eid)}`,120000).catch(()=>null), D=PDET.cur, e2=document.getElementById('pimp');
  const j=A&&(A.jugadores||[]).find(x=>x.id===C.aid); if(!j||!D||!e2||`${D.eid}/${D.aid}`!==mia||D.key!=='rush_att') return; const lado=PDET.side, L=p=>lado==='over'?p:1-p, d=j.mu_con-j.mu_sin, t=A.prueba||{};
  const F=x=>`<div class="ali-r"><span><b>${esc(x.nombre)}</b><small>${esc(x.pos)} · ${x.pos==='WR'||x.pos==='TE'?`${ALI.n1(x.targets)} targets`:`${ALI.n1(x.acarreos)} acarreos`} por partido${x.fuera&&x.hoy==null?' · sin tocar el balón en 2 partidos':''}</small></span><b class="mono">${Math.round(Math.abs(x.cambio)*100)}% nuevo</b></div>`, sale=(j.faltan||[]).filter(x=>x.fuera&&x.cambio>0), entra=(j.faltan||[]).filter(x=>!x.fuera&&x.cambio<0);
  e2.innerHTML=`<section class="ds"><h3 class="dh"><span class="ttl2">Impacto de ausencias</span><span class="dr">${tag2('EXPERIMENTAL','mod')}</span></h3><div class="db"><div class="pp-lc2 ali-3"><div><small>Sin el cambio</small><b class="mono">${ALI.n1(j.mu_sin)}</b></div><div><small>Con quien juega hoy</small><b class="mono ${Math.abs(d)<.05?'':d>0?'pos':'neg'}">${ALI.n1(j.mu_con)}</b></div><div><small>${lado==='over'?'Más':'Menos'} de ${pNum(j.linea)}</small><b class="mono">${ALI.pc(L(j.p_sin))} → ${ALI.pc(L(j.p_con))}</b></div>${j.p_pin==null?'':`<div><small>Pinnacle sin margen</small><b class="mono">${ALI.pc(L(j.p_pin))}</b></div>`}</div>
    ${j.rol_cambio?`<div class="pp-note"><b>Su papel cambió.</b> Promedia ${ALI.n1(j.ult3)} acarreos en sus últimos 3 partidos y ${ALI.n1(j.prom)} en los ${j.n} que usa el modelo. Esta proyección todavía no lo refleja: tómala como pendiente.</div>`:''}
    <div class="pp-cap">Quién falta en ${esc(j.equipo)}</div>${sale.map(F).join('')||'<div class="pp-note">Ninguna baja nueva que mueva sus acarreos.</div>'}${entra.length?`<div class="pp-cap">Quién está de vuelta</div>${entra.map(F).join('')}`:''}
    <div class="pp-note">«Nuevo» es la parte del cambio que todavía no está en sus últimos ${j.n} partidos.${sale.some(x=>x.hoy==null)?' Quien lleva 2 partidos sin tocar el balón se cuenta como ausente aunque no esté lesionado; si vuelve, la proyección cambia.':''}</div>
    ${aliDet('Qué tan confiable es',`<div class="pp-note">Probado en ${(t.n||0).toLocaleString('es-MX')} casos de 2025 y 2026 que no usó para aprender: predijo ${(t.mejora||0).toFixed(1)}% mejor que el mismo modelo sin ausencias (IC 95%: ${(t.ic||[0,0]).map(x=>x.toFixed(1)).join(' a ')}). Falta medirlo contra Pinnacle, así que no genera picks. Fuentes: ${esc((A.fuentes||[]).join(', '))}.</div>`)}</div></section>`;
}
// ---- registro de errores de props (página Errores)
function aliErrores(b){
  const p=b&&b.props; if(!p) return ''; const t=p.total, f=x=>`<div class="pz-ab"><div><b>${esc(x.nombre)}</b><small>${esc(x.que)}</small></div><span></span><span class="m">${x.n}</span><small class="ali-e">${x.n?`${x.pct}% acertados · se esperaba ${x.esperado}%`:'Ningún caso'}${x.n&&!x.concluye?' · muestra insuficiente':x.significativo?' · <b class="neg">patrón comprobado</b>':x.n?' · sin patrón':''}${x.despues?' · <span class="mut">se conoce después del partido</span>':''}</small></div>`;
  const rec=r=>`<div class="pz-au"><div class="pz-auh"><span class="m ${r.status==='GANADO'?'pos':'neg'}">${r.status==='GANADO'?'✓':'✕'}</span><b>${esc(r.jugador)} · ${esc(r.prop)}</b><span class="m">${r.real==null?'—':r.real}</span></div><div class="pz-aut">${r.hechos.map(h=>`<span class="pz-chip">${esc(h)}</span>`).join('')}<small class="m mut">se le daba ${ALI.pc(r.p)}</small></div>${r.detalle.length?`<p>${esc(r.detalle.join('. '))}.</p>`:''}</div>`;
  return `<div class="pz-sec"><span>Props de NBA: qué cambió</span><span class="m">${t.n} REVISADOS</span></div><p class="pz-foot">${esc(p.nota)} Total: ${t.pct}% acertados contra ${t.esperado}% esperado.</p>${p.hechos.map(f).join('')}
    ${aliDet('Calibración por grupo',(p.calibracion||[]).map(x=>`<div class="pz-tr"><span>${esc(x.grupo)} <small class="m mut">n=${x.n}</small></span><span class="m">${x.pct}% · esperado ${x.esperado}%${!x.concluye?' · pocos':x.significativo?' · <span class="neg">mal calibrado</span>':' · sin señal'}</span></div>`).join(''))}
    ${aliDet('Últimos props revisados',(p.recientes||[]).slice(0,20).map(rec).join(''))}`;
}
