"""Shared pytest fixtures for the whisper_dictation test suite."""

from unittest.mock import patch

import pytest


@pytest.fixture(autouse=True)
def no_real_os_permission_calls():
    """Never let tests touch the real macOS permission APIs.

    Without this, any real `TextTyper()` construction would call the live
    `AXIsProcessTrustedWithOptions` prompt API, which can pop a genuine
    system Accessibility dialog on the machine running the tests.
    """
    with patch(
        "whisper_dictation.text_typer.AXIsProcessTrustedWithOptions",
        return_value=True,
    ), patch(
        "whisper_dictation.text_typer.AXIsProcessTrusted", return_value=True
    ), patch(
        "whisper_dictation.text_typer._carbon"
    ) as mock_carbon:
        mock_carbon.IsSecureEventInputEnabled.return_value = False
        yield


@pytest.fixture(autouse=True)
def all_permissions_granted():
    """Tests never query (or prompt for) the machine's real permissions."""
    granted = {"microphone": True, "input_monitoring": True, "accessibility": True}
    with patch("whisper_dictation.permissions.check_all", return_value=dict(granted)):
        yield


@pytest.fixture(autouse=True)
def no_gpu_model():
    """Tests mock faster-whisper; never load or download a real GPU model."""
    with patch("whisper_dictation.gpu_model.gpu_available", return_value=False):
        yield


@pytest.fixture(autouse=True)
def isolated_user_files(tmp_path, monkeypatch):
    """Never read the developer's real ~/.whisper_dictation files."""
    from whisper_dictation import config

    monkeypatch.setattr(config, "DEFAULT_DICTIONARY_PATH", tmp_path / "dictionary.txt")
    monkeypatch.setattr(config, "DEFAULT_SNIPPETS_PATH", tmp_path / "snippets.txt")
