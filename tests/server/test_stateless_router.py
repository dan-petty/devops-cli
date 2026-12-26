"""Tests for the stateless webhook router (#4575)."""

from __future__ import annotations

import hashlib
import hmac
import json
import socket
import threading
from pathlib import Path

import httpx2
import pytest
import uvicorn
import yaml
from fakeredis import FakeServer
from fastapi.testclient import TestClient

from devops_cli.config.constants import (
    CONST_GH_WEBHOOK_DELIVERY_HEADER,
    CONST_GH_WEBHOOK_EVENT_HEADER,
    CONST_GH_WEBHOOK_SIGNATURE_HEADER,
    CONST_SERVICE_STOP_GRACE_SECONDS,
)
from devops_cli.config.settings import GitHubAppConfig, ServiceConfig, Settings
from devops_cli.roadmap.shared_state import (
    DeliveryMarks,
    RequestLimits,
    RequestWindows,
    SharedState,
)
from devops_cli.server.routes.webhooks import WebhookConsumer, WebhookProviderName
from devops_cli.server.service import create_service_app
from devops_cli.valkey.cache import ValkeyCacheTier
from tests.support.fakes.valkey import valkey_client_on
from tests.support.waits import THREAD_HANDOFF_BOUND_SECONDS, wait_until

_REPO = "example-org/repo1"
_SECRET = "router-test-secret"
_INSTALL = "12345"


def _settings() -> Settings:
    return Settings(
        service=ServiceConfig(
            repos=[_REPO],
            github_app=GitHubAppConfig(slug="bot-account", installation_ids={"example-org": 12345}),
        )
    )


def _sign(payload: bytes) -> str:
    return "sha256=" + hmac.new(_SECRET.encode("utf-8"), payload, hashlib.sha256).hexdigest()


@pytest.fixture
def fake_valkey() -> FakeServer:
    return FakeServer()


def test_two_router_instances_deduplicate_shared_delivery(fake_valkey: FakeServer) -> None:
    """Two router instances sharing one Valkey answer 2xx and create exactly one unit."""
    client = valkey_client_on(fake_valkey)
    tier = ValkeyCacheTier(client)
    units: list[str] = []

    def _deliver(repo: str, event: str, action: str) -> None:
        units.append(f"{repo}:{event}:{action}")

    consumer = WebhookConsumer(
        name="unit-creator",
        provider=WebhookProviderName.GITHUB,
        events=frozenset({"issues"}),
        deliver=_deliver,
    )
    limits = RequestLimits(100, 60, 400)

    app_a = create_service_app(
        settings=_settings(),
        webhook_secret=_SECRET,
        consumers=(consumer,),
        shared_state=SharedState(client, _INSTALL),
        windows=RequestWindows(client, _INSTALL, limits),
        delivery_marks=DeliveryMarks(tier),
    )
    app_b = create_service_app(
        settings=_settings(),
        webhook_secret=_SECRET,
        consumers=(consumer,),
        shared_state=SharedState(client, _INSTALL),
        windows=RequestWindows(client, _INSTALL, limits),
        delivery_marks=DeliveryMarks(tier),
    )

    payload = json.dumps(
        {
            "repository": {"full_name": _REPO},
            "action": "opened",
            "issue": {"number": 42},
            "sender": {"login": "human-user"},
        }
    ).encode("utf-8")
    headers = {
        "Content-Type": "application/json",
        CONST_GH_WEBHOOK_EVENT_HEADER: "issues",
        CONST_GH_WEBHOOK_DELIVERY_HEADER: "shared-delivery-1",
        CONST_GH_WEBHOOK_SIGNATURE_HEADER: _sign(payload),
    }

    with TestClient(app_a) as client_a, TestClient(app_b) as client_b:
        res_a = client_a.post("/webhooks/github", content=payload, headers=headers)
        res_b = client_b.post("/webhooks/github", content=payload, headers=headers)

    assert 200 <= res_a.status_code < 300
    assert 200 <= res_b.status_code < 300
    assert units == [f"{_REPO}:issues:opened"]


