"""Refine's investigation (#2398): one pydantic-ai agent run, with read-only tools on the commit
refine pinned, for an item whose proposal leaves a question with no verified source.

The tools search, list and read that commit with git, and search the web through the configured providers when
the round allows it. Each tool answer is plain text, cut to `CONST_ROADMAP_REFINE_TOOL_MAX_CHARS`. An
answer that found nothing or could not run carries its outcome (`empty_answer`, `error_answer`),
and each URL a web search returns joins `allowed_urls`, the URLs a source may cite.
`UsageLimits` caps a run. The run's errors become refine's own classes, and its usage goes to
the spend ledger as one record.
"""

from __future__ import annotations

import io
import itertools
import logging
import re
import subprocess
from collections.abc import Callable, Collection, Sequence
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath
from typing import Any, Final, Protocol, cast

from pydantic import BaseModel, ValidationError
from pydantic_ai import (
    ModelRetry,
    NativeOutput,
    PromptedOutput,
    RunContext,
    Tool,
    ToolOutput,
    capture_run_messages,
)
from pydantic_ai.capabilities import (
    CompactionThreshold,
    Hooks,
    PrepareTools,
    RawToolArgs,
    ValidatedToolArgs,
    WrapToolExecuteHandler,
)
from pydantic_ai.exceptions import (
    ModelAPIError,
    UnexpectedModelBehavior,
    UsageLimitExceeded,
)
from pydantic_ai.messages import (
    CachePoint,
    CompactionPart,
    ModelMessage,
    ModelRequest,
    ModelRequestPart,
    ModelResponse,
    ModelResponsePart,
    RetryFeedbackPart,
    SystemPromptPart,
    TextPart,
    ThinkingPart,
    ToolCallPart,
    ToolReturn,
    ToolReturnPart,
    UserContent,
    UserPromptPart,
)
from pydantic_ai.tools import ToolDefinition
from pydantic_ai.usage import UsageLimits
from pydantic_ai_harness.compaction import ClearToolResults, SummarizingCompaction, TieredCompaction
from typer._click.exceptions import UsageError

from devops_cli.ai.agents.step_traces import StepTraces
from devops_cli.ai.client.factory import build_agent
from devops_cli.ai.client.models import AIClientError
from devops_cli.ai.client.structured import StructuredReply
from devops_cli.ai.context_budget import count_tokens
from devops_cli.ai.models.gateway import CutReplyRetry
from devops_cli.ai.web_search import web_search
from devops_cli.config.commands import BIN_GIT
from devops_cli.config.constants import (
    CONST_ROADMAP_INVESTIGATION_COMPACT_FRACTION,
    CONST_ROADMAP_INVESTIGATION_COMPACT_TARGET_FRACTION,
    CONST_ROADMAP_INVESTIGATION_MAX_BLOB_BYTES,
    CONST_ROADMAP_INVESTIGATION_REPLY_WINDOW_SHARE,
    CONST_ROADMAP_REFINE_INVESTIGATION_MAX_REQUESTS,
    CONST_ROADMAP_REFINE_INVESTIGATION_MAX_TOOL_CALLS,
    CONST_ROADMAP_REFINE_INVESTIGATION_RETRIES,
    CONST_ROADMAP_REFINE_INVESTIGATION_TURN_CALLS,
    CONST_ROADMAP_REFINE_MAX_SEARCH_QUERIES,
    CONST_ROADMAP_REFINE_SEARCH_RESULTS_PER_QUERY,
    CONST_ROADMAP_REFINE_TOOL_MAX_CHARS,
    CONST_ROADMAP_REFINE_TOOL_MAX_LINES,
)
from devops_cli.config.settings import load_settings
from devops_cli.core.process import run_subprocess
from devops_cli.exceptions.ai import SearchFailed, SearchQueryRefused
from devops_cli.lang import MESSAGES
from devops_cli.roadmap.agent_run import (
    CAP_CHARS,
    CAP_LINES,
    SEARCH_LINE_CHARS,
    RunLimit,
    RunTrace,
    StopCause,
    StopReason,
    ToolErrorClass,
    bounded_text,
    completed_messages,
    cut_answer,
    cut_with_cap,
    drain_events,
    empty_answer,
    error_answer,
    model_call_error,
    run_error_message,
    stop_cause,
)
from devops_cli.roadmap.ask_tools import ResearchAsk, ResearchToolset, research_ask
from devops_cli.roadmap.page_fetch import TOOLSET_REFINE, PageFetch
from devops_cli.roadmap.tool_metrics import end_run, start_run
from devops_cli.telemetry.usage_errors import usage_error_sequence

logger = logging.getLogger(__name__)

# The exit code `_git` gives a command that ran out of time, as timeout(1) does.
GIT_TIMED_OUT = 124
_GIT_TIMEOUT_SECONDS = 15
# The answer of a call whose git command ran out of time.
TIMED_OUT_ANSWER = "The command ran out of time. Try a smaller path or a less common text."
# `git grep` stops at this many matches in one file, one more than a tool answer keeps, so `cut`
# still says that lines are left out. A file of millions of matching lines costs no more than this.
GREP_MATCHES_PER_FILE = CONST_ROADMAP_REFINE_TOOL_MAX_LINES + 1
# The window of a task when no setting names one.
_DEFAULT_WINDOW = 8192


def task_window(task: str) -> int:
    """The context window of the task `task` in tokens, or a default when no setting names it. A
    run of the model passes it to `investigate`, so the window ends its tools before the counts of
    calls and requests do (#3206)."""
    return load_settings().ai.for_task(task).context_window or _DEFAULT_WINDOW


_SEARCH_DOC_SUFFIXES: Final[frozenset[str]] = frozenset({".md", ".rst", ".txt"})
_ARCHIVE_EXCLUDE_PATHSPEC: Final[str] = ":(exclude)openspec/changes/archive"


