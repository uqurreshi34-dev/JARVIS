import json
import queue
import re
import time
import threading
from difflib import SequenceMatcher
import os

import numpy as np
import sounddevice as sd
from vosk import KaldiRecognizer, Model

import request_log
import transcriber
import wake_model
from speech import is_speaking, speech_epoch


MODEL_PATH = os.path.join(
    os.path.dirname(os.path.abspath(__file__)),
    "model",
)
SAMPLE_RATE = transcriber.SAMPLE_RATE

# Audio is handed to the engine in blocks of this many samples. 4000 is a
# quarter of a second.
BLOCK_SIZE = 4000

# Set True to print how long transcription takes.
TIMING = False

# Reject a Vosk result below this average word confidence. The wake word is
# what guards against stray speech, so this only needs to catch outright
# noise. Whisper does not report confidence and is not filtered this way.
MIN_CONFIDENCE = 0.45

# Single short words that noise commonly decodes into. These are only
# rejected when they arrive ALONE -- "the" inside a real command is fine.
# "yes" and "no" are deliberately absent: they answer confirmations.
FILLERS = frozenset({
    "huh", "but", "a", "the", "oh", "uh", "um", "eh", "hm", "hmm",
    "and", "i", "it", "he", "she", "you", "to", "so",
    "who", "that", "this", "of", "or", "on", "in",
})

# Set REQUIRE_WAKE_WORD to False to act on everything heard.
REQUIRE_WAKE_WORD = True

# Set to False to skip the spoken "Yes, sir?" acknowledgement.
ACKNOWLEDGE_WAKE = True

WAKE_WORD = "jarvis"

# A second recogniser restricted to this grammar does the real wake detection
# when the engine supports it.
WAKE_GRAMMAR = json.dumps([WAKE_WORD, "[unk]"])

# Speech engines render the name many ways: "jovis", "java's", "jervis".
# Rather than listing every spelling, compare the consonant skeleton, which
# is what those all share. "jarvis" reduces to "jrvs"; "jovis" and "java's"
# both reduce to "jvs", scoring 0.86, while "travis" and "java" fall well
# short. The first letter must agree, which is what excludes "travis".
WAKE_SKELETON_RATIO = 0.70

# Kept only for spellings the skeleton rule cannot reach, such as a leading
# consonant cluster.
WAKE_VARIANTS = frozenset({
    "jarvis", "charvis", "jarv",
})

# Used only once the wake word is already confirmed, so it can be looser.
WAKE_STRIP_RATIO = 0.45

# Words that would otherwise slip through and are definitely not the name.
WAKE_BLOCKLIST = frozenset({
    "travis", "java", "jarhead", "service", "harvest", "chris",
    "jarred", "carbis", "marvis", "javan",
})

_VOWELS = re.compile(r"[aeiou]")
_NON_LETTERS = re.compile(r"[^a-z]")
_DOUBLES = re.compile(r"(.)\1+")


def _skeleton(word):
    """Consonant skeleton of a word, ignoring vowels and repeats."""
    letters = _NON_LETTERS.sub("", word.casefold())

    return _DOUBLES.sub(r"\1", _VOWELS.sub("", letters))


_WAKE_SKELETON = _skeleton(WAKE_WORD)

# Once woken, JARVIS accepts a bare command for this many seconds.
ARMED_SECONDS = 10.0

# After acting he stays listening this long, so a follow-up needs no wake
# word. Measured from when he stops speaking to when you start; transcription
# time afterwards does not count against it.
FOLLOW_UP_SECONDS = 12.0

# Audio captured in this window after JARVIS speaks is discarded.
SETTLE_SECONDS = 0.35

audio_queue = queue.Queue()
model = Model(MODEL_PATH)

engine = transcriber.build_engine(model, BLOCK_SIZE)

print(f"[JARVIS] speech engine: {engine.name}")

# "Hey Jarvis" heard by a wake-word model on this PC (wake_model.py), for the engines that write out whole
# utterances (Whisper, Groq): only an utterance with "Hey Jarvis" in it, or just before it, or one said in a
# follow-up window, is written out -- with Groq, sent. Everything else stays here. Until it has loaded (or
# when it cannot), everything heard is written out and the name looked for in the words, as before.
WAKE_LOOKBACK_SECONDS = 2.0

