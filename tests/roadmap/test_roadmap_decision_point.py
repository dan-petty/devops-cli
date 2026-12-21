"""Decision points (ADR 0044): the resolver chain of a point, its records and its one counter, the
join of a decision with its outcome, and the registry of the points."""

from __future__ import annotations

import asyncio
import json
import logging
from typing import TYPE_CHECKING, Any

import pytest
from pydantic import BaseModel
from pydantic_ai.models.decision import NoulQuestion

from devops_cli.ai.client.structured import StructuredReply
from devops_cli.config.constants import (
    CONST_AI_JEV_MODEL,
    CONST_ROADMAP_DECISION_POINT_MAX_SERIES,
)
from devops_cli.config.settings import Settings
from devops_cli.roadmap.decision_fit import FitCase
from devops_cli.roadmap.decision_point import (
    DecisionPoint,
    DecisionRecord,
    Mode,
    OutcomeRecord,
    Registry,
    Resolver,
    ResolverChain,
    join,
    parse_record,
    prime_decision_point_counters,
    record_outcome,
)
from devops_cli.roadmap.decision_registry import REGISTRY
from devops_cli.roadmap.decision_step import Band
from devops_cli.telemetry.instruments import DECISION_POINT_TOTAL, INSTRUMENTS, prime_counter

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping
    from pathlib import Path

    from tests.support.fakes.jev import JevFake
    from tests.support.fakes.otlp import FakeCollector

COUNTER = "devops_cli_decision_point_total"
DURATION = "devops_cli_decision_point_duration_seconds"
FAILED_COUNTER = "devops_cli_decision_point_failed_total"
BANDS = {Band.CONTINUE: "skip the costly path", Band.REVIEW: "run it", Band.FLAG: "run it, log"}
SECRET = "ghp_" + "a1B2c3D4e5F6g7H8i9J0k1L2m3N4o5P6q7R8"

type Rule = Callable[[Mapping[str, Any]], Band | None]


def _cuts(
    directory: Path, names: tuple[str, ...] = ("a", "b"), *, model: str = CONST_AI_JEV_MODEL
) -> Path:
    path = directory / "cuts.json"
    path.write_text(
        json.dumps(
            {
                "step": "demo.point",
                "model": model,
                "fitted": "2026-11-10",
                "cases": 40,
                "cuts": {name: {"continue_below": 0.3, "flag_at": 0.8} for name in names},
                "report": {"other_half": {"skip_rate": 0.1}},
            }
        ),
        encoding="utf-8",
    )
    return path


def _point(
    cuts: Path,
    *,
    name: str = "demo.point",
    rule: Rule | None = None,
    asks_model: bool = True,
    counts_only: bool = False,
    timeout: float = 30.0,
) -> DecisionPoint[dict[str, Any]]:
    return DecisionPoint(
        name=name,
        questions={
            "a": NoulQuestion(instructions="Does the case need the costly path for a?"),
            "b": NoulQuestion(instructions="Does the case need the costly path for b?"),
        },
        evidence=dict,
        bands=BANDS,
        cuts=cuts,
        rule=rule,
        asks_model=asks_model,
        counts_only=counts_only,
        timeout=timeout,
    )


def _chain(
    point: DecisionPoint[dict[str, Any]],
    jev: JevFake,
    mode: Mode = Mode.ON,
    *,
    model_name: str = CONST_AI_JEV_MODEL,
) -> ResolverChain[dict[str, Any]]:
    return ResolverChain(point, mode, model_name=model_name, model=jev.model)


def _records(caplog: pytest.LogCaptureFixture) -> list[DecisionRecord | OutcomeRecord]:
    found = [parse_record(record.getMessage()) for record in caplog.records]
    return [record for record in found if record is not None]


def test_a_proven_rule_answers_first_and_no_request_goes_to_the_model(
    tmp_path: Path, jev: JevFake, otlp: FakeCollector
) -> None:
    point = _point(_cuts(tmp_path), rule=lambda digest: Band.CONTINUE)

    decision = _chain(point, jev).decide({"edits": 1}, subject=7)

    assert (decision.resolver, decision.band, decision.acts) == (Resolver.RULE, Band.CONTINUE, True)
    assert jev.requests == []
    assert otlp.points(COUNTER) == [
        ({"point": "demo.point", "resolver": "rule", "band": "continue", "mode": "on"}, 1)
    ]


