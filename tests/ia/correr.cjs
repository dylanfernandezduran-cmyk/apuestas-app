// Ejecuta el banco (JSON por la entrada estándar) con el motor propio y devuelve las respuestas en JSON para calificarlas.
const {crear}=require('./arnes.cjs'); const P=JSON.parse(require('fs').readFileSync(0,'utf8'));
(async()=>{ const {IA,cx}=crear(process.argv[2]||null), out=[]; await IA.responder('Analiza Celtics',{cx,ctx:{},modo:'rapido'});   // calienta la caché, como en el navegador
  for(const p of P){ let ctx=Object.assign({},p.espera.ctx||{}), R; for(const [q,modo] of p.turnos){ R=await IA.responder(q,{cx,ctx,modo}); ctx=R.ctx; }
    const txt=IA.textoPlano(R), todo=[txt,...R.avisos,...R.faltan,...R.criticas].join('\n'), v=IA.verificar(txt,R.resultados||[],p.turnos.map(t=>t[0]).concat((R.interp.notas||[])));
    out.push({id:p.id,intent:R.intent,ms:R.ms,texto:txt,todo,bloques:JSON.stringify(R.bloques),tipos:R.bloques.map(b=>b.t),herr:R.pasos.map(s=>s.n),ok:R.pasos.filter(s=>s.ok).map(s=>s.n),fuentes:R.fuentes.length,avisos:R.avisos.length,faltan:R.faltan.length,criticas:R.criticas.length,limite:R.partes.some(x=>x.c==='limite'),falta:R.partes.some(x=>x.c==='falta'),sin_respaldo:R.resultados&&R.resultados.length?v.malas:[],promesas:IA.promesas(todo),sug:R.sugerencias.length}); }
  console.log(JSON.stringify(out)); })().catch(e=>{ console.error(e); process.exit(1); });
