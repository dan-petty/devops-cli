"""Tests for devops_cli.roadmap.steps.docs_audit: docs audit roadmap step (#5155)."""

from __future__ import annotations

import json
import logging
import re
import subprocess
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, get_type_hints
from urllib.parse import urlencode

import pytest

from devops_cli.config.constants import CONST_ROADMAP_FINDING_ISSUE_MARKER
from devops_cli.config.defaults import RowMode
from devops_cli.config.settings import RoadmapConfig
from devops_cli.exceptions.tools import DependencyError
from devops_cli.github import rate_limiter
from devops_cli.github.repo_ref import RepoRef, ServiceRow
from devops_cli.roadmap.finding_issues import FindingCategory, format_finding_marker, group_key_hash
from devops_cli.roadmap.intake.intake import NewCandidate
from tests.support.fakes.github import GitHubApiFake, github_json
from tests.support.fakes.process import ProcessAnswer, ProcessCall, ProcessFake
from tests.support.fakes.roadmap_store import InMemoryRoadmapStore

docs_audit_module: Any = None
try:
    from devops_cli.roadmap.steps import docs_audit as loaded_docs_audit

    docs_audit_module = loaded_docs_audit
except ImportError:
    pass

pytestmark = pytest.mark.usefixtures("keyring_store")

REPO = "example/project"


@pytest.fixture(autouse=True)
def _seed_quotas(github_api: GitHubApiFake) -> None:
    """Seed fake GitHub quotas and default finding-issues search route."""
    limiter = rate_limiter.get_github_rate_limiter()
    limiter.update_quota("search", remaining=30, limit=30, reset_epoch=time.time() + 600.0)
    limiter.update_quota("core", remaining=5000, limit=5000, reset_epoch=time.time() + 3600.0)
    query = f'"{CONST_ROADMAP_FINDING_ISSUE_MARKER}" in:body is:issue repo:{REPO}'
    github_api.route(
        "GET",
        f"/search/issues?{urlencode({'q': query, 'per_page': 100, 'page': 1})}",
        github_json({"total_count": 0, "incomplete_results": False, "items": []}),
    )


def _allow_open_search_empty(github_api: GitHubApiFake) -> None:
    _ = github_api


def _snapshot_tree(root: Path) -> dict[Path, str]:
    return {
        p.relative_to(root): p.read_text(encoding="utf-8")
        for p in sorted(root.rglob("*"))
        if p.is_file()
    }


def _match_bin(name: str) -> Any:
    return lambda call: Path(call.argv[0]).name == name


def test_docs_audit_mode_defaults_to_plan() -> None:
    """Verify `roadmap.docs_audit.mode` exists on RoadmapConfig and defaults to `plan` (#5155)."""
    config = RoadmapConfig()
    hints = get_type_hints(type(config.docs_audit))

    assert config.docs_audit.mode == "plan"
    assert hints["mode"] is RowMode


def test_three_defects_give_three_groups(
    github_api: GitHubApiFake,
    process_fake: ProcessFake,
    tmp_path: Path,
) -> None:
    """One broken link, one lint defect, and one stale generated page give 3 groups (#5155)."""
    assert docs_audit_module is not None
    (tmp_path / "docs").mkdir()
    (tmp_path / "docs" / "guide.md").write_text("# Guide\n", encoding="utf-8")
    (tmp_path / "docs" / "CLI_REFERENCE.md").write_text("# CLI\n", encoding="utf-8")
    (tmp_path / "src" / "devops_cli").mkdir(parents=True)

    rumdl_payload = json.dumps(
        [
            {
                "file": "docs/guide.md",
                "line": 3,
                "column": 1,
                "rule": "MD057",
                "message": "Relative link 'missing.md' does not exist",
                "severity": "error",
            },
            {
                "file": "docs/guide.md",
                "line": 7,
                "column": 4,
                "rule": "MD038",
                "message": "Spaces inside code span elements",
                "severity": "warning",
            },
        ]
    )
    stale_stdout = json.dumps(
        {
            "version": 1,
            "defects": [
                {
                    "path": "docs/CLI_REFERENCE.md",
                    "line": None,
                    "rule": "stale-generated-doc",
                    "message": (
                        "Out-of-date documentation file: docs/CLI_REFERENCE.md "
                        "differs from generated content."
                    ),
                }
            ],
        }
    )
    process_fake.answer(_match_bin("rumdl"), ProcessAnswer(returncode=1, stdout=rumdl_payload))
    process_fake.answer(
        _match_bin("uv"),
        ProcessAnswer(
            side_effect=lambda call: (
                subprocess.CompletedProcess(call.argv, 1, stdout=stale_stdout, stderr="")
                if "check" in call.argv
                else subprocess.CompletedProcess(
                    call.argv,
                    0,
                    stdout=json.dumps(
                        {"version": "1.0", "groups": [], "env_vars": [], "mcp_tools": []}
                    ),
                    stderr="",
                )
                if "generate" in call.argv
                else subprocess.CompletedProcess(
                    call.argv, 2, stdout="", stderr="No such command 'drift'"
                )
            )
        ),
    )
    _allow_open_search_empty(github_api)

    result = docs_audit_module.run_docs_audit(REPO, clone_dir=tmp_path, mode="plan")
    checks = sorted(group.check for group in result.groups)

    assert len(result.groups) == 3
    assert checks == ["links", "markdown-lint", "stale-docs"]


def test_repository_with_no_markdown_gives_zero_groups(
    github_api: GitHubApiFake,
    process_fake: ProcessFake,
    tmp_path: Path,
) -> None:
    """Repository without `docs/` or root Markdown files gives 0 groups and no rumdl call (#5155)."""
    assert docs_audit_module is not None
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "app.py").write_text("x = 1\n", encoding="utf-8")
    _allow_open_search_empty(github_api)

    result = docs_audit_module.run_docs_audit(REPO, clone_dir=tmp_path, mode="plan")

    assert result.groups == ()
    assert process_fake.calls == []


def test_code_with_no_doc_from_generator_json(
    github_api: GitHubApiFake,
    process_fake: ProcessFake,
    tmp_path: Path,
) -> None:
    """Empty summary or description in generator JSON produces `code-with-no-doc` group (#5155)."""
    assert docs_audit_module is not None
    clone_dir = tmp_path / "clone"
    (clone_dir / "src" / "devops_cli").mkdir(parents=True)

    schema_json = json.dumps(
        {
            "version": "1.0",
            "groups": [
                {
                    "name": "demo",
                    "module_path": "devops_cli.commands.demo",
                    "summary": "Demo group",
                    "description": "Demo group",
                    "commands": [
                        {
                            "name": "orphan",
                            "full_path": "devops demo orphan",
                            "summary": "",
                            "description": "",
                            "usage": "",
                            "params": [
                                {"name": "help", "description": ""},
                                {"name": "flag", "description": "", "hidden": False},
                                {"name": "secret", "description": "", "hidden": True},
                            ],
                            "subcommands": [
                                {
                                    "name": "sub",
                                    "full_path": "devops demo orphan sub",
                                    "summary": "",
                                    "description": "Sub",
                                    "params": [],
                                    "subcommands": [],
                                    "hidden": False,
                                },
                                {
                                    "name": "hidden-sub",
                                    "full_path": "devops demo orphan hidden",
                                    "summary": "",
                                    "description": "",
                                    "params": [],
                                    "subcommands": [],
                                    "hidden": True,
                                },
                            ],
                            "hidden": False,
                        }
                    ],
                }
            ],
            "env_vars": [{"env_var": "DEVOPS_EMPTY", "description": ""}],
            "mcp_tools": [{"name": "ai_empty", "description": ""}],
            "metrics": [{"name": "devops_empty_metric", "description": ""}],
        }
    )

    def _uv_answer(call: ProcessCall) -> subprocess.CompletedProcess[str]:
        if "generate" in call.argv:
            out_dir = Path(call.argv[call.argv.index("--output-dir") + 1])
            assert not out_dir.is_relative_to(clone_dir)
            out_dir.mkdir(parents=True, exist_ok=True)
            (out_dir / "cli_schema.json").write_text(schema_json, encoding="utf-8")
            return subprocess.CompletedProcess(call.argv, 0, stdout="", stderr="")
        if "drift" in call.argv:
            return subprocess.CompletedProcess(
                call.argv, 2, stdout="", stderr="No such command 'drift'"
            )
        return subprocess.CompletedProcess(
            call.argv, 0, stdout=json.dumps({"version": 1, "defects": []}), stderr=""
        )

    process_fake.answer(_match_bin("uv"), ProcessAnswer(side_effect=_uv_answer))
    _allow_open_search_empty(github_api)

    result = docs_audit_module.run_docs_audit(REPO, clone_dir=clone_dir, mode="plan")
    keys = [g.key for g in result.groups]

    assert all(g.check == "code-with-no-doc" for g in result.groups)
    assert all(
        g.normalized_category() is FindingCategory.MISSING_FUNCTIONALITY for g in result.groups
    )
    assert "devops demo orphan" in keys
    assert "devops demo orphan sub" in keys
    assert "devops demo orphan hidden" not in keys
    assert "DEVOPS_EMPTY" in keys
    assert "ai_empty" in keys
    assert "devops_empty_metric" in keys


