"""ND02: joint search over predictors on three blocks and one shared encoder.

Unlike independent per-block encoding, a single residual stream preserves
cross-boundary compression. Choices of predictors can interact through it.
"""
from dataclasses import dataclass
from itertools import product
import time
import zlib
import argparse
from pathlib import Path

import numpy as np
import nodus
from nlus_phase import phase

MAGIC = b'ND02'
MODELS = ((0,0),(2,0),(2,3),(4,0)) # identity, delta 1, delta 4, delta-of-delta 1
MODE_NAMES = ('raw','delta1','delta4','delta2')
ENCODERS = (0,1,2,5) # raw, zero-tail, deflate, zstd
BLOCKS = 3
CHUNK = 16384


def boundaries(n):
    return [i*n//BLOCKS for i in range(BLOCKS+1)]


def fast_transform(data, model, start=0, end=None):
    f,s = MODELS[model]
    p = nodus.STRIDES[s]
    if end is None: end=len(data)
    if not f: return data[start:end]
    a = np.frombuffer(data,dtype=np.uint8)
    out = a[start:end].copy()
    lo=max(start,p)
    if lo<end:
        out[lo-start:]-=a[lo-p:end-p]
    if f==4:
        lo=max(start,2*p)
        if lo<end:
            out[lo-start:]-=a[lo-p:end-p]
            out[lo-start:]+=a[lo-2*p:end-2*p]
    return out.tobytes()


def fast_inverse(data, model):
    f,s = MODELS[model]
    if not f: return data
    p = nodus.STRIDES[s]
    a = np.frombuffer(data,dtype=np.uint8).copy()
    for off in range(p):
        seq=a[off::p]
        if f==4 and len(seq)>1:
            # first difference at index 1 is measured against x[0].
            seq[1:]=np.cumsum(seq[1:],dtype=np.uint8)
        seq[:]=np.cumsum(seq,dtype=np.uint8)
    return a.tobytes()


def archive(n, modes, codec, residual, crc):
    if len(modes)!=BLOCKS: raise ValueError('invalid mode count')
    mode=codec
    for m in modes: mode=mode*4+m
    return MAGIC+bytes([mode])+nodus.varint(n)+crc.to_bytes(4,'big')+nodus.payload(residual,ENCODERS[codec])


def decompress(a, max_size=nodus.MAX_SIZE):
    if a.startswith(nodus.MAGIC): return nodus.decompress(a,max_size)
    if len(a)<10 or a[:4]!=MAGIC: raise ValueError('invalid archive')
    mode=a[4]
    codec=mode>>6
    modes=((mode>>4)&3,(mode>>2)&3,mode&3)
    n,pos=nodus.read_varint(a,5)
    if n>max_size or pos+4>len(a): raise ValueError('invalid output length')
    crc=int.from_bytes(a[pos:pos+4],'big')
    residual=nodus.unpayload(a[pos+4:],ENCODERS[codec],n)
    cuts=boundaries(n)
    out=b''.join(fast_inverse(residual[cuts[i]:cuts[i+1]],mode) for i,mode in enumerate(modes))
    if zlib.crc32(out)!=crc: raise ValueError('checksum mismatch')
    return out


def better(a,b):
    return (len(a),a)<(len(b),b)


def incumbent(data):
    return nodus.archive(len(data),0,0,0,data,zlib.crc32(data))


@dataclass
class State:
    choices: str=''
    block: int=0
    offset: int=0
    residual: tuple=()
    residual_size: int=0
    done: bool=False


class Machine:
    def __init__(self,data,slots,result):
        self.data=data
        self.crc=zlib.crc32(data)
        cuts=boundaries(len(data))
        self.blocks=[data[cuts[i]:cuts[i+1]] for i in range(BLOCKS)]
        self.saved=[None]*slots
        self.state=State()
        self.result=result
        self.steps=self.chunks=self.encodes=self.verified=self.copied=self.peak=0

    def accepted(self): return False

    def arity(self):
        s=self.state
        if s.done: return 0
        if s.block<BLOCKS:
            return 2 if len(s.choices)<2*(s.block+1) else 1
        return 2 if len(s.choices)<2*(BLOCKS+1) else 1

    def step(self,direction):
        self.steps+=1
        s=self.state
        if self.arity()==2:
            s.choices+=str(direction)
        elif s.block<BLOCKS:
            x=self.blocks[s.block]
            m=int(s.choices[2*s.block:2*s.block+2],2)
            end=min(len(x),s.offset+CHUNK)
            s.residual+=(fast_transform(x,m,s.offset,end),)
            s.residual_size+=end-s.offset
            self.chunks+=1
            s.offset=end
            if end==len(x):
                s.block+=1
                s.offset=0
        else:
            codec=int(s.choices[-2:],2)
            modes=tuple(int(s.choices[2*i:2*i+2],2) for i in range(BLOCKS))
            self.encodes+=1
            a=archive(len(self.data),modes,codec,b''.join(s.residual),self.crc)
            self.result['seen'].add((modes,codec))
            if better(a,self.result['best']):
                if decompress(a)!=self.data: raise AssertionError('invalid incumbent')
                self.verified+=1
                self.result['best']=a
            s.done=True

    def save(self,slot):
        assert self.saved[slot] is None
        self.saved[slot]=State(**vars(self.state))
        self.copied+=self.state.residual_size
        self.peak=max(self.peak,sum(s.residual_size for s in self.saved if s))

    def drop(self,slot): self.saved[slot]=None

    def restart(self,band):
        if band==0: self.state=State()
        else:
            s=self.saved[band-1]
            self.state=State(**vars(s))
            self.copied+=s.residual_size


def search(data,slots=2,max_stage=16):
    if len(data)>nodus.MAX_SIZE or not 0<=slots<=8 or not 0<=max_stage<=24:
        raise ValueError('invalid input or budget')
    result={'best':incumbent(data),'seen':set()}
    counters=dict(steps=0,chunks=0,encodes=0,verified=0,copied=0,peak=0)
    total=4**(BLOCKS+1)
    history=[]
    start=time.perf_counter()
    for stage in range(max_stage+1):
        sim=Machine(data,slots,result)
        phase(sim,1<<stage,slots)
        for key in counters:
            val=getattr(sim,key)
            counters[key]=max(counters[key],val) if key=='peak' else counters[key]+val
        history.append([stage,len(result['best']),len(result['seen']),counters['steps']])
        if len(result['seen'])==total: break
    best=result['best']
    if decompress(best)!=data: raise AssertionError('invalid final archive')
    counters.update(stage=stage,coverage=len(result['seen']),total=total,seconds=time.perf_counter()-start,history=history)
    return best,counters


def direct(data,uniform=False,greedy=False):
    """Same format and menu; each block transform computed once (unrestricted storage)."""
    start=time.perf_counter()
    cuts=boundaries(len(data))
    crc=zlib.crc32(data)
    bank=[[fast_transform(data[cuts[i]:cuts[i+1]],m) for m in range(4)] for i in range(BLOCKS)]
    best=incumbent(data)
    cnt=0
    if greedy:
        configs=[tuple(min(range(4),key=lambda m:len(nodus.payload(bank[i][m],ENCODERS[b]))) for i in range(BLOCKS)) for b in range(4)]
        menu=zip(configs,range(4))
    else:
        configs=[(m,)*BLOCKS for m in range(4)] if uniform else product(range(4),repeat=BLOCKS)
        menu=((m,b) for m in configs for b in range(4))
    for modes,b in menu:
        cnt+=1
        a=archive(len(data),modes,b,b''.join(bank[i][m] for i,m in enumerate(modes)),crc)
        if better(a,best):
            assert decompress(a)==data
            best=a
    return best,{'seconds':time.perf_counter()-start,'coverage':cnt}


def mode(a):
    if a.startswith(nodus.MAGIC): return 'ND01/raw'
    m=a[4]
    return '+'.join(MODE_NAMES[(m>>shift)&3] for shift in [4,2,0])+'/'+nodus.BACKENDS[ENCODERS[m>>6]]


def main():
    p=argparse.ArgumentParser()
    p.add_argument('action',choices=['compress','decompress'])
    p.add_argument('source',type=Path)
    p.add_argument('destination',type=Path)
    p.add_argument('--slots',type=int,default=2)
    p.add_argument('--stage',type=int,default=16)
    args=p.parse_args()
    data=args.source.read_bytes()
    if args.action=='compress':
        out,stats=search(data,args.slots,args.stage)
        print(mode(out),len(data),len(out),stats)
    else: out=decompress(data)
    with args.destination.open('xb') as f: f.write(out)


if __name__=='__main__':main()
