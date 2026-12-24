/* NRNM Intelligence · entender de qué se habla: ligas, equipos, jugadores, estadísticas, mercados, fechas y números. Sin DOM ni red. */
(function(root){
'use strict';
const IA=root.NRNMIA=root.NRNMIA||{};
const norm=s=>String(s==null?'':s).toLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g,'').replace(/~/g,' ').replace(/(\d)[.,](?=\d{1,2}(?!\d))/g,'$1~').replace(/[’'`´.]/g,'').replace(/[^a-z0-9+\-%/~]+/g,' ').replace(/~/g,'.').replace(/\s+/g,' ').trim();
function lev(a,b,max){ if(Math.abs(a.length-b.length)>(max||9)) return 99; let p=Array.from({length:b.length+1},(_,i)=>i);
  for(let i=1;i<=a.length;i++){ const q=[i]; for(let j=1;j<=b.length;j++) q[j]=Math.min(p[j]+1,q[j-1]+1,p[j-1]+(a[i-1]===b[j-1]?0:1)); p=q; } return p[b.length]; }

const LIGAS=[ // [clave, deporte, nombre, patrón]
  ['nba','nba','NBA',/\bnba\b|baloncesto|basquet/],['nfl','nfl','NFL',/\bnfl\b|futbol americano|americano/],['nhl','nhl','NHL',/\bnhl\b|hockey/],['mlb','mlb','MLB',/\bmlb\b|beisbol|baseball/],
  ['eng.1','futbol','Premier League',/premier|liga inglesa/],['esp.1','futbol','LaLiga',/la ?liga\b(?! (mx|de|mexicana|francesa|espanola|inglesa|europa))|liga espanola/],['ita.1','futbol','Serie A',/serie a\b|calcio/],['ger.1','futbol','Bundesliga',/bundesliga/],
  ['fra.1','futbol','Ligue 1',/ligue ?1|liga francesa/],['mex.1','futbol','Liga MX',/liga mx|ligamx|liga mexicana/],['uefa.champions','futbol','Champions League',/champions|liga de campeones/],['uefa.europa.conf','futbol','Conference League',/conference/],['uefa.europa','futbol','Europa League',/europa league|liga europa/],
  ['concacaf.nations.league','futbol','Liga de Naciones CONCACAF',/concacaf/],['uefa.nations','futbol','Liga de Naciones UEFA',/liga de (las )?naciones|nations league|uefa nations/],['fifa.friendly','futbol','Amistosos internacionales',/amistosos?\b|friendl(y|ies)/],
  ['usa.1','futbol','MLS',/\bmls\b/],['esp.copa_del_rey','futbol','Copa del Rey',/copa del rey/],['eng.fa','futbol','FA Cup',/\bfa cup\b/],['eng.league_cup','futbol','Carabao Cup',/carabao|efl cup/],['ita.coppa_italia','futbol','Coppa Italia',/coppa italia|copa italia/],['ger.dfb_pokal','futbol','DFB-Pokal',/pokal/],['fra.coupe_de_france','futbol','Copa de Francia',/copa de francia|coupe de france/],
  ['uefa.','futbol','competiciones de la UEFA',/\buefa\b/],
  ['atp','tenis','ATP',/\batp\b/],['wta','tenis','WTA',/\bwta\b/]];
const DEPORTES=[['nba',/\bnba\b|baloncesto|basquet/],['nfl',/\bnfl\b|americano/],['nhl',/\bnhl\b|hockey/],['mlb',/\bmlb\b|beisbol|baseball/],['tenis',/tenis|\batp\b|\bwta\b/],['futbol',/\bfutbol\b(?! americano)|soccer/]];
const NOMBRE_DEP={nba:'NBA',nfl:'NFL',nhl:'NHL',mlb:'MLB',futbol:'fútbol',tenis:'tenis'};
const SIN_LEAGUE=/^(fc|cf|sc|afc|ac|as|cd|rc|sv|vfl|vfb|tsg|los|las|new|san|the|united|city|real|de|del|la|el|club|state|st)$/;

// apodos y formas en español que no coinciden con el nombre publicado
const ALIAS={'inter de milan':'internazionale','el inter':'internazionale','del inter':'internazionale','inter':'internazionale','gunners':'arsenal','pats':'new england patriots','aguilas del america':'america','las aguilas':'club america','las chivas':'guadalajara','chivas':'guadalajara','los pumas':'pumas unam','niners':'san francisco 49ers','cuarentainueves':'san francisco 49ers','vaqueros':'dallas cowboys','halcones marinos':'seattle seahawks','jefes':'kansas city chiefs','empacadores':'green bay packers',
  'patriotas':'new england patriots','acereros':'pittsburgh steelers','aguilas de filadelfia':'philadelphia eagles','delfines':'miami dolphins','texanos':'houston texans','sixers':'philadelphia 76ers','cavs':'cleveland cavaliers',
  'wolves de minnesota':'minnesota timberwolves','blazers':'portland trail blazers','man city':'manchester city','man united':'manchester united','man utd':'manchester united','spurs de londres':'tottenham hotspur','barca':'barcelona',
  'atleti':'atletico madrid','juve':'juventus','psg':'paris saint-germain','la lakers':'los angeles lakers','la clippers':'la clippers','dubs':'golden state warriors'};

const STATS=[ // [clave publicada, nombre, patrón, deporte|null]
  ['pra','Puntos + rebotes + asistencias',/\bpra\b|puntos? ?(\+|y|mas) ?rebotes? ?(\+|y|mas) ?asistencias?/],['pr','Puntos + rebotes',/puntos? ?(\+|y|mas) ?rebotes?/],['pa','Puntos + asistencias',/puntos? ?(\+|y|mas) ?asistencias?/],['ar','Asistencias + rebotes',/rebotes? ?(\+|y|mas) ?asistencias?/],
  ['fg3','Triples',/triples?|de tres|\b3pm\b/],['pts','Puntos',/\bpuntos?\b|\bpts\b|anotacion/],['reb','Rebotes',/rebotes?/],['ast','Asistencias',/asistencias?/],['stl','Robos',/\brobos?\b/],['blk','Tapones',/tapones|bloqueos?/],['tov','Pérdidas de balón',/perdidas de balon|\bturnovers?\b/],['dd','Doble-doble',/doble[- ]doble/],
  ['pass_yds','Yardas por pase',/yardas (por|de) pase|yardas aereas/],['rush_yds','Yardas por tierra',/yardas (por|de) (tierra|carrera)|yardas terrestres/],['rec_yds','Yardas por recepción',/yardas (por|de) recepcion/],['rec','Recepciones',/recepciones/],['rush_att','Acarreos',/acarreos/],['pass_cmp','Pases completos',/pases completos/],['td','Anota touchdown',/touchdown|\btds?\b/],['pass_td','Pases de touchdown',/pases de (td|touchdown|anotacion)/],['int','Intercepciones',/intercepciones/],
  ['sog','Tiros a puerta',/tiros a (puerta|gol)|remates a (puerta|gol)/],['sh','Remates',/remates|tiros/],['g','Goles',/\bgoles? de\b/],['sv','Atajadas',/atajadas|salvadas/]];
const MERCADOS=[['ml','Ganador',/\bml\b|ganador|gana(r|ra|n)?\b|moneyline|victoria/],['spread','Hándicap',/spread|handicap|hcap|\bcubr\w+/],['total','Total',/\btotal(es)?\b|\bovers?\b|\bunders?\b|\bmas de\b|\bmenos de\b|\baltas?\b|\bbajas? de\b|puntos totales|cuantos (goles|puntos)/],['btts','Ambos anotan',/ambos anotan|btts/]];
const NUM={un:1,una:1,dos:2,tres:3,cuatro:4,cinco:5,seis:6,siete:7,ocho:8,nueve:9,diez:10,quince:15,veinte:20};

// nombres de liga con un error de dedo (una letra de más, de menos, cambiada o dos invertidas)
const DEDO={premier:'eng.1',laliga:'esp.1',bundesliga:'ger.1',champions:'uefa.champions',campeones:'uefa.champions',naciones:'uefa.nations',nations:'uefa.nations',amistosos:'fifa.friendly',concacaf:'concacaf.nations.league',conference:'uefa.europa.conf',beisbol:'mlb',basquetbol:'nba',hockey:'nhl'};
const casi=(a,b)=>{ if(a===b) return true; if(a[0]!==b[0]||a.length<5) return false; if(lev(a,b,1)<=1) return true; if(a.length!==b.length) return false; let i=0; while(a[i]===b[i]) i++; return a[i]===b[i+1]&&a[i+1]===b[i]&&a.slice(i+2)===b.slice(i+2); };
const ligaDe=q=>{ let h=LIGAS.find(l=>l[0]!=='uefa.'&&l[3].test(q)); if(!h) for(const t of q.split(' ')){ const k=t.length>=5&&Object.keys(DEDO).find(d=>casi(t,d)); if(k){ h=LIGAS.find(l=>l[0]===DEDO[k]); h=h&&[...h,t]; break; } } if(!h) h=LIGAS.find(l=>l[3].test(q)); return h?{clave:h[0],deporte:h[1],nombre:h[2],dedo:h[4]||null}:null; };
const enLiga=(liga,l)=>!liga||(liga.endsWith('.')?String(l).startsWith(liga):l===liga);
const deporteDe=q=>{ const l=ligaDe(q); if(l) return l.deporte; const h=DEPORTES.find(d=>d[1].test(q)); return h?h[0]:null; };
const statDe=q=>{ const h=STATS.find(s=>s[2].test(q)); return h?{clave:h[0],nombre:h[1]}:null; };
const mercadoDe=q=>{ const h=MERCADOS.find(m=>m[2].test(q)); return h?{clave:h[0],nombre:h[1]}:null; };
const ventanaDe=q=>{ const m=/ultim[oa]s?\s+(\d{1,3}|un|una|dos|tres|cuatro|cinco|seis|siete|ocho|nueve|diez|quince|veinte)\b/.exec(q); return m?(NUM[m[1]]||+m[1]):null; };
function momiosDe(q){ return [...String(q).matchAll(/(?:^|[\s(@a])([+-]\d{3,5})(?=$|[\s),.;:?%])/g)].map(m=>+m[1]).filter(o=>Math.abs(o)>=100); }
function porcentajesDe(q){ return [...String(q).replace(',','.').matchAll(/(\d{1,3}(?:\.\d+)?)\s*(?:%|por ciento)/g)].map(m=>+m[1]).filter(x=>x>=0&&x<=100); }
function lineaDe(q){ const m=/(?:mas|menos|over|under|arriba|abajo|linea)\s*(?:de|del?|en)?\s*(\d{1,3}(?:\.\d)?)(?![\d%])/.exec(q); return m?+m[1]:null; }
function fechaDe(q,hoy){ // hoy = 'AAAA-MM-DD' en CDMX
  const iso=/\b(20\d\d)-(\d\d)-(\d\d)\b/.exec(q); if(iso) return iso[0];
  const d=(n)=>new Date(Date.parse(hoy+'T12:00:00Z')+n*864e5).toISOString().slice(0,10);
  if(/\b(antier|anteayer)\b/.test(q)) return d(-2); if(/\bayer\b/.test(q)) return d(-1); if(/\bpasado manana\b/.test(q)) return d(2); if(/\bmanana\b/.test(q)&&!/(por|en) la manana/.test(q)) return d(1); if(/\bhoy\b|esta noche/.test(q)) return d(0);
  const MES={enero:1,febrero:2,marzo:3,abril:4,mayo:5,junio:6,julio:7,agosto:8,septiembre:9,octubre:10,noviembre:11,diciembre:12}, m=new RegExp('\\b(\\d{1,2}) de ('+Object.keys(MES).join('|')+')').exec(q);
  if(m){ const y=+hoy.slice(0,4), mm=MES[m[2]], f=a=>`${a}-${String(mm).padStart(2,'0')}-${String(+m[1]).padStart(2,'0')}`; return f(y)>hoy&&(Date.parse(f(y))-Date.parse(hoy))>120*864e5?f(y-1):f(y); }
  return null;
}
const hoyCDMX=ts=>new Intl.DateTimeFormat('en-CA',{timeZone:'America/Mexico_City',year:'numeric',month:'2-digit',day:'2-digit'}).format(new Date((ts||Date.now()/1000)*1000));

// ---- resolver nombres contra una lista [{claves:[...], ...}]
function claves(n){ // formas de llamar a un equipo o jugador: completo, sin prefijos y última palabra
  const s=norm(n), w=s.split(' ').filter(Boolean), out=new Set([s]);
  const lim=w.filter(x=>!SIN_LEAGUE.test(x)); if(lim.length&&lim.length<w.length) out.add(lim.join(' '));
  if(w.length>1){ const u=w[w.length-1]; if(u.length>3&&!SIN_LEAGUE.test(u)) out.add(u); if(w.length>2) out.add(w.slice(-2).join(' ')); const pre=w.slice(0,-1).join(' '); if(pre.length>3&&!SIN_LEAGUE.test(pre)) out.add(pre); if(w[0].length>3&&!SIN_LEAGUE.test(w[0])) out.add(w[0]); }
  return [...out].filter(k=>!VACIAS.has(k));
}
const VACIAS=new Set('el la los las un una de del al a en y o que con por para es son esta este esto su sus se me lo le hoy ayer manana partido partidos juego juegos equipo equipos jugador jugadores contra cual cuales como cuanto cuantos cuantas donde quien quienes hay ha han tiene tienen puntos rebotes asistencias triples ultimos ultimas diez cinco linea momio momios cuota cuotas mercado mercados probabilidad probabilidades modelo modelos analisis analiza analizar compara comparar comparalo dame dime muestra muestrame mejor mejores pick picks apuesta apuestas valor lesion lesiones lesionado alineacion alineaciones casa casas favorito favoritos local visitante total over under spread handicap ganador gana ganar ganan veces historico historial datos dato fuente fuentes explica explicame estadistica estadisticas promedio media tendencia racha record registro rendimiento experimento experimentos simula simulacion simular calibracion error errores confianza segun sobre entre mas menos muy bien mal real reales todo todos todas nada algo otro otra otros noche semana mes temporada stats prop props nba nfl nhl mlb premier league liga champions serie futbol basquet tenis hockey dinero boletos movimiento movimientos pinnacle draftkings fanduel caesars betmgm muestra intervalo proyeccion pronostico prediccion resultado resultados marcador puedes quiero saber seria hubiera falta faltan actual actuales nuevo nueva rapido profundo como corners corner tarjetas esquina experimento experimentos laboratorio descartados deporte deportes modelos sistema sistemas mercado boletos publico apertura cierre unidades unidad acierto semana semanas nivel seguro valor precio precios justo favoritos locales visitantes empate empates viento playoffs divisional temporada temporadas pierde pierden perder escenario simula tabla posicion posiciones lugar'.split(' '));
function buscar(q,lista,o){ // devuelve coincidencias [{x, s}] de mejor a peor. s: 3 exacta, 2 parcial fuerte, 1 aproximada
  o=o||{}; let t=' '+norm(q)+' '; for(const k in ALIAS) if(t.includes(' '+k+' ')) t+=norm(ALIAS[k])+' ';
  const pal=t.trim().split(' ').filter(w=>w.length>=4&&!VACIAS.has(w)), hit=new Map(), pon=(x,s,k)=>{ const v=hit.get(x); if(!v||v.s<s) hit.set(x,{x,s,k}); };
  for(const x of lista) for(const k of x.claves){ if(k.length<3) continue; if(t.includes(' '+k+' ')) pon(x,k===x.claves[0]?3+Math.min(1,k.length/40):2+Math.min(.9,k.length/40),k); }
  if(!hit.size&&o.aprox!==false) for(const w of pal) for(const x of lista) for(const k of x.claves){ if(k.length<5||k.includes(' ')) continue; const d=lev(w,k,2), m=w.length>=9?2:1; if(d&&d<=m&&w[0]===k[0]) pon(x,1+(m-d+1)/10,k); }
  return [...hit.values()].sort((a,b)=>b.s-a.s);
}
IA.ent={enLiga,norm,lev,LIGAS,STATS,MERCADOS,NOMBRE_DEP,ALIAS,VACIAS,ligaDe,deporteDe,statDe,mercadoDe,ventanaDe,momiosDe,porcentajesDe,lineaDe,fechaDe,hoyCDMX,claves,buscar,
  nombreLiga:k=>(LIGAS.find(l=>l[0]===k)||[,,k])[2]};
})(typeof globalThis!=='undefined'?globalThis:this);
