"""Tests for the `@pytest.mark.live` program allowlist and ratchet (#5250, #8639)."""

from __future__ import annotations

import ast
from types import SimpleNamespace
from typing import TYPE_CHECKING

import pytest

from devops_cli.roadmap.runner_tools import RUNNER_TOOLS, ToolSource
from tests.support.live_marks import (
    LIVE_ALLOWLIST,
    LIVE_EXTERNAL_ALLOWLIST,
    OPT_IN_LIVE_SUITE_MARKERS,
    check_live_marks,
)
from tests.support.paths import TESTS_ROOT
from tests.support.trees import parse_python_file

if TYPE_CHECKING:
    from pathlib import Path


def _mark_names(decorators: list[ast.expr]) -> set[str]:
    names: set[str] = set()
    for dec in decorators:
        target = dec.func if isinstance(dec, ast.Call) else dec
        if isinstance(target, ast.Attribute):
            names.add(target.attr)
    return names


def _live_args(node: ast.AST) -> set[str]:
    if (
        isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and node.func.attr == "live"
    ):
        return {
            arg.value
            for arg in node.args
            if isinstance(arg, ast.Constant) and isinstance(arg.value, str)
        }
    return set()


def _module_opt_in_marks(tree: ast.Module) -> set[str]:
    marks: set[str] = set()
    for node in tree.body:
        if not isinstance(node, ast.Assign):
            continue
        if not any(isinstance(t, ast.Name) and t.id == "pytestmark" for t in node.targets):
            continue
        for sub in ast.walk(node.value):
            if isinstance(sub, ast.Attribute) and sub.attr in OPT_IN_LIVE_SUITE_MARKERS:
                marks.add(sub.attr)
    return marks


def _non_opt_in_live_marked_programs_in_tests() -> set[str]:
    """Return every binary literal passed to `@pytest.mark.live(...)` on non-opt-in tests."""
    found: set[str] = set()
    for path in TESTS_ROOT.rglob("*.py"):
        source = path.read_text(encoding="utf-8")
        if "mark.live(" not in source or path.name == "test_hermetic_floor.py":
            continue
        tree = parse_python_file(path)
        if _module_opt_in_marks(tree):
            continue
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                if _mark_names(node.decorator_list) & OPT_IN_LIVE_SUITE_MARKERS:
                    continue
                for dec in node.decorator_list:
                    found.update(_live_args(dec))
    return found


def _fake_item(
    path: Path,
    nodeid: str,
    *binaries: str,
    suite_markers: tuple[str, ...] = (),
) -> SimpleNamespace:
    marks = {"live": [pytest.mark.live(*binaries).mark]}
    for marker_name in suite_markers:
        marks[marker_name] = [getattr(pytest.mark, marker_name).mark]
    return SimpleNamespace(
        path=path,
        nodeid=nodeid,
        iter_markers=lambda name: marks.get(name, []),
    )


def test_external_allowlist_is_empty() -> None:
    """`LIVE_EXTERNAL_ALLOWLIST` holds no program after #8639."""
    assert LIVE_EXTERNAL_ALLOWLIST == frozenset()


def test_check_live_marks_raises_usage_error_for_unlisted_program() -> None:
    item = _fake_item(
        TESTS_ROOT / "roadmap" / "test_dummy.py",
        "tests/roadmap/test_dummy.py::test_unlisted",
        "unlisted-tool",
    )

    with pytest.raises(pytest.UsageError, match="unlisted-tool") as exc_info:
        check_live_marks([item])

    assert "tests/roadmap/test_dummy.py::test_unlisted" in str(exc_info.value)


def test_check_live_marks_admits_external_program_only_with_opt_in_suite_marker() -> None:
    """Opt-in suite markers (`record`, `k8s`, `browser`) admit external live programs (#8639)."""
    for suite in ("record", "k8s", "browser"):
        admitted = _fake_item(
            TESTS_ROOT / "security" / "test_ok.py",
            f"tests/security/test_ok.py::t_{suite}",
            "semgrep",
            suite_markers=(suite,),
        )
        assert check_live_marks([admitted]) is None

    bare = _fake_item(
        TESTS_ROOT / "security" / "test_bad.py",
        "tests/security/test_bad.py::t_bare",
        "semgrep",
    )
    with pytest.raises(pytest.UsageError, match="semgrep"):
        check_live_marks([bare])


def test_check_live_marks_accepts_listed_base_and_devtools_programs() -> None:
    base_item = _fake_item(
        TESTS_ROOT / "roadmap" / "test_ok.py", "tests/roadmap/test_ok.py::t1", "git", "setsid"
    )
    devtools_item = _fake_item(
        TESTS_ROOT / "roadmap" / "test_ok.py", "tests/roadmap/test_ok.py::t2", "promtool"
    )

    assert check_live_marks([base_item, devtools_item]) is None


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

    assert {"setsid", "sh", "git", "python", "sleep", "promtool"} <= LIVE_ALLOWLIST
    assert LIVE_ALLOWLIST & LIVE_EXTERNAL_ALLOWLIST == frozenset()
    assert [
        name for name in sorted(LIVE_ALLOWLIST) if by_name.get(name) not in allowed_sources
    ] == []


def test_live_allowlist_equals_non_opt_in_live_marks_in_tests() -> None:
    assert _non_opt_in_live_marked_programs_in_tests() == LIVE_ALLOWLIST
