"""Command-line entry point for the dictation application."""

from __future__ import annotations

import argparse
import dataclasses
import os
import subprocess
import sys
from pathlib import Path

from .config import DictationConfig
from .config_store import ConfigStore


PID_FILE = Path.home() / ".whisper_dictation" / "wisperank.pid"


def explicit_args(parser: argparse.ArgumentParser, argv: list[str]) -> dict:
    """Only the options the user actually typed (no defaults)."""
    probe = argparse.ArgumentParser(add_help=False, argument_default=argparse.SUPPRESS)
    for action in parser._actions:
        if action.option_strings and action.dest != "help":
            kwargs = {"dest": action.dest}
            if action.nargs == 0:
                kwargs["action"] = "store_const"
                kwargs["const"] = action.const
            probe.add_argument(*action.option_strings, **kwargs)
    return vars(probe.parse_known_args(argv)[0])


def apply_cli_overrides(config: DictationConfig, explicit: dict) -> DictationConfig:
    """Layer typed command-line options on top of a (saved) config.

    Raises ValueError for an invalid hotkey spec.
    """
    changes: dict = {}
    simple = {
        "model": "model_size",
        "grammar": "grammar_engine",
        "translate": "translate_to_english",
        "target_language": "target_language",
        "recording_mode": "recording_mode",
    }
    for arg, field in simple.items():
        if arg in explicit:
            changes[field] = explicit[arg]
    if "language" in explicit:
        changes["language"] = explicit["language"]
    if explicit.get("multilingual"):
        changes["multilingual"] = True
        changes["language"] = None
    if explicit.get("keep_fillers"):
        changes["remove_fillers"] = False
    if explicit.get("no_audio_feedback"):
        changes["audio_feedback"] = False
    if "hotwords" in explicit:
        changes["hotwords"] = [h.strip() for h in explicit["hotwords"].split(",") if h.strip()]
    if "hotkey" in explicit:
        changes["hotkey"], changes["hotkey_key"] = DictationConfig._parse_record_hotkey(
            explicit["hotkey"]
        )
    if "replay_hotkey" in explicit:
        changes["replay_hotkey"] = DictationConfig._parse_replay_hotkey(explicit["replay_hotkey"])
    if "dictionary_file" in explicit:
        changes["dictionary_path"] = explicit["dictionary_file"]

    config = dataclasses.replace(config, **changes)
    config.reload_user_files()
    if "snippets_file" in explicit:
        # Kept out of `snippets` so this run's file never lands in config.json.
        config.file_snippets = {
            **config.file_snippets,
            **DictationConfig._load_snippets(explicit["snippets_file"]),
        }
    return config


def _running_pid() -> int | None:
    """PID of another live WisperAnk instance, if any."""
    try:
        pid = int(PID_FILE.read_text().strip())
    except (OSError, ValueError):
        return None
    if pid == os.getpid():
        return None
    try:
        os.kill(pid, 0)
    except OSError:
        return None
    command = subprocess.run(
        ["ps", "-p", str(pid), "-o", "command="], capture_output=True, text=True
    ).stdout
    return pid if any(s in command for s in ("dictation.py", "whisper_dictation", "MacOS/WisperAnk")) else None


def release_pid_file() -> None:
    """Remove our PID file (only if it is still ours)."""
    try:
        if PID_FILE.read_text().strip() == str(os.getpid()):
            PID_FILE.unlink()
    except OSError:
        pass


def finish_quit() -> None:
    """Last step when the menu bar app quits: clean up and exit at once.

    A normal exit runs the C libraries' own cleanup, where whisper.cpp
    crashes (its GPU model is still loaded) and PortAudio can hang.
    """
    release_pid_file()
    sys.stdout.flush()
    sys.stderr.flush()
    os._exit(0)


def _print_permission_help() -> None:
    """Headless mode has no setup window: report (and prompt for) what's missing."""
    from . import permissions

    missing = permissions.missing(permissions.check_all())
    if not missing:
        return
    print("⚠️  Missing macOS permissions for this terminal app:")
    for p in missing:
        print(f"   • {p.title}: needed {p.why}")
        permissions.request(p.key)
    print("   Allow them in System Settings → Privacy & Security, then restart.\n")


