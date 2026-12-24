// ------------------------------------------------------------ Récord · Métricas (Fases 10 y 11): por tipo de decisión, desgloses con IC,
// calibración, ventanas móviles, modelos en evaluación contra Pinnacle y auditoría de fórmulas. Todo sale de /api/metricas.
function mtPct(v){ return v==null?'—':v.toFixed(1)+'%'; }
function mtSg(v,s=''){ return v==null?'—':(v>0?'+':'')+v+s; }
function mtIc(a){ return a&&a[0]!=null?`<small class="m">${a[0]} a ${a[1]}</small>`:''; }
function mtRow(r,k){ return `<tr><td>${esc(String(r[k]??''))}</td><td class="m">${r.n}</td><td class="m">${r.W}-${r.L}</td><td class="m">${mtPct(r.acierto)}<br>${mtIc(r.acierto_ic)}</td>
  <td class="m ${r.unidades>0?'pos':r.unidades<0?'neg':''}">${mtSg(r.unidades,'u')}</td><td class="m">${mtSg(r.roi,'%')}<br>${mtIc(r.roi_ic)}</td><td class="m">${r.clv==null?'—':mtSg(r.clv,' pp')}<small class="m"> n=${r.clv_n}</small></td></tr>`; }
function mtTable(rows,k,title){ if(!rows||!rows.length) return '';
  return `<section class="gx-card gx-rs"><h4>${esc(title)}</h4><div style="overflow-x:auto"><table class="gx-tbl"><thead><tr><th></th><th>n</th><th>G-P</th><th>Acierto (IC 95%)</th><th>Unidades</th><th>ROI (IC 95%)</th><th>CLV</th></tr></thead>
  <tbody>${rows.map(r=>mtRow(r,k)).join('')}</tbody></table></div></section>`; }
function mtCalib(c){ if(!c||!c.length) return '<p class="gx-hint">Aún no hay suficientes picks por rango (mínimo 5).</p>';
  const W=300,H=220,P=30, x=v=>P+(v-30)/(90-30)*(W-2*P), y=v=>H-P-(v-30)/(90-30)*(H-2*P);
  const pts=c.map(b=>`<circle cx="${x(b.pred)}" cy="${y(Math.max(30,Math.min(90,b.real)))}" r="${Math.max(3,Math.min(9,Math.sqrt(b.n)))}" fill="var(--acc,#7fd1ff)" opacity=".85"><title>${b.rango}%: predicho ${b.pred}% · real ${b.real}% · n=${b.n}</title></circle>`).join('');
  const ticks=[30,50,70,90].map(t=>`<text x="${x(t)}" y="${H-P+14}" font-size="9" text-anchor="middle" fill="currentColor" opacity=".6">${t}%</text><text x="${P-6}" y="${y(t)+3}" font-size="9" text-anchor="end" fill="currentColor" opacity=".6">${t}%</text>`).join('');
  return `<svg viewBox="0 0 ${W} ${H}" style="width:100%;max-width:420px" role="img" aria-label="Curva de calibración">
    <line x1="${x(30)}" y1="${y(30)}" x2="${x(90)}" y2="${y(90)}" stroke="currentColor" stroke-dasharray="4 4" opacity=".4"/>${ticks}${pts}
    <text x="${W/2}" y="${H-2}" font-size="10" text-anchor="middle" fill="currentColor" opacity=".7">probabilidad estimada</text>
    <text x="10" y="${H/2}" font-size="10" text-anchor="middle" fill="currentColor" opacity=".7" transform="rotate(-90 10 ${H/2})">real</text></svg>
    <div style="overflow-x:auto"><table class="gx-tbl"><thead><tr><th>Rango</th><th>n</th><th>Estimada</th><th>Real</th></tr></thead><tbody>${c.map(b=>`<tr><td>${b.rango}%</td><td class="m">${b.n}</td><td class="m">${b.pred}%</td><td class="m">${b.real}%</td></tr>`).join('')}</tbody></table></div>`; }
