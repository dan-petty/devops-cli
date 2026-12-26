"""The ADRs of a repository, as the alternatives check reads them (#3505).

An ADR is a file of `docs/adr/` named `<four digits>-<name>.md`. Its front matter holds its status
and its links to other ADRs (#5225): the keys of MADR 4 (`status`, `date`, `decision-makers`,
`consulted` and `informed`) and the keys of this project (`issue`, `tracker`, `supersedes`,
`superseded-by`, `amends`, `amended-by` and `body-hash`). An ADR with no front matter has none of
them. The check keeps the number, the title of the first level-1 heading, the front matter and the
`Considered Options` section: each ADR of the project records there the tools it chose and the
tools it rejected, and a whole ADR holds many times the tokens of its options. Only an ADR in force
reaches the check: one that is accepted, or has no status, and that no ADR supersedes. A repository
with no `docs/adr/` has no ADR, and that is no error. `adr_of` reads the front matter of this
repository strictly, and a front matter that does not validate stops that read with an error that
names the file. `read_adrs` reads the record of another repository leniently: it drops a key that
the model does not define, takes `decision-makers` as a text or a list, matches the status without
case and keeps a date of month precision with no date. A record whose front matter is still not
valid is left out, with a warning that names it.

`names` is the test of the check whether a text names a tool. The check applies it to the title and
the body of an item, and to the text of an ADR. `rejects` is the test whether an ADR rejects a tool:
an option names it and no chosen or adopted option names it.
"""

from __future__ import annotations

import datetime
import logging
import re
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from enum import StrEnum
from pathlib import PurePosixPath
from typing import TYPE_CHECKING, Annotated, Any, Literal

import pydantic
import yaml
from markdown_it import MarkdownIt
from markdown_it.token import Token
from mdit_py_plugins.front_matter import front_matter_plugin
from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from devops_cli.ai.context_budget import count_tokens
from devops_cli.config.constants import (
    CONST_ROADMAP_ADR_DIRECTORY,
    CONST_ROADMAP_ALTERNATIVES_END_MARKER,
    CONST_ROADMAP_ALTERNATIVES_START_MARKER,
)
from devops_cli.exceptions.git import GitHubFileNotFoundError
from devops_cli.exceptions.validation import ValidationError
from devops_cli.roadmap.body_hash import extract_section_and_outside
from devops_cli.roadmap.step_files import MARKDOWN, section_text

# The store and the inventory load the settings, the shared cache and an HTTP client. A reader of
# one record, such as the pre-commit hook `adr-path-history`, needs none of them (#10392).
if TYPE_CHECKING:
    from devops_cli.roadmap.stores.store import RoadmapStore

logger = logging.getLogger(__name__)

_ADR_NAME = re.compile(r"(?P<number>\d{4})-.+\.md")
_OPTIONS_TITLE = frozenset({"considered options"})
# The last section of an ADR holds its dated status lines. It is not part of the body that an
# accepted ADR freezes (docs/adr/README.md).
_HISTORY_TITLE = "status history"
# The type of the token that the front_matter plugin gives for the front matter.
_FRONT_MATTER_TYPE = "front_matter"
_RECORD_MARKDOWN = MarkdownIt("commonmark").use(front_matter_plugin)
# A space, `-`, `_` or `.` between the words of a tool name is one separator, so "Argo Workflows"
# names `argo-workflows`.
_SEPARATOR = r"[\s._-]+"
# An option of an ADR that the decision took says "chosen" or "adopted". An option can also say
# that the decision did not take something, as in "chosen for the notes and not chosen for the
# tags": the chosen marker wins, so the safe test removes the negative phrases first.
_CHOSEN_OPTION = re.compile(r"\b(?:chosen|adopted)\b", re.IGNORECASE)
_NOT_CHOSEN_OPTION = re.compile(r"\bnot\s+(?:chosen|adopted)\b", re.IGNORECASE)
# An option stating "deferred until <condition>." (docs/adr/README.md) refuses no tool (#8529).
_DEFERRED_OPTION = re.compile(r"\bdeferred\s+until\b", re.IGNORECASE)
# Option-title normalization for rejects() (#6441): strip parenthetical notes, method gerunds,
# trailing prepositional tails (without cutting hyphenated words such as "in-process"), and
# leading determiners/adoption verbs.
_PAREN_GROUP = re.compile(r"\([^)]*\)")
_METHOD_PREFIX = re.compile(r"^(?:bundling|vendoring)\b", re.IGNORECASE)
_PREP_TAIL = re.compile(
    r"\s+(?:for|through|via|with|from|of|on|in|by|to|after|before|under|without|until|against|"
    r"beside|as|between|into|instead)(?=\s|$).*",
    re.IGNORECASE,
)
_LEAD_WORDS = re.compile(
    r"^(?:(?:a|an|the|each|every|one|our|any|adopt|use|using|keep|run)\b\s+)+",
    re.IGNORECASE,
)
_CLAUSE_SPLIT = re.compile(r"\s*,\s*|\s+\b(?:and|or)\b\s+", re.IGNORECASE)
_VERSION_TOKEN = re.compile(r"v?\d+(?:\.\d+)*", re.IGNORECASE)
_EDGE_PUNCT = ".,:;\"'"