def test_plan_mode_writes_nothing_and_on_mode_reconciles_and_updates(
    github_api: GitHubApiFake,
    process_fake: ProcessFake,
    roadmap_store: InMemoryRoadmapStore,
    tmp_path: Path,
) -> None:
    """`plan` writes 0 issues and touches no clone files; `on` creates then edits on second run (#5155)."""
    assert docs_audit_module is not None
    clone_dir = tmp_path / "clone"
    clone_dir.mkdir()
    (clone_dir / "README.md").write_text("# Project\n", encoding="utf-8")
    before_tree = _snapshot_tree(clone_dir)

    rumdl_payload = json.dumps(
        [
            {
                "file": "README.md",
                "line": 2,
                "column": 1,
                "rule": "MD057",
                "message": "Relative link 'broken.md' does not exist",
                "severity": "error",
            }
        ]
    )
    process_fake.answer(_match_bin("rumdl"), ProcessAnswer(returncode=1, stdout=rumdl_payload))
    _allow_open_search_empty(github_api)

    key_hash = group_key_hash(REPO, "links", "README.md")
    existing_body = (
        f"{format_finding_marker(job='docs-audit', check='links', key_hash=key_hash, findings_hash='0' * 64, misses=0)}\n"
        "Old body"
    )
    issue_number = roadmap_store.seed_issue("fix(docs): broken link", body=existing_body)
    filed: list[NewCandidate] = []

    def fake_filer(candidate: NewCandidate) -> int:
        filed.append(candidate)
        return issue_number

    plan_res = docs_audit_module.run_docs_audit(
        REPO, clone_dir=clone_dir, mode="plan", confirm=True, filer=fake_filer
    )
    assert filed == []
    assert plan_res.plan is not None
    assert plan_res.plan.filed == ()
    assert _snapshot_tree(clone_dir) == before_tree
    assert all(req.startswith("GET ") for req in github_api.requested)

    # First active write creates the issue.
    on_res = docs_audit_module.run_docs_audit(
        REPO, clone_dir=clone_dir, mode="on", confirm=True, filer=fake_filer
    )
    assert len(filed) == 1
    assert on_res.plan is not None
    assert on_res.plan.filed[0][1] == issue_number

    # Second run finds changed finding digest on existing open issue -> edits issue body.
    rumdl_updated = json.dumps(
        [
            {
                "file": "README.md",
                "line": 4,
                "column": 1,
                "rule": "MD051",
                "message": "Anchor '#missing' does not exist",
                "severity": "error",
            }
        ]
    )
    process_fake.answer(_match_bin("rumdl"), ProcessAnswer(returncode=1, stdout=rumdl_updated))
    query = f'"{CONST_ROADMAP_FINDING_ISSUE_MARKER}" in:body is:issue repo:{REPO}'
    github_api.route(
        "GET",
        f"/search/issues?{urlencode({'q': query, 'per_page': 100, 'page': 1})}",
        github_json(
            {
                "total_count": 1,
                "incomplete_results": False,
                "items": [{"number": issue_number, "state": "open", "body": existing_body}],
            }
        ),
    )

    second_res = docs_audit_module.run_docs_audit(
        REPO, clone_dir=clone_dir, mode="on", confirm=True, filer=fake_filer
    )
    assert len(filed) == 1
    assert second_res.plan is not None
    assert second_res.plan.edited == (issue_number,)
    assert any(
        w.operation == "write_issue_body" and w.number == issue_number
        for w in roadmap_store.job_writes()
    )
    assert not any(
        req.startswith("PATCH ") and req.endswith(f"/repos/{REPO}/issues/{issue_number}")
        for req in github_api.requested
    )


def test_dry_run_sends_zero_requests_and_runs_no_tools(
    github_api: GitHubApiFake,
    process_fake: ProcessFake,
) -> None:
    """`--dry-run` / `dry_run=True` issues 0 network requests, 0 clones, and 0 tool calls (#5155)."""
    assert docs_audit_module is not None

    dry_res = docs_audit_module.run_docs_audit(REPO, dry_run=True)

    assert dry_res.dry_run is True
    assert len(dry_res.requests) > 0
    assert github_api.requested == []
    assert process_fake.calls == []


def test_vale_checks_hand_written_documents_only(
    github_api: GitHubApiFake,
    process_fake: ProcessFake,
    tmp_path: Path,
) -> None:
    """When `.vale.ini` exists, Vale receives hand-written files only, never generated docs (#5155)."""
    assert docs_audit_module is not None
    (tmp_path / ".vale.ini").write_text(
        "StylesPath = .vale/styles\nMinAlertLevel = suggestion\n", encoding="utf-8"
    )
    (tmp_path / "README.md").write_text("# Hand written\n", encoding="utf-8")
    (tmp_path / "docs").mkdir()
    (tmp_path / "docs" / "CLI_REFERENCE.md").write_text("# Generated CLI Ref\n", encoding="utf-8")

    process_fake.answer(_match_bin("rumdl"), ProcessAnswer(returncode=0, stdout="[]"))
    vale_out = json.dumps(
        {
            "README.md": [
                {
                    "Check": "STE.SentenceLength",
                    "Message": "Use at most 25 words.",
                    "Severity": "suggestion",
                    "Line": 1,
                }
            ]
        }
    )
    process_fake.answer(_match_bin("vale"), ProcessAnswer(returncode=0, stdout=vale_out))
    _allow_open_search_empty(github_api)

    result = docs_audit_module.run_docs_audit(REPO, clone_dir=tmp_path, mode="plan")
    vale_calls = [call for call in process_fake.calls if Path(call.argv[0]).name == "vale"]

    assert len(vale_calls) == 1
    assert "README.md" in vale_calls[0].argv
    assert "docs/CLI_REFERENCE.md" not in vale_calls[0].argv
    assert [g.check for g in result.groups] == ["style"]


def test_repo_markdown_config_precedence_and_fixed_globs(
    github_api: GitHubApiFake,
    process_fake: ProcessFake,
    tmp_path: Path,
) -> None:
    """Repo config omits `--config`; missing config enables the `#4899` rules with `--no-config`,
    which writes no config file, so rumdl names each page by its path in the repository; fixed
    globs pick docs + root md (#5155, #9518)."""
    assert docs_audit_module is not None
    repo_with_cfg = tmp_path / "with_cfg"
    (repo_with_cfg / "docs").mkdir(parents=True)
    (repo_with_cfg / ".rumdl.toml").write_text('[global]\nenable = ["MD001"]\n', encoding="utf-8")
    (repo_with_cfg / "docs" / "guide.md").write_text("# Guide\n", encoding="utf-8")
    (repo_with_cfg / "README.md").write_text("# Readme\n", encoding="utf-8")
    (repo_with_cfg / "notes").mkdir()
    (repo_with_cfg / "notes" / "skip.md").write_text("# Skip\n", encoding="utf-8")

    process_fake.answer(_match_bin("rumdl"), ProcessAnswer(returncode=0, stdout="[]"))
    _allow_open_search_empty(github_api)

    docs_audit_module.run_docs_audit(REPO, clone_dir=repo_with_cfg, mode="plan")
    cfg_call = next(c for c in process_fake.calls if Path(c.argv[0]).name == "rumdl")
    assert "--config" not in cfg_call.argv
    assert "-c" not in cfg_call.argv
    assert "docs/guide.md" in cfg_call.argv
    assert "README.md" in cfg_call.argv
    assert "notes/skip.md" not in cfg_call.argv

    # Now a repo without any rumdl/markdownlint config: the rules come from the options.
    repo_no_cfg = tmp_path / "no_cfg"
    (repo_no_cfg / "docs").mkdir(parents=True)
    (repo_no_cfg / "docs" / "guide.md").write_text("# Guide\n", encoding="utf-8")
    docs_audit_module.run_docs_audit(REPO, clone_dir=repo_no_cfg, mode="plan")
    no_cfg_call = [c for c in process_fake.calls if Path(c.argv[0]).name == "rumdl"][1]
    assert ("--config" in no_cfg_call.argv, no_cfg_call.argv[4:7]) == (
        False,
        ("--no-config", "--enable", "MD038,MD051,MD057"),
    )


def test_non_devops_cli_repo_and_conditional_drift(
    github_api: GitHubApiFake,
    process_fake: ProcessFake,
    tmp_path: Path,
) -> None:
    """Repos without `src/devops_cli/` skip uv docs checks; drift runs only when `devops docs drift` exists (#5155)."""
    assert docs_audit_module is not None
    plain_repo = tmp_path / "plain"
    plain_repo.mkdir()
    (plain_repo / "README.md").write_text("# Plain\n", encoding="utf-8")
    process_fake.answer(_match_bin("rumdl"), ProcessAnswer(returncode=0, stdout="[]"))
    _allow_open_search_empty(github_api)

    plain_res = docs_audit_module.run_docs_audit(REPO, clone_dir=plain_repo, mode="plan")
    assert plain_res.groups == ()
    assert not any(Path(c.argv[0]).name == "uv" for c in process_fake.calls)

    # Repo with `src/devops_cli/` AND working `devops docs drift` returning 1 finding.
    cli_repo = tmp_path / "devops"
    (cli_repo / "src" / "devops_cli").mkdir(parents=True)

    drift_json = json.dumps(
        {"findings": [{"page": "docs/GUIDE.md", "rule": "drift", "message": "Stale example"}]}
    )

    def _uv_with_drift(call: ProcessCall) -> subprocess.CompletedProcess[str]:
        if "drift" in call.argv:
            if "--help" in call.argv:
                return subprocess.CompletedProcess(
                    call.argv, 0, stdout="Usage: devops docs drift", stderr=""
                )
            return subprocess.CompletedProcess(call.argv, 1, stdout=drift_json, stderr="")
        if "generate" in call.argv:
            return subprocess.CompletedProcess(
                call.argv,
                0,
                stdout=json.dumps(
                    {"version": "1.0", "groups": [], "env_vars": [], "mcp_tools": []}
                ),
                stderr="",
            )
        return subprocess.CompletedProcess(
            call.argv, 0, stdout=json.dumps({"version": 1, "defects": []}), stderr=""
        )

    process_fake.answer(_match_bin("uv"), ProcessAnswer(side_effect=_uv_with_drift))
    drift_res = docs_audit_module.run_docs_audit(REPO, clone_dir=cli_repo, mode="plan")
    assert [g.check for g in drift_res.groups] == ["drift"]
    assert drift_res.groups[0].key == "docs/GUIDE.md"


