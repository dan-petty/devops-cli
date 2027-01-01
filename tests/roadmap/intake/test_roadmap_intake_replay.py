"""An intake plan in three steps (#10265): the reads, the model calls with no roadmap, and the plan
with the kept answers. It equals the plan that `plan_intake` makes in one step."""

from __future__ import annotations

import json
from collections.abc import Sequence
from pathlib import Path
from typing import Any

import pytest
from pydantic import TypeAdapter

from devops_cli.exceptions.roadmap import PhaseOutputError
from devops_cli.roadmap.intake.intake import NewCandidate, Outcome, plan_intake
from devops_cli.roadmap.intake.intake_model import (
    ModelProposal,
    ProposalRequest,
    UnusableProposalError,
    publish_fallback_count,
)
from devops_cli.roadmap.intake.intake_replay import (
    IntakeAnswers,
    IntakeSnapshot,
    ask_model,
    replayed_plan,
)
from devops_cli.roadmap.stores.store import ItemField
from tests.support.fakes.roadmap_store import InMemoryRoadmapStore

REPO = "example/roadmap"
_NEW = NewCandidate(title="feat(store): keep the storage name", body="The storage has no name.")
_REPLY: dict[str, Any] = {
    "type": "type/feature",
    "type_reason": "it adds a capability.",
    "priority": "P2-Medium",
    "priority_reason": "useful, not urgent.",
    "value": "Medium",
    "value_reason": "it helps maintainers.",
    "effort": "Low",
    "effort_reason": "one module.",
}


def _answers(*places: int) -> IntakeAnswers:
    return IntakeAnswers(places=list(places), proposal=ModelProposal(**_REPLY))


class _Model:
    """Vectors by the words that a text shares with the candidate, and one reply for each call."""

    def __init__(self, reply: dict[str, Any] | Exception) -> None:
        self._reply = reply
        self.requests: list[str] = []

    def embed(self, texts: Sequence[str]) -> list[list[float]]:
        words = set(texts[-1].split())
        return [[float(len(words & set(text.split()))), 3.0] for text in texts]

    def propose(self, request: ProposalRequest) -> ModelProposal:
        self.requests.append(str(request))
        if isinstance(self._reply, Exception):
            raise self._reply
        publish_fallback_count(0)
        return ModelProposal(**self._reply)


@pytest.fixture
def store() -> InMemoryRoadmapStore:
    roadmap = InMemoryRoadmapStore(repo=REPO, is_private=True)
    roadmap.seed_file(".github/labels.yml", Path(".github/labels.yml").read_text(encoding="utf-8"))
    for title, body in (
        ("feat(store): name the storage", "The storage has no name today."),
        ("docs: fix a link", "A link is dead."),
        ("fix(store): the storage loses its name", "It has no name."),
    ):
        roadmap.seed_issue(title, body=body, fields={ItemField.PRIORITY: "P2-Medium"})
    return roadmap


@pytest.mark.parametrize(
    "reply",
    [
        pytest.param(_REPLY, id="placed"),
        pytest.param(
            _REPLY
            | {
                "shared_change": "Give the storage a name.",
                "duplicate_of": 1,
                "duplicate_reason": "both ask for the name.",
            },
            id="possible-duplicate",
        ),
        pytest.param(UnusableProposalError("the reply is no JSON"), id="unusable"),
    ],
)
def test_the_plan_from_the_kept_answers_is_the_plan_of_one_step(
    store: InMemoryRoadmapStore, reply: dict[str, Any] | Exception
) -> None:
    """The snapshot and the answers go through JSON, as between the phases of the refine unit. The
    model gets the same request, and the last step asks no model."""
    direct, asked = _Model(reply), _Model(reply)
    expected = plan_intake(store, repo=REPO, model=direct, new=_NEW)

    snapshot = IntakeSnapshot()
    snapshot.read(store, _NEW, repo=REPO)
    snapshots = TypeAdapter(IntakeSnapshot)
    snapshot = snapshots.validate_json(snapshots.dump_json(snapshot))
    answers, placed = ask_model(snapshot, _NEW, repo=REPO, model=asked)
    kept = TypeAdapter(IntakeAnswers)
    answers = kept.validate_json(kept.dump_json(answers))
    plan = replayed_plan(store, snapshot, _NEW, answers, repo=REPO)

    assert sorted(answers.places) == [0, 1, 2]
    assert plan.decisions == expected.decisions
    assert asked.requests == direct.requests
    assert placed is all(each.outcome is Outcome.PLACE for each in expected.decisions)


@pytest.mark.parametrize(
    "answers",
    [
        pytest.param(IntakeAnswers(), id="no-places"),
        pytest.param(IntakeAnswers(places=[0, 1, 2]), id="no-proposal"),
        pytest.param(_answers(0, 1, -3), id="place-below-the-range"),
        pytest.param(_answers(0, 1, 10**9), id="place-above-the-range"),
        pytest.param(_answers(0, 0, 1), id="two-equal-places"),
    ],
)
def test_a_plan_with_no_answer_of_the_model_is_refused(
    store: InMemoryRoadmapStore, answers: IntakeAnswers
) -> None:
    snapshot = IntakeSnapshot()
    snapshot.read(store, _NEW, repo=REPO)

    with pytest.raises(PhaseOutputError, match="no intake reply"):
        replayed_plan(store, snapshot, _NEW, answers, repo=REPO)


def test_a_candidate_with_a_secret_reads_nothing_and_asks_no_model(
    store: InMemoryRoadmapStore,
) -> None:
    secret = NewCandidate(title="feat: a key", body="key: ghp_" + "a1B2" * 9)
    snapshot, model = IntakeSnapshot(), _Model(_REPLY)
    snapshot.read(store, secret, repo=REPO)

    answers, placed = ask_model(snapshot, secret, repo=REPO, model=model)

    assert (snapshot.listed, model.requests, placed) == ([], [], False)
    assert json.loads(TypeAdapter(IntakeAnswers).dump_json(answers))["proposal"] is None