def _says_chosen(option: str) -> bool:
    """Whether `option` marks a chosen or adopted tool, even when it also says `not chosen`."""
    return bool(_CHOSEN_OPTION.search(_NOT_CHOSEN_OPTION.sub("", option)))


def _says_deferred(option: str) -> bool:
    """Whether `option` uses the documented `deferred until <condition>.` form (#8529)."""
    return bool(_DEFERRED_OPTION.search(option))


# The number of another ADR in a link key: four digits in quotes. YAML reads an unquoted `0017` as
# the octal 15, so a strict string refuses it.
AdrNumber = Annotated[str, StringConstraints(strict=True, pattern=r"^\d{4}$")]


class AdrStatus(StrEnum):
    """The status values of MADR 4 that the project uses."""

    PROPOSED = "proposed"
    ACCEPTED = "accepted"
    REJECTED = "rejected"
    DEPRECATED = "deprecated"
    SUPERSEDED = "superseded"


class AdrFrontMatter(BaseModel):
    """The front matter of an ADR. Each key is optional, as in MADR 4; the invariant test of the
    project asks for `status`, `date`, `decision-makers` and, after acceptance, `body-hash`. A file
    names each key by its alias, such as `superseded-by`; code can give the field name. `kind: tool`
    marks a record that picks a tool, a library, an extension or a workflow engine: it has the
    section `Leaving the Tool` (`docs/adr/README.md`)."""

    model_config = ConfigDict(frozen=True, extra="forbid", validate_by_name=True)

    status: AdrStatus | None = None
    date: datetime.date | None = None
    decision_makers: tuple[str, ...] = Field(default=(), alias="decision-makers")
    consulted: tuple[str, ...] = ()
    informed: tuple[str, ...] = ()
    issue: int | None = None
    tracker: int | None = None
    supersedes: tuple[AdrNumber, ...] = ()
    superseded_by: tuple[AdrNumber, ...] = Field(default=(), alias="superseded-by")
    amends: tuple[AdrNumber, ...] = ()
    amended_by: tuple[AdrNumber, ...] = Field(default=(), alias="amended-by")
    body_hash: str | None = Field(default=None, alias="body-hash")
    kind: Literal["tool"] | None = None


# The front matter keys that `AdrFrontMatter` defines, by field name and by alias: the lenient
# read drops every other key, and a key that the model gains adds itself here.
_FRONT_MATTER_KEYS = frozenset(AdrFrontMatter.model_fields) | frozenset(
    info.alias for info in AdrFrontMatter.model_fields.values() if info.alias
)
# The text of each `AdrStatus` member: the lenient read matches it without case.
_STATUS_BY_TEXT = {status.value: status for status in AdrStatus}
# The status of the MADR 4.0.0 template, which names the successor: `superseded by ADR-NNNN`.
_SUPERSEDED_BY_STATUS = re.compile(r"superseded\s+by\s+ADR-\d{4}", re.IGNORECASE)


