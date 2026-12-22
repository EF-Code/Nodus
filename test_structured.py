import unittest,random,struct,zlib
import structured as s

def wav(samples,ch):
    data=bytes(samples);fmt=struct.pack('<HHIIHH',1,ch,16000,32000*ch,2*ch,16)
    body=b'WAVEfmt '+struct.pack('<I',len(fmt))+fmt+b'data'+struct.pack('<I',len(data))+data
    return b'RIFF'+struct.pack('<I',len(body))+body

class StructuredTests(unittest.TestCase):
    def test_transforms(self):
        rng=random.Random(79)
        for kind,g,data in [('generic',None,rng.randbytes(71)),('wav',None,wav(rng.randbytes(80),2)),('video',(4,6),rng.randbytes(4*6*3//2*6))]:
            layout=s.detect(data,g);cuts=layout.cuts()
            for i in range(s.N):
                b=data[cuts[i]:cuts[i+1]]
                for m in range(4):
                    encoded=s.transform(b,m,layout);self.assertEqual(len(encoded),len(b));self.assertEqual(s.transform(encoded,m,layout,True),b)
    def test_full_menu(self):
        rng=random.Random(1234)
        for data,g in [(b'',None),(b'a'*200,None),(wav(rng.randbytes(180),1),None),(rng.randbytes(4*6*3//2*9),(4,6))]:
            exact,_,h=s.direct(data,g)
            ref={m:h[(m,2)] for m,c in h}
            for slots in (0,1,2):
                for stream in (False,True):
                    for known in (False,True):
                        a,r,hh=s.search(data,slots,stream,known,g)
                        self.assertEqual(r['coverage'],64);self.assertEqual(hh,ref);self.assertEqual(a,exact);self.assertEqual(s.decompress(a),data)
    def test_corruption(self):
        data=bytes(range(256))*8
        a=s.header(s.detect(data),(0,0,0),zlib.crc32(data))+zlib.compress(data)
        self.assertEqual(s.decompress(a),data)
        with self.assertRaises(ValueError):s.decompress(a,max_size=10)

if __name__=='__main__':unittest.main()
