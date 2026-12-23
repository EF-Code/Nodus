"""Experimental ND04 raw-raster spatial/color predictor, with NLUS search.

Inputs are interleaved 8-bit grayscale, RGB or RGBA pixel bytes, not PNG/JPEG
files. This standalone experimental archive stores dimensions and CRC-32.
Run the benchmark before drawing any compression-performance conclusions.
"""
import argparse
import bz2
from dataclasses import dataclass
import gzip
import hashlib
import io
from itertools import product
import json
import lzma
from pathlib import Path
import struct
import sys
import sysconfig
import time
import zlib

import numpy as np
import zstandard as zstd

import mixed
import nodus
import structured
from nlus_phase import phase

MAGIC = b'ND04'
HEADER = struct.Struct('>4sIIBBBI')
MODES = ('identity', 'horizontal', 'vertical', 'gradient')
BASE = 4


@dataclass(frozen=True)
class Raster:
    width: int
    height: int
    channels: int

    @property
    def size(self):
        return self.width * self.height * self.channels

    def validate(self):
        if (not 1 <= self.width <= 8192 or not 1 <= self.height <= 8192
                or self.channels not in (1, 3, 4) or self.size > nodus.MAX_SIZE):
            raise ValueError('unsupported raster geometry')
        return self

    def cuts(self):
        return tuple(i * self.height // 3 for i in range(4))

    def array(self, data):
        if len(data) != self.size:
            raise ValueError('raster byte count does not match geometry')
        return np.frombuffer(data, dtype=np.uint8).reshape(
            self.height, self.width, self.channels)


def color(a, green, inverse=False):
    """Reversible green-centered channel difference; alpha is unchanged."""
    if not green:
        return a
    if a.shape[2] not in (3, 4):
        raise ValueError('green decorrelation requires RGB or RGBA')
    out = a.copy()
    if inverse:
        out[:, :, 0] += out[:, :, 1]
        out[:, :, 2] += out[:, :, 1]
    else:
        out[:, :, 0] -= out[:, :, 1]
        out[:, :, 2] -= out[:, :, 1]
    return out


def spatial(a, mode, inverse=False):
    """Row, column or separable two-dimensional modular differences.

    Boundaries reset independently in each row-aligned block.
    The combined gradient is a linear separable filter, not Paeth/median.
    """
    if mode not in range(BASE):
        raise ValueError('unknown predictor')
    if mode == 0 or not a.size:
        return a
    out = a.copy()
    if inverse:
        if mode in (2, 3):
            out = np.cumsum(out, axis=0, dtype=np.uint8)
        if mode in (1, 3):
            out = np.cumsum(out, axis=1, dtype=np.uint8)
    else:
        if mode in (1, 3):
            out[:, 1:, :] -= out[:, :-1, :]
        if mode in (2, 3):
            out[1:, :, :] -= out[:-1, :, :]
    return out


def header(layout, green, modes, crc):
    packed = 0
    for mode in modes:
        packed = packed * BASE + mode
    return HEADER.pack(MAGIC, layout.width, layout.height, layout.channels,
                       int(green), packed, crc)


def decompress(a):
    if not a.startswith(MAGIC):
        return structured.decompress(a)
    if len(a) < HEADER.size:
        raise ValueError('truncated raster header')
    _, w, h, ch, green, packed, crc = HEADER.unpack_from(a)
    layout = Raster(w, h, ch).validate()
    if green not in (0, 1) or packed >= 64:
        raise ValueError('invalid raster predictor map')
    modes = tuple((packed >> shift) & 3 for shift in (4, 2, 0))
    residual = nodus.unpayload(a[HEADER.size:], 2, layout.size)
    decoded = layout.array(residual).copy()
    cuts = layout.cuts()
    for i, m in enumerate(modes):
        start, end = cuts[i:i+2]
        decoded[start:end] = spatial(decoded[start:end], m, inverse=True)
    out = color(decoded, green, inverse=True).tobytes()
    if zlib.crc32(out) != crc:
        raise ValueError('raster checksum mismatch')
    return out


@dataclass
class State:
    codec: object
    output: bytes = b''
    choices: str = ''
    block: int = 0
    done: bool = False

    def copy(self):
        return State(self.codec.copy(), self.output, self.choices, self.block, self.done)


class Machine:
    """Opaque binary choice tree with one block-transform/feed per stage."""
    def __init__(self, data, layout, green, slots):
        self.layout = layout.validate()
        self.data = data
        self.green = green
        self.crc = zlib.crc32(data)
        image = color(layout.array(data), green)
        cuts = layout.cuts()
        self.blocks = [image[cuts[i]:cuts[i+1]] for i in range(3)]
        self.saved = [None] * slots
        self.state = None
        self.best = mixed.incumbent(data)
        self.hashes = {}
        self.transforms = self.feed_bytes = self.steps = self.copies = 0

    def accepted(self):
        return False

    def arity(self):
        s = self.state
        if s.done:
            return 0
        if s.block == 3:
            return 1
        return 2 if len(s.choices) < 2 * (s.block + 1) else 1

    def save(self, slot):
        assert self.saved[slot] is None
        self.saved[slot] = self.state.copy()
        self.copies += 1

    def drop(self, slot):
        self.saved[slot] = None

    def restart(self, band):
        if band == 0:
            self.state = State(zlib.compressobj(6))
        else:
            self.state = self.saved[band - 1].copy()
            self.copies += 1

    def step(self, direction):
        self.steps += 1
        s = self.state
        if self.arity() == 2:
            s.choices += str(direction)
            return
        if s.block < 3:
            residual = spatial(self.blocks[s.block], int(s.choices[-2:], 2)).tobytes()
            self.transforms += 1
            self.feed_bytes += len(residual)
            s.output += s.codec.compress(residual)
            s.block += 1
            return
        modes = tuple(int(s.choices[i:i+2], 2) for i in range(0, 6, 2))
        archive = header(self.layout, self.green, modes, self.crc) + s.output + s.codec.flush()
        digest = hashlib.sha256(archive).hexdigest()
        if self.hashes.setdefault(modes, digest) != digest:
            raise AssertionError('non-deterministic candidate')
        if mixed.better(archive, self.best):
            if decompress(archive) != self.data:
                raise AssertionError('candidate reconstruction mismatch')
            self.best = archive
        s.done = True


def search(data, layout, green=False, slots=2, budget=256):
    start = time.perf_counter()
    machine = Machine(data, layout, green, slots)
    phase(machine, budget, slots)
    if decompress(machine.best) != data:
        raise AssertionError('winner reconstruction mismatch')
    stats = dict(seconds=time.perf_counter()-start, coverage=len(machine.hashes),
                 transforms=machine.transforms, feed_bytes=machine.feed_bytes,
                 copies=machine.copies, steps=machine.steps)
    return machine.best, stats, machine.hashes


def direct(data, layout, green=False):
    """Independent direct control sharing transforms but not codec prefixes."""
    start = time.perf_counter()
    image = color(layout.array(data), green)
    cuts = layout.cuts()
    bank = [[spatial(image[cuts[i]:cuts[i+1]], m).tobytes()
             for m in range(BASE)] for i in range(3)]
    crc = zlib.crc32(data)
    best = mixed.incumbent(data)
    hashes = {}
    uniform = mixed.incumbent(data)
    uniform_mode = None
    for modes in product(range(BASE), repeat=3):
        residual = b''.join(bank[i][m] for i, m in enumerate(modes))
        archive = header(layout, green, modes, crc) + zlib.compress(residual, 6)
        hashes[modes] = hashlib.sha256(archive).hexdigest()
        if len(set(modes)) == 1 and mixed.better(archive, uniform):
            uniform = archive
            uniform_mode = modes[0]
        if mixed.better(archive, best):
            if decompress(archive) != data:
                raise AssertionError('direct candidate reconstruction mismatch')
            best = archive
    if decompress(best) != data:
        raise AssertionError('direct winner reconstruction mismatch')
    if decompress(uniform) != data:
        raise AssertionError('uniform winner reconstruction mismatch')
    return best, dict(seconds=time.perf_counter()-start,coverage=len(hashes),
                      uniform_bytes=len(uniform),uniform_mode=uniform_mode), hashes


def compress(data, layout, color_mode='both'):
    options = {'plain': (False,), 'green': (True,), 'both': (False, True)}[color_mode]
    if layout.channels == 1 and color_mode == 'both':
        options = (False,)
    best = mixed.incumbent(data)
    for green in options:
        archive, stats, _ = search(data, layout, green)
        if stats['coverage'] != 64:
            raise AssertionError('incomplete fixed menu')
        if mixed.better(archive, best):
            best = archive
    return best


def fixtures():
    from PIL import Image
    base = Path(sysconfig.get_paths()['purelib']) / 'matplotlib/mpl-data'
    paths = [base / 'sample_data' / name for name in (
        'Minduka_Present_Blue_Pack.png', 'grace_hopper.jpg', 'logo2.png')]
    paths += [base / 'images' / name for name in (
        'matplotlib_large.png', 'home_large.png', 'qt4_editor_options_large.png')]
    for path in paths:
        with Image.open(path) as image:
            im = image.convert('RGBA' if 'A' in image.getbands() else 'RGB')
            raw = im.tobytes()
            layout = Raster(im.width, im.height, len(im.getbands()))
            out = io.BytesIO()
            im.save(out, 'PNG', optimize=True)
            png = out.getvalue()
            with Image.open(io.BytesIO(png)) as decoded:
                if decoded.mode != im.mode or decoded.tobytes() != raw:
                    raise AssertionError('PNG control reconstruction mismatch')
        yield path.name, raw, layout, len(png)


def selftest():
    rng = np.random.default_rng(523)
    checks = 0
    for w,h,ch in ((1,1,1),(1,2,3),(3,1,4),(5,7,3),(13,10,4)):
        layout = Raster(w,h,ch)
        raw = rng.integers(0,256,layout.size,dtype=np.uint8).tobytes()
        for green in ((False,True) if ch>1 else (False,)):
            image = color(layout.array(raw), green)
            cuts = layout.cuts()
            for modes in product(range(BASE), repeat=3):
                residual = b''.join(spatial(image[cuts[i]:cuts[i+1]], m).tobytes()
                                    for i,m in enumerate(modes))
                candidate = header(layout, green, modes, zlib.crc32(raw)) + zlib.compress(residual, 6)
                if decompress(candidate) != raw:
                    raise AssertionError('edge candidate reconstruction mismatch')
            ref,_,refhash=direct(raw,layout,green)
            archive,stats,hashes=search(raw,layout,green)
            if ref!=archive or refhash!=hashes or stats['coverage']!=64:
                raise AssertionError('edge geometry control mismatch')
            checks += len(hashes)
        if decompress(compress(raw,layout)) != raw:
            raise AssertionError('roundtrip')
    return checks


def benchmark():
    from PIL import __version__ as pillow_version
    checks = selftest()
    rows = []
    for name,raw,layout,png_size in fixtures():
        ref,_,_=structured.direct(raw)
        if structured.decompress(ref)!=raw:
            raise AssertionError('ND03 reconstruction mismatch')
        bases={'png_optimize':png_size}
        for key,encode,decode in (
            ('gzip6',lambda d:gzip.compress(d,6,mtime=0),gzip.decompress),
            ('bzip2_9',bz2.compress,bz2.decompress),
            ('xz1',lambda d:lzma.compress(d,preset=1),lzma.decompress),
            ('zstd3',lambda d:zstd.ZstdCompressor(level=3).compress(d),lambda d:zstd.ZstdDecompressor().decompress(d))):
            a=encode(raw)
            if decode(a)!=raw:
                raise AssertionError((name,key,'baseline mismatch'))
            bases[key]=len(a)
        methods={}
        hashes={}
        for green in (False,True):
            label='green' if green else 'plain'
            reference, refstats, refhash=direct(raw,layout,green)
            best, stats, table=search(raw,layout,green)
            if best!=reference or table!=refhash or len(table)!=64:
                raise AssertionError((name,label,'reference mismatch'))
            methods[label]={'bytes':len(best),'direct_seconds':refstats['seconds'],
                            'uniform_bytes':refstats['uniform_bytes'], 'uniform_mode':refstats['uniform_mode'],
                            'winner_sha256':hashlib.sha256(best).hexdigest(),
                            **stats}
            hashes[label]={''.join(map(str,k)):v for k,v in table.items()}
        best=compress(raw,layout)
        if decompress(best)!=raw or len(best)!=min(x['bytes'] for x in methods.values()):
            raise AssertionError((name,'portfolio mismatch'))
        rows.append(dict(name=name,geometry=vars(layout),size=len(raw),
                         sha256=hashlib.sha256(raw).hexdigest(),nd03=len(ref),
                         baselines=bases,methods=methods,best=len(best),candidate_sha256s=hashes))
    print(json.dumps(dict(python=sys.version,zlib=zlib.ZLIB_RUNTIME_VERSION,
                          numpy=np.__version__,zstandard=zstd.__version__,pillow=pillow_version,
                          selftest_candidate_checks=checks,rows=rows),indent=2))


def webp_control():
    from PIL import Image, features
    if not features.check('webp'):
        raise RuntimeError('Pillow lacks WebP support')
    rows=[]
    for name,raw,layout,png_size in fixtures():
        mode={1:'L',3:'RGB',4:'RGBA'}[layout.channels]
        image=Image.frombytes(mode,(layout.width,layout.height),raw)
        output=io.BytesIO()
        start=time.perf_counter()
        image.save(output,'WEBP',lossless=True,quality=100,method=6,exact=True)
        seconds=time.perf_counter()-start
        with Image.open(io.BytesIO(output.getvalue())) as decoded:
            if decoded.size!=image.size or decoded.convert(mode).tobytes()!=raw:
                raise AssertionError((name,'WebP reconstruction mismatch'))
        rows.append(dict(name=name,webp_lossless_bytes=len(output.getvalue()),seconds=seconds,
                         raw_sha256=hashlib.sha256(raw).hexdigest()))
    print(json.dumps(dict(libwebp=features.version('webp'),rows=rows),indent=2))


def memory_check(name, method):
    import resource
    for fixture, raw, layout, _ in fixtures():
        if fixture != name:
            continue
        if method == 'nd03':
            archive, stats, _ = structured.search(raw)
        elif method == 'both':
            start = time.perf_counter()
            archive = compress(raw, layout)
            stats = dict(seconds=time.perf_counter()-start, coverage=128)
        else:
            archive, stats, _ = search(raw,layout,method=='green')
        if decompress(archive)!=raw:
            raise AssertionError('memory control reconstruction mismatch')
        print(json.dumps(dict(name=name,method=method,bytes=len(archive),
                             rss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,**stats)))
        return
    raise ValueError('unknown fixture')


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    p=parser.add_subparsers(dest='action',required=True)
    p.add_parser('benchmark')
    p.add_parser('selftest')
    p.add_parser('webp-control')
    m=p.add_parser('memory')
    m.add_argument('name')
    m.add_argument('method',choices=('nd03','plain','green','both'))
    c=p.add_parser('compress')
    c.add_argument('source',type=Path)
    c.add_argument('destination',type=Path)
    c.add_argument('--geometry',nargs=3,type=int,required=True,metavar=('WIDTH','HEIGHT','CHANNELS'))
    c.add_argument('--color',choices=('plain','green','both'),default='both')
    d=p.add_parser('decompress')
    d.add_argument('source',type=Path)
    d.add_argument('destination',type=Path)
    args=parser.parse_args()
    if args.action=='benchmark':
        benchmark()
    elif args.action=='selftest':
        print(f'{selftest()} candidate comparisons passed')
    elif args.action=='webp-control':
        webp_control()
    elif args.action=='memory':
        memory_check(args.name,args.method)
    else:
        data=args.source.read_bytes()
        if args.action=='compress':
            out=compress(data,Raster(*args.geometry).validate(),args.color)
        else:
            out=decompress(data)
        with args.destination.open('xb') as f:
            f.write(out)


if __name__=='__main__':
    main()
