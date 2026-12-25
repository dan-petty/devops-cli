"""The roadmap step `fix-checks`: repair a failed check on a pull request (#5023).

Enforces safety bounds:
- Bot pull requests only.
- Skip an item that a live implement Job holds: the Job owns its branch (#5983).
- Stop on an owner/* label but the Service's own `owner/service` (`claim_labels`, #5027).
- Skip when the head commit moved, also when the lease of the push finds that it moved (#5027).
- Skip a head and check whose last round ended failed, stopped or wait (#5983). A round that did not
  judge the work, such as one that the model gateway ended, records no end (`is_lost`, #11284), so
  the next attempt of the watch row runs on the same head and check. A Job with no result line and
  a failure class whose action is not `retry`, such as `oom` with `raise_limit`, ends its unit and
  gets no next attempt (#11524).
- Soft cap of `roadmap.fix_checks.soft_cap_rounds` rounds, 3 by default, extendable when the error
  count decreases (#9492).
- Hard cap of 5 rounds.
- At most 3 distinct heads per pull request with a failed check. A head whose checks pass goes to
  the ready path first, so the head that the third repair pushes can be marked ready (#5983).

The round repairs the check that `check` names, which the watch row gives the fix-checks Job, or
else the first failed check (#5027). A named check that does not fail on the head is skipped. With
`ready_only`, the watch row runs only the ready path in the Service pod: a head with a failed check
is skipped with no repair and no comment, and the next round of the row judges it (#6018).

The repair is one run of the agent (`phases/agent.py`) on the failed check and its log, in the
branch, rebased onto the default branch when it is behind it (#6639). The checks of the Job on the
fix are the hooks of the repository; the checks of the pull request are the authority. A run that
adds no commit on a rebased branch pushes the rebase alone, with the result `rebased`, so the new
head gets new checks. A comment tells of each pushed repair.

A round with the check `roadmap review` repairs the findings that the step `review` posted on a green
head (#5521). The reviews of the App are the log of that round, and the cap of `roadmap.review.rounds`
bounds it. In mode `on` of the reviews, the ready path marks only a head that passed them.

The step writes only with `confirm` (#5971). Without it, the step returns `planned` with the action
that it would take, and writes nothing to GitHub, to the store or to the branch. With it, the
caller gives a `Repair`, and the round runs on the phases `prepare`, `agent` and `publish`
(`fix_checks_phases.py`, #6601): `judge_round` judges the bounds, the checks and the caps with no
agent code; the agent works in the checkout with no GitHub call; and `publish` writes one commit of
the bot for the patch, on the base, and pushes once with a lease on the judged head. The base is
the judged head, or the tip of main (`onto`) that `prepare` recorded for a rebased branch. The
step does not wait for the checks after its push: a later call that finds the draft that it
repaired, or a draft that its implement Job left at the draft (#6559), with every check passing
marks the draft ready when `draft_readiness` allows it.
"""

from __future__ import annotations

import json
import re
from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any, Final