@dataclass(frozen=True)
class Adr:
    """What the check keeps of one ADR: its number, its title, its `Considered Options` section
    with the heading (or no text when it has none) and its front matter."""

    number: int
    title: str
    options: str
    front_matter: AdrFrontMatter = field(default_factory=AdrFrontMatter)

    @property
    def in_force(self) -> bool:
        """Whether the ADR is accepted, or has no status, and names no ADR that supersedes it."""
        status = self.front_matter.status
        return status in {None, AdrStatus.ACCEPTED} and not self.front_matter.superseded_by

    @property
    def index_line(self) -> str:
        """The index line of the ADR (`ADR NNNN: <title>`)."""
        return f"ADR {self.number:04d}: {self.title}"

    @property
    def entry(self) -> str:
        """The ADR as the request to the model shows it: its number as four digits and its title,
        then the ADRs that amend it, then its options."""
        amended_by = ", ".join(f"ADR {number}" for number in self.front_matter.amended_by)
        return "\n".join(
            part
            for part in (
                self.index_line,
                f"Amended by {amended_by}." if amended_by else "",
                self.options,
            )
            if part
        )


@dataclass(frozen=True)
class AdrBudget:
    """ADRs selected in full and older ADRs retained as index lines within a token cap (#8544)."""

    full: tuple[Adr, ...]
    indexed: tuple[Adr, ...] = ()

    @property
    def text(self) -> str:
        """Render full ADR entries followed by one `ADR NNNN: <title>` index line per indexed ADR."""
        full_block = "\n\n".join(adr.entry for adr in self.full)
        index_block = "\n".join(adr.index_line for adr in self.indexed)
        if full_block and index_block:
            return f"{full_block}\n\n{index_block}"
        return full_block or index_block


def number_of(path: str) -> int | None:
    """The number in the file name of `path`, or None when the name is no ADR name."""
    found = _ADR_NAME.fullmatch(PurePosixPath(path).name)
    return int(found["number"]) if found else None


def _status_of(value: Any) -> AdrStatus | None:
    """The status that the front matter value `value` names: a value of `AdrStatus` without case,
    `superseded by ADR-NNNN` as superseded, and any other value as proposed, which is not in
    force. A value of None stays no status."""
    if value is None:
        return None
    text = str(value).strip()
    found = _STATUS_BY_TEXT.get(text.casefold())
    if found is not None:
        return found
    return AdrStatus.SUPERSEDED if _SUPERSEDED_BY_STATUS.fullmatch(text) else AdrStatus.PROPOSED


def _date_of(value: Any) -> datetime.date | None:
    """The date that the front matter value `value` states, or None when it is not a full ISO
    date. No day is invented for a date of month precision."""
    if isinstance(value, datetime.date):
        return value
    try:
        return datetime.date.fromisoformat(str(value).strip())
    except ValueError:
        return None


def _people_of(value: Any) -> Any:
    """The people that the front matter value `value` names: a text is one person, and a list is
    one person for each value. Any other value stays as it is, so that the model refuses it."""
    if isinstance(value, str):
        return (value,)
    if isinstance(value, list):
        return tuple(str(item) for item in value)
    return value


# The front matter values that the lenient read normalizes, by YAML alias.
_LENIENT_VALUES: dict[str, Callable[[Any], Any]] = {
    "status": _status_of,
    "date": _date_of,
    "decision-makers": _people_of,
}


def _lenient_data(data: Any) -> Any:
    """The front matter `data` as the lenient read takes it: the keys that `AdrFrontMatter`
    defines, each value of `_LENIENT_VALUES` normalized. A value that is no mapping stays as it is,
    so that the model refuses it."""
    if not isinstance(data, Mapping):
        return data
    return {
        key: _LENIENT_VALUES[key](value) if key in _LENIENT_VALUES else value
        for key, value in data.items()
        if key in _FRONT_MATTER_KEYS
    }


def _front_matter(path: str, tokens: Sequence[Token]) -> AdrFrontMatter:
    """The front matter of the ADR `path` that `tokens` start with, or no keys when it has none."""
    if not tokens or tokens[0].type != _FRONT_MATTER_TYPE:
        return AdrFrontMatter()
    try:
        data: Any = yaml.safe_load(tokens[0].content)
        return AdrFrontMatter.model_validate(
            {} if data is None else data, by_alias=True, by_name=False
        )
    except (yaml.YAMLError, pydantic.ValidationError) as error:
        raise ValidationError(
            f"{path}: the front matter is not valid: {error}", field="front matter"
        ) from error


