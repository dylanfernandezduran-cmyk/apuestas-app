// ------------------------------------------------------------ Escáner integral (Fase 12): todos los mercados de las próximas 36 h,
// con filtros (deporte, liga, mercado, equipo, jugador, casa, momio, probabilidad, EV, calidad, estado) y orden por probabilidad o EV.
// Datos de /api/escaner. «—» = el dato no existe; nunca se rellena.
const ESC={f:{sport:'',league:'',tipo:'',estado:'operativo',book:'',q:'',pmin:'',evmin:'',omin:'',omax:'',cmin:'',mejor:false},sort:'ev'};
function escNum(v){ return v===''||v==null?null:Number(v); }
function escFilter(rows){ const f=ESC.f, pm=escNum(f.pmin), em=escNum(f.evmin), o1=escNum(f.omin), o2=escNum(f.omax), cm=escNum(f.cmin), q=(f.q||'').toLowerCase();
  return rows.filter(r=>(!f.sport||r.sport===f.sport)&&(!f.league||r.league===f.league)&&(!f.tipo||r.tipo===f.tipo)&&(!f.estado||r.estado===f.estado)&&(!f.book||r.book===f.book)
    &&(!q||[r.home,r.away,r.team,r.player,r.label,r.market].some(x=>x&&x.toLowerCase().includes(q)))
    &&(pm==null||(r.p!=null&&r.p*100>=pm))&&(em==null||(r.ev!=null&&r.ev>=em))&&(o1==null||(r.odds!=null&&r.odds>=o1))&&(o2==null||(r.odds!=null&&r.odds<=o2))
    &&(cm==null||(r.calidad!=null&&r.calidad>=cm))&&(!f.mejor||r.mejor_del_partido)); }
