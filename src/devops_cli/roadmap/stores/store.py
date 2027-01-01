"""The roadmap store: the one interface roadmap jobs read and write Items, milestones and their
fields through (ADR 0042).

An Item is an issue of this repository, never a pull request, that holds a `priority/*` label:
intake placed it, or a person did. A Candidate is an open issue that holds none. An issue that a
bot of `roadmap.skip_authors` opened, such as the Dependency Dashboard of Renovate, is neither
(`roadmap_issues`, #6038), and neither is the onboarding issue of the Service: it is a status
record whose body starts with the onboarding marker (`is_onboarding_issue`, #8469). A Milestone is
a GitHub milestone: a planning bucket with any title. Its number identifies it, so a rename keeps
it, and its due date orders it. Both adapters keep the same promises: reads page through every
result, and a read that cannot complete raises instead of returning an empty or partial result. No
store reads or writes a project board.

**Fields.** Each of an Item's Status, Priority, Value, Effort and Owner is one label family: the label
is the field's name and the value, lower case, with a hyphen for each space (`status/in-progress`
for In Progress). A field has the value of the family's label, or none when the issue holds no
label of the family. A family that holds more than one label has the value the job record does
not name, as the job wrote the other; with more than one such, the first in the family's order.
A job sets a field by replacing every label of the family with the value's label.

**The job record.** Every field write also records the value it set, so a job can tell a person's
change from its own (ADR 0042). The record also holds the marks of refine and of stage on an Item,
which change no field. It is a JSON object in a hidden block at the end of the issue body
(`<!-- devops-roadmap-record {...} -->`): the body every read returns holds no block, and a body
write keeps the issue's block. A block that is not a JSON object reads as an empty record, and
the next record write replaces it.

**The issue of a record.** A record is the record of the issue that a job wrote it for (#7347). An
issue that a person transfers to another repository keeps its body, so its record names the
branches and the pull requests of the repository that it left. A read gives an empty record, and
`foreign_record` on the Item, when a branch that the block names (`stage.branch`,
`implement.branch`, the branch of `stage.pending`) names another issue number (`own_record`). The
next record write of the issue replaces such a block: it merges into no key of it
(`record_block`).

**Changes.** A write never trusts what the store read: it reads the issue first, and a job's
write of a field someone changed since the store read it raises `RoadmapItemChangedError` before
it changes anything, unless the issue already holds the value it writes, so a job never reverts
a change it did not see (ADR 0042).
"""

from __future__ import annotations

import json
import logging
import re
from collections.abc import Callable, Collection, Iterable, Iterator, Mapping, Sequence
from datetime import UTC, date, datetime
from enum import StrEnum
from functools import cached_property
from typing import (
    TYPE_CHECKING,
    Annotated,
    Any,
    Final,
    NamedTuple,
    Protocol,
    cast,
    get_args,
    runtime_checkable,
)

from markdown_it import MarkdownIt
from pydantic import (
    BaseModel,
    ConfigDict,
    Discriminator,
    Field,
    Tag,
    TypeAdapter,
    field_validator,
)
from pydantic import ValidationError as MalformedRecordError

from devops_cli.config.constants import (
    CONST_ROADMAP_EPIC_LABEL,
    CONST_ROADMAP_ONBOARD_ISSUE_MARKER,
    CONST_ROADMAP_OWNER_VALUES,
    CONST_ROADMAP_PRIORITY_VALUES,
    CONST_ROADMAP_RECORD_MARKER,
    CONST_ROADMAP_SIZE_OPTIONS,
    CONST_ROADMAP_STATUS_BLOCKED,
    CONST_ROADMAP_STATUS_VALUES,
    CONST_ROADMAP_TASK_LABEL,
)
from devops_cli.exceptions.git import GitHubOperationError
from devops_cli.exceptions.roadmap import RoadmapItemChangedError
from devops_cli.lang import MESSAGES
from devops_cli.roadmap.stores.comment_registry import (
    CommentJob,
    CommentKind,
    CommentTarget,
    JobComment,
)

if TYPE_CHECKING:
    from devops_cli.roadmap.stores.github_store import GhRunner
    from devops_cli.roadmap.stores.listing_snapshot import IncrementalListing

logger = logging.getLogger(__name__)

# ── Vocabulary ────────────────────────────────────────────────────────────────


class GitHubState(StrEnum):
    """The open or closed state GitHub gives an issue or a milestone."""

    OPEN = "open"
    CLOSED = "closed"


class ItemField(StrEnum):
    """A field of an Item that a job sets and the job record remembers, held by one label
    family.

    Each member's lower-cased name is the attribute that holds it on `Item`, and the prefix of
    its labels.
    """

    STATUS = "Status"
    PRIORITY = "Priority"
    VALUE = "Value"
    EFFORT = "Effort"
    OWNER = "Owner"


FIELD_VALUES: Mapping[ItemField, tuple[str, ...]] = {
    ItemField.STATUS: CONST_ROADMAP_STATUS_VALUES,
    ItemField.PRIORITY: CONST_ROADMAP_PRIORITY_VALUES,
    ItemField.VALUE: CONST_ROADMAP_SIZE_OPTIONS,
    ItemField.EFFORT: CONST_ROADMAP_SIZE_OPTIONS,
    ItemField.OWNER: CONST_ROADMAP_OWNER_VALUES,
}
"""Each field's values, in the order of its label family."""


class CloseReason(StrEnum):
    """Why an issue was closed, named as GitHub's `state_reason` names it."""

    COMPLETED = "completed"
    NOT_PLANNED = "not_planned"
    DUPLICATE = "duplicate"


def already_closed(number: int, details: dict[str, object]) -> GitHubOperationError:
    """The error of a close of issue `number`, which is closed now: GitHub ignores a reason
    unless the state changes, so the close is refused before any write (#1658)."""
    return GitHubOperationError(
        f"#{number} is already closed, and GitHub ignores a reason unless the state changes. "
        f"Reopen it first with `devops gh issue reopen {number}`.",
        operation="roadmap.issue.close",
        details=details,
    )


class EvidenceKind(StrEnum):
    """What a piece of evidence for a P0 is (#742): a GitHub security advisory, a failed Actions
    run of this repository, or the commit of this repository that introduced a regression."""

    ADVISORY = "advisory"
    FAILED_RUN = "failed_run"
    REGRESSION_COMMIT = "regression_commit"


class ChangeKind(StrEnum):
    """What happened to an issue, as the repository's issue events report it. A field change
    is a `labeled` or `unlabeled` event of its family's label (ADR 0077)."""

    LABELED = "labeled"
    UNLABELED = "unlabeled"
    CLOSED = "closed"
    REOPENED = "reopened"


class RefineRecordKey(StrEnum):
    """What refine records in an Item's job record (#744): the body hash outside the section,
    the section hash, whether the proposal needs splitting, the body hash a reply that never
    validated was about (#1539), the next step the item waits on with the open items that
    block it (#1758), the repository paths whose code the proposal cites as the cause of
    the block (#2005), and the creation time of the newest comment that the cap on refine's
    comments last left with no answer (#2475), the URL of the covering tool that the
    alternatives check found and refine asked the model about (#2652), and the numbers of the issues
    that refine filed for the deferred parts of the item, comma separated (#2423), and the body
    hash of a round that looked again at an item after the stage job returned it: a second
    return on the same body waits on a person (#3483), and the verdict of the review of an item
    that a bot opened (`JudgeVerdict`, #3502). A round whose job failed records the count of its
    tries on the body, the names of the failed checks and the last error (#3632), and a refusal of
    the review also records its open findings, one on each line, which the next round gives to the
    model (#4798). A round that
    reads the comments of an item that waits records what they gave: the count of comments the
    issue listing carried, the time of refine's last comment, and the issues and paths that the
    text of the wait names, comma separated. A later round reads the comments again only when the
    count moved (#3667). A round whose model call failed records the time, the step and the class
    of the failure, so the next round leaves the item out until the wait of the class passes
    (#4061). A round records the version of the rules that set its next step
    (`CONST_ROADMAP_REFINE_RULES_SINCE`, #4795), also when its job fails (#8185). A round that
    writes a result records the time at
    which it read the comments (`refine.read_at`, #6371). A round that asks an owner question
    records the number of the item whose comment holds its frame (#6196). A try that extends the
    soft cap records the id of its decision line in `refine.decision_id`, until a round reads the
    end of the tries (#9116). A round whose job failed records the class of the failed job in
    `refine.failure_class`, which is `form_check` or `none`, while `refine.failed_class` stays the
    class of a failed model call (#10219)."""

    BODY_HASH = "refine.body_hash"
    SECTION_HASH = "refine.section_hash"
    NEEDS_SPLIT = "refine.needs_split"
    FAILED_BODY_HASH = "refine.failed_body_hash"
    NEXT_STEP = "refine.next_step"
    BLOCKED_BY = "refine.blocked_by"
    BLOCK_PATHS = "refine.block_paths"
    CAPPED_AFTER = "refine.capped_after"
    ALTERNATIVES_ASKED = "refine.alternatives_asked"
    DEFERRED = "refine.deferred"
    RETURNED_BODY_HASH = "refine.returned_body_hash"
    JUDGE = "refine.judge"
    TRIES = "refine.tries"
    DECISION_ID = "refine.decision_id"
    FAILED_CHECK = "refine.failed_check"
    FAILURE = "refine.failure"
    JUDGE_FINDINGS = "refine.judge_findings"
    COMMENTS_SEEN = "refine.comments_seen"
    COMMENTED_AT = "refine.commented_at"
    WAIT_REFS = "refine.wait_refs"
    WAIT_UNTIL = "refine.wait_until"
    READ_AT = "refine.read_at"
    REPEATED_AT = "refine.repeated_at"
    FAILED_AT = "refine.failed_at"
    FAILED_STEP = "refine.failed_step"
    FAILED_CLASS = "refine.failed_class"
    FAILURE_CLASS = "refine.failure_class"
    RULES = "refine.rules"
    RELEASE_TAG = "refine.release_tag"
    FRAME = "refine.frame"
    CANNOT_BUILD = "refine.cannot_build"
    AGENT_COMMAND = "refine.agent_command"
    AGENT_LATEST_START = "refine.agent_latest_start"
    # The hash of resolve's answers that refine's last round read (#4806).
    RESOLVE_ANSWERS_HASH = "refine.resolve_answers_hash"
    JOB = "refine.job"
    JOB_AT = "refine.job_at"
    JOB_DEADLINE = "refine.job_deadline"
    JOB_RESULT = "refine.job_result"
    ATTEMPTS = "refine.attempts"


class JudgeVerdict(StrEnum):
    """What the review of refine's proposal for an item that a bot opened found (#3502):
    `APPROVED` it found no open defect, and `REFUSED` it found one."""

    APPROVED = "approved"
    REFUSED = "refused"


