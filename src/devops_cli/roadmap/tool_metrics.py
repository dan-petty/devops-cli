"""The metrics of the tool calls of a run of a roadmap job (#3240).

`observe_tool_calls` counts each call of the agent of a job as it runs: the stage job and the
agent of implement and fix-checks use it.

The agent of those jobs is `Coder`, which gives the persistent `shell` tool of the harness to the
model. `observe_tool_calls` registers `hooks.on.event(CommandFinishedEvent)` and takes the outcome
of a `shell` call from that event and its `tool_call_id`, not from the text of its result: an
`exit_code` other than 0 is `exit_nonzero`, a `None` exit code of a foreground call is `timeout`,
and a `None` exit code of a background call is `ok`.

`start_run` adds 0 to `devops_cli_roadmap_tool_calls_total` for each tool that the run offers,
before the run calls one, so a tool that no run calls keeps a series, and an alert can find it.
The same hooks send the run series of a Coder run: `devops_cli_roadmap_tool_answer_chars` with the
size that the model reads, which is the size after `ToolOutputLimits` of the harness reduced the
answer, `devops_cli_roadmap_tool_cuts_total` with `output_limits` for each answer that
`ToolOutputLimits` reduced, `devops_cli_roadmap_tool_calls_per_run` with the calls of the run, and
the limit that ended its tools. They do not call `end_run`, because `end_run` counts each call
again.

`end_run` sends the same series from the `RunTrace` of a run that records its own calls, such as
the investigation of refine.

Each label has a closed set of values: the tools of the registry, the job row, the toolset, the
four outcomes, the eight error classes and the limits. The label for the job row is `row`: the
collector sets the label `job` from the resource and loses a data point attribute of that name.
"""

from __future__ import annotations

import importlib
import logging
import os
import re
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, field
from functools import cache
from typing import Any, Final

from opentelemetry import trace
from pydantic import ValidationError
from pydantic_ai import AgentRunResult, ModelRetry, RunContext
from pydantic_ai.capabilities import (
    Hooks,
    RawToolArgs,
    ValidatedToolArgs,
    WrapToolExecuteHandler,
)
from pydantic_ai.exceptions import (
    ToolFailed,
    ToolFailedError,
    ToolRetryError,
    UnexpectedModelBehavior,
)
from pydantic_ai.messages import ToolCallPart, ToolReturn
from pydantic_ai.tools import ToolDefinition
from pydantic_ai_harness.shell import SHELL_TOOL_NAMES, CommandFinishedEvent
from pydantic_ai_harness.wrap_up_at_limits import LimitName, wrapped_up_by
from typer._click.exceptions import UsageError

from devops_cli.roadmap.agent_run import RunLimit, RunTrace, ToolErrorClass, ToolOutcome
from devops_cli.roadmap.job_result import record_attempt_tool
from devops_cli.security.sanitizer import redact_text
from devops_cli.telemetry.instruments import (
    ROADMAP_SHELL_CALLS_TOTAL,
    ROADMAP_TOOL_ANSWER_CHARS,
    ROADMAP_TOOL_CALLS_PER_RUN,
    ROADMAP_TOOL_CALLS_TOTAL,
    ROADMAP_TOOL_CUTS_TOTAL,
    ROADMAP_TOOL_LIMIT_HITS_TOTAL,
    emit,
)
from devops_cli.telemetry.severity import SEVERITY_LABEL, Severity, run_severity
from devops_cli.telemetry.usage_errors import usage_error_sequence

logger = logging.getLogger(__name__)

# The last lines of a result of the shell tool of the harness: a command that exited with a
# status other than 0, and a command that ran past its wait (#4493).
_EXIT_CODE_LINE: Final[re.Pattern[str]] = re.compile(r"\[exit code: (-?\d+)\]")
_TIMED_OUT_LINE: Final[str] = "[Command timed out after "

# The persistent tool of the shell, which ends its result with the status JSON
# `{"pid": N, "exit_code": X}`, and the mode of a call that returns before its command ends
# (#9200). The package exports `SHELL_TOOL_NAMES` and no name of that one tool.
_SHELL_TOOL: Final[str] = "shell"
_BACKGROUND_MODE: Final[str] = "background"
# The shell tool whose result ends with the trailers of `shell_exit_status`. The persistent
# `shell` tool ends its result with a status JSON, and `start_command`, `check_command` and
# `stop_command` report a start or a status, so those keep the outcome of their text (#9200).
_TRAILER_TOOLS: Final[frozenset[str]] = frozenset({"run_command"})

