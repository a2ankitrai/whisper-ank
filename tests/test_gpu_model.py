"""Tests for running Whisper on the GPU, and falling back to the CPU."""

import sys
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import numpy as np
import pytest

from whisper_dictation import gpu_model
from whisper_dictation.audio_recorder import AudioRecorder
from whisper_dictation.transcriber import Transcriber


class TestChoosingTheEngine:
    @pytest.fixture(autouse=True)
    def engines(self):
        with patch.object(gpu_model, "gpu_available", return_value=True), \
             patch.object(gpu_model, "GpuWhisperModel") as self.gpu, \
             patch("whisper_dictation.transcriber.WhisperModel") as self.cpu:
            yield

    def test_uses_the_gpu_when_available(self):
        assert Transcriber("small").model is self.gpu.return_value
        self.cpu.assert_not_called()

    def test_falls_back_to_the_cpu(self):
        self.gpu.side_effect = RuntimeError("no Metal device")
        assert Transcriber("small").model is self.cpu.return_value

    def test_gpu_gets_the_hints_as_a_list(self, tmp_path):
        self.gpu.return_value.transcribe.return_value = ([], None)
        Transcriber("small", hotwords=["Zeplin", "go live"]).transcribe(tmp_path / "a.wav")
        hints = self.gpu.return_value.transcribe.call_args.kwargs["hotwords"]
        assert hints == ["Zeplin", "go live"]

    def test_mixed_language_speech_stays_on_the_cpu(self):
        assert Transcriber("small", multilingual=True).model is self.cpu.return_value
        self.gpu.assert_not_called()


class TestGpuWhisperModel:
    @pytest.fixture
    def engine(self):
        native = MagicMock()
        native.Model.return_value.transcribe.return_value = [SimpleNamespace(text=" Hello")]
        modules = {"pywhispercpp": MagicMock(), "pywhispercpp.model": native}
        with patch.dict(sys.modules, modules), \
             patch.object(gpu_model, "_model_file", return_value="m.bin"):
            engine = gpu_model.GpuWhisperModel("small")
            engine._model.transcribe.reset_mock()
            yield engine

    @pytest.fixture
    def clip(self, tmp_path):
        AudioRecorder().save_wav(np.zeros(8000, dtype=np.float32), tmp_path / "a.wav")
        return tmp_path / "a.wav"

    def test_silence_is_not_transcribed(self, engine, clip):
        segments, _ = engine.transcribe(clip)
        assert segments == []
        engine._model.transcribe.assert_not_called()

    def test_passes_options_and_pads_short_clips(self, engine, clip):
        speech = [{"start": 0, "end": 8000}]
        with patch("faster_whisper.vad.get_speech_timestamps", return_value=speech):
            segments, _ = engine.transcribe(clip, task="translate", hotwords=["Zeplin", "go live"])
        assert segments[0].text == " Hello"
        call = engine._model.transcribe.call_args
        assert len(call.args[0]) > 16000
        assert call.kwargs["language"] == "auto"
        assert call.kwargs["translate"] is True
        # Whisper copies the style of its prompt: a bare word list makes it
        # leave out all punctuation and capitals.
        assert call.kwargs["initial_prompt"] == "Hello. This is about Zeplin, go live."

    def test_every_selectable_model_has_a_gpu_file(self):
        from whisper_dictation.settings_window import MODEL_SIZE_CHOICES

        assert set(MODEL_SIZE_CHOICES) == set(gpu_model.MODEL_FILES)


def test_quitting_skips_native_cleanup():
    """whisper.cpp aborts during a normal exit, which shows a crash report."""
    from whisper_dictation import cli

    with patch.object(cli, "release_pid_file") as release, patch.object(cli.os, "_exit") as exit_:
        cli.finish_quit()
    release.assert_called_once()
    exit_.assert_called_once_with(0)
