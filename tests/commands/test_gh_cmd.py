"""Test suite for devops gh CLI command group."""

from __future__ import annotations

import json
import subprocess
import time
from pathlib import Path
from typing import TYPE_CHECKING, Any
from unittest.mock import patch

import pytest
from typer.testing import CliRunner, Result

from devops_cli.commands.gh import app, milestones_app
from devops_cli.github.projects import load_project_template
from devops_cli.roadmap.stores.store import GitHubState
from devops_cli.telemetry.instruments import GITHUB_REQUESTS_TOTAL
from tests.support.fakes.process import ProcessAnswer, ProcessFake
from tests.support.gh_process import answer_origin, gh_argv, mentions
from tests.support.paths import REPO_ROOT

if TYPE_CHECKING:
    from collections.abc import Callable

    from tests.support.fakes.clock import ClockFake
    from tests.support.fakes.otlp import FakeCollector
    from tests.support.fakes.roadmap_store import InMemoryRoadmapStore

runner = CliRunner()


def _board_with_every_view() -> str:
    """`gh api graphql`'s reply for a repository that links the template's board, which has
    every view the template names."""
    template = load_project_template()
    board = {
        "id": "PVT_2",
        "number": 2,
        "title": template.name,
        "views": {"nodes": [{"name": view.name} for view in template.views]},
    }
    return json.dumps({"data": {"repository": {"projectsV2": {"nodes": [board]}}}})


def test_gh_labels_list(gh_edge: ProcessFake) -> None:
    """devops gh label list prints gh label list output unchanged."""
    payload = '[{"name":"type/feature"},{"name":"type/bug"}]\n'
    gh_edge.answer(["gh", "label", "list"], ProcessAnswer(stdout=payload))
    result = runner.invoke(app, ["label", "list"])
    assert result.exit_code == 0
    assert result.output == payload


def test_gh_labels_sync_dry_run(gh_edge: ProcessFake) -> None:
    """devops gh label sync --dry-run previews label reconciliations without mutations."""
    result = runner.invoke(app, ["label", "sync", "--dry-run"])
    assert result.exit_code == 0
    assert "DRY RUN" in result.output or "dry-run" in result.output.lower() or "5" in result.output
    assert gh_argv(gh_edge) == []


def test_gh_labels_sync_exits_nonzero_when_unauthenticated(
    tmp_path: Path, gh_edge: ProcessFake
) -> None:
    """`devops gh label sync` fails when gh cannot list or create labels (#961).

    With no token and gh logged out, the label list came back empty, every create failed
    unseen, and the command still printed "Label sync complete" and exited 0.
    """
    labels_file = tmp_path / "labels.yml"
    labels_file.write_text("- name: type/bug\n  color: D73A4A\n", encoding="utf-8")
    gh_edge.answer(["gh", "label"], ProcessAnswer(returncode=1, stderr="gh auth login required"))

    result = runner.invoke(app, ["label", "sync", "-f", str(labels_file), "-R", "o/r"])

    assert (
        result.exit_code,
        "Label sync complete" in result.output,
        "gh auth login required" in result.output,
    ) == (1, False, True)


def test_gh_labels_list_asks_for_every_label(gh_edge: ProcessFake) -> None:
    """`devops gh label list` asks gh for more than its default 30 labels."""
    gh_edge.answer(["gh", "label", "list"], ProcessAnswer(stdout='[{"name": "type/bug"}]'))
    runner.invoke(app, ["label", "list", "-R", "o/r"])
    argv = gh_argv(gh_edge)[0]
    # Without --limit, gh lists 30.
    assert (int(argv[argv.index("--limit") + 1]) if "--limit" in argv else 30) > 30


def test_gh_milestones_list(roadmap_store: InMemoryRoadmapStore) -> None:
    """devops gh milestones list prints each milestone with its number and progress rate."""
    roadmap_store.seed_milestone("Q4 hardening")
    roadmap_store.seed_issue("Done", state=GitHubState.CLOSED, milestone="Q4 hardening")

    result = runner.invoke(milestones_app, ["list", "-R", "example/repo"])
    assert (result.exit_code, "Q4 hardening" in result.output, "100.0%" in result.output) == (
        0,
        True,
        True,
    )


def test_gh_views_list() -> None:
    """devops gh views list displays the views of the project template."""
    result = runner.invoke(app, ["views", "list"])
    assert result.exit_code == 0


def test_gh_views_spec() -> None:
    """devops gh views spec outputs JSON schema for GitHub Projects v2 views."""
    result = runner.invoke(app, ["views", "spec"])
    assert result.exit_code == 0
    assert "layout" in result.output


def _pages_status_output(gh_edge: ProcessFake, build_type: str, path: str) -> Result:
    """The result of `devops gh pages status` for a site of the build type with the source
    branch `main` at the path."""
    payload = {
        "status": "built",
        "html_url": "https://dan-petty.github.io/devops-cli/",
        "build_type": build_type,
        "source": {"branch": "main", "path": path},
        "https_enforced": True,
    }
    gh_edge.answer(
        ["gh", "api", "repos/dan-petty/devops-cli/pages"],
        ProcessAnswer(stdout=json.dumps(payload)),
    )
    return runner.invoke(app, ["pages", "status", "--repo", "dan-petty/devops-cli"])


def test_gh_pages_status(gh_edge: ProcessFake) -> None:
    """devops gh pages status outputs site deployment panel. For a workflow build it names the
    workflow and no source branch, which GitHub does not use for that build (#5212)."""
    result = _pages_status_output(gh_edge, "workflow", "/docs")
    assert result.exit_code == 0
    assert "BUILT" in result.output
    assert "https://dan-petty.github.io/devops-cli/" in result.output
    assert "Build Type: workflow" in result.output
    assert "a GitHub Actions workflow deploys the site" in result.output
    assert "Source Branch" not in result.output


def test_gh_pages_status_of_a_legacy_build_names_the_source_branch(gh_edge: ProcessFake) -> None:
    """devops gh pages status names the source branch and its path for a legacy build (#5212)."""
    result = _pages_status_output(gh_edge, "legacy", "/")
    assert result.exit_code == 0
    assert "Source Branch: main (path: /)" in result.output
    assert "Build Type: legacy" in result.output
    assert "GitHub Actions workflow" not in result.output


def test_gh_pages_verify(tmp_path: Path) -> None:
    """devops gh pages verify passes on valid configuration."""
    (tmp_path / "zensical.toml").write_text(
        '[project]\nsite_name = "My Project"\nsite_url = "https://example.github.io/test/"\n'
        'repo_url = "https://github.com/example/test"\n',
        encoding="utf-8",
    )
    docs_dir = tmp_path / "docs"
    docs_dir.mkdir()
    (docs_dir / "index.md").write_text("# Hello World\n", encoding="utf-8")
    result = runner.invoke(app, ["pages", "verify", "--dir", str(tmp_path)])
    assert result.exit_code == 0
    assert "compliant" in result.output.lower()


def test_gh_issues_list(gh_edge: ProcessFake) -> None:
    """devops gh issue list forwards search, json, jq, template, and limit to gh unchanged."""
    gh_edge.answer(
        ["gh", "issue", "list"],
        ProcessAnswer(stdout='[{"number":7}]\n'),
    )
    result = runner.invoke(
        app,
        [
            "issue",
            "list",
            "--search",
            "label:type/bug",
            "--json",
            "number",
            "--jq",
            ".[].number",
            "-L",
            "50",
            "--repo",
            "dan-petty/devops-cli",
        ],
    )
    assert result.exit_code == 0
    assert '[{"number":7}]' in result.output
    assert gh_argv(gh_edge) == [
        [
            "issue",
            "list",
            "--state",
            "open",
            "--limit",
            "50",
            "--search",
            "label:type/bug",
            "--json",
            "number",
            "--jq",
            ".[].number",
            "--repo",
            "dan-petty/devops-cli",
        ]
    ]


