# Mixed-predictor experiment and real-file benchmark

ND02 extends ND01 with three equal-length blocks, each selecting identity, byte delta (lag 1), byte delta (lag 4), or second-order byte delta (lag 1). The three residual blocks are concatenated and encoded as a single stream (raw, zero-tail, DEFLATE or Zstandard), preserving potential cross-block compression. The model map, original length and CRC-32 are stored in the archive. Every improving candidate and every final archive is decoded and checked against the entire original file. ND01 raw remains a fallback. ND02 has 256 descriptions, selected by the same NLUS v2 segment traversal.

## Reproduce

```sh
python -m pip install -r requirements.txt
python prepare_corpus.py
python -m unittest -v
python mixed.py compress media/Shorebirds.ogg shorebirds.nd --slots 2
python mixed.py decompress shorebirds.nd restored.ogg
python benchmark_real.py
python mixed_control.py
python benchmark_media_codecs.py
```

The real corpus includes complete files, not independently sampled prefixes: Debian's GPL-3 license, Python csv.py, matplotlib Stocks.csv and two images, NLUS v2 PDF, SciPy's WAV fixture, TeX Live's H.264 example movie, and two public-domain recordings. The latter are the USFWS [Shorebirds audio recording](https://commons.wikimedia.org/wiki/File:Shorebirds.ogg) and [Coyote Timelapse video](https://commons.wikimedia.org/wiki/File:Coyote_Timelapse.webm), plus PCM and raw YUV derivatives of those recordings. Original media are not bundled. The downloader and ffmpeg commands reconstruct the derivative files; input SHA-256 values are in the results. Match Python 3.12.16, NumPy 2.3.5, matplotlib 3.10.8, SciPy 1.17.0, Zstandard 0.25.0, FFmpeg 7.1.6, and the listed local fixtures for exact reproduction. Local package files may differ by system.

## Fair controls

- Standard gzip (level 6), bzip2 (9), XZ (preset 1), Zstandard (3), all verified lossless.
- ND01 restricted to the same four predictors and four encoders (16 whole-file descriptions, direct enumeration); full 198-description ND01 menu for files up to 100,000 bytes.
- ND02 uniform (same predictor for all blocks), greedy (choose each block predictor separately for each backend), and exact direct enumeration (precomputes 12 transforms, unrestricted residual storage).
- NLUS ND02 at 0 and 2 slots. Stage cap 16 for files up to 1 MiB, 14 for the large WebM. Stopping on a finite stage returns the best incumbent, never a claim of global optimality unless candidate coverage equals the finite menu.

One transition represents a binary decision, up to 16 KiB of transform work, or candidate encoding and any incumbent verification. These are unequal-cost operations. Snapshot counters are logical retained/copied residual bytes, not process RSS or physical copying. Immutable chunk tuples share data. Input, active state, incumbent and search bookkeeping are excluded from snapshot accounting. All timings are one-run wall-clock observations.

## Actual-file results

All sizes include format headers, in bytes. ND02 is the best verified two-snapshot result; all twelve reached full coverage with two snapshots. ND01 is the restricted whole-file menu; full ND01 is separately reported on small files in JSON.

| File | Original | Best standard | ND01 restricted | ND02 |
|---|---:|---:|---:|---:|
| `GPL-3.txt` | 35,149 | 10,706 (bzip2) | 12,131 | 12,130 |
| `csv.py` | 17,132 | 4,869 (bzip2) | 5,038 | 5,037 |
| `Stocks.csv` | 67,924 | 24,306 (bzip2) | 25,824 | 25,823 |
| `NLUS-Francis-v2.pdf` | 734,180 | 716,478 (gzip) | 716,479 | 716,478 |
| `logo2.png` | 22,279 | 22,070 (gzip) | 22,071 | 22,070 |
| `grace_hopper.jpg` | 61,306 | 61,168 (gzip) | 61,169 | 61,168 |
| `scipy-test.wav` | 17,720 | 2,670 (zstd) | 2,351 | 2,375 |
| `Shorebirds.ogg` | 89,152 | 86,690 (gzip) | 86,691 | 86,690 |
| `Shorebirds-16k.wav` | 383,310 | 281,522 (bzip2) | 312,810 | 312,809 |
| `example-movie.mp4` | 194,607 | 63,356 (xz) | 65,647 | 65,646 |
| `Coyote-160x106.yuv` | 610,560 | 202,940 (xz) | 202,721 | 202,727 |
| `Coyote_Timelapse.webm` | 3,567,039 | 3,566,540 (gzip) | 3,566,542 | 3,566,541 |

The two-snapshot search chose a uniform model on all twelve real files. Adding per-block flexibility did not improve on ND02's uniform control; greedy missed the optimum only for the small PNG (8 bytes). On the small SciPy WAV fixture, the original full ND01 menu reached 2,097 bytes, beating the best standard baseline of 2,670. The raw YUV sample was slightly smaller with the restricted whole-file ND01 codec than with ND02 (202,721 versus 202,727 bytes). Both marginally beat the tested standard general-purpose settings (202,940 bytes). FLAC produced 257,490 bytes from the natural PCM sample, and all decoded sample bytes matched; this does not guarantee original WAV metadata. FFV1/Matroska produced 204,580 bytes from the raw YUV sample, and the complete decoded raw video matched; geometry and frame rate were supplied to FFmpeg. These media-specific settings are controls, not comprehensive codec optimization.

Across the eleven files for which both searches completed all 256 candidates, zero slots used 130,092 logical transitions and two slots used 36,872 (71.7% fewer). Wall times were 5.42 versus 5.12 seconds; exhaustive direct enumeration took 4.89 seconds. On the full 3,567,039-byte natural WebM, two slots reached all 256 descriptions at stage 12; no-snapshot search reached none by stage 14. The no-snapshot output remained the raw fallback. Two slots produced 3,566,541 bytes, versus 3,566,540 for gzip. This is a budget/coverage advantage, not a meaningful compression-ratio or wall-time victory. Two-slot search took 5.51 seconds and exact direct enumeration 5.04 seconds on that file.

## Heterogeneous positive control

Three synthetic blocks were deliberately generated with differing regimes (random walk, four interleaved walks, integrated walk). These are not real media. Across seeds 1–3 the uniform predictor control produced 41,279, 41,245, 41,285 bytes. Mixed search produced 23,471, 23,532, 23,551 bytes. Greedy achieved the exact same optimum in all three. The mixed description is useful when the regimes are genuinely heterogeneous, but these controls do not show a search advantage over greedy.

## Conclusion

The implementation demonstrates actual lossless file compression and NLUS's checkpoint-dependent coverage. It does not show a competitive general-purpose compressor or a benefit from mixed equal-thirds predictors on this real corpus. The next meaningful test is a structured description language with audio sample-word predictors, byte-plane shuffles, geometry-aware video prediction, variable block boundaries, and equal-time comparisons. Use lossless byte reconstruction as the gate and include specialized media codecs where appropriate.

Artifacts: [real results](real_results.json), [synthetic control](mixed_control_results.json), [media-specific controls](media_codec_results.json).