_wake = {"detector": None, "heard_at": 0.0, "armed_at_start": False, "woke": False, "started": False,
         "lock": threading.Lock()}


def _wake_ready(detector):
    with _wake["lock"]:
        _wake["detector"] = detector

    engine.gate = _gate


def _gate(began):
    """Whether the utterance that began at [began] is for JARVIS: said in a listening window, or with
    "Hey Jarvis" heard in it or just before it."""
    if not REQUIRE_WAKE_WORD or _wake["armed_at_start"] or _armed():
        _wake["woke"] = False
        return True

    began = began if began is not None else time.monotonic()
    _wake["woke"] = _wake["heard_at"] >= began - WAKE_LOOKBACK_SECONDS
    return _wake["woke"]


def _hear_wake(block):
    """Run the wake-word model over one block of audio."""
    detector = _wake["detector"]

    if detector is None:
        return

    try:
        score = detector.feed(block)
    except Exception as error:   # noqa: BLE001 - a broken model must not stop the microphone
        print(f"[JARVIS] wake word model failed ({error}); finding the name in the words instead")
        _wake["detector"] = None
        engine.gate = None
        return

    if score >= wake_model.threshold():
        if time.monotonic() - _wake["heard_at"] > 1.5:
            print(f"[wake] \"Hey Jarvis\" heard on this PC ({score:.2f})")

        _wake["heard_at"] = time.monotonic()


def _reset_wake():
    detector = _wake["detector"]

    if detector is not None:
        detector.reset()

    _wake["heard_at"] = 0.0


def _start_wake_model():
    """Load the wake-word model, once, when listening first begins -- not on import, so a program that only
    imports this module (a test) never has a thread loading onnxruntime as it exits, which Windows can hang on."""
    if _wake["started"]:
        return

    _wake["started"] = True

    if REQUIRE_WAKE_WORD and isinstance(engine, transcriber.SegmentingEngine):
        wake_model.start(on_ready=_wake_ready)


def _heard(how):
    """Note for request_log how the command about to be returned was heard."""
    info = getattr(engine, "last_heard", None)

    if not isinstance(info, dict):
        info = {"engine": getattr(engine, "name", None), "online": False}

    request_log.heard(info.get("engine", getattr(engine, "name", None)), info.get("online", False), info.get("ms"),
                      info.get("audio_seconds"), how, info.get("fell_back", False))

_armed_until = 0.0
_phone_active = threading.Event()

# How long a phone voice claim survives without being released. Long
# enough for a slow command plus the spoken reply; short enough that a
# phone that vanished mid-recording doesn't leave the desk deaf for any
# noticeable length of time.
PHONE_ACTIVE_TIMEOUT = 90.0

_phone_active_until = 0.0

# Set by the HUD's mute button: the PC microphone hears nothing until it is
# pressed again. JARVIS still speaks, and the phone still works. Not kept
# across a restart, so a JARVIS started again always listens.
_muted = threading.Event()

# Set while listen() is running, i.e. while JARVIS is waiting for him. Only then does the microphone
# decide the HUD's state: mid-turn (thinking, speaking) the turn owns it.
_listening = threading.Event()

_wake_listener = None
_status_listener = None
_level_listener = None
_follow_up_expired_listener = None
_follow_up_answered = False

# Whether the last command returned by listen() came with his name -- said in
# it, or just before ("Jarvis." ... "what's the time") -- or only inside a
# follow-up window, where anything said in the room is taken as meant for him.
_last_named = True
_last_status = None

# Readings reported per audio block, so the waveform is smooth.
_LEVEL_CHUNKS = 4


def set_wake_listener(listener):
    """Register a callable invoked when JARVIS is woken with no command."""
    global _wake_listener
    _wake_listener = listener


