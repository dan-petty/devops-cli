"""Dry-run submodule: state management, command formatting, and response models.

The names load on first access, so a CLI start that imports `devops_cli.dry_run.state` runs this
package without the pydantic models (#3550, #11112).
"""

from __future__ import annotations

lazy from devops_cli.dry_run.decorator import (
    CONST_DRY_RUN_CLASSES,
    dry_run_class,
    dry_run_command,
    get_dry_run_class,
)
lazy from devops_cli.dry_run.models import CommandDryRunResult
lazy from devops_cli.dry_run.requests import PlannedRequest, render_request_plan
lazy from devops_cli.dry_run.state import (
    dry_run_requested_by_environment,
    format_command,
    in_dry_run_invocation,
    is_dry_run,
    is_dry_run_requested,
    mark_dry_run_invocation,
    render_dry_run_result,
    set_dry_run,
)

__all__ = [
    "CONST_DRY_RUN_CLASSES",
    "CommandDryRunResult",
    "PlannedRequest",
    "dry_run_class",
    "dry_run_command",
    "dry_run_requested_by_environment",
    "format_command",
    "get_dry_run_class",
    "in_dry_run_invocation",
    "is_dry_run",
    "is_dry_run_requested",
    "mark_dry_run_invocation",
    "render_dry_run_result",
    "render_request_plan",
    "set_dry_run",
]
