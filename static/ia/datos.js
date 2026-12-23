/* NRNM Intelligence · capa de datos. Sólo LEE lo que la app ya publica (mismas rutas /api que el resto de la app).
   Lleva la cuenta de qué se consultó y qué tan viejo está, para poder citar cada cifra. */
(function(root){
'use strict';
const IA=root.NRNMIA=root.NRNMIA||{};
const TTL=60e3;
// minutos a partir de los cuales un dato se marca como viejo (los momios caducan antes que un registro)
const LIMITE={cuotas:60, lesiones:240, alineaciones:240, jugadores:1440, modelos:2880, registro:1440, historico:null, otro:240};
function crearDatos(leer, ahora){
  const cache=new Map(), usados=[]; ahora=ahora||(()=>Date.now()/1000);
  async function get(ruta){
    const h=cache.get(ruta); if(h&&Date.now()-h.t<TTL) return h.p;
    const p=(async()=>{ try{ const d=await leer(ruta); return d==null?{ok:false,falta:true,ruta}:{ok:true,d,ruta}; }
      catch(e){ return {ok:false,ruta,falta:!!(e&&e.status===404),error:String((e&&e.message)||e).slice(0,160)}; } })();
    cache.set(ruta,{t:Date.now(),p}); const r=await p; if(!r.ok&&!r.falta) cache.delete(ruta); return r;
  }
  async function varios(rutas,tope){ // en paralelo con tope de conexiones
    const out=new Array(rutas.length); let i=0; const n=Math.min(tope||6,rutas.length);
    await Promise.all(Array.from({length:n},async()=>{ while(i<rutas.length){ const k=i++; out[k]=await get(rutas[k]); } })); return out;
  }
  const edad=ts=>ts?Math.max(0,Math.round((ahora()-ts)/60)):null;
  return {get,varios,edad,ahora,limpiar:()=>cache.clear()};
}
const edadTxt=m=>m==null?'sin hora publicada':m<1?'hace instantes':m<60?`hace ${m} min`:m<2880?`hace ${Math.round(m/60)} h`:`hace ${Math.round(m/1440)} días`;
// fuente citable. clase: real | calculo | mercado | modelo | experimental | registro
function fuente(datos,nombre,ruta,o){ o=o||{}; const min=o.ts?datos.edad(o.ts):null, lim=LIMITE[o.tipo||'otro'];
  return {nombre,ruta,enlace:o.enlace||null,ts:o.ts||null,min,edad:edadTxt(min),vieja:min!=null&&lim!=null&&min>lim,clase:o.clase||'real'}; }
IA.crearDatos=crearDatos; IA.fuente=fuente; IA.edadTxt=edadTxt; IA.LIMITE=LIMITE;
})(typeof globalThis!=='undefined'?globalThis:this);
