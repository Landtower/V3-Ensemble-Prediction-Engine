from provider import export
def fake(path,n):
 if path.startswith('fixtures?timezone'):
  return [dict(fixture=dict(id=n,date='2026-12-17T13:00:00Z',status=dict(short='NS',elapsed=None)),teams=dict(home=dict(id=1,name='A'),away=dict(id=2,name='B')),goals=dict(home=None,away=None))]
 if path.startswith('fixtures/lineups'):return [dict(team=dict(id=1),startXI=[dict(player=dict(name='Example'))])]
 if path.startswith('injuries'):return []
 return [dict(fixture=dict(id=n),update='2026-12-16',bookmakers=[dict(name='Test',bets=[dict(id=1,values=[dict(value=k,odd=v) for k,v in zip(['Home','Draw','Away'],['2','3','4'])])])])]
v=export(1,fake)
assert v['odds']==['2','3','4'] and v['lineups']==[['Example'],[]]
