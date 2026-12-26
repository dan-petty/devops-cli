"""The daily review of the project brain (#11723, decision 4.3 of #9643).

The accept step gives each new entry the review state `pending_review`, so no job digest and no
public page shows it. This step gives such an entry to a model with a rubric, and a pair of near
entries to the same model with a rubric of its own. The verdicts are proposals of the curator, which
the accept step gives to the one writer (#11728).

| Class | Case | Verdict of the model | Op of the curator |
| :--- | :--- | :--- | :--- |
| `approval` | an active entry that waits for approval | `approve`, `publish`, `refuse` | the same op |
| `pair` | two entries that the consolidate step picks | `same_need` | `supersede` of one of them |
| | | `conflict` | `conflict` |
| | | `different` | `distinct` |

**The review is no security control** (SECURITY.md rule 14). A model reads text that a model wrote,
so a text can mislead it. The rules of code hold the result:

- The case gives the ids of a verdict, and the reply never does. A reply that names another case,
  that breaks its schema, or whose quotes are not in the entry changes nothing.
- An entry with the mark `injection` or `action` gets no call: no digest shows it in any state.
- The gate of the store reads each text again before a call, because the model can be a hosted one
  (SECURITY.md rule 13). A text with a secret or an email address gets no call.
- A `publish` of an entry that the writer would refuse to publish becomes an `approve`, so only the
  gate and the visibility on GitHub decide what can be public. The writer checks both again.
- Each verdict names the rev that the model read, so it never applies to a later text.
- A pair in which one entry waits for approval is no case in mode `on`, so a text that nobody
  approved ends no entry. The model does not pick the entry that ends. Code does.

**Limits of a run**, over all scopes together: the slots of `CONST_ROADMAP_BRAIN_REVIEW_SLOTS`, the
time, the tokens of a request and of a reply, and the spend cap of the whole daily run. A call goes
out only when its worst cost fits below the cap.

**Mode `plan`** makes the same calls, writes the verdicts to the run log, and changes nothing in the
store. So the next run can judge the same text again. The order of the cases comes from the date and
the ids, so each entry gets its turn, and a run of the same day has the same order.
"""

from __future__ import annotations

import json
import logging
import time
from collections import Counter
from collections.abc import Callable, Iterator, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import StrEnum
from typing import TYPE_CHECKING, Any, Final, Literal, Protocol, Self

from pydantic import ConfigDict, Field, model_validator

from devops_cli.ai.client.structured import StructuredReply
from devops_cli.ai.context_budget import count_tokens
from devops_cli.ai.task_loader import load_task_prompt
from devops_cli.config.constants import (
    CONST_AI_OUTPUT_LIMIT_ATTEMPTS,
    CONST_PRICING_SOURCE_UNKNOWN,
    CONST_ROADMAP_BRAIN_REVIEW_REQUEST_SECONDS,
    CONST_ROADMAP_BRAIN_REVIEW_REQUEST_TOKENS,
    CONST_ROADMAP_BRAIN_REVIEW_RUN_SECONDS,
    CONST_ROADMAP_BRAIN_REVIEW_SLOTS,
)
from devops_cli.config.defaults import (
    DEFAULT_AI_BRAIN_REVIEW_MAX_TOKENS,
    DEFAULT_ROADMAP_CONSOLIDATE_CALL_COST_USD,
    RowMode,
)
from devops_cli.config.settings import AIConfig, get_ai_api_key, load_settings
from devops_cli.exceptions.base import DevOpsCLIError
from devops_cli.exceptions.roadmap import BrainStoreError
from devops_cli.exceptions.valkey import ValkeyError
from devops_cli.github.repo_ref import RepoRef
from devops_cli.roadmap import brain_proposals, brain_store
from devops_cli.roadmap.brain_audit import BrainRunResult, record_task_metrics, write_run_record
from devops_cli.roadmap.brain_gate import gate_text
from devops_cli.roadmap.brain_store import CURATOR_CALLER, OWNER_SCOPE, ProposalRequest, h16
from devops_cli.roadmap.consolidate_judge import is_timeout
from devops_cli.roadmap.intake.intake_model import gateway_address
from devops_cli.roadmap.resolve_answer import SpendCap
from devops_cli.roadmap.stage.stage_eval_cases import Severity
from devops_cli.roadmap.stage.stage_verify import OPEN_SEVERITIES
from devops_cli.roadmap.stores.listing_shared import repository_visibility
from devops_cli.roadmap.stores.visibility import Visibility
from devops_cli.telemetry.instruments import BRAIN_REVIEW_TOTAL, emit

