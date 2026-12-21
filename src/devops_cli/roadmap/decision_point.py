"""Decision points (ADR 0044): a named place of a workflow that picks one band of a closed set.

A `DecisionPoint` holds the name of the point (`<area>.<what>`), its fixed questions, the evidence
builder that makes the digest from the input of the point, what each band does, the path of its
cuts file, its rule when a rule is proven, and whether it asks the decision model. A point is
defined beside its workflow, and `decision_registry.REGISTRY` lists every point.

A `ResolverChain` resolves a point in this order and stops at the first resolver that answers:

1. the rule of the point, a deterministic function of the digest;
2. the decision model that `ai.decision_model` names, with all questions in one request, and the
   cuts of the point (`decision_step.band_of`) for the band;
3. the fallback: no band, and the workflow does what it did before the point. An error of the
   request, a missing answer or cut, a digest that holds a secret, or a cuts file of another model
   than the model in use gives the fallback, and the log names the cause. The failed counter counts
   the class of the error. An error that `FAILED` does not name is a defect, so its log line also
   holds its trace. The chain loads the cuts of the point before the request, so no request goes
   to a model that the cuts do not cover.

`ResolverChain.decide` calls `Agent.run_sync`, so only a caller with no running event loop may call
it: `Agent.run_sync` on a running loop raises `RuntimeError`. A caller on a running loop uses
`ResolverChain.adecide`, which awaits `Agent.run` on that loop. Both write the same record and the
same count.

The mode of a point (`roadmap.decisions`) says what the band does: with `shadow` the chain runs and
the workflow acts as with `off`, and with `on` the band acts. `chain_of` gives no chain for the
mode `off`, nor for a point with no rule while no decision model is configured: then the point
sends no request, writes no record and counts nothing.

Each decision writes one decision record, a log line, one count of
`devops_cli_decision_point_total`, and one observation of
`devops_cli_decision_point_duration_seconds`, the seconds of its resolution under its point and
resolver. The workflow writes one outcome record with the identifier of
the decision when it knows the real result. `join` makes the labelled cases of the next fit
(`decision_fit.FitCase`) from the two lists of records. A point returns a band and never a text.
"""

from __future__ import annotations

import hashlib
import json
import logging
import re
import time
import uuid
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, replace
from enum import StrEnum
from functools import cached_property
from pathlib import Path
from typing import TYPE_CHECKING, Any, Final

from pydantic import BaseModel, ConfigDict, Field, ValidationError
from pydantic_ai.models.decision import DecisionQuestion, DecisionRequest, DecisionResponse

from devops_cli.ai.client.structured import StructuredReply, structured_output_type
from devops_cli.config.constants import CONST_ROADMAP_DECISION_POINT_MAX_SERIES
from devops_cli.exceptions.validation import ValidationError as DevOpsValidationError
from devops_cli.exceptions.validation import ValidationTypeError
from devops_cli.lang import MESSAGES
from devops_cli.roadmap.decision_fit import FitCase
from devops_cli.roadmap.decision_step import (
    FAILED,
    Band,
    CutsModelMismatchError,
    SecretInDigestError,
    StepDecision,
    Thresholds,
    adecide,
    band_of,
    decide,
    failure_class,
    log_jev_decision,
    probabilities_of,
)
from devops_cli.security.sanitizer import mask_secrets
from devops_cli.telemetry.instruments import (
    DECISION_POINT_DURATION,
    DECISION_POINT_FAILED_TOTAL,
    DECISION_POINT_TOTAL,
    emit,
    prime_counter,
)

if TYPE_CHECKING:
    from pydantic_ai.models.decision import DecisionModel

    from devops_cli.config.settings import Settings

logger = logging.getLogger(__name__)

# The band label of a decision that no resolver answered.
NO_BAND: Final[str] = "none"
# The start of the log line of a decision record and of an outcome record.
DECISION_PREFIX: Final[str] = "decision "
OUTCOME_PREFIX: Final[str] = "decision outcome "
_NAME: Final[re.Pattern[str]] = re.compile(r"[a-z][a-z0-9_]*\.[a-z][a-z0-9_]*")
_ERROR_CHARS: Final[int] = 300
_SHADOW_ERRORS: Final[tuple[type[BaseException], ...]] = (*FAILED, KeyError, TypeError, ValueError)