function mtEval(e){ if(!e||!e.modelos) return '';
  const rows=Object.entries(e.modelos).map(([k,m])=>{ const c=m.comparaciones||{}; const cell=n=>{ const x=c[n]; if(!x) return '—'; if(x.nota) return `<small class="m">${esc(x.nota)}</small>`;
      return `<b class="m ${x.supera?'pos':x.ic95&&x.ic95[0]>0?'neg':''}">${mtSg(x.mejora_pct,'%')}</b><br><small class="m">n=${x.n}${x.bh_pasa?' · BH':''}</small>`; };
    return `<tr><td>${esc(k)}<br><small class="m">${esc(m.veredicto||'')}</small></td><td class="m">${m.n}${m.partidos?`<br><small class="m">${m.jugadores} jugadores<br>${m.partidos} partidos</small>`:''}</td><td>${cell('Promedio histórico')}</td><td>${cell('Pinnacle al predecir')}</td><td>${cell('Pinnacle al cierre')}</td><td>${cell('Modelo base')}</td><td class="m">${m.siguiente_revision??'—'}</td></tr>`; }).join('');
  const rv=(e.revisiones||[]).slice(0,10).map(r=>`<li>${esc(new Date(r.ts*1000).toISOString().slice(0,10))} · <b>${esc(r.modelo)}</b> llegó a ${r.umbral} (n=${r.n}): ${esc(r.veredicto)}</li>`).join('');
  const pd=Object.entries(e.pendientes||{}).map(([k,v])=>`<li><b>${esc(k)}</b>: ${v.n} en ${v.partidos} ${v.partidos===1?'partido':'partidos'} · con precio de Pinnacle: ${v.con_pinnacle}</li>`).join('');
  return `<section class="gx-card gx-rs"><h4>Evaluación automática (cada actualización)</h4><div style="overflow-x:auto"><table class="gx-tbl"><thead><tr><th>Modelo · versión</th><th>n</th><th>vs promedio</th><th>vs Pinnacle al predecir</th><th>vs Pinnacle al cierre</th><th>vs modelo base</th><th>Próxima revisión</th></tr></thead><tbody>${rows}</tbody></table></div>
    <p class="gx-hint">Mejora del Brier (positivo = el modelo es mejor). ${esc(e.criterio||'')}</p>${pd?`<h4 style="margin-top:10px">Registradas antes del partido, esperando resultado</h4><ul class="gx-hint">${pd}</ul>`:''}${rv?`<h4 style="margin-top:10px">Revisiones automáticas</h4><ul class="gx-hint">${rv}</ul>`:''}</section>`; }