class Verdict(StrEnum):
    """What an alternatives check found (#2650): `COVERS` one tool covers the whole need,
    `PARTLY` one covers a part, `NONE` the search found no tool, `NOT_APPLICABLE` the item is in a
    skip class, such as a `docs` item, and the job made no search (#2946), `REJECTED` an ADR of the
    repository rejected the tool that the model found, and `IN_USE` the item already names it
    (#3505). The model cannot give `NOT_APPLICABLE`, `REJECTED` or `IN_USE` as its verdict. The job
    sets `NOT_APPLICABLE` for a skip class, and it sets the other two when the text confirms what
    the model proposes. The job records the verdict, and refine reads it (#2652)."""

    COVERS = "covers"
    PARTLY = "partly"
    NONE = "none"
    NOT_APPLICABLE = "not-applicable"
    REJECTED = "rejected"
    IN_USE = "in-use"


class AlternativesRecordKey(StrEnum):
    """What `devops roadmap alternatives` records in an Item's job record (#2650): when the check
    ran, the hash of the body it read outside its own block and the refine section, its verdict,
    and the URL of the tool it found, if any. It also records the canonical id of the tool and the
    hash of the ADRs that the model read (#4661). When the last check failed, the record holds the
    time of the failure and the class of its error (#2949) until a check is written. It holds the
    failure class too, a `FailureClass` value, and, for a failure of the infrastructure, how many of
    them came in a row on the text with the hash in `INFRA_FAILURES_BODY` (#11686). `REFS` holds
    the links that the reference step wrote in mode `on`, with a space between them (#4672).
    `BRAIN_USED` holds the ids of the brain entries that the digest of the check used, at most 10,
    with a space between them (#4682)."""

    CHECKED_AT = "alternatives.checked_at"
    BODY_HASH = "alternatives.body_hash"
    VERDICT = "alternatives.verdict"
    TOOL = "alternatives.tool"
    TOOL_ID = "alternatives.tool_id"
    TOOL_NAME = "alternatives.tool_name"
    ADR_HASH = "alternatives.adr_hash"
    ADR_CONFLICT = "alternatives.adr_conflict"
    FAILED_AT = "alternatives.failed_at"
    FAILED_ERROR = "alternatives.failed_error"
    FAILED_REASON = "alternatives.failed_reason"
    FAILED_CLASS = "alternatives.failed_class"
    INFRA_FAILURES = "alternatives.infra_failures"
    INFRA_FAILURES_BODY = "alternatives.infra_failures_body"
    REFS = "alternatives.refs"
    BRAIN_USED = "alternatives.brain_used"
    JOB = "alternatives.job"
    JOB_AT = "alternatives.job_at"
    JOB_DEADLINE = "alternatives.job_deadline"
    JOB_RESULT = "alternatives.job_result"
    ATTEMPTS = "alternatives.attempts"


class StageRecordKey(StrEnum):
    """What the stage job records in an Item's job record (#2654): the staged branch, the number
    of its draft pull request, the commit it ends on, the task group over the budget that stopped
    the item, which a person decides, and the file cap in tokens of the measure that made the stop:
    a stop under another cap is stale. The task groups with their measures in tokens are in the
    plan-state comment of the pull request, and in no record key (#6197). The
    Service records `stage.ready`, the number of the draft pull request that it has seen leave the
    draft state (#2865), and `stage.needs_fix`, the number of the draft that it left a draft. When the last plan or write of the item failed, the record
    holds the time of the failure and the type of its error (#3493), the step that failed
    (`stage.failed_step`, `plan` or `apply`) and the failure class (`stage.failed_class`, a
    `FailureClass` value from the type of the error, #4056), until a run stages the item or stops
    it on the budget. `stage.plan_defects` counts the `plan_defect` failures of the item on the
    body whose hash `stage.plan_defects_body` holds (#4491): a body edit starts a new count, and
    the job clears both keys when it stages the item or returns it to New at the limit.
    `stage.text_hash` is the hash of the text that the plan came from
    (#3503). When a person closes the plan pull request with no merge, the job clears every key and
    records the rejection in `stage.rejected` as JSON (#3503): the pull request, the hash of the
    text that the plan came from, the time of the close and the files that the reason names. The
    job writes `stage.pending`, the branch name and the time as JSON, before it pushes the branch
    and clears it in the record after the draft (#4051): an open item with the mark, a pushed
    branch and no `stage.pr` is an orphan that a later round removes. A stage Job runs one item in
    a pod of its own (#5483). Before the Service creates the Job, it checks the item out:
    `stage.job` names the Job, `stage.job_at` holds the time of the check-out and
    `stage.job_deadline` the time at which the deadline of the Job ends. At its end the Job checks
    in: it writes `stage.job_result`, the Job, its result and the time as JSON, and clears the
    check-out, in one write. These four keys belong to the check-out, so no write of a plan, a
    removal or a rejection clears them (`STAGE_JOB_KEYS`). `stage.size` holds the plan size
    (`groups`, `tasks`, `requirements`, `paths`) as JSON (#4815); a removal and a rejection keep
    it (`STAGE_PLAN_KEYS` and `STAGE_REMOVAL_KEYS` omit it), and the next plan overwrites it. The
    implement round reads the effort that a planned bug item lacks from it (#11289). The
    stage row of the Service checks in
    for a Job that ended with no check-in (#4559), and records each eviction that it frees in
    `stage.evictions`, the hash of the body and the count as JSON. `stage.kept_tip` is the commit
    at which the row `cleanup` kept the branch of a closed plan, because the commit is not the
    head of the pull request: the row reads the pull request again only for another commit
    (#11716)."""

    BRANCH = "stage.branch"
    PR = "stage.pr"
    SHA = "stage.sha"
    NEEDS_SPLIT = "stage.needs_split"
    FILE_CAP = "stage.file_cap"
    READY = "stage.ready"
    NEEDS_FIX = "stage.needs_fix"
    FAILED_AT = "stage.failed_at"
    FAILED_ERROR = "stage.failed_error"
    FAILED_DETAIL = "stage.failed_detail"
    FAILED_STEP = "stage.failed_step"
    FAILED_CLASS = "stage.failed_class"
    PLAN_DEFECTS = "stage.plan_defects"
    PLAN_DEFECTS_BODY = "stage.plan_defects_body"
    TEXT_HASH = "stage.text_hash"
    REJECTED = "stage.rejected"
    PENDING = "stage.pending"
    JOB = "stage.job"
    JOB_AT = "stage.job_at"
    JOB_DEADLINE = "stage.job_deadline"
    JOB_RESULT = "stage.job_result"
    ATTEMPTS = "stage.attempts"
    EVICTIONS = "stage.evictions"
    SIZE = "stage.size"
    KEPT_TIP = "stage.kept_tip"


# The keys of the check-out and the check-in of a stage Job (#5483).
STAGE_JOB_KEYS: Final[frozenset[StageRecordKey]] = frozenset(
    {
        StageRecordKey.JOB,
        StageRecordKey.JOB_AT,
        StageRecordKey.JOB_DEADLINE,
        StageRecordKey.JOB_RESULT,
        StageRecordKey.ATTEMPTS,
    }
)
# The keys of the plan of an item: a rejection of its plan clears them, and keeps the keys of the
# check-out and `stage.size` (#4815).
STAGE_PLAN_KEYS: Final[tuple[StageRecordKey, ...]] = tuple(
    key for key in StageRecordKey if key not in STAGE_JOB_KEYS and key is not StageRecordKey.SIZE
)
# The failure ledger of an item (#4559): its last failure, its count toward
# `roadmap.stage.plan_defect_limit` and its free evictions. A removal of a staged branch or an
# orphan keeps them, so the item waits for its class and the count grows. A publish clears the
# failure and the count.
STAGE_LEDGER_KEYS: Final[frozenset[StageRecordKey]] = frozenset(
    {
        StageRecordKey.FAILED_AT,
        StageRecordKey.FAILED_ERROR,
        StageRecordKey.FAILED_DETAIL,
        StageRecordKey.FAILED_STEP,
        StageRecordKey.FAILED_CLASS,
        StageRecordKey.PLAN_DEFECTS,
        StageRecordKey.PLAN_DEFECTS_BODY,
        StageRecordKey.EVICTIONS,
    }
)
# The keys that a removal of a staged branch or an orphan clears: the keys of the plan but the
# failure ledger.
STAGE_REMOVAL_KEYS: Final[tuple[StageRecordKey, ...]] = tuple(
    key for key in STAGE_PLAN_KEYS if key not in STAGE_LEDGER_KEYS
)


class FixChecksRecordKey(StrEnum):
    """What the step `fix-checks` records in an Item's job record (#5023): `fix_checks.key` is
    the head commit and the check name `<head>:<check>`, `fix_checks.rounds` counts the rounds on that
    pull request, `fix_checks.errors` counts the errors, `fix_checks.result` holds the result,
    `fix_checks.failure` holds the failure class of that result (#11284), and
    `fix_checks.heads` records the distinct heads seen. The watch row writes `fix_checks.units` in
    mode `on`: a JSON object of the attempt, the outcome, the failure class and the next allowed time
    of each fix unit `<pr>:<head>:<check>`, so the TTL of a Job does not reset them (#6018). A round
    that did not judge the work writes only the unit (`is_lost`, #11284). A round that extends
    the soft cap writes `fix_checks.decision_id`: the ids of its decision lines, comma separated,
    which the run that reads the end of the work settles with an outcome line (#9116)."""

    KEY = "fix_checks.key"
    ROUNDS = "fix_checks.rounds"
    ERRORS = "fix_checks.errors"
    RESULT = "fix_checks.result"
    FAILURE = "fix_checks.failure"
    HEADS = "fix_checks.heads"
    UNITS = "fix_checks.units"
    DECISION_ID = "fix_checks.decision_id"


class ReviewRecordKey(StrEnum):
    """What the step `review` records in an Item's job record (#5969): `review.pull` is the pull
    request that `review.rounds` counts the written verdicts of, `review.key` is the pull request,
    the head and the hash of the text of the item that the last verdict judged
    (`<pull>:<head>:<text hash>`), `review.verdict` is that verdict and `review.source` whether a
    rule or the model gave it. A verdict on another pull request starts the count again.
    `review.text` is the hash of the issue text that an Issue changed verdict answered, so the same
    text gives no second one (#6024). `review.wait` is the head and the time of the first wait on
    CI infrastructure (`<head> <time>`), and `review.discard` the pull request and the head of a
    discard that started (`<pull>:<head>`), so a later call ends it. `review.tries` counts the
    review Jobs of a head (`ReviewTries`), and `review.stopped` is the pull request and the head
    that the watch row stopped for its reviews (`<pull>:<head>`), so a head stops once (#5521)."""

    PULL = "review.pull"
    ROUNDS = "review.rounds"
    KEY = "review.key"
    VERDICT = "review.verdict"
    SOURCE = "review.source"
    TEXT = "review.text"
    WAIT = "review.wait"
    DISCARD = "review.discard"
    TRIES = "review.tries"
    STOPPED = "review.stopped"


