"""Tests for running the research judge inside `run_sweep` on new records only (#6569)."""

from __future__ import annotations

import json
import logging
import time
from datetime import date
from typing import TYPE_CHECKING, Any
from urllib.parse import urlencode

import pytest
from fakeredis import FakeServer, FakeValkey
from pydantic_ai.messages import ModelResponse, ToolCallPart
from pydantic_ai.models.function import AgentInfo, FunctionModel
from pydantic_ai.usage import RequestUsage

from devops_cli.ai.rag.indexer import rag_collection_name
from devops_cli.config.settings import AIConfig
from devops_cli.github.rate_limiter import get_github_rate_limiter
from devops_cli.research.judge import JudgeLimits, JudgeVerdict
from devops_cli.research.models import (
    AdvisoryFinding,
    AdvisoryReport,
    AdvisorySummary,
    Component,
    ComponentKind,
    Ecosystem,
    Inventory,
    InventorySummary,
    ReleaseReport,
    RenovateReleaseRow,
    SweepResult,
)
from devops_cli.research.sweep import digest_lines, finding_marker, run_sweep, source_id
from devops_cli.roadmap.intake.intake_model import GatewayIntakeModel
from tests.support.fakes.github import github_json, quota_headers
from tests.support.fakes.roadmap_store import InMemoryRoadmapStore

if TYPE_CHECKING:
    from devops_cli.valkey.cache import ValkeyCacheTier
    from tests.support.fakes.github import GitHubApiFake
    from tests.support.fakes.model import ModelFake

_REPO = "octo/repo"
_PROPOSAL: dict[str, Any] = {
    "type": "type/bug",
    "type_reason": "a pin has an advisory.",
    "priority_facts": [],
    "priority": "P2-Medium",
    "priority_reason": "it is not urgent.",
    "value": "Medium",
    "value_reason": "it removes a defect.",
    "effort": "Low",
    "effort_reason": "one line.",
}


def _component(name: str = "pyyaml", version: str = "5.3") -> Component:
    return Component(
        kind=ComponentKind.PYTHON_PACKAGE,
        ecosystem=Ecosystem.PYPI,
        name=name,
        version=version,
        file="pyproject.toml",
        line=7,
    )


def _finding(
    advisory: str = "GHSA-aaaa-bbbb-cccc",
    *,
    severity: str = "LOW",
    name: str = "pyyaml",
    version: str = "5.3",
    summary: str = "Moderate issue in dependency.",
) -> AdvisoryFinding:
    comp = _component(name=name, version=version)
    return AdvisoryFinding(
        component=comp,
        locations=["pyproject.toml:7"],
        advisory_id=advisory,
        aliases=[],
        severity=severity,
        summary=summary,
        affected_range=">=0 <5.4",
        fixed_version="5.4",
        source="OSV",
    )


def _report(*findings: AdvisoryFinding) -> AdvisoryReport:
    return AdvisoryReport(
        findings=list(findings),
        failures=[],
        summary=AdvisorySummary(
            components=len(findings),
            queried=len(findings),
            with_findings=len(findings),
            findings=len(findings),
            unpinned=0,
            failed=0,
            exploited=0,
            not_covered={},
        ),
    )


def _inventory(*components: Component) -> Inventory:
    items = list(components)
    return Inventory(
        components=items,
        summary=InventorySummary(total=len(items), unknown=0, by_kind={}, by_ecosystem={}),
    )


def _roadmap() -> InMemoryRoadmapStore:
    store = InMemoryRoadmapStore()
    store.seed_file(
        ".github/labels.yml",
        '- name: "scope/deps"\n  color: "DCDCD6"\n  description: "Dependencies"\n',
    )
    return store


def _route_search(github_api: GitHubApiFake, *carried: AdvisoryFinding) -> None:
    get_github_rate_limiter().update_quota(
        "search", remaining=30, limit=30, reset_epoch=time.time() + 60.0
    )
    query = f'"research-finding" in:body is:issue repo:{_REPO}'
    path = f"/search/issues?{urlencode({'q': query, 'per_page': 100, 'page': 1})}"
    items = [
        {
            "number": 40 + i,
            "state": "open",
            "state_reason": None,
            "body": finding_marker(f),
        }
        for i, f in enumerate(carried)
    ]
    github_api.route(
        "GET",
        path,
        github_json(
            {"total_count": len(items), "incomplete_results": False, "items": items},
            headers=quota_headers(29, resource="search", limit=30),
        ),
    )


