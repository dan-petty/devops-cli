"""A suspended roadmap row runs one probe round after the wait of its failure class (#4065).

The ledger suspends a row after its limit of failed rounds in a row on one input. Before this
change only new input ended the suspension, so an outage that ends on its own left the row
`intake` suspended. Now the ledger keeps, for a suspended row, the time `retry_after`: the time of
the last failed round plus `RETRY_AFTER` of the failure class (#4060). A row past that time runs
one probe round. A failed probe round sets a new time, and a success clears the record. A new
input ends the suspension at once, as before.

A poll alone brings no new input to any row, so each suspended row runs one probe round at its
retry time and not each hour (#9203). Most rounds below run the row `intake` over
`InMemoryRoadmapStore`, with a runner that fails as the test says.
"""

from __future__ import annotations

import json
import logging
from collections.abc import Callable, Mapping
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from fakeredis import FakeServer

from devops_cli.ai.client.models import AIClientError, StructuredOutputValidationError
from devops_cli.config.defaults import DEFAULT_SERVICE_MAX_FAILED_ROUNDS
from devops_cli.exceptions import (
    GitHubOperationError,
    GitOperationError,
    RoadmapItemChangedError,
    RoadmapRunError,
    RoadmapStageError,
)
from devops_cli.github.repo_ref import RepoRef
from devops_cli.roadmap.failure import RETRY_AFTER, FailureClass
from devops_cli.roadmap.run import (
    NO_MODEL_ROWS,
    FailureLedger,
    JobOutcome,
    build_stub_table,
    run_due_jobs,
)
from devops_cli.roadmap.state_stores import read_failure_entry
from devops_cli.telemetry.instruments import (
    SERVICE_JOB_RETRY_AFTER_SECONDS,
    SERVICE_JOB_SUSPENDED,
    Instrument,
)
from devops_cli.valkey.client import ValkeyClient
from tests.support.fakes.otlp import FakeCollector, gauge_value
from tests.support.fakes.roadmap_store import InMemoryRoadmapStore
from tests.support.fakes.valkey import valkey_client_on
from tests.support.roadmap_run import lane_table

pytestmark = pytest.mark.usefixtures("keyring_store")

REPO = "example-org/repo1"
START = datetime(2026, 11, 8, 12, tzinfo=UTC)
POLL = {("poll", "", ""): 1}
WEBHOOK = {("webhook", "issues", "labeled"): 1}
LIMIT = DEFAULT_SERVICE_MAX_FAILED_ROUNDS
STEP = timedelta(minutes=30)
HOUR = timedelta(hours=1)

# An error and the class that `CLASS_BY_EXCEPTION` gives it. A `ValueError` is no error of the
# project, so it reads as `ci_infra`, the class of an error that no entry names.
FAILURES: list[tuple[Callable[[], Exception], FailureClass]] = [
    (lambda: AIClientError("the provider is down"), FailureClass.PROVIDER),
    (lambda: StructuredOutputValidationError("no schema fits"), FailureClass.PARSER),
    (lambda: RoadmapStageError("a plan broke a rule"), FailureClass.PLAN_DEFECT),
    (lambda: GitHubOperationError("the write failed"), FailureClass.CI_INFRA),
    (lambda: ValueError("a runner raised a plain error"), FailureClass.CI_INFRA),
    (lambda: RoadmapItemChangedError("the item changed"), FailureClass.HEAD_MOVED),
]
FAILURE_IDS = ["provider", "parser", "plan_defect", "ci_infra", "plain_error", "head_moved"]


_OTLP: FakeCollector | None = None


@pytest.fixture(autouse=True)
def _collector(otlp: FakeCollector) -> None:
    """Each test reads the gauges of its own rows from the OTLP export."""
    global _OTLP
    _OTLP = otlp


