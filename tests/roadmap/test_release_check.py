"""Tests of the live check of a release: which release is due, how a check reads its answer, and
the texts that it writes (#12179)."""

from __future__ import annotations

import re
from datetime import UTC, datetime, timedelta
from typing import Any, Final

import pytest

from devops_cli.models.prometheus import PrometheusSeries
from devops_cli.prometheus.promql import validate_promql
from devops_cli.roadmap.release_check import (
    CheckOutcome,
    CheckResult,
    CheckSource,
    LiveRelease,
    due_release,
    live_checks,
    outcome_of,
    verdict,
    with_pass_line,
)
from devops_cli.telemetry.instruments import sent_series

_LIVE: Final[datetime] = datetime(2026, 12, 30, 12, 0, tzinfo=UTC)
_RELEASE: Final[LiveRelease] = LiveRelease(tag="v1.2.3", live_at=_LIVE)
_TAGS: Final[list[dict[str, Any]]] = [
    {"name": "v1.2.4", "commit": {"sha": "b" * 40}},
    {"name": "v1.2.3", "commit": {"sha": "a" * 40}},
]


def _deployment(letter: str, minutes: int) -> dict[str, Any]:
    """A deployment of the commit `letter`, `minutes` after the release went live."""
    return {"sha": letter * 40, "created_at": (_LIVE + timedelta(minutes=minutes)).isoformat()}


def _outcome(name: str, *series: PrometheusSeries, limit: int | None = 10) -> CheckOutcome:
    """The outcome of the check `name` for the answer `series`."""
    checks = live_checks(_RELEASE, ["octocat/Hello-World"], max_error_lines=limit)
    check = next(check for check in checks if check.name == name)
    return outcome_of(check, series)


@pytest.mark.parametrize(
    ("minutes", "found"),
    [(29, None), (30, "v1.2.3"), (90, "v1.2.3"), (91, None)],
    ids=["window-open", "window-ended", "last-due-minute", "no-longer-due"],
)
def test_a_release_is_due_from_the_end_of_its_window(minutes: int, found: str | None) -> None:
    """A release is due for 60 minutes after its window of 30 minutes, so an old release gets no
    late result (#12179)."""
    release = due_release([_deployment("a", 0)], _TAGS, now=_LIVE + timedelta(minutes=minutes))

    assert (release and release.tag) == found


def test_a_newer_release_within_the_window_replaces_it() -> None:
    """A release that a newer one replaces after 20 minutes has no full window, so it reads as
    replaced (#12179)."""
    deployments = [_deployment("b", 20), _deployment("a", 0)]

    release = due_release(deployments, _TAGS, now=_LIVE + timedelta(minutes=35))

    assert release is not None
    assert (release.tag, release.replaced) == ("v1.2.3", True)


def test_a_second_deployment_of_the_same_commit_starts_no_new_window() -> None:
    """A sync of a changed setting writes a second deployment of the same commit. The window still
    starts at the first one, and the release replaces nothing (#12179)."""
    deployments = [_deployment("a", 20), _deployment("a", 0)]

    release = due_release(deployments, _TAGS, now=_LIVE + timedelta(minutes=31))

    assert release == _RELEASE


def test_a_commit_with_no_tag_gives_no_release() -> None:
    """A deployment whose commit has no release tag gets no result (#12179)."""
    assert due_release([_deployment("c", 0)], _TAGS, now=_LIVE + timedelta(minutes=31)) is None


@pytest.mark.parametrize(
    ("name", "value", "result"),
    [
        ("Images of the release", "1", CheckResult.PASSED),
        ("Images of the release", "0.5", CheckResult.FAILED),
        ("Restarts", "0", CheckResult.PASSED),
        ("Restarts", "2", CheckResult.FAILED),
        ("Service metrics endpoint", "0", CheckResult.FAILED),
        ("Logs of the Service", "0", CheckResult.FAILED),
        ("Error lines", "10", CheckResult.PASSED),
        ("Error lines", "11", CheckResult.FAILED),
        ("Error lines", "NaN", CheckResult.NO_DATA),
    ],
)
def test_a_check_compares_its_value(name: str, value: str, result: CheckResult) -> None:
    """Each check with one value passes at its limit and fails past it, and a value that is no
    number is no data (#12179)."""
    assert _outcome(name, PrometheusSeries(value=value)).result is result


def test_no_limit_of_error_lines_judges_nothing() -> None:
    """With no `max_error_lines`, the check gives the count and does not pass (#12179)."""
    outcome = _outcome("Error lines", PrometheusSeries(value="3"), limit=None)

    assert outcome.result is CheckResult.NO_DATA
    assert outcome.detail.startswith("3 lines")


