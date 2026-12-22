"""Whole-file benchmark. Corpus files are local fixtures and explicit downloads."""
import argparse
import bz2
import csv
import gzip
import hashlib
import json
import lzma
import platform
import time
import zlib
from pathlib import Path

import numpy as np
import zstandard as zstd
import mixed
import nodus

HERE=Path(__file__).parent
MEDIA=HERE/'media'

def corpus():
    import matplotlib
    import scipy
    mpl=Path(matplotlib.get_data_path())/'sample_data'
    sp=Path(scipy.__file__).parent/'io'/'tests'/'data'
    paths=[
        ('text','GPL-3.txt',Path('/usr/share/common-licenses/GPL-3'),'GNU GPL v3 text, Debian common-licenses'),
        ('text','csv.py',Path(csv.__file__),'Python standard library'),
        ('tabular','Stocks.csv',mpl/'Stocks.csv','matplotlib sample_data'),
        ('pdf','NLUS-Francis-v2.pdf',MEDIA/'NLUS-Francis-v2.pdf','https://doi.org/10.5281/zenodo.25516620'),
        ('png','logo2.png',mpl/'logo2.png','matplotlib sample_data'),
        ('jpeg','grace_hopper.jpg',mpl/'grace_hopper.jpg','matplotlib sample_data (US Navy portrait)'),
        ('wav-fixture','scipy-test.wav',sp/'test-44100Hz-le-1ch-4bytes.wav','SciPy wavfile test fixture'),
        ('ogg','Shorebirds.ogg',MEDIA/'Shorebirds.ogg','https://commons.wikimedia.org/wiki/File:Shorebirds.ogg'),
        ('pcm','Shorebirds-16k.wav',MEDIA/'Shorebirds-16k.wav','Decoded Shorebirds.ogg, FFmpeg mono PCM16 16 kHz'),
        ('mp4-fixture','example-movie.mp4',Path('/usr/share/texlive/texmf-dist/tex/latex/mwe/example-movie.mp4'),'TeX Live mwe example movie (H.264)'),
        ('raw-video','Coyote-160x106.yuv',MEDIA/'Coyote-160x106.yuv','Derived from Coyote Timelapse, FFmpeg 160x106 yuv420p 8 fps first 3 seconds'),
        ('webm','Coyote_Timelapse.webm',MEDIA/'Coyote_Timelapse.webm','https://commons.wikimedia.org/wiki/File:Coyote_Timelapse.webm'),
    ]
    for kind,name,path,source in paths:
        if path.exists(): yield kind,name,path,source
        else: print('MISSING',name,flush=True)

def whole_menu(data):
    """ND01 direct control using exactly the four predictors and four encoders in ND02."""
    start=time.perf_counter()
    best=mixed.incumbent(data)
    crc=zlib.crc32(data)
    for m,(f,s) in enumerate(mixed.MODELS):
        r=mixed.fast_transform(data,m)
        for b in mixed.ENCODERS:
            a=nodus.archive(len(data),f,s,b,r,crc)
            if mixed.better(a,best):
                assert nodus.decompress(a)==data
                best=a
    return best,{'seconds':time.perf_counter()-start,'coverage':16}

def benchmark(only=None):
    rows=[]
    for kind,name,path,source in corpus():
        if only and name not in only: continue
        data=path.read_bytes()
        base={}
        for key,enc,dec in [
            ('gzip',lambda x:gzip.compress(x,6,mtime=0),gzip.decompress),
            ('bzip2',bz2.compress,bz2.decompress),
            ('xz',lambda x:lzma.compress(x,preset=1),lzma.decompress),
            ('zstd',lambda x:zstd.ZstdCompressor(level=3).compress(x),lambda x:zstd.ZstdDecompressor().decompress(x))]:
            start=time.perf_counter(); a=enc(data); elapsed=time.perf_counter()-start
            assert dec(a)==data
            base[key]={'bytes':len(a),'seconds':elapsed}
        whole,whole_stats=whole_menu(data)
        # Full original 198-model control on small files; deliberately omit it on larger media.
        original=None
        if len(data)<=100000:
            a,s=nodus.exhaustive(data)
            original={'bytes':len(a),'mode':nodus.mode(a),**s}
        uniform,us=mixed.direct(data,uniform=True)
        greedy,gs=mixed.direct(data,greedy=True)
        exact,es=mixed.direct(data)
        runs={}
        # Full search on <=1 MiB; bounded real-video search on larger inputs.
        limit=16 if len(data)<=1024*1024 else 14
        for k in (0,2):
            a,s=mixed.search(data,k,limit)
            assert mixed.decompress(a)==data
            assert len(a)>=len(exact)
            if s['coverage']==s['total']: assert a==exact
            runs[str(k)]={'bytes':len(a),'mode':mixed.mode(a),**s}
        row={'type':kind,'name':name,'source':source,'bytes':len(data),'sha256':hashlib.sha256(data).hexdigest(),'baseline':base,'whole_restricted':{'bytes':len(whole),'mode':nodus.mode(whole),**whole_stats},'original_full':original,'uniform':{'bytes':len(uniform),'mode':mixed.mode(uniform),**us},'greedy':{'bytes':len(greedy),'mode':mixed.mode(greedy),**gs},'exact':{'bytes':len(exact),'mode':mixed.mode(exact),**es},'runs':runs,'stage_limit':limit}
        rows.append(row)
        print(name,len(data),min(v['bytes'] for v in base.values()),len(whole),len(exact),[(k,r['bytes'],r['coverage'],round(r['seconds'],3)) for k,r in runs.items()],flush=True)
        out={'python':platform.python_version(),'numpy':np.__version__,'zstandard':zstd.__version__,'rows':rows}
        (HERE/('real_results_subset.json' if only else 'real_results.json')).write_text(json.dumps(out,indent=2)+'\n')
    return rows

if __name__=='__main__':
    p=argparse.ArgumentParser(); p.add_argument('--only',nargs='*');args=p.parse_args()
    benchmark(args.only)
