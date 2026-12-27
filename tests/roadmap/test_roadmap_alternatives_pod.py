"""Tests for running each alternatives check in its own Argo Workflows pod (#4573)."""

from __future__ import annotations

import json
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import TYPE_CHECKING, Any

import pytest
import time_machine
from fakeredis import FakeServer, FakeValkey
from pydantic_ai.messages import ModelMessage, ToolReturnPart, UserPromptPart
from typer.testing import CliRunner

from devops_cli.commands.gh import app as gh_app
from devops_cli.commands.roadmap import app as roadmap_app
from devops_cli.config.constants import (
    CONST_ROADMAP_ALTERNATIVES_COMMENT_MARKER,
    CONST_ROADMAP_ALTERNATIVES_START_MARKER,
)
from devops_cli.config.defaults import DEFAULT_FIRECRAWL_SEARCH_URL
from devops_cli.github.app_installation import ROW_TOKEN_PERMISSIONS, GitHubApp
from devops_cli.github.repo_ref import RepoRef, ServiceRow
from devops_cli.k8s.cluster_job import (
    ALTERNATIVES_COMPONENT,
    ALTERNATIVES_WORKFLOW_TEMPLATE,
    COMPONENT_LABEL,
    ITEM_LABEL,
    OWNER_LABEL,
    REPO_LABEL,
    alternatives_job_labels,
    alternatives_job_name,
)
from devops_cli.roadmap import alternatives_submit
from devops_cli.roadmap.adr import read_adrs
from devops_cli.roadmap.alternatives import (
    AlternativesReply,
    Verdict,
    adr_hash_of,
    body_hash_of,
    select_items,
)
from devops_cli.roadmap.brain_entries import BrainEntry
from devops_cli.roadmap.brain_index import BrainIndex, Related
from devops_cli.roadmap.run import _run_alternatives_adapter
from devops_cli.roadmap.shared_state import SENTINEL_KEY, RequestWindows
from devops_cli.roadmap.stores.store import (
    AlternativesRecordKey,
    GitHubState,
    ItemField,
    RepositoryFacts,
)
from devops_cli.roadmap.stores.store import Verdict as StoreVerdict
from devops_cli.telemetry.instruments import (
    ROADMAP_ALTERNATIVES_OLDEST_CHECK_AGE,
    ROADMAP_ALTERNATIVES_UNCHECKED_ITEMS,
)
from devops_cli.valkey.cache import ValkeyCacheTier
from tests.support.fakes.roadmap_store import InMemoryRoadmapStore
from tests.support.roadmap_alternatives import with_check_block
from tests.support.scripted_model import Script, call

if TYPE_CHECKING:
    from tests.support.fakes.http import WebFake
    from tests.support.fakes.kubernetes import FakeCluster
    from tests.support.fakes.otlp import FakeCollector

pytestmark = pytest.mark.usefixtures("keyring_store")

REPO = "example/roadmap"
NOW = datetime(2026, 12, 14, 12, 0, tzinfo=UTC)
WORKFLOWS = ("argoproj.io", "v1alpha1", "workflows")
REASON = "No open tool covers the need."
SEARCH = call("search_web", query="scanner")


@pytest.fixture
def store() -> InMemoryRoadmapStore:
    return InMemoryRoadmapStore(repo=REPO, is_private=False)


@pytest.fixture(autouse=True)
def web_key(config: Callable[..., Any], monkeypatch: pytest.MonkeyPatch, web: WebFake) -> None:
    for name in ("DEVOPS_CLI_FIRECRAWL_API_KEY", "FIRECRAWL_API_KEY"):
        monkeypatch.delenv(name, raising=False)
    config(search={"providers": ["firecrawl"]}, firecrawl={"api_key": "fc-test"})
    results = [
        {"title": "Result", "url": "https://example.com/scanner", "description": "A scanner."}
    ]
    web.content(
        DEFAULT_FIRECRAWL_SEARCH_URL,
        json.dumps({"success": True, "data": {"web": results}}).encode(),
    )