def test_missing_rumdl_raises_dependency_error(
    github_api: GitHubApiFake,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Missing `rumdl` binary raises `DependencyError` naming `rumdl` (#5155)."""
    assert docs_audit_module is not None
    (tmp_path / "README.md").write_text("# Doc\n", encoding="utf-8")
    monkeypatch.setenv("PATH", str(tmp_path))
    _allow_open_search_empty(github_api)

    with pytest.raises(DependencyError, match="rumdl"):
        docs_audit_module.run_docs_audit(REPO, clone_dir=tmp_path, mode="plan")


def test_mode_off_pyproject_config_and_clone_errors(
    github_api: GitHubApiFake,
    process_fake: ProcessFake,
    tmp_path: Path,
) -> None:
    """Cover mode=off, pyproject [tool.rumdl], invalid project.toml, a stale page, and clone errors (#5155)."""
    from devops_cli.exceptions import GitOperationError

    assert docs_audit_module is not None
    off_dry = docs_audit_module.dry_run_docs_audit(REPO, mode="off")
    off_live = docs_audit_module.run_docs_audit(REPO, mode="off")
    assert off_dry.requests == ()
    assert off_live.groups == ()

    repo_py = tmp_path / "py"
    (repo_py / ".devops").mkdir(parents=True)
    (repo_py / ".devops" / "project.toml").write_text("not = [valid\n", encoding="utf-8")
    (repo_py / "pyproject.toml").write_text("[tool.rumdl]\nenable = []\n", encoding="utf-8")
    (repo_py / ".vale.ini").write_text("StylesPath = .vale/styles\n", encoding="utf-8")
    (repo_py / "README.md").write_text("# Doc\n", encoding="utf-8")
    (repo_py / "src" / "devops_cli").mkdir(parents=True)

    process_fake.answer(_match_bin("rumdl"), ProcessAnswer(returncode=0, stdout="[]"))
    process_fake.answer(_match_bin("vale"), ProcessAnswer(returncode=0, stdout="{}"))
    process_fake.answer(_match_bin("uv"), ProcessAnswer(side_effect=_uv_answers()))
    _allow_open_search_empty(github_api)

    res = docs_audit_module.run_docs_audit(REPO, clone_dir=repo_py, mode="plan")
    rumdl_call = next(c for c in process_fake.calls if Path(c.argv[0]).name == "rumdl")
    assert "--config" not in rumdl_call.argv
    assert [(g.check, g.key) for g in res.groups] == [("stale-docs", "docs/CLI_REFERENCE.md")]

    process_fake.answer("git", ProcessAnswer(returncode=128, stderr="clone fatal"))
    with pytest.raises(GitOperationError, match="clone fatal"):
        docs_audit_module.run_docs_audit(REPO, mode="plan")


def _uv_answers(
    **overrides: subprocess.CompletedProcess[str],
) -> Any:
    """The answers of `uv run devops docs ...` in a clone of devops-cli: `check` finds one stale
    page, `generate` prints an empty schema, and the clone has no `drift`. `overrides` replaces
    the answer of one subcommand."""
    answers = {
        "check": subprocess.CompletedProcess(
            [],
            1,
            stdout=json.dumps(
                {
                    "version": 1,
                    "defects": [
                        {
                            "path": "docs/CLI_REFERENCE.md",
                            "line": None,
                            "rule": "stale-generated-doc",
                            "message": (
                                "Out-of-date documentation file: docs/CLI_REFERENCE.md "
                                "differs from generated content."
                            ),
                        }
                    ],
                }
            ),
            stderr="",
        ),
        "generate": subprocess.CompletedProcess([], 0, stdout=json.dumps({"groups": []})),
        "drift": subprocess.CompletedProcess([], 2, stdout="", stderr="No such command 'drift'."),
        **overrides,
    }

    def answer(call: ProcessCall) -> subprocess.CompletedProcess[str]:
        found = answers[call.argv[4]]
        return subprocess.CompletedProcess(call.argv, found.returncode, found.stdout, found.stderr)

    return answer


def _failed(
    returncode: int, stdout: str = "", stderr: str = ""
) -> subprocess.CompletedProcess[str]:
    return subprocess.CompletedProcess([], returncode, stdout=stdout, stderr=stderr)


# Vale writes a runtime error to stderr as indented JSON and exits 2, so its last line is `}`.
_VALE_TEXT = "The StylesPath 'repo/missing-styles' doesn't exist."
_VALE_ERROR = json.dumps(
    {"Line": 1, "Path": "repo/.vale.ini", "Text": _VALE_TEXT, "Code": "E201", "Span": 14},
    indent=2,
)


@pytest.mark.parametrize(
    ("rumdl", "vale", "uv", "named"),
    [
        (ProcessAnswer(stdout="{}"), ProcessAnswer(stdout="{}"), {}, "rumdl"),
        (ProcessAnswer(returncode=1, stdout="not-json"), ProcessAnswer(stdout="{}"), {}, "rumdl"),
        (
            ProcessAnswer(returncode=2, stderr="Error: Failed to find markdown files"),
            ProcessAnswer(stdout="{}"),
            {},
            "Failed to find markdown files",
        ),
        (
            ProcessAnswer(stdout="[]"),
            ProcessAnswer(returncode=2, stderr=_VALE_ERROR),
            {},
            re.escape('vale failed (exit code 2): { "Line": 1,') + ".*" + re.escape(_VALE_TEXT),
        ),
        (ProcessAnswer(stdout="[]"), ProcessAnswer(stdout="not-json"), {}, "vale"),
        (
            ProcessAnswer(stdout="[]"),
            ProcessAnswer(stdout="{}"),
            {"check": _failed(2, stderr="  Caused by: Connection refused (os error 111)")},
            "Connection refused",
        ),
        (
            ProcessAnswer(stdout="[]"),
            ProcessAnswer(stdout="{}"),
            {"check": _failed(1, stderr="Traceback (most recent call last):\nRuntimeError: boom")},
            "devops docs check printed no JSON .*RuntimeError: boom",
        ),
        (
            ProcessAnswer(stdout="[]"),
            ProcessAnswer(stdout="{}"),
            {"check": _failed(1, stdout="not-json")},
            "devops docs check printed no JSON",
        ),
        (
            ProcessAnswer(stdout="[]"),
            ProcessAnswer(stdout="{}"),
            {"generate": _failed(1, stderr="error: the build failed")},
            "the build failed",
        ),
        (
            ProcessAnswer(stdout="[]"),
            ProcessAnswer(stdout="{}"),
            {"generate": _failed(0, stdout="{bad")},
            "devops docs generate",
        ),
        (
            ProcessAnswer(stdout="[]"),
            ProcessAnswer(stdout="{}"),
            {"drift": _failed(1, stderr="ModuleNotFoundError: No module named 'devops_cli'")},
            "No module named",
        ),
    ],
    ids=[
        "rumdl-prints-no-list",
        "rumdl-prints-no-json",
        "rumdl-fails",
        "vale-fails",
        "vale-prints-no-json",
        "docs-check-exits-2",
        "docs-check-crashes",
        "docs-check-prints-no-json",
        "docs-generate-fails",
        "docs-generate-prints-no-json",
        "drift-probe-fails",
    ],
)
def test_a_failed_check_tool_stops_the_audit_with_an_error_that_names_it(
    github_api: GitHubApiFake,
    process_fake: ProcessFake,
    tmp_path: Path,
    rumdl: ProcessAnswer,
    vale: ProcessAnswer,
    uv: dict[str, subprocess.CompletedProcess[str]],
    named: str,
) -> None:
    """A check tool that fails, or whose output does not parse, stops the run with an error that
    names the tool or its last line. The run gives no finding of the error and no clean audit
    (#9519)."""
    from devops_cli.exceptions.tools import ToolExecutionError

    assert docs_audit_module is not None
    (tmp_path / ".vale.ini").write_text("StylesPath = .vale/styles\n", encoding="utf-8")
    (tmp_path / "README.md").write_text("# Doc\n", encoding="utf-8")
    (tmp_path / "src" / "devops_cli").mkdir(parents=True)
    process_fake.answer(_match_bin("rumdl"), rumdl)
    process_fake.answer(_match_bin("vale"), vale)
    process_fake.answer(_match_bin("uv"), ProcessAnswer(side_effect=_uv_answers(**uv)))
    _allow_open_search_empty(github_api)

    with pytest.raises(ToolExecutionError, match=named):
        docs_audit_module.run_docs_audit(REPO, clone_dir=tmp_path, mode="plan")


_URL_PASSWORD = "Zq7xLm2Pv9Rt4Kw8"


def test_a_failed_tool_error_masks_a_secret_that_crosses_the_cut_of_its_output(
    github_api: GitHubApiFake, process_fake: ProcessFake, tmp_path: Path
) -> None:
    """The error of a failed check tool holds the end of its output. A URL password that the cut
    of that end separates from its `https://user` prefix is masked all the same (#8889)."""
    from devops_cli.exceptions.tools import ToolExecutionError

    assert docs_audit_module is not None
    tail = f":{_URL_PASSWORD}@example.com/repo failed"
    tail += " " + "b" * (docs_audit_module._TOOL_OUTPUT_TAIL_CHARS - len(tail) - 1)
    stderr = "error: " + "a" * 400 + " https://user" + tail
    (tmp_path / "README.md").write_text("# Doc\n", encoding="utf-8")
    process_fake.answer(_match_bin("rumdl"), ProcessAnswer(returncode=2, stderr=stderr))
    _allow_open_search_empty(github_api)

    with pytest.raises(ToolExecutionError, match="rumdl failed") as caught:
        docs_audit_module.run_docs_audit(REPO, clone_dir=tmp_path, mode="plan")

    assert _URL_PASSWORD not in str(caught.value)


_KEY_BODY = "MIIBVQIBADANBgkqhkiG9w0BAQEFAASCAT8wggE7AgEAAkEA"


@pytest.mark.parametrize("keyword", ["secret", "token", "password:"])
def test_a_failed_tool_error_masks_a_private_key_on_the_lines_after_a_keyword(
    github_api: GitHubApiFake, process_fake: ProcessFake, tmp_path: Path, keyword: str
) -> None:
    """The masker reads a keyword and its value on one line. The error puts the output of a failed
    tool on one line only after the mask, so a keyword at the end of a line does not take the
    marker of the next private key as its value and leave the key body unmasked (#8889)."""
    from devops_cli.exceptions.tools import ToolExecutionError

    assert docs_audit_module is not None
    stderr = (
        f"error: could not read the {keyword}\n"
        "-----BEGIN " + "OPENSSH PRIVATE KEY-----\n"
        f"{_KEY_BODY}\n"
        "-----END " + "OPENSSH PRIVATE KEY-----\n"
    )
    (tmp_path / "README.md").write_text("# Doc\n", encoding="utf-8")
    process_fake.answer(_match_bin("rumdl"), ProcessAnswer(returncode=2, stderr=stderr))
    _allow_open_search_empty(github_api)

    with pytest.raises(ToolExecutionError, match="rumdl failed") as caught:
        docs_audit_module.run_docs_audit(REPO, clone_dir=tmp_path, mode="plan")

    assert _KEY_BODY not in str(caught.value)


def test_a_docs_check_defect_of_another_kind_gives_a_finding_of_its_page(
    github_api: GitHubApiFake,
    process_fake: ProcessFake,
    tmp_path: Path,
) -> None:
    """`devops docs check --format json` exits 1 with defect records. A `code-span-path` record
    gives a finding with its rule and location next to a stale generated page (#9546)."""
    assert docs_audit_module is not None
    (tmp_path / "README.md").write_text("# Doc\n", encoding="utf-8")
    (tmp_path / "src" / "devops_cli").mkdir(parents=True)
    defect = "docs/TESTING.md:295: code-span path 'src/devops_cli/not_there_xyz.py' does not exist in git"
    stale_msg = (
        "Out-of-date documentation file: docs/CLI_REFERENCE.md differs from generated content."
    )
    check = _failed(
        1,
        stdout=json.dumps(
            {
                "version": 1,
                "defects": [
                    {
                        "path": "docs/TESTING.md",
                        "line": 295,
                        "rule": "code-span-path",
                        "message": defect,
                    },
                    {
                        "path": "docs/CLI_REFERENCE.md",
                        "line": None,
                        "rule": "stale-generated-doc",
                        "message": stale_msg,
                    },
                ],
            }
        ),
    )
    process_fake.answer(_match_bin("rumdl"), ProcessAnswer(stdout="[]"))
    process_fake.answer(_match_bin("uv"), ProcessAnswer(side_effect=_uv_answers(check=check)))
    _allow_open_search_empty(github_api)

    result = docs_audit_module.run_docs_audit(REPO, clone_dir=tmp_path, mode="plan")

    assert [
        (
            group.check,
            group.key,
            group.title,
            [(f.location, f.rule, f.text) for f in group.findings],
        )
        for group in result.groups
    ] == [
        (
            "stale-docs",
            "docs/CLI_REFERENCE.md",
            "regenerate stale doc docs/CLI_REFERENCE.md",
            [("docs/CLI_REFERENCE.md", "stale-generated-doc", stale_msg)],
        ),
        (
            "stale-docs",
            "docs/TESTING.md",
            "fix the docs check defects of docs/TESTING.md",
            [("docs/TESTING.md:295", "code-span-path", defect)],
        ),
    ]


def test_a_python_warning_line_of_the_docs_check_gives_no_finding(
    process_fake: ProcessFake,
    tmp_path: Path,
) -> None:
    """`_check_stale_docs` reads only the JSON document on stdout; Python warnings on stderr
    about files inside or outside the clone produce no finding and no clone path (#9546)."""
    assert docs_audit_module is not None
    defect = "docs/TESTING.md:295: code-span path 'src/devops_cli/not_there_xyz.py' does not exist in git"
    check = _failed(
        1,
        stdout=json.dumps(
            {
                "version": 1,
                "defects": [
                    {
                        "path": "docs/TESTING.md",
                        "line": 295,
                        "rule": "code-span-path",
                        "message": defect,
                    }
                ],
            }
        ),
        stderr=(
            f"{tmp_path / 'src' / 'devops_cli' / 'mod.py'}:12: SyntaxWarning: x\n"
            "/usr/lib/python3/dist-packages/pkg/mod.py:12: SyntaxWarning: x\n"
            ".venv/lib/python3.12/site-packages/x.py:7: UserWarning: y\n"
        ),
    )
    process_fake.answer(_match_bin("uv"), ProcessAnswer(side_effect=_uv_answers(check=check)))

    groups = docs_audit_module._check_stale_docs(REPO, tmp_path)

    assert [
        (group.check, group.key, [(f.location, f.rule, f.text) for f in group.findings])
        for group in groups
    ] == [("stale-docs", "docs/TESTING.md", [("docs/TESTING.md:295", "code-span-path", defect)])]
    assert all(str(tmp_path) not in f.text for g in groups for f in g.findings)


def test_docs_check_json_document_edge_cases(
    process_fake: ProcessFake,
    tmp_path: Path,
) -> None:
    """Cover empty exit-1 document, extra defect keys, stale page path, and invalid shape (#9546)."""
    from devops_cli.exceptions.tools import ToolExecutionError

    assert docs_audit_module is not None

    # Exit code 1 with valid empty defect list gives no findings and no error.
    empty_check = _failed(1, stdout=json.dumps({"version": 1, "defects": []}))
    process_fake.answer(_match_bin("uv"), ProcessAnswer(side_effect=_uv_answers(check=empty_check)))
    assert docs_audit_module._check_stale_docs(REPO, tmp_path) == []

    # Added unknown key (`severity`) and stale-page record with root-relative path.
    stale_msg = (
        "Out-of-date documentation file: docs/commands/k8s.md differs from generated content."
    )
    extra_key_check = _failed(
        1,
        stdout=json.dumps(
            {
                "version": 1,
                "defects": [
                    {
                        "path": "docs/commands/k8s.md",
                        "line": None,
                        "rule": "stale-generated-doc",
                        "message": stale_msg,
                        "severity": "error",
                    }
                ],
            }
        ),
    )
    process_fake.answer(
        _match_bin("uv"), ProcessAnswer(side_effect=_uv_answers(check=extra_key_check))
    )
    groups = docs_audit_module._check_stale_docs(REPO, tmp_path)
    assert len(groups) == 1
    assert groups[0].title == "regenerate stale doc docs/commands/k8s.md"
    assert groups[0].findings[0].rule == "stale-generated-doc"
    assert groups[0].findings[0].location == "docs/commands/k8s.md"
    assert str(tmp_path) not in groups[0].findings[0].text

    # Invalid JSON shape raises ToolExecutionError.
    bad_shape = _failed(1, stdout=json.dumps({"version": 1}))
    process_fake.answer(_match_bin("uv"), ProcessAnswer(side_effect=_uv_answers(check=bad_shape)))
    with pytest.raises(ToolExecutionError, match="invalid defect document"):
        docs_audit_module._check_stale_docs(REPO, tmp_path)


def test_claims_spec_missing_and_existing_commands(
    github_api: GitHubApiFake,
    process_fake: ProcessFake,
    tmp_path: Path,
) -> None:
    """Missing `devops` command in a spec gives 1 `feat` group with both fixes; valid gives 0 (#5158)."""
    assert docs_audit_module is not None
    spec_dir = tmp_path / "openspec" / "specs" / "demo"
    spec_dir.mkdir(parents=True)
    (spec_dir / "spec.md").write_text(
        "# demo Specification\n\n"
        "### Requirement: Run missing command\n"
        "The CLI SHALL support `devops foo bar`.\n\n"
        "### Requirement: Run existing command\n"
        "The CLI SHALL support `devops config show`.\n",
        encoding="utf-8",
    )
    _allow_open_search_empty(github_api)

    result = docs_audit_module.run_docs_audit(REPO, clone_dir=tmp_path, mode="plan")

    assert len(result.groups) == 1
    group = result.groups[0]
    assert (group.check, group.kind, group.normalized_category()) == (
        "claims",
        "feat",
        FindingCategory.MISSING_FUNCTIONALITY,
    )
    assert len(group.findings) == 1
    finding = group.findings[0]
    assert "openspec/specs/demo/spec.md:4" in finding.location
    assert "Run missing command" in finding.text
    assert "devops foo bar" in finding.text
    assert "spec" in finding.proposed_fix.lower()
    assert "implement" in finding.proposed_fix.lower()
    assert process_fake.calls == []


def test_claims_readme_missing_path_gives_one_docs_group(
    github_api: GitHubApiFake,
    process_fake: ProcessFake,
    tmp_path: Path,
) -> None:
    """Missing path under a tracked top-level entry in README gives one `docs` group (#5158, #9535)."""
    assert docs_audit_module is not None
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "app.py").write_text("ok = True\n", encoding="utf-8")
    (tmp_path / "README.md").write_text(
        "# Project\n\nRead `src/missing.py` before running `src/app.py`.\n",
        encoding="utf-8",
    )
    process_fake.answer(_match_bin("rumdl"), ProcessAnswer(returncode=0, stdout="[]"))
    _allow_open_search_empty(github_api)

    result = docs_audit_module.run_docs_audit(REPO, clone_dir=tmp_path, mode="plan")

    assert len(result.groups) == 1
    group = result.groups[0]
    assert (group.check, group.kind, group.key) == ("claims", "docs", "README.md")
    assert len(group.findings) == 1
    assert group.findings[0].location == "README.md:3"
    assert "src/missing.py" in group.findings[0].text
    assert "src/app.py" not in group.findings[0].text


def test_claims_negation_in_accepted_adr_gives_no_group(
    github_api: GitHubApiFake,
    process_fake: ProcessFake,
    tmp_path: Path,
) -> None:
    """Removed identifier rule reports no group for an identifier negation in an accepted ADR (#9535)."""
    assert docs_audit_module is not None
    adr_dir = tmp_path / "docs" / "adr"
    adr_dir.mkdir(parents=True)
    (adr_dir / "0001-drop-foo.md").write_text(
        "---\nstatus: accepted\n---\n\n# 1. Drop foo\n\nThe name `foo_bar` is gone.\n",
        encoding="utf-8",
    )
    process_fake.answer(_match_bin("rumdl"), ProcessAnswer(returncode=0, stdout="[]"))
    _allow_open_search_empty(github_api)

    result = docs_audit_module.run_docs_audit(REPO, clone_dir=tmp_path, mode="plan")

    assert not result.groups


def test_claims_accepted_adr_missing_path_and_skips_inactive_adrs(
    github_api: GitHubApiFake,
    process_fake: ProcessFake,
    tmp_path: Path,
) -> None:
    """Frozen accepted ADRs emit no `missing-path-claim` and inactive ADRs are skipped (#5158, #9535, #10067)."""
    assert docs_audit_module is not None
    adr_dir = tmp_path / "docs" / "adr"
    adr_dir.mkdir(parents=True)
    (adr_dir / "0001-use-retries.md").write_text(
        "---\nstatus: accepted\n---\n\n# 1. Use retries\n\nConfigure `src/retries.py` in source.\n",
        encoding="utf-8",
    )
    (adr_dir / "0002-old-rule.md").write_text(
        "---\nstatus: superseded\n---\n\n# 2. Old rule\n\nLegacy `src/old_missing.py`.\n",
        encoding="utf-8",
    )
    (adr_dir / "0003-rejected-rule.md").write_text(
        "---\nstatus: rejected\n---\n\n# 3. Rejected rule\n\nRejected `src/rejected_missing.py`.\n",
        encoding="utf-8",
    )
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "app.py").write_text("ok = True\n", encoding="utf-8")
    process_fake.answer(_match_bin("rumdl"), ProcessAnswer(returncode=0, stdout="[]"))
    _allow_open_search_empty(github_api)

    result = docs_audit_module.run_docs_audit(REPO, clone_dir=tmp_path, mode="plan")

    assert result.groups == ()


