"""The step `review` on the phases `prepare`, `agent` and `publish` (#7426).

Each phase runs in its own container of `devops-cli-runner` and exchanges files under `--work`:

- `prepare` (App key, no AI key) checks guards, reads facts (`read_facts`), evaluates rules
  (`rule_judgement`), clones the repository into `work/`, writes `state/state.json` and, when the
  model must decide, `work/input.json`, and returns one JSON result line.
- `agent` (AI key only, no App key, no `state/` mount) reads `work/input.json`, gets the replies of
  the two reviewers and checks them against the clone (`review_confirm`), and writes
  `out/verdict.json` and `out/summary.json`.
- `publish` (App key, `--work` and `--work/state` mounted read-only) reads `state/state.json` and
  `out/verdict.json` as data (`read_run_file`, `read_output`), reconstructs model verdicts against
  `state.files` (`combined_judgement`), writes the verdict label, COMMENT review, and next action
  (including branch delete via `withdraw` on a rule discard), and returns one JSON result line.
"""

from __future__ import annotations

import json
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING, Any, Final, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from devops_cli.ai.client.models import AgentLimitReachedError
from devops_cli.config.constants import (
    CONST_GITHUB_APP_PREPARE_TOKEN_PERMISSIONS,
    CONST_GITHUB_CLONE_URL,
    CONST_ROADMAP_PHASE_INPUT_FILE,
    CONST_ROADMAP_PHASE_JSON_MAX_BYTES,
    CONST_ROADMAP_PHASE_STATE_FILE,
    CONST_ROADMAP_PHASE_SUMMARY_FILE,
    publish_token_permissions,
)
from devops_cli.config.settings import load_settings
from devops_cli.core.process import acts_as_github_app, token_permissions_scope
from devops_cli.exceptions import DevOpsCLIError
from devops_cli.exceptions.roadmap import PhaseOutputError, RoadmapPullReviewLimitError
from devops_cli.github.client import PullStatus
from devops_cli.github.session import get_github_session
from devops_cli.roadmap.failure import FailureClass, failure_class_of
from devops_cli.roadmap.job_result import attempt_context
from devops_cli.roadmap.phases.checkout import clone_branch
from devops_cli.roadmap.phases.files import (
    AgentSummary,
    RunFolders,
    read_output,
    read_run_file,
    write_json,
)
from devops_cli.roadmap.phases.run_counts import report_run_counts, tallied_run, write_run_counts
from devops_cli.roadmap.pr_verdict import PullKind, Verdict, verdict_label
from devops_cli.roadmap.shared_state import install_shared_windows
from devops_cli.roadmap.steps.review import (
    DueFix,
    Judgement,
    ReviewCall,
    ReviewJudge,
    ReviewReport,
    ReviewResult,
    Waiting,
    Withdraw,
    _finish_discard,
    _guard,
    _holds,
    _log,
    _planned,
    _wait,
    combined_judgement,
    rule_judgement,
    write_verdict,
)
from devops_cli.roadmap.steps.review_facts import (
    RelatedPull,
    ReviewCase,
    Reviewer,
    ReviewFacts,
    ReviewReply,
    SettledReply,
    read_case,
    read_facts,
)
from devops_cli.roadmap.steps.review_state import review_rounds
from devops_cli.roadmap.stores.store import ReviewRecordKey, RoadmapStore
from devops_cli.security.sanitizer import mask_secrets

if TYPE_CHECKING:
    from devops_cli.config.defaults import RowMode

# The verdict file written by `agent` under `out/` and read as data by `publish`.
REVIEW_VERDICT_FILE: Final[str] = "verdict.json"

# Clone the pull request repository into `work` and return the checkout path.
ReviewClone = Callable[[str, PullStatus, int, Path], Path]


