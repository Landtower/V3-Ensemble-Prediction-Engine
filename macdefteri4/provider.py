"""Fetch a single API-Football fixture. Key stays in the local environment."""
import os,sys,json,urllib.request,datetime,pathlib
def fetch(route,n):
 req=urllib.request.Request('https://v3.football.api-sports.io/'+route+str(n),headers={'x-apisports-key':os.environ['API_FOOTBALL_KEY']})
 with urllib.request.urlopen(req,timeout=20) as f:r=json.load(f)
 if r.get('errors'):raise ValueError(str(r['errors']))
 return r['response']
def export(n,get=fetch):
 f=get('fixtures?timezone=Europe%2FIstanbul&id=',n)[0]
 fx=f['fixture']
 assert fx['id']==n
 teams=[f['teams'][k] for k in ('home','away')]
 def optional(route):
  try:return get(route,n)
  except (OSError,ValueError,KeyError) as err:
   print(route,type(err).__name__,file=sys.stderr)
   return []
 lines=f.get('lineups') or optional('fixtures/lineups?fixture=')
 v=dict(day=fx['date'][:10],teams=[t['name'] for t in teams],time=datetime.datetime.now(datetime.timezone.utc).isoformat(),status=fx['status']['short'],minute=fx['status']['elapsed'],goals=[f['goals'][k] for k in ('home','away')],lineups=[],missing=[],odds=[],book='')
 # Match statistics
 v['stats']=[]
 for team in teams:
  stats={s['type']:s['value'] for block in (f.get('statistics') or []) if block['team']['id']==team['id'] for s in block['statistics']}
  v['stats'].append([stats.get(k) for k in ('Total Shots','Shots on Goal','Red Cards','expected_goals')])
 v['id']=n
 for t in teams:
  v['lineups'].append([a['player']['name'] for l in lines if l['team']['id']==t['id'] for a in l['startXI']])
 for r in optional('injuries?fixture='):
  a=r['player']
  v['missing'].append(' · '.join(str(i or '?') for i in [r['team']['name'],a['name'],a.get('type'),a.get('reason')]))
 if v['status']=='NS':
  for r in optional('odds?fixture='):
   if r['fixture']['id']!=n:continue
   for b in r['bookmakers']:
    for bet in b['bets']:
     if bet['id']!=1:continue
     prices={a['value']:a['odd'] for a in bet['values']}
     if all(k in prices for k in ['Home','Draw','Away']):
      v.update(odds=[prices[k] for k in ['Home','Draw','Away']],book=b['name']+' · '+r['update'])
      return v
 return v
if __name__=='__main__':
 if not os.getenv('API_FOOTBALL_KEY'):sys.exit('API_FOOTBALL_KEY ortam değişkeni gerekli.')
 if len(sys.argv)!=2:sys.exit('python provider.py FIKSTUR_ID')
 n=int(sys.argv[1])
 pathlib.Path(f'mac-{n}.json').write_text(json.dumps(export(n),ensure_ascii=False),encoding='utf8')
