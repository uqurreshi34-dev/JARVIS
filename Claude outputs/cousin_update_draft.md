# Draft update for cousin (not sent yet; add to it after each milestone)

## 24 Nov: baseline + analyze_layers

Thanks for the ONNX and vectors, pulling them now. Two things:

1. **analyze_layers:** I think your run used the dwsep code. The layer names `convs2.x.0/.1` only exist in dwsep, and the script loads with `strict=False`, so G_160000's decoder wouldn't load and it ran on a random decoder. I re-ran it on G_160000 with the original ResBlock1: **all 12 blocks are critical** (SNR -30 to +8 dB, none above 20). So I'd suggest we **don't prune** them.
2. **Pronunciation:** "lives" is espeak's mistake (it says `laIvz`, as in "saves lives"), and so is "Musa" (`mju:s@`). "Olivia" is phonemised correctly but comes out as "o-lie-via", so that one is the model.

Baseline (G_160000, 401 sentences): UTMOS 3.22 (CI 3.17-3.27), WER 22.7% (Whisper 13.8%, wav2vec2 31.6%), spectral -1.1 dB peak / -102 Hz centroid, RTF 0.046 on one laptop core, 4.81M params, zero_dur 0, kl 1.82. Names are the worst category (43% WER). It sounds flat and a bit slow: is `use_sdp: false` part of why?

Still need: the chip runner code (runs graph_a/graph_b on the ESP32-S3) and `monotonic_align/`.

## 24 Nov: int8 ONNX vs full model (same 401 sentences)

Your int8 graphs (graph_a 1.51 MB + graph_b 4.38 MB = 5.9 MB):
- UTMOS 3.08 (CI 3.04-3.13) vs 3.22: **-0.14, CIs don't overlap**. Squashing costs more naturalness than the task's 0.1 budget allows for a whole shrink.
- WER 21.4% vs 22.7%: no worse (within noise).
- RTF on the laptop in onnxruntime: 0.41 vs 0.046 for PyTorch. Not a chip number, but it shows the chunk overlap (64 + 2x16 context = 1.5x work) and unfused QDQ costs, i.e. exactly the two "free levers".
- Checked inside graph_b.int8: the conv feeding exp/sin (subband_conv_post) is correctly left in float, and the other 117 convs are already fused QLinearConv. So the 0.14 loss is either the int8 convs or the chunked decoding itself.
- **Answer: it's the int8 rounding, not the chunking.** fp32 ONNX (same chunk 64 / ctx 16) scores UTMOS 3.24 (CI 3.19-3.29), the same as PyTorch's 3.22. So chunking is free and int8 costs about 0.15. Next idea: find which int8 layers lose the most and keep just those at higher precision (as you already do for subband_conv_post), or try better calibration.

## 24 Nov: smart squashing (mixed-precision int8), sandbox results

Reproduced your int8 exactly with quantize_qdq.py (same settings), then swept every conv: quantize all, but keep one conv fp32, and measure how much closer the audio gets to fp32 (log-mel distance on identical z_p, 20-40 held-out sentences).
- graph_b: the most sensitive layers are the **last decoder stage** (resblocks 9-11, convs2), the **pixel-shuffle up convs** ps_ups.3 / ps_ups.2, and **flows.6.pre** (the first flow run at inference). Keeping the top 5 in fp32 cuts the int8 error by 23% for +0.03 MB; top 10: -37% for +0.35 MB; top 15: -41% for +0.73 MB.
- graph_a: one layer matters: **enc_p.proj** (makes m_p / logs_p). Keeping it fp32 lifts logs_p SNR from 15 to 42 dB for +0.07 MB (logs_p is exponentiated, like your spec head).
- Added `--keep_fp32 <weight names>` to quantize_qdq.py (exact names, so node_conv1d_1 can't accidentally match node_conv1d_1x), eval/quant_sweep.py to repeat the sweep, and made models.py import monotonic_align only when training needs it (export/calibration now work without it).
- On device these layers would be int8-weight / int16-activation like your spec-head kernel, not fp32. fp32 here is the upper bound.
- UTMOS on the 401 sentences (paired per sentence against PyTorch fp32 = 3.22):

| version | UTMOS | vs fp32 (paired 95% CI) | int8 size |
|---|---|---|---|
| your int8 | 3.08 | -0.139 [-0.174, -0.102] | 5.89 MB |
| int8 all, new calibration (control) | 3.10 | -0.119 [-0.154, -0.083] | 5.89 MB |
| keep 5 (+ enc_p.proj) | 3.15 | -0.067 [-0.106, -0.030] | 5.99 MB |
| keep 10 (+ enc_p.proj) | 3.18 | -0.042 [-0.080, -0.004] | 6.31 MB |
| fp32 ONNX (chunked) | 3.24 | +0.017 [-0.020, +0.054] | 20.4 MB |

keep10 vs int8-all: +0.077 [+0.056, +0.097], better on 64% of sentences; keep5 +0.052. So keep10 wins back about two thirds of the int8 loss and passes the task's 0.1 rule; keep5 wins back about 44%. WER (after capping each sentence's errors at its word count, because one Whisper transcript looped "1 1 1 1..." and alone added 10 points): keep10 21.4% vs fp32 22.4% (Whisper 13.5 vs 13.6, wav2vec2 29.3 vs 31.2), so all automatic rules PASS. Blind listening (8 shuffled pairs, int8-all vs keep10): couldn't tell them apart on any pair. Blind keep10 vs full PyTorch model: (to add).
Ear notes from the listening: "Olivia" now sounds right, but "lives" is still "lie-ves" and "Musa" is "ma-yoosa" (both espeak's phonemes), and "cable" sounds wrong (espeak gives the right phonemes, so that one is the model). On the chip these 11 layers would be int8 weights with int16 activations (your spec-head kernel), so the real size cost should be close to zero. Can your runtime do that for more than one layer?

## Next milestone

(to add)