def _judge_model(
    *,
    verdict: str = "no",
    why: str = "Does not affect our usage.",
    cite_record_id: str | None = None,
    tokens: int = 0,
    counter: list[int] | None = None,
) -> FunctionModel:
    def reply(messages: list[Any], info: AgentInfo) -> ModelResponse:
        if counter is not None:
            counter.append(1)
        last_part = messages[-1].parts[-1]
        prompt_text = str(getattr(last_part, "content", last_part))
        record_id = cite_record_id
        if record_id is None:
            marker = "Evaluate record "
            idx = prompt_text.find(marker)
            if idx != -1:
                rest = prompt_text[idx + len(marker) :]
                record_id = rest.split(":\n", 1)[0]
            else:
                record_id = "unknown"
        kwargs: dict[str, Any] = {}
        if tokens > 0:
            half = tokens // 2
            kwargs["usage"] = RequestUsage(input_tokens=half, output_tokens=tokens - half)
        return ModelResponse(
            parts=[
                ToolCallPart(
                    "final_result",
                    {
                        "affects_us": verdict,
                        "why": why,
                        "severity": "medium",
                        "action": "upgrade package",
                        "evidence_record_ids": [record_id],
                        "evidence_urls": [],
                    },
                )
            ],
            **kwargs,
        )

    return FunctionModel(reply)


def test_rule_runs_before_judge_with_zero_judge_calls(
    github_api: GitHubApiFake,
    model_fake: ModelFake,
    shared_valkey: ValkeyCacheTier,
) -> None:
    """Actionable finding with no issue goes to intake with zero judge model calls."""
    high = _finding("GHSA-high-1", severity="HIGH")
    _route_search(github_api)
    store = _roadmap()
    model_fake.answer(json.dumps(_PROPOSAL))
    judge_calls: list[int] = []

    swept = run_sweep(
        _report(high),
        repo=_REPO,
        store=store,
        model=GatewayIntakeModel(AIConfig(), embedder=model_fake),
        confirm=True,
        judge_model=_judge_model(verdict="yes", counter=judge_calls),
        judge_limits=JudgeLimits(record_limit=10, daily_token_limit=10000),
    )

    assert len(store.issues()) == 1
    assert model_fake.call_count == 1
    assert len(judge_calls) == 0
    assert swept.entries[0].result == SweepResult.FILED


def test_judge_runs_on_new_records_under_limit(
    model_fake: ModelFake,
    shared_valkey: ValkeyCacheTier,
) -> None:
    """N new non-actionable/release records below record_limit produce exactly N judge calls."""
    f1 = _finding("GHSA-low-1", severity="LOW", name="pkg-a")
    f2 = _finding("GHSA-low-2", severity="MEDIUM", name="pkg-b")
    releases = ReleaseReport(
        renovate=[
            RenovateReleaseRow(
                name="httpx",
                current_version="0.27.0",
                new_version="0.28.0",
                release_notes_url="https://example.com/httpx-0.28.0",
                behind=True,
            )
        ]
    )
    store = _roadmap()
    judge_calls: list[int] = []

    swept = run_sweep(
        _report(f1, f2),
        repo=_REPO,
        store=store,
        model=GatewayIntakeModel(AIConfig(), embedder=model_fake),
        confirm=True,
        releases=releases,
        judge_model=_judge_model(verdict="no", counter=judge_calls),
        judge_limits=JudgeLimits(record_limit=10, daily_token_limit=10000),
    )

    assert len(judge_calls) == 3
    assert len(swept.judged) == 3
    assert len(store.issues()) == 0


