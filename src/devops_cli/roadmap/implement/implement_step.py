"""`devops roadmap implement` (#2664): one task group of a staged change, run in one bounded
context.

A change is `openspec/changes/<issue>-<slug>/` in a checkout, and its `tasks.md` holds numbered
groups (`## <n>. <title>`). A step reads one group and builds the inputs the model gets: the
`AGENTS.md` of the checkout and the sections of the documents it routes the group to (`step_rules`),
the item's title, problem and acceptance criteria, the change's `proposal.md`, `design.md` and
`tasks.md`, the group, and the files the group names, packed. It counts their tokens before the
first request and refuses a step that does not fit the window of `ai.tasks.implement`.

The run is one pydantic-ai agent on the harness's `Coder`, tuned where its parts are public: a
stock shell that waits for each command up to the command limit, a smaller cap on each tool
result, and the window of the task. The step
judges the exit, not the model: the tasks of the group change only in their checkboxes, the
verification commands pass, the static checks pass on the changed files, and the hooks pass. Then
the job ticks every task of the group (#3488), so a model that did the work and forgot the ticks
does not stop the step. Then the step commits the checkout, or it resets it to the commit where
the step started (#6559). A step writes nothing to GitHub.
"""

from __future__ import annotations

import contextlib
import logging
import re
import shlex
import shutil
import subprocess
import tempfile
import time
from collections import Counter
from collections.abc import Callable, Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass, field, replace
from enum import StrEnum
from http import HTTPStatus
from pathlib import Path, PurePosixPath
from typing import TYPE_CHECKING, Any, Final, Protocol, cast

from pydantic import BaseModel, ConfigDict
from pydantic_ai import Agent, Tool, capture_run_messages
from pydantic_ai.capabilities import AbstractCapability, LocalWorkspace
from pydantic_ai.conversation import Conversation
from pydantic_ai.exceptions import (
    AgentRunError,
    ModelAPIError,
    ModelContextWindowExceededError,
    ModelHTTPError,
    ModelRequestTimeout,
    UnexpectedModelBehavior,
    UsageLimitExceeded,
)
from pydantic_ai.messages import (
    ModelMessage,
    ModelRequest,
    ModelResponse,
    TextPart,
    ToolCallPart,
    UserPromptPart,
)
from pydantic_ai.settings import ModelSettings
from pydantic_ai.toolsets import AbstractToolset
from pydantic_ai.usage import RunUsage, UsageLimits
from pydantic_ai_harness.compaction import ClearToolResults, WarnNearLimits
from pydantic_ai_harness.file_system import FileSystem
from pydantic_ai_harness.shell import Shell
from pydantic_ai_harness.tool_output_limits import Band, ToolOutputLimits, Truncate

from devops_cli.ai.client.models import AICredentialsError
from devops_cli.ai.context_budget import count_tokens
from devops_cli.ai.task_loader import load_task_prompt
from devops_cli.ci.fail_to_pass import is_test_file
from devops_cli.ci.typecheck import typecheck_argv, typecheck_files
from devops_cli.config.commands import (
    BIN_GIT,
    BIN_PYTEST,
    BIN_RUFF,
    BIN_UV,
)
from devops_cli.config.constants import (
    CONST_AI_GATEWAY_PROVIDER,
    CONST_OPENSPEC_CHANGES_DIR,
    CONST_PRE_COMMIT_COMMIT_STAGE,
    CONST_ROADMAP_IMPLEMENT_COMMENTS_MAX_TOKENS,
    CONST_ROADMAP_IMPLEMENT_CRITERIA_HEADINGS,
    CONST_ROADMAP_IMPLEMENT_DIFF_CHARS,
    CONST_ROADMAP_IMPLEMENT_DIFF_READ_CHARS,
    CONST_ROADMAP_IMPLEMENT_FIX_GROUP,
    CONST_ROADMAP_IMPLEMENT_LOG_CHARS,
    CONST_ROADMAP_IMPLEMENT_OUTPUT_TAIL_LINES,
    CONST_ROADMAP_IMPLEMENT_OUTPUT_WINDOW_SHARE,
    CONST_ROADMAP_IMPLEMENT_PROBLEM_HEADINGS,
    CONST_ROADMAP_IMPLEMENT_REASON_CHARS,
    CONST_ROADMAP_IMPLEMENT_REASON_PATHS,
    CONST_ROADMAP_IMPLEMENT_REASON_TESTS,
    CONST_ROADMAP_IMPLEMENT_TOOL_MAX_CHARS,
    CONST_ROADMAP_IMPLEMENT_TURN_RESERVE_TOKENS,
    CONST_ROADMAP_IMPLEMENT_VERIFY_CHARS,
)
from devops_cli.config.settings import RoadmapImplementConfig, load_settings
from devops_cli.core.process import run_subprocess
from devops_cli.exceptions.ai_pydantic import LimitReached, OutputCapReached
from devops_cli.exceptions.roadmap import OverWindowError, RoadmapImplementError
from devops_cli.lang import MESSAGES
from devops_cli.output import print_muted
from devops_cli.roadmap.agent_run import (
    ToolErrorClass,
    body_error_text,
    bounded_text,
    drain_events,
    ensure_agent_run_context,
    model_call_error,
    record_run_spend,
)
from devops_cli.roadmap.agent_run import ToolOutcome as AgentToolOutcome
from devops_cli.roadmap.failure import (
    ACTION_BY_CLASS,
    FailureAction,
    FailureClass,
    FailureEvidence,
    classify_failure,
)
from devops_cli.roadmap.fence import code_fence
from devops_cli.roadmap.implement.implement_amend import parse_request
from devops_cli.roadmap.implement.implement_base_replay import (
    BaseReplay,
    BaseStatus,
    VerifiedCommand,
    replay_group_tests,
)
from devops_cli.roadmap.implement.implement_broker import (
    BrokerSpend,
    StepBroker,
    live_broker,
    start_step_broker,
    stop_step_broker,
)
from devops_cli.roadmap.implement.implement_comments import StepComments
from devops_cli.roadmap.implement.implement_disk import end_step
from devops_cli.roadmap.implement.implement_hooks import commit_stage, hook_ids
from devops_cli.roadmap.implement.implement_limits import (
    BudgetExtension,
    ItemSpend,
    StepBudget,
    TokenCap,
    limit_class_if_limit,
    limit_hooks,
)
from devops_cli.roadmap.implement.implement_output_cap import output_cap_hooks
from devops_cli.roadmap.implement.implement_shell import shell_timeout_hooks, step_shell
from devops_cli.roadmap.implement.implement_strategy import (
    AttemptStrategy,
    repo_map_section,
    strategy_for,
)
from devops_cli.roadmap.implement.implement_strays import stray_files, unplanned_paths
from devops_cli.roadmap.implement.implement_test_form import (
    TestForm,
    collected_items,
    named_forms,
)
from devops_cli.roadmap.implement.implement_test_names import lost_since, unrecorded_tests
from devops_cli.roadmap.implement.implement_tool_log import ToolCallLog
from devops_cli.roadmap.implement.implement_trace import ImplementTrace
from devops_cli.roadmap.item_comments import (
    FittedComments,
    SectionForm,
    comments_left_out,
    fit_comments,
)
from devops_cli.roadmap.mcp import ROLE_IMPLEMENTATION, build_roadmap_mcp_toolset
from devops_cli.roadmap.plan_read import PlanReadError, group_files
from devops_cli.roadmap.runner_tools import checkout_environment
from devops_cli.roadmap.step_commit import step_commit_title
from devops_cli.roadmap.step_files import (
    CHECKBOXES,
    MARKDOWN,
    GroupTask,
    TaskGroup,
    file_lines,
    named_files,
    packed_file,
    parse_task_groups,
    section_text,
)
from devops_cli.roadmap.step_rules import rules_sections
from devops_cli.roadmap.toolchains import DEVOPS_CLI_PRESET, ToolchainPreset
from devops_cli.roadmap.tools import HOLDER_IMPLEMENT, tool_names, tools_table
from devops_cli.roadmap.verification_command import read_verification, shown, verification_class
from devops_cli.security.sanitizer import mask_secrets

if TYPE_CHECKING:
    from devops_cli.roadmap.stores.store import Item

_CHANGE_DOCUMENTS = ("proposal.md", "design.md", "tasks.md")
_PROMPT = "roadmap_implement_step.md"


def hooks_sentence(hooks: Path | None = None) -> str:
    """Render the trusted hook IDs sentence for `roadmap_implement_step.md` (#4645)."""
    ids = hook_ids(hooks)
    if not ids:
        return (
            "There are no hooks configured at the base commit; "
            "no pre-commit hook runs on your changed files."
        )
    listed = ", ".join(f"`{hook_id}`" for hook_id in ids)
    return (
        "The step runs the hooks of the project on your changed files, "
        f"as git commit runs them in a workstation: {listed}."
    )


def step_checks(preset: ToolchainPreset = DEVOPS_CLI_PRESET) -> str:
    """Render the preset-dependent static gate instructions for `roadmap_implement_step.md`."""
    if preset.step_gates != "ruff-mypy":
        return ""
    return (
        " The job formats the changed Python files after your run, so do not run `ruff format`. "
        "`ruff check` still runs on every changed Python file. `mypy` runs with the options of "
        "`devops ci` (`--strict`) on the changed files under `src/` only, as the gate does. "
        "It runs no type check on a test file. If `ruff check` or `mypy` reports an error, "
        "you get an extra turn with the text of the error."
    )


def step_instructions(
    hooks: Path | None = None, *, preset: ToolchainPreset = DEVOPS_CLI_PRESET
) -> str:
    """The instructions of the implement step: the prompt with its tools table, trusted hook IDs,
    and preset check description (#4633, #4645, #6527)."""
    return load_task_prompt(
        _PROMPT,
        tools=tools_table(),
        hooks=hooks_sentence(hooks),
        step_checks=step_checks(preset),
    )


# The start, in lower case, of the title of each section in which the refine job writes one
# acceptance criterion (`### Requirement: <name>` and its scenarios).
_REQUIREMENT_PREFIX = "requirement:"
# The start of an HTML comment, such as a marker of a job in an issue body.
_COMMENT_OPEN = "<!--"


def step_usage_limits(implement: RoadmapImplementConfig | None = None) -> UsageLimits:
    """The limits of the run of a step when the caller gives none: the loop guard of the job
    (#3206), `roadmap.implement.max_requests` and `max_tool_calls` of `implement`, or of the
    settings as they are now (#5440)."""
    limits = implement or load_settings().roadmap.implement
    return UsageLimits(request_limit=limits.max_requests, tool_calls_limit=limits.max_tool_calls)


_REGEX_META = re.compile(r"[\\.^$*+?{}\[\]()|]")


def _literal_pattern(command: str) -> str:
    """Escape regex metacharacters in literal verification commands passed to
    `RequireVerification` (#6527)."""
    return _REGEX_META.sub(lambda match: f"\\{match.group(0)}", command)


def project_checks(group: TaskGroup, preset: ToolchainPreset = DEVOPS_CLI_PRESET) -> list[str]:
    """The checks that `RequireVerification` expects for `group`: the verification commands of
    `group` and the static check of `preset`, once each."""
    checks = list(group.verification_commands)
    if preset.static_check is not None:
        check = shlex.join(preset.static_check)
        if check not in checks:
            checks.append(check)
    return checks


class StepClass(StrEnum):
    """The class of a step, which selects its ladder of model tiers (#3060): a group of a change
    is `edit`, and the fix of a failed check is `repair`."""

    EDIT = "edit"
    REPAIR = "repair"


class ItemReader(Protocol):
    """What a step reads of the roadmap: the item of an issue number. `RoadmapStore` satisfies it,
    and so does the item of an evaluation fixture (#3030)."""

    def item(self, number: int) -> Item | None:
        """The item numbered `number`, or None when that issue is no item."""


def issue_inputs(item: Item) -> str:
    """The title of the item, then its problem and its acceptance criteria, with no HTML comment.
    The refine job writes each criterion as a `Requirement:` section after its `Acceptance
    criteria` heading, at the same level, so these sections come too: the criteria section alone
    ends at the first of them. `section_text` reads the body before `_without_comments` so each
    section stops at a job block marker (#6626). An issue that holds none of the sections gives its
    whole body."""
    clean = _without_comments(item.body)
    wanted = (
        CONST_ROADMAP_IMPLEMENT_PROBLEM_HEADINGS
        | CONST_ROADMAP_IMPLEMENT_CRITERIA_HEADINGS
        | _requirement_titles(clean)
    )
    extracted = section_text(item.body, wanted)
    text = _without_comments(extracted).strip() if extracted else clean.strip()
    return f"# Item #{item.number}: {item.title}\n\n{text}"


def _without_comments(body: str) -> str:
    """`body` without its top-level HTML comment blocks, such as the markers of the jobs and the
    `checked-at` line of refine. In CommonMark, which GitHub uses, a block that starts with `<!--`
    ends at the line that holds `-->`; a comment in a code block is text and stays."""
    lines = file_lines(body)
    for token in reversed(MARKDOWN.parse(body)):
        if (
            token.type == "html_block"
            and token.level == 0
            and token.map is not None
            and token.content.lstrip().startswith(_COMMENT_OPEN)
        ):
            del lines[token.map[0] : token.map[1]]
    return "".join(lines)


def _requirement_titles(body: str) -> frozenset[str]:
    """The top-level headings of `body`, in lower case as `section_text` compares them, whose
    title starts with `Requirement:`."""
    tokens = MARKDOWN.parse(body)
    titles = (
        tokens[index + 1].content.strip().casefold()
        for index, token in enumerate(tokens)
        if token.type == "heading_open" and token.level == 0
    )
    return frozenset(title for title in titles if title.startswith(_REQUIREMENT_PREFIX))


