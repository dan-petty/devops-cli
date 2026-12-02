"""The log of the tool calls of a step (#2758).

A step that stops discards its checkout, so the Job log is the only evidence of what the agent
did. `ToolCallLog` is a pydantic-ai `Hooks` capability. It writes one line to the standard error
stream for each tool call: the tool name, the program of a shell command, and the outcome. A call
that has a command writes one more line before it runs, with the program and its first arguments
(#2806), so a call that the kernel kills leaves its cause in the log. `logged_command` masks that
command, bounds it and escapes it to one line. The line after the call holds no argument, no file
content, no output and no text of a refusal, as an argument can hold a path or a secret and the
text of one refusal repeats the whole command. A retry is the one exception (#2866): its line
holds the reason that the tool returned, which `logged_reason` masks, escapes and cuts, as that
reason is the only evidence of why a tool kept refusing a call. The reason shows the `path`
argument of the call only when the checkout holds that path, as the model chose the text of the
argument. A refusal by policy and a failed validation have no reason. The program is the
first word of the command, as the shell reads it, and only when it is a program that the runner
knows (`RUNNER_TOOLS`). Any other first word is written as "other:" and a digest of the word
(#3520), also a short bare word, as the model can read a password or a token from a file and run
it as a command. The digest is a keyed hash that changes with the process, so the same word has one
digest in a run and a dictionary of passwords cannot find it. The tool name and the program tell a
repeated failed call from a retried path.

It counts each tool call and the calls that came back as a retry. A refusal of a file tool, such as
a path outside the root, is a retry. The log keeps the tool name and the outcome of the last
`roadmap.implement.extension_calls` calls (#4394). `progress` gives their counts, the digest that
the rule of the extension of the step budget reads: the successful edits. The digest holds counts
only.

The line goes to the console stream, not to `logging`: a `devops` process has no handler for the
level INFO, so such a line would never reach the Job log.
"""

from __future__ import annotations

import hashlib
import hmac
import logging
import re
import secrets
import shlex
import time
from collections import Counter, deque
from collections.abc import Sequence
from dataclasses import dataclass, field
from enum import StrEnum
from pathlib import Path
from typing import Any

from pydantic import ValidationError
from pydantic_ai import RunContext
from pydantic_ai.capabilities import Hooks, RawToolArgs, ValidatedToolArgs, WrapToolExecuteHandler
from pydantic_ai.exceptions import (
    ModelRetry,
    ToolFailed,
    ToolFailedError,
    ToolRetryError,
    UnexpectedModelBehavior,
)
from pydantic_ai.messages import ModelResponse, ToolCallPart
from pydantic_ai.models import ModelRequestContext
from pydantic_ai.tools import ToolDefinition
from pydantic_ai_harness.shell import SHELL_TOOL_NAMES
from typer._click.exceptions import UsageError

from devops_cli.config.constants import (
    CONST_ROADMAP_IMPLEMENT_LOG_COMMAND_CHARS,
    CONST_ROADMAP_IMPLEMENT_LOG_COMMAND_READ_CHARS,
    CONST_ROADMAP_IMPLEMENT_LOG_COMMAND_WORDS,
    CONST_ROADMAP_IMPLEMENT_LOG_REASON_CHARS,
    CONST_ROADMAP_IMPLEMENT_REASON_PATHS,
    CONST_ROADMAP_IMPLEMENT_REFUSED_PROGRAMS,
    CONST_ROADMAP_IMPLEMENT_STOP_REASONS,
)
from devops_cli.config.settings import RoadmapImplementConfig, load_settings
from devops_cli.lang import MESSAGES
from devops_cli.output import print_muted
from devops_cli.roadmap.agent_run import ToolErrorClass, bounded_text
from devops_cli.roadmap.agent_run import ToolOutcome as AgentToolOutcome
from devops_cli.roadmap.implement.implement_base_replay import BaseReplay, VerifiedCommand
from devops_cli.roadmap.implement.implement_limits import ProgressDigest
from devops_cli.roadmap.implement.implement_trace import ImplementTrace, argument_digest
from devops_cli.roadmap.implement.implement_usage_ledger import (
    DrainResult,
    ImplementUsageLedger,
    home_ledger_path,
)
from devops_cli.roadmap.runner_tools import tool_names as runner_tool_names
from devops_cli.roadmap.tool_metrics import emit_tool_call, error_class_from_exception
from devops_cli.roadmap.verification_command import without_checkout_prefix
from devops_cli.security.sanitizer import sanitize_command_args_for_display
from devops_cli.telemetry.usage_errors import usage_error_sequence

