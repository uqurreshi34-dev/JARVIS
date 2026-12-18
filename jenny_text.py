"""Jenny (Dioco): reading text the way her model was trained to, and the filter her sound needs.

Jenny is the voice Umer trained (MB-iSTFT-VITS, 16 kHz) on the Jenny dataset by Dioco. The dataset
allows commercial use, with the voice called "Jenny" and, where practical, "Jenny (Dioco)".

Nothing here loads a model: voices.Jenny does that. This module is the part that must match her
training exactly, kept apart so it can be tested without one:

    pre_phonemize   the text clean-up done before espeak, as in her training (english_cleaners2),
                    after money and web addresses are spelled out ("$2.50" -> "2 dollars and 50
                    cents", "bbc.co.uk" -> "bbc dot co dot uk")
    espeak          the phonemizer settings she was trained with
    token_ids       phonemes -> her alphabet's numbers, with the blanks between them
    split           phonemes too long for one pass cut into pieces, at a pause where possible
    retime          her pace, changed evenly across a sentence (JARVIS_JENNY_SPEED)
    comb_notch      removes the faint steady tones her vocoder leaves at every multiple of
                    sample_rate / seam period (1 kHz for her); measured and tuned 10 Dec 2026
    heteronyms      "read", "lives" and the like said by their part of speech, as in her training
                    (english_cleaners3), with spaCy's English model; espeak's own reading without it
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


# ---- money --------------------------------------------------------------------------------------
# espeak reads "$2" as "dollar two", and the ASCII step drops "\u00a3", so an amount with a currency sign
# is spelled out first: "$2" -> "2 dollars", "\u00a33.50" -> "3 pounds and 50 pence", "$2 million" ->
# "2 million dollars". Each sign's words: (one, many, one hundredth, many hundredths).
_MONEY_WORDS = {
    "$": ("dollar", "dollars", "cent", "cents"),
    "\u00a3": ("pound", "pounds", "penny", "pence"),
    "\u20ac": ("euro", "euros", "cent", "cents"),
}
_MONEY = re.compile(r"([%s])(\d+(?:,\d{3})*)(?:\.(\d+))?(?:\s+(thousand|million|billion|trillion)\b)?"
                    % "".join(_MONEY_WORDS), re.ASCII | re.IGNORECASE)


def _spell_money(match):
    one, many, hundredth, hundredths = _MONEY_WORDS[match.group(1)]
    whole, fraction, scale = match.group(2), match.group(3), match.group(4)

    if scale:
        parts = [f"{whole}{'.' + fraction if fraction else ''} {scale} {many}"]
    elif fraction is not None and len(fraction) > 2:
        parts = [f"{whole}.{fraction} {many}"]
    else:
        parts = []
        if fraction is None or int(whole.replace(",", "")):
            parts.append(f"{whole} {one if whole == '1' else many}")

        small = int(fraction.ljust(2, "0")) if fraction else 0
        if small:
            parts.append(f"{small} {hundredth if small == 1 else hundredths}")

    said = " and ".join(parts) or f"0 {many}"
    before = match.string[match.start() - 1:match.start()]
    return (" " if before.isascii() and before.isalnum() else "") + said


def spell_money(text):
    """[text] with each amount after a currency sign said in words, the way people say it."""
    return _MONEY.sub(_spell_money, str(text))


# ---- web and email addresses ----------------------------------------------------------------------
# espeak reads "bbc.co.uk" as one made-up word and says nothing for the dots, so an address is said the
# way people say it: "bbc dot co dot uk", "umer at gmail dot com", "github dot com slash jarvis". An
# address is a run of letters, digits and ._-@/ with two or more dot-separated names, the last of them
# letters only (2+), so "3.50", "e.g." and "U.S." are left alone. Dots, slashes and dashes at the end
# of the run are not part of it: "Visit bbc.co.uk." keeps its full stop. "http(s)://" and a closing
# slash are not said.
_WEB_SAID = {".": " dot ", "@": " at ", "/": " slash ", "-": " dash ", "_": " underscore "}
_WEB_NAME = set("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-")
_WEB_RUN = _WEB_NAME | set("_.@/")
_WEB_SCHEMES = ("https://", "http://")


def _web_address(run):
    """Whether [run] (no trailing ./-_@) is a web or email address."""
    local, at, rest = run.rpartition("@")
    if at and (not local or "@" in local or "/" in local):
        return False
    host, _, path = rest.partition("/")
    names = host.split(".")
    if len(names) < 2 or not all(names) or not all(set(name) <= _WEB_NAME for name in names):
        return False
    last = names[-1]
    if len(last) < 2 or not (last.isascii() and last.isalpha()):
        return False
    return not path or all(path.split("/"))


def spell_web(text):
    """[text] with each web or email address said in words, the way people say it."""
    text, out, i = str(text), [], 0
    while i < len(text):
        if i and text[i - 1] in _WEB_RUN:  # inside a run already passed over
            out.append(text[i])
            i += 1
            continue
        start = i
        scheme = next((s for s in _WEB_SCHEMES if text[i:i + len(s)].lower() == s), "")
        j = i + len(scheme)
        end = j
        while end < len(text) and text[end] in _WEB_RUN:
            end += 1
        stop = end
        while stop > j and text[stop - 1] in "./-_@":
            stop -= 1
        if stop > j and _web_address(text[j:stop]):
            out.append("".join(_WEB_SAID.get(c, c) for c in text[j:stop]))
            out.append(text[stop:end].replace("/", ""))  # a closing slash is not said
            i = end
        else:
            out.append(text[start])
            i = start + 1
    return "".join(out)


def pre_phonemize(text):
    """Everything done to the text before espeak reads it, in her training's order (money and web
    addresses first)."""
    text = to_ascii(spell_web(spell_money(text))).lower()

    for pattern, replacement in _ABBREVIATIONS:
        text = pattern.sub(replacement, text)

    text = _BRACKETS.sub("", text)
    text = _SPACE_BEFORE_PUNCTUATION.sub(r"\1", text)
    return _WHITESPACE.sub(" ", text).strip()


def espeak_backend():
    """espeak-ng (the library espeakng_loader ships), set as in her training."""
    import espeakng_loader
    from phonemizer.backend import EspeakBackend
    from phonemizer.backend.espeak.wrapper import EspeakWrapper

    EspeakWrapper.set_library(espeakng_loader.get_library_path())
    EspeakWrapper.set_data_path(espeakng_loader.get_data_path())

    quiet = logging.getLogger("jarvis.jenny.phonemizer")
    quiet.setLevel(logging.ERROR)

    return EspeakBackend("en-us", preserve_punctuation=True, with_stress=True,
                         language_switch="remove-flags", words_mismatch="ignore", logger=quiet)


def espeak(backend=None):
    """A function reading clean text into phonemes with espeak-ng, set as in her training."""
    backend = backend or espeak_backend()
    return lambda text: _WHITESPACE.sub(" ", backend.phonemize([text], strip=True, njobs=1)[0]).strip()


# ---- heteronyms ------------------------------------------------------------------------------
# Words spelled alike but said differently by part of speech ("she saves lives" and "Umer lives here",
# "I have read it"), read as in her training (english_cleaners3). Nothing here lists words: spaCy tags
# each word's part of speech, and espeak is asked how it says the word in a short phrase that forces
# that part of speech. A word espeak says one way in every phrase is left exactly as espeak gave it.

_CARRIERS = {
    "NN": "the {}",
    "JJ": "the {}",
    "VBZ": "he {}",
    "VBD": "I have {}",
    "VBN": "I have {}",
    "VBP": "they {}",
    "VB": "they {}",
}
_TAG_ORDER = ("VBZ", "VBD", "VBN", "VBP", "VB", "NN", "JJ")
_TOKEN = re.compile(r"[A-Za-z]+(?:'[A-Za-z]+)?|\d+|[^\sA-Za-z\d]")
_WORD = re.compile(r"^[A-Za-z]+(?:'[A-Za-z]+)?$")
_PRIMARY_STRESS = "\u02c8"

# Words whose readings are remembered; past this the memory starts again (a long run meets few new ones).
_MOST_FORMS = 5000


def _carrier_for(tag):
    for prefix in _TAG_ORDER:
        if tag.startswith(prefix):
            return _CARRIERS[prefix]

    return None


def heteronyms(punctuation, model, backend=None, tagger=None):
    """A function (text, phonemes) -> phonemes with heteronyms read by their part of speech, or None
    when spaCy or its English [model] is not installed (espeak's own reading is used then).

    [punctuation] is her alphabet's punctuation (stripped from a word's end when matching it);
    [backend] and [tagger] (words -> Penn tags) replace espeak and spaCy in tests.
    """
    if tagger is None:
        try:
            import spacy
            from spacy.tokens import Doc

            nlp = spacy.load(model, exclude=["ner", "lemmatizer"])
        except (ImportError, OSError):
            return None

        # The words kept whole, so each tag lines up with its word.
        tagger = lambda words: [token.tag_ for token in nlp(Doc(nlp.vocab, words=list(words)))]

    backend = backend or espeak_backend()
    trailing = "".join(mark for mark in punctuation if mark != " ")
    carriers = sorted(set(_CARRIERS.values()))
    remembered = {}

    def forms(word):
        """{carrier: espeak's reading of [word] in that carrier}."""
        key = word.lower()

        if key not in remembered:
            if len(remembered) >= _MOST_FORMS:
                remembered.clear()

            said = backend.phonemize([carrier.format(key) for carrier in carriers], strip=True, njobs=1)
            remembered[key] = {carrier: out.split()[-1] for carrier, out in zip(carriers, said) if out.split()}

        return remembered[key]

    def resolve(text, phonemes):
        words = _TOKEN.findall(to_ascii(text))
        out = phonemes.split(" ")
        cursor = 0

        for word, tag in zip(words, tagger(words)):
            if not _WORD.match(word):
                continue

            carrier = _carrier_for(tag)

            if carrier is None:
                continue

            readings = forms(word)

            # Only stressed readings count: "am" varies between phrases too (strong and weak), but that is
            # rhythm, not meaning.
            if (len(set(readings.values())) < 2 or carrier not in readings
                    or not all(_PRIMARY_STRESS in reading for reading in readings.values())):
                continue

            want = readings[carrier]
            known = set(readings.values())

            for index in range(cursor, len(out)):
                core = out[index].rstrip(trailing)

                if core in known:
                    out[index] = want + out[index][len(core):]
                    cursor = index + 1
                    break

        return _WHITESPACE.sub(" ", " ".join(out))

    return resolve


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
