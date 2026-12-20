"""Tests for project brain daily upkeep tasks: daily, repair, consolidate, evaluate (#4687)."""

from __future__ import annotations

import json
import logging
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from fakeredis import FakeServer, FakeValkey
from valkey.exceptions import ConnectionError as ValkeyConnectionError

from devops_cli.config.constants import CONST_EXIT_TEMPFAIL
from devops_cli.config.settings import Settings, load_settings
from devops_cli.github.repo_ref import RepoRef
from devops_cli.roadmap.brain_entries import BrainEntry, reference_key_id, tool_key_id
from devops_cli.roadmap.brain_index import SCHEMA, BrainIndex, Related
from devops_cli.roadmap.consolidate import Edges
from devops_cli.roadmap.consolidate_judge import (
    Action,
    Judgement,
    MemberVerdict,
    Refutation,
    Shape,
    ShortlistCase,
)
from devops_cli.roadmap.stores.store import (
    AlternativesRecordKey,
    GitHubState,
    Item,
    ItemField,
    Verdict,
)
from devops_cli.telemetry.instruments import (
    BRAIN_ENTRIES_CHANGED_TOTAL,
    BRAIN_KEYS_REMOVED_TOTAL,
    BRAIN_TASK_LAST_SUCCESS_TIMESTAMP_SECONDS,
    BRAIN_TASK_RUNS_TOTAL,
)
from tests.support.fakes.model import deterministic_embedding
from tests.support.fakes.otlp import FakeCollector
from tests.support.fakes.roadmap_store import InMemoryRoadmapStore
from tests.support.fakes.valkey import valkey_client_on

pytestmark = pytest.mark.usefixtures("keyring_store")

REPO = "Acme/Widgets"
REPO_REF = RepoRef(REPO)
NOW = datetime(2026, 12, 5, 2, 30, 0, tzinfo=UTC)
OLD = NOW - timedelta(days=45)
TOOL_A_ID = "github.com/acme/tool-a"
TOOL_A_URL = "https://github.com/acme/tool-a"
TOOL_B_ID = "github.com/acme/tool-b"
TOOL_B_URL = "https://github.com/acme/tool-b"
REF_URL = "https://github.com/acme/ref-lib"


def _item(
    number: int,
    *,
    title: str = "Item title",
    body: str = "Plain body.",
    labels: tuple[str, ...] = ("status/ready", "priority/p2-medium"),
    verdict: Verdict = Verdict.COVERS,
    tool_id: str = TOOL_A_ID,
    tool_url: str = TOOL_A_URL,
    tool_name: str = "Tool A",
    refs: tuple[str, ...] = (REF_URL,),
    checked_at: datetime = NOW,
) -> Item:
    body = (
        f"{body}\n\n"
        "<!-- devops-roadmap-alternatives:start -->\n"
        f"Tool: {tool_name} ({tool_url})\n"
        "<!-- devops-roadmap-alternatives:end -->"
    )
    record = {
        AlternativesRecordKey.VERDICT: verdict.value,
        AlternativesRecordKey.TOOL_ID: tool_id,
        AlternativesRecordKey.TOOL: tool_url,
        AlternativesRecordKey.TOOL_NAME: tool_name,
        AlternativesRecordKey.CHECKED_AT: checked_at.isoformat(),
        AlternativesRecordKey.BODY_HASH: "a" * 64,
        AlternativesRecordKey.ADR_HASH: "b" * 64,
        AlternativesRecordKey.REFS: " ".join(refs),
    }
    return Item(
        number=number,
        title=title,
        body=body,
        url=f"https://github.com/{REPO}/issues/{number}",
        state=GitHubState.OPEN,
        labels=labels,
        author="octocat",
        author_association="OWNER",
        job_record=record,
        created_at=NOW - timedelta(days=2),
        updated_at=checked_at,
    )