def set_status_listener(listener):
    """Register a callable taking "listening" or "standby".

    The listener is called whenever the state actually changes, including
    when a follow-up window expires while waiting, which the main loop cannot
    observe on its own.
    """
    global _status_listener
    _status_listener = listener


def set_follow_up_expired_listener(listener):
    """Register a callable invoked when an unanswered follow-up expires."""
    global _follow_up_expired_listener
    _follow_up_expired_listener = listener


def _notify_follow_up_expired():
    if _follow_up_expired_listener:
        try:
            _follow_up_expired_listener()
        except Exception as error:
            print(
                f"[JARVIS] follow-up expiry listener error: {error}"
            )


def last_was_named():
    """True if the last command listen() returned was addressed to JARVIS by name; False for a bare follow-up."""
    return _last_named


def consume_follow_up_answer():
    """Return True once when the last command answered a follow-up."""
    global _follow_up_answered

    answered = _follow_up_answered
    _follow_up_answered = False

    return answered


def set_level_listener(listener):
    """Register a callable taking a microphone level from 0 to 1."""
    global _level_listener
    _level_listener = listener


def _report_levels(block):
    """Report a few levels per audio block, for a smooth waveform."""
    if not _level_listener:
        return

    try:
        samples = np.frombuffer(block, dtype=np.int16)

        if not len(samples):
            return

        # Several readings per block, so the waveform moves at about 16 fps
        # rather than 4.
        for chunk in np.array_split(samples, _LEVEL_CHUNKS):
            if not len(chunk):
                continue

            rms = float(np.sqrt(np.mean(np.square(chunk.astype(np.float32)))))
            _level_listener(min(1.0, rms / 6000.0))

    except Exception:
        pass


def _report_status(force=False):
    global _last_status

    status = "listening" if _armed() else "standby"

    if status == _last_status and not force:
        return

    _last_status = status

    if _status_listener:
        try:
            _status_listener(status)
        except Exception as error:
            print(f"[JARVIS] status listener error: {error}")


def audio_callback(indata, frames, time_info, status):
    if status:
        print(status)

    audio_queue.put(bytes(indata))


def _drain_queue():
    """Discard any buffered audio, e.g. JARVIS hearing his own voice."""
    dropped = 0

    while True:
        try:
            audio_queue.get_nowait()
            dropped += 1
        except queue.Empty:
            break

    return dropped


def _make_wake_recognizer():
    """A recogniser that can only report the wake word, or None."""
    if not getattr(engine, "supports_grammar", False):
        return None

    try:
        return KaldiRecognizer(model, SAMPLE_RATE, WAKE_GRAMMAR)
    except Exception as error:
        print(f"[JARVIS] grammar wake detection unavailable ({error})")
        return None


def _accept(result):
    """Decide whether a transcription is real speech or noise."""
    text = result.text
    words = text.split()

    if len(words) == 1 and words[0] in FILLERS:
        print(f'[filtered] "{text}" (single filler word)')
        return False

    if result.confidence is not None and result.confidence < MIN_CONFIDENCE:
        print(f'[filtered] "{text}" (confidence {result.confidence:.2f})')
        return False

    return True


def _is_wake_token(token):
    token = token.strip(".,!?'\"")

    if token in WAKE_BLOCKLIST:
        return False

    if token in WAKE_VARIANTS:
        return True

    skeleton = _skeleton(token)

    # The opening sound must agree, which is what keeps "travis" out.
    if not skeleton or skeleton[0] != _WAKE_SKELETON[0]:
        return False

    ratio = SequenceMatcher(None, skeleton, _WAKE_SKELETON).ratio()

    return ratio >= WAKE_SKELETON_RATIO


# How far into an utterance the wake word may come and still be him being
# addressed ("Jarvis, ...", "hey Jarvis, ...", "OK so Jarvis ..."). Further in,
# it is part of what is being said: "open a github issue on jarvis called
# mark2" used to be cut at "jarvis" and heard as "called mark2".
_ADDRESS_WINDOW = 3


