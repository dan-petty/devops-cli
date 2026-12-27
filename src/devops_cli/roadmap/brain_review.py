"""The daily review of the project brain (#11723, decision 4.3 of #9643).

The accept step gives each new entry the review state `pending_review`, so no job digest and no
public page shows it. This step gives such an entry to a model with a rubric, and a pair of near
entries to the same model with a rubric of its own. The verdicts are proposals of the curator, which
the accept step gives to the one writer (#11728).

| Class | Case | Verdict of the model | Op of the curator |
| :--- | :--- | :--- | :--- |
| `approval` | an active entry that waits for approval | `approve`, `publish`, `refuse` | the same op |
| `conflict` | two approved entries with an open conflict | `a`, `b` | `stale` of the other one |
| `due` | an approved entry with a past `review_by`, or with flags of 2 or more items | `holds` | `confirm` |
| | | `changed`, `gone` | `stale` |
| `topic` | the lessons of jobs of 2 or more items on one topic | `holds` | `add` |
| | | `wrong`, `different`, `unclear` | none: the lessons go |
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
- Each verdict names the rev that the model read, so it never applies to a later body. Each case is
  also read again directly before its verdict, because an entry can get another title under the same
  rev. A change of the text or of a link during the calls wins.
- A pair in which one entry waits for approval is no case in mode `on`, so a text that nobody
  approved ends no entry. The model does not pick the entry that ends. Code does.
- The classes `topic`, `conflict` and `due` (#11742) ask if a claim is true at the head commit. Code
  reads the files that the entries name (`brain_evidence`), and the model gets no tool. A verdict must
  quote the entry and a file. `gone` must quote a path that code found to be missing. It gives
  `stale` and never `retire`, because no code can prove from a free text that no named file is
  there. A curator has 90 days to restore a stale entry, and 30 for a retired one. A decision entry
  is no case of them. An entry that names no file is no case either, and the run log counts it.
- In a claim each change of one of its entries during the calls wins, such as a `confirm` of an agent.
- The entry of a topic holds the title and the body of one variant, which code copies, and its links
  name the files of the request and the runs that agree (#11863). It is new, so it waits for its
  approval, and it replaces no other entry of the topic. The proposals of jobs (`brain_jobs`) go
  after a verdict only, and a run that came during the call stays.
- The class `topic` comes after the entries that wait for an approval and after the claims, so
  lessons with no valid reply take no slot and no spend of these.
- A case whose last call gave no valid reply waits behind the other cases of all classes (#11916),
  because such a call counts as the worst cost, and 3 of them use up the cap of a day. The run
  record of the review keeps the ids of these cases for the next run, in mode `plan` too.
- A class ends after its first such call in a run, and its other cases come after the last class. So
  many new entries with no valid reply leave a call for the later classes.

**Limits of a run**, over all scopes together: the slots of `CONST_ROADMAP_BRAIN_REVIEW_SLOTS`, the
time, the requests to GitHub, the tokens of a request and of a reply, and the spend cap of the whole
daily run. A call goes out only when its worst cost fits below the cap. No wait for GitHub goes past
the time of the run.

**Mode `plan`** makes the same calls, writes the verdicts to the run log, and changes only the run
record in the store. So the next run can judge the same text again. The order of the cases comes from
the date and the ids, so each entry gets its turn, and a run of the same day has the same order. The
cases with a failed try come last, the oldest try first.
"""

from __future__ import annotations

