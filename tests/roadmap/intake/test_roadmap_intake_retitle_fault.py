"""Tests for intake rewriting titles of candidates and placed items with title-rule
`retitle.fault` marks, while leaving body-only faults and clean items untouched (#5507)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from devops_cli.config.constants import CONST_ROADMAP_LABELS_PATH
from devops_cli.roadmap.intake.intake import apply_intake, plan_intake
from devops_cli.roadmap.intake.intake_model import ModelProposal, ProposalRequest
from devops_cli.roadmap.stores.store import ItemField, RetitleRecordKey, item_of
from devops_cli.telemetry.instruments import (
    ROADMAP_RETITLE_FIX_LAG_SECONDS,
    ROADMAP_RETITLE_FIXES_TOTAL,
)
from tests.support.fakes.otlp import FakeCollector
from tests.support.fakes.roadmap_store import InMemoryRoadmapStore
from tests.support.paths import REPO_ROOT

REPO = "example/roadmap"
NOW = datetime(2026, 12, 5, 12, 0, tzinfo=UTC)


class _StubIntakeModel:
    def __init__(self, summary: str) -> None:
        self._summary = summary

    def embed(self, texts: list[str]) -> list[list[float]]:
        return [[1.0, 0.0] for _ in texts]

    def propose(self, _request: ProposalRequest) -> ModelProposal:
        return ModelProposal(
            shared_change="",
            duplicate_of=None,
            duplicate_reason="unique",
            related_to=None,
            related_reason="",
            type="type/bug",
            type_reason="bug report",
            priority="P2-Medium",
            priority_reason="normal",
            value="Medium",
            value_reason="normal",
            effort="Low",
            effort_reason="small",
            title_summary=self._summary,
        )


def test_intake_rewrites_title_faults_only_and_emits_fix_metrics(otlp: FakeCollector) -> None:
    """Candidate and placed item with title-rule `retitle.fault` get new valid titles; body-fault
    and clean items keep their titles; fixes counter and lag histogram record fixes (#5507)."""
    store = InMemoryRoadmapStore(repo=REPO)
    store.seed_file(
        CONST_ROADMAP_LABELS_PATH,
        (REPO_ROOT / CONST_ROADMAP_LABELS_PATH).read_text(encoding="utf-8"),
    )
    edited_at = NOW - timedelta(hours=1)

    cand_title_fault = store.seed_issue(
        "security(ssh): " + "excessively verbose summary exceeding the sixty character limit",
        body="### Problem Description\n\nNeeds key fix.",
        updated_at=edited_at,
    )
    cand_issue = store.issue(cand_title_fault)
    assert cand_issue is not None
    store.set_marks(item_of(cand_issue), {RetitleRecordKey.FAULT: "unlisted_type,title_length"})

    placed_title_fault = store.seed_issue(
        "fix(roadmap): " + "another overly long summary exceeding sixty characters easily",
        body="### Problem Description\n\nPlaced.",
        fields={ItemField.PRIORITY: "P2-Medium"},
        updated_at=edited_at,
    )
    p_item = store.item(placed_title_fault)
    assert p_item is not None
    store.set_marks(p_item, {RetitleRecordKey.FAULT: "title_length"})

    body_fault_title = "fix(roadmap): keep valid short title"
    body_fault_num = store.seed_issue(
        body_fault_title,
        body="Incomplete body",
        updated_at=edited_at,
    )
    b_issue = store.issue(body_fault_num)
    assert b_issue is not None
    store.set_marks(
        item_of(b_issue), {RetitleRecordKey.FAULT: "missing_section:Problem Description"}
    )

    clean_title = "feat(roadmap): keep untouched clean title"
    clean_num = store.seed_issue(clean_title, body="Clean body", updated_at=edited_at)

    model = _StubIntakeModel("shorten title cleanly")
    plan = plan_intake(store, repo=REPO, model=model, now=NOW)
    apply_intake(store, plan, repo=REPO)

    cand_after = store.item(cand_title_fault)
    placed_after = store.item(placed_title_fault)
    body_after = store.item(body_fault_num)
    clean_after = store.item(clean_num)
    assert cand_after
    assert placed_after
    assert body_after
    assert clean_after
    assert cand_after.title == "fix(security): shorten title cleanly"
    assert placed_after.title == "fix(roadmap): shorten title cleanly"
    assert cand_after.job_record.get(RetitleRecordKey.FAULT) is None
    assert placed_after.job_record.get(RetitleRecordKey.FAULT) is None
    assert body_after.title == body_fault_title
    assert clean_after.title == clean_title
    assert (
        sum(
            val
            for attrs, val in otlp.points(ROADMAP_RETITLE_FIXES_TOTAL.name)
            if attrs == {"repo": REPO}
        )
        == 2
    )
    assert any(m["name"] == ROADMAP_RETITLE_FIX_LAG_SECONDS.name for m in otlp.metrics)