# The first words that the log may show. They are fixed in the code, so no text of the model
# reaches the log, and the count of programs stays small by design.
_KNOWN_PROGRAMS = frozenset(runner_tool_names())


# The tools whose call with the outcome ok is a successful edit, for the digest of progress (#4394).
_EDIT_TOOLS = frozenset({"write_file", "edit_file"})

# The last lines of a result of the shell tool: a command that exited with a status other than 0,
# and a command that ran past its wait (#4493). The harness writes them in `ShellToolset.run_command`.
_EXIT_CODE_LINE = re.compile(r"\[exit code: (-?\d+)\]")
_TIMED_OUT_LINE = "[Command timed out after "

# The key of the digest that stands for an unknown first word. It lives in this process only.
_DIGEST_KEY = secrets.token_bytes(16)
_DIGEST_CHARS = 12
_PATH_DIGEST_CHARS = 16
FILE_LOG_TOOLS = frozenset({"read_file", "grep", "list_files", "edit_file"})
_logger = logging.getLogger(__name__)
_logger.setLevel(logging.INFO)


class PathClass(StrEnum):
    """Closed path classes logged for file tool calls without exposing paths (#5460)."""

    NAMED_FILE = "named file"
    TEST_FILE = "test file"
    RULE_DOCUMENT = "rule document"
    CHANGE_FOLDER = "change folder"
    OTHER = "other"


def classify_path(raw: str) -> PathClass:
    """Classify `raw` into one of five closed classes without exposing the path (#5460)."""
    normalized = raw.strip().replace("\\", "/")
    while normalized.startswith("./"):
        normalized = normalized[2:]
    normalized = normalized.lstrip("/")
    if not normalized or normalized.endswith("/"):
        return PathClass.OTHER
    if normalized.startswith("tests/") or normalized == "tests":
        return PathClass.TEST_FILE if normalized != "tests" else PathClass.OTHER
    if normalized in {"AGENTS.md", "CONTEXT.md"} or normalized.startswith("docs/guidelines/"):
        return PathClass.RULE_DOCUMENT
    if normalized.startswith("openspec/changes/"):
        return PathClass.CHANGE_FOLDER
    last = normalized.rsplit("/", 1)[-1]
    if "." in last and not last.startswith("."):
        return PathClass.NAMED_FILE
    return PathClass.OTHER


class ToolOutcome(StrEnum):
    """How a tool call ended: it returned, the tool refused it by its policy, it came back as
    another retry, or the tool reported a failed call."""

    OK = "ok"
    REFUSED = "refused"
    RETRY = "retry"
    FAILED = "failed"


def progress_digest(
    calls: Sequence[tuple[str, ToolOutcome]],
    size: int,
    *,
    identical_call_answers: int = 0,
    identical_failing_calls: int = 0,
) -> ProgressDigest | None:
    """The counts of the last `size` (`roadmap.implement.extension_calls`) of `calls`, each a tool
    name and an outcome: the successful edits (#4394) and loop repeat counts (#4847). None when
    there are fewer calls than that, as the counts of a short window say little."""
    window = calls[-size:]
    if len(window) < size:
        return None
    return ProgressDigest(
        calls=len(window),
        edits=sum(tool in _EDIT_TOOLS and outcome is ToolOutcome.OK for tool, outcome in window),
        identical_call_answers=identical_call_answers,
        identical_failing_calls=identical_failing_calls,
    )


def is_policy_refusal(error: BaseException) -> bool:
    """Whether a `PermissionError` is in the cause chain of `error`: the file tools of the harness
    raise their refusals as a `ModelRetry` from a `PermissionError`, and pydantic-ai raises the retry
    error from that. A refusal of the shell never reaches here: `ShellRefusal` returns it as a
    result (#3271)."""
    cause = error.__cause__
    while cause is not None:
        if isinstance(cause, PermissionError):
            return True
        cause = cause.__cause__
    return False


def command_word(args: ValidatedToolArgs) -> str | None:
    """The first word of the `command` argument of a call, as the shell of the harness reads it
    with `shlex`. `None` when the call has no command or the command has no word. The empty string
    when `shlex` cannot read the command: no word of it is a program."""
    command = args.get("command")
    if not isinstance(command, str):
        return None
    try:
        words = shlex.split(command)
    except ValueError:
        return ""
    return words[0] if words else None


