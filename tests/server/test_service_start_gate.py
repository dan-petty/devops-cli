"""A new pod of the roadmap Service reports ready only after it reads the store sentinel or holds
the rows Lease (#9468, ADR 0068).

Each test runs the Service app over the `cluster` fake of the Lease API and an in-memory
`valkey-roadmap`. In a surge release (`maxSurge: 1`, `maxUnavailable: 0`) the old pod holds the
Lease `roadmap-service-rows`. The new pod stays unready while the store answers with no sentinel or
does not answer, so the rolling update keeps the old pod. The gate opens one time only, so a later
loss of the store does not make the pod unready: the router still accepts deliveries (ADR 0047).
"""

from __future__ import annotations

import asyncio
import logging
from typing import Any

import pytest
from fakeredis import FakeServer
from fastapi import FastAPI
from fastapi.testclient import TestClient

from devops_cli.config.constants import CONST_SERVICE_LANE_DEFAULT, CONST_SERVICE_ROWS_LEASE_NAME
from devops_cli.config.settings import GitHubAppConfig, ServiceConfig, Settings
from devops_cli.k8s.lease import LEASE_GROUP, LEASE_PLURAL, LEASE_VERSION, LeaseHolder, LeaseTiming
from devops_cli.roadmap.shared_state import SharedState
from devops_cli.server.service import create_service_app
from devops_cli.valkey.client import ValkeyClient
from tests.support.fakes.kubernetes import FakeCluster
from tests.support.fakes.valkey import valkey_client_on
from tests.support.waits import wait_until

pytestmark = pytest.mark.usefixtures("keyring_store")

REPO = "example-org/repo1"
INSTALLATION = "42"
NAMESPACE = "devops"
# Real seconds, short for a test, with each time inside the one after it.
FAST = LeaseTiming(duration=1, renew_deadline=0.5, retry=0.05, call_timeout=0.4)
# The old pod of a test renews nothing, so a long duration keeps it the holder.
KEPT = LeaseTiming(duration=3600, renew_deadline=0.5, retry=0.05)
# The seconds between two reads of the gate in a test.
GATE_SECONDS = 0.02
# The reads of the gate that a test waits for before it reads /readyz.
READS = 3


class _CountedState(SharedState):
    """The shared state of the new pod, which counts the reads of the sentinel by the gate."""

    def __init__(self, client: ValkeyClient) -> None:
        super().__init__(client, INSTALLATION)
        self.reads = 0

    def require_sentinel(self) -> None:
        self.reads += 1
        super().require_sentinel()


def _settings() -> Settings:
    return Settings(
        service=ServiceConfig(
            repos=[REPO],
            github_app=GitHubAppConfig(
                app_id=1001, installation_ids={"example-org": int(INSTALLATION)}, slug="bot-account"
            ),
        )
    )


def _lease(identity: str, timing: LeaseTiming = FAST) -> LeaseHolder:
    return LeaseHolder(CONST_SERVICE_ROWS_LEASE_NAME, NAMESPACE, identity, timing=timing)


def _old_pod() -> LeaseHolder:
    """The pod of the running release, which holds the Lease."""
    old = _lease("pod-old", KEPT)
    asyncio.run(old.acquire())
    return old


def _app(lease: LeaseHolder | None, state: SharedState | None) -> FastAPI:
    jobs: dict[str, Any] = {CONST_SERVICE_LANE_DEFAULT: lambda batch: None}
    return create_service_app(
        jobs=jobs,
        settings=_settings(),
        webhook_secret="secret-1",
        rows_lease=lease,
        shared_state=state,
        start_gate_seconds=GATE_SECONDS,
    )


def _holder(cluster: FakeCluster) -> str | None:
    (lease,) = cluster.custom_objects.objects[(LEASE_GROUP, LEASE_VERSION, LEASE_PLURAL)]
    holder: str | None = lease["spec"].get("holderIdentity")
    return holder


