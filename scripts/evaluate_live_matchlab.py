import argparse, csv, collections as C, math, itertools
from pathlib import Path
import json, random
root=Path(__file__).resolve().parents[1]
parser=argparse.ArgumentParser(description="Chronological live model tests; no post-match features at forecast time.")
parser.add_argument("--out",type=Path,help="Write exploratory audit and forward-only halftime calibration.")
args=parser.parse_args()
audit={}
calibration=None
def rows(p): 
 with (root/p).open(encoding="utf-8-sig") as f:return list(csv.DictReader(f))
reg={r['id']:r['folder'] for r in json.loads((root/'config/data_sources.json').read_text())['competitions']}
prior={r['match_id']:r for r in rows('data/predictions/ensemble_v3_1_2627.csv') if r['model']=='ensemble_v3_1'}
res={r['match_id']:r for r in rows('data/processed/results_2627.csv')}
ev=C.defaultdict(list)
for c,fold in reg.items():
 p=f'data/raw/open_matchday/current/{fold}/goals_2627.csv'
 if not (root/p).exists(): continue
 for r in rows(p):ev[c,r['date'],r['home'],r['away']].append(r)
observations=C.defaultdict(list)
for r in rows('data/processed/fixtures_2627.csv'):
 q=res.get(r['match_id'],{}); p=prior.get(r['match_id'])
 try:
  y=tuple(int(q[s+'_goals']) for s in ('home','away')); lam=tuple(float(p['expected_'+s+'_goals']) for s in ('home','away'))
 except (ValueError,TypeError,KeyError):continue
 day=r['kickoff_date_local']; comp=r['competition_id']
 if all(q.get('half_time_'+s+'_goals','').isdigit() for s in ('home','away')):
  score=tuple(int(q['half_time_'+s+'_goals']) for s in ('home','away'))
  if all(score[i]<=y[i] for i in (0,1)):observations[45].append((day,comp,score,y,lam))
 # Only competitions with known event-side score fields, and require full sequential agreement.
 if comp not in {'GER-BUNDESLIGA','GER-2-BUNDESLIGA'}:continue
 seq=[]
 for x in ev[comp,day,r['home_team'],r['away_team']]:
  try: seq.append((int(x['minute']),int(x['score_home']),int(x['score_away'])))
  except (ValueError,KeyError):seq=[];break
 seq.sort(key=lambda v:(v[0],v[1]+v[2]))
 if len(seq)!=sum(y) or (seq and seq[-1][1:]!=y):continue
 h=a=0
 for _,x,z in seq:
  if (x-h,z-a) not in {(1,0),(0,1)}:break
  h,a=x,z
 else:
  for minute in (30,60,75):
   # Source may encode 45+ minutes as a numeric minute, never use these data at half-time.
   score=next(((x,z) for m,x,z in reversed(seq) if m<=minute),(0,0))
   observations[minute].append((day,comp,score,y,lam))
def state(score,i):
 d=score[i]-score[1-i];return max(-2,min(2,d))
def statistics(h,a,l,y):
 def pmf(mu):
  v=[math.exp(-mu)]
  for i in range(1,25):v.append(v[-1]*mu/i)
  return v
 G=[0,0,0,0,0,0]; hgo,ago=pmf(l[0]),pmf(l[1])
 for i,x in enumerate(hgo):
  for j,z in enumerate(ago):
   u,v=h+i,a+j; w=x*z
   G[0 if u>v else 1 if u==v else 2]+=w
   G[3]+=w*(u+v>=4);G[4]+=w*(u+v>=5);G[5]+=w*(u>0 and v>0)
 cl=0 if y[0]>y[1] else 1 if y[0]==y[1] else 2
 targets=[float(i==cl) for i in range(3)]+[float(sum(y)>=4),float(sum(y)>=5),float(y[0]>0 and y[1]>0)]
 return [-math.log(max(G[cl],1e-10)),sum((G[i]-targets[i])**2 for i in range(3)),*((G[i]-targets[i])**2 for i in (3,4,5))]
for minute,obs in sorted(observations.items()):
 obs.sort()
 dates=sorted({o[0] for o in obs})
 cut1=dates[int(len(dates)*.5)];cut2=dates[int(len(dates)*.75)]
 out=C.defaultdict(list);agg=C.defaultdict(lambda:[0.,0.]);hold_days=[]
 scale=(90-minute)/90
 def fact(k,prior=1.,strength=55):
  a,b=agg[k];return min(1.55,max(.55,(a+prior*strength)/(b+strength)))
 for day,group in itertools.groupby(obs,key=lambda x:x[0]):
  group=list(group)
  phase='train' if day<cut1 else 'pick' if day<cut2 else 'hold'
  for _,comp,score,y,lam in group:
   rates=tuple(x*scale for x in lam)
   t=[fact(('global',i),strength=80) for i in (0,1)]
   lf=[fact((comp,i),t[i],55) for i in (0,1)]
   st=[fact(('state',i,state(score,i)),t[i],65) for i in (0,1)]
   lteams=[max(.65,min(1.5,lf[i]*st[i]/t[i])) for i in (0,1)]
   paper=[t[i]*(1+.1*max(0,-state(score,i))) for i in (0,1)]
   if phase=='hold':hold_days.append(day)
   for label,f in [('base',[1,1]),('time',t),('league',lf),('state',st),('mix',lteams),('paper',paper)]:
    out[phase,label].append(statistics(*score,tuple(rates[i]*f[i] for i in (0,1)),y))
  for _,comp,score,y,lam in group:
   for i in (0,1):
    for k in [('global',i),(comp,i),('state',i,state(score,i))]:
     agg[k][0]+=y[i]-score[i];agg[k][1]+=lam[i]*scale
 metrics={f"{phase}:{label}":{"n":len(a),**dict(zip(("log_loss_1x2","brier_1x2",
  "brier_over_3_5","brier_over_4_5","brier_btts"),[sum(b)/len(a) for b in zip(*a)]))}
  for (phase,label),a in out.items() if phase!='train'}
 audit[str(minute)]={"matches":len(obs),"selection_starts":cut1,"holdout_starts":cut2,"metrics":metrics}
 if minute==45:
  grouped=C.defaultdict(list)
  for day,a,b in zip(hold_days,out["hold","base"],out["hold","time"]):
   grouped[day].append(b[0]-a[0])
  blocks=list(grouped.values())
  rg=random.Random(73)
  boot=[]
  for _ in range(3000):
   sample=rg.choices(blocks,k=len(blocks))
   boot.append(sum(map(sum,sample))/sum(map(len,sample)))
  boot.sort()
  audit[str(minute)]["time_minus_base_logloss_date_bootstrap_95"]=[boot[75],boot[2924]]
  if all(metrics[f"{phase}:time"][k]<metrics[f"{phase}:base"][k]
         for phase in ("pick","hold") for k in ("log_loss_1x2","brier_1x2")):
   calibration={"version":1,"phase":"halftime","last_training_date":obs[-1][0],
     "competition_ids":sorted({o[1] for o in obs}),"factors":[round(fact(("global",i),strength=80),6) for i in (0,1)],
     "match_count":len(obs),"holdout_count":len(hold_days)}
result={"calibration":calibration,"audit":audit}
if args.out:args.out.write_text(json.dumps(result,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
print(json.dumps(result,ensure_ascii=False,indent=2))
