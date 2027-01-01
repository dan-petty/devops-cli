"""Proof commands of a refine proposal that cannot run (#8932).

A criterion of a proposal names commands that a builder runs as proof. A `devops` command must
resolve in the command tree, and a `pre-commit run` command must name a hook that the config of the
commit holds, in a stage that the hook runs in. The `devops` check reuses the resolver of the docs
check (`resolve_devops_argv`, `cited_command_length`), so this module holds no parser of its own.
"""

from __future__ import annotations

import re
import shlex
from collections.abc import Mapping, Sequence
from typing import Final

from ruamel.yaml import YAML

from devops_cli.core.command_resolver import ArgvToken, cited_command_length, resolve_devops_argv
from devops_cli.docs.markdown_argv_collector import collect_markdown_argv_references
from devops_cli.docs.source_argv_collector import ArgvChoice
from devops_cli.lang import MESSAGES
from devops_cli.roadmap.markdown import commonmark_parser

# The stages of a hook by name, with the names that older configs wrote (pre-commit.com/#hooks-stages).
_STAGE_ALIASES: Final[Mapping[str, str]] = {
    "commit": "pre-commit",
    "push": "pre-push",
    "merge-commit": "pre-merge-commit",
}
_DEFAULT_STAGE: Final[str] = "pre-commit"
_CODE_SPAN_RE: Final[re.Pattern[str]] = re.compile(r"`[^`\n]*`")
# A plain-text command starts with the explicit form, so a word of prose gives no command.
_PLAIN_DEVOPS_RE: Final[re.Pattern[str]] = re.compile(r"(?<![\w./-])uv\s+run\s+devops\b([^\n`]*)")
_PRE_COMMIT_RE: Final[re.Pattern[str]] = re.compile(r"(?<![\w./-])pre-commit\s+run\b([^\n`]*)")
# A word that ends a command in a chain or a sentence.
_CHAIN_WORDS: Final[frozenset[str]] = frozenset({"&&", "||", ";", "|"})
# The options of `pre-commit run` that take a value, so the value is not the hook id.
_VALUE_OPTIONS: Final[frozenset[str]] = frozenset(
    {
        "--hook-stage",
        "--files",
        "--from-ref",
        "--to-ref",
        "--source",
        "--origin",
        "--config",
        "-c",
        "--commit-msg-filename",
        "--remote-name",
        "--remote-url",
        "--local-branch",
        "--remote-branch",
        "--checkout-type",
        "--prepare-commit-message-source",
        "--commit-object-name",
    }
)
# A criterion that names a command as a target, or that denies it, is no proof that must run.
_NEGATION_RE: Final[re.Pattern[str]] = re.compile(
    r"\b(?:no|not|never|without|lacks?|rejects?|refuses?|deleted?|removed?|gone)\b[^.\n]*$",
    re.IGNORECASE,
)
_TARGET_MARK_RE: Final[re.Pattern[str]] = re.compile(r"^\s*[*_]?\((?:target|example)\b")

type HookStages = Mapping[str, frozenset[str] | None]


def _stage(name: str) -> str:
    """The current name of the stage `name`."""
    return _STAGE_ALIASES.get(name, name)


def precommit_hook_stages(config_text: str) -> dict[str, frozenset[str] | None]:
    """The stages that each hook of a `.pre-commit-config.yaml` runs in, by hook id.

    A hook has its own `stages`, else a hook of a local repository has `default_stages`, else all
    stages (None). A hook of a remote repository with no `stages` in the config can have them in
    its manifest, which this check does not read, so it takes any stage too (None).
    """
    data = YAML(typ="safe").load(config_text) or {}
    default = data.get("default_stages")
    stages: dict[str, frozenset[str] | None] = {}
    for repo in data.get("repos") or []:
        local = repo.get("repo") == "local"
        for hook in repo.get("hooks") or []:
            own = hook.get("stages") or (default if local else None)
            stages[str(hook["id"])] = frozenset(_stage(s) for s in own) if own else None
    return stages


def _words(rest: str) -> list[str]:
    """The words of `rest` up to the end of the command: a chain word, or a word that ends a
    sentence or closes a bracket."""
    words: list[str] = []
    for word in rest.split():
        if word in _CHAIN_WORDS:
            break
        stripped = word.rstrip(".,;:)]")
        if stripped:
            words.append(stripped)
        if stripped != word:
            break
    return words


def _whole(needle: str) -> str:
    """A pattern for `needle` that no word character or hyphen touches, so `check` is not in
    `checks` and `ruf` is not in `ruff`."""
    return rf"(?<![\w-]){re.escape(needle)}(?![\w-])"


def _code_spans(text: str) -> list[tuple[int, int, str]]:
    """Each code span of `text` as the start and end of its content in `text`, and the content, as
    CommonMark reads the spans: a run of backticks opens a span and the next run of the same length
    closes it, so plain words between two spans are not in a span. The parser gives the content and
    the marks of a span but no offset, so each span is found after the end of the span before it. A
    span that this search cannot find has the offsets -1, so it holds no word of the text."""
    spans: list[tuple[int, int, str]] = []
    cursor = 0
    for token in commonmark_parser().parse(text):
        for child in token.children or ():
            if child.type != "code_inline":
                continue
            body = re.escape(child.content).replace(r"\ ", r"[ \n]")
            mark = re.escape(child.markup)
            found = re.compile(rf"(?<!\\){mark}(?!`) ?({body}) ?{mark}(?!`)").search(text, cursor)
            if found is None:
                spans.append((-1, -1, child.content))
                continue
            spans.append((found.start(1), found.end(1), child.content))
            cursor = found.end()
    return spans


