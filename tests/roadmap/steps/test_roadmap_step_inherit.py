"""Tests for `devops roadmap step inherit` priority inheritance (#5510)."""

from __future__ import annotations

import json
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any

import pytest

from devops_cli.config.constants import (
    CONST_ROADMAP_CRITICAL_PRIORITY,
    CONST_ROADMAP_INHERIT_COMMENT_MARKER,
    CONST_ROADMAP_P1_PRIORITY,
    CONST_ROADMAP_P2_PRIORITY,
    CONST_ROADMAP_P3_PRIORITY,
)
from devops_cli.roadmap.stores.store import (
    InheritRecordKey,
    ItemField,
    install_roadmap_store,
    reset_roadmap_store,
)
from tests.support.fakes.github import GitHubApiFake
from tests.support.fakes.otlp import FakeCollector
from tests.support.fakes.roadmap_store import InMemoryRoadmapStore

pytestmark = pytest.mark.usefixtures("keyring_store")

Cli = Callable[..., Any]
_NOW = datetime(2026, 12, 5, 6, 0, tzinfo=UTC)


def _seed(
    store: InMemoryRoadmapStore,
    title: str,
    priority: str = CONST_ROADMAP_P3_PRIORITY,
) -> int:
    actor = store.as_actor("alice")
    return actor.seed_issue(title, fields={ItemField.PRIORITY: priority})


@pytest.mark.parametrize(
    ("depth", "source_priorities", "expected_priority"),
    [
        (1, (CONST_ROADMAP_CRITICAL_PRIORITY,), CONST_ROADMAP_CRITICAL_PRIORITY),
        (2, (CONST_ROADMAP_CRITICAL_PRIORITY,), CONST_ROADMAP_CRITICAL_PRIORITY),
        (3, (CONST_ROADMAP_CRITICAL_PRIORITY,), CONST_ROADMAP_CRITICAL_PRIORITY),
        (
            1,
            (CONST_ROADMAP_P1_PRIORITY, CONST_ROADMAP_P1_PRIORITY),
            CONST_ROADMAP_CRITICAL_PRIORITY,
        ),
        (
            2,
            (CONST_ROADMAP_P1_PRIORITY, CONST_ROADMAP_P1_PRIORITY),
            CONST_ROADMAP_CRITICAL_PRIORITY,
        ),
        (
            3,
            (CONST_ROADMAP_P1_PRIORITY, CONST_ROADMAP_P1_PRIORITY),
            CONST_ROADMAP_CRITICAL_PRIORITY,
        ),
        (1, (CONST_ROADMAP_P1_PRIORITY,), CONST_ROADMAP_P1_PRIORITY),
        (2, (CONST_ROADMAP_P1_PRIORITY,), CONST_ROADMAP_P1_PRIORITY),
        (3, (CONST_ROADMAP_P1_PRIORITY,), CONST_ROADMAP_P1_PRIORITY),
        (
            1,
            (CONST_ROADMAP_P2_PRIORITY, CONST_ROADMAP_P2_PRIORITY),
            CONST_ROADMAP_P1_PRIORITY,
        ),
        (
            2,
            (CONST_ROADMAP_P2_PRIORITY, CONST_ROADMAP_P2_PRIORITY),
            CONST_ROADMAP_P1_PRIORITY,
        ),
        (
            3,
            (CONST_ROADMAP_P2_PRIORITY, CONST_ROADMAP_P2_PRIORITY),
            CONST_ROADMAP_P1_PRIORITY,
        ),
    ],
)
def test_inherit_transitive_chains_apply_priority_rules(
    roadmap_store: InMemoryRoadmapStore,
    depth: int,
    source_priorities: tuple[str, ...],
    expected_priority: str,
) -> None:
    """Blockers inherit P0/P1 transitively across chains of 1 to 3 links (#5510)."""
    from devops_cli.roadmap.steps.inherit import run_inherit

    sources = [
        _seed(roadmap_store, f"Source {i}", priority=p) for i, p in enumerate(source_priorities)
    ]
    chain = [
        _seed(roadmap_store, f"Blocker {link}", priority=CONST_ROADMAP_P3_PRIORITY)
        for link in range(depth)
    ]

    # Leaf blocker chain[-1] blocks every source item.
    for src in sources:
        roadmap_store.add_blocked_by(src, chain[-1])
    # Upstream blocker chain[i] blocks chain[i + 1].
    for idx in range(depth - 1):
        roadmap_store.add_blocked_by(chain[idx + 1], chain[idx])

    result = run_inherit(roadmap_store, repo="example/roadmap", now=_NOW)
    assert result.status == "done"
    for num in chain:
        item = roadmap_store.item(num)
        assert item is not None
        assert item.priority == expected_priority


