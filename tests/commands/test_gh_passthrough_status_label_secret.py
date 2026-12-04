"""Tests for #5228: gh status, gh label list, gh secret list pass-through and cloudflare service-status removal."""

from __future__ import annotations

import asyncio
import inspect
from collections.abc import Callable
from typing import Any

import pytest

from devops_cli.ai.mcp.server import mcp
from devops_cli.config.constants import (
    CONST_MCP_EXPOSURE_TABLE,
    CONST_MCP_FREE_TEXT_SINK_ALLOWLIST,
)
from devops_cli.core.passthrough import REGISTRY
from devops_cli.github.rate_limiter import _detect_porcelain_resource, run_gh
from devops_cli.roadmap.tools import tool_names
from tests.support.fakes.process import ProcessAnswer, ProcessFake
from tests.support.gh_process import gh_argv


def test_gh_status_forwards_flags_and_prints_output_unchanged(
    cli: Callable[..., Any], gh_edge: ProcessFake
) -> None:
    """`devops gh status` forwards `--json`, `-q/--jq`, `-o/--org`, `-e/--exclude`, `-t/--template`."""
    payload = '[{"number":12}]\n'
    gh_edge.answer(["gh", "status"], ProcessAnswer(stdout=payload))

    res = cli(
        "gh",
        "status",
        "--json",
        "number",
        "--org",
        "dan-petty",
        "--exclude",
        "dan-petty/old",
        "-q",
        ".[].number",
        "-t",
        "{{.number}}",
    )

    assert (res.exit_code, res.stdout) == (0, payload)
    assert gh_argv(gh_edge) == [
        [
            "status",
            "--org",
            "dan-petty",
            "--exclude",
            "dan-petty/old",
            "--json",
            "number",
            "--jq",
            ".[].number",
            "--template",
            "{{.number}}",
        ]
    ]


def test_gh_status_dry_run_names_gh_status_with_zero_requests(
    cli: Callable[..., Any], gh_edge: ProcessFake
) -> None:
    """`devops gh status --dry-run` prints the `gh status` command and makes no external call."""
    res = cli("gh", "status", "--org", "dan-petty", "--dry-run")

    assert res.exit_code == 0, res.output
    assert "gh status" in res.stdout
    assert "--org" in res.stdout
    assert gh_edge.calls == []


def test_cloudflare_service_status_is_removed_with_usage_hint(
    cli: Callable[..., Any],
) -> None:
    """`devops cloudflare service-status` exits 2 with a hint naming `devops status --service all`."""
    res = cli("cloudflare", "service-status")

    assert res.exit_code == 2
    assert "devops status --service all" in res.stderr


def test_gh_label_list_forwards_flags_and_refuses_web(
    cli: Callable[..., Any], gh_edge: ProcessFake
) -> None:
    """`devops gh label list` forwards documented read flags and refuses `--web`/`-w`."""
    payload = "type/bug\n"
    gh_edge.answer(["gh", "label", "list"], ProcessAnswer(stdout=payload))

    res = cli(
        "gh",
        "label",
        "list",
        "--search",
        "type",
        "--limit",
        "5",
        "--sort",
        "created",
        "--order",
        "desc",
        "--json",
        "name",
        "--jq",
        ".[].name",
        "-t",
        "{{.name}}",
        "-R",
        "dan-petty/devops-cli",
    )

    assert (res.exit_code, res.stdout) == (0, payload)
    assert gh_argv(gh_edge) == [
        [
            "label",
            "list",
            "--limit",
            "5",
            "--search",
            "type",
            "--sort",
            "created",
            "--order",
            "desc",
            "--json",
            "name",
            "--jq",
            ".[].name",
            "--template",
            "{{.name}}",
            "--repo",
            "dan-petty/devops-cli",
        ]
    ]

    for bad_flag in ("--web", "-w"):
        refused = cli("gh", "label", "list", bad_flag)
        assert refused.exit_code == 2
        assert len(gh_edge.calls) == 1