def repository_path(text: str) -> str | None:
    """`text` as a path inside the repository, "" for its top, or None for a path outside it."""
    path = PurePosixPath(text.strip() or ".")
    if path.is_absolute() or ".." in path.parts:
        return None
    return "" if str(path) == "." else str(path)


def _search_pathspecs(path: str) -> tuple[str, ...] | None:
    """Validated git pathspecs for `search_code`, or None if `path` leaves the repository."""
    raw = path.strip()
    if not raw:
        return (_ARCHIVE_EXCLUDE_PATHSPEC,)
    has_glob = raw.startswith(":(glob)")
    inner = raw.removeprefix(":(glob)") if has_glob else raw
    if inner.startswith(":("):
        return None
    clean = repository_path(inner)
    if clean is None:
        return None
    if not clean:
        return (_ARCHIVE_EXCLUDE_PATHSPEC,)
    if has_glob or "**" in clean:
        return (f":(glob){clean}",)
    return (clean,)


def _match_relpath(line: str) -> str:
    """Repository path prefix of a formatted `path:line:content` match line."""
    relpath, _, _ = line.partition(":")
    return relpath


def _cut_search_line(line: str) -> str:
    """Trim one formatted match line to `SEARCH_LINE_CHARS` characters."""
    if len(line) <= SEARCH_LINE_CHARS:
        return line
    return f"{line[: SEARCH_LINE_CHARS - 3]}..."


def _order_and_cut_matches(lines: list[str]) -> list[str]:
    """Order code matches before `.md`/`.rst`/`.txt` documents and cut each line to 200 chars."""
    code: list[str] = []
    docs: list[str] = []
    for line in lines:
        bucket = (
            docs
            if PurePosixPath(_match_relpath(line)).suffix.lower() in _SEARCH_DOC_SUFFIXES
            else code
        )
        bucket.append(_cut_search_line(line))
    return [*code, *docs]


def _top_directory(relpath: str) -> str | None:
    """First directory component of `relpath`, or None for files at the repository root."""
    if "/" not in relpath:
        return None
    return relpath.split("/", 1)[0]


def _pack_left_out(pairs: list[tuple[str, int]]) -> str:
    """Format `left out: dir n, ...` without exceeding `SEARCH_LINE_CHARS`."""
    prefix = "left out: "
    parts: list[str] = []
    used = len(prefix)
    for name, count in pairs:
        token = f"{name} {count}"
        added = len(token) + (2 if parts else 0)
        if used + added > SEARCH_LINE_CHARS:
            break
        parts.append(token)
        used += added
    return f"{prefix}{', '.join(parts)}" if parts else ""


def _left_out_summary(kept_lines: list[str], count_stdout: bytes, sha: str) -> str | None:
    """Compute exact per-top-directory left-out counts from `git grep --count` output."""
    totals: dict[str, int] = {}
    for entry in count_stdout.decode("utf-8", errors="replace").splitlines():
        relpath, _, count_text = entry.removeprefix(f"{sha}:").rpartition(":")
        top = _top_directory(relpath)
        if top is not None and count_text.isdigit():
            totals[top] = totals.get(top, 0) + int(count_text)
    kept: dict[str, int] = {}
    for line in kept_lines:
        top = _top_directory(_match_relpath(line))
        if top is not None:
            kept[top] = kept.get(top, 0) + 1
    pairs = [
        (name, total - kept.get(name, 0))
        for name, total in totals.items()
        if total - kept.get(name, 0) > 0
    ]
    if not pairs:
        return None
    pairs.sort(key=lambda item: (-item[1], item[0]))
    return _pack_left_out(pairs) or None


def cut(lines: list[str], *, max_chars: int = CONST_ROADMAP_REFINE_TOOL_MAX_CHARS) -> str:
    """The text of `cut_with_cap` for the callers that need no cap name (#3241)."""
    return cut_with_cap(lines, max_chars=max_chars)[0]


@dataclass(frozen=True)
class SearchAnswer:
    """The answer of one web search: the `text` a tool returns, and whether a provider `answered`.
    A refused query and a search that no provider answered are not answered. A search that a
    provider answered with no result is answered (#4044)."""

    text: str
    answered: bool


def cited_web_search(query: str, allowed_urls: set[str], *, results: int) -> SearchAnswer:
    """One web search of `results` results, as the text a tool answers: each result's
    title, URL and snippet. Each URL joins `allowed_urls`, the URLs a source may cite. A refused
    query and a search that no provider answered are answered as text, so they cannot stop the
    run (#2398, #3925). The result says whether a provider answered (#4044)."""
    try:
        found = web_search(query, limit=results)
    except SearchQueryRefused as exc:
        return SearchAnswer(str(exc), answered=False)
    except SearchFailed:
        return SearchAnswer("The search failed: no provider answered.", answered=False)
    lines: list[str] = []
    for hit in found:
        allowed_urls.add(hit.url)
        lines.append(f"{hit.title}\n{hit.url}\n{hit.snippet}")
    return SearchAnswer(cut("\n\n".join(lines).splitlines()) or "No result.", answered=True)


class ToolSet(Protocol):
    """The tools of one agent run: refine's `InvestigationTools`, or another job's."""

    def tools(self) -> list[Tool[None]]:
        """The pydantic-ai tools the model may call."""


