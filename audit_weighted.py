"""Independent finite-tree audit of atomic weighted NLUS node admission."""
import random
import itertools
import json
from pathlib import Path
from weighted_phase import phase as weighted
from nlus_phase import phase as unit

def generate(rng,depth,root=()):
    if not depth or rng.random()<.24:return {root:(0,0)}
    a=rng.choice([1,2]);c=rng.randint(1,9)
    t={root:(a,c)}
    for d in range(a):t.update(generate(rng,depth-1,root+(d,)))
    return t

def path(t,node):
    q=[];w=1
    for i in range(len(node)):
        a,c=t[node[:i]];w*=a;q.append((w,c))
    return q

def optimum(q,k):
    if not q:return 0
    return min(max(sum(c for _,c in q[a:b])*q[b-1][0] for a,b in zip(ends,ends[1:]))
        for split_count in range(min(k,len(q)-1)+1)
        for splits in itertools.combinations(range(1,len(q)),split_count)
        for ends in [(0,)+splits+(len(q),)])

class Sim:
    def __init__(self,t,k):
        self.t=t;self.node=();self.saved=[None]*k;self.visited={()};self.edges=0;self.work=0
    def accepted(self):return False
    def arity(self):return self.t[self.node][0]
    def cost(self):return self.t[self.node][1]
    def step(self,d):
        self.work+=self.cost();self.edges+=1;self.node+=(d,);self.visited.add(self.node)
    def restart(self,k):self.node=() if not k else self.saved[k-1]
    def save(self,k):assert self.saved[k] is None;self.saved[k]=self.node
    def drop(self,k):self.saved[k]=None

def audit():
    rng=random.Random(1203)
    checks=unit_checks=trees=nodes=0
    for _ in range(160):
        t=generate(rng,rng.randint(2,7));trees+=1;nodes+=len(t)
        u={n:(a,1 if a else 0) for n,(a,c) in t.items()}
        for k in range(4):
            expected={node:optimum(path(t,node),k) for node in t}
            vals=set(expected.values())
            budgets=sorted({1,*[max(1,x-1) for x in vals],*[max(1,x) for x in vals],*[x+1 for x in vals]})
            for B in budgets:
                sim=Sim(t,k);weighted(sim,B,k)
                want={n for n,v in expected.items() if v<=B}
                assert sim.visited==want,(t,k,B,sim.visited,want)
                assert sim.work<=(k+1)*B,(k,B,sim.work)
                checks+=1
            for B in (1,2,4,8,16,32,64,128,256):
                a=Sim(u,k);b=Sim(u,k);weighted(a,B,k);unit(b,B,k)
                assert a.visited==b.visited and a.edges==b.edges
                unit_checks+=1
    result={'trees':trees,'nodes':nodes,'weighted_admission_and_work_checks':checks,'unit_phase_equivalence_checks':unit_checks,'mismatches':0}
    Path('weighted_audit_results.json').write_text(json.dumps(result,indent=2)+'\n')
    print(result)
if __name__=='__main__':audit()
