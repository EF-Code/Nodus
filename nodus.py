"""Nodus: experimental lossless predictive compression with NLUS scheduling."""
import argparse
import bz2
import lzma
import struct
import time
import zlib
from pathlib import Path
from dataclasses import dataclass
from nlus_phase import phase

MAGIC = b'ND01'
MAX_SIZE = 64 * 1024 * 1024
CHUNK = 4096
STRIDES = (1, 2, 3, 4, 8, 16, 32, 64)
FAMILIES = ('identity', 'periodic', 'delta', 'xorlag', 'delta2')
PRIOR = ('0', '100', '101', '110', '111')
BACKENDS = ('raw', 'zero-tail', 'deflate', 'bzip2', 'xz', 'zstd')
try:
    import zstandard as zstd
except ImportError:
    zstd = None


def varint(n):
    out = bytearray()
    while n >= 128:
        out.append((n & 127) | 128)
        n >>= 7
    out.append(n)
    return bytes(out)


def read_varint(data, i):
    n = 0
    for shift in range(0, 35, 7):
        if i >= len(data):
            raise ValueError('truncated length')
        byte = data[i]
        i += 1
        n |= (byte & 127) << shift
        if byte < 128:
            return n, i
    raise ValueError('invalid length')


def predict(x, i, f, p):
    if f == 0 or i < p:
        return 0
    if f == 1:
        return x[i % p]
    if f == 4 and i >= 2*p:
        return (2*x[i-p] - x[i-2*p]) & 255
    return x[i-p]


def transform(x, f, s, start, end):
    if f == 0:
        return x[start:end]
    p = STRIDES[s]
    if f in (1, 3):
        return bytes(x[i] ^ predict(x,i,f,p) for i in range(start,end))
    return bytes((x[i]-predict(x,i,f,p)) & 255 for i in range(start,end))


def inverse(r, f, s):
    if f == 0:
        return r
    p = STRIDES[s]
    out = bytearray()
    for i, v in enumerate(r):
        pred = predict(out, i, f, p)
        out.append(v ^ pred if f in (1,3) else (v+pred)&255)
    return bytes(out)


def payload(r, b):
    if b == 0: return r
    if b == 1: return r.rstrip(b'\0')
    if b == 2: return zlib.compress(r,6)
    if b == 3: return bz2.compress(r,compresslevel=9)
    if b == 4: return lzma.compress(r,preset=1)
    if b == 5 and zstd: return zstd.ZstdCompressor(level=3).compress(r)
    raise ValueError('unavailable backend')


def unpayload(p, b, n):
    if b == 0: r = p
    elif b == 1:
        if len(p)>n: raise ValueError('oversized residual')
        r = p + bytes(n-len(p))
    elif b == 2:
        d = zlib.decompressobj()
        r = d.decompress(p,n+1)
        if not d.eof or d.unused_data: raise ValueError('invalid deflate stream')
    elif b == 3:
        d = bz2.BZ2Decompressor()
        r = d.decompress(p,max_length=n+1)
        if not d.eof or d.unused_data: raise ValueError('invalid bzip2 stream')
    elif b == 4:
        d = lzma.LZMADecompressor(memlimit=128*1024*1024)
        r = d.decompress(p,max_length=n+1)
        if not d.eof or d.unused_data: raise ValueError('invalid xz stream')
    elif b == 5 and zstd:
        size=zstd.frame_content_size(p)
        if size!=n: raise ValueError('invalid zstd content size')
        r = zstd.ZstdDecompressor(max_window_size=MAX_SIZE).decompress(p,max_output_size=n+1,allow_extra_data=False)
    else: raise ValueError('unavailable backend')
    if len(r)!=n: raise ValueError('length mismatch')
    return r


def archive(n, f, s, b, r, checksum):
    mode = f*64+s*8+b
    return MAGIC+struct.pack('>H',mode)+varint(n)+struct.pack('>I',checksum)+payload(r,b)


def decompress(data, max_size=MAX_SIZE):
    if len(data)<11 or data[:4]!=MAGIC: raise ValueError('invalid Nodus archive')
    mode = int.from_bytes(data[4:6],'big')
    f,s,b = mode>>6,(mode>>3)&7,mode&7
    if f>=len(FAMILIES) or b>=len(BACKENDS) or (f==0 and s): raise ValueError('invalid mode')
    n,i = read_varint(data,6)
    if n>max_size: raise ValueError('output exceeds limit')
    if i+4>len(data): raise ValueError('missing checksum')
    expected=int.from_bytes(data[i:i+4],'big')
    r=inverse(unpayload(data[i+4:],b,n),f,s)
    if zlib.crc32(r)!=expected: raise ValueError('checksum mismatch')
    return r


@dataclass
class State:
    stride_bits: str = ''
    offset: int = 0
    residual: bytes = b''
    codec_bits: str = ''
    done: bool = False


