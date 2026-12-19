"""Tests for dry-run request plans and classifications across AI rag, analyze, and research commands.

Issue #2244: The dry-run rule (#412) states that a dry run makes no external request and
returns the requests that the real run would make.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from typer.testing import CliRunner

from devops_cli.ai.rag import drift as rag_drift_mod
from devops_cli.ai.rag.drift import RAGDriftReport
from devops_cli.commands.ai_research import (
    analogies_cmd,
    annotate_cmd,
    forage_cmd,
    model_cmd,
    socratic_cmd,
)
from devops_cli.commands.analyze import (
    analyze_branch,
    analyze_main,
    analyze_path,
    analyze_pr,
)
from devops_cli.commands.rag import (
    clear_cmd as rag_clear_cmd,
)
from devops_cli.commands.rag import (
    drift_cmd as rag_drift_cmd,
)
from devops_cli.commands.rag import (
    index_cmd as rag_index_cmd,
)
from devops_cli.commands.rag import (
    ingest_cmd as rag_ingest_cmd,
)
from devops_cli.commands.rag import (
    query as rag_query_cmd,
)
from devops_cli.commands.rag import (
    rag_main,
)
from devops_cli.commands.rag import (
    status_cmd as rag_status_cmd,
)
from devops_cli.main import app
from tests.support.dry_run_classes import misclassified

pytestmark = [pytest.mark.usefixtures("refuse_requests"), pytest.mark.live("git")]

runner = CliRunner()

REQUEST_PLAN_COMMANDS = [
    ("ai analyze branch", analyze_branch, ["ai", "analyze", "branch", "--dry-run"]),
    ("ai analyze path", analyze_path, ["ai", "analyze", "path", ".", "--dry-run"]),
    ("ai analyze pr", analyze_pr, ["ai", "analyze", "pr", "123", "--dry-run"]),
    ("ai rag clear", rag_clear_cmd, ["ai", "rag", "clear", "--force", "--dry-run"]),
    ("ai rag drift", rag_drift_cmd, ["ai", "rag", "drift", "--dry-run"]),
    ("ai rag index", rag_index_cmd, ["ai", "rag", "index", "--dry-run"]),
    ("ai rag ingest", rag_ingest_cmd, ["ai", "rag", "ingest", "--dry-run"]),
    ("ai rag query", rag_query_cmd, ["ai", "rag", "query", "search test", "--dry-run"]),
    ("ai rag status", rag_status_cmd, ["ai", "rag", "status", "--dry-run"]),
    (
        "ai research analogies",
        analogies_cmd,
        ["ai", "research", "analogies", "--query", "concept", "--dry-run"],
    ),
    ("ai research model", model_cmd, ["ai", "research", "model", "qwen", "--dry-run"]),
    ("ai research socratic", socratic_cmd, ["ai", "research", "socratic", "question", "--dry-run"]),
]

IN_PLACE_COMMANDS = [
    ("ai analyze", analyze_main, ["--dry-run", "ai", "analyze", "--explain"]),
    ("ai rag", rag_main, ["--dry-run", "ai", "rag", "--explain"]),
    (
        "ai research annotate",
        annotate_cmd,
        ["--dry-run", "ai", "research", "annotate", "README.md"],
    ),
]
"""The no-external-request commands that run on this checkout."""

FORAGE_COMMAND = (
    "ai research forage",
    forage_cmd,
    ["--dry-run", "ai", "research", "forage", "pyproject.toml"],
)
"""Forage crawls the repository and reads the git history of each file it visits, so its test
gives it a directory of one file with `--repo`."""

NO_EXTERNAL_REQUEST_COMMANDS = [*IN_PLACE_COMMANDS, FORAGE_COMMAND]


def test_commands_carry_their_dry_run_class() -> None:
    """Commands that call a model, an index or GitHub carry request-plan; local ones no-external-request."""
    assert misclassified(REQUEST_PLAN_COMMANDS, "request-plan") == {}
    assert misclassified(NO_EXTERNAL_REQUEST_COMMANDS, "no-external-request") == {}


@pytest.mark.parametrize("name,callback,argv", REQUEST_PLAN_COMMANDS)
def test_request_plan_commands_run_cleanly(name: str, callback: Any, argv: list[str]) -> None:
    """Execute each request-plan command with --dry-run and verify clean exit and plan output."""
    result = runner.invoke(app, argv)
    assert result.exit_code == 0, f"{name} failed with {result.output}"
    assert "Plan for" in result.output, (
        f"Expected 'Plan for' header in {name} output, got: {result.output}"
    )


@pytest.mark.parametrize("name,callback,argv", IN_PLACE_COMMANDS)
def test_no_external_request_commands_run(name: str, callback: Any, argv: list[str]) -> None:
    """Test commands classified as no-external-request run normally without error."""
    result = runner.invoke(app, argv)
    assert result.exit_code == 0, f"{name} failed with {result.output}"


def test_forage_dry_run_runs_on_the_repository_it_is_given(tmp_path: Path) -> None:
    """The forage dry run runs normally on a directory of one file that `--repo` names."""
    (tmp_path / "pyproject.toml").write_text('[project]\nname = "example"\n', encoding="utf-8")
    name, _, argv = FORAGE_COMMAND

    result = runner.invoke(app, [*argv, "--repo", str(tmp_path)])

    assert result.exit_code == 0, f"{name} failed with {result.output}"


def test_ai_rag_drift_dry_run_json_format(tmp_path: Path) -> None:
    """Verify json output format for rag drift dry run."""
    res_drift = runner.invoke(
        app,
        ["ai", "rag", "drift", str(tmp_path), "--dry-run", "--json"],
    )
    assert res_drift.exit_code == 0
    assert '"dry_run": true' in res_drift.output


@pytest.mark.parametrize(
    "argv",
    [
        ["ai", "ingest", "--help"],
        ["ai", "audit-library-usage", "--help"],
    ],
)
def test_removed_ai_ingest_and_library_audit_commands_are_absent(argv: list[str]) -> None:
    """`devops ai ingest` and `devops ai audit-library-usage` are removed (#8437)."""
    result = runner.invoke(app, argv)
    assert result.exit_code == 2
    assert "No such command" in result.output


def test_rag_drift_repo_option_names_the_project(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """`--repo owner/name` names the project of the drift report, not the directory of the checkout."""
    built: dict[str, Any] = {}

    class RecordingDetector:
        """Record the keyword arguments that the command gives the drift detector."""

        def __init__(self, **kwargs: Any) -> None:
            built.update(kwargs)

        def detect_and_sync(self, auto_sync: bool = False) -> RAGDriftReport:
            """Return a clean report of the project that the command named."""
            return RAGDriftReport(
                root_dir=str(tmp_path),
                project=str(built["project"]),
                total_files=1,
                synced_files=1,
            )

    monkeypatch.setattr(rag_drift_mod, "RAGDriftDetector", RecordingDetector)

    result = runner.invoke(app, ["ai", "rag", "drift", str(tmp_path), "--repo", "example/roadmap"])

    assert result.exit_code == 0, result.output
    assert built["project"] == "example/roadmap"
    assert "Project: example/roadmap" in result.output


def test_plan_ai_targets_with_openai_provider(monkeypatch: pytest.MonkeyPatch) -> None:
    """Verify embedding and chat targets resolve properly with openai provider."""
    from devops_cli.ai.ai_plans import _get_llm_chat_target, _get_llm_embedding_target

    monkeypatch.setenv("DEVOPS_CLI_AI_PROVIDER", "openai")
    monkeypatch.setenv("DEVOPS_CLI_AI_API_BASE_URL", "https://api.example.com/v1")

    assert _get_llm_chat_target() == "https://api.example.com/v1/chat/completions"
    assert _get_llm_embedding_target() == "https://api.example.com/v1/embeddings"
