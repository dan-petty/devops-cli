"""Verify that a command reports a `DevOpsCLIError` through the one exit seam of `new_typer()` (#2487)."""

from __future__ import annotations

import importlib
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import pytest
import typer
from typer.testing import CliRunner

from devops_cli.core.cli import OTelTyper, new_typer
from devops_cli.exceptions.base import DevOpsCLIError
from devops_cli.main import _COMMAND_SPECS

# Rich reads `[bold]` as markup. Printed as text, the message shows the brackets.
_MESSAGE = "the [bold]token[/bold] was refused"


class _Refused(DevOpsCLIError):
    """An error with an exit status of its own, as a domain error has."""


def _app_with_a_failing_command() -> OTelTyper:
    app = new_typer()

    @app.command("refuse")
    def refuse() -> None:
        raise _Refused(_MESSAGE, exit_code=7)

    @app.command("other")
    def other() -> None:
        """A second command, so that Typer keeps the command names."""

    return app


def _app_with_a_failing_callback() -> OTelTyper:
    app = new_typer()

    @app.callback(invoke_without_command=True)
    def run() -> None:
        raise _Refused(_MESSAGE, exit_code=7)

    return app


@pytest.mark.parametrize(
    ("make_app", "args"),
    [(_app_with_a_failing_command, ["refuse"]), (_app_with_a_failing_callback, [])],
    ids=["command", "callback"],
)
def test_a_devops_error_ends_the_command_with_one_line_and_its_exit_status(
    make_app: Callable[[], OTelTyper], args: list[str]
) -> None:
    """A command or a callback that runs as a command reports the error in one line, with its
    markup as text, and exits with the error's status, not with a traceback and status 1."""
    result = CliRunner().invoke(make_app(), args)

    lines = [line for line in result.output.splitlines() if line.strip()]
    assert (
        result.exit_code,
        type(result.exception),
        len(lines),
        _MESSAGE in result.output,
        "Traceback" in result.output,
    ) == (7, SystemExit, 1, True, False)


def _remove_working_directory(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Change into a directory of `tmp_path` and remove it, as a worktree clean-up does (#2531)."""
    gone = tmp_path / "gone"
    gone.mkdir()
    monkeypatch.chdir(gone)
    gone.rmdir()


def test_a_command_run_from_a_removed_working_directory_stops_with_one_error_line(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The command prints one error line, exits with status 1, prints no traceback and runs no body."""
    ran: list[str] = []
    app = new_typer()

    @app.command("work")
    def work() -> None:
        ran.append("work")

    @app.command("other")
    def other() -> None:
        """A second command, so that Typer keeps the command names."""

    _remove_working_directory(tmp_path, monkeypatch)
    result = CliRunner().invoke(app, ["work"])

    lines = [line for line in result.output.splitlines() if line.strip()]
    assert (result.exit_code, len(lines), "Traceback" in result.output, ran) == (1, 1, False, [])
    assert "The working directory does not exist." in lines[0]


@pytest.mark.parametrize("args", [["scan"], ["--dry-run", "scan"]], ids=["run", "dry-run"])
def test_a_command_group_run_from_a_removed_working_directory_stops_with_one_error_line(
    args: list[str], tmp_path: Path, monkeypatch: pytest.MonkeyPatch, cli: Callable[..., Any]
) -> None:
    """`devops scan` reads the working directory when its module loads, before any callback runs,
    and `devops --dry-run scan` loads the module to read its options."""
    _remove_working_directory(tmp_path, monkeypatch)
    result = cli(*args)

    lines = [line for line in result.output.splitlines() if line.strip()]
    assert (result.exit_code, len(lines), type(result.exception)) == (1, 1, SystemExit)
    assert "The working directory does not exist." in lines[0]


def test_a_group_shows_its_help_from_a_removed_working_directory(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, cli: Callable[..., Any]
) -> None:
    """The help of a group is not a command, so it still prints."""
    _remove_working_directory(tmp_path, monkeypatch)
    result = cli("gh", "--help")

    assert (result.exit_code, "Usage: devops gh" in result.output) == (0, True)


def _apps(app: typer.Typer) -> Iterator[typer.Typer]:
    yield app
    for group in app.registered_groups:
        if group.typer_instance is not None:
            yield from _apps(group.typer_instance)


def test_every_command_app_passes_its_commands_through_the_exit_seam() -> None:
    """Only an `OTelTyper` app wraps its commands in the seam, so no command app is a plain
    `typer.Typer`."""
    plain = sorted(
        f"{name}: {type(app).__name__}"
        for name, (module_path, _) in _COMMAND_SPECS.items()
        for app in _apps(importlib.import_module(module_path).app)
        if not isinstance(app, OTelTyper)
    )

    assert plain == []


def test_unexpected_exception_at_cli_boundary_exits_with_unexpected_error(
    monkeypatch: pytest.MonkeyPatch, cli: Callable[..., Any]
) -> None:
    """Unhandled non-domain exceptions exit with `CONST_EXIT_FAILURE` and print `UNEXPECTED_ERROR` (#1877)."""
    import devops_cli.main as main_module
    from devops_cli.config.constants import CONST_EXIT_FAILURE

    fake_app = new_typer()

    @fake_app.command("explode")
    def explode() -> None:
        raise ValueError("unexpected failure")

    @fake_app.command("noop")
    def noop() -> None:
        pass

    class _Module:
        app = fake_app

    real_import = main_module.import_module

    def _fake_import(name: str, package: str | None = None) -> Any:
        if name == "devops_cli.commands.status_cmd":
            return _Module
        return real_import(name, package)

    monkeypatch.setattr(main_module, "import_module", _fake_import)

    res = cli("status", "explode")
    assert res.exit_code == CONST_EXIT_FAILURE
    assert "UNEXPECTED_ERROR" in res.output
    assert "Traceback" not in res.output


def test_typer_exit_passes_through_cli_boundary(
    monkeypatch: pytest.MonkeyPatch, cli: Callable[..., Any]
) -> None:
    """`typer.Exit` raised by a delegated command keeps its exit code without `UNEXPECTED_ERROR` (#1877)."""
    import devops_cli.main as main_module

    fake_app = new_typer()

    @fake_app.command("exit_custom")
    def exit_custom() -> None:
        raise typer.Exit(code=3)

    @fake_app.command("noop")
    def noop() -> None:
        pass

    class _Module:
        app = fake_app

    real_import = main_module.import_module

    def _fake_import(name: str, package: str | None = None) -> Any:
        if name == "devops_cli.commands.status_cmd":
            return _Module
        return real_import(name, package)

    monkeypatch.setattr(main_module, "import_module", _fake_import)

    res = cli("status", "exit_custom")
    assert res.exit_code == 3
    assert "UNEXPECTED_ERROR" not in res.output
