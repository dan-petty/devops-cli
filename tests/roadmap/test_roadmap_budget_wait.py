"""Spent gateway budget stops refine and implement without blocking items (#3066)."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest

from devops_cli.ai.client.models import AIKeySpendLimitError
from devops_cli.config.constants import CONST_ROADMAP_STATUS_BLOCKED
from devops_cli.k8s.cluster_job_api import ClusterJob, JobState, PodEnd
from devops_cli.lang import ERRORS
from devops_cli.roadmap.implement.implement_submit import _report
from devops_cli.roadmap.planned import PlannedChanges
from devops_cli.roadmap.refine.refine import RefineWriter, plan_refine
from devops_cli.roadmap.stores.store import (
    ImplementRecordKey,
    ItemField,
    RefineRecordKey,
)
from tests.support.fakes.roadmap_store import InMemoryRoadmapStore

pytestmark = pytest.mark.usefixtures("keyring_store")

REPO = "example/roadmap"
NOW = datetime(2026, 12, 5, 12, 0, tzinfo=UTC)


def test_refine_round_on_budget_exceeded_keeps_tries_and_status(
    git_repo: Path, store: InMemoryRoadmapStore, monkeypatch: pytest.MonkeyPatch
) -> None:
    num = store.seed_issue(
        "feat(cli): blocked by nothing",
        body="## Problem\nTest item.",
        fields={
            ItemField.STATUS: "New",
            ItemField.PRIORITY: "P2-Medium",
            ItemField.VALUE: "Medium",
            ItemField.EFFORT: "Medium",
        },
    )
    item = store.item(num)
    assert item is not None
    store.set_marks(item, {RefineRecordKey.TRIES: "1"})

    def _raise_budget(*_: Any, **__: Any) -> Any:
        raise AIKeySpendLimitError(ERRORS.ai.gateway_budget_spend_limit, status=422)

    monkeypatch.setattr("devops_cli.roadmap.refine.refine.refine_one_item", _raise_budget)
    writer = RefineWriter(store, repo=REPO)
    with pytest.raises(AIKeySpendLimitError) as caught:
        plan_refine(store, repo=REPO, source=git_repo, model=object(), writer=writer)
    assert str(caught.value) == ERRORS.ai.gateway_budget_spend_limit

    after = store.item(num)
    assert after is not None
    assert after.status == "New"
    assert after.job_record.get(RefineRecordKey.TRIES) == "1"


def test_runner_job_budget_exceeded_writes_no_stop_and_keeps_other_job(
    store: InMemoryRoadmapStore,
) -> None:
    budget_num = store.seed_issue(
        "feat(cli): first job hits budget",
        fields={
            ItemField.STATUS: "In Progress",
            ItemField.PRIORITY: "P2-Medium",
            ItemField.VALUE: "Medium",
            ItemField.EFFORT: "Medium",
        },
    )
    running_num = store.seed_issue(
        "feat(cli): second job keeps running",
        fields={
            ItemField.STATUS: "In Progress",
            ItemField.PRIORITY: "P2-Medium",
            ItemField.VALUE: "Medium",
            ItemField.EFFORT: "Medium",
        },
    )
    b_item = store.item(budget_num)
    r_item = store.item(running_num)
    assert b_item is not None
    assert r_item is not None
    store.set_marks(b_item, {ImplementRecordKey.JOB: f"impl-{budget_num}"})
    store.set_marks(r_item, {ImplementRecordKey.JOB: f"impl-{running_num}"})
    b_fresh = store.item(budget_num)
    assert b_fresh is not None

    class _JobsStub:
        def log_tail(self, name: str, lines: int, *, workflow: bool = False) -> str:
            _ = lines, workflow
            if name == f"impl-{budget_num}":
                return f"Runner stopped: {ERRORS.ai.gateway_budget_spend_limit}\n"
            return ""

        def pod_end(self, name: str, *, workflow: bool = False) -> PodEnd:
            _ = name, workflow
            return PodEnd(exit_status=1)

    ended = ClusterJob(name=f"impl-{budget_num}", state=JobState.FAILED)
    _report(
        store,
        _JobsStub(),  # type: ignore[arg-type]
        REPO,
        b_fresh,
        f"impl-{budget_num}",
        ended,
        PlannedChanges(default="main", active=(), archived=()),
    )

    b_after = store.item(budget_num)
    r_after = store.item(running_num)
    assert b_after is not None
    assert r_after is not None
    assert b_after.job_record.get(ImplementRecordKey.STOPPED) is None
    assert b_after.status != CONST_ROADMAP_STATUS_BLOCKED
    assert r_after.status == "In Progress"
    assert r_after.job_record.get(ImplementRecordKey.JOB) == f"impl-{running_num}"
    assert r_after.job_record.get(ImplementRecordKey.JOB_STATE) is None


def test_model_budget_doc_exists_and_names_tags_local_price_and_rename() -> None:
    doc = Path("docs/roadmap/model-budget.md").read_text(encoding="utf-8")
    workflow = Path("docs/ROADMAP_WORKFLOW.md").read_text(encoding="utf-8")

    assert "devops-cli" in doc
    assert "RepoRef" in doc
    assert "key" in doc
    assert "max_budget" in doc
    assert "budget_duration: 1d" in doc
    assert "cost_per_second" in doc
    assert "rename" in doc.lower() or "owner" in doc.lower()
    assert "roadmap/model-budget.md" in workflow
