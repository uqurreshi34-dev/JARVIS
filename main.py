from pathlib import Path
from voice import (
    arm_follow_up,
    consume_follow_up_answer,
    disarm,
    is_muted,
    last_was_named,
    listen,
    set_follow_up_expired_listener,
    set_level_listener,
    set_muted,
    set_status_listener,
    set_wake_listener,
    user_talking,
)
from speech import prewarm, set_amplitude_listener, speak, set_sentence_listener
from speech import set_speaking_listener, stop_speaking as stop_speech
from speech import current_engine, first_sound, mark_turn, start_voice
from news_panel import NewsPanel
from mev_panel import MevPanel
from arb_panel import ArbPanel
from quran_panel import QuranPanel
from radar_panel import RadarPanel
from brain_panel import BrainPanel
from chart_panel import ChartPanel
from image_choices_panel import ImageChoicesPanel
from image_panel import ImagePanel
from camera_panel import CameraPanel
from traders_panel import TradersPanel
from dex_panel import DexPanel
from trade_plan_panel import TradePlanPanel
from sensor_panel import SensorPanel
from files_panel import FilesPanel
from house_panel import HousePanel
from hud import IDLE, LISTENING, RECITING, SPEAKING, THINKING, Hud
from hud_mini import MiniCore, Minimiser
from commands import (
    handle_command,
    look_at_phone_picture,
    load_dropped_image,
    reminder_manager,
    select_image_choice,
    set_brain_listener,
    set_camera_listener,
    set_camera_grid_listener,
    set_confirmation_listener,
    set_chart_listener,
    set_choices_listener,
    set_highlight_listener,
    set_image_listener,
    set_news_listener,
    set_picture_listener,
    set_sandbox_listener,
    toggle_brain_view,
)
import os
import queue
import signal
import sys
import threading
import time
import traceback
from datetime import datetime

from PyQt6.QtCore import QTimer
from PyQt6.QtWidgets import QApplication

from actions import (
    aircraft,
    places,
    file_hologram,
    house,
    presence,
    protocols,
    sensor_history,
    sensors,
    status_report,
    camera,
    contacts,
    diary,
    memory,
    documents,
    images,
    blender_fidelity,
    folder_guard,
    log_search,
    arb_runner,
    mev_runner,
    quran,
    report_search,
    recitation,
    trader_watch,
    trade_plan,
    line_watch,
    signal_watch,
    detections,
)
from actions.battery import battery_monitor
from actions.watch import watcher, catch_up
from actions.gold_trader import trader as gold_trader
from actions.trend_trader import trader as trend_trader
import phrases
import voices
import request_log
from actions.markets import market_monitor
from actions.patterns import pattern_monitor
from phone import phone_server
from actions import mcp_services
import boot
from beam import Beam
import stall_watch
import commands
from actions import routing_guard, memory_subjects

from debug_output import install as install_debug_output

install_debug_output()

routing_guard.install(commands)
memory_subjects.install_runtime(commands)
blender_fidelity.install()

# Set True to print how long each stage takes. Also enable the TIMING flags
# in speech.py, voice.py and transcriber.py.
TIMING = False

# Saying "Done, sir." after every action roughly doubles the talking. The
# window opening is its own confirmation, so this is off by default.
CONFIRM_SUCCESS = False

# How long to wait for an action before reporting on it. Closing a stubborn
# application can take a few seconds.
ACTION_TIMEOUT = 8.0

# Keep listening for a short follow-up after each command, so you need only
# say "Jarvis" once for a run of instructions. Set False to require the wake
# word every time.
FOLLOW_UP = True

# How many follow-ups in a row may come without his name. A conversation in
# the room -- friends, a phone call, a video -- otherwise chains on for ever,
# each overheard sentence answered and opening the next window. After this
# many, his name is needed again.
FOLLOW_UP_TURNS = 2

# What a follow-up without his name may not do: change what JARVIS keeps about
# you. A sentence overheard in a conversation must not become a memory, a note
# or a diary entry; said with his name, these work as always.
NAMED_ONLY_INTENTS = frozenset({
    "remember", "forget", "learn_subject", "make_note", "remove_note", "clear_notes",
    "add_event", "remove_event", "clear_calendar", "set_reminder", "cancel_reminders",
})


def _greeting():
    """Good morning, afternoon, or evening, using your name if it is known.

    The wording is built in actions.memory so the name comes from the same
    place everything else about you is kept.
    """
    try:
        return memory.greeting()

    except Exception as error:
        print(f"[JARVIS] could not read memory: {error}")

        hour = datetime.now().hour

        if hour < 12:
            return "Good morning. JARVIS is online."

        if hour < 18:
            return "Good afternoon. JARVIS is online."

        return "Good evening. JARVIS is online."


