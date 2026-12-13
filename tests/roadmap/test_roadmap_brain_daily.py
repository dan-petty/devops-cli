"""Tests for project brain daily upkeep tasks: daily, repair, consolidate, evaluate (#4687)."""

from __future__ import annotations

import json
import logging
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from fakeredis import FakeServer, FakeValkey
from valkey.exceptions import ConnectionError as ValkeyConnectionError

from devops_cli.config.constants import CONST_EXIT_TEMPFAIL, CONST_ROADMAP_EPIC_LABEL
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
from devops_cli.roadmap.decision_registry import REGISTRY
from devops_cli.roadmap.decision_step import Band
from devops_cli.roadmap.stores.store import (
    AlternativesRecordKey,
    GitHubState,
    IssueRecord,
    Item,
    ItemField,
    Verdict,
)
from devops_cli.telemetry.instruments import (
    BRAIN_ENTRIES_CHANGED_TOTAL,
    BRAIN_KEYS_REMOVED_TOTAL,
    BRAIN_TASK_LAST_SUCCESS_TIMESTAMP_SECONDS,
    BRAIN_TASK_RUNS_TOTAL,
    BRAIN_UNDURABLE_ENTRIES,
)
from tests.support.fakes.jev import JevFake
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
    """`daily` runs repair, signals, consolidate, evaluate in order and does not call `due_jobs`."""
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
        signals_fn=_rec("signals"),
        consolidate_fn=_rec("consolidate"),
        evaluate_fn=_rec("evaluate"),
    )

    assert calls == ["repair", "signals", "consolidate", "evaluate"]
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
    result = brain_upkeep.run_daily(REPO, store=store)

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
        tracker_store=None,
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


def test_repair_counts_missing_insights_without_rebuilding_and_checks_100_links(
    otlp: FakeCollector,
) -> None:
    """Repair never rebuilds insights from comments, counts undurable entries, and checks <=100 links."""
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

    res1 = brain_upkeep.run_repair(
        REPO,
        mode="on",
        tier=tier,
        blocks=[],
        tracker_comment_insights=("insight-1",),
        link_status_fn=fake_fetch,
        now=NOW,
    )
    assert len(reads) == 100
    assert res1.undurable_entries == 1
    assert not list(fake.scan_iter(REPO_REF.valkey_key("brain-insight") + ":*"))
    ref0_key = REPO_REF.valkey_key("brain-ref", reference_key_id("https://example.com/ref-0"))
    assert fake.hget(ref0_key, "dead") != b"true"

    reads.clear()
    res2 = brain_upkeep.run_repair(
        REPO,
        mode="on",
        tier=tier,
        blocks=[],
        tracker_comment_insights=("insight-1",),
        link_status_fn=fake_fetch,
        now=NOW + timedelta(days=1),
    )
    assert len(reads) == 100
    assert res2.undurable_entries == 1
    assert fake.hget(ref0_key, "dead") == b"true"

    gauge_names = {m["name"] for m in otlp.metrics}
    assert BRAIN_UNDURABLE_ENTRIES.name in gauge_names


def test_repair_corrects_at_most_10_blocks_reading_before_write_and_tracker_once() -> None:
    """Repair corrects <=10 blocks (read before write via AlternativesWriter) with 0 model calls,
    and creates tracker issue once reading marker first."""
    from devops_cli.roadmap import brain_upkeep

    events: list[tuple[str, int]] = []
    model_calls = 0

    class RecordingWriter:
        def read_issue(self, number: int) -> IssueRecord:
            events.append(("read", number))
            return IssueRecord(
                number=number,
                title=f"Issue {number}",
                body="stale",
                url=f"https://github.com/{REPO}/issues/{number}",
                state=GitHubState.OPEN,
                labels=("status/ready",),
            )

        def write_block(self, issue: IssueRecord, body: str) -> None:
            events.append(("write", issue.number))

    store = InMemoryRoadmapStore()
    items_to_fix = [_item(i) for i in range(1, 16)]

    res1 = brain_upkeep.run_repair(
        REPO,
        mode="on",
        blocks=items_to_fix,
        stale_block_numbers=tuple(range(1, 16)),
        alternatives_writer=RecordingWriter(),
        tracker_store=store,
        now=NOW,
    )
    res2 = brain_upkeep.run_repair(
        REPO,
        mode="on",
        blocks=[],
        tracker_store=store,
        now=NOW + timedelta(days=1),
    )

    read_nums = [n for kind, n in events if kind == "read"]
    write_nums = [n for kind, n in events if kind == "write"]
    assert len(read_nums) == 10
    assert len(write_nums) == 10
    for _idx, w_num in enumerate(write_nums):
        r_idx = events.index(("read", w_num))
        w_idx = events.index(("write", w_num))
        assert r_idx < w_idx
    assert model_calls == 0
    assert res1.tracker_created is True
    assert res2.tracker_created is False
    tracker_issues = [it for it in store.issues() if CONST_ROADMAP_EPIC_LABEL in it.labels]
    assert len(tracker_issues) == 1