class Mode(StrEnum):
    """The mode of a point in `roadmap.decisions`. The value is a label of the metric."""

    OFF = "off"
    SHADOW = "shadow"
    RULE = "rule"
    ON = "on"


@dataclass(frozen=True)
class Guard:
    """Deterministic pre-check evaluated in order before rule and model (#4847)."""

    name: str
    allows: Callable[[dict[str, Any]], bool]


class Resolver(StrEnum):
    """The resolver that gave a decision. The value is a label of the metric."""

    RULE = "rule"
    MODEL = "model"
    FALLBACK = "fallback"


type Rule = Callable[[Mapping[str, Any]], Band | None]


def _model_target(name: str) -> str:
    """The model that a configured name sends its requests to: the name after a provider prefix
    such as `litellm:`, or the whole name when it has no prefix."""
    return name.partition(":")[2] or name


@dataclass(frozen=True)
class DecisionPoint[T]:
    """One decision point: `evidence` makes the digest from the input `T` of the point, `cuts` is
    the path of the data file of its fit (`Thresholds`), `rule` gives a band or None from the
    digest, and `asks_model` is false for a point whose rule meets its bar. `counts_only` says that
    the digest holds counts only, so its record may hold it. `timeout` bounds the request."""

    name: str
    questions: Mapping[str, DecisionQuestion]
    evidence: Callable[[T], dict[str, Any]]
    bands: Mapping[Band, str]
    cuts: Path
    rule: Rule | None = None
    asks_model: bool = True
    counts_only: bool = False
    timeout: float = 30.0
    guards: tuple[Guard, ...] = ()
    requires_fit_bar: bool = False
    supports_rule_mode: bool = False
    output_type: type[StructuredReply] | None = None

    def __post_init__(self) -> None:
        texts = MESSAGES.roadmap
        if not _NAME.fullmatch(self.name):
            raise DevOpsValidationError(texts.decision_point_name.format(name=self.name))
        if set(self.bands) != set(Band):
            raise DevOpsValidationError(texts.decision_point_bands.format(point=self.name))
        if not self.resolvers:
            raise DevOpsValidationError(texts.decision_point_no_resolver.format(point=self.name))
        if self.output_type is not None:
            try:
                structured_output_type(self.output_type)
            except ValidationTypeError as error:
                raise DevOpsValidationError(str(error)) from error

    @property
    def resolvers(self) -> tuple[Resolver, ...]:
        """The resolvers of the point besides the fallback, in the order of the chain."""
        return (
            *((Resolver.RULE,) if self.rule else ()),
            *((Resolver.MODEL,) if self.asks_model else ()),
        )

    def series(self) -> frozenset[tuple[str, str, str, str]]:
        """The label sets (point, resolver, band, mode) that the point can count across modes."""
        modes = (Mode.SHADOW.value, Mode.ON.value)
        answered = {
            (self.name, resolver.value, band.value, mode)
            for resolver in self.resolvers
            for band in Band
            for mode in modes
        }
        fallbacks = {(self.name, Resolver.FALLBACK.value, NO_BAND, mode) for mode in modes}
        if self.supports_rule_mode:
            rule_mode = Mode.RULE.value
            answered |= {(self.name, Resolver.RULE.value, band.value, rule_mode) for band in Band}
            fallbacks.add((self.name, Resolver.FALLBACK.value, NO_BAND, rule_mode))
        return frozenset(answered | fallbacks)

    def thresholds(self) -> Thresholds:
        """The fitted cuts of the point, from its data file."""
        return Thresholds.load(self.cuts)

    def request(self, state: dict[str, Any]) -> DecisionRequest:
        """The one request of the point: the digest `state` and the questions. A digest that holds
        a secret raises `SecretInDigestError`, because the request leaves the cluster for the hosted
        model (SECURITY.md)."""
        text = json.dumps(state, ensure_ascii=False, default=str)
        if mask_secrets(text) != text:
            raise SecretInDigestError(
                MESSAGES.roadmap.decision_point_secret.format(point=self.name)
            )
        return DecisionRequest(state=state, questions=dict(self.questions))


