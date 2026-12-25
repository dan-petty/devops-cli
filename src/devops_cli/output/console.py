"""Centralized terminal stream output, styled messaging, and console management."""

from __future__ import annotations

import re
from collections.abc import Callable, Generator, Iterable, Sequence
from contextlib import contextmanager
from functools import partial
from importlib.resources import as_file, files
from typing import TYPE_CHECKING, Any, Literal

from rich.console import Console as _RichConsole
from rich.console import RenderableType as _RichRenderableType
from rich.markdown import Markdown as _RichMarkdown
from rich.panel import Panel as _RichPanel
from rich.progress import (
    BarColumn as _RichBarColumn,
)
from rich.progress import (
    Progress as _RichProgress,
)
from rich.progress import (
    SpinnerColumn as _RichSpinnerColumn,
)
from rich.progress import (
    TaskID as _RichTaskID,
)
from rich.progress import (
    TextColumn as _RichTextColumn,
)
from rich.progress import (
    track as _rich_track,
)
from rich.rule import Rule as _RichRule
from rich.syntax import Syntax as _RichSyntax
from rich.table import Table as _RichTable
from rich.theme import Theme as _RichTheme

from devops_cli.config.constants import CONST_DEFAULT_LINE_NUMBER
from devops_cli.config.defaults import (
    DEFAULT_KEY_STYLE,
    DEFAULT_LOG_LEVEL,
    DEFAULT_PANEL_BORDER_STYLE,
    DEFAULT_PROGRESS_DESC_PROCESSING,
    DEFAULT_PROGRESS_DESC_WORKING,
    DEFAULT_PROGRESS_TOTAL,
    DEFAULT_STREAM_NAME,
    DEFAULT_SYNTAX_LANGUAGE,
    DEFAULT_TABLE_BORDER_STYLE,
    DEFAULT_VALUE_STYLE,
)
from devops_cli.output.markup import escape_text

if TYPE_CHECKING:
    from devops_cli.output.models import (
        MarkdownPayload,
        MessageLevel,
        PanelPayload,
        PrintResult,
        RulePayload,
        SyntaxPayload,
        TablePayload,
    )

# Distinguishes "the caller said nothing about colour" from "the caller asked for none".
# Rich reads `color_system=None` as the second, so the two cannot share a default.
_INHERIT: Any = object()

# Shared Console instance for standard output
_CONSOLE: _RichConsole | None = None
_STDERR_CONSOLE: _RichConsole | None = None
_OUTPUT_THEME: _RichTheme | None = None


def _output_theme() -> _RichTheme:
    """Return the shared Rich theme loaded from `src/devops_cli/design/roles.ini`."""
    global _OUTPUT_THEME
    if _OUTPUT_THEME is None:
        with as_file(files("devops_cli.design").joinpath("roles.ini")) as roles_path:
            _OUTPUT_THEME = _RichTheme.read(str(roles_path))
    return _OUTPUT_THEME


def ensure_output_theme(cons: _RichConsole) -> _RichConsole:
    """Ensure `cons` carries the shared role styles from `roles.ini`, pushing it once if needed."""
    from rich.errors import MissingStyle

    try:
        cons.get_style("sev.critical")
    except MissingStyle:
        cons.push_theme(_output_theme(), inherit=True)
    return cons


def resolve_syntax_theme(theme: str | None) -> str:
    """Return the syntax theme that the caller names, else `output.syntax_theme` of the settings."""
    if theme is not None:
        return theme
    from devops_cli.config.settings import load_settings

    return load_settings().output.syntax_theme


def reset_console() -> None:
    """Clear cached Rich Console singletons and role theme so the next output rebuilds them."""
    global _CONSOLE, _STDERR_CONSOLE, _OUTPUT_THEME
    _CONSOLE = None
    _STDERR_CONSOLE = None
    _OUTPUT_THEME = None


