/* NRNM Intelligence · cálculo determinista.
   Toda cifra derivada que muestra el asistente sale de aquí (o de los motores que ya existen: nrnm-core.js, lab.js, pizarra.js).
   El modelo de lenguaje NUNCA hace estas cuentas. Funciones puras, sin DOM ni red. */
(function(root){
'use strict';
const IA=root.NRNMIA=root.NRNMIA||{};
const fin=x=>typeof x==='number'&&isFinite(x);
const nums=a=>(a||[]).filter(fin);

// ---- momios (las fórmulas base viven en nrnm-core.js; aquí sólo se validan las entradas)
const momioOk=o=>fin(o)&&Math.abs(o)>=100&&Math.abs(o)<=100000;
function implicita(o){ return momioOk(o)?(o<0?-o/(-o+100):100/(o+100)):null; }
function decimalDe(o){ return momioOk(o)?(o<0?1+100/-o:1+o/100):null; }
function americanoDe(dec){ return fin(dec)&&dec>1?(dec>=2?Math.round((dec-1)*100):Math.round(-100/(dec-1))):null; }
const exactoDe=dec=>fin(dec)&&dec>1?(dec>=2?(dec-1)*100:-100/(dec-1)):null;      // sin redondear: 1.95 debe dar 7.25 % de valor, no el de −105
function justa(p){ return fin(p)&&p>0&&p<1?americanoDe(1/p):null; }
function sinMargen(momios){ // reparto proporcional: el mismo método que usa la app
  const ps=momios.map(implicita); if(!ps.length||ps.some(p=>p==null)) return null;
  const s=ps.reduce((a,b)=>a+b,0); return {p:ps.map(x=>x/s), margen:s-1};
}
function ve(p,o){ const d=decimalDe(o); return fin(p)&&d!=null?p*d-1:null; }

// ---- descriptiva
const media=a=>{ a=nums(a); return a.length?a.reduce((x,y)=>x+y,0)/a.length:null; };
function cuantil(a,q){ a=nums(a).slice().sort((x,y)=>x-y); if(!a.length) return null; const i=(a.length-1)*q, l=Math.floor(i), h=Math.ceil(i); return a[l]+(a[h]-a[l])*(i-l); }
const mediana=a=>cuantil(a,.5);
function desv(a){ a=nums(a); if(a.length<2) return null; const m=media(a); return Math.sqrt(a.reduce((s,x)=>s+(x-m)*(x-m),0)/(a.length-1)); }
// t de Student al 97.5 % (dos colas 95 %)
const T975=[12.706,4.303,3.182,2.776,2.571,2.447,2.365,2.306,2.262,2.228,2.201,2.179,2.160,2.145,2.131,2.120,2.110,2.101,2.093,2.086,2.080,2.074,2.069,2.064,2.060,2.056,2.052,2.048,2.045,2.042];
const t975=gl=>gl<1?null:gl<=30?T975[gl-1]:gl<=60?2.0:1.96;
function icMedia(a){ a=nums(a); const n=a.length; if(n<2) return null; const m=media(a), e=t975(n-1)*desv(a)/Math.sqrt(n); return {n, media:m, lo:m-e, hi:m+e}; }
function wilson(k,n,z){ // IC 95 % de una proporción; aguanta muestras chicas
  if(!fin(k)||!fin(n)||n<=0||k<0||k>n) return null; z=z||1.959964;
  const p=k/n, z2=z*z, d=1+z2/n, c=(p+z2/(2*n))/d, h=z*Math.sqrt(p*(1-p)/n+z2/(4*n*n))/d;
  return {k,n,p,lo:Math.max(0,c-h),hi:Math.min(1,c+h)};
}
function sobreLinea(vals,linea){
  vals=nums(vals); if(!vals.length||!fin(linea)) return null;
  const over=vals.filter(v=>v>linea).length, under=vals.filter(v=>v<linea).length, push=vals.length-over-under, n=over+under;
  return {over,under,push,n,frec:n?over/n:null,ic:n?wilson(over,n):null};
}
function tendencia(vals){ // vals en orden cronológico (antiguo → reciente): pendiente por partido con IC 95 %
  vals=nums(vals); const n=vals.length; if(n<4) return null;
  const mx=(n-1)/2, my=media(vals); let sxy=0,sxx=0; vals.forEach((y,x)=>{ sxy+=(x-mx)*(y-my); sxx+=(x-mx)*(x-mx); });
  const b=sxy/sxx, a=my-b*mx; let sse=0; vals.forEach((y,x)=>{ const e=y-(a+b*x); sse+=e*e; });
  const se=Math.sqrt(sse/(n-2)/sxx), m=t975(n-2)*se;
  return {n,b,lo:b-m,hi:b+m,clara:(b-m)*(b+m)>0};
}
function racha(res){ // ['W','W','L',…] del más reciente al más antiguo
  if(!res||!res.length) return null; const r=res[0]; let n=0; while(n<res.length&&res[n]===r) n++; return {r,n};
}
function difProporciones(k1,n1,k2,n2){ // Newcombe: IC de la diferencia a partir de los de Wilson
  const a=wilson(k1,n1), b=wilson(k2,n2); if(!a||!b) return null; const d=a.p-b.p;
  const lo=d-Math.sqrt((a.p-a.lo)**2+(b.hi-b.p)**2), hi=d+Math.sqrt((a.hi-a.p)**2+(b.p-b.lo)**2);
  return {d,lo,hi,clara:lo*hi>0};
}
function difMedias(x,y){ // Welch
  x=nums(x); y=nums(y); if(x.length<2||y.length<2) return null;
  const vx=desv(x)**2/x.length, vy=desv(y)**2/y.length, se=Math.sqrt(vx+vy), d=media(x)-media(y); if(!se) return {d,lo:d,hi:d,clara:d!==0};
  const gl=Math.max(1,Math.round((vx+vy)**2/((vx**2)/(x.length-1)+(vy**2)/(y.length-1)))), m=t975(gl)*se;
  return {d,lo:d-m,hi:d+m,clara:(d-m)*(d+m)>0,gl};
}
function correlacion(x,y){
  const n=Math.min((x||[]).length,(y||[]).length); if(n<5) return null; x=x.slice(0,n); y=y.slice(0,n);
  const mx=media(x),my=media(y); let a=0,b=0,c=0; for(let i=0;i<n;i++){ a+=(x[i]-mx)*(y[i]-my); b+=(x[i]-mx)**2; c+=(y[i]-my)**2; }
  if(!b||!c) return null; const r=a/Math.sqrt(b*c), z=.5*Math.log((1+r)/(1-r)), e=1.96/Math.sqrt(n-3), t=v=>(Math.exp(2*v)-1)/(Math.exp(2*v)+1);
  return {n,r,lo:Math.abs(r)<1?t(z-e):r,hi:Math.abs(r)<1?t(z+e):r};
}
function histograma(vals,clases){
  vals=nums(vals); if(vals.length<3) return null; const lo=Math.min(...vals), hi=Math.max(...vals); if(lo===hi) return null;
  const k=clases||Math.min(12,Math.max(5,Math.ceil(Math.sqrt(vals.length)))), w=(hi-lo)/k, c=new Array(k).fill(0);
  vals.forEach(v=>{ c[Math.min(k-1,Math.floor((v-lo)/w))]++; }); return {lo,hi,w,c};
}
// etiqueta de tamaño de muestra: mismos cortes que usa la app para «muestra chica» (n<30) y para juzgar un modelo (n≥150)
const muestra=n=>!fin(n)||n<=0?'sin muestra':n<10?'muy chica':n<30?'chica':n<150?'moderada':'amplia';

// ---- calculadora de texto: sólo números, + − × ÷ ^ ( ) y %. Sin eval.
function expresion(txt){
  let s=String(txt||'').replace(/,(?=\d{3}(\D|$))/g,'').replace(/[×xX]/g,'*').replace(/÷/g,'/').replace(/−/g,'-').replace(/\s+/g,'');
  if(!s||s.length>120||!/^[-+*/^().%\d]+$/.test(s)||!/\d/.test(s)) return null;
  let i=0; const err=()=>{ throw new Error('expresión'); };
  const num=()=>{ const m=/^\d+(\.\d+)?|^\.\d+/.exec(s.slice(i)); if(!m) err(); i+=m[0].length; let v=+m[0]; while(s[i]==='%'){ v/=100; i++; } return v; };
  const base=()=>{ if(s[i]==='('){ i++; const v=suma(); if(s[i]!==')') err(); i++; let r=v; while(s[i]==='%'){ r/=100; i++; } return r; } return num(); };
  const pot=()=>{ const b=base(); if(s[i]==='^'){ i++; return Math.pow(b,uni()); } return b; };
  const uni=()=>{ if(s[i]==='-'){ i++; return -uni(); } if(s[i]==='+'){ i++; return uni(); } return pot(); };
  const prod=()=>{ let v=uni(); while(s[i]==='*'||s[i]==='/'){ const o=s[i++], w=uni(); if(o==='/'&&w===0) err(); v=o==='*'?v*w:v/w; } return v; };
  const suma=()=>{ let v=prod(); while(s[i]==='+'||s[i]==='-'){ const o=s[i++], w=prod(); v=o==='+'?v+w:v-w; } return v; };
  try{ const v=suma(); return i===s.length&&isFinite(v)?v:null; }catch(e){ return null; }
}

// ---- formato único (es-MX) para que motor, tarjetas y verificación hablen igual
const F={
  n:(v,d)=>fin(v)?v.toLocaleString('es-MX',{minimumFractionDigits:d||0,maximumFractionDigits:d==null?2:d}):'—',
  p:(p,d)=>fin(p)?(p*100).toFixed(d==null?1:d)+'%':'—',
  pp:(v,d)=>fin(v)?(v>0?'+':'')+v.toFixed(d==null?1:d)+' pp':'—',
  s:(v,d)=>fin(v)?(v>0?'+':'')+v.toFixed(d==null?1:d):'—',
  m:o=>fin(o)?(o>0?'+':'')+Math.round(o):'—',
  l:v=>fin(v)?(v>0?'+':'')+v:'—',
  u:v=>fin(v)?(v>0?'+':'')+v.toFixed(2)+' u':'—',
};
IA.calc={fin,nums,momioOk,implicita,decimalDe,americanoDe,exactoDe,justa,sinMargen,ve,media,mediana,cuantil,desv,icMedia,wilson,sobreLinea,tendencia,racha,
  difProporciones,difMedias,correlacion,histograma,muestra,expresion,t975,F};
})(typeof globalThis!=='undefined'?globalThis:this);