def test_gh_issues_view_forwards_comments_json_jq_and_template(gh_edge: ProcessFake) -> None:
    """devops gh issue view delegates to gh and prints stdout unchanged."""
    gh_edge.answer(
        ["gh", "issue", "view"],
        ProcessAnswer(stdout="alice: looks good\n"),
    )
    result = runner.invoke(
        app,
        ["issue", "view", "42", "--comments", "--json", "title", "--jq", ".title"],
    )
    assert result.exit_code == 0
    assert result.output == "alice: looks good\n"
    assert gh_argv(gh_edge) == [
        ["issue", "view", "42", "--comments", "--json", "title", "--jq", ".title"]
    ]


def test_gh_issues_view_forwards_template_and_unknown_field_error(
    gh_edge: ProcessFake,
) -> None:
    """devops gh issue view forwards --template and passes gh's error and exit code unchanged."""
    gh_edge.answer(
        ["gh", "issue", "view"],
        ProcessAnswer(returncode=1, stderr='Unknown JSON field: "nosuchfield"\nValid: title\n'),
    )
    result = runner.invoke(
        app,
        ["issue", "view", "42", "--template", "{{.title}}", "--json", "nosuchfield"],
    )
    assert result.exit_code == 1
    assert 'Unknown JSON field: "nosuchfield"' in result.output
    assert "Valid: title" in result.output
    assert gh_argv(gh_edge) == [
        ["issue", "view", "42", "--json", "nosuchfield", "--template", "{{.title}}"]
    ]


def test_gh_issues_create(gh_edge: ProcessFake) -> None:
    """devops gh issue create hands flags including --body-file to gh and prints output unchanged."""
    gh_edge.answer(
        ["gh", "issue", "create"],
        ProcessAnswer(stdout="https://github.com/dan-petty/devops-cli/issues/99\n"),
    )
    result = runner.invoke(
        app,
        [
            "issue",
            "create",
            "--repo",
            "dan-petty/devops-cli",
            "--title",
            "fix(cli): bug fix",
            "--body",
            "details",
            "--milestone",
            "2026-11",
            "--label",
            "type/bug",
        ],
    )
    assert result.exit_code == 0
    assert result.output == "https://github.com/dan-petty/devops-cli/issues/99\n"
    assert gh_argv(gh_edge) == [
        [
            "issue",
            "create",
            "--repo",
            "dan-petty/devops-cli",
            "--title",
            "fix(cli): bug fix",
            "--body",
            "details",
            "--milestone",
            "2026-11",
            "--label",
            "type/bug",
        ]
    ]


def test_gh_issues_create_with_body_file(gh_edge: ProcessFake) -> None:
    """devops gh issue create forwards --body-file/-F to gh issue create."""
    gh_edge.answer(
        ["gh", "issue", "create"],
        ProcessAnswer(stdout="https://github.com/dan-petty/devops-cli/issues/100\n"),
    )
    result = runner.invoke(
        app,
        ["issue", "create", "--title", "T", "--body-file", "f.md"],
    )
    assert result.exit_code == 0
    assert result.output == "https://github.com/dan-petty/devops-cli/issues/100\n"
    assert gh_argv(gh_edge) == [["issue", "create", "--title", "T", "--body-file", "f.md"]]


def test_gh_issues_triage_reports_the_items_and_the_candidates(
    roadmap_store: InMemoryRoadmapStore,
) -> None:
    """An Item is checked for its type/* and scope/* labels, and an open issue with no
    priority/* label is reported once, as awaiting intake (#742, #2399)."""
    compliant = roadmap_store.seed_issue(
        "compliant", labels=("type/bug", "scope/cli", "priority/p2-medium")
    )
    unscoped = roadmap_store.seed_issue("unscoped", labels=("type/bug", "priority/p3-low"))
    candidate = roadmap_store.seed_issue("candidate", labels=("type/bug",))
    result = runner.invoke(app, ["issue", "triage", "--repo", "dan-petty/devops-cli"])
    output = _flat(result.output)
    assert (
        result.exit_code,
        "1 (33.3%)" in output,
        f"Missing scope/* 1 #{unscoped}" in output,
        f"Awaiting Intake 1 #{candidate}" in output,
        f"#{compliant}" in output,
        "Missing Priority" in output,
        "missing required taxonomy labels." in output,
        "type/bug: 3" in output,
        "Total Open" in output,
    ) == (0, True, True, True, False, False, True, True, True)


def test_gh_issues_triage_opens_the_roadmap_store_once(
    roadmap_store: InMemoryRoadmapStore, roadmap_store_repos: list[str]
) -> None:
    """The audit and the counts read one store: each store lists every issue of the
    repository, so a second store doubles the time and the memory of the command (#9765)."""
    roadmap_store.seed_issue("item", labels=("type/bug", "scope/cli", "priority/p2-medium"))
    result = runner.invoke(app, ["issue", "triage", "--repo", "dan-petty/devops-cli"])
    assert (result.exit_code, roadmap_store_repos) == (0, ["dan-petty/devops-cli"])


def test_gh_issues_triage_does_not_hide_a_failed_read(
    roadmap_store: InMemoryRoadmapStore,
) -> None:
    """A rate limit on the read of the issues fails the command."""
    from devops_cli.exceptions.git import GitHubRateLimitError

    limited = GitHubRateLimitError("API rate limit exceeded")
    with patch.object(roadmap_store, "candidates", side_effect=limited):
        result = runner.invoke(app, ["issue", "triage", "--repo", "dan-petty/devops-cli"])
    assert result.exit_code != 0


def test_gh_issues_status(gh_edge: ProcessFake) -> None:
    """devops gh issue status runs gh issue status and prints output unchanged."""
    gh_edge.answer(
        ["gh", "issue", "status"],
        ProcessAnswer(stdout="Issues assigned to you\n  #42  Fix bug\n"),
    )
    result = runner.invoke(app, ["issue", "status"])
    assert result.exit_code == 0
    assert result.output == "Issues assigned to you\n  #42  Fix bug\n"
    assert gh_argv(gh_edge) == [["issue", "status"]]


def test_gh_issue_commands_do_not_call_rest_helpers(
    gh_edge: ProcessFake, monkeypatch: pytest.MonkeyPatch
) -> None:
    """view, list, and status never call get_repository_issue/issues or old request builders."""
    import devops_cli.github.issues as issues_mod

    def _boom(*_args: Any, **_kwargs: Any) -> Any:
        raise AssertionError("REST helper must not be called")

    for name in (
        "get_repository_issue",
        "get_repository_issues",
        "issues_list_requests",
        "issues_status_requests",
    ):
        monkeypatch.setattr(issues_mod, name, _boom)

    for subcmd in ("view", "list", "status"):
        gh_edge.answer(["gh", "issue", subcmd], ProcessAnswer(stdout=f"{subcmd}-ok\n"))

    r_view = runner.invoke(app, ["issue", "view", "1"])
    r_list = runner.invoke(app, ["issue", "list"])
    r_status = runner.invoke(app, ["issue", "status"])
    assert (r_view.exit_code, r_view.output) == (0, "view-ok\n")
    assert (r_list.exit_code, r_list.output) == (0, "list-ok\n")
    assert (r_status.exit_code, r_status.output) == (0, "status-ok\n")


def test_gh_issue_passthrough_dry_run(gh_edge: ProcessFake) -> None:
    """--dry-run prints planned gh argv for view, list, status, and create and starts no process."""
    r_view = runner.invoke(
        app, ["issue", "view", "42", "--comments", "--json", "title", "--dry-run"]
    )
    r_list = runner.invoke(app, ["issue", "list", "--search", "x", "--dry-run"])
    r_status = runner.invoke(app, ["issue", "status", "--json", "number", "--dry-run"])
    r_create = runner.invoke(app, ["issue", "create", "--body-file", "f.md", "--dry-run"])
    assert (
        r_view.exit_code,
        r_list.exit_code,
        r_status.exit_code,
        r_create.exit_code,
        len(gh_edge.calls),
    ) == (0, 0, 0, 0, 0)
    assert "--comments" in r_view.output
    assert "--search x" in _flat(r_list.output)
    assert "gh issue status" in _flat(r_status.output)
    assert "--body-file f.md" in _flat(r_create.output)