def get_console(
    *,
    file: Any = None,
    color_system: Any = _INHERIT,
    stderr: bool = False,
    force_terminal: bool | None = None,
    **kwargs: Any,
) -> _RichConsole:
    """Return a Console instance dynamically bound to output, stderr, or custom file stream.

    `color_system` defaults to whatever Rich negotiates, which is how `NO_COLOR`, a
    non-TTY destination and `TERM=dumb` take effect. It previously defaulted to `None`,
    and `None` is not "unspecified" to Rich -- it means no colour at all. Any caller that
    passed `file=` or `force_terminal=` therefore lost colour silently, which is the
    opposite of negotiating the terminal's capabilities. Passing `color_system=None`
    explicitly still disables colour, which is what the tests want.
    """
    global _CONSOLE, _STDERR_CONSOLE
    theme = kwargs.pop("theme", None) or _output_theme()
    highlight = bool(kwargs.pop("highlight", False))
    if file is not None or kwargs or force_terminal is not None or color_system is not _INHERIT:
        if color_system is _INHERIT:
            return _RichConsole(
                file=file,
                stderr=stderr,
                force_terminal=force_terminal,
                theme=theme,
                highlight=highlight,
                **kwargs,
            )
        return _RichConsole(
            file=file,
            color_system=color_system,
            stderr=stderr,
            force_terminal=force_terminal,
            theme=theme,
            highlight=highlight,
            **kwargs,
        )
    if stderr:
        if _STDERR_CONSOLE is None:
            _STDERR_CONSOLE = _RichConsole(stderr=True, theme=_output_theme(), highlight=False)
        return _STDERR_CONSOLE
    if _CONSOLE is None:
        _CONSOLE = _RichConsole(theme=_output_theme(), highlight=False)
    return _CONSOLE


def get_stderr_console(
    *,
    file: Any = None,
    color_system: Any = _INHERIT,
    force_terminal: bool | None = None,
    **kwargs: Any,
) -> _RichConsole:
    """Return a Console instance dynamically bound to standard error stream."""
    return get_console(
        file=file, color_system=color_system, stderr=True, force_terminal=force_terminal, **kwargs
    )


def _sanitize_output_text(text: str) -> str:
    """Sanitize and mask any sensitive tokens or secrets before standard stream writing."""
    normalized_text = text if isinstance(text, str) else ("" if text is None else str(text))
    from devops_cli.security.sanitizer import mask_secrets

    return mask_secrets(normalized_text)


def write_stream(
    text: str,
    stream: Literal["stdout", "stderr"] = DEFAULT_STREAM_NAME,
    *,
    flush: bool = True,
) -> None:
    """Write raw text directly to standard output or standard error stream."""
    safe_text = _sanitize_output_text(text)
    cons = get_stderr_console() if stream == "stderr" else get_console()
    cons.print(safe_text, markup=False, highlight=False, emoji=False, end="", soft_wrap=True)
    if flush:
        file_obj = getattr(cons, "file", None)
        if file_obj and hasattr(file_obj, "flush"):
            file_obj.flush()


def write_stdout(text: str, *, flush: bool = True) -> None:
    """Write raw text directly to standard output stream."""
    write_stream(text, stream="stdout", flush=flush)


def write_stderr(text: str, *, flush: bool = True) -> None:
    """Write raw text directly to standard error stream."""
    write_stream(text, stream="stderr", flush=flush)


