/* NRNM Intelligence · herramientas (sólo lectura). Cada una consulta datos publicados o un motor que ya existe y devuelve:
   { ok, titulo, datos (compacto, para el modelo de lenguaje), hechos:[{x,c,f}], bloques:[…], fuentes:[…], avisos:[…], faltan:[…] }
   c = clase del dato: real · calculo · mercado · modelo · experimental · registro. f = índice de su fuente.
   Ninguna herramienta escribe, apuesta, ni toca modelos o registros: no existe la función para hacerlo. */
(function(root){
'use strict';
const IA=root.NRNMIA=root.NRNMIA||{}, C=IA.calc, E=IA.ent, F=C.F;
const T={};                                            // registro nombre → herramienta
const MERC={type:'string',enum:['ml','spread','total']}, LIGA={type:'string',maxLength:32,pattern:'^[a-z0-9.]+$'}, EID={type:'string',maxLength:24,pattern:'^[A-Za-z0-9_-]+$'};
const STAT={type:'string',maxLength:12,pattern:'^[a-z0-9_]+$'}, TXT={type:'string',maxLength:80};
function def(nombre,desc,props,req,run,o){ T[nombre]=Object.assign({nombre,desc,params:{type:'object',properties:props||{},required:req||[],additionalProperties:false},run,soloLectura:true},o||{}); }

// ---- validación de argumentos (el modelo de lenguaje puede mandar cualquier cosa)
function validar(esq,args){
  if(args==null) args={}; if(typeof args!=='object'||Array.isArray(args)) return {error:'argumentos inválidos'};
  const out={}; for(const k of Object.keys(args)){ const p=esq.properties[k]; if(!p) return {error:`argumento desconocido: ${String(k).slice(0,30)}`}; let v=args[k]; if(v==null||v==='') continue;
    if(p.type==='string'){ if(typeof v==='number') v=String(v); if(typeof v!=='string') return {error:`${k} debe ser texto`}; v=v.trim(); if(p.maxLength&&v.length>p.maxLength) return {error:`${k} es demasiado largo`}; if(p.enum&&!p.enum.includes(v)) return {error:`${k} debe ser uno de: ${p.enum.join(', ')}`}; if(p.pattern&&!new RegExp(p.pattern).test(v)) return {error:`${k} tiene un formato no válido`}; }
    else if(p.type==='number'||p.type==='integer'){ if(typeof v==='string'&&v.trim()!==''&&isFinite(+v)) v=+v; if(!C.fin(v)) return {error:`${k} debe ser número`}; if(p.type==='integer') v=Math.round(v); if(p.minimum!=null&&v<p.minimum||p.maximum!=null&&v>p.maximum) return {error:`${k} fuera de rango (${p.minimum??'−∞'} a ${p.maximum??'∞'})`}; }
    else if(p.type==='boolean'){ if(v==='true') v=true; if(v==='false') v=false; if(typeof v!=='boolean') return {error:`${k} debe ser verdadero o falso`}; }
    else if(p.type==='array'){ if(!Array.isArray(v)||v.length>(p.maxItems||12)) return {error:`${k} debe ser una lista corta`}; if(p.items&&p.items.type==='number'){ v=v.map(Number); if(v.some(x=>!C.fin(x))) return {error:`${k} debe tener sólo números`}; } else v=v.map(x=>String(x).slice(0,60)); if(p.items&&p.items.enum&&v.some(x=>!p.items.enum.includes(x))) return {error:`${k} sólo admite: ${p.items.enum.join(', ')}`}; }
    out[k]=v; }
  for(const r of esq.required) if(out[r]==null) return {error:`falta ${r}`};
  return {args:out};
}
const nada=(titulo,falta,fuentes)=>({ok:false,titulo,datos:{no_disponible:falta},hechos:[],bloques:[],fuentes:fuentes||[],avisos:[],faltan:[falta]});
const base=(titulo)=>({ok:true,titulo,datos:{},hechos:[],bloques:[],fuentes:[],avisos:[],faltan:[]});

// ---- partidos: índice y carga
const href=(l,e)=>`#/juego/${encodeURIComponent(l)}/${encodeURIComponent(e)}`;
const lista0=['nba','nfl','nhl','eng.1','esp.1','ita.1','ger.1','fra.1','mex.1','uefa.champions','mlb'];
function hora(ts){ try{ return new Intl.DateTimeFormat('es-MX',{timeZone:'America/Mexico_City',weekday:'short',day:'numeric',month:'short',hour:'numeric',minute:'2-digit',hour12:true}).format(new Date(ts*1000)); }catch(e){ return ''; } }
const vs=g=>(g.deporte==='futbol'||g.deporte==='tenis')?`${g.local.nombre} vs ${g.visita.nombre}`:`${g.visita.nombre} @ ${g.local.nombre}`;
async function indice(cx,liga){
  if(cx._ind&&!liga) return cx._ind; const D=cx.datos, by=new Map();
  const pon=(l,dep,id,ts,h,a,x)=>{ if(!id||!h||!a) return; const k=l+'/'+id, v=by.get(k)||{liga:l,deporte:dep,eid:String(id),ts,local:{},visita:{}}; const eq=(o,t)=>{ t=typeof t==='string'?{name:t}:t; if(t.name&&!o.nombre) o.nombre=t.name; if(t.abbr) o.abbr=t.abbr; if(t.short) o.corto=t.short; if(t.id) o.id=String(t.id); if(t.record) o.record=t.record; }; eq(v.local,h); eq(v.visita,a); Object.assign(v,x||{}); by.set(k,v); };
  const ls=liga?[liga]:lista0, rs=await D.varios(['/api/movimientos','/api/picks?scope=72h',...ls.map(l=>'/api/games?league='+l)],6);
  if(rs[0].ok) (rs[0].d.games||[]).forEach(g=>pon(g.league,g.sport,g.eid,g.start_ts,g.home,g.away,{mov:true}));
  if(rs[1].ok) (rs[1].d.items||[]).forEach(i=>{ const g=i.game||{}; pon(g.league,g.sport,g.id,Date.parse(g.date)/1000,g.home,g.away,{estado:g.state,pick:i}); });
  rs.slice(2).forEach(r=>{ if(r.ok) (r.d.games||[]).forEach(g=>pon(g.league,g.sport,g.id,Date.parse(g.date)/1000,g.home,g.away,{estado:g.state,cab:g})); });
  const out=[...by.values()].filter(g=>g.local.nombre&&g.visita.nombre).sort((a,b)=>a.ts-b.ts);
  if(!liga) cx._ind=out; return out;
}
function equiposDe(ind){ const m=new Map(); ind.forEach(g=>['local','visita'].forEach(l=>{ const t=g[l], k=g.deporte+'|'+E.norm(t.nombre); const v=m.get(k)||{nombre:t.nombre,abbr:t.abbr,id:t.id,deporte:g.deporte,liga:g.liga,partidos:[],claves:[...new Set([...E.claves(t.nombre),...(t.corto&&E.norm(t.corto).length>3?[E.norm(t.corto)]:[])])]}; v.partidos.push({g,lado:l}); m.set(k,v); })); return [...m.values()]; }
const leerJuego=(cx,l,e)=>cx.datos.get(`/api/game/${l}/${e}`);
const nom=(d,s)=>((d.game||{})[s]||{}).name||(s==='home'?'Local':'Visitante');
const LADO={local:'home',visita:'away',home:'home',away:'away'};
// bajas y dudas de un equipo: reporte de ESPN + las que sólo traen RotoWire o CBS (con su fuente)
function bajasDe(d,s){ const L=((d.injuries||{})[(((d.game||{})[s])||{}).id]||[]).map(x=>({name:x.name,pos:x.pos,kind:x.kind,status:x.status,detail:x.detail,ret:x.ret,date:x.date,fu:'ESPN'})), ya=new Set(L.map(x=>E.norm(x.name)));
  (((((d.intel||{}).sides)||{})[s]||{}).players||[]).forEach(p=>{ if(!p||!p.name||ya.has(E.norm(p.name))||!/^(out|doubt)$/.test(p.bucket||'')) return; const f=Object.entries(p.srcs||{}); L.push({name:p.name,kind:p.bucket==='out'?'confirmado':'por_confirmar',status:p.label,detail:f.length?String(f[0][1]).replace(/\.$/,''):null,fu:f.map(x=>x[0]).join('/')||'otra fuente'}); }); return L; }
async function conJuego(cx,a,titulo,fn){
  const r=await leerJuego(cx,a.liga,a.eid); if(r.ok&&r.d&&r.d.game) return fn(r.d,base(titulo(r.d)),(n,o)=>IA.fuente(cx.datos,n,r.ruta,Object.assign({enlace:href(a.liga,a.eid),ts:r.d.updated||(r.d.market||{}).now},o)));
  const ind=await indice(cx,null), g=ind.find(x=>x.liga===a.liga&&x.eid===a.eid);
  if(!g) return nada('Partido','ese partido en los datos publicados'); const lejos=g.ts-cx.datos.ahora()>48*3600, n=nada(vs(g),`el detalle de ${vs(g)}: ${lejos?`la app lo publica cuando faltan 48 h o menos y empieza ${hora(g.ts)}`:'no está en la última publicación'}`);
  const w=((g.pick||{}).pred||{}).winner; if(w&&w.probs&&w.src==='pfinal'){ const pk=await cx.datos.get('/api/picks?scope=72h'), gen=pk.ok&&pk.d.generated; n.fuentes=[IA.fuente(cx.datos,'Predicción publicada','/api/picks?scope=72h',{ts:gen&&(typeof gen==='number'?gen:Date.parse(gen)/1000),tipo:'cuotas',enlace:href(g.liga,g.eid),clase:'mercado'})]; n.hechos.push({x:`Lo que sí está publicado: ${g.local.nombre} ${F.p(w.probs.home)}, ${g.visita.nombre} ${F.p(w.probs.away)}${w.probs.draw!=null?`, empate ${F.p(w.probs.draw)}`:''} de probabilidad de referencia.`,c:'mercado',f:0}); } return n;
}

// ---- 1. búsqueda
def('buscar','Busca partidos, equipos y jugadores por nombre. Úsala primero cuando no tengas liga y eid.',{texto:TXT},['texto'],async(a,cx)=>{
  const ind=await indice(cx), eq=E.buscar(a.texto,equiposDe(ind)).slice(0,5), r=base('Búsqueda'); const ju=await jugadoresDe(cx,a.texto,null);
  r.datos={equipos:eq.map(h=>({equipo:h.x.nombre,liga:h.x.liga,partidos:h.x.partidos.slice(0,2).map(p=>({liga:p.g.liga,eid:p.g.eid,partido:vs(p.g),inicio:hora(p.g.ts),lado:p.lado}))})),
    jugadores:ju.slice(0,5).map(j=>({jugador:j.nombre,equipo:j.equipo,liga:j.liga,eid:j.eid}))};
  if(!eq.length&&!ju.length) return nada('Búsqueda',`«${a.texto}» no aparece en los partidos publicados`);
  r.fuentes=[IA.fuente(cx.datos,'Calendario publicado','/api/picks?scope=72h',{enlace:'#/partidos'})];
  r.bloques=[{t:'enlaces',items:eq.flatMap(h=>h.x.partidos.slice(0,2).map(p=>({x:`${vs(p.g)} · ${hora(p.g.ts)}`,h:href(p.g.liga,p.g.eid)}))).slice(0,6)}]; return r;
});
// jugadores con líneas publicadas (props por partido). Se buscan primero en el partido del contexto.
async function jugadoresDe(cx,texto,juego){
  const ind=await indice(cx), D=cx.datos, ahora=D.ahora(); let gs=juego?ind.filter(g=>g.liga===juego.liga&&g.eid===juego.eid):ind.filter(g=>g.deporte!=='tenis'&&g.ts>ahora-6*3600&&g.ts<ahora+48*3600).slice(0,40);
  if(juego&&!gs.length) gs=[juego];
  if(!juego){ const b=await D.get('/api/build'), pub=b.ok&&b.d.props; if(pub) gs=gs.filter(g=>pub.includes(`${g.liga}/${g.eid}`)); }      // sólo los partidos que sí tienen props publicados
  const rs=await D.varios(gs.map(g=>`/api/props/${g.liga}/${g.eid}`),8), out=[];
  rs.forEach((r,i)=>{ if(r.ok) (r.d.players||[]).forEach(p=>out.push({nombre:p.name,aid:String(p.id),equipo:(p.team||{}).name,abbr:(p.team||{}).abbr,liga:gs[i].liga,eid:gs[i].eid,claves:clavesJ(p.name),p,ts:r.d.ts,ruta:r.ruta})); });
  if(!juego||juego.liga==='nfl'){ const m=await D.get('/api/props_med'); if(m.ok) (m.d.games||[]).forEach(g=>{ if(juego&&juego.eid!==g.eid) return; const vis=new Set(); (g.rows||[]).forEach(x=>{ if(vis.has(x.player)||out.some(o=>o.nombre===x.player)) return; vis.add(x.player); out.push({nombre:x.player,aid:String(x.aid),equipo:x.team,liga:g.league,eid:g.eid,claves:clavesJ(x.player),med:(g.rows||[]).filter(y=>y.player===x.player),ts:m.d.ts,ruta:m.ruta}); }); }); }
  if(texto==null) return out; return E.buscar(texto,out).map(h=>Object.assign({s:h.s,k:h.k},h.x));
}
function clavesJ(n){ const s=E.norm(n), w=s.split(' ').filter(x=>!/^(jr|sr|ii|iii|iv)$/.test(x)), out=[s]; if(w.length>1){ const u=w[w.length-1]; out.push(w.join(' ')); if(u.length>=4) out.push(u); if(w[0].length>=5) out.push(w[0]); } return [...new Set(out)]; }

// ---- 2. calendario
const fdia=d=>{ const m=/^(\d{4})-(\d\d)-(\d\d)$/.exec(d); if(!m) return d; const x=new Date(Date.UTC(+m[1],m[2]-1,+m[3],12)); return `${['domingo','lunes','martes','miércoles','jueves','viernes','sábado'][x.getUTCDay()]} ${+m[3]} de ${['enero','febrero','marzo','abril','mayo','junio','julio','agosto','septiembre','octubre','noviembre','diciembre'][m[2]-1]}`; };
def('partidos','Lista de partidos de una fecha (AAAA-MM-DD) y liga, con la probabilidad de referencia cuando existe.',{liga:LIGA,deporte:{type:'string',enum:['nba','nfl','nhl','mlb','futbol','tenis']},fecha:{type:'string',pattern:'^20\\d\\d-\\d\\d-\\d\\d$'}},[],async(a,cx)=>{
  const hoy=E.hoyCDMX(cx.datos.ahora()), dia=a.fecha||hoy; let ind=await indice(cx); if(a.liga&&!ind.some(g=>g.liga===a.liga)) ind=ind.concat(await indice(cx,a.liga));
  const gs=ind.filter(g=>E.hoyCDMX(g.ts)===dia&&(!a.liga||g.liga===a.liga)&&(!a.deporte||g.deporte===a.deporte)), nl=a.liga?E.nombreLiga(a.liga):a.deporte?E.NOMBRE_DEP[a.deporte]:'todas las ligas';
  if(!gs.length){ const sig=ind.filter(g=>g.ts>cx.datos.ahora()&&(!a.liga||g.liga===a.liga)&&(!a.deporte||g.deporte===a.deporte))[0]; const r=nada('Partidos',`partidos de ${nl} publicados para el ${fdia(dia)}`,[IA.fuente(cx.datos,'Calendario publicado','/api/picks?scope=72h',{enlace:'#/partidos'})]); if(sig) r.hechos=[{x:`El siguiente es ${vs(sig)}, ${hora(sig.ts)}.`,c:'real'}]; return r; }
  const r=base(`Partidos del ${fdia(dia)} · ${nl}`); const prob=g=>{ const w=((g.pick||{}).pred||{}).winner; return w&&w.probs?w:null; };
  r.datos={fecha:dia,n:gs.length,partidos:gs.slice(0,20).map(g=>{ const w=prob(g); return {liga:g.liga,eid:g.eid,partido:vs(g),inicio:hora(g.ts),prob_local:w?+(w.probs.home*100).toFixed(1):null}; })};
  r.fuentes=[IA.fuente(cx.datos,'Calendario publicado','/api/picks?scope=72h',{enlace:'#/partidos'})];
  r.hechos=[{x:`Hay ${gs.length} partido${gs.length>1?'s':''} de ${nl} el ${fdia(dia)}.`,c:'real',f:0}];
  r.bloques=[{t:'tabla',titulo:r.titulo,cols:['Partido','Hora CDMX','Prob. local'],filas:gs.slice(0,20).map(g=>{ const w=prob(g); return [{x:vs(g),h:href(g.liga,g.eid)},hora(g.ts).replace(/^[^,]+, /,''),w?F.p(w.probs.home):'—']; }),nota:'Probabilidad: Pinnacle sin margen cuando existe. «—» = sin dato publicado.'}]; return r;
});

// ---- 3. ficha
function favorito(d){ const m=((d.official||{}).markets||{}).ml; if(!m) return null; const s=['home','away','draw'].filter(k=>m[k]!=null).sort((x,y)=>m[y]-m[x])[0]; return {s,p:m[s],m}; }
const nS=(d,s)=>s==='draw'?'Empate':nom(d,s);
def('partido','Resumen de un partido: probabilidades de referencia, líneas, forma, descanso, bajas y calidad de los datos.',{liga:LIGA,eid:EID},['liga','eid'],(a,cx)=>conJuego(cx,a,d=>`${nom(d,'away')} @ ${nom(d,'home')}`,(d,r,fu)=>{
  const g=d.game, H=nom(d,'home'), A=nom(d,'away'), of=(d.official||{}).markets||{}, fv=favorito(d), q=d.data_quality, th=(d.teams||{})[g.home.id]||{}, ta=(d.teams||{})[g.away.id]||{}, inj=d.injuries||{};
  r.titulo=g.sport==='futbol'||g.sport==='tenis'?`${H} vs ${A}`:r.titulo; r.fuentes=[fu('Detalle del partido',{tipo:'cuotas',clase:'mercado'})];
  const ts=Date.parse(g.date)/1000, sal=(id,k)=>bajasDe(d,String(id)===String(g.home.id)?'home':'away').filter(x=>x.kind===k).length;
  r.datos={liga:g.league,eid:g.id,local:H,visita:A,inicio:hora(ts),estado:g.state,sede:g.venue||null,prob_oficial_pct:of.ml?Object.fromEntries(Object.entries(of.ml).map(([k,v])=>[k==='home'?'local':k==='away'?'visita':'empate',+(v*100).toFixed(1)])):null,
    handicap_local:of.spread?of.spread.line:null,total:of.total?of.total.line:null,registro_local:(th.overall||{}).text||null,registro_visita:(ta.overall||{}).text||null,ultimos10_local:(th.last10||{}).text||null,ultimos10_visita:(ta.last10||{}).text||null,
    descanso_dias:d.rest?{local:(d.rest.home||{}).days,visita:(d.rest.away||{}).days}:null,bajas_confirmadas:{local:sal(g.home.id,'confirmado'),visita:sal(g.away.id,'confirmado')},en_duda:{local:sal(g.home.id,'por_confirmar'),visita:sal(g.away.id,'por_confirmar')},calidad_datos:q?q.score:null,faltantes:q?q.missing:null,origen_probabilidad:(d.official||{}).w_model===0?'Pinnacle sin margen':'mezcla del mercado y el modelo'};
  r.hechos.push({x:`${r.titulo}: ${hora(ts)}${g.venue?' en '+g.venue:''}.`,c:'real',f:0});
  if(fv) r.hechos.push({x:`Favorito: ${nS(d,fv.s)} con ${F.p(fv.p)} de probabilidad de referencia (${r.datos.origen_probabilidad}).`,c:'mercado',f:0}); else r.faltan.push('probabilidad de referencia (sin precio de Pinnacle)');
  if(th.last10&&ta.last10) r.hechos.push({x:`Últimos 10: ${H} ${th.last10.text}, ${A} ${ta.last10.text}.`,c:'real',f:0}); else r.faltan.push('forma reciente de los equipos');
  if(d.rest&&d.rest.home&&d.rest.away&&d.rest.home.days!=null) r.hechos.push({x:`Descanso: ${H} ${d.rest.home.days} día${d.rest.home.days===1?'':'s'}, ${A} ${d.rest.away.days} día${d.rest.away.days===1?'':'s'}.`,c:'real',f:0});
  if(d.injuries) r.hechos.push({x:`Bajas confirmadas: ${H} ${sal(g.home.id,'confirmado')}, ${A} ${sal(g.away.id,'confirmado')}.${sal(g.home.id,'por_confirmar')||sal(g.away.id,'por_confirmar')?` En duda: ${sal(g.home.id,'por_confirmar')} y ${sal(g.away.id,'por_confirmar')}.`:''}`,c:'real',f:0}); else r.faltan.push('reporte de lesiones');
  if(of.ml) r.bloques.push({t:'prob',titulo:'Quién gana',items:['home','draw','away'].filter(k=>of.ml[k]!=null).map(k=>({x:nS(d,k),p:of.ml[k]})),c:'mercado',nota:r.datos.origen_probabilidad});
  r.bloques.push({t:'tarjetas',items:[of.spread&&{k:'Hándicap '+(g.home.abbr||'local'),v:F.l(of.spread.line),s:F.p(of.spread.home)+' lo cubre'},of.total&&{k:'Total',v:String(of.total.line),s:F.p(of.total.over)+' más'},q&&{k:'Calidad de datos',v:q.score+'/100',s:q.level||''}].filter(Boolean)});
  if(q&&(q.missing||[]).length) r.faltan.push(...q.missing.map(String)); (d.gaps||[]).slice(0,3).forEach(x=>r.faltan.push(String(x)));
  r.bloques.push({t:'enlaces',items:[{x:'Abrir el partido',h:href(g.league,g.id)}]}); return r;
}));

// ---- 4. forma de un equipo
def('forma_equipo','Últimos partidos de un equipo (hasta 10) contra su promedio de la temporada, con intervalo de confianza.',{liga:LIGA,eid:EID,lado:{type:'string',enum:['local','visita']},n:{type:'integer',minimum:3,maximum:10}},['liga','eid','lado'],(a,cx)=>conJuego(cx,a,d=>`Forma de ${nom(d,LADO[a.lado])}`,(d,r,fu)=>{
  const s=LADO[a.lado], t=(d.teams||{})[d.game[s].id], N=nom(d,s); r.fuentes=[fu('Resultados del equipo (ESPN)',{tipo:'registro'})]; if(!t||!(t.recent||[]).length) return nada(r.titulo,`resultados recientes de ${N}`,r.fuentes);
  const n=Math.min(a.n||10,t.recent.length), rec=t.recent.slice(0,n), pf=rec.map(x=>x.pf), pc=rec.map(x=>x.pa), mg=rec.map(x=>x.pf-x.pa), W=rec.filter(x=>x.res==='W').length, D0=rec.filter(x=>x.res==='D').length, L=n-W-D0, ov=t.overall||{}, icf=C.icMedia(pf), icc=C.icMedia(pc), un=d.game.sport==='futbol'||d.game.sport==='nhl'?'goles':d.game.sport==='mlb'?'carreras':'puntos';
  const dF=icf&&C.fin(ov.pf)?icf.media-ov.pf:null, claro=icf&&C.fin(ov.pf)&&(icf.lo>ov.pf||icf.hi<ov.pf);
  r.datos={equipo:N,n,ganados:W,empatados:D0,perdidos:L,favor:+C.media(pf).toFixed(2),contra:+C.media(pc).toFixed(2),margen:+C.media(mg).toFixed(2),ic95_favor:icf?[+icf.lo.toFixed(1),+icf.hi.toFixed(1)]:null,temporada:{n:ov.n,favor:ov.pf,contra:ov.pa,registro:ov.text},en_casa:(t.home||{}).text,fuera:(t.away||{}).text,cambio_claro:!!claro,racha:t.streak,partidos:rec.map(x=>({fecha:x.date.slice(0,10),rival:x.opp,casa:x.home,marcador:x.pf+'-'+x.pa,res:x.res}))};
  r.hechos=[{x:`${N} va ${W}-${L}${D0?'-'+D0:''} en sus últimos ${n}: ${F.n(C.media(pf),1)} ${un} a favor y ${F.n(C.media(pc),1)} en contra.`,c:'real',f:0}];
  if(C.fin(ov.pf)) r.hechos.push({x:`En la temporada (${ov.text}, ${ov.n} partidos) promedia ${F.n(ov.pf,1)} a favor y ${F.n(ov.pa,1)} en contra.`,c:'real',f:0});
  if(dF!=null) r.hechos.push({x:claro?`El ataque reciente se aparta de su promedio: ${F.s(dF)} ${un}, fuera del intervalo de 95% (${F.n(icf.lo,1)} a ${F.n(icf.hi,1)}).`:`La diferencia de ataque contra su temporada (${F.s(dF)} ${un}) cabe en el azar: el intervalo de 95% va de ${F.n(icf.lo,1)} a ${F.n(icf.hi,1)}.`,c:'calculo',f:0});
  if(t.home&&t.away&&t.home.text) r.hechos.push({x:`En casa va ${t.home.text}; fuera, ${t.away.text}.`,c:'real',f:0});
  r.avisos.push(`Son ${n} partidos: muestra ${C.muestra(n)}. No está ajustada por la fuerza de los rivales.`);
  r.bloques=[{t:'barras',titulo:`Diferencia de ${un} por partido (antiguo → reciente)`,items:rec.slice().reverse().map(x=>({x:(x.home?'vs ':'@ ')+String(x.opp).split(' ').pop(),v:x.pf-x.pa}))},{t:'historial',titulo:'Resultados',items:rec.map(x=>({r:x.res,x:`${x.home?'vs':'@'} ${x.opp}`,v:`${x.pf}-${x.pa}`,s:x.date.slice(0,10)}))}]; return r;
}));

// ---- 5. comparar los equipos de un partido
def('comparar_equipos','Compara a los dos equipos de un partido: estadísticas de temporada, avanzadas, forma y descanso.',{liga:LIGA,eid:EID},['liga','eid'],(a,cx)=>conJuego(cx,a,d=>`${nom(d,'home')} contra ${nom(d,'away')}`,(d,r,fu)=>{
  const g=d.game, H=nom(d,'home'), A=nom(d,'away'), st=((d.previa||{}).stats)||[], adv=d.advanced, th=(d.teams||{})[g.home.id], ta=(d.teams||{})[g.away.id]; r.fuentes=[fu('Estadísticas del partido (ESPN)',{tipo:'registro'})];
  const fil=st.map(x=>({x:x.label,a:String(x.home),b:String(x.away),m:x.better==='home'?'a':x.better==='away'?'b':null}));
  if(th&&ta){ fil.unshift({x:'Temporada',a:(th.overall||{}).text||'—',b:(ta.overall||{}).text||'—'},{x:'Últimos 10',a:(th.last10||{}).text||'—',b:(ta.last10||{}).text||'—'}); }
  if(adv&&adv.sides&&adv.sides.home&&adv.sides.away) (adv.cols||[]).forEach(([k,l])=>{ const x=adv.sides.home[k], y=adv.sides.away[k]; if(x!=null||y!=null) fil.push({x:l,a:x==null?'—':String(x),b:y==null?'—':String(y),m:x!=null&&y!=null&&!/pace|gp/.test(k)&&x!==y?((k==='drtg'?x<y:x>y)?'a':'b'):null}); });
  if(!fil.length) return nada(r.titulo,'estadísticas comparables de los equipos',r.fuentes);
  const a1=fil.filter(f=>f.m==='a').length, b1=fil.filter(f=>f.m==='b').length; r.datos={local:H,visita:A,filas:fil.map(f=>[f.x,f.a,f.b]),mejor_local:a1,mejor_visita:b1,cruces:((d.previa||{}).clashes||[]).map(c=>c.team+': '+c.text)};
  r.hechos=[{x:`De ${a1+b1} estadísticas comparables, ${H} es mejor en ${a1} y ${A} en ${b1}.`,c:'calculo',f:0}]; ((d.previa||{}).clashes||[]).slice(0,2).forEach(c=>r.hechos.push({x:`${c.team}: ${c.text}.`,c:'real',f:0}));
  r.avisos.push('Contar ventajas no es una probabilidad: las estadísticas se traslapan entre sí y el precio ya las considera.');
  r.bloques=[{t:'comparacion',titulo:'Comparación',a:g.home.abbr||H,b:g.away.abbr||A,filas:fil.slice(0,16)}]; return r;
}));

// ---- 6. lesiones y alineaciones
def('lesiones','Lesionados y dudas de los dos equipos de un partido, con fecha del reporte.',{liga:LIGA,eid:EID,lado:{type:'string',enum:['local','visita']}},['liga','eid'],(a,cx)=>conJuego(cx,a,d=>`Lesiones · ${nom(d,'away')} @ ${nom(d,'home')}`,(d,r,fu)=>{
  const lados=a.lado?[LADO[a.lado]]:['home','away'], src=d.injuries||(d.intel||{}).sides; if(!src) return nada(r.titulo,'reporte de lesiones de este partido');
  const fil=[], fs=new Set(); r.datos={}; lados.forEach(s=>{ const L=bajasDe(d,s), N=nom(d,s); L.forEach(x=>x.fu.split('/').forEach(z=>fs.add(z))); r.datos[N]=L.map(x=>({jugador:x.name,pos:x.pos,estado:x.status,detalle:x.detail,regreso_estimado:x.ret,reporte:x.date,fuente:x.fu}));
    L.forEach(x=>fil.push([x.name+(x.pos?` (${x.pos})`:''),d.game[s].abbr||N,x.kind==='confirmado'?'Fuera':'En duda',x.detail||'—',x.ret||'—',x.fu]));
    const cor=z=>z.length>9?z.slice(0,8).join(', ')+` y ${z.length-8} más`:z.join(', '), o=L.filter(x=>x.kind==='confirmado').map(x=>x.name), q=L.filter(x=>x.kind!=='confirmado').map(x=>x.name); r.hechos.push({x:L.length?`${N}: ${o.length?'fuera '+cor(o):'sin bajas confirmadas'}${q.length?`; en duda ${cor(q)}`:''}.`:`${N}: sin lesionados en el reporte publicado.`,c:'real',f:0}); });
  r.fuentes=[fu(`Reporte de lesiones (${[...fs].join(', ')||'ESPN'})`,{tipo:'lesiones'})]; const ki=(d.model||{}).key_injuries||[]; if(ki.length) r.hechos.push({x:`Jugadores que la app marca como clave: ${ki.join(', ')}.`,c:'real',f:0});
  (((d.intel||{}).conflicts)||[]).filter(c=>lados.some(s=>String(c).includes(nom(d,s)))).slice(0,2).forEach(c=>r.avisos.push('Las fuentes no coinciden: '+c)); if(fil.some(f=>f[2]==='En duda')) r.avisos.push('Los «en duda» se resuelven cerca del inicio: vuelve a consultar antes del partido.');
  if(fil.length) r.bloques=[{t:'tabla',titulo:'Reporte de lesiones',cols:['Jugador','Equipo','Estado','Detalle','Regreso est.','Fuente'],filas:fil}]; return r;
}));
def('clima','Pronóstico del clima a la hora del partido (sólo estadios abiertos): temperatura, viento, ráfagas y lluvia.',{liga:LIGA,eid:EID},['liga','eid'],(a,cx)=>conJuego(cx,a,d=>'Clima · '+nom(d,'away')+' @ '+nom(d,'home'),async(d,r,f)=>{
  const w=d.weather||{}, v=((d.previa||{}).venue||{}).weather, sp=d.game.sport; if(['nba','nhl','tenis'].includes(sp)) return Object.assign(nada(r.titulo,'pronóstico del clima: se juega bajo techo')); if(w.status!=='ok'||w.wind_kmh==null&&w.temp_c==null){ if(w.roof&&!/open|outdoor/i.test(w.roof)) return nada(r.titulo,'pronóstico del clima: el estadio tiene techo'); if(!v||v.wind_kmh==null) return nada(r.titulo,'pronóstico del clima de ese estadio'); }
  const T=w.temp_c!=null?w.temp_c:v.temp_c, W=w.wind_kmh!=null?w.wind_kmh:v.wind_kmh, G=w.gust_kmh, P=w.precip_prob!=null?w.precip_prob:v&&v.rain_pct; r.fuentes=[f(w.source||'Pronóstico publicado',{ts:w.fetched,tipo:'clima'})]; r.datos={estadio:w.venue||(d.game||{}).venue,temp_c:T,viento_kmh:W,rafagas_kmh:G!=null?G:null,lluvia_pct:P!=null?P:null};
  r.hechos=[{x:`Pronóstico en ${r.datos.estadio}: ${T!=null?F.n(T,0)+' °C':'temperatura —'}, viento de ${W!=null?F.n(W,0)+' km/h':'—'}${G!=null?` con ráfagas de ${F.n(G,0)} km/h`:''}${P!=null?` y ${F.n(P,0)}% de probabilidad de lluvia`:''}.`,c:'real',f:0}];
  if(sp==='nfl'&&W!=null) r.hechos.push({x:W>=24?'Es viento de 15 mph o más: en el historial de NFL los partidos así quedaron por debajo del total más seguido, pero el precio actual ya lo considera.':'Es menos de 15 mph (24 km/h), el umbral en el que el historial de NFL muestra un efecto en el total.',c:'calculo',f:0}); r.avisos.push('Es un pronóstico: puede cambiar antes del inicio.'); r.bloques=[{t:'tarjetas',items:[{k:'Temperatura',v:T!=null?F.n(T,0)+' °C':'—'},{k:'Viento',v:W!=null?F.n(W,0)+' km/h':'—'},{k:'Ráfagas',v:G!=null?F.n(G,0)+' km/h':'—'},{k:'Lluvia',v:P!=null?F.n(P,0)+'%':'—'}]}]; return r; }));
def('alineaciones','Alineaciones publicadas (confirmadas o esperadas) y minutos proyectados.',{liga:LIGA,eid:EID},['liga','eid'],(a,cx)=>conJuego(cx,a,d=>`Alineaciones · ${nom(d,'away')} @ ${nom(d,'home')}`,(d,r,fu)=>{
  const sd=((d.intel||{}).sides)||{}, rot=d.lineups; r.fuentes=[fu('RotoWire y ESPN',{tipo:'alineaciones'})]; const ok=['home','away'].filter(s=>sd[s]&&(sd[s].starters||[]).length), rs=((rot||{}).sides)||{}, py=['home','away'].filter(s=>!ok.includes(s)&&rs[s]&&(rs[s].players||[]).length);
  if(!ok.length&&!py.length) return nada(r.titulo,'alineaciones de este partido (aún no publicadas por las fuentes)',r.fuentes);
  ok.forEach(s=>{ const x=sd[s], conf=/confirm/i.test(x.lineup||''); r.datos[nom(d,s)]={estado:conf?'confirmada':'esperada (sin confirmar)',titulares:x.starters}; r.hechos.push({x:`${nom(d,s)} (${conf?'confirmada':'esperada, sin confirmar'}): ${x.starters.join(', ')}.`,c:'real',f:0}); if(!conf&&!r.avisos.length) r.avisos.push('Son alineaciones esperadas: no están confirmadas por los equipos.'); });
  // sin titulares de las fuentes: lo mismo que enseña la ficha del partido (confirmada por ESPN o el quinteto de su último partido)
  py.forEach(s=>{ const x=rs[s], conf=x.status==='confirmado', de=!conf&&x.from_date?`, la de su último partido (${E.hoyCDMX(Date.parse(x.from_date)/1000)})`:''; r.datos[nom(d,s)]={estado:conf?'confirmada':'proyectada (sin confirmar)',titulares:x.players.map(p=>p.name)}; r.hechos.push({x:`${nom(d,s)} (${conf?'confirmada':'proyectada'+de}): ${x.players.map(p=>p.name).join(', ')}.`,c:'real',f:0}); if(!conf&&!r.avisos.length) r.avisos.push('Son alineaciones proyectadas: no están confirmadas por los equipos.'); });
  const m=(d.intel||{}).minutes; if(m&&(m.players||[]).length){ r.datos.minutos={equipo:m.team,jugadores:m.players.slice(0,10).map(p=>({jugador:p.name,proyectado:p.proj,promedio:p.avg}))}; r.bloques.push({t:'tabla',titulo:`Minutos proyectados · ${m.team}`,cols:['Jugador','Proyección','Promedio','Rango'],filas:m.players.slice(0,10).map(p=>[p.name,F.n(p.proj,0),F.n(p.avg,0),p.lo!=null?`${p.lo}–${p.hi}`:'—']),c:'modelo'}); }
  return r;
}));

// ---- 7. cuotas por casa
const NOCASA=/apertura|consens|opener|open line/i;      // filas de referencia, no casas donde exista ese precio
const NMK={ml:'Ganador',spread:'Hándicap',total:'Total'}, LADOS={ml:['home','draw','away'],spread:['home','away'],total:['over','under']};
const etiqueta=(d,m,s,l)=>m==='total'?`${s==='over'?'Más':'Menos'} de ${l==null?'—':l}`:`${nS(d,s)}${m==='spread'&&l!=null?' '+F.l(l):''}`;
def('cuotas','Compara los momios de cada casa para un mercado, los quita del margen y los contrasta con Pinnacle.',{liga:LIGA,eid:EID,mercado:MERC},['liga','eid','mercado'],(a,cx)=>conJuego(cx,a,d=>`Cuotas · ${NMK[a.mercado]} · ${nom(d,'away')} @ ${nom(d,'home')}`,(d,r,fu)=>{
  const M=d.market||{}, bk=(M.books||[]).filter(b=>b[a.mercado]&&b.kind!=='dudosa'&&!NOCASA.test(b.name)), m=a.mercado, sh=(M.sharp_nv||{})[m]; r.fuentes=[fu('Casas de apuestas publicadas',{tipo:'cuotas',clase:'mercado',ts:M.now||d.updated})]; if(!bk.length) return nada(r.titulo,'cuotas de este mercado',r.fuentes);
  const q=(b,s)=>{ const v=b[m][s]; return v==null?null:typeof v==='number'?{o:v,l:null}:{o:v.price,l:v.line}; }, lados=LADOS[m].filter(s=>bk.some(b=>q(b,s)&&C.momioOk(q(b,s).o)));
  const lin=s=>sh&&sh.line!=null?(m==='spread'&&s==='away'?-sh.line:sh.line):null;       // línea de Pinnacle vista desde ese lado
  const mod=s=>{ const c={}; bk.forEach(b=>{ const x=q(b,s); if(x&&x.l!=null) c[x.l]=(c[x.l]||0)+1; }); if(lin(s)!=null&&c[lin(s)]>1) return lin(s); const e=Object.entries(c).sort((x,y)=>y[1]-x[1])[0]; return e?+e[0]:null; };
  const filas=bk.map(b=>{ const n=((b.nv||{})[m])||{}; return {id:b.id,casa:b.name,x:lados.map(s=>q(b,s)),nv:lados.map(s=>n[s]),mg:(b.nv||{})[m+'_vig']}; });
  r.datos={mercado:NMK[m],n_casas:bk.length,pinnacle_sin_margen_pct:sh?Object.fromEntries(lados.filter(s=>sh[s]!=null).map(s=>[etiqueta(d,m,s,sh.line!=null?(m==='spread'&&s==='away'?-sh.line:sh.line):null),+(sh[s]*100).toFixed(1)])):null,casas:filas.map(f=>({casa:f.casa,momios:f.x.map(x=>x?`${x.l!=null?x.l+' ':''}${F.m(x.o)}`:null),margen_pct:C.fin(f.mg)?+(f.mg*100).toFixed(1):null})),mejores:{}};
  lados.forEach(s=>{ const l0=mod(s), i=lados.indexOf(s); const cand=filas.filter(f=>f.x[i]&&C.momioOk(f.x[i].o)&&(l0==null||f.x[i].l===l0)); if(!cand.length) return; const b=cand.reduce((x,y)=>y.x[i].o>x.x[i].o?y:x), pr=cand.map(f=>C.implicita(f.x[i].o)), ref=sh&&sh[s]!=null&&(l0==null||sh.line==null||lin(s)===l0)?sh[s]:null, ev=ref!=null?C.ve(ref,b.x[i].o):null;
    r.datos.mejores[etiqueta(d,m,s,l0)]={casa:b.casa,momio:F.m(b.x[i].o),implicita_pct:+(C.implicita(b.x[i].o)*100).toFixed(1),ve_vs_pinnacle_pct:ev!=null?+(ev*100).toFixed(1):null,dispersion_pp:+((Math.max(...pr)-Math.min(...pr))*100).toFixed(1),casas_en_esa_linea:cand.length};
    r.hechos.push({x:`Mejor precio para ${etiqueta(d,m,s,l0)}: ${F.m(b.x[i].o)} en ${b.casa} (implícita ${F.p(C.implicita(b.x[i].o))}${ref!=null?`; Pinnacle sin margen ${F.p(ref)}, cuota justa ${F.m(C.justa(ref))}, VE ${F.s(ev*100)}%`:''}).`,c:'mercado',f:0}); });
  const mv=Object.values(r.datos.mejores), pos=mv.filter(x=>x.ve_vs_pinnacle_pct>0), cmp=mv.some(x=>x.ve_vs_pinnacle_pct!=null); if(sh&&!cmp) r.avisos.push(`La línea más común no es la de Pinnacle (${F.l(sh.line)}): no se puede calcular el valor sin cambiar de línea.`); else if(sh) r.hechos.push({x:pos.length?`Contra Pinnacle sin margen hay ${pos.length} precio${pos.length>1?'s':''} por encima de lo justo.`:'Ningún precio publicado supera el precio justo de Pinnacle.',c:'calculo',f:0}); else r.faltan.push('precio de Pinnacle para este mercado: sin él no hay referencia justa');
  const disp=Math.max(0,...mv.map(x=>x.dispersion_pp)); if(disp>=3) r.avisos.push(`Las casas difieren hasta ${disp.toFixed(1)} pp en la misma línea. Una cuota muy distinta suele ser un precio atrasado: confírmala antes de usarla.`);
  r.bloques.push({t:'tabla',titulo:`${NMK[m]} por casa`,cols:['Casa',...lados.map(s=>m==='total'?(s==='over'?'Más':'Menos'):s==='draw'?'Empate':(d.game[s].abbr||nom(d,s))),'Margen'],filas:filas.map(f=>[f.casa,...f.x.map(x=>x&&C.momioOk(x.o)?`${x.l!=null?(m==='spread'?F.l(x.l):x.l)+' · ':''}${F.m(x.o)}`:'—'),C.fin(f.mg)?F.p(f.mg):'—']),c:'mercado'});
  if(sh) r.bloques.push({t:'prob',titulo:'Pinnacle sin margen',items:lados.filter(s=>sh[s]!=null).map(s=>({x:etiqueta(d,m,s,sh.line!=null?(m==='spread'&&s==='away'?-sh.line:sh.line):null),p:sh[s]})),c:'mercado'}); return r;
}));

// ---- 8. movimiento de línea
def('movimiento','Cómo se movió la línea o el momio desde la apertura y dónde están los boletos y el dinero.',{liga:LIGA,eid:EID,mercado:MERC},['liga','eid','mercado'],(a,cx)=>conJuego(cx,a,d=>`Movimiento · ${NMK[a.mercado]} · ${nom(d,'away')} @ ${nom(d,'home')}`,(d,r,fu)=>{
  const m=a.mercado, L=(d.lectura||[]).find(x=>x.market===m), mv=((d.market||{}).movement||{})[m], sp=((d.market||{}).splits||{})[m], sg=((d.market||{}).signals||{})[m]; r.fuentes=[fu('Historial de Pinnacle y Action Network',{tipo:'cuotas',clase:'mercado',ts:(d.market||{}).now||d.updated})];
  if(!L&&!mv) return nada(r.titulo,'historial de movimientos de este mercado',r.fuentes);
  if(L){ const pr=L.unit==='prob', f=v=>pr?F.p(v):F.n(v,1), uni=pr?'pp':'puntos', dm=pr?L.move*100:L.move; r.datos.pinnacle={apertura:pr?+(L.open*100).toFixed(1):L.open,actual:pr?+(L.now*100).toFixed(1):L.now,cambio:+dm.toFixed(2),unidad:uni,puntos_guardados:(L.series||[]).length,hacia:L.to?(m==='total'?(L.to==='over'?'Más':'Menos'):nS(d,L.to)):null};
    const suj=pr?`la probabilidad sin margen de ${nom(d,'home')}`:m==='spread'?`el hándicap de ${nom(d,'home')}`:'el total'; r.hechos.push({x:`Pinnacle: ${suj} pasó de ${f(L.open)} a ${f(L.now)} (${F.s(dm)} ${uni}).`,c:'mercado',f:0}); if(L.verdict) r.hechos.push({x:String(L.verdict).replace(/^Lectura: /,'Lectura de la app: '),c:'calculo',f:0});
    if((L.series||[]).length>1) r.bloques.push({t:'linea',titulo:pr?`Prob. sin margen de ${nom(d,'home')}`:`${NMK[m]} de Pinnacle`,series:[{x:'Pinnacle',p:L.series.map(q=>[q[0],q[1]])}],fmt:pr?'p':'n',c:'mercado'}); }
  if(mv){ const o={}; if(m==='ml'){ ['home','away'].forEach(s=>{ if(mv[s]) o[nom(d,s)]={abrio:F.m(mv[s].open),actual:F.m(mv[s].cur),cambio_pp:mv[s].d_nv_pp}; }); if(!L&&mv.home) r.hechos.push({x:`${nom(d,'home')} abrió en ${F.m(mv.home.open)} y está en ${F.m(mv.home.cur)} (${F.pp(mv.home.d_nv_pp)} sin margen).`,c:'mercado',f:0}); } else { o.linea_apertura=mv.open_line; o.linea_actual=mv.cur_line; o.cambio=mv.d_line!=null?mv.d_line:mv.d_line_home; if(mv.open_line!==mv.cur_line) r.hechos.push({x:`En el consenso de casas la línea pasó de ${mv.open_line} a ${mv.cur_line}.`,c:'mercado',f:0}); } r.datos.casas=o; }
  if(sp){ const ks=Object.keys(sp); r.datos.boletos_dinero_pct=Object.fromEntries(ks.map(k=>[m==='total'?(k==='over'?'Más':'Menos'):nS(d,k),{boletos:sp[k].t,dinero:sp[k].m}])); const top=ks.slice().sort((x,y)=>sp[y].t-sp[x].t)[0]; r.hechos.push({x:`Público: ${sp[top].t}% de los boletos y ${sp[top].m}% del dinero van con ${m==='total'?(top==='over'?'Más':'Menos'):nS(d,top)}.`,c:'mercado',f:0}); r.bloques.push({t:'tabla',titulo:'Boletos y dinero',cols:['Lado','Boletos','Dinero'],filas:ks.map(k=>[m==='total'?(k==='over'?'Más':'Menos'):nS(d,k),sp[k].t+'%',sp[k].m+'%']),nota:((d.market||{}).splits_src)||'',c:'mercado'}); } else r.faltan.push('reparto de boletos y dinero');
  if(sg&&sg.rlm) r.hechos.push({x:'La línea se movió en contra del lado con más boletos (RLM).',c:'calculo',f:0});
  r.avisos.push('En las pruebas del laboratorio, seguir movimientos, RLM o el reparto de dinero no le ganó al cierre de Pinnacle: es contexto, no una señal de apuesta.'); return r;
}));
def('movimientos_dia','Partidos con los movimientos de línea más fuertes en este momento.',{liga:LIGA,n:{type:'integer',minimum:1,maximum:15}},[],async(a,cx)=>{
  const q=await cx.datos.get('/api/movimientos'); if(!q.ok) return nada('Movimientos','movimientos de línea publicados'); const r=base('Movimientos más fuertes'), fil=[]; (q.d.games||[]).forEach(g=>{ if(a.liga&&g.league!==a.liga) return; Object.values(g.markets||{}).forEach(m=>{ if(m.d_nv_pp==null&&m.d_line==null) return; fil.push({g,m}); }); });
  if(!fil.length) return nada('Movimientos',`movimientos de línea${a.liga?' de '+E.nombreLiga(a.liga):''} en este momento`); fil.sort((x,y)=>(y.m.strength||0)-(x.m.strength||0)); const top=fil.slice(0,a.n||8), dir=(g,m)=>m.market==='total'?(m.to==='over'?'Más':'Menos'):m.to==='home'?g.home:m.to==='away'?g.away:'—';
  /* siempre desde el lado hacia el que se movió: la probabilidad sube, el hándicap baja */
  const inv=m=>m.to==='away'&&m.market!=='total', pr=(m,o)=>{ const v=(o||{}).nv; return v==null?null:inv(m)?1-v:v; }, li=(m,o)=>{ const v=(o||{}).line; return v==null?'—':m.market==='total'?String(v):F.s(inv(m)?-v:v)||'0'; };
  const camb=m=>m.d_nv_pp!=null?F.pp(Math.abs(m.d_nv_pp)):`${Math.abs(m.d_line)} pts`, de=m=>m.market==='ml'?`${F.p(pr(m,m.open))} → ${F.p(pr(m,m.now))}`:`${li(m,m.open)} → ${li(m,m.now)}`;
  r.fuentes=[IA.fuente(cx.datos,'Movimientos de Pinnacle',q.ruta,{ts:q.d.now,tipo:'cuotas',clase:'mercado',enlace:'#/movimientos'})]; r.datos={umbral_fuerte_pp:q.d.strong_pp,items:top.map(({g,m})=>({partido:`${g.away} @ ${g.home}`,liga:g.league,eid:g.eid,mercado:NMK[m.market]||m.market,hacia:dir(g,m),cambio:camb(m),de:de(m)}))};
  r.hechos=[{x:`El mayor movimiento es ${NMK[top[0].m.market]||top[0].m.market} de ${top[0].g.away} @ ${top[0].g.home}: ${camb(top[0].m)} hacia ${dir(top[0].g,top[0].m)}.`,c:'mercado',f:0}]; r.bloques=[{t:'tabla',titulo:'Movimientos',cols:['Partido','Mercado','Hacia','Apertura → actual','Cambio'],filas:top.map(({g,m})=>[{x:`${g.away} @ ${g.home}`,h:href(g.league,g.eid)},NMK[m.market]||m.market,dir(g,m),de(m),camb(m)]),c:'mercado'}];
  r.avisos.push('Que una línea se mueva no significa que quede valor en el precio nuevo.'); return r;
});

// ---- 9. de dónde sale una probabilidad
def('origen_probabilidad','Explica de dónde salió la probabilidad de un partido: Pinnacle, consenso de casas, modelo propio y su peso, y cuánto difieren.',{liga:LIGA,eid:EID,mercado:MERC},['liga','eid'],(a,cx)=>conJuego(cx,a,d=>`De dónde sale la probabilidad · ${nom(d,'away')} @ ${nom(d,'home')}`,(d,r,fu)=>{
  const m=a.mercado||'ml', of=((d.official||{}).markets||{})[m], O=(((d.probs||{}).markets||[]).find(x=>x.key===m)||{}).outcomes||[], w=(d.official||{}).w_model; r.fuentes=[fu('Pinnacle y casas publicadas',{tipo:'cuotas',clase:'mercado',ts:(d.market||{}).now||d.updated}),fu('Modelo propio NRNM',{tipo:'modelos',clase:'modelo'})]; if(!of&&!O.length) return nada(r.titulo,'probabilidades de este mercado',r.fuentes);
  const filas=O.map(o=>({x:etiqueta(d,m,o.side,o.line),of:o.p_final,pin:o.p_pin,con:o.p_nv,mod:o.p_model_raw!=null?o.p_model_raw:o.p_model})); r.datos={mercado:NMK[m],peso_del_modelo_pct:w!=null?w*100:null,explicacion:(d.official||{}).explain||null,filas:filas.map(f=>({lado:f.x,oficial:F.p(f.of),pinnacle_sin_margen:F.p(f.pin),consenso_casas:F.p(f.con),modelo_propio:F.p(f.mod)}))};
  r.hechos.push({x:w===0?'La probabilidad oficial es el precio de Pinnacle sin su margen. El modelo propio pesa 0%: se calcula y se muestra, pero no la mueve.':`La probabilidad oficial mezcla el mercado sin margen y el modelo propio${w!=null?` (peso del modelo ${F.p(w,0)})`:''}.`,c:'calculo',f:0});
  const P=((d.market||{}).books||[]).find(b=>b.id==='pin'), pm=P&&P[m]; if(pm&&m==='ml'){ const ks=LADOS.ml.filter(s=>C.momioOk(pm[s])), sv=C.sinMargen(ks.map(s=>pm[s])); if(sv){ r.hechos.push({x:`Cálculo: Pinnacle paga ${ks.map(s=>`${nS(d,s)} ${F.m(pm[s])}`).join(' y ')}. Sus implícitas suman ${F.p(1+sv.margen)}; al repartir ese ${F.p(sv.margen)} de margen quedan ${ks.map((s,i)=>`${F.p(sv.p[i])}`).join(' y ')}.`,c:'calculo',f:0}); r.datos.calculo={momios:ks.map(s=>pm[s]),suma_implicitas_pct:+((1+sv.margen)*100).toFixed(1),sin_margen_pct:sv.p.map(p=>+(p*100).toFixed(1))}; } }
  const h=filas[0]; if(h&&C.fin(h.mod)&&C.fin(h.pin)) r.hechos.push({x:`El modelo propio da ${F.p(h.mod)} a ${h.x}; Pinnacle, ${F.p(h.pin)}: difieren ${Math.abs((h.mod-h.pin)*100).toFixed(1)} pp.`,c:'modelo',f:1});
  r.avisos.push('Ningún modelo propio le ha ganado al precio de Pinnacle todavía; por eso manda el mercado.');
  r.bloques=[{t:'tabla',titulo:`${NMK[m]}: cada estimación`,cols:['Lado','Oficial','Pinnacle s/margen','Consenso','Modelo propio'],filas:filas.map(f=>[f.x,F.p(f.of),F.p(f.pin),F.p(f.con),F.p(f.mod)]),nota:'El consenso promedia las casas publicadas; puede usar otra línea que Pinnacle.',c:'mercado'}]; return r;
}));

// ---- 10. simulación con los motores que ya existen
const PATAS={local_gana:['ml','home'],visita_gana:['ml','away'],empate:['ml','draw'],local_handicap:['spread','home'],visita_handicap:['spread','away'],mas_total:['total','over'],menos_total:['total','under'],local_mas:['tt_home','over'],visita_mas:['tt_away','over'],ambos_anotan:['btts','si'],no_ambos_anotan:['btts','no']};
def('simular','Corre el simulador Monte Carlo de la app para un partido. ritmo_pct y ventaja_local_pts son supuestos hipotéticos (p. ej. −3 si falta un titular local). handicap (con lado) y total evalúan líneas distintas a la del mercado.',{liga:LIGA,eid:EID,ritmo_pct:{type:'number',minimum:-10,maximum:10},ventaja_local_pts:{type:'number',minimum:-10,maximum:10},handicap:{type:'number',minimum:-60,maximum:60},lado:{type:'string',enum:['local','visita']},total:{type:'number',minimum:0.5,maximum:400}},['liga','eid'],(a,cx)=>conJuego(cx,a,d=>`Simulación · ${nom(d,'away')} @ ${nom(d,'home')}`,(d,r,fu)=>{
  const mo=d.model; r.fuentes=[fu('Simulador Monte Carlo de NRNM',{tipo:'modelos',clase:'modelo'})]; if(typeof cx.simRun!=='function'||!mo||(mo.exp_total==null&&mo.lam_home==null)) return nada(r.titulo,'parámetros del simulador para este partido',r.fuentes);
  const alt=a.ritmo_pct||a.ventaja_local_pts, b=cx.simRun(d,{}), x=alt?cx.simRun(d,{pace:1+(a.ritmo_pct||0)/100,eff:a.ventaja_local_pts||0}):null, H=nom(d,'home'), A=nom(d,'away'), se=100*Math.sqrt(.25/b.N), dec=b.pois?1:0;
  const pk=q=>({local_gana:F.p(q.hw),empate:q.dr?F.p(q.dr):null,visita_gana:F.p(q.aw),puntos_local:+q.h.toFixed(1),puntos_visita:+q.a.toFixed(1),local_cubre:q.sLine!=null?{linea:q.sLine,p:F.p(q.cov)}:null,mas_del_total:q.tLine!=null?{linea:q.tLine,p:F.p(q.ov)}:null}); r.datos={simulaciones:b.N,distribucion:b.pois?'Poisson por equipo':'normal de margen y total',centrada_en_mercado:b.cal,base:pk(b)}; if(x) r.datos.escenario=Object.assign({supuesto:{ritmo_pct:a.ritmo_pct||0,ventaja_local_pts:a.ventaja_local_pts||0}},pk(x));
  r.hechos.push({x:`En ${F.n(b.N)} simulaciones, ${H} gana ${F.p(b.hw)}, ${A} ${F.p(b.aw)}${b.dr>0.001?` y empatan ${F.p(b.dr)}`:''}. Marcador medio: ${H} ${b.h.toFixed(dec)}, ${A} ${b.a.toFixed(dec)}.`,c:'modelo',f:0}); if(b.cov!=null) r.hechos.push({x:`${H} ${F.l(b.sLine)} cubre ${F.p(b.cov)}${b.ov!=null?`; más de ${b.tLine} puntos, ${F.p(b.ov)}`:''}.`,c:'modelo',f:0});
  const Z=x||b, linea=(v,L,sg,n)=>{ let g=0,e=0; v.forEach(y=>{ const z=(y-L)*sg; if(z>0) g++; else if(z===0) e++; }); const N=v.length; r.datos.linea_pedida=(r.datos.linea_pedida||[]).concat({linea:n,gana:F.p(g/N),empuje:e?F.p(e/N):null}); r.hechos.unshift({x:`${n} se cumple en ${F.p(g/N)} de las simulaciones${e?` (${F.p(e/N)} queda en empate con la línea)`:''}: su momio justo sería ${F.m(C.justa(g/(N-e)))}.`,c:'modelo',f:0}); r.bloques.push({t:'prob',titulo:'La línea que preguntas',items:[{x:n,p:g/N}],nota:`Línea actual del mercado: ${n.startsWith('Más')||n.startsWith('Menos')?Z.tLine??'sin dato':`${H} ${Z.sLine!=null?F.l(Z.sLine):'sin dato'}`}`,c:'modelo'}); };
  if(a.handicap!=null&&Z.mars) a.lado==='visita'?linea(Z.mars,a.handicap,-1,`${A} ${F.l(a.handicap)}`):linea(Z.mars,-a.handicap,1,`${H} ${F.l(a.handicap)}`);
  const raro=a.total!=null&&Z.tLine&&(a.total<Z.tLine*.65||a.total>Z.tLine*1.5);      // 13.5 o 105.5 no es el total del partido: es de un equipo, una mitad o un jugador
  if(raro) r.hechos.unshift({x:`${a.total} no corresponde al total de este partido (la línea está en ${Z.tLine}). Si es de un equipo o de una mitad, la app no lo simula: mira si está registrado preguntando por el estado del pick.`,c:'falta',f:0});
  else if(a.total!=null&&Z.tots) linea(Z.tots,a.total,a.lado==='visita'?-1:1,`${a.lado==='visita'?'Menos':'Más'} de ${a.total}`);
  if(x) r.hechos.push({x:`Con tu supuesto (${[a.ventaja_local_pts?`${F.s(a.ventaja_local_pts)} puntos para ${H}`:'',a.ritmo_pct?`ritmo ${F.s(a.ritmo_pct,0)}%`:''].filter(Boolean).join(', ')}), ${H} ganaría ${F.p(x.hw)} en vez de ${F.p(b.hw)} (${F.pp((x.hw-b.hw)*100)}).`,c:'experimental',f:0});
  const of=((d.official||{}).markets||{}).ml; if(b.cal&&of&&C.fin(of.home)&&Math.abs(of.home-b.hw)>=.01) r.hechos.push({x:`La probabilidad oficial es ${H} ${F.p(of.home)}, ${A} ${F.p(of.away)}: la simulación no la iguala porque se ajusta a la vez al ganador, al hándicap y al total. Manda la oficial.`,c:'mercado',f:0});
  r.avisos.push(b.cal?'La simulación está centrada en la probabilidad oficial (Pinnacle): describe la dispersión del resultado, no aporta una ventaja sobre el mercado.':'La simulación parte del modelo propio, que no le ha ganado al mercado.',`Error de simulación: hasta ±${(1.96*se).toFixed(1)} pp.`); if(x) r.avisos.push('El tamaño del ajuste es tu supuesto: la app no mide cuántos puntos vale un jugador.');
  const hist=(v,l,t)=>{ const s=v.slice().sort((p,q)=>p-q), lo=s[Math.floor(s.length*.01)], hi=s[Math.floor(s.length*.99)], K=22, w=(hi-lo)/K||1, c=new Array(K).fill(0); v.forEach(y=>{ if(y>=lo&&y<=hi) c[Math.min(K-1,Math.floor((y-lo)/w))]++; }); return {t:'hist',titulo:t,lo:+lo.toFixed(1),hi:+hi.toFixed(1),v:c,ref:l,c:'modelo'}; }, S=x||b;
  r.bloques.push({t:'prob',titulo:x?'Con tu supuesto':'Resultado simulado',items:[{x:H,p:S.hw},S.dr>.001&&{x:'Empate',p:S.dr},{x:A,p:S.aw}].filter(Boolean),c:x?'experimental':'modelo'}); if(S.tots) r.bloques.push(hist(S.tots,S.tLine,'Distribución del total')); if(S.mars) r.bloques.push(hist(S.mars,S.sLine!=null?-S.sLine:null,`Distribución del margen (${H} − ${A})`)); return r;
}));
def('simular_combinacion','Probabilidad conjunta de 2 a 5 resultados del MISMO partido con el motor de combinaciones de la app (respeta la dependencia).',{liga:LIGA,eid:EID,patas:{type:'array',maxItems:5,items:{type:'string',enum:Object.keys(PATAS)}},momio:{type:'number'}},['liga','eid','patas'],(a,cx)=>conJuego(cx,a,d=>`Combinación · ${nom(d,'away')} @ ${nom(d,'home')}`,(d,r,fu)=>{
  const s=d.sim; r.fuentes=[fu('Motor de combinaciones (derivado de Pinnacle)',{tipo:'modelos',clase:'experimental'})]; if(!s||!s.sgp||typeof cx.sgpCalc!=='function') return nada(r.titulo,'parámetros del motor de combinaciones para este partido',r.fuentes); if(a.patas.length<2) return nada(r.titulo,'al menos dos resultados para combinar',r.fuentes);
  const L=cx.sgpLegs(s), legs=a.patas.map(k=>L.find(l=>l[0]===PATAS[k][0]&&l[1]===PATAS[k][1])); if(legs.some(l=>!l)) return nada(r.titulo,'uno de esos resultados en el motor de este deporte',r.fuentes); const q=cx.sgpCalc(s,legs); if(!q||q.no||!C.fin(q.pj)) return nada(r.titulo,(q&&q.no)||'cálculo de esa combinación',r.fuentes);
  const prod=q.mg.reduce((x,y)=>x*y,1), nm=l=>String(l[2]).replace(/^Gana el local|^Local/,m=>m.replace(/el local|Local/,nom(d,'home'))).replace(/^Gana el visitante|^Visitante/,m=>m.replace(/el visitante|Visitante/,nom(d,'away')));
  r.datos={patas:legs.map((l,i)=>({resultado:nm(l),p:F.p(q.mg[i])})),conjunta:F.p(q.pj),si_fueran_independientes:F.p(prod),momio_justo:F.m(C.justa(q.pj)),metodo:q.metodo}; r.hechos=[{x:`Juntas ocurren ${F.p(q.pj)} de las veces según el motor (momio justo ${F.m(C.justa(q.pj))}). Multiplicarlas como si fueran independientes daría ${F.p(prod)}.`,c:'experimental',f:0}];
  if(C.momioOk(a.momio)){ const ev=C.ve(q.pj,a.momio); r.datos.ve_pct=+(ev*100).toFixed(1); r.hechos.push({x:`A ${F.m(a.momio)} el valor esperado sería ${F.s(ev*100)}%.`,c:'calculo',f:0}); }
  r.avisos.push('Motor EXPERIMENTAL: en las pruebas no se ha validado contra precios reales de combinadas.','Cada resultado extra baja la probabilidad de acertar todo.'); r.bloques=[{t:'prob',titulo:'Cada resultado y todos juntos',items:legs.map((l,i)=>({x:nm(l),p:q.mg[i]})).concat([{x:'Todos juntos',p:q.pj}]),c:'experimental'}]; return r;
}));

Object.assign(IA,{T,def,validar,indice,equiposDe,jugadoresDe,conJuego,herr:{NOCASA,bajasDe,dia:fdia,base,nada,href,hora,vs,nom,nS,LADO,NMK,LIGA,EID,STAT,TXT,MERC,clavesJ,etiqueta,favorito,PATAS}});
})(typeof globalThis!=='undefined'?globalThis:this);