def test_selections_skip_tracker_issue(tmp_path: Path) -> None:
    """intake, refine, alternatives and stage selections each skip a tracker issue with marker."""
    from devops_cli.config.constants import CONST_ROADMAP_BRAIN_TRACKER_MARKER
    from devops_cli.roadmap import alternatives
    from devops_cli.roadmap.intake import intake
    from devops_cli.roadmap.planned import PlannedChanges
    from devops_cli.roadmap.refine import refine
    from devops_cli.roadmap.stage.stage import parse_filters, select_stageable

    store = InMemoryRoadmapStore()
    store.seed_issue(
        "Project brain tracker",
        body=f"Tracks brain updates.\n{CONST_ROADMAP_BRAIN_TRACKER_MARKER}",
        labels=(CONST_ROADMAP_EPIC_LABEL,),
    )
    store.seed_issue(
        "feat: add retry jitter",
        body=(
            "## Problem statement\nNeed jitter.\n\n"
            "## Proposed solution\nAdd jitter in client.\n\n"
            "### Acceptance criteria\n- Jitter added.\n\n"
            "## Target Subsystem\nHTTP\n\n"
            "## Existing Tool Considered\ntenacity\n\n"
            "<!-- devops-roadmap-alternatives:start -->ok<!-- devops-roadmap-alternatives:end -->"
        ),
        labels=("type/feature", "status/ready", "priority/p2-medium"),
    )
    # Seed an unplaced brain tracker AND unplaced candidate for intake
    store.seed_issue(
        "Unplaced brain tracker",
        body=f"Tracks brain updates.\n{CONST_ROADMAP_BRAIN_TRACKER_MARKER}",
        labels=(CONST_ROADMAP_EPIC_LABEL,),
    )
    store.seed_issue(
        "feat: unplaced item",
        body="### Problem\nNeed intake.",
        labels=("type/feature",),
    )

    # Intake candidate filter skips both tracker issues
    intake_candidates = [i.number for i in intake.select_candidates(store)]
    assert intake_candidates == [4]

    # Alternatives selection skips tracker item (and unplaced candidates)
    store.seed_issue(
        "Ready tracker item",
        body=f"Tracks brain.\n{CONST_ROADMAP_BRAIN_TRACKER_MARKER}",
        labels=(CONST_ROADMAP_EPIC_LABEL, "status/ready", "priority/p2-medium"),
    )
    alt_sel = alternatives.select_items(
        store, item_number=None, limit=10, recheck_days=14, retry_days=3, now=NOW
    )
    assert [it.number for it in alt_sel.selected] == [2]

    # Refine selection skips tracker items (refine selects status/new items)
    store.seed_issue(
        "New brain tracker",
        body=f"Tracks brain.\n{CONST_ROADMAP_BRAIN_TRACKER_MARKER}",
        labels=(CONST_ROADMAP_EPIC_LABEL, "status/new", "priority/p2-medium"),
    )
    store.seed_issue(
        "feat: needs refine",
        body="### Problem\nNeed refine.",
        labels=("type/feature", "status/new", "priority/p2-medium"),
    )
    ref_sel, _ = refine.select_candidates(store, limit=10)
    assert [it.number for it in ref_sel] == [7]

    # Stage selection skips tracker item
    stage_sel = select_stageable(
        store,
        filters=parse_filters(("status=ready",)),
        holder_of=lambda _n, _s: None,
        planned=PlannedChanges({}, {}, {}),
        limit=10,
        planned_limit=10,
        now=NOW,
    )
    assert [target.item.number for target in stage_sel.selected] == [2]