def test_gh_project_list(gh_edge: ProcessFake) -> None:
    """devops gh project list displays remote project boards."""
    projects = [
        {
            "number": 2,
            "title": "Roadmap Board",
            "state": "open",
            "node_id": "PVT_123",
            "html_url": "https://github.com/orgs/test/projects/2",
        }
    ]
    gh_edge.answer(
        ["gh", "api", "users/test/projectsV2"], ProcessAnswer(stdout=json.dumps(projects))
    )
    result = runner.invoke(app, ["project", "list", "--owner", "test"])
    assert result.exit_code == 0
    assert "Roadmap Board" in result.output
    assert "OPEN" in result.output


def test_gh_project_audit(gh_edge: ProcessFake) -> None:
    """devops gh project audit outputs alignment results."""
    gh_edge.answer(["gh", "api", "graphql"], ProcessAnswer(stdout=_board_with_every_view()))
    result = runner.invoke(app, ["project", "audit", "--repo", "dan-petty/devops-cli"])
    assert result.exit_code == 0
    assert "COMPLIANT" in result.output


def test_gh_views_audit(gh_edge: ProcessFake) -> None:
    """devops gh views audit displays view compliance table."""
    gh_edge.answer(["gh", "api", "graphql"], ProcessAnswer(stdout=_board_with_every_view()))
    result = runner.invoke(app, ["views", "audit", "--repo", "dan-petty/devops-cli"])
    assert result.exit_code == 0
    assert "Project Views Compliance" in result.output


def _flat(output: str) -> str:
    """CLI output with Rich's line wrapping undone."""
    return " ".join(output.split())


def test_gh_pr_threads_alias(gh_edge: ProcessFake) -> None:
    """devops gh pr threads list functions as an alias to devops pr threads list."""
    no_threads = {
        "data": {"repository": {"pullRequest": {"reviewThreads": {"nodes": [], "pageInfo": {}}}}}
    }
    gh_edge.answer(mentions("GetReviewThreads"), ProcessAnswer(stdout=json.dumps(no_threads)))
    result = runner.invoke(app, ["pr", "threads", "list", "83", "--repo", "dan-petty/devops-cli"])
    assert result.exit_code == 0
    assert "No review threads found" in result.output


def test_gh_rate_limit_table(process_fake: ProcessFake) -> None:
    """devops gh rate-limit starts one gh child and displays formatted rate limit table."""
    reset = int(time.time()) + 10
    mock_payload = {
        "resources": {
            "core": {"limit": 5000, "used": 10, "remaining": 4990, "reset": reset},
            "graphql": {"limit": 5000, "used": 1000, "remaining": 4000, "reset": reset},
            "search": {"limit": 30, "used": 2, "remaining": 28, "reset": reset},
            "code_scanning_autofix": {"limit": 10, "used": 1, "remaining": 9, "reset": reset},
        }
    }
    process_fake.answer(["gh", "api", "rate_limit"], ProcessAnswer(stdout=json.dumps(mock_payload)))
    result = runner.invoke(app, ["rate-limit"])
    assert result.exit_code == 0
    assert [call.argv for call in process_fake.calls] == [("gh", "api", "rate_limit")]
    assert "GitHub API Rate Limits" in result.output
    for res_name in mock_payload["resources"]:
        assert res_name in result.output
    assert "Rate Limiter Activity" in result.output


def test_gh_runs_list(gh_edge: ProcessFake) -> None:
    """devops gh run list renders recent workflow runs table."""
    mock_runs = json.dumps(
        [
            {
                "databaseId": 12345678,
                "name": "CI Quality Gate",
                "status": "completed",
                "conclusion": "success",
                "headBranch": "feat/181",
                "event": "push",
                "url": "https://example.com/org/repo/actions/runs/12345678",
            }
        ]
    )
    answer_origin(gh_edge, "owner/repo")
    gh_edge.answer(["gh", "run", "list"], ProcessAnswer(stdout=mock_runs))
    result = runner.invoke(app, ["run", "list"])
    assert result.exit_code == 0
    assert "CI Quality Gate" in result.output
    assert "12345678" in result.output


def test_gh_runs_view_failed_logs(gh_edge: ProcessFake) -> None:
    """devops gh run view with --log-failed fetches failed workflow logs."""
    answer_origin(gh_edge, "owner/repo")
    gh_edge.answer(
        ["gh", "run", "view"], ProcessAnswer(stdout="Error: Step failed with exit code 1")
    )
    result = runner.invoke(app, ["run", "view", "12345678", "--log-failed"])
    assert result.exit_code == 0
    assert "Step failed" in result.output
    args = gh_argv(gh_edge)[0]
    assert "run" in args
    assert "view" in args
    assert "12345678" in args
    assert "--log-failed" in args


def test_gh_issues_edit_success(gh_edge: ProcessFake) -> None:
    """devops gh issue edit forwards gh flags without REST lookups (#5226)."""
    gh_edge.answer(
        ["gh", "issue", "edit"], ProcessAnswer(stdout="https://github.com/owner/repo/issues/185\n")
    )
    result = runner.invoke(
        app,
        [
            "issue",
            "edit",
            "185",
            "--title",
            "Updated Title",
            "--body-file",
            "body.md",
            "--remove-milestone",
            "--add-label",
            "type/bug",
            "--add-assignee",
            "octocat",
            "--remove-assignee",
            "hubot",
            "--repo",
            "owner/repo",
        ],
    )
    assert result.exit_code == 0
    assert gh_argv(gh_edge) == [
        [
            "issue",
            "edit",
            "185",
            "--repo",
            "owner/repo",
            "--title",
            "Updated Title",
            "--body-file",
            "body.md",
            "--remove-milestone",
            "--add-label",
            "type/bug",
            "--add-assignee",
            "octocat",
            "--remove-assignee",
            "hubot",
        ]
    ]


@pytest.mark.parametrize(
    "removed_args",
    [("--state", "open"), ("-s", "open"), ("--clear-milestone",)],
)
def test_gh_issues_edit_rejects_removed_flags(
    gh_edge: ProcessFake, removed_args: tuple[str, ...]
) -> None:
    result = runner.invoke(app, ["issue", "edit", "185", *removed_args])
    assert result.exit_code == 2
    assert gh_edge.calls == []


def test_gh_issues_edit_error_masked(gh_edge: ProcessFake) -> None:
    """devops gh issue edit masks secret tokens in error output."""
    gh_edge.answer(
        ["gh", "issue", "edit"],
        ProcessAnswer(
            returncode=1,
            stderr="HTTP 401: Bad credentials token ghp_secrettoken1234567890abcdefghijklmn",
        ),
    )
    result = runner.invoke(app, ["issue", "edit", "185", "--title", "New Title"])
    assert result.exit_code == 1
    assert "ghp_secrettoken" not in result.output


def test_gh_issues_edit_dry_run_and_create_assignee_project(gh_edge: ProcessFake) -> None:
    """edit and create --dry-run forward gh flags cleanly without invoking REST helpers."""
    e_dry = runner.invoke(
        app,
        ["issue", "edit", "7", "--remove-milestone", "--add-label", "x", "--dry-run"],
    )
    c_dry = runner.invoke(
        app,
        [
            "issue",
            "create",
            "-t",
            "A title",
            "-F",
            "body.md",
            "-a",
            "octocat",
            "-l",
            "type/bug",
            "-m",
            "v1",
            "-p",
            "Roadmap",
            "--dry-run",
        ],
    )
    assert (e_dry.exit_code, c_dry.exit_code, gh_edge.calls) == (0, 0, [])
    assert "--remove-milestone" in _flat(e_dry.output)
    assert "--assignee octocat" in _flat(c_dry.output)
    assert "--project Roadmap" in _flat(c_dry.output)


