"""`devops roadmap return`: an item goes back to New, through its `status/*` label, with an
evidence comment."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from devops_cli.exceptions import DevOpsCLIError
from devops_cli.exceptions.git import GitHubScopeError, GitHubUnauthenticatedError
from devops_cli.roadmap.return_item import (
    ReturnPlan,
    apply_return,
    dry_run_return,
    plan_return,
    render_return_plan,
)
from devops_cli.roadmap.stores.store import GitHubState, ItemField, RefineRecordKey, StageRecordKey
from tests.support.fakes.roadmap_store import InMemoryRoadmapStore
from tests.support.roadmap_github_store import REPO as STORE_REPO
from tests.support.roadmap_github_store import issue_payload, labeled, recorded_store

REPO = "owner/repo"


def _item(store: InMemoryRoadmapStore, title: str, status: str) -> int:
    """An Item with Priority P2-Medium and `status`, both set as a person sets them."""
    return store.seed_issue(
        title,
        body="Cannot work",
        fields={ItemField.PRIORITY: "P2-Medium", ItemField.STATUS: status},
        labels=("type/bug",),
    )


def test_a_returned_item_is_new_with_the_evidence_comment() -> None:
    store = InMemoryRoadmapStore(repo=REPO)
    number = _item(store, "Unworkable item", "Ready")

    plan = plan_return(store, number, "  Upstream library removed this API.  ", REPO)
    apply_return(store, plan)

    returned = store.item(number)
    assert returned is not None
    assert plan == ReturnPlan(number, "Unworkable item", "Upstream library removed this API.", REPO)
    assert (returned.status, returned.labels, returned.job_record) == (
        "New",
        ("type/bug", "priority/p2-medium", "status/new"),
        {ItemField.STATUS: "New"},
    )
    assert [comment.body for comment in store.comments_on(number)] == [
        "Upstream library removed this API."
    ]


def test_a_returned_item_preserves_custom_marks() -> None:
    store = InMemoryRoadmapStore(repo=REPO)
    number = _item(store, "Unworkable item with marks", "Ready")

    marks = {RefineRecordKey.NEXT_STEP: "edit", StageRecordKey.PLAN_DEFECTS: None}
    plan = plan_return(store, number, "Premise failed.", REPO, marks=marks)
    apply_return(store, plan)

    returned = store.item(number)
    assert returned is not None
    assert returned.status == "New"
    assert returned.job_record.get(RefineRecordKey.NEXT_STEP) == "edit"
    assert returned.job_record.get(StageRecordKey.PLAN_DEFECTS) is None


def test_the_plan_names_the_item_the_status_and_the_evidence() -> None:
    plan = ReturnPlan(7, "Flawed feature", "Evidence.", REPO)
    assert render_return_plan(plan) == (
        "Item #7: Flawed feature\nTarget Status: New\nEvidence Comment:\nEvidence."
    )


def test_an_issue_with_no_priority_is_no_item_to_return() -> None:
    store = InMemoryRoadmapStore(repo=REPO)
    number = store.seed_issue("Candidate", labels=("status/ready",))
    with pytest.raises(DevOpsCLIError, match=f"#{number} is not an item of the roadmap"):
        plan_return(store, number, "Evidence.", REPO)


def test_a_dry_run_lists_the_issue_reads_the_label_write_and_its_read_back() -> None:
    reads, writes = dry_run_return(REPO, 42)
    assert [request.argv for request in reads] == [("gh", "api", f"repos/{REPO}/issues/42")]
    assert [request.argv for request in writes] == [
        ("gh", "api", f"repos/{REPO}/issues/42"),
        ("gh", "api", "-X", "POST", f"repos/{REPO}/issues/42/comments", "-f", "body=<comment>"),
        ("gh", "api", f"repos/{REPO}/issues/42"),
        ("gh", "api", "-X", "PATCH", f"repos/{REPO}/issues/42", "--input", "-"),
        ("gh", "api", f"repos/{REPO}/issues/42"),
    ]
    assert not any("project" in " ".join(request.argv) for request in [*reads, *writes])


def test_the_dry_run_command_makes_no_request(
    cli: Callable[..., Any], roadmap_store: InMemoryRoadmapStore
) -> None:
    result = cli(
        "roadmap", "return", "42", "--repo", REPO, "--comment", "Flawed premise", "--dry-run"
    )
    assert (result.exit_code, "Dry run: no request was made." in result.stdout) == (0, True)
    assert roadmap_store.job_writes() == []


def test_return_without_confirm_only_shows_the_plan(
    cli: Callable[..., Any], roadmap_store: InMemoryRoadmapStore
) -> None:
    number = _item(roadmap_store, "Flawed feature", "In Progress")
    result = cli("roadmap", "return", str(number), "--repo", REPO, "--comment", "Flawed premise")
    item = roadmap_store.item(number)
    assert item is not None
    assert (result.exit_code, "Plan only: pass --confirm to apply." in result.stdout) == (0, True)
    assert (item.status, roadmap_store.job_writes()) == ("In Progress", [])


def test_return_with_confirm_sets_new_and_posts_the_comment_file(
    cli: Callable[..., Any],
    roadmap_store: InMemoryRoadmapStore,
    roadmap_store_repos: list[str],
    tmp_path: Path,
) -> None:
    number = _item(roadmap_store, "Flawed feature", "In Progress")
    comment_file = tmp_path / "evidence.txt"
    comment_file.write_text("Detailed evidence from upstream docs.", encoding="utf-8")

    result = cli(
        "roadmap",
        "return",
        str(number),
        "--repo",
        REPO,
        "--comment-file",
        str(comment_file),
        "--confirm",
    )

    item = roadmap_store.item(number)
    assert item is not None
    assert (result.exit_code, item.status, roadmap_store_repos) == (0, "New", [REPO])
    assert [comment.body for comment in roadmap_store.comments_on(number)] == [
        "Detailed evidence from upstream docs."
    ]


def test_return_needs_an_evidence_comment(cli: Callable[..., Any]) -> None:
    result = cli("roadmap", "return", "42", "--repo", REPO)
    assert result.exit_code == 1


def test_return_takes_no_ref(cli: Callable[..., Any]) -> None:
    """Return reads no repository file, so it has no ref to read one at."""
    result = cli("roadmap", "return", "42", "--repo", REPO, "--comment", "x", "--ref", "main")
    assert result.exit_code == 2


def test_plan_return_refuses_tracker_and_names_open_sub_issues_and_related_issues() -> None:
    """Returning a tracker sets it to New where refine and stage ignore it; `plan_return` refuses
    trackers and names open sub-issues and open related issues instead."""
    store = InMemoryRoadmapStore(repo=REPO)
    open_sub = store.seed_issue(
        "fix(roadmap): first child task",
        fields={ItemField.PRIORITY: "P2-Medium", ItemField.STATUS: "Ready"},
        labels=("type/bug",),
    )
    closed_sub = store.seed_issue(
        "fix(roadmap): done child task",
        fields={ItemField.PRIORITY: "P2-Medium", ItemField.STATUS: "Ready"},
        labels=("type/bug",),
        state=GitHubState.CLOSED,
    )
    related_open = store.seed_issue(
        "feat(roadmap): related work",
        fields={ItemField.PRIORITY: "P2-Medium", ItemField.STATUS: "Ready"},
        labels=("type/feature",),
    )
    tracker = store.seed_issue(
        "feat(roadmap): tracker issue",
        body=f"Umbrella issue. Related: #{related_open}\n",
        fields={ItemField.PRIORITY: "P2-Medium", ItemField.STATUS: "New"},
        labels=("type/epic",),
    )
    store.add_sub_issue(tracker, open_sub)
    store.add_sub_issue(tracker, closed_sub)
    before = store.job_writes()

    with pytest.raises(DevOpsCLIError) as exc_info:
        plan_return(store, tracker, "Too broad for one pull request.", REPO)

    message = str(exc_info.value)
    assert f"#{tracker}" in message
    assert f"#{open_sub}" in message
    assert f"#{related_open}" in message
    assert f"#{closed_sub}" not in message
    assert store.job_writes() == before


def test_return_command_refuses_empty_epic_tracker_without_writes(
    cli: Callable[..., Any], roadmap_store: InMemoryRoadmapStore
) -> None:
    """A `type/epic` tracker with no open sub-issues is still refused with closing/splitting
    guidance and makes no write."""
    epic = roadmap_store.seed_issue(
        "feat(roadmap): empty epic",
        body="Tracks upcoming improvements.",
        fields={ItemField.PRIORITY: "P2-Medium", ItemField.STATUS: "Ready"},
        labels=("type/epic",),
    )

    result = cli(
        "roadmap",
        "return",
        str(epic),
        "--repo",
        REPO,
        "--comment",
        "Cannot be built as a single PR.",
        "--confirm",
    )

    stored = roadmap_store.item(epic)
    assert stored is not None
    assert (result.exit_code, stored.status, roadmap_store.job_writes()) == (1, "Ready", [])
    assert "tracker" in result.output.lower()
    assert "sub-issue" in result.output.lower()


def test_manual_return_clears_implement_run_keys() -> None:
    """apply_return clears implement run keys when returning an item to New (#5251)."""
    from devops_cli.roadmap.stores.store import ImplementRecordKey

    store = InMemoryRoadmapStore(repo=REPO)
    number = _item(store, "Stuck item", "Blocked")
    item = store.item(number)
    assert item is not None
    store.set_marks(
        item,
        {
            ImplementRecordKey.JOB: "devops-cli-runner-1",
            ImplementRecordKey.STOPPED: "push",
            ImplementRecordKey.FAILURE: "types",
            ImplementRecordKey.BRANCH: "feat/1-old-branch",
            ImplementRecordKey.PR: "5105",
            ImplementRecordKey.CANCEL_TRY: "5105:abc",
            ImplementRecordKey.CONTINUATIONS: "1",
        },
    )

    apply_return(store, plan_return(store, number, "Close plan and replan.", REPO))

    returned = store.item(number)
    assert returned is not None
    for cleared in (
        ImplementRecordKey.JOB,
        ImplementRecordKey.STOPPED,
        ImplementRecordKey.FAILURE,
        ImplementRecordKey.BRANCH,
        ImplementRecordKey.PR,
        ImplementRecordKey.CANCEL_TRY,
    ):
        assert returned.job_record.get(cleared) is None
    assert returned.job_record.get(ImplementRecordKey.CONTINUATIONS) == "1"


def test_apply_return_leaves_status_unchanged_and_names_issues_write_on_403() -> None:
    """When the comment POST fails with 403 integration refusal, Status stays unchanged (#3707)."""
    issue = labeled(
        issue_payload(740, title="Unworkable item"), "priority/p2-medium", "status/ready"
    )
    store, runner = recorded_store(
        {
            "-X POST": (1, "gh: Resource not accessible by integration (HTTP 403)"),
            f"repos/{STORE_REPO}/issues?": [issue],
            f"repos/{STORE_REPO}/issues/740": issue,
        }
    )
    plan = plan_return(store, 740, "Blocked by upstream change.", STORE_REPO)

    with pytest.raises(GitHubScopeError) as err:
        apply_return(store, plan)

    text = str(err.value)
    assert ("issues: write" in text, "HTTP 403" in text) == (True, True)
    assert runner.writes == [
        [
            "api",
            "-X",
            "POST",
            f"repos/{STORE_REPO}/issues/740/comments",
            "-f",
            "body=Blocked by upstream change.",
        ]
    ]


@pytest.mark.parametrize(
    ("error", "expected_tokens"),
    [
        (
            GitHubUnauthenticatedError(
                "gh has no GitHub login that GitHub accepts (gh: Bad credentials (HTTP 401)); "
                "log in with `gh auth login`, or set GH_TOKEN to a valid token",
                operation="roadmap.write",
            ),
            ("401", "gh auth login", "GH_TOKEN"),
        ),
        (
            GitHubScopeError(
                "The GitHub token lacks `issues: write` to comment on #1 (HTTP 403).",
                operation="roadmap.write",
            ),
            ("issues: write", "HTTP 403"),
        ),
    ],
    ids=["401", "403-issues-write"],
)
def test_return_command_exits_one_and_preserves_status_when_comment_is_refused(
    cli: Callable[..., Any],
    roadmap_store: InMemoryRoadmapStore,
    error: Exception,
    expected_tokens: tuple[str, ...],
) -> None:
    """A refused comment write exits 1 with remediation text and leaves Status unchanged (#3707)."""
    number = _item(roadmap_store, "Unworkable item", "Ready")
    roadmap_store.fail_write(write="comment", item=number, error=error)

    result = cli(
        "roadmap", "return", str(number), "--repo", REPO, "--comment", "Broken.", "--confirm"
    )

    item = roadmap_store.item(number)
    assert item is not None
    assert (result.exit_code, item.status, roadmap_store.job_writes()) == (1, "Ready", [])
    for token in expected_tokens:
        assert token in result.output