def test_second_sweep_skips_judged_records_with_prefix_and_30_day_ttl(
    model_fake: ModelFake,
    valkey_server: FakeServer,
    shared_valkey: ValkeyCacheTier,
) -> None:
    """Second sweep on same records makes 0 judge calls; keys use expected prefix and 30d TTL."""
    from devops_cli.config.constants import (
        CONST_RESEARCH_JUDGED_TTL_SECONDS,
        CONST_VALKEY_RESEARCH_PREFIX,
    )
    from devops_cli.valkey.tiered import reset_tiered_mappings

    f1 = _finding("GHSA-low-1", severity="LOW")
    store = _roadmap()
    calls_run1: list[int] = []

    run_sweep(
        _report(f1),
        repo=_REPO,
        store=store,
        model=GatewayIntakeModel(AIConfig(), embedder=model_fake),
        confirm=True,
        judge_model=_judge_model(verdict="no", counter=calls_run1),
        judge_limits=JudgeLimits(record_limit=10, daily_token_limit=10000),
    )
    assert len(calls_run1) == 1

    raw = FakeValkey(server=valkey_server, decode_responses=True)
    keys = list(raw.keys("*"))
    assert keys, "Expected judged record keys written to cache Valkey"
    assert all(k.startswith(f"{CONST_VALKEY_RESEARCH_PREFIX}:") for k in keys)
    judged_keys = [k for k in keys if ":judged:" in k]
    assert len(judged_keys) == 1
    ttl = raw.ttl(judged_keys[0])
    assert CONST_RESEARCH_JUDGED_TTL_SECONDS - 60 <= ttl <= CONST_RESEARCH_JUDGED_TTL_SECONDS

    # Simulate a fresh process (empty in-process memory tier, reading from shared Valkey).
    reset_tiered_mappings()
    calls_run2: list[int] = []
    run_sweep(
        _report(f1),
        repo=_REPO,
        store=store,
        model=GatewayIntakeModel(AIConfig(), embedder=model_fake),
        confirm=True,
        judge_model=_judge_model(verdict="no", counter=calls_run2),
        judge_limits=JudgeLimits(record_limit=10, daily_token_limit=10000),
    )
    assert len(calls_run2) == 0


def test_changed_text_for_known_id_rejudges_record(
    model_fake: ModelFake,
    shared_valkey: ValkeyCacheTier,
) -> None:
    """A known record id whose text changed is judged again."""
    from devops_cli.valkey.tiered import reset_tiered_mappings

    f_v1 = _finding("GHSA-low-1", severity="LOW", summary="Original advisory text.")
    f_v2 = _finding("GHSA-low-1", severity="LOW", summary="Updated advisory text with new detail.")
    store = _roadmap()
    calls1: list[int] = []
    calls2: list[int] = []

    run_sweep(
        _report(f_v1),
        repo=_REPO,
        store=store,
        model=GatewayIntakeModel(AIConfig(), embedder=model_fake),
        confirm=True,
        judge_model=_judge_model(verdict="no", counter=calls1),
        judge_limits=JudgeLimits(record_limit=10, daily_token_limit=10000),
    )
    reset_tiered_mappings()
    run_sweep(
        _report(f_v2),
        repo=_REPO,
        store=store,
        model=GatewayIntakeModel(AIConfig(), embedder=model_fake),
        confirm=True,
        judge_model=_judge_model(verdict="no", counter=calls2),
        judge_limits=JudgeLimits(record_limit=10, daily_token_limit=10000),
    )

    assert len(calls1) == 1
    assert len(calls2) == 1


def test_record_limit_stops_judge_and_reports_unread_count_and_setting(
    model_fake: ModelFake,
    shared_valkey: ValkeyCacheTier,
) -> None:
    """When new records exceed record_limit, digest names unread count and setting name."""
    findings = [_finding(f"GHSA-low-{i}", severity="LOW", name=f"pkg-{i}") for i in range(5)]
    store = _roadmap()
    calls: list[int] = []

    swept = run_sweep(
        _report(*findings),
        repo=_REPO,
        store=store,
        model=GatewayIntakeModel(AIConfig(), embedder=model_fake),
        confirm=True,
        judge_model=_judge_model(verdict="no", counter=calls),
        judge_limits=JudgeLimits(record_limit=2, daily_token_limit=10000),
    )

    lines = digest_lines(swept)
    joined = "\n".join(lines)
    assert len(calls) == 2
    assert swept.judge_unread == 3
    assert "3" in joined
    assert "research.judge.record_limit" in joined