def test_claims_identifier_rule_set_resolves_source_symbols_and_skips_prose_only(
    github_api: GitHubApiFake,
    process_fake: ProcessFake,
    tmp_path: Path,
) -> None:
    """Identifiers are not checked as claims and prose-only gives 0; dry-run sends no requests (#9535)."""
    assert docs_audit_module is not None
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "app.py").write_text("MAX_WORKERS = 4\n", encoding="utf-8")
    (tmp_path / "docs").mkdir()
    (tmp_path / "docs" / "guide.md").write_text(
        "# Guide\n\n"
        "File `src/app.py` sets `MAX_WORKERS` and reads `MAX_RETRIES`.\n"
        "Retries keep systems reliable when networks fail.\n",
        encoding="utf-8",
    )
    spec_dir = tmp_path / "openspec" / "specs" / "prose"
    spec_dir.mkdir(parents=True)
    (spec_dir / "spec.md").write_text(
        "# prose Specification\n\n"
        "### Requirement: Reliable retries\n"
        "The system SHALL retry failed network requests cleanly.\n",
        encoding="utf-8",
    )
    process_fake.answer(_match_bin("rumdl"), ProcessAnswer(returncode=0, stdout="[]"))
    _allow_open_search_empty(github_api)

    result = docs_audit_module.run_docs_audit(REPO, clone_dir=tmp_path, mode="plan")

    assert not result.groups

    before_reqs = len(github_api.requested)
    before_calls = len(process_fake.calls)
    dry_res = docs_audit_module.run_docs_audit(REPO, clone_dir=tmp_path, dry_run=True)
    assert dry_res.dry_run is True
    assert github_api.requested[before_reqs:] == []
    assert process_fake.calls[before_calls:] == []