class DecisionRecord(BaseModel):
    """The record of one decision: the identifier (point, subject and a time-ordered UUID), the
    mode, the resolver, the band (None for the fallback), the model that answered, the day of the
    fit of the cuts, the answers, the questions at their flag cut, and the digest. A digest of text
    is in the record as a SHA-256 hash only."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    id: str
    point: str
    subject: str
    mode: Mode
    resolver: Resolver
    band: Band | None
    rule_band: Band | None = None
    model_band: Band | None = None
    guard: str | None = None
    model: str = ""
    cuts: str = ""
    answers: dict[str, float] = Field(default_factory=dict)
    flagged: list[str] = Field(default_factory=list)
    digest: dict[str, Any] | None = None
    digest_sha256: str = ""
    trial: str | None = None
    candidate: str | None = None
    candidate_band: Band | None = None

    @property
    def acts(self) -> bool:
        """Whether the band acts: `on` with any band, or `rule` when resolver is `rule`."""
        if self.band is None:
            return False
        if self.mode is Mode.ON:
            return True
        return self.mode is Mode.RULE and self.resolver is Resolver.RULE

    def line(self) -> str:
        """The log line of the record."""
        return DECISION_PREFIX + self.model_dump_json()


class OutcomeRecord(BaseModel):
    """The real result of a decision: whether the costly path had to run (`must_run`), how much a
    skip of the case loses (`weight`), and a short label of the result."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    id: str
    point: str
    must_run: bool
    weight: int = Field(ge=0)
    result: str

    def line(self) -> str:
        """The log line of the record."""
        return OUTCOME_PREFIX + self.model_dump_json()


@dataclass(frozen=True)
class _Resolved:
    """What a resolver gave: the resolver, the band, the rule/model bands, failing guard name,
    the day of the cuts, the flagged questions and the model name of the answer."""

    resolver: Resolver
    band: Band | None = None
    cuts: str = ""
    flagged: tuple[str, ...] = ()
    model: str = ""
    rule_band: Band | None = None
    model_band: Band | None = None
    guard: str | None = None
    trial: str | None = None
    candidate: str | None = None
    candidate_band: Band | None = None