def test_a_rule_with_no_band_leaves_the_case_to_the_model(tmp_path: Path, jev: JevFake) -> None:
    jev.picks = {"a": 0.5}
    point = _point(_cuts(tmp_path), rule=lambda digest: None)

    decision = _chain(point, jev).decide({"edits": 0}, subject=7)

    assert (decision.resolver, decision.band) == (Resolver.MODEL, Band.REVIEW)
    assert jev.asked == [["a", "b"]]


def test_decide_and_adecide_give_the_same_decision(tmp_path: Path, jev: JevFake) -> None:
    """`decide` calls `Agent.run_sync` for a caller with no running loop, and `adecide` awaits the
    same request on the loop of a caller (#5272). Each path builds its own model, because the
    pooled client of a model belongs to one loop (#4319)."""
    point = _point(_cuts(tmp_path))

    async def drive() -> DecisionRecord:
        return await ResolverChain(
            point, Mode.ON, model_name=CONST_AI_JEV_MODEL, model=jev.over_loopback()
        ).adecide({"text": "a plan"}, subject=7)

    blocked = _chain(point, jev).decide({"text": "a plan"}, subject=7)
    awaited = asyncio.run(drive())

    for decision in (blocked, awaited):
        assert (decision.resolver, decision.band, decision.cuts) == (
            Resolver.MODEL,
            Band.CONTINUE,
            "2026-11-10",
        )


@pytest.mark.parametrize(
    ("picks", "band", "flagged"),
    [
        ({}, Band.CONTINUE, []),
        ({"a": 0.3}, Band.REVIEW, []),
        ({"b": 0.8}, Band.FLAG, ["b"]),
    ],
)
def test_the_model_answers_all_questions_in_one_request_and_the_cuts_give_the_band(
    tmp_path: Path,
    jev: JevFake,
    caplog: pytest.LogCaptureFixture,
    picks: dict[str, float],
    band: Band,
    flagged: list[str],
) -> None:
    jev.picks = dict(picks)

    with caplog.at_level(logging.INFO):
        decision = _chain(_point(_cuts(tmp_path)), jev).decide({"text": "a plan"}, subject=7)

    assert (decision.resolver, decision.band, decision.acts) == (Resolver.MODEL, band, True)
    assert jev.asked == [["a", "b"]]
    assert _records(caplog) == [decision]
    assert (decision.model, decision.cuts, decision.flagged) == (
        CONST_AI_JEV_MODEL,
        "2026-11-10",
        flagged,
    )


def test_the_record_holds_the_dated_model_that_answered(tmp_path: Path, jev: JevFake) -> None:
    """The record names the dated snapshot that served the request, not the configured name
    (#5272)."""
    jev.answered = "typesafe/jev-1.14-20261014"

    decision = _chain(_point(_cuts(tmp_path)), jev).decide({"text": "a plan"}, subject=7)

    assert decision.model == "typesafe/jev-1.14-20261014"
    assert decision.model != CONST_AI_JEV_MODEL


def test_cuts_of_another_model_give_the_fallback_and_count_model_mismatch(
    tmp_path: Path, jev: JevFake, otlp: FakeCollector
) -> None:
    """The chain gives the fallback and sends no request when the cuts of the point were fitted for
    another model than the one `ai.decision_model` names (#5272). A gateway route of the model of
    the cuts is the same model, so the model answers."""
    other = tmp_path / "other"
    other.mkdir()
    mismatched = _chain(
        _point(_cuts(other, model="typesafe/jev-1.13")),
        jev,
        model_name=Settings(ai={"decision_model": "typesafe/jev-1.14"}).ai.decision_model,
    )

    decision = mismatched.decide({"text": "a plan"}, subject=7)

    assert (decision.resolver, decision.band) == (Resolver.FALLBACK, None)
    assert jev.requests == []
    assert otlp.points(FAILED_COUNTER) == [({"point": "demo.point", "error": "model_mismatch"}, 1)]

    otlp.clear()
    routed = tmp_path / "routed"
    routed.mkdir()
    answered = _chain(
        _point(_cuts(routed)),
        jev,
        model_name=Settings(ai={"decision_model": "litellm:typesafe/jev-1.14"}).ai.decision_model,
    ).decide({"text": "a plan"}, subject=7)

    assert (answered.resolver, answered.band, answered.cuts) == (
        Resolver.MODEL,
        Band.CONTINUE,
        "2026-11-10",
    )
    assert otlp.points(FAILED_COUNTER) == []


