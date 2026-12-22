"""Deterministic corpus and standard-compressor comparisons."""
import bz2, csv, gzip, hashlib, json, lzma, random, struct, sys, time, tokenize
from pathlib import Path
import nodus
import zstandard as zstd

def corpus():
    rng=random.Random(20261222)
    n=8192
    yield 'zeros','synthetic',bytes(n)
    yield 'periodic','synthetic',(b'non-deterministic Levin search! '*300)[:n]
    yield 'byte-ramp','synthetic',bytes(i%256 for i in range(n))
    yield 'interleaved-sensors','synthetic',b''.join(struct.pack('<HH',i%65536,(i*3+7)%65536) for i in range(n//4))
    yield 'sparse-noisy-ramp','synthetic',bytes((i+(rng.randint(0,255) if rng.random()<.01 else 0))%256 for i in range(n))
    yield 'random','synthetic',rng.randbytes(n)
    for module in (json,csv,tokenize):
        f=Path(module.__file__)
        yield f.name,'real',f.read_bytes()
    yield 'tokenize.py.gz','real',gzip.compress(Path(tokenize.__file__).read_bytes(),mtime=0)

def benchmark():
    rows=[]
    for name,kind,data in corpus():
        base={}
        for key,enc,dec in [
            ('gzip',lambda x:gzip.compress(x,6,mtime=0),gzip.decompress),
            ('bzip2',bz2.compress,bz2.decompress),
            ('xz',lambda x:lzma.compress(x,preset=1),lzma.decompress),
            ('zstd',lambda x:zstd.ZstdCompressor(level=3).compress(x),lambda x:zstd.ZstdDecompressor().decompress(x))]:
            start=time.perf_counter(); a=enc(data); elapsed=time.perf_counter()-start
            assert dec(a)==data
            base[key]={'bytes':len(a),'seconds':elapsed}
        exhaustive,ex=nodus.exhaustive(data)
        runs={}
        for k in range(3):
            a,stats=nodus.compress(data,k,16)
            assert nodus.decompress(a)==data
            assert stats['coverage']==stats['total'], (name,k,stats)
            assert a==exhaustive,(name,k)
            runs[str(k)]={'bytes':len(a),'mode':nodus.mode(a),**stats}
        row=dict(name=name,kind=kind,original=len(data),sha256=hashlib.sha256(data).hexdigest(),baselines=base,exhaustive=ex,runs=runs)
        rows.append(row)
        print(name,len(data),*[base[k]['bytes'] for k in base],len(exhaustive),*[runs[str(k)]['steps'] for k in range(3)],flush=True)
        Path('results.json').write_text(json.dumps(rows,indent=2)+'\n')
    return rows
if __name__=='__main__': benchmark()
