"""Archivos congelados de producción para li-v1: boxscores 2025-26 y 2026-27 (al 22-dic-2026) de SportsDataverse (CC-BY-4.0) y coeficientes + constantes de liga.
Uso (sólo para reproducir; no se vuelve a correr sobre la versión congelada): python lab/nba_alineaciones_semilla.py <carpeta sdv> <carpeta de salida>
El bloque `prueba` de alineacion_v1.json (lo que muestra la app) se copia de lab/resultados/nba_alineaciones.json."""
import gzip, json, os, sys
AQUI=os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0,AQUI); D,SAL=sys.argv[1],sys.argv[2]
import nba_alineaciones_datos as N, pandas as pd
P=N.carga(D,2026); B=N.carga(D,2027); H=pd.concat([P,B]); print(len(P),len(B))
H['ts']=(H.t.astype('int64')//(10**6 if H.t.dt.unit=='us' else 10**9)).astype(int); H['loc']=(H.home_away=='home').astype(int)
C=['game_id','ts','season','team_id','opponent_team_id','loc','athlete_id','athlete_display_name','g3','min','starter','dnp_cd','pts','reb','ast','fg3','stl','blk','tov','fga','fg3a','fta','oreb']
Z=H[C].copy()
for c in C:
    if c not in('athlete_display_name','g3'): Z[c]=Z[c].astype(int)
txt=Z.to_csv(index=False,header=['eid','ts','temp','team','opp','loc','pid','nombre','g3','min','tit','cd','pts','reb','ast','fg3','stl','blk','tov','fga','fg3a','fta','oreb'],lineterminator='\n')
os.makedirs(SAL,exist_ok=True)
with open(os.path.join(SAL,'nba_box_semilla.csv.gz'),'wb') as f:
    with gzip.GzipFile(fileobj=f,mode='wb',mtime=0,compresslevel=9) as g: g.write(txt.encode())
e0=P[P['min']>0].groupby(["game_id","team_id"])[["pts","reb","ast","fg3","stl","blk","tov","fga","fg3a","fta","oreb","usg","pra"]].sum(); e0["pos"]=e0.fga+.44*e0.fta+e0.tov-e0.oreb
co=json.load(open(os.path.join(D,'out','coef.json'))); co['liga']={s:float(e0[s].mean()) for s in N.ST+['pos']}
co['nota']='Congelado el 23-dic-2026 (experimento 29). No se recalcula: una versión nueva lleva otro nombre.'
r=lambda v,k=2: round(v,k)
co['prueba']={s:dict(n=o['n'],mejora=r(o['modelos']['LI']['mejora_pct']),ic=[r(x) for x in o['modelos']['LI']['ic_pct']],conf=r(o['modelos']['LI-C']['mejora_pct']),mae_actual=r(o['modelos']['ACTUAL']['mae']),mae=r(o['modelos']['LI']['mae']),
   **({'lineas':o['dk_apertura']['n'],'ll_casa':r(o['dk_apertura']['mercado']['ll'],4),'ll_li':r(o['dk_apertura']['modelos']['LI']['ll'],4),'suma_info':bool(o['dk_apertura']['modelos']['LI']['mezcla']['acepta'])} if 'modelos' in o['dk_apertura'] else {}))
   for s,o in json.load(open(os.path.join(AQUI,'resultados','nba_alineaciones.json')))['stats'].items()}
K=json.load(open(os.path.join(AQUI,'resultados','nba_alineaciones_conocido.json')))['jugo_6_o_mas']['stats']          # sólo bajas publicadas ≥ 60 min antes (anexo 1 de los criterios)
for s,v in K.items():
    m,lo,hi=v['conocido']; co['prueba'][s].update(mejora=m,ic=[lo,hi],mejora_real=v['real'][0]); co['acepta'][s]={q:bool(b and m>=.5 and lo>0) for q,b in co['acepta'][s].items()}
R=lambda o: {k:R(v) for k,v in o.items()} if isinstance(o,dict) else [R(v) for v in o] if isinstance(o,list) else (float(f'{o:.7g}') if isinstance(o,float) else o)
json.dump(R(co),open(os.path.join(SAL,'alineacion_v1.json'),'w'),indent=None,separators=(',',':')); print(os.path.getsize(os.path.join(SAL,'nba_box_semilla.csv.gz')),os.path.getsize(os.path.join(SAL,'alineacion_v1.json'))); print(list(co),co['pos']['ast'],co['acepta']['blk'])