def test_shadow_records_the_band_and_the_decision_does_not_act(
    tmp_path: Path, jev: JevFake, otlp: FakeCollector, caplog: pytest.LogCaptureFixture
) -> None:
    with caplog.at_level(logging.INFO):
        decision = _chain(_point(_cuts(tmp_path)), jev, Mode.SHADOW).decide(
            {"text": "a plan that names src/job.py"}, subject=7
        )

    assert (decision.mode, decision.band, decision.acts) == (Mode.SHADOW, Band.CONTINUE, False)
    assert otlp.points(COUNTER) == [
        ({"point": "demo.point", "resolver": "model", "band": "continue", "mode": "shadow"}, 1)
    ]
    assert decision.answers == {"a": 0.02, "b": 0.02}
    assert decision.digest is None
    assert len(decision.digest_sha256) == 64
    assert "src/job.py" not in caplog.text


def test_a_digest_of_counts_is_in_the_record(tmp_path: Path, jev: JevFake) -> None:
    point = _point(_cuts(tmp_path), counts_only=True)

    decision = _chain(point, jev, Mode.SHADOW).decide({"calls": 30, "files": 4}, subject="run-1")

    assert decision.digest == {"calls": 30, "files": 4}


def test_a_model_error_falls_back_and_names_the_error(
    tmp_path: Path, jev: JevFake, otlp: FakeCollector, caplog: pytest.LogCaptureFixture
) -> None:
    jev.fail(503)

    with caplog.at_level(logging.WARNING):
        decision = _chain(_point(_cuts(tmp_path)), jev).decide({"text": "a plan"}, subject=7)

    assert (decision.resolver, decision.band, decision.acts) == (Resolver.FALLBACK, None, False)
    assert "current behavior runs" in caplog.text
    assert "503" in caplog.text
    assert otlp.points(COUNTER) == [
        ({"point": "demo.point", "resolver": "fallback", "band": "none", "mode": "on"}, 1)
    ]


def test_a_failed_request_gives_the_fallback_and_counts_its_class(
    tmp_path: Path, jev: JevFake, otlp: FakeCollector, caplog: pytest.LogCaptureFixture
) -> None:
    """A model that raises an error no class of `FAILED` names gives the fallback, and the failed
    counter holds the class `other`. A request that the timeout ends counts the class `timeout`,
    and the log names the `RunTimedOut` error of pydantic-ai (#5272)."""
    jev.unreachable(RuntimeError("the decision model broke"))

    broken = _chain(_point(_cuts(tmp_path)), jev).decide({"text": "a plan"}, subject=7)

    assert (broken.resolver, broken.band) == (Resolver.FALLBACK, None)
    assert otlp.points(FAILED_COUNTER) == [({"point": "demo.point", "error": "other"}, 1)]

    otlp.clear()
    jev.error = None
    jev.hold()
    with caplog.at_level(logging.WARNING):
        slow = _chain(_point(_cuts(tmp_path), timeout=0.01), jev).decide(
            {"text": "a plan"}, subject=7
        )

    assert (slow.resolver, slow.band) == (Resolver.FALLBACK, None)
    assert "RunTimedOut" in caplog.text
    assert otlp.points(FAILED_COUNTER) == [({"point": "demo.point", "error": "timeout"}, 1)]


def _broken_rule(digest: Mapping[str, Any]) -> Band | None:
    raise RuntimeError("the rule broke")


def test_an_error_that_no_class_names_logs_its_trace(
    tmp_path: Path, jev: JevFake, caplog: pytest.LogCaptureFixture
) -> None:
    """An error that `FAILED` does not name is a defect, so `decide` and `adecide` log the line of
    the fallback with the trace of the error. An error of `FAILED`, such as a cut that the model
    does not answer, logs its line with no trace (#5272)."""
    broken = _chain(_point(_cuts(tmp_path), rule=_broken_rule), jev)

    with caplog.at_level(logging.WARNING):
        broken.decide({"text": "a plan"}, subject=7)
        asyncio.run(broken.adecide({"text": "a plan"}, subject=8))

    traced = [record.exc_info[1] for record in caplog.records if record.exc_info]
    assert [(type(error), str(error)) for error in traced] == [(RuntimeError, "the rule broke")] * 2
    assert all("current behavior runs" in record.getMessage() for record in caplog.records)

    caplog.clear()
    with caplog.at_level(logging.WARNING):
        _chain(_point(_cuts(tmp_path, ("a", "b", "c"))), jev).decide({"text": "a plan"}, subject=9)

    assert "current behavior runs" in caplog.text
    assert not any(record.exc_info for record in caplog.records)


