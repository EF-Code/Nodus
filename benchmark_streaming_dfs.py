"""Independent streaming DFS control for ND03.

Run: python benchmark_streaming_dfs.py --repeats 3 > dfs-results.json

The full-coverage menu is unchanged. Compare Phase, aligned, move, simple
DFS, and DFS plus precomputed residuals. The control always restarts at
the root, retains only two branch-point codec states (exclusive final
use), and has no NLUS budget or stage guarantee. The bank logically
retains four transformed blocks per block position; that is not RSS.
"""
import argparse
import bz2
import csv
import gzip
import hashlib
import io
import json
import lzma
import math
from pathlib import Path
import random
import statistics
import struct
import sys
import time
import tokenize
import wave
import zlib

import numpy as np
import zstandard
import mixed
import structured as s

def dfs(data, geometry=None, bank=False):
    start=time.perf_counter(); layout=s.detect(data,geometry); layout.validate()
    cuts=layout.cuts(); blocks=[data[cuts[i]:cuts[i+1]] for i in range(3)]
    result=mixed.incumbent(data); hashes={}; crc=zlib.crc32(data)
    transforms=0; feed_bytes=0; clones=0; bank_bytes=0
    def transformed(i,m):
        nonlocal transforms
        transforms+=1
        return s.transform(blocks[i], m, layout)
    cache=[[transformed(i,m) for m in range(4)] for i in range(3)] if bank else None
    if cache: bank_bytes=sum(len(v) for row in cache for v in row)
    def feed(codec, x):
        nonlocal feed_bytes
        feed_bytes+=len(x)
        return codec.compress(x)
    def visit(i, prefix_modes, codec, output):
        nonlocal result, clones
        for m in range(4):
            if i==0:
                child=zlib.compressobj(6); chunks=feed(child,data[:cuts[0]])
            else:
                if m==3: child=codec
                else: child=codec.copy(); clones+=1
                chunks=output
            tr=cache[i][m] if bank else transformed(i,m)
            chunks=chunks+feed(child,tr)
            modes=prefix_modes+(m,)
            if i<2: visit(i+1,modes,child,chunks)
            else:
                payload=chunks+feed(child,data[cuts[-1]:])+child.flush()
                a=s.header(layout,modes,crc)+payload
                hashes[modes]=hashlib.sha256(a).hexdigest()
                if mixed.better(a,result):
                    if s.decompress(a) != data: raise AssertionError('candidate reconstruction mismatch')
                    result=a
    visit(0,(),None,b'')
    if s.decompress(result) != data: raise AssertionError('winner reconstruction mismatch')
    return result, dict(seconds=time.perf_counter()-start, transforms=transforms, feed_bytes=feed_bytes, copies=clones, bank_bytes=bank_bytes,coverage=len(hashes)), hashes


def corpus():
    rng = random.Random(523)
    for module in (csv, tokenize):
        yield Path(module.__file__).name, 'real', Path(module.__file__).read_bytes(), None
    yield 'csv.py.gz', 'derived-real', gzip.compress(Path(csv.__file__).read_bytes(),mtime=0), None
    license_path = Path('/usr/share/common-licenses/GPL-3')
    if license_path.is_file():
        yield 'GPL-3.txt', 'real', license_path.read_bytes(), None
    yield 'random', 'synthetic', rng.randbytes(65536), None
    f = io.BytesIO()
    with wave.open(f, 'wb') as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(16000)
        w.writeframes(b''.join(struct.pack('<hh',int(30000*math.sin(2*math.pi*i/41)),
                           int(20000*math.sin(2*math.pi*i/73))) for i in range(16000)))
    yield 'PCM16 synthetic', 'synthetic', f.getvalue(), None
    yield 'YUV420 synthetic', 'synthetic', bytes((i//32+i//1536)%256 for i in range(1536*18)), (32,32)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--repeats',type=int,default=3)
    args = parser.parse_args()
    if args.repeats < 1: parser.error('--repeats must be positive')
    rows=[]
    for name,kind,x,g in corpus():
        ref,_,table=s.direct(x,g)
        refhash={m:h for (m,b),h in table.items()}
        methods={key:[] for key in ('phase','aligned','move','dfs','bank')}
        orders=[]
        for trial in range(args.repeats):
            order=list(methods)
            random.Random(trial).shuffle(order)
            orders.append(order)
            for method in order:
                a,stats,h=dfs(x,g,method=='bank') if method in ('dfs','bank') else s.search(x,geometry=g,schedule=method)
                if h != refhash or len(h)!=64 or a!=ref or s.decompress(a)!=x:
                    raise AssertionError((name,method,'candidate mismatch'))
                methods[method].append(stats)
        base={}
        for key,enc,dec in (
            ('gzip6',lambda d:gzip.compress(d,6,mtime=0),gzip.decompress),
            ('bzip2-9',bz2.compress,bz2.decompress),
            ('xz1',lambda d:lzma.compress(d,preset=1),lzma.decompress),
            ('zstd3',lambda d:zstandard.ZstdCompressor(level=3).compress(d),lambda d:zstandard.ZstdDecompressor().decompress(d))):
            start=time.perf_counter()
            compressed=enc(x)
            seconds=time.perf_counter()-start
            if dec(compressed)!=x: raise AssertionError((name,key,'baseline mismatch'))
            base[key]={'bytes':len(compressed),'seconds':seconds}
        rows.append(dict(name=name,kind=kind,size=len(x),sha256=hashlib.sha256(x).hexdigest(),
                         archive=len(ref),winner_sha256=hashlib.sha256(ref).hexdigest(),baselines=base,
                         candidate_sha256s={''.join(map(str,k)):v for k,v in refhash.items()},
                         summary={k:{'median_seconds':statistics.median(v['seconds'] for v in q),
                                         **{j:q[0].get(j) for j in ('transforms','feed_bytes','copies','bank_bytes','coverage')}}
                                  for k,q in methods.items()},
                         orders=orders,raw=methods))
    print(json.dumps(dict(python=sys.version,zlib=zlib.ZLIB_RUNTIME_VERSION,numpy=np.__version__,
                         zstandard=zstandard.__version__,repeats=args.repeats,rows=rows),indent=2))


if __name__=='__main__':
    main()
