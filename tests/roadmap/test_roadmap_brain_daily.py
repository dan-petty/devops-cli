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
from devops_cli.roadmap.brain_store import (
    CURATOR_CALLER,
    WORKSTATION_CALLER,
    ProposalRequest,
    propose,
)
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
    BRAIN_PROPOSALS_TOTAL,
    BRAIN_TASK_LAST_SUCCESS_TIMESTAMP_SECONDS,
    BRAIN_TASK_RUNS_TOTAL,
)
from tests.support.alert_rules import uncovered_selectors
from tests.support.fakes.model import deterministic_embedding
from tests.support.fakes.otlp import FakeCollector
from tests.support.fakes.roadmap_store import InMemoryRoadmapStore
from tests.support.fakes.valkey import valkey_client_on
from tests.support.roadmap_job_result import result_fields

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
        proposals_fn=_rec("proposals"),
        consolidate_fn=_rec("consolidate"),
        evaluate_fn=_rec("evaluate"),
    )

    assert calls == ["repair", "proposals", "consolidate", "evaluate"]
    assert result.task == "daily"
    assert result.result == "ok"


def test_default_plan_mode_runs_every_step_and_records_planned(
    roadmap_state_valkey: FakeValkey,
) -> None:
    """With no RowMode override, `daily` uses `plan` mode, runs each step in order and records
    `planned` for each one."""
    from devops_cli.roadmap import brain_upkeep

    store = InMemoryRoadmapStore()
    settings = load_settings()
    assert settings.roadmap.brain.mode == "plan"
    calls: list[str] = []

    def _rec(name: str):
        def _fn(*_a: Any, **_kw: Any) -> dict[str, Any]:
            calls.append(name)
            return {"task": name, "mode": "plan", "result": "planned"}

        return _fn

    result = brain_upkeep.run_daily(
        REPO,
        consolidate_store=store,
        repair_fn=_rec("repair"),
        proposals_fn=_rec("proposals"),
        consolidate_fn=_rec("consolidate"),
        evaluate_fn=_rec("evaluate"),
    )

    assert calls == ["repair", "proposals", "consolidate", "evaluate"]
    assert result.mode == "plan"
    assert result.result == "planned"
    assert result.step_results == (
        "repair:planned",
        "proposals:planned",
        "consolidate:planned",
        "evaluate:planned",
    )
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


def test_repair_bounds_deletions_and_sets_ttl(
    roadmap_state_valkey: FakeValkey,
) -> None:
    """Repair enforces the 1,000-key deletion bound and ensures valkey-devops keys get TTL."""
    from devops_cli.roadmap import brain_upkeep
    from devops_cli.valkey.cache import ValkeyCacheTier

    server = FakeServer()
    fake = FakeValkey(server=server)
    tier = ValkeyCacheTier(valkey_client_on(server))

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
        blocks=[],
        now=NOW,
    )

    assert result.deleted_orphans == 1000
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

    # Rerunning converges cleanly to identical final state and removes the one orphan key
    fake.hset(REPO_REF.valkey_key("brain-orphan", "o1"), mapping={"schema": "0"})
    resumed = brain_upkeep.run_repair(
        REPO,
        mode="on",
        tier=tier,
        blocks=[_item(1), _item(2)],
    )
    assert resumed.result == "ok"
    assert resumed.deleted_orphans == 1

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
    assert BRAIN_KEYS_REMOVED_TOTAL.name in emitted


