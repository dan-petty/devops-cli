"""The shared parts of a decision step (ADR 0044).

A decision step picks one band for a case from the answers of TypeSafe Jev to short closed
questions. The step builds the evidence and the questions. This module holds the rest:

- `Cut` and `Thresholds`: the cuts of each question, fitted on labelled data and stored as a file
  in the repository with the model, the date and the numbers that gave them.
- `band_of`: the band for the probabilities of a case. A probability under `continue_below` for
  every question is *continue*. One at or above `flag_at` is *flag*. Any other case is *review*.
- `decide_all`: one request for each piece of evidence, sent at the same time on the one blocking
  portal of the process, which `jev_portal` keeps open. A model that the requests share binds its
  lock and its client to the loop that first uses them, so all of its requests stay on that loop
  (#4513). With no model given, each request builds its own model and closes it on that loop
  (#4319). `timeout` bounds each request. Any error raises, and the step then fails open to the
  existing path. `adecide_all` awaits the same requests for a caller that runs an event loop.

The module sends no text of an answer anywhere. A Jev answer is evidence and never the only
control of a path.
"""

from __future__ import annotations

import asyncio
import json
from collections.abc import Mapping, Sequence
from enum import StrEnum
from pathlib import Path
from typing import TYPE_CHECKING, Any, Final, Self, cast

import httpx2
from pydantic import BaseModel, ConfigDict, model_validator
from pydantic_ai.exceptions import ModelAPIError, UnexpectedModelBehavior, UserError
from pydantic_ai.models.decision import (
    DecisionModelSettings,
    DecisionRequest,
    DecisionResponse,
    NoulAnswer,
)

from devops_cli.config.constants import (
    CONST_AI_JEV_MODEL,
    CONST_ROADMAP_DECISION_STEP_CONCURRENCY,
    CONST_ROADMAP_JEV_TIMEOUT_SECONDS,
)
from devops_cli.exceptions.base import DevOpsCLIError
from devops_cli.lang import MESSAGES

if TYPE_CHECKING:
    from pydantic_ai.models.decision import DecisionModel

    from devops_cli.config.settings import Settings


class Band(StrEnum):
    """The outcome of a decision step. The value is a label of the metric."""

    CONTINUE = "continue"
    REVIEW = "review"
    FLAG = "flag"


class DecisionStepError(ValueError):
    """The answers of Jev do not give a band: a question has no answer or no cut."""


class SecretInDigestError(DecisionStepError):
    """The digest of a decision point holds a secret, so no request goes to the decision model."""


class CutsModelMismatchError(DecisionStepError):
    """The cuts of a decision point were fitted for another model than the model in use, so no
    request goes to that model."""


class FailureClass(StrEnum):
    """The class of a failed request of a decision point. The value is a label of the metric.
    `SENSITIVE_DIGEST` is a digest that holds a secret, with the label `secret`."""

    TIMEOUT = "timeout"
    MODEL_ERROR = "model_error"
    PARSE = "parse"
    SENSITIVE_DIGEST = "secret"
    NO_CUTS = "no_cuts"
    MODEL_MISMATCH = "model_mismatch"
    OTHER = "other"


# The class of an error of a decision point, read by `isinstance` from the first entry that matches.
# A subclass comes before its parent, so a secret keeps its own class and not the class `parse` of
# `DecisionStepError`. An error that no entry names is `other`.
CLASS_BY_ERROR: Final[tuple[tuple[type[BaseException], FailureClass], ...]] = (
    (SecretInDigestError, FailureClass.SENSITIVE_DIGEST),
    (CutsModelMismatchError, FailureClass.MODEL_MISMATCH),
    (TimeoutError, FailureClass.TIMEOUT),
    (ModelAPIError, FailureClass.MODEL_ERROR),
    (UnexpectedModelBehavior, FailureClass.PARSE),
    (DecisionStepError, FailureClass.PARSE),
    (FileNotFoundError, FailureClass.NO_CUTS),
)


def failure_class(error: BaseException) -> FailureClass:
    """The class of `error`, from the first entry of `CLASS_BY_ERROR` that it is an instance of.
    Pure: it reads the type, never the text. An error that no entry names is `other`."""
    return next(
        (klass for kind, klass in CLASS_BY_ERROR if isinstance(error, kind)), FailureClass.OTHER
    )


