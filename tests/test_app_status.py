"""DictationApp's user-facing status, ordered processing and model loading."""

import threading
import time
from pathlib import Path
from unittest.mock import MagicMock, patch

import sys
sys.path.insert(0, str(Path(__file__).parent.parent))

import numpy as np
import pytest


@pytest.fixture
def app():
    from whisper_dictation.config import DictationConfig
    from whisper_dictation.dictation_app import DictationApp

    with patch("whisper_dictation.dictation_app.AudioFeedback"), \
         patch("whisper_dictation.dictation_app.TextTyper"), \
         patch("whisper_dictation.dictation_app.Transcriber"), \
         patch("whisper_dictation.dictation_app.AudioRecorder"):
        app = DictationApp(config=DictationConfig())
    app.model_status = "ready"
    app.permissions = {"microphone": True, "input_monitoring": True, "accessibility": True}
    yield app
    app.running = False


class TestFormatHotkey:
    def test_mac_symbols_in_apple_order(self):
        from whisper_dictation.dictation_app import format_hotkey

        assert format_hotkey({"alt"}, "d") == "⌥D"
        assert format_hotkey(frozenset({"alt", "ctrl"}), "v") == "⌃⌥V"
        assert format_hotkey({"shift", "cmd"}, None) == "⇧⌘"


class TestStatus:
    def test_ready(self, app):
        assert app.status() == ("ready", "Ready. Hold ⌥D and speak")
        app.recording_mode = "toggle"
        assert app.status() == ("ready", "Ready. Press ⌥D to start dictating")

    def test_missing_permissions_win_over_everything(self, app):
        app.permissions["accessibility"] = False
        app.permissions["microphone"] = None
        app.is_recording = True
        kind, message = app.status()
        assert kind == "permissions"
        assert message == "Needs permission: Microphone, Accessibility"

    def test_recording_transcribing_loading(self, app):
        app.is_recording = True
        assert app.status()[0] == "recording"
        app.is_recording = False
        app.pending = 1
        assert app.status() == ("transcribing", "Transcribing…")
        app.pending = 0
        app.model_status = "loading"
        assert app.status()[0] == "loading"

    def test_notice_expires(self, app):
        app._show_notice("No speech detected.")
        assert app.status() == ("notice", "No speech detected.")
        app.notice = ("old", time.monotonic() - 60)
        assert app.status()[0] == "ready"

    def test_secure_input(self, app):
        app.secure_input_holder = "1Password"
        assert app.status() == ("secure_input", "Hotkey blocked by Secure Input (1Password)")


class TestModelLoading:
    def test_failed_load_reports_problem_and_recovers(self, app):
        app.model_status = "loading"
        app.transcriber.load.side_effect = OSError("offline")
        app._load_model()
        assert app.model_status == "error"
        assert app.status()[0] == "problem"

        # The next dictation retries the load (inside transcribe) and succeeds.
        app.transcriber.transcribe.return_value = "hello"
        app._process_recording(np.zeros(16000, dtype=np.float32))
        assert app.model_status == "ready"
        assert app.problem is None

    def test_successful_load(self, app):
        app.model_status = "loading"
        app._load_model()
        assert app.model_status == "ready"


class TestOrderedProcessing:
    def test_recordings_are_typed_in_recording_order(self, app):
        typed = []
        delays = {1: 0.15, 2: 0.0, 3: 0.05}  # first one is the slowest

        def process(audio, _type_result):
            time.sleep(delays[audio])
            typed.append(audio)

        with patch.object(app, "_process_recording", side_effect=process):
            for n in (1, 2, 3):
                app._spawn_processing(n)
            assert app.pending == 3
            app.wait_for_processing(timeout=5)

        assert typed == [1, 2, 3]
        assert app.pending == 0

    def test_a_crash_does_not_stop_later_recordings(self, app):
        done = []

        def process(audio, _type_result):
            if audio == 1:
                raise RuntimeError("boom")
            done.append(audio)

        with patch.object(app, "_process_recording", side_effect=process):
            app._spawn_processing(1)
            app._spawn_processing(2)
            app.wait_for_processing(timeout=5)
        assert done == [2]


class TestNotices:
    def test_no_speech_shows_a_hint(self, app):
        app.transcriber.transcribe.return_value = ""
        app._process_recording(np.zeros(16000, dtype=np.float32))
        assert app.status()[1].startswith("No speech detected")

    def test_focus_change_tells_how_to_retype(self, app):
        app.transcriber.transcribe.return_value = "hello"
        app.typer.type_text.return_value = False
        app._process_recording(np.zeros(16000, dtype=np.float32))
        assert "⌃⌥V" in app.status()[1]

    def test_transcript_text_is_not_logged_by_default(self, app, capsys):
        app.transcriber.transcribe.return_value = "my secret plans"
        app._process_recording(np.zeros(16000, dtype=np.float32))
        out = capsys.readouterr().out
        assert "secret" not in out
        assert "15 characters" in out


class TestPermissionWatch:
    def test_listener_restarts_when_input_monitoring_is_granted(self, app):
        app.listener = MagicMock()
        app.permissions = {"microphone": True, "input_monitoring": False, "accessibility": True}
        app._check_permissions(force=True)  # conftest: everything granted now
        app.listener.stop.assert_called_once()

    def test_listener_restarts_when_accessibility_is_granted(self, app):
        app.listener = MagicMock()
        app.permissions = {"microphone": True, "input_monitoring": True, "accessibility": False}
        app._check_permissions(force=True)
        app.listener.stop.assert_called_once()

    def test_listener_left_alone_when_nothing_changes(self, app):
        app.listener = MagicMock()
        app.permissions = {"microphone": True, "input_monitoring": True, "accessibility": True}
        app._check_permissions(force=True)
        app.listener.stop.assert_not_called()

    def test_checks_are_throttled(self, app):
        app._check_permissions(force=True)
        with patch("whisper_dictation.permissions.check_all") as check:
            app._check_permissions()
            check.assert_not_called()


class TestNothingToType:
    def test_filler_only_recording_types_nothing(self, app):
        from whisper_dictation.text_processors import FillerRemover

        app.processors = [FillerRemover()]
        app.transcriber.transcribe.return_value = "Umm."
        app._process_recording(np.zeros(16000, dtype=np.float32))
        app.typer.type_text.assert_not_called()
        assert not app.history
        assert "nothing was typed" in app.status()[1]
