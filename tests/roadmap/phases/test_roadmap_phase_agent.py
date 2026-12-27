"""The agent run of the implement and fix-checks Jobs (#8040), with a scripted model over a git
repository. `pre-commit` is faked at the process edge; git runs for real."""

from __future__ import annotations

import errno
import json
import os
import subprocess
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from pathlib import Path
from subprocess import TimeoutExpired
from typing import Any, cast

import pytest
import yaml
from pydantic_ai import Agent, Tool
from pydantic_ai._token_estimate import estimate_context_tokens
from pydantic_ai.capabilities import AbstractCapability, LocalWorkspace
from pydantic_ai.capabilities import Hooks as CapabilityHooks
from pydantic_ai.exceptions import ModelHTTPError, UnexpectedModelBehavior
from pydantic_ai.messages import ModelResponse, TextPart, ToolCallPart, ToolReturnPart
from pydantic_ai.models import Model, ModelRequestContext
from pydantic_ai.models.function import FunctionModel
from pydantic_ai.profiles import ModelProfile
from pydantic_ai.tools import RunContext
from pydantic_ai.workspaces import WorkspaceUnavailableError
from pydantic_ai_harness.coder import Coder

from devops_cli.ai.client.models import AICredentialsError
from devops_cli.ai.models.task_window import TaskWindowModel
from devops_cli.core.process import build_subprocess_env
from devops_cli.exceptions import (
    GitHubUnauthenticatedError,
    GitOperationError,
    SecurityError,
    ServiceStoppingError,
)
from devops_cli.roadmap.failure import FailureClass, FailureEvidence, classify_failure
from devops_cli.roadmap.job_result import job_lines_to_stderr
from devops_cli.roadmap.phases.agent import (
    AgentReport,
    AgentRequest,
    _build_agent,
    _ToolLog,
    environment,
    run_agent,
)
from tests.support.fakes.clock import ClockFake
from tests.support.fakes.otlp import FakeCollector
from tests.support.fakes.process import ProcessAnswer, ProcessCall, ProcessFake
from tests.support.git_calls import git, git_for_real
from tests.support.model_script import Hang, ModelScript, say, tool_call, tool_calls
from tests.support.paths import REPO_ROOT

pytestmark = pytest.mark.live("git")

WINDOW = 128_000
RUNNER_CRONJOB = REPO_ROOT / "k8s/devops/runner-sizes/base/cronjob-runner.yaml"
TRUSTED_CONFIG = "repos:\n  - repo: local\n    hooks: []\n"
MAKEFILE = "install:\nlint:\ntest:\nbuild:\n"
SECRET = "ghp_" + "a" * 36
# Variables that the process of a Job can hold, each with a value that no other text holds.
HELD_BY_THE_JOB = {
    "GH_TOKEN": "gh-token-of-the-job",
    "GITHUB_TOKEN": "github-token-of-the-job",
    "DEVOPS_CLI_GITHUB_APP_PRIVATE_KEY": "app-key-of-the-job",
    "DEVOPS_CLI_AI_API_KEY": "model-key-of-the-job",
    "ANTHROPIC_API_KEY": "provider-key-of-the-job",
    "VARIABLE_OF_THE_JOB": "plain-value-of-the-job",
}


def _commit(repo: Path, name: str, text: str = "text\n") -> Callable[[], None]:
    """What the shell of the agent does: write a file and commit it."""

    def effect() -> None:
        (repo / name).write_text(text, encoding="utf-8")
        git(repo, "add", name)
        git(repo, "commit", "-q", "-m", f"feat: add {name}")

    return effect


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    """A checkout on an issue branch. `origin/main` holds a hook configuration and a Makefile."""
    checkout = tmp_path / "checkout"
    checkout.mkdir()
    git(checkout, "init", "-q", "-b", "main")
    git(checkout, "config", "user.email", "bot@example.com")
    git(checkout, "config", "user.name", "Bot")
    (checkout / ".pre-commit-config.yaml").write_text(TRUSTED_CONFIG, encoding="utf-8")
    (checkout / "Makefile").write_text(MAKEFILE, encoding="utf-8")
    git(checkout, "add", "-A")
    git(checkout, "commit", "-q", "-m", "chore: start")
    git(checkout, "update-ref", "refs/remotes/origin/main", "HEAD")
    git(checkout, "switch", "-q", "-c", "feat/1-sample")
    return checkout


class Hooks:
    """The fake `pre-commit`: it records each call, the variables that the child gets and the
    configuration that a run read, and fails the runs whose numbers `failing` names with
    `output`."""

    def __init__(
        self,
        process_fake: ProcessFake,
        failing: tuple[int, ...] = (),
        output: str = "hook says no\n",
        passing_output: str = "",
    ) -> None:
        self.calls: list[list[str]] = []
        self.environments: list[dict[str, str]] = []
        self.output = output
        self.passing_output = passing_output
        self.configs: list[str] = []
        self.failing = failing
        process_fake.answer("git", ProcessAnswer(side_effect=git_for_real))
        process_fake.answer("pre-commit", ProcessAnswer(side_effect=self._answer))

    def _answer(self, call: ProcessCall) -> subprocess.CompletedProcess[str]:
        argv = list(call.argv)
        self.calls.append(argv[1:])
        self.environments.append(
            build_subprocess_env(
                call.env,
                isolate_env=call.isolate_env,
                extra_allowed_keys=call.extra_allowed_env or None,
            )
        )
        code = 0
        if argv[1] == "run":
            config = Path(argv[argv.index("--config") + 1])
            self.configs.append(config.read_text(encoding="utf-8"))
            code = 1 if len(self.configs) in self.failing else 0
        return subprocess.CompletedProcess(
            argv, code, stdout=self.output if code else self.passing_output
        )

    def stages(self) -> list[str]:
        return [c[c.index("--hook-stage") + 1] for c in self.calls if c[0] == "run"]


def _run(
    script: ModelScript, repo: Path, *, install_hooks: bool = True, row: str = "implement"
) -> AgentReport:
    request = AgentRequest(
        checkout=repo,
        base="origin/main",
        default_ref="origin/main",
        task="Add the sample.",
        row=row,
        install_hooks=install_hooks,
    )
    return run_agent(script.model(), request, window=WINDOW)


def _prompts(script: ModelScript) -> str:
    """The text of the user prompts that the model saw in its last request."""
    return "\n".join(
        str(part.content)
        for message in script.seen[-1]
        for part in getattr(message, "parts", ())
        if type(part).__name__ == "UserPromptPart"
    )


