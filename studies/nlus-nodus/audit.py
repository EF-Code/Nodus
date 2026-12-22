"""Independent shortest-path and partition checks. No files are changed in either repo."""
import json
from fractions import Fraction
from heapq import heappop, heappush
from itertools import combinations
from math import inf
from random import Random
from compare import inputs, s
import cost_search
from weighted_phase import path_budget


def sum_plan(profile, slots):
    """Exact minimum forward work among common depth cuts. O((k+1)n^2)."""
    if slots < 0 or any(a not in (1, 2) or c <= 0 for a, c in profile):
        raise ValueError('positive costs, unary/binary arities and nonnegative slots required')
    n = len(profile)
    cost, mass = [0], [1]
    for a, c in profile:
        cost.append(cost[-1]+c)
        mass.append(mass[-1]*a)
    prev = [0]+[inf]*n
    cuts = []
    if not n:
        return 0, []
    best = inf
    for j in range(1, min(n, slots+1)+1):
        row = [inf]*(n+1)
        split = [0]*(n+1)
        for i in range(j, n+1):
            row[i], split[i] = min((prev[d]+(cost[i]-cost[d])*mass[i], d)
                                   for d in range(j-1, i))
        cuts.append(split)
        if row[n] < best:
            best, count = row[n], j
        prev = row
    ends = []
    i = n
    for split in reversed(cuts[:count]):
        ends.append(i)
        i = split[i]
    return best, ends[::-1]


def costs(profile, ends):
    out = []
    width = 1
    total = 0
    for i, (a, c) in enumerate(profile, 1):
        width *= a
        total += c
        if i in ends:
            out.append(width*total)
            total = 0
    return out


def greedy(profile, cap):
    ends = []
    width = 1
    distance = 0
    for i, (a, c) in enumerate(profile):
        width *= a
        if (distance+c)*width > cap:
            ends.append(i)
            distance = 0
        if c*width > cap:
            raise ValueError('atomic edge cannot fit')
        distance += c
    return ends+[len(profile)]


