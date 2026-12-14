"""What stops the roadmap Service's GitHub requests: a refused identity, a spent hourly budget, a
job that fails every round (#2161), and a rate limit that one worker meets (#2474). A restart
keeps the halt, the budget window and the failure ledger, which the Service keeps on its volume
(#2474). The Service's /metrics shows the budget, each hold and each suspended job, and each
GitHub request names the worker's repository and the job row that sent it (#2475).

The jobs and the request counter are the process edges the tests replace; the engine, the
budget and the ledger are real, and the volume is a directory under `tmp_path`. A job that sends
a GitHub request sends it through the real session and `run_gh`, to the fake GitHub API and the
process fake. A conditional read of an unchanged listing is covered where the session keeps its
ETags (`tests/test_github_session.py`).
"""

from __future__ import annotations

import asyncio
import json
import logging
import threading
import time
from collections.abc import Callable, Mapping
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import httpx2
import pytest
from fakeredis import FakeServer
from pydantic import TypeAdapter

from devops_cli import exceptions
from devops_cli.ai.client import AIClientError, network
from devops_cli.config.constants import (
    CONST_SERVICE_FAILURES_FILENAME,
    CONST_SERVICE_METRIC_BUDGET_HOLDS,
    CONST_SERVICE_METRIC_BUDGET_LIMIT,
    CONST_SERVICE_METRIC_BUDGET_SPENT,
    CONST_SERVICE_METRIC_IDENTITY_REFUSED,
    CONST_SERVICE_METRIC_JOB_SUSPENDED,
)
from devops_cli.config.defaults import DEFAULT_GH_MAX_RETRIES, DEFAULT_SERVICE_MAX_FAILED_ROUNDS
from devops_cli.config.settings import GitHubAppConfig, ServiceConfig
from devops_cli.core import clock as clock_seam
from devops_cli.exceptions import RoadmapRefineError, RoadmapRunError
from devops_cli.exceptions.git import (
    GitHubOperationError,
    GitHubRateLimitError,
    GitHubUnauthenticatedError,
)
from devops_cli.github import rate_limiter, session_transport
from devops_cli.github.request_scope import request_labels
from devops_cli.github.session import get_github_session
from devops_cli.roadmap.run import (
    FailureLedger,
    JobOutcome,
    build_stub_table,
    identity_refused,
    run_due_jobs,
    service_jobs,
    service_state_dir,
)
from devops_cli.roadmap.shared_state import RequestLimits, RequestWindows, SharedState
from devops_cli.roadmap.stores.github_store import GitHubRoadmapStore
from devops_cli.server.service import ServiceManager, TriggerBatch
from devops_cli.telemetry.metrics import GLOBAL_METRICS
from devops_cli.telemetry.tracer import reset_tracer
from tests.support.fakes.clock import ClockFake
from tests.support.fakes.github import GitHubApiFake, github_json, quota_headers
from tests.support.fakes.process import ProcessAnswer, ProcessFake
from tests.support.fakes.roadmap_store import InMemoryRoadmapStore
from tests.support.fakes.valkey import valkey_client_on
from tests.support.service_stop import stop_error
from tests.support.waits import THREAD_HANDOFF_BOUND_SECONDS, wait_until

REPO_A, REPO_B = "example-org/repo1", "example-org/repo2"
START = datetime(2026, 10, 9, 12, tzinfo=UTC)
_QUIET_SECONDS = 0.5
"""How long a test waits to see that nothing more starts."""
SUSPENDED = "gh: Sorry. Your account was suspended. (HTTP 403)"
SECONDARY = (
    "gh: You have exceeded a secondary rate limit. Please wait a few minutes before you try "
    "again. (HTTP 403)"
)


@pytest.fixture(autouse=True)
def _reset_metrics() -> Any:
    GLOBAL_METRICS.reset()
    reset_tracer()
    yield
    reset_tracer()


class _Clock:
    def __init__(self, now: datetime = START) -> None:
        self.now = now

    def __call__(self) -> datetime:
        return self.now


def _shared_server() -> FakeServer:
    server = FakeServer(server_type="valkey")
    assert SharedState(valkey_client_on(server), "42").write_sentinel()
    return server


def _windows(
    server: FakeServer,
    limit: int = 100,
    *,
    clock: ClockFake | None = None,
) -> RequestWindows:
    sleep = None if clock is None else clock.sleep
    return RequestWindows(
        valkey_client_on(server),
        "42",
        RequestLimits(per_hour=limit, content_per_minute=60, content_per_hour=400),
        sleep=sleep,
    )


def _send(windows: RequestWindows, count: int) -> None:
    """Send `count` requests through the shared windows, as the rate limiter does for each one."""
    for _ in range(count):
        windows.admit()


def _suspended() -> GitHubUnauthenticatedError:
    return GitHubUnauthenticatedError(SUSPENDED)