def find_change(source: Path, item: int, *, archived: bool = False) -> Path:
    """The one folder `openspec/changes/<item>-*/` of the checkout. With `archived`, a change that
    `openspec archive` moved is found too, at `openspec/changes/archive/<date>-<item>-*/`: a fix
    step runs after the archive."""
    pattern = f"{item}-*"
    changes = source / CONST_OPENSPEC_CHANGES_DIR
    found = sorted(path for path in changes.glob(pattern) if path.is_dir())
    if archived and not found:
        dated = f"[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]-{pattern}"
        found = sorted(path for path in (changes / "archive").glob(dated) if path.is_dir())
    if not found:
        raise RoadmapImplementError(MESSAGES.roadmap.implement_no_change.format(pattern=pattern))
    if len(found) > 1:
        raise RoadmapImplementError(
            MESSAGES.roadmap.implement_many_changes.format(
                pattern=pattern, names=", ".join(path.name for path in found)
            )
        )
    return found[0]


@dataclass(frozen=True)
class FixRequest:
    """A failed check for a fix step (#2665): its name, and its log. The step reads the last
    `CONST_ROADMAP_IMPLEMENT_LOG_CHARS` characters of the log. `extra_paths` are files that the
    plan does not name and whose failure the change causes: the fix may change them too (#6116)."""

    check: str
    log: str
    extra_paths: tuple[str, ...] = ()


@dataclass(frozen=True)
class EarlierStop:
    """The facts of the stop of the earlier Job (#4071): the end of the log of the check that
    failed, and the files that a rebase left in conflict. The first step of a run gets them."""

    check_log: str = ""
    conflict_files: tuple[str, ...] = ()

    def section(self) -> str:
        """The text under the heading `# The stop of the earlier Job`, or empty when the stop left
        no log and no file."""
        texts = MESSAGES.roadmap
        parts: list[str] = []
        if self.check_log:
            log = self.check_log[-CONST_ROADMAP_IMPLEMENT_LOG_CHARS:]
            parts.append(texts.implement_earlier_stop_log.format(fence=code_fence(log), log=log))
        if self.conflict_files:
            files = "\n".join(f"- {path}" for path in self.conflict_files)
            parts.append(texts.implement_earlier_stop_files.format(files=files))
        if not parts:
            return ""
        return texts.implement_earlier_stop.format(body="\n\n".join(parts))


def fix_group(fix: FixRequest, groups: Sequence[TaskGroup]) -> TaskGroup:
    """The group of a fix step: one task that names the check, with the verification commands of
    every group of the change, and the number `CONST_ROADMAP_IMPLEMENT_FIX_GROUP`. The task also
    names the extra paths of the fix, which the step lets it change (#6116)."""
    title = MESSAGES.roadmap.implement_fix_title.format(check=fix.check)
    task = MESSAGES.roadmap.implement_fix_task.format(check=fix.check)
    if fix.extra_paths:
        paths = ", ".join(f"`{path}`" for path in fix.extra_paths)
        task += " " + MESSAGES.roadmap.implement_fix_extra_paths.format(paths=paths)
    commands = tuple(dict.fromkeys(c for group in groups for c in group.verification_commands))
    return TaskGroup(
        number=CONST_ROADMAP_IMPLEMENT_FIX_GROUP,
        title=title,
        tasks=(GroupTask(text=task, ticked=False, verification=commands),),
        text=f"## {CONST_ROADMAP_IMPLEMENT_FIX_GROUP}. {title}\n\n- {task}",
    )


@dataclass(frozen=True)
class StepInputs:
    """What one step gives the model: the instructions, the user message, and their tokens.
    `change` is the change folder, and `tasks_md` is the text of its `tasks.md` before the run,
    read with its line ends. The job writes that text back after each turn. `item_title` is the
    title of the item, which gives the type and the scope of the step commit. `hooks` is the
    trusted configuration of the hooks (`trusted_config`), or None when the repository has no hook
    (#3043). `recorded_tests` holds each test, as `path::name`, that the step may lose (#3490).
    `comments` are the comments of the item that the message holds, whole or in its index, and
    `step_comments` are all the comments of the run, which the tool `read_comment` reads (#6167)."""

    group: TaskGroup
    change: Path
    tasks_md: str
    item_title: str
    instructions: str
    message: str
    tokens: int
    fix: FixRequest | None = None
    hooks: Path | None = None
    recorded_tests: frozenset[str] = frozenset()
    preset: ToolchainPreset = DEVOPS_CLI_PRESET
    comments: FittedComments = field(default_factory=FittedComments)
    step_comments: StepComments | None = None


def _files_section(source: Path, group: TaskGroup) -> str:
    """The packed files of the group, each under its path."""
    parts = [
        f"## {path.relative_to(source.resolve())}\n\n```\n{packed_file(path)}\n```"
        for path in named_files(source, group)
    ]
    return "# Files the group names (signatures only)\n\n" + "\n\n".join(parts) if parts else ""


def _chosen_group(
    groups: Sequence[TaskGroup], group: int, fix: FixRequest | None, change: Path
) -> TaskGroup:
    """The group the step runs: the synthetic group of a fix, else group `group` of the change."""
    if fix is not None:
        return fix_group(fix, groups)
    chosen = next((candidate for candidate in groups if candidate.number == group), None)
    if chosen is None:
        raise RoadmapImplementError(
            MESSAGES.roadmap.implement_no_group.format(
                change=change.name,
                group=group,
                groups=", ".join(str(candidate.number) for candidate in groups) or "none",
            )
        )
    return chosen


def _log_section(fix: FixRequest | None) -> str:
    """The last characters of the log of a failed check, under their heading."""
    if fix is None:
        return ""
    return f"# The log of the failed check\n\n{fix.log[-CONST_ROADMAP_IMPLEMENT_LOG_CHARS:]}"


def _tasks_file_section(source: Path, change: Path, fix: FixRequest | None) -> str:
    """The path of the `tasks.md` of the change in the checkout, under its heading. A fix step
    ticks no task, so it gets none."""
    if fix is not None:
        return ""
    return f"# The tasks file\n\n`{(change / 'tasks.md').relative_to(source).as_posix()}`"


def build_step_inputs(
    store: ItemReader,
    *,
    item: int,
    group: int,
    source: Path,
    window: int,
    fix: FixRequest | None = None,
    earlier: EarlierStop | None = None,
    preset: ToolchainPreset = DEVOPS_CLI_PRESET,
    comments: StepComments | None = None,
    hooks: Path | None = None,
) -> StepInputs:
    """The inputs of group `group` of item `item`, read from the checkout `source`. With `fix`,
    the group is the fix of that failed check and `group` is not read. With `earlier`, the message
    holds the stop of the earlier Job (#4071). With `comments`, the message holds the comments of
    the item after the documents of the change, in the room that the other inputs leave under the
    limit and in at most `CONST_ROADMAP_IMPLEMENT_COMMENTS_MAX_TOKENS` tokens: the newest whole,
    the older ones in an index (#6167). The comments never take the inputs over the limit.

    Raises `RoadmapImplementError` for an issue that is no Item, a change that is not in the
    checkout, a group the change lacks, and inputs that measure more than `window` minus
    `CONST_ROADMAP_IMPLEMENT_TURN_RESERVE_TOKENS` tokens.
    """
    held = store.item(item)
    if held is None:
        raise RoadmapImplementError(MESSAGES.roadmap.implement_not_item.format(number=item))
    change = find_change(source, item, archived=fix is not None)
    documents = {name: (change / name).read_text(encoding="utf-8") for name in _CHANGE_DOCUMENTS}
    raw_tasks = (change / "tasks.md").read_text(encoding="utf-8", newline="")
    groups = parse_task_groups(raw_tasks)
    twice = duplicate_group(groups)
    if twice is not None:
        raise RoadmapImplementError(
            MESSAGES.roadmap.implement_duplicate_group.format(change=change.name, group=twice)
        )
    chosen = _chosen_group(groups, group, fix, change)
    head = [
        *rules_sections(source, chosen),
        issue_inputs(held),
        *(f"# {name} of the change\n\n{text.strip()}" for name, text in documents.items()),
    ]
    tail = [
        f"# Your group\n\n{chosen.text}",
        _tasks_file_section(source, change, fix),
        earlier.section() if earlier is not None else "",
        _log_section(fix),
        _files_section(source, chosen),
    ]
    message = "\n\n".join(section for section in (*head, *tail) if section)
    instructions = step_instructions(hooks, preset=preset)
    tokens = count_tokens(instructions) + count_tokens(message)
    limit = window - CONST_ROADMAP_IMPLEMENT_TURN_RESERVE_TOKENS
    fitted = FittedComments()
    if comments is not None and tokens <= limit:
        message, tokens, fitted = _with_comments(
            comments, head, tail, instructions, (message, tokens), limit
        )
    if tokens > limit:
        raise OverWindowError(
            MESSAGES.roadmap.implement_over_window.format(
                measured=tokens,
                limit=limit,
                window=window,
                reserve=CONST_ROADMAP_IMPLEMENT_TURN_RESERVE_TOKENS,
            ),
            measured=tokens,
            limit=limit,
        )
    return StepInputs(
        group=chosen,
        change=change,
        tasks_md=raw_tasks,
        item_title=held.title,
        instructions=instructions,
        message=message,
        tokens=tokens,
        fix=fix,
        preset=preset,
        comments=fitted,
        step_comments=comments,
    )


def _with_comments(
    comments: StepComments,
    head: Sequence[str],
    tail: Sequence[str],
    instructions: str,
    plain: tuple[str, int],
    limit: int,
) -> tuple[str, int, FittedComments]:
    """The message with the section of the comments between `head` and `tail`, its tokens, and the
    comments that it holds. The section gets the room that `plain`, the message with no comment,
    leaves under `limit` (#6167). The join of the sections can count a few tokens more than its
    parts: a section that would take the inputs over the limit stays out. When no section fits,
    the message holds the one line of `comments_left_out` in its place, so the agent knows to
    read the comments with `read_comment`; the line stays out only when it too would take the
    inputs over the limit."""
    form = SectionForm(comments.plan_at)
    room = min(CONST_ROADMAP_IMPLEMENT_COMMENTS_MAX_TOKENS, limit - plain[1])
    fitted = fit_comments(comments.held, room, form)
    if fitted.tokens:
        joined = _joined(head, form.text(fitted), tail, instructions)
        if joined[1] <= limit:
            return (*joined, fitted)
    left_out = FittedComments(unlisted=len(comments.held))
    if comments.held:
        joined = _joined(
            head, comments_left_out(comments.held, comments.plan_at), tail, instructions
        )
        if joined[1] <= limit:
            return (*joined, left_out)
    return (*plain, left_out)


def _joined(
    head: Sequence[str], section: str, tail: Sequence[str], instructions: str
) -> tuple[str, int]:
    """The message with `section` between `head` and `tail`, and the tokens of the inputs."""
    message = "\n\n".join(part for part in (*head, section, *tail) if part)
    return message, count_tokens(instructions) + count_tokens(message)


# ── The outcome ───────────────────────────────────────────────────────────────────────────


class StepStatus(StrEnum):
    """How a step ended: its group is committed, or the step stopped and reset the checkout."""

    DONE = "done"
    STOPPED = "stopped"


class TierSpend(BaseModel):
    """The requests and tokens that one tier of the ladder spent for a step (#3060), the shell calls
    of that tier through the step broker included (#3820). `cache_read_tokens` is the part of
    `input_tokens` that the provider read from its cache (#4387)."""

    model_config = ConfigDict(frozen=True)

    requests: int = 0
    input_tokens: int = 0
    cache_read_tokens: int = 0
    output_tokens: int = 0

    def plus(self, run: _Run) -> TierSpend:
        """This spend and the spend of `run`."""
        return TierSpend(
            requests=self.requests + run.requests,
            input_tokens=self.input_tokens + run.input_tokens,
            cache_read_tokens=self.cache_read_tokens + run.cache_read_tokens,
            output_tokens=self.output_tokens + run.output_tokens,
        )

    def plus_shell(self, spend: BrokerSpend) -> TierSpend:
        """This spend and the shell calls of the step through its broker (#3820)."""
        return TierSpend(
            requests=self.requests + spend.requests,
            input_tokens=self.input_tokens + spend.input_tokens,
            cache_read_tokens=self.cache_read_tokens + spend.cache_read_tokens,
            output_tokens=self.output_tokens + spend.output_tokens,
        )


@dataclass
class StepConversation:
    """One `Conversation` carried across the task groups of an item (#6527)."""

    current: Conversation | None = None