def _seed(store: InMemoryRoadmapStore, title: str = "Scan files", body: str = "Need tool.") -> int:
    return store.seed_issue(
        title,
        body=body,
        fields={ItemField.PRIORITY: "P2-Medium", ItemField.STATUS: "New"},
        author_association="COLLABORATOR",
    )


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


def _listed_workflow(name: str, item: int, phase: str) -> dict[str, Any]:
    return {
        "apiVersion": "argoproj.io/v1alpha1",
        "kind": "Workflow",
        "metadata": {
            "name": name,
            "namespace": "devops",
            "labels": {
                COMPONENT_LABEL: ALTERNATIVES_COMPONENT,
                OWNER_LABEL: RepoRef(REPO).owner_label,
                REPO_LABEL: RepoRef(REPO).repo_label,
                ITEM_LABEL: str(item),
                **alternatives_job_labels(RepoRef(REPO), item),
            },
        },
        "status": {"phase": phase},
    }


def _searched(messages: list[ModelMessage]) -> bool:
    return any(
        isinstance(part, ToolReturnPart) and part.tool_name == "search_web"
        for message in messages
        for part in getattr(message, "parts", ())
    )


def _simple_model(monkeypatch: pytest.MonkeyPatch, reply: AlternativesReply) -> list[int]:
    asked: list[int] = []

    def answer(messages: list[ModelMessage]) -> Any:
        text = next(
            part.content
            for message in messages
            for part in getattr(message, "parts", ())
            if isinstance(part, UserPromptPart)
        )
        number = json.loads(str(text))["number"]
        if number not in asked:
            asked.append(number)
        if _searched(messages):
            return reply
        return SEARCH

    script = Script(answer)
    monkeypatch.setattr(
        "devops_cli.roadmap.alternatives.get_task_model", lambda _task: script.model()
    )
    return asked


def test_submit_row_creates_workflows_without_model_or_wait(
    store: InMemoryRoadmapStore, cluster: FakeCluster, monkeypatch: pytest.MonkeyPatch
) -> None:
    first = _seed(store, "Scan one", "Need scanner one.")
    second = _seed(store, "Scan two", "Need scanner two.")
    model_called = False

    def fail_model(_task: str) -> Any:
        nonlocal model_called
        model_called = True
        raise AssertionError("Service pod must not call a model")

    monkeypatch.setattr("devops_cli.roadmap.alternatives.get_task_model", fail_model)

    _run_alternatives_adapter(store, repo=REPO)

    created = _creates(cluster)
    assert len(created) == 2
    assert not model_called
    assert not any("watch" in call[0] or "wait" in call[0] for call in cluster.custom_objects.calls)
    assert [body["spec"]["workflowTemplateRef"] for body in created] == [
        {"name": ALTERNATIVES_WORKFLOW_TEMPLATE},
        {"name": ALTERNATIVES_WORKFLOW_TEMPLATE},
    ]
    items_submitted = [
        next(p["value"] for p in body["spec"]["arguments"]["parameters"] if p["name"] == "item")
        for body in created
    ]
    assert items_submitted == [str(first), str(second)]
    assert store.comments_on(first) == []
    assert store.comments_on(second) == []
    assert CONST_ROADMAP_ALTERNATIVES_START_MARKER not in store.read_issue_body(first)


def test_submit_row_deletes_ended_workflow_before_creating_new_one(
    store: InMemoryRoadmapStore, cluster: FakeCluster
) -> None:
    number = _seed(store, "Scan one", "Need scanner one.")
    item = store.item(number)
    assert item is not None
    expected_name = alternatives_job_name(RepoRef(REPO), number, body_hash_of(item.body))
    cluster.custom_objects.objects[WORKFLOWS] = [_listed_workflow(expected_name, number, "Failed")]

    result = alternatives_submit.run_alternatives_round(store, repo=REPO, now=NOW)

    assert result.deleted == (expected_name,)
    assert result.created == (expected_name,)
    assert _deletes(cluster) == [expected_name]
    assert [b["metadata"]["name"] for b in _creates(cluster)] == [expected_name]