def _waited(state: _CountedState, reads: int = READS) -> bool:
    """Whether the gate read the store `reads` more times."""
    start = state.reads
    return wait_until(lambda: state.reads >= start + reads)


def test_a_standby_pod_with_no_lease_and_no_sentinel_stays_unready(cluster: FakeCluster) -> None:
    """The old pod holds the Lease, and the store holds no sentinel. The new pod reads the store
    again and again and stays unready but healthy, so the rolling update keeps the old pod and the
    kubelet does not restart the new one. The stop of the pod ends the gate."""
    _old_pod()
    state = _CountedState(valkey_client_on(FakeServer(server_type="valkey")))
    app = _app(_lease("pod-new"), state)

    with TestClient(app) as client:
        waited = _waited(state)
        held = (client.get("/readyz").status_code, client.get("/healthz").status_code)

    gate = app.state.service_manager._gate_task
    assert (waited, held, _holder(cluster), gate.done()) == (True, (503, 200), "pod-old", True)


def test_the_standby_pod_reports_ready_once_the_sentinel_is_written(
    cluster: FakeCluster, caplog: pytest.LogCaptureFixture
) -> None:
    """When an owner-named step writes the sentinel, the gate opens at its next read. The pod
    logs why it waits one time, and logs the open of the gate."""
    _old_pod()
    server = FakeServer(server_type="valkey")
    state = _CountedState(valkey_client_on(server))
    app = _app(_lease("pod-new"), state)

    with caplog.at_level(logging.INFO), TestClient(app) as client:
        waited = _waited(state)
        before = client.get("/readyz").status_code
        SharedState(valkey_client_on(server), "init").write_sentinel()
        opened = wait_until(lambda: client.get("/readyz").status_code == 200)

    waits = [m for m in caplog.messages if "start gate of the Service waits" in m]
    opens = [m for m in caplog.messages if "start gate of the Service opened" in m]
    assert (waited, before, opened, len(waits), len(opens), _holder(cluster)) == (
        True,
        503,
        True,
        1,
        1,
        "pod-old",
    )


def test_a_sentinel_read_opens_the_gate_and_names_the_key(
    cluster: FakeCluster, caplog: pytest.LogCaptureFixture
) -> None:
    """The gate that the sentinel opens logs one line. That line names `roadmap:v1:sentinel` and
    the result of `EXISTS`, and it names no Lease (#9561)."""
    _old_pod()
    server = FakeServer(server_type="valkey")
    assert SharedState(valkey_client_on(server), "init").write_sentinel()
    state = _CountedState(valkey_client_on(server))
    app = _app(_lease("pod-new"), state)

    with caplog.at_level(logging.INFO), TestClient(app) as client:
        opened = wait_until(lambda: client.get("/readyz").status_code == 200)

    opens = [m for m in caplog.messages if "start gate of the Service opened" in m]
    line = opens[0] if len(opens) == 1 else ""
    assert (opened, len(opens), _holder(cluster)) == (True, 1, "pod-old")
    assert ("roadmap:v1:sentinel" in line, "EXISTS" in line) == (True, True)
    assert ("roadmap-service-rows" in line, "Lease" in line) == (False, False)


def test_a_standby_pod_reports_ready_with_no_sentinel_once_it_takes_the_lease(
    cluster: FakeCluster,
) -> None:
    """With no old pod, some pod must take the webhooks (ADR 0047). When the old pod gives the
    Lease back, the new pod takes it and reports ready, and its rounds then fail closed."""
    old = _old_pod()
    state = _CountedState(valkey_client_on(FakeServer(server_type="valkey")))
    app = _app(_lease("pod-new"), state)

    with TestClient(app) as client:
        waited = _waited(state)
        before = client.get("/readyz").status_code
        asyncio.run(old.release())
        opened = wait_until(lambda: client.get("/readyz").status_code == 200)

    assert (waited, before, opened, _holder(cluster)) == (True, 503, True, "pod-new")


