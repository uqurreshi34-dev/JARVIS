"""Jenny (Dioco), the voice Umer trained, as one of JARVIS's voices.

    python tools/test_jenny.py

No model, no espeak, no audio device: her two graphs are stood in for by fakes
whose answers can be worked out by hand, so the arithmetic around them (pace,
pause before speaking, noise, chunked vocoder, seam-tone filter) is checked
exactly. Set JARVIS_TEST_JENNY_FOLDER to a folder made by tools/jenny_pack.py
to also make speech with her real model.

Covers what she needs to sound as in her blind tests (10 Dec 2026): her text
read as in training, the vocoder's chunks stitched with no seam, the 1 kHz
seam tones notched at Q 60, and the same phrase always sounding the same.
"""

import hashlib
import io
import json
import os
import sys
import tempfile
import types
from pathlib import Path

from unittest.mock import patch

import numpy as np
import soundfile as sf


ROOT = Path(__file__).resolve().parents[1]

if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

sys.modules.setdefault("sounddevice", types.ModuleType("sounddevice"))

import jenny_text  # noqa: E402
import voices  # noqa: E402

RESULTS = []


def check(condition, label):
    RESULTS.append((bool(condition), label))
    print(("PASS " if condition else "FAIL ") + label, flush=True)


class _env:
    """Set environment values for a block, and put the old ones back after."""

    def __init__(self, **values):
        self.values = values

    def __enter__(self):
        self.old = {key: os.environ.get(key) for key in self.values}

        for key, value in self.values.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value

    def __exit__(self, *args):
        for key, value in self.old.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value


# ---- reading text as in her training ---------------------------------------------------------

check(jenny_text.pre_phonemize("Mr. Smith  met Dr. Who (twice) .") == "mister smith met doctor who twice.",
      "abbreviations, brackets and spaces are read as in her training")
check(jenny_text.to_ascii("\u201cHi\u201d \u2014 it\u2019s 20\u00b0\u2026") == "\"Hi\" - it's 20 degrees...",
      "curly quotes, dashes, the degree sign and the ellipsis become what she knows")
check(jenny_text.to_ascii("caf\u00e9 na\u00efve") == "cafe naive", "accents are dropped, the letters kept")

money = {
    "It costs $2.": "it costs 2 dollars.",
    "Only $1 left": "only 1 dollar left",
    "$2.50 each": "2 dollars and 50 cents each",
    "\u00a33.50 and \u20ac5": "3 pounds and 50 pence and 5 euros",
    "\u00a30.50": "50 pence",
    "$0.01 or $1.5": "1 cent or 1 dollar and 50 cents",
    "$2.00": "2 dollars",
    "$1,250,000": "1,250,000 dollars",
    "$2.5 million and \u00a33 Billion": "2.5 million dollars and 3 billion pounds",
    "pi is $3.14159": "pi is 3.14159 dollars",
    "US$5, (\u00a310)": "us 5 dollars, 10 pounds",
}
for typed, said in money.items():
    check(jenny_text.pre_phonemize(typed) == said, f"money is said in words: {typed!r} -> {said!r}")

web = {
    "The news is on bbc.co.uk.": "the news is on bbc dot co dot uk.",
    "Email umer@gmail.com now": "email umer at gmail dot com now",
    "See https://github.com/a-b/c_d/.": "see github dot com slash a dash b slash c underscore d.",
    "WWW.SkySports.com, then": "www dot skysports dot com, then",
    "e.g. 3.5 a.m. in the U.S., v1.2.3": "e.g. 3.5 a.m. in the u.s., v1.2.3",
    "a..b @x.com z@.com x.y": "a..b @x.com z@.com x.y",
}
for typed, said in web.items():
    check(jenny_text.pre_phonemize(typed) == said, f"web addresses are said in words: {typed!r} -> {said!r}")

alphabet = {symbol: index for index, symbol in enumerate(["_", " ", ",", ".", "h", "e", "l", "o"])}
check(jenny_text.token_ids("helo", alphabet) == [0, 4, 0, 5, 0, 6, 0, 7, 0],
      "phonemes become her numbers with a blank between each and at both ends")