class FixChecksResult(StrEnum):
    """The result of the fix-checks step on a pull request (#5023), in `fix_checks.result`.
    `rebased` is a round that pushed the branch rebased onto main with no fix: only main caused
    the failure, and the new head gets new checks (#6639)."""

    REPAIRED = "repaired"
    REBASED = "rebased"
    STOPPED = "stopped"
    SKIPPED = "skipped"
    WAIT = "wait"
    FAILED = "failed"
    PLANNED = "planned"
    READY = "ready"


class ImplementResult(StrEnum):
    """How the run of an implement Job ended (#4071). The runner records the word in
    `implement.result`, and the Service compares with it. `drafted` is the end of a run that opened
    or updated the draft pull request with the final title and body (#6559). `skipped` is the end
    of a Job whose own selection left its item out, so it ran no step (#8001)."""

    DRAFTED = "drafted"
    STOPPED = "stopped"
    YIELDED = "yielded"
    SKIPPED = "skipped"


class ImplementStep(StrEnum):
    """The step of an implement run that stopped it: the key of its name in
    `implement_step_names`. The result line of a stop holds the key as a name (#9275)."""

    REBASE = "rebase"
    AGENT = "agent"
    PUSH = "push"
    PULL_REQUEST = "pull_request"
    READY = "ready"


class ImplementRecordKey(StrEnum):
    """What the implement job records in an Item's job record (#2665): the commit the job ended on,
    the branch and the pull request it works on (#2714), the step that stopped the item and the
    class of its failure (#3065), the check that failed (#3476), the model requests and tokens of
    its runs as JSON, and the counts of the tool calls of its last run. A person clears
    `implement.stopped` with a comment. The Service records the runner Job it made for the item
    and, once the Job ended, its state (#2667), and the digest of the runner image that the template
    named when it made the Job (#2912): the digest of the stop that the Job leaves. The Service
    keeps the digest clears of an item as a JSON list, and the time of the last comment of a clear
    (#3481); a clear of a stop does not remove them. The Service also keeps the count of the Jobs
    that it started to continue a run that ended without a result (#3721).
    `implement.plan_summary` holds the plan title that the first `prepare` read, because
    `publish` puts the plan commit into a commit of the bot (#5341, #6670).
    `implement.checked_sha` and `implement.published_sha` hold the commit that `publish` pushed
    (#4070, #3702). The job clears them at the end of a drafted run.
    `implement.result` holds how the run of the job ended (`ImplementResult`, #4071). The job
    writes it as the last mark of its end and clears it in its first write, and the Service clears
    it when it records a new Job.
    `implement.spend_counted` holds the tokens of `implement.spend` that the token counter already
    holds (#4200): the Service writes it when it reports a Job, and a retry clears it with the
    spend. `implement.skips` counts the Jobs of the item in a
    row that ended `skipped`: the Service writes it when it reports such a Job, and clears it at
    the report of a Job with another end (#8001). `implement.left_action` holds the action left
    with the stop (#3648), as a value of `FailureAction`, so a person reads it in
    `devops roadmap explain` and `devops roadmap inbox`; a retry and each clear rule of the
    Service remove it with the stop. `implement.stop_step` holds the key of the step of the stop
    (`ImplementStep`) and `implement.stop_error` the class name of its error, which the Service
    writes on the result line of the Job (#9275); they go with the stop.
    `implement.cancel_try` holds the value `<pull>:<head sha>` of the cancelled check or the failed
    check of class `ci_infra` that got the one new try of the item (#11599, #11652).
    `implement.brain` holds what the last run got of the project brain as JSON (`JobBrain`, #9695):
    ids and counts, no text of an entry."""

    SHA = "implement.sha"
    BRANCH = "implement.branch"
    PR = "implement.pr"
    STOPPED = "implement.stopped"
    STOP_STEP = "implement.stop_step"
    STOP_ERROR = "implement.stop_error"
    FAILURE = "implement.failure"
    LEFT_ACTION = "implement.left_action"
    CHECK = "implement.check"
    CANCEL_TRY = "implement.cancel_try"
    PLAN_SUMMARY = "implement.plan_summary"
    CHECKED_SHA = "implement.checked_sha"
    PUBLISHED_SHA = "implement.published_sha"
    RESULT = "implement.result"
    SPEND = "implement.spend"
    SPEND_COUNTED = "implement.spend_counted"
    JOB = "implement.job"
    JOB_AT = "implement.job_at"
    JOB_DEADLINE = "implement.job_deadline"
    JOB_RESULT = "implement.job_result"
    ATTEMPTS = "implement.attempts"
    JOB_STATE = "implement.job_state"
    JOB_DIGEST = "implement.job_digest"
    CONTINUATIONS = "implement.continuations"
    REPAIR_ROUNDS = "implement.repair_rounds"
    SKIPS = "implement.skips"
    TOOLS = "implement.tools"
    BRAIN = "implement.brain"


class RetitleRecordKey(StrEnum):
    """What the retitle step records in an Item's job record (#4038, #5507): `retitle.skipped`
    holds a hash of the title, the body and the `stage.pr` mark that the step read when a person's
    edit kept the title; `retitle.fault` names the broken rules; `retitle.checked` records the
    last checked hash so capped passes resume with remaining items."""

    SKIPPED = "retitle.skipped"
    FAULT = "retitle.fault"
    CHECKED = "retitle.checked"


class IntakeRecordKey(StrEnum):
    """What intake records in an Item's job record (#4395): `intake.jev_shadow` holds the shadow
    observation of Jev for the proposal of the Item (`ShadowObservation`), as compact JSON. It
    holds the time of the proposal and, for each field, the answer of Jev, its probability and the
    answer of the triage model. It holds no text of the issue. Intake writes it in the same write
    as the Priority, only while `intake.proposal` is `shadow`. `intake.duplicate_of` holds the
    issue or the pull request that fixed the Item before (#5509), with the time of the flag, as
    compact JSON (`DuplicateFlag` of `intake_flag.py`). Intake writes it in the same write as the
    Priority."""

    JEV_SHADOW = "intake.jev_shadow"
    DUPLICATE_OF = "intake.duplicate_of"
    JOB = "intake.job"
    JOB_AT = "intake.job_at"
    JOB_DEADLINE = "intake.job_deadline"
    JOB_RESULT = "intake.job_result"
    ATTEMPTS = "intake.attempts"


class ConsolidateRecordKey(StrEnum):
    """What the consolidate job records in an Item's job record (#3740): `consolidate.declined`
    holds the ids of the groups that a person declined for the Item as the anchor, joined by
    commas. A group id follows its members, so a group whose members changed is a new group."""

    DECLINED = "consolidate.declined"


class OwnerQuestionRecordKey(StrEnum):
    """What a job records when it posts an owner question (#3077): `owner_question.hash` is the
    hash of the question and its option texts, `owner_question.text` is the question, and
    `owner_question.answer` is the answer that a trusted reply gave. A record with a hash and no
    answer is an open question, which `devops roadmap inbox` lists and which the next round of
    refine reads."""

    HASH = "owner_question.hash"
    TEXT = "owner_question.text"
    ANSWER = "owner_question.answer"


class FixConflictRecordKey(StrEnum):
    """What the step `fix-conflict` records in an Item's job record (#5019, #5028):
    `fix_conflict.key` is `<base commit>:<head>`,
    `fix_conflict.rounds` counts the rounds on that pull request,
    `fix_conflict.files` holds the conflicted files,
    `fix_conflict.result` its result,
    `fix_conflict.units` its waiting/ended Job unit records,
    `fix_conflict.decision_id` the ids of the decision lines of the rounds that extended the soft
    cap, comma separated, until a run reads the end of the work (#9116).
    """

    KEY = "fix_conflict.key"
    ROUNDS = "fix_conflict.rounds"
    FILES = "fix_conflict.files"
    RESULT = "fix_conflict.result"
    UNITS = "fix_conflict.units"
    DECISION_ID = "fix_conflict.decision_id"


class ClaimRecordKey(StrEnum):
    """What the claim of an Item records in its job record (#5118): the Status that the claim
    replaced, restored when an agent claim is released, and when an agent claimed the Item
    (#8937)."""

    REPLACED_STATUS = "claim.replaced_status"
    AT = "claim.at"


class ResolveRecordKey(StrEnum):
    """Job record keys written by `devops roadmap resolve` (#4805)."""

    INPUT_HASH = "resolve.input_hash"
    ANSWERS = "resolve.answers"
    OWNER_ASKED = "resolve.owner_asked"
    COMMENTED_AT = "resolve.commented_at"
    FAILED_REASON = "resolve.failed_reason"
    # The hash of the answers of the last answers comment, and when it was posted (#4808).
    ANSWERS_HASH = "resolve.answers_hash"
    ANSWERED_AT = "resolve.answered_at"
    # Whether the item changed its status or closed within 7 days of the answer (#4808).
    USEFUL = "resolve.useful"


class SplitRecordKey(StrEnum):
    """Job record keys written by `devops roadmap split` (#4819)."""

    INPUT_HASH = "split.input_hash"
    # The planned parts of a split that has not ended. The last write of the split clears it.
    PLAN = "split.plan"
    PARTS = "split.parts"
    FILED_AT = "split.filed_at"
    DECLINED = "split.declined"
    # Whether a part of the item moved or closed within 7 days of `split.filed_at` (#8307).
    USEFUL = "split.useful"


class InheritRecordKey(StrEnum):
    """Job record keys written by `devops roadmap step inherit` (#5510)."""

    SOURCE = "inherit.source"
    AT = "inherit.at"


class WatchRecordKey(StrEnum):
    """Job record keys written by the `watch` row (#5505)."""

    CYCLES = "watch.cycles"


class PremiseRecordKey(StrEnum):
    """Job record keys written by the triage premise step (#5508)."""

    VERDICT = "premise.verdict"
    RULE = "premise.rule"
    REASON = "premise.reason"
    AT = "premise.at"
    BODY_HASH = "premise.body_hash"
    CAUSE = "premise.cause"


class TaskRecordKey(StrEnum):
    """Job record keys written by the task job (#11368): `task.body_hash` is the hash of the text
    that the last run read, when that run left the item open. For an alert issue (#12183),
    `task.alert_episode` is the episode that the last investigation read, and `task.alert_runs`
    holds the times of its runs of the last 24 hours, with a space between them."""

    BODY_HASH = "task.body_hash"
    ALERT_EPISODE = "task.alert_episode"
    ALERT_RUNS = "task.alert_runs"