class Search:
    """Opaque nondeterministic compression machine for the published phase().

    A transition is one binary decision, 4 KiB residual computation, or
    candidate encoding and verification. The last is variable-cost; counters
    are not VM instructions or wall-time guarantees.
    """
    def __init__(self, data, family, slots, result):
        self.data, self.f, self.result = data, family, result
        self.checksum=zlib.crc32(data)
        self.saved = [None]*slots
        self.state = State()
        self.steps = self.chunks = self.encodes = self.copied = self.peak = 0

    def stride(self):
        return int(self.state.stride_bits or '0',2)

    def accepted(self):
        # Exhaust a budget collecting every verified incumbent, not just first.
        return False

    def arity(self):
        s = self.state
        if s.done: return 0
        if self.f and len(s.stride_bits)<3: return 2
        if s.offset<len(self.data): return 1
        if len(s.codec_bits)<3: return 2
        return 1

    def step(self,direction):
        s = self.state
        self.steps += 1
        if self.f and len(s.stride_bits)<3:
            s.stride_bits += str(direction)
        elif s.offset<len(self.data):
            end = min(len(self.data),s.offset+CHUNK)
            s.residual += transform(self.data,self.f,self.stride(),s.offset,end)
            s.offset = end
            self.chunks += 1
        elif len(s.codec_bits)<3:
            s.codec_bits += str(direction)
        else:
            b=int(s.codec_bits,2)
            if b<len(BACKENDS) and (b!=5 or zstd):
                self.encodes+=1
                a=archive(len(self.data),self.f,self.stride(),b,s.residual,self.checksum)
                if decompress(a)!=self.data:
                    raise AssertionError('candidate failed round trip')
                key=(self.f,self.stride(),b)
                self.result['seen'].add(key)
                if (len(a),a)<(len(self.result['best']),self.result['best']):
                    self.result['best']=a
            s.done=True

    def save(self,slot):
        assert self.saved[slot] is None
        self.saved[slot]=State(**vars(self.state))
        self.copied+=len(self.state.residual)
        self.peak=max(self.peak,sum(len(s.residual) for s in self.saved if s))

    def drop(self,slot):
        self.saved[slot]=None

    def restart(self,band):
        if band==0: self.state=State()
        else:
            s=self.saved[band-1]
            self.state=State(**vars(s))
            self.copied+=len(s.residual)


def compress(data, slots=1, max_stage=14):
    if len(data)>MAX_SIZE: raise ValueError('file too large for prototype')
    if not 0<=slots<=8 or not 0<=max_stage<=24: raise ValueError('invalid search budget')
    result={'best': archive(len(data),0,0,0,data,zlib.crc32(data)),'seen':set()}
    counters=dict(steps=0,chunks=0,encodes=0,copied=0,peak=0)
    expected=(1+4*len(STRIDES))*(len(BACKENDS)-(zstd is None))
    start=time.perf_counter()
    history=[]
    for stage in range(max_stage+1):
        for family,code in enumerate(PRIOR):
            if len(code)>stage: continue
            sim=Search(data,family,slots,result)
            phase(sim,1<<(stage-len(code)),slots)
            for name in counters:
                value=getattr(sim,name)
                counters[name]=max(counters[name],value) if name=='peak' else counters[name]+value
            del sim
        history.append([stage,len(result['best']),len(result['seen']),counters['steps']])
        if len(result['seen'])==expected: break
    counters.update(stage=stage,coverage=len(result['seen']),total=expected,
                    seconds=time.perf_counter()-start,history=history)
    return result['best'],counters


def exhaustive(data):
    """Same descriptions, straightforward enumeration; shares each transform."""
    best=archive(len(data),0,0,0,data,zlib.crc32(data))
    start=time.perf_counter()
    count=0
    for f in range(len(FAMILIES)):
        for s in range(8 if f else 1):
            r=transform(data,f,s,0,len(data))
            for b in range(len(BACKENDS)):
                if b==5 and not zstd: continue
                a=archive(len(data),f,s,b,r,zlib.crc32(data))
                if decompress(a)!=data: raise AssertionError('failed candidate')
                count+=1
                if (len(a),a)<(len(best),best): best=a
    return best,dict(seconds=time.perf_counter()-start,coverage=count)


def mode(a):
    m=int.from_bytes(a[4:6],'big')
    return FAMILIES[m>>6]+'/'+str(STRIDES[(m>>3)&7])+'/'+BACKENDS[m&7]


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('action',choices=['compress','decompress'])
    p.add_argument('source',type=Path)
    p.add_argument('destination',type=Path)
    p.add_argument('--slots',type=int,default=1)
    p.add_argument('--stage',type=int,default=14)
    a=p.parse_args()
    data=a.source.read_bytes()
    if a.action=='compress':
        output,stats=compress(data,a.slots,a.stage)
        print(mode(output),len(data),len(output),stats)
    else: output=decompress(data)
    with a.destination.open('xb') as f: f.write(output)


if __name__=='__main__': main()
