"""Menu bar app: hosts the main thread's run loop and quick-access controls."""

from __future__ import annotations

import dataclasses
import os
import subprocess
import sys

import rumps

from . import login_item, permissions
from .dictation_app import DictationApp

POLL_INTERVAL = 0.5
HELP_URL = "https://github.com/a2ankitrai/wisper-ank#troubleshooting"

STATUS_ICONS = {
    "permissions": "⚠️",
    "secure_input": "⚠️",
    "problem": "⚠️",
    "recording": "🔴",
    "transcribing": "💬",
    "loading": "⏳",
    "notice": "🎙️",
    "ready": "🎙️",
}


def format_status_title(kind: str) -> str:
    """Menu bar icon for a DictationApp.status() kind."""
    return STATUS_ICONS.get(kind, "🎙️")


def format_permissions_item(missing_count: int) -> str:
    if missing_count:
        return "⚠️ Finish setup: allow permissions…"
    return "Permissions…"


def bundle_path() -> str | None:
    """Path of WisperAnk.app when running as the app, else None."""
    if not permissions.running_as_app():
        return None
    from Foundation import NSBundle

    return NSBundle.mainBundle().bundlePath()


def relaunch_command(pid: int, command: list[str]) -> list[str]:
    """Shell command that runs `command` once process `pid` has exited.

    Opening the app while the old instance is still quitting would only
    bring that one to the front. If it hasn't quit after 10s, it is killed.
    """
    script = (
        "i=0; "
        'while kill -0 "$0" 2>/dev/null; do '
        '[ $i -ge 50 ] && { kill -9 "$0"; break; }; '
        "sleep 0.2; i=$((i+1)); done; "
        'sleep 0.5; exec "$@"'
    )
    return ["/bin/sh", "-c", script, str(pid), *command]


