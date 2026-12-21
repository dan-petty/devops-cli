"""The label sets of the Service counters exist at zero from the start (#3495).

A labelled counter has no series until its first count, and `increase()` loses that first count,
so each pod of the Service starts each bounded label set at zero. The tests read the registry of
the process, as the `/metrics` scrape does, and start no thread.
"""

from __future__ import annotations

from datetime import UTC, datetime

from devops_cli.config.constants import (
    CONST_BRANCH_TYPES,
    CONST_ROADMAP_WEBHOOK_EVENTS,
    CONST_SERVICE_EVENT_OTHER,
    CONST_SERVICE_METRIC_BUDGET_HOLDS,
    CONST_SERVICE_METRIC_IMPLEMENT_FAILURES,
    CONST_SERVICE_METRIC_IMPLEMENT_JOBS,
    CONST_SERVICE_METRIC_IMPLEMENT_REPAIR_ROUNDS,
    CONST_SERVICE_METRIC_IMPLEMENT_TOKENS,
    CONST_SERVICE_METRIC_JOB_SECONDS,
    CONST_SERVICE_METRIC_JOBS,
    CONST_SERVICE_METRIC_ROUND_FAILURES,
    CONST_SERVICE_METRIC_TRIGGERS,
    CONST_SERVICE_METRIC_WEBHOOK_DELIVERIES,
    CONST_SERVICE_OUTCOME_ACCEPTED,
    CONST_SERVICE_OUTCOME_IGNORED,
    CONST_SERVICE_OUTCOME_NO_SUBSCRIBER,
    CONST_SERVICE_OUTCOME_REJECTED,
    CONST_SERVICE_OUTCOME_SELF,
    CONST_SERVICE_SOURCE_POLL,
    CONST_SERVICE_SOURCE_WEBHOOK,
)
from devops_cli.config.settings import GitHubAppConfig, ServiceConfig
from devops_cli.github.repo_ref import RepoRef
from devops_cli.roadmap.failure import FailureClass
from devops_cli.roadmap.run import service_lanes
from devops_cli.roadmap.stage.stage_size import SIZE_BUCKETS
from devops_cli.server.routes.webhooks import create_webhook_router
from devops_cli.server.service import RepoWorker, ServiceManager, TriggerBatch
from devops_cli.telemetry.metrics import GLOBAL_METRICS

REPOS = ["example/app", "example/tools"]


def _manager(repos: list[str], lanes: dict[str, list[str]] | None = None) -> ServiceManager:
    """A Service manager with two lanes of dummy jobs, which starts no thread, and the setting
    `service.lanes` at `lanes`. The registry of the process starts empty, so a series that another
    test counted is not read here."""
    GLOBAL_METRICS.reset()
    config = ServiceConfig(
        repos=repos, github_app=GitHubAppConfig(slug="test-bot"), lanes=lanes or {}
    )
    now = datetime(2026, 11, 5, 12, 0, 0, tzinfo=UTC)
    return ServiceManager(
        config=config,
        webhook_secret="",
        jobs={"status": lambda _batch: None, "model": lambda _batch: None},
        clock=lambda: now,
        sleep_func=lambda _seconds: _noop(),
    )


async def _noop() -> None:
    """A sleep that returns at once: the manager's tick loop never runs in these tests."""


def _series(name: str) -> dict[frozenset[tuple[str, str]], float]:
    """Each sample of the counter `name` in the registry, keyed by its label set."""
    return {
        frozenset(sample.labels.items()): sample.value
        for family in GLOBAL_METRICS.registry.collect()
        for sample in family.samples
        if sample.name == name
    }


def _label_values(name: str, label: str) -> set[str]:
    """Every value of the label `label` of the counter `name` in the registry."""
    return {value for labels in _series(name) for key, value in labels if key == label}


def test_no_service_series_carries_an_item_branch_or_worktree_label() -> None:
    """The Job panels of the Service dashboard read the item, branch and worktree of a Job from the
    kube-state-metrics series. A Service series with such a label would have one value for each
    item or branch, which is an unbounded set (#4621)."""
    _manager(REPOS)

    samples = [sample for family in GLOBAL_METRICS.registry.collect() for sample in family.samples]
    unbounded = {"item", "branch", "worktree"}
    assert (
        any(sample.name == CONST_SERVICE_METRIC_JOBS for sample in samples),
        sorted({key for sample in samples for key in sample.labels} & unbounded),
    ) == (True, [])


