"""The roadmap step `review`: one verdict of #5968 for a bot pull request (#5969).

The fix steps repair a pull request, and the review step says what the pull request needs. It
gives an open bot pull request exactly one verdict, records it as the verdict label that the grades
of `devops roadmap eval grades` read (`pr_verdict.py`), posts its COMMENT reviews with the reason and
the evidence (never an approval, #5521), and takes the next action of the verdict.

**Facts first.** `review_facts.read_facts` reads the facts that a program can decide on.

**Rules.** The first rule that applies gives the verdict:

1. The item is closed: issue changed.
2. The text of the item changed since the plan (`stage.text_hash`): issue changed.
3. A merged pull request since the merge base changed the change folder of the item, and it is not
   the plan pull request of the item: issue changed.
4. A merge conflict: needs fix, by `fix-conflict`.
5. A failed check that is not of CI infrastructure: needs fix, by `fix-checks`.
6. Only a failed check of CI infrastructure, a check that runs, or no check run: the step waits,
   with no verdict.
7. A plan with an open finding: needs fix, with no due fix.
8. An unresolved review thread: needs fix.
9. A pull request that `draft_readiness` refuses (a delivery whose change is not found, not ticked
   or not archived; a plan text that is a placeholder): needs fix.

**Two reviewers.** When no rule applies, two models read the diff, the plan and the issue
(`review_facts.read_case`), each in a call of its own that says nothing about the other (#5521).
The reviewer of the issue (`ai.tasks.review`) says whether the diff does what they ask, and gets the
criteria that no file of the diff names. The reviewer of defects (`ai.tasks.review_defects`) says
whether the diff adds a defect. Each posts its own review, and the strongest verdict is the verdict
of the pull request. A reply is a proposal: the step keeps only evidence that names a file of the
diff, and a discard with no such evidence becomes needs fix. `review_judge.py` holds the cap of new
tokens, `roadmap.review.token_budget`.

**A plan.** The diff of a plan holds no code. So the phase `agent` of the review Job makes two more
runs for a plan, which read the clone of the head (`review_confirm.py`): a search for texts that say
the opposite after the change, and a confirm run that decides which statements of the reviews keep
needs fix. A call without `--phase` has no clone, so it asks only the two reviewers.

**Guards.** `roadmap.review.mode` `off` sends no request. The step skips a pull request whose head
moved from `--head`, or whose item a live Job holds (`job_holds` or `stage.job`). It stops on a pull
request of a person and on a claim label (`claim_labels`, which leaves out `owner/service`). The
rules run on each call, so a new fact of a judged head gives a new verdict; only the models are asked
once for each head and issue text (`review.key`, `review.source`). A rule verdict that the record
and the label hold writes nothing again. `roadmap.review.rounds` caps the fixes and not the
reviews: each new head gets a verdict, and the watch row stops the item of a draft whose last round
failed. A wait on CI infrastructure logs one line, and with writes it ends after `roadmap.review.infra_wait_hours` with one comment for a
person. An Issue changed verdict answers one issue text (`review.text`), so the updated work of
that text is judged.

**Writes.** Only with `confirm` in the mode `on`; else the step returns the verdict and the action
that it would take, and writes nothing. Before the first write the step reads the pull request
again, and a head that moved writes nothing. The verdict label replaces the other verdict labels
that only this step writes. Then:

- Mergeable: a draft is marked ready (`mark_ready` with the judged head). The pipeline is then done
  with the item until a person merges.
- Needs fix: the label and the due fix stay for the watch row, which starts a fix-checks Job for the
  findings of the reviews, or stops the item of a draft with no round left. A pull request that a bot marked
  ready becomes a draft again (`mark_draft`), because the fix rows take only a draft; one that a
  person marked ready stays ready. The watch row holds the ready mark while a verdict label other
  than `verdict/mergeable` is on the pull request.
- Discard of the model alone: the label and the review. An agent decides the close, and a second
  agent checks the choice (#6024, `SECURITY.md` Agent Steps).
- Discard of a rule: the step checks the shared branch and the withdraw before the first write,
  marks the start (`review.discard`), deletes the branch with a lease on the judged head
  (`Withdraw`), closes the pull request, and returns the item to New with `apply_return`, which
  clears the keys of the plan or of the delivery. A call on the closed pull request ends a discard
  that stopped on the way. A branch that holds the work of the other kind is left for a person.
- Issue changed: the label marks the work for an update, a ready pull request goes back to draft as
  for needs fix, and the verdict scores nothing.

The record keeps the count of verdicts of the pull request, the key, the verdict and the source of
the last one (`ReviewRecordKey`). Each judged or failed attempt logs one result line (job
`review`).
"""

from __future__ import annotations

import json
import logging
import re
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import UTC, datetime, timedelta
from enum import StrEnum
from pathlib import Path
from typing import TYPE_CHECKING, Any, Final, Protocol

from devops_cli.config.constants import CONST_ROADMAP_REVIEW_COMMENT_MARKER
from devops_cli.config.settings import load_settings
from devops_cli.exceptions import DevOpsCLIError, RoadmapImplementError, RoadmapPullReviewLimitError
from devops_cli.git.branch_form import issue_of_branch
from devops_cli.github.check_verdict import CheckBucket, CheckVerdictSummary
from devops_cli.github.merge_readiness import merge_conflict
from devops_cli.github.session import get_github_session
from devops_cli.roadmap.body_hash import body_hashes
from devops_cli.roadmap.claim import claim_labels
from devops_cli.roadmap.failure import FailureClass, FailureEvidence, classify_failure
from devops_cli.roadmap.implement.record_clear import DELIVERY_CLEAR_KEYS
from devops_cli.roadmap.job_result import RoadmapJob, attempt_context, log_job_result
from devops_cli.roadmap.pr_verdict import VERDICT_LABEL_NAMES, PullKind, Verdict, verdict_label
from devops_cli.roadmap.pull_labels import add_pull_labels, remove_pull_labels
from devops_cli.roadmap.return_item import apply_return, plan_return
from devops_cli.roadmap.status_sync import job_holds
from devops_cli.roadmap.steps.fix_checks import is_bot_author
from devops_cli.roadmap.steps.ready import mark_draft, mark_ready, read_ready_draft
from devops_cli.roadmap.steps.review_facts import (
    EVIDENCE_LINES,
    ReplyVerdict,
    ReviewCase,
    Reviewer,
    ReviewFacts,
    ReviewReply,
    SettledReply,
    issue_of_path,
    pull_kind_of,
    read_case,
    read_facts,
    record_number,
    safe,
)
from devops_cli.roadmap.steps.review_state import ReviewTries, review_rounds, stopped_head
from devops_cli.roadmap.stores.comment_registry import (
    CommentJob,
    CommentKind,
    JobComment,
    review_key_marker,
)
from devops_cli.roadmap.stores.job_comments import post_client_job_comment
from devops_cli.roadmap.stores.store import (
    STAGE_REMOVAL_KEYS,
    ImplementRecordKey,
    Item,
    PostedComment,
    ReviewRecordKey,
    RoadmapStore,
    StageRecordKey,
)
from devops_cli.security.sanitizer import mask_secrets