def test_gh_rate_limit_error_masked(process_fake: ProcessFake, clock: ClockFake) -> None:
    """devops gh rate-limit masks secrets on error."""
    process_fake.answer(
        ["gh", "api", "rate_limit"],
        ProcessAnswer(returncode=1, stderr="Error ghp_secrettoken1234567890abcdefghijklmn"),
    )
    result = runner.invoke(app, ["rate-limit"])
    assert result.exit_code == 1
    assert "ghp_secrettoken" not in result.output


def test_gh_runs_list_error_masked(gh_edge: ProcessFake) -> None:
    """devops gh run list masks secrets on error."""
    answer_origin(gh_edge, "owner/repo")
    gh_edge.answer(
        ["gh", "run", "list"],
        ProcessAnswer(returncode=1, stderr="Error ghp_secrettoken1234567890abcdefghijklmn"),
    )
    result = runner.invoke(app, ["run", "list"])
    assert result.exit_code == 1
    assert "ghp_secrettoken" not in result.output


def test_gh_runs_view_error_masked(gh_edge: ProcessFake) -> None:
    """devops gh run view masks secrets on error."""
    answer_origin(gh_edge, "owner/repo")
    gh_edge.answer(
        ["gh", "run", "view"],
        ProcessAnswer(returncode=1, stderr="Error ghp_secrettoken1234567890abcdefghijklmn"),
    )
    result = runner.invoke(app, ["run", "view", "123456"])
    assert result.exit_code == 1
    assert "ghp_secrettoken" not in result.output


def test_a_run_log_is_masked_before_the_run_view_helper_returns_it() -> None:
    """The helper masks the output of a successful `gh run view` itself, so a caller that prints
    the text without the console's own masking leaks no secret (#1883). The runner it is given
    receives the run-log timeout."""
    from devops_cli.config.defaults import DEFAULT_GH_RUN_LOG_TIMEOUT_SECONDS
    from devops_cli.github.run_view import RunViewResult, fetch_workflow_run_view

    asked: list[tuple[list[str], dict[str, object]]] = []

    def runner(cmd: list[str], **kwargs: object) -> subprocess.CompletedProcess[str]:
        asked.append((cmd, kwargs))
        return subprocess.CompletedProcess(
            cmd, 0, stdout="Job log ghp_secrettoken1234567890abcdefghijklmn\n", stderr=""
        )

    result = fetch_workflow_run_view(123, job="456", runner=runner)
    assert result == RunViewResult(0, "Job log <masked-github-token>\n", "")
    assert asked == [
        (
            ["run", "view", "123", "--job", "456"],
            {"check": False, "timeout": DEFAULT_GH_RUN_LOG_TIMEOUT_SECONDS},
        )
    ]


def test_gh_runs_view_prints_a_run_log_masked_and_gives_gh_the_run_log_timeout(
    gh_edge: ProcessFake,
) -> None:
    """`devops gh run view` prints the log of a successful run with a secret masked, and gives
    gh the run-log timeout, which is longer than the timeout of one request (#1883)."""
    from devops_cli.config.defaults import DEFAULT_GH_RUN_LOG_TIMEOUT_SECONDS

    gh_edge.answer(
        ["gh", "run", "view"],
        ProcessAnswer(stdout="Job log ghp_secrettoken1234567890abcdefghijklmn\n"),
    )
    result = runner.invoke(app, ["run", "view", "123456", "--log", "--repo", "owner/repo"])
    view = next(call for call in gh_edge.calls if call.argv[1:3] == ("run", "view"))
    assert (result.exit_code, result.output, view.timeout) == (
        0,
        "Job log <masked-github-token>\n",
        DEFAULT_GH_RUN_LOG_TIMEOUT_SECONDS,
    )


def test_gh_rate_limit_json(process_fake: ProcessFake) -> None:
    """devops gh rate-limit --format json starts one gh child and outputs valid json."""
    reset = int(time.time()) + 10
    mock_payload = {
        "resources": {
            "core": {"limit": 5000, "used": 1, "remaining": 4999, "reset": reset},
            "graphql": {"limit": 5000, "used": 10, "remaining": 4990, "reset": reset},
            "code_scanning_autofix": {"limit": 10, "used": 1, "remaining": 9, "reset": reset},
        }
    }
    process_fake.answer(["gh", "api", "rate_limit"], ProcessAnswer(stdout=json.dumps(mock_payload)))
    result = runner.invoke(app, ["rate-limit", "--format", "json"])
    assert result.exit_code == 0
    assert [call.argv for call in process_fake.calls] == [("gh", "api", "rate_limit")]
    parsed = json.loads(result.output)
    assert set(parsed["resources"].keys()) == set(mock_payload["resources"].keys())
    assert "total_throttles" in parsed
    assert "total_wait_seconds" in parsed


def test_gh_rate_limit_invalid_format(gh_edge: ProcessFake) -> None:
    """devops gh rate-limit --format invalid exits with error."""
    result = runner.invoke(app, ["rate-limit", "--format", "xml"])
    assert result.exit_code == 2
    assert "Unsupported format" not in result.output


def test_gh_runs_list_json(gh_edge: ProcessFake) -> None:
    """devops gh run list --json forwards gh JSON fields and prints gh stdout."""
    mock_runs = json.dumps([{"databaseId": 1234, "name": "CI", "status": "completed"}])
    gh_edge.answer(["gh", "run", "list"], ProcessAnswer(stdout=mock_runs))
    result = runner.invoke(app, ["run", "list", "--json", "databaseId,name,status"])
    assert result.exit_code == 0
    parsed = json.loads(result.output)
    assert len(parsed) == 1
    assert parsed[0]["databaseId"] == 1234
    assert gh_argv(gh_edge) == [["run", "list", "--json", "databaseId,name,status"]]


def test_gh_runs_list_options(gh_edge: ProcessFake) -> None:
    """devops gh run list forwards branch and repo flags."""
    gh_edge.answer(["gh", "run", "list"], ProcessAnswer(stdout="[]"))
    result = runner.invoke(app, ["run", "list", "--branch", "feat/test", "--repo", "custom/repo"])
    assert result.exit_code == 0
    cmd = gh_argv(gh_edge)[0]
    assert "--branch" in cmd
    assert "feat/test" in cmd
    assert "--repo" in cmd
    assert "custom/repo" in cmd


def test_gh_runs_view_full_log_and_job(gh_edge: ProcessFake) -> None:
    """devops gh run view forwards --log, --job, and --repo."""
    gh_edge.answer(["gh", "run", "view"], ProcessAnswer(stdout="Job log content\n"))
    result = runner.invoke(
        app, ["run", "view", "999", "--log", "--job", "build", "--repo", "custom/repo"]
    )
    assert result.exit_code == 0
    assert "Job log content" in result.output
    cmd = gh_argv(gh_edge)[0]
    assert "--log" in cmd
    assert "--job" in cmd
    assert "build" in cmd
    assert "--repo" in cmd
    assert "custom/repo" in cmd


def test_gh_run_list_passes_gh_flags_dry_run_and_forwards_exit_code(gh_edge: ProcessFake) -> None:
    """`devops gh run list` forwards real gh filter/JSON flags unchanged and preserves gh output
    and exit code while rejecting removed `-n` and `-f/--format` (#8468)."""
    dry = runner.invoke(
        app,
        [
            "run",
            "list",
            "-L",
            "5",
            "-w",
            "ci.yml",
            "-s",
            "failure",
            "--json",
            "databaseId,status",
            "--jq",
            ".[0].status",
            "--dry-run",
        ],
    )
    assert dry.exit_code == 0, dry.output
    assert gh_edge.calls == []
    dry_text = " ".join(dry.output.split())
    for expected in (
        "gh run list",
        "--limit 5",
        "--workflow ci.yml",
        "--status failure",
        "--json databaseId,status",
        "--jq '.[0].status'",
    ):
        assert expected in dry_text

    gh_edge.answer(["gh", "run", "list"], ProcessAnswer(returncode=3, stdout="[]\n"))
    live = runner.invoke(app, ["run", "list", "-L", "5"])
    assert (live.exit_code, live.output, gh_argv(gh_edge)) == (
        3,
        "[]\n",
        [["run", "list", "--limit", "5"]],
    )

    assert runner.invoke(app, ["run", "list", "-n", "5"]).exit_code == 2
    assert runner.invoke(app, ["run", "list", "-f", "json"]).exit_code == 2


