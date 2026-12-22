# Nodus: live-state and cost-weighted NLUS experiments

## Follow-up study

[Choosing checkpoints for a known search profile](studies/nlus-nodus/study.pdf) compares the known-profile phase with two block-aligned schedules. It also proposes a sharper converse for weighted paths and a worst-case bound on the forward work of the greedy phase. [Measurements, code and review questions](studies/nlus-nodus/README.md) are recorded separately from the original experiments below.

## Research question

Can a fixed-snapshot search reduce *actual repeated computation*, rather than just abstract transition counts? Nodus ND02 retained transformed residual chunks, but a codec still re-encoded the whole residual at every leaf. ND03 factors the shared, stateful compression operation into the path itself, allowing a snapshot to preserve the live DEFLATE state (dictionary, pending state, emitted bytes) with Python's `compressobj.copy()`. No flush occurs at block boundaries; one final flush completes a single stream. This is an implementation of the fixed-snapshot idea, not a claim that checkpointing codecs or sharing prefixes is novel.

ND03 also recognizes RIFF PCM16 WAV files, preserving non-sample bytes exactly, and supports raw planar YUV420 video when geometry is supplied. Geometry is serialized in the archive. Three aligned blocks independently choose one of four predictors:

- Generic bytes: identity, first-order byte delta at lag one or four, second-order byte delta at lag one.
- PCM16: identity, per-channel modular word delta plus byte-plane shuffle, second-order word delta plus shuffle, or shuffle alone.
- YUV420: identity, within-plane horizontal delta, interframe temporal delta, or temporal followed by horizontal delta.

All arithmetic is reversible modulo the corresponding word width. Predictor state resets at block boundaries. The standalone decoder restores the entire original input including WAV header/padding/suffix. ND03 accepts previous Nodus formats through its decoder.

## Controlled NLUS machine

Compare identical 64-description DEFLATE menus under two representations: late compression (transform chunks, compress entire residual at a leaf) and streaming compression (feed chunks during the search). Both use the same arity profile and number of logical search transitions for a fixed schedule. Every visited complete archive has a SHA-256 digest; the digest table must match independent direct enumeration of all 64 descriptions across implementations. Every improving incumbent is decoded, and every final output is checked byte-for-byte.

Two schedule policies are compared:

- Doubling phases, when the search has not been told the common path budget in advance.
- One sufficient phase, using the exact common arity profile known from the finite grammar. This is an application-specific optimization of the existing path-budget computation; it is unavailable in general opaque search.

The late and streaming implementations use zero, one, or two saved states for the one-phase experiments. The two-slot doubling versions are additional controls. A transition counts a binary decision, preparing one complete transformed block, processing up to 16 KiB of residual, or finalizing a candidate. These have different costs. Codec-input bytes and measured codec time are separate from transition counts. The checkpoint counters track logical bytes of visible buffers and measured Python clone calls, but **exclude the opaque native codec allocation** and do not represent an OS memory cap. Fresh-process Linux peak RSS is reported separately where measured.

## Atomic weighted edges

The `weighted_phase.py` extension accepts an observable positive integer cost (c(e)) before each outgoing transition (identical for the two directions at a binary state). Replace the segment length by the sum of atomic edge costs and admit the next edge only when the current segment cost plus its cost, multiplied by the child's cumulative inverse mass, fits the budget. A checkpoint at the current state can only help when the edge alone fits. Checkpoints are legal at real states, not inside atomic edges.

For a path with cumulative inverse mass (w_i) after edge (i), the natural candidate score is
[
P_k^{(c)}(v)=\min_{\text{at most } k+1\text{ segments}}\max_j\left(w_{t_j}\sum_{i=t_{j-1}+1}^{t_j} c(e_i)\right).
]
The common-profile partition optimum is calculated by a greedy feasibility test inside binary search. This is a cost-aware implementation and a candidate mathematical generalization; no independently reviewed new theorem is claimed. In particular, checkpoint copying, initialization, and host bookkeeping are not charged by this score.

### Candidate proof sketch

Assume an opaque finite or locally finite unary/binary tree, a cost known before taking an outgoing edge, strictly positive integral costs, and a forward-only atomic transition model. On any fixed path the inverse masses are nondecreasing. For a threshold B, feasible segments form prefixes from their start. The longest feasible first segment reaches at least as far as the first segment in any feasible partition; starting subsequent segments further down only reduces their accumulated cost for the same endpoint. Induction shows greedy minimizes how many segments are required. The traversal therefore reaches exactly those nodes that admit a partition into at most k+1 feasible segments, provided its route enumeration visits every maximal admitted route.