if TYPE_CHECKING:
    from devops_cli.config.defaults import RowMode
    from devops_cli.github.client import PullStatus

logger = logging.getLogger(__name__)


class ReviewResult(StrEnum):
    """How one call of the step review ended (#5969)."""

    JUDGED = "judged"
    WAIT = "wait"
    SKIPPED = "skipped"
    STOPPED = "stopped"
    FAILED = "failed"


class DueFix(StrEnum):
    """The fix step that a verdict needs fix leaves for the watch row."""

    FIX_CHECKS = "fix-checks"
    FIX_CONFLICT = "fix-conflict"


# The verdict labels that only the review step writes, so it replaces them.
OWN_LABELS: Final[frozenset[str]] = frozenset(
    {
        "verdict/mergeable",
        "verdict/fix-implementation",
        "verdict/discard-plan",
        "verdict/discard-implementation",
        "verdict/issue-changed",
    }
)
# The name of each verdict in a comment.
_VERDICT_NAMES: Final[Mapping[Verdict, str]] = {
    Verdict.MERGEABLE: "Mergeable",
    Verdict.NEEDS_FIX: "Needs fix",
    Verdict.DISCARD_PLAN: "Discard plan",
    Verdict.DISCARD_IMPLEMENTATION: "Discard implementation",
    Verdict.ISSUE_CHANGED: "Issue changed",
}
# The title of the review of each reviewer.
_REVIEWER_NAMES: Final[Mapping[Reviewer, str]] = {
    Reviewer.ISSUE: "Review 1 of 2, against the issue and the plan",
    Reviewer.DEFECTS: "Review 2 of 2, for defects",
}
# The verdicts of the reviewers from the strongest: the pull request gets the strongest one.
_STRONGEST: Final[tuple[Verdict, ...]] = (
    Verdict.ISSUE_CHANGED,
    Verdict.DISCARD_PLAN,
    Verdict.DISCARD_IMPLEMENTATION,
    Verdict.NEEDS_FIX,
    Verdict.MERGEABLE,
)
_DISCARDS: Final[frozenset[Verdict]] = frozenset(
    {Verdict.DISCARD_PLAN, Verdict.DISCARD_IMPLEMENTATION}
)
# The verdicts that send the work back: a ready pull request becomes a draft again, so the fix rows
# take it and no person merges it.
_BACK_TO_DRAFT: Final[frozenset[Verdict]] = frozenset({Verdict.NEEDS_FIX, Verdict.ISSUE_CHANGED})
_DRAFT_AGAIN: Final[str] = "make the pull request a draft again; "


SCAN_FINDINGS_MARKER: Final[str] = "DEVOPS_CLI_SCAN_FINDINGS="
_BLOCKING_SCAN_SEVERITIES: Final[frozenset[str]] = frozenset({"HIGH", "CRITICAL"})
_DIFF_HUNK_RE: Final[re.Pattern[str]] = re.compile(r"^@@ -\d+(?:,\d+)? \+(\d+)(?:,(\d+))? @@")


@dataclass(frozen=True)
class ScanFinding:
    """One admitted scanner finding emitted by a review scan Job pod (ADR 0053, ADR 0076)."""

    file: str
    line: int | None
    severity: str
    producer: str
    rule_id: str
    title: str
    on_changed_line: bool = True

    @property
    def is_blocking(self) -> bool:
        return self.on_changed_line and self.severity.upper() in _BLOCKING_SCAN_SEVERITIES

    def format_line(self) -> str:
        loc = f"{self.file}:{self.line}" if self.line is not None else self.file
        rule = f"/{self.rule_id}" if self.rule_id else ""
        return f"`{safe(loc, 300)}` [{self.severity.upper()} {self.producer}{rule}]: {safe(self.title, 300)}"


@dataclass(frozen=True)
class ScanStatus:
    """State of the scan Job for one judged head: still running, or finished with findings."""

    running: bool
    job_name: str = ""
    findings: tuple[ScanFinding, ...] = ()


class ReviewScanner(Protocol):
    """Starts or reads the review scan Job for a judged head (ADR 0076, #8730)."""

    def check_or_start(self, repo: str, pull: int, head: str, base: str) -> ScanStatus:
        """Start one scan Job if none exists, return running=True while active, or return
        admitted findings parsed from the completed Job's pod log."""
        ...


def _changed_lines_by_file(repo_path: Path, base: str) -> dict[str, set[int]]:
    """Map each changed file path to the set of new-side line numbers touched since `base`."""
    from devops_cli.core.process import run_subprocess

    proc = run_subprocess(
        ["git", "-C", str(repo_path), "diff", "--unified=0", f"{base}...HEAD"],
        check=False,
        capture_output=True,
        text=True,
    )
    if proc.returncode != 0:
        return {}
    changed: dict[str, set[int]] = {}
    current_file: str | None = None
    for line in proc.stdout.splitlines():
        if line.startswith("+++ b/"):
            current_file = line.removeprefix("+++ b/").strip()
            changed.setdefault(current_file, set())
        elif current_file is not None and (match := _DIFF_HUNK_RE.match(line)):
            start = int(match.group(1))
            count = int(match.group(2)) if match.group(2) is not None else 1
            if count > 0:
                changed[current_file].update(range(start, start + count))
    return changed


def _extract_location(location: str, citation_line: int | None) -> tuple[str, int | None]:
    file_part, sep, rest = location.partition(":")
    if citation_line is not None:
        return file_part.strip(), citation_line
    if sep:
        head = rest.split("-", 1)[0].strip()
        if head.isdigit():
            return file_part.strip(), int(head)
    return file_part.strip(), None