def test_the_failure_classes_are_seven() -> None:
    from devops_cli.roadmap.decision_step import FailureClass

    assert {klass.value for klass in FailureClass} == {
        "timeout",
        "model_error",
        "parse",
        "secret",
        "no_cuts",
        "model_mismatch",
        "other",
    }


def test_a_question_with_no_answer_falls_back_and_keeps_the_answers(
    tmp_path: Path, jev: JevFake
) -> None:
    point = _point(_cuts(tmp_path, ("a", "b", "c")))

    decision = _chain(point, jev).decide({"text": "a plan"}, subject=7)

    assert (decision.resolver, decision.band) == (Resolver.FALLBACK, None)
    assert decision.answers == {"a": 0.02, "b": 0.02}


def test_a_digest_with_a_secret_sends_no_request_and_falls_back(
    tmp_path: Path, jev: JevFake, caplog: pytest.LogCaptureFixture
) -> None:
    with caplog.at_level(logging.WARNING):
        decision = _chain(_point(_cuts(tmp_path)), jev).decide({"text": SECRET}, subject=7)

    assert (decision.resolver, jev.requests) == (Resolver.FALLBACK, [])
    assert "holds a secret" in caplog.text
    assert SECRET not in caplog.text


def test_each_decision_has_its_own_identifier_of_the_point_and_the_subject(
    tmp_path: Path, jev: JevFake
) -> None:
    chain = _chain(_point(_cuts(tmp_path)), jev)

    first = chain.decide({"text": "a plan"}, subject=7)
    second = chain.decide({"text": "a plan"}, subject=7)

    assert first.id != second.id
    assert first.id.startswith("demo.point/7/")
    assert (first.point, first.subject) == ("demo.point", "7")


class _PlainReply(BaseModel):
    verdict: float = 0.0


class _StructuredAnswer(StructuredReply):
    verdict: float = 0.0


def test_a_point_takes_a_structured_reply_as_its_output_type(tmp_path: Path) -> None:
    point = _point(_cuts(tmp_path))
    typed = DecisionPoint(
        name="demo.point",
        questions=point.questions,
        evidence=dict,
        bands=BANDS,
        cuts=tmp_path / "cuts.json",
        output_type=_StructuredAnswer,
    )
    assert typed.output_type is _StructuredAnswer


def test_a_chain_with_no_resolver_or_in_mode_off_is_refused(tmp_path: Path, jev: JevFake) -> None:
    with pytest.raises(ValueError, match="no resolver"):
        ResolverChain(_point(_cuts(tmp_path)), Mode.ON, model_name="")
    with pytest.raises(ValueError, match="off"):
        _chain(_point(_cuts(tmp_path)), jev, Mode.OFF)


@pytest.mark.parametrize(
    ("changes", "match"),
    [
        ({"name": "verify_screen"}, "<area>.<what>"),
        ({"bands": {Band.CONTINUE: "skip"}}, "band"),
        ({"asks_model": False}, "no resolver"),
        ({"output_type": _PlainReply}, "_PlainReply is not a StructuredReply"),
    ],
)
def test_a_point_must_have_a_name_three_bands_and_a_resolver(
    tmp_path: Path, changes: dict[str, Any], match: str
) -> None:
    values: dict[str, Any] = {
        "name": "demo.point",
        "questions": {"a": NoulQuestion(instructions="a?")},
        "evidence": dict,
        "bands": BANDS,
        "cuts": tmp_path / "cuts.json",
        **changes,
    }

    with pytest.raises(ValueError, match=match):
        DecisionPoint(**values)


def test_a_point_writes_only_its_label_sets(
    tmp_path: Path, jev: JevFake, otlp: FakeCollector
) -> None:
    point = _point(_cuts(tmp_path))
    for mode in (Mode.SHADOW, Mode.ON):
        for pick in (0.0, 0.3, 0.8):
            jev.picks = {"a": pick}
            _chain(point, jev, mode).decide({"text": "a plan"}, subject=1)
    jev.fail(503)
    for mode in (Mode.SHADOW, Mode.ON):
        _chain(point, jev, mode).decide({"text": "a plan"}, subject=1)

    written = {
        (labels["point"], labels["resolver"], labels["band"], labels["mode"])
        for labels, _ in otlp.points(COUNTER)
    }

    assert written == point.series()
    assert len(point.series()) == 8
    assert len(_point(_cuts(tmp_path), rule=lambda digest: None).series()) == 14


