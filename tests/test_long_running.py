"""Regressions for problems that only show up after the app has run for a while."""

import os
import subprocess
import sys
import time
from unittest.mock import MagicMock, patch

import numpy as np
import pytest

from whisper_dictation.audio_recorder import AudioRecorder
from whisper_dictation.config import DictationConfig
from whisper_dictation.dictation_app import DictationApp


def make_app(**config):
    with patch("whisper_dictation.dictation_app.AudioFeedback"), \
         patch("whisper_dictation.dictation_app.TextTyper"), \
         patch("whisper_dictation.dictation_app.Transcriber"), \
         patch("whisper_dictation.dictation_app.AudioRecorder"):
        return DictationApp(config=DictationConfig(**config))


class TestForgottenRecording:
    """A toggle recording left on used to grow for an hour, then block the queue."""

    def _recording_app(self, mode, age):
        app = make_app(recording_mode=mode)
        with app.lock:
            app._start_recording()
        app.commands.get_nowait()
        app.recording_started_at = time.monotonic() - age
        return app

    def test_toggle_recording_stops_at_the_limit(self):
        app = self._recording_app("toggle", DictationApp.MAX_TOGGLE_SECONDS + 1)
        app._check_recording_length()
        assert app.is_recording is False
        assert app.commands.get_nowait() == "stop_forgotten"

    def test_shorter_recording_continues(self):
        app = self._recording_app("toggle", DictationApp.MAX_TOGGLE_SECONDS - 30)
        app._check_recording_length()
        assert app.is_recording is True

    def test_held_push_to_talk_is_not_cut_off(self):
        app = self._recording_app("push_to_talk", DictationApp.MAX_TOGGLE_SECONDS + 1)
        app._check_recording_length()
        assert app.is_recording is True

    def test_text_is_kept_for_replay_but_not_typed(self):
        """The user has moved on: don't type minutes of speech into any window."""
        app = make_app()
        app.processors = []
        app.transcriber.transcribe.return_value = "hello"
        app.recorder.stop.return_value = np.zeros(16000, dtype=np.float32)
        app.commands.put("stop_forgotten")
        import threading

        worker = threading.Thread(target=app._worker_loop, daemon=True)
        worker.start()
        app.commands.join()
        app.wait_for_processing()
        app.running = False
        worker.join(2)

        app.typer.type_text.assert_not_called()
        assert list(app.history) == ["hello"]
        assert "to type it" in app.notice[0]


class TestMicrophoneRecovery:
    """PortAudio caches its device list; a stale one failed until a restart."""

    @patch("whisper_dictation.audio_recorder.sd")
    def test_refreshes_devices_and_retries(self, sd):
        good = MagicMock()
        sd.InputStream.side_effect = [RuntimeError("!obj"), good]
        recorder = AudioRecorder()
        recorder.start()
        assert recorder.stream is good
        assert recorder.recording is True
        sd._terminate.assert_called_once()
        sd._initialize.assert_called_once()

    @patch("whisper_dictation.audio_recorder.sd")
    def test_reports_the_error_if_the_retry_fails_too(self, sd):
        sd.InputStream.side_effect = RuntimeError("no microphone")
        recorder = AudioRecorder()
        with pytest.raises(RuntimeError, match="no microphone"):
            recorder.start()
        assert recorder.recording is False

    @patch("whisper_dictation.audio_recorder.sd")
    def test_does_not_reset_under_a_stream_that_is_still_closing(self, sd):
        import threading

        block = threading.Event()
        stuck = MagicMock()
        stuck.abort.side_effect = lambda: block.wait(10)
        recorder = AudioRecorder()
        try:
            recorder._close_stream(stuck, timeout=0.05)
            assert recorder._reset_portaudio() is False
            sd._terminate.assert_not_called()
        finally:
            block.set()


class TestSettingsSaveKeepsLoadedModels:
    """Editing the dictionary must not load a second copy of the same models."""

    def test_same_model_is_reused(self):
        with patch("whisper_dictation.transcriber.WhisperModel") as model_cls:
            app = make_app()
            from whisper_dictation.transcriber import Transcriber

            app.transcriber = Transcriber("base")
            loaded = app.transcriber.model
            app.apply_config(DictationConfig(dictionary={"foo": "Bar"}))
            assert model_cls.call_count == 1
            assert app.transcriber.model is loaded
            assert app.transcriber.hotwords == ["Bar"]

    def test_same_grammar_checker_is_reused(self):
        app = make_app(grammar_engine="gramformer")
        corrector = app.grammar_corrector
        corrector._model = "unavailable"
        with patch("whisper_dictation.dictation_app.Transcriber"):
            app.apply_config(
                DictationConfig(grammar_engine="gramformer", dictionary={"foo": "Bar"})
            )
        assert app.grammar_corrector is corrector
        assert corrector in app.processors


def test_recordings_left_by_a_killed_run_are_removed(tmp_path, monkeypatch):
    monkeypatch.setattr("tempfile.tempdir", str(tmp_path))
    ours = tmp_path / "wisperank-abc.wav"
    other = tmp_path / "tmpabc.wav"
    ours.touch()
    other.touch()
    make_app()._remove_stale_recordings()
    assert not ours.exists()
    assert other.exists()


class TestRestart:
    def test_new_app_does_not_inherit_the_launcher_marker(self, monkeypatch):
        """With it set, the launcher acts as a bare Python helper and exits."""
        from whisper_dictation import menu_bar_app

        monkeypatch.setenv("WISPERANK_STARTED", "1")
        with patch.object(menu_bar_app, "bundle_path", return_value="/X/WisperAnk.app"), \
             patch.object(menu_bar_app.subprocess, "Popen") as popen:
            menu_bar_app.MenuBarApp._restart(MagicMock(), None)
        assert "WISPERANK_STARTED" not in popen.call_args.kwargs["env"]
        assert popen.call_args.args[0][-2:] == ["/usr/bin/open", "/X/WisperAnk.app"]

    def test_waits_for_the_old_process_to_exit(self, tmp_path):
        from whisper_dictation.menu_bar_app import relaunch_command

        out = tmp_path / "out"
        old = subprocess.Popen(["sleep", "1"])
        new = subprocess.Popen(relaunch_command(old.pid, ["/usr/bin/touch", str(out)]))
        time.sleep(0.4)
        assert not out.exists()
        old.wait()
        assert new.wait(timeout=5) == 0
        assert out.exists()
