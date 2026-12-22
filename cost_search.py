"""A cost-aware NLUS ablation on the same ND03 description tree."""
import time
import math
import structured as s
import mixed
from weighted_phase import path_budget,phase

UNIT=1024

def charge(n):
    return max(1,(n+UNIT-1)//UNIT)

def profile(layout,stream):
    cuts=layout.cuts();out=[]
    for i in range(s.N):
        length=cuts[i+1]-cuts[i]
        out.extend([(2,1),(2,1),(1,charge(length))])
        for offset in range(0,max(1,length),s.CHUNK):
            n=min(s.CHUNK,length-offset)
            out.append((1,charge(n) if stream else 1))
    # Final compress called on entire residual in late mode; stream only flushes.
    out.append((1,charge(layout.n) if not stream else charge(layout.n-cuts[-1])))
    return out


class WeightedMachine(s.Machine):
    def cost(self):
        st=self.state
        if self.arity()==2:return 1
        if st.block==s.N:return charge(self.layout.n) if not self.stream else charge(len(self.suffix))
        if st.prepared is None:return charge(len(self.blocks[st.block]))
        n=min(s.CHUNK,len(st.prepared)-st.offset)
        return charge(n) if self.stream else 1


def search(data,slots=2,stream=True,geometry=None):
    layout=s.detect(data,geometry).validate()
    expected=profile(layout,stream)
    B=path_budget(expected,slots)
    result={'best':mixed.incumbent(data),'seen':set(),'hashes':{}}
    start=time.perf_counter()
    sim=WeightedMachine(data,layout,slots,result,stream)
    phase(sim,B,slots)
    assert len(result['seen'])==64
    assert s.decompress(result['best'])==data
    stats={k:getattr(sim,k) for k in ('steps','transforms','feed_bytes','encodes','verified','copies','copy_bytes','peak_visible','copy_seconds','codec_seconds')}
    stats.update(seconds=time.perf_counter()-start,coverage=len(result['seen']),budget=B,charge_unit=UNIT,kind=layout.kind)
    return result['best'],stats,result['hashes']