def _histogram(otlp: FakeCollector, name: str) -> list[tuple[dict[str, Any], int, float]]:
    """Each point of the histogram `name`, as (attributes, count, sum)."""
    found: list[tuple[dict[str, Any], int, float]] = []
    for metric in otlp.metrics:
        if metric["name"] != name:
            continue
        for point in metric["exponentialHistogram"]["dataPoints"]:
            attributes = {
                attribute["key"]: next(iter(attribute["value"].values()))
                for attribute in point["attributes"]
            }
            found.append((attributes, int(point["count"]), point["sum"]))
    return found


def test_one_decision_adds_one_duration_sample(
    tmp_path: Path, jev: JevFake, otlp: FakeCollector
) -> None:
    """A decision times its resolution and observes the duration once, under its point and the
    resolver of its record (#5272)."""
    decision = _chain(_point(_cuts(tmp_path)), jev).decide({"text": "a plan"}, subject=7)

    assert decision.resolver is Resolver.MODEL
    (sample,) = _histogram(otlp, DURATION)
    attributes, count, total = sample
    assert (attributes, count) == ({"point": "demo.point", "resolver": "model"}, 1)
    assert total > 0


def test_the_decision_instruments_add_at_most_three_and_seven_series_to_a_point(
    tmp_path: Path, jev: JevFake, otlp: FakeCollector
) -> None:
    """A point adds at most 3 duration series, one for each resolver of its chain, and at most 7
    failed series, one for each class of `FailureClass` (#5272)."""
    from devops_cli.roadmap.decision_step import FailureClass

    rule_answers = {"value": True}
    point = _point(
        _cuts(tmp_path), rule=lambda digest: Band.CONTINUE if rule_answers["value"] else None
    )
    for mode in (Mode.SHADOW, Mode.ON):
        _chain(point, jev, mode).decide({"text": "a plan"}, subject=1)
        rule_answers["value"] = False
        jev.picks = {"a": 0.3}
        _chain(point, jev, mode).decide({"text": "a plan"}, subject=1)
        jev.fail(503)
        _chain(point, jev, mode).decide({"text": "a plan"}, subject=1)
        jev.status = None

    duration = {(labels["point"], labels["resolver"]) for labels, _ in otlp.points(DURATION)}
    failed = {(labels["point"], labels["error"]) for labels, _ in otlp.points(FAILED_COUNTER)}

    assert duration == {
        ("demo.point", Resolver.RULE.value),
        ("demo.point", Resolver.MODEL.value),
        ("demo.point", Resolver.FALLBACK.value),
    }
    assert len(duration) <= 3
    assert failed <= {("demo.point", klass.value) for klass in FailureClass}
    assert len(failed) <= 7


def test_the_registry_accepts_a_catalogue_at_the_bound_and_refuses_one_above_it(
    tmp_path: Path,
) -> None:
    """The catalogue bound is the 92 series of ADR 0044 section 7 and the 36 series of the 3
    soft-cap points (#9116): 16 points of 8 series reach it."""
    cuts = _cuts(tmp_path)
    at_bound = [_point(cuts, name=f"demo.model_{index}") for index in range(16)]
    above_bound = [*at_bound, _point(cuts, name="demo.model_16")]

    count = sum(len(point.series()) for point in at_bound)
    above = sum(len(point.series()) for point in above_bound)

    assert count == CONST_ROADMAP_DECISION_POINT_MAX_SERIES
    assert above > CONST_ROADMAP_DECISION_POINT_MAX_SERIES
    assert Registry(at_bound).series_count == count
    with pytest.raises(ValueError, match=f"{above} label sets"):
        Registry(above_bound)


def test_the_registry_gives_the_fitted_cuts_of_a_point(tmp_path: Path) -> None:
    registry = Registry([_point(_cuts(tmp_path))])

    fitted = registry.point("demo.point").thresholds()
    assert (fitted.step, fitted.fitted, sorted(fitted.cuts)) == (
        "demo.point",
        "2026-11-10",
        ["a", "b"],
    )


