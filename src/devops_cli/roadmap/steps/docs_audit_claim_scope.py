"""Scope of one inline-code claim in a document: its sentence or table cell, and who owns its path (#10246)."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Final

from markdown_it import MarkdownIt

_MARKDOWN: Final[MarkdownIt] = MarkdownIt("commonmark").enable("table")
_SENTENCE_BOUNDARY_RE: Final[re.Pattern[str]] = re.compile(r"(?<=[.!?])\s+(?=[A-Z`(\[])")
_CODE_SPAN_RE: Final[re.Pattern[str]] = re.compile(r"`+([^`]+)`+")
_AFTER_LEAD: Final[str] = r"^[\s)\],;:]*"
_DETERMINER: Final[str] = r"(?:the|an?|each|every|its|their)"
_COMMIT_PIN_RE: Final[re.Pattern[str]] = re.compile(
    r"\bat\s+commit\s+(?=[0-9a-f]*\d)[0-9a-f]{7,40}\b", re.IGNORECASE
)
_OWNER_AFTER_RE: Final[re.Pattern[str]] = re.compile(
    rf"{_AFTER_LEAD}(?:of|in|from|on)\s+{_DETERMINER}\s+(?:"
    r"(?:caller|calling|consumer|environment|target|another|other|upstream|product|service"
    r"|infra|homelab|stack)[- ]repo(?:sitory)?"
    r"|callers?|consumers?)\b",
    re.IGNORECASE,
)
_PRODUCT_AFTER_RE: Final[re.Pattern[str]] = re.compile(
    rf"{_AFTER_LEAD}(?:of|from)\s+[A-Z][\w+-]*(?:\s+[A-Z][\w+-]*)*\s*(?:[)\].,;:]|$)"
)
_CALLER_OF_RE: Final[re.Pattern[str]] = re.compile(
    rf"\b(?:of|in|from|for)\s+{_DETERMINER}\s+(?:callers?|consumers?)\b", re.IGNORECASE
)
_CALLER_SUBJECT_RE: Final[re.Pattern[str]] = re.compile(
    r"^\W*(?:(?:the|an?|each|every)\s+)?(?:callers?|consumers?)\b", re.IGNORECASE
)
_LOCATIVE_BEFORE_RE: Final[re.Pattern[str]] = re.compile(
    r"\bin(?:\s+(?:its|their|the|each|every|an?|own))*\s*$", re.IGNORECASE
)
_REPO_FIELD_RE: Final[re.Pattern[str]] = re.compile(r"`(?:repo|repos|repoURL|repository)`")
_PATH_FIELD_RE: Final[re.Pattern[str]] = re.compile(r"`path`")


@dataclass(frozen=True)
class ClaimScope:
    """The words around one code span: its sentence, its column header and what follows it."""

    sentence: str
    before: str = ""
    after: str = ""
    header: str = ""

    @property
    def until_next_span(self) -> str:
        """The words after the span, up to the next code span of the sentence."""
        return self.after.split("`", 1)[0]


@dataclass(frozen=True)
class _Block:
    first: int
    last: int
    content: str
    header: str = ""
    is_intro: bool = False


def _parse_blocks(text: str) -> tuple[_Block, ...]:
    """Return each paragraph, heading and table cell of `text` with its 1-based line range."""
    blocks: list[_Block] = []
    headers: list[str] = []
    column = 0
    in_header_cell = False
    intro_open = False
    seen_intro = False
    for token in _MARKDOWN.parse(text):
        if token.type == "paragraph_open":
            intro_open = not token.hidden and not seen_intro
        elif token.type == "paragraph_close":
            seen_intro = seen_intro or intro_open
            intro_open = False
        elif token.type == "table_open":
            headers = []
        elif token.type == "tr_open":
            column = 0
        elif token.type == "th_open":
            in_header_cell = True
        elif token.type in {"th_close", "td_close"}:
            in_header_cell = False
            column += 1
        elif token.type == "inline" and token.map is not None:
            first, last = token.map[0] + 1, token.map[1]
            if in_header_cell:
                headers.append(token.content)
            header = headers[column] if column < len(headers) and not in_header_cell else ""
            blocks.append(_Block(first, last, token.content, header, intro_open))
    return tuple(blocks)


def _sentence_bounds(content: str, start: int, end: int) -> tuple[int, int]:
    """Return the offsets of the sentence of `content` that holds the span at `start:end`."""
    low, high = 0, len(content)
    for boundary in _SENTENCE_BOUNDARY_RE.finditer(content):
        if boundary.end() <= start:
            low = boundary.end()
        elif boundary.start() >= end:
            high = boundary.start()
            break
    return low, high


def _scope_at(block: _Block, start: int, end: int) -> ClaimScope:
    low, high = _sentence_bounds(block.content, start, end)
    return ClaimScope(
        sentence=" ".join(block.content[low:high].split()),
        before=" ".join(block.content[low:start].rstrip("`").split()),
        after=block.content[end:high].lstrip("`"),
        header=block.header,
    )


def _locate(block: _Block, line_no: int, span: str) -> int | None:
    """Return the offset of `span` in `block`, from its line when the block has several."""
    content_lines = block.content.split("\n")
    relative = line_no - block.first
    hint = 0
    if 0 < relative < len(content_lines):
        hint = sum(len(line) + 1 for line in content_lines[:relative])
    for offset in (hint, 0):
        index = block.content.find(span, offset)
        if index >= 0:
            return index
    return None


class DocScope:
    """The sentences and table cells of one Markdown document (#10246)."""

    def __init__(self, text: str) -> None:
        self._lines = text.splitlines()
        self._by_line: dict[int, list[_Block]] = {}
        blocks = _parse_blocks(text)
        for block in blocks:
            for line_no in range(block.first, block.last + 1):
                self._by_line.setdefault(line_no, []).append(block)
        self.foreign_spans: frozenset[str] = self._spans_of_another_owner(blocks)

    def scope(self, line_no: int, span: str) -> ClaimScope:
        """Return the scope of `span` on `line_no`, or its whole line when no block holds it."""
        for block in self._by_line.get(line_no, ()):
            index = _locate(block, line_no, span)
            if index is not None:
                return _scope_at(block, index, index + len(span))
        line = self._lines[line_no - 1] if 1 <= line_no <= len(self._lines) else ""
        return ClaimScope(line.strip())

    @staticmethod
    def _spans_of_another_owner(blocks: tuple[_Block, ...]) -> frozenset[str]:
        """Return the code spans that the first paragraph gives to another repository."""
        intro = next((block for block in blocks if block.is_intro), None)
        if intro is None:
            return frozenset()
        owned: set[str] = set()
        for match in _CODE_SPAN_RE.finditer(intro.content):
            span = match.group(1).strip()
            scope = _scope_at(intro, match.start(1), match.end(1))
            if _OWNER_AFTER_RE.match(scope.until_next_span):
                owned.add(span)
        return frozenset(owned)


def is_pinned_to_commit(scope: ClaimScope) -> bool:
    """Whether the words after the span pin it to a commit, as in `docs/SRE.md` at commit <sha>."""
    return _COMMIT_PIN_RE.search(scope.until_next_span) is not None


def belongs_to_another_party(span: str, scope: ClaimScope, foreign_spans: frozenset[str]) -> bool:
    """Whether the sentence, the column header or the document says the span is a path of a caller,
    a consumer, another repository or an upstream product."""
    return (
        span in foreign_spans
        or _OWNER_AFTER_RE.match(scope.until_next_span) is not None
        or _PRODUCT_AFTER_RE.match(scope.after) is not None
        or _CALLER_OF_RE.search(scope.header) is not None
        or (
            _CALLER_SUBJECT_RE.match(scope.sentence) is not None
            and _LOCATIVE_BEFORE_RE.search(scope.before) is not None
        )
        or (
            _REPO_FIELD_RE.search(scope.sentence) is not None
            and _PATH_FIELD_RE.search(scope.sentence) is not None
        )
    )


__all__ = ["ClaimScope", "DocScope", "belongs_to_another_party", "is_pinned_to_commit"]