def test_claims_check_reads_no_source_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """`collect_claim_groups` reads documents only and never reads `.py` source files (#9535)."""
    assert docs_audit_module is not None
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "app.py").write_text("MAX_WORKERS = 4\n", encoding="utf-8")
    (tmp_path / "docs").mkdir()
    (tmp_path / "docs" / "guide.md").write_text(
        "# Guide\n\nRead `src/app.py` for `MAX_WORKERS` and `MAX_RETRIES`.\n",
        encoding="utf-8",
    )
    read_paths: list[Path] = []
    real_read_text = Path.read_text

    def _spy_read_text(self: Path, *args: Any, **kwargs: Any) -> str:
        read_paths.append(self)
        return real_read_text(self, *args, **kwargs)

    monkeypatch.setattr(Path, "read_text", _spy_read_text)

    groups = docs_audit_module.collect_claim_groups(REPO, tmp_path, ("docs/guide.md",))

    assert not groups
    assert any(path.name == "guide.md" for path in read_paths)
    assert not any(path.suffix == ".py" for path in read_paths)


def test_claims_directory_and_edge_inputs(
    github_api: GitHubApiFake,
    process_fake: ProcessFake,
    tmp_path: Path,
) -> None:
    """Unanchored dirs, colon tags, spaces, and invalid ADRs produce no findings or crashes (#9535)."""
    assert docs_audit_module is not None
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "app.py").write_text("ok = True\n", encoding="utf-8")

    adr_dir = tmp_path / "docs" / "adr"
    adr_dir.mkdir(parents=True)
    (adr_dir / "0003-plain.md").write_text(
        "# Plain ADR\n\n`src/plain_missing.py`\n", encoding="utf-8"
    )
    (adr_dir / "0004-bad-yaml.md").write_text(
        "---\nstatus: [broken\n---\n`src/bad_missing.py`\n", encoding="utf-8"
    )
    (adr_dir / "0005-list-fm.md").write_text(
        "---\n- item\n---\n`src/list_missing.py`\n", encoding="utf-8"
    )

    (tmp_path / "docs" / "guide.md").write_text(
        "# Guide\n\n"
        "Existing dir `src/` and unanchored `no_such_dir/` and colon `a/b:tag` and `a/b.customext`.\n"
        "Spaced span `spaces here`.\n",
        encoding="utf-8",
    )
    process_fake.answer(_match_bin("rumdl"), ProcessAnswer(returncode=0, stdout="[]"))
    _allow_open_search_empty(github_api)

    result = docs_audit_module.run_docs_audit(REPO, clone_dir=tmp_path, mode="plan")

    assert not result.groups


def test_claims_path_claims_are_anchored_at_tracked_top_level_entries(tmp_path: Path) -> None:
    """Path claims only flag missing paths under tracked top-level entries (#9535)."""
    assert docs_audit_module is not None
    (tmp_path / "ansible" / "playbooks").mkdir(parents=True)
    (tmp_path / "ansible" / "playbooks" / "site.yaml").write_text("---\n", encoding="utf-8")
    spec_dir = tmp_path / "openspec" / "specs" / "demo"
    spec_dir.mkdir(parents=True)
    (spec_dir / "spec.md").write_text(
        "# demo\n\nRender `template/default.tmpl` and run `ansible/playbooks/nope.yaml`.\n",
        encoding="utf-8",
    )

    groups = docs_audit_module.collect_claim_groups(REPO, tmp_path, ())

    assert len(groups) == 1
    assert len(groups[0].findings) == 1
    finding = groups[0].findings[0]
    assert finding.rule == "missing-path-claim"
    assert "ansible/playbooks/nope.yaml" in finding.text
    assert "template/default.tmpl" not in finding.text


def test_claims_gitignored_path_follows_the_tracked_tree(tmp_path: Path) -> None:
    """Gitignored files are excluded from the tracked tree, so anchored ignored paths report (#9535)."""
    assert docs_audit_module is not None
    (tmp_path / ".gitignore").write_text(".data/\ndocs/gen.md\n", encoding="utf-8")
    (tmp_path / ".data").mkdir(exist_ok=True)
    (tmp_path / ".data" / "x.md").write_text("scratch\n", encoding="utf-8")
    (tmp_path / "docs").mkdir(exist_ok=True)
    (tmp_path / "docs" / "a.md").write_text("tracked\n", encoding="utf-8")
    (tmp_path / "docs" / "gen.md").write_text("ignored\n", encoding="utf-8")
    (tmp_path / "README.md").write_text(
        "# Readme\n\nSee `.data/x.md`, `docs/a.md`, and `docs/gen.md`.\n",
        encoding="utf-8",
    )

    groups = docs_audit_module.collect_claim_groups(REPO, tmp_path, ("README.md",))

    assert len(groups) == 1
    assert len(groups[0].findings) == 1
    finding = groups[0].findings[0]
    assert finding.rule == "missing-path-claim"
    assert "docs/gen.md" in finding.text


def test_claims_module_uses_the_public_path_function() -> None:
    """`docs_audit_claims` delegates to `path_collector.missing_path_for_span` with no private heuristic (#9535)."""
    import devops_cli.docs.path_collector as path_collector
    import devops_cli.roadmap.steps.docs_audit_claims as claims_module

    names = vars(claims_module)
    assert names["missing_path_for_span"] is path_collector.missing_path_for_span
    assert "_looks_like_path" not in names
    assert "_path_exists" not in names


def test_claims_one_group_holds_every_finding_of_a_document(tmp_path: Path) -> None:
    """All missing path findings in one document stay in one group with exact line locations (#9535)."""
    assert docs_audit_module is not None
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "app.py").write_text("ok = True\n", encoding="utf-8")
    (tmp_path / "README.md").write_text(
        "# Readme\n\nFirst `src/one.py`.\n\nSecond `src/two.py`.\n",
        encoding="utf-8",
    )

    groups = docs_audit_module.collect_claim_groups(REPO, tmp_path, ("README.md",))

    assert len(groups) == 1
    assert [f.location for f in groups[0].findings] == ["README.md:3", "README.md:5"]


def test_claims_command_claims_skip_missing_required_parameter(tmp_path: Path) -> None:
    """Command claims skip `MISSING_REQUIRED` (`devops gh api --paginate`) and report unknown commands (#9535)."""
    assert docs_audit_module is not None
    adr_dir = tmp_path / "docs" / "adr"
    adr_dir.mkdir(parents=True)
    (adr_dir / "0001-commands.md").write_text(
        "---\nstatus: accepted\n---\n\n# Commands\n\n"
        "Page reads use `devops gh api --paginate` and not `devops nosuchcommand`.\n",
        encoding="utf-8",
    )

    groups = docs_audit_module.collect_claim_groups(REPO, tmp_path, ())

    assert len(groups) == 1
    assert len(groups[0].findings) == 1
    finding = groups[0].findings[0]
    assert finding.rule == "missing-command-claim"
    assert "devops nosuchcommand" in finding.text
    assert "devops gh api --paginate" not in finding.text


@pytest.mark.parametrize(
    ("span", "expected_fragment"),
    [
        ("devops nosuchcommand", "unknown command"),
        ("devops k8s valkey-roadmap-check --not-a-real-option-xyz", "unknown option"),
        ("devops gh issue close 1 --reason not-planned", "not-planned"),
        ("devops k8s deploy-stack infra", "unexpected extra argument"),
    ],
)
def test_claims_command_claims_report_the_four_defects(
    tmp_path: Path, span: str, expected_fragment: str
) -> None:
    """Command claims keep reporting the four defect classes outside MISSING_REQUIRED (#9535)."""
    assert docs_audit_module is not None
    adr_dir = tmp_path / "docs" / "adr"
    adr_dir.mkdir(parents=True)
    (adr_dir / "0001-defect.md").write_text(
        f"---\nstatus: accepted\n---\n\n# Defect\n\nRun `{span}`.\n",
        encoding="utf-8",
    )

    groups = docs_audit_module.collect_claim_groups(REPO, tmp_path, ())

    assert len(groups) == 1
    assert len(groups[0].findings) == 1
    finding = groups[0].findings[0]
    assert finding.rule == "missing-command-claim"
    assert expected_fragment in finding.text