class ResolverChain[T]:
    """The chain of one point in one mode. `model_name` is the decision model, empty for none; a
    test gives `model`, which then answers in place of a model built from `settings`."""

    def __init__(
        self,
        point: DecisionPoint[T],
        mode: Mode,
        *,
        model_name: str = "",
        model: DecisionModel[Any] | None = None,
        candidate_model: DecisionModel[Any] | None = None,
        settings: Settings | None = None,
    ) -> None:
        if mode is Mode.OFF:
            raise DevOpsValidationError(
                MESSAGES.roadmap.decision_point_off.format(point=point.name)
            )
        self.point = point
        self.mode = mode
        self._model_name = model_name if point.asks_model else ""
        self._model = model
        self._candidate_model = candidate_model
        self._settings = settings
        if point.rule is None and not self._model_name:
            raise DevOpsValidationError(
                MESSAGES.roadmap.decision_point_no_resolver.format(point=point.name)
            )

    @cached_property
    def _thresholds(self) -> Thresholds:
        return self.point.thresholds()

    def decide(self, given: T, *, subject: object) -> DecisionRecord:
        """The decision for `given`, the input of the point for `subject` (the item or the run). It
        calls `Agent.run_sync`, so it must not run in a thread with a running event loop: a caller
        on a running loop uses `adecide`. It writes the decision record, the count and the
        duration, and it never raises an error of the model."""
        started = time.perf_counter()
        state: dict[str, Any] = {}
        answers: dict[str, float] = {}
        try:
            state = self.point.evidence(given)
            resolved = self._resolve(state, answers, subject=subject)
        except FAILED as exc:
            logger.warning(self._failure_line(subject, exc))
            resolved = self._failed(exc)
        except Exception as exc:
            # `FAILED` does not name this error, so it is a defect and the log keeps its trace.
            logger.warning(self._failure_line(subject, exc), exc_info=exc)
            resolved = self._failed(exc)
        return self._counted(subject, state, resolved, answers, started)

    async def adecide(self, given: T, *, subject: object) -> DecisionRecord:
        """The decision for `given`, awaited on the running event loop of the caller. It
        writes the decision record, the count and the duration, and it never raises an error of
        the model."""
        started = time.perf_counter()
        state: dict[str, Any] = {}
        answers: dict[str, float] = {}
        try:
            state = self.point.evidence(given)
            resolved = await self._aresolve(state, answers, subject=subject)
        except FAILED as exc:
            logger.warning(self._failure_line(subject, exc))
            resolved = self._failed(exc)
        except Exception as exc:
            # `FAILED` does not name this error, so it is a defect and the log keeps its trace.
            logger.warning(self._failure_line(subject, exc), exc_info=exc)
            resolved = self._failed(exc)
        return self._counted(subject, state, resolved, answers, started)

    def record_model_observation(
        self,
        given: T,
        *,
        subject: object,
        probabilities: Mapping[str, float],
        model_name: str,
        started: float,
    ) -> DecisionRecord:
        """Record pre-fetched model probabilities through the chain and emit metrics (#5275)."""
        state = self.point.evidence(given)
        answers: dict[str, float] = {}
        try:
            if self.mode is not Mode.RULE:
                self._check_cuts_model()
            decision = StepDecision(probabilities=dict(probabilities), model_name=model_name)
            resolved = self._finish_model_attempt(decision, answers, subject)
        except FAILED as exc:
            logger.warning(self._failure_line(subject, exc))
            resolved = self._failed(exc)
        return self._counted(subject, state, resolved, answers, started)

    def record_observation_failure(
        self,
        given: T,
        *,
        subject: object,
        error: BaseException,
        started: float,
    ) -> DecisionRecord:
        """Record a failed model observation and emit fallback/failure metrics (#5275)."""
        state = self.point.evidence(given)
        logger.warning(self._failure_line(subject, error))
        resolved = self._failed(error)
        return self._counted(subject, state, resolved, {}, started)

    def _failure_line(self, subject: object, exc: BaseException) -> str:
        """The log line of an error of the chain: the point, the subject and the cause."""
        return MESSAGES.roadmap.decision_point_failed.format(
            point=self.point.name,
            subject=subject,
            error=f"{type(exc).__name__}: {exc}"[:_ERROR_CHARS],
        )

    def _failed(self, exc: BaseException) -> _Resolved:
        """The fallback of an error of the chain, with its class in the failed counter. The caller
        logs the cause, and the trace of an error that `FAILED` does not name."""
        emit(
            DECISION_POINT_FAILED_TOTAL,
            1,
            {"point": self.point.name, "error": failure_class(exc).value},
        )
        return _Resolved(Resolver.FALLBACK)

    def _counted(
        self,
        subject: object,
        state: dict[str, Any],
        resolved: _Resolved,
        answers: dict[str, float],
        started: float,
    ) -> DecisionRecord:
        """The record of the decision, its log line, its one count and its duration, which
        `started` opened at `time.perf_counter`."""
        record = self._record(
            f"{self.point.name}/{subject}/{uuid.uuid7()}", subject, state, resolved, answers
        )
        logger.info(record.line())
        emit(
            DECISION_POINT_TOTAL,
            1,
            {
                "point": self.point.name,
                "resolver": record.resolver.value,
                "band": record.band.value if record.band else NO_BAND,
                "mode": self.mode.value,
            },
        )
        emit(
            DECISION_POINT_DURATION,
            time.perf_counter() - started,
            {"point": self.point.name, "resolver": record.resolver.value},
        )
        return record

    def _failed_guard(self, state: dict[str, Any]) -> _Resolved | None:
        """Evaluate ordered guards before rule and model; stop at the first failure (#4847)."""
        for guard in self.point.guards:
            if not guard.allows(state):
                return _Resolved(Resolver.FALLBACK, guard=guard.name)
        return None

    def _prepare_model_call(self, state: dict[str, Any]) -> DecisionRequest:
        """Validate cuts and fit bar when needed and return the decision request."""
        if self.mode is not Mode.RULE:
            self._check_cuts_model()
            if self.mode is Mode.ON and self.point.requires_fit_bar:
                problems = self._thresholds.fit_bar_problems()
                if problems:
                    raise FileNotFoundError(
                        MESSAGES.roadmap.decision_point_fit_bar.format(
                            point=self.point.name, problems="; ".join(problems)
                        )
                    )
        return self.point.request(state)

    def _finish_model_attempt(
        self,
        response: StepDecision | DecisionResponse,
        answers: dict[str, float],
        subject: object,
    ) -> _Resolved:
        resolved = self._after_response(response, answers)
        band_name = resolved.band.value if resolved.band is not None else NO_BAND
        log_jev_decision(self.point.name, item=subject, answer=band_name)
        return resolved

    def _resolve(
        self, state: dict[str, Any], answers: dict[str, float], *, subject: object = None
    ) -> _Resolved:
        """Evaluate guards, then rule, then decision model via `Agent.run_sync`."""
        if (blocked := self._failed_guard(state)) is not None:
            return blocked
        if (started := self._started(state)) is not None:
            return started
        req = self._prepare_model_call(state)
        try:
            response = decide(
                req,
                model=self._model,
                model_name=self._model_name,
                settings=self._settings,
                timeout=self.point.timeout,
                output_type=self.point.output_type,
            )
            resolved = self._finish_model_attempt(response, answers, subject)
            return self._with_shadow_candidate(req, resolved)
        except BaseException as exc:
            log_jev_decision(self.point.name, item=subject, error=exc)
            raise

    async def _aresolve(
        self, state: dict[str, Any], answers: dict[str, float], *, subject: object = None
    ) -> _Resolved:
        """Evaluate guards, then rule, then decision model on the caller's event loop."""
        if (blocked := self._failed_guard(state)) is not None:
            return blocked
        if (started := self._started(state)) is not None:
            return started
        req = self._prepare_model_call(state)
        try:
            response = await adecide(
                req,
                model=self._model,
                model_name=self._model_name,
                settings=self._settings,
                timeout=self.point.timeout,
                output_type=self.point.output_type,
            )
            resolved = self._finish_model_attempt(response, answers, subject)
            return await self._awith_shadow_candidate(req, resolved)
        except BaseException as exc:
            log_jev_decision(self.point.name, item=subject, error=exc)
            raise

    def _shadow_trial_entry(self) -> tuple[str, str] | None:
        """Return `(trial_name, candidate_model)` when a `shadow` trial applies here (#5177)."""
        if self._settings is None:
            return None
        from devops_cli.roadmap.model_trials import active_shadow_trial

        trial = active_shadow_trial(self._settings.roadmap.model_trials, self.point.name)
        return None if trial is None else (trial.trial_name, trial.candidate)

    def _finish_shadow_candidate(
        self,
        trial_name: str,
        candidate_name: str,
        cand_resp: StepDecision | DecisionResponse | None,
        resolved: _Resolved,
    ) -> _Resolved:
        """Score candidate response without acting on it and attach trial metadata (#5177)."""
        cand_band: Band | None = None
        if cand_resp is not None:
            try:
                cand_answers = probabilities_of(cand_resp)
                cand_band = band_of(cand_answers, self._thresholds.cuts)
            except _SHADOW_ERRORS as exc:
                logger.warning("Shadow candidate scoring failed for %s: %s", trial_name, exc)
        from devops_cli.roadmap.job_result import record_attempt_trial

        record_attempt_trial(
            trial_name,
            model=resolved.model or self._model_name,
            current_band=resolved.band.value if resolved.band is not None else None,
            candidate_band=cand_band.value if cand_band is not None else None,
        )
        return replace(
            resolved,
            trial=trial_name,
            candidate=candidate_name,
            candidate_band=cand_band,
        )

    def _with_shadow_candidate(self, req: DecisionRequest, resolved: _Resolved) -> _Resolved:
        entry = self._shadow_trial_entry()
        if entry is None:
            return resolved
        trial_name, candidate_name = entry
        cand_resp: StepDecision | DecisionResponse | None = None
        try:
            cand_resp = decide(
                req,
                model=self._candidate_model,
                model_name=candidate_name,
                settings=self._settings,
                timeout=self.point.timeout,
                output_type=self.point.output_type,
            )
        except _SHADOW_ERRORS as exc:
            logger.warning(
                "Shadow candidate failed for %s (%s): %s", trial_name, candidate_name, exc
            )
        return self._finish_shadow_candidate(trial_name, candidate_name, cand_resp, resolved)

    async def _awith_shadow_candidate(self, req: DecisionRequest, resolved: _Resolved) -> _Resolved:
        entry = self._shadow_trial_entry()
        if entry is None:
            return resolved
        trial_name, candidate_name = entry
        cand_resp: StepDecision | DecisionResponse | None = None
        try:
            cand_resp = await adecide(
                req,
                model=self._candidate_model,
                model_name=candidate_name,
                settings=self._settings,
                timeout=self.point.timeout,
                output_type=self.point.output_type,
            )
        except _SHADOW_ERRORS as exc:
            logger.warning(
                "Shadow candidate failed for %s (%s): %s", trial_name, candidate_name, exc
            )
        return self._finish_shadow_candidate(trial_name, candidate_name, cand_resp, resolved)

    def _check_cuts_model(self) -> None:
        """Refuse the cuts of another model than the model in use, before any request goes to that
        model. It raises `CutsModelMismatchError`, so the chain gives the fallback with no
        request."""
        fitted = self._thresholds
        target = _model_target(self._model_name)
        if fitted.model != target:
            raise CutsModelMismatchError(
                MESSAGES.roadmap.decision_point_cuts_model.format(
                    point=self.point.name, cuts=fitted.model, model=target
                )
            )

    def _started(self, state: dict[str, Any]) -> _Resolved | None:
        """The decision that the rule or the fallback gives, or None when the model answers."""
        if self.point.rule is not None and (band := self.point.rule(state)) is not None:
            return _Resolved(Resolver.RULE, band, rule_band=band)
        return None if self._model_name else _Resolved(Resolver.FALLBACK)

    def _after_response(
        self, response: StepDecision | DecisionResponse, answers: dict[str, float]
    ) -> _Resolved:
        """Record model answers; in `rule` mode keep `model_band=None` without cuts (#4847)."""
        if self.mode is Mode.RULE:
            answers.update(probabilities_of(response))
            return _Resolved(
                Resolver.FALLBACK,
                band=None,
                model=response.model_name,
                model_band=None,
            )
        return self._banded(response, answers)

    def _banded(
        self, response: StepDecision | DecisionResponse, answers: dict[str, float]
    ) -> _Resolved:
        """The decision of the model: its answers go into `answers`, and the cuts of the point give
        the band and the flagged questions. The record names the model of the answer, the dated
        snapshot that served the request."""
        answers.update(probabilities_of(response))
        fitted = self._thresholds
        band = band_of(answers, fitted.cuts)
        flagged = tuple(name for name, cut in fitted.cuts.items() if answers[name] >= cut.flag_at)
        return _Resolved(
            Resolver.MODEL,
            band,
            fitted.fitted,
            flagged,
            model=response.model_name,
            model_band=band,
        )

    def _record(
        self,
        identifier: str,
        subject: object,
        state: dict[str, Any],
        resolved: _Resolved,
        answers: dict[str, float],
    ) -> DecisionRecord:
        text = json.dumps(state, ensure_ascii=False, sort_keys=True, default=str)
        configured = self._model_name if answers or resolved.resolver is Resolver.MODEL else ""
        return DecisionRecord(
            id=identifier,
            point=self.point.name,
            subject=str(subject),
            mode=self.mode,
            resolver=resolved.resolver,
            band=resolved.band,
            rule_band=resolved.rule_band,
            model_band=resolved.model_band,
            guard=resolved.guard,
            model=resolved.model or configured,
            cuts=resolved.cuts,
            answers=answers,
            flagged=list(resolved.flagged),
            digest=state if self.point.counts_only and mask_secrets(text) == text else None,
            digest_sha256=hashlib.sha256(text.encode()).hexdigest(),
            trial=resolved.trial,
            candidate=resolved.candidate,
            candidate_band=resolved.candidate_band,
        )


