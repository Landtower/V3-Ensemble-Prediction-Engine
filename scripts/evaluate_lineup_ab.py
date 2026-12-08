"""Run from the repository root: PYTHONPATH=src python scripts/evaluate_lineup_ab.py.

Compare the V3 score simulation to the same simulation adjusted for the verified
starting XI. Requires 180 prior weighted xG minutes per profiled starter and at
least three profiled starters per side. Exploratory only; never writes forecasts.
"""
import csv, collections as C, re, unicodedata, math
from pathlib import Path
from datetime import datetime,date
from v3_engine.player_effect import MIN_PRIOR_MINUTES, REFERENCE_ATTACK, SHRINKAGE, player_rates
from v3_engine.ingest_pitchapi import read_jsonl, recover_cached_player_stats
from v3_engine.monte_carlo import simulate_match
def load(p):return list(csv.DictReader(open(p)))
def iso(x):return datetime.fromisoformat(x)

def norm(x):
 x=x.lower().replace('ı','i')
 return re.sub('[^a-z0-9]','',unicodedata.normalize('NFKD',x).encode('ascii','ignore').decode())
aliases={
 'jefunitedchiba':'jefunitedichiharachiba','racingsantander':'rracingclub','deportivoacoruna':'rcdeportivo',
 'manisa':'manisafk','ankarakeciorengucu':'keciorengucu','bodrumfk':'bodrumspor'
}
def name(x):
 k=norm(x); return aliases.get(k,k)
def key(l,d,h,a):return (l,d,name(h),name(a))
fixtures=C.defaultdict(list)
for r in load('data/processed/fixtures_2627.csv'):
 fixtures[key(r['competition_id'],r['kickoff_date_local'],r['home_team'],r['away_team'])].append(r)
lc=C.defaultdict(lambda:C.defaultdict(set))
for r in load('data/processed/pitchapi_lineups.csv'):
 if r['retrieved_at_utc'] and r['kickoff_utc'] and r['confirmed']=='true' and r['is_starting']=='true' and r['player_id'] and iso(r['retrieved_at_utc'])<iso(r['kickoff_utc']):
  k=(r['match_id'],key(r['competition_id'],r['match_date_utc'],r['home_team'],r['away_team']),r['retrieved_at_utc'],r['kickoff_utc'])
  lc[k][r['side']].add(r['player_id'])
stats=load('data/processed/pitchapi_player_match_stats.csv')
recover_cached_player_stats(stats, read_jsonl(
    Path("data/raw/pitchapi/current/player_stats.jsonl")))
print("Minimum weighted minutes per profiled starter:", MIN_PRIOR_MINUTES)
print('Player stat rows with values', {k:sum(s.get(k) not in ('',None) for s in stats) for k in ('minutes','xg','xa')})
p={r['match_id']:r for r in load('data/predictions/ensemble_v3_1_2627.csv')}
scores=[]
seen=set()
for (lid,k,t,kick),side in sorted(lc.items(),key=lambda v:v[0][2],reverse=True):
 if len(side['home'])!=11 or len(side['away'])!=11 or lid in seen:continue
 seen.add(lid)
 fs=fixtures[k]
 if len(fs)!=1:
  print('no unique match',k,len(fs));continue
 f=fs[0];r=p.get(f['match_id'],{})
 if not r.get('actual_outcome'):
  print('unsettled',k);continue
 # Stat data must have been stored by the lineup capture time, and participated in an earlier match.
 past=[s for s in stats if s['competition_id']==k[0] and s['retrieved_at_utc'] and iso(s['retrieved_at_utc'])<=iso(t) and s.get('xg') not in ('',None)]
 rates=player_rates(past,k[0],date.fromisoformat(k[1]))
 cover=[len(side[s]&rates.keys()) for s in ('home','away')]
 print(k,'score',r['actual_home_goals']+'-'+r['actual_away_goals'],'known starters',cover,end=' ')
 if min(cover)<3:
  print('SKIP');continue
 a,b=[float(r['expected_'+s+'_goals']) for s in ('home','away')]
 # Preserve V3 team baseline; add only the existing restrained lineup multiplier.
 ah,aa=[sum(rates.get(player,REFERENCE_ATTACK/11) for player in side[s]) for s in ('home','away')]
 adj=(a*math.exp(SHRINKAGE*(ah-REFERENCE_ATTACK)),b*math.exp(SHRINKAGE*(aa-REFERENCE_ATTACK)))
 sim=[simulate_match(*v,match_id=f['match_id'],model_id='ensemble_v3_1',include_top_scores=True) for v in ((a,b),adj)]
 target=r['actual_home_goals']+'-'+r['actual_away_goals']
 top1=[s['score_1']==target for s in sim]
 top3=[target in [s['score_'+str(i)] for i in (1,2,3)] for s in sim]
 print([x['score_1'] for x in sim],top1,top3,tuple(round(q,3) for q in adj))
 scores.append((top1,top3))
print('eligible', len(scores), 'totals A/B', [[sum(x[i][j] for x in scores) for j in (0,1)] for i in (0,1)])
