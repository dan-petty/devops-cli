"""Helpers that wire `devops roadmap resolve` answers and frames into `refine` (#4806)."""

from __future__ import annotations

import json
import re
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, Final

from devops_cli.config.constants import (
    CONST_ROADMAP_RESOLVE_COMMENT_MARKER,
)
from devops_cli.lang import MESSAGES
from devops_cli.roadmap.body_hash import hash_text
from devops_cli.roadmap.owner_question import (
    OwnerQuestion,
    QuestionOption,
    frame_hash,
)
from devops_cli.roadmap.owner_question import (
    answer_of as question_answer_of,
)
from devops_cli.roadmap.stores.comment_registry import is_registered_job_comment
from devops_cli.roadmap.stores.store import (
    IssueComment,
    Item,
    RefineRecordKey,
    ResolveRecordKey,
    RoadmapStore,
    as_utc,
)
from devops_cli.roadmap.trust import is_person_comment, trusted_replies

_PATH_LINE_RE: Final[re.Pattern[str]] = re.compile(
    r"^(?P<path>[^\s:]+?)(?::(?P<start>\d+)(?:-(?P<end>\d+))?)?$"
)
_RESOLVE_ENTRY_LINE_RE: Final[re.Pattern[str]] = re.compile(
    r"^- \[(?P<cls>[^\]]+)\] (?P<result>[a-z_]+) \((?P<source>[^)]+)\)(?: \([^)]*\))?: (?P<text>.+)$"
)
_ANSWER_LINE_PREFIX: Final[str] = "  - Answer: "
_SOURCES_SPLIT: Final[str] = " Sources: "
_RULE_ISSUE_RE: Final[re.Pattern[str]] = re.compile(
    r"\b(?:by\s+the\s+rule\s+of|rule\s+of|analogy\s+(?:to|of))\s+#(?P<num>\d+)\b",
    re.IGNORECASE,
)
_BARE_ISSUE_RE: Final[re.Pattern[str]] = re.compile(r"#(?P<num>\d+)\b")
_ANSWERED_RESULTS: Final[frozenset[str]] = frozenset({"answered", "criterion"})
_PROPOSED_BY_RULE_RE: Final[re.Pattern[str]] = re.compile(r"\(proposed,\s*by the rule of #\d+\)")


def strip_analogy_mark(text: str) -> str:
    """Remove any trailing `(proposed, by the rule of #N)` mark from `text`."""
    return _PROPOSED_BY_RULE_RE.sub("", text)


def _safe_json_list(raw: str | None) -> list[dict[str, Any]]:
    if not raw:
        return []
    try:
        loaded = json.loads(raw)
    except json.JSONDecodeError:
        return []
    if not isinstance(loaded, list):
        return []
    return [entry for entry in loaded if isinstance(entry, dict)]


def latest_resolve_comment(comments: Sequence[IssueComment]) -> IssueComment | None:
    """Return the newest comment carrying `CONST_ROADMAP_RESOLVE_COMMENT_MARKER`, or None."""
    marked = [c for c in comments if CONST_ROADMAP_RESOLVE_COMMENT_MARKER in c.body]
    return marked[-1] if marked else None


def _parse_comment_answers(comment_body: str | None) -> dict[str, tuple[str, tuple[str, ...]]]:
    """Extract `{question_hash: (answer_text, sources)}` from a `resolve` summary comment."""
    if not comment_body:
        return {}
    by_hash: dict[str, tuple[str, tuple[str, ...]]] = {}
    current_q: str | None = None
    for line in comment_body.splitlines():
        if matched := _RESOLVE_ENTRY_LINE_RE.match(line):
            current_q = matched.group("text").strip()
            continue
        if current_q and line.startswith(_ANSWER_LINE_PREFIX):
            body_part = line.removeprefix(_ANSWER_LINE_PREFIX)
            sources: tuple[str, ...] = ()
            if _SOURCES_SPLIT in body_part:
                ans_text, src_part = body_part.rsplit(_SOURCES_SPLIT, 1)
                sources = tuple(
                    part.strip().strip("`")
                    for part in src_part.split(",")
                    if part.strip().strip("`")
                )
            else:
                ans_text = body_part
            by_hash[hash_text(current_q)] = (ans_text.strip(), sources)
            current_q = None
            continue
        if line.strip():
            current_q = None
    return by_hash


def _extract_source_refs(raw_sources: Any) -> tuple[str, ...]:
    refs: list[str] = []
    if not isinstance(raw_sources, list):
        return ()
    for item in raw_sources:
        if isinstance(item, str) and item.strip():
            refs.append(item.strip())
        elif isinstance(item, Mapping):
            ref = item.get("ref")
            if isinstance(ref, str) and ref.strip():
                refs.append(ref.strip())
    return tuple(dict.fromkeys(refs))


