/* Genera worker/src/herramientas.js a partir de las herramientas reales de la app (una sola fuente de verdad).
   Uso: node tests/ia/esquemas.cjs         → escribe el archivo
        node tests/ia/esquemas.cjs --ver   → imprime lo que debería contener (lo compara la prueba) */
const fs=require('fs'), path=require('path'), {crear,RAIZ}=require('./arnes.cjs'), {IA}=crear(null);
const corto=p=>{ const o={}; Object.entries(p).forEach(([k,v])=>{ if(!['pattern','maxLength'].includes(k)) o[k]=k==='items'?corto(v):v; }); return o; };   // los formatos los revisa la app al ejecutar; aquí sólo gastan cupo
const L=Object.values(IA.T).map(t=>({name:t.nombre,description:t.desc,parameters:{type:'object',properties:Object.fromEntries(Object.entries(t.params.properties).map(([k,v])=>[k,corto(v)])),required:t.params.required}}));
const s='// Generado por tests/ia/esquemas.cjs. No editar a mano.\nexport default [\n'+L.map(x=>'  '+JSON.stringify(x)).join(',\n')+'\n];\n';
if(process.argv[2]==='--ver') process.stdout.write(s); else { fs.writeFileSync(path.join(RAIZ,'worker/src/herramientas.js'),s); console.log(L.length,'herramientas,',s.length,'caracteres'); }
