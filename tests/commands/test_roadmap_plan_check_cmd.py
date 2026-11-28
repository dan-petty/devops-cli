"""`devops roadmap plan-check`: its JSON output, its dry run and its exit code (#3201)."""

from __future__ import annotations

import json
import re
import subprocess
from datetime import UTC, datetime
from pathlib import Path

import pytest
from typer.testing import CliRunner

from devops_cli.commands.roadmap import app
from devops_cli.lang import MESSAGES
from devops_cli.roadmap.stage.stage_change import render_change
from tests.support.builders import make_stage_proposal
from tests.support.fakes.github import github_json, pull_request_payload
from tests.support.fakes.process import ProcessCall, ProcessFake
from tests.support.implement_step import git_for_real
from tests.support.roadmap_stage import VALID_REPORT, StageRepo, run_git

REPO = "example/roadmap"
PULL = 7
ISSUE = 1
CHANGE = f"{ISSUE}-keep-the-last-comment"
CREATED = datetime(2026, 11, 4, tzinfo=UTC).date()
TITLE = "docs(spec): plan #1 Stop the job dropping a comment"
BODY = "Plans #1\n\nThe job keeps every comment it reads.\n\nChange: `openspec/changes/1-keep-the-last-comment/`"
runner = CliRunner()


def _plan(repo: StageRepo, *, changes: str | None = None) -> str:
    files = render_change(CHANGE, make_stage_proposal(), {"comment-thread"}, created=CREATED)
    if changes is not None:
        tasks = f"openspec/changes/{CHANGE}/tasks.md"
        files[tasks] = re.sub(r"Changes: .*?\.\n", f"Changes: {changes}.\n", files[tasks], count=1)
    repo.git("switch", "-q", "-c", "plan")
    for path, text in files.items():
        (repo.clone / path).parent.mkdir(parents=True, exist_ok=True)
        (repo.clone / path).write_text(text, encoding="utf-8")
    repo.git("add", "-A")
    repo.git("commit", "-q", "-m", "plan")
    sha = repo.git("rev-parse", "HEAD")
    repo.git("push", "-q", "origin", f"HEAD:refs/pull/{PULL}/head")
    repo.git("switch", "-q", "main")
    return sha


def _routes(api, repo: StageRepo, head: str, *, title: str = TITLE, body: str = BODY) -> None:
    base = repo.git("rev-parse", "main")
    api.route(
        "GET",
        f"/repos/{REPO}/pulls/{PULL}",
        github_json(pull_request_payload(title=title, head_sha=head, base_sha=base)),
    )
    api.route(
        "GET",
        f"/repos/{REPO}/issues/{PULL}",
        github_json(
            {
                "number": PULL,
                "title": title,
                "state": "open",
                "body": body,
                "comments": 0,
                "labels": [],
                "pull_request": {"merged_at": None},
            }
        ),
    )
    api.route(
        "GET",
        f"/repos/{REPO}/issues/{ISSUE}",
        github_json({"number": ISSUE, "title": "An issue", "state": "open", "body": ""}),
    )
    api.route(
        "GET",
        f"/repos/{REPO}/commits/{head}/check-runs?per_page=100",
        github_json(
            {
                "check_runs": [
                    {"name": "Semantic PR title", "status": "completed", "conclusion": "success"}
                ]
            }
        ),
    )


