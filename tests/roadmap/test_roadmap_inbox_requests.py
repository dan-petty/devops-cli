"""The reads of `devops roadmap inbox` and their plan (#2915).

The plan lists the same listings the store reads, built by the same functions, so a dry run
cannot drift from a run. The inbox sends only reads, and never reads the listing of every issue.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from datetime import UTC, datetime
from typing import Any

import pytest

from devops_cli.config.constants import (
    CONST_ROADMAP_IMPLEMENT_RETRY_COMMENT,
    CONST_ROADMAP_LABELS_PATH,
)
from devops_cli.lang import MESSAGES
from devops_cli.roadmap import inbox as inbox_module
from devops_cli.roadmap.inbox import Inbox, InboxKind, InboxLine, read_inbox
from devops_cli.roadmap.request_plan import StoreRequests, inbox_requests
from devops_cli.roadmap.stores.github_store import (
    issues_endpoint,
    labels_endpoint,
    listing_path,
    path_commits_args,
    pulls_endpoint,
)
from devops_cli.roadmap.stores.store import (
    ImplementRecordKey,
    encode_job_record,
    with_record,
)
from devops_cli.roadmap.workflow_labels import WORKFLOW_LABELS
from tests.support.fakes.github import API
from tests.support.fakes.github_repository import GitHubFake
from tests.support.fakes.model import ModelFake
from tests.support.roadmap_github_store import REPO as STORE_REPO
from tests.support.roadmap_github_store import fake_store

REPO = "example/roadmap"


def _urls(plan: tuple[object, ...] | list[object]) -> list[str]:
    return [request.argv[1] for request in plan if request.argv[0] == "GET"]  # type: ignore[attr-defined]


def test_the_plan_of_each_listing_is_the_path_the_store_reads() -> None:
    store = StoreRequests(REPO)
    assert (
        _urls(store.open_items()),
        _urls(store.open_pulls()),
        _urls(store.repository_labels()),
    ) == (
        [f"{API}{listing_path(issues_endpoint(REPO, 'state=open'))}"],
        [f"{API}{listing_path(pulls_endpoint(REPO))}"],
        [f"{API}{listing_path(labels_endpoint(REPO))}"],
    )


def test_a_listing_is_read_once_and_again_for_each_page() -> None:
    page = MESSAGES.roadmap.plan_repeat_page
    assert [r.repeat for r in StoreRequests(REPO).open_pulls()] == [page]


def test_the_inbox_plan_reads_open_issues_not_every_issue_and_writes_nothing() -> None:
    reads, writes = inbox_requests(REPO)
    urls = _urls(reads)
    assert (
        writes,
        any("state=all" in url for url in urls),
        any("state=open" in url and "/issues?" in url for url in urls),
    ) == ((), False, True)


def test_the_commit_of_the_labels_file_is_read_only_when_the_labels_differ() -> None:
    reads, _ = inbox_requests(REPO)
    commit = ("gh", *path_commits_args(REPO, CONST_ROADMAP_LABELS_PATH))
    commits = [r for r in reads if r.argv == commit]
    assert [r.condition for r in commits] == [MESSAGES.roadmap.plan_conditions["labels_differ"]]


def test_the_stalled_plan_reads_the_clone_and_the_selection_and_writes_nothing() -> None:
    """`--kind stalled` reads the clone and the stage and implement selection (#10771)."""
    reads, writes = inbox_requests(REPO, stalled=True)
    clone = [r.argv[3:] for r in reads if r.argv[:3] == ("git", "-C", "<model-clone>")]

    assert writes == ()
    assert [argv for argv in clone if argv[0] in ("fetch", "ls-remote")] == [
        ("fetch", "--prune", "origin")
    ]
    assert any(argv[0] == "for-each-ref" for argv in clone)
    assert ("ls-tree", "-r", "--name-only", "-z", "origin/main") in clone
    assert any(argv[:1] == ("archive",) for argv in clone)
    assert any(r.argv[:1] == ("openspec",) for r in reads)


def test_a_run_reads_three_listings_a_file_and_a_commit_that_differing_labels_make() -> None:
    """The page `docs/roadmap/inbox.md` states these reads: three listings that repeat for each
    page, one read of the labels file, one commit read that only differing labels make, one read
    of the change folders of the default branch, and one check-run read for each open draft of a
    job."""
    reads, _ = inbox_requests(REPO)
    page = MESSAGES.roadmap.plan_repeat_page
    differ = MESSAGES.roadmap.plan_conditions["labels_differ"]

    assert [(r.repeat, r.condition) for r in reads] == [
        (page, ""),
        (page, ""),
        (page, ""),
        ("", ""),
        ("", ""),
        ("", differ),
        (MESSAGES.roadmap.plan_repeat_draft, MESSAGES.roadmap.plan_conditions["job_drafts"]),
    ]


def test_the_dry_run_lists_reads_for_each_service_repo_and_no_write(
    cli: Callable[..., Any],
    config: Callable[..., Any],
    roadmap_store_repos: list[str],
) -> None:
    config(service={"repos": ["example/app", "example/roadmap"]})

    result = cli("roadmap", "inbox", "--dry-run")

    assert result.exit_code == 0, result.output
    assert roadmap_store_repos == []
    for repo in ("example/app", "example/roadmap"):
        assert f"{API}{listing_path(pulls_endpoint(repo))}" in result.output
    assert "PATCH" not in result.output


def test_check_reads_are_listed_only_for_open_job_drafts() -> None:
    reads, writes = inbox_requests(REPO)
    checks = [request for request in reads if "check-runs" in request.argv[1]]
    assert writes == ()
    assert [request.condition for request in checks] == [
        MESSAGES.roadmap.plan_conditions["job_drafts"]
    ]


# ── The line of a stop sends no read of its own (#3648) ───────────────────────

LABELS = "- name: scope/cli\n  color: DCDCD6\n  description: The CLI\n"
NOW = datetime(2026, 11, 1, 12, 0, tzinfo=UTC)
STOP: dict[ImplementRecordKey, str] = {
    ImplementRecordKey.STOPPED: "group 2",
    ImplementRecordKey.FAILURE: "check_failed",
    ImplementRecordKey.LEFT_ACTION: "wait",
}


def _repository(marks: Mapping[Any, str | None]) -> GitHubFake:
    """A repository whose one open issue holds a Priority and `status/blocked`, and the job
    record `marks`. The repository holds each label that `.github/labels.yml` declares, so the
    inbox has no line of the labels and both runs read the same listings."""
    github = GitHubFake(STORE_REPO, files={CONST_ROADMAP_LABELS_PATH: LABELS})
    github.seed_label("scope/cli", "DCDCD6", "The CLI")
    for spec in WORKFLOW_LABELS:
        github.seed_label(spec.name, spec.color, spec.description)
    github.seed_issue(
        1,
        "work",
        labels=("priority/p2-medium", "status/blocked"),
        body=with_record("", encode_job_record({}, marks)),
    )
    return github


def _inbox(github: GitHubFake, **options: Any) -> Inbox:
    """The inbox of the repository `github` fakes, read as `devops roadmap inbox` reads it, or
    with the `options` of the metrics row."""
    return read_inbox(
        fake_store(github),
        repo=STORE_REPO,
        now=NOW,
        planned_limit=20,
        draft_days=7,
        wait_days=7,
        **options,
    )


def _path(args: list[str]) -> str:
    """The path of one `gh` call: the URL of a listing, or the path that `gh api` reads."""
    if args[0].startswith(f"{API}/"):
        return args[0].removeprefix(f"{API}/")
    return next(arg for arg in args[1:] if "/" in arg and not arg.startswith(("-", "Accept")))


def _blocked(github: GitHubFake) -> InboxLine:
    """The one blocked line of the inbox of the repository `github` fakes."""
    lines = [line for line in _inbox(github).jobs if line.kind is InboxKind.BLOCKED]
    assert len(lines) == 1, lines
    return lines[0]


def test_the_inbox_sends_the_same_requests_for_a_stopped_item_as_for_an_item_with_no_stop() -> None:
    """The line of a stopped item states its class and its action left from the job record that
    the listing read already, so its run sends the same requests as a run whose item holds no
    stop, and no call reads one issue."""
    stopped, running = _repository(STOP), _repository({})

    stopped_line, running_line = _blocked(stopped), _blocked(running)

    assert stopped_line.subject == "work: stopped at group 2, with the class check_failed"
    assert stopped_line.clear == (
        f"Fix the cause, then comment `{CONST_ROADMAP_IMPLEMENT_RETRY_COMMENT}` on #1. "
        "The action left is `wait`."
    )
    assert "check_failed" not in running_line.subject
    assert "`wait`" not in running_line.clear
    assert [_path(args) for args in stopped.calls] == [_path(args) for args in running.calls]
    assert not [path for path in map(_path, stopped.calls) if "/issues/" in path]


# ── The change folders of the default branch (#8471) ─────────────────────────────


def test_the_read_of_the_change_folders_adds_one_request_and_calls_no_model(
    monkeypatch: pytest.MonkeyPatch, model_fake: ModelFake
) -> None:
    """The class `stale_change` reads the entries of `openspec/changes` of the default branch, so
    one run with it sends one request more than a run without it, and it calls no model."""
    github = _repository({})
    _inbox(github)
    with_read = [_path(args) for args in github.calls]

    monkeypatch.setattr(inbox_module, "_stale_change_lines", lambda *args, **kwargs: [])
    _inbox(github)

    without = [_path(args) for args in github.calls[len(with_read) :]]
    assert len(with_read) - len(without) == 1
    assert [path for path in with_read if path not in without] == [
        f"repos/{STORE_REPO}/contents/openspec/changes"
    ]
    assert not [path for path in without if "contents/openspec/changes" in path]
    assert (model_fake.calls, model_fake.factory_calls) == ([], [])


# ── The reads of a count (#11680) ────────────────────────────────────────────


def test_a_count_holds_the_counted_kinds_only_and_sends_no_read_for_another_kind() -> None:
    """The gauge does not count the drafts of the jobs, the pull requests of people and the change
    folders. So the read of the metrics row asks for no check run and no change folder, and it reads
    no commit of a labels file that differs."""
    github = _repository(STOP | {ImplementRecordKey.PR: "2"})
    github.files["openspec/changes"] = [
        {"name": "9-gone", "path": "openspec/changes/9-gone", "type": "dir"}
    ]
    github.seed_pull(2, head_ref="feat/1-work", draft=True, head_sha="a" * 40)
    github.seed_check_run("a" * 40, "Tests", conclusion="failure")
    github.seed_pull(3, head_ref="docs/readme")
    github.files[CONST_ROADMAP_LABELS_PATH] = LABELS.replace("DCDCD6", "FFFFFF")
    every = _inbox(github)
    paths = [_path(args) for args in github.calls]

    counted = _inbox(github, counted_only=True)

    kinds = {line.kind for line in (*every.jobs, *every.people)}
    assert {InboxKind.DRAFT, InboxKind.PERSON, InboxKind.STALE_CHANGE} <= kinds
    left_out = [path for path in paths if path not in map(_path, github.calls[len(paths) :])]
    assert (
        {line.kind for line in (*counted.jobs, *counted.people)},
        sorted(path.split("?")[0].removeprefix(f"repos/{STORE_REPO}/") for path in left_out),
    ) == (
        {InboxKind.BLOCKED, InboxKind.LABELS},
        ["commits", f"commits/{'a' * 40}/check-runs", "contents/openspec/changes"],
    )
