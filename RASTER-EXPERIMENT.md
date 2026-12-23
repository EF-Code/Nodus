# Experimental raster predictor study

23 December 2026 · Experimental foundation · Raw pixel compression, not original image-file reconstruction.

## Method

[W3C PNG filter specification](https://www.w3.org/TR/png/) motivates row/column spatial differences; [RFC 9043](https://www.rfc-editor.org/rfc/rfc9043.html) describes FFV1's different spatial median predictor. The established subtract-green transform is documented in [Google's lossless WebP bitstream specification §4.3](https://developers.google.com/speed/webp/docs/webp_lossless_bitstream_specification). We do not claim novelty for any of these predictors.

The opt-in ND04 implementation accepts interleaved 8-bit L, RGB or RGBA pixels. Each of three row-aligned blocks chooses identity, horizontal difference, vertical difference or separable two-dimensional difference. All differences and cumulative inverse sums are modulo 256; a transformation resets at each block boundary. Green decorrelation optionally subtracts the green channel from red and blue before spatial filtering, leaving green and alpha unchanged. This is not PNG Paeth or FFV1 median prediction. The format uses a 19-byte metadata header (magic, width, height, channel count, green flag, three packed two-bit modes and CRC-32), followed by one DEFLATE stream. The existing raw fallback may instead store bytes in an older archive format without image dimensions, and the standalone decoder also accepts older formats. Decompression restores the pixel byte array, not the original container or image metadata.

Each color setting uses a separate NLUS phase with two snapshots and sufficient budget 256 for the known three-block grammar. The phase uses the same existing NLUS algorithm, not a new theoretical result. The plain and green settings search 64 descriptions each; the portfolio considers both (128). For each setting, independent direct enumeration precomputes four transforms per block and recompresses every full residual; all corresponding candidate SHA-256 hashes and winning archives must match the NLUS implementation. An eight-description uniform control (four uniform predictor settings for each color setting) distinguishes the benefit of mixed selection from the color/spatial transform. The uniform control uses the same archive format and raw fallback.

## Reproduce

~~~sh
python -m pip install -r requirements.txt Pillow==13.0.0
python raster_experiment.py selftest
python raster_experiment.py benchmark > new-raster-results.json
python raster_experiment.py webp-control > new-webp-results.json
python raster_experiment.py memory grace_hopper.jpg nd03
python raster_experiment.py memory grace_hopper.jpg green
python raster_experiment.py compress input.raw output.nd --geometry WIDTH HEIGHT CHANNELS
python raster_experiment.py decompress output.nd restored.raw
cmp input.raw restored.raw
~~~

The experiment used Python 3.12.16, NumPy 2.3.5, zlib 1.4, zstandard 0.25.0, Matplotlib 3.10.8, Pillow 13.0.0 and libwebp 1.6.0. Fixtures are complete decoded pixels from six files distributed with Matplotlib 3.10.8 ([sample-data source](https://github.com/matplotlib/matplotlib/tree/v3.10.8/lib/matplotlib/mpl-data/sample_data), [toolbar-image source](https://github.com/matplotlib/matplotlib/tree/v3.10.8/lib/matplotlib/mpl-data/images), [project license](https://github.com/matplotlib/matplotlib/blob/v3.10.8/LICENSE/LICENSE)). No source assets, derivatives or transformed image content are redistributed in this repository; only code, hashes and measured sizes are stored. Individual source asset rights and trademark terms may differ from the package's software license. The dataset is small, selected by local availability, not independent random sampling.

The [raw results](raster_results.json) include raw pixel hashes and all candidate hashes. Five edge geometries (including one-row, one-column and RGB/RGBA) tested all modes individually; 576 candidate archives reconstructed exactly and matched direct enumeration. Across six fixtures, 768 candidate digests matched direct reference control. Every final winner and every improving candidate was decoded and compared byte-for-byte. All general-purpose baselines and specialized PNG and WebP controls decoded back to the same pixel bytes. The standalone actual-file CLI reconstructed all 65,536 bytes of the 128×128 RGBA Minduka sample from a 13,190-byte archive; `cmp` succeeded and original/restored SHA-256 matched.

## Encoded sizes (bytes)

All archives include their serialized headers. PNG and WebP are standalone image formats; the standard general-purpose controls and ND03 do not necessarily serialize image geometry. PNG used Pillow optimize=True; WebP used lossless=True, quality=100, method=6, exact=True (transparent RGB preserved) with exact pixel verification. The best standard control is the minimum of gzip6, bzip2-9, XZ1 and Zstd3. No exhaustive tuning of codec settings is claimed. 

| Decoded fixture | Raw bytes | ND03 | Plain ND04 (64) | Green ND04 (64) | Best uniform (8) | Best ND04 (128) | PNG | WebP | Best general-purpose |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Minduka_Present_Blue_Pack.png | 65,536 | 14,110 | 13,619 | 13,190 | 13,503 | 13,190 | 13,026 | 9,546 | 12,428 |
| grace_hopper.jpg | 921,600 | 569,593 | 433,272 | 383,877 | 383,877 | 383,877 | 452,018 | 290,454 | 523,153 |
| logo2.png | 281,840 | 17,840 | 17,845 | 17,576 | 17,576 | 17,576 | 22,169 | 11,052 | 11,995 |
| matplotlib_large.png | 9,216 | 2,288 | 2,294 | 2,194 | 2,194 | 2,194 | 2,972 | 1,910 | 2,124 |
| home_large.png | 9,216 | 602 | 608 | 610 | 608 | 608 | 708 | 406 | 478 |
| qt4_editor_options_large.png | 9,216 | 377 | 383 | 382 | 382 | 382 | 533 | 258 | 341 |

ND04 improves ND03 on four of six fixtures. On the photographic sample, plain ND04 is 23.9% smaller than ND03 with the same number of candidates, and the equal-menu green setting is 32.6% smaller than ND03, 15.1% smaller than the tested PNG encoding, and 32.2% **larger** than lossless WebP. The eight-description uniform control matches the 128-description portfolio on five of six fixtures, including the photograph; only Minduka benefits from a mixed predictor map. WebP is smaller than the best ND04 result on **all six**. These results support a useful format-aware improvement to Nodus, not a new image compression breakthrough or an NLUS search advantage.

## Time and memory

Fresh Python processes, three runs per method on Grace Hopper's 512×600 raw RGB pixels, rotating order. The time is the measured encoder search time, including winner verification. RSS is process peak on Linux, including Python, NumPy, local fixture loading, and the prior PNG verification in the shared fixture driver; it is not isolated retained state or an exact memory cap. Median values:

| Method | Coverage | Encoded bytes | Seconds | Peak RSS (KiB) |
| --- | ---: | ---: | ---: | ---: |
| ND03 | 64 | 569,593 | 1.298 | 42,744 |
| Plain ND04 | 64 | 433,272 | 2.650 | 41,928 |
| Green ND04 | 64 | 383,877 | 3.155 | 43,388 |
| ND04 portfolio | 128 | 383,877 | 5.658 | 44,768 |

The new specialized encoder is slower, not a wall-time gain. Single-run direct-vs-NLUS measurements across all six are also in the JSON; those compare the same menu but include implementation overhead and differ in transform sharing. Further independent timing on larger corpora and a stronger conventional streaming DFS using the same raster menu is needed. The largest measured size gain comes from the established data transform, not from search. Favor a cheap uniform-first policy as the next practical experiment; we have not yet measured a partial-budget advantage.
