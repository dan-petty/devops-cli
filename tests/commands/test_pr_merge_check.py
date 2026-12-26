"""Tests for read-only `devops pr merge-check` (#9737)."""

from __future__ import annotations

import json
from collections.abc import Callable, Mapping
from typing import Any

import pytest

from devops_cli.ai.personas import Persona
from devops_cli.exceptions.k8s import ClusterJobError
from devops_cli.github.review_records import ReviewVerdict
from devops_cli.k8s.cluster_job import ITEM_LABEL, OWNER_LABEL, REPO_LABEL
from devops_cli.k8s.cluster_job_api import ClusterJob, JobState
from devops_cli.roadmap.stores.store import ImplementRecordKey, ItemField
from devops_cli.telemetry.exporter import OtlpSignal
from devops_cli.telemetry.instruments import COMMAND_TOTAL
from tests.support.fakes.github import (
    GitHubApiFake,
    github_json,
    review_record_comment,
    route_compare_files,
    route_file,
)
from tests.support.fakes.otlp import FakeCollector, metric_points
from tests.support.fakes.process import ProcessAnswer, ProcessFake
from tests.support.fakes.roadmap_store import (
    InMemoryRoadmapStore,
    encode_job_record,
    with_record,
)

pytestmark = pytest.mark.usefixtures("roadmap_store")

_REPO = "example/app"
_HEAD, _BASE, _MERGE_BASE, _OLDER = "a" * 40, "b" * 40, "c" * 40, "9" * 40
_ARCHIVE_704 = {
    "filename": "openspec/changes/archive/2026-12-14-704-x/proposal.md",
    "status": "added",
}
_PULL = f"api repos/{_REPO}/pulls/42"
_ISSUE_704 = {
    "number": 704,
    "state": "OPEN",
    "repository": {"nameWithOwner": _REPO},
    "labels": {"nodes": [{"name": "priority/p2-medium"}]},
}
_THREADS = "GetReviewThreads"
_PR_CHECKS = f"gh pr checks 42 --json name,state,bucket,workflow,link --repo {_REPO}"
_RULES = f"/repos/{_REPO}/rules/branches/main?per_page=100"
_BODY = (
    "Add a read-only merge check command for reviewed pull requests.\n\n"
    "Closes #704\nChange: `openspec/changes/archive/2026-12-14-704-x/`"
)
_TASKS_UNTICKED = "## 1. Implementation\n- [ ] Finish merge check\n"
_CRITERIA_NAMES = (
    "open_not_draft",
    "merge_state",
    "checks",
    "threads",
    "readiness",
    "active_jobs",
    "title_length",
    "review_lenses",
)
_COMMENTS = f"/repos/{_REPO}/issues/42/comments?per_page=100"


def _check(name: str, state: str = "SUCCESS", bucket: str = "pass") -> dict[str, str]:
    return {"name": name, "state": state, "bucket": bucket, "workflow": "CI", "link": ""}


def _pr(**overrides: object) -> dict[str, Any]:
    repo = {"full_name": _REPO, "default_branch": "main"}
    payload: dict[str, Any] = {
        "number": 42,
        "title": "feat(pr): add read-only merge-check command",
        "merged": False,
        "state": "open",
        "draft": False,
        "mergeable": True,
        "mergeable_state": "clean",
        "base": {"ref": "main", "sha": _BASE, "repo": repo},
        "head": {"ref": "feat/x", "sha": _HEAD, "repo": repo},
        "body": _BODY,
    }
    payload.update(overrides)
    return payload


def _record(
    comment_id: int,
    lens: Persona,
    verdict: ReviewVerdict = ReviewVerdict.CLEAN,
    *,
    head: str = _HEAD,
) -> dict[str, Any]:
    """A review record comment of `lens` on `head`, written by its own author."""
    return review_record_comment(
        comment_id,
        head=head,
        verdict=verdict,
        lens=lens,
        author=f"reviewer-{comment_id}",
        repo=_REPO,
    )


