"""Unit tests for OpenTofu / Terraform CLI commands (devops tf)."""

from __future__ import annotations

import json
import os
import shutil
from collections.abc import Callable
from pathlib import Path
from signal import SIGINT, raise_signal
from subprocess import TimeoutExpired
from typing import Any

import pytest
import typer
from rich.text import Text
from typer.testing import CliRunner

from devops_cli.commands.tf import (
    _get_cloud_dir,
    _get_default_var_file,
    _resolve_tf_binary,
    app,
)
from devops_cli.config.constants import CONST_TF_AWS_DIR
from devops_cli.config.defaults import (
    DEFAULT_SUBPROCESS_TIMEOUT_SECONDS,
    DEFAULT_TF_INTERRUPT_GRACE_SECONDS,
)
from devops_cli.core.validation import validate_dir
from devops_cli.lang import ERRORS, MESSAGES
from tests.support.fakes.process import ProcessAnswer, ProcessCall, ProcessFake

runner = CliRunner()


@pytest.fixture
def fake_tf_binaries(monkeypatch: pytest.MonkeyPatch) -> None:
    """Make tofu, terraform and tflint appear on PATH."""
    old_which = shutil.which
    monkeypatch.setattr(
        shutil,
        "which",
        lambda cmd: f"/usr/bin/{cmd}" if cmd in ("tofu", "terraform", "tflint") else old_which(cmd),
    )


@pytest.fixture
def nested_worktree(tmp_path: Path, process_fake: ProcessFake) -> tuple[Path, Path]:
    """A checkout and a linked worktree nested under it, built with pure Python."""
    main = tmp_path / "checkout"
    nested = main / ".claude" / "worktrees" / "nested"
    (main / ".git" / "worktrees" / "nested").mkdir(parents=True)
    (main / "pyproject.toml").write_text("[project]\nname = 'test'\n", encoding="utf-8")
    nested.mkdir(parents=True)
    (main / ".git" / "worktrees" / "nested" / "commondir").write_text("../..\n", encoding="utf-8")
    (main / ".git" / "worktrees" / "nested" / "gitdir").write_text(
        f"{nested}/.git\n", encoding="utf-8"
    )
    (nested / ".git").write_text(f"gitdir: {main}/.git/worktrees/nested\n", encoding="utf-8")
    process_fake.answer("tofu", ProcessAnswer(returncode=0))
    process_fake.answer("terraform", ProcessAnswer(returncode=0))
    return main, nested


@pytest.fixture
def temp_tf_dir(tmp_path: Path) -> Path:
    """Create a temporary directory with a dummy main.tf."""
    tf_file = tmp_path / "main.tf"
    tf_file.write_text('terraform { required_version = ">= 1.6.0" }\n')
    return tmp_path


