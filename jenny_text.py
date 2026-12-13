"""Jenny (Dioco): reading text the way her model was trained to, and the filter her sound needs.

Jenny is the voice Umer trained (MB-iSTFT-VITS, 16 kHz) on the Jenny dataset by Dioco. The dataset
allows commercial use, with the voice called "Jenny" and, where practical, "Jenny (Dioco)".

Nothing here loads a model: voices.Jenny does that. This module is the part that must match her
training exactly, kept apart so it can be tested without one:

    pre_phonemize   the text clean-up done before espeak, as in her training (english_cleaners2)
    espeak          the phonemizer settings she was trained with
    token_ids       phonemes -> her alphabet's numbers, with the blanks between them
    split           phonemes too long for one pass cut into pieces, at a pause where possible
    retime          her pace, changed evenly across a sentence (JARVIS_JENNY_SPEED)
    comb_notch      removes the faint steady tones her vocoder leaves at every multiple of
                    sample_rate / seam period (1 kHz for her); measured and tuned 10 Dec 2026

A part-of-speech fix for heteronyms ("read", "lives") was used in her training data
(english_cleaners3). It needs spaCy and a 40 MB English model, so it is not done here: espeak's own
reading is used, as Kokoro does.
"""

import logging
import re
import unicodedata

import numpy as np


# ---- text, as in her training (MB_iSTFT_VITS text/cleaners.py, MIT licence, Keith Ito) ----------

_ABBREVIATIONS = [(re.compile(r"\b%s\." % short, re.IGNORECASE), long) for short, long in (
    ("mrs", "missus"), ("mr", "mister"), ("dr", "doctor"), ("st", "saint"), ("co", "company"),
    ("jr", "junior"), ("maj", "major"), ("gen", "general"), ("drs", "doctors"), ("rev", "reverend"),
    ("lt", "lieutenant"), ("hon", "honorable"), ("sgt", "sergeant"), ("capt", "captain"),
    ("esq", "esquire"), ("ltd", "limited"), ("col", "colonel"), ("ft", "fort"),
)]

# Brackets carry no sound and are not in her alphabet.
_BRACKETS = re.compile(r"[\[\]\(\)\{\}<>]")
_SPACE_BEFORE_PUNCTUATION = re.compile(r"\s+([;:,.!?])")
_WHITESPACE = re.compile(r"\s+")

# What her training's ASCII step made of the characters a reply most often holds.
_TO_ASCII = str.maketrans({
    "\u2018": "'", "\u2019": "'", "\u201a": "'", "\u201b": "'",
    "\u201c": '"', "\u201d": '"', "\u201e": '"', "\u00ab": '"', "\u00bb": '"',
    "\u2013": "-", "\u2014": "-", "\u2212": "-", "\u2026": "...", "\u00a0": " ",
    "\u00d7": "x", "\u00b0": " degrees",
})


def to_ascii(text):
    """[text] in plain ASCII: quotes and dashes made plain, accents dropped, anything else left out."""
    text = str(text).translate(_TO_ASCII)
    text = unicodedata.normalize("NFKD", text)
    return text.encode("ascii", "ignore").decode("ascii")


def pre_phonemize(text):
    """Everything done to the text before espeak reads it, in her training's order."""
    text = to_ascii(text).lower()

    for pattern, replacement in _ABBREVIATIONS:
        text = pattern.sub(replacement, text)

    text = _BRACKETS.sub("", text)
    text = _SPACE_BEFORE_PUNCTUATION.sub(r"\1", text)
    return _WHITESPACE.sub(" ", text).strip()


def espeak():
    """A function reading clean text into phonemes with espeak-ng, set as in her training."""
    import espeakng_loader
    from phonemizer.backend import EspeakBackend
    from phonemizer.backend.espeak.wrapper import EspeakWrapper

    EspeakWrapper.set_library(espeakng_loader.get_library_path())
    EspeakWrapper.set_data_path(espeakng_loader.get_data_path())

    quiet = logging.getLogger("jarvis.jenny.phonemizer")
    quiet.setLevel(logging.ERROR)

    backend = EspeakBackend("en-us", preserve_punctuation=True, with_stress=True,
                            language_switch="remove-flags", words_mismatch="ignore", logger=quiet)
    return lambda text: _WHITESPACE.sub(" ", backend.phonemize([text], strip=True, njobs=1)[0]).strip()


