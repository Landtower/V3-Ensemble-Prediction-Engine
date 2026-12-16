import json,numpy as np
D=json.load(open('data'))
for lo,hi in [('2026-11','2027'),('2026-11','2026-12'),('2026-12','2027')]:
 for k,sel in [(20,False),(21,False),(21,True)]:
  r=[x for x in D if lo<=x[0]<hi and x[5] and (not sel or x[22])]
  y=[0 if a>b else 1 if a==b else 2 for a,b in (x[5] for x in r)]
  p=np.array([x[k] for x in r])
  print(lo,k,sel,len(r),sum(p.argmax(1)==y),np.mean(p.max(1)), -np.log(p[np.arange(len(y)),y]).mean())
print('upcoming',sum(x[22] and not x[5] for x in D))