from devops_cli.config.constants import (
    CONST_ROADMAP_FIX_CHECKS_COMMENT_MARKER,
    CONST_ROADMAP_OWNER_SERVICE,
    CONST_ROADMAP_REVIEW_KEY_MARKER,
)
from devops_cli.config.settings import load_settings
from devops_cli.exceptions.roadmap import RoadmapImplementError
from devops_cli.git.branch_form import parse_branch
from devops_cli.github.check_verdict import (
    CheckBucket,
    CheckVerdictSummary,
    PRCheckItem,
    read_check_runs,
)
from devops_cli.github.client import PullStatus
from devops_cli.github.review_records import open_defect_lenses
from devops_cli.github.session import get_github_session
from devops_cli.roadmap.claim import claim_labels
from devops_cli.roadmap.failure import FailureClass, FailureEvidence, classify_failure
from devops_cli.roadmap.fence import code_fence
from devops_cli.roadmap.fix_checks_row import (
    class_of,
    conflict_resolved,
    unit_records,
    units_text,
)
from devops_cli.roadmap.implement.implement_pull import (
    Answer,
    DraftKind,
    failed_log,
    kind_of,
    read_draft,
)
from devops_cli.roadmap.item_comments import HeldComment, held_comments
from devops_cli.roadmap.phases.agent import AgentReport, AgentRequest
from devops_cli.roadmap.phases.publish import NewTree, Published, PublishTarget
from devops_cli.roadmap.refine.refine import sanitize_text
from devops_cli.roadmap.soft_cap_defaults import soft_cap_value
from devops_cli.roadmap.soft_cap_points import (
    REPAIR_ROUNDS_POINT,
    SoftCapCase,
    close_extensions,
    extension,
    keep_extension,
)
from devops_cli.roadmap.status_sync import job_holds
from devops_cli.roadmap.steps.ready import draft_readiness, mark_ready
from devops_cli.roadmap.steps.review_state import (
    REVIEW_FIX_CHECK,
    review_needs_fix,
    review_passed,
)
from devops_cli.roadmap.stores.comment_registry import CommentJob, CommentKind, JobComment
from devops_cli.roadmap.stores.job_comments import post_client_job_comment
from devops_cli.roadmap.stores.store import (
    FixChecksRecordKey,
    FixChecksResult,
    FixConflictRecordKey,
    ImplementRecordKey,
    ImplementResult,
    Item,
    JobRecord,
    RoadmapStore,
)
from devops_cli.security.sanitizer import mask_secrets

_BOT_SUFFIX: Final[str] = "[bot]"
# The marker of the comment of the step on a pull request (ADR 0049).
MARKER: Final[str] = CONST_ROADMAP_FIX_CHECKS_COMMENT_MARKER
# The distinct heads with a failed check that the step repairs on one pull request.
_MAX_HEADS: Final[int] = 3


@dataclass(frozen=True)
class FixChecksReport:
    """The outcome of the fix-checks step for a pull request. `failure` is the class of a round
    that failed or waits, when the step knows it: the class of the agent run, or `ci_infra` for a
    wait. The result line gives it in the key `class`, and the watch row writes it on the
    `roadmap job result:` line of the Job (#8188). `held_by_record` says that an open `defects`
    review record kept the draft, so the round is no judgement of the head (#11455)."""

    repo: str
    pull: int
    result: FixChecksResult
    head: str = ""
    rounds: int = 0
    errors: int = 0
    reason: str = ""
    tokens: int | None = None
    failure: FailureClass | None = None
    held_by_record: bool = False

    def to_json(self) -> str:
        data: dict[str, Any] = {
            "job": "fix_checks",
            "repo": self.repo,
            "pull": self.pull,
            "result": self.result.value,
        }
        if self.head:
            data["head"] = self.head
        if self.rounds:
            data["rounds"] = self.rounds
        if self.errors:
            data["errors"] = self.errors
        if self.reason:
            data["reason"] = self.reason
        if self.tokens is not None:
            data["tokens"] = self.tokens
        if self.failure is not None:
            data["class"] = self.failure.value
        return json.dumps(data)


def count_errors(log: str) -> int:
    """Count the errors reported in a failed check log."""
    if not log or not log.strip():
        return 0
    if match := re.search(r"(\d+)\s+failed", log):
        return int(match.group(1))
    if match := re.search(r"Found\s+(\d+)\s+error", log, re.IGNORECASE):
        return int(match.group(1))
    if match := re.search(r"(\d+)\s+error", log, re.IGNORECASE):
        return int(match.group(1))
    lines_with_errors = sum(
        1 for line in log.splitlines() if re.search(r"\b(ERROR|FAILED|FAIL|error:)\b", line)
    )
    return lines_with_errors if lines_with_errors > 0 else 1


def dry_run_fix_checks(repo: str, pull: int) -> tuple[tuple[Any, ...], tuple[Any, ...]]:
    """Return empty request tuples for dry run (#5023)."""
    return (), ()


def is_bot_author(author: str) -> bool:
    """Check if the pull request author is a bot."""
    if not author:
        return False
    if author.endswith(_BOT_SUFFIX) or author.endswith("-bot"):
        return True
    if author == CONST_ROADMAP_OWNER_SERVICE:
        return True
    bot = load_settings().service.github_app.bot_login
    return bool(bot and author == bot)