class Assistant:
    """Runs the JARVIS loop on a worker thread and reports state to the HUD."""

    def __init__(self, hud):
        self._hud = hud
        self._stop = threading.Event()
        self._current_state = IDLE

        # Unsolicited announcements must never steal an active user interaction.
        # They wait here until the follow-up is answered or expires.
        self._alert_lock = threading.RLock()
        self._interaction_open = False
        self._queued_alerts = []

        # What the cameras recognise, said in order on a thread of their own, so the board
        # reporting it is answered at once rather than after JARVIS has said it.
        self._sightings = queue.Queue()
        threading.Thread(target=self._say_sightings,
                         name="sightings", daemon=True).start()

        # The HUD stop button ends the spoken part of a turn. Actions are
        # never touched; only what JARVIS was going to say is dropped.
        self._turn_stopped = threading.Event()
        self._in_turn = False

        # While the phone's commands are being worked on, the desk's own standby and listening
        # updates wait (the HUD shows the phone's thinking); the latest is shown when they finish.
        self._phone_lock = threading.Lock()
        self._phone_working = 0
        self._after_phone = None
        # Follow-ups in a row without his name (FOLLOW_UP_TURNS).
        self._unnamed_turns = 0

        # One voice at a time: a protocol's {"say"} steps run on the action's
        # own thread while its "Initiating..." may still be playing.
        self._voice_lock = threading.Lock()

        # While an announcement is being spoken, standby or listening asked
        # for from elsewhere -- the follow-up window expiring on the voice
        # thread, say -- waits until it has finished, so the HUD shows him
        # speaking, and what he says, for as long as he says it.
        self._announcing = False
        self._after_announcement = None

        # Whether the HUD's words are an announcement's rather than a turn's.
        # Listening again wipes the last turn's words, not an announcement's:
        # a Bitcoin move said at start-up flashed up and was wiped mid-sentence.
        self._alert_on_hud = False

    def stop(self):
        self._stop.set()

    def _start_boot(self):
        """Show the start-up systems check and play its sound, without waiting."""
        if not boot.enabled():
            return

        try:
            items = boot.checks()
        except Exception as error:
            print(f"[JARVIS] systems check unavailable: {error}")
            return

        started = time.monotonic()
        self._hud.boot_requested.emit(items)

        if not boot.sound_enabled():
            return

        def play():
            try:
                audio = boot.sound(items)
            except Exception as error:
                print(f"[JARVIS] boot sound unavailable: {error}")
                return

            # Made while the HUD had already begun: start from where the
            # picture has got to, so each chirp still lands on its line.
            skip = int((time.monotonic() - started) * boot.SAMPLE_RATE)

            if skip < len(audio):
                boot.play(audio[skip:])

        threading.Thread(target=play, name="boot-sound", daemon=True).start()

    def stop_speaking(self):
        """HUD stop button: silence him and send him to standby."""
        if not stop_speech():
            # Said, so a press that seemed to do nothing can be told apart
            # from one that never arrived.
            print(
                "[JARVIS] stop pressed between utterances; nothing was playing", flush=True)

            # Silence is not nothing to stop. A recitation fetching its
            # next verse is quiet but still running, and a page left up
            # after the last verse is still on screen; stop means enough,
            # so both go.
            recitation.dismiss()
            return

        print("[JARVIS] speech stopped from the HUD", flush=True)

        # Otherwise stop would cut one verse and the next would follow,
        # since the session decides what comes next rather than speech.
        recitation.stop()

        # An announcement spoken outside a turn is simply cut off, and the
        # next one queued still plays.
        if self._in_turn:
            self._turn_stopped.set()

    def _state(self, state):
        # A recitation owns the HUD while it sounds. Anything asking for
        # standby or listening in that time is shown as reciting instead;
        # thinking and speaking still show, and a pause lets standby through.
        if state in (IDLE, LISTENING) and recitation.owns_hud():
            state = RECITING

        if state in (IDLE, LISTENING) and self._announcing:
            self._after_announcement = state
            return

        if state in (IDLE, LISTENING) and self._phone_working:
            self._after_phone = state
            return

        self._current_state = state
        self._hud.state_changed.emit(state)

    def _heard(self, text):
        self._hud.heard_changed.emit(text)

    def _reply(self, text):
        # A model's **bold** and bullets are for a screen, not the HUD; and the HUD calls Umer what the voice
        # does ("boss" in Jenny's).
        self._hud.reply_changed.emit(voices.addressed(phrases.plain(text), current_engine()))

    def _say(self, text):
        # Once stopped, the rest of the turn stays silent, including any
        # "Done, sir" after an action that carries on in the background.
        if self._turn_stopped.is_set():
            print(f"[JARVIS] stopped; not saying: {text[:60]!r}", flush=True)
            return

        with self._voice_lock:
            self._alert_on_hud = False
            self._reply(text)
            self._state(SPEAKING)
            speak(text)

        if self._turn_stopped.is_set():
            self._state(IDLE)

    def _clear_last_turn(self):
        """Before listening, wipe the last turn's words from the HUD.

        An announcement's words stay until a command replaces them. Taken
        with the voice, so one being said is never wiped part-way through.
        """
        with self._voice_lock:
            if self._alert_on_hud:
                return

            self._heard("")
            self._reply("")

    def _show_command(self, command):
        """A command heard: it replaces whatever the HUD showed, an announcement included."""
        if self._alert_on_hud:
            self._alert_on_hud = False
            self._reply("")

        self._heard(command)

    def _begin_interaction(self):
        with self._alert_lock:
            self._interaction_open = True

    def _speak_alert_locked(self, text, phone=True):
        """Speak one alert while holding the announcement lock.

        The HUD is set when the voice is actually free, not before waiting
        for it, and holds speaking until the alert has been said; then it
        returns to whatever state was asked for meanwhile, or was before.
        With [phone] False it has already reached the phone another way.
        """
        if phone:
            phone_server.announce(text)

        with self._voice_lock:
            self._after_announcement = self._current_state
            self._alert_on_hud = True
            self._reply(text)
            self._state(SPEAKING)
            self._announcing = True

            try:
                speak(text)
            finally:
                self._announcing = False
                self._state(self._after_announcement or IDLE)

    def _flush_alerts_locked(self):
        """Speak queued alerts in order, without allowing races between them."""
        while self._queued_alerts:
            text, phone = self._queued_alerts.pop(0)

            # a camera sighting your question has just been answered with
            if detections.answered(text):
                continue

            self._speak_alert_locked(text, phone)

    def _end_interaction(self):
        """Close the interaction and release anything waiting behind it."""
        with self._alert_lock:
            self._interaction_open = False
            self._flush_alerts_locked()

    def _close_turn(self):
        """End a turn with nothing more to listen for: standby, and queued announcements said."""
        disarm()
        self._in_turn = False
        self._end_interaction()
        self._state(IDLE)

    def _open_follow_up(self):
        """Open a fresh follow-up window atomically with the alert gate."""
        with self._alert_lock:
            arm_follow_up()
            self._interaction_open = True

    def _finish_answered_follow_up(self):
        """Finish the answered turn, flush alerts, then open the next turn."""
        with self._alert_lock:
            self._interaction_open = False
            self._flush_alerts_locked()

            if FOLLOW_UP:
                arm_follow_up()
                self._interaction_open = True

    def _run_action(self, result):
        """Commands that do something: act while the confirmation plays."""
        outcome = {}

        def perform():
            try:
                outcome["success"] = result["action"]()
            except Exception as error:
                print(f"[JARVIS] action error: {error}")
                outcome["success"] = False

        # The action runs while JARVIS is still talking, so the window appears
        # as he finishes rather than a second afterwards.
        worker = threading.Thread(target=perform, daemon=True)
        worker.start()

        self._say(result["response"])

        timeout = result.get("timeout", ACTION_TIMEOUT)

        if timeout is None:
            worker.join()
        else:
            worker.join(timeout=timeout)

        success = outcome.get("success", False)

        if success:
            success_response = result.get("success_response")

            if callable(success_response):
                success_response = success_response(success)

            if success_response:
                self._say(success_response)
            elif CONFIRM_SUCCESS:
                self._say(phrases.pick("done"))
        elif result["intent"] in ("close_application", "close_project"):
            self._say(phrases.pick("cannot_close"))
        elif result["intent"] in ("open_application", "open_website", "open_project"):
            self._say(phrases.pick("cannot_open"))
        else:
            # An action may say why it failed ("no reliable sources"),
            # which is worth more than "that didn't work".
            failure = result.get("failure_response")

            if callable(failure):
                try:
                    failure = failure()
                except Exception as error:
                    print(f"[JARVIS] failure message error: {error}")
                    failure = None

            self._say(failure or phrases.pick("failed"))

    def _run_query(self, result):
        """Commands that find something out: the action returns what to say."""
        self._state(THINKING)

        try:
            answer = result["action"]()
        except Exception as error:
            print(f"[JARVIS] query error: {error}")
            answer = None

        if answer:
            self._say(answer)
        else:
            self._say(phrases.pick("cannot_find"))

    def _run_said(self, text):
        """Do a command from a protocol's {"command"} step, as if it were said. True if it was understood.

        Shown on the HUD as heard and answered aloud as usual, so a demo
        protocol looks and sounds like you asking. Another protocol is
        refused (protocols.py refuses it first too).
        """
        self._heard(text)

        try:
            result = handle_command(text)
        except Exception as error:
            print(f"[JARVIS] protocol command error: {error}")
            return False

        if not result or result.get("intent") == "protocol":
            return False

        if result.get("kind") == "query":
            self._run_query(result)
        else:
            self._run_action(result)

        return True

    def _on_alert(self, text, phone=True):
        """Called from a reminder's own thread when one falls due.
        Unsolicited announcements wait behind an active user interaction.
        Once the interaction closes, they are spoken in order. [phone]
        False: already sent to the phone, so only said here.
        """

        with self._alert_lock:
            if self._interaction_open:
                self._queued_alerts.append((text, phone))

                print(
                    f"[JARVIS] announcement queued until follow-up ends: "
                    f"{text[:80]!r}",
                    flush=True,
                )

                return

            # Held for the phone as well as said aloud. Every unprompted
            # announcement passes through here -- battery, disk, market
            # alerts, pattern runs, the morning diary -- so this one line
            # covers all of them. Still spoken to the room regardless,
            # since being at the desk is still the normal case. The state
            # it leaves the HUD in is decided there, once it has spoken.
            self._speak_alert_locked(text, phone)

    def _on_sighting(self, text):
        """What a camera has just recognised: said now, even with a follow-up window open.

        Other announcements wait for the whole turn to end, so as not to talk over a
        conversation. A sighting is only news while it is true: held until the window
        closed, "A cup is in view" came after you had asked about the cup (19 October
        2026). So it waits only while you are mid-sentence, and is said straight after
        your answer then; the listener throws away what the microphone hears while
        JARVIS speaks, as it does for any announcement. It has gone to the phone already.
        """
        self._sightings.put(text)

    def _say_sightings(self):
        while True:
            text = self._sightings.get()

            try:
                with self._alert_lock:
                    if self._interaction_open and user_talking():
                        self._queued_alerts.append((text, False))
                        continue

                    if detections.answered(text):
                        continue

                    self._speak_alert_locked(text, phone=False)
            except Exception as error:   # noqa: BLE001 - one bad sighting must not stop the rest
                print(
                    f"[JARVIS] could not say a sighting: {error}", flush=True)

    def _on_sensor(self, payload):
        """A board on the wifi has reported. Returns what was said.

        Runs on the web server's thread, so it does no talking itself:
        it decides, and hands anything worth saying to the same gate
        every other unprompted announcement goes through. That gate is
        what stops a doorbell interrupting a recitation.
        """
        heard = sensors.examine(payload)
        said = heard["say"]

        # Movement with your phone away goes to the phone at once, with the
        # camera in that room: not after whatever is being said at the
        # desk, and not held back by quiet hours. Still said to the room.
        if heard["alarm"]:
            phone_server.alarm(said, heard["name"])

        if said:
            self._on_alert(said, phone=not heard["alarm"])

        return said

    def _on_recitation_verse(self, state):
        """Show which verse is sounding, while it sounds."""
        self._reply(f"{state['name']} {state['ayah']} of {state['total']}")
        self._state(RECITING)

    def _on_recitation_end(self, reason):
        """Close the gate, releasing anything that queued behind it."""
        self._state(IDLE)
        self._end_interaction()

    def _on_recitation_error(self, text):
        print(f"[JARVIS] {text}", flush=True)
        self._reply(text)

    def _on_folder_guard(self, text):
        """Speak a folder-guard announcement without interrupting a turn."""
        with self._alert_lock:
            if self._interaction_open:
                return

            previous = self._current_state
            self._speak_alert_locked(text)
            self._state(previous)

    def _on_follow_up_expired(self):
        """Release queued announcements when the follow-up expires."""
        self._end_interaction()

    def _on_status(self, status):
        """Called by the listener when it starts or stops accepting a
        follow-up, including when the window expires mid-wait."""
        # The microphone is still armed during a recitation -- that is how
        # "stop" is heard. _state keeps the HUD on reciting while a verse
        # is sounding, and lets this through while the recitation is paused.
        self._state(LISTENING if status == "listening" else IDLE)

    def _on_wake(self):
        """Called when JARVIS hears his name with no command attached."""
        self._state(LISTENING)
        self._heard("")
        self._say(phrases.pick("wake"))
        self._state(LISTENING)

    def _on_pattern_suggestion(self, pattern):
        """Speak a newly detected pattern suggestion once."""
        result = commands.offer_pattern(pattern)

        if result:
            self._run_query(result)

    def _on_pattern_due(self, patterns):
        """Run patterns already confirmed for automatic execution."""
        for pattern in patterns:
            result = commands.run_pattern(pattern)

            if result:
                if result.get("kind") == "query":
                    self._run_query(result)
                else:
                    self._run_action(result)

    def _on_phone_command(self, text):
        """A command from the phone, recorded as its own request (request_log)."""
        request = request_log.begin("phone")
        started = time.monotonic()

        try:
            return self._phone_command(text)
        finally:
            request_log.end(request, "answered",
                            decide=time.monotonic() - started)

    def _phone_command(self, text):
        """_phone_work, holding the HUD on it: what the desk asked for meanwhile (standby or listening),
        or what it was showing before, is shown once every phone command has finished."""
        with self._phone_lock:
            if not self._phone_working:
                waiting = self._current_state
                self._after_phone = waiting if waiting in (IDLE, LISTENING) else None
            self._phone_working += 1

        try:
            return self._phone_work(text)
        finally:
            with self._phone_lock:
                self._phone_working -= 1
                done = not self._phone_working
                after, self._after_phone = (self._after_phone, None) if done else (None, self._after_phone)

            if done:
                self._state(after or IDLE)

    def _phone_work(self, text):
        """Run a command that came from the phone, and return the words.

        Deliberately does not go through _run_query/_run_action: those
        call _say(), which plays through the PC speakers. Someone
        holding their phone in another room does not want their desk
        talking to an empty room -- the reply belongs to the device
        that asked for it. The HUD is still updated, so the desk shows
        what happened even though it stays quiet.
        """
        self._heard(text)
        self._state(THINKING)

        try:
            result = handle_command(text)
        except Exception as error:
            print(f"[JARVIS] phone command error: {error}")
            return phrases.pick("wrong")

        # Calling, WhatsApp and texting can only happen on the device
        # holding the SIM. commands.py cannot know which device asked,
        # so it answers for the desk; here we do know, and replace that
        # with the link the phone should open.

        if result and result.get("intent") == "phone_action":
            prepared = contacts.prepare(
                result.get("application"),
                result.get("text") or "",
                result.get("project"),
            )

            self._reply(prepared["spoken"])

            return prepared

        if not result:
            return phrases.pick("unknown")

        try:
            if result.get("kind") == "query":
                spoken = result["action"]() or phrases.pick("cannot_find")
            else:
                # An action's confirmation is fixed up front; the work
                # itself still has to run.
                spoken = result.get("response") or phrases.pick("done")
                result["action"]()
        except Exception as error:
            print(f"[JARVIS] phone action error: {error}")
            spoken = phrases.pick("failed")

        spoken = phrases.plain(spoken)

        self._reply(spoken)

        return spoken

    def run(self):
        # The voice starts loading before anything is said (speech.start_voice).
        start_voice()

        set_wake_listener(self._on_wake)
        set_status_listener(self._on_status)
        set_follow_up_expired_listener(self._on_follow_up_expired)
        reminder_manager.set_alert_listener(self._on_alert)

        # A phone on the same network drives the same assistant. The
        # handler runs on the server's own thread, which is why
        # handle_command serialises itself -- see _command_lock.
        phone_server.set_handler(self._on_phone_command)
        phone_server.set_look_handler(look_at_phone_picture)
        phone_server.set_sensor_handler(self._on_sensor)
        phone_server.start()

        # The systems check runs on the HUD while he greets you, not before:
        # nothing waits for it. After the phone link, so that line is true.
        self._start_boot()

        # Connected services come up in the background rather than on the
        # first request that needs one -- once the boot animation has played,
        # not during it: loading their client library held the HUD still for
        # about a second mid-animation. The check's SERVICES line says READY
        # (configured, connecting on first use) and the services strip shows
        # what connected; while the check is still on screen, its line is
        # updated to what really connected.
        mcp_services.connect_in_background(
            lambda counts: self._hud.boot_updated.emit(
                "SERVICES", *boot.services_line(*counts)),
            delay=boot.DURATION if boot.enabled() else 0.0,
        )

        self._say(_greeting())

        # Anything noticed while JARVIS was closed is mentioned now, rather
        # than having been said to an empty room.
        try:
            missed = catch_up()

            if missed:
                # Announced as well as said. These call _say() directly
                # rather than going through _on_alert, so without this
                # they reach the desk and never the phone -- and they
                # are exactly the "what did I miss" content the phone
                # queue exists for. The queue holds them, so opening
                # the phone later still shows what was said at startup.
                phone_server.announce(missed)
                self._say(missed)

        except Exception as error:
            print(f"[JARVIS] could not catch up: {error}")

        # The calendar is JARVIS's own, so it is read back whether or not
        # any calendar application exists on the machine.
        try:
            ahead = diary.briefing()

            if ahead:
                phone_server.announce(ahead)
                self._say(ahead)

        except Exception as error:
            print(f"[JARVIS] could not read the diary: {error}")

        # Everything that speaks unprompted starts here and not before.
        # The greeting, what was missed while JARVIS was closed, and the
        # diary are a scripted opening; a monitor started earlier talks
        # over it. The folder check matters most, because start() runs it
        # synchronously -- where that call sits is where its line lands.
        battery_monitor.set_alert_listener(self._on_alert)
        battery_monitor.start()

        folder_guard.folder_guard.set_listener(self._on_folder_guard)
        folder_guard.folder_guard.set_follow_up_listener(self._open_follow_up)
        folder_guard.folder_guard.set_busy_checker(
            lambda: self._interaction_open)
        folder_guard.folder_guard.start()

        # Observations share the reminder announcer, so once the opening
        # is done they queue behind whatever JARVIS is saying rather than
        # talking over him.
        watcher.set_listener(self._on_alert)
        watcher.start()

        # The gold trader, if switched on and an OANDA demo token is set; it
        # speaks only when it trades, a trade closes, or it stands down.
        gold_trader.set_listener(self._on_alert)
        gold_trader.start()

        # The daily trend trader, on its own settings and its own trades at OANDA; it speaks only when it
        # trades, moves a stop, or a trade closes.
        trend_trader.set_listener(self._on_alert)
        trend_trader.start()

        pattern_monitor.set_due_listener(self._on_pattern_due)
        pattern_monitor.set_suggestion_listener(self._on_pattern_suggestion)
        pattern_monitor.start()

        # Warm the cache for stock replies while the greeting plays, so the
        # first "Done, sir." does not wait on a network round trip.
        threading.Thread(target=prewarm, daemon=True).start()

        # Encode the command log for "when did I last ask about ..." in the
        # background, so the first such question does not wait for it.
        threading.Thread(target=log_search.index_quietly, daemon=True).start()
        threading.Thread(target=report_search.index_quietly,
                         daemon=True).start()

        while not self._stop.is_set():
            # The HUD state is driven by voice.set_status_listener, which
            # fires when the follow-up window actually opens or expires.
            self._clear_last_turn()

            # A new turn starts unstopped.
            self._in_turn = False
            self._turn_stopped.clear()

            _listen_started = time.monotonic()

            try:
                command = listen()
                follow_up_answered = consume_follow_up_answer()
                named = last_was_named()
            except Exception as error:
                print(f"[JARVIS] listener error: {error}")
                continue

            self._unnamed_turns = 0 if named else self._unnamed_turns + 1

            _heard_at = time.monotonic()

            if self._stop.is_set():
                break

            if not command:
                continue

            self._show_command(command)

            if command.lower().strip() == "quit":
                self._say("Shutting down.")
                break

            self._in_turn = True
            self._begin_interaction()
            self._state(THINKING)

            # One record per request: how it was heard, which way it went, which AI and voice, how long.
            request = request_log.begin("desk")

            # Spoken at the desk: you are in the room, so movement there now
            # is you and not a return. (A command from the phone could come
            # from anywhere, so it does not count.)
            sensors.heard_you()
            mark_turn()

            try:
                started = time.monotonic()
                result = handle_command(command)

                if TIMING:
                    print(
                        f"[timing] interpret {time.monotonic() - started:.2f}s"
                    )
            except Exception as error:
                print(f"[JARVIS] command error: {error}")
                self._say(phrases.pick("wrong"))
                request_log.end(request, "error",
                                decide=time.monotonic() - _heard_at)
                self._close_turn()
                continue

            if not result:
                # Not understood: likely not meant for him. The turn ends here -- no follow-up window, and
                # anything that queued behind it (a gold trade, a battery warning) is said now.
                self._say(phrases.pick("unknown"))
                request_log.end(request, "not understood",
                                decide=time.monotonic() - _heard_at)
                self._close_turn()
                continue

            if not named and result.get("intent") in NAMED_ONLY_INTENTS:
                print(
                    f"[JARVIS] {result.get('intent')} needs his name in a follow-up; not done")
                self._say(phrases.pick("name_first"))
                request_log.end(request, "needs his name",
                                decide=time.monotonic() - _heard_at)
                self._close_turn()
                continue

            _handled_at = time.monotonic()

            if result.get("kind") == "query":
                self._run_query(result)
            else:
                self._run_action(result)

            # How long from hearing you to his first word, for "status report".
            if first_sound() is not None:
                status_report.note_turn(first_sound() - _heard_at)

            request_log.end(
                request, "stopped" if self._turn_stopped.is_set() else "answered",
                to_first_word=(
                    first_sound() - _heard_at) if first_sound() is not None else None,
                decide=_handled_at - _heard_at,
                respond=time.monotonic() - _handled_at,
            )

            # The night just gone, once a morning, after the first answer of
            # it: queued like any announcement, so it waits for the turn.
            try:
                night = sensor_history.morning_report()
            except Exception as error:
                print(f"[JARVIS] could not report the night: {error}")
                night = None

            if night:
                self._on_alert(night)

            if TIMING:
                _done_at = time.monotonic()
                print(
                    "[turn] listen+transcribe "
                    f"{_heard_at - _listen_started:.2f}s | "
                    f"decide {_handled_at - _heard_at:.2f}s | "
                    f"respond {_done_at - _handled_at:.2f}s | "
                    f"total after speaking {_done_at - _heard_at:.2f}s"
                )

            # The interaction stays protected until the follow-up is
            # answered or expires. Only then may unsolicited announcements
            # speak.
            if self._turn_stopped.is_set():
                # Stopped: standby, as if the turn had ended with no
                # follow-up. Queued announcements are read out as normal.
                disarm()
                self._end_interaction()
            elif FOLLOW_UP and self._unnamed_turns < FOLLOW_UP_TURNS:
                if follow_up_answered:
                    self._finish_answered_follow_up()
                else:
                    self._open_follow_up()
            else:
                # Out of follow-ups without his name, or follow-ups off: his name is needed again.
                disarm()
                self._end_interaction()

            self._in_turn = False
            self._state(IDLE)

        self._state(IDLE)
        reminder_manager.cancel_all()
        battery_monitor.stop()
        watcher.stop()
        gold_trader.stop()
        trend_trader.stop()
        pattern_monitor.stop()
        phone_server.stop()
        folder_guard.folder_guard.stop()
        camera.release()
        market_monitor.stop()
        self._hud.shutdown.emit()


