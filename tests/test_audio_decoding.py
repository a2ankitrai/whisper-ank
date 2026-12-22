"""faster-whisper must be able to decode the WAV files the recorder writes.

The other tests mock WhisperModel, so they never reach the real decoder
(PyAV). A PyAV release that breaks faster-whisper's decode_audio, such as
PyAV 19 dropping av.open(metadata_errors=...), would otherwise pass every
test while every real transcription fails.
"""

import numpy as np
from faster_whisper.audio import decode_audio

from whisper_dictation.audio_recorder import AudioRecorder


def test_recorded_wav_decodes(tmp_path):
    recorder = AudioRecorder.__new__(AudioRecorder)  # no microphone needed
    recorder.sample_rate = 16000
    audio = (0.5 * np.sin(2 * np.pi * 440 * np.arange(16000) / 16000)).astype(np.float32)
    path = tmp_path / "clip.wav"
    recorder.save_wav(audio, path)

    decoded = decode_audio(str(path), sampling_rate=16000)

    assert len(decoded) == len(audio)
    assert np.allclose(decoded, audio, atol=1e-3)