def print(  # noqa: C901
    content: Any = "",
    *,
    level: MessageLevel = "raw",
    prefix: bool | str | None = None,
    to_stderr: bool = False,
    style: str | None = None,
    title: str | None = None,
    border_style: str | None = None,
    columns: Sequence[Any] | None = None,
    rows: Sequence[Sequence[Any]] | None = None,
    box_style: Any = None,
    language: str | None = None,
    line_numbers: bool | None = None,
    start_line: int = CONST_DEFAULT_LINE_NUMBER,
    theme: str | None = None,
    detail: str = "",
    console: Any = None,
    safe: bool = False,
    **kwargs: Any,
) -> PrintResult:
    """Unified polymorphic console output engine supporting Pydantic payloads, Rich renderables, and styled text."""
    from devops_cli.output.models import (
        KeyValuePayload,
        MarkdownPayload,
        MessagePayload,
        PanelPayload,
        PrintRequest,
        PrintResult,
        RulePayload,
        SyntaxPayload,
        TablePayload,
    )

    # 1. Unpack PrintRequest payload if supplied
    if isinstance(content, PrintRequest):
        level = content.level
        prefix = content.prefix if prefix is None else prefix
        to_stderr = content.stderr or to_stderr
        title = content.title or title
        border_style = content.border_style or border_style
        content = content.content

    # 2. Unpack MessagePayload if supplied
    if isinstance(content, MessagePayload):
        level = content.level
        prefix = content.prefix if prefix is None else prefix
        content = content.message

    effective_stderr = to_stderr or (level == "error")
    active_console = ensure_output_theme(
        console or (get_stderr_console() if effective_stderr else get_console())
    )
    stream_name: Literal["stdout", "stderr"] = "stderr" if effective_stderr else "stdout"

    # 3. Pydantic Renderable Models
    if isinstance(content, (TablePayload, KeyValuePayload)):
        active_console.print(content.render())
        return PrintResult(success=True, level=level, stream=stream_name, rendered_type="table")

    if isinstance(content, PanelPayload):
        active_console.print(content.render())
        return PrintResult(success=True, level=level, stream=stream_name, rendered_type="panel")

    if isinstance(content, MarkdownPayload):
        active_console.print(content.render())
        return PrintResult(success=True, level=level, stream=stream_name, rendered_type="markdown")

    if isinstance(content, SyntaxPayload):
        active_console.print(content.render())
        return PrintResult(success=True, level=level, stream=stream_name, rendered_type="syntax")

    if isinstance(content, RulePayload):
        active_console.print(content.render())
        return PrintResult(success=True, level=level, stream=stream_name, rendered_type="rule")

    if hasattr(content, "render") and not isinstance(
        content, (_RichTable, _RichPanel, _RichMarkdown, _RichSyntax, _RichRule)
    ):
        active_console.print(content.render())
        return PrintResult(
            success=True, level=level, stream=stream_name, rendered_type="renderable"
        )

    # 4. Rich Renderables
    if isinstance(content, (_RichTable, _RichPanel, _RichMarkdown, _RichSyntax, _RichRule)):
        active_console.print(content)
        return PrintResult(success=True, level=level, stream=stream_name, rendered_type="rich")

    # 5. Table parameters passed directly
    if columns is not None or rows is not None:
        from devops_cli.output.formatters.tables import render_table

        rendered_table = render_table(
            title=title or (content if isinstance(content, str) else ""),
            columns=columns or [],
            rows=rows or [],
            border_style=border_style or DEFAULT_TABLE_BORDER_STYLE,
            box_style=box_style,
            caption=kwargs.get("caption"),
            safe=safe,
        )
        active_console.print(rendered_table)
        return PrintResult(success=True, level=level, stream=stream_name, rendered_type="table")

    # 6. Syntax highlighting
    if language is not None:
        rendered_syntax = _RichSyntax(
            str(content),
            language,
            line_numbers=line_numbers or False,
            start_line=start_line,
            theme=resolve_syntax_theme(theme),
            **kwargs,
        )
        if title:
            active_console.print(
                _RichPanel(
                    rendered_syntax,
                    title=title,
                    border_style=border_style or DEFAULT_PANEL_BORDER_STYLE,
                )
            )
            return PrintResult(
                success=True, level=level, stream=stream_name, rendered_type="syntax_panel"
            )
        active_console.print(rendered_syntax)
        return PrintResult(success=True, level=level, stream=stream_name, rendered_type="syntax")

    # 7. Panel requested via title
    if title is not None and level == "raw":
        active_console.print(
            _RichPanel(
                content,
                title=title,
                border_style=border_style or DEFAULT_PANEL_BORDER_STYLE,
                **kwargs,
            )
        )
        return PrintResult(success=True, level=level, stream=stream_name, rendered_type="panel")

    # A message reaches the terminal as one line for it to wrap. Rich's own wrapping writes a
    # newline at a space, which splits a command the reader copies (#1588).
    emit = partial(active_console.print, soft_wrap=True)

    # 8. Step format
    if level == "step":
        esc_content = escape_text(str(content))
        detail_suffix = f" [dim]({escape_text(detail)})[/dim]" if detail else ""
        emit(f"[bold blue]➔[/bold blue] [bold]{esc_content}[/bold]{detail_suffix}")
        return PrintResult(success=True, level="step", stream=stream_name, rendered_type="step")

    # 9. Leveled / Plain string messaging
    raw_message = str(content)
    formatted_message = escape_text(raw_message) if safe else raw_message
    if level == "raw":
        emit(formatted_message)
        return PrintResult(success=True, level="raw", stream=stream_name, rendered_type="text")

    defaults: dict[str, tuple[str, str]] = {
        "success": ("status.ok", "✓ "),
        "error": ("status.error", "✗ "),
        "warning": ("status.warn", "! "),
        "info": ("status.info", "ℹ "),
        "muted": ("muted", ""),
        "step": ("accent", "➔ "),
    }

    default_level_style, default_level_prefix = defaults.get(level, ("white", ""))

    if isinstance(prefix, str):
        prefix_symbol = prefix
    elif prefix is not None:
        prefix_symbol = default_level_prefix if prefix else ""
    else:
        prefix_symbol = default_level_prefix

    if style is not None:
        emit(f"[{style}]{prefix_symbol}{formatted_message}[/{style}]")
    elif prefix_symbol:
        if level == "info":
            emit(
                f"[{default_level_style}]{prefix_symbol}[/{default_level_style}]{formatted_message}"
            )
        else:
            emit(
                f"[{default_level_style}]{prefix_symbol}{formatted_message}[/{default_level_style}]"
            )
    else:
        if level in {"error", "warning", "muted", "success", "step"}:
            emit(f"[{default_level_style}]{formatted_message}[/{default_level_style}]")
        else:
            emit(formatted_message)

    return PrintResult(success=True, level=level, stream=stream_name, rendered_type="message")