def test_the_lease_opens_the_gate_and_names_the_lease(
    cluster: FakeCluster, caplog: pytest.LogCaptureFixture
) -> None:
    """When the old pod gives the Lease back and the store holds no sentinel, the new pod takes
    the Lease and the gate opens through it. The line of the gate names the Lease and says that
    the pod did not read the sentinel (#9561)."""
    old = _old_pod()
    state = _CountedState(valkey_client_on(FakeServer(server_type="valkey")))
    app = _app(_lease("pod-new"), state)

    with caplog.at_level(logging.INFO), TestClient(app) as client:
        waited = _waited(state)
        asyncio.run(old.release())
        opened = wait_until(lambda: client.get("/readyz").status_code == 200)

    opens = [m for m in caplog.messages if "start gate of the Service opened" in m]
    line = opens[0] if len(opens) == 1 else ""
    assert (waited, opened, len(opens), _holder(cluster)) == (True, True, 1, "pod-new")
    assert ("roadmap-service-rows" in line, "did not read the sentinel" in line) == (True, True)
    assert "roadmap:v1:sentinel" not in line


def test_a_standby_pod_stays_unready_while_the_store_does_not_answer(cluster: FakeCluster) -> None:
    """A store that does not answer holds the pod as a missing sentinel does. When the store
    answers with its sentinel again, the gate opens."""
    _old_pod()
    server = FakeServer(server_type="valkey")
    assert SharedState(valkey_client_on(server), "init").write_sentinel()
    server.connected = False
    state = _CountedState(valkey_client_on(server))
    app = _app(_lease("pod-new"), state)

    with TestClient(app) as client:
        waited = _waited(state)
        held = client.get("/readyz").status_code
        server.connected = True
        opened = wait_until(lambda: client.get("/readyz").status_code == 200)

    assert (waited, held, opened, _holder(cluster)) == (True, 503, True, "pod-old")


def test_a_ready_pod_stays_ready_after_a_later_loss_of_the_store(cluster: FakeCluster) -> None:
    """The gate opens one time only. A loss of the sentinel or of the store after the open does
    not make the pod unready, so the router keeps its deliveries, and the rounds fail closed."""
    _old_pod()
    server = FakeServer(server_type="valkey")
    assert SharedState(valkey_client_on(server), "init").write_sentinel()
    state = _CountedState(valkey_client_on(server))
    app = _app(_lease("pod-new"), state)

    with TestClient(app) as client:
        opened = wait_until(lambda: client.get("/readyz").status_code == 200)
        reads = state.reads
        server.connected = False
        gate = app.state.service_manager._gate_task
        ended = wait_until(gate.done)
        after = client.get("/readyz").status_code

    assert (opened, reads, ended, after, state.reads) == (True, 1, True, 200, 1)


def test_a_gate_that_ends_with_an_error_reports_unhealthy(cluster: FakeCluster) -> None:
    """A read that raises an error that is not a refusal of the store ends the gate with the pod
    unready. /healthz then fails, so the kubelet starts the container again, and the pod does not
    stay unready for ever."""

    class _BrokenState(_CountedState):
        def require_sentinel(self) -> None:
            raise RuntimeError("a fault of the gate")

    _old_pod()
    state = _BrokenState(valkey_client_on(FakeServer(server_type="valkey")))
    app = _app(_lease("pod-new"), state)

    with TestClient(app) as client:
        unhealthy = wait_until(lambda: client.get("/healthz").status_code == 503)
        ready = client.get("/readyz").status_code

    assert (unhealthy, ready, _holder(cluster)) == (True, 503, "pod-old")


def test_a_pod_with_a_lease_and_no_store_reports_ready_at_once(cluster: FakeCluster) -> None:
    """With no `roadmap.state.url`, no sentinel exists to read, so the pod reports ready at once
    and starts no gate, as before #9468."""
    _old_pod()
    app = _app(_lease("pod-new"), None)

    with TestClient(app) as client:
        ready = client.get("/readyz").status_code

    assert (ready, app.state.service_manager._gate_task, _holder(cluster)) == (200, None, "pod-old")