def test_the_trusted_hooks_of_both_stages_check_the_committed_work(
    repo: Path, process_fake: ProcessFake, capsys: pytest.CaptureFixture[str]
) -> None:
    hooks = Hooks(process_fake)

    def commit_the_note() -> None:
        git(repo, "add", "note.txt")
        git(repo, "commit", "-q", "-m", "docs: add the note")

    # The first turn turns every hook off on the branch and leaves a file with no commit, so a
    # follow-up turn of the same conversation asks for the commit.
    script = ModelScript(
        tool_call("write_file", path="note.txt", content="a note\n"),
        say("Done."),
        say("Committed."),
        effects={1: _commit(repo, ".pre-commit-config.yaml", "repos: []\n"), 3: commit_the_note},
    )

    report = _run(script, repo)

    output = capsys.readouterr()
    observed: dict[str, Any] = {
        "reason": report.reason,
        "added": report.added,
        "committed": git(repo, "status", "--porcelain"),
        "install": hooks.calls[0],
        "stages": hooks.stages(),
        "trusted": {config.strip() for config in hooks.configs},
        "range": hooks.calls[-1][-4:],
        "progress": "agent call 1: write_file ok" in output.out + output.err,
    }
    assert observed == {
        "reason": "",
        "added": True,
        "committed": "",
        "install": ["install", "--install-hooks"],
        "stages": ["pre-commit", "pre-push"],
        "trusted": {TRUSTED_CONFIG.strip()},
        "range": ["--from-ref", "origin/main", "--to-ref", "HEAD"],
        "progress": True,
    }
    assert "note.txt" in _prompts(script)


def test_a_failed_hook_goes_back_to_the_same_conversation(
    repo: Path, process_fake: ProcessFake
) -> None:
    hooks = Hooks(process_fake, failing=(1,))
    script = ModelScript(
        say("Done."), say("Fixed."), effects={1: _commit(repo, "a"), 2: _commit(repo, "b")}
    )

    report = _run(script, repo)

    assert (report.reason, report.repair_rounds, len(script.seen)) == ("", 1, 2)
    assert "Add the sample." in _prompts(script)
    assert "hook says no" in _prompts(script)
    assert hooks.stages() == ["pre-commit", "pre-commit", "pre-push"]


def _failed_block(hook: str, code: int = 1, output: str = "") -> str:
    """One failed block of a pre-commit run, as pre-commit prints it."""
    lines = [
        f"{hook}.............................................................Failed",
        f"- hook id: {hook}",
        f"- exit code: {code}",
        "",
    ]
    if output:
        lines.append(output)
    return "\n".join(lines) + "\n"


_FAILED_HOOK_CASES = [
    pytest.param(
        "hook-pass..............................................................Passed\n"
        + _failed_block("hook-first", 1)
        + _failed_block("hook-second", 2),
        ": hook-first [1], hook-second [2]",
        id="two failed hooks and one passed hook",
    ),
    pytest.param(
        _failed_block("hook-first", 1, output="x" * 3500) + _failed_block("hook-second", 2),
        ": hook-first [1], hook-second [2]",
        id="the first failed hook prints more than 3000 characters",
    ),
    pytest.param(
        "hook-modified.....................................................Failed\n"
        "- hook id: hook-modified\n"
        "- files were modified by this hook\n"
        "\n"
        "- exit code: 2\n",
        ": hook-modified [files modified]",
        id="a hook that only changed files",
    ),
    pytest.param(
        "hook-first.......................................................Failed\n"
        "- hook id: hook-first\n"
        "- exit code: 1\n"
        "\n"
        "- hook id: hook-output\n"
        "- exit code: 7\n",
        ": hook-first [1]",
        id="hook output that looks like metadata",
    ),
    pytest.param(
        "mypy[strict].....................................................Failed\n"
        "- hook id: mypy[strict]\n"
        "- duration: 0s\n"
        "- exit code: -9\n",
        ": mypy[strict] [-9]",
        id="a hook with a duration line and a signal exit code",
    ),
    pytest.param(
        "hook-first.......................................................Failed\n"
        "- hook id: hook-first\n"
        "- duration: 0s\n"
        "\n"
        "some text with no code line\n",
        "",
        id="no complete failed block",
    ),
]


@pytest.mark.parametrize(("output", "hooks"), _FAILED_HOOK_CASES)
def test_a_failed_hook_line_names_each_failed_hook(
    repo: Path,
    process_fake: ProcessFake,
    capsys: pytest.CaptureFixture[str],
    output: str,
    hooks: str,
) -> None:
    Hooks(process_fake, failing=(1,), output=output)
    script = ModelScript(
        say("Done."),
        say("Fixed."),
        effects={1: _commit(repo, "a"), 2: _commit(repo, "b")},
    )

    _run(script, repo)

    captured = capsys.readouterr()
    failed = [
        line
        for line in (captured.out + captured.err).splitlines()
        if line.startswith("agent: the hooks of the stage pre-commit exited 1")
    ]
    assert failed == [f"agent: the hooks of the stage pre-commit exited 1{hooks}"]
    request = _prompts(script)
    full = output.strip()
    cut = full[-3000:]
    assert request.endswith(cut)
    if len(full) > len(cut):
        assert full[: len(full) - len(cut)] not in request


def test_a_passing_hook_line_names_no_hook(
    repo: Path, process_fake: ProcessFake, capsys: pytest.CaptureFixture[str]
) -> None:
    failing = _failed_block("hook-first", 1) + _failed_block("hook-second", 2)
    Hooks(process_fake, passing_output=failing)
    script = ModelScript(say("Done."), effects={1: _commit(repo, "a")})

    report = _run(script, repo)

    assert report.reason == ""
    captured = capsys.readouterr()
    lines = [
        line
        for line in (captured.out + captured.err).splitlines()
        if line.startswith("agent: the hooks of the stage")
    ]
    assert lines == [
        "agent: the hooks of the stage pre-commit exited 0",
        "agent: the hooks of the stage pre-push exited 0",
    ]


@pytest.mark.parametrize(
    ("hook", "expected"),
    [
        ("check-merge-conflict", FailureClass.LINT),
        ("mypy", FailureClass.TYPES),
    ],
)
def test_a_failed_hook_line_keeps_the_class_of_the_stop(
    repo: Path,
    process_fake: ProcessFake,
    capsys: pytest.CaptureFixture[str],
    hook: str,
    expected: FailureClass,
) -> None:
    Hooks(process_fake, failing=(1,), output=_failed_block(hook, 1))
    script = ModelScript(
        say("Done."),
        say("Fixed."),
        effects={1: _commit(repo, "a"), 2: _commit(repo, "b")},
    )

    _run(script, repo)

    captured = capsys.readouterr()
    failed = [
        line
        for line in (captured.out + captured.err).splitlines()
        if line.startswith("agent: the hooks of the stage pre-commit exited 1")
    ]
    assert len(failed) == 1
    log = failed[0]
    assert f"exited 1: {hook} [1]" in log
    assert classify_failure(FailureEvidence(text=log, exit_status=1)) == expected