class MenuBarApp(rumps.App):
    """macOS menu bar presence for a running DictationApp."""

    def __init__(self, dictation_app: DictationApp, on_quit=None):
        super().__init__(format_status_title("loading"), quit_button=None)
        self.dictation_app = dictation_app
        if on_quit is not None:
            rumps.events.before_quit.register(on_quit)
        self._settings_window = None
        self._permissions_window = None
        self._onboarding_shown = False

        self.status_item = rumps.MenuItem("Starting…")
        self.permissions_item = rumps.MenuItem(
            format_permissions_item(0), callback=self._open_permissions
        )
        self.recording_mode_item = rumps.MenuItem(
            "Recording Mode", callback=self._toggle_recording_mode
        )
        self.audio_feedback_item = rumps.MenuItem(
            "Audio Feedback", callback=self._toggle_audio_feedback
        )
        self.audio_feedback_item.state = dictation_app.config.audio_feedback
        self.login_item = rumps.MenuItem("Start at Login", callback=self._toggle_login)
        self.login_item.state = login_item.is_enabled()
        self._sync_recording_mode_label()

        self.menu = [
            self.status_item,
            self.permissions_item,
            None,
            self.recording_mode_item,
            self.audio_feedback_item,
            self.login_item,
            rumps.MenuItem("Settings…", callback=self._open_settings),
            None,
            rumps.MenuItem("Open Log", callback=self._open_log),
            rumps.MenuItem("Help", callback=self._open_help),
            rumps.MenuItem("Restart WisperAnk", callback=self._restart),
            rumps.MenuItem("Quit WisperAnk", callback=self._quit),
        ]

    def run(self, **kwargs):
        """Start DictationApp's background threads, then take the main thread."""
        self.dictation_app.start_background()
        from .app_identity import apply_app_identity, install_dock_handlers

        apply_app_identity()
        install_dock_handlers(lambda: self._open_settings(None), lambda: self._quit(None))
        from Foundation import NSUserDefaults
        d = NSUserDefaults.standardUserDefaults()
        d.setInteger_forKey_(1, 'NSStatusItem VisibleCC Item-0')
        d.setDouble_forKey_(300, 'NSStatusItem Preferred Position Item-0')
        rumps.Timer(self._poll, POLL_INTERVAL).start()
        super().run(**kwargs)

    def _sync_recording_mode_label(self) -> None:
        mode = self.dictation_app.config.recording_mode
        label = "Push-to-talk" if mode == "push_to_talk" else "Toggle"
        self.recording_mode_item.title = f"Recording Mode: {label} (click to switch)"

    def _poll(self, _timer):
        app = self.dictation_app
        app.poll_health()
        kind, message = app.status()
        self.title = format_status_title(kind)
        self.status_item.title = message
        missing = app.missing_permissions()
        self.permissions_item.title = format_permissions_item(len(missing))

        # First launch on a new Mac: guide the user instead of failing quietly.
        if missing and not self._onboarding_shown:
            self._onboarding_shown = True
            self._open_permissions(None)
        if self._permissions_window is not None and self._permissions_window.is_visible():
            self._permissions_window.refresh(app.permissions)

        # Self-heal the menu's own display: config can also change via the
        # Settings window's Save button (a separate code path from these
        # menu items' own toggle handlers), which would otherwise leave the
        # recording-mode label and audio-feedback checkmark stale.
        self._sync_recording_mode_label()
        self.audio_feedback_item.state = app.config.audio_feedback
        if not app.running:
            rumps.quit_application()

    def _toggle_recording_mode(self, _sender):
        current = self.dictation_app.config
        new_mode = "toggle" if current.recording_mode == "push_to_talk" else "push_to_talk"
        new_config = dataclasses.replace(current, recording_mode=new_mode)
        self.dictation_app.apply_config(new_config)
        self._save(new_config)
        self._sync_recording_mode_label()

    def _toggle_audio_feedback(self, sender):
        current = self.dictation_app.config
        new_config = dataclasses.replace(current, audio_feedback=not current.audio_feedback)
        self.dictation_app.apply_config(new_config)
        self._save(new_config)
        sender.state = new_config.audio_feedback

    def _save(self, config) -> None:
        """Menu toggles persist like the Settings window does."""
        from .config_store import ConfigStore

        if not self.dictation_app.persist_config:
            return
        try:
            ConfigStore().save(config)
        except OSError as e:
            print(f"⚠️  Could not save settings: {e}", file=sys.stderr)

    def _toggle_login(self, sender):
        if login_item.is_enabled():
            login_item.disable()
        else:
            path = bundle_path()
            if path is None:
                rumps.alert(
                    "Start at Login",
                    "Open WisperAnk as an app (./start_dictation.sh or Launchpad) "
                    "to use this option.",
                )
                return
            login_item.enable(path)
        sender.state = login_item.is_enabled()

    def _open_settings(self, _sender):
        # Reuse the existing window controller rather than building a new
        # one on every click: a fresh SettingsWindow would overwrite our
        # only Python-side reference to the previous one while its NSWindow
        # (with a Save button targeting the now-unreferenced old controller)
        # is still on screen — a deallocated-target crash risk.
        if self._settings_window is not None:
            self._settings_window.show()
            return

        from .settings_window import open_settings_window

        # Keep a reference so ARC/PyObjC doesn't release the window early.
        self._settings_window = open_settings_window(self.dictation_app)

    def _open_permissions(self, _sender):
        if self._permissions_window is None:
            from .permissions_window import PermissionsWindow

            self._permissions_window = PermissionsWindow.alloc().initWithActions_(
                {"restart": lambda: self._restart(None), "reset": self._reset_permissions}
            )
        self._permissions_window.refresh(self.dictation_app.permissions)
        self._permissions_window.show()

    def _reset_permissions(self):
        permissions.reset_all()
        self._restart(None)

    def _open_log(self, _sender):
        log = os.path.abspath("dictation.log")
        if os.path.exists(log):
            subprocess.run(["open", "-a", "Console", log], check=False)
        else:
            rumps.alert("Open Log", "No log file: WisperAnk was started from a terminal, "
                        "so its messages are in that terminal window.")

    def _open_help(self, _sender):
        subprocess.run(["open", HELP_URL], check=False)

    def _restart(self, _sender):
        """Relaunch, e.g. so newly granted permissions take effect."""
        path = bundle_path()
        if path is not None:
            command = ["/usr/bin/open", path]
        else:
            command = [sys.executable, *sys.argv]
        # `open` passes our environment on to the new app. With this marker
        # set, the launcher (macos/launcher.c) would take the new app for a
        # Python helper process, which exits straight away.
        env = {k: v for k, v in os.environ.items() if k != "WISPERANK_STARTED"}
        subprocess.Popen(
            relaunch_command(os.getpid(), command), env=env, start_new_session=True
        )
        self._quit(None)

    def _quit(self, _sender):
        self.dictation_app.running = False
        rumps.quit_application()
