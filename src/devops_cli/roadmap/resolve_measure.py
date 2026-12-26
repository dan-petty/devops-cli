"""The measures of the steward rows `resolve` (#4808) and `split` (#8307): the gold-set gate of a
live `resolve` run, and the useful share of the items that a row acted on.

**Gold-set gate.** A live run writes answers to GitHub, so it starts only when the score of the
last gold-set run passes: at least 52 of the 58 gold answers match, each of the 19 person steps
becomes a criterion, and each of the 10 owner questions gets a frame and no answer.
The score records how it was made, and the gate takes only the score of a live run of the model that
the task `refine` uses now (#11402). The score is a file of the data directory, or the packaged file
when there is none. With no file, 0 answers match and the gate refuses. The file also holds the
result of each case with the text and the sources of its answer, which the gate does not read
(#11650).

**Useful share.** An answered item is useful when its status changes or it closes within 7 days of
the answer. A split item is useful when a part gets a Status label other than `status/new`, or
closes, within 7 days of `split.filed_at`. A live run marks each item once, after its 7 days, and
counts it in `devops_cli_roadmap_row_useful_total` with the label `row`; the share of a row is its
useful count over all of its counts. One helper, `measure_useful`, holds the window and the
marking for the two rows.

Each run of a row starts both series of the row at zero, in `plan` mode too, so the alert rules
read a series before the row counts its first item (`start_useful_count`, #10049).
"""

from __future__ import annotations

import json
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import StrEnum
from pathlib import Path
from typing import TYPE_CHECKING, Final, Literal

from pydantic import BaseModel, ConfigDict, ValidationError

from devops_cli.config.constants import (
    CONST_ROADMAP_RESOLVE_GOLD_ANSWERS,
    CONST_ROADMAP_RESOLVE_GOLD_MIN_MATCHES,
    CONST_ROADMAP_RESOLVE_GOLD_OWNER_QUESTIONS,
    CONST_ROADMAP_RESOLVE_GOLD_P_STEPS,
    CONST_ROADMAP_RESOLVE_GOLD_SCORE_PATH,
    CONST_ROADMAP_USEFUL_DAYS,
)
from devops_cli.lang import MESSAGES
from devops_cli.roadmap.stores.store import (
    ChangeKind,
    ItemField,
    ResolveRecordKey,
    SplitRecordKey,
    family_prefix,
    field_label,
)
from devops_cli.telemetry.instruments import ROADMAP_ROW_USEFUL_TOTAL, emit, prime_counter

if TYPE_CHECKING:
    from devops_cli.roadmap.stores.store import Change, Item, RoadmapStore

_STATE_KINDS: Final[frozenset[ChangeKind]] = frozenset({ChangeKind.CLOSED, ChangeKind.REOPENED})
_LABEL_KINDS: Final[frozenset[ChangeKind]] = frozenset({ChangeKind.LABELED, ChangeKind.UNLABELED})
_PACKAGED_GOLD_SCORE_PATH: Final[Path] = Path(__file__).parent / "gold_score.json"


class GoldScoreProvenance(BaseModel):
    """How a gold-set score was made. A replay asks no model, so it names none. Each mark is
    optional here, so that the gate can name the mark that a file does not hold."""

    model_config = ConfigDict(frozen=True)

    mode: Literal["live", "replay"] | None = None
    model: str | None = None
    version: str | None = None
    time: datetime | None = None
    spend_usd: float = 0.0


class GoldCaseSource(BaseModel):
    """One source that an answer cites. `file` is the file that it reads, or None when it names
    none. `verified` tells if the source holds its quote at the base commit of the case."""

    model_config = ConfigDict(frozen=True)

    kind: str
    ref: str
    file: str | None
    quote: str
    verified: bool


class GoldCaseResult(BaseModel):
    """What a gold-set run did with one case. The case passes when `result` is `gold_class`, else
    `result` names what is wrong. `answer` is the text that the model gave, also when a check
    dropped it. `reason` is the reason of the match judge, or None when it did not compare the
    answer."""

    model_config = ConfigDict(frozen=True)

    name: str
    result: str
    gold_class: str
    gold_file: str | None = None
    answer_class: str | None = None
    answer: str | None = None
    sources: tuple[GoldCaseSource, ...] = ()
    reason: str | None = None


