"""A guard against a test starting a real test run (#1669).

`refuse_nested_test_runs` makes a test that starts uv, pytest or `python -m pytest` through
`subprocess.Popen` fail at once, rather than run the suite inside the suite. The suite's own
refusal of real programs (#1666) names neither uv nor pytest.
"""

from __future__ import annotations

import os
import shlex
import subprocess
from collections.abc import Sequence
from itertools import pairwise
from pathlib import Path
from typing import Any, Final

import pytest

NESTED_RUN_PROGRAMS: Final[frozenset[str]] = frozenset({"uv", "uvx", "pytest", "py.test"})
"""The programs whose start, from these tests, means a real test suite or uv run."""


def runs_a_test_suite(argv: Sequence[str]) -> bool:
    """Whether `argv` starts uv or pytest, or runs pytest as a module. pytester's own subprocess,
    `python -mpytest` in one argument, is not counted."""
    words = list(argv)
    if not words:
        return False
    if Path(words[0]).name in NESTED_RUN_PROGRAMS:
        return True
    return ("-m", "pytest") in pairwise(words)


@pytest.fixture
def refuse_nested_test_runs(monkeypatch: pytest.MonkeyPatch) -> None:
    """Refuse any child that would start uv or a test suite, failing the test that started it."""
    real_init = subprocess.Popen.__init__

    def refusing_init(self: subprocess.Popen[Any], args: Any, *rest: Any, **kwargs: Any) -> None:
        if isinstance(args, (str, bytes)):
            argv = shlex.split(os.fsdecode(args))
        else:
            argv = [os.fsdecode(arg) if isinstance(arg, bytes) else str(arg) for arg in args]
        if runs_a_test_suite(argv):
            raise AssertionError(f"a test started a real test run: {shlex.join(argv[:6])}")
        real_init(self, args, *rest, **kwargs)

    monkeypatch.setattr(subprocess.Popen, "__init__", refusing_init)