_faults_seen = set()

# Set by main() to ask for a clean shutdown. _report_fault calls it when a KeyboardInterrupt reaches the
# excepthook, so a stray Ctrl+C that lands in a Qt slot stops JARVIS rather than being printed and swallowed.
_request_stop = None


def _interrupt_handler(request_shutdown, force):
    """A Ctrl+C / Ctrl+Break handler: the first interrupt asks for a clean shutdown, a second forces it.

    Kept apart from the Qt wiring so it can be checked on its own.
    """
    asked = {"once": False}

    def handle(signum=None, frame=None):
        if asked["once"]:
            force()
            return

        asked["once"] = True
        request_shutdown()

    return handle


def _install_interrupt(app, hud):
    """Make Ctrl+C stop JARVIS. In the Qt event loop a KeyboardInterrupt is printed and the loop carries on,
    so Ctrl+C left JARVIS running (14 October 2026). This asks for the normal shutdown on the first press and
    forces it on a second, in case the shutdown itself hangs. A bare timer keeps Python waking often enough to
    run the handler even if every other timer has stopped -- the very case the stall watch is there for.
    """
    global _request_stop

    def request_shutdown():
        print("\n[JARVIS] stopping; press Ctrl+C again to force.", flush=True)
        # Deferred onto the event loop: the handler runs between bytecodes, and the teardown belongs on the
        # HUD's own thread. shutdown() hides the panels and quits 400 ms later (see where it is connected).
        QTimer.singleShot(0, hud.shutdown.emit)

    def force():
        # Straight to the console: print goes through debug_output's queue, and its writer thread never gets
        # to the line before os._exit ends the process. None when there is no console (a windowed build).
        console = sys.__stdout__

        if console is not None:
            try:
                console.write("\n[JARVIS] forcing shutdown.\n")
                console.flush()
            except (OSError, ValueError):
                pass

        os._exit(1)

    _request_stop = request_shutdown
    handle = _interrupt_handler(request_shutdown, force)

    for name in ("SIGINT", "SIGBREAK"):
        number = getattr(signal, name, None)

        if number is not None:
            try:
                signal.signal(number, handle)
            except (ValueError, OSError) as error:
                # Not the main thread, or the platform will not take it: Ctrl+C then keeps its default.
                print(
                    f"[JARVIS] could not install the {name} handler: {error}")

    # Python runs a signal handler only when the interpreter regains control; this wakes it five times a
    # second whatever the HUD is doing, so Ctrl+C still lands when the HUD itself has frozen.
    pulse = QTimer(app)
    pulse.timeout.connect(lambda: None)
    pulse.start(200)
    # a reference, so it is not garbage-collected
    app._jarvis_interrupt_pulse = pulse