@pytest.mark.parametrize(
    ("available_binary", "expected_binary"),
    [
        pytest.param("tofu", "tofu", id="opentofu-preferred"),
        pytest.param("terraform", "terraform", id="terraform-fallback"),
    ],
)
def test_resolve_tf_binary_precedence(
    available_binary: str, expected_binary: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    def _mock_which(name: str) -> str | None:
        return f"/usr/bin/{name}" if name == available_binary else None

    monkeypatch.setattr(shutil, "which", _mock_which)
    assert _resolve_tf_binary() == expected_binary


def test_resolve_tf_binary_not_found(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(shutil, "which", lambda name: None)
    monkeypatch.delenv("DEVOPS_CLI_DRY_RUN", raising=False)
    with pytest.raises(typer.Exit) as raised:
        _resolve_tf_binary()
    assert raised.value.exit_code == 1


def test_resolve_tf_binary_dry_run(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(shutil, "which", lambda name: None)
    monkeypatch.setenv("DEVOPS_CLI_DRY_RUN", "1")
    assert _resolve_tf_binary() == "tofu"


def test_validate_dir_valid(temp_tf_dir: Path) -> None:
    assert validate_dir(temp_tf_dir) == temp_tf_dir.resolve()


def test_validate_dir_invalid(tmp_path: Path) -> None:
    invalid = tmp_path / "non_existent_dir"
    with pytest.raises(typer.Exit) as raised:
        validate_dir(invalid)
    assert raised.value.exit_code == 1


def test_get_cloud_dir(tmp_path: Path) -> None:
    """Each provider has its example root module in `tf/examples/<provider>`, the infra layout."""
    assert [_get_cloud_dir(provider, tmp_path) for provider in ("aws", "azure", "gcp")] == [
        tmp_path / "tf" / "examples" / provider for provider in ("aws", "azure", "gcp")
    ]

    with pytest.raises(typer.Exit) as raised:
        _get_cloud_dir("unknown", tmp_path)
    assert raised.value.exit_code == 1


def test_get_default_var_file(tmp_path: Path) -> None:
    """The values of an example are `<provider>.tfvars.example` beside its root module."""
    (tmp_path / "tf" / "examples" / "azure").mkdir(parents=True)
    aws_var = tmp_path / "tf" / "examples" / "aws" / "aws.tfvars.example"
    aws_var.parent.mkdir(parents=True)
    aws_var.write_text("aws_region = 'us-west-2'\n")

    assert _get_default_var_file("aws", tmp_path) == aws_var
    assert _get_default_var_file("azure", tmp_path) is None


def test_tf_init_command(
    temp_tf_dir: Path, fake_tf_binaries: None, process_fake: ProcessFake
) -> None:
    result = runner.invoke(app, ["init", "--upgrade", "--reconfigure", str(temp_tf_dir)])
    assert result.exit_code == 0
    assert any(c.argv == ("tofu", "init", "-upgrade", "-reconfigure") for c in process_fake.calls)


TOFU_ERROR = "Error: unable to load in-cluster configuration"


@pytest.mark.parametrize("verb", ["init", "plan"])
def test_a_failed_tofu_child_shows_its_error_lines_and_exit_code(
    verb: str, temp_tf_dir: Path, fake_tf_binaries: None, process_fake: ProcessFake
) -> None:
    """A fake tofu that writes an error line to stderr and exits 1 stops the command with that
    line and exit code 1, not with an unexpected error (#9323)."""
    process_fake.answer(
        "tofu",
        ProcessAnswer(
            returncode=1, stdout="Initializing the backend...\n", stderr=f"{TOFU_ERROR}\n"
        ),
    )

    result = runner.invoke(app, [verb, str(temp_tf_dir)])

    assert result.exit_code == 1, result.output
    assert TOFU_ERROR in result.output
    assert "UNEXPECTED_ERROR" not in result.output


@pytest.mark.parametrize(
    "argv",
    [
        ["init"],
        ["plan"],
        ["validate"],
        ["fmt"],
        ["show"],
        ["state", "list"],
        ["import", "aws_s3_bucket.logs", "logs"],
        ["force-unlock", "lock-id"],
        ["apply", "--auto-approve"],
        ["destroy", "--auto-approve"],
    ],
    ids=lambda argv: " ".join(argv),
)
def test_a_tofu_child_that_succeeds_shows_its_output(
    argv: list[str], temp_tf_dir: Path, fake_tf_binaries: None, process_fake: ProcessFake
) -> None:
    """The command shows what `tofu` wrote: a plan, a state list, a warning. Before, it showed
    its own header and success line only, so the output of a child that exited 0 was lost
    (#9327)."""
    process_fake.answer(
        "tofu", ProcessAnswer(stdout="aws_s3_bucket.logs\n", stderr="Warning: deprecated\n")
    )

    result = runner.invoke(app, [argv[0], str(temp_tf_dir), *argv[1:]])

    assert result.exit_code == 0, result.output
    assert "aws_s3_bucket.logs" in result.output
    assert "Warning: deprecated" in result.output


@pytest.fixture
def infra_checkout(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, fake_tf_binaries: None) -> Path:
    """An infra checkout as the working folder, with an example for `aws` and a saved plan."""
    (tmp_path / ".git").mkdir()
    (tmp_path / CONST_TF_AWS_DIR).mkdir(parents=True)
    (tmp_path / "saved.tfplan").touch()
    monkeypatch.chdir(tmp_path)
    return tmp_path


_ASKING_COMMANDS = [["apply"], ["destroy"], ["deploy-cloud", "--provider", "aws"]]


@pytest.mark.parametrize("argv", _ASKING_COMMANDS, ids=lambda argv: argv[0])
@pytest.mark.parametrize(
    ("terminal", "caller", "expected"),
    [
        (True, "person_caller", (False, None)),
        (False, "person_caller", (True, "")),
        (True, "agent_caller", (True, "")),
    ],
    ids=["tty", "no-tty", "tty-of-an-agent"],
)
def test_a_run_that_asks_for_an_approval_gets_the_terminal_or_an_empty_input(
    terminal: bool,
    caller: str,
    expected: tuple[bool, str | None],
    argv: list[str],
    request: pytest.FixtureRequest,
    infra_checkout: Path,
    monkeypatch: pytest.MonkeyPatch,
    process_fake: ProcessFake,
    cli: Callable[..., Any],
) -> None:
    """On a terminal, the child writes the plan and the question there itself, so the person sees
    them before the answer. With no terminal, and in the pseudo terminal of an agent tool, it reads
    an empty input: it neither waits nor gets an approval, and its output is masked."""
    request.getfixturevalue(caller)
    monkeypatch.setattr(os, "isatty", lambda fd: terminal)

    result = cli("tf", *argv)

    asking = process_fake.calls[-1]
    assert (result.exit_code, asking.capture_output, asking.stdin) == (0, *expected)


@pytest.mark.parametrize(
    "argv",
    [*([*argv, "--auto-approve"] for argv in _ASKING_COMMANDS), ["apply", "--plan-file"]],
    ids=lambda argv: f"{argv[0]} {argv[-1]}",
)
def test_a_run_that_asks_nothing_keeps_its_output_captured_on_a_terminal(
    argv: list[str],
    infra_checkout: Path,
    person_caller: None,
    monkeypatch: pytest.MonkeyPatch,
    process_fake: ProcessFake,
    cli: Callable[..., Any],
) -> None:
    """An approved run has no question, so its error lines still go into the error (#9323)."""
    monkeypatch.setattr(os, "isatty", lambda fd: True)
    value = ["saved.tfplan"] if argv[-1] == "--plan-file" else []

    result = cli("tf", *argv, *value)

    calls = {(call.capture_output, call.stdin) for call in process_fake.calls}
    assert (result.exit_code, calls) == (0, {(True, None)})


def test_a_slow_answer_does_not_use_up_the_time_of_the_apply(
    infra_checkout: Path,
    person_caller: None,
    monkeypatch: pytest.MonkeyPatch,
    process_fake: ProcessFake,
    cli: Callable[..., Any],
) -> None:
    """The limit counts from the start of `tofu`. A person can read a plan for longer than the
    limit of a command that asks nothing, and the stop at a limit cuts off an apply that has begun."""
    monkeypatch.setattr(os, "isatty", lambda fd: True)

    result = cli("tf", "deploy-cloud", "--provider", "aws")

    init, apply = (call.timeout for call in process_fake.calls)
    assert (result.exit_code, init) == (0, DEFAULT_SUBPROCESS_TIMEOUT_SECONDS)
    assert apply >= 24 * 3600


def test_ctrl_c_on_the_terminal_leaves_the_stop_to_tofu(
    infra_checkout: Path,
    person_caller: None,
    monkeypatch: pytest.MonkeyPatch,
    process_fake: ProcessFake,
    cli: Callable[..., Any],
    default_signal_dispositions: None,
) -> None:
    """The terminal sends Ctrl+C to `tofu` too, which then saves its state and frees the lock. The
    command waits for this end, and then stops with the exit code of a Ctrl+C."""
    ended = []

    def interrupted(call: ProcessCall) -> ProcessAnswer:
        raise_signal(SIGINT)
        ended.append(call.argv[1])
        return ProcessAnswer(returncode=1)

    monkeypatch.setattr(os, "isatty", lambda fd: True)
    process_fake.answer("tofu", interrupted)

    result = cli("tf", "apply")

    assert (ended, result.exit_code) == (["apply"], 130)


@pytest.mark.parametrize("terminal", [True, False], ids=["tty", "no-tty"])
@pytest.mark.parametrize(
    "argv",
    [
        ["apply"],
        ["apply", "--auto-approve"],
        ["apply", "--plan-file", "saved.tfplan"],
        ["destroy", "--auto-approve"],
        ["deploy-cloud", "--provider", "aws", "--auto-approve"],
        ["import", ".", "a.b", "id"],
        ["state", ".", "rm", "a.b"],
    ],
    ids=lambda argv: " ".join(argv[:2]),
)
def test_a_run_that_writes_the_state_gets_time_to_save_it(
    argv: list[str],
    terminal: bool,
    infra_checkout: Path,
    person_caller: None,
    monkeypatch: pytest.MonkeyPatch,
    process_fake: ProcessFake,
    cli: Callable[..., Any],
) -> None:
    """A stop of such a run sends one interrupt and waits. The `init` of `deploy-cloud` and each
    other command keep the plain stop."""
    monkeypatch.setattr(os, "isatty", lambda fd: terminal)

    result = cli("tf", *argv)

    *before, last = (call.interrupt_grace for call in process_fake.calls)
    assert (result.exit_code, set(before) - {None}, last) == (
        0,
        set(),
        DEFAULT_TF_INTERRUPT_GRACE_SECONDS,
    )


@pytest.mark.parametrize(
    ("argv", "stop", "expected"),
    [
        (["apply", "--auto-approve"], KeyboardInterrupt(), (130, [True, True])),
        (["apply", "--auto-approve"], TimeoutExpired(["tofu"], 1800), (1, [True, True])),
        (["plan"], KeyboardInterrupt(), (130, [False, False])),
    ],
    ids=["ctrl-c", "limit", "ctrl-c-of-a-read"],
)
def test_a_stopped_run_that_writes_the_state_shows_what_tofu_wrote_up_to_its_end(
    argv: list[str],
    stop: BaseException,
    expected: tuple[int, list[bool]],
    infra_checkout: Path,
    process_fake: ProcessFake,
    cli: Callable[..., Any],
) -> None:
    """The captured output says which resources are done. It is masked, as after a normal end."""
    token = "ghp_" + "a" * 36
    process_fake.answer(
        "tofu",
        ProcessAnswer(
            side_effect=stop, stdout=f"a.b: Creation complete {token}\n", stderr="Error: halted\n"
        ),
    )

    result = cli("tf", *argv)

    shown = [text in result.output for text in ("Creation complete", "Error: halted")]
    assert (result.exit_code, shown, token in result.output) == (*expected, False)


def test_a_failed_run_on_the_terminal_says_where_its_error_lines_are(
    infra_checkout: Path,
    person_caller: None,
    monkeypatch: pytest.MonkeyPatch,
    process_fake: ProcessFake,
    cli: Callable[..., Any],
) -> None:
    """The child wrote its error to the terminal, so the error does not say that it wrote none."""
    monkeypatch.setattr(os, "isatty", lambda fd: True)
    process_fake.answer("tofu", ProcessAnswer(returncode=3))

    result = cli("tf", "apply")

    expected = ERRORS.tf.child_failed.format(
        command="tofu apply", code=3, detail=ERRORS.tf.child_wrote_to_terminal
    )
    assert (result.exit_code, expected in " ".join(result.output.split())) == (3, True)


def test_a_plan_with_changes_and_a_detailed_exit_code_shows_the_plan_and_exits_two(
    temp_tf_dir: Path, fake_tf_binaries: None, process_fake: ProcessFake
) -> None:
    """`tofu plan -detailed-exitcode` exits 2 when the plan holds changes and writes the plan to
    stdout; the command keeps both (#9323)."""
    plan = "Plan: 0 to add, 1 to change, 0 to destroy."
    process_fake.answer("tofu", ProcessAnswer(returncode=2, stdout=f"{plan}\n"))

    result = runner.invoke(app, ["plan", str(temp_tf_dir), "-detailed-exitcode"])

    assert result.exit_code == 2, result.output
    assert plan in result.output


def test_a_plan_that_exits_two_with_a_warning_shows_the_plan_and_the_warning(
    temp_tf_dir: Path, fake_tf_binaries: None, process_fake: ProcessFake
) -> None:
    """A provider warning on stderr must not hide the plan on stdout of a child that exits 2:
    the plan is why the child exits 2 (#9378)."""
    plan = "Plan: 0 to add, 1 to change, 0 to destroy."
    process_fake.answer(
        "tofu", ProcessAnswer(returncode=2, stdout=f"{plan}\n", stderr="Warning: deprecated\n")
    )

    result = runner.invoke(app, ["plan", str(temp_tf_dir), "-detailed-exitcode"])

    assert result.exit_code == 2, result.output
    assert plan in result.output
    assert "Warning: deprecated" in result.output
    assert result.output.count(plan) == 1


def test_a_plan_that_exits_two_with_no_warning_shows_the_plan_once(
    temp_tf_dir: Path, fake_tf_binaries: None, process_fake: ProcessFake
) -> None:
    """With nothing on stderr, the error already holds the stdout, so it is not written twice."""
    plan = "Plan: 0 to add, 1 to change, 0 to destroy."
    process_fake.answer("tofu", ProcessAnswer(returncode=2, stdout=f"{plan}\n"))

    result = runner.invoke(app, ["plan", str(temp_tf_dir), "-detailed-exitcode"])

    assert result.output.count(plan) == 1


def test_a_tofu_binary_that_goes_away_before_the_child_starts_is_a_missing_dependency(
    temp_tf_dir: Path, fake_tf_binaries: None, process_fake: ProcessFake
) -> None:
    """A `tofu` that PATH no longer holds when the child starts stops the command with the
    missing dependency error, not with an unexpected error."""
    process_fake.answer("tofu", ProcessAnswer(side_effect=FileNotFoundError("tofu")))

    result = runner.invoke(app, ["init", str(temp_tf_dir)])

    assert result.exit_code == 1, result.output
    assert "dependency 'tofu' is not installed" in result.output
    assert "UNEXPECTED_ERROR" not in result.output


def test_tf_init_dry_run(
    temp_tf_dir: Path, fake_tf_binaries: None, process_fake: ProcessFake
) -> None:
    result = runner.invoke(app, ["init", "--dry-run", str(temp_tf_dir)])
    assert result.exit_code == 0
    assert len(process_fake.calls) == 0


def test_tf_plan_command(
    temp_tf_dir: Path, fake_tf_binaries: None, process_fake: ProcessFake
) -> None:
    var_file = temp_tf_dir / "test.tfvars"
    var_file.write_text("a = 1\n")
    out_file = temp_tf_dir / "tfplan"

    result = runner.invoke(
        app,
        [
            "plan",
            "--var-file",
            str(var_file),
            "--out",
            str(out_file),
            "--destroy",
            str(temp_tf_dir),
        ],
    )
    assert result.exit_code == 0
    assert any("plan" in c.argv and "-destroy" in c.argv for c in process_fake.calls)


def test_tf_apply_command(
    temp_tf_dir: Path, fake_tf_binaries: None, process_fake: ProcessFake
) -> None:
    result = runner.invoke(app, ["apply", "--auto-approve", str(temp_tf_dir)])
    assert result.exit_code == 0
    assert any(c.argv == ("tofu", "apply", "-auto-approve") for c in process_fake.calls)


def test_tf_apply_with_plan_file(
    temp_tf_dir: Path, fake_tf_binaries: None, process_fake: ProcessFake
) -> None:
    plan_file = temp_tf_dir / "tfplan"
    plan_file.write_text("plan")

    result = runner.invoke(app, ["apply", "--plan-file", str(plan_file), str(temp_tf_dir)])
    assert result.exit_code == 0
    assert any(str(plan_file.resolve()) in c.argv for c in process_fake.calls)


def test_tf_destroy_command(
    temp_tf_dir: Path, fake_tf_binaries: None, process_fake: ProcessFake
) -> None:
    result = runner.invoke(app, ["destroy", "--auto-approve", str(temp_tf_dir)])
    assert result.exit_code == 0
    assert any(c.argv == ("tofu", "destroy", "-auto-approve") for c in process_fake.calls)


def test_tf_output_command(
    temp_tf_dir: Path, fake_tf_binaries: None, process_fake: ProcessFake, person_caller: None
) -> None:
    process_fake.answer("tofu", ProcessAnswer(stdout='{"cluster_name": "eks"}\n'))
    result = runner.invoke(app, ["output", "--json", str(temp_tf_dir)])
    assert result.exit_code == 0
    assert result.output.count("cluster_name") == 1
    assert any(c.argv == ("tofu", "output", "-json") for c in process_fake.calls)


def test_tf_output_raw_command(
    temp_tf_dir: Path, fake_tf_binaries: None, process_fake: ProcessFake, person_caller: None
) -> None:
    process_fake.answer("tofu", ProcessAnswer(stdout="eks\n"))
    result = runner.invoke(app, ["output", "--raw", str(temp_tf_dir)])
    assert result.exit_code == 0
    assert any(c.argv == ("tofu", "output", "-raw") for c in process_fake.calls)


def test_tf_validate_command(
    temp_tf_dir: Path, fake_tf_binaries: None, process_fake: ProcessFake
) -> None:
    result = runner.invoke(app, ["validate", "--no-color", str(temp_tf_dir)])
    assert result.exit_code == 0
    assert any(c.argv == ("tofu", "validate", "-no-color") for c in process_fake.calls)


def test_tf_fmt_command(
    temp_tf_dir: Path, fake_tf_binaries: None, process_fake: ProcessFake
) -> None:
    result = runner.invoke(app, ["fmt", "--check", str(temp_tf_dir)])
    assert result.exit_code == 0
    assert any(c.argv == ("tofu", "fmt", "-check", "-recursive") for c in process_fake.calls)


def test_tf_status_command(temp_tf_dir: Path, fake_tf_binaries: None) -> None:
    result = runner.invoke(app, ["status", str(temp_tf_dir)])
    assert result.exit_code == 0
    assert "OpenTofu Status" in result.output


def test_deploy_cloud_command(
    temp_tf_dir: Path,
    fake_tf_binaries: None,
    monkeypatch: pytest.MonkeyPatch,
    process_fake: ProcessFake,
) -> None:
    (temp_tf_dir / ".git").mkdir()
    (temp_tf_dir / "tf" / "examples" / "aws").mkdir(parents=True)
    monkeypatch.chdir(temp_tf_dir)
    result = runner.invoke(app, ["deploy-cloud", "--provider", "aws", "--auto-approve"])
    assert result.exit_code == 0
    assert (
        len([c for c in process_fake.calls if c.argv and c.argv[0] in ("tofu", "terraform")]) == 2
    )


def test_deploy_cloud_dry_run(
    temp_tf_dir: Path,
    fake_tf_binaries: None,
    monkeypatch: pytest.MonkeyPatch,
    process_fake: ProcessFake,
) -> None:
    (temp_tf_dir / ".git").mkdir()
    (temp_tf_dir / "tf" / "examples" / "aws").mkdir(parents=True)
    monkeypatch.chdir(temp_tf_dir)
    result = runner.invoke(
        app, ["deploy-cloud", "--provider", "aws", "--auto-approve", "--dry-run"]
    )
    assert result.exit_code == 0
    assert len(process_fake.calls) == 0


def test_a_dry_run_in_an_infra_checkout_plans_init_and_apply_of_its_example(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, process_fake: ProcessFake
) -> None:
    """`devops tf deploy-cloud -p aws --dry-run` in an infra checkout plans `tofu init` and
    `tofu apply` with the values of `tf/examples/aws`, and starts no process (#6679)."""
    (tmp_path / ".git").mkdir()
    example = tmp_path / "tf" / "examples" / "aws"
    example.mkdir(parents=True)
    (example / "aws.tfvars.example").write_text('aws_region = "us-west-2"\n', encoding="utf-8")
    monkeypatch.chdir(tmp_path)

    result = runner.invoke(app, ["deploy-cloud", "--provider", "aws", "--dry-run"])

    output = "".join(result.output.split())
    assert (
        result.exit_code,
        str(example.resolve()) in output,
        "tofuinit" in output,
        f"tofuapply-var-file{example.resolve() / 'aws.tfvars.example'}" in output,
        process_fake.calls,
    ) == (0, True, True, True, [])


@pytest.mark.parametrize("args", [[], ["--dry-run"]], ids=["run", "dry-run"])
def test_deploy_cloud_outside_an_infra_checkout_names_one(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    process_fake: ProcessFake,
    fake_tf_binaries: None,
    args: list[str],
) -> None:
    """A checkout with no `tf/examples/<provider>` stops the command before any plan or
    process, and the error names the missing folder and an infra checkout (#6679)."""
    (tmp_path / ".git").mkdir()
    monkeypatch.chdir(tmp_path)

    result = runner.invoke(app, ["deploy-cloud", "--provider", "aws", "--auto-approve", *args])

    output = " ".join(result.output.split())
    assert (
        result.exit_code,
        "".join(str((tmp_path / "tf" / "examples" / "aws").resolve()).split())
        in "".join(output.split()),
        "infra checkout" in output,
        "tofu apply" in output,
        process_fake.calls,
    ) == (1, True, True, False, [])


def test_tf_subcommands_dry_run(
    temp_tf_dir: Path, fake_tf_binaries: None, process_fake: ProcessFake
) -> None:
    """Verify plan, apply, destroy, and output in dry-run mode."""
    assert runner.invoke(app, ["plan", "--dry-run", str(temp_tf_dir)]).exit_code == 0
    assert runner.invoke(app, ["apply", "--dry-run", str(temp_tf_dir)]).exit_code == 0
    assert runner.invoke(app, ["destroy", "--dry-run", str(temp_tf_dir)]).exit_code == 0
    assert runner.invoke(app, ["output", "--dry-run", str(temp_tf_dir)]).exit_code == 0
    assert len(process_fake.calls) == 0


def test_tf_lint_command(
    temp_tf_dir: Path, fake_tf_binaries: None, process_fake: ProcessFake
) -> None:
    """Verify devops tf lint subcommand."""
    # Dry run
    res_dry = runner.invoke(app, ["lint", str(temp_tf_dir), "--dry-run"])
    assert res_dry.exit_code == 0

    # With findings and JSON
    tflint_issues = {
        "issues": [
            {
                "rule": {"name": "terraform-unused-declarations", "severity": "ERROR"},
                "message": "Unused variable",
                "range": {"filename": "main.tf", "start": {"line": 1}},
            }
        ]
    }
    process_fake.answer("tflint", ProcessAnswer(stdout=json.dumps(tflint_issues)))

    res_json = runner.invoke(app, ["lint", str(temp_tf_dir), "--json"])
    assert res_json.exit_code == 0
    assert "Unused variable" in res_json.output

    res_table = runner.invoke(app, ["lint", str(temp_tf_dir)])
    assert res_table.exit_code == 0

    # Clean
    process_fake.answer("tflint", ProcessAnswer(stdout=json.dumps({"issues": []})))
    res_clean = runner.invoke(app, ["lint", str(temp_tf_dir)])
    assert res_clean.exit_code == 0
    assert "No Terraform" in res_clean.output


@pytest.mark.parametrize("output_args", [[], ["--json"]], ids=["table", "json"])
def test_a_lint_that_did_not_run_says_so_and_fails(
    temp_tf_dir: Path, output_args: list[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """With no tflint on PATH, the command says that the lint did not run and why, says no pass,
    prints no findings list, and exits 1, in each output format (#2427)."""
    monkeypatch.setattr(shutil, "which", lambda cmd: None)
    result = runner.invoke(app, ["lint", str(temp_tf_dir), *output_args])

    assert (result.exit_code, "No Terraform" in result.output, "[]" in result.output) == (
        1,
        False,
        False,
    )
    assert (
        "TFLint lint unavailable: Binary 'tflint' not found on PATH. tflint linted no file, so "
        "the check did not pass."
    ) in " ".join(result.output.split())


def test_deploy_cloud_targets_the_nested_worktrees_configuration(
    nested_worktree: tuple[Path, Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    """Verify `devops tf deploy-cloud` from a worktree under `.claude/worktrees/` initialises
    and applies that worktree's provider configuration, not the checkout's (#582)."""
    _, nested = nested_worktree
    (nested / CONST_TF_AWS_DIR).mkdir(parents=True)
    monkeypatch.chdir(nested)

    result = runner.invoke(app, ["deploy-cloud", "--provider", "aws", "--dry-run"])

    assert result.exit_code == 0
    assert str(nested.resolve() / CONST_TF_AWS_DIR) in result.output


def _deploy_from_the_worktree(
    nested_worktree: tuple[Path, Path],
    monkeypatch: pytest.MonkeyPatch,
    process_fake: ProcessFake,
    args: list[str],
    *,
    answer: str = "",
    state_in: tuple[Path, ...] = (),
    checkout_state: tuple[str, str] = ("terraform.tfstate", "{}"),
) -> tuple[int, list[Path], str]:
    """Run `devops tf deploy-cloud --provider aws` from a nested worktree, with the main
    checkout's tf/examples/aws holding `checkout_state` (a relative path and its contents, local
    state by default); the exit code, the tofu cwds and the output."""
    import shutil

    main, nested = nested_worktree
    for tree in (main, nested):
        (tree / CONST_TF_AWS_DIR).mkdir(parents=True)
    state_name, state_text = checkout_state
    (main / CONST_TF_AWS_DIR / state_name).parent.mkdir(parents=True, exist_ok=True)
    (main / CONST_TF_AWS_DIR / state_name).write_text(state_text, encoding="utf-8")
    for tree in state_in:
        (tree / CONST_TF_AWS_DIR / "terraform.tfstate").write_text("{}", encoding="utf-8")

    monkeypatch.setattr(
        shutil, "which", lambda cmd: f"/usr/bin/{cmd}" if cmd in ("tofu", "terraform") else None
    )
    monkeypatch.chdir(nested)
    calls_before = len(process_fake.calls)
    result = runner.invoke(app, ["deploy-cloud", "--provider", "aws", *args], input=answer)
    cwds = [
        Path(call.cwd)
        for call in process_fake.calls[calls_before:]
        if call.cwd and call.argv and call.argv[0] in ("tofu", "terraform")
    ]
    return result.exit_code, cwds, "".join(result.output.split())


def test_deploy_cloud_refuses_to_auto_approve_a_worktree_without_the_checkouts_state(
    nested_worktree: tuple[Path, Path],
    monkeypatch: pytest.MonkeyPatch,
    process_fake: ProcessFake,
) -> None:
    """Verify an auto-approved deploy from a worktree with no local state, while the main
    checkout holds that provider's state, stops before `init` rather than planning to create
    every resource again from empty state."""
    main, _ = nested_worktree

    exit_code, cwds, output = _deploy_from_the_worktree(
        nested_worktree, monkeypatch, process_fake, ["--auto-approve"]
    )

    main_state = "".join(str((main / CONST_TF_AWS_DIR).resolve()).split())
    assert (exit_code, cwds, main_state in output) == (1, [], True)


@pytest.mark.parametrize(("answer", "expected_exit", "runs"), [("n\n", 1, 0), ("y\n", 0, 2)])
def test_deploy_cloud_asks_before_deploying_a_worktree_without_the_checkouts_state(
    nested_worktree: tuple[Path, Path],
    monkeypatch: pytest.MonkeyPatch,
    process_fake: ProcessFake,
    answer: str,
    expected_exit: int,
    runs: int,
) -> None:
    """Verify a deploy from such a worktree asks first: declining stops it, and confirming
    runs `init` and `apply` in the worktree's own configuration."""
    _, nested = nested_worktree

    exit_code, cwds, _ = _deploy_from_the_worktree(
        nested_worktree, monkeypatch, process_fake, [], answer=answer
    )

    assert (exit_code, cwds) == (expected_exit, [(nested / CONST_TF_AWS_DIR).resolve()] * runs)


def test_deploy_cloud_runs_unprompted_where_the_worktree_holds_its_own_state(
    nested_worktree: tuple[Path, Path],
    monkeypatch: pytest.MonkeyPatch,
    process_fake: ProcessFake,
) -> None:
    """Verify a worktree with a state file of its own deploys without the empty-state guard."""
    _, nested = nested_worktree

    exit_code, cwds, _ = _deploy_from_the_worktree(
        nested_worktree, monkeypatch, process_fake, ["--auto-approve"], state_in=(nested,)
    )

    assert (exit_code, cwds) == (0, [(nested / CONST_TF_AWS_DIR).resolve()] * 2)


def test_a_dry_run_deploy_warns_of_the_missing_state_without_asking(
    nested_worktree: tuple[Path, Path],
    monkeypatch: pytest.MonkeyPatch,
    process_fake: ProcessFake,
) -> None:
    """Verify a dry run from a worktree without the checkout's state warns, targets the
    worktree's provider directory rather than the main checkout's, and runs nothing."""
    main, nested = nested_worktree

    exit_code, cwds, output = _deploy_from_the_worktree(
        nested_worktree, monkeypatch, process_fake, ["--dry-run", "--auto-approve"]
    )

    cloud_dir, checkout_dir = ((tree / CONST_TF_AWS_DIR).resolve() for tree in (nested, main))
    warning = MESSAGES.tf.deploy_cloud_state_in_checkout.format(
        path=cloud_dir, checkout=checkout_dir
    )
    header = MESSAGES.tf.deploy_cloud_header.format(provider="AWS", path=cloud_dir)
    expected = ["".join(Text.from_markup(text).plain.split()) for text in (warning, header)]
    assert (exit_code, cwds, [text in output for text in expected]) == (0, [], [True, True])


_S3_BACKEND_CACHE = json.dumps(
    {"version": 3, "backend": {"type": "s3", "config": {"bucket": "state"}}, "modules": []}
)


@pytest.mark.parametrize(
    ("checkout_state", "expected_exit", "runs"),
    [
        ((".terraform/terraform.tfstate", _S3_BACKEND_CACHE), 0, 2),
        ((".terraform/terraform.tfstate", json.dumps({"version": 4, "resources": []})), 1, 0),
    ],
    ids=["remote-backend-cache", "local-state-under-dot-terraform"],
)
def test_deploy_cloud_guards_only_local_resource_state_in_the_checkout(
    nested_worktree: tuple[Path, Path],
    monkeypatch: pytest.MonkeyPatch,
    process_fake: ProcessFake,
    checkout_state: tuple[str, str],
    expected_exit: int,
    runs: int,
) -> None:
    """Verify the empty-state guard ignores the backend configuration that `init` caches in
    `.terraform/terraform.tfstate` for a remote backend, whose state no worktree lacks, and
    still stops an auto-approved deploy when that file holds local resource state."""
    _, nested = nested_worktree

    exit_code, cwds, _ = _deploy_from_the_worktree(
        nested_worktree,
        monkeypatch,
        process_fake,
        ["--auto-approve"],
        checkout_state=checkout_state,
    )

    assert (exit_code, cwds) == (expected_exit, [(nested / CONST_TF_AWS_DIR).resolve()] * runs)


@pytest.fixture
def infra_clone(tmp_path: Path, process_fake: ProcessFake) -> dict[str, Path]:
    """A workspace folder with a `pyproject.toml` and no `.git`, an infra clone under its `repos/`,
    and four linked worktrees of the clone: one in the clone, one beside the workspace, and two in
    the clone whose git directory is gone, because the clone moved or git pruned the entry."""
    workspace = tmp_path.resolve() / "workspace"
    clone = workspace / "repos" / "org" / "infra"
    places = {
        "workspace": workspace,
        "clone": clone,
        "worktree": clone / ".data" / "worktrees" / "w-1",
        "outside": tmp_path.resolve() / "w-2",
        "stale": clone / ".data" / "worktrees" / "w-3",
        "pruned": clone / ".data" / "worktrees" / "w-4",
    }
    for place in places.values():
        place.mkdir(parents=True, exist_ok=True)
    (workspace / "pyproject.toml").write_text("[project]\nname = 'workspace'\n", encoding="utf-8")
    for name in ("worktree", "outside"):
        gitdir = clone / ".git" / "worktrees" / name
        gitdir.mkdir(parents=True)
        (gitdir / "commondir").write_text("../..\n", encoding="utf-8")
        (gitdir / "gitdir").write_text(f"{places[name]}/.git\n", encoding="utf-8")
        (places[name] / ".git").write_text(f"gitdir: {gitdir}\n", encoding="utf-8")
    moved = workspace / "repos" / "infra" / ".git" / "worktrees" / "w-3"
    (places["stale"] / ".git").write_text(f"gitdir: {moved}\n", encoding="utf-8")
    pruned = clone / ".git" / "worktrees" / "pruned"
    (places["pruned"] / ".git").write_text(f"gitdir: {pruned}\n", encoding="utf-8")
    process_fake.answer("tofu", ProcessAnswer(returncode=0))
    return places


@pytest.mark.parametrize("place", ["workspace", "clone", "worktree", "outside", "stale"])
def test_deploy_cloud_plans_the_example_of_the_checkout_it_runs_in(
    place: str,
    infra_clone: dict[str, Path],
    monkeypatch: pytest.MonkeyPatch,
    cli: Callable[..., Any],
) -> None:
    """The working folder selects the checkout: a clone under `repos/` and each worktree of it
    plan their own `tf/examples/aws` and its variable file, not those of the workspace."""
    for tree in infra_clone.values():
        (tree / CONST_TF_AWS_DIR).mkdir(parents=True)
        (tree / CONST_TF_AWS_DIR / "aws.tfvars.example").write_text("a = 1\n", encoding="utf-8")
    monkeypatch.chdir(infra_clone[place] / "tf")

    result = cli("tf", "deploy-cloud", "--provider", "aws", "--dry-run")

    example = infra_clone[place] / CONST_TF_AWS_DIR
    output = "".join(result.output.split())
    header = f"infrastructurefrom{example}..."
    assert (result.exit_code, header in output) == (0, True)
    assert f"tofuapply-var-file{example / 'aws.tfvars.example'}" in output


@pytest.mark.parametrize(
    ("place", "holder"),
    [
        ("clone", "workspace"),
        ("worktree", "clone"),
        ("worktree", "workspace"),
        ("outside", "clone"),
        ("outside", "workspace"),
        ("stale", "clone"),
        ("clone", "worktree"),
        ("clone", "outside"),
        ("worktree", "outside"),
        ("outside", "worktree"),
        ("pruned", "outside"),
    ],
)
def test_the_empty_state_guard_stops_a_clone_and_its_worktrees(
    place: str,
    holder: str,
    infra_clone: dict[str, Path],
    monkeypatch: pytest.MonkeyPatch,
    process_fake: ProcessFake,
) -> None:
    """An auto-approved deploy from empty state starts no process when the clone or one of its
    worktrees holds the state, or the workspace does, where a deploy in the clone kept it before."""
    places = (infra_clone[holder], infra_clone[place])

    exit_code, cwds, output = _deploy_from_the_worktree(
        places, monkeypatch, process_fake, ["--auto-approve"]
    )

    warning = MESSAGES.tf.deploy_cloud_state_in_checkout.format(
        path=places[1] / CONST_TF_AWS_DIR, checkout=places[0] / CONST_TF_AWS_DIR
    )
    assert (exit_code, cwds, "".join(warning.split()) in output) == (1, [], True)


@pytest.mark.parametrize("nested", ["clone", "submodule"])
def test_the_empty_state_guard_finds_the_same_checkout_below_the_main_checkout(
    nested: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, process_fake: ProcessFake
) -> None:
    """A clone or a submodule in a linked worktree of a workspace repository compares with the
    clone or the submodule at the same place in the main checkout, which holds the state."""
    main, linked = tmp_path.resolve() / "main", tmp_path.resolve() / "linked"
    linked_gitdir = main / ".git" / "worktrees" / "linked"
    linked_gitdir.mkdir(parents=True)
    (linked_gitdir / "commondir").write_text("../..\n", encoding="utf-8")
    linked.mkdir()
    (linked / ".git").write_text(f"gitdir: {linked_gitdir}\n", encoding="utf-8")
    places = (main / "repos" / "infra", linked / "repos" / "infra")
    for place, gitdir in zip(places, (main / ".git", linked_gitdir), strict=True):
        place.mkdir(parents=True)
        module = gitdir / "modules" / "infra"
        if nested == "submodule":
            module.mkdir(parents=True)
            (place / ".git").write_text(f"gitdir: {module}\n", encoding="utf-8")
        else:
            (place / ".git").mkdir()

    exit_code, cwds, output = _deploy_from_the_worktree(
        places, monkeypatch, process_fake, ["--auto-approve"]
    )

    assert (exit_code, cwds, str(places[0] / CONST_TF_AWS_DIR) in output) == (1, [], True)


@pytest.mark.parametrize(
    ("args", "answer", "expected_exit", "runs"),
    [(["--dry-run"], "", 0, 0), ([], "n\n", 1, 0), ([], "y\n", 0, 2)],
    ids=["dry-run", "declined", "confirmed"],
)
def test_a_state_in_a_worktree_warns_a_dry_run_and_asks_before_a_deploy_of_the_clone(
    args: list[str],
    answer: str,
    expected_exit: int,
    runs: int,
    infra_clone: dict[str, Path],
    monkeypatch: pytest.MonkeyPatch,
    process_fake: ProcessFake,
) -> None:
    """The warning names the folder of the worktree, and only a confirmed deploy starts `tofu`."""
    places = (infra_clone["worktree"], infra_clone["clone"])

    exit_code, cwds, output = _deploy_from_the_worktree(
        places, monkeypatch, process_fake, args, answer=answer
    )

    named = str(places[0] / CONST_TF_AWS_DIR) in output
    assert (exit_code, cwds, named) == (expected_exit, [places[1] / CONST_TF_AWS_DIR] * runs, True)


@pytest.mark.parametrize("folder", ["gone", "of another repository"])
def test_a_worktree_entry_that_leads_to_no_worktree_stops_no_deploy(
    folder: str,
    infra_clone: dict[str, Path],
    monkeypatch: pytest.MonkeyPatch,
    process_fake: ProcessFake,
    cli: Callable[..., Any],
) -> None:
    """Git keeps the entry of a worktree whose folder a person deleted. Another repository can
    lie there later, and its state is not the state of the clone."""
    (infra_clone["clone"] / CONST_TF_AWS_DIR).mkdir(parents=True)
    shutil.rmtree(infra_clone["outside"])
    if folder == "of another repository":
        (infra_clone["outside"] / ".git").mkdir(parents=True)
        (infra_clone["outside"] / CONST_TF_AWS_DIR).mkdir(parents=True)
        state = infra_clone["outside"] / CONST_TF_AWS_DIR / "terraform.tfstate"
        state.write_text("{}", encoding="utf-8")
    monkeypatch.setattr(shutil, "which", lambda cmd: f"/usr/bin/{cmd}" if cmd == "tofu" else None)
    monkeypatch.chdir(infra_clone["clone"])

    result = cli("tf", "deploy-cloud", "--provider", "aws", "--auto-approve")

    cwds = [call.cwd for call in process_fake.calls]
    assert (result.exit_code, cwds) == (0, [infra_clone["clone"] / CONST_TF_AWS_DIR] * 2)


@pytest.mark.parametrize(
    ("clone_state", "worktree_state"),
    [("", None), ("{}", "")],
    ids=["empty-in-the-clone", "empty-in-the-worktree"],
)
def test_an_empty_state_file_never_lets_a_deploy_from_empty_state_start(
    clone_state: str,
    worktree_state: str | None,
    infra_clone: dict[str, Path],
    monkeypatch: pytest.MonkeyPatch,
    process_fake: ProcessFake,
    cli: Callable[..., Any],
) -> None:
    """A state file of zero bytes in the clone stops a deploy in its worktree, because a first
    deploy can run in the clone at that moment. In the worktree it is no state of its own."""
    folders = [infra_clone[place] / CONST_TF_AWS_DIR for place in ("clone", "worktree")]
    for folder, state in zip(folders, (clone_state, worktree_state), strict=True):
        folder.mkdir(parents=True)
        if state is not None:
            (folder / "terraform.tfstate").write_text(state, encoding="utf-8")
    monkeypatch.setattr(shutil, "which", lambda cmd: f"/usr/bin/{cmd}" if cmd == "tofu" else None)
    monkeypatch.chdir(infra_clone["worktree"])

    result = cli("tf", "deploy-cloud", "--provider", "aws", "--auto-approve")

    warning = MESSAGES.tf.deploy_cloud_state_in_checkout.format(
        path=folders[1], checkout=folders[0]
    )
    warned = "".join(warning.split()) in "".join(result.output.split())
    assert (result.exit_code, process_fake.calls, warned) == (1, [], True)


def test_a_dry_run_in_a_worktree_of_a_clone_warns_of_the_state_of_the_clone(
    infra_clone: dict[str, Path], monkeypatch: pytest.MonkeyPatch, process_fake: ProcessFake
) -> None:
    """The dry run names the folder that holds the state, exits 0 and starts no process."""
    places = (infra_clone["clone"], infra_clone["worktree"])

    exit_code, cwds, output = _deploy_from_the_worktree(
        places, monkeypatch, process_fake, ["--dry-run", "--auto-approve"]
    )

    warning = MESSAGES.tf.deploy_cloud_state_in_checkout.format(
        path=places[1] / CONST_TF_AWS_DIR, checkout=places[0] / CONST_TF_AWS_DIR
    )
    assert (exit_code, cwds, "".join(warning.split()) in output) == (0, [], True)


@pytest.mark.parametrize("place", ["workspace", "clone", "worktree"])
@pytest.mark.parametrize("own_state", [False, True], ids=["no-state-anywhere", "own-state"])
def test_the_empty_state_guard_lets_a_first_deploy_and_an_own_state_pass(
    own_state: bool,
    place: str,
    infra_clone: dict[str, Path],
    monkeypatch: pytest.MonkeyPatch,
    process_fake: ProcessFake,
    cli: Callable[..., Any],
) -> None:
    """With no state in any checkout, or with a state of its own, an auto-approved deploy runs
    `init` and `apply` in the folder of the checkout."""
    for tree in infra_clone.values():
        (tree / CONST_TF_AWS_DIR).mkdir(parents=True)
        if own_state:
            (tree / CONST_TF_AWS_DIR / "terraform.tfstate").write_text("{}", encoding="utf-8")
    monkeypatch.setattr(shutil, "which", lambda cmd: f"/usr/bin/{cmd}" if cmd == "tofu" else None)
    monkeypatch.chdir(infra_clone[place])

    result = cli("tf", "deploy-cloud", "--provider", "aws", "--auto-approve")

    cwds = [call.cwd for call in process_fake.calls if call.argv[0] == "tofu"]
    assert (result.exit_code, cwds) == (0, [infra_clone[place] / CONST_TF_AWS_DIR] * 2)


def test_tf_plan_forwards_trailing_args_to_tofu(
    temp_tf_dir: Path, fake_tf_binaries: None, process_fake: ProcessFake
) -> None:
    """Every token after `<directory>` passes unchanged to `tofu plan` in that directory (#5318)."""
    result = runner.invoke(app, ["plan", str(temp_tf_dir), "-out=x.plan", "-lock=false"])

    assert result.exit_code == 0, result.output
    assert any(
        c.argv == ("tofu", "plan", "-out=x.plan", "-lock=false")
        and Path(c.cwd) == temp_tf_dir.resolve()
        for c in process_fake.calls
        if c.cwd
    )


@pytest.mark.parametrize(
    ("subcommand", "trailing"),
    [
        ("init", ["-upgrade=false"]),
        ("apply", ["-lock=false", "x.plan"]),
        ("destroy", ["-target=null_resource.x"]),
        ("output", ["-json", "cluster_name"]),
        ("validate", ["-json"]),
        ("fmt", ["-diff"]),
    ],
)
def test_tf_mirror_verbs_forward_trailing_args(
    subcommand: str,
    trailing: list[str],
    temp_tf_dir: Path,
    fake_tf_binaries: None,
    process_fake: ProcessFake,
    person_caller: None,
) -> None:
    """All mirror verbs pass every token after `<directory>` unchanged to `tofu` (#5318)."""
    if subcommand == "fmt":
        # fmt defaults recursive=True via -recursive when wrapper --recursive is not disabled.
        expected_tail = ("-recursive", *trailing)
    else:
        expected_tail = tuple(trailing)

    result = runner.invoke(app, [subcommand, str(temp_tf_dir), *trailing])

    assert result.exit_code == 0, result.output
    assert any(
        c.argv == ("tofu", subcommand, *expected_tail) and Path(c.cwd) == temp_tf_dir.resolve()
        for c in process_fake.calls
        if c.cwd
    )


@pytest.mark.parametrize(
    "argv",
    [
        ["plan", "-o", "x.plan"],
        ["plan", "-v", "vars.tfvars"],
        ["apply", "-p", "x.plan"],
        ["apply", "-v", "vars.tfvars"],
        ["destroy", "-v", "vars.tfvars"],
        ["init", "-u"],
        ["deploy-cloud", "-p", "aws"],
        ["deploy-cloud", "--provider", "aws", "-v", "vars.tfvars"],
    ],
)
def test_tf_removed_short_aliases_are_rejected(
    argv: list[str],
    temp_tf_dir: Path,
    fake_tf_binaries: None,
    process_fake: ProcessFake,
) -> None:
    """Short options `-o`, `-v`, `-p`, and `-u` are rejected before `<directory>` (#5318)."""
    if argv[0] == "deploy-cloud":
        cmd = argv
    else:
        cmd = [*argv, str(temp_tf_dir)]
    result = runner.invoke(app, cmd)

    assert result.exit_code == 2
    assert "No such option:" in result.output
    assert process_fake.calls == []


@pytest.mark.parametrize(
    ("subcommand", "trailing"),
    [
        ("import", ["aws_instance.web", "i-123"]),
        ("state", ["list"]),
        ("show", ["-json"]),
        ("force-unlock", ["-force", "123456"]),
    ],
)
def test_tf_passthrough_subcommands_forward_to_tofu(
    subcommand: str,
    trailing: list[str],
    temp_tf_dir: Path,
    fake_tf_binaries: None,
    process_fake: ProcessFake,
    person_caller: None,
) -> None:
    """`import`, `state`, `show`, and `force-unlock` pass trailing tokens to `tofu` (#5318)."""
    result = runner.invoke(app, [subcommand, str(temp_tf_dir), *trailing])

    assert result.exit_code == 0, result.output
    assert any(
        c.argv == ("tofu", subcommand, *trailing) and Path(c.cwd) == temp_tf_dir.resolve()
        for c in process_fake.calls
        if c.cwd
    )


@pytest.mark.parametrize(
    ("subcommand", "trailing"),
    [
        ("init", ["-upgrade=false"]),
        ("plan", ["-out=x.plan"]),
        ("apply", ["-auto-approve", "x.plan"]),
        ("destroy", ["-target=null_resource.x"]),
        ("output", ["-raw", "cluster_name"]),
        ("import", ["aws_instance.web", "i-123"]),
        ("state", ["list"]),
        ("show", ["-json"]),
        ("force-unlock", ["-force", "123456"]),
    ],
)
def test_tf_mirror_verbs_dry_run_prints_full_argv_and_directory(
    subcommand: str,
    trailing: list[str],
    temp_tf_dir: Path,
    fake_tf_binaries: None,
    process_fake: ProcessFake,
    person_caller: None,
) -> None:
    """Dry run prints the full `tofu` command with trailing args and target directory (#5318)."""
    result = runner.invoke(app, [subcommand, "--dry-run", str(temp_tf_dir), *trailing])

    assert result.exit_code == 0, result.output
    assert process_fake.calls == []
    expected_cmd = " ".join(["tofu", subcommand, *trailing])
    assert expected_cmd in result.output
    assert str(temp_tf_dir.resolve()) in result.output


def test_tf_github_stack_agent_and_person_access_controls(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    fake_tf_binaries: None,
    process_fake: ProcessFake,
    keyring_store: Any,
    github_api: Any,
    config: Any,
    cli: Any,
    agent_caller: None,
) -> None:
    """Verify agent plan uses reader App, agent apply/destroy refuse at plan level, person apply
    passes, agent apply passes when configured, budget below 250 refuses, missing reader
    credentials refuse, and dry-run runs zero tofu calls (#5320)."""
    import time

    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric import rsa

    from devops_cli.github.rate_limiter import get_github_rate_limiter
    from tests.support.fakes.github import github_json

    stack = tmp_path / "tf" / "github" / "dan-petty"
    stack.mkdir(parents=True)
    (stack / "main.tf").write_text('terraform { required_version = ">= 1.13.0" }\n')

    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    pem = key.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8,
        serialization.NoEncryption(),
    ).decode("utf-8")
    keyring_store.values["tf_github_reader_private_key"] = pem
    keyring_store.values["service_github_app_private_key"] = "unused-writer-key"
    config(
        tf={
            "stacks": [{"path": "tf/github/dan-petty"}],
            "github_reader": {"app_id": 2001, "installation_id": 77},
        }
    )
    get_github_rate_limiter().update_quota(
        "core", remaining=500, limit=5000, reset_epoch=time.time() + 1800.0
    )
    github_api.route(
        "POST",
        "/app/installations/77/access_tokens",
        github_json(
            {
                "token": "ghs_reader_tok",
                "expires_at": "2026-11-25T12:35:00Z",
                "permissions": {"metadata": "read"},
            }
        ),
    )

    # 1. Agent plan succeeds with reader token and no writer key read.
    res_plan = cli("tf", "plan", str(stack))
    assert res_plan.exit_code == 0, res_plan.output
    assert len(process_fake.calls) == 1
    assert process_fake.calls[0].argv == ("tofu", "plan")
    assert process_fake.calls[0].env == {"GITHUB_TOKEN": "ghs_reader_tok"}
    assert "service_github_app_private_key" not in keyring_store.secret_reads()

    # 2. Agent apply and destroy are refused at plan level before invoking tofu.
    calls_before = len(process_fake.calls)
    for verb in ("apply", "destroy"):
        res_refused = cli("tf", verb, str(stack))
        assert res_refused.exit_code == 1
        assert "tf.stacks[].agent_access" in res_refused.output
        assert len(process_fake.calls) == calls_before

    # 3. Core budget below floor (249 < 250) refuses plan before invoking tofu.
    get_github_rate_limiter().update_quota(
        "core", remaining=249, limit=5000, reset_epoch=time.time() + 1800.0
    )
    res_budget = cli("tf", "plan", str(stack))
    assert res_budget.exit_code == 1
    assert "249" in res_budget.output
    assert "250" in res_budget.output
    assert len(process_fake.calls) == calls_before

    # 4. Missing reader App settings/key refuse plan naming all three settings with no tofu call.
    get_github_rate_limiter().update_quota(
        "core", remaining=500, limit=5000, reset_epoch=time.time() + 1800.0
    )
    keyring_store.values.pop("tf_github_reader_private_key")
    res_no_reader = cli("tf", "plan", str(stack))
    assert res_no_reader.exit_code == 1
    assert "tf.github_reader.app_id" in res_no_reader.output
    assert "tf.github_reader.installation_id" in res_no_reader.output
    assert "tf.github_reader.private_key" in res_no_reader.output
    assert len(process_fake.calls) == calls_before

    # 5. Agent apply allowed when stack configured with agent_access=apply.
    config(tf={"stacks": [{"path": "tf/github/dan-petty", "agent_access": "apply"}]})
    res_agent_apply = cli("tf", "apply", str(stack))
    assert res_agent_apply.exit_code == 0, res_agent_apply.output
    assert process_fake.calls[-1].argv == ("tofu", "apply")


def test_tf_github_stack_person_apply_and_dry_run_work_at_plan_level(
    tmp_path: Path,
    fake_tf_binaries: None,
    process_fake: ProcessFake,
    config: Any,
    cli: Any,
    person_caller: None,
) -> None:
    """Person apply passes on a plan-level tf/github stack, and --dry-run starts no tofu (#5320)."""
    stack = tmp_path / "tf" / "github" / "dan-petty"
    stack.mkdir(parents=True)
    (stack / "main.tf").write_text('terraform { required_version = ">= 1.13.0" }\n')
    config(tf={"stacks": [{"path": "tf/github/dan-petty", "agent_access": "plan"}]})

    res_dry = cli("tf", "apply", "--dry-run", str(stack))
    assert res_dry.exit_code == 0, res_dry.output
    assert "tofu apply" in res_dry.output
    assert process_fake.calls == []

    res_person_apply = cli("tf", "apply", str(stack))
    assert res_person_apply.exit_code == 0, res_person_apply.output
    assert len(process_fake.calls) == 1
    assert process_fake.calls[0].argv == ("tofu", "apply")


@pytest.mark.parametrize(
    "stacks",
    [
        [],
        [{"path": "tf/examples/aws", "repo": "example/stacks"}, {"path": "tf/github/dan-petty"}],
    ],
    ids=["empty", "no-repo-or-no-github-path"],
)
def test_drift_stacks_exits_1_naming_tf_stacks_when_no_github_stack_resolves(
    stacks: list[dict[str, str]], config: Any
) -> None:
    """A run with no `tf/github/` stack fails, so the drift Workflow ends Failed (#9284)."""
    config(tf={"stacks": stacks})

    res = runner.invoke(app, ["drift-stacks", "--json"])

    assert (res.exit_code, "tf.stacks" in res.output, res.stdout.strip()) == (1, True, "")


def test_drift_stacks_prints_each_github_stack_with_a_repo(config: Any) -> None:
    """Each entry with a `repo` and a `tf/github/` path is one item of the step result, in the
    normal form of its path, as the `tf.stacks` loader accepts `./` and a trailing `/` (#9284)."""
    config(
        tf={
            "stacks": [
                {"path": "tf/github/dan-petty", "repo": "dan-petty/homelab"},
                {"path": "./tf/github/example/", "repo": "example/settings"},
                {"path": "tf/examples/aws", "repo": "example/stacks"},
            ]
        }
    )

    as_json = runner.invoke(app, ["drift-stacks", "--json"])
    as_table = runner.invoke(app, ["drift-stacks"])

    assert (as_json.exit_code, json.loads(as_json.stdout)) == (
        0,
        [
            {"repo": "dan-petty/homelab", "path": "tf/github/dan-petty"},
            {"repo": "example/settings", "path": "tf/github/example"},
        ],
    )
    assert (as_table.exit_code, "dan-petty/homelab" in as_table.stdout) == (0, True)
    assert "tf/examples/aws" not in as_table.stdout


def test_agent_mirror_verbs_state_changes_and_reads_on_plan_stack(
    tmp_path: Path,
    fake_tf_binaries: None,
    process_fake: ProcessFake,
    config: Any,
    cli: Any,
    agent_caller: None,
) -> None:
    """Agent caller on a `plan` stack may run `state list`, `state show`, and plain `show`,
    while `state rm`, `state mv`, unknown state subcommands, `import`, and `force-unlock` refuse
    with zero `tofu` calls (#7061)."""
    stack = tmp_path / "tf" / "github" / "dan-petty"
    stack.mkdir(parents=True)
    config(tf={"stacks": [{"path": "tf/github/dan-petty"}]})

    for argv in (
        ("tf", "state", str(stack), "rm", "github_repository.app"),
        ("tf", "state", str(stack), "mv", "github_repository.a", "github_repository.b"),
        ("tf", "state", str(stack), "not-a-subcommand"),
        ("tf", "import", str(stack), "github_repository.app", "app"),
        ("tf", "force-unlock", str(stack), "lock-123"),
    ):
        res = cli(*argv)
        assert res.exit_code == 1, argv
        assert "tf.stacks[].agent_access" in res.output
    assert process_fake.calls == []

    for argv, expected in (
        (("tf", "state", str(stack), "list"), ("tofu", "state", "list")),
        (
            ("tf", "state", str(stack), "show", "github_repository.app"),
            ("tofu", "state", "show", "github_repository.app"),
        ),
        (("tf", "show", str(stack)), ("tofu", "show")),
    ):
        res = cli(*argv)
        assert res.exit_code == 0, res.output
        assert process_fake.calls[-1].argv == expected


def test_agent_sensitive_reads_refused_on_apply_stack_and_spy_records_actions(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    fake_tf_binaries: None,
    process_fake: ProcessFake,
    config: Any,
    cli: Any,
    agent_caller: None,
) -> None:
    """Agent caller is refused for `state pull`, `show -json`, and `-show-sensitive` on every
    stack, and mirror verbs route through `_prepare_tf_stack_run` (#7061)."""
    import devops_cli.commands.tf as tf_cmd

    stack = tmp_path / "tf" / "github" / "dan-petty"
    stack.mkdir(parents=True)
    config(tf={"stacks": [{"path": "tf/github/dan-petty", "agent_access": "apply"}]})

    for argv, marker in (
        (("tf", "state", str(stack), "pull"), "state pull"),
        (("tf", "show", str(stack), "-json"), "-json"),
        (("tf", "plan", str(stack), "-show-sensitive"), "-show-sensitive"),
        (("tf", "output", str(stack), "-show-sensitive"), "-show-sensitive"),
        (("tf", "show", str(stack), "-show-sensitive"), "-show-sensitive"),
        (("tf", "state", str(stack), "show", "addr", "-show-sensitive"), "-show-sensitive"),
    ):
        res = cli(*argv)
        assert res.exit_code == 1, argv
        assert marker in res.output
        assert "AGENTS.md" in res.output
    assert process_fake.calls == []

    # Verify spy records `state:rm` and `show+json` on a plan stack.
    config(tf={"stacks": [{"path": "tf/github/dan-petty", "agent_access": "plan"}]})
    recorded: list[str] = []
    original = tf_cmd._prepare_tf_stack_run

    def spy(target: Path, *, action: str, dry_run: bool) -> dict[str, str] | None:
        recorded.append(action)
        return original(target, action=action, dry_run=dry_run)

    monkeypatch.setattr(tf_cmd, "_prepare_tf_stack_run", spy)
    assert cli("tf", "state", str(stack), "rm", "github_repository.app").exit_code == 1
    assert cli("tf", "show", str(stack), "-json").exit_code == 1
    assert recorded == ["state:rm", "show+json"]
    assert process_fake.calls == []


def test_agent_tf_output_redacts_sensitive_values_and_refuses_raw_sensitive(
    tmp_path: Path,
    fake_tf_binaries: None,
    process_fake: ProcessFake,
    config: Any,
    cli: Any,
    agent_caller: None,
) -> None:
    """Agent `devops tf output` redacts sensitive values across table, JSON, and YAML, and
    refuses `--raw` on a sensitive output without running `tofu output -raw` (#7061)."""
    stack = tmp_path / "tf" / "github" / "dan-petty"
    stack.mkdir(parents=True)
    config(tf={"stacks": [{"path": "tf/github/dan-petty", "agent_access": "apply"}]})
    raw_json = json.dumps(
        {
            "db_password": {"sensitive": True, "type": "string", "value": "super-secret-value"},
            "cluster_name": {"sensitive": False, "type": "string", "value": "homelab-k3s"},
        }
    )
    process_fake.answer("tofu", ProcessAnswer(stdout=f"{raw_json}\n"))

    res_table = cli("tf", "output", str(stack))
    assert res_table.exit_code == 0, res_table.output
    assert "(sensitive value)" in res_table.output
    assert "homelab-k3s" in res_table.output
    assert "super-secret-value" not in res_table.output

    res_json = cli("tf", "output", "--json", str(stack))
    assert res_json.exit_code == 0, res_json.output
    parsed = json.loads(res_json.stdout)
    assert parsed["db_password"]["value"] == "(sensitive value)"
    assert parsed["cluster_name"]["value"] == "homelab-k3s"

    res_yaml = cli("tf", "output", "--format", "yaml", str(stack))
    assert res_yaml.exit_code == 0, res_yaml.output
    assert "(sensitive value)" in res_yaml.output
    assert "super-secret-value" not in res_yaml.output

    res_raw = cli("tf", "output", str(stack), "--raw", "db_password")
    assert res_raw.exit_code == 1
    assert "-raw" in res_raw.output
    assert "AGENTS.md" in res_raw.output
    assert all("-raw" not in call.argv for call in process_fake.calls)

    # Non-sensitive --raw and trailing -json/-no-color flags succeed cleanly for an agent.
    res_plain_raw = cli("tf", "output", str(stack), "--raw", "cluster_name")
    assert res_plain_raw.exit_code == 0, res_plain_raw.output
    assert res_plain_raw.stdout.strip() == "homelab-k3s"

    res_trailing_json = cli("tf", "output", str(stack), "-json", "-no-color", "cluster_name")
    assert res_trailing_json.exit_code == 0, res_trailing_json.output
    assert json.loads(res_trailing_json.stdout) == "homelab-k3s"


def test_person_caller_keeps_mirror_verbs_sensitive_flags_and_unredacted_output(
    tmp_path: Path,
    fake_tf_binaries: None,
    process_fake: ProcessFake,
    config: Any,
    cli: Any,
    person_caller: None,
) -> None:
    """Person callers keep full access to mirror verbs, sensitive flags, and unredacted output
    even on a `plan` stack (#7061)."""
    stack = tmp_path / "tf" / "github" / "dan-petty"
    stack.mkdir(parents=True)
    config(tf={"stacks": [{"path": "tf/github/dan-petty", "agent_access": "plan"}]})

    for argv in (
        ("tf", "state", str(stack), "rm", "github_repository.app"),
        ("tf", "state", str(stack), "pull"),
        ("tf", "import", str(stack), "github_repository.app", "app"),
        ("tf", "force-unlock", str(stack), "lock-123"),
        ("tf", "show", str(stack), "-json"),
        ("tf", "plan", str(stack), "-show-sensitive"),
    ):
        res = cli(*argv)
        assert res.exit_code == 0, (argv, res.output)

    raw_json = json.dumps(
        {"db_password": {"sensitive": True, "type": "string", "value": "person-visible-secret"}}
    )
    process_fake.answer("tofu", ProcessAnswer(stdout=f"{raw_json}\n"))
    res_out = cli("tf", "output", "--json", str(stack))
    assert res_out.exit_code == 0, res_out.output
    assert json.loads(res_out.stdout)["db_password"]["value"] == "person-visible-secret"