def test_gh_run_view_accepts_json_jq_attempt_and_exit_status(gh_edge: ProcessFake) -> None:
    """`devops gh run view` supports `--json`, `-q/--jq`, `-a/--attempt`, and `--exit-status` (#8468)."""
    dry = runner.invoke(
        app,
        ["run", "view", "1", "--json", "status", "--attempt", "2", "--exit-status", "--dry-run"],
    )
    assert dry.exit_code == 0, dry.output
    assert gh_edge.calls == []
    dry_text = " ".join(dry.output.split())
    for expected in ("gh run view 1", "--json status", "--attempt 2", "--exit-status"):
        assert expected in dry_text

    gh_edge.answer(["gh", "run", "view"], ProcessAnswer(stdout='"completed"\n'))
    live = runner.invoke(app, ["run", "view", "1", "--json", "status", "-q", ".status"])
    assert (live.exit_code, live.output, gh_argv(gh_edge)) == (
        0,
        '"completed"\n',
        [["run", "view", "1", "--json", "status", "--jq", ".status"]],
    )


def test_gh_run_download_forwards_options_and_dry_run(gh_edge: ProcessFake) -> None:
    """`devops gh run download` forwards `-n/--name`, `-p/--pattern`, and `-D/--dir` (#8468)."""
    dry = runner.invoke(
        app, ["run", "download", "1", "-n", "artifact", "-p", "*.log", "-D", "out", "--dry-run"]
    )
    assert dry.exit_code == 0, dry.output
    assert gh_edge.calls == []
    dry_text = " ".join(dry.output.split())
    for expected in ("gh run download 1", "--name artifact", "--pattern '*.log'", "--dir out"):
        assert expected in dry_text

    gh_edge.answer(["gh", "run", "download"], ProcessAnswer(stdout=""))
    live = runner.invoke(
        app, ["run", "download", "1", "-n", "artifact", "-p", "*.log", "-D", "out", "-R", "o/r"]
    )
    assert live.exit_code == 0
    assert gh_argv(gh_edge) == [
        [
            "run",
            "download",
            "1",
            "--name",
            "artifact",
            "--pattern",
            "*.log",
            "--dir",
            "out",
            "--repo",
            "o/r",
        ]
    ]


def test_gh_api_basic(gh_edge: ProcessFake) -> None:
    """devops gh api executes request and outputs result."""
    gh_edge.answer(
        ["gh", "api", "repos/test/repo"], ProcessAnswer(stdout='{"name": "test-repo"}\n')
    )
    result = runner.invoke(app, ["api", "repos/test/repo"])
    assert result.exit_code == 0
    assert "test-repo" in result.output
    assert gh_argv(gh_edge) == [["api", "repos/test/repo"]]


def test_gh_api_masks_a_token_of_a_json_reply_and_keeps_the_reply_valid_json(
    gh_edge: ProcessFake,
) -> None:
    """The contents reply of a private repository has a `download_url` with a `token=` query
    parameter. The printed reply hides the token, and a caller still parses it (#2569)."""
    url = "https://raw.example.com/octo/private/main/f.txt"
    reply = json.dumps({"name": "f.txt", "download_url": f"{url}?token=AGJ4EXAMPLE1234567890"})
    gh_edge.answer(
        ["gh", "api", "repos/octo/private/contents/f.txt"], ProcessAnswer(stdout=reply + "\n")
    )
    result = runner.invoke(app, ["api", "repos/octo/private/contents/f.txt"])

    assert result.exit_code == 0
    assert json.loads(result.output) == {
        "name": "f.txt",
        "download_url": f"{url}?token=<masked-token>",
    }
    assert gh_argv(gh_edge) == [["api", "repos/octo/private/contents/f.txt"]]


def test_gh_api_options_and_forwarding(gh_edge: ProcessFake) -> None:
    """`devops gh api` forwards HTTP method, `--paginate`, `--slurp`, `-q`, `-t`, and `--cache`."""
    gh_edge.answer(["gh", "api"], ProcessAnswer(stdout="Filtered Output\n"))
    result = runner.invoke(
        app,
        [
            "api",
            "repos/test/repo/issues",
            "-X",
            "POST",
            "--paginate",
            "--slurp",
            "-q",
            ".title",
            "-t",
            "{{.title}}",
            "--cache",
            "60m",
            "-f",
            "title=BugReport",
        ],
    )
    assert result.exit_code == 0
    assert "Filtered Output" in result.output
    args = gh_argv(gh_edge)[0]
    assert args == [
        "api",
        "repos/test/repo/issues",
        "-X",
        "POST",
        "--paginate",
        "--slurp",
        "-q",
        ".title",
        "-t",
        "{{.title}}",
        "--cache",
        "60m",
        "-f",
        "title=BugReport",
    ]


@pytest.mark.parametrize(
    ("cli_args", "expected_args"),
    [
        (["api", "repos/o/r/issues", "--paginate"], ["api", "repos/o/r/issues", "--paginate"]),
        (
            ["api", "repos/o/r/issues", "--paginate", "--slurp"],
            ["api", "repos/o/r/issues", "--paginate", "--slurp"],
        ),
        (["api", "user", "--cache", "60m"], ["api", "user", "--cache", "60m"]),
        (
            ["api", "repos/o/r/issues", "--paginate", "--jq", ".number"],
            ["api", "repos/o/r/issues", "--paginate", "-q", ".number"],
        ),
    ],
    ids=["paginate", "slurp", "cache", "jq"],
)
def test_gh_api_forwards_native_flags_to_gh(
    gh_edge: ProcessFake, cli_args: list[str], expected_args: list[str]
) -> None:
    """`devops gh api` forwards `--paginate`, `--slurp`, `--cache`, and `--jq` directly to `gh`."""
    gh_edge.answer(["gh", "api"], ProcessAnswer(stdout="[]\n"))
    result = runner.invoke(app, cli_args)
    assert (result.exit_code, gh_argv(gh_edge)) == (0, [expected_args])


def test_gh_api_help_shows_cache_and_omits_cache_ttl() -> None:
    """`devops gh api --help` holds `--cache` and no `--cache-ttl`."""
    result = runner.invoke(app, ["api", "--help"])
    assert (result.exit_code, "--cache" in result.output, "--cache-ttl" in result.output) == (
        0,
        True,
        False,
    )


def test_gh_api_does_not_cache_repeated_reads(gh_edge: ProcessFake) -> None:
    """`run_gh` keeps no response cache so repeated `--cache 60m` calls reach `gh` each time."""
    gh_edge.answer(["gh", "api", "user"], ProcessAnswer(stdout='{"login":"octo"}\n'))
    first = runner.invoke(app, ["api", "user", "--cache", "60m"])
    second = runner.invoke(app, ["api", "user", "--cache", "60m"])
    assert (first.exit_code, second.exit_code, gh_argv(gh_edge)) == (
        0,
        0,
        [["api", "user", "--cache", "60m"], ["api", "user", "--cache", "60m"]],
    )


def test_gh_api_paginate_counts_one_request_for_the_call(
    gh_edge: ProcessFake, otlp: FakeCollector
) -> None:
    """A paginated `devops gh api --paginate` call counts as one request in the pacing ledger."""
    gh_edge.answer(
        ["gh", "api", "repos/o/r/issues"],
        ProcessAnswer(stdout='[{"number": 1}]\n[{"number": 2}]\n'),
    )
    result = runner.invoke(app, ["api", "repos/o/r/issues", "--paginate"])
    assert result.exit_code == 0
    assert otlp.points(GITHUB_REQUESTS_TOTAL.name) == [
        (
            {
                "resource": "core",
                "method": "GET",
                "status": "none",
                "repo": "other",
                "row": "other",
            },
            1.0,
        )
    ]