def _lenient_front_matter(path: str, tokens: Sequence[Token]) -> AdrFrontMatter:
    """The front matter of the ADR `path` that `tokens` start with, read leniently for a record of
    another repository: a key that `AdrFrontMatter` does not define is dropped, and the values of
    `_LENIENT_VALUES` are normalized. A front matter that is still not valid raises
    `ValidationError`."""
    if not tokens or tokens[0].type != _FRONT_MATTER_TYPE:
        return AdrFrontMatter()
    try:
        data: Any = yaml.safe_load(tokens[0].content)
        return AdrFrontMatter.model_validate(
            _lenient_data({} if data is None else data), by_alias=True, by_name=False
        )
    except (yaml.YAMLError, pydantic.ValidationError) as error:
        raise ValidationError(
            f"{path}: the front matter is not valid: {error}", field="front matter"
        ) from error


def _title(tokens: Sequence[Token]) -> str | None:
    """The text of the first level-1 heading of `tokens`, or None when it has none or it is
    blank."""
    for index, token in enumerate(tokens[:-1]):
        if token.type == "heading_open" and token.tag == "h1" and token.level == 0:
            return tokens[index + 1].content.strip() or None
    return None


def body_tokens(text: str) -> list[Token]:
    """The tokens of the body of the ADR `text`: every token but the front matter and the
    `Status History` section. An accepted ADR freezes this body (docs/adr/README.md)."""
    body: list[Token] = []
    history_level: int | None = None
    tokens = _RECORD_MARKDOWN.parse(text)
    for index, token in enumerate(tokens):
        if token.type == _FRONT_MATTER_TYPE:
            continue
        if token.type == "heading_open" and token.level == 0:
            level = int(token.tag[1:])
            if history_level is not None and level <= history_level:
                history_level = None
            if history_level is None and tokens[index + 1].content.strip().casefold() == (
                _HISTORY_TITLE
            ):
                history_level = level
        if history_level is None:
            body.append(token)
    return body


def _record_of(
    path: str, text: str, front_matter_of: Callable[[str, Sequence[Token]], AdrFrontMatter]
) -> Adr | None:
    """The ADR that the file `path` holds as `text`, read by `front_matter_of`, or None when its
    name is no ADR name or it has no title."""
    number = number_of(path)
    if number is None:
        return None
    tokens = _RECORD_MARKDOWN.parse(text)
    title = _title(tokens)
    if title is None:
        return None
    front_matter = front_matter_of(path, tokens)
    body_start = tokens[0].map[1] if tokens[0].type == _FRONT_MATTER_TYPE and tokens[0].map else 0
    body = "\n".join(text.splitlines()[body_start:])
    return Adr(number, title, section_text(body, _OPTIONS_TITLE), front_matter)


def adr_of(path: str, text: str) -> Adr | None:
    """The ADR that the file `path` holds as `text`, or None when its name is no ADR name or it
    has no title. A front matter that does not validate raises `ValidationError`."""
    return _record_of(path, text, _front_matter)


def _lenient_adr_of(path: str, text: str) -> Adr | None:
    """The ADR that the file `path` holds as `text`, read leniently as `read_adrs` reads a record
    of another repository. A front matter that is still not valid raises `ValidationError`."""
    return _record_of(path, text, _lenient_front_matter)


def _read_adr(path: str, text: str) -> Adr | None:
    """The ADR that the file `path` holds as `text`, or None when it is no ADR or its front matter
    is still not valid after the lenient read. A warning names the record that the read leaves
    out."""
    try:
        return _lenient_adr_of(path, text)
    except ValidationError as error:
        logger.warning("%s The alternatives check leaves the ADR out.", error)
        return None


def adrs_in_force(texts: Mapping[str, str]) -> tuple[Adr, ...]:
    """The ADRs of `texts`, by path, that are in force, the highest number first, then by path. An
    ADR that is not accepted, that names a successor or that another ADR supersedes is left out. The front
    matter of each record is read leniently, and a record whose front matter is still not valid is
    left out with a warning that names it."""
    found = [adr for path, text in sorted(texts.items()) if (adr := _read_adr(path, text))]
    superseded = {number for adr in found for number in adr.front_matter.supersedes}
    return tuple(
        sorted(
            (adr for adr in found if adr.in_force and f"{adr.number:04d}" not in superseded),
            key=lambda adr: -adr.number,
        )
    )