def _manager(
    jobs: Mapping[str, Callable[[TriggerBatch], None]],
    *,
    clock: _Clock,
    per_hour: int = 500,
    poll_interval: int = 300,
    volume: Path | None = None,
    model_call_concurrency: int = 1,
    server: FakeServer | None = None,
    **service: Any,
) -> ServiceManager:
    shared_state = None
    windows = None
    if server is not None:
        client = valkey_client_on(server)
        shared_state = SharedState(client, "42", clock=lambda: clock().timestamp())
        windows = RequestWindows(
            client,
            "42",
            RequestLimits(per_hour=per_hour, content_per_minute=60, content_per_hour=400),
        )
    manager = ServiceManager(
        config=ServiceConfig(
            repos=[REPO_A, REPO_B],
            github_app=GitHubAppConfig(
                app_id=1001, installation_ids={"example-org": 42}, slug="bot-account"
            ),
            poll_interval_seconds=poll_interval,
            github_requests_per_hour=per_hour,
            model_call_concurrency=model_call_concurrency,
            **service,
        ),
        webhook_secret="",
        jobs=jobs,
        clock=clock,
        sleep_func=asyncio.sleep,
        identity_refused=identity_refused,
        state_dir=volume,
        shared_state=shared_state,
        windows=windows,
    )
    for worker in manager.workers.values():
        worker.start()
    return manager


def _stop(manager: ServiceManager) -> None:
    for worker in manager.workers.values():
        worker.stop()
        worker.join(THREAD_HANDOFF_BOUND_SECONDS)


def _refusal_metric() -> float:
    return GLOBAL_METRICS.get_counter_value(
        CONST_SERVICE_METRIC_IDENTITY_REFUSED, labels={"identity": "bot-account[bot]"}
    )


# ── The model call slot ──────────────────────────────────────────────────────────────────────

_LOCAL_MODEL, _HOSTED_MODEL = "local/qwen3.8:27b", "openrouter/deepseek/deepseek-v4.1-flash-1017"


def test_the_service_installs_its_model_call_limit() -> None:
    """Verify the Service admits two local-tier model calls at once and holds a third, from its
    setting, rather than queueing at the gateway's stall timer (#2564)."""
    _manager({"lane": lambda batch: None}, clock=_Clock(), model_call_concurrency=2)

    admitted = False

    def third() -> None:
        nonlocal admitted
        with network.model_call_slot(_LOCAL_MODEL):
            admitted = True

    with network.model_call_slot(_LOCAL_MODEL), network.model_call_slot(_LOCAL_MODEL):
        thread = threading.Thread(target=third)
        thread.start()
        # Two of the Service's two slots are held, so the third waits and takes no slot.
        assert not wait_until(lambda: admitted, 0.2)

    thread.join(timeout=5)
    assert admitted
    assert not thread.is_alive()


def test_the_service_installs_its_hosted_limit_and_its_slot_timeout() -> None:
    """Verify the Service gives the hosted tier slots of its own and bounds the wait for a slot,
    both from its settings: with the one hosted slot held, a local-tier call takes its slot, and
    a second hosted-tier call fails once the slot timeout passes (#9272)."""
    _manager(
        {"lane": lambda batch: None},
        clock=_Clock(),
        model_call_concurrency_hosted=1,
        model_call_slot_timeout_seconds=0.01,
    )

    with (
        network.model_call_slot(_HOSTED_MODEL),
        network.model_call_slot(_LOCAL_MODEL),
        pytest.raises(AIClientError, match="1 model call slots of the hosted tier"),
        network.model_call_slot(_HOSTED_MODEL),
    ):
        pass


# ── The identity ────────────────────────────────────────────────────────────────────────────


@pytest.mark.real_sleep
def test_a_suspended_identity_stops_every_job_of_every_repository(
    caplog: pytest.LogCaptureFixture,
) -> None:
    sent: list[str] = []

    def job(batch: TriggerBatch) -> None:
        sent.append(batch.repo)
        if batch.repo == REPO_A:
            raise _suspended()

    manager = _manager({"lane": job}, clock=_Clock())
    caplog.set_level(logging.ERROR, logger="devops_cli.server.service")
    try:
        manager.enqueue_trigger(REPO_A, "webhook", "issues", "labeled")
        assert wait_until(manager.pause.halted)
        for _ in range(3):
            manager.enqueue_trigger(REPO_A, "poll", "", "")
            manager.enqueue_trigger(REPO_B, "poll", "", "")
        assert not wait_until(lambda: len(sent) > 1, _QUIET_SECONDS)
    finally:
        _stop(manager)

    assert sent == [REPO_A]
    assert _refusal_metric() == 1
    lines = [r.getMessage() for r in caplog.records if "refused the identity" in r.getMessage()]
    assert len(lines) == 1
    assert "bot-account" in lines[0]


def test_a_second_refusal_raises_no_second_alert(caplog: pytest.LogCaptureFixture) -> None:
    manager = _manager({"lane": lambda batch: None}, clock=_Clock())
    caplog.set_level(logging.ERROR, logger="devops_cli.server.service")
    try:
        manager.pause.after(_suspended(), REPO_A)
        manager.pause.after(_suspended(), REPO_B)
    finally:
        _stop(manager)

    assert _refusal_metric() == 1
    assert len([r for r in caplog.records if r.levelno == logging.ERROR]) == 1


def test_a_round_that_fails_for_another_reason_halts_nothing() -> None:
    manager = _manager({"lane": lambda batch: None}, clock=_Clock())
    try:
        manager.pause.after(GitHubOperationError("GitHub gave a 500"), REPO_A)
        assert not manager.pause.halted()
        assert not manager.pause.holds()
    finally:
        _stop(manager)