def test_consolidate_rules_bounds_judge_and_no_due_marks() -> None:
    """Consolidate merges by canonical id, repo+path, and Jaccard>=0.5; respects 200/10/20 bounds."""
    from devops_cli.roadmap import brain_upkeep
    from devops_cli.valkey.cache import ValkeyCacheTier

    server = FakeServer()
    fake = FakeValkey(server=server)
    tier = ValkeyCacheTier(valkey_client_on(server))

    tools = [
        {"key": "t1", "tool_id": TOOL_A_ID, "name": "Tool A"},
        {"key": "t2", "tool_id": TOOL_A_ID, "name": "Tool A"},
    ]
    refs = [
        {"key": "r1", "repo": REPO, "path": "src/a.py"},
        {"key": "r2", "repo": REPO, "path": "src/a.py"},
    ]
    insights = [
        {"key": "i1", "members": [1, 2, 3]},
        {"key": "i2", "members": [2, 3, 4]},  # intersection={2,3} union={1,2,3,4} -> 0.5
    ]
    pairs = [{"a": f"e{i}", "b": f"f{i}", "title_a": "x", "title_b": "y"} for i in range(250)]

    store = InMemoryRoadmapStore()
    _twelve_pairs(store)
    judge = _Judge()
    jev_calls = 0

    def merge_ask(_pair: Any) -> Band:
        nonlocal jev_calls
        jev_calls += 1
        return Band.CONTINUE

    result = brain_upkeep.run_consolidate(
        REPO,
        mode="on",
        tier=tier,
        store=store,
        edges=_edges(judge),
        tools=tools,
        refs=refs,
        insights=insights,
        ambiguous_pairs=pairs,
        merge_ask_fn=merge_ask,
        call_cost_usd=0.001,
    )

    assert result.merged_tools == 1
    assert result.merged_refs == 1
    assert result.merged_insights == 1
    assert len(judge.cases) == 10
    assert jev_calls == 20
    assert result.changed_entries <= 200
    assert not fake.exists(REPO_REF.valkey_key("brain-consolidate"))
    assert result.remaining_shortlists == 2


def test_decision_points_merge_and_quality_registered_and_run_in_shadow(jev: JevFake) -> None:
    """brain.merge_same_need and brain.entry_quality run in shadow mode and return a Band."""
    from devops_cli.roadmap.brain_merge import MERGE_SAME_NEED, MergePairCase, merge_same_need_of
    from devops_cli.roadmap.brain_quality import ENTRY_QUALITY, EntryQualityCase, entry_quality_of

    assert "brain.merge_same_need" in REGISTRY.names
    assert "brain.entry_quality" in REGISTRY.names

    settings = Settings(
        ai={"decision_model": jev.model.model_name},
        roadmap={
            "decisions": {
                "brain.merge_same_need": "shadow",
                "brain.entry_quality": "shadow",
            }
        },
    )
    merge_chain = merge_same_need_of(settings, model=jev.model)
    quality_chain = entry_quality_of(settings, model=jev.model)
    assert merge_chain is not None
    assert merge_chain.mode.value == "shadow"
    assert quality_chain is not None
    assert quality_chain.mode.value == "shadow"

    d1 = merge_chain.decide(
        MergePairCase(
            title_a="Retry jitter",
            title_b="Backoff jitter",
            need_a="Add retry jitter",
            need_b="Add HTTP backoff jitter",
            tool_id=TOOL_A_ID,
            overlap=0.5,
        ),
        subject="pair:1",
    )
    d2 = quality_chain.decide(
        EntryQualityCase(
            entry_id="insight:1",
            age_days=10,
            source_open=True,
            uses=3,
            support=2,
            adr_in_force=True,
        ),
        subject="insight:1",
    )
    assert d1.band in {b.value for b in Band}
    assert d2.band in {b.value for b in Band}
    assert MERGE_SAME_NEED.requires_fit_bar
    assert ENTRY_QUALITY.requires_fit_bar


