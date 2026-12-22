import random
import unittest
import zlib
import mixed
import nodus

class Tests(unittest.TestCase):
    def test_predictors(self):
        rng=random.Random(44)
        for size in (0,1,2,3,4,9,55,300,17000):
            data=rng.randbytes(size)
            for m,(f,s) in enumerate(mixed.MODELS):
                r=mixed.fast_transform(data,m)
                self.assertEqual(r,nodus.transform(data,f,s,0,len(data)))
                split=size//2
                self.assertEqual(r,mixed.fast_transform(data,m,0,split)+mixed.fast_transform(data,m,split,size))
                self.assertEqual(mixed.fast_inverse(r,m),data)
    def test_search(self):
        for data in (b'',b'hello'*20,bytes(range(256))*3):
            exact,_=mixed.direct(data)
            for k in (0,1,2):
                a,stats=mixed.search(data,k)
                self.assertEqual(a,exact)
                self.assertEqual(stats['coverage'],256)
                self.assertEqual(mixed.decompress(a),data)
    def test_formats(self):
        x=b'abcdef'*500
        a=mixed.incumbent(x)
        self.assertEqual(mixed.decompress(a),x)
        r=x
        x2=mixed.archive(len(x),(0,0,0),0,r,zlib.crc32(x))
        self.assertEqual(mixed.decompress(x2),x)
        with self.assertRaises(ValueError): mixed.decompress(x2[:-1]+b'X')
        with self.assertRaises(ValueError): mixed.decompress(x2,max_size=1)
        self.assertEqual(mixed.decompress(mixed.search(x,0,0)[0]),x)

if __name__=='__main__':unittest.main()
