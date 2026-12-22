"""Tests for keyboard helper functions."""

from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).parent.parent))


class TestKeyToChar:
    """Tests for key_to_char()."""

    def test_returns_lowercase_char_for_letter_key(self):
        """Should return the lowercase character for a plain letter key."""
        from whisper_dictation.keyboard import key_to_char
        from pynput.keyboard import KeyCode

        assert key_to_char(KeyCode.from_char("V")) == "v"
        assert key_to_char(KeyCode.from_char("v")) == "v"

    def test_returns_none_for_special_key(self):
        """Should return None for keys with no character (esc, arrows, etc.)."""
        from whisper_dictation.keyboard import key_to_char
        from pynput.keyboard import Key

        assert key_to_char(Key.esc) is None
        assert key_to_char(Key.space) is None

    def test_returns_none_for_modifier_key(self):
        """Should return None for modifier keys."""
        from whisper_dictation.keyboard import key_to_char
        from pynput.keyboard import Key

        assert key_to_char(Key.cmd) is None
        assert key_to_char(Key.shift) is None


class TestKeyMatches:
    def test_matches_by_keycode_when_option_changes_the_char(self):
        from pynput.keyboard import KeyCode
        from whisper_dictation.keyboard import key_matches

        assert key_matches(KeyCode(vk=2, char="\u2202"), "d")
        assert not key_matches(KeyCode(vk=3, char="\u0192"), "d")

    def test_falls_back_to_char(self):
        from pynput.keyboard import KeyCode
        from whisper_dictation.keyboard import key_matches

        assert key_matches(KeyCode.from_char("d"), "d")

    def test_special_key_does_not_match(self):
        from pynput.keyboard import Key
        from whisper_dictation.keyboard import key_matches

        assert not key_matches(Key.esc, "d")


class TestSecureInputHolder:
    """Secure Event Input silently blocks the hotkey; name who holds it."""

    IOREG = '"IOConsoleUsers" = ({"kCGSSessionSecureInputPID"=680,"kCGSSessionIDKey"=257})'

    def test_parses_holder_pid_from_ioreg_output(self):
        from whisper_dictation.keyboard import parse_secure_input_pid

        assert parse_secure_input_pid(self.IOREG) == 680

    def test_no_pid_when_ioreg_has_no_secure_input_key(self):
        from whisper_dictation.keyboard import parse_secure_input_pid

        assert parse_secure_input_pid('"kCGSSessionIDKey"=257') is None

    def test_holder_name_is_the_app_bundle_name(self):
        from unittest.mock import patch
        from whisper_dictation.keyboard import secure_input_holder

        ps_out = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome\n"
        with patch("whisper_dictation.keyboard._run", side_effect=[self.IOREG, ps_out]):
            assert secure_input_holder() == "Google Chrome"

    def test_holder_name_falls_back_to_executable_basename(self):
        from unittest.mock import patch
        from whisper_dictation.keyboard import secure_input_holder

        ps_out = "/usr/sbin/coreaudiod --flag\n"
        with patch("whisper_dictation.keyboard._run", side_effect=[self.IOREG, ps_out]):
            assert secure_input_holder() == "coreaudiod"

    def test_stale_lock_is_reported_with_the_dead_pid(self):
        """A stale lock names a PID that no longer exists."""
        from unittest.mock import patch
        from whisper_dictation.keyboard import secure_input_holder

        with patch("whisper_dictation.keyboard._run", side_effect=[self.IOREG, ""]):
            assert secure_input_holder() == "pid 680 (no longer running)"

    def test_holder_is_none_when_lookup_fails(self):
        from unittest.mock import patch
        from whisper_dictation.keyboard import secure_input_holder

        with patch("whisper_dictation.keyboard._run", side_effect=OSError("boom")):
            assert secure_input_holder() is None


class TestRunDecoding:
    def test_tolerates_non_utf8_output(self):
        """Real `ioreg -l` output contains bytes that are not valid UTF-8."""
        from whisper_dictation.keyboard import _run

        out = _run("printf", r"ok\347ok")
        assert out.startswith("ok") and out.endswith("ok")


class TestHotkeyIntercept:
    """make_hotkey_intercept swallows every configured key combo."""

    def _event(self, keycode, flags):
        from unittest.mock import patch

        return patch.multiple(
            "whisper_dictation.keyboard",
            CGEventGetIntegerValueField=lambda e, f: keycode,
            CGEventGetFlags=lambda e: flags,
        )

    def test_swallows_record_and_replay_combos_only(self):
        from whisper_dictation.keyboard import (
            KEY_CODES,
            MODIFIER_FLAG_MASKS,
            kCGEventKeyDown,
            make_hotkey_intercept,
        )

        alt, ctrl = MODIFIER_FLAG_MASKS["alt"], MODIFIER_FLAG_MASKS["ctrl"]
        intercept = make_hotkey_intercept(
            lambda: (({"alt"}, "d"), (frozenset({"ctrl", "alt"}), "v"))
        )
        with self._event(KEY_CODES["d"], alt):
            assert intercept(kCGEventKeyDown, "ev") is None
        with self._event(KEY_CODES["v"], alt | ctrl):
            assert intercept(kCGEventKeyDown, "ev") is None
        with self._event(KEY_CODES["v"], alt):  # missing ctrl: pass through
            assert intercept(kCGEventKeyDown, "ev") == "ev"
        with self._event(KEY_CODES["x"], alt | ctrl):
            assert intercept(kCGEventKeyDown, "ev") == "ev"

    def test_modifier_only_combo_is_never_swallowed(self):
        from whisper_dictation.keyboard import (
            MODIFIER_FLAG_MASKS,
            kCGEventKeyDown,
            make_hotkey_intercept,
        )

        intercept = make_hotkey_intercept(lambda: (({"cmd", "shift"}, None),))
        with self._event(0, MODIFIER_FLAG_MASKS["cmd"] | MODIFIER_FLAG_MASKS["shift"]):
            assert intercept(kCGEventKeyDown, "ev") == "ev"
