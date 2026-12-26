"""Consecutive failures tracking and state persistence across Service restarts (#3069).

The gauge `devops_cli_service_implement_consecutive_failures` holds how many stops in a row
have a given failure class for a repository. A stop increments the gauge, a stop of another class
or a delivered item resets the earlier gauge to 0, and a state record preserves values over restarts.
"""

from __future__ import annotations

import json
import logging
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from fakeredis import FakeServer

from devops_cli.config.constants import CONST_SERVICE_CONSECUTIVE_FAILURES_FILENAME
from devops_cli.roadmap.failure import FailureClass
from devops_cli.roadmap.implement.consecutive_failures import (
    ConsecutiveFailures,
    ImplementHold,
    get_consecutive_failures,
    hold_refuses,
)
from devops_cli.telemetry.instruments import SERVICE_IMPLEMENT_CONSECUTIVE_FAILURES
from tests.support.fakes.otlp import FakeCollector, gauge_value
from tests.support.fakes.valkey import valkey_client_on

REPO = "example-org/repo1"
START = datetime(2026, 12, 14, 2, 0, tzinfo=UTC)
MINUTE = timedelta(minutes=1)
DIGEST_A = "sha256:" + "a" * 64
DIGEST_B = "sha256:" + "b" * 64


_OTLP: FakeCollector | None = None


@pytest.fixture(autouse=True)
def _collector(otlp: FakeCollector) -> None:
    """Each test reads the gauge of its own tracker from the OTLP export."""
    global _OTLP
    _OTLP = otlp


def _gauge(repo: str, failure_class: str) -> float:
    assert _OTLP is not None
    return (
        gauge_value(
            _OTLP,
            SERVICE_IMPLEMENT_CONSECUTIVE_FAILURES.name,
            {"repo": repo, "class": failure_class},
        )
        or 0.0
    )


def test_a_stop_increments_its_class_gauge(tmp_path: Path) -> None:
    record = tmp_path / CONST_SERVICE_CONSECUTIVE_FAILURES_FILENAME
    tracker = ConsecutiveFailures(record=record)

    tracker.failed(REPO, FailureClass.TEST.value)
    assert _gauge(REPO, FailureClass.TEST.value) == 1.0

    tracker.failed(REPO, FailureClass.TEST.value)
    assert _gauge(REPO, FailureClass.TEST.value) == 2.0


def test_a_restart_keeps_the_gauge_value(tmp_path: Path) -> None:
    record = tmp_path / CONST_SERVICE_CONSECUTIVE_FAILURES_FILENAME
    tracker = ConsecutiveFailures(record=record)
    tracker.failed(REPO, FailureClass.TEST.value)
    tracker.failed(REPO, FailureClass.TEST.value)
    assert _gauge(REPO, FailureClass.TEST.value) == 2.0

    _OTLP.clear()
    assert _gauge(REPO, FailureClass.TEST.value) == 0.0

    reloaded = ConsecutiveFailures(record=record)
    assert _gauge(REPO, FailureClass.TEST.value) == 2.0
    assert reloaded.count(REPO, FailureClass.TEST.value) == 2


def test_a_different_class_resets_the_earlier_gauge(tmp_path: Path) -> None:
    record = tmp_path / CONST_SERVICE_CONSECUTIVE_FAILURES_FILENAME
    tracker = ConsecutiveFailures(record=record)

    tracker.failed(REPO, FailureClass.TEST.value)
    tracker.failed(REPO, FailureClass.TEST.value)
    assert _gauge(REPO, FailureClass.TEST.value) == 2.0

    tracker.failed(REPO, FailureClass.TIMEOUT.value)
    assert _gauge(REPO, FailureClass.TEST.value) == 0.0
    assert _gauge(REPO, FailureClass.TIMEOUT.value) == 1.0


def test_a_delivered_item_resets_the_earlier_gauge(tmp_path: Path) -> None:
    record = tmp_path / CONST_SERVICE_CONSECUTIVE_FAILURES_FILENAME
    tracker = ConsecutiveFailures(record=record)

    tracker.failed(REPO, FailureClass.TEST.value)
    tracker.failed(REPO, FailureClass.TEST.value)
    assert _gauge(REPO, FailureClass.TEST.value) == 2.0

    tracker.delivered(REPO)
    assert _gauge(REPO, FailureClass.TEST.value) == 0.0


def test_invalid_failure_class_is_rejected(tmp_path: Path) -> None:
    tracker = ConsecutiveFailures()
    with pytest.raises(ValueError, match="unknown_class"):
        tracker.failed(REPO, "unknown_class")


def test_count_for_nonexistent_or_mismatched_class() -> None:
    tracker = ConsecutiveFailures()
    assert tracker.count(REPO, FailureClass.TEST.value) == 0
    tracker.failed(REPO, FailureClass.TEST.value)
    assert tracker.count(REPO, FailureClass.TIMEOUT.value) == 0


def test_get_consecutive_failures_with_record_parameter(tmp_path: Path) -> None:
    record = tmp_path / "custom.json"
    tracker = get_consecutive_failures(record=record)
    tracker.failed(REPO, FailureClass.TEST.value)
    assert tracker.count(REPO, FailureClass.TEST.value) == 1
    assert record.exists()


