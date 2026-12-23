"""Lossless serialized classifier checkpoint storage: independent byte lanes."""
import argparse, hashlib, json, pathlib, struct, time, zlib, resource
import numpy as np
import zstandard as zstd
import weight_experiment as nd05

MAGIC=b'NP06'
HEAD=struct.Struct('>4sII')
FRAME=struct.Struct('>BI')
MAX=nd05.MAX

def frame(data, level):
    compressed=zstd.ZstdCompressor(level=level).compress(data)
    if len(compressed)<len(data): return FRAME.pack(1,len(compressed))+compressed
    return FRAME.pack(0,len(data))+data

def unframe(archive,off,size):
    mode,n=FRAME.unpack_from(archive,off); off+=FRAME.size
    encoded=archive[off:off+n]
    if len(encoded)!=n or mode not in (0,1):raise ValueError('frame')
    data=zstd.ZstdDecompressor().decompress(encoded,max_output_size=size) if mode else encoded
    if len(data)!=size:raise ValueError('lane length')
    return data,off+n

def descriptors(data):
    end,gs=nd05.parts(data)
    return end,[t for g in gs for t in g]

def lane_layout(ts):
    labels={}
    for a,b,d,w in ts:
        labels[d,w]=labels.get((d,w),0)+(b-a)//w
    return sorted(labels.items())

def compress(data,level=19):
    end,ts=descriptors(data)
    lanes={key:[bytearray() for _ in range(key[1])] for key,n in lane_layout(ts)}
    for a,b,d,w in ts:
        transformed=nd05.transform(data[end+a:end+b],d,w,2)
        n=(b-a)//w
        for i in range(w):lanes[d,w][i].extend(transformed[i*n:(i+1)*n])
    head=HEAD.pack(MAGIC,len(data),zlib.crc32(data))
    # Header length is separately recorded; original header bytes remain unchanged.
    return head+struct.pack('>I',end)+frame(data[:end],level)+b''.join(
        frame(bytes(lane),level) for key,_ in lane_layout(ts) for lane in lanes[key])

def decompress(archive):
    magic,n,crc=HEAD.unpack_from(archive)
    end=struct.unpack_from('>I',archive,HEAD.size)[0]
    if magic!=MAGIC or not 8<end<=n<=MAX:raise ValueError('header')
    header,off=unframe(archive,HEAD.size+4,end)
    _,ts=descriptors(header+bytes(n-end))
    banks={}
    for key,sz in lane_layout(ts):
        chunks=[]
        for _ in range(key[1]):
            lane,off=unframe(archive,off,sz)
            chunks.append(lane)
        banks[key]=chunks
    if off!=len(archive):raise ValueError('length')
    cursors={key:0 for key in banks}
    out=bytearray(header)
    for a,b,d,w in ts:
        key=(d,w);start=cursors[key];sz=(b-a)//w
        transformed=b''.join(x[start:start+sz] for x in banks[key])
        out.extend(nd05.transform(transformed,d,w,2,True))
        cursors[key]+=sz
    if len(out)!=n or zlib.crc32(out)!=crc:raise ValueError('checksum')
    return bytes(out)

def bench(path):
    data=path.read_bytes();out={}
    for level in (3,19):
        name='np06-zstd'+str(level);rows=[]
        for _ in range(3):
            start=time.perf_counter();a=compress(data,level);enc=time.perf_counter()-start
            start=time.perf_counter();y=decompress(a);dec=time.perf_counter()-start
            assert y==data
            rows.append(dict(bytes=len(a),seconds=enc,decode_seconds=dec))
        out[name]=rows
    result=nd05.benchmark(path)
    try:
        from zipnn import ZipNN
        for method in ('AUTO','ZSTD'):
            rows=[]
            for _ in range(3):
                z=ZipNN(bytearray_dtype='float32',input_format='byte',method=method)
                start=time.perf_counter();a=z.compress(data);enc=time.perf_counter()-start
                start=time.perf_counter();y=z.decompress(a);dec=time.perf_counter()-start
                assert bytes(y)==data
                rows.append(dict(bytes=len(a),seconds=enc,decode_seconds=dec))
            out['zipnn-'+method]=rows
    except Exception as exc:out['zipnn_error']=f'{type(exc).__name__}: {exc}'
    return dict(name=path.name,sha256=hashlib.sha256(data).hexdigest(),bytes=len(data),lanes=out,nd05=result,rss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)
def main():
    p=argparse.ArgumentParser();p.add_argument('action',choices=['compress','decompress','benchmark']);p.add_argument('source',type=pathlib.Path);p.add_argument('destination',nargs='?',type=pathlib.Path);p.add_argument('--level',type=int,choices=(3,19),default=19);a=p.parse_args()
    if a.action=='benchmark':print(json.dumps(bench(a.source),indent=2));return
    x=a.source.read_bytes();y=compress(x,a.level) if a.action=='compress' else decompress(x)
    with a.destination.open('xb') as f:f.write(y)
if __name__=='__main__':main()