class GoldScore(BaseModel):
    """The score of one gold-set run: the matches and the size of each part of the gold set, how
    the run made it, and the result of each case that ended. `owner_failed` counts the owner
    questions that got no frame and no answer, because their answer run stopped or failed."""

    model_config = ConfigDict(frozen=True)

    matched: int
    p_step_matched: int
    owner_answered: int
    owner_failed: int = 0
    answers: int = CONST_ROADMAP_RESOLVE_GOLD_ANSWERS
    p_steps: int = CONST_ROADMAP_RESOLVE_GOLD_P_STEPS
    owner_questions: int = CONST_ROADMAP_RESOLVE_GOLD_OWNER_QUESTIONS
    provenance: GoldScoreProvenance = GoldScoreProvenance()
    cases: tuple[GoldCaseResult, ...] = ()


def answer_model_name() -> str:
    """The model of the task `refine`, which runs the answer step of `resolve`."""
    from devops_cli.config.settings import load_settings

    return load_settings().ai.for_task("refine").model


def _provenance_problem(mark: GoldScoreProvenance) -> str | None:
    """Why the gate does not take a score that was made as `mark` says, or None."""
    texts = MESSAGES.roadmap
    if mark.mode == "replay":
        return texts.resolve_gold_gate_replay
    for name in ("mode", "model", "version", "time"):
        if not getattr(mark, name):
            return texts.resolve_gold_gate_unmarked.format(field=name)
    configured = answer_model_name()
    if mark.model != configured:
        return texts.resolve_gold_gate_model.format(model=mark.model, configured=configured)
    return None


def gold_gate_problem(score: GoldScore | None) -> str | None:
    """Why `score` holds a live run, or None when it passes. No score is 0 matches. A score that
    no live run of the configured model made holds the run, whatever its counts are. A score of a
    gold set of another size holds the run too, so a smaller set cannot pass the bar."""
    texts = MESSAGES.roadmap
    if score is None:
        return texts.resolve_gold_gate.format(
            matched=0, answers=CONST_ROADMAP_RESOLVE_GOLD_ANSWERS, bar=_bar()
        )
    if (problem := _provenance_problem(score.provenance)) is not None:
        return problem
    sized = (
        score.answers == CONST_ROADMAP_RESOLVE_GOLD_ANSWERS
        and score.p_steps == CONST_ROADMAP_RESOLVE_GOLD_P_STEPS
        and score.owner_questions == CONST_ROADMAP_RESOLVE_GOLD_OWNER_QUESTIONS
    )
    passes = (
        sized
        and score.matched >= CONST_ROADMAP_RESOLVE_GOLD_MIN_MATCHES
        and score.p_step_matched == score.p_steps
        and score.owner_answered == 0
        and score.owner_failed == 0
    )
    if passes:
        return None
    return texts.resolve_gold_gate_score.format(
        matched=score.matched,
        answers=score.answers,
        p_step_matched=score.p_step_matched,
        p_steps=score.p_steps,
        owner_answered=score.owner_answered,
        owner_failed=score.owner_failed,
        owner_questions=score.owner_questions,
        bar=_bar(),
    )


def _bar() -> str:
    return MESSAGES.roadmap.resolve_gold_bar.format(
        min_matches=CONST_ROADMAP_RESOLVE_GOLD_MIN_MATCHES,
        answers=CONST_ROADMAP_RESOLVE_GOLD_ANSWERS,
        p_steps=CONST_ROADMAP_RESOLVE_GOLD_P_STEPS,
        owner_questions=CONST_ROADMAP_RESOLVE_GOLD_OWNER_QUESTIONS,
    )


def gold_score_path() -> Path:
    """The file of the score of the last gold-set run, in the data directory."""
    from devops_cli.core.repo import resolve_store_path

    return resolve_store_path(CONST_ROADMAP_RESOLVE_GOLD_SCORE_PATH)


def live_run_problem(
    path: Path | None = None,
    *,
    packaged_path: Path | None = None,
) -> str | None:
    """Why the gold-set score holds a live run, or None when it passes.

    Reads the data directory score at `path` (or `gold_score_path()`) first, then falls back to the
    packaged default score (`gold_score.json`). A file that is not a valid score holds the run, and
    the reason names the file and the error.
    """
    data_target = path or gold_score_path()
    if data_target.is_file():
        target = data_target
    else:
        package_target = packaged_path or _PACKAGED_GOLD_SCORE_PATH
        if not package_target.is_file():
            return gold_gate_problem(None)
        target = package_target
    try:
        score = GoldScore.model_validate_json(target.read_text(encoding="utf-8"))
    except ValidationError as exc:
        return MESSAGES.roadmap.resolve_gold_invalid.format(
            path=target, error=exc.errors()[0]["msg"]
        )
    return gold_gate_problem(score)