class StepOutcome(BaseModel):
    """The report of a step. `reason` is why a stopped step stopped: the class and the message of
    the pydantic-ai error that ended the run, with the counts of refused and retried tool calls
    (#2758), or the first exit check that failed. `commit` is the commit of a done step. `diff` is
    the diff of the work that a stopped step discarded, with secrets masked and cut to
    `CONST_ROADMAP_IMPLEMENT_DIFF_CHARS` characters, and `diff_cut` says that it was cut (#2721).
    `tool_calls` counts the tool calls of the replies (#3030). `removed` lists the stray files that
    the step deleted (#3092). `repair_rounds` counts the extra turns that the step used (#3043).
    `tier` is the last tier that the step ran on, `tiers` names every tier it attempted, and
    `tier_spend` holds the requests and tokens of each tier (#3060), the shell calls of that tier
    through the broker of the step included (#3820). `failure_class` is the class of a stopped
    step, when the step knows its cause (#3476). `first_request_tokens` is the input
    tokens of the first model request of the step, which is the size of that request (#3499), and
    0 when no request got a reply. `largest_request_tokens` is the input tokens of the largest
    model request of the step (#4587), and 0 when no request got a reply.
    `planned_requests` are the requests a dry run lists. `fail_to_pass` is the replay of a behavior group's tests on its base commit,
    and `verified` holds the verify commands of a group of kind `other`, of a done step (#3042).
    `extension` is the one extension of the token budget that the step got, with the counts that
    gave it (#4394), or None. `cache_read_tokens` is the part of `input_tokens` that the provider
    read from its cache (#4387). `comments` names each comment of the item that the inputs of the
    step held whole (#6167). `tool_counts` holds the count of each tool that the step called (#3148)."""

    model_config = ConfigDict(frozen=True)

    item: int
    group: int
    title: str
    status: StepStatus
    reason: str = ""
    last_message: str = ""
    commit: str = ""
    diff: str = ""
    diff_cut: bool = False
    requests: int = 0
    tool_calls: int = 0
    input_tokens: int = 0
    cache_read_tokens: int = 0
    output_tokens: int = 0
    removed: tuple[str, ...] = ()
    repair_rounds: int = 0
    tier: str = ""
    tiers: tuple[str, ...] = ()
    tier_spend: dict[str, TierSpend] = {}
    failure_class: FailureClass | None = None
    first_request_tokens: int = 0
    first_request_input_tokens: int = 0
    largest_request_tokens: int = 0
    limit_class: str = ""
    dry_run: bool = False
    planned_requests: tuple[str, ...] = ()
    fail_to_pass: BaseReplay | None = None
    verified: tuple[VerifiedCommand, ...] = ()
    extension: BudgetExtension | None = None
    comments: tuple[str, ...] = ()
    tool_counts: dict[str, int] = {}
    tool_errors: int = 0
    tool_error_counts: dict[str, int] = {}
    tool_error_classes: dict[str, dict[str, int]] = {}


# ── The agent ─────────────────────────────────────────────────────────────────────────────


# The folder of repository Agent Skills loaded for every implement step (#6527).
_SKILLS_DIR: Final[str] = ".agents/skills"


def _tune(
    capability: AbstractCapability[None],
    window: int,
    home: Path,
    source: Path,
    tool_retries: int,
) -> AbstractCapability[None]:
    """One part of `Coder`, changed for a step: the shell is `step_shell` with no allowed or
    denied command list, the file tools take the failures in a row of
    `roadmap.implement.tool_retries` (#5440) in place of the 5 of `Coder`, the tool results get the
    cap of a step, and the context controls get the window of the task, in place of the
    registry's."""
    if isinstance(capability, Shell):
        return step_shell(home, source)
    if isinstance(capability, FileSystem):
        return replace(
            capability,
            tools=[*capability.tools, "create_directory"],
            max_retries=tool_retries,
        )
    if isinstance(capability, ClearToolResults | WarnNearLimits):
        return replace(capability, context_window=window)
    if isinstance(capability, ToolOutputLimits):
        cap = CONST_ROADMAP_IMPLEMENT_TOOL_MAX_CHARS
        return replace(capability, bands=[Band(over=cap, action=Truncate(max_chars=cap))])
    return capability


def output_cap(window: int) -> int:
    """The output cap of one model reply of a step, in tokens: a share of the context `window` of
    the task (`CONST_ROADMAP_IMPLEMENT_OUTPUT_WINDOW_SHARE`)."""
    return window // CONST_ROADMAP_IMPLEMENT_OUTPUT_WINDOW_SHARE


def request_timeout_seconds() -> float:
    """The deadline of one model call of a step, in seconds: the setting
    `roadmap.implement.request_timeout_seconds`."""
    return load_settings().roadmap.implement.request_timeout_seconds


def _ladder_tiers(step_class: StepClass, ladder: Sequence[str] | None = None) -> list[str]:
    """The tiers of `step_class`, weakest first: the `ladder` argument, else the setting
    `roadmap.implement.ladder`. A repeated or empty name counts once or not at all. An empty list
    runs the step on the model it was given, with no tier name (#3060)."""
    names = ladder
    if names is None:
        names = load_settings().roadmap.implement.ladder.get(step_class.value, ())
    return list(dict.fromkeys(name.strip() for name in names if name.strip()))


def _gateway_tier_health(tiers: Sequence[str]) -> dict[str, bool]:
    """Whether the gateway serves each tier now (#3060). A process that sends its steps to no
    gateway has no tier health to read, and every tier is healthy."""
    settings = load_settings()
    names = list(tiers)
    if settings.ai.provider != CONST_AI_GATEWAY_PROVIDER:
        return dict.fromkeys(names, True)
    from devops_cli.ai.gateway import GatewayRouter

    return GatewayRouter(config=settings.ai).tier_health(names)


def _tier_for_attempt(
    tiers: Sequence[str],
    attempt: int,
    tier_health: Callable[[Sequence[str]], Mapping[str, bool]],
) -> tuple[str, int]:
    """The first tier at or after `attempt` that the gateway reports healthy, and its index.
    When no tier from `attempt` is healthy, the tier of `attempt` itself: the call reports the
    failure, and a health endpoint that is down stops no step (#3060)."""
    if not tiers:
        return "", attempt
    health = tier_health(tiers)
    for index in range(min(attempt, len(tiers)), len(tiers)):
        if health.get(tiers[index], True):
            return tiers[index], index
    return tiers[min(attempt, len(tiers) - 1)], min(attempt, len(tiers) - 1)


IMPLEMENT_LOCAL_TOOL_NAMES: Final[frozenset[str]] = frozenset(tool_names(HOLDER_IMPLEMENT))


def build_agent(
    model: Any,
    source: Path,
    instructions: str,
    window: int,
    home: Path,
    log: ToolCallLog,
    budget: StepBudget,
    *,
    checks: Sequence[str] = (),
    mcp_toolset: AbstractToolset[Any] | None = None,
    tools: Sequence[Tool[None]] = (),
) -> Agent[None, str]:
    """The agent of a step, with `tools` beside those of the harness, such as `read_comment`
    (#6167): stock `Coder` on a local workspace at `source`, with `repo_context` enabled, `Skills`
    over `.agents/skills`, `RequireVerification` with `checks`, `WrapUpAtLimits`, `step_shell` with
    the scratch `home`, and the hooks of `log` for its tool calls (#2758, #6527). It has no
    `delegate_task` tool, so the limits of a run cover the whole step. Each model call has an
    output cap, a share of `window`, and a deadline (#2869). Before each request the agent compares
    `budget` with its limits (#3053). The shell is no security boundary: the runner pod is the
    sandbox."""
    from pydantic_ai_harness.coder import Coder
    from pydantic_ai_harness.require_verification import RequireVerification
    from pydantic_ai_harness.skills import Skills
    from pydantic_ai_harness.wrap_up_at_limits import WrapUpAtLimits

    from devops_cli.ai.client.style_request import with_style_request

    coder = Coder[None](
        instructions=with_style_request(instructions),
        autonomy="max",
        repo_context=True,
        sub_agents=False,
    )
    # The visitor replaces leaves and removes none, so the tree is never empty.
    tuned = cast(
        AbstractCapability[None],
        coder.visit_and_replace(
            lambda leaf: _tune(leaf, window, home, source, log.limits.tool_retries)
        ),
    )
    toolsets = [mcp_toolset] if mcp_toolset is not None else None
    return Agent(
        model,
        output_type=str,
        tools=list(tools),
        toolsets=toolsets,
        retries={"tools": log.limits.tool_retries},
        model_settings=ModelSettings(
            max_tokens=output_cap(window),
            request_timeout=request_timeout_seconds(),
        ),
        capabilities=[
            LocalWorkspace(source),
            tuned,
            Skills[None](_SKILLS_DIR, missing_directories="skip"),
            RequireVerification[None](
                verification_commands=[_literal_pattern(check) for check in checks]
            ),
            WrapUpAtLimits[None](),
            log.hooks(),
            shell_timeout_hooks(load_settings().roadmap.implement.command_timeout_seconds),
            output_cap_hooks(output_cap(window)),
            limit_hooks(budget),
        ],
    )


@dataclass(frozen=True)
class _Run:
    """What a turn left: why it ended early (the class and the message of the pydantic-ai error,
    with the counts of `ToolCallLog`, or empty), the last text of the model, what it spent, and
    the conversation to continue when it ended, and the conversation to resume when a new send of
    the request can fix the error that ended it (#2794). `provider_error` says that a failed model
    call ended it, which moves the step to the next tier (#3060). `failure_class` is the class of
    `reason`: the output cap, or what the classifier reads in the text of the error (#3476). The
    tier decision and the stop of the step read this one class. `largest_request_tokens` is the
    input tokens of the largest request with a reply (#4587). `first_request_tokens` is the input
    tokens of the first request that got a reply, which is the size of that request (#3499), and 0
    when no request got one. `cache_read_tokens` is the part of `input_tokens` that the provider
    read from its cache (#4387)."""

    reason: str
    last_message: str
    requests: int
    input_tokens: int
    output_tokens: int
    cache_read_tokens: int = 0
    tool_calls: int = 0
    conversation: Conversation | None = None
    resend: Conversation | None = None
    provider_error: bool = False
    failure_class: FailureClass | None = None
    first_request_tokens: int = 0
    first_request_input_tokens: int = 0
    largest_request_tokens: int = 0
    limit_class: str = ""

    def then(self, later: _Run) -> _Run:
        """This turn followed by `later`, which continued its conversation: the end and the last
        text of `later`, and the spend of both. The first request stays that of this turn, unless
        this turn got no reply. The largest request is the larger of the two turns."""
        return _Run(
            reason=later.reason,
            last_message=later.last_message or self.last_message,
            requests=self.requests + later.requests,
            input_tokens=self.input_tokens + later.input_tokens,
            output_tokens=self.output_tokens + later.output_tokens,
            cache_read_tokens=self.cache_read_tokens + later.cache_read_tokens,
            first_request_tokens=self.first_request_tokens or later.first_request_tokens,
            first_request_input_tokens=(
                self.first_request_input_tokens or later.first_request_input_tokens
            ),
            tool_calls=self.tool_calls + later.tool_calls,
            conversation=later.conversation,
            resend=later.resend,
            provider_error=self.provider_error or later.provider_error,
            failure_class=later.failure_class,
            largest_request_tokens=max(self.largest_request_tokens, later.largest_request_tokens),
            limit_class=later.limit_class or self.limit_class,
        )


def _last_text(messages: Sequence[ModelMessage]) -> str:
    """The last text part of the model's replies."""
    texts = [
        part.content
        for message in messages
        if isinstance(message, ModelResponse)
        for part in message.parts
        if isinstance(part, TextPart)
    ]
    return texts[-1] if texts else ""


def _with_counts(reason: str, log: ToolCallLog) -> str:
    """`reason`, then the count of retried tool calls when it is not zero, then the last reasons
    of the tool whose retries ended the run (#2866)."""
    if not log.retried:
        return reason
    counts = MESSAGES.roadmap.implement_stop_counts.format(retried=log.retried)
    return "\n".join(line for line in (reason, counts, log.retries_text()) if line)


def _stop_reason(stopped: AgentRunError, log: ToolCallLog) -> str:
    """The reason of a run that a pydantic-ai error ended (#2758): the class and the message of the
    error, then the count of retried tool calls when it is not zero. It reads `message`, not
    `str()`, which adds the `body`, the text of the model (#2778)."""
    texts = MESSAGES.roadmap
    reason = texts.run_stop_reason.format(
        error=type(stopped).__name__, message=bounded_text(stopped.message)
    )
    return _with_counts(reason, log)


def _model_call_reason(failed: ModelAPIError, log: ToolCallLog) -> str:
    """The reason of a run that a failed model call ended (#2731): the class of the error, the HTTP
    status when the reply has one, and the name of the model, then the error text of the body of
    the reply (#2794), then the line that names a failure of the generation inside a stream
    (#2922), then the counts of `_stop_reason`. The message of the error stays out, and
    so does every value of the body but its error text: the masker finds a secret by its form in
    a sentence, not by its key in the repr of a dict."""
    texts = MESSAGES.roadmap
    detail = texts.implement_model_call_model.format(model=failed.model_name)
    if isinstance(failed, ModelHTTPError):
        detail = texts.implement_model_call_status.format(status=failed.status_code, model=detail)
        if body := body_error_text(failed.body):
            detail = texts.implement_model_call_body.format(detail=detail, body=body)
    if isinstance(failed, ModelRequestTimeout):
        detail = texts.implement_model_call_deadline.format(detail=detail, seconds=failed.timeout)
    reason = texts.run_stop_reason.format(error=type(failed).__name__, message=detail)
    if _generation_failed(failed):
        reason = f"{reason}\n{texts.implement_model_call_generation}"
    return _with_counts(reason, log)


def _generation_failed(failed: ModelAPIError) -> bool:
    """Whether `failed` is an error that the provider reported inside an open stream, with the
    status 400, and that is no context window error (#2794). The request was good, for the
    provider had begun to answer. The model made a reply that the provider could not use, such as
    a tool call that ends early, and the next sample of the model can be whole. A request that
    the provider refuses before it streams, and a prompt that is too long, fail the same way again."""
    return (
        isinstance(failed, ModelHTTPError)
        and failed.in_stream
        and failed.status_code == HTTPStatus.BAD_REQUEST
        and not isinstance(failed, ModelContextWindowExceededError)
    )


