"""Paired cost-weighted and unit-edge scheduling, identical complete menus."""
import argparse
import json
import random
import statistics
import platform
from pathlib import Path
from benchmark_real import corpus
from mixed_control import generate
import cost_search,structured as s

def run(repeats=3,only=None,slots=(1,2)):
    selected={'GPL-3.txt','NLUS-Francis-v2.pdf','Shorebirds-16k.wav','Coyote-160x106.yuv','Coyote_Timelapse.webm'}
    cases=[(name,path.read_bytes(),(160,106) if kind=='raw-video' else None) for kind,name,path,_ in corpus() if name in selected]
    cases.append(('mixed-control',generate(1),None))
    rows=[]
    for name,data,geometry in cases:
        if only and name not in only:continue
        runs={}
        expected=None
        # Alternate order to mitigate drift; deterministic seed defines permutation.
        for repeat in range(repeats):
            methods=[(label,k,stream,weighted) for k in slots for stream in (False,True) for weighted in (False,True) for label in [f"{'stream' if stream else 'late'}-{k}-{'weighted' if weighted else 'unit'}"]]
            random.Random(970+repeat).shuffle(methods)
            for label,k,stream,weighted in methods:
                if weighted:a,r,h=cost_search.search(data,k,stream,geometry)
                else:a,r,h=s.search(data,k,stream,True,geometry,max_stage=20)
                if expected is None:expected=(a,h)
                assert expected==(a,h)
                runs.setdefault(label,[]).append(r)
        result={}
        for label,rr in runs.items():
            r=rr[0].copy()
            for key in ('seconds','codec_seconds','copy_seconds'):
                r[key]=statistics.median(x[key] for x in rr)
            r['wall_samples']=[x['seconds'] for x in rr]
            result[label]=r
        rows.append({'name':name,'bytes':len(data),'archive':len(expected[0]),'runs':result})
        print(name,[(k,v['steps'],v['feed_bytes'],v['budget'],round(v['seconds'],3)) for k,v in sorted(result.items())],flush=True)
        Path('cost_results.json' if not only else 'cost_results_subset.json').write_text(json.dumps({'repeats':repeats,'python':platform.python_version(),'rows':rows},indent=2)+'\n')
    return rows
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--repeats',type=int,default=3);p.add_argument('--only',nargs='*');p.add_argument('--slots',nargs='+',type=int,default=[1,2]);a=p.parse_args();run(a.repeats,a.only,a.slots)
