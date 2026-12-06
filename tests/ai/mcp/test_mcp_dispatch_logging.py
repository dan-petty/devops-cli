"""The dispatcher logs the timing and the exception type of a command, and never its arguments."""

from __future__ import annotations


def test_no_dispatch_argument_reaches_a_log_record(caplog) -> None:
    """The dispatcher runs arbitrary `devops` command lines, and some carry a credential.

    `logger.debug("In-process dispatch %s ...", sub_args)` wrote the argument list
    verbatim, so `gh secret set NAME <token>` put that token in the log in clear text.
    CodeQL reported it as three high-severity `py/clear-text-logging-sensitive-data`
    alerts and they blocked the v0.2.22 release. Masking the values first made it worse --
    the sanitizer is not a barrier CodeQL recognises, so three alerts became six -- so
    nothing derived from the command reaches a record at all.
    """
    import logging

    from devops_cli.ai.mcp.dispatcher import InProcessDispatcher

    secret = "ghp_A1b2C3d4E5f6G7h8I9j0"
    with caplog.at_level(logging.DEBUG):
        InProcessDispatcher().dispatch(["devops", "workspace", "-h", "--token", secret])
    assert secret not in caplog.text


def test_the_dispatch_record_still_reports_its_duration(caplog) -> None:
    """A record stripped of everything is not hygiene; the timing is why it exists."""
    import logging

    from devops_cli.ai.mcp.dispatcher import InProcessDispatcher

    with caplog.at_level(logging.DEBUG):
        InProcessDispatcher().dispatch(["devops", "workspace", "-h"])
    assert "In-process dispatch finished in" in caplog.text


def test_a_handler_failure_reports_its_exception_type(caplog) -> None:
    """Which kind of failure occurred is the diagnostic that survives dropping the data."""
    import logging
    from unittest.mock import patch

    from devops_cli.ai.mcp.dispatcher import InProcessDispatcher

    dispatcher = InProcessDispatcher()
    secret = "ghp_A1b2C3d4E5f6G7h8I9j0"
    with patch("typer.testing.CliRunner.invoke", side_effect=RuntimeError(f"holding {secret}")):
        with caplog.at_level(logging.DEBUG):
            code, _ = dispatcher.dispatch(["devops", "workspace", "status"])
    assert ("RuntimeError" in caplog.text, secret not in caplog.text, code) == (True, True, 1)


def test_handler_failure_logs_warning_with_tool_and_class_without_message(caplog) -> None:
    """A handler exception emits one WARNING record naming the tool and exception class (#5457)."""
    import logging
    from unittest.mock import patch

    from devops_cli.ai.mcp.dispatcher import InProcessDispatcher

    dispatcher = InProcessDispatcher()
    with patch("typer.testing.CliRunner.invoke", side_effect=ValueError("bad path x")):
        with caplog.at_level(logging.WARNING):
            code, _ = dispatcher.dispatch(["devops", "gh", "pr", "view"])

    warnings = [rec for rec in caplog.records if rec.levelno == logging.WARNING]
    assert len(warnings) == 1
    msg = warnings[0].getMessage()
    assert (code, "gh" in msg, "ValueError" in msg, "bad path x" not in msg) == (
        1,
        True,
        True,
        True,
    )

    caplog.clear()
    with patch("typer.testing.CliRunner.invoke", side_effect=ValueError("secret_x")):
        with caplog.at_level(logging.WARNING):
            dispatcher.dispatch(["devops"])
    fallback_warnings = [rec for rec in caplog.records if rec.levelno == logging.WARNING]
    assert len(fallback_warnings) == 1
    assert "unknown" in fallback_warnings[0].getMessage()
    assert "secret_x" not in fallback_warnings[0].getMessage()


def test_command_callback_exception_returns_masked_cause_and_logs_warning(caplog) -> None:
    """An uncaught exception inside a command callback returns the masked cause and logs the
    #5457 warning with the tool label and exception class (#8464)."""
    import logging

    from devops_cli.ai.mcp.dispatcher import InProcessDispatcher
    from devops_cli.main import app

    cmd_name = "_raise_cause_8464"
    secret = "ghp_" + "A1b2C3d4E5f6G7h8I9j0K1l2M3n4O5p6Q7r8"

    @app.command(name=cmd_name, hidden=True)
    def _boom() -> None:
        raise RuntimeError(f"boom with {secret}")

    try:
        with caplog.at_level(logging.WARNING, logger="devops_cli.ai.mcp.dispatcher"):
            code, text = InProcessDispatcher().dispatch(["devops", cmd_name])
    finally:
        app.registered_commands = [c for c in app.registered_commands if c.name != cmd_name]

    warnings = [rec for rec in caplog.records if rec.levelno == logging.WARNING]
    warning = warnings[0].getMessage() if warnings else ""
    assert (
        code,
        text.startswith("In-process execution error: RuntimeError: boom with "),
        secret not in text,
        "A1b2C3d4" not in text,
        len(warnings),
        cmd_name in warning,
        "RuntimeError" in warning,
        "boom with" not in warning,
        secret not in warning,
    ) == (1, True, True, True, 1, True, True, True, True)


def test_command_callback_exception_preserves_prior_output() -> None:
    """Output written by a command callback before it raises stays in the response alongside the
    masked cause (#8464)."""
    import typer

    from devops_cli.ai.mcp.dispatcher import InProcessDispatcher
    from devops_cli.main import app

    cmd_name = "_partial_output_8464"

    @app.command(name=cmd_name, hidden=True)
    def _partial() -> None:
        typer.echo("before failure")
        raise RuntimeError("boom")

    try:
        code, text = InProcessDispatcher().dispatch(["devops", cmd_name])
    finally:
        app.registered_commands = [c for c in app.registered_commands if c.name != cmd_name]

    assert (
        code,
        "before failure" in text,
        "In-process execution error: RuntimeError: boom" in text,
    ) == (1, True, True)


def test_nonzero_exit_without_exception_preserves_output_and_logs_no_warning(caplog) -> None:
    """Click stores `SystemExit` in `Result.exception` on `typer.Exit(code)`; a normal non-zero
    exit keeps its exit code and output without formatting an execution error or warning (#8464)."""
    import logging

    import typer

    from devops_cli.ai.mcp.dispatcher import InProcessDispatcher
    from devops_cli.main import app

    cmd_name = "_exit_code_8464"

    @app.command(name=cmd_name, hidden=True)
    def _fail_cleanly() -> None:
        typer.echo("bad argument")
        raise typer.Exit(code=2)

    try:
        with caplog.at_level(logging.WARNING, logger="devops_cli.ai.mcp.dispatcher"):
            code, text = InProcessDispatcher().dispatch(["devops", cmd_name])
    finally:
        app.registered_commands = [c for c in app.registered_commands if c.name != cmd_name]

    warnings = [rec for rec in caplog.records if rec.levelno == logging.WARNING]
    assert (
        code,
        text,
        "In-process execution error" in text,
        warnings,
    ) == (2, "bad argument", False, [])