check(jenny_text.token_ids("hel\u0298o", alphabet, add_blank=False) == [4, 5, 6, 7],
      "a symbol not in her alphabet is dropped, not guessed")
check(jenny_text.most_phonemes(128) == 63, "128 tokens hold 63 phonemes with the blanks")

long = "a" * 40 + ", " + "b" * 40 + ". " + "c" * 30
pieces = jenny_text.split(long, 63)
check(all(len(piece) <= 63 for piece in pieces) and "".join(pieces).replace(" ", "") == long.replace(" ", ""),
      "a long sentence is cut into pieces that each fit, and none of it is lost")
check(pieces[0].endswith(","), "and it is cut at a pause where there is one")
check(jenny_text.split("x" * 150, 63) and all(len(piece) <= 63 for piece in jenny_text.split("x" * 150, 63)),
      "a run with no pause in it is still cut to fit")
check(jenny_text.split("short one.", 63) == ["short one."], "a sentence that fits is left whole")

frames = np.array([3, 1, 5, 2, 1, 4, 6, 1, 2, 3])
check(np.array_equal(jenny_text.retime(frames, 1), frames), "at speed 1 her timing is exactly as in her exam")
quicker = jenny_text.retime(frames, 1.1)
check(abs(quicker.sum() - frames.sum() / 1.1) <= 1 and quicker.min() >= 1,
      f"10% quicker is 10% shorter to a frame ({frames.sum()} -> {quicker.sum()}), no sound under one frame")
check(jenny_text.retime(frames, 0.5).sum() == 2 * frames.sum(), "half speed is exactly twice as long")
check(jenny_text.retime(np.ones(20, dtype=np.int64), 2.0).min() == 1, "a one-frame sound is never dropped")
check(jenny_text.retime([], 1.1).size == 0, "nothing to say stays nothing")

# The notch as scipy.signal.iircomb(16000/16, 60, ftype='notch', fs=16000) makes it.
b0, alpha = jenny_text.comb_coefficients(60)
check(abs(b0 - 0.974482283) < 1e-9 and abs(alpha - 0.948964567) < 1e-9, "the notch at Q 60 is scipy's iircomb")
impulse = np.zeros(64, dtype=np.float32)
impulse[0] = 1
response = jenny_text.comb_notch(impulse, 16, 60)
check(abs(response[0] - b0) < 1e-6 and abs(response[16] - (b0 * alpha - b0)) < 1e-6
      and abs(response[32] - (b0 * alpha * alpha - b0 * alpha)) < 1e-6 and abs(response[1:16]).max() == 0,
      "its impulse response is b0, then b0 x (alpha^k - alpha^(k-1)) every 16 samples, and nothing between")