def _extract_source_quote(raw_sources: Any) -> str | None:
    if not isinstance(raw_sources, list):
        return None
    for item in raw_sources:
        if isinstance(item, Mapping):
            quote = item.get("quote")
            if isinstance(quote, str) and quote.strip():
                return quote.strip()
    return None


def _extract_rule_issue(entry: Mapping[str, Any], answer_text: str | None) -> int | None:
    raw = entry.get("rule_issue")
    if isinstance(raw, int) and raw > 0:
        return raw
    if isinstance(raw, str) and raw.strip().lstrip("#").isdecimal():
        return int(raw.strip().lstrip("#"))
    if answer_text:
        if matched := _RULE_ISSUE_RE.search(answer_text):
            return int(matched.group("num"))
        if bare := _BARE_ISSUE_RE.search(answer_text):
            return int(bare.group("num"))
    return None


def _resolve_owner_frame_hash(question: str) -> str:
    """Compute the deterministic `OwnerQuestion.hash` emitted by `resolve_answer` (#4808)."""
    texts = MESSAGES.roadmap
    return OwnerQuestion(
        marker=CONST_ROADMAP_RESOLVE_COMMENT_MARKER,
        question=question,
        options=tuple(
            QuestionOption(text=text, result=result)
            for text, result in texts.resolve_owner_question_options.items()
        ),
        recommendation=texts.resolve_owner_question_recommendation,
        evidence=("https://github.com/dan-petty/devops-cli/issues/1",),
    ).hash


@dataclass(frozen=True)
class ResolvedAnswerEntry:
    """One parsed entry from `resolve.answers` combined with comment details when present."""

    question_hash: str
    text: str
    question_class: str
    result: str
    answer_class: str | None = None
    answer: str | None = None
    quote: str | None = None
    rule_issue: int | None = None
    sources: tuple[str, ...] = ()

    @property
    def is_answered(self) -> bool:
        """Whether `resolve` produced a usable answer or P_STEP criterion for this question."""
        if self.result:
            return self.result in _ANSWERED_RESULTS
        return bool(self.answer) or self.question_class == "P_STEP"

    @property
    def is_p_step(self) -> bool:
        """Whether this resolved question represents a post-merge `P_STEP` requirement."""
        return self.question_class == "P_STEP" or self.result == "criterion"


@dataclass(frozen=True)
class ResolvedOwnerFrame:
    """One `OWNER` frame entry recorded by `resolve` in `resolve.owner_asked` or `resolve.answers`."""

    question_hash: str
    text: str
    frame_hash: str | None = None
    frame_item: int | None = None
    inline_answer: str | None = None
    inline_frame: str | None = None


@dataclass(frozen=True)
class ResolvedInputs:
    """Parsed `resolve` state for one item at refine time."""

    answers_hash: str | None = None
    record: dict[str, str] = field(default_factory=dict)
    raw_answers: tuple[dict[str, Any], ...] = ()
    raw_owner_asked: tuple[dict[str, Any], ...] = ()
    answers: tuple[ResolvedAnswerEntry, ...] = ()
    owner_frames: tuple[ResolvedOwnerFrame, ...] = ()
    latest_comment: str | None = None
    answered_hashes: frozenset[str] = field(default_factory=frozenset)
    has_p_step: bool = False

    def entry_for_question(self, question: str) -> ResolvedAnswerEntry | None:
        """Look up the resolve entry matching `question` by hash, if any."""
        q_hash = hash_text(question.strip())
        for entry in self.answers:
            if entry.question_hash == q_hash:
                return entry
        return None


