# Independent streaming-DFS control

23 December 2026. Experimental foundation. This is a bounded check of the specific known, three-block, 64-description ND03 DEFLATE grammar, not a general NLUS or compression claim.

`benchmark_streaming_dfs.py` independently enumerates the same lexicographic candidate order, sharing prefix compressor state with ordinary depth-first recursion. The last branch consumes its compressor state exclusively; the first three branches copy it. The bank variant further precomputes all twelve block transforms. Neither DFS control uses NLUS stage budgets or claims an opaque-tree guarantee. The peak logical transformed-bank payload is four times the encoded region size, not process RSS.

Run in the repository root:

~~~sh
python -m pip install -r requirements.txt
python benchmark_streaming_dfs.py --repeats 3 > new-dfs-results.json
~~~

The archived run used Python 3.12.16, zlib 1.4, NumPy 2.3.5 and zstandard 0.25.0. The runtime was read-only, so the repository modules at [46b152d](https://github.com/EF-Code/Nodus/tree/46b152da7de9c53285f3dd493fe4ee932adad005) and the exact benchmark script were compiled into Python modules in memory and the script's normal main entry point was executed. The output [JSON](streaming_dfs_results.json) is preserved without rerunning or changing its timing values. Source files are those shipped with the Python runtime and Debian, not a fixed independent compression corpus.

Seven complete inputs: Python csv.py and tokenize.py, GPL-3 license, a gzip derivative of csv.py, random bytes, synthetic stereo PCM16 WAV, and synthetic raw 32x32 YUV420. Three repetitions per input/method, shuffled order within each trial. All 105 search executions independently checked the winning archive and all 64 per-candidate digests against full direct enumeration (6,720 comparisons); all final outputs reconstructed the exact input. Standard compressor outputs (gzip level 6, bzip2 level 9, XZ preset 1, Zstandard level 3) were also verified by their decoders.

| Method | Sum of per-file median seconds | Transforms | Codec input bytes | Clones |
|---|---:|---:|---:|---:|
| Phase | 0.1800 | 672 | 7,554,624 | 1,456 |
| Aligned | 0.1594 | 588 | 6,609,924 | 560 |
| Move | 0.1641 | 588 | 6,609,924 | 420 |
| Plain streaming DFS | 0.1598 | 588 | 6,609,924 | 420 |
| Streaming DFS + transform bank | 0.1538 | 84 | 6,609,924 | 420 |

The counters are summed across one execution per input, not all repetitions. The transform bank's per-input logical retained payload is reported separately and sums to 944,212 bytes across the seven inputs. It excludes Python objects, zlib state, and allocator effects. The trial is small and timings are noisy; the differences between DFS, aligned and move do not demonstrate statistically significant speed differences. The decisive result is that ordinary DFS and move have the same three work counters and exact archives in this grammar. The bank uses 85.7% fewer transform calls at a clear storage cost. It produces exactly the same archives as all other methods.

ND03 beat the best tested standard compressor only on the deliberately structured synthetic YUV input (320 vs 696 bytes). It did not beat the strongest of those standard settings on the other six inputs. It is therefore not shown to be competitive general-purpose compression.

Next: compare partial/anytime coverage under equal measured wall time, with larger independent corpora, measured process memory, unknown tree profiles, and explicit copying costs. The present full-coverage result does not establish corresponding performance under a partial stage budget. It neither proves nor refutes NLUS's general theoretical bounds; checkpointing known regular grammars is also available to straightforward DFS.