def emit_scan_findings_line(results: Sequence[Any], *, repo_path: Path, base: str) -> None:
    """Emit one machine-readable JSON marker line of admitted findings to stdout for `pods/log`."""
    changed = _changed_lines_by_file(repo_path, base)
    records: list[dict[str, Any]] = []
    for result in results:
        for finding in getattr(result, "findings", ()):
            file_path, line_num = _extract_location(
                str(getattr(finding, "location", "")),
                getattr(finding, "citation_line", None),
            )
            file_lines = changed.get(file_path, set())
            on_changed = (
                (line_num in file_lines)
                if (line_num is not None and changed)
                else bool(file_path in changed)
            )
            records.append(
                {
                    "file": file_path,
                    "line": line_num,
                    "severity": str(getattr(finding, "severity", "MEDIUM")).upper(),
                    "producer": str(getattr(finding, "producer", "scanner")),
                    "rule_id": str(getattr(finding, "rule_id", "")),
                    "title": str(getattr(finding, "title", "")),
                    "on_changed_line": on_changed,
                }
            )
    print(f"{SCAN_FINDINGS_MARKER}{json.dumps(records, separators=(',', ':'))}", flush=True)


def parse_scan_findings_log(log_text: str) -> tuple[ScanFinding, ...]:
    """Parse admitted findings from the `DEVOPS_CLI_SCAN_FINDINGS=` line of a scan Job pod log."""
    payload: list[dict[str, Any]] = []
    for raw_line in log_text.splitlines():
        if raw_line.startswith(SCAN_FINDINGS_MARKER):
            raw_json = raw_line[len(SCAN_FINDINGS_MARKER) :].strip()
            try:
                parsed = json.loads(raw_json)
            except ValueError:
                continue
            if isinstance(parsed, list):
                payload = [entry for entry in parsed if isinstance(entry, dict)]
    return tuple(
        ScanFinding(
            file=str(item.get("file", "")),
            line=int(item["line"]) if isinstance(item.get("line"), int) else None,
            severity=str(item.get("severity", "MEDIUM")).upper(),
            producer=str(item.get("producer", "scanner")),
            rule_id=str(item.get("rule_id", "")),
            title=str(item.get("title", "")),
            on_changed_line=bool(item.get("on_changed_line", False)),
        )
        for item in payload
    )


class ClusterReviewScanner:
    """Service-backed scanner that starts one scan Job per head and reads `pods/log` (ADR 0076)."""

    def __init__(self, *, jobs: Any | None = None, data_dir: Path | None = None) -> None:
        self._jobs = jobs
        self._data_dir = data_dir

    def check_or_start(self, repo: str, pull: int, head: str, base: str) -> ScanStatus:
        from devops_cli.exceptions.k8s import ClusterJobExistsError
        from devops_cli.github.repo_ref import RepoRef
        from devops_cli.k8s.cluster_job import (
            JOB_NAME_LABEL,
            SCAN_NAME_LABEL_VALUE,
            scan_job_name,
        )
        from devops_cli.k8s.cluster_job_api import ClusterJobs, JobState
        from devops_cli.roadmap.job_launcher import ScanUnit, launch_scan
        from devops_cli.roadmap.run import _resolve_data_dir, ensure_checkout, ensure_scan_worktree

        api = self._jobs or ClusterJobs()
        name = scan_job_name(pull, head)
        existing = {job.name: job for job in api.list_jobs({JOB_NAME_LABEL: SCAN_NAME_LABEL_VALUE})}
        job = existing.get(name)
        if job is None:
            data_dir = _resolve_data_dir(self._data_dir)
            clone_path = ensure_checkout(repo, data_dir)
            worktree = ensure_scan_worktree(clone_path, head, pull=pull)
            rel_path = worktree.relative_to(data_dir.parent).as_posix()
            unit = ScanUnit(
                repo=RepoRef(repo),
                pull=pull,
                head=head,
                base=base,
                worktree_rel=rel_path,
                name=name,
            )
            try:
                launch_scan(api, unit)
            except ClusterJobExistsError:
                pass
            return ScanStatus(running=True, job_name=name)
        if job.state is JobState.RUNNING:
            return ScanStatus(running=True, job_name=name)
        log_text = api.log_tail(name, 200)
        return ScanStatus(running=False, job_name=name, findings=parse_scan_findings_log(log_text))


@dataclass(frozen=True)
class Judgement:
    """One verdict with its reason, its evidence and the fix it leaves. `source` is `rule` or
    `model`. `reviews` holds the judgement of each reviewer behind a verdict of the models."""

    verdict: Verdict
    reason: str
    evidence: tuple[str, ...] = ()
    due: DueFix | None = None
    source: str = "rule"
    scan_notes: tuple[str, ...] = ()
    reviews: tuple[tuple[Reviewer, Judgement], ...] = ()


@dataclass(frozen=True)
class Waiting:
    """No verdict yet: a check runs, or only CI infrastructure failed (`infra`)."""

    reason: str
    infra: bool = False


class ReviewJudge(Protocol):
    """The model judge of the step. A test passes its own."""

    def judge(self, case: ReviewCase, reviewer: Reviewer) -> ReviewReply:
        """The verdict of the model of `reviewer` on `case`. A call that fails raises a `DevOpsCLIError`."""
        ...


# Delete the branch `branch` of `origin` with a lease on the commit `lease` (#5969).
Withdraw = Callable[[str, str], None]


@dataclass(frozen=True)
class ReviewReport:
    """The outcome of one call of the step review. `written` says whether it wrote to GitHub."""

    repo: str
    pull: int
    result: ReviewResult
    head: str = ""
    kind: PullKind | None = None
    verdict: Verdict | None = None
    label: str | None = None
    due: DueFix | None = None
    rounds: int = 0
    reason: str = ""
    evidence: tuple[str, ...] = ()
    action: str = ""
    written: bool = False

    def to_json(self) -> str:
        data: dict[str, Any] = {
            "job": "review",
            "repo": self.repo,
            "pull": self.pull,
            "result": self.result.value,
            "written": self.written,
        }
        optional: dict[str, Any] = {
            "head": self.head,
            "kind": self.kind.value if self.kind else None,
            "verdict": self.verdict.value if self.verdict else None,
            "label": self.label,
            "due": self.due.value if self.due else None,
            "rounds": self.rounds,
            "reason": self.reason,
            "evidence": list(self.evidence),
            "action": self.action,
        }
        data.update({key: value for key, value in optional.items() if value})
        return json.dumps(data)


# ── The rules ────────────────────────────────────────────────────────────────────────────────


