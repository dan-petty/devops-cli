"""Program allowlist and ratchet for `@pytest.mark.live(...)` (#5250)."""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path
from typing import Any, Final

import pytest

from tests.support.paths import TESTS_ROOT

# Base utilities guaranteed across the devcontainer, CI runner, and runner image.
LIVE_ALLOWLIST: Final[frozenset[str]] = frozenset(
    {
        "bash",
        "echo",
        "false",
        "find",
        "git",
        "mkdir",
        "pwd",
        "python",
        "python3",
        "setsid",
        "sh",
        "sleep",
        "test",
        "true",
    }
)

# Existing external binaries marked `@pytest.mark.live(...)` while their tests migrate (#8639).
LIVE_EXTERNAL_ALLOWLIST: Final[frozenset[str]] = frozenset(
    {
        "ast-grep",
        "copier",
        "curl",
        "docker",
        "golangci-lint",
        "google-chrome",
        "jq",
        "kubectl",
        "node",
        "openspec",
        "pre-commit",
        "promtool",
        "ps",
        "semgrep",
        "zsh",
    }
)


def check_live_marks(items: Sequence[Any], *, tests_root: Path = TESTS_ROOT) -> None:
    """Fail collection when any test under `tests_root` names an unlisted `@pytest.mark.live` tool."""
    resolved_root = tests_root.resolve()
    allowed = LIVE_ALLOWLIST | LIVE_EXTERNAL_ALLOWLIST
    violations: list[str] = []
    for item in items:
        raw_path = getattr(item, "path", None) or getattr(item, "fspath", None)
        if raw_path is None:
            continue
        if not Path(raw_path).resolve().is_relative_to(resolved_root):
            continue
        for marker in item.iter_markers("live"):
            for raw_binary in marker.args:
                binary = str(raw_binary)
                name = Path(binary).name
                if binary not in allowed and name not in allowed:
                    violations.append(f"{item.nodeid}: {binary}")
    if violations:
        details = ", ".join(violations)
        raise pytest.UsageError(
            "Unlisted `@pytest.mark.live` program outside LIVE_ALLOWLIST and "
            f"LIVE_EXTERNAL_ALLOWLIST: {details}"
        )