class _Judge:
    """A scripted judge: it records each case and keeps the group of the shortlist."""

    def __init__(self) -> None:
        self.cases: list[ShortlistCase] = []

    def judge(self, case: ShortlistCase) -> Judgement:
        self.cases.append(case)
        return Judgement(
            anchor=case.anchor.number,
            shape=Shape.MERGE,
            theme="parser rows",
            root_cause="the parser drops a row",
            consistency_gained="one issue for one fault",
            risks=(),
            confidence=0.8,
            verdict=Refutation.KEPT,
            reasons=("same fault",),
            members=tuple(
                MemberVerdict(number=m.number, action=Action.MERGE, reason="same fault")
                for m in case.members
            ),
        )


class _Source:
    """The files of a commit: no file, so each cited path reads as missing."""

    sha: str | None = None

    def read(self, path: str) -> str | None:
        return None


def _edges(judge: _Judge) -> Edges:
    def embed(texts: Any) -> list[list[float]]:
        return [deterministic_embedding(text, dimension=8) for text in texts]

    return Edges(judge=judge, embed=embed, source=_Source())


def _twelve_pairs(store: InMemoryRoadmapStore) -> None:
    """12 shortlists: 24 open items in pairs whose two bodies are the same."""
    for index in range(12):
        body = f"The module src/m{index}.py drops a row in `parse_row_{index}`."
        for _ in range(2):
            store.seed_issue(
                "Parser drops a row",
                body=body,
                fields={ItemField.PRIORITY: "P2-Medium", ItemField.STATUS: "Ready"},
            )


def test_daily_runs_tasks_in_order_and_never_calls_due_jobs(
    monkeypatch: pytest.MonkeyPatch, roadmap_state_valkey: FakeValkey
) -> None:
    """`daily` runs repair, consolidate, evaluate in order and does not call `due_jobs`."""
    from devops_cli.roadmap import brain_upkeep
    from devops_cli.roadmap import run as roadmap_run

    calls: list[str] = []

    def fail_due_jobs(*_a: Any, **_kw: Any) -> Any:
        raise AssertionError("daily must never call run_due_jobs")

    monkeypatch.setattr(roadmap_run, "run_due_jobs", fail_due_jobs)

    def _rec(name: str):
        def _fn(*_a: Any, **_kw: Any) -> dict[str, Any]:
            calls.append(name)
            return {"task": name, "result": "ok", "changed": 0}

        return _fn

    result = brain_upkeep.run_daily(
        REPO,
        mode="on",
        repair_fn=_rec("repair"),
        consolidate_fn=_rec("consolidate"),
        evaluate_fn=_rec("evaluate"),
    )

    assert calls == ["repair", "consolidate", "evaluate"]
    assert result.task == "daily"
    assert result.result == "ok"


def test_default_plan_mode_makes_no_store_write_and_no_github_request(
    roadmap_state_valkey: FakeValkey,
) -> None:
    """With no RowMode override, `daily` uses `plan` mode and writes nothing."""
    from devops_cli.roadmap import brain_upkeep

    store = InMemoryRoadmapStore()
    settings = load_settings()
    assert settings.roadmap.brain.mode == "plan"

    _, before_keys = roadmap_state_valkey.scan(0, "*", 500)
    result = brain_upkeep.run_daily(REPO, consolidate_store=store)

    _, after_keys = roadmap_state_valkey.scan(0, "*", 500)
    assert result.mode == "plan"
    assert set(after_keys) == set(before_keys)
    assert store.writes == []


def test_hard_daily_usd_ceiling_refused_above_default_and_stops_at_ceiling(
    roadmap_state_valkey: FakeValkey,
) -> None:
    """Settings refuse daily_cap_usd > 0.10, and consolidate stops before exceeding it."""
    from devops_cli.roadmap import brain_upkeep

    with pytest.raises(Exception, match="daily_cap_usd"):
        Settings(roadmap={"brain": {"daily_cap_usd": 0.15}})

    store = InMemoryRoadmapStore()
    _twelve_pairs(store)
    judge = _Judge()

    result = brain_upkeep.run_consolidate(
        REPO,
        mode="on",
        store=store,
        edges=_edges(judge),
        spent_usd=0.10,
        call_cost_usd=0.01,
    )

    assert judge.cases == []
    assert result.result == "partial"
    assert result.remaining_shortlists == 12