def _changed_issue(facts: ReviewFacts) -> Judgement | None:
    """Rules 1 to 3: the item closed, its text changed, or related work changed its plan."""
    if not facts.item_open:
        return Judgement(Verdict.ISSUE_CHANGED, f"Item #{facts.item_number} is closed.")
    if facts.text_changed:
        return Judgement(
            Verdict.ISSUE_CHANGED,
            f"The text of item #{facts.item_number} changed after the plan was written.",
            ("`stage.text_hash` is not the hash of the issue text now",),
        )
    for related in facts.related:
        own = [path for path in related.files if issue_of_path(path) == facts.item_number]
        if own and related.number != facts.own_plan:
            return Judgement(
                Verdict.ISSUE_CHANGED,
                f"Pull request #{related.number} merged after the base of this pull request and "
                f"changed the change folder of item #{facts.item_number}.",
                tuple(f"#{related.number} changed `{path}`" for path in own[:EVIDENCE_LINES]),
            )
    return None


def _failed_checks(checks: CheckVerdictSummary) -> tuple[list[str], list[str]]:
    """The names of the failed checks of CI infrastructure, and of the other failed checks."""
    failed = [c.name for c in checks.items if c.bucket in (CheckBucket.FAIL, CheckBucket.CANCEL)]
    infra = [
        name
        for name in failed
        if classify_failure(FailureEvidence(check=name)) is FailureClass.CI_INFRA
    ]
    return infra, [name for name in failed if name not in infra]


def _check_rules(facts: ReviewFacts) -> Judgement | Waiting | None:
    """Rules 5 and 6: a failed check, or a wait for the checks."""
    checks = facts.checks
    if checks is None or checks.reports_nothing:
        return Waiting("The head reports no check run yet.")
    if checks.unread_reason or checks.unread_count:
        return Waiting(checks.unread_reason or "A check run could not be read.")
    infra, failed = _failed_checks(checks)
    if failed:
        return Judgement(
            Verdict.NEEDS_FIX,
            f"{len(failed)} check(s) failed on the head.",
            tuple(f"check `{name}` failed" for name in failed[:EVIDENCE_LINES]),
            DueFix.FIX_CHECKS,
        )
    if infra:
        return Waiting(f"Only CI infrastructure failed: {', '.join(infra)}.", infra=True)
    if checks.pending_count:
        return Waiting(f"{checks.pending_count} check(s) still run.")
    return None


def _open_work(facts: ReviewFacts) -> Judgement | None:
    """Rules 7 to 9: open findings of a plan, unresolved threads and an incomplete pull request. A
    criterion that no file of the diff names is no rule: the reviewer of the issue gets it, because
    a delivery can do the work in other words (#5521)."""
    if facts.kind is PullKind.PLAN and facts.findings:
        return Judgement(
            Verdict.NEEDS_FIX, "The plan has open findings.", facts.findings[:EVIDENCE_LINES]
        )
    if facts.threads:
        return Judgement(
            Verdict.NEEDS_FIX,
            f"{len(facts.threads)} review thread(s) are not resolved.",
            tuple(f"thread at `{place}`" for place in facts.threads[:EVIDENCE_LINES]),
        )
    if facts.incomplete:
        return Judgement(Verdict.NEEDS_FIX, facts.incomplete)
    return None


def rule_judgement(facts: ReviewFacts) -> Judgement | Waiting | None:
    """The verdict that the facts give with no model, a wait, or None when only the model can
    decide. The rules are the ones of the module text, in that order."""
    if changed := _changed_issue(facts):
        return changed
    if merge_conflict(facts.mergeable, facts.mergeable_state):
        return Judgement(
            Verdict.NEEDS_FIX,
            "The pull request has a merge conflict with its base branch.",
            (f"mergeable state `{facts.mergeable_state or 'dirty'}`",),
            DueFix.FIX_CONFLICT,
        )
    if checked := _check_rules(facts):
        return checked
    return _open_work(facts)


def model_judgement(facts: ReviewFacts, reply: ReviewReply | SettledReply) -> Judgement:
    """The verdict of `reply` for the pull request of `facts`. Only evidence that names a file of
    the diff stays, and a discard with no such evidence becomes needs fix."""
    known = set(facts.files)
    evidence = tuple(
        f"`{safe(each.path, 300)}{f':{each.line}' if each.line else ''}`: {safe(each.note)}"
        for each in reply.evidence
        if each.path in known
    )
    reason = safe(reply.reason)
    match reply.verdict:
        case ReplyVerdict.MERGEABLE:
            return Judgement(Verdict.MERGEABLE, reason, evidence, source="model")
        case ReplyVerdict.ISSUE_CHANGED:
            return Judgement(Verdict.ISSUE_CHANGED, reason, evidence, source="model")
        case ReplyVerdict.DISCARD if evidence:
            plan = facts.kind is PullKind.PLAN
            verdict = Verdict.DISCARD_PLAN if plan else Verdict.DISCARD_IMPLEMENTATION
            return Judgement(verdict, reason, evidence, source="model")
        case ReplyVerdict.DISCARD:
            reason = f"The model asked for a discard with no evidence in the diff: {reason}"
        case ReplyVerdict.NEEDS_FIX:
            pass
    return Judgement(Verdict.NEEDS_FIX, reason, evidence, source="model")


def combined_judgement(
    facts: ReviewFacts, replies: Mapping[Reviewer, ReviewReply | SettledReply]
) -> Judgement:
    """The verdict of the pull request from the replies of all reviewers: the strongest one, so the
    pull request is mergeable only when each reviewer says so (#5521)."""
    reviews = tuple((each, model_judgement(facts, replies[each])) for each in Reviewer)
    verdict = min((judged.verdict for _, judged in reviews), key=_STRONGEST.index)
    behind = [(each, judged) for each, judged in reviews if judged.verdict is verdict]
    return Judgement(
        verdict,
        " ".join(f"{_REVIEWER_NAMES[each]}: {judged.reason}" for each, judged in behind),
        tuple(line for _, judged in behind for line in judged.evidence),
        source="model",
        reviews=reviews,
    )


# ── The call ─────────────────────────────────────────────────────────────────────────────────