# The command classes of a shell call: the first simple command of the list that is not `cd`, or
# the command after `uv run`, when it is in this list, else `other`. The list is fixed, so the
# label has at most 32 values (#10594).
SHELL_COMMAND_CLASSES: Final[frozenset[str]] = frozenset(
    "pytest git make uv python ruff mypy devops pre-commit npm pip cargo go sh bash ls cat grep rg "
    "sed find tofu kubectl docker podman curl test echo cd sleep diff".split()
)
_OTHER_CLASS: Final[str] = "other"
_CD_CLASS: Final[str] = "cd"
_UV_CLASS: Final[str] = "uv"
_ENV_ASSIGNMENT: Final[re.Pattern[str]] = re.compile(r"[A-Za-z_][A-Za-z0-9_]*=\S*")


@cache
def _bash_parser() -> Any | None:
    """One tree-sitter Bash parser for the process, built as `ai/ast/engine.py` builds it, or None
    when the grammar does not load."""
    try:
        ts_mod = importlib.import_module("tree_sitter")
        grammar_mod = importlib.import_module("tree_sitter_bash")
        return ts_mod.Parser(ts_mod.Language(grammar_mod.language()))
    except Exception as exc:  # noqa: BLE001 - a grammar that does not load falls back to the first word
        logger.debug("Bash parser load error: %s", exc)
        return None


def _classify_word(word: str) -> str:
    """The class of one word: its base name after `redact_text`, when the word is in
    `SHELL_COMMAND_CLASSES`, else `other`. No argument is kept (#10594)."""
    name = os.path.basename(redact_text(word))
    return name if name in SHELL_COMMAND_CLASSES else _OTHER_CLASS


def _first_word_class(command: object) -> str:
    """The class of a shell command by its first word, after `redact_text`, the base name of a path
    and any leading `NAME=value` (#10594). This is the rule when the parser finds no command."""
    words = str(command or "").split()
    while words and _ENV_ASSIGNMENT.fullmatch(words[0]):
        words.pop(0)
    if not words:
        return _OTHER_CLASS
    return _classify_word(words[0])


def _word_text(node: Any) -> str:
    """The text of a tree-sitter node, with a replacement for a byte that is no UTF-8."""
    text: bytes = node.text
    return text.decode("utf-8", errors="replace")


# The node types of a command substitution: the commands that they hold are no separate command
# of the list, also when the substitution is in a node that is no `command` (#12103).
_SUBSTITUTION_NODES: Final[frozenset[str]] = frozenset(
    {"command_substitution", "process_substitution"}
)


def _command_nodes(root: Any) -> Iterable[tuple[str, list[str]]]:
    """Yield the name and the argument words of each simple command of the tree in source order.
    The walk does not descend into a `command` node or a substitution node, so a `git` inside
    `$(git ...)` is no separate command (#12103)."""
    stack: list[Any] = [root]
    while stack:
        node = stack.pop()
        if node.type == "command":
            name = node.child_by_field_name("name")
            if name is not None:
                arguments = [_word_text(arg) for arg in node.children_by_field_name("argument")]
                yield _word_text(name), arguments
            continue
        if node.type in _SUBSTITUTION_NODES:
            continue
        stack.extend(reversed(node.named_children))


def _unwrap_uv_run(word: str, arguments: list[str]) -> str:
    """The command that `uv run <command>` runs, or `word` when it is no `uv run`, when the word
    after `run` is an option, or when there is no such word (#12103)."""
    if _classify_word(word) != _UV_CLASS:
        return word
    if len(arguments) < 2 or arguments[0] != "run" or arguments[1].startswith("-"):
        return word
    return arguments[1]


def _parse_commands(command: object) -> list[tuple[str, list[str]]] | None:
    """The simple commands of `command` in source order, or None when the Bash parser does not load,
    finds an error in the command, or finds no command."""
    parser = _bash_parser()
    if parser is None:
        return None
    tree = parser.parse(str(command or "").encode("utf-8", errors="replace"))
    if tree.root_node.has_error:
        return None
    return list(_command_nodes(tree.root_node)) or None


