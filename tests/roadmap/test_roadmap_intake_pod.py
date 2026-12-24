"""Tests for running intake and scoped intake in their own Argo Workflows pods (#4567)."""

from __future__ import annotations

import hashlib
import hmac
import json
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import TYPE_CHECKING, Any

import pytest
from fastapi.testclient import TestClient
from typer.testing import CliRunner

from devops_cli.commands.roadmap import app as roadmap_app
from devops_cli.config.constants import (
    CONST_GH_WEBHOOK_DELIVERY_HEADER,
    CONST_GH_WEBHOOK_EVENT_HEADER,
    CONST_GH_WEBHOOK_SIGNATURE_HEADER,
    CONST_ROADMAP_INTAKE_RECORD_FILENAME,
    CONST_ROADMAP_REFINE_DUE_STAMP,
)
from devops_cli.config.defaults import DEFAULT_ROADMAP_INTAKE_LIMIT
from devops_cli.config.settings import ServiceConfig
from devops_cli.github.repo_ref import RepoRef
from devops_cli.roadmap.due import DueSubject, Job, due_jobs
from devops_cli.roadmap.intake.intake import IntakeRecord, Waiting
from devops_cli.roadmap.intake.intake_model import ModelProposal
from devops_cli.roadmap.run import (
    _run_intake_adapter,
)
from devops_cli.roadmap.state_stores import IntakeRecordStore
from devops_cli.roadmap.stores.store import install_roadmap_store
from devops_cli.server.routes.webhooks import create_webhook_router
from devops_cli.server.service import ServiceManager
from tests.support.fakes.kubernetes import api_exception
from tests.support.fakes.roadmap_store import InMemoryRoadmapStore
from tests.support.roadmap_run import IntakeModel

if TYPE_CHECKING:
    from devops_cli.valkey.cache import ValkeyCacheTier
    from tests.support.fakes.kubernetes import FakeCluster

pytestmark = pytest.mark.usefixtures("keyring_store")

REPO = "example-org/example-repo"
REPO_MIXED = "Example-Org/Example-Repo"
NOW = datetime(2026, 12, 15, 12, 0, tzinfo=UTC)
WORKFLOWS = ("argoproj.io", "v1alpha1", "workflows")
WEBHOOK_SECRET = "test-webhook-secret"


def _creates(cluster: FakeCluster) -> list[dict[str, Any]]:
    return [
        c[1]["body"]
        for c in cluster.custom_objects.calls
        if c[0] == "create_namespaced_custom_object" and c[1]["plural"] == "workflows"
    ]


def _deletes(cluster: FakeCluster) -> list[str]:
    return [
        c[1]["name"]
        for c in cluster.custom_objects.calls
        if c[0] == "delete_namespaced_custom_object" and c[1]["plural"] == "workflows"
    ]


def _signed_headers(body: bytes, delivery_id: str, event: str = "issues") -> dict[str, str]:
    sig = "sha256=" + hmac.new(WEBHOOK_SECRET.encode(), body, hashlib.sha256).hexdigest()
    return {
        "content-type": "application/json",
        CONST_GH_WEBHOOK_EVENT_HEADER: event,
        CONST_GH_WEBHOOK_DELIVERY_HEADER: delivery_id,
        CONST_GH_WEBHOOK_SIGNATURE_HEADER: sig,
    }


def test_launcher_passes_casefolded_repo_and_repo_path_and_409_on_duplicate(
    cluster: FakeCluster,
) -> None:
    """Launcher passes `repo` (`example-org.example-repo`) and `repo_path`
    (`example-org/example-repo`), builds deterministic names, and handles 409 (#4567)."""
    from devops_cli.k8s.cluster_job import (
        INTAKE_WORKFLOW_TEMPLATE,
        intake_job_name,
        intake_workflow,
    )
    from devops_cli.roadmap.intake_submit import submit_scoped_intake

    ref = RepoRef(REPO_MIXED)
    name_first = intake_job_name(ref, item=1234)
    name_second = intake_job_name(ref, item=1234)
    assert name_first == name_second
    assert len(name_first) <= 63

    wf = intake_workflow(ref, name_first, item=1234)
    assert wf["spec"]["workflowTemplateRef"] == {"name": INTAKE_WORKFLOW_TEMPLATE}
    params = {p["name"]: p["value"] for p in wf["spec"]["arguments"]["parameters"]}
    assert params["repo"] == "example-org.example-repo"
    assert params["repo_path"] == "example-org/example-repo"
    assert params["item"] == "1234"

    first = submit_scoped_intake(REPO_MIXED, 1234)
    second = submit_scoped_intake(REPO_MIXED, 1234)
    assert first.created == name_first
    assert first.existed is None
    assert second.created is None
    assert second.existed == name_first


