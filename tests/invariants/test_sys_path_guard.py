"""The sys.path guard fails a test that leaves `sys.path` changed, naming the entries (#8710)."""

from __future__ import annotations

import pytest

from tests.support.paths import REPO_ROOT

_INNER_TESTS = """
import sys


def test_leaves_an_entry():
    sys.path.insert(0, "/example/leaked")


def test_takes_an_entry_off():
    sys.path.remove(sys.path[-1])


def test_restores_its_entry(monkeypatch):
    monkeypatch.syspath_prepend("/example/restored")


def test_sees_the_path_of_the_run():
    assert "/example/leaked" not in sys.path
"""


def test_a_test_that_leaves_sys_path_changed_fails_at_teardown_naming_the_entries(
    pytester: pytest.Pytester,
) -> None:
    """A test that adds an entry or takes one off fails at teardown, and the next test gets the
    path of the run back. A test that `monkeypatch` restores passes."""
    pytester.makeconftest('pytest_plugins = ("tests.support.sys_path_guard",)\n')
    pytester.makepyfile(test_inner=_INNER_TESTS)

    result = pytester.runpytest(
        "-p",
        "no:randomly",
        "-p",
        "no:logfire",
        "-p",
        "no:pytest_logfire",
        "-o",
        f"pythonpath={REPO_ROOT}",
        "-o",
        "asyncio_default_fixture_loop_scope=function",
    )

    result.assert_outcomes(passed=4, errors=2)
    stdout = result.stdout.str()
    assert (
        "test_leaves_an_entry left sys.path changed: added ['/example/leaked'], removed []"
        in stdout,
        "test_takes_an_entry_off left sys.path changed: added [], removed ['" in stdout,
        "test_restores_its_entry left" in stdout,
    ) == (True, True, False)