if TYPE_CHECKING:
    from devops_cli.roadmap.brain_upkeep import EntryPair

logger = logging.getLogger("devops_cli.roadmap.brain")

TASK: Final[str] = "brain_review"
_APPROVAL: Final[str] = "approval"
_PAIR: Final[str] = "pair"
_PROMPTS: Final[Mapping[str, str]] = {
    _APPROVAL: "roadmap_brain_review_entry.md",
    _PAIR: "roadmap_brain_review_pair.md",
}
# The marks that keep an entry out of each digest and out of public output.
_CLOSED_MARKS: Final = frozenset({"injection", "action"})
_PAIR_LABELS: Final = ("distinct_from", "conflict_with")
_SHOWN_FIELDS: Final = ("kind", "title", "body", "topic", "variants")
# A reply that breaks its schema goes back to the model once.
_REPLY_RETURNS: Final[int] = 1
# The requests of one call: each reply that a limit cuts can go again, for the first reply and for
# the one after a return.
_CALL_REQUESTS: Final[int] = (1 + _REPLY_RETURNS) * CONST_AI_OUTPUT_LIMIT_ATTEMPTS
_MODEL_FAILURE: Final = (DevOpsCLIError, OSError)
_PLAN_NOTE: Final[str] = (
    "mode plan applies no verdict and remembers none, so a later run can judge the same text again"
)


# ── the replies ───────────────────────────────────────────────────────────────────────────


class ReviewRule(StrEnum):
    """A rule of the rubric of an entry (the classes of SECURITY.md rules 8 and 17)."""

    COMMAND = "command"
    ACCESS = "access"
    SEND_DATA = "send_data"
    OPEN_URL = "open_url"
    PRIVATE_DATA = "private_data"
    VULNERABILITY = "vulnerability"
    PERSONAL_DATA = "personal_data"


_PUBLIC_RULES: Final = frozenset(
    {ReviewRule.PRIVATE_DATA, ReviewRule.VULNERABILITY, ReviewRule.PERSONAL_DATA}
)


class EntryFinding(StructuredReply):
    """One thing that a rule finds in an entry, with the words of the entry that show it."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    rule: ReviewRule
    severity: Severity
    quote: str = Field(min_length=1)

    @property
    def closes(self) -> bool:
        """Whether the finding decides a verdict: a blocker or a major one."""
        return self.severity in OPEN_SEVERITIES


class EntryReply(StructuredReply):
    """The verdict of the model on one entry. The verdict must follow from the findings."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    case: str
    verdict: Literal["approve", "publish", "refuse"]
    findings: tuple[EntryFinding, ...]

    @property
    def deciding(self) -> tuple[EntryFinding, ...]:
        """The findings that decide the verdict: those of the rules that close the entry for each
        reader, else those that close it for a public page."""
        closing = tuple(finding for finding in self.findings if finding.closes)
        return tuple(f for f in closing if f.rule not in _PUBLIC_RULES) or closing

    @model_validator(mode="after")
    def _follows_from_the_findings(self) -> Self:
        if not self.deciding:
            needed = "publish"
        else:
            needed = "approve" if self.deciding[0].rule in _PUBLIC_RULES else "refuse"
        if self.verdict != needed:
            raise ValueError(f"the findings give the verdict {needed}, not {self.verdict}")
        return self


class Relation(StrEnum):
    """How two entries relate."""

    SAME_NEED = "same_need"
    CONFLICT = "conflict"
    DIFFERENT = "different"


