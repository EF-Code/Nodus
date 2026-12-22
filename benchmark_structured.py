"""ND03 same-menu codec checkpoint and staged-search experiment."""
import argparse
import json
import platform
from pathlib import Path
import time
import hashlib
import statistics
import zlib
import numpy as np
import nodus, mixed, structured as s
from benchmark_real import corpus
from mixed_control import generate

CONFIGS=[
 ('late-known-0',0,False,True),('late-known-1',1,False,True),('late-known-2',2,False,True),
 ('stream-known-0',0,True,True),('stream-known-1',1,True,True),('stream-known-2',2,True,True),
 ('late-doubling-2',2,False,False),('stream-doubling-2',2,True,False),
]

def run(repeats=3,only=None):
    # All selected complete real files, plus an explicitly synthetic positive control.
    selected={'GPL-3.txt','NLUS-Francis-v2.pdf','Shorebirds.ogg','Shorebirds-16k.wav','Coyote-160x106.yuv','Coyote_Timelapse.webm'}
    records=[(name,path.read_bytes(),(160,106) if kind=='raw-video' else None,source) for kind,name,path,source in corpus() if name in selected]
    records.append(('mixed-control',generate(1),None,'deterministic synthetic three-regime input'))
    rows=[]
    old={r['name']:r for r in json.load(open('real_results.json'))['rows']}
    for name,data,geometry,source in records:
        if only and name not in only:continue
        a,ds,hashes=s.direct(data,geometry)
        expected={m:hashes[(m,2)] for m,c in hashes}
        # Complete, byte-exact output and every candidate SHA across methods.
        result={}
        for label,k,stream,known in CONFIGS:
            series=[]
            for _ in range(repeats):
                b,stats,hh=s.search(data,k,stream,known,geometry,max_stage=20)
                assert stats['coverage']==64 and hh==expected and a==b
                assert s.decompress(b)==data
                series.append(stats)
            stats=series[0].copy()
            for key in ('seconds','copy_seconds','codec_seconds'):
                stats[key]=statistics.median(r[key] for r in series)
            stats['wall_samples']=[r['seconds'] for r in series]
            result[label]=stats
        row={'name':name,'source':source,'original':len(data),'sha256':hashlib.sha256(data).hexdigest(),'geometry':geometry,'mode':s.mode(a),'deflate_bytes':len(a),'direct':ds,'runs':result,'previous_nd02':old[name]['runs']['2']['bytes'] if name in old else None,'best_standard':min(v['bytes'] for v in old[name]['baseline'].values()) if name in old else None}
        if geometry or s.detect(data).kind==1:
            # Same structured menu, extra conventional backends; direct-only portfolio.
            a2,p,_=s.direct(data,geometry,codecs=range(6))
            u,us,_=s.direct(data,geometry,codecs=range(6),uniform=True)
            g,gs,_=s.direct(data,geometry,codecs=range(6),greedy=True)
            assert s.decompress(a2)==data
            row['structured_portfolio']={'bytes':len(a2),'mode':s.mode(a2),**p,'uniform':len(u),'greedy':len(g)}
        rows.append(row)
        print(name,len(data),len(a),row.get('structured_portfolio'),[(k,r['steps'],r['feed_bytes'],round(r['seconds'],3)) for k,r in result.items()],flush=True)
        Path('structured_results_subset.json' if only else 'structured_results.json').write_text(json.dumps({'python':platform.python_version(),'numpy':np.__version__,'zlib':zlib.ZLIB_RUNTIME_VERSION,'repeats':repeats,'rows':rows},indent=2)+'\n')
    return rows

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--repeats',type=int,default=3);p.add_argument('--only',nargs='*');a=p.parse_args();run(a.repeats,a.only)