def command_class(command: object) -> str:
    """The class of a shell command: the name of the first simple command of the list that is not
    `cd`, or the command after `uv run`, after `redact_text` and the base name of a path, when the
    name is in `SHELL_COMMAND_CLASSES`, else `other`. A command that holds only `cd` gives `cd`. A
    command that the Bash parser cannot parse keeps the first-word rule of `_first_word_class`. No
    argument is kept (#10594, #12103)."""
    commands = _parse_commands(command)
    if commands is None:
        return _first_word_class(command)
    for word, arguments in commands:
        if _classify_word(word) == _CD_CLASS:
            continue
        return _classify_word(_unwrap_uv_run(word, arguments))
    return _CD_CLASS


def _exit_one_is_an_answer(command: object) -> bool:
    """Whether an exit code of 1 of `command` is an answer: the call holds at least one simple
    command other than `cd`, and each of them, after `uv run`, has a class in
    `_EXIT_ONE_IS_AN_ANSWER`. In a list of two or more commands, the exit code can come from a
    command that is no search or compare command, so exit 1 stays an error (#10636, #12103)."""
    commands = _parse_commands(command)
    if commands is None:
        return _first_word_class(command) in _EXIT_ONE_IS_AN_ANSWER
    classes = [
        _classify_word(_unwrap_uv_run(word, arguments))
        for word, arguments in commands
        if _classify_word(word) != _CD_CLASS
    ]
    return bool(classes) and all(klass in _EXIT_ONE_IS_AN_ANSWER for klass in classes)


# The `cap` of a cut that `ToolOutputLimits` of the harness made, beside the five caps of the
# project (#9200).
_CAP_OUTPUT_LIMITS: Final[str] = "output_limits"

# The limit that `WrapUpAtLimits` of the harness reached, as the counter of the limit hits labels
# it. The tokens, the cost and the timeout add no count, because no roadmap job sets one (#9200).
_LIMIT_NAMES: Final[Mapping[LimitName, RunLimit | None]] = {
    "tool_calls_limit": RunLimit.CALLS,
    "request_limit": RunLimit.REQUESTS,
    "input_tokens_limit": None,
    "output_tokens_limit": None,
    "total_tokens_limit": None,
    "cost_limit": None,
    "timeout": None,
}

# What a caller of `observe_tool_calls` learns of each call: the tool, how it ended and why.
ToolSeen = Callable[[str, ToolOutcome, ToolErrorClass], None]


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


def shell_exit_status(result: object) -> int | None:
    """The exit status that the shell tool of the harness reports in `result` (#4393, #4493), or
    None. `run_command` ends the result of a command that exits with a status other than 0 with the
    line `[exit code: <n>]`. It ends the result of a command that ran past its wait with the line of
    the timeout: the harness killed that command, so it has no status. Any other text is the result
    of a command that exited with 0. A result that is no text gives none."""
    if not isinstance(result, str):
        return None
    last = result.rstrip().rpartition("\n")[2]
    if last.startswith(_TIMED_OUT_LINE):
        return None
    found = _EXIT_CODE_LINE.fullmatch(last)
    return int(found.group(1)) if found is not None else 0


def _result_outcome(
    result: object, *, is_shell: bool, usage_hit: bool
) -> tuple[ToolOutcome, ToolErrorClass]:
    if usage_hit:
        return ToolOutcome.ERROR, ToolErrorClass.CLI_USAGE
    if is_shell:
        status = shell_exit_status(result)
        if status is None:
            return ToolOutcome.ERROR, ToolErrorClass.TIMEOUT
        if status != 0:
            return ToolOutcome.ERROR, ToolErrorClass.EXIT_NONZERO
    text = str(result) if result is not None else ""
    return (ToolOutcome.OK if text.strip() else ToolOutcome.EMPTY), ToolErrorClass.NONE


# The command classes whose exit code 1 is an answer: no match, or a difference (#10636).
_EXIT_ONE_IS_AN_ANSWER: Final[frozenset[str]] = frozenset({"grep", "rg", "test", "diff"})


def _shell_outcome(
    exit_code: int | None, mode: str | None, exit_one_is_an_answer: bool = False
) -> tuple[ToolOutcome, ToolErrorClass]:
    """The outcome of a call of the persistent `shell` tool, from the `exit_code` of its
    `CommandFinishedEvent` and the `mode` of its arguments (#9200). The harness emits no event for
    a call that raises, so a refusal keeps the outcome of its exception. A background call returns
    before its command ends, so a `None` exit code is no failure of it. When `exit_one_is_an_answer`
    holds, the exit code 1 is `empty`; the exit code 2 or more stays an error."""
    if exit_code is None:
        if mode == _BACKGROUND_MODE:
            return ToolOutcome.OK, ToolErrorClass.NONE
        return ToolOutcome.ERROR, ToolErrorClass.TIMEOUT
    if exit_code == 1 and exit_one_is_an_answer:
        return ToolOutcome.EMPTY, ToolErrorClass.NONE
    if exit_code != 0:
        return ToolOutcome.ERROR, ToolErrorClass.EXIT_NONZERO
    return ToolOutcome.OK, ToolErrorClass.NONE


