"""A webhook delivery makes its rows due in the sweep that it creates (#11132).

Each test delivers a signed webhook to the route of the Service, reads the `roadmap-sweep`
Workflow that the route made on the fake cluster, and runs the command of the WorkflowTemplate in
process with the parameters of that Workflow. So a test covers the whole path of an event: the
route, the Workflow, the template and the command. The rows of the sweep are stubs.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import re
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
import yaml
from fakeredis import FakeServer, FakeValkey
from fastapi import FastAPI
from fastapi.testclient import TestClient

from devops_cli.config.constants import (
    CONST_GH_WEBHOOK_DELIVERY_HEADER,
    CONST_GH_WEBHOOK_EVENT_HEADER,
    CONST_GH_WEBHOOK_SIGNATURE_HEADER,
    CONST_GH_WEBHOOK_SIGNATURE_PREFIX,
)
from devops_cli.exceptions import GitOperationError
from devops_cli.github.repo_ref import RepoRef, ServiceRow
from devops_cli.roadmap import pause, sweep
from devops_cli.roadmap.run import INTAKE_ROWS, FailureLedger, JobOutcome
from devops_cli.roadmap.shared_state import SENTINEL_KEY, DeliveryMarks
from devops_cli.roadmap.state_stores import ScheduleStore
from devops_cli.roadmap.stores.store import CloseReason
from devops_cli.server.routes.webhooks import create_webhook_router, roadmap_consumer
from devops_cli.valkey.cache import ValkeyCacheTier, install_roadmap_state_tier
from tests.support.fakes.kubernetes import FakeCluster
from tests.support.fakes.roadmap_store import InMemoryRoadmapStore
from tests.support.fakes.valkey import valkey_client_on
from tests.support.paths import REPO_ROOT
from tests.support.roadmap_run import REPO

pytestmark = pytest.mark.usefixtures("keyring_store", "roadmap_store", "shared_valkey")

SECRET = "secret-1"
OTHER = "example/not-in-the-service"
ROWS_OF_THE_TABLE = sweep.SWEEP_ROWS
ROWS = tuple(row.name for row in ROWS_OF_THE_TABLE)
WORKFLOWS = ("argoproj.io", "v1alpha1", "workflows")
KUBERNETES_NAME = re.compile(r"[a-z0-9]([-a-z0-9]*[a-z0-9])?")
TEXT = "text-of-the-comment"

type Runner = Callable[..., JobOutcome]


@dataclass
class _Service:
    """The Service as the route reaches it: it manages two repositories, and `service.repos` holds
    one of them."""

    bot_login: str | None = "devops-cli-service[bot]"
    webhook_secret: str = SECRET
    managed_repos: tuple[str, ...] = (REPO, OTHER)
    config: SimpleNamespace = field(default_factory=SimpleNamespace)
    configured_repos: frozenset[RepoRef] = frozenset({RepoRef(REPO)})
    delivery_cache: DeliveryMarks = field(default_factory=lambda: DeliveryMarks(None))

    def is_draining(self) -> bool:
        return False


@pytest.fixture
def webhooks() -> Iterator[TestClient]:
    service = _Service()
    app = FastAPI()
    app.include_router(create_webhook_router(service, consumers=(roadmap_consumer(service),)))
    with TestClient(app) as client:
        yield client


@pytest.fixture(autouse=True)
def state(valkey_server: FakeServer) -> Iterator[FakeValkey]:
    """`valkey-roadmap` as the sweep pod reaches it: the lock, the schedule and the ledger."""
    client = valkey_client_on(valkey_server)
    install_roadmap_state_tier(ValkeyCacheTier(client))
    reader = FakeValkey(server=valkey_server, decode_responses=True)
    reader.set(SENTINEL_KEY, "1")
    yield reader
    install_roadmap_state_tier(None)
    client.close()


@pytest.fixture
def faults() -> set[str]:
    """The rows that fail in a sweep."""
    return set()


@pytest.fixture
def ran(monkeypatch: pytest.MonkeyPatch, tmp_path: Path, faults: set[str]) -> list[str]:
    """The rows that a sweep ran, in order. Each row is a stub."""
    seen: list[str] = []

    def runner(name: str) -> Runner:
        def run(**_: Any) -> JobOutcome:
            seen.append(name)
            if name in faults:
                raise GitOperationError("The Kubernetes API refused the call.")
            return JobOutcome()

        return run

    monkeypatch.setenv("DEVOPS_CLI_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("DEVOPS_CLI_SERVICE_REPOS", json.dumps([REPO]))
    rows = tuple(
        replace(row, runner=runner(row.name), needs_clone=False, due_rule=None)
        for row in sweep.SWEEP_ROWS
    )
    monkeypatch.setattr(sweep, "SWEEP_ROWS", rows)
    return seen


def _fresh(*names: str) -> None:
    """Give each row of `names` its last success now, so it is not due by its interval."""
    for name in names:
        ScheduleStore().record_success(REPO, name, datetime.now(UTC), Path("unused"))


def _payload(action: str, *, repo: str = REPO, **parts: Any) -> dict[str, Any]:
    return {
        "repository": {"full_name": repo, "private": False},
        "action": action,
        "sender": {"login": "alice"},
        **parts,
    }


def _labeled(label: str = "status/ready", **parts: Any) -> dict[str, Any]:
    issue = {"number": 7, "title": "A title", "labels": [{"name": label}]}
    return _payload("labeled", issue=issue, label={"name": label}, **parts)


def _comment(body: str, association: str = "MEMBER") -> dict[str, Any]:
    comment = {"body": body, "author_association": association}
    return _payload("created", issue={"number": 7}, comment=comment)


def _deliver(client: TestClient, event: str, payload: dict[str, Any], delivery: str = "d-1") -> int:
    """Send `payload` as a signed delivery and return the HTTP status."""
    body = json.dumps(payload).encode()
    digest = hmac.new(SECRET.encode(), body, hashlib.sha256).hexdigest()
    reply = client.post(
        "/webhooks/github",
        content=body,
        headers={
            "Content-Type": "application/json",
            CONST_GH_WEBHOOK_EVENT_HEADER: event,
            CONST_GH_WEBHOOK_DELIVERY_HEADER: delivery,
            CONST_GH_WEBHOOK_SIGNATURE_HEADER: f"{CONST_GH_WEBHOOK_SIGNATURE_PREFIX}{digest}",
        },
    )
    return int(reply.status_code)


def _workflows(cluster: FakeCluster) -> list[dict[str, Any]]:
    return cluster.custom_objects.objects.get(WORKFLOWS, [])


def _started(workflow: dict[str, Any]) -> None:
    """Set the status that the controller gives a Workflow that has its pod."""
    workflow["status"] = {"phase": "Running", "startedAt": "2026-12-23T10:00:00Z"}


def _template() -> dict[str, Any]:
    path = REPO_ROOT / "k8s" / "devops" / "workflowtemplate-roadmap-sweep.yaml"
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def _filled(text: str, workflow: dict[str, Any] | None = None) -> str:
    """`text` of the template with the parameters of `workflow`, or with the defaults of the
    template, as the CronWorkflow gives them."""
    given = _template()["spec"]["arguments"]["parameters"]
    if workflow is not None:
        given = [*given, *workflow["spec"]["arguments"]["parameters"]]
    values = {parameter["name"]: parameter["value"] for parameter in given}
    return re.sub(r"\{\{workflow\.parameters\.(\w+)\}\}", lambda m: values[m[1]], text)


def _run_sweep(cli: Callable[..., Any], workflow: dict[str, Any] | None = None) -> Any:
    """Run the container of the template with the parameters of `workflow`."""
    container = _template()["spec"]["templates"][0]["container"]
    env = {
        entry["name"]: _filled(entry["value"], workflow)
        for entry in container["env"]
        if "workflow.parameters" in entry.get("value", "")
    }
    return cli(*(_filled(arg, workflow) for arg in container["args"]), env=env)


def _suspend(cli: Callable[..., Any], ran: list[str], faults: set[str], row: str) -> None:
    """Fail `row` in scheduled sweeps up to its limit, so the ledger suspends it. The other rows
    are fresh. The row still fails after this call."""
    _fresh(*(name for name in ROWS if name != row))
    faults.add(row)
    for _ in range(FailureLedger().limit):
        assert _run_sweep(cli).exit_code == 1
    ran.clear()


# ── The rows of an event ──────────────────────────────────────────────────────


@pytest.mark.parametrize(
    ("event", "payload", "rows"),
    [
        ("issues", _labeled(), {"implement", "stage", "inherit", "refine"}),
        ("issues", _payload("closed", issue={"number": 7}), {"implement", "stage", "cleanup"}),
        (
            "pull_request",
            _payload("closed", pull_request={"number": 9}),
            {"implement", "stage", "cleanup"},
        ),
        ("issue_comment", _comment("implement: retry"), {"implement"}),
        ("issue_comment", _comment(TEXT), {"refine"}),
        ("release", _payload("published"), {"release_comments"}),
        ("check_suite", _payload("completed"), set()),
    ],
    ids=["labeled", "closed", "plan", "retry", "reply", "release", "check-suite"],
)
def test_a_signed_delivery_runs_the_rows_of_its_event_and_no_other_row(
    webhooks: TestClient,
    cluster: FakeCluster,
    cli: Callable[..., Any],
    ran: list[str],
    event: str,
    payload: dict[str, Any],
    rows: set[str],
) -> None:
    """Each row is fresh, so only the event makes a row due."""
    _fresh(*ROWS)
    assert _deliver(webhooks, event, payload) == 202
    (workflow,) = _workflows(cluster)

    result = _run_sweep(cli, workflow)

    assert (result.exit_code, set(ran), len(ran)) == (0, rows, len(rows)), result.output


def test_the_rows_of_the_event_run_before_the_rows_that_are_due_by_their_interval(
    webhooks: TestClient,
    cluster: FakeCluster,
    cli: Callable[..., Any],
    ran: list[str],
) -> None:
    """No row has a last success, so each row is due. When the deadline ends the sweep, the rows
    of the event have run."""
    _deliver(webhooks, "issue_comment", _comment(TEXT))
    (workflow,) = _workflows(cluster)

    _run_sweep(cli, workflow)

    assert ran == ["refine", *(name for name in ROWS if name != "refine")]


def test_a_comment_of_an_author_with_no_write_access_creates_no_workflow(
    webhooks: TestClient, cluster: FakeCluster
) -> None:
    _deliver(webhooks, "issue_comment", _comment("implement: retry", association="NONE"))

    assert _workflows(cluster) == []


def test_a_trusted_comment_starts_a_suspended_row_and_a_scheduled_sweep_does_not(
    webhooks: TestClient,
    cluster: FakeCluster,
    cli: Callable[..., Any],
    ran: list[str],
    faults: set[str],
    roadmap_store: InMemoryRoadmapStore,
) -> None:
    """The comment is new input for the row (#2754). The row still fails, so it runs for its limit
    of rounds, and then the ledger suspends it again."""
    _suspend(cli, ran, faults, "implement")
    _run_sweep(cli)
    assert ran == []

    issue = roadmap_store.seed_issue("An item")
    roadmap_store.seed_comment(
        issue, "implement: retry", author_login="alice", author_association="MEMBER"
    )
    _deliver(webhooks, "issue_comment", _comment("implement: retry"))
    _run_sweep(cli, _workflows(cluster)[0])
    assert ran == ["implement"]

    for _ in range(FailureLedger().limit + 1):
        _run_sweep(cli)
    assert ran == ["implement"] * FailureLedger().limit


@pytest.mark.parametrize(
    ("event", "payload", "row"),
    [
        ("pull_request", _payload("closed", pull_request={"number": 9}), "stage"),
        ("issues", _payload("closed", issue={"number": 7}), "implement"),
        ("issues", _labeled("triage"), "stage"),
        ("release", _payload("published"), "release_comments"),
    ],
    ids=["closed-pull", "closed-issue", "label-of-a-form", "release"],
)
def test_an_event_that_is_no_trusted_comment_starts_no_suspended_row(
    webhooks: TestClient,
    cluster: FakeCluster,
    cli: Callable[..., Any],
    ran: list[str],
    faults: set[str],
    event: str,
    payload: dict[str, Any],
    row: str,
) -> None:
    """An account with no write access can close its own issue or pull request, and the labels of an
    issue form are labels that the author adds. The suspended row waits for its retry time, and
    the other rows of the event run. The row `intake` is different: its due rule reads the changes
    of the issues."""
    _suspend(cli, ran, faults, row)
    _deliver(webhooks, event, payload)
    (workflow,) = _workflows(cluster)
    others = {
        each.name
        for each in sweep.SWEEP_ROWS
        if each.name != row
        and sweep.SWEEP_EVENTS[f"{event}.{payload['action']}"] in each.batch_keys
    }

    result = _run_sweep(cli, workflow)

    assert (result.exit_code, set(ran)) == (0, others), result.output


def test_a_changed_issue_is_new_input_for_a_suspended_intake_row(
    webhooks: TestClient,
    cluster: FakeCluster,
    cli: Callable[..., Any],
    ran: list[str],
    faults: set[str],
    roadmap_store: InMemoryRoadmapStore,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The row `intake` has its due rule here, and no other row has one. So `intake` reads the
    changes of the issues since its last success, and a close by an account with no write access
    starts it. The row only submits its unit."""
    (intake,) = INTAKE_ROWS
    assert [row.name for row in ROWS_OF_THE_TABLE if row.due_rule] == [intake.name]
    rows = tuple(
        replace(row, due_rule=intake.due_rule) if row.name == intake.name else row
        for row in sweep.SWEEP_ROWS
    )
    monkeypatch.setattr(sweep, "SWEEP_ROWS", rows)
    issue = roadmap_store.seed_issue("An item")
    a_day_ago = datetime.now(UTC) - timedelta(days=1)
    ScheduleStore().record_success(REPO, intake.name, a_day_ago, Path("unused"))
    _suspend(cli, ran, faults, intake.name)
    _run_sweep(cli)
    assert ran == []

    roadmap_store.as_actor("stranger").close_by_hand(issue, CloseReason.COMPLETED)
    _deliver(webhooks, "issues", _payload("closed", issue={"number": issue}))
    _run_sweep(cli, _workflows(cluster)[0])

    assert set(ran) == {"implement", "stage", "cleanup", intake.name}


# ── The Workflow of an event ──────────────────────────────────────────────────


def test_the_workflow_holds_a_name_of_a_fixed_list_and_no_text_of_the_payload(
    webhooks: TestClient, cluster: FakeCluster
) -> None:
    """A comment, a title, a label, a login and a delivery id are data from outside."""
    _deliver(webhooks, "issue_comment", _comment(TEXT), "delivery-id-from-outside")
    _deliver(webhooks, "issues", _labeled("label-from-outside"), "delivery-id-from-outside-2")
    for workflow in _workflows(cluster):
        _started(workflow)
    _deliver(webhooks, "issues", _payload("$(id)", issue={"number": 7}), "delivery-3")

    made = _workflows(cluster)
    assert [workflow["spec"]["arguments"]["parameters"] for workflow in made] == [
        [
            {"name": "repo", "value": REPO},
            {"name": "lock", "value": REPO.replace("/", ".")},
            {"name": "event", "value": event},
        ]
        for event in ("issue_comment.reply", "issues.labeled", "")
    ]
    assert [workflow["metadata"]["labels"]["roadmap.devops-cli/event"] for workflow in made] == [
        "issue_comment.reply",
        "issues.labeled",
        "",
    ]
    written = json.dumps(made)
    for outside in (TEXT, "A title", "label-from-outside", "alice", "$(id)", "from-outside"):
        assert outside not in written


def test_the_mutex_of_a_webhook_sweep_has_the_lock_name_of_its_repository(
    webhooks: TestClient, cluster: FakeCluster
) -> None:
    """ADR 0022, section 4: `<row>-<owner>.<name>`, which holds no `/`."""
    _deliver(webhooks, "issues", _labeled())
    (mutex,) = _template()["spec"]["synchronization"]["mutexes"]

    name = _filled(mutex["name"], _workflows(cluster)[0])

    assert name == RepoRef(REPO).lock_name(ServiceRow.SWEEP)


def test_two_events_in_one_tick_make_two_workflows_and_a_repeated_delivery_makes_none(
    cluster: FakeCluster,
) -> None:
    """The name holds a hash of the event and of the delivery id, so it stays valid."""
    longest_repo = f"{'o' * 39}/{'n' * 100}"
    at = datetime(2026, 12, 23, 10, 1, tzinfo=UTC)

    def submit(event: str, delivery: str) -> sweep.SweepSubmitResult:
        made = sweep.submit_sweep_workflow(longest_repo, event=event, delivery=delivery, now=at)
        for workflow in _workflows(cluster):
            _started(workflow)
        return made

    labeled = submit("issues.labeled", "d-1")
    closed = submit("issues.closed", "d-2")
    again = submit("issues.labeled", "d-1")
    second = submit("issues.labeled", "d-3")

    names = [name for name in (labeled.created, closed.created, second.created) if name]
    assert len(set(names)) == 3
    assert again.existed == labeled.created
    assert [name for name in names if len(name) > 63 or not KUBERNETES_NAME.fullmatch(name)] == []


def test_a_burst_of_one_event_joins_the_sweep_that_has_no_pod(
    webhooks: TestClient, cluster: FakeCluster
) -> None:
    """The first sweep has its pod, and it can be past the row of the event. The next delivery
    makes one sweep that waits for the mutex. The other deliveries join that sweep, because it
    reads GitHub after each of them."""
    _deliver(webhooks, "issues", _labeled(), "d-0")
    _started(_workflows(cluster)[0])

    statuses = {_deliver(webhooks, "issues", _labeled(), f"d-{n}") for n in range(1, 50)}

    assert (statuses, len(_workflows(cluster))) == ({202}, 2)


def test_a_delivery_with_no_event_joins_each_sweep_that_has_no_pod(
    webhooks: TestClient, cluster: FakeCluster
) -> None:
    """Each sweep runs the rows that are due by their interval, so a sweep with an event does the
    work of a sweep with none. The reverse is not true."""
    _deliver(webhooks, "issues", _labeled(), "d-1")
    _deliver(webhooks, "check_suite", _payload("completed"), "d-2")
    assert len(_workflows(cluster)) == 1

    _started(_workflows(cluster)[0])
    _deliver(webhooks, "check_suite", _payload("completed"), "d-3")
    _deliver(webhooks, "issues", _labeled(), "d-4")
    assert len(_workflows(cluster)) == 3


def test_a_repository_that_is_not_in_the_service_repositories_gets_no_sweep(
    webhooks: TestClient, cluster: FakeCluster
) -> None:
    assert _deliver(webhooks, "issues", _labeled(repo=OTHER)) == 202

    assert _workflows(cluster) == []


# ── The lock ──────────────────────────────────────────────────────────────────


def _hold_lock(state: FakeValkey, milliseconds: int) -> None:
    """Hold the sweep lock of the repository, as another sweep does."""
    state.set(sweep.sweep_lock_key(REPO), "another-sweep", px=milliseconds)


def test_the_rows_of_an_event_run_after_the_other_sweep_frees_the_lock(
    webhooks: TestClient,
    cluster: FakeCluster,
    cli: Callable[..., Any],
    ran: list[str],
    state: FakeValkey,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(sweep, "SWEEP_EVENT_LOCK_POLL_SECONDS", 0.05)
    _fresh(*ROWS)
    _deliver(webhooks, "issue_comment", _comment("implement: retry"))
    _hold_lock(state, 300)

    result = _run_sweep(cli, _workflows(cluster)[0])

    assert (result.exit_code, ran) == (0, ["implement"]), result.output


def test_a_sweep_with_no_event_does_not_wait_for_the_lock(
    cli: Callable[..., Any],
    ran: list[str],
    state: FakeValkey,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(sweep, "SWEEP_EVENT_LOCK_WAIT_SECONDS", 600.0)
    _hold_lock(state, 60_000)

    result = cli("roadmap", "sweep", "--repo", REPO)

    assert (result.exit_code, ran) == (0, [])
    assert "sweep lock held" in result.output


def test_a_sweep_that_waited_its_full_time_names_the_event_in_a_warning(
    webhooks: TestClient,
    cluster: FakeCluster,
    cli: Callable[..., Any],
    ran: list[str],
    state: FakeValkey,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    monkeypatch.setattr(sweep, "SWEEP_EVENT_LOCK_POLL_SECONDS", 0.02)
    monkeypatch.setattr(sweep, "SWEEP_EVENT_LOCK_WAIT_SECONDS", 0.05)
    _deliver(webhooks, "issue_comment", _comment("implement: retry"))
    _hold_lock(state, 60_000)

    result = _run_sweep(cli, _workflows(cluster)[0])

    assert (result.exit_code, ran) == (0, [])
    warnings = [r.getMessage() for r in caplog.records if r.name == sweep.__name__]
    assert len(warnings) == 1
    assert "issue_comment.retry" in warnings[0]
    assert REPO in warnings[0]


def test_a_sweep_during_the_maintenance_pause_runs_its_rows_and_names_the_event(
    webhooks: TestClient, cluster: FakeCluster, cli: Callable[..., Any], ran: list[str]
) -> None:
    """The Service creates the sweep of an event during the pause too, and no later sweep knows the
    event. The sweep creates no unit, so its line names the event (#11130)."""
    now = datetime.now(UTC)
    pause.pause_service((now + timedelta(hours=1)).isoformat(), now=now)
    assert _deliver(webhooks, "issue_comment", _comment("implement: retry")) == 202

    result = _run_sweep(cli, _workflows(cluster)[0])

    assert (result.exit_code, ran[0], sorted(ran)) == (0, "implement", sorted(ROWS))
    assert "issue_comment.retry" in result.output


# ── The deadline of the template, and a version that differs from the Service ──


def test_the_wait_for_the_lock_leaves_half_of_the_deadline_for_the_rows() -> None:
    """The wait is also not shorter than the time that a killed sweep keeps its lock."""
    deadline = _template()["spec"]["activeDeadlineSeconds"]

    assert sweep.SWEEP_LOCK_TIMEOUT_SECONDS <= sweep.SWEEP_EVENT_LOCK_WAIT_SECONDS <= deadline / 2


def test_a_service_of_an_earlier_version_gets_a_sweep_from_the_new_template(
    cli: Callable[..., Any], ran: list[str]
) -> None:
    """The Workflow of that Service has no parameter `event`, so the default of the template
    applies, and the sweep runs the rows that are due by their interval."""
    old = {"spec": {"arguments": {"parameters": [{"name": "repo", "value": REPO}]}}}

    result = _run_sweep(cli, old)

    assert (result.exit_code, ran) == (0, list(ROWS)), result.output


def test_an_event_that_the_image_does_not_know_gives_a_sweep_with_no_event(
    cli: Callable[..., Any],
    ran: list[str],
    caplog: pytest.LogCaptureFixture,
) -> None:
    """A Service of a later version can name an event that this image does not know."""
    event = "issues.of_a_later_version"

    result = cli("roadmap", "sweep", "--repo", REPO, "--event", event)

    assert (result.exit_code, ran) == (0, list(ROWS)), result.output
    assert any(event in record.getMessage() for record in caplog.records)