def test_api_pages_module_is_removed() -> None:
    """`devops_cli.github.api_pages` is deleted and cannot be imported."""
    import importlib

    with pytest.raises(ModuleNotFoundError, match="api_pages"):
        importlib.import_module("devops_cli.github.api_pages")


def test_gh_api_hands_gh_its_paginate_and_jq_flags_unchanged(gh_edge: ProcessFake) -> None:
    """`devops gh api --paginate -q` reaches gh as typed: gh follows the `Link` pages and applies
    the filter itself, and what it prints is printed (#983)."""
    from devops_cli.config.constants import CONST_GH_CLI

    argv = ["api", "repos/:owner/:repo/issues", "--paginate", "-q", ".[].number"]
    gh_edge.answer(["gh", *argv], ProcessAnswer(stdout="1\n2\n3\n"))
    result = runner.invoke(app, argv)
    assert (result.exit_code, result.output, gh_argv(gh_edge)) == (0, "1\n2\n3\n", [argv])
    assert gh_edge.calls[-1].argv[0] == CONST_GH_CLI


def test_gh_api_prints_the_number_a_jq_filter_selects_from_the_rate_limit(
    process_fake: ProcessFake,
) -> None:
    """`devops gh api rate_limit --jq '.resources.graphql.remaining'` prints the number that gh
    selects and exits 0. gh runs once (#1886)."""
    from devops_cli.config.constants import CONST_GH_CLI

    process_fake.answer(["gh", "api", "rate_limit"], ProcessAnswer(stdout="4321\n"))
    jq = ".resources.graphql.remaining"
    result = runner.invoke(app, ["api", "rate_limit", "--jq", jq])
    assert (result.exit_code, result.output, [list(c.argv) for c in process_fake.calls]) == (
        0,
        "4321\n",
        [[CONST_GH_CLI, "api", "rate_limit", "-q", jq]],
    )


@pytest.mark.parametrize(
    ("flags", "timeout_default"),
    [
        pytest.param(["--paginate"], "DEFAULT_GH_API_PAGINATE_TIMEOUT_SECONDS", id="paginated"),
        pytest.param([], "DEFAULT_GH_SUBPROCESS_TIMEOUT_SECONDS", id="one-page"),
    ],
)
def test_gh_api_gives_a_paginated_walk_the_listing_timeout(
    flags: list[str], timeout_default: str, gh_edge: ProcessFake
) -> None:
    """gh walks every `Link` page of a `--paginate` call in one process, so the whole walk gets
    the listing's timeout rather than one request's."""
    from devops_cli.config import defaults

    gh_edge.answer(["gh", "api", "repos/:owner/:repo/issues"], ProcessAnswer(stdout="[]\n"))
    result = runner.invoke(app, ["api", "repos/:owner/:repo/issues", *flags])
    listing = next(call for call in gh_edge.calls if "repos/:owner/:repo/issues" in call.argv)
    assert (result.exit_code, listing.timeout) == (0, getattr(defaults, timeout_default))


def test_gh_api_error_masked(gh_edge: ProcessFake, clock: ClockFake) -> None:
    """devops gh api masks sensitive tokens on request failure."""
    gh_edge.answer(
        ["gh", "api", "rate_limit"],
        ProcessAnswer(
            returncode=1,
            stderr="HTTP 403: API rate limit exceeded token ghp_secretkey1234567890abcdefghijkl",
        ),
    )
    result = runner.invoke(app, ["api", "rate_limit"])
    assert result.exit_code == 1
    assert "GitHub API request failed" in result.output
    assert "ghp_secretkey" not in result.output


@pytest.mark.parametrize(
    ("argv", "expected_route"),
    [
        (["api", "repos/o/r/transfer", "-X", "POST"], "repos/o/r/transfer"),
        (["api", "/repos/o/r/rulesets/1?force=true", "-X", "PUT"], "repos/o/r/rulesets/1"),
        (
            ["api", "repos/o/r/actions/secrets/KEY", "-f", "encrypted_value=abc"],
            "repos/o/r/actions/secrets/KEY",
        ),
        (["api", "orgs/o", "-X", "PATCH"], "orgs/o"),
        (["api", "repos/o/r", "-X", "PATCH"], "repos/o/r"),
        (
            ["api", "repos/o/r/actions/runs/241/pending_deployments", "-X", "POST"],
            "deployment review",
        ),
        (
            ["api", "repos/o/r/actions/runs/241/deployment_protection_rule", "-X", "POST"],
            "deployment review",
        ),
    ],
)
def test_gh_api_agent_protected_write_refused(
    gh_edge: ProcessFake,
    agent_caller: None,
    argv: list[str],
    expected_route: str,
) -> None:
    """An agent caller writing to a protected route via `devops gh api` is refused without running `gh` (#5316)."""
    result = runner.invoke(app, argv)
    text = _flat(result.output)

    assert (result.exit_code, expected_route in text, gh_argv(gh_edge)) == (1, True, [])
    assert "owner" in text.lower() or "person" in text.lower()
    assert "Traceback" not in result.output


def test_gh_api_person_protected_write_allowed(gh_edge: ProcessFake, person_caller: None) -> None:
    """A person caller writing to a protected route runs `gh` once (#5316)."""
    gh_edge.answer(["gh", "api", "repos/o/r/transfer"], ProcessAnswer(stdout="{}\n"))

    result = runner.invoke(app, ["api", "repos/o/r/transfer", "-X", "POST"])

    assert (result.exit_code, gh_argv(gh_edge)) == (
        0,
        [["api", "repos/o/r/transfer", "-X", "POST"]],
    )


def test_gh_api_agent_protected_write_dry_run_prints_request(
    gh_edge: ProcessFake, agent_caller: None
) -> None:
    """`--dry-run` on a protected route prints the method and endpoint for an agent without running `gh` (#5316)."""
    result = runner.invoke(app, ["api", "repos/o/r/transfer", "-X", "POST", "--dry-run"])
    text = _flat(result.output)

    assert (result.exit_code, gh_argv(gh_edge)) == (0, [])
    assert "POST" in text
    assert "repos/o/r/transfer" in text


@pytest.mark.parametrize(
    "endpoint",
    [
        "/repos/o/r/issues",
        "/repos/o/r/pulls",
        "/repos/o/r/labels",
        "/repos/o/r/actions/workflows/1/dispatches",
    ],
)
def test_gh_api_agent_open_routes_allowed(
    gh_edge: ProcessFake, agent_caller: None, endpoint: str
) -> None:
    """Issue, pull request, label, and workflow dispatch writes remain open for agent callers (#5316)."""
    gh_edge.answer(["gh", "api", endpoint], ProcessAnswer(stdout="{}\n"))

    result = runner.invoke(app, ["api", endpoint, "-X", "POST"])

    assert (result.exit_code, gh_argv(gh_edge)) == (0, [["api", endpoint, "-X", "POST"]])


@pytest.mark.parametrize(
    "argv",
    [["issue", "list", "-R", "octo/repo"], ["label", "sync", "-R", "octo/repo"]],
    ids=["issues-list", "labels-sync"],
)
def test_gh_commands_report_no_identity_without_a_traceback(
    argv: list[str], tmp_path: Path, no_github_identity: None
) -> None:
    """Without a gh login, `devops gh` prints the unauthenticated error and exits 1."""
    labels = tmp_path / "labels.yml"
    labels.write_text("- name: bug\n  color: d73a4a\n", encoding="utf-8")
    extra = ["--file", str(labels)] if argv[0] == "labels" else []
    result = runner.invoke(app, [*argv, *extra])
    assert (result.exit_code, type(result.exception), "gh auth login" in result.output) == (
        1,
        SystemExit,
        True,
    )