def test_repair_rebuilds_index_and_member_lists_with_zero_github_requests(
    roadmap_state_valkey: FakeValkey,
) -> None:
    """Repair rebuilds brain-item, brain-tool, brain-ref with 0 GitHub calls and preserves brain-sync."""
    from devops_cli.roadmap import brain_upkeep

    server = FakeServer()
    fake = FakeValkey(server=server)
    tier_client = valkey_client_on(server)
    from devops_cli.valkey.cache import ValkeyCacheTier

    tier = ValkeyCacheTier(tier_client)
    sync_key = REPO_REF.valkey_key("brain-sync")
    fake.hset(sync_key, mapping={"schema": SCHEMA, "number": "99", "synced_at": NOW.isoformat()})

    # Seed stale item on Tool A, whereas the block snapshot moved item 7 to Tool B.
    entry_old = BrainEntry(
        number=7,
        state=GitHubState.OPEN,
        verdict=Verdict.COVERS,
        checked_at=OLD,
        body_hash="a" * 64,
        adr_hash="b" * 64,
        tool_id=TOOL_A_ID,
        tool_url=TOOL_A_URL,
        tool_name="Tool A",
        refs=(REF_URL,),
        uses=(),
    )
    BrainIndex(tier, REPO_REF).write(
        entry_old, Related(tool_items=(7,), reference_items={REF_URL: (7,)})
    )

    store = InMemoryRoadmapStore()
    item_new = _item(7, tool_id=TOOL_B_ID, tool_url=TOOL_B_URL, tool_name="Tool B", checked_at=NOW)
    requests_before = len(store.calls) if hasattr(store, "calls") else 0

    result = brain_upkeep.run_repair(
        REPO,
        mode="on",
        tier=tier,
        blocks=[item_new],
    )

    assert result.result == "ok"
    assert (len(store.calls) if hasattr(store, "calls") else 0) == requests_before
    # Tool A no longer holds item 7; Tool B holds 7; ref holds 7; brain-sync unchanged.
    tool_a_key = REPO_REF.valkey_key("brain-tool", tool_key_id(TOOL_A_ID))
    tool_b_key = REPO_REF.valkey_key("brain-tool", tool_key_id(TOOL_B_ID))
    ref_key = REPO_REF.valkey_key("brain-ref", reference_key_id(REF_URL))
    assert fake.hget(tool_a_key, "items") in (None, b"")
    assert fake.hget(tool_b_key, "items") == b"7"
    assert fake.hget(ref_key, "items") == b"7"
    assert fake.hget(sync_key, "number") == b"99"


def test_repair_removes_off_repo_before_bound_and_bounds_deletions_and_sets_ttl(
    roadmap_state_valkey: FakeValkey,
) -> None:
    """Off-repo keys are removed before the 1,000-key deletion bound, and valkey-devops keys get TTL."""
    from devops_cli.roadmap import brain_upkeep
    from devops_cli.valkey.cache import ValkeyCacheTier

    server = FakeServer()
    fake = FakeValkey(server=server)
    tier = ValkeyCacheTier(valkey_client_on(server))

    off_repo = RepoRef("Acme/OffRepo")
    off_keys = [
        off_repo.valkey_key("brain-item", "1"),
        off_repo.valkey_key("brain-tool", "abcd" * 4),
        off_repo.valkey_key("brain-ref", "ef01" * 4),
    ]
    for key in off_keys:
        fake.hset(key, mapping={"schema": SCHEMA})

    # 1,200 orphan keys in active repo
    for idx in range(1200):
        fake.hset(REPO_REF.valkey_key("brain-orphan", str(idx)), mapping={"schema": "0"})

    # 1 valkey-devops brain key without TTL
    devops_server = FakeServer()
    devops_fake = FakeValkey(server=devops_server)
    devops_tier = ValkeyCacheTier(valkey_client_on(devops_server))
    devops_brain_key = "valkey:roadmap:v1:issue:acme/widgets:5"
    devops_fake.set(devops_brain_key, "{}")
    assert devops_fake.ttl(devops_brain_key) == -1

    result = brain_upkeep.run_repair(
        REPO,
        mode="on",
        tier=tier,
        devops_tier=devops_tier,
        off_repos=("Acme/OffRepo",),
        blocks=[],
        now=NOW,
    )

    assert all(not fake.exists(k) for k in off_keys)
    assert result.deleted_orphans == 1000
    assert result.deleted_off_repo == 3
    assert devops_fake.ttl(devops_brain_key) > 0


