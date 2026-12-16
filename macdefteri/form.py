import collections,itertools,numpy as np
def enrich(D):
 hist=collections.defaultdict(list)
 for day,g in itertools.groupby(D,lambda x:x[0]):
  group=list(g)
  for x in group:
   forms=[]
   for t in x[3:5]:
    h=hist[x[2],t][-10:]
    forms.append(h)
   x.append(forms)
   v=[]
   for h in forms:
    v.append(sum(np.clip(a-b,-3,3) for a,b in h)/(len(h)+6))
   d=v[0]-v[1]
   p=np.array(x[7])*np.exp([.25*d,0,-.25*d])
   x.append((p/p.sum()).round(7).tolist())
  for x in group:
   if x[5]:
    for i in range(2):hist[x[2],x[3+i]].append(x[5][::1-2*i])
if __name__=='__main__':
 import json
 D=json.load(open('data'))
 enrich(D)
 for start,end in [('2026-11','2026-12'),('2026-12','2027'),('2026-11','2027')]:
  r=[x for x in D if start<=x[0]<end and x[5]]
  y=np.array([0 if a>b else 1 if a==b else 2 for a,b in (x[5] for x in r)])
  for k in (7,8,20):
   p=np.array([x[k] for x in r])
   print(start,k,len(y),sum(p.argmax(1)==y),-np.log(p[np.arange(len(y)),y]).mean())
