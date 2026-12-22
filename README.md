# Nodus

> [!IMPORTANT]
> **Status: Experimental foundation.** Nodus is an early-stage research prototype for exploring lossless compression and NLUS-based search, not a production-ready archiver. Do not use it for production archival, backups, or critical data. Archive formats and interfaces may change. Current benchmarks cover limited datasets and configurations; they do not establish a general compression or search-speed advantage. Independent validation and assessment of research novelty remain pending.

A research prototype for lossless file compression using fixed-snapshot Non-deterministic Levin Universal Search (NLUS).

Nodus searches a finite description language of reversible byte predictors and residual encoders. It reuses the published NLUS v2 segment traversal, rather than introducing a new heuristic called NLUS. The shortest verified complete archive found within a specified stage budget is returned; the raw input is always a fallback.

[NLUS–Nodus study](studies/nlus-nodus/README.md) · [Research note (PDF)](studies/nlus-nodus/study.pdf) · [Raw measurements](studies/nlus-nodus/results.jsonl)

## Run

Python 3.10+; Zstandard is an optional encoder/decoder dependency but is required for the benchmark.

```sh
python -m pip install -r requirements.txt
python nodus.py compress input.bin input.nd --slots 2 --stage 16
python nodus.py decompress input.nd restored.bin
python -m unittest -v
python benchmark.py
```

The command refuses to overwrite an existing destination. The decoder does not run the search and verifies the reconstructed file length and CRC-32. The prototype is not a production archival format; its default decoded-size limit is 64 MiB.

## Search design

The prefix-free program codes are `0` (identity) and `100`, `101`, `110`, `111` (periodic, first-order delta, lag XOR and second-order delta). A three-bit nondeterministic choice selects one of eight strides for nonidentity predictors. Three further bits select the residual encoder. Available encoders are raw, zero-tail elision, DEFLATE, bzip2, XZ and Zstandard. The finite menu has 198 descriptions with Zstandard installed.

At stage `h`, each program of code length `l` receives segment budget `2^(h-l)` and the original NLUS `phase()` traverses its computation tree with at most `k` retained snapshot states. Predictors process the target in deterministic 4 KiB chunks before branching over the encoder. Every visited candidate is independently decoded and byte-compared. The incumbent is selected by total serialized archive length, including format metadata and checksum.

