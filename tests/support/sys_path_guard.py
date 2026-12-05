"""The sys.path guard: a test that leaves `sys.path` changed fails at its teardown, naming the
entries that it added and took off or a change of their order, and the next test gets the path of
the run back (#8717).

A test that built a `pytest.Config` read `pyproject.toml`, whose `pythonpath` put the checkout's
`src` on `sys.path`, and no step took it off. In the Service image, where devops-cli is an
installed package, a later test on the same xdist worker reloaded `devops_cli`, which then loaded
from the checkout, and a third test read two copies of the package.

The guard wraps the setup and the teardown hooks, so it compares the path after each fixture of
the test has run its teardown: `monkeypatch.syspath_prepend` restores the path before the
comparison, also when an autouse fixture made the `monkeypatch` of the test.

A fixture with a scope wider than `function` that changes `sys.path` fails the first test that
sets it up and the last test that tears it down. The suite has no such fixture: a test changes the
path through its own `monkeypatch`.
"""

from __future__ import annotations

import sys
from collections import Counter
from collections.abc import Generator

import pytest

# `sys.path` before the setup of the test.
_PATH_BEFORE = pytest.StashKey[list[str]]()


@pytest.hookimpl(wrapper=True)
def pytest_runtest_setup(item: pytest.Item) -> Generator[None, object, object]:
    """Keep `sys.path` as it is before the fixtures of the test run their setup."""
    item.stash[_PATH_BEFORE] = list(sys.path)
    return (yield)


@pytest.hookimpl(wrapper=True)
def pytest_runtest_teardown(item: pytest.Item) -> Generator[None, object, object]:
    """Fail the teardown of a test that left `sys.path` changed, and restore the path. When a
    fixture teardown failed, restore the path and add the change to that error as a note."""
    before = item.stash.get(_PATH_BEFORE, None)
    try:
        result = yield
    except BaseException as error:
        change = _restore(item, before)
        if change is not None:
            error.add_note(change)
        raise
    change = _restore(item, before)
    if change is not None:
        pytest.fail(change, pytrace=False)
    return result


def _restore(item: pytest.Item, before: list[str] | None) -> str | None:
    """Put `sys.path` back to `before` and describe the change, or give None if it is the same."""
    if before is None or sys.path == before:
        return None
    after = Counter(sys.path)
    added = list((after - Counter(before)).elements())
    removed = list((Counter(before) - after).elements())
    sys.path[:] = before
    change = (
        f"added {added}, removed {removed}"
        if added or removed
        else "the order of the entries changed"
    )
    return (
        f"{item.nodeid} left sys.path changed: {change}. "
        "Change sys.path through monkeypatch, which restores it (#8710)."
    )
