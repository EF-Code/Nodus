"""Small end-to-end controls independent of the downloaded files."""
import unittest
from random import Random
from compare import METHODS, run, s
from audit import costs, greedy, path_budget, sum_plan
from test_structured import wav


class StudyTests(unittest.TestCase):
    def test_execution(self):
        rng = Random(45)
        for data, g in [(b'', None), (b'a', None), (b'aa', None),
                        (rng.randbytes(49153), None),
                        (wav(rng.randbytes(4*600), 2), None),
                        (rng.randbytes(36*6), (4, 6))]:
            best, _, digests = s.direct(data, g)
            expected = {m: x for (m, _), x in digests.items()}
            for name in METHODS:
                result, _ = run(data, g, name)
                self.assertEqual(list(result['hashes'].items()), list(expected.items()))
                self.assertEqual(result['best'], best)
                self.assertEqual(s.decompress(best), data)

    def test_expanded_profiles(self):
        for k in range(1, 4):
            for b in range(1, 4):
                t = 2**b
                p = []
                for i in range(1,k+1):
                    p.extend([(1,1)]*(t*2**(b*(k-i))-b)+[(2,1)]*b)
                p.extend([(1,1)]*t)
                cap = path_budget(p,k)
                self.assertEqual(cap, t*2**(b*k))
                self.assertEqual(sum(costs(p,greedy(p,cap))), (k+1)*cap)

    def test_comb(self):
        for d in range(2, 12):
            m = d
            gap = 2**(2*d)
            trunk = gap*2**d
            paid = trunk+(m-1)*gap+m*((1+d)*2**d+1)
            for i in range(2, m+1):
                path = [(1,trunk),(2,1)]+[(1,gap),(2,1)]*(i-1)+[(2,1)]*d
                self.assertGreaterEqual(path_budget(path,1), trunk*2**(i-1))
            if d == 10:
                self.assertGreater((m-1)*trunk, 8*paid)

    def test_empty(self):
        self.assertEqual(sum_plan([], 2), (0, []))


if __name__ == '__main__':
    unittest.main()