@dataclass(frozen=True)
class ReviewCall:
    """One call of the step: what it read, how it may write, the verdicts of the pull request so
    far, and the login that last marked the pull request ready (`ready_by`)."""

    store: RoadmapStore
    repo: str
    pull: int
    status: PullStatus
    item: Item
    kind: PullKind
    mode: str
    writes: bool
    rounds: int
    ready_by: str | None = None

    def report(self, result: ReviewResult, reason: str, **fields: Any) -> ReviewReport:
        return ReviewReport(
            repo=self.repo,
            pull=self.pull,
            result=result,
            head=self.status.head_sha,
            kind=self.kind,
            rounds=self.rounds,
            reason=reason,
            **fields,
        )

    @property
    def text(self) -> str:
        """The hash of the issue text now."""
        return body_hashes(self.item.body)[0]

    @property
    def key(self) -> str:
        """The key of a verdict: the pull request, its head and the hash of the issue text."""
        return f"{self.pull}:{self.status.head_sha}:{self.text[:12]}"


def _live_unit(item: Item) -> str | None:
    """The live unit that works on the item, as the watch row reads it: a runner Job
    (`job_holds`) or a stage Job (`stage.job`, #6024)."""
    if job_holds(item):
        return item.job_record.get(ImplementRecordKey.JOB)
    return item.job_record.get(StageRecordKey.JOB) or None


def _guard(
    store: RoadmapStore, repo: str, pull: int, status: PullStatus, head: str | None
) -> ReviewReport | Item:
    """The item of the open pull request, or the report of the guard that stops the call."""

    def stop(result: ReviewResult, reason: str) -> ReviewReport:
        return ReviewReport(repo, pull, result, head=status.head_sha, reason=reason)

    if head is not None and status.head_sha != head:
        return stop(ReviewResult.SKIPPED, "The head moved from the judged head.")
    if not is_bot_author(status.author):
        return stop(ReviewResult.STOPPED, "The author of the pull request is not a bot.")
    number = issue_of_branch(status.head_ref)
    item = store.item(number) if number is not None else None
    if item is None:
        return stop(ReviewResult.SKIPPED, "The branch names no item of the roadmap.")
    if unit := _live_unit(item):
        return stop(ReviewResult.SKIPPED, f"A live Job works on the item: `{unit}`.")
    # `owner/service` is the claim of the Service itself and holds nothing against its jobs.
    if claim_labels(status.labels) or claim_labels(item.labels):
        return stop(ReviewResult.STOPPED, "The item or the pull request holds an owner label.")
    return item


def _comment(call: ReviewCall, key: str, body: str) -> None:
    """Post or update the comment of the step for `key` on the pull request."""
    keyed = review_key_marker(key)
    text = f"{CONST_ROADMAP_REVIEW_COMMENT_MARKER}\n{keyed}\n{body}"
    post_client_job_comment(
        call.repo,
        call.pull,
        JobComment(job=CommentJob.REVIEW, key=key, kind=CommentKind.STATE, body=text),
        client=get_github_session().client,
    )


def _review(call: ReviewCall, bodies: Mapping[str, str]) -> None:
    """Post each body of `bodies` as one COMMENT review of the judged head, unless a review of this
    login already holds the marker of its key: a call that ended after a review and before the
    record then writes no second one (#5521). A review never approves."""
    session = get_github_session()
    client = session.client
    held = [
        review.body
        for review in client.list_pull_reviews(call.repo, call.pull)
        if review.author == session.login
    ]
    for key, body in bodies.items():
        marker = review_key_marker(key)
        if not any(marker in text for text in held):
            text = f"{CONST_ROADMAP_REVIEW_COMMENT_MARKER}\n{marker}\n{body}"
            client.review_pull(call.repo, call.pull, text, call.status.head_sha)


def _acts(judgement: Judgement) -> bool:
    """Whether the step carries out the discard itself: only a discard of a rule. A discard of the
    model alone gets its label and its review. An agent decides the close, and a second agent
    checks the choice (#6024)."""
    return judgement.verdict in _DISCARDS and judgement.source == "rule"


def _may_draft(call: ReviewCall) -> bool:
    """Whether the step may make the ready pull request a draft again: a bot marked it ready, or
    a bot opened it ready. A person who marked it ready decides (#6024)."""
    return is_bot_author(call.ready_by or call.status.author)


def _shares_branch(call: ReviewCall) -> bool:
    """Whether the branch of the pull request holds the work of the other kind too: a plan branch
    that the implement job builds on, or a delivery on the branch of its plan pull request. A
    delete of the branch would lose that work (#6024)."""
    record, branch = call.item.job_record, call.status.head_ref
    if call.kind is PullKind.PLAN:
        return (
            record.get(ImplementRecordKey.BRANCH) == branch
            or record_number(call.item, ImplementRecordKey.PR) == call.pull
        )
    return (
        record.get(StageRecordKey.BRANCH) == branch
        or record_number(call.item, StageRecordKey.PR) == call.pull
    )


def _back(call: ReviewCall) -> str:
    """The first words of the action of a verdict that sends the work back."""
    if call.status.draft:
        return ""
    if _may_draft(call):
        return _DRAFT_AGAIN
    return "a person marked the pull request ready, so it stays ready; "


def _planned(call: ReviewCall, judgement: Judgement) -> str:
    """The next action of the verdict, in words."""
    work = "a new plan" if call.kind is PullKind.PLAN else "a new implementation"
    match judgement.verdict:
        case Verdict.MERGEABLE:
            if call.status.draft:
                return "mark the draft ready for review; a person merges it"
            return "none: the pull request is ready for review; a person merges it"
        case Verdict.NEEDS_FIX:
            if judgement.due is None and call.rounds + 1 >= load_settings().roadmap.review.rounds:
                return (
                    f"{_back(call)}no fix round is left, so the watch row stops the item of a "
                    "draft for a person"
                )
            fix = judgement.due.value if judgement.due else "a fix by an agent"
            return f"{_back(call)}the watch row starts {fix}"
        case Verdict.DISCARD_PLAN | Verdict.DISCARD_IMPLEMENTATION if _acts(judgement):
            return f"delete the branch, close the pull request and return the item for {work}"
        case Verdict.DISCARD_PLAN | Verdict.DISCARD_IMPLEMENTATION:
            return (
                "an agent decides the discard: close the pull request and return the item for "
                f"{work}, or set the label `verdict/mergeable` and run `devops pr ready`, and a "
                "second agent checks the choice"
            )
        case Verdict.ISSUE_CHANGED:
            return f"{_back(call)}the work waits for an update to the issue or to the merged work"


def _round_text(call: ReviewCall, judgement: Judgement) -> str:
    """The count of failed rounds that `judgement` makes, or empty for mergeable."""
    if judgement.verdict is Verdict.MERGEABLE:
        return ""
    count, limit = call.rounds + 1, load_settings().roadmap.review.rounds
    return f", failed round {count} " + (
        f"of {limit}" if count <= limit else f"(the limit is {limit})"
    )