def _resend_after(
    failed: ModelAPIError, messages: Sequence[ModelMessage], conversation: Conversation | None
) -> Conversation | None:
    """The conversation that sends the failed request again, or `None` when `failed` is no error
    of the generation or the messages do not end with a request. It holds the same messages as the
    failed request, for the interrupted reply is dropped, and the usage of the replies that came
    before and of the failed request, so the limits of the step count every send."""
    kept = list(messages)
    if kept and isinstance(kept[-1], ModelResponse) and kept[-1].state == "interrupted":
        kept.pop()
    if not _generation_failed(failed) or not kept or isinstance(kept[-1], ModelResponse):
        return None
    replies = _new_replies(kept, conversation)
    spent = (conversation.usage if conversation else RunUsage()) + RunUsage(
        requests=len(replies) + 1, tool_calls=_tool_calls(replies)
    )
    for reply in replies:
        spent.incr(reply.usage)
    return Conversation(messages=kept, usage=spent)


def _ask_smaller_edit(sent: Conversation) -> Conversation:
    """`sent` with one more part at the end of its last request: the text that asks for a smaller
    edit (#3053). A tool call that the provider cannot parse fails again for the same
    conversation, so the request that follows it must differ. The conversation of a resend ends
    with a request, so the last message is one."""
    *earlier, last = sent.messages
    if not isinstance(last, ModelRequest):
        return sent
    ask = UserPromptPart(MESSAGES.roadmap.implement_parser_smaller_edit)
    return Conversation(
        messages=[*earlier, replace(last, parts=[*last.parts, ask])], usage=sent.usage
    )


def _run_agent(
    agent: Agent[None, str],
    model: Any,
    log: ToolCallLog,
    message: str,
    conversation: Conversation | None = None,
    *,
    usage_limits: UsageLimits,
) -> _Run:
    """One turn of the agent, and each send again of a request that failed inside a stream (#2794).
    A request is sent again at most `roadmap.implement.model_resends` times in a row. A send
    that gets a reply gives the next failed request its own resends. The request limit of
    `usage_limits` ends the loop. The turn ends with the last send.

    A failure of class `parser` is deterministic for one conversation, so its resend carries the
    message that asks for a smaller edit, once on a tier. The next parser failure of the tier ends
    the turn with no resend, and the step stops with class `parser` (#3053). A tier is a new
    conversation, so the tier loop of `run_step` starts the count again."""
    run = _run_turn(agent, model, log, message, conversation, usage_limits=usage_limits)
    resends = most = log.limits.model_resends
    while run.resend is not None and resends > 0:
        sent = run.resend
        if run.failure_class is FailureClass.PARSER:
            if log.parser_failures:
                break
            log.parser_failures += 1
            sent = _ask_smaller_edit(sent)
        if log.trace is not None:
            log.trace.retry(run.reason)
        later = _run_turn(agent, model, log, None, sent, usage_limits=usage_limits)
        stalled = later.resend is not None and len(later.resend.messages) <= len(sent.messages)
        resends = resends - 1 if stalled else most
        run = run.then(later)
    return run


def _record_output_cap_tools(log: ToolCallLog, response: ModelResponse) -> None:
    """Record `output_cap` tool error class for any truncated tool calls on `response` (#5179)."""
    for part in response.parts:
        if isinstance(part, ToolCallPart):
            log.record_call_outcome(
                part.tool_name,
                AgentToolOutcome.ERROR,
                ToolErrorClass.OUTPUT_CAP,
            )


def _run_turn(
    agent: Agent[None, str],
    model: Any,
    log: ToolCallLog,
    message: str | None,
    conversation: Conversation | None = None,
    *,
    usage_limits: UsageLimits,
) -> _Run:
    """One send of a request to the agent under `usage_limits`, the limits of a step, and its spend
    as one record. With `conversation`, the turn continues it: its messages and its usage carry
    over, so the limits count both turns. Without `message`, it resumes the request that the
    conversation ends with. A failed model call ends the turn as stopped, with the replies that came
    before it, as a limit does. Raises `AICredentialsError` when the model refuses the key."""
    reason = last = ""
    kept = resend = None
    cut: list[ModelResponse] = []
    error: AICredentialsError | None = None
    provider_error = False
    typed: FailureClass | None = None
    limit_cls_name = ""
    started = time.monotonic()
    with capture_run_messages() as messages:
        try:
            result = agent.run_sync(
                message,
                conversation=conversation,
                usage_limits=usage_limits,
                event_stream_handler=drain_events,
            )
            last, kept = result.output, result.conversation
        except (UsageLimitExceeded, UnexpectedModelBehavior) as stopped:
            reason, last = _stop_reason(stopped, log), _last_text(messages)
            if isinstance(stopped, OutputCapReached):
                cut.append(stopped.response)
                typed = FailureClass.OUTPUT_CAP
                _record_output_cap_tools(log, stopped.response)
            else:
                if isinstance(stopped, LimitReached):
                    typed = FailureClass.LIMIT_REACHED
                if (limit_cls := limit_class_if_limit(stopped)) is not None:
                    limit_cls_name = limit_cls.value
                    logging.getLogger(__name__).info(
                        "%s",
                        MESSAGES.roadmap.implement_limit_reached_line.format(
                            limit_class=limit_cls_name
                        ),
                    )
        except ModelAPIError as exc:
            refused = model_call_error(exc, "The step's")
            if isinstance(refused, AICredentialsError):
                # Raised outside this handler, so a logged traceback holds no reply text.
                error = refused
            else:
                reason, last = _model_call_reason(exc, log), _last_text(messages)
                resend = _resend_after(exc, messages, conversation)
                provider_error = True
        finally:
            replies = [*_new_replies(messages, conversation), *cut]
            record_run_spend(model, replies, time.monotonic() - started, stage="implement")
            if log.trace is not None:
                _trace_replies(log.trace, replies, log.replied)
    if error is not None:
        raise error
    first_input = (
        replies[0].usage.input_tokens
        + getattr(replies[0].usage, "cache_read_tokens", 0)
        + getattr(replies[0].usage, "cache_write_tokens", 0)
        if replies
        else 0
    )
    return _Run(
        reason=reason,
        last_message=last,
        requests=len(replies),
        input_tokens=sum(reply.usage.input_tokens for reply in replies),
        output_tokens=sum(reply.usage.output_tokens for reply in replies),
        cache_read_tokens=sum(reply.usage.cache_read_tokens for reply in replies),
        first_request_tokens=replies[0].usage.input_tokens if replies else 0,
        first_request_input_tokens=first_input,
        tool_calls=_tool_calls(replies),
        conversation=kept,
        resend=resend,
        provider_error=provider_error,
        failure_class=_run_class(reason, typed),
        largest_request_tokens=max((reply.usage.input_tokens for reply in replies), default=0),
        limit_class=limit_cls_name,
    )


def _run_class(reason: str, typed: FailureClass | None) -> FailureClass | None:
    """The class of the reason that ended a turn, or None when the turn ended well (#3476). The
    output cap and a spent budget are typed by the error that they raised (`typed`). Any other end
    is classified once, here, so the decision to move the tier and the stop of the step read the
    same class."""
    if not reason:
        return None
    if typed is not None:
        return typed
    return classify_failure(FailureEvidence(text=reason))


def _trace_replies(
    trace: ImplementTrace, replies: Sequence[ModelResponse], replied: set[int]
) -> None:
    """Add one `model` event for each of `replies` that has none yet (#3032). The log adds the
    event of a reply when it comes (#4393), so that the events are in the order of the run. A reply
    that the output cap cut never reaches that point, and it has no request to measure from, so
    its seconds are 0. `replied` is emptied: it holds object identities of this turn only."""
    for reply in replies:
        if id(reply) not in replied:
            _trace_reply(trace, reply, 0.0)
    replied.clear()


def _trace_reply(trace: ImplementTrace, reply: ModelResponse, seconds: float) -> None:
    trace.model_call(
        reply.model_name or "", reply.usage.input_tokens, reply.usage.output_tokens, seconds
    )


def _tool_calls(replies: Sequence[ModelResponse]) -> int:
    """The tool calls that `replies` make."""
    return sum(isinstance(part, ToolCallPart) for reply in replies for part in reply.parts)


def _new_replies(
    messages: Sequence[ModelMessage], conversation: Conversation | None
) -> list[ModelResponse]:
    """The model's replies of this turn: the messages of a run that continues a conversation hold
    its history first, and the replies only ever append."""
    replies = [message for message in messages if isinstance(message, ModelResponse)]
    history = conversation.messages if conversation else []
    return replies[sum(isinstance(message, ModelResponse) for message in history) :]


# ── The exit checks ───────────────────────────────────────────────────────────────────────


def _git(source: Path, *args: str) -> subprocess.CompletedProcess[str]:
    """One git command in the checkout."""
    return run_subprocess(
        [BIN_GIT, *args],
        cwd=source,
        quiet=True,
        timeout=load_settings().roadmap.implement.command_timeout_seconds,
    )


def output_tail(done: subprocess.CompletedProcess[str]) -> str:
    """The last lines of what a command printed, each line escaped by `shown` and cut to
    `CONST_ROADMAP_IMPLEMENT_REASON_CHARS` characters, so the output holds no raw control
    character or bidi override when it reaches the comment of a stop."""
    lines = f"{done.stdout or ''}{done.stderr or ''}".strip().splitlines()
    return "\n".join(
        shown(line, CONST_ROADMAP_IMPLEMENT_REASON_CHARS)
        for line in lines[-CONST_ROADMAP_IMPLEMENT_OUTPUT_TAIL_LINES:]
    )


def _git_output(source: Path, *args: str) -> str:
    """What a git command printed. Raises `RoadmapImplementError` when it fails."""
    done = _git(source, *args)
    if done.returncode != 0:
        raise RoadmapImplementError(
            MESSAGES.roadmap.implement_git_failed.format(
                command=shlex.join(args), output=output_tail(done)
            )
        )
    return done.stdout or ""


def _require_clean(source: Path) -> None:
    """Refuse a checkout with uncommitted changes: a failed step resets it."""
    if _git_output(source, "status", "--porcelain").strip():
        raise RoadmapImplementError(MESSAGES.roadmap.implement_dirty.format(path=source))


def _head(source: Path) -> str:
    """The commit that the checkout is at."""
    return _git_output(source, "rev-parse", "HEAD").strip()


def duplicate_group(groups: Sequence[TaskGroup]) -> int | None:
    """The first number that two groups hold, or None. A dict keyed by number keeps the last of
    two such groups, so an edit of the first would pass every comparison."""
    twice = [number for number, count in Counter(g.number for g in groups).items() if count > 1]
    return twice[0] if twice else None


def _tasks_after(inputs: StepInputs) -> str | None:
    """The text of the `tasks.md` as the run left it, with its line ends, or None when the file is
    gone or is not UTF-8 text."""
    try:
        return (inputs.change / "tasks.md").read_text(encoding="utf-8", newline="")
    except OSError, UnicodeDecodeError:
        return None


def _own_after(inputs: StepInputs) -> TaskGroup | None:
    """The first group of the `tasks.md` as the run left it that has the number of the own group,
    or None when the file or the group is gone."""
    tasks_md = _tasks_after(inputs)
    if tasks_md is None:
        return None
    return next((g for g in parse_task_groups(tasks_md) if g.number == inputs.group.number), None)


def _ticked_lines(inputs: StepInputs) -> list[int]:
    """The lines, in the text before the run, of the tasks of the own group that the run ticked.
    A task counts by its position in the group. When the run changed the number of the tasks, the
    position of a tick means nothing, and none counts. A fix step ticks none."""
    mine = _own_after(inputs)
    before = inputs.group.tasks
    if inputs.fix is not None or mine is None or len(mine.tasks) != len(before):
        return []
    return [
        b.line for b, now in zip(before, mine.tasks, strict=True) if now.ticked and not b.ticked
    ]


def _restore_tasks(inputs: StepInputs) -> None:
    """Write the `tasks.md` of the change as it was before the run, with the ticks of the own group
    that the run set. The job owns the file: it reads the verification commands from the text
    before the run, so no edit of the file changes what judges the work. So an edit never stops
    the step, and the line ends, the headings and every other group are those of before the run.
    One line names the change when the file differed. A link or a directory at the path is removed
    first, so the write never goes through a link, and a link never reaches the commit."""
    lines = file_lines(inputs.tasks_md)
    for number in _ticked_lines(inputs):
        lines[number] = lines[number].replace(CHECKBOXES[0], CHECKBOXES[1], 1)
    wanted = "".join(lines)
    path = inputs.change / "tasks.md"
    if not path.is_symlink() and _tasks_after(inputs) == wanted:
        return
    if path.is_dir() and not path.is_symlink():
        shutil.rmtree(path)
    path.unlink(missing_ok=True)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(wanted, encoding="utf-8", newline="")
    note = MESSAGES.roadmap.implement_restored_tasks.format(change=inputs.change.name)
    print_muted(note, to_stderr=True)


def _tick_group(source: Path, inputs: StepInputs) -> str | None:
    """Tick every unticked task of the own group in `tasks.md`, and stage the file (#3488). The job
    calls it when every exit check of the group passed, so the commit holds the ticks of the group,
    also those of a task that the model did not tick. A fix step ticks no task. The own group is
    the one that `_restore_tasks` wrote, so it is in the file and has the tasks of before the run.
    Returns None when the group is ticked or needs no tick, else the reason the job cannot tick it:
    the step stops with that reason, so it never ends done without its ticks."""
    if inputs.fix is not None:
        return None
    mine = _own_after(inputs)
    text = _tasks_after(inputs)
    if mine is None or text is None:
        return MESSAGES.roadmap.implement_stop_tick_unreadable.format(group=inputs.group.number)
    unticked = [task.line for task in mine.tasks if not task.ticked]
    if not unticked:
        return None
    lines = file_lines(text)
    for number in unticked:
        lines[number] = lines[number].replace(CHECKBOXES[0], CHECKBOXES[1], 1)
    path = inputs.change / "tasks.md"
    path.write_text("".join(lines), encoding="utf-8", newline="")
    _git_output(source, "add", "--", path.relative_to(source).as_posix())
    return None