def _answer_chars(result: object) -> int:
    """The number of characters of the answer of a call, as the model reads it. A `ToolReturn`
    (the cut answer of `Spill`) counts its `return_value`: its `metadata` is for the application,
    not for the model, so it is not counted."""
    if isinstance(result, ToolReturn):
        result = result.return_value
    return len(str(result)) if result is not None else 0


@dataclass
class _ToolMetrics:
    """The metrics of the tool calls of one agent under `row` and `toolset`: the count of each call,
    the size and the cut of each answer, and the run series of a Coder run (#9200). It keeps the
    state of the run that `before_run` begins: the `mode` of each call, the raw size of its answer,
    the calls that the listener of the finished event counted, and the number of counted calls."""

    row: str
    toolset: str
    seen: ToolSeen | None = None
    modes: dict[str, str | None] = field(default_factory=dict)
    raw_chars: dict[str, int] = field(default_factory=dict)
    counted: set[str] = field(default_factory=set)
    classes: dict[str, str] = field(default_factory=dict)
    exit_one_answers: dict[str, bool] = field(default_factory=dict)
    started: bool = False
    calls: int = 0

    def reset(self) -> None:
        """Forget the calls of the run that ended, so the next run of the same agent starts clean."""
        self.modes.clear()
        self.raw_chars.clear()
        self.counted.clear()
        self.classes.clear()
        self.exit_one_answers.clear()
        self.started = False
        self.calls = 0

    def count(
        self,
        tool: str,
        outcome: ToolOutcome,
        error_class: ToolErrorClass,
        command_class: str | None = None,
    ) -> None:
        """Send one count of a call, and give it to `seen`."""
        self.calls += 1
        emit_tool_call(
            tool,
            row=self.row,
            toolset=self.toolset,
            outcome=outcome,
            error_class=error_class,
            command_class=command_class,
        )
        if self.seen is not None:
            self.seen(tool, outcome, error_class)

    def emit_answer(self, tool: str, tool_call_id: str, result: object) -> None:
        """Send the size that the model reads of the answer of a call, and a cut when
        `ToolOutputLimits` reduced it (#9200). A call that got no answer adds none."""
        if result is None:
            return
        chars = _answer_chars(result)
        labels = {"tool": tool, "row": self.row, "toolset": self.toolset}
        emit(ROADMAP_TOOL_ANSWER_CHARS, chars, labels)
        raw = self.raw_chars.get(tool_call_id)
        if raw is not None and chars < raw:
            emit(ROADMAP_TOOL_CUTS_TOTAL, 1, {**labels, "cap": _CAP_OUTPUT_LIMITS})

    def register(self, hooks: Hooks[None]) -> Hooks[None]:
        """Add the hooks of the metrics to `hooks`, and return it."""
        hooks.on.before_run(self.begin)
        hooks.on.prepare_tools(self.offer_tools)
        hooks.on.after_tool_execute(self.raw_answer)
        hooks.on.after_run(self.finish)
        hooks.on.tool_validate_error(self.on_validate_error)
        hooks.on.tool_execute(self.on_execute)
        hooks.on.event(CommandFinishedEvent)(self.on_finished)
        return hooks

    async def begin(self, _ctx: RunContext[Any], /) -> None:
        self.reset()

    async def offer_tools(
        self, _ctx: RunContext[Any], /, tool_defs: list[ToolDefinition]
    ) -> list[ToolDefinition]:
        """Add 0 to the counter of each tool that the run offers, before it calls one."""
        if not self.started:
            self.started = True
            start_run((tool_def.name for tool_def in tool_defs), row=self.row, toolset=self.toolset)
        return tool_defs

    async def raw_answer(
        self,
        _ctx: RunContext[Any],
        /,
        *,
        call: ToolCallPart,
        tool_def: ToolDefinition,
        args: ValidatedToolArgs,
        result: Any,
    ) -> Any:
        """Keep the size of the answer of the call before a cap of the harness reduces it."""
        self.raw_chars[call.tool_call_id] = _answer_chars(result)
        return result

    async def on_finished(self, _ctx: RunContext[Any], event: CommandFinishedEvent, /) -> None:
        """Count a call of the persistent shell tool from its finished event (#9200)."""
        tool_call_id = event.tool_call_id or ""
        self.counted.add(tool_call_id)
        outcome, error_class = _shell_outcome(
            event.exit_code,
            self.modes.get(tool_call_id),
            self.exit_one_answers.get(tool_call_id, False),
        )
        klass = self.classes.get(tool_call_id, _OTHER_CLASS)
        self.count(_SHELL_TOOL, outcome, error_class, klass)
        emit(
            ROADMAP_SHELL_CALLS_TOTAL,
            1,
            {
                "row": self.row,
                "toolset": self.toolset,
                "command_class": klass,
                "error_class": error_class.value,
            },
        )

    async def finish(
        self, _ctx: RunContext[Any], /, *, result: AgentRunResult[Any]
    ) -> AgentRunResult[Any]:
        """Send the calls of the run and the limit that ended its tools."""
        run = {"row": self.row, "toolset": self.toolset}
        emit(ROADMAP_TOOL_CALLS_PER_RUN, self.calls, run)
        reached = wrapped_up_by(result.new_messages())
        if reached is not None and (limit := _LIMIT_NAMES[reached]) is not None:
            emit(ROADMAP_TOOL_LIMIT_HITS_TOTAL, 1, {**run, "limit": limit.value})
        return result

    async def on_validate_error(
        self,
        _ctx: RunContext[Any],
        /,
        *,
        call: ToolCallPart,
        tool_def: ToolDefinition,
        args: RawToolArgs,
        error: ValidationError | ModelRetry,
    ) -> ValidatedToolArgs:
        self.count(call.tool_name, ToolOutcome.ERROR, ToolErrorClass.INVALID_ARGS)
        raise error

    async def on_execute(
        self,
        _ctx: RunContext[Any],
        /,
        *,
        call: ToolCallPart,
        tool_def: ToolDefinition,
        args: ValidatedToolArgs,
        handler: WrapToolExecuteHandler,
    ) -> Any:
        """Count a call that the listener of the finished event did not count, and send the size of
        the answer that the model reads."""
        usage_before = usage_error_sequence()
        persistent = call.tool_name == _SHELL_TOOL
        if persistent:
            self.modes[call.tool_call_id] = args.get("mode")
            klass = command_class(args.get("command"))
            self.classes[call.tool_call_id] = klass
            self.exit_one_answers[call.tool_call_id] = _exit_one_is_an_answer(args.get("command"))
            trace.get_current_span().set_attribute("shell.command_class", klass)
        try:
            result = await handler(args)
        except (
            ToolRetryError,
            UnexpectedModelBehavior,
            ToolFailed,
            ToolFailedError,
            UsageError,
        ) as exc:
            self.count_raised(call, exc, usage_before)
            raise
        if not persistent:
            outcome, error_class = _result_outcome(
                result,
                is_shell=call.tool_name in _TRAILER_TOOLS,
                usage_hit=usage_error_sequence() != usage_before,
            )
            self.count(call.tool_name, outcome, error_class)
        self.emit_answer(call.tool_name, call.tool_call_id, result)
        return result

    def count_raised(self, call: ToolCallPart, exc: BaseException, usage_before: int) -> None:
        """Count a call that raised, unless its finished event counted it already."""
        if usage_error_sequence() != usage_before:
            error_class = ToolErrorClass.CLI_USAGE
        elif is_policy_refusal(exc):
            error_class = ToolErrorClass.REFUSED
        else:
            error_class = error_class_from_exception(exc)
        refused = call.tool_name in SHELL_TOOL_NAMES and error_class is ToolErrorClass.REFUSED
        if call.tool_call_id not in self.counted:
            persistent = call.tool_name == _SHELL_TOOL
            self.count(
                call.tool_name,
                ToolOutcome.REFUSED if refused else ToolOutcome.ERROR,
                error_class,
                self.classes.get(call.tool_call_id) if persistent else None,
            )