def test_the_refusal_is_found_in_the_failures_a_round_groups(tmp_path: Path) -> None:
    store = InMemoryRoadmapStore()

    def refused(**_: Any) -> JobOutcome:
        raise _suspended()

    table = build_stub_table({"intake": refused})
    with pytest.raises(RoadmapRunError) as raised:
        run_due_jobs(
            REPO_A,
            store,
            {("webhook", "issues", "opened"): 1},
            table=table,
            data_dir=tmp_path,
            failures=FailureLedger(),
        )
    assert identity_refused(raised.value)
    assert not identity_refused(RoadmapRunError("a job failed", failed_jobs=["intake"]))


def test_a_refusal_ends_the_round_before_the_next_job_sends_a_request(tmp_path: Path) -> None:
    ran: list[str] = []

    def refused(**_: Any) -> JobOutcome:
        ran.append("intake")
        raise _suspended()

    def later(**_: Any) -> JobOutcome:
        ran.append("refine")
        return JobOutcome()

    table = build_stub_table({"intake": refused, "refine": later})
    due = {("webhook", "issues", "opened"): 1, ("webhook", "issues", "labeled"): 1}
    with pytest.raises(RoadmapRunError) as raised:
        run_due_jobs(REPO_A, InMemoryRoadmapStore(), due, table=table, data_dir=tmp_path)
    assert raised.value.error_code == "DEVOPS_CLI_ERROR"

    assert ran == ["intake"]


def _comment_through_gh(batch: TriggerBatch) -> None:
    """A round that writes one comment through `gh`, as the roadmap store writes."""
    GitHubRoadmapStore(batch.repo).comment(1, "A note.")


def _comment_through_the_session(batch: TriggerBatch) -> None:
    """A round that writes one comment through the GitHub session."""
    get_github_session().rest("POST", f"/repos/{batch.repo}/issues/1/comments", body={"body": "x"})


@pytest.mark.parametrize(
    "job",
    [
        pytest.param(_comment_through_gh, id="gh-says-the-installation-is-suspended"),
        pytest.param(_comment_through_the_session, id="a-write-refused-with-no-quota-headers"),
    ],
)
def test_a_suspended_installation_halts_the_service(
    github_api_and_gh: tuple[GitHubApiFake, ProcessFake],
    job: Callable[[TriggerBatch], None],
) -> None:
    """GitHub refuses a suspended installation's token with HTTP 403 "This installation has been
    suspended", which gh relays on stderr. GitHub counts a refused identity's request against no
    quota, so its 403 to a write carries no `x-ratelimit-*` header (#2474)."""
    api, gh = github_api_and_gh
    gh.answer(
        lambda call: "POST" in call.argv,
        ProcessAnswer(returncode=1, stderr="gh: This installation has been suspended (HTTP 403)"),
    )
    api.route(
        "POST",
        f"/repos/{REPO_A}/issues/1/comments",
        github_json({"message": "Forbidden"}, status=403),
    )
    manager = _manager({"lane": job}, clock=_Clock())
    try:
        manager.enqueue_trigger(REPO_A, "webhook", "issues", "labeled")
        assert wait_until(manager.pause.halted)
    finally:
        _stop(manager)

    assert _refusal_metric() == 1


def test_a_rate_limit_that_only_the_message_names_halts_nothing(
    github_api: GitHubApiFake,
) -> None:
    """GitHub rate-limits a write with a 403 that carries no rate-limit header, only a message.
    The round fails with the rate limit, and the Service stays up (#7911)."""
    github_api.route(
        "POST",
        f"/repos/{REPO_A}/issues/1/comments",
        github_json({"message": "API rate limit exceeded for integration ID 1."}, status=403),
    )
    failed: list[GitHubOperationError] = []

    def job(batch: TriggerBatch) -> None:
        try:
            _comment_through_the_session(batch)
        except GitHubOperationError as error:
            failed.append(error)
            raise

    manager = _manager({"lane": job}, clock=_Clock())
    try:
        manager.enqueue_trigger(REPO_A, "webhook", "issues", "labeled")
        assert wait_until(lambda: bool(failed))
    finally:
        _stop(manager)

    assert (type(failed[0]), manager.pause.halted(), _refusal_metric()) == (
        GitHubRateLimitError,
        False,
        0,
    )


# ── The shared request windows ──────────────────────────────────────────────────────────────


@pytest.mark.usefixtures("clock")
def test_a_request_the_windows_have_no_room_for_ends_when_closed() -> None:
    windows = _windows(_shared_server(), 2)
    _send(windows, 2)
    windows.close()

    with pytest.raises(exceptions.ServiceStoppingError, match="does not wait"):
        windows.admit()

    assert windows.spent() == 2


@pytest.mark.usefixtures("clock")
def test_cut_windows_refuse_a_request_that_the_window_has_room_for() -> None:
    """At the end of the drain wait the windows refuse every request, so a round still in flight
    ends at its next request through the stop path."""
    windows = _windows(_shared_server(), 100)
    _send(windows, 1)
    windows.cut()

    with pytest.raises(exceptions.ServiceStoppingError) as raised:
        windows.admit()

    assert (exceptions.ended_by_stop(raised.value), windows.spent()) == (True, 1)