def test_sweep_corpus_reads_records_inventory_and_rag_search() -> None:
    """SweepCorpus implements ReadOnlyCorpus over run records, inventory, and code search."""
    from devops_cli.research.sweep_judge import SweepCorpus, build_judge_records

    f1 = _finding("GHSA-corp-1", severity="LOW", summary="Parser bug in pyyaml loader.")
    records = build_judge_records([f1], releases=None)
    comp = f1.component
    search_hits = [{"file": "src/app.py", "content": "yaml.safe_load", "score": 0.9}]

    corpus = SweepCorpus(
        records=records,
        inventory=_inventory(comp),
        search_fn=lambda query, limit: search_hits[:limit],
    )

    rec_id = source_id(f1)
    assert corpus.record_text(rec_id) is not None
    assert "Parser bug in pyyaml loader." in (corpus.record_text(rec_id) or "")
    assert corpus.record_text("GHSA-corp-1") is not None
    assert corpus.record_text("missing-id") is None
    assert corpus.holds_url("https://osv.dev/vulnerability/GHSA-corp-1") is True
    assert corpus.holds_url("https://example.com/not-in-corpus") is False
    assert len(corpus.stored_texts("Parser bug")) == 1
    assert len(corpus.stored_texts("pyyaml.*loader", regex=True)) == 1
    assert corpus.components() == [comp]
    assert corpus.search("yaml", limit=5) == search_hits


@pytest.mark.usefixtures("keyring_store")
def test_the_default_corpus_search_returns_the_hits_of_the_index(
    qdrant: Any, embedder: Any
) -> None:
    from devops_cli.research.sweep_judge import _default_rag_search
    from tests.support.fakes.qdrant import seed_chunk

    seed_chunk(qdrant, embedder, "yaml.safe_load(data)", file_path="src/app.py")

    hits = _default_rag_search("yaml.safe_load(data)", limit=3)

    assert [(hit["file"], hit["content"]) for hit in hits] == [
        ("src/app.py", "yaml.safe_load(data)")
    ]


@pytest.mark.usefixtures("keyring_store")
def test_the_default_corpus_search_reads_a_store_that_is_down_as_no_hit(
    qdrant: Any, embedder: Any, caplog: pytest.LogCaptureFixture
) -> None:
    """The judge may answer "unknown", so a store that is down is no hit and no failure. The
    search sends no embedding request."""
    from devops_cli.research.sweep_judge import _default_rag_search

    qdrant.refusing = True

    with caplog.at_level(logging.DEBUG, logger="devops_cli.research.sweep_judge"):
        hits = _default_rag_search("yaml.safe_load")

    assert (hits, embedder.calls, caplog.records) == ([], [], [])


@pytest.mark.usefixtures("keyring_store")
@pytest.mark.parametrize("failure", ["failed-search", "missing-index"])
def test_the_default_corpus_search_warns_when_the_search_fails_and_reads_no_hit(
    qdrant: Any, embedder: Any, caplog: pytest.LogCaptureFixture, failure: str
) -> None:
    """A failed search and a missing index are logged at warning level, so the operator sees that
    the judge works without the index. The search still returns no hit (#9636)."""
    from devops_cli.research.sweep_judge import _default_rag_search

    if failure == "failed-search":
        qdrant.ensure_collection(rag_collection_name(), embedder.dimension)
        qdrant.fail_operation("search_points")

    with caplog.at_level(logging.DEBUG, logger="devops_cli.research.sweep_judge"):
        hits = _default_rag_search("yaml.safe_load")

    assert hits == []
    assert [
        (record.levelno, "Sweep corpus RAG search unavailable" in record.getMessage())
        for record in caplog.records
        if record.name == "devops_cli.research.sweep_judge"
    ] == [(logging.WARNING, True)]


def test_citation_check_accepts_valid_yes_finding_and_digest_has_record_verdict_reason_issue(
    github_api: GitHubApiFake,
    model_fake: ModelFake,
    shared_valkey: ValkeyCacheTier,
) -> None:
    """Valid cited yes finding files once through intake and appears in digest with issue number."""
    f1 = _finding("GHSA-yes-1", severity="LOW")
    _route_search(github_api)
    store = _roadmap()
    model_fake.answer(json.dumps(_PROPOSAL))

    swept = run_sweep(
        _report(f1),
        repo=_REPO,
        store=store,
        model=GatewayIntakeModel(AIConfig(), embedder=model_fake),
        confirm=True,
        judge_model=_judge_model(verdict="yes", why="Directly calls vulnerable loader"),
        judge_limits=JudgeLimits(record_limit=10, daily_token_limit=10000),
    )

    assert len(store.issues()) == 1
    issue_num = store.issues()[0].number
    assert len(swept.judged) == 1
    assert swept.judged[0].verdict == JudgeVerdict.yes
    assert swept.judged[0].issue == issue_num
    lines = digest_lines(swept)
    judge_lines = [line for line in lines if source_id(f1) in line]
    assert len(judge_lines) == 1
    assert "yes" in judge_lines[0]
    assert "Directly calls vulnerable loader" in judge_lines[0]
    assert f"#{issue_num}" in judge_lines[0]


