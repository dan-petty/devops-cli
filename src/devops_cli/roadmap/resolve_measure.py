"""The measures of the answer step of `devops roadmap resolve` (#4808): the gold-set gate of a live
run, and the useful share of the answers.

**Gold-set gate.** A live run writes answers to GitHub, so it starts only when the score of the
last gold-set run passes: at least 52 of the 58 gold answers match in class and source, each of the
19 person steps becomes a criterion, and none of the 10 owner questions gets an answer. The score
is a file of the data directory. With no file, 0 answers match and the gate refuses.

**Useful share.** An answered item is useful when its status changes or it closes within 7 days of
the answer. A live run marks each answered item once, after its 7 days, and counts it in
`devops_cli_roadmap_resolve_useful_total`; the share is the useful count over all of them.
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import datetime, timedelta
from pathlib import Path
from typing import TYPE_CHECKING, Final

from pydantic import BaseModel, ConfigDict, ValidationError

from devops_cli.config.constants import (
    CONST_ROADMAP_RESOLVE_GOLD_ANSWERS,
    CONST_ROADMAP_RESOLVE_GOLD_MIN_MATCHES,
    CONST_ROADMAP_RESOLVE_GOLD_OWNER_QUESTIONS,
    CONST_ROADMAP_RESOLVE_GOLD_P_STEPS,
    CONST_ROADMAP_RESOLVE_GOLD_SCORE_PATH,
    CONST_ROADMAP_RESOLVE_USEFUL_DAYS,
)
from devops_cli.lang import MESSAGES
from devops_cli.roadmap.stores.store import (
    ChangeKind,
    ItemField,
    ResolveRecordKey,
    family_prefix,
)
from devops_cli.telemetry.instruments import ROADMAP_RESOLVE_USEFUL_TOTAL, emit

if TYPE_CHECKING:
    from devops_cli.roadmap.stores.store import Change, Item, RoadmapStore

_STATE_KINDS: Final[frozenset[ChangeKind]] = frozenset({ChangeKind.CLOSED, ChangeKind.REOPENED})
_LABEL_KINDS: Final[frozenset[ChangeKind]] = frozenset({ChangeKind.LABELED, ChangeKind.UNLABELED})
_PACKAGED_GOLD_SCORE_PATH: Final[Path] = Path(__file__).parent / "gold_score.json"


class GoldScore(BaseModel):
    """The score of one gold-set run: the matches and the size of each part of the gold set."""

    model_config = ConfigDict(frozen=True)

    matched: int
    p_step_matched: int
    owner_answered: int
    answers: int = CONST_ROADMAP_RESOLVE_GOLD_ANSWERS
    p_steps: int = CONST_ROADMAP_RESOLVE_GOLD_P_STEPS
    owner_questions: int = CONST_ROADMAP_RESOLVE_GOLD_OWNER_QUESTIONS


def gold_gate_problem(score: GoldScore | None) -> str | None:
    """Why `score` holds a live run, or None when it passes. No score is 0 matches. A score of a
    gold set of another size holds the run too, so a smaller set cannot pass the bar."""
    texts = MESSAGES.roadmap
    if score is None:
        return texts.resolve_gold_gate.format(
            matched=0, answers=CONST_ROADMAP_RESOLVE_GOLD_ANSWERS, bar=_bar()
        )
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
    )
    if passes:
        return None
    return texts.resolve_gold_gate_score.format(
        matched=score.matched,
        answers=score.answers,
        p_step_matched=score.p_step_matched,
        p_steps=score.p_steps,
        owner_answered=score.owner_answered,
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


def _answered_at(item: Item) -> datetime | None:
    raw = item.job_record.get(ResolveRecordKey.ANSWERED_AT)
    return datetime.fromisoformat(raw) if raw else None


def measure_useful(store: RoadmapStore, *, now: datetime, write: bool) -> float | None:
    """The useful share of the answered items whose 7 days ended and that hold no mark yet, or None
    when no item is due. With `write`, each item gets its mark and one count."""
    window = timedelta(days=CONST_ROADMAP_RESOLVE_USEFUL_DAYS)
    due = [
        (item, at)
        for item in store.items()
        if item.job_record.get(ResolveRecordKey.USEFUL) is None
        and (at := _answered_at(item)) is not None
        and at + window <= now
    ]
    if not due:
        return None
    changes = store.changes_since(min(at for _, at in due))
    outcomes: list[bool] = []
    for item, at in due:
        useful = any(
            change.number == item.number and at < change.at <= at + window
            for change in changes
            if _is_state_change(change)
        )
        outcomes.append(useful)
        if write:
            store.set_marks(item, {ResolveRecordKey.USEFUL: str(useful).lower()})
            emit(ROADMAP_RESOLVE_USEFUL_TOTAL, 1, {"useful": str(useful).lower()})
    return useful_share(outcomes)


__all__ = [
    "GoldScore",
    "gold_gate_problem",
    "gold_score_path",
    "live_run_problem",
    "measure_useful",
    "useful_share",
]
