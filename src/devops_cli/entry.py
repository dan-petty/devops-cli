"""CLI entrypoint dispatcher for devops-cli."""

from __future__ import annotations

import os
import sys

_existing_plugins = os.environ.get("PYDANTIC_DISABLE_PLUGINS")
os.environ["PYDANTIC_DISABLE_PLUGINS"] = (
    f"{_existing_plugins},logfire-plugin"
    if _existing_plugins and "logfire-plugin" not in _existing_plugins.split(",")
    else (_existing_plugins or "logfire-plugin")
)
# The CLI owns its output, so pydantic-ai prints no first-run banner in it (#2398).
os.environ.setdefault("PYDANTIC_AI_NO_BANNER", "1")

from devops_cli.dry_run.state import (  # noqa: E402
    is_dry_run_requested,
    mark_dry_run_invocation,
)


def is_completion_requested() -> bool:
    """Return True if Typer/Click shell completion is being requested via environment variables."""
    return "_DEVOPS_COMPLETE" in os.environ or "_TYPER_COMPLETE_ARGS" in os.environ


def main(argv: list[str] | None = None) -> None:
    """Execute devops CLI command with Typer."""
    if argv is None:
        raw_args = sys.argv[1:]
    else:
        if argv and (
            argv[0] == "devops" or argv[0].endswith("/devops") or argv[0].endswith("\\devops")
        ):
            raw_args = argv[1:]
        else:
            raw_args = list(argv)

    # 1. Default TYPER_USE_RICH=0 for agent callers before importing Typer unless caller set it (#5450)
    if "TYPER_USE_RICH" not in os.environ:
        from devops_cli.core.caller import is_agent_caller

        if is_agent_caller():
            os.environ["TYPER_USE_RICH"] = "0"

    # 2. Shell completion fast-dispatch to Typer/Click engine
    if is_completion_requested():
        from devops_cli.main import app

        app(raw_args, prog_name="devops")
        return

    # 2. Dry-run invocation marking
    requested = is_dry_run_requested(raw_args)
    mark_dry_run_invocation(requested)

    # 3. SIGTERM exports the telemetry before the process stops (#5916)
    from devops_cli.telemetry.sigterm_export import install_sigterm_export

    install_sigterm_export()

    # 4. Standard Typer execution for delegated subcommands and help
    from devops_cli.main import app

    app(raw_args, prog_name="devops")


if __name__ == "__main__":
    main()
