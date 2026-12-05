"""CLI tests for `devops roadmap step docs-audit` (#5155)."""

from __future__ import annotations

import json
import subprocess
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any
from urllib.parse import urlencode

import pytest

from devops_cli.config.constants import CONST_ROADMAP_FINDING_ISSUE_MARKER
from devops_cli.github import rate_limiter
from tests.support.fakes.github import GitHubApiFake, github_json
from tests.support.fakes.process import ProcessAnswer, ProcessCall, ProcessFake

pytestmark = pytest.mark.usefixtures("keyring_store")

Cli = Callable[..., Any]


def test_roadmap_step_help_lists_docs_audit(cli: Cli) -> None:
    """Verify `devops roadmap step --help` lists `docs-audit` (#5155)."""
    result = cli("roadmap", "step", "--help")

    assert result.exit_code == 0
    assert "docs-audit" in result.output


def test_docs_audit_cli_dry_run_sends_no_requests_and_starts_no_tools(
    cli: Cli,
    github_api: GitHubApiFake,
    process_fake: ProcessFake,
) -> None:
    """Verify `--dry-run` prints planned requests and sends 0 network/process calls (#5155)."""
    result = cli("roadmap", "step", "docs-audit", "--repo", "example/project", "--dry-run")

    assert result.exit_code == 0
    assert github_api.requested == []
    assert process_fake.calls == []
    assert "example/project" in result.output


def test_docs_audit_cli_refuses_dry_run_and_confirm(cli: Cli) -> None:
    """Verify `--dry-run` with `--confirm` exits 1 without sending requests (#5155)."""
    result = cli(
        "roadmap", "step", "docs-audit", "--repo", "example/project", "--dry-run", "--confirm"
    )

    assert result.exit_code == 1


def test_docs_audit_cli_refuses_invalid_repo(cli: Cli) -> None:
    """Verify invalid `--repo` without owner/name exits 1 (#5155)."""
    result = cli("roadmap", "step", "docs-audit", "--repo", "invalid-repo")

    assert result.exit_code == 1
    assert "owner/name" in result.output


def test_docs_audit_cli_runs_on_clone_and_writes_json_line(
    cli: Cli,
    github_api: GitHubApiFake,
    process_fake: ProcessFake,
) -> None:
    """Verify live CLI invocation clones via process runner and prints one JSON line (#5155)."""
    rate_limiter.get_github_rate_limiter().update_quota(
        "search", remaining=30, limit=30, reset_epoch=time.time() + 600.0
    )
    query = f'"{CONST_ROADMAP_FINDING_ISSUE_MARKER}" in:body is:issue repo:example/project'
    github_api.route(
        "GET",
        f"/search/issues?{urlencode({'q': query, 'per_page': 100, 'page': 1})}",
        github_json({"total_count": 0, "incomplete_results": False, "items": []}),
    )

    def _clone_side_effect(call: ProcessCall) -> subprocess.CompletedProcess[str]:
        if call.argv[1] == "clone":
            dest = Path(call.argv[-1])
            dest.mkdir(parents=True, exist_ok=True)
            (dest / "README.md").write_text("# Project\n", encoding="utf-8")
        return subprocess.CompletedProcess(call.argv, 0, stdout="", stderr="")

    process_fake.answer("git", ProcessAnswer(side_effect=_clone_side_effect))
    process_fake.answer(
        lambda call: Path(call.argv[0]).name == "rumdl",
        ProcessAnswer(
            returncode=1,
            stdout=json.dumps(
                [
                    {
                        "file": "README.md",
                        "line": 2,
                        "column": 1,
                        "rule": "MD057",
                        "message": "Broken relative link",
                        "severity": "error",
                    }
                ]
            ),
        ),
    )

    result = cli("roadmap", "step", "docs-audit", "--repo", "example/project")

    assert result.exit_code == 0
    payload = json.loads(result.output)
    assert payload["repo"] == "example/project"
    assert isinstance(payload["groups"], list)
    assert [g["check"] for g in payload["groups"]] == ["links"]


def test_docs_audit_cli_exits_1_on_clone_failure(cli: Cli, process_fake: ProcessFake) -> None:
    """Verify CLI catches DevOpsCLIError (e.g. git clone failure) and exits 1 (#5155)."""
    process_fake.answer("git", ProcessAnswer(returncode=128, stderr="fatal: repository not found"))

    result = cli("roadmap", "step", "docs-audit", "--repo", "example/project")

    assert result.exit_code == 1
    assert "clone" in result.output.lower()