def test_citation_check_drops_unknown_citation_and_counts_drop(
    model_fake: ModelFake,
    shared_valkey: ValkeyCacheTier,
) -> None:
    """Judged yes finding citing an id outside corpus files no issue and increments judge_dropped."""
    f1 = _finding("GHSA-bad-cite", severity="LOW")
    store = _roadmap()

    swept = run_sweep(
        _report(f1),
        repo=_REPO,
        store=store,
        model=GatewayIntakeModel(AIConfig(), embedder=model_fake),
        confirm=True,
        judge_model=_judge_model(verdict="yes", cite_record_id="nonexistent-record-id"),
        judge_limits=JudgeLimits(record_limit=10, daily_token_limit=10000),
    )

    assert len(store.issues()) == 0
    assert model_fake.call_count == 0
    assert swept.judge_dropped == 1


def test_daily_token_limit_persists_across_two_runs_same_day(
    model_fake: ModelFake,
    shared_valkey: ValkeyCacheTier,
) -> None:
    """Second sweep on the same UTC day includes tokens spent by the first sweep in Valkey."""
    from devops_cli.valkey.tiered import reset_tiered_mappings

    day = date(2026, 12, 11)
    f1 = _finding("GHSA-tok-1", severity="LOW", name="pkg-1")
    f2 = _finding("GHSA-tok-2", severity="LOW", name="pkg-2")
    f3 = _finding("GHSA-tok-3", severity="LOW", name="pkg-3")
    store = _roadmap()
    calls1: list[int] = []
    calls2: list[int] = []

    # First sweep spends 60 tokens (below 100 daily limit).
    run_sweep(
        _report(f1),
        repo=_REPO,
        store=store,
        model=GatewayIntakeModel(AIConfig(), embedder=model_fake),
        confirm=True,
        judge_model=_judge_model(verdict="no", tokens=60, counter=calls1),
        judge_limits=JudgeLimits(record_limit=10, daily_token_limit=100),
        today=day,
    )
    assert len(calls1) == 1

    # Fresh process on same day: starts at 60 tokens -> judges f2 (+60 = 120 >= 100) -> stops before f3.
    reset_tiered_mappings()
    swept2 = run_sweep(
        _report(f2, f3),
        repo=_REPO,
        store=store,
        model=GatewayIntakeModel(AIConfig(), embedder=model_fake),
        confirm=True,
        judge_model=_judge_model(verdict="no", tokens=60, counter=calls2),
        judge_limits=JudgeLimits(record_limit=10, daily_token_limit=100),
        today=day,
    )
    assert len(calls2) == 1
    assert swept2.judge_unread == 1
    assert "research.judge.daily_token_limit" in "\n".join(digest_lines(swept2))


def test_cache_valkey_down_finishes_bounded_by_record_limit(
    model_fake: ModelFake,
    valkey_server: FakeServer,
    shared_valkey: ValkeyCacheTier,
) -> None:
    """With cache Valkey down, sweep finishes with no error and judges at most record_limit."""
    valkey_server.connected = False
    findings = [_finding(f"GHSA-down-{i}", severity="LOW", name=f"pkg-{i}") for i in range(4)]
    store = _roadmap()
    calls: list[int] = []

    swept = run_sweep(
        _report(*findings),
        repo=_REPO,
        store=store,
        model=GatewayIntakeModel(AIConfig(), embedder=model_fake),
        confirm=True,
        judge_model=_judge_model(verdict="no", counter=calls),
        judge_limits=JudgeLimits(record_limit=2, daily_token_limit=10000),
    )

    assert len(calls) == 2
    assert swept.judge_unread == 2