@dataclass(frozen=True)
class _CommandStop:
    """The stop of one verification command: its argv, exit status and negative flag (#3577)."""

    argv: Sequence[str]
    status: int
    negative: bool
    output: str = ""


def _command_failure(
    source: Path,
    argv: Sequence[str],
    named: str,
    *,
    negative: bool = False,
    trace: ImplementTrace | None = None,
    verified: list[VerifiedCommand] | None = None,
    stops: list[_CommandStop] | None = None,
) -> str | None:
    """Run `argv` in the checkout, with the tools of the checkout first on PATH (#6517). None when
    it exits 0, else why the step stops. A `negative`
    search passes on exit 1 (git found no match), and a match (exit 0) is why it stops. With a
    `trace`, the run is a `check` event: its exit status, or none for a timeout (#3032). With
    `verified`, the run is added to it with its masked, bounded output (#3042). With `stops`,
    the command that failed is appended to it (#3577)."""
    limit = load_settings().roadmap.implement.command_timeout_seconds
    try:
        done = run_subprocess(
            list(argv), cwd=source, env=checkout_environment(source), quiet=True, timeout=limit
        )
    except subprocess.TimeoutExpired:
        if trace is not None:
            trace.check(named, None)
        return MESSAGES.roadmap.implement_stop_command_timeout.format(command=named, seconds=limit)
    if trace is not None:
        trace.check(named, done.returncode)
    if verified is not None:
        verified.append(
            VerifiedCommand(
                command=named, status=done.returncode, output=mask_secrets(output_tail(done))
            )
        )
    if done.returncode == (1 if negative else 0):
        return None
    if stops is not None:
        output = f"{done.stdout or ''}\n{done.stderr or ''}"
        stops.append(
            _CommandStop(argv=argv, status=done.returncode, negative=negative, output=output)
        )
    if negative and done.returncode == 0:
        return MESSAGES.roadmap.implement_stop_search_found.format(
            command=named, output=output_tail(done)
        )
    return MESSAGES.roadmap.implement_stop_command_failed.format(
        command=named, status=done.returncode, output=output_tail(done)
    )


def commands_failure(
    source: Path,
    commands: Iterable[str],
    trace: ImplementTrace | None = None,
    verified: list[VerifiedCommand] | None = None,
    stops: list[_CommandStop] | None = None,
) -> str | None:
    """Run each of `commands` in the checkout, in order: None when all exit 0, else why the first
    that did not stops the run. A command whose program is not on the allowlist does not run. A
    command that starts with `!` runs only as the negative search of `read_negative_search`,
    and passes when it finds nothing (#3263). The step runs the verification commands of a group,
    from the tasks as they were before the run."""
    for command in commands:
        named = shown(command, CONST_ROADMAP_IMPLEMENT_VERIFY_CHARS)
        found = read_verification(command)
        if isinstance(found, str):
            return MESSAGES.roadmap.implement_stop_command_refused.format(
                command=named, reason=found
            )
        failure = _command_failure(
            source,
            found.argv,
            named,
            negative=found.negative,
            trace=trace,
            verified=verified,
            stops=stops,
        )
        if failure is not None:
            return failure
    return None


def _python_files(changed: Sequence[str]) -> list[str]:
    """The Python files of the changed paths."""
    return [path for path in changed if path.endswith(".py")]


def _paths_text(
    names: Sequence[str], limit: int = CONST_ROADMAP_IMPLEMENT_REASON_PATHS, separator: str = ", "
) -> str:
    """`names` as one line, cut to `limit` names, with the count of the rest."""
    listed = names[:limit]
    paths = separator.join(listed)
    if len(names) > len(listed):
        paths += MESSAGES.roadmap.implement_paths_more.format(count=len(names) - len(listed))
    return paths


def _tests_failure(source: Path, start: str, recorded: frozenset[str]) -> str | None:
    """Why the step stops when a test file lost a test that it had at `start`, and `recorded` does
    not name that test, else None. The reason names each file with up to
    `CONST_ROADMAP_IMPLEMENT_REASON_TESTS` of its tests. A file that does not parse is skipped:
    `_static_failure` reports its error."""
    lost = unrecorded_tests(lost_since(lambda *args: _git_output(source, *args), start), recorded)
    if not lost:
        return None
    texts = MESSAGES.roadmap
    files = [
        texts.implement_tests_lost_file.format(
            path=path, tests=_paths_text(tests, CONST_ROADMAP_IMPLEMENT_REASON_TESTS)
        )
        for path, tests in lost.items()
    ]
    return texts.implement_stop_tests_lost.format(files=_paths_text(files, separator="\n"))


def _format_failure(
    source: Path, changed: Sequence[str], trace: ImplementTrace | None = None
) -> str | None:
    """Run `ruff format` on the changed Python files, outside the shell of the agent, and stage
    the files it changed. Git names them: the index holds the files as they were before the run.
    Prints one line that names them. None when the formatter exits 0, else why the step stops.
    A file name that starts with `-` follows `--`, so the tool reads it as a path."""
    files = _python_files(changed)
    if not files:
        return None
    argv = [BIN_UV, "run", BIN_RUFF, "format", "--", *files]
    failure = _command_failure(source, argv, shlex.join(argv), trace=trace)
    if failure is not None:
        return failure
    names = _git_output(source, "diff", "--name-only", "-z", "--", *files)
    formatted = sorted(name for name in names.split("\0") if name)
    if formatted:
        _git_output(source, "add", "--", *formatted)
        print_muted(
            MESSAGES.roadmap.implement_formatted.format(paths=_paths_text(formatted)),
            to_stderr=True,
        )
    return None


def _static_failure(
    source: Path, changed: Sequence[str], trace: ImplementTrace | None = None
) -> str | None:
    """Run the static checks of the gate on the changed Python files (#3090). `ruff check` runs on
    every one and fixes nothing: a lint rule can point at a defect that the model must see. `mypy`
    runs, with the options of the gate, on the files that the gate type-checks, and on no other:
    `typecheck_files` names them. A step that changes only test files runs no `mypy`."""
    files = _python_files(changed)
    if not files:
        return None
    commands = [[BIN_UV, "run", BIN_RUFF, "check", "--", *files]]
    typed = typecheck_files(files)
    if typed:
        commands.append(typecheck_argv(["--", *typed]))
    for argv in commands:
        failure = _command_failure(source, argv, shlex.join(argv), trace=trace)
        if failure is not None:
            return failure
    return None


def _index_adds(source: Path) -> tuple[list[str], dict[str, str]]:
    """The paths that the index adds, and the old path of each added path that a rename moved
    (#3488). Git lists a rename once, with both paths, so the new path of a rename is no addition
    of `--diff-filter=A`. The renames are found with `-M`, which is the default of `git diff`."""
    text = _git_output(source, "diff", "--cached", "--name-status", "-z", "-M")
    fields = [field for field in text.split("\0") if field]
    added: list[str] = []
    moved: dict[str, str] = {}
    index = 0
    while index < len(fields):
        status = fields[index]
        if status.startswith("R"):
            old, new = fields[index + 1], fields[index + 2]
            added.append(new)
            moved[new] = old
            index += 3
        else:
            if status == "A":
                added.append(fields[index + 1])
            index += 2
    return added, moved


def _strays(source: Path, inputs: StepInputs) -> list[str]:
    """The stray files of the step (#3092, #3488): see `_remove_strays`. The untracked files and the
    files that the index adds, which the agent staged with `git add` or `git mv`. A fix step's group
    names no file, so its strays are the files outside the project directories."""
    listed = _git_output(source, "ls-files", "--others", "--exclude-standard", "-z")
    added, _ = _index_adds(source)
    names = [name for name in listed.split("\0") if name] + added
    change = inputs.change.relative_to(source).as_posix()
    return stray_files(names, inputs.group, change)


def _remove_strays(source: Path, inputs: StepInputs, log: ToolCallLog) -> None:
    """Unstage and delete the stray files of the step (#3092, #3488) and record their names in
    `log`. A stray file is a file that the group does not allow (`stray_files`): a file outside
    `src/`, `tests/`, `docs/` and `openspec/`, or a nested git repository. It is an untracked file
    that git does not ignore, or a new file that the agent staged. A rename into a stray name also
    puts back the old path of the file, so the commit does not delete it. It runs before the checks
    stage the checkout, so no stray file reaches `ruff`, `mypy` or the commit. A fix step removes its
    strays too, and keeps a new file under `src/`, `tests/`, `docs/` or `openspec/`. The paths go to
    git as literal names, so a name with glob characters matches only its own file."""
    strays = _strays(source, inputs)
    _, moved = _index_adds(source)
    if strays:
        _git_output(
            source,
            "--literal-pathspecs",
            "rm",
            "--cached",
            "--force",
            "--ignore-unmatch",
            "-q",
            "--",
            *strays,
        )
    for name in strays:
        _delete(source / name)
    _restore_sources(source, [moved[name] for name in strays if name in moved])
    log.removed_strays(strays)


def _restore_sources(source: Path, paths: Sequence[str]) -> None:
    """Put back the old path of each renamed stray file (#3488). A rename moves the file away, so
    the old path is a staged deletion, and the file is gone from the checkout. The index and the
    checkout take the path back from HEAD. A file that the agent wrote at the old path keeps its
    content, and only the index takes the path back."""
    for path in paths:
        scope = ["--staged"] if (source / path).exists() else ["--staged", "--worktree"]
        _git_output(source, "--literal-pathspecs", "restore", "--source=HEAD", *scope, "--", path)


def _delete(path: Path) -> None:
    """Delete an untracked file, a symbolic link, or a nested git repository that git lists as one
    directory. The path comes from git and is inside the checkout. A symbolic link is unlinked and
    its target stays."""
    if path.is_dir() and not path.is_symlink():
        shutil.rmtree(path)
    else:
        path.unlink()


def _stage(source: Path) -> list[str]:
    """Stage every change of the checkout, and list the paths that the commit would add or
    change."""
    _git_output(source, "add", "-A")
    names = _git_output(source, "diff", "--cached", "--name-only", "--diff-filter=ACMR", "-z")
    return sorted(name for name in names.split("\0") if name)


@dataclass(frozen=True)
class _Failure:
    """Why the step stops, and, for a failed static check or hook, the paths that the step changed:
    the files that an extra turn for that failure may change (#2795). `repair_paths` is None for
    a failure that gets no such turn. `hook` says that a hook of the project failed (#3043).
    `verification` says that a verification command failed (#3577). `klass` is the class of the
    failure, when the check that failed knows its cause (#3476)."""

    reason: str
    repair_paths: frozenset[str] | None = None
    hook: bool = False
    verification: bool = False
    klass: FailureClass | None = None


def _changed_test_files(source: Path, base: str) -> list[str]:
    """The test files that the step changed since `base`, its staged files (#3042)."""
    names = _git_output(source, "diff", "--cached", "--name-only", "--diff-filter=ACMR", "-z", base)
    return [name for name in names.split("\0") if name and is_test_file(PurePosixPath(name))]


def _named_text(count: int | None) -> str:
    """The case count that a task names, as the step shows it: its number, or that the task states
    no count (#3451)."""
    if count is None:
        return MESSAGES.roadmap.implement_test_form_named_none
    return MESSAGES.roadmap.implement_test_form_named.format(count=count)


def _items_text(count: int) -> str:
    """The number of items that a collection reported, as the step shows it (#3451)."""
    if count == 1:
        return MESSAGES.roadmap.implement_test_form_item
    return MESSAGES.roadmap.implement_test_form_items.format(count=count)


def _form_check(form: TestForm, collected: int | None) -> str:
    """The name of the collection check of `form` in the trace: its path, the case count that the
    task names, and the count that the collection reported, or that it did not end (#3451)."""
    named = _named_text(form.count)
    if collected is None:
        return MESSAGES.roadmap.implement_test_form_check_stopped.format(
            path=form.path, named=named
        )
    return MESSAGES.roadmap.implement_test_form_check.format(
        path=form.path, named=named, collected=_items_text(collected)
    )


def _form_differs(form: TestForm, collected: int) -> bool:
    """Whether a collection of `collected` items does not have the form that the task names
    (#3451). A task that states no count still names a parametrized test, so its file collects more
    than one item: a loop over the cases collects one."""
    if form.count is None:
        return collected <= 1
    return collected != form.count


def _form_failure(source: Path, form: TestForm, trace: ImplementTrace | None) -> _Failure | None:
    """Why the step stops when the test file `form` does not have the form that its task names,
    else None (#3451). The step collects the test file outside the shell of the agent, so a loop
    test and a parametrized test give different counts. A collection that runs out of time is a
    `timeout`. Every other stop is a `test`, and the named test file is the one path that its repair
    round may change."""
    argv = [BIN_UV, "run", "--no-sync", BIN_PYTEST, "--collect-only", "-q", "--", form.path]
    limit = load_settings().roadmap.implement.command_timeout_seconds
    try:
        done = run_subprocess(
            argv, cwd=source, env=checkout_environment(source), quiet=True, timeout=limit
        )
    except subprocess.TimeoutExpired:
        if trace is not None:
            trace.check(_form_check(form, None), None)
        return _Failure(
            MESSAGES.roadmap.implement_stop_command_timeout.format(
                command=shlex.join(argv), seconds=limit
            ),
            klass=FailureClass.TIMEOUT,
        )
    collected = collected_items(done.stdout)
    if trace is not None:
        trace.check(_form_check(form, collected), done.returncode)
    if done.returncode != 0:
        return _Failure(
            MESSAGES.roadmap.implement_stop_command_failed.format(
                command=shlex.join(argv), status=done.returncode, output=output_tail(done)
            ),
            frozenset({form.path}),
            klass=FailureClass.TEST,
        )
    if not _form_differs(form, collected):
        return None
    return _Failure(
        MESSAGES.roadmap.implement_stop_test_form.format(
            path=form.path, named=_named_text(form.count), collected=_items_text(collected)
        ),
        frozenset({form.path}),
        klass=FailureClass.TEST,
    )