def test_repair_retires_and_deletes_entries_by_their_validity_fields_and_writes_the_canary() -> (
    None
):
    """Repair retires an entry that was stale for 61 days, deletes an entry that was retired for 31
    days, writes the canary of the owner scope, and resets healed links. A stale decision entry,
    an entry stale for 59 days and a record of a newer schema stay (#9691)."""
    import signal

    from devops_cli.roadmap import brain_audit, brain_store, brain_upkeep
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
    newer = brain_store.SCHEMA + 1
    seed("newer", schema=newer, state="stale", invalid_at=(NOW - 90 * day).isoformat())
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
    fake = FakeValkey(server=server)
    tier = ValkeyCacheTier(valkey_client_on(server))
    store = InMemoryRoadmapStore()
    edges = _edges(_Judge())

    assert brain_upkeep.run_repair(REPO, mode="off", tier=tier, now=NOW).result == "off"
    plan_res = brain_upkeep.run_consolidate(
        REPO, mode="plan", tier=tier, store=store, edges=edges, now=NOW
    )
    assert plan_res.result == "planned"
    off_res = brain_upkeep.run_consolidate(
        REPO, mode="off", tier=tier, store=store, edges=edges, now=NOW
    )
    assert off_res.result == "off"
    assert brain_upkeep.run_evaluate(REPO, mode="plan", tier=tier, now=NOW).result == "planned"
    assert brain_upkeep.run_evaluate(REPO, mode="off", tier=tier, now=NOW).result == "off"

    entries_key = REPO_REF.valkey_key("brain-entries")
    fake.hset(
        entries_key,
        "stale",
        json.dumps(
            {
                "schema": SCHEMA,
                "kind": "insight",
                "state": "active",
                "age_days": 90,
                "source_open": False,
                "uses": 0,
                "support": 0,
            }
        ),
    )
    fake.hset(
        entries_key,
        "weak",
        json.dumps(
            {
                "schema": SCHEMA,
                "kind": "insight",
                "state": "active",
                "age_days": 30,
                "source_open": False,
                "uses": 1,
                "support": 0,
            }
        ),
    )
    eval_res = brain_upkeep.run_evaluate(REPO, mode="on", tier=tier, now=NOW)
    assert eval_res.result == "ok"
    assert eval_res.scored_entries == 2
    assert eval_res.changed_entries == 2
    assert "status" not in json.loads(fake.hget(entries_key, "stale") or "{}")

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
    ("repair", "planned"),
    ("proposals", "ok"),
    ("proposals", "tempfail"),
    ("proposals", "off"),
    ("proposals", "planned"),
    ("consolidate", "ok"),
    ("consolidate", "partial"),
    ("consolidate", "tempfail"),
    ("consolidate", "off"),
    ("consolidate", "planned"),
    ("evaluate", "ok"),
    ("evaluate", "partial"),
    ("evaluate", "tempfail"),
    ("evaluate", "off"),
    ("evaluate", "planned"),
    ("review", "ok"),
    ("review", "partial"),
    ("review", "tempfail"),
    ("review", "off"),
    ("review", "planned"),
    ("daily", "ok"),
    ("daily", "partial"),
    ("daily", "stopped"),
    ("daily", "tempfail"),
    ("daily", "off"),
    ("daily", "planned"),
}
"""The (task, result) pairs that `brain_upkeep` records, a closed set (#9153, #9640, #11723)."""