def test_each_failure_class_exists_at_zero_for_each_repository() -> None:
    _manager(REPOS)

    series = _series(CONST_SERVICE_METRIC_IMPLEMENT_FAILURES)
    expected = {
        frozenset({("class", klass.value), ("repo", repo)}): 0.0
        for klass in FailureClass
        for repo in REPOS
    }

    assert series == expected


def test_round_failures_counter_exists_at_zero_for_each_repository_and_lane() -> None:
    """Each repository and each lane of the Service has a round failure series at 0, so the first
    failed round of a pod is counted by `increase()` (#3666)."""
    _manager(REPOS)

    series = _series(CONST_SERVICE_METRIC_ROUND_FAILURES)
    expected = {
        frozenset({("repo", repo), ("lane", lane)}): 0.0
        for repo in REPOS
        for lane in service_lanes()
    }

    assert {key: series.get(key) for key in expected} == expected


def test_implement_jobs_counter_exists_at_zero_for_each_item_class_and_result() -> None:
    _manager(REPOS)

    series = _series(CONST_SERVICE_METRIC_IMPLEMENT_JOBS)
    results = ("succeeded", "failed", "gone")
    expected = {
        frozenset(
            {
                ("repo", repo),
                ("item_class", item_class),
                ("size_bucket", size_bucket),
                ("result", result),
            }
        ): 0.0
        for repo in REPOS
        for item_class in CONST_BRANCH_TYPES
        for size_bucket in SIZE_BUCKETS
        for result in results
    }

    assert {key: series.get(key) for key in expected} == expected


def test_implement_repair_rounds_and_tokens_counters_exist_at_zero_for_each_item_class() -> None:
    _manager(REPOS)

    repair_series = _series(CONST_SERVICE_METRIC_IMPLEMENT_REPAIR_ROUNDS)
    token_series = _series(CONST_SERVICE_METRIC_IMPLEMENT_TOKENS)
    expected = {
        frozenset({("repo", repo), ("item_class", item_class)}): 0.0
        for repo in REPOS
        for item_class in CONST_BRANCH_TYPES
    }

    assert {key: repair_series.get(key) for key in expected} == expected
    assert {key: token_series.get(key) for key in expected} == expected


def test_repo_label_holds_only_service_repos() -> None:
    _manager(REPOS)

    assert _label_values(CONST_SERVICE_METRIC_IMPLEMENT_FAILURES, "repo") == set(REPOS)


def test_repo_label_of_a_configured_repository_is_its_casefolded_key() -> None:
    _manager(["Example-Org/Repo1"])

    assert _label_values(CONST_SERVICE_METRIC_IMPLEMENT_FAILURES, "repo") == {"example-org/repo1"}


def test_a_worker_of_a_repository_outside_service_repos_counts_under_other() -> None:
    """A round of a repository that `service.repos` does not hold counts under `other`, and a
    round of a configured repository counts under its key (#4576)."""
    GLOBAL_METRICS.reset()
    now = datetime(2026, 11, 5, 12, 0, 0, tzinfo=UTC)
    configured = [RepoRef("example/app")]
    for repo in ("Example/App", "example/outside"):
        worker = RepoWorker(
            repo=repo,
            lane="status",
            job_func=lambda _batch: None,
            clock=lambda: now,
            configured=configured,
        )
        worker._execute_batch(
            TriggerBatch(repo=repo, counts={("poll", "", ""): 1}, first_at=now, last_at=now)
        )

    assert _label_values(CONST_SERVICE_METRIC_JOB_SECONDS, "repo") == {"example/app", "other"}