def read_adrs(store: RoadmapStore) -> tuple[Adr, ...]:
    """The ADRs of the repository on its default branch that are in force (`adrs_in_force`). A
    repository with no `docs/adr/` has none. Any other failed read raises."""
    try:
        texts = store.repository_file_texts(
            CONST_ROADMAP_ADR_DIRECTORY, wanted=lambda path: number_of(path) is not None
        )
    except GitHubFileNotFoundError:
        return ()
    return adrs_in_force(texts)


def _fit_index_lines(indexed: list[Adr], *, max_tokens: int) -> tuple[tuple[Adr, ...], list[Adr]]:
    """Keep as many leading index lines as fit within `max_tokens`, warning only on unindexed ones."""
    kept: list[Adr] = []
    left_out: list[Adr] = []
    text = ""
    for adr in indexed:
        joined = f"{text}\n{adr.index_line}" if text else adr.index_line
        if count_tokens(joined) <= max_tokens:
            kept.append(adr)
            text = joined
        else:
            left_out.append(adr)
    return tuple(kept), left_out


def fit_to_budget(adrs: Sequence[Adr], *, max_tokens: int) -> AdrBudget:
    """Keep the newest whole entries of `adrs` that fit alongside `ADR NNNN: <title>` index lines
    for every remaining ADR in force within `max_tokens` tokens (#8544)."""
    if not adrs:
        return AdrBudget(full=(), indexed=())
    all_full = AdrBudget(full=tuple(adrs))
    if count_tokens(all_full.text) <= max_tokens:
        return all_full
    full: list[Adr] = []
    full_numbers: set[int] = set()
    for adr in adrs:
        candidate_full = (*full, adr)
        candidate_numbers = full_numbers | {adr.number}
        candidate_indexed = tuple(item for item in adrs if item.number not in candidate_numbers)
        if (
            count_tokens(AdrBudget(full=candidate_full, indexed=candidate_indexed).text)
            <= max_tokens
        ):
            full.append(adr)
            full_numbers = candidate_numbers
    remaining = [item for item in adrs if item.number not in full_numbers]
    if full:
        return AdrBudget(full=tuple(full), indexed=tuple(remaining))
    indexed_kept, left_out = _fit_index_lines(remaining, max_tokens=max_tokens)
    if left_out:
        logger.warning(
            "The ADRs of the repository do not fit the cap of %d tokens: the alternatives check "
            "leaves out %s.",
            max_tokens,
            ", ".join(f"ADR {adr.number:04d}" for adr in left_out),
        )
    return AdrBudget(full=(), indexed=indexed_kept)


def _spans(text: str, *, include_href: bool = True) -> tuple[list[str], list[str]]:
    """The prose of `text` and its marked spans: the code spans, the text and (when `include_href`
    is True) the target of each link, and the text in strong emphasis. A fenced block is prose."""
    prose: list[str] = []
    marked: list[str] = []
    for token in MARKDOWN.parse(text):
        if token.type in {"fence", "code_block"}:
            prose.append(token.content)
        if token.type != "inline":
            continue
        depth = 0
        for child in token.children or ():
            if child.type in {"strong_open", "link_open"}:
                depth += 1
                if include_href:
                    marked.append(str(child.attrGet("href") or ""))
            elif child.type in {"strong_close", "link_close"}:
                depth -= 1
            elif child.type == "code_inline":
                marked.append(child.content)
            elif child.type == "text":
                (marked if depth else prose).append(child.content)
    return prose, marked


def _whole(word: str) -> re.Pattern[str]:
    """The pattern of `word` as a whole word: a letter, a digit, `_` or `-` next to it means it is
    part of a longer word, so `pytest-cov` does not name `pytest`."""
    return re.compile(rf"(?<![\w-]){word}(?![\w-])", re.IGNORECASE)


