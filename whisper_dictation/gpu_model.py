"""Whisper on the Mac's GPU (whisper.cpp with Metal), for Apple Silicon.

About five times faster than faster-whisper, which only has a CPU backend on
macOS, and it stays fast while other apps keep the CPU busy.
"""

from __future__ import annotations

import importlib.util
import os
import platform
from pathlib import Path
from types import SimpleNamespace

REPO = "ggerganov/whisper.cpp"

#: Model size -> file in REPO. The largest ones are compressed (q5), which
#: saves gigabytes of memory.
MODEL_FILES = {
    "tiny": "ggml-tiny.bin",
    "base": "ggml-base.bin",
    "small": "ggml-small.bin",
    "medium": "ggml-medium-q5_0.bin",
    "large-v3-turbo": "ggml-large-v3-turbo-q5_0.bin",
    "large-v3": "ggml-large-v3-q5_0.bin",
}


def gpu_available() -> bool:
    """True on Apple Silicon with whisper.cpp installed (WISPERANK_CPU=1 opts out)."""
    return (
        platform.machine() == "arm64"
        and os.environ.get("WISPERANK_CPU") != "1"
        and importlib.util.find_spec("pywhispercpp") is not None
    )


def _model_file(model_size: str) -> str:
    """Local path of the model, downloading it the first time."""
    from huggingface_hub import hf_hub_download
    from huggingface_hub.errors import LocalEntryNotFoundError

    name = MODEL_FILES[model_size]
    try:
        return hf_hub_download(REPO, name, local_files_only=True)
    except LocalEntryNotFoundError:
        return hf_hub_download(REPO, name)


class GpuWhisperModel:
    """Stands in for faster_whisper.WhisperModel, for the options we use."""

    def __init__(self, model_size: str):
        import numpy as np
        from pywhispercpp.model import Model

        self._model = Model(
            _model_file(model_size),
            redirect_whispercpp_logs_to=None,
            print_progress=False,
            print_realtime=False,
        )
        # The first run compiles the GPU code, which can take many seconds.
        self._model.transcribe(np.zeros(16000, dtype=np.float32), language="en")

    def transcribe(
        self,
        audio_path: str,
        language: str | None = None,
        task: str = "transcribe",
        vad_parameters: dict | None = None,
        hotwords: list[str] | None = None,
        **_ignored,
    ):
        """Return (segments, None), like faster-whisper."""
        import numpy as np
        from faster_whisper.audio import decode_audio
        from faster_whisper.vad import collect_chunks, get_speech_timestamps

        audio = decode_audio(str(Path(audio_path)), sampling_rate=16000)
        # Whisper makes up text for silence, so only give it the speech.
        speech = get_speech_timestamps(audio, **(vad_parameters or {}))
        if not speech:
            return [], None
        audio = np.concatenate(collect_chunks(audio, speech)[0])
        # whisper.cpp ignores clips under a second.
        if len(audio) < 17600:
            audio = np.pad(audio, (0, 17600 - len(audio)))

        # Whisper copies the style of its prompt: a bare word list makes it
        # leave out all punctuation and capitals, so write a sentence.
        prompt = f"Hello. This is about {', '.join(hotwords)}." if hotwords else ""

        # These stay set between calls, so always pass every one of them.
        segments = self._model.transcribe(
            np.ascontiguousarray(audio, dtype=np.float32),
            language=language or "auto",
            translate=task == "translate",
            initial_prompt=prompt,
            carry_initial_prompt=bool(prompt),
            suppress_nst=True,  # no "[silence]" or "(music)"
        )
        return [SimpleNamespace(text=s.text) for s in segments], None