def print_safe(
    content: Any = "",
    *,
    level: MessageLevel = "raw",
    prefix: bool | str | None = None,
    to_stderr: bool = False,
    style: str | None = None,
    title: str | None = None,
    border_style: str | None = None,
    columns: Sequence[Any] | None = None,
    rows: Sequence[Sequence[Any]] | None = None,
    box_style: Any = None,
    language: str | None = None,
    line_numbers: bool | None = None,
    start_line: int = CONST_DEFAULT_LINE_NUMBER,
    theme: str | None = None,
    detail: str = "",
    console: Any = None,
    **kwargs: Any,
) -> PrintResult:
    """Print user-controlled or untrusted content safely, escaping any embedded Rich markup tags."""
    return print(
        content,
        level=level,
        prefix=prefix,
        to_stderr=to_stderr,
        style=style,
        title=title,
        border_style=border_style,
        columns=columns,
        rows=rows,
        box_style=box_style,
        language=language,
        line_numbers=line_numbers,
        start_line=start_line,
        theme=theme,
        detail=detail,
        console=console,
        safe=True,
        **kwargs,
    )


def print_message(
    message: str,
    *,
    level: MessageLevel = DEFAULT_LOG_LEVEL,
    prefix: bool | str = True,
    to_stderr: bool = False,
    style: str | None = None,
    console: Any = None,
    safe: bool = False,
) -> None:
    """Print a styled, leveled console message with optional prefix and stream targeting."""
    print(
        message,
        level=level,
        prefix=prefix,
        to_stderr=to_stderr,
        style=style,
        console=console,
        safe=safe,
    )


def print_success(
    message: str,
    *,
    prefix: bool = True,
    console: Any = None,
    safe: bool = False,
) -> None:
    """Print a success message with green styling."""
    print(message, level="success", prefix=prefix, console=console, safe=safe)


def print_error(
    message: str,
    *,
    prefix: bool = True,
    to_stderr: bool = False,
    console: Any = None,
    safe: bool = False,
) -> None:
    """Print an error message with red styling."""
    print(message, level="error", prefix=prefix, to_stderr=to_stderr, console=console, safe=safe)


def print_warning(
    message: str,
    *,
    prefix: bool = True,
    to_stderr: bool = False,
    console: Any = None,
    safe: bool = False,
) -> None:
    """Print a warning message with yellow styling."""
    print(message, level="warning", prefix=prefix, to_stderr=to_stderr, console=console, safe=safe)