def has_owner_label(labels: Sequence[str]) -> bool:
    """Whether `labels` hold an owner/* label that claims against the Service: `owner/agent`,
    `owner/human` or another of the family, but not `owner/service` (#5027)."""
    return bool(claim_labels(labels))


@dataclass(frozen=True)
class PullCheckout:
    """The clone on the head branch of a pull request, at the judged head (#5971, #3702): its
    path, in the work folder of the run, and `base`, the tip of the default branch that the clone
    read, or empty when the checkout reads none."""

    path: Path
    base: str = ""


# The push of a real branch clone: target, clone_path, default_branch, message, claim check.
Publisher = Callable[[PublishTarget, Path, str, str, Callable[[NewTree], None]], Published | None]


@dataclass(frozen=True)
class Repair:
    """What a confirmed round of the step uses, by phase (#5971, #6601).

    - `prepare`: `checkout` clones the repository into the work folder, on the head branch of the
      pull request.
    - `agent`: `agent` runs the agent on its request, in the checkout, which makes commits and
      pushes nothing.
    - `publish`: `author` gives the name and the email of the bot, and `workflows` the workflow
      files that the merged plan of an item names on a branch of GitHub, each read by `publish`
      itself. `publish` applies the patch as data, writes one commit on the base (the judged head,
      or the `onto` that `prepare` recorded), calls the claim check and pushes with a lease on the
      judged head. `scratch` holds the scratch folder of the repair.
    """

    checkout: Callable[[PullStatus, int, Path], PullCheckout]
    agent: Callable[[AgentRequest], AgentReport]
    publish: Publisher
    author: Callable[[], tuple[str, str]]
    workflows: Callable[[str, str, int], tuple[str, ...]] = lambda repo, ref, item: ()
    scratch: Path | None = None
    conflict_model: Callable[[int], tuple[Any, int]] | None = None


@dataclass(frozen=True)
class FixRound:
    """The facts of one round: the pull request, its item, the failed check and its log, and the
    counts that the record holds."""

    repo: str
    pull: int
    status: PullStatus
    item_num: int
    item: Item | None
    heads: Sequence[str]
    check: str = ""
    log: str = ""
    rounds: int = 0
    errors: int = 0
    comments: tuple[HeldComment, ...] = ()

    def report(
        self,
        result: FixChecksResult,
        reason: str,
        *,
        head: str = "",
        rounds: int | None = None,
        tokens: int | None = None,
        failure: FailureClass | None = None,
    ) -> FixChecksReport:
        return FixChecksReport(
            repo=self.repo,
            pull=self.pull,
            result=result,
            head=head or self.status.head_sha,
            rounds=self.rounds if rounds is None else rounds,
            errors=self.errors,
            reason=reason,
            tokens=tokens,
            failure=failure,
        )


def check_preconditions(
    status: PullStatus,
    head: str | None,
    item: Item | None,
    repo: str,
    pull: int,
) -> FixChecksReport | None:
    """Validate prerequisites before attempting any check repair."""
    if status.state != "open":
        return FixChecksReport(
            repo=repo,
            pull=pull,
            result=FixChecksResult.SKIPPED,
            head=status.head_sha,
            reason="Pull request is closed or merged",
        )
    if head is not None and status.head_sha != head:
        return FixChecksReport(
            repo=repo,
            pull=pull,
            result=FixChecksResult.SKIPPED,
            head=status.head_sha,
            reason="Head has moved",
        )
    if not is_bot_author(status.author):
        return FixChecksReport(
            repo=repo,
            pull=pull,
            result=FixChecksResult.STOPPED,
            head=status.head_sha,
            reason="Author is not a bot",
        )
    if item is not None and job_holds(item):
        # The implement Job owns its branch while the Job lives (#5983). The
        # record keeps the name of a Job that ended, with its state.
        return FixChecksReport(
            repo=repo,
            pull=pull,
            result=FixChecksResult.SKIPPED,
            head=status.head_sha,
            reason=f"A runner Job works on it: `{item.job_record.get(ImplementRecordKey.JOB)}`",
        )
    if has_owner_label(status.labels) or (item is not None and has_owner_label(item.labels)):
        return FixChecksReport(
            repo=repo,
            pull=pull,
            result=FixChecksResult.STOPPED,
            head=status.head_sha,
            reason="Item holds an owner label",
        )
    return None


