import random
import unittest
import zlib
import nodus

class Tests(unittest.TestCase):
    def test_modes(self):
        rng=random.Random(17)
        for data in (b'',b'x',b'abc'*30,rng.randbytes(257),bytes(range(256))*3):
            for f in range(len(nodus.FAMILIES)):
                for s in range(8 if f else 1):
                    residual=nodus.transform(data,f,s,0,len(data))
                    self.assertEqual(nodus.inverse(residual,f,s),data)
                    for b in range(6 if nodus.zstd else 5):
                        a=nodus.archive(len(data),f,s,b,residual,zlib.crc32(data))
                        self.assertEqual(nodus.decompress(a),data)
    def test_search(self):
        for data in (b'',b'a'*123,bytes(range(90))):
            expected,_=nodus.exhaustive(data)
            for slots in range(3):
                actual,stats=nodus.compress(data,slots,16)
                self.assertEqual(actual,expected)
                self.assertEqual(stats['coverage'],stats['total'])
                self.assertEqual(nodus.decompress(actual),data)
    def test_budget_fallback(self):
        x=b'research' * 32
        a,stats=nodus.compress(x,0,0)
        self.assertEqual(nodus.decompress(a),x)
        self.assertLess(stats['coverage'],stats['total'])
    def test_corruption(self):
        x=b'abc'
        a=nodus.archive(len(x),0,0,0,x,zlib.crc32(x))
        with self.assertRaises(ValueError): nodus.decompress(a[:-1])
        with self.assertRaises(ValueError): nodus.decompress(a[:-1]+b'X')
        with self.assertRaises(ValueError): nodus.decompress(a,max_size=2)
        with self.assertRaises(ValueError): nodus.decompress(b'BAD')

if __name__=='__main__': unittest.main()
