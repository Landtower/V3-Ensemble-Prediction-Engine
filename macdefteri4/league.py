from itertools import groupby
from collections import defaultdict
import numpy as np
def league_model(rows):
    history=defaultdict(lambda:np.zeros((2,3)))
    for day,block in groupby(rows,key=lambda x:x[0]):
        games=list(block)
        for x in games:
            actual,expected=history[x[2]]
            raw=np.array(x[20])
            p=raw*(actual+np.array([44,26,30]))/(expected+np.array([44,26,30]))
            p=p/p.sum()
            eligible=bool(p.max()>=.6 and actual.sum()>=40 and min(map(len,x[19]))>=5)
            x.extend([p.tolist(),eligible,int(actual.sum())])
        for x in games:
            if x[5]:
                a,b=x[5]
                h=history[x[2]]
                h[0,0 if a>b else 1 if a==b else 2]+=1
                h[1]+=x[20]