@dataclass(frozen=True)
class InvestigationStopped:
    """An investigation that ended with no proposal: it spent its budget (`UsageLimitExceeded`),
    or the model broke the run's rules past its retries (`UnexpectedModelBehavior` or a subclass).
    `reason` is the class of pydantic-ai's error, and `message` the first line of its message,
    masked and cut (#2562). Refine keeps the first proposal (#2398).

    `schema_broken` is true when the model broke the run's rules with the output tool: its last
    reply held no call to a function tool, so it never gave a valid reply (#3037).

    `output_limit` is true when the output token limit cut the last reply (finish reason
    `length`). That reply holds no part, so it is no broken schema: `schema_broken` is then
    false (#4220).

    `invalid_arguments` is true when a tool call of the last reply held arguments that are not
    JSON, as when a gateway joins the arguments of several calls into one text. The reply broke no
    schema: `schema_broken` is then false (#4228).

    `cause` is the typed cause of the stop (#3717), which names the tool, the retry limit or the
    limit that ended the run, and the text of the reply that stopped it. `output_limit` and
    `invalid_arguments` are true for the reasons `output_limit` and `invalid_arguments` of the
    cause. `tool_name`, `registered_tools`, `output_mode`, `part_kinds`, and `stop_reason` carry
    diagnostic details of the run stop (#5991)."""

    reason: str
    message: str
    cause: StopCause
    schema_broken: bool = False
    output_limit: bool = False
    invalid_arguments: bool = False
    tool_name: str = ""
    registered_tools: tuple[str, ...] = ()
    output_mode: str = ""
    part_kinds: tuple[str, ...] = ()
    stop_reason: str = ""