@pytest.mark.usefixtures("clock")
def test_the_requests_of_a_session_are_admitted_by_the_shared_windows(
    github_api: GitHubApiFake,
) -> None:
    """The rate limiter asks the shared windows for each request it lets go, so a request is
    counted where it is sent, and not at the end of a round (#2547, #4563)."""
    from devops_cli.github.rate_limiter import set_request_gate

    github_api.route("GET", f"/repos/{REPO_A}/issues", github_json([]))
    windows = _windows(_shared_server(), 100)
    set_request_gate(windows.admit)
    try:
        get_github_session().rest("GET", f"/repos/{REPO_A}/issues")
    finally:
        set_request_gate(None)

    assert windows.spent() == 1


@pytest.mark.usefixtures("clock")
def test_a_request_that_gets_a_304_answer_keeps_its_place_in_the_shared_windows(
    github_api: GitHubApiFake,
) -> None:
    """`limits` has no refund: a 304 keeps its place in the shared moving window (#4563)."""
    from devops_cli.github.rate_limiter import set_request_gate

    etag = {"etag": '"v1"'}
    github_api.route(
        "GET",
        f"/repos/{REPO_A}/issues",
        github_json([], headers=etag),
        github_json([], headers=etag),
    )
    windows = _windows(_shared_server(), 100)
    set_request_gate(windows.admit)
    session = get_github_session()
    try:
        session.rest("GET", f"/repos/{REPO_A}/issues")
        after_200 = windows.spent()
        session.rest("GET", f"/repos/{REPO_A}/issues")
    finally:
        set_request_gate(None)

    assert (after_200, windows.spent()) == (1, 2)


@pytest.mark.usefixtures("clock")
def test_a_request_that_gets_no_answer_stays_in_the_shared_windows(
    github_api: GitHubApiFake,
) -> None:
    """GitHub may have counted a request that got no answer, so it keeps its place (#3939)."""
    from devops_cli.github.rate_limiter import set_request_gate

    github_api.route("GET", "/user", httpx2.ReadTimeout)
    windows = _windows(_shared_server(), 100)
    set_request_gate(windows.admit)
    try:
        with pytest.raises(exceptions.GitHubUnreadError) as raised:
            get_github_session().rest("GET", "/user")
    finally:
        set_request_gate(None)

    assert (type(raised.value), windows.spent()) == (exceptions.GitHubUnreadError, 1)


def test_the_manager_polls_at_the_configured_interval() -> None:
    manager = _manager({"lane": lambda batch: None}, clock=_Clock(), per_hour=360, poll_interval=60)
    try:
        assert manager.poll_interval() == 60.0
    finally:
        _stop(manager)


# ── A rate limit ────────────────────────────────────────────────────────────────────────────


def test_a_secondary_limit_one_worker_meets_holds_the_requests_of_every_worker_until_it_ends(
    github_api: GitHubApiFake, clock: ClockFake
) -> None:
    """The worker of REPO_A meets a secondary limit that asks for 60 s. The worker of REPO_B
    sends its request after that, and it waits too, until the 60 s end (#2474). The clock stands
    still, so each pause the rate limiter asks for is the time to its turn."""
    secondary = github_json(
        {"message": "You have exceeded a secondary rate limit."},
        status=403,
        headers={"retry-after": "60", **quota_headers(4000)},
    )
    github_api.route("GET", f"/repos/{REPO_A}/issues", secondary, github_json([]))
    github_api.route("GET", f"/repos/{REPO_B}/issues", github_json([]))

    def job(batch: TriggerBatch) -> None:
        get_github_session().rest("GET", f"/repos/{batch.repo}/issues")

    manager = _manager({"lane": job}, clock=_Clock())
    try:
        for repo in (REPO_A, REPO_B):
            manager.enqueue_trigger(repo, "webhook", "issues", "labeled")
            assert manager.workers[(repo, "lane")].wait_active(THREAD_HANDOFF_BOUND_SECONDS)
    finally:
        _stop(manager)

    assert github_api.waits == [60.0]
    assert github_api.paced[-1] == pytest.approx(60.0, abs=0.5)
    assert len(github_api.sent) == 3


def _read_through_the_session(batch: TriggerBatch) -> None:
    """A round that reads one listing through the GitHub session."""
    get_github_session().rest("GET", f"/repos/{batch.repo}/issues")


@pytest.mark.parametrize(
    "job",
    [
        pytest.param(_read_through_the_session, id="the-session"),
        pytest.param(_comment_through_gh, id="gh"),
    ],
)
def test_the_last_rate_limit_of_a_request_holds_every_worker_until_its_wait_ends(
    github_api_and_gh: tuple[GitHubApiFake, ProcessFake],
    clock: ClockFake,
    monkeypatch: pytest.MonkeyPatch,
    job: Callable[[TriggerBatch], None],
) -> None:
    """The worker of REPO_A meets a secondary limit at each attempt of its request, through the
    session or through gh, so its round fails when its retries are spent. GitHub asked for at
    least 60 s with no request, so the request of REPO_B's worker that comes next waits too
    (#2523). Each wait moves the clock, as in production, so only the wait that the last refusal
    asks for can hold the request of REPO_B."""
    api, gh = github_api_and_gh
    api.route(
        "GET",
        f"/repos/{REPO_A}/issues",
        github_json(
            {"message": "You have exceeded a secondary rate limit."},
            status=403,
            headers={"retry-after": "60", **quota_headers(4000)},
        ),
    )
    api.route("GET", f"/repos/{REPO_B}/issues", github_json([]))
    gh.answer(lambda call: "POST" in call.argv, ProcessAnswer(returncode=1, stderr=SECONDARY))

    async def wait(_api: object, seconds: float) -> None:
        clock.sleep(seconds)

    monkeypatch.setattr(rate_limiter, "clock", clock_seam)
    monkeypatch.setattr(session_transport.SessionGitHubAPI, "sleep", wait)
    held: list[float] = []

    def lane(batch: TriggerBatch) -> None:
        if batch.repo == REPO_A:
            job(batch)
            return
        start = time.time()
        _read_through_the_session(batch)
        held.append(time.time() - start)

    manager = _manager({"lane": lane}, clock=_Clock())
    try:
        for repo in (REPO_A, REPO_B):
            manager.enqueue_trigger(repo, "webhook", "issues", "labeled")
            assert manager.workers[(repo, "lane")].wait_active(THREAD_HANDOFF_BOUND_SECONDS)
    finally:
        _stop(manager)

    attempts = [r for r in api.sent if r.url.path == f"/repos/{REPO_A}/issues"]
    attempts += [call for call in gh.calls if "POST" in call.argv]
    assert len(attempts) == DEFAULT_GH_MAX_RETRIES + 1
    assert len(held) == 1
    assert held[0] >= 59.0


