"""Tests for launching docs-audit runner Jobs on default-branch docs push webhooks (#5159)."""

from __future__ import annotations

import hashlib
import hmac
import json
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from devops_cli.config.constants import (
    CONST_GH_WEBHOOK_DELIVERY_HEADER,
    CONST_GH_WEBHOOK_EVENT_HEADER,
    CONST_GH_WEBHOOK_SIGNATURE_HEADER,
    CONST_GH_WEBHOOK_SIGNATURE_PREFIX,
)
from devops_cli.github.repo_ref import RepoRef, ServiceRow
from devops_cli.k8s.cluster_job import RUNNER_DOCS_AUDIT_TEMPLATE
from devops_cli.k8s.cluster_job_api import ClusterJobs
from devops_cli.roadmap.shared_state import DeliveryMarks
from devops_cli.roadmap.steps import docs_audit as docs_audit_mod
from devops_cli.roadmap.steps.docs_audit import launch_docs_audit
from devops_cli.server.routes.webhooks import (
    create_webhook_router,
    roadmap_consumer,
)
from tests.support.fakes.kubernetes import FakeCluster
from tests.support.job_templates import cronjob_template

pytestmark = pytest.mark.usefixtures("keyring_store", "cluster")

REPO = "octo/repo"
SECRET = "test-secret"
JOBS = ("batch", "v1", "jobs")
CRONJOBS = ("batch", "v1", "cronjobs")


@pytest.fixture
def kube(cluster: FakeCluster) -> FakeCluster:
    cluster.custom_objects.objects[CRONJOBS] = [cronjob_template(RUNNER_DOCS_AUDIT_TEMPLATE)]
    return cluster


@dataclass
class _ServiceConfig:
    repos: tuple[str, ...] = (REPO,)
    lanes: Mapping[str, tuple[str, ...]] = field(default_factory=lambda: {"status": ("watch",)})


@dataclass
class _FakeServiceManager:
    state_dir: Path | None = None
    bot_login: str | None = None
    webhook_secret: str = SECRET
    managed_repos: set[str] = field(default_factory=lambda: {REPO})
    jobs: Mapping[str, str] = field(default_factory=lambda: {"status": "watch"})
    config: _ServiceConfig = field(default_factory=_ServiceConfig)
    delivery_cache: DeliveryMarks = field(default_factory=lambda: DeliveryMarks(None))

    def is_draining(self) -> bool:
        return False

    def enqueue_scoped(self, repo: str, lane: str, scoped: Callable[[], None]) -> bool:
        return True

    def enqueue_trigger(self, *args: Any, **kwargs: Any) -> bool:
        return True


def _post_push(
    client: TestClient,
    delivery_id: str,
    *,
    ref: str = "refs/heads/main",
    head: str = "abcdef1234567890",
    modified: list[str],
) -> Any:
    payload = {
        "ref": ref,
        "repository": {"full_name": REPO, "default_branch": "main"},
        "sender": {"login": "alice"},
        "commits": [{"id": head, "added": [], "modified": modified, "removed": []}],
    }
    body = json.dumps(payload).encode("utf-8")
    digest = hmac.new(SECRET.encode("utf-8"), body, hashlib.sha256).hexdigest()
    return client.post(
        "/webhooks/github",
        content=body,
        headers={
            "Content-Type": "application/json",
            CONST_GH_WEBHOOK_EVENT_HEADER: "push",
            CONST_GH_WEBHOOK_DELIVERY_HEADER: delivery_id,
            CONST_GH_WEBHOOK_SIGNATURE_HEADER: f"{CONST_GH_WEBHOOK_SIGNATURE_PREFIX}{digest}",
        },
    )