def test_claims_group_title_uses_neutral_verb(tmp_path: Path) -> None:
    """Spec and ADR claims groups use neutral title `fix missing claim in ...` while keeping kind `feat` (#9535)."""
    assert docs_audit_module is not None
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "app.py").write_text("ok = True\n", encoding="utf-8")
    spec_dir = tmp_path / "openspec" / "specs" / "demo"
    spec_dir.mkdir(parents=True)
    (spec_dir / "spec.md").write_text(
        "# demo\n\nCheck `src/missing.py`.\n",
        encoding="utf-8",
    )

    groups = docs_audit_module.collect_claim_groups(REPO, tmp_path, ())

    assert len(groups) == 1
    assert groups[0].kind == "feat"
    assert groups[0].title == "fix missing claim in openspec/specs/demo/spec.md"


def test_claims_skips_span_refused_by_urlsplit(
    github_api: GitHubApiFake,
    process_fake: ProcessFake,
    tmp_path: Path,
) -> None:
    """A Markdown code span such as `https://[name]:6443/healthz` that `urlsplit` rejects with
    `ValueError` is treated as no URL and does not crash the claims check (#9311)."""
    assert docs_audit_module is not None
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "app.py").write_text("ok = True\n", encoding="utf-8")
    (tmp_path / "docs").mkdir()
    (tmp_path / "docs" / "guide.md").write_text(
        "# Guide\n\nProbe `https://[name]:6443/healthz` and read `src/missing.py`.\n",
        encoding="utf-8",
    )
    process_fake.answer(_match_bin("rumdl"), ProcessAnswer(returncode=0, stdout="[]"))
    _allow_open_search_empty(github_api)

    result = docs_audit_module.run_docs_audit(REPO, clone_dir=tmp_path, mode="plan")

    assert len(result.groups) == 1
    assert result.groups[0].key == "docs/guide.md"
    assert any("src/missing.py" in finding.text for finding in result.groups[0].findings)


def test_claims_skip_command_spans_of_a_clone_that_holds_the_cli(tmp_path: Path) -> None:
    """`check_commands=False` skips `devops` command spans for a clone holding the CLI (#9534)."""
    assert docs_audit_module is not None
    spec_dir = tmp_path / "openspec" / "specs" / "demo"
    spec_dir.mkdir(parents=True)
    (spec_dir / "spec.md").write_text(
        "### Requirement: Demo\n\nRun `devops k8s valkey-roadmap-check --not-a-real-option-xyz`.\n",
        encoding="utf-8",
    )
    (tmp_path / "src" / "devops_cli").mkdir(parents=True)

    groups = docs_audit_module.collect_claim_groups(REPO, tmp_path, (), check_commands=False)

    assert groups == []


def test_claims_resolve_command_spans_of_a_clone_with_no_cli_source(tmp_path: Path) -> None:
    """The default `check_commands=True` resolves `devops` command spans against the runner CLI (#9534)."""
    assert docs_audit_module is not None
    spec_dir = tmp_path / "openspec" / "specs" / "demo"
    spec_dir.mkdir(parents=True)
    (spec_dir / "spec.md").write_text(
        "### Requirement: Demo\n\nRun `devops k8s valkey-roadmap-check --not-a-real-option-xyz`.\n",
        encoding="utf-8",
    )

    groups = docs_audit_module.collect_claim_groups(REPO, tmp_path, ())

    assert len(groups) == 1
    group = groups[0]
    assert group.check == "claims"
    assert len(group.findings) == 1
    finding = group.findings[0]
    assert finding.rule == "missing-command-claim"
    assert "--not-a-real-option-xyz" in finding.text
    assert "unknown option" in finding.text


