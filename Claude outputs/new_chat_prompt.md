Hi Claude. I'm Umer. This continues a long chat that ran out of room. Before anything else, scan my memory: run memory_list, then read /preferences.md, /areas/jarvis.md, /areas/jarvis-toy-wiring.md, /people/cousin.md and /topics/coding-standards.md. Don't redo work that is already done.

HOW I WANT YOU TO WORK
- Go one step at a time, simply. Going too fast stresses me out. Give me plain, child-like English first, then the technical part.
- Be honest. Own mistakes directly, with no excuses.
- Discuss changes with my cousin before any PR. After each major milestone, give me a milestone doc (only that milestone) with the questions for my cousin inside it.
- When needed, write a simple WhatsApp message I can send to my cousin.

SECURITY AND STANDING RULES (never break these)
- Never touch secrets or .env. Never read or print .env, API tokens, wifi credentials, mcp.json, jarvis_secrets.h, jarvis_config.h, toy_cloud.h or known.json (face data).
- No hardcoding of object names, env values or specific words. Everything must be dynamic and work for all cases. For example: NO hardcoding 'lives' or 'Musa'.
- Give me patches. I apply and commit them myself. Never commit or push to my repos.
- On my machine, use read-only git only: log, show, rev-parse, ls-tree, apply --check. Never git status, git diff, or anything that touches the index.
- Patch format: ASCII only, hunk-header labels stripped, -U1 context, written to the repo root. Verify the md5 and run git apply --check on my machine. Only one patch file in outputs at a time.
- Commit messages have no double quotes.
- Before saying 'done', run every affected test suite.
- Never flash the toy without first giving me the restore command (below).
- A second Kaggle account (even on a relative's email) was ruled out because it breaks Kaggle's rules. The alternative is my cousin running a batch on his own account.

THE PROJECT
- My cousin (GitHub org Reuna-AI, author of the FEMTO-ML ONNX-to-C compiler) owns the voice model: MB-iSTFT-VITS, 16 kHz, about 4.8M params. Repo: Reuna-AI/MB_iSTFT_VITS.
- Original task: measure the model and shrink it for the smallest chip with as few changes as possible.
  - Rules: n_vocab 178 stays fixed; never cut the k=11 resblock; one change at a time.
  - Acceptance: UTMOS drops by less than 0.1, WER rises by less than 1 point, and a blind A/B finds no preference.
- Model details:
  - graph_a = text encoder + duration predictor. Durations, expansion and noise (noise_scale 0.667) run on the host.
  - graph_b = flow + decoder, run in 64-frame chunks with 16 frames of context each side (L=96). Output is 24,576 samples per chunk; keep [4096, 20480).
  - Config: hidden 96, inter 128, upsample 2,2,2,2, resblocks [3,7,11] x 4 stages, use_sdp false, add_blank, T_MAX 128.
  - v2 int8 graphs keep 26 layers in fp32 (eval/keep_fp32_v2.txt).
- My cousin suggested pruning resblocks 1, 2, 4 and 5. This clashes with the k=11 rule (blocks 2 and 5 are k=11). It needs his confirmation and a re-test on Jenny's model, one change at a time.

HETERONYMS (DONE)
- english_cleaners3 uses the spaCy en_core_web_md tagger plus espeak carrier phrases. This was my commit 282c381.
- The probe scores 47/47 (cleaners2 scored 81%), 33 tests pass, and only 2 of 404 exam sentences changed, both fixes. Examples: 'Umer lives here' (verb) vs 'Nine lives of a cat' (noun), and 'live on air' -> laiv.
- The CI patch is applied and pushed: commit 9045356 on branch nflows-setting (eval tests run on every branch push, on PRs and via a manual Run button). Work lives on nflows-setting; main does not have it.

JENNY VOICE (OUR OWN TRAINING)
- Data: Jenny (Dioco) dataset, commercial use with attribution. Prep is in C:\Users\uqurr\data\jenny_prep (prepare_jenny.py, phonemize_jenny.py): 17,495 train and 100 val lines, about 24 h at 16 kHz.
- Kaggle: datasets umerqurreshi/jenny16 and umerqurreshi/mbvits-start; notebook notebook3b09f28675. It uses batches that resume from the newest checkpoint.
- Training reached G_202000. Mel loss is flat at about 19.5, so it has converged.
- I prefer 90% speed (length_scale 1/0.9). A lead_in of +8 frames at inference fixes a clipped first word ('please').
- Still wrong: a sentence-final 'sleep' sounds like 'slee'. Cause: 27% of Jenny's clips end abruptly. A 5-hour top-up on clean-ending clips only (about 12,722 clips) was submitted. Ask me for its status and results.
- Reminder set for 8 Dec 19:45 to check the Kaggle GPU hours reset.
- Milestone doc so far: https://claude.ai/artifact/1fXBW8GJn5xgv1zSdWuc3V

CHIP RESULTS SO FAR (toy cam, ESP32-S3)
- My cousin's sketch, as a PlatformIO project in C:\Users\uqurr\data\cousin_sketch_pio, ran our OLD LJ v2 graph_b (not Jenny yet) on the toy: 1.024 s of audio took 3228.8 ms (RTF 3.15, with DEBUG_TRACE on; the profile total was 2.41 s).
- Quality: SNR 8.88 dB, correlation 0.934, 0 NaN. Loud parts score 15-17 dB; quiet parts are below 0 dB, with a small DC offset.
- The QuantizeInt16 trace lines print nan, but the outputs that follow are fine, so it's probably just the printer.
- The fp32 iSTFT tail (Conv_948, conv1d_117, Exp, Sin/Cos, q16 converts) takes about 0.5 s.
- The old first runner took 20,046 ms with SNR -2.43 dB, so this is about 6x faster.
- Other projects: C:\Users\uqurr\data\graph_b_v2_bench (L1-L8 fusion envs, not built yet) and C:\Users\uqurr\data\cousin_esp32 (his original zip).
- Flashing: pio isn't on PATH, so use the full path, for example:
  & "$env:USERPROFILE\.platformio\penv\Scripts\pio.exe" run -t upload
  & "$env:USERPROFILE\.platformio\penv\Scripts\pio.exe" device monitor -f log2file
  USB CDC drops when RST is pressed, so the sketch repeats its results every loop.

RESTORE THE TOY CAM (its normal object-recognising firmware):
  cd C:\Users\uqurr\Projects\JARVIS\arduino\jarvis_camera
  & "$env:USERPROFILE\.platformio\penv\Scripts\pio.exe" run -e aicamdetect -t upload

TOY WIRING (full details are in memory: /areas/jarvis-toy-wiring.md)
- Board: DFRobot DFR1154 ESP32-S3 AI camera (16 MB flash, 8 MB PSRAM).
- On-board: mic (GPIO 38/39), speaker amp (BCLK 45, LRC 46, DOUT 42), BOOT button GPIO 0.
- WS2812 rings: DIN on pin 43, 16 LEDs. SG90 servo: signal on pin 44.
- Power: a power bank feeds the breadboard 5V/GND rails; the board runs from its own USB-C; the grounds are joined.
- I have male-male, female-female and male-female jumper wires and a breadboard.

NEW HARDWARE (being ordered now, waiting for my cousin's OK)
- My cousin says the ESP32-P4 is better, and any improvement on the S3 gives a much bigger improvement on the P4.
- Basket (Amazon UK, £39.76, free delivery):
  1. Waveshare ESP32-P4-NANO-WIFI6-DB Development Board Kit, £23.99. New P4NRW32X chip (rev 3.x, 400 MHz), 32 MB PSRAM, 16 MB flash, ES8311 codec, mic, 8 ohm 2 W speaker included, ESP32-C5 dual-band WiFi 6 with an antenna. Docs: https://docs.waveshare.com/ESP32-P4-NANO-WIFI6-DB (audio I2S: MCLK 13, SCLK 12, WS 10, DOUT 9, DIN 11; ES8311 on I2C SDA 7, SCL 8).
  2. InnoMaker OV5647 5MP camera, £15.77. Its 15-pin ribbon plugs into the board's MIPI-CSI socket.
- The P4 board needs no breadboard wiring for the voice test: just USB-C to the laptop. The toy stays as it is.
- Firmware for v3.x P4 chips needs ESP-IDF 5.5.3+ (CONFIG_ESP32P4_SELECTS_REV_LESS_V3=n) or Arduino-ESP32 3.3.x.

NEXT STEPS (one at a time)
1. Confirm the board order once my cousin replies. If he wants something else, help me choose.
2. Ask whether the toy is restored (aicamdetect).
   (Kaggle top-up status is unknown; ask me.)
3. Check the Kaggle top-up results: download the newest G, regenerate the 'sleep' and 'please' clips with lead_in 8 and length_scale 1/0.9, and I listen.
4. Build the Jenny pipeline: export ONNX, int8 with keep_fp32_v2 and Jenny calibration, run the 401-sentence exam against v2, then send Jenny's graph_b to my cousin to compile.
5. When the P4 arrives: port his sketch to the P4 (new I2S pins and ES8311 init), then measure RTF and SNR, first with the LJ v2 graph_b, then with Jenny.
6. Write the milestone doc for the Jenny and chip milestone, with questions for my cousin.

Start by scanning memory, then ask me which step I'm on.