def main():
    parser = argparse.ArgumentParser(
        description="Local speech-to-text dictation with grammar correction and translation",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python dictation.py                          # Basic dictation
  python dictation.py --grammar gramformer     # With AI grammar correction
  python dictation.py --multilingual           # Code-mixing (EN+Hindi+Dutch)
  python dictation.py --translate              # Any language → English
  python dictation.py --target-language nl     # English → Dutch translation
  python dictation.py --hotwords "OpenAI,Whisper,GitHub"
  python dictation.py --hotkey ctrl+shift      # Custom hotkey
  python dictation.py --recording-mode toggle  # Press once to start/stop
  python dictation.py --no-gui                # Headless, no menu bar app

Options apply on top of your saved Settings, for this run only.
        """
    )

    # Model settings
    parser.add_argument(
        "--model", "-m",
        default="base",
        choices=["tiny", "base", "small", "medium", "large-v3-turbo", "large-v3"],
        help="Whisper model size (default: base)",
    )
    parser.add_argument(
        "--language", "-l",
        default="en",
        help="Language code (default: en). Use with caution when --multilingual is set.",
    )

    # Grammar correction
    parser.add_argument(
        "--grammar", "-g",
        choices=["languagetool", "gramformer"],
        default=None,
        help="Grammar correction engine (default: none)",
    )

    # Translation
    parser.add_argument(
        "--translate", "-t",
        action="store_true",
        help="Translate speech to English (Whisper's built-in translation)",
    )
    parser.add_argument(
        "--target-language", "-T",
        default=None,
        help="Translate English output to this language using Argos (e.g., 'nl' for Dutch)",
    )

    # Multilingual
    parser.add_argument(
        "--multilingual", "-M",
        action="store_true",
        help="Enable multilingual mode for code-mixing (e.g., English+Hindi+Dutch)",
    )

    # Text processing
    parser.add_argument(
        "--keep-fillers",
        action="store_true",
        help="Keep filler words (um, uh, like, etc.) in output",
    )
    parser.add_argument(
        "--hotwords", "-H",
        default=None,
        help="Comma-separated list of hotwords (proper nouns, jargon) for better recognition",
    )

    # Snippets
    parser.add_argument(
        "--dictionary-file",
        default=None,
        help=(
            "Dictionary file (heard=correct per line, e.g. kraxam=Kragzam). "
            "Default: ~/.whisper_dictation/dictionary.txt"
        ),
    )
    parser.add_argument(
        "--snippets-file",
        default=None,
        help="Path to snippets file (format: trigger=text per line)",
    )

    # Audio feedback
    parser.add_argument(
        "--no-audio-feedback",
        action="store_true",
        help="Disable audio feedback beeps",
    )

    # Hotkey
    parser.add_argument(
        "--hotkey",
        default="alt+d",
        help=(
            "Hotkey combination (default: alt+d). Modifiers only "
            "(e.g. ctrl+shift) or modifiers plus a letter/digit (e.g. alt+d)"
        ),
    )
    parser.add_argument(
        "--recording-mode",
        choices=["push_to_talk", "toggle"],
        default="push_to_talk",
        help=(
            "push_to_talk (default): hold the hotkey to record, release to "
            "stop. toggle: press the hotkey once to start, press it again "
            "to stop."
        ),
    )
    parser.add_argument(
        "--replay-hotkey",
        default="ctrl+alt+v",
        help=(
            "Hotkey that retypes the most recent transcription "
            "(default: ctrl+alt+v)"
        ),
    )
    parser.add_argument(
        "--no-gui",
        action="store_true",
        help=(
            "Run headless (console only), skipping the menu bar app."
        ),
    )

    args = parser.parse_args()

    other = _running_pid()
    if other:
        print(f"⚠️  WisperAnk is already running (PID {other}). Quit it first "
              "(menu bar 🎙️ → Quit, or ./stop_dictation.sh).")
        sys.exit(1)

    # Claim the PID file before the slow imports below, so launchers can
    # tell quickly that we started.
    PID_FILE.parent.mkdir(parents=True, exist_ok=True)
    PID_FILE.write_text(str(os.getpid()))

    overrides = {
        k: v for k, v in explicit_args(parser, sys.argv[1:]).items() if k != "no_gui"
    }
    try:
        config = ConfigStore().load()
        if config is None:
            config = DictationConfig.from_args(args)
        else:
            config = apply_cli_overrides(config, overrides)
    except ValueError as e:
        release_pid_file()
        parser.error(str(e))

    if args.no_gui:
        _print_permission_help()

    exit_code = 0
    try:
        from .dictation_app import DictationApp

        app = DictationApp(config=config)
        # Options typed for this run must not end up in the saved settings
        # when the user later changes something in the menu or Settings.
        app.persist_config = not overrides
        if args.no_gui:
            # Without a Cocoa run loop the frontmost-app lookup never
            # updates, so the focus guard can't work there.
            app.typer.focus_guard = False
            app.run()
        else:
            from .menu_bar_app import MenuBarApp

            # Quitting the menu bar app ends the process inside Cocoa, so
            # the cleanup below never runs in GUI mode.
            MenuBarApp(app, on_quit=finish_quit).run()
    except KeyboardInterrupt:
        print("\n👋 Goodbye!")
    except Exception as e:
        print(f"❌ Fatal error: {e}", file=sys.stderr)
        exit_code = 1

    release_pid_file()

    # PortAudio's atexit handler can block forever while terminating a stream,
    # which would leave a zombie process holding the hotkey. Everything of ours
    # is already cleaned up at this point, so exit hard.
    sys.stdout.flush()
    sys.stderr.flush()
    os._exit(exit_code)


if __name__ == "__main__":
    main()