rate = 16000
seconds = np.arange(rate) / rate
tone = np.sin(2 * np.pi * 3000 * seconds).astype(np.float32)
speech_like = np.sin(2 * np.pi * 3500 * seconds).astype(np.float32)
check(np.abs(jenny_text.comb_notch(tone, 16, 60)[rate // 2:]).max() < 0.01, "a 3 kHz seam tone is removed")
check(np.abs(jenny_text.comb_notch(speech_like, 16, 60)[rate // 2:]).max() > 0.95,
      "a sound between the tones (3.5 kHz) is kept")
check(jenny_text.comb_notch(tone, 16, 0) is not None and np.allclose(jenny_text.comb_notch(tone, 16, 0), tone),
      "Q 0 turns the filter off")
check(jenny_text.comb_notch(np.zeros(0, dtype=np.float32), 16, 60).size == 0, "an empty sound stays empty")


# ---- heteronyms: "she saves lives", "Umer lives here" ------------------------------------------
# espeak and spaCy stood in for: espeak says "lives" one way after "the" (a noun) and another after "he",
# "they" or "I have" (a verb); "am" differs only without stress (rhythm), so it is never touched.

STRESS = "\u02c8"
NOUN, VERB = "l" + STRESS + "aivz", "l" + STRESS + "ivz"


class _Espeak:
    def __init__(self):
        self.asked = 0

    def phonemize(self, lines, strip=True, njobs=1):
        self.asked += 1
        out = []

        for line in lines:
            *_, word = line.split()

            if word == "lives":
                word = NOUN if line.startswith("the ") else VERB
            elif word == "am":
                word = "am" if line.startswith("the ") else "\u0259m"
            else:
                word = STRESS + word

            out.append("x " + word)

        return out


TAGS = {"saves": "VBZ", "lives": None, "Umer": "NNP", "she": "PRP", "here": "RB", "I": "PRP", "am": "VBP"}


def _tagger(words):
    tags = []

    for index, word in enumerate(words):
        if word == "lives":
            tags.append("NNS" if index and words[index - 1] == "saves" else "VBZ")
        else:
            tags.append(TAGS.get(word, "XX"))

    return tags


speaker = _Espeak()
resolve = jenny_text.heteronyms(";:,.!? ", "unused", backend=speaker, tagger=_tagger)
check(resolve("She saves lives.", "\u0283i s" + STRESS + "eivz " + VERB + ".") ==
      "\u0283i s" + STRESS + "eivz " + NOUN + ".", "'she saves lives': lives is a noun, said with a long i")
check(resolve("Umer lives here", "umer " + NOUN + " h" + STRESS + "i\u0259") == "umer " + VERB + " h" + STRESS + "i\u0259",
      "'Umer lives here': lives is a verb, said with a short i")
check(resolve("Umer lives here", "umer " + VERB + " h" + STRESS + "i\u0259") == "umer " + VERB + " h" + STRESS + "i\u0259",
      "a word espeak already said right is left alone")
check(resolve("I am", "a\u026a \u0259m") == "a\u026a \u0259m", "a word that only changes rhythm ('am') is never touched")
asked = speaker.asked
resolve("She saves lives.", "\u0283i s" + STRESS + "eivz " + VERB + ".")
check(speaker.asked == asked, "espeak is asked about each word once, then remembered")
check(jenny_text.heteronyms(";:,.!? ", "no_such_model_xx", backend=speaker) is None,
      "without spaCy or its model, there is no heteronym step: espeak's own reading is used")

try:
    import spacy  # noqa: F401

    real_tagger = jenny_text.heteronyms(";:,.!?\u00a1\u00bf\u2014\u2026\"\u00ab\u00bb\u201c\u201d ", "en_core_web_md")
except Exception as error:
    real_tagger = None
    print(f"SKIP heteronyms with spaCy and espeak for real ({error})")

if real_tagger:
    reader = jenny_text.espeak()
    saves = real_tagger("She saves lives.", reader("she saves lives."))
    lives = real_tagger("Umer lives here.", reader("umer lives here."))
    check(saves.split()[-1].rstrip(".") != lives.split()[1],
          f"for real: 'saves lives' ({saves.split()[-1]}) and 'Umer lives' ({lives.split()[1]}) are said differently")
    have_read = real_tagger("I have read it.", reader("i have read it."))
    please_read = real_tagger("Please read it.", reader("please read it."))
    check(have_read.split()[2] != please_read.split()[1],
          f"for real: 'I have read' ({have_read.split()[2]}) and 'please read' ({please_read.split()[1]}) differ")
else:
    print("SKIP heteronyms for real (spaCy's en_core_web_md is not installed)")


# ---- her two graphs, stood in for -------------------------------------------------------------

T_MAX, CHANNELS, CHUNK, CTX, HOP = 16, 4, 4, 2, 8


class _Input:
    def __init__(self, shape):
        self.shape = shape


class _Encoder:
    """graph_a: every token lasts exp(logw) = 2 frames, its frame mean is its id, its spread exp(-30)."""

    def get_inputs(self):
        return [_Input([1, T_MAX]), _Input([1, 1, T_MAX])]

    def run(self, outputs, feeds):
        ids = feeds["x_ids"].astype(np.float32)
        m_p = np.repeat(ids[:, None, :], CHANNELS, axis=1)
        logs_p = np.full_like(m_p, -30.0)
        logw = np.full((1, 1, T_MAX), np.log(2.0), dtype=np.float32)
        return [m_p, logs_p, logw]


class _Vocoder:
    """graph_b: each frame becomes HOP samples equal to its first channel, so stitching is exact."""

    calls = 0

    def get_inputs(self):
        return [_Input([1, CHANNELS, CHUNK + 2 * CTX])]

    def run(self, outputs, feeds):
        _Vocoder.calls += 1
        frames = feeds["z_p"][0, 0]
        return [np.repeat(frames, HOP)[None, None, :].astype(np.float32)]


def _pack(folder, **changes):
    """A folder as tools/jenny_pack.py leaves it, with stand-in graph files."""
    files = {}

    for name in ("graph_a.onnx", "graph_b.onnx"):
        path = os.path.join(folder, name)

        with open(path, "wb") as handle:
            handle.write(name.encode())

        files[name] = hashlib.sha256(name.encode()).hexdigest()

    manifest = {"name": "Jenny (Dioco)", "symbols": ["_", " ", "h", "e", "l", "o", "."], "sample_rate": rate,
                "hop": HOP, "add_blank": False, "chunk": CHUNK, "ctx": CTX, "length_scale": 1.0,
                "noise_scale": 0.667, "lead_in": 0, "seam_period": 16, "notch_q": 0, "files": files,
                "id": "f" * 64}
    manifest.update(changes)

    with open(os.path.join(folder, voices.JENNY_MANIFEST), "w", encoding="utf-8") as handle:
        json.dump(manifest, handle)

    return folder


def _jenny(folder, speed=1.0, heteronyms=None):
    voice = voices.Jenny(folder=folder, speed=speed)
    ok = voice.load(folder=folder, sessions=(_Encoder(), _Vocoder()), phonemes=lambda text: text,
                    heteronyms=heteronyms)
    return voice, ok


with tempfile.TemporaryDirectory() as folder:
    voice, ok = _jenny(_pack(folder))
    check(ok and voice.ready(), f"Jenny loads from a packed folder: {voice.error()}")

    audio, sample_rate = voice._sentence("hello")
    ids = [2, 3, 4, 4, 5]
    expected = np.repeat(np.array(ids, dtype=np.float32), 2 * HOP)
    check(sample_rate == rate, "she speaks at her own 16 kHz")
    check(len(audio) == len(expected) and np.abs(audio - expected).max() < 1e-4,
          "every token lasts its frames and the vocoder's chunks join with no seam")
    check(np.array_equal(voice._sentence("hello")[0], audio), "the same phrase always sounds the same")

    slow, _ = _jenny(folder, speed=0.5)
    check(len(slow._sentence("hello")[0]) == 2 * len(audio), "half speed makes her twice as long")
    check(voices.Jenny(folder=folder, speed=0.5).voice_id() != voices.Jenny(folder=folder).voice_id()
          and voice.voice_id().startswith("jenny:ffff"),
          "the cache tells her model and pace apart, so a new one is not mixed with the old")

with tempfile.TemporaryDirectory() as folder:
    seen = []
    voice, _ = _jenny(_pack(folder), heteronyms=lambda text, phonemes: seen.append((text, phonemes)) or "oleh")
    reread, _ = voice._sentence("Hello")
    plain, _ = _jenny(_pack(tempfile.mkdtemp()))
    check(seen == [("Hello", "hello")] and len(reread) == len(plain._sentence("oleh")[0]),
          "her sentence is read with its capitals for the part of speech, and the reading is what she says")

with tempfile.TemporaryDirectory() as folder:
    voice, _ = _jenny(_pack(folder, lead_in=3))
    audio, _ = voice._sentence("hello")
    check(np.abs(audio[:5 * HOP] - 2.0).max() < 1e-4 and len(audio) == (10 + 3) * HOP,
          "she waits lead_in frames before the first word, as in her exam")

with tempfile.TemporaryDirectory() as folder:
    voice, _ = _jenny(_pack(folder, add_blank=False))
    _Vocoder.calls = 0
    audio, _ = voice._sentence("hello. hello. hello. hello.")
    gap = int(rate * voices.JENNY_PIECE_GAP_SECONDS)
    check(len(audio) > 0 and _Vocoder.calls > 0, "a sentence longer than one pass is spoken in pieces")
    check(np.count_nonzero(audio == 0) >= gap, "with a short pause between the pieces")

with tempfile.TemporaryDirectory() as folder:
    voice, _ = _jenny(_pack(folder, notch_q=60))
    plain, _ = _jenny(_pack(tempfile.mkdtemp(), notch_q=0))
    filtered = voice._sentence("hello")[0]
    check(not np.allclose(filtered, plain._sentence("hello")[0]) and np.isfinite(filtered).all(),
          "the seam-tone filter is applied to what she says")

with tempfile.TemporaryDirectory() as folder:
    _pack(folder)

    with open(os.path.join(folder, "graph_b.onnx"), "ab") as handle:
        handle.write(b"changed")

    voice, ok = _jenny(folder)
    check(not ok and "SHA-256" in (voice.error() or ""), "a model file that does not match jenny.json is not used")

with tempfile.TemporaryDirectory() as folder:
    voice, ok = _jenny(_pack(folder, chunk=CHUNK * 2))
    check(not ok and "chunk" in (voice.error() or ""), "a graph_b that does not take chunk + 2 x ctx is refused")

with tempfile.TemporaryDirectory() as folder:
    voice, ok = _jenny(folder)
    check(not ok and "jenny_pack" in (voice.error() or ""), "with no files, the error says how to put them there")
    _pack(folder)
    os.remove(os.path.join(folder, "graph_a.onnx"))
    voice, ok = _jenny(folder)
    check(not ok and "graph_a.onnx is missing" in (voice.error() or ""), "a missing graph is named")

with tempfile.TemporaryDirectory() as folder:
    with open(os.path.join(folder, voices.JENNY_MANIFEST), "w", encoding="utf-8") as handle:
        json.dump({"symbols": []}, handle)

    try:
        voices.jenny_manifest(folder)
        check(False, "a jenny.json missing settings is refused")
    except ValueError as error:
        check("sample_rate" in str(error) and "files.graph_a.onnx" in str(error),
              "a jenny.json missing settings is refused, naming what is missing")

with tempfile.TemporaryDirectory() as folder:
    voice, _ = _jenny(_pack(folder))
    data, timings = voice.mp3("hello. hello.")
    check(sf.info(io.BytesIO(data)).duration > 0 and len(timings) == 2, "she makes MP3 like Kokoro, a sentence each")


# ---- one of JARVIS's voices -------------------------------------------------------------------

check("jenny" in voices.ENGINES and "jenny" in voices.LOCAL and voices.LABELS["jenny"] == "JENNY",
      "Jenny is one of the voices, made on this PC")
check(voices.local("jenny") is voices.jenny and voices.local() is voices.kokoro
      and voices.local("kokoro") is voices.kokoro, "each local voice is its own, and Kokoro is the stand-in")
check(voices.STAND_IN == "kokoro", "Kokoro stands in when any other voice fails, Jenny included")
check(voices.spoken("jenny") == "Jenny", "she is called Jenny aloud")

for said in ("use jenny", "Jarvis, switch to Jenny please", "use the jenny voice", "switch your voice to jenny"):
    check(voices.switch_asked(said) == "jenny", f"{said!r} switches to Jenny")

# A voice chosen aloud is kept in voice.json and wins over .env (on Umer's PC, "use Fable" was), so only
# .env is asked here.
with _env(JARVIS_VOICE_ENGINE="jenny"), patch.object(voices, "chosen", lambda: None):
    check(voices.engine() == "jenny", "JARVIS_VOICE_ENGINE=jenny chooses her")

with tempfile.TemporaryDirectory() as folder, _env(JARVIS_JENNY_FOLDER=folder):
    check(voices.jenny_folder() == folder, "JARVIS_JENNY_FOLDER says where her files are")
    check("not set up" in (voices.ready("jenny") or ""), "with no files, 'use Jenny' says she is not set up")
    _pack(folder)
    check(voices.ready("jenny") is None, "once packed, she is ready to switch to")

with _env(JARVIS_JENNY_FOLDER=None, LOCALAPPDATA=os.path.join("C:", "Users", "x", "AppData", "Local")):
    check(voices.jenny_folder().endswith(os.path.join("JARVIS", "jenny")),
          "by default her files sit beside Kokoro's in LOCALAPPDATA")


# ---- tools/jenny_pack.py --------------------------------------------------------------------

sys.path.insert(0, str(ROOT / "tools"))
import jenny_pack  # noqa: E402

with tempfile.TemporaryDirectory() as work:
    onnx, mb, out = (os.path.join(work, name) for name in ("onnx", "mb", "out"))
    os.makedirs(onnx)
    os.makedirs(os.path.join(mb, "text"))

    for name, body in (("graph_a.onnx", b"a"), ("graph_b.onnx", b"b"), ("graph_b.onnx.data", b"weights")):
        with open(os.path.join(onnx, name), "wb") as handle:
            handle.write(body)

    with open(os.path.join(mb, "text", "symbols.py"), "w", encoding="utf-8") as handle:
        handle.write("_pad = '_'\nsymbols = [_pad] + list(' hel')\n")

    config = {"data": {"sampling_rate": 16000, "hop_length": 256, "add_blank": True,
                       "text_cleaners": ["english_cleaners2"]},
              "model": {"mb_istft_vits": True, "subbands": 4, "gen_istft_hop_size": 4}}

    with open(os.path.join(work, "config.json"), "w", encoding="utf-8") as handle:
        json.dump(config, handle)

    jenny_pack.main(["--onnx_dir", onnx, "--config", os.path.join(work, "config.json"), "--mb_repo", mb,
                     "--out", out])

    with open(os.path.join(out, voices.JENNY_MANIFEST), encoding="utf-8") as handle:
        manifest = json.load(handle)

    check(sorted(manifest["files"]) == ["graph_a.onnx", "graph_b.onnx", "graph_b.onnx.data"]
          and manifest["files"]["graph_b.onnx.data"] == hashlib.sha256(b"weights").hexdigest(),
          "the pack copies her files, the external weights included, each with its SHA-256")
    check(manifest["symbols"] == ["_", " ", "h", "e", "l"], "her alphabet comes from the MB repo, in order")
    check(manifest["pos_model"] is None and manifest["punctuation"] == "",
          "trained without the heteronym step (english_cleaners2): none in JARVIS either")
    check(manifest["seam_period"] == 16 and manifest["notch_q"] == 60 and manifest["lead_in"] == 8
          and manifest["length_scale"] == 1.1111 and manifest["chunk"] == 64 and manifest["ctx"] == 16,
          "her measured settings are written: seam 16, Q 60, lead-in 8, 90% pace, chunks of 64 with 16 either side")
    check(voices.jenny_manifest(out)["name"] == "Jenny (Dioco)", "and JARVIS accepts what it wrote")
    check(manifest["address"] == "boss" and voices.Jenny(folder=out).address() == "boss",
          "she calls Umer boss unless packed with another word")

    for bad in ("<b>boss</b>", "boss!", "", "one two three"):
        try:
            jenny_pack.main(["--onnx_dir", onnx, "--config", os.path.join(work, "config.json"), "--mb_repo", mb,
                             "--out", out, "--address", bad])
            check(False, f"--address {bad!r} is refused")
        except SystemExit as error:
            check("--address" in str(error), f"--address {bad!r} is refused: only a word or two of letters")

    with open(os.path.join(mb, "text", "symbols.py"), "w", encoding="utf-8") as handle:
        handle.write("_pad = '_'\n_punctuation = ',. '\nsymbols = [_pad] + list(_punctuation) + list('hel')\n")

    with open(os.path.join(mb, "text", "cleaners.py"), "w", encoding="utf-8") as handle:
        handle.write("x = 1\n_SPACY_MODEL = \"en_core_web_md\"\n")

    config["data"]["text_cleaners"] = ["english_cleaners3"]

    with open(os.path.join(work, "config.json"), "w", encoding="utf-8") as handle:
        json.dump(config, handle)

    jenny_pack.main(["--onnx_dir", onnx, "--config", os.path.join(work, "config.json"), "--mb_repo", mb,
                     "--out", out])

    with open(os.path.join(out, voices.JENNY_MANIFEST), encoding="utf-8") as handle:
        manifest = json.load(handle)

    check(manifest["pos_model"] == "en_core_web_md" and manifest["punctuation"] == ",. ",
          "trained with it (english_cleaners3): the same spaCy model and her punctuation are written")

    config["data"]["text_cleaners"] = ["basic_cleaners"]

    with open(os.path.join(work, "config.json"), "w", encoding="utf-8") as handle:
        json.dump(config, handle)

    try:
        jenny_pack.main(["--onnx_dir", onnx, "--config", os.path.join(work, "config.json"), "--mb_repo", mb,
                         "--out", out])
        check(False, "a model read with other cleaners is refused")
    except SystemExit as error:
        check("text_cleaners" in str(error), "a model read with other cleaners is refused")


# ---- what she calls Umer -----------------------------------------------------------------------

with tempfile.TemporaryDirectory() as folder:
    _pack(folder, address="boss")
    boss = voices.Jenny(folder=folder)

    with patch.object(voices, "jenny", boss):
        check(voices.address("jenny") == "boss" and voices.address("kokoro") == "sir"
              and voices.address("google") == "sir", "Jenny calls him boss; Fable, Google and the rest sir")

        for written, said in (("Done, sir.", "Done, boss."), ("Sir, the door is open.", "Boss, the door is open."),
                              ("YES SIR", "YES BOSS"), ("Good evening sir", "Good evening boss"),
                              ("Yes sir. Sir, really.", "Yes boss. Boss, really."),
                              ("Sir Keir Starmer spoke today, sir.", "Sir Keir Starmer spoke today, boss."),
                              ("The sirloin, sir, and the siren.", "The sirloin, boss, and the siren."),
                              ("sir_notes.txt is saved, sir.", "sir_notes.txt is saved, boss."),
                              ("", ""), ("Nothing to change.", "Nothing to change.")):
            check(voices.addressed(written, "jenny") == said, f"{written!r} in her voice is {said!r}")

        check(voices.addressed("Done, sir.", "kokoro") == "Done, sir.", "in Fable's voice it stays sir")
        check(voices.addressed(None, "jenny") is None, "no reply is left alone")
        check(set(voices.addresses()) == {"sir", "boss"}, "every voice's word is known")

        with _env(GOOGLE_TTS_API_KEY="g"):
            for said in ("use fable boss", "switch to jenny sir", "use google boss"):
                check(voices.switch_asked(said) in ("kokoro", "jenny", "google"),
                      f"{said!r} switches, whichever word he is called")

with tempfile.TemporaryDirectory() as folder:
    _pack(folder)
    check(voices.Jenny(folder=folder).address() == "sir", "a jenny.json from before this setting keeps sir")
    _pack(folder, address="boss; rm -rf")
    check(voices.Jenny(folder=folder).address() == "sir", "a word that is not letters is never spoken")
    check(voices.Jenny(folder=tempfile.mkdtemp()).address() == "sir", "no files: sir")


# ---- her real model ---------------------------------------------------------------------------

real_folder = os.getenv("JARVIS_TEST_JENNY_FOLDER")

if real_folder:
    real = voices.Jenny(folder=real_folder)
    check(real.load(), f"the real Jenny loads: {real.error()}")
    data, timings = real.mp3("Good evening, boss. The street is quiet.")
    seconds = sf.info(io.BytesIO(data)).duration
    check(seconds > 1.5 and len(timings) == 2, f"and speaks two sentences ({seconds:.1f}s of speech)")
else:
    print("SKIP Jenny for real (set JARVIS_TEST_JENNY_FOLDER to a folder made by tools/jenny_pack.py)")


failed = [label for ok, label in RESULTS if not ok]
print(f"\n{len(RESULTS) - len(failed)} of {len(RESULTS)} passed")
sys.exit(1 if failed else 0)