function escSet(k,v){ ESC.f[k]=v; escDraw(); }
function escSort(k){ ESC.sort=k; escDraw(); }
function escOpts(vals,cur){ return ['<option value="">Todos</option>',...[...new Set(vals.filter(Boolean))].sort().map(v=>`<option ${v===cur?'selected':''}>${esc(v)}</option>`)].join(''); }
function escDraw(){
  const d=window.__esc; if(!d) return; const all=d.rows||[], f=ESC.f;
  let rows=escFilter(all);
  rows.sort((a,b)=>ESC.sort==='p'?((b.p??-1)-(a.p??-1)):ESC.sort==='hora'?(a.start_ts-b.start_ts):((b.ev??-99)-(a.ev??-99)));
  const t=x=>x==null?'—':x; const pc=v=>v==null?'—':(v*100).toFixed(1)+'%';
  const sel=(k,vals,lab)=>`<label class="esc-f"><small>${lab}</small><select onchange="escSet('${k}',this.value)">${escOpts(vals,f[k])}</select></label>`;
  const inp=(k,lab,ph)=>`<label class="esc-f"><small>${lab}</small><input inputmode="decimal" value="${esc(f[k])}" placeholder="${ph}" onchange="escSet('${k}',this.value)"></label>`;
  const F=document.getElementById('escf');
  if(F&&!F.dataset.on){ F.dataset.on=1; F.innerHTML=`<div class="esc-fs">${sel('sport',all.map(r=>r.sport),'Deporte')}${sel('league',all.map(r=>r.league),'Liga')}${sel('tipo',all.map(r=>r.tipo),'Mercado')}
      ${sel('estado',all.map(r=>r.estado),'Estado')}${sel('book',all.map(r=>r.book),'Casa')}
      <label class="esc-f" style="grid-column:span 2"><small>Equipo o jugador</small><input value="${esc(f.q)}" placeholder="Buscar…" oninput="escSet('q',this.value)"></label>
      ${inp('pmin','Prob. mín. %','50')}${inp('evmin','EV mín. %','0')}${inp('omin','Momio desde','-200')}${inp('omax','Momio hasta','+150')}${inp('cmin','Calidad mín.','60')}
      <label class="esc-f"><small>Sólo el mejor de cada partido</small><input type="checkbox" ${f.mejor?'checked':''} onchange="escSet('mejor',this.checked)"></label></div>`; }
  const L=document.getElementById('escl');
  L.innerHTML=`<div class="pills" style="margin:8px 0">${[['ev','Ordenar por EV'],['p','Por probabilidad'],['hora','Por hora']].map(([k,l])=>`<span class="pill ${ESC.sort===k?'on':''}" onclick="escSort('${k}')">${l}</span>`).join('')}</div>
    <div class="sub">${rows.length} de ${all.length} mercados</div>
    ${rows.slice(0,200).map(r=>`<div class="gx-card gx-rs esc-r ${r.estado}"><div class="esc-h"><span class="gx-chip">${esc(r.estado==='operativo'?'✅ operativo':'🧪 experimental')}</span>${r.mejor_del_partido?'<span class="gx-chip">⭐ mejor del partido</span>':''}<small class="m">${esc((r.league||'').toUpperCase())} · ${fmtShort(new Date(r.start_ts*1000).toISOString())} ${fmtTime(new Date(r.start_ts*1000).toISOString())}</small></div>
      <div><b>${esc(escLbl(r))}</b> <small class="m">${esc(r.market)}</small></div><div class="sub">${esc(r.away||'')} @ ${esc(r.home||'')}</div>
      <div class="gx-rt"><div><small>Casa</small><b class="m">${esc(t(r.book))}</b><em>${r.odds==null?'—':pzAm(r.odds)}</em></div><div><small>Prob.</small><b class="m">${pc(r.p)}</b><em>${esc(r.p_src==='Pinnacle sin margen'?'Pinnacle':'modelo')}${r.p_ref!=null?` · Pin ${pc(r.p_ref)}`:''}</em></div>
        <div><small>EV</small><b class="m ${r.ev>0?'pos':r.ev<0?'neg':''}">${r.ev==null?'—':(r.ev>0?'+':'')+r.ev.toFixed(1)+'%'}</b></div><div><small>Calidad</small><b class="m">${t(r.calidad)}</b></div></div>
      <p class="gx-hint">${esc(r.validacion||'')}</p></div>`).join('')}`;
}
async function viewEscaner(){
  loading('Cargando escáner…');
  let d; try{ d=await api('/api/escaner'); }catch(e){ $app.innerHTML='<div class="card mut">Escáner no disponible.</div>'; return; }
  window.__esc=d; const fz=d.faltantes||{};
  $app.innerHTML=`<h1>🔎 Escáner</h1><div class="sub" style="margin-bottom:8px">${esc(d.nota||'')}</div>
    <details class="gx-card gx-rs"><summary><b>Filtros</b></summary><div id="escf"></div></details>
    <details class="gx-card gx-rs"><summary><b>Datos faltantes y actualización de fuentes</b></summary>
      <div class="gx-rt"><div><small>Sin precio de casa</small><b class="m">${fz.sin_precio??0}</b></div><div><small>Sin EV</small><b class="m">${fz.sin_ev??0}</b></div><div><small>Sin calidad</small><b class="m">${fz.sin_calidad??0}</b></div><div><small>Total</small><b class="m">${fz.total??0}</b></div></div>
      <div style="overflow-x:auto"><table class="gx-tbl"><thead><tr><th>Fuente</th><th>Última actualización</th></tr></thead><tbody>${(d.fuentes||[]).map(x=>`<tr><td>${esc(x.fuente)}</td><td class="m ${x.hace_min>180?'amb':''}">hace ${x.hace_min<60?x.hace_min+' min':Math.round(x.hace_min/60)+' h'}</td></tr>`).join('')}</tbody></table></div></details>
    <div id="escl"></div>`;
  escDraw();
}

/* «Local»/«Visitante» -> nombre del equipo (sólo presentación; el servidor sigue usando la etiqueta para saber el lado) */
function escLbl(r){
  const l=String(r.label||'');
  const m=l.match(/^(Local|Visitante)\b\s*(.*)$/);
  if(!m) return l;
  const team=m[1]==='Local'?r.home:r.away;
  return team?(team+(m[2]?' '+m[2]:'')):l;
}