_RecordKey = (
    Annotated[ItemField, Tag("ItemField")]
    | Annotated[RefineRecordKey, Tag("RefineRecordKey")]
    | Annotated[AlternativesRecordKey, Tag("AlternativesRecordKey")]
    | Annotated[StageRecordKey, Tag("StageRecordKey")]
    | Annotated[FixChecksRecordKey, Tag("FixChecksRecordKey")]
    | Annotated[ReviewRecordKey, Tag("ReviewRecordKey")]
    | Annotated[ImplementRecordKey, Tag("ImplementRecordKey")]
    | Annotated[RetitleRecordKey, Tag("RetitleRecordKey")]
    | Annotated[IntakeRecordKey, Tag("IntakeRecordKey")]
    | Annotated[ConsolidateRecordKey, Tag("ConsolidateRecordKey")]
    | Annotated[OwnerQuestionRecordKey, Tag("OwnerQuestionRecordKey")]
    | Annotated[FixConflictRecordKey, Tag("FixConflictRecordKey")]
    | Annotated[ClaimRecordKey, Tag("ClaimRecordKey")]
    | Annotated[ResolveRecordKey, Tag("ResolveRecordKey")]
    | Annotated[SplitRecordKey, Tag("SplitRecordKey")]
    | Annotated[InheritRecordKey, Tag("InheritRecordKey")]
    | Annotated[WatchRecordKey, Tag("WatchRecordKey")]
    | Annotated[PremiseRecordKey, Tag("PremiseRecordKey")]
    | Annotated[TaskRecordKey, Tag("TaskRecordKey")]
)
# The tag of the enum that holds each key this version reads. The other keys are another version's,
# kept as they are.
_FAMILY_OF_KEY: Final = {
    key.value: tag.tag for family, tag in map(get_args, get_args(_RecordKey)) for key in family
}
# `Discriminator` finds the enum of a key with one lookup. A plain union asks one enum after the
# other, and each enum that does not hold the key raises (#11437).
JobRecord = dict[Annotated[_RecordKey, Discriminator(_FAMILY_OF_KEY.get)], str | None]

# ── Models ────────────────────────────────────────────────────────────────────


class Milestone(BaseModel):
    """A GitHub milestone, a planning bucket: its number identifies it and its due date orders
    it. The title is any text. `closed_at` is when it last closed."""

    model_config = ConfigDict(frozen=True)

    number: int
    title: str
    description: str = ""
    state: GitHubState = GitHubState.OPEN
    due_on: date | None = None
    open_issues: int = 0
    closed_issues: int = 0
    closed_at: datetime | None = None


class Candidate(BaseModel):
    """An open issue of this repository that holds no `priority/*` label."""

    model_config = ConfigDict(frozen=True)

    number: int
    title: str
    url: str
    labels: tuple[str, ...] = ()
    milestone: str | None = None


class Item(BaseModel):
    """An issue of this repository with its fields and job record.

    State, labels and the milestone title come from the issue; Status, Priority, Value, Effort
    and Owner from its label families (`field_values`). The job record holds the last value the
    store set for each field; a field missing from it was never set by a job. `body` is the
    issue's body, with no record block, as the read the Item came from gave it, so a job can
    judge an Item by its text without a read of each issue. `author_association` is the
    author's relation to the repository, and `author_login` the author's login, as on
    `IssueRecord`: the jobs take only an Item that the owner, a member or a collaborator opened,
    or that the bot of the Service App or of the workflows opened (#2478, #3502). `sub_issues` is how many
    sub-issues the issue has, and `sub_issues_completed` how many of them are closed, as on
    `IssueRecord`: an Item with an open one is a tracker (#8218). `parent` is the
    number of the issue that has the Item as a sub-issue, as on `IssueRecord` (#6450). `updated_at`
    is when the issue last changed, and `comments` how many comments it holds, as on `IssueRecord`.
    `foreign_record` says that the body holds a record that was written for another issue, as on
    `IssueRecord`: `job_record` is then empty.
    """

    model_config = ConfigDict(frozen=True)

    number: int
    title: str
    url: str
    body: str = ""
    state: GitHubState = GitHubState.OPEN
    state_reason: str | None = None
    labels: tuple[str, ...] = ()
    milestone: str | None = None
    author_association: str | None = None
    author_login: str | None = None
    sub_issues: int = 0
    sub_issues_completed: int = 0
    parent: int | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None
    closed_at: datetime | None = None
    comments: int = 0
    status: str | None = None
    priority: str | None = None
    value: str | None = None
    effort: str | None = None
    owner: str | None = None
    job_record: JobRecord = Field(default_factory=dict)
    foreign_record: bool = False

    def field_value(self, field: ItemField) -> str | None:
        """The Item's current value for `field`, to compare with its job record."""
        return cast(str | None, getattr(self, field.name.lower()))

    def holds_service_stop(self) -> bool:
        """Whether the Item is Blocked with the label that a job last recorded, and a stop is on
        record: the Blocked label is no one that a person set by hand."""
        return (
            self.status == CONST_ROADMAP_STATUS_BLOCKED
            and self.job_record.get(ItemField.STATUS) == CONST_ROADMAP_STATUS_BLOCKED
            and bool(self.job_record.get(ImplementRecordKey.STOPPED))
        )

    @property
    def is_tracker(self) -> bool:
        """Whether the Item is a tracker: it has an open sub-issue or the label `type/epic`, so
        its sub-issues deliver it and no job plans or refines it of its own (#1985, #3703). A
        parent whose sub-issues are all closed has nothing left to deliver it (#8218)."""
        return (
            self.sub_issues > self.sub_issues_completed or CONST_ROADMAP_EPIC_LABEL in self.labels
        )

    @property
    def is_task(self) -> bool:
        """Whether the Item is a task: it has the label `type/task`, so no code and no test are
        written for it and no planning or build job takes it (#10722). A person or an agent closes
        it with an evidence comment."""
        return CONST_ROADMAP_TASK_LABEL in self.labels

    @property
    def is_parent(self) -> bool:
        """Whether the Item has a sub-issue, open or closed, or the label `type/epic`. The
        dependency rule reads this test: a parent with only closed sub-issues is delivered, so it
        holds no dependent back (#6450, #8218)."""
        return self.sub_issues > 0 or CONST_ROADMAP_EPIC_LABEL in self.labels


class ItemTree:
    """The sub-issue links of the Items of one read (#6450): the parent of each Item, and the open
    Items under each issue. The issue listing of GitHub gives the parent of each issue, so the
    tree sends no request for each Item. It calls `read` the first time a caller asks for a link,
    so a caller that asks for none reads nothing: refine gives `store.items` and reads the whole
    listing only when a dependency is an open tracker."""

    def __init__(self, read: Callable[[], Sequence[Item]] = lambda: ()) -> None:
        self._read = read

    @classmethod
    def of(cls, items: Sequence[Item]) -> ItemTree:
        """The tree of the Items `items` that the caller already holds."""
        return cls(lambda: items)

    @cached_property
    def _items(self) -> Sequence[Item]:
        """The Items of the read, read once."""
        return self._read()

    @cached_property
    def _items_by_number(self) -> dict[int, Item]:
        """The Items of the read by their issue number."""
        return {item.number: item for item in self._items}

    def item(self, number: int) -> Item | None:
        """The Item with issue number `number` in the read, or None."""
        return self._items_by_number.get(number)

    @cached_property
    def _parents(self) -> dict[int, int]:
        """The parent of each Item of the read that has one."""
        return {item.number: item.parent for item in self._items if item.parent is not None}

    @cached_property
    def _open_children(self) -> dict[int, tuple[Item, ...]]:
        """The open Items of the read under each issue, lowest number first."""
        children: dict[int, list[Item]] = {}
        for item in sorted(self._items, key=lambda each: each.number):
            if item.parent is not None and item.state is GitHubState.OPEN:
                children.setdefault(item.parent, []).append(item)
        return {parent: tuple(held) for parent, held in children.items()}

    def ancestors(self, item: Item) -> tuple[int, ...]:
        """The parent of `item`, the parent of that, and so on, nearest first, as far as the read
        holds the links. The parent of `item` is the one that `item` itself names."""
        chain: list[int] = []
        number = item.parent
        while number is not None and number != item.number and number not in chain:
            chain.append(number)
            number = self._parents.get(number)
        return tuple(chain)

    def open_sub_issues(self, number: int) -> tuple[Item, ...]:
        """The open Items of the read whose parent is issue `number`, lowest number first."""
        return self._open_children.get(number, ())


class Change(BaseModel):
    """One change to an issue, with who made it and when; `label` names the label a `labeled`
    or `unlabeled` change added or removed."""

    model_config = ConfigDict(frozen=True)

    kind: ChangeKind
    number: int
    actor: str | None
    at: datetime
    label: str | None = None


class IssueRecord(BaseModel):
    """What the repository's issue listing says about one issue or pull request.

    `body` holds no record block: `job_record` is what the block held. `milestone` is the title
    of the issue's milestone. `author_association` is GitHub's word for the author's relation
    to the repository, such as `OWNER`, `COLLABORATOR` or `NONE`, and `author_login` is the
    author's login, such as `devops-cli-service[bot]`. `updated_at` is when the issue
    last changed: any write to it, a comment included, moves it. `comments` is how many comments
    the issue holds, which only a comment moves: a write to the body or the labels does not.
    `sub_issues` is how many
    sub-issues GitHub records for the issue, open or closed, and `sub_issues_completed` is how
    many of them are closed (#8218). `parent` is the number of the issue
    of the same repository that has the issue as a sub-issue. `blocked_by` is how many issues
    GitHub records as blocking the issue, open or closed (#1127). `merged_at` is when a pull
    request merged, from `pull_request.merged_at` of the listing, and None for an issue and for a
    pull request that did not merge (#4692). `foreign_record` says that the block of the body holds
    a record that was written for another issue (`own_record`, #7347): `job_record` is then empty,
    and the next record write of the issue replaces the block.
    """

    model_config = ConfigDict(frozen=True)

    id: int = 0
    number: int
    title: str
    url: str
    body: str = ""
    state: GitHubState = GitHubState.OPEN
    state_reason: str | None = None
    labels: tuple[str, ...] = ()
    milestone: str | None = None
    pull_request: bool = False
    author_association: str | None = None
    author_login: str | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None
    closed_at: datetime | None = None
    merged_at: datetime | None = None
    comments: int = 0
    sub_issues: int = 0
    sub_issues_completed: int = 0
    parent: int | None = None
    blocked_by: int = 0
    job_record: JobRecord = Field(default_factory=dict)
    foreign_record: bool = False

    @field_validator("job_record", mode="before")
    @classmethod
    def _decode_job_record(cls, value: Any) -> Any:
        return decode_job_record(value) if isinstance(value, Mapping) else value


class IssueComment(BaseModel):
    """One comment on an issue: its body, when it was made, and the commenter's relation to the
    repository as GitHub gives it (`OWNER`, `MEMBER`, `COLLABORATOR`, `NONE` and others), None
    when the store does not know it, and the commenter's login. `on_pull_request` says that the
    comment is on a pull request, which GitHub's comment listings mix with the issues (#2754).
    `id` and `url` are the id and the page of the comment on GitHub, None when the store does not
    know them: a job names a comment that its model read by its page (#6167). `updated_at` is the
    time of its last edit, None when the store does not know it: the jobs edit the plan-state
    comment in place and read it as made at that time (#6197)."""

    model_config = ConfigDict(frozen=True)

    body: str
    created_at: datetime
    id: int | None = None
    author_association: str | None = None
    author_login: str | None = None
    on_pull_request: bool = False
    url: str | None = None
    updated_at: datetime | None = None


class Closure(BaseModel):
    """One close or reopen of an issue, as its timeline records it: a close carries its state
    reason, and the issue it duplicates when it was closed as a duplicate."""

    model_config = ConfigDict(frozen=True)

    kind: ChangeKind
    at: datetime
    reason: str | None = None
    duplicate_of: int | None = None