def test_load_with_malformed_entries_or_json(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    record = tmp_path / "corrupt.json"
    # Not a list
    record.write_text('{"not": "a list"}', encoding="utf-8")
    tracker = ConsecutiveFailures(record=record)
    assert tracker.count(REPO, FailureClass.TEST.value) == 0

    # Invalid JSON
    record.write_text("{invalid json", encoding="utf-8")
    with caplog.at_level(logging.WARNING):
        tracker = ConsecutiveFailures(record=record)
    assert "Failed to load consecutive failures" in caplog.text

    # List with various invalid elements (not list, wrong len, non-string, non-numeric)
    record.write_text(
        json.dumps(
            [
                "not a list",
                [REPO, "test"],
                [123, "test", 1],
                [REPO, 123, 1],
                [REPO, "test", "not a count"],
                [REPO, FailureClass.TEST.value, 3],
            ]
        ),
        encoding="utf-8",
    )
    tracker = ConsecutiveFailures(record=record)
    assert tracker.count(REPO, FailureClass.TEST.value) == 3


def test_keep_locked_oserror(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    record = tmp_path / "record.json"
    tracker = ConsecutiveFailures(record=record)

    def _fake_write(*args: object, **kwargs: object) -> None:
        raise OSError("disk full")

    monkeypatch.setattr(
        "devops_cli.roadmap.implement.consecutive_failures.write_json_file", _fake_write
    )
    with caplog.at_level(logging.ERROR):
        tracker.failed(REPO, FailureClass.TEST.value)
    (error,) = [r for r in caplog.records if r.levelno == logging.ERROR]
    assert (
        "Failed to write consecutive failures" in error.getMessage(),
        error.exc_info is not None and isinstance(error.exc_info[1], OSError),
    ) == (True, True)


# ── The hold of the implement lane (#11389) ──────────────────────────────────────────────────


def _start_failures(tracker: ConsecutiveFailures, count: int) -> None:
    """`count` stops of `job_start_failed` in a row, one minute apart, on image A."""
    for number in range(count):
        tracker.failed(
            REPO,
            FailureClass.JOB_START_FAILED.value,
            job_digest=DIGEST_A,
            at=START + number * MINUTE,
        )


@pytest.fixture(params=["valkey", "local"])
def tracker(request: pytest.FixtureRequest) -> ConsecutiveFailures:
    """A tracker on the record of Valkey, and one with no Valkey, which keeps it in the process."""
    if request.param == "local":
        return ConsecutiveFailures()
    return ConsecutiveFailures(client=valkey_client_on(FakeServer()))


def test_the_third_stop_in_a_row_begins_the_hold(tracker: ConsecutiveFailures) -> None:
    _start_failures(tracker, 2)
    assert tracker.hold(REPO) is None

    _start_failures(tracker, 1)
    begun = tracker.hold(REPO)
    tracker.failed(
        REPO, FailureClass.JOB_START_FAILED.value, job_digest=DIGEST_B, at=START + 9 * MINUTE
    )

    assert begun == ImplementHold(since=START, last_at=START, job_digest=DIGEST_A)
    assert tracker.hold(REPO) == ImplementHold(
        since=START, last_at=START + 9 * MINUTE, job_digest=DIGEST_B
    )
    assert tracker.hold("example-org/repo2") is None


def test_three_stops_of_another_class_begin_no_hold(tracker: ConsecutiveFailures) -> None:
    for _ in range(3):
        tracker.failed(REPO, FailureClass.CI_INFRA.value)

    assert tracker.hold(REPO) is None


def test_a_stop_of_another_class_without_a_token_keeps_the_hold(
    tracker: ConsecutiveFailures,
) -> None:
    _start_failures(tracker, 3)

    tracker.failed(REPO, FailureClass.OOM.value, job_digest=DIGEST_B, at=START + 9 * MINUTE)

    assert tracker.hold(REPO) == ImplementHold(
        since=START + 2 * MINUTE, last_at=START + 9 * MINUTE, job_digest=DIGEST_B
    )


def test_a_model_call_or_a_delivery_ends_the_hold(tracker: ConsecutiveFailures) -> None:
    _start_failures(tracker, 3)
    tracker.failed(REPO, FailureClass.TYPES.value, tokens=40)
    after_a_model_call = tracker.hold(REPO)
    _start_failures(tracker, 3)
    held_again = tracker.hold(REPO)
    tracker.delivered(REPO)

    assert (after_a_model_call, held_again is not None, tracker.hold(REPO)) == (None, True, None)


@pytest.mark.parametrize(
    ("held", "digest", "minutes", "refuses"),
    [
        pytest.param(DIGEST_A, DIGEST_A, 20, True, id="same-image"),
        pytest.param(DIGEST_A, DIGEST_B, 20, False, id="new-image"),
        pytest.param(DIGEST_A, DIGEST_A, 59, True, id="less-than-one-hour"),
        pytest.param(DIGEST_A, DIGEST_A, 60, False, id="one-hour"),
        pytest.param("", DIGEST_B, 20, True, id="no-digest-in-the-record"),
        pytest.param(DIGEST_A, None, 20, True, id="no-digest-in-the-template"),
        pytest.param("", None, 60, False, id="no-digest-after-one-hour"),
    ],
)
def test_hold_refuses(held: str, digest: str | None, minutes: int, refuses: bool) -> None:
    hold = ImplementHold(since=START - timedelta(days=1), last_at=START, job_digest=held)

    assert hold_refuses(hold, digest=digest, now=START + minutes * MINUTE) is refuses