# The results of a round that ended with no repair. The same head and check get no new round.
_ENDED: Final[frozenset[str]] = frozenset(
    {FixChecksResult.FAILED, FixChecksResult.STOPPED, FixChecksResult.WAIT}
)
# The results of a round that pushed a new head: a repair, or the rebased branch with no fix.
_PUSHED: Final[frozenset[str]] = frozenset({FixChecksResult.REPAIRED, FixChecksResult.REBASED})


def unit_ended(record: JobRecord, pull: int, head: str, check: str, extra: int) -> bool:
    """Whether the fix unit of `check` on head `head` of pull request `pull` ended with no repair
    (#6559): the last round of the step on that head and check ended (`_ENDED`), or the unit
    record holds an outcome that is no repair and gets no next attempt (`UnitRecord.goes_on` with
    `extra` more attempts). No unit then repairs the check, so the watch row stops the item of a
    delivery draft."""
    if (
        record.get(FixChecksRecordKey.KEY) == f"{head}:{check}"
        and record.get(FixChecksRecordKey.RESULT) in _ENDED
    ):
        return True
    unit = unit_records(record.get(FixChecksRecordKey.UNITS)).get(f"{pull}:{head}:{check}")
    if unit is None:
        return False
    return unit.outcome not in _PUSHED and not unit.goes_on(extra)


def last_failure(record: JobRecord, pull: int, head: str, check: str) -> FailureClass | None:
    """The failure class of the last round of the fix unit of `check` on head `head`, or None when
    it has none, as for an agent that answered and changed nothing (#11284). The step records the
    class of a round that ended. The unit record holds the class of a round that the step did not
    record, such as a lost round."""
    if record.get(FixChecksRecordKey.KEY) == f"{head}:{check}":
        return class_of(record.get(FixChecksRecordKey.FAILURE))
    unit = unit_records(record.get(FixChecksRecordKey.UNITS)).get(f"{pull}:{head}:{check}")
    return unit.failure if unit is not None else None


def restart_marks(
    record: JobRecord,
) -> dict[FixChecksRecordKey | FixConflictRecordKey, str | None]:
    """What `implement: retry` writes so that the same head gets a new fix round (#11284): it removes
    the end of the last round, each fix-checks unit that gave no repair counts its attempts from its
    last one (`UnitRecord.restarted`), and each fix-conflict unit that did not resolve does the same
    (#11584). The mark of a pushed repair stays, because the ready path reads it, and a resolved
    fix-conflict unit stays."""
    marks: dict[FixChecksRecordKey | FixConflictRecordKey, str | None] = {}
    if record.get(FixChecksRecordKey.RESULT) in _ENDED:
        ended = (FixChecksRecordKey.KEY, FixChecksRecordKey.RESULT, FixChecksRecordKey.FAILURE)
        marks |= dict.fromkeys(ended)
    if units := unit_records(record.get(FixChecksRecordKey.UNITS)):
        marks[FixChecksRecordKey.UNITS] = units_text(
            {
                key: unit if unit.outcome in _PUSHED else unit.restarted()
                for key, unit in units.items()
            }
        )
    if conflict_units := unit_records(record.get(FixConflictRecordKey.UNITS)):
        marks[FixConflictRecordKey.UNITS] = units_text(
            {
                key: unit if conflict_resolved(unit.outcome) else unit.restarted()
                for key, unit in conflict_units.items()
            }
        )
    return marks


def _check_failed_head(facts: FixRound, check: str) -> FixChecksReport | None:
    """The stop of the cap of heads, or the skip of a head and check whose last round ended with
    no repair, before the log of the check is read (#5983). A new head or another failed check
    starts a round."""
    if len(facts.heads) > _MAX_HEADS:
        return facts.report(
            FixChecksResult.STOPPED, f"Exceeded maximum of {_MAX_HEADS} heads per pull request"
        )
    return _ended_head(facts, check)


def _ended_head(facts: FixRound, check: str) -> FixChecksReport | None:
    """The skip of a head and check whose last round ended with no repair."""
    record = facts.item.job_record if facts.item else {}
    ended = record.get(FixChecksRecordKey.RESULT)
    if record.get(FixChecksRecordKey.KEY) == f"{facts.status.head_sha}:{check}" and ended in _ENDED:
        return facts.report(
            FixChecksResult.SKIPPED,
            f"The last round on this head and check `{check}` ended {ended}; a new head or "
            "another failed check starts a round",
        )
    return None