def _test_form_failure(
    source: Path, inputs: StepInputs, trace: ImplementTrace | None
) -> _Failure | None:
    """Why the step stops when a test does not have the form that its task names, else None
    (#3451). A fix step runs no form check: its group is generated from the failed check and names
    no test form of a task. A group whose tasks name no parametrized test gives no form either.
    Each named test file is collected once."""
    if inputs.fix is not None:
        return None
    forms: dict[str, TestForm] = {}
    for task in inputs.group.tasks:
        for form in named_forms(task.text, task.paths):
            forms.setdefault(form.path, form)
    for form in forms.values():
        failure = _form_failure(source, form, trace)
        if failure is not None:
            return failure
    return None


def _fail_to_pass_failure(
    source: Path,
    inputs: StepInputs,
    start: str,
    log: ToolCallLog,
) -> _Failure | None:
    """Why the step stops when the tests of a behavior group do not fail on the base commit of the
    group, else None (#3042). The step replays the test files that it changed on that commit, and
    keeps the result for the trace and the PR comment. A behavior group that changed no test file
    stops with no repair round. A replay that passes, or that stops with an error, on base gets one
    repair round that may change only the test files."""
    if not inputs.group.is_behavior:
        return None
    files = _changed_test_files(source, start)
    if not files:
        return _Failure(
            MESSAGES.roadmap.implement_stop_no_test_file, klass=FailureClass.PLAN_DEFECT
        )
    replay = replay_group_tests(source, start, files)
    log.fail_to_pass = replay
    if log.trace is not None:
        log.trace.check(
            MESSAGES.roadmap.implement_base_check.format(files=", ".join(files)),
            replay.exit_status,
        )
    return _replay_failure(replay)


def _replay_failure(replay: BaseReplay) -> _Failure | None:
    """Why the step stops for a replay of a behavior group on its base commit, else None."""
    texts = MESSAGES.roadmap
    files = ", ".join(replay.files)
    match replay.status:
        case BaseStatus.FAILS:
            return None
        case BaseStatus.PASSES:
            return _Failure(
                texts.implement_stop_base_passes.format(files=files),
                frozenset(replay.files),
                klass=FailureClass.PLAN_DEFECT,
            )
        case BaseStatus.ERRORS:
            return _Failure(
                texts.implement_stop_base_errors.format(files=files),
                frozenset(replay.files),
                klass=FailureClass.PLAN_DEFECT,
            )
        case BaseStatus.NOT_RUN:
            return _Failure(
                texts.implement_stop_base_not_run.format(
                    files=files, status=replay.exit_status, output=replay.output
                )
            )


def _reset_moved_head(source: Path, expected: str) -> _Failure | None:
    """Put a head that the agent moved back to `expected` with `git reset --soft`: the index and
    the checkout keep the work of the agent (#3575). None when the head was at `expected` or the
    reset worked, else the stop with the class `head_moved`."""
    head = _head(source)
    if head == expected:
        return None
    reset = ("reset", "--soft", expected)
    done = _git(source, *reset)
    if done.returncode != 0:
        return _Failure(
            MESSAGES.roadmap.implement_stop_head_moved.format(
                start=expected,
                head=head,
                command=shlex.join([BIN_GIT, *reset]),
                status=done.returncode,
                output=output_tail(done),
            ),
            klass=FailureClass.HEAD_MOVED,
        )
    print_muted(
        MESSAGES.roadmap.implement_head_reset.format(start=expected, head=head), to_stderr=True
    )
    return None


def _outside_plan_failure(source: Path, inputs: StepInputs, base: str) -> _Failure | None:
    """Why a fix step stops when it changed, added or deleted a path that the plan does not name,
    else None (#3824). The fix of a failed check whose cause lies in another path is a decision for
    a person: the step writes no compensating code. The failure has no repair paths, so no extra
    turn follows. A group step is not checked. The extra paths of the fix are allowed: the change
    of the plan causes their failure (#6116)."""
    if inputs.fix is None:
        return None
    names = _git_output(source, "diff", "--cached", "--name-only", "--no-renames", "-z", base)
    groups = parse_task_groups(inputs.tasks_md)
    change = inputs.change.relative_to(source).as_posix()
    changed = [name for name in names.split("\0") if name and name not in inputs.fix.extra_paths]
    outside = unplanned_paths(changed, groups, change)
    if not outside:
        return None
    paths = _paths_text([f"`{name}`" for name in outside])
    return _Failure(
        MESSAGES.roadmap.implement_stop_outside_plan.format(paths=paths),
        klass=FailureClass.OUTSIDE_PLAN,
    )


def _plan_failure(
    source: Path, inputs: StepInputs, start: str, changed: Sequence[str]
) -> _Failure | None:
    """Why the step stops for the plan of the change, else None. A fix step stops when it changed a
    path that the plan does not name (#3824). Any step stops when a test file lost a test that
    existed at the base commit (#3490)."""
    outside = _outside_plan_failure(source, inputs, start)
    if outside is not None:
        return outside
    lost = _tests_failure(source, start, inputs.recorded_tests)
    if lost:
        return _Failure(lost, frozenset(changed), klass=FailureClass.TESTS_LOST)
    return None


def _out_of_scope_test(output: str, inputs: StepInputs, source: Path) -> tuple[str, str] | None:
    """The first failing test and its path if that path is outside the group's `Changes:` list (#3983)."""
    if inputs.fix is not None:
        return None
    tasks_path = (inputs.change / "tasks.md").relative_to(source).as_posix()
    try:
        changes = set(group_files(inputs.group.text).changes)
    except PlanReadError:
        changes = set(inputs.group.named_paths)
    allowed = {*changes, tasks_path, "tasks.md"}
    for line in output.splitlines():
        if not line.startswith("FAILED "):
            continue
        token = line[len("FAILED ") :].strip().split()[0]
        test_path = token.partition("::")[0]
        if test_path and test_path not in allowed:
            return token, test_path
    return None


def _early_failure(
    source: Path, inputs: StepInputs, changed: list[str], log: ToolCallLog
) -> _Failure | None:
    """The format or verification failure of the step, or None when all pass."""
    format_failure = (
        _format_failure(source, changed, log.trace)
        if inputs.preset.step_gates == "ruff-mypy"
        else None
    )
    stops: list[_CommandStop] = []
    early = format_failure or commands_failure(
        source, inputs.group.verification_commands, log.trace, log.verified, stops
    )
    if not early:
        return None
    if stops and stops[0].status == 1 and not stops[0].negative:
        out_of_scope = _out_of_scope_test(stops[0].output, inputs, source)
        if out_of_scope is not None:
            test, path = out_of_scope
            reason = MESSAGES.roadmap.implement_stop_test_outside_changes.format(
                test=test, path=path
            )
            return _Failure(reason, klass=FailureClass.PREMISE_FALSE)
        return _Failure(
            early,
            frozenset(changed),
            verification=True,
            klass=verification_class(stops[0].argv),
        )
    return _Failure(early)


def _exit_failure(
    source: Path, inputs: StepInputs, start: str, log: ToolCallLog
) -> _Failure | None:
    """The first exit check that fails, or None when every one passes. The step makes the only
    commit, so a head that the agent moved is put back first at `start`, the commit where the step
    started, with `git reset --soft`, which keeps the work in the checkout, and the checks judge
    that work (#3575). Only a reset that fails stops the step. The `tasks.md` is written back next,
    whatever the run did to it. Once every check passes, `_tick_group` ticks the
    tasks of the group (#3488). The stray files of the agent are deleted before the checkout is
    staged (#3092)."""
    log.fail_to_pass = None
    log.verified.clear()
    moved = _reset_moved_head(source, start)
    if moved is not None:
        return moved
    _restore_tasks(inputs)
    _remove_strays(source, inputs, log)
    changed = _stage(source)
    if not changed:
        # A group step with no change asks for work that the code does not need: the plan is at
        # fault. A fix step with no change leaves the failed check as it was (#3476).
        no_change = (
            FailureClass.NO_CHANGE_IN_FIX if inputs.fix is not None else FailureClass.PLAN_DEFECT
        )
        return _Failure(
            MESSAGES.roadmap.implement_stop_no_change.format(
                group=inputs.group.number, title=inputs.group.title
            ),
            klass=no_change,
        )
    outside = _plan_failure(source, inputs, start, changed)
    if outside is not None:
        return outside
    early = _early_failure(source, inputs, changed, log)
    if early is not None:
        return early
    form = _test_form_failure(source, inputs, log.trace)
    if form is not None:
        return form
    proof = _fail_to_pass_failure(source, inputs, start, log)
    if proof is not None:
        return proof
    static = (
        _static_failure(source, changed, log.trace)
        if inputs.preset.step_gates == "ruff-mypy"
        else None
    )
    if static:
        return _Failure(static, frozenset(changed))
    failure = _hooks_failure(source, inputs.hooks, changed, log.trace)
    if failure is None:
        refused = _tick_group(source, inputs)
        if refused is not None:
            return _Failure(refused)
    return failure


def _hooks_failure(
    source: Path,
    config: Path | None,
    changed: Sequence[str],
    trace: ImplementTrace | None = None,
) -> _Failure | None:
    """Run the `pre-commit` stage of the hooks of `config` over the staged changes (#3043). None
    when it passes. A failed hook (exit 1) is a failure that the agent may repair in the files the
    step changed. Any other exit code, a run that ran out of time too, is a stop. A repository with
    no hook configuration (`config` is None) has no hook to run."""
    if config is None:
        return None
    run = commit_stage(source, config)
    if trace is not None:
        trace.check(
            f"pre-commit {CONST_PRE_COMMIT_COMMIT_STAGE}", 0 if run is None else run.returncode
        )
    if run is None:
        return None
    reason = MESSAGES.roadmap.implement_stop_hooks_failed.format(
        stage=CONST_PRE_COMMIT_COMMIT_STAGE, status=run.returncode, output=run.output
    )
    if not run.repairable:
        return _Failure(reason)
    return _Failure(reason, frozenset(changed), hook=True)


def _discarded_diff(source: Path, start: str) -> tuple[str, bool]:
    """The diff from the commit `start` to the checkout, new files included: the work that a
    stopped step is about to discard. Secrets are masked in the first
    `CONST_ROADMAP_IMPLEMENT_DIFF_READ_CHARS` characters, a multiple of the limit, as the masking
    is slower than linear. Then the diff is cut to `CONST_ROADMAP_IMPLEMENT_DIFF_CHARS`
    characters. A cut before the masking could split a secret and let half of it through. No
    external diff program and no text conversion runs: the agent can write the settings that name
    one. The diff, and whether it was cut."""
    _git_output(source, "add", "-A")
    raw = _git_output(
        source, "diff", "--cached", "--no-color", "--no-ext-diff", "--no-textconv", start
    )
    masked = mask_secrets(raw[:CONST_ROADMAP_IMPLEMENT_DIFF_READ_CHARS])
    cut = len(raw) > CONST_ROADMAP_IMPLEMENT_DIFF_READ_CHARS
    return masked[:CONST_ROADMAP_IMPLEMENT_DIFF_CHARS], cut or (
        len(masked) > CONST_ROADMAP_IMPLEMENT_DIFF_CHARS
    )


def _read_discarded_diff(source: Path, start: str, reason: str) -> tuple[str, bool, str]:
    """The discarded diff, whether it was cut, and `reason`. When git refuses to give the diff, the
    diff is empty and the reason holds both why the step stopped and why it has no diff."""
    try:
        diff, cut = _discarded_diff(source, start)
    except RoadmapImplementError as failure:
        return "", False, f"{reason}\n{failure}"
    return diff, cut, reason


def _commit(source: Path, message: str) -> tuple[str, str]:
    """Commit the staged changes. The commit, and why the step stops when git refuses it. The
    hooks of the repository ran as an exit check (`_hooks_failure`). A hook that the agent wrote
    runs at the commit. The agent phase of a runner Job holds no GitHub token (#3700)."""
    done = _git(source, "commit", "-m", message)
    if done.returncode != 0:
        return "", MESSAGES.roadmap.implement_stop_commit_failed.format(output=output_tail(done))
    return _git_output(source, "rev-parse", "HEAD").strip(), ""


# ── The step ──────────────────────────────────────────────────────────────────────────────


def _tree(source: Path) -> str:
    """The tree of the checkout as it is now, new files included."""
    _stage(source)
    return _git_output(source, "write-tree").strip()


@dataclass(frozen=True)
class _Ask:
    """The one extra turn of a step: its message, the files other than the `tasks.md` of the change
    that it may change, and the reason of the stop when it changes any other."""

    message: str
    may_change: frozenset[str]
    changed_reason: str


def _foreign_change(
    source: Path, inputs: StepInputs, tree: str, ask: _Ask, base: str
) -> str | None:
    """Why the step stops when the checkout differs from `tree` in a file that `ask` does not let
    the turn change, else None. The `tasks.md` of the change is always allowed. A file whose
    staged content equals its content at `base` is a restoration of the step's own work, so the
    turn may put it back (#4011)."""
    _git_output(source, "add", "-A")
    names = _git_output(source, "diff", "--cached", "--name-only", "--no-renames", "-z", tree)
    tasks = (inputs.change / "tasks.md").relative_to(source).as_posix()
    allowed = ask.may_change | {tasks}
    others = sorted(
        name
        for name in names.split("\0")
        if name and name not in allowed and not _matches_base(source, base, name)
    )
    if not others:
        return None
    return ask.changed_reason.format(paths=_paths_text(others))