def logged_program(word: str | None) -> str:
    """What the log shows for the first word of a command: the word when it is a known program,
    else "other:" and the first 12 hexadecimal characters of the HMAC-SHA256 of the word, with a key
    of this process. Empty when there is no word. A first word can be an assignment with a secret in
    it, a path, an escape sequence or a password, so no other word is written, and the digest cannot
    be reversed by a dictionary."""
    if word is None:
        return ""
    if word in _KNOWN_PROGRAMS:
        return word
    digest = hmac.digest(_DIGEST_KEY, word.encode("utf-8", "surrogateescape"), hashlib.sha256)
    return MESSAGES.roadmap.implement_tool_other_digest.format(digest=digest.hex()[:_DIGEST_CHARS])


def _logged_word(word: str) -> str:
    """What the log shows of one argument. The mask of secrets finds a secret by its form, and
    the value of `name=value` has none, so the line keeps the name and hides the value, except for
    a number such as `--numprocesses=48`. A word with a space is free text, such as a message of a
    commit, and the line hides it (#2806)."""
    name, separator, value = word.partition("=")
    if any(char.isspace() for char in name):
        return MESSAGES.roadmap.implement_tool_masked
    if separator and name and value and not value.isdecimal():
        return f"{name}={MESSAGES.roadmap.implement_tool_masked}"
    return word


def _logged_words(words: list[str]) -> list[str]:
    """The words through `_logged_word`, then through the mask of secrets for the words that
    `_logged_word` left as they were. The mask of secrets reads a flag and its next word, such as
    `--password hunter2`, and it never rewrites the name of a word that `_logged_word` masked."""
    masked = sanitize_command_args_for_display(words)
    return [
        shown if (shown := _logged_word(word)) != word else other
        for word, other in zip(words, masked, strict=True)
    ]


def logged_command(args: ValidatedToolArgs) -> str:
    """What the log shows of a command before the call runs (#2806): the first word and the words
    after it, at most `CONST_ROADMAP_IMPLEMENT_LOG_COMMAND_WORDS`, through `_logged_words`, with
    control characters escaped and the text cut to `CONST_ROADMAP_IMPLEMENT_LOG_COMMAND_CHARS`.
    Empty when the call has no command word. The word "other" when the first word is no known
    program: it can be a password or a token, and the words after it mean nothing without it. Each
    word is read to a fixed length before the mask, so that the cut cannot split a secret."""
    word = command_word(args)
    if word is None:
        return ""
    if word not in _KNOWN_PROGRAMS:
        return MESSAGES.roadmap.implement_tool_other
    words = shlex.split(str(args["command"]))
    shown = _logged_words(
        [
            argument[:CONST_ROADMAP_IMPLEMENT_LOG_COMMAND_READ_CHARS]
            for argument in words[:CONST_ROADMAP_IMPLEMENT_LOG_COMMAND_WORDS]
        ]
    )
    escaped = " ".join(shown).encode("unicode_escape").decode("ascii")
    cut = (
        len(words) > CONST_ROADMAP_IMPLEMENT_LOG_COMMAND_WORDS
        or len(escaped) > CONST_ROADMAP_IMPLEMENT_LOG_COMMAND_CHARS
    )
    return escaped[:CONST_ROADMAP_IMPLEMENT_LOG_COMMAND_CHARS] + (
        MESSAGES.roadmap.implement_tool_cut if cut else ""
    )


def retry_text(error: BaseException) -> str:
    """The message of the `ModelRetry` behind `error` (#2866): the content of the `ToolRetryError`
    that pydantic-ai makes of it, or the retry in the cause chain of the error that ends the run
    when a tool exceeds its retries. Empty when the content is no string: the content of a failed
    validation is a list of errors, and each holds the input of the model."""
    cause: BaseException | None = error
    while cause is not None:
        if isinstance(cause, ToolRetryError):
            content = cause.tool_retry.content
            return content if isinstance(content, str) else ""
        if isinstance(cause, ModelRetry):
            return cause.message
        cause = cause.__cause__
    return ""