def _is_exempt(needle: str, text: str, exempt_text: str, *, in_code: bool = False) -> bool:
    """Whether the command that `needle` names (`devops <group>`, or the id of a hook) is no proof
    that must run: the text that states the requirement names it, a negation stands before it, or
    a target mark follows it. The needle is a whole word. With `in_code`, each of the three rules
    reads the needle only inside a code span, as a hook id is often an ordinary word."""
    named = re.compile(_whole(needle))
    if in_code:
        if any(named.search(content) for _, _, content in _code_spans(exempt_text)):
            return True
        spans = _code_spans(text)
    elif named.search(exempt_text):
        return True
    for match in named.finditer(text):
        span_end = (
            next((end for start, end, _ in spans if start <= match.start() < end), None)
            if in_code
            else None
        )
        if in_code and span_end is None:
            continue
        before = text[: match.start()].rsplit("\n", 1)[-1]
        if span_end is not None:
            # The closing run of backticks of the span, of any length, then the text after it.
            closed = re.sub(r"^ ?`+", "", text[span_end:])
        else:
            after = text[match.end() :]
            closed = after.split("`", 1)[1] if "`" in after else after
        if _NEGATION_RE.search(before) or _TARGET_MARK_RE.match(closed):
            return True
    return False


def _devops_findings(text: str, exempt_text: str) -> list[str]:
    """One line for each `devops` command of `text` that the command tree does not take."""
    lines: list[str] = []
    seen: set[tuple[str, ...]] = set()
    spans: list[tuple[ArgvToken, ...]] = [
        tuple(token for token in ref.tokens if not isinstance(token, ArgvChoice))
        for ref in collect_markdown_argv_references(text, "")
    ]
    plain = _CODE_SPAN_RE.sub(" ", text)
    for match in _PLAIN_DEVOPS_RE.finditer(plain):
        words = _words(match.group(1))
        spans.append(tuple(words[: cited_command_length(words)]))
    for tokens in spans:
        key = tuple(str(token) for token in tokens)
        needle = f"devops {key[0]}" if key else "devops"
        if key in seen or _is_exempt(needle, text, exempt_text):
            continue
        seen.add(key)
        finding = resolve_devops_argv(tokens)
        if finding is not None:
            command = " ".join(("devops", *key))
            lines.append(f"`{command}`: {finding.describe()}")
    return lines


def _precommit_hook(words: Sequence[str]) -> tuple[str | None, str]:
    """The hook id and the stage of a `pre-commit run` command: the first word that no option
    takes, and the value of `--hook-stage`, else the stage `pre-commit`."""
    hook: str | None = None
    stage = _DEFAULT_STAGE
    skip = False
    for index, word in enumerate(words):
        if skip:
            skip = False
            continue
        option, _, value = word.partition("=")
        if option == "--hook-stage":
            stage = _stage(value or (words[index + 1] if index + 1 < len(words) else stage))
        if option in _VALUE_OPTIONS and not value:
            skip = True
        elif not word.startswith("-") and hook is None:
            hook = word
    return hook, stage


def _precommit_findings(text: str, hook_stages: HookStages, exempt_text: str) -> list[str]:
    """One line for each `pre-commit run` command of `text` that names a hook that the config does
    not hold, or a hook in a stage that it does not run in. A hook that the config does not hold is
    a hook to add when `_is_exempt` covers it (#9580). A hook of the config keeps its stage check."""
    lines: list[str] = []
    seen: set[tuple[str | None, str]] = set()
    for match in _PRE_COMMIT_RE.finditer(text):
        try:
            words = shlex.split(" ".join(_words(match.group(1))))
        except ValueError:
            continue
        hook, stage = _precommit_hook(words)
        if hook is None or (hook, stage) in seen:
            continue
        seen.add((hook, stage))
        texts = MESSAGES.roadmap
        if hook not in hook_stages:
            if _is_exempt(hook, text, exempt_text, in_code=True):
                continue
            lines.append(texts.refine_command_hook_unknown.format(hook=hook))
            continue
        stages = hook_stages[hook]
        if stages is not None and stage not in stages:
            choices = " or ".join(f"`--hook-stage {name}`" for name in sorted(stages))
            lines.append(
                texts.refine_command_hook_stage.format(hook=hook, stage=stage, choices=choices)
            )
    return lines


def unrunnable_commands(
    text: str, *, hook_stages: HookStages | None = None, exempt_text: str = ""
) -> list[str]:
    """One line for each command of `text` that cannot run (#8932).

    A `devops` command, in a code span or as `uv run devops ...` in plain text, must resolve in the
    command tree. A `pre-commit run` command is checked when `hook_stages` is given: the hook must
    exist and run in the stage that the command names. `exempt_text` is the text of the same
    criterion that states what it requires: a `devops` command or a hook that it names is one to
    add, or to reject, and so needs no resolution (#9580).
    """
    lines = _devops_findings(text, exempt_text)
    if hook_stages is not None:
        lines.extend(_precommit_findings(text, hook_stages, exempt_text))
    return lines