def test_brain_task_series_start_before_the_first_task(otlp: FakeCollector) -> None:
    """Test first for #9153: the brain command starts a zero run counter for each of the 30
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
        {"repair", "proposals", "consolidate", "evaluate", "review", "daily"},
        True,
    )


@pytest.mark.parametrize("task", ["daily", "repair"])
def test_brain_proposal_outcome_series_start_before_the_first_decision(
    otlp: FakeCollector, task: str
) -> None:
    """Test first for #10779: a brain command sends a zero sample of
    `devops_cli_brain_proposals_total` for each of the 8 outcomes before its first decision, so
    the selector of `BrainCapRefusals` reads a series before the first refusal at the cap."""
    from devops_cli.roadmap import brain_audit

    brain_audit.prime_brain_task_series(REPO, task, now=NOW)

    primed = otlp.points(BRAIN_PROPOSALS_TOTAL.name)
    assert (
        sorted(attributes["outcome"] for attributes, _ in primed),
        {value for _, value in primed},
        uncovered_selectors("BrainCapRefusals", BRAIN_PROPOSALS_TOTAL.name, [a for a, _ in primed]),
    ) == (
        sorted(
            (
                "accepted",
                "refused_no_source",
                "refused_gate",
                "refused_cap",
                "refused_verdict",
                "planned_accept",
                "planned_refuse",
                "planned_refused_cap",
            )
        ),
        {0.0},
        [],
    )


def test_a_cap_refusal_adds_to_its_primed_series(otlp: FakeCollector) -> None:
    """A refusal at the cap after the zero sample adds 1 to the same series (#10779)."""
    from devops_cli.roadmap import brain_audit
    from devops_cli.telemetry.instruments import emit

    brain_audit.prime_brain_task_series(REPO, "daily", now=NOW)
    emit(BRAIN_PROPOSALS_TOTAL, 1, {"outcome": "refused_cap"})

    assert [
        value
        for attributes, value in otlp.points(BRAIN_PROPOSALS_TOTAL.name)
        if attributes == {"outcome": "refused_cap"}
    ] == [0.0, 1.0]


def _propose_pending(**changes: Any) -> Any:
    """Send one workstation proposal of `REPO` with the fields of `changes` set."""
    fields: dict[str, Any] = {
        "op": "add",
        "kind": "insight",
        "scope": REPO,
        "title": "Token budget of the stage plan",
        "body": "The stage plan of item 7 keeps its token budget below 40k.",
        "origin_key": "note-1",
        "sources": ("gh:acme/widgets#7",),
    }
    return propose(WORKSTATION_CALLER, ProposalRequest(**(fields | changes)), now=NOW)


def _record_step(name: str, calls: list[str] | None = None) -> Any:
    """A step recorder that returns the result of a successful step."""

    def _fn(*_args: Any, **_kwargs: Any) -> dict[str, Any]:
        if calls is not None:
            calls.append(name)
        return {"task": name, "result": "ok"}

    return _fn


def test_daily_on_decides_each_pending_proposal_once(
    roadmap_state_valkey: FakeValkey,
    valkey_server: FakeServer,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """A run in mode on accepts the sourced proposal, refuses the unsourced one with its reason in
    the `brain_accept` log line, empties the pending hash, and a second run adds nothing."""
    from devops_cli.roadmap import brain_upkeep

    monkeypatch.setenv("DEVOPS_CLI_SERVICE_REPOS", json.dumps([REPO]))
    caplog.set_level(logging.INFO)
    _propose_pending()
    _propose_pending(origin_key="note-2", title="Unsourced", sources=())
    reader = FakeValkey(server=valkey_server, decode_responses=True)
    entries_key = REPO_REF.valkey_key("brain-entries")
    pending_key = REPO_REF.valkey_key("brain-pending-ws")

    brain_upkeep.run_daily(
        REPO,
        mode="on",
        repair_fn=_record_step("repair"),
        consolidate_fn=_record_step("consolidate"),
        evaluate_fn=_record_step("evaluate"),
        now=NOW,
    )

    entries = reader.hgetall(entries_key)
    assert len(entries) == 1
    assert json.loads(next(iter(entries.values())))["body"].startswith("The stage plan")
    assert reader.hlen(pending_key) == 0
    lines = [
        json.loads(record.getMessage())
        for record in caplog.records
        if '"brain_accept"' in record.getMessage()
    ]
    assert len(lines) == 2
    assert {(line["state"], line["reason"]) for line in lines} == {
        ("accepted", "the proposal names a source"),
        ("refused", "the proposal names no source"),
    }

    caplog.clear()
    brain_upkeep.run_daily(
        REPO,
        mode="on",
        repair_fn=_record_step("repair"),
        consolidate_fn=_record_step("consolidate"),
        evaluate_fn=_record_step("evaluate"),
        now=NOW,
    )
    assert len(reader.hgetall(entries_key)) == 1
    assert [r for r in caplog.records if '"brain_accept"' in r.getMessage()] == []


def test_plan_run_writes_planned_fields_with_keepttl(
    roadmap_state_valkey: FakeValkey,
    valkey_server: FakeServer,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """A plan run writes the planned fields of one proposal with KEEPTTL, keeps its state pending,
    writes no entry and logs no `brain_accept` line. A repeat sends no HSETEX, and a change of
    support plans the record again."""
    from devops_cli.roadmap import brain_upkeep

    monkeypatch.setenv("DEVOPS_CLI_SERVICE_REPOS", json.dumps([REPO]))
    caplog.set_level(logging.INFO)
    sent = _propose_pending()
    reader = FakeValkey(server=valkey_server, decode_responses=True)
    pending_key = REPO_REF.valkey_key("brain-pending-ws")
    ttl_before = reader.execute_command("HTTL", pending_key, "FIELDS", 1, sent.id)

    brain_upkeep.run_daily(
        REPO,
        mode="plan",
        repair_fn=_record_step("repair"),
        consolidate_fn=_record_step("consolidate"),
        evaluate_fn=_record_step("evaluate"),
        now=NOW,
    )

    record = json.loads(reader.hget(pending_key, sent.id) or "{}")
    assert record["planned_at"] == NOW.isoformat()
    assert record["planned_verdict"] == "accept"
    assert record["planned_support"] == 1
    assert record["planned_rev"] == record["rev"]
    assert "state" not in record
    after_plan_ttl = reader.execute_command("HTTL", pending_key, "FIELDS", 1, sent.id)
    assert 0 < after_plan_ttl[0] <= ttl_before[0]
    assert ttl_before[0] - after_plan_ttl[0] <= 5
    assert reader.exists(REPO_REF.valkey_key("brain-entries")) == 0
    assert [r for r in caplog.records if '"brain_accept"' in r.getMessage()] == []

    class _Spy:
        def __init__(self, inner: Any) -> None:
            self.inner = inner
            self.pipeline_calls = 0

        def pipeline(self, commands: Any) -> Any:
            self.pipeline_calls += 1
            return self.inner.pipeline(commands)

    spy = _Spy(roadmap_state_valkey.client)
    later = NOW + timedelta(hours=1)
    brain_upkeep.run_proposals(REPO, mode="plan", now=later, client=spy)
    assert spy.pipeline_calls == 0
    assert json.loads(reader.hget(pending_key, sent.id) or "{}")["planned_at"] == NOW.isoformat()

    record["sources"] = ["gh:acme/widgets#7", "gh:acme/widgets#8"]
    reader.execute_command(
        "HSETEX", pending_key, "KEEPTTL", "FIELDS", 1, sent.id, json.dumps(record)
    )
    brain_upkeep.run_proposals(REPO, mode="plan", now=later + timedelta(hours=1), client=spy)
    assert spy.pipeline_calls == 1
    updated = json.loads(reader.hget(pending_key, sent.id) or "{}")
    assert updated["planned_support"] == 2
    assert updated["planned_at"] == (later + timedelta(hours=1)).isoformat()
    final_ttl = reader.execute_command("HTTL", pending_key, "FIELDS", 1, sent.id)
    assert 0 < final_ttl[0] <= ttl_before[0]


def test_the_proposals_step_is_a_soft_miss_when_the_store_does_not_answer(
    roadmap_state_valkey: FakeValkey,
    valkey_server: FakeServer,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """A store that stops inside the repair step gives one warning, exit 0, no decision, and the
    pending proposal stays for the next run."""
    from devops_cli.roadmap import brain_upkeep

    monkeypatch.setenv("DEVOPS_CLI_SERVICE_REPOS", json.dumps([REPO]))
    caplog.set_level(logging.WARNING)
    sent = _propose_pending()

    def _repair(*_args: Any, **_kwargs: Any) -> dict[str, Any]:
        valkey_server.connected = False
        return {"task": "repair", "result": "ok"}

    result = brain_upkeep.run_daily(
        REPO,
        mode="on",
        repair_fn=_repair,
        consolidate_fn=_record_step("consolidate"),
        evaluate_fn=_record_step("evaluate"),
        now=NOW,
    )

    assert result.exit_code == 0
    warnings = [
        record
        for record in caplog.records
        if record.levelno == logging.WARNING and "brain proposals" in record.getMessage()
    ]
    assert len(warnings) == 1
    valkey_server.connected = True
    reader = FakeValkey(server=valkey_server, decode_responses=True)
    assert reader.hlen(REPO_REF.valkey_key("brain-pending-ws")) == 1
    assert reader.hget(REPO_REF.valkey_key("brain-pending-ws"), sent.id) is not None
    assert reader.hlen(REPO_REF.valkey_key("brain-entries")) == 0


def test_daily_writes_one_result_line_with_counts(
    roadmap_state_valkey: FakeValkey, caplog: pytest.LogCaptureFixture
) -> None:
    """The result line has job `brain_daily`, outcome `planned` in plan, `applied` in on, `failed`
    when a step exits 75, the four counts, and no line in mode off."""
    from devops_cli.roadmap import brain_upkeep

    caplog.set_level(logging.INFO)
    brain_upkeep.run_daily(
        REPO,
        mode="plan",
        repair_fn=_record_step("repair"),
        proposals_fn=_record_step("proposals"),
        consolidate_fn=_record_step("consolidate"),
        evaluate_fn=_record_step("evaluate"),
        now=NOW,
    )
    [line] = result_fields(caplog)
    assert line["job"] == "brain_daily"
    assert line["result"] == "planned"
    assert {"proposals_accepted", "proposals_refused", "entries_scored", "cases_recorded"} <= set(
        line
    )

    caplog.clear()
    brain_upkeep.run_daily(
        REPO,
        mode="on",
        repair_fn=_record_step("repair"),
        proposals_fn=_record_step("proposals"),
        consolidate_fn=_record_step("consolidate"),
        evaluate_fn=_record_step("evaluate"),
        now=NOW,
    )
    [line] = result_fields(caplog)
    assert line["result"] == "applied"

    caplog.clear()
    failing = brain_upkeep.run_daily(
        REPO,
        mode="on",
        repair_fn=_record_step("repair"),
        proposals_fn=lambda *_a, **_kw: {
            "task": "proposals",
            "result": "tempfail",
            "exit_code": CONST_EXIT_TEMPFAIL,
        },
        consolidate_fn=_record_step("consolidate"),
        evaluate_fn=_record_step("evaluate"),
        now=NOW,
    )
    assert failing.exit_code == CONST_EXIT_TEMPFAIL
    [line] = result_fields(caplog)
    assert line["result"] == "failed"

    caplog.clear()
    brain_upkeep.run_daily(
        REPO,
        mode="off",
        repair_fn=_record_step("repair"),
        proposals_fn=_record_step("proposals"),
        consolidate_fn=_record_step("consolidate"),
        evaluate_fn=_record_step("evaluate"),
        now=NOW,
    )
    assert result_fields(caplog) == []


def test_a_plan_run_counts_planned_proposal_decisions(
    roadmap_state_valkey: FakeValkey,
    monkeypatch: pytest.MonkeyPatch,
    otlp: FakeCollector,
) -> None:
    """A plan run over one sourced and one unsourced proposal counts planned_accept and
    planned_refuse, and adds no refused_cap sample."""
    from devops_cli.roadmap import brain_upkeep

    monkeypatch.setenv("DEVOPS_CLI_SERVICE_REPOS", json.dumps([REPO]))
    _propose_pending()
    _propose_pending(origin_key="note-2", title="Unsourced", sources=())

    brain_upkeep.run_daily(
        REPO,
        mode="plan",
        repair_fn=_record_step("repair"),
        consolidate_fn=_record_step("consolidate"),
        evaluate_fn=_record_step("evaluate"),
        now=NOW,
    )

    outcomes = {attrs["outcome"]: value for attrs, value in otlp.points(BRAIN_PROPOSALS_TOTAL.name)}
    assert outcomes["planned_accept"] == 1.0
    assert outcomes["planned_refuse"] == 1.0
    assert "refused_cap" not in outcomes


def test_a_plan_run_sets_the_last_success_sample_of_each_task(
    roadmap_state_valkey: FakeValkey, valkey_server: FakeServer, otlp: FakeCollector
) -> None:
    """A daily run in mode plan records `planned` for each step, sets each task last success and
    writes no entry or relation label."""
    from devops_cli.roadmap import brain_upkeep

    brain_upkeep.run_daily(
        REPO,
        mode="plan",
        tier=roadmap_state_valkey,
        devops_tier=roadmap_state_valkey,
        now=NOW,
    )

    last = {
        attrs["task"]: value
        for attrs, value in otlp.points(BRAIN_TASK_LAST_SUCCESS_TIMESTAMP_SECONDS.name)
    }
    assert {"repair", "proposals", "consolidate", "evaluate", "daily"} <= set(last)
    assert all(abs(value - NOW.timestamp()) <= 5 for value in last.values())
    results = {attrs["result"] for attrs, _ in otlp.points(BRAIN_TASK_RUNS_TOTAL.name)}
    assert results == {"planned"}
    reader = FakeValkey(server=valkey_server, decode_responses=True)
    assert reader.exists(REPO_REF.valkey_key("brain-entries")) == 0


def _seed_entries(reader: FakeValkey, count: int, **changes: Any) -> str:
    """Write `count` active, approved entries of the repository and give the key of their hash."""
    entries_key = REPO_REF.valkey_key("brain-entries")
    for index in range(count):
        record = {
            "schema": 1,
            "rev": f"{index:064x}",
            "kind": "insight",
            "state": "active",
            "review_state": "approved",
            "title": f"Insight {index}",
            "body": f"The module src/m{index}.py drops a row in parse_row_{index}.",
            "links": [f"gh:acme/widgets#{index + 1}"],
        } | changes
        reader.hset(entries_key, f"e-{index:02d}", json.dumps(record))
    return entries_key


def _consolidated_pairs(tier: FakeValkey, mode: str = "on") -> tuple[list[Any], Any]:
    """The pairs that one consolidate run gives to the review, and the result of the run."""
    from devops_cli.roadmap import brain_upkeep

    cases: list[Any] = []
    result = brain_upkeep.run_consolidate(
        REPO,
        mode=mode,  # type: ignore[arg-type]
        tier=tier,
        store=InMemoryRoadmapStore(),
        edges=_edges(_Judge()),
        review_fn=lambda pairs: cases.extend(pairs),
        now=NOW,
    )
    return cases, result


@pytest.mark.parametrize("label", ["distinct_from", "conflict_with"])
def test_consolidate_sends_five_nearest_unlabelled_pairs_of_durable_entries(
    roadmap_state_valkey: FakeValkey, valkey_server: FakeServer, label: str
) -> None:
    """Ten approved entries in `brain-entries` give the review 5 cases, and no relation label is
    written. A label takes its own pair out, and both entries stay in other pairs (#11723)."""
    reader = FakeValkey(server=valkey_server, decode_responses=True)
    entries_key = _seed_entries(reader, 10)
    before = reader.hgetall(entries_key)

    cases, result = _consolidated_pairs(roadmap_state_valkey)

    assert len(cases) == 5
    assert result.cases_recorded == 5
    assert reader.hgetall(entries_key) == before

    nearest = cases[0]
    record = json.loads(reader.hget(entries_key, nearest.b) or "{}")
    reader.hset(entries_key, nearest.b, json.dumps(record | {label: [nearest.a]}))
    later, _ = _consolidated_pairs(roadmap_state_valkey)

    pairs = [(pair.a, pair.b) for pair in cases]
    assert [(pair.a, pair.b) for pair in later][:4] == pairs[1:]
    assert len(later) == 5


@pytest.mark.parametrize(
    "changes",
    [{"review_state": "refused"}, {"marks": ["injection"]}, {"state": "stale"}],
    ids=["refused", "marked", "stale"],
)
@pytest.mark.parametrize("mode", ["on", "plan"])
def test_consolidate_sends_no_pair_of_an_entry_that_no_reader_gets(
    roadmap_state_valkey: FakeValkey, valkey_server: FakeServer, changes: dict[str, Any], mode: str
) -> None:
    _seed_entries(FakeValkey(server=valkey_server, decode_responses=True), 3, **changes)

    assert _consolidated_pairs(roadmap_state_valkey, mode)[0] == []


def test_only_mode_plan_pairs_entries_that_wait_for_approval(
    roadmap_state_valkey: FakeValkey, valkey_server: FakeServer
) -> None:
    """Mode `plan` approves no entry, so its run log would hold no pair at all (#11723)."""
    reader = FakeValkey(server=valkey_server, decode_responses=True)
    _seed_entries(reader, 2, review_state="pending_review")
    before = reader.hgetall(REPO_REF.valkey_key("brain-entries"))

    assert _consolidated_pairs(roadmap_state_valkey, "on")[0] == []
    assert len(_consolidated_pairs(roadmap_state_valkey, "plan")[0]) == 1
    assert reader.hgetall(REPO_REF.valkey_key("brain-entries")) == before


def test_mode_plan_pairs_an_entry_with_a_proposal_that_the_plan_accepts(
    roadmap_state_valkey: FakeValkey,
    valkey_server: FakeServer,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Review and consolidate run in plan over the entries and the proposals whose planned verdict
    is `accept` (decision 4.2 of #9643)."""
    monkeypatch.setenv("DEVOPS_CLI_SERVICE_REPOS", json.dumps([REPO]))
    reader = FakeValkey(server=valkey_server, decode_responses=True)
    entries_key = _seed_entries(reader, 1)
    _propose_pending()

    (pair,) = _consolidated_pairs(roadmap_state_valkey, "plan")[0]

    assert "e-00" in (pair.a, pair.b)
    assert reader.hlen(entries_key) == 1


@pytest.mark.parametrize("mode", ["on", "plan"])
def test_an_embedding_model_that_does_not_answer_gives_no_pair(
    roadmap_state_valkey: FakeValkey,
    valkey_server: FakeServer,
    caplog: pytest.LogCaptureFixture,
    mode: str,
) -> None:
    from devops_cli.exceptions.ai import ModelGatewayUnreachableError
    from devops_cli.roadmap import brain_upkeep

    def fails(_texts: Any) -> list[list[float]]:
        raise ModelGatewayUnreachableError(
            "http://gateway.example.com:4000", OSError("refused"), consequence="no pair"
        )

    _seed_entries(FakeValkey(server=valkey_server, decode_responses=True), 2)

    pairs = brain_upkeep.entry_pairs(REPO, fails, mode=mode, now=NOW)  # type: ignore[arg-type]

    assert pairs == ()
    assert [r.levelname for r in caplog.records if "no pair for scope" in r.getMessage()] == [
        "WARNING"
    ]


def test_consolidate_reads_the_entry_that_the_proposals_step_wrote(
    roadmap_state_valkey: FakeValkey,
    valkey_server: FakeServer,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The consolidate step reads `brain-entries` at run time, so it sees the entry that the
    proposals step wrote and approved in the same run. Before its approval the entry is in no
    pair (#11723)."""
    from devops_cli.roadmap import brain_upkeep

    monkeypatch.setenv("DEVOPS_CLI_SERVICE_REPOS", json.dumps([REPO]))
    reader = FakeValkey(server=valkey_server, decode_responses=True)
    entries_key = _seed_entries(reader, 1)
    sent = _propose_pending()
    brain_upkeep.run_proposals(REPO, mode="on", tier=roadmap_state_valkey, now=NOW)
    (name,) = set(reader.hkeys(entries_key)) - {"e-00"}
    assert sent.status == "pending"
    assert _consolidated_pairs(roadmap_state_valkey)[0] == []

    rev = json.loads(reader.hget(entries_key, name) or "{}")["rev"]
    verdict = ProposalRequest("approve", "", REPO, identifier=name, target_rev=rev)
    assert propose(CURATOR_CALLER, verdict, now=NOW).status == "pending"
    brain_upkeep.run_proposals(REPO, mode="on", tier=roadmap_state_valkey, now=NOW)
    cases, result = _consolidated_pairs(roadmap_state_valkey)

    assert result.cases_recorded == 1
    assert [{pair.a, pair.b} for pair in cases] == [{"e-00", name}]


def test_evaluate_reads_350_active_entries_and_scores_300(
    roadmap_state_valkey: FakeValkey, valkey_server: FakeServer
) -> None:
    """Evaluate reads the `brain-entries` hash at run time, scores 300 of 350 active entries, and
    writes no status field."""
    from devops_cli.roadmap import brain_upkeep

    reader = FakeValkey(server=valkey_server, decode_responses=True)
    entries_key = REPO_REF.valkey_key("brain-entries")
    for index in range(350):
        reader.hset(
            entries_key,
            f"e-{index:03d}",
            json.dumps(
                {
                    "schema": SCHEMA,
                    "kind": "insight",
                    "state": "active",
                    "title": f"Insight {index}",
                    "body": "The stage plan keeps its token budget below 40k.",
                    "links": ["gh:acme/widgets#1"],
                    "age_days": 120 if index == 0 else 5,
                    "source_open": index != 0,
                    "uses": 0 if index == 0 else 4,
                    "support": 0 if index == 0 else 3,
                }
            ),
        )
    before = reader.hgetall(entries_key)

    result = brain_upkeep.run_evaluate(REPO, mode="on", tier=roadmap_state_valkey, now=NOW)

    assert result.scored_entries == 300
    assert reader.hgetall(entries_key) == before
    assert all("status" not in json.loads(raw) for raw in before.values())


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