def test_the_repair_request_states_the_two_facts_of_the_gate(
    repo: Path, process_fake: ProcessFake
) -> None:
    Hooks(process_fake, failing=(1,))
    script = ModelScript(
        say("Done."),
        say("Fixed."),
        effects={1: _commit(repo, "a"), 2: _commit(repo, "b")},
    )

    _run(script, repo)

    request = _prompts(script)
    assert "reads `.pre-commit-config.yaml` from the default branch" in request
    assert "does not repair the failure, unless a hook reports an error in that file" in request
    assert (
        "`git reset --hard` runs before the hooks and does not remove an untracked file" in request
    )
    assert "`root-untracked-files`" in request
    assert "commit the file if it belongs to the task, else remove it from the checkout" in request


def test_the_run_stops_when_the_repair_rounds_are_spent(
    repo: Path, process_fake: ProcessFake, config: Callable[..., Path]
) -> None:
    config({"roadmap": {"implement": {"repair_rounds": 1}}})
    Hooks(process_fake, failing=(1, 2))
    script = ModelScript(say("Done."), effects={1: _commit(repo, "a")})

    report = _run(script, repo)

    assert (report.check, report.failure, report.repair_rounds, len(script.seen)) == (
        "pre-commit pre-commit",
        FailureClass.LINT,
        1,
        2,
    )
    assert "hook says no" in report.log
    assert report.limit == "repair_rounds"


@pytest.mark.parametrize(
    ("setting", "script"),
    [
        ("max_requests", ModelScript(tool_call("read_file", path="a"), say("Done."))),
        (
            "max_tool_calls",
            ModelScript(
                tool_calls(("read_file", {"path": "a"}), ("read_file", {"path": "b"})),
                say("Done."),
            ),
        ),
    ],
)
def test_a_run_names_the_usage_limit_that_stopped_it(
    repo: Path,
    process_fake: ProcessFake,
    config: Callable[..., Path],
    setting: str,
    script: ModelScript,
) -> None:
    """The record of the run of a Job holds the name of the limit (#4589)."""
    config({"roadmap": {"implement": {setting: 1}}})
    Hooks(process_fake)

    report = _run(script, repo)

    assert (report.failure, report.limit) == (FailureClass.LIMIT_REACHED, setting)


def _no_command_starts(monkeypatch: pytest.MonkeyPatch) -> Callable[[], None]:
    """An effect that makes each start of a command run past the grace period of the workspace, as
    on a host under load: the real workspace of pydantic-ai then raises a plain `TimeoutError`."""
    from pydantic_ai.workspaces import _host

    return lambda: monkeypatch.setattr(_host, "_SPAWN_GRACE", 0.0)


@pytest.mark.parametrize("row", ["implement", "fix_checks"])
@pytest.mark.parametrize(
    ("tool", "args"), [("shell", {"command": "ls"}), ("grep", {"pattern": "install"})]
)
def test_a_command_that_does_not_start_in_time_is_a_failed_call_and_the_run_goes_on(
    repo: Path,
    process_fake: ProcessFake,
    monkeypatch: pytest.MonkeyPatch,
    tool: str,
    args: dict[str, Any],
    row: str,
) -> None:
    """The model reads the timeout of the workspace as a failed call, and works on (#11240)."""
    Hooks(process_fake)
    script = ModelScript(
        tool_call(tool, **args),
        say("Done."),
        effects={1: _no_command_starts(monkeypatch), 2: _commit(repo, "a")},
    )

    report = _run(script, repo, row=row)

    [answer] = [
        part
        for message in script.seen[-1]
        for part in message.parts
        if isinstance(part, ToolReturnPart)
    ]
    assert (report.reason, report.added, answer.outcome) == ("", True, "failed")
    assert "did not answer in time" in str(answer.content)
    assert (report.tools.calls, report.tools.top, report.tools.error_class) == (1, tool, "timeout")