# The label sets of one row: an error has the class of its exception, which is one of the classes
# that `CLASS_BY_EXCEPTION` gives but `plan_defect`, and any other end has none (#10640).
_JOB_SERIES = {
    ("success", "ok", "none"),
    ("success", "warning", "none"),
    ("stopped", "handled_error", "none"),
    ("held", "handled_error", "none"),
    ("error", "unhandled_error", "ci_infra"),
    *(
        ("error", "handled_error", klass)
        for klass in (
            "head_moved",
            "parser",
            "spend_limit",
            "limit_reached",
            "output_cap",
            "provider",
            "network",
            "ci_infra",
        )
    ),
}


def test_jobs_total_carries_row_label() -> None:
    _manager(REPOS)

    label_sets = [dict(key) for key in _series(CONST_SERVICE_METRIC_JOBS)]

    assert all(
        set(labels) == {"repo", "lane", "row", "result", "severity", "class"}
        for labels in label_sets
    )
    seeded = {(labels["result"], labels["severity"], labels["class"]) for labels in label_sets}
    assert seeded == _JOB_SERIES
    assert {
        "repo": "example/app",
        "lane": "metrics",
        "row": "metrics",
        "result": "success",
        "severity": "ok",
        "class": "none",
    } in label_sets


def test_jobs_total_exists_at_zero_under_the_lane_that_the_setting_gives_a_row() -> None:
    """Test first for #5553: by default the series of a row has the lane of the row's name. With
    `service.lanes` `{model: [stage, refine]}`, the series of `refine` has the lane `model`."""
    _manager(REPOS)
    default = {
        (labels["lane"], labels["row"]) for labels in map(dict, _series(CONST_SERVICE_METRIC_JOBS))
    }
    _manager(REPOS, {"model": ["stage", "refine"]})
    grouped = {
        (labels["lane"], labels["row"]) for labels in map(dict, _series(CONST_SERVICE_METRIC_JOBS))
    }

    assert (
        ("refine", "refine") in default,
        ("model", "refine") in grouped,
        ("refine", "refine") in grouped,
        ("retitle", "intake") in grouped,
    ) == (True, True, False, True)


def test_jobs_total_exists_at_zero_for_each_result_of_a_row() -> None:
    _manager(REPOS)

    series = _series(CONST_SERVICE_METRIC_JOBS)
    expected = {
        frozenset(
            {
                ("repo", "example/app"),
                ("lane", "metrics"),
                ("row", "metrics"),
                ("result", result),
                ("severity", severity),
                ("class", klass),
            }
        )
        for result, severity, klass in _JOB_SERIES
    }

    assert {key: series.get(key) for key in expected} == dict.fromkeys(expected, 0.0)


def test_webhook_counter_exists_at_zero_for_each_declared_event_and_outcome() -> None:
    create_webhook_router(_manager(REPOS))

    series = _series(CONST_SERVICE_METRIC_WEBHOOK_DELIVERIES)
    outcomes = (
        CONST_SERVICE_OUTCOME_ACCEPTED,
        CONST_SERVICE_OUTCOME_IGNORED,
        CONST_SERVICE_OUTCOME_REJECTED,
        CONST_SERVICE_OUTCOME_NO_SUBSCRIBER,
        CONST_SERVICE_OUTCOME_SELF,
    )
    expected = {
        frozenset({("provider", "github"), ("event", event), ("outcome", outcome)})
        for event in (*CONST_ROADMAP_WEBHOOK_EVENTS, CONST_SERVICE_EVENT_OTHER)
        for outcome in outcomes
    }

    assert {key: series.get(key) for key in expected} == dict.fromkeys(expected, 0.0)


def test_trigger_counter_exists_at_zero_for_each_repository_and_source() -> None:
    _manager(REPOS)

    series = _series(CONST_SERVICE_METRIC_TRIGGERS)
    expected = {
        frozenset({("repo", repo), ("source", source)})
        for repo in REPOS
        for source in (CONST_SERVICE_SOURCE_WEBHOOK, CONST_SERVICE_SOURCE_POLL)
    }

    assert {key: series.get(key) for key in expected} == dict.fromkeys(expected, 0.0)


def test_budget_hold_counter_exists_at_zero() -> None:
    """The hold counter has no label, and it has no series until its first count without a
    prime, so its first hold does not show in `increase()`."""
    _manager(REPOS)

    assert _series(CONST_SERVICE_METRIC_BUDGET_HOLDS) == {frozenset(): 0.0}