def test_uvicorn_shutdown_finishes_open_webhook_request_without_round_wait() -> None:
    """`uvicorn.Server.shutdown` completes an in-flight webhook request with 2xx (#4575)."""
    entered = threading.Event()
    release = threading.Event()
    units: list[str] = []

    def _deliver(repo: str, event: str, action: str) -> None:
        entered.set()
        release.wait(timeout=5.0)
        units.append(f"{repo}:{event}:{action}")

    consumer = WebhookConsumer(
        name="blocking",
        provider=WebhookProviderName.GITHUB,
        events=frozenset({"issues"}),
        deliver=_deliver,
    )
    app = create_service_app(
        settings=_settings(),
        webhook_secret=_SECRET,
        consumers=(consumer,),
    )

    listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    listener.bind(("127.0.0.1", 0))
    listener.listen(2)
    port = listener.getsockname()[1]

    config = uvicorn.Config(app, host="127.0.0.1", port=port, log_level="error")
    server = uvicorn.Server(config)
    server_thread = threading.Thread(target=server.run, kwargs={"sockets": [listener]}, daemon=True)
    server_thread.start()

    payload = json.dumps(
        {
            "repository": {"full_name": _REPO},
            "action": "opened",
            "issue": {"number": 7},
            "sender": {"login": "human-user"},
        }
    ).encode("utf-8")
    headers = {
        "Content-Type": "application/json",
        CONST_GH_WEBHOOK_EVENT_HEADER: "issues",
        CONST_GH_WEBHOOK_DELIVERY_HEADER: "inflight-1",
        CONST_GH_WEBHOOK_SIGNATURE_HEADER: _sign(payload),
    }

    response_box: list[httpx2.Response] = []

    def _send() -> None:
        with httpx2.Client(trust_env=False, timeout=10.0) as client:
            response_box.append(
                client.post(
                    f"http://127.0.0.1:{port}/webhooks/github",
                    content=payload,
                    headers=headers,
                )
            )

    try:
        assert wait_until(lambda: server.started)
        req_thread = threading.Thread(target=_send, daemon=True)
        req_thread.start()
        assert entered.wait(timeout=5.0)

        server.should_exit = True
        release.set()
        req_thread.join(timeout=THREAD_HANDOFF_BOUND_SECONDS)
        server_thread.join(timeout=THREAD_HANDOFF_BOUND_SECONDS)
    finally:
        release.set()
        listener.close()

    assert len(response_box) == 1
    assert 200 <= response_box[0].status_code < 300
    assert units == [f"{_REPO}:issues:opened"]
    assert server_thread.is_alive() is False


def test_the_probes_answer_503_after_the_stop() -> None:
    """A pod that stopped tells it on both probes, so no probe reads a stopped pod as good."""
    client = TestClient(create_service_app(settings=_settings(), webhook_secret=_SECRET))
    with client:
        pass

    answers = [client.get(path) for path in ("/readyz", "/healthz")]

    assert [(answer.status_code, answer.json()) for answer in answers] == [
        (503, {"status": "not_ready"}),
        (503, {"status": "unhealthy"}),
    ]


def test_router_manifests_are_stateless_and_rl1_compliant() -> None:
    """`deployment/roadmap-service` has 2 replicas, PDB, topology spread, and no PVC (#4575)."""
    deploy = yaml.safe_load(Path("k8s/devops/roadmap-service/deployment.yaml").read_text())
    pdb = yaml.safe_load(Path("k8s/devops/roadmap-service/pdb.yaml").read_text())
    role = next(
        doc
        for doc in yaml.safe_load_all(Path("k8s/devops/roadmap-service/role.yaml").read_text())
        if doc and doc.get("kind") == "Role"
    )

    assert deploy["spec"]["replicas"] == 2
    assert deploy["spec"]["strategy"]["rollingUpdate"] == {"maxSurge": 1, "maxUnavailable": 0}
    pod_spec = deploy["spec"]["template"]["spec"]
    assert pod_spec["terminationGracePeriodSeconds"] == CONST_SERVICE_STOP_GRACE_SECONDS == 85
    assert pod_spec["topologySpreadConstraints"][0]["topologyKey"] == "kubernetes.io/hostname"
    pvcs = [v.get("persistentVolumeClaim", {}).get("claimName") for v in pod_spec["volumes"]]
    assert "roadmap-service-home" not in pvcs
    assert pdb["kind"] == "PodDisruptionBudget"
    assert pdb["spec"]["minAvailable"] == 1
    assert all("leases" not in rule.get("resources", []) for rule in role["rules"])
