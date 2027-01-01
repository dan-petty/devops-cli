"""Jev decides the proposal fields of intake (#4298): one System One request gives the type, the
priority, the Value, the Effort and the duplicate flags of a candidate, and any failure of Jev
leaves the call to the triage model."""

from __future__ import annotations

from typing import TYPE_CHECKING

import httpx2
import pytest

from devops_cli.config.settings import load_settings
from devops_cli.exceptions.roadmap import RoadmapIntakeFallbackCountError
from devops_cli.roadmap.intake.intake import Outcome
from devops_cli.roadmap.intake.intake_jev import JevIntakeModel
from devops_cli.roadmap.intake.intake_model import (
    GatewayIntakeModel,
    ModelProposal,
    ProposalRequest,
    UnusableProposalError,
    build_intake_model,
)
from devops_cli.roadmap.intake.intake_proposal import load_intake_cuts
from devops_cli.roadmap.intake.intake_requests import SpendMeter
from tests.support.roadmap_intake import DEFAULT_PROPOSAL, FakeModel, Roadmap

if TYPE_CHECKING:
    from collections.abc import Callable, Sequence
    from typing import Any

    from tests.support.fakes.jev import JevFake

# Level 2 of the three levels is High; level 0 is Low.
HIGH, LOW = 2, 0
_DUP_THRESHOLD = load_intake_cuts().duplicate_threshold


def _model(jev: JevFake, base: FakeModel | None = None) -> JevIntakeModel:
    return JevIntakeModel(base or FakeModel(topics=("embeddings",)), jev.model)


class _SilentModel:
    """An intake model that answers a proposal and publishes no fallback count."""

    def __init__(self, base: FakeModel) -> None:
        self._base = base

    def embed(self, texts: Sequence[str]) -> list[list[float]]:
        return self._base.embed(texts)

    def propose(self, _request: ProposalRequest) -> ModelProposal:
        return ModelProposal.model_validate(DEFAULT_PROPOSAL)


def test_jev_gives_the_fields_of_a_proposal_and_the_triage_model_is_not_asked(
    roadmap: Roadmap, jev: JevFake
) -> None:
    jev.picks = {"type": "type/bug", "value": HIGH, "effort": LOW}
    roadmap.issue("Cache embeddings")
    base = FakeModel()

    (decision,) = roadmap.plan(_model(jev, base)).decisions

    assert (decision.outcome, decision.shown, base.requests) == (
        Outcome.PLACE,
        ("type/bug", "P2-Medium", "High", "Low"),
        [],
    )
    assert jev.asked == [["type", "value", "effort"]]


def test_jev_is_not_asked_for_a_type_when_the_title_gives_one(
    roadmap: Roadmap, jev: JevFake
) -> None:
    roadmap.issue("fix(ci): the cache key ignores the lock file")

    roadmap.plan(_model(jev))

    assert jev.asked == [["value", "effort"]]


def test_jev_asks_one_noul_question_for_each_nearest_item(roadmap: Roadmap, jev: JevFake) -> None:
    first = roadmap.issue("Cache embeddings")
    roadmap.issue("Keep embeddings cached")

    roadmap.plan(_model(jev))

    assert jev.asked[-1] == [
        "type",
        "value",
        "effort",
        f"duplicates.{first}",
    ]


def test_a_neighbour_that_jev_is_sure_of_is_flagged_and_the_candidate_is_still_placed(
    roadmap: Roadmap, jev: JevFake
) -> None:
    first = roadmap.issue("Cache embeddings")
    second = roadmap.issue("Keep embeddings cached")
    jev.picks = {f"duplicates.{first}": _DUP_THRESHOLD}

    first_decision, second_decision = roadmap.plan(_model(jev)).decisions

    assert (
        first_decision.possible_duplicate,
        second_decision.possible_duplicate,
        second_decision.outcome,
        roadmap.store.closures(second),
    ) == (None, first, Outcome.PLACE, [])


def test_a_neighbour_below_the_threshold_is_not_flagged(roadmap: Roadmap, jev: JevFake) -> None:
    first = roadmap.issue("Cache embeddings")
    roadmap.issue("Keep embeddings cached")
    jev.picks = {f"duplicates.{first}": _DUP_THRESHOLD - 0.05}

    decisions = roadmap.plan(_model(jev)).decisions

    assert [decision.possible_duplicate for decision in decisions] == [None, None]


def test_a_reply_of_jev_that_fails_leaves_the_proposal_to_the_triage_model(
    roadmap: Roadmap, jev: JevFake
) -> None:
    jev.fail(503)
    roadmap.issue("Cache embeddings")
    base = FakeModel(proposals={"Cache embeddings": {"priority": "P3-Low", "value": "Low"}})

    (decision,) = roadmap.plan(_model(jev, base)).decisions

    assert (decision.outcome, decision.shown, len(base.requests)) == (
        Outcome.PLACE,
        ("type/feature", "P3-Low", "Low", "Low"),
        1,
    )


