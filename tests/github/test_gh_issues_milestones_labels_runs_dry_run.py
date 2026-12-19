"""Tests for dry-run request plans and classifications across gh issue, label, milestones, run, roadmap run, and survey.

Issue #2235: The dry-run rule (#412) states that a dry run makes no external request and
returns the requests that the real run would make.
"""

from __future__ import annotations

import json
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from devops_cli.commands.gh import (
    audit_labels,
    close_milestone,
    edit_issue_cmd,
    edit_milestone_cmd,
    issues_create_cmd,
    issues_list_cmd,
    issues_status_cmd,
    issues_triage_cmd,
    list_labels,
    list_milestones,
    runs_list_cmd,
    runs_view_cmd,
    status_milestone,
    sync_labels,
)
from devops_cli.commands.roadmap import run_cmd as roadmap_run_cmd
from devops_cli.commands.survey import survey_main
from devops_cli.dry_run import get_dry_run_class
from tests.support.fakes.process import ProcessAnswer, ProcessFake
from tests.support.fakes.roadmap_store import InMemoryRoadmapStore

pytestmark = pytest.mark.live("git")

REQUEST_PLAN_COMMANDS = [
    ("issues_create", issues_create_cmd, ["gh", "issue", "create", "--title", "test"]),
    ("issues_edit", edit_issue_cmd, ["gh", "issue", "edit", "1", "--title", "new-title"]),
    ("issues_list", issues_list_cmd, ["gh", "issue", "list"]),
    ("issues_status", issues_status_cmd, ["gh", "issue", "status"]),
    ("issues_triage", issues_triage_cmd, ["gh", "issue", "triage"]),
    ("labels_audit", audit_labels, ["gh", "label", "audit"]),
    ("labels_list", list_labels, ["gh", "label", "list"]),
    ("labels_sync", sync_labels, ["gh", "label", "sync"]),
    ("milestones_close", close_milestone, ["gh", "milestones", "close", "v1.0"]),
    (
        "milestones_edit",
        edit_milestone_cmd,
        ["gh", "milestones", "edit", "v1.0", "--title", "v1.1"],
    ),
    ("milestones_list", list_milestones, ["gh", "milestones", "list"]),
    ("milestones_status", status_milestone, ["gh", "milestones", "status", "v1.0"]),
    ("runs_list", runs_list_cmd, ["gh", "run", "list"]),
    ("runs_view", runs_view_cmd, ["gh", "run", "view", "123"]),
    ("roadmap_run", roadmap_run_cmd, ["roadmap", "run"]),
    ("survey", survey_main, ["survey"]),
]


def _fail(what: str) -> Callable[..., Any]:
    def fail(*args: object, **_: object) -> Any:
        raise AssertionError(f"the dry run {what}: {str(args[:1])[:120]}")

    return fail


@pytest.fixture
def no_external_calls(monkeypatch: pytest.MonkeyPatch, refuse_requests: list[str]) -> None:
    """Fail the test immediately if gh starts through the rate limiter or a request is sent."""
    from devops_cli.github import rate_limiter

    monkeypatch.setattr(
        "devops_cli.core.repo.get_repo_origin_name", lambda *args, **kwargs: "dan-petty/devops-cli"
    )
    monkeypatch.setattr(rate_limiter, "run_gh", _fail("ran gh"))

    orig_run_subprocess = rate_limiter.run_subprocess

    def safe_run_subprocess(cmd: list[str], *args: Any, **kwargs: Any) -> Any:
        if cmd and cmd[0] == "gh":
            raise AssertionError(f"the dry run started gh via run_subprocess: {cmd}")
        return orig_run_subprocess(cmd, *args, **kwargs)

    monkeypatch.setattr(rate_limiter, "run_subprocess", safe_run_subprocess)


def test_command_dry_run_class_declarations() -> None:
    """Criterion 1: all 16 commands declare request-plan."""
    for name, callback, _ in REQUEST_PLAN_COMMANDS:
        assert get_dry_run_class(callback) == "request-plan", (
            f"Expected {name} to declare request-plan"
        )


@pytest.mark.parametrize(
    "name,callback,argv",
    [
        # Runs roadmap run dry-run which reads checkout tracking (no .git in mutmut mutants/).
        pytest.param(*entry, marks=pytest.mark.mutation_skip)
        if entry[0] == "roadmap_run"
        else entry
        for entry in REQUEST_PLAN_COMMANDS
    ],
)
def test_request_plan_commands_make_no_external_requests(
    cli: Callable[..., Any],
    no_external_calls: None,
    name: str,
    callback: Any,
    argv: list[str],
) -> None:
    """Criterion 2: devops <command> --dry-run makes no external call."""
    result = cli(*argv, "--dry-run")
    assert result.exit_code == 0, f"{name} with --dry-run failed: {result.output}"
    assert "1." in result.output or "Planned" in result.output, result.output