def chain_of[T](
    point: DecisionPoint[T],
    settings: Settings,
    *,
    model: DecisionModel[Any] | None = None,
    candidate_model: DecisionModel[Any] | None = None,
) -> ResolverChain[T] | None:
    """The chain of `point` under `settings`, or None when the point does not run: its mode in
    `roadmap.decisions` is `off`, or it has no rule while no decision model can answer it."""
    mode = Mode(settings.roadmap.decisions.get(point.name, Mode.OFF))
    model_name = settings.ai.decision_model if point.asks_model else ""
    if mode is Mode.OFF or (point.rule is None and not model_name):
        return None
    return ResolverChain(
        point,
        mode,
        model_name=model_name,
        model=model,
        candidate_model=candidate_model,
        settings=settings,
    )


def record_outcome_of(
    decision_id: str, point: str, *, must_run: bool, weight: int, result: str
) -> OutcomeRecord:
    """Write the outcome record of the decision `decision_id` of `point` and return it. A run that
    ends the work reads the identifier from the job record, so it holds no `DecisionRecord`."""
    outcome = OutcomeRecord(
        id=decision_id, point=point, must_run=must_run, weight=weight, result=result
    )
    logger.info(outcome.line())
    return outcome


def record_outcome(
    decision: DecisionRecord, *, must_run: bool, weight: int, result: str
) -> OutcomeRecord:
    """Write the outcome record of `decision` and return it."""
    return record_outcome_of(
        decision.id, decision.point, must_run=must_run, weight=weight, result=result
    )