# The hard cap of the repair rounds on a pull request. The soft cap extends up to it (#9116).
_HARD_CAP_ROUNDS: Final[int] = 5


def _check_caps(
    store: RoadmapStore,
    item: Item | None,
    current_rounds: int,
    errors: int,
    head_sha: str,
    repo: str,
    pull: int,
    *,
    confirm: bool = False,
) -> FixChecksReport | None:
    """Check hard and soft caps on repair rounds. At the soft cap the decision point
    `implement.repair_rounds` says whether the round extends: the errors fell. An extension
    keeps the id of its decision in the job record, and a stop settles the ids as a failure
    (#9116). A plan (no `confirm`) writes nothing."""
    close_end = confirm and item is not None

    def stopped(reason: str) -> FixChecksReport:
        if close_end:
            close_extensions(
                store, item, FixChecksRecordKey.DECISION_ID, REPAIR_ROUNDS_POINT, success=False
            )
        return FixChecksReport(
            repo=repo,
            pull=pull,
            result=FixChecksResult.STOPPED,
            head=head_sha,
            rounds=current_rounds,
            errors=errors,
            reason=reason,
        )

    if current_rounds >= _HARD_CAP_ROUNDS:
        return stopped(f"Hard cap reached ({_HARD_CAP_ROUNDS} rounds)")
    soft_cap = soft_cap_value("implement.repair_rounds", _HARD_CAP_ROUNDS)
    if current_rounds < soft_cap:
        return None
    previous = item.job_record.get(FixChecksRecordKey.ERRORS) if item else None
    case = SoftCapCase(
        rounds=current_rounds, current=errors, previous=int(previous) if previous else None
    )
    answer = extension(
        REPAIR_ROUNDS_POINT, case, subject=item.number if item else pull, record=confirm
    )
    if not answer.extends:
        return stopped(f"Soft cap reached ({soft_cap} rounds) without error reduction")
    if confirm:
        keep_extension(store, item, FixChecksRecordKey.DECISION_ID, answer.decision_id)
    return None


def record_outcome(
    store: RoadmapStore,
    item: Item | None,
    head_sha: str,
    check_name: str,
    result: FixChecksResult,
    heads: Sequence[str],
    *,
    rounds: int | None = None,
    errors: int | None = None,
    failure: FailureClass | None = None,
) -> None:
    """Record the step outcome and its failure class in the item job record. A round on the findings
    of the reviews uses no place in the cap of heads with a failed check (#5521)."""
    if item is None:
        return
    marks: dict[Any, str | None] = {
        FixChecksRecordKey.KEY: f"{head_sha}:{check_name}",
        FixChecksRecordKey.RESULT: result.value,
        FixChecksRecordKey.FAILURE: failure.value if failure is not None else None,
    }
    if check_name != REVIEW_FIX_CHECK:
        marks[FixChecksRecordKey.HEADS] = ",".join(heads)
    if rounds is not None:
        marks[FixChecksRecordKey.ROUNDS] = str(rounds)
    if errors is not None:
        marks[FixChecksRecordKey.ERRORS] = str(errors)
    store.set_marks(item, marks)


def end_round(
    store: RoadmapStore,
    facts: FixRound,
    result: FixChecksResult,
    failure: FailureClass | None = None,
) -> None:
    """Record a round that ended with no repair, with its failure class."""
    head = facts.status.head_sha
    record_outcome(store, facts.item, head, facts.check, result, facts.heads, failure=failure)


def head_moved(client: Any, facts: FixRound) -> bool:
    """Whether another writer moved the head of the pull request after the judgment: the cause of
    a push that the lease refuses (#5027)."""
    return bool(client.get_pull_status(facts.repo, facts.pull).head_sha != facts.status.head_sha)


def shown_check(check: str) -> str:
    """The name of a check as a comment shows it: on one line, masked, and with each handle, link
    and reference in a code span, so it pings no one and links nothing (#6601)."""
    return sanitize_text(mask_secrets(" ".join(check.split())), set())


