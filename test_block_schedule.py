"""ND03 CLI and API controls for the two fixed-depth schedulers."""
import json
from pathlib import Path
from random import Random
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

import structured as s
from test_structured import wav


class BlockScheduleTests(unittest.TestCase):
    def test_menu(self):
        rng = Random(43)
        for data, geometry in [(b'', None), (b'a', None), (b'ab', None),
                               (rng.randbytes(s.CHUNK*3+1), None),
                               (wav(rng.randbytes(4096), 2), None),
                               (rng.randbytes(36*6), (4, 6))]:
            best, _, reference = s.direct(data, geometry)
            targets = [(m, digest) for (m, _), digest in reference.items()]
            for schedule, copies in [('aligned', 80), ('move', 60)]:
                with self.subTest(size=len(data), schedule=schedule):
                    archive, stats, hashes = s.search(data, geometry=geometry, schedule=schedule)
                    self.assertEqual(list(hashes.items()), targets)
                    self.assertEqual(best, archive)
                    self.assertEqual(s.decompress(archive), data)
                    self.assertEqual(stats['copies'], copies)
                    self.assertEqual(stats['transforms'], 84)
                    self.assertEqual(stats['encodes'], 64)
                    self.assertEqual(stats['coverage'], 64)

    def test_stage_and_compatibility(self):
        data = bytes(range(250))*2
        for schedule in ('aligned', 'move'):
            for kwargs in (dict(slots=1), dict(known=False), dict(stream=False),
                           dict(max_stage=8)):
                with self.assertRaises(ValueError):
                    s.search(data, schedule=schedule, **kwargs)
            _, stats, _ = s.search(data, slots=3, max_stage=9, schedule=schedule)
            self.assertEqual(stats['budget'], 320)
            self.assertEqual(stats['steps'], 400)
        with self.assertRaises(ValueError):
            s.search(data, schedule='undefined')
        # The existing default still allows partial search.
        self.assertLess(s.search(data, max_stage=1)[1]['coverage'], 64)

    def test_cli(self):
        script = Path(s.__file__).resolve()
        with TemporaryDirectory() as tmp:
            source = Path(tmp)/'sample'
            target = Path(tmp)/'out.nd'
            source.write_bytes(bytes(range(256))*5)
            cmd = [sys.executable, str(script), 'compress', str(source), str(target)]
            for args in (['--schedule', 'aligned', '--stage', '1'],
                         ['--schedule', 'move', '--portfolio']):
                run = subprocess.run(cmd+args, capture_output=True)
                self.assertEqual(run.returncode, 2)
                self.assertFalse(target.exists())
            for schedule in ('aligned', 'move'):
                subprocess.run(cmd+['--schedule', schedule], capture_output=True, check=True)
                self.assertEqual(s.decompress(target.read_bytes()), source.read_bytes())
                target.unlink()

    def test_archived_counters(self):
        study = Path(__file__).resolve().parent/'studies'/'nlus-nodus'
        meta, *rows = map(json.loads, (study/'results.jsonl').read_text().splitlines())
        profiles = json.loads((study/'audit.json').read_text())['profiles']
        unit = {p['name']: p for p in profiles if p['unit']}
        self.assertEqual((len(rows), meta['repeats']), (7, 5))
        self.assertEqual({r['name'] for r in rows}, set(unit))
        for row in rows:
            self.assertEqual(len(row['runs']), meta['repeats'])
            p = unit[row['name']]
            for trial in row['runs']:
                self.assertEqual(trial['phase']['steps'], p['greedy_work'])
                for method in ('aligned', 'move'):
                    self.assertEqual(trial[method]['steps'], p['sum_work'])
                    self.assertEqual(trial[method]['feed_bytes'], row['block_tree_feed_minimum'])


if __name__ == '__main__':
    unittest.main()
