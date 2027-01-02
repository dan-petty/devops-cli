"""Tests for `devops scan agents`."""

from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path

import pytest
from typer.testing import CliRunner

from devops_cli.commands import scan_agents
from devops_cli.main import app
from tests.security.agent_access.sample_repositories import SampleGitHub, safe_repository

runner = CliRunner()


@pytest.fixture
def github(monkeypatch: pytest.MonkeyPatch) -> SampleGitHub:
    """A GitHub that holds a safe sample and one whose branch takes a direct push."""
    samples = SampleGitHub(safe=safe_repository(), open=replace(safe_repository(), rules=[]))
    monkeypatch.setattr(scan_agents, "get_github_session", lambda: samples)
    monkeypatch.setattr(scan_agents, "run_zizmor", lambda _folder: [])
    return samples


def test_the_report_goes_to_stdout_and_to_the_file(github: SampleGitHub, tmp_path: Path) -> None:
    target = tmp_path / "out" / "report.md"
    result = runner.invoke(
        app, ["scan", "agents", "example/safe", "example/open", "--report", str(target)]
    )

    assert result.exit_code == 0, result.output
    assert "1 risk in 2 repositories" in result.stdout
    assert target.read_text(encoding="utf-8") in result.stdout


def test_json_holds_the_findings_and_no_other_text(github: SampleGitHub) -> None:
    result = runner.invoke(app, ["scan", "agents", "example/open", "--json"])

    assert result.exit_code == 0, result.output
    (finding,) = json.loads(result.stdout)["findings"]
    assert (finding["rule"], finding["severity"]) == ("AGT001", "HIGH")


@pytest.mark.parametrize(("threshold", "status"), [("high", 1), ("critical", 0)])
def test_fail_on_sets_the_exit_status(github: SampleGitHub, threshold: str, status: int) -> None:
    result = runner.invoke(app, ["scan", "agents", "example/open", "--fail-on", threshold])

    assert result.exit_code == status, result.output


def test_a_repository_that_was_not_read_fails_the_command(github: SampleGitHub) -> None:
    result = runner.invoke(app, ["scan", "agents", "example/safe", "example/gone"])

    assert result.exit_code == 1
    assert "example/gone" in result.output
    assert "No risk found in 1 repository" in result.stdout


def test_a_dry_run_lists_the_reads_and_sends_none(github: SampleGitHub) -> None:
    result = runner.invoke(app, ["scan", "agents", "example/open", "--dry-run"])

    assert result.exit_code == 0, result.output
    assert "GET repos/example/open/rules/branches/<branch>" in result.stdout
    assert github.reads == []