def test_a_gateway_that_cannot_be_reached_leaves_the_proposal_to_the_triage_model(
    roadmap: Roadmap, jev: JevFake
) -> None:
    jev.unreachable(httpx2.ConnectError("no route"))
    roadmap.issue("Cache embeddings")
    base = FakeModel()

    roadmap.plan(_model(jev, base))

    assert len(base.requests) == 1


def test_a_low_confidence_leaves_the_proposal_to_the_triage_model(
    roadmap: Roadmap, jev: JevFake
) -> None:
    jev.confidence = 0.4
    roadmap.issue("Cache embeddings")
    base = FakeModel()

    roadmap.plan(_model(jev, base))

    assert len(base.requests) == 1


def test_an_evaluation_model_without_a_fallback_skips_the_candidate_that_jev_cannot_decide(
    roadmap: Roadmap, jev: JevFake
) -> None:
    jev.fail(503)
    roadmap.issue("Cache embeddings")
    model = JevIntakeModel(FakeModel(), jev.model, fall_back=False)

    (decision,) = roadmap.plan(model).decisions

    assert decision.outcome is Outcome.SKIP


def test_a_request_that_jev_cannot_decide_without_a_fallback_raises_unusable_proposal(
    jev: JevFake,
) -> None:
    jev.fail(503)
    model = JevIntakeModel(FakeModel(), jev.model, fall_back=False)
    request = ProposalRequest(title="Cache embeddings", body="", shortlist=(), types=("type/bug",))

    with pytest.raises(UnusableProposalError) as raised:
        model.propose(request)

    assert "503" in str(raised.value)


def test_the_setting_off_builds_the_triage_model_and_shadow_builds_shadow_model(
    config: Callable[..., Any], keyring_store: Any
) -> None:
    from devops_cli.roadmap.intake.intake_jev_shadow import ShadowIntakeModel

    config()
    off = build_intake_model()
    config(roadmap={"decisions": {"intake.proposal": "shadow"}})
    shadow = build_intake_model()

    assert (type(off), type(shadow)) == (GatewayIntakeModel, ShadowIntakeModel)


def test_the_reply_of_jev_has_the_shape_of_the_triage_reply(jev: JevFake) -> None:
    jev.picks = {"type": "type/bug", "value": 1, "effort": 1}
    request = ProposalRequest(
        title="Cache embeddings",
        body="The embedder runs twice.",
        shortlist=(),
        types=("type/bug", "type/feature"),
    )

    proposal = _model(jev).propose(request)

    assert isinstance(proposal, ModelProposal)
    assert (proposal.type, proposal.priority, proposal.value, proposal.effort) == (
        "type/bug",
        "",
        "Medium",
        "Medium",
    )


def test_a_model_that_owns_its_http_client_decides_one_request_after_another(
    jev: JevFake,
) -> None:
    """Each request runs on its own event loop, and the connection of the first request must not
    be reused on the second."""
    model = JevIntakeModel(FakeModel(), jev.over_loopback(), fall_back=False)
    request = ProposalRequest(
        title="Cache embeddings", body="", shortlist=(), types=("type/bug", "type/feature")
    )

    first, second = model.propose(request), model.propose(request)

    assert (first.priority, first.effort, second.priority, second.effort, len(jev.requests)) == (
        "",
        "Low",
        "",
        "Low",
        2,
    )


def test_a_model_the_gateway_settings_build_decides_one_request_after_another(
    jev: JevFake, config: Callable[..., Any], keyring_store: Any
) -> None:
    """The client of such a model is not the provider's own, so the model closes it on the loop
    that used it, and the next request opens a new one."""
    jev.over_loopback()
    config(ai={"provider": "gateway", "gateway_url": jev.url, "allow_private_network": True})
    model = JevIntakeModel(FakeModel(), settings=load_settings(), fall_back=False)
    request = ProposalRequest(
        title="Cache embeddings", body="", shortlist=(), types=("type/bug", "type/feature")
    )

    first, second = model.propose(request), model.propose(request)

    assert (first.priority, first.effort, second.priority, second.effort, len(jev.requests)) == (
        "",
        "Low",
        "",
        "Low",
        2,
    )


def test_the_least_confidence_is_a_parameter_of_the_model(jev: JevFake) -> None:
    jev.confidence = 0.4
    request = ProposalRequest(title="Cache embeddings", body="", shortlist=(), types=("type/bug",))

    proposal = JevIntakeModel(FakeModel(), jev.model, fall_back=False, min_confidence=0.3).propose(
        request
    )

    assert (proposal.priority, proposal.effort) == ("", "Medium")