def test_gh_secret_list_forwards_flags(cli: Callable[..., Any], gh_edge: ProcessFake) -> None:
    """`devops gh secret list` forwards `--json`, `-q/--jq`, `-e/--env`, `-o/--org`, `-a/--app`, `-t/--template`."""
    payload = "API_KEY\n"
    gh_edge.answer(["gh", "secret", "list"], ProcessAnswer(stdout=payload))

    res = cli(
        "gh",
        "secret",
        "list",
        "--json",
        "name",
        "--jq",
        ".[].name",
        "--env",
        "production",
        "--org",
        "dan-petty",
        "--app",
        "actions",
        "-t",
        "{{.name}}",
        "-R",
        "dan-petty/devops-cli",
    )

    assert (res.exit_code, res.stdout) == (0, payload)
    assert gh_argv(gh_edge) == [
        [
            "secret",
            "list",
            "--env",
            "production",
            "--org",
            "dan-petty",
            "--app",
            "actions",
            "--json",
            "name",
            "--jq",
            ".[].name",
            "--template",
            "{{.name}}",
            "--repo",
            "dan-petty/devops-cli",
        ]
    ]


@pytest.mark.parametrize(
    ("argv", "expected"),
    [
        (["gh", "label", "list", "--dry-run"], "gh label list"),
        (["gh", "secret", "list", "--env", "prod", "--dry-run"], "gh secret list"),
    ],
)
def test_label_and_secret_list_dry_run_make_zero_requests(
    cli: Callable[..., Any], gh_edge: ProcessFake, argv: list[str], expected: str
) -> None:
    """`gh label list --dry-run` and `gh secret list --dry-run` print `gh` argv without calling gh."""
    res = cli(*argv)

    assert res.exit_code == 0, res.output
    assert expected in res.stdout
    assert gh_edge.calls == []


def test_label_sync_audit_and_secret_sync_stay_registered(cli: Callable[..., Any]) -> None:
    """`gh label sync`, `gh label audit`, and `gh secret sync` stay registered."""
    label_help = cli("gh", "label", "--help")
    secret_help = cli("gh", "secret", "--help")

    assert label_help.exit_code == 0
    assert "sync" in label_help.stdout
    assert "audit" in label_help.stdout
    assert secret_help.exit_code == 0
    assert "sync" in secret_help.stdout


def test_passthrough_registry_mcp_exposure_and_job_roles() -> None:
    """Verify REGISTRY, MCP exposure rows, GraphQL resource detection, and job roles."""
    for key in ("gh status", "gh label list", "gh secret list"):
        entry = REGISTRY[key]
        assert entry.mode == "read"
        assert entry.runner is run_gh
        assert entry.run_cost > 0
        assert entry.timeout > 0
        assert entry.owned_options
        assert entry.refused_options
        assert entry.mcp_allowlist
        for opt, rule in entry.mcp_allowlist.items():
            assert opt in entry.owned_options
            assert rule.arity >= 0
            assert rule.cap is not None
            assert rule.cap > 0

    exposure = {row[0]: row for row in CONST_MCP_EXPOSURE_TABLE}
    assert ("cloudflare", "service-status") not in exposure
    assert exposure[("gh", "status")][2] is True
    assert exposure[("gh", "label", "list")][2] is True
    assert exposure[("gh", "secret", "list")][2] is True

    assert _detect_porcelain_resource(("status",)) == "graphql"
    assert _detect_porcelain_resource(("label", "list")) == "core"
    assert _detect_porcelain_resource(("secret", "list")) == "core"

    for role in ("planning", "implementation", "review"):
        names = tool_names(role)
        assert "gh_label_list" in names
        assert "gh_status" not in names
        assert "gh_secret_list" not in names


def test_mcp_secret_list_exposes_environment_not_env() -> None:
    """`gh_secret_list` publishes `environment`, not free-text sink name `env`."""
    from devops_cli.ai.mcp import server

    sig_params = set(inspect.signature(server.gh_secret_list).parameters)
    assert "environment" in sig_params
    assert "env" not in sig_params

    tools = {t.name: t for t in asyncio.run(mcp._list_tools())}
    props = tools["gh_secret_list"].parameters.get("properties", {})
    assert "environment" in props
    assert "env" not in props
    assert all(pair[0] != "gh_secret_list" for pair in CONST_MCP_FREE_TEXT_SINK_ALLOWLIST)
