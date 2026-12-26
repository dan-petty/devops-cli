"""Unit tests for GitHub project & release metrics analytics engine and CLI."""

from __future__ import annotations

import datetime
import json
import logging
import subprocess
import time
from collections import Counter
from collections.abc import Callable
from pathlib import Path
from typing import TYPE_CHECKING, Any

import pytest
from fakeredis import FakeServer, FakeValkey

from devops_cli.config.constants import CONST_GITHUB_APP_PRIVATE_KEY_ENV
from devops_cli.config.defaults import DEFAULT_GITHUB_TRAFFIC_CACHE_MINUTES
from devops_cli.exceptions import SharedStateUnavailableError
from devops_cli.exceptions.base import DevOpsCLIError
from devops_cli.exceptions.git import GitHubOperationError, GitHubUnauthenticatedError
from devops_cli.github.item_label_times import (
    ItemLabelTimesRecord,
    KeptItemLabelTimes,
    item_label_times_path,
    keep_item_label_times,
    read_item_label_times,
)
from devops_cli.github.metrics import (
    ItemAgeMetric,
    ItemCountMetric,
    ItemPhaseMetric,
    LabelTaxonomyMetric,
    MilestoneMetric,
    ProjectMetricsReport,
    ReleaseCadenceMetric,
    TrafficPathMetric,
    TrafficReferrerMetric,
    TrafficSummaryMetric,
    WorkflowRunMetric,
    build_milestone_metric,
    calculate_pass_rate,
    classify_workflow_conclusion,
    collect_project_metrics_report,
    count_bullet_commits,
    emit_project_metrics_telemetry,
    extract_commits_and_prs,
    get_ci_workflow_metrics,
    get_git_tag_entries,
    get_item_age_metrics,
    get_item_metrics,
    get_item_releases,
    get_label_taxonomy_metrics,
    get_milestone_metrics,
    get_release_cadence_metrics,
    get_repository_traffic_metrics,
    parse_tag_datetime,
    reset_refused_paths,
    reset_traffic_reads,
    stalled_items,
)
from devops_cli.github.rate_limiter import set_request_gate
from devops_cli.roadmap.stores.github_store import GitHubRoadmapStore
from devops_cli.roadmap.stores.store import (
    Change,
    CloseReason,
    GitHubState,
    ImplementRecordKey,
    ItemField,
    RoadmapStore,
    StageRecordKey,
)
from devops_cli.telemetry.instruments import (
    INSTRUMENTS,
    PROJECT_ITEM_LABELS,
    PROJECT_ITEMS,
    PROJECT_STARS,
    PROJECT_TRAFFIC_CLONES,
    PROJECT_TRAFFIC_CLONES_UNIQUES,
    PROJECT_TRAFFIC_PATHS,
    PROJECT_TRAFFIC_REFERRERS,
    PROJECT_TRAFFIC_VIEWS,
    PROJECT_TRAFFIC_VIEWS_UNIQUES,
    ROADMAP_CLAIM_AGE,
    ROADMAP_ITEM_AGE,
    ROADMAP_OLDEST_ITEM,
)
from tests.support.fakes.clock import ClockFake
from tests.support.fakes.git import GitFake
from tests.support.fakes.github import GitHubApiFake, RunnerSession, github_json
from tests.support.fakes.github_repository import REPOSITORY_ID, GitHubFake
from tests.support.fakes.otlp import FakeCollector
from tests.support.fakes.process import ProcessAnswer, ProcessCall, ProcessFake
from tests.support.fakes.roadmap_store import InMemoryRoadmapStore
from tests.support.roadmap_stage import STAGE_REPO, StageRepo

if TYPE_CHECKING:
    from devops_cli.valkey.cache import ValkeyCacheTier
    from tests.support.cli import CliRunnerFixture

REPO = "example/test-repo"
PLANNED = "2026-11-01"


def _fresh_quota_payload() -> str:
    fresh_quota = {"limit": 5000, "remaining": 5000, "reset": time.time() + 60}
    return json.dumps({"resources": {"core": fresh_quota, "graphql": fresh_quota}})


def _roadmap_store(github: GitHubFake) -> GitHubRoadmapStore:
    """The roadmap store of `github`'s repository, as the Service opens it."""
    return GitHubRoadmapStore(github.repo, runner=github, session=RunnerSession(github))


def _repository_with_items() -> GitHubFake:
    """Five Items: two open bugs with P1-High in no milestone, an open and a closed feature with
    P2-Medium in the planned milestone, and an open Item with P3-Low and no type or milestone.
    It also holds an open bug with no priority label, a Candidate, and a pull request with a
    priority label."""
    github = GitHubFake(REPO, milestones=[{"number": 1, "title": PLANNED, "state": "open"}])
    for number in (1, 2):
        github.seed_issue(number, labels=("type/bug", "priority/p1-high", "status/new"))
    feature = ("type/feature", "priority/p2-medium")
    github.seed_issue(3, labels=(*feature, "status/in-progress"), milestone=PLANNED)
    github.seed_issue(4, state="closed", labels=feature, milestone=PLANNED)
    github.seed_issue(5, labels=("priority/p3-low",))
    github.seed_issue(6, labels=("type/bug",))
    github.seed_issue(7, labels=("type/bug", "priority/p1-high"), pull_request=True)
    return github


def test_parse_tag_datetime_valid_and_invalid() -> None:
    """Verify ISO string parsing and fallback behavior."""
    iso_date = "2026-09-28T12:00:00+00:00"
    parsed_utc = parse_tag_datetime(iso_date)
    fallback = parse_tag_datetime("not-a-date")

    assert (
        parsed_utc.year,
        parsed_utc.month,
        parsed_utc.day,
    ) == (
        2026,
        9,
        28,
    )
    assert isinstance(fallback, datetime.datetime)


def test_get_git_tag_entries_returns_chronological_tags(
    process_fake: ProcessFake, tmp_path: Path
) -> None:
    """Verify git tag discovery, as a local read in the root, and chronological sorting."""
    raw_output = "v0.2.21|2026-09-20T10:00:00Z\nv0.2.20|2026-09-19T10:00:00Z\n"
    process_fake.answer(["git", "tag"], ProcessAnswer(stdout=raw_output))

    entries = get_git_tag_entries(tmp_path)

    call = process_fake.calls[0]
    assert ([tag for tag, _ in entries], call.argv[:3], call.cwd, call.local_read) == (
        ["v0.2.20", "v0.2.21"],
        ("git", "tag", "-l"),
        tmp_path,
        True,
    )