async function viewMetricas(){
  loading('Cargando métricas…');
  let d; try{ d=await api('/api/metricas'); }catch(e){ $app.innerHTML=`<h1>📒 Récord</h1>${rdTabs('metricas')}<div class="card mut">Sin métricas todavía.</div>`; return; }
  let ev=null; try{ ev=await api('/api/evaluacion'); }catch(e){}
  const T=d.tipos||{}, t=d.temporal||{}, P=d.prospectivo||{}, A=d.auditoria||{};
  const tipos=Object.entries(T).map(([k,v])=>({grupo:k,...v}));
  const est=t.estabilidad;
  const pros=Object.entries(P).map(([k,v])=>`<tr><td>${esc(k)}<br><small class="m">${esc(v.version||'')}</small></td><td class="m">${v.n}</td>
     <td class="m">${v.brier_modelo??'—'}</td><td class="m">${v.brier_pinnacle??'—'}</td><td class="m">${v.logloss_modelo??'—'}</td><td class="m">${v.logloss_pinnacle??'—'}</td>
     <td>${v.n?(v.veredicto?`<b class="${v.veredicto==='mejor'?'pos':v.veredicto==='peor'?'neg':''}">${esc(v.veredicto)}</b>`:'—'):'—'}<br><small class="m">${esc(v.estado||'')}</small></td></tr>`).join('');
  const au=Object.entries(A).map(([k,v])=>`<tr><td>${esc(k)}</td><td class="m">${v.revisados??v.con_dato??'—'}</td><td class="m ${v.diferencias?'amb':''}">${v.diferencias??v.marcas_invalidas??0}</td><td><small>${esc(v.formula||'')}${v.nota?' · '+esc(v.nota):''}</small></td></tr>`).join('');
  const roll=(t.ventanas||[]).length?`<svg viewBox="0 0 320 120" style="width:100%;max-width:460px">${(()=>{ const v=t.ventanas.filter(w=>w.roi!=null); if(!v.length) return '';
      const mx=Math.max(20,...v.map(w=>Math.abs(w.roi))), X=i=>10+i*(300/Math.max(1,v.length-1)), Y=r=>60-r/mx*50;
      return `<line x1="10" y1="60" x2="310" y2="60" stroke="currentColor" opacity=".3"/><polyline fill="none" stroke="var(--acc,#7fd1ff)" stroke-width="2" points="${v.map((w,i)=>X(i)+','+Y(w.roi)).join(' ')}"/>
        ${v.map((w,i)=>`<circle cx="${X(i)}" cy="${Y(w.roi)}" r="2.5" fill="var(--acc,#7fd1ff)"><title>hasta ${w.hasta}: ROI ${w.roi}% · CLV ${w.clv??'—'} pp</title></circle>`).join('')}
        <text x="312" y="14" font-size="9" text-anchor="end" fill="currentColor" opacity=".6">ROI de cada ${t.ventana} picks (máx ±${Math.round(mx)}%)</text>`; })()}</svg>`:'';
  $app.innerHTML=`<h1>📒 Récord</h1>${rdTabs('metricas')}
   <div class="sub" style="margin:4px 0 10px">Todo con intervalos de confianza al 95 %: con estas muestras, casi ningún resultado es distinguible de la suerte. Unidades a 1u plano con la cuota registrada.</div>
   ${mtTable(tipos,'grupo','Por tipo de decisión (no se mezclan)')}
   <p class="gx-hint">${esc(d.nota_tipos||'')}${T['Comparación de precios (props)']&&T['Comparación de precios (props)'].unidades_con_tamano!=null?` Props con su tamaño de apuesta: ${mtSg(T['Comparación de precios (props)'].unidades_con_tamano,'u')}.`:''}</p>
   <section class="gx-card gx-rs"><h4>Modelos en evaluación contra Pinnacle (registros antes del partido)</h4><div style="overflow-x:auto"><table class="gx-tbl"><thead><tr><th>Modelo</th><th>n</th><th>Brier modelo</th><th>Brier Pinnacle</th><th>Log-loss modelo</th><th>Log-loss Pinnacle</th><th></th></tr></thead><tbody>${pros}</tbody></table></div>
     <p class="gx-hint">Menor es mejor. 150 calificados es un punto de revisión, no una prueba de significancia. Los modelos congelados no se modifican mientras se evalúan.</p></section>
   ${mtEval(ev)}
   <section class="gx-card gx-rs"><h4>Calibración (picks oficiales)</h4>${mtCalib((d.calibracion||{}).oficial)}<p class="gx-hint">Si los puntos quedan sobre la diagonal, la probabilidad estimada coincide con lo que pasó.</p></section>
   <section class="gx-card gx-rs"><h4>Estabilidad en el tiempo</h4>${roll}
     ${est?`<div class="gx-rt"><div><small>1.ª mitad (n=${est.primera_mitad.n})</small><b class="m">${mtSg(est.primera_mitad.roi,'%')}</b><em>CLV ${mtSg(est.primera_mitad.clv,' pp')}</em></div><div><small>2.ª mitad (n=${est.segunda_mitad.n})</small><b class="m">${mtSg(est.segunda_mitad.roi,'%')}</b><em>CLV ${mtSg(est.segunda_mitad.clv,' pp')}</em></div></div>`:'<p class="gx-hint">Se necesitan 40 picks calificados.</p>'}</section>
   ${mtTable(d.desglose&&d.desglose.liga,'grupo','Por liga · '+(d.alcance_desglose||''))}
   ${mtTable(d.desglose&&d.desglose.mercado,'grupo','Por mercado')}
   ${mtTable(d.desglose&&d.desglose.rango_momio,'grupo','Por rango de momio')}
   ${mtTable(d.desglose&&d.desglose.rango_probabilidad,'grupo','Por rango de probabilidad estimada')}
   ${mtTable(d.desglose&&d.desglose.base,'grupo','Por base (modelo / mercado)')}
   ${mtTable(d.desglose_extra&&d.desglose_extra.mercado,'grupo','Mercados extra por mercado (doble oportunidad, DNB, ambos anotan…)')}
   ${mtTable(d.desglose_extra&&d.desglose_extra.periodo,'grupo','Mercados extra por periodo (mitades y cuartos)')}
   <section class="gx-card gx-rs"><h4>Auditoría de fórmulas</h4><div style="overflow-x:auto"><table class="gx-tbl"><thead><tr><th></th><th>Revisados</th><th>Diferencias</th><th>Fórmula</th></tr></thead><tbody>${au}</tbody></table></div>
     <p class="gx-hint">Se recalcula todo desde la cuota y el marcador guardados y se compara con lo registrado.</p></section>`;
}