def _threads_page(*threads: dict[str, Any]) -> str:
    page = {
        "nodes": list(threads),
        "pageInfo": {"hasNextPage": False, "endCursor": None},
    }
    return json.dumps({"data": {"repository": {"pullRequest": {"reviewThreads": page}}}})


def _thread(thread_id: str, path: str = "src/main.py", line: int | None = 10) -> dict[str, Any]:
    return {
        "id": thread_id,
        "isResolved": False,
        "path": path,
        "line": line,
        "comments": {
            "nodes": [{"id": f"{thread_id}-0", "body": "Fix this", "author": {"login": "alice"}}],
            "pageInfo": {"hasNextPage": False},
        },
    }


class _GitHub:
    """PR #42 as GitHub answers it: passing every criterion unless overridden."""

    def __init__(self, api: GitHubApiFake, gh: ProcessFake) -> None:
        self.api, self.gh = api, gh
        self.pull(_pr())
        self.checks(_check("CI"))
        self.rules("CI")
        self.files(_ARCHIVE_704)
        self.comments(_record(1, Persona.DEVSECOPS), _record(2, Persona.QA))
        self.answer(_THREADS, ProcessAnswer(stdout=_threads_page()))
        self.answer("contents/openspec/changes", ProcessAnswer())
        self.closing(_ISSUE_704)

    def answer(self, route: str, answer: ProcessAnswer) -> None:
        self.gh.answer(lambda call, key=route: key in " ".join(call.argv), answer)

    def pull(self, payload: dict[str, Any]) -> None:
        self.gh.answer(
            lambda call: " ".join(call.argv).endswith(_PULL),
            ProcessAnswer(stdout=json.dumps(payload)),
        )

    def checks(self, *listed: dict[str, str]) -> None:
        self.answer(_PR_CHECKS, ProcessAnswer(stdout=json.dumps(list(listed))))

    def rules(self, *required: str) -> None:
        checks = [{"context": name} for name in required]
        rule = {"type": "required_status_checks", "parameters": {"required_status_checks": checks}}
        self.api.route("GET", _RULES, github_json([rule] if required else []))

    def files(self, *files: dict[str, str]) -> None:
        route_compare_files(self.api, _REPO, "main", _HEAD, *files, merge_base=_MERGE_BASE)

    def comments(self, *items: dict[str, Any]) -> None:
        self.api.route("GET", _COMMENTS, github_json(list(items)))

    def threads(self, *threads: dict[str, Any]) -> None:
        self.answer(_THREADS, ProcessAnswer(stdout=_threads_page(*threads)))

    def closing(self, *issues: dict[str, Any]) -> None:
        references = {"totalCount": len(issues), "nodes": list(issues)}
        closing = {"data": {"repository": {"pullRequest": {"closingIssuesReferences": references}}}}
        self.answer("closingIssuesReferences", ProcessAnswer(stdout=json.dumps(closing)))


@pytest.fixture
def github(github_api_and_gh: tuple[GitHubApiFake, ProcessFake]) -> _GitHub:
    return _GitHub(*github_api_and_gh)


@pytest.fixture
def no_jobs(monkeypatch: pytest.MonkeyPatch) -> list[dict[str, str]]:
    seen: list[dict[str, str]] = []

    def _list(labels: Mapping[str, str]) -> tuple[ClusterJob, ...]:
        seen.append(dict(labels))
        return ()

    monkeypatch.setattr("devops_cli.commands.pr._list_cluster_jobs", _list)
    return seen


