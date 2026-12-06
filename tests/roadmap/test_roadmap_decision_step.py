"""The shared parts of a decision step (ADR 0044): the bands that fitted cuts give, the request
that fails back, and the cuts as data."""

from __future__ import annotations

import asyncio
import json
import queue
import threading
from typing import TYPE_CHECKING

import pytest
from pydantic_ai.exceptions import ModelHTTPError
from pydantic_ai.models.decision import DecisionRequest, NoulQuestion

from devops_cli.ai.pydantic_ai_bridge import close_thread_event_loop
from devops_cli.roadmap.decision_step import (
    Band,
    Cut,
    DecisionStepError,
    Thresholds,
    band_of,
    decide,
    probabilities_of,
)
from tests.support.waits import THREAD_HANDOFF_BOUND_SECONDS

if TYPE_CHECKING:
    from pathlib import Path

    from tests.support.fakes.jev import JevFake

CUTS = {"a": Cut(continue_below=0.2, flag_at=0.8), "b": Cut(continue_below=0.4, flag_at=0.9)}


def _request(*names: str) -> DecisionRequest:
    return DecisionRequest(
        state="a short piece", questions={name: NoulQuestion(instructions=name) for name in names}
    )


@pytest.mark.parametrize(
    ("probabilities", "band"),
    [
        ({"a": 0.19, "b": 0.39}, Band.CONTINUE),
        ({"a": 0.2, "b": 0.0}, Band.REVIEW),
        ({"a": 0.0, "b": 0.4}, Band.REVIEW),
        ({"a": 0.8, "b": 0.0}, Band.FLAG),
        ({"a": 0.5, "b": 0.95}, Band.FLAG),
    ],
)
def test_the_cuts_give_the_band(probabilities: dict[str, float], band: Band) -> None:
    assert band_of(probabilities, CUTS) is band


def test_a_question_with_no_cut_or_no_answer_is_an_error() -> None:
    with pytest.raises(DecisionStepError, match="no answer"):
        band_of({"a": 0.0}, CUTS)
    with pytest.raises(DecisionStepError, match="no cut"):
        band_of({"a": 0.0, "b": 0.0, "c": 0.5}, CUTS)


def test_each_request_is_one_request_and_gets_its_own_answer(jev: JevFake) -> None:
    jev.picks = {"a": 0.7, "b": 0.1}

    responses = [
        decide(_request(*names), model=jev.model) for names in (("a",), ("b",), ("a", "b"))
    ]

    assert [probabilities_of(r) for r in responses] == [
        {"a": 0.7},
        {"b": 0.1},
        {"a": 0.7, "b": 0.1},
    ]
    assert sorted(jev.asked) == [["a"], ["a", "b"], ["b"]]


def test_a_shared_model_serves_every_request_on_one_event_loop(jev: JevFake) -> None:
    """The provider of a model binds its lock and its client to the loop that first uses them, and
    a wait on that lock from another loop does not wake (#4513). A caller that holds one thread
    loop gets three sequential requests on that loop. `decide` opens a loop only when the thread
    has none, and it closes only the loop that it opened."""
    asyncio.set_event_loop(asyncio.new_event_loop())
    try:
        for names in (("a",), ("b",), ("a", "b")):
            decide(_request(*names), model=jev.model)
    finally:
        close_thread_event_loop()

    assert len(jev.loops) == 3
    assert len(set(jev.loops)) == 1


def test_adecide_answers_on_the_loop_of_the_caller(jev: JevFake) -> None:
    """A caller that runs an event loop awaits `adecide` and gets one answer (#5272). `decide` runs
    `Agent.run_sync`, so it is for a caller with no running loop."""
    from devops_cli.roadmap.decision_step import StepDecision, adecide

    jev.picks = {"a": 0.7, "b": 0.1}

    async def drive() -> StepDecision:
        try:
            return await adecide(_request("a", "b"), model=jev.over_loopback())
        finally:
            await jev.aclose_clients()

    awaited = asyncio.run(drive())
    answered = decide(_request("a", "b"), model=jev.model)

    assert probabilities_of(awaited) == {"a": 0.7, "b": 0.1}
    assert probabilities_of(answered) == {"a": 0.7, "b": 0.1}


def test_a_request_that_is_never_answered_ends_in_timeout_error(jev: JevFake) -> None:
    """The timeout of `decide` ends a request that the endpoint never answers, so the step
    fails open and the caller does not wait for good (#4513). The call runs in a thread of the
    test: with no limit, the test fails at the bound and then releases the held request."""
    jev.hold()
    outcome: queue.Queue[object] = queue.Queue()

    def call() -> None:
        try:
            outcome.put(decide(_request("a"), model=jev.model, timeout=0.01))
        except Exception as exc:  # noqa: BLE001 — the test asserts on the error that the call raised
            outcome.put(exc)

    caller = threading.Thread(target=call, daemon=True)
    caller.start()
    try:
        result = outcome.get(timeout=THREAD_HANDOFF_BOUND_SECONDS)
    finally:
        jev.release()
        caller.join(THREAD_HANDOFF_BOUND_SECONDS)

    assert isinstance(result, TimeoutError)
    assert jev.asked == []


def test_a_failed_request_raises_so_the_step_can_fail_back(jev: JevFake) -> None:
    jev.fail(503)

    with pytest.raises(ModelHTTPError, match="503"):
        decide(_request("a"), model=jev.model)


def test_the_cuts_are_data_with_their_provenance(tmp_path: Path) -> None:
    path = tmp_path / "cuts.json"
    path.write_text(
        json.dumps(
            {
                "step": "demo",
                "model": "typesafe/jev-1.14",
                "fitted": "2026-11-10",
                "cases": 56,
                "cuts": {"a": {"continue_below": 0.2, "flag_at": 0.8}},
                "report": {"skip_rate": 0.1},
            }
        ),
        encoding="utf-8",
    )

    loaded = Thresholds.load(path)

    assert (loaded.step, loaded.cases, loaded.cuts["a"]) == (
        "demo",
        56,
        Cut(continue_below=0.2, flag_at=0.8),
    )


def test_a_cut_must_leave_a_review_band() -> None:
    with pytest.raises(ValueError, match="flag_at"):
        Cut(continue_below=0.5, flag_at=0.4)
