"""Start WisperAnk at login, via a per-user LaunchAgent (no admin needed)."""

from __future__ import annotations

import plistlib
from pathlib import Path

LABEL = "local.wisperank"
DEFAULT_AGENT_PATH = Path.home() / "Library" / "LaunchAgents" / f"{LABEL}.plist"


def agent_plist(app_path: str) -> dict:
    """LaunchAgent that opens the app bundle (so it gets its own permissions)."""
    return {
        "Label": LABEL,
        "ProgramArguments": ["/usr/bin/open", "-a", app_path],
        "RunAtLoad": True,
    }


def is_enabled(agent_path: Path = DEFAULT_AGENT_PATH) -> bool:
    return agent_path.exists()


def enable(app_path: str, agent_path: Path = DEFAULT_AGENT_PATH) -> None:
    agent_path.parent.mkdir(parents=True, exist_ok=True)
    with open(agent_path, "wb") as f:
        plistlib.dump(agent_plist(app_path), f)


def disable(agent_path: Path = DEFAULT_AGENT_PATH) -> None:
    agent_path.unlink(missing_ok=True)