def test_inherit_never_lowers_higher_blocker(roadmap_store: InMemoryRoadmapStore) -> None:
    """A blocker already above the inherited priority keeps its label with zero writes (#5510)."""
    from devops_cli.roadmap.steps.inherit import run_inherit

    target = _seed(roadmap_store, "Medium item", priority=CONST_ROADMAP_P2_PRIORITY)
    blocker = _seed(roadmap_store, "Critical blocker", priority=CONST_ROADMAP_CRITICAL_PRIORITY)
    roadmap_store.add_blocked_by(target, blocker)
    roadmap_store._roadmap.job_writes.clear()

    result = run_inherit(roadmap_store, repo="example/roadmap", now=_NOW)
    assert result.raised == ()
    assert roadmap_store.job_writes() == []
    item = roadmap_store.item(blocker)
    assert item is not None
    assert item.priority == CONST_ROADMAP_CRITICAL_PRIORITY


def test_inherit_respects_person_lower_and_raises_on_new_source(
    roadmap_store: InMemoryRoadmapStore,
) -> None:
    """Keep a person's lowered label for recorded sources, but raise again on a new P0 source (#5510)."""
    from devops_cli.roadmap.steps.inherit import run_inherit

    source_a = _seed(roadmap_store, "Urgent A", priority=CONST_ROADMAP_CRITICAL_PRIORITY)
    blocker = _seed(roadmap_store, "Lowered blocker", priority=CONST_ROADMAP_P2_PRIORITY)
    roadmap_store.add_blocked_by(source_a, blocker)
    item = roadmap_store.item(blocker)
    assert item is not None
    roadmap_store.set_marks(item, {InheritRecordKey.SOURCE: str(source_a)})
    roadmap_store._roadmap.job_writes.clear()

    first = run_inherit(roadmap_store, repo="example/roadmap", now=_NOW)
    assert first.raised == ()
    assert roadmap_store.job_writes() == []
    assert roadmap_store.item(blocker).priority == CONST_ROADMAP_P2_PRIORITY  # type: ignore[union-attr]

    # Add a new P0 source B not named in inherit.source
    source_b = _seed(roadmap_store, "Urgent B", priority=CONST_ROADMAP_CRITICAL_PRIORITY)
    roadmap_store.add_blocked_by(source_b, blocker)

    second = run_inherit(roadmap_store, repo="example/roadmap", now=_NOW)
    assert len(second.raised) == 1
    updated = roadmap_store.item(blocker)
    assert updated is not None
    assert updated.priority == CONST_ROADMAP_CRITICAL_PRIORITY
    priority_writes = [
        w
        for w in roadmap_store.job_writes()
        if w.operation == "set_field" and w.key == ItemField.PRIORITY.value
    ]
    assert len(priority_writes) == 1


def test_inherit_writes_record_comment_and_no_supervise_fields(
    roadmap_store: InMemoryRoadmapStore, otlp: FakeCollector
) -> None:
    """Raising to P0 records `inherit.source`, `inherit.at`, one comment, and zero supervise writes (#5510)."""
    from devops_cli.roadmap.steps.inherit import run_inherit

    source = _seed(roadmap_store, "Urgent item", priority=CONST_ROADMAP_CRITICAL_PRIORITY)
    blocker = _seed(roadmap_store, "Blocker item", priority=CONST_ROADMAP_P2_PRIORITY)
    roadmap_store.add_blocked_by(source, blocker)

    result = run_inherit(roadmap_store, repo="example/roadmap", now=_NOW)
    assert len(result.raised) == 1

    item = roadmap_store.item(blocker)
    assert item is not None
    assert str(source) in (item.job_record.get(InheritRecordKey.SOURCE) or "")
    assert item.job_record.get(InheritRecordKey.AT) == _NOW.isoformat()

    comments = roadmap_store.comments_on(blocker)
    assert len(comments) == 1
    assert CONST_ROADMAP_INHERIT_COMMENT_MARKER in comments[0].body
    assert f"#{source}" in comments[0].body

    written_fields = [w.key for w in roadmap_store.job_writes() if w.operation == "set_field"]
    assert written_fields == [ItemField.PRIORITY.value]
    for forbidden in (ItemField.STATUS, ItemField.OWNER, ItemField.VALUE, ItemField.EFFORT):
        assert forbidden.value not in written_fields

    assert otlp.points("devops_cli_roadmap_p0_inflow_total") == [({"source": "inherit"}, 1)]