@dataclass
class InvestigationTools(ResearchToolset):
    """The read-only tools of one investigation, on commit `sha` of the checkout at `source`.

    A tool answers each failure as text, so no argument the model sends can stop the run: a
    path outside the repository, a binary file, output that is not UTF-8, or a command that runs
    out of time. A failure is an `error_answer` and a call that finds nothing is an
    `empty_answer`, so the run can count each. `search_web` is a tool only when `web` is
    set, and it runs at most `max_searches` searches, which
    `CONST_ROADMAP_REFINE_MAX_SEARCH_QUERIES` bounds by default (#12081). `fetch_page` is a
    tool only when `pages` is set (#3890): it reads a page that a search of the run returned or that
    the item text names, which `pages` holds.
    """

    source: Path
    sha: str
    web: bool = False
    allowed_urls: set[str] = field(default_factory=set)
    searches: int = 0
    searched: list[str] = field(default_factory=list)
    pages: PageFetch | None = None
    research: ResearchAsk | None = None
    max_searches: int = CONST_ROADMAP_REFINE_MAX_SEARCH_QUERIES

    def __post_init__(self) -> None:
        if self.research is None and self.pages is not None:
            self.research = research_ask(self.pages, TOOLSET_REFINE)

    def _git(self, *args: str) -> tuple[int, bytes]:
        """The exit code and the output of one git command; `GIT_TIMED_OUT` when it ran out of time.
        An argument that holds a NUL byte, which no git argument can hold, runs nothing."""
        if any("\0" in arg for arg in args):
            return 1, b""
        try:
            proc = run_subprocess(
                [BIN_GIT, "-C", str(self.source), *args],
                env={"GIT_TERMINAL_PROMPT": "0"},
                text=False,
                timeout=_GIT_TIMEOUT_SECONDS,
                quiet=True,
            )
        except subprocess.TimeoutExpired:
            return GIT_TIMED_OUT, b""
        return proc.returncode, cast(bytes | None, proc.stdout) or b""

    def search_code(self, text: str, path: str = "") -> ToolReturn:
        """Search the files of the repository for a text, in any case.
        Each match is one line, as `path:line:content` (cut to 200 characters), with code lines
        ordered before documents. By default `openspec/changes/archive/` is left out because it
        holds past plans and not the current state; set `path` to search it for history facts or
        search one folder. A cut answer ends with `left out` counts by folder.

        Args:
            text: The text to find. It is a plain text, not a regular expression.
            path: Optional repository directory or glob pathspec, such as `src` or
                `openspec/changes/archive`. Leave empty to exclude `openspec/changes/archive`.
        """
        if "\x00" in path:
            return error_answer(f"The path {path} is outside the repository.")
        pathspecs = _search_pathspecs(path)
        if pathspecs is None:
            return error_answer(f"The path {path} is outside the repository.")
        suffix = f" path={path.strip()!r}" if path.strip() else ""
        self.searched.append(f"search_code {text!r}{suffix}")
        if "\x00" in text:
            return empty_answer("No match.")
        code, out = self._git(
            "grep",
            "-n",
            "-I",
            "-F",
            "-i",
            f"--max-count={GREP_MATCHES_PER_FILE}",
            "-e",
            text,
            self.sha,
            "--",
            *pathspecs,
        )
        if code == GIT_TIMED_OUT:
            return error_answer("The search ran out of time. Search for a less common text.")
        decoded = out.decode("utf-8", errors="replace").splitlines()
        raw_lines = [line.removeprefix(f"{self.sha}:") for line in decoded]
        if code != 0 or not raw_lines:
            return empty_answer("No match.")
        lines = _order_and_cut_matches(raw_lines)
        answer, cap = cut_with_cap(lines)
        if cap is None:
            return cut_answer(answer, cap)
        count_code, count_out = self._git(
            "grep", "-I", "-F", "-i", "--count", "-e", text, self.sha, "--", *pathspecs
        )
        if count_code == 0:
            summary = _left_out_summary(answer.splitlines()[:-1], count_out, self.sha)
            if summary:
                answer = f"{answer}\n{summary}"
        return cut_answer(answer, cap)

    def list_files(self, directory: str = "") -> ToolReturn:
        """List the files and directories in one directory of the repository.

        Args:
            directory: The repository path of the directory. An empty text is the top.

        A directory that the commit does not hold gives an empty answer: a path that a plan
        proposes to create is a normal case.
        """
        self.searched.append(f"list_files {directory!r}")
        path = repository_path(directory)
        if path is None:
            return error_answer(f"The path {directory} is outside the repository.")
        code, out = self._git("ls-tree", "--name-only", self.sha, *([f"{path}/"] if path else []))
        if code == GIT_TIMED_OUT:
            return error_answer(TIMED_OUT_ANSWER)
        names = out.decode("utf-8", errors="replace").splitlines()
        if not names:
            return empty_answer(f"The commit holds no directory {path}.")
        answer, cap = cut_with_cap(names)
        return cut_answer(answer, cap)

    def _text_blob(self, clean: str) -> str | ToolReturn:
        """The text of the file `clean` at the commit, or the answer of a tool: `empty_answer` for a
        file that is missing at the commit (a path of the plan may not exist yet, #10635), and
        `error_answer` for a file that is binary or larger than `CONST_ROADMAP_INVESTIGATION_MAX_BLOB_BYTES`, or
        for a git command that ran out of time. The size is read first, so a huge file is never
        held in memory."""
        size_code, size = self._git("cat-file", "-s", f"{self.sha}:{clean}")
        if size_code == GIT_TIMED_OUT:
            return error_answer(TIMED_OUT_ANSWER)
        if size_code != 0:
            return empty_answer(f"The commit holds no file {clean}.")
        if int(size.strip() or 0) > CONST_ROADMAP_INVESTIGATION_MAX_BLOB_BYTES:
            return error_answer(f"The file {clean} is too large to read.")
        code, out = self._git("show", f"{self.sha}:{clean}")
        if code == GIT_TIMED_OUT:
            return error_answer(TIMED_OUT_ANSWER)
        if code != 0:
            return empty_answer(f"The commit holds no file {clean}.")
        if b"\0" in out:
            return error_answer(f"The file {clean} is binary.")
        return out.decode("utf-8", errors="replace")

    def read_file(self, path: str, start_line: int = 1, end_line: int = 0) -> ToolReturn:
        """Read a file of the repository. Each line starts with its number.

        Args:
            path: The repository path of the file, such as `src/app.py`.
            start_line: The first line to read.
            end_line: The last line to read. 0 reads to the end, or to the line limit.

        A file that the commit does not hold gives an empty answer: a path that a plan proposes to
        create is a normal case.
        """
        self.searched.append(f"read_file {path!r}")
        clean = repository_path(path)
        if not clean:
            return error_answer(f"The path {path} is outside the repository.")
        blob = self._text_blob(clean)
        if isinstance(blob, ToolReturn):
            return blob
        first = max(1, start_line)
        # One line past the limit lets `cut` say that lines are left out.
        stop = first - 1 + CONST_ROADMAP_REFINE_TOOL_MAX_LINES + 1
        if end_line >= first:
            stop = min(end_line, stop)
        text = io.StringIO(blob, newline="\n")
        lines = (line.rstrip("\n").removesuffix("\r") for line in text)
        numbered = [
            f"{number}: {line}"
            for number, line in enumerate(itertools.islice(lines, first - 1, stop), start=first)
        ]
        if not numbered:
            return empty_answer(f"The file {clean} has no lines from line {first}.")
        answer, cap = cut_with_cap(numbered)
        return cut_answer(answer, cap)

    def search_web(self, query: str) -> str | ToolReturn:
        """Search the web. Cite a result by its URL.

        Args:
            query: A short search query.
        """
        self.searched.append(f"search_web {query!r}")
        if not self.web:
            return "Web search is off."
        if self.searches >= self.max_searches:
            return "The search limit for this item is reached."
        self.searches += 1
        answer = cited_web_search(
            query,
            self.allowed_urls,
            results=CONST_ROADMAP_REFINE_SEARCH_RESULTS_PER_QUERY,
        )
        if self.pages is not None:
            self.pages.offer(self.allowed_urls)
        return answer.text

    def fetch_page(self, url: str) -> ToolReturn:
        """Read the text of a web page. Use a URL that `search_web` returned, or that the issue
        names. Cite the source URL and the fetch date that the answer gives.

        Args:
            url: The https URL of the page.
        """
        self.searched.append(f"fetch_page {url!r}")
        if self.pages is None:
            return error_answer("Page fetch is off.")
        answer = self.pages.fetch(url)
        self.allowed_urls |= self.pages.fetched
        return answer

    def tools(self) -> list[Tool[None]]:
        """The tools of the run: the git tools, the web search when the round allows it, and the
        page fetch when the round gives it."""
        methods: list[Callable[..., str | ToolReturn]] = [
            self.search_code,
            self.list_files,
            self.read_file,
        ]
        if self.web:
            methods.append(self.search_web)
        if self.pages is not None:
            methods.append(self.fetch_page)
        if self.research is not None:
            methods.append(self.research_lookup)
            methods.append(self.research_grep)
        return [Tool(method, takes_ctx=False) for method in methods]


def tool_stop(window: int) -> int:
    """The tokens of the messages at which a run of `window` offers no more tools: the window less
    its share for the reply (`CONST_ROADMAP_INVESTIGATION_REPLY_WINDOW_SHARE`)."""
    return window - window // CONST_ROADMAP_INVESTIGATION_REPLY_WINDOW_SHARE


def compaction(model: Any, window: int) -> list[Any]:
    """The capabilities that compact the history of a run of `window` tokens (#10678): at 60% of
    the window, `TieredCompaction` clears the old tool results and writes a summary with `model`
    only while the history stays over its target. The share is below the share of `tool_stop`, so
    the run keeps its tools."""
    return [
        CompactionThreshold(
            fraction=CONST_ROADMAP_INVESTIGATION_COMPACT_FRACTION, context_window=window
        ),
        TieredCompaction(
            tiers=[ClearToolResults(keep_pairs=1), SummarizingCompaction(model=model)],
            target_fraction=CONST_ROADMAP_INVESTIGATION_COMPACT_TARGET_FRACTION,
            context_window=window,
        ),
    ]