def _split_wake(text):
    """Return (addressed, command) after removing the wake word.

    Addressed means the wake word opens the utterance, within its first few
    words. Further in, it is a name being used, not him being called.
    """
    tokens = text.split()

    for index, token in enumerate(tokens[:_ADDRESS_WINDOW]):
        if _is_wake_token(token):
            return True, " ".join(tokens[index + 1:]).strip()

    return False, ""


def _mentions_wake(text):
    """True if the wake word is anywhere in the utterance, addressed or not."""
    return any(_is_wake_token(token) for token in text.split())


def _strip_wake(text):
    """Remove the wake word when grammar confirmed it but spelling differs.

    None when nothing in the transcript sounds like the name at all. The
    wake grammar can only ever answer "jarvis" or nothing, so it hears the
    name in sounds that are not it -- "oh yeah", "ah yeah" -- and only the
    transcript can say whether the name was really there.
    """
    addressed, remainder = _split_wake(text)

    if addressed:
        return remainder

    tokens = text.split()

    if len(tokens) < 2:
        word = tokens[0] if tokens else ""
        return "" if SequenceMatcher(None, word, WAKE_WORD).ratio() >= WAKE_STRIP_RATIO else None

    best = None
    best_score = 0.0

    for start in range(min(3, len(tokens))):
        for length in (2, 1):
            end = start + length

            if end > len(tokens):
                continue

            candidate = " ".join(tokens[start:end])
            score = SequenceMatcher(None, candidate, WAKE_WORD).ratio()

            if score > best_score or (
                score == best_score and best and length > best[1] - best[0]
            ):
                best_score = score
                best = (start, end)

    if best and best_score >= WAKE_STRIP_RATIO:
        start, end = best
        return " ".join(tokens[:start] + tokens[end:]).strip()

    return None


def wake_heard(pcm):
    """Whether "Jarvis" may be in [pcm], 16-bit mono at SAMPLE_RATE: the wake grammar run over it here,
    on this PC, whatever engine transcribes. For a board that sends what it hears (the toy cam), so
    a room's chatter and a television are turned away without being transcribed. The grammar hears
    the name in sounds that are not it, so it only rules out: True when it cannot be run at all."""
    try:
        recognizer = KaldiRecognizer(model, SAMPLE_RATE, WAKE_GRAMMAR)
        recognizer.AcceptWaveform(pcm)
        heard = json.loads(recognizer.FinalResult()).get("text", "")
    except Exception as error:
        print(f"[JARVIS] wake check unavailable ({error}); transcribing instead")
        return True

    return WAKE_WORD in heard.split()


def addressed_command(text):
    """The command in [text] when it is said to JARVIS by name -- "Jarvis, what time is it" ->
    "what time is it", his name alone -> "" -- or None when it is not addressed to him. The desk's
    own rules (listen()), for a recording the wake grammar has already heard the name in."""
    addressed, remainder = _split_wake(text)

    if addressed:
        return remainder

    if _mentions_wake(text):
        return None

    return _strip_wake(text)


def named_command(text):
    """The command in [text] when it starts with his name ("Jarvis, what time is it" -> "what time
    is it", his name alone -> ""), else None. For a recording the toy's chip heard "Jarvis" in, or
    just before: the name may well not be in it, and then the whole of it is the command."""
    addressed, remainder = _split_wake(text)
    return remainder if addressed else None


def _armed():
    return time.monotonic() < _armed_until


def _disarm():
    global _armed_until
    _armed_until = 0.0


def is_armed():
    """True while a bare follow-up command will be accepted."""
    return _armed()


def set_phone_active(active):
    """Suppress the PC microphone while the phone is using JARVIS voice.

    The claim expires on its own after PHONE_ACTIVE_TIMEOUT. The phone
    is expected to release it, and normally does -- but a locked phone,
    a closed tab or a dropped connection means that release never
    arrives, and without an expiry the desk microphone would stay deaf
    with nothing left to wake it but a restart. A microphone that has
    silently stopped listening is the one failure here nobody can
    diagnose by listening.
    """
    global _phone_active_until

    if active:
        _phone_active_until = time.monotonic() + PHONE_ACTIVE_TIMEOUT
        _phone_active.set()
        _disarm()
        _drain_queue()
    else:
        _phone_active_until = 0.0
        _phone_active.clear()
        _drain_queue()


