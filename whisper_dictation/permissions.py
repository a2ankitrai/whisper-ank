"""The three macOS privacy permissions WisperAnk needs: check, request, fix.

macOS grants each permission to the *responsible* app: WisperAnk itself when
it was opened as an app (Finder, Launchpad, `open`), or the terminal that
started it otherwise. Everything here acts on whichever that is.
"""

from __future__ import annotations

import subprocess
from dataclasses import dataclass

BUNDLE_ID = "local.wisperank.app"

MICROPHONE = "microphone"
INPUT_MONITORING = "input_monitoring"
ACCESSIBILITY = "accessibility"


@dataclass(frozen=True)
class Permission:
    key: str
    title: str
    why: str
    settings_anchor: str  # System Settings → Privacy & Security pane
    tcc_service: str  # name used by `tccutil reset`


PERMISSIONS = (
    Permission(
        MICROPHONE, "Microphone", "to hear what you say",
        "Privacy_Microphone", "Microphone",
    ),
    Permission(
        INPUT_MONITORING, "Input Monitoring", "to notice the record hotkey",
        "Privacy_ListenEvent", "ListenEvent",
    ),
    Permission(
        ACCESSIBILITY, "Accessibility", "to type the text into other apps",
        "Privacy_Accessibility", "Accessibility",
    ),
)
BY_KEY = {p.key: p for p in PERMISSIONS}


def _microphone_status() -> bool | None:
    """True if granted, False if denied, None if never asked yet."""
    try:
        import AVFoundation as av
    except ImportError:
        return True  # can't tell; recording will surface a real failure
    status = av.AVCaptureDevice.authorizationStatusForMediaType_(av.AVMediaTypeAudio)
    if status == av.AVAuthorizationStatusAuthorized:
        return True
    if status == av.AVAuthorizationStatusNotDetermined:
        return None
    return False


def _input_monitoring_status() -> bool:
    from Quartz import CGPreflightListenEventAccess

    return bool(CGPreflightListenEventAccess())


def _accessibility_status() -> bool:
    from ApplicationServices import AXIsProcessTrusted

    return bool(AXIsProcessTrusted())


def check_all() -> dict[str, bool | None]:
    """Current state of every permission (None = not asked yet)."""
    result: dict[str, bool | None] = {}
    for key, check in (
        (MICROPHONE, _microphone_status),
        (INPUT_MONITORING, _input_monitoring_status),
        (ACCESSIBILITY, _accessibility_status),
    ):
        try:
            result[key] = check()
        except Exception:
            result[key] = True  # never block the app on a failed check
    return result


def missing(status: dict[str, bool | None]) -> list[Permission]:
    """Permissions that are not granted, in the order they should be fixed."""
    return [p for p in PERMISSIONS if not status.get(p.key)]


def request(key: str) -> None:
    """Show the macOS prompt for a permission, or its Settings pane.

    macOS only prompts once per app; after a "Don't Allow" (or for
    Accessibility, always) the user has to flip the switch in System
    Settings, so open the right pane too.
    """
    if key == MICROPHONE:
        if _microphone_status() is None:
            import AVFoundation as av

            av.AVCaptureDevice.requestAccessForMediaType_completionHandler_(
                av.AVMediaTypeAudio, lambda granted: None
            )
            return
    elif key == INPUT_MONITORING:
        from Quartz import CGRequestListenEventAccess

        CGRequestListenEventAccess()
    elif key == ACCESSIBILITY:
        from ApplicationServices import (
            AXIsProcessTrustedWithOptions,
            kAXTrustedCheckOptionPrompt,
        )

        AXIsProcessTrustedWithOptions({kAXTrustedCheckOptionPrompt: True})
    open_settings(key)


def settings_url(key: str) -> str:
    anchor = BY_KEY[key].settings_anchor
    return f"x-apple.systempreferences:com.apple.preference.security?{anchor}"


def open_settings(key: str) -> None:
    subprocess.run(["open", settings_url(key)], check=False)


def running_as_app() -> bool:
    """True when running inside WisperAnk.app (permissions are its own)."""
    try:
        from Foundation import NSBundle

        return NSBundle.mainBundle().bundleIdentifier() == BUNDLE_ID
    except Exception:
        return False


def reset_command(key: str) -> list[str]:
    return ["tccutil", "reset", BY_KEY[key].tcc_service, BUNDLE_ID]


def reset_all() -> None:
    """Forget WisperAnk's permission entries so macOS asks again.

    Fixes the classic "it's switched on in Settings but doesn't work": the
    entry belongs to an older build of the app. Only touches WisperAnk's own
    entries, and needs no admin password.
    """
    for permission in PERMISSIONS:
        subprocess.run(reset_command(permission.key), check=False, capture_output=True)