For one checkpoint level, route endpoints form a prefix-free collection in the original tree: traversal ends a route either at a terminal state or immediately before an inadmissible edge, before consuming a new choice. Each maximal route is enumerated once by the consumed-prefix increment rule. Entry checkpoints at a fixed level are likewise prefix-free by induction from the root. A route ending at cumulative inverse mass w costs at most B/w, so the sum over endpoints at that level is at most B by the subprobability mass of a prefix-free family. Summing over the root level and k checkpoint levels gives at most (k+1)B charged edge work. This argument excludes snapshot-copy and restore charges, and assumes costs are fixed properties of the tree rather than measured nonrepeatable timings. This sketch is derived from the published segment proof structure; independent review is pending.

The independent finite-tree audit constructs random opaque unary/binary trees and obtains the path score by enumerating all legal partitions rather than using the greedy implementation. It checks exact admitted nodes and the candidate ((k+1)B) weighted-work bound at threshold budgets. Setting every cost to one must match the original phase's visited nodes and transition count.

160 generated trees (1,253 nodes), 7,053 weighted admission/work checks and 5,760 original-phase equivalence checks passed without mismatches. A further 450 random path/slot partitions were compared with brute force in unit tests. These finite checks do not prove the theorem.

In the Nodus cost experiment, one unit represents a 1 KiB estimate of transform or codec input work before an operation. Decisions have cost one. Streaming feed and late final encoding use different cost profiles; that is intentional. The policy does not charge native memory-copy cost, nor model nonlinear compression time. Both cost and unit schedules are required to find all 64 byte-identical candidates. A smaller weighted budget is not automatically better wall time.

## Reproduce

Use the corpus from [REAL-FILES.md](REAL-FILES.md). The PDF, audio, and video sources are documented there.

```sh
python -m pip install -r requirements.txt
python prepare_corpus.py
python -m unittest -v
python audit_weighted.py
python benchmark_structured.py --repeats 3
python benchmark_cost.py --repeats 3 --only GPL-3.txt mixed-control
python benchmark_cost.py --repeats 1 --slots 2 --only NLUS-Francis-v2.pdf Shorebirds-16k.wav Coyote-160x106.yuv
python benchmark_memory.py
python structured.py compress media/Shorebirds-16k.wav output.nd --slots 2
python structured.py decompress output.nd restored.wav
python structured.py compress media/Coyote-160x106.yuv video.nd --geometry 160 106 --slots 2
python structured.py decompress video.nd restored.yuv
```

`structured.py --portfolio` uses direct exhaustive evaluation of six residual encoders (384 descriptions) as a compression-ratio control, not NLUS. The stateful NLUS experiment uses only the checkpointable DEFLATE codec (64 descriptions). The format-aware predictors and the checkpoint scheduling result are thus separable.

## Results

### Same-menu state factoring

Each time is the median of three runs in fixed order (not randomized in this principal benchmark). Some later runs shared a host with secondary experiments; timings are indicative rather than controlled microbenchmark estimates. All methods found all 64 identical candidate archives, including their bytes, not just the best archive. Times below use two saved states.

| File | Late, known (s) | Streaming, known (s) | Streaming, doubling (s) | Known speed ratio |
|---|---:|---:|---:|---:|
| GPL-3.txt | 0.060 | 0.041 | 0.087 | 1.47× |
| NLUS-Francis-v2.pdf | 1.197 | 0.655 | 1.674 | 1.83× |
| Shorebirds.ogg | 0.156 | 0.085 | 0.170 | 1.83× |
| Shorebirds-16k.wav | 1.685 | 0.763 | 1.578 | 2.21× |
| Coyote-160x106.yuv | 2.009 | 1.301 | 2.961 | 1.54× |
| Coyote_Timelapse.webm | 5.679 | 2.861 | 6.888 | 1.99× |
| mixed-control | 0.534 | 0.270 | 0.510 | 1.98× |

Across six actual files and one synthetic positive control, the summed median time went from 11.32s to 5.98s (1.89× speedup, 47.2% reduction). Codec-input bytes fell from 353,132,416 to 176,565,040 (50.0% reduction). Direct enumeration with a precomputed transform bank took 11.11s across single runs, while streaming with repeated doubling phases took 13.87s and fed 444,517,354 bytes. Thus eager streaming under repeated doubling may do **more** codec work than leaf encoding: it can encode partially explored prefixes that never reach a candidate in early phases. The observed advantage requires both computation placement and a suitable schedule, not just a larger snapshot count.

Fresh-process RSS on the NLUS PDF ranged from 31,136 to 31,676 KiB for all six one-phase variants. The two-slot streaming and late variants had measured peaks of 31,568 and 31,672 KiB, respectively. This is a coarse single-run process measurement; it does not establish a general equal-memory result or account for codec-state size precisely.

### Structured media (direct portfolio)