def test_submit_row_409_recovery_and_new_name_after_body_edit(
    store: InMemoryRoadmapStore, cluster: FakeCluster
) -> None:
    number = _seed(store, "Scan one", "Need scanner one.")
    item = store.item(number)
    assert item is not None
    first_name = alternatives_job_name(RepoRef(REPO), number, body_hash_of(item.body))

    first_run = alternatives_submit.run_alternatives_round(store, repo=REPO, now=NOW)
    second_run = alternatives_submit.run_alternatives_round(store, repo=REPO, now=NOW)

    assert first_run.created == (first_name,)
    assert second_run.created == ()
    assert second_run.existed == (first_name,)

    store.write_issue_body(number, "Need a completely different scanner tool.")
    third_run = alternatives_submit.run_alternatives_round(store, repo=REPO, now=NOW)
    assert len(third_run.created) == 1
    assert third_run.created[0] != first_name


@time_machine.travel(NOW, tick=False)
def test_submit_row_keeps_coverage_gauges_and_brain_sync(
    store: InMemoryRoadmapStore,
    cluster: FakeCluster,
    otlp: FakeCollector,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _seed(store, "Unchecked", "Need scanner.")
    checked = _seed(store, "Checked", "Already checked.")
    item = with_check_block(store, checked)
    store.set_marks(
        item,
        {
            AlternativesRecordKey.CHECKED_AT: (NOW - timedelta(days=2)).isoformat(),
            AlternativesRecordKey.BODY_HASH: body_hash_of(item.body),
            AlternativesRecordKey.VERDICT: "none",
        },
    )
    synced: list[str] = []
    monkeypatch.setattr(
        "devops_cli.roadmap.alternatives_submit.sync_alternatives_round",
        lambda st, plan, **kw: synced.append(plan.repo),
    )

    _run_alternatives_adapter(store, repo=REPO)

    assert otlp.points(ROADMAP_ALTERNATIVES_UNCHECKED_ITEMS.name) == [({"repo": REPO}, 1.0)]
    assert len(otlp.points(ROADMAP_ALTERNATIVES_OLDEST_CHECK_AGE.name)) == 1
    assert synced == [REPO]


def test_job_item_checks_selected_item_and_skips_current_item(
    roadmap_store: InMemoryRoadmapStore, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    due = _seed(roadmap_store, "Due item", "Need scanner.")
    current = _seed(roadmap_store, "Current item", "Already checked.")
    current_item = with_check_block(roadmap_store, current)
    roadmap_store.set_marks(
        current_item,
        {
            AlternativesRecordKey.CHECKED_AT: datetime.now(UTC).isoformat(),
            AlternativesRecordKey.BODY_HASH: body_hash_of(current_item.body),
            AlternativesRecordKey.ADR_HASH: adr_hash_of(read_adrs(roadmap_store)),
            AlternativesRecordKey.VERDICT: "none",
        },
    )
    asked = _simple_model(monkeypatch, AlternativesReply(reason=REASON, verdict=Verdict.NONE))

    due_res = CliRunner().invoke(
        roadmap_app,
        [
            "alternatives",
            "--repo",
            REPO,
            "--job-item",
            str(due),
            "--source",
            str(tmp_path),
            "--confirm",
        ],
    )
    assert due_res.exit_code == 0, due_res.output
    assert asked == [due]
    assert CONST_ROADMAP_ALTERNATIVES_START_MARKER in roadmap_store.read_issue_body(due)
    assert any(
        c.body.startswith(CONST_ROADMAP_ALTERNATIVES_COMMENT_MARKER)
        for c in roadmap_store.comments_on(due)
    )

    before_writes = len(roadmap_store.writes)
    cur_res = CliRunner().invoke(
        roadmap_app,
        [
            "alternatives",
            "--repo",
            REPO,
            "--job-item",
            str(current),
            "--source",
            str(tmp_path),
            "--confirm",
        ],
    )
    assert cur_res.exit_code == 0, cur_res.output
    assert roadmap_store.writes[before_writes:] == []
    assert asked == [due]


def test_explicit_item_override_checks_current_item(
    roadmap_store: InMemoryRoadmapStore, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    current = _seed(roadmap_store, "Current item", "Already checked.")
    current_item = with_check_block(roadmap_store, current)
    roadmap_store.set_marks(
        current_item,
        {
            AlternativesRecordKey.CHECKED_AT: datetime.now(UTC).isoformat(),
            AlternativesRecordKey.BODY_HASH: body_hash_of(current_item.body),
            AlternativesRecordKey.ADR_HASH: adr_hash_of(read_adrs(roadmap_store)),
            AlternativesRecordKey.VERDICT: "none",
        },
    )
    asked = _simple_model(monkeypatch, AlternativesReply(reason=REASON, verdict=Verdict.NONE))

    res = CliRunner().invoke(
        roadmap_app,
        [
            "alternatives",
            "--repo",
            REPO,
            "--item",
            str(current),
            "--source",
            str(tmp_path),
            "--confirm",
        ],
    )
    assert res.exit_code == 0, res.output
    assert asked == [current]
    assert CONST_ROADMAP_ALTERNATIVES_START_MARKER in roadmap_store.read_issue_body(current)


def test_job_item_without_source_clones_depth_1_for_deployed_inventory(
    roadmap_store: InMemoryRoadmapStore, monkeypatch: pytest.MonkeyPatch
) -> None:
    number = _seed(roadmap_store, "Scan files", "The job needs a file scanner.")
    clones: list[tuple[str, int | None]] = []

    def fake_clone(
        url: str, dest: Path, *, depth: int | None = None, ref: str | None = None
    ) -> None:
        clones.append((url, depth))
        (dest / "k8s").mkdir(parents=True, exist_ok=True)
        (dest / "k8s" / "scan.yaml").write_text("image: example/scanner:v1\n", encoding="utf-8")

    monkeypatch.setattr("devops_cli.git.operations.clone_repo", fake_clone)
    read_repo = call("github_repository", name="example/scanner")
    covers = AlternativesReply(
        reason="example/scanner covers this.",
        verdict=Verdict.COVERS,
        tool_url="https://github.com/example/scanner",
        tool_name="example/scanner",
        sources=["https://github.com/example/scanner", "https://example.com/scanner"],
        covers=["Scans files"],
        lacks=["None"],
    )
    roadmap_store.seed_repository(
        RepositoryFacts(
            full_name="example/scanner",
            url="https://github.com/example/scanner",
            license="Apache-2.0",
            pushed_at=datetime.now(UTC) - timedelta(days=5),
            archived=False,
        )
    )

    def answer(messages: list[ModelMessage]) -> Any:
        tools_done = {
            part.tool_name
            for message in messages
            for part in getattr(message, "parts", ())
            if isinstance(part, ToolReturnPart)
        }
        if "github_repository" in tools_done:
            return covers
        if "search_web" in tools_done:
            return read_repo
        return SEARCH

    script = Script(answer)
    monkeypatch.setattr(
        "devops_cli.roadmap.alternatives.get_task_model", lambda _task: script.model()
    )

    res = CliRunner().invoke(
        roadmap_app,
        ["alternatives", "--repo", REPO, "--job-item", str(number), "--confirm"],
    )
    assert res.exit_code == 0, res.output
    assert len(clones) == 1
    assert clones[0][1] == 1
    checked_item = roadmap_store.item(number)
    assert checked_item is not None
    assert checked_item.job_record.get(AlternativesRecordKey.VERDICT) == "in-use"
    assert checked_item.job_record.get(AlternativesRecordKey.TOOL) == (
        "https://github.com/example/scanner"
    )


def test_deadline_timed_out_workflow_leaves_item_due(store: InMemoryRoadmapStore) -> None:
    number = _seed(store, "Timed out", "Workflow hit deadline before writing verdict.")
    selection = select_items(
        store,
        item_number=None,
        limit=5,
        first_pass_limit=20,
        recheck_days=30,
        retry_days=3,
        now=NOW,
    )
    assert [it.number for it in selection.selected] == [number]
    assert CONST_ROADMAP_ALTERNATIVES_START_MARKER not in store.read_issue_body(number)


def test_brain_digest_read_before_model_records_brain_used(
    roadmap_store: InMemoryRoadmapStore,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    roadmap_state_valkey: ValkeyCacheTier,
    valkey_server: FakeServer,
) -> None:
    FakeValkey(server=valkey_server, decode_responses=True).set(SENTINEL_KEY, "1")
    events: list[str] = []
    number = _seed(roadmap_store, "Scan files in a directory", "Need directory scanner.")
    index = BrainIndex(roadmap_state_valkey, RepoRef(REPO))
    index.write(
        BrainEntry(
            number=99,
            state=GitHubState.OPEN,
            verdict=StoreVerdict.NONE,
            checked_at=NOW,
            body_hash="a" * 64,
            adr_hash="",
            tool_id="",
            tool_url="",
            tool_name="",
            refs=(),
            uses=(),
        ),
        Related(),
    )
    index.write(
        BrainEntry(
            number=number,
            state=GitHubState.OPEN,
            verdict=StoreVerdict.NONE,
            checked_at=NOW,
            body_hash="b" * 64,
            adr_hash="",
            tool_id="",
            tool_url="",
            tool_name="",
            refs=(),
            uses=(),
        ),
        Related(near=(99,)),
    )
    from devops_cli.roadmap import brain_digest as brain_digest_mod

    orig_read = brain_digest_mod.read_digest

    def spy_read(*args: Any, **kwargs: Any) -> Any:
        if "digest" not in events:
            events.append("digest")
        return orig_read(*args, **kwargs)

    monkeypatch.setattr("devops_cli.roadmap.alternatives.read_digest", spy_read)

    def answer(messages: list[ModelMessage]) -> Any:
        if "model" not in events:
            events.append("model")
        if _searched(messages):
            return AlternativesReply(reason=REASON, verdict=Verdict.NONE)
        return SEARCH

    script = Script(answer)
    monkeypatch.setattr(
        "devops_cli.roadmap.alternatives.get_task_model", lambda _task: script.model()
    )

    res = CliRunner().invoke(
        roadmap_app,
        [
            "alternatives",
            "--repo",
            REPO,
            "--job-item",
            str(number),
            "--source",
            str(tmp_path),
            "--confirm",
        ],
    )
    assert res.exit_code == 0, res.output
    assert events[:2] == ["digest", "model"]
    checked_item = roadmap_store.item(number)
    assert checked_item is not None
    assert "item:99" in (checked_item.job_record.get(AlternativesRecordKey.BRAIN_USED) or "")


def test_job_item_counts_github_requests_in_shared_request_windows(
    roadmap_store: InMemoryRoadmapStore,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    roadmap_state_valkey: ValkeyCacheTier,
    valkey_server: FakeServer,
) -> None:
    raw = FakeValkey(server=valkey_server, decode_responses=True)
    raw.set(SENTINEL_KEY, "1")
    admitted: list[bool] = []
    orig_admit = RequestWindows.admit

    def spy_admit(self: RequestWindows, *, content: bool = False, resource: str = "core") -> None:
        admitted.append(content)
        orig_admit(self, content=content, resource=resource)

    monkeypatch.setattr(RequestWindows, "admit", spy_admit)
    from devops_cli.github import rate_limiter

    def _recording_store(repo: str, **kw: Any) -> InMemoryRoadmapStore:
        with rate_limiter.pre_admitted_requests(reads=1, mutations=1):
            pass
        return roadmap_store

    monkeypatch.setattr("devops_cli.roadmap.stores.store.get_roadmap_store", _recording_store)
    number = _seed(roadmap_store, "Scan files", "Need scanner.")
    _simple_model(monkeypatch, AlternativesReply(reason=REASON, verdict=Verdict.NONE))

    res = CliRunner().invoke(
        roadmap_app,
        [
            "alternatives",
            "--repo",
            REPO,
            "--job-item",
            str(number),
            "--source",
            str(tmp_path),
            "--confirm",
        ],
    )
    assert res.exit_code == 0, res.output
    assert admitted == [False, True]


def test_pod_token_permissions_requests_only_alternatives_set(
    roadmap_store: InMemoryRoadmapStore,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    minted: list[dict[str, str]] = []
    from devops_cli.core import process as core_process

    def fake_store(repo: str, **kw: Any) -> InMemoryRoadmapStore:
        perms = core_process.active_token_permissions()
        assert perms is not None
        minted.append(dict(perms))
        return roadmap_store

    monkeypatch.setattr("devops_cli.roadmap.stores.store.get_roadmap_store", fake_store)
    number = _seed(roadmap_store, "Scan files", "Need scanner.")
    _simple_model(monkeypatch, AlternativesReply(reason=REASON, verdict=Verdict.NONE))

    res = CliRunner().invoke(
        roadmap_app,
        [
            "alternatives",
            "--repo",
            REPO,
            "--job-item",
            str(number),
            "--source",
            str(tmp_path),
            "--confirm",
        ],
    )
    assert res.exit_code == 0, res.output
    assert minted == [dict(ROW_TOKEN_PERMISSIONS[ServiceRow.ALTERNATIVES])]


def test_gh_app_token_row_alternatives_mints_alternatives_permissions_for_repo(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    minted_apps: list[GitHubApp] = []

    def fake_configured_app(*, permissions: Any = None, owner: str | None = None) -> GitHubApp:
        return GitHubApp(
            app_id=12345,
            installation_id=67890,
            slug="devops-cli-service",
            private_key="fake-key",
            permissions=permissions,
        )

    def fake_mint(app: GitHubApp) -> tuple[str, datetime]:
        minted_apps.append(app)
        return "ghs_test_token", NOW + timedelta(hours=1)

    monkeypatch.setattr("devops_cli.github.app_installation.configured_app", fake_configured_app)
    monkeypatch.setattr("devops_cli.github.app_installation.mint_installation_token", fake_mint)
    monkeypatch.setattr(
        "devops_cli.config.settings.get_service_github_app_private_key",
        lambda _s: "fake-service-app-pem-for-unit-test",
    )

    out = tmp_path / "github-token"
    res = CliRunner().invoke(
        gh_app,
        [
            "app-token",
            "--app",
            "service",
            "--row",
            "alternatives",
            "--repo",
            REPO,
            "--write",
            str(out),
        ],
    )
    assert res.exit_code == 0, res.output
    assert len(minted_apps) == 1
    assert dict(minted_apps[0].permissions or {}) == dict(
        ROW_TOKEN_PERMISSIONS[ServiceRow.ALTERNATIVES]
    )
    assert minted_apps[0].token_repository == REPO
    assert out.read_text(encoding="utf-8") == "ghs_test_token"


def test_alternatives_round_skips_submission_while_service_poll_paused(
    store: InMemoryRoadmapStore,
    cluster: FakeCluster,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """When `is_service_poll_paused()` is True, `run_alternatives_round` creates zero Workflows;
    once resumed (False), it submits the due Workflow normally (#7820)."""
    _seed(store, "Scan paused", "Need scanner while paused.")
    paused = True
    monkeypatch.setattr(
        "devops_cli.roadmap.alternatives_submit.is_service_poll_paused", lambda: paused
    )

    paused_result = alternatives_submit.run_alternatives_round(store, repo=REPO, now=NOW)
    assert paused_result.created == ()
    assert _creates(cluster) == []

    paused = False
    resumed_result = alternatives_submit.run_alternatives_round(store, repo=REPO, now=NOW)
    assert len(resumed_result.created) == 1
    assert len(_creates(cluster)) == 1