class _World:
    """Rounds of the row `intake` over one repository, one store and one ledger over a fake
    `valkey-roadmap`. The runner raises `error()` until `healthy` is set, then succeeds."""

    def __init__(
        self,
        tmp_path: Path,
        error: Callable[[], Exception] = FAILURES[0][0],
    ) -> None:
        self.now = START
        self.store = InMemoryRoadmapStore(clock=lambda: self.now)
        self.issue = self.store.seed_issue("An item")
        self.client = valkey_client_on(FakeServer())
        self.ledger = FailureLedger(client=self.client)
        self.error = error
        self.healthy = False
        self.ran = 0
        self._data_dir = tmp_path
        self._table = build_stub_table({"intake": self._run})

    def _run(self, **_: Any) -> JobOutcome:
        self.ran += 1
        if self.healthy:
            return JobOutcome()
        raise self.error()

    def round(
        self, step: timedelta = STEP, batch: Mapping[tuple[str, str, str], int] = POLL
    ) -> bool:
        """One round `step` after the last, started by `batch`; whether the row ran in it."""
        self.now += step
        before = self.ran
        try:
            run_due_jobs(
                REPO,
                self.store,
                batch,
                table=self._table,
                data_dir=self._data_dir,
                now=self.now,
                failures=self.ledger,
            )
        except RoadmapRunError:
            pass
        return self.ran > before

    def suspend(self) -> None:
        """The rounds that make the row fail its limit, one each `STEP`. The wait of the row runs
        from the last of them."""
        assert [self.round() for _ in range(LIMIT)] == [True] * LIMIT

    def minutes_until_run(self) -> int:
        """The minutes from now to the next round that runs the row, with a poll each `STEP`."""
        start = self.now
        for _ in range(int(timedelta(days=2) / STEP)):
            if self.round():
                return int((self.now - start) / timedelta(minutes=1))
        raise AssertionError("the row did not run in 2 days")

    def entry(self) -> tuple[int, str | None, list[str], datetime | None]:
        """The rounds, the input, the causes and the retry time of the entry of the row."""
        return read_failure_entry(self.client, REPO, "intake")


def _gauge(instrument: Instrument, row: str = "intake", **extra: str) -> float:
    assert _OTLP is not None
    return float(gauge_value(_OTLP, instrument.name, {"repo": REPO, "row": row, **extra}) or 0.0)


# ── The row runs after its time (retry_after) ─────────────────────────────────────────────


@pytest.mark.parametrize(("error", "klass"), FAILURES, ids=FAILURE_IDS)
def test_a_suspended_row_runs_after_its_retry_after_time_with_no_new_input(
    tmp_path: Path, error: Callable[[], Exception], klass: FailureClass
) -> None:
    """The wait is `RETRY_AFTER` of the class of the last failure, from the one table (#4060). A
    class that waits for no time runs at the next round. No comment and no webhook comes between."""
    world = _World(tmp_path, error)
    world.suspend()

    waited = world.minutes_until_run()

    assert waited == max(RETRY_AFTER[klass], STEP) // timedelta(minutes=1)


def test_a_row_runs_again_after_its_retry_after_time_when_the_fault_is_fixed(
    tmp_path: Path,
) -> None:
    world = _World(tmp_path)
    world.suspend()
    world.healthy = True

    assert (world.round(HOUR - STEP), world.round(STEP)) == (False, True)


def test_the_ledger_sets_retry_after_only_for_a_row_that_reached_its_limit() -> None:
    """Rounds below the limit set no field; the round of the limit sets it from the time of that
    round and the wait of its class."""
    client = valkey_client_on(FakeServer())
    ledger = FailureLedger(limit=3, client=client)
    times: list[datetime | None] = []
    for step in range(3):
        ledger.failed(REPO, "intake", "input", FailureClass.PROVIDER.value, START + step * STEP)
        times.append(read_failure_entry(client, REPO, "intake")[3])

    assert times == [None, None, START + 2 * STEP + HOUR]


def test_the_ledger_is_suspended_before_retry_after_and_not_from_that_time_on() -> None:
    ledger = FailureLedger(limit=3)
    for step in range(3):
        ledger.failed(REPO, "intake", "input", FailureClass.PROVIDER.value, START + step * STEP)
    retry = START + 2 * STEP + HOUR

    assert [
        ledger.suspended(REPO, "intake", "input", retry - timedelta(seconds=1)),
        ledger.suspended(REPO, "intake", "input", retry),
        ledger.suspended(REPO, "intake", "other", START),
    ] == [True, False, False]


# ── A probe round (half_open) ─────────────────────────────────────────────────────────────


def test_a_failed_half_open_probe_round_sets_a_new_retry_after_time(tmp_path: Path) -> None:
    """The probe round at `retry_after` fails on the same input: the count grows and the new time is
    the time of that round plus the wait again. The row then waits for it."""
    world = _World(tmp_path)
    world.suspend()
    assert world.round(HOUR - STEP) is False
    probe_ran = world.round(STEP)
    rounds, _, _, retry_at = world.entry()

    assert (
        probe_ran,
        rounds,
        retry_at == world.now + HOUR,
        world.round(),
        world.round(),
    ) == (True, LIMIT + 1, True, False, True)


def test_a_half_open_probe_round_that_succeeds_clears_the_record(tmp_path: Path) -> None:
    world = _World(tmp_path)
    world.suspend()
    world.healthy = True
    assert world.round(HOUR - STEP) is False
    probe_ran = world.round(STEP)

    assert (
        probe_ran,
        world.entry(),
        _gauge(SERVICE_JOB_SUSPENDED, **{"class": "provider"}),
    ) == (True, (0, None, [], None), 0.0)


