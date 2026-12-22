"""Compare phase, aligned and final-use transfer on the same ND03 menu."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
import random
import sys
from time import perf_counter
import zlib

HERE = Path(__file__).resolve().parent
NODUS = Path(os.getenv("NODUS", HERE.parents[1])).resolve()
NLUS = Path(os.getenv("NLUS", HERE.parents[2] / "nlus")).resolve()
sys.path[:0] = [str(NODUS), str(HERE.parents[1]), str(NLUS)]
import mixed
import structured as s
from mixed_control import generate
from nlus_phase import phase
from block_schedule import aligned

METHODS = ('phase', 'aligned', 'move')


def menu_minimum(layout, slots):
    """Minimum codec feed on a four-way block tree, ignoring transfer work.

    Charges the preamble once per root reset. Other feed edges are blocks.
    A constant suffix per terminal is added outside the planner.
    """
    from replay.curve import curve
    cuts = layout.cuts()
    tree = [[]]
    costs = [0]
    parents = [0]
    for i in range(3):
        n = cuts[i+1]-cuts[i]
        if n == 0:
            return None
        new = []
        for p in parents:
            for _ in range(4):
                tree[p].append(len(tree))
                new.append(len(tree))
                tree.append([])
                costs.append(n+(cuts[0] if not i else 0))
        parents = new
    row = curve(tree, costs)
    return row[min(slots, len(row)-1)]+64*(layout.n-cuts[3])


def run(data, geometry, method):
    start = perf_counter()
    layout = s.detect(data, geometry).validate()
    result = {'best': mixed.incumbent(data), 'seen': set(), 'hashes': {}}
    sim = s.Machine(data, layout, 2, result, True)
    if method == 'phase':
        phase(sim, s.path_budget(layout, 2), 2)
    elif method in ('aligned', 'move'):
        aligned(sim, method == 'move')
    else:
        raise ValueError('unknown schedule')
    if s.decompress(result['best']) != data:
        raise AssertionError('round trip')
    elapsed = perf_counter()-start
    stats = {k: getattr(sim, k) for k in ('steps','transforms','encodes','verified',
              'feed_bytes','copies','copy_bytes','peak_visible','copy_seconds','codec_seconds')}
    if stats['encodes'] != 64 or len(result['seen']) != 64:
        raise AssertionError('coverage')
    return result, dict(seconds=elapsed, **stats)


def inputs():
    for row in json.loads((NODUS/'structured_results.json').read_text())['rows']:
        name = row['name']
        if name == 'mixed-control':
            data = generate(1)
        elif name == 'GPL-3.txt':
            data = Path('/usr/share/common-licenses/GPL-3').read_bytes()
        else:
            data = (NODUS/'media'/name).read_bytes()
        if hashlib.sha256(data).hexdigest() != row['sha256']:
            raise ValueError('fixture mismatch '+name)
        yield row, data


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('log', type=Path)
    parser.add_argument('--repeats', type=int, default=5)
    args = parser.parse_args()
    rng = random.Random(4301)
    if args.repeats < 1 or not __debug__:
        raise ValueError('use normal Python with positive repetitions')
    with args.log.open('x') as log:
        meta = dict(repeats=args.repeats, python=platform.python_version(),
                    zlib=zlib.ZLIB_RUNTIME_VERSION, numpy=s.np.__version__,
                    system=platform.platform(), seed=4301)
        print(json.dumps(meta), file=log, flush=True)
        for row, data in inputs():
            name, g = row['name'], row['geometry']
            winner, _, direct = s.direct(data, g)
            ref = {m: digest for (m, codec), digest in direct.items()}
            digest = hashlib.sha256(json.dumps(list(ref.items())).encode()).hexdigest()
            if len(winner) != row['deflate_bytes'] or s.decompress(winner) != data:
                raise AssertionError('reference failure')
            minimum = menu_minimum(s.detect(data, g), 2)
            runs = []
            for i in range(args.repeats):
                trial = {}
                for method in rng.sample(METHODS, len(METHODS)):
                    result, stats = run(data, g, method)
                    if (result['best'] != winner or result['hashes'] != ref
                            or list(result['hashes']) != list(ref)):
                        raise AssertionError('archive, digest table or order changed')
                    if method == 'phase':
                        for key in ('transforms','steps','feed_bytes','copies'):
                            if stats[key] != row['runs']['stream-known-2'][key]:
                                raise AssertionError('historical counter mismatch')
                    elif (stats['feed_bytes'] != minimum or stats['transforms'] != 84
                          or stats['copies'] != (60 if method == 'move' else 80)):
                        raise AssertionError('predicted work mismatch')
                    trial[method] = stats
                runs.append(trial)
            record = dict(name=name, sha256=row['sha256'], original=len(data),
                          reference_table_sha256=digest, archive_bytes=len(winner),
                          block_tree_feed_minimum=minimum, runs=runs)
            print(json.dumps(record), file=log, flush=True)
            print(name, minimum, len(winner), flush=True)


if __name__ == '__main__':
    main()