| Source | Input bytes | ND02 | ND03 64 DEFLATE | ND03 384 direct | Best standard baseline | Specialized control |
|---|---:|---:|---:|---:|---:|---:|
| Natural PCM WAV | 383,310 | 312,809 | 276,349 | 267,273 | 281,522 | FLAC 257,490 |
| Raw YUV wildlife video | 610,560 | 202,727 | 204,245 | 190,519 | 202,940 | FFV1 204,580 |

The 384-description portfolio uses direct enumeration rather than NLUS; do not attribute its smaller archives to the stateful scheduling change. PCM16 word deltas with byte shuffling improved the best standard general-purpose result by 5.1% on this file while still trailing the tested FLAC setting. For the raw YUV sample, temporal deltas plus bzip2 improved the best tested general-purpose size by 6.1% and tested FFV1 setting by 6.9%. FFV1 preserved exact raw bytes; FLAC preserved samples, not necessarily the original WAV wrapper. Geometry is serialized in ND03 but supplied externally to FFV1; both are only individual setting comparisons, not results against tuned codecs or broad held-out corpora. In both portfolio cases the best model was uniform across blocks. Already compressed WebM was effectively incompressible: 3,567,039 original bytes versus 3,566,543 for ND03 DEFLATE.

### Weighted-edge ablation

The independent audit passed all 7,053 weighted admission/work checks and 5,760 original-phase checks on 160 trees. On the two small-file/positive-control cases (three alternated repetitions) and the PDF, PCM WAV, raw YUV cases (one alternated repetition), weighting the streaming edges by a simple input-byte estimate produced the same completed codec input bytes and logical traversal steps as unit-cost scheduling. Weighting late encoding often increased the number of logical transitions while leaving codec bytes unchanged. These data do not demonstrate an empirical advantage from that cost estimate. Because these ablations shared the host with the main benchmark, focus on deterministic operation counts rather than small timing differences. The atomic-weight extension is valuable to model nonuniform work explicitly, but its practical checkpoint policy and cost estimates require more research.

### Cooperative wall-clock cutoffs

Both variants use two saved states and a known sufficient phase; the oracle checks the clock at step boundaries. An atomic codec call can overrun the deadline, so actual elapsed time is recorded. Three alternated runs per case, medians below. Every returned incumbent passed byte-exact reconstruction; incomplete coverage is not a claim of optimality.

| Input | Budget | Late candidates / bytes | Streaming candidates / bytes |
|---|---:|---:|---:|
| Shorebirds-16k.wav | 0.1s | 5 / 300,577 | 7 / 290,536 |
| Shorebirds-16k.wav | 0.3s | 16 / 290,536 | 23 / 277,620 |
| Shorebirds-16k.wav | 0.6s | 26 / 277,620 | 44 / 276,349 |
| Coyote-160x106.yuv | 0.1s | 4 / 224,188 | 4 / 224,188 |
| Coyote-160x106.yuv | 0.3s | 10 / 213,540 | 16 / 213,540 |
| Coyote-160x106.yuv | 0.6s | 20 / 213,540 | 32 / 204,664 |

At 0.6s the streaming version inspected a median of 44 candidates rather than 26 for PCM, and 32 rather than 20 for video. It returned a smaller archive on both. Median late actual elapsed time slightly exceeded the target (0.612s and 0.606s respectively); streaming stayed close (0.601s). This is preliminary evidence of a real anytime benefit rather than a stage-only counter advantage.

## Implications for future NLUS research

1. **State factoring:** expose expensive deterministic work early enough that a saved state includes the expensive computation, not merely its inputs. State equivalence and checkpoint restoration must be verified.
2. **Use available topology:** avoid repeating incomplete phases if an admissible common-profile bound is known. In genuinely unknown search, try methods that preserve useful state across budget increases rather than paying all prefix costs again.
3. **Atomic costs:** replace a uniform transition metric with a reproducible positive edge-cost oracle when meaningful. The cost-aware traversal passes independent finite audits but the naive byte estimate does not yet improve Nodus.
4. **Charge actual resource cost:** measure compression-state clone time, native state bytes, retained input/output, and verification. Develop a fee-aware objective or memory-in-bytes constraint instead of assuming each state is interchangeable.

The experiments are not a new universal complexity bound or a broad compression victory. A stronger research question is when state factoring and a restart-aware schedule improve anytime search under explicit storage and copy charges, with a measured practical workload and an independently checked mathematical model.

Artifacts: [main controlled results](structured_results.json), [weighted small cases](cost_results_small.json), [weighted media](cost_results_media.json), [deadline comparison](deadline_results.json), [memory control](memory_results.json), [independent finite-tree audit](weighted_audit_results.json). Run `python benchmark_deadline.py` for the deadline comparison.