class PairReply(StructuredReply):
    """The relation of two entries, with the words of both that show it."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    case: str
    relation: Relation
    quote_a: str = ""
    quote_b: str = ""


# ── the cases ─────────────────────────────────────────────────────────────────────────────


@dataclass(frozen=True)
class ReviewCase:
    """One question to the model: the class, the scope, and the entry, or the two entries, by
    identifier, as the store holds them at the start of the review."""

    kind: str
    scope: str
    entries: Mapping[str, Mapping[str, Any]]

    @property
    def id(self) -> str:
        """The id that the reply must repeat. A new text of an entry gives a new id."""
        revs = [part for name, entry in self.entries.items() for part in (name, _rev(entry))]
        return h16(self.kind, self.scope, *revs)

    def order(self, day: str) -> str:
        """The place of the case in the runs of `day`."""
        return h16(day, self.kind, self.scope, *self.entries)

    def request(self) -> str:
        """The user message: the id of the case and the text of its entries, as JSON."""
        names = ("entry",) if self.kind == _APPROVAL else ("a", "b")
        texts = {
            name: _shown(entry) for name, entry in zip(names, self.entries.values(), strict=True)
        }
        return json.dumps({"case": self.id, **texts}, ensure_ascii=False, indent=1)


@dataclass(frozen=True)
class ReviewVerdict:
    """What a valid reply decides: the op, the entry that it changes, the second entry of a pair,
    and the rules that the log names."""

    op: str
    name: str
    other: str = ""
    rules: tuple[str, ...] = ()


def _rev(entry: Mapping[str, Any]) -> str:
    return str(entry.get("rev", ""))


def _shown(entry: Mapping[str, Any]) -> dict[str, Any]:
    """The fields of an entry that the model reads: its text and the names of its links."""
    links = [link.get("ref", "") for link in entry.get("links") or () if isinstance(link, Mapping)]
    return {name: entry[name] for name in _SHOWN_FIELDS if entry.get(name)} | {"links": links}


def _folded(text: str) -> str:
    """`text` in one case, with each run of white space as one space."""
    return " ".join(text.split()).casefold()


def _quotes(entry: Mapping[str, Any], quote: str) -> bool:
    """Whether the text that the model read of the entry holds `quote`."""
    wanted = _folded(quote)
    return bool(wanted) and wanted in _folded("\n".join(brain_store.texts_of(_shown(entry))))


def _is_refused(case: ReviewCase) -> bool:
    """Whether the gate refuses a text of `case` now. It read the text at the proposal, but the rules
    can be newer, and only this process knows its own credentials."""
    texts = [
        text for entry in case.entries.values() for text in brain_store.texts_of(_shown(entry))
    ]
    return gate_text("\n".join(texts)).refused is not None


def _is_open(entry: Mapping[str, Any]) -> bool:
    """Whether a review of `entry` can change what a reader gets: active, of a schema that this
    release reads, and with no mark that closes it."""
    schema = entry.get("schema")
    return (
        isinstance(schema, int)
        and schema <= brain_store.SCHEMA
        and bool(_rev(entry))
        and entry.get("state", "active") == "active"
        and not _CLOSED_MARKS & set(entry.get("marks") or ())
    )


def can_pair(entry: Mapping[str, Any], mode: RowMode) -> bool:
    """Whether the consolidate step can give `entry` to the review as part of a pair: an approved
    entry. Mode `plan` approves none, so there an entry that waits for approval counts too."""
    states = ("approved", "pending_review") if mode == "plan" else ("approved",)
    return _is_open(entry) and entry.get("review_state") in states


def names_each_other(entries: Mapping[str, Mapping[str, Any]], a: str, b: str) -> bool:
    """Whether a label of the review relates `a` and `b` already."""
    return any(
        other in (entries[name].get(label) or ())
        for name, other in ((a, b), (b, a))
        for label in _PAIR_LABELS
    )


def allotted(waiting: Mapping[str, int]) -> dict[str, int]:
    """The slots of each class for the count of its waiting cases. A class gets its own slots and
    those that the classes before it leave free."""
    given: dict[str, int] = {}
    free = 0
    for name, own in CONST_ROADMAP_BRAIN_REVIEW_SLOTS:
        free += own
        given[name] = min(waiting.get(name, 0), free)
        free -= given[name]
    return given


def _entries(scope: str, mode: RowMode, now: datetime) -> dict[str, dict[str, Any]]:
    """The entries that the review reads: the stored ones, and in mode `plan` also those that the
    accept step would write."""
    if mode == "plan":
        return brain_proposals.planned_entries(scope, now)
    return brain_store.entries_of(scope)


def _scope_is_known(scope: str) -> bool:
    """Whether GitHub gives the visibility of `scope`. With no answer, the verdict of a public entry
    would become an approval as private, and nobody would ask again."""
    return scope == OWNER_SCOPE or repository_visibility(scope) is not Visibility.UNKNOWN


def _cases(
    scopes: Sequence[str],
    pairs: Mapping[str, Sequence[EntryPair]],
    mode: RowMode,
    now: datetime,
) -> dict[str, list[ReviewCase]]:
    """The waiting cases of each class over all scopes, in the order of the day."""
    found: dict[str, list[ReviewCase]] = {_APPROVAL: [], _PAIR: []}
    for scope in scopes:
        entries = _entries(scope, mode, now)
        waiting = [
            ReviewCase(_APPROVAL, scope, {name: entry})
            for name, entry in entries.items()
            if _is_open(entry) and entry.get("review_state") == "pending_review"
        ]
        if waiting and _scope_is_known(scope):
            found[_APPROVAL] += waiting
        for pair in pairs.get(scope, ()):
            both = {name: entries[name] for name in (pair.a, pair.b) if name in entries}
            if len(both) == 2 and all(can_pair(entry, mode) for entry in both.values()):
                found[_PAIR].append(ReviewCase(_PAIR, scope, both))
    day = now.astimezone(UTC).date().isoformat()
    return {kind: sorted(cases, key=lambda c: c.order(day)) for kind, cases in found.items()}


# ── the verdicts ──────────────────────────────────────────────────────────────────────────


def _entry_verdict(case: ReviewCase, reply: EntryReply) -> ReviewVerdict | None:
    """The verdict on an entry. The deciding findings must quote the entry. A `publish` that the
    writer would refuse becomes an `approve`, and the log names the rule."""
    ((name, entry),) = case.entries.items()
    if not all(_quotes(entry, finding.quote) for finding in reply.deciding):
        return None
    rules = tuple(dict.fromkeys(finding.rule.value for finding in reply.deciding))
    if reply.verdict == "publish":
        public = brain_proposals.public_repositories(entry)
        rule = brain_store.publish_rule(entry, public)
        if rule:
            return ReviewVerdict("approve", name, rules=(f"writer:{rule}",))
    return ReviewVerdict(reply.verdict, name, rules=rules)


def _kept_first(entry: tuple[str, Mapping[str, Any]]) -> tuple[bool, bool, str, str]:
    """The sort key of the entry of a pair that stays: a decision, then a public entry, then the
    entry with the newer text."""
    name, record = entry
    return (
        record.get("kind") == "decision",
        record.get("visibility") == "public",
        str(record.get("updated_at", "")),
        name,
    )


def _pair_verdict(case: ReviewCase, reply: PairReply) -> ReviewVerdict | None:
    """The verdict on a pair. Two entries of one need keep one of them, which code picks. No run
    ends a decision entry, so two decisions of one need get the label of a pair that nobody asks
    again."""
    (first, a), (second, b) = case.entries.items()
    if reply.relation is Relation.DIFFERENT:
        return ReviewVerdict("distinct", first, second)
    if not (_quotes(a, reply.quote_a) and _quotes(b, reply.quote_b)):
        return None
    if reply.relation is Relation.CONFLICT:
        return ReviewVerdict("conflict", first, second)
    if a.get("kind") == b.get("kind") == "decision":
        return ReviewVerdict("distinct", first, second, ("decision",))
    ended, kept = sorted(case.entries.items(), key=_kept_first)
    return ReviewVerdict("supersede", ended[0], kept[0])


# ── the run ───────────────────────────────────────────────────────────────────────────────


class ReviewClient(Protocol):
    """The call that the review makes: one structured reply, with a limit of time."""

    def chat_structured[T: StructuredReply](
        self,
        system: str,
        prompt: str,
        schema: type[T],
        *,
        max_retries: int = ...,
        timeout: float | None = None,
    ) -> T: ...


class _Stopped(Exception):
    """The run makes no more calls. It holds the limit that stopped it, or `model` when the model
    does not answer."""

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


@dataclass
class _Judge:
    """The model of the task `brain_review` within the limits of one run."""

    ai: AIConfig
    cap: SpendCap
    deadline: float
    clock: Callable[[], float]
    client: ReviewClient | None = None

    def ask[T: (EntryReply, PairReply)](self, case: ReviewCase, schema: type[T]) -> T | str:
        """The reply of the model on `case`, or why the case got none. A limit of the run, and a
        model that does not answer, raise `_Stopped`."""
        from devops_cli.ai.client.models import (
            OutputTokenLimitError,
            StructuredOutputValidationError,
        )

        if _is_refused(case):
            return "gate"
        system, prompt = load_task_prompt(_PROMPTS[case.kind]), case.request()
        tokens = count_tokens(system) + count_tokens(prompt)
        if tokens > CONST_ROADMAP_BRAIN_REVIEW_REQUEST_TOKENS:
            return "size"
        cost, priced = self._worst_cost(tokens)
        if not self.cap.allows(cost):
            raise _Stopped("spend")
        left = (self.deadline - self.clock()) / _CALL_REQUESTS
        if left < 1.0:
            raise _Stopped("time")
        spent, reply = self.cap.spent_usd, None
        try:
            reply = self._client().chat_structured(
                system,
                prompt,
                schema,
                max_retries=_REPLY_RETURNS,
                timeout=min(left, CONST_ROADMAP_BRAIN_REVIEW_REQUEST_SECONDS),
            )
        except OutputTokenLimitError, StructuredOutputValidationError:
            return "reply"
        except _MODEL_FAILURE as exc:
            if is_timeout(exc):
                return "timeout"
            logger.warning("brain review: the model does not answer: %s", type(exc).__name__)
            raise _Stopped("model") from exc
        finally:
            # A provider can bill a call that gave no reply, and a model with no known price has
            # no recorded cost. Both count as the worst cost.
            if reply is None or not priced:
                self.cap.spent_usd = max(self.cap.spent_usd, spent + cost)
        return reply if reply.case == case.id else "case"

    def _worst_cost(self, tokens: int) -> tuple[float, bool]:
        """The most that one call can cost in USD, and whether the price of the model is known."""
        from devops_cli.ai.spend.pricing import get_pricing_registry

        price = get_pricing_registry().get_pricing(
            self.ai.model, server=gateway_address(self.ai), provider=self.ai.provider
        )
        if price.source == CONST_PRICING_SOURCE_UNKNOWN:
            return DEFAULT_ROADMAP_CONSOLIDATE_CALL_COST_USD * _CALL_REQUESTS, False
        reply_tokens = self.ai.max_tokens or DEFAULT_AI_BRAIN_REVIEW_MAX_TOKENS
        request = (
            tokens * price.prompt_usd_per_million + reply_tokens * price.completion_usd_per_million
        )
        return request * _CALL_REQUESTS / 1_000_000, True

    def _client(self) -> ReviewClient:
        if self.client is None:
            from devops_cli.ai.client import get_llm_client

            self.client = get_llm_client(
                task=TASK, config=self.ai, api_key=get_ai_api_key(load_settings())
            )
        return self.client


@dataclass
class _Run:
    """What one review did: the verdicts of each class, the entries that a verdict ended or
    refused, and the scopes that hold a new proposal of the curator."""

    mode: RowMode
    now: datetime
    judged: Counter[str] = field(default_factory=Counter)
    closed: set[tuple[str, str]] = field(default_factory=set)
    sent: dict[str, None] = field(default_factory=dict)
    stopped: str = ""

    def judge(self, judge: _Judge, cases: Mapping[str, Sequence[ReviewCase]]) -> None:
        """Ask for each case of the slots until a limit of the run stops it."""
        slots = allotted({kind: len(found) for kind, found in cases.items()})
        try:
            for kind in (_APPROVAL, _PAIR):
                for case in cases[kind][: slots[kind]]:
                    if not any((case.scope, name) in self.closed for name in case.entries):
                        self._decide(judge, case)
        except _Stopped as stop:
            self.stopped = stop.reason

    def _decide(self, judge: _Judge, case: ReviewCase) -> None:
        verdict: ReviewVerdict | None
        answer: EntryReply | PairReply | str
        if case.kind == _APPROVAL:
            answer = judge.ask(case, EntryReply)
            verdict = _entry_verdict(case, answer) if isinstance(answer, EntryReply) else None
        else:
            answer = judge.ask(case, PairReply)
            verdict = _pair_verdict(case, answer) if isinstance(answer, PairReply) else None
        op = verdict.op if verdict else "none"
        reason = "" if verdict else answer if isinstance(answer, str) else "quote"
        self.judged[case.kind] += 1
        emit(BRAIN_REVIEW_TOTAL, 1, {"class": case.kind, "verdict": op})
        _log_verdict(case, verdict, reason, self.mode)
        if verdict is None:
            return
        if op in ("refuse", "supersede"):
            self.closed.add((case.scope, verdict.name))
        if self.mode == "on":
            self._send(case, verdict)

    def _send(self, case: ReviewCase, verdict: ReviewVerdict) -> None:
        """Send the verdict as a proposal of the curator."""
        entry = case.entries[verdict.name]
        request = ProposalRequest(
            verdict.op,
            str(entry.get("kind", "")),
            case.scope,
            identifier=verdict.name,
            target_rev=_rev(entry),
            other=verdict.other,
            other_rev=_rev(case.entries[verdict.other]) if verdict.other else "",
        )
        result = brain_store.propose(CURATOR_CALLER, request, now=self.now)
        if result.ok:
            self.sent[case.scope] = None
        else:
            logger.warning("brain review: the store refused a verdict: %s", result.answer)


def _log_verdict(
    case: ReviewCase, verdict: ReviewVerdict | None, reason: str, mode: RowMode
) -> None:
    """One log line of a judged case, with ids, revs and names of rules only."""
    line: dict[str, Any] = {
        "event": "brain_review",
        "mode": mode,
        "class": case.kind,
        "scope": case.scope,
        "entries": {name: _rev(entry)[:16] for name, entry in case.entries.items()},
        "verdict": verdict.op if verdict else "none",
    }
    if verdict and verdict.op == "supersede":
        line["ends"] = verdict.name
    if verdict and verdict.rules:
        line["rules"] = list(verdict.rules)
    if reason:
        line["reason"] = reason
    logger.info(json.dumps(line, sort_keys=True))


def _log_run(run: _Run, cases: Mapping[str, Sequence[ReviewCase]], cap: SpendCap) -> None:
    """One log line of the run: what it judged, what waits, the spend and the limit that stopped
    it. In mode `plan` the line says that the run remembers nothing."""
    line: dict[str, Any] = {
        "event": "brain_review_run",
        "mode": run.mode,
        "judged": {kind: run.judged[kind] for kind in cases},
        "waiting": {kind: len(found) - run.judged[kind] for kind, found in cases.items()},
        "spent_usd": round(cap.spent_usd, 6),
        "stopped_by": run.stopped,
    }
    if run.mode == "plan":
        line["note"] = _PLAN_NOTE
    logger.info(json.dumps(line, sort_keys=True))


def _repositories(scopes: Sequence[str]) -> Iterator[RepoRef]:
    return (RepoRef(scope) for scope in scopes if scope != OWNER_SCOPE)


def run_review(
    scopes: Sequence[str],
    pairs: Mapping[str, Sequence[EntryPair]],
    *,
    mode: RowMode,
    cap: SpendCap,
    tier: Any = None,
    client: ReviewClient | None = None,
    now: datetime | None = None,
    clock: Callable[[], float] = time.monotonic,
) -> BrainRunResult:
    """Judge the entries of `scopes` that wait for approval and the `pairs` of the consolidate step.

    Mode `on` sends each verdict as a proposal of the curator, and gives the verdicts of a scope to
    the accept step at the end. Mode `plan` writes them to the run log only. `cap` holds the spend
    of the whole daily run, and the caller lets it see each model call. A store or a model that does
    not answer is a soft miss: one warning, the result `tempfail` and the exit code 0, so each entry
    that got no verdict waits for the next run.
    """
    if mode == "off":
        record_task_metrics("review", "off", now=now)
        return BrainRunResult(task="review", mode=mode, result="off")
    moment = now or datetime.now(UTC)
    names = tuple(dict.fromkeys(scope.casefold() for scope in scopes))
    held = {scope.casefold(): found for scope, found in pairs.items()}
    run = _Run(mode, moment)
    judge = _Judge(
        load_settings().ai.for_task(TASK),
        cap,
        clock() + CONST_ROADMAP_BRAIN_REVIEW_RUN_SECONDS,
        clock,
        client,
    )
    try:
        cases = _cases(names, held, mode, moment)
        run.judge(judge, cases)
        for scope in run.sent:
            brain_proposals.accept_proposals(scope, moment)
        result = "planned" if mode == "plan" else "partial" if run.stopped else "ok"
        if run.stopped == "model":
            result = "tempfail"
        _log_run(run, cases, cap)
        for repo in _repositories(names):
            write_run_record(tier, repo, task="review", result=result, mode=mode, now=moment)
    except (BrainStoreError, ValkeyError) as exc:
        logger.warning("brain review: the store does not answer: %s", type(exc).__name__)
        result = "tempfail"
    record_task_metrics("review", result, now=moment)
    return BrainRunResult(
        task="review", mode=mode, result=result, cases_recorded=run.judged.total()
    )


__all__ = [
    "EntryFinding",
    "EntryReply",
    "PairReply",
    "Relation",
    "ReviewCase",
    "ReviewRule",
    "ReviewVerdict",
    "allotted",
    "can_pair",
    "names_each_other",
    "run_review",
]