def test_gh_issues_list_reports_a_refused_token_as_the_unauthenticated_error(
    process_fake: ProcessFake, clock: ClockFake
) -> None:
    """`gh api rate_limit` fails `HTTP 401: Bad credentials` before `gh issue list` is paced:
    the command prints the unauthenticated error, without a traceback, exits 1 and sends no
    listing (#983)."""
    process_fake.answer(
        ["gh", "api", "rate_limit"], ProcessAnswer(returncode=1, stderr="HTTP 401: Bad credentials")
    )
    result = runner.invoke(app, ["issue", "list", "-R", "octo/repo"])
    text = _flat(result.output)
    assert (
        result.exit_code,
        type(result.exception),
        "gh has no GitHub login that GitHub accepts (HTTP 401: Bad credentials)" in text,
        "gh auth login" in text,
        "Failed to refresh rate limits" in text,
        "Traceback" in result.output,
        [list(call.argv) for call in process_fake.calls],
    ) == (1, SystemExit, True, True, False, False, [["gh", "api", "rate_limit"]])


def test_gh_issues_list_reports_a_refresh_that_timed_out_as_the_unread_error(
    process_fake: ProcessFake, clock: ClockFake
) -> None:
    """`gh api rate_limit` runs past its timeout before `gh issue list` is paced: the command
    prints the unread error, without a traceback, exits 1 and sends no listing (#983)."""
    process_fake.answer(
        ["gh", "api", "rate_limit"],
        ProcessAnswer(side_effect=subprocess.TimeoutExpired(["gh", "api", "rate_limit"], 10.0)),
    )
    result = runner.invoke(app, ["issue", "list", "-R", "octo/repo"])
    assert (
        result.exit_code,
        type(result.exception),
        "Failed to refresh rate limits from GitHub API: gh api rate_limit timed out after 10 "
        "seconds" in _flat(result.output),
        "Traceback" in result.output,
    ) == (1, SystemExit, True, False)


def test_views_sync_prints_gh_s_scope_list_as_gh_wrote_it(gh_edge: ProcessFake) -> None:
    """gh names the missing scope as `[read:project]`, which Rich would read as a markup tag and
    drop; the warning prints gh's text as written (#983)."""
    gh_edge.answer(
        ["gh", "project", "list"],
        ProcessAnswer(
            returncode=1,
            stderr="error: your authentication token is missing required scopes [read:project]\n"
            "To request it, run:  gh auth refresh -s read:project",
        ),
    )
    result = runner.invoke(app, ["views", "sync", "-R", "octo/repo"])
    assert (result.exit_code, "[read:project]" in _flat(result.output)) == (0, True)


# The command names of gh 2.x that a `devops gh` command mirrors (#4835, #5323).
GH_NOUNS = (
    "issue",
    "pr",
    "run",
    "label",
    "secret",
    "project",
    "api",
    "status",
    "repo",
    "ruleset",
    "variable",
    "org",
)


@pytest.mark.parametrize("noun", GH_NOUNS)
def test_a_devops_gh_command_that_mirrors_gh_has_the_gh_name(
    noun: str, cli: Callable[..., Result]
) -> None:
    """An agent types the gh name, so `devops gh <noun>` is a command for each gh noun (#4835)."""
    assert cli("gh", noun, "--help").exit_code == 0


@pytest.mark.parametrize(
    ("old", "new"),
    [
        ("issues", "issue"),
        ("runs", "run"),
        ("labels", "label"),
        ("secrets", "secret"),
        ("rate_limit", "rate-limit"),
    ],
)
def test_an_old_name_is_a_usage_error_that_names_the_new_one(
    old: str, new: str, cli: Callable[..., Result]
) -> None:
    """The old name is not an alias: it exits 2 and Click suggests the new name (#4835)."""
    result = cli("gh", old, "list")
    assert (
        result.exit_code,
        f"No such command '{old}'. Did you mean '{new}'" in _flat(result.output),
    ) == (
        2,
        True,
    )


def test_gh_project_has_no_sync_or_reconcile(cli: Callable[..., Result]) -> None:
    """`devops gh project` exposes no `sync` or `reconcile` subcommand (#5291)."""
    import re

    result = cli("gh", "project", "--help")
    assert result.exit_code == 0
    for cmd in ("sync", "reconcile"):
        assert cli("gh", "project", cmd, "--help").exit_code == 2
    source = (REPO_ROOT / "src/devops_cli/commands/gh.py").read_text(encoding="utf-8")
    assert not re.search(r"\bsync_remote_project\b", source)
    assert not re.search(r"\breconcile_project_custom_fields\b", source)
    assert not re.search(r"\breconcile_dry_run\b", source)


def test_help_has_no_board_sync_or_reconcile() -> None:
    """English help catalog contains no reference to `devops gh project sync` or `reconcile` (#5291)."""
    from devops_cli.lang.en.help import HELP

    help_text = (REPO_ROOT / "src/devops_cli/lang/en/help.py").read_text(encoding="utf-8")
    assert "devops gh project sync" not in help_text
    assert "devops gh project reconcile" not in help_text
    assert not hasattr(HELP.gh, "project_sync")
    assert not hasattr(HELP.gh, "project_reconcile")


@pytest.mark.parametrize(
    ("group", "attr"),
    [
        ("label", "label_app"),
        ("milestones", "milestones_app"),
        ("project", "project_app"),
        ("views", "views_app"),
        ("pages", "pages_app"),
        ("issue", "issue_app"),
        ("run", "run_app"),
        ("secret", "secret_app"),
        ("pr", "pr"),
        ("repo", "repo_app"),
        ("ruleset", "ruleset_app"),
        ("variable", "variable_app"),
        ("org", "org_app"),
    ],
)
def test_every_gh_subgroup_shows_own_help_text(group: str, attr: str) -> None:
    """Every `devops gh` sub-group displays its own summary in `gh --help` and `<group> --help` (#5323)."""
    from devops_cli.docs.generator import DocGenerator
    from devops_cli.lang.en.help import HELP

    expected = HELP.pr.app if attr == "pr" else getattr(HELP.gh, attr)
    group_help = _flat(runner.invoke(app, [group, "--help"]).output)
    assert expected in group_help
    assert HELP.gh.app not in group_help

    gh_doc_rows = {
        sub.name.split()[-1]: sub.summary
        for g in DocGenerator().introspect_all_groups()
        if g.name == "gh"
        for sub in g.commands
        if sub.is_group
    }
    assert gh_doc_rows.get(group) == expected


@pytest.mark.parametrize(
    ("argv", "expected_fragment"),
    [
        (
            ["repo", "view", "octo/app", "--branch", "main", "--dry-run"],
            "gh repo view octo/app --branch main",
        ),
        (
            ["ruleset", "list", "--repo", "octo/app", "--limit", "10", "--dry-run"],
            "gh ruleset list --limit 10 --repo octo/app",
        ),
        (
            ["variable", "list", "--repo", "octo/app", "--dry-run"],
            "gh variable list --repo octo/app",
        ),
        (["org", "list", "--limit", "5", "--dry-run"], "gh org list --limit 5"),
        (
            ["repo", "edit", "octo/app", "--description", "Demo", "--dry-run"],
            "gh repo edit octo/app --description Demo",
        ),
    ],
)
def test_new_gh_passthrough_dry_run_prints_planned_argv(
    gh_edge: ProcessFake,
    person_caller: None,
    argv: list[str],
    expected_fragment: str,
) -> None:
    """New `gh` pass-through commands print planned `gh` argv in `--dry-run` with zero gh calls (#5323)."""
    result = runner.invoke(app, argv)
    assert (result.exit_code, expected_fragment in _flat(result.output), gh_edge.calls) == (
        0,
        True,
        [],
    )


