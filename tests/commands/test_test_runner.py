"""Tests for the test runner, pytest-testmon `--changed` mode, load runner, and sandbox (#7577)."""

from __future__ import annotations

import re
import shutil
from pathlib import Path
from typing import Any

import pytest
from typer.testing import CliRunner

from devops_cli.commands.test_cmd import app as app_cli
from tests.support.fakes.docker_engine import DockerEngineFake
from tests.support.fakes.process import ProcessAnswer, ProcessFake

runner = CliRunner()

_UV = "uv"


def _plan_lines(output: str) -> list[str]:
    """The numbered lines of a request plan, without their numbers."""
    return [line.split(". ", 1)[1] for line in output.splitlines() if re.match(r"^\s*\d+\. ", line)]


def test_test_run_changed_passes_testmon_with_no_test_path(process_fake: ProcessFake) -> None:
    """`devops test run --changed` passes `--testmon` to pytest with no test path argument and
    runs no git subprocess (#7577)."""
    process_fake.answer("uv", ProcessAnswer(returncode=0))

    result = runner.invoke(app_cli, ["run", "--changed"])

    assert result.exit_code == 0, result.output
    pytest_calls = [call for call in process_fake.calls if "pytest" in call.argv]
    assert len(pytest_calls) == 1
    assert pytest_calls[0].argv == (_UV, "run", "pytest", "--testmon")
    assert not any(call.argv and call.argv[0] == "git" for call in process_fake.calls)


def test_test_run_changed_dry_run_plans_testmon(cli: Any, process_fake: ProcessFake) -> None:
    """`devops test run --changed --dry-run` plans `uv run pytest --testmon` with no test path."""
    result = cli(["test", "run", "--changed", "--dry-run"])

    assert result.exit_code == 0, result.output
    assert [call for call in process_fake.calls if not call.local_read] == []
    assert _plan_lines(result.output) == [f"{_UV} run pytest --testmon"]


@pytest.mark.parametrize("flag_first", [True, False])
def test_test_run_dry_run_lists_the_pytest_command(
    cli: Any, process_fake: ProcessFake, flag_first: bool
) -> None:
    """A dry run starts no process and lists the one `uv run pytest` of the run (#2260)."""
    argv = ["test", "run", "tests/test_scan.py", "-x", "-v", "-k", "sample", "--cov"]
    result = cli(["--dry-run", *argv] if flag_first else [*argv, "--dry-run"])

    assert result.exit_code == 0, result.output
    assert [call for call in process_fake.calls if not call.local_read] == []
    assert _plan_lines(result.output) == [
        f"{_UV} run pytest -vv -x -k sample --cov=src --cov-report=term-missing tests/test_scan.py"
    ]


def test_test_run_runs_the_request_of_its_plan(cli: Any, process_fake: ProcessFake) -> None:
    """The real run starts the command of the plan."""
    argv = ["test", "run", "tests/test_scan.py", "-x", "-k", "sample"]
    planned = _plan_lines(cli([*argv, "--dry-run"]).output)

    result = cli(argv)

    assert result.exit_code == 0, result.output
    assert [" ".join(call.argv) for call in process_fake.calls if not call.local_read] == planned


def test_test_run_execution(process_fake: ProcessFake) -> None:
    """devops test run with process_fake."""
    process_fake.answer("uv", ProcessAnswer(returncode=0))
    res = runner.invoke(app_cli, ["run", "tests/test_scan.py", "--cov", "-v", "-x", "-k", "sample"])
    assert res.exit_code == 0
    assert "Test suite passed cleanly" in res.output

    # Test run failure
    process_fake.reset()
    process_fake.answer("uv", ProcessAnswer(returncode=1))
    res_fail = runner.invoke(app_cli, ["run", "tests/test_scan.py"])
    assert res_fail.exit_code == 1


def test_test_run_passes_the_timeout_option_to_the_subprocess(process_fake: ProcessFake) -> None:
    """`--timeout` is the timeout of the pytest subprocess, and it defaults to 1800 s (#4926)."""
    process_fake.answer("uv", ProcessAnswer(returncode=0))

    runner.invoke(app_cli, ["run", "tests/test_scan.py", "--timeout", "60"])
    given = next(call for call in process_fake.calls if "pytest" in call.argv)

    process_fake.reset()
    runner.invoke(app_cli, ["run", "tests/test_scan.py"])
    default = next(call for call in process_fake.calls if "pytest" in call.argv)

    assert (given.timeout, default.timeout) == (60, 1800)


def test_test_run_reports_a_timeout_as_one_error_line(process_fake: ProcessFake) -> None:
    """A run past its limit prints one error line that names the seconds and `--timeout`, prints no
    traceback, and exits 1 (#4926)."""
    process_fake.answer("uv", ProcessAnswer(delay=5))

    res = runner.invoke(app_cli, ["run", "tests/test_scan.py", "--timeout", "1"])

    assert (
        res.exit_code,
        "1-second limit" in res.output,
        "--timeout" in res.output,
        "Traceback" in res.output,
    ) == (1, True, True, False)


def test_a_pytest_failure_before_the_timeout_keeps_its_output(process_fake: ProcessFake) -> None:
    """A non-zero pytest status before the limit reports the pytest result and no timeout error."""
    process_fake.answer("uv", ProcessAnswer(returncode=2))

    res = runner.invoke(app_cli, ["run", "tests/test_scan.py", "--timeout", "60"])

    assert (res.exit_code, "exit code 2" in res.output, "timeout" in res.output) == (2, True, False)