def test_inherit_cycle_is_typed_stop_via_cli(
    cli: Cli, roadmap_store: InMemoryRoadmapStore, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A cycle in blocked-by links exits 1 with a JSON typed stop and zero writes (#5510)."""
    a = _seed(roadmap_store, "A", priority=CONST_ROADMAP_P1_PRIORITY)
    b = _seed(roadmap_store, "B", priority=CONST_ROADMAP_P2_PRIORITY)
    roadmap_store.add_blocked_by(a, b)
    roadmap_store.add_blocked_by(b, a)
    roadmap_store._roadmap.job_writes.clear()

    install_roadmap_store(lambda _repo, **_kw: roadmap_store)
    try:
        res = cli("roadmap", "step", "inherit", "--repo", "example/roadmap")
    finally:
        reset_roadmap_store()

    assert res.exit_code == 1
    payload = json.loads(res.output.strip().splitlines()[-1])
    assert payload["job"] == "inherit"
    assert payload["status"] == "stopped"
    assert payload["error_class"] == "cycle"
    assert roadmap_store.job_writes() == []


def test_inherit_dry_run_sends_zero_requests_and_names_raise(
    cli: Cli,
    roadmap_store: InMemoryRoadmapStore,
    github_api: GitHubApiFake,
) -> None:
    """`devops roadmap step inherit --dry-run` sends zero requests and prints one JSON result line (#5510)."""
    source = _seed(roadmap_store, "Urgent", priority=CONST_ROADMAP_CRITICAL_PRIORITY)
    blocker = _seed(roadmap_store, "Blocker", priority=CONST_ROADMAP_P2_PRIORITY)
    roadmap_store.add_blocked_by(source, blocker)
    roadmap_store._roadmap.job_writes.clear()

    install_roadmap_store(lambda _repo, **_kw: roadmap_store)
    try:
        res = cli("roadmap", "step", "inherit", "--repo", "example/roadmap", "--dry-run")
    finally:
        reset_roadmap_store()

    assert res.exit_code == 0, res.output
    assert github_api.requested == []
    assert roadmap_store.job_writes() == []
    payload = json.loads(res.output.strip().splitlines()[-1])
    assert payload["job"] == "inherit"
    assert payload["dry_run"] is True
    assert any(entry["issue"] == blocker for entry in payload["raised"])


def test_sweep_and_scoped_priority_change_include_inherit() -> None:
    """Both the sweep table and scoped label wake list include `inherit` (#5510)."""
    from devops_cli.roadmap.run import DEFAULT_DUE_TABLE, routed_lanes

    assert "inherit" in [row.name for row in DEFAULT_DUE_TABLE]
    assert "inherit" in routed_lanes(("webhook", "issues", "labeled"), lanes=("inherit", "refine"))


def test_inherit_cli_edge_paths_and_run_adapter(
    cli: Cli,
    roadmap_store: InMemoryRoadmapStore,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """CLI error/dry-run branches and `_run_inherit_adapter` execute cleanly (#5510)."""
    from devops_cli.exceptions import DevOpsCLIError, RoadmapRunError
    from devops_cli.roadmap.run import _run_inherit_adapter

    bad_repo = cli("roadmap", "step", "inherit", "--repo", "invalid-repo")
    conflict = cli(
        "roadmap", "step", "inherit", "--repo", "example/roadmap", "--dry-run", "--confirm"
    )
    uninstalled_dry = cli("roadmap", "step", "inherit", "--repo", "example/roadmap", "--dry-run")

    def _fail_store(*_args: Any, **_kwargs: Any) -> Any:
        raise DevOpsCLIError("store unavailable")

    install_roadmap_store(_fail_store)
    try:
        store_err = cli("roadmap", "step", "inherit", "--repo", "example/roadmap", "--confirm")
    finally:
        reset_roadmap_store()

    # Run adapter dry-run, normal pass, and stopped cycle exception
    assert (
        _run_inherit_adapter(roadmap_store, repo="example/roadmap", dry_run=True).set_ready is False
    )
    assert _run_inherit_adapter(roadmap_store, repo="example/roadmap").set_ready is False

    a = _seed(roadmap_store, "A", priority=CONST_ROADMAP_P2_PRIORITY)
    b = _seed(roadmap_store, "B", priority=CONST_ROADMAP_P2_PRIORITY)
    roadmap_store.add_blocked_by(a, b)
    roadmap_store.add_blocked_by(b, a)
    with pytest.raises(RoadmapRunError, match="Cycle"):
        _run_inherit_adapter(roadmap_store, repo="example/roadmap")

    assert (
        bad_repo.exit_code,
        conflict.exit_code,
        uninstalled_dry.exit_code,
        store_err.exit_code,
    ) == (
        1,
        1,
        0,
        1,
    )
    assert json.loads(uninstalled_dry.output.strip().splitlines()[-1])["dry_run"] is True