def _is_read_only_gh_argv(argv: tuple[str, ...]) -> bool:
    """True when `argv` is a read-only `gh` invocation with no mutation verb or write flag."""
    if not argv or argv[0] != "gh":
        return False
    joined = " ".join(argv)
    if "mutation" in joined.lower():
        return False
    for write_flag in ("-X", "--method"):
        if write_flag in argv:
            idx = argv.index(write_flag)
            method = argv[idx + 1].upper() if idx + 1 < len(argv) else ""
            if method != "GET":
                return False
    sub = argv[1:3]
    return sub in (("pr", "checks"), ("api", "graphql")) or (
        len(argv) >= 2 and argv[1] == "api" and not any(a in ("-F", "-f") for a in argv[2:])
    )


def test_merge_check_passes_all_criteria_and_sends_only_reads(
    cli: Callable[..., Any],
    github: _GitHub,
    no_jobs: list[dict[str, str]],
) -> None:
    """Every criterion passes: exits 0, prints one PASS line per criterion, and makes only reads."""
    result = cli("pr", "merge-check", "42", "--repo", _REPO)

    assert result.exit_code == 0, result.output
    lines = [line.strip() for line in result.output.splitlines() if line.strip()]
    assert len(lines) == len(_CRITERIA_NAMES) + 1
    for line, name in zip(lines[:-1], _CRITERIA_NAMES, strict=True):
        assert line.startswith(f"PASS {name}:"), line
    assert lines[-1] == "lenses: devsecops=1 qa=1"
    assert github.gh.calls, "expected read-only gh calls"
    for call in github.gh.calls:
        assert _is_read_only_gh_argv(call.argv), f"non-read gh call: {call.argv}"
    assert no_jobs == [
        {
            OWNER_LABEL: "example",
            REPO_LABEL: "app",
            ITEM_LABEL: "704",
        }
    ]


def test_merge_check_sends_one_review_threads_query_and_names_unresolved_thread(
    cli: Callable[..., Any],
    github: _GitHub,
    no_jobs: list[dict[str, str]],
) -> None:
    """One unresolved thread fails the threads criterion, names the thread, and queries once."""
    github.threads(_thread("PRRT_kwDO_unresolved", path="src/app.py", line=42))

    result = cli("pr", "merge-check", "42", "--repo", _REPO)

    assert result.exit_code == 1, result.output
    assert "FAIL threads:" in result.output
    assert "src/app.py:42" in result.output
    assert "PRRT_kwDO_unresolved" in result.output
    thread_calls = [c for c in github.gh.calls if "reviewThreads" in " ".join(c.argv)]
    assert len(thread_calls) == 1, [c.argv for c in thread_calls]


def test_merge_check_fails_when_mergeable_state_is_behind(
    cli: Callable[..., Any],
    github: _GitHub,
    no_jobs: list[dict[str, str]],
) -> None:
    """A head behind `main` fails `merge_state` and names `behind`."""
    github.pull(_pr(mergeable_state="behind"))

    result = cli("pr", "merge-check", "42", "--repo", _REPO)

    assert result.exit_code == 1, result.output
    assert "FAIL merge_state:" in result.output
    assert "behind" in result.output


