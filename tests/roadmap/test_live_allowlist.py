"""Tests for the `@pytest.mark.live` program allowlist and ratchet (#5250)."""

from __future__ import annotations

import ast
from types import SimpleNamespace
from typing import TYPE_CHECKING

import pytest

from devops_cli.roadmap.runner_tools import RUNNER_TOOLS, ToolSource
from tests.support.live_marks import (
    LIVE_ALLOWLIST,
    LIVE_EXTERNAL_ALLOWLIST,
    check_live_marks,
)
from tests.support.paths import TESTS_ROOT
from tests.support.trees import parse_python_file

if TYPE_CHECKING:
    from pathlib import Path


def _live_marked_programs_in_tests() -> set[str]:
    """Return every binary literal passed to `@pytest.mark.live(...)` across `tests/`."""
    found: set[str] = set()
    for path in TESTS_ROOT.rglob("*.py"):
        source = path.read_text(encoding="utf-8")
        if "mark.live(" not in source or path.name == "test_hermetic_floor.py":
            continue
        for node in ast.walk(parse_python_file(path)):
            if (
                isinstance(node, ast.Call)
                and isinstance(node.func, ast.Attribute)
                and node.func.attr == "live"
            ):
                found.update(
                    arg.value
                    for arg in node.args
                    if isinstance(arg, ast.Constant) and isinstance(arg.value, str)
                )
    return found


def _fake_item(path: Path, nodeid: str, *binaries: str) -> SimpleNamespace:
    mark = pytest.mark.live(*binaries).mark
    return SimpleNamespace(
        path=path,
        nodeid=nodeid,
        iter_markers=lambda name: [mark] if name == "live" else [],
    )


def test_check_live_marks_raises_usage_error_for_unlisted_program() -> None:
    item = _fake_item(
        TESTS_ROOT / "roadmap" / "test_dummy.py",
        "tests/roadmap/test_dummy.py::test_unlisted",
        "unlisted-tool",
    )

    with pytest.raises(pytest.UsageError) as exc_info:
        check_live_marks([item])

    message = str(exc_info.value)
    assert "unlisted-tool" in message
    assert "tests/roadmap/test_dummy.py::test_unlisted" in message


def test_check_live_marks_accepts_listed_base_and_external_programs() -> None:
    base_item = _fake_item(
        TESTS_ROOT / "roadmap" / "test_ok.py", "tests/roadmap/test_ok.py::t1", "git", "setsid"
    )
    ext_item = _fake_item(
        TESTS_ROOT / "roadmap" / "test_ok.py", "tests/roadmap/test_ok.py::t2", "promtool"
    )

    assert check_live_marks([base_item, ext_item]) is None


def test_check_live_marks_ignores_items_outside_tests_root(tmp_path: Path) -> None:
    outside_item = _fake_item(
        tmp_path / "test_pytester_case.py",
        "test_pytester_case.py::test_missing_live_tool",
        "nonexistent_binary_1310",
    )

    assert check_live_marks([outside_item]) is None


def test_live_allowlist_entries_are_base_or_devtools_runner_tools() -> None:
    by_name = {tool.name: tool.source for tool in RUNNER_TOOLS}
    allowed_sources = {ToolSource.BASE, ToolSource.DEVTOOLS}

    assert {"setsid", "sh", "git", "python", "sleep"} <= LIVE_ALLOWLIST
    assert LIVE_ALLOWLIST & LIVE_EXTERNAL_ALLOWLIST == frozenset()
    assert [
        name for name in sorted(LIVE_ALLOWLIST) if by_name.get(name) not in allowed_sources
    ] == []


def test_live_allowlists_equal_remaining_live_marks_in_tests() -> None:
    assert _live_marked_programs_in_tests() == (LIVE_ALLOWLIST | LIVE_EXTERNAL_ALLOWLIST)