def parse_resolve_inputs(item: Item, comments: Sequence[IssueComment] = ()) -> ResolvedInputs:
    """Parse resolve job record fields and the newest resolve comment for `item`."""
    record = {
        key.value: value
        for key in ResolveRecordKey
        if (value := item.job_record.get(key)) is not None
    }
    latest = latest_resolve_comment(comments)
    comment_body = latest.body if latest is not None else None
    comment_answers = _parse_comment_answers(comment_body)

    raw_answers = _safe_json_list(item.job_record.get(ResolveRecordKey.ANSWERS))
    raw_owner = _safe_json_list(item.job_record.get(ResolveRecordKey.OWNER_ASKED))

    parsed_entries: list[ResolvedAnswerEntry] = []
    owner_frames: list[ResolvedOwnerFrame] = []

    for raw in raw_answers:
        text = str(raw.get("text") or "").strip()
        q_hash = str(raw.get("question_hash") or (hash_text(text) if text else "")).strip()
        q_class = str(raw.get("class") or "").strip()
        result = str(raw.get("result") or "").strip()
        comment_ans, comment_srcs = comment_answers.get(q_hash, (None, ()))
        ans_raw = raw.get("answer")
        ans_text = (
            str(ans_raw).strip() if isinstance(ans_raw, str) and ans_raw.strip() else comment_ans
        )
        quote_raw = raw.get("quote")
        quote = (
            quote_raw.strip()
            if isinstance(quote_raw, str) and quote_raw.strip()
            else _extract_source_quote(raw.get("sources"))
        )
        sources = _extract_source_refs(raw.get("sources")) or comment_srcs
        rule_issue = _extract_rule_issue(raw, ans_text)
        entry = ResolvedAnswerEntry(
            question_hash=q_hash,
            text=text,
            question_class=q_class,
            result=result,
            answer_class=str(raw.get("answer_class")) if raw.get("answer_class") else None,
            answer=ans_text,
            quote=quote,
            rule_issue=rule_issue,
            sources=sources,
        )
        parsed_entries.append(entry)
        if result == "framed":
            owner_frames.append(_to_owner_frame(raw, text, q_hash))

    for raw in raw_owner:
        text = str(raw.get("text") or "").strip()
        q_hash = str(raw.get("question_hash") or (hash_text(text) if text else "")).strip()
        owner_frames.append(_to_owner_frame(raw, text, q_hash))

    answered_hashes = frozenset(
        entry.question_hash for entry in parsed_entries if entry.is_answered and entry.question_hash
    )
    has_p_step = any(entry.is_p_step for entry in parsed_entries)

    return ResolvedInputs(
        answers_hash=item.job_record.get(ResolveRecordKey.ANSWERS_HASH),
        record=record,
        raw_answers=tuple(raw_answers),
        raw_owner_asked=tuple(raw_owner),
        answers=tuple(parsed_entries),
        owner_frames=tuple(owner_frames),
        latest_comment=comment_body,
        answered_hashes=answered_hashes,
        has_p_step=has_p_step,
    )


def _to_owner_frame(raw: Mapping[str, Any], text: str, q_hash: str) -> ResolvedOwnerFrame:
    fhash_raw = raw.get("frame_hash") or raw.get("hash")
    fhash = str(fhash_raw).strip() if isinstance(fhash_raw, str) and fhash_raw.strip() else None
    fitem_raw = raw.get("frame_item") or raw.get("holder")
    fitem = (
        int(fitem_raw)
        if isinstance(fitem_raw, int)
        else (int(fitem_raw) if isinstance(fitem_raw, str) and fitem_raw.isdecimal() else None)
    )
    ans_raw = raw.get("answer")
    frame_url = raw.get("frame")
    return ResolvedOwnerFrame(
        question_hash=q_hash,
        text=text,
        frame_hash=fhash,
        frame_item=fitem,
        inline_answer=str(ans_raw).strip()
        if isinstance(ans_raw, str) and ans_raw.strip()
        else None,
        inline_frame=str(frame_url).strip()
        if isinstance(frame_url, str) and frame_url.strip()
        else None,
    )


def resolved_request(
    item: Item, comments: Sequence[IssueComment], resolved: ResolvedInputs | None = None
) -> dict[str, Any] | None:
    """Build the `resolved` request entry beside `alternatives`, or None when absent (#4806)."""
    parsed = resolved if resolved is not None else parse_resolve_inputs(item, comments)
    if not parsed.record and parsed.latest_comment is None:
        return None
    return {
        "record": parsed.record,
        "answers_hash": parsed.answers_hash,
        "answers": list(parsed.raw_answers),
        "owner_asked": list(parsed.raw_owner_asked),
        "comment": parsed.latest_comment,
    }


def resolve_answers_hash_of(item: Item) -> str | None:
    """Current `resolve.answers_hash` (or digest of `resolve.answers` when tracking change)."""
    explicit = item.job_record.get(ResolveRecordKey.ANSWERS_HASH)
    if explicit:
        return explicit
    if RefineRecordKey.RESOLVE_ANSWERS_HASH in item.job_record and (
        raw := item.job_record.get(ResolveRecordKey.ANSWERS)
    ):
        return hash_text(raw)
    return None


def resolve_answers_changed(item: Item) -> bool:
    """Whether `resolve.answers_hash` differs from the hash recorded by refine's last round."""
    current = resolve_answers_hash_of(item)
    if not current:
        return False
    return current != item.job_record.get(RefineRecordKey.RESOLVE_ANSWERS_HASH)


