"""Tests for cli.py: command-line options layered on top of saved settings."""

from pathlib import Path

import sys
sys.path.insert(0, str(Path(__file__).parent.parent))

import argparse

import pytest


def _parser():
    parser = argparse.ArgumentParser()
    parser.add_argument("--model", "-m", default="base")
    parser.add_argument("--language", "-l", default="en")
    parser.add_argument("--translate", "-t", action="store_true")
    parser.add_argument("--keep-fillers", action="store_true")
    parser.add_argument("--hotkey", default="alt+d")
    parser.add_argument("--no-gui", action="store_true")
    return parser


class TestExplicitArgs:
    def test_only_typed_options_are_returned(self):
        from whisper_dictation.cli import explicit_args

        assert explicit_args(_parser(), []) == {}
        assert explicit_args(_parser(), ["-m", "small", "--translate"]) == {
            "model": "small",
            "translate": True,
        }

    def test_no_gui_is_reported_but_ignored_by_overrides(self, tmp_path):
        from whisper_dictation.cli import apply_cli_overrides, explicit_args
        from whisper_dictation.config import DictationConfig

        saved = DictationConfig(model_size="small", dictionary_path=str(tmp_path / "d.txt"))
        merged = apply_cli_overrides(saved, explicit_args(_parser(), ["--no-gui"]))
        assert merged == saved


class TestApplyCliOverrides:
    def _saved(self, tmp_path, **kw):
        from whisper_dictation.config import DictationConfig

        return DictationConfig(dictionary_path=str(tmp_path / "d.txt"), **kw)

    def test_keeps_saved_settings_that_were_not_overridden(self, tmp_path):
        from whisper_dictation.cli import apply_cli_overrides

        saved = self._saved(tmp_path, model_size="small", recording_mode="toggle",
                            hotwords=["GitHub"])
        merged = apply_cli_overrides(saved, {"model": "tiny"})

        assert merged.model_size == "tiny"
        assert merged.recording_mode == "toggle"
        assert merged.hotwords == ["GitHub"]

    def test_flags_map_onto_config_fields(self, tmp_path):
        from whisper_dictation.cli import apply_cli_overrides

        merged = apply_cli_overrides(self._saved(tmp_path), {
            "keep_fillers": True,
            "no_audio_feedback": True,
            "multilingual": True,
            "hotkey": "ctrl+shift",
            "replay_hotkey": "cmd+alt+r",
            "hotwords": "OpenAI, Whisper",
        })

        assert merged.remove_fillers is False
        assert merged.audio_feedback is False
        assert merged.multilingual is True and merged.language is None
        assert merged.hotkey == {"ctrl", "shift"} and merged.hotkey_key is None
        assert merged.replay_hotkey == (frozenset({"cmd", "alt"}), "r")
        assert merged.hotwords == ["OpenAI", "Whisper"]

    def test_invalid_hotkey_raises(self, tmp_path):
        from whisper_dictation.cli import apply_cli_overrides

        with pytest.raises(ValueError):
            apply_cli_overrides(self._saved(tmp_path), {"hotkey": "hyper+d"})

    def test_snippets_file_adds_to_saved_snippets(self, tmp_path):
        from whisper_dictation.cli import apply_cli_overrides

        f = tmp_path / "s.txt"
        f.write_text("addr=1 Main St\n")
        merged = apply_cli_overrides(
            self._saved(tmp_path, snippets={"sig": "Best"}), {"snippets_file": str(f)}
        )
        assert merged.all_snippets == {"sig": "Best", "addr": "1 Main St"}
        assert merged.to_json_dict()["snippets"] == {"sig": "Best"}  # not persisted


class TestSingleInstance:
    def test_ignores_stale_pid_file(self, tmp_path, monkeypatch):
        from whisper_dictation import cli

        pid_file = tmp_path / "wisperank.pid"
        pid_file.write_text("999999")  # no such process
        monkeypatch.setattr(cli, "PID_FILE", pid_file)
        assert cli._running_pid() is None

    def test_ignores_own_pid_and_garbage(self, tmp_path, monkeypatch):
        import os

        from whisper_dictation import cli

        pid_file = tmp_path / "wisperank.pid"
        monkeypatch.setattr(cli, "PID_FILE", pid_file)
        pid_file.write_text(str(os.getpid()))
        assert cli._running_pid() is None
        pid_file.write_text("not a pid")
        assert cli._running_pid() is None

    def test_recognises_app_and_ignores_unrelated_process(self, tmp_path, monkeypatch):
        import subprocess

        from whisper_dictation import cli

        pid_file = tmp_path / "wisperank.pid"
        pid_file.write_text("4242")
        monkeypatch.setattr(cli, "PID_FILE", pid_file)
        monkeypatch.setattr(cli.os, "kill", lambda pid, sig: None)  # "alive"

        def fake_ps(command):
            return lambda *a, **k: subprocess.CompletedProcess(a, 0, stdout=command)

        monkeypatch.setattr(
            cli.subprocess, "run", fake_ps("/Applications/WisperAnk.app/Contents/MacOS/WisperAnk\n")
        )
        assert cli._running_pid() == 4242
        monkeypatch.setattr(cli.subprocess, "run", fake_ps("/usr/bin/vim notes.txt\n"))
        assert cli._running_pid() is None
