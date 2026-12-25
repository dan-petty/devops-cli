"""The roadmap step `watch`: one pure function gives the verdict of a pull request, and the step
reads the pull request once and gives that verdict (ADR 0049; #5021, #8502)."""

from __future__ import annotations

import json
import logging
import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from enum import StrEnum
from typing import Any, Final

from devops_cli.config.constants import (
    CONST_CI_TEST_JOB_NAME,
    CONST_ROADMAP_TRUSTED_AUTHORS,
    CONST_ROADMAP_WATCH_MAX_DRAFT_CYCLES,
)
from devops_cli.config.settings import load_settings
from devops_cli.github.check_verdict import CheckBucket, CheckVerdictSummary, PRCheckItem
from devops_cli.github.merge_readiness import merge_conflict
from devops_cli.github.pr_threads import ReviewThread
from devops_cli.github.review_records import ReviewRecordsSummary, open_defect_lenses
from devops_cli.github.session import get_github_session
from devops_cli.roadmap.claim import claim_labels
from devops_cli.roadmap.failure import (
    FailureClass,
    FailureEvidence,
    classify_failure,
)
from devops_cli.roadmap.pr_verdict import VERDICT_LABEL_NAMES
from devops_cli.roadmap.steps.review_state import MERGEABLE_LABEL, ReviewNext
from devops_cli.roadmap.stores.store import WatchRecordKey

logger = logging.getLogger(__name__)

# Pattern for skip-ci in commit message (Owner decision 2026-11-13 / #5482 Phase 3)
_SKIP_CI_RE = re.compile(r"\[(?:skip ci|ci skip)\]", re.IGNORECASE)

# The classes of a failed check that a fix-checks unit takes (ADR 0049; #5027). A
# `ci_infra` failure, such as a failed `Semantic PR title`, gets no unit.
FIX_CHECK_CLASSES: Final[frozenset[FailureClass]] = frozenset(
    {FailureClass.TEST, FailureClass.LINT, FailureClass.TYPES, FailureClass.PLAN_DEFECT}
)

# The gate checks that only join other checks (#11652). A failed gate fails together with the
# check that it joins, so the row ignores it when another failed check is on the same head.
_JOIN_GATE_CHECKS: Final[frozenset[str]] = frozenset({"CI gate"})


class PRVerdict(StrEnum):
    """The verdict of watching a pull request."""

    PENDING = "pending"
    READY = "ready"
    FAILED = "failed"
    CONFLICT = "conflict"
    BEHIND = "behind"
    THREADS = "threads"
    MERGED = "merged"
    CLOSED = "closed"
    HEAD_MOVED = "head_moved"


class DueStep(StrEnum):
    """The due steps that a pull request verdict routes to (#5024, #5505)."""

    READY = "ready"
    DRAFT = "draft"
    STOP = "stop"
    FIX_CHECKS = "fix_checks"
    FIX_CONFLICT = "fix_conflict"
    STATUS_SYNC = "status_sync"
    CLEANUP = "cleanup"


@dataclass(frozen=True)
class WatchVerdict:
    """The outcome of the verdict function."""

    verdict: PRVerdict
    check: str | None = None
    failure_class: FailureClass | str | None = None
    reason: str = ""

    def to_json(self) -> str:
        """JSON serialization for CLI output."""
        return json.dumps(
            {
                "verdict": self.verdict.value,
                "check": self.check,
                "failure_class": (
                    self.failure_class.value
                    if isinstance(self.failure_class, FailureClass)
                    else self.failure_class
                ),
                "reason": self.reason,
            }
        )


