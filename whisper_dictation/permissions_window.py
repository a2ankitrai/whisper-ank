"""Native window that walks the user through granting permissions.

Thin AppKit shell (verified by running the app); the decisions live in
permissions.py and permission_rows() below, which are unit-tested.
"""

from __future__ import annotations

import objc
from AppKit import (
    NSApp,
    NSBackingStoreBuffered,
    NSButton,
    NSClosableWindowMask,
    NSFont,
    NSMakeRect,
    NSObject,
    NSTextField,
    NSTitledWindowMask,
    NSWindow,
)

from . import permissions

WIDTH = 560
ROW_HEIGHT = 56


def permission_rows(status: dict, as_app: bool) -> list[tuple]:
    """(Permission, icon, button title, button enabled) for each row."""
    rows = []
    for p in permissions.PERMISSIONS:
        granted = status.get(p.key)
        if granted:
            rows.append((p, "✅", "Allowed", False))
        elif granted is None:
            rows.append((p, "⚪️", "Allow…", True))
        else:
            rows.append((p, "⚠️", "Open Settings…", True))
    return rows


def header_text(status: dict, as_app: bool) -> str:
    if not permissions.missing(status):
        return "All set! Hold the hotkey anywhere and start talking."
    who = "WisperAnk" if as_app else "your terminal app (WisperAnk was started from it)"
    return f"macOS needs you to allow three things for {who}."


FOOTER = (
    "In System Settings, switch WisperAnk on. If it's already on but this "
    "still shows ⚠️, use Reset permissions, then allow them again."
)


class PermissionsWindow(NSObject):
    """Owns the window; refresh(status) keeps it in sync with reality."""

    def initWithActions_(self, actions: dict):
        self = objc.super(PermissionsWindow, self).init()
        if self is None:
            return None
        # actions: "restart" and "reset" callables supplied by MenuBarApp.
        self.actions = actions
        self.as_app = permissions.running_as_app()
        self._build()
        return self

    @objc.python_method
    def _label(self, frame, text, size=13, bold=False):
        label = NSTextField.alloc().initWithFrame_(frame)
        label.setStringValue_(text)
        label.setBezeled_(False)
        label.setDrawsBackground_(False)
        label.setEditable_(False)
        label.setSelectable_(False)
        label.setFont_(NSFont.boldSystemFontOfSize_(size) if bold else NSFont.systemFontOfSize_(size))
        self.window.contentView().addSubview_(label)
        return label

    @objc.python_method
    def _button(self, frame, title, action):
        button = NSButton.alloc().initWithFrame_(frame)
        button.setTitle_(title)
        button.setBezelStyle_(1)
        button.setTarget_(self)
        button.setAction_(action)
        self.window.contentView().addSubview_(button)
        return button

    @objc.python_method
    def _build(self) -> None:
        n = len(permissions.PERMISSIONS)
        height = 110 + n * ROW_HEIGHT + 90
        self.window = NSWindow.alloc().initWithContentRect_styleMask_backing_defer_(
            NSMakeRect(240, 240, WIDTH, height),
            NSTitledWindowMask | NSClosableWindowMask,
            NSBackingStoreBuffered,
            False,
        )
        self.window.setTitle_("Set up WisperAnk")
        self.window.setReleasedWhenClosed_(False)

        y = height - 50
        self._label(NSMakeRect(20, y, WIDTH - 40, 26), "Welcome to WisperAnk 🎙️", 18, True)
        y -= 30
        self.header = self._label(NSMakeRect(20, y, WIDTH - 40, 20), "")
        y -= 20

        self.rows = {}
        for i, p in enumerate(permissions.PERMISSIONS):
            y -= ROW_HEIGHT
            icon = self._label(NSMakeRect(20, y + 14, 30, 24), "", 18)
            self._label(NSMakeRect(56, y + 22, 300, 20), p.title, 13, True)
            self._label(NSMakeRect(56, y + 4, 300, 18), f"Needed {p.why}.", 12)
            button = self._button(NSMakeRect(WIDTH - 180, y + 12, 160, 28), "", "allow:")
            button.setTag_(i)
            self.rows[p.key] = (icon, button)

        y -= 50
        self._label(NSMakeRect(20, y, WIDTH - 40, 36), FOOTER, 11)
        y -= 40
        self.reset_button = self._button(
            NSMakeRect(20, y, 170, 28), "Reset permissions", "reset:"
        )
        self.reset_button.setEnabled_(self.as_app)
        self._button(NSMakeRect(WIDTH - 330, y, 170, 28), "Restart WisperAnk", "restart:")
        self._button(NSMakeRect(WIDTH - 150, y, 130, 28), "Done", "done:")

    @objc.python_method
    def refresh(self, status: dict) -> None:
        self.header.setStringValue_(header_text(status, self.as_app))
        for p, icon, title, enabled in permission_rows(status, self.as_app):
            icon_label, button = self.rows[p.key]
            icon_label.setStringValue_(icon)
            button.setTitle_(title)
            button.setEnabled_(enabled)

    def allow_(self, sender):
        permissions.request(permissions.PERMISSIONS[sender.tag()].key)

    def reset_(self, _sender):
        self.actions["reset"]()

    def restart_(self, _sender):
        self.actions["restart"]()

    def done_(self, _sender):
        self.window.orderOut_(None)

    @objc.python_method
    def is_visible(self) -> bool:
        return bool(self.window.isVisible())

    @objc.python_method
    def show(self) -> None:
        self.window.makeKeyAndOrderFront_(None)
        NSApp.activateIgnoringOtherApps_(True)
