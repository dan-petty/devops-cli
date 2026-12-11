"""Contract and replay tests for API route field lookup and unknown-option proposals (#7812)."""

from __future__ import annotations

import inspect
import re
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import urlsplit

from devops_cli.telemetry.usage_error_report import (
    ProposalClass,
    UsageSource,
    build_usage_error_report,
)
from devops_cli.telemetry.usage_errors import UsageCaller, UsageErrorKind, UsageErrorRecord
from tests.commands.test_api_command_names import COVERED_API_COMMANDS

_PLACEHOLDER_RE = re.compile(r"^\{([A-Za-z0-9_]+)\}$")


def _route_matches_path(template: str, concrete_path: str) -> bool:
    template_parts = [part for part in template.split("/") if part]
    concrete_parts = [part for part in concrete_path.split("/") if part]
    if len(template_parts) != len(concrete_parts):
        return False
    for tmpl, actual in zip(template_parts, concrete_parts, strict=True):
        if _PLACEHOLDER_RE.fullmatch(tmpl):
            continue
        if tmpl != actual:
            return False
    return True


def test_api_fields_covers_every_covered_api_command() -> None:
    """`API_FIELDS` holds exactly one entry for each command in `COVERED_API_COMMANDS` (#7812)."""
    from devops_cli.core.api_fields import API_FIELDS

    expected = {" ".join(entry.cli_path) for entry in COVERED_API_COMMANDS}
    assert set(API_FIELDS) == expected


def test_api_fields_routes_match_dry_run_plans() -> None:
    """Every entry matches every non-session route from its command's dry-run plan (#7812)."""
    from devops_cli.core.api_fields import API_FIELDS

    for entry in COVERED_API_COMMANDS:
        key = " ".join(entry.cli_path)
        planned = [
            (req.method.upper(), urlsplit(req.target).path)
            for req in entry.plan_factory()
            if not req.target.endswith("/api/v1/session")
        ]
        routes = API_FIELDS[key].routes
        assert len(routes) == len(planned), f"{key}: route count mismatch"
        for method, path in planned:
            assert any(
                route.method == method and _route_matches_path(route.path, path) for route in routes
            ), f"{key}: planned route {method} {path} missing from API_FIELDS"
        for route in routes:
            assert any(
                route.method == method and _route_matches_path(route.path, path)
                for method, path in planned
            ), f"{key}: API_FIELDS route {route.method} {route.path} missing from plan"


def test_api_fields_placeholders_locations_and_sources() -> None:
    """Placeholders equal `path` fields, method matches locations, and sources are cited (#7812)."""
    from devops_cli.core.api_fields import API_FIELDS

    for key, entry in API_FIELDS.items():
        for route in entry.routes:
            placeholders = {
                match.group(1)
                for seg in route.path.split("/")
                if (match := _PLACEHOLDER_RE.fullmatch(seg)) is not None
            }
            path_params = {field.name for field in route.fields if field.location == "path"}
            assert placeholders == path_params, f"{key} {route.path}: placeholder mismatch"

            allowed = {"query", "path"} if route.method == "GET" else {"body", "path"}
            for field in route.fields:
                assert field.location in allowed, (
                    f"{key} {route.method} {route.path}: invalid location {field.location!r} for {field.name!r}"
                )

            assert route.source == "hand-written" or route.source.startswith("https://"), (
                f"{key} {route.path}: invalid source {route.source!r}"
            )


def test_api_field_hint_matches_query_body_path_and_ignores_non_api() -> None:
    """`api_field_hint` names query, body, and path parameters and returns None for non-API commands (#7812)."""
    from devops_cli.core.api_fields import api_field_hint

    assert list(inspect.signature(api_field_hint).parameters) == ["command_path", "typed"]

    assert (
        api_field_hint("prometheus targets list", "--stat")
        == "The option sets the query field state of the route GET /api/v1/targets."
    )
    assert (
        api_field_hint("argo cd applications sync", "--prun")
        == "The option sets the body field prune of the route POST /api/v1/applications/{name}/sync."
    )
    assert (
        api_field_hint("argo cd applications get", "--nam")
        == "The option sets the path parameter name of the route GET /api/v1/applications/{name}."
    )
    assert (
        api_field_hint("devops prometheus targets list", "--state")
        == "The option sets the query field state of the route GET /api/v1/targets."
    )
    assert api_field_hint("gh run list", "--brnch") is None
    assert api_field_hint("prometheus targets list", "--") is None
    assert api_field_hint("prometheus targets list", "--zzzzzzzz") is None
    assert api_field_hint("grafana datasources list", "--foo") is None


def test_usage_error_report_replays_api_unknown_option_with_route_field(tmp_path: Path) -> None:
    """Replaying a `UsageErrorRecord` for a covered API command names its route field (#7812)."""
    ledger = tmp_path / "usage-errors.jsonl"
    now = datetime(2026, 12, 10, 12, 0, 0, tzinfo=UTC)
    records = [
        UsageErrorRecord(
            at=now,
            kind=UsageErrorKind.UNKNOWN_OPTION,
            command_path="prometheus targets list",
            name="--stat",
            suggestion=None,
            hinted=False,
            caller=UsageCaller.AGENT,
            agent_tool=None,
            version="0.333.0",
        ),
        UsageErrorRecord(
            at=now,
            kind=UsageErrorKind.UNKNOWN_OPTION,
            command_path="argo cd applications sync",
            name="--prun",
            suggestion="--prune",
            hinted=False,
            caller=UsageCaller.AGENT,
            agent_tool=None,
            version="0.333.0",
        ),
    ]
    ledger.write_text("\n".join(r.model_dump_json() for r in records) + "\n", encoding="utf-8")

    report = build_usage_error_report(
        since="7d",
        now=now,
        source=UsageSource.LEDGER,
        base_ledger_path=ledger,
        min_count=1,
        min_days=1,
    )
    by_cmd = {row.command_path: row for row in report.rows}
    prom_row = by_cmd["prometheus targets list"]
    assert prom_row.proposal_class == ProposalClass.FLAG_CANDIDATE
    assert (
        prom_row.suggestion
        == "The option sets the query field state of the route GET /api/v1/targets."
    )

    argo_row = by_cmd["argo cd applications sync"]
    assert argo_row.proposal_class == ProposalClass.ALIAS_CANDIDATE
    assert argo_row.suggestion is not None
    assert "--prune" in argo_row.suggestion
    assert (
        "The option sets the body field prune of the route POST /api/v1/applications/{name}/sync."
        in argo_row.suggestion
    )