def test_test_load_missing_k6_and_failure(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, process_fake: ProcessFake
) -> None:
    """Verify devops test load when k6 is not installed or when test run fails."""
    # 1. Missing k6
    monkeypatch.setattr(shutil, "which", lambda cmd: None)
    res_no_k6 = runner.invoke(app_cli, ["load"])
    assert res_no_k6.exit_code == 1

    # 2. k6 failure
    export_file = tmp_path / "summary.json"
    monkeypatch.setattr(shutil, "which", lambda cmd: "/usr/local/bin/k6" if cmd == "k6" else None)
    process_fake.answer("k6", ProcessAnswer(returncode=2))
    res_fail = runner.invoke(app_cli, ["load", "--summary-export", str(export_file)])
    assert res_fail.exit_code == 2


def test_parse_whitelist_and_validate_sandbox_network() -> None:
    """Verify _parse_whitelist and _validate_sandbox_network handle valid and invalid inputs."""
    import typer

    from devops_cli.commands.test_cmd import _parse_whitelist, _validate_sandbox_network

    # Empty raw returns empty list
    assert _parse_whitelist(None, "public") == []
    assert _parse_whitelist("", "public") == []

    # Valid tokens
    tokens = _parse_whitelist("example.com, 127.0.0.1:8080 , api.service", "public")
    assert tokens == ["example.com", "127.0.0.1:8080", "api.service"]

    # Invalid token with forbidden characters
    with pytest.raises(typer.BadParameter, match="Invalid public whitelist entry"):
        _parse_whitelist("invalid token with spaces", "public")

    # Invalid network mode
    with pytest.raises(typer.BadParameter, match="Invalid network mode"):
        _validate_sandbox_network("invalid-mode", "isolated", None, None)

    # Valid bridge mode with warning
    mode, pub, loc = _validate_sandbox_network("bridge", "bridge", "example.com", "localhost:8000")
    assert mode == "bridge"
    assert pub == ["example.com"]
    assert loc == ["localhost:8000"]


def test_test_sandbox_execution_and_failure(
    tmp_path: Path, docker_daemon: DockerEngineFake
) -> None:
    """Verify test sandbox execution outputs and error exit codes."""
    ws = tmp_path / "ws"
    ws.mkdir()
    from devops_cli.config.defaults import DEFAULT_SANDBOX_IMAGE

    docker_daemon.add_image(DEFAULT_SANDBOX_IMAGE)
    docker_daemon.script_every_run(
        stdout=b"Container output\n", stderr=b"Warning output\n", exit_code=0
    )

    res = runner.invoke(app_cli, ["sandbox", "--workspace", str(ws), "echo", "hello"])
    assert res.exit_code == 0
    assert "Container output" in res.output
    assert "Warning output" in res.output

    # Non-zero exit code
    docker_daemon.script_every_run(stdout=b"", stderr=b"Crash\n", exit_code=42)
    res_fail = runner.invoke(app_cli, ["sandbox", "--workspace", str(ws), "false"])
    assert res_fail.exit_code == 42
    assert "Crash" in res_fail.output


def test_profile_memory_error_handling() -> None:
    """Verify profile-memory handles MemoryProfilerError with exit code 1."""
    res = runner.invoke(app_cli, ["profile-memory", "nonexistent_module:target"])
    assert res.exit_code == 1
    assert "Unable to resolve target" in res.output


@pytest.fixture
def nested_worktree(tmp_path: Path) -> tuple[Path, Path]:
    """Provide a nested worktree without starting git processes."""
    main = tmp_path / "main"
    main.mkdir(parents=True, exist_ok=True)
    (main / ".git").mkdir(parents=True, exist_ok=True)
    (main / ".git" / "HEAD").write_text("ref: refs/heads/main\n", encoding="utf-8")
    (main / ".gitignore").write_text(".claude/\n", encoding="utf-8")
    (main / "pyproject.toml").write_text(
        '[project]\nname = "main"\n\n[tool.ruff.lint]\nselect = ["F401"]\n',
        encoding="utf-8",
    )
    nested = main / ".claude" / "worktrees" / "wt"
    nested.parent.mkdir(parents=True, exist_ok=True)
    nested.mkdir(parents=True, exist_ok=True)
    (nested / ".gitignore").write_text(".claude/\n", encoding="utf-8")
    (nested / "pyproject.toml").write_text(
        '[project]\nname = "main"\n\n[tool.ruff.lint]\nselect = ["F401"]\n',
        encoding="utf-8",
    )
    wt_git = main / ".git" / "worktrees" / "wt"
    wt_git.mkdir(parents=True, exist_ok=True)
    (nested / ".git").write_text(f"gitdir: {wt_git}\n", encoding="utf-8")
    (wt_git / "gitdir").write_text(f"{nested / '.git'}\n", encoding="utf-8")
    (wt_git / "commondir").write_text("../..\n", encoding="utf-8")
    (wt_git / "HEAD").write_text("ref: refs/heads/nested\n", encoding="utf-8")
    return main, nested


def test_test_run_runs_pytest_in_a_nested_worktree(
    nested_worktree: tuple[Path, Path], monkeypatch: pytest.MonkeyPatch, process_fake: ProcessFake
) -> None:
    """Verify `devops test run` from a worktree under `.claude/worktrees/` runs pytest there,
    not in the checkout around it (#582)."""
    _, nested = nested_worktree
    monkeypatch.chdir(nested)
    process_fake.answer("uv", ProcessAnswer(returncode=0))

    result = runner.invoke(app_cli, ["run"])

    assert result.exit_code == 0
    pytest_calls = [c for c in process_fake.calls if "pytest" in c.argv]
    assert pytest_calls
    assert pytest_calls[0].cwd == nested.resolve()
