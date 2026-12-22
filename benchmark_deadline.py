"""Cooperative wall-clock cutoff, same complete ND03 menu and two snapshot slots."""
import json,random,time,statistics
from pathlib import Path
import structured as s
import mixed
from nlus_phase import phase

class Timed(s.Machine):
    def accepted(self):
        return time.perf_counter()>=self.deadline

def run(data,g,stream,seconds,slot=2):
    start=time.perf_counter();layout=s.detect(data,g).validate()
    r={'best':mixed.incumbent(data),'seen':set(),'hashes':{}}
    sim=Timed(data,layout,slot,r,stream)
    sim.deadline=start+seconds
    # Unvisited candidates are inconclusive. No interruption inside atomic step.
    phase(sim,s.path_budget(layout,slot),slot)
    elapsed=time.perf_counter()-start
    assert s.decompress(r['best'])==data
    return {'bytes':len(r['best']),'coverage':len(r['seen']),'seconds':elapsed,'feed_bytes':sim.feed_bytes,'steps':sim.steps}

def main():
    rows=[]
    for name,g in [('Shorebirds-16k.wav',None),('Coyote-160x106.yuv',(160,106))]:
        data=(Path('media')/name).read_bytes()
        for seconds in (0.1,0.3,0.6):
            runs={'late':[],'stream':[]}
            for rep in range(3):
                order=[False,True];random.Random(40+rep).shuffle(order)
                for stream in order:
                    runs['stream' if stream else 'late'].append(run(data,g,stream,seconds))
            medians={m:{k:statistics.median(x[k] for x in r) for k in r[0]} for m,r in runs.items()}
            rows.append({'name':name,'budget_seconds':seconds,'medians':medians,'runs':runs})
    Path('deadline_results.json').write_text(json.dumps(rows,indent=2)+'\n')
    for r in rows: print(r['name'],r['budget_seconds'],r['medians'])
if __name__=='__main__':main()