@dataclass(frozen=True)
class WatchState:
    """The facts of a pull request that `verdict` reads."""

    pull: int
    head_sha: str
    state: str = "open"
    merged: bool = False
    draft: bool = False
    base_ref: str = "main"
    mergeable: bool | None = True
    mergeable_state: str = "clean"
    expected_head: str | None = None
    commit_message: str | None = None
    checks: CheckVerdictSummary | Sequence[PRCheckItem] | None = None
    unresolved_threads: int | Sequence[ReviewThread] = 0
    author: str = ""
    author_association: str = ""
    is_cross_repository: bool = False
    is_bot: bool = False
    is_plan: bool = False
    has_live_unit: bool = False
    labels: tuple[str, ...] = ()
    # The hand-off of a delivery draft (#6559): the pull request is the draft of `implement.pr`
    # that the ready path takes (`takes_ready_path`) or that a retry gave back with a failed check
    # (#11284), with no owner label; mode `on` lets a fix-checks unit repair; the checks of the
    # head whose unit ended with no repair; and the pull request is the `implement.pr` of an item
    # that holds a stop, which a person owns until `implement: retry`.
    delivery: bool = False
    repairs: bool = False
    ended_checks: frozenset[str] = frozenset()
    stopped: bool = False
    claimed: bool = False
    conflict_repairs: bool = False
    conflict_ended: bool = False
    review_head: str = ""
    # What the head needs next where the two reviews gate the ready mark (`review_next`, #5521), or
    # None where they do not: a mode other than `on`, a claimed item, or an author that is not the
    # App.
    review: ReviewNext | None = None
    draft_cycles: int = 0
    required_checks: frozenset[str] | None = None
    # The first author of the head branch that is not the App, from `branch_person_author`
    # (#11293). None when the branch holds no commit by a person, or when the row reads no branch.
    branch_author: str | None = None
    # The review records of the head, read from the pull request comments (#11455). None when the
    # row reads no record, as in the pure tests that give no record.
    review_records: ReviewRecordsSummary | None = None

    @property
    def bot(self) -> bool:
        """Whether this pull request was created by the Service or App bot."""
        if self.is_bot:
            return True
        return is_app_bot_author(self.author)

    @property
    def conflict_trusted(self) -> bool:
        """Whether this same-repo pull request comes from a trusted author or a bot."""
        if self.is_cross_repository:
            return False
        return (
            self.bot
            or self.author_association in CONST_ROADMAP_TRUSTED_AUTHORS
            or self.author.endswith("[bot]")
        )


_MAX_CYCLE_ENTRIES: Final[int] = 8


def is_app_bot_author(author: str) -> bool:
    """Whether `author` matches the configured App bot login (#5505).

    When `service.github_app.slug` is configured, matches `<slug>[bot]`, `<slug>`, or
    `app/<slug>`. Without a configured slug (such as unconfigured tests), matches standard bot
    suffixes or `devops-cli-service`.
    """
    if not author:
        return False
    app = load_settings().service.github_app
    if app.slug:
        return author in {app.bot_login, app.slug, f"app/{app.slug}"}
    return author.endswith("[bot]") or author.startswith("app/") or author == "devops-cli-service"


def _read_cycle_map(raw: str | None) -> dict[str, int]:
    """Parse stored per-pull draft cycle counts from `watch.cycles`."""
    if not raw:
        return {}
    stripped = raw.strip()
    if not stripped:
        return {}
    if stripped.isdigit():
        return {}
    try:
        parsed = json.loads(stripped)
    except ValueError:
        return {}
    if not isinstance(parsed, dict):
        return {}
    out: dict[str, int] = {}
    for key, val in parsed.items():
        if isinstance(val, int) and not isinstance(val, bool) and val >= 0:
            out[str(key)] = val
    return out


def watch_cycles(record: Mapping[Any, Any], pull: int) -> int:
    """Return the recorded draft cycle count for `pull` from `watch.cycles` (#5505)."""
    raw = record.get(WatchRecordKey.CYCLES)
    if not raw:
        return 0
    stripped = str(raw).strip()
    if stripped.isdigit():
        return int(stripped)
    return _read_cycle_map(stripped).get(str(pull), 0)


def increment_watch_cycles(record: Mapping[Any, Any], pull: int) -> str:
    """Return updated `watch.cycles` JSON with `pull`'s cycle count incremented by 1 (#5505)."""
    counts = _read_cycle_map(record.get(WatchRecordKey.CYCLES))
    counts[str(pull)] = watch_cycles(record, pull) + 1
    bounded = dict(list(counts.items())[-_MAX_CYCLE_ENTRIES:])
    return json.dumps(bounded, sort_keys=True)


def _first_failure(failing: Sequence[PRCheckItem]) -> PRCheckItem:
    """The failed check whose log holds the cause. The join check `Tests & Coverage` fails when a
    test shard failed, and its log holds no test output (#3050). A failed shard check is the one
    to read then."""
    shard_prefix = f"{CONST_CI_TEST_JOB_NAME} (shard "
    for check in failing:
        if check.name.startswith(shard_prefix):
            return check
    return failing[0]