class TitleRename(NamedTuple):
    """The newest change of an issue title on its timeline: when it was made, and whether a person
    made it. The actor of a change that a person made is a `User`; an App or another bot is not
    (#5627)."""

    at: datetime
    by_person: bool


class RepositoryFacts(BaseModel):
    """What GitHub says of a repository that an item might use as a tool (#2650): its license,
    when it was last pushed to, whether it is archived, its stars, and its latest release."""

    model_config = ConfigDict(frozen=True)

    full_name: str
    url: str
    license: str | None = None
    archived: bool = False
    pushed_at: datetime | None = None
    stars: int = 0
    latest_release: str | None = None
    released_at: datetime | None = None


class CodeSearchHit(BaseModel):
    """One file that GitHub's code search found for a query (#4672): the repository as
    `owner/name` and the path of the file in it. The search reads the default branch only, and
    the store gives no file of a private repository."""

    model_config = ConfigDict(frozen=True)

    repository: str
    path: str


class ReferenceFacts(BaseModel):
    """What GitHub says of a repository that might hold a reference implementation (#4672): what
    the gates and the rank of the reference step read. `head_sha` is the commit at the head of the
    default branch, and `has_tests` says that the head holds a directory `tests` or `test`. A
    repository search gives neither: its facts have no `head_sha`. `private` has no default, so
    no producer can leave a private repository as public."""

    model_config = ConfigDict(frozen=True)

    full_name: str
    url: str
    private: bool
    description: str = ""
    license: str | None = None
    archived: bool = False
    fork: bool = False
    pushed_at: datetime | None = None
    stars: int = 0
    head_sha: str | None = None
    has_tests: bool = False


class OpenPull(BaseModel):
    """An open pull request of this repository, as the pull request listing gives it (#2915):
    its branch, whether it is a draft, and when it last changed. A push, a comment and a label
    each move `updated_at`."""

    model_config = ConfigDict(frozen=True)

    number: int
    title: str
    url: str
    head_ref: str
    draft: bool = False
    head_sha: str = ""
    updated_at: datetime


class ClosedPull(BaseModel):
    """A closed pull request of this repository, as the pull request listing gives it (#8937)."""

    model_config = ConfigDict(frozen=True)

    number: int
    head_ref: str
    head_sha: str = ""
    closed_at: datetime | None = None
    merged_at: datetime | None = None


class BranchHead(BaseModel):
    """A repository branch name and its head commit SHA (#8937)."""

    model_config = ConfigDict(frozen=True)

    name: str
    head_sha: str = ""


class RepositoryLabel(BaseModel):
    """A label that the repository holds on GitHub: its name, color and description (#2915). A
    label with no description has an empty one."""

    model_config = ConfigDict(frozen=True)

    name: str
    color: str = ""
    description: str = ""


class Evidence(BaseModel):
    """A piece of evidence for a P0: its kind and the value that names it."""

    model_config = ConfigDict(frozen=True)

    kind: EvidenceKind
    value: str = Field(min_length=1, max_length=128)


class PostedComment(Protocol):
    """What a store says of a comment that it was asked to post (#6194): the page of the comment
    that holds the text, and whether this call posted it. A repeat that the store refuses (#4793)
    gives the page of the earlier comment, which holds the same text, so a job can link it. The
    page is None when the store does not know it. The truth value is `posted`, so a caller that
    asks only whether the comment posted tests the value itself. Each store gives its own value."""

    @property
    def url(self) -> str | None: ...

    @property
    def posted(self) -> bool: ...

    def __bool__(self) -> bool: ...


# ── Label families ────────────────────────────────────────────────────────────


def family_prefix(field: ItemField) -> str:
    """The prefix every label of `field`'s family starts with, such as `status/`."""
    return f"{field.value.lower()}/"


def label_slug(value: str) -> str:
    """The part of a label that names `value`: `p1-high` for P1-High, in lower case with a hyphen
    for each space."""
    return value.lower().replace(" ", "-")


def field_label(field: ItemField, value: str) -> str:
    """The label that holds `value` of `field`: `priority/p1-high` for P1-High."""
    return family_prefix(field) + label_slug(value)


def _held_values(labels: Iterable[str], field: ItemField) -> list[str]:
    """The values of `field` whose labels `labels` holds, in the family's order."""
    held = {label.lower() for label in labels}
    return [value for value in FIELD_VALUES[field] if field_label(field, value) in held]


def field_values(labels: Iterable[str], record: Mapping[Any, str | None]) -> dict[str, str | None]:
    """Each field's value that `labels` give, keyed as `Item` holds it. A family with more than
    one label has the value the job record does not name: the job wrote the other, so a person
    added it; with more than one such, the first in the family's order."""
    listed = tuple(labels)
    values: dict[str, str | None] = {}
    for field in ItemField:
        held = _held_values(listed, field)
        newer = [value for value in held if value != record.get(field)] or held
        values[field.name.lower()] = newer[0] if newer else None
    return values


def relabeled(labels: Iterable[str], field: ItemField, value: str | None) -> tuple[str, ...]:
    """`labels` with every label of `field`'s family replaced by the label of `value`, or by none
    when `value` is None; the other labels keep their order."""
    prefix = family_prefix(field)
    kept = tuple(label for label in labels if not label.lower().startswith(prefix))
    return kept if value is None else (*kept, field_label(field, value))


def require_value(field: ItemField, value: str | None, operation: str) -> None:
    """Refuse a value that is not one of the field's values. Clearing is always allowed."""
    choices = FIELD_VALUES[field]
    if value is not None and value not in choices:
        raise GitHubOperationError(
            MESSAGES.roadmap.field_value_unknown.format(
                field=field.value, value=value[:256], values=", ".join(choices)
            ),
            operation=operation,
            details={"field": field.value, "value": value},
        )


# ── The record block ──────────────────────────────────────────────────────────

# The text that opens the record block. A body that does not hold it has no record block.
_RECORD_OPENER = f"<!-- {CONST_ROADMAP_RECORD_MARKER} "
_RECORD_BLOCK = re.compile(rf"{re.escape(_RECORD_OPENER)}(?P<record>.*?) -->", re.DOTALL)
_LINE_BREAK = re.compile(r"\r\n|\r|\n")
_LAST_LINE_BREAK = re.compile(r"(?:\r\n|\r|\n)\Z")
# GitHub's Markdown is CommonMark: `html_block` is a real comment, `fence` and `code_block` are
# text that only shows one. The record block is a top-level block, so the parser reads only the
# blocks: the core rule `inline` is off, and a quote in a code span stays inside its paragraph.
_BODY_MARKDOWN: Final = MarkdownIt("commonmark").disable("inline")
_RECORD_SEPARATORS = ("\r\n\r\n", "\n\n")
_JOB_RECORD = TypeAdapter(JobRecord)


def _record_block_span(body: str) -> tuple[int, int] | None:
    """The start and end of the last block of `body`, when it is a comment: the only place
    `with_record` writes the record block. A quote of the block in a code span or a code block,
    or a comment that more text follows, is not it."""
    last = next((token for token in reversed(_BODY_MARKDOWN.parse(body)) if token.level == 0), None)
    if last is None or last.type != "html_block" or last.map is None:
        return None
    starts = [0, *(found.end() for found in _LINE_BREAK.finditer(body))]
    first, after = last.map
    return starts[first], starts[after] if after < len(starts) else len(body)


def _without_separator(text: str) -> str:
    """`text` without the separator that `with_record` writes before the record block."""
    return next((text.removesuffix(sep) for sep in _RECORD_SEPARATORS if text.endswith(sep)), text)


def _json_object(text: str) -> dict[str, Any] | None:
    """The JSON object that `text` holds, or None when `text` holds no JSON object."""
    try:
        held = json.loads(text)
    except json.JSONDecodeError:
        return None
    return held if isinstance(held, dict) else None


def _record_below_open_block(
    body: str, last: tuple[int, int] | None
) -> tuple[str, dict[str, Any]] | None:
    """The text before the last line of `body`, and the JSON object of that line, or None. The
    line must be the record block at the end of a block that `body` opens above it (#6785).
    `last` is the start and the end of the last block of `body` when it is an HTML block.

    A person can open a fenced code block or an HTML block above the record block that a job
    wrote, and not close it. CommonMark then reads the record line as the last line of that
    block. A fence or a `<pre>` block runs to the end of the body. A comment ends at the record
    line, because that line is the first line that holds `-->`. The job block readers end such a
    block at the job blocks at its end (#6736). There, `close_open_block` decides that the block
    is open. Only a blank line ends an HTML block such as `<details>` or `<div>`. A person can
    put such a line directly above the record, so the record line is the last line of that block
    (#6791). `ends_at_a_blank_line` of `body_hash` tells that kind of the last block, with no new
    parse. The record line ends the block for a read when three conditions are true. CommonMark
    parses the line alone as the record block. The line holds a JSON object. The text before the
    line leaves a block open, or the last block is of that kind and starts above the line. A job
    writes no other record, so each other line stays the text of the person, with no warning.
    CommonMark cannot tell a quote of the record that holds a JSON object from the record. So such
    a quote on the last line of an open block reads as the record."""
    # `body_hash` imports this module, so the import waits for the first call.
    from devops_cli.roadmap.body_hash import close_open_block, ends_at_a_blank_line

    text = body.rstrip()
    start = max(text.rfind("\n"), text.rfind("\r")) + 1
    line = text[start:]
    found = _RECORD_BLOCK.fullmatch(line.strip())
    if found is None or _record_block_span(line) is None:
        return None
    held = _json_object(found.group("record"))
    if held is None:
        return None
    rest = _without_separator(body[:start])
    in_html_block = (
        last is not None and last[0] < start and ends_at_a_blank_line(body[last[0] : last[1]])
    )
    if not in_html_block and close_open_block(rest) == rest:
        return None
    return rest, held


def split_record(body: str, *, issue: str = "an issue") -> tuple[str, dict[str, Any]]:
    """The body with its record block taken out, and the JSON object the block holds: empty
    when the body has no block, or when the block holds no JSON object, which a warning names.

    The record block is the comment at the end of the body. The writer's separator before it
    goes with it, so a body read back after `with_record` is the body written. If the body left
    a block open at its end, the read gives the body with the close of that block (#6729). A
    person can later open a block above the record block. The record line then ends that block
    for the read, and the next write closes the block before the record (#6785). A person can
    also remove the blank line between an HTML block such as `<details>` and the record. The
    record line then ends that block for the read, and the next write puts the blank line back
    (#6791). A body that does not hold the block's opening text is not parsed. Most issues and
    every pull request of a listing have no record (#4445). Only a body whose last block is not
    the record gets a second parse.
    """
    if _RECORD_OPENER not in body:
        return body, {}
    span = _record_block_span(body)
    found = _RECORD_BLOCK.fullmatch(body[span[0] : span[1]].strip()) if span else None
    if span is None or found is None:
        return _record_below_open_block(body, span) or (body, {})
    rest = _without_separator(body[: span[0]])
    held = _json_object(found.group("record"))
    if held is None:
        logger.warning(MESSAGES.roadmap.record_unreadable.format(issue=issue))
        return rest, {}
    return rest, held