def test_the_join_labels_each_decision_that_has_an_outcome(
    tmp_path: Path, jev: JevFake, caplog: pytest.LogCaptureFixture
) -> None:
    chain = _chain(_point(_cuts(tmp_path)), jev, Mode.SHADOW)
    with caplog.at_level(logging.INFO):
        decisions = [chain.decide({"text": "a plan"}, subject=item) for item in (1, 2, 3)]
        found = record_outcome(decisions[0], must_run=True, weight=2, result="found")
        clean = record_outcome(decisions[2], must_run=False, weight=0, result="clean")
    records = _records(caplog)

    joined = join(
        [r for r in records if isinstance(r, DecisionRecord)],
        [r for r in records if isinstance(r, OutcomeRecord)],
    )

    assert [(case.decision, case.outcome) for case in joined.cases] == [
        (decisions[0], found),
        (decisions[2], clean),
    ]
    assert joined.unmatched == (decisions[1],)
    assert joined.fit_cases() == [
        FitCase(decisions[0].id, {"a": 0.02, "b": 0.02}, must_run=True, weight=2),
        FitCase(decisions[2].id, {"a": 0.02, "b": 0.02}, must_run=False, weight=0),
    ]


def test_a_line_that_is_no_record_reads_as_none() -> None:
    assert parse_record("The stage job planned item #7.") is None
    assert parse_record("decision {not json") is None


def test_one_counter_counts_the_decisions_and_states_the_bound_of_the_catalogue() -> None:
    names = {instrument.name for instrument in INSTRUMENTS}

    assert COUNTER in names
    assert f"{CONST_ROADMAP_DECISION_POINT_MAX_SERIES} series" in DECISION_POINT_TOTAL.description
    assert REGISTRY.series_count <= CONST_ROADMAP_DECISION_POINT_MAX_SERIES


def test_guards_run_before_rule_and_model_in_fixed_order(
    tmp_path: Path, jev: JevFake, otlp: FakeCollector
) -> None:
    """Guards run in order before rule and model, stop at first failure, and send no request."""
    from devops_cli.roadmap.decision_point import Guard

    calls: list[str] = []

    def make_guard(name: str, *, fails: bool) -> Guard:
        def allows(state: Mapping[str, Any]) -> bool:
            calls.append(name)
            return not fails

        return Guard(name=name, allows=allows)

    def broken_rule(digest: Mapping[str, Any]) -> Band:
        raise AssertionError("rule must not run when a guard fails")

    point = DecisionPoint(
        name="demo.guarded",
        questions={"a": NoulQuestion(instructions="a?")},
        evidence=dict,
        bands=BANDS,
        cuts=_cuts(tmp_path),
        guards=(
            make_guard("service_draining", fails=False),
            make_guard("hard_ceiling", fails=True),
            make_guard("outer_limits", fails=True),
            make_guard("loop_guard", fails=True),
        ),
        rule=broken_rule,
    )

    decision = _chain(point, jev, Mode.ON).decide({"text": "ok"}, subject=9)

    assert calls == ["service_draining", "hard_ceiling"]
    assert (
        decision.resolver,
        decision.band,
        decision.acts,
        decision.guard,
        decision.rule_band,
        decision.model_band,
    ) == (Resolver.FALLBACK, None, False, "hard_ceiling", None, None)
    assert jev.requests == []
    assert otlp.points(COUNTER) == [
        ({"point": "demo.guarded", "resolver": "fallback", "band": "none", "mode": "on"}, 1)
    ]


def test_mode_rule_runs_without_cuts_records_model_answers_and_falls_back_on_error_or_timeout(
    tmp_path: Path, jev: JevFake, otlp: FakeCollector
) -> None:
    """Mode.RULE needs no cuts file, keeps standing rule decisions, records model probabilities
    with model_band=None when rule defers, and falls back on error or 5s timeout."""
    missing_cuts = tmp_path / "does_not_exist.json"

    rule_decides = DecisionPoint(
        name="demo.rule",
        questions={"a": NoulQuestion(instructions="a?")},
        evidence=dict,
        bands=BANDS,
        cuts=missing_cuts,
        rule=lambda digest: Band.CONTINUE if digest.get("extend") else None,
        timeout=5.0,
    )

    extended = _chain(rule_decides, jev, Mode.RULE).decide({"extend": True}, subject=1)
    assert (extended.resolver, extended.band, extended.rule_band, extended.model_band) == (
        Resolver.RULE,
        Band.CONTINUE,
        Band.CONTINUE,
        None,
    )
    assert jev.requests == []

    jev.picks = {"a": 0.4}
    deferred = _chain(rule_decides, jev, Mode.RULE).decide({"extend": False}, subject=2)
    assert (deferred.resolver, deferred.band, deferred.rule_band, deferred.model_band) == (
        Resolver.FALLBACK,
        None,
        None,
        None,
    )
    assert deferred.answers == {"a": 0.4}

    jev.hold()
    from dataclasses import replace

    timed_out = _chain(replace(rule_decides, timeout=0.05), jev, Mode.RULE).decide(
        {"extend": False}, subject=3
    )
    jev.release()
    assert (timed_out.resolver, timed_out.band, timed_out.model_band) == (
        Resolver.FALLBACK,
        None,
        None,
    )
    assert otlp.points(FAILED_COUNTER) == [({"point": "demo.rule", "error": "timeout"}, 1)]


