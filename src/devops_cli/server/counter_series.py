"""The label sets of the Service counters that exist at zero from the start (#3495).

A labelled counter has no series until its first count, and `increase()` loses that first count.
So the Service creates each bounded label set at zero when it starts, before the first scrape of
its `/metrics`. A label set that a new pod counts later still starts at zero in that pod.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence

from devops_cli.config.constants import (
    CONST_BRANCH_TYPES,
    CONST_SERVICE_JOB_RESULT_ERROR,
    CONST_SERVICE_JOB_RESULT_HELD,
    CONST_SERVICE_JOB_RESULT_STOPPED,
    CONST_SERVICE_JOB_RESULT_SUCCESS,
    CONST_SERVICE_METRIC_BUDGET_HOLDS,
    CONST_SERVICE_METRIC_FIX_CHECKS_JOBS,
    CONST_SERVICE_METRIC_IDENTITY_REFUSED,
    CONST_SERVICE_METRIC_IMPLEMENT_FAILURES,
    CONST_SERVICE_METRIC_IMPLEMENT_JOBS,
    CONST_SERVICE_METRIC_IMPLEMENT_REPAIR_ROUNDS,
    CONST_SERVICE_METRIC_IMPLEMENT_TOKENS,
    CONST_SERVICE_METRIC_JOB_SECONDS,
    CONST_SERVICE_METRIC_JOBS,
    CONST_SERVICE_METRIC_ROUND_FAILURES,
    CONST_SERVICE_METRIC_STAGE_JOBS,
    CONST_SERVICE_METRIC_TRIGGERS,
    CONST_SERVICE_SOURCE_POLL,
    CONST_SERVICE_SOURCE_WEBHOOK,
)
from devops_cli.roadmap.failure import CLASS_BY_EXCEPTION, FailureClass
from devops_cli.roadmap.stage.stage_size import SIZE_BUCKETS
from devops_cli.roadmap.work_span import NO_FAILURE_CLASS
from devops_cli.telemetry.metrics import GLOBAL_METRICS
from devops_cli.telemetry.severity import SEVERITY_LABEL, Severity

_SERVICE_JOB_ERROR_CLASSES = tuple(
    dict.fromkeys(
        klass.value
        for _exception, klass in CLASS_BY_EXCEPTION
        if klass is not FailureClass.PLAN_DEFECT
    )
)
"""The classes of a job that ended in error: the classes of `CLASS_BY_EXCEPTION`, but `plan_defect`,
which only the stage job raises. A row has 13 label sets, so 9 repositories of 19 rows stay inside
the budget of 2,500 label sets of one counter (#10748, #10865). A class that is not seeded still counts, from its first
increment."""

_SERVICE_JOB_SERIES = (
    (CONST_SERVICE_JOB_RESULT_SUCCESS, Severity.OK, NO_FAILURE_CLASS),
    (CONST_SERVICE_JOB_RESULT_SUCCESS, Severity.WARNING, NO_FAILURE_CLASS),
    *(
        (CONST_SERVICE_JOB_RESULT_ERROR, Severity.HANDLED_ERROR, klass)
        for klass in _SERVICE_JOB_ERROR_CLASSES
    ),
    (CONST_SERVICE_JOB_RESULT_ERROR, Severity.UNHANDLED_ERROR, FailureClass.CI_INFRA.value),
    (CONST_SERVICE_JOB_RESULT_STOPPED, Severity.HANDLED_ERROR, NO_FAILURE_CLASS),
    (CONST_SERVICE_JOB_RESULT_HELD, Severity.HANDLED_ERROR, NO_FAILURE_CLASS),
)
"""The values of the labels `result`, `severity` and `class` of a job that ended, as the roadmap run
counts it: a stop and a hold are always handled errors, and an exception that is no
`DevOpsCLIError` is `ci_infra` (#10631, #10640)."""

_STAGE_JOB_SERIES = (
    ("created", "none"),
    ("existed", "none"),
    ("evicted", "none"),
    ("evicted", FailureClass.CI_INFRA.value),
    ("deadline", FailureClass.TIMEOUT.value),
    ("succeeded", "none"),
    *(("failed", klass.value) for klass in FailureClass),
)
"""The values of the labels `result` and `class` of the stage Jobs that the stage row counts
(#4559)."""

_FIX_CHECKS_JOB_ACTIONS = (
    "created",
    "queued",
    "existed",
    "resumed",
    "expired",
    "none",
    "error",
    "deadline",
    "round_error",
)
"""The values of the label `result` of the fix-checks Jobs that the watch row counts (#5027), with
the results of the step: what the row did with a Job (`expired` deletes a Job that waited too
long, #6018), `none` (a kill), `error` (exit 1) or `deadline` for an ended Job with no result
line, and `round_error` for a round that a Kubernetes or a configuration error stopped."""
_SERVICE_TRIGGER_SOURCES = (CONST_SERVICE_SOURCE_WEBHOOK, CONST_SERVICE_SOURCE_POLL)
"""The values of the label `source` of a trigger, as the Service enqueues it."""


def prime_service_counters(
    repos: Iterable[str],
    lanes: Mapping[str, Sequence[str]] | None = None,
    *,
    identity: str,
) -> None:
    """Create the bounded label sets of the Service counters at zero for the repositories
    `repos`: each failure class for each repository on the failure counter, each repository,
    lane, row and result on the job counter, each repository and lane on the job seconds, each
    repository and source on the trigger counter, each repository and lane on the round failure
    counter (#3666), the identity refusal counter for the App `identity` (#9153), and the one
    series of the budget holds, which has no label. The lanes are those that `lanes`, the setting
    `service.lanes`, gives (`service_lanes`, #5553)."""
    # The roadmap run imports the Service, so the row table is read when the counters are
    # primed, not when this module is imported (#4574).
    from devops_cli.roadmap.run import DEFAULT_DUE_TABLE
    from devops_cli.roadmap.stores.store import FixChecksResult

    lane_rows: tuple[tuple[str, tuple[str, ...]], ...] = (
        tuple((lane, tuple(rows)) for lane, rows in lanes.items())
        if lanes
        else tuple((row.name, (row.name,)) for row in DEFAULT_DUE_TABLE)
    )
    repo_names = list(repos)
    GLOBAL_METRICS.prime_counter(
        CONST_SERVICE_METRIC_IMPLEMENT_FAILURES,
        ({"class": klass.value, "repo": repo} for klass in FailureClass for repo in repo_names),
    )
    GLOBAL_METRICS.prime_counter(
        CONST_SERVICE_METRIC_IMPLEMENT_JOBS,
        # `evicted` is not primed: a fourth result would pass the budget of label sets (#10639).
        (
            {
                "repo": repo,
                "item_class": item_class,
                "size_bucket": size_bucket,
                "result": result,
            }
            for repo in repo_names
            for item_class in CONST_BRANCH_TYPES
            for size_bucket in SIZE_BUCKETS
            for result in ("succeeded", "failed", "stopped", "gone")
        ),
    )
    GLOBAL_METRICS.prime_counter(
        CONST_SERVICE_METRIC_IMPLEMENT_REPAIR_ROUNDS,
        (
            {"repo": repo, "item_class": item_class}
            for repo in repo_names
            for item_class in CONST_BRANCH_TYPES
        ),
    )
    GLOBAL_METRICS.prime_counter(
        CONST_SERVICE_METRIC_IMPLEMENT_TOKENS,
        (
            {"repo": repo, "item_class": item_class}
            for repo in repo_names
            for item_class in CONST_BRANCH_TYPES
        ),
    )
    GLOBAL_METRICS.prime_counter(
        CONST_SERVICE_METRIC_STAGE_JOBS,
        (
            {"repo": repo, "result": result, "class": klass}
            for repo in repo_names
            for result, klass in _STAGE_JOB_SERIES
        ),
    )
    GLOBAL_METRICS.prime_counter(
        CONST_SERVICE_METRIC_FIX_CHECKS_JOBS,
        (
            {"repo": repo, "result": result}
            for repo in repo_names
            for result in (*_FIX_CHECKS_JOB_ACTIONS, *FixChecksResult)
        ),
    )
    GLOBAL_METRICS.prime_counter(
        CONST_SERVICE_METRIC_JOBS,
        (
            {
                "repo": repo,
                "lane": lane,
                "row": row,
                "result": result,
                SEVERITY_LABEL: severity.value,
                "class": klass,
            }
            for lane, rows in lane_rows
            for row in rows
            for repo in repo_names
            for result, severity, klass in _SERVICE_JOB_SERIES
        ),
    )
    GLOBAL_METRICS.prime_counter(
        CONST_SERVICE_METRIC_JOB_SECONDS,
        ({"repo": repo, "lane": lane} for lane, _rows in lane_rows for repo in repo_names),
    )
    GLOBAL_METRICS.prime_counter(
        CONST_SERVICE_METRIC_ROUND_FAILURES,
        ({"repo": repo, "lane": lane} for lane, _rows in lane_rows for repo in repo_names),
    )
    GLOBAL_METRICS.prime_counter(
        CONST_SERVICE_METRIC_TRIGGERS,
        (
            {"repo": repo, "source": source}
            for repo in repo_names
            for source in _SERVICE_TRIGGER_SOURCES
        ),
    )
    GLOBAL_METRICS.prime_counter(CONST_SERVICE_METRIC_BUDGET_HOLDS, [{}])
    GLOBAL_METRICS.prime_counter(CONST_SERVICE_METRIC_IDENTITY_REFUSED, [{"identity": identity}])