def _verdict_text(call: ReviewCall, judgement: Judgement, label: str) -> str:
    lines = [
        f"**Verdict: {_VERDICT_NAMES[judgement.verdict]}** (`{label}`)"
        f"{_round_text(call, judgement)}, head {call.status.head_sha[:12]}.",
        "",
        f"Reason: {judgement.reason}",
    ]
    if judgement.evidence:
        lines += ["", "Evidence:", *(f"- {line}" for line in judgement.evidence)]
    if judgement.scan_notes:
        lines += ["", "Additional scan findings:", *(f"- {line}" for line in judgement.scan_notes)]
    lines += ["", f"Next step: {_planned(call, judgement)}."]
    return "\n".join(lines)


def _review_bodies(call: ReviewCall, judgement: Judgement, label: str) -> dict[str, str]:
    """The text of each review to post, by its key: one for a verdict of a rule, and one for each
    reviewer of a verdict of the models (#5521)."""
    # The reviews of a second Job on a head need keys of their own, or they are not posted.
    tries = ReviewTries.read(call.item.job_record, call.pull, call.status.head_sha)
    again = f":{tries.last}" if tries.last > 1 or _judges_again(call) else ""
    if not judgement.reviews:
        return {f"{call.key}{again and ':' + again}": _verdict_text(call, judgement, label)}
    result = (
        f"Result of the two reviews: {_VERDICT_NAMES[judgement.verdict]} (`{label}`)"
        f"{_round_text(call, judgement)}. Next step: {_planned(call, judgement)}."
    )
    bodies: dict[str, str] = {}
    for reviewer, judged in judgement.reviews:
        lines = [
            f"**{_REVIEWER_NAMES[reviewer]}: {_VERDICT_NAMES[judged.verdict]}**, head "
            f"{call.status.head_sha[:12]}.",
            "",
            f"Reason: {judged.reason}",
        ]
        if judged.evidence:
            lines += ["", "Evidence:", *(f"- {line}" for line in judged.evidence)]
        if reviewer is Reviewer.DEFECTS and judgement.scan_notes:
            notes = (f"- {line}" for line in judgement.scan_notes)
            lines += ["", "Additional scan findings:", *notes]
        bodies[f"{call.key}:{reviewer.value}{again}"] = "\n".join([*lines, "", result])
    return bodies


def _relabel(call: ReviewCall, label: str) -> None:
    """Add `label`, and remove the other verdict labels that only this step writes."""
    stale = tuple(name for name in call.status.labels if name in OWN_LABELS and name != label)
    if stale:
        remove_pull_labels(call.store, call.pull, stale)
    if label not in call.status.labels:
        add_pull_labels(call.store, call.pull, (label,))


def _return_item(
    store: RoadmapStore, repo: str, pull: int, number: int, kind: PullKind, *, verdict: str = ""
) -> PostedComment:
    """Return item `number` to New with the keys of its plan or its delivery and the keys of the
    step cleared, so the stage job plans it again or the implement job builds its plan again. The
    return comment holds `verdict`, the text of the verdict, when the call has it (#6194)."""
    plan = kind is PullKind.PLAN
    cleared: tuple[Any, ...] = STAGE_REMOVAL_KEYS if plan else DELIVERY_CLEAR_KEYS
    marks: dict[Any, str | int | None] = dict.fromkeys((*cleared, *ReviewRecordKey))
    work = "a new plan" if plan else "a new implementation of its plan"
    comment = (
        f"{CONST_ROADMAP_REVIEW_COMMENT_MARKER}\nThe review discarded pull request #{pull}. The "
        f"item goes back to New for {work}."
    )
    if verdict:
        comment += f"\n\n{verdict}"
    return apply_return(
        store, plan_return(store, number, comment, repo, marks=marks), clear_implement=plan
    )


def _discard(call: ReviewCall, withdraw: Withdraw, verdict: str) -> None:
    """Carry out a discard in an order that a later call can end (#6024): mark the start, delete
    the branch with a lease on the judged head, close the pull request, and return the item. A
    failed delete leaves the pull request open for the next call; after the delete, the next call
    ends the discard on the closed pull request. The return comment on the issue holds `verdict`,
    as the jobs and refine read the comments of the issue only. Then a comment of the step on
    the pull request links to it (#6194). The verdict stays in the review of the head (#5521)."""
    head = call.status.head_sha
    call.store.set_marks(call.item, {ReviewRecordKey.DISCARD: f"{call.pull}:{head}"})
    withdraw(call.status.head_ref, head)
    get_github_session().client.close_pull(call.repo, call.pull)
    posted = _return_item(
        call.store, call.repo, call.pull, call.item.number, call.kind, verdict=verdict
    )
    _comment(
        call,
        head,
        f"The review discarded this pull request. The verdict is on #{call.item.number}: "
        f"{posted.url or call.item.url}.",
    )


def _finish_discard(
    store: RoadmapStore,
    repo: str,
    pull: int,
    status: PullStatus,
    *,
    writes: bool,
    withdraw: Withdraw | None,
) -> ReviewReport:
    """End a discard that this step started on the closed pull request `pull`: delete the branch
    if it is still there, and return the item. A closed pull request with no such mark is skipped."""
    skipped = ReviewReport(
        repo,
        pull,
        ReviewResult.SKIPPED,
        head=status.head_sha,
        reason="The pull request is closed or merged.",
    )
    number = issue_of_branch(status.head_ref)
    item = store.item(number) if number is not None else None
    mark = f"{pull}:{status.head_sha}"
    if status.merged or item is None or item.job_record.get(ReviewRecordKey.DISCARD) != mark:
        return skipped
    kind = pull_kind_of(item, pull, status.title)
    verdict = Verdict.DISCARD_PLAN if kind is PullKind.PLAN else Verdict.DISCARD_IMPLEMENTATION
    action = "delete the branch if it is there, and return the item"
    report = ReviewReport(repo, pull, ReviewResult.JUDGED, head=status.head_sha, kind=kind)
    if not writes:
        return replace(report, verdict=verdict, action=f"Plan: {action}")
    if withdraw is None:
        raise RoadmapImplementError(
            "The step review needs a withdraw to end a discard: the delete of the branch."
        )
    withdraw(status.head_ref, status.head_sha)
    _return_item(store, repo, pull, item.number, kind)
    return replace(report, verdict=verdict, action=action, written=True)