def test_fit_bar_requires_min_cases_min_per_label_and_passing_halves_to_enable_on(
    tmp_path: Path, jev: JevFake
) -> None:
    """Fit bar needs >= 30 cases, >= 10 per label, and passing halves report; blocks Mode.ON."""
    from devops_cli.roadmap.decision_step import Thresholds
    from devops_cli.roadmap.decision_table import FIT_BAR_POINTS, check_modes

    assert "brain.reference_relevance" in FIT_BAR_POINTS

    def write_cuts(name: str, report: dict[str, Any], *, cases: int) -> Path:
        path = tmp_path / f"{name}.json"
        path.write_text(
            json.dumps(
                {
                    "step": "brain.reference_relevance",
                    "model": CONST_AI_JEV_MODEL,
                    "fitted": "2026-11-25",
                    "cases": cases,
                    "cuts": {"a": {"continue_below": 0.2, "flag_at": 0.8}},
                    "report": report,
                }
            ),
            encoding="utf-8",
        )
        return path

    too_few = write_cuts(
        "too_few",
        {"label_counts": {"0": 15, "1": 14}, "halves_passed": True},
        cases=29,
    )
    skewed = write_cuts(
        "skewed",
        {"label_counts": {"0": 25, "1": 9}, "halves_passed": True},
        cases=34,
    )
    failed_halves = write_cuts(
        "failed_halves",
        {"label_counts": {"0": 20, "1": 15}, "halves_passed": False},
        cases=35,
    )
    passing = write_cuts(
        "passing",
        {
            "label_counts": {"0": 20, "1": 15},
            "other_half": {"A": {"bar_met": True}, "B": {"bar_met": True}},
        },
        cases=35,
    )

    for bad_path in (too_few, skewed, failed_halves):
        assert Thresholds.load(bad_path).fit_bar_problems() != []
        with pytest.raises(ValueError, match=r"brain\.reference_relevance"):
            check_modes(
                {"brain.reference_relevance": "on"}, {"brain.reference_relevance": bad_path}
            )
        gated = DecisionPoint(
            name="brain.reference_relevance",
            questions={"a": NoulQuestion(instructions="a?")},
            evidence=dict,
            bands=BANDS,
            cuts=bad_path,
            rule=lambda digest: None,
            requires_fit_bar=True,
        )
        blocked = _chain(gated, jev, Mode.ON).decide({"text": "ok"}, subject=4)
        assert (blocked.resolver, blocked.band, blocked.acts) == (Resolver.FALLBACK, None, False)
        assert jev.requests == []

    assert Thresholds.load(passing).fit_bar_problems() == []
    check_modes({"brain.reference_relevance": "on"}, {"brain.reference_relevance": passing})


def test_partial_reply_missing_asked_answer_gives_fallback_without_key_error(
    tmp_path: Path, jev: JevFake, otlp: FakeCollector
) -> None:
    """When Jev omits an asked answer, DecisionModel raises UnexpectedModelBehavior and the chain
    records fallback (`none`), never KeyError (#5282)."""
    jev.omit("b")
    chain = ResolverChain(
        _point(_cuts(tmp_path)), Mode.ON, model_name=CONST_AI_JEV_MODEL, model=jev.model
    )

    decision = asyncio.run(chain.adecide({"text": "a plan"}, subject=7))

    assert (decision.resolver, decision.band) == (Resolver.FALLBACK, None)
    assert otlp.points(FAILED_COUNTER) == [({"point": "demo.point", "error": "parse"}, 1)]