def observe_tool_calls(
    hooks: Hooks[None], *, row: str, toolset: str, seen: ToolSeen | None = None
) -> Hooks[None]:
    """Add to `hooks` the count of each tool call of a run under `row` and `toolset`, with its
    outcome and its error class (#5179), the size and the cut of each answer, and the run series of
    a Coder run (#9200), and give each count to `seen`. Returns `hooks`."""
    return _ToolMetrics(row=row, toolset=toolset, seen=seen).register(hooks)


def error_class_from_exception(exc: BaseException) -> ToolErrorClass:
    """Classify an exception cause chain into the closed `ToolErrorClass` set (#5179)."""
    cause: BaseException | None = exc
    seen: set[int] = set()
    while cause is not None and id(cause) not in seen:
        seen.add(id(cause))
        if isinstance(cause, UsageError):
            return ToolErrorClass.CLI_USAGE
        if isinstance(cause, PermissionError):
            return ToolErrorClass.REFUSED
        if isinstance(cause, TimeoutError):
            return ToolErrorClass.TIMEOUT
        if isinstance(cause, ValidationError):
            return ToolErrorClass.INVALID_ARGS
        cause = cause.__cause__
    return ToolErrorClass.EXIT_NONZERO


# The error classes that an exception in the tool itself causes: the call raised, or a cap cut its
# answer. Every other error class is a refusal or a designed failure, so it is handled (#10631).
_UNHANDLED_ERROR_CLASSES: Final[frozenset[ToolErrorClass]] = frozenset(
    {ToolErrorClass.MODEL_ERROR, ToolErrorClass.OUTPUT_CAP}
)


