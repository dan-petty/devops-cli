"""Argument and dry-run plan builders for `devops gh status` pass-through (#5228)."""

from __future__ import annotations

from collections.abc import Sequence
from typing import TYPE_CHECKING

from devops_cli.config.constants import CONST_GH_CLI
from devops_cli.core.passthrough import gh_output_flags

if TYPE_CHECKING:
    from devops_cli.dry_run.requests import PlannedRequest


def gh_status_args(
    *,
    org: str | None = None,
    exclude: Sequence[str] | None = None,
    json_fields: str | None = None,
    jq_expr: str | None = None,
    template: str | None = None,
) -> list[str]:
    """Build CLI arguments for `gh status` pass-through."""
    cmd = [CONST_GH_CLI, "status"]
    if org:
        cmd.extend(["--org", org])
    for repo in exclude or ():
        cmd.extend(["--exclude", repo])
    cmd.extend(gh_output_flags(json_fields=json_fields, jq_expr=jq_expr, template=template))
    return cmd


def plan_gh_status(
    *,
    org: str | None = None,
    exclude: Sequence[str] | None = None,
    json_fields: str | None = None,
    jq_expr: str | None = None,
    template: str | None = None,
) -> list[PlannedRequest]:
    """Planned request for `devops gh status`."""
    from devops_cli.roadmap.request_plan import planned_gh

    args = gh_status_args(
        org=org,
        exclude=exclude,
        json_fields=json_fields,
        jq_expr=jq_expr,
        template=template,
    )
    return [planned_gh(args[1:], "graphql")]