def test_docs_push_starts_one_docs_audit_job(kube: FakeCluster) -> None:
    """Push changing `docs/x.md` on default branch starts 1 `docs-audit` Job from `devops-cli-runner` (#5159)."""
    manager = _FakeServiceManager()
    app = FastAPI()
    app.include_router(create_webhook_router(manager, consumers=(roadmap_consumer(manager),)))
    client = TestClient(app)

    resp = _post_push(client, "push-docs-1", modified=["docs/x.md"])
    assert resp.status_code == 202

    created = kube.custom_objects.objects.get(JOBS, [])
    assert len(created) == 1
    args = created[0]["spec"]["template"]["spec"]["containers"][0]["args"]
    assert args == ["roadmap", "step", "docs-audit", "--repo", REPO]
    assert created[0]["metadata"]["labels"]["app.kubernetes.io/component"] == (
        f"roadmap-{ServiceRow.DOCS_AUDIT}"
    )


def test_source_only_or_feature_branch_push_starts_no_job(kube: FakeCluster) -> None:
    """Push changing only `src/app.py`, or to a non-default branch, starts 0 Jobs (#5159)."""
    manager = _FakeServiceManager()
    app = FastAPI()
    app.include_router(create_webhook_router(manager, consumers=(roadmap_consumer(manager),)))
    client = TestClient(app)

    resp_src = _post_push(client, "push-src-1", modified=["src/app.py"])
    resp_branch = _post_push(
        client, "push-branch-1", ref="refs/heads/feat/x", modified=["docs/x.md"]
    )
    assert (resp_src.status_code, resp_branch.status_code) == (202, 202)
    assert kube.custom_objects.objects.get(JOBS, []) == []


def test_docs_audit_step_globs_decide_router_filter(
    kube: FakeCluster, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Adding `notes/**` to `docs_audit.DOCS_AUDIT_GLOBS` routes `notes/a.md` push to `DOCS_AUDIT` (#5159)."""
    monkeypatch.setattr(
        docs_audit_mod, "DOCS_AUDIT_GLOBS", [*docs_audit_mod.DOCS_AUDIT_GLOBS, "notes/**"]
    )
    manager = _FakeServiceManager()
    app = FastAPI()
    app.include_router(create_webhook_router(manager, consumers=(roadmap_consumer(manager),)))
    client = TestClient(app)

    resp = _post_push(client, "push-notes-1", modified=["notes/a.md"])
    assert resp.status_code == 202
    created = kube.custom_objects.objects.get(JOBS, [])
    assert len(created) == 1
    assert created[0]["metadata"]["labels"]["app.kubernetes.io/component"] == (
        f"roadmap-{ServiceRow.DOCS_AUDIT}"
    )


def test_two_docs_pushes_with_different_heads_create_one_job(kube: FakeCluster) -> None:
    """Two default-branch docs pushes for one repository create one Job named by repo alone (#9523)."""
    manager = _FakeServiceManager()
    app = FastAPI()
    app.include_router(create_webhook_router(manager, consumers=(roadmap_consumer(manager),)))
    client = TestClient(app)

    first = _post_push(client, "push-docs-a", head="1111111111111111", modified=["docs/x.md"])
    second = _post_push(client, "push-docs-b", head="2222222222222222", modified=["docs/x.md"])
    assert (first.status_code, second.status_code) == (202, 202)

    created = kube.custom_objects.objects.get(JOBS, [])
    assert [job["metadata"]["name"] for job in created] == [
        RepoRef(REPO).unit_name(ServiceRow.DOCS_AUDIT, "push")
    ]


def test_launch_docs_audit_twice_returns_same_name_and_keeps_one_job(kube: FakeCluster) -> None:
    """A repeated `launch_docs_audit` while the Job exists returns its name and creates no second Job (#9523)."""
    expected = RepoRef(REPO).unit_name(ServiceRow.DOCS_AUDIT, "push")

    first = launch_docs_audit(REPO, jobs=ClusterJobs())
    second = launch_docs_audit(REPO, jobs=ClusterJobs())

    assert (first, second) == (expected, expected)
    assert [job["metadata"]["name"] for job in kube.custom_objects.objects.get(JOBS, [])] == [
        expected
    ]