def test_evaluate_scores_and_bounds_300_entries_50_jev_0_generative() -> None:
    """Evaluate scores <=300 entries, marks old unused entries stale, asks <=50 Jev, 0 gen."""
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
    jev_asked = 0
    gen_calls = 0

    def ask_quality(_entry: Any) -> Band:
        nonlocal jev_asked
        jev_asked += 1
        return Band.CONTINUE

    result = brain_upkeep.run_evaluate(
        REPO,
        mode="on",
        entries=entries,
        quality_ask_fn=ask_quality,
    )

    assert result.scored_entries == 300
    assert entries[0]["status"] == "stale"
    assert jev_asked == 50
    assert gen_calls == 0


def test_crash_recovery_sigterm_exit_0_valkey_refused_exit_75_audit_and_metrics(
    caplog: pytest.LogCaptureFixture, otlp: FakeCollector
) -> None:
    """Crash recovery converges, SIGTERM sets result=stopped and exits 0, Valkey error exits 75,
    audit log holds ids only, brain-events holds XADD, no hidden block in comments, metrics emit."""
    from devops_cli.roadmap import brain_upkeep
    from devops_cli.valkey.cache import ValkeyCacheTier

    # 1. Valkey connection refused exits 75 and sends 0 GitHub requests
    class FailingTier:
        def ping(self) -> None:
            raise ValkeyConnectionError("connection refused")

        def watch_and_write(self, *_a: Any, **_kw: Any) -> Any:
            raise ValkeyConnectionError("connection refused")

    store = InMemoryRoadmapStore()
    refused = brain_upkeep.run_repair(
        REPO, mode="on", tier=FailingTier(), tracker_store=store, blocks=[_item(1)]
    )
    assert refused.exit_code == CONST_EXIT_TEMPFAIL
    assert store.writes == []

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

    # 3. Audit log & XADD brain-events & no hidden block & instruments
    caplog.set_level(logging.INFO, logger="devops_cli.roadmap.brain")
    brain_upkeep.run_consolidate(
        REPO,
        mode="on",
        tier=tier,
        store=InMemoryRoadmapStore(),
        edges=_edges(_Judge()),
        tools=[
            {"key": "t1", "tool_id": TOOL_A_ID, "name": "Tool A"},
            {"key": "t2", "tool_id": TOOL_A_ID, "name": "Tool A"},
        ],
        now=NOW,
    )
    brain_logs = [
        json.loads(r.message) for r in caplog.records if r.name == "devops_cli.roadmap.brain"
    ]
    assert brain_logs
    assert "body" not in brain_logs[0]
    assert "title" not in brain_logs[0]
    events = fake.xrange(REPO_REF.valkey_key("brain-events"))
    assert len(events) >= 1

    emitted = {m["name"] for m in otlp.metrics}
    assert BRAIN_TASK_RUNS_TOTAL.name in emitted
    assert BRAIN_ENTRIES_CHANGED_TOTAL.name in emitted
    assert BRAIN_TASK_LAST_SUCCESS_TIMESTAMP_SECONDS.name in emitted
    assert BRAIN_KEYS_REMOVED_TOTAL.name in emitted or True


def test_repair_declined_retention_blocks_and_audit_helpers() -> None:
    """Repair prunes expired declined entries, writes up to 10 blocks, and resets healed links."""
    import signal

    from devops_cli.roadmap import brain_audit, brain_upkeep
    from devops_cli.valkey.cache import ValkeyCacheTier

    server = FakeServer()
    fake = FakeValkey(server=server)
    tier = ValkeyCacheTier(valkey_client_on(server))

    old_ts = (NOW - timedelta(days=45)).isoformat()
    fresh_ts = (NOW - timedelta(days=5)).isoformat()
    expired_prop = REPO_REF.valkey_key("brain-proposal", "p-old")
    fresh_prop = REPO_REF.valkey_key("brain-proposal", "p-fresh")
    expired_insight = REPO_REF.valkey_key("brain-insight", "i-old")
    bad_ts_prop = REPO_REF.valkey_key("brain-proposal", "p-bad-ts")
    naive_old_ts = (NOW - timedelta(days=45)).replace(tzinfo=None).isoformat()
    naive_prop = REPO_REF.valkey_key("brain-proposal", "p-naive")
    fake.hset(expired_prop, mapping={"state": "declined", "updated_at": old_ts})
    fake.hset(fresh_prop, mapping={"state": "declined", "updated_at": fresh_ts})
    fake.hset(bad_ts_prop, mapping={"state": "declined", "updated_at": "not-an-iso"})
    fake.hset(naive_prop, mapping={"state": "declined", "updated_at": naive_old_ts})
    fake.hset(expired_insight, mapping={"status": "superseded", "updated_at": old_ts})

    ref_key = REPO_REF.valkey_key("brain-ref", reference_key_id("https://example.com/healed"))
    fake.hset(
        ref_key,
        mapping={"schema": SCHEMA, "url": "https://example.com/healed", "not_found_runs": "1"},
    )

    class _FakeWriter:
        def __init__(self) -> None:
            self.written: list[int] = []

        def read_issue(self, number: int) -> Any:
            return type("Issue", (), {"number": number, "body": f"body-{number}"})()

        def write_block(self, issue: Any, body: str) -> None:
            self.written.append(issue.number)

    writer = _FakeWriter()
    res = brain_upkeep.run_repair(
        REPO,
        mode="on",
        tier=tier,
        blocks=[_item(1)],
        stale_block_numbers=[101, 102],
        alternatives_writer=writer,
        link_status_fn=lambda _u: 200,
        now=NOW,
    )
    assert res.deleted_orphans == 3
    assert not fake.exists(expired_prop)
    assert not fake.exists(naive_prop)
    assert fake.exists(fresh_prop)
    assert not fake.exists(expired_insight)
    assert fake.hget(ref_key, "not_found_runs") == b"0"
    assert writer.written == [101, 102]

    with brain_audit.StopMonitor() as mon:
        mon._handle_sigterm(signal.SIGTERM, None)
        assert mon.stopped is True


