"""The GitHub identity every test runs under, and a fixture for a process with none (#1312).

The root conftest's `pin_github_session` gives every test `PINNED_GITHUB_TOKEN`, so no test runs
a real `gh auth token`. This module imports devops-cli at its top, so it must load after HOME is
isolated, as `bootstrap` registers it. `tests/test_isolation_tripwire.py` checks both sides: a
pytester project whose conftest names only `bootstrap` sees devops-cli's paths under the isolated
HOME, which loading this module first, through `pytest_plugins` or `-p`, breaks, and a test in
this suite's own run sees them there too.
"""

from __future__ import annotations

import contextlib
import subprocess
from collections.abc import Iterator, Mapping
from typing import Any
from unittest.mock import MagicMock, patch

import pytest

from devops_cli.core import process
from devops_cli.exceptions.git import GitHubUnauthenticatedError
from devops_cli.lang import ERRORS
from tests.support.fakes.process import popen_answering

PINNED_GITHUB_TOKEN = "test-github-token"


def token_seen(env: Mapping[str, str]) -> str | None:
    """The GitHub token that a child finds while it runs: its `GH_TOKEN`, where the process runner
    puts the token of a gh and of a git child."""
    return env.get("GH_TOKEN")


def fail_the_github_lookup(monkeypatch: pytest.MonkeyPatch) -> None:
    """Make `gh auth token` print no token from now on, as when gh has no login."""
    unauthenticated = ERRORS.git.github_unauthenticated.format(status=1)

    def fail_lookup() -> str:
        raise GitHubUnauthenticatedError(unauthenticated)

    monkeypatch.setattr(process, "_github_tokens", {})
    monkeypatch.setattr(process, "_lookup_github_token", fail_lookup)


@contextlib.contextmanager
def faked_children(**answer: Any) -> Iterator[MagicMock]:
    """Stand in for each child of the process runner with one mock, which `answer` (`side_effect`
    or `return_value`) sets up. The mock gets the run-shaped call of `popen_answering`: the
    arguments, and `env`, `cwd`, `input` and `timeout` as keyword arguments."""
    run = MagicMock(**answer)
    with patch.object(subprocess, "Popen", popen_answering(run)):
        yield run


@pytest.fixture
def no_github_identity(monkeypatch: pytest.MonkeyPatch) -> None:
    """The process has no GitHub identity: every lookup finds no token."""
    fail_the_github_lookup(monkeypatch)