def _record(call: ReviewCall, judgement: Judgement) -> None:
    """Record the verdict: its pull request, its key, the verdict and its source, the count of
    failed rounds, which mergeable does not raise, and the issue text that an Issue changed verdict
    answered. It ends the count of the tries of the head and the mark of its stop."""
    failed = judgement.verdict is not Verdict.MERGEABLE
    head = call.status.head_sha
    tries = ReviewTries.read(call.item.job_record, call.pull, head)
    marks: dict[Any, str | None] = {
        ReviewRecordKey.PULL: str(call.pull),
        ReviewRecordKey.ROUNDS: str(call.rounds + failed),
        ReviewRecordKey.KEY: call.key,
        ReviewRecordKey.VERDICT: judgement.verdict.value,
        ReviewRecordKey.SOURCE: judgement.source,
        ReviewRecordKey.TRIES: tries.answer().text(call.pull, head),
        ReviewRecordKey.STOPPED: None,
    }
    if judgement.verdict is Verdict.ISSUE_CHANGED:
        marks[ReviewRecordKey.TEXT] = call.text
    call.store.set_marks(call.item, marks)


def _log(
    call: ReviewCall, judgement: Judgement | None, failure: FailureClass | None = None
) -> None:
    """The result line of an attempt that judged or failed."""
    names = {"kind": call.kind.value, "mode": call.mode}
    if judgement is not None:
        names |= {"verdict": judgement.verdict.value, "source": judgement.source}
        names |= {f"{each.value}_verdict": own.verdict.value for each, own in judgement.reviews}
    model_calls = len(judgement.reviews) if judgement else int(failure is not None)
    log_job_result(
        RoadmapJob.REVIEW,
        call.repo,
        call.item.number,
        (ReviewResult.JUDGED if judgement else ReviewResult.FAILED).value,
        failure=failure,
        counts={"round": call.rounds + 1, "model_calls": model_calls},
        names=names,
    )


def _judge(
    call: ReviewCall, facts: ReviewFacts, judge: ReviewJudge | None
) -> Judgement | ReviewReport:
    """The verdict of the two reviewers, or the report of a failed call: a pull request gets no
    verdict from one reviewer alone."""
    if judge is None:
        from devops_cli.roadmap.steps.review_judge import GatewayReviewJudge

        judge = GatewayReviewJudge()
    case = read_case(call.repo, call.status, call.item, facts)
    try:
        replies = {reviewer: judge.judge(case, reviewer) for reviewer in Reviewer}
    except RoadmapPullReviewLimitError as exc:
        _log(call, None, FailureClass.LIMIT_REACHED)
        return call.report(ReviewResult.FAILED, str(exc))
    except DevOpsCLIError as exc:
        _log(call, None, FailureClass.PROVIDER)
        return call.report(ReviewResult.FAILED, f"The model call failed: {mask_secrets(str(exc))}")
    return combined_judgement(facts, replies)


def _wait(call: ReviewCall, waiting: Waiting, now: datetime) -> ReviewReport:
    """A wait for the checks. A wait on CI infrastructure logs one line, and with writes it has a
    limit of `roadmap.review.infra_wait_hours` from the first wait of the head (#6024)."""
    if not waiting.infra:
        return call.report(ReviewResult.WAIT, waiting.reason)
    head = call.status.head_sha
    logger.info(
        "The review of %s#%d waits on CI infrastructure at head %s: %s",
        call.repo,
        call.pull,
        head[:12],
        waiting.reason,
    )
    if not call.writes:
        return call.report(ReviewResult.WAIT, waiting.reason)
    waited, _, since = (call.item.job_record.get(ReviewRecordKey.WAIT) or "").partition(" ")
    if waited != head or not since:
        call.store.set_marks(call.item, {ReviewRecordKey.WAIT: f"{head} {now.isoformat()}"})
        return call.report(ReviewResult.WAIT, waiting.reason)
    hours = load_settings().roadmap.review.infra_wait_hours
    if now - datetime.fromisoformat(since) < timedelta(hours=hours):
        return call.report(ReviewResult.WAIT, waiting.reason)
    reason = (
        f"{waiting.reason} The head {head[:12]} waited {hours} hours or more "
        "(`roadmap.review.infra_wait_hours`): an agent runs the failed check again, 1 time, "
        "and comments the evidence when it fails again."
    )
    _comment(call, f"infra-{head}", reason)
    return call.report(ReviewResult.STOPPED, reason, written=True)


def write_verdict(
    call: ReviewCall, judgement: Judgement, *, withdraw: Withdraw | None = None
) -> ReviewReport:
    """Write the verdict of `call`: read the head again, check the discard before the first write,
    then review, label, record and act."""
    now = get_github_session().client.get_pull_status(call.repo, call.pull)
    if now.head_sha != call.status.head_sha or now.state != "open":
        return call.report(
            ReviewResult.SKIPPED, "The head moved, or the pull request closed, after the read."
        )
    label = verdict_label(call.kind, judgement.verdict) or ""
    acts = _acts(judgement)
    if acts and _shares_branch(call):
        reason = (
            "The branch of this pull request holds the work of the plan and of its delivery, so "
            "an agent decides the discard, and a second agent checks the choice. Reason of the "
            f"review: {judgement.reason}"
        )
        _comment(call, "shared", reason)
        return call.report(ReviewResult.STOPPED, reason, verdict=judgement.verdict, written=True)
    if acts and withdraw is None:
        raise RoadmapImplementError(
            "The step review needs a withdraw to discard: the delete of the branch."
        )
    _review(call, _review_bodies(call, judgement, label))
    _relabel(call, label)
    if acts and withdraw is not None:
        _discard(call, withdraw, _verdict_text(call, judgement, label))
    else:
        # The record comes before the ready mark: when that call fails, the watch row reads the
        # verdict and marks the draft in its next round (#5521).
        _record(call, judgement)
        if judgement.verdict is Verdict.MERGEABLE and call.status.draft:
            draft = read_ready_draft(call.repo, call.pull, store=call.store, status=now)
            mark_ready(call.repo, call.pull, expected_head=call.status.head_sha, draft=draft)
            if call.kind is PullKind.PLAN:
                call.store.set_marks(call.item, {StageRecordKey.READY: str(call.pull)})
        elif judgement.verdict in _BACK_TO_DRAFT and not call.status.draft and _may_draft(call):
            mark_draft(call.repo, call.pull, expected_head=call.status.head_sha)
    return call.report(
        ReviewResult.JUDGED,
        judgement.reason,
        verdict=judgement.verdict,
        label=label,
        due=judgement.due,
        evidence=judgement.evidence,
        action=_planned(call, judgement),
        written=True,
    )


