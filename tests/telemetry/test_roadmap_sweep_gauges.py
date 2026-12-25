"""The two gauges that a scheduled sweep pod sends over OTLP, which `RoadmapSweepStalled` reads: the
time of the last complete sweep of each repository, and the time that the maintenance pause last
stopped a scheduled run (#11120).

Prometheus does not scrape a sweep pod, so a value that the pod writes only to the registry of the
Service's `/metrics` is lost. The collector is the fake of the OTLP fixture, and a gauge point is
read as (attributes, value).
"""

from __future__ import annotations

import signal
from collections.abc import Callable, Iterator
from datetime import UTC, datetime, timedelta
from typing import Any
from unittest.mock import MagicMock

import pytest
import yaml

from devops_cli.prometheus.promql import selectors
from devops_cli.roadmap import pause as pause_mod
from devops_cli.roadmap.attempt_kill import AttemptKilled
from devops_cli.roadmap.sweep import run_sweep_for_repo
from devops_cli.telemetry.instruments import INSTRUMENTS, InstrumentKind
from tests.support.fakes.otlp import FakeCollector
from tests.support.paths import REPO_ROOT

LAST_SUCCESS = "devops_cli_roadmap_sweep_last_success_timestamp_seconds"
LAST_PAUSED = "devops_cli_roadmap_run_last_paused_timestamp_seconds"
RULES = REPO_ROOT / "k8s" / "devops" / "monitoring" / "prometheus-rules-values.yaml"


def _valkey(*, free: bool = True) -> MagicMock:
    """A Valkey client whose sweep lock is free, or is held by another sweep."""
    client = MagicMock()
    client.lock.return_value.acquire.return_value = free
    return client


@pytest.fixture
def sigterm_ignored() -> Iterator[None]:
    """A Python handler of SIGTERM in place, so the process goes on after the export."""
    previous = signal.signal(signal.SIGTERM, lambda _signum, _frame: None)
    yield
    signal.signal(signal.SIGTERM, previous)


def test_a_complete_sweep_sends_its_time_under_the_whole_repository_name(
    otlp: FakeCollector,
) -> None:
    """A complete sweep sends one point with the Unix time and the label `repo`, in the lower case
    form that the Service uses for its own series, and with the unit `s`."""
    before = datetime.now(UTC).timestamp()

    run_sweep_for_repo("Example/App", client=_valkey(), due_names=("watch",))

    ((attributes, value),) = otlp.points(LAST_SUCCESS)
    units = [metric["unit"] for metric in otlp.metrics if metric["name"] == LAST_SUCCESS]
    assert (attributes, units) == ({"repo": "example/app"}, ["s"])
    assert before <= value <= datetime.now(UTC).timestamp()


def test_a_sweep_that_another_sweep_holds_or_that_fails_sends_no_time(
    otlp: FakeCollector,
) -> None:
    """A sweep that finds the lock held, and a sweep with a failed row, are not complete. Only the
    complete sweep between them sends a point."""

    def fail(_name: str) -> None:
        raise RuntimeError("step failed")

    run_sweep_for_repo("example/held", client=_valkey(free=False), due_names=("watch",))
    run_sweep_for_repo("example/app", client=_valkey(), due_names=("watch",))
    broken = run_sweep_for_repo(
        "example/broken", client=_valkey(), due_names=("watch",), step_runner=fail
    )

    assert broken.failed == ("row watch of example/broken",)
    sent = [attributes for attributes, _value in otlp.points(LAST_SUCCESS)]
    assert sent == [{"repo": "example/app"}]


@pytest.mark.usefixtures("sigterm_ignored")
def test_the_deadline_in_a_later_repository_keeps_the_time_of_the_earlier_one(
    otlp: FakeCollector,
) -> None:
    """The deadline of the Workflow sends SIGTERM while the pod sweeps its second repository. The
    stop raises `AttemptKilled` and ends the sweep. The fixture keeps a Python handler of SIGTERM
    in place, so a missing handler fails the test and does not end the test worker."""

    def stop(_name: str) -> None:
        signal.raise_signal(signal.SIGTERM)

    run_sweep_for_repo("example/first", client=_valkey(), due_names=("watch",))
    with pytest.raises(AttemptKilled) as killed:
        run_sweep_for_repo(
            "example/second", client=_valkey(), due_names=("watch",), step_runner=stop
        )

    assert killed.value.exit_status == 143
    assert [attributes for attributes, _value in otlp.points(LAST_SUCCESS)] == [
        {"repo": "example/first"}
    ]


@pytest.mark.usefixtures("keyring_store", "roadmap_state_valkey", "shared_valkey")
def test_a_paused_sweep_sends_the_time_of_the_pause_and_no_success(
    cli: Callable[..., Any], otlp: FakeCollector
) -> None:
    """A scheduled sweep that the maintenance pause stops sends the time of that stop, so the alert
    can tell a pause from a stalled sweep."""
    now = datetime.now(UTC)
    until = (now + timedelta(hours=1)).strftime("%Y-%m-%dT%H:%M:%SZ")
    pause_mod.pause_service(until, now=now)

    res = cli("roadmap", "sweep", "--repo", "example/app", "--skip-if-paused")

    assert res.exit_code == 0, res.output
    ((attributes, value),) = otlp.points(LAST_PAUSED)
    assert (attributes, otlp.points(LAST_SUCCESS)) == ({}, [])
    assert now.timestamp() <= value <= datetime.now(UTC).timestamp()


def test_each_roadmap_series_of_the_stalled_alert_is_a_declared_gauge() -> None:
    """`RoadmapSweepStalled` reads its two roadmap series from the sweep pods, and a pod sends only
    the metrics of `INSTRUMENTS`."""
    groups = yaml.safe_load(RULES.read_text(encoding="utf-8"))["serverFiles"][
        "devops_cli_alerting_rules.yml"
    ]["groups"]
    (expression,) = (
        rule["expr"]
        for group in groups
        for rule in group["rules"]
        if rule.get("alert") == "RoadmapSweepStalled"
    )
    gauges = {
        instrument.name for instrument in INSTRUMENTS if instrument.kind is InstrumentKind.GAUGE
    }
    read = {
        selector.metric
        for selector in selectors(expression)
        if selector.metric.startswith("devops_cli_roadmap_")
    }

    assert (read, read - gauges) == ({LAST_SUCCESS, LAST_PAUSED}, set())
