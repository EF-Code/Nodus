"""ND03: format-aware predictive descriptions and live codec state snapshots."""
import argparse
from dataclasses import dataclass
from itertools import product
from pathlib import Path
import struct
import time
import zlib
import numpy as np
import nodus
import mixed
from nlus_phase import phase
from block_schedule import aligned, block_budget

MAGIC=b'ND03'
CHUNK=16384
N=3


@dataclass(frozen=True)
class Layout:
    n:int
    kind:int=0 # 0 generic; 1 PCM16 WAV; 2 raw planar YUV420
    start:int=0
    length:int=0
    channels:int=1
    width:int=0
    height:int=0

    def interval(self):
        if self.kind==1: return self.start,self.start+self.length,2*self.channels
        if self.kind==2: return 0,self.n,3*self.width*self.height//2
        return 0,self.n,1

    def cuts(self):
        a,b,unit=self.interval()
        count=(b-a)//unit
        return tuple(a+(i*count//N)*unit for i in range(N+1))

    def validate(self):
        if not 0<=self.n<=nodus.MAX_SIZE: raise ValueError('invalid length')
        if self.kind==1:
            if not 1<=self.channels<=32 or self.start<12 or self.length<0 or self.start+self.length>self.n or self.length%(2*self.channels):
                raise ValueError('invalid PCM layout')
        elif self.kind==2:
            if not 2<=self.width<=8192 or not 2<=self.height<=8192 or self.width%2 or self.height%2:
                raise ValueError('invalid YUV dimensions')
            if self.n%(3*self.width*self.height//2):raise ValueError('incomplete video frame')
        elif self.kind!=0: raise ValueError('invalid layout')
        return self


def detect(data,geometry=None):
    if geometry:
        return Layout(len(data),2,width=geometry[0],height=geometry[1]).validate()
    if len(data)>=12 and data[:4]==b'RIFF' and data[8:12]==b'WAVE':
        pos=12; channels=None; region=None
        while pos+8<=len(data):
            name=data[pos:pos+4]; size=int.from_bytes(data[pos+4:pos+8],'little')
            a=pos+8; end=a+size
            if end>len(data): break
            if name==b'fmt ' and size>=16:
                fmt,ch,rate,byte_rate,align,bits=struct.unpack_from('<HHIIHH',data,a)
                if fmt==1 and bits==16 and 1<=ch<=32 and align==2*ch: channels=ch
            elif name==b'data' and region is None: region=(a,size)
            pos=end+(size&1)
        if channels and region and region[1]%(2*channels)==0:
            return Layout(len(data),1,*region,channels).validate()
    return Layout(len(data))


def _pcm(data,m,ch,decode=False):
    if m==0 or not data:return data
    count=len(data)//2
    if not decode:
        a=np.frombuffer(data,dtype='<u2').reshape(-1,ch).copy()
        if m in (1,2):
            if m==2 and len(a)>2:a[2:]=a[2:]-2*a[1:-1]+a[:-2]
            # a[1] must be first difference, even for second-order mode.
            if m==1 and len(a)>1:a[1:]=a[1:]-a[:-1]
            elif len(a)>1:a[1]=a[1]-a[0]
        return a.reshape(-1).view(np.uint8).reshape(count,2).T.copy().tobytes()
    a=np.frombuffer(data,dtype=np.uint8).reshape(2,count).T.copy().reshape(-1).view('<u2').reshape(-1,ch)
    if m==2 and len(a)>1:a[1:]=np.cumsum(a[1:],axis=0,dtype=np.uint16)
    if m in (1,2):a[:]=np.cumsum(a,axis=0,dtype=np.uint16)
    return a.astype('<u2',copy=False).tobytes()


def _video(data,m,w,h,decode=False):
    if m==0 or not data:return data
    frame=3*w*h//2
    a=np.frombuffer(data,dtype=np.uint8).reshape(-1,frame).copy()
    # Temporal differencing before spatial differencing; invert in reverse order.
    if not decode and m in (2,3) and len(a)>1:a[1:]=a[1:]-a[:-1]
    if m in (1,3):
        off=0
        for ww,hh in ((w,h),(w//2,h//2),(w//2,h//2)):
            v=a[:,off:off+ww*hh].reshape(-1,hh,ww)
            if decode:v[:]=np.cumsum(v,axis=2,dtype=np.uint8)
            else:v[:,:,1:]=v[:,:,1:]-v[:,:,:-1]
            off+=ww*hh
    if decode and m in (2,3):a[:]=np.cumsum(a,axis=0,dtype=np.uint8)
    return a.tobytes()


def transform(data,m,layout,decode=False):
    if layout.kind==1:return _pcm(data,m,layout.channels,decode)
    if layout.kind==2:return _video(data,m,layout.width,layout.height,decode)
    return mixed.fast_inverse(data,m) if decode else mixed.fast_transform(data,m)


def header(layout,modes,crc,codec=2):
    mode=sum(m<<(2*(N-1-i)) for i,m in enumerate(modes))
    if codec not in (0,1,2,3,4,5):raise ValueError('invalid codec')
    fields=[layout.n]
    if layout.kind==1:fields.extend([layout.start,layout.length,layout.channels])
    elif layout.kind==2:fields.extend([layout.width,layout.height])
    return MAGIC+bytes([layout.kind,mode,codec])+b''.join(nodus.varint(x) for x in fields)+crc.to_bytes(4,'big')


def decompress(a,max_size=nodus.MAX_SIZE):
    if not a.startswith(MAGIC):return mixed.decompress(a,max_size)
    if len(a)<12:raise ValueError('invalid ND03 archive')
    kind,mode,codec=a[4:7]
    if mode>=64 or codec>=6:raise ValueError('invalid modes')
    modes=tuple((mode>>shift)&3 for shift in [4,2,0])
    pos=7; fields=[]
    for _ in range({0:1,1:4,2:3}.get(kind,0)):
        val,pos=nodus.read_varint(a,pos);fields.append(val)
    if not fields or fields[0]>max_size or pos+4>len(a):raise ValueError('invalid header')
    if kind==1:layout=Layout(fields[0],1,*fields[1:]).validate()
    elif kind==2:layout=Layout(fields[0],2,width=fields[1],height=fields[2]).validate()
    else:layout=Layout(fields[0]).validate()
    crc=int.from_bytes(a[pos:pos+4],'big')
    b=nodus.unpayload(a[pos+4:],codec,layout.n)
    cuts=layout.cuts()
    out=b[:cuts[0]]+b''.join(transform(b[cuts[i]:cuts[i+1]],modes[i],layout,True) for i in range(N))+b[cuts[-1]:]
    if zlib.crc32(out)!=crc:raise ValueError('checksum mismatch')
    return out


def path_budget(layout,slots):
    """Greedy partition feasibility on known common arity profile, as in NLUS v2."""
    cuts=layout.cuts()
    arities=[]
    for i in range(N):
        chunks=(cuts[i+1]-cuts[i]+CHUNK-1)//CHUNK
        arities += [2,2,1]+[1]*max(1,chunks)
    arities.append(1)
    weights=[]; inv=1
    for a in arities:inv*=a;weights.append(inv)
    def fits(B):
        used=length=0
        for w in weights:
            if w>B:return False
            if (length+1)*w>B:used+=1;length=0
            length+=1
        return used<=slots
    lo,hi=inv-1,inv*len(weights)
    while lo+1<hi:
        mid=(lo+hi)//2
        if fits(mid):hi=mid
        else:lo=mid
    return hi


@dataclass
class State:
    choices:str=''
    block:int=0
    offset:int=0
    prepared:bytes|None=None
    chunks:tuple=()
    size:int=0
    codec:object=None
    done:bool=False


class Machine:
    """Same arities for late and streaming; codec state is part of the checkpoint."""
    def __init__(self,data,layout,slots,result,stream):
        self.data=data;self.layout=layout;self.stream=stream;self.result=result
        self.crc=zlib.crc32(data);cuts=layout.cuts()
        self.blocks=[data[cuts[i]:cuts[i+1]] for i in range(N)]
        self.prefix=data[:cuts[0]];self.suffix=data[cuts[-1]:]
        self.saved=[None]*slots
        self.state=State()
        self.steps=self.transforms=self.feed_bytes=self.encodes=self.verified=self.copies=self.copy_bytes=self.peak_visible=0
        self.copy_seconds=0.
        self.codec_seconds=0.

    def accepted(self):return False
    def arity(self):
        s=self.state
        if s.done:return 0
        if s.block==N:return 1
        return 2 if len(s.choices)<2*(s.block+1) else 1

    def feed(self,s,data):
        if self.stream:
            start=time.perf_counter()
            out=s.codec.compress(data)
            self.codec_seconds+=time.perf_counter()-start
            self.feed_bytes+=len(data)
        else:out=data
        if out:s.chunks+=(out,);s.size+=len(out)

    def step(self,direction):
        self.steps+=1;s=self.state
        if self.arity()==2:s.choices+=str(direction);return
        if s.block==N:
            self.feed(s,self.suffix)
            if self.stream:
                start=time.perf_counter();payload=b''.join(s.chunks)+s.codec.flush()
            else:
                r=b''.join(s.chunks);self.feed_bytes+=len(r)
                start=time.perf_counter();payload=zlib.compress(r,6)
            self.codec_seconds+=time.perf_counter()-start
            self.encodes+=1
            modes=tuple(int(s.choices[2*i:2*i+2],2) for i in range(N))
            a=header(self.layout,modes,self.crc)+payload
            self.result['seen'].add(modes)
            # Capture exact payload digest to verify equivalence across implementations.
            import hashlib
            digest=hashlib.sha256(a).hexdigest()
            previous=self.result['hashes'].setdefault(modes,digest)
            if previous!=digest:raise AssertionError('non-deterministic archive')
            if mixed.better(a,self.result['best']):
                assert decompress(a)==self.data
                self.result['best']=a;self.verified+=1
            s.done=True;return
        if s.prepared is None:
            m=int(s.choices[-2:],2)
            s.prepared=transform(self.blocks[s.block],m,self.layout)
            self.transforms+=1;return
        end=min(len(s.prepared),s.offset+CHUNK)
        self.feed(s,s.prepared[s.offset:end]);s.offset=end
        if s.offset==len(s.prepared):
            s.block+=1;s.offset=0;s.prepared=None

    def clone(self,s):
        start=time.perf_counter()
        new=State(**vars(s))
        if self.stream:new.codec=s.codec.copy()
        self.copy_seconds+=time.perf_counter()-start
        self.copies+=1
        self.copy_bytes+=s.size+len(s.prepared or b'')
        return new

    def save(self,slot):
        assert self.saved[slot] is None
        self.saved[slot]=self.clone(self.state)
        self.peak_visible=max(self.peak_visible,sum(s.size+len(s.prepared or b'') for s in self.saved if s))
    def drop(self,slot):self.saved[slot]=None
    def restart(self,band):
        if band==0:
            self.state=State(codec=zlib.compressobj(6) if self.stream else None)
            self.feed(self.state,self.prefix)
        else:self.state=self.clone(self.saved[band-1])


def search(data,slots=2,stream=True,known=True,geometry=None,max_stage=16,*,schedule='phase'):
    layout=detect(data,geometry);layout.validate()
    if not 0<=slots<=8 or not 0<=max_stage<=24:raise ValueError('invalid budget')
    result={'best':mixed.incumbent(data),'seen':set(),'hashes':{}}
    counters=dict(steps=0,transforms=0,feed_bytes=0,encodes=0,verified=0,copies=0,copy_bytes=0,peak_visible=0,copy_seconds=0.,codec_seconds=0.)
    start=time.perf_counter()
    # A known shape permits a single sufficient phase; unknown shape still doubles.
    if schedule == 'phase':
        budgets = [path_budget(layout,slots)] if known else [1<<i for i in range(max_stage+1)]
    elif schedule in ('aligned', 'move'):
        if not known or not stream or slots < 2:
            raise ValueError('block schedules require streaming, known shape and at least two slots')
        required = block_budget(layout, CHUNK)
        if required > 1 << max_stage:
            raise ValueError(f'block schedule requires --stage >= {(required-1).bit_length()} or use --schedule phase')
        budgets = [required]
    else:
        raise ValueError('unknown search schedule')
    history=[]
    for B in budgets:
        # Respect user stage cap even if known sufficient phase exceeds it.
        if B>1<<max_stage: B=1<<max_stage
        sim=Machine(data,layout,slots,result,stream)
        if schedule == 'phase':
            phase(sim,B,slots)
        else:
            aligned(sim, move=schedule == 'move')
        for k in counters:
            v=getattr(sim,k);counters[k]=max(v,counters[k]) if k=='peak_visible' else counters[k]+v
        del sim
        history.append([B,len(result['seen']),len(result['best']),counters['feed_bytes']])
        if len(result['seen'])==64 or B==1<<max_stage:break
    assert decompress(result['best'])==data
    counters.update(seconds=time.perf_counter()-start,coverage=len(result['seen']),total=64,budget=B,history=history,kind=layout.kind)
    return result['best'],counters,result['hashes']


def direct(data,geometry=None,codecs=(2,),uniform=False,greedy=False):
    """Explicit precomputed transform bank. Codec state never checkpointed."""
    start=time.perf_counter();layout=detect(data,geometry);cuts=layout.cuts();crc=zlib.crc32(data)
    bank=[[transform(data[cuts[i]:cuts[i+1]],m,layout) for m in range(4)] for i in range(N)]
    best=mixed.incumbent(data);hashes={};coverage=0
    import hashlib
    for codec in codecs:
        if greedy:
            menu=[tuple(min(range(4),key=lambda m:len(nodus.payload(bank[i][m],codec))) for i in range(N))]
        elif uniform:menu=[(m,)*N for m in range(4)]
        else:menu=product(range(4),repeat=N)
        for modes in menu:
            a=header(layout,modes,crc,codec)+nodus.payload(data[:cuts[0]]+b''.join(bank[i][m] for i,m in enumerate(modes))+data[cuts[-1]:],codec)
            if mixed.better(a,best):assert decompress(a)==data;best=a
            hashes[(modes,codec)]=hashlib.sha256(a).hexdigest();coverage+=1
    return best,{'seconds':time.perf_counter()-start,'coverage':coverage},hashes


def mode(a):
    if not a.startswith(MAGIC):return 'raw fallback'
    names={0:('raw','delta1','delta4','delta2'),1:('raw','word-delta-shuffle','word-delta2-shuffle','word-shuffle'),2:('raw','horizontal','temporal','spatiotemporal')}[a[4]]
    return '+'.join(names[(a[5]>>s)&3] for s in (4,2,0))+'/'+nodus.BACKENDS[a[6]]


def main():
    p=argparse.ArgumentParser();p.add_argument('action',choices=['compress','decompress']);p.add_argument('source',type=Path);p.add_argument('destination',type=Path);p.add_argument('--geometry',nargs=2,type=int);p.add_argument('--slots',type=int,default=2);p.add_argument('--stage',type=int,default=16);p.add_argument('--doubling',action='store_true');p.add_argument('--late',action='store_true');p.add_argument('--portfolio',action='store_true',help='direct reference over all six residual encoders')
    p.add_argument('--schedule', choices=('phase', 'aligned', 'move'), default='phase',
                   help='phase is the default. aligned and move run the full streaming menu with two slots')
    a=p.parse_args()
    if a.schedule != 'phase' and (a.portfolio or a.action != 'compress'):
        p.error('block schedules apply only to compression without --portfolio')
    x=a.source.read_bytes()
    if a.action=='compress':
        if a.portfolio:out,stats,_=direct(x,a.geometry,range(6))
        else:
            try:
                out,stats,_=search(x,a.slots,not a.late,not a.doubling,a.geometry,a.stage,
                                   schedule=a.schedule)
            except ValueError as exc:
                p.error(str(exc))
        print(mode(out),len(x),len(out),stats)
    else:out=decompress(x)
    with a.destination.open('xb') as f:f.write(out)

if __name__=='__main__':main()
