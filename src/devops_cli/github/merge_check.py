"""Read-only merge-check criteria for a pull request (#9737).

Evaluates a pull request against the project's merge criteria without sending any write to GitHub:
1. Open and not a draft (from the shared readiness verdict and PR payload).
2. `mergeable_state` is `clean` (rejects `behind`, `dirty`, `blocked`, `unknown`, or empty).
3. Required checks passed on the current head (from the shared readiness verdict).
4. No unresolved review thread (from the shared readiness verdict; names each unresolved thread).
5. No readiness, grounding, conflict, or pre-merge blocker (from the shared readiness verdict).
6. No `RUNNING` cluster Job for any issue the PR closes or plans (fails closed on `ClusterJobError`).
7. First line of the PR title is at most `CONST_COMMIT_SUBJECT_MAX_CHARS` (72) characters.
8. The head commit has clean review records from at least two distinct lenses (#9906). The
   summary comes from the readiness verdict, which reads the review records once. The report also
   holds the line `lenses:` that lists each clean lens with its number of clean records.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

from devops_cli.config.constants import CONST_COMMIT_SUBJECT_MAX_CHARS
from devops_cli.exceptions.k8s import ClusterJobError
from devops_cli.github.merge_readiness import (
    READ_FAILURE_KINDS,
    Blocker,
    BlockerKind,
    MergeReadiness,
    read_closing_issues,
)
from devops_cli.github.pr_threads import GhRun
from devops_cli.github.rate_limiter import run_gh
from devops_cli.github.review_records import ReviewRecordsSummary, ReviewVerdict
from devops_cli.roadmap.grounding import plan_issue

if TYPE_CHECKING:
    from devops_cli.k8s.cluster_job_api import ClusterJob

_OPEN_DRAFT_KINDS = frozenset({BlockerKind.CLOSED, BlockerKind.DRAFT})
_CHECK_KINDS = frozenset(
    {BlockerKind.CHECKS_FAILING, BlockerKind.CHECKS_PENDING, BlockerKind.CHECKS_UNREAD}
)
_THREAD_KINDS = frozenset({BlockerKind.THREADS, BlockerKind.THREADS_UNREAD})
_ACCOUNTED_KINDS = _OPEN_DRAFT_KINDS | _CHECK_KINDS | _THREAD_KINDS

_MIN_CLEAN_LENSES = 2

JobLister = Callable[[Mapping[str, str]], Sequence["ClusterJob"]]


@dataclass(frozen=True)
class MergeCheckCriterion:
    """Result of one merge-check criterion."""

    name: str
    passed: bool
    detail: str
    read_error: bool = False

    def format_line(self) -> str:
        status = "PASS" if self.passed else "FAIL"
        return f"{status} {self.name}: {self.detail}"


@dataclass(frozen=True)
class MergeCheckReport:
    """Ordered criteria evaluated for one pull request, and the line `lenses:` (#9906)."""

    criteria: tuple[MergeCheckCriterion, ...]
    lenses_line: str

    @property
    def passed(self) -> bool:
        return all(item.passed for item in self.criteria)

    @property
    def only_read_errors(self) -> bool:
        failed = [item for item in self.criteria if not item.passed]
        return bool(failed) and all(item.read_error for item in failed)


def _check_open_not_draft(
    pr_data: Mapping[str, Any], blockers: Sequence[Blocker]
) -> MergeCheckCriterion:
    state = str(pr_data.get("state") or "").lower()
    is_merged = bool(pr_data.get("merged", False))
    is_draft = bool(pr_data.get("draft", False))
    matching = [b for b in blockers if b.kind in _OPEN_DRAFT_KINDS]
    if is_merged or state != "open":
        shown = "merged" if is_merged else (state or "unknown")
        return MergeCheckCriterion("open_not_draft", False, f"pull request state is {shown!r}")
    if is_draft or matching:
        detail = "; ".join(b.text for b in matching) if matching else "pull request is a draft"
        return MergeCheckCriterion("open_not_draft", False, detail)
    return MergeCheckCriterion("open_not_draft", True, "pull request is open and not a draft")


def _check_merge_state(pr_data: Mapping[str, Any]) -> MergeCheckCriterion:
    state = str(pr_data.get("mergeable_state") or "").strip().lower()
    if state == "clean":
        return MergeCheckCriterion("merge_state", True, "mergeable_state is clean")
    shown = state or "unknown"
    return MergeCheckCriterion(
        "merge_state",
        False,
        f"mergeable_state is {shown!r} (expected 'clean')",
    )


def _check_checks(blockers: Sequence[Blocker]) -> MergeCheckCriterion:
    matching = [b for b in blockers if b.kind in _CHECK_KINDS]
    if not matching:
        return MergeCheckCriterion("checks", True, "all checks passed on current head")
    read_err = all(b.kind in READ_FAILURE_KINDS for b in matching)
    return MergeCheckCriterion(
        "checks", False, "; ".join(b.text for b in matching), read_error=read_err
    )


def _format_thread(thread: Any) -> str:
    path = getattr(thread, "path", "") or ""
    line = getattr(thread, "line", None)
    tid = getattr(thread, "id", "") or ""
    if path and line is not None:
        return f"{path}:{line} ({tid})" if tid else f"{path}:{line}"
    if path:
        return f"{path} ({tid})" if tid else path
    return tid or "unresolved review thread"


def _check_threads(verdict: MergeReadiness) -> MergeCheckCriterion:
    matching = [b for b in verdict.blocking if b.kind in _THREAD_KINDS]
    if not matching:
        return MergeCheckCriterion("threads", True, "0 unresolved review threads")
    read_err = all(b.kind in READ_FAILURE_KINDS for b in matching)
    if verdict.threads_to_show:
        names = ", ".join(_format_thread(t) for t in verdict.threads_to_show)
        return MergeCheckCriterion(
            "threads",
            False,
            f"unresolved review thread(s): {names}",
            read_error=read_err,
        )
    return MergeCheckCriterion(
        "threads", False, "; ".join(b.text for b in matching), read_error=read_err
    )


def _check_readiness(verdict: MergeReadiness) -> MergeCheckCriterion:
    remaining = [b for b in verdict.blocking if b.kind not in _ACCOUNTED_KINDS]
    if not remaining:
        return MergeCheckCriterion("readiness", True, "no readiness or grounding blockers")
    read_err = all(b.kind in READ_FAILURE_KINDS for b in remaining)
    detail = "; ".join(f"[{b.kind.value}] {b.text}" for b in remaining)
    return MergeCheckCriterion("readiness", False, detail, read_error=read_err)


def _item_numbers_for_pr(
    pr_data: Mapping[str, Any],
    verdict: MergeReadiness,
    owner: str,
    repo_name: str,
    pr_num: int,
    *,
    runner: GhRun,
) -> tuple[tuple[int, ...], str]:
    """Return `(item_numbers, error)` for closing issues plus any planned issue in the title."""
    numbers: set[int] = set()
    title = str(pr_data.get("title") or "")
    if (planned := plan_issue(title)) is not None:
        numbers.add(planned)
        return tuple(sorted(numbers)), ""

    closing = verdict.grounding.closing if verdict.grounding is not None else None
    if closing is None:
        closing = read_closing_issues(owner, repo_name, pr_num, runner=runner)
    if closing.error:
        return (), f"could not read closing issues: {closing.error}"
    for ref in closing.issues:
        numbers.add(ref.number)
    return tuple(sorted(numbers)), ""


def _check_active_jobs(
    pr_data: Mapping[str, Any],
    verdict: MergeReadiness,
    owner: str,
    repo_name: str,
    pr_num: int,
    *,
    runner: GhRun,
    list_jobs: JobLister,
) -> MergeCheckCriterion:
    items, closing_error = _item_numbers_for_pr(
        pr_data, verdict, owner, repo_name, pr_num, runner=runner
    )
    if closing_error:
        return MergeCheckCriterion(
            "active_jobs",
            False,
            f"Job criterion cannot be checked ({closing_error})",
            read_error=True,
        )
    if not items:
        return MergeCheckCriterion("active_jobs", True, "no closing or planned item linked")

    from devops_cli.k8s.cluster_job import ITEM_LABEL, OWNER_LABEL, REPO_LABEL
    from devops_cli.k8s.cluster_job_api import JobState

    running_names: list[str] = []
    for item in items:
        labels = {OWNER_LABEL: owner, REPO_LABEL: repo_name, ITEM_LABEL: str(item)}
        try:
            jobs = list_jobs(labels)
        except ClusterJobError as exc:
            return MergeCheckCriterion(
                "active_jobs",
                False,
                f"Job criterion cannot be checked ({exc})",
                read_error=True,
            )
        for job in jobs:
            if job.state is JobState.RUNNING:
                running_names.append(job.name)

    if running_names:
        return MergeCheckCriterion(
            "active_jobs",
            False,
            f"active running Job(s): {', '.join(running_names)}",
        )
    joined = ", ".join(f"#{n}" for n in items)
    return MergeCheckCriterion("active_jobs", True, f"no running Job for {joined}")


def _check_title_length(pr_data: Mapping[str, Any]) -> MergeCheckCriterion:
    title = str(pr_data.get("title") or "")
    first_line = title.splitlines()[0] if title else ""
    length = len(first_line)
    if length <= CONST_COMMIT_SUBJECT_MAX_CHARS:
        return MergeCheckCriterion(
            "title_length",
            True,
            f"title first line is {length} characters (max {CONST_COMMIT_SUBJECT_MAX_CHARS})",
        )
    return MergeCheckCriterion(
        "title_length",
        False,
        f"title first line is {length} characters (max {CONST_COMMIT_SUBJECT_MAX_CHARS})",
    )


def _format_lens_counts(summary: ReviewRecordsSummary) -> str:
    """Each clean lens of `summary` with its number of clean records, as `lens=count` pairs
    sorted by lens name and joined by one space."""
    clean = [rec.lens.value for rec in summary.records if rec.verdict is ReviewVerdict.CLEAN]
    return " ".join(f"{lens}={clean.count(lens)}" for lens in sorted(summary.clean_lenses))


def _lenses_line(verdict: MergeReadiness) -> str:
    """The line `lenses:` that lists the clean lenses of the head commit (#9906)."""
    summary = verdict.review_records
    if summary is None:
        return "lenses: unknown"
    return f"lenses: {_format_lens_counts(summary) or 'none'}"


def _check_review_lenses(verdict: MergeReadiness) -> MergeCheckCriterion:
    """Pass only when the head commit has clean review records from two distinct lenses (#9906).

    The summary is the one that the readiness verdict read for the defect verdict, so the check
    sends no request. Without it, the criterion fails closed.
    """
    summary = verdict.review_records
    if summary is None:
        unread = [b.text for b in verdict.blocking if b.kind is BlockerKind.DEFECT_UNREAD]
        detail = "; ".join(unread) if unread else "review records were not read"
        return MergeCheckCriterion("review_lenses", False, detail, read_error=True)

    total = summary.clean_lens_count
    noun = "lens" if total == 1 else "lenses"
    counts = _format_lens_counts(summary)
    if total >= _MIN_CLEAN_LENSES:
        return MergeCheckCriterion("review_lenses", True, f"{total} clean {noun} ({counts})")
    shown = f" ({counts})" if counts else ""
    detail = f"{total} clean {noun}{shown}; {_MIN_CLEAN_LENSES} distinct lenses required"
    return MergeCheckCriterion("review_lenses", False, detail)


def evaluate_merge_check(
    pr_data: Mapping[str, Any],
    verdict: MergeReadiness,
    owner: str,
    repo_name: str,
    pr_num: int,
    *,
    list_jobs: JobLister,
    runner: GhRun = run_gh,
) -> MergeCheckReport:
    """Evaluate all read-only merge-check criteria for pull request `pr_num` (#9737, #9906)."""
    criteria = (
        _check_open_not_draft(pr_data, verdict.blocking),
        _check_merge_state(pr_data),
        _check_checks(verdict.blocking),
        _check_threads(verdict),
        _check_readiness(verdict),
        _check_active_jobs(
            pr_data, verdict, owner, repo_name, pr_num, runner=runner, list_jobs=list_jobs
        ),
        _check_title_length(pr_data),
        _check_review_lenses(verdict),
    )
    return MergeCheckReport(criteria=criteria, lenses_line=_lenses_line(verdict))