def _limit_reached(ctx: RunContext[None], window: int | None) -> RunLimit | None:
    """The limit that takes the tools from this request, or None while the run has budget for one
    more turn of calls and an answer after it, and its messages and a share of the `window` for
    the reply (`CONST_ROADMAP_INVESTIGATION_REPLY_WINDOW_SHARE`) still fit it. Without a window
    the messages are no limit. The check of the window comes last because it measures the
    messages (#3037, #3240)."""
    limits = ctx.usage_limits or UsageLimits()
    if (limits.tool_calls_limit or 0) - ctx.usage.tool_calls < (
        CONST_ROADMAP_REFINE_INVESTIGATION_TURN_CALLS
    ):
        return RunLimit.CALLS
    if (limits.request_limit or 0) - ctx.usage.requests <= 1:
        return RunLimit.REQUESTS
    if window is not None and tokens_of(ctx.messages) >= tool_stop(window):
        return RunLimit.WINDOW
    return None


def _offering(
    window: int | None, offered: list[tuple[str, ...]], limits_hit: list[RunLimit]
) -> Callable[[RunContext[None], list[ToolDefinition]], list[ToolDefinition]]:
    """The hook of a run: it offers the function tools while no limit is reached, and none after
    that, so the model's next reply calls the output tool. It adds the names of the tools that it
    offers to `offered`, one entry for each model request (#3477), and the first limit that it
    reaches to `limits_hit` (#3240)."""

    def hook(ctx: RunContext[None], tool_defs: list[ToolDefinition]) -> list[ToolDefinition]:
        limit = _limit_reached(ctx, window) if tool_defs else None
        if limit is not None and not limits_hit:
            limits_hit.append(limit)
        tools = [] if limit is not None else tool_defs
        offered.append(tuple(tool.name for tool in tools))
        return tools

    return hook


def tokens_of(messages: Sequence[ModelMessage]) -> int:
    """The tokens that the next request of a run holds. A provider reports the input of each reply,
    and that input holds every message up to the reply, so the estimate is the input and the
    output of the last reply that reports an input, and the text that came after it. With no such
    reply the estimate is the text of every message. The text is what the model reads, and not
    the JSON form of the messages (#4221). In a compacted run (#10678) the estimate is at most the
    text of every message, since the reported input of the reply before a compaction still counts
    the messages that it removed."""
    for index in range(len(messages) - 1, -1, -1):
        message = messages[index]
        if isinstance(message, ModelResponse) and message.usage.input_tokens:
            reported = (
                message.usage.input_tokens
                + message.usage.output_tokens
                + _text_tokens(messages[index + 1 :], instructions=False)
            )
            if _is_compacted(messages):
                return min(reported, _text_tokens(messages, instructions=True))
            return reported
    return _text_tokens(messages, instructions=True)


def _is_compacted(messages: Sequence[ModelMessage]) -> bool:
    """Whether a compaction capability changed the history of a run: it leaves a `CompactionPart`."""
    return any(isinstance(part, CompactionPart) for message in messages for part in message.parts)


def _text_tokens(messages: Sequence[ModelMessage], *, instructions: bool) -> int:
    """The tokens of the text that the model reads in `messages`. When `instructions` is true, the
    instructions of the last request that has them count once, since every request of a run
    sends them again."""
    texts = [_part_text(part) for message in messages for part in message.parts]
    if instructions:
        texts += [
            message.instructions
            for message in reversed(messages)
            if isinstance(message, ModelRequest) and message.instructions
        ][:1]
    return int(count_tokens("\n".join(texts)))


def _part_text(part: ModelRequestPart | ModelResponsePart) -> str:
    """The text of a part of a message, or an empty string for a part that holds none."""
    match part:
        case SystemPromptPart() | TextPart() | ThinkingPart():
            return part.content
        case UserPromptPart():
            content = part.content
            if isinstance(content, str):
                return content
            return "\n".join(str(item) for item in content if not isinstance(item, CachePoint))
        case ToolReturnPart(outcome="retried"):
            return part.model_response_str()
        case ToolReturnPart():
            return str(part.content)
        case ToolCallPart():
            return part.args_as_json_str()
        case RetryFeedbackPart():
            return part.model_response()
        case _:
            return ""


def _retry_once[T: BaseModel](agent: Any, output_check: Callable[[T], str | None]) -> None:
    """Make `agent` send the message of `output_check` back to the model once, for the first
    whole reply that the check does not accept."""
    retried = False

    def validate(ctx: RunContext[None], output: T) -> T:
        nonlocal retried
        if ctx.partial_output or retried:
            return output
        message = output_check(output)
        if message is None:
            return output
        retried = True
        raise ModelRetry(message)

    agent.output_validator(validate)


def _broke_the_output_rules(messages: Sequence[ModelMessage], tools: Collection[str]) -> bool:
    """Whether the last reply of the run held no call to a function tool of `tools`: a reply that
    breaks the schema of the output, as against a tool that ran out of retries."""
    replies = [message for message in messages if isinstance(message, ModelResponse)]
    calls = (
        [part for part in replies[-1].parts if isinstance(part, ToolCallPart)] if replies else []
    )
    return not any(call.tool_name in tools for call in calls)


def _toolset_names(toolsets: Sequence[Any] | None) -> set[str]:
    """The names of tools exposed by `toolsets`."""
    if not toolsets:
        return set()
    names: set[str] = set()
    for ts in toolsets:
        names.update(getattr(ts, "tool_names", ()))
    return names


_TOOL_NAME_IN_ERROR: Final[re.Pattern[str]] = re.compile(r"^Tool '([^']+)' exceeded max retries")
_TOOL_CALL_WRAP_UP_PROMPT: Final[str] = (
    "The tool call budget is spent. Do not call any tool. Return the final answer now."
)


