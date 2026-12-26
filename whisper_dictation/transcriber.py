"""Transcription with Whisper: on the GPU if possible, else with Faster-Whisper."""

from __future__ import annotations

import sys
import threading
from pathlib import Path

from faster_whisper import WhisperModel

from . import gpu_model


class Transcriber:
    """Transcribes audio using Faster-Whisper with support for translation and multilingual."""

    def __init__(
        self,
        model_size: str = "base",
        language: str | None = "en",
        translate: bool = False,
        multilingual: bool = False,
        hotwords: list[str] | None = None,
        load: bool = True,
    ):
        self.model_size = model_size
        self.model = None
        self.on_gpu = False
        self.language = language
        self.translate = translate
        self.multilingual = multilingual
        self.hotwords = hotwords or []
        self._load_lock = threading.Lock()
        if load:
            self.load()

    def load(self) -> None:
        """Load (downloading on first use) the Whisper model; idempotent.

        Raises on failure (e.g. no internet for a first download), leaving
        the transcriber unloaded so a later call can retry.
        """
        with self._load_lock:
            if self.model is not None:
                return
            # Switching language mid-recording needs faster-whisper;
            # whisper.cpp picks one language for the whole recording.
            if not self.multilingual and gpu_model.gpu_available():
                print(f"⏳ Loading Whisper model '{self.model_size}' on the GPU...")
                try:
                    self.model = gpu_model.GpuWhisperModel(self.model_size)
                    self.on_gpu = True
                    print("✅ Model loaded!")
                    return
                except Exception as e:
                    print(f"⚠️  Can't use the GPU, using the CPU instead: {e}", file=sys.stderr)
            print(f"⏳ Loading Faster-Whisper model '{self.model_size}'...")
            self.model = WhisperModel(self.model_size, device="cpu", compute_type="int8")
            print("✅ Model loaded!")

    @property
    def loaded(self) -> bool:
        return self.model is not None

    def transcribe(self, audio_path: Path) -> str:
        """Transcribe audio file to text."""
        self.load()
        # faster-whisper takes the hotwords as one string.
        hotwords = self.hotwords or None
        if hotwords and not self.on_gpu:
            hotwords = " ".join(hotwords)

        # Determine task
        task = "translate" if self.translate else "transcribe"

        # For multilingual mode, don't specify language (let Whisper detect)
        lang = None if self.multilingual else self.language

        segments, info = self.model.transcribe(
            str(audio_path),
            language=lang,
            task=task,
            vad_filter=True,
            vad_parameters=dict(min_silence_duration_ms=500),
            multilingual=self.multilingual,
            hotwords=hotwords,
        )

        text = " ".join(segment.text.strip() for segment in segments)
        return text.strip()