import json
import logging
import time
from collections import Counter
from collections.abc import Callable, Collection, Iterator, Mapping, Sequence
from dataclasses import asdict, dataclass, field, replace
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
    CONST_ROADMAP_BRAIN_REVIEW_GITHUB_READS,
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
from devops_cli.exceptions.git import GitHubRateLimitError
from devops_cli.exceptions.roadmap import BrainStoreError
from devops_cli.exceptions.valkey import ValkeyError
from devops_cli.github.rate_limiter import github_waits_end_by
from devops_cli.github.repo_ref import RepoRef
from devops_cli.roadmap import brain_proposals, brain_store
from devops_cli.roadmap.brain_audit import BrainRunResult, record_task_metrics, write_run_record
from devops_cli.roadmap.brain_evidence import Evidence, EvidenceReader, LeftOut, folded
from devops_cli.roadmap.brain_gate import GateOrigin, gate_text
from devops_cli.roadmap.brain_jobs import JobGroup, JobText, job_proposals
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
_TOPIC: Final[str] = "topic"
_APPROVAL: Final[str] = "approval"
_DUE: Final[str] = "due"
_CONFLICT: Final[str] = "conflict"
_PAIR: Final[str] = "pair"
# The classes that judge a claim against the files of the repository.
_CLAIMS: Final = frozenset({_TOPIC, _CONFLICT, _DUE})
# What keeps a case for a later run: GitHub did not answer, the run spent its requests, or the
# private rule file is absent.
_LATER: Final = frozenset({LeftOut.GITHUB, LeftOut.READS, LeftOut.NO_RULES})
# The marks that keep an entry out of each digest and out of public output.
_CLOSED_MARKS: Final = frozenset({"injection", "action"})
_PAIR_LABELS: Final = ("distinct_from", "conflict_with")
_SHOWN_FIELDS: Final = ("kind", "title", "body", "topic", "variants")
# A reply that breaks its schema goes back to the model once.
_REPLY_RETURNS: Final[int] = 1
# The requests of one call: each reply that a limit cuts can go again, for the first reply and for
# the one after a return.
_CALL_REQUESTS: Final[int] = (1 + _REPLY_RETURNS) * CONST_AI_OUTPUT_LIMIT_ATTEMPTS
# Why a valid reply gives no verdict.
_NO_QUOTE: Final[str] = "quote"
_UNCLEAR: Final[str] = "unclear"
_CHANGED: Final[str] = "changed"
_ONE_RUN: Final[str] = "runs"
_MODEL_FAILURE: Final = (DevOpsCLIError, OSError)
# The ops after which an entry is in no other case of the run.
_ENDS: Final = frozenset({"refuse", "supersede", "stale"})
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