def test_commands_that_never_start_end_the_run_at_its_limit(
    repo: Path,
    process_fake: ProcessFake,
    config: Callable[..., Path],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A failed call counts toward the limits of the run, so a workspace that never answers ends
    the run with a result and a class (#11240)."""
    config({"roadmap": {"implement": {"max_requests": 3}}})
    Hooks(process_fake)
    script = ModelScript(
        tool_call("shell", command="ls"), effects={1: _no_command_starts(monkeypatch)}
    )

    report = _run(script, repo)

    assert (report.failure, report.limit) == (FailureClass.LIMIT_REACHED, "max_requests")


@pytest.mark.parametrize(
    "error",
    [
        pytest.param(OSError(errno.EMFILE, "Too many open files"), id="os"),
        pytest.param(BlockingIOError(errno.EAGAIN, "Resource temporarily unavailable"), id="start"),
        pytest.param(WorkspaceUnavailableError("the workspace is gone"), id="workspace"),
    ],
)
def test_an_error_of_the_workspace_ends_the_run_with_a_reason_and_a_class(
    repo: Path, process_fake: ProcessFake, monkeypatch: pytest.MonkeyPatch, error: Exception
) -> None:
    """The run cannot go on without its workspace, and its caller gets a report to publish and
    not an exception that ends the Pod (#11240)."""
    from pydantic_ai.workspaces import LocalWorkspaceBackend

    async def broken(*_args: Any, **_kwargs: Any) -> None:
        raise error

    monkeypatch.setattr(LocalWorkspaceBackend, "run", broken)
    Hooks(process_fake)
    script = ModelScript(tool_call("shell", command="ls"), say("Done."))

    report = _run(script, repo)

    assert (report.failure, len(script.seen)) == (FailureClass.CI_INFRA, 1)
    assert type(error).__name__ in report.reason


def test_an_unexpected_error_after_a_model_call_returns_a_report_with_its_spend(
    repo: Path, process_fake: ProcessFake
) -> None:
    """A crash after a model call gives a report with the spend of the call, so the run records
    it (#11674)."""
    Hooks(process_fake)
    script = ModelScript(tool_call("read_file", path="a"), RuntimeError("boom"))

    report = _run(script, repo)

    assert (report.failure, report.reason) == (FailureClass.CI_INFRA, "RuntimeError: boom")
    assert report.spend.input_tokens > 0
    assert report.spend.output_tokens > 0


@pytest.mark.parametrize(
    ("error", "failure"),
    [
        pytest.param(RuntimeError("boom"), FailureClass.CI_INFRA, id="unexpected"),
        pytest.param(SecurityError("Command refused"), FailureClass.REFUSED_TOOL, id="refused"),
        pytest.param(TimeoutExpired(["git"], 5), FailureClass.TIMEOUT, id="timeout"),
        pytest.param(
            GitOperationError("Connection reset by peer"), FailureClass.PROVIDER, id="message"
        ),
    ],
)
def test_the_report_of_a_crash_names_the_error_and_keeps_its_class(
    repo: Path, process_fake: ProcessFake, error: Exception, failure: FailureClass
) -> None:
    """The class of a crash after a model call is the class that the stop of the same error had
    before the run recorded its spend (#11674)."""
    Hooks(process_fake)

    report = _run(ModelScript(tool_call("read_file", path="a"), error), repo)

    assert (report.failure, report.error) == (failure, type(error).__name__)


@pytest.mark.parametrize(
    ("error", "logged"),
    [
        pytest.param(RuntimeError("boom"), [("ERROR", "RuntimeError")], id="unexpected"),
        pytest.param(GitOperationError("no such ref"), [], id="handled"),
        pytest.param(TimeoutExpired(["git"], 5), [], id="timeout"),
    ],
)
def test_only_an_unexpected_crash_logs_its_traceback(
    repo: Path,
    process_fake: ProcessFake,
    caplog: pytest.LogCaptureFixture,
    error: Exception,
    logged: list[tuple[str, str]],
) -> None:
    """The run returns a report, so no other code logs the traceback of the fault (#11674)."""
    Hooks(process_fake)

    _run(ModelScript(tool_call("read_file", path="a"), error), repo)

    traced = [
        (record.levelname, record.exc_info[0].__name__)
        for record in caplog.records
        if record.exc_info and record.exc_info[0]
    ]
    assert traced == logged


def test_an_unexpected_crash_writes_its_masked_traceback_to_the_log_of_the_pod(
    repo: Path, process_fake: ProcessFake, capsys: pytest.CaptureFixture[str]
) -> None:
    """The log of the pod is where an agent looks for the fault of an ended Job (#9842, #11674)."""
    Hooks(process_fake)
    secret = "ghp_" + "a" * 36
    script = ModelScript(tool_call("read_file", path="a"), RuntimeError(f"boom {secret}"))

    with job_lines_to_stderr():
        _run(script, repo)

    (record,) = [
        line
        for line in map(json.loads, capsys.readouterr().err.splitlines())
        if line["logger"] == "devops_cli.roadmap.phases.agent"
    ]
    assert record["level"] == "ERROR"
    assert record["exception"].startswith("Traceback (most recent call last)")
    assert "RuntimeError: boom" in record["exception"]
    assert secret not in record["exception"]


def test_an_unexpected_error_before_the_first_model_call_raises(
    repo: Path, process_fake: ProcessFake
) -> None:
    """A crash before the first model call gives no spend to record (#11674)."""
    Hooks(process_fake)
    script = ModelScript(RuntimeError("boom"))

    with pytest.raises(RuntimeError, match="boom"):
        _run(script, repo)


@pytest.mark.parametrize(
    ("error", "raised"),
    [
        pytest.param(ModelHTTPError(401, "example-model", {}), AICredentialsError, id="key"),
        pytest.param(
            GitHubUnauthenticatedError("no login"), GitHubUnauthenticatedError, id="login"
        ),
        pytest.param(ServiceStoppingError("stop"), ServiceStoppingError, id="service-stop"),
    ],
)
def test_a_refused_key_and_a_stop_after_a_model_call_raise(
    repo: Path, process_fake: ProcessFake, error: Exception, raised: type[Exception]
) -> None:
    """These errors say nothing about the work on the item, so the run still raises them and
    writes no report (#11674)."""
    Hooks(process_fake)

    with pytest.raises(raised) as caught:
        _run(ModelScript(tool_call("read_file", path="a"), error), repo)

    assert type(caught.value) is raised


def test_the_agent_allows_six_hook_repair_rounds(
    repo: Path, process_fake: ProcessFake, config: Callable[..., Path]
) -> None:
    """The agent reads its hook-repair rounds from its own setting, and the soft cap of the step
    fix-checks takes no round from it (#9492)."""
    config({"roadmap": {"implement": {"repair_rounds": 6}, "fix_checks": {"soft_cap_rounds": 2}}})
    Hooks(process_fake, failing=(1, 2, 3, 4, 5, 6, 7))
    script = ModelScript(
        say("Done."),
        effects={turn: _commit(repo, name) for turn, name in enumerate("abcdefg", start=1)},
    )

    report = _run(script, repo)

    assert (report.repair_rounds, len(script.seen), report.failure) == (6, 7, FailureClass.LINT)


def test_a_run_with_no_commit_stops_with_the_last_message(
    repo: Path, process_fake: ProcessFake
) -> None:
    hooks = Hooks(process_fake)

    report = _run(ModelScript(say("The premise is false.")), repo)

    assert (report.added, report.last_message, hooks.stages()) == (
        False,
        "The premise is false.",
        [],
    )
    assert report.reason


def test_a_run_reports_the_model_and_the_cost_of_its_requests(
    repo: Path, process_fake: ProcessFake
) -> None:
    """The report holds the cost of the run, from the same tally as the refine line (#9645)."""
    Hooks(process_fake)

    report = _run(ModelScript(say("The premise is false.")), repo)

    assert report.tools.models == 1
    assert report.tools.model
    assert report.tools.cost_usd_micros is not None
    assert report.tools.cost_usd_micros >= 0


def test_a_process_with_a_credential_installs_no_git_hook(
    repo: Path, process_fake: ProcessFake
) -> None:
    hooks = Hooks(process_fake)

    _run(ModelScript(say("Done."), effects={1: _commit(repo, "a")}), repo, install_hooks=False)

    assert [call[0] for call in hooks.calls] == ["run", "run"]


def test_a_repository_without_hooks_or_make_targets_warns_and_goes_on(
    repo: Path, process_fake: ProcessFake
) -> None:
    git(repo, "switch", "-q", "main")
    git(repo, "rm", "-q", ".pre-commit-config.yaml")
    (repo / "Makefile").write_text("test:\n", encoding="utf-8")
    git(repo, "commit", "-q", "-am", "chore: drop the hooks")
    git(repo, "update-ref", "refs/remotes/origin/main", "HEAD")
    git(repo, "switch", "-q", "-C", "feat/1-sample")
    hooks = Hooks(process_fake)
    script = ModelScript(say("Done."), effects={1: _commit(repo, "a")})

    report = _run(script, repo)

    text = "\n".join(report.warnings)
    assert (report.reason, hooks.calls) == ("", [])
    assert all(word in text for word in (".pre-commit-config.yaml", "install", "lint", "build"))
    assert all(warning in _prompts(script) for warning in report.warnings)


def _tool_returns(script: ModelScript) -> str:
    """The text that the tools gave the model, as its last request holds it."""
    return "\n".join(
        str(part.content)
        for message in script.seen[-1]
        for part in getattr(message, "parts", ())
        if isinstance(part, ToolReturnPart)
    )


@pytest.mark.live("sh", "test")
def test_the_shell_and_the_hooks_get_no_credential_and_no_other_variable_of_the_job(
    repo: Path, process_fake: ProcessFake, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The shell of the agent runs for real: it gets the variables of the run only. A hook gets no
    credential, and no variable that the process runner does not let a child inherit."""
    for name, value in HELD_BY_THE_JOB.items():
        monkeypatch.setenv(name, value)
    monkeypatch.setenv("PYTEST_XDIST_AUTO_NUM_WORKERS", "2")
    hooks = Hooks(process_fake)
    script = ModelScript(
        tool_call("shell", command="env"), say("Done."), effects={2: _commit(repo, "a")}
    )

    report = _run(script, repo)

    shell = _tool_returns(script)
    assert report.reason == ""
    assert "AI_AGENT=devops-implement" in shell
    assert "PYTEST_XDIST_AUTO_NUM_WORKERS=2" in shell
    assert f"HOME={os.environ['HOME']}\n" not in shell
    assert [name for name, value in HELD_BY_THE_JOB.items() if value in shell] == []
    assert hooks.environments
    assert [
        name
        for name, value in HELD_BY_THE_JOB.items()
        for environment in hooks.environments
        if value in environment.values()
    ] == []


def test_a_secret_in_the_output_of_a_hook_reaches_neither_the_report_nor_the_model(
    repo: Path, process_fake: ProcessFake, config: Callable[..., Path]
) -> None:
    config({"roadmap": {"implement": {"repair_rounds": 1}}})
    Hooks(process_fake, failing=(1, 2), output=f"the hook read {SECRET}\n")
    script = ModelScript(say("Done."), effects={1: _commit(repo, "a")})

    report = _run(script, repo)

    sent = _prompts(script)
    assert "the hook read" in report.log
    assert "the hook read" in sent
    assert SECRET not in report.model_dump_json()
    assert SECRET not in sent


@pytest.mark.parametrize(
    "replies",
    [
        (say(f"Stuck on {SECRET}."),),
        (
            ModelResponse(parts=[TextPart(f"I read {SECRET}."), ToolCallPart("shell_of_none", {})]),
            UnexpectedModelBehavior("no reply"),
        ),
        (UnexpectedModelBehavior(f"a reply with {SECRET}"),),
        (ModelHTTPError(500, "example-model", {"error": f"echo of {SECRET}"}),),
    ],
    ids=["last-message", "last-message-of-a-failed-run", "model-behaviour", "model-http-error"],
)
def test_a_secret_of_the_model_reaches_no_text_of_the_report(
    repo: Path,
    process_fake: ProcessFake,
    capsys: pytest.CaptureFixture[str],
    replies: tuple[ModelResponse | Exception, ...],
) -> None:
    Hooks(process_fake)

    report = _run(ModelScript(*replies), repo)

    output = capsys.readouterr()
    assert report.reason
    assert SECRET not in report.model_dump_json()
    assert SECRET not in output.out + output.err


def test_the_job_log_holds_no_argument_of_a_tool_call(
    repo: Path, process_fake: ProcessFake, capsys: pytest.CaptureFixture[str]
) -> None:
    """A tool call logs its number, the tool and the outcome. The model chooses the arguments and
    can invent the name of a tool, so neither puts a secret or a control character in the log."""
    Hooks(process_fake)
    invented = f"tool\x1b[31m\nforged {SECRET}"
    script = ModelScript(
        tool_calls(("read_file", {"path": f"{SECRET}.txt"}), (invented, {})), say("Done.")
    )

    _run(script, repo)

    output = capsys.readouterr()
    log = output.out + output.err
    assert "agent call 1: read_file" in log
    assert SECRET not in log
    assert "\x1b[31m" not in log
    assert [line for line in log.splitlines() if line.startswith("forged")] == []


@pytest.mark.live("sh", "test", "mkdir")
def test_a_usage_error_of_a_devops_command_in_the_shell_reaches_telemetry(
    repo: Path, process_fake: ProcessFake, otlp: FakeCollector
) -> None:
    """The shell of the agent writes a usage error to the ledger under its scratch home, and the
    run forwards it to job telemetry when it ends (#5453)."""
    Hooks(process_fake)
    record = {
        "at": "2026-12-01T00:00:00+00:00",
        "kind": "unknown_command",
        "command_path": "ci",
        "name": "constructz",
        "suggestion": "constructs",
        "hinted": False,
        "caller": "agent",
        "agent_tool": "devops_implement",
        "version": "0.1.0",
    }
    write = (
        'mkdir -p "$HOME/.local/share/devops-cli" && '
        f"printf '%s\\n' '{json.dumps(record)}' > \"$HOME/.local/share/devops-cli/usage-errors.jsonl\""
    )
    script = ModelScript(
        tool_call("shell", command=write), say("Done."), effects={2: _commit(repo, "a")}
    )

    report = _run(script, repo)

    assert report.reason == ""
    assert otlp.points("devops_cli_usage_error_total") == [
        ({"kind": "unknown_command", "command_path": "ci", "caller": "agent"}, 1.0)
    ]


def test_agent_environment_names_no_package_index(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """With the plain values of the `agent` container of the runner CronJob, `uv` of the agent
    reads the index that `uv.lock` names. Another index makes `uv sync` resolve the lock again and
    write its address into `uv.lock`, and an index that does not answer stops it (#11302)."""
    manifest = yaml.safe_load(RUNNER_CRONJOB.read_text(encoding="utf-8"))
    pod = manifest["spec"]["jobTemplate"]["spec"]["template"]["spec"]
    agent = next(held for held in pod["initContainers"] if held["name"] == "agent")
    for variable in agent["env"]:
        if "value" in variable:
            monkeypatch.setenv(variable["name"], variable["value"])

    env = environment(tmp_path / "repo", tmp_path / "home")

    assert [name for name in env if "INDEX" in name or name == "UV_INSECURE_HOST"] == []


def test_the_agent_environment_holds_the_proxy_of_the_pod(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """The pod of the agent reaches a public host only through a proxy, and the shell inherits
    nothing: without these two variables, `uv sync` and `git fetch` of the model fail. The setting
    of devops-cli stays out, as each other setting of the job (#11328)."""
    held = {
        "HTTPS_PROXY": "http://proxy.example.net:3128",
        "NO_PROXY": "localhost,.svc.cluster.local",
    }
    for name, value in held.items():
        monkeypatch.setenv(name, value)
    monkeypatch.setenv("DEVOPS_CLI_EGRESS_PROXY_URL", held["HTTPS_PROXY"])

    env = environment(tmp_path / "repo", tmp_path / "home")

    assert {name: value for name, value in env.items() if "PROXY" in name} == held


def _implement_capability_types() -> set[type[Any]]:
    """The types of the capabilities that the `Coder` of the implement agent contributes."""
    leaves: list[Any] = []
    Coder[None](instructions="Go", autonomy="max", repo_context=True, sub_agents=False).apply(
        leaves.append
    )
    return {type(leaf) for leaf in leaves}


def test_the_implement_agent_lists_the_hooks_after_coder(tmp_path: Path) -> None:
    """The tool call hooks follow `Coder`, so their `after_tool_execute` reads the answer before
    `ToolOutputLimits` cuts it and their wrap reads the answer that the model reads (#9200). A
    hooks capability before `Coder` counts no cut, with no error."""
    agent = _build_agent(
        ModelScript(say("done")).model(),
        tmp_path,
        {"HOME": str(tmp_path / "home")},
        WINDOW,
        _ToolLog(),
        "implement",
    )
    top = list(agent.root_capability.capabilities)

    coder_types = _implement_capability_types()
    hooks_at = next(
        index
        for index, capability in enumerate(top)
        if isinstance(capability, CapabilityHooks) and "wrap_tool_execute" in capability._registry
    )
    assert max(index for index, cap in enumerate(top) if type(cap) in coder_types) < hooks_at


CLEARED = "[tool result cleared]"
CODER_FRACTION = 0.7


@dataclass
class _Measure(AbstractCapability[Any]):
    """Records the size that the compaction threshold measures before each model request. It sits
    after `Coder`, so it reads the history that the request holds before any compaction."""

    sizes: list[int] = field(default_factory=list)

    async def prepare_model_request(
        self, ctx: RunContext[Any], request_context: ModelRequestContext
    ) -> ModelRequestContext:
        self.sizes.append(
            estimate_context_tokens(
                request_context.messages,
                model_request_parameters=request_context.model_request_parameters,
            )
        )
        return request_context


def _probe() -> str:
    """A tool whose result is some thousand tokens."""
    return "word " * 4000


def _cleared_results(request: list[Any]) -> int:
    """How many tool results of the history of one model request hold the placeholder."""
    return sum(
        1
        for message in request
        for part in getattr(message, "parts", ())
        if isinstance(part, ToolReturnPart) and part.content == CLEARED
    )


def _coder_run(
    tmp_path: Path, window: int, model_window: int | None
) -> tuple[_Measure, ModelScript]:
    """Run the `Coder` of the agents of the roadmap, on `window`, through eight calls of a tool.
    The model reports `model_window` as its own window, or none."""
    script = ModelScript(*[tool_call("probe") for _ in range(8)], say("done"))
    profile = ModelProfile(context_window=model_window) if model_window is not None else None
    measure = _Measure()
    coder = Coder[None](instructions="Go", autonomy="max", repo_context=False, sub_agents=False)
    agent = Agent(
        TaskWindowModel(
            FunctionModel(script, stream_function=script.stream, profile=profile), window
        ),
        output_type=str,
        tools=[Tool(_probe, name="probe")],
        capabilities=[
            LocalWorkspace(tmp_path),
            coder,
            measure,
        ],
    )
    agent.run_sync("Go.")
    return measure, script


@pytest.mark.parametrize("model_window", [None, 1_000_000], ids=["unknown-window", "model-window"])
def test_the_context_limit_of_coder_is_a_share_of_the_window_of_the_task(
    tmp_path: Path, model_window: int | None
) -> None:
    """`Coder` clears old tool results at 70% of the window. The agent gives it the window of the
    task, whatever window the model reports, so the history is cut when it is over 70% of the
    window of the task and not before (the same limit as before pydantic-ai-harness 0.81)."""
    wide, _ = _coder_run(tmp_path, window=10_000_000, model_window=model_window)
    first_over = 5
    # The window of the task whose limit sits between the sizes of two requests, and the one whose
    # limit is the size of the request itself: the size must be over the limit to clear.
    just_under = wide.sizes[first_over] - 1
    window_of_task = int(just_under / CODER_FRACTION) + 1
    assert int(window_of_task * CODER_FRACTION) >= wide.sizes[first_over - 1]
    assert int(window_of_task * CODER_FRACTION) < wide.sizes[first_over]

    _, script = _coder_run(tmp_path, window=window_of_task, model_window=model_window)

    cleared = [_cleared_results(request) for request in script.seen]
    assert cleared[:first_over] == [0] * first_over
    assert cleared[first_over] > 0


def test_a_request_at_the_limit_of_the_task_is_not_cut(tmp_path: Path) -> None:
    """The history is cut when its size is over the limit, not when it equals the limit."""
    wide, _ = _coder_run(tmp_path, window=10_000_000, model_window=None)
    at_limit = wide.sizes[5]
    window_of_task = int(at_limit / CODER_FRACTION) + 1
    while int(window_of_task * CODER_FRACTION) > at_limit:
        window_of_task -= 1
    while int(window_of_task * CODER_FRACTION) < at_limit:
        window_of_task += 1
    assert int(window_of_task * CODER_FRACTION) == at_limit

    _, script = _coder_run(tmp_path, window=window_of_task, model_window=None)

    assert _cleared_results(script.seen[5]) == 0
    assert _cleared_results(script.seen[6]) > 0


def test_the_implement_agent_measures_its_history_on_the_window_of_the_task(
    tmp_path: Path,
) -> None:
    """The model of the agent reports the window of the task, whatever window the model has, and the
    agent holds each part of `Coder` as `Coder` made it."""
    script = ModelScript(say("done"))
    agent = _build_agent(
        FunctionModel(
            script,
            stream_function=script.stream,
            profile=ModelProfile(context_window=1_000_000),
        ),
        tmp_path,
        {"HOME": str(tmp_path / "home")},
        150_000,
        _ToolLog(),
        "implement",
    )
    leaves: list[Any] = []
    agent.root_capability.apply(leaves.append)

    assert cast("Model", agent.model).context_window == 150_000
    assert _implement_capability_types() <= {type(leaf) for leaf in leaves}


@pytest.mark.parametrize("refused", [(), (2,)], ids=["answered", "rate-limited"])
def test_implement_agent_runs_a_tool_turn_on_the_gateway_model(
    repo: Path,
    tmp_path: Path,
    web: Any,
    clock: ClockFake,
    monkeypatch: pytest.MonkeyPatch,
    refused: tuple[int, ...],
) -> None:
    """The implement agent completes a tool call and reply through `_Conversation.turn` on the
    gateway model with full `Coder` capabilities (#9853). An HTTP 429 of the request limit after
    the tool call makes the run wait, and its work stays (#11247)."""
    import httpx2
    from pydantic_ai import UsageLimits

    from devops_cli.ai import pydantic_ai_bridge
    from devops_cli.ai.client.factory import get_task_model
    from devops_cli.config.settings import Settings
    from devops_cli.roadmap.phases.agent import _Conversation
    from tests.support.llm_stream_fakes import as_requested

    (repo / "note.txt").write_text("hello\n", encoding="utf-8")
    monkeypatch.setattr(pydantic_ai_bridge, "get_ai_api_key", lambda _settings: "sk-test")
    settings = Settings()
    settings.ai.provider = "gateway"
    settings.ai.gateway_url = "http://example.com:4000/v1"

    replies = [
        {
            "id": "chatcmpl-1",
            "model": "devops-coder",
            "choices": [
                {
                    "index": 0,
                    "message": {
                        "role": "assistant",
                        "content": None,
                        "tool_calls": [
                            {
                                "id": "call_1",
                                "type": "function",
                                "function": {
                                    "name": "read_file",
                                    "arguments": json.dumps({"path": "note.txt"}),
                                },
                            }
                        ],
                    },
                    "finish_reason": "tool_calls",
                }
            ],
            "usage": {"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15},
        },
        {
            "id": "chatcmpl-2",
            "model": "devops-coder",
            "choices": [
                {
                    "index": 0,
                    "message": {"role": "assistant", "content": "done"},
                    "finish_reason": "stop",
                }
            ],
            "usage": {"prompt_tokens": 20, "completion_tokens": 2, "total_tokens": 22},
        },
    ]
    calls: list[httpx2.Request] = []
    bodies = iter(replies)

    def serve(request: httpx2.Request) -> httpx2.Response | None:
        if not request.url.path.endswith("/chat/completions"):
            return None
        calls.append(request)
        if len(calls) in refused:
            error = {"error": {"message": "Limit type: requests. Current limit: 120"}}
            return httpx2.Response(429, headers={"retry-after": "60"}, json=error)
        return as_requested(request, httpx2.Response(200, json=next(bodies)))

    web.serve(serve)

    model = get_task_model("implement", settings=settings)
    home = tmp_path / "home"
    home.mkdir()
    agent = _build_agent(model, repo, environment(repo, home), WINDOW, _ToolLog(), "implement")
    conversation = _Conversation(agent, model, "implement", UsageLimits(request_limit=5))

    with Agent.using_sleep(clock.sleep_async):
        turn = conversation.turn("Read note.txt and reply done.")

    assert (turn.reason, turn.last_message, len(calls)) == ("", "done", 2 + len(refused))
    assert clock.waits == [60.0] * len(refused)


def test_alternatives_agent_phase_refuses_app_key_and_github_token(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The alternatives `agent` phase stops before its model call when the GitHub App private key
    or a GitHub token is in its environment, and names the credential variable (#5506)."""
    from devops_cli.exceptions.roadmap import RoadmapAlternativesError
    from devops_cli.roadmap.alternatives_phases import agent_alternatives

    monkeypatch.setenv("DEVOPS_CLI_SERVICE_GITHUB_APP_PRIVATE_KEY", "fake-key")
    monkeypatch.setenv("GH_TOKEN", "ghs_fake")

    called = False

    def _boom(*_args: Any, **_kwargs: Any) -> Any:
        nonlocal called
        called = True
        raise AssertionError("Model must not be called")

    with pytest.raises(
        RoadmapAlternativesError,
        match=r"DEVOPS_CLI_SERVICE_GITHUB_APP_PRIVATE_KEY.*GH_TOKEN",
    ):
        agent_alternatives(work_dir=tmp_path / "run", investigator=_boom)

    assert called is False


def test_alternatives_agent_phase_writes_typed_result_and_makes_no_github_request(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    config: Callable[..., Any],
    web: Any,
    keyring_store: Any,
) -> None:
    """The alternatives `agent` phase reads `work/input.json`, runs with no GitHub store or
    credential, writes a typed `AlternativesReply` result to `out/result.json`, and makes no
    GitHub request (#5506)."""
    from datetime import UTC, datetime

    from devops_cli.config.constants import CONST_ROADMAP_PHASE_INPUT_FILE
    from devops_cli.config.defaults import DEFAULT_FIRECRAWL_SEARCH_URL
    from devops_cli.roadmap.alternatives import AlternativesReply, Verdict
    from devops_cli.roadmap.alternatives_phases import (
        ALTERNATIVES_RESULT_FILE,
        AlternativesAgentResult,
        AlternativesInput,
        agent_alternatives,
    )
    from devops_cli.roadmap.phases.files import RunFolders
    from tests.support.scripted_model import Script, call

    for name in (
        "DEVOPS_CLI_SERVICE_GITHUB_APP_PRIVATE_KEY",
        "GH_TOKEN",
        "GITHUB_TOKEN",
        "DEVOPS_CLI_FIRECRAWL_API_KEY",
        "FIRECRAWL_API_KEY",
    ):
        monkeypatch.delenv(name, raising=False)
    config(search={"providers": ["firecrawl"]}, firecrawl={"api_key": "fc-test"})
    url = "https://github.com/example/scanner"
    web.content(
        DEFAULT_FIRECRAWL_SEARCH_URL,
        json.dumps(
            {
                "success": True,
                "data": {"web": [{"title": "Scanner", "url": url, "description": "Scanner"}]},
            }
        ).encode(),
    )

    work_dir = tmp_path / "run"
    folders = RunFolders(work_dir).make()
    (folders.work / CONST_ROADMAP_PHASE_INPUT_FILE).write_text(
        AlternativesInput(
            repo="example/roadmap",
            item=7,
            title="feat(cli): scan directories",
            body="Scan a directory.",
            prompt="Check alternatives.",
            request="Check item #7.",
            fetch=False,
        ).model_dump_json(),
        encoding="utf-8",
    )

    reply = AlternativesReply(
        verdict=Verdict.COVERS,
        reason="Scanner covers directory scans.",
        tool_url=url,
        tool_name="scanner",
        covers=["Scans directories"],
        lacks=[],
        sources=[url],
    )
    model = Script(call("search_web", query="directory scanner"), reply).model()

    report = agent_alternatives(
        work_dir=work_dir,
        investigator=model,
        now=datetime(2026, 12, 14, 12, 0, tzinfo=UTC),
    )

    assert report.status == "ok"
    result_path = folders.out / ALTERNATIVES_RESULT_FILE
    assert result_path.is_file()
    written = AlternativesAgentResult.model_validate_json(result_path.read_text(encoding="utf-8"))
    assert written.status == "ok"
    assert written.reply == reply
    from urllib.parse import urlparse

    assert not any(
        urlparse(str(req.url)).hostname == "api.github.com" for req in getattr(web, "requests", ())
    )


def test_alternatives_agent_phase_handles_skip_and_client_error(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    config: Callable[..., Any],
    keyring_store: Any,
) -> None:
    """When `work/input.json` is absent, `agent_alternatives` returns `skipped`; when the model
    raises `AIClientError`, it writes a `failed` result file (#5506)."""
    from datetime import UTC, datetime

    from devops_cli.ai.client.models import AIClientError
    from devops_cli.config.constants import CONST_ROADMAP_PHASE_INPUT_FILE
    from devops_cli.roadmap.alternatives_phases import (
        ALTERNATIVES_RESULT_FILE,
        AlternativesAgentResult,
        AlternativesInput,
        agent_alternatives,
    )
    from devops_cli.roadmap.phases.files import RunFolders
    from tests.support.scripted_model import Script

    for name in ("DEVOPS_CLI_SERVICE_GITHUB_APP_PRIVATE_KEY", "GH_TOKEN", "GITHUB_TOKEN"):
        monkeypatch.delenv(name, raising=False)

    empty_dir = tmp_path / "empty"
    RunFolders(empty_dir).make()
    skipped = agent_alternatives(work_dir=empty_dir)
    assert skipped.status == "skipped"
    assert skipped.to_json()

    err_dir = tmp_path / "err"
    folders = RunFolders(err_dir).make()
    (folders.work / CONST_ROADMAP_PHASE_INPUT_FILE).write_text(
        AlternativesInput(
            repo="example/roadmap",
            item=8,
            title="feat(cli): failing run",
            body="Body.",
            prompt="Check.",
            request="Check item #8.",
            fetch=False,
        ).model_dump_json(),
        encoding="utf-8",
    )
    boom_model = Script(AIClientError("provider down")).model()
    failed = agent_alternatives(
        work_dir=err_dir,
        investigator=boom_model,
        now=datetime(2026, 12, 14, 12, 0, tzinfo=UTC),
    )
    assert failed.status == "failed"
    written = AlternativesAgentResult.model_validate_json(
        (folders.out / ALTERNATIVES_RESULT_FILE).read_text(encoding="utf-8")
    )
    assert written.status == "failed"
    assert written.error_class == "AIClientError"


def test_run_agent_past_ends_skips_hook_install_and_model_with_timeout(
    repo: Path, process_fake: ProcessFake
) -> None:
    """When `request.ends` has already passed, `run_agent` runs no hook install and makes no
    model call, returning `FailureClass.TIMEOUT` (#8522)."""
    hooks = Hooks(process_fake)
    script = ModelScript(say("done"))
    base = git(repo, "rev-parse", "HEAD")

    report = run_agent(
        script.model(),
        AgentRequest(
            checkout=repo,
            base=base,
            default_ref="origin/main",
            task="Fix check",
            row="fix_checks",
            install_hooks=True,
            ends=datetime.now(UTC) - timedelta(seconds=1),
        ),
        window=WINDOW,
    )

    assert (report.failure, hooks.calls, script.seen) == (FailureClass.TIMEOUT, [], [])
    assert report.limit == "deadline"


@pytest.mark.usefixtures("clock")
def test_run_agent_hook_install_timeout_by_ends_returns_timeout(
    repo: Path, process_fake: ProcessFake
) -> None:
    """When `pre-commit install` runs past the limit set by `request.ends`, `run_agent` ends
    with `FailureClass.TIMEOUT` (not `CI_INFRA`) (#8522). The wall clock is frozen, so the time
    of the real git commands before the install uses none of the limit (#11320)."""
    seen_timeouts: list[float | None] = []
    process_fake.answer("git", ProcessAnswer(side_effect=git_for_real))

    def _record_and_delay(call: ProcessCall) -> subprocess.CompletedProcess[str]:
        seen_timeouts.append(call.timeout)
        return subprocess.CompletedProcess(call.argv, 0, "", "")

    process_fake.answer("pre-commit", ProcessAnswer(delay=0.5, side_effect=_record_and_delay))
    base = git(repo, "rev-parse", "HEAD")

    report = run_agent(
        ModelScript(say("done")).model(),
        AgentRequest(
            checkout=repo,
            base=base,
            default_ref="origin/main",
            task="Fix check",
            row="fix_checks",
            install_hooks=True,
            ends=datetime.now(UTC) + timedelta(milliseconds=100),
        ),
        window=WINDOW,
    )

    pre_commit_calls = [c for c in process_fake.calls if c.argv and c.argv[0] == "pre-commit"]
    assert [call.timeout for call in pre_commit_calls] == [0.1]
    assert report.failure is FailureClass.TIMEOUT


def test_run_agent_hanging_turn_past_ends_returns_timeout(
    repo: Path, process_fake: ProcessFake
) -> None:
    """A fix-checks turn that hangs past `request.ends` stops via `timeout=` with
    `FailureClass.TIMEOUT` (#8522)."""
    Hooks(process_fake)
    base = git(repo, "rev-parse", "HEAD")

    report = run_agent(
        ModelScript(Hang()).model(),
        AgentRequest(
            checkout=repo,
            base=base,
            default_ref="origin/main",
            task="Fix check",
            row="fix_checks",
            install_hooks=False,
            ends=datetime.now(UTC) + timedelta(milliseconds=150),
        ),
        window=WINDOW,
    )

    assert report.failure is FailureClass.TIMEOUT


def test_run_agent_hook_run_timeout_by_ends_returns_timeout(
    repo: Path, process_fake: ProcessFake
) -> None:
    """A hook run that exceeds the limit set by `request.ends` returns `FailureClass.TIMEOUT`
    rather than classifying as a check failure (#8522)."""
    process_fake.answer("git", ProcessAnswer(side_effect=git_for_real))
    process_fake.answer("pre-commit", ProcessAnswer(delay=20.0))
    base = git(repo, "rev-parse", "HEAD")

    report = run_agent(
        ModelScript(say("done"), effects={1: _commit(repo, "fix.py")}).model(),
        AgentRequest(
            checkout=repo,
            base=base,
            default_ref="origin/main",
            task="Fix check",
            row="fix_checks",
            install_hooks=False,
            ends=datetime.now(UTC) + timedelta(seconds=10),
        ),
        window=WINDOW,
    )

    pre_commit_calls = [c for c in process_fake.calls if c.argv and c.argv[0] == "pre-commit"]
    assert len(pre_commit_calls) == 1
    assert pre_commit_calls[0].timeout is not None
    assert pre_commit_calls[0].timeout <= 10.0
    assert report.failure is FailureClass.TIMEOUT
