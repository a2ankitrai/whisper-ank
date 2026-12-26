"""Main dictation application with push-to-talk and text processing pipeline."""

from __future__ import annotations

import faulthandler
import os
import queue
import signal
import sys
import tempfile
import threading
import time
from collections import deque
from contextlib import contextmanager
from pathlib import Path

from . import permissions
from .audio_feedback import AudioFeedback
from .audio_recorder import AudioRecorder
from .config import DictationConfig
from .grammar_corrector import create_grammar_corrector
from .keyboard import (
    _resilient_listener_class,
    key_matches,
    live_modifiers,
    make_hotkey_intercept,
    secure_input_enabled,
    secure_input_holder,
)
from .text_processors import (
    FillerRemover,
    SnippetExpander,
    TextProcessor,
    WordCorrector,
)
from .text_typer import TextTyper
from .transcriber import Transcriber
from .translator import ArgosTranslator, Translator


MODIFIER_SYMBOLS = {"ctrl": "⌃", "alt": "⌥", "shift": "⇧", "cmd": "⌘"}

#: Set WISPERANK_LOG_TEXT=1 to write transcribed text to the log (debugging).
LOG_TEXT = os.environ.get("WISPERANK_LOG_TEXT") == "1"

#: How long a transient message ("No speech detected") stays in the menu.
NOTICE_SECONDS = 10


def format_hotkey(modifiers, key: str | None) -> str:
    """Mac-style hotkey label, e.g. ⌥D or ⌃⌥V (modifiers in Apple's order)."""
    mods = "".join(MODIFIER_SYMBOLS[m] for m in MODIFIER_SYMBOLS if m in modifiers)
    return mods + (key.upper() if key else "")


def _describe(text: str) -> str:
    """What to log about user text: the text itself only if opted in."""
    return text if LOG_TEXT else f"{len(text)} characters"


#: Recordings waiting to be transcribed; the prefix lets us find leftovers.
RECORDING_PREFIX = "wisperank-"


@contextmanager
def _full_speed(reason: str):
    """Keep macOS from slowing us down (App Nap) while the user is waiting.

    WisperAnk normally has no window open, which makes it a candidate.
    """
    from Foundation import NSActivityUserInitiatedAllowingIdleSystemSleep, NSProcessInfo

    info = NSProcessInfo.processInfo()
    activity = info.beginActivityWithOptions_reason_(
        NSActivityUserInitiatedAllowingIdleSystemSleep, reason
    )
    try:
        yield
    finally:
        info.endActivity_(activity)