def test_get_git_tag_entries_without_git_logs_the_missing_program(
    process_fake: ProcessFake, tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    """A missing `git` gives no tags, and the warning names the program (#1538)."""
    process_fake.answer(
        "git", ProcessAnswer(returncode=127, stderr="Executable 'git' not found in PATH")
    )

    with caplog.at_level(logging.WARNING, logger="devops_cli.github.metrics"):
        entries = get_git_tag_entries(tmp_path)

    assert (entries, "Executable 'git' not found" in caplog.text) == ([], True)


@pytest.mark.live("git")
def test_get_git_tag_entries_of_a_missing_folder_logs_the_folder_and_not_the_program(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    """A missing folder gives no tags, and the warning names the folder (#11129)."""
    folder = tmp_path / "gone"

    with caplog.at_level(logging.WARNING, logger="devops_cli.github.metrics"):
        entries = get_git_tag_entries(folder)

    assert (entries, str(folder) in caplog.text, "Executable" in caplog.text) == ([], True, False)


def test_count_bullet_commits() -> None:
    """Verify extraction of bulleted commits embedded in squash merge commit bodies."""
    body = (
        "Squash merge PR #920\n\n"
        "* feat(gh): add analytics engine (#921)\n"
        "* fix(ci): resolve quality gate timeout\n"
        "* docs: update changelog\n"
        "* a\n"
    )
    count = count_bullet_commits(body)
    assert count == 3


def test_extract_commits_and_prs(process_fake: ProcessFake, tmp_path: Path) -> None:
    """Verify calculation of commit counts and unique PR numbers between tags, from local reads
    of git in the root."""
    process_fake.answer(["git", "rev-list"], ProcessAnswer(stdout="1\n"))
    body = "* feat(core): item 1 (#101)\n* fix(core): item 2 (#102)\n* fix(core): item 3 (#101)\n"
    process_fake.answer(["git", "log"], ProcessAnswer(stdout=body))

    commits, prs = extract_commits_and_prs(tmp_path, "v0.2.20", "v0.2.21")

    assert (
        (commits, prs),
        [call.argv[:2] for call in process_fake.calls],
        {(call.cwd, call.local_read) for call in process_fake.calls},
    ) == ((3, 2), [("git", "rev-list"), ("git", "log")], {(tmp_path, True)})


def test_extract_commits_and_prs_without_git(process_fake: ProcessFake, tmp_path: Path) -> None:
    """A missing `git` counts one commit and no pull request, as a failed read did (#1538)."""
    process_fake.answer(
        "git", ProcessAnswer(returncode=127, stderr="Executable 'git' not found in PATH")
    )

    assert extract_commits_and_prs(tmp_path, "v0.2.20", "v0.2.21") == (1, 0)


def test_get_release_cadence_metrics(process_fake: ProcessFake, tmp_path: Path) -> None:
    """Verify release cadence interval calculation and reverse-chronological ordering."""
    tag_output = (
        "v0.2.20|2026-09-10T00:00:00+00:00\n"
        "v0.2.21|2026-09-12T12:00:00+00:00\n"
        "v0.2.22|2026-09-15T00:00:00+00:00\n"
    )
    process_fake.answer(["git", "tag"], ProcessAnswer(stdout=tag_output))
    process_fake.answer(["git", "rev-list"], ProcessAnswer(stdout="10\n"))
    body = "* item 1 (#1)\n* item 2 (#2)\n* item 3 (#3)\n* item 4 (#4)\n* item 5 (#5)\n"
    process_fake.answer(["git", "log"], ProcessAnswer(stdout=body))

    metrics = get_release_cadence_metrics(tmp_path, limit=2)
    assert len(metrics) == 2
    assert (
        metrics[0].tag,
        metrics[0].days_since_prev,
        metrics[1].tag,
        metrics[1].days_since_prev,
    ) == (
        "v0.2.22",
        2.5,
        "v0.2.21",
        2.5,
    )
    assert (metrics[0].commit_count, metrics[0].pr_count) == (10, 5)


def test_calculate_pass_rate_and_conclusion() -> None:
    """Verify pass rate percentage calculation and conclusion classification."""
    rate_100 = calculate_pass_rate(10, 0)
    rate_50 = calculate_pass_rate(5, 5)
    rate_zero = calculate_pass_rate(0, 0)

    c_success = classify_workflow_conclusion("success")
    c_failure = classify_workflow_conclusion("failure")
    c_timed_out = classify_workflow_conclusion("timed_out")
    c_other = classify_workflow_conclusion("cancelled")

    assert (rate_100, rate_50, rate_zero) == (100.0, 50.0, 100.0)
    assert (c_success, c_failure, c_timed_out, c_other) == (
        (1, 0, 0),
        (0, 1, 0),
        (0, 1, 0),
        (0, 0, 1),
    )


def test_get_ci_workflow_metrics(github_api: GitHubApiFake) -> None:
    """Verify CI workflow aggregation and pass rate calculation through the session (#3941)."""
    fake_runs = {
        "workflow_runs": [
            {"name": "CI Quality Gate", "conclusion": "success"},
            {"name": "CI Quality Gate", "conclusion": "failure"},
            {"name": "Deploy", "conclusion": "success"},
        ]
    }
    github_api.route(
        "GET",
        "/repos/example/repo/actions/runs?per_page=10",
        github_json(fake_runs),
    )

    results = get_ci_workflow_metrics("example/repo", limit=10)
    assert len(results) == 2
    ci_metric = next(r for r in results if r.workflow == "CI Quality Gate")
    deploy_metric = next(r for r in results if r.workflow == "Deploy")

    assert (ci_metric.total_runs, ci_metric.passed, ci_metric.failed, ci_metric.pass_rate) == (
        2,
        1,
        1,
        50.0,
    )
    assert (
        deploy_metric.total_runs,
        deploy_metric.passed,
        deploy_metric.failed,
        deploy_metric.pass_rate,
    ) == (
        1,
        1,
        0,
        100.0,
    )


def test_get_ci_workflow_metrics_error(github_api: GitHubApiFake) -> None:
    """Verify get_ci_workflow_metrics returns empty list on API error (#3941)."""
    results = get_ci_workflow_metrics("example/unrouted-repo")
    assert results == []


def test_build_milestone_metric_and_filter(github_api: GitHubApiFake) -> None:
    """Verify milestone metric extraction, completion percentage, and filtering (#3941)."""
    raw_open = {"title": "2026-10-01", "state": "open", "open_issues": 3, "closed_issues": 7}
    raw_closed = {"title": "2026-09-24", "state": "closed", "open_issues": 0, "closed_issues": 10}
    raw_empty = {"title": "2026-10-08", "state": "open", "open_issues": 0, "closed_issues": 0}

    m_open = build_milestone_metric(raw_open)
    m_closed = build_milestone_metric(raw_closed)
    m_empty = build_milestone_metric(raw_empty)

    assert (m_open.completion_rate, m_closed.completion_rate, m_empty.completion_rate) == (
        70.0,
        100.0,
        0.0,
    )

    github_api.route(
        "GET",
        "/repos/example/repo/milestones?state=all&per_page=100",
        github_json([raw_open, raw_closed]),
    )

    filtered = get_milestone_metrics("example/repo", milestone_filter="2026-10-01")
    assert len(filtered) == 1
    assert (filtered[0].milestone, filtered[0].open_items, filtered[0].closed_items) == (
        "2026-10-01",
        3,
        7,
    )


def test_get_label_taxonomy_metrics() -> None:
    """Verify label taxonomy extraction and aggregation from open items in store (#3941)."""
    store = InMemoryRoadmapStore(repo="example/repo")
    store.seed_issue(
        "Issue 1",
        labels=["team/core", "scope/cli"],
        fields={ItemField.PRIORITY: "P2-Medium"},
    )
    store.seed_issue(
        "Issue 2",
        labels=["team/core", "team/infra"],
        fields={ItemField.PRIORITY: "P2-Medium"},
    )
    store.seed_issue(
        "Issue 3",
        labels=["scope/cli", "unscoped-label"],
        fields={ItemField.PRIORITY: "P2-Medium"},
    )
    store.seed_issue(
        "Issue 4",
        state=GitHubState.CLOSED,
        labels=["team/core"],
        fields={ItemField.PRIORITY: "P2-Medium"},
    )

    metrics = get_label_taxonomy_metrics(store)
    team_core = next((m for m in metrics if m.label == "team/core"), None)
    cli_scope = next((m for m in metrics if m.label == "scope/cli"), None)

    assert (team_core is not None, cli_scope is not None) == (True, True)
    assert (team_core.count, cli_scope.count) == (2, 2)


def test_label_taxonomy_metrics_counts_all_pages_and_skips_pull_requests() -> None:
    """The taxonomy metrics count every open item and no pull requests or closed issues (#1541, #3941)."""
    store = InMemoryRoadmapStore(repo="example/test-repo")
    for i in range(1, 251):
        store.seed_issue(
            f"Issue {i}",
            labels=["type/bug"],
            fields={ItemField.PRIORITY: "P2-Medium"},
        )
    store.seed_issue(
        "PR 251",
        labels=["type/bug"],
        fields={ItemField.PRIORITY: "P2-Medium"},
        pull_request=True,
    )
    store.seed_issue(
        "Closed 252",
        labels=["scope/cli"],
        state=GitHubState.CLOSED,
        fields={ItemField.PRIORITY: "P2-Medium"},
    )

    metrics = get_label_taxonomy_metrics(store)
    assert [(m.label, m.count) for m in metrics] == [
        ("priority/p2-medium", 250),
        ("type/bug", 250),
    ]


def test_metrics_round_sends_no_second_open_issues_listing_and_uses_session(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    git_fake: GitFake,
) -> None:
    """The metrics collection reads workflow runs and milestones through the session,
    and sends no request to repos/<repo>/issues?state=open (#3941)."""
    root = tmp_path / "repo"
    root.mkdir(parents=True, exist_ok=True)
    git_fake.answer(["git", "tag"], ProcessAnswer(stdout="v0.1.0|2026-10-01T00:00:00+00:00\n"))
    git_fake.answer(["git", "log"], ProcessAnswer(stdout="v0.1.0\n\nCloses #1\n"))
    git_fake.answer(["git", "rev-list"], ProcessAnswer(stdout="1\n"))

    milestone = {"title": "2026-10-01", "state": "open", "open_issues": 1, "closed_issues": 0}
    github = GitHubFake(REPO, milestones=[milestone])
    github.seed_issue(1, "fix: one", labels=("type/bug", "priority/p1-high"))
    github.answer_children(monkeypatch)

    report = collect_project_metrics_report(root=root, repo=REPO, store=_roadmap_store(github))

    called_paths = [str(c[0]) for c in github.calls]
    assert any("actions/runs" in path for path in called_paths)
    assert any("milestones" in path for path in called_paths)
    assert not any("issues?state=open" in path for path in called_paths)
    assert any(m.label == "type/bug" for m in report.taxonomy_labels)


def test_collect_project_metrics_report(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, git_fake: GitFake
) -> None:
    """The report takes its releases from the repository's tags and its milestones and open
    issues' labels from GitHub, each read at its process edge. An Item counts under the release
    whose commits close it (#2702)."""
    root = tmp_path / "repo"
    root.mkdir(parents=True, exist_ok=True)
    tag_output = (
        "v0.2.23|2026-09-26T12:00:00+00:00\n"
        "v0.2.24|2026-09-28T12:00:00+00:00\n"
        "v0.2.25|2026-10-01T12:00:00+00:00\n"
    )
    git_fake.answer(["git", "tag"], ProcessAnswer(stdout=tag_output))

    history = _history(
        ("tag: v0.2.23", "release v0.2.23\n"),
        ("tag: v0.2.24", "release v0.2.24\n\nCloses #2\n"),
        ("HEAD -> main, tag: v0.2.25", "release\n\nNo issue\n"),
    )

    def _handle_log(call: ProcessCall) -> ProcessAnswer:
        if any(word.startswith("--decorate-refs") for word in call.argv):
            return ProcessAnswer(stdout=history)
        return ProcessAnswer(stdout="release\n\nNo issue\n")

    git_fake.answer(["git", "log"], _handle_log)
    git_fake.answer(["git", "rev-list"], ProcessAnswer(stdout="1\n"))
    milestone = {"title": "2026-10-01", "state": "closed", "open_issues": 1, "closed_issues": 3}
    github = GitHubFake("example/test-repo", milestones=[milestone])
    github.seed_issue(1, "feat: export", labels=("type/feature", "priority/p2-medium"))
    github.seed_issue(2, "fix: import", state="closed", labels=("type/bug", "priority/p1-high"))
    github.answer_children(monkeypatch)

    report = collect_project_metrics_report(
        root=root, repo="example/test-repo", store=_roadmap_store(github)
    )
    assert (
        report.repo,
        [release.tag for release in report.releases],
        report.average_cadence_days,
        [(found.milestone, found.completion_rate) for found in report.milestones],
        [(found.label, found.count) for found in report.taxonomy_labels],
        report.items,
    ) == (
        "example/test-repo",
        ["v0.2.25", "v0.2.24", "v0.2.23"],
        2.5,
        [("2026-10-01", 75.0)],
        [("priority/p2-medium", 1), ("type/feature", 1)],
        [
            ItemCountMetric(state="open", type="feature", priority="P2-Medium", count=1),
            ItemCountMetric(
                release="v0.2.24", state="closed", type="bug", priority="P1-High", count=1
            ),
        ],
    )


def test_the_items_are_counted_by_release_state_type_and_priority() -> None:
    """The Items are counted by release, state, type and priority (#2263, #2702); a release and
    a type are empty when the Item has none. An open Item has no release, and a closed Item has
    the release that closed it. An issue with no priority label and a pull request are no Items
    (#2399)."""
    releases = {4: "v0.2.25", 6: "v0.2.25", 7: "v0.2.25"}
    assert get_item_metrics(_roadmap_store(_repository_with_items()), releases) == [
        ItemCountMetric(state="open", priority="P3-Low", count=1),
        ItemCountMetric(state="open", type="bug", priority="P1-High", count=2),
        ItemCountMetric(state="open", type="feature", priority="P2-Medium", count=1),
        ItemCountMetric(
            release="v0.2.25", state="closed", type="feature", priority="P2-Medium", count=1
        ),
    ]


def test_the_items_of_one_milestone_are_counted() -> None:
    """`--milestone` limits the item counts to the milestone, as it limits the milestones."""
    store = _roadmap_store(_repository_with_items())
    assert get_item_metrics(store, {4: "v0.2.25"}, milestone_filter=PLANNED) == [
        ItemCountMetric(state="open", type="feature", priority="P2-Medium", count=1),
        ItemCountMetric(
            release="v0.2.25", state="closed", type="feature", priority="P2-Medium", count=1
        ),
    ]


def _graph(*nodes: tuple[str, str, str, str]) -> str:
    """The answer of `git log` in the format of `get_item_releases`: for each commit its hash, its
    parents, its decorations and its message, in the order that git writes them (#9195)."""
    return "".join(
        f"{name}\x00{parents}\x00{refs}\x00{body}\x1e\n" for name, parents, refs, body in nodes
    )


def _history(*commits: tuple[str, str]) -> str:
    """A straight history, the newest commit first as `git log` writes it: each commit has the one
    before it in the list as its parent."""
    nodes = [
        (f"c{index}", f"c{index - 1}" if index else "", refs, body)
        for index, (refs, body) in enumerate(commits)
    ]
    return _graph(*reversed(nodes))


def _history_answer(*commits: tuple[str, str]) -> Any:
    """A `git log` answer that gives `commits` for the one pass over the history and nothing for
    another range."""

    def _handle(call: ProcessCall) -> ProcessAnswer:
        if any(word.startswith("--decorate-refs") for word in call.argv):
            return ProcessAnswer(stdout=_history(*commits))
        return ProcessAnswer(stdout="")

    return _handle


def _history_answer_text(text: str) -> Any:
    """A `git log` answer that gives `text` for the one pass over the history."""

    def _handle(call: ProcessCall) -> ProcessAnswer:
        if any(word.startswith("--decorate-refs") for word in call.argv):
            return ProcessAnswer(stdout=text)
        return ProcessAnswer(stdout="")

    return _handle


def test_each_issue_is_released_by_the_first_tag_whose_commits_close_it(
    tmp_path: Path, git_fake: GitFake
) -> None:
    """An issue that a commit closes with a closing keyword belongs to the first `v*` tag that
    holds the commit (#2702). A later commit that closes it again does not move it. A pull
    request reference and a commit after the last tag release no issue. One `git log` reads the
    history (#9195)."""
    root = tmp_path / "repo"
    root.mkdir(parents=True, exist_ok=True)
    tag_output = "v0.1.0|2026-10-01T00:00:00+00:00\nv0.2.0|2026-10-02T00:00:00+00:00\n"
    git_fake.answer(["git", "tag"], ProcessAnswer(stdout=tag_output))
    git_fake.answer(
        ["git", "log"],
        _history_answer(
            ("", "feat: export (#12)\n\nCloses #4\n"),
            ("tag: v0.1.0", "chore: release 0.1.0\n"),
            ("", "fix: export again\n\nfixes #4\nResolves: #9\n"),
            ("HEAD -> main, tag: v0.2.0", "chore: release 0.2.0\n"),
            ("", "feat: after the last tag\n\nCloses #77\n"),
        ),
    )

    releases = get_item_releases(root)

    logs = [call for call in git_fake.calls if call.argv[:2] == ("git", "log")]
    assert (releases, len(logs)) == ({4: "v0.1.0", 9: "v0.2.0"}, 1)


def test_a_tag_outside_the_history_releases_no_issue(tmp_path: Path, git_fake: GitFake) -> None:
    """A `v*` tag that no commit of the history carries releases no issue, and raises no error
    (#9195)."""
    git_fake.answer(
        ["git", "tag"],
        ProcessAnswer(
            stdout="v0.1.8|2026-09-01T00:00:00+00:00\nv0.2.0|2026-10-02T00:00:00+00:00\n"
        ),
    )
    git_fake.answer(
        ["git", "log"],
        _history_answer(
            ("", "feat: export\n\nCloses #4\n"),
            ("tag: v0.2.0", "chore: release 0.2.0\n"),
        ),
    )

    assert get_item_releases(tmp_path) == {4: "v0.2.0"}


def test_two_tags_on_one_commit_give_the_issues_to_the_older_tag(
    tmp_path: Path, git_fake: GitFake
) -> None:
    """When one commit carries two tags, the tag made first gets the issues, as the walk over the
    ranges between tags gave them (#9195)."""
    git_fake.answer(
        ["git", "tag"],
        ProcessAnswer(
            stdout="v0.3.1|2026-10-03T00:00:00+00:00\nv0.3.0|2026-10-02T00:00:00+00:00\n"
        ),
    )
    git_fake.answer(
        ["git", "log"],
        _history_answer(("", "feat: x\n\nCloses #5\n"), ("tag: v0.3.1, tag: v0.3.0", "release")),
    )

    assert get_item_releases(tmp_path) == {5: "v0.3.0"}


def test_a_commit_that_a_tag_does_not_reach_is_not_in_its_release(
    tmp_path: Path, git_fake: GitFake
) -> None:
    """A side branch that a merge brings in after a tag belongs to the next tag, as the range
    between the two tags gave it, even when its commit is older than the first tagged commit
    (#9195)."""
    git_fake.answer(
        ["git", "tag"],
        ProcessAnswer(stdout="v1|2026-10-03T00:00:00+00:00\nv2|2026-10-05T00:00:00+00:00\n"),
    )
    git_fake.answer(
        ["git", "log"],
        _history_answer_text(
            _graph(
                ("merge", "main2 side", "tag: v2", "Merge side"),
                ("main2", "main", "", "main2\n\nCloses #3\n"),
                ("main", "base", "tag: v1", "main\n\nCloses #2\n"),
                ("side", "base", "", "side\n\nCloses #1\n"),
                ("base", "", "", "base"),
            )
        ),
    )

    assert get_item_releases(tmp_path) == {2: "v1", 1: "v2", 3: "v2"}


def test_a_tag_that_head_does_not_reach_still_releases_its_issues(
    tmp_path: Path, git_fake: GitFake
) -> None:
    """A tag on a hotfix branch that no merge brought back gets the issues of its commits, as the
    walk over the tags gave them (#9195)."""
    git_fake.answer(
        ["git", "tag"],
        ProcessAnswer(
            stdout="v1.0.0|2026-10-01T00:00:00+00:00\n"
            "v1.0.1|2026-10-02T00:00:00+00:00\n"
            "v1.1.0|2026-10-03T00:00:00+00:00\n"
        ),
    )
    git_fake.answer(
        ["git", "log"],
        _history_answer_text(
            _graph(
                ("feature", "first", "tag: v1.1.0", "feat\n\nCloses #5\n"),
                ("hotfix", "first", "tag: v1.0.1", "fix\n\nCloses #7\n"),
                ("first", "", "tag: v1.0.0", "first"),
            )
        ),
    )

    assert get_item_releases(tmp_path) == {7: "v1.0.1", 5: "v1.1.0"}


def test_a_tag_name_with_a_comma_keeps_its_commit(tmp_path: Path, git_fake: GitFake) -> None:
    """The decorations of a commit split on a comma and a space, as a name of a tag holds no
    space, so a tag with a comma in its name does not take the commit of another tag (#9290)."""
    tag_output = (
        "v1|2026-10-01T00:00:00+00:00\nv2|2026-10-02T00:00:00+00:00\n"
        "v3,x|2026-10-03T00:00:00+00:00\nv3|2026-10-04T00:00:00+00:00\n"
    )
    git_fake.answer(["git", "tag"], ProcessAnswer(stdout=tag_output))
    git_fake.answer(
        ["git", "log"],
        _history_answer_text(
            _graph(
                ("c", "b", "tag: v3", "c\n\nCloses #3\n"),
                ("b", "a", "tag: v3,x, tag: v2", "b\n\nCloses #2\n"),
                ("a", "", "tag: v1", "a\n\nCloses #1\n"),
            )
        ),
    )

    assert get_item_releases(tmp_path) == {1: "v1", 2: "v2", 3: "v3"}


def test_the_tag_listing_gives_the_name_of_a_tag_that_a_branch_shares(
    process_fake: ProcessFake, tmp_path: Path
) -> None:
    """`%(refname:short)` writes `tags/v1` for a tag whose name a branch has too, and the
    decorations of the history write `v1`. The listing asks for the name with no prefix (#9290)."""
    process_fake.answer(["git", "tag"], ProcessAnswer(stdout="v1|2026-10-01T00:00:00Z\n"))

    get_git_tag_entries(tmp_path)

    assert "--format=%(refname:lstrip=2)|%(creatordate:iso8601)" in process_fake.calls[0].argv


def test_a_failed_history_read_releases_no_issue(tmp_path: Path, git_fake: GitFake) -> None:
    """A `git log` that fails gives no release, as a failed range read did (#9195)."""
    git_fake.answer(["git", "tag"], ProcessAnswer(stdout="v0.1.0|2026-10-01T00:00:00+00:00\n"))
    git_fake.answer(["git", "log"], ProcessAnswer(returncode=128, stderr="fatal: bad object"))

    assert get_item_releases(tmp_path) == {}


def test_the_release_cadence_reads_only_the_kept_tags(tmp_path: Path, git_fake: GitFake) -> None:
    """With 30 tags and a limit of 10, the walk makes at most 21 git calls and gives the 10
    newest releases with the dates, intervals and counts of a walk over every tag (#9195)."""
    day = datetime.datetime(2026, 10, 1, tzinfo=datetime.UTC)
    lines = [
        f"v1.{n}.0|{(day + datetime.timedelta(days=3 * n + n % 3)).isoformat()}\n"
        for n in range(30)
    ]
    git_fake.answer(["git", "tag"], ProcessAnswer(stdout="".join(lines)))

    def _count(call: ProcessCall) -> ProcessAnswer:
        end = call.argv[-1].rpartition("..")[2]
        return ProcessAnswer(stdout=f"{end.split('.')[1]}\n")

    git_fake.answer(["git", "rev-list"], _count)
    git_fake.answer(["git", "log"], ProcessAnswer(stdout="fix: a (#1)\nfix: b (#2)\n"))

    metrics = get_release_cadence_metrics(tmp_path, limit=10)

    expected_days = [
        float((3 * n + n % 3) - (3 * (n - 1) + (n - 1) % 3)) for n in range(29, 19, -1)
    ]
    assert (
        len(git_fake.calls) <= 21,
        [m.tag for m in metrics],
        [m.days_since_prev for m in metrics],
        [m.commit_count for m in metrics],
        {m.pr_count for m in metrics},
    ) == (
        True,
        [f"v1.{n}.0" for n in range(29, 19, -1)],
        expected_days,
        [n for n in range(29, 19, -1)],
        {2},
    )


def test_a_report_lists_the_tags_once(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, git_fake: GitFake
) -> None:
    """One metrics report gives one tag list to the releases and to the item releases (#9195)."""
    git_fake.answer(["git", "tag"], ProcessAnswer(stdout="v0.1.0|2026-10-01T00:00:00+00:00\n"))
    git_fake.answer(["git", "log"], ProcessAnswer(stdout=""))
    git_fake.answer(["git", "rev-list"], ProcessAnswer(stdout="1\n"))
    github = GitHubFake(REPO, milestones=[])
    github.answer_children(monkeypatch)

    collect_project_metrics_report(root=tmp_path, repo=REPO, store=_roadmap_store(github))

    assert [call.argv[:2] for call in git_fake.calls].count(("git", "tag")) == 1


def test_issues_that_cannot_be_read_stop_the_collection(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, git_fake: GitFake
) -> None:
    """A failed read of the issues raises. It is no empty roadmap: the 0 for each label set that
    left the last snapshot would otherwise erase every count."""
    root = tmp_path / "repo"
    root.mkdir(parents=True, exist_ok=True)
    git_fake.answer(["git", "tag"], ProcessAnswer(stdout="v0.2.25|2026-10-01T00:00:00+00:00\n"))
    git_fake.answer(["git", "log"], ProcessAnswer(stdout=""))
    git_fake.answer(["git", "rev-list"], ProcessAnswer(stdout="1\n"))
    github = GitHubFake(REPO)
    github.answer_children(monkeypatch)

    def unavailable(args: list[str], **_: Any) -> subprocess.CompletedProcess[str]:
        return subprocess.CompletedProcess(args, 1, "", "HTTP 503: Service Unavailable")

    store = GitHubRoadmapStore(REPO, runner=unavailable, session=RunnerSession(unavailable))
    with pytest.raises(DevOpsCLIError) as raised:
        collect_project_metrics_report(root=root, repo=REPO, store=store)
    assert raised.value.error_code == "GITHUB_UNREAD"


def test_a_given_root_is_walked_as_it_is_even_inside_another_checkout(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
    git_fake: GitFake,
) -> None:
    """A local `devops roadmap run` keeps each repository's clone under `.data/`, inside the
    workspace checkout (#1358). The report walks the tags of the clone it is given, not those of
    the checkout around it, and every read it makes succeeds."""
    workspace = tmp_path / "workspace"
    clone = workspace / ".data" / "roadmap" / "example" / "roadmap" / "clone"
    clone.mkdir(parents=True)

    def _handle_tag(call: ProcessCall) -> ProcessAnswer:
        if call.cwd == clone:
            return ProcessAnswer(
                stdout="v0.1.0|2026-10-01T00:00:00+00:00\nv0.2.0|2026-10-02T00:00:00+00:00\n"
            )
        return ProcessAnswer(
            stdout="v9.0.0|2026-10-01T00:00:00+00:00\nv9.1.0|2026-10-02T00:00:00+00:00\n"
        )

    git_fake.answer(["git", "tag"], _handle_tag)
    git_fake.answer(["git", "log"], ProcessAnswer(stdout=""))
    git_fake.answer(["git", "rev-list"], ProcessAnswer(stdout="1\n"))
    github = GitHubFake("example/roadmap")
    github.answer_children(monkeypatch)
    with caplog.at_level(logging.WARNING):
        report = collect_project_metrics_report(
            root=clone, repo="example/roadmap", store=_roadmap_store(github)
        )
    assert (
        [release.tag for release in report.releases],
        [record.getMessage() for record in caplog.records if record.levelno >= logging.WARNING],
    ) == (["v0.2.0", "v0.1.0"], [])


def test_emit_project_metrics_telemetry(otlp: FakeCollector) -> None:
    """Verify OpenTelemetry emission for all project metric series."""
    report = ProjectMetricsReport(
        repo="example/repo",
        generated_at="2026-10-02 00:00:00 UTC",
        total_releases=1,
        average_cadence_days=2.0,
        releases=[
            ReleaseCadenceMetric(
                tag="v0.2.25",
                published_at="2026-10-01",
                days_since_prev=2.0,
                commit_count=5,
                pr_count=4,
            )
        ],
        workflow_runs=[
            WorkflowRunMetric(
                workflow="CI", total_runs=2, passed=2, failed=0, other=0, pass_rate=100.0
            )
        ],
        milestones=[
            MilestoneMetric(
                milestone="2026-10-01",
                state="open",
                open_items=3,
                closed_items=7,
                total_items=10,
                completion_rate=70.0,
            )
        ],
        items=[ItemCountMetric(release="v0.2.25", state="closed", type="bug", count=3)],
        taxonomy_labels=[LabelTaxonomyMetric(category="type", label="type/bug", count=2)],
        traffic=TrafficSummaryMetric(
            views_count=100,
            views_uniques=40,
            clones_count=50,
            clones_uniques=20,
            stars=15,
            forks=4,
            referrers=[TrafficReferrerMetric(referrer="github.com", count=30, uniques=15)],
            paths=[TrafficPathMetric(path="/docs", title="Docs", count=45, uniques=20)],
        ),
    )

    emit_project_metrics_telemetry(report)
    instrument_names = {m["name"] for m in otlp.metrics}

    expected_instruments = {
        "devops_cli_project_commits",
        "devops_cli_project_prs",
        "devops_cli_project_items",
        "devops_cli_project_traffic_views",
        "devops_cli_project_traffic_views_uniques",
        "devops_cli_project_traffic_clones",
        "devops_cli_project_traffic_clones_uniques",
        "devops_cli_project_stars",
        "devops_cli_project_traffic_referrers",
        "devops_cli_project_traffic_paths",
    }
    assert expected_instruments.issubset(instrument_names)


def _snapshot(*items: ItemCountMetric, repo: str = REPO) -> ProjectMetricsReport:
    """A report of `repo` that holds only `items`."""
    return ProjectMetricsReport(
        repo=repo, generated_at="2026-10-26 00:00:00 UTC", items=list(items)
    )


def _sent_items(otlp: FakeCollector, already_read: int = 0) -> dict[tuple[str, ...], float]:
    """The value of each items series that the client sent after the first `already_read`
    points, by its label values in the order of `PROJECT_ITEM_LABELS`."""
    points = otlp.points(PROJECT_ITEMS.name)[already_read:]
    return {tuple(attrs[label] for label in PROJECT_ITEM_LABELS): value for attrs, value in points}


def test_the_items_gauge_is_sent_with_the_labels_of_its_description(otlp: FakeCollector) -> None:
    """The gauge carries the labels that its instrument names, and an item in no release has
    an empty `release`."""
    emit_project_metrics_telemetry(
        _snapshot(
            ItemCountMetric(state="open", type="bug", priority="P1-High", count=2),
            ItemCountMetric(release="v0.2.25", state="closed", type="feature", count=5),
        )
    )

    assert PROJECT_ITEM_LABELS == ("release", "state", "type", "priority")
    assert _sent_items(otlp) == {
        ("", "open", "bug", "P1-High"): 2.0,
        ("v0.2.25", "closed", "feature", ""): 5.0,
    }


def test_a_label_set_with_no_items_is_sent_as_zero_once(otlp: FakeCollector) -> None:
    """A series that is not sent again keeps its last value in `last_over_time`, so an item
    that closes would stay in the open count. The set it left is sent as 0, once."""
    opened = ItemCountMetric(state="open", type="bug", count=1)
    closed = ItemCountMetric(state="closed", type="bug", count=1)

    emit_project_metrics_telemetry(_snapshot(opened))
    first = _sent_items(otlp)
    sent = len(otlp.points(PROJECT_ITEMS.name))
    emit_project_metrics_telemetry(_snapshot(closed))
    second = _sent_items(otlp, sent)
    sent = len(otlp.points(PROJECT_ITEMS.name))
    emit_project_metrics_telemetry(_snapshot(closed))
    third = _sent_items(otlp, sent)

    assert (first, second, third) == (
        {("", "open", "bug", ""): 1.0},
        {("", "open", "bug", ""): 0.0, ("", "closed", "bug", ""): 1.0},
        {("", "closed", "bug", ""): 1.0},
    )


def _repo_items(otlp: FakeCollector, already_read: int = 0) -> dict[tuple[str, ...], float]:
    """The value of each items series that the client sent after the first `already_read`
    points, by its `repo` and then its label values in the order of `PROJECT_ITEM_LABELS`."""
    points = otlp.points(PROJECT_ITEMS.name)[already_read:]
    return {
        (attrs.get("repo", ""), *(attrs[label] for label in PROJECT_ITEM_LABELS)): value
        for attrs, value in points
    }


def _full_report(repo: str, stars: int) -> ProjectMetricsReport:
    """A report of `repo` that fills every project gauge, the traffic gauges included."""
    return ProjectMetricsReport(
        repo=repo,
        generated_at="2026-11-11 00:00:00 UTC",
        total_releases=1,
        releases=[
            ReleaseCadenceMetric(
                tag="v0.2.0",
                published_at="2026-11-01",
                days_since_prev=2.0,
                commit_count=5,
                pr_count=4,
            )
        ],
        workflow_runs=[
            WorkflowRunMetric(
                workflow="CI", total_runs=2, passed=2, failed=0, other=0, pass_rate=100.0
            )
        ],
        items=[ItemCountMetric(state="open", type="bug", count=1)],
        traffic=TrafficSummaryMetric(
            views_count=10,
            views_uniques=4,
            clones_count=5,
            clones_uniques=2,
            stars=stars,
            forks=1,
            referrers=[TrafficReferrerMetric(referrer="example.com", count=3, uniques=1)],
            paths=[TrafficPathMetric(path="/docs", title="Docs", count=4, uniques=2)],
        ),
    )


PROJECT_INSTRUMENT_NAMES = tuple(
    instrument.name
    for instrument in INSTRUMENTS
    if instrument.name.startswith("devops_cli_project_")
    and not instrument.name.startswith("devops_cli_project_review_")
)


def test_each_project_gauge_holds_one_series_for_each_repository(otlp: FakeCollector) -> None:
    """The metrics row sends the project gauges of 7 repositories from one process. With no
    `repo` label they shared one series and overwrote each other, so the stars read 1 where
    GitHub gave 2 (#4690)."""
    emit_project_metrics_telemetry(_full_report("Example/One", stars=2))
    emit_project_metrics_telemetry(_full_report("Example/Two", stars=7))

    repos = {
        name: {attrs.get("repo") for attrs, _ in otlp.points(name)}
        for name in PROJECT_INSTRUMENT_NAMES
    }
    stars = {(attrs.get("repo"), value) for attrs, value in otlp.points(PROJECT_STARS.name)}

    assert (len(repos), repos, stars) == (
        10,
        {name: {"example/one", "example/two"} for name in PROJECT_INSTRUMENT_NAMES},
        {("example/one", 2.0), ("example/two", 7.0)},
    )


def test_a_report_sends_no_zero_for_the_label_sets_of_another_repository(
    otlp: FakeCollector,
) -> None:
    """A report sends 0 only for the label sets that its own repository sent before (#4690)."""
    emit_project_metrics_telemetry(
        _snapshot(ItemCountMetric(state="open", type="bug", count=1), repo="Example/One")
    )
    sent = len(otlp.points(PROJECT_ITEMS.name))
    emit_project_metrics_telemetry(
        _snapshot(ItemCountMetric(state="closed", type="feature", count=3), repo="Example/Two")
    )

    assert _repo_items(otlp, sent) == {("example/two", "", "closed", "feature", ""): 3.0}


def test_a_label_set_that_leaves_a_repository_is_sent_as_zero_for_it_once(
    otlp: FakeCollector,
) -> None:
    """A label set that a report of one repository drops gets one 0 for that repository, and
    the same label set of another repository keeps its value (#4690)."""
    opened = ItemCountMetric(state="open", type="bug", count=1)
    closed = ItemCountMetric(state="closed", type="bug", count=1)

    emit_project_metrics_telemetry(_snapshot(opened, repo="Example/One"))
    emit_project_metrics_telemetry(_snapshot(opened, repo="Example/Two"))
    sent = len(otlp.points(PROJECT_ITEMS.name))
    emit_project_metrics_telemetry(_snapshot(closed, repo="Example/One"))
    second = _repo_items(otlp, sent)
    sent = len(otlp.points(PROJECT_ITEMS.name))
    emit_project_metrics_telemetry(_snapshot(closed, repo="Example/One"))
    third = _repo_items(otlp, sent)

    assert (second, third) == (
        {
            ("example/one", "", "open", "bug", ""): 0.0,
            ("example/one", "", "closed", "bug", ""): 1.0,
        },
        {("example/one", "", "closed", "bug", ""): 1.0},
    )


def _answer_metrics_reads(
    process_fake: ProcessFake, github_api: GitHubApiFake | None = None
) -> None:
    """Answer each read of `devops gh metrics --repo example/repo`."""
    if github_api is not None:
        github_api.route(
            "GET",
            "/repos/example/repo/actions/runs?per_page=50",
            github_json({"workflow_runs": [{"name": "CI Quality Gate", "conclusion": "success"}]}),
        )
        github_api.route(
            "GET",
            "/repos/example/repo/milestones?state=all&per_page=100",
            github_json(
                [{"title": "2026-10-01", "state": "open", "open_issues": 2, "closed_issues": 8}]
            ),
        )
    process_fake.answer(
        ["gh", "api", "rate_limit"],
        ProcessAnswer(stdout=_fresh_quota_payload()),
    )
    tag_output = "v0.2.25|2026-10-01T00:00:00+00:00\n"
    process_fake.answer(["git", "tag"], ProcessAnswer(stdout=tag_output))
    process_fake.answer(["git", "rev-list"], ProcessAnswer(stdout="10\n"))
    process_fake.answer(["git", "log"], ProcessAnswer(stdout="* item (#1)\n"))
    process_fake.answer(
        ["gh", "api", "repos/example/repo/actions/runs"],
        ProcessAnswer(
            stdout=json.dumps(
                {"workflow_runs": [{"name": "CI Quality Gate", "conclusion": "success"}]}
            )
        ),
    )
    process_fake.answer(
        ["gh", "api", "repos/example/repo/milestones"],
        ProcessAnswer(
            stdout=json.dumps(
                [{"title": "2026-10-01", "state": "open", "open_issues": 2, "closed_issues": 8}]
            )
        ),
    )
    process_fake.answer(
        ["gh", "api", "--paginate", "repos/example/repo/issues"],
        ProcessAnswer(stdout=json.dumps([{"labels": [{"name": "type/bug"}]}])),
    )
    process_fake.answer(
        ["gh", "api", "repos/example/repo/traffic/views"],
        ProcessAnswer(stdout=json.dumps({"count": 100, "uniques": 40})),
    )
    process_fake.answer(
        ["gh", "api", "repos/example/repo/traffic/clones"],
        ProcessAnswer(stdout=json.dumps({"count": 50, "uniques": 20})),
    )
    process_fake.answer(
        ["gh", "api", "repos/example/repo/traffic/popular/referrers"],
        ProcessAnswer(stdout=json.dumps([{"referrer": "github.com", "count": 30, "uniques": 15}])),
    )
    process_fake.answer(
        ["gh", "api", "repos/example/repo/traffic/popular/paths"],
        ProcessAnswer(
            stdout=json.dumps([{"path": "/docs", "title": "Docs", "count": 45, "uniques": 20}])
        ),
    )
    process_fake.answer(
        ["gh", "api", "repos/example/repo"],
        ProcessAnswer(
            stdout=json.dumps({"stargazers_count": 15, "forks_count": 4, "open_issues_count": 10})
        ),
    )


@pytest.mark.parametrize(
    ("option", "value"),
    [("--milestone", "2026-11"), ("--limit", "5")],
    ids=["milestone", "limit"],
)
def test_the_command_refuses_a_filtered_snapshot_for_telemetry(
    cli: CliRunnerFixture,
    process_fake: ProcessFake,
    otlp: FakeCollector,
    option: str,
    value: str,
) -> None:
    """A filtered snapshot in the project series reads as the whole project: a snapshot of one
    milestone stays in the dashboard range for 30 days (#4690). The command refuses it before
    any request."""
    result = cli(
        "gh", "metrics", "--repo", "example/repo", "--emit-telemetry", option, value
    )  # fmt: skip

    sent = [name for name in PROJECT_INSTRUMENT_NAMES if otlp.points(name)]
    assert (result.exit_code != 0, option in result.output, process_fake.calls, sent) == (
        True,
        True,
        [],
        [],
    )


@pytest.mark.parametrize("limit", [(), ("--limit", "10")], ids=["no limit", "default limit"])
def test_the_command_sends_the_snapshot_with_the_default_limit(
    cli: CliRunnerFixture,
    github_api_and_gh: tuple[GitHubApiFake, ProcessFake],
    roadmap_store: InMemoryRoadmapStore,
    otlp: FakeCollector,
    limit: tuple[str, ...],
) -> None:
    """A `--limit` equal to its default asks for the same series, so the command sends it,
    with the repository of the report as `repo` (#4690)."""
    github_api, process_fake = github_api_and_gh
    _answer_metrics_reads(process_fake, github_api)

    result = cli("gh", "metrics", "--repo", "example/repo", "--emit-telemetry", *limit)

    stars = {(attrs.get("repo"), value) for attrs, value in otlp.points(PROJECT_STARS.name)}
    assert (result.exit_code, stars) == (0, {("example/repo", 15.0)})


def test_cli_gh_metrics_formats_tables_and_json(
    cli: CliRunnerFixture,
    github_api_and_gh: tuple[GitHubApiFake, ProcessFake],
    roadmap_store: InMemoryRoadmapStore,
) -> None:
    """Verify devops gh metrics execution with interactive and JSON outputs."""
    github_api, process_fake = github_api_and_gh
    _answer_metrics_reads(process_fake, github_api)

    # 1. Plain text / tables
    result_tables = cli("gh", "metrics", "--repo", "example/repo", "--emit-telemetry")
    assert result_tables.exit_code == 0
    assert (
        "Engineering Velocity & Project Metrics" in result_tables.output,
        "v0.2.25" in result_tables.output,
        "Top Referral Sources" in result_tables.output,
        "Popular Content Paths" in result_tables.output,
        "GitHub Stars:" in result_tables.output,
        "14-Day Traffic:" in result_tables.output,
    ) == (
        True,
        True,
        True,
        True,
        True,
        True,
    )

    # 2. JSON output
    result_json = cli("gh", "metrics", "--repo", "example/repo", "--json")
    assert result_json.exit_code == 0
    parsed = json.loads(result_json.output)
    assert (parsed["repo"], parsed["total_releases"], parsed["average_cadence_days"]) == (
        "example/repo",
        1,
        0.0,
    )


def test_get_repository_traffic_metrics_falls_back_when_not_permitted(
    process_fake: ProcessFake,
) -> None:
    """Verify repository traffic queries and resilient fallback on API error."""
    process_fake.answer(
        ["gh", "api", "rate_limit"],
        ProcessAnswer(stdout=_fresh_quota_payload()),
    )
    process_fake.answer(
        ["gh", "api", "repos/example/repo/traffic/views"],
        ProcessAnswer(stdout=json.dumps({"count": 150, "uniques": 45, "views": []})),
    )
    process_fake.answer(
        ["gh", "api", "repos/example/repo/traffic/clones"],
        ProcessAnswer(stdout=json.dumps({"count": 80, "uniques": 20, "clones": []})),
    )
    process_fake.answer(
        ["gh", "api", "repos/example/repo/traffic/popular/referrers"],
        ProcessAnswer(stdout=json.dumps([{"referrer": "github.com", "count": 60, "uniques": 30}])),
    )
    process_fake.answer(
        ["gh", "api", "repos/example/repo/traffic/popular/paths"],
        ProcessAnswer(
            stdout=json.dumps([{"path": "/repo", "title": "Repo", "count": 100, "uniques": 40}])
        ),
    )
    process_fake.answer(
        ["gh", "api", "repos/example/repo"],
        ProcessAnswer(
            stdout=json.dumps({"stargazers_count": 25, "forks_count": 5, "open_issues_count": 12})
        ),
    )

    traffic = get_repository_traffic_metrics("example/repo")
    assert (
        traffic.views_count,
        traffic.views_uniques,
        traffic.clones_count,
        traffic.clones_uniques,
        traffic.stars,
        traffic.forks,
        traffic.open_issues,
        len(traffic.referrers),
        len(traffic.paths),
    ) == (
        150,
        45,
        80,
        20,
        25,
        5,
        12,
        1,
        1,
    )

    # Test fallback on API error, as a new process
    reset_refused_paths()
    reset_traffic_reads()
    process_fake.answer(
        ["gh", "api"],
        ProcessAnswer(returncode=1, stderr="API rate limited"),
    )
    process_fake.answer(
        ["gh", "api", "rate_limit"],
        ProcessAnswer(stdout=_fresh_quota_payload()),
    )
    fallback = get_repository_traffic_metrics("example/repo")
    assert (
        fallback.views_count,
        fallback.views_uniques,
        fallback.clones_count,
        fallback.clones_uniques,
        fallback.stars,
        fallback.forks,
        fallback.referrers,
        fallback.paths,
    ) == (
        0,
        0,
        0,
        0,
        0,
        0,
        [],
        [],
    )


@pytest.mark.parametrize(
    "error",
    [SharedStateUnavailableError("no answer"), GitHubUnauthenticatedError("HTTP 401")],
    ids=["outage", "refused-identity"],
)
def test_an_error_that_stops_the_run_leaves_the_traffic_read(
    process_fake: ProcessFake, error: DevOpsCLIError
) -> None:
    """The request window of `valkey-roadmap` admits each `gh api` request. Its error is no failed
    traffic read, so the metrics job gets it and can end the run (#11128)."""
    process_fake.answer(["gh", "api"], ProcessAnswer(stdout="{}"))

    def refuse(*, content: bool, resource: str) -> None:
        raise error

    set_request_gate(refuse)

    with pytest.raises(type(error)) as raised:
        get_repository_traffic_metrics("example/repo")

    assert raised.value is error


def test_get_git_tag_entries_when_git_runs_out_of_time(
    process_fake: ProcessFake, tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    """A `git` read that runs out of time gives no tags, and the warning says so (#1538)."""
    process_fake.answer(
        "git", ProcessAnswer(side_effect=subprocess.TimeoutExpired(cmd=["git", "tag"], timeout=15))
    )

    with caplog.at_level(logging.WARNING, logger="devops_cli.github.metrics"):
        entries = get_git_tag_entries(tmp_path)

    assert (entries, "git tag timed out" in caplog.text) == ([], True)


def test_extract_commits_and_prs_counts_one_commit_for_a_count_git_does_not_give(
    process_fake: ProcessFake, tmp_path: Path
) -> None:
    """A commit count that is not a number counts as one commit, as a failed read does (#1538)."""
    process_fake.answer(["git", "rev-list"], ProcessAnswer(stdout="not-a-number\n"))
    process_fake.answer(["git", "log"], ProcessAnswer(stdout=""))

    assert extract_commits_and_prs(tmp_path, "v0.2.20", "v0.2.21") == (1, 0)


# ── The traffic of a repository under the App (#2752) ─────────────────────────

REFUSED_BY_TOKEN = (1, "gh: Resource not accessible by integration (HTTP 403)")
"""What `gh api` writes when an installation token lacks the permission of the path."""
TRAFFIC_ENDPOINTS = (
    "traffic/views",
    "traffic/clones",
    "traffic/popular/referrers",
    "traffic/popular/paths",
)
TRAFFIC_SERIES = (
    PROJECT_TRAFFIC_VIEWS,
    PROJECT_TRAFFIC_VIEWS_UNIQUES,
    PROJECT_TRAFFIC_CLONES,
    PROJECT_TRAFFIC_CLONES_UNIQUES,
    PROJECT_TRAFFIC_REFERRERS,
    PROJECT_TRAFFIC_PATHS,
)


def _traffic_paths(repo: str, *, only: str | None = None) -> list[str]:
    """The paths of the traffic endpoints of `repo`, or those that end with `only`."""
    return [f"repos/{repo}/{e}" for e in TRAFFIC_ENDPOINTS if only is None or e.endswith(only)]


def _github(
    monkeypatch: pytest.MonkeyPatch,
    *,
    repo: str = "example/repo",
    traffic_answer: tuple[int, str] | None = None,
) -> GitHubFake:
    """A fake GitHub at the `gh` edge. The collector asks the same paths as the App and as a
    person (#4757); the metrics job test covers the App's token."""
    github = GitHubFake(repo, traffic_answer=traffic_answer)
    github.answer_children(monkeypatch)
    monkeypatch.delenv(CONST_GITHUB_APP_PRIVATE_KEY_ENV, raising=False)
    return github


def test_a_workstation_asks_the_four_traffic_endpoints(monkeypatch: pytest.MonkeyPatch) -> None:
    """A process with a person's login collects the traffic, as before."""
    github = _github(monkeypatch)

    traffic = get_repository_traffic_metrics("example/repo")

    assert (github.traffic_calls(), traffic.traffic_collected) == (
        _traffic_paths("example/repo"),
        True,
    )


def test_a_report_without_traffic_sends_no_traffic_series(
    monkeypatch: pytest.MonkeyPatch, otlp: FakeCollector
) -> None:
    """The panels show no data for a series that nothing sends, not a 0 for no visitors. The
    stars and forks are still sent."""
    _github(monkeypatch, traffic_answer=REFUSED_BY_TOKEN)
    report = ProjectMetricsReport(
        repo="example/repo",
        generated_at="2026-10-30 00:00:00 UTC",
        traffic=get_repository_traffic_metrics("example/repo"),
    )

    emit_project_metrics_telemetry(report)

    assert (
        {s.name: otlp.points(s.name) for s in TRAFFIC_SERIES},
        otlp.points(PROJECT_STARS.name),
    ) == (
        {s.name: [] for s in TRAFFIC_SERIES},
        [({"repo": "example/repo"}, 0.0)],
    )


def test_a_report_with_traffic_sends_the_traffic_series(
    monkeypatch: pytest.MonkeyPatch, otlp: FakeCollector
) -> None:
    """A workstation sends the four totals. The referrer and path series have a point for each
    referrer and path, and the fake repository has none."""
    _github(monkeypatch)
    report = ProjectMetricsReport(
        repo="example/repo",
        generated_at="2026-10-30 00:00:00 UTC",
        traffic=get_repository_traffic_metrics("example/repo"),
    )

    emit_project_metrics_telemetry(report)

    assert {s.name for s in TRAFFIC_SERIES if otlp.points(s.name)} == {
        s.name
        for s in (
            PROJECT_TRAFFIC_VIEWS,
            PROJECT_TRAFFIC_VIEWS_UNIQUES,
            PROJECT_TRAFFIC_CLONES,
            PROJECT_TRAFFIC_CLONES_UNIQUES,
        )
    }


def test_a_path_that_the_token_cannot_read_is_asked_once(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    """After one 403 "Resource not accessible by integration" for a repository, the process does
    not ask its traffic again (#2626). One warning names the repository and the permission that
    the token lacks, so an operator sees why the traffic panels are empty (#4757)."""
    github = _github(monkeypatch, traffic_answer=REFUSED_BY_TOKEN)

    with caplog.at_level(logging.DEBUG, logger="devops_cli.github.metrics"):
        get_repository_traffic_metrics("example/repo")
        get_repository_traffic_metrics("example/repo")

    assert (
        github.traffic_calls(),
        [
            (r.levelno, r.getMessage())
            for r in caplog.records
            if "traffic" in r.getMessage().lower()
        ],
    ) == (
        _traffic_paths("example/repo"),
        [
            (
                logging.WARNING,
                "GitHub refused the traffic of example/repo: the token has no "
                "administration: read. The process asks for it no more until it restarts.",
            )
        ],
    )


def test_traffic_api_integration_403_skips_gauges(
    monkeypatch: pytest.MonkeyPatch, otlp: FakeCollector
) -> None:
    """When the traffic API returns 403 integration refusal, no traffic gauges are emitted (#2626)."""
    _github(monkeypatch, traffic_answer=REFUSED_BY_TOKEN)

    traffic = get_repository_traffic_metrics("example/repo")
    assert traffic.traffic_collected is False

    report = ProjectMetricsReport(
        repo="example/repo",
        generated_at="2026-10-30 00:00:00 UTC",
        traffic=traffic,
    )
    emit_project_metrics_telemetry(report)
    assert [otlp.points(s.name) for s in TRAFFIC_SERIES] == [[] for _ in TRAFFIC_SERIES]


def test_a_refusal_for_one_repository_does_not_stop_the_others(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The guard keys on the whole path, so another repository is asked."""
    github = _github(monkeypatch, traffic_answer=REFUSED_BY_TOKEN)

    get_repository_traffic_metrics("example/one")
    get_repository_traffic_metrics("example/two")

    assert github.traffic_calls() == _traffic_paths("example/one") + _traffic_paths("example/two")


@pytest.mark.parametrize(
    ("answer", "sends"),
    [
        pytest.param((1, "gh: Bad Gateway (HTTP 502)"), 3, id="502-sent-three-times"),
        pytest.param(
            (1, "gh: Must have push access to view repository traffic (HTTP 403)"),
            1,
            id="403-sent-once",
        ),
    ],
)
def test_a_failure_that_is_not_a_refusal_by_the_token_is_asked_again(
    monkeypatch: pytest.MonkeyPatch, clock: ClockFake, answer: tuple[int, str], sends: int
) -> None:
    """A 502 and a 403 for a person without push access pass: the guard is for the refusal that an
    installation token gets, and the rate limiter owns the waits for a rate limit. A 502 of a read
    is sent again twice in a round (#9193), so each path is asked `sends` times in each round."""
    github = _github(monkeypatch, traffic_answer=answer)

    get_repository_traffic_metrics("example/repo")
    get_repository_traffic_metrics("example/repo")

    assert Counter(github.traffic_calls()) == dict.fromkeys(
        _traffic_paths("example/repo"), sends * 2
    )


def test_a_new_process_asks_a_refused_path_again(monkeypatch: pytest.MonkeyPatch) -> None:
    """The guard lasts for the process: a restart sends the path again."""
    github = _github(monkeypatch, traffic_answer=REFUSED_BY_TOKEN)
    get_repository_traffic_metrics("example/repo")

    reset_refused_paths()
    reset_traffic_reads()
    get_repository_traffic_metrics("example/repo")

    assert github.traffic_calls() == _traffic_paths("example/repo") * 2


def _repository_reads(github: GitHubFake, repo: str) -> int:
    """How many requests of `repos/<repo>` itself the fake got."""
    return sum(1 for args in github.calls if args[1:2] == [f"repos/{repo}"])


def test_two_rounds_in_one_hour_read_the_repository_and_its_traffic_once(
    monkeypatch: pytest.MonkeyPatch, clock: ClockFake
) -> None:
    """The metrics row runs about 4 rounds an hour. GitHub keeps traffic for 14 days, so one read
    an hour loses no data: the second round sends the values of the first (#4118)."""
    github = _github(monkeypatch)

    first = get_repository_traffic_metrics("example/repo")
    clock.sleep(13 * 60)
    second = get_repository_traffic_metrics("example/repo")

    assert (
        _repository_reads(github, "example/repo"),
        github.traffic_calls(),
        second == first,
        first.repo_id,
    ) == (1, _traffic_paths("example/repo"), True, REPOSITORY_ID)


def test_a_round_after_the_hour_reads_again(
    monkeypatch: pytest.MonkeyPatch, clock: ClockFake
) -> None:
    """The hold ends after 1 hour, so the panels follow the traffic of GitHub."""
    github = _github(monkeypatch)

    get_repository_traffic_metrics("example/repo")
    clock.sleep(DEFAULT_GITHUB_TRAFFIC_CACHE_MINUTES * 60 + 1)
    get_repository_traffic_metrics("example/repo")

    assert (
        _repository_reads(github, "example/repo"),
        github.traffic_calls(),
    ) == (2, _traffic_paths("example/repo") * 2)


def test_the_hold_of_one_repository_serves_no_other(monkeypatch: pytest.MonkeyPatch) -> None:
    """The hold keys on the repository."""
    github = _github(monkeypatch)

    get_repository_traffic_metrics("example/one")
    get_repository_traffic_metrics("example/two")

    assert github.traffic_calls() == _traffic_paths("example/one") + _traffic_paths("example/two")


def test_a_failed_read_of_the_repository_is_not_held(
    monkeypatch: pytest.MonkeyPatch, clock: ClockFake
) -> None:
    """A read of the repository that gives no answer is asked again in the next round, and the
    report says that the id is unknown. The first round sends the read three times, since a 502
    of a read is sent again twice (#9193)."""
    github = _github(monkeypatch)
    github.repository_answer = (1, "gh: Bad Gateway (HTTP 502)")

    first = get_repository_traffic_metrics("example/repo")
    github.repository_answer = None
    second = get_repository_traffic_metrics("example/repo")

    assert (first.repo_id, second.repo_id, _repository_reads(github, "example/repo")) == (
        0,
        REPOSITORY_ID,
        4,
    )


def _shared_keys(server: FakeServer) -> dict[str, int]:
    """The keys of the shared cache, with the seconds that each has left."""
    client = FakeValkey(server=server, decode_responses=True)
    return {key: client.ttl(key) for key in client.keys("*")}


def test_the_user_of_the_roadmap_rows_shares_a_read_for_the_hour_of_the_hold(
    monkeypatch: pytest.MonkeyPatch,
    config: Callable[..., Any],
    shared_valkey: ValkeyCacheTier,
    valkey_server: FakeServer,
) -> None:
    """The key is under the prefix `valkey:roadmap` that the ACL user `sweep` can write, and it
    expires with the hold (#11664)."""
    _github(monkeypatch, repo="Example/Repo")
    config(valkey={"username": "sweep"})

    get_repository_traffic_metrics("Example/Repo")

    assert _shared_keys(valkey_server) == {
        "valkey:roadmap:v1:traffic:example/repo": pytest.approx(
            DEFAULT_GITHUB_TRAFFIC_CACHE_MINUTES * 60, abs=5
        )
    }


@pytest.mark.parametrize("username", ["", "brain"])
def test_another_user_holds_its_reads_in_its_memory(
    monkeypatch: pytest.MonkeyPatch,
    config: Callable[..., Any],
    shared_valkey: ValkeyCacheTier,
    valkey_server: FakeServer,
    username: str,
) -> None:
    """Only `sweep` can write the data of a private repository to the shared cache (ADR 0071
    item 8), so another process sends no command to it and still reads GitHub once an hour."""
    github = _github(monkeypatch)
    config(valkey={"username": username})

    get_repository_traffic_metrics("example/repo")
    get_repository_traffic_metrics("example/repo")

    assert (_shared_keys(valkey_server), github.traffic_calls()) == (
        {},
        _traffic_paths("example/repo"),
    )


def test_a_read_that_failed_in_part_is_not_shared(
    monkeypatch: pytest.MonkeyPatch,
    config: Callable[..., Any],
    clock: ClockFake,
    shared_valkey: ValkeyCacheTier,
    valkey_server: FakeServer,
) -> None:
    """The next pod asks GitHub again after a read of the repository that gave no answer."""
    github = _github(monkeypatch)
    github.repository_answer = (1, "gh: Bad Gateway (HTTP 502)")
    config(valkey={"username": "sweep"})

    get_repository_traffic_metrics("example/repo")

    assert _shared_keys(valkey_server) == {}


def test_the_command_prints_that_the_traffic_was_not_collected(
    cli: CliRunnerFixture,
    github_api_and_gh: tuple[GitHubApiFake, ProcessFake],
    roadmap_store: InMemoryRoadmapStore,
) -> None:
    """A report whose traffic GitHub refused prints "not collected" and no count of views."""
    github_api, process_fake = github_api_and_gh
    github_api.route(
        "GET",
        "/repos/example/repo/actions/runs?per_page=50",
        github_json({"workflow_runs": []}),
    )
    github_api.route(
        "GET",
        "/repos/example/repo/milestones?state=all&per_page=100",
        github_json([]),
    )
    process_fake.answer(
        ["gh", "api", "rate_limit"],
        ProcessAnswer(stdout=_fresh_quota_payload()),
    )
    process_fake.answer(["git", "tag"], ProcessAnswer(stdout=""))
    process_fake.answer(
        ["gh", "api", "repos/example/repo/actions/runs"],
        ProcessAnswer(stdout=json.dumps({"workflow_runs": []})),
    )
    process_fake.answer(
        ["gh", "api", "repos/example/repo/milestones"],
        ProcessAnswer(stdout=json.dumps([])),
    )
    process_fake.answer(
        ["gh", "api", "--paginate", "repos/example/repo/issues"],
        ProcessAnswer(stdout=json.dumps([])),
    )
    process_fake.answer(
        ["gh", "api", "repos/example/repo"],
        ProcessAnswer(
            stdout=json.dumps({"stargazers_count": 3, "forks_count": 0, "open_issues_count": 0})
        ),
    )
    for path in _traffic_paths("example/repo"):
        process_fake.answer(
            ["gh", "api", path],
            ProcessAnswer(returncode=REFUSED_BY_TOKEN[0], stderr=REFUSED_BY_TOKEN[1]),
        )

    result = cli("gh", "metrics", "--repo", "example/repo")

    assert (result.exit_code, "not collected" in result.output, "0 views" in result.output) == (
        0,
        True,
        False,
    )


# ── The age of the oldest roadmap item in each state (#2919) ──

AGES_START = datetime.datetime(2026, 10, 2, 12, 0, tzinfo=datetime.UTC)


class AgesClock:
    """A clock that stands still until a test moves it with `at`."""

    def __init__(self) -> None:
        self.now = AGES_START

    def __call__(self) -> datetime.datetime:
        return self.now

    def at(self, seconds: float) -> None:
        self.now = AGES_START + datetime.timedelta(seconds=seconds)


def _seeded_item(store: InMemoryRoadmapStore, title: str = "an item") -> int:
    """An Item with a priority and no status, which the store writes as an Item."""
    return store.seed_issue(title, fields={ItemField.PRIORITY: "P2-Medium"})


def _write_field(store: InMemoryRoadmapStore, number: int, field: ItemField, value: str) -> None:
    item = store.item(number)
    assert item is not None
    store.set_field(item, field, value)


def _seeded_typed_item(store: InMemoryRoadmapStore, type_label: str) -> int:
    """An Item with a priority and a `type/*` label, which the store writes as an Item."""
    return store.seed_issue(
        "a typed item", labels=(type_label,), fields={ItemField.PRIORITY: "P2-Medium"}
    )


def _set_row_filters(monkeypatch: pytest.MonkeyPatch) -> None:
    """Take only bug items in the stage row and the implement row, as the cluster does (#9202,
    #11153)."""
    monkeypatch.setenv("DEVOPS_CLI_ROADMAP_STAGE_FILTER", "status=ready,type=bug")
    monkeypatch.setenv(
        "DEVOPS_CLI_ROADMAP_IMPLEMENT_FILTER",
        "status=ready,status=planned,type=bug",
    )


def _phase_metric(phases: list[ItemPhaseMetric], phase: str) -> ItemPhaseMetric:
    return next(metric for metric in phases if metric.phase == phase)


def _age_of(ages: list[ItemAgeMetric], phase: str) -> ItemAgeMetric:
    return next(age for age in ages if age.phase == phase)


def _count_label_reads(store: RoadmapStore, monkeypatch: pytest.MonkeyPatch) -> list[int]:
    """Count each read of the label events of an issue through `store`, by issue number."""
    reads: list[int] = []
    read = store.label_changes

    def counted(number: int) -> list[Change]:
        reads.append(number)
        return read(number)

    monkeypatch.setattr(store, "label_changes", counted)
    return reads


def _collect(
    tmp_path: Path,
    git_fake: GitFake,
    monkeypatch: pytest.MonkeyPatch,
    github: GitHubFake,
    store: RoadmapStore,
    clock: AgesClock,
    *,
    item_ages: bool,
) -> ProjectMetricsReport:
    """The report of the metrics row over `store`, with the `gh` edge of `github` and no tag."""
    root = tmp_path / "repo"
    root.mkdir(parents=True, exist_ok=True)
    git_fake.answer(["git", "tag"], ProcessAnswer(stdout=""))
    github.answer_children(monkeypatch)
    return collect_project_metrics_report(
        root=root,
        repo=REPO,
        store=store,
        item_ages=item_ages,
        clock=clock,
        session=RunnerSession(github),
    )


def test_an_age_is_the_clock_minus_the_labeled_event_of_the_status() -> None:
    """An Item that got `status/ready` at T is 3600 seconds old when the clock reads T plus 3600."""
    clock = AgesClock()
    store = InMemoryRoadmapStore(clock=clock)
    number = _seeded_item(store)
    _write_field(store, number, ItemField.STATUS, "Ready")
    clock.at(3600)

    ages, _, _, _ = get_item_age_metrics(store, REPO, clock)

    assert _age_of(ages, "ready") == ItemAgeMetric(phase="ready", number=number, age_seconds=3600.0)


def test_the_oldest_item_of_a_phase_gives_the_age_and_the_number() -> None:
    """Of two Items in `ready`, the one that got the status first is the oldest, and its age and
    its number are sent."""
    clock = AgesClock()
    store = InMemoryRoadmapStore(clock=clock)
    first = _seeded_item(store, "first")
    _write_field(store, first, ItemField.STATUS, "Ready")
    clock.at(600)
    second = _seeded_item(store, "second")
    _write_field(store, second, ItemField.STATUS, "Ready")
    clock.at(3600)

    ages, _, _, _ = get_item_age_metrics(store, REPO, clock)

    assert _age_of(ages, "ready") == ItemAgeMetric(phase="ready", number=first, age_seconds=3600.0)


def test_a_status_that_a_person_removed_and_added_again_counts_from_the_second_event() -> None:
    """An Item that left `ready` at T plus 100 and got it again at T plus 200 is 3400 seconds
    old in `ready` when the clock reads T plus 3600."""
    clock = AgesClock()
    store = InMemoryRoadmapStore(clock=clock)
    number = _seeded_item(store)
    _write_field(store, number, ItemField.STATUS, "Ready")
    clock.at(100)
    _write_field(store, number, ItemField.STATUS, "Planned")
    clock.at(200)
    _write_field(store, number, ItemField.STATUS, "Ready")
    clock.at(3600)

    ages, _, _, _ = get_item_age_metrics(store, REPO, clock)

    assert _age_of(ages, "ready").age_seconds == 3400.0


def test_a_staged_pull_request_sets_staged_phase() -> None:
    """A Ready Item whose job record holds `stage.pr` is in the staged phase, and the other Ready
    Item is in the ready phase."""
    clock = AgesClock()
    store = InMemoryRoadmapStore(clock=clock)
    with_plan = _seeded_item(store, "with a plan")
    _write_field(store, with_plan, ItemField.STATUS, "Ready")
    item = store.item(with_plan)
    assert item is not None
    store.set_marks(item, {StageRecordKey.PR: "17"})
    without_plan = _seeded_item(store, "without a plan")
    _write_field(store, without_plan, ItemField.STATUS, "Ready")
    clock.at(3600)

    ages, _, _, _ = get_item_age_metrics(store, REPO, clock)

    assert (
        _age_of(ages, "staged").number,
        _age_of(ages, "ready").number,
    ) == (with_plan, without_plan)


def test_a_drafted_delivery_counts_in_the_phase_of_the_draft_state_of_its_pull_request() -> None:
    """The record of a drafted delivery cannot say whether its pull request is still a draft, so
    the round reads the open pull requests once: a delivery out of draft counts as
    ready-for-review, and a draft as in-review (#6559)."""
    clock = AgesClock()
    store = InMemoryRoadmapStore(clock=clock)
    for draft in (False, True):
        number = _seeded_item(store, f"draft {draft}")
        _write_field(store, number, ItemField.STATUS, "In Review")
        pull = store.seed_pull(f"feat: delivery {draft}", head_ref=f"feat/{number}-x", draft=draft)
        item = store.item(number)
        assert item is not None
        store.set_marks(
            item, {ImplementRecordKey.PR: str(pull), ImplementRecordKey.RESULT: "drafted"}
        )
    clock.at(3600)

    _, _, phases, _ = get_item_age_metrics(store, REPO, clock)

    counts = {metric.phase: metric.count for metric in phases}
    assert (counts.get("ready-for-review"), counts.get("in-review")) == (1, 1)


def test_a_phase_with_no_item_sends_zero_for_its_age_and_its_number() -> None:
    """Each active phase has a point, with 0 for the age and the number when no Item is in it, and
    the claim age is 0 when no Item holds a claim."""
    clock = AgesClock()
    store = InMemoryRoadmapStore(clock=clock)

    ages, claim, _, _ = get_item_age_metrics(store, REPO, clock)

    assert (
        len(ages),
        _age_of(ages, "ready"),
        claim,
    ) == (
        8,
        ItemAgeMetric(phase="ready"),
        0.0,
    )


def test_the_oldest_claim_gives_the_claim_age() -> None:
    """Of two claims, the one made first gives the claim age: 3600 seconds at T plus 3600."""
    clock = AgesClock()
    store = InMemoryRoadmapStore(clock=clock)
    first = _seeded_item(store, "first")
    _write_field(store, first, ItemField.OWNER, "Agent")
    clock.at(600)
    second = _seeded_item(store, "second")
    _write_field(store, second, ItemField.OWNER, "Service")
    clock.at(3600)

    _, claim, _, _ = get_item_age_metrics(store, REPO, clock)

    assert claim == 3600.0


def test_a_round_reads_an_items_label_events_only_when_its_updated_at_moves(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The first round reads each Item once. A round with no change reads none, and a changed
    Status reads that one Item only, because the write moved its `updated_at` (#2919, #3634)."""
    clock = AgesClock()
    store = InMemoryRoadmapStore(clock=clock)
    changed = _seeded_item(store, "changed")
    _write_field(store, changed, ItemField.STATUS, "Ready")
    steady = _seeded_item(store, "steady")
    _write_field(store, steady, ItemField.STATUS, "Ready")
    record_path = item_label_times_path(tmp_path)
    reads = _count_label_reads(store, monkeypatch)

    get_item_age_metrics(store, REPO, clock, label_times_record=record_path)
    first_round = sorted(reads)
    reads.clear()
    get_item_age_metrics(store, REPO, clock, label_times_record=record_path)
    no_change = list(reads)
    reads.clear()
    clock.at(60)
    _write_field(store, changed, ItemField.STATUS, "Planned")
    get_item_age_metrics(store, REPO, clock, label_times_record=record_path)

    assert (first_round, no_change, reads) == (sorted([changed, steady]), [], [changed])


def test_a_round_of_one_repository_keeps_the_label_times_of_another(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Each repository keeps its own record. A round of the second repository leaves the first
    repository's record, so the next round of the first reads none of its Items again (#2919,
    #3634)."""
    clock = AgesClock()
    store = InMemoryRoadmapStore(clock=clock)
    number = _seeded_item(store)
    _write_field(store, number, ItemField.STATUS, "Ready")
    other = InMemoryRoadmapStore(clock=clock)
    other_number = _seeded_item(other)
    _write_field(other, other_number, ItemField.STATUS, "Ready")
    first_record = item_label_times_path(tmp_path / "first")
    first_record.parent.mkdir()
    second_record = item_label_times_path(tmp_path / "second")
    second_record.parent.mkdir()
    get_item_age_metrics(store, REPO, clock, label_times_record=first_record)
    get_item_age_metrics(other, "example/other-repo", clock, label_times_record=second_record)
    reads = _count_label_reads(store, monkeypatch)

    get_item_age_metrics(store, REPO, clock, label_times_record=first_record)

    assert reads == []


def test_a_new_process_reads_no_label_events_of_an_item_the_record_holds(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A record that holds an Item's `updated_at` keeps its label times, so a new process sends
    no label-event request for that Item and still sends its age (#3634)."""
    clock = AgesClock()
    store = InMemoryRoadmapStore(clock=clock)
    number = _seeded_item(store)
    _write_field(store, number, ItemField.STATUS, "Ready")
    clock.at(3600)
    record_path = item_label_times_path(tmp_path)
    keep_item_label_times(
        record_path,
        ItemLabelTimesRecord(
            items={
                number: KeptItemLabelTimes(
                    updated_at=AGES_START, times={"status/ready": AGES_START}
                )
            }
        ),
    )
    reads = _count_label_reads(store, monkeypatch)

    ages, _, _, _ = get_item_age_metrics(store, REPO, clock, label_times_record=record_path)

    assert (reads, _age_of(ages, "ready").age_seconds) == ([], 3600.0)


def test_a_round_reads_the_label_events_of_at_most_20_items(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A round reads the label events of 20 Items at most, and the Items that the cap defers wait
    for later rounds (#3634)."""
    clock = AgesClock()
    store = InMemoryRoadmapStore(clock=clock)
    numbers = [_seeded_item(store, f"item {index}") for index in range(25)]
    for number in numbers:
        _write_field(store, number, ItemField.STATUS, "Ready")
    record_path = item_label_times_path(tmp_path)
    reads = _count_label_reads(store, monkeypatch)

    get_item_age_metrics(store, REPO, clock, label_times_record=record_path)
    first_round = list(reads)
    reads.clear()
    get_item_age_metrics(store, REPO, clock, label_times_record=record_path)

    assert (len(first_round), len(reads), sorted(first_round + reads)) == (20, 5, numbers)


def test_a_round_reads_the_item_with_the_oldest_entry_first(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A round reads first an Item that the record does not hold, then the Items whose
    `updated_at` moved, the oldest `updated_at` in their entry first, also when the open list
    gives them in the other order (#3634)."""
    clock = AgesClock()
    store = InMemoryRoadmapStore(clock=clock)
    newer = _seeded_item(store, "newer")
    older = _seeded_item(store, "older")
    new = _seeded_item(store, "new")
    clock.at(120)
    _write_field(store, newer, ItemField.STATUS, "Ready")
    _write_field(store, older, ItemField.STATUS, "Ready")
    record_path = item_label_times_path(tmp_path)
    keep_item_label_times(
        record_path,
        ItemLabelTimesRecord(
            items={
                newer: KeptItemLabelTimes(updated_at=AGES_START + datetime.timedelta(seconds=60)),
                older: KeptItemLabelTimes(updated_at=AGES_START),
            }
        ),
    )
    reads = _count_label_reads(store, monkeypatch)

    get_item_age_metrics(store, REPO, clock, label_times_record=record_path)

    assert reads == [new, older, newer]


def test_items_that_move_in_each_round_do_not_starve_another_item(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """21 held Items move before each round and one more Item has no entry. Two rounds read all
    22 Items, because an Item that the cap defers keeps its older entry and comes first in the
    next round (#3634)."""
    clock = AgesClock()
    store = InMemoryRoadmapStore(clock=clock)
    moving = [_seeded_item(store, f"moving {index}") for index in range(21)]
    record_path = item_label_times_path(tmp_path)
    get_item_age_metrics(store, REPO, clock, label_times_record=record_path)
    get_item_age_metrics(store, REPO, clock, label_times_record=record_path)
    waiting = _seeded_item(store, "waiting")
    reads = _count_label_reads(store, monkeypatch)

    for second, priority in ((60, "P1-High"), (120, "P2-Medium")):
        clock.at(second)
        for number in moving:
            _write_field(store, number, ItemField.PRIORITY, priority)
        get_item_age_metrics(store, REPO, clock, label_times_record=record_path)

    assert (len(reads), sorted(set(reads))) == (40, sorted([*moving, waiting]))


def test_an_owned_item_that_the_cap_defers_logs_no_missing_label_event(
    tmp_path: Path,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """An owned Item with no entry that the cap leaves unread has no label times in this round,
    so the round logs no "No labeled event" warning for it and gives it no claim age (#3634)."""
    clock = AgesClock()
    store = InMemoryRoadmapStore(clock=clock)
    for index in range(20):
        _seeded_item(store, f"item {index}")
    deferred = _seeded_item(store, "deferred")
    _write_field(store, deferred, ItemField.OWNER, "Agent")
    clock.at(3600)
    record_path = item_label_times_path(tmp_path)

    with caplog.at_level(logging.WARNING, logger="devops_cli.github.metrics"):
        _, claim, _, _ = get_item_age_metrics(store, REPO, clock, label_times_record=record_path)

    assert (
        [r.getMessage() for r in caplog.records if "No labeled event" in r.getMessage()],
        claim,
    ) == ([], 0.0)


def test_a_round_keeps_the_entry_of_an_item_it_deferred(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """An Item that the cap defers keeps the entry of its older `updated_at` and times, so it
    waits for a later round with the times that the record already held (#3634)."""
    clock = AgesClock()
    store = InMemoryRoadmapStore(clock=clock)
    numbers = [_seeded_item(store, f"item {index}") for index in range(21)]
    for number in numbers:
        _write_field(store, number, ItemField.STATUS, "Ready")
    record_path = item_label_times_path(tmp_path)
    get_item_age_metrics(store, REPO, clock, label_times_record=record_path)
    get_item_age_metrics(store, REPO, clock, label_times_record=record_path)
    before = read_item_label_times(record_path)
    reads = _count_label_reads(store, monkeypatch)
    clock.at(60)
    for number in numbers:
        _write_field(store, number, ItemField.PRIORITY, "P1-High")

    get_item_age_metrics(store, REPO, clock, label_times_record=record_path)
    after = read_item_label_times(record_path)

    deferred = numbers[-1]
    assert (
        len(reads),
        deferred in reads,
        after.items[deferred] == before.items[deferred],
    ) == (20, False, True)


def test_a_closed_item_leaves_the_record(tmp_path: Path) -> None:
    """An Item that is no longer open leaves the record, so the next write does not hold it
    (#3634)."""
    clock = AgesClock()
    store = InMemoryRoadmapStore(clock=clock)
    kept = _seeded_item(store, "kept")
    closed = _seeded_item(store, "closed")
    record_path = item_label_times_path(tmp_path)
    get_item_age_metrics(store, REPO, clock, label_times_record=record_path)

    store.close(closed, CloseReason.COMPLETED)
    get_item_age_metrics(store, REPO, clock, label_times_record=record_path)

    assert set(read_item_label_times(record_path).items) == {kept}


def test_a_failed_label_read_keeps_the_item_counts_and_sends_no_age(
    tmp_path: Path,
    git_fake: GitFake,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """When the label events of an Item cannot be read, the report keeps the item counts, has no
    age, no claim age and no claim count, and a warning names the repository (#2919, #4579)."""
    clock = AgesClock()
    store = InMemoryRoadmapStore(clock=clock)
    number = _seeded_item(store)
    _write_field(store, number, ItemField.STATUS, "Ready")

    def unreadable(issue: int) -> list[Change]:
        raise GitHubOperationError(
            "GitHub did not answer the events of the issue.",
            operation="roadmap.read",
            details={"number": issue},
        )

    monkeypatch.setattr(store, "label_changes", unreadable)
    with caplog.at_level(logging.WARNING, logger="devops_cli.github.metrics"):
        report = _collect(
            tmp_path, git_fake, monkeypatch, GitHubFake(REPO), store, clock, item_ages=True
        )

    assert (
        report.items,
        report.item_ages,
        report.item_phases,
        report.claim_age_seconds,
        report.claims,
        any(REPO in record.getMessage() for record in caplog.records),
    ) == ([ItemCountMetric(state="open", priority="P2-Medium", count=1)], [], None, None, {}, True)


def test_a_refused_identity_leaves_the_read_of_the_item_ages(
    tmp_path: Path, git_fake: GitFake, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A refused identity in the read of the label events is no failed read, so the metrics job
    gets it and can end the run (#11128)."""
    clock = AgesClock()
    store = InMemoryRoadmapStore(clock=clock)
    _write_field(store, _seeded_item(store), ItemField.STATUS, "Ready")
    error = GitHubUnauthenticatedError("HTTP 401")

    def refused(issue: int) -> list[Change]:
        raise error

    monkeypatch.setattr(store, "label_changes", refused)

    with pytest.raises(GitHubUnauthenticatedError) as raised:
        _collect(tmp_path, git_fake, monkeypatch, GitHubFake(REPO), store, clock, item_ages=True)

    assert raised.value is error


def test_the_age_gauges_are_sent_with_the_item_number_and_the_labels(
    otlp: FakeCollector,
    tmp_path: Path,
    git_fake: GitFake,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The age of the oldest Item of each phase, its number and the oldest claim reach the
    gauges, with the labels `repo` and `phase` (#2919, #5495)."""
    clock = AgesClock()
    store = InMemoryRoadmapStore(clock=clock)
    number = _seeded_item(store)
    _write_field(store, number, ItemField.STATUS, "Ready")
    owned = _seeded_item(store, "owned")
    _write_field(store, owned, ItemField.OWNER, "Agent")
    clock.at(3600)
    report = _collect(
        tmp_path, git_fake, monkeypatch, GitHubFake(REPO), store, clock, item_ages=True
    )

    emit_project_metrics_telemetry(report)

    ages = {attrs["phase"]: value for attrs, value in otlp.points(ROADMAP_ITEM_AGE.name)}
    numbers = {attrs["phase"]: value for attrs, value in otlp.points(ROADMAP_OLDEST_ITEM.name)}
    claims = [(attrs["repo"], value) for attrs, value in otlp.points(ROADMAP_CLAIM_AGE.name)]
    assert (ages["ready"], numbers["ready"], claims) == (
        3600.0,
        float(number),
        [(REPO, 3600.0)],
    )


def test_a_report_without_the_item_ages_sends_no_age_and_reads_no_events(
    otlp: FakeCollector,
    tmp_path: Path,
    git_fake: GitFake,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """`devops gh metrics` collects without the item ages, so it sends none of the three gauges
    and asks GitHub for no events of an issue (#2919)."""
    github = GitHubFake(REPO, events=[])
    github.seed_issue(1, labels=("priority/p2-medium", "status/ready"))
    clock = AgesClock()

    report = _collect(
        tmp_path, git_fake, monkeypatch, github, _roadmap_store(github), clock, item_ages=False
    )
    emit_project_metrics_telemetry(report)

    assert (
        report.item_ages,
        report.item_phases,
        report.claim_age_seconds,
        [call for call in github.calls if "/events" in " ".join(call)],
        otlp.points(ROADMAP_ITEM_AGE.name),
        otlp.points(ROADMAP_CLAIM_AGE.name),
    ) == ([], None, None, [], [], [])


def test_the_phase_count_and_stalled_gauges_are_sent(
    otlp: FakeCollector,
    tmp_path: Path,
    git_fake: GitFake,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The count and stalled gauges are emitted for active phases with the labels repo and phase (#5495)."""
    from devops_cli.telemetry.instruments import ROADMAP_ITEMS, ROADMAP_STALLED_ITEMS

    clock = AgesClock()
    store = InMemoryRoadmapStore(clock=clock)
    number = _seeded_item(store)
    _write_field(store, number, ItemField.STATUS, "Ready")
    clock.at(3600)
    report = _collect(
        tmp_path, git_fake, monkeypatch, GitHubFake(REPO), store, clock, item_ages=True
    )
    emit_project_metrics_telemetry(report)

    items = {attrs["phase"]: value for attrs, value in otlp.points(ROADMAP_ITEMS.name)}
    stalled = {attrs["phase"]: value for attrs, value in otlp.points(ROADMAP_STALLED_ITEMS.name)}
    assert items.get("ready") == 1.0
    assert stalled.get("ready") == 0.0


def test_a_tracker_is_no_stalled_item(
    otlp: FakeCollector,
    tmp_path: Path,
    git_fake: GitFake,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """An old open tracker with no claim and no other item adds nothing to the stalled gauge of
    its phase, and an old item that is no tracker does (#6478)."""
    from devops_cli.telemetry.instruments import ROADMAP_STALLED_ITEMS

    clock = AgesClock()
    store = InMemoryRoadmapStore(clock=clock)
    tracker = store.seed_issue(
        "a tracker", labels=("type/epic",), fields={ItemField.PRIORITY: "P2-Medium"}
    )
    _write_field(store, tracker, ItemField.STATUS, "Ready")
    clock.at(3600 * 30)
    report = _collect(
        tmp_path, git_fake, monkeypatch, GitHubFake(REPO), store, clock, item_ages=True
    )
    emit_project_metrics_telemetry(report)

    stalled = {attrs["phase"]: value for attrs, value in otlp.points(ROADMAP_STALLED_ITEMS.name)}
    assert stalled.get("ready") == 0.0


def test_failed_label_read_holds_last_stalled_sample(
    otlp: FakeCollector,
    tmp_path: Path,
    git_fake: GitFake,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """When `label_changes` fails in a round, the emitter sends no stalled 0 sample and keeps
    the previous phase series until the next successful read (#10259)."""
    from devops_cli.telemetry.instruments import ROADMAP_STALLED_ITEMS

    clock = AgesClock()
    store = InMemoryRoadmapStore(clock=clock)
    number = _seeded_item(store)
    _write_field(store, number, ItemField.STATUS, "Ready")
    clock.at(48 * 3600)

    report1 = _collect(
        tmp_path, git_fake, monkeypatch, GitHubFake(REPO), store, clock, item_ages=True
    )
    emit_project_metrics_telemetry(report1)

    original = store.label_changes

    def unreadable(issue: int) -> list[Any]:
        raise GitHubOperationError("read failed", operation="label_changes")

    monkeypatch.setattr(store, "label_changes", unreadable)
    report2 = _collect(
        tmp_path, git_fake, monkeypatch, GitHubFake(REPO), store, clock, item_ages=True
    )
    assert report2.item_phases is None
    emit_project_metrics_telemetry(report2)

    points_after_failure = [
        value
        for attrs, value in otlp.points(ROADMAP_STALLED_ITEMS.name)
        if attrs.get("phase") == "ready"
    ]
    assert points_after_failure == [1.0]

    monkeypatch.setattr(store, "label_changes", original)
    report3 = _collect(
        tmp_path, git_fake, monkeypatch, GitHubFake(REPO), store, clock, item_ages=True
    )
    emit_project_metrics_telemetry(report3)

    points_after_recovery = [
        value
        for attrs, value in otlp.points(ROADMAP_STALLED_ITEMS.name)
        if attrs.get("phase") == "ready"
    ]
    assert points_after_recovery == [1.0, 1.0]


def test_a_phase_that_empties_sends_zero_once(
    otlp: FakeCollector,
    tmp_path: Path,
    git_fake: GitFake,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """When a phase has items in one round and empties in the next round, the count and stalled
    gauges send 0 once, and subsequent rounds send no sample (#5495)."""
    from devops_cli.telemetry.instruments import ROADMAP_ITEMS

    clock = AgesClock()
    store = InMemoryRoadmapStore(clock=clock)
    number = _seeded_item(store)
    _write_field(store, number, ItemField.STATUS, "Ready")
    clock.at(3600)
    report1 = _collect(
        tmp_path, git_fake, monkeypatch, GitHubFake(REPO), store, clock, item_ages=True
    )
    emit_project_metrics_telemetry(report1)

    points1 = [p for attrs, p in otlp.points(ROADMAP_ITEMS.name) if attrs.get("phase") == "ready"]
    assert points1 == [1.0]

    # Item moves to planned, so the ready phase empties
    _write_field(store, number, ItemField.STATUS, "Planned")

    report2 = _collect(
        tmp_path, git_fake, monkeypatch, GitHubFake(REPO), store, clock, item_ages=True
    )
    emit_project_metrics_telemetry(report2)

    points2 = [p for attrs, p in otlp.points(ROADMAP_ITEMS.name) if attrs.get("phase") == "ready"]
    assert points2 == [1.0, 0.0]

    # Third round: still empty, should not emit 0.0 again
    report3 = _collect(
        tmp_path, git_fake, monkeypatch, GitHubFake(REPO), store, clock, item_ages=True
    )
    emit_project_metrics_telemetry(report3)

    points3 = [p for attrs, p in otlp.points(ROADMAP_ITEMS.name) if attrs.get("phase") == "ready"]
    assert points3 == [1.0, 0.0]


def test_a_ready_feature_item_is_parked_and_not_stalled(monkeypatch: pytest.MonkeyPatch) -> None:
    """With bug-only row filters, a Ready feature older than the stall limit is parked, not
    stalled: no row takes it (#9202)."""
    _set_row_filters(monkeypatch)
    clock = AgesClock()
    store = InMemoryRoadmapStore(clock=clock)
    number = _seeded_typed_item(store, "type/feature")
    _write_field(store, number, ItemField.STATUS, "Ready")
    clock.at(3600 * 30)

    _, _, phases, _ = get_item_age_metrics(store, REPO, clock)

    assert _phase_metric(phases, "ready") == ItemPhaseMetric(
        phase="ready", count=1, stalled_count=0, parked_count=1
    )


def test_a_ready_bug_item_is_not_parked_and_stays_stalled(monkeypatch: pytest.MonkeyPatch) -> None:
    """With bug-only row filters, a Ready bug older than the stall limit stays stalled: the stage
    row takes it (#9202)."""
    _set_row_filters(monkeypatch)
    clock = AgesClock()
    store = InMemoryRoadmapStore(clock=clock)
    number = _seeded_typed_item(store, "type/bug")
    _write_field(store, number, ItemField.STATUS, "Ready")
    clock.at(3600 * 30)

    _, _, phases, _ = get_item_age_metrics(store, REPO, clock)

    assert _phase_metric(phases, "ready") == ItemPhaseMetric(
        phase="ready", count=1, stalled_count=1, parked_count=0
    )


@pytest.mark.live("git")
@pytest.mark.usefixtures("openspec_passes")
def test_a_ready_item_behind_the_stage_limit_is_not_stalled_with_the_clone(
    stage_repo: StageRepo,
) -> None:
    """With the clone, an old Ready item that waits behind the stage limit is not stalled, and one
    that a stage rule leaves out stays stalled (#10771)."""
    clock = AgesClock()
    store = InMemoryRoadmapStore(clock=clock)

    def ready(priority: str, title: str) -> int:
        number = store.seed_issue(
            title, labels=("type/bug", "effort/low"), fields={ItemField.PRIORITY: priority}
        )
        _write_field(store, number, ItemField.STATUS, "Ready")
        return number

    throttled = ready("P2-Medium", "fix(roadmap): the job drops a label")
    failed = ready("P2-Medium", "wip(roadmap): the job drops a label")
    clock.at(3600 * 30)
    for index in range(3):
        ready("P0-Critical", f"fix(roadmap): a higher item {index}")

    _, _, phases, _ = get_item_age_metrics(store, STAGE_REPO, clock, source=stage_repo.clone)
    listed = stalled_items(store, STAGE_REPO, clock, source=stage_repo.clone)

    assert _phase_metric(phases, "ready") == ItemPhaseMetric(
        phase="ready", count=5, stalled_count=1, parked_count=0
    )
    assert [entry.item.number for entry in listed] == [failed]
    assert throttled not in [entry.item.number for entry in listed]


def test_a_planned_feature_item_is_parked_and_not_stalled(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """With bug-only row filters, a Planned feature older than the stall limit is parked, not
    stalled: the implement row takes only bug items (#9202, #11153)."""
    _set_row_filters(monkeypatch)
    clock = AgesClock()
    store = InMemoryRoadmapStore(clock=clock)
    number = _seeded_typed_item(store, "type/feature")
    _write_field(store, number, ItemField.STATUS, "Planned")
    clock.at(3600 * 30)

    _, _, phases, _ = get_item_age_metrics(store, REPO, clock)

    assert _phase_metric(phases, "planned") == ItemPhaseMetric(
        phase="planned", count=1, stalled_count=0, parked_count=1
    )


def _seeded_effort_item(store: InMemoryRoadmapStore, *labels: str) -> int:
    """A `type/bug` Item with the extra `labels` (an `effort/*` label, or none)."""
    return store.seed_issue(
        "a bug", labels=("type/bug", *labels), fields={ItemField.PRIORITY: "P2-Medium"}
    )


@pytest.mark.parametrize("labels", [("effort/high",), ()], ids=["high effort", "no effort"])
def test_a_planned_bug_outside_the_implement_effort_set_is_parked_and_not_stalled(
    monkeypatch: pytest.MonkeyPatch, labels: tuple[str, ...]
) -> None:
    """With bug-only row filters and the effort set `low,medium`, a Planned bug of high effort or
    with no effort label is parked, not stalled: the implement row runs one pass for each effort
    of the set and takes neither (#10047)."""
    _set_row_filters(monkeypatch)
    monkeypatch.setenv("DEVOPS_CLI_ROADMAP_IMPLEMENT_EFFORT", "low,medium")
    clock = AgesClock()
    store = InMemoryRoadmapStore(clock=clock)
    number = _seeded_effort_item(store, *labels)
    _write_field(store, number, ItemField.STATUS, "Planned")
    clock.at(3600 * 30)

    _, _, phases, _ = get_item_age_metrics(store, REPO, clock)

    assert _phase_metric(phases, "planned") == ItemPhaseMetric(
        phase="planned", count=1, stalled_count=0, parked_count=1
    )


@pytest.mark.parametrize("effort", ["effort/low", "effort/medium"])
def test_a_planned_bug_inside_the_implement_effort_set_stays_stalled(
    monkeypatch: pytest.MonkeyPatch, effort: str
) -> None:
    """With bug-only row filters and the effort set `low,medium`, a Planned bug of low or medium
    effort is not parked: the implement row takes it, so a stall of it counts (#10047)."""
    _set_row_filters(monkeypatch)
    monkeypatch.setenv("DEVOPS_CLI_ROADMAP_IMPLEMENT_EFFORT", "low,medium")
    clock = AgesClock()
    store = InMemoryRoadmapStore(clock=clock)
    number = _seeded_effort_item(store, effort)
    _write_field(store, number, ItemField.STATUS, "Planned")
    clock.at(3600 * 30)

    _, _, phases, _ = get_item_age_metrics(store, REPO, clock)

    assert _phase_metric(phases, "planned") == ItemPhaseMetric(
        phase="planned", count=1, stalled_count=1, parked_count=0
    )


def test_a_ready_bug_of_high_effort_stays_stalled(monkeypatch: pytest.MonkeyPatch) -> None:
    """With bug-only row filters and the effort set `low,medium`, a Ready bug of high effort is
    not parked: the stage row has no effort set and takes it (#10047)."""
    _set_row_filters(monkeypatch)
    monkeypatch.setenv("DEVOPS_CLI_ROADMAP_IMPLEMENT_EFFORT", "low,medium")
    clock = AgesClock()
    store = InMemoryRoadmapStore(clock=clock)
    number = _seeded_effort_item(store, "effort/high")
    _write_field(store, number, ItemField.STATUS, "Ready")
    clock.at(3600 * 30)

    _, _, phases, _ = get_item_age_metrics(store, REPO, clock)

    assert _phase_metric(phases, "ready") == ItemPhaseMetric(
        phase="ready", count=1, stalled_count=1, parked_count=0
    )


def test_the_parked_gauge_is_sent_for_a_parked_item_and_zero_once_when_the_phase_empties(
    otlp: FakeCollector,
    tmp_path: Path,
    git_fake: GitFake,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A parked Ready item sends the parked gauge 1 for its repo and phase, and 0 once when the
    phase empties (#9202)."""
    from devops_cli.telemetry.instruments import ROADMAP_PARKED_ITEMS

    _set_row_filters(monkeypatch)
    clock = AgesClock()
    store = InMemoryRoadmapStore(clock=clock)
    number = _seeded_typed_item(store, "type/feature")
    _write_field(store, number, ItemField.STATUS, "Ready")
    clock.at(3600 * 30)
    report1 = _collect(
        tmp_path, git_fake, monkeypatch, GitHubFake(REPO), store, clock, item_ages=True
    )
    emit_project_metrics_telemetry(report1)

    points1 = [
        p for attrs, p in otlp.points(ROADMAP_PARKED_ITEMS.name) if attrs.get("phase") == "ready"
    ]
    assert points1 == [1.0]

    _write_field(store, number, ItemField.STATUS, "Blocked")

    report2 = _collect(
        tmp_path, git_fake, monkeypatch, GitHubFake(REPO), store, clock, item_ages=True
    )
    emit_project_metrics_telemetry(report2)

    points2 = [
        p for attrs, p in otlp.points(ROADMAP_PARKED_ITEMS.name) if attrs.get("phase") == "ready"
    ]
    assert points2 == [1.0, 0.0]


def test_each_claimant_kind_gets_a_sample(otlp: FakeCollector) -> None:
    """#4579: a snapshot sends one claims sample for each claimant kind, and 0 for an empty one."""
    clock = AgesClock()
    store = InMemoryRoadmapStore(repo=REPO)
    number = _seeded_item(store)
    _write_field(store, number, ItemField.OWNER, "Service")

    _, _, _, claims = get_item_age_metrics(store, REPO, clock)
    report = ProjectMetricsReport(repo=REPO, generated_at="2026-11-17 00:00:00 UTC", claims=claims)

    emit_project_metrics_telemetry(report)

    points = {attrs["claimant"]: value for attrs, value in otlp.points("devops_cli_roadmap_claims")}

    assert points == {"service": 1.0, "agent": 0.0, "human": 0.0}


def test_no_claim_label_holds_an_issue_number_or_is_named_owner(otlp: FakeCollector) -> None:
    """#4579: each claims label name is repo or claimant, and no value is an issue number."""
    clock = AgesClock()
    store = InMemoryRoadmapStore(repo=REPO)
    number = _seeded_item(store)
    _write_field(store, number, ItemField.OWNER, "Agent")

    _, _, _, claims = get_item_age_metrics(store, REPO, clock)
    report = ProjectMetricsReport(repo=REPO, generated_at="2026-11-17 00:00:00 UTC", claims=claims)

    emit_project_metrics_telemetry(report)

    for attrs, _ in otlp.points("devops_cli_roadmap_claims"):
        assert set(attrs) == {"repo", "claimant"}
        assert all(not value.isdigit() for value in attrs.values())


def test_collect_project_metrics_report_skips_workflow_runs_and_milestones_when_false(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, git_fake: GitFake
) -> None:
    """`collect_project_metrics_report` skips `/actions/runs` and `/milestones` when their flags
    are False and reads both by default (#4747)."""
    root = tmp_path / "repo"
    root.mkdir(parents=True, exist_ok=True)
    git_fake.answer(["git", "tag"], ProcessAnswer(stdout=""))
    github = GitHubFake("example/test-repo")
    github.answer_children(monkeypatch)
    session = RunnerSession(github)

    skipped = collect_project_metrics_report(
        root=root,
        repo="example/test-repo",
        store=_roadmap_store(github),
        session=session,
        workflow_runs=False,
        milestones=False,
    )
    skipped_calls = [arg for args in github.calls for arg in args]

    github.calls.clear()
    default = collect_project_metrics_report(
        root=root,
        repo="example/test-repo",
        store=_roadmap_store(github),
        session=session,
    )
    default_calls = [arg for args in github.calls for arg in args]

    assert (skipped.workflow_runs, skipped.milestones) == ([], [])
    assert not any("actions/runs" in c or "milestones" in c for c in skipped_calls)
    assert any("actions/runs" in c for c in default_calls)
    assert any("milestones" in c for c in default_calls)
    assert default.repo == "example/test-repo"


def test_aging_items_counts_open_items_above_7d_p85_and_emits_gauge(
    otlp: FakeCollector,
) -> None:
    """With 20 completed issues in the last 7 days having lead times 1 h to 20 h (p85 = 17 h),
    an open item created 18 h ago counts as aging in its phase and an open item created 16 h ago
    does not. `_emit_item_phases` emits `devops_cli_roadmap_aging_items` by repo and phase and
    emits 0 once when a phase empties (#9702)."""
    from devops_cli.telemetry.instruments import ROADMAP_AGING_ITEMS

    clock = AgesClock()
    store = InMemoryRoadmapStore(clock=clock)
    now_offset = 3600 * 24 * 10  # Day 10
    now_dt = AGES_START + datetime.timedelta(seconds=now_offset)

    # Seed 20 completed issues closed 1 h before `now` with lead times 1 h..20 h.
    close_dt = now_dt - datetime.timedelta(hours=1)
    for hours in range(1, 21):
        clock.at(now_offset - 3600 * (hours + 1))
        store.seed_issue(
            f"completed {hours}h",
            state=GitHubState.CLOSED,
            state_reason="completed",
            fields={ItemField.PRIORITY: "P2-Medium"},
            closed_at=close_dt,
        )

    # Excluded from 7-day p85: a not_planned close and a close older than 7 days.
    clock.at(now_offset - 3600 * 101)
    store.seed_issue(
        "not planned 100h",
        state=GitHubState.CLOSED,
        state_reason="not_planned",
        fields={ItemField.PRIORITY: "P2-Medium"},
        closed_at=close_dt,
    )
    clock.at(now_offset - 3600 * (24 * 9))
    store.seed_issue(
        "old completed",
        state=GitHubState.CLOSED,
        state_reason="completed",
        fields={ItemField.PRIORITY: "P2-Medium"},
        closed_at=now_dt - datetime.timedelta(days=8),
    )

    # Open item created 18 h ago in Ready (> 17 h -> aging).
    clock.at(now_offset - 3600 * 18)
    aging_num = _seeded_item(store, "aging ready item")
    _write_field(store, aging_num, ItemField.STATUS, "Ready")

    # Open item created 16 h ago in New (<= 17 h -> not aging).
    clock.at(now_offset - 3600 * 16)
    fresh_num = _seeded_item(store, "fresh new item")
    _write_field(store, fresh_num, ItemField.STATUS, "New")

    clock.at(now_offset)
    _, _, phases, _ = get_item_age_metrics(store, REPO, clock)
    aging_by_phase = {metric.phase: metric.aging_count for metric in phases}
    assert aging_by_phase["ready"] == 1
    assert aging_by_phase["new"] == 0

    report1 = ProjectMetricsReport(
        repo=REPO,
        generated_at="2026-11-17 00:00:00 UTC",
        item_phases=phases,
    )
    emit_project_metrics_telemetry(report1)

    ready_pts = [
        p
        for attrs, p in otlp.points(ROADMAP_AGING_ITEMS.name)
        if attrs == {"repo": REPO, "phase": "ready"}
    ]
    new_pts = [
        p
        for attrs, p in otlp.points(ROADMAP_AGING_ITEMS.name)
        if attrs == {"repo": REPO, "phase": "new"}
    ]
    assert (ready_pts, new_pts) == ([1.0], [0.0])

    # Move the ready item to New so the ready phase empties -> emits 0 once for ready.
    _write_field(store, aging_num, ItemField.STATUS, "New")
    _, _, phases2, _ = get_item_age_metrics(store, REPO, clock)
    report2 = ProjectMetricsReport(
        repo=REPO,
        generated_at="2026-11-17 00:01:00 UTC",
        item_phases=phases2,
    )
    emit_project_metrics_telemetry(report2)

    ready_pts_after = [
        p
        for attrs, p in otlp.points(ROADMAP_AGING_ITEMS.name)
        if attrs == {"repo": REPO, "phase": "ready"}
    ]
    new_pts_after = [
        p
        for attrs, p in otlp.points(ROADMAP_AGING_ITEMS.name)
        if attrs == {"repo": REPO, "phase": "new"}
    ]
    assert (ready_pts_after, new_pts_after) == ([1.0, 0.0], [0.0, 1.0])


def test_aging_items_omits_gauge_when_no_completed_issue_in_last_7_days(
    otlp: FakeCollector,
) -> None:
    """When the last 7 days hold no completed issue, `get_item_age_metrics` sets `aging_count` to
    None and `_emit_item_phases` emits no `devops_cli_roadmap_aging_items` series (#9702)."""
    from devops_cli.telemetry.instruments import ROADMAP_AGING_ITEMS

    clock = AgesClock()
    store = InMemoryRoadmapStore(clock=clock)
    now_offset = 3600 * 24 * 10
    now_dt = AGES_START + datetime.timedelta(seconds=now_offset)

    clock.at(now_offset - 3600 * 24 * 9)
    store.seed_issue(
        "old completed",
        state=GitHubState.CLOSED,
        state_reason="completed",
        fields={ItemField.PRIORITY: "P2-Medium"},
        closed_at=now_dt - datetime.timedelta(days=8),
    )
    clock.at(now_offset - 3600 * 20)
    open_num = _seeded_item(store, "open ready")
    _write_field(store, open_num, ItemField.STATUS, "Ready")

    clock.at(now_offset)
    _, _, phases, _ = get_item_age_metrics(store, REPO, clock)
    assert phases
    assert all(metric.aging_count is None for metric in phases)

    report = ProjectMetricsReport(
        repo=REPO,
        generated_at="2026-11-17 00:00:00 UTC",
        item_phases=phases,
    )
    emit_project_metrics_telemetry(report)
    assert otlp.points(ROADMAP_AGING_ITEMS.name) == []


def test_the_stalled_list_names_the_items_that_the_metric_counts(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """One stalled bug, one parked feature and one fresh bug: the list holds the stalled bug only,
    and its count is the stalled count of the metric (#10590)."""
    _set_row_filters(monkeypatch)
    clock = AgesClock()
    store = InMemoryRoadmapStore(clock=clock)
    stalled = _seeded_typed_item(store, "type/bug")
    parked = _seeded_typed_item(store, "type/feature")
    _write_field(store, stalled, ItemField.STATUS, "Ready")
    _write_field(store, parked, ItemField.STATUS, "Ready")
    clock.at(3600 * 30)
    fresh = _seeded_typed_item(store, "type/bug")
    _write_field(store, fresh, ItemField.STATUS, "Ready")

    listed = stalled_items(store, REPO, clock)
    _, _, phases, _ = get_item_age_metrics(store, REPO, clock)

    assert [entry.item.number for entry in listed] == [stalled]
    assert listed[0].phase == "ready"
    assert listed[0].selected_by == ("stage",)
    assert len(listed) == _phase_metric(phases, "ready").stalled_count
