# Lossless model-weight storage pilot (ND05)

Experimental foundation. This study compresses serialized public image-classifier checkpoints as data. It does not execute the model, alter weights, quantize, change model capabilities, or establish an inference-memory or speed improvement.

Sources: [ZipNN](https://arxiv.org/abs/2411.05239) and its [implementation](https://github.com/zipnn/zipnn) establish exponent isolation and byte grouping; [Bitshuffle](https://github.com/kiyo-masui/bitshuffle) provides an established transposition approach. The [safetensors format](https://github.com/huggingface/safetensors) documents the length-prefixed JSON header and tensor offsets. These techniques are not novel. Related work: [NeuralZip](https://arxiv.org/abs/2610.09916), [ULPack](https://arxiv.org/abs/2610.14184).

ND05 retains the original header, padding and metadata exactly, transforms each tensor without changing its byte count, and concatenates residuals into one DEFLATE stream. The 13-byte serialized header contains magic, a three-part mode map, original length and CRC-32. The three groups split tensors by count (not byte size); each uses one of four modes: raw, byte shuffle, bit rotate by one then byte shuffle (F32/BF16 exponents aligned to a byte), or rotation alone. Rotation is only applied to F32/BF16. All transforms operate on underlying bits, never numerical approximations. Other supported integer/float widths only shuffle or pass through. It is an experimental limited reader, not a general safetensors validator.

Two publicly released weights-only files were downloaded from the model repositories and read as bytes. No files or checkpoint derivatives are redistributed. Source terms remain with the original repositories. Exact hashes are in [weight_results.json](weight_results.json).

| Input | Original bytes | Best plain ordinary codec (zstd3) | ND05 64 NLUS | Best uniform ND05 (4 modes) | Fixed rotate+shuffle zstd3 | Fixed rotate+shuffle zstd19 |
|---|---:|---:|---:|---:|---:|---:|
| [InkLab MNIST CNN](https://huggingface.co/AliMokh/inklab-mnist-cnn) | 899,680 | 833,544 | 767,597 | 767,597 | 773,199 | 760,824 |
| [Wear Fashion-MNIST CNN](https://huggingface.co/harpertoken/wear) | 1,687,232 | 1,565,910 | 1,439,389 | 1,439,394 | 1,449,565 | 1,428,250 |

All results include serialized framing. The fixed zstd comparator encloses its payload in a 13-byte experimental NZ05 header and reverses the exact transformation for the byte check. It is a benchmark control, not an ND05 CLI format. NLUS reduces the original inputs by 14.68% and 14.69% but fixed transform+zstd19 yields smaller archives on both. Uniform DEFLATE ties NLUS on InkLab and is only five bytes larger on Wear. Evidence supports using weight-aware reversible transforms, not an NLUS search advantage or a state-of-the-art result. ZipNN was not installed or measured.

NLUS search took 1.637/5.326s; independent direct enumeration of the same 64 descriptions took 2.824/5.281s. Fixed rotate+shuffle zstd19 took 0.088/0.195s in a separate controls pass. Timings are single runs; peak RSS of separate full benchmark processes (including ordinary codec controls) was 52,504/81,244 KiB, not isolated search memory. The fixed transform is dramatically faster in these runs. Candidate comparisons matched all 128 SHA-256s with byte-exact reconstruction of each winner. 312 random bit-pattern transform checks across supported widths passed, and actual compress/decompress CLI reconstructed InkLab with identical original SHA-256.

Reproduce from repository root, using a directory containing the public source files (model.safetensors in each workspace):

~~~sh
python -m pip install -r requirements.txt
python weight_experiment.py selftest
python weight_experiment.py benchmark /path/to/inklab.safetensors
python weight_experiment.py benchmark /path/to/wear.safetensors
python weight_experiment.py controls /path/to/inklab.safetensors
python weight_experiment.py compress /path/to/inklab.safetensors output.nd
python weight_experiment.py decompress output.nd restored.safetensors
cmp /path/to/inklab.safetensors restored.safetensors
~~~

The small FP32-dominated corpus cannot establish BF16, large checkpoint, storage, or deployment results. Further work should compare ZipNN and direct fixed transforms on additional benign independent checkpoints with repeated timing, isolated RSS and matched storage bounds. ND05 supports files up to 64 MiB only, is standalone, and is not production-ready.