def print_info(
    message: str,
    *,
    prefix: bool = True,
    console: Any = None,
    safe: bool = False,
) -> None:
    """Print an informational message with cyan styling."""
    print(message, level="info", prefix=prefix, console=console, safe=safe)


def print_muted(
    message: str,
    *,
    to_stderr: bool = False,
    console: Any = None,
    safe: bool = False,
) -> None:
    """Print a muted/dim message."""
    print(
        message,
        level="muted",
        prefix=False,
        to_stderr=to_stderr,
        console=console,
        safe=safe,
    )


def print_step(
    step: str,
    detail: str = "",
    *,
    console: Any = None,
    safe: bool = True,
) -> None:
    """Print a structured execution step."""
    print(step, level="step", detail=detail, console=console, safe=safe)


def print_section(
    title: str | RulePayload = "",
    *,
    style: str = DEFAULT_KEY_STYLE,
    console: Any = None,
) -> None:
    """Print a styled section rule divider."""
    if isinstance(title, str):
        active_console = ensure_output_theme(console or get_console())
        active_console.print(_RichRule(title, style=style))
    else:
        print(title, console=console)


def print_markdown(
    markdown_text: str | MarkdownPayload,
    *,
    console: Any = None,
) -> None:
    """Render and print markdown text."""
    if isinstance(markdown_text, str):
        active_console = ensure_output_theme(console or get_console())
        active_console.print(_RichMarkdown(markdown_text, code_theme=resolve_syntax_theme(None)))
    else:
        print(markdown_text, console=console)


_MARKDOWN_SYNTAX_PATTERNS: tuple[re.Pattern[str], ...] = (
    # Fenced code block: ``` or ~~~
    re.compile(r"^(?:```|~~~)", re.MULTILINE),
    # Inline code with backticks
    re.compile(r"`[^`\n]+`"),
    # Headers: #, ##, ### at start of line
    re.compile(r"^#{1,6}\s+\S", re.MULTILINE),
    # Unordered list: - item, * item, + item at start of line
    re.compile(r"^\s*[-*+]\s+\S", re.MULTILINE),
    # Ordered list: 1. item, 2. item at start of line
    re.compile(r"^\s*\d+\.\s+\S", re.MULTILINE),
    # Blockquote: > quote at start of line
    re.compile(r"^\s*>\s+\S", re.MULTILINE),
    # Markdown table separator or row: | ... |
    re.compile(r"^\s*\|.+?\|\s*$", re.MULTILINE),
    # Bold: **bold** or __bold__
    re.compile(r"(?:\*\*|__)[^\s*_\n].*?(?:\*\*|__)"),
    # Markdown links or images: [text](url) or ![alt](url)
    re.compile(r"!?\[.+?\]\([^\s)]+\)"),
    # Horizontal rule: ---, ***, ___ on own line
    re.compile(r"^\s*([-*_]){3,}\s*$", re.MULTILINE),
)


def is_markdown_syntax(text: str) -> bool:
    """Determine whether a given text contains Markdown syntax elements."""
    if not text or not text.strip():
        return False
    return any(pattern.search(text) is not None for pattern in _MARKDOWN_SYNTAX_PATTERNS)


def render_chat_response(
    reply: str,
    *,
    console: Any = None,
) -> None:
    """Render an AI chat response, formatting as Rich Markdown if markdown syntax is present."""
    clean_reply = reply.strip()
    if not clean_reply:
        return

    active_console = ensure_output_theme(console or get_console())
    if is_markdown_syntax(clean_reply):
        active_console.print()
        active_console.print(_RichMarkdown(clean_reply, code_theme=resolve_syntax_theme(None)))
        active_console.print()
    else:
        active_console.print(clean_reply)


def print_syntax(
    code: str | SyntaxPayload,
    language: str = DEFAULT_SYNTAX_LANGUAGE,
    *,
    line_numbers: bool = False,
    start_line: int = CONST_DEFAULT_LINE_NUMBER,
    theme: str | None = None,
    console: Any = None,
    **kwargs: Any,
) -> None:
    """Render and print syntax-highlighted code."""
    if isinstance(code, str):
        print(
            code,
            language=language,
            line_numbers=line_numbers,
            start_line=start_line,
            theme=theme,
            console=console,
            **kwargs,
        )
    else:
        print(code, console=console)


