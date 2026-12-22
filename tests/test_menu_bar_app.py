"""Tests for menu_bar_app pure helpers.

MenuBarApp itself needs a real macOS window server and is verified by
running the app, not by automated tests.
"""

from pathlib import Path

import sys
sys.path.insert(0, str(Path(__file__).parent.parent))


class TestFormatStatusTitle:
    def test_icons_per_status(self):
        from whisper_dictation.menu_bar_app import format_status_title

        assert format_status_title("ready") == "🎙️"
        assert format_status_title("recording") == "🔴"
        assert format_status_title("transcribing") == "💬"
        assert format_status_title("loading") == "⏳"
        for kind in ("permissions", "secure_input", "problem"):
            assert format_status_title(kind) == "⚠️"

    def test_unknown_kind_falls_back_to_idle(self):
        from whisper_dictation.menu_bar_app import format_status_title

        assert format_status_title("???") == "🎙️"


class TestPermissionsItem:
    def test_calls_attention_only_when_something_is_missing(self):
        from whisper_dictation.menu_bar_app import format_permissions_item

        assert "Finish setup" in format_permissions_item(2)
        assert format_permissions_item(0) == "Permissions…"