The traversal is adapted from [NLUS v2](https://doi.org/10.5281/zenodo.25516620), Section 7, and [snapshot_segments.py](https://github.com/EF-Code/non-deterministic-levin-search/blob/d95c3bc7da02c71d090492a9e5e92819a7a7eeb2/snapshot_segments.py). The search language is finite and input-dependent; it is not universal program enumeration or a claim to compute Kolmogorov complexity.

### Format ND01

Bytes: four-byte magic; two-byte big-endian packed model/stride/backend ID; unsigned base-128 original length; four-byte big-endian CRC-32 of original bytes; residual payload. The predictor uses already decoded bytes only. Zero-tail elision stores the nonzero-ending prefix of the residual; its omitted suffix is filled with zeros using the original length.

### Measurement

One logical transition is a binary decision, up to 4 KiB of predictor work, or one complete encoding-and-verification operation. These transitions have unequal real costs. The snapshot counters measure logical residual bytes saved/restored and retained, not actual Python allocation or process RSS. The source input, incumbent and search-control data are outside the snapshot counter. Compression and decoding wall time are not inferred from logical work.

The exhaustive control evaluates the identical candidate menu while sharing each transformed residual across all codecs. Therefore the output compression gain is attributable to the model menu, while any measured difference from checkpoint counts is attributable to its traversal. A fixed snapshot schedule does not itself make an archive smaller at exhaustive coverage.

## Research direction

- Measure size-versus-time curves against equal-time controls and strong compressors.
- Extend the grammar with block segmentation, mixed predictors, dictionary references and structured binary models.
- Test on independent public compression corpora and large files; use bounded streaming storage.
- Optimize save/restore handling and compare against direct enumeration, beam search and greedy selection.

The present experiment is a proof of concept, not evidence that NLUS outperforms existing general-purpose compression methods.

## Initial results

Python 3.12.16, zstandard 0.25.0. Six deterministic synthetic files and four complete standard-library files (three source files and one gzip archive). Sizes include all headers. Each NLUS slot count reaches the same optimum in the restricted 198-description menu.

| Input | Raw bytes | gzip | bzip2 | XZ | Zstd | Nodus |
|---|---:|---:|---:|---:|---:|---:|
| zeros | 8192 | 43 | 46 | 104 | 19 | 12 |
| periodic | 8192 | 88 | 108 | 136 | 51 | 44 |
| byte-ramp | 8192 | 365 | 690 | 336 | 276 | 14 |
| interleaved-sensors | 8192 | 7176 | 4211 | 6044 | 7166 | 70 |
| sparse-noisy-ramp | 8192 | 713 | 1161 | 604 | 634 | 452 |
| random | 8192 | 8215 | 8670 | 8252 | 8202 | 8204 |
| __init__.py | 14020 | 3605 | 3934 | 3688 | 3813 | 3605 |
| csv.py | 17132 | 5037 | 4869 | 5224 | 5406 | 4882 |
| tokenize.py | 21570 | 6868 | 6590 | 7016 | 7308 | 6603 |
| tokenize.py.gz | 6845 | 6868 | 7342 | 6908 | 6855 | 6855 |

Across all ten files, zero, one and two snapshots used 63,465, 34,585 and 27,687 logical transitions; two slots reduced counted transitions by 56.4% versus zero. Search wall times were 14.20, 8.05, and 7.07 seconds; the direct exhaustive control took 4.75 seconds. These are single-run timings.

Nodus beats the best standard baseline on five intentionally structured synthetic inputs, ties one real source file, and does not beat the best standard baseline on the other four files. It does not beat direct enumeration at full coverage. The data do not establish a general compression or search-speed advantage. See [results.json](results.json) for individual archives, candidate coverage, stage histories, input hashes, and operation counts.

## ND02: mixed predictors and real files

[Real-file benchmark and reproducibility guide](REAL-FILES.md). The second prototype jointly selects three block predictors and one shared residual encoder. It includes byte-exact tests on public audio and video, source/text, PDF and images, as well as strong direct and greedy controls.

```sh
python mixed.py compress input.bin output.nd --slots 2 --stage 16
python mixed.py decompress output.nd restored.bin
```

## ND03: live compressor checkpoints and structured media

[Checkpoint and weighted-search experiments](NLUS-CHECKPOINTS.md) examine the practical difference between retaining a transformed prefix and retaining live codec computation. ND03 recognizes PCM16 WAV and accepts explicit YUV420 video geometry. It has backward-compatible decoding and independently checks every candidate hash across scheduling controls.

```sh
python structured.py compress input.wav output.nd --slots 2
python structured.py decompress output.nd restored.wav
```


## NLUS–Nodus study

The [study and reproduction guide](studies/nlus-nodus/README.md) compare three streaming schedules on the same 64-description ND03 menu. The aligned schedule reduced the sum of per-file median times from 5.606 to 4.943 seconds on six public inputs. All three schedules produced the same winning bytes.

~~~sh
python structured.py compress input.bin aligned.nd --schedule aligned
python structured.py compress input.bin moved.nd --schedule move
python structured.py decompress aligned.nd restored.bin
~~~

The default remains `--schedule phase`. The `aligned` schedule checkpoints after the first and second blocks. The `move` variant also consumes each checkpoint on its final use. Both require at least two slots, a known profile, streaming mode and a stage cap sufficient for all 64 candidates. A low cap reports the minimum required stage. Use the default phase for partial search, late compression or doubling. These scheduling choices require no archive format changes.