def profiles():
    rows = []
    for r, data in inputs():
        layout = s.detect(data, r['geometry'])
        for unit in (True, False):
            profile = [(a, 1 if unit else c) for a, c in cost_search.profile(layout, True)]
            cap = path_budget(profile, 2)
            early = greedy(profile, cap)
            best, ends = sum_plan(profile, 2)
            seg = costs(profile, ends)
            lengths = [3+max(1, (len(data[i:j])+s.CHUNK-1)//s.CHUNK)
                       for i, j in zip(layout.cuts(), layout.cuts()[1:])]
            block_ends = [lengths[0], sum(lengths[:2]), sum(lengths)+1]
            assert best == sum(seg) == sum(costs(profile, block_ends))
            fwd = sum(costs(profile, early))
            if unit:
                assert fwd == r['runs']['stream-known-2']['steps']
            rows.append(dict(name=r['name'], unit=unit, budget=cap, greedy_ends=early,
                             greedy_work=fwd, sum_ends=ends, sum_work=best, sum_bottleneck=max(seg)))
    return rows


def family(k, b, t):
    # Heavy unary steps can also be expanded to chains of unit steps.
    assert t > b >= 1 and k >= 1
    width = 2**b
    profile = []
    cheap = []
    for i in range(1, k+1):
        profile.append((1, t*width**(k-i)-b))
        cheap.append(len(profile))
        profile.extend([(2, 1)]*b)
    profile.append((1, t))
    cheap.append(len(profile))
    cap = path_budget(profile, k)
    work = sum(costs(profile, greedy(profile, cap)))
    best, ends = sum_plan(profile, k)
    early = sum(costs(profile, cheap))
    assert cap == t*width**k and work == (k+1)*cap
    assert early == cap + k*(cap//width) + b*width**k-b
    assert cap <= best <= early
    return dict(k=k, b=b, t=t, cap=cap, greedy=work, shifted=early, best=best, ratio=work/best)


def trees(n):
    if n == 1:
        yield ()
    else:
        for t in trees(n-1):
            yield (t,)
        for j in range(1, (n-1)//2+1):
            for a in trees(j):
                for b in trees(n-1-j):
                    if 2*j < n-1 or a <= b:
                        yield a, b


def flatten(t):
    nodes = []
    def visit(t):
        i = len(nodes)
        nodes.append([])
        for child in t:
            nodes[i].append(visit(child))
        return i
    visit(t)
    return nodes


def exact(nodes, charge, slots):
    """Dijkstra over every active position, saved set and visited leaf mask."""
    start = (0, 0, 0)
    queue = [(0, start)]
    dist = {start: 0}
    result = {}
    while queue:
        work, state = heappop(queue)
        if dist[state] != work:
            continue
        v, saved, seen = state
        result.setdefault(seen, work)
        moves = [(0, saved, seen, 0)]
        if v and saved.bit_count() < slots:
            moves.append((v, saved | (1 << v), seen, 0))
        bits = saved
        while bits:
            bit = bits & -bits
            bits -= bit
            moves.append((bit.bit_length()-1, saved, seen, 0))
            moves.append((v, saved ^ bit, seen, 0))
        for u in nodes[v]:
            moves.append((u, saved, seen if nodes[u] else seen | (1 << u), charge[u]))
        for x, y, z, add in moves:
            nxt = (x, y, z)
            if work+add < dist.get(nxt, inf):
                dist[nxt] = work+add
                heappush(queue, (work+add, nxt))
    return result


def brute(route, slots):
    answers = []
    for j in range(min(len(route), slots+1)):
        for cuts in combinations(range(1, len(route)), j):
            ends = (0,)+cuts+(len(route),)
            answers.append(max(sum(e for e, m in route[l:r])/route[r-1][1]
                               for l,r in zip(ends, ends[1:])))
    return min(answers)


def lower_audit():
    rng = Random(43)
    counts = dict(shapes=0, runs=0, masks=0, thresholds=0, tight=0)
    for n in range(2, 10):
        for tree in trees(n):
            nodes = flatten(tree)
            counts['shapes'] += 1
            for kind in ('unit', 'symmetric', 'asymmetric'):
                charge, paths = [0]*n, [()]*n
                mass = [Fraction(1)]*n
                for v, cs in enumerate(nodes):
                    first = Fraction(1, 2) if kind != 'asymmetric' else Fraction(rng.randint(1, 8), 10)
                    common = rng.randint(1, 40)
                    for i, u in enumerate(cs):
                        charge[u] = (1 if kind == 'unit' else common if kind == 'symmetric'
                                     else rng.randint(1, 40))
                        mass[u] = mass[v]*(1 if len(cs) == 1 else (1-first if i else first))
                        paths[u] = paths[v]+((charge[u], mass[u]),)
                for slots in range(3):
                    counts['runs'] += 1
                    scores = {v: brute(paths[v], slots) for v, cs in enumerate(nodes) if not cs}
                    for mask, optimum in exact(nodes, charge, slots).items():
                        if not mask:
                            continue
                        counts['masks'] += 1
                        seen = [v for v in scores if (1 << v) & mask]
                        for b in {scores[v] for v in seen}:
                            lower = b*sum(mass[v] for v in seen if scores[v] >= b)
                            if lower > optimum:
                                raise AssertionError((nodes, paths, slots, mask, optimum, lower))
                            counts['thresholds'] += 1
                            counts['tight'] += int(lower == optimum)
    return counts


def dp_check():
    rng = Random(44)
    for _ in range(400):
        n = rng.randint(1, 10)
        p = [(rng.randint(1,2), rng.randint(1,100)) for i in range(n)]
        k = rng.randrange(4)
        values = [costs(p, cuts+(n,)) for j in range(min(n, k+1))
                  for cuts in combinations(range(1,n), j)]
        assert min(map(sum, values)) == sum_plan(p,k)[0]
        assert min(map(max, values)) == path_budget(p,k)
    return 400


if __name__ == '__main__':
    if not __debug__:
        raise ValueError('checks require assertions enabled')
    print(json.dumps(dict(profiles=profiles(), partitions=dp_check(),
                          examples=[family(k,b,2**b) for k in (1,2,3) for b in (3,6,10)],
                          audit=lower_audit()), indent=2))
