"""The reads about the pull request of an implement item (#2665): the decision whether a draft is
ready (`draft_readiness`) and the log of a failed check.

The implement job asks the decision with no check runs before its run ends at the draft (#6559).
The ready path of the step `fix-checks`, the step `ready` and `devops pr ready` ask it with the
checks, and `roadmap/steps/ready.py` marks the draft ready. The agent's shell never calls them, and
holds no credential for them.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path, PurePosixPath
from urllib.parse import urlsplit

from devops_cli.config.constants import (
    CONST_GITHUB_COMPARE_FILES_LIMIT,
    CONST_OPENSPEC_ARCHIVE_DIR,
    CONST_OPENSPEC_ARCHIVED_FOLDER_RE,
    CONST_OPENSPEC_CHANGE_FOLDER_RE,
    CONST_OPENSPEC_CHANGES_DIR,
    CONST_ROADMAP_LABELS_PATH,
    CONST_ROADMAP_SCOPE_LABEL_PREFIX,
)
from devops_cli.exceptions.git import GitHubFileNotFoundError
from devops_cli.git.branch_form import issue_of_branch
from devops_cli.github.check_verdict import CheckBucket, CheckVerdictSummary, PRCheckItem
from devops_cli.github.client import GitHubClient, PullRequestFile, PullStatus
from devops_cli.github.merge_readiness import complete_compare_files
from devops_cli.github.review_records import (
    ReviewRecordsSummary,
    open_defect_lenses,
    read_pr_review_records,
)
from devops_cli.github.run_view import fetch_workflow_run_view
from devops_cli.github.session import get_github_session
from devops_cli.lang import MESSAGES
from devops_cli.roadmap.pr_verdict import is_plan_title_prefix
from devops_cli.roadmap.pull_form import is_placeholder
from devops_cli.roadmap.step_files import task_boxes
from devops_cli.roadmap.stores import store as roadmap_store
from devops_cli.roadmap.stores.store import (
    ImplementRecordKey,
    Item,
    RoadmapStore,
    StageRecordKey,
)
from devops_cli.roadmap.title_labels import declared_label_names

# The index of the run's number in the path of a check's link, after `runs`: `runs/<run>/job/<job>`.
_JOB_SEGMENT = 2


class DraftKind(StrEnum):
    """The kind of a pull request: stage plan, implement, agent or person."""

    STAGE_PLAN = "stage_plan"
    IMPLEMENT = "implement"
    AGENT = "agent"
    PERSON = "person"


class Answer(StrEnum):
    """The decision of whether a draft pull request is ready for review."""

    READY = "ready"
    WAIT = "wait"
    REFUSE = "refuse"


@dataclass(frozen=True)
class Readiness:
    """The answer to whether a draft pull request is ready, with the reason on wait or refuse."""

    answer: Answer
    reason: str = ""


@dataclass(frozen=True)
class ChangeFacts:
    """What the decision reads about the change folder: whether it is archived, whether the
    target requires the archive (#3484), and its `tasks.md`."""

    archived: bool
    tasks_text: str = ""
    archive_required: bool = True


@dataclass(frozen=True)
class Draft:
    """What the decision reads about a draft pull request. `files_truncated` says that the
    compare answer of an implement pull request held GitHub's limit of files, so its change was
    not looked for in that list (#2530)."""

    kind: DraftKind
    pull: PullStatus
    item: Item | None = None
    checks: CheckVerdictSummary | None = None
    change: ChangeFacts | None = None
    declared: bool = False
    files: tuple[PullRequestFile, ...] = ()
    files_truncated: bool = False
    review_records: ReviewRecordsSummary | None = None


def store_has_spec_scope(store: RoadmapStore, *, ref: str | None) -> bool:
    """Whether `.github/labels.yml` at `ref` (or default branch) declares `scope/spec`."""
    candidates: tuple[str | None, ...] = (ref, None) if ref is not None else (None,)
    for candidate_ref in candidates:
        try:
            text = store.repository_file(CONST_ROADMAP_LABELS_PATH, ref=candidate_ref)
        except GitHubFileNotFoundError:
            continue
        return f"{CONST_ROADMAP_SCOPE_LABEL_PREFIX}spec" in declared_label_names(text)
    return True


def kind_of(
    item: Item | None,
    pull: int | None = None,
    title: str | None = None,
    *,
    has_spec_scope: bool = True,
) -> DraftKind:
    """The kind of pull request: agent, person, implement or stage plan.

    Reads the record, in this order: `owner/agent` gives agent, `owner/human` gives person,
    `implement.pr` equal to the pull request gives implement, `stage.pr` equal to it gives
    stage plan, else person. When `implement.pr` holds the pull request number, a title
    starting with `docs(spec): plan` (`docs: plan` when `has_spec_scope` is False, or legacy
    `docs(openspec): plan`) overrides it and gives stage plan instead of implement.
    """
    if item is None:
        return DraftKind.PERSON
    if item.owner == "agent" or "owner/agent" in item.labels:
        return DraftKind.AGENT
    if item.owner == "human" or "owner/human" in item.labels:
        return DraftKind.PERSON
    pull_str = str(pull) if pull is not None else None
    implement_pr = item.job_record.get(ImplementRecordKey.PR)
    stage_pr = item.job_record.get(StageRecordKey.PR)
    if pull_str and implement_pr == pull_str:
        if title is not None and is_plan_title_prefix(title, has_spec_scope=has_spec_scope):
            return DraftKind.STAGE_PLAN
        return DraftKind.IMPLEMENT
    if pull_str and stage_pr == pull_str:
        return DraftKind.STAGE_PLAN
    return DraftKind.PERSON


def is_stage_plan_pull(
    store: RoadmapStore,
    repo: str,
    item: Item,
    pull: int,
    *,
    title: str | None = None,
) -> bool:
    """Whether `pull` for `item` carries a stage-plan title on GitHub."""
    base_ref: str | None = None
    resolved_title = title
    if resolved_title is None:
        status = get_github_session().client.get_pull_status(repo, pull)
        resolved_title = status.title
        base_ref = status.base_ref
    synthetic = item.model_copy(
        update={"job_record": {**item.job_record, ImplementRecordKey.PR: str(pull)}}
    )
    return (
        kind_of(
            synthetic,
            pull,
            resolved_title,
            has_spec_scope=store_has_spec_scope(store, ref=base_ref),
        )
        is DraftKind.STAGE_PLAN
    )


def _stage_summary(title: str, item: Item | None) -> str:
    """The model's summary of a stage plan title: the text after the type, without the lead
    `plan #<number> ` that hides a placeholder from the form check (#3395)."""
    text = title.partition(": ")[2]
    if item is not None:
        lead = MESSAGES.roadmap.stage_title_lead.format(number=item.number)
        text = text.removeprefix(lead)
    return text


def _judge_implement_change(draft: Draft) -> Readiness | None:
    """An implement pull request is complete when its change is found, each checkbox of its
    `tasks.md` is ticked, and the change is archived where the target requires it."""
    texts = MESSAGES.roadmap
    if draft.files_truncated:
        return Readiness(
            Answer.REFUSE,
            texts.draft_files_truncated.format(limit=CONST_GITHUB_COMPARE_FILES_LIMIT),
        )
    if draft.change is None:
        return Readiness(Answer.REFUSE, texts.draft_change_missing)
    if unticked := task_boxes(draft.change.tasks_text).count(False):
        return Readiness(Answer.REFUSE, texts.draft_unticked_tasks.format(count=unticked))
    if draft.change.archive_required and not draft.change.archived:
        return Readiness(Answer.REFUSE, texts.draft_change_not_archived)
    return None


def _judge_completeness(draft: Draft) -> Readiness | None:
    texts = MESSAGES.roadmap
    match draft.kind:
        case DraftKind.STAGE_PLAN:
            for field, text in (
                ("summary", _stage_summary(draft.pull.title, draft.item)),
                ("body", draft.pull.body),
            ):
                if is_placeholder(text):
                    return Readiness(
                        Answer.REFUSE,
                        texts.stage_problem_text_placeholder.format(field=field, text=text.strip()),
                    )
            return None
        case DraftKind.IMPLEMENT:
            return _judge_implement_change(draft)
        case DraftKind.AGENT | DraftKind.PERSON:
            if not draft.declared:
                return Readiness(Answer.WAIT, texts.draft_author_not_declared)
            return None


def _check_failure_reason(checks: CheckVerdictSummary) -> str:
    texts = MESSAGES.roadmap
    if checks.unread_count > 0 or bool(checks.unread_reason):
        return checks.unread_reason or texts.implement_stop_checks_unread
    if checks.fail_count > 0:
        first_fail = next(c for c in checks.items if c.bucket == CheckBucket.FAIL)
        return texts.implement_stop_check_failed.format(name=first_fail.name)
    if checks.cancel_count > 0:
        first_cancel = next(c for c in checks.items if c.bucket == CheckBucket.CANCEL)
        return texts.implement_stop_check_failed.format(name=first_cancel.name)
    return texts.implement_stop_checks_unread


def running_check_text(checks: CheckVerdictSummary) -> str:
    """The message that names the first pending check of the head (#11211)."""
    texts = MESSAGES.roadmap
    first_pending = next((c for c in checks.items if c.bucket == CheckBucket.PENDING), None)
    name = first_pending.name if first_pending else ""
    return texts.draft_check_runs.format(name=name) if name else texts.draft_check_runs_unnamed


def _judge_checks(checks: CheckVerdictSummary) -> Readiness | None:
    code = checks.exit_code
    if code == 1:
        return Readiness(Answer.REFUSE, _check_failure_reason(checks))
    if code == 8:
        return Readiness(Answer.WAIT, running_check_text(checks))
    return None


def _judge_review_records(draft: Draft) -> Readiness | None:
    """A draft whose current head has an open `defects` review record stays a draft (#11455)."""
    lenses = open_defect_lenses(draft.review_records, draft.pull.head_sha)
    if not lenses:
        return None
    return Readiness(
        Answer.REFUSE,
        MESSAGES.roadmap.draft_review_defects.format(
            head=draft.pull.head_sha, lenses=", ".join(lenses)
        ),
    )


def draft_readiness(
    draft: Draft,
    extra_checks: Sequence[Callable[[Draft], Readiness]] = (),
) -> Readiness:
    """One function decides when any draft pull request is ready for review (#2916).

    Completeness is checked first, then check runs when given, then the review records, then each
    extra check.
    """
    completeness = _judge_completeness(draft)
    if completeness is not None:
        return completeness

    if draft.checks is not None:
        checks_outcome = _judge_checks(draft.checks)
        if checks_outcome is not None:
            return checks_outcome

    review_outcome = _judge_review_records(draft)
    if review_outcome is not None:
        return review_outcome

    for extra_check in extra_checks:
        outcome = extra_check(draft)
        if outcome.answer is not Answer.READY:
            return outcome

    return Readiness(Answer.READY)


def _find_tasks_path(files: Sequence[PullRequestFile], issue: int) -> tuple[str, bool] | None:
    """Find the path of tasks.md in the pull request's files and whether it is archived."""
    for changed in files:
        match = re.fullmatch(CONST_OPENSPEC_ARCHIVED_FOLDER_RE, changed.filename)
        if match and int(match.group("issue")) == issue:
            date = match.group("date")
            change = match.group("change")
            return f"{CONST_OPENSPEC_ARCHIVE_DIR}/{date}-{change}/tasks.md", True
    for changed in files:
        match = re.fullmatch(CONST_OPENSPEC_CHANGE_FOLDER_RE, changed.filename)
        if match and int(match.group("issue")) == issue:
            change = match.group("change")
            return f"{CONST_OPENSPEC_CHANGES_DIR}/{change}/tasks.md", False
    return None


def read_draft(
    repo: str,
    number: int,
    *,
    pull: PullStatus | None = None,
    checks: CheckVerdictSummary | None = None,
    declared: bool = False,
    store: RoadmapStore | None = None,
    client: GitHubClient | None = None,
    repo_root: Path | None = None,
    review_records: ReviewRecordsSummary | None = None,
    read_records: bool = True,
) -> Draft:
    """Read a draft pull request and its context for draft_readiness.

    An implement pull request's files are the compare of its base branch and its head commit,
    which is the diff a squash merge applies (#2530). A compare answer that holds GitHub's limit
    of files is completed with the local three-dot diff at the compare's merge base (#7321); when
    that diff lists no file, `files_truncated` remains True so the change folder is not looked for.
    A caller that already read the review records passes them with `read_records=False`, so the
    read runs once.
    """
    if client is None:
        client = get_github_session().client
    if pull is None:
        pull = client.get_pull_status(repo, number)
    if read_records:
        review_records = read_pr_review_records(repo, number, client=client, head=pull.head_sha)

    # The compare is the merge-base diff of the draft.
    compared = complete_compare_files(
        client.get_compare_files(repo, pull.base_ref, pull.head_sha),
        pull.head_sha,
        repo_root=repo_root,
    )
    files = tuple(compared.files)
    issue = issue_of_branch(pull.head_ref)
    if issue is None:
        return Draft(
            kind=DraftKind.PERSON,
            pull=pull,
            item=None,
            checks=checks,
            change=None,
            declared=declared,
            files=files,
            files_truncated=compared.truncated,
            review_records=review_records,
        )

    store = store or roadmap_store.get_roadmap_store(repo)
    item = store.item(issue)
    spec_scope = store_has_spec_scope(store, ref=pull.base_ref)
    kind = kind_of(item, number, pull.title, has_spec_scope=spec_scope)
    if kind not in (DraftKind.IMPLEMENT, DraftKind.STAGE_PLAN):
        return Draft(
            kind=kind,
            pull=pull,
            item=item,
            checks=checks,
            change=None,
            declared=declared,
            files=files,
            files_truncated=compared.truncated,
            review_records=review_records,
        )

    found = None if compared.truncated else _find_tasks_path(compared.files, issue)
    if found is not None:
        tasks_path, archived = found
        tasks_text = client.get_file_at(repo, tasks_path, pull.head_sha) or ""
        change = ChangeFacts(archived=archived, tasks_text=tasks_text)
    else:
        change = None

    return Draft(
        kind=kind,
        pull=pull,
        item=item,
        checks=checks,
        change=change,
        declared=declared,
        files_truncated=compared.truncated,
        review_records=review_records,
    )


def failed_log(repo: str, check: PRCheckItem) -> str:
    """The log of the failed run of `check`, with credentials masked. It is what `gh` said when it
    cannot read the log, and empty when the link of the check names no run. The fix step then
    works from the name of the check."""
    parts = PurePosixPath(urlsplit(check.link).path).parts
    if "runs" not in parts:
        return ""
    at = parts.index("runs")
    run = parts[at + 1] if len(parts) > at + 1 else ""
    has_job = len(parts) > at + _JOB_SEGMENT + 1 and parts[at + _JOB_SEGMENT] == "job"
    if not run:
        return ""
    viewed = fetch_workflow_run_view(
        run, log_failed=True, job=parts[at + _JOB_SEGMENT + 1] if has_job else None, repo=repo
    )
    return viewed.stdout if viewed.returncode == 0 else viewed.stderr