def _lifecycle_verdict(state: WatchState) -> WatchVerdict | None:
    """Judge pull request lifecycle states (merged, closed, conflict, behind, head moved)."""
    if state.expected_head and state.head_sha and state.head_sha != state.expected_head:
        return WatchVerdict(
            verdict=PRVerdict.HEAD_MOVED,
            reason=(
                f"PR #{state.pull} head {state.head_sha[:12]} does not match "
                f"expected head {state.expected_head[:12]}."
            ),
        )

    if state.merged or state.state.lower() == "merged":
        return WatchVerdict(verdict=PRVerdict.MERGED, reason=f"PR #{state.pull} is merged.")

    if state.state.lower() == "closed":
        return WatchVerdict(
            verdict=PRVerdict.CLOSED, reason=f"PR #{state.pull} is closed without being merged."
        )

    if merge_conflict(state.mergeable, state.mergeable_state):
        return WatchVerdict(
            verdict=PRVerdict.CONFLICT,
            reason=f"PR #{state.pull} has merge conflicts with base branch '{state.base_ref}'.",
        )

    if state.mergeable_state.lower() == "behind":
        return WatchVerdict(
            verdict=PRVerdict.BEHIND,
            reason=f"PR #{state.pull} is behind base branch '{state.base_ref}'.",
        )

    return None


def _check_items(state: WatchState) -> Sequence[PRCheckItem]:
    if state.checks is None:
        return ()
    return state.checks.items if isinstance(state.checks, CheckVerdictSummary) else state.checks


def _without_join_gates(checks: Sequence[PRCheckItem]) -> Sequence[PRCheckItem]:
    """`checks` without the join gates of `_JOIN_GATE_CHECKS`, or `checks` itself when that leaves
    none: a failed gate that is the only failed check keeps its path (#11652)."""
    kept = [check for check in checks if check.name not in _JOIN_GATE_CHECKS]
    return kept or checks


def fix_checks_check(state: WatchState) -> str | None:
    """The check of the fix-checks unit of `state` (#5027): the failed check whose log holds the
    cause, a shard of `Tests & Coverage` first (`_first_failure`), when the class of its name is
    one of `FIX_CHECK_CLASSES`. A failed check of another class, such as `ci_infra`, does not hide
    it and the join gates do not hide it (#11652). None when no failed check has a class in
    `FIX_CHECK_CLASSES`. A cancelled check is no failure of the code, so it gives no unit. The
    watch row reads no log, so the class comes from the name, as the verdict reads it."""
    failed = _without_join_gates(
        [check for check in _check_items(state) if check.bucket is CheckBucket.FAIL]
    )
    fixable = [
        check
        for check in failed
        if classify_failure(FailureEvidence(check=check.name)) in FIX_CHECK_CLASSES
    ]
    if not fixable:
        return None
    return _first_failure(fixable).name


def repair_owner(state: WatchState) -> str | None:
    """The check of a delivery draft that a fix-checks unit owns (#6559): the check that
    `fix_checks_check` names, when mode `on` lets a unit repair (`repairs`) and the unit of the
    head and the check has not ended with no repair (`ended_checks`). None when no unit owns a
    failed check: then no actor takes the draft."""
    check = fix_checks_check(state)
    if check is None or not state.repairs or check in state.ended_checks:
        return None
    return check


def unrepaired_check(state: WatchState) -> str | None:
    """The check of a delivery draft that no actor repairs (#6559): the check that
    `fix_checks_check` names when no unit owns it (`repair_owner`), else the first failed or
    cancelled check (`_first_failure`) other than a join gate beside another failed or cancelled
    check (#11652). None when no check failed or was cancelled, when a unit owns the check, or when
    GitHub could not say how the checks ended: a later read may say."""
    if isinstance(state.checks, CheckVerdictSummary) and state.checks.unread_reason:
        return None
    if repair_owner(state) is not None:
        return None
    if (named := fix_checks_check(state)) is not None:
        return named
    ended = _without_join_gates(
        [c for c in _check_items(state) if c.bucket in (CheckBucket.FAIL, CheckBucket.CANCEL)]
    )
    return _first_failure(ended).name if ended else None