def _phone_owns_voice():
    """True while the phone still holds the voice channel.

    Checked rather than trusting the flag alone, so a claim that was
    never released lapses instead of lasting for ever.
    """
    if not _phone_active.is_set():
        return False

    if time.monotonic() < _phone_active_until:
        return True

    print("[JARVIS] phone voice claim expired; desk microphone restored")
    set_phone_active(False)

    return False


def set_muted(muted):
    """Stop, or start again, acting on anything the PC microphone hears.

    Only this microphone stops counting: announcements, reminders and
    replies are still spoken, and the phone still talks to him. For
    talking to another device in the room by his name without the PC
    answering too.
    """
    if muted:
        _muted.set()
        _disarm()
    else:
        _muted.clear()

    _drain_queue()

    # Muting changes the microphone, not what JARVIS is doing: while he is thinking or speaking the HUD
    # keeps saying so (the button shows the mute), and the next listen() shows MUTED when it starts.
    if _listening.is_set():
        _report_status(force=True)


def is_muted():
    """True while the PC microphone is muted."""
    return _muted.is_set()


def arm_follow_up(seconds=FOLLOW_UP_SECONDS):
    """Listen for a bare follow-up command without the wake word."""
    global _armed_until

    # Muted, nothing said here is acted on, so the HUD must not say LISTENING.
    if _muted.is_set():
        return

    _armed_until = time.monotonic() + seconds


def _arm():
    global _armed_until
    _armed_until = time.monotonic() + ARMED_SECONDS


def disarm():
    """Close any listening window, so only the wake word is heard."""
    global _armed_until
    _armed_until = 0.0


def user_talking():
    """True while someone is mid-sentence to the microphone: what is said now would be lost."""
    return bool(getattr(engine, "active", False))


def listen():
    """Block until an addressed command is heard, then return it."""
    _listening.set()

    try:
        return _listen()
    finally:
        _listening.clear()