def print_panel(
    renderable: _RichRenderableType | PanelPayload | str,
    *,
    title: str | None = None,
    border_style: str = DEFAULT_PANEL_BORDER_STYLE,
    console: Any = None,
    **kwargs: Any,
) -> None:
    """Render and print a styled Panel."""
    if hasattr(renderable, "render"):
        print(renderable, console=console)
    else:
        active_console = ensure_output_theme(console or get_console())
        try:
            active_console.print(
                _RichPanel(renderable, title=title, border_style=border_style, **kwargs)
            )
        except Exception:  # noqa: BLE001
            from rich.text import Text

            raw_text = renderable if isinstance(renderable, str) else str(renderable)
            fallback_title = Text(str(title)) if title is not None else None
            active_console.print(
                _RichPanel(
                    Text(raw_text), title=fallback_title, border_style=border_style, **kwargs
                )
            )


def print_table(
    table_or_title: TablePayload | _RichTable | Any = "",
    columns: Sequence[Any] | None = None,
    rows: Sequence[Sequence[Any]] | None = None,
    *,
    title: str | None = None,
    border_style: str | None = DEFAULT_TABLE_BORDER_STYLE,
    box_style: Any = None,
    caption: str | None = None,
    console: Any = None,
) -> None:
    """Render and print a styled table to the console."""
    print(
        table_or_title,
        columns=columns,
        rows=rows,
        title=title,
        border_style=border_style,
        box_style=box_style,
        caption=caption,
        console=console,
    )


def print_key_values(
    title: str,
    items: dict[str, Any] | list[tuple[str, Any]],
    *,
    key_style: str = DEFAULT_KEY_STYLE,
    value_style: str = DEFAULT_VALUE_STYLE,
    console: Any = None,
) -> None:
    """Render and print a key-value summary table to the console."""
    from devops_cli.output.models import KeyValuePayload

    pairs = dict(items) if isinstance(items, list) else items
    kv = KeyValuePayload(title=title, items=pairs, key_style=key_style, value_style=value_style)
    print(kv, console=console)


def track_progress[T](
    iterable: Iterable[T],
    description: str = DEFAULT_PROGRESS_DESC_WORKING,
    *,
    console: Any = None,
) -> Generator[T]:
    """Iterate with Rich progress bar tracking."""
    active_console = ensure_output_theme(console or get_console())
    yield from _rich_track(iterable, description=description, console=active_console)


def print_syntax_panel(
    code: str | SyntaxPayload,
    language: str = DEFAULT_SYNTAX_LANGUAGE,
    *,
    title: str | None = None,
    border_style: str = DEFAULT_PANEL_BORDER_STYLE,
    line_numbers: bool = True,
    start_line: int = CONST_DEFAULT_LINE_NUMBER,
    theme: str | None = None,
    console: Any = None,
) -> None:
    """Render syntax-highlighted code inside a styled panel."""
    active_console = ensure_output_theme(console or get_console())
    render_fn = getattr(code, "render", None)
    syntax = (
        render_fn()
        if callable(render_fn)
        else _RichSyntax(
            str(code),
            language,
            line_numbers=line_numbers,
            start_line=start_line,
            theme=resolve_syntax_theme(theme),
        )
    )
    active_console.print(_RichPanel(syntax, title=title, border_style=border_style))