def shell_exit_status(result: object) -> int | None:
    """The exit status that the shell tool of the harness reports in `result` (#4393, #4493), or
    None. `run_command` ends the result of a command that exits with a status other than 0 with the
    line `[exit code: <n>]`. It ends the result of a command that ran past its wait with the line of
    the timeout: the harness killed that command, so it has no status. Any other text is the result
    of a command that exited with 0. A result that is no text gives none. The output of a command
    that exits with 0 can end with a line of the same form, so the status is evidence for the
    trace, and no decision of the step reads it."""
    if not isinstance(result, str):
        return None
    last = result.rstrip().rpartition("\n")[2]
    if last.startswith(_TIMED_OUT_LINE):
        return None
    found = _EXIT_CODE_LINE.fullmatch(last)
    return int(found.group(1)) if found is not None else 0


def checkout_path(root: Path | None, path: str) -> str:
    """The path that `path` names inside the checkout `root`, relative to it, or empty when it names
    no file or directory there: a path that does not exist, one that leaves the root, and any path
    when there is no root. The `path` argument is text that the model chose, so it can be a password
    or a token that the mask of secrets cannot find. Only a path that the checkout holds is safe to
    show, and the text shown is the one that the file system gives."""
    if root is None or not (candidate := root / path).exists():
        return ""
    base = root.resolve()
    resolved = candidate.resolve()
    return resolved.relative_to(base).as_posix() if resolved.is_relative_to(base) else ""


def _escaped(text: str) -> str:
    """`text` masked and cut to a fixed length by `bounded_text`, then escaped to one line."""
    return bounded_text(text).encode("unicode_escape").decode("ascii")


def _cut(text: str, limit: int) -> str:
    """`text`, or its first `limit` characters and the mark of a cut when it is longer."""
    if len(text) <= limit:
        return text
    return text[:limit] + MESSAGES.roadmap.implement_tool_cut


def logged_reason(error: BaseException, args: ValidatedToolArgs, root: Path | None = None) -> str:
    """What the log shows of the reason that a tool returned with a retry (#2866): its message,
    with the `path` argument after it when the message lacks the path, masked, escaped to one line
    and cut to `CONST_ROADMAP_IMPLEMENT_LOG_REASON_CHARS`. The path always shows: the cut takes the
    end of the message, not the path. The path shows only when it names a file or a directory of the
    checkout `root` (`checkout_path`). Any other path is text that the model chose, so every place
    that the message names it shows "<path>" instead, and no path follows the message. Empty for a
    refusal by policy, as its text repeats the command or names a path outside the root, and for a
    message that is no string. A message of the file tools holds a path, a pattern, a count or a
    hash, and no content of a file, so the text of the model's `old_text` never shows."""
    if is_policy_refusal(error) or not (text := retry_text(error)):
        return ""
    texts = MESSAGES.roadmap
    path = args.get("path")
    shown = ""
    if isinstance(path, str) and path:
        shown = checkout_path(root, path)
        text = text.replace(path, shown or texts.implement_tool_path_hidden)
    limit = CONST_ROADMAP_IMPLEMENT_LOG_REASON_CHARS
    suffix = ""
    if shown and shown not in text:
        suffix = " " + _cut(_escaped(texts.implement_tool_reason_path.format(path=shown)), limit)
    return _cut(_escaped(text), max(limit - len(suffix), 0)) + suffix


def _timed_out_shell_result(result: object) -> bool:
    """Whether `result` from a shell tool ended with the harness timeout line."""
    if not isinstance(result, str):
        return False
    last = result.rstrip().rpartition("\n")[2]
    return last.startswith(_TIMED_OUT_LINE)


def _ledger_size(home: Path | None) -> int:
    """Return byte size of usage-errors ledger under `home` (or 0 if absent)."""
    if home is None:
        return 0
    candidate = home_ledger_path(home)
    try:
        return candidate.stat().st_size if candidate.is_file() else 0
    except OSError:
        return 0