def test_runs_list_json_dry_run_output(
    cli: Callable[..., Any],
    no_external_calls: None,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Dry-run of `gh run list --json` prints the planned `gh run list` request."""
    monkeypatch.setattr(
        "devops_cli.core.repo.get_repo_origin_name", lambda *args, **kwargs: "dan-petty/devops-cli"
    )
    res = cli("gh", "run", "list", "--dry-run", "--json", "databaseId")
    assert res.exit_code == 0, res.output
    assert "gh run list --json databaseId" in " ".join(res.output.split())


def test_survey_json_dry_run_output(
    cli: Callable[..., Any],
    no_external_calls: None,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Criterion 3: survey --json --dry-run produces dry_run: true and requests."""
    monkeypatch.setattr(
        "devops_cli.core.repo.get_repo_origin_name", lambda *args, **kwargs: "dan-petty/devops-cli"
    )
    res = cli("survey", "--dry-run", "--json", "--dependencies-only")
    assert res.exit_code == 0, res.output
    data = json.loads(res.output)
    assert data["dry_run"] is True
    assert "requests" in data
    assert len(data["requests"]) >= 1
    req = data["requests"][0]
    assert req["argv"][0] == "curl"


def test_dry_run_plans_match_dispatched_arguments() -> None:
    """Criterion 4: request plans match the argument builders that real runs dispatch."""
    from devops_cli.github.issues import (
        issue_close_args,
        issue_create_args,
        issue_edit_args,
        issue_reopen_args,
        issue_transfer_args,
        issues_list_args,
        issues_list_requests,
        plan_issue_close,
        plan_issue_create,
        plan_issue_edit,
        plan_issue_reopen,
        plan_issue_transfer,
    )
    from devops_cli.github.run_view import (
        run_view_args,
        runs_list_args,
        runs_list_requests,
        runs_view_requests,
    )

    # 1. issue create
    c_args = issue_create_args(title="Issue Title", body="body text", repo="owner/repo")
    c_plan = plan_issue_create(title="Issue Title", body="body text", repo="owner/repo")
    assert list(c_plan[0].argv) == c_args

    # 2. issues list
    l_args = issues_list_args("owner/repo", limit=15)
    l_plan = issues_list_requests("owner/repo", limit=15)
    assert list(l_plan[0].argv) == ["gh", *l_args]

    # 3. issue edit, close, reopen
    e_args = issue_edit_args(42, title="Updated", repo="owner/repo")
    e_plan = plan_issue_edit(42, title="Updated", repo="owner/repo")
    assert list(e_plan[0].argv) == e_args

    cl_args = issue_close_args(42, reason="not planned", comment="Dup", repo="owner/repo")
    cl_plan = plan_issue_close(42, reason="not planned", comment="Dup", repo="owner/repo")
    assert list(cl_plan[0].argv) == cl_args

    ro_args = issue_reopen_args(42, comment="Reopened", repo="owner/repo")
    ro_plan = plan_issue_reopen(42, comment="Reopened", repo="owner/repo")
    assert list(ro_plan[0].argv) == ro_args

    tr_args = issue_transfer_args(42, "owner/dest", repo="owner/src")
    tr_plan = plan_issue_transfer(42, "owner/dest", repo="owner/src")
    assert tr_args == ["gh", "issue", "transfer", "42", "owner/dest", "--repo", "owner/src"]
    assert list(tr_plan[0].argv) == tr_args

    # 4. runs list
    rl_args = runs_list_args(limit=5, repo="owner/repo")
    rl_plan = runs_list_requests(limit=5, repo="owner/repo")
    assert list(rl_plan[0].argv) == ["gh", *rl_args]

    # 5. runs view
    rv_args = run_view_args(12345, log_failed=True, repo="owner/repo")
    rv_plan = runs_view_requests(12345, log_failed=True, repo="owner/repo")
    assert list(rv_plan[0].argv) == ["gh", *rv_args]


def test_additional_branch_coverage_for_dry_run_commands(
    cli: Callable[..., Any],
    process_fake: ProcessFake,
    roadmap_store: InMemoryRoadmapStore,
    tmp_path: Path,
) -> None:
    from devops_cli.commands.survey import survey_requests
    from devops_cli.github.issues import get_repository_issues, issues_list_args
    from devops_cli.github.run_view import runs_list_args

    # 1. Survey with candidates
    res_survey = cli("survey", "--emit-candidates", "--dry-run", "-R", "owner/repo")
    assert res_survey.exit_code == 0
    assert "Plan for survey" in res_survey.output
    reqs = survey_requests("owner/repo", emit_candidates=True)
    assert len(reqs) > 0

    # 2. Milestones edit with description, state, due_date
    res_m = cli(
        "gh",
        "milestones",
        "edit",
        "v1.0",
        "--title",
        "T",
        "--description",
        "D",
        "--state",
        "closed",
        "--due-date",
        "2026-12-01",
        "--dry-run",
        "-R",
        "owner/repo",
    )
    assert res_m.exit_code == 0
    assert "Plan for editing milestone" in res_m.output

    # 3. Issue edit with milestone, labels, and --remove-milestone, plus close/reopen
    res_ie = cli(
        "gh",
        "issue",
        "edit",
        "42",
        "--title",
        "T",
        "--milestone",
        "v1.0",
        "--add-label",
        "bug",
        "--dry-run",
        "-R",
        "owner/repo",
    )
    assert res_ie.exit_code == 0
    assert "Planned requests for devops gh issue edit 42" in res_ie.output

    res_ie_clear = cli(
        "gh",
        "issue",
        "edit",
        "42",
        "--remove-milestone",
        "--dry-run",
        "-R",
        "owner/repo",
    )
    assert res_ie_clear.exit_code == 0
    assert "Planned requests for devops gh issue edit 42" in res_ie_clear.output

    res_close = cli(
        "gh",
        "issue",
        "close",
        "42",
        "-r",
        "not planned",
        "--dry-run",
        "-R",
        "owner/repo",
    )
    assert res_close.exit_code == 0
    assert "Planned requests for devops gh issue close 42" in res_close.output

    res_reopen = cli(
        "gh",
        "issue",
        "reopen",
        "42",
        "-c",
        "Back again",
        "--dry-run",
        "-R",
        "owner/repo",
    )
    assert res_reopen.exit_code == 0
    assert "Planned requests for devops gh issue reopen 42" in res_reopen.output

    res_transfer = cli(
        "gh",
        "issue",
        "transfer",
        "42",
        "owner/dest",
        "--dry-run",
        "-R",
        "owner/src",
    )
    assert res_transfer.exit_code == 0
    assert "Planned requests for devops gh issue transfer 42" in res_transfer.output
    assert "owner/dest" in res_transfer.output

    # 4. Runs list with branch
    res_rl = cli("gh", "run", "list", "--branch", "feature-x", "--dry-run", "-R", "owner/repo")
    assert res_rl.exit_code == 0
    assert "Plan for listing workflow runs" in res_rl.output

    # 5. Argument builders with options
    args_rl = runs_list_args(branch="main")
    assert "--branch" in args_rl
    assert "main" in args_rl

    args_il = issues_list_args("owner/repo", label="bug", labels=["feature"])
    assert "bug" in args_il
    assert "feature" in args_il

    fresh_quota = {"limit": 5000, "remaining": 5000, "reset": time.time() + 60}
    process_fake.answer(
        ["gh", "api", "rate_limit"],
        ProcessAnswer(
            stdout=json.dumps({"resources": {"core": fresh_quota, "graphql": fresh_quota}})
        ),
    )
    process_fake.answer(
        lambda call: bool(call.argv and call.argv[:3] == ("gh", "issue", "list")),
        ProcessAnswer(returncode=0, stdout="[]"),
    )
    assert get_repository_issues("owner/repo", label="bug", labels=["feature"]) == []

    # 6. Roadmap run with in-memory store that has no jobs due
    res_rm = cli("roadmap", "run", "--dry-run", "-R", "owner/repo")
    assert res_rm.exit_code == 0
    assert "Due:" in res_rm.output
    assert "devops roadmap run for owner/repo" in res_rm.output

    # 7. Additional coverage for runs list format=json and build_create_issue_cmd
    from devops_cli.github.issues import build_create_issue_cmd

    built_cmd = build_create_issue_cmd(
        "owner/repo", "Title", "Body", milestone="v1.0", labels=["bug"]
    )
    assert "issue" in built_cmd

    res_json = cli("gh", "run", "list", "--json", "databaseId", "--dry-run", "-R", "owner/repo")
    assert res_json.exit_code == 0
    assert "gh run list --json databaseId --repo owner/repo" in " ".join(res_json.output.split())
