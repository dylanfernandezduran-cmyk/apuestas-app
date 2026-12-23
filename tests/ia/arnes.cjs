/* Arnés de NRNM Intelligence para node: carga los MISMOS archivos que usa el navegador y lee datos publicados desde una carpeta.
   No sustituye motores: simRun sale de static/lab.js y sgpCalc de static/pizarra.js. */
const fs=require('fs'), zlib=require('zlib'), path=require('path'), vm=require('vm');
const RAIZ=path.resolve(__dirname,'..','..'), S=f=>path.join(RAIZ,'static',f);
const clave=r=>{ let [p,q]=r.split('?'); p=p.replace(/^\/api\//,''); if(q) p+='@'+q.split('&').filter(Boolean).sort().join('&').replace(/[^A-Za-z0-9._-]/g,'_'); return p+'.json'; };   // misma regla que staticUrl() y key_for()
const IA_JS=['calc','datos','entidades','herramientas','herramientas_datos','motor','bloques','llm','vision'];
let _foto=null; const FOTO=()=>_foto||(_foto=JSON.parse(zlib.gunzipSync(fs.readFileSync(path.join(__dirname,'foto.json.gz'))).toString('utf8')));
function crear(dir,o){ // dir: carpeta con data/, o null para usar la foto incluida
  o=o||{}; const lee=n=>{ if(!dir) return n in FOTO()?JSON.stringify(FOTO()[n]):null; const f=path.join(dir,n); return fs.existsSync(f)?fs.readFileSync(f,'utf8'):null; }; const nada=()=>{}, el=()=>({addEventListener:nada,appendChild:nada,classList:{add:nada,remove:nada,toggle:nada},style:{},dataset:{},setAttribute:nada,querySelector:()=>null,querySelectorAll:()=>[]});
  const doc=Object.assign(el(),{getElementById:()=>null,createElement:el,body:el(),documentElement:el()});
  const g={console,setTimeout,clearTimeout,Intl,Date,Math,JSON,document:doc,TextDecoder,TextEncoder,AbortController,URL,crypto:globalThis.crypto,fetch:o.fetch,localStorage:{getItem:()=>null,setItem:nada},SD:'Sin dato',esc:s=>String(s==null?'':s),ds:nada}; g.window=g; g.globalThis=g; vm.createContext(g);
  const corre=f=>vm.runInContext(fs.readFileSync(f,'utf8'),g,{filename:f}); corre(S('nrnm-core.js')); corre(S('lab.js'));
  const pz=fs.readFileSync(S('pizarra.js'),'utf8'), a=pz.indexOf('function sgpLegs('), b=pz.indexOf('function sgpRender('); vm.runInContext(pz.slice(a,b),g,{filename:'pizarra.js#sgp'});
  IA_JS.forEach(f=>{ if(fs.existsSync(S('ia/'+f+'.js'))) corre(S('ia/'+f+'.js')); });
  const IA=g.NRNMIA, lecturas=[]; let ahora=o.ahora; if(!ahora){ try{ ahora=Date.parse(JSON.parse(lee('build.json')).built)/1000+300; }catch(e){ ahora=Date.now()/1000; } }
  const leer=async r=>{ lecturas.push(r); if(o.interceptar){ const x=o.interceptar(r); if(x!==undefined){ if(x instanceof Error) throw x; return x; } } const t=lee(clave(r)); if(t==null) throw Object.assign(new Error('sin publicar'),{status:404}); return g.JSON.parse(t); };
  const datos=IA.crearDatos(leer,()=>ahora), cx={datos,simRun:vm.runInContext('simRun',g),sgpCalc:vm.runInContext('sgpCalc',g),sgpLegs:vm.runInContext('sgpLegs',g)};
  return {IA,cx,g,lecturas,ahora};
}
module.exports={crear,clave,RAIZ,FOTO};