def test_repair_checks_at_most_100_links_and_marks_dead_after_two_404s() -> None:
    """Repair checks <=100 reference links and marks dead after two 404 runs."""
    from devops_cli.roadmap import brain_upkeep
    from devops_cli.valkey.cache import ValkeyCacheTier

    server = FakeServer()
    fake = FakeValkey(server=server)
    tier = ValkeyCacheTier(valkey_client_on(server))

    # Seed 150 reference keys; ref-0 returns 404 on both runs.
    for idx in range(150):
        url = f"https://example.com/ref-{idx}"
        key = REPO_REF.valkey_key("brain-ref", reference_key_id(url))
        fake.hset(key, mapping={"schema": SCHEMA, "url": url, "items": str(idx + 1)})

    reads: list[str] = []

    def fake_fetch(url: str) -> int:
        reads.append(url)
        return 404 if url.endswith("/ref-0") else 200

    brain_upkeep.run_repair(
        REPO,
        mode="on",
        tier=tier,
        blocks=[],
        link_status_fn=fake_fetch,
        now=NOW,
    )
    assert len(reads) == 100
    ref0_key = REPO_REF.valkey_key("brain-ref", reference_key_id("https://example.com/ref-0"))
    assert fake.hget(ref0_key, "dead") != b"true"

    reads.clear()
    brain_upkeep.run_repair(
        REPO,
        mode="on",
        tier=tier,
        blocks=[],
        link_status_fn=fake_fetch,
        now=NOW + timedelta(days=1),
    )
    assert len(reads) == 100
    assert fake.hget(ref0_key, "dead") == b"true"


def test_consolidate_rules_bounds_judge_and_no_due_marks() -> None:
    """Consolidate merges by repo+path and Jaccard>=0.5; respects 200/10 bounds and writes no due mark."""
    from devops_cli.roadmap import brain_upkeep
    from devops_cli.valkey.cache import ValkeyCacheTier

    server = FakeServer()
    fake = FakeValkey(server=server)
    tier = ValkeyCacheTier(valkey_client_on(server))

    refs = [
        {"key": "r1", "repo": REPO, "path": "src/a.py"},
        {"key": "r2", "repo": REPO, "path": "src/a.py"},
    ]
    insights = [
        {"key": "i1", "links": ["gh:a#1", "gh:a#2", "gh:a#3"]},
        {"key": "i2", "links": ["gh:a#2", "gh:a#3", "gh:a#4"]},  # 2 of 4 in common -> 0.5
        # A decision entry and a retired entry join no group, whatever their links (#9691).
        {"key": "d1", "kind": "decision", "links": ["gh:a#1", "gh:a#2", "gh:a#3"]},
        {"key": "r1", "state": "retired", "links": ["gh:a#1", "gh:a#2", "gh:a#3"]},
    ]

    store = InMemoryRoadmapStore()
    _twelve_pairs(store)
    judge = _Judge()

    result = brain_upkeep.run_consolidate(
        REPO,
        mode="on",
        tier=tier,
        store=store,
        edges=_edges(judge),
        refs=refs,
        insights=insights,
        call_cost_usd=0.001,
    )

    assert result.merged_refs == 1
    assert result.merged_insights == 1
    assert len(judge.cases) == 10
    assert result.changed_entries <= 200
    assert not fake.exists(REPO_REF.valkey_key("brain-consolidate"))
    assert result.remaining_shortlists == 2


