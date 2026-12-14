"""A placement of a P0 or a P1 item is an urgent placement: the Service wakes the alternatives
check for it (#9817).
"""

from __future__ import annotations

from pathlib import Path

import pytest

from devops_cli.roadmap.intake.intake_model import ModelPriorityFact, ModelProposal
from tests.support.fakes.roadmap_store import InMemoryRoadmapStore
from tests.support.roadmap_run import (
    NOW,
    PLANNED,
    REPO,
    REPO_DIR,
    Clock,
    IntakeModel,
    run_intake_adapter,
)


def placed_priority(store: InMemoryRoadmapStore) -> str | None:
    item = store.item(1)
    return None if item is None else item.priority


def _proposal(priority: str) -> ModelProposal:
    facts: list[ModelPriorityFact] = []
    if priority == "P0-Critical":
        facts = [ModelPriorityFact(criterion="ci_fails", quote="candidate")]
    elif priority == "P1-High":
        facts = [ModelPriorityFact(criterion="retries", quote="candidate")]
    return ModelProposal(
        type="type/feature",
        type_reason="feature.",
        priority_facts=facts,
        priority=priority,
        priority_reason="reason.",
        value="High",
        value_reason="high.",
        effort="Low",
        effort_reason="low.",
    )


@pytest.mark.parametrize(
    ("priority", "urgent"),
    [
        ("P0-Critical", True),
        ("P1-High", True),
        ("P2-Medium", False),
        ("P3-Low", False),
    ],
)
def test_a_placement_is_urgent_for_a_p0_or_a_p1_item(
    tmp_path: Path, priority: str, urgent: bool
) -> None:
    store = InMemoryRoadmapStore(clock=Clock())
    store.seed_file(".github/labels.yml", Path(".github/labels.yml").read_text(encoding="utf-8"))
    store.seed_milestone(PLANNED)
    store.seed_issue("candidate")
    repo_dir = tmp_path / REPO_DIR
    repo_dir.mkdir(parents=True)

    outcome = run_intake_adapter(
        store=store,
        repo=REPO,
        repo_dir=repo_dir,
        now=NOW,
        model=IntakeModel(proposals={"candidate": _proposal(priority)}),
    )

    assert (placed_priority(store), outcome.placed_urgent) == (priority, urgent)