# ── A job that fails each round ─────────────────────────────────────────────────────────────


def _failing_table(calls: list[str]) -> Any:
    def broken(**_: Any) -> JobOutcome:
        calls.append("intake")
        raise GitHubOperationError("the read failed")

    return build_stub_table({"intake": broken})


_CAUSE = "ci_infra"
_POLL = {("poll", "", ""): 1}
_WEBHOOK = {("webhook", "issues", "opened"): 1}


def test_a_job_that_failed_its_limit_of_rounds_does_not_run_until_its_input_changes(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    calls: list[str] = []
    table = _failing_table(calls)
    ledger = FailureLedger()
    caplog.set_level(logging.WARNING, logger="devops_cli.roadmap.run")

    def round_of(batch: Mapping[tuple[str, str, str], int], at: datetime) -> None:
        run_due_jobs(
            REPO_A,
            InMemoryRoadmapStore(),
            batch,
            table=table,
            data_dir=tmp_path,
            now=at,
            failures=ledger,
        )

    for step in range(DEFAULT_SERVICE_MAX_FAILED_ROUNDS):
        with pytest.raises(RoadmapRunError) as raised:
            round_of(_WEBHOOK if step == 0 else _POLL, START + timedelta(minutes=step))
        assert raised.value.error_code == "DEVOPS_CLI_ERROR"
    assert len(calls) == DEFAULT_SERVICE_MAX_FAILED_ROUNDS
    suspends = f"failed {DEFAULT_SERVICE_MAX_FAILED_ROUNDS} rounds in a row"
    assert len([r for r in caplog.records if suspends in r.getMessage()]) == 1

    # The poll that follows brings no new input: the job stays silent, and the round succeeds.
    round_of(_POLL, START + timedelta(minutes=10))
    round_of(_POLL, START + timedelta(minutes=15))
    assert len(calls) == DEFAULT_SERVICE_MAX_FAILED_ROUNDS

    # A webhook is new input, so the job runs again, and fails once more.
    with pytest.raises(RoadmapRunError) as raised:
        round_of(_WEBHOOK, START + timedelta(minutes=20))
    assert raised.value.error_code == "DEVOPS_CLI_ERROR"
    assert len(calls) == DEFAULT_SERVICE_MAX_FAILED_ROUNDS + 1


def test_the_ledger_takes_its_limit_of_failed_rounds_from_the_setting(
    config: Callable[..., Path],
) -> None:
    """Verify `service.max_failed_rounds` sets the failed rounds in a row that suspend a row, so
    the owner can tune it in the ConfigMap (#4802)."""
    config(service={"max_failed_rounds": 4})
    ledger = FailureLedger()
    for minute in range(3):
        ledger.failed(REPO_A, "stage", "a", _CAUSE, START + timedelta(minutes=minute))
    third = START + timedelta(minutes=2)
    assert (ledger.limit, ledger.suspended(REPO_A, "stage", "a", third)) == (4, False)
    fourth = START + timedelta(minutes=3)
    ledger.failed(REPO_A, "stage", "a", _CAUSE, fourth)
    assert ledger.suspended(REPO_A, "stage", "a", fourth)


def test_a_success_clears_the_record_of_failed_rounds() -> None:
    ledger = FailureLedger(limit=2)
    ledger.failed(REPO_A, "intake", "a", _CAUSE, START)
    ledger.succeeded(REPO_A, "intake")
    ledger.failed(REPO_A, "intake", "a", _CAUSE, START)
    assert not ledger.suspended(REPO_A, "intake", "a", START)
    ledger.failed(REPO_A, "intake", "a", _CAUSE, START)
    assert ledger.suspended(REPO_A, "intake", "a", START)
    assert not ledger.suspended(REPO_A, "intake", "b", START)
    assert not ledger.suspended(REPO_B, "intake", "a", START)


# ── A stop is not a failed round (#2753) ───────────────────────────────────────────────────


def _stopping() -> RoadmapRunError:
    return stop_error()


class _Rounds:
    """Rounds of one `intake` row over one ledger. The row raises the next error of `errors`
    and succeeds when none is left; `calls` counts each time the row ran."""

    def __init__(self, *errors: Exception, limit: int = DEFAULT_SERVICE_MAX_FAILED_ROUNDS) -> None:
        self.errors = list(errors)
        self.calls = 0
        self.ledger = FailureLedger(limit=limit)
        self._minutes = 0

    def _intake(self, **_: Any) -> JobOutcome:
        self.calls += 1
        if self.errors:
            raise self.errors.pop(0)
        return JobOutcome()

    def poll(self, tmp_path: Path) -> None:
        """One round that a poll starts, where the input of the job is the same each time."""
        self._minutes += 1
        run_due_jobs(
            REPO_A,
            InMemoryRoadmapStore(),
            _POLL,
            table=build_stub_table({"intake": self._intake}),
            data_dir=tmp_path,
            now=START + timedelta(minutes=self._minutes),
            failures=self.ledger,
        )

    def fail(self, tmp_path: Path) -> None:
        """One round that is meant to end with its error."""
        with pytest.raises(RoadmapRunError) as raised:
            self.poll(tmp_path)
        assert raised.value.error_code == "DEVOPS_CLI_ERROR"


def test_three_rounds_that_a_stop_ends_do_not_suspend_the_row_and_the_next_round_runs(
    tmp_path: Path,
) -> None:
    rounds = _Rounds(*(_stopping() for _ in range(DEFAULT_SERVICE_MAX_FAILED_ROUNDS)))
    for _ in range(DEFAULT_SERVICE_MAX_FAILED_ROUNDS):
        rounds.fail(tmp_path)

    rounds.poll(tmp_path)

    assert rounds.calls == DEFAULT_SERVICE_MAX_FAILED_ROUNDS + 1
    assert _suspended_metric() == 0


def _caused_by(cause: Exception) -> Exception:
    wrapped = RoadmapRefineError("the round ended")
    wrapped.__cause__ = cause
    return wrapped


@pytest.mark.parametrize(
    ("make_error", "counts"),
    [
        pytest.param(lambda: _caused_by(_stopping()), False, id="the stop is the cause"),
        pytest.param(
            lambda: ExceptionGroup("g", [_stopping(), _stopping()]), False, id="stops only"
        ),
        pytest.param(
            lambda: ExceptionGroup("g", [_stopping(), GitHubOperationError("read")]),
            True,
            id="a stop and a real failure",
        ),
        pytest.param(lambda: _caused_by(GitHubOperationError("read")), True, id="a real cause"),
    ],
)
def test_a_stop_in_the_cause_chain_or_in_a_group_is_a_stop_only_when_no_real_failure_is_with_it(
    tmp_path: Path, make_error: Callable[[], Exception], counts: bool
) -> None:
    """With a limit of 1, a failure that counts suspends the row at once."""
    rounds = _Rounds(make_error(), limit=1)
    rounds.fail(tmp_path)

    rounds.poll(tmp_path)

    assert rounds.calls == (1 if counts else 2)


def test_a_stop_between_two_failures_keeps_the_count_of_the_row(tmp_path: Path) -> None:
    """With a limit of 2: the count is 1, the stop leaves it, and the next failure makes 2 and
    suspends the row. Counted, the stop would suspend it a round sooner; cleared, a round later."""
    rounds = _Rounds(
        GitHubOperationError("read"), _stopping(), GitHubOperationError("read"), limit=2
    )
    for _ in range(3):
        rounds.fail(tmp_path)

    rounds.poll(tmp_path)

    assert rounds.calls == 3
    assert _suspended_metric() == 1


def test_the_line_that_suspends_a_row_names_the_cause_of_each_round(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.WARNING, logger="devops_cli.roadmap.run")
    rounds = _Rounds(
        GitHubOperationError("read"),
        RoadmapRefineError("model"),
        GitHubOperationError("write"),
        limit=3,
    )
    for _ in range(3):
        rounds.fail(tmp_path)

    (line,) = [r.getMessage() for r in caplog.records if "rounds in a row" in r.getMessage()]
    assert "(causes: ci_infra, ci_infra, ci_infra)" in line


def test_a_round_that_an_earlier_process_counted_keeps_its_cause(tmp_path: Path) -> None:
    record = tmp_path / CONST_SERVICE_FAILURES_FILENAME
    before = FailureLedger(record=record)
    for _ in range(2):
        before.failed(REPO_A, "intake", "a", _CAUSE, START)

    after = FailureLedger(record=record)
    after.failed(REPO_A, "intake", "a", "RoadmapRefineError", START)

    assert after.causes(REPO_A, "intake") == (_CAUSE, _CAUSE, "RoadmapRefineError")


def test_a_failure_on_new_input_starts_the_causes_again_and_a_success_clears_them() -> None:
    ledger = FailureLedger(limit=2)
    ledger.failed(REPO_A, "intake", "a", "GitHubOperationError", START)
    ledger.failed(REPO_A, "intake", "a", "GitHubOperationError", START)
    ledger.failed(REPO_A, "intake", "b", "RoadmapRefineError", START)
    new_input = ledger.causes(REPO_A, "intake")
    ledger.succeeded(REPO_A, "intake")

    assert (new_input, ledger.causes(REPO_A, "intake")) == (("RoadmapRefineError",), ())


_KEPT_RECORD = TypeAdapter(list[tuple[str, str, int, str, list[str], str | None]])
"""The type of the entries that the ledger writes: the causes are the fifth field (#3493), and the
time of the next probe round is the sixth (#4065)."""


def test_the_failure_file_of_an_earlier_version_loads_and_the_ledger_writes_causes(
    tmp_path: Path,
) -> None:
    record = tmp_path / CONST_SERVICE_FAILURES_FILENAME
    record.write_text(json.dumps([[REPO_A, "refine", 3, "abc"]]), encoding="utf-8")

    kept = FailureLedger(limit=3, record=record)
    assert kept.suspended(REPO_A, "refine", "abc", START)
    assert (
        _gauge(
            CONST_SERVICE_METRIC_JOB_SUSPENDED,
            {"repo": REPO_A, "row": "refine", "class": "unknown"},
        )
        == 1
    )

    kept.failed(REPO_B, "implement", "x", "ServiceStoppingError", START)
    assert _KEPT_RECORD.validate_json(record.read_bytes()) == [
        (REPO_A, "refine", 3, "abc", [], None),
        (REPO_B, "implement", 1, "x", ["ServiceStoppingError"], None),
    ]


# ── A restart ───────────────────────────────────────────────────────────────────────────────


@pytest.mark.usefixtures("clock")
def test_a_restart_keeps_the_halt_the_shared_windows_and_the_failure_ledger(
    tmp_path: Path,
) -> None:
    """The first Service sends 60 requests in a round that GitHub refuses, and a job fails its
    limit of rounds. The pod restarts against the same Valkey server and volume: the new process
    still sees the halt, the 60 requests in the shared window and the suspended job (#2474, #4563)."""
    clock = _Clock()
    volume = service_state_dir(tmp_path)
    server = _shared_server()

    def refused(batch: TriggerBatch) -> None:
        assert first.windows is not None
        _send(first.windows, 60)
        raise _suspended()

    first = _manager({"lane": refused}, clock=clock, volume=volume, server=server)
    try:
        first.enqueue_trigger(REPO_A, "webhook", "issues", "labeled")
        assert first.workers[(REPO_A, "lane")].wait_active(THREAD_HANDOFF_BOUND_SECONDS)
    finally:
        _stop(first)

    calls: list[str] = []
    table = _failing_table(calls)
    ledger = volume / CONST_SERVICE_FAILURES_FILENAME
    for step in range(DEFAULT_SERVICE_MAX_FAILED_ROUNDS):
        with pytest.raises(RoadmapRunError) as raised:
            run_due_jobs(
                REPO_A,
                InMemoryRoadmapStore(),
                _WEBHOOK if step == 0 else _POLL,
                table=table,
                data_dir=tmp_path,
                now=START + timedelta(minutes=step),
                failures=FailureLedger(record=ledger),
            )
        assert raised.value.error_code == "DEVOPS_CLI_ERROR"

    # The new process's metrics start empty.
    GLOBAL_METRICS.reset()
    restarted = _manager({"lane": refused}, clock=clock, volume=volume, server=server)
    _stop(restarted)
    run_due_jobs(
        REPO_A,
        InMemoryRoadmapStore(),
        _POLL,
        table=table,
        data_dir=tmp_path,
        now=START + timedelta(minutes=10),
        failures=FailureLedger(record=ledger),
    )

    assert restarted.windows is not None
    assert (
        restarted.pause.halted(),
        _refusal_metric(),
        restarted.windows.spent(),
        len(calls),
        _suspended_metric(),
    ) == (True, 1, 60, DEFAULT_SERVICE_MAX_FAILED_ROUNDS, 1)


@pytest.mark.parametrize(
    ("name", "start"),
    [
        pytest.param(CONST_SERVICE_FAILURES_FILENAME, service_jobs, id="ledger"),
    ],
)
def test_a_record_that_cannot_be_read_stops_the_start_and_names_the_file(
    tmp_path: Path, name: str, start: Callable[[Path], object]
) -> None:
    """Read as empty, the record would let the Service send again what it held back (#2474)."""
    volume = service_state_dir(tmp_path)
    volume.mkdir(parents=True)
    (volume / name).write_text("{not json", encoding="utf-8")

    with pytest.raises(RoadmapRunError) as raised:
        start(volume)

    assert raised.value.details == {"path": str(volume / name)}


# ── What the Service reports (#2475) ────────────────────────────────────────────────────────


def _gauge(name: str, labels: dict[str, str] | None = None) -> float:
    return GLOBAL_METRICS.get_gauge_value(name, labels=labels)


def _suspended_metric() -> float:
    return _gauge(
        CONST_SERVICE_METRIC_JOB_SUSPENDED, {"repo": REPO_A, "row": "intake", "class": "ci_infra"}
    )


def _budget_report() -> tuple[float, float, float]:
    """The window limit and spent requests as gauges, and the holds counted."""
    return (
        _gauge(CONST_SERVICE_METRIC_BUDGET_LIMIT),
        _gauge(CONST_SERVICE_METRIC_BUDGET_SPENT),
        GLOBAL_METRICS.get_counter_value(CONST_SERVICE_METRIC_BUDGET_HOLDS),
    )


def test_the_shared_windows_report_limit_spent_and_holds(clock: ClockFake) -> None:
    """The gauges follow the shared window and a hold counts once when a wait begins."""
    windows = _windows(_shared_server(), 2, clock=clock)
    _send(windows, 2)
    windows.close()
    with pytest.raises(exceptions.ServiceStoppingError, match="does not wait"):
        windows.admit()
    assert _budget_report() == (2.0, 2.0, 1.0)


def test_a_job_reports_its_suspension_until_new_input_or_a_success_ends_it() -> None:
    """The gauge of a job is 1 once it failed its limit of rounds in a row, 0 when it fails on
    new input, whose count starts again at 1, and 0 after a success."""
    ledger = FailureLedger(limit=2)
    seen: list[float] = []
    for current in ("a", "a", "b", "b"):
        ledger.failed(REPO_A, "intake", current, _CAUSE, START)
        seen.append(_suspended_metric())
    ledger.succeeded(REPO_A, "intake")
    seen.append(_suspended_metric())

    assert seen == [0, 1, 0, 1, 0]


@pytest.mark.parametrize(
    ("source", "event", "action"),
    [("webhook", "issues", "labeled"), ("poll", "", "")],
    ids=["webhook", "poll"],
)
def test_each_github_request_of_a_round_names_the_workers_repository_and_its_job_row(
    tmp_path: Path, source: str, event: str, action: str
) -> None:
    """A worker's round runs in the scope of its repository, one of `service.repos`, and of the
    loop that started it, `webhook` or `poll`; each job row runs in the scope of its row. So no
    request of a round counts as `other` (#6012). A request outside a worker names neither
    (#2475)."""
    seen: list[dict[str, str]] = []

    def row(**_: Any) -> JobOutcome:
        seen.append(request_labels())
        return JobOutcome()

    table = build_stub_table({"intake": row, "refine": row})

    def lane(batch: TriggerBatch) -> None:
        seen.append(request_labels())
        run_due_jobs(batch.repo, InMemoryRoadmapStore(), batch, table=table, data_dir=tmp_path)

    manager = _manager({"lane": lane}, clock=_Clock())
    try:
        manager.enqueue_trigger(REPO_A, source, event, action)
        assert wait_until(lambda: len(seen) == 3)
        assert manager.workers[(REPO_A, "lane")].wait_active(THREAD_HANDOFF_BOUND_SECONDS)
    finally:
        _stop(manager)

    assert (seen, request_labels()) == (
        [
            {"repo": REPO_A, "row": source},
            {"repo": REPO_A, "row": "intake"},
            {"repo": REPO_A, "row": "refine"},
        ],
        {"repo": "other", "row": "other"},
    )


def test_a_round_with_a_webhook_and_a_poll_names_the_webhook() -> None:
    """A webhook that joins a pending poll makes the round's own reads count under `webhook`, as
    the round also runs for the delivery (#6012)."""
    seen: list[dict[str, str]] = []
    gate = threading.Event()

    def lane(_batch: TriggerBatch) -> None:
        seen.append(request_labels())
        gate.wait(THREAD_HANDOFF_BOUND_SECONDS)

    manager = _manager({"lane": lane}, clock=_Clock())
    try:
        manager.enqueue_trigger(REPO_A, "poll", "", "")
        assert wait_until(lambda: len(seen) == 1)
        manager.enqueue_trigger(REPO_A, "poll", "", "")
        manager.enqueue_trigger(REPO_A, "webhook", "issues", "labeled")
        gate.set()
        assert wait_until(lambda: len(seen) == 2)
        assert manager.workers[(REPO_A, "lane")].wait_active(THREAD_HANDOFF_BOUND_SECONDS)
    finally:
        gate.set()
        _stop(manager)

    assert [labels["row"] for labels in seen] == ["poll", "webhook"]


def test_a_scoped_update_names_the_webhook_loop() -> None:
    """A scoped update runs only for a webhook delivery, so the requests that it sends outside the
    row of its job count under `webhook` (#6012)."""
    seen: list[dict[str, str]] = []
    manager = _manager({"lane": lambda _batch: None}, clock=_Clock())
    try:
        assert manager.enqueue_scoped(REPO_A, "lane", lambda: seen.append(request_labels()))
        assert wait_until(lambda: len(seen) == 1)
    finally:
        _stop(manager)

    assert seen == [{"repo": REPO_A, "row": "webhook"}]


def test_budget_wait_is_observed_in_request_windows_admit(
    otlp: Any,
) -> None:
    """`RequestWindows.admit` observes admission duration in `devops_cli_service_budget_wait_seconds` (#9216)."""
    from devops_cli.github.request_scope import request_scope
    from devops_cli.telemetry.instruments import SERVICE_BUDGET_WAIT_SECONDS

    client = valkey_client_on(FakeServer())
    windows = RequestWindows(
        client,
        installation="42",
        limits=RequestLimits(per_hour=500, content_per_minute=60, content_per_hour=400),
    )

    with request_scope(repo=REPO_A, row="watch"):
        windows.admit()

    points = [
        (
            {a["key"]: next(iter(a["value"].values())) for a in dp["attributes"]},
            int(dp["count"]),
            float(dp["sum"]),
        )
        for m in otlp.metrics
        if m["name"] == SERVICE_BUDGET_WAIT_SECONDS.name
        for dp in m["exponentialHistogram"]["dataPoints"]
    ]
    assert len(points) == 1
    attrs, count, total = points[0]
    assert attrs == {"row": "watch"}
    assert count == 1
    assert total > 0.0