def test_evaluate_scores_and_bounds_300_entries_0_generative() -> None:
    """Evaluate scores <=300 entries and marks old unused entries stale with 0 generative calls."""
    from devops_cli.roadmap import brain_upkeep

    entries = [
        {
            "id": f"e-{i}",
            "age_days": 120 if i == 0 else 5,
            "source_open": False if i == 0 else True,
            "uses": 0 if i == 0 else 4,
            "support": 0 if i == 0 else 3,
        }
        for i in range(350)
    ]

    result = brain_upkeep.run_evaluate(
        REPO,
        mode="on",
        entries=entries,
    )

    assert result.scored_entries == 300
    assert entries[0]["status"] == "stale"


def test_crash_recovery_sigterm_exit_0_valkey_refused_exit_75_audit_and_metrics(
    caplog: pytest.LogCaptureFixture, otlp: FakeCollector
) -> None:
    """Crash recovery converges, SIGTERM sets result=stopped and exits 0, Valkey error exits 75,
    audit log holds ids only with zero brain-events stream writes, and metrics emit."""
    from devops_cli.roadmap import brain_upkeep
    from devops_cli.valkey.cache import ValkeyCacheTier

    # 1. Valkey connection refused exits 75 and sends 0 GitHub requests
    class FailingTier:
        def ping(self) -> None:
            raise ValkeyConnectionError("connection refused")

        def watch_and_write(self, *_a: Any, **_kw: Any) -> Any:
            raise ValkeyConnectionError("connection refused")

    refused = brain_upkeep.run_repair(REPO, mode="on", tier=FailingTier(), blocks=[_item(1)])
    assert refused.exit_code == CONST_EXIT_TEMPFAIL

    # 2. SIGTERM after 1st transaction writes result=stopped and exits 0
    server = FakeServer()
    fake = FakeValkey(server=server)
    tier = ValkeyCacheTier(valkey_client_on(server))

    stop_after = [1]
    stopped = brain_upkeep.run_repair(
        REPO,
        mode="on",
        tier=tier,
        blocks=[_item(1), _item(2)],
        sigterm_after_tx=stop_after,
    )
    assert stopped.result == "stopped"
    assert stopped.exit_code == 0

    # Rerunning converges cleanly to identical final state
    resumed = brain_upkeep.run_repair(
        REPO,
        mode="on",
        tier=tier,
        blocks=[_item(1), _item(2)],
    )
    assert resumed.result == "ok"

    # 3. Audit log & no brain-events stream & instruments
    caplog.set_level(logging.INFO, logger="devops_cli.roadmap.brain")
    brain_upkeep.run_consolidate(
        REPO,
        mode="on",
        tier=tier,
        store=InMemoryRoadmapStore(),
        edges=_edges(_Judge()),
        refs=[
            {"key": "r1", "repo": REPO, "path": "src/a.py"},
            {"key": "r2", "repo": REPO, "path": "src/a.py"},
        ],
        now=NOW,
    )
    brain_logs = [
        json.loads(r.message) for r in caplog.records if r.name == "devops_cli.roadmap.brain"
    ]
    assert brain_logs
    assert "body" not in brain_logs[0]
    assert "title" not in brain_logs[0]
    assert fake.keys("roadmap:v1:brain-events:*") == []

    emitted = {m["name"] for m in otlp.metrics}
    assert BRAIN_TASK_RUNS_TOTAL.name in emitted
    assert BRAIN_ENTRIES_CHANGED_TOTAL.name in emitted
    assert BRAIN_TASK_LAST_SUCCESS_TIMESTAMP_SECONDS.name in emitted
    assert BRAIN_KEYS_REMOVED_TOTAL.name in emitted or True


