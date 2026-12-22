"""Keyboard/modifier helpers and a pynput listener that can heal itself.

macOS silently disables an event tap whose callback is too slow
(`kCGEventTapDisabledByTimeout`) and pynput never re-enables it, so the
hotkey stops working until the app is restarted. `_resilient_listener_class`
keeps a handle on the tap so the app can detect that and switch it back on.
"""

from __future__ import annotations

import ctypes
import os
import re
import subprocess

# macOS-specific imports for keyboard simulation and event-tap health checks
from Quartz import (
    CGEventGetFlags,
    CGEventGetIntegerValueField,
    CGEventSourceFlagsState,
    CGEventTapEnable,
    CGEventTapIsEnabled,
    kCGEventKeyDown,
    kCGEventKeyUp,
    kCGKeyboardEventKeycode,
    kCGEventSourceStateCombinedSessionState,
    kCGEventFlagMaskAlternate,
    kCGEventFlagMaskCommand,
    kCGEventFlagMaskControl,
    kCGEventFlagMaskShift,
)

# Not exposed by pyobjc; Carbon has no Python binding for this check.
_carbon = ctypes.CDLL("/System/Library/Frameworks/Carbon.framework/Carbon")
_carbon.IsSecureEventInputEnabled.restype = ctypes.c_bool

#: Live modifier flag masks, used to re-synchronise our key state with the OS.
MODIFIER_FLAG_MASKS = {
    "cmd": kCGEventFlagMaskCommand,
    "shift": kCGEventFlagMaskShift,
    "ctrl": kCGEventFlagMaskControl,
    "alt": kCGEventFlagMaskAlternate,
}


def live_modifiers() -> set[str]:
    """Return the modifiers that are *physically* held down right now.

    Reading the hardware state lets us recover from press/release events that
    were never delivered (e.g. while the event tap was disabled).
    """
    flags = CGEventSourceFlagsState(kCGEventSourceStateCombinedSessionState)
    return {name for name, mask in MODIFIER_FLAG_MASKS.items() if flags & mask}


def secure_input_enabled() -> bool:
    """True while some process holds macOS Secure Event Input.

    Event taps receive no key events while it is on, so the record hotkey
    silently stops working (Option+D just types '∂'). A crashed or quit app
    can leave the lock behind.
    """
    return _carbon.IsSecureEventInputEnabled()


def _run(*cmd: str) -> str:
    return subprocess.run(
        cmd, capture_output=True, text=True, errors="replace", timeout=5, check=False
    ).stdout


def parse_secure_input_pid(ioreg_output: str) -> int | None:
    """Extract the PID macOS records as the Secure Input holder."""
    match = re.search(r'"kCGSSessionSecureInputPID"=(\d+)', ioreg_output)
    return int(match.group(1)) if match else None


def secure_input_holder() -> str | None:
    """Best-effort name of the process holding Secure Input, None if unknown.

    Runs subprocesses, so call it on a state change, not on every poll.
    """
    try:
        # The console-session record at depth 1 holds the PID (0.01s vs ~1s
        # for a full `ioreg -l`).
        pid = parse_secure_input_pid(_run("ioreg", "-d1", "-k", "IOConsoleUsers", "-w0"))
        if pid is None:
            return None
        command = _run("ps", "-p", str(pid), "-o", "command=").strip()
    except Exception:
        return None
    if not command:
        return f"pid {pid} (no longer running)"
    # The first (outermost) bundle is the one the user recognises.
    bundle = re.search(r"/([^/]+)\.app/", command)
    if bundle:
        return bundle.group(1)
    return os.path.basename(command.split(" ")[0])


def key_to_char(key) -> str | None:
    """Return a lowercase single-character label for a plain (non-modifier) key.

    Used to match the trailing key of a modifier+key hotkey spec (e.g. the
    'v' in cmd+shift+v). Special keys (arrows, esc, etc.) have no `.char`
    attribute and correctly return None.
    """
    char = getattr(key, "char", None)
    if not char:
        return None
    return char.lower()


#: ANSI virtual keycodes for the keys allowed as the trailing key of a
#: modifier+key record hotkey. Matched by keycode, not character, because
#: Option turns 'd' into '∂' in the event's character.
KEY_CODES = {
    "a": 0, "s": 1, "d": 2, "f": 3, "h": 4, "g": 5, "z": 6, "x": 7, "c": 8,
    "v": 9, "b": 11, "q": 12, "w": 13, "e": 14, "r": 15, "y": 16, "t": 17,
    "1": 18, "2": 19, "3": 20, "4": 21, "6": 22, "5": 23, "9": 25, "7": 26,
    "8": 28, "0": 29, "o": 31, "u": 32, "i": 34, "p": 35, "l": 37, "j": 38,
    "k": 40, "n": 45, "m": 46,
}


def key_matches(key, target: str) -> bool:
    """True if a pynput key is the plain key named `target` (e.g. 'd').

    Compares the virtual keycode first so it still matches while Option (or
    another modifier) changes the produced character.
    """
    expected = KEY_CODES.get(target)
    if expected is not None and getattr(key, "vk", None) == expected:
        return True
    return key_to_char(key) == target


def make_hotkey_intercept(get_combos):
    """Build a pynput `intercept` callback that swallows our hotkeys.

    Without this, Option+D would also type '∂' into the focused window, and
    the replay hotkey would also trigger whatever the focused app binds to
    it. `get_combos()` returns (modifiers, key) pairs (key may be None for a
    modifier-only combo, which is never swallowed); the callback runs
    inside the event tap, so it must stay cheap.
    """

    def intercept(event_type, event):
        if event_type not in (kCGEventKeyDown, kCGEventKeyUp):
            return event
        keycode = CGEventGetIntegerValueField(event, kCGKeyboardEventKeycode)
        flags = CGEventGetFlags(event)
        for modifiers, key in get_combos():
            if key is None or KEY_CODES.get(key) != keycode:
                continue
            if all(flags & MODIFIER_FLAG_MASKS[m] for m in modifiers):
                return None
        return event

    return intercept


_RESILIENT_LISTENER_CLS = None


def _resilient_listener_class():
    """Build (once) a pynput listener that exposes its macOS event tap.

    macOS silently disables an event tap whose callback is too slow
    (`kCGEventTapDisabledByTimeout`) and pynput never re-enables it, so the
    hotkey stops working until the app is restarted. Keeping a handle on the
    tap lets us detect that and switch it back on.
    """
    global _RESILIENT_LISTENER_CLS
    if _RESILIENT_LISTENER_CLS is None:
        from pynput import keyboard

        class ResilientListener(keyboard.Listener):
            def __init__(self, *args, **kwargs):
                super().__init__(*args, **kwargs)
                self._event_tap = None

            def _create_event_tap(self):
                self._event_tap = super()._create_event_tap()
                return self._event_tap

            def ensure_tap_enabled(self) -> bool:
                """Re-enable the tap if macOS disabled it. True if it was dead."""
                tap = self._event_tap
                if tap is None:
                    return False
                try:
                    if CGEventTapIsEnabled(tap):
                        return False
                    CGEventTapEnable(tap, True)
                    return True
                except Exception:
                    return False

        _RESILIENT_LISTENER_CLS = ResilientListener
    return _RESILIENT_LISTENER_CLS
