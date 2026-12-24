"""Reconstruye quintetos (tramos sin cambios) a partir de la jugada por jugada. Una fila por jugador y tramo. python quintetos.py AÑO"""
import sys, numpy as np, pandas as pd
Y=sys.argv[1]
cols=['game_id','game_play_number','season_type','period_number','start_game_seconds_remaining','start_quarter_seconds_remaining','team_id','type_text','athlete_id_1','athlete_id_2','athlete_id_3','assist_player_id','shooter_player_id','rebound_player_id','turnover_player_id','steal_player_id','block_player_id','sub_in_player_id','sub_out_player_id','is_field_goal','is_made_shot','is_free_throw','is_rebound','is_turnover','is_substitution','is_technical','is_offensive_rebound','points_attempted','score_value','scoring_play','possession_number','offense_team_id','shot_distance']
p=pd.read_parquet(f'sdv/pbp_{Y}.parquet',columns=cols); p=p[p.season_type==2]
b=pd.read_parquet(f'sdv/box_{Y}.parquet',columns=['game_id','athlete_id','team_id','starter','minutes','did_not_play','season_type']); b=b[(b.season_type==2)&(~b.did_not_play)&(b.minutes.fillna(0)>0)]
equipo={}; tit={}
for g,a,t,s in zip(b.game_id,b.athlete_id,b.team_id,b.starter):
    equipo.setdefault(g,{})[a]=t
    if s: tit.setdefault((g,t),set()).add(a)
for c in cols:
    if c.endswith('_id') or c.startswith('athlete_id'): p[c]=pd.to_numeric(p[c],errors='coerce').fillna(0).astype('int64')
    elif c.startswith('is_') or c=='scoring_play': p[c]=p[c].fillna(False).astype(bool)
p=p.sort_values(['game_id','game_play_number'],kind='stable')
out=[]; malos=0; tot=0; ST=('fga','fga3','fgm','fta','tov','ast','oreb','dreb','pts','stl','blk')
for gid,G in p.groupby('game_id',sort=False):
    eq=equipo.get(gid)
    if not eq: continue
    teams=sorted(set(eq.values())); 
    if len(teams)!=2: continue
    tr=0; prev={t:set() for t in teams}
    for per,P in G.groupby('period_number',sort=True):
        R=list(P.itertuples(index=False)); L=720 if per<=4 else 300
        # quién empezó el periodo: aparece (o sale) antes de entrar de cambio
        ini={t:[] for t in teams}; entro=set()
        for r in R:
            if r.is_substitution:
                o,i=r.sub_out_player_id,r.sub_in_player_id
                if o in eq and o not in entro and o not in ini[eq[o]]: ini[eq[o]].append(o)
                if i in eq: entro.add(i)
            elif not r.is_technical:
                for a in (r.athlete_id_1,r.athlete_id_2,r.athlete_id_3):
                    if a in eq and a not in entro and a not in ini[eq[a]]: ini[eq[a]].append(a)
        on={}
        for t in teams:
            s=ini[t][:5] if len(ini[t])>5 else list(ini[t])
            if per==1 and len(tit.get((gid,t),()))==5: s=list(tit[(gid,t)])
            if len(s)<5: s+= [a for a in prev[t] if a not in s and a not in entro][:5-len(s)]
            on[t]=set(s); tot+=1; malos+=len(on[t])!=5
        t0=L; ac={}; tm={t:[0,0,0,0,0] for t in teams}; pos={t:set() for t in teams}
        def guarda(fin):
            sec=max(0,t0-fin)
            for t in teams:
                if len(on[t])!=5: continue
                for a in on[t]:
                    z=ac.get(a)
                    if sec or z: out.append((gid,t,per,tr,a,sec,len(pos[t]),*tm[t],*(z or (0,)*11)))
        for r in R:
            q=r.start_quarter_seconds_remaining
            if r.is_substitution:
                o,i=r.sub_out_player_id,r.sub_in_player_id; t=eq.get(i) or eq.get(o)
                if t is None: continue
                q=int(q) if q==q else t0
                if q<t0 or ac: guarda(min(q,t0)); tr+=1; t0=min(q,t0); ac={}; tm={x:[0,0,0,0,0] for x in teams}; pos={x:set() for x in teams}
                on[t].discard(o); on[t].add(i); continue
            of=r.offense_team_id
            if of in pos and r.possession_number==r.possession_number: pos[of].add(r.possession_number)
            def su(a,k,v=1):
                if a in eq:
                    z=ac.get(a)
                    if z is None: z=ac[a]=[0]*11
                    z[k]+=v
            if r.is_field_goal:
                a=r.shooter_player_id or r.athlete_id_1; t=eq.get(a)
                if t is not None:
                    su(a,0); tm[t][0]+=1; tres=r.points_attempted==3
                    if tres: su(a,1)
                    if r.is_made_shot:
                        su(a,2); su(a,8,3 if tres else 2); tm[t][1]+=1
                        if r.assist_player_id: su(r.assist_player_id,5); tm[t][4]+=1
                if r.block_player_id: su(r.block_player_id,10)
            elif r.is_free_throw:
                a=r.shooter_player_id or r.athlete_id_1; t=eq.get(a)
                if t is not None:
                    su(a,3); tm[t][2]+=1
                    if r.scoring_play: su(a,8)
            elif r.is_turnover:
                a=r.turnover_player_id or r.athlete_id_1; t=eq.get(a)
                if t is not None: su(a,4); tm[t][3]+=1
                if r.steal_player_id: su(r.steal_player_id,9)
            elif r.is_rebound:
                a=r.rebound_player_id or r.athlete_id_1
                if a in eq: su(a,6 if r.is_offensive_rebound else 7)
        guarda(0); tr+=1
        for t in teams: prev[t]=set(on[t])
D=pd.DataFrame(out,columns=['game_id','team_id','per','tramo','pid','sec','pos','t_fga','t_fgm','t_fta','t_tov','t_ast',*ST])
D.to_parquet(f'sdv/out/q_{Y}.parquet',index=False)
g=D.groupby(['game_id','pid']).agg(m=('sec','sum'),**{k:(k,'sum') for k in ST}).reset_index()
bb=pd.read_parquet(f'sdv/box_{Y}.parquet'); bb=bb[(bb.season_type==2)&(~bb.did_not_play)]; j=g.merge(bb,left_on=['game_id','pid'],right_on=['game_id','athlete_id'])
j['m']/=60
print(Y,'filas',len(D),'partidos',D.game_id.nunique(),'quintetos incompletos %.2f%%'%(100*malos/max(tot,1)),'error min medio %.2f'%(j.m-j.minutes).abs().mean(),{a:round(float((j[a]-j[c]).abs().mean()),3) for a,c in(('ast','assists'),('fga','field_goals_attempted'),('pts','points'),('tov','turnovers'))},flush=True)