def _listen():
    """listen(), while _listening is set."""
    _start_wake_model()
    engine.reset()

    waker = _make_wake_recognizer() if REQUIRE_WAKE_WORD else None

    _drain_queue()

    # The HUD is showing SPEAKING when this is called, so report the state
    # unconditionally rather than only on a change.
    _report_status(force=True)

    epoch = speech_epoch()
    wake_pending = False

    # His name heard alone ("Jarvis." -- "Yes, sir?"): the next bare command is named too.
    woken_by_name = False

    # Whisper transcribes only after you stop talking, which can take a few
    # seconds. Judging the follow-up window when the text finally arrives
    # would let it expire mid-transcription, so freeze it when speech starts.
    armed_at_start = _armed()
    follow_up_started = armed_at_start
    follow_up_expired_reported = False

    # Set while muted, so half a sentence heard before the mute is not
    # finished off by what is said after it.
    was_muted = False

    with sd.RawInputStream(
        samplerate=SAMPLE_RATE,
        blocksize=BLOCK_SIZE,
        dtype="int16",
        channels=1,
        callback=audio_callback,
    ):
        while True:
            # A reminder can speak at any moment, from its own thread. Throw
            # away everything the microphone hears while that happens.
            if is_speaking() or _phone_owns_voice():
                _drain_queue()
                time.sleep(0.05)
                continue

            if _muted.is_set():
                was_muted = True
                _drain_queue()
                time.sleep(0.05)
                continue

            if was_muted:
                was_muted = False
                engine.reset()
                _reset_wake()

                if waker:
                    waker.Reset()

                wake_pending = False
                woken_by_name = False
                armed_at_start = follow_up_started = False
                _report_status(force=True)

            if (
                follow_up_started
                and not getattr(engine, "active", False)
                and not _armed()
                and not follow_up_expired_reported
            ):
                follow_up_expired_reported = True
                _report_status(force=True)
                _notify_follow_up_expired()

            if speech_epoch() != epoch:
                time.sleep(SETTLE_SECONDS)
                _drain_queue()
                engine.reset()
                _reset_wake()

                if waker:
                    waker.Reset()

                wake_pending = False
                epoch = speech_epoch()

                # He has just spoken, so the HUD shows SPEAKING again.
                _report_status(force=True)
                continue

            try:
                data = audio_queue.get(timeout=0.25)
            except queue.Empty:
                # Nothing heard; the follow-up window may have just expired.
                _report_status()
                continue

            # Audio arrives continuously, so the queue rarely runs dry. Check
            # the window on every block instead, or the HUD would sit on
            # LISTENING long after the window had closed.
            if not getattr(engine, "active", False):
                _report_status()

            _report_levels(data)
            _hear_wake(data)

            if waker and waker.AcceptWaveform(data):
                heard = json.loads(waker.Result()).get("text", "")

                if WAKE_WORD in heard.split():
                    wake_pending = True

            started = time.monotonic() if TIMING else None

            # Until an utterance is under way, keep the latch current. Once
            # speech begins it holds, so transcription time cannot expire it.
            if not getattr(engine, "active", False):
                armed_at_start = _armed()

            _wake["armed_at_start"] = armed_at_start
            result = engine.feed(data)

            if result is None:
                continue

            if TIMING:
                print(
                    f"[timing] transcribed in {time.monotonic() - started:.2f}s")

            if not result.text or not _accept(result):
                wake_pending = False
                continue

            text = result.text

            if not REQUIRE_WAKE_WORD:
                print(f"You said: {text}")
                _heard("no wake word needed")
                return text

            if armed_at_start or _armed():
                global _follow_up_answered, _last_named

                if follow_up_started:
                    _follow_up_answered = True

                _disarm()
                wake_pending = False
                armed_at_start = False

                addressed, remainder = _split_wake(text)
                command = remainder if addressed and remainder else text
                _last_named = addressed or woken_by_name

                print(f"You said: {command}")
                _report_status()
                _heard("follow-up")

                return command

            addressed, remainder = _split_wake(text)

            # The grammar hearing "jarvis" is explained by a mention inside
            # the sentence, which is not him being called.
            if wake_pending and not addressed and not _mentions_wake(text):
                stripped = _strip_wake(text)

                if stripped is None:
                    print(f'[ignored] "{text}" (the wake grammar heard the name; nothing said sounds like it)')
                else:
                    remainder, addressed = stripped, True
                    print(f'[wake] grammar matched on "{text}"')

            wake_pending = False

            # The wake-word model heard "Hey Jarvis" for this utterance, but the words lost the name (Whisper
            # wrote "Hey Jervis" or left it out): it was for him, all the same.
            woke = getattr(engine, "gate", None) is not None and _wake["woke"]
            _wake["woke"] = False

            if woke and not addressed:
                stripped = _strip_wake(text)
                remainder = (stripped if stripped is not None else text).strip()

                if remainder.split()[:1] in (["hey"], ["hi"], ["ok"], ["okay"]):
                    remainder = " ".join(remainder.split()[1:])

                addressed = True

            if not addressed:
                print(f'[ignored] "{text}" (no wake word)')
                heard_info = getattr(engine, "last_heard", None)
                heard_info = heard_info if isinstance(heard_info, dict) else {}
                request_log.ignored("written out, no name", engine=heard_info.get("engine", engine.name),
                                    online=heard_info.get("online", False),
                                    audio_seconds=heard_info.get("audio_seconds"))
                continue

            # What woke him, as heard: a name he answers to that was not meant for him shows here.
            print(f'[wake] woken by "{text}"')

            if remainder:
                _last_named = True
                print(f"You said: {remainder}")
                _heard("wake model" if woke else "name")
                return remainder

            woken_by_name = True
            print("Woken. Awaiting command...")

            if ACKNOWLEDGE_WAKE and _wake_listener:
                try:
                    _wake_listener()
                except Exception as error:
                    print(f"[JARVIS] wake listener error: {error}")

                time.sleep(SETTLE_SECONDS)
                _drain_queue()
                engine.reset()

                if waker:
                    waker.Reset()

                epoch = speech_epoch()

            _arm()
            _report_status()