def names(text: str, *tool_names: str, include_href: bool = True) -> bool:
    """Whether `text` names a tool by one of `tool_names`, each a repository (`owner/name`), a
    package name or the name that a person writes for the tool. Case does not matter, and a space,
    `-`, `_` or `.` is one separator. A name of two words or more, such as `argo-workflows`, names
    the tool anywhere in the text. A name of one word, such as `just` or `task`, is also a word of
    prose, so it names the tool only in a code span, in a link or in strong emphasis; the full
    `owner/name` names it anywhere."""
    prose, marked = _spans(text, include_href=include_href)
    anywhere = [*prose, *marked]
    for name in filter(None, tool_names):
        owner, _, short = name.rpartition("/")
        if owner and short and any(_whole(re.escape(name)).search(span) for span in anywhere):
            return True
        words = [re.escape(word) for word in re.split(_SEPARATOR, short) if word]
        spans = anywhere if len(words) > 1 else marked
        if words and any(_whole(_SEPARATOR.join(words)).search(span) for span in spans):
            return True
    return False


def _options(text: str) -> list[str]:
    """The markdown of each item of the top-level lists of `text`: one option of an ADR each."""
    options: list[str] = []
    inside = False
    for token in MARKDOWN.parse(text):
        if token.type == "list_item_open" and token.level == 1:
            options.append("")
            inside = True
        elif token.type == "list_item_close" and token.level == 1:
            inside = False
        elif inside and token.type == "inline":
            options[-1] = f"{options[-1]}\n{token.content}".strip()
    return options


def _option_title_text(option: str) -> str:
    """The visible subject title of one option list item without link targets (#6441).

    Stops after a leading bold sentence ending in `.` (as in `**IBM Carbon tokens.** ...`),
    else before the top-level separator colon (as in `**Temporal**: rejected.`). Parenthetical
    notes are removed so side-notes do not name rejected tools.
    """
    inline = MARKDOWN.parseInline(option)
    children: Sequence[Token] = (inline[0].children or ()) if inline else ()
    non_empty = [c for c in children if not (c.type == "text" and not c.content)]
    parts: list[str] = []
    depth = 0
    started_strong = len(non_empty) > 0 and non_empty[0].type == "strong_open"
    for child in non_empty:
        if child.type in {"strong_open", "link_open", "em_open"}:
            depth += 1
        elif child.type in {"strong_close", "link_close", "em_close"}:
            depth = max(depth - 1, 0)
            if started_strong and depth == 0 and child.type == "strong_close":
                if "".join(parts).rstrip().endswith("."):
                    break
        elif child.type in {"code_inline", "softbreak", "hardbreak"}:
            parts.append(" " if child.type != "code_inline" else child.content)
        elif child.type == "text":
            text = child.content
            if depth == 0 and (cut := re.search(r":|\.(?:\s|$)", text)) is not None:
                parts.append(text[: cut.start()])
                break
            parts.append(text)
    return _PAREN_GROUP.sub(" ", "".join(parts)).strip()


def _matches_head_phrase(phrase: str, tool_words: list[str]) -> bool:
    """Whether `phrase` names `tool_words` as its head noun, versioned head, or multi-word
    product compound (#6441)."""
    tokens = [tok.strip(_EDGE_PUNCT) for tok in phrase.split() if tok.strip(_EDGE_PUNCT)]
    if not tokens:
        return False
    token_subs = [[word.lower() for word in re.split(_SEPARATOR, tok) if word] for tok in tokens]
    target = [word.lower() for word in tool_words]
    for start in range(len(tokens)):
        if target == ["cli"] and start > 0 and tokens[start] == "CLI":
            continue
        collected: list[str] = []
        for end in range(start + 1, len(tokens) + 1):
            collected.extend(token_subs[end - 1])
            if collected == target:
                tail = tokens[end:]
                if not tail:
                    return True
                if len(tail) == 1 and _VERSION_TOKEN.fullmatch(tail[0]):
                    return True
                if (
                    len(target) >= 2
                    and len(tail) == 1
                    and tail[0].casefold() != "cli"
                    and tail[0].islower()
                ):
                    return True
                break
            if len(collected) >= len(target):
                break
    return False


def _option_names_tool(option: str, *tool_names: str) -> bool:
    """Whether a `Considered Options` item names one of `tool_names` as the option's subject
    (#6441)."""
    title = _option_title_text(option)
    if not title:
        return False
    for name in filter(None, tool_names):
        owner, _, short = name.rpartition("/")
        if owner and short and _whole(re.escape(name)).search(title):
            return True
        words = [word for word in re.split(_SEPARATOR, short) if word]
        if not words:
            continue
        for clause in _CLAUSE_SPLIT.split(title):
            cleaned = clause.strip(" .,:;")
            if not cleaned or _METHOD_PREFIX.match(cleaned):
                continue
            head = _LEAD_WORDS.sub("", _PREP_TAIL.sub("", cleaned)).strip(" .,:;")
            if head and _matches_head_phrase(head, words):
                return True
    return False


