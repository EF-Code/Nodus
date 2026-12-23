# Independent byte-lane storage experiment (NP06)

Experimental foundation. This follow-up of [ND05](WEIGHT-EXPERIMENT.md) uses three previously untested, pinned public digit classifiers. Only serialized bytes are processed; no model is loaded or executed, no numerical values change, and no inference or deployment claims follow.

The [ZipNN paper](https://arxiv.org/abs/2411.05239) and [Bitshuffle](https://github.com/kiyo-masui/bitshuffle) motivate grouping exponent/byte lanes. NP06 aligns F32/BF16 exponents using the same invertible ND05 transform, then concatenates corresponding byte lanes across tensors of each dtype. Each lane is independently encoded as raw bytes or a Zstandard frame, whichever is shorter, at a fixed level of 3 or 19. The original safetensors header (including metadata and padding) gets its own frame. Every reported archive size includes a 16-byte archive prefix (magic, lengths and checksum) and five bytes per frame. The decoder reconstructs the original bytes, including tensor ordering and container metadata. Independent frame costs are additive; the raw/Zstd choice needs no generic search. This established technique is not claimed novel.

| Held-out sample | Original bytes | ND05 64 candidates | Best ordinary/fixed baseline | NP06 zstd3 | NP06 zstd19 |
|---|---:|---:|---:|---:|---:|
| Kenil Patel MNIST CNN | 227,424 | 196,785 | 191,459 (fixed rotate+shuffle zstd19) | 191,783 | 188,335 |
| RobustMNIST CNN | 1,831,376 | 1,564,312 | 1,550,925 (fixed rotate+shuffle zstd19) | 1,562,391 | 1,549,261 |
| Tsetlin digit classifier (integer contrast) | 2,760,160 | 2,293,943 | 2,271,089 (bzip2) | 2,288,518 | 2,288,787 |

NP06 improves ND05 on all three. It beats the strongest tested baseline by 1.63% and 0.11% on the two CNNs, but loses to bzip2 on the integer contrast. The entire archives reconstruct bit-for-bit. This is evidence for specializing storage codecs to data structure, not an NLUS improvement.

NP06 three-repeat median encoder times at its better level for each sample: 0.0243s, 0.2234s, 0.0087s (respectively level 19, 19, 3); median decoder times 0.00077s, 0.00451s, 0.00495s. Single-run ND05 encoding was 0.356s, 5.399s, 5.150s respectively. All 192 ND05 candidate digests matched direct enumeration. The archive size comparison is deterministic; timings are indicative and not a randomized microbenchmark. Fresh-process whole-benchmark peak RSS (including fixed codec controls and prior direct enumeration) was 40,452, 122,776, and 167,824 KiB; not isolated NP06 state. The current decoder allocates a temporary bounded placeholder to obtain tensor offsets and is not a low-memory production decoder.

ZipNN 0.5.4 compiled with GCC after the default clang compiler was unavailable, but its import unconditionally requires safetensors and PyTorch, neither installed. Those dependencies were not installed for this bounded pilot. No comparison with ZipNN was obtained. No claim of superiority against established weight-specific codecs is warranted.

## Reproduce

Download these immutable checkpoints using the URLs below, retaining the file names indicated. Exact source SHA-256s are in [lane_results.json](lane_results.json). No third-party weights are redistributed.

- [Kenil Patel CNN](https://huggingface.co/kenil-patel-183/mnist-cnn-digit-classifier/resolve/5701ac3d9354a32412962fca6e2ffb957c5bbe97/model.safetensors) → kenil.safetensors
- [RobustMNIST CNN](https://huggingface.co/MultivexAI/RobustMNIST-v1.0/resolve/6742662f0e48a88b7d069d2094d211f8fd106d5a/model.safetensors) → robust.safetensors
- [Tsetlin](https://huggingface.co/torchtsetlin/mnist-conv-tsetlin/resolve/f299cf072be384ee96a89cc96c2281c6de13c87a/model.safetensors) → tsetlin.safetensors

~~~sh
python -m pip install -r requirements.txt
python lane_experiment.py benchmark kenil.safetensors
python lane_experiment.py benchmark robust.safetensors
python lane_experiment.py benchmark tsetlin.safetensors
python lane_experiment.py compress kenil.safetensors output.np
python lane_experiment.py decompress output.np restored.safetensors
cmp kenil.safetensors restored.safetensors
~~~

The actual compress/decompress CLI round trip on Kenil passed cmp with identical SHA-256. The archive remains experimental and supports only the narrow ND05 dtype menu and at most 64 MiB of original bytes. Future evaluation needs an independent float16/BF16 corpus, measured isolated memory, and ZipNN under genuinely comparable settings.