def test_merge_check_fails_when_closing_issue_has_running_job(
    cli: Callable[..., Any],
    github: _GitHub,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A `RUNNING` Job for the closing issue fails `active_jobs` and names the Job."""
    running_job = ClusterJob(
        name="devops-cli-implement-app-704-abc123",
        state=JobState.RUNNING,
    )
    monkeypatch.setattr(
        "devops_cli.commands.pr._list_cluster_jobs",
        lambda _labels: (running_job,),
    )

    result = cli("pr", "merge-check", "42", "--repo", _REPO)

    assert result.exit_code == 1, result.output
    assert "FAIL active_jobs:" in result.output
    assert "devops-cli-implement-app-704-abc123" in result.output


def test_merge_check_checks_plan_issue_for_plan_pr(
    cli: Callable[..., Any],
    github: _GitHub,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A plan PR checks cluster Jobs for the planned item in its title."""
    seen_labels: list[dict[str, str]] = []

    def _list(labels: Mapping[str, str]) -> tuple[ClusterJob, ...]:
        seen_labels.append(dict(labels))
        return (ClusterJob(name="devops-cli-plan-app-99-run1", state=JobState.RUNNING),)

    monkeypatch.setattr("devops_cli.commands.pr._list_cluster_jobs", _list)
    github.pull(
        _pr(
            title="docs(openspec): plan #99 add feature",
            body="Plans #99\n\nChange: `openspec/changes/99-add-feature/`",
        )
    )
    github.files({"filename": "openspec/changes/99-add-feature/proposal.md", "status": "added"})

    result = cli("pr", "merge-check", "42", "--repo", _REPO)

    assert result.exit_code == 1, result.output
    assert "FAIL active_jobs:" in result.output
    assert "devops-cli-plan-app-99-run1" in result.output
    assert seen_labels == [
        {
            OWNER_LABEL: "example",
            REPO_LABEL: "app",
            ITEM_LABEL: "99",
        }
    ]


def test_merge_check_fails_closed_when_job_reader_raises_cluster_job_error(
    cli: Callable[..., Any],
    github: _GitHub,
    otlp: FakeCollector,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """`ClusterJobError` fails `active_jobs`, states it cannot be checked, and stays `error`."""

    def _raise(_labels: Mapping[str, str]) -> tuple[ClusterJob, ...]:
        raise ClusterJobError("cluster unreachable")

    monkeypatch.setattr("devops_cli.commands.pr._list_cluster_jobs", _raise)

    result = cli("pr", "merge-check", "42", "--repo", _REPO)

    assert result.exit_code == 1, result.output
    assert "FAIL active_jobs:" in result.output
    assert "cannot be checked" in result.output
    points = metric_points(otlp.payloads(OtlpSignal.METRICS), COMMAND_TOTAL.name)
    assert [str(labels["status"]) for labels, _val in points] == ["error"]


def test_merge_check_reports_readiness_blocker_from_draft_readiness(
    cli: Callable[..., Any],
    github: _GitHub,
    roadmap_store: InMemoryRoadmapStore,
    no_jobs: list[dict[str, str]],
) -> None:
    """When `draft_readiness` refuses, `merge-check` exits 1 with a `FAIL readiness:` line."""
    for i in range(1, 7):
        roadmap_store.seed_issue(f"issue {i}")
    roadmap_store.seed_issue(
        "Issue 7",
        body=with_record("", encode_job_record({}, {ImplementRecordKey.PR: "42"})),
        fields={ItemField.PRIORITY: "P2-Medium"},
    )
    github.pull(
        _pr(
            head={
                "ref": "fix/7-x",
                "sha": _HEAD,
                "repo": {"full_name": _REPO, "default_branch": "main"},
            },
        )
    )
    archived_tasks_path = "openspec/changes/archive/2026-12-14-7-x/tasks.md"
    github.files({"filename": archived_tasks_path, "status": "added"})
    route_file(github.api, _REPO, archived_tasks_path, _HEAD, _TASKS_UNTICKED)

    result = cli("pr", "merge-check", "42", "--repo", _REPO)

    assert result.exit_code == 1, result.output
    assert "FAIL readiness:" in result.output
    assert "[readiness]" in result.output


def test_merge_check_fails_when_title_first_line_exceeds_72_chars(
    cli: Callable[..., Any],
    github: _GitHub,
    otlp: FakeCollector,
    no_jobs: list[dict[str, str]],
) -> None:
    """A 73-character PR title fails `title_length`, states 73, and records `verdict`."""
    title_73 = "feat(pr): add a read-only merge check command for reviewed pull requests!"
    assert len(title_73) == 73
    github.pull(_pr(title=title_73))

    result = cli("pr", "merge-check", "42", "--repo", _REPO)

    assert result.exit_code == 1, result.output
    assert "FAIL title_length:" in result.output
    assert "73" in result.output
    points = metric_points(otlp.payloads(OtlpSignal.METRICS), COMMAND_TOTAL.name)
    assert [str(labels["status"]) for labels, _val in points] == ["verdict"]


def test_merge_check_fails_open_not_draft_and_checks_criteria(
    cli: Callable[..., Any],
    github: _GitHub,
    no_jobs: list[dict[str, str]],
) -> None:
    """Draft PR with a failing check fails both `open_not_draft` and `checks`."""
    github.pull(_pr(draft=True))
    github.checks(_check("CI", state="FAILURE", bucket="fail"))

    result = cli("pr", "merge-check", "42", "--repo", _REPO)

    assert result.exit_code == 1, result.output
    assert "FAIL open_not_draft:" in result.output
    assert "FAIL checks:" in result.output


def test_merge_check_fails_closed_when_closing_issues_unreadable(
    cli: Callable[..., Any],
    github: _GitHub,
    no_jobs: list[dict[str, str]],
) -> None:
    """When `closingIssuesReferences` cannot be read, `active_jobs` fails closed."""
    github.answer("closingIssuesReferences", ProcessAnswer(returncode=1, stderr="HTTP 502"))

    result = cli("pr", "merge-check", "42", "--repo", _REPO)

    assert result.exit_code == 1, result.output
    assert "FAIL active_jobs:" in result.output
    assert "cannot be checked" in result.output
    assert no_jobs == []


def test_merge_check_passes_active_jobs_when_no_item_linked(
    cli: Callable[..., Any],
    github: _GitHub,
    no_jobs: list[dict[str, str]],
) -> None:
    """A PR in a repo without `openspec/changes/` and no closing issue passes `active_jobs`."""
    github.answer("contents/openspec/changes", ProcessAnswer(returncode=1, stderr="HTTP 404"))
    github.closing()

    result = cli("pr", "merge-check", "42", "--repo", _REPO)

    assert result.exit_code == 0, result.output
    assert "PASS active_jobs:" in result.output
    assert no_jobs == []


def test_merge_check_reads_the_review_records_once(
    cli: Callable[..., Any],
    github: _GitHub,
    no_jobs: list[dict[str, str]],
) -> None:
    """The criterion `review_lenses` uses the summary of the defect verdict: one `GET` of the issue
    comments and no `GET` of the pull request through the GitHub session (#9906)."""
    result = cli("pr", "merge-check", "42", "--repo", _REPO)

    assert result.exit_code == 0, result.output
    requested = github.api.requested
    assert [url for url in requested if "/issues/42/comments" in url] == [
        f"GET https://api.github.com{_COMMENTS}"
    ]
    assert not [url for url in requested if "/pulls/42" in url]


def test_merge_check_fails_review_lenses_for_two_clean_records_of_one_lens(
    cli: Callable[..., Any],
    github: _GitHub,
    no_jobs: list[dict[str, str]],
) -> None:
    """Two clean `devsecops` records are one lens: `review_lenses` fails and names the lens."""
    github.comments(_record(1, Persona.DEVSECOPS), _record(2, Persona.DEVSECOPS))

    result = cli("pr", "merge-check", "42", "--repo", _REPO)

    assert result.exit_code == 1, result.output
    assert "FAIL review_lenses:" in result.output
    assert "devsecops" in next(
        line for line in result.output.splitlines() if line.startswith("FAIL review_lenses:")
    )
    assert "lenses: devsecops=2" in result.output.splitlines()


def test_merge_check_does_not_count_a_record_of_an_account_with_no_write_access(
    cli: Callable[..., Any],
    github: _GitHub,
    no_jobs: list[dict[str, str]],
) -> None:
    """A record in a comment of an outside account gives no lens and no defect (#11455)."""
    outside = [
        {**_record(2, Persona.DEVSECOPS), "author_association": "NONE"},
        {**_record(3, Persona.PM, ReviewVerdict.DEFECTS), "author_association": "CONTRIBUTOR"},
    ]
    github.comments(_record(1, Persona.QA), *outside)

    result = cli("pr", "merge-check", "42", "--repo", _REPO)

    assert result.exit_code == 1, result.output
    assert "FAIL review_lenses:" in result.output
    assert "PASS readiness:" in result.output
    assert "lenses: qa=1" in result.output.splitlines()


def test_a_later_clean_record_of_another_lens_still_clears_the_merge_gate(
    cli: Callable[..., Any],
    github: _GitHub,
    no_jobs: list[dict[str, str]],
) -> None:
    """The hold of a draft reads each lens apart. The merge gate keeps its own rule: the latest
    record of the head decides (#9907, #11455)."""
    github.comments(
        _record(1, Persona.DEVSECOPS, ReviewVerdict.DEFECTS),
        {**_record(2, Persona.QA), "created_at": "2026-12-14T01:00:00Z"},
        {**_record(3, Persona.AUDITOR), "created_at": "2026-12-14T02:00:00Z"},
    )

    result = cli("pr", "merge-check", "42", "--repo", _REPO)

    assert result.exit_code == 0, result.output
    assert "PASS readiness:" in result.output


def test_merge_check_does_not_count_a_clean_record_of_an_older_commit(
    cli: Callable[..., Any],
    github: _GitHub,
    no_jobs: list[dict[str, str]],
) -> None:
    """A clean record of an older commit is stale: only the `qa` record of the head counts."""
    github.comments(_record(1, Persona.QA), _record(2, Persona.DEVSECOPS, head=_OLDER))

    result = cli("pr", "merge-check", "42", "--repo", _REPO)

    assert result.exit_code == 1, result.output
    assert "FAIL review_lenses:" in result.output
    assert "lenses: qa=1" in result.output.splitlines()


def test_merge_check_lists_only_the_clean_records_in_the_lenses_line(
    cli: Callable[..., Any],
    github: _GitHub,
    no_jobs: list[dict[str, str]],
) -> None:
    """A `defects` record of a lens does not add to its count. Its defect verdict is the concern
    of the criterion `readiness`, so the lens line only shows the clean records."""
    github.comments(
        _record(1, Persona.DEVSECOPS),
        _record(2, Persona.DEVSECOPS, ReviewVerdict.DEFECTS),
        _record(3, Persona.QA),
    )

    result = cli("pr", "merge-check", "42", "--repo", _REPO)

    assert "PASS review_lenses:" in result.output
    assert result.output.splitlines()[-1] == "lenses: devsecops=1 qa=1"


def test_merge_check_prints_none_when_the_head_has_no_review_record(
    cli: Callable[..., Any],
    github: _GitHub,
    no_jobs: list[dict[str, str]],
) -> None:
    """A pull request with no review record fails `review_lenses` and prints `lenses: none`."""
    github.comments()

    result = cli("pr", "merge-check", "42", "--repo", _REPO)

    assert result.exit_code == 1, result.output
    assert "FAIL review_lenses: 0 clean lenses" in result.output
    assert result.output.splitlines()[-1] == "lenses: none"


def test_merge_check_fails_closed_when_review_records_cannot_be_read(
    cli: Callable[..., Any],
    github: _GitHub,
    otlp: FakeCollector,
    no_jobs: list[dict[str, str]],
) -> None:
    """A failed read of the comments fails `review_lenses` as a read error, prints
    `lenses: unknown`, and leaves the status `error` as the other read failures do."""
    github.api.route("GET", _COMMENTS, github_json({"message": "Server Error"}, status=500))

    result = cli("pr", "merge-check", "42", "--repo", _REPO)

    assert result.exit_code == 1, result.output
    assert "FAIL review_lenses:" in result.output
    assert result.output.splitlines()[-1] == "lenses: unknown"
    points = metric_points(otlp.payloads(OtlpSignal.METRICS), COMMAND_TOTAL.name)
    assert [str(labels["status"]) for labels, _val in points] == ["error"]