def test_resolver_chain_records_spend_and_keeps_span_content_off(
    tmp_path: Path,
    jev: JevFake,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """`ResolverChain` routes through `build_agent` so spend is recorded and OTel spans exclude
    state and question text under `include_content=False` (#5282)."""
    from opentelemetry.sdk.trace import TracerProvider
    from opentelemetry.sdk.trace.export import SimpleSpanProcessor
    from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter
    from pydantic_ai.models.instrumented import InstrumentationSettings, InstrumentedModel

    from devops_cli.ai.spend.ledger import get_spend_ledger, reset_spend_ledger
    from devops_cli.ai.spend.pricing import reset_pricing_registry

    monkeypatch.setenv("DEVOPS_CLI_DATA_DIR", str(tmp_path / "data"))
    reset_spend_ledger()
    reset_pricing_registry()
    exporter = InMemorySpanExporter()
    provider = TracerProvider()
    provider.add_span_processor(SimpleSpanProcessor(exporter))
    instrumented = InstrumentedModel(
        jev.model, InstrumentationSettings(tracer_provider=provider, include_content=False)
    )
    point = DecisionPoint(
        name="demo.point",
        questions={
            "a": NoulQuestion(instructions="UNIQUE_QUESTION_ALPHA"),
            "b": NoulQuestion(instructions="UNIQUE_QUESTION_BETA"),
        },
        evidence=dict,
        bands=BANDS,
        cuts=_cuts(tmp_path),
    )
    jev.picks = {"a": 0.9, "b": 0.1}

    try:
        chain = ResolverChain(point, Mode.ON, model_name=CONST_AI_JEV_MODEL, model=instrumented)
        decision = asyncio.run(chain.adecide({"text": "PRIVATE_STATE_DIGEST"}, subject=9))

        assert decision.band is Band.FLAG
        ledger = get_spend_ledger()
        (row,) = ledger.get_lifetime_report(group_by="model").models
        assert (row.model, row.prompt_tokens) == (CONST_AI_JEV_MODEL, 64)

        decide_spans = [
            s
            for s in exporter.get_finished_spans()
            if s.attributes and s.attributes.get("gen_ai.operation.name") == "decide"
        ]
        assert len(decide_spans) == 1
        attrs = dict(decide_spans[0].attributes or {})
        assert '"a"' in str(attrs.get("pydantic_ai.decision.questions"))
        assert "0.9" in str(attrs.get("pydantic_ai.decision.answers"))
        assert "pydantic_ai.decision.thresholds" in attrs
        assert attrs.get("pydantic_ai.decision.usage.input_tokens") == 64
        joined = json.dumps({k: str(v) for k, v in attrs.items()})
        assert "PRIVATE_STATE_DIGEST" not in joined
        assert "UNIQUE_QUESTION_ALPHA" not in joined
        assert "UNIQUE_QUESTION_BETA" not in joined
    finally:
        reset_spend_ledger()
        reset_pricing_registry()


def test_prime_decision_point_counters_sends_a_zero_sample_for_each_label_set(
    tmp_path: Path, otlp: FakeCollector
) -> None:
    """Test first for #10779: the prime sends one zero sample for each label set of the points of
    the registry, and none for a point or a resolver that the registry does not hold."""
    point = _point(_cuts(tmp_path))

    prime_decision_point_counters(Registry([point]))

    primed = otlp.points(DECISION_POINT_TOTAL.name)
    assert (
        sorted((a["point"], a["resolver"], a["band"], a["mode"], value) for a, value in primed),
        {a["point"] for a, _ in primed},
        {a["resolver"] for a, _ in primed},
    ) == (
        sorted((*labels, 0.0) for labels in point.series()),
        {"demo.point"},
        {"model", "fallback"},
    )


def test_the_first_decision_adds_to_its_primed_series(
    tmp_path: Path, jev: JevFake, otlp: FakeCollector
) -> None:
    """A fallback decision after the zero sample adds 1 to the same series (#10779)."""
    labels = {"point": "demo.point", "resolver": "fallback", "band": "none", "mode": "on"}
    prime_counter(DECISION_POINT_TOTAL, [labels])
    jev.fail(503)

    _chain(_point(_cuts(tmp_path)), jev).decide({"text": "a plan"}, subject=7)

    assert otlp.points(DECISION_POINT_TOTAL.name) == [(labels, 0.0), (labels, 1.0)]