def parse_record(line: str) -> DecisionRecord | OutcomeRecord | None:
    """The record that the log line `line` holds, or None for any other line."""
    kinds: tuple[tuple[str, type[DecisionRecord] | type[OutcomeRecord]], ...] = (
        (OUTCOME_PREFIX, OutcomeRecord),
        (DECISION_PREFIX, DecisionRecord),
    )
    for prefix, kind in kinds:
        if line.startswith(prefix):
            try:
                return kind.model_validate_json(line.removeprefix(prefix))
            except ValidationError:
                return None
    return None


@dataclass(frozen=True)
class LabelledCase:
    """A decision with its real outcome."""

    decision: DecisionRecord
    outcome: OutcomeRecord

    def fit_case(self) -> FitCase:
        """The case for the fit of the cuts: the answers and the label of the outcome."""
        return FitCase(
            self.decision.id,
            dict(self.decision.answers),
            must_run=self.outcome.must_run,
            weight=self.outcome.weight,
        )


@dataclass(frozen=True)
class Join:
    """The decisions with an outcome, and the decisions with none."""

    cases: tuple[LabelledCase, ...]
    unmatched: tuple[DecisionRecord, ...]

    def fit_cases(self) -> list[FitCase]:
        """The labelled cases that hold answers of the model, for the next fit."""
        return [case.fit_case() for case in self.cases if case.decision.answers]