def _is_tool_calls_limit(stopped: UsageLimitExceeded) -> bool:
    """Whether `stopped` is a direct `tool_calls_limit` overshoot (not a spend cap or other limit)."""
    if type(stopped) is not UsageLimitExceeded:
        return False
    text = getattr(stopped, "message", "") or str(stopped)
    return "tool_calls_limit" in text


def _trim_aborted_turn(messages: Sequence[ModelMessage]) -> list[ModelMessage]:
    """Drop the unexecuted tool-call reply and its interrupted request from `messages`."""
    trimmed = list(messages)
    if (
        trimmed
        and isinstance(trimmed[-1], ModelRequest)
        and getattr(trimmed[-1], "state", None) == "interrupted"
    ):
        trimmed.pop()
    if trimmed and isinstance(trimmed[-1], ModelResponse):
        trimmed.pop()
    return trimmed


def _finish_trace(
    active_trace: RunTrace | None,
    recorded_messages: Sequence[ModelMessage],
    *,
    all_tools: Collection[str],
    offered: Sequence[tuple[str, ...]],
    limits_hit: Sequence[RunLimit],
    emit_metrics: bool,
    row: str | None,
    toolset: str | None,
    finished: bool,
) -> None:
    """Absorb messages into `active_trace` and emit tool metrics when enabled."""
    if active_trace is None:
        return
    recorded = completed_messages(recorded_messages, finished=finished)
    active_trace.absorb(
        recorded,
        tools=all_tools,
        offered=offered,
        limit=limits_hit[0] if limits_hit else None,
    )
    if emit_metrics and row is not None:
        end_run(active_trace, row=row, toolset=toolset or row, finished=finished)


def _call_index_of(messages: Sequence[ModelMessage], include_call_index: bool) -> int | None:
    """Return the 1-based model call index of a failed request when `include_call_index` is set."""
    if not include_call_index:
        return None
    clean = completed_messages(messages, finished=False)
    return sum(isinstance(msg, ModelResponse) for msg in clean) + 1


def _try_tool_less_wrap_up[T: StructuredReply](
    agent: Any,
    stopped: UsageLimitExceeded | UnexpectedModelBehavior,
    messages: Sequence[ModelMessage],
    *,
    limits: UsageLimits,
    prior_responses: int,
    offered: list[tuple[str, ...]],
    limits_hit: list[RunLimit],
    include_call_index: bool,
) -> tuple[
    T | None,
    UsageLimitExceeded | UnexpectedModelBehavior | None,
    list[ModelMessage] | None,
    AIClientError | None,
]:
    """Give the model one tool-less wrap-up turn after a parallel `tool_calls_limit` overshoot.

    Returns `(output, replacement_stop, recorded_messages, api_error)`. When all four are None, the
    caller keeps the original `stopped` outcome and `messages`.
    """
    if not (isinstance(stopped, UsageLimitExceeded) and _is_tool_calls_limit(stopped)):
        return None, None, None, None
    wrap_limits = _wrap_up_limits(limits, messages, prior_responses)
    trimmed = _trim_aborted_turn(messages) if wrap_limits is not None else []
    if wrap_limits is None or not trimmed:
        return None, None, None, None
    if not limits_hit:
        limits_hit.append(RunLimit.CALLS)
    offered_before_wrap = len(offered)
    with capture_run_messages() as wrap_messages:
        try:
            wrap_result = agent.run_sync(
                _TOOL_CALL_WRAP_UP_PROMPT,
                message_history=trimmed,
                usage_limits=wrap_limits,
                event_stream_handler=drain_events,
            )
        except (UsageLimitExceeded, UnexpectedModelBehavior) as wrap_stopped:
            if isinstance(wrap_stopped, UsageLimitExceeded) and not _is_tool_calls_limit(
                wrap_stopped
            ):
                return None, wrap_stopped, list(wrap_messages), None
            del offered[offered_before_wrap:]
            return None, None, None, None
        except ModelAPIError as exc:
            recorded = list(wrap_messages)
            return (
                None,
                None,
                recorded,
                model_call_error(
                    exc,
                    "The investigation's",
                    call_index=_call_index_of(recorded, include_call_index),
                ),
            )
        return cast(T, wrap_result.output), None, list(wrap_messages), None


def _remaining_limit(limit: int | None, used: int) -> int | None:
    """Return remaining positive budget for `limit`, `None` when unset, or `0` when exhausted."""
    if limit is None:
        return None
    return max(0, limit - used)


def _wrap_up_limits(
    limits: UsageLimits,
    messages: Sequence[ModelMessage],
    prior_responses: int,
) -> UsageLimits | None:
    """Remaining budget for one final tool-less wrap-up turn, or None when any limit is spent."""
    if not limits.tool_calls_limit:
        return None
    run_responses = [m for m in messages if isinstance(m, ModelResponse)][prior_responses:]
    req = _remaining_limit(limits.request_limit, len(run_responses))
    inp = _remaining_limit(
        limits.input_tokens_limit, sum(m.usage.input_tokens for m in run_responses)
    )
    out = _remaining_limit(
        limits.output_tokens_limit, sum(m.usage.output_tokens for m in run_responses)
    )
    tot = _remaining_limit(
        limits.total_tokens_limit, sum(m.usage.total_tokens for m in run_responses)
    )
    if 0 in (req, inp, out, tot):
        return None
    return UsageLimits(
        request_limit=req,
        tool_calls_limit=0,
        input_tokens_limit=inp,
        output_tokens_limit=out,
        total_tokens_limit=tot,
    )


def _output_mode(agent: Any, output_type: Any) -> str:
    """Return the structured-output mode name for stop diagnostics (#5991)."""
    if isinstance(output_type, (NativeOutput, PromptedOutput, ToolOutput)):
        return type(output_type).__name__
    mode = getattr(getattr(agent, "_output_schema", None), "mode", None)
    return str(mode) if mode else type(output_type).__name__