def _recorded_branches(held: Mapping[str, Any]) -> Iterator[str]:
    """Each branch that the record `held` names: `stage.branch`, `implement.branch` and the branch
    of the intent mark `stage.pending`."""
    for key in (StageRecordKey.BRANCH, ImplementRecordKey.BRANCH):
        if isinstance(branch := held.get(key.value), str):
            yield branch
    pending = held.get(StageRecordKey.PENDING.value)
    mark = _json_object(pending) if isinstance(pending, str) else None
    if mark is not None and isinstance(branch := mark.get("branch"), str):
        yield branch


def written_elsewhere(held: Mapping[str, Any], *, number: int) -> bool:
    """Whether the record `held`, which the body of issue `number` holds, was written for another
    issue (#7347): a branch that it names is the branch of another issue number. A job names each
    branch `<type>/<issue>-<slug>` (`branch_form`), so the branch of an issue that came from
    another repository names the number that the issue had there. A branch that names no issue
    number tells nothing, and so does a record that names no branch."""
    # `git` loads its operations with the package, so the import waits for the first record.
    from devops_cli.git.branch_form import issue_of_branch

    named = (issue_of_branch(branch) for branch in _recorded_branches(held))
    return any(issue is not None and issue != number for issue in named)


def own_record(held: Mapping[str, Any], *, number: int) -> dict[str, Any]:
    """The record `held` of the body of issue `number`, or an empty record when `held` was written
    for another issue (`written_elsewhere`). Each read and each write of a record takes the block
    through this function first, so no key of such a block reaches a row, and no write merges
    into one."""
    return {} if written_elsewhere(held, number=number) else dict(held)


def decode_job_record(
    held: Mapping[str, Any], *, issue: str = "an issue", number: int | None = None
) -> JobRecord:
    """The keys of a record block this version knows. A key another version writes is left out
    here and kept by every write (`encode_job_record`); a known key whose value is not text or
    null is left out, with a warning. With `number`, the block is the one of the body of issue
    `number`, and a block that was written for another issue reads as an empty record
    (`own_record`)."""
    if number is not None:
        held = own_record(held, number=number)
    converted = {
        key: str(value)
        if key == ImplementRecordKey.REPAIR_ROUNDS.value and isinstance(value, int)
        else value
        for key, value in held.items()
    }
    known = {key: value for key, value in converted.items() if key in _FAMILY_OF_KEY}
    try:
        return _JOB_RECORD.validate_python(known)
    except MalformedRecordError:
        logger.warning(MESSAGES.roadmap.record_unreadable.format(issue=issue))
        return _JOB_RECORD.validate_python(
            {key: value for key, value in known.items() if value is None or isinstance(value, str)}
        )


def encode_job_record(held: Mapping[str, Any], changes: Mapping[Any, str | int | None]) -> str:
    """The record block for `held`, the JSON object the issue's block holds now, with `changes`
    made. Each `>` is escaped, so no value ends the comment."""
    merged = dict(held) | {
        str(key): (
            int(value)
            if str(key) == ImplementRecordKey.REPAIR_ROUNDS.value
            and value is not None
            and str(value).isdigit()
            else value
        )
        for key, value in changes.items()
    }
    text = json.dumps(merged, sort_keys=True).replace(">", "\\u003e")
    return f"<!-- {CONST_ROADMAP_RECORD_MARKER} {text} -->"


def record_block(
    held: Mapping[str, Any], changes: Mapping[Any, str | int | None], *, number: int
) -> str | None:
    """The record block that a write of `changes` leaves in the body of issue `number`, whose
    block holds `held` now, or None when the body then holds no block.

    The write merges `changes` into the record of the issue (`own_record`). A block that was
    written for another issue gives an empty record, so one write replaces it: the new block holds
    `changes` alone, and with no change the body holds no block (#7347). For the record of the
    issue, the block is the one that `encode_job_record` gives."""
    own = own_record(held, number=number)
    return encode_job_record(own, changes) if own or changes else None


def with_record(body: str, block: str | None) -> str:
    """`body`, which holds no record block, with `block` at its end; `body` itself when there
    is no block.

    CommonMark reads all text after an open fenced code block or an open HTML block as part of
    that block. In a fence, GitHub then shows the record as code. In an open comment or `<pre>`
    block, GitHub hides the record. So `with_record` closes a fence or an HTML block that `body`
    leaves open at its end. The close goes on a line of its own before `block` (#6729), so
    `block` is the last block of the body. The close takes the place of one line break at the end
    of `body`, so the block gets no new empty line. A body that leaves no block open is written
    as it is."""
    if block is None:
        return body
    if not body:
        return block
    return f"{closed_body(body)}\n\n{block}"


def closed_body(body: str) -> str:
    """`body` as `with_record` writes it before a record block (#6729).

    A fence or an HTML block that `body` leaves open gets its close. When job blocks are at the end
    of the open block, the close goes before them, where the readers end it (#6736, #6799). Then a
    block that is still open at the end of `body` gets its close (#6729). A body that leaves no
    block open stays as it is. A read of the written text gives this body back, so a writer
    compares with it."""
    # `body_hash` imports this module, so the import waits for the first call.
    from devops_cli.roadmap.body_hash import close_blocks_before_markers, close_open_block

    body = close_blocks_before_markers(body)
    text = _LAST_LINE_BREAK.sub("", body)
    closed = close_open_block(text)
    return body if closed == text else closed


# ── Rules both adapters apply ─────────────────────────────────────────────────


def as_utc(moment: datetime) -> datetime:
    """Read a naive time as UTC, so it compares with GitHub's timestamps."""
    return moment if moment.tzinfo else moment.replace(tzinfo=UTC)


def milestone_order(milestone: Milestone) -> tuple[bool, date, int]:
    """The one order of milestones: by due date, then by number, with no due date last."""
    return (milestone.due_on is None, milestone.due_on or date.min, milestone.number)


def find_milestone(milestones: Iterable[Milestone], name: str) -> Milestone | None:
    """The milestone `name` names: the one with that exact title, else the one with that number
    when `name` is a number. No title is read as a version."""
    listed = list(milestones)
    titled = next((milestone for milestone in listed if milestone.title == name), None)
    if titled is not None or not name.isdecimal():
        return titled
    return next((milestone for milestone in listed if milestone.number == int(name)), None)


def require_milestone(milestones: Iterable[Milestone], name: str, operation: str) -> Milestone:
    """The milestone `name` names, raising when there is none."""
    found = find_milestone(milestones, name)
    if found is None:
        raise GitHubOperationError(
            MESSAGES.roadmap.milestone_missing.format(name=name[:256]),
            operation=operation,
            details={"milestone": name},
        )
    return found


def milestone_edits(
    milestones: Sequence[Milestone],
    current: Milestone,
    *,
    title: str | None,
    description: str | None,
    due_on: date | None,
    state: GitHubState | None,
) -> dict[str, str | date]:
    """The fields an edit of `current` changes: only those it was given.

    A new title must differ from the title of every other milestone, as GitHub requires. An
    edit that names no state changes no state.
    """
    taken = {milestone.title for milestone in milestones if milestone.number != current.number}
    if title is not None and title in taken:
        raise GitHubOperationError(
            MESSAGES.roadmap.milestone_title_taken.format(title=title[:256]),
            operation="roadmap.milestone.edit",
            details={"title": title},
        )
    requested: dict[str, str | date | None] = {
        "title": title,
        "description": description,
        "due_on": due_on,
        "state": state,
    }
    return {name: change for name, change in requested.items() if change is not None}


def with_marks(record: JobRecord, marks: Mapping[Any, str | None]) -> JobRecord:
    """A copy of the job record with `marks` set or cleared in it."""
    merged: JobRecord = dict(record)
    for mark, value in marks.items():
        merged[mark] = value
    return merged


def require_unchanged(
    name: str,
    field: ItemField,
    read: str | None,
    now: str | None,
    value: str | None,
    operation: str,
) -> None:
    """Refuse a job's write of `value` to `field` of issue `name` when the issue holds `now` but
    the store read `read`: the job planned without that change, so the write would revert it
    (ADR 0042). Writing the value the issue holds now reverts nothing."""
    if read == now or value == now:
        return
    texts = MESSAGES.roadmap
    raise RoadmapItemChangedError(
        texts.item_changed.format(
            item=name,
            field=field.value,
            now=now or texts.item_value_unset,
            read=read or texts.item_value_unset,
        ),
        operation=operation,
        details={
            "item": name,
            "field": field.value,
            "read": read and read,
            "now": now and now,
        },
    )


def require_same_body(name: str, read: str, now: str, operation: str) -> None:
    """Refuse a write of a new body to issue `name` when the issue holds the text `now`, but the
    caller made the new body from `read`: the write would take away what another writer added
    since (#11968). An earlier write of the caller can add the close of an open block, which is no
    change (#6729)."""
    if now == read or now == closed_body(read):
        return
    raise RoadmapItemChangedError(
        MESSAGES.roadmap.item_body_changed.format(item=name),
        operation=operation,
        details={"item": name},
    )


def item_of(issue: IssueRecord) -> Item:
    """The issue as an Item, its fields read from its labels and its job record, whether or not
    it holds a Priority: intake writes to a Candidate through it."""
    held = issue.model_dump(exclude={"pull_request"})
    held = {key: value for key, value in held.items() if key in Item.model_fields}
    return Item.model_validate(held | field_values(issue.labels, issue.job_record))


class RecordedPlan(NamedTuple):
    """The plan pull request that the record of an Item names, and the branch that the record
    names for it."""

    pull: int
    branch: str

    def is_pull(self, number: int, head_ref: str | None) -> bool:
        """Whether pull request `number`, whose head branch is `head_ref`, is this plan."""
        return number == self.pull and head_ref == self.branch


def recorded_plan(item: Item) -> RecordedPlan | None:
    """The plan pull request of `item` as its record names it: the number of `stage.pr` and the
    branch of `stage.branch`. None when the record holds no number, or no branch that names the
    item (`branch_form`).

    A recorded number alone names no pull request of the item (#7347). A pull request is the plan
    of the item only when its head branch is the recorded branch (`RecordedPlan.is_pull`), so a
    row reads the pull request, or its entry in a listing, before it writes for the item."""
    # `git` loads its operations with the package, so the import waits for the first call.
    from devops_cli.git.branch_form import issue_of_branch

    recorded = item.job_record.get(StageRecordKey.PR) or ""
    branch = item.job_record.get(StageRecordKey.BRANCH) or ""
    if not recorded.isdecimal() or issue_of_branch(branch) != item.number:
        return None
    return RecordedPlan(int(recorded), branch)


