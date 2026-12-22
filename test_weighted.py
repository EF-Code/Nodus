import itertools,random,unittest
import weighted_phase as w
import structured as s
import cost_search
from test_structured import wav

def brute(prof,k):
    inverse=1;weights=[]
    for a,c in prof:
        inverse*=a;weights.append((inverse,c))
    best=float('inf')
    for n in range(min(k,len(prof)-1)+1):
        for split in itertools.combinations(range(1,len(prof)),n):
            ends=(0,)+split+(len(prof),)
            best=min(best,max(sum(c for _,c in weights[a:b])*weights[b-1][0] for a,b in zip(ends,ends[1:])))
    return best

class Weighted(unittest.TestCase):
    def test_partition(self):
        rng=random.Random(53)
        for _ in range(150):
            pr=[(rng.randint(1,2),rng.randint(1,11)) for _ in range(rng.randint(1,8))]
            for k in range(3):self.assertEqual(w.path_budget(pr,k),brute(pr,k))
    def test_full(self):
        rng=random.Random(4)
        for x,g in [(b'',None),(rng.randbytes(70000),None),(wav(rng.randbytes(10000),2),None),(rng.randbytes(360),(4,6))]:
            best,_,hh=s.direct(x,g)
            ref={m:hh[(m,2)] for m,c in hh}
            for k in (0,1,2):
                for stream in (False,True):
                    a,r,h=cost_search.search(x,k,stream,g)
                    self.assertEqual(a,best);self.assertEqual(h,ref);self.assertEqual(r['coverage'],64)
if __name__=='__main__':unittest.main()