def _last_part_kinds(messages: Sequence[ModelMessage]) -> tuple[str, ...]:
    """Return the `part_kind` of each part in the last model response (#5991)."""
    last = next((m for m in reversed(messages) if isinstance(m, ModelResponse)), None)
    return tuple(part.part_kind for part in last.parts) if last is not None else ()


def _retried_tool_name(stopped: Exception, cause: StopCause) -> str:
    """Return the masked failed tool name when a tool error or retry stop named one (#5991)."""
    if (
        cause.reason
        in (
            StopReason.REFUSED_TOOL_CALL,
            StopReason.TOOL_RETRIES_EXHAUSTED,
            StopReason.INVALID_ARGUMENTS,
        )
        and cause.detail
    ):
        return bounded_text(cause.detail)
    msg = getattr(stopped, "message", "") or ""
    match = _TOOL_NAME_IN_ERROR.match(msg)
    return bounded_text(match.group(1)) if match else ""


def _stopped_outcome(
    stopped: UsageLimitExceeded | UnexpectedModelBehavior,
    messages: Sequence[ModelMessage],
    tool_names: Collection[str],
    limits_hit: list[RunLimit],
    *,
    offered: Sequence[tuple[str, ...]],
    tool_retries: int,
    output_retries: int,
    output_mode: str = "",
    trace: RunTrace | None = None,
) -> InvestigationStopped:
    """The result when an investigation ends early from a usage limit or model behavior. It names
    the cause of the stop (#3717) from the tools that the requests of the run `offered`, and
    records it on `trace` when the caller keeps one."""
    if isinstance(stopped, UsageLimitExceeded) and not limits_hit:
        limits_hit.append(RunLimit.CALLS)
    cause = stop_cause(
        stopped,
        messages,
        offered={name for names in offered for name in names},
        tool_retries=tool_retries,
        output_retries=output_retries,
        limits_hit=limits_hit,
    )
    output_limit = cause.reason is StopReason.OUTPUT_LIMIT
    invalid_arguments = cause.reason is StopReason.INVALID_ARGUMENTS
    schema_broken = (
        isinstance(stopped, UnexpectedModelBehavior)
        and not output_limit
        and not invalid_arguments
        and _broke_the_output_rules(messages, tool_names)
    )
    if trace is not None:
        trace.stop_reason = cause.reason
        trace.stop_detail = cause.detail
    registered = tuple(sorted(tool_names))
    failed_tool = _retried_tool_name(stopped, cause)
    part_kinds = _last_part_kinds(messages)
    short_message = run_error_message(stopped)
    base_reason = MESSAGES.roadmap.run_stop_reason.format(
        error=type(stopped).__name__, message=short_message
    )
    diagnostics: list[str] = []
    if failed_tool:
        diagnostics.append(f"tool={failed_tool}")
    if failed_tool or part_kinds:
        if registered:
            diagnostics.append(f"registered=[{', '.join(registered)}]")
        if output_mode:
            diagnostics.append(f"output_mode={output_mode}")
    if part_kinds:
        diagnostics.append(f"parts=[{', '.join(part_kinds)}]")
    full_reason = f"{base_reason} ({'; '.join(diagnostics)})" if diagnostics else base_reason
    return InvestigationStopped(
        type(stopped).__name__,
        short_message,
        cause,
        schema_broken=schema_broken,
        output_limit=output_limit,
        invalid_arguments=invalid_arguments,
        tool_name=failed_tool,
        registered_tools=registered,
        output_mode=output_mode,
        part_kinds=part_kinds,
        stop_reason=full_reason,
    )


def _tool_error_hooks(trace: RunTrace | None) -> Hooks[None]:
    """Classify validation and CLI usage errors in the tool wrapper (#5179)."""

    async def on_validate_error(
        _ctx: RunContext[Any],
        /,
        *,
        call: ToolCallPart,
        tool_def: ToolDefinition,
        args: RawToolArgs,
        error: ValidationError | ModelRetry,
    ) -> ValidatedToolArgs:
        if trace is not None:
            trace.record_error_class(call.tool_call_id, ToolErrorClass.INVALID_ARGS)
        raise error

    async def on_execute(
        _ctx: RunContext[Any],
        /,
        *,
        call: ToolCallPart,
        tool_def: ToolDefinition,
        args: ValidatedToolArgs,
        handler: WrapToolExecuteHandler,
    ) -> Any:
        usage_before = usage_error_sequence()
        try:
            return await handler(args)
        except UsageError:
            if trace is not None:
                trace.record_error_class(call.tool_call_id, ToolErrorClass.CLI_USAGE)
            raise
        except Exception:
            if usage_error_sequence() != usage_before and trace is not None:
                trace.record_error_class(call.tool_call_id, ToolErrorClass.CLI_USAGE)
            raise
        else:
            if usage_error_sequence() != usage_before and trace is not None:
                trace.record_error_class(call.tool_call_id, ToolErrorClass.CLI_USAGE)

    return Hooks(tool_validate_error=on_validate_error, tool_execute=on_execute)