def review_findings(client: Any, repo: str, pull: int, head: str) -> str:
    """The text of the reviews that this login posted on `head`, with no marker line, or empty
    (#5521): the newest one of each reviewer, or a newer verdict of a rule in their place. The step
    `review` made each text safe, and a review of another login is left out."""
    prefix = CONST_ROADMAP_REVIEW_KEY_MARKER.partition("{key}")[0]
    login = get_github_session().login
    newest: dict[str, str] = {}
    for review in client.list_pull_reviews(repo, pull):
        lines = review.body.splitlines()
        key = next((line for line in lines if line.startswith(f"{prefix}{pull}:{head}:")), None)
        if review.author == login and key is not None:
            # `<pull>:<head>:<text hash>:<reviewer>`, with no reviewer for a verdict of a rule.
            reviewer = "".join(key.removeprefix(prefix).split(" ")[0].split(":")[3:4])
            replaced = [name for name in newest if not (name and reviewer)]
            for name in replaced:
                del newest[name]
            newest[reviewer] = "\n".join(line for line in lines if not line.startswith("<!--"))
    return "\n\n".join(newest.values())


def repair_comment(check: str, files: Sequence[str], warnings: Sequence[str]) -> str:
    """The comment of a pushed repair: the check, the files of the repair and the warnings about
    the repository. The agent phase wrote each path and warning, so the comment masks them and
    puts them in a fenced block, where no handle pings and no link opens (#6601)."""
    shown = shown_check(check)
    done = f"The agent repaired check {shown}."
    if check == REVIEW_FIX_CHECK:
        done = "The agent changed the work for the findings of the reviews. The new head gets new reviews."
    lines = [MARKER, shown, "", done]
    listed = "\n".join(mask_secrets(" ".join(line.split())) for line in (*warnings, *files))
    if listed:
        fence = code_fence(listed)
        lines += ["", fence, listed, fence]
    return "\n".join(lines)


def takes_ready_path(item: Item) -> bool:
    """Whether the ready path of the step takes the delivery draft of `item`: a fix Job repaired
    it (#5971), or its implement Job ended at the draft (`drafted`, #6559). A draft whose item
    holds a stop stays a draft: the implement Job or the watch row stopped it, and only a clear of
    the stop lets the path take it again."""
    record = item.job_record
    if record.get(ImplementRecordKey.STOPPED):
        return False
    return (
        record.get(FixChecksRecordKey.RESULT) in _PUSHED
        or record.get(ImplementRecordKey.RESULT) == ImplementResult.DRAFTED
    )


def _awaits_reviews(facts: FixRound) -> bool:
    """Whether the mode `on` of `roadmap.review` holds the ready mark of the draft, because its
    head has not passed its reviews (#5521)."""
    record = facts.item.job_record if facts.item else {}
    return load_settings().roadmap.review.mode == "on" and not review_passed(
        record, facts.status.labels, facts.pull, facts.status.head_sha
    )


def _ready_after_repair(
    store: RoadmapStore,
    client: Any,
    facts: FixRound,
    checks: CheckVerdictSummary,
    *,
    confirm: bool,
) -> FixChecksReport:
    """A head with no failed check. A draft that the ready path takes (`takes_ready_path`), whose
    checks all pass, is marked ready when `draft_readiness` answers ready (#5971, #6559). Only an
    implement draft gets the mark here: a plan draft keeps the holds of its own ready path. Any
    other pull request is left to the watch row."""
    item = facts.item
    skipped = facts.report(FixChecksResult.SKIPPED, "No failed check on head")
    if _awaits_reviews(facts):
        return facts.report(FixChecksResult.SKIPPED, "The head has not passed its reviews")
    if not (
        facts.status.draft
        and checks.is_passing
        and item is not None
        and takes_ready_path(item)
        and kind_of(item, facts.pull, facts.status.title) is DraftKind.IMPLEMENT
    ):
        return skipped
    draft = read_draft(
        facts.repo, facts.pull, pull=facts.status, checks=checks, store=store, client=client
    )
    readiness = draft_readiness(draft)
    if readiness.answer is not Answer.READY:
        report = facts.report(FixChecksResult.SKIPPED, f"Draft is not ready: {readiness.reason}")
        lenses = open_defect_lenses(draft.review_records, facts.status.head_sha)
        return replace(report, held_by_record=bool(lenses))
    if not confirm:
        return facts.report(FixChecksResult.PLANNED, "Plan: mark the draft ready")
    mark_ready(facts.repo, facts.pull, expected_head=facts.status.head_sha, draft=draft)
    end_round(store, facts, FixChecksResult.READY)
    return facts.report(FixChecksResult.READY, "Marked the draft ready for review")