def _matches_base(source: Path, base: str, name: str) -> bool:
    """Whether the staged content of `name` equals its content at `base` (#4011)."""
    return _git(source, "diff", "--cached", "--quiet", base, "--", name).returncode == 0


def _extra_ask(
    failure: _Failure | None,
    log: ToolCallLog,
    *,
    source: Path,
    inputs: StepInputs,
    strategy: AttemptStrategy,
) -> _Ask | None:
    """The extra turn that a failed static check or hook earns, or None. No turn asks for a tick:
    the job ticks the group when its checks pass (#3488). The message names the stray files that
    the step deleted, and why (#3092). A failure with no repair paths, as a group that changed no
    file (`plan_defect`), gets no turn: no attempt can fix it (#3053). A turn whose strategy is
    `repo_map` also gets the repository map of the files that the failure names (#3569). The
    caller counts the turns against `repair_rounds`."""
    if failure is None:
        return None
    if failure.klass is FailureClass.PREMISE_FALSE:
        return None
    if failure.repair_paths is None:
        return None
    texts = MESSAGES.roadmap
    removed = texts.implement_removed_note.format(paths=log.removed_text()) if log.removed else ""
    if failure.verification:
        template = texts.implement_verification_turn
    elif failure.klass is FailureClass.TESTS_LOST:
        template = texts.implement_tests_lost_turn
    elif failure.hook:
        template = texts.implement_hook_turn
    else:
        template = texts.implement_repair_turn
    section = (
        repo_map_section(source, failure.reason, inputs.group)
        if strategy is AttemptStrategy.REPO_MAP
        else ""
    )
    message = template.format(
        failure=mask_secrets(failure.reason)[:CONST_ROADMAP_IMPLEMENT_REASON_CHARS],
        removed=removed,
        map=section,
    )
    return _Ask(message, failure.repair_paths, texts.implement_stop_repair_turn_changed)


def _asks_to_amend(failure: _Failure | None, run: _Run, inputs: StepInputs) -> bool:
    """Whether the turn `run` of a group step left a verification command failing and asked to
    amend the plan (#7983). The job judges the request when the step stops, so a repair round
    before that spends tokens on a command that the agent says its work cannot pass. The job
    judges no request of a fix step."""
    return (
        inputs.fix is None
        and failure is not None
        and failure.verification
        and parse_request(run.last_message) is not None
    )


def _extra_turn(
    agent: Agent[None, str],
    model: Any,
    log: ToolCallLog,
    source: Path,
    inputs: StepInputs,
    start: str,
    first: _Run,
    ask: _Ask,
    *,
    usage_limits: UsageLimits,
) -> tuple[_Run, _Failure | None]:
    """One extra turn of a step (#2721, #2795, #3043): the same conversation and the same limits as
    the first turn, and the message of `ask`. The turns so far and this one together, and the
    first exit check that fails after it, if any. The turn may change only the files that `ask`
    names and the `tasks.md`. Every exit check runs again after it. The stray files of the turn
    are deleted first, so they are no change that `ask` does not allow (#3092). A turn that a
    limit ended, and a change that `ask` does not allow, give a failure that gets no more turns."""
    tree = _tree(source)
    run = first.then(
        _run_agent(
            agent,
            model,
            log,
            ask.message,
            first.conversation,
            usage_limits=usage_limits,
        )
    )
    if run.reason:
        return run, _Failure(run.reason, klass=run.failure_class)
    _remove_strays(source, inputs, log)
    foreign = _foreign_change(source, inputs, tree, ask, start)
    if foreign:
        return run, _Failure(foreign, klass=FailureClass.OUTSIDE_PLAN)
    return run, _exit_failure(source, inputs, start, log)


def _moves_tier(run: _Run) -> bool:
    """Whether another tier may serve the step (#3060). A run that ended on a provider error
    moves down the ladder, as does a failure whose class selects `change_tier`, such as a parser
    failure. A failed check keeps its tier and spends a repair round."""
    if run.provider_error:
        return True
    if not run.reason:
        return False
    return run.failure_class is not None and (
        ACTION_BY_CLASS[run.failure_class] is FailureAction.CHANGE_TIER
    )


def _commit_group(source: Path, inputs: StepInputs, item: int) -> tuple[str, str]:
    """The commit of a step whose exit checks passed, and why the step stops when git refuses
    it. A tracked file that an exit check changed after the staging, such as the `uv.lock` that a
    plain `uv run` writes on a stale lock (#6557), is staged first, so the checkout is clean after
    the commit; a new file is not (#6559)."""
    _git_output(source, "add", "-u")
    return _commit(source, step_commit_title(inputs.item_title, inputs.group.title, item))


@dataclass(frozen=True)
class _Rounds:
    """Where the repair rounds of a step stand (#3053): the last turn, its first failing exit
    check, the rounds used, the number of the attempt that the turn made, and the rounds allowed.
    `spent` says that the step wanted another round and had none. `move` holds the extra turn of
    the next attempt when that attempt runs on another tier of the ladder instead (#3569)."""

    run: _Run
    failure: _Failure | None
    used: int
    number: int
    allowed: int
    spent: bool = False
    move: _Ask | None = None


def _repair_rounds(
    agent: Agent[None, str],
    model: Any,
    log: ToolCallLog,
    source: Path,
    inputs: StepInputs,
    head: str,
    start: _Rounds,
    *,
    tier: str,
    tier_move: bool,
    strategy: AttemptStrategy,
    trace: ImplementTrace | None,
    usage_limits: UsageLimits,
) -> _Rounds:
    """Judge the attempt of `start`, and run an extra turn for its failure while a round is left
    and the failure can be repaired. Each attempt is an event of the trace, with its strategy and
    whether a round follows (#3053, #3569). With `tier_move`, the extra turn of the attempt
    numbered 2 is the move to the next tier, which the caller makes: the state holds its message,
    and the attempt spends no round (#3569). The state after the last attempt."""
    run, failure, used, number = start.run, start.failure, start.used, start.number
    while True:
        following = strategy_for(number + 1, moves_tier=_moves_tier(run))
        ask = (
            None
            if _asks_to_amend(failure, run, inputs)
            else _extra_ask(failure, log, source=source, inputs=inputs, strategy=following)
        )
        repair = ask is not None and used < start.allowed
        _trace_attempt(trace, number, tier, failure, repair=repair, strategy=strategy)
        if ask is None or not repair:
            return _Rounds(run, failure, used, number, start.allowed, spent=ask is not None)
        if tier_move and number == 2:
            return _Rounds(run, failure, used, number, start.allowed, move=ask)
        if trace is not None:
            trace.retry(failure.reason if failure else "")
        run, failure = _extra_turn(
            agent, model, log, source, inputs, head, run, ask, usage_limits=usage_limits
        )
        used += 1
        number += 1
        strategy = following


def _failure_class(failure: _Failure | None) -> FailureClass | None:
    """The class of the failure of an attempt, or None when the attempt passed (#3053). A failure
    that knows its cause carries the class. Any other failure is classified from its text, as the
    stop would classify it."""
    if failure is None:
        return None
    return failure.klass or classify_failure(FailureEvidence(text=failure.reason))


def _one_tier_reason(reason: str, failure: _Failure | None, tiers: Sequence[str]) -> str:
    """`reason` with the line that names `roadmap.implement.ladder` when the failure of the run
    selects `change_tier` and the ladder holds one tier (#3569). The class is the one that the
    failure carries, as the tier decision reads it: a check whose log reads like a parser failure
    asks for no other tier. A person then sees the setting to change and the tier that the step
    cannot move past."""
    if not reason or len(tiers) != 1:
        return reason
    klass = failure.klass if failure is not None else None
    if klass is None or ACTION_BY_CLASS[klass] is not FailureAction.CHANGE_TIER:
        return reason
    line = MESSAGES.roadmap.implement_stop_one_tier.format(tier=tiers[0])
    return f"{reason}\n{line}"


def _trace_attempt(
    trace: ImplementTrace | None,
    number: int,
    tier: str,
    failure: _Failure | None,
    *,
    repair: bool,
    strategy: AttemptStrategy,
) -> None:
    """Add the attempt `number` to the `trace`: its outcome, its class and its evidence, whether a
    repair round follows, and the strategy of the attempt (#3053, #3569)."""
    if trace is None:
        return
    klass = _failure_class(failure)
    evidence = failure.reason if failure and klass else ""
    trace.attempt(
        number,
        tier,
        klass.value if klass else "",
        evidence,
        repair=repair,
        strategy=strategy.value,
    )


def _moved_message(
    run: _Run,
    repaired: _Rounds,
    *,
    attempt: int,
    tiers: Sequence[str],
    message: str,
) -> str | None:
    """The message of the next attempt when the step moves to another tier of the ladder, else
    None. A run that ends on a provider error or on a class that selects `change_tier` moves at
    once, with the message of the step (#3060). A ladder that holds another tier moves the third
    attempt with the repair message of the failure (#3569)."""
    if attempt + 1 >= len(tiers):
        return None
    if _moves_tier(run):
        return message
    return repaired.move.message if repaired.move is not None else None


def _count_shell_calls_under(tier: str) -> None:
    """Count the shell calls of the attempt that starts on `tier` under that tier, so a shell call
    of the step broker joins the record of the tier that served the model call it ran beside
    (#3820). A step with no live broker has no shell call to count."""
    broker = live_broker()
    if broker is not None:
        broker.tier = tier


@contextlib.contextmanager
def _scratch_home(log: ToolCallLog) -> Iterator[Path]:
    """Create a scratch `HOME` for one step and drain its usage ledger before cleanup (#5453)."""
    with tempfile.TemporaryDirectory(prefix="devops-implement-home-") as home:
        scratch = Path(home)
        log.home = scratch
        try:
            yield scratch
        finally:
            log.drain_usage_ledger()


def _attempt(
    source: Path,
    model: Any,
    window: int,
    inputs: StepInputs,
    item: int,
    start: str,
    log: ToolCallLog,
    *,
    tiers: Sequence[str],
    model_for_tier: Callable[[str], Any] | None,
    tier_health: Callable[[Sequence[str]], Mapping[str, bool]],
    limits: StepBudget,
    usage_limits: UsageLimits,
    trace: ImplementTrace | None = None,
    mcp_toolset: AbstractToolset[Any] | None = None,
    tools: bool = True,
    conversation: StepConversation | None = None,
) -> StepOutcome:
    """Run the agent one tier at a time, then judge the exit and commit. A failed check or a
    hook gets an extra turn while one of the `roadmap.implement.repair_rounds` rounds is
    left. A failure that carries no repair paths gets none. A step that stops with a failure that
    a round could have taken, and no round left, says so in its reason (#3053). A run that ends on a provider error or
    on a class that selects `change_tier` moves to the next healthy tier at once, spends no repair
    round, and discards the checkout of the failed attempt, back to the commit where the step
    started (#3060). The third attempt of a ladder that holds another tier moves there too,
    spends no round, and starts a new conversation with the repair message of the failure (#3569).
    Each attempt is an event of the `trace`, with its strategy, and the agent stops before a
    request when `limits` is spent. Each run of the agent has the requests and tool calls of
    `usage_limits`, and its extra turns count against them."""
    settings = load_settings()
    budget = settings.roadmap.implement.repair_rounds
    if tools and mcp_toolset is None and settings.roadmap.implement.mcp:
        mcp_toolset = build_roadmap_mcp_toolset(
            ROLE_IMPLEMENTATION,
            local_tool_names=IMPLEMENT_LOCAL_TOOL_NAMES,
            settings=settings,
        )
    rounds = 0
    number = 1
    strategy = strategy_for(number)
    message = inputs.message
    rounds_spent = False
    tool_calls = 0
    first_request = first_request_input = largest_request = 0
    total = TierSpend()
    spent: dict[str, TierSpend] = {}
    tried: list[str] = []
    attempt = 0
    seed = conversation.current if conversation is not None else None
    with _scratch_home(log) as home:
        while True:
            tier, attempt = _tier_for_attempt(tiers, attempt, tier_health)
            if tier:
                tried.append(tier)
            _count_shell_calls_under(tier)
            tier_model = model_for_tier(tier) if model_for_tier is not None and tier else model
            agent = build_agent(
                tier_model,
                source,
                inputs.instructions,
                window,
                home,
                log,
                limits,
                checks=project_checks(inputs.group, inputs.preset),
                mcp_toolset=mcp_toolset,
                tools=inputs.step_comments.tools() if inputs.step_comments is not None else (),
            )
            log.fail_to_pass = None
            log.verified.clear()
            log.parser_failures = 0
            run = _run_agent(agent, tier_model, log, message, seed, usage_limits=usage_limits)
            first_request = first_request or run.first_request_tokens
            first_request_input = first_request_input or run.first_request_input_tokens
            failure = (
                _Failure(run.reason, klass=run.failure_class)
                if run.reason
                else _exit_failure(source, inputs, start, log)
            )
            repaired = _repair_rounds(
                agent,
                tier_model,
                log,
                source,
                inputs,
                start,
                _Rounds(run, failure, rounds, number, budget),
                tier=tier,
                tier_move=attempt + 1 < len(tiers),
                strategy=strategy,
                trace=trace,
                usage_limits=usage_limits,
            )
            run, failure, rounds, number = (
                repaired.run,
                repaired.failure,
                repaired.used,
                repaired.number,
            )
            rounds_spent = repaired.spent
            total = total.plus(run)
            largest_request = max(largest_request, run.largest_request_tokens)
            tool_calls += run.tool_calls
            if tier:
                spent[tier] = spent.get(tier, TierSpend()).plus(run)
            moved = _moved_message(
                run, repaired, attempt=attempt, tiers=tiers, message=inputs.message
            )
            if moved is None:
                if conversation is not None:
                    conversation.current = run.conversation
                break
            seed = None
            _discard(source, start)
            attempt += 1
            number += 1
            strategy = strategy_for(number, moves_tier=True)
            message = moved
    reason = failure.reason if failure else ""
    klass = failure.klass if failure else None
    reason = _one_tier_reason(reason, failure, tiers)
    outcome = StepOutcome(
        item=item,
        group=inputs.group.number,
        title=inputs.group.title,
        status=StepStatus.STOPPED,
        last_message=run.last_message,
        requests=total.requests,
        tool_calls=tool_calls,
        tool_counts=dict(log.calls),
        tool_errors=log.tool_errors,
        tool_error_counts=dict(log.tool_error_counts),
        tool_error_classes={k: dict(v) for k, v in log.tool_class_counts.items()},
        input_tokens=total.input_tokens,
        cache_read_tokens=total.cache_read_tokens,
        output_tokens=total.output_tokens,
        first_request_tokens=first_request,
        first_request_input_tokens=first_request_input,
        largest_request_tokens=largest_request,
        limit_class=run.limit_class,
        removed=tuple(log.removed),
        repair_rounds=rounds,
        tier=tried[-1] if tried else "",
        tiers=tuple(tried),
        tier_spend=spent,
        fail_to_pass=log.fail_to_pass,
        extension=limits.extension,
    )
    if reason and rounds_spent:
        reason = f"{reason}\n{MESSAGES.roadmap.implement_stop_rounds.format(rounds=budget)}"
    commit = ""
    if not reason:
        commit, reason = _commit_group(source, inputs, item)
    if reason:
        diff, cut, reason = _read_discarded_diff(source, start, reason)
        return outcome.model_copy(
            update={"reason": reason, "diff": diff, "diff_cut": cut, "failure_class": klass}
        )
    return outcome.model_copy(
        update={
            "status": StepStatus.DONE,
            "commit": commit,
            "verified": tuple(log.verified),
        }
    )