def retry_check(state: WatchState) -> str | None:
    """The check of a delivery draft that gets its one new try (#11599, #11652): the first failed
    check of class `ci_infra`, or the check that `unrepaired_check` names when it is in the
    `CANCEL` bucket and no check failed. The join gates do not hide the cause (#11652). None when
    a failed check has a class in `FIX_CHECK_CLASSES`: that check keeps the fix-checks path. None
    also for a check set that GitHub could not read, for a pull request that is not a drafted
    delivery draft, and for a verdict other than `FAILED`: a conflict keeps the conflict path and
    a check that GitHub could not read waits."""
    if not (state.delivery and state.draft and not state.is_cross_repository):
        return None
    if isinstance(state.checks, CheckVerdictSummary) and state.checks.unread_reason:
        return None
    found = verdict(state)
    if found is None or found.verdict is not PRVerdict.FAILED:
        return None
    items = _check_items(state)
    failed = _without_join_gates([check for check in items if check.bucket is CheckBucket.FAIL])
    if failed:
        classes = [classify_failure(FailureEvidence(check=check.name)) for check in failed]
        if any(klass in FIX_CHECK_CLASSES for klass in classes):
            return None
        infra = [
            check
            for check, klass in zip(failed, classes, strict=True)
            if klass is FailureClass.CI_INFRA
        ]
        return _first_failure(infra).name if infra else None
    check = unrepaired_check(state)
    if check is None:
        return None
    if not any(item.name == check and item.bucket is CheckBucket.CANCEL for item in items):
        return None
    return check


def _checks_verdict(state: WatchState) -> WatchVerdict:
    """Judge check runs and review threads on a settled commit."""
    # A poll that reads no check is PENDING (#4927).
    if state.checks is None:
        return WatchVerdict(
            verdict=PRVerdict.PENDING, reason=f"PR #{state.pull} has no check runs reported yet."
        )

    items: Sequence[PRCheckItem] = (
        state.checks.items if isinstance(state.checks, CheckVerdictSummary) else state.checks
    )
    if not items:
        return WatchVerdict(
            verdict=PRVerdict.PENDING, reason=f"PR #{state.pull} has no check runs reported yet."
        )

    if isinstance(state.checks, CheckVerdictSummary) and state.checks.unread_reason:
        return WatchVerdict(
            verdict=PRVerdict.FAILED,
            failure_class=FailureClass.CI_INFRA,
            reason=state.checks.unread_reason,
        )

    failing = _without_join_gates(
        [c for c in items if c.bucket in (CheckBucket.FAIL, CheckBucket.CANCEL, CheckBucket.UNREAD)]
    )
    if failing:
        first = _first_failure(failing)
        klass = classify_failure(FailureEvidence(check=first.name))
        return WatchVerdict(
            verdict=PRVerdict.FAILED,
            check=first.name,
            failure_class=klass,
            reason=f"Check '{first.name}' failed.",
        )

    pending = [c for c in items if c.bucket == CheckBucket.PENDING]
    if pending:
        return WatchVerdict(
            verdict=PRVerdict.PENDING,
            reason=f"PR #{state.pull} has {len(pending)} check(s) pending.",
        )

    threads_count = (
        len(state.unresolved_threads)
        if isinstance(state.unresolved_threads, Sequence)
        else state.unresolved_threads
    )
    if threads_count > 0:
        return WatchVerdict(
            verdict=PRVerdict.THREADS,
            reason=f"PR #{state.pull} has {threads_count} unresolved thread(s).",
        )

    return WatchVerdict(verdict=PRVerdict.READY, reason=f"PR #{state.pull} is ready.")


def verdict(state: WatchState) -> WatchVerdict | None:
    """One pure function gives the verdict of a pull request state.

    Returns None when the head commit message holds `[skip ci]`: the verdict judges only a
    checked head (Owner decision 2026-11-13 / #5482 Phase 3).
    """
    if state.commit_message and _SKIP_CI_RE.search(state.commit_message):
        return None

    lifecycle = _lifecycle_verdict(state)
    if lifecycle is not None:
        return lifecycle

    return _checks_verdict(state)


def ready_held(labels: Sequence[str]) -> bool:
    """Whether a verdict label other than `verdict/mergeable` holds the ready mark of a green
    pull request: the review step or another check sent the work back (#6024)."""
    return any(name in VERDICT_LABEL_NAMES and name != MERGEABLE_LABEL for name in labels)