def test_a_row_that_succeeded_after_a_probe_round_starts_its_count_again(tmp_path: Path) -> None:
    """After the success the next failures count from 1, so the row needs the limit of failed
    rounds again before it is suspended."""
    world = _World(tmp_path)
    world.suspend()
    world.healthy = True
    world.round(HOUR)
    world.healthy = False

    assert [world.round() for _ in range(LIMIT + 1)] == [True] * LIMIT + [False]


# ── New input (new_input) ─────────────────────────────────────────────────────────────────


def test_a_webhook_is_no_new_input_for_a_suspended_row(tmp_path: Path) -> None:
    """The row waits for its retry time, and its entry does not change (#11132)."""
    world = _World(tmp_path)
    world.suspend()
    before = world.entry()

    assert (world.round(timedelta(minutes=5), WEBHOOK), world.entry()) == (False, before)


def test_a_comment_of_a_person_is_new_input_before_the_retry_after_time(tmp_path: Path) -> None:
    """The row runs at once, and a failure on the new input restarts the count at 1 with no retry
    time."""
    world = _World(tmp_path)
    world.suspend()
    world.now += timedelta(minutes=5)
    world.store.seed_comment(
        world.issue, "An answer", author_login="alice", author_association="OWNER"
    )

    ran = world.round(timedelta(minutes=5))
    rounds, _, _, retry_at = world.entry()

    assert (ran, rounds, retry_at) == (True, 1, None)


def test_a_new_input_after_the_limit_restarts_the_row_on_the_ledger_alone() -> None:
    ledger = FailureLedger(limit=3)
    for step in range(3):
        ledger.failed(REPO, "intake", "input", FailureClass.PARSER.value, START + step * STEP)

    assert ledger.suspended(REPO, "intake", "new input", START + STEP) is False


# ── An entry with no retry time (no_time) ─────────────────────────────────────────────────


def _entry_without_time(client: ValkeyClient) -> None:
    """Write an entry at the limit with no retry time, whose cause is no failure class."""
    key = RepoRef(REPO).valkey_key("failures")
    causes = json.dumps(["GitHubOperationError"] * LIMIT)
    client.execute(
        "HSET", key, "intake", str(LIMIT), "intake:key", "input", "intake:causes", causes
    )


def test_an_entry_with_no_retry_time_keeps_the_digest_rule() -> None:
    """The row is suspended at any later time on the same input, and runs on a new input."""
    client = valkey_client_on(FakeServer())
    _entry_without_time(client)
    ledger = FailureLedger(client=client)

    assert [
        ledger.suspended(REPO, "intake", "input", START),
        ledger.suspended(REPO, "intake", "input", START + timedelta(days=30)),
        ledger.suspended(REPO, "intake", "other", START),
        ledger.causes(REPO, "intake"),
    ] == [True, True, False, ("GitHubOperationError",) * LIMIT]


def test_an_entry_with_no_retry_time_keeps_the_row_suspended_in_the_rounds_of_30_days(
    tmp_path: Path,
) -> None:
    """Polls with no new input run no row."""
    world = _World(tmp_path)
    world.suspend()
    world.client.execute("HDEL", RepoRef(REPO).valkey_key("failures"), "intake:retry")

    assert [world.round(timedelta(days=1)) for _ in range(30)] == [False] * 30


# ── The class as the cause (class_cause) ──────────────────────────────────────────────────


@pytest.mark.parametrize(("error", "klass"), FAILURES, ids=FAILURE_IDS)
def test_the_ledger_holds_the_class_value_and_the_gauge_has_the_class_label(
    tmp_path: Path, error: Callable[[], Exception], klass: FailureClass
) -> None:
    """The cause of each failed round is the class value, not the exception name. An error that is
    no `DevOpsCLIError` is `ci_infra`, as an unknown record is for `retry_after()`."""
    world = _World(tmp_path, error)
    world.suspend()
    _, _, causes, _ = world.entry()

    assert (
        causes,
        _gauge(SERVICE_JOB_SUSPENDED, **{"class": klass.value}),
    ) == ([klass.value] * LIMIT, 1.0)


def test_a_cause_that_is_no_class_shows_the_unknown_class_in_a_new_pod() -> None:
    """An exception name is no class, so the label reads `unknown`."""
    client = valkey_client_on(FakeServer())
    first = FailureLedger(client=client)
    for _ in range(LIMIT):
        first.failed(REPO, "intake", "input", "GitHubOperationError", START)
    assert _OTLP is not None
    _OTLP.clear()

    suspended = FailureLedger(client=client).suspended(REPO, "intake", "input", START)

    assert (suspended, _gauge(SERVICE_JOB_SUSPENDED, **{"class": "unknown"})) == (True, 1.0)


