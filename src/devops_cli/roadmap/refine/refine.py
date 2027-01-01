"""`devops roadmap refine`: item refinement to Ready with proposed design, tasks and
acceptance criteria.

Without `--item`, refine picks up to `--limit` (default 7) items, nearest place first (#1515):
each open milestone's New items, in milestone order (due date, then number); the backlog's P0 and
P1 items; the backlog's other New items; each place by priority. The number of Ready items does
not stop a round: the board shows that number to the person who plans, and `--limit` is the only
cap (#2004). Each open milestone and the backlog's P0/P1 items also give their Ready items no
refine round has recorded, which refine confirms Ready or sets back to New. It leaves out items
that are trackers (they have sub-issues or the label `type/epic`, #3703), items that are Blocked or
started, items that an account that the jobs do not trust opened (GitHub's
`author_association` is not OWNER, MEMBER or COLLABORATOR, and the author login is neither
`service.github_app.bot_login` nor `github-actions[bot]`), which wait on a person (#2478, #3502),
items whose title type `CONST_BRANCH_TYPES` does not list, which wait for `devops roadmap
retitle` or a person to write a listed type, because the stage job cannot take them (#4508),
items unchanged since their last round that still wait on their next step, and items on which
refine wrote `CONST_ROADMAP_REFINE_MAX_COMMENTS_PER_ITEM` comments in the last 24 hours, which
wait on a person (#2475; for an item in `CONST_ROADMAP_URGENT_PRIORITIES` only the comments that
ask a person a question count, #9819), so none of them takes one of the `--limit` places. Selection judges an
item by the body and the author its listing carried, so an item nothing changed costs no body read
and no model call (#1539). The cap reads the comments of each item that the selection would take,
once for the selection. Apply records, logs and counts once each comment that the cap stops: the
comment that would answer the item's newest comment. `--item` refines the item it names whenever it
is open, New or Ready, whoever opened it and however many comments refine wrote on it, since a
person asked for it. It does not refine a tracker or an item whose title type is not listed.

A Ready proposal for an item that one of the two bots opened goes through a review before the item
is Ready (`refine_judge`, #3502): an approval is recorded as `RefineRecordKey.JUDGE`. A refusal
keeps the item New and is a job failure (`JobCheck.JUDGE_REFUSED`, #4798): the record keeps the
open findings, the next round gives them to the model and refines the item again, and the limit of
tries ends the rounds. No comment asks a person. The approval holds only while the body is the
one that the review read (`trust.is_approved`), so a round also looks again at a Ready item of a
bot whose body changed since, and reviews it. The round also writes one comment, with
`CONST_ROADMAP_REFINE_OUTSIDE_MARKER`, on an item that the jobs do not trust. The model reads only
the comments of trusted authors (`trust.trusted_replies`).

A part of an item that cannot be built as written, or that waits on a `person` question or a block
that only an outside event settles, moves to new issues (`deferred`, #2423) when the rest of the
item is Ready. Intake plans each part; `--confirm` files the parts first, each with a body that
starts with `Split from #<issue>.`, then writes the section and sets Ready. The section names the
new issues under `Moved to new items`, and the job record holds each one from the time that it
exists (`RefineRecordKey.DEFERRED`). A failed write of a part fails the attempt, and the item stays
as it was (#11230). A part that intake cannot place keeps the item New and waiting on a person. An
item that is too big for one pull request waits for an agent to split it with `devops roadmap
intake`.

Every item refine does not set Ready gets a next step (`NextStep`, #1758), recorded in its job
record: the open questions go to a person, a split goes to an agent with the proposed items, and
open dependencies block it. The section of refine holds the result of the round: the questions, Fit,
the suspected block, the dependencies, the watched files and the new items of the deferred parts.
The labels hold the Status and `checked-at` the commit. The comment that carries
`CONST_ROADMAP_REFINE_COMMENT_MARKER` is one event line that names the next step and the parts of
the section that hold it, and it posts only when the next step, the section without its `checked-at`
line or the item that holds the frame differs from the round before, or when the round files a
deferred part (#6196). Every round that writes a non-failed result records the time at which it
read the comments (`RefineRecordKey.READ_AT`), and the wait starts at that time (#6371). A later
round looks at an unchanged item again when a trusted comment follows that time, or when every
item that blocks it is closed. Comments after refine's last one or after `READ_AT` reach the model
as `replies`, also those that a round with no comment read. A round that reads the comments of
a waiting item records what they gave (`RefineRecordKey.COMMENTS_SEEN`, `COMMENTED_AT` and
`WAIT_REFS`: the count of comments the issue listing carried, the time of refine's last comment, and
the issues and paths that the parts of the section that name a cause and the replies name). So an
item that waits and holds that count costs no comment read and no body read: a new comment moves the
count, and the other exits use the record alone (#3667). A comment that is no reply costs one read,
and the round records the new count. Two waits still cost one comment read each round: an item that
refine set Ready and a person or the stage job set back to New, and an item that an account the jobs
do not trust opened. An item the model refines reads its comments once. The store reads each
blocker, path and named issue once a round. An item refine cannot write a design for (too big, or
two replies that never validated) waits on a body edit alone. An unchanged item whose record holds
no step is refined again so it gets one. The report groups every item by its next step.
A proposal with a suspected block or an open dependency also names the repository paths whose code
causes the block (`block_paths`). Refine records those that the checkout holds, at most
`CONST_ROADMAP_REFINE_MAX_BLOCK_PATHS`, and a later round looks at the waiting item again when a
commit on the default branch changed one of them at or after the start of the wait (#2005). That
costs one commit read for each recorded path of an item that still waits, once a round. When such a
look finds the result of the round before, or the store refuses its comment as a repeat, the round
records `RefineRecordKey.READ_AT` as its read time, so one change gives one look (#4793, #6196,
#6371).
The check of the alternatives job (#2650) is an input of both model calls (`alternatives`: its
verdict, tool, block and latest comment whole). The block holds the result, and the comment the
evidence of the run (#6195). A `covers` verdict asks a question: adopt the tool, or keep the item
with a reason (#2652). The refine model decides it with a review of options (owner decision of
2026-12-03, #8248): a `decision` that compares at least `CONST_ROADMAP_REFINE_MIN_OPTIONS` options,
1 of them chosen, and cites a verified source closes it. Any other answer leaves it open as a job
failure, and the item does not wait on a person. A reply of a person reaches the model and decides
the answer. Refine records the covering tool it asked about (`RefineRecordKey.ALTERNATIVES_ASKED`);
an open New or Ready item with another covering tool is refined again, though its body is
unchanged.
Inputs are minimized from `--source` at HEAD SHA (docs, cited files/lines, identifiers, repo map).
The proposal is one `chat_structured` call with `ai.for_task("refine")`: its prompts are
`roadmap_refine_proposal.md` and `roadmap_refine_reply.md`, the issue and the body's unanswered key
questions, numbered, reach the model as a JSON document, and `chat_structured` adds the schema each
reply must match. Deterministic validation checks sources, key questions and owner decisions. When
a fact or a decision has no verified source, or a body question no answer names, the investigation
(`refine_investigation`, #2398) runs one pydantic-ai agent with read-only tools on the pinned
commit, and with web search when the repository is public and a search provider is configured; its
revised proposal is validated the same way. A decision names the options it compared, a question
that only a person can answer (a secret value, hardware, a release or an edit of the devops-cli user configuration file `config.yaml`,
`SECURITY.md` Agent Steps) waits on a person, and the Ready check sets Status New → Ready only when
complete. The plan says when web search is off, and why.
A person waits only for a decision: a question marked `(a person decides)`. Every other failure of
the round is a job failure (`JobFailure`, #3632): the proposal fails a form check (`form_checks`),
a question stays open after the investigation with no verified source or no answer, or the
investigation ends with no proposal while such a question is open. A job failure writes no body and
no comment. The job record counts the tries on the body (`RefineRecordKey.TRIES`), names the failed
checks and keeps the last error, with the calls of the read tools that found no source. The next
step is `RETRY`, which a later round tries again, and `FAILED` at `roadmap.refine.max_tries`
tries, which a body edit ends, or one new round when older rules set it (#8185), and which the inbox
lists. The plan report counts the items that go on without a person.
A round records the version of the rules that set its next step (`RefineRecordKey.RULES`,
`CONST_ROADMAP_REFINE_RULES_SINCE`), also when its job fails. A wait on a person, or a `failed`
step, that older rules set gets one new round, with no reply and no body edit (#4795, #8185). A
person wait with no version is dated by the time of refine's last comment, and a `failed` wait with
no version counts as older.
A model call that fails skips only its item: refine writes the others, then fails with
`RoadmapRefineError` naming each skipped item, its error's class and its schema violation count.
Rejected credentials still stop the run at the first item.
An item whose refined body would pass the size limit is recorded rather than tried again: apply
writes no body and records the hashes of the body it saw, so the item reads as unchanged until its
body changes. A reply about an item that never validated (`StructuredOutputValidationError`,
`ReplyRejectedError` or `OutputTokenLimitError`, #10865) records the body's hash as failed, and a second one on the same body settles
the item the same way. A failure that says nothing about the item, such as a timeout, records
nothing (#1526).
Each free-text field of the reply is a `ReplyText`, so a placeholder such as `x` fails the schema.
The proposal call returns such a reply to the model once. A second one is a placeholder failure:
refine logs the skip and writes nothing for the item, and the round does not fail for it, so
`FailureLedger` never suspends the refine row for it (#3478).
An item whose round leaves a question to a person posts one owner-question frame
(`owner_question`), on the oldest open item that asks the question, and each other item that asks
it gets a link to that frame (#3077). The frame names the part of the section that holds the
question, and the record holds the item of the frame (`RefineRecordKey.FRAME`): when that item is
no longer the open item that holds the frame, the wait ends and the next round posts the frame
(#6196). The frame is the marker of the wait: a reply of a trusted
person to it resumes every open item whose record holds the question's hash, and the request of
each such item carries the answer text and the reference of the frame, which apply records as
`OwnerQuestionRecordKey.ANSWER`. A reply of a stranger, of a bot or of the account that the run
acts as (`actor`) answers nothing.
"""

from __future__ import annotations

import fnmatch
import itertools
import json
import logging
import re
import subprocess
from collections import deque
from collections.abc import Callable, Collection, Iterable, Iterator, Mapping, Sequence
from contextlib import contextmanager
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime, timedelta
from enum import StrEnum
from functools import cache, cached_property, partial
from pathlib import Path, PurePosixPath
from types import MappingProxyType
from typing import TYPE_CHECKING, Any, Final, Literal, Self

from markdown_it import MarkdownIt
from markdown_it.token import Token
from pydantic import AwareDatetime, ConfigDict, Field, field_validator, model_validator
from pydantic import ValidationError as MalformedRecordError
from pydantic_core import PydanticCustomError
from ruamel.yaml.error import YAMLError

from devops_cli.ai.ast.engine import EXT_TO_LANG
from devops_cli.ai.client import LLMClient, get_llm_client
from devops_cli.ai.client.factory import get_task_model
from devops_cli.ai.client.models import (
    AIClientError,
    AICredentialsError,
    OutputTokenLimitError,
    ReplyRejectedError,
    StructuredOutputValidationError,
)
from devops_cli.ai.client.structured import StructuredReply
from devops_cli.ai.context_budget import count_tokens, truncate_to_token_limit
from devops_cli.ai.page_text import PageText
from devops_cli.ai.task_loader import load_task_prompt
from devops_cli.ai.web_search import first_configured_provider, normalize_url
from devops_cli.config.commands import BIN_GIT
from devops_cli.config.constants import (
    CONST_AGENTS_MD_FILENAME,
    CONST_ROADMAP_ADR_DIRECTORY,
    CONST_ROADMAP_ALERT_WAIT_HOURS,
    CONST_ROADMAP_ALTERNATIVES_COMMENT_MARKER,
    CONST_ROADMAP_ALTERNATIVES_END_MARKER,
    CONST_ROADMAP_ALTERNATIVES_START_MARKER,
    CONST_ROADMAP_CRITICAL_PRIORITY,
    CONST_ROADMAP_P0_PRIORITY,
    CONST_ROADMAP_P1_PRIORITY,
    CONST_ROADMAP_P2_PRIORITY,
    CONST_ROADMAP_P3_PRIORITY,
    CONST_ROADMAP_PAGE_FETCH_MAX,
    CONST_ROADMAP_REFINE_COMMENT_CAP_WINDOW_HOURS,
    CONST_ROADMAP_REFINE_COMMENT_MARKER,
    CONST_ROADMAP_REFINE_CONTEXT_MAX_TOKENS,
    CONST_ROADMAP_REFINE_DEFINITIONS_PER_SYMBOL,
    CONST_ROADMAP_REFINE_END_MARKER,
    CONST_ROADMAP_REFINE_HELD_STATUSES,
    CONST_ROADMAP_REFINE_MAX_AGENT_COMMANDS,
    CONST_ROADMAP_REFINE_MAX_BLOCK_PATHS,
    CONST_ROADMAP_REFINE_MAX_BODY_CHARS,
    CONST_ROADMAP_REFINE_MAX_COMMENTS_PER_ITEM,
    CONST_ROADMAP_REFINE_MAX_PATHS_PER_SYMBOL,
    CONST_ROADMAP_REFINE_MAX_REPLIES,
    CONST_ROADMAP_REFINE_MAX_REPLY_TOKENS,
    CONST_ROADMAP_REFINE_MAX_REQUIREMENTS_PER_SPEC,
    CONST_ROADMAP_REFINE_MAX_SPECS,
    CONST_ROADMAP_REFINE_MAX_TRIES_CEILING,
    CONST_ROADMAP_REFINE_MAX_WAIT_CHECKS,
    CONST_ROADMAP_REFINE_MIN_OPTIONS,
    CONST_ROADMAP_REFINE_NO_BLOCK_TEXTS,
    CONST_ROADMAP_REFINE_OUTSIDE_MARKER,
    CONST_ROADMAP_REFINE_RULES_SINCE,
    CONST_ROADMAP_REFINE_START_MARKER,
    CONST_ROADMAP_RELEASE_MARKER,
    CONST_ROADMAP_STAGE_COMMENT_MARKER,
    CONST_ROADMAP_STAGE_COMMENT_MARKERS,
    CONST_ROADMAP_STATUS_NEW,
    CONST_ROADMAP_STATUS_READY,
    CONST_ROADMAP_TASK_TYPE,
    CONST_ROADMAP_URGENT_PRIORITIES,
)
from devops_cli.config.defaults import DEFAULT_ROADMAP_REFINE_LIMIT
from devops_cli.config.settings import load_settings
from devops_cli.core.process import run_subprocess, token_repository_scope
from devops_cli.core.repo import get_repo_origin_name
from devops_cli.docs.path_collector import (
    missing_paths_in_entries,
    missing_paths_in_text,
    tracked_tree_from_files,
    url_scheme,
)
from devops_cli.dry_run.requests import PlannedRequest
from devops_cli.exceptions.base import DevOpsCLIError
from devops_cli.exceptions.git import (
    GitHubNotAnIssueError,
    GitHubOperationError,
    GitHubRateLimitError,
    GitHubUnauthenticatedError,
)
from devops_cli.exceptions.roadmap import (
    RoadmapItemChangedError,
    RoadmapRefineError,
    ServiceStoppingError,
)
from devops_cli.exceptions.security import SecurityError
from devops_cli.exceptions.validation import ValidationError
from devops_cli.github.repo_ref import RepoRef, is_repository_name, repo_ref_or_none
from devops_cli.lang import MESSAGES
from devops_cli.roadmap.adr import Adr, adr_of, item_names_tool
from devops_cli.roadmap.agent_run import ensure_agent_run_context
from devops_cli.roadmap.alert_due import investigation_of, waits_for_investigation
from devops_cli.roadmap.ask_tools import research_ask
from devops_cli.roadmap.body_hash import (
    ISSUE_REF_RE,
    block_marker_of,
    body_hashes,
    close_blocks_before_markers,
    close_open_block,
    extract_section_and_outside,
    hash_text,
    is_unchanged,
)
from devops_cli.roadmap.claim import claimed_by
from devops_cli.roadmap.commit_title import commit_type, corrected_title, unlisted_type_reason
from devops_cli.roadmap.failure import (
    FailureClass,
    StepName,
    failure_class_of,
    first_violations,
    retry_after,
)
from devops_cli.roadmap.git_blob import BlobReader, read_blob
from devops_cli.roadmap.intake.intake import (
    IntakePlan,
    NewCandidate,
    Outcome,
    apply_intake,
    plan_intake,
)
from devops_cli.roadmap.intake.intake_model import IntakeModel, build_intake_model
from devops_cli.roadmap.item_trace import end_item_span, item_span
from devops_cli.roadmap.job_result import (
    SUCCESS_RESULTS,
    RoadmapJob,
    attempt_context,
    log_job_result,
)
from devops_cli.roadmap.markdown import commonmark_parser
from devops_cli.roadmap.owner_question import (
    OwnerQuestion,
    QuestionOption,
    asks_a_person,
    frame_hash,
    linked_frame_item,
)
from devops_cli.roadmap.owner_question import (
    answer_of as question_answer_of,
)
from devops_cli.roadmap.page_fetch import (
    TOOLSET_REFINE,
    PageFetch,
    named_urls,
    page_fetch_configured,
)
from devops_cli.roadmap.post_merge_step import (
    POST_MERGE_PERSON_CRITERION,
    POST_RELEASE_AGENT_CRITERION,
    PostMergeStepKind,
    agent_release_criterion_fields,
    agent_retention_days,
    post_merge_step_kind,
)
from devops_cli.roadmap.pull_form import PLACEHOLDER_ERROR_TYPE, ReplyText, is_placeholder
from devops_cli.roadmap.refine.proof_commands import (
    HookStages,
    precommit_hook_stages,
    unrunnable_commands,
)
from devops_cli.roadmap.refine.refine_investigation import (
    InvestigationStopped,
    InvestigationTools,
    investigate,
    task_window,
)
from devops_cli.roadmap.refine.refine_resolve import (
    ResolvedAnswerEntry,
    ResolvedInputs,
    parse_resolve_inputs,
    resolve_answers_changed,
    resolve_answers_hash_of,
    resolve_owner_frame_reply,
    resolved_request,
    strip_analogy_mark,
    verify_resolve_quote,
)
from devops_cli.roadmap.refine.unit_writes import UnitWrites
from devops_cli.roadmap.service_stop import raise_if_service_stops
from devops_cli.roadmap.soft_cap_defaults import soft_cap_value
from devops_cli.roadmap.soft_cap_points import (
    REFINE_TRIES_POINT,
    SoftCapCase,
    extension,
    remember,
    rule_extends,
    settle,
)
from devops_cli.roadmap.stage.stage_eval_cases import DefectType
from devops_cli.roadmap.stage.stage_pull_files import PullRequestFiles
from devops_cli.roadmap.status_sync import StatusFacts, owns_status, write_status
from devops_cli.roadmap.step_files import section_text
from devops_cli.roadmap.step_rules import (
    GENERIC_RULES_HEADING,
    RULES_HEADING,
    generic_rules,
    rules_section,
)
from devops_cli.roadmap.stores.comment_registry import (
    CommentJob,
    CommentKind,
    CommentTarget,
    JobComment,
    classify_comment_job,
    is_registered_job_comment,
)
from devops_cli.roadmap.stores.store import (
    AlternativesRecordKey,
    ChangeKind,
    GitHubState,
    IssueComment,
    Item,
    ItemTree,
    JobRecord,
    JudgeVerdict,
    OwnerQuestionRecordKey,
    RefineRecordKey,
    RoadmapStore,
    StageRecordKey,
    Verdict,
    as_utc,
    closed_body,
    get_roadmap_store,
)
from devops_cli.roadmap.trust import (
    is_approved,
    is_person_comment,
    is_trusted,
    trusted_replies,
)
from devops_cli.security.code_scanning import CodeScanningAlert
from devops_cli.security.sanitizer import SecretMatch, find_secret
from devops_cli.telemetry.instruments import ROADMAP_REFINE_COMMENTS_CAPPED_TOTAL, emit

if TYPE_CHECKING:
    from devops_cli.roadmap.dependencies import BlockerReads
    from devops_cli.roadmap.stage.stage import StageClient

logger = logging.getLogger(__name__)

# ── Models ────────────────────────────────────────────────────────────────────


# OpenSpec's test of a requirement's text: the word SHALL or MUST, in capitals
# (`containsShallOrMust` in OpenSpec 1.14.3, `dist/core/parsers/requirement-text.js`).
_SHALL_OR_MUST: Final[re.Pattern[str]] = re.compile(r"\b(SHALL|MUST)\b")


class AcceptanceCriterion(StructuredReply):
    """One requirement of the change in the shape of an OpenSpec spec delta (#1849): the
    requirement's `name` and its `requirement` text, which says SHALL or MUST, and one scenario,
    `scenario`, with its `when` and `then`. The rendered block goes into a change's spec delta as
    it is."""

    model_config = ConfigDict(extra="forbid")
    name: ReplyText
    requirement: ReplyText
    scenario: ReplyText
    when: ReplyText
    then: ReplyText

    @field_validator("requirement")
    @classmethod
    def _says_shall_or_must(cls, requirement: str) -> str:
        if not _SHALL_OR_MUST.search(requirement):
            raise ValueError(MESSAGES.roadmap.refine_requirement_keyword)
        return requirement


class DesignOption(StructuredReply):
    """One option a decision compared, and why it was chosen or rejected (#2398)."""

    model_config = ConfigDict(extra="forbid")
    option: ReplyText
    chosen: bool = False
    reason: ReplyText


class QuestionAnswer(StructuredReply):
    """A question and its answer. `kind` is `fact`, `decision`, or `person` for a decision only
    a person makes; `body_question` is the number of the body's key question it answers (#2398)."""

    model_config = ConfigDict(extra="forbid")
    question: ReplyText
    answer: ReplyText
    kind: Literal["fact", "decision", "person"]
    sources: list[str] = Field(default_factory=list)
    options: list[DesignOption] = Field(default_factory=list)
    body_question: int | None = None


# The most parts that one proposal moves to new issues (#2423): intake makes one embedding call and
# one proposal call for each part.
_MAX_DEFERRED_PARTS: Final[int] = 3
# How many times the proposal call sends a reply back to the model: one return, as the stage job
# does. A reply with a placeholder text is sent back with the schema report (#3478).
_REPLY_RETURNS: Final[int] = 1
# The version of the rules of this round, as the job record holds it (#4795).
_RULES_VERSION: Final[str] = CONST_ROADMAP_REFINE_RULES_SINCE.isoformat()
# The operation of the one read of the paths that the commit of a round tracks (#6444).
_TREE_OPERATION: Final[str] = "roadmap.refine.tree"


class DeferredPart(StructuredReply):
    """A part of the item that cannot be built as written, or that waits on a `person` question or
    a block that only an outside event settles. Refine files it as a new issue so that the rest of
    the item can reach Ready (#2423, #8475). `repository`, when non-empty, names the target
    `<owner>/<name>` repository (#8458)."""

    model_config = ConfigDict(extra="forbid")
    title: ReplyText = Field(min_length=1)
    problem: ReplyText = Field(min_length=1)
    why_deferred: ReplyText = Field(min_length=1)
    acceptance_criteria: list[ReplyText] = Field(min_length=1)
    repository: str = ""

    @field_validator("repository")
    @classmethod
    def _repository_form(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            return ""
        if is_placeholder(cleaned):
            raise PydanticCustomError(
                PLACEHOLDER_ERROR_TYPE,
                MESSAGES.roadmap.reply_placeholder,
            )
        return RepoRef(cleaned).display


class RefinementProposal(StructuredReply):
    model_config = ConfigDict(extra="forbid")
    problem_statement: ReplyText
    acceptance_criteria: list[AcceptanceCriterion] = Field(default_factory=list)
    existing_tool: ReplyText
    key_questions: list[QuestionAnswer] = Field(default_factory=list)
    fits_one_pr: bool = True
    split_offs: list[ReplyText] = Field(default_factory=list)
    # `none` is a value of the text that CONST_ROADMAP_REFINE_NO_BLOCK_TEXTS holds, so it is no
    # placeholder.
    suspected_block: str | None = None
    wait_until: AwareDatetime | None = None
    dependencies: list[int] = Field(default_factory=list)
    block_paths: list[str] = Field(default_factory=list)
    deferred: list[DeferredPart] = Field(default_factory=list, max_length=_MAX_DEFERRED_PARTS)

    @model_validator(mode="after")
    def _split_requires_two_parts(self) -> Self:
        if not self.fits_one_pr and len(self.split_offs) < 2:
            raise ValueError("split_offs must hold at least 2 parts when fits_one_pr is false.")
        return self


class CannotBuild(StructuredReply):
    """Structured reply returned when an item cannot be built as written, with no proposal (#7266).
    `agent_command`, when non-empty, names an ordered list of at most 10 commands an agent runs to
    deliver the item (#8455, #8935)."""

    model_config = ConfigDict(extra="forbid")
    reason: ReplyText
    evidence: ReplyText
    agent_command: list[str] = Field(
        default_factory=list, max_length=CONST_ROADMAP_REFINE_MAX_AGENT_COMMANDS
    )

    @field_validator("agent_command")
    @classmethod
    def _agent_command_entries_valid(cls, value: list[str]) -> list[str]:
        cleaned_list: list[str] = []
        for entry in value:
            if "\n" in entry or "\r" in entry:
                raise PydanticCustomError(
                    "agent_command_multiline",
                    "Each command in agent_command must be a single line.",
                )
            cleaned = entry.strip()
            if not cleaned:
                raise PydanticCustomError(
                    "agent_command_empty",
                    "Each command in agent_command must be non-empty.",
                )
            if is_placeholder(cleaned):
                raise PydanticCustomError(
                    PLACEHOLDER_ERROR_TYPE, MESSAGES.roadmap.reply_placeholder
                )
            cleaned_list.append(cleaned)
        return cleaned_list


def agent_commands(record: Mapping[Any, str | None]) -> tuple[str, ...]:
    """Ordered commands stored in `refine.agent_command`, one per line (#8455, #8935)."""
    raw = record.get(RefineRecordKey.AGENT_COMMAND) or ""
    return tuple(line.strip() for line in raw.splitlines() if line.strip())


class RefineReply(StructuredReply):
    """Structured refine reply: either a proposal or a cannot-build verdict (#7266).

    Both keys are required in the JSON schema that the model reads, through `StructuredReply`, and
    one of them is null. Validation still takes a reply with one key or a flat reply
    (`_coerce_variant`).
    """

    model_config = ConfigDict(extra="forbid")
    proposal: RefinementProposal | None = None
    cannot_build: CannotBuild | None = None

    @model_validator(mode="before")
    @classmethod
    def _coerce_variant(cls, data: Any) -> Any:
        if isinstance(data, CannotBuild):
            return {"cannot_build": data}
        if isinstance(data, RefinementProposal):
            return {"proposal": data}
        if isinstance(data, Mapping) and "proposal" not in data and "cannot_build" not in data:
            if data and set(data) <= {"reason", "evidence", "agent_command"}:
                return {"cannot_build": CannotBuild.model_validate(data)}
            return {"proposal": RefinementProposal.model_validate(data)}
        return data

    @model_validator(mode="after")
    def _exactly_one_variant(self) -> Self:
        if (self.proposal is None) == (self.cannot_build is None):
            given = "both" if self.proposal is not None else "neither"
            raise ValueError(
                f"RefineReply must set exactly one of proposal or cannot_build. "
                f"The reply set {given}: set one and give the other the value null."
            )
        return self


class NextStep(StrEnum):
    """What an item waits on after a refine round, and what makes refine look at it again (#1758).

    `READY`: refine set it to Ready. `PERSON`: a person answers the questions refine asked in a
    comment. `SPLIT`: an agent splits it as refine proposed in a comment. `BLOCKED`: the open
    items it depends on close. `ALTERNATIVES`: an item with no recorded check waits for the
    alternatives row while the check is on. Refine sets this wait at the start of the round,
    before it calls a model (#9646, #2951). A reply after refine's last comment, a body edit, or
    a commit on the default branch after that comment that changes a path the block cites (#2005)
    ends each of these waits, and a closed blocker ends `BLOCKED`. `EDIT`: refine cannot write a design
    for the body, and only a body edit ends the wait. `RETRY`: the job failed (the proposal failed
    a form check, a question that is no person's stayed open, or the review of a bot item refused
    the proposal, #4798) and a later round tries again.
    `FAILED`: the job failed `roadmap.refine.max_tries` times on the same body, and a body
    edit ends the wait, or one new round when rules older than the present ones set the step
    (#3632, #8185). `NONE`: refine changes no item that is closed, In Progress,
    Done or Blocked, or whose title type `intake` corrects (#4508).
    """

    READY = "ready"
    PERSON = "person"
    AGENT = "agent"
    SPLIT = "split"
    BLOCKED = "blocked"
    DATE = "date"
    ALTERNATIVES = "alternatives"
    EDIT = "edit"
    RETRY = "retry"
    FAILED = "failed"
    NONE = "none"


class JobCheck(StrEnum):
    """The check that a refine round failed, as `refine.failed_check` records it (#3632). The
    first three are the form checks of a proposal (`form_checks`). `DEPENDENCIES` is a quoted
    title in the Dependencies section of the body that names no single issue (#4803).
    `MISSING_SOURCE` is a question with no verified source that the investigation left open,
    `UNANSWERED_QUESTION` a question of the body that no answer names, and
    `INVESTIGATION_STOPPED` an investigation that ended with no proposal while such a question
    stayed open. `JUDGE_REFUSED` is the refusal of the review of a Ready proposal for an item
    that a bot opened (#4798)."""

    PROBLEM_STATEMENT = "problem_statement"
    EXISTING_TOOL = "existing_tool"
    ACCEPTANCE_CRITERIA = "acceptance_criteria"
    DEPENDENCIES = "dependencies"
    MISSING_SOURCE = "missing_source"
    UNANSWERED_QUESTION = "unanswered_question"
    INVESTIGATION_STOPPED = "investigation_stopped"
    JUDGE_REFUSED = "judge_refused"
    UNKNOWN_PATH = "unknown_path"
    UNRUNNABLE_COMMAND = "unrunnable_command"


@dataclass(frozen=True)
class JobFailure:
    """A round whose job failed, with no person to ask (#3632): the checks that failed and the
    last error, which names the calls of the read tools when they found no source. It is one line
    of text, whole. A refusal of the review also holds its open `findings`, one line each, which
    the next round gives to the model (#4798). A refusal that extends the soft cap holds the case
    that the decision point `refine.max_tries` judges (#9116)."""

    checks: tuple[JobCheck, ...]
    error: str
    findings: tuple[str, ...] = ()
    extended: SoftCapCase | None = None


@dataclass(frozen=True)
class PlannedDeferral:
    """A deferred part as refine files it, its text sanitized, and the intake plan of the new
    issue (#2423)."""

    part: DeferredPart
    plan: IntakePlan


@dataclass(frozen=True)
class RefinedItem:
    """An item's refinement. When `skip_reason` is set none of it is written; with `record_only`
    apply still records the hashes of the body refine saw, so the item reads as unchanged until
    its body changes (#1526). `next_step` is what the item waits on, with `step_details` (the
    questions, the split or the blockers) and the open items `blocked_by` (#1758), and
    `block_paths` the paths whose code causes the block (#2005). `body_hash` is the hash of the
    body without the alternatives job's block and refine's section, which the check for an
    unchanged item compares. For a written body it is the hash of `new_body`, so the close of an
    open block that the write adds before the section is no change on the next round (#6627).
    `read_body_hash` is the hash of the whole body that the round read, which the check before a
    write compares, so a block or a section written since the read is not lost.
    `alternatives_asked` is the URL of the covering tool that the round asked the model about
    (#2652). `deferred` holds the parts that apply files as new issues before it sets the item
    Ready (#2423). `after_stage_return` is set when the round looked again at the same body after
    the stage job returned the item, which apply records, so a second return waits on a person
    (#3483). `judge` is the verdict of the review of the proposal for an item that a bot opened,
    which apply records, and None for the item of a person (#3502). `failure` is set when the job
    failed: apply records it with the count of `tries` on this body. With `record_only` apply
    writes nothing else (#3632); a refusal of the review also writes the body and the Status, and
    no comment (#4798).
    `owner_question` is the one owner question that the round asked, which apply records with the
    hash of its frame (#3077), and `owner_answer` is the answer that a trusted person gave to the
    frame of the question the record holds, which the request of the item carries and apply
    records (#3077). `frame` is the item whose comment holds the frame of `owner_question`.
    `repeated` is set when the result is the one of the round before: the round posts no comment,
    and apply records `read_at`, the time at which the round read the comments of the item, so a
    reply made while the round ran ends the wait (#6196). A result that the round built before it
    read the comments holds the time it was built, and it posts no comment."""

    item: Item
    proposal: RefinementProposal
    open_questions: list[str]
    is_ready: bool
    needs_split: bool
    reason_comment: str | None
    new_body: str
    body_hash: str
    section_hash: str | None
    next_step: NextStep
    step_details: tuple[str, ...] = ()
    blocked_by: tuple[BlockerRef, ...] = ()
    block_paths: tuple[str, ...] = ()
    alternatives_asked: str | None = None
    read_body_hash: str = ""
    skip_reason: str | None = None
    record_only: bool = False
    deferred: tuple[PlannedDeferral, ...] = ()
    after_stage_return: bool = False
    judge: JudgeVerdict | None = None
    failure: JobFailure | None = None
    tries: int = 0
    owner_question: OwnerQuestion | None = None
    owner_answer: OwnerAnswer | None = None
    frame: int | None = None
    repeated: bool = False
    read_at: datetime = field(default_factory=lambda: datetime.now(UTC))
    context_before: int = 0
    context_after: int = 0
    tool_calls: tuple[tuple[int, tuple[tuple[str, int], ...]], ...] = ()
    cannot_build: CannotBuild | None = None
    stop_reason: str | None = None
    resolve_answers_hash: str | None = None
    release_tag: str | None = None
    wait_until: AwareDatetime | None = None


@dataclass(frozen=True)
class WaitingItem:
    """An item refine did not refine in this round, with the next step it waits on (#1758):
    `details` names the open items it waits on, or why refine leaves it alone.

    `cap_stop` is set when the cap on refine's comments stops the comment that would answer the
    item's newest comment, and no earlier round stopped it: the newest comment's creation time,
    which apply records in the item's job record, logs and counts (#2475).

    `notice` is set when an account that the jobs do not trust opened the item and no comment
    of a round told its author why the round leaves it alone: apply writes that comment once
    (#3502).

    `marks` is set when the round read the comments of the item and the job record does not hold
    what they gave: apply records it, so a later round reads no comment of the item while the
    count of its comments stays the same (#3667).
    """

    item: Item
    step: NextStep
    details: tuple[str, ...] = ()
    cap_stop: str | None = None
    notice: bool = False
    marks: JobRecord | None = None


@dataclass(frozen=True)
class RefineFailure:
    """An item refine skipped because its model call failed: the error's class name and the
    last reply's schema violation count (0 when it held no JSON, or the call got no reply),
    never the model's text.

    `item_caused` is set when the model answered about the item and no answer validated, which
    the item's own text brings again, so apply records it (#1526). A reply that the output token
    limit cut is such an answer too (#10865). A timeout or a dropped stream says nothing about the
    item.

    `placeholder` is set when each violation of the last reply is a placeholder text (#3478). That
    is a fault of the model, not of the item: apply records nothing for it, and the round does not
    fail for it (`raise_for_failed_items`).

    `failure_class` is the class of the error by the one table (`failure_class_of`). Apply records
    it with the step and the time, and the selection leaves the item out until the wait of that
    class has passed (#4061).
    """

    item: Item
    error: str
    failure_class: FailureClass
    violations: int = 0
    item_caused: bool = False
    placeholder: bool = False
    tool_calls: tuple[tuple[int, tuple[tuple[str, int], ...]], ...] = ()
    step: StepName = StepName.INVESTIGATE

    @classmethod
    def of(cls, item: Item, exc: AIClientError) -> RefineFailure:
        """The failure `exc` made of `item`'s model call."""
        violations = exc.violations if isinstance(exc, StructuredOutputValidationError) else 0
        placeholder = isinstance(exc, StructuredOutputValidationError) and exc.error_types == (
            PLACEHOLDER_ERROR_TYPE,
        )
        step = (
            StepName(exc.step)
            if exc.step is not None and exc.step in StepName._value2member_map_
            else StepName.INVESTIGATE
        )
        return cls(
            item=item,
            error=type(exc).__name__,
            failure_class=failure_class_of(exc),
            violations=violations,
            item_caused=step is not StepName.JUDGE
            and not placeholder
            and isinstance(
                exc, StructuredOutputValidationError | ReplyRejectedError | OutputTokenLimitError
            ),
            placeholder=placeholder,
            step=step,
        )


@dataclass(frozen=True)
class RefinePlan:
    repo: str
    sha: str = ""
    refined_items: list[RefinedItem] = field(default_factory=list)
    waiting_items: list[WaitingItem] = field(default_factory=list)
    has_writes: bool = False
    failed_items: list[RefineFailure] = field(default_factory=list)
    dry_run: bool = False
    requests: tuple[PlannedRequest, ...] = ()
    write_requests: tuple[PlannedRequest, ...] = ()
    web_search_off: str | None = None
    queue: int = 0
    """The ordered items less the items that wait (`selection.waiting`), keeping items after the
    round limit: the queue of the refine row (#5470, #9204). A run for a named item has none."""


@dataclass(frozen=True)
class RefineSelection:
    """What the selection of one refine round gave, with what it read: the items that the round
    takes (`candidates`), the items it leaves alone (`waiting`), and `queue`, the count of the
    ordered items less the items that wait (#4568).

    The Service row reads it to write what the round owes the waiting items and to submit the
    unit of each candidate, and `plan_refine` goes on with the model round on the same reads, so
    the two share one set of rules."""

    sha: str
    candidates: list[Item]
    waiting: list[WaitingItem]
    queue: int
    tracked_paths: frozenset[str]
    frames: dict[str, Item]
    graph: DependencyGraph
    open_numbers: frozenset[int]
    comments: dict[int, list[IssueComment]]
    reads: BlockerReads


@dataclass(frozen=True)
class RefineApplied:
    """The counts of the writes of refine. `changed_count` counts the items that changed since
    the read: refine did not write them, and the next round reads them again (#5299). `unwritten`
    names each item that keeps its body and its Status because intake did not file each of its
    deferred parts (#11230)."""

    refined_count: int = 0
    readied_count: int = 0
    split_count: int = 0
    comments_posted: int = 0
    changed_count: int = 0
    unwritten: tuple[int, ...] = ()

    def __add__(self, other: RefineApplied) -> RefineApplied:
        return RefineApplied(
            self.refined_count + other.refined_count,
            self.readied_count + other.readied_count,
            self.split_count + other.split_count,
            self.comments_posted + other.comments_posted,
            self.changed_count + other.changed_count,
            self.unwritten + other.unwritten,
        )


# ── The check of the alternatives job (#2652) ────────────────────────────────


@dataclass(frozen=True)
class RecordedCheck:
    """The check of the alternatives job (#2650) that an item holds: its verdict and tool from the
    job record, and its block from the body. A record with no block is no check, since a person
    deleted the block."""

    verdict: Verdict
    tool: str | None
    block: str


@dataclass(frozen=True)
class CoversQuestion:
    """The question a `covers` verdict asks: adopt the tool, or keep the item with a reason. The
    refine model decides it with a review of options (#8248). `answered` is set when a person's
    reply stays an answer while each later alternatives comment and the current check name the same tool
    (or on a linked shared frame), and then the reply decides the answer (#8446). `answers`
    holds those replies (the newest ones, each cut to its token cap): the request carries them, as
    `replies` loses them once refine comments again."""

    text: str
    answered: bool
    answers: tuple[str, ...] = ()


_ALTERNATIVES_BEFORE_TOOL_RE: Final[re.Pattern[str]] = re.compile(
    r"Before this check:\s*`[^`]+`,\s*tool\s+(\S+)"
)


def _alternatives_comment_before_tool(body: str) -> str | None:
    """The tool URL named in an alternatives comment's `Before this check:` line, or None."""
    matched = _ALTERNATIVES_BEFORE_TOOL_RE.search(body)
    return matched.group(1).rstrip(".,;:)") if matched else None


def _covers_comment_replies(
    comments: Sequence[IssueComment], current_tool: str
) -> Sequence[IssueComment]:
    """The slice of `comments` after the latest alternatives comment whose prior check named no
    tool or a different tool than `current_tool` (#8446)."""
    cutoff = 0
    for index, comment in enumerate(comments):
        if (
            CONST_ROADMAP_ALTERNATIVES_COMMENT_MARKER in comment.body
            and _alternatives_comment_before_tool(comment.body) != current_tool
        ):
            cutoff = index + 1
    return comments[cutoff:]


def recorded_check(item: Item, body: str) -> RecordedCheck | None:
    """The check of the alternatives job that `item` holds in its job record and in `body`, or
    None when it holds none."""
    _, block = extract_section_and_outside(
        body, CONST_ROADMAP_ALTERNATIVES_START_MARKER, CONST_ROADMAP_ALTERNATIVES_END_MARKER
    )
    recorded = item.job_record.get(AlternativesRecordKey.VERDICT)
    if block is None or not recorded:
        return None
    try:
        verdict = Verdict(recorded)
    except ValueError:
        return None
    tool = item.job_record.get(AlternativesRecordKey.TOOL) or None
    return RecordedCheck(verdict, tool, block.strip())


def _block_tool_name(block: str) -> str:
    """The tool name before ` (` on the `Tool:` line of `block`, or empty string."""
    for line in block.splitlines():
        if line.startswith("Tool:") and " (" in line:
            return line.removeprefix("Tool:").split(" (", 1)[0].strip()
    return ""


def _covering_tool(item: Item) -> str | None:
    """The URL of the tool that the item's recorded check found to cover it, or None."""
    check = recorded_check(item, item.body)
    if check is None or check.verdict is not Verdict.COVERS or check.tool is None:
        return None
    if item_names_tool(
        item.title,
        item.body,
        check.tool,
        _block_tool_name(check.block),
        item.job_record.get(AlternativesRecordKey.TOOL_NAME) or "",
    ):
        return None
    return check.tool


def _needs_second_look(item: Item) -> bool:
    """Whether the item holds a covering tool that no refine round asked about: refine looks at
    the item again, though its body is unchanged and it waits or is Ready.
    An item that waits on a body edit alone, or whose job failed as often as the limit allows, is
    left to that edit (#2652, #3632)."""
    tool = _covering_tool(item)
    asked = item.job_record.get(RefineRecordKey.ALTERNATIVES_ASKED)
    return (
        tool is not None
        and tool != asked
        and _recorded_step(item) not in (NextStep.EDIT, NextStep.FAILED)
        and item.job_record.get(RefineRecordKey.CANNOT_BUILD) != "true"
    )


def _latest_check_comment(comments: Sequence[IssueComment]) -> IssueComment | None:
    """The alternatives job's newest comment, or None when it left none."""
    marked = [c for c in comments if CONST_ROADMAP_ALTERNATIVES_COMMENT_MARKER in c.body]
    return marked[-1] if marked else None


def _alternatives_request(
    check: RecordedCheck | None, comments: Sequence[IssueComment], covers: CoversQuestion | None
) -> dict[str, Any] | None:
    """The `alternatives` key of a request: the recorded check, whose block holds the result
    (the reason, and what the tool covers and lacks), the job's latest comment whole, which holds
    the evidence of the run, and the replies of persons that answer a `covers` question, or None
    when the item holds no check. The comment of a check before #6195 holds the covers and the
    lacks itself, so refine still reads them there."""
    if check is None:
        return None
    latest = _latest_check_comment(comments)
    return {
        "verdict": check.verdict.value,
        "tool": check.tool,
        "block": check.block,
        "comment": latest.body if latest else None,
        "answers": list(covers.answers) if covers is not None else [],
    }


def _linked_frame_answer(
    tool_url: str,
    question: str,
    frame_comments: Sequence[IssueComment],
    actor: str | None,
) -> IssueComment | None:
    """The newest trusted person reply after the shared covers frame on the frame item (#6602),
    excluding comments marked by any roadmap job."""
    if not frame_comments:
        return None
    raw = f"{question} {_A_PERSON_DECIDES}"
    candidates = dict.fromkeys(
        (
            sanitize_text(" ".join(raw.split()), set()),
            raw,
            sanitize_text(" ".join(question.split()), set()),
            question,
        )
    )
    for candidate in candidates:
        question_hash = _owner_question(tool_url, candidate).hash
        if not any(frame_hash(comment.body) == question_hash for comment in frame_comments):
            continue
        filtered = [
            comment
            for comment in frame_comments
            if frame_hash(comment.body) == question_hash
            or not is_registered_job_comment(comment.body)
        ]
        return question_answer_of(filtered, question_hash, actor=actor)
    return None


def covers_question(
    check: RecordedCheck | None,
    comments: Sequence[IssueComment],
    *,
    frame_comments: Sequence[IssueComment] = (),
    actor: str | None = None,
    title: str = "",
    body: str = "",
    tool_name: str = "",
) -> CoversQuestion | None:
    """The question that a `covers` check asks the refine model, or None for any other check or
    when the item already names the covering tool (#6443). A reply stays an answer while each
    later alternatives comment and the current check name the same tool (#8446), or when a
    trusted person replies after the shared frame on the linked frame item (#6602): a comment of a
    roadmap job, bot, or `actor` is no answer."""
    if check is None or check.verdict is not Verdict.COVERS or not check.tool:
        return None
    if (title or body) and item_names_tool(
        title, body, check.tool, _block_tool_name(check.block), tool_name
    ):
        return None
    question = MESSAGES.roadmap.refine_alternatives_question.format(url=check.tool)
    candidates = _covers_comment_replies(comments, check.tool)
    persons = [comment for comment in candidates if is_person_comment(comment, actor)]
    frame_reply = (
        _linked_frame_answer(check.tool, question, frame_comments, actor)
        if linked_frame_item(comments) is not None
        else None
    )
    replies = [*persons, frame_reply] if frame_reply is not None else list(persons)
    replies.sort(key=lambda comment: comment.created_at)
    answers = tuple(
        truncate_to_token_limit(reply.body, max_tokens=CONST_ROADMAP_REFINE_MAX_REPLY_TOKENS)
        for reply in replies[-CONST_ROADMAP_REFINE_MAX_REPLIES:]
    )
    return CoversQuestion(
        question,
        bool(replies),
        answers,
    )


def _asked_questions(
    body: str,
    covers: CoversQuestion | None,
    *,
    resolved_hashes: Collection[str] = (),
) -> list[str]:
    """The questions the request numbers: the body's unanswered key questions not already answered
    by `resolve` (#4806), then the `covers` question, which the refine model decides (#8248)."""
    asked = [q for q in body_questions(body) if hash_text(q) not in resolved_hashes]
    return [*asked, covers.text] if covers is not None else asked


def _reviews_options(qa: QuestionAnswer, sources: Sequence[str]) -> bool:
    """Whether `qa` decides a question with a review of options (#8248): a `decision` that
    compares at least `CONST_ROADMAP_REFINE_MIN_OPTIONS` options, exactly 1 of them chosen, and
    cites at least 1 verified source of `sources`."""
    return (
        qa.kind == "decision"
        and len(qa.options) >= CONST_ROADMAP_REFINE_MIN_OPTIONS
        and sum(option.chosen for option in qa.options) == 1
        and bool(sources)
    )


# ── Git & Checkout Inspection ─────────────────────────────────────────────────


DEFAULT_GIT_RESULT_TIMEOUT_SECONDS: Final[float] = 15


def git_result(
    checkout: Path, *args: str, timeout: float = DEFAULT_GIT_RESULT_TIMEOUT_SECONDS
) -> tuple[int, str]:
    """The exit code of `git <args>` in `checkout` and its output, or its error text on failure."""
    try:
        proc = run_subprocess(
            [BIN_GIT, "-C", str(checkout), *args],
            env={"GIT_TERMINAL_PROMPT": "0"},
            timeout=timeout,
            quiet=True,
        )
        return proc.returncode, proc.stdout if proc.returncode == 0 else (proc.stderr or "").strip()
    except subprocess.TimeoutExpired as exc:
        logger.warning("git %s timed out after %s s", " ".join(args[:3]), exc.timeout)
        return 124, f"git command timed out after {exc.timeout} seconds"


def inspect_checkout(source: Path | str, expected_repo: str) -> str:
    """Inspects the checkout at `source`, verifies origin matches `expected_repo`, and returns
    its HEAD sha, which pins the code refine read. Raises GitHubOperationError if origin
    mismatch.
    """
    path = Path(source)
    origin_name = get_repo_origin_name(path)
    if not origin_name or origin_name.lower() != expected_repo.lower():
        raise GitHubOperationError(
            f"Checkout at {source} origin ({origin_name}) does not match expected repository {expected_repo}.",
            operation="roadmap.refine.inspect_checkout",
            details={
                "source": str(source),
                "origin": str(origin_name),
                "expected": expected_repo,
            },
        )
    code_sha, sha = git_result(path, "rev-parse", "HEAD")
    sha = sha.strip()
    if code_sha != 0 or not sha:
        raise GitHubOperationError(
            f"Could not determine HEAD SHA in {source}.",
            operation="roadmap.refine.inspect_checkout",
            details={"source": str(source)},
        )
    return sha


# ── Context Minimization ──────────────────────────────────────────────────────

_WHOLE_PATH_RE = re.compile(r"^[`\([]?([a-zA-Z0-9_\-\./]+?)(?::(\d+)(?:-(\d+))?)?[`\)\]:.,]?$")
_CITED_PATH_RE = re.compile(
    r"`([a-zA-Z0-9_\-\./]+?)(?::(\d+)(?:-(\d+))?)?`"
    r"|"
    r"(?:(?<=[\s\(\[])|^)"
    r"([a-zA-Z0-9_\-\./]+\.[a-zA-Z0-9_]+|[a-zA-Z0-9_\-\.]*/[a-zA-Z0-9_\-\./]*[a-zA-Z0-9_\-])"
    r"(?::(\d+)(?:-(\d+))?)?(?=[\s\)\].,]|$)"
)
_BACKTICK_IDENT_RE = re.compile(r"`([a-zA-Z_][a-zA-Z0-9_]{2,})`")


def _path_match_parts(match: re.Match[str]) -> tuple[str, str | None, str | None]:
    if match.group(1) is not None:
        return match.group(1), match.group(2), match.group(3)
    return match.group(4), match.group(5), match.group(6)


def _slice_lines(content: str, start: int | None, end: int | None) -> str:
    lines = content.splitlines()
    if start is None:
        return content
    s = max(1, start) - 1
    e = min(len(lines), end or start)
    return "\n".join(lines[s:e])


def _cited_matches(body: str) -> Iterator[tuple[str, str | None, str | None]]:
    """The path of each file that `body` cites with its line range, if any, once for each path.
    A path with `..` or a leading `/` is no cited file."""
    seen: set[str] = set()
    for match in _CITED_PATH_RE.finditer(body):
        path, start, end = _path_match_parts(match)
        if ".." in path or path.startswith("/") or path in seen:
            continue
        seen.add(path)
        yield path, start, end


def cited_paths(body: str) -> list[str]:
    """The files that `body` cites, in the order of the text, each once."""
    return [path for path, _, _ in _cited_matches(body)]


def cited_identifiers(body: str) -> list[str]:
    """The identifiers that `body` cites in backticks, in the order of the text, each once."""
    return list(dict.fromkeys(m.group(1) for m in _BACKTICK_IDENT_RE.finditer(body)))


def _collect_cited_files(
    source: Path, sha: str, body: str, *, files: BlobReader | None = None
) -> dict[str, str]:
    """Read each file cited in `body` once through `files` (or a new `BlobReader`)."""
    found: dict[str, str] = {}
    reader = BlobReader(source, sha) if files is None else files
    matches = list(_cited_matches(body))
    reader.prefetch(path for path, _, _ in matches)
    for path, start_s, end_s in matches:
        content = reader.read(path)
        if content is not None:
            start = int(start_s) if start_s else None
            end = int(end_s) if end_s else None
            found[path] = _slice_lines(content, start, end)
            if len(found) >= 10:
                break
    return found


# Pathspecs that exclude large archive and test fixtures from the identifier grep (#4878).
_IDENTIFIER_EXCLUDE_PATHSPECS: Final[tuple[str, ...]] = (
    ":(exclude)openspec/changes/archive",
    ":(exclude)tests/fixtures",
)


def _collect_identifiers(source: Path, sha: str, body: str) -> list[str]:
    results: list[str] = []
    for ident in sorted(cited_identifiers(body))[:5]:
        code, out = git_result(
            source,
            "grep",
            "-n",
            "-F",
            "-w",
            "--max-count=5",
            "-e",
            ident,
            sha,
            "--",
            *_IDENTIFIER_EXCLUDE_PATHSPECS,
        )
        if code == 0 and out:
            lines = out.splitlines()[:5]
            results.extend(lines)
        if len(results) >= 20:
            break
    return results[:20]


# The files of a test: under `tests/`, or named like a test (#3012).
_TEST_DIR: Final[str] = "tests/"
_TEST_FILE_PATTERNS: Final[tuple[str, ...]] = ("test_*.py", "*_test.py")
# The files that name a symbol: the source files of each language that tree-sitter reads (#3012,
# #4638). Markdown is no source, and its headings define no code.
SYMBOL_PATHSPECS: Final[tuple[str, ...]] = tuple(
    f"*{ext}" for ext, language in EXT_TO_LANG.items() if language != "markdown"
)
_SPECS_DIR: Final[str] = "openspec/specs"
_REQUIREMENT_RE = re.compile(r"^### Requirement:[ \t]*(.+?)[ \t]*$", re.MULTILINE)
# The root of the modules that a capability name covers, such as `src/devops_cli/roadmap/refine/refine.py`.
_PACKAGE_ROOT: Final[tuple[str, ...]] = ("src", "devops_cli")


def _paths_of(output: str, sha: str) -> list[str]:
    """The sorted paths in the NUL-ended (or line-ended) output of `git grep -l` at `sha`."""
    items = output.split("\0") if "\0" in output else output.splitlines()
    return sorted(item.removeprefix(f"{sha}:") for item in items if item)


def _grep_files(
    source: Path, sha: str, needles: Sequence[str], pathspecs: Sequence[str], *, word: bool = False
) -> list[str]:
    """The sorted paths of the files at `sha` under `pathspecs` that hold one of `needles`."""
    flags = ["-l", "-z", "-F", *(["-w"] if word else [])]
    needle_args = [arg for needle in needles for arg in ("-e", needle)]
    code, out = git_result(source, "grep", *flags, *needle_args, sha, "--", *pathspecs)
    return _paths_of(out, sha) if code == 0 and out else []


def _is_test_path(path: str) -> bool:
    name = PurePosixPath(path).name
    return path.startswith(_TEST_DIR) or any(
        fnmatch.fnmatchcase(name, pattern) for pattern in _TEST_FILE_PATTERNS
    )


def _symbol_section(ident: str, paths: Sequence[str], defined: Sequence[str] = ()) -> str | None:
    """The places that define `ident`, then the tests and the callers that reference it: at most
    the bound of each, and the count of those left out."""
    tests = [p for p in paths if _is_test_path(p)]
    callers = [p for p in paths if not _is_test_path(p)]
    shown_tests = tests[:CONST_ROADMAP_REFINE_MAX_PATHS_PER_SYMBOL]
    room = CONST_ROADMAP_REFINE_MAX_PATHS_PER_SYMBOL - len(shown_tests)
    shown_callers = callers[:room]
    if not shown_tests and not shown_callers:
        return None
    lines = [f"### Tests and callers of `{ident}`"]
    if defined:
        shown_defined = defined[:CONST_ROADMAP_REFINE_DEFINITIONS_PER_SYMBOL]
        more = len(defined) - len(shown_defined)
        lines.append(
            f"Defined at: {', '.join(shown_defined)}" + (f" ({more} more)" if more else "")
        )
    for title, group in (("Tests:", shown_tests), ("Callers:", shown_callers)):
        if group:
            lines += [title, *(f"- {p}" for p in group)]
    left_out = len(paths) - len(shown_tests) - len(shown_callers)
    if left_out:
        shown = len(paths) - left_out
        lines.append(f"({shown} of {len(paths)} paths shown; {left_out} more left out)")
    return "\n".join(lines)


def _definition_places(source: Path, sha: str, ident: str) -> list[str]:
    """The `<path>:<line>` of each definition of `ident` at `sha`."""
    # The definition lookup reads `git_result` and `SYMBOL_PATHSPECS` of this module.
    from devops_cli.roadmap.premise import definition_lines

    lines = definition_lines(source, sha, ident) or ()
    return [":".join(line.removeprefix(f"{sha}:").split(":", 2)[:2]) for line in lines]


def _collect_symbol_sections(source: Path, sha: str, body: str) -> list[str]:
    """For each identifier the item cites, its definitions and the test files and caller files that
    name it."""
    idents = sorted(cited_identifiers(body))[:5]
    sections = (
        _symbol_section(
            ident,
            _grep_files(source, sha, [ident], SYMBOL_PATHSPECS, word=True),
            _definition_places(source, sha, ident),
        )
        for ident in idents
    )
    return [section for section in sections if section]


def _module_capability_key(path: str) -> str | None:
    """The name `<package>-<module>` of a module of the package, such as `roadmap-refine` for
    `src/devops_cli/roadmap/refine/refine.py`: a capability of that name, or one whose name it begins
    with, covers the module. None for a file outside the package."""
    parts = PurePosixPath(path).with_suffix("").parts
    if parts[:2] != _PACKAGE_ROOT or len(parts) < 3:
        return None
    named = [part for part in parts[2:] if part != "__init__"][-2:]
    return "-".join(part.replace("_", "-") for part in named)


def _capability_of(path: str) -> str:
    """The capability of the spec file `path`: the folder path under `openspec/specs/`, flat as
    `<name>` or nested as `<area>/<name>` (#4622)."""
    return PurePosixPath(path).parent.relative_to(_SPECS_DIR).as_posix()


def _covers_module(capability: str, key: str) -> bool:
    """Whether `capability` covers the module of the key `key`: the capability, or the area of a
    nested one, is the key or the start of the key up to a hyphen."""
    area = capability.split("/", 1)[0]
    return key == area or key.startswith(f"{area}-")


def _capabilities_of_files(source: Path, sha: str, cited: Sequence[str]) -> list[str]:
    """The sorted capabilities of the specs at `sha` that cover a cited file: by the name of its
    module, or because the spec names its path. A nested capability has the name of its area."""
    code, out = git_result(source, "ls-tree", "-r", "-z", "--name-only", sha, _SPECS_DIR)
    if code != 0 or not out or not cited:
        return []
    listed = out.split("\0") if "\0" in out else out.splitlines()
    known = {_capability_of(p) for p in listed if p.endswith("/spec.md")}
    keys = {key for path in cited if (key := _module_capability_key(path))}
    by_name = {c for c in known if any(_covers_module(c, k) for k in keys)}
    by_path = {_capability_of(p) for p in _grep_files(source, sha, cited, [_SPECS_DIR])}
    return sorted(by_name | (by_path & known))


def _requirements_section(capability: str, text: str) -> str | None:
    names = _REQUIREMENT_RE.findall(text)
    if not names:
        return None
    shown = names[:CONST_ROADMAP_REFINE_MAX_REQUIREMENTS_PER_SPEC]
    lines = [f"### Requirements of {capability}", *(f"- {name}" for name in shown)]
    if len(shown) < len(names):
        lines.append(f"({len(shown)} of {len(names)} requirements shown)")
    return "\n".join(lines)


def _collect_spec_requirements(
    source: Path, sha: str, cited: Sequence[str], *, files: BlobReader | None = None
) -> list[str]:
    """For each spec that covers a cited file, the names of its requirements, read once through
    `files` (or a new `BlobReader`)."""
    capabilities = _capabilities_of_files(source, sha, cited)[:CONST_ROADMAP_REFINE_MAX_SPECS]
    reader = BlobReader(source, sha) if files is None else files
    spec_paths = [f"{_SPECS_DIR}/{c}/spec.md" for c in capabilities]
    reader.prefetch(spec_paths)
    sections = (
        _requirements_section(c, reader.read(path) or "")
        for c, path in zip(capabilities, spec_paths, strict=True)
    )
    return [section for section in sections if section]


def _collect_repo_map(source: Path, sha: str, paths: Sequence[str]) -> list[str]:
    dirs = {str(Path(p).parent) for p in paths if "/" in p}
    files: list[str] = []
    for d in sorted(dirs):
        code, out = git_result(source, "ls-tree", "-r", "-z", "--name-only", sha, d)
        if code == 0 and out:
            items = out.split("\0") if "\0" in out else out.splitlines()
            files.extend([f for f in items if f][:15])
        if len(files) >= 50:
            break
    return files[:50]


class RefineContext(str):
    """The text of the collected repository context and its token counts before and after the cap."""

    before: int
    after: int

    def __new__(cls, text: str, before: int = 0, after: int = 0) -> Self:
        instance = super().__new__(cls, text)
        instance.before = before
        instance.after = after
        return instance


_ADR_INDEX_HEADING: Final[str] = (
    "### ADRs in force (call `read_file` on `docs/adr/` for the full text)"
)


def _collect_adr_index(source: Path, sha: str, *, files: BlobReader | None = None) -> str | None:
    """One-line index (`ADR NNNN: <title>`) of ADRs in force at `sha`, sorted by number, read in
    one batch through `files` (or a new `BlobReader`) (#5465, #10947)."""
    code_adr, adr_list = git_result(
        source, "ls-tree", "-r", "-z", "--name-only", sha, CONST_ROADMAP_ADR_DIRECTORY
    )
    if code_adr != 0 or not adr_list:
        return None
    adr_items = adr_list.split("\0") if "\0" in adr_list else adr_list.splitlines()
    adr_paths = [path for path in adr_items if path]
    reader = BlobReader(source, sha) if files is None else files
    reader.prefetch(adr_paths)
    adrs: list[Adr] = []
    for adr_path in adr_paths:
        adr_content = reader.read(adr_path)
        if not adr_content:
            continue
        parsed = adr_of(adr_path, adr_content)
        if parsed is not None and parsed.in_force:
            adrs.append(parsed)
    if not adrs:
        return None
    adrs.sort(key=lambda adr: adr.number)
    lines = [f"ADR {adr.number:04d}: {adr.title}" for adr in adrs]
    return "\n".join((_ADR_INDEX_HEADING, *lines))


def collect_context(
    source: Path,
    sha: str,
    body: str,
    max_tokens: int,
    *,
    files: BlobReader | None = None,
) -> RefineContext:
    """Collects docs, cited code, grep results, and repo map, capped to token budget. Each file is
    read at most once through `files` (or a new `BlobReader`) (#10947)."""
    sections: list[str] = []
    reader = BlobReader(source, sha) if files is None else files
    reader.prefetch([CONST_AGENTS_MD_FILENAME, "CONTEXT.md"])

    # The rules of the repository at the item's commit: its AGENTS.md, or the generic rules of the
    # kit when that commit holds none. They come first, because the cut of the budget takes the
    # end of the text first (#4650).
    agents = reader.read(CONST_AGENTS_MD_FILENAME)
    if agents:
        sections.append(rules_section(RULES_HEADING, agents.strip()))
    else:
        sections.append(rules_section(GENERIC_RULES_HEADING, generic_rules(source)))

    # CONTEXT.md
    ctx = reader.read("CONTEXT.md")
    if ctx:
        sections.append(f"### CONTEXT.md\n{ctx}")

    adr_index = _collect_adr_index(source, sha, files=reader)
    if adr_index:
        sections.append(adr_index)

    # Tests and callers of each cited symbol, and the requirements of the specs of the cited
    # files. They are short and bounded, so they come before the cited code, which the cut of the
    # budget takes from the end first (#3012).
    cited = _collect_cited_files(source, sha, body, files=reader)
    sections.extend(_collect_symbol_sections(source, sha, body))
    sections.extend(_collect_spec_requirements(source, sha, list(cited.keys()), files=reader))

    # Cited files
    for p, text in cited.items():
        sections.append(f"### Code: {p}\n{text}")

    # Backticked identifiers
    grep_hits = _collect_identifiers(source, sha, body)
    if grep_hits:
        sections.append("### Identifier matches\n" + "\n".join(grep_hits))

    # Repo map
    repo_files = _collect_repo_map(source, sha, list(cited.keys()))
    if repo_files:
        sections.append("### Relevant Directory Tree\n" + "\n".join(repo_files))

    raw_text = "\n\n".join(sections)
    if not raw_text:
        return RefineContext("", 0, 0)
    before = count_tokens(raw_text)
    truncated = truncate_to_token_limit(raw_text, max_tokens=max_tokens)
    after = count_tokens(truncated) if before > max_tokens else before
    return RefineContext(truncated, before, after)


# ── Web Search State ──────────────────────────────────────────────────────────


@dataclass(frozen=True)
class WebSearch:
    """The round's web search: whether the investigation searches the web, or, when web search is
    off, the reason, which the plan reports once (#2398). `fetch` is true when the investigation may
    also fetch the text of a page: web search is on and `browser.url` is set (#3890)."""

    on: bool = False
    off_reason: str | None = None
    fetch: bool = False


def web_search_of(store: RoadmapStore) -> WebSearch:
    """The round's web search: on for a public repository when at least one search provider is
    configured, else off with the reason. DuckDuckGo needs no key, so a public repository has web
    search with the default providers (#3925). A failed read of the repository's visibility turns
    it off; a spent quota stops the round."""
    texts = MESSAGES.roadmap
    try:
        is_private = store.repository_is_private()
    except GitHubRateLimitError:
        raise
    except GitHubOperationError as exc:
        logger.warning("Could not read repository visibility: %s", exc)
        return WebSearch(off_reason=texts.refine_web_off_unread)
    if is_private:
        return WebSearch(off_reason=texts.refine_web_off_private)
    if first_configured_provider():
        return WebSearch(on=True, fetch=page_fetch_configured())
    return WebSearch(off_reason=texts.refine_web_off_no_provider)


# ── Proposal Validation ───────────────────────────────────────────────────────

_OWNER_DECISIONS_HEADING_RE = re.compile(r"^#+\s*Owner decisions\b", re.IGNORECASE)


# The marks an answer's text gets: a fact with no source and a person's question open a question,
# and a decision follows the owner, a sourced best practice, or is only proposed (#2398).
_MISSING_SOURCE: Final[str] = "(missing verified source)"
_A_PERSON_DECIDES: Final[str] = "(a person decides)"
_OWNER_DECISION: Final[str] = "(owner decision)"
_BEST_PRACTICE: Final[str] = "(best practice)"
_PROPOSED: Final[str] = "(proposed)"
_MARKS_RE = re.compile(
    "|".join(
        re.escape(mark)
        for mark in (_MISSING_SOURCE, _A_PERSON_DECIDES, _OWNER_DECISION, _BEST_PRACTICE, _PROPOSED)
    )
)
# How the investigation's request names a decision that has no verified source (#2398).
_DECISION_WITHOUT_SOURCE: Final[str] = "(decision with no verified source)"

# The characters that can close a question's text without answering it.
_EMPHASIS_CHARS: Final[str] = "*_` \t"
_KEY_QUESTIONS_TITLE_RE = re.compile(r"Key questions\b", re.IGNORECASE)
_DEPENDENCIES_TITLE_RE = re.compile(r"Dependencies\b", re.IGNORECASE)
# The punctuation that can follow or wrap an issue reference in a list of them, such as `(#12),`.
_REFERENCE_PUNCTUATION: Final[str] = ".,;:()[]"
# A text in straight or curly double quotes, such as the title of a dependency (#4803).
_QUOTED_RE = re.compile(r'"([^"\n]+)"|“([^”\n]+)”')


def _ends_section(token: Token, level: int) -> bool:
    """Whether `token` ends a section under a heading of `level`: a heading of the same or a
    higher level, or an HTML block that the start or the end marker of a job block bounds (#6613),
    by the rule of each job block reader (`block_marker_of`, #6736). A marker in a code span or
    inside a paragraph is inline text and ends no section."""
    if token.type == "heading_open":
        return int(token.tag[1:]) <= level
    return block_marker_of(token) is not None


def _section_tokens(tokens: Sequence[Token], title_re: re.Pattern[str]) -> list[Token]:
    """The tokens under the first heading whose title `title_re` matches, up to the next heading
    of the same or a higher level or up to the start or the end marker of a job block, whichever
    comes first; a lower heading stays inside the section. A heading inside a job block, such as
    a part of the refine block, still starts a section (#6613)."""
    for index, token in enumerate(tokens[:-1]):
        if token.type == "heading_open" and title_re.match(tokens[index + 1].content.strip()):
            level = int(token.tag[1:])
            rest = tokens[index + 3 :]
            end = next(
                (i for i, other in enumerate(rest) if _ends_section(other, level)), len(rest)
            )
            return list(rest[:end])
    return []


def _top_items(tokens: Sequence[Token]) -> list[list[Token]]:
    """The tokens inside each top-level list item of `tokens`, in order."""
    items: list[list[Token]] = []
    for token in tokens:
        if token.type == "list_item_open" and token.level == 1:
            items.append([])
        elif token.type == "list_item_close" and token.level == 1:
            continue
        elif items and token.level > 1:
            items[-1].append(token)
    return items


def _unanswered_question(item: Sequence[Token]) -> str | None:
    """The question an item asks when nothing answers it, else None.

    The item's first paragraph is its text, its wrapped lines joined. Text after the last
    question mark, other than emphasis, answers it in place, and so does any block after that
    paragraph inside the item, such as a nested list, a paragraph or a code block.
    """
    if len(item) < 3 or item[0].type != "paragraph_open" or item[1].type != "inline":
        return None
    text = " ".join(item[1].content.split())
    _, mark, after = text.rpartition("?")
    answered = bool(after.strip(_EMPHASIS_CHARS)) or len(item) > 3
    return text if mark and not answered else None


def body_questions(body: str) -> list[str]:
    """The key questions the body leaves unanswered, in order (#2398).

    Under the person's "Key questions" heading, outside refine's own section and up to the next
    heading of the same or a higher level or the marker of a job block (`_section_tokens`), each
    top-level list item that asks a question (its first paragraph holds a question mark) and that
    nothing answers (`_unanswered_question`) is a question. A list item with no question mark, and
    a paragraph or a code block outside the list, is not. The body is parsed as CommonMark, so a
    question that wraps to a second line stays one question, and a heading in a code block is
    not a heading.
    """
    persons_text, _ = extract_section_and_outside(body)
    section = _section_tokens(commonmark_parser().parse(persons_text), _KEY_QUESTIONS_TITLE_RE)
    asked = (_unanswered_question(item) for item in _top_items(section))
    return [question for question in asked if question]


BlockerRef = int | str
"""A blocker: the number of an issue of this repository, or the text `owner/name#<n>` of an issue
of another `service.repos` repository (#6519)."""


def ref_text(ref: BlockerRef) -> str:
    """`#12` for a number, and the text itself for a reference of another repository."""
    return f"#{ref}" if isinstance(ref, int) else ref


def refs_text(refs: Iterable[BlockerRef]) -> str:
    """The references in the form of a message: `#2, dan-petty/infra#7`."""
    return ", ".join(ref_text(ref) for ref in refs)


def blocker_reads(service_repos: Collection[str] | None = None) -> BlockerReads:
    """One cache of the state of each blocker of another `service.repos` repository, for one
    selection (#6519)."""
    # `dependencies` imports this module, so the import of its cache comes in here.
    from devops_cli.roadmap.dependencies import BlockerReads

    return BlockerReads(service_repos)


def own_blockers(refs: Iterable[BlockerRef]) -> tuple[int, ...]:
    """The numbers of this repository among `refs`, in order (#6519). A board or a graph of this
    repository holds no node for an issue of another one."""
    return tuple(ref for ref in refs if isinstance(ref, int))


def _managed(
    refs: Iterable[BlockerRef], service_repos: Collection[str] | None = None
) -> list[BlockerRef]:
    """`refs` with each reference of another repository kept only when `service_repos` names its
    repository, in the spelling that `service_repos` gives (#6519). A number of this repository
    stays a number, and a repository outside `service.repos` names no blocker. The settings are
    read only for a reference of another repository, so a body of this repository costs none."""
    found = list(refs)
    if not any(isinstance(ref, str) for ref in found):
        return found
    allowed = _allowed_wait_repos(service_repos)
    kept: list[BlockerRef] = []
    for ref in found:
        if isinstance(ref, int):
            kept.append(ref)
            continue
        repo, _, number = ref.rpartition("#")
        canonical = allowed.get(repo.casefold())
        if canonical is not None:
            kept.append(f"{canonical}#{number}")
    return kept


def body_dependencies(
    body: str, *, service_repos: Collection[str] | None = None
) -> list[BlockerRef]:
    """The issues the body names as a blocker under a "Dependencies" heading, in order (#2654).

    The section is the one refine writes (`render_proposal_section`) or a person writes: the
    text under the heading, up to the next heading of the same or a higher level or up to the
    start or the end marker of a job block (#6613), so the Lacks list of an alternatives block
    names no blocker. Each block of the section, a paragraph or the text of a list item, names its
    blockers (`_block_blockers`); the body is parsed as CommonMark, so a heading in a code block is
    not a heading. A block that a person leaves open above a job block is closed first
    (`close_blocks_before_markers`), so the parse finds the job blocks that each reader finds
    (#6736). A bare `#N` is the number of an issue of this repository, and a qualified
    `owner/name#N` is the text of an issue of another repository, kept only when `service_repos`
    names its repository (#6519).
    """
    closed = close_blocks_before_markers(body)
    section = _section_tokens(commonmark_parser().parse(closed), _DEPENDENCIES_TITLE_RE)
    return _managed(
        (
            ref
            for token in section
            if token.type == "inline"
            for ref in _block_blockers(token.content)
        ),
        service_repos,
    )


def body_blocks(body: str) -> list[int]:
    """The own-repository issues that this item blocks under a "Dependencies" heading (#9557).

    Reads the same Dependencies section as `body_dependencies`, keeping only sentences that state
    this item blocks the named issue (`This item blocks #N`, `Blocks #N`, `#N needs this item`,
    `#N waits for this item`, `#N depends on this item`, `#N comes after this item`, or
    `#N is blocked by this item`). Qualified references to other repositories are excluded.
    """
    closed = close_blocks_before_markers(body)
    section = _section_tokens(commonmark_parser().parse(closed), _DEPENDENCIES_TITLE_RE)
    return [
        ref
        for token in section
        if token.type == "inline"
        for ref in _block_blocked_issues(token.content)
    ]


# The first words of a block that says that the item waits for no issue, such as `None.` (#6451).
_NO_BLOCKER_WORDS: Final[frozenset[str]] = frozenset({"none", "no"})
# The phrases of a block whose issue changes the same code and merges in either order (#6451).
_ORDER_FREE: Final[tuple[str, ...]] = ("no merge order", "rebase before the second")
# The words after which the next issue references name a link and no blocker: a parent, a child,
# a tracker, a related issue, the source of the item, or the issue of an owner decision (#6451).
_LINK_WORDS: Final[frozenset[str]] = frozenset(
    {"child", "children", "parent", "tracker", "related", "source", "decision", "decisions"}
)
# `Part of #N` names the parent of the item (#6451).
_PART_OF: Final[tuple[str, str]] = ("part", "of")
# The words that join the issue references of one link, such as `Related: #1, #2 and #3`.
_JOIN_WORDS: Final[frozenset[str]] = frozenset({"", "and", "or", "&"})
# A sentence that names an issue that waits for this item, the parent of the item, or an issue
# that the item does not wait for (#6451).
_NOT_A_BLOCKER_RE = re.compile(
    r"\b(?:needs|waits for|depends on|comes after|blocked by) this item\b"
    r"|\bthis item blocks\b|\bis the (?:parent|tracker)\b"
    r"|\bdoes not (?:wait for|depend on)\b|\bis not a dependency\b"
)
# The marks that end a sentence, and the marks that can close a sentence after its last word.
_SENTENCE_ENDS: Final[tuple[str, ...]] = (".", ";", "!", "?")
_CLOSING_MARKS: Final[str] = ")]\"'*_`"


def _block_blockers(text: str) -> list[BlockerRef]:
    """The issues that one block of a Dependencies section names as blockers, in order (#6451).

    Each issue reference names a blocker, also in prose such as `#5421 (merged first).` or
    `Depends on #5380.`, because a missed blocker lets a job take an item too early. A reference
    names no blocker in these cases: the block starts with `None` or `No`, the block names an issue
    that merges in either order, its sentence names a reverse link or a parent
    (`_NOT_A_BLOCKER_RE`), a link word such as `Part of`, `Child`, `Related` or `Source` comes
    before it in its sentence (`_sentence_blockers`), or it is in parentheses with other words.
    A qualified `owner/name#N` reference keeps the text that the block gives, and the caller
    resolves the repository that it names (#6519).
    """
    words = text.split()
    if not words or _bare_word(words[0]) in _NO_BLOCKER_WORDS:
        return []
    if any(phrase in " ".join(words).casefold() for phrase in _ORDER_FREE):
        return []
    return [
        ref
        for sentence in _sentences(text)
        if not _NOT_A_BLOCKER_RE.search(" ".join(sentence).casefold())
        for ref in _sentence_blockers(_units(sentence))
    ]


# A sentence that says this item blocks the named issues (#9557).
_BLOCKS_SENTENCE_RE = re.compile(
    r"\b(?:needs|waits for|depends on|comes after|blocked by) this item\b"
    r"|\bthis item blocks\b"
)


def _block_blocked_issues(text: str) -> list[int]:
    """The own-repository issues that one Dependencies block states this item blocks (#9557)."""
    words = text.split()
    if not words or _bare_word(words[0]) in _NO_BLOCKER_WORDS:
        return []
    found: list[int] = []
    for sentence in _sentences(text):
        lowered = " ".join(sentence).casefold()
        if not (_BLOCKS_SENTENCE_RE.search(lowered) or _bare_word(sentence[0]) == "blocks"):
            continue
        found.extend(ref for ref in _sentence_blockers(_units(sentence)) if isinstance(ref, int))
    return found


def _bare_word(word: str) -> str:
    """A word in lower case, stripped of the punctuation of a list and of emphasis."""
    return word.strip(_REFERENCE_PUNCTUATION + _EMPHASIS_CHARS + '"').casefold()


def _sentences(text: str) -> list[list[str]]:
    """The words of each sentence of a block. A sentence ends at a word that ends with `.`, `;`,
    `!` or `?`, and at the end of a line, outside parentheses."""
    sentences: list[list[str]] = [[]]
    depth = 0
    for line in text.splitlines():
        for word in line.split():
            sentences[-1].append(word)
            depth = max(0, depth + word.count("(") - word.count(")"))
            if depth == 0 and word.rstrip(_CLOSING_MARKS).endswith(_SENTENCE_ENDS):
                sentences.append([])
        if depth == 0:
            sentences.append([])
    return [sentence for sentence in sentences if sentence]


def _units(words: Sequence[str]) -> list[tuple[str, ...]]:
    """The words of a sentence, with the words of each group in parentheses as one unit."""
    units: list[tuple[str, ...]] = []
    group: list[str] = []
    depth = 0
    for word in words:
        inside = depth > 0
        depth = max(0, depth + word.count("(") - word.count(")"))
        if not inside and "(" not in word:
            units.append((word,))
            continue
        group.append(word)
        if depth == 0:
            units.append(tuple(group))
            group = []
    if group:
        units.append(tuple(group))
    return units


def _sentence_blockers(units: Sequence[tuple[str, ...]]) -> list[BlockerRef]:
    """The issues that one sentence names as blockers, in order (#6451).

    The references that follow a link word, up to the first other word after them, name a link:
    `Merge first: #4835, child 8 of #4833` names #4835 and not its parent #4833. A group in
    parentheses names a blocker only when it holds issue references only, such as `(#123)`; a
    note such as `(hold: ... of #6519)` names none. A qualified `owner/name#N` reference keeps the
    text that the sentence gives (#6519).
    """
    found: list[BlockerRef] = []
    linked = named = False
    for index, unit in enumerate(units):
        if "(" in unit[0]:
            inner = [word.strip(_REFERENCE_PUNCTUATION) for word in unit]
            inner = [word for word in inner if word.casefold() not in _JOIN_WORDS]
            if not linked and inner and all(_is_reference(word) for word in inner):
                found.extend(_ref_of(word) for word in inner)
            continue
        word = unit[0].strip(_REFERENCE_PUNCTUATION)
        bare = _bare_word(word)
        after = _bare_word(units[index + 1][0]) if index + 1 < len(units) else ""
        if bare in _LINK_WORDS or (bare, after) == _PART_OF:
            linked, named = True, False
        elif _is_reference(word):
            named = linked
            if not linked:
                found.append(_ref_of(word))
        elif linked and named and bare not in _JOIN_WORDS:
            linked = False
    return found


# A qualified issue reference of another repository, such as `dan-petty/infra#7` (#6519).
_QUALIFIED_REFERENCE_RE: Final[re.Pattern[str]] = re.compile(
    r"^([A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+)#([1-9]\d*)$"
)


def _is_reference(word: str) -> bool:
    """Whether a word stripped of the punctuation of a list names an issue: `#` and digits, such
    as `#12`, or a qualified `owner/name#12` of another repository (#6519)."""
    return (word.startswith("#") and word[1:].isdigit()) or bool(
        _QUALIFIED_REFERENCE_RE.match(word)
    )


def _ref_of(word: str) -> BlockerRef:
    """The blocker that a reference word names: its number for `#12`, and the text itself for
    `owner/name#12`, whose repository the caller resolves (#6519)."""
    return int(word[1:]) if word.startswith("#") else word


def _names_an_issue(token: Token) -> bool:
    """Whether an inline token names an issue by its number, of this repository or of another one
    (`_is_reference`), with list punctuation around."""
    return any(_is_reference(word.strip(_REFERENCE_PUNCTUATION)) for word in token.content.split())


@dataclass(frozen=True)
class TitleDependencies:
    """The dependencies that the person's Dependencies section names by a quoted title (#4803):
    the issue that each title names, in order, and each title that names no single issue."""

    numbers: tuple[int, ...] = ()
    unmatched: tuple[str, ...] = ()


@dataclass(frozen=True)
class KnownItems:
    """What the checks of a proposal read of the Items of the repository: the numbers, and the
    dependencies that the body names by a quoted title. The model phase of a unit has no store,
    so the phase that reads GitHub gives it this (#10265)."""

    numbers: frozenset[int] = frozenset()
    titled: TitleDependencies = field(default_factory=TitleDependencies)

    @classmethod
    def of(cls, store: RoadmapStore, body: str) -> KnownItems:
        """What the Items of `store` give for `body`."""
        items = store.items() if hasattr(store, "items") else []
        return cls(frozenset(item.number for item in items), title_dependencies(body, items))


def _quoted_titles(body: str) -> list[str]:
    """The quoted Conventional Commit titles of the person's Dependencies section, in order. A
    list item or a paragraph that names an issue as `#N` or `owner/name#N` names its issues by
    number, so its quoted text is no title (#11554)."""
    persons_text, _ = extract_section_and_outside(body)
    section = _section_tokens(commonmark_parser().parse(persons_text), _DEPENDENCIES_TITLE_RE)
    quoted = (
        " ".join(next(text for text in match.groups() if text is not None).split())
        for token in section
        if token.type == "inline" and not _names_an_issue(token)
        for match in _QUOTED_RE.finditer(token.content)
    )
    return [text for text in quoted if commit_type(text) is not None]


def title_dependencies(body: str, items: Sequence[Item]) -> TitleDependencies:
    """The issues that the person's Dependencies section names by a quoted Conventional Commit
    title (#4803). A title names the one open Item with that exact title, else the one closed Item
    with it: a delivered dependency holds nothing back. A title that no Item has, or that two
    Items have, is unmatched, and only `#N` names that issue.

    Only an Item of a trusted account (`is_trusted`) has a title here. Any account can give its
    issue the title of another one, or a title that another one had before a rename, so a copy
    could hide an open blocker or hold back a free item (#11483). A closed Item holds nothing back,
    so a read of the open Items gives the same blockers as a read of every Item."""
    titles = _quoted_titles(body)
    if not titles:
        return TitleDependencies()
    by_title: dict[str, list[Item]] = {}
    for item in items:
        if item.title in titles and is_trusted(item):
            by_title.setdefault(item.title, []).append(item)
    numbers: list[int] = []
    unmatched: list[str] = []
    for title in titles:
        named = by_title.get(title, [])
        pool = [item for item in named if item.state is GitHubState.OPEN] or named
        if len(pool) == 1:
            numbers.append(pool[0].number)
        else:
            unmatched.append(title)
    return TitleDependencies(tuple(dict.fromkeys(numbers)), tuple(dict.fromkeys(unmatched)))


@dataclass(frozen=True)
class DependencyGraph:
    """The declared dependencies of the open items as one graph, and the cycle of each item that a
    dependency leads back to (#6449).

    A node is an open item of the sequence the graph was built from. The edges of an item are the
    blockers among the issues that its job record, its Dependencies section and its quoted titles
    name, by the rule that the jobs share (`dependencies.open_blockers`, #6450): an issue that the
    sequence does not hold as an open item gives no edge, so a closed dependency holds nothing
    back, the item and its parent trackers give no edge, and another tracker gives an edge to each
    of its open sub-issues. `tree` holds the sub-issue links, from the sequence unless the caller
    gives a tree, and the jobs read it for the same rule. Refine gives a tree of all Items, so a
    closed parent breaks no chain of ancestors. `cycle_of` gives, for an item that a dependency leads back to, a shortest
    path from the item through its dependencies back to it. It searches only for the item that the
    caller asks for (#6516).
    """

    edges: dict[int, tuple[int, ...]] = field(default_factory=dict)
    tree: ItemTree = field(default_factory=ItemTree, compare=False, repr=False)
    open_numbers: frozenset[int] = field(default_factory=frozenset, compare=False, repr=False)

    @classmethod
    def of(cls, items: Sequence[Item], *, tree: ItemTree | None = None) -> DependencyGraph:
        """The graph of the open items of `items`, built from that sequence alone: it reads no
        store and sends no request. `tree` gives the sub-issue links, the links of `items` when
        None; a lazy tree reads its Items only when an open item names an open tracker."""
        open_items = {item.number: item for item in items if item.state is GitHubState.OPEN}
        tree = tree if tree is not None else ItemTree.of(items)
        return cls(
            edges={
                number: _edges_of(item, items, open_items, tree)
                for number, item in open_items.items()
            },
            tree=tree,
            open_numbers=frozenset(open_items),
        )

    def cycle_of(self, number: int) -> tuple[int, ...] | None:
        """A shortest path from `number` through its dependencies back to it, or None when no
        dependency of it leads back."""
        return _path_back(self.edges, number)

    def with_edges(self, number: int, blockers: tuple[int, ...]) -> DependencyGraph:
        """A graph whose declared edges for `number` are replaced by `blockers` (#6515)."""
        return replace(self, edges={**self.edges, number: blockers})


def _edges_of(
    item: Item, items: Sequence[Item], open_items: Mapping[int, Item], tree: ItemTree
) -> tuple[int, ...]:
    """The open blockers of `item` among the issues that its job record, its Dependencies section
    and its quoted titles name, in order, by the rule that the jobs share (#6450). Only the open
    items of `open_items` count, and a blocker of another repository gives no edge, because the
    graph holds no node of another repository (#6519)."""
    named = (
        *recorded_blockers(item, service_repos=()),
        *body_dependencies(item.body, service_repos=()),
        *title_dependencies(item.body, items).numbers,
    )
    return own_blockers(_blockers(item, own_blockers(named), open_items.get, tree))


def _blockers(
    item: Item,
    numbers: Iterable[BlockerRef],
    found: Callable[[int], Item | None],
    tree: ItemTree,
    *,
    reads: BlockerReads | None = None,
) -> tuple[BlockerRef, ...]:
    """The open blockers of `item` among `numbers`, by the one rule of refine, stage and implement
    (`dependencies.open_blockers`, #6450). `reads` gives the state of a blocker of another
    `service.repos` repository, and without it such a blocker holds nothing back (#6519)."""
    # The shared rule reads `body_dependencies` and `DependencyGraph` of this module.
    from devops_cli.roadmap.dependencies import open_blockers

    return open_blockers(item, numbers, found, tree, reads=reads)


def _path_back(edges: Mapping[int, Sequence[int]], start: int) -> tuple[int, ...] | None:
    """A shortest path from `start` through the edges that ends at `start`, or None when no
    dependency of `start` leads back to it (#6516). The breadth-first search reaches each item at
    its least distance first, in the order of the edges, and keeps one parent for each item, so the
    first edge back to `start` closes a shortest cycle. It builds the path once, at the end."""
    parents: dict[int, int] = {}
    queue = deque([start])
    while queue:
        number = queue.popleft()
        for next_number in edges.get(number, ()):
            if next_number == start:
                path = [number]
                while path[-1] != start:
                    path.append(parents[path[-1]])
                return (*reversed(path), start)
            if next_number not in parents:
                parents[next_number] = number
                queue.append(next_number)
    return None


def cycle_text(path: Sequence[int]) -> str:
    """The path of a cycle as a person reads it, such as `#1 → #2 → #1`."""
    return " → ".join(f"#{number}" for number in path)


def _extract_heading_bullets(body: str, heading_re: re.Pattern[str]) -> list[str]:
    lines = body.splitlines()
    in_section = False
    bullets: list[str] = []
    for line in lines:
        if line.startswith("#"):
            if heading_re.match(line.strip()):
                in_section = True
                continue
            elif in_section:
                break
        if in_section:
            stripped = line.strip()
            if stripped.startswith(("-", "*")) or (
                len(stripped) > 2 and stripped[0].isdigit() and stripped[1] in ". "
            ):
                content = re.sub(r"^([-\*]|\d+\.)\s+", "", stripped)
                if content:
                    bullets.append(content)
            elif stripped and not bullets:
                bullets.append(stripped)
    return bullets


def _checkout_path(cited: str, source: Path, sha: str) -> str | None:
    """The repository path that `cited` names, without its line, when the checkout holds it at
    `sha`; None for other text and for a path outside the repository."""
    match = _WHOLE_PATH_RE.match(cited.strip())
    if match is None:
        return None
    path = match.group(1)
    if ".." in path or path.startswith("/"):
        return None
    code, _ = git_result(source, "cat-file", "-e", f"{sha}:{path}")
    return path if code == 0 else None


def _block_paths(cited: Sequence[str], source: Path, sha: str) -> list[str]:
    """The checkout's paths among `cited`, each one time and without its line, at most
    `CONST_ROADMAP_REFINE_MAX_BLOCK_PATHS` of them (#2005)."""
    kept: list[str] = []
    for text in cited:
        path = _checkout_path(text, source, sha)
        if path is not None and path not in kept:
            kept.append(path)
        if len(kept) >= CONST_ROADMAP_REFINE_MAX_BLOCK_PATHS:
            break
    return kept


def _url_allowed(url: str, allowed_urls: set[str]) -> bool:
    """Whether `url` matches a verified URL in `allowed_urls` modulo trailing slash (#8470)."""
    if url in allowed_urls:
        return True
    normalized = normalize_url(url)
    return any(normalize_url(candidate) == normalized for candidate in allowed_urls)


def _is_valid_source(src: str, allowed_urls: set[str], files: BlobReader) -> bool:
    """Whether `src` is an allowed URL or a file that the item's commit holds at the line that it
    names. `files` reads each cited file of the item one time, so a file that many sources cite
    costs one git process (#9476)."""
    if _url_allowed(src, allowed_urls) or url_scheme(src) in {"http", "https"}:
        return _url_allowed(src, allowed_urls)
    match = _WHOLE_PATH_RE.match(src.strip())
    if not match:
        return False
    path = match.group(1)
    if ".." in path or path.startswith("/"):
        return False
    line_s = match.group(2)
    content = files.read(path)
    if content is None:
        return False
    if line_s:
        line_num = int(line_s)
        total_lines = len(content.splitlines())
        return 1 <= line_num <= max(1, total_lines)
    return True


def _marked(
    qa: QuestionAnswer,
    owner_decisions: Sequence[str],
    *,
    verified_owner_quote: bool = False,
    rule_issue: int | None = None,
) -> QuestionAnswer:
    """`qa` with the one mark of its kind: a person's question, or a decision that quotes an
    owner decision (from the body or a verified quote), follows an analogy rule of `#N`, follows
    a best practice with a verified source, or is only proposed (#2398, #4806). A mark the model
    copied from an earlier section goes first, so the answer holds one."""
    if qa.kind == "fact":
        return qa
    answer = " ".join(_MARKS_RE.sub("", strip_analogy_mark(qa.answer)).split())
    marker = _A_PERSON_DECIDES
    if qa.kind == "decision":
        quotes_owner = verified_owner_quote or any(
            d in answer.lower() for d in owner_decisions if len(d) > 5
        )
        if quotes_owner:
            marker = _OWNER_DECISION
        elif rule_issue is not None:
            marker = f"(proposed, by the rule of #{rule_issue})"
        else:
            marker = _BEST_PRACTICE if qa.sources else _PROPOSED
    return qa.model_copy(update={"answer": f"{answer} {marker}".strip()})


def _verified_resolve_quote(
    entry: ResolvedAnswerEntry | None,
    qa_sources: Sequence[str],
    files: BlobReader,
    comments: Sequence[IssueComment],
) -> tuple[str, str] | None:
    """Return `(verified_ref, quote)` when `entry` carries a quote matching a tracked doc or
    trusted comment (#4806)."""
    if entry is None or not entry.quote:
        return None
    candidate_sources = tuple(dict.fromkeys([*qa_sources, *entry.sources]))
    return verify_resolve_quote(
        entry.quote,
        candidate_sources,
        read_blob=files.read,
        comments=comments,
    )


def _resolve_entry_for(
    resolved: ResolvedInputs | None, question: str
) -> tuple[ResolvedAnswerEntry | None, str, str]:
    clean = " ".join(_MARKS_RE.sub("", strip_analogy_mark(question)).split())
    entry = (
        resolved.entry_for_question(clean) or resolved.entry_for_question(question)
        if resolved is not None
        else None
    )
    return entry, hash_text(clean), hash_text(question)


def _cited_paths_of(proposal: RefinementProposal, resolved: ResolvedInputs | None) -> list[str]:
    """The files that the sources of the key questions of `proposal` and of the resolved answers of
    `resolved` cite, each once, so one `git cat-file --batch` process reads them (#9476)."""
    answers = resolved.answers if resolved is not None else ()
    sources = [
        *(src for qa in proposal.key_questions for src in qa.sources),
        *(src for entry in answers for src in entry.sources),
    ]
    paths: list[str] = []
    for src in sources:
        match = _WHOLE_PATH_RE.match(src.strip())
        if match is not None and ".." not in match.group(1) and not match.group(1).startswith("/"):
            paths.append(match.group(1))
    return list(dict.fromkeys(paths))


def _valid_qa_sources(
    qa: QuestionAnswer,
    res_entry: ResolvedAnswerEntry | None,
    allowed_urls: set[str],
    files: BlobReader,
) -> list[str]:
    valid_srcs = [s for s in qa.sources if _is_valid_source(s, allowed_urls, files)]
    if res_entry is not None and res_entry.sources:
        valid_srcs.extend(
            s
            for s in res_entry.sources
            if s not in valid_srcs and _is_valid_source(s, allowed_urls, files)
        )
    return valid_srcs


def _synthesized_resolve_qas(
    resolved: ResolvedInputs | None,
    seen_question_hashes: set[str],
    owner_decisions: Sequence[str],
    allowed_urls: set[str],
    files: BlobReader,
    comments: Sequence[IssueComment],
) -> list[QuestionAnswer]:
    if resolved is None:
        return []
    synthesized_list: list[QuestionAnswer] = []
    for res_entry in resolved.answers:
        if (
            not res_entry.is_answered
            or res_entry.is_p_step
            or not res_entry.answer
            or res_entry.question_hash in seen_question_hashes
        ):
            continue
        verified_quote = _verified_resolve_quote(res_entry, res_entry.sources, files, comments)
        valid_entry_srcs = [
            s for s in res_entry.sources if _is_valid_source(s, allowed_urls, files)
        ]
        if verified_quote is not None and verified_quote[0] not in valid_entry_srcs:
            valid_entry_srcs.append(verified_quote[0])
        if verified_quote is None and res_entry.rule_issue is None and not valid_entry_srcs:
            continue
        synthesized = QuestionAnswer(
            question=res_entry.text or res_entry.question_hash,
            answer=res_entry.answer,
            kind="decision",
            sources=valid_entry_srcs,
        )
        synthesized_list.append(
            _marked(
                synthesized,
                owner_decisions,
                verified_owner_quote=verified_quote is not None,
                rule_issue=res_entry.rule_issue if verified_quote is None else None,
            )
        )
        seen_question_hashes.add(res_entry.question_hash)
    return synthesized_list


def _resolved_owner_decisions(
    proposal: RefinementProposal,
    resolved: ResolvedInputs,
    files: BlobReader,
    comments: Sequence[IssueComment],
) -> list[tuple[str, str]]:
    items: list[tuple[str, str]] = []
    for qa in proposal.key_questions:
        res_e, _, _ = _resolve_entry_for(resolved, qa.question)
        if vq := _verified_resolve_quote(res_e, qa.sources, files, comments):
            items.append((vq[1], vq[0]))
    return items


def _resolved_post_merge_steps(
    resolved: ResolvedInputs | None,
) -> tuple[bool, list[tuple[str, str]]]:
    has_person = False
    agent_qas: list[tuple[str, str]] = []
    if resolved is None:
        return has_person, agent_qas
    for res_entry in resolved.answers:
        if not res_entry.is_p_step:
            continue
        if post_merge_step_kind(res_entry.text, res_entry.answer or "") is PostMergeStepKind.AGENT:
            agent_qas.append((res_entry.answer or "", res_entry.text))
        else:
            has_person = True
    return has_person, agent_qas


def _classify_person_qa(
    qa: QuestionAnswer,
    *,
    skipped: bool,
    res_entry: ResolvedAnswerEntry | None,
) -> tuple[PostMergeStepKind | None, bool]:
    """Return `(post_merge_step_kind, is_open_person_question)` for one `person` QA."""
    if skipped:
        if not (res_entry and res_entry.is_p_step):
            return None, False
        return post_merge_step_kind(qa.question, qa.answer) or PostMergeStepKind.PERSON, False
    step_kind = post_merge_step_kind(qa.question, qa.answer)
    return (step_kind, False) if step_kind is not None else (None, True)


def _append_post_merge_criteria(
    criteria: Sequence[AcceptanceCriterion],
    *,
    has_person: bool,
    agent_qas: Sequence[tuple[str, str]],
) -> list[AcceptanceCriterion]:
    validated_criteria = list(criteria)
    existing = {criterion.name.strip() for criterion in validated_criteria}
    if has_person and POST_MERGE_PERSON_CRITERION not in existing:
        validated_criteria.append(
            AcceptanceCriterion(
                name=POST_MERGE_PERSON_CRITERION,
                requirement=(
                    "After the pull request merges, a person MUST complete the post-merge step."
                ),
                scenario="Post-merge person step",
                when="the pull request is merged and released",
                then="a person completes or confirms the post-merge check",
            )
        )
    if agent_qas and POST_RELEASE_AGENT_CRITERION not in existing:
        answer_text, question_text = agent_qas[0]
        req, scen, when_text, then_text = agent_release_criterion_fields(answer_text, question_text)
        validated_criteria.append(
            AcceptanceCriterion(
                name=POST_RELEASE_AGENT_CRITERION,
                requirement=req,
                scenario=scen,
                when=when_text,
                then=then_text,
            )
        )
    return validated_criteria


def validate_proposal(
    proposal: RefinementProposal,
    body: str,
    allowed_urls: set[str],
    source: Path,
    sha: str,
    store: RoadmapStore | KnownItems,
    covers: CoversQuestion | None = None,
    *,
    resolved: ResolvedInputs | None = None,
    comments: Sequence[IssueComment] = (),
    answered_hashes: Collection[str] = (),
    files: BlobReader | None = None,
) -> tuple[RefinementProposal, list[str]]:
    """Deterministically validates proposal sources, key questions, decisions and block paths.
    Returns (validated_proposal, open_questions).

    A fact with no verified source and a pre-build question only a person decides are open
    questions, and so is each of the body's unanswered key questions whose number no answer names
    (#2398). Post-merge merge and post-release live-proof `person` questions convert into a
    `Pending a person after the merge` criterion with no open question (#6445). Resolved question
    hashes from `resolve` (#4806) are not asked again, `P_STEP` resolve entries convert to the
    post-merge criterion, and `(owner decision)` requires an outside owner decision or a verified
    quote. The key questions and owner decisions are the person's, read from the body outside
    refine's own section, so a refined item's section never asks its own questions again (#1758).
    Only the block paths that the checkout holds are kept (#2005). A `covers` question (#2652) is
    numbered after the body's questions, and it is open, with no mark of a question for a person,
    until a review of options (`_reviews_options`) names it (#8248). `files` reads each cited file
    at `sha` in one `git cat-file --batch` process and keeps it for the item (#9476); with no
    reader, one reads the cited files of this call.
    """
    files = BlobReader(source, sha) if files is None else files
    files.prefetch(_cited_paths_of(proposal, resolved))
    open_questions: list[str] = []
    validated_qa: list[QuestionAnswer] = []
    skip_hashes = set(answered_hashes) | (
        set(resolved.answered_hashes) if resolved is not None else set()
    )
    has_post_merge_step, agent_step_qas = _resolved_post_merge_steps(resolved)
    asked = _asked_questions(body, covers, resolved_hashes=skip_hashes)
    covers_number = len(asked) if covers is not None else None
    covers_decided = False
    persons_text, _ = extract_section_and_outside(body)
    owner_decisions = [
        line.strip().lower()
        for line in _extract_heading_bullets(persons_text, _OWNER_DECISIONS_HEADING_RE)
    ]
    seen_question_hashes: set[str] = set()

    for qa in proposal.key_questions:
        res_entry, q_hash, raw_hash = _resolve_entry_for(resolved, qa.question)
        valid_srcs = _valid_qa_sources(qa, res_entry, allowed_urls, files)
        if covers_number is not None and qa.body_question == covers_number:
            covers_decided = covers_decided or _reviews_options(qa, valid_srcs)
        if qa.kind == "fact" and not valid_srcs:
            open_questions.append(f"{qa.question} {_MISSING_SOURCE}")
            continue
        if qa.kind == "person":
            step_kind, open_person = _classify_person_qa(
                qa,
                skipped=q_hash in skip_hashes or raw_hash in skip_hashes,
                res_entry=res_entry,
            )
            if step_kind is PostMergeStepKind.AGENT:
                agent_step_qas.append((qa.answer, qa.question))
                continue
            if step_kind is PostMergeStepKind.PERSON:
                has_post_merge_step = True
                continue
            if not open_person:
                continue
            open_questions.append(f"{qa.question} {_A_PERSON_DECIDES}")
        verified_quote = _verified_resolve_quote(res_entry, qa.sources, files, comments)
        if verified_quote is not None and verified_quote[0] not in valid_srcs:
            valid_srcs.append(verified_quote[0])
        validated_qa.append(
            _marked(
                qa.model_copy(update={"sources": valid_srcs}),
                owner_decisions,
                verified_owner_quote=verified_quote is not None,
                rule_issue=res_entry.rule_issue if (res_entry and verified_quote is None) else None,
            )
        )
        seen_question_hashes.update((q_hash, raw_hash))

    validated_qa.extend(
        _synthesized_resolve_qas(
            resolved, seen_question_hashes, owner_decisions, allowed_urls, files, comments
        )
    )

    # Only a review of options closes the `covers` question (#8248): any other answer leaves it
    # open, and the round is a job failure.
    named = {qa.body_question for qa in proposal.key_questions} - (
        set() if covers_decided else {covers_number}
    )
    open_questions.extend(
        question for number, question in enumerate(asked, start=1) if number not in named
    )

    known = store if isinstance(store, KnownItems) else KnownItems.of(store, body)
    # A dependency that a person names in the body counts as one the proposal names: by its number
    # (#12353) or by its quoted title (#4803). The section of refine is no text of a person.
    persons_text, _ = extract_section_and_outside(body)
    persons_deps = own_blockers(body_dependencies(persons_text, service_repos=()))
    named_deps = [dep for dep in (*proposal.dependencies, *persons_deps) if dep in known.numbers]
    valid_deps = list(dict.fromkeys([*named_deps, *known.titled.numbers]))
    validated_criteria = _append_post_merge_criteria(
        proposal.acceptance_criteria,
        has_person=has_post_merge_step,
        agent_qas=agent_step_qas,
    )

    validated_proposal = proposal.model_copy(
        update={
            "acceptance_criteria": validated_criteria,
            "key_questions": validated_qa,
            "dependencies": valid_deps,
            "block_paths": _block_paths(proposal.block_paths, source, sha),
        }
    )
    return validated_proposal, open_questions


def needs_investigation(proposal: RefinementProposal, open_questions: Sequence[str]) -> bool:
    """Whether a validated proposal leaves what the investigation can settle: an open question
    that is not a person's, or a decision with no verified source (#2398)."""
    persons = sum(qa.kind == "person" for qa in proposal.key_questions)
    proposed = any(
        qa.kind == "decision" and qa.answer.endswith(_PROPOSED) for qa in proposal.key_questions
    )
    return len(open_questions) > persons or proposed


# The types of a review finding that a fact of the repository settles: the plan claims a fact that
# the tree contradicts, or builds what the tree holds (#9576). The other types of the review are
# about the form of the plan, which a call with no tool can fix.
_FACT_FINDING_TYPES: Final[tuple[DefectType, ...]] = (
    DefectType.FALSE_PREMISE,
    DefectType.IGNORES_EXISTING_CODE,
)


def judge_findings_need_facts(judge_findings: Sequence[str]) -> bool:
    """Whether `judge_findings` holds a finding of a type that the tools of the investigation
    settle: a finding line names its type in code marks (`finding_line`). The failure text of an
    earlier try names no such type, so a retry after a form or path failure stays one call (#9576)."""
    return any(f"`{kind.value}`" in line for line in judge_findings for kind in _FACT_FINDING_TYPES)


def _suspected_block(proposal: RefinementProposal) -> str | None:
    """The proposal's suspected block, or None when it names none."""
    block = (proposal.suspected_block or "").strip()
    return None if block.lower() in CONST_ROADMAP_REFINE_NO_BLOCK_TEXTS else block


def _complete(criterion: AcceptanceCriterion) -> bool:
    """Whether each part of a criterion's requirement block has text."""
    return all(part.strip() for part in criterion.model_dump().values())


def _unknown_path_errors(
    proposal: RefinementProposal,
    tracked_paths: Collection[str],
    *,
    raw_block_paths: Sequence[str] | None = None,
) -> list[str]:
    """Paths in criterion WHEN/THEN or `block_paths` absent from `tracked_paths` (#8934)."""
    tree = tracked_tree_from_files(tracked_paths)
    errors: list[str] = []
    for index, criterion in enumerate(proposal.acceptance_criteria):
        for part in ("when", "then"):
            missing = missing_paths_in_text(tree, str(getattr(criterion, part)))
            if missing:
                errors.append(
                    f"{JobCheck.ACCEPTANCE_CRITERIA.value}[{index}].{part}: {', '.join(missing)}"
                )
    bp_entries = proposal.block_paths if raw_block_paths is None else raw_block_paths
    missing_bp = missing_paths_in_entries(tree, bp_entries)
    if missing_bp:
        errors.append(f"block_paths: {', '.join(missing_bp)}")
    return errors


def _cannot_build_path_failure(
    cannot_build: CannotBuild, tracked_paths: Collection[str]
) -> JobFailure | None:
    """Fail with `unknown_path` if `cannot_build.evidence` names a path absent from `tracked_paths`."""
    missing = missing_paths_in_text(tracked_tree_from_files(tracked_paths), cannot_build.evidence)
    if not missing:
        return None
    detail = f"evidence: {', '.join(missing)}"
    return JobFailure(
        (JobCheck.UNKNOWN_PATH,),
        MESSAGES.roadmap.refine_failure_unknown_path.format(parts=detail),
    )


def _unrunnable_command_errors(
    proposal: RefinementProposal, hook_stages: HookStages | None
) -> list[str]:
    """The commands in criterion WHEN/THEN that cannot run, each with its part (#8932). The problem
    statement, and the name and the requirement of each criterion, state what the change requires,
    so a command that they name is a command to add or to reject."""
    errors: list[str] = []
    required = "\n\n".join(
        [
            proposal.problem_statement,
            *(f"{c.name}\n\n{c.requirement}" for c in proposal.acceptance_criteria),
        ]
    )
    for index, criterion in enumerate(proposal.acceptance_criteria):
        for part in ("when", "then"):
            errors.extend(
                f"{JobCheck.ACCEPTANCE_CRITERIA.value}[{index}].{part}: {line}"
                for line in unrunnable_commands(
                    str(getattr(criterion, part)), hook_stages=hook_stages, exempt_text=required
                )
            )
    return errors


def _hook_stages(source: Path, sha: str, *, files: BlobReader | None = None) -> HookStages | None:
    """The stages of the hooks of the `.pre-commit-config.yaml` at `sha`, or None when the commit
    holds no config or the config does not parse, read through `files` (#8932, #10947)."""
    config = (
        read_blob(source, sha, ".pre-commit-config.yaml")
        if files is None
        else files.read(".pre-commit-config.yaml")
    )
    if config is None:
        return None
    try:
        return precommit_hook_stages(config)
    except YAMLError:
        logger.warning("The .pre-commit-config.yaml at %s does not parse.", sha)
        return None


def form_check_details(
    proposal: RefinementProposal,
    *,
    allow_empty_criteria: bool = False,
    tracked_paths: Collection[str] | None = None,
    raw_block_paths: Sequence[str] | None = None,
    hook_stages: HookStages | None = None,
) -> tuple[str, ...]:
    """The parts of `proposal` that fail a form check (`form_checks`), named for the model and a
    person (#6327, #8934, #8932)."""
    details: list[str] = []
    if not proposal.problem_statement.strip():
        details.append(JobCheck.PROBLEM_STATEMENT.value)
    if not proposal.existing_tool.strip():
        details.append(JobCheck.EXISTING_TOOL.value)
    if proposal.fits_one_pr:
        if not proposal.acceptance_criteria:
            if not allow_empty_criteria:
                details.append(JobCheck.ACCEPTANCE_CRITERIA.value)
        else:
            for index, criterion in enumerate(proposal.acceptance_criteria):
                details.extend(
                    f"{JobCheck.ACCEPTANCE_CRITERIA.value}[{index}].{part}"
                    for part, text in criterion.model_dump().items()
                    if not str(text).strip()
                )
    if tracked_paths is not None:
        details.extend(
            _unknown_path_errors(proposal, tracked_paths, raw_block_paths=raw_block_paths)
        )
    if proposal.fits_one_pr:
        details.extend(_unrunnable_command_errors(proposal, hook_stages))
    return tuple(details)


def form_checks(
    proposal: RefinementProposal,
    *,
    allow_empty_criteria: bool = False,
    tracked_paths: Collection[str] | None = None,
    raw_block_paths: Sequence[str] | None = None,
    hook_stages: HookStages | None = None,
) -> list[JobCheck]:
    """The form checks that `proposal` fails (#3632, #8934, #8932)."""
    failed: list[JobCheck] = []
    if not proposal.problem_statement.strip():
        failed.append(JobCheck.PROBLEM_STATEMENT)
    if not proposal.existing_tool.strip():
        failed.append(JobCheck.EXISTING_TOOL)
    criteria = proposal.acceptance_criteria
    if proposal.fits_one_pr:
        if not criteria and not allow_empty_criteria:
            failed.append(JobCheck.ACCEPTANCE_CRITERIA)
        elif criteria and not all(_complete(c) for c in criteria):
            failed.append(JobCheck.ACCEPTANCE_CRITERIA)
    if tracked_paths is not None and _unknown_path_errors(
        proposal, tracked_paths, raw_block_paths=raw_block_paths
    ):
        failed.append(JobCheck.UNKNOWN_PATH)
    if proposal.fits_one_pr and _unrunnable_command_errors(proposal, hook_stages):
        failed.append(JobCheck.UNRUNNABLE_COMMAND)
    return failed


def check_ready(
    proposal: RefinementProposal,
    open_questions: Sequence[str],
    blockers: Sequence[BlockerRef],
    *,
    cycle: Sequence[int] | None,
    now: datetime | None = None,
) -> bool:
    """Deterministic check: no failed form check (`form_checks`), no open questions, fits one PR,
    no open dependency (`blockers`, #3500), no dependency cycle (`cycle`, #6449), no active
    `wait_until` deadline (#8936), and no suspected block.
    """
    if cycle is not None:
        return False
    if form_checks(proposal) or open_questions:
        return False
    if not proposal.fits_one_pr or blockers:
        return False
    at = (now or datetime.now(UTC)).astimezone(UTC)
    if proposal.wait_until is not None and proposal.wait_until.astimezone(UTC) > at:
        return False
    return _suspected_block(proposal) is None


def alternatives_gate(check: RecordedCheck | None, *, on: bool) -> bool:
    """Whether the alternatives check lets refine set an item Ready (#2951): a recorded check, or
    a repository that the check is off for."""
    return check is not None or not on


def _open_dependencies(
    open_numbers: Collection[int],
    proposal: RefinementProposal,
    item: Item,
    tree: ItemTree,
    *,
    repository_dependencies: Sequence[BlockerRef] = (),
    reads: BlockerReads | None = None,
) -> tuple[BlockerRef, ...]:
    """The open blockers among the dependencies that the validated proposal of `item` names, in
    its order. A closed issue holds nothing back (#3500), the parent tracker of the item is no
    blocker, and another tracker gives its open sub-issues (#6450). `tree` holds the sub-issue
    links of all Items. `repository_dependencies` are the references of another `service.repos`
    repository that the body names, which hold the item back while `reads` finds them open
    (#6519)."""
    return _blockers(
        item,
        (*proposal.dependencies, *repository_dependencies),
        lambda n: tree.item(n) if n in open_numbers else None,
        tree,
        reads=reads,
    )


def next_step_of(
    proposal: RefinementProposal,
    open_questions: Sequence[str],
    blockers: tuple[BlockerRef, ...],
    *,
    is_ready: bool,
    cycle: Sequence[int] | None = None,
    now: datetime | None = None,
) -> tuple[NextStep, tuple[str, ...], tuple[BlockerRef, ...]]:
    """The next step a validated proposal gives its item, with its details and the open items
    that block it, which are `blockers` (#1758): an item that a dependency leads back to waits for
    an agent to remove one edge of the cycle (`cycle`, #6449), else a ready item is Ready, else
    the open questions go to a person first, then the split, then the open dependencies, then an active
    `wait_until` date wait (#8936), then a suspected block, and last a proposal that fails a form
    check, which is a job failure that a later round tries again (#3632). A blocker of another
    repository names its issue as `owner/name#<n>` (#6519)."""
    if cycle is not None:
        return (
            NextStep.PERSON,
            (MESSAGES.roadmap.dependency_cycle.format(cycle=cycle_text(cycle)),),
            (),
        )
    if is_ready:
        return NextStep.READY, (), ()
    if open_questions:
        return NextStep.PERSON, tuple(open_questions), ()
    if not proposal.fits_one_pr:
        return NextStep.SPLIT, tuple(proposal.split_offs), ()
    if blockers:
        return NextStep.BLOCKED, tuple(ref_text(dep) for dep in blockers), blockers
    at = (now or datetime.now(UTC)).astimezone(UTC)
    if proposal.wait_until is not None and proposal.wait_until.astimezone(UTC) > at:
        return NextStep.DATE, (proposal.wait_until.astimezone(UTC).isoformat(),), ()
    block = _suspected_block(proposal)
    if block is None:
        return NextStep.RETRY, (), ()
    return NextStep.PERSON, (block,), ()


def _owner_question(evidence_url: str, question: str) -> OwnerQuestion:
    """One owner question with refine's shared options, recommendation, and evidence link."""
    texts = MESSAGES.roadmap
    return OwnerQuestion(
        marker=CONST_ROADMAP_REFINE_COMMENT_MARKER,
        question=question,
        options=tuple(
            QuestionOption(text=text, result=result)
            for text, result in texts.refine_owner_question_options.items()
        ),
        recommendation=texts.refine_owner_question_recommendation,
        evidence=(texts.refine_owner_question_evidence.format(url=evidence_url),),
    )


def owner_question_of(item: Item, step: NextStep, details: Sequence[str]) -> OwnerQuestion | None:
    """The one owner question that `step` asks for `item` (#3077), or None when the step waits on
    no person or the item asks nothing. It asks the first open question only, so one run asks one
    question and the other questions wait for a later round. The options, the recommendation and
    the evidence are the same for every item, so two items that ask one question share its hash."""
    if step is not NextStep.PERSON or not details:
        return None
    return _owner_question(item.url, details[0])


def frames_of(items: Sequence[Item]) -> dict[str, Item]:
    """The open item of `items` that holds the frame of each question hash, the oldest first: what
    the job records of the open items say, so an item that asks a question another open item asks
    links that frame instead of posting a second one (#3077). The round builds it from the open
    items it reads once, and gives the same sequence to the dependency graph (#6449)."""
    frames: dict[str, Item] = {}
    for item in sorted(items, key=lambda open_item: open_item.number):
        question_hash = item.job_record.get(OwnerQuestionRecordKey.HASH)
        if question_hash is not None:
            frames.setdefault(question_hash, item)
    return frames


def recorded_frames(store: RoadmapStore) -> dict[str, Item]:
    """The open item that holds the frame of each question hash, the oldest first, from the open
    items of `store` (#3077)."""
    return frames_of(store.open_items())


def frame_holder(
    frames: Mapping[str, Item], item: Item, question: OwnerQuestion | None
) -> Item | None:
    """The older open item that already holds the frame of `question`, or None when `item` is the
    first to ask it, so `item` posts the frame (#3077)."""
    if question is None:
        return None
    holder = frames.get(question.hash)
    return None if holder is None or holder.number == item.number else holder


@dataclass(frozen=True)
class OwnerAnswer:
    """The answer that a trusted person gave to the frame of an owner question (#3077): the text
    of the reply and the URL of the item that holds the frame, which the request of each covered
    item carries and which apply records, and the time of the reply, which ends a wait only when
    it is not older than the start of the wait (#6196)."""

    text: str
    frame: str
    at: datetime
    question: str | None = None


def _asked_question(item: Item) -> str | None:
    """The hash of the owner question that the record of `item` holds, or None."""
    return item.job_record.get(OwnerQuestionRecordKey.HASH)


def _recorded_frame(item: Item) -> int | None:
    """The item whose comment held the frame of the question that refine's last round on `item`
    asked (`RefineRecordKey.FRAME`, #6196), or None when the record holds no such number."""
    recorded = item.job_record.get(RefineRecordKey.FRAME) or ""
    return int(recorded) if recorded.isdecimal() else None


def owner_answer_of(
    store: RoadmapStore,
    item: Item,
    *,
    frames: Mapping[str, Item],
    actor: str | None = None,
    comments_on: Callable[[int], list[IssueComment]] | None = None,
) -> OwnerAnswer | None:
    """The answer that a trusted person gave to the frame of the question that `item` asks, or None
    while the question is open (#3077).

    The frame is on the oldest open item that asks the question, so `item` may hold only a link to
    it, and the answer is read from the item that holds the frame. A reply of a stranger, of a bot
    or of `actor`, the account that the job acts as, is no answer (`trust.is_person_comment`), so
    such a reply resumes nothing. None also when the record holds no question, and when no open
    item holds the frame."""
    read = comments_on or (lambda number: trusted_replies(store.comments_on(number)))
    question_hash = _asked_question(item)
    if question_hash is not None:
        holder = frames.get(question_hash)
        if holder is not None:
            reply = question_answer_of(read(holder.number), question_hash, actor=actor)
            if reply is not None:
                return OwnerAnswer(text=reply.body, frame=holder.url, at=as_utc(reply.created_at))
    resolved_frame = resolve_owner_frame_reply(
        store,
        item,
        frames=frames,
        actor=actor,
        comments_on=read,
    )
    if resolved_frame is None:
        return None
    q_text, ans_text, reply_at, frame_url, _ = resolved_frame
    return OwnerAnswer(text=ans_text, frame=frame_url, at=reply_at, question=q_text)


def _person_comments(comments: Sequence[IssueComment], actor: str | None) -> list[IssueComment]:
    """The comments that a person with write access made, as `trust.is_person_comment` tells them
    apart from those of a bot and of the account that the job acts as."""
    return [comment for comment in comments if is_person_comment(comment, actor)]


@dataclass(frozen=True)
class _Questions:
    """The open owner questions of one round (#3077): the store that reads the frame of each
    question hash, the open item that holds it, and the actor of the run, whose own comments
    answer no question."""

    store: RoadmapStore
    frames: Mapping[str, Item] = field(default_factory=dict)
    actor: str | None = None

    def answer(
        self, item: Item, comments_on: Callable[[int], list[IssueComment]]
    ) -> OwnerAnswer | None:
        """The answer that a trusted person gave to the frame of the question that `item` asks, or
        None while the question is open."""
        return owner_answer_of(
            self.store, item, frames=self.frames, actor=self.actor, comments_on=comments_on
        )


def _owner_answer_request(item: Item, answer: OwnerAnswer | None) -> dict[str, str] | None:
    """The answer that resumed `item`, with the question it answers and the reference of the frame,
    or None while the question is open (#3077)."""
    if answer is None:
        return None
    return {
        "question": answer.question or item.job_record.get(OwnerQuestionRecordKey.TEXT) or "",
        "answer": answer.text,
        "frame": answer.frame,
    }


def _recorded_answer(r: RefinedItem) -> str | None:
    """The answer that apply records for `r`: none when the round asks a new question, which the old
    answer does not answer, else the answer that resumed the item (#3077)."""
    if r.owner_question is not None or r.owner_answer is None:
        return None
    return r.owner_answer.text


def _frame_comments(
    store: RoadmapStore, number: int, comments: list[IssueComment], asked: int
) -> list[IssueComment]:
    """The comments of issue `asked`, with those of `number` given, which the round read already:
    the answer of a frame on another item reads one thread more (#3077)."""
    return comments if asked == number else trusted_replies(store.comments_on(asked))


# The headings of the parts of refine's section that hold a next step (#6196).
_PART_OPEN_QUESTIONS: Final[str] = "Open questions"
_PART_FIT: Final[str] = "Fit"
_PART_SUSPECTED_BLOCK: Final[str] = "Suspected block"
_PART_DEPENDENCIES: Final[str] = "Dependencies"
_PART_WATCHED_FILES: Final[str] = "Watched files"
_PART_MOVED: Final[str] = "Moved to new items"


def section_parts(
    step: NextStep,
    open_questions: Sequence[str],
    *,
    block_paths: Sequence[str] = (),
    moved: bool = False,
) -> tuple[str, ...]:
    """The headings of the parts of refine's section that hold the next step `step`, which the
    comment of the round names (#6196): the open questions of a wait on a person, else its
    suspected block; the split; the dependencies; then the watched files of a block. A Ready item
    names the new items of its deferred parts when it has some (`moved`)."""
    match step:
        case NextStep.PERSON:
            parts: tuple[str, ...] = (
                _PART_OPEN_QUESTIONS if open_questions else _PART_SUSPECTED_BLOCK,
            )
        case NextStep.SPLIT:
            parts = (_PART_FIT,)
        case NextStep.BLOCKED:
            parts = (_PART_DEPENDENCIES,)
        case NextStep.DATE:
            parts = (_PART_SUSPECTED_BLOCK,)
        case NextStep.READY:
            return (_PART_MOVED,) if moved else ()
        case _:
            return ()
    return (*parts, _PART_WATCHED_FILES) if block_paths else parts


def _section_place(parts: Sequence[str]) -> str:
    """The sentence that names `parts` of refine's section, or the whole section for none."""
    texts = MESSAGES.roadmap
    if not parts:
        return texts.refine_section_place_whole
    *head, last = parts
    named = (
        texts.refine_section_parts.format(
            parts=texts.refine_section_parts_separator.join(head), last=last
        )
        if head
        else last
    )
    return texts.refine_section_place.format(parts=named)


def _frame_place(parts: Sequence[str]) -> str:
    """The sentence of the frame that names `parts` of refine's section: the first of them holds
    the question, and of the open questions the frame asks the first one alone
    (`owner_question_of`), so it names that point of the part."""
    if parts and parts[0] == _PART_OPEN_QUESTIONS:
        first = MESSAGES.roadmap.refine_frame_part.format(part=parts[0])
        return _section_place((first, *parts[1:]))
    return _section_place(parts)


def step_comment(
    item: Item,
    step: NextStep,
    details: Sequence[str],
    *,
    parts: Sequence[str] = (),
    holder: Item | None = None,
) -> str:
    """The one comment that tells a person the item's next step, carrying refine's marker: one
    event line that names the step and `parts`, the parts of refine's section that hold it. The
    section holds the result, the labels the Status and `checked-at` the commit, so the comment
    repeats none of them (#1758, #6196).

    A wait on a person is one owner-question frame for the first open question, which names the
    place of that question in `parts` in place of the question text (`_frame_place`), and which
    `holder` links when an older open item already asks it (#3077)."""
    texts = MESSAGES.roadmap
    question = owner_question_of(item, step, details)
    if question is not None:
        if holder is None:
            return question.render(asked=_frame_place(parts))
        return question.link_comment(frame_item=holder.number, frame_url=holder.url)
    step_text = texts.refine_event_steps[step.value]
    if step is NextStep.DATE and details:
        step_text = step_text.format(until=details[0])
    elif step is NextStep.EDIT and details:
        step_text = f"{step_text} {details[0]}"
    return texts.refine_event_comment.format(
        marker=CONST_ROADMAP_REFINE_COMMENT_MARKER,
        step=step_text,
        place=_section_place(parts),
    )


# ── Rendering & Sanitization ──────────────────────────────────────────────────

_IMAGE_RE = re.compile(r"!\[.*?\](?:\(.*?\)|\[.*?\])")
# The `<` that opens an HTML tag, open or close. A letter or a slash comes after it. An even number
# of backslashes, or none, comes before it: an odd number escapes the `<`.
_HTML_TAG_OPENER_RE = re.compile(r"(?<!\\)(?:\\\\)*(<)(?=[a-zA-Z/])")
# The `<` that opens an HTML comment, declaration, CDATA section or processing instruction:
# GitHub hides the text after an unclosed one, and `<!--` can forge a marker or a record block.
_RAW_HTML_OPENER_RE = re.compile(r"<(?=[!?])")
# The most passes that the step for tags makes in code, before it escapes each tag.
_TAG_PASSES: Final = 3
# The URL holds no backtick or space, so the code span that replaces the link closes on its own
# backticks.
_MARKDOWN_LINK_RE = re.compile(r"\[([^\]]+)\]\((https?://[^\s)`]+)\)")
# The text that GitHub links, mentions or cross-references by itself, the leftmost first: a URL
# with a scheme that its autolinks take, in any case; a `www.` link, wherever it starts, as in
# a table cell or after `>`; a handle; and an `owner/repo#N` reference, also in emphasis or
# after a slash, `.` or a handle, with the letters, digits, `.`, `-`, `/`, `#` and `:` after it,
# which can hold a second reference or a URL. A URL and a `www.` link end before a backtick, a
# `|`, a bracket, a parenthesis or a backslash, so neither runs into a code span or the next
# table cell, nor takes in what opens a link or escapes a backtick. An owner holds letters, digits
# and `-`, as an account name does, and starts after none of them, and no quantifier gives back
# what it took, so the search takes time in proportion to the text.
_LIVE_TEXT_RE = re.compile(
    r"(?:https?|ftp)://[^\s()\[\]`|\\]++"
    r"|www\.[^\s()\[\]`|\\]++"
    r"|@[a-zA-Z0-9_\-]++"
    r"|(?<![a-zA-Z0-9\-])[a-zA-Z0-9\-]++/[\w.\-]++#\d[a-zA-Z0-9.\-/#:]*+",
    re.IGNORECASE,
)
_TRAILING_PUNCTUATION: Final[str] = ".,;:!?"
_BACKTICK_RUN_RE = re.compile(r"`+")
# A backtick before the next space, which an autolink at that place would take in.
_BACKTICK_BEFORE_SPACE_RE = re.compile(r"\S*`")
# GitHub's Markdown is CommonMark, with tables, which split a row into cells before code spans.
_GITHUB_MARKDOWN: Final = MarkdownIt("commonmark").enable("table")
# The block tokens that GitHub shows as code, in which it links, mentions and references nothing.
_CODE_BLOCKS: Final = frozenset({"code_block", "fence"})


@dataclass(frozen=True)
class _Code:
    """What a text shows as code: the text of its code spans and the text of its code blocks,
    with the info strings of its fenced code blocks; and whether it shows a backtick as text."""

    spans: str
    blocks: str
    stray_backtick: bool


def _shown_code(text: str) -> _Code:
    """The code that `text` shows, as markdown-it parses it."""
    spans: list[str] = []
    blocks: list[str] = []
    stray = False
    for block in _GITHUB_MARKDOWN.parse(text):
        if block.type in _CODE_BLOCKS:
            blocks += (block.content, block.info)
        for token in block.children or ():
            if token.type == "code_inline":
                spans.append(token.content)
            stray = stray or (token.type == "text" and "`" in token.content)
    return _Code("\n".join(spans), "\n".join(blocks), stray)


def _replace_outside_code(
    text: str,
    pattern: re.Pattern[str],
    group: int,
    replace: Callable[[re.Match[str]], str],
    *,
    spans_are_code: bool,
) -> str:
    """`text` with `replace` applied to each match of `pattern` whose `group` starts outside
    code; a match in a code block, and in a code span when `spans_are_code`, stays as it is
    (#2525).

    A character that `text` does not hold, from U+E000 on, marks the start of each match, and the
    marks that the Markdown parser then shows as code give the matches in code. Such a character
    is no space, backslash, backtick or block mark, so the marks change no code. A space goes
    between a replacement and a backtick next to it, or a backslash before it, so that a backtick
    run of the replacement joins no other run and is not escaped.
    """
    matches = list(pattern.finditer(text))
    if not matches:
        return text
    held = set(text)
    absent = (chr(code) for code in itertools.count(0xE000) if chr(code) not in held)
    marks = list(itertools.islice(absent, len(matches)))
    pieces: list[str] = []
    end = 0
    for mark, match in zip(marks, matches, strict=True):
        pieces += (text[end : match.start(group)], mark)
        end = match.start(group)
    code = _shown_code("".join(pieces) + text[end:])
    in_code = set(code.blocks + code.spans if spans_are_code else code.blocks)
    out: list[str] = []
    end = 0
    for mark, match in zip(marks, matches, strict=True):
        replacement = match[0] if mark in in_code else replace(match)
        if replacement != match[0]:
            out += (text[end : match.start()], replacement)
            end = match.end()
    out.append(text[end:])
    return _spaced(out)


def _spaced(pieces: Sequence[str]) -> str:
    """`pieces` joined, with a space between a backtick or a backslash and a backtick after it."""
    joined: list[str] = []
    last = ""
    for piece in filter(None, pieces):
        if last in ("`", "\\") and piece.startswith("`"):
            joined.append(" ")
        joined.append(piece)
        last = piece[-1]
    return "".join(joined)


def _neutralized(match: re.Match[str], allowed_urls: set[str], fence: Callable[[], str]) -> str:
    """The link, handle or reference that `match` holds, in a code span between two of the next
    `fence`, with its trailing punctuation kept outside.

    A link that `allowed_urls` holds stays a link, unless a backtick comes before the next
    space: GitHub's autolink runs to that space and would take the backtick that opens a code
    span.
    """
    raw = match[0]
    link = raw.rstrip(_TRAILING_PUNCTUATION)
    if _url_allowed(link, allowed_urls) and not _BACKTICK_BEFORE_SPACE_RE.match(
        match.string, match.end()
    ):
        return raw
    ticks = fence()
    return f"{ticks}{link}{ticks}{raw[len(link) :]}"


def _shows_stray_backtick(text: str) -> bool:
    """Whether `text` shows a backtick as text."""
    return "`" in text and _shown_code(text).stray_backtick


def _escape_tag_opener(match: re.Match[str]) -> str:
    """The match of `_HTML_TAG_OPENER_RE` with its `<` as an entity: the backslashes stay."""
    return f"{match[0][:-1]}&lt;"


def _escaped_tags(text: str) -> str:
    """`text` with the `<` of each tag outside code as an entity.

    An escaped tag can hold a backtick that opens a code span, and the span then takes in or
    leaves out a tag after it. So the step repeats while the text changes, up to `_TAG_PASSES`
    times. A text that still changes after that is not one that a person wrote, and its time
    would grow with the square of its length. So its tags become entities also in code, in one
    more step that takes time in proportion to the text.
    """
    for _ in range(_TAG_PASSES):
        if not _HTML_TAG_OPENER_RE.search(text):
            return text
        escaped = _replace_outside_code(
            text,
            _HTML_TAG_OPENER_RE,
            1,
            _escape_tag_opener,
            spans_are_code=not _shows_stray_backtick(text),
        )
        if escaped == text:
            return text
        text = escaped
    return _HTML_TAG_OPENER_RE.sub(_escape_tag_opener, text)


def _without_raw_html(text: str, *, escape_tags: bool) -> str:
    """`text` with the `<` of each comment opener as an entity, and that of each tag outside code
    too when `escape_tags`."""
    opened = _RAW_HTML_OPENER_RE.sub("&lt;", text)
    return _escaped_tags(opened) if escape_tags else opened


def sanitize_text(text: str, allowed_urls: set[str], *, escape_tags: bool = True) -> str:
    """Strips images, turns the `<` of a comment opener and of a tag outside code into an entity,
    and wraps handles, unallowed URLs and `www.` links, and cross-repository references in code
    spans.

    The `<` of a comment opener becomes an entity after the images go, and also in code, since the
    record block and the markers are found in the raw text. The `<` of a tag becomes one outside
    code only. A tag in code is text that GitHub shows, with its words (#3504). A `<` that an odd
    number of backslashes escapes stays as it is. A tag loses its `<` and nothing else, so no text
    around a tag builds an opener. The rewrite of a link drops characters, so the look for tags and
    openers runs again after it (#2478).

    A link, handle or reference in code stays as it is. An added code span takes one backtick more
    than the longest run in the text. So it closes on its own backticks and on no backtick of the
    model's (#2525).

    A backtick that the text shows as text makes GitHub's parser, cmark, take a later code span of
    a length it has already closed as text. It also makes markdown-it miss a code span after an
    unclosed `[`. In such a text no span is code for a tag, each added code span takes a length of
    its own, and a link, handle or reference in a code span is wrapped too (#2525).

    `escape_tags` is false for a title. A title is plain text, so each tag stays as it is
    (`safe_title`). The comment opener still becomes an entity.
    """
    # 1. Remove end markers inside text
    t = text.replace(CONST_ROADMAP_REFINE_END_MARKER, "[end-marker]")
    # 2. Remove images
    t = _IMAGE_RE.sub("", t)
    # 3. Neutralize comment, declaration and processing instruction openers, and tags outside code
    t = _without_raw_html(t, escape_tags=escape_tags)
    shortest = max(map(len, _BACKTICK_RUN_RE.findall(t)), default=0) + 1
    stray = _shows_stray_backtick(t)
    lengths = itertools.count(shortest) if stray else itertools.repeat(shortest)

    def _fence() -> str:
        return "`" * next(lengths)

    # 4. Process markdown links outside code
    def _link_sub(m: re.Match[str]) -> str:
        label, url = m.group(1), m.group(2)
        if _url_allowed(url, allowed_urls):
            return f"[{label}]({url})"
        ticks = _fence()
        return f"{label} ({ticks}{url}{ticks})"

    t = _replace_outside_code(t, _MARKDOWN_LINK_RE, 2, _link_sub, spans_are_code=not stray)
    # 4b. The rewrite of a link drops the `[` and the `](` of a label, so the text around the label
    # can build a tag or an opener that step 3 did not find
    t = _without_raw_html(t, escape_tags=escape_tags)

    # 5. Wrap handles, unallowed URLs and `www.` links, and references outside code
    return _replace_outside_code(
        t,
        _LIVE_TEXT_RE,
        0,
        lambda match: _neutralized(match, allowed_urls, _fence),
        spans_are_code=not stray,
    )


def _option_lines(qa: QuestionAnswer) -> list[str]:
    """The options a decision compared, the chosen one and each rejected one with its reason."""
    return [
        f"  - {'Chosen' if option.chosen else 'Rejected'}: "
        f"{option.option.strip().rstrip('.')}. {option.reason.strip()}"
        for option in qa.options
    ]


def _requirement_block(criterion: AcceptanceCriterion) -> list[str]:
    """A criterion as an OpenSpec requirement block with its one scenario (#1849)."""
    return [
        "",
        f"### Requirement: {criterion.name.strip()}",
        criterion.requirement.strip(),
        "",
        f"#### Scenario: {criterion.scenario.strip()}",
        f"- **WHEN** {criterion.when.strip()}",
        f"- **THEN** {criterion.then.strip()}",
    ]


@dataclass(frozen=True)
class _DeferredRef:
    """One filed deferred-part issue: `repo` is empty for the item repository, else `<owner>/<name>`."""

    number: int
    repo: str = ""

    def token(self) -> str:
        return f"{self.repo}#{self.number}" if self.repo else str(self.number)

    def moved_label(self) -> str:
        return f"{self.repo}#{self.number}" if self.repo else f"#{self.number}"


def _moved_part(refs: Sequence[_DeferredRef | int]) -> str:
    """The last part of refine's section: the new issues of the deferred parts (#2423, #6196, #8458),
    or nothing when the item has none."""
    if not refs:
        return ""
    labels = [ref.moved_label() if isinstance(ref, _DeferredRef) else f"#{ref}" for ref in refs]
    return f"\n\n### {_PART_MOVED}\n" + ", ".join(labels)


def _cycle_line(cycle: Sequence[int] | None) -> list[str]:
    """The line of refine's section that names the dependency cycle that holds the item back, or
    nothing when no dependency leads back to it (#6449)."""
    if cycle is None:
        return []
    return [MESSAGES.roadmap.dependency_cycle.format(cycle=cycle_text(cycle))]


def _owner_decisions_lines(owner_decisions: Sequence[tuple[str, str]]) -> list[str]:
    if not owner_decisions:
        return []
    return [
        "",
        "### Owner decisions",
        *(
            f"- {quote_text.strip()} [sources: {src_ref}]"
            for quote_text, src_ref in owner_decisions
        ),
    ]


def render_proposal_section(
    proposal: RefinementProposal,
    open_questions: list[str],
    sha: str,
    allowed_urls: set[str],
    *,
    block_paths: Sequence[str] = (),
    deferred: Sequence[_DeferredRef | int] = (),
    cycle: Sequence[int] | None = None,
    owner_decisions: Sequence[tuple[str, str]] = (),
    repository_dependencies: Sequence[BlockerRef] = (),
) -> str:
    """Builds the sanitized plain text markdown section between markers.

    The markers and the `checked-at` comment go around the text after it is sanitized, so
    `sanitize_text` neutralises an end marker or a comment opener in the model's text but never
    the section's own (#1470, #2478). The section holds the whole result of the round (#6196):
    after the design, the open questions, Fit, the suspected block and the dependencies come the
    files whose change ends a wait (`block_paths`, sorted, so their order changes no section), and
    last the new issues of the deferred parts (`deferred`). A dependency cycle (`cycle`) is the
    cause of the wait, so it goes under the suspected block (#6449). `repository_dependencies` are
    the references of another `service.repos` repository that the body names, which the
    Dependencies part writes after the numbers of the proposal (#6519). A code fence or an HTML
    block that the model's text leaves open gets its close before the end marker, so the end marker
    stays an HTML block of its own and the next round finds the section (#6627).
    """
    lines: list[str] = [
        "## Proposed design",
        "",
        "### Problem statement",
        proposal.problem_statement.strip(),
        "",
        "### Acceptance criteria",
    ]
    for criterion in proposal.acceptance_criteria:
        lines.extend(_requirement_block(criterion))

    lines.append("")
    lines.append("### Existing Tool Considered")
    lines.append(proposal.existing_tool.strip())

    lines.append("")
    lines.append("### Key questions")
    if proposal.key_questions:
        for qa in proposal.key_questions:
            src_str = f" [sources: {', '.join(qa.sources)}]" if qa.sources else ""
            lines.append(f"- **{qa.question.strip()}**: {qa.answer.strip()}{src_str}")
            lines.extend(_option_lines(qa))
    else:
        lines.append("None.")

    if open_questions:
        lines.append("")
        lines.append(f"### {_PART_OPEN_QUESTIONS}")
        for oq in open_questions:
            lines.append(f"- {oq.strip()}")

    lines.append("")
    lines.append(f"### {_PART_FIT}")
    if proposal.fits_one_pr:
        lines.append("Fits in one pull request.")
    else:
        lines.append(f"Needs splitting into {len(proposal.split_offs)} items:")
        for idx, so in enumerate(proposal.split_offs, start=1):
            lines.append(f"{idx}. {so.strip()}")

    lines.append("")
    lines.append(f"### {_PART_SUSPECTED_BLOCK}")
    lines.append(proposal.suspected_block.strip() if proposal.suspected_block else "None.")
    lines.extend(_cycle_line(cycle))

    lines.append("")
    lines.append(f"### {_PART_DEPENDENCIES}")
    dependencies = [*proposal.dependencies, *repository_dependencies]
    if dependencies:
        lines.append(refs_text(dependencies))
    else:
        lines.append("None.")

    if block_paths:
        lines.append("")
        lines.append(f"### {_PART_WATCHED_FILES}")
        lines.append(MESSAGES.roadmap.refine_block_paths)
        lines.extend(f"- `{path}`" for path in sorted(set(block_paths)))

    lines.extend(_owner_decisions_lines(owner_decisions))

    section = close_open_block(sanitize_text("\n".join(lines), allowed_urls))
    return (
        f"{CONST_ROADMAP_REFINE_START_MARKER}\n<!-- checked-at: sha={sha} -->\n{section}"
        f"{_moved_part(deferred)}\n{CONST_ROADMAP_REFINE_END_MARKER}"
    )


def _with_moved(
    body: str,
    before: Sequence[_DeferredRef | int],
    after: Sequence[_DeferredRef | int],
) -> str:
    """`body`, which ends with the section that `render_proposal_section` built with `before`, the
    new items of the deferred parts, with `after` in their place (#6196)."""
    end = f"\n{CONST_ROADMAP_REFINE_END_MARKER}"
    return body.removesuffix(f"{_moved_part(before)}{end}") + f"{_moved_part(after)}{end}"


# The checked-at line of refine's section: the commit of the round, which is no part of its result.
_CHECKED_AT_RE: Final = re.compile(r"<!-- checked-at: sha=[0-9a-f]* -->")


def _result_text(body: str) -> str | None:
    """Refine's section of `body` without its `checked-at` line: the result of the round that wrote
    it, which a new commit alone does not change (#6196). None when the body holds no section."""
    _, inside = extract_section_and_outside(body)
    return None if inside is None else _CHECKED_AT_RE.sub("", inside, count=1).strip()


# ── Selection ─────────────────────────────────────────────────────────────────

_PRIORITY_ORDER: Final[dict[str | None, int]] = {
    CONST_ROADMAP_CRITICAL_PRIORITY: 0,
    CONST_ROADMAP_P0_PRIORITY: 1,
    CONST_ROADMAP_P1_PRIORITY: 2,
    CONST_ROADMAP_P2_PRIORITY: 3,
    CONST_ROADMAP_P3_PRIORITY: 4,
}


# The backlog's items at this rank or higher (P0 and P1) also give their unrefined Ready items,
# as each open milestone does.
_BACKLOG_FIRST_RANK: Final[int] = _PRIORITY_ORDER[CONST_ROADMAP_P1_PRIORITY]


def priority_rank(priority: str | None) -> int:
    """The rank of `priority`, 0 for a critical item to 4 for P3, and 5 for an item with none."""
    return _PRIORITY_ORDER.get(priority, 5)


def _select_single_candidate(
    store: RoadmapStore, item_number: int
) -> tuple[list[Item], list[WaitingItem]]:
    """The item `--item` names: refined whenever it is open, New or Ready, free of another owner
    (`owner/agent` or `owner/human`), not a tracker, and of a listed title type (#1758, #4508,
    #8961). A person who wants refine on a claimed item releases the claim first."""
    item = store.item(item_number)
    if item is None:
        return [], []
    texts = MESSAGES.roadmap
    if item.state is GitHubState.CLOSED:
        return [], [WaitingItem(item, NextStep.NONE, (texts.refine_held_closed,))]
    if item.status in CONST_ROADMAP_REFINE_HELD_STATUSES:
        held = texts.refine_held_status.format(status=item.status)
        return [], [WaitingItem(item, NextStep.NONE, (held,))]
    if (owner := claimed_by(item)) is not None:
        return [], [
            WaitingItem(item, NextStep.NONE, (texts.item_left_claimed.format(owner=owner),))
        ]
    if item.is_tracker:
        return [], [WaitingItem(item, NextStep.NONE, (texts.refine_left_tracker,))]
    if item.is_task:
        return [], [WaitingItem(item, NextStep.NONE, (texts.refine_left_task,))]
    title_wait = _title_wait(item)
    return ([], [title_wait]) if title_wait is not None else ([item], [])


def _recorded_step(item: Item) -> NextStep | None:
    """The next step the item's last refine round recorded, or None when it recorded none."""
    recorded = item.job_record.get(RefineRecordKey.NEXT_STEP)
    try:
        return NextStep(recorded) if recorded else None
    except ValueError:
        return None


def recorded_blockers(
    item: Item, *, service_repos: Collection[str] | None = None
) -> list[BlockerRef]:
    """The open items the item's last refine round found blocking it (#1758).

    A blocker of this repository is the bare number that the record holds, and a blocker of
    another repository is the `owner/name#<n>` text of the record, kept only when `service_repos`
    names its repository (#6519).
    """
    recorded = item.job_record.get(RefineRecordKey.BLOCKED_BY) or ""
    refs: list[BlockerRef] = []
    for part in recorded.split(","):
        name = part.strip()
        if name.isdecimal():
            refs.append(int(name))
            continue
        parsed = _parse_issue_ref(name)
        if parsed is None:
            continue
        repo, number = parsed
        refs.append(number if repo is None else f"{repo}#{number}")
    return _managed(refs, service_repos)


def _recorded_block_paths(item: Item) -> list[str]:
    """The paths whose code the item's last refine round found causing its block (#2005)."""
    recorded = item.job_record.get(RefineRecordKey.BLOCK_PATHS) or ""
    return [path for path in recorded.split(",") if path.strip()]


def replies_after_marker(
    comments: Sequence[IssueComment], marker: str
) -> list[IssueComment] | None:
    """The comments after the last comment that holds `marker`, oldest first, or None when no
    comment holds it. A job marks its own comments, so what follows is a person's reply."""
    marked = [index for index, comment in enumerate(comments) if marker in comment.body]
    return list(comments[marked[-1] + 1 :]) if marked else None


def replies_since_refine(comments: Sequence[IssueComment]) -> list[IssueComment] | None:
    """The comments after refine's last comment, oldest first, or None when refine left none. A
    comment of another roadmap job (#2650) is no reply of a person, so it is left out."""
    replies = replies_after_marker(comments, CONST_ROADMAP_REFINE_COMMENT_MARKER)
    return None if replies is None else _without_other_jobs_comments(replies)


def comments_without_jobs(comments: Sequence[IssueComment]) -> list[IssueComment]:
    """The comments that no roadmap job wrote, oldest first (#2650, #4960)."""
    return [c for c in comments if not is_registered_job_comment(c.body)]


def _without_other_jobs_comments(comments: Sequence[IssueComment]) -> list[IssueComment]:
    """The comments that no roadmap job but refine wrote: those of persons and of refine."""
    return [
        c
        for c in comments
        if (spec := classify_comment_job(c.body)) is None or spec.job is CommentJob.REFINE
    ]


def changed_since(store: RoadmapStore, paths: Sequence[str], since: datetime) -> bool:
    """Whether a commit on the default branch changed one of `paths` at or after `since`."""
    for path in paths:
        changed = store.path_changed_at(path)
        if changed is not None and changed >= since:
            return True
    return False


def _cited_code_changed(store: RoadmapStore, item: Item, since: datetime) -> bool:
    """Whether a commit on the default branch changed a path the item's block cites at or after
    `since`, the start of the wait (`_wait_start`, #2005)."""
    return changed_since(store, _recorded_block_paths(item), since)


def _tree_holds(path: str, tracked_paths: Collection[str] | None) -> bool:
    """Whether `tracked_paths`, the files that the commit of the round tracks, holds `path` as a
    file or as a directory that holds a tracked file. A call with no set holds every path
    (#6444)."""
    if tracked_paths is None:
        return True
    under = f"{path.rstrip('/')}/"
    return path in tracked_paths or any(held.startswith(under) for held in tracked_paths)


def text_paths(text: str, *, tracked_paths: Collection[str] | None = None) -> list[str]:
    """The repository paths that `text` names, each once, without its line, the first
    `CONST_ROADMAP_REFINE_MAX_WAIT_CHECKS` of them that `tracked_paths` holds: a decimal, a
    version, a dotted setting or a domain uses the characters of a file name, so only the tree
    tells them apart (#6444). A call with no set keeps every candidate."""
    paths: list[str] = []
    for match in _CITED_PATH_RE.finditer(text):
        path, _, _ = _path_match_parts(match)
        if (
            ".." not in path
            and not path.startswith("/")
            and path not in paths
            and _tree_holds(path, tracked_paths)
        ):
            paths.append(path)
    return paths[:CONST_ROADMAP_REFINE_MAX_WAIT_CHECKS]


_GITHUB_OBJECT_URL_RE: Final[re.Pattern[str]] = re.compile(
    r"https://github\.com/([A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+)/(?:pull|issues|discussions)/(\d+)\b"
)
_QUALIFIED_ISSUE_REF_RE: Final[re.Pattern[str]] = re.compile(
    r"(?<![A-Za-z0-9_./-])([A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+)#(\d+)\b"
)
_ITEM_URL_REPO_RE: Final[re.Pattern[str]] = re.compile(
    r"^https://github\.com/([A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+)/"
)


def _repo_from_item(item: Item, repo: str | None = None) -> str | None:
    """The `owner/name` repository of `item`, from `repo` or `item.url`."""
    if repo is not None:
        return repo
    match = _ITEM_URL_REPO_RE.match(item.url)
    return match.group(1) if match else None


def _allowed_wait_repos(service_repos: Collection[str] | None = None) -> dict[str, str]:
    """Map case-folded repository names in `service.repos` to their configured casing (#8448)."""
    configured = load_settings().service.repos if service_repos is None else service_repos
    return {entry.casefold(): entry for entry in configured}


def _wait_issue_refs(
    text: str,
    own: int,
    *,
    repo: str | None = None,
    service_repos: Collection[str] | None = None,
) -> list[str]:
    """The issues that `text` names, each once and not `own`, up to
    `CONST_ROADMAP_REFINE_MAX_WAIT_CHECKS` across own and `service.repos` repositories (#6198,
    #7379, #8448). Bare numbers matching a cross-repository link and references outside
    `service.repos` are ignored."""
    own_repo = repo.casefold() if repo is not None else None
    allowed = _allowed_wait_repos(service_repos)
    cross_links = {
        int(match.group(2))
        for match in _GITHUB_OBJECT_URL_RE.finditer(text)
        if own_repo is None or match.group(1).casefold() != own_repo
    }
    hits: list[tuple[int, str | None, int]] = [
        (match.start(), None, int(match.group(1)))
        for match in ISSUE_REF_RE.finditer(text)
        if int(match.group(1)) not in cross_links
    ]
    for match in _QUALIFIED_ISSUE_REF_RE.finditer(text):
        ref_key = match.group(1).casefold()
        number = int(match.group(2))
        if own_repo is not None and ref_key == own_repo:
            hits.append((match.start(), None, number))
        elif (canonical := allowed.get(ref_key)) is not None:
            hits.append((match.start(), canonical, number))
    hits.sort(key=lambda item: item[0])
    seen: set[tuple[str | None, int]] = set()
    ordered: list[str] = []
    for _, target_repo, number in hits:
        key = (None if target_repo is None else target_repo.casefold(), number)
        if (target_repo is None and number == own) or key in seen:
            continue
        seen.add(key)
        ordered.append(f"#{number}" if target_repo is None else f"{target_repo}#{number}")
        if len(ordered) >= CONST_ROADMAP_REFINE_MAX_WAIT_CHECKS:
            break
    return ordered


def _text_issues(text: str, own: int, *, repo: str | None = None) -> list[int]:
    """Own-repository issue numbers named by `text` (#6198, #7379)."""
    return [
        parsed[1]
        for ref in _wait_issue_refs(text, own, repo=repo, service_repos=())
        if (parsed := _parse_issue_ref(ref)) is not None and parsed[0] is None
    ]


# A code scanning alert reference in text: code-scanning/(alerts/)?123 or alert 123.
_CODE_SCANNING_ALERT_RE: Final[re.Pattern[str]] = re.compile(
    r"code-scanning/(?:alerts/)?(\d+)|(?:\balert\s+#?(\d+)\b)",
    re.IGNORECASE,
)


def alert_number_of(text: str) -> int | None:
    """The number of the first code scanning alert that `text` names, or None."""
    match = _CODE_SCANNING_ALERT_RE.search(text)
    if match is None:
        return None
    num_str = match.group(1) or match.group(2)
    return int(num_str) if num_str else None


def _closed_since(store: RoadmapStore, number: int, since: datetime) -> bool:
    """Whether issue `number` closed at or after `since`. The timeline is read only for an issue
    that is closed and changed since then."""
    found = store.item(number)
    if found is None or found.state is not GitHubState.CLOSED:
        return False
    if found.updated_at is not None and found.updated_at < since:
        return False
    return any(c.kind is ChangeKind.CLOSED and c.at >= since for c in store.closures(number))


# The parts of refine's section that name the cause of a wait on a person (#3483, #6196).
_WAIT_PARTS: Final = frozenset(
    part.casefold() for part in (_PART_OPEN_QUESTIONS, _PART_SUSPECTED_BLOCK, _PART_WATCHED_FILES)
)


def _wait_parts(body: str) -> str:
    """The text of the parts of refine's section of `body` that name the cause of a wait: the
    open questions, the suspected block and the watched files (#6196)."""
    _, section = extract_section_and_outside(body)
    return "" if section is None else section_text(section, _WAIT_PARTS)


def _wait_text(body: str, comments: Sequence[IssueComment]) -> str:
    """The text that the refine rounds read for the wait they left (#6196): the parts of refine's
    section of `body` that name its cause, and the comments of persons since refine's comment
    before its last one, which the rounds read as replies, also those that a round with no comment
    read. Refine's own comments name no cause, and the comments of other jobs are left out."""
    marked = [i for i, c in enumerate(comments) if CONST_ROADMAP_REFINE_COMMENT_MARKER in c.body]
    start = marked[-2] + 1 if len(marked) > 1 else 0
    replies = comments_without_jobs(comments[start:])
    return "\n".join([_wait_parts(body), *(comment.body for comment in replies)])


_RECORDED_ISSUE_REF_RE: Final[re.Pattern[str]] = re.compile(
    r"^(?:([A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+))?#(\d+)$"
)


def _parse_issue_ref(name: str) -> tuple[str | None, int] | None:
    """Parse a recorded wait issue reference (`#12` or `owner/name#12`), or None for a path."""
    match = _RECORDED_ISSUE_REF_RE.match(name)
    return (match.group(1), int(match.group(2))) if match else None


def _wait_refs(
    text: str,
    own: int,
    *,
    repo: str | None = None,
    tracked_paths: Collection[str] | None = None,
    service_repos: Collection[str] | None = None,
) -> str:
    """The issues and then the paths that `text`, the wait text of issue `own`, names, comma
    separated as the job record holds them: `#12,owner/other#7,src/a.py`. A path that
    `tracked_paths` does not hold is no path (#6444)."""
    issues = _wait_issue_refs(text, own, repo=repo, service_repos=service_repos)
    return ",".join([*issues, *text_paths(text, tracked_paths=tracked_paths)])


def _named_cause_ended(
    store: RoadmapStore,
    refs: str,
    since: datetime,
    tracked_paths: Collection[str] | None = None,
    *,
    repo: str | None = None,
    service_repos: Collection[str] | None = None,
    reads: BlockerReads | None = None,
) -> bool:
    """Whether an issue that `refs`, the references of a wait text (`_wait_refs`), names closed,
    or a file that it names changed, at or after `since`, the time of refine's last comment
    (#3483, #8448). The paths need not be the ones the round recorded as the cause of a block. A
    path that `tracked_paths` does not hold costs no commits read (#6444). `reads` holds the store
    of each `service.repos` repository that the selection opened, and a reference to a repository
    outside `service.repos` sends no request (#6519)."""
    names = [name for name in refs.split(",") if name]
    paths = [name for name in _ref_paths(names) if _tree_holds(name, tracked_paths)]
    if changed_since(store, paths, since):
        return True
    parsed_refs = [parsed for name in names if (parsed := _parse_issue_ref(name)) is not None]
    if not parsed_refs:
        return False
    own_key = repo.casefold() if repo is not None else None
    reads = blocker_reads(service_repos) if reads is None else reads
    for target_repo, number in parsed_refs:
        if target_repo is None or (own_key is not None and target_repo.casefold() == own_key):
            target_store = store
        else:
            other_store = reads.store_for(target_repo)
            if other_store is None:
                continue
            target_store = other_store
        if _closed_since(target_store, number, since):
            return True
    return False


def _ref_paths(names: Sequence[str]) -> list[str]:
    """The paths among `names`, the references of a wait text: each one that is no issue. An
    empty name, as an empty record splits into, is no path (#6444, #8448)."""
    return [name for name in names if name and _parse_issue_ref(name) is None]


def _recorded_reads(
    item: Item, tracked_paths: Collection[str] | None = None
) -> tuple[datetime, str] | None:
    """The time of refine's last comment and the references of the wait text that the job record
    of `item` holds, when the record was made for the comments the issue holds now: its count
    is the listing's. None when the record holds none, a count that moved, or a value that is
    not a time (#3667), and when its references hold a path that `tracked_paths` lacks: a round
    before the tree filter wrote them, so the round reads the comments once and records the
    references again (#6444)."""
    record = item.job_record
    recorded = record.get(RefineRecordKey.COMMENTED_AT)
    if not recorded or record.get(RefineRecordKey.COMMENTS_SEEN) != str(item.comments):
        return None
    refs = record.get(RefineRecordKey.WAIT_REFS) or ""
    if not all(_tree_holds(path, tracked_paths) for path in _ref_paths(refs.split(","))):
        return None
    try:
        return datetime.fromisoformat(recorded), refs
    except ValueError:
        logger.warning(
            "The comment time recorded on #%d is not a time; its comments are read.", item.number
        )
        return None


def _read_marks(item: Item, commented_at: datetime, refs: str) -> JobRecord | None:
    """The marks that record what a read of the comments of `item` gave, or None when its job
    record holds them already (#3667)."""
    marks: JobRecord = {
        RefineRecordKey.COMMENTS_SEEN: str(item.comments),
        RefineRecordKey.COMMENTED_AT: commented_at.isoformat(),
        RefineRecordKey.WAIT_REFS: refs or None,
    }
    held = item.job_record
    return None if all(held.get(key) == value for key, value in marks.items()) else marks


def _rules_version(item: Item) -> datetime | None:
    """The version of the rules that the job record of `item` holds (`RefineRecordKey.RULES`), or
    None when it holds none or a value that is not a time (#4795)."""
    recorded = item.job_record.get(RefineRecordKey.RULES)
    if not recorded:
        return None
    try:
        return as_utc(datetime.fromisoformat(recorded))
    except ValueError:
        logger.warning("The rules version recorded on #%d is not a time.", item.number)
        return None


def _set_by_older_rules(item: Item, commented_at: datetime) -> bool:
    """Whether rules older than `CONST_ROADMAP_REFINE_RULES_SINCE` set the wait of `item` (#4795):
    the version that its job record holds, or, when it holds none, `commented_at`, the time of
    refine's last comment. A version that is no time counts as none."""
    version = _rules_version(item) or as_utc(commented_at)
    return version < CONST_ROADMAP_REFINE_RULES_SINCE


def _rules_wait_restarted(item: Item) -> bool:
    """Whether rules older than `CONST_ROADMAP_REFINE_RULES_SINCE` set a `failed` step or a
    `person` wait with `refine.cannot_build=true`, so that the item gets one new round (#8185,
    #8935). A record with no version counts as older."""
    version = _rules_version(item)
    return version is None or version < CONST_ROADMAP_REFINE_RULES_SINCE


def _read_at(item: Item) -> datetime | None:
    """The time at which the last written round on `item` read its comments (`RefineRecordKey.READ_AT`),
    or None when the record holds none or a value that is not a time (#6371)."""
    recorded = item.job_record.get(RefineRecordKey.READ_AT)
    if not recorded:
        return None
    try:
        return as_utc(datetime.fromisoformat(recorded))
    except ValueError:
        logger.warning("The read time recorded on #%d is not a time.", item.number)
        return None


def _check_written_at(item: Item) -> datetime | None:
    """The time at which the alternatives check of `item` was written, or None when the record
    holds no check, a value that is not a time or a malformed result of the check (#11199). The
    time of the write is the later of `alternatives.checked_at`, the start of the check, and the
    time of `alternatives.job_result` when its result is a success of the check."""
    recorded = item.job_record.get(AlternativesRecordKey.CHECKED_AT)
    if not recorded:
        return None
    try:
        checked_at = as_utc(datetime.fromisoformat(recorded))
    except ValueError:
        logger.warning(
            "The check time recorded on #%d is not a time; the item wakes no row.", item.number
        )
        return None
    result_raw = item.job_record.get(AlternativesRecordKey.JOB_RESULT)
    if not result_raw:
        return checked_at
    from devops_cli.roadmap.checkout import CheckoutResult

    try:
        result = CheckoutResult.model_validate_json(result_raw)
    except MalformedRecordError:
        logger.warning(
            "The check result recorded on #%d is malformed; the item wakes no row.", item.number
        )
        return None
    if result.result not in SUCCESS_RESULTS[RoadmapJob.ALTERNATIVES]:
        return checked_at
    return max(checked_at, as_utc(result.time))


def _read_at_checked(item: Item) -> tuple[datetime | None, bool]:
    """The read time recorded on `item`, and whether its value is malformed."""
    recorded = item.job_record.get(RefineRecordKey.READ_AT)
    if not recorded:
        return None, False
    try:
        return as_utc(datetime.fromisoformat(recorded)), False
    except ValueError:
        logger.warning(
            "The read time recorded on #%d is not a time; the item wakes no row.", item.number
        )
        return None, True


def urgent_check_unread(
    items: Sequence[Item], *, now: datetime, last_success: datetime | None
) -> bool:
    """Whether a round gives the key `urgent_checked` to the row `refine` (#11199).

    The key fires when an open P0 or P1 item holds an alternatives check that was written after
    the read time that refine recorded on the item, or that has no read time, after the last
    success of the row, or the row has none, and not after `now`. An item whose check time,
    check result or read time is malformed, that refine already read, or whose check time is
    after `now` gives no key."""
    since = None if last_success is None else as_utc(last_success)
    for item in items:
        if item.state is not GitHubState.OPEN:
            continue
        if item.priority not in CONST_ROADMAP_URGENT_PRIORITIES:
            continue
        written = _check_written_at(item)
        if written is None:
            continue
        if written > now:
            continue
        if since is not None and written <= since:
            continue
        read_at, malformed = _read_at_checked(item)
        if malformed:
            continue
        if read_at is not None and read_at >= written:
            continue
        return True
    return False


def _wait_start(item: Item, commented_at: datetime) -> datetime:
    """The start of the wait of `item`: `RefineRecordKey.READ_AT` when recorded (#6371), else
    `commented_at`, the time of refine's last comment."""
    read_at = _read_at(item)
    return commented_at if read_at is None else read_at


def _since_wait_start(item: Item, comments: Sequence[IssueComment]) -> list[IssueComment]:
    """The trusted comments of persons after the wait of `item` started, oldest first (#6196,
    #6371): comments made after `RefineRecordKey.READ_AT`, excluding refine's own comments and
    other job comments, or comments after refine's last comment when no read time is recorded."""
    marked = [i for i, c in enumerate(comments) if CONST_ROADMAP_REFINE_COMMENT_MARKER in c.body]
    if not marked:
        return []
    last_refine = marked[-1]
    read_at = _read_at(item)
    if read_at is None:
        return comments_without_jobs(comments[last_refine + 1 :])
    commented_at = comments[last_refine].created_at
    same_tick_post = read_at == commented_at
    after = [
        comment
        for index, comment in enumerate(comments)
        if comment.created_at > read_at
        or (same_tick_post and index > last_refine and comment.created_at >= commented_at)
    ]
    return comments_without_jobs(after)


def _stage_return(item: Item, comments: Sequence[IssueComment]) -> IssueComment | None:
    """The newest comment of the stage job after refine's last comment on `item`, when the job
    returned the item to New, or None. A stage comment on an item that holds a staged branch
    tells of that branch, so it is no return (#3483). A round that answered the return with no
    comment leaves it the newest one, since the store refuses a second return with the same text
    as a repeat, and the record of that round tells a second return (#6196)."""
    if item.job_record.get(StageRecordKey.BRANCH):
        return None
    after = replies_after_marker(comments, CONST_ROADMAP_REFINE_COMMENT_MARKER) or []
    returns = [c for c in after if CONST_ROADMAP_STAGE_COMMENT_MARKER in c.body]
    return returns[-1] if returns else None


def _returned_twice(item: Item) -> bool:
    """Whether the stage job returned `item` again after a round that looked at the same body
    again for an earlier return (#3483)."""
    returned = item.job_record.get(RefineRecordKey.RETURNED_BODY_HASH)
    return returned is not None and returned == item.job_record.get(RefineRecordKey.BODY_HASH)


def _returned_wait(item: Item, comments: Sequence[IssueComment]) -> str | None:
    """The reason that a New item, which refine set Ready, waits on a person, or None when refine
    looks at it again (#3483): the stage job returned it for the first time on this body. A
    second return on the body, and an item that a person set back, wait for a person's reply."""
    texts = MESSAGES.roadmap
    if _stage_return(item, comments) is None:
        return texts.refine_set_back_by_person
    return texts.refine_stage_returned_twice if _returned_twice(item) else None


def _max_tries() -> int:
    """The soft cap of the tries on one body: the setting that pins it, else the value of
    `soft_cap_defaults.json`, never above the hard ceiling (#9116)."""
    return soft_cap_value("refine.max_tries", CONST_ROADMAP_REFINE_MAX_TRIES_CEILING)


def _failure_limit(tries: int, *, extended: bool = False) -> int:
    soft_cap = _max_tries()
    return CONST_ROADMAP_REFINE_MAX_TRIES_CEILING if extended or tries > soft_cap else soft_cap


def _recorded_failure(item: Item) -> str:
    """The line that the job record of `item` holds for its failed round: the checks, the count of
    tries and the last error (#3632)."""
    record = item.job_record
    texts = MESSAGES.roadmap
    raw_tries = record.get(RefineRecordKey.TRIES) or ""
    tries_int = int(raw_tries) if raw_tries.isdecimal() else 0
    return texts.refine_failure_line.format(
        checks=record.get(RefineRecordKey.FAILED_CHECK) or "",
        tries=raw_tries,
        limit=_failure_limit(tries_int),
        error=record.get(RefineRecordKey.FAILURE) or texts.refine_failure_form,
    )


def _is_cannot_build(item: Item) -> bool:
    """Whether the item's last refine round recorded a cannot-build result (#7266)."""
    return item.job_record.get(RefineRecordKey.CANNOT_BUILD) == "true"


def _settled_step_wait(item: Item, step: NextStep | None) -> WaitingItem | None:
    """Return the settled wait when `step` waits solely for a body edit (#7266). The step `failed`
    waits that way while the present rules set it: rules older than the present ones give it one new
    round (#8185)."""
    if step is NextStep.FAILED:
        return None if _rules_wait_restarted(item) else _settled_wait(item, step)
    if step in {NextStep.EDIT, NextStep.AGENT}:
        return _settled_wait(item, step)
    return None


def _settled_wait(item: Item, step: NextStep) -> WaitingItem:
    """The wait that only a body edit ends: `EDIT`, `FAILED` with its failure line, or `AGENT`
    with its commands (#7266, #8455, #8935)."""
    if step is NextStep.FAILED:
        return WaitingItem(item, step, (_recorded_failure(item),))
    if step is NextStep.AGENT:
        return WaitingItem(item, step, agent_commands(item.job_record))
    return WaitingItem(item, step, ())


def _cannot_build_wait(
    item: Item,
    comments_on: Callable[[int], list[IssueComment]],
    questions: _Questions,
) -> WaitingItem | None:
    """Wait check for `NextStep.PERSON` with `refine.cannot_build=true` (#8935): older or missing
    `refine.rules` restarts once; a trusted person reply after wait start ends the wait; otherwise
    the count of comments is recorded so unchanged threads read no comments."""
    if _rules_wait_restarted(item):
        return None
    count = str(item.comments)
    seen = item.job_record.get(RefineRecordKey.COMMENTS_SEEN)
    if seen is None or count != seen:
        replies = _since_wait_start(item, comments_on(item.number))
        if _person_comments(replies, questions.actor):
            return None
        return WaitingItem(
            item,
            NextStep.PERSON,
            (MESSAGES.roadmap.refine_cannot_build_wait,),
            marks={RefineRecordKey.COMMENTS_SEEN: count},
        )
    return WaitingItem(item, NextStep.PERSON, (MESSAGES.roadmap.refine_cannot_build_wait,))


def _wait_state(
    item: Item,
    comments: list[IssueComment] | None,
    comments_on: Callable[[int], list[IssueComment]],
    *,
    questions: _Questions,
    tracked_paths: Collection[str] | None = None,
    repo: str | None = None,
    service_repos: Collection[str] | None = None,
) -> tuple[datetime, str, JobRecord | None] | None:
    """What the exits of a wait need: the time of refine's last comment, the references of the
    wait text, and the marks that record them when the record does not hold them, or None when a
    reply follows refine's last comment and the last round with no comment (`_since_wait_start`,
    #6196). The job record gives them while the count of comments is
    the recorded one; otherwise the round reads the comments, which `comments` holds when it read
    them already (#3667). An item whose record holds an owner question waits on its frame, so the
    wait is over when a trusted person answered the frame and not when another comment came
    (#3077), and only a comment of a person ends the wait of such an item: a comment of a bot or of
    the account that the job acts as ends none. `tracked_paths` is the set of files that the commit
    of the round tracks, which keeps a value that is no path out of the references, and a record
    that holds a path that the set lacks is read again (#6444)."""
    if _question_ends_wait(item, comments_on, questions):
        return None
    recorded = _recorded_reads(item, tracked_paths) if comments is None else None
    if recorded is not None:
        return recorded[0], recorded[1], None
    comments = comments_on(item.number) if comments is None else comments
    marked = [c for c in comments if CONST_ROADMAP_REFINE_COMMENT_MARKER in c.body]
    if not marked:
        return None
    replies = _without_other_jobs_comments(_since_wait_start(item, comments))
    if replies and _asked_question(item) is not None:
        replies = _person_comments(replies, questions.actor)
    if replies:
        return None
    commented_at = marked[-1].created_at
    refs = _wait_refs(
        _wait_text(item.body, comments),
        item.number,
        repo=_repo_from_item(item, repo),
        tracked_paths=tracked_paths,
        service_repos=service_repos,
    )
    return commented_at, refs, _read_marks(item, commented_at, refs)


def _open_blockers(open_numbers: Collection[int], item: Item, tree: ItemTree) -> tuple[int, ...]:
    """The open blockers among the issues that the record of `item` names, by the rule of the
    jobs (#6450): a parent tracker that a round recorded holds the item no longer, and another
    tracker gives its open sub-issues. `tree` holds the sub-issue links of all Items. A blocker
    of another repository names no number of this board, so it gives no blocker here (#6519)."""
    return own_blockers(
        _blockers(
            item,
            recorded_blockers(item, service_repos=()),
            lambda n: tree.item(n) if n in open_numbers else None,
            tree,
        )
    )


def _question_ends_wait(
    item: Item,
    comments_on: Callable[[int], list[IssueComment]],
    questions: _Questions,
) -> bool:
    """Whether the owner question that `item` asks ends its wait (#3077): a trusted person
    answered the frame, or no open item holds the frame any more, so no answer can come and
    refine looks at the item again. An item whose record holds a question waits on a person, so
    this rule holds whatever step the record names.

    The frame that the item recorded (`RefineRecordKey.FRAME`) is no longer the frame of the
    open item that holds it when that item closed, so the wait ends and the next round posts the
    frame again. An answer on the frame of another item ends the wait only when it is not older
    than the last round with no comment, which read it already (#6196)."""
    question_hash = _asked_question(item)
    if question_hash is None:
        return False
    holder = questions.frames.get(question_hash)
    if holder is None or _recorded_frame(item) not in (None, holder.number):
        return True
    if holder.number == item.number:
        return False
    answer = questions.answer(item, comments_on)
    read_at = _read_at(item)
    return answer is not None and (read_at is None or answer.at > read_at)


_CYCLE_PREFIX, _, _CYCLE_SUFFIX = MESSAGES.roadmap.dependency_cycle.partition("{cycle}")
_RECORDED_CYCLE_RE: Final[re.Pattern[str]] = re.compile(
    re.escape(_CYCLE_PREFIX) + r"(#\d+(?:\s*→\s*#\d+)+)" + re.escape(_CYCLE_SUFFIX)
)


def _recorded_cycle(body: str) -> tuple[int, ...] | None:
    """The cycle path recorded under `Suspected block` in refine's section of `body`, or None
    when none appears (#6515)."""
    _, section = extract_section_and_outside(body)
    if section is None:
        return None
    suspected = section_text(section, frozenset({_PART_SUSPECTED_BLOCK.casefold()}))
    match = _RECORDED_CYCLE_RE.search(" ".join(suspected.split()))
    if match is None:
        return None
    return tuple(int(number) for number in re.findall(r"#(\d+)", match.group(1)))


def _cycle_still_holds(recorded_cycle: Sequence[int], graph: DependencyGraph) -> bool:
    """Whether every edge of `recorded_cycle` still exists among the open items of `graph`
    (#6515)."""
    if len(recorded_cycle) < 2 or recorded_cycle[0] != recorded_cycle[-1]:
        return False
    return all(dst in graph.edges.get(src, ()) for src, dst in itertools.pairwise(recorded_cycle))


def _person_cycle_ended(store: RoadmapStore, item: Item, graph: DependencyGraph | None) -> bool:
    """Whether `item`'s recorded dependency cycle under `Suspected block` no longer exists in the
    current bodies and records of open items (#6515)."""
    recorded = _recorded_cycle(item.body)
    if recorded is None:
        return False
    held = (
        graph
        if graph is not None
        else DependencyGraph.of(store.open_items(), tree=ItemTree(store.items))
    )
    return not _cycle_still_holds(recorded, held)


def _blocked_wait_details(
    store: RoadmapStore,
    item: Item,
    graph: DependencyGraph | None,
    open_numbers: Collection[int] | None,
    *,
    comments_of: Callable[[int], Sequence[IssueComment]] | None = None,
    repo: str | None = None,
    reads: BlockerReads | None = None,
) -> tuple[str, ...] | None:
    """Open blocker or unlive release-wait labels for a recorded `BLOCKED` wait (#6450, #8454).
    `reads` gives the state of a blocker of another `service.repos` repository, which the labels
    name as `owner/name#<n>` (#6519)."""
    tree = graph.tree if graph is not None else ItemTree(store.items)
    open_nums = (
        open_numbers
        if open_numbers is not None
        else (graph.open_numbers if graph is not None else {it.number for it in store.open_items()})
    )
    reads = blocker_reads() if reads is None else reads
    recorded = recorded_blockers(item, service_repos=reads.service_repos)
    suspected = _text_issues(
        _suspected_block_text(item.body), item.number, repo=_repo_from_item(item, repo)
    )
    suspected_set = set(suspected)
    dep_recorded = [ref for ref in recorded if not (isinstance(ref, int) and ref in suspected_set)]
    release_recorded = [ref for ref in recorded if isinstance(ref, int) and ref in suspected_set]
    dep_blockers = (
        _blockers(
            item,
            dep_recorded,
            lambda n: tree.item(n) if n in open_nums else None,
            tree,
            reads=reads,
        )
        if dep_recorded
        else ()
    )
    reader = store.comments_on if comments_of is None else comments_of
    release_waiting = [
        number for number in release_recorded if _live_release_of(store, number, reader) is None
    ]
    if not dep_blockers and not release_waiting:
        return None
    if dep_blockers:
        held = graph if graph is not None else DependencyGraph.of(store.open_items(), tree=tree)
        if held.cycle_of(item.number) is not None:
            return None
    return tuple(ref_text(ref) for ref in (*dep_blockers, *release_waiting))


_RELEASE_LIVE_HEADER_RE: Final[re.Pattern[str]] = re.compile(
    "^"
    + re.escape(CONST_ROADMAP_RELEASE_MARKER.format(tag="__TAG__", kind="live")).replace(
        "__TAG__", r"(\S+)"
    )
    + "$"
)
_RELEASE_LIVE_TIME_RE: Final[re.Pattern[str]] = re.compile(r"^Live since (.+)$")


@dataclass(frozen=True)
class _ReleaseLiveState:
    """Release tag and live timestamp recorded by `release_comments` on a closed issue (#8454)."""

    issue: int
    tag: str
    live_since: str

    def as_fact(self) -> dict[str, Any]:
        return {"issue": self.issue, "tag": self.tag, "live_since": self.live_since}


def _suspected_block_text(body: str) -> str:
    """The `Suspected block` part of refine's section in `body`, or an empty string."""
    _, section = extract_section_and_outside(body)
    if section is None:
        return ""
    text = section_text(section, frozenset({_PART_SUSPECTED_BLOCK.casefold()})).strip()
    return "" if text.rstrip(".") == "None" else text


def _live_release_of(
    store: RoadmapStore,
    number: int,
    comments_of: Callable[[int], Sequence[IssueComment]],
) -> _ReleaseLiveState | None:
    """The latest `Live since` release state on closed issue `number`, or None (#8454)."""
    found = store.item(number)
    if found is None or found.state is not GitHubState.CLOSED:
        return None
    for comment in reversed(comments_of(number)):
        lines = [line.strip() for line in comment.body.splitlines() if line.strip()]
        if not lines:
            continue
        match = _RELEASE_LIVE_HEADER_RE.match(lines[0])
        if match is None:
            continue
        live_since = next(
            (m.group(1).strip() for line in lines[1:] if (m := _RELEASE_LIVE_TIME_RE.match(line))),
            comment.created_at.astimezone(UTC).strftime("%Y-%m-%d %H:%M UTC"),
        )
        return _ReleaseLiveState(issue=number, tag=match.group(1), live_since=live_since)
    return None


def _suspected_block_release_states(
    store: RoadmapStore,
    text: str,
    own: int,
    *,
    repo: str | None,
    comments_of: Callable[[int], Sequence[IssueComment]],
) -> tuple[list[int], list[_ReleaseLiveState]]:
    """Split own-repo issues named in `text` into waiting vs. live-released (#8454)."""
    waiting: list[int] = []
    live: list[_ReleaseLiveState] = []
    for number in _text_issues(text, own, repo=repo):
        state = _live_release_of(store, number, comments_of)
        if state is None:
            waiting.append(number)
        else:
            live.append(state)
    return waiting, live


def _person_release_wait_ended(
    store: RoadmapStore,
    item: Item,
    *,
    repo: str | None,
    comments_of: Callable[[int], Sequence[IssueComment]],
) -> bool:
    """Whether a person-waiting item has no open questions and all named release issues live."""
    _, section = extract_section_and_outside(item.body)
    if section is not None:
        questions = section_text(section, frozenset({_PART_OPEN_QUESTIONS.casefold()})).strip()
        if questions and questions.rstrip(".") != "None":
            return False
    suspected = _suspected_block_text(item.body)
    if not suspected:
        return False
    waiting, live = _suspected_block_release_states(
        store, suspected, item.number, repo=_repo_from_item(item, repo), comments_of=comments_of
    )
    return bool(live) and not waiting


def _recorded_wait_until(item: Item) -> datetime | None:
    """The recorded `refine.wait_until` UTC datetime, or None when absent or invalid (#8936)."""
    raw = item.job_record.get(RefineRecordKey.WAIT_UNTIL)
    if not raw:
        return None
    try:
        parsed = datetime.fromisoformat(raw)
    except ValueError:
        return None
    return parsed.astimezone(UTC) if parsed.tzinfo else parsed.replace(tzinfo=UTC)


def _date_wait_still_on(
    store: RoadmapStore,
    item: Item,
    comments_on: Callable[[int], list[IssueComment]],
    at: datetime,
) -> WaitingItem | None:
    """Keep a `date` wait while `at < wait_until`, unless interrupted by a reply, rule change,
    or cited file change; read zero comments unless `comments_seen` moved (#8936)."""
    until = _recorded_wait_until(item)
    if until is None or at >= until:
        return None
    since = _read_at(item)
    if _set_by_older_rules(item, since if since is not None else at):
        return None
    if since is not None and _cited_code_changed(store, item, since):
        return None
    seen = item.job_record.get(RefineRecordKey.COMMENTS_SEEN)
    if seen is None or str(item.comments) != seen:
        replies = _without_other_jobs_comments(_since_wait_start(item, comments_on(item.number)))
        if replies:
            return None
        return WaitingItem(
            item,
            NextStep.DATE,
            (until.isoformat(),),
            marks={RefineRecordKey.COMMENTS_SEEN: str(item.comments)},
        )
    return WaitingItem(item, NextStep.DATE, (until.isoformat(),))


def _early_step_wait(
    store: RoadmapStore,
    item: Item,
    step: NextStep | None,
    comments_on: Callable[[int], list[IssueComment]],
    now: datetime | None,
) -> tuple[bool, WaitingItem | None]:
    """Handle terminal/date/alternatives wait checks that short-circuit `_still_waiting` (#8936)."""
    if (settled := _settled_step_wait(item, step)) is not None:
        return True, settled
    if step is NextStep.DATE:
        return True, _date_wait_still_on(
            store, item, comments_on, (now or datetime.now(UTC)).astimezone(UTC)
        )
    if step is NextStep.ALTERNATIVES:
        return True, (
            None if recorded_check(item, item.body) is not None else _settled_wait(item, step)
        )
    return False, None


def _still_waiting(
    store: RoadmapStore,
    item: Item,
    comments_on: Callable[[int], list[IssueComment]],
    questions: _Questions,
    *,
    graph: DependencyGraph | None = None,
    tracked_paths: Collection[str] | None = None,
    open_numbers: Collection[int] | None = None,
    repo: str | None = None,
    raw_comments_on: Callable[[int], list[IssueComment]] | None = None,
    service_repos: Collection[str] | None = None,
    reads: BlockerReads | None = None,
    now: datetime | None = None,
) -> WaitingItem | None:
    """The next step an item nothing changed since its last round still waits on, or None when
    the wait is over and refine looks at it again (#1758): the round recorded no step, a blocker
    closed, a comment followed refine's last one, a commit on the default branch changed a
    path the block cites after that comment (#2005), or, for a wait on a person, an issue or a
    file that the text of the wait names closed or changed after it (#3483), or, for a wait on a
    person or an open blocker, rules older than the current ones set it (#4795, #6523). An item the
    stage job returned gets one new look, and the second return on the same body waits on a person.
    Only a body edit ends an `EDIT` wait, and a `FAILED` wait that the present rules set: rules
    older than the current ones give a `FAILED` wait one new round too (#8185). A `RETRY` is never a
    wait: the job failed and the next round tries again (#3632). `comments_on` reads the item's
    comments, which the round does only when the count of comments moved since the job record was
    made, or the record holds none, or the item was set back to New after refine set it Ready
    (#3667).

    An item that asks an owner question waits on its frame (#3077): a trusted person's answer to
    the frame ends the wait of every item that the frame covers, and the frame of an item that
    another open item holds is read there, so an item that holds only a link to it resumes too.
    When no open item holds the frame, no answer can come, and refine looks at the item again.

    A dependency cycle ends a blocked wait (#6449): no issue closes a cycle, so an agent removes
    one edge, and the round refines the item. `graph` is the graph of the round, which the caller
    built from the open items it read; without it, the graph is read here for the one item, and
    only when a recorded blocker is still open. The open blockers of a blocked wait come from the
    rule of the jobs, with the sub-issue links of all Items, so a recorded parent tracker ends the
    wait and another tracker names its open sub-issues (#6450). `tracked_paths` is the set of files
    that the commit of the round tracks, which keeps a value that is no path out of the references
    of the wait (#6444)."""
    step = _recorded_step(item)
    handled, early = _early_step_wait(store, item, step, comments_on, now)
    if handled:
        return early
    details: tuple[str, ...] = ()
    names_cause = step is NextStep.PERSON
    comments: list[IssueComment] | None = None
    release_comments = raw_comments_on or comments_on
    match step:
        case None | NextStep.RETRY:
            return None
        case NextStep.BLOCKED:
            blocked = _blocked_wait_details(
                store,
                item,
                graph,
                open_numbers,
                comments_of=release_comments,
                repo=repo,
                reads=reads,
            )
            if blocked is None:
                return None
            details = blocked
        case NextStep.PERSON:
            if _is_cannot_build(item):
                return _cannot_build_wait(item, comments_on, questions)
            if _person_cycle_ended(store, item, graph) or _person_release_wait_ended(
                store, item, repo=repo, comments_of=release_comments
            ):
                return None
        case NextStep.READY:
            # A New item refine set Ready: the stage job or a person returned it.
            comments = comments_on(item.number)
            returned = _returned_wait(item, comments)
            if returned is None:
                return None
            step, details = NextStep.PERSON, (returned,)
    return _wait_still_on(
        item,
        step,
        details,
        names_cause,
        _wait_state(
            item,
            comments,
            comments_on,
            questions=questions,
            tracked_paths=tracked_paths,
            repo=repo,
            service_repos=service_repos,
        ),
        store,
        tracked_paths,
        repo=repo,
        service_repos=service_repos,
        reads=reads,
    )


def _wait_still_on(
    item: Item,
    step: NextStep,
    details: tuple[str, ...],
    names_cause: bool,
    state: tuple[datetime, str, JobRecord | None] | None,
    store: RoadmapStore,
    tracked_paths: Collection[str] | None = None,
    *,
    repo: str | None = None,
    service_repos: Collection[str] | None = None,
    reads: BlockerReads | None = None,
) -> WaitingItem | None:
    """The wait of an item that nothing changed for, from the state of its wait, or None when
    older rules set a person or blocked wait (#4795, #6523), a cited path changed, or a named cause
    of a person wait ended. `tracked_paths` is the set of files that the commit of the round
    tracks (#6444), and `reads` holds the store of each `service.repos` repository that the
    selection opened (#6519)."""
    if state is None:
        return None
    commented_at, refs, marks = state
    since = _wait_start(item, commented_at)
    if _cited_code_changed(store, item, since):
        return None
    if (names_cause or step is NextStep.BLOCKED) and _set_by_older_rules(item, since):
        return None
    if names_cause and _named_cause_ended(
        store,
        refs,
        since,
        tracked_paths,
        repo=repo,
        service_repos=service_repos,
        reads=reads,
    ):
        return None
    return WaitingItem(item, step, details, marks=marks)


def _outside_author(item: Item) -> WaitingItem | None:
    """The wait of an item that an account that the jobs do not trust opened, or None for the
    item of a person with write access (GitHub's `author_association` is OWNER, MEMBER or
    COLLABORATOR) and for the item of the Service App's bot or of `github-actions[bot]`
    (`trust.is_trusted`).

    Build agents take Ready items as work, so a round never refines text from another account:
    the item waits on a person, who refines it with `--item` (#2478). An item with no
    association, which GitHub never gives, is treated the same way.
    """
    if is_trusted(item):
        return None
    texts = MESSAGES.roadmap
    unknown = texts.refine_author_unknown
    detail = texts.refine_outside_author.format(
        author=item.author_login or unknown,
        association=item.author_association or unknown,
        number=item.number,
    )
    return WaitingItem(item, NextStep.PERSON, (detail,))


def _title_type_wait(item: Item) -> WaitingItem | None:
    """The wait of an item whose title type `CONST_BRANCH_TYPES` does not list, or None (#4508).
    The stage job cannot take such an item, so refine does not set it Ready and asks no model.
    `devops roadmap step retitle` marks the title and `intake` writes the correction of the type,
    and the item waits on nothing that refine does (`NONE`); for a type with no correction, the
    item waits on a person. The title is read in each round, so the first round after a title with a
    listed type takes the item."""
    reason = unlisted_type_reason(item.title)
    if reason is None:
        return None
    step = NextStep.PERSON if corrected_title(item.title) is None else NextStep.NONE
    return WaitingItem(item, step, (MESSAGES.roadmap.refine_left_title_type.format(reason=reason),))


def _title_wait(item: Item) -> WaitingItem | None:
    """The wait of an item whose title the stage job cannot take, or None: its type is not listed
    (#4508), or the secret mask changes it (#11860). No round can correct a title, so refine asks
    no model. The title is read in each round, so a corrected title ends the wait."""
    if (type_wait := _title_type_wait(item)) is not None:
        return type_wait
    if (secret := find_secret(item.title)) is None:
        return None
    reason = MESSAGES.roadmap.refine_left_title_secret.format(label=secret.label)
    return WaitingItem(item, NextStep.PERSON, (reason,))


def _counts_toward_comment_cap(
    comment: IssueComment, *, since: datetime, questions_only: bool
) -> bool:
    """Whether `comment` counts toward the cap on refine's comments: it carries refine's marker, it
    is newer than `since`, and, when `questions_only` holds, it asks a person a question
    (`asks_a_person`). A status comment and a wait comment ask nobody (#9819)."""
    if CONST_ROADMAP_REFINE_COMMENT_MARKER not in comment.body or comment.created_at <= since:
        return False
    return not questions_only or asks_a_person(comment.body)


def _comment_cap(item: Item, comments: Sequence[IssueComment]) -> WaitingItem | None:
    """The wait of an item on which refine wrote `CONST_ROADMAP_REFINE_MAX_COMMENTS_PER_ITEM`
    comments in the last `CONST_ROADMAP_REFINE_COMMENT_CAP_WINDOW_HOURS` hours, or None.

    The item waits on a person, so another bot that answers each refine comment gets no more
    of them (#2475). The cap stops the comment that would answer the item's newest comment; it
    is a new stop, which apply records, logs and counts, unless the item's record holds that
    comment's time from an earlier round. For an item of `CONST_ROADMAP_URGENT_PRIORITIES` the cap
    counts only the comments that ask a person a question, so a status comment and a wait comment
    hold no P0 or P1 item (#9819).
    """
    hours = CONST_ROADMAP_REFINE_COMMENT_CAP_WINDOW_HOURS
    since = datetime.now(UTC) - timedelta(hours=hours)
    urgent = item.priority in CONST_ROADMAP_URGENT_PRIORITIES
    count = sum(
        1
        for comment in comments
        if _counts_toward_comment_cap(comment, since=since, questions_only=urgent)
    )
    if count < CONST_ROADMAP_REFINE_MAX_COMMENTS_PER_ITEM:
        return None
    newest = _without_other_jobs_comments(comments)[-1].created_at.isoformat()
    stopped_before = item.job_record.get(RefineRecordKey.CAPPED_AFTER) == newest
    texts = MESSAGES.roadmap
    template = texts.refine_comment_cap_urgent if urgent else texts.refine_comment_cap
    detail = template.format(count=count, hours=hours, number=item.number)
    return WaitingItem(
        item, NextStep.PERSON, (detail,), cap_stop=None if stopped_before else newest
    )


def _failed_lately(item: Item, now: datetime) -> WaitingItem | None:
    """The wait of an item whose last model call failed less than the wait of its failure class
    and its Priority ago (#4061), or None when the wait is over. The step is `retry`, and the
    detail gives the time after which the next round takes the item. A failure that the text of
    the item caused ends its wait with a body edit: the record holds the hash of the body it was
    about. A record whose time is no time holds the item for no time, and a record with no class or
    an unknown class waits as `ci_infra` (`retry_after`)."""
    recorded = item.job_record.get(RefineRecordKey.FAILED_AT)
    if not recorded:
        return None
    try:
        failed_at = datetime.fromisoformat(recorded)
    except ValueError:
        logger.warning("The failure time recorded on #%d is not a time.", item.number)
        return None
    if failed_at.tzinfo is None:
        failed_at = failed_at.replace(tzinfo=UTC)
    failed_body = item.job_record.get(RefineRecordKey.FAILED_BODY_HASH)
    if failed_body is not None and body_hashes(item.body)[0] != failed_body:
        return None
    klass = item.job_record.get(RefineRecordKey.FAILED_CLASS)
    until = failed_at + retry_after(klass, priority=item.priority)
    if until <= now:
        return None
    detail = MESSAGES.roadmap.refine_failed_lately.format(
        failure_class=klass or FailureClass.CI_INFRA.value,
        until=until.astimezone(UTC).strftime("%Y-%m-%d %H:%M"),
    )
    return WaitingItem(item, NextStep.RETRY, (detail,))


def _left_to_another_job(store: RoadmapStore, item: Item) -> str | None:
    """Why refine leaves `item` to its sub-issues (#3703) or to the task job, or None. The task job
    works each task item (#10722), and looks for the cause of an alert issue first (#12183)."""
    texts = MESSAGES.roadmap
    if item.is_tracker:
        return texts.refine_left_tracker
    if item.is_task:
        return texts.refine_left_task
    if waits_for_investigation(store, item):
        return texts.refine_left_alert.format(hours=CONST_ROADMAP_ALERT_WAIT_HOURS)
    return None


@dataclass
class _Selection:
    """The items one selection takes, and those it leaves with their next step. It reads the
    comments on each item once."""

    store: RoadmapStore
    selected: list[Item] = field(default_factory=list)
    waiting: list[WaitingItem] = field(default_factory=list)
    comments: dict[int, list[IssueComment]] = field(default_factory=dict)
    frames: dict[str, Item] | None = None
    """The open item that holds the frame of each owner question hash, read once when an item
    asks a question (#3077); None until the selection needs it."""
    graph: DependencyGraph | None = None
    """The declared dependencies of the open items of the round (#6449); None when the selection
    reads them for the one item whose blocked wait it judges."""
    tracked_paths: Collection[str] | None = None
    """The files that the commit of the round tracks (#6444); None when the caller holds no tree,
    and every candidate of a wait text counts as a path."""
    actor: str | None = None
    """The account that the run acts as: its own comments answer no owner question (#3077)."""
    open_numbers: Collection[int] | None = None
    """The issue numbers of the open items of the round (#6553); None when read on demand."""
    repo: str | None = None
    service_repos: Collection[str] | None = None
    reads: BlockerReads | None = None
    """The state of each blocker of another `service.repos` repository that the selection read,
    read once for the selection (#6519); None until the selection needs it."""
    _open_items: Sequence[Item] | None = None
    all_comments: dict[int, list[IssueComment]] = field(default_factory=dict)

    def _get_open_items(self) -> Sequence[Item]:
        """The open items of the store, read at most once for the selection."""
        if self._open_items is None:
            self._open_items = self.store.open_items()
        return self._open_items

    def raw_comments_on(self, number: int) -> list[IssueComment]:
        """Every comment on issue `number`, read at most once for the selection."""
        if number not in self.all_comments:
            self.all_comments[number] = self.store.comments_on(number)
        return self.all_comments[number]

    def comments_on(self, number: int) -> list[IssueComment]:
        """The comments of trusted authors on issue `number` (`trust.trusted_replies`), read
        once for the selection."""
        if number not in self.comments:
            self.comments[number] = trusted_replies(self.raw_comments_on(number))
        return self.comments[number]

    def questions(self) -> _Questions:
        """The open owner questions of the selection, with the frames read once (#3077)."""
        if self.frames is None:
            self.frames = frames_of(self._get_open_items())
        return _Questions(store=self.store, frames=self.frames, actor=self.actor)

    def blocker_reads(self) -> BlockerReads:
        """The state of each blocker of another `service.repos` repository, read once for the
        selection (#6519)."""
        if self.reads is None:
            self.reads = blocker_reads(self.service_repos)
        return self.reads

    def get_open_numbers(self) -> Collection[int]:
        """The issue numbers of the open items of the round (#6553)."""
        if self.open_numbers is not None:
            return self.open_numbers
        if self.graph is not None and self.graph.open_numbers:
            return self.graph.open_numbers
        return {it.number for it in self._get_open_items()}

    def consider(self, item: Item) -> None:
        """Take `item` unless another owner claims it (#8961), it is a tracker (#3703), an
        account that the jobs do not trust opened it (#2478), its title type is not listed
        (#4508), it is an alert issue whose cause the task job looks for (#12183), its model call
        failed less than the wait of the failure class ago (#4061), its
        wait is not over, or refine wrote its cap of comments on it in the last 24 hours (#2475).
        A section that does not hash as `refine.section_hash` is input for the round (#8478)."""
        if (owner := claimed_by(item)) is not None:
            self.waiting.append(
                WaitingItem(
                    item, NextStep.NONE, (MESSAGES.roadmap.item_left_claimed.format(owner=owner),)
                )
            )
            return
        if (left := _left_to_another_job(self.store, item)) is not None:
            self.waiting.append(WaitingItem(item, NextStep.NONE, (left,)))
            return
        outside = _outside_author(item)
        if outside is not None:
            told = any(
                CONST_ROADMAP_REFINE_OUTSIDE_MARKER in comment.body
                for comment in self.comments_on(item.number)
            )
            self.waiting.append(replace(outside, notice=not told))
            return
        title_wait = _title_wait(item)
        if title_wait is not None:
            self.waiting.append(title_wait)
            return
        failed_lately = _failed_lately(item, datetime.now(UTC))
        if failed_lately is not None:
            self.waiting.append(failed_lately)
            return
        if (
            item.status != CONST_ROADMAP_STATUS_READY
            and is_unchanged(item, item.body)
            and not _needs_second_look(item)
            and not resolve_answers_changed(item)
        ):
            waits = _still_waiting(
                self.store,
                item,
                self.comments_on,
                self.questions(),
                graph=self.graph,
                tracked_paths=self.tracked_paths,
                open_numbers=self.get_open_numbers(),
                repo=self.repo,
                raw_comments_on=self.raw_comments_on,
                service_repos=self.service_repos,
                reads=self.blocker_reads(),
            )
            if waits is not None:
                self.waiting.append(waits)
                return
        capped = _comment_cap(item, self.comments_on(item.number))
        if capped is not None:
            self.waiting.append(capped)
            return
        self.selected.append(item)


def refine_left_out(
    store: RoadmapStore, item: Item, *, tracked_paths: Collection[str] | None = None
) -> str | None:
    """Why a round of the Service leaves the open `item` alone, or None when it takes the item. It
    judges the item with the rules of `select_candidates`, so `devops roadmap explain` and a round
    cannot differ (#3483). The limit of a round is no rule of the item. `tracked_paths` is the set
    of files of the default branch, which `devops roadmap explain` reads (#6444)."""
    texts = MESSAGES.roadmap
    selection = _Selection(store, tracked_paths=tracked_paths)
    if not _refinable(
        [item],
        unrefined_ready=True,
        comments_on=lambda n: () if item.comments == 0 else selection.raw_comments_on(n),
        trusted=lambda comment: is_person_comment(comment, None),
    ):
        if item.status == CONST_ROADMAP_STATUS_READY:
            return texts.refine_left_ready
        return texts.refine_held_status.format(status=item.status)
    selection.consider(item)
    if not selection.waiting:
        return None
    waits = selection.waiting[0]
    shown = (", " if waits.step is NextStep.BLOCKED else " ").join(waits.details)
    if waits.step is NextStep.PERSON and not shown:
        shown = texts.refine_left_person_hint
    return texts.refine_left_waits[waits.step.value].format(details=shown).strip()


def refine_due_reason(store: RoadmapStore, item: Item) -> str:
    """Why a round of the Service takes `item` when `refine_left_out` returned None (#6452):
    non-empty for a Ready item whose body outside the refine section changed or that holds a new
    trusted comment after its last round."""
    if item.state is not GitHubState.OPEN or item.status != CONST_ROADMAP_STATUS_READY:
        return ""
    texts = MESSAGES.roadmap
    if _ready_body_edited(item):
        return texts.refine_due_ready_edited
    if _old_section_unrunnable(item):
        return texts.refine_due_ready_old_section
    comments: Sequence[IssueComment] = () if item.comments == 0 else store.comments_on(item.number)
    if _has_trusted_comment_since_last_round(
        item, comments, lambda comment: is_person_comment(comment, None)
    ):
        return texts.refine_due_ready_comment
    return ""


def _ready_body_edited(item: Item) -> bool:
    """Whether the text outside the refine section of `item` changed since `refine.body_hash`
    was recorded (#6452). False when the record holds no `refine.body_hash`."""
    recorded = item.job_record.get(RefineRecordKey.BODY_HASH)
    return recorded is not None and body_hashes(item.body)[0] != recorded


# A line of a section that says what the change requires or adds: a command that it names is no proof
# that must run today.
_REQUIRES_RE: Final[re.Pattern[str]] = re.compile(
    r"\b(?:SHALL|MUST|add|adds|new|create|creates|introduce|introduces)\b", re.IGNORECASE
)


def _old_section_unrunnable(item: Item) -> bool:
    """Whether rules older than `CONST_ROADMAP_REFINE_RULES_SINCE` wrote the refine section of
    `item`, and the section names a `devops` command that the command tree does not take (#8932).
    The stage job plans from the section of a Ready item, so the item gets one new round. The
    round records the current version, so it gets no second one."""
    version = _rules_version(item)
    if version is not None and version >= CONST_ROADMAP_REFINE_RULES_SINCE:
        return False
    _, section = extract_section_and_outside(item.body)
    if section is None:
        return False
    required = "\n\n".join(line for line in section.splitlines() if _REQUIRES_RE.search(line))
    return bool(unrunnable_commands(section, exempt_text=required))


def _has_trusted_comment_since_last_round(
    item: Item,
    comments: Sequence[IssueComment],
    trusted: Callable[[IssueComment], bool],
) -> bool:
    """Whether `comments` holds a trusted person comment after the last refine round on `item`
    (#6452, #7190): after `refine.read_at` when set (#6371), else after the newest comment
    carrying `CONST_ROADMAP_REFINE_COMMENT_MARKER`. Roadmap job comments are ignored."""
    if any(CONST_ROADMAP_REFINE_COMMENT_MARKER in comment.body for comment in comments):
        return any(trusted(comment) for comment in _since_wait_start(item, comments))
    read_at = _read_at(item)
    if read_at is None:
        return False
    return any(
        trusted(comment) and as_utc(comment.created_at) > read_at
        for comment in comments_without_jobs(comments)
    )


def _is_unrefined_ready(item: Item) -> bool:
    """Whether `item` is Ready with no record of a refine round: project sync or a person set
    it Ready without a design (#1515). The record, not the body, tells: a section refine wrote
    before #1470 ends in `[end-marker]`, so its body reads as holding none."""
    return (
        item.status == CONST_ROADMAP_STATUS_READY
        and item.job_record.get(RefineRecordKey.SECTION_HASH) is None
    )


def _awaits_edit(item: Item) -> bool:
    """Whether the last round of `item` asked for an edit of its body and none came (#11860). Refine
    leaves the Ready of a person, so such an item has a result, not a round that is still due."""
    return _recorded_step(item) is NextStep.EDIT and is_unchanged(item, item.body)


def _refinable(
    items: Sequence[Item],
    *,
    unrefined_ready: bool,
    comments_on: Callable[[int], Sequence[IssueComment]] | None = None,
    trusted: Callable[[IssueComment], bool] | None = None,
) -> list[Item]:
    """`items`' open New items, their unrefined Ready ones when `unrefined_ready`, the Ready ones
    that hold a covering tool no round asked about (#2652), the Ready ones whose outside body or
    trusted comments changed since their last round (#6452), and the Ready ones that a bot opened
    and whose approval no longer holds (#3502), highest priority first. An item that waits for an
    edit of its body is neither unrefined nor due for an approval (#11860)."""
    trusted_check = (
        trusted if trusted is not None else (lambda comment: is_person_comment(comment, None))
    )
    picked: list[Item] = []
    for it in items:
        if it.state is not GitHubState.OPEN:
            continue
        if it.status == CONST_ROADMAP_STATUS_NEW:
            picked.append(it)
            continue
        if it.status != CONST_ROADMAP_STATUS_READY:
            continue
        try:
            due = (
                (
                    not _awaits_edit(it)
                    and ((unrefined_ready and _is_unrefined_ready(it)) or not is_approved(it))
                )
                or _needs_second_look(it)
                or resolve_answers_changed(it)
                or _ready_body_edited(it)
                or _old_section_unrunnable(it)
                or (
                    comments_on is not None
                    and _has_trusted_comment_since_last_round(
                        it, comments_on(it.number), trusted_check
                    )
                )
            )
        except GitHubNotAnIssueError as gone:
            gone.require_issue(it.number)
            continue
        if due:
            picked.append(it)
    return sorted(picked, key=lambda it: priority_rank(it.priority))


def select_candidates(
    store: RoadmapStore,
    *,
    item_number: int | None = None,
    limit: int = DEFAULT_ROADMAP_REFINE_LIMIT,
    actor: str | None = None,
    tracked_paths: Collection[str] | None = None,
    open_numbers: Collection[int] | None = None,
) -> tuple[list[Item], list[WaitingItem]]:
    """Selects up to `limit` items to refine, nearest place first as the module's docstring
    orders them, returning (selected, waiting): each item it leaves out waits on its next step.
    The number of Ready items does not stop it (#2004). `actor` is the account that the run acts
    as, whose own comments answer no owner question (#3077). `tracked_paths` is the set of files
    that the commit of the round tracks, which keeps a value that is no path out of the references
    of a wait (#6444). `open_numbers` is the issue numbers of the open items of the round (#6553)."""
    selected, waiting, _ = _select_round(
        store,
        item_number=item_number,
        limit=limit,
        actor=actor,
        tracked_paths=tracked_paths,
        open_numbers=open_numbers,
    )
    return selected, waiting


def _select_round(
    store: RoadmapStore,
    *,
    item_number: int | None,
    limit: int,
    actor: str | None = None,
    frames: dict[str, Item] | None = None,
    graph: DependencyGraph | None = None,
    tracked_paths: Collection[str] | None = None,
    open_numbers: Collection[int] | None = None,
    repo: str | None = None,
    all_comments: dict[int, list[IssueComment]] | None = None,
    reads: BlockerReads | None = None,
    job_item: int | None = None,
) -> tuple[list[Item], list[WaitingItem], int]:
    """The selection of `select_candidates`, and the count of the ordered items less the items in
    `selection.waiting` (keeping items after the limit): the queue of the refine row (#5470,
    #9204). The selection of a named item counts none. With `job_item`, the rules of a round run
    for that item alone, so the unit of the item reads no comment of another item: it keeps the
    group of the item and refines it only when a round would take it (#4568). `frames` maps a question hash to the open item that holds its frame,
    which the selection reads itself when the caller gives none (#3077). `graph` is the declared
    dependencies of the open items of the round, which the selection reads itself when the caller
    gives none (#6449). `tracked_paths` is the set of files that the commit of the round tracks
    (#6444). `open_numbers` is the issue numbers of the open items of the round (#6553). `reads`
    is the state of each blocker of another `service.repos` repository, which the caller gives so
    that the round reads each blocker one time (#6519)."""
    if item_number is not None:
        selected, waiting = _select_single_candidate(store, item_number)
        return selected, waiting, 0

    open_milestones = [m for m in store.milestones() if m.state is GitHubState.OPEN]
    milestone_items = [store.items(milestone=m.number) for m in open_milestones]
    backlog_items = store.backlog()
    if job_item is not None:
        milestone_items = [
            [it for it in items if it.number == job_item] for items in milestone_items
        ]
        backlog_items = [it for it in backlog_items if it.number == job_item]

    selection = _Selection(
        store,
        frames=frames,
        actor=actor,
        graph=graph,
        tracked_paths=tracked_paths,
        open_numbers=open_numbers
        if open_numbers is not None
        else (graph.open_numbers if graph is not None else None),
        repo=repo,
        all_comments=all_comments if all_comments is not None else {},
        reads=reads,
    )
    comment_counts = {
        it.number: it.comments for group in (*milestone_items, backlog_items) for it in group
    }

    def read_comments(number: int) -> Sequence[IssueComment]:
        return () if comment_counts.get(number, 0) == 0 else selection.raw_comments_on(number)

    def trusted_comment(comment: IssueComment) -> bool:
        return is_person_comment(comment, actor)

    first_backlog = [
        it for it in backlog_items if priority_rank(it.priority) <= _BACKLOG_FIRST_RANK
    ]
    later_backlog = [it for it in backlog_items if priority_rank(it.priority) > _BACKLOG_FIRST_RANK]
    ordered = [
        # The open milestones' items, nearest first, then the backlog's P0 and P1 items
        *(
            it
            for items in milestone_items
            for it in _refinable(
                items,
                unrefined_ready=True,
                comments_on=read_comments,
                trusted=trusted_comment,
            )
        ),
        *_refinable(
            first_backlog,
            unrefined_ready=True,
            comments_on=read_comments,
            trusted=trusted_comment,
        ),
        # The backlog's other New items and edited or commented Ready items
        *_refinable(
            later_backlog,
            unrefined_ready=False,
            comments_on=read_comments,
            trusted=trusted_comment,
        ),
    ]
    # Every critical item comes first, in a milestone or not (#9817). The sort is stable, so the
    # order inside each group stays as it is.
    critical_rank = priority_rank(CONST_ROADMAP_CRITICAL_PRIORITY)
    ordered = sorted(ordered, key=lambda it: priority_rank(it.priority) > critical_rank)
    for it in ordered:
        if len(selection.selected) >= limit:
            break
        try:
            selection.consider(it)
        except GitHubNotAnIssueError as gone:
            gone.require_issue(it.number)
            continue
    return selection.selected, selection.waiting, len(ordered) - len(selection.waiting)


# ── Refine Engine ─────────────────────────────────────────────────────────────


def _printable_line(text: str) -> str:
    """`text` on one line, with no control character: the job record keeps it and the inbox prints
    it, and the model chose part of it."""
    return "".join(ch for ch in " ".join(text.split()) if ch.isprintable())


def _job_failure(
    proposal: RefinementProposal,
    open_questions: Sequence[str],
    stopped: InvestigationStopped | None,
    searched: Sequence[str],
    unmatched: Sequence[str] = (),
    *,
    tracked_paths: Collection[str] | None = None,
    raw_block_paths: Sequence[str] | None = None,
    hook_stages: HookStages | None = None,
) -> JobFailure | None:
    """The job failure of a round, or None when the round has none (#3632, #8934, #8932)."""
    texts = MESSAGES.roadmap
    has_person_question = any(question.endswith(_A_PERSON_DECIDES) for question in open_questions)
    allow_empty = has_person_question and not proposal.acceptance_criteria
    checks = form_checks(proposal, allow_empty_criteria=allow_empty, hook_stages=hook_stages)
    parts: list[str] = []
    details = form_check_details(
        proposal, allow_empty_criteria=allow_empty, hook_stages=hook_stages
    )
    if details:
        parts.append(texts.refine_failure_form_parts.format(parts=", ".join(details)))
    if tracked_paths is not None:
        path_errors = _unknown_path_errors(proposal, tracked_paths, raw_block_paths=raw_block_paths)
        if path_errors:
            checks.append(JobCheck.UNKNOWN_PATH)
            parts.append(texts.refine_failure_unknown_path.format(parts="; ".join(path_errors)))
    if unmatched:
        checks.append(JobCheck.DEPENDENCIES)
        parts.append(texts.refine_failure_dependency.format(title=unmatched[0]))
    searched_text = ""
    job_open = [question for question in open_questions if not question.endswith(_A_PERSON_DECIDES)]
    if job_open:
        if stopped is not None:
            checks.append(JobCheck.INVESTIGATION_STOPPED)
            parts.append(
                stopped.stop_reason
                or texts.run_stop_reason.format(error=stopped.reason, message=stopped.message)
            )
        if any(question.endswith(_MISSING_SOURCE) for question in job_open):
            checks.append(JobCheck.MISSING_SOURCE)
        if any(not question.endswith(_MISSING_SOURCE) for question in job_open):
            checks.append(JobCheck.UNANSWERED_QUESTION)
        parts.append(texts.refine_failure_open.format(question=job_open[0]))
        searched_text = _printable_line(
            texts.refine_failure_searched.format(calls="; ".join(searched))
            if searched
            else texts.refine_failure_none_searched
        )
    if not checks:
        return None
    return JobFailure(tuple(checks), f"{_printable_line(' '.join(parts))} {searched_text}".strip())


def _refusal(findings: Sequence[str]) -> JobFailure:
    """The job failure of a review that refused the proposal for an item that a bot opened (#4798):
    the first open finding is the last error, and the record keeps each finding for the next
    round."""
    lines = tuple(_printable_line(finding) for finding in findings)
    return JobFailure((JobCheck.JUDGE_REFUSED,), lines[0], lines)


def _prior_judge_findings_count(item: Item) -> int:
    """Number of open judge findings stored from the preceding round on `item`."""
    recorded = item.job_record.get(RefineRecordKey.JUDGE_FINDINGS) or ""
    return sum(1 for line in recorded.splitlines() if line.strip())


def _resolve_tries(
    item: Item, body_hash: str, failure: JobFailure | None
) -> tuple[int, NextStep, JobFailure | None]:
    """Resolve `tries`, next step, and optional extended failure on `body_hash` (#3632, #4867)."""
    prior = item.job_record.get(RefineRecordKey.TRIES) or ""
    same_body = item.job_record.get(RefineRecordKey.BODY_HASH) == body_hash
    restarted = (
        same_body and _recorded_step(item) is NextStep.FAILED and _rules_wait_restarted(item)
    )
    tries = (int(prior) if same_body and prior.isdecimal() and not restarted else 0) + 1
    if tries < _max_tries():
        return tries, NextStep.RETRY, failure
    if tries >= CONST_ROADMAP_REFINE_MAX_TRIES_CEILING:
        return tries, NextStep.FAILED, failure

    is_refusal = (
        failure is not None
        and failure.checks == (JobCheck.JUDGE_REFUSED,)
        and bool(failure.findings)
    )
    prior_refused = (
        same_body
        and not restarted
        and item.job_record.get(RefineRecordKey.FAILED_CHECK) == JobCheck.JUDGE_REFUSED.value
    )
    prior_count = _prior_judge_findings_count(item)
    if failure is not None and is_refusal and prior_refused and prior_count > 0:
        case = SoftCapCase(rounds=tries, current=len(failure.findings), previous=prior_count)
        if rule_extends(case):
            extended = MESSAGES.roadmap.refine_failure_extended.format(
                prior=prior_count,
                current=len(failure.findings),
                error=failure.error,
            )
            return tries, NextStep.RETRY, replace(failure, error=extended, extended=case)
    return tries, NextStep.FAILED, failure


def _tries_on(item: Item, body_hash: str) -> tuple[int, NextStep]:
    """The count of the rounds whose job failed on the body that hashes as `body_hash`, this round
    included, and the next step that the count gives (#3632, #4867): `RETRY` below
    `roadmap.refine.max_tries` tries and `FAILED` at the limit. A body edit starts the count
    at 1 again, and so does the one new round of a `FAILED` wait that older rules set (#8185)."""
    tries, step, _ = _resolve_tries(item, body_hash, None)
    return tries, step


def _failure_line(failure: JobFailure, tries: int, *, extended: bool = False) -> str:
    """The line of the report for a round whose job failed: the checks, the count and the error."""
    return MESSAGES.roadmap.refine_failure_line.format(
        checks=",".join(failure.checks),
        tries=tries,
        limit=_failure_limit(tries, extended=extended),
        error=failure.error,
    )


def _judge_findings(item: Item) -> list[str]:
    """The failure of the earlier try and the open findings of the review that last refused the
    proposal for `item`, which the next request gives to the model, or none (#4798, #6327). The
    whole failure text stays, with no character cap, so the model reads the criterion and the part
    that failed. A finding that the failure repeats joins the list once."""
    recorded = item.job_record.get(RefineRecordKey.JUDGE_FINDINGS) or ""
    findings = [line for line in recorded.splitlines() if line.strip()]
    failure = (item.job_record.get(RefineRecordKey.FAILURE) or "").strip()
    if failure and failure not in findings:
        findings.append(failure)
    return findings


def _failed_round(
    item: Item,
    proposal: RefinementProposal,
    open_questions: list[str],
    current_body: str,
    failure: JobFailure,
) -> RefinedItem:
    """The round of `item` whose job failed: nothing is written but the record (#3632). The tries
    count on the body that the round read (`_tries_on`)."""
    seen_body_hash, seen_section_hash = body_hashes(current_body)
    tries, step = _tries_on(item, seen_body_hash)
    line = _failure_line(failure, tries)
    return RefinedItem(
        item=item,
        proposal=proposal,
        open_questions=open_questions,
        is_ready=False,
        needs_split=False,
        reason_comment=None,
        new_body=current_body,
        body_hash=seen_body_hash,
        section_hash=seen_section_hash,
        next_step=step,
        step_details=(line,),
        skip_reason=failure.error,
        record_only=True,
        failure=failure,
        tries=tries,
    )


def _item_alert(item: Item, body: str, repo: str) -> CodeScanningAlert | None:
    """The code scanning alert that `item` names in its title or body, or None."""
    alert_num = alert_number_of(f"{item.title}\n{body}")
    if alert_num is None:
        return None
    from devops_cli.github.session import get_github_session
    from devops_cli.security.code_scanning import read_alert

    return read_alert(get_github_session(), repo, alert_num)


def _alert_urls(alert: CodeScanningAlert | None, repo: str) -> set[str]:
    """The URLs of `alert` that the proposal may cite, or an empty set."""
    if alert is None:
        return set()
    return {f"https://github.com/{repo}/security/code-scanning/{alert.number}"}


def _proposal_context(ctx: str, alert: CodeScanningAlert | None) -> str:
    """`ctx` with the code scanning alert summary prepended when `alert` is given."""
    if alert is None:
        return ctx
    alert_block = (
        f"### Code-scanning alert {alert.number}\n\n"
        f"- Rule: {alert.rule_id}\n"
        f"- Description: {alert.rule_description}\n"
        f"- Severity: {alert.severity}\n"
        f"- Path: {alert.path}\n"
    )
    return f"{alert_block}\n{ctx}".strip()


def _answered_hashes_for(resolved: ResolvedInputs, answer: OwnerAnswer | None) -> set[str]:
    extra = {hash_text(answer.question)} if (answer is not None and answer.question) else set()
    return set(resolved.answered_hashes) | extra


def _proposal_request(
    item: Item,
    current_body: str,
    comments: Sequence[Any],
    returned: Any,
    check: Any,
    covers: Any,
    answer: Any,
    store: RoadmapStore,
    ctx: str,
    alert: CodeScanningAlert | None,
    repo: str,
    *,
    resolved: ResolvedInputs | None = None,
    resolved_hashes: Collection[str] = (),
    release_states: Sequence[_ReleaseLiveState] = (),
    hook_stages: HookStages | None = None,
) -> dict[str, Any]:
    """The JSON document that the proposal model receives. It lists the hooks of `hook_stages`,
    which the form check of the proof commands reads (#11252)."""
    request: dict[str, Any] = {
        "number": item.number,
        "title": item.title,
        "body": current_body,
        "alert_investigation": investigation_of(comments),
        "replies": _replies_for_model(comments, read_at=_read_at(item)),
        "stage_return": _stage_evidence(returned),
        "alternatives": _alternatives_request(check, comments, covers),
        "resolved": resolved_request(item, comments, resolved),
        "context": _proposal_context(ctx, alert),
        "precommit_hooks": [
            {"id": hook, "stages": sorted(stages or ())}
            for hook, stages in (hook_stages or {}).items()
        ],
        "body_questions": [
            {"number": number, "question": asked}
            for number, asked in enumerate(
                _asked_questions(current_body, covers, resolved_hashes=resolved_hashes),
                start=1,
            )
        ],
        "deferred_issues": [
            (
                {"number": ref.number, "repository": ref.repo, "title": title}
                if ref.repo
                else {"number": ref.number, "title": title}
            )
            for ref, title in _recorded_deferrals(store, item, repo=repo)
        ],
        "judge_findings": _judge_findings(item),
        "owner_answer": _owner_answer_request(item, answer),
    }
    if release_states:
        request["release_states"] = [state.as_fact() for state in release_states]
    if alert is not None:
        request["alert"] = {
            "number": alert.number,
            "rule_id": alert.rule_id,
            "rule_description": alert.rule_description,
            "severity": alert.severity,
            "path": alert.path,
            "url": f"https://github.com/{repo}/security/code-scanning/{alert.number}",
        }
    return request


def _ensure_alert_key_question(
    proposal: RefinementProposal,
    alert: CodeScanningAlert | None,
    repo: str,
) -> RefinementProposal:
    """Add a key question covering the alert rule if not already present."""
    if alert is None or not alert.rule_description:
        return proposal
    url = f"https://github.com/{repo}/security/code-scanning/{alert.number}"
    has_qa = any(
        str(alert.number) in qa.question
        or (alert.rule_description and alert.rule_description in qa.answer)
        for qa in proposal.key_questions
    )
    if has_qa:
        return proposal
    alert_qa = QuestionAnswer(
        question=f"Which rule does alert {alert.number} report, and what does it require?",
        answer=(
            f"Alert {alert.number} reports {alert.rule_id} at {alert.severity} "
            f"severity on `{alert.path}`. The rule requires {alert.rule_description}."
        ),
        kind="decision",
        sources=[url],
    )
    return proposal.model_copy(update={"key_questions": [*proposal.key_questions, alert_qa]})


def _proposal_cycle(
    store: RoadmapStore,
    item: Item,
    blockers: tuple[int, ...],
    tree: ItemTree,
    graph: DependencyGraph | None,
) -> tuple[int, ...] | None:
    """The dependency cycle of `item` from `blockers` (its new proposal's open blockers) and the
    open blockers of the round, or None when `blockers` is empty or leads no path back (#6515)."""
    if not blockers:
        return None
    held = graph if graph is not None else DependencyGraph.of(store.open_items(), tree=tree)
    return held.with_edges(item.number, blockers).cycle_of(item.number)


def _reply_outcome(raw: Any) -> RefinementProposal | CannotBuild:
    """Return the validated proposal or cannot-build verdict from a structured refine reply (#7266)."""
    reply = raw if isinstance(raw, RefineReply) else RefineReply.model_validate(raw)
    if reply.cannot_build is not None:
        return reply.cannot_build
    if reply.proposal is not None:
        return reply.proposal
    raise ValidationError("RefineReply missing both proposal and cannot_build.")


def _stop_reason_name(stopped: InvestigationStopped | None, traces: Sequence[Any]) -> str | None:
    """Short identifier of why investigation stopped, or None when it did not stop (#7266)."""
    for trace in reversed(traces):
        if getattr(trace, "stop_reason", None) is not None:
            return str(trace.stop_reason)
    return stopped.reason if stopped is not None else None


def _cannot_build_refined(
    round_: RoundInput, draft: RoundDraft, cannot_build: CannotBuild, judge: JudgeVerdict | None
) -> RefinedItem:
    """Build a `RefinedItem` for a cannot-build verdict without writing any proposal (#7266)."""
    current_body, allowed_urls = round_.body, set(draft.allowed_urls)
    seen_body_hash, seen_section_hash = body_hashes(current_body)
    clean_reason = sanitize_text(_joined(cannot_build.reason), allowed_urls)
    clean_evidence = sanitize_text(_joined(cannot_build.evidence), allowed_urls)
    if cannot_build.agent_command:
        clean_commands = tuple(
            sanitize_text(cmd, allowed_urls) for cmd in cannot_build.agent_command
        )
        formatted_commands = "\n".join(
            f"{index}. `{cmd}`" for index, cmd in enumerate(clean_commands, 1)
        )
        comment = MESSAGES.roadmap.refine_agent_commands_comment.format(
            marker=CONST_ROADMAP_REFINE_COMMENT_MARKER,
            commands=formatted_commands,
            reason=clean_reason,
            evidence=clean_evidence,
        )
        step = NextStep.AGENT
        details: tuple[str, ...] = (*clean_commands, clean_reason)
    else:
        comment = MESSAGES.roadmap.refine_cannot_build_comment.format(
            marker=CONST_ROADMAP_REFINE_COMMENT_MARKER,
            reason=clean_reason,
            evidence=clean_evidence,
        )
        step = NextStep.PERSON
        details = (clean_reason, clean_evidence)
    return RefinedItem(
        item=round_.item,
        proposal=RefinementProposal(problem_statement="", existing_tool=""),
        open_questions=[],
        is_ready=False,
        needs_split=False,
        reason_comment=comment,
        new_body=current_body,
        body_hash=seen_body_hash,
        section_hash=seen_section_hash,
        next_step=step,
        step_details=details,
        read_body_hash=hash_text(current_body),
        read_at=round_.read_at,
        judge=judge,
        context_before=round_.context_before,
        context_after=round_.context_after,
        tool_calls=draft.tool_calls,
        cannot_build=cannot_build,
    )


def _finish_cannot_build(
    round_: RoundInput, draft: RoundDraft, cannot_build: CannotBuild, review: RoundReview
) -> RefinedItem:
    """The result of a reviewed `cannot_build` verdict: a job failure when the review refused it,
    else the wait that the verdict asks for (#8934)."""
    if not review.findings:
        return _cannot_build_refined(round_, draft, cannot_build, review.verdict)
    item, current_body = round_.item, round_.body
    raw_refusal = _refusal(review.findings)
    seen_body_hash, seen_section_hash = body_hashes(current_body)
    tries, step, maybe_refusal = _resolve_tries(item, seen_body_hash, raw_refusal)
    refusal = maybe_refusal if maybe_refusal is not None else raw_refusal
    line = _failure_line(refusal, tries, extended=step is NextStep.RETRY)
    return RefinedItem(
        item=item,
        proposal=RefinementProposal(problem_statement="", existing_tool=""),
        open_questions=[],
        is_ready=False,
        needs_split=False,
        reason_comment=None,
        new_body=current_body,
        body_hash=seen_body_hash,
        section_hash=seen_section_hash,
        next_step=step,
        step_details=(line,),
        judge=review.verdict,
        failure=refusal,
        tries=tries,
        read_body_hash=hash_text(current_body),
        record_only=True,
        read_at=round_.read_at,
        context_before=round_.context_before,
        context_after=round_.context_after,
        tool_calls=draft.tool_calls,
        stop_reason=draft.stop_reason,
    )


def _comment_urls(comments: Sequence[IssueComment]) -> frozenset[str]:
    """The URLs that the trusted comments of the item name. They allow no fetch: the counter of
    `fetch_page` uses them to tell a refused URL from a comment from any other (#9212)."""
    return named_urls(*(comment.body for comment in trusted_replies(comments)))


def _fetch_cited_body_urls(
    proposal: RefinementProposal,
    body_pages: PageFetch | None,
    allowed_urls: set[str],
    files: BlobReader,
    *,
    attempted: set[str],
) -> None:
    """Fetch named body URLs cited by unverified `fact` answers before marking `(missing verified
    source)`, up to `CONST_ROADMAP_PAGE_FETCH_MAX` using a separate `PageFetch` budget (#8470)."""
    if body_pages is None:
        return
    for qa in proposal.key_questions:
        if qa.kind != "fact" or any(_is_valid_source(s, allowed_urls, files) for s in qa.sources):
            continue
        for src in qa.sources:
            key = normalize_url(src.strip())
            if key not in body_pages.named or _url_allowed(src, allowed_urls) or key in attempted:
                continue
            if body_pages.fetches >= CONST_ROADMAP_PAGE_FETCH_MAX:
                return
            attempted.add(key)
            outcome = body_pages.page_of(src)
            if isinstance(outcome, PageText):
                allowed_urls.add(outcome.source_url)
                break


def _page_fetch(round_: RoundInput) -> PageFetch | None:
    """A page reader with a budget of its own, or None when the round fetches no page (#3890)."""
    if not round_.web.fetch:
        return None
    return PageFetch(
        TOOLSET_REFINE,
        named=named_urls(round_.item.title, round_.body),
        comment_urls=_comment_urls(round_.comments),
    )


def _investigated_draft(
    round_: RoundInput,
    raw_proposal: RefinementProposal,
    *,
    alert_urls: set[str],
    source: Path,
    investigator: Any,
    files: BlobReader,
) -> RoundDraft:
    """The draft of `raw_proposal`: the proposal itself, or the reply of `_investigate` when the
    checks leave a question open that its tools can settle (#2398, #7266). `files` reads the cited
    files of the item in one `git cat-file --batch` process and keeps them (#9476)."""
    from devops_cli.roadmap.agent_run import tool_counts_by_run

    item, web = round_.item, round_.web
    allowed_urls: set[str] = set(alert_urls)
    body_pages, pages = _page_fetch(round_), _page_fetch(round_)
    attempted_body_urls: set[str] = set()
    _fetch_cited_body_urls(
        raw_proposal, body_pages, allowed_urls, files, attempted=attempted_body_urls
    )
    proposal, open_questions = round_.validated(raw_proposal, allowed_urls, source, files)
    tools = InvestigationTools(
        source=source,
        sha=round_.sha,
        web=web.on,
        pages=pages,
        allowed_urls=set(allowed_urls),
        research=research_ask(pages, TOOLSET_REFINE),
    )
    stopped: InvestigationStopped | None = None
    traces: list[Any] = []
    reply = RefineReply(proposal=raw_proposal)
    if needs_investigation(proposal, open_questions) or judge_findings_need_facts(
        round_.request.get("judge_findings") or ()
    ):
        revised = _investigate(
            item,
            round_.repo,
            round_.request,
            raw_proposal,
            proposal,
            open_questions,
            tools,
            investigator,
            traces=traces,
        )
        if isinstance(revised, InvestigationStopped):
            stopped = revised
        elif isinstance(revised, CannotBuild):
            reply = RefineReply(cannot_build=revised)
            allowed_urls = tools.allowed_urls | alert_urls
        else:
            reply = RefineReply(proposal=revised)
            allowed_urls = tools.allowed_urls | alert_urls
            _fetch_cited_body_urls(
                revised, body_pages, allowed_urls, files, attempted=attempted_body_urls
            )
    return RoundDraft(
        reply=reply,
        allowed_urls=frozenset(allowed_urls),
        stopped=stopped,
        stop_reason=_stop_reason_name(stopped, traces),
        searched=tuple(tools.searched),
        tool_calls=tuple(
            (run_idx, tuple(sorted(counts.items())))
            for run_idx, counts in sorted(tool_counts_by_run(traces).items())
        ),
    )


def _review_pulls(
    round_: RoundInput,
    proposal: RefinementProposal | None,
    cannot_build: CannotBuild | None,
    source: Path,
    files: BlobReader,
) -> dict[int, PullRequestFiles]:
    """The files of the pull requests that the input of the review names, read from GitHub before
    the review runs (#3447, #10265)."""
    if not round_.repo:
        return {}
    from devops_cli.roadmap.refine.refine_judge import judge_pull_files
    from devops_cli.roadmap.stage.stage_pull_files import session_pull_reads

    return judge_pull_files(
        round_.item,
        round_.body,
        proposal,
        source,
        unchanged=is_unchanged(round_.item, round_.body),
        repo=round_.repo,
        sha=round_.sha,
        pull_reads=session_pull_reads,
        cannot_build=cannot_build,
        alert=round_.alert,
        replies=round_.comments,
        files=files,
    )


def cached_comments_reader(
    store: RoadmapStore, all_comments: dict[int, list[IssueComment]] | None
) -> Callable[[int], list[IssueComment]]:
    """Return a cached raw comment reader scoped to the current round."""
    cache_map = all_comments if all_comments is not None else {}

    def _read(number: int) -> list[IssueComment]:
        if number not in cache_map:
            cache_map[number] = store.comments_on(number)
        return cache_map[number]

    return _read


def _resolve_release_block(
    store: RoadmapStore,
    item: Item,
    proposal: RefinementProposal,
    open_questions: Sequence[str],
    blockers: tuple[BlockerRef, ...],
    cycle: tuple[int, ...] | None,
    *,
    repo: str,
    comments_of: Callable[[int], Sequence[IssueComment]],
    body_live_releases: Sequence[_ReleaseLiveState],
    now: datetime | None = None,
) -> tuple[RefinementProposal, tuple[BlockerRef, ...], str | None]:
    """Resolve any own-repository release wait in `proposal.suspected_block` (#8454)."""
    if open_questions or not proposal.fits_one_pr or blockers or cycle is not None:
        resolved = () if (open_questions or blockers) else body_live_releases
        tag = ",".join(dict.fromkeys(state.tag for state in resolved)) or None
        return proposal, blockers, tag
    suspected = _suspected_block(proposal)
    if suspected is None:
        tag = ",".join(dict.fromkeys(state.tag for state in body_live_releases)) or None
        return proposal, blockers, tag
    waiting_rel, live_releases = _suspected_block_release_states(
        store,
        suspected,
        item.number,
        repo=_repo_from_item(item, repo),
        comments_of=comments_of,
    )
    if waiting_rel:
        return proposal, tuple(waiting_rel), None
    at = (now or datetime.now(UTC)).astimezone(UTC)
    wait_active = proposal.wait_until is not None and proposal.wait_until.astimezone(UTC) > at
    updated = (
        proposal.model_copy(update={"suspected_block": None})
        if (live_releases and not wait_active)
        else proposal
    )
    resolved_states: Sequence[_ReleaseLiveState] = live_releases or body_live_releases
    tag = ",".join(dict.fromkeys(state.tag for state in resolved_states)) or None
    return updated, blockers, tag


def _suspected_repository_blockers(
    proposal: RefinementProposal,
    item: Item,
    *,
    repo: str,
    reads: BlockerReads,
) -> tuple[BlockerRef, ...]:
    """The open issues of another `service.repos` repository that `proposal.suspected_block` names,
    in the order of its text (#9123). A reference to this repository, a closed issue, and a
    reference to a repository outside `service.repos` name no blocker, and the last one sends no
    request (`BlockerReads.is_open`)."""
    suspected = _suspected_block(proposal)
    if suspected is None:
        return ()
    refs = _wait_issue_refs(
        suspected,
        item.number,
        repo=_repo_from_item(item, repo),
        service_repos=reads.service_repos,
    )
    blockers: list[BlockerRef] = []
    for ref in refs:
        parsed = _parse_issue_ref(ref)
        if parsed is not None and parsed[0] is not None and reads.is_open(ref):
            blockers.append(ref)
    return tuple(blockers)


def _active_adr_conflict(item: Item, body: str) -> tuple[str, str] | None:
    """Return `(adr, option)` when `item` records an ADR conflict matching `body` (#5514)."""
    raw = item.job_record.get(AlternativesRecordKey.ADR_CONFLICT)
    if not raw:
        return None
    outside, _ = extract_section_and_outside(
        body, CONST_ROADMAP_ALTERNATIVES_START_MARKER, CONST_ROADMAP_ALTERNATIVES_END_MARKER
    )
    person_body = extract_section_and_outside(outside)[0]
    if item.job_record.get(AlternativesRecordKey.BODY_HASH) != hash_text(person_body):
        return None
    try:
        payload = json.loads(raw)
    except ValueError:
        return None
    if not isinstance(payload, Mapping):
        return None
    adr_text = str(payload.get("adr", "")).strip()
    option_text = str(payload.get("option", "")).strip()
    if not adr_text or not option_text:
        return None
    return adr_text, option_text


def _adr_conflict_edit(item: Item, current_body: str) -> RefinedItem | None:
    """Return an early `NextStep.EDIT` result when `adr_conflicts` is `on` and active (#5514)."""
    if load_settings().roadmap.alternatives.adr_conflicts != "on":
        return None
    conflict = _active_adr_conflict(item, current_body)
    if conflict is None:
        return None
    adr_text, rejected_option = conflict
    seen_body_hash, seen_section_hash = body_hashes(current_body)
    detail = f"ADR {adr_text} rejected option: {rejected_option}."
    return RefinedItem(
        item=item,
        proposal=RefinementProposal(problem_statement="", existing_tool=""),
        open_questions=[],
        is_ready=False,
        needs_split=False,
        reason_comment=step_comment(item, NextStep.EDIT, (detail,)),
        new_body=current_body,
        body_hash=seen_body_hash,
        section_hash=seen_section_hash,
        next_step=NextStep.EDIT,
        step_details=(detail,),
        read_body_hash=hash_text(current_body),
        read_at=datetime.now(UTC),
    )


def _early_result(item: Item, current_body: str, *, on: bool) -> RefinedItem | None:
    """The result of a round that needs no model call: the wait for a confirmed ADR conflict, or
    else the wait for the alternatives check (#9646)."""
    return _adr_conflict_edit(item, current_body) or alternatives_wait(item, current_body, on=on)


def alternatives_wait(item: Item, current_body: str, *, on: bool) -> RefinedItem | None:
    """The early result of a round that waits for the alternatives check, with no model call, or
    None (#9646). The wait holds when the check is `on` for the repository and the item holds no
    recorded check: `due_jobs` makes both jobs due in one pass, so a proposal made now ends in the
    same wait. A repository with the check off never waits. A failed check leaves no verdict, so
    the wait holds until the job's retry records one (`alternatives_retry.retry_delay`). The
    item's section and body stay as they are."""
    if alternatives_gate(recorded_check(item, current_body), on=on):
        return None
    seen_body_hash, seen_section_hash = body_hashes(current_body)
    step = NextStep.ALTERNATIVES
    repeated = not _result_changed(item, current_body, current_body, step, None)
    return RefinedItem(
        item=item,
        proposal=RefinementProposal(problem_statement="", existing_tool=""),
        open_questions=[],
        is_ready=False,
        needs_split=False,
        reason_comment=None if repeated else step_comment(item, step, ()),
        new_body=current_body,
        body_hash=seen_body_hash,
        section_hash=seen_section_hash,
        next_step=step,
        repeated=repeated,
        read_body_hash=hash_text(current_body),
        read_at=datetime.now(UTC),
    )


def _frame_comments_for_check(
    store: RoadmapStore,
    item: Item,
    comments: list[IssueComment],
    check: RecordedCheck | None,
) -> list[IssueComment]:
    """Comments of a linked frame item when `check` proposes a covering tool."""
    if check is None or check.verdict is not Verdict.COVERS or not check.tool:
        return []
    frame_number = linked_frame_item(comments)
    if frame_number is None or frame_number == item.number:
        return []
    return _frame_comments(store, item.number, comments, frame_number)


def _repository_dependencies(
    current_body: str, service_repos: Collection[str] | None
) -> tuple[str, ...]:
    """Repository dependency tokens declared outside refine sections (#6519)."""
    return tuple(
        ref
        for ref in body_dependencies(current_body, service_repos=service_repos)
        if isinstance(ref, str)
    )


def _effective_paths(
    tracked_paths: Collection[str] | None, source: Path, sha: str
) -> Collection[str]:
    """Paths tracked in `source` at `sha`, or caller-supplied `tracked_paths`."""
    if tracked_paths is not None:
        return tracked_paths
    from devops_cli.roadmap.plan_read import tree_files

    return frozenset(tree_files(source, sha, operation=_TREE_OPERATION))


# ── The Stages of a Round ─────────────────────────────────────────────────────
#
# `refine_one_item` runs five stages in order, and each stage gives the next one a value that JSON
# can hold. `read_round`, `decide_round` and `finish_round` read GitHub and ask no model.
# `draft_round` and `review_round` ask the model and get no store, so they send no request to
# GitHub. The refine unit runs each stage in a container of its own (`refine_phases`, #10265).


@dataclass(frozen=True)
class RoundInput:
    """What a round reads of GitHub for `item` before its first model call: the body, the
    `request` of the proposal model, the trusted `comments` with the time `read_at` of their read,
    and the reads that the checks of the reply use again (#10265)."""

    item: Item
    repo: str
    sha: str
    body: str
    request: dict[str, Any]
    read_at: datetime
    web: WebSearch = field(default_factory=lambda: WebSearch())
    known: KnownItems = field(default_factory=lambda: KnownItems())
    comments: list[IssueComment] = field(default_factory=list)
    alert: CodeScanningAlert | None = None
    covers: CoversQuestion | None = None
    answer: OwnerAnswer | None = None
    body_releases: tuple[_ReleaseLiveState, ...] = ()
    context_before: int = 0
    context_after: int = 0

    @cached_property
    def resolved(self) -> ResolvedInputs:
        """What the resolve job recorded for the item (#4806)."""
        return parse_resolve_inputs(self.item, self.comments)

    @cached_property
    def answered_hashes(self) -> set[str]:
        """The hashes of the questions that the round asks no more."""
        return _answered_hashes_for(self.resolved, self.answer)

    def validated(
        self,
        raw: RefinementProposal,
        allowed_urls: Collection[str],
        source: Path,
        files: BlobReader,
    ) -> tuple[RefinementProposal, list[str]]:
        """The checked proposal of `raw` and its open questions (`validate_proposal`)."""
        return validate_proposal(
            raw,
            self.body,
            set(allowed_urls),
            source,
            self.sha,
            self.known,
            self.covers,
            resolved=self.resolved,
            comments=self.comments,
            answered_hashes=self.answered_hashes,
            files=files,
        )


@dataclass(frozen=True)
class RoundDraft:
    """What the proposal model and the investigation gave for a round: the last `reply` before the
    checks of code, the URLs that the tools returned, how the investigation stopped, and the calls
    of its tools (#2398, #10265)."""

    reply: RefineReply
    allowed_urls: frozenset[str] = frozenset()
    stopped: InvestigationStopped | None = None
    stop_reason: str | None = None
    searched: tuple[str, ...] = ()
    tool_calls: tuple[tuple[int, tuple[tuple[str, int], ...]], ...] = ()
    design_secret: SecretMatch | None = None


@dataclass(frozen=True)
class RoundDecision:
    """What the checks of code say of a draft before the review: the checked `proposal` with its
    open questions and blockers, or the `cannot_build` verdict. `reviewed` is set when the review
    must judge it, and `pulls` then holds the files of the pull requests that its input names.
    `parts` are the deferred parts to file when the review approves, and `refused_part` is why one
    of them has no place (#10265)."""

    proposal: RefinementProposal
    open_questions: list[str] = field(default_factory=list)
    cannot_build: CannotBuild | None = None
    blockers: tuple[BlockerRef, ...] = ()
    cycle: tuple[int, ...] | None = None
    release_tag: str | None = None
    reviewed: bool = False
    pulls: dict[int, PullRequestFiles] = field(default_factory=dict)
    parts: tuple[DeferralPart, ...] = ()
    refused_part: str | None = None


@dataclass(frozen=True)
class RoundReview:
    """The verdict of `refine_judge` and its open findings, or no verdict when no review ran."""

    verdict: JudgeVerdict | None = None
    findings: tuple[str, ...] = ()


def read_round(
    store: RoadmapStore,
    item: Item,
    *,
    repo: str,
    source: Path,
    sha: str,
    web: WebSearch,
    max_context_tokens: int,
    frames: Mapping[str, Item],
    actor: str | None,
    comments_of: Callable[[int], list[IssueComment]],
    reads: BlockerReads,
    files: BlobReader,
) -> RefinedItem | RoundInput:
    """Read GitHub and the clone for one item, and give the input of the proposal model, or the
    result of a round that needs no model call (`_early_result`). The item can come from an older
    listing, so it takes the body of this read: the store writes a new body only over the body of
    the item (#11968)."""
    current_body = store.read_issue_body(item.number)
    item = item.model_copy(update={"body": current_body})
    if (early := _early_result(item, current_body, on=web.on)) is not None:
        return early
    ctx = collect_context(source, sha, current_body, max_tokens=max_context_tokens, files=files)
    alert = _item_alert(item, current_body, repo)
    # Only the comments of trusted authors reach the model (#3502). The time of the read starts the
    # wait of a round that posts no comment (#6196).
    read_at = datetime.now(UTC)
    comments = trusted_replies(store.comments_on(item.number))
    _, body_releases = _suspected_block_release_states(
        store,
        _suspected_block_text(current_body),
        item.number,
        repo=_repo_from_item(item, repo),
        comments_of=comments_of,
    )
    check = recorded_check(item, current_body)
    covers = covers_question(
        check,
        comments,
        frame_comments=_frame_comments_for_check(store, item, comments, check),
        actor=actor,
        title=item.title,
        body=current_body,
        tool_name=item.job_record.get(AlternativesRecordKey.TOOL_NAME) or "",
    )
    resolved = parse_resolve_inputs(item, comments)
    answer = owner_answer_of(
        store,
        item,
        frames=frames,
        actor=actor,
        comments_on=partial(_frame_comments, store, item.number, comments),
    )
    request = _proposal_request(
        item,
        current_body,
        comments,
        _stage_return(item, comments),
        check,
        covers,
        answer,
        store,
        ctx,
        alert,
        repo,
        resolved=resolved,
        resolved_hashes=_answered_hashes_for(resolved, answer),
        release_states=body_releases,
        hook_stages=_hook_stages(source, sha, files=files),
    )
    return RoundInput(
        item=item,
        repo=repo,
        sha=sha,
        body=current_body,
        request=request,
        read_at=read_at,
        web=web,
        known=KnownItems.of(store, current_body),
        comments=comments,
        alert=alert,
        covers=covers,
        answer=answer,
        body_releases=tuple(body_releases),
        context_before=getattr(ctx, "before", 0),
        context_after=getattr(ctx, "after", 0),
    )


def _draft_secret(round_: RoundInput, draft: RoundDraft) -> SecretMatch | None:
    """The first changed line and mask label of the rendered design section, or None (#11860)."""
    if draft.reply.cannot_build is not None:
        return None
    proposal = draft.reply.proposal
    if proposal is None:
        return None
    section = render_proposal_section(proposal, [], round_.sha, set(draft.allowed_urls))
    return find_secret(section)


def _with_secret_finding(request: dict[str, Any], match: SecretMatch) -> dict[str, Any]:
    """`request` with the secret retry message added to its `judge_findings` (#11860)."""
    finding = MESSAGES.roadmap.refine_secret_retry.format(line=match.line, label=match.label)
    return {
        **request,
        "judge_findings": [*request.get("judge_findings", ()), finding],
    }


def _draft_call(
    round_: RoundInput,
    *,
    source: Path,
    client: LLMClient | Any,
    investigator: Any = None,
    files: BlobReader | None = None,
) -> RoundDraft:
    """Ask the proposal model one time, and investigate what its proposal leaves open (#2398)."""
    files = BlobReader(source, round_.sha) if files is None else files
    alert_urls = _alert_urls(round_.alert, round_.repo)
    outcome = _reply_outcome(
        client.chat_structured(
            _prompt("roadmap_refine_proposal.md"),
            json.dumps(round_.request, ensure_ascii=False, indent=1),
            RefineReply,
            max_retries=_REPLY_RETURNS,
        )
    )
    if isinstance(outcome, CannotBuild):
        return RoundDraft(RefineReply(cannot_build=outcome), frozenset(alert_urls))
    return _investigated_draft(
        round_,
        _ensure_alert_key_question(outcome, round_.alert, round_.repo),
        alert_urls=alert_urls,
        source=source,
        investigator=investigator,
        files=files,
    )


def draft_round(
    round_: RoundInput,
    *,
    source: Path,
    client: LLMClient | Any,
    investigator: Any = None,
    files: BlobReader | None = None,
) -> RoundDraft:
    """Ask the proposal model, and investigate what its proposal leaves open (#2398). It asks one
    more time when the secret mask changes the rendered design section (#11860)."""
    files = BlobReader(source, round_.sha) if files is None else files
    first = _draft_call(
        round_, source=source, client=client, investigator=investigator, files=files
    )
    match = _draft_secret(round_, first)
    if match is None:
        return first
    retry_round = replace(round_, request=_with_secret_finding(round_.request, match))
    second = _draft_call(
        retry_round, source=source, client=client, investigator=investigator, files=files
    )
    return replace(second, design_secret=_draft_secret(round_, second))


def _design_secret_edit(round_: RoundInput, draft: RoundDraft) -> RefinedItem:
    """The result of a round whose design replies all fail the secret check (#11860)."""
    match = draft.design_secret
    if match is None:
        raise ValidationError("_design_secret_edit requires a design secret match")
    detail = MESSAGES.roadmap.refine_secret_line.format(
        where="design section", line=match.line, label=match.label
    )
    seen_body_hash, seen_section_hash = body_hashes(round_.body)
    return RefinedItem(
        item=round_.item,
        proposal=RefinementProposal(problem_statement="", existing_tool=""),
        open_questions=[],
        is_ready=False,
        needs_split=False,
        reason_comment=step_comment(round_.item, NextStep.EDIT, (detail,)),
        new_body=round_.body,
        body_hash=seen_body_hash,
        section_hash=seen_section_hash,
        next_step=NextStep.EDIT,
        step_details=(detail,),
        read_body_hash=hash_text(round_.body),
        owner_answer=round_.answer,
        read_at=round_.read_at,
        context_before=round_.context_before,
        context_after=round_.context_after,
        tool_calls=draft.tool_calls,
        resolve_answers_hash=resolve_answers_hash_of(round_.item),
    )


def decide_round(
    store: RoadmapStore,
    round_: RoundInput,
    draft: RoundDraft,
    *,
    source: Path,
    graph: DependencyGraph | None,
    open_numbers: Collection[int] | None,
    begin_work: Callable[[int], str | None] | None,
    comments_of: Callable[[int], list[IssueComment]],
    tracked_paths: Collection[str] | None,
    reads: BlockerReads,
    files: BlobReader,
) -> RefinedItem | RoundDecision:
    """Check the draft with code and with the state of the roadmap, and check the item out when a
    review must judge it, or give the result of a round whose job failed (#3632)."""
    item, current_body, repo = round_.item, round_.body, round_.repo
    paths = _effective_paths(tracked_paths, source, round_.sha)
    cannot_build = draft.reply.cannot_build
    raw = draft.reply.proposal or RefinementProposal(problem_statement="", existing_tool="")
    if cannot_build is not None:
        failure = _cannot_build_path_failure(cannot_build, paths)
        decision = RoundDecision(raw, cannot_build=cannot_build, reviewed=True)
    else:
        proposal, open_questions = round_.validated(raw, draft.allowed_urls, source, files)
        failure = _job_failure(
            proposal,
            open_questions,
            draft.stopped,
            draft.searched,
            round_.known.titled.unmatched,
            tracked_paths=paths,
            raw_block_paths=tuple(raw.block_paths),
            hook_stages=_hook_stages(source, round_.sha, files=files),
        )
        decision = RoundDecision(proposal, open_questions)
    if failure is not None:
        return replace(
            _failed_round(item, decision.proposal, decision.open_questions, current_body, failure),
            tool_calls=draft.tool_calls,
            stop_reason=draft.stop_reason,
        )
    if draft.design_secret is not None:
        return _design_secret_edit(round_, draft)
    if cannot_build is None:
        decision = _with_blockers(
            store,
            round_,
            decision,
            graph=graph,
            open_numbers=open_numbers,
            comments_of=comments_of,
            reads=reads,
        )
    if not decision.reviewed:
        return decision
    if begin_work is not None:
        begin_work(item.number)
    reviewed_proposal = None if cannot_build is not None else decision.proposal
    parts, refused_part = _deferral_parts(
        store, item, decision.proposal, repo=repo, urls=set(draft.allowed_urls)
    )
    return replace(
        decision,
        pulls=_review_pulls(round_, reviewed_proposal, cannot_build, source, files),
        parts=parts,
        refused_part=refused_part,
    )


def _with_blockers(
    store: RoadmapStore,
    round_: RoundInput,
    decision: RoundDecision,
    *,
    graph: DependencyGraph | None,
    open_numbers: Collection[int] | None,
    comments_of: Callable[[int], list[IssueComment]],
    reads: BlockerReads,
) -> RoundDecision:
    """`decision` with what holds the item back now: its open dependencies, a dependency cycle and
    a suspected block. A proposal that nothing holds back goes to the review."""
    item, repo, open_questions = round_.item, round_.repo, decision.open_questions
    tree = graph.tree if graph is not None else ItemTree(store.items)
    open_nums = (
        open_numbers
        if open_numbers is not None
        else (graph.open_numbers if graph is not None else {it.number for it in store.open_items()})
    )
    blockers = _open_dependencies(
        open_nums,
        decision.proposal,
        item,
        tree,
        repository_dependencies=_repository_dependencies(round_.body, reads.service_repos),
        reads=reads,
    )
    cycle = _proposal_cycle(store, item, own_blockers(blockers), tree, graph)
    proposal, effective_blockers, release_tag = _resolve_release_block(
        store,
        item,
        decision.proposal,
        open_questions,
        blockers,
        cycle,
        repo=repo,
        comments_of=comments_of,
        body_live_releases=round_.body_releases,
    )
    # A suspected block that names an open issue of another `service.repos` repository is a
    # blocker, so only its close ends the wait and the round asks no owner question (#9123).
    named = _suspected_repository_blockers(proposal, item, repo=repo, reads=reads)
    effective_blockers = tuple(dict.fromkeys([*effective_blockers, *named]))
    return replace(
        decision,
        proposal=proposal,
        blockers=effective_blockers,
        cycle=cycle,
        release_tag=release_tag,
        # The alternatives gate (#2951) already held at the start of the round: `alternatives_wait`
        # returned early for an item with no check, so a proposal here has a check or no wait.
        reviewed=check_ready(proposal, open_questions, effective_blockers, cycle=cycle),
    )


def review_round(
    round_: RoundInput,
    decision: RoundDecision,
    *,
    source: Path,
    verifier: Callable[[], StageClient],
    files: BlobReader | None = None,
) -> RoundReview:
    """Run `refine_judge` for a Ready proposal or a `cannot_build` verdict, sharing `files` for the
    ADR reads (#8934, #10947). It reads the clone at `source` and no roadmap."""
    if not decision.reviewed:
        return RoundReview()
    from devops_cli.roadmap.refine.refine_judge import judge

    files = BlobReader(source, round_.sha) if files is None else files
    verdict, findings = judge(
        verifier,
        round_.item,
        round_.body,
        None if decision.cannot_build is not None else decision.proposal,
        source,
        unchanged=is_unchanged(round_.item, round_.body),
        repo=round_.repo,
        sha=round_.sha,
        adr_index=_collect_adr_index(source, round_.sha, files=files),
        cannot_build=decision.cannot_build,
        alert=round_.alert,
        replies=round_.comments,
        pulls=decision.pulls,
        files=files,
    )
    return RoundReview(verdict, findings)


def finish_round(
    store: RoadmapStore,
    round_: RoundInput,
    draft: RoundDraft,
    decision: RoundDecision,
    review: RoundReview,
    *,
    source: Path,
    frames: Mapping[str, Item],
    plan_part: DeferralPlanner,
    service_repos: Collection[str] | None,
    files: BlobReader,
) -> RefinedItem:
    """The result of a round that code decided and the review judged, with the intake plan of each
    deferred part of a Ready item."""
    if decision.cannot_build is not None:
        return _finish_cannot_build(round_, draft, decision.cannot_build, review)
    item, current_body, repo = round_.item, round_.body, round_.repo
    proposal, open_questions = decision.proposal, decision.open_questions
    allowed_urls = set(draft.allowed_urls)
    is_ready = review.verdict is JudgeVerdict.APPROVED
    step, model_details, blocked_by = next_step_of(
        proposal,
        open_questions,
        decision.blockers,
        is_ready=is_ready,
        cycle=decision.cycle,
    )
    refusal: JobFailure | None = None
    tries = 0
    if review.findings:
        # The review refused the item: a job failure, so the next round refines it again with the
        # findings, and no comment asks a person (#4798). At or above the soft cap, extend while
        # open findings fall, up to the hard ceiling (#4867).
        raw_refusal = _refusal(review.findings)
        tries, step, refusal = _resolve_tries(item, body_hashes(current_body)[0], raw_refusal)
        model_details, blocked_by = (), ()
    deferred: tuple[PlannedDeferral, ...] = ()
    refused = decision.refused_part if is_ready else None
    if is_ready and refused is None:
        deferred, refused = _plan_deferrals(store, decision.parts, repo=repo, plan_part=plan_part)
    if refused is not None:
        is_ready, step, model_details = False, NextStep.PERSON, (refused,)
    # The details hold the model's text, which the report shows as the points of the next step:
    # sanitized like the section, on one line each (#1758). Each goes on its line first, so its
    # code is the code that the report shows (#2525). No comment holds them (#6196).
    details = tuple(sanitize_text(" ".join(d.split()), allowed_urls) for d in model_details)
    if refusal is not None:
        details = (_failure_line(refusal, tries, extended=step is NextStep.RETRY),)
    # The paths are the cause of a block: an open dependency or a suspected block (#2005).
    blocked = bool(blocked_by) or _suspected_block(proposal) is not None
    block_paths = tuple(proposal.block_paths) if blocked else ()

    # The section holds the result of the round: the refusal of a deferred part is one of its open
    # questions, and it names the new items that the record holds (#6196).
    shown = [*open_questions, refused] if refused is not None else open_questions
    moved = _recorded_deferral_refs(item, repo=repo)
    rendered_section = render_proposal_section(
        proposal,
        shown,
        round_.sha,
        allowed_urls,
        block_paths=block_paths,
        deferred=moved,
        cycle=decision.cycle,
        owner_decisions=_resolved_owner_decisions(
            proposal, round_.resolved, files, round_.comments
        ),
        repository_dependencies=_repository_dependencies(current_body, service_repos),
    )
    # A block that the text outside leaves open gets its close before the section, so the markers
    # stay HTML blocks of their own and the next round finds the section (#6627)
    outside, _ = extract_section_and_outside(current_body)
    new_body = close_open_block(outside.rstrip()) + "\n\n" + rendered_section

    if len(new_body) > CONST_ROADMAP_REFINE_MAX_BODY_CHARS:
        return _too_big_round(round_, decision)

    # The stage job reads an item only when `redact_text` leaves its title and body unchanged
    # (#11860). The selection holds back an item whose title fails (`_title_wait`), so this check
    # reads the assembled body: the text of the issue with the new section.
    if is_ready and (secret := find_secret(new_body)) is not None:
        detail = MESSAGES.roadmap.refine_secret_line.format(
            where="body", line=secret.line, label=secret.label
        )
        is_ready = False
        step = NextStep.EDIT
        blocked_by = ()
        details = (sanitize_text(detail, allowed_urls),)
        deferred = ()

    # One comment gives the next step; a Ready item refine finds not ready goes back to New (#1515).
    # A refusal of the review is a job failure, which writes no comment (#4798). A wait on a person
    # asks one owner question, which an older open item's frame answers (#3077). The comment posts
    # only when the result changed since the round before, or when the round files a part (#6196).
    question = None if refusal is not None else owner_question_of(item, step, details)
    holder = frame_holder(frames, item, question)
    frame = None if question is None else (holder or item).number
    parts = section_parts(step, shown, block_paths=block_paths, moved=bool(moved or deferred))
    comment = (
        None
        if refusal is not None
        else step_comment(item, step, details, parts=parts, holder=holder)
    )
    repeated = (
        comment is not None
        and not deferred
        and not _result_changed(item, current_body, new_body, step, frame)
    )

    s_hash = hash_text(
        rendered_section[
            len(CONST_ROADMAP_REFINE_START_MARKER) : -len(CONST_ROADMAP_REFINE_END_MARKER)
        ]
    )
    check = recorded_check(item, current_body)

    return RefinedItem(
        item=item,
        proposal=proposal,
        open_questions=open_questions,
        is_ready=is_ready,
        needs_split=not proposal.fits_one_pr,
        reason_comment=None if repeated else comment,
        new_body=new_body,
        body_hash=body_hashes(new_body)[0],
        section_hash=s_hash,
        next_step=step,
        step_details=details,
        blocked_by=blocked_by,
        block_paths=block_paths,
        alternatives_asked=check.tool if check and check.verdict is Verdict.COVERS else None,
        read_body_hash=hash_text(current_body),
        deferred=deferred,
        after_stage_return=_stage_return(item, round_.comments) is not None
        and is_unchanged(item, current_body),
        judge=review.verdict,
        failure=refusal,
        tries=tries,
        owner_question=question,
        owner_answer=round_.answer,
        frame=frame,
        repeated=repeated,
        read_at=round_.read_at,
        context_before=round_.context_before,
        context_after=round_.context_after,
        tool_calls=draft.tool_calls,
        resolve_answers_hash=resolve_answers_hash_of(item),
        release_tag=decision.release_tag,
        wait_until=proposal.wait_until if step is NextStep.DATE else None,
    )


def _too_big_round(round_: RoundInput, decision: RoundDecision) -> RefinedItem:
    """The round of an item whose new body is too big to write: only the record is written."""
    seen_body_hash, seen_section_hash = body_hashes(round_.body)
    too_big = f"new body would exceed {CONST_ROADMAP_REFINE_MAX_BODY_CHARS} characters"
    return RefinedItem(
        item=round_.item,
        proposal=decision.proposal,
        open_questions=decision.open_questions,
        is_ready=False,
        needs_split=not decision.proposal.fits_one_pr,
        reason_comment=None,
        new_body=round_.body,
        body_hash=seen_body_hash,
        section_hash=seen_section_hash,
        next_step=NextStep.EDIT,
        step_details=(too_big,),
        skip_reason=too_big,
        record_only=True,
        context_before=round_.context_before,
        context_after=round_.context_after,
    )


def refine_one_item(
    store: RoadmapStore,
    item: Item,
    *,
    repo: str,
    source: Path,
    sha: str,
    client: LLMClient | Any,
    web: WebSearch | None = None,
    investigator: Any = None,
    verifier: Callable[[], StageClient],
    max_context_tokens: int = CONST_ROADMAP_REFINE_CONTEXT_MAX_TOKENS,
    intake_model: IntakeModel | None = None,
    frames: Mapping[str, Item] | None = None,
    graph: DependencyGraph | None = None,
    actor: str | None = None,
    open_numbers: Collection[int] | None = None,
    begin_work: Callable[[int], str | None] | None = None,
    all_comments: dict[int, list[IssueComment]] | None = None,
    tracked_paths: Collection[str] | None = None,
    reads: BlockerReads | None = None,
) -> RefinedItem:
    """Refines one item in one process: the read, the draft of the model with the investigation of
    `web`'s search and the `investigator` model (#2398), the checks of code, the review of
    `refine_judge` with the client that `verifier` makes (#3502), and the result. The refine unit
    runs the same stages in the containers of its pod (#10265). A Ready proposal's deferred parts
    get an intake plan each, with `intake_model` (#2423). `frames` maps a question hash to the
    open item that holds its frame, so an item that asks one question links that frame (#3077).
    `actor` is the account that the run acts as, whose own comments answer no owner question, and
    the answer that a trusted person gave to the frame reaches the request of the item (#3077).
    `graph` is the declared dependencies of the open items of the round, which decides whether a
    cycle holds the item back, and which is read here when the caller gives none (#6449). `reads`
    gives the state of each blocker of another `service.repos` repository that the body or the
    suspected block of the proposal names, and one cache serves the selection (#6519, #9123)."""
    from devops_cli.roadmap.checkout import CheckoutJob, run_attempt

    reads = blocker_reads() if reads is None else reads
    comments_of = cached_comments_reader(store, all_comments)
    # One reader for the whole item: each cited file costs at most one git process (#9476).
    files = BlobReader(source, sha)
    round_ = read_round(
        store,
        item,
        repo=repo,
        source=source,
        sha=sha,
        web=web or WebSearch(),
        max_context_tokens=max_context_tokens,
        frames=frames or {},
        actor=actor,
        comments_of=comments_of,
        reads=reads,
        files=files,
    )
    if isinstance(round_, RefinedItem):
        return round_
    with ensure_agent_run_context("refine", item.number, run_attempt(item, CheckoutJob.REFINE)):
        draft = draft_round(
            round_, source=source, client=client, investigator=investigator, files=files
        )
        decision = decide_round(
            store,
            round_,
            draft,
            source=source,
            graph=graph,
            open_numbers=open_numbers,
            begin_work=begin_work,
            comments_of=comments_of,
            tracked_paths=tracked_paths,
            reads=reads,
            files=files,
        )
        if isinstance(decision, RefinedItem):
            return decision
        review = review_round(round_, decision, source=source, verifier=verifier, files=files)
        return finish_round(
            store,
            round_,
            draft,
            decision,
            review,
            source=source,
            frames=frames or {},
            plan_part=intake_planner(intake_model),
            service_repos=reads.service_repos,
            files=files,
        )


def _result_changed(
    item: Item, body: str, new_body: str, step: NextStep, frame: int | None
) -> bool:
    """Whether the result of a round on `item` differs from the one of the round before, which
    wrote the section of `body`: the next step, refine's section without its `checked-at` line
    (`_result_text`), or the item that holds the frame of the owner question (#6196)."""
    return (
        _recorded_step(item) is not step
        or _result_text(body) != _result_text(new_body)
        or _recorded_frame(item) != frame
    )


def _parse_deferred_ref(raw: str, *, item_repo: str = "") -> _DeferredRef | None:
    """Parse one `refine.deferred` entry: `<n>` for `item_repo`, or `<owner>/<name>#<n>`."""
    text = raw.strip()
    if not text:
        return None
    if text.isascii() and text.isdigit():
        return _DeferredRef(number=int(text))
    repo_text, sep, num_text = text.partition("#")
    if not (
        sep == "#" and num_text.isascii() and num_text.isdigit() and is_repository_name(repo_text)
    ):
        return None
    try:
        ref = RepoRef(repo_text)
    except ValidationError:
        return None
    if item_repo and ref == RepoRef(item_repo):
        return _DeferredRef(number=int(num_text))
    return _DeferredRef(number=int(num_text), repo=ref.display)


def _recorded_deferral_refs(item: Item, *, repo: str = "") -> list[_DeferredRef]:
    """The issues that refine filed for the deferred parts of `item` in earlier rounds."""
    recorded = item.job_record.get(RefineRecordKey.DEFERRED) or ""
    parsed = (_parse_deferred_ref(entry, item_repo=repo) for entry in recorded.split(","))
    return [entry for entry in parsed if entry is not None]


def _configured_repos() -> dict[str, str]:
    """Each entry of `service.repos` by the key of its repository."""
    return {
        ref.key: entry
        for entry in load_settings().service.repos
        if (ref := repo_ref_or_none(entry)) is not None
    }


@contextmanager
def deferred_store_for(
    store: RoadmapStore,
    target_repo: str,
    *,
    item_repo: str,
    cache: dict[str, RoadmapStore],
) -> Iterator[RoadmapStore]:
    """The store of `target_repo`, for calls inside the context: `store` for the repository of the
    item, else a store whose calls have a token of `target_repo`. The token of a refine pod names
    the repository of the item, and GitHub refuses with HTTP 403 its writes to an issue of another
    repository (#11230). A repository outside `service.repos` gets no token of its own: a
    collaborator can edit the recorded references, which the body of the item holds."""
    if not target_repo or (item_repo and RepoRef(target_repo) == RepoRef(item_repo)):
        yield store
        return
    key = RepoRef(target_repo).key
    if key not in cache:
        cache[key] = (
            store.of_repository(target_repo)
            if isinstance(store, UnitWrites)
            else get_roadmap_store(target_repo)
        )
    with token_repository_scope(target_repo if key in _configured_repos() else None):
        yield cache[key]


def _recorded_deferrals(
    store: RoadmapStore, item: Item, *, repo: str = ""
) -> list[tuple[_DeferredRef, str]]:
    """The reference and title of each issue that refine filed for a deferred part of `item`, also
    of an issue that holds no Priority yet: a write of its placement failed, and the intake of its
    repository places it (#11230)."""
    stores: dict[str, RoadmapStore] = {}
    found: list[tuple[_DeferredRef, str]] = []
    for ref in _recorded_deferral_refs(item, repo=repo):
        with deferred_store_for(store, ref.repo, item_repo=repo, cache=stores) as target_store:
            filed = target_store.issue(ref.number)
        if filed is not None:
            found.append((ref, filed.title))
    return found


def _joined(text: str) -> str:
    return " ".join(text.split())


def _deferral_dependencies(item: Item, part: DeferredPart, source_repo: str) -> str:
    """The `## Dependencies` block of a deferred `task` part, which holds the new issue until its
    source issue closes (#11481). A part of another type gets no block."""
    if commit_type(_joined(part.title)) != CONST_ROADMAP_TASK_TYPE:
        return ""
    ref = ref_text(f"{source_repo}#{item.number}" if source_repo else item.number)
    return f"\n\n## Dependencies\n\n- {ref}"


def _deferral_body(item: Item, part: DeferredPart, urls: set[str], *, source_repo: str = "") -> str:
    """Format the split issue body from structured `DeferredPart` fields with explicit headings (#8475, #8458)."""
    split_from = (
        MESSAGES.roadmap.refine_deferred_split_from_repo.format(
            repo=source_repo, number=item.number
        )
        if source_repo
        else MESSAGES.roadmap.refine_deferred_split_from.format(number=item.number)
    )
    dependencies = _deferral_dependencies(item, part, source_repo)
    problem = sanitize_text(part.problem.strip(), urls)
    why_deferred = sanitize_text(part.why_deferred.strip(), urls)
    criteria = "\n".join(
        f"- {sanitize_text(_joined(criterion), urls)}" for criterion in part.acceptance_criteria
    )
    return (
        f"{split_from}{dependencies}\n\n## Problem\n{problem}\n\n"
        f"## Why deferred\n{why_deferred}\n\n"
        f"## Acceptance criteria\n{criteria}"
    )


def _deferral_candidate(
    item: Item,
    part: DeferredPart,
    urls: set[str],
    apart: frozenset[int] = frozenset(),
    *,
    source_repo: str = "",
) -> NewCandidate:
    """The new issue of `part`: its text sanitized like the section, and a body that starts with
    the link to `item`. It has no `source`, so intake links no sub-issue and `item` stays a plain
    item that the stage job takes (#2423). Cross-repo parts link `<owner>/<name>#<n>` (#8458)."""
    title = sanitize_text(_joined(part.title), urls)
    body = _deferral_body(item, part, urls, source_repo=source_repo)
    return NewCandidate(title=title, body=body, apart=apart)


def _target_for_part(
    part: DeferredPart, *, item_repo: str, configured: Mapping[str, str]
) -> tuple[str | None, bool]:
    """Resolve `(target_repo, is_foreign)` for `part`, returning `(None, True)` when unconfigured."""
    if not part.repository or (item_repo and RepoRef(part.repository) == RepoRef(item_repo)):
        return item_repo, False
    key = RepoRef(part.repository).key
    if key not in configured:
        return None, True
    return configured[key], True


@dataclass(frozen=True)
class DeferralPart:
    """A deferred part that no earlier round filed: the new issue of it, and the repository that
    gets the issue, which `foreign` says is not the repository of the item (#2423, #8458)."""

    part: DeferredPart
    repo: str
    foreign: bool
    candidate: NewCandidate


# Gives the intake plan of a part from the store of its repository.
DeferralPlanner = Callable[["RoadmapStore", DeferralPart], IntakePlan]


def _deferral_parts(
    store: RoadmapStore, item: Item, proposal: RefinementProposal, *, repo: str, urls: set[str]
) -> tuple[tuple[DeferralPart, ...], str | None]:
    """The deferred parts of a Ready proposal that no earlier round filed, or the detail that
    keeps the item waiting on a person: a part whose repository is not in `service.repos`
    (#8458)."""
    if not proposal.deferred:
        return (), None
    recorded_refs = _recorded_deferral_refs(item, repo=repo)
    recorded = {
        (_joined(title), RepoRef(ref.repo).key if ref.repo else "")
        for ref, title in _recorded_deferrals(store, item, repo=repo)
    }
    configured = _configured_repos()
    parts: list[DeferralPart] = []
    for part in proposal.deferred:
        target_repo, is_foreign = _target_for_part(part, item_repo=repo, configured=configured)
        if target_repo is None:
            return (), MESSAGES.roadmap.refine_deferred_refused.format(
                title=sanitize_text(_joined(part.title), urls), repo=part.repository
            )
        if (_joined(part.title), RepoRef(target_repo).key if is_foreign else "") in recorded:
            continue
        apart = (
            frozenset(
                ref.number
                for ref in recorded_refs
                if ref.repo and RepoRef(ref.repo).key == RepoRef(target_repo).key
            )
            if is_foreign
            else frozenset((item.number, *(ref.number for ref in recorded_refs if not ref.repo)))
        )
        candidate = _deferral_candidate(
            item, part, urls, apart=apart, source_repo=repo if is_foreign else ""
        )
        parts.append(DeferralPart(part, target_repo, is_foreign, candidate))
    return tuple(parts), None


def _plan_deferrals(
    store: RoadmapStore, parts: Sequence[DeferralPart], *, repo: str, plan_part: DeferralPlanner
) -> tuple[tuple[PlannedDeferral, ...], str | None]:
    """The intake plan of each part, or the detail that keeps the item waiting on a person: a
    part that intake cannot place, or whose text looks like a secret (#2423)."""
    stores: dict[str, RoadmapStore] = {}
    planned: list[PlannedDeferral] = []
    for part in parts:
        title = part.candidate.title
        refused = MESSAGES.roadmap.refine_deferred_refused.format(title=title, repo=part.repo)
        try:
            with deferred_store_for(store, part.repo, item_repo=repo, cache=stores) as target:
                plan = plan_part(target, part)
        except SecurityError:
            return (), refused
        if any(decision.outcome is not Outcome.PLACE for decision in plan.decisions):
            return (), refused
        filed = part.part.model_copy(
            update={"title": title, "repository": part.repo if part.foreign else ""}
        )
        planned.append(PlannedDeferral(filed, plan))
    return tuple(planned), None


def intake_planner(model: IntakeModel | None) -> DeferralPlanner:
    """The planner that asks the intake model, which it builds only when a part exists (#2423)."""
    model_of = cache(lambda: model or build_intake_model())
    return lambda store, part: plan_intake(
        store, repo=part.repo, model=model_of(), new=part.candidate
    )


def _prompt(task: str) -> str:
    """The system prompt of a refine step: the step's task, then the keys of the reply."""
    return f"{load_task_prompt(task)}\n\n{load_task_prompt('roadmap_refine_reply.md')}"


def _investigate(
    item: Item,
    repo: str,
    request: dict[str, Any],
    first: RefinementProposal,
    proposal: RefinementProposal,
    open_questions: Sequence[str],
    tools: InvestigationTools,
    investigator: Any,
    *,
    traces: list[Any] | None = None,
) -> RefinementProposal | CannotBuild | InvestigationStopped:
    """The proposal or cannot-build verdict the investigation returns for `item`, or the stop when
    it ends with none.

    It gets the proposal request without the context, which its tools read, with the first
    proposal and the questions the validated `proposal` leaves open: the open questions and
    each decision with no verified source (#2398). The warning for a stop names `repo` and the
    reason, with no text of the model (#2562). The caller reads the stop (#3632).
    """
    from devops_cli.roadmap.agent_run import RunTrace

    unsourced = [
        f"{qa.question} {_DECISION_WITHOUT_SOURCE}"
        for qa in proposal.key_questions
        if qa.kind == "decision" and qa.answer.endswith(_PROPOSED)
    ]
    document = {key: value for key, value in request.items() if key != "context"} | {
        "proposal": first.model_dump(mode="json"),
        "open_questions": [*open_questions, *unsourced],
        "web_search": tools.web,
        "page_fetch": tools.pages is not None,
    }
    trace = RunTrace(row="refine", run_index=(len(traces) + 1) if traces is not None else 1)
    if traces is not None:
        traces.append(trace)
    revised = investigate(
        investigator or get_task_model("refine"),
        _prompt("roadmap_refine_investigation.md"),
        json.dumps(document, ensure_ascii=False, indent=1),
        tools,
        RefineReply,
        window=task_window("refine"),
        trace=trace,
        row="refine",
        toolset=TOOLSET_REFINE,
        record_metrics=True,
        name="refine_investigation",
    )
    if isinstance(revised, InvestigationStopped):
        logger.warning(
            MESSAGES.roadmap.refine_investigation_stopped.format(
                number=item.number,
                repo=repo,
                reason=(
                    revised.stop_reason
                    or MESSAGES.roadmap.run_stop_reason.format(
                        error=revised.reason, message=revised.message
                    )
                ),
            )
        )
        return revised
    return _reply_outcome(revised)


def stage_comment_text(body: str) -> str:
    """The text of a comment of the stage job without its markers, cut to the token cap of a
    reply: what a model reads of it (#3483, #3503)."""
    for marker in CONST_ROADMAP_STAGE_COMMENT_MARKERS:
        body = body.replace(marker, "")
    return truncate_to_token_limit(body.strip(), max_tokens=CONST_ROADMAP_REFINE_MAX_REPLY_TOKENS)


def _stage_evidence(returned: IssueComment | None) -> str | None:
    """The text of the comment of the stage job that returned the item, or None when the job
    returned no item (#3483)."""
    return None if returned is None else stage_comment_text(returned.body)


def _replies_for_model(
    comments: Sequence[IssueComment], *, read_at: datetime | None = None
) -> list[str]:
    """The replies the model reads: person comments after refine's last comment or after
    `read_at` when recorded (#6371), or every comment when refine left none, the newest
    `CONST_ROADMAP_REFINE_MAX_REPLIES`, each cut to its token cap (#1758)."""
    marked = [i for i, c in enumerate(comments) if CONST_ROADMAP_REFINE_COMMENT_MARKER in c.body]
    if not marked:
        persons = comments_without_jobs(comments)
    elif read_at is None:
        persons = comments_without_jobs(comments[marked[-1] + 1 :])
    else:
        last_refine = marked[-1]
        persons = comments_without_jobs(
            [
                comment
                for index, comment in enumerate(comments)
                if index > last_refine or comment.created_at > read_at
            ]
        )
    kept = persons[-CONST_ROADMAP_REFINE_MAX_REPLIES:]
    return [
        truncate_to_token_limit(reply.body, max_tokens=CONST_ROADMAP_REFINE_MAX_REPLY_TOKENS)
        for reply in kept
    ]


# ── Top-Level Entry Points ────────────────────────────────────────────────────


# The model window is shared by the reply, the body of the item and the repository context. A cap
# is the smaller of its fixed size and this share of the window: a larger window gives no larger
# cap (#5464).
_WINDOW_SHARE_CONTEXT: Final[int] = 2


def context_cap() -> int:
    """The most tokens of repository context in a proposal request (#5464)."""
    window = load_settings().ai.for_task("refine").context_window or 8192
    return min(CONST_ROADMAP_REFINE_CONTEXT_MAX_TOKENS, window // _WINDOW_SHARE_CONTEXT)


def select_refine_round(
    store: RoadmapStore,
    *,
    repo: str,
    source: Path | str,
    item_number: int | None = None,
    job_item: int | None = None,
    limit: int = DEFAULT_ROADMAP_REFINE_LIMIT,
    actor: str | None = None,
) -> RefineSelection:
    """Read the tree of the commit at `source` and the open items of `store`, and select the items
    that a refine round takes (#4568). It makes no model call and writes nothing.

    The clone at `source` gives the commit and its tree: a wait on a cited path ends when the code
    at the path changes, and the selection reads the commit time of each cited path from the clone
    (spec `refine-clone-commit-times`). With `job_item`, the selection runs for that item alone.
    """
    # `plan_read` imports `stage_change`, which imports this module, so the read of the tree of the
    # commit comes in here (#6444).
    from devops_cli.roadmap.plan_read import tree_files

    source_path = Path(source)
    sha = inspect_checkout(source_path, repo)
    tracked_paths = frozenset(tree_files(source_path, sha, operation=_TREE_OPERATION))
    open_items = store.open_items()
    frames = frames_of(open_items)
    # The tree reads every Item, closed parents too, and only when an item names an open tracker.
    graph = DependencyGraph.of(open_items, tree=ItemTree(store.items))
    open_numbers = graph.open_numbers
    cached_comments: dict[int, list[IssueComment]] = {}
    reads = blocker_reads()
    candidates, waiting, queue = _select_round(
        store,
        item_number=item_number,
        limit=limit,
        actor=actor,
        frames=frames,
        graph=graph,
        tracked_paths=tracked_paths,
        open_numbers=open_numbers,
        repo=repo,
        all_comments=cached_comments,
        reads=reads,
        job_item=job_item,
    )
    return RefineSelection(
        sha=sha,
        candidates=candidates,
        waiting=waiting,
        queue=queue,
        tracked_paths=tracked_paths,
        frames=frames,
        graph=graph,
        open_numbers=open_numbers,
        comments=cached_comments,
        reads=reads,
    )


def plan_refine(
    store: RoadmapStore,
    *,
    repo: str,
    source: Path | str = ".",
    ref: str | None = None,
    item_number: int | None = None,
    limit: int = DEFAULT_ROADMAP_REFINE_LIMIT,
    model: Any = None,
    investigator: Any = None,
    intake_model: IntakeModel | None = None,
    verifier: Any = None,
    writer: RefineWriter | None = None,
    actor: str | None = None,
    item_traces: bool = False,
    job_item: int | None = None,
) -> RefinePlan:
    """Plans refinement for eligible candidates. It writes nothing to GitHub unless the caller
    gives a `writer`: the writer then gets the count of candidates and the result of each item as
    soon as that item is done, so a stop of the Service loses at most the item in progress
    (#3631).

    With `item_traces`, which the refine row of the Service gives, each item runs in a
    `service.item refine` span, the root of a trace of its own (#9266). A run of the command line
    starts no item span, so the trace of the command holds the work of each item.

    `model` is the proposal step's client and `investigator` the investigation's pydantic-ai
    model; each defaults to the `refine` task's (#2398, #5903). `intake_model` plans the new issues
    of deferred parts, and is built only when a part exists (#2423). `verifier` is the client
    that reviews the proposal for an item that a bot opened; it defaults to the client of the
    `refine_review` task, and is built only when such a review runs (#3502). `actor` is the account
    that the run acts as, whose own comments answer no owner question (#3077). With `job_item`,
    the round is the unit of that item: the selection runs for it alone (#4568)."""
    source_path = Path(source)
    selection = select_refine_round(
        store,
        repo=repo,
        source=source_path,
        item_number=item_number,
        job_item=job_item,
        limit=limit,
        actor=actor,
    )
    sha, candidates, waiting, queue = (
        selection.sha,
        selection.candidates,
        selection.waiting,
        selection.queue,
    )
    if writer is not None:
        writer.begin(len(candidates))
    waiting_writes = any(w.cap_stop is not None or w.notice for w in waiting)
    if not candidates:
        return RefinePlan(
            repo=repo, sha=sha, waiting_items=waiting, has_writes=waiting_writes, queue=queue
        )

    settings = load_settings()
    client = model or get_llm_client(task="refine", settings=settings)
    web = web_search_of(store)
    verifier_of: Callable[[], StageClient] = (
        cache(partial(get_task_model, "refine_review", settings=settings))
        if verifier is None
        else lambda: verifier
    )

    refined, failed = _refine_selected_candidates(
        store,
        candidates,
        repo=repo,
        source=source_path,
        sha=sha,
        client=client,
        web=web,
        investigator=investigator,
        verifier=verifier_of,
        max_context_tokens=context_cap(),
        intake_model=intake_model,
        frames=selection.frames,
        graph=selection.graph,
        actor=actor,
        open_numbers=selection.open_numbers,
        writer=writer,
        all_comments=selection.comments,
        tracked_paths=selection.tracked_paths,
        reads=selection.reads,
        item_traces=item_traces,
    )

    has_writes = (
        waiting_writes
        or any(r.skip_reason is None or r.record_only for r in refined)
        or any(not failure.placeholder for failure in failed)
    )
    return RefinePlan(
        repo=repo,
        sha=sha,
        refined_items=refined,
        waiting_items=waiting,
        has_writes=has_writes,
        failed_items=failed,
        web_search_off=web.off_reason,
        queue=queue,
    )


def _refine_selected_candidates(
    store: RoadmapStore,
    candidates: Sequence[Item],
    *,
    repo: str,
    source: Path,
    sha: str,
    client: StageClient,
    web: WebSearch,
    investigator: Any,
    verifier: Callable[[], StageClient],
    max_context_tokens: int,
    intake_model: Any,
    frames: dict[str, Item],
    graph: DependencyGraph,
    actor: str | None,
    open_numbers: frozenset[int],
    writer: RefineWriter | None,
    all_comments: dict[int, list[IssueComment]] | None = None,
    tracked_paths: Collection[str] | None = None,
    reads: BlockerReads | None = None,
    item_traces: bool = False,
) -> tuple[list[RefinedItem], list[RefineFailure]]:
    """Run per-candidate refinement, settling writes and skipping items that left (#7363).
    `reads` is the state of each blocker of another `service.repos` repository, which the caller
    gives so that the round reads each blocker one time (#6519). With `item_traces`, each item
    runs in a `service.item refine` span, a trace of its own (`item_span`)."""
    refined: list[RefinedItem] = []
    failed: list[RefineFailure] = []
    reads = blocker_reads() if reads is None else reads
    for cand in candidates:
        raise_if_service_stops(f"the refine of #{cand.number}")
        span_of_item = item_span("refine", repo, cand.number, own_trace=item_traces)
        with span_of_item as span, attempt_context():
            res, exc = _refine_candidate_safe(
                store,
                cand,
                repo=repo,
                source=source,
                sha=sha,
                client=client,
                web=web,
                investigator=investigator,
                verifier=verifier,
                max_context_tokens=max_context_tokens,
                intake_model=intake_model,
                frames=frames,
                graph=graph,
                actor=actor,
                open_numbers=open_numbers,
                writer=writer,
                all_comments=all_comments,
                tracked_paths=tracked_paths,
                reads=reads,
            )
            if exc is not None:
                end_item_span(span, type(exc).__name__)
                failure = failed_item(cand, repo, exc)
                failed.append(failure)
                if writer is not None:
                    writer.settle(failure)
                continue
            if res is None:
                end_item_span(span, None)
                continue
            refined.append(res)
            if res.skip_reason is None:
                graph = graph.with_edges(
                    cand.number,
                    own_blockers(_open_dependencies(open_numbers, res.proposal, cand, graph.tree)),
                )
            if res.owner_question is not None:
                frames.setdefault(res.owner_question.hash, cand)
            end_item_span(span, writer.settle(res) if writer is not None else None)
    return refined, failed


def _refine_candidate_safe(
    store: RoadmapStore,
    cand: Item,
    *,
    repo: str,
    source: Path,
    sha: str,
    client: Any,
    web: WebSearch,
    investigator: Any,
    verifier: Callable[[], StageClient],
    max_context_tokens: int,
    intake_model: Any,
    frames: dict[str, Item],
    graph: DependencyGraph,
    actor: str | None,
    open_numbers: frozenset[int],
    writer: RefineWriter | None,
    all_comments: dict[int, list[IssueComment]] | None = None,
    tracked_paths: Collection[str] | None = None,
    reads: BlockerReads | None = None,
) -> tuple[RefinedItem | None, AIClientError | None]:
    """Run `refine_one_item` for one candidate inside `attempt_context` and handle gone/client errors."""
    try:
        res = refine_one_item(
            store,
            cand,
            repo=repo,
            source=source,
            sha=sha,
            client=client,
            web=web,
            investigator=investigator,
            verifier=verifier,
            max_context_tokens=max_context_tokens,
            intake_model=intake_model,
            frames=frames,
            graph=graph,
            actor=actor,
            open_numbers=open_numbers,
            begin_work=writer.begin_item if writer is not None else None,
            all_comments=all_comments,
            tracked_paths=tracked_paths,
            reads=reads,
        )
    except AICredentialsError as refused:
        # A refused key says nothing about the item, so the round writes nothing to it.
        # The error line of the item shows the outage in the result lines (#8184).
        failure = RefineFailure.of(cand, refused)
        if writer is not None:
            writer.refuse_key(failure)
        else:
            _log_attempt(repo, failure, runs=_ONE_RUN)
        raise
    except GitHubNotAnIssueError as gone:
        gone.require_issue(cand.number)
        if writer is not None:
            writer.drop_unit(cand.number)
        return None, None
    except AIClientError as exc:
        return None, exc
    return res, None


def dry_run_refine(
    repo: str,
    *,
    ref: str | None = None,
    item: int | None = None,
    limit: int | None = None,
) -> RefinePlan:
    """The plan a dry run returns, having made no external request."""
    from devops_cli.roadmap.request_plan import refine_requests

    reads, writes = refine_requests(repo, ref, item=item, limit=limit)
    return RefinePlan(
        repo=repo,
        sha="",
        dry_run=True,
        requests=reads,
        write_requests=writes,
        has_writes=bool(writes),
    )


def failed_item(item: Item, repo: str, exc: AIClientError) -> RefineFailure:
    """Record `item` as skipped for its failed model call, logging no model text: the error's
    message can quote the reply. The warning gives `repo`, the error's class and its `reason`: the
    code with the HTTP status or the timeout (#2562). For a reply that failed the schema it also
    gives the path, the type and the message of the first violations, as the stage job does, so
    the log shows the field that fails (#9113)."""
    failure = RefineFailure.of(item, exc)
    first = first_violations(exc) if isinstance(exc, StructuredOutputValidationError) else ""
    logger.warning(
        MESSAGES.roadmap.refine_item_skipped.format(
            number=item.number,
            repo=repo,
            error=failure.error,
            reason=exc.reason,
            violations=failure.violations,
            first=first,
        )
    )
    return failure


def raise_for_failed_items(
    plan: RefinePlan, readied_count: int = 0, unwritten: Sequence[int] = ()
) -> None:
    """Fail a run in which the model call failed for any item, or the write failed for the item
    numbers in `unwritten`, once the others are written. The error carries `readied_count`, the
    items the run set Ready before it failed (#2659).

    The error names each skipped item with its error's class and schema violation count. It is
    raised outside the handler that caught the model's error and is not chained to it, so a
    logged traceback holds no reply text.

    A placeholder failure (`RefineFailure.placeholder`) fails no round: the warning of the skipped
    item is its record, and a ledger that counts failed rounds counts none (#3478).
    """
    failed = [failure for failure in plan.failed_items if not failure.placeholder]
    if not failed and not unwritten:
        return
    texts = MESSAGES.roadmap
    parts: list[str] = []
    if failed:
        items = ", ".join(
            texts.refine_failed_item.format(
                number=failure.item.number, error=failure.error, violations=failure.violations
            )
            for failure in failed
        )
        parts.append(texts.refine_failed.format(count=len(failed), items=items))
    if unwritten:
        items = ", ".join(f"#{number}" for number in unwritten)
        parts.append(texts.refine_write_failed.format(count=len(unwritten), items=items))
    raise RoadmapRefineError(
        "; ".join(parts),
        failed_items=[*(failure.item.number for failure in failed), *unwritten],
        readied_count=readied_count,
    )


def _body_unchanged_since_read(store: RoadmapStore, number: int, body_hash: str) -> bool:
    """Whether issue `number` still holds the text that `body_hash` hashes, the body without
    the alternatives job's block and refine's section, so what refine learned from the body it
    read still holds; a body a person changed since is reported."""
    if body_hashes(store.read_issue_body(number))[0] == body_hash:
        return True
    logger.warning("Skipping #%d: the body changed between the read and the write.", number)
    return False


def _whole_body_unchanged_since_read(
    store: RoadmapStore,
    number: int,
    read_body_hash: str,
    *,
    closed_fallback: str | None = None,
) -> bool:
    """Whether issue `number` still holds the body that `read_body_hash` hashes, the refine section
    and the job's block included: a write of the new body would replace anything the job or a
    person wrote since the read, in the section too (#8478)."""
    fresh_hash = hash_text(store.read_issue_body(number))
    if fresh_hash == read_body_hash:
        return True
    if closed_fallback is not None and fresh_hash == hash_text(closed_body(closed_fallback)):
        return True
    logger.warning("Skipping #%d: the body changed between the read and the write.", number)
    return False


def _without_verdict(item: Item) -> JobRecord:
    """The mark that clears the verdict of the review, when `item` holds one. A write of the hashes
    with no review ends the approval: the hashes then belong to a body that no review read (#3502)."""
    return {RefineRecordKey.JUDGE: None} if RefineRecordKey.JUDGE in item.job_record else {}


def _failed_marks(failure: RefineFailure) -> JobRecord:
    """The marks that tell the next round when and how the model call of `failure` failed: the
    time, the step and the class, which sets the wait (#4061)."""
    return {
        RefineRecordKey.FAILED_AT: datetime.now(UTC).isoformat(),
        RefineRecordKey.FAILED_STEP: failure.step.value,
        RefineRecordKey.FAILED_CLASS: failure.failure_class.value,
    }


def _clear_failed_marks(item: Item) -> JobRecord:
    """The marks that clear the time, the step and the class of a failed model call, and the class
    of an earlier failed job, for the keys that the record of `item` holds (#4061, #10219)."""
    keys = (
        RefineRecordKey.FAILED_AT,
        RefineRecordKey.FAILED_STEP,
        RefineRecordKey.FAILED_CLASS,
        RefineRecordKey.FAILURE_CLASS,
    )
    return {key: None for key in keys if key in item.job_record}


def _ensure_refine_unit(
    store: RoadmapStore,
    item: Item,
    *,
    repo: str,
    unit: str | None,
    attempt_out: list[int] | None,
) -> str | None:
    """Return `unit` if already checked out, else check out `item` and record its attempt (#7077)."""
    if unit is not None:
        return unit
    from devops_cli.roadmap.checkout import CheckoutJob, check_out_with_attempt

    held_unit, checked_attempt = check_out_with_attempt(
        store, item.number, CheckoutJob.REFINE, repo=repo, item=item
    )
    if checked_attempt is not None and attempt_out is not None:
        attempt_out.append(checked_attempt)
    return held_unit


def _record_failure(
    store: RoadmapStore,
    failure: RefineFailure,
    *,
    repo: str = "",
    unit: str | None = None,
    attempt_out: list[int] | None = None,
) -> None:
    """Record a failed model call, but not a placeholder reply (#3478). The record holds the time,
    the step and the class, so the next round waits (#4061), and it clears the class of an earlier
    failed job (#10219). When the item's own text caused the failure, the first one records the
    body it was about in the same write, and a second on the same body settles the item as
    unchanged, like the size guard, and clears the wait: only an edit of the body ends that wait
    (#1526)."""
    from devops_cli.roadmap.checkout import CheckoutJob, write_check_in_end

    item = failure.item
    marks: JobRecord
    if not failure.item_caused:
        marks = {**_clear_failed_marks(item), **_failed_marks(failure)}
    else:
        body_hash, section_hash = body_hashes(item.body)
        if not _body_unchanged_since_read(store, item.number, body_hash):
            return
        if item.job_record.get(RefineRecordKey.FAILED_BODY_HASH) != body_hash:
            marks = {
                RefineRecordKey.FAILED_BODY_HASH: body_hash,
                **_clear_failed_marks(item),
                **_failed_marks(failure),
            }
        else:
            marks = {
                RefineRecordKey.BODY_HASH: body_hash,
                RefineRecordKey.SECTION_HASH: section_hash,
                RefineRecordKey.FAILED_BODY_HASH: None,
                RefineRecordKey.NEXT_STEP: NextStep.EDIT.value,
                **_clear_failed_marks(item),
                **_without_verdict(item),
            }
    held_unit = _ensure_refine_unit(store, item, repo=repo, unit=unit, attempt_out=attempt_out)
    write_check_in_end(
        store, item, CheckoutJob.REFINE, unit=held_unit, result=_ATTEMPT_ERROR, marks=marks
    )


def _failure_marks(
    item: Item,
    failure: JobFailure | None,
    tries: int,
    *,
    step: NextStep,
    ready: bool,
) -> JobRecord:
    """The marks of a round's job failure: the count of tries, the failed checks, the last error and
    the version of the rules, or the clear of the first three that the record holds when the round
    did not fail (#3632). A failed round writes no proposal, so this version is the one that tells a
    later round whether older rules set the step (#8185). A refusal of the review also records its
    findings, which stay until a round does not fail (#4798). A round with a result made its model
    call, so it clears the time, the step and the class of an earlier failed call (#4061). The round
    also records the class of its failed job, `form_check` or `none`, and clears it when the round
    did not fail (#10219).

    A round that extends the soft cap asks the decision point `refine.max_tries` and records the id
    of its decision line. The round that ends the tries settles the ids: `success` when refine sets
    the item Ready, else `failure` (#9116). This runs only when the round writes its marks."""
    cleared = _clear_failed_marks(item)
    held = item.job_record.get(RefineRecordKey.DECISION_ID)
    ended = failure is None or step is NextStep.FAILED
    pending_marks: JobRecord = {}
    if failure is not None and failure.extended is not None:
        answer = extension(REFINE_TRIES_POINT, failure.extended, subject=item.number)
        held = remember(held, answer.decision_id)
        pending_marks = {RefineRecordKey.DECISION_ID: held or None}
    elif ended and held:
        settle(REFINE_TRIES_POINT, held, success=failure is None and ready)
        pending_marks = {RefineRecordKey.DECISION_ID: None}
    if failure is None:
        keys = (
            RefineRecordKey.TRIES,
            RefineRecordKey.FAILED_CHECK,
            RefineRecordKey.FAILURE,
            RefineRecordKey.JUDGE_FINDINGS,
        )
        return {
            **{key: None for key in keys if key in item.job_record},
            **cleared,
            **pending_marks,
        }
    findings: JobRecord = (
        {RefineRecordKey.JUDGE_FINDINGS: "\n".join(failure.findings)} if failure.findings else {}
    )
    return {
        **cleared,
        RefineRecordKey.TRIES: str(tries),
        RefineRecordKey.FAILED_CHECK: ",".join(failure.checks),
        RefineRecordKey.FAILURE: failure.error,
        RefineRecordKey.FAILURE_CLASS: _job_failure_class(failure),
        RefineRecordKey.RULES: _RULES_VERSION,
        **findings,
        **pending_marks,
    }


def _record_unwritten(
    store: RoadmapStore,
    r: RefinedItem,
    *,
    repo: str = "",
    unit: str | None = None,
    attempt_out: list[int] | None = None,
) -> None:
    """Record what refine saw of an item it wrote no section to, where the next round would
    only repeat it: an item too big to refine, or an item whose job failed (#3632). A Ready item
    whose job failed before a round decided its new covering tool goes back to New, so that the
    stage job takes no item with an open `covers` question (#8248)."""
    from devops_cli.roadmap.checkout import (
        CheckoutJob,
        changed_checks_in,
        end_write_check_in,
        write_check_in_end,
    )

    if r.record_only and _body_unchanged_since_read(store, r.item.number, r.body_hash):
        marks: JobRecord = {
            RefineRecordKey.BODY_HASH: r.body_hash,
            RefineRecordKey.SECTION_HASH: r.section_hash,
            RefineRecordKey.NEXT_STEP: r.next_step.value,
            **_failure_marks(r.item, r.failure, r.tries, step=r.next_step, ready=r.is_ready),
            **_without_verdict(r.item),
        }
        if RefineRecordKey.CANNOT_BUILD in r.item.job_record:
            marks[RefineRecordKey.CANNOT_BUILD] = None
        held_unit = _ensure_refine_unit(
            store, r.item, repo=repo, unit=unit, attempt_out=attempt_out
        )
        if (
            r.failure is not None
            and r.item.status == CONST_ROADMAP_STATUS_READY
            and owns_status(r.item)
            and _needs_second_look(r.item)
        ):
            checkin = end_write_check_in(
                store,
                r.item.number,
                CheckoutJob.REFINE,
                unit=held_unit,
                result=r.next_step.value,
            )
            with changed_checks_in(store, r.item.number, CheckoutJob.REFINE, unit=held_unit):
                write_status(
                    store,
                    r.item,
                    StatusFacts(needs_refine=True),
                    marks={**marks, **checkin},
                )
        else:
            write_check_in_end(
                store,
                r.item,
                CheckoutJob.REFINE,
                unit=held_unit,
                result=r.next_step.value,
                marks=marks,
            )


def _record_cap_stops(store: RoadmapStore, plan: RefinePlan) -> None:
    """Record, log and count each comment that the cap on refine's comments stopped and no
    earlier round stopped. The record holds the time of the item's newest comment, so a later
    round that finds no newer comment counts the item no more (#2475). The warning names the
    questions of an item of `CONST_ROADMAP_URGENT_PRIORITIES`, which counts only them (#9819)."""
    texts = MESSAGES.roadmap
    for waiting in plan.waiting_items:
        if waiting.cap_stop is None:
            continue
        store.set_marks(waiting.item, {RefineRecordKey.CAPPED_AFTER: waiting.cap_stop})
        urgent = waiting.item.priority in CONST_ROADMAP_URGENT_PRIORITIES
        template = (
            texts.refine_comment_cap_warning_urgent if urgent else texts.refine_comment_cap_warning
        )
        logger.warning(
            template.format(
                number=waiting.item.number,
                count=CONST_ROADMAP_REFINE_MAX_COMMENTS_PER_ITEM,
                hours=CONST_ROADMAP_REFINE_COMMENT_CAP_WINDOW_HOURS,
            )
        )
        emit(ROADMAP_REFINE_COMMENTS_CAPPED_TOTAL, 1)


def _record_waits(store: RoadmapStore, plan: RefinePlan) -> None:
    """Record, for each waiting item whose comments the selection read, what the read gave, so a
    later round reads no comment of it while its count of comments stays (#3667)."""
    for waiting in plan.waiting_items:
        if waiting.marks is not None:
            store.set_marks(waiting.item, waiting.marks)


def _tell_outside_authors(store: RoadmapStore, plan: RefinePlan) -> int:
    """Comment once on each item that an account that the jobs do not trust opened, to say why a
    round leaves it alone. The selection found no such comment, and the marker in this one stops
    a later round from writing another (#3502). Returns how many comments it wrote."""
    told = [waiting.item for waiting in plan.waiting_items if waiting.notice]
    for item in told:
        unknown = MESSAGES.roadmap.refine_author_unknown
        body = MESSAGES.roadmap.refine_outside_notice.format(
            marker=CONST_ROADMAP_REFINE_OUTSIDE_MARKER,
            author=item.author_login or unknown,
            association=item.author_association or unknown,
            number=item.number,
        )
        store.job_comment(
            CommentTarget.issue(item.number),
            JobComment(
                job=CommentJob.REFINE_OUTSIDE,
                key=f"outside-{item.number}",
                kind=CommentKind.EVENT,
                body=body,
            ),
        )
    return len(told)


def _file_deferrals(
    store: RoadmapStore, refined: RefinedItem, *, repo: str
) -> tuple[_DeferredRef, ...]:
    """File the deferred parts of `refined` through intake, and return the references of every part
    of the item, the recorded ones first (#2423, #8458).

    The job record of the item names each new issue as soon as the issue exists, before the other
    writes of its placement. So the next round knows the issue and files no second one, also when
    a later write fails or the pod stops (#11230). When intake does not make each write of a part,
    log a warning and raise `RoadmapRefineError`, so the item keeps its body and its Status."""
    refs = _recorded_deferral_refs(refined.item, repo=repo)
    count = len(refs) + len(refined.deferred)
    stores: dict[str, RoadmapStore] = {}
    for deferral in refined.deferred:
        is_foreign = bool(deferral.part.repository) and (
            not repo or RepoRef(deferral.part.repository) != RepoRef(repo)
        )
        target_repo = deferral.part.repository if is_foreign else repo

        def record(number: int, *, part_repo: str = target_repo if is_foreign else "") -> None:
            refs.append(_DeferredRef(number=number, repo=part_repo))
            # The item is in the repository of the setting, not in the one of the part.
            with token_repository_scope(None):
                store.set_marks(refined.item, {RefineRecordKey.DEFERRED: _deferrals_text(refs)})

        (decision,) = deferral.plan.decisions
        if decision.subject.number is not None:
            record(decision.subject.number)
        with deferred_store_for(store, target_repo, item_repo=repo, cache=stores) as target_store:
            applied = apply_intake(target_store, deferral.plan, repo=target_repo, on_filed=record)
        if applied.failed or not applied.placed:
            message = MESSAGES.roadmap.refine_deferred_incomplete.format(
                number=refined.item.number, filed=len(refs), count=count
            )
            logger.warning(message)
            raise RoadmapRefineError(message, failed_items=[refined.item.number])
    return tuple(refs)


def _deferrals_text(refs: Sequence[_DeferredRef | int]) -> str:
    return ",".join(ref.token() if isinstance(ref, _DeferredRef) else str(ref) for ref in refs)


def _cannot_build_marks(r: RefinedItem) -> JobRecord:
    """Marks recording either a plain `cannot_build` wait or an ordered `agent` command list
    (#8455, #8935)."""
    existing = r.item.job_record
    if r.cannot_build is not None and r.cannot_build.agent_command:
        commands = r.cannot_build.agent_command
        shortest_days = min(agent_retention_days(command) for command in commands)
        marks: JobRecord = {
            RefineRecordKey.AGENT_COMMAND: "\n".join(commands),
            RefineRecordKey.AGENT_LATEST_START: (r.read_at + timedelta(days=shortest_days))
            .date()
            .isoformat(),
        }
        if RefineRecordKey.CANNOT_BUILD in existing:
            marks[RefineRecordKey.CANNOT_BUILD] = None
        return marks
    marks = {}
    if r.cannot_build is not None:
        marks[RefineRecordKey.CANNOT_BUILD] = "true"
    elif RefineRecordKey.CANNOT_BUILD in existing:
        marks[RefineRecordKey.CANNOT_BUILD] = None
    for key in (RefineRecordKey.AGENT_COMMAND, RefineRecordKey.AGENT_LATEST_START):
        if key in existing:
            marks[key] = None
    return marks


def _refine_marks(
    r: RefinedItem, deferred: Sequence[_DeferredRef | int], section_hash: str | None
) -> JobRecord:
    """The marks that apply sets in the job record of `r.item`: what the round saw with the hash
    of the section it writes, the next step, the verdict of the review when the item held one or
    the round gave one (#3502), the numbers of the issues that refine filed for the deferred
    parts, the owner question that the round asked with the answer that resumed the item (#3077)
    and the item that holds its frame, and the time of a round that posts no comment (#6196)."""
    marks: JobRecord = {
        RefineRecordKey.BODY_HASH: r.body_hash,
        RefineRecordKey.SECTION_HASH: section_hash,
        RefineRecordKey.NEEDS_SPLIT: "true" if r.needs_split else "false",
        RefineRecordKey.FAILED_BODY_HASH: None,
        RefineRecordKey.NEXT_STEP: r.next_step.value,
        RefineRecordKey.RULES: _RULES_VERSION,
        RefineRecordKey.BLOCKED_BY: ",".join(str(ref) for ref in r.blocked_by) or None,
        RefineRecordKey.BLOCK_PATHS: ",".join(r.block_paths) or None,
        RefineRecordKey.ALTERNATIVES_ASKED: r.alternatives_asked,
        RefineRecordKey.RESOLVE_ANSWERS_HASH: r.resolve_answers_hash,
        RefineRecordKey.RETURNED_BODY_HASH: r.body_hash if r.after_stage_return else None,
        OwnerQuestionRecordKey.HASH: r.owner_question.hash
        if r.owner_question is not None
        else None,
        OwnerQuestionRecordKey.TEXT: r.owner_question.question
        if r.owner_question is not None
        else None,
        OwnerQuestionRecordKey.ANSWER: _recorded_answer(r),
        RefineRecordKey.FRAME: None if r.frame is None else str(r.frame),
        **_failure_marks(r.item, r.failure, r.tries, step=r.next_step, ready=r.is_ready),
    }
    if r.failure is None:
        marks[RefineRecordKey.READ_AT] = r.read_at.isoformat()
    if RefineRecordKey.REPEATED_AT in r.item.job_record:
        marks[RefineRecordKey.REPEATED_AT] = None
    if r.judge is not None or RefineRecordKey.JUDGE in r.item.job_record:
        marks[RefineRecordKey.JUDGE] = r.judge.value if r.judge is not None else None
    marks.update(_cannot_build_marks(r))
    if r.release_tag is not None or RefineRecordKey.RELEASE_TAG in r.item.job_record:
        marks[RefineRecordKey.RELEASE_TAG] = r.release_tag
    if r.wait_until is not None or RefineRecordKey.WAIT_UNTIL in r.item.job_record:
        marks[RefineRecordKey.WAIT_UNTIL] = (
            r.wait_until.astimezone(UTC).isoformat() if r.wait_until is not None else None
        )
    if deferred:
        marks[RefineRecordKey.DEFERRED] = _deferrals_text(deferred)
    return marks


def _apply_refined(
    store: RoadmapStore,
    r: RefinedItem,
    *,
    repo: str,
    unit: str | None = None,
    attempt_out: list[int] | None = None,
) -> RefineApplied:
    """Write the result of one item: its body, marks, Status and comment, or only the record of
    an item too big to refine or whose job failed. The counts are zero for an item that refine
    leaves as it is. A body that changed since the read counts as a changed item (#5299)."""
    from devops_cli.roadmap.checkout import (
        CHECKOUT_CHANGED,
        CheckoutJob,
        changed_checks_in,
        check_in,
        end_write_check_in,
        write_check_in_end,
    )

    if r.skip_reason is not None:
        if unit is not None and not r.record_only:
            check_in(store, r.item.number, CheckoutJob.REFINE, unit=unit, result=r.next_step.value)
        _record_unwritten(store, r, repo=repo, unit=unit, attempt_out=attempt_out)
        return RefineApplied()

    # Race condition check: ensure body did not change between read and write
    if not _whole_body_unchanged_since_read(
        store,
        r.item.number,
        r.read_body_hash,
        closed_fallback=r.item.body if unit is not None else None,
    ):
        if unit is not None:
            check_in(store, r.item.number, CheckoutJob.REFINE, unit=unit, result=CHECKOUT_CHANGED)
        return RefineApplied(changed_count=1)

    held_unit = _ensure_refine_unit(store, r.item, repo=repo, unit=unit, attempt_out=attempt_out)
    # The deferred parts are filed first: an item whose parts are not all filed is not set
    # Ready, and the next round files the rest (#2423). The attempt then failed (#11230).
    recorded_deferred = tuple(_recorded_deferral_refs(r.item, repo=repo))
    try:
        deferred = _file_deferrals(store, r, repo=repo) if r.deferred else ()
    except RoadmapRefineError:
        check_in(store, r.item.number, CheckoutJob.REFINE, unit=held_unit, result=_ATTEMPT_ERROR)
        raise
    deferred_changed = bool(deferred) and deferred != recorded_deferred
    # The section names the new items, the last part of it, and the record holds its hash (#6196)
    body = _with_moved(r.new_body, recorded_deferred, deferred) if deferred else r.new_body
    section_hash = body_hashes(body)[1]
    marks = _refine_marks(r, deferred, section_hash)
    body_to_write = None if r.cannot_build is not None else body
    one_cmd_agent = r.cannot_build is not None and bool(r.cannot_build.agent_command)
    result_name = (
        r.next_step.value if one_cmd_agent or r.cannot_build is None else _CANNOT_BUILD_RESULT
    )

    # Status change & marks: a Ready item refine finds not ready goes back to New (#1515), unless
    # a person set the label (#2951, ADR 0042).
    if r.is_ready or (r.item.status == CONST_ROADMAP_STATUS_READY and owns_status(r.item)):
        checkin = end_write_check_in(
            store, r.item.number, CheckoutJob.REFINE, unit=held_unit, result=result_name
        )
        with changed_checks_in(store, r.item.number, CheckoutJob.REFINE, unit=held_unit):
            write_status(
                store,
                r.item,
                StatusFacts() if r.is_ready else StatusFacts(needs_refine=True),
                marks={**marks, **checkin},
                body=body_to_write,
            )
    else:
        write_check_in_end(
            store,
            r.item,
            CheckoutJob.REFINE,
            unit=held_unit,
            result=result_name,
            marks=marks,
            body=body_to_write,
        )

    # Comment: a round whose result changed posts it (#6196); `read_at` is already recorded above.
    comments = 0
    comment = r.reason_comment
    if (
        comment
        and store.job_comment(
            CommentTarget.issue(r.item.number),
            JobComment(
                job=CommentJob.REFINE,
                key=f"refine-{r.item.number}",
                kind=CommentKind.EVENT,
                body=comment,
                facts={
                    "section_hash": section_hash or "",
                    "next_step": r.next_step.value,
                    "deferred": _deferrals_text(deferred),
                    "body": comment,
                },
                allow_repeat=deferred_changed,
            ),
        ).posted
    ):
        comments = 1
    return RefineApplied(
        refined_count=1,
        readied_count=1 if r.is_ready else 0,
        split_count=1 if r.needs_split else 0,
        comments_posted=comments,
    )


def _apply_result(
    store: RoadmapStore,
    result: RefinedItem | RefineFailure,
    *,
    repo: str,
    unit: str | None = None,
    attempt_out: list[int] | None = None,
) -> RefineApplied:
    """Write the result of one item: a refinement, or the record of a failure that the item's
    own text caused (#3631)."""
    if isinstance(result, RefinedItem):
        return _apply_refined(store, result, repo=repo, unit=unit, attempt_out=attempt_out)
    if not result.placeholder:
        _record_failure(store, result, repo=repo, unit=unit, attempt_out=attempt_out)
    elif unit is not None:
        from devops_cli.roadmap.checkout import CheckoutJob, check_in

        check_in(store, result.item.number, CheckoutJob.REFINE, unit=unit, result=_ATTEMPT_ERROR)
    return RefineApplied()


def _apply_waiting(store: RoadmapStore, plan: RefinePlan) -> int:
    """Write what the round owes the items it left alone: the record of each comment that the cap
    stopped, what the selection read of the comments of each waiting item (#3667), and the notice
    to each author the jobs do not trust. Returns the comments written."""
    _record_cap_stops(store, plan)
    _record_waits(store, plan)
    return _tell_outside_authors(store, plan)


def apply_refine(store: RoadmapStore, plan: RefinePlan) -> RefineApplied:
    """Applies the planned writes to GitHub: updates issue body, marks, status and comments,
    records the body of an item too big to refine or failing on its own text, and records each
    comment that the cap on refine's comments stopped. An item whose deferred parts are not all
    filed is in `unwritten`, and the other items are still written."""
    applied = RefineApplied()
    for refined in plan.refined_items:
        try:
            applied += _apply_result(store, refined, repo=plan.repo)
        except RoadmapRefineError as unfiled:
            applied += RefineApplied(unwritten=unfiled.failed_items)
    for failure in plan.failed_items:
        applied += _apply_result(store, failure, repo=plan.repo)
    return applied + RefineApplied(comments_posted=_apply_waiting(store, plan))


# The count of the proposal runs in the result line of a round in one process (#11390).
_ONE_RUN: Final[Mapping[str, int]] = MappingProxyType({"branch_runs": 1})
# The result of a refine attempt whose model call or write failed (#4845).
_ATTEMPT_ERROR: Final = "error"
# The result of a refine attempt whose model reported cannot_build (#7266).
_CANNOT_BUILD_RESULT: Final = "cannot_build"
# The form checks of a round: a failure that holds one writes the class `form_check` (#6327).
_FORM_CHECKS: Final[frozenset[JobCheck]] = frozenset(
    {JobCheck.ACCEPTANCE_CRITERIA, JobCheck.PROBLEM_STATEMENT, JobCheck.EXISTING_TOOL}
)
# The class that a failed job with no form check writes in the job record and in `class=` of its
# result line (#10219).
_NO_FORM_CHECK_CLASS: Final = "none"


def _job_failure_class(failure: JobFailure) -> str:
    """The class of a failed refine job, as the job record and the result line write it: the class
    `form_check` when the checks of `failure` hold a form check, else `none` (#6327, #10219)."""
    return (
        FailureClass.FORM_CHECK.value
        if _FORM_CHECKS.intersection(failure.checks)
        else _NO_FORM_CHECK_CLASS
    )


def _failed_check_line(result: RefinedItem) -> tuple[FailureClass | None, dict[str, str] | None]:
    """The class and the names of a round whose job failed, or the class None and no name for a
    round with no job failure. The names `failed_<n>` give each failed check (#8176). A form
    check gives the class `form_check` and the name of each failed part, such as
    `failed_1=acceptance_criteria.0.then` (#6327). Each other check gives its own name after
    them, such as `failed_1=missing_source`, and no class: the failure taxonomy has none for it.
    A failed `acceptance_criteria` check also records the investigation stop reason (#7266).
    A result line holds names only, so the brackets of a path are written as dots."""
    if result.failure is None:
        return None, None
    checks = result.failure.checks
    has_form_check = _job_failure_class(result.failure) != _NO_FORM_CHECK_CLASS
    parts = form_check_details(result.proposal) if has_form_check else ()
    failed = [part.replace("[", ".").replace("]", "") for part in parts]
    failed += [check.value for check in checks if check not in _FORM_CHECKS]
    names = {f"failed_{index}": name for index, name in enumerate(failed, start=1)}
    if JobCheck.ACCEPTANCE_CRITERIA in checks:
        names["stop_reason"] = result.stop_reason or "none"
    return (FailureClass.FORM_CHECK if has_form_check else None), names


def _log_attempt(
    repo: str,
    result: RefinedItem | RefineFailure,
    write_failure: FailureClass | None = None,
    *,
    runs: Mapping[str, int],
    attempt: int | None = None,
) -> None:
    """Log the result line of one item of a round: the next step that the item waits on, or
    `error` with the class of the failed model call or of the failed write (#4845). A round whose
    job failed writes the name of each failed check, and the class `form_check` when one of them
    is a form check (`_failed_check_line`, #6327, #8176). `runs` are the counts of its proposal
    runs (#11390)."""
    from devops_cli.roadmap.checkout import attempt_count

    failure: FailureClass | None
    names: dict[str, str] | None
    if isinstance(result, RefineFailure):
        outcome, failure, names = _ATTEMPT_ERROR, result.failure_class, None
    elif write_failure is not None:
        outcome, failure, names = _ATTEMPT_ERROR, write_failure, None
    elif result.cannot_build is not None and not result.cannot_build.agent_command:
        outcome, failure, names = _CANNOT_BUILD_RESULT, None, None
    else:
        outcome = result.next_step.value
        failure, names = _failed_check_line(result)
    prior = result.item.job_record.get(RefineRecordKey.TRIES) or ""
    tries = (
        result.tries
        if isinstance(result, RefinedItem) and result.tries > 0
        else ((int(prior) if prior.isdecimal() else 0) + 1)
    )
    counts: dict[str, int] = {**attempt_count(attempt), "tries": tries, **runs}
    if isinstance(result, RefinedItem):
        counts["context_before"] = result.context_before
        counts["context_after"] = result.context_after
        if result.failure is not None and JobCheck.ACCEPTANCE_CRITERIA in result.failure.checks:
            counts["acceptance_criteria"] = len(result.proposal.acceptance_criteria)
    tool_map = {run_idx: dict(pairs) for run_idx, pairs in result.tool_calls} or None
    log_job_result(
        RoadmapJob.REFINE,
        repo,
        result.item.number,
        outcome,
        failure=failure,
        counts=counts,
        names=names,
        tool_counts_by_run=tool_map,
    )


class RefineWriter:
    """The writes of one refine round, made when each item is done (#3631).

    `plan_refine` gives it the count of candidates and the result of each item. A stop of the
    Service then ends the round and loses at most the item in progress, and the next round takes
    the items that are not yet written. A write that fails is logged and counted, and the next
    item still runs. An item that changed since the read is no failure: refine does not write it
    (ADR 0042), logs no result line for it, as an alternatives check does, and the next round
    reads it again (#5299). Rejected GitHub credentials and the stop of the Service end the round.

    `runs` are the counts of the proposal runs of each item, for its result line. A round makes one
    run, and a unit on its phases makes `roadmap.refine.branch_runs` of them (#11390).
    """

    def __init__(
        self, store: RoadmapStore, repo: str, *, runs: Mapping[str, int] | None = None
    ) -> None:
        self._store = store
        self._repo = repo
        self._runs = runs or _ONE_RUN
        self._taken = 0
        self._written = 0
        self._failures: list[RefineFailure] = []
        self._unwritten: list[int] = []
        self._units: dict[int, str] = {}
        self._attempts: dict[int, int] = {}
        self.readied_count = 0

    def begin_item(self, number: int) -> str | None:
        """Check out `number` under refine when a sub-step starts during planning (#5524)."""
        from devops_cli.roadmap.checkout import CheckoutJob, check_out_with_attempt

        unit, attempt = check_out_with_attempt(
            self._store, number, CheckoutJob.REFINE, repo=self._repo
        )
        if unit is not None:
            self._units[number] = unit
            if attempt is not None:
                self._attempts[number] = attempt
        return unit

    def hold(self, number: int, unit: str | None, attempt: int | None) -> None:
        """Take over the check-out `unit` of `number` that an earlier phase of the unit made
        (`held_unit`, #10265)."""
        if unit is not None:
            self._units[number] = unit
        if attempt is not None:
            self._attempts[number] = attempt

    def held_unit(self, number: int) -> str | None:
        """The check-out of `number` that this writer holds, or None."""
        return self._units.get(number)

    def refuse_key(self, failure: RefineFailure) -> None:
        """Log the result line of an item whose model key the provider refused, and check the item
        in. A refused key says nothing about the item, so nothing else is written (#8184)."""
        number = failure.item.number
        attempt = self.current_item_attempt(number)
        _log_attempt(self._repo, failure, runs=self._runs, attempt=attempt)
        self.finish_item(number, _ATTEMPT_ERROR)

    def current_item_attempt(self, number: int) -> int | None:
        """Return the tracked attempt number of `number` if checked out in this round (#7077)."""
        return self._attempts.get(number)

    def finish_item(self, number: int, result: str) -> None:
        """Check in `number` when a sub-step aborts before `settle` (#5524)."""
        from devops_cli.roadmap.checkout import CheckoutJob, check_in

        unit = self._units.pop(number, None)
        self._attempts.pop(number, None)
        if unit is not None:
            check_in(self._store, number, CheckoutJob.REFINE, unit=unit, result=result)

    def drop_unit(self, number: int) -> None:
        """Forget a tracked unit when the issue no longer exists."""
        self._units.pop(number, None)
        self._attempts.pop(number, None)

    @property
    def failed_count(self) -> int:
        """The items whose model call or write failed."""
        return len(self._failures) + len(self._unwritten)

    def begin(self, taken: int) -> None:
        """Log the start of the round with the count of items it takes."""
        self._taken = taken
        logger.info(MESSAGES.roadmap.refine_round_started.format(repo=self._repo, taken=taken))

    def settle(self, result: RefinedItem | RefineFailure) -> str | None:
        """Write the result of one item as soon as the item is done, and log its result line
        (#4845). Return the class of the error of a write that failed, else None (#9266)."""
        number = result.item.number
        if isinstance(result, RefineFailure):
            self._failures.append(result)
        attempt_out: list[int] = []
        applied = self._apply_or_record(result, number, attempt_out=attempt_out)
        if isinstance(applied, DevOpsCLIError):
            return type(applied).__name__
        if applied is None:
            return None
        attempt = attempt_out[-1] if attempt_out else None
        if isinstance(result, RefineFailure):
            _log_attempt(self._repo, result, runs=self._runs, attempt=attempt)
        elif not applied.changed_count:
            self._written += 1
            self.readied_count += applied.readied_count
            _log_attempt(self._repo, result, runs=self._runs, attempt=attempt)
        return None

    def _apply_or_record(
        self,
        result: RefinedItem | RefineFailure,
        number: int,
        *,
        attempt_out: list[int] | None = None,
    ) -> RefineApplied | DevOpsCLIError | None:
        """Apply the result of item `number`. A write that fails is logged and counted, and its
        error is returned. An item that is gone gives None."""
        unit = self._units.pop(number, None)
        tracked_attempt = self._attempts.pop(number, None)
        if tracked_attempt is not None and attempt_out is not None:
            attempt_out.append(tracked_attempt)
        try:
            return _apply_result(
                self._store,
                result,
                repo=self._repo,
                unit=unit,
                attempt_out=attempt_out,
            )
        except GitHubUnauthenticatedError, ServiceStoppingError:
            raise
        except GitHubNotAnIssueError as gone:
            gone.require_issue(number)
            if (
                isinstance(result, RefineFailure)
                and self._failures
                and self._failures[-1] is result
            ):
                self._failures.pop()
            return None
        except RoadmapItemChangedError:
            logger.info(MESSAGES.roadmap.refine_item_changed.format(number=number, repo=self._repo))
            return RefineApplied(changed_count=1)
        except DevOpsCLIError as exc:
            logger.warning(
                MESSAGES.roadmap.refine_write_failed_warning.format(
                    number=number, repo=self._repo, error=type(exc).__name__
                )
            )
            if isinstance(result, RefinedItem):
                self._unwritten.append(number)
            attempt = attempt_out[-1] if attempt_out else tracked_attempt
            _log_attempt(
                self._repo, result, failure_class_of(exc), runs=self._runs, attempt=attempt
            )
            return exc

    def write_waiting(self, plan: RefinePlan) -> None:
        """Write what the plan owes the items the round left alone."""
        _apply_waiting(self._store, plan)

    def end(self) -> None:
        """Log the end of the round with the counts of items taken, written and failed."""
        logger.info(
            MESSAGES.roadmap.refine_round_ended.format(
                repo=self._repo,
                taken=self._taken,
                written=self._written,
                failed=self.failed_count,
            )
        )

    def raise_for_failures(self) -> None:
        """Fail the round when a model call or a write failed for any item, once the others are
        written."""
        raise_for_failed_items(
            RefinePlan(repo=self._repo, failed_items=self._failures),
            self.readied_count,
            self._unwritten,
        )


def _step_lines(plan: RefinePlan, step: NextStep) -> list[str]:
    """The report's lines for the items that wait on `step`: each item, then its details."""
    texts = MESSAGES.roadmap
    entries = [
        (
            texts.refine_item_line if r.skip_reason else texts.refine_refined_line,
            r.item,
            r.step_details,
        )
        for r in plan.refined_items
        if r.next_step is step
    ] + [(texts.refine_item_line, w.item, w.details) for w in plan.waiting_items if w.step is step]
    lines: list[str] = []
    for line, item, details in entries:
        lines.append(line.format(number=item.number, title=item.title))
        lines.extend(texts.refine_detail_line.format(detail=detail) for detail in details)
    return [texts.refine_step_headings[step.value], *lines] if lines else []


# The next steps that need no person: the item is Ready, it waits for open items to close, or its
# job failed and the next round tries again (#3632).
_WITHOUT_A_PERSON: Final[frozenset[NextStep]] = frozenset(
    {NextStep.READY, NextStep.BLOCKED, NextStep.RETRY}
)


def _going_on(plan: RefinePlan) -> list[Item]:
    """The items of the round that go on without a person, in the order of the plan (#3632)."""
    return [r.item for r in plan.refined_items if r.next_step in _WITHOUT_A_PERSON] + [
        w.item for w in plan.waiting_items if w.step in _WITHOUT_A_PERSON
    ]


def render_refine_plan(plan: RefinePlan) -> str:
    """Formats the refinement plan for CLI stdout report: the items grouped by next step, then
    the items whose model call failed (#1758)."""
    lines: list[str] = [MESSAGES.roadmap.refine_title.format(repo=plan.repo)]
    if plan.web_search_off:
        lines.append(MESSAGES.roadmap.refine_web_search_off.format(reason=plan.web_search_off))
    if not (plan.refined_items or plan.waiting_items or plan.failed_items):
        lines.append(MESSAGES.roadmap.refine_none)
        return "\n".join(lines)

    going_on = _going_on(plan)
    lines.append(MESSAGES.roadmap.refine_going_on.format(count=len(going_on)))
    lines.extend(
        MESSAGES.roadmap.refine_item_line.format(number=item.number, title=item.title)
        for item in going_on
    )
    for step in NextStep:
        lines.extend(_step_lines(plan, step))

    if plan.failed_items:
        lines.append(MESSAGES.roadmap.refine_failed_heading)
        lines.extend(
            MESSAGES.roadmap.refine_failed_line.format(
                number=failure.item.number,
                title=failure.item.title,
                error=failure.error,
                violations=failure.violations,
            )
            for failure in plan.failed_items
        )

    return "\n".join(lines)


__all__ = [
    "AcceptanceCriterion",
    "CannotBuild",
    "DeferredPart",
    "DesignOption",
    "JobCheck",
    "JobFailure",
    "NextStep",
    "PlannedDeferral",
    "QuestionAnswer",
    "RefineApplied",
    "RefineContext",
    "RefineFailure",
    "RefinePlan",
    "RefineReply",
    "RefineWriter",
    "RefinedItem",
    "RefinementProposal",
    "TitleDependencies",
    "WaitingItem",
    "WebSearch",
    "agent_commands",
    "alert_number_of",
    "apply_refine",
    "body_dependencies",
    "body_questions",
    "check_ready",
    "collect_context",
    "comments_without_jobs",
    "dry_run_refine",
    "form_check_details",
    "form_checks",
    "inspect_checkout",
    "judge_findings_need_facts",
    "needs_investigation",
    "next_step_of",
    "plan_refine",
    "raise_for_failed_items",
    "refine_due_reason",
    "refine_left_out",
    "render_proposal_section",
    "render_refine_plan",
    "replies_after_marker",
    "replies_since_refine",
    "sanitize_text",
    "select_candidates",
    "step_comment",
    "title_dependencies",
    "urgent_check_unread",
    "validate_proposal",
    "web_search_of",
]