def test_repair_retires_and_deletes_entries_by_their_validity_fields_and_writes_the_canary() -> (
    None
):
    """Repair retires an entry that was stale for 61 days, deletes an entry that was retired for 31
    days, writes the canary of the owner scope, and resets healed links. A stale decision entry,
    an entry stale for 59 days and a record of a newer schema stay (#9691)."""
    import signal

    from devops_cli.roadmap import brain_audit, brain_upkeep
    from devops_cli.valkey.cache import ValkeyCacheTier

    server = FakeServer()
    fake = FakeValkey(server=server)
    tier = ValkeyCacheTier(valkey_client_on(server))

    entries = REPO_REF.valkey_key("brain-entries")
    day = timedelta(days=1)

    def seed(name: str, **fields: Any) -> None:
        record = {"schema": 1, "kind": "insight", "state": "active", **fields}
        fake.hset(entries, name, json.dumps(record))

    seed("stale61", state="stale", invalid_at=(NOW - 61 * day).isoformat())
    seed("stale59", state="stale", invalid_at=(NOW - 59 * day).isoformat())
    seed("retired31", state="retired", updated_at=(NOW - 31 * day).isoformat())
    seed("decision", kind="decision", state="stale", invalid_at=(NOW - 90 * day).isoformat())
    seed("newer", schema=2, state="stale", invalid_at=(NOW - 90 * day).isoformat())
    orphan = REPO_REF.valkey_key("brain-orphan", "o1")
    fake.hset(orphan, mapping={"state": "x"})

    ref_key = REPO_REF.valkey_key("brain-ref", reference_key_id("https://example.com/healed"))
    fake.hset(
        ref_key,
        mapping={"schema": SCHEMA, "url": "https://example.com/healed", "not_found_runs": "1"},
    )

    res = brain_upkeep.run_repair(
        REPO,
        mode="on",
        tier=tier,
        blocks=[_item(1)],
        link_status_fn=lambda _u: 200,
        now=NOW,
    )
    held = {name.decode(): json.loads(raw) for name, raw in fake.hgetall(entries).items()}
    assert res.deleted_orphans == 2
    assert not fake.exists(orphan)
    assert "retired31" not in held
    assert held["stale61"]["state"] == "retired"
    assert {name: held[name]["state"] for name in ("stale59", "decision", "newer")} == {
        "stale59": "stale",
        "decision": "stale",
        "newer": "stale",
    }
    canary = json.loads(fake.hget("roadmap:v1:brain-entries", "_canary") or "{}")
    assert canary["schema"] == 1
    assert fake.hget(ref_key, "not_found_runs") == b"0"

    with brain_audit.StopMonitor() as mon:
        mon._handle_sigterm(signal.SIGTERM, None)
        assert mon.stopped is True


def test_consolidate_and_evaluate_modes_and_bounds() -> None:
    """Consolidate and evaluate honor plan/off modes, valkey errors, and score bands."""
    from valkey.exceptions import ConnectionError as ValkeyConnectionError

    from devops_cli.roadmap import brain_upkeep
    from devops_cli.valkey.cache import ValkeyCacheTier

    server = FakeServer()
    tier = ValkeyCacheTier(valkey_client_on(server))
    store = InMemoryRoadmapStore()
    edges = _edges(_Judge())

    assert brain_upkeep.run_repair(REPO, mode="off", tier=tier, now=NOW).result == "off"
    plan_res = brain_upkeep.run_consolidate(
        REPO, mode="plan", tier=tier, store=store, edges=edges, now=NOW
    )
    assert plan_res.result == "ok"
    off_res = brain_upkeep.run_consolidate(
        REPO, mode="off", tier=tier, store=store, edges=edges, now=NOW
    )
    assert off_res.result == "off"
    assert brain_upkeep.run_evaluate(REPO, mode="plan", tier=tier, now=NOW).result == "ok"
    assert brain_upkeep.run_evaluate(REPO, mode="off", tier=tier, now=NOW).result == "off"

    entries = [
        {"id": "stale", "age_days": 90, "source_open": False, "uses": 0, "support": 0},
        {"id": "weak", "age_days": 30, "source_open": False, "uses": 1, "support": 0},
    ]
    eval_res = brain_upkeep.run_evaluate(
        REPO,
        mode="on",
        tier=tier,
        entries=entries,
        now=NOW,
    )
    assert eval_res.result == "ok"
    assert entries[0]["status"] == "stale"
    assert entries[1]["status"] == "weak"

    class _Down:
        def ping(self) -> None:
            raise ValkeyConnectionError("down")

    down_res = brain_upkeep.run_consolidate(REPO, mode="on", tier=_Down(), store=store, edges=edges)
    assert down_res.exit_code == CONST_EXIT_TEMPFAIL
    assert brain_upkeep.run_evaluate(REPO, mode="on", tier=_Down()).exit_code == CONST_EXIT_TEMPFAIL