def resolve_owner_frame_reply(
    store: RoadmapStore,
    item: Item,
    *,
    frames: Mapping[str, Item],
    actor: str | None,
    comments_on: Callable[[int], list[IssueComment]],
) -> tuple[str, str, datetime, str, str] | None:
    """Find a trusted owner reply to a `resolve` `OWNER` frame covering `item`.

    Returns `(question_text, answer_text, reply_at, frame_url, question_hash)` or None.
    """
    item_comments = comments_on(item.number)
    parsed = parse_resolve_inputs(item, item_comments)
    if not parsed.owner_frames:
        return None

    item_frame_hashes = [
        fh
        for comment in item_comments
        if CONST_ROADMAP_RESOLVE_COMMENT_MARKER in comment.body
        and (fh := frame_hash(comment.body)) is not None
    ]

    for owner_frame in parsed.owner_frames:
        candidates: list[str] = []
        if owner_frame.frame_hash:
            candidates.append(owner_frame.frame_hash)
        if owner_frame.text:
            candidates.append(_resolve_owner_frame_hash(owner_frame.text))
        candidates.extend(item_frame_hashes)
        unique_hashes = tuple(dict.fromkeys(h for h in candidates if h))

        for candidate_hash in unique_hashes:
            holder = (
                frames.get(candidate_hash)
                or (
                    store.item(owner_frame.frame_item)
                    if owner_frame.frame_item is not None and hasattr(store, "item")
                    else None
                )
                or item
            )
            holder_comments = (
                item_comments
                if holder.number == item.number
                else trusted_replies(store.comments_on(holder.number))
            )
            reply = question_answer_of(holder_comments, candidate_hash, actor=actor)
            if reply is not None:
                return (
                    owner_frame.text,
                    reply.body,
                    as_utc(reply.created_at),
                    holder.url,
                    owner_frame.question_hash,
                )

        if owner_frame.inline_answer:
            return (
                owner_frame.text,
                owner_frame.inline_answer,
                datetime.now(as_utc(item.updated_at).tzinfo)
                if item.updated_at is not None
                else as_utc(datetime.fromisoformat("1970-01-01T00:00:00+00:00")),
                owner_frame.inline_frame or item.url,
                owner_frame.question_hash,
            )

    return None


def _text_holds_quote(text: str, quote: str) -> bool:
    normalized_quote = " ".join(quote.split())
    if not normalized_quote:
        return False
    return normalized_quote in " ".join(text.split())


def _path_source_holds_quote(
    src: str,
    stripped_quote: str,
    *,
    read_git_file: Callable[[Path, str, str], str | None],
    source: Path,
    sha: str,
) -> str | None:
    matched = _PATH_LINE_RE.match(src.strip())
    if matched is None:
        return None
    path = matched.group("path")
    if path.startswith("/") or ".." in Path(path).parts:
        return None
    content = read_git_file(source, sha, path)
    if content is None:
        return None
    start_s = matched.group("start")
    end_s = matched.group("end")
    if start_s is None:
        return src.strip() if _text_holds_quote(content, stripped_quote) else None
    lines = content.splitlines()
    start = max(1, int(start_s))
    end = min(len(lines), int(end_s) if end_s else start)
    target = "\n".join(lines[start - 1 : end]) if start <= end else ""
    return src.strip() if _text_holds_quote(target, stripped_quote) else None


def _comment_holds_quote(comment: IssueComment, stripped_quote: str) -> str | None:
    if is_registered_job_comment(comment.body):
        return None
    if not is_person_comment(comment, None):
        return None
    if not _text_holds_quote(comment.body, stripped_quote):
        return None
    return comment.url or f"comment:{comment.id}"


def verify_resolve_quote(
    quote: str | None,
    sources: Sequence[str],
    *,
    read_git_file: Callable[[Path, str, str], str | None],
    source: Path,
    sha: str,
    comments: Sequence[IssueComment],
) -> tuple[str, str] | None:
    """Verify `quote` matches a tracked file at `(source, sha)` or a trusted author comment.

    Returns `(verified_source_ref, verified_quote)` or None.
    """
    stripped_quote = (quote or "").strip()
    if not stripped_quote:
        return None
    for src in sources:
        if matched_ref := _path_source_holds_quote(
            src, stripped_quote, read_git_file=read_git_file, source=source, sha=sha
        ):
            return matched_ref, stripped_quote
    for comment in comments:
        if comment_ref := _comment_holds_quote(comment, stripped_quote):
            return comment_ref, stripped_quote
    return None