def _discard(source: Path, start: str) -> None:
    """Reset the checkout to `start`, the commit where the step started, and remove the files that
    git does not track. A step that does not end done keeps no work (#6559)."""
    _git_output(source, "reset", "--hard", start)
    _git_output(source, "clean", "-fd")


def _with_shell_spend(outcome: StepOutcome, broker: StepBroker | None) -> StepOutcome:
    """The outcome of a step with the spend of its shell calls through the broker of the step
    (#3820): each tier of `tier_spend` takes the requests and tokens of the shell calls of its
    attempt, and the totals of the outcome take every shell call, as the model spend of a step that
    names no tier adds to the totals only."""
    spends = broker.spend_by_tier() if broker is not None else {}
    if not spends:
        return outcome
    tiers = dict(outcome.tier_spend)
    totals = TierSpend(
        requests=outcome.requests,
        input_tokens=outcome.input_tokens,
        cache_read_tokens=outcome.cache_read_tokens,
        output_tokens=outcome.output_tokens,
    )
    for tier, spend in spends.items():
        totals = totals.plus_shell(spend)
        if tier:
            tiers[tier] = tiers.get(tier, TierSpend()).plus_shell(spend)
    return outcome.model_copy(
        update={
            "requests": totals.requests,
            "input_tokens": totals.input_tokens,
            "cache_read_tokens": totals.cache_read_tokens,
            "output_tokens": totals.output_tokens,
            "tier_spend": tiers,
        }
    )


def run_step(
    store: ItemReader,
    *,
    item: int,
    group: int,
    source: Path,
    window: int,
    model: Any = None,
    fix: FixRequest | None = None,
    hooks: Path | None = None,
    preset: ToolchainPreset = DEVOPS_CLI_PRESET,
    step_class: StepClass = StepClass.EDIT,
    ladder: Sequence[str] | None = None,
    model_for_tier: Callable[[str], Any] | None = None,
    tier_health: Callable[[Sequence[str]], Mapping[str, bool]] | None = None,
    trace: ImplementTrace | None = None,
    spend: ItemSpend | None = None,
    recorded_tests: frozenset[str] = frozenset(),
    mcp_toolset: AbstractToolset[Any] | None = None,
    earlier: EarlierStop | None = None,
    usage_limits: UsageLimits | None = None,
    token_cap: TokenCap | None = None,
    comments: StepComments | None = None,
    tools: bool = True,
    conversation: StepConversation | None = None,
    row: str = "implement",
) -> StepOutcome:
    """Run group `group` of item `item` in the checkout `source`, with the pydantic-ai `model`.

    The step commits the group with the type and the scope of the item, the group title and the
    issue reference (`step_commit_title`) when every exit check passes. Otherwise it resets the
    checkout to the commit it started at, also when the agent made commits or the run raises
    (#6559). It reads the item once and writes nothing to GitHub. A failed model call ends
    the step as stopped, with the diff of the work. Raises `RoadmapImplementError` for a step it
    refuses to start, and `AICredentialsError` when the model refuses the key. With `fix`, the
    step makes the failed check pass and ticks no task (`run_fix_step`). `hooks` is the trusted
    configuration of the hooks of the project (`trusted_config`): the step runs its `pre-commit`
    stage as an exit check, and none when `hooks` is None (#3043). With a `trace`, the step adds
    its model calls, tool calls, exit checks and retries to it (#3032).

    The step runs the ladder of `step_class` (#3060): `ladder` names the tiers, else the setting
    `roadmap.implement.ladder` does. `model_for_tier` builds the model of one tier; without it,
    every tier runs on `model`. `tier_health` reads the gateway's health of each tier before an
    attempt; without it, the gateway is read when `ai.provider` is `gateway`.

    The step stops before a model request when it has spent a budget of `roadmap.implement`
    (#3053): the input tokens or the seconds of the step, or those of the run of the item. `spend`
    is what the run spent before this step; without it the item has spent nothing. A step that
    reaches its token budget gets one extension when the digest of its last tool calls shows
    progress (#4394, `StepBudget`). A `token_cap` replaces the token budget of the step and its
    extension (#5971).

    `recorded_tests` holds each test, as `path::name`, that the step may lose (#3490). The caller
    reads it from a text that the agent cannot edit. With no value, each lost test stops the step.
    `earlier` holds the stop of the earlier Job, which only the first step of a run gets (#4071).
    `usage_limits` holds the requests and the tool calls of a run of the agent: the loop guard of
    the job, `roadmap.implement.max_requests` and `max_tool_calls`, when the caller gives none
    (#4688, #5440). The step reads its limits of `roadmap.implement` once, when it starts.

    When the step ends, done, stopped or with an error, it stops the loopback broker of its shell
    first, so the token of the step dies with it (#3820), then writes the disk use of the home volume
    to the Job log in a runner Job, and then removes the files that git ignores and that its agent
    left: the tree `mutants/` of a mutation run and the files of the scratch folder (`end_step`,
    #6076). `start_step_broker` reads the settings and runs no broker for a provider that is not the
    gateway or for an absent AI key. A shell call through the broker counts as a model call of the
    attempt that ran it: its new tokens go to the budget of the step, and its requests and tokens to
    the tier record of the outcome (#3820).

    `comments` are the comments of the item that the run read: the inputs hold them, the agent
    reads them with `read_comment`, and the outcome names each one that the inputs held whole
    (#6167).
    """
    inputs = replace(
        build_step_inputs(
            store,
            item=item,
            group=group,
            source=source,
            window=window,
            fix=fix,
            earlier=earlier,
            preset=preset,
            comments=comments,
            hooks=hooks,
        ),
        hooks=hooks,
        recorded_tests=recorded_tests,
        preset=preset,
    )
    if model is None and model_for_tier is None:
        raise RoadmapImplementError(MESSAGES.roadmap.implement_no_model)
    _require_clean(source)
    logging.getLogger(__name__).info(
        "%s", MESSAGES.roadmap.implement_step_start.format(group=group)
    )
    start = _git_output(source, "rev-parse", "HEAD").strip()
    log = ToolCallLog(source, trace=trace, row=row)
    budget = StepBudget(
        spend,
        progress=log.progress,
        cap=token_cap,
        window_share=lambda: log.last_input_tokens / window if window > 0 else 0.0,
    )
    done = False
    broker: StepBroker | None = None
    try:
        with ensure_agent_run_context(row, item, group):
            broker = start_step_broker(budget)
            outcome = _attempt(
                source,
                model,
                window,
                inputs,
                item,
                start,
                log,
                tiers=_ladder_tiers(step_class, ladder),
                model_for_tier=model_for_tier,
                tier_health=tier_health or _gateway_tier_health,
                limits=budget,
                usage_limits=usage_limits or step_usage_limits(log.limits),
                trace=trace,
                mcp_toolset=mcp_toolset,
                tools=tools,
                conversation=conversation,
            )
            outcome = outcome.model_copy(update={"comments": inputs.comments.used})
            done = outcome.status is StepStatus.DONE
            return _with_shell_spend(outcome, broker)
    finally:
        stop_step_broker(broker)
        if not done:
            _discard(source, start)
        end_step(source, inputs.group.title)


def run_fix_step(
    store: ItemReader,
    *,
    item: int,
    fix: FixRequest,
    source: Path,
    window: int,
    model: Any = None,
    hooks: Path | None = None,
    preset: ToolchainPreset = DEVOPS_CLI_PRESET,
    ladder: Sequence[str] | None = None,
    model_for_tier: Callable[[str], Any] | None = None,
    tier_health: Callable[[Sequence[str]], Mapping[str, bool]] | None = None,
    trace: ImplementTrace | None = None,
    spend: ItemSpend | None = None,
    recorded_tests: frozenset[str] = frozenset(),
    usage_limits: UsageLimits | None = None,
    token_cap: TokenCap | None = None,
    comments: StepComments | None = None,
    tools: bool = True,
    conversation: StepConversation | None = None,
    row: str = "implement",
) -> StepOutcome:
    """Run the fix of the failed check `fix` for item `item` in the checkout `source`: a step
    whose group is "Make check <name> pass". It commits with the type and the scope of the item,
    that title and the issue reference (`step_commit_title`) when the exit checks pass, and
    `tasks.md` is as it was. Its ladder is the `repair` ladder (#3060). `usage_limits` is as in
    `run_step`, and so are `token_cap` and `comments`."""
    return run_step(
        store,
        item=item,
        group=CONST_ROADMAP_IMPLEMENT_FIX_GROUP,
        source=source,
        window=window,
        model=model,
        fix=fix,
        hooks=hooks,
        preset=preset,
        step_class=StepClass.REPAIR,
        ladder=ladder,
        model_for_tier=model_for_tier,
        tier_health=tier_health,
        trace=trace,
        spend=spend,
        recorded_tests=recorded_tests,
        usage_limits=usage_limits,
        token_cap=token_cap,
        comments=comments,
        tools=tools,
        conversation=conversation,
        row=row,
    )


# ── The report and the dry run ────────────────────────────────────────────────────────────


def dry_run_step(repo: str, *, item: int, group: int, model: str) -> StepOutcome:
    """The outcome of a dry run: the requests a step makes, and no request made. A step reads the
    item once, and then asks `model` up to `roadmap.implement.max_requests` times."""
    from devops_cli.dry_run.requests import PlannedRequest
    from devops_cli.roadmap.request_plan import StoreRequests

    texts = MESSAGES.roadmap
    asked = PlannedRequest(
        method=texts.implement_model_request,
        target=texts.implement_model_target.format(model=model, group=group, item=item),
        repeat=texts.implement_model_repeat.format(
            limit=load_settings().roadmap.implement.max_requests
        ),
    )
    planned = (*StoreRequests(repo).issue(f"#{item}"), asked)
    return StepOutcome(
        item=item,
        group=group,
        title="",
        status=StepStatus.STOPPED,
        reason=texts.implement_dry_run_reason,
        dry_run=True,
        planned_requests=tuple(request.line() for request in planned),
    )


def render_outcome(outcome: StepOutcome, repo: str, fmt: str) -> None:
    """Print the outcome in the format `fmt`: a table, or the model's fields as JSON or YAML."""
    from devops_cli.config.constants import CONST_OUTPUT_FORMAT_TABLE
    from devops_cli.output import print_key_values, write_stdout
    from devops_cli.output.markup import escape_text
    from devops_cli.output.serialization import emit_serialized

    if fmt != CONST_OUTPUT_FORMAT_TABLE:
        emit_serialized(outcome.model_dump(mode="json"), fmt)
        return
    texts = MESSAGES.roadmap
    if outcome.dry_run:
        heading = texts.plan_dry_run_title.format(job="implement", repo=repo)
        numbered = (f"{number}. {line}" for number, line in enumerate(outcome.planned_requests, 1))
        write_stdout("\n\n".join([heading, texts.plan_dry_run, "\n".join(numbered)]) + "\n")
        return
    labels = texts.implement_labels
    rows = {
        labels["status"]: outcome.status.value,
        labels["reason"]: escape_text(outcome.reason),
        labels["commit"]: outcome.commit,
        labels["requests"]: str(outcome.requests),
        labels["tool_calls"]: str(outcome.tool_calls),
        labels["input_tokens"]: str(outcome.input_tokens),
        labels["output_tokens"]: str(outcome.output_tokens),
        labels["repair_rounds"]: str(outcome.repair_rounds),
        labels["last_message"]: escape_text(outcome.last_message),
    }
    if outcome.tiers:
        rows[labels["tiers"]] = escape_text(", ".join(outcome.tiers))
    if outcome.removed:
        rows[labels["removed"]] = escape_text(", ".join(outcome.removed))
    title = texts.implement_title.format(
        item=outcome.item, group=outcome.group, title=outcome.title
    )
    print_key_values(title, rows)
