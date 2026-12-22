"""Summarize archived or fresh ND03 measurements. Times are in seconds."""
import argparse
import json
from pathlib import Path
from statistics import median

METHODS = ('phase', 'aligned', 'move')


def totals(rows):
    for name in METHODS:
        total = sum(median(t[name]['seconds'] for t in r['runs']) for r in rows)
        wins = sum(t[name]['seconds'] < t['phase']['seconds']
                   for r in rows for t in r['runs'])
        counts = {k: sum(r['runs'][0][name][k] for r in rows)
                  for k in ('copies', 'feed_bytes', 'transforms', 'steps')}
        print(name, 'sum of medians', round(total, 6),
              'paired wins over phase', wins, 'totals per pass', counts)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('log', nargs='?', type=Path, default=Path(__file__).with_name('results.jsonl'))
    meta, *rows = map(json.loads, parser.parse_args().log.read_text().splitlines())
    public = [r for r in rows if r['name'] != 'mixed-control']
    if len(rows) != 7 or len(public) != 6 or any(len(r['runs']) != meta['repeats'] for r in rows):
        raise ValueError('incomplete trial log')
    print('input, archive bytes, median seconds for', *METHODS)
    for r in rows:
        print(r['name'], r['archive_bytes'],
              *(round(median(t[m]['seconds'] for t in r['runs']), 5) for m in METHODS))
    print('Six public fixtures')
    totals(public)
    print('Including the synthetic control')
    totals(rows)


if __name__ == '__main__':
    main()