def test_shared_candidate_limit_defers_judged_yes_and_leaves_it_uncached(
    github_api: GitHubApiFake,
    model_fake: ModelFake,
    shared_valkey: ValkeyCacheTier,
) -> None:
    """Deferred judged yes finding is counted in deferred and NOT stored as judged."""
    from devops_cli.valkey.tiered import reset_tiered_mappings

    h1 = _finding("GHSA-high-1", severity="HIGH", name="pkg-h1")
    h2 = _finding("GHSA-high-2", severity="HIGH", name="pkg-h2")
    low = _finding("GHSA-low-yes", severity="LOW", name="pkg-low")
    _route_search(github_api)
    store = _roadmap()
    for _ in range(3):
        model_fake.answer(json.dumps(_PROPOSAL))

    calls1: list[int] = []
    swept1 = run_sweep(
        _report(h1, h2, low),
        repo=_REPO,
        store=store,
        model=GatewayIntakeModel(AIConfig(), embedder=model_fake),
        confirm=True,
        max_candidates=2,
        judge_model=_judge_model(verdict="yes", why="Affects us", counter=calls1),
        judge_limits=JudgeLimits(record_limit=10, daily_token_limit=10000),
    )

    assert len(store.issues()) == 2
    assert len(calls1) == 1
    assert swept1.deferred == 1
    assert swept1.judged[0].deferred is True
    assert swept1.judged[0].issue is None

    # Next sweep: h1 and h2 are now carried, so low is judged again and filed!
    reset_tiered_mappings()
    _route_search(github_api, h1, h2)
    calls2: list[int] = []
    swept2 = run_sweep(
        _report(h1, h2, low),
        repo=_REPO,
        store=store,
        model=GatewayIntakeModel(AIConfig(), embedder=model_fake),
        confirm=True,
        max_candidates=2,
        judge_model=_judge_model(verdict="yes", why="Affects us", counter=calls2),
        judge_limits=JudgeLimits(record_limit=10, daily_token_limit=10000),
    )

    assert len(calls2) == 1
    assert len(store.issues()) == 3
    assert swept2.judged[0].issue == store.issues()[2].number
    assert swept2.judged[0].deferred is False


def test_eol_release_record_and_planned_digest_branches(
    github_api: GitHubApiFake,
    model_fake: ModelFake,
    shared_valkey: ValkeyCacheTier,
) -> None:
    """Cover EOL release records, invalid regex in corpus, planned/dropped/deferred digest lines."""
    from devops_cli.research.models import EndOfLifeRow, JudgedSweepEntry, SweepReport
    from devops_cli.research.sweep_judge import SweepCorpus, build_judge_records

    f1 = _finding("GHSA-eol-extra", severity="LOW")
    releases = ReleaseReport(
        renovate=[
            RenovateReleaseRow(name="up-to-date", current_version="1.0", behind=False),
            RenovateReleaseRow(
                name="httpx", current_version="0.27.0", new_version="0.28.0", behind=True
            ),
        ],
        eol=[
            EndOfLifeRow(
                name="python",
                version="3.9",
                product="python",
                eol_from="2025-10-01",
                is_eol=True,
                status="eol",
            ),
            EndOfLifeRow(
                name="python", version="3.15", product="python", is_eol=False, status="ok"
            ),
        ],
    )
    records = build_judge_records([f1, f1], releases)
    ids = [r.id for r in records]
    assert "release:eol:python@3.9" in ids
    assert "release:renovate:httpx@0.27.0->0.28.0" in ids
    assert all("3.15" not in rid for rid in ids)

    corpus = SweepCorpus(records=records, findings=[f1], search_fn=lambda q, limit: [])
    assert corpus.components() == [f1.component]
    assert corpus.stored_texts("[invalid-regex", regex=True) == []

    report = SweepReport(
        judged=[
            JudgedSweepEntry(record_id="r1", verdict="yes", reason="planned", issue=None),
            JudgedSweepEntry(record_id="r2", verdict="yes", reason="dropped", dropped=True),
            JudgedSweepEntry(record_id="r3", verdict="yes", reason="deferred", deferred=True),
        ]
    )
    rendered = "\n".join(digest_lines(report))
    assert "would file with --confirm" in rendered
    assert "citation check failed" in rendered
    assert "deferred by candidate limit" in rendered