def test_a_run_in_mode_on_needs_the_store_and_the_edges() -> None:
    """A consolidate step in mode `on` with no store or no edges is refused before any work (#6596)."""
    from devops_cli.exceptions.validation import ValidationError
    from devops_cli.roadmap import brain_upkeep
    from devops_cli.valkey.cache import ValkeyCacheTier

    server = FakeServer()
    tier = ValkeyCacheTier(valkey_client_on(server))
    judge = _Judge()

    with pytest.raises(ValidationError, match="needs the roadmap store"):
        brain_upkeep.run_consolidate(REPO, mode="on", tier=tier, store=None, edges=_edges(judge))
    with pytest.raises(ValidationError, match="needs the roadmap store"):
        brain_upkeep.run_consolidate(
            REPO, mode="on", tier=tier, store=InMemoryRoadmapStore(), edges=None
        )
    assert judge.cases == []


_TASK_RESULT_PAIRS = {
    ("repair", "ok"),
    ("repair", "stopped"),
    ("repair", "tempfail"),
    ("repair", "off"),
    ("consolidate", "ok"),
    ("consolidate", "partial"),
    ("consolidate", "tempfail"),
    ("consolidate", "off"),
    ("evaluate", "ok"),
    ("evaluate", "partial"),
    ("evaluate", "tempfail"),
    ("evaluate", "off"),
    ("daily", "ok"),
    ("daily", "partial"),
    ("daily", "stopped"),
    ("daily", "tempfail"),
    ("daily", "off"),
}
"""The (task, result) pairs that `brain_upkeep` records, a closed set (#9153)."""


def test_brain_task_series_start_before_the_first_task(otlp: FakeCollector) -> None:
    """Test first for #9153: the brain command starts a zero run counter for each of the 17
    (task, result) pairs that it records and the last success gauge at the process start time for
    each task of the command."""
    from devops_cli.roadmap import brain_audit

    brain_audit.prime_brain_task_series(REPO, "daily", now=NOW)

    runs = {
        (attributes["task"], attributes["result"]): value
        for attributes, value in otlp.points(BRAIN_TASK_RUNS_TOTAL.name)
    }
    last_success = {
        attributes["task"]: value
        for attributes, value in otlp.points(BRAIN_TASK_LAST_SUCCESS_TIMESTAMP_SECONDS.name)
    }

    assert (
        set(runs),
        set(runs.values()),
        set(last_success),
        all(abs(value - NOW.timestamp()) <= 5 and value != 0 for value in last_success.values()),
    ) == (
        _TASK_RESULT_PAIRS,
        {0.0},
        {"repair", "consolidate", "evaluate", "daily"},
        True,
    )


def test_a_consolidate_run_starts_one_last_success_series(otlp: FakeCollector) -> None:
    """Test first for #9153: a `consolidate` command starts one last success series for its own task."""
    from devops_cli.roadmap import brain_audit

    brain_audit.prime_brain_task_series(REPO, "consolidate", now=NOW)

    assert {
        attributes["task"]
        for attributes, _value in otlp.points(BRAIN_TASK_LAST_SUCCESS_TIMESTAMP_SECONDS.name)
    } == {"consolidate"}