@pytest.mark.usefixtures("openspec_fake")
def test_the_json_output_holds_each_problem_and_the_command_exits_one(
    stage_repo: StageRepo,
    github_api,
    openspec_fake,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    head = _plan(stage_repo)
    _routes(github_api, stage_repo, head, title="feat(roadmap): add plan-check")
    openspec_fake.script(("validate", CHANGE, "--strict", "--json"), 0, VALID_REPORT)
    monkeypatch.chdir(stage_repo.clone)

    result = runner.invoke(
        app, ["plan-check", str(PULL), "--repo", REPO, "--json"], catch_exceptions=False
    )

    assert result.exit_code == 1, result.output
    (problem,) = json.loads(result.output)
    assert (problem["path"], problem["rule"], problem["message"]) == (
        "title",
        "title",
        MESSAGES.roadmap.plan_check_title.format(number=ISSUE),
    )


@pytest.mark.usefixtures("openspec_fake")
def test_a_pull_request_that_is_no_longer_a_plan_exits_zero_with_no_line(
    stage_repo: StageRepo,
    github_api,
    openspec_fake,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The implement job rewrites the title and body of the plan pull request to the form of a
    delivery, and the check then reads no plan. It reports no problem and exits 0."""
    head = _plan(stage_repo)
    body = (
        "The check reports a plan that depends on an open issue.\n\n"
        f"Closes #{ISSUE}\n\n"
        f"Change: `openspec/changes/{CHANGE}/`"
    )
    _routes(
        github_api,
        stage_repo,
        head,
        title="feat(roadmap): record and check plan dependencies",
        body=body,
    )
    monkeypatch.chdir(stage_repo.clone)

    result = runner.invoke(app, ["plan-check", str(PULL), "--repo", REPO], catch_exceptions=False)

    assert (result.exit_code, result.output) == (0, "")


@pytest.mark.usefixtures("openspec_fake")
def test_the_dry_run_lists_the_reads_and_makes_none(
    stage_repo: StageRepo,
    github_api,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.chdir(stage_repo.clone)

    result = runner.invoke(
        app, ["plan-check", str(PULL), "--repo", REPO, "--dry-run"], catch_exceptions=False
    )

    assert result.exit_code == 0, result.output
    assert f"/repos/{REPO}/pulls/{PULL}" in result.output
    assert f"/repos/{REPO}/issues/<issue>" in result.output
    assert f"/repos/{REPO}/commits/<head>/check-runs" in result.output
    assert github_api.sent == []


@pytest.mark.usefixtures("openspec_fake")
def test_a_valid_plan_exits_zero_with_no_line(
    stage_repo: StageRepo,
    github_api,
    openspec_fake,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    head = _plan(stage_repo)
    _routes(github_api, stage_repo, head)
    openspec_fake.script(("validate", CHANGE, "--strict", "--json"), 0, VALID_REPORT)
    monkeypatch.chdir(stage_repo.clone)

    result = runner.invoke(app, ["plan-check", str(PULL), "--repo", REPO], catch_exceptions=False)

    assert (result.exit_code, result.output) == (0, "")


@pytest.mark.usefixtures("openspec_fake")
def test_a_pull_request_that_became_the_delivery_exits_zero_with_no_line(
    stage_repo: StageRepo,
    github_api,
    openspec_fake,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The implement job turned the plan pull request into the delivery of the item: the title and
    the body are those of a delivery, and the plan check prints no problem (PR #3961)."""
    head = _plan(stage_repo)
    body = (
        f"Closes #{ISSUE}\n\nThe job keeps every comment it reads.\n\n"
        f"Change: `openspec/changes/archive/2026-11-07-{CHANGE}/`"
    )
    _routes(github_api, stage_repo, head, title="fix(roadmap): keep every comment", body=body)
    monkeypatch.chdir(stage_repo.clone)

    result = runner.invoke(app, ["plan-check", str(PULL), "--repo", REPO], catch_exceptions=False)

    assert (result.exit_code, result.output) == (0, "")


@pytest.mark.usefixtures("openspec_fake")
@pytest.mark.parametrize(
    "changes",
    ["each module that names an old path", f"`openspec/changes/{CHANGE}/proposal.md`"],
    ids=["3187-no-file", "3308-change-folder"],
)
def test_a_plan_that_the_model_refuses_exits_one_with_a_read_problem_and_no_trace(
    stage_repo: StageRepo,
    github_api,
    openspec_fake,
    monkeypatch: pytest.MonkeyPatch,
    changes: str,
) -> None:
    head = _plan(stage_repo, changes=changes)
    _routes(github_api, stage_repo, head)
    openspec_fake.script(("validate", CHANGE, "--strict", "--json"), 0, VALID_REPORT)
    monkeypatch.chdir(stage_repo.clone)

    result = runner.invoke(
        app, ["plan-check", str(PULL), "--repo", REPO, "--json"], catch_exceptions=False
    )

    assert result.exit_code == 1, result.output
    (problem,) = json.loads(result.output)
    assert (problem["path"], problem["rule"]) == ("tasks.md", "read")
    assert "Traceback" not in result.output


def _make_remote_repo(tmp_path: Path) -> tuple[Path, str, str]:
    origin = tmp_path / "dan-petty" / "homelab.git"
    origin.parent.mkdir(parents=True)
    run_git(tmp_path, "init", "--bare", "-q", "-b", "main", str(origin))
    clone = tmp_path / "homelab-clone"
    run_git(tmp_path, "clone", "-q", str(origin), str(clone))
    run_git(clone, "config", "user.email", "ci@example.com")
    run_git(clone, "config", "user.name", "CI")
    run_git(clone, "config", "commit.gpgsign", "false")
    for rel, content in (
        ("CONTEXT.md", "# Context\n"),
        ("openspec/config.yaml", "schema: spec-driven\n"),
        ("openspec/specs/infra-sync/spec.md", "### Requirement: Sync\nThe job SHALL sync.\n"),
        ("src/devops_cli/sample.py", "def keep(comments):\n    return comments[:-1]\n"),
    ):
        (clone / rel).parent.mkdir(parents=True, exist_ok=True)
        (clone / rel).write_text(content, encoding="utf-8")
    run_git(clone, "add", "-A")
    run_git(clone, "commit", "-q", "-m", "base")
    run_git(clone, "push", "-q", "origin", "main")

    files = render_change(CHANGE, make_stage_proposal(), {"infra-sync"}, created=CREATED)
    run_git(clone, "switch", "-q", "-c", "plan")
    for path, text in files.items():
        (clone / path).parent.mkdir(parents=True, exist_ok=True)
        (clone / path).write_text(text, encoding="utf-8")
    run_git(clone, "add", "-A")
    run_git(clone, "commit", "-q", "-m", "plan")
    head_sha = run_git(clone, "rev-parse", "HEAD")
    run_git(clone, "push", "-q", "origin", f"HEAD:refs/pull/{PULL}/head")

    run_git(clone, "switch", "-q", "main")
    (clone / "README.md").write_text("newer main\n", encoding="utf-8")
    run_git(clone, "add", "-A")
    run_git(clone, "commit", "-q", "-m", "advance main")
    run_git(clone, "push", "-q", "origin", "main")
    base_sha = run_git(clone, "rev-parse", "HEAD")
    return origin, base_sha, head_sha


@pytest.mark.usefixtures("openspec_fake")
def test_plan_check_cross_repo_fetches_named_repo_and_accepts_prefixed_title_check(
    stage_repo: StageRepo,
    github_api,
    openspec_fake,
    process_fake: ProcessFake,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    """Running `plan-check --repo <other>` from another checkout fetches that repo and accepts
    `PR title / Semantic PR title` (#7522)."""
    target_repo = "dan-petty/homelab"
    other_origin, base_sha, head_sha = _make_remote_repo(tmp_path)
    fetches: list[str] = []

    def _handle_git(call: ProcessCall) -> subprocess.CompletedProcess[str]:
        argv = call.argv
        if "fetch" in argv and len(argv) >= 2:
            fetches.append(argv[-2])
            if argv[-2] == f"https://github.com/{target_repo}.git":
                rewritten = (*argv[:-2], str(other_origin), argv[-1])
                return git_for_real(ProcessCall(argv=rewritten, cwd=call.cwd))
        return git_for_real(call)

    from tests.support.fakes.process import ProcessAnswer

    process_fake.answer("git", lambda _: ProcessAnswer(side_effect=_handle_git))
    process_fake.answer("openspec", lambda _: ProcessAnswer(side_effect=git_for_real))
    github_api.route(
        "GET",
        f"/repos/{target_repo}/pulls/{PULL}",
        github_json(pull_request_payload(title=TITLE, head_sha=head_sha, base_sha=base_sha)),
    )
    github_api.route(
        "GET",
        f"/repos/{target_repo}/issues/{PULL}",
        github_json(
            {
                "number": PULL,
                "title": TITLE,
                "state": "open",
                "body": BODY,
                "comments": 0,
                "labels": [],
                "pull_request": {"merged_at": None},
            }
        ),
    )
    github_api.route(
        "GET",
        f"/repos/{target_repo}/issues/{ISSUE}",
        github_json({"number": ISSUE, "title": "An issue", "state": "open", "body": ""}),
    )
    github_api.route(
        "GET",
        f"/repos/{target_repo}/commits/{head_sha}/check-runs?per_page=100",
        github_json(
            {
                "check_runs": [
                    {
                        "name": "PR title / Semantic PR title",
                        "status": "completed",
                        "conclusion": "success",
                    }
                ]
            }
        ),
    )
    openspec_fake.script(("validate", CHANGE, "--strict", "--json"), 0, VALID_REPORT)
    monkeypatch.chdir(stage_repo.clone)

    result = runner.invoke(
        app, ["plan-check", str(PULL), "--repo", target_repo], catch_exceptions=False
    )

    assert (result.exit_code, result.output) == (0, "")
    assert fetches == [
        f"https://github.com/{target_repo}.git",
        f"https://github.com/{target_repo}.git",
    ]