def test_value_and_effort_rubrics_send_situation_text_alone_and_single_dimension_value_high(
    jev: JevFake,
) -> None:
    from pydantic import ValidationError

    from devops_cli.config.constants import (
        CONST_ROADMAP_JEV_EFFORT_LEVELS,
        CONST_ROADMAP_JEV_VALUE_LEVELS,
    )
    from devops_cli.roadmap.intake.intake_jev import asked_fields, level_name
    from devops_cli.roadmap.intake.intake_model import proposal_schema

    request = ProposalRequest(
        title="feat: cache", body="body", shortlist=(), types=("type/feature",), needs_type=False
    )
    _model(jev).answers(request)
    questions = jev.requests[0]["questions"]

    assert [f.value for f in asked_fields(request)] == ["value", "effort"]
    assert "priority" not in questions
    for name in ("value", "effort"):
        criteria = questions[name]["criteria"]
        assert not any(c.startswith(("Low: ", "Medium: ", "High: ")) for c in criteria)
    value_high = dict(CONST_ROADMAP_JEV_VALUE_LEVELS)["High"]
    assert "or removes a recurring cost or risk" not in value_high
    assert CONST_ROADMAP_JEV_EFFORT_LEVELS[0][0] == "Low"

    empty_prio = ModelProposal(type="type/feature", value="Medium", effort="Low")
    assert empty_prio.priority == ""
    triage_schema = proposal_schema(("type/feature",))
    with pytest.raises(ValidationError, match="priority"):
        triage_schema.model_validate({"type": "type/feature", "value": "Medium", "effort": "Low"})
    from pydantic_ai.models.decision import ScoreAnswer

    assert (
        level_name(
            ScoreAnswer(score=2.0, confidence=0.9, probabilities={"High": 0.9}),
            CONST_ROADMAP_JEV_VALUE_LEVELS,
        )
        == "High"
    )


def test_partial_reply_of_intake_falls_back_to_triage_not_key_error(
    roadmap: Roadmap, jev: JevFake
) -> None:
    """A reply that omits an asked intake field falls back to the triage model instead of raising
    `KeyError` (#5282)."""
    jev.omit("effort")
    roadmap.issue("Cache embeddings")
    base = FakeModel(proposals={"Cache embeddings": {"priority": "P3-Low", "value": "Low"}})

    (decision,) = roadmap.plan(_model(jev, base)).decisions

    assert (decision.outcome, decision.shown, len(base.requests)) == (
        Outcome.PLACE,
        ("type/feature", "P3-Low", "Low", "Low"),
        1,
    )


def test_intake_exposes_typed_int_enum_rubrics(jev: JevFake) -> None:
    """Intake Value and Effort rubrics are `IntEnum` classes with `UseAsRubric`
    whose docstrings match `CONST_ROADMAP_JEV_*_LEVELS` on the wire (#5282)."""
    from enum import IntEnum

    from pydantic_ai import UseAsRubric

    from devops_cli.config.constants import (
        CONST_ROADMAP_JEV_EFFORT_LEVELS,
        CONST_ROADMAP_JEV_VALUE_LEVELS,
    )
    from devops_cli.roadmap.intake.intake_jev import EffortLevel, ValueLevel

    for enum_cls, levels in (
        (ValueLevel, CONST_ROADMAP_JEV_VALUE_LEVELS),
        (EffortLevel, CONST_ROADMAP_JEV_EFFORT_LEVELS),
    ):
        assert issubclass(enum_cls, IntEnum)
        assert issubclass(enum_cls, UseAsRubric)
        assert [m.value for m in enum_cls] == list(range(len(levels)))

    _model(jev).answers(
        ProposalRequest(
            title="Cache embeddings", body="", shortlist=(), types=("type/bug", "type/feature")
        )
    )
    questions = jev.requests[0]["questions"]
    assert questions["value"]["criteria"] == [
        desc for _name, desc in CONST_ROADMAP_JEV_VALUE_LEVELS
    ]
    assert questions["effort"]["criteria"] == [
        desc for _name, desc in CONST_ROADMAP_JEV_EFFORT_LEVELS
    ]


def test_two_candidates_of_a_round_that_jev_refuses_each_count_one_fallback(
    roadmap: Roadmap, jev: JevFake
) -> None:
    """Each candidate records the fallback of its own decision, not the total of the round."""
    jev.fail(503)
    roadmap.issue("Cache embeddings")
    roadmap.issue("Keep embeddings cached")

    plan = roadmap.plan(_model(jev))

    assert [decision.fallbacks for decision in plan.decisions] == [1, 1]


def test_a_candidate_that_jev_answers_after_a_fallback_counts_no_fallback(
    roadmap: Roadmap, jev: JevFake
) -> None:
    jev.fail(503, times=1)
    roadmap.issue("Cache embeddings")
    roadmap.issue("Keep embeddings cached")

    plan = roadmap.plan(_model(jev))

    assert [decision.fallbacks for decision in plan.decisions] == [1, 0]


def test_the_spend_meter_carries_the_fallback_count_of_a_candidate(
    roadmap: Roadmap, jev: JevFake
) -> None:
    jev.fail(503)
    roadmap.issue("Cache embeddings")

    (decision,) = roadmap.plan(SpendMeter().model(_model(jev))).decisions

    assert decision.fallbacks == 1


def test_a_model_that_publishes_no_fallback_count_raises(roadmap: Roadmap) -> None:
    roadmap.issue("Cache embeddings")

    with pytest.raises(RoadmapIntakeFallbackCountError) as raised:
        roadmap.plan(_SilentModel(FakeModel()))

    assert raised.value.error_code == "ROADMAP_INTAKE_FALLBACK_COUNT_MISSING"