def test_docs_audit_passes_the_command_flag_from_the_clone(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """`_collect_groups` passes `check_commands=False` iff `src/devops_cli` exists in the clone (#9534)."""
    assert docs_audit_module is not None
    calls: list[dict[str, Any]] = []

    def _record_claims(*_args: Any, **kwargs: Any) -> list[Any]:
        calls.append(kwargs)
        return []

    monkeypatch.setattr(docs_audit_module, "collect_claim_groups", _record_claims)
    monkeypatch.setattr(docs_audit_module, "_check_stale_docs", lambda *_a, **_k: [])
    monkeypatch.setattr(docs_audit_module, "_check_code_with_no_doc", lambda *_a, **_k: [])
    monkeypatch.setattr(docs_audit_module, "_check_drift", lambda *_a, **_k: [])

    cli_clone = tmp_path / "with-cli"
    (cli_clone / "src" / "devops_cli").mkdir(parents=True)
    other_clone = tmp_path / "without-cli"
    other_clone.mkdir(parents=True)

    docs_audit_module._collect_groups(REPO, cli_clone, tmp_path)
    docs_audit_module._collect_groups(REPO, other_clone, tmp_path)

    assert calls == [{"check_commands": False}, {}]


_GROUP: dict[str, Any] = {
    "repo": REPO,
    "job": "docs-audit",
    "check": "links",
    "key": "README.md",
    "kind": "docs",
    "findings": [{"location": "README.md:2", "rule": "MD057", "text": "Broken link"}],
    "area": "",
    "category": "links",
    "title": "fix broken links in README.md",
}


@pytest.mark.parametrize(
    "changed",
    [{"repo": "example/other"}, {"job": "pages-health"}, {"kind": "secret"}, {"extra": 1}],
    ids=["another-repository", "another-job", "unknown-kind", "unknown-key"],
)
def test_publish_refuses_groups_that_are_not_docs_audit_groups_of_the_repository(
    github_api: GitHubApiFake, tmp_path: Path, changed: dict[str, Any]
) -> None:
    """`publish` reads the groups of the agent phase as data: a group of another repository or
    job, of an unknown kind or with an unknown key stops the step before a GitHub request
    (#9270)."""
    from devops_cli.config.constants import CONST_ROADMAP_DOCS_AUDIT_GROUPS_FILE
    from devops_cli.exceptions.roadmap import PhaseOutputError
    from devops_cli.roadmap.phases.files import RunFolders

    assert docs_audit_module is not None
    folders = RunFolders(tmp_path / "run").make()
    groups = folders.make_out() / CONST_ROADMAP_DOCS_AUDIT_GROUPS_FILE
    groups.write_text(json.dumps([{**_GROUP, **changed}]), encoding="utf-8")

    with pytest.raises(PhaseOutputError) as raised:
        docs_audit_module.publish_docs_audit(REPO, folders, mode="plan")

    assert (
        raised.value.error_code,
        CONST_ROADMAP_DOCS_AUDIT_GROUPS_FILE in str(raised.value),
        github_api.requested,
    ) == ("ROADMAP_IMPLEMENT_REFUSED", True, [])


def test_the_push_job_passes_no_confirm_so_it_writes_nothing() -> None:
    """The push Job gives no `--confirm` to the step: the container `publish` holds no model key,
    so it cannot file a finding. The weekly CronWorkflow files them (#10418)."""
    assert docs_audit_module is not None

    unit = docs_audit_module.docs_audit_unit(REPO)

    assert unit.args == ("roadmap", "step", "docs-audit", "--repo", REPO)


def test_the_phases_in_mode_off_clone_nothing_check_nothing_and_print_the_skip(
    github_api: GitHubApiFake, process_fake: ProcessFake, tmp_path: Path
) -> None:
    """In mode `off`, `prepare` clones nothing, the agent phase runs no check, and `publish`
    gives the skip of one run with no request (#9270)."""
    from devops_cli.roadmap.phases.files import RunFolders

    assert docs_audit_module is not None
    folders = RunFolders(tmp_path / "run")

    docs_audit_module.prepare_docs_audit(REPO, folders, mode="off")
    docs_audit_module.collect_docs_audit(REPO, folders, mode="off")
    result = docs_audit_module.publish_docs_audit(REPO, folders, mode="off")

    assert (result, process_fake.calls, github_api.requested) == (
        docs_audit_module.run_docs_audit(REPO, mode="off"),
        [],
        [],
    )


def test_publish_reads_the_groups_of_a_large_repository(
    github_api: GitHubApiFake, tmp_path: Path
) -> None:
    """The style check of a large repository gives more than 1 MiB of groups: 409062 bytes for
    123 groups of devops-cli before the claims check. `publish` reads such a file and plans each
    of its groups, as one run does with no limit on the groups (#9270)."""
    from devops_cli.config.constants import CONST_ROADMAP_DOCS_AUDIT_GROUPS_FILE
    from devops_cli.roadmap.phases.files import RunFolders

    assert docs_audit_module is not None
    folders = RunFolders(tmp_path / "run").make()
    findings = [
        {"location": f"README.md:{line}", "rule": "Vale.Terms", "text": "Use 'GitHub'." * 20}
        for line in range(1, 6001)
    ]
    groups = [{**_GROUP, "key": f"docs/page-{n}.md", "findings": findings} for n in range(2)]
    path = folders.make_out() / CONST_ROADMAP_DOCS_AUDIT_GROUPS_FILE
    path.write_text(json.dumps(groups), encoding="utf-8")

    result = docs_audit_module.publish_docs_audit(REPO, folders, mode="plan")

    assert (path.stat().st_size > 2 * 1024 * 1024, [g.key for g in result.groups]) == (
        True,
        ["docs/page-0.md", "docs/page-1.md"],
    )


def test_docs_audit_unit_name_depends_on_repository_alone_and_rejects_head() -> None:
    """`docs_audit_unit` derives its Job name from the repository and constant key `push`,
    and takes no `head` argument (#9523)."""
    assert docs_audit_module is not None

    unit = docs_audit_module.docs_audit_unit(REPO)

    assert unit.name == RepoRef(REPO).unit_name(ServiceRow.DOCS_AUDIT, "push")
    with pytest.raises(TypeError, match="head"):
        docs_audit_module.docs_audit_unit(REPO, head="abcdef1234567890")


def _stub_prose_claim_registry(band: Any, calls: list[dict[str, Any]]) -> Any:
    """Build a test Registry whose `docs.prose_claim` point returns `band` without a model call."""
    from devops_cli.roadmap.decision_point import DecisionPoint, Registry
    from devops_cli.roadmap.decision_step import Band
    from devops_cli.roadmap.steps.docs_audit_prose_claim import (
        CUTS_FILE,
        POINT_NAME,
        PROSE_CLAIM_POINT,
    )

    def _rule(state: dict[str, Any]) -> Band:
        calls.append(dict(state))
        return band

    stub = DecisionPoint(
        name=POINT_NAME,
        questions={},
        evidence=PROSE_CLAIM_POINT.evidence,
        bands=PROSE_CLAIM_POINT.bands,
        cuts=CUTS_FILE,
        rule=_rule,
        requires_fit_bar=False,
    )
    return Registry((stub,))


def test_prose_claim_registry_lookup_and_fit_bar_refusal(tmp_path: Path) -> None:
    """`docs.prose_claim` registers bands `continue`, `review`, `flag` with 0-case start cuts and refuses mode `on` (#8648)."""
    from pydantic import ValidationError as PydanticValidationError

    from devops_cli.config.constants import CONST_ROADMAP_DECISION_POINT_MAX_SERIES
    from devops_cli.config.settings import Settings
    from devops_cli.roadmap.decision_registry import REGISTRY
    from devops_cli.roadmap.decision_step import Band
    from devops_cli.roadmap.decision_table import FIT_BAR_POINTS, POINT_CUTS

    point = REGISTRY.point("docs.prose_claim")
    assert set(point.bands) == {Band.CONTINUE, Band.REVIEW, Band.FLAG}
    assert "docs.prose_claim" in POINT_CUTS
    assert "docs.prose_claim" in FIT_BAR_POINTS
    assert point.thresholds().cases == 0
    assert REGISTRY.series_count <= CONST_ROADMAP_DECISION_POINT_MAX_SERIES

    with pytest.raises(PydanticValidationError, match="30"):
        Settings(roadmap={"decisions": {"docs.prose_claim": "on"}})

    shadow_settings = Settings(roadmap={"decisions": {"docs.prose_claim": "shadow"}})
    assert shadow_settings.roadmap.decisions == {"docs.prose_claim": "shadow"}


def test_prose_claim_modes_bands_and_code_span_skip(
    tmp_path: Path,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Mode `on` reports `flag` only; `shadow` logs a decision record only; `off` and code-span claims make 0 calls (#8648)."""
    from devops_cli.config.settings import Settings
    from devops_cli.roadmap.decision_step import Band
    from devops_cli.roadmap.steps.docs_audit_claims import collect_claim_groups

    readme = tmp_path / "README.md"
    readme.write_text(
        "# Demo\n\n"
        "Automatic certificate renewal runs on every startup.\n"
        "Configure `CERT_RENEW_DAYS` before deploying.\n",
        encoding="utf-8",
    )

    def _settings(mode: str) -> Settings:
        settings = Settings()
        object.__setattr__(settings.roadmap, "decisions", {"docs.prose_claim": mode})
        return settings

    # Mode on + flag -> exactly 1 possible missing implementation group; code-span line skipped
    flag_calls: list[dict[str, Any]] = []
    flag_groups = collect_claim_groups(
        REPO,
        tmp_path,
        ("README.md",),
        settings=_settings("on"),
        registry=_stub_prose_claim_registry(Band.FLAG, flag_calls),
    )
    prose_groups = [g for g in flag_groups if g.check == "prose-claim"]
    assert len(flag_calls) == 1
    assert flag_calls[0]["path"] == "README.md"
    assert flag_calls[0]["line"] == 3
    assert len(prose_groups) == 1
    assert "possible missing implementation" in prose_groups[0].title.lower()

    # Mode on + continue / review -> 0 prose groups
    for band in (Band.CONTINUE, Band.REVIEW):
        calls: list[dict[str, Any]] = []
        groups = collect_claim_groups(
            REPO,
            tmp_path,
            ("README.md",),
            settings=_settings("on"),
            registry=_stub_prose_claim_registry(band, calls),
        )
        assert len(calls) == 1
        assert [g for g in groups if g.check == "prose-claim"] == []

    # Mode shadow + flag -> 0 prose groups, 1 decision record logged
    caplog.clear()
    shadow_calls: list[dict[str, Any]] = []
    with caplog.at_level(logging.INFO, logger="devops_cli.roadmap.decision_point"):
        shadow_groups = collect_claim_groups(
            REPO,
            tmp_path,
            ("README.md",),
            settings=_settings("shadow"),
            registry=_stub_prose_claim_registry(Band.FLAG, shadow_calls),
        )
    assert len(shadow_calls) == 1
    assert [g for g in shadow_groups if g.check == "prose-claim"] == []
    assert any("docs.prose_claim" in rec.getMessage() for rec in caplog.records)

    # Mode off -> 0 calls
    off_calls: list[dict[str, Any]] = []
    off_groups = collect_claim_groups(
        REPO,
        tmp_path,
        ("README.md",),
        settings=_settings("off"),
        registry=_stub_prose_claim_registry(Band.FLAG, off_calls),
    )
    assert off_calls == []
    assert [g for g in off_groups if g.check == "prose-claim"] == []


def test_prose_claim_evidence_builder_includes_location_text_and_code_evidence(
    tmp_path: Path,
) -> None:
    """Evidence for `README.md` line 12 names `README.md`, `12`, claim text, and extracted code matches (#8648)."""
    from devops_cli.roadmap.finding_issues import FindingCategory, FindingKind
    from devops_cli.roadmap.steps.docs_audit_prose_claim import (
        PROSE_CLAIM_POINT,
        ProseClaim,
        build_prose_claim_evidence,
    )

    src_dir = tmp_path / "src"
    src_dir.mkdir()
    (src_dir / "renew.py").write_text(
        "def renew_certificate():\n    return True\n", encoding="utf-8"
    )
    claim = ProseClaim(
        rel_path="README.md",
        line=12,
        text="Automatic certificate renewal runs on startup.",
        kind=FindingKind.DOCS,
        category=FindingCategory.STALE_DOCS,
        proposed_fix="Update README.",
    )

    evidence = build_prose_claim_evidence(claim, tmp_path)
    digest = PROSE_CLAIM_POINT.evidence(evidence)

    assert digest["path"] == "README.md"
    assert digest["line"] == 12
    assert "Automatic certificate renewal" in digest["claim"]
    assert "src/renew.py:1:def renew_certificate():" in digest["code_evidence"]


def test_prose_claim_window_limit_and_iso_week_rotation(
    tmp_path: Path,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """`prose_claim_limit=2` caps calls and logs outside count; 3 consecutive ISO weeks cover 5 claims (#8648)."""
    from devops_cli.config.settings import Settings
    from devops_cli.roadmap.decision_step import Band
    from devops_cli.roadmap.steps.docs_audit_claims import collect_claim_groups

    spec_dir = tmp_path / "openspec" / "specs" / "demo"
    spec_dir.mkdir(parents=True)
    (spec_dir / "spec.md").write_text(
        "# demo Specification\n\n"
        "### Requirement: First\nFirst behavior runs automatically at startup.\n\n"
        "### Requirement: Second\nSecond behavior validates every incoming request.\n\n"
        "### Requirement: Third\nThird behavior exports weekly summary metrics.\n",
        encoding="utf-8",
    )

    settings = Settings()
    object.__setattr__(settings.roadmap, "decisions", {"docs.prose_claim": "on"})
    settings.roadmap.docs_audit.prose_claim_limit = 2

    calls: list[dict[str, Any]] = []
    with caplog.at_level(logging.INFO, logger="devops_cli.roadmap.steps.docs_audit_prose_claim"):
        collect_claim_groups(
            REPO,
            tmp_path,
            (),
            settings=settings,
            now=datetime(2026, 12, 14, 12, 0, tzinfo=UTC),
            registry=_stub_prose_claim_registry(Band.CONTINUE, calls),
        )
    assert len(calls) == 2
    assert any("1 claim(s) outside window" in rec.getMessage() for rec in caplog.records)

    # Five prose-only claims across 3 consecutive ISO weeks + same-week stability
    (spec_dir / "spec.md").write_text(
        "# demo Specification\n\n"
        "### Requirement: One\nClaim one checks automated rotation.\n\n"
        "### Requirement: Two\nClaim two verifies backup integrity.\n\n"
        "### Requirement: Three\nClaim three compacts old audit logs.\n\n"
        "### Requirement: Four\nClaim four exports daily error totals.\n\n"
        "### Requirement: Five\nClaim five alerts on stalled workers.\n",
        encoding="utf-8",
    )

    week1_mon = datetime(2026, 12, 14, 9, 0, tzinfo=UTC)
    week1_wed = datetime(2026, 12, 16, 15, 0, tzinfo=UTC)
    week2_mon = datetime(2026, 12, 21, 9, 0, tzinfo=UTC)
    week3_mon = datetime(2026, 12, 28, 9, 0, tzinfo=UTC)

    def _seen_for(when: datetime) -> list[str]:
        seen: list[dict[str, Any]] = []
        collect_claim_groups(
            REPO,
            tmp_path,
            (),
            settings=settings,
            now=when,
            registry=_stub_prose_claim_registry(Band.CONTINUE, seen),
        )
        return [entry["claim"] for entry in seen]

    w1_a = _seen_for(week1_mon)
    w1_b = _seen_for(week1_wed)
    w2 = _seen_for(week2_mon)
    w3 = _seen_for(week3_mon)

    assert w1_a == w1_b
    assert len(set(w1_a) | set(w2) | set(w3)) == 5


def test_prose_claim_dry_run_makes_zero_calls(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """`run_docs_audit(..., dry_run=True)` records zero calls to `docs.prose_claim` (#8648)."""
    from devops_cli.roadmap import decision_registry
    from devops_cli.roadmap.decision_step import Band

    assert docs_audit_module is not None
    calls: list[dict[str, Any]] = []
    monkeypatch.setattr(decision_registry, "REGISTRY", _stub_prose_claim_registry(Band.FLAG, calls))

    result = docs_audit_module.run_docs_audit(REPO, mode="plan", dry_run=True)

    assert result.dry_run is True
    assert calls == []


def test_prose_claim_extraction_and_git_grep_edge_cases(
    tmp_path: Path,
    process_fake: ProcessFake,
) -> None:
    """Extraction skips fences, front matter, short lines, and code spans; git grep runs when `.git` exists (#8648)."""
    from devops_cli.roadmap.steps.docs_audit_claims import _collect_claim_documents
    from devops_cli.roadmap.steps.docs_audit_prose_claim import (
        extract_code_evidence,
        extract_prose_only_claims,
        select_prose_claim_window,
    )

    assert select_prose_claim_window([], limit=5) == ([], 0)
    assert extract_code_evidence("the and for", tmp_path) == ""

    # `.git` present -> calls git grep with targets and without targets
    (tmp_path / ".git").mkdir()
    process_fake.answer(
        ("git", "grep", "-n", "-I", "-i", "--max-count=3", "-e", "renewal", "--", ".", ":!*.md"),
        ProcessAnswer(stdout="renew.py:1:def renewal():\n"),
    )
    assert "renew.py:1:def renewal():" in extract_code_evidence("renewal", tmp_path)

    (tmp_path / "src").mkdir()
    process_fake.answer(
        ("git", "grep", "-n", "-I", "-i", "--max-count=3", "-e", "renewal", "--", "src"),
        ProcessAnswer(stdout="src/renew.py:2:def renewal():\n"),
    )
    assert "src/renew.py:2:def renewal():" in extract_code_evidence("renewal", tmp_path)

    # Front matter, fences, headings, tables, short lines, code spans
    spec_dir = tmp_path / "openspec" / "specs" / "edge"
    spec_dir.mkdir(parents=True)
    (spec_dir / "spec.md").write_text(
        "---\ntitle: Edge\n---\n"
        "# edge Specification\n\n"
        "```python\n### Requirement: InsideFence\nIgnored inside fence.\n```\n\n"
        "### Requirement: EmptyThenHeading\n\n#### Scenario: Immediate\n\n"
        "### Requirement: WithCode\nCalls `do_thing` at startup.\n\n"
        "### Requirement: TooShort\nShort line.\n\n"
        "### Requirement: RealClaim\n\nEvery worker publishes metrics on shutdown.\n",
        encoding="utf-8",
    )
    readme = tmp_path / "README.md"
    readme.write_text(
        "---\ntitle: Readme\n---\n"
        "```bash\nThis fenced line is ignored entirely.\n```\n"
        "--- | ---\n"
        "Too short.\n"
        "- Valid declarative claim about automatic cache invalidation.\n",
        encoding="utf-8",
    )

    claims = extract_prose_only_claims(_collect_claim_documents(tmp_path, ("README.md",)))
    texts = [claim.text for claim in claims]
    assert texts == [
        "Valid declarative claim about automatic cache invalidation.",
        "Every worker publishes metrics on shutdown.",
    ]


def test_claims_skips_negative_scenarios_globs_cross_repo_and_frozen_adrs(tmp_path: Path) -> None:
    """Path claims skip negative clauses, OpenSpec scenarios, globs, cross-repo paths, and frozen ADRs (#10067)."""
    assert docs_audit_module is not None
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "real.py").write_text("ok = True\n", encoding="utf-8")
    (tmp_path / "k8s").mkdir()
    (tmp_path / "k8s" / "base.yaml").write_text("kind: List\n", encoding="utf-8")
    (tmp_path / ".github" / "workflows").mkdir(parents=True)
    (tmp_path / ".github" / "workflows" / "ci.yml").write_text("name: CI\n", encoding="utf-8")

    spec_dir = tmp_path / "openspec" / "specs" / "demo"
    spec_dir.mkdir(parents=True)
    (spec_dir / "spec.md").write_text(
        "# demo Specification\n\n"
        "### Requirement: `src/deleted/` is deleted\n"
        "The repository SHALL NOT hold `src/deleted/` and no `.github/workflows/old.yml`.\n\n"
        "### Requirement: Glob watcher exclusion\n"
        "The editor ignores `src/worktrees/**` and `k8s/services/*.yaml`.\n\n"
        "### Requirement: Real requirement with scenario fixture\n"
        "The runtime loads `src/actually_missing.py`.\n\n"
        "#### Scenario: Synthetic fixture path\n"
        "- **WHEN** a test creates `src/synthetic_fixture.py` and `k8s/zz-scratch/broken.yaml`\n"
        "- **THEN** the command checks `src/real.py`\n",
        encoding="utf-8",
    )
    (tmp_path / "README.md").write_text(
        "# Project\n\n"
        "Reuse `k8s/values.yaml` via `ref: product`.\n\n"
        "Caller repos supply `.github/actionlint.yaml` in each caller repo.\n\n"
        "See `src/helper.py` of `example/other-repo` for upstream usage.\n\n"
        "Real local doc typo: `src/readme_missing.py`.\n",
        encoding="utf-8",
    )
    adr_dir = tmp_path / "docs" / "adr"
    adr_dir.mkdir(parents=True)
    (adr_dir / "0010-frozen.md").write_text(
        "---\nstatus: accepted\n---\n\n# 10. Frozen\n\nHistorical path `src/old_file.py`.\n",
        encoding="utf-8",
    )

    groups = docs_audit_module.collect_claim_groups(REPO, tmp_path, ("README.md",))

    by_key = {group.key: [finding.text for finding in group.findings] for group in groups}
    assert sorted(by_key) == ["README.md", "openspec/specs/demo/spec.md"]
    assert len(by_key["openspec/specs/demo/spec.md"]) == 1
    assert "src/actually_missing.py" in by_key["openspec/specs/demo/spec.md"][0]
    assert len(by_key["README.md"]) == 1
    assert "src/readme_missing.py" in by_key["README.md"][0]


def test_rumdl_honors_frozen_adr_archive_and_config_exclusions(
    github_api: GitHubApiFake,
    process_fake: ProcessFake,
    tmp_path: Path,
) -> None:
    """`docs-audit` excludes frozen ADRs, archived agent docs, and configured excludes from rumdl (#10068)."""
    assert docs_audit_module is not None
    (tmp_path / "docs" / "adr").mkdir(parents=True)
    (tmp_path / "docs" / "agent" / "archive").mkdir(parents=True)
    (tmp_path / "docs" / "vendor").mkdir(parents=True)
    (tmp_path / "docs" / "adr" / "0010-openspec.md").write_text("# ADR\n", encoding="utf-8")
    (tmp_path / "docs" / "agent" / "archive" / "old.md").write_text("# Old\n", encoding="utf-8")
    (tmp_path / "docs" / "vendor" / "third-party.md").write_text("# Vendor\n", encoding="utf-8")
    (tmp_path / "docs" / "guide.md").write_text("# Guide\n", encoding="utf-8")
    (tmp_path / ".rumdl.toml").write_text(
        '[global]\nenable = ["MD038", "MD057"]\nexclude = ["docs/vendor/**"]\n',
        encoding="utf-8",
    )
    rumdl_payload = json.dumps(
        [
            {
                "file": "docs/adr/0010-openspec.md",
                "line": 1,
                "rule": "MD038",
                "message": "Spaces inside code span",
            },
            {
                "file": "docs/agent/archive/old.md",
                "line": 1,
                "rule": "MD057",
                "message": "Broken link",
            },
            {
                "file": "docs/guide.md",
                "line": 1,
                "rule": "MD057",
                "message": "Broken link in guide",
            },
        ]
    )
    process_fake.answer(_match_bin("rumdl"), ProcessAnswer(returncode=1, stdout=rumdl_payload))
    _allow_open_search_empty(github_api)

    result = docs_audit_module.run_docs_audit(REPO, clone_dir=tmp_path, mode="plan")

    rumdl_call = next(c for c in process_fake.calls if Path(c.argv[0]).name == "rumdl")
    assert "docs/guide.md" in rumdl_call.argv
    assert "docs/adr/0010-openspec.md" not in rumdl_call.argv
    assert "docs/agent/archive/old.md" not in rumdl_call.argv
    assert "docs/vendor/third-party.md" not in rumdl_call.argv
    assert [(g.check, g.key) for g in result.groups] == [("links", "docs/guide.md")]


def test_rumdl_exclusion_loaders_cover_pre_commit_pyproject_and_invalid_configs(
    tmp_path: Path,
) -> None:
    """Exclusion helpers read `.pre-commit-config.yaml` and `pyproject.toml`, ignore `files:`
    hooks and malformed configs, and filter matching paths (#10068)."""
    from devops_cli.roadmap.steps.docs_audit import _filter_rumdl_files

    (tmp_path / "pyproject.toml").write_text(
        '[tool.rumdl]\nexclude = ["docs/generated/**"]\n', encoding="utf-8"
    )
    (tmp_path / ".pre-commit-config.yaml").write_text(
        "repos:\n"
        "  - repo: https://github.com/rvben/rumdl-pre-commit\n"
        "    hooks:\n"
        "      - id: rumdl-check\n"
        "        exclude: ^docs/legacy/\n"
        "      - id: rumdl-check\n"
        "        files: ^docs/adr/\n"
        "        exclude: ^docs/guide\\.md$\n"
        "      - id: rumdl-check\n"
        "        exclude: '[invalid'\n",
        encoding="utf-8",
    )

    kept = _filter_rumdl_files(
        tmp_path,
        ("docs/generated/api.md", "docs/legacy/old.md", "docs/guide.md"),
    )
    assert kept == ("docs/guide.md",)

    # Malformed configs fail soft without dropping valid files.
    (tmp_path / ".rumdl.toml").write_text("not valid [toml", encoding="utf-8")
    (tmp_path / "pyproject.toml").write_text("not valid [toml", encoding="utf-8")
    (tmp_path / ".pre-commit-config.yaml").write_text(":\n  - [broken", encoding="utf-8")
    assert _filter_rumdl_files(tmp_path, ("docs/guide.md",)) == ("docs/guide.md",)


def test_the_phases_write_the_counts_of_the_checks_as_the_termination_message(
    github_api: GitHubApiFake, process_fake: ProcessFake, tmp_path: Path
) -> None:
    """The record of the run of the Job takes these counts from its last container (#4589)."""
    from devops_cli.roadmap.phases.files import RunFolders

    assert docs_audit_module is not None
    message = tmp_path / "termination-log"
    message.touch()
    folders = RunFolders(tmp_path / "run", termination_message=message).make()
    clone = folders.work / "repo"
    clone.mkdir()
    process_fake.answer(lambda call: True, ProcessAnswer(stdout="[]"))

    docs_audit_module.collect_docs_audit(REPO, folders, mode="plan")
    docs_audit_module.publish_docs_audit(REPO, folders, mode="plan")

    assert json.loads(message.read_text(encoding="utf-8"))["stop_reason"] == "done"