class _PhaseModel(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class ReviewJudgementData(_PhaseModel):
    """Serializable representation of a rule `Judgement` stored in `state/state.json`."""

    verdict: str
    reason: str
    evidence: tuple[str, ...] = ()
    due: str | None = None
    source: str = "rule"

    @classmethod
    def from_judgement(cls, judgement: Judgement) -> ReviewJudgementData:
        return cls(
            verdict=judgement.verdict.value,
            reason=judgement.reason,
            evidence=judgement.evidence,
            due=judgement.due.value if judgement.due is not None else None,
            source=judgement.source,
        )

    def to_judgement(self) -> Judgement:
        return Judgement(
            verdict=Verdict(self.verdict),
            reason=self.reason,
            evidence=self.evidence,
            due=DueFix(self.due) if self.due is not None else None,
            source=self.source,
        )


class ReviewState(_PhaseModel):
    """`state/state.json`, written by `prepare` and read read-only by `publish`."""

    repo: str
    pull: int
    item: int = 0
    head: str = ""
    kind: str = ""
    mode: str = "plan"
    rounds: int = 0
    ready_by: str | None = None
    files: tuple[str, ...] = ()
    checkout: str = ""
    ended: bool = False
    finish_discard: bool = False
    status: dict[str, Any] | None = None
    rule_judgement: ReviewJudgementData | None = None
    waiting_reason: str = ""
    waiting_infra: bool = False


class ReviewInput(_PhaseModel):
    """`work/input.json`, written by `prepare` and read by `agent`."""

    repo: str
    pull: int
    head: str
    item: int
    kind: str
    title: str
    issue: str
    plan: str
    diff: str
    files: tuple[str, ...]
    related: tuple[tuple[int, tuple[str, ...]], ...] = ()
    unnamed_criteria: tuple[str, ...] = ()
    comments: str = ""
    checkout: str = ""

    @classmethod
    def from_case(
        cls,
        repo: str,
        head: str,
        item: int,
        case: ReviewCase,
        *,
        checkout: str = "",
    ) -> ReviewInput:
        return cls(
            repo=repo,
            pull=case.pull,
            head=head,
            item=item,
            kind=case.kind.value,
            title=case.title,
            issue=case.issue,
            plan=case.plan,
            diff=case.diff,
            files=case.files,
            related=tuple((rel.number, rel.files) for rel in case.related),
            unnamed_criteria=case.unnamed_criteria,
            comments=case.comments,
            checkout=checkout,
        )

    def to_case(self) -> ReviewCase:
        return ReviewCase(
            kind=PullKind(self.kind),
            pull=self.pull,
            title=self.title,
            issue=self.issue,
            plan=self.plan,
            diff=self.diff,
            files=self.files,
            related=tuple(RelatedPull(number, files) for number, files in self.related),
            unnamed_criteria=self.unnamed_criteria,
            comments=self.comments,
        )


class ReviewVerdictFile(_PhaseModel):
    """`out/verdict.json`, written by `agent` and read as data by `publish`: the reply of each
    reviewer after the confirm run, or the error of the call that failed and its
    failure class."""

    status: Literal["ok", "limit_reached", "failed"] = "ok"
    replies: dict[Reviewer, SettledReply | ReviewReply] = Field(default_factory=dict)
    error: str = ""
    failure_class: FailureClass | None = None


@dataclass(frozen=True)
class ReviewPhaseReport:
    """One JSON result line for an intermediate phase (`prepare` handoff or `agent`)."""

    phase: str
    repo: str
    pull: int
    head: str
    status: str

    def to_json(self) -> str:
        return json.dumps(
            {
                "job": "review",
                "phase": self.phase,
                "repo": self.repo,
                "pull": self.pull,
                "head": self.head,
                "result": self.status,
                "written": False,
            }
        )


def open_review_clone(repo: str, status: PullStatus, item: int, work: Path) -> Path:
    """Clone `repo` into `work` on the pull request head branch without pushing."""
    clone = clone_branch(
        work,
        url=CONST_GITHUB_CLONE_URL.format(repo=repo),
        issue=item,
        branch=status.head_ref,
        authors=False,
    )
    return clone.path


def _read_state(folders: RunFolders) -> ReviewState:
    data = read_run_file(
        folders,
        folders.state,
        CONST_ROADMAP_PHASE_STATE_FILE,
        limit=CONST_ROADMAP_PHASE_JSON_MAX_BYTES,
    )
    try:
        return ReviewState.model_validate_json(data)
    except ValidationError as exc:
        raise PhaseOutputError(
            f"The review state file is not of its model: {exc.error_count()} error(s)"
        ) from None


def _read_verdict(folders: RunFolders) -> ReviewVerdictFile:
    data = read_output(
        folders,
        REVIEW_VERDICT_FILE,
        limit=CONST_ROADMAP_PHASE_JSON_MAX_BYTES,
    )
    try:
        return ReviewVerdictFile.model_validate_json(data)
    except ValidationError as exc:
        raise PhaseOutputError(
            f"The review verdict file is not of its model: {exc.error_count()} error(s)"
        ) from None


def prepare_phase(
    store: RoadmapStore,
    repo: str,
    pull: int,
    *,
    head: str | None = None,
    folders: RunFolders,
    clone: ReviewClone | None = None,
    mode: RowMode | None = None,
) -> ReviewReport | ReviewPhaseReport:
    """`--phase prepare`: read facts, clone repo, and write review input and state under `--work`."""
    with token_permissions_scope(CONST_GITHUB_APP_PREPARE_TOKEN_PERMISSIONS):
        install_shared_windows(repo, optional=not acts_as_github_app())
        folders.make()
        settings = load_settings().roadmap.review
        active_mode = mode or settings.mode
        if active_mode == "off":
            write_json(
                folders.state / CONST_ROADMAP_PHASE_STATE_FILE,
                ReviewState(repo=repo, pull=pull, mode=active_mode, ended=True),
            )
            return ReviewReport(
                repo, pull, ReviewResult.SKIPPED, reason="roadmap.review.mode is off."
            )

        status = get_github_session().client.get_pull_status(repo, pull)
        if status.state != "open":
            mark = f"{pull}:{status.head_sha}"
            from devops_cli.git.branch_form import issue_of_branch

            number = issue_of_branch(status.head_ref)
            item = store.item(number) if number is not None else None
            has_discard = (
                not status.merged
                and item is not None
                and item.job_record.get(ReviewRecordKey.DISCARD) == mark
            )
            if has_discard:
                write_json(
                    folders.state / CONST_ROADMAP_PHASE_STATE_FILE,
                    ReviewState(
                        repo=repo,
                        pull=pull,
                        head=status.head_sha,
                        mode=active_mode,
                        finish_discard=True,
                        status=status.model_dump(mode="json"),
                    ),
                )
                return ReviewPhaseReport(
                    phase="prepare",
                    repo=repo,
                    pull=pull,
                    head=status.head_sha,
                    status="prepared",
                )
            write_json(
                folders.state / CONST_ROADMAP_PHASE_STATE_FILE,
                ReviewState(
                    repo=repo, pull=pull, head=status.head_sha, mode=active_mode, ended=True
                ),
            )
            return ReviewReport(
                repo,
                pull,
                ReviewResult.SKIPPED,
                head=status.head_sha,
                reason="The pull request is closed or merged.",
            )

        guarded = _guard(store, repo, pull, status, head)
        if isinstance(guarded, ReviewReport):
            write_json(
                folders.state / CONST_ROADMAP_PHASE_STATE_FILE,
                ReviewState(
                    repo=repo, pull=pull, head=status.head_sha, mode=active_mode, ended=True
                ),
            )
            return guarded

        facts = read_facts(store, repo, pull, status, guarded)
        rounds = review_rounds(guarded.job_record, pull)
        call = ReviewCall(
            store=store,
            repo=repo,
            pull=pull,
            status=status,
            item=guarded,
            kind=facts.kind,
            mode=active_mode,
            writes=False,
            rounds=rounds,
            ready_by=facts.ready_by,
        )
        outcome = rule_judgement(facts)
        if isinstance(outcome, Waiting):
            write_json(
                folders.state / CONST_ROADMAP_PHASE_STATE_FILE,
                ReviewState(
                    repo=repo,
                    pull=pull,
                    item=guarded.number,
                    head=status.head_sha,
                    kind=facts.kind.value,
                    mode=active_mode,
                    rounds=rounds,
                    ready_by=facts.ready_by,
                    files=facts.files,
                    status=status.model_dump(mode="json"),
                    waiting_reason=outcome.reason,
                    waiting_infra=outcome.infra,
                ),
            )
            return ReviewPhaseReport(
                phase="prepare",
                repo=repo,
                pull=pull,
                head=status.head_sha,
                status="prepared",
            )

        if _holds(call, outcome):
            write_json(
                folders.state / CONST_ROADMAP_PHASE_STATE_FILE,
                ReviewState(
                    repo=repo, pull=pull, head=status.head_sha, mode=active_mode, ended=True
                ),
            )
            return call.report(
                ReviewResult.SKIPPED, "This head and this issue text hold their verdict."
            )

        cloner = clone or open_review_clone
        checkout = cloner(repo, status, guarded.number, folders.work)
        state = ReviewState(
            repo=repo,
            pull=pull,
            item=guarded.number,
            head=status.head_sha,
            kind=facts.kind.value,
            mode=active_mode,
            rounds=rounds,
            ready_by=facts.ready_by,
            files=facts.files,
            checkout=str(checkout),
            status=status.model_dump(mode="json"),
            rule_judgement=ReviewJudgementData.from_judgement(outcome)
            if outcome is not None
            else None,
        )
        write_json(folders.state / CONST_ROADMAP_PHASE_STATE_FILE, state)
        if outcome is None:
            case = read_case(store, repo, status, guarded, facts)
            review_input = ReviewInput.from_case(
                repo, status.head_sha, guarded.number, case, checkout=str(checkout)
            )
            write_json(folders.work / CONST_ROADMAP_PHASE_INPUT_FILE, review_input)
        return ReviewPhaseReport(
            phase="prepare",
            repo=repo,
            pull=pull,
            head=status.head_sha,
            status="prepared",
        )


def _replies(
    case: ReviewCase, judge: ReviewJudge, *, source: Path, head: str
) -> Mapping[Reviewer, SettledReply | ReviewReply]:
    """The settled replies of the two reviewers. The judge asks both about a plan. For a delivery it
    asks the reviewer of the issue only, because the reviewer of defects reads the clone."""
    from devops_cli.roadmap.steps.review_confirm import delivery_replies, settled_replies

    if case.kind is PullKind.PLAN:
        asked = {each: judge.judge(case, each) for each in Reviewer}
        return settled_replies(case, asked, source=source, head=head)
    return delivery_replies(case, judge.judge(case, Reviewer.ISSUE), source=source, head=head)


def agent_phase(
    folders: RunFolders,
    *,
    judge: ReviewJudge | None = None,
) -> ReviewPhaseReport | None:
    """`--phase agent`: get the replies of the two reviewers on `work/input.json`, one after the
    other and with no reply of one in the request of the other, let the confirm run settle them
    (`_replies`), and write `out/verdict.json`.

    Makes no GitHub call and reads no `state/` file. Returns None when `prepare` left no
    `work/input.json` (early end or rule verdict).
    """
    inputs_file = folders.work / CONST_ROADMAP_PHASE_INPUT_FILE
    if not inputs_file.is_file():
        return None
    inputs = ReviewInput.model_validate_json(inputs_file.read_text(encoding="utf-8"))
    if judge is None:
        from devops_cli.roadmap.steps.review_judge import GatewayReviewJudge

        judge = GatewayReviewJudge()
    limit = ""
    case = inputs.to_case()
    with tallied_run() as tally, attempt_context() as attempt:
        try:
            replies = _replies(case, judge, source=Path(inputs.checkout), head=inputs.head)
        except RoadmapPullReviewLimitError as exc:
            verdict = ReviewVerdictFile(status="limit_reached", error=str(exc))
            limit = "token_budget"
        except AgentLimitReachedError as exc:
            verdict = ReviewVerdictFile(status="limit_reached", error=mask_secrets(str(exc)))
            limit = exc.limit.replace(" ", "_")
        except DevOpsCLIError as exc:
            verdict = ReviewVerdictFile(
                status="failed",
                error=f"The model call failed: {mask_secrets(str(exc))}",
                failure_class=failure_class_of(exc),
            )
        else:
            verdict = ReviewVerdictFile(status="ok", replies=dict(replies))

    out = folders.make_out()
    write_json(out / REVIEW_VERDICT_FILE, verdict)
    write_json(out / CONST_ROADMAP_PHASE_SUMMARY_FILE, AgentSummary())
    counts = tally.counts(stop_reason=verdict.status, limit=limit, tool_calls=attempt.tool_calls)
    write_run_counts(out, counts)
    return ReviewPhaseReport(
        phase="agent",
        repo=inputs.repo,
        pull=inputs.pull,
        head=inputs.head,
        status=verdict.status,
    )


def _resolve_publish_judgement(
    call: ReviewCall,
    state: ReviewState,
    folders: RunFolders,
) -> Judgement | ReviewReport:
    """Resolve the `Judgement` for `publish_phase` from `state` or `out/verdict.json`."""
    if state.rule_judgement is not None:
        return state.rule_judgement.to_judgement()
    verdict_file = _read_verdict(folders)
    if verdict_file.status == "limit_reached":
        _log(call, None, FailureClass.LIMIT_REACHED)
        return call.report(ReviewResult.FAILED, verdict_file.error)
    if verdict_file.status == "failed" or set(verdict_file.replies) != set(Reviewer):
        _log(call, None, verdict_file.failure_class or FailureClass.PROVIDER)
        return call.report(
            ReviewResult.FAILED,
            verdict_file.error or "The agent phase gave no reply of each reviewer.",
        )
    facts = ReviewFacts(
        pull=call.pull,
        kind=call.kind,
        head=call.status.head_sha,
        item_number=call.item.number,
        files=state.files,
    )
    return combined_judgement(facts, verdict_file.replies)


def publish_phase(
    store: RoadmapStore,
    repo: str,
    pull: int,
    *,
    folders: RunFolders,
    confirm: bool = False,
    withdraw: Withdraw | None = None,
    mode: RowMode | None = None,
    now: datetime | None = None,
) -> ReviewReport | None:
    """`--phase publish`: read state and verdict read-only and write verdict/action to GitHub.
    The counts of the agent phase become the termination message of the container (#4589)."""
    report_run_counts(folders)
    with token_permissions_scope(publish_token_permissions(workflows=False)):
        install_shared_windows(repo, optional=not acts_as_github_app())
        state = _read_state(folders)
        if (state.repo, state.pull) != (repo, pull):
            raise PhaseOutputError("The review state file names another pull request")
        if state.ended:
            return None
        active_mode = mode or load_settings().roadmap.review.mode
        writes = confirm and active_mode == "on"
        if state.status is None:
            raise PhaseOutputError("The review state file holds no pull request status")
        status = PullStatus.model_validate(state.status)
        if state.finish_discard:
            return _finish_discard(store, repo, pull, status, writes=writes, withdraw=withdraw)
        item = store.item(state.item)
        if item is None:
            return ReviewReport(
                repo,
                pull,
                ReviewResult.SKIPPED,
                head=status.head_sha,
                reason="The branch names no item of the roadmap.",
            )
        call = ReviewCall(
            store=store,
            repo=repo,
            pull=pull,
            status=status,
            item=item,
            kind=PullKind(state.kind),
            mode=active_mode,
            writes=writes,
            rounds=state.rounds,
            ready_by=state.ready_by,
        )
        if state.waiting_reason:
            return _wait(
                call,
                Waiting(state.waiting_reason, infra=state.waiting_infra),
                now or datetime.now(UTC),
            )

        judged = _resolve_publish_judgement(call, state, folders)
        if isinstance(judged, ReviewReport):
            return judged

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


__all__ = [
    "REVIEW_VERDICT_FILE",
    "ReviewClone",
    "ReviewInput",
    "ReviewJudgementData",
    "ReviewPhaseReport",
    "ReviewState",
    "ReviewVerdictFile",
    "agent_phase",
    "open_review_clone",
    "prepare_phase",
    "publish_phase",
]