def rejects(adr: Adr, *tool_names: str) -> bool:
    """Whether `adr` rejects the tool that `tool_names` name (#4661, #5082, #6441): an option of
    its `Considered Options` names the tool as its subject (ignoring link targets, modifiers,
    prepositional instruments, and packaging methods), and neither its title nor a chosen or
    adopted option names it."""
    if names(adr.title, *tool_names, include_href=False):
        return False
    named = [option for option in _options(adr.options) if _option_names_tool(option, *tool_names)]
    if not named or any(_says_chosen(option) for option in named):
        return False
    return any(not _says_deferred(option) for option in named)


def item_names_tool(
    title: str,
    body: str,
    tool_url: str | None,
    *tool_names: str,
) -> bool:
    """Whether `title` or person text of `body` (outside alternatives and refine sections) names
    `tool_url` (by project slug or last path segment) or any explicit name in `tool_names` (#6443)."""
    from devops_cli.roadmap.inventory import project_of

    outside, _ = extract_section_and_outside(
        body, CONST_ROADMAP_ALTERNATIVES_START_MARKER, CONST_ROADMAP_ALTERNATIVES_END_MARKER
    )
    person_body = extract_section_and_outside(outside)[0]
    url_names: list[str] = []
    if tool_url:
        slug = project_of(tool_url)
        if slug:
            url_names.append(slug.removeprefix("github.com/"))
        tail = tool_url.rstrip("/").rsplit("/", 1)[-1]
        if tail:
            url_names.append(tail)
    candidates = tuple(
        dict.fromkeys(name.strip() for name in (*url_names, *tool_names) if name and name.strip())
    )
    if not candidates:
        return False
    return any(names(text, *candidates) for text in (title, person_body))


def _option_matches_text(option: str, target: str) -> bool:
    """Whether `option`'s title or normalized text matches the lowercased `target`."""
    title_norm = " ".join(_option_title_text(option).split()).casefold()
    opt_norm = " ".join(option.split()).casefold()
    return title_norm == target or opt_norm.startswith(target) or target in opt_norm


def confirm_adr_conflict(
    number: int,
    option: str,
    quote: str,
    adrs: Sequence[Adr],
    *,
    title: str,
    body: str,
) -> tuple[int, str, str] | None:
    """Confirm a proposed ADR conflict against ADRs in force and person text (#5514).

    Requires `number` in `adrs`, a non-empty `option` matching at least one rejected option (and
    no chosen option) of that ADR, and a non-empty `quote` appearing verbatim (up to whitespace) in
    the issue title or body outside the alternatives and refine marker sections.
    """
    adr = next((cand for cand in adrs if cand.number == number), None)
    if adr is None:
        return None
    target = " ".join(option.split()).casefold()
    normalized_quote = " ".join(quote.split())
    if not target or not normalized_quote:
        return None
    opts = _options(adr.options)
    if any(_says_chosen(opt) and _option_matches_text(opt, target) for opt in opts):
        return None
    if not any(
        not _says_chosen(opt) and not _says_deferred(opt) and _option_matches_text(opt, target)
        for opt in opts
    ):
        return None
    outside_alt, _ = extract_section_and_outside(
        body, CONST_ROADMAP_ALTERNATIVES_START_MARKER, CONST_ROADMAP_ALTERNATIVES_END_MARKER
    )
    person_body = extract_section_and_outside(outside_alt)[0]
    person_normalized = " ".join(f"{title}\n{person_body}".split())
    if normalized_quote not in person_normalized:
        return None
    return (adr.number, option.strip(), quote.strip())


__all__ = [
    "Adr",
    "AdrBudget",
    "AdrFrontMatter",
    "AdrNumber",
    "AdrStatus",
    "adr_of",
    "adrs_in_force",
    "body_tokens",
    "confirm_adr_conflict",
    "fit_to_budget",
    "item_names_tool",
    "names",
    "number_of",
    "read_adrs",
    "rejects",
]
