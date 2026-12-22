"""Positive control: deliberately heterogeneous predictor regimes, not real data."""
import json
import random
from pathlib import Path
import mixed

def generate(seed,n=32768):
    r=random.Random(seed)
    p=0; first=bytearray()
    for _ in range(n): 
        p=(p+r.choice([-1,0,1]))%256; first.append(p)
    p=[0]*4; second=bytearray()
    for i in range(n):
        j=i%4; p[j]=(p[j]+r.choice([-1,0,1]))%256; second.append(p[j])
    p=d=0; third=bytearray()
    for _ in range(n):
        d=(d+r.choice([-1,0,1]))%256; p=(p+d)%256; third.append(p)
    return bytes(first+second+third)

def run():
    rows=[]
    for seed in (1,2,3):
        x=generate(seed)
        u,_=mixed.direct(x,uniform=True); g,_=mixed.direct(x,greedy=True); e,es=mixed.direct(x)
        results={}
        for k in (0,2):
            a,s=mixed.search(x,k,16)
            assert a==e and mixed.decompress(a)==x
            results[str(k)]={'bytes':len(a),'mode':mixed.mode(a),**s}
        rows.append({'seed':seed,'original':len(x),'uniform':len(u),'greedy':len(g),'exact':len(e),'exact_seconds':es['seconds'],'runs':results})
    Path('mixed_control_results.json').write_text(json.dumps(rows,indent=2)+'\n')
if __name__=='__main__':run()