def test_a_class_that_changes_moves_the_suspended_gauge_to_the_new_class_and_its_wait() -> None:
    """Two provider failures and then a parser failure on one input: the last class decides the
    wait, the gauge of the old class is 0 and a series of no class is left at 1."""
    ledger = FailureLedger(limit=3)
    ledger.failed(REPO, "intake", "input", FailureClass.PROVIDER.value, START)
    ledger.failed(REPO, "intake", "input", FailureClass.PROVIDER.value, START)
    ledger.failed(REPO, "intake", "input", FailureClass.PARSER.value, START)
    retry = START + RETRY_AFTER[FailureClass.PARSER]

    assert [
        _gauge(SERVICE_JOB_SUSPENDED, **{"class": "provider"}),
        _gauge(SERVICE_JOB_SUSPENDED, **{"class": "parser"}),
        ledger.suspended(REPO, "intake", "input", retry - timedelta(seconds=1)),
        ledger.suspended(REPO, "intake", "input", retry),
    ] == [0.0, 1.0, True, False]


def test_a_cleared_row_sets_the_gauge_of_its_last_class_to_zero() -> None:
    ledger = FailureLedger(limit=3)
    for _ in range(3):
        ledger.failed(REPO, "intake", "input", FailureClass.CI_INFRA.value, START)

    ledger.succeeded(REPO, "intake")

    assert [
        _gauge(SERVICE_JOB_SUSPENDED, **{"class": "ci_infra"}),
        _gauge(SERVICE_JOB_RETRY_AFTER_SECONDS, **{"class": "ci_infra"}),
    ] == [0.0, 0.0]


def test_the_seconds_gauge_holds_the_seconds_left_as_of_the_last_check() -> None:
    ledger = FailureLedger(limit=3)
    for _ in range(3):
        ledger.failed(REPO, "intake", "input", FailureClass.PROVIDER.value, START)
    seconds = {"class": "provider"}
    after_failure = _gauge(SERVICE_JOB_RETRY_AFTER_SECONDS, **seconds)
    ledger.suspended(REPO, "intake", "input", START + timedelta(minutes=10))
    after_check = _gauge(SERVICE_JOB_RETRY_AFTER_SECONDS, **seconds)
    ledger.suspended(REPO, "intake", "input", START + HOUR)
    after_time = _gauge(SERVICE_JOB_RETRY_AFTER_SECONDS, **seconds)

    assert (after_failure, after_check, after_time) == (3600.0, 3000.0, 0.0)


def test_the_suspension_log_line_names_the_class_and_the_retry_time(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    world = _World(tmp_path)
    with caplog.at_level(logging.WARNING):
        world.suspend()
    (line,) = [r.getMessage() for r in caplog.records if "failed" in r.getMessage()]

    assert (
        "provider" in line,
        (START + LIMIT * STEP + HOUR).isoformat() in line,
        "until its input changes" in line,
    ) == (True, True, False)


# ── A lane with no due rule puts no hour into the input of a round (#9203) ─────────────────────


def test_a_row_of_a_lane_with_no_due_rule_runs_one_probe_round_at_its_retry_time_not_each_hour(
    seeded_store: InMemoryRoadmapStore, tmp_path: Path
) -> None:
    """The row `implement` is in a lane with no due rule. It fails its limit of rounds in the hour
    12, and its class `ci_infra` waits 1 h. A poll round in the hour 13 that comes before that time
    runs no round of the row, and the first round after the time runs 1 probe round. A failed probe
    round sets the next time, so the rounds of the hour 14 before that time run none (#9203)."""
    calls: list[str] = []
    failures = FailureLedger()

    def failing(**_: Any) -> JobOutcome:
        calls.append("implement")
        raise GitOperationError("The Kubernetes API refused the call.")

    def round_of(at: datetime) -> None:
        try:
            run_due_jobs(
                REPO,
                seeded_store,
                batch=POLL,
                table=lane_table(NO_MODEL_ROWS, implement=failing),
                data_dir=tmp_path,
                now=at,
                failures=failures,
            )
        except RoadmapRunError:
            return

    first = datetime(2026, 11, 8, 12, 50, tzinfo=UTC)
    for minute in range(LIMIT):
        round_of(first + timedelta(minutes=minute))
    suspended = len(calls)
    round_of(datetime(2026, 11, 8, 13, 10, tzinfo=UTC))
    round_of(datetime(2026, 11, 8, 13, 40, tzinfo=UTC))
    before_the_time = len(calls)
    round_of(datetime(2026, 11, 8, 13, 56, tzinfo=UTC))
    probe = len(calls)
    round_of(datetime(2026, 11, 8, 14, 10, tzinfo=UTC))
    round_of(datetime(2026, 11, 8, 14, 40, tzinfo=UTC))

    assert (suspended, before_the_time, probe, len(calls)) == (LIMIT, LIMIT, LIMIT + 1, LIMIT + 1)