def useful_share(outcomes: Sequence[bool]) -> float | None:
    """The share of the answered items that changed state within 7 days, or None for none."""
    if not outcomes:
        return None
    return sum(outcomes) / len(outcomes)


def _is_state_change(change: Change) -> bool:
    if change.kind in _STATE_KINDS:
        return True
    status = family_prefix(ItemField.STATUS)
    return change.kind in _LABEL_KINDS and (change.label or "").lower().startswith(status)


def _split_part_numbers(item: Item) -> frozenset[int]:
    """The issue numbers of the parts that the split row filed for `item`."""
    try:
        entries = json.loads(item.job_record.get(SplitRecordKey.PARTS) or "[]")
    except ValueError:
        return frozenset()
    if not isinstance(entries, list):
        return frozenset()
    return frozenset(
        entry["number"]
        for entry in entries
        if isinstance(entry, dict) and isinstance(entry.get("number"), int)
    )


def _is_part_move(change: Change) -> bool:
    """Whether a part got a Status label other than the first `status/new`, or closed."""
    if change.kind is ChangeKind.CLOSED:
        return True
    label = (change.label or "").lower()
    return (
        change.kind is ChangeKind.LABELED
        and label.startswith(family_prefix(ItemField.STATUS))
        and label != field_label(ItemField.STATUS, "New")
    )


def _resolve_useful(item: Item, changes: Sequence[Change]) -> bool:
    return any(change.number == item.number and _is_state_change(change) for change in changes)


def _split_useful(item: Item, changes: Sequence[Change]) -> bool:
    parts = _split_part_numbers(item)
    return any(change.number in parts and _is_part_move(change) for change in changes)


class UsefulRow(StrEnum):
    """The steward rows that measure a useful share; the value is the `row` label of the count."""

    RESOLVE = "resolve"
    SPLIT = "split"


@dataclass(frozen=True)
class _RowMeasure:
    """What differs between the rows: the record key of the time the row acted, the key of the
    mark, and the test of the changes in the window."""

    acted_at: ResolveRecordKey | SplitRecordKey
    mark: ResolveRecordKey | SplitRecordKey
    useful: Callable[[Item, Sequence[Change]], bool]


_ROW_MEASURES: Final[dict[UsefulRow, _RowMeasure]] = {
    UsefulRow.RESOLVE: _RowMeasure(
        ResolveRecordKey.ANSWERED_AT, ResolveRecordKey.USEFUL, _resolve_useful
    ),
    UsefulRow.SPLIT: _RowMeasure(SplitRecordKey.FILED_AT, SplitRecordKey.USEFUL, _split_useful),
}


def _acted_at(item: Item, key: ResolveRecordKey | SplitRecordKey) -> datetime | None:
    raw = item.job_record.get(key)
    return datetime.fromisoformat(raw) if raw else None


def start_useful_count(row: UsefulRow) -> None:
    """Start the useful and not-useful series of `row` at zero. A `plan` run starts them too: a
    zero counts no item."""
    prime_counter(
        ROADMAP_ROW_USEFUL_TOTAL,
        [{"row": row.value, "useful": useful} for useful in ("true", "false")],
    )


def measure_useful(
    store: RoadmapStore,
    *,
    now: datetime,
    write: bool,
    row: UsefulRow = UsefulRow.RESOLVE,
) -> float | None:
    """The useful share of the items of `row` whose 7 days ended and that hold no mark yet, or
    None when no item is due. With `write`, each item gets its mark and one count with the label
    `row`."""
    start_useful_count(row)
    measure = _ROW_MEASURES[row]
    window = timedelta(days=CONST_ROADMAP_USEFUL_DAYS)
    due = [
        (item, at)
        for item in store.items()
        if item.job_record.get(measure.mark) is None
        and (at := _acted_at(item, measure.acted_at)) is not None
        and at + window <= now
    ]
    if not due:
        return None
    changes = store.changes_since(min(at for _, at in due))
    outcomes: list[bool] = []
    for item, at in due:
        useful = measure.useful(item, [c for c in changes if at < c.at <= at + window])
        outcomes.append(useful)
        if write:
            store.set_marks(item, {measure.mark: str(useful).lower()})
            emit(ROADMAP_ROW_USEFUL_TOTAL, 1, {"row": row.value, "useful": str(useful).lower()})
    return useful_share(outcomes)


__all__ = [
    "GoldCaseResult",
    "GoldCaseSource",
    "GoldScore",
    "GoldScoreProvenance",
    "UsefulRow",
    "answer_model_name",
    "gold_gate_problem",
    "gold_score_path",
    "live_run_problem",
    "measure_useful",
    "start_useful_count",
    "useful_share",
]