class CaseReply(StructuredReply):
    """A reply about the case that it names."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    case: str


class EntryReply(CaseReply):
    """The verdict of the model on one entry. The verdict must follow from the findings."""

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


class PairReply(CaseReply):
    """The relation of two entries, with the words of both that show it."""

    relation: Relation
    quote_a: str = ""
    quote_b: str = ""


class DueReply(CaseReply):
    """How the claim of an entry stands at the head commit, with the words of the entry and of a
    file that show it. `gone` needs no words of a file."""

    standing: Literal["holds", "changed", "gone", "unclear"]
    quote: str = ""
    file_quote: str = ""


class TopicReply(CaseReply):
    """How the lessons of a topic stand at the head commit: the numbers of the `variants` that state
    one lesson, with the words of one of them and of a file that show if it is true."""

    standing: Literal["holds", "wrong", "different", "unclear"]
    variants: tuple[int, ...] = ()
    quote: str = ""
    file_quote: str = ""


class ConflictReply(CaseReply):
    """Which entry of a conflict holds at the head commit, with the words of the other entry and of
    a file that show it."""

    holds: Literal["a", "b", "unclear"]
    quote: str = ""
    file_quote: str = ""


# ── the cases ─────────────────────────────────────────────────────────────────────────────


@dataclass(frozen=True)
class ReviewCase:
    """One question to the model: the class, the scope, and the entry, or the two entries, by
    identifier, as the store holds them at the start of the review. A case about a claim also holds
    the files, with the commit that it is judged at. `jobs` holds the lessons of a topic, which has
    the form of an entry in `entries`, or the flags on a due entry."""

    kind: str
    scope: str
    entries: Mapping[str, Mapping[str, Any]]
    evidence: Evidence | None = None
    jobs: JobGroup | None = None

    @property
    def id(self) -> str:
        """The id that the reply must repeat. A new text of an entry gives a new id."""
        revs = [part for name, entry in self.entries.items() for part in (name, _rev(entry))]
        return h16(self.kind, self.scope, *revs)

    def order(self, day: str) -> str:
        """The place of the case in the runs of `day`."""
        return h16(day, self.kind, self.scope, *self.entries)

    def request(self) -> str:
        """The user message: the id of the case, the text of its entries and the files, as JSON. It
        does not hold the commit, so an equal question at a later commit costs no second call."""
        one = "topic" if self.kind == _TOPIC else "entry"
        names = (one,) if len(self.entries) == 1 else ("a", "b")
        message: dict[str, Any] = {"case": self.id}
        for name, entry in zip(names, self.entries.values(), strict=True):
            message[name] = _shown(entry)
        if self.evidence:
            message["files"] = [asdict(file) for file in self.evidence.files]
            message["missing"] = self.evidence.missing
        return json.dumps(message, ensure_ascii=False, indent=1)


@dataclass(frozen=True)
class ReviewVerdict:
    """What a valid reply decides: the op, the entry that it changes, the second entry of a pair,
    and the rules and the reason that the log names. `texts` are the lessons of a topic that agree,
    the one that the new entry copies first."""

    op: str
    name: str
    other: str = ""
    rules: tuple[str, ...] = ()
    reason: str = ""
    texts: tuple[JobText, ...] = ()


def _rev(entry: Mapping[str, Any]) -> str:
    return str(entry.get("rev", ""))


def _shown(entry: Mapping[str, Any]) -> dict[str, Any]:
    """The fields of an entry that the model reads: its text and the names of its links. A topic of
    jobs has no links."""
    shown = {name: entry[name] for name in _SHOWN_FIELDS if entry.get(name)}
    if "links" in entry:
        links = [link.get("ref", "") for link in entry["links"] or () if isinstance(link, Mapping)]
        shown["links"] = links
    return shown


def _as_read(entry: Mapping[str, Any]) -> tuple[str, dict[str, Any]]:
    """What a verdict on an entry stands on: its rev and the fields of the request."""
    return _rev(entry), _shown(entry)


def _quotes(entry: Mapping[str, Any], quote: str) -> bool:
    """Whether the text that the model read of the entry holds `quote`."""
    wanted = folded(quote)
    return bool(wanted) and wanted in folded("\n".join(brain_store.texts_of(_shown(entry))))


def _has_bytes(text: str) -> bool:
    """Whether a request can hold `text`. The JSON of an entry can hold half of a surrogate pair."""
    try:
        text.encode()
    except UnicodeEncodeError:
        return False
    return True


def _is_refused(case: ReviewCase) -> bool:
    """Whether the gate refuses a text of `case` now. It read the text at the proposal, but the rules
    can be newer, and only this process knows its own credentials. A lesson of a job gets the rules
    of its origin."""
    texts = [
        text for entry in case.entries.values() for text in brain_store.texts_of(_shown(entry))
    ]
    origin = GateOrigin.JOB if case.kind == _TOPIC else GateOrigin.WORKSTATION
    return gate_text("\n".join(texts), origin=origin).refused is not None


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


def _open_conflicts(entries: Mapping[str, Mapping[str, Any]]) -> Iterator[tuple[str, str]]:
    """The pairs of `entries` with an open conflict. It is open while both entries are active,
    because no verdict removes the label of the one that stays."""
    yield from dict.fromkeys(
        (min(name, other), max(name, other))
        for name, entry in entries.items()
        for other in entry.get("conflict_with") or ()
    )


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
    found: dict[str, list[ReviewCase]] = {kind: [] for kind in _JUDGES}
    held_by = {scope: _entries(scope, mode, now) for scope in scopes}
    topics, flags = job_proposals(held_by)
    found[_TOPIC] = [
        ReviewCase(_TOPIC, topic.scope, {topic.identifier: topic.record()}, jobs=topic)
        for topic in topics
        if topic.is_shared
    ]
    for scope, entries in held_by.items():
        found[_APPROVAL] += [
            ReviewCase(_APPROVAL, scope, {name: entry})
            for name, entry in entries.items()
            if _is_open(entry) and entry.get("review_state") == "pending_review"
        ]
        approved = {name: entry for name, entry in entries.items() if can_pair(entry, mode)}
        claims = {name: e for name, e in approved.items() if e.get("kind") != "decision"}
        found[_DUE] += [
            ReviewCase(_DUE, scope, {name: entry}, jobs=flagged)
            for name, entry in claims.items()
            for flagged in (flags.get((scope, name)),)
            if brain_store.is_due(entry, now) or (flagged is not None and flagged.is_shared)
        ]
        near = [(pair.a, pair.b) for pair in pairs.get(scope, ())]
        for kind, held, both in (
            (_CONFLICT, claims, _open_conflicts(claims)),
            (_PAIR, approved, near),
        ):
            found[kind] += [
                ReviewCase(kind, scope, {a: held[a], b: held[b]})
                for a, b in both
                if a in held and b in held and a != b
            ]
    day = now.astimezone(UTC).date().isoformat()
    return {kind: sorted(cases, key=lambda c: c.order(day)) for kind, cases in found.items()}


# ── the verdicts ──────────────────────────────────────────────────────────────────────────


def _topic_verdict(case: ReviewCase, reply: TopicReply) -> ReviewVerdict | str:
    """The verdict on the lessons of a topic. An `add` needs lessons of 2 items, the words of one of
    them and the words of a file, and the new entry copies a lesson with those words, of these the
    one of the most runs. A lesson that is `wrong` needs the words of both too. The other verdicts
    need none: a lesson that nothing proves becomes no entry."""
    (name,) = case.entries
    if case.jobs is None or case.evidence is None:
        return _NO_QUOTE
    if reply.standing in ("different", "unclear"):
        return ReviewVerdict("refuse", name, reason=reply.standing)
    if not case.evidence.quotes(reply.file_quote):
        return _NO_QUOTE
    if reply.standing == "wrong":
        proved = any(text.quotes(reply.quote) for text in case.jobs.texts)
        return ReviewVerdict("refuse", name, reason=reply.standing) if proved else _NO_QUOTE
    agreeing = case.jobs.agreeing(reply.variants)
    if not agreeing:
        return _ONE_RUN
    quoted = [text for text in agreeing if text.quotes(reply.quote)]
    if not quoted:
        return _NO_QUOTE
    copied = max(quoted, key=lambda text: len(text.runs))
    others = (text for text in agreeing if text is not copied)
    return ReviewVerdict("add", name, texts=(copied, *others))


def _entry_verdict(case: ReviewCase, reply: EntryReply) -> ReviewVerdict | str:
    """The verdict on an entry, or why it has none. The deciding findings must quote the entry. A
    `publish` that the writer would refuse becomes an `approve`, and the log names the rule."""
    ((name, entry),) = case.entries.items()
    if not all(_quotes(entry, finding.quote) for finding in reply.deciding):
        return _NO_QUOTE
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


def _pair_verdict(case: ReviewCase, reply: PairReply) -> ReviewVerdict | str:
    """The verdict on a pair. Two entries of one need keep one of them, which code picks. No run
    ends a decision entry, so two decisions of one need get the label of a pair that nobody asks
    again."""
    (first, a), (second, b) = case.entries.items()
    if reply.relation is Relation.DIFFERENT:
        return ReviewVerdict("distinct", first, second)
    if not (_quotes(a, reply.quote_a) and _quotes(b, reply.quote_b)):
        return _NO_QUOTE
    if reply.relation is Relation.CONFLICT:
        return ReviewVerdict("conflict", first, second)
    if a.get("kind") == b.get("kind") == "decision":
        return ReviewVerdict("distinct", first, second, ("decision",))
    ended, kept = sorted(case.entries.items(), key=_kept_first)
    return ReviewVerdict("supersede", ended[0], kept[0])


def _due_verdict(case: ReviewCase, reply: DueReply) -> ReviewVerdict | str:
    """The verdict on the claim of a due entry. `gone` needs a path that is missing in its quote, and
    the reason names each one. The other verdicts need the words of a file."""
    ((name, entry),) = case.entries.items()
    held = case.evidence
    if reply.standing == "unclear":
        return _UNCLEAR
    if held is None or not _quotes(entry, reply.quote):
        return _NO_QUOTE
    if reply.standing == "gone":
        quote = folded(reply.quote)
        missing = [path for path in held.missing if path.casefold() in quote]
        if not missing:
            return _NO_QUOTE
        return ReviewVerdict("stale", name, reason=f"gone: {', '.join(missing)}")
    if not held.quotes(reply.file_quote):
        return _NO_QUOTE
    return ReviewVerdict("confirm" if reply.standing == "holds" else "stale", name)


def _conflict_verdict(case: ReviewCase, reply: ConflictReply) -> ReviewVerdict | str:
    """The verdict on an open conflict: the entry that does not hold becomes stale. The quote is of
    that entry."""
    if reply.holds == "unclear":
        return _UNCLEAR
    a, b = case.entries
    ended = b if reply.holds == "a" else a
    proved = case.evidence is not None and case.evidence.quotes(reply.file_quote)
    if not proved or not _quotes(case.entries[ended], reply.quote):
        return _NO_QUOTE
    return ReviewVerdict("stale", ended)


@dataclass(frozen=True)
class _Class:
    """How the review judges the cases of one class: the prompt, the schema of the reply, and the
    code that turns a reply into a verdict."""

    prompt: str
    reply: type[CaseReply]
    verdict: Callable[[ReviewCase, Any], ReviewVerdict | str]


# In the order of the slots.
_JUDGES: Final[Mapping[str, _Class]] = {
    _APPROVAL: _Class("roadmap_brain_review_entry.md", EntryReply, _entry_verdict),
    _CONFLICT: _Class("roadmap_brain_review_conflict.md", ConflictReply, _conflict_verdict),
    _DUE: _Class("roadmap_brain_review_due.md", DueReply, _due_verdict),
    _TOPIC: _Class("roadmap_brain_review_topic.md", TopicReply, _topic_verdict),
    _PAIR: _Class("roadmap_brain_review_pair.md", PairReply, _pair_verdict),
}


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
    """The model of the task `brain_review` within the limits of one run. `failed` holds the ids of
    the cases whose last call gave no valid reply, the oldest try first."""

    ai: AIConfig
    cap: SpendCap
    deadline: float
    clock: Callable[[], float]
    client: ReviewClient | None = None
    failed: list[str] = field(default_factory=list)

    def check_time(self) -> float:
        """The seconds that one request of a call can take now. It raises `_Stopped` for less than
        one second."""
        left = (self.deadline - self.clock()) / _CALL_REQUESTS
        if left < 1.0:
            raise _Stopped("time")
        return left

    def ask(self, case: ReviewCase) -> CaseReply | str:
        """The reply of the model on `case`, or why the case got none. A limit of the run, and a
        model that does not answer, raise `_Stopped`."""
        from devops_cli.ai.client.models import (
            OutputTokenLimitError,
            StructuredOutputValidationError,
        )

        judges = _JUDGES[case.kind]
        system, prompt = load_task_prompt(judges.prompt), case.request()
        if not _has_bytes(prompt):
            return "text"
        if _is_refused(case):
            return "gate"
        tokens = count_tokens(system) + count_tokens(prompt)
        if tokens > CONST_ROADMAP_BRAIN_REVIEW_REQUEST_TOKENS:
            return "size"
        cost, priced = self._worst_cost(tokens)
        if not self.cap.allows(cost):
            raise _Stopped("spend")
        left = self.check_time()
        # The case is a failed one until a valid reply is there, also when the call ends the run.
        self.failed = [*(name for name in self.failed if name != case.id), case.id]
        spent, reply = self.cap.spent_usd, None
        try:
            reply = self._client().chat_structured(
                system,
                prompt,
                judges.reply,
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
        if reply.case != case.id:
            return "case"
        self.failed.remove(case.id)
        return reply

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
    """What one review did: the verdicts of each class, the cases with no call, and the entries that
    a verdict ended or refused."""

    mode: RowMode
    now: datetime
    judged: Counter[str] = field(default_factory=Counter)
    left_out: dict[str, Counter[LeftOut]] = field(default_factory=dict)
    closed: set[tuple[str, str]] = field(default_factory=set)
    stopped: str = ""

    def judge(self, judge: _Judge, cases: Mapping[str, Sequence[ReviewCase]]) -> None:
        """Ask for each case of the slots until a limit of the run stops it. A class gets its own
        slots and requests to GitHub, and those that the classes before it leave free. It ends after
        its first failed try, and the rest of it comes after the last class. The cases that failed
        in an earlier run come last. A case that is not ready takes no slot."""
        reader, free = EvidenceReader(), 0
        reads = dict(CONST_ROADMAP_BRAIN_REVIEW_GITHUB_READS)
        waiting = {case.id: case for found in cases.values() for case in found}
        judge.failed = [name for name in judge.failed if name in waiting]
        failed = [waiting.pop(name) for name in judge.failed]
        rounds = [
            (own, reads.get(kind, 0), [case for case in waiting.values() if case.kind == kind])
            for kind, own in CONST_ROADMAP_BRAIN_REVIEW_SLOTS
        ]
        rest: list[ReviewCase] = []
        try:
            for own, requests, found in (*rounds, (0, 0, rest), (0, 0, failed)):
                free += own
                reader.left += requests
                for place, case in enumerate(found, 1):
                    if not free:
                        break
                    if any((case.scope, name) in self.closed for name in case.entries):
                        continue
                    judge.check_time()
                    ready = self._ready(reader, case)
                    if ready:
                        self._decide(judge, ready)
                        free -= 1
                    # Only a class has slots of its own, so the last two rounds do not end here.
                    if own and case.id in judge.failed:
                        rest += found[place:]
                        break
        except _Stopped as stop:
            self.stopped = stop.reason
        except GitHubRateLimitError:
            logger.warning("brain review: the run has no time for a wait that GitHub asks for")
            self.stopped = "rate_limit"

    def _ready(self, reader: EvidenceReader, case: ReviewCase) -> ReviewCase | None:
        """`case` as the model gets it: a claim with the files that its entries name. None when the
        files can prove nothing, or when GitHub does not give the visibility for an approval."""
        held: Evidence | LeftOut
        if case.kind == _APPROVAL and not _scope_is_known(case.scope):
            held = LeftOut.GITHUB
        elif case.kind in _CLAIMS:
            held = reader.of(tuple(case.entries.values()))
        else:
            return case
        if isinstance(held, Evidence):
            if held.files or case.kind == _DUE:
                return replace(case, evidence=held)
            held = LeftOut.NO_FILE
        self.left_out.setdefault(case.kind, Counter())[held] += 1
        return None

    @property
    def is_partial(self) -> bool:
        """Whether a case waits for a later run because of a limit or of GitHub."""
        return bool(self.stopped) or any(_LATER & found.keys() for found in self.left_out.values())

    def _decide(self, judge: _Judge, case: ReviewCase) -> None:
        said: ReviewVerdict | CaseReply | str = judge.ask(case)
        if isinstance(said, CaseReply):
            said = _JUDGES[case.kind].verdict(case, said)
        if isinstance(said, ReviewVerdict) and self._has_changed(case):
            said = _CHANGED
        verdict, reason = (None, said) if isinstance(said, str) else (said, said.reason)
        self.judged[case.kind] += 1
        if verdict and self.mode == "on" and (refusal := self._send(case, verdict)):
            verdict, reason = None, refusal
        op = verdict.op if verdict else "none"
        emit(BRAIN_REVIEW_TOTAL, 1, {"class": case.kind, "verdict": op})
        _log_verdict(case, verdict, reason, self.mode)
        if verdict is None:
            return
        if op in _ENDS:
            self.closed.add((case.scope, verdict.name))
        if self.mode == "on":
            self._apply(case, verdict)

    def _has_changed(self, case: ReviewCase) -> bool:
        """Whether an entry is not the one that the model read, or a lesson of a topic is gone. The
        writer compares the rev of the entry that a verdict changes. The rev of a text with no note
        covers its body only, so the writer sees no new title, no `confirm`, and no change of the
        entry of a conflict that stays.

        In a claim each field counts. In an approval and in a pair the fields of the request count,
        so a label that an earlier case of the run wrote is no change."""
        if self.mode != "on":
            return False
        if case.kind == _TOPIC:
            return case.jobs is None or not case.jobs.is_held()
        held = brain_store.entries_of(case.scope)
        if case.kind in _CLAIMS:
            return any(held.get(name) != entry for name, entry in case.entries.items())
        return any(
            _as_read(held.get(name, {})) != _as_read(entry) for name, entry in case.entries.items()
        )

    def _send(self, case: ReviewCase, verdict: ReviewVerdict) -> str:
        """Send the verdict as a proposal of the curator, and give the answer of the store when it
        refuses. A rule refuses the same proposal each day, so the proposals of jobs behind it go. A
        refused topic sends none."""
        if not _is_sent(case, verdict):
            return ""
        result = brain_store.propose(CURATOR_CALLER, _request(case, verdict), now=self.now)
        if result.ok:
            return ""
        logger.warning("brain review: the store refused a verdict: %s", result.answer)
        if case.jobs and result.is_final:
            case.jobs.settle()
        return result.answer

    def _apply(self, case: ReviewCase, verdict: ReviewVerdict) -> None:
        """Take the judged proposals of jobs out of the store, and let the accept step write the
        entry. A run that ends before this loses no lesson, because the next run sends the same
        proposal."""
        if case.jobs:
            case.jobs.settle()
        if _is_sent(case, verdict):
            brain_proposals.accept_proposals(case.scope, self.now)


def _is_sent(case: ReviewCase, verdict: ReviewVerdict) -> bool:
    """Whether the curator proposes `verdict`. The refusal of a topic is no op of the store."""
    return case.kind != _TOPIC or verdict.op == "add"


def _request(case: ReviewCase, verdict: ReviewVerdict) -> ProposalRequest:
    """The proposal of the curator that sends `verdict`. The id of a new entry comes from its topic
    and its text, so another lesson of the topic replaces no entry."""
    entry = case.entries[verdict.name]
    kind = str(entry.get("kind", ""))
    if verdict.texts:
        copied = verdict.texts[0]
        files = case.evidence.files if case.evidence else ()
        runs = (run for text in verdict.texts for run in text.runs)
        links = [*(f"path:{file.path}" for file in files), *(f"run:{run}" for run in runs)]
        return ProposalRequest(
            verdict.op,
            kind,
            case.scope,
            title=copied.title,
            body=copied.body,
            origin_key=f"{verdict.name}:{copied.rev}",
            sources=tuple(links[: brain_store.MAX_LINKS]),
        )
    return ProposalRequest(
        verdict.op,
        kind,
        case.scope,
        identifier=verdict.name,
        target_rev=_rev(entry),
        other=verdict.other,
        other_rev=_rev(case.entries[verdict.other]) if verdict.other else "",
    )


def _log_verdict(
    case: ReviewCase, verdict: ReviewVerdict | None, reason: str, mode: RowMode
) -> None:
    """One log line of a judged case, with ids, revs and names of rules. It holds no text of an
    entry or of a file but the paths that a verdict `gone` found to be missing."""
    line: dict[str, Any] = {
        "event": "brain_review",
        "mode": mode,
        "class": case.kind,
        "scope": case.scope,
        "entries": {name: _rev(entry)[:16] for name, entry in case.entries.items()},
        "verdict": verdict.op if verdict else "none",
    }
    if case.evidence:
        line["commit"] = case.evidence.commit
        line["files"] = len(case.evidence.files)
        line["missing"] = len(case.evidence.missing)
    if case.jobs:
        line["runs"] = case.jobs.items
    if verdict and verdict.op in _ENDS and len(case.entries) == 2:
        line["ends"] = verdict.name
    if verdict and verdict.rules:
        line["rules"] = list(verdict.rules)
    if reason:
        line["reason"] = reason
    logger.info(json.dumps(line, sort_keys=True))


def _log_run(
    run: _Run, cases: Mapping[str, Sequence[ReviewCase]], failed: Collection[str], cap: SpendCap
) -> None:
    """One log line of the run: what it judged, what got no call and why, what waits, what waits
    after a failed try, the spend and the limit that stopped it. In mode `plan` the line says that
    the run remembers no verdict."""
    out = {kind: found.total() for kind, found in run.left_out.items()}
    line: dict[str, Any] = {
        "event": "brain_review_run",
        "mode": run.mode,
        "judged": {kind: run.judged[kind] for kind in cases},
        "left_out": {kind: dict(found) for kind, found in run.left_out.items()},
        "waiting": {
            kind: len(found) - run.judged[kind] - out.get(kind, 0) for kind, found in cases.items()
        },
        "failed": {kind: sum(case.id in failed for case in found) for kind, found in cases.items()},
        "spent_usd": round(cap.spent_usd, 6),
        "stopped_by": run.stopped,
    }
    if run.mode == "plan":
        line["note"] = _PLAN_NOTE
    logger.info(json.dumps(line, sort_keys=True))


def _repositories(scopes: Sequence[str]) -> Iterator[RepoRef]:
    return (RepoRef(scope) for scope in scopes if scope != OWNER_SCOPE)


def _failed_before(scopes: Sequence[str]) -> list[str]:
    """The ids of the cases of all scopes whose last call gave no valid reply, the oldest try first.
    Each run record of the review holds all of them, because the owner scope has no run record."""
    found: dict[str, None] = {}
    for repo in _repositories(scopes):
        held = brain_store.hash_fields(repo.valkey_key("brain-run", "review"))
        found |= dict.fromkeys(str(held.get("failed", "")).split())
    return list(found)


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
    """Judge the lessons and the flags of the jobs of `scopes`, the entries that wait for approval,
    the claims of the open conflicts and of the due entries, and the `pairs` of the consolidate
    step.

    Mode `on` sends each verdict as a proposal of the curator, and the accept step applies it at
    once. Mode `plan` writes the verdicts to the run log only. `cap` holds the spend of the whole
    daily run, and the caller lets it see each model call. A store or a model that does not answer
    is a soft miss: one warning, the result `tempfail` and the exit code 0, so each entry that got
    no verdict waits for the next run.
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
        with github_waits_end_by(time.time() + CONST_ROADMAP_BRAIN_REVIEW_RUN_SECONDS):
            cases = _cases(names, held, mode, moment)
            judge.failed = _failed_before(names)
            run.judge(judge, cases)
        result = "planned" if mode == "plan" else "partial" if run.is_partial else "ok"
        if run.stopped == "model":
            result = "tempfail"
        failed = judge.failed
        _log_run(run, cases, failed, cap)
        for repo in _repositories(names):
            write_run_record(
                tier, repo, task="review", result=result, mode=mode, failed=failed, now=moment
            )
    except (BrainStoreError, ValkeyError) as exc:
        logger.warning("brain review: the store does not answer: %s", type(exc).__name__)
        result = "tempfail"
    record_task_metrics("review", result, now=moment)
    return BrainRunResult(
        task="review", mode=mode, result=result, cases_recorded=run.judged.total()
    )


__all__ = [
    "CaseReply",
    "ConflictReply",
    "DueReply",
    "EntryFinding",
    "EntryReply",
    "PairReply",
    "Relation",
    "ReviewCase",
    "ReviewRule",
    "ReviewVerdict",
    "TopicReply",
    "can_pair",
    "names_each_other",
    "run_review",
]