@contextmanager
def progress_context(
    description: str = DEFAULT_PROGRESS_DESC_PROCESSING,
    *,
    total: float = DEFAULT_PROGRESS_TOTAL,
    console: Any = None,
    multi_stage: bool = False,
) -> Generator[Callable[[str, float], None]]:
    """Context manager providing a styled progress bar with an update callback.

    When multi_stage is True, transitions between distinct stages (e.g. Scanning,
    Purging, Embedding) allocate dedicated, sequential progress bars so completed
    stages remain visible while active stages display live progress.

    Yields:
        update_fn(description: str, completed: float)
    """
    active_console = ensure_output_theme(console or get_console())
    with _RichProgress(
        _RichSpinnerColumn(),
        _RichTextColumn("[progress.description]{task.description}"),
        _RichBarColumn(),
        _RichTextColumn("[progress.percentage]{task.percentage:>3.0f}%"),
        console=active_console,
    ) as progress:
        task_id = progress.add_task(description, total=total)
        stages: dict[str, _RichTaskID] = {}
        active_id: list[_RichTaskID] = [task_id]

        def _update(desc: str, completed: float) -> None:
            if not multi_stage:
                progress.update(task_id, description=desc, completed=completed)
                return
            stage = desc.split(" (")[0].strip() if " (" in desc else desc
            if not stages:
                stages[stage] = task_id
                progress.update(task_id, description=desc, completed=completed)
            elif stage not in stages:
                prev_id = active_id[0]
                prev_task = progress._tasks.get(prev_id)
                if prev_task and not prev_task.finished:
                    progress.update(prev_id, completed=prev_task.total)
                new_id = progress.add_task(desc, total=total, completed=int(completed))
                if completed != int(completed):
                    progress.update(new_id, completed=completed)
                stages[stage] = new_id
                active_id[0] = new_id
            else:
                target_id = stages[stage]
                progress.update(target_id, description=desc, completed=completed)
                active_id[0] = target_id

        yield _update


def _sanitize_command_args_for_display(command: list[str]) -> list[str]:
    """Mask sensitive argument values in command list before terminal printing."""
    from devops_cli.security.sanitizer import sanitize_command_args_for_display

    return sanitize_command_args_for_display(command)


def print_dry_run_command(
    command: list[str] | str,
    *,
    cwd: str | None = None,
    delegated: bool = False,
    console: Any = None,
) -> None:
    """Print formatted dry-run simulated command execution message."""
    import shlex

    from devops_cli.lang.en.messages import MESSAGES

    active_console = ensure_output_theme(console or get_console())
    if isinstance(command, list):
        safe_cmd = _sanitize_command_args_for_display(command)
        rendered = shlex.join(safe_cmd)
        if cwd:
            rendered = f"(cd {shlex.quote(cwd)} && {rendered})"
    else:
        rendered = command

    msg_template = (
        MESSAGES.dry_run.would_run_delegated if delegated else MESSAGES.dry_run.would_run_command
    )
    active_console.print(msg_template.format(command=rendered))


def print_dry_run_result(
    result: Any,
    *,
    console: Any = None,
) -> None:
    """Print structured CommandDryRunResult JSON for dry-run mode."""
    from devops_cli.lang.en.messages import MESSAGES

    active_console = ensure_output_theme(console or get_console())
    active_console.print(MESSAGES.dry_run.command_response_header)
    dump_fn = getattr(result, "model_dump_json", None)
    if callable(dump_fn):
        raw = dump_fn(indent=2)
    elif isinstance(result, str):
        raw = result
    else:
        import json

        raw = json.dumps(result, indent=2, default=str)
    active_console.print_json(_sanitize_output_text(raw))


def render_dry_run_result(
    command: str,
    action: str = "",
    target: str | None = None,
    details: dict[str, Any] | None = None,
    *,
    console: Any = None,
) -> Any:
    """Construct, print, and return structured CommandDryRunResult JSON for dry-run mode."""
    from devops_cli.dry_run.models import CommandDryRunResult

    res = CommandDryRunResult(
        command=command,
        action=action or "",
        target=target,
        details=details or {},
    )
    print_dry_run_result(res, console=console)
    return res


__all__ = [
    "MessageLevel",
    "escape_text",
    "get_console",
    "get_stderr_console",
    "print",
    "print_dry_run_command",
    "print_dry_run_result",
    "print_error",
    "print_info",
    "print_key_values",
    "print_markdown",
    "print_message",
    "print_muted",
    "print_panel",
    "print_safe",
    "print_section",
    "print_step",
    "print_success",
    "print_syntax",
    "print_syntax_panel",
    "print_table",
    "print_warning",
    "progress_context",
    "render_dry_run_result",
    "reset_console",
    "track_progress",
    "write_stderr",
    "write_stdout",
    "write_stream",
]