def review_due(state: WatchState) -> bool:
    """Whether the review step is due for an open bot pull request, a draft too (#6011, #5521).
    Where the reviews gate the ready mark, `review_next` decides. In the mode `plan` nothing records
    a verdict, so a verdict label on a pull request is the choice of a person or an agent."""
    if state.has_live_unit or not state.bot or _owner_holds(state):
        return False
    v = verdict(state)
    if v is None or v.verdict is not PRVerdict.READY:
        return False
    if state.review is not None:
        return state.review is ReviewNext.REVIEW
    if state.review_head:
        return state.review_head != state.head_sha
    return not any(name in VERDICT_LABEL_NAMES for name in state.labels)


def _owner_holds(state: WatchState) -> bool:
    """Whether a person or an agent holds the bot pull request against the fix units: its item
    holds a stop, or an owner label claims the item (`claimed`) or the pull request
    (`claim_labels`). The steps `fix-checks` and `fix-conflict` refuse a claimed item, so a unit
    on it always stops (ADR 0049; #8177)."""
    return state.stopped or state.claimed or bool(claim_labels(state.labels))


def _has_failed_required_check(state: WatchState) -> bool:
    """Whether a required check (or any FAIL check when required set is unknown) failed."""
    return any(
        check.bucket is CheckBucket.FAIL
        and (state.required_checks is None or check.name in state.required_checks)
        for check in _check_items(state)
    )


def _failed_steps(state: WatchState) -> tuple[DueStep, ...]:
    """The due step of a bot pull request with a failed check (#5027, #6559, #5505)."""
    if _owner_holds(state):
        return ()
    if not state.draft and not state.delivery:
        if not _has_failed_required_check(state):
            return ()
        return (
            (DueStep.DRAFT,)
            if state.draft_cycles < CONST_ROADMAP_WATCH_MAX_DRAFT_CYCLES
            else (DueStep.STOP,)
        )
    if state.delivery:
        if repair_owner(state) is not None:
            return (DueStep.FIX_CHECKS,)
        return (DueStep.STOP,) if unrepaired_check(state) is not None else ()
    return (DueStep.FIX_CHECKS,) if fix_checks_check(state) is not None else ()


def _conflict_steps(state: WatchState) -> tuple[DueStep, ...]:
    """The due step of a pull request with a `CONFLICT` verdict (#5028, #6559, #5505)."""
    if state.stopped or not state.conflict_trusted:
        return ()
    if not state.bot or state.claimed or claim_labels(state.labels):
        return () if state.conflict_ended else (DueStep.FIX_CONFLICT,)
    if not state.draft and not state.delivery:
        return (
            (DueStep.DRAFT,)
            if state.draft_cycles < CONST_ROADMAP_WATCH_MAX_DRAFT_CYCLES
            else (DueStep.STOP,)
        )
    if state.delivery:
        if state.conflict_repairs and not state.conflict_ended:
            return (DueStep.FIX_CONFLICT,)
        return (DueStep.STOP,)
    return () if state.conflict_ended else (DueStep.FIX_CONFLICT,)


_REVIEW_STEPS: Final[Mapping[ReviewNext, DueStep]] = {
    ReviewNext.FIX: DueStep.FIX_CHECKS,
    ReviewNext.STOP: DueStep.STOP,
    ReviewNext.GIVE_UP: DueStep.STOP,
}


def _ready_steps(state: WatchState) -> tuple[DueStep, ...]:
    """The due step of a green bot pull request (#6024, #5521). Where the reviews gate the ready
    mark, `review_next` says what the head needs."""
    if open_defect_lenses(state.review_records, state.head_sha):
        return ()
    if state.review is None:
        return () if ready_held(state.labels) else (DueStep.READY,)
    if state.review is ReviewNext.READY:
        return (DueStep.READY,)
    step = _REVIEW_STEPS.get(state.review)
    return () if step is None or _owner_holds(state) else (step,)


# The steps that a branch with a commit by a person leaves out (#11293): both Jobs write to the
# branch, and the Service must not add to the work of a person.
_PERSON_AUTHOR_SKIPPED_STEPS: Final[frozenset[DueStep]] = frozenset(
    {DueStep.FIX_CHECKS, DueStep.FIX_CONFLICT}
)