class DictationApp:
    """Main dictation application with push-to-talk and text processing pipeline."""

    #: A toggle recording this long was probably left on by accident. Without
    #: a limit it grows for hours, and transcribing it blocks every later
    #: dictation, which looks like the app has stopped working.
    MAX_TOGGLE_SECONDS = 10 * 60

    def __init__(
        self,
        model_size: str = "base",
        language: str | None = "en",
        enable_grammar: bool = False,
        config: DictationConfig | None = None,
    ):
        # Use config if provided, otherwise build from legacy parameters
        if config is None:
            config = DictationConfig(
                model_size=model_size,
                language=language,
                grammar_engine="languagetool" if enable_grammar else None,
            )

        self.config = config
        # False when started with command-line options (see cli.main).
        self.persist_config = True

        # Core components
        self.recorder = AudioRecorder()
        self.typer = TextTyper()
        self.audio_feedback = AudioFeedback(enabled=config.audio_feedback)
        # The model loads in the background (start_background) so the menu
        # bar appears immediately, even while a first-run download runs.
        self._build_pipeline(config, load_model=False)

        # Legacy compatibility
        self.enable_grammar = config.grammar_engine is not None

        # State
        self.is_recording = False
        self.recording_started_at = 0.0
        self.running = True
        self.pressed_modifiers: set[str] = set()
        self.hotkey = config.hotkey
        self.hotkey_key = config.hotkey_key
        self._hotkey_key_down = False
        self.recording_mode = config.recording_mode
        self.replay_hotkey = config.replay_hotkey
        self.history: deque[str] = deque(maxlen=10)
        self.lock = threading.Lock()

        # Tracks whether the CGEventTap is actually *delivering* key events,
        # not just whether it was created. A tap can be created successfully
        # (no exception, `CGEventTapIsEnabled` reports True) while still
        # receiving zero events, e.g. when the running binary lost Input
        # Monitoring trust (common after a Homebrew Python upgrade replaces
        # the interpreter binary) but Accessibility trust still looks
        # granted. Without this, that failure mode is completely silent.
        self.last_event_at: float | None = None
        self._no_events_warned_at: float | None = None

        # Swallows our hotkeys' trailing keys so Option+D doesn't also type
        # '∂', and the replay combo doesn't also fire the focused app's
        # shortcut for it.
        self._intercept = make_hotkey_intercept(
            lambda: ((self.hotkey, self.hotkey_key), self.replay_hotkey)
        )

        # Recording start/stop is executed on a dedicated worker thread so the
        # keyboard callbacks stay non-blocking (see _worker_loop).
        self.commands: queue.Queue[str] = queue.Queue()
        self.worker: threading.Thread | None = None
        self.command_started_at: tuple[float, str] | None = None

        # Finished recordings are transcribed one at a time, in order, on a
        # single thread: parallel transcriptions could type out of order or
        # interleave their characters.
        self.audio_queue: queue.Queue = queue.Queue()
        self.processor: threading.Thread | None = None
        self.pending = 0  # recordings queued or being transcribed

        # User-facing state for the menu bar (see status()).
        self.model_status = "loading"  # "loading" | "ready" | "error"
        self.problem: str | None = None  # persists until resolved
        self.notice: tuple[str, float] | None = None  # (message, shown at)
        self.permissions: dict[str, bool | None] = {}
        self._permissions_checked_at = 0.0

        # Name of the process holding macOS Secure Event Input while it blocks
        # the hotkey, else None (see _check_secure_input).
        self.secure_input_holder: str | None = None
        self._secure_input_on = False
        self._holder_lookup: threading.Thread | None = None

        self.listener = None
        self.listener_started_at: float | None = None
        self._last_stall_warning: float | None = None

    def _build_pipeline(self, config: DictationConfig, load_model: bool = True) -> None:
        """(Re)build the transcriber and text-processing pipeline from config.

        Builds everything into local variables first and only assigns to
        `self` once all construction succeeds, so a failure (e.g. an
        invalid model size) never leaves the app with a half-updated
        pipeline — see apply_config().
        """
        # Reuse models that are already loaded: a second copy takes seconds and
        # hundreds of MB, just to change e.g. a dictionary entry.
        current = getattr(self, "transcriber", None)
        loaded_model = None
        if (
            load_model
            and current is not None
            and current.model_size == config.model_size
            and current.multilingual == config.multilingual  # picks the engine
        ):
            loaded_model = current.model

        transcriber = Transcriber(
            model_size=config.model_size,
            language=config.language,
            translate=config.translate_to_english,
            multilingual=config.multilingual,
            # Correct spellings also bias Whisper toward the right word.
            hotwords=list(dict.fromkeys([*config.hotwords, *config.dictionary.values()])),
            load=load_model and loaded_model is None,
        )
        if loaded_model is not None:
            transcriber.model = loaded_model
            transcriber.on_gpu = current.on_gpu

        processors: list[TextProcessor] = []

        # 0. Personal dictionary (fix mis-heard words before anything else)
        if config.dictionary:
            processors.append(WordCorrector(config.dictionary))

        # 1. Filler removal (first, to clean up raw transcription)
        if config.remove_fillers:
            processors.append(FillerRemover())

        # 2. Snippet expansion
        if config.all_snippets:
            processors.append(SnippetExpander(config.all_snippets))

        # 3. Grammar correction
        grammar_key = (config.grammar_engine, config.language or "en")
        grammar_corrector = getattr(self, "grammar_corrector", None)
        if grammar_corrector is None or grammar_key != self._grammar_key:
            grammar_corrector = create_grammar_corrector(*grammar_key)
        if grammar_corrector:
            processors.append(grammar_corrector)

        # 4. Translation (English → target language)
        translator: Translator | None = None
        if config.target_language:
            translator = ArgosTranslator(
                source_lang="en",
                target_lang=config.target_language
            )
            processors.append(translator)

        self.transcriber = transcriber
        if load_model:
            self.model_status = "ready"
            self.problem = None
        self.processors = processors
        self.grammar_corrector = grammar_corrector
        self._grammar_key = grammar_key
        self.translator = translator

    # Fields _build_pipeline() actually reads (kept in sync with its body).
    # Anything not in this set can't affect the transcriber/processors, so
    # apply_config() must not pay for a pipeline rebuild when only those
    # fields changed.
    _PIPELINE_FIELDS = (
        "model_size",
        "language",
        "translate_to_english",
        "multilingual",
        "hotwords",
        "grammar_engine",
        "target_language",
        "remove_fillers",
        "snippets",
        "file_snippets",
        "dictionary",
    )

    def apply_config(self, new_config: DictationConfig) -> None:
        """Apply a changed config to the running app without a restart.

        Rebuilds the (possibly slow, possibly failing) pipeline first, and
        only when a pipeline-relevant field actually changed — Transcriber
        eagerly loads the Whisper model, so rebuilding on every call (e.g.
        for a trivial recording-mode toggle from the menu bar) would freeze
        the Cocoa main thread for seconds. Only if the rebuild succeeds do
        the cheap live attributes and self.config get updated, so a bad
        config never leaves the app half-changed.
        """
        if any(
            getattr(self.config, field) != getattr(new_config, field)
            for field in self._PIPELINE_FIELDS
        ):
            self._build_pipeline(new_config)
            self._warm_up_grammar()

        with self.lock:
            self.hotkey = new_config.hotkey
            self.hotkey_key = new_config.hotkey_key
            self.recording_mode = new_config.recording_mode
            self.replay_hotkey = new_config.replay_hotkey
            self.audio_feedback.enabled = new_config.audio_feedback

        self.config = new_config

    # -- Worker -------------------------------------------------------------

    def _worker_loop(self):
        """Serially execute recording commands off the keyboard callback thread.

        macOS disables a CGEventTap whose callback is slow; opening the audio
        stream or playing a sound inside the callback is exactly that kind of
        slow work and used to silently kill the hotkey until a restart.
        """
        while self.running:
            try:
                command = self.commands.get(timeout=0.2)
            except queue.Empty:
                continue

            self.command_started_at = (time.monotonic(), command)
            try:
                if command == "start":
                    self.audio_feedback.play_start()
                    self.recorder.start()
                elif command in ("stop", "stop_forgotten"):
                    self.audio_feedback.play_stop()
                    # Grab the audio here (bounded), but transcribe on a
                    # separate thread: transcription can take seconds and must
                    # never delay the next recording.
                    audio = self.recorder.stop()
                    self._spawn_processing(audio, type_result=command == "stop")
                elif command == "replay":
                    self._replay_last()
            except Exception as e:
                print(f"❌ Recording error: {e}", file=sys.stderr)
                self._show_notice(f"Microphone error: {e}")
                with self.lock:
                    self.is_recording = False
            finally:
                self.command_started_at = None
                self.commands.task_done()

    def _spawn_processing(self, audio, type_result: bool = True):
        """Queue a finished recording for the (single) processing thread."""
        with self.lock:
            self.pending += 1
            if self.processor is None or not self.processor.is_alive():
                self.processor = threading.Thread(
                    target=self._processing_loop, daemon=True
                )
                self.processor.start()
        self.audio_queue.put((audio, type_result))

    def _processing_loop(self):
        """Transcribe and type recordings one at a time, in recording order."""
        while self.running:
            try:
                audio, type_result = self.audio_queue.get(timeout=0.2)
            except queue.Empty:
                continue
            try:
                with _full_speed("Transcribing dictation"):
                    self._process_recording(audio, type_result)
            except Exception as e:
                print(f"❌ Error: {e}", file=sys.stderr)
            finally:
                with self.lock:
                    self.pending -= 1
                self.audio_queue.task_done()

    def wait_for_processing(self, timeout: float = 10.0):
        """Block until queued transcriptions finish (used by tests)."""
        deadline = time.monotonic() + timeout
        while self.pending and time.monotonic() < deadline:
            time.sleep(0.02)

    def _start_recording(self):
        """Flag recording as active and queue the actual work. Caller holds lock."""
        self.is_recording = True
        self.recording_started_at = time.monotonic()
        print("🎤 Recording... (release to transcribe)")
        self.commands.put("start")

    def _stop_recording(self):
        """Flag recording as finished and queue the actual work. Caller holds lock."""
        self.is_recording = False
        self.commands.put("stop")

    def _check_recording_length(self):
        """Finish a toggle recording that was probably left on by accident."""
        with self.lock:
            if (
                not self.is_recording
                or self.recording_mode != "toggle"
                or time.monotonic() - self.recording_started_at < self.MAX_TOGGLE_SECONDS
            ):
                return
            self.is_recording = False
            self.commands.put("stop_forgotten")
        print(f"⚠️  Recording reached {self.MAX_TOGGLE_SECONDS // 60} minutes, stopping it")

    @staticmethod
    def _remove_stale_recordings():
        """Delete recordings left behind when an earlier run was killed."""
        for path in Path(tempfile.gettempdir()).glob(f"{RECORDING_PREFIX}*.wav"):
            path.unlink(missing_ok=True)

    def _replay_last(self):
        """Retype the most recent transcription (replay hotkey)."""
        if not self.history:
            print("⚠️  No previous transcription to replay")
            return
        text = self.history[-1]
        print(f"🔁 Replaying: {_describe(text)}")
        self.typer.type_text(text + " ")

    # -- Keyboard callbacks (must return fast) ------------------------------

    def _on_press(self, key):
        """Handle key press."""
        from pynput.keyboard import Key

        # Recorded for *any* key, not just modifiers: this is how we know the
        # event tap is actually delivering events at all (see last_event_at).
        self.last_event_at = time.monotonic()

        modifier = self._key_to_modifier(key)
        if modifier:
            with self.lock:
                was_full = self.hotkey.issubset(self.pressed_modifiers)
                self.pressed_modifiers.add(modifier)
                now_full = self.hotkey.issubset(self.pressed_modifiers)

                if self.hotkey_key:
                    # Key combo: recording is driven by the trailing key.
                    pass
                elif self.recording_mode == "toggle":
                    # Fire once on the rising edge, not on every repeated
                    # press while the combo stays held down.
                    if now_full and not was_full:
                        if self.is_recording:
                            self._stop_recording()
                        else:
                            self._start_recording()
                elif now_full and not self.is_recording:
                    self._start_recording()
        else:
            if self.hotkey_key and key_matches(key, self.hotkey_key):
                with self.lock:
                    if self.hotkey.issubset(self.pressed_modifiers):
                        # Ignore key auto-repeat while the key stays down.
                        first_press = not self._hotkey_key_down
                        self._hotkey_key_down = True
                        if self.recording_mode == "toggle":
                            if first_press:
                                if self.is_recording:
                                    self._stop_recording()
                                else:
                                    self._start_recording()
                        elif not self.is_recording:
                            self._start_recording()

            # Check against the replay hotkey's trailing key (e.g. the 'v'
            # in cmd+shift+v).
            replay_modifiers, replay_key = self.replay_hotkey
            if key_matches(key, replay_key) and replay_modifiers.issubset(
                self.pressed_modifiers
            ):
                self.commands.put("replay")

    def _on_release(self, key):
        """Handle key release."""
        self.last_event_at = time.monotonic()

        modifier = self._key_to_modifier(key)
        if modifier:
            with self.lock:
                self.pressed_modifiers.discard(modifier)

                if not self.hotkey.issubset(self.pressed_modifiers):
                    self._hotkey_key_down = False

                # Push-to-talk only: toggle mode starts/stops on press, not
                # on release, so recording can continue with no keys held.
                if (
                    self.recording_mode == "push_to_talk"
                    and self.is_recording
                    and not self.hotkey.issubset(self.pressed_modifiers)
                ):
                    self._stop_recording()
        elif self.hotkey_key and key_matches(key, self.hotkey_key):
            with self.lock:
                self._hotkey_key_down = False
                if self.recording_mode == "push_to_talk" and self.is_recording:
                    self._stop_recording()

    def _resync_modifiers(self):
        """Reconcile our tracked key state with the real hardware state.

        Key events can be missed (app in background, event tap disabled,
        Cmd-Tab stealing the release). Without this, `is_recording` could stay
        stuck at True and every later hotkey press would be ignored.
        """
        with self.lock:
            if not self.pressed_modifiers and not self.is_recording:
                # Nothing tracked as held: nothing can be stale.
                return

        try:
            actual = live_modifiers()
        except Exception as e:
            print(f"⚠️  Could not read modifier state: {e}", file=sys.stderr)
            return

        with self.lock:
            if actual == self.pressed_modifiers:
                return
            self.pressed_modifiers = actual
            if (
                self.recording_mode == "push_to_talk"
                and self.is_recording
                and not self.hotkey.issubset(actual)
            ):
                print("⚠️  Missed key release detected, finishing recording")
                self._stop_recording()

    def _check_secure_input(self):
        """Report Secure Event Input turning on or off.

        While any process holds it, event taps get no key events, so the
        hotkey dies silently (Option+D types '∂') without the tap looking
        broken — `_check_event_flow` can't see this. Logs once per change;
        the holder lookup spawns subprocesses, so it only runs on a change.
        """
        enabled = secure_input_enabled()
        if enabled == self._secure_input_on:
            return
        self._secure_input_on = enabled
        if enabled:
            self.secure_input_holder = "another app"

            def lookup():
                # Spawns subprocesses: keep it off the (UI) polling thread.
                holder = secure_input_holder() or "an unknown app"
                if self._secure_input_on:
                    self.secure_input_holder = holder
                print(
                    f"⚠️  Secure Input is on (held by {holder}) — "
                    "macOS blocks the hotkey until it is released. Quit that app "
                    "or leave its password field; if it is stale, lock and unlock "
                    "the screen or log out.",
                    file=sys.stderr,
                )

            self._holder_lookup = threading.Thread(target=lookup, daemon=True)
            self._holder_lookup.start()
        else:
            self.secure_input_holder = None
            print("✅ Secure Input released — the hotkey works again.", file=sys.stderr)

    def _check_event_flow(self, listener_started_at: float):
        """Warn if the keyboard listener is alive but delivering no events.

        A CGEventTap can be created successfully and report itself as
        "enabled" while still never receiving a single key event, most
        commonly because the running binary lost (or never had) Input
        Monitoring trust in System Settings — a separate grant from
        Accessibility, and one that Homebrew silently invalidates every time
        it replaces the Python.framework binary on upgrade. That failure
        mode previously looked identical to "nothing happens", with zero
        diagnostics. Re-warn periodically (not just once) since a user may
        only glance at the log well after startup.
        """
        now = time.monotonic()
        if self.last_event_at is not None:
            self._no_events_warned_at = None
            return

        since_start = now - listener_started_at
        if since_start < 8:
            return
        if self._no_events_warned_at is not None and now - self._no_events_warned_at < 30:
            return

        if permissions.running_as_app():
            # The app checks its own permissions reliably, so with all of them
            # granted, silence just means nobody has typed yet.
            if not self.missing_permissions():
                return
            self._no_events_warned_at = now
            print(
                f"⚠️  No keyboard events received in {since_start:.0f}s, so the "
                "hotkey can't work: WisperAnk is missing Input Monitoring or "
                "Accessibility permission. Click the WisperAnk menu bar icon → "
                "Permissions…, allow both, then choose Restart WisperAnk. If they "
                "already look allowed, use Reset permissions there first.",
                file=sys.stderr,
            )
            return
        self._no_events_warned_at = now
        print(
            f"⚠️  No keyboard events received in {since_start:.0f}s — the hotkey "
            "will not work. This usually means Input Monitoring (not just "
            "Accessibility) permission is missing or stale for:\n"
            f"      {sys.executable}\n"
            "   Fix: System Settings → Privacy & Security → Input Monitoring "
            "(and Accessibility) → remove this entry if present, then re-add "
            "it via the '+' button and restart the app. This commonly happens "
            "again after `brew upgrade python`, which replaces the binary.",
            file=sys.stderr,
        )

    def _key_to_modifier(self, key) -> str | None:
        """Convert pynput key to modifier name."""
        from pynput.keyboard import Key

        mapping = {
            Key.cmd: "cmd",
            Key.cmd_l: "cmd",
            Key.cmd_r: "cmd",
            Key.shift: "shift",
            Key.shift_l: "shift",
            Key.shift_r: "shift",
            Key.ctrl: "ctrl",
            Key.ctrl_l: "ctrl",
            Key.ctrl_r: "ctrl",
            Key.alt: "alt",
            Key.alt_l: "alt",
            Key.alt_r: "alt",
        }
        return mapping.get(key)

    def _process_recording(self, audio=None, type_result: bool = True):
        """Process recorded audio: transcribe and apply processing pipeline.

        With type_result=False the text is only kept for the replay hotkey.
        """
        if audio is None:
            audio = self.recorder.stop()
        started = time.monotonic()
        seconds = 0 if audio is None else len(audio) / 16000
        print(f"⏳ Processing {seconds:.0f}s of audio...")

        if audio is None or len(audio) < 3200:  # < 0.2 seconds
            print("⚠️  Recording too short")
            self._show_notice("Recording too short. Hold the hotkey while you speak.")
            print("🎯 Ready...")
            return

        # Save to temp file
        with tempfile.NamedTemporaryFile(
            prefix=RECORDING_PREFIX, suffix=".wav", delete=False
        ) as f:
            temp_path = Path(f.name)

        try:
            self.recorder.save_wav(audio, temp_path)
            text = self.transcriber.transcribe(temp_path)
            if self.model_status != "ready":  # a failed first load recovered
                self.model_status = "ready"
                self.problem = None

            if text:
                print(f"📝 Transcribed: {_describe(text)} in {time.monotonic() - started:.1f}s")

                # Apply text processing pipeline
                processed = text
                for processor in self.processors:
                    new_text = processor.process(processed)
                    if new_text != processed:
                        processor_name = type(processor).__name__
                        print(f"✨ {processor_name}: {_describe(new_text)}")
                        processed = new_text

                if not processed.strip():
                    # e.g. the whole recording was "umm"
                    print("⚠️  Nothing left to type after processing")
                    self._show_notice("Only filler words were heard, so nothing was typed.")
                    return
                self.history.append(processed)
                if not type_result:
                    replay = format_hotkey(*self.replay_hotkey)
                    self._show_notice(
                        f"Recording stopped after {self.MAX_TOGGLE_SECONDS // 60} minutes. "
                        f"Press {replay} to type it."
                    )
                elif self.typer.type_text(processed + " ") is False:
                    replay = format_hotkey(*self.replay_hotkey)
                    self._show_notice(
                        f"Stopped typing because you switched apps. Press {replay} to retype it."
                    )
            else:
                # Near zero means the microphone delivered silence.
                print(f"⚠️  No speech detected (loudest level {abs(audio).max():.3f} of 1)")
                self._show_notice(
                    "No speech detected. Check the microphone in System Settings → Sound."
                )

        except Exception as e:
            print(f"❌ Error: {e}", file=sys.stderr)
            self._show_notice(f"Transcription failed: {e}")
        finally:
            temp_path.unlink(missing_ok=True)

        print("🎯 Ready...")

    # -- User-facing status -----------------------------------------------

    def _load_model(self) -> None:
        """Load the speech model in the background (first run downloads it)."""
        transcriber = self.transcriber
        try:
            transcriber.load()
        except Exception as e:
            print(f"❌ Could not load the speech model: {e}", file=sys.stderr)
            if transcriber is self.transcriber:
                self.model_status = "error"
                self.problem = (
                    "Couldn't download the speech model. Check your internet "
                    "connection; it retries on your next dictation."
                )
            return
        if transcriber is self.transcriber:
            self.model_status = "ready"
            self.problem = None
        self._warm_up_grammar()

    def _warm_up_grammar(self) -> None:
        """Load the grammar checker now rather than during the first dictation."""
        corrector = self.grammar_corrector
        if corrector is None:
            return
        try:
            corrector.warm_up()
        except Exception as e:
            # It loads again on first use and reports the problem then.
            print(f"⚠️  Grammar checker didn't load ahead of time: {e}", file=sys.stderr)

    def _show_notice(self, message: str) -> None:
        self.notice = (message, time.monotonic())

    def _check_permissions(self, force: bool = False) -> None:
        """Refresh self.permissions (at most every 2s unless forced).

        A keyboard tap created before Input Monitoring and Accessibility were
        both granted never receives events, so when either gets granted the
        listener is restarted.
        """
        now = time.monotonic()
        if not force and now - self._permissions_checked_at < 2:
            return
        self._permissions_checked_at = now
        before = dict(self.permissions)
        self.permissions = permissions.check_all()
        newly_granted = [
            key
            for key in (permissions.INPUT_MONITORING, permissions.ACCESSIBILITY)
            if key in before and not before[key] and self.permissions.get(key)
        ]
        if newly_granted and self.listener is not None:
            print("✅ Permission granted, restarting the keyboard listener")
            try:
                self.listener.stop()
            except Exception:
                pass

    def missing_permissions(self) -> list:
        return permissions.missing(self.permissions)

    def status(self) -> tuple[str, str]:
        """(kind, message) describing what the user should know right now.

        kind is one of: permissions, secure_input, recording, transcribing,
        loading, problem, notice, ready.
        """
        record = format_hotkey(self.hotkey, self.hotkey_key)
        missing = self.missing_permissions()
        if missing:
            names = ", ".join(p.title for p in missing)
            return "permissions", f"Needs permission: {names}"
        if self.secure_input_holder:
            return "secure_input", f"Hotkey blocked by Secure Input ({self.secure_input_holder})"
        if self.is_recording:
            how = "press" if self.recording_mode == "toggle" else "release"
            return "recording", f"Recording… {how} {record} to finish"
        if self.pending:
            return "transcribing", "Transcribing…"
        if self.model_status == "loading":
            return "loading", "Loading speech model… (the first time downloads it)"
        if self.problem:
            return "problem", self.problem
        if self.notice and time.monotonic() - self.notice[1] < NOTICE_SECONDS:
            return "notice", self.notice[0]
        if self.recording_mode == "toggle":
            return "ready", f"Ready. Press {record} to start dictating"
        return "ready", f"Ready. Hold {record} and speak"

    def _handle_signal(self, signum, frame):
        """Handle termination signals gracefully instead of dying abruptly.

        SIGHUP is sent when the controlling terminal closes (e.g. a plain
        `command &` job without nohup); ignoring it keeps the app alive in
        the background. SIGTERM (e.g. from launchd/kill) triggers a clean
        shutdown instead of an abrupt kill.
        """
        if signum == signal.SIGHUP:
            return
        print(f"\n👋 Received signal {signum}, shutting down...")
        self.running = False
        # If the main thread is wedged in a blocking OS call, a graceful exit
        # can never happen; force one shortly after.
        threading.Timer(3.0, self._force_exit).start()

    @staticmethod
    def _force_exit():
        """Last-resort exit used when graceful shutdown stalls."""
        print("⚠️  Graceful shutdown stalled, forcing exit", file=sys.stderr)
        sys.stderr.flush()
        os._exit(1)

    def _print_banner(self) -> None:
        """Print the startup banner (hotkeys, active features)."""
        hotkey_display = "+".join(
            [k.capitalize() for k in sorted(self.hotkey)]
            + ([self.hotkey_key.upper()] if self.hotkey_key else [])
        )
        replay_modifiers, replay_key = self.replay_hotkey
        replay_display = "+".join(
            k.capitalize() for k in sorted(replay_modifiers)
        ) + f"+{replay_key.upper()}"

        print("\n" + "=" * 60)
        print("🎙️  WHISPER DICTATION")
        print("=" * 60)
        if self.recording_mode == "toggle":
            print(f"Press {hotkey_display} to start recording, press again to stop")
        else:
            print(f"Hold {hotkey_display} to record")
            print("Release to transcribe and type")
        print(f"Press {replay_display} to retype the last transcription")
        print("Press Ctrl+C to quit")
        print("-" * 60)

        features = []
        if self.config.multilingual:
            features.append("Multilingual (code-mixing)")
        else:
            features.append(f"Language: {self.config.language or 'auto'}")

        if self.config.translate_to_english:
            features.append("Translation: → English")

        if self.config.target_language:
            features.append(f"Translation: English → {self.config.target_language}")

        if self.config.grammar_engine:
            features.append(f"Grammar: {self.config.grammar_engine}")

        if self.config.remove_fillers:
            features.append("Filler removal: ON")

        if self.config.hotwords:
            features.append(f"Hotwords: {len(self.config.hotwords)}")

        if self.config.dictionary:
            features.append(f"Dictionary: {len(self.config.dictionary)}")
        if self.config.all_snippets:
            features.append(f"Snippets: {len(self.config.all_snippets)}")

        if self.config.audio_feedback:
            features.append("Audio feedback: ON")

        for feature in features:
            print(f"  • {feature}")

        print("=" * 60)
        print("\n🎯 Ready...\n")

    def start_background(self) -> None:
        """Start the worker thread and keyboard listener; returns immediately.

        Shared by headless run() and GUI mode: MenuBarApp calls this, then
        takes the main thread's Cocoa run loop itself instead of running
        the polling loop below.
        """
        faulthandler.enable()
        try:
            faulthandler.register(signal.SIGUSR1, all_threads=True, chain=False)
        except Exception:
            pass

        try:
            signal.signal(signal.SIGHUP, self._handle_signal)
            signal.signal(signal.SIGTERM, self._handle_signal)
        except ValueError:
            # Signals can only be registered from the main thread
            pass

        self._print_banner()
        self._remove_stale_recordings()
        self._check_permissions(force=True)

        if not self.transcriber.loaded:
            threading.Thread(target=self._load_model, daemon=True).start()

        listener_cls = _resilient_listener_class()
        self.worker = threading.Thread(target=self._worker_loop, daemon=True)
        self.worker.start()

        self.listener = listener_cls(
            on_press=self._on_press,
            on_release=self._on_release,
            darwin_intercept=self._intercept,
        )
        self.listener.start()
        self.listener_started_at = time.monotonic()
        self.listener.wait()

    def poll_health(self) -> None:
        """One iteration of periodic health-check work.

        Shared by run()'s headless polling loop and MenuBarApp's
        rumps.Timer — exactly one of those two drives it in a given run,
        they are mutually exclusive main-thread owners.
        """
        self._check_recording_length()

        if not self.listener.running:
            # The listener thread died (permissions revoked, tap creation
            # failed); rebuild it instead of going silent.
            print("⚠️  Keyboard listener stopped, restarting it...")
            try:
                self.listener.stop()
            except Exception:
                pass
            listener_cls = _resilient_listener_class()
            self.listener = listener_cls(
                on_press=self._on_press,
                on_release=self._on_release,
                darwin_intercept=self._intercept,
            )
            self.listener.start()
            self.listener_started_at = time.monotonic()
            self.last_event_at = None
            self._no_events_warned_at = None
            self.listener.wait()
            self._resync_modifiers()
            return

        if self.listener.ensure_tap_enabled():
            print("⚠️  Event tap was disabled by macOS, re-enabled it")

        self._resync_modifiers()
        self._check_permissions()
        self._check_secure_input()
        self._check_event_flow(self.listener_started_at)

        started = self.command_started_at
        if started:
            now = time.monotonic()
            if now - started[0] > 5:
                if (
                    self._last_stall_warning is None
                    or now - self._last_stall_warning > 10
                ):
                    self._last_stall_warning = now
                    print(
                        f"⚠️  Audio command '{started[1]}' has been "
                        f"stuck for {now - started[0]:.0f}s "
                        f"(send SIGUSR1 to this PID for a stack dump)",
                        file=sys.stderr,
                    )

    def run(self) -> None:
        """Run headless (no GUI): start background threads, then poll forever."""
        self.start_background()
        try:
            last_health_check = 0.0
            while self.running:
                time.sleep(0.1)
                now = time.monotonic()
                if now - last_health_check >= 0.5:
                    last_health_check = now
                    self.poll_health()
        except Exception as e:
            print(f"\n❌ Listener error: {e}", file=sys.stderr)
            print(
                "   This is often caused by missing Accessibility/Input "
                "Monitoring permission for the Python process.",
                file=sys.stderr,
            )
        finally:
            self.running = False
            try:
                self.listener.stop()
            except Exception:
                pass
            if self.worker:
                self.worker.join(timeout=2)
            self.recorder.close()