def test_the_intake_adapter_submits_a_unit_and_selects_nothing(
    cluster: FakeCluster, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """`_run_intake_adapter` submits a unit without calling intake selection or `model_call_slot`
    (#4567, #4574)."""
    store = InMemoryRoadmapStore(repo=REPO)
    store.seed_issue("New bug", body="Broken behavior.")

    def _fail_plan(*_args: Any, **_kwargs: Any) -> Any:
        raise AssertionError("Service must not run intake selection")

    def _fail_slot(*_args: Any, **_kwargs: Any) -> Any:
        raise AssertionError("Service must not take model_call_slot for intake")

    monkeypatch.setattr("devops_cli.roadmap.intake.intake.plan_intake", _fail_plan)
    monkeypatch.setattr("devops_cli.ai.client.network.model_call_slot", _fail_slot)

    _run_intake_adapter(store, repo=REPO, repo_dir=tmp_path, now=NOW)
    created = _creates(cluster)
    assert len(created) == 1
    assert created[0]["spec"]["workflowTemplateRef"] == {"name": "roadmap-intake"}


def test_intake_row_submits_only_when_intake_due_and_retries_deadline_failure(
    cluster: FakeCluster, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Batch intake submits nothing when `_intake_due` is false, and deletes a deadline-failed
    unit when the failure ledger allows a retry (#4567)."""
    from devops_cli.k8s.cluster_job import (
        COMPONENT_LABEL,
        INTAKE_COMPONENT,
        OWNER_LABEL,
        REPO_LABEL,
        intake_job_name,
    )
    from devops_cli.roadmap.intake_submit import submit_batch_intake

    store = InMemoryRoadmapStore(repo=REPO)
    monkeypatch.setattr("devops_cli.roadmap.run._intake_due", lambda _check: False)
    _run_intake_adapter(store, repo=REPO, repo_dir=tmp_path, now=NOW)
    assert _creates(cluster) == []

    ref = RepoRef(REPO)
    batch_name = intake_job_name(ref)
    cluster.custom_objects.objects[WORKFLOWS] = [
        {
            "apiVersion": "argoproj.io/v1alpha1",
            "kind": "Workflow",
            "metadata": {
                "name": batch_name,
                "namespace": "devops",
                "labels": {
                    COMPONENT_LABEL: INTAKE_COMPONENT,
                    OWNER_LABEL: ref.owner_label,
                    REPO_LABEL: ref.repo_label,
                },
            },
            "status": {"phase": "Failed", "message": "Deadline exceeded"},
        }
    ]
    result = submit_batch_intake(REPO)
    assert result.deleted == batch_name
    assert result.created == batch_name
    assert _deletes(cluster) == [batch_name]


def test_intake_is_due_for_a_record_with_no_newest_issue_only_when_the_row_never_succeeded(
    tmp_path: Path,
) -> None:
    """A scoped intake writes no newest issue, so a repository that only had scoped passes has
    a record with none. The first batch pass is due when the row never succeeded and the
    repository has an issue; it is not due after a success, nor for a repository with no issue."""
    from devops_cli.roadmap.run import DueCheck, _intake_due

    def check(last_success: datetime | None, newest: int | None) -> DueCheck:
        return DueCheck(
            changes=(),
            now=NOW,
            last_success=last_success,
            repo_dir=tmp_path,
            newest_issue=lambda: newest,
        )

    assert (
        _intake_due(check(None, 5)),
        _intake_due(check(NOW, 5)),
        _intake_due(check(None, None)),
    ) == (True, False, False)


def test_batch_and_scoped_intake_step_contract_and_no_refine_mark(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Batch intake step passes `DEFAULT_ROADMAP_INTAKE_LIMIT`, writes no `refine_due` stamp for a
    placed P0 fix, and scoped intake keeps ADR 0077 record rules (#4567)."""
    from devops_cli.roadmap.steps.intake import run_intake_step

    store = InMemoryRoadmapStore(repo=REPO)
    store.seed_file(
        ".github/labels.yml",
        "- name: type/bug\n  color: d73a4a\n  description: Bug report\n"
        "- name: type/feature\n  color: a2eeef\n  description: Feature\n",
    )
    number = store.seed_issue(
        "fix(core): crash on boot",
        body="Confirmed crash on boot with production outage.",
    )
    recorded_limits: list[int] = []
    fake_model = IntakeModel(
        proposals={
            "fix(core): crash on boot": ModelProposal(
                type="type/bug",
                priority="P0-Critical",
                priority_reason="Critical crash on boot.",
                value="High",
                effort="Low",
            )
        }
    )

    from devops_cli.roadmap.intake import intake as intake_mod

    real_plan = intake_mod.plan_intake

    def _spy_plan(*args: Any, **kwargs: Any) -> Any:
        if "limit" in kwargs and kwargs["limit"] is not None:
            recorded_limits.append(kwargs["limit"])
        return real_plan(*args, **kwargs)

    monkeypatch.setattr("devops_cli.roadmap.steps.intake.plan_intake", _spy_plan)
    monkeypatch.setattr("devops_cli.roadmap.steps.intake.build_intake_model", lambda: fake_model)
    monkeypatch.setattr("devops_cli.roadmap.steps.intake._premise_mode", lambda: "off")

    report = run_intake_step(store, repo=REPO, repo_dir=tmp_path, now=NOW)
    assert recorded_limits == [DEFAULT_ROADMAP_INTAKE_LIMIT]
    assert report.placed == 1
    assert not (tmp_path / CONST_ROADMAP_REFINE_DUE_STAMP).exists()
    placed_item = store.item(number)
    assert placed_item is not None
    assert Job.REFINE in due_jobs(DueSubject(item=placed_item, now=NOW))

    # Scoped intake keeps other entries in the intake record and writes no schedule last success.
    record_path = tmp_path / CONST_ROADMAP_INTAKE_RECORD_FILENAME
    existing = IntakeRecord(
        waiting={
            999: Waiting(
                updated_at=NOW,
                decided_at=NOW,
                placed=True,
                placement=None,
            )
        }
    )
    IntakeRecordStore().write(REPO, existing, record_path)
    second = store.seed_issue("feat(cli): add flag", body="Helpful option.")
    scoped_report = run_intake_step(
        store, repo=REPO, repo_dir=tmp_path, item_number=second, now=NOW
    )
    assert scoped_report.item == second
    after = IntakeRecordStore().read(REPO, record_path)
    assert 999 in after.waiting
    assert not (tmp_path / "schedule.json").exists()

    # CLI dry-run writes one JSON line and exits 0.
    install_roadmap_store(lambda _repo, **_: store)
    runner = CliRunner()
    cli_res = runner.invoke(
        roadmap_app, ["step", "intake", "--repo", REPO, "--item", str(second), "--dry-run"]
    )
    assert cli_res.exit_code == 0, cli_res.output
    parsed = json.loads(cli_res.output.strip())
    assert (parsed["job"], parsed["repo"], parsed["item"], parsed["dry_run"]) == (
        "intake",
        REPO,
        second,
        True,
    )


def test_router_intake_unit_delivery_hold_error_409_and_dedupe(
    cluster: FakeCluster,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    roadmap_state_valkey: ValkeyCacheTier,
) -> None:
    """Router creates one `roadmap-intake` unit for `issues` `opened`/`edited`/`reopened`,
    records delivery id on success or 409, and records nothing during the maintenance pause
    (the key `roadmap:pause`, read in the router thread) or after a failed create (#4567)."""
    from fastapi import FastAPI

    from devops_cli.roadmap.pause import format_utc_iso, pause_service, resume_service

    enqueued: list[tuple[Any, ...]] = []
    config = ServiceConfig(repos=[REPO])
    manager = ServiceManager(config, WEBHOOK_SECRET, {}, lambda: NOW, state_dir=tmp_path)
    monkeypatch.setattr(manager, "enqueue_trigger", lambda *a, **kw: enqueued.append((a, kw)))
    app = FastAPI()
    app.include_router(create_webhook_router(manager))
    client = TestClient(app)

    payload = json.dumps(
        {
            "action": "opened",
            "repository": {"full_name": REPO},
            "sender": {"login": "alice"},
            "issue": {"number": 55, "title": "Bug", "body": "Fix it"},
        }
    ).encode()

    # 1. Hold active -> no unit, no trigger, no delivery id recorded. The router thread is in no
    # Service poll round, so the hold is the pause key itself.
    pause_service(format_utc_iso(datetime.now(UTC) + timedelta(hours=1)))
    held_resp = client.post(
        "/webhooks/github", content=payload, headers=_signed_headers(payload, "d-hold")
    )
    assert (held_resp.status_code, held_resp.json()) == (200, {"status": "paused"})
    assert _creates(cluster) == []
    assert enqueued == []
    assert not manager.delivery_cache.is_seen("d-hold", "roadmap")

    # 2. Failed create -> 500, no delivery id recorded.
    assert resume_service() is True
    cluster.custom_objects.fail(
        "create_namespaced_custom_object", api_exception(503, "Service Unavailable")
    )
    err_resp = client.post(
        "/webhooks/github", content=payload, headers=_signed_headers(payload, "d-err")
    )
    assert err_resp.status_code == 500
    assert not manager.delivery_cache.is_seen("d-err", "roadmap")
    del cluster.custom_objects.failures["create_namespaced_custom_object"]

    # 3. Normal create -> unit created, delivery id recorded, duplicate delivery id creates no second unit.
    ok_resp = client.post(
        "/webhooks/github", content=payload, headers=_signed_headers(payload, "d-ok")
    )
    assert ok_resp.status_code == 202
    assert len(cluster.custom_objects.objects[WORKFLOWS]) == 1
    assert enqueued == []
    assert manager.delivery_cache.is_seen("d-ok", "roadmap")

    dup_resp = client.post(
        "/webhooks/github", content=payload, headers=_signed_headers(payload, "d-ok")
    )
    assert dup_resp.status_code == 200
    assert len(cluster.custom_objects.objects[WORKFLOWS]) == 1

    # 4. New delivery id for same issue gets 409 from K8s -> records delivery id cleanly.
    conflict_resp = client.post(
        "/webhooks/github", content=payload, headers=_signed_headers(payload, "d-409")
    )
    assert conflict_resp.status_code == 202
    assert manager.delivery_cache.is_seen("d-409", "roadmap")


def test_router_creates_the_unit_off_the_event_loop(
    cluster: FakeCluster, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The create of the unit is a blocking call of the Kubernetes API, with a connect bound of
    5 s and a read bound of 10 s. It runs in a worker thread, so a slow API server never stops the
    event loop that answers the probes and the other deliveries (#4567)."""
    import threading

    from fastapi import FastAPI

    manager = ServiceManager(
        ServiceConfig(repos=[REPO]), WEBHOOK_SECRET, {}, lambda: NOW, state_dir=tmp_path
    )
    app = FastAPI()
    app.include_router(create_webhook_router(manager))

    @app.get("/loop-thread")
    async def loop_thread() -> dict[str, int]:
        return {"ident": threading.get_ident()}

    created_on: list[int] = []
    create = cluster.custom_objects.create_namespaced_custom_object

    def recording_create(*args: Any, **kwargs: Any) -> Any:
        created_on.append(threading.get_ident())
        return create(*args, **kwargs)

    monkeypatch.setattr(cluster.custom_objects, "create_namespaced_custom_object", recording_create)
    payload = json.dumps(
        {
            "action": "opened",
            "repository": {"full_name": REPO},
            "sender": {"login": "alice"},
            "issue": {"number": 56, "title": "Bug", "body": "Fix it"},
        }
    ).encode()
    # The `with` block keeps one portal, and so one event loop thread, alive for the whole test.
    # Without it, each request starts its own loop thread that ends with the request, and Python
    # can give the id of an ended thread to the next one: the worker and a later loop thread then
    # share an id (#10314).
    with TestClient(app) as client:
        reply = client.post(
            "/webhooks/github", content=payload, headers=_signed_headers(payload, "d-thread")
        )
        loop_ident = client.get("/loop-thread").json()["ident"]

    assert (reply.status_code, created_on != [] and created_on[0] != loop_ident) == (202, True)


@pytest.mark.parametrize("scope", [(), ("--item", "1")], ids=["batch", "scoped"])
def test_intake_step_reads_through_the_snapshot_of_the_listing(
    scope: tuple[str, ...], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The pod has no local snapshot, so `devops roadmap step intake` opens its store with
    `intake_listing()`, which starts from the shared copy. With no listing the store reads every
    issue of the repository from GitHub in each run (#11348)."""
    from devops_cli.roadmap.steps import intake as intake_step_mod
    from devops_cli.roadmap.stores.listing_snapshot import IncrementalListing, intake_listing

    store = InMemoryRoadmapStore(repo=REPO)
    store.seed_file(
        ".github/labels.yml",
        "- name: type/feature\n  color: a2eeef\n  description: Feature\n",
    )
    store.seed_issue("feat(cli): test the listing", body="Test body.")
    listings: list[IncrementalListing | None] = []

    def _open(
        _repo: str, *, listing: IncrementalListing | None = None, **_: Any
    ) -> InMemoryRoadmapStore:
        listings.append(listing)
        return store

    install_roadmap_store(_open)
    monkeypatch.setattr(intake_step_mod, "build_intake_model", lambda: IntakeModel())
    monkeypatch.setattr(intake_step_mod, "_premise_mode", lambda: "off")
    monkeypatch.setattr(intake_step_mod, "_default_repo_dir", lambda _r: tmp_path)

    result = CliRunner().invoke(roadmap_app, ["step", "intake", "--repo", REPO, *scope])

    assert (result.exit_code, listings) == (0, [intake_listing()]), result.output


def test_intake_step_cli_executes_and_maps_exit_codes_and_batch_guards(
    cluster: FakeCluster, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """`devops roadmap step intake` runs non-dry-run, exits 75 on transient errors, exits 1 on
    typed errors or invalid repo, and `submit_batch_intake` respects pause, suspension, and 409
    (#4567)."""
    from devops_cli.exceptions.git import GitHubRateLimitError
    from devops_cli.roadmap import intake_submit
    from devops_cli.roadmap.steps import intake as intake_step_mod

    store = InMemoryRoadmapStore(repo=REPO)
    store.seed_file(
        ".github/labels.yml",
        "- name: type/feature\n  color: a2eeef\n  description: Feature\n",
    )
    store.seed_issue("feat(cli): test live step", body="Test body.")
    install_roadmap_store(lambda _repo, **_: store)
    monkeypatch.setattr(intake_step_mod, "build_intake_model", lambda: IntakeModel())
    monkeypatch.setattr(intake_step_mod, "_premise_mode", lambda: "off")
    monkeypatch.setattr(intake_step_mod, "_default_repo_dir", lambda _r: tmp_path)

    runner = CliRunner()
    ok = runner.invoke(roadmap_app, ["step", "intake", "--repo", REPO])
    assert ok.exit_code == 0, ok.output
    assert json.loads(ok.output.strip().splitlines()[-1])["placed"] == 1

    bad_repo = runner.invoke(roadmap_app, ["step", "intake", "--repo", "not-a-repo"])
    assert bad_repo.exit_code == 1

    def _rate_limit(*_a: Any, **_kw: Any) -> Any:
        raise GitHubRateLimitError("rate limited")

    with monkeypatch.context() as mp:
        mp.setattr(intake_step_mod, "run_intake_step", _rate_limit)
        transient = runner.invoke(roadmap_app, ["step", "intake", "--repo", REPO])
    assert transient.exit_code == 75

    def _typed_stop(*_a: Any, **_kw: Any) -> Any:
        raise ValueError("bad input")

    with monkeypatch.context() as mp:
        mp.setattr(intake_step_mod, "run_intake_step", _typed_stop)
        typed = runner.invoke(roadmap_app, ["step", "intake", "--repo", REPO])
    assert typed.exit_code == 1

    with monkeypatch.context() as mp:
        mp.setattr(intake_submit, "is_service_poll_paused", lambda: True)
        assert intake_submit.submit_batch_intake(REPO).paused is True

    first = intake_submit.submit_batch_intake(REPO)
    second = intake_submit.submit_batch_intake(REPO)
    assert first.created is not None
    assert second.existed == first.created