@pytest.mark.parametrize(
    ("argv", "expected_cmd"),
    [
        (
            ["repo", "edit", "octo/app", "--description", "Demo"],
            ["repo", "edit", "octo/app", "--description", "Demo"],
        ),
        (["repo", "archive", "octo/app", "--yes"], ["repo", "archive", "octo/app", "--yes"]),
        (["repo", "unarchive", "octo/app", "--yes"], ["repo", "unarchive", "octo/app", "--yes"]),
        (["repo", "rename", "new-name", "--yes"], ["repo", "rename", "new-name", "--yes"]),
        (
            ["repo", "autolink", "create", "TICKET-", "https://example.com/{num}"],
            ["repo", "autolink", "create", "TICKET-", "https://example.com/{num}"],
        ),
        (
            ["repo", "autolink", "delete", "7", "--yes"],
            ["repo", "autolink", "delete", "7", "--yes"],
        ),
        (
            ["repo", "deploy-key", "add", "id.pub", "--title", "ci"],
            ["repo", "deploy-key", "add", "id.pub", "--title", "ci"],
        ),
        (["repo", "deploy-key", "delete", "9"], ["repo", "deploy-key", "delete", "9"]),
        (
            ["variable", "set", "ENV_NAME", "--body", "prod"],
            ["variable", "set", "ENV_NAME", "--body", "prod"],
        ),
        (["variable", "delete", "ENV_NAME"], ["variable", "delete", "ENV_NAME"]),
    ],
)
def test_new_gh_write_verbs_refuse_agent_and_allow_person(
    gh_edge: ProcessFake,
    monkeypatch: pytest.MonkeyPatch,
    argv: list[str],
    expected_cmd: list[str],
) -> None:
    """Every new `gh` write verb refuses an agent caller before running `gh`, while a person reaches `gh` (#5323)."""
    from tests.support.agent_markers import agent_marker_names

    for name in agent_marker_names():
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("AI_AGENT", "codex")
    agent_result = runner.invoke(app, [*argv, "--dry-run"])
    assert (agent_result.exit_code, gh_edge.calls) == (1, [])
    assert (
        "agent" in _flat(agent_result.output).lower()
        or "person" in _flat(agent_result.output).lower()
    )

    for name in agent_marker_names():
        monkeypatch.delenv(name, raising=False)
    gh_edge.answer(["gh", *expected_cmd], ProcessAnswer(stdout="ok\n"))
    person_result = runner.invoke(app, argv)
    assert (person_result.exit_code, gh_argv(gh_edge)) == (0, [expected_cmd])


def test_new_gh_read_passthrough_forwards_flags(gh_edge: ProcessFake) -> None:
    """`repo list`, `autolink view`, `deploy-key list`, `ruleset check`, `variable get`, and `org list` pass flags through (#5323)."""
    gh_edge.answer(
        ["gh", "repo", "list", "dan-petty", "--limit", "10", "--json", "name"],
        ProcessAnswer(stdout="[]\n"),
    )
    gh_edge.answer(
        ["gh", "repo", "autolink", "view", "3", "--repo", "o/r"],
        ProcessAnswer(stdout='{"id":3}\n'),
    )
    gh_edge.answer(
        ["gh", "repo", "deploy-key", "list", "--repo", "o/r"],
        ProcessAnswer(stdout="[]\n"),
    )
    gh_edge.answer(
        ["gh", "ruleset", "check", "main", "--repo", "o/r"],
        ProcessAnswer(stdout="ok\n"),
    )
    gh_edge.answer(
        ["gh", "variable", "get", "FOO", "--env", "prod", "--repo", "o/r"],
        ProcessAnswer(stdout="bar\n"),
    )
    gh_edge.answer(["gh", "org", "list", "--limit", "5"], ProcessAnswer(stdout="dan-petty\n"))

    r1 = runner.invoke(app, ["repo", "list", "dan-petty", "-L", "10", "--json", "name"])
    r2 = runner.invoke(app, ["repo", "autolink", "view", "3", "-R", "o/r"])
    r3 = runner.invoke(app, ["repo", "deploy-key", "list", "-R", "o/r"])
    r4 = runner.invoke(app, ["ruleset", "check", "main", "-R", "o/r"])
    r5 = runner.invoke(app, ["variable", "get", "FOO", "--env", "prod", "-R", "o/r"])
    r6 = runner.invoke(app, ["org", "list", "--limit", "5"])

    assert [r.exit_code for r in (r1, r2, r3, r4, r5, r6)] == [0, 0, 0, 0, 0, 0]
    assert len(gh_edge.calls) == 6


def test_gh_issue_list_forwards_new_filters_and_repeated_labels(
    cli: Any, gh_edge: ProcessFake
) -> None:
    """`devops gh issue list` forwards `-A`, `-a`, `--mention`, `--app`, `--type`, and repeated `-l` (#8891)."""
    res = cli(
        "gh",
        "issue",
        "list",
        "-A",
        "octocat",
        "-a",
        "octocat",
        "--mention",
        "octocat",
        "--type",
        "Bug",
        "-l",
        "bug",
        "-l",
        "docs",
        "--dry-run",
    )
    assert res.exit_code == 0, res.output
    assert "gh issue list" in res.output
    for token in (
        "--author",
        "--assignee",
        "--mention",
        "--type",
        "Bug",
        "--label bug",
        "--label docs",
    ):
        assert token in res.output
    assert gh_edge.calls == []


@pytest.mark.parametrize(
    "argv",
    [
        ["gh", "run", "list", "-R", "evil.example.com/o/r"],
        ["gh", "run", "list", "-R", "https://evil.example.com/o/r"],
        ["gh", "pr", "list", "-R", "evil.example.com/o/r"],
        ["gh", "issue", "view", "1", "-R", "evil.example.com/o/r"],
        ["pr", "view", "1", "-R", "evil.example.com/o/r"],
        ["gh", "api", "--hostname", "example.com", "user"],
        ["gh", "api", "https://evil.example.com/x"],
    ],
)
def test_gh_and_pr_refuse_non_github_host_without_requests(
    cli: Any,
    refuse_requests: list[str],
    gh_edge: ProcessFake,
    argv: list[str],
) -> None:
    """Commands under `devops gh` and `devops pr` exit 2 and send no request for another host (#8891)."""
    res = cli(*argv)
    assert res.exit_code == 2
    assert gh_edge.calls == []


@pytest.mark.parametrize(
    "header_args",
    [
        ["-H", "Accept: application/vnd.github.v3.diff"],
        ["--header", "X-GitHub-Api-Version: 2022-11-28"],
        ["--header=Accept: application/json"],
    ],
)
def test_gh_api_dry_run_takes_a_header_value(
    cli: Any, refuse_requests: list[str], gh_edge: ProcessFake, header_args: list[str]
) -> None:
    """A header value after `-H` or `--header` passes the host guard and sends no request (#9205)."""
    res = cli("gh", "api", "repos/example/example/pulls/1", *header_args, "--dry-run")
    assert (res.exit_code, gh_edge.calls) == (0, [])


@pytest.mark.parametrize(
    "extra",
    [
        "https://evil.example.com/x",
        "HTTPS://evil.example.com/x",
        "//evil.example.com/x",
        " http://api.github.com/user",
    ],
)
def test_gh_api_refuses_a_url_of_another_host_in_an_extra_argument(
    cli: Any, refuse_requests: list[str], gh_edge: ProcessFake, extra: str
) -> None:
    """An extra argument that starts like a URL of another host exits 2 and sends no request (#9205)."""
    res = cli("gh", "api", "repos/example/example", extra, "--dry-run")
    assert (res.exit_code, gh_edge.calls) == (2, [])


def test_gh_allows_github_com_repo_and_api_url_dry_run(cli: Any, gh_edge: ProcessFake) -> None:
    """`OWNER/REPO` and `https://api.github.com/...` pass host checks under `--dry-run` (#8891)."""
    r1 = cli("gh", "run", "list", "-R", "owner/repo", "--dry-run")
    r2 = cli("gh", "api", "https://api.github.com/user", "--dry-run")
    assert (r1.exit_code, r2.exit_code, gh_edge.calls) == (0, 0, [])
