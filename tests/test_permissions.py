"""Tests for permissions, the permissions window's logic and login items."""

import plistlib
from pathlib import Path
from unittest.mock import patch

import sys
sys.path.insert(0, str(Path(__file__).parent.parent))


class TestPermissions:
    def test_missing_keeps_fix_order(self):
        from whisper_dictation import permissions

        status = {"microphone": None, "input_monitoring": True, "accessibility": False}
        assert [p.key for p in permissions.missing(status)] == ["microphone", "accessibility"]

    def test_settings_urls_and_reset_commands(self):
        from whisper_dictation import permissions

        assert permissions.settings_url("input_monitoring").endswith("Privacy_ListenEvent")
        assert permissions.reset_command("accessibility") == [
            "tccutil", "reset", "Accessibility", "local.wisperank.app"
        ]

    def test_reset_all_only_touches_our_bundle(self):
        from whisper_dictation import permissions

        with patch("whisper_dictation.permissions.subprocess.run") as run:
            permissions.reset_all()
        assert run.call_count == 3
        for call in run.call_args_list:
            assert call.args[0][-1] == "local.wisperank.app"


class TestPermissionRows:
    def test_rows_reflect_state(self):
        from whisper_dictation.permissions_window import header_text, permission_rows

        status = {"microphone": True, "input_monitoring": None, "accessibility": False}
        rows = {p.key: (icon, title, enabled) for p, icon, title, enabled in
                permission_rows(status, as_app=True)}
        assert rows["microphone"] == ("✅", "Allowed", False)
        assert rows["input_monitoring"] == ("⚪️", "Allow…", True)
        assert rows["accessibility"] == ("⚠️", "Open Settings…", True)
        assert "WisperAnk" in header_text(status, as_app=True)
        assert "terminal" in header_text(status, as_app=False)

    def test_all_set(self):
        from whisper_dictation.permissions_window import header_text

        granted = {"microphone": True, "input_monitoring": True, "accessibility": True}
        assert header_text(granted, as_app=True).startswith("All set")


class TestLoginItem:
    def test_enable_writes_agent_that_opens_the_app(self, tmp_path):
        from whisper_dictation import login_item

        agent = tmp_path / "LaunchAgents" / "local.wisperank.plist"
        assert not login_item.is_enabled(agent)
        login_item.enable("/Users/x/Applications/WisperAnk.app", agent)
        assert login_item.is_enabled(agent)
        data = plistlib.loads(agent.read_bytes())
        assert data["ProgramArguments"] == [
            "/usr/bin/open", "-a", "/Users/x/Applications/WisperAnk.app"
        ]
        assert data["RunAtLoad"] is True
        login_item.disable(agent)
        assert not login_item.is_enabled(agent)
