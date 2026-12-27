"""Program allowlist and ratchet for `@pytest.mark.live(...)` (#5250, #8639)."""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path
from typing import Any, Final

import pytest

from tests.support.paths import TESTS_ROOT

# Base and devtools utilities guaranteed across the devcontainer, CI shards, and runner image.
LIVE_ALLOWLIST: Final[frozenset[str]] = frozenset(
    {
        "bash",
        "curl",
        "echo",
        "false",
        "find",
        "git",
        "jq",
        "kubectl",
        "mkdir",
        "promtool",
        "ps",
        "pwd",
        "python",
        "python3",
        "setsid",
        "sh",
        "sleep",
        "test",
        "uv",
    }
)

# Downward-only ratchet for external live marks; emptied by #8639.
LIVE_EXTERNAL_ALLOWLIST: Final[frozenset[str]] = frozenset()

# Opt-in suite markers that admit external `@pytest.mark.live(...)` programs on the same item.
OPT_IN_LIVE_SUITE_MARKERS: Final[frozenset[str]] = frozenset(
    {"record", "k8s", "browser", "kilo_contract"}
)


def _has_opt_in_suite_marker(item: Any) -> bool:
    return any(
        next(iter(item.iter_markers(marker)), None) is not None
        for marker in OPT_IN_LIVE_SUITE_MARKERS
    )


def check_live_marks(items: Sequence[Any], *, tests_root: Path = TESTS_ROOT) -> None:
    """Fail collection when any non-opt-in test names an unlisted `@pytest.mark.live` tool."""
    resolved_root = tests_root.resolve()
    allowed = LIVE_ALLOWLIST | LIVE_EXTERNAL_ALLOWLIST
    violations: list[str] = []
    for item in items:
        raw_path = getattr(item, "path", None) or getattr(item, "fspath", None)
        if raw_path is None:
            continue
        if not Path(raw_path).resolve().is_relative_to(resolved_root):
            continue
        if _has_opt_in_suite_marker(item):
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
