"""ND05 experiment: byte-exact safetensors storage compression."""
import argparse, bz2, gzip, hashlib, json, lzma, pathlib, resource, struct, time, zlib
from itertools import product
import numpy as np
import zstandard as zstd
from nlus_phase import phase
MAGIC=b'ND05'
HEAD=struct.Struct('>4sBII')
WIDTH={'F32':4,'F64':8,'F16':2,'BF16':2,'I64':8,'I32':4,'I16':2,'U64':8,'U32':4,'U16':2,'I8':1,'U8':1,'BOOL':1}
MAX=64*1024*1024
def parts(data):
    n=len(data)
    if not 8<=n<=MAX: raise ValueError('file size')
    end=8+int.from_bytes(data[:8],'little')
    if not 8<end<=n: raise ValueError('header size')
    h=json.loads(data[8:end])
    tensors=[]
    for name,t in h.items():
        if name=='__metadata__': continue
        a,b=t['data_offsets']; w=WIDTH[t['dtype']]
        if not 0<=a<=b<=n-end or (b-a)%w: raise ValueError('tensor extent')
        tensors.append((a,b,t['dtype'],w))
    tensors.sort()
    cursor=0
    for a,b,_,_ in tensors:
        if a!=cursor: raise ValueError('noncontiguous tensor data')
        cursor=b
    if cursor!=n-end: raise ValueError('uncovered bytes')
    k=len(tensors)
    return end,[tensors[i*k//3:(i+1)*k//3] for i in range(3)]
def transform(data,dtype,w,mode,inverse=False):
    if mode==0 or not data: return data
    x=np.frombuffer(data,dtype=np.uint8)
    if mode in (1,2) and inverse: x=x.reshape(w,-1).T.copy().reshape(-1)
    else: x=x.copy()
    if mode in (2,3) and dtype in ('F32','BF16'):
        a=x.view('<u'+str(w))
        if inverse:a[:]=(a>>1)|(a<<(8*w-1))
        else:a[:]=(a<<1)|(a>>(8*w-1))
    if mode in (1,2) and not inverse:x=x.reshape(-1,w).T.copy().reshape(-1)
    return x.tobytes()
def group(data,end,ts,mode,inverse=False):
    return b''.join(transform(data[end+a:end+b],d,w,mode,inverse) for a,b,d,w in ts)
def pack(data,modes,payload):
    bits=modes[0]*16+modes[1]*4+modes[2]
    return HEAD.pack(MAGIC,bits,len(data),zlib.crc32(data))+payload
def decode(archive):
    magic,bits,n,crc=HEAD.unpack_from(archive)
    if magic!=MAGIC or bits>=64 or n>MAX: raise ValueError('archive header')
    d= zlib.decompressobj()
    x=d.decompress(archive[HEAD.size:],n+1)
    if len(x)!=n or not d.eof or d.unused_data: raise ValueError('archive size')
    end,gs=parts(x)
    modes=[(bits>>i)&3 for i in (4,2,0)]
    y=x[:end]+b''.join(group(x,end,g,m,True) for g,m in zip(gs,modes))
    if zlib.crc32(y)!=crc: raise ValueError('checksum')
    return y
class Machine:
    def __init__(self,data,slots):
        self.data=data; self.end,self.groups=parts(data);self.saved=[None]*slots
        self.hashes={};self.best=None;self.uniform={};self.clones=self.feeds=self.transforms=0
    def accepted(self):return False
    def arity(self):
        if self.done:return 0
        if self.block==3:return 1
        return 2 if len(self.choices)<2*(self.block+1) else 1
    def state(self):
        self.clones+=1
        return self.codec.copy(),self.out,self.choices,self.block,self.done
    def save(self,i):self.saved[i]=self.state()
    def drop(self,i):self.saved[i]=None
    def restart(self,i):
        if not i:
            self.codec=zlib.compressobj(6);self.out=self.codec.compress(self.data[:self.end])
            self.feeds+=self.end;self.choices='';self.block=0;self.done=False
        else:
            codec,self.out,self.choices,self.block,self.done=self.saved[i-1]
            self.codec=codec.copy();self.clones+=1
    def step(self,d):
        if self.arity()==2:self.choices+=str(d);return
        if self.block<3:
            r=group(self.data,self.end,self.groups[self.block],int(self.choices[-2:],2))
            self.transforms+=1;self.feeds+=len(r);self.out+=self.codec.compress(r);self.block+=1;return
        modes=tuple(int(self.choices[i:i+2],2) for i in (0,2,4))
        a=pack(self.data,modes,self.out+self.codec.flush())
        self.hashes[modes]=hashlib.sha256(a).hexdigest()
        if len(set(modes))==1:self.uniform[modes[0]]=len(a)
        if self.best is None or (len(a),a)<(len(self.best),self.best):
            assert decode(a)==self.data
            self.best=a
        self.done=True
def search(data):
    start=time.perf_counter();m=Machine(data,2);phase(m,256,2)
    assert len(m.hashes)==64 and decode(m.best)==data
    return m.best,dict(seconds=time.perf_counter()-start,candidates=len(m.hashes),transforms=m.transforms,feed_bytes=m.feeds,clones=m.clones,uniform=m.uniform),m.hashes
def direct(data):
    start=time.perf_counter();end,gs=parts(data)
    bank=[[group(data,end,g,m) for m in range(4)] for g in gs]
    best=None;hashes={}
    for modes in product(range(4),repeat=3):
        a=pack(data,modes,zlib.compress(data[:end]+b''.join(bank[i][m] for i,m in enumerate(modes)),6))
        hashes[modes]=hashlib.sha256(a).hexdigest()
        if best is None or (len(a),a)<(len(best),best):best=a
    assert decode(best)==data
    return best,time.perf_counter()-start,hashes
def baselines(data):
    end,gs=parts(data);out={}
    for label,enc,dec in [('gzip6',lambda x:gzip.compress(x,6,mtime=0),gzip.decompress),('bz2-9',bz2.compress,bz2.decompress),('xz1',lambda x:lzma.compress(x,preset=1),lzma.decompress),('zstd3',zstd.ZstdCompressor(level=3).compress,zstd.ZstdDecompressor().decompress),('zstd19',zstd.ZstdCompressor(level=19).compress,zstd.ZstdDecompressor().decompress)]:
        t=time.perf_counter();a=enc(data);s=time.perf_counter()-t;assert dec(a)==data;out[label]={'bytes':len(a),'seconds':s}
    for m in range(4):
        for level in (3,19):
            t=time.perf_counter();x=data[:end]+b''.join(group(data,end,g,m) for g in gs)
            a=HEAD.pack(b'NZ05',m,len(data),zlib.crc32(data))+zstd.ZstdCompressor(level=level).compress(x)
            seconds=time.perf_counter()-t
            _,mode,n,crc=HEAD.unpack_from(a)
            y=zstd.ZstdDecompressor().decompress(a[HEAD.size:],max_output_size=n)
            restored=y[:end]+b''.join(group(y,end,g,mode,True) for g in gs)
            assert restored==data and zlib.crc32(restored)==crc and len(restored)==n
            out['fixed_zstd'+str(level)+'_'+str(m)]={'bytes':len(a),'seconds':seconds}
        t=time.perf_counter()
        x=data[:end]+b''.join(group(data,end,g,m) for g in gs)
        a=pack(data,(m,m,m),zlib.compress(x,6))
        seconds=time.perf_counter()-t
        assert decode(a)==data
        out['fixed_deflate6_'+str(m)]={'bytes':len(a),'seconds':seconds}
    return out
def benchmark(path):
    d=path.read_bytes();a,stats,hs=search(d);ref,t,hh=direct(d)
    assert hs==hh and ref==a
    return dict(name=path.name,sha256=hashlib.sha256(d).hexdigest(),size=len(d),archive=len(a),stats=stats,direct_seconds=t,baselines=baselines(d),rss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,candidate_sha256={''.join(map(str,k)):v for k,v in hs.items()})
def selftest():
    import random
    rng=random.Random(523)
    count=0
    for dtype,w in WIDTH.items():
        for length in (0,1,7,8,33,129):
            data=rng.randbytes(w*length)
            for m in range(4):
                assert transform(transform(data,dtype,w,m),dtype,w,m,True)==data
                count+=1
    return count

def main():
    p=argparse.ArgumentParser();p.add_argument('action',choices=['compress','decompress','benchmark','controls','selftest']);p.add_argument('source',nargs='?',type=pathlib.Path);p.add_argument('destination',nargs='?',type=pathlib.Path);args=p.parse_args()
    if args.action=='selftest': print(selftest())
    elif args.action=='controls': print(json.dumps(baselines(args.source.read_bytes()),indent=2))
    elif args.action=='benchmark':print(json.dumps(benchmark(args.source),indent=2))
    else:
        x=args.source.read_bytes();y=search(x)[0] if args.action=='compress' else decode(x)
        with args.destination.open('xb') as f:f.write(y)
if __name__=='__main__':main()
