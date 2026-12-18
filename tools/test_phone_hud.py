"""A command from the phone holds the HUD on thinking until it is answered (main.py).

Muting the desk microphone mid-thought dropped the HUD to standby while JARVIS was still working; the
same could happen to a phone command, since the desk keeps listening while the phone's command is
worked on. Checked, with the command and listening simulated:

- while a phone command is worked on, the desk microphone's standby or listening (mute, a follow-up
  window expiring) does not replace thinking on the HUD;
- once answered, the HUD shows what the desk asked for meanwhile, or else what it showed before;
- two phone commands at once: the HUD waits for both;
- a phone command that fails still lets the HUD go back.

    python tools/test_phone_hud.py
"""

import sys
import threading
import types
from pathlib import Path
from unittest.mock import MagicMock, patch


ROOT = Path(__file__).resolve().parents[1]

if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tools import sandbox  # noqa: E402  (must precede actions imports)

sandbox.activate()

failures = 0


def check(condition, message):
    global failures
    print(("PASS " if condition else "FAIL ") + message)
    failures += not condition


def _load_main():
    """Import main.py with its heavy neighbours replaced, as tools/test_stop_button.py does.

    No sound is made here: speaking is replaced in every check.
    """
    for name in (
        "sounddevice", "edge_tts", "soundfile", "pyttsx3",
        "commands", "news_panel", "phone", "camera_panel", "chart_panel",
        "image_panel", "image_choices_panel", "brain_panel", "beam",
        "transcriber", "agent", "outlook",
    ):
        sys.modules.setdefault(name, MagicMock())

    voice = types.ModuleType("voice")

    for name in (
        "arm_follow_up", "consume_follow_up_answer", "disarm", "last_was_named", "listen",
        "set_follow_up_expired_listener", "set_level_listener",
        "set_status_listener", "set_wake_listener", "user_talking", "is_muted", "set_muted",
    ):
        setattr(voice, name, MagicMock())

    sys.modules["voice"] = voice
    sys.modules.setdefault("actions.phone_server", MagicMock())

    import main

    return main


class Hud:
    """What the HUD was told, in order."""

    def __init__(self):
        self.told = []

        for name in ("heard_changed", "shutdown", "boot_requested", "boot_updated"):
            setattr(self, name, MagicMock())

        self.state_changed = types.SimpleNamespace(emit=lambda state: self.told.append(("state", state)))
        self.reply_changed = types.SimpleNamespace(emit=lambda text: self.told.append(("reply", text)))

    def last(self, kind):
        found = [value for what, value in self.told if what == kind]
        return found[-1] if found else None


main = _load_main()


def assistant_with(state):
    hud = Hud()
    assistant = main.Assistant(hud)
    assistant._state(state)
    hud.told.clear()
    return hud, assistant


def answering(during=None, fail=False):
    """handle_command for the phone: calls [during] mid-thought, then answers (or fails)."""

    def handle(text):
        if during:
            during()
        if fail:
            raise RuntimeError("the AI is down")
        return {"kind": "query", "action": lambda: "It is 13:20, sir."}

    return handle


# ---- the desk microphone mid-thought ----------------------------------------------------------------

hud, assistant = assistant_with(main.LISTENING)
seen = {}


def mute_mid_thought():
    assistant._on_status("standby")  # what voice.py reports when the mic is muted
    seen["state"] = hud.last("state")


with patch.object(main, "handle_command", side_effect=answering(mute_mid_thought)):
    answer = assistant._phone_command("what time is it")

check(seen["state"] == main.THINKING, f"muted mid-thought, the HUD stays on thinking ({seen['state']})")
check(answer == "It is 13:20, sir.", "the phone still gets its answer")
check(hud.last("state") == main.IDLE, "once answered, the standby asked for meanwhile")

# Nothing asked for meanwhile: back to how it was.
hud, assistant = assistant_with(main.LISTENING)

with patch.object(main, "handle_command", side_effect=answering()):
    assistant._phone_command("what time is it")

check(hud.last("state") == main.LISTENING, "with nothing asked for meanwhile, back to listening, as before")

hud, assistant = assistant_with(main.IDLE)

with patch.object(main, "handle_command", side_effect=answering()):
    assistant._phone_command("what time is it")

check(hud.last("state") == main.IDLE, "and back to standby when that is how it was")

# A listening window opened by the desk meanwhile is what shows after.
hud, assistant = assistant_with(main.IDLE)

with patch.object(main, "handle_command",
                  side_effect=answering(lambda: assistant._on_status("listening"))):
    assistant._phone_command("what time is it")

check(hud.last("state") == main.LISTENING, "a listening window opened meanwhile shows once answered")

# ---- two phone commands at once ----------------------------------------------------------------------

hud, assistant = assistant_with(main.IDLE)
first_in, release = threading.Event(), threading.Event()


def slow():
    first_in.set()
    release.wait(5)


results = {}

with patch.object(main, "handle_command", side_effect=answering(slow)):
    first = threading.Thread(target=lambda: results.update(first=assistant._phone_command("one")))
    first.start()
    first_in.wait(5)

with patch.object(main, "handle_command", side_effect=answering()):
    assistant._phone_command("two")

check(hud.last("state") == main.THINKING, "the second answered while the first still thinks: thinking stays")
release.set()
first.join(5)
check(hud.last("state") == main.IDLE and assistant._phone_working == 0, "and once both are answered, standby")

# ---- a failed command -------------------------------------------------------------------------------

hud, assistant = assistant_with(main.LISTENING)

with patch.object(main, "handle_command", side_effect=answering(fail=True)), \
        patch.object(main, "phrases", MagicMock(pick=lambda key: "Something went wrong, sir.")):
    answer = assistant._phone_command("what time is it")

check(answer == "Something went wrong, sir." and hud.last("state") == main.LISTENING,
      "a command that fails still answers and lets the HUD go back")

print()
print("All checks passed." if not failures else f"{failures} check(s) failed.")
sys.exit(1 if failures else 0)