def _judges_again(call: ReviewCall) -> bool:
    """Whether this call judges a head again after a person cleared its stop."""
    return stopped_head(call.item.job_record, call.pull, call.status.head_sha)


def _holds(call: ReviewCall, judgement: Judgement | None) -> bool:
    """Whether the head and the issue text already have this verdict: a rule verdict that the
    record and the label hold, or a verdict of the model, which only a new head or a new text asks
    again. The rules run on each call; only the model call is saved (#6024). A head with no verdict
    label, or one whose stop was cleared, holds no verdict (`review_next`, #5521)."""
    record = call.item.job_record
    if record.get(ReviewRecordKey.KEY) != call.key or _judges_again(call):
        return False
    if judgement is None:
        labelled = any(name in VERDICT_LABEL_NAMES for name in call.status.labels)
        return labelled and record.get(ReviewRecordKey.SOURCE) == "model"
    label = verdict_label(call.kind, judgement.verdict)
    return record.get(ReviewRecordKey.VERDICT) == judgement.verdict.value and (
        label in call.status.labels
    )


def _scan_outcome(
    call: ReviewCall, scanner: ReviewScanner | None
) -> tuple[Judgement | Waiting | None, tuple[str, ...]]:
    """Run or inspect the scan Job for `call` when `scanner` is configured (ADR 0076, #8730)."""
    if scanner is None:
        return None, ()
    base = call.status.base_ref or call.status.default_branch or "main"
    scan = scanner.check_or_start(call.repo, call.pull, call.status.head_sha, base)
    if scan.running:
        return Waiting(f"Review scan Job `{scan.job_name}` is running."), ()
    blocking = [f for f in scan.findings if f.is_blocking]
    advisory = tuple(f.format_line() for f in scan.findings if not f.is_blocking)[:EVIDENCE_LINES]
    if blocking:
        return (
            Judgement(
                Verdict.NEEDS_FIX,
                f"Scan Job `{scan.job_name}` reported {len(blocking)} high or critical "
                "finding(s) on changed lines.",
                tuple(f.format_line() for f in blocking[:EVIDENCE_LINES]),
                source="rule",
                scan_notes=advisory,
            ),
            advisory,
        )
    return None, advisory


def _deliver_verdict(
    call: ReviewCall,
    judged: Judgement,
    *,
    scan_notes: tuple[str, ...],
    withdraw: Withdraw | None,
) -> ReviewReport:
    if scan_notes and not judged.scan_notes:
        judged = replace(judged, scan_notes=scan_notes)
    _log(call, judged)
    if not call.writes:
        return call.report(
            ReviewResult.JUDGED,
            judged.reason,
            verdict=judged.verdict,
            label=verdict_label(call.kind, judged.verdict) or "",
            due=judged.due,
            evidence=judged.evidence,
            action=f"Plan: {_planned(call, judged)}",
        )
    return write_verdict(call, judged, withdraw=withdraw)


def run_review(
    store: RoadmapStore,
    repo: str,
    pull: int,
    *,
    head: str | None = None,
    confirm: bool = False,
    judge: ReviewJudge | None = None,
    withdraw: Withdraw | None = None,
    mode: RowMode | None = None,
    now: datetime | None = None,
    scanner: ReviewScanner | None = None,
) -> ReviewReport:
    """Give pull request `pull` of `repo` one verdict (#5969), as the module text says. The step
    writes only with `confirm` in the mode `on`, and a discard of a rule then needs `withdraw`.
    The attempt context takes the model call of the verdict, so the result line holds
    `input_tokens_max`, `model` and `route` (#10689)."""
    with attempt_context():
        return _run_review(
            store,
            repo,
            pull,
            head=head,
            confirm=confirm,
            judge=judge,
            withdraw=withdraw,
            mode=mode,
            now=now,
            scanner=scanner,
        )


def _run_review(
    store: RoadmapStore,
    repo: str,
    pull: int,
    *,
    head: str | None,
    confirm: bool,
    judge: ReviewJudge | None,
    withdraw: Withdraw | None,
    mode: RowMode | None,
    now: datetime | None,
    scanner: ReviewScanner | None,
) -> ReviewReport:
    """The body of `run_review`, inside the attempt context."""
    settings = load_settings().roadmap.review
    mode = mode or settings.mode
    if mode == "off":
        return ReviewReport(repo, pull, ReviewResult.SKIPPED, reason="roadmap.review.mode is off.")
    writes = confirm and mode == "on"
    status = get_github_session().client.get_pull_status(repo, pull)
    if status.state != "open":
        return _finish_discard(store, repo, pull, status, writes=writes, withdraw=withdraw)
    guarded = _guard(store, repo, pull, status, head)
    if isinstance(guarded, ReviewReport):
        return guarded
    facts = read_facts(store, repo, pull, status, guarded)
    call = ReviewCall(
        store=store,
        repo=repo,
        pull=pull,
        status=status,
        item=guarded,
        kind=facts.kind,
        mode=mode,
        writes=writes,
        rounds=review_rounds(guarded.job_record, pull),
        ready_by=facts.ready_by,
    )
    outcome = rule_judgement(facts)
    scan_notes: tuple[str, ...] = ()
    if outcome is None:
        outcome, scan_notes = _scan_outcome(call, scanner)
    if isinstance(outcome, Waiting):
        return _wait(call, outcome, now or datetime.now(UTC))
    if _holds(call, outcome):
        return call.report(
            ReviewResult.SKIPPED, "This head and this issue text hold their verdict."
        )
    judged = outcome if outcome is not None else _judge(call, facts, judge)
    if isinstance(judged, ReviewReport):
        return judged
    return _deliver_verdict(call, judged, scan_notes=scan_notes, withdraw=withdraw)


__all__ = [
    "OWN_LABELS",
    "SCAN_FINDINGS_MARKER",
    "ClusterReviewScanner",
    "DueFix",
    "Judgement",
    "ReviewCall",
    "ReviewJudge",
    "ReviewReport",
    "ReviewResult",
    "ReviewScanner",
    "ScanFinding",
    "ScanStatus",
    "Waiting",
    "Withdraw",
    "combined_judgement",
    "emit_scan_findings_line",
    "model_judgement",
    "parse_scan_findings_log",
    "rule_judgement",
    "run_review",
    "write_verdict",
]