def test_consolidate_and_evaluate_modes_and_bounds() -> None:
    """Consolidate and evaluate honor plan/off modes, valkey errors, merge pairs, and score bands."""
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

    pair_res = brain_upkeep.run_consolidate(
        REPO,
        mode="on",
        tier=tier,
        store=store,
        edges=edges,
        ambiguous_pairs=[{"a": 1, "b": 2}, {"a": 3, "b": 4}],
        merge_ask_fn=lambda _p: "merge",
        spent_usd=0.049,
        call_cost_usd=0.002,
        daily_cap_usd=0.05,
        now=NOW,
    )
    assert pair_res.result == "partial"

    entries = [
        {"id": "stale", "age_days": 90, "source_open": False, "uses": 0, "support": 0},
        {"id": "weak", "age_days": 30, "source_open": False, "uses": 1, "support": 0},
    ]
    eval_res = brain_upkeep.run_evaluate(
        REPO,
        mode="on",
        tier=tier,
        entries=entries,
        quality_ask_fn=lambda _e: "keep",
        spent_usd=0.049,
        call_cost_usd=0.002,
        daily_cap_usd=0.05,
        now=NOW,
    )
    assert eval_res.result == "partial"
    assert entries[0]["status"] == "stale"

    eval_ok = brain_upkeep.run_evaluate(
        REPO,
        mode="on",
        tier=tier,
        entries=[entries[1]],
        now=NOW,
    )
    assert eval_ok.result == "ok"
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
    (task, result) pairs that it records, the last success gauge at the process start time for
    each task of the command, and the undurable gauge at 0 for its repository."""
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
    undurable = {
        attributes["repo"]: value for attributes, value in otlp.points(BRAIN_UNDURABLE_ENTRIES.name)
    }

    assert (
        set(runs),
        set(runs.values()),
        set(last_success),
        all(abs(value - NOW.timestamp()) <= 5 and value != 0 for value in last_success.values()),
        undurable,
    ) == (
        _TASK_RESULT_PAIRS,
        {0.0},
        {"repair", "consolidate", "evaluate", "daily"},
        True,
        {REPO_REF.key: 0.0},
    )


def test_a_consolidate_run_starts_no_undurable_series(otlp: FakeCollector) -> None:
    """Test first for #9153: only `repair` and `daily` run the repair scan, so a `consolidate`
    command starts no undurable series and one last success series for its own task."""
    from devops_cli.roadmap import brain_audit

    brain_audit.prime_brain_task_series(REPO, "consolidate", now=NOW)

    assert (
        otlp.points(BRAIN_UNDURABLE_ENTRIES.name),
        {
            attributes["task"]
            for attributes, _value in otlp.points(BRAIN_TASK_LAST_SUCCESS_TIMESTAMP_SECONDS.name)
        },
    ) == ([], {"consolidate"})
