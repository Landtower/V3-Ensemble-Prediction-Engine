import csv,json,numpy as np,collections,itertools,math
def read(f):
 a=list(csv.DictReader(open(f,encoding='utf-8-sig')))
 d={x['match_id']:x for x in a}
 assert len(a)==len(d) and all(None not in x and None not in x.values() for x in a)
 return d
P,F,H,S=map(read,['pred','fix','half','stats'])
assert P.keys()==F.keys()==H.keys()
print(collections.Counter(x['match_status'] for x in F.values()))
R=sorted(P.values(),key=lambda x:x['kickoff_date_local'])
def probs(x,p='prob_'):return [float(x[p+k]) for k in ('home_win','draw','away_win')]
def date(x):return x['kickoff_date_local']
def actual(x):return 'HDA'.index(x['actual_outcome'])
def power(p,t):
 a=np.array(p)**t
 return a/a.sum(axis=-1,keepdims=True)
train=[x for x in R if x['actual_outcome'] and date(x)<'2026-11-01']
test=[x for x in R if x['actual_outcome'] and date(x)>='2026-11-01']
def loss(rows,t):
 a=power([probs(x) for x in rows],t)
 y=np.array([actual(x) for x in rows])
 return -np.log(a[np.arange(len(y)),y]).mean(),(a.argmax(1)==y).mean()
T=min([1,.65,.8,.9,1.1,1.25,1.5,1.8,2],key=lambda t:loss(train,t)[0])
print(len(train),len(test),T,loss(test,1),loss(test,T))
ratings=collections.defaultdict(float)
def teams(x):return [(x['competition_id'],x[k+'_team']) for k in ('home','away')]
for day,g in itertools.groupby(R,date):
 group=list(g)
 for x in group:
  a,b=teams(x)
  x['delta']=ratings[a]-ratings[b]
 for x in group:
  if x['actual_outcome']:
   a,b=teams(x)
   change=.26*([1,.5,0][actual(x)]-1/(1+math.exp(-.24-x['delta'])))
   ratings[a]+=change
   ratings[b]-=change
def adjust(x,k):
 return power(np.array(probs(x))*np.exp(np.array([1,0,-1])*x['delta']*k),1)
def check(rows,k):
 a=np.array([adjust(x,k) for x in rows])
 y=np.array([actual(x) for x in rows])
 return -np.log(a[np.arange(len(y)),y]).mean(),(a.argmax(1)==y).mean()
K=min([0,.1,.2,.3,.4,.5],key=lambda k:check(train,k)[0])
print(K,check(train,K),check(test,K))
def score(a,b,p):
 def poisson(v):return np.cumprod([math.exp(-v)]+[v/i for i in range(1,17)])
 m=np.outer(poisson(a),poisson(b))
 i,j=np.indices(m.shape)
 for mask,w in zip([i>j,i==j,i<j],p):m[mask]*=w/m[mask].sum()
 assert abs(m.sum()-1)<1e-8 and m.min()>=0
 return m
def rnd(v):return round(float(v),6)
def pair(x,k):return [int(x[k+s+'_goals']) for s in ['home','away']] if all(x[k+s+'_goals'] for s in ['home','away']) else []
out=[]
history=collections.defaultdict(list)
scores=[]
for day,g in itertools.groupby(R,date):
 group=list(g)
 for x in group:
  id=x['match_id'];h=H[id];s=S.get(id,{})
  assert all(x[k]==F[id][k]==h[k] for k in ('home_team','away_team','kickoff_date_local','competition_id'))
  y=pair(x,'actual_');z=pair(h,'actual_ht_')
  if y:assert actual(x)==(0 if y[0]>y[1] else 1 if y[0]==y[1] else 2)
  if y and z and any(u>v for u,v in zip(z,y)):z=[]
  p=adjust(x,0);q=adjust(x,K)
  a,b=[float(x['expected_'+t+'_goals']) for t in ('home','away')]
  m=score(a,b,p)
  if y and day>='2026-11-01':
   top=[list(map(int,divmod(k,17))) for k in m.ravel().argsort()[::-1][:3]]
   old=[list(map(int,x['score_'+str(i)].split('-'))) for i in (1,2,3)]
   scores.append([y==old[0],y in old,y==top[0],y in top])
  extras=[]
  for key,line in [('corners',9),('yellow_cards',3),('shots',24),('shots_on_target',8),('fouls',24),('red_cards',0)]:
   vals=[s.get(t+'_'+key,'') for t in ('home','away')]
   value=sum(map(int,vals)) if all(vals) else None
   hist=history[x['competition_id'],key]
   club=[history[t,key][-12:] for t in teams(x)]
   prob=None
   if len(hist)>=30 and min(map(len,club))>=4:prob=rnd((sum(map(sum,club))+16*np.mean(hist))/(sum(map(len,club))+16))
   extras.append([prob,value])
  x['ex']=extras
  out.append([day,x['kickoff_time_local'],x['competition_id'],x['home_team'],x['away_team'],y,z,list(map(rnd,p)),list(map(rnd,q)),a,b,probs(h,'ht_mc_prob_'),[float(h['ht_mc_prob_over_'+str(i)+'_5']) for i in range(5)],float(h['ht_mc_prob_btts_yes']),extras,int(x['prior_matches']),h['ht_mc_most_likely_score'],float(h['ht_mc_most_likely_score_probability']),int(h['prior_completed_matches_with_ht'])])
 for x in group:
  for (_,v),key,line in zip(x['ex'],['corners','yellow_cards','shots','shots_on_target','fouls','red_cards'],[9,3,24,8,24,0]):
   if v is not None:
    for t in [x['competition_id'],*teams(x)]:history[t,key].append(int(v>line))
print(np.mean(scores,0))
from form import enrich
enrich(out)
from league import league_model
league_model(out)
json.dump(out,open('data','w'),ensure_ascii=False,separators=(',',':'),allow_nan=False)
snapshot=max(x['retrieved_at_utc'][:10] for x in F.values())
open('MacDefteri4.html','w',encoding='utf8').write(open('page',encoding='utf8').read().replace('__DAY__',snapshot).replace('__DATA__',open('data',encoding='utf8').read().replace('<',r'\u003c')))