@dataclass
class ToolCallLog:
    """The counters of one step, and the hooks that fill them. `calls` counts each tool, and
    `retried` counts the retried tool calls, over all turns of the step. `reasons` holds the last
    reasons of the retries of each tool (#2866), and `ended_on` the tool whose retries ended the
    run. `root` is the checkout: a reason shows the `path` argument of a call only when the checkout
    holds that path. A log with no root shows no path. With a `trace`, each call is also an event
    of it (#3032). `parser_failures` counts the tool calls of the current tier that the provider
    could not parse (#3053); the tier loop of the step sets it to 0 for each tier. `recent` holds
    the tool name and the outcome of the last calls of the step, over all its turns and tiers
    (#4394)."""

    root: Path | None = None
    calls: Counter[str] = field(default_factory=Counter[str])
    retried: int = 0
    reasons: dict[str, deque[str]] = field(default_factory=dict[str, deque[str]])
    ended_on: str = ""
    removed: list[str] = field(default_factory=list[str])
    trace: ImplementTrace | None = None
    fail_to_pass: BaseReplay | None = None
    verified: list[VerifiedCommand] = field(default_factory=list[VerifiedCommand])
    parser_failures: int = 0
    # The digest of each failed or retried call of the step, and the reason that the log masked
    # for it (#3570). A repeat of the same call is not run again.
    failed: dict[str, str] = field(default_factory=dict[str, str])
    replied: set[int] = field(default_factory=set[int])
    asked: float = 0.0
    last_input_tokens: int = 0
    recent: deque[tuple[str, ToolOutcome]] = field(default_factory=deque[tuple[str, ToolOutcome]])
    _call_answer_counts: Counter[tuple[str, str]] = field(default_factory=Counter[tuple[str, str]])
    run_path_key: bytes = field(
        default_factory=lambda: secrets.token_bytes(32), repr=False, compare=False
    )

    def path_digest(self, raw_path: str) -> str:
        """Return 16-hex HMAC-SHA256 digest of `raw_path` using the per-run key."""
        return hmac.new(
            self.run_path_key, raw_path.encode("utf-8", "surrogateescape"), hashlib.sha256
        ).hexdigest()[:_PATH_DIGEST_CHARS]

    def _log_file_path(
        self, tool: str, args: ValidatedToolArgs | None, outcome: ToolOutcome
    ) -> None:
        """Log structured path class and keyed digest for file tools without exposing path or key."""
        if tool not in FILE_LOG_TOOLS or args is None:
            return
        raw = next(
            (
                str(args[k])
                for k in ("path", "directory", "target")
                if isinstance(args.get(k), str) and args.get(k)
            ),
            "",
        )
        if (
            not raw
            and isinstance(paths := args.get("paths"), Sequence)
            and not isinstance(paths, str)
        ):
            raw = str(paths[0]) if paths else ""
        shown = checkout_path(self.root, raw) or raw
        cls = classify_path(shown)
        digest = self.path_digest(shown)
        _logger.info(
            "%s",
            MESSAGES.roadmap.implement_tool_line_path.format(
                tool=tool, path_class=cls.value, digest=digest, outcome=outcome.value
            ),
        )

    _failed_call_counts: Counter[str] = field(default_factory=Counter[str])
    limits: RoadmapImplementConfig = field(
        default_factory=lambda: load_settings().roadmap.implement
    )
    row: str = "implement"
    toolset: str = "coder"
    home: Path | None = None
    usage_ledger: ImplementUsageLedger = field(default_factory=ImplementUsageLedger)
    tool_errors: int = 0
    tool_error_counts: Counter[str] = field(default_factory=Counter[str])
    tool_class_counts: dict[str, Counter[str]] = field(default_factory=dict[str, Counter[str]])

    def drain_usage_ledger(self) -> DrainResult:
        """Forward any complete usage-error ledger records from `self.home` (#5453)."""
        return self.usage_ledger.drain(self.home)

    def __post_init__(self) -> None:
        """Keep only the last calls that the rule of the extension reads (#4394, #5440)."""
        self.recent = deque(self.recent, maxlen=self.limits.extension_calls)

    def note_loop_event(
        self,
        digest: str,
        *,
        outcome: ToolOutcome,
        answer: object = "",
    ) -> None:
        """Record identical call+answer pairs and failing call repeats for loop guard (#4847)."""
        if not digest:
            return
        if outcome in (ToolOutcome.RETRY, ToolOutcome.FAILED, ToolOutcome.REFUSED):
            self._failed_call_counts[digest] += 1
        answer_digest = hashlib.sha256(repr(answer).encode("utf-8", "surrogateescape")).hexdigest()[
            :_DIGEST_CHARS
        ]
        self._call_answer_counts[(digest, answer_digest)] += 1

    @property
    def max_identical_call_answers(self) -> int:
        """Highest count of any identical tool call and answer pair seen in this step (#4847)."""
        return max(self._call_answer_counts.values(), default=0)

    @property
    def max_identical_failing_calls(self) -> int:
        """Highest count of repeats of any failing tool call seen in this step (#4847)."""
        return max(self._failed_call_counts.values(), default=0)

    def progress(self) -> ProgressDigest | None:
        """The digest of the last calls of the step, or None when it made too few (#4394)."""
        return progress_digest(
            tuple(self.recent),
            self.limits.extension_calls,
            identical_call_answers=self.max_identical_call_answers,
            identical_failing_calls=self.max_identical_failing_calls,
        )

    def removed_strays(self, names: Sequence[str]) -> None:
        """Keep the names of the stray files that the step deleted (#3092), masked and cut as the
        text of an error is, and write one line to the Job log that names them."""
        if not names:
            return
        self.removed.extend(bounded_text(name) for name in names)
        line = MESSAGES.roadmap.implement_tool_stray.format(paths=self.removed_text(names))
        print_muted(line, to_stderr=True, safe=True)

    def removed_text(self, names: Sequence[str] | None = None) -> str:
        """The deleted stray files on one line: `names`, or all of them when there is no `names`.
        The text is masked and escaped. It lists at most `CONST_ROADMAP_IMPLEMENT_REASON_PATHS`
        names, then the count of the rest."""
        shown = [_escaped(name) for name in (self.removed if names is None else names)]
        limit = CONST_ROADMAP_IMPLEMENT_REASON_PATHS
        text = ", ".join(shown[:limit])
        if len(shown) > limit:
            text += MESSAGES.roadmap.implement_paths_more.format(count=len(shown) - limit)
        return text

    def calls_text(self) -> str:
        """The tool calls of the step: the tools from the most called to the least, such as
        "read_file 4, pr_describe 2", or "0" when none. It lists at most
        `CONST_ROADMAP_IMPLEMENT_REFUSED_PROGRAMS` tools. The rest join the count of "other"."""
        if not self.calls:
            return "0"
        ranked = self.calls.most_common()
        shown = Counter(dict(ranked[:CONST_ROADMAP_IMPLEMENT_REFUSED_PROGRAMS]))
        if rest := sum(count for _, count in ranked[CONST_ROADMAP_IMPLEMENT_REFUSED_PROGRAMS:]):
            shown[MESSAGES.roadmap.implement_tool_other] += rest
        return ", ".join(f"{tool} {count}" for tool, count in shown.most_common())

    def retries_text(self) -> str:
        """The last reasons of the tool that exceeded its retries, for the reason of a stop
        (#2866), or empty when no tool did or the tool gave no reason."""
        if not (reasons := self.reasons.get(self.ended_on)):
            return ""
        return MESSAGES.roadmap.implement_stop_retries.format(
            tool=self.ended_on,
            reasons=MESSAGES.roadmap.implement_stop_reasons_separator.join(reasons),
        )

    def hooks(self) -> Hooks[None]:
        """The capability for the agent of the step."""
        return Hooks(
            tool_execute=self._execute,
            tool_validate_error=self._invalid,
            before_model_request=self._request,
            after_model_request=self._reply,
        )

    def record_call_outcome(
        self,
        tool: str,
        outcome: AgentToolOutcome,
        error_class: ToolErrorClass,
    ) -> None:
        """Emit `devops_cli_roadmap_tool_calls_total` and record errors for attempt summary (#5179)."""
        emit_tool_call(
            tool,
            row=self.row,
            toolset=self.toolset,
            outcome=outcome,
            error_class=error_class,
        )
        if error_class is not ToolErrorClass.NONE:
            self.tool_errors += 1
            self.tool_error_counts[tool] += 1
            self.tool_class_counts.setdefault(tool, Counter())[error_class.value] += 1

    def _note(
        self,
        tool: str,
        program: str,
        outcome: ToolOutcome,
        reason: str = "",
        *,
        digest: str = "",
        status: int | None = None,
        answer: object = "",
        metric_outcome: AgentToolOutcome | None = None,
        error_class: ToolErrorClass = ToolErrorClass.NONE,
        path_args: ValidatedToolArgs | None = None,
    ) -> None:
        """Count a refusal or a retry, keep its reason, add the event of the call to the trace,
        and write the line of the call."""
        if self.trace is not None:
            self.trace.tool_call(tool, program, digest, str(outcome), reason, status)
        self.calls[tool] += 1
        self.recent.append((tool, outcome))
        self.note_loop_event(digest, outcome=outcome, answer=reason or answer)
        if digest and outcome in (ToolOutcome.RETRY, ToolOutcome.FAILED):
            self.failed.setdefault(digest, reason)
        self.retried += outcome is ToolOutcome.RETRY
        if metric_outcome is not None:
            self.record_call_outcome(tool, metric_outcome, error_class)
        self._log_file_path(tool, path_args, outcome)
        texts = MESSAGES.roadmap
        if reason:
            self.reasons.setdefault(
                tool, deque(maxlen=CONST_ROADMAP_IMPLEMENT_STOP_REASONS)
            ).append(reason)
        ended = (
            texts.implement_tool_reason.format(outcome=outcome, reason=reason)
            if reason
            else outcome
        )
        line = (
            texts.implement_tool_line_program.format(tool=tool, program=program, outcome=ended)
            if program
            else texts.implement_tool_line.format(tool=tool, outcome=ended)
        )
        print_muted(line, to_stderr=True, safe=True)

    def _shown(self, args: ValidatedToolArgs) -> ValidatedToolArgs:
        """`args`, with a command that starts with `cd <checkout> &&` cut to the command after it,
        so the log names the program that the model asked for and not the `cd` (#3520)."""
        command = args.get("command")
        if self.root is None or not isinstance(command, str):
            return args
        return {**args, "command": without_checkout_prefix(command, self.root)}

    def _classify_result(
        self,
        result: object,
        *,
        is_shell: bool,
        status: int | None,
        usage_hit: bool,
    ) -> tuple[AgentToolOutcome, ToolErrorClass, str]:
        if usage_hit:
            reason = f"exit {status}" if status is not None and status != 0 else ""
            return AgentToolOutcome.ERROR, ToolErrorClass.CLI_USAGE, reason
        if is_shell and status is None and _timed_out_shell_result(result):
            return AgentToolOutcome.ERROR, ToolErrorClass.TIMEOUT, ""
        if status is not None and status != 0:
            return AgentToolOutcome.ERROR, ToolErrorClass.EXIT_NONZERO, f"exit {status}"
        text = str(result) if result is not None else ""
        outcome = AgentToolOutcome.OK if text.strip() else AgentToolOutcome.EMPTY
        return outcome, ToolErrorClass.NONE, ""

    def _classify_retry_error(
        self,
        error: ToolRetryError | UnexpectedModelBehavior,
        *,
        is_shell: bool,
        usage_hit: bool,
    ) -> tuple[ToolOutcome, AgentToolOutcome, ToolErrorClass]:
        refused = is_policy_refusal(error)
        if usage_hit:
            error_class = ToolErrorClass.CLI_USAGE
        elif refused:
            error_class = ToolErrorClass.REFUSED
        else:
            error_class = error_class_from_exception(error)
        note_outcome = ToolOutcome.REFUSED if (is_shell and refused) else ToolOutcome.RETRY
        metric_outcome = (
            AgentToolOutcome.REFUSED if (is_shell and refused) else AgentToolOutcome.ERROR
        )
        return note_outcome, metric_outcome, error_class

    async def _execute(
        self,
        _ctx: RunContext[Any],
        /,
        *,
        call: ToolCallPart,
        tool_def: ToolDefinition,
        args: ValidatedToolArgs,
        handler: WrapToolExecuteHandler,
    ) -> Any:
        """Run the call, write its line, and pass on the result or the error. The call that
        exceeds the limit of retries reaches here as `UnexpectedModelBehavior`, or as `ToolFailed`
        when `Coder` answers it with a failed result and the run goes on (#5098). Either way its
        reason is kept, so the same call again gets the refusal of a repeated failed call (#3570).
        A refused call that passes a limit of refusals ends the run as `UnexpectedModelBehavior`."""
        shown = self._shown(args)
        program = logged_program(command_word(shown))
        digest = argument_digest(call)
        shell = call.tool_name in SHELL_TOOL_NAMES
        if digest in self.failed:
            # The step does not spend another turn on a call that failed before (#3570).
            self._note(
                call.tool_name,
                program,
                ToolOutcome.REFUSED,
                digest=digest,
                metric_outcome=AgentToolOutcome.REFUSED,
                error_class=ToolErrorClass.REFUSED,
            )
            return MESSAGES.roadmap.implement_tool_repeat_refusal.format(
                reason=self.failed[digest] or MESSAGES.roadmap.implement_tool_repeat_no_reason
            )
        if command := logged_command(shown):
            print_muted(
                MESSAGES.roadmap.implement_tool_started.format(
                    tool=call.tool_name, command=command
                ),
                to_stderr=True,
                safe=True,
            )
        usage_before = usage_error_sequence()
        ledger_before = _ledger_size(self.home)
        try:
            result = await handler(args)
        except (ToolRetryError, UnexpectedModelBehavior) as error:
            if isinstance(error, UnexpectedModelBehavior):
                self.ended_on = call.tool_name
            usage_hit = (
                usage_error_sequence() != usage_before or _ledger_size(self.home) > ledger_before
            )
            if shell:
                self.drain_usage_ledger()
            note_outcome, metric_outcome, error_class = self._classify_retry_error(
                error, is_shell=shell, usage_hit=usage_hit
            )
            self._note(
                call.tool_name,
                program,
                note_outcome,
                logged_reason(error, args, self.root),
                digest=digest,
                metric_outcome=metric_outcome,
                error_class=error_class,
                path_args=args,
            )
            raise
        except (ToolFailed, ToolFailedError, UsageError) as error:
            usage_hit = (
                usage_error_sequence() != usage_before or _ledger_size(self.home) > ledger_before
            )
            if shell:
                self.drain_usage_ledger()
            error_class = (
                ToolErrorClass.CLI_USAGE
                if usage_hit or isinstance(error, UsageError)
                else error_class_from_exception(error)
            )
            metric_outcome = (
                AgentToolOutcome.REFUSED
                if (shell and error_class is ToolErrorClass.REFUSED)
                else AgentToolOutcome.ERROR
            )
            reason = logged_reason(error, args, self.root) if isinstance(error, ToolFailed) else ""
            self._note(
                call.tool_name,
                program,
                ToolOutcome.FAILED,
                reason,
                digest=digest,
                metric_outcome=metric_outcome,
                error_class=error_class,
                path_args=args,
            )
            raise
        status = shell_exit_status(result) if shell else None
        usage_hit = (
            usage_error_sequence() != usage_before or _ledger_size(self.home) > ledger_before
        )
        if shell:
            self.drain_usage_ledger()
        metric_outcome, error_class, reason = self._classify_result(
            result, is_shell=shell, status=status, usage_hit=usage_hit
        )
        self._note(
            call.tool_name,
            program,
            ToolOutcome.OK,
            reason,
            digest=digest,
            status=status,
            answer=result,
            metric_outcome=metric_outcome,
            error_class=error_class,
            path_args=args,
        )
        return result

    async def _request(
        self, _ctx: RunContext[Any], request_context: ModelRequestContext, /
    ) -> ModelRequestContext:
        """Note the time of the request, and pass on the request as it is."""
        self.asked = time.monotonic()
        return request_context

    async def _reply(
        self,
        _ctx: RunContext[Any],
        /,
        *,
        request_context: ModelRequestContext,
        response: ModelResponse,
    ) -> ModelResponse:
        """Add the `model` event of a reply to the trace when the reply comes (#4393), so that it
        stands before the tool calls that it asks for, and pass the reply on. `replied` holds the
        replies that have their event, so that the step adds no second one when its turn ends."""
        self.last_input_tokens = response.usage.input_tokens
        if self.trace is not None:
            self.replied.add(id(response))
            self.trace.model_call(
                response.model_name or "",
                response.usage.input_tokens,
                response.usage.output_tokens,
                time.monotonic() - self.asked,
            )
        return response

    async def _invalid(
        self,
        _ctx: RunContext[Any],
        /,
        *,
        call: ToolCallPart,
        tool_def: ToolDefinition,
        args: RawToolArgs,
        error: ValidationError | ModelRetry,
    ) -> ValidatedToolArgs:
        """Write the line of a call whose arguments failed validation, and pass on the error. The
        arguments are not valid, so the line has no program."""
        self._note(
            call.tool_name,
            "",
            ToolOutcome.RETRY,
            digest=argument_digest(call),
            metric_outcome=AgentToolOutcome.ERROR,
            error_class=ToolErrorClass.INVALID_ARGS,
        )
        raise error