def roadmap_issues(issues: Iterable[IssueRecord]) -> list[IssueRecord]:
    """The issues among `issues` that a roadmap row may take: never a pull request, never an
    issue whose author is a bot of `roadmap.skip_authors`, and never the onboarding issue of the
    Service. Such a bot owns its issue, as Renovate owns its Dependency Dashboard and writes it
    again each run, so it is no work item (#6038). The onboarding issue is a status record that
    names no change, so it is no work item either (`is_onboarding_issue`, #8469). Every selection
    of the rows starts here: `select_items`, `select_candidates` and the listing of intake."""
    # The settings load at the call: the ADR reader and each reader of a job record import this
    # module, and need no settings (#10392).
    from devops_cli.config.settings import load_settings

    skipped = frozenset(load_settings().roadmap.skip_authors)
    return [
        issue
        for issue in issues
        if not issue.pull_request
        and issue.author_login not in skipped
        and not is_onboarding_issue(issue)
    ]


def no_item_reason(issue: IssueRecord | None) -> str:
    """The reason that `issue` is no item of the roadmap, in the order of the filters of
    `roadmap_issues`: the issue does not exist or is a pull request, its author is in
    `roadmap.skip_authors`, it is the onboarding issue of the Service, or it holds no Priority.
    The first reason that applies is the reason that the selection gives."""
    from devops_cli.config.settings import load_settings

    texts = MESSAGES.roadmap
    if issue is None or issue.pull_request:
        return texts.item_left_missing
    if issue.author_login in frozenset(load_settings().roadmap.skip_authors):
        return texts.item_left_skipped_author
    if is_onboarding_issue(issue):
        return texts.item_left_onboarding
    return texts.item_left_no_priority


def select_items(issues: Iterable[IssueRecord]) -> list[Item]:
    """The Items among `issues`: the issues of `roadmap_issues` that hold a Priority."""
    items = (item_of(issue) for issue in roadmap_issues(issues))
    return sorted((item for item in items if item.priority is not None), key=lambda i: i.number)


def is_onboarding_issue(issue: IssueRecord | Item) -> bool:
    """Whether `issue` is the onboarding issue of the Service (#8469): the `onboard` row writes
    `CONST_ROADMAP_ONBOARD_ISSUE_MARKER` as the first line of its body, so the body starts with the
    marker after the leading whitespace. An issue whose body holds the marker after other text is
    a work item that quotes it, and stays one."""
    return starts_with_onboard_marker(issue.body)


def starts_with_onboard_marker(body: str) -> bool:
    """Whether `body` starts with `CONST_ROADMAP_ONBOARD_ISSUE_MARKER` after its leading
    whitespace: the rule of `is_onboarding_issue`, which the `onboard` row also uses to find its
    issue, so it edits no work item that quotes the marker (#9124)."""
    return body.lstrip().startswith(CONST_ROADMAP_ONBOARD_ISSUE_MARKER)


def select_candidates(issues: Iterable[IssueRecord]) -> list[Candidate]:
    """The Candidates among `issues`: the open issues of `roadmap_issues` with no Priority."""
    return sorted(
        (
            Candidate.model_validate(issue.model_dump(include=set(Candidate.model_fields)))
            for issue in roadmap_issues(issues)
            if issue.state is GitHubState.OPEN and item_of(issue).priority is None
        ),
        key=lambda candidate: candidate.number,
    )


# ── Interface ─────────────────────────────────────────────────────────────────


def is_fixed_since(issue: IssueRecord, since: datetime) -> bool:
    """Whether `issue` is a fix that landed at or after `since`: a pull request that merged, or an
    issue closed as completed (#5509)."""
    if issue.pull_request:
        return issue.merged_at is not None and issue.merged_at >= since
    return (
        issue.state is GitHubState.CLOSED
        and issue.state_reason == CloseReason.COMPLETED
        and issue.closed_at is not None
        and issue.closed_at >= since
    )


class IntakeReads(Protocol):
    """What the plan of intake reads from a roadmap, and nothing more (#3744).

    `RoadmapStore` has all of these reads. A plan takes this narrower type, so the type checker
    shows that a plan writes nothing and that a roadmap which answers these seven reads, such as
    the one of the duplicate evaluation, is enough for it.
    """

    def issues(self) -> list[IssueRecord]:
        """Every issue, open and closed, Item or not; never pull requests."""

    def repository_file(self, path: str, *, ref: str | None = None) -> str:
        """The text of the repository file at `path` on `ref` (the default branch when None),
        raising `GitHubFileNotFoundError` when there is no such file."""

    def closures(self, number: int) -> list[Closure]:
        """Every close and reopen of issue `number`, oldest first, from its timeline."""

    def comments_on(self, number: int) -> list[IssueComment]:
        """Every comment on issue `number`, oldest first."""

    def evidence_holds(self, evidence: Evidence) -> bool:
        """Whether GitHub confirms the evidence."""

    def fixed_before(self, since: datetime) -> list[IssueRecord]:
        """The issues closed as completed and the pull requests merged at or after `since`,
        Item or not (#5509)."""

    def pull_paths(self, number: int) -> tuple[str, ...]:
        """The paths that pull request `number` changed."""