def _report_fault(kind, error, trace):
    """A fault inside a Qt event -- a panel drawing, a click -- is reported, not fatal.

    PyQt aborts the whole application on an exception it cannot hand back, so one panel's
    mistake would otherwise close JARVIS. Each fault is printed once: a drawing fault would
    otherwise repeat on every frame.
    """
    if issubclass(kind, KeyboardInterrupt):
        # In the Qt event loop a KeyboardInterrupt is only printed and the loop runs on, so on its own it
        # never stopped JARVIS. Ask for the clean shutdown main installed instead.
        if _request_stop is not None:
            _request_stop()
        else:
            sys.__excepthook__(kind, error, trace)
        return

    where = traceback.extract_tb(trace)[-1] if trace else None
    key = (kind, where.filename, where.lineno) if where else (kind, str(error))

    if key in _faults_seen:
        return

    _faults_seen.add(key)
    traceback.print_exception(kind, error, trace)
    print("[JARVIS] that fault was reported, not fatal; carrying on")


def main():
    sys.excepthook = _report_fault

    # Requests are recorded only by JARVIS himself: a test that imports the same code adds nothing.
    request_log.enable()
    app = QApplication(sys.argv)

    # Says in the console when the HUD freezes, for how long, and in what.
    stall_watch.start()
    app.setQuitOnLastWindowClosed(True)

    hud = Hud()
    hud.show()

    # Ctrl+C (and Ctrl+Break) stop JARVIS cleanly from here on.
    _install_interrupt(app, hud)

    set_sentence_listener(
        lambda index: hud.reply_sentence_changed.emit(index)
    )

    # The news panel lives on the main thread with the HUD. The worker only
    # ever emits signals to it, which is the one thread-safe way to drive a
    # Qt widget from elsewhere.
    panel = NewsPanel()
    panel.set_anchor(hud)

    # A ray of light joining the two panels, in its own window because
    # nothing can be drawn in the gap between them otherwise.
    beam = Beam(panel, hud)

    # Charts get their own panel, projected the same way.
    chart = ChartPanel()
    chart.set_anchor(hud)
    chart_beam = Beam(chart, hud)

    def chart_update(data, title):
        if data:
            chart.show_chart.emit(data, title)
            chart_beam.shown.emit()
        else:
            chart.hide_chart.emit()
            chart_beam.hidden.emit()

    set_chart_listener(chart_update)
    chart.closed.connect(chart_beam.hidden.emit)

    # The camera view gets its own panel, projected like the others.
    view = CameraPanel()
    view.set_anchor(hud)
    view_beam = Beam(view, hud)

    def camera_update(data, caption):
        if data:
            view.show_view.emit(data, caption)
            view_beam.shown.emit()
        else:
            view.hide_view.emit()
            view_beam.hidden.emit()

    set_camera_listener(camera_update)

    # Every camera at once, in the same panel: a tile each, tapped to make one big, BACK to return.
    def camera_grid_update(event, payload):
        if event == "grid":
            view.show_grid.emit(payload)
            view_beam.shown.emit()
        elif event == "frame":
            view.grid_frame.emit(payload[0], payload[1])
        elif event == "focus":
            view.focus_camera.emit(payload or "")
        elif event == "marks":
            view.marks.emit(payload)

    set_camera_grid_listener(camera_grid_update)

    # The fetched-image panel gets its own beam too, same as camera/chart.
    # Named "photo" rather than "picture" to avoid reading like the news
    # panel's unrelated picture.emit signal a few lines below.
    photo = ImagePanel()
    photo.set_anchor(hud)
    photo_beam = Beam(photo, hud)

    def image_update(data, title, caption, caption_link, scale):
        if data:
            photo.show_view.emit(data, title, caption, caption_link, scale)
            photo_beam.shown.emit()
        else:
            photo.hide_view.emit()
            photo_beam.hidden.emit()

    set_image_listener(image_update)

    # The three-candidate picker gets its own panel and beam too. Its
    # click path runs straight into select_image_choice rather than
    # through handle_command, on the Qt main thread — same shape as the
    # reactor-core click above.
    choices = ImageChoicesPanel()
    choices.set_anchor(hud)
    choices_beam = Beam(choices, hud)

    def choices_update(items):
        if items:
            choices.show_choices.emit(items)
            choices_beam.shown.emit()
        else:
            choices.hide_choices.emit()
            choices_beam.hidden.emit()

    set_choices_listener(choices_update)
    choices.choice_clicked.connect(select_image_choice)

    # The mind view gets its own panel, projected like the others — but
    # unlike camera/chart it never receives a one-off image. It's fed the
    # HUD's own state/amplitude/level signals directly, so its pulses come
    # from the same real activity the ring itself reacts to.
    brain = BrainPanel()
    brain.set_anchor(hud)
    brain_beam = Beam(brain, hud)

    def brain_update(visible):
        if visible:
            brain.show_brain.emit()
            brain_beam.shown.emit()
        else:
            brain.hide_brain.emit()
            brain_beam.hidden.emit()

    set_brain_listener(brain_update)

    # The sensors, docked on top of the HUD rather than beamed beside it.
    # sensors.py tells it of every report from the web server's thread;
    # the signal carries that onto this one.
    sensor_panel = SensorPanel()
    sensor_panel.set_anchor(hud)
    sensors.set_listener(sensor_panel.updated.emit)
    hud.shutdown.connect(sensor_panel.hide_requested.emit)

    # Shutting down, boards still reporting are heard and ignored: nothing
    # is said, and nothing reaches a HUD that is being taken apart.
    def sensors_closed():
        sensors.set_listener(None)
        phone_server.set_sensor_handler(None)

    hud.shutdown.connect(sensors_closed)

    # The file hologram, beamed out beside the HUD like the other panels.
    # file_hologram decides what to show, from the command thread; the
    # signals carry it onto this one.
    files_hologram = FilesPanel()
    files_hologram.set_anchor(hud)
    files_beam = Beam(files_hologram, hud)

    def files_shown(view):
        # One hologram at a time beside the HUD: the files replace the house.
        if house.showing():
            house.close()

        files_hologram.show_view.emit(view)
        files_beam.shown.emit()

    def files_hidden():
        files_hologram.hide_view.emit()
        files_beam.hidden.emit()

    file_hologram.set_listeners(on_view=files_shown, on_hide=files_hidden)

    # A card clicked opens its folder or shows its first lines, quietly:
    # off this thread, since a big PDF takes a moment to read.
    files_hologram.card_clicked.connect(
        lambda number: threading.Thread(target=file_hologram.click, args=(number,), daemon=True).start())
    # The arrows on the hologram: back out of a folder, or turn a page.
    files_hologram.nav_clicked.connect(
        lambda which: threading.Thread(target=file_hologram.navigate, args=(which,), daemon=True).start())
    hud.shutdown.connect(files_hidden)

    # The house hologram: the floor plan in house.json with the boards'
    # readings on it, beamed out where the files are, and never both at once.
    house_hologram = HousePanel()
    house_hologram.set_anchor(hud)
    house_beam = Beam(house_hologram, hud)

    def house_shown(view):
        if file_hologram.showing():
            file_hologram.close()

        house_hologram.show_view.emit(view)
        house_beam.shown.emit()

    def house_hidden():
        house_hologram.hide_view.emit()
        house_beam.hidden.emit()

    house.set_listeners(on_view=house_shown, on_hide=house_hidden)
    # Each report redraws it while it is up; sensors.py calls this on the
    # web server's thread and the signal carries the view across.
    sensors.add_listener(house.refresh)
    # Answers name a board's room as the plan does ("your room"), and a
    # return is only "welcome back" when your phone is home too.
    sensors.set_namer(house.room_of)
    sensors.set_presence(presence.phone)
    # Every reading kept, for "how warm did my room get overnight", and a
    # word when a room has been too damp or too warm for too long.
    sensors.set_recorder(sensor_history.record)
    house_hologram.room_clicked.connect(
        lambda name: threading.Thread(target=house.tapped, args=(name,), daemon=True).start())
    hud.shutdown.connect(house_hidden)
    hud.shutdown.connect(lambda: sensors.remove_listener(house.refresh))

    def on_files_dropped(paths):
        def load():
            try:
                image_paths = [
                    path
                    for path in paths
                    if images.supports_path(path)
                ]

                document_paths = [
                    path
                    for path in paths
                    if not images.supports_path(path)
                ]

                messages = []

                if document_paths:
                    result = documents.add_paths(document_paths)

                    if result:
                        messages.append(result)

                for path in image_paths:
                    if load_dropped_image(path):
                        messages.append(
                            f"Loaded {Path(path).stem} as the current reference image, sir."
                        )
                    else:
                        messages.append(
                            f"I couldn't load {Path(path).name} as an image, sir."
                        )

                if messages:
                    hud.reply_changed.emit(" ".join(messages))

            except Exception as exc:
                hud.reply_changed.emit(
                    f"I couldn't load the dropped files: {exc}"
                )

        threading.Thread(target=load, daemon=True).start()

    hud.files_dropped.connect(on_files_dropped)

    hud.state_changed.connect(brain.state_changed.emit)
    hud.amplitude_changed.connect(brain.amplitude_changed.emit)
    hud.level_changed.connect(brain.level_changed.emit)

    def on_documents_changed():
        hud.documents_changed.emit(documents.count())

    documents.set_listener(on_documents_changed)

    # Clicking the reactor core toggles the mind view. This runs on the Qt
    # main thread (a direct signal from the HUD's own click), so it can
    # call straight into commands rather than needing a worker thread.
    hud.core_clicked.connect(toggle_brain_view)

    def news_update(region, items):
        if region is None:
            panel.hide_news.emit()
            beam.hidden.emit()
        else:
            panel.show_news.emit(region, items or [])
            beam.shown.emit()

    set_news_listener(news_update)
    set_highlight_listener(panel.highlight.emit)
    set_picture_listener(panel.picture.emit)

    # Prices refresh in the background and appear along the foot of the news
    # panel, so the HUD itself stays uncluttered.
    market_monitor.set_listener(panel.markets.emit)
    market_monitor.start()

    # Feed the voice envelope to the ring. Emitting a signal is thread-safe,
    # which matters because playback runs on the worker/audio thread.
    set_amplitude_listener(hud.amplitude_changed.emit)

    # The stop button appears only while there is speech to stop.
    set_speaking_listener(hud.speaking_changed.emit)
    set_confirmation_listener(
        lambda seconds, outcome: hud.confirmation_changed.emit(
            float(seconds or 0.0), outcome or "")
    )

    # The services strip: what mcp.json lists, lit by what each really does.
    try:
        hud.services_listed.emit(list(mcp_services.configured()))
    except Exception as error:
        print(f"[JARVIS] could not list connected services: {error}")

    mcp_services.set_activity_listener(
        lambda name, state: hud.service_activity.emit(str(name), str(state))
    )

    # What services report as live (OBS recording, say), watched quietly.
    mcp_services.set_flash_listener(
        lambda word: hud.live_flash.emit(str(word)))
    protocols.set_flash_listener(lambda word: hud.live_flash.emit(str(word)))
    mcp_services.start_live(
        lambda key, label, active, paused, seconds, colour: hud.live_status.emit(
            str(key), str(label), bool(active), bool(
                paused), float(seconds), str(colour)
        )
    )
    hud.shutdown.connect(mcp_services.stop_live)

    # Microphone levels drive the waveform when JARVIS is not talking.
    set_level_listener(hud.level_changed.emit)

    assistant = Assistant(hud)
    # A protocol's {"say"} and {"command"} steps speak and act as JARVIS does.
    protocols.set_voice(say=assistant._say, run=assistant._run_said)
    # The recitation page, projected like the news and chart panels. Built
    # here rather than in Assistant because the gate, the HUD state and the
    # page all have to move together, and this is the one place all three
    # are in reach.
    page = QuranPanel()
    page.set_anchor(hud)
    page_beam = Beam(page, hud)

    def recitation_began(state):
        # Announcements queue for the whole session and are released when
        # it ends, which is why this brackets rather than interleaves.
        assistant._begin_interaction()

        # Claimed here rather than on the first verse. A verse that is
        # not cached yet has to be fetched first, so waiting for it left
        # the HUD reading LISTENING for the seconds before any sound.
        assistant._state(RECITING)

        page.began.emit(state)
        page_beam.shown.emit()

    def recitation_verse(verse, state):
        assistant._on_recitation_verse(state)
        page.verse.emit(verse, state)

    def recitation_ended(reason, state):
        page.ended.emit(reason)

        # Only an explicit stop takes the page away. Finishing a verse
        # is the moment the verse box and the auto tick are most wanted.
        if reason == "stopped":
            page_beam.hidden.emit()

        assistant._on_recitation_end(reason)

    def recitation_hidden():
        # Signals rather than calls: a spoken "close the quran" arrives on
        # a command thread, and a widget belongs to the thread it lives on.
        page.dismissed.emit()
        page_beam.hidden.emit()

    recitation.set_listeners(
        on_begin=recitation_began,
        on_verse=recitation_verse,
        on_end=recitation_ended,
        on_error=page.message.emit,
        on_hide=recitation_hidden,
    )

    def page_jump(ayah):
        session = recitation.latest()

        if not session:
            return

        # jump() answers with a sentence when the verse is out of range,
        # which belongs on the page rather than spoken over the recitation.
        refusal = session.jump(ayah)

        if refusal:
            page.message.emit(refusal)

    def page_auto(on):
        session = recitation.latest()

        if not session:
            return

        session.set_auto(on)

        # Ticking auto after a single verse means "carry on from here",
        # so it starts again at the next verse rather than repeating the
        # one just heard.
        if on and not session.running and session.ayah < session.total:
            session.ayah += 1
            session.start()

    def page_pause(paused):
        session = recitation.latest()

        if not session:
            return

        session.pause() if paused else session.resume()

        # Paused shows standby, resumed shows reciting again: _state
        # decides which from the session, so this only has to ask.
        assistant._state(IDLE)

    def page_reciter(identifier):
        session = recitation.latest()

        if session:
            # Takes effect on the next verse: the one sounding was
            # already fetched, and cutting it to swap voices mid-ayah
            # would be worse than finishing it.
            session.reciter = identifier

    page.jump_requested.connect(page_jump)
    page.auto_changed.connect(page_auto)
    page.pause_changed.connect(page_pause)
    page.stop_requested.connect(lambda: recitation.dismiss())
    page.reciter_changed.connect(page_reciter)

    # 189 audio editions, fetched once and cached. Off the main thread so
    # a slow first call cannot stall the HUD.
    threading.Thread(
        target=lambda: page.reciters_loaded.emit(quran.reciters()),
        daemon=True,
    ).start()
    # The radar, projected like the recitation page. aircraft.py fetches
    # on its own thread and hands the result here; nothing in this block
    # touches the network, and nothing in aircraft.py touches a window.
    radar = RadarPanel()
    radar.set_anchor(hud)
    radar_beam = Beam(radar, hud)

    def radar_updated(craft, here, source, radius_nm):
        radar.updated.emit(list(craft), tuple(here), source, float(radius_nm))
        radar_beam.shown.emit()

    # Through the signal, not straight to hide(): the request arrives on
    # the command thread and a Qt timer may only be stopped by its own.
    # The callout goes through the same gate as every other unprompted
    # announcement, so it queues behind a recitation or a follow-up
    # rather than talking over one.
    aircraft.set_listeners(on_update=radar_updated,
                           on_hide=radar.hide_requested.emit,
                           on_callout=assistant._on_alert)

    def find_place(latitude, longitude, identifier):
        """Name the ground under an aircraft, off the drawing thread."""
        def look():
            name = places.describe_point(latitude, longitude)

            # None means the lookup itself failed, so the panel is told
            # to forget it was asked and may ask again. A name, or an
            # empty one, is an answer either way and is kept.
            if name is None:
                radar.place_failed.emit(identifier)
            else:
                radar.place_known.emit(identifier, name)

        threading.Thread(target=look, daemon=True).start()

    radar.place_wanted.connect(find_place)

    # Closing the face stops the feed. Without this it would keep asking
    # for traffic nobody is looking at, for the rest of the session.
    radar.closed.connect(aircraft.stop_watching)
    radar.closed.connect(radar_beam.hidden.emit)

    hud.shutdown.connect(aircraft.stop_watching)
    hud.shutdown.connect(radar.hide)
    hud.shutdown.connect(radar_beam.hidden.emit)

    # The sandbox: the MEV scanner's console on its own panel, projected
    # like the rest. Voice opens and closes the panel; starting the
    # scanner is a click on ARM, never a spoken word, so a misheard
    # command cannot begin trading. The MEV process runs in its own
    # venv, in a scrubbed environment, with output sanitised before it
    # reaches the display.
    sandbox = MevPanel()
    sandbox.set_anchor(hud)
    sandbox_beam = Beam(sandbox, hud)

    def sandbox_update(action):
        if action == "show":
            sandbox.show_requested.emit()
            sandbox_beam.shown.emit()
        else:
            sandbox.hide_requested.emit()
            sandbox_beam.hidden.emit()

    set_sandbox_listener(sandbox_update)

    # Panel to runner: both block, so off-thread.
    sandbox.arm_clicked.connect(
        lambda: threading.Thread(
            target=mev_runner.arm, daemon=True).start())
    sandbox.disarm_clicked.connect(
        lambda: threading.Thread(
            target=mev_runner.disarm, daemon=True).start())

    # --- ARBITRAGE PANEL ---
    arb_sandbox = ArbPanel()
    arb_sandbox.set_anchor(hud)
    arb_sandbox_beam = Beam(arb_sandbox, hud)

    def arb_sandbox_update(action):
        if action == "show":
            arb_sandbox.show_requested.emit()
            arb_sandbox_beam.shown.emit()
        else:
            arb_sandbox.hide_requested.emit()
            arb_sandbox_beam.hidden.emit()

    commands.set_arb_sandbox_listener(arb_sandbox_update)

    # Connect the ARM button to the runner (both block, so use a thread)
    arb_sandbox.arm_clicked.connect(
        lambda: threading.Thread(target=arb_runner.arm, args=(
            arb_sandbox.line_received.emit, arb_sandbox.status_changed.emit
        ), daemon=True).start()
    )
    arb_sandbox.disarm_clicked.connect(
        lambda: threading.Thread(target=arb_runner.disarm, args=(
            arb_sandbox.status_changed.emit,
        ), daemon=True).start()
    )

    # Closing the panel or shutting JARVIS down stops the bot
    arb_sandbox.closed.connect(arb_sandbox_beam.hidden.emit)
    arb_sandbox.closed.connect(
        lambda: threading.Thread(target=arb_runner.disarm, args=(
            lambda s: None,), daemon=True).start()
    )
    hud.shutdown.connect(arb_sandbox.hide_requested.emit)
    hud.shutdown.connect(arb_sandbox_beam.hidden.emit)

    # Runner to panel: signals only, since the runner emits from its own
    # thread and Qt widgets may only be touched on the main thread.
    def mev_event(kind, text):
        if kind == "line":
            sandbox.line_received.emit(text)
        elif kind == "status":
            sandbox.status_changed.emit(text)

    mev_runner.set_listener(mev_event)

    # Closing the panel or shutting JARVIS down stops the scanner.
    sandbox.closed.connect(sandbox_beam.hidden.emit)
    sandbox.closed.connect(
        lambda: threading.Thread(
            target=mev_runner.disarm, daemon=True).start())
    hud.shutdown.connect(sandbox.hide_requested.emit)
    hud.shutdown.connect(sandbox_beam.hidden.emit)
    hud.shutdown.connect(
        lambda: threading.Thread(
            target=mev_runner.disarm, daemon=True).start())

    # The trader board, projected the same way. trader_watch reads the
    # exchange on its own thread and hands the board here; a refresh that
    # lands after the question was answered is announced through the same
    # gate as every other unprompted announcement.
    traders = TradersPanel()
    traders.set_anchor(hud)
    traders_beam = Beam(traders, hud)

    def traders_board(board):
        traders.show_board.emit(board)
        traders_beam.shown.emit()

    def traders_hide():
        traders.hide_requested.emit()
        traders_beam.hidden.emit()

    def traders_progress(label, done, total):
        hud.progress_changed.emit("traders", label or "", done, total)

    trader_watch.set_listeners(on_board=traders_board, on_hide=traders_hide, on_say=assistant._on_alert,
                               on_progress=traders_progress)
    traders.closed.connect(traders_beam.hidden.emit)
    hud.shutdown.connect(traders.hide_requested.emit)
    hud.shutdown.connect(traders_beam.hidden.emit)

    # The trade plan: a market's chart, its lines and what has to happen
    # before a trade, projected beside the HUD like the trader board.
    plan_panel = TradePlanPanel()
    plan_panel.set_anchor(hud)
    plan_beam = Beam(plan_panel, hud)

    def plan_shown(plan):
        plan_panel.show_plan.emit(plan)
        plan_beam.shown.emit()

    def plan_hidden():
        plan_panel.hide_requested.emit()
        plan_beam.hidden.emit()

    trade_plan.set_listeners(on_plan=plan_shown, on_hide=plan_hidden)
    plan_panel.closed.connect(plan_beam.hidden.emit)
    # Kept current while open: read afresh after each candle closes, off the interface thread.
    plan_panel.refresh_requested.connect(
        lambda: threading.Thread(target=trade_plan.refresh, name="trade-plan", daemon=True).start())
    hud.shutdown.connect(plan_panel.hide_requested.emit)
    hud.shutdown.connect(plan_beam.hidden.emit)

    # Support and resistance watched for gold and silver (trade-plan.json's alert_markets): a finished
    # fifteen-minute candle reaching one is announced through the same gate as other announcements, and the
    # plan opens with what it did there.
    line_watch.set_listeners(on_say=assistant._on_alert,
                             on_show=trade_plan.present)
    line_watch.start()
    hud.shutdown.connect(line_watch.stop)

    # Every Signal Desk market (trade-plan.json's signal_markets) read after each fifteen-minute close: a
    # setup confirming is said, unasked, through the same gate, and a briefing is kept after each four-hour
    # close.
    signal_watch.set_listeners(
        on_say=assistant._on_alert, on_show=trade_plan.present)
    signal_watch.start()
    hud.shutdown.connect(signal_watch.stop)

    # What the house cam recognises on its own board: what comes into view reaches the phone at once, with
    # the camera to open, and is said aloud at once -- held only while you are mid-sentence, and not said
    # at all if your question has just been answered with it (Assistant._on_sighting).
    detections.set_listeners(
        on_say=assistant._on_sighting, on_phone=phone_server.sighting)

    hud.stop_clicked.connect(assistant.stop_speaking)

    # Minimise: the HUD and every panel showing give way to a small core, and
    # clicking the core brings them all back. The beams look after themselves.
    mini_core = MiniCore()
    minimiser = Minimiser(
        hud, mini_core, skip=lambda widget: isinstance(widget, Beam))
    hud.minimise_clicked.connect(minimiser.minimise)
    hud.state_changed.connect(mini_core.state_changed.emit)
    hud.muted_changed.connect(mini_core.muted_changed.emit)
    hud.shutdown.connect(mini_core.hide)

    # Mute: the PC microphone stops counting until pressed again. He still speaks.
    def toggle_mute():
        muted = not is_muted()
        set_muted(muted)
        hud.muted_changed.emit(muted)
        print(f"[JARVIS] microphone {'muted' if muted else 'listening again'}")

    hud.mute_clicked.connect(toggle_mute)

    hud.shutdown.connect(panel.hide_news.emit)
    hud.shutdown.connect(beam.hidden.emit)
    hud.shutdown.connect(chart.hide_chart.emit)
    hud.shutdown.connect(chart_beam.hidden.emit)
    hud.shutdown.connect(view.hide_view.emit)
    hud.shutdown.connect(view_beam.hidden.emit)
    hud.shutdown.connect(photo.hide_view.emit)
    hud.shutdown.connect(photo_beam.hidden.emit)
    hud.shutdown.connect(choices.hide_choices.emit)
    hud.shutdown.connect(choices_beam.hidden.emit)
    hud.shutdown.connect(brain.hide_brain.emit)
    hud.shutdown.connect(brain_beam.hidden.emit)
    hud.shutdown.connect(sandbox.hide_requested.emit)
    hud.shutdown.connect(sandbox_beam.hidden.emit)
    hud.shutdown.connect(lambda: QTimer.singleShot(400, app.quit))
    hud.closed.connect(assistant.stop)

    worker = threading.Thread(target=assistant.run, daemon=True)
    worker.start()

    exit_code = app.exec()

    assistant.stop()

    sys.exit(exit_code)


if __name__ == "__main__":
    main()