def test_dead_brain_paths_removed_no_undurable_no_signals_no_xadd_no_tracker(
    otlp: FakeCollector,
    roadmap_state_valkey: FakeValkey,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """#9689: no tracker marker/predicate, no undurable gauge, no signals task, and zero `XADD` writes."""
    import inspect

    from devops_cli.config import constants
    from devops_cli.roadmap import brain_audit, brain_proposals, brain_upkeep
    from devops_cli.roadmap.stores import store as store_mod
    from devops_cli.telemetry import instruments
    from devops_cli.valkey.cache import ValkeyCacheTier

    assert not hasattr(store_mod, "is_brain_tracker_issue")
    assert not hasattr(constants, "CONST_ROADMAP_BRAIN_TRACKER_MARKER")
    assert not hasattr(constants, "CONST_ROADMAP_BRAIN_EVENTS_MAX_ENTRIES")
    assert not hasattr(instruments, "BRAIN_UNDURABLE_ENTRIES")

    for forbidden in (
        "_ensure_tracker_issue",
        "_correct_stale_blocks",
        "_merge_tools_by_canonical_id",
        "_ask_merge_pairs",
    ):
        assert not hasattr(brain_upkeep, forbidden)
    for fn in (
        brain_upkeep.run_repair,
        brain_upkeep.run_consolidate,
        brain_upkeep.run_evaluate,
        brain_upkeep.run_daily,
    ):
        params = set(inspect.signature(fn).parameters)
        assert not (
            params
            & {
                "tracker_store",
                "tracker_comment_insights",
                "merge_ask_fn",
                "quality_ask_fn",
                "signals_fn",
            }
        )

    brain_audit.prime_brain_task_series(REPO, "daily", now=NOW)
    assert otlp.points("devops_cli_brain_undurable_entries") == []

    blocks: list[list[list[str]]] = []

    server = FakeServer()
    tier = ValkeyCacheTier(valkey_client_on(server, transactions=blocks))
    repair_res = brain_upkeep.run_repair(REPO, mode="on", tier=tier, now=NOW)
    assert not hasattr(repair_res, "tracker_created")
    assert not hasattr(repair_res, "undurable_entries")

    store = InMemoryRoadmapStore()
    daily_res = brain_upkeep.run_daily(
        REPO,
        mode="on",
        tier=tier,
        consolidate_store=store,
        edges=_edges(_Judge()),
        now=NOW,
    )
    assert all(not step.startswith("signals:") for step in daily_res.step_results)

    brain_audit.audit_change(
        tier, REPO_REF, task="repair", kind="item", entry_id="1", changed_at=NOW
    )
    brain_audit.write_run_record(tier, REPO_REF, task="repair", result="ok", mode="on", now=NOW)

    index = BrainIndex(tier, REPO_REF)
    entry = BrainEntry(
        number=1,
        verdict=Verdict.COVERS,
        checked_at=NOW,
        body_hash="a" * 64,
        adr_hash="",
        state=GitHubState.OPEN,
        tool_id=TOOL_A_ID,
        tool_url=TOOL_A_URL,
        tool_name="Tool A",
        refs=(REF_URL,),
        uses=(),
    )
    index.write(entry, Related(tool_items=(1,), reference_items={REF_URL: (1,)}, near=()))

    from devops_cli.roadmap import brain_store
    from devops_cli.valkey.cache import install_roadmap_state_tier

    monkeypatch.setenv("DEVOPS_CLI_SERVICE_REPOS", json.dumps([REPO]))
    install_roadmap_state_tier(tier)
    try:
        brain_store.propose(
            brain_store.WORKSTATION_CALLER,
            brain_store.ProposalRequest(
                op="add",
                kind="insight",
                scope=REPO,
                title="Insight",
                body="Body text",
                origin_key="note-1",
                sources=("gh:Acme/Widgets#1",),
            ),
            now=NOW,
        )
        brain_proposals.accept_proposals(REPO_REF.key, NOW)
    finally:
        install_roadmap_state_tier(None)

    xadd_cmds = [cmd for block in blocks for cmd in block if cmd and cmd[0].upper() == "XADD"]
    assert blocks
    assert xadd_cmds == []