def _without_person_branch_steps(
    state: WatchState, steps: tuple[DueStep, ...]
) -> tuple[DueStep, ...]:
    """`steps` without the fix steps that a branch with a commit by a person leaves out (#11293)."""
    if state.branch_author is None:
        return steps
    return tuple(step for step in steps if step not in _PERSON_AUTHOR_SKIPPED_STEPS)


def due_steps(state: WatchState) -> tuple[DueStep, ...]:
    """One pure function gives the due steps for a pull request (ADR 0049; #5024).

    Routes:
    - Live unit active: skipped (returns ())
    - Skip-ci: no verdict (returns ())
    - READY: for bot PRs, `ready` unless a verdict label other than `verdict/mergeable` holds it
      (#6024) or a lens has an open `defects` review record for the head (#11455); with the gate
      of the reviews, `ready` only for a passed head, and `fix_checks` or `stop` for a head whose
      reviews ask for a fix (`_ready_steps`, #5521); nothing for person PRs
    - CONFLICT: `()` for stopped items, forks, or untrusted authors; `draft` (or `stop` at cycle 3)
      for unclaimed ready bot PRs; `fix_conflict` for all other trusted same-repo PRs (including
      person PRs, claimed PRs, and delivery drafts when `conflict_repairs` holds) while
      `conflict_ended` is false, else `stop` for unowned delivery drafts (#5028, #6559)
    - FAILED: for a delivery draft, `fix_checks` when a unit owns the check (`repair_owner`),
      else `stop` (#6559); nothing for the pull request of a stopped item (#6559) or of a claimed
      item (#8177); for another bot PR, `fix_checks` when `fix_checks_check` names a check
      (#5027); nothing for person PRs
    - MERGED / CLOSED: `status_sync` (plus `cleanup` for bot plan PRs)
    - PENDING / BEHIND / THREADS / HEAD_MOVED: ()

    A branch that holds a commit by a person (`branch_author` is not None) leaves out
    `fix_checks` and `fix_conflict` (#11293).
    """
    if state.has_live_unit:
        return ()

    v = verdict(state)
    if v is None:
        return ()

    is_bot = state.bot

    if v.verdict is PRVerdict.READY:
        steps = _ready_steps(state) if is_bot else ()
    elif v.verdict is PRVerdict.CONFLICT:
        steps = _conflict_steps(state)
    elif v.verdict is PRVerdict.FAILED:
        steps = _failed_steps(state) if is_bot else ()
    elif v.verdict in (PRVerdict.MERGED, PRVerdict.CLOSED):
        steps = (
            (DueStep.STATUS_SYNC, DueStep.CLEANUP)
            if is_bot and state.is_plan
            else (DueStep.STATUS_SYNC,)
        )
    else:
        steps = ()
    return _without_person_branch_steps(state, steps)


def _read_watch_state(
    repo: str,
    pull: int,
    expected_head: str | None = None,
) -> WatchState:
    """Read the live facts of pull request `pull` from GitHub."""
    owner, name = repo.split("/", 1)
    client = get_github_session().client
    pull_status = client.get_pull_status(repo, pull)
    head_sha = pull_status.head_sha

    from devops_cli.github.check_verdict import read_check_runs

    checks = read_check_runs(owner, name, head_sha) if head_sha else ()
    return WatchState(
        pull=pull,
        head_sha=head_sha,
        state=pull_status.state,
        merged=pull_status.merged,
        draft=pull_status.draft,
        base_ref=pull_status.base_ref,
        mergeable=pull_status.mergeable,
        mergeable_state=pull_status.mergeable_state,
        expected_head=expected_head,
        checks=checks,
        author=pull_status.author,
        author_association=pull_status.author_association,
        is_cross_repository=pull_status.is_cross_repository,
    )


def watch(repo: str, pull: int, expected_head: str | None = None) -> WatchVerdict:
    """Read pull request `pull` of `repo` and its check runs once, and give their verdict.

    A failed read raises its error. A head whose commit message holds `[skip ci]` gets PENDING,
    as `verdict` gives no verdict for it. The watch row of the Service reads the open pull
    requests again at its own interval (#8502).
    """
    state = _read_watch_state(repo, pull, expected_head)
    return verdict(state) or WatchVerdict(
        verdict=PRVerdict.PENDING,
        reason="Head commit has [skip ci]: no verdict.",
    )