def tool_severity(outcome: ToolOutcome, error_class: ToolErrorClass) -> Severity:
    """The severity of a tool call: `ok` for `ok` and `empty`, `unhandled_error` for an exception
    in the tool, else `handled_error`. A tool call has no warning level (#10631)."""
    if outcome in (ToolOutcome.OK, ToolOutcome.EMPTY):
        return Severity.OK
    return run_severity(handled=error_class not in _UNHANDLED_ERROR_CLASSES)


def emit_tool_call(
    tool: str,
    *,
    row: str,
    toolset: str,
    outcome: ToolOutcome,
    error_class: ToolErrorClass = ToolErrorClass.NONE,
    command_class: str | None = None,
    record_attempt: bool = True,
) -> None:
    """Emit one `devops_cli_roadmap_tool_calls_total` sample and record on any active attempt."""
    labels = {
        "tool": tool,
        "row": row,
        "toolset": toolset,
        "outcome": outcome.value,
        "error_class": error_class.value,
        SEVERITY_LABEL: tool_severity(outcome, error_class).value,
    }
    if command_class is not None:
        labels["command_class"] = command_class
    emit(ROADMAP_TOOL_CALLS_TOTAL, 1, labels)
    if record_attempt:
        record_attempt_tool(tool, error_class=error_class)


def start_run(tools: Iterable[str], *, row: str, toolset: str) -> None:
    """Add 0 to the counter of the calls for each of `tools`, with the outcome `ok`."""
    for tool in tools:
        labels = {
            "tool": tool,
            "row": row,
            "toolset": toolset,
            "outcome": ToolOutcome.OK.value,
            "error_class": ToolErrorClass.NONE.value,
            SEVERITY_LABEL: Severity.OK.value,
        }
        emit(ROADMAP_TOOL_CALLS_TOTAL, 0, labels)


def end_run(trace: RunTrace, *, row: str, toolset: str, finished: bool) -> None:
    """Send the calls of one run. A call that got no answer adds no answer size. A run that did not
    finish, because a model call failed, adds its calls, and no count of calls for the run, so a model that is down does not make each tool look unused."""
    for record in trace.tool_calls:
        labels = {"tool": record.name, "row": row, "toolset": toolset}
        emit_tool_call(
            record.name,
            row=row,
            toolset=toolset,
            outcome=record.outcome,
            error_class=record.error_class,
        )
        if record.chars is not None:
            emit(ROADMAP_TOOL_ANSWER_CHARS, record.chars, labels)
        if record.cut is not None:
            emit(ROADMAP_TOOL_CUTS_TOTAL, 1, {**labels, "cap": record.cut})
    if not finished:
        return
    run = {"row": row, "toolset": toolset}
    emit(ROADMAP_TOOL_CALLS_PER_RUN, len(trace.tool_calls), run)
    if trace.limit is not None:
        emit(ROADMAP_TOOL_LIMIT_HITS_TOTAL, 1, {**run, "limit": trace.limit.value})


__all__ = [
    "ToolErrorClass",
    "emit_tool_call",
    "end_run",
    "error_class_from_exception",
    "is_policy_refusal",
    "observe_tool_calls",
    "shell_exit_status",
    "start_run",
]


__all__ = ["end_run", "start_run"]