# The errors of a Jev request that make a step fail open.
FAILED: Final[tuple[type[BaseException], ...]] = (
    ModelAPIError,
    UnexpectedModelBehavior,
    UserError,
    DevOpsCLIError,
    DecisionStepError,
    OSError,
    TimeoutError,
)


class Cut(BaseModel):
    """The cuts of one question: a probability under `continue_below` is a clear no, and one at
    or above `flag_at` is a flag."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    continue_below: float
    flag_at: float

    @model_validator(mode="after")
    def _ordered(self) -> Self:
        if not 0.0 <= self.continue_below <= self.flag_at <= 1.0:
            raise ValueError("0 <= continue_below <= flag_at <= 1 must hold: flag_at is too low")
        return self


class Thresholds(BaseModel):
    """The cuts of a step with their provenance: the step, the Jev model, the day of the fit, the
    number of cases it used, and `report`, the numbers that gave the cuts."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    step: str
    model: str
    fitted: str
    cases: int
    cuts: Mapping[str, Cut]
    report: Mapping[str, Any]

    @classmethod
    def load(cls, path: Path) -> Self:
        """The cuts in the JSON file `path`."""
        return cls.model_validate(json.loads(path.read_text(encoding="utf-8")))

    def fit_bar_problems(self) -> list[str]:
        """Return fit-bar violations (`>= 30` cases, `>= 10` per label, passing halves) (#4847)."""
        from devops_cli.roadmap.decision_table import fit_bar_problems_from_data

        return fit_bar_problems_from_data({"cases": self.cases, "report": self.report})


def band_of(probabilities: Mapping[str, float], cuts: Mapping[str, Cut]) -> Band:
    """The band for `probabilities`, one for each question of `cuts`. A question with no answer
    or with no cut raises `DecisionStepError`."""
    unknown = sorted(set(probabilities) - set(cuts))
    if unknown:
        raise DecisionStepError(MESSAGES.roadmap.decision_step_no_cut.format(names=unknown))
    missing = sorted(set(cuts) - set(probabilities))
    if missing:
        raise DecisionStepError(MESSAGES.roadmap.decision_step_no_answer.format(names=missing))
    if any(probabilities[name] >= cut.flag_at for name, cut in cuts.items()):
        return Band.FLAG
    if any(probabilities[name] >= cut.continue_below for name, cut in cuts.items()):
        return Band.REVIEW
    return Band.CONTINUE


def probabilities_of(response: DecisionResponse) -> dict[str, float]:
    """The probability of each yes/no answer of `response`, by question name."""
    return {
        name: answer.noul
        for name, answer in response.answers.items()
        if isinstance(answer, NoulAnswer)
    }


async def _decide_closing(
    request: DecisionRequest, decider: DecisionModel[Any], options: DecisionModelSettings, own: bool
) -> DecisionResponse:
    """One request on this loop. A model that this request built closes its client on this loop,
    so the next request does not meet a closed loop (#4319)."""
    try:
        async with decider:
            return await decider.decide(request, options)
    finally:
        client = getattr(decider, "client", None)
        if own and isinstance(client, httpx2.AsyncClient):
            await client.aclose()


async def _decide_one(
    request: DecisionRequest,
    model: DecisionModel[Any] | None,
    model_name: str,
    settings: Settings | None,
    timeout: float,
    slots: asyncio.Semaphore,
) -> DecisionResponse:
    """The one place that sends a request of a decision step. A model that this call builds from
    `model_name` serves this request only, and the call closes its client on the loop of the
    request (#4319). `timeout` bounds the whole request, so a request that does not end raises
    `TimeoutError` (#4513)."""
    from devops_cli.ai.jev import create_jev_model

    async with slots:
        decider = model or create_jev_model(model_name, settings=settings)
        options = cast(
            DecisionModelSettings,
            {**(getattr(decider, "settings", None) or {}), "timeout": timeout},
        )
        async with asyncio.timeout(timeout):
            return await _decide_closing(request, decider, options, own=model is None)