def _ready_path(
    store: RoadmapStore,
    client: Any,
    facts: FixRound,
    checks: CheckVerdictSummary,
    *,
    confirm: bool,
) -> FixChecksReport:
    """The ready path of a round: `_ready_after_repair` on a head with no failed check. A head with
    a failed check gives `skipped` with no repair and no comment: the watch row asked for the ready
    path only, and its next round judges the head (#6018)."""
    if any(item.bucket == CheckBucket.FAIL for item in checks.items) and not checks.is_passing:
        return facts.report(
            FixChecksResult.SKIPPED,
            "A check failed on the head after the read of the watch row; the next round judges it",
        )
    return _ready_after_repair(store, client, facts, checks, confirm=confirm)


def _selected(failed: Sequence[PRCheckItem], check: str | None) -> PRCheckItem | None:
    """The failed check of the round: the one that `check` names, or the first. None when `check`
    names no failed check of the head (#5027)."""
    if check is None:
        return failed[0]
    return next((item for item in failed if item.name == check), None)


def _settle_ended(
    store: RoadmapStore,
    item: Item | None,
    report: FixChecksReport | None,
    *,
    confirm: bool,
    merged: bool = False,
) -> None:
    """Write the outcome lines of the extensions that a round ends (#9116). A round with no report
    ends in a green check. A report that stops the step, or that skips a closed pull request,
    ends the work: a merged pull request is a success, any other stop a failure. A skip for a head
    that moved, or for a Job that works on the branch, ends nothing."""
    if not confirm:
        return
    if report is None:
        success = True
    elif report.result is FixChecksResult.STOPPED or report.reason.startswith("Pull request is"):
        success = merged
    else:
        return
    close_extensions(
        store, item, FixChecksRecordKey.DECISION_ID, REPAIR_ROUNDS_POINT, success=success
    )


def _review_round(
    store: RoadmapStore, client: Any, facts: FixRound, *, confirm: bool
) -> FixChecksReport | FixRound:
    """The round that repairs the findings of the reviews of a green head (#5521). The cap of
    `roadmap.review.rounds` bounds these rounds, so the caps of the failed checks do not."""
    record = facts.item.job_record if facts.item else {}
    head = facts.status.head_sha
    if not review_needs_fix(record, facts.status.labels, facts.pull, head):
        return facts.report(FixChecksResult.SKIPPED, "The reviews of this head ask for no fix")
    if ended := _ended_head(facts, REVIEW_FIX_CHECK):
        return ended
    findings = review_findings(client, facts.repo, facts.pull, head)
    held = replace(facts, check=REVIEW_FIX_CHECK, log=findings)
    if not findings:
        if confirm:
            end_round(store, held, FixChecksResult.STOPPED)
        return held.report(FixChecksResult.STOPPED, "No review of this login is on the head")
    if not confirm:
        return held.report(
            FixChecksResult.PLANNED, "Plan: repair the findings of the reviews with the agent"
        )
    return replace(held, comments=held_comments(store.comments_on(facts.item_num)))


