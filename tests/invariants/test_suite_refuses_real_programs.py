"""The suite refuses to start a real gh or security scanner (#1666).

Each reaches beyond the test: gh acts as the developer's own login, and a scanner fetches rule
packs and advisories from a child process that the in-process network block cannot see, taking
seconds a run. The names are read from the scanner registry, so a scanner added there is refused
too. The refusal sits on `subprocess.Popen`, beneath every seam, so it holds whichever way a test
reaches the program, and it fails the test however the code that started the program handles
exceptions.
"""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest

from devops_cli.config.commands import BIN_BANDIT, BIN_GITLEAKS, BIN_SEMGREP
from devops_cli.config.constants import CONST_GH_CLI
from tests.support.refused_programs import REFUSED_STAND_IN_DIRNAME, refused_programs


@pytest.fixture(scope="session")
def session_git_version() -> str:
    """A session-scoped fixture that starts real git when the first test that asks for it sets up."""
    started = subprocess.run(["git", "--version"], capture_output=True, text=True, check=False)
    return started.stdout


@pytest.mark.parametrize("program", sorted(refused_programs()))
def test_starting_a_refused_program_fails_the_test(
    program: str, unexpected_loopback_connects: list[str]
) -> None:
    """The program is refused by its name, at any path, before any process starts."""
    try:
        with pytest.raises(pytest.fail.Exception, match=f"real {program}"):
            subprocess.run([f"/usr/local/bin/{program}", "--version"], check=False)
    finally:
        unexpected_loopback_connects.clear()


def test_a_refused_shell_command_fails_the_test(
    unexpected_loopback_connects: list[str],
) -> None:
    """A command line given as one string is refused by its first word."""
    try:
        with pytest.raises(pytest.fail.Exception, match="real kubeconform"):
            subprocess.run("kubeconform -v", shell=True, check=False)  # noqa: S602  # proves process guard refuses shell=True strings
    finally:
        unexpected_loopback_connects.clear()


def test_a_refusal_fails_the_test_through_a_handler_of_every_exception(
    unexpected_loopback_connects: list[str],
) -> None:
    """A scanner adapter that reports any exception as a failed scan cannot hide the refusal."""

    def scan() -> str:
        try:
            subprocess.run(["gitleaks", "version"], check=False)
        except Exception:  # noqa: BLE001
            return "failed scan"
        return "ran"

    try:
        with pytest.raises(pytest.fail.Exception, match="real gitleaks"):
            scan()
    finally:
        unexpected_loopback_connects.clear()


def test_a_test_with_no_live_mark_cannot_start_git(
    unexpected_loopback_connects: list[str],
) -> None:
    """git has no allowance: a start needs `@pytest.mark.live("git")`, also when the code catches the error (#8655)."""

    def start() -> str:
        try:
            subprocess.run(["git", "--version"], check=False)
        except Exception:  # noqa: BLE001
            return "swallowed"
        return "ran"

    try:
        with pytest.raises(pytest.fail.Exception, match="real git"):
            start()
    finally:
        unexpected_loopback_connects.clear()


@pytest.mark.live("git")
def test_a_live_git_test_starts_git_in_a_session_scoped_fixture(session_git_version: str) -> None:
    """The mark is read before the fixtures of the test set up (#8655)."""
    assert session_git_version.startswith("git version")


def test_the_refused_programs_include_gh_and_the_scanners_a_review_runs() -> None:
    """gh, and Semgrep, Gitleaks and Bandit among the registry's scanners, are refused."""
    named = {CONST_GH_CLI, BIN_SEMGREP, BIN_GITLEAKS, BIN_BANDIT}

    assert named - refused_programs() == set()


@pytest.mark.parametrize("program", sorted(refused_programs()))
def test_each_refused_program_is_found_on_the_floor_path(
    program: str, tmp_path_factory: pytest.TempPathFactory
) -> None:
    """Each refused program resolves to the floor stand-in directory on every host (#4439)."""
    expected = tmp_path_factory.getbasetemp() / REFUSED_STAND_IN_DIRNAME / program
    found = shutil.which(program)

    assert found is not None
    assert Path(found) == expected
