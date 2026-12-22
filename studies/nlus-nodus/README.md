# NLUS–Nodus study

**Choosing checkpoints for a known search profile** · Emmanuel Francis · 22 December 2026

The same search can finish sooner with a larger segment threshold. On six public files, aligning checkpoints to completed blocks cut the sum of per-file median times by **11.82%**. The winning archive bytes stayed identical. The compression experiment uses ND03 streaming DEFLATE and a fixed menu of 64 candidates. The proofs are proposals for independent review. This work was AI-assisted and historical priority is open.

| Across six public inputs | Phase | Aligned | Move on last use |
| --- | ---: | ---: | ---: |
| Sum of median times in seconds | 5.606 | 4.943 | 4.979 |
| Codec input bytes per pass | 173,419,312 | 151,741,144 | 151,741,144 |
| Transforms per input | 96 | 84 | 84 |
| Clones per input | 208 | 80 | 60 |

Both alternatives finished sooner than the phase in all 30 paired trials on the public files. The seventh input is a synthetic positive control, reported separately. The final-use transfer removed 20 more clones, with no consistent advantage over ordinary aligned replay.

## Read first

* [Four-page research note](study.pdf) and [source](study.tex)
* [Replay adapter](compare.py), [raw trials](results.jsonl) and [table generator](report.py)
* [Shortest paths, partition solver and sharpness family](audit.py), [audit output](audit.json) and [small controls](test_study.py)

The primary distinction is between choosing the smallest per-segment threshold that covers every path and choosing the schedule that does the least total work. Page 2 uses the occurrence argument from the NLUS replay paper to strengthen the weighted converse. Page 3 shows the worst-case cost of longest-prefix greedy at the least sufficient threshold, even with a known common profile. This compares a particular greedy traversal with optimal full coverage. It is not a lower bound against all online algorithms.

## Reproduce

Run the following from the Nodus repository root. Python 3.10 or newer suffices for the standard-library report. The live experiment used Python 3.12.14, zlib 1.3.2, NumPy 2.3.5 and zstandard 0.25.0. Use normal Python with assertions enabled.

~~~sh
python studies/nlus-nodus/report.py
python -m pip install -r requirements.txt
python -m unittest
python studies/nlus-nodus/test_study.py
~~~

The live comparison uses two snapshots. See [the integrated schedules](../../block_schedule.py) and [the command-line guide](../../README.md#nlusnodus-study). The archived samples were collected with an external adapter on [Nodus cce05c0](https://github.com/EF-Code/Nodus/tree/cce05c0b6ee36a3d2c8be20094b7051bf54e226c) and the replay planner at [NLUS 8169c74](https://github.com/EF-Code/non-deterministic-levin-search/tree/8169c74273df308ebd963f6f67dbb964fcad5b8d). The comparison driver now shares its traversal implementation with the CLI. A fresh one-round check confirmed all seven inputs, candidate tables and deterministic counters. It is excluded from the archived times.

The full run needs the [public media fixtures](../../REAL-FILES.md), FFmpeg, Debian's /usr/share/common-licenses/GPL-3 file and a checkout of NLUS. The commands below use a fresh temporary directory. The driver checks every fixture against the pinned [input hashes](../../structured_results.json). The media and third-party source trees are not bundled.

~~~sh
work="$(mktemp -d)"
git clone -q https://github.com/EF-Code/non-deterministic-levin-search.git "$work/nlus"
git -C "$work/nlus" checkout -q 8169c74273df308ebd963f6f67dbb964fcad5b8d
export NLUS="$work/nlus"
python prepare_corpus.py
python studies/nlus-nodus/audit.py > "$work/audit.json"
diff -u studies/nlus-nodus/audit.json "$work/audit.json"
python studies/nlus-nodus/compare.py "$work/new-results.jsonl" --repeats 5
python studies/nlus-nodus/report.py "$work/new-results.jsonl"
~~~

The driver refuses to overwrite an existing log. To run against the original Nodus baseline, set the NODUS environment variable to an absolute path to a separate checkout of cce05c0 with the same media files. To check the original weighted audit, run [audit_weighted.py](../../audit_weighted.py) from a scratch directory and compare the generated file with [the recorded audit](../../weighted_audit_results.json).

### Rebuild the note

~~~sh
output="$(mktemp -d)"
cp studies/nlus-nodus/study.tex "$output/"
(cd "$output" && export SOURCE_DATE_EPOCH=1797897600 FORCE_SOURCE_DATE=1 &&
    for pass in 1 2; do pdflatex -no-shell-escape -halt-on-error study.tex; done)
~~~

## Experiment controls

All 64 ND03 DEFLATE archives are evaluated in lexicographic order for each run. The direct enumerator supplies one digest per candidate, plus the winning byte string. The checks require an identical ordered digest list, identical winning bytes and exact decompression. This holds for five rounds per method on six public files and one synthetic control. Phase operation counts also match the original archived inputs. The timing comparison uses the known sufficient phase and excludes any doubling runs, reference enumeration and post-run digest-table comparison. It includes initialization, candidate hashing, improvements and final verification. The block cuts are compiled into the two aligned methods. The sum and full-tree optimizers are offline checks, outside the timed loop.

In the aligned method, the first branch runs immediately after saving the active state. Each parent is subsequently restored three times. Move additionally uses the stored object directly for the last child after clearing its slot. This assumes exclusive ownership on that final use and is inappropriate for a reused checkpoint. The experiment does not separate the effects of saving at a different state, avoiding the first restore and changing traversal bookkeeping. The feed-byte minimum concerns the contracted block tree only.

The order of the candidates is unchanged, which matters for early results. The trial did not rerun the historical wall-clock cutoffs. No claim about a particular deadline or average first hit follows from full-coverage times. Future trials should measure verified quality against elapsed time with repeated paired orders, native memory limits, and a simple streaming DFS control.

## Scope of the mass bound

The converse bounds one threshold at a time. It would be incorrect to replace the left side by a sum of every visited leaf's mass times its own path score with a universal constant. A unit-cost example with one slot demonstrates the problem.

Take d at least 2, m=d, L=2^(2d) and D=L times 2^d. Begin with a unary trunk of length D. Along a spine put m consecutive binary forks separated by L unary steps. At each fork a left step leads to a complete binary bush of depth d and a right step continues the spine or finishes at the final leaf. Save the current fork while running the left bush from that fork once per leaf, then restore, release and continue right. The total work is

    W = D + (m-1)L + m(2^d (1+d) + 1).

In bush i for i >= 2 the total leaf mass is 2^(-i). Each leaf has score at least D times 2^(i-1). A cut after consuming the preceding fork already puts that much in the first segment. An earlier cut leaves the full L gap in the second segment, charged at inverse mass 2^(i+d). The no-cut case satisfies the same bound. Thus the sum of weighted scores is at least (m-1)D/2 while W/D tends to one. This is why the proof charges an earliest threshold crossing on each rank chain and does not integrate different thresholds for free.

## Review questions

1. Does a restored state always trace to its actual supplying occurrence under the assumed model? Could the rank peak argument fail when operations from different occurrences interleave?
2. Does a path's first lower-rank edge belong to the new chain? Verify that every chain segment starts at the first edge of that chain even when a path exits before its end.
3. Does the common-profile saturation argument survive splitting atomic unary edges into unit steps? The tests include that variant.
4. Is the measured benefit robust to independent runs, less regular arity profiles, different codecs, or real transfer fees? This notebook-sized study cannot answer those questions.