def judge_round(
    store: RoadmapStore,
    client: Any,
    repo: str,
    pull: int,
    *,
    head: str | None = None,
    check: str | None = None,
    confirm: bool = False,
    ready_only: bool = False,
) -> FixChecksReport | FixRound:
    """Judge one round on pull request `pull` with no agent code: the bounds, the checks, the caps,
    the plan, the wait of a CI infrastructure failure and the ready path give the report of a round
    that ends here. A round that needs a repair gives its facts. The phase `prepare` and the round
    of `run_fix_checks` share it (#6601)."""
    status: PullStatus = client.get_pull_status(repo, pull)

    parsed = parse_branch(status.head_ref)
    item_num = parsed.issue if parsed else pull
    item = store.item(item_num)

    heads_str = (item.job_record.get(FixChecksRecordKey.HEADS) or "") if item else ""
    heads = [h for h in heads_str.split(",") if h]
    if status.head_sha not in heads:
        heads.append(status.head_sha)

    if stopped := check_preconditions(status, head, item, repo, pull):
        _settle_ended(store, item, stopped, confirm=confirm, merged=status.merged)
        return stopped

    facts = FixRound(repo, pull, status, item_num, item, heads)
    owner, name = repo.split("/", 1)
    checks_summary = read_check_runs(owner, name, status.head_sha)
    failed_checks = [c for c in checks_summary.items if c.bucket == CheckBucket.FAIL]
    _settle_ended(store, item, None, confirm=confirm and checks_summary.is_passing)
    if check == REVIEW_FIX_CHECK and checks_summary.is_passing and not ready_only:
        return _review_round(store, client, facts, confirm=confirm)
    if checks_summary.is_passing or not failed_checks or ready_only:
        return _ready_path(store, client, facts, checks_summary, confirm=confirm)
    failed_check = _selected(failed_checks, check)
    if failed_check is None:
        return facts.report(FixChecksResult.SKIPPED, f"Check `{check}` does not fail on this head")
    if ended := _check_failed_head(facts, failed_check.name):
        _settle_ended(store, item, ended, confirm=confirm)
        return ended
    log = failed_log(repo, failed_check)
    errors = count_errors(log)
    current_rounds = int((item.job_record.get(FixChecksRecordKey.ROUNDS) or 0) if item else 0)

    if cap_stopped := _check_caps(
        store, item, current_rounds, errors, status.head_sha, repo, pull, confirm=confirm
    ):
        return cap_stopped

    facts = FixRound(
        repo, pull, status, item_num, item, heads, failed_check.name, log, current_rounds, errors
    )
    klass = classify_failure(FailureEvidence(check=failed_check.name, log=log))
    infra = klass is FailureClass.CI_INFRA
    if not confirm:
        action = (
            f"comment that check `{failed_check.name}` failed on CI infrastructure, and wait"
            if infra
            else f"repair check `{failed_check.name}` with the agent"
        )
        return facts.report(FixChecksResult.PLANNED, f"Plan: {action}")

    if infra:
        comment = (
            f"CI infrastructure failure detected on check `{failed_check.name}`. "
            "Waiting for infrastructure resolution."
        )
        post_client_job_comment(
            repo,
            pull,
            JobComment(
                job=CommentJob.FIX_CHECKS,
                key=failed_check.name,
                kind=CommentKind.STATE,
                body=f"{MARKER}\n{failed_check.name}\n\n{comment}",
            ),
            client=client,
        )
        end_round(store, facts, FixChecksResult.WAIT, klass)
        return facts.report(
            FixChecksResult.WAIT, "CI infrastructure failure; waiting", failure=klass
        )
    return FixRound(
        repo,
        pull,
        status,
        item_num,
        item,
        heads,
        failed_check.name,
        log,
        current_rounds,
        errors,
        held_comments(store.comments_on(item_num)),
    )


def run_fix_checks(
    store: RoadmapStore,
    repo: str,
    pull: int,
    *,
    head: str | None = None,
    check: str | None = None,
    confirm: bool = False,
    repair: Repair | None = None,
    ready_only: bool = False,
) -> FixChecksReport:
    """Run one plan or ready-only round for failed checks on pull request `pull` (#5023, #8540).
    Without `confirm` the round plans and writes nothing. Confirmed repairs run only on the three
    phases `prepare`, `agent` and `publish` in a runner Job. The round takes the failed check that
    `check` names, or the first failed check (#5027). With `ready_only` the round runs only the
    ready path, and a failed check gives `skipped` (#6018)."""
    client = get_github_session().client
    judged = judge_round(
        store, client, repo, pull, head=head, check=check, confirm=confirm, ready_only=ready_only
    )
    if isinstance(judged, FixChecksReport):
        return judged
    raise RoadmapImplementError(
        "A confirmed fix-checks repair runs only on the phases prepare, agent and publish (#8540)."
    )