def join(decisions: Iterable[DecisionRecord], outcomes: Iterable[OutcomeRecord]) -> Join:
    """Join each decision with the outcome of its identifier. A decision with no outcome stays out
    of the cases."""
    by_id = {outcome.id: outcome for outcome in outcomes}
    cases: list[LabelledCase] = []
    unmatched: list[DecisionRecord] = []
    for decision in decisions:
        outcome = by_id.get(decision.id)
        if outcome is None:
            unmatched.append(decision)
        else:
            cases.append(LabelledCase(decision, outcome))
    return Join(tuple(cases), tuple(unmatched))


class Registry:
    """The decision points by name. It refuses a name given two times and a catalogue whose label
    sets are more than `CONST_ROADMAP_DECISION_POINT_MAX_SERIES`."""

    def __init__(self, points: Iterable[DecisionPoint[Any]]) -> None:
        self._points: dict[str, DecisionPoint[Any]] = {}
        for point in points:
            if point.name in self._points:
                raise DevOpsValidationError(
                    MESSAGES.roadmap.decision_point_twice.format(point=point.name)
                )
            self._points[point.name] = point
        count = self.series_count
        if count > CONST_ROADMAP_DECISION_POINT_MAX_SERIES:
            raise DevOpsValidationError(
                MESSAGES.roadmap.decision_point_series.format(
                    count=count, bound=CONST_ROADMAP_DECISION_POINT_MAX_SERIES
                )
            )

    @property
    def names(self) -> tuple[str, ...]:
        """The names of the points, sorted."""
        return tuple(sorted(self._points))

    @property
    def series_count(self) -> int:
        """The label sets that all points together can count."""
        return sum(len(point.series()) for point in self._points.values())

    def point(self, name: str) -> DecisionPoint[Any]:
        """The point of `name`."""
        return self._points[name]


def prime_decision_point_counters(registry: Registry) -> None:
    """Send a zero sample of `devops_cli_decision_point_total` for each label set that the points
    of `registry` can count. The Service sends it when it starts, before the first decision, so
    each series exists before a decision of its label set (#10779)."""
    prime_counter(
        DECISION_POINT_TOTAL,
        (
            {"point": point, "resolver": resolver, "band": band, "mode": mode}
            for name in registry.names
            for point, resolver, band, mode in registry.point(name).series()
        ),
    )


__all__ = [
    "DECISION_PREFIX",
    "NO_BAND",
    "OUTCOME_PREFIX",
    "DecisionPoint",
    "DecisionRecord",
    "Guard",
    "Join",
    "LabelledCase",
    "Mode",
    "OutcomeRecord",
    "Registry",
    "Resolver",
    "ResolverChain",
    "Rule",
    "chain_of",
    "join",
    "parse_record",
    "prime_decision_point_counters",
    "record_outcome",
    "record_outcome_of",
]