def test_an_absent_series_is_no_data() -> None:
    """A metric that is absent never reads as a pass (#12179)."""
    outcome = _outcome("Metrics of the new version")

    assert outcome.result is CheckResult.NO_DATA


def _metrics_check_query() -> str:
    """The query of the check "Metrics of the new version"."""
    checks = live_checks(_RELEASE, ["octocat/Hello-World"], max_error_lines=10)
    return next(check.query for check in checks if check.name == "Metrics of the new version")


def test_the_metrics_check_reads_a_service_metric() -> None:
    """The query names a metric that the Service sends on its `/metrics` route. A name that the
    registry does not hold, such as `target_info`, fails this test (#12417)."""
    names = set(re.findall(r"\bdevops_cli_[a-z0-9_]+\b", _metrics_check_query()))

    assert names
    assert names <= sent_series()


def test_the_metrics_check_matches_the_image_spec_of_the_release() -> None:
    """The query takes the release from `image_spec` of `kube_pod_container_info`, joins it on
    `namespace`, `pod` and `container`, and holds no `service_version` (#12417)."""
    query = _metrics_check_query()
    pinned = rf'image_spec=~".+:{re.escape(_RELEASE.tag)}(@.+)?"'.replace("\\", "\\\\")

    assert pinned in query
    assert "kube_pod_container_info" in query
    assert "on (namespace, pod, container) group_left ()" in query
    assert "max by (namespace, pod, container) (last_over_time(kube_pod_container_info" in query
    assert "service_version" not in query


def test_each_prometheus_check_is_valid_promql() -> None:
    """Each PromQL check of the live release parses (#12417). An unclosed `count(` fails here."""
    checks = live_checks(_RELEASE, ["octocat/Hello-World"], max_error_lines=10)
    queries = {
        check.name: check.query for check in checks if check.source is CheckSource.PROMETHEUS
    }

    assert queries
    for name, query in queries.items():
        result = validate_promql(query)
        assert result.valid, f"{name}: {result.errors}"


@pytest.mark.parametrize(
    ("minutes", "result"),
    [(-1, CheckResult.FAILED), (12, CheckResult.PASSED)],
    ids=["sweep-before-the-release", "sweep-after-the-release"],
)
def test_a_sweep_counts_only_after_the_release(minutes: int, result: CheckResult) -> None:
    """The last sweep of a repository counts only when it ended after the release went live. The
    label holds the casefolded name of the repository (#12179)."""
    ended = str((_LIVE + timedelta(minutes=minutes)).timestamp())
    series = PrometheusSeries(labels={"repo": "octocat/hello-world"}, value=ended)

    assert _outcome("Scheduled sweeps", series).result is result


@pytest.mark.parametrize(
    ("names", "result"),
    [
        (["Watchdog"], CheckResult.PASSED),
        (["Watchdog", "RoadmapSweepStalled"], CheckResult.FAILED),
        (["RoadmapSweepStalled"], CheckResult.NO_DATA),
    ],
    ids=["no-new-alert", "new-alert", "no-watchdog"],
)
def test_a_new_alert_fails_the_check(names: list[str], result: CheckResult) -> None:
    """A new alert fails the check. Without the `Watchdog`, Prometheus evaluates no rule, so the
    answer is no data (#12179)."""
    series = [PrometheusSeries(labels={"alertname": name}, value="1") for name in names]

    assert _outcome("New alerts", *series).result is result


@pytest.mark.parametrize(
    ("results", "expected"),
    [
        ([CheckResult.PASSED, CheckResult.PASSED], CheckResult.PASSED),
        ([CheckResult.PASSED, CheckResult.NO_DATA], CheckResult.NO_DATA),
        ([CheckResult.NO_DATA, CheckResult.FAILED], CheckResult.FAILED),
        ([], CheckResult.NO_DATA),
    ],
    ids=["all-pass", "one-with-no-data", "one-failed", "no-check"],
)
def test_the_release_passes_only_when_each_check_passes(
    results: list[CheckResult], expected: CheckResult
) -> None:
    """One check with no data keeps a release from a pass, and a failed check goes before it
    (#12179)."""
    outcomes = [CheckOutcome(str(index), result, "") for index, result in enumerate(results)]

    assert verdict(outcomes) is expected


def test_the_pass_line_is_added_once() -> None:
    """The line goes to the end of the release body, with the end of the window, and a second run
    adds none (#12179). It does not start with the marker, because Markdown reads such a line as
    raw HTML."""
    body = with_pass_line("## Notes\n", _RELEASE)

    assert body is not None
    line = body.splitlines()[-1]
    assert body.startswith("## Notes\n\n**Live check passed:**")
    assert "(2026-12-30 12:30 UTC)" in line
    assert with_pass_line(body, _RELEASE) is None
