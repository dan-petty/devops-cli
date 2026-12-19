"""A git call to GitHub has a low-speed limit and 2 retries, and a network failure that stays is
a handled `network` failure (#10637)."""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from devops_cli.core import clock
from devops_cli.exceptions.git import GitNetworkError
from devops_cli.git import network
from devops_cli.roadmap.failure import FailureAction, FailureClass, action_for, failure_class_of
from tests.support.fakes.process import ProcessAnswer

TIMED_OUT = (
    "fatal: unable to access 'https://github.com/example/repo.git/': "
    "Connection timed out after 300000 milliseconds"
)


class _Runner:
    """A `run_subprocess` that gives each call the next scripted answer or raises it."""

    def __init__(self, *answers: ProcessAnswer | BaseException) -> None:
        self.answers = list(answers)
        self.calls: list[list[str]] = []

    def __call__(self, cmd: list[str], **kwargs: object) -> ProcessAnswer:
        self.calls.append(cmd)
        self.timeouts = kwargs.get("timeout")
        answer = self.answers.pop(0)
        if isinstance(answer, BaseException):
            raise answer
        return answer


@pytest.fixture
def waits(monkeypatch: pytest.MonkeyPatch) -> list[float]:
    slept: list[float] = []
    monkeypatch.setattr(clock, "sleep", slept.append)
    return slept


def _use(monkeypatch: pytest.MonkeyPatch, runner: _Runner) -> None:
    monkeypatch.setattr(network, "run_subprocess", runner)


def test_the_call_carries_a_low_speed_limit_and_a_timeout(
    monkeypatch: pytest.MonkeyPatch, waits: list[float]
) -> None:
    runner = _Runner(ProcessAnswer(returncode=0, stdout="ok"))
    _use(monkeypatch, runner)

    proc = network.run_git_network(["git", "-C", "/clone", "fetch", "--prune", "origin"])

    assert (proc.stdout, runner.calls[0]) == (
        "ok",
        [
            "git",
            "-c",
            "http.lowSpeedLimit=1000",
            "-c",
            "http.lowSpeedTime=30",
            "-C",
            "/clone",
            "fetch",
            "--prune",
            "origin",
        ],
    )
    assert runner.timeouts == network.GIT_NETWORK_TIMEOUT_SECONDS


def test_a_transient_failure_is_tried_again_and_a_later_success_is_returned(
    monkeypatch: pytest.MonkeyPatch, waits: list[float]
) -> None:
    runner = _Runner(
        ProcessAnswer(returncode=128, stderr=TIMED_OUT),
        subprocess.TimeoutExpired(["git"], 60),
        ProcessAnswer(returncode=0, stdout="heads"),
    )
    _use(monkeypatch, runner)

    proc = network.run_git_network(["git", "ls-remote", "--heads", "origin"])

    assert (proc.stdout, len(runner.calls), len(waits)) == ("heads", 3, 2)


def test_a_failure_that_stays_after_2_retries_raises_the_network_class(
    monkeypatch: pytest.MonkeyPatch, waits: list[float]
) -> None:
    runner = _Runner(*[ProcessAnswer(returncode=128, stderr=TIMED_OUT)] * 3)
    _use(monkeypatch, runner)

    with pytest.raises(GitNetworkError) as caught:
        network.run_git_network(["git", "ls-remote", "--heads", "origin"], operation="clone")

    assert (len(runner.calls), waits, caught.value.details["class"]) == (3, [2.0, 4.0], "network")
    assert "Connection timed out" in str(caught.value)


@pytest.mark.parametrize(
    "stderr",
    [
        "fatal: unable to access 'https://github.com/x/y.git/': Failed to connect to github.com port 443",
        "fatal: unable to access 'https://github.com/x/y.git/': The requested URL returned error: 503",
        "error: RPC failed; curl 56 Recv failure: Connection reset by peer",
        "fatal: unable to access 'https://github.com/x/y.git/': Could not resolve host: github.com",
    ],
)
def test_the_known_transient_messages_are_retried(
    monkeypatch: pytest.MonkeyPatch, waits: list[float], stderr: str
) -> None:
    runner = _Runner(*[ProcessAnswer(returncode=128, stderr=stderr)] * 3)
    _use(monkeypatch, runner)

    with pytest.raises(GitNetworkError, match="failed on the network"):
        network.run_git_network(["git", "fetch", "origin"])

    assert len(runner.calls) == 3


def test_a_failure_that_is_no_network_failure_is_returned_with_no_retry(
    monkeypatch: pytest.MonkeyPatch, waits: list[float]
) -> None:
    runner = _Runner(ProcessAnswer(returncode=128, stderr="fatal: couldn't find remote ref main"))
    _use(monkeypatch, runner)

    proc = network.run_git_network(["git", "fetch", "origin", "main"])

    assert (proc.returncode, len(runner.calls), waits) == (128, 1, [])


def test_the_network_class_is_handled_and_retried_without_a_wait_of_the_ledger() -> None:
    error = GitNetworkError("timed out", operation="fetch")

    assert (failure_class_of(error), action_for(FailureClass.NETWORK)) == (
        FailureClass.NETWORK,
        FailureAction.RETRY,
    )


def test_the_default_branch_read_of_a_clone_goes_through_the_network_helper(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, waits: list[float]
) -> None:
    from devops_cli.roadmap import run as roadmap_run

    runner = _Runner(*[ProcessAnswer(returncode=128, stderr=TIMED_OUT)] * 3)
    _use(monkeypatch, runner)

    with pytest.raises(GitNetworkError, match="failed on the network"):
        roadmap_run._default_branch(tmp_path)

    assert len(runner.calls) == 3


def test_remote_head_exists_has_the_limits_and_the_retries(
    monkeypatch: pytest.MonkeyPatch, waits: list[float]
) -> None:
    from devops_cli.roadmap import clone_git

    runner = _Runner(ProcessAnswer(returncode=128, stderr=TIMED_OUT), ProcessAnswer(returncode=2))
    _use(monkeypatch, runner)

    assert clone_git.remote_head_exists(Path("/clone"), "main", operation="stage") is False
    assert (len(runner.calls), waits, "http.lowSpeedTime=30" in runner.calls[0]) == (2, [2.0], True)