@runtime_checkable
class RoadmapStore(Protocol):
    """Reads and writes the roadmap: its milestones, its Items and their fields."""

    def milestones(self) -> list[Milestone]:
        """Every milestone, open and closed, by due date and then by number (`milestone_order`)."""

    def milestone(self, name: str) -> Milestone | None:
        """The milestone with the exact title `name`, else the one numbered `name`, or None."""

    def edit_milestone(
        self,
        name: str,
        *,
        title: str | None = None,
        description: str | None = None,
        due_on: date | None = None,
        state: GitHubState | None = None,
    ) -> Milestone:
        """Change only the given fields of the milestone `name` names, raising if there is none."""

    def close_milestone(self, name: str) -> Milestone:
        """Close the milestone `name` names, raising if there is none."""

    def item(self, number: int, *, fresh: bool = False) -> Item | None:
        """The Item numbered `number`, or None when that issue is no Item: it holds no
        Priority, is a pull request or does not exist, its author is in `roadmap.skip_authors`,
        or it is the onboarding issue of the Service (`no_item_reason`). When `fresh` is true,
        read live state from GitHub rather than trusting a cached brain entry."""

    def issue(self, number: int, *, fresh: bool = False) -> IssueRecord | None:
        """The issue numbered `number`, Item or not, from one read, or None when it is a pull
        request or does not exist. The Status writer reads its label back through it, also on a
        candidate that holds no Priority yet (#5018). When `fresh` is true, read live state
        from GitHub rather than trusting a cached brain entry."""

    def items(self, *, milestone: int | None = None) -> list[Item]:
        """Every Item, open and closed, or only those in the milestone numbered `milestone`."""

    def backlog(self) -> list[Item]:
        """The open Items in no milestone."""

    def open_issues(self) -> list[IssueRecord]:
        """The open issues, Item or not, from the read of `open_items`; never pull requests."""

    def open_items(self) -> list[Item]:
        """The open Items, in every milestone or none. It reads the open issues only, so its cost
        does not grow with the closed ones (#2915)."""

    def open_pulls(self) -> list[OpenPull]:
        """The open pull requests, with their branches and draft state (#2915)."""

    def closed_pulls(self) -> list[ClosedPull]:
        """The closed pull requests, with their branches, head SHAs, and timestamps (#8937)."""

    def branch_names(self) -> set[str]:
        """The branch names of the repository (#8345)."""

    def branch_heads(self) -> list[BranchHead]:
        """The branches of the repository with their head commit SHAs (#8937)."""

    def commit_at(self, sha: str) -> datetime | None:
        """When commit `sha` was committed, or None when unknown (#8937)."""

    def delete_branch(self, name: str) -> None:
        """Delete remote branch `name` (#8937)."""

    def labelled_pulls(self, label: str) -> list[int]:
        """The numbers of the open pull requests that hold `label`, lowest first, from the listing
        of every issue that `items` reads: after that read it sends no request (#5470)."""

    def failed_checks(self, head_sha: str) -> bool:
        """Whether a check of the commit `head_sha` failed in its latest run. A read that GitHub
        does not answer raises (#3494)."""

    def repository_labels(self) -> list[RepositoryLabel]:
        """The labels the repository holds on GitHub (#2915)."""

    def candidates(self) -> list[Candidate]:
        """The open issues of the repository that hold no Priority."""

    def changes_since(self, since: datetime, *, except_actor: str | None = None) -> list[Change]:
        """The issue changes made at or after `since`, oldest first, without those
        `except_actor` made."""

    def newest_issue_number(self) -> int | None:
        """The number of the newest issue, open or closed, that is no pull request, or None when
        the store finds none. The issue events report no opened issue, so intake reads this
        number to learn that a new issue opened (#4540)."""

    def label_changes(self, number: int) -> list[Change]:
        """The labeled and unlabeled changes of issue `number`, oldest first. The time a label was
        set is the time of its last labeled change that no unlabeled change of that label
        followed (#2919)."""

    def set_field(
        self,
        item: Item,
        field: ItemField,
        value: str | None,
        *,
        marks: Mapping[Any, str | int | None] | None = None,
        body: str | None = None,
    ) -> None:
        """Set or clear the field's label family on the Item's issue, and record the value, with
        `marks` set or cleared, in its job record, in one write. When `body` is given, it
        replaces the text before the record block in the same write. It was made from `item.body`,
        so an issue that holds another text raises `RoadmapItemChangedError` (#11968).

        A value that is not one of the field's values, an issue that is not this repository's,
        or a field someone changed since the store read the Item, unless the issue already
        holds `value`, raises before the store changes anything. The record keeps what the
        store set for the Item's other fields, even when `item` was read before an earlier
        write.
        """

    def set_fields(
        self,
        item: Item,
        fields: Mapping[ItemField, str | None],
        *,
        body: str | None = None,
    ) -> None:
        """Set or clear the label family of each field on the Item's issue, and record each value
        in its job record, in one read of the issue and one write. When `body` is given, it
        replaces the text before the record block in the same write.

        A value that is not one of the field's values, an issue that is not this repository's, or
        a field someone changed since the store read the Item, unless the issue already holds its
        `fields` value, raises before the store changes anything (#4452).
        """

    def set_marks(
        self,
        item: Item,
        marks: Mapping[Any, str | int | None],
        *,
        body: str | None = None,
        unchanged: ItemField | None = None,
    ) -> None:
        """Set or clear a job's marks in the Item's job record in one write, changing none of
        its fields. When `body` is given, it replaces the text before the record block in the
        same write. It raises like `set_field` before the store changes anything. When
        `unchanged` names a field that someone changed since the store read the Item, it raises
        `RoadmapItemChangedError` before any write: the marks belong to a decision on the value
        that the store read (ADR 0042, #5114)."""

    def issues(self) -> list[IssueRecord]:
        """Every issue of the repository, open and closed, Item or not; never pull requests."""

    def create_issue(self, title: str, body: str, *, labels: Sequence[str] = ()) -> IssueRecord:
        """Open an issue with `title`, `body` and `labels`, returning it."""

    def blocked_by(
        self, number: int, *, service_repos: Collection[str] | None = None
    ) -> list[int | str]:
        """The blockers of issue `number`, in the order GitHub lists them (#1127): the number of
        each issue of this repository, and `owner/name#<n>` for an issue of another `service.repos`
        repository (#6519). An issue of a repository outside `service.repos` is left out, because
        the round cannot read its state."""

    def add_sub_issue(self, parent: int, child: int) -> None:
        """Add issue `child` as a sub-issue of issue `parent`."""

    def add_blocked_by(self, blocked: int, blocker: int) -> None:
        """Mark issue `blocked` as blocked by issue `blocker`."""

    def read_issue_body(self, number: int) -> str:
        """The body of issue `number`, with no record block, raising if it is not an issue of
        this repository."""

    def write_issue_body(self, number: int, body: str) -> None:
        """Write `body` as the body of issue `number`, keeping its record block, raising if it is
        not an issue of this repository."""

    def repository_file(
        self, path: str, *, ref: str | None = None, repository: str | None = None
    ) -> str:
        """The text of the file at `path` on `ref` (the default branch when None), raising
        `GitHubFileNotFoundError` when there is no such file. The file is of this repository, or
        of the repository `repository` (`owner/name`) when it is given (#4672)."""

    def repository_files(self, directory: str, *, ref: str | None = None) -> list[str]:
        """The sorted paths of the files directly in `directory` on `ref` (the default branch when
        None), raising `GitHubFileNotFoundError` when the repository has no such directory."""

    def repository_file_texts(
        self, directory: str, *, wanted: Callable[[str], bool]
    ) -> dict[str, str]:
        """The text of each file directly in `directory` on the default branch whose path is
        `wanted`, by path and in the order of the paths, raising `GitHubFileNotFoundError` when the
        repository has no such directory. It reads all of them at once, so a caller that needs most
        of the files sends no request for each one (#11445)."""

    def repository_directories(self, directory: str, *, ref: str | None = None) -> list[str]:
        """The sorted paths of the folders directly in `directory` on `ref` (the default branch
        when None), raising `GitHubFileNotFoundError` when the repository has no such
        directory."""

    def repository_is_private(self) -> bool:
        """Whether the repository is private."""

    def job_comment(self, target: CommentTarget, comment: JobComment) -> PostedComment:
        """Write one job comment (`STATE` or `EVENT`) on issue or pull request `target` (#6200)."""

    def person_comment(self, number: int, body: str) -> PostedComment:
        """Post an unmarked person-authored comment (`commands/`, `return_item`, #6200)."""

    def comment(self, number: int, body: str, *, allow_repeat: bool = False) -> PostedComment:
        """Comment `body` on issue `number`, and give the page of the comment and whether it
        posted: unless `allow_repeat` is true (#6378), it does not post `body` that repeats a
        recent comment of the same roadmap job there (#4793), and gives the page of that comment
        (#6194)."""

    def edit_comment(self, number: int, comment_id: int, body: str) -> None:
        """Write `body` as the text of the comment `comment_id` on issue `number`: the upsert of
        a marked comment edits it in place (`steps/comment.py`, #6197)."""

    def close(self, number: int, reason: CloseReason, *, comment: str | None = None) -> None:
        """Close the open issue `number` for `reason`, after `comment` is posted on it when
        given, so a failed close leaves the comment. It raises before any write when `number` is
        no open issue of this repository: GitHub ignores a reason unless the state changes, so
        a closed issue is refused (#1658)."""

    def comments_on(self, number: int) -> list[IssueComment]:
        """Every comment on issue `number`, oldest first."""

    def issues_with_comment_phrase(self, phrase: str) -> frozenset[int]:
        """The numbers of the issues of the repository, open or closed, whose comment holds
        `phrase`, from the GitHub issue search of the comments (`in:comments`) in its pages. The
        search index can name an issue some minutes late, and it can name a comment that holds the
        words of `phrase` in other text. An answer that GitHub marks incomplete or that holds more
        results than the search returns raises `GitHubUnreadError` (#12369)."""

    def comments_since(self, since: datetime | None) -> Iterator[IssueComment]:
        """The comments of the whole repository, on issues and pull requests, newest first, that
        were changed at or after `since` (every comment when None). A comment that someone edited
        after `since` can come with an older creation time. The read is lazy: a caller that stops
        at the first comment it wants asks for no more pages (#2754)."""

    def path_changed_at(self, path: str) -> datetime | None:
        """When the newest commit on the default branch that changed `path` was made, or None
        when no commit changed it (#2005)."""

    # ── What intake reads and writes (#742) ──

    def closures(self, number: int) -> list[Closure]:
        """Every close and reopen of issue `number`, oldest first, from its timeline."""

    def label_issue(self, number: int, label: str) -> None:
        """Add `label` to issue or pull request `number`, keeping its other labels."""

    def unlabel_issue(self, number: int, label: str) -> None:
        """Remove `label` from issue or pull request `number`, keeping its other labels."""

    # ── What the title repair reads and writes (#3486) ──

    def set_title(self, number: int, title: str) -> None:
        """Write `title` as the title of issue `number`, changing nothing else, raising if it is
        not an issue of this repository."""

    def pull_title(self, number: int) -> str | None:
        """The title of pull request `number`, open, closed or merged, or None when `number` is no
        pull request of this repository."""

    def last_title_rename(self, number: int) -> TitleRename | None:
        """The newest change of the title of issue `number` on its timeline, with whether a person
        made it, or None when the title never changed (#5627)."""

    def evidence_holds(self, evidence: Evidence) -> bool:
        """Whether GitHub confirms the evidence: the advisory exists, the run of this repository
        failed, or the commit exists in this repository."""

    def fixed_before(self, since: datetime) -> list[IssueRecord]:
        """The issues closed as completed and the pull requests merged at or after `since`,
        Item or not (#5509)."""

    def pull_paths(self, number: int) -> tuple[str, ...]:
        """The paths that pull request `number` changed."""

    def repository_facts(self, full_name: str) -> RepositoryFacts | None:
        """The facts of the repository `full_name` (`owner/name`), which need not be this one,
        or None when GitHub has no such repository (#2650). A read that cannot complete raises."""

    def dependency_purls(self) -> list[str]:
        """The package URL of each package of the SPDX SBOM that the dependency graph of the
        repository exports for its default branch, or none when the dependency graph is off
        (#4661). A read that cannot complete raises."""

    def search_code(self, query: str, *, limit: int) -> list[CodeSearchHit]:
        """At most `limit` files of the public repositories on GitHub whose text holds `query`,
        from GitHub's code search, best match first (#4672). A file of a private repository is
        left out. A search that cannot complete raises."""

    def search_repositories(self, query: str, *, limit: int) -> list[ReferenceFacts]:
        """At most `limit` repositories that match `query`, from GitHub's repository search, each
        with the facts that the search gives: no head commit and no tests (#4672). A search that
        cannot complete raises."""

    def reference_facts(self, full_name: str) -> ReferenceFacts | None:
        """The facts of the repository `full_name` (`owner/name`), which need not be this one,
        with its head commit and whether it holds tests, in one read; None when GitHub has no
        such repository (#4672). A read that cannot complete raises."""


type StoreFactory = Callable[..., RoadmapStore]

# The factory that `install_roadmap_store` put in place of the GitHub store, if any.
_INSTALLED_STORE_FACTORY: StoreFactory | None = None


def install_roadmap_store(factory: StoreFactory) -> None:
    """Open every roadmap store through `factory` until `reset_roadmap_store`.

    `get_roadmap_store(repo, runner=runner, listing=listing)` then returns
    `factory(repo, runner=runner, listing=listing)`. A test installs the in-memory store this way
    (ADR 0056).
    """
    global _INSTALLED_STORE_FACTORY
    _INSTALLED_STORE_FACTORY = factory


def reset_roadmap_store() -> None:
    """Remove the factory that `install_roadmap_store` installed: `get_roadmap_store` opens the
    GitHub store again."""
    global _INSTALLED_STORE_FACTORY
    _INSTALLED_STORE_FACTORY = None


def has_installed_roadmap_store() -> bool:
    """Whether `install_roadmap_store` has installed an in-process store factory."""
    return _INSTALLED_STORE_FACTORY is not None


def get_roadmap_store(
    repo: str, *, runner: GhRunner | None = None, listing: IncrementalListing | None = None
) -> RoadmapStore:
    """Open the roadmap store for `repo`, its `gh` commands through `runner` when one is given,
    and every issue read through `listing`, a snapshot and its changes, when one is given (#4448).

    Every caller builds its store here. The installed factory, if any, answers instead of GitHub.
    """
    if _INSTALLED_STORE_FACTORY is not None:
        return _INSTALLED_STORE_FACTORY(repo, runner=runner, listing=listing)
    from devops_cli.roadmap.stores.github_store import GitHubRoadmapStore

    if runner is None:
        return GitHubRoadmapStore(repo, listing=listing)
    return GitHubRoadmapStore(repo, runner=runner, listing=listing)


__all__ = [
    "FIELD_VALUES",
    "STAGE_JOB_KEYS",
    "STAGE_LEDGER_KEYS",
    "STAGE_PLAN_KEYS",
    "STAGE_REMOVAL_KEYS",
    "AlternativesRecordKey",
    "BranchHead",
    "Candidate",
    "Change",
    "ChangeKind",
    "ClaimRecordKey",
    "CloseReason",
    "ClosedPull",
    "Closure",
    "CodeSearchHit",
    "CommentJob",
    "CommentKind",
    "CommentTarget",
    "ConsolidateRecordKey",
    "Evidence",
    "EvidenceKind",
    "FixConflictRecordKey",
    "GitHubState",
    "ImplementRecordKey",
    "ImplementResult",
    "ImplementStep",
    "InheritRecordKey",
    "IntakeReads",
    "IntakeRecordKey",
    "IssueComment",
    "IssueRecord",
    "Item",
    "ItemField",
    "ItemTree",
    "JobComment",
    "JobRecord",
    "Milestone",
    "OwnerQuestionRecordKey",
    "PostedComment",
    "PremiseRecordKey",
    "RecordedPlan",
    "ReferenceFacts",
    "RefineRecordKey",
    "RepositoryFacts",
    "ResolveRecordKey",
    "RetitleRecordKey",
    "ReviewRecordKey",
    "RoadmapStore",
    "SplitRecordKey",
    "StageRecordKey",
    "TaskRecordKey",
    "Verdict",
    "WatchRecordKey",
    "as_utc",
    "closed_body",
    "decode_job_record",
    "encode_job_record",
    "family_prefix",
    "field_label",
    "field_values",
    "find_milestone",
    "get_roadmap_store",
    "has_installed_roadmap_store",
    "install_roadmap_store",
    "is_onboarding_issue",
    "item_of",
    "milestone_edits",
    "milestone_order",
    "own_record",
    "record_block",
    "recorded_plan",
    "relabeled",
    "require_milestone",
    "require_same_body",
    "require_unchanged",
    "require_value",
    "reset_roadmap_store",
    "roadmap_issues",
    "select_candidates",
    "select_items",
    "split_record",
    "starts_with_onboard_marker",
    "with_marks",
    "with_record",
    "written_elsewhere",
]