async def _decide_gathered(
    requests: Sequence[DecisionRequest],
    model: DecisionModel[Any] | None,
    model_name: str,
    settings: Settings | None,
    timeout: float,
) -> list[DecisionResponse]:
    slots = asyncio.Semaphore(CONST_ROADMAP_DECISION_STEP_CONCURRENCY)
    return list(
        await asyncio.gather(
            *(
                _decide_one(request, model, model_name, settings, timeout, slots)
                for request in requests
            )
        )
    )


def decide_all(
    requests: Sequence[DecisionRequest],
    *,
    model: DecisionModel[Any] | None = None,
    model_name: str = CONST_AI_JEV_MODEL,
    settings: Settings | None = None,
    timeout: float = CONST_ROADMAP_JEV_TIMEOUT_SECONDS,
) -> list[DecisionResponse]:
    """The responses of the decision model to `requests`, in order, sent at the same time on the
    blocking portal of the process. With no `model`, each request builds its own model, the one
    that `model_name` names, from `settings`. A request that takes longer than `timeout` seconds
    raises `TimeoutError`. The first error raises."""
    if not requests:
        return []
    from devops_cli.ai.jev import jev_portal

    return jev_portal().call(_decide_gathered, requests, model, model_name, settings, timeout)


async def adecide_all(
    requests: Sequence[DecisionRequest],
    *,
    model: DecisionModel[Any] | None = None,
    model_name: str = CONST_AI_JEV_MODEL,
    settings: Settings | None = None,
    timeout: float = CONST_ROADMAP_JEV_TIMEOUT_SECONDS,
) -> list[DecisionResponse]:
    """The responses of the decision model to `requests`, in order, awaited on the event loop of a
    caller that runs one. With no `model`, each request builds its own model, the one that
    `model_name` names, from `settings`. A request that takes longer than `timeout` seconds raises
    `TimeoutError`. The first error raises."""
    if not requests:
        return []
    return await _decide_gathered(requests, model, model_name, settings, timeout)


def _subject_item_number(subject: object) -> int | None:
    """Return integer roadmap item number from `subject`, or None when not an issue number."""
    if isinstance(subject, int) and not isinstance(subject, bool):
        return subject if subject > 0 else None
    if isinstance(subject, str):
        stripped = subject.strip().lstrip("#")
        if stripped.isdigit():
            val = int(stripped)
            return val if val > 0 else None
    return None


def jev_result_failure_class(exc: BaseException) -> Any:
    """Map a failed Jev decision error to the shared roadmap `FailureClass` taxonomy."""
    from devops_cli.roadmap.failure import FailureClass as JobFailureClass

    if isinstance(exc, TimeoutError):
        return JobFailureClass.TIMEOUT
    if isinstance(exc, ModelAPIError):
        return JobFailureClass.PROVIDER
    if isinstance(exc, UnexpectedModelBehavior | UserError | DecisionStepError):
        return JobFailureClass.PARSER
    return JobFailureClass.CI_INFRA


def log_jev_decision(
    point: str,
    *,
    item: object | None = None,
    answer: str | None = None,
    error: BaseException | None = None,
) -> None:
    """Log one `jev` attempt line through `log_job_result` without exposing question/answer text."""
    from devops_cli.roadmap.job_result import JevResult, RoadmapJob, log_job_result

    if error is None:
        log_job_result(
            RoadmapJob.JEV,
            "",
            _subject_item_number(item),
            JevResult.DECIDED.value,
            counts={"retries": 0},
            names={"point": point, "answer": answer or "none"},
        )
        return
    log_job_result(
        RoadmapJob.JEV,
        "",
        _subject_item_number(item),
        JevResult.FAILED_OPEN.value,
        failure=jev_result_failure_class(error),
        counts={"retries": 0},
        names={"point": point, "answer": "none"},
    )


__all__ = [
    "FAILED",
    "Band",
    "Cut",
    "CutsModelMismatchError",
    "DecisionStepError",
    "FailureClass",
    "SecretInDigestError",
    "Thresholds",
    "adecide_all",
    "band_of",
    "decide_all",
    "failure_class",
    "jev_result_failure_class",
    "log_jev_decision",
    "probabilities_of",
]