def investigate[T: StructuredReply](
    model: Any,
    instructions: str,
    request: str | Sequence[UserContent],
    tools: ToolSet,
    output_type: type[T] | NativeOutput[T] | ToolOutput[T] | PromptedOutput[T],
    output_check: Callable[[T], str | None] | None = None,
    *,
    toolsets: Sequence[Any] | None = None,
    limits: UsageLimits | None = None,
    output_retries: int | None = None,
    trace: RunTrace | None = None,
    window: int | None = None,
    row: str | None = None,
    toolset: str | None = None,
    message_history: Sequence[ModelMessage] | None = None,
    include_call_index: bool = False,
    record_metrics: bool | None = None,
    capabilities: Sequence[Any] = (),
    request_type: str = "agent_run",
    stage: str = "analysis",
    name: str,
) -> T | InvestigationStopped:
    """Run one investigation and return its reply, or `InvestigationStopped` when the run ends
    with none.

    `output_check` reads each whole reply and returns a message, or None to accept it. The first
    time it returns a message, the run sends the message back to the model as a retry and the
    model gets one more turn; a later reply passes, and the caller decides on it (#2946).

    `limits` replaces the budget of refine, and must set `request_limit` and `tool_calls_limit`,
    which the hook `_limit_reached` reads. `output_retries` replaces the retries of a reply that
    breaks the schema. `trace` takes what the run did, also when it stops (#3037), the tools
    that each request offered (#3477), and the limit that ended its tools (#3240). `window` is the
    context window of the model in tokens: a request that would leave less than
    `1 / CONST_ROADMAP_INVESTIGATION_REPLY_WINDOW_SHARE` of it for the reply offers no tool.
    When `row` is provided and `trace` is omitted, `investigate` emits
    `devops_cli_roadmap_tool_calls_total` via `start_run` and `end_run` for `(row, toolset)`
    (#5179). `capabilities` adds pydantic-ai capabilities to the run, such as the hook of a
    spend cap that stops the run before a model request (#4808). `request_type` and `stage` are
    the labels of the spend records of the run (#9194). `name` is the name of its agent, so each
    caller keeps a span name of its own, such as `refine_judge` or `refine_investigation` (#9215).

    Raises `AICredentialsError` when the model refuses the key, and `AIClientError` for any
    other failed model call.
    """
    function_tools = tools.tools()
    offered: list[tuple[str, ...]] = []
    limits_hit: list[RunLimit] = []
    output_retries_used = (
        CONST_ROADMAP_REFINE_INVESTIGATION_RETRIES if output_retries is None else output_retries
    )
    active_trace = trace if trace is not None else (RunTrace(row=row) if row is not None else None)
    agent = build_agent(
        model,
        output_type=output_type,
        instructions=instructions,
        tools=function_tools,
        toolsets=toolsets,
        retries={
            "tools": CONST_ROADMAP_REFINE_INVESTIGATION_RETRIES,
            "output": output_retries_used,
        },
        capabilities=[
            StepTraces(),
            PrepareTools(_offering(window, offered, limits_hit)),
            _tool_error_hooks(active_trace),
            CutReplyRetry(),
            *(compaction(model, window) if window is not None else ()),
            *capabilities,
        ],
        request_type=request_type,
        stage=stage,
        name=name,
    )
    if output_check is not None:
        _retry_once(agent, output_check)
    limits = limits or UsageLimits(
        request_limit=CONST_ROADMAP_REFINE_INVESTIGATION_MAX_REQUESTS,
        tool_calls_limit=CONST_ROADMAP_REFINE_INVESTIGATION_MAX_TOOL_CALLS,
    )
    tool_names = {tool.name for tool in function_tools}
    all_tools = tool_names | _toolset_names(toolsets)
    output_mode = _output_mode(agent, output_type)
    emit_metrics = (row is not None and trace is None) if record_metrics is None else record_metrics
    if emit_metrics and row is not None:
        start_run(all_tools, row=row, toolset=toolset or row)
    finished = False
    prior_responses = sum(isinstance(m, ModelResponse) for m in (message_history or ()))
    recorded_messages: list[ModelMessage] = []
    error: AIClientError
    with capture_run_messages() as messages:
        try:
            result = agent.run_sync(
                None if message_history else request,
                message_history=list(message_history) if message_history else None,
                usage_limits=limits,
                event_stream_handler=drain_events,
            )
            finished = True
            recorded_messages = list(messages)
        except (UsageLimitExceeded, UnexpectedModelBehavior) as stopped:
            finished = True
            recorded_messages = list(messages)
            wrap_output, wrap_stop, wrap_msgs, wrap_error = _try_tool_less_wrap_up(
                agent,
                stopped,
                messages,
                limits=limits,
                prior_responses=prior_responses,
                offered=offered,
                limits_hit=limits_hit,
                include_call_index=include_call_index,
            )
            if wrap_msgs is not None:
                recorded_messages = wrap_msgs
            if wrap_output is not None:
                return wrap_output
            if wrap_error is not None:
                finished = False
                error = wrap_error
            else:
                return _stopped_outcome(
                    wrap_stop or stopped,
                    recorded_messages,
                    all_tools,
                    limits_hit,
                    offered=offered,
                    tool_retries=CONST_ROADMAP_REFINE_INVESTIGATION_RETRIES,
                    output_retries=output_retries_used,
                    output_mode=output_mode,
                    trace=active_trace,
                )
        except ModelAPIError as exc:
            # Raised outside this handler, so a logged traceback holds no reply text.
            recorded_messages = list(messages)
            error = model_call_error(
                exc,
                "The investigation's",
                call_index=_call_index_of(recorded_messages, include_call_index),
            )
        else:
            return cast(T, result.output)
        finally:
            _finish_trace(
                active_trace,
                recorded_messages,
                all_tools=tool_names | _toolset_names(toolsets),
                offered=offered,
                limits_hit=limits_hit,
                emit_metrics=emit_metrics,
                row=row,
                toolset=toolset,
                finished=finished,
            )
    raise error


__all__ = [
    "CAP_CHARS",
    "CAP_LINES",
    "InvestigationStopped",
    "InvestigationTools",
    "SearchAnswer",
    "ToolSet",
    "cited_web_search",
    "compaction",
    "cut",
    "cut_with_cap",
    "investigate",
    "repository_path",
    "task_window",
    "tokens_of",
    "tool_stop",
]