def token_ids(phonemes, alphabet, add_blank=True):
    """Her alphabet's numbers for [phonemes] (symbols she does not know are left out), with a blank
    (0) before, between and after them when she was trained with blanks."""
    known = [alphabet[symbol] for symbol in phonemes if symbol in alphabet]

    if not add_blank:
        return known

    spaced = [0] * (len(known) * 2 + 1)
    spaced[1::2] = known
    return spaced


def most_phonemes(max_tokens, add_blank=True):
    """How many phonemes fit in [max_tokens] once the blanks are added."""
    return (max_tokens - 1) // 2 if add_blank else max_tokens


_PAUSES = ",;:.!?"


def split(phonemes, limit):
    """[phonemes] in pieces of at most [limit] symbols, cut at a word gap after a pause (comma, full
    stop...) where one fits, else at the last word gap that fits, else wherever the limit falls."""
    rest = phonemes.strip()
    pieces = []

    while len(rest) > limit:
        gaps = [index for index in range(1, limit + 1) if index < len(rest) and rest[index] == " "]
        after_pause = [index for index in gaps if rest[index - 1] in _PAUSES]
        cut = (after_pause or gaps or [limit])[-1]
        pieces.append(rest[:cut].strip())
        rest = rest[cut:].strip()

    if rest:
        pieces.append(rest)

    return [piece for piece in pieces if piece]


# ---- the seam tones -------------------------------------------------------------------------------

def retime(frames, speed):
    """Her frame counts per token, the whole timeline sped up evenly by [speed] (1.05 = 5% quicker).

    Her model rounds every token up to whole frames, which adds about a third to her length and does not
    shrink with a smaller length_scale, so pace is changed here instead: the rounded timeline is scaled and
    rounded again where each token ends, so the total is right to a frame and no token goes under one frame.
    At speed 1 the frames are returned as they are, exactly as measured in her exam.
    """
    frames = np.asarray(frames, dtype=np.int64)

    if speed == 1 or frames.size == 0:
        return frames

    ends = np.round(np.concatenate([[0], np.cumsum(frames)]) / speed).astype(np.int64)
    return np.maximum(np.diff(ends), 1)


def comb_coefficients(q):
    """(b0, alpha) of a comb notch whose every notch is 1/[q] of the spacing between them, as
    scipy.signal.iircomb(ftype="notch") makes it: y[n] = b0 * (x[n] - x[n-N]) + alpha * y[n-N]."""
    beta = np.tan(np.pi / (2.0 * float(q)))
    return 1.0 / (1.0 + beta), (1.0 - beta) / (1.0 + beta)


def comb_notch(audio, period, q):
    """[audio] with the tones at every multiple of sample_rate / [period] taken out.

    The model builds its sound from bands joined every [period] samples (subbands x the iSTFT hop),
    and the joins leave faint steady tones at exactly those multiples. One multiply-add a sample;
    the same filter the chip uses. [q] 0 or less leaves the audio as it is.
    """
    audio = np.asarray(audio, dtype=np.float32).reshape(-1)

    if not q or q <= 0 or period < 2 or not len(audio):
        return audio

    b0, alpha = comb_coefficients(q)
    count = len(audio)
    rows = np.concatenate([audio.astype(np.float64), np.zeros((-count) % period)]).reshape(-1, period)
    out = np.empty_like(rows)
    last_in = np.zeros(period)
    last_out = np.zeros(period)

    for index, row in enumerate(rows):
        last_out = b0 * (row - last_in) + alpha * last_out
        out[index] = last_out
        last_in = row

    return out.reshape(-1)[:count].astype(np.float32)
