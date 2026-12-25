"""The one function that decides when any draft pull request is ready (#2916).

A stage plan is complete when opened. An implement pull request is complete when every task is
ticked and the change is archived. An agent's or a person's pull request is complete when the
author declares it. Then the check runs decide: a failed or unread check refuses, a running check
waits. Then each extra check runs.
"""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path
from unittest.mock import MagicMock

import pytest

from devops_cli.ai.personas import Persona
from devops_cli.config.constants import CONST_GITHUB_COMPARE_FILES_LIMIT
from devops_cli.github.check_verdict import CheckBucket, CheckVerdictSummary, PRCheckItem
from devops_cli.github.client import CompareFiles, PullRequestFile, PullStatus
from devops_cli.github.review_records import ReviewRecord, ReviewRecordsSummary, ReviewVerdict
from devops_cli.github.session import get_github_session
from devops_cli.lang import MESSAGES
from devops_cli.roadmap.implement.implement_pull import (
    Answer,
    ChangeFacts,
    Draft,
    DraftKind,
    Readiness,
    _check_failure_reason,
    draft_readiness,
    kind_of,
    read_draft,
)
from devops_cli.roadmap.stores.store import ImplementRecordKey, Item, ItemField, StageRecordKey
from tests.support.fakes.git import GitFake
from tests.support.fakes.github import (
    GitHubApiFake,
    github_json,
    pull_request_file_payload,
    review_record_comment,
    route_compare_files,
    route_file,
)
from tests.support.fakes.roadmap_store import (
    InMemoryRoadmapStore,
    encode_job_record,
    with_record,
)

_PASSING = CheckVerdictSummary(items=[PRCheckItem(name="Lint", bucket=CheckBucket.PASS)])
_FAILING = CheckVerdictSummary(items=[PRCheckItem(name="Lint", bucket=CheckBucket.FAIL)])
_RUNNING = CheckVerdictSummary(items=[PRCheckItem(name="Lint", bucket=CheckBucket.PENDING)])

_REPO = "dan-petty/devops-cli"
_PULL = PullStatus(state="open", draft=True)

_COMPLETE_TASKS = """\
# Tasks

## 1. Group one
- [x] 1.1 Done

## 2. Group two
- [x] 2.1 Done
"""

_UNTICKED_GROUP_2_TASKS = """\
# Tasks

## 1. Group one
- [x] 1.1 Done

## 2. Group two
- [ ] 2.1 Not done
"""

_STAGE_ITEM = Item(number=3321, title="a plan", url="u")


def _stage_draft(title: str, body: str) -> Draft:
    return Draft(
        kind=DraftKind.STAGE_PLAN,
        pull=PullStatus(state="open", draft=True, title=title, body=body),
        item=_STAGE_ITEM,
        checks=_PASSING,
    )


def test_draft_readiness_refuses_a_stage_plan_whose_title_summary_is_a_placeholder() -> None:
    draft = _stage_draft("docs(spec): plan #3321 x", "A real body.")

    result = draft_readiness(draft)

    assert (result.answer, "placeholder" in result.reason) == (Answer.REFUSE, True)


def test_draft_readiness_refuses_a_stage_plan_whose_body_is_a_placeholder() -> None:
    draft = _stage_draft("docs(spec): plan #3321 Refuse a placeholder summary", "x")

    result = draft_readiness(draft)

    assert (result.answer, "placeholder" in result.reason) == (Answer.REFUSE, True)


def test_draft_readiness_marks_a_complete_stage_plan_ready() -> None:
    draft = _stage_draft(
        "docs(spec): plan #3321 Refuse a placeholder summary",
        "Plans #3321",
    )

    result = draft_readiness(draft)

    assert result.answer is Answer.READY


@pytest.mark.parametrize(
    ("kind", "declared", "change", "checks", "expected_answer"),
    [
        (DraftKind.STAGE_PLAN, False, None, _PASSING, Answer.READY),
        (DraftKind.STAGE_PLAN, False, None, _FAILING, Answer.REFUSE),
        (
            DraftKind.IMPLEMENT,
            False,
            ChangeFacts(archived=True, tasks_text=_COMPLETE_TASKS),
            _PASSING,
            Answer.READY,
        ),
        (
            DraftKind.IMPLEMENT,
            False,
            ChangeFacts(archived=True, tasks_text=_UNTICKED_GROUP_2_TASKS),
            _PASSING,
            Answer.REFUSE,
        ),
        (DraftKind.AGENT, True, None, _PASSING, Answer.READY),
        (DraftKind.AGENT, False, None, _PASSING, Answer.WAIT),
        (DraftKind.PERSON, True, None, _PASSING, Answer.READY),
        (DraftKind.PERSON, False, None, _PASSING, Answer.WAIT),
    ],
)
def test_draft_readiness_table_covers_four_kinds_complete_and_incomplete(
    kind: DraftKind,
    declared: bool,
    change: ChangeFacts | None,
    checks: CheckVerdictSummary,
    expected_answer: Answer,
) -> None:
    draft = Draft(
        kind=kind,
        pull=_PULL,
        declared=declared,
        change=change,
        checks=checks,
    )
    result = draft_readiness(draft)
    assert result.answer is expected_answer
    if kind is DraftKind.IMPLEMENT and change is not None and "Not done" in change.tasks_text:
        assert result.reason == MESSAGES.roadmap.draft_unticked_tasks.format(count=1)


def test_draft_readiness_waits_when_a_check_runs() -> None:
    draft = Draft(kind=DraftKind.STAGE_PLAN, pull=_PULL, checks=_RUNNING)
    result = draft_readiness(draft)
    assert result.answer is Answer.WAIT


def test_draft_readiness_skips_checks_rule_when_checks_is_none() -> None:
    draft = Draft(
        kind=DraftKind.IMPLEMENT,
        pull=_PULL,
        change=ChangeFacts(archived=True, tasks_text=_COMPLETE_TASKS),
        checks=None,
    )
    result = draft_readiness(draft)
    assert result.answer is Answer.READY


def test_draft_readiness_refuses_unarchived_change_with_every_task_ticked() -> None:
    draft = Draft(
        kind=DraftKind.IMPLEMENT,
        pull=_PULL,
        change=ChangeFacts(archived=False, tasks_text=_COMPLETE_TASKS),
        checks=_PASSING,
    )
    result = draft_readiness(draft)
    assert result.answer is Answer.REFUSE


def test_draft_readiness_accepts_a_neutral_plan_for_the_implement_kind() -> None:
    """A plan that only passes `openspec validate` has `make test` tasks and no `Kind`, `Reads` or
    `Changes` line, and no `design.md`. The implement pull request that delivers it is ready when
    each task is ticked and the change is archived (#8039)."""
    tasks_text = "## 1. Fix it\n\n- [x] 1.1 Fix the bug\n  - Verification: `$ make test`\n"
    draft = Draft(
        kind=DraftKind.IMPLEMENT,
        pull=_PULL,
        change=ChangeFacts(archived=True, tasks_text=tasks_text),
        checks=_PASSING,
    )

    assert draft_readiness(draft).answer is Answer.READY


def test_draft_readiness_refuses_missing_change_for_implement_kind() -> None:
    draft = Draft(
        kind=DraftKind.IMPLEMENT,
        pull=_PULL,
        change=None,
        checks=_PASSING,
    )
    result = draft_readiness(draft)
    assert result.answer is Answer.REFUSE


def test_draft_readiness_extra_check_refuses_complete_draft() -> None:
    draft = Draft(kind=DraftKind.STAGE_PLAN, pull=_PULL, checks=_PASSING)

    def extra(_d: Draft) -> Readiness:
        return Readiness(Answer.REFUSE, "evaluated alignment failed")

    result = draft_readiness(draft, extra_checks=(extra,))
    assert result.answer is Answer.REFUSE
    assert result.reason == "evaluated alignment failed"


_HEAD = "a" * 40
_OLDER_HEAD = "b" * 40


def _record(head: str, verdict: ReviewVerdict, *, minutes: int = 0) -> ReviewRecord:
    return ReviewRecord(
        head=head,
        verdict=verdict,
        lens=Persona.CHALLENGER,
        updated_at=datetime(2026, 12, 25, 4, minutes, tzinfo=UTC),
    )


def _summary(*records: ReviewRecord) -> ReviewRecordsSummary:
    return ReviewRecordsSummary(pull_request=335, repo=_REPO, head=_HEAD, records=tuple(records))


def _implement_draft(review_records: ReviewRecordsSummary | None) -> Draft:
    return Draft(
        kind=DraftKind.IMPLEMENT,
        pull=PullStatus(state="open", draft=True, head_sha=_HEAD),
        change=ChangeFacts(archived=True, tasks_text=_COMPLETE_TASKS),
        checks=_PASSING,
        review_records=review_records,
    )


def test_draft_readiness_refuses_a_head_with_a_defects_record_naming_the_lens() -> None:
    draft = _implement_draft(_summary(_record(_HEAD, ReviewVerdict.DEFECTS)))

    result = draft_readiness(draft)

    assert result == Readiness(
        Answer.REFUSE,
        MESSAGES.roadmap.draft_review_defects.format(head=_HEAD, lenses="challenger"),
    )


def test_draft_readiness_ignores_a_defects_record_of_an_older_head() -> None:
    draft = _implement_draft(_summary(_record(_OLDER_HEAD, ReviewVerdict.DEFECTS)))

    assert draft_readiness(draft).answer is Answer.READY


def test_draft_readiness_clears_after_a_later_clean_record_of_the_same_lens() -> None:
    draft = _implement_draft(
        _summary(
            _record(_HEAD, ReviewVerdict.DEFECTS),
            _record(_HEAD, ReviewVerdict.CLEAN, minutes=1),
        )
    )

    assert draft_readiness(draft).answer is Answer.READY


def test_draft_readiness_with_no_review_record_answers_ready() -> None:
    assert draft_readiness(_implement_draft(None)).answer is Answer.READY


def test_kind_of_resolves_the_four_kinds_from_records_and_claims() -> None:
    item_implement = Item(
        number=1,
        title="one",
        url="u1",
        job_record={ImplementRecordKey.PR: "335"},
    )
    item_agent = Item(
        number=2,
        title="two",
        url="u2",
        owner="agent",
    )
    item_stage = Item(
        number=3,
        title="three",
        url="u3",
        job_record={StageRecordKey.PR: "335"},
    )
    item_none = Item(
        number=4,
        title="four",
        url="u4",
    )

    assert kind_of(item_implement, 335) is DraftKind.IMPLEMENT
    assert kind_of(item_agent, 335) is DraftKind.AGENT
    assert kind_of(item_stage, 335) is DraftKind.STAGE_PLAN
    assert kind_of(item_none, 335) is DraftKind.PERSON


def test_kind_of_claim_beats_record() -> None:
    item = Item(
        number=5,
        title="five",
        url="u5",
        owner="agent",
        job_record={StageRecordKey.PR: "335"},
    )
    assert kind_of(item, 335) is DraftKind.AGENT


def test_kind_of_no_item_gives_person() -> None:
    assert kind_of(None, 335) is DraftKind.PERSON


def test_kind_of_resolves_human_owner_and_label() -> None:
    item_human = Item(number=1, title="one", url="u1", owner="human")
    item_human_label = Item(number=2, title="two", url="u2", labels=("owner/human",))
    assert kind_of(item_human, 335) is DraftKind.PERSON
    assert kind_of(item_human_label, 335) is DraftKind.PERSON


def test_check_failure_reason_cancelled_check() -> None:
    checks = CheckVerdictSummary(
        exit_code=1,
        items=[PRCheckItem(name="Build", bucket=CheckBucket.CANCEL)],
    )
    draft = Draft(kind=DraftKind.STAGE_PLAN, pull=_PULL, checks=checks)
    res = draft_readiness(draft)
    assert res.answer is Answer.REFUSE
    assert "Build" in res.reason


def test_check_failure_reason_fallthrough() -> None:
    checks = CheckVerdictSummary(exit_code=1, items=[])
    reason = _check_failure_reason(checks)
    assert "could not say whether the checks passed" in reason.lower()


def test_read_draft_with_active_change_and_no_pull_arg() -> None:
    store = InMemoryRoadmapStore()
    issue_num = store.seed_issue(
        "Issue 1",
        body=with_record("", encode_job_record({}, {ImplementRecordKey.PR: "335"})),
        fields={ItemField.PRIORITY: "P2-Medium"},
    )
    client = MagicMock()
    client.get_pull_status.return_value = PullStatus(
        state="open",
        draft=True,
        head_ref=f"fix/{issue_num}-feature",
        head_sha="sha123",
    )
    client.get_compare_files.return_value = CompareFiles(
        files=[
            PullRequestFile(
                filename=f"openspec/changes/{issue_num}-feature/tasks.md", status="added"
            ),
        ],
        truncated=False,
        merge_base="base123",
    )
    client.get_file_at.return_value = _COMPLETE_TASKS

    draft = read_draft("dan-petty/devops-cli", 335, store=store, client=client)

    client.get_pull_status.assert_called_once_with("dan-petty/devops-cli", 335)
    assert draft.kind is DraftKind.IMPLEMENT
    assert draft.change is not None
    assert draft.change.archived is False
    assert draft.change.tasks_text == _COMPLETE_TASKS


def test_read_draft_reads_the_files_from_the_compare_of_the_base_branch_and_head(
    github_api: GitHubApiFake,
) -> None:
    """GitHub does not move `base.sha` when a merge commit moves the merge base, so an implement
    draft's files are the compare of the base branch and the head commit, and no read names the
    stale `base.sha` (#2530)."""
    store = InMemoryRoadmapStore()
    issue_num = store.seed_issue(
        "Issue 1",
        body=with_record("", encode_job_record({}, {ImplementRecordKey.PR: "335"})),
        fields={ItemField.PRIORITY: "P2-Medium"},
    )
    head, stale = "a" * 40, "b" * 40
    pull = PullStatus.model_validate(
        {
            "state": "open",
            "draft": True,
            "head": {"ref": f"fix/{issue_num}-feature", "sha": head},
            "base": {"ref": "main", "sha": stale},
        }
    )
    tasks = f"openspec/changes/{issue_num}-feature/tasks.md"
    route_compare_files(
        github_api,
        _REPO,
        "main",
        head,
        pull_request_file_payload(tasks, "added"),
        merge_base="c" * 40,
    )
    route_file(github_api, _REPO, tasks, head, _COMPLETE_TASKS)
    github_api.route("GET", f"/repos/{_REPO}/issues/335/comments?per_page=100", github_json([]))

    draft = read_draft(_REPO, 335, pull=pull, store=store, client=get_github_session().client)

    assert (draft.change, [request for request in github_api.requested if stale in request]) == (
        ChangeFacts(archived=False, tasks_text=_COMPLETE_TASKS),
        [],
    )
    assert [request.split("?")[0] for request in github_api.requested] == [
        f"GET https://api.github.com/repos/{_REPO}/issues/335/comments",
        f"GET https://api.github.com/repos/{_REPO}/compare/main...{head}",
        f"GET https://api.github.com/repos/{_REPO}/contents/{tasks}",
    ]


def test_an_implement_draft_whose_compare_holds_the_file_limit_is_refused_naming_it(
    github_api: GitHubApiFake,
    git_fake: GitFake,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A compare answer at GitHub's limit of files can hide the change folder, and the checkout
    does not hold the commits, so the draft is refused with a reason that names the limit, and
    not as a missing change (#2530)."""
    git_fake.replay("unfetched_commits")
    (tmp_path / "repo" / ".git").mkdir(parents=True)
    monkeypatch.chdir(tmp_path / "repo")
    store = InMemoryRoadmapStore()
    issue_num = store.seed_issue(
        "Issue 1",
        body=with_record("", encode_job_record({}, {ImplementRecordKey.PR: "335"})),
        fields={ItemField.PRIORITY: "P2-Medium"},
    )
    head = "a" * 40
    pull = PullStatus.model_validate(
        {
            "state": "open",
            "draft": True,
            "head": {"ref": f"fix/{issue_num}-feature", "sha": head},
            "base": {"ref": "main", "sha": "b" * 40},
        }
    )
    files = [
        pull_request_file_payload(f"src/m{n}.py") for n in range(CONST_GITHUB_COMPARE_FILES_LIMIT)
    ]
    route_compare_files(github_api, _REPO, "main", head, *files, merge_base="c" * 40)
    github_api.route("GET", f"/repos/{_REPO}/issues/335/comments?per_page=100", github_json([]))

    draft = read_draft(_REPO, 335, pull=pull, store=store, client=get_github_session().client)
    readiness = draft_readiness(draft)

    assert (draft.change, draft.files_truncated, readiness.answer) == (None, True, Answer.REFUSE)
    assert readiness.reason == (
        "The compare answer holds GitHub's limit of 300 files, so the list of changed files can "
        "be incomplete and the change folder cannot be found in it."
    )


def test_read_draft_reads_the_review_records_of_the_head(
    github_api: GitHubApiFake,
) -> None:
    """`read_draft` reads the review records of the head, so `draft_readiness` holds a draft whose
    head has a `defects` record (#11455)."""
    store = InMemoryRoadmapStore()
    issue_num = store.seed_issue(
        "Issue 1",
        body=with_record("", encode_job_record({}, {ImplementRecordKey.PR: "335"})),
        fields={ItemField.PRIORITY: "P2-Medium"},
    )
    head = "a" * 40
    pull = PullStatus.model_validate(
        {
            "state": "open",
            "draft": True,
            "head": {"ref": f"fix/{issue_num}-feature", "sha": head},
            "base": {"ref": "main", "sha": "b" * 40},
        }
    )
    tasks = f"openspec/changes/archive/2026-12-25-{issue_num}-feature/tasks.md"
    route_compare_files(
        github_api,
        _REPO,
        "main",
        head,
        pull_request_file_payload(tasks, "added"),
        merge_base="c" * 40,
    )
    route_file(github_api, _REPO, tasks, head, _COMPLETE_TASKS)
    github_api.route(
        "GET",
        f"/repos/{_REPO}/issues/335/comments?per_page=100",
        github_json(
            [
                review_record_comment(
                    11,
                    head=head,
                    verdict=ReviewVerdict.DEFECTS,
                    lens=Persona.CHALLENGER,
                    author="reviewer-a",
                    repo=_REPO,
                )
            ]
        ),
    )

    draft = read_draft(_REPO, 335, pull=pull, store=store, client=get_github_session().client)
    readiness = draft_readiness(draft)

    assert draft.review_records is not None
    assert [record.verdict for record in draft.review_records.records] == [ReviewVerdict.DEFECTS]
    assert readiness == Readiness(
        Answer.REFUSE,
        MESSAGES.roadmap.draft_review_defects.format(head=head, lenses="challenger"),
    )


@pytest.mark.parametrize(
    ("branch", "kind"), [("fix/1-agent-task", DraftKind.AGENT), ("no-item", DraftKind.PERSON)]
)
def test_read_draft_keeps_the_given_records_for_a_draft_of_an_agent_or_a_person(
    branch: str, kind: DraftKind
) -> None:
    """`devops pr ready` gives the records that it read, for a draft with and without an item."""
    store = InMemoryRoadmapStore()
    store.seed_issue(
        "Issue 1", labels=("owner/agent",), fields={ItemField.PRIORITY: "P2-Medium"}, body=""
    )
    client = MagicMock()
    client.get_compare_files.return_value = CompareFiles(files=(), truncated=False, merge_base="b")
    pull = PullStatus(state="open", draft=True, head_ref=branch, head_sha=_HEAD, base_ref="main")
    records = _summary(_record(_HEAD, ReviewVerdict.DEFECTS))

    draft = read_draft(
        _REPO,
        335,
        pull=pull,
        declared=True,
        store=store,
        client=client,
        review_records=records,
        read_records=False,
    )

    assert (draft.kind, draft_readiness(draft).answer) == (kind, Answer.REFUSE)
    client.list_issue_comments.assert_not_called()


def test_read_draft_non_implement_kind_reads_the_compare_files_once() -> None:
    store = InMemoryRoadmapStore()
    issue_num = store.seed_issue(
        "Issue 1",
        labels=("owner/agent",),
        fields={ItemField.PRIORITY: "P2-Medium"},
        body="",
    )
    client = MagicMock()
    client.get_compare_files.return_value = CompareFiles(
        files=(PullRequestFile(filename="src/devops_cli/sample.py", status="modified"),),
        truncated=False,
        merge_base="base123",
    )
    pull = PullStatus(
        state="open",
        draft=True,
        head_ref=f"fix/{issue_num}-agent-task",
        head_sha="sha123",
        base_ref="main",
    )

    draft = read_draft("dan-petty/devops-cli", 335, pull=pull, store=store, client=client)

    assert draft.kind is DraftKind.AGENT
    assert draft.change is None
    assert [changed.filename for changed in draft.files] == ["src/devops_cli/sample.py"]
    client.get_compare_files.assert_called_once_with("dan-petty/devops-cli", "main", "sha123")


def test_read_draft_implement_kind_with_no_change_folder_in_files() -> None:
    store = InMemoryRoadmapStore()
    issue_num = store.seed_issue(
        "Issue 1",
        body=with_record("", encode_job_record({}, {ImplementRecordKey.PR: "335"})),
        fields={ItemField.PRIORITY: "P2-Medium"},
    )
    client = MagicMock()
    pull = PullStatus(
        state="open",
        draft=True,
        head_ref=f"fix/{issue_num}-feature",
        head_sha="sha123",
    )
    client.get_compare_files.return_value = CompareFiles(
        files=[PullRequestFile(filename="src/main.py", status="modified")],
        truncated=False,
        merge_base="base123",
    )

    draft = read_draft("dan-petty/devops-cli", 335, pull=pull, store=store, client=client)

    assert draft.kind is DraftKind.IMPLEMENT
    assert draft.change is None


def test_read_draft_keeps_the_title_and_the_body_of_the_stage_plan_pull() -> None:
    store = InMemoryRoadmapStore()
    issue_num = store.seed_issue(
        "Issue 1",
        body=with_record("", encode_job_record({}, {StageRecordKey.PR: "335"})),
        fields={ItemField.PRIORITY: "P2-Medium"},
    )
    client = MagicMock()
    pull = PullStatus(
        state="open",
        draft=True,
        title="docs(spec): plan #3321 Refuse a placeholder summary",
        body="Plans #3321",
        head_ref=f"fix/{issue_num}-refuse-a-placeholder-summary",
        head_sha="sha123",
    )

    draft = read_draft("dan-petty/devops-cli", 335, pull=pull, store=store, client=client)

    assert draft.kind is DraftKind.STAGE_PLAN
    assert (draft.pull.title, draft.pull.body) == (pull.title, pull.body)


def test_a_stage_plan_draft_reads_no_group_title() -> None:
    """The readiness of a plan pull request judges the title and the body and the checks. A group
    title of `tasks.md` is the text of the plan, and `openspec validate` reads it (#8039)."""
    for tasks_text in ("## 1. x\n- [ ] 1.1 Task\n", "## 1. Archive\n- [ ] 1.1 Task\n"):
        draft = Draft(
            kind=DraftKind.STAGE_PLAN,
            pull=_PULL,
            checks=_PASSING,
            change=ChangeFacts(archived=False, tasks_text=tasks_text, archive_required=False),
        )

        assert draft_readiness(draft).answer is Answer.READY


def test_kind_of_resolves_colliding_pr_as_stage_plan_when_title_is_plan() -> None:
    item = Item(
        number=1,
        title="one",
        url="u1",
        job_record={ImplementRecordKey.PR: "335", StageRecordKey.PR: "335"},
    )
    assert (
        kind_of(item, 335, title="docs(spec): plan #1 Keep the last comment"),
        kind_of(item, 335, title="docs(openspec): plan #1 Keep the last comment"),
    ) == (DraftKind.STAGE_PLAN, DraftKind.STAGE_PLAN)


def test_kind_of_resolves_colliding_pr_as_implement_when_title_is_implement() -> None:
    item = Item(
        number=1,
        title="one",
        url="u1",
        job_record={ImplementRecordKey.PR: "335", StageRecordKey.PR: "335"},
    )
    assert kind_of(item, 335, title="fix(roadmap): keep the last comment") is DraftKind.IMPLEMENT


def test_kind_of_defaults_to_implement_on_collision_when_no_title_given() -> None:
    item = Item(
        number=1,
        title="one",
        url="u1",
        job_record={ImplementRecordKey.PR: "335", StageRecordKey.PR: "335"},
    )
    assert kind_of(item, 335) is DraftKind.IMPLEMENT


def test_read_draft_classifies_colliding_stage_plan_pr() -> None:
    store = InMemoryRoadmapStore()
    issue_num = store.seed_issue(
        "Issue 1",
        body=with_record(
            "",
            encode_job_record({}, {StageRecordKey.PR: "335", ImplementRecordKey.PR: "335"}),
        ),
        fields={ItemField.PRIORITY: "P2-Medium"},
    )
    client = MagicMock()
    pull = PullStatus(
        state="open",
        draft=True,
        title="docs(spec): plan #1 Keep the last comment",
        body="Plans #1",
        head_ref=f"fix/{issue_num}-keep-the-last-comment",
        head_sha="sha123",
    )
    client.get_compare_files.return_value = CompareFiles(
        files=[
            PullRequestFile(
                filename=f"openspec/changes/{issue_num}-feature/tasks.md", status="added"
            ),
        ],
        truncated=False,
        merge_base="base123",
    )
    client.get_file_at.return_value = _COMPLETE_TASKS

    draft = read_draft("dan-petty/devops-cli", 335, pull=pull, store=store, client=client)

    assert draft.kind is DraftKind.STAGE_PLAN


def test_draft_readiness_accepts_colliding_stage_plan_with_unticked_tasks() -> None:
    store = InMemoryRoadmapStore()
    issue_num = store.seed_issue(
        "Issue 1",
        body=with_record(
            "",
            encode_job_record({}, {StageRecordKey.PR: "335", ImplementRecordKey.PR: "335"}),
        ),
        fields={ItemField.PRIORITY: "P2-Medium"},
    )
    client = MagicMock()
    pull = PullStatus(
        state="open",
        draft=True,
        title="docs(spec): plan #1 Keep the last comment",
        body="Plans #1",
        head_ref=f"fix/{issue_num}-keep-the-last-comment",
        head_sha="sha123",
    )
    unticked_tasks = "## 1. Group 1\n- [ ] 1.1 Task one\n## 2. Group 2\n- [ ] 2.1 Task two\n"
    client.get_compare_files.return_value = CompareFiles(
        files=[
            PullRequestFile(
                filename=f"openspec/changes/{issue_num}-keep-the-last-comment/tasks.md",
                status="added",
            ),
        ],
        truncated=False,
        merge_base="base123",
    )
    client.get_file_at.return_value = unticked_tasks

    draft = read_draft("dan-petty/devops-cli", 335, pull=pull, store=store, client=client)
    readiness = draft_readiness(draft)

    assert draft.kind is DraftKind.STAGE_PLAN
    assert readiness.answer is Answer.READY


def test_kind_of_uses_has_spec_scope_for_unscoped_plan_title() -> None:
    item = Item(
        number=166,
        title="one",
        url="u1",
        job_record={ImplementRecordKey.PR: "193", StageRecordKey.PR: "193"},
    )
    assert (
        kind_of(item, 193, title="docs: plan #166 add the plan", has_spec_scope=False),
        kind_of(item, 193, title="docs: plan #166 add the plan", has_spec_scope=True),
    ) == (DraftKind.STAGE_PLAN, DraftKind.IMPLEMENT)


def test_read_draft_classifies_unscoped_plan_pr_when_repo_lacks_spec_scope() -> None:
    store = InMemoryRoadmapStore()
    store.seed_file(
        ".github/labels.yml",
        '- name: "scope/infra"\n  color: "DCDCD6"\n  description: "Infra"\n',
    )
    issue_num = store.seed_issue(
        "Issue 1",
        body=with_record(
            "",
            encode_job_record({}, {StageRecordKey.PR: "193", ImplementRecordKey.PR: "193"}),
        ),
        fields={ItemField.PRIORITY: "P1-High"},
    )
    client = MagicMock()
    pull = PullStatus(
        state="open",
        draft=True,
        title="docs: plan #1 add the plan",
        body="Plans #1",
        head_ref=f"fix/{issue_num}-add-the-plan",
        head_sha="sha123",
    )
    client.get_compare_files.return_value = CompareFiles(
        files=[
            PullRequestFile(filename=f"openspec/changes/{issue_num}-plan/tasks.md", status="added")
        ],
        truncated=False,
        merge_base="base123",
    )
    client.get_file_at.return_value = _COMPLETE_TASKS

    draft = read_draft("dan-petty/infra", 193, pull=pull, store=store, client=client)

    assert draft.kind is DraftKind.STAGE_PLAN


def test_kind_of_resolves_implement_pr_as_stage_plan_when_title_is_plan() -> None:
    """When only `implement.pr` holds the PR number, a plan title still yields STAGE_PLAN (#8570)."""
    item = Item(
        number=166,
        title="feat: add the plan",
        url="u1",
        job_record={ImplementRecordKey.PR: "335"},
    )
    assert (
        kind_of(item, 335, title="docs(spec): plan #166 add the plan"),
        kind_of(item, 335, title="fix(roadmap): keep the last comment"),
    ) == (DraftKind.STAGE_PLAN, DraftKind.IMPLEMENT)


def test_read_draft_and_readiness_accept_plan_named_only_by_implement_pr() -> None:
    """`draft_readiness` accepts a plan PR with unticked tasks even when only `implement.pr` names
    it (#8570)."""
    store = InMemoryRoadmapStore()
    issue_num = store.seed_issue(
        "Issue 166",
        body=with_record("", encode_job_record({}, {ImplementRecordKey.PR: "335"})),
        fields={ItemField.PRIORITY: "P2-Medium"},
    )
    client = MagicMock()
    pull = PullStatus(
        state="open",
        draft=True,
        title="docs(spec): plan #166 add the plan",
        body="Plans #166",
        head_ref=f"fix/{issue_num}-add-the-plan",
        head_sha="sha123",
    )
    unticked_tasks = (
        "## 1. Group 1\n"
        "- [ ] 1.1 Task 1\n- [ ] 1.2 Task 2\n- [ ] 1.3 Task 3\n"
        "- [ ] 1.4 Task 4\n- [ ] 1.5 Task 5\n"
    )
    client.get_compare_files.return_value = CompareFiles(
        files=[
            PullRequestFile(
                filename=f"openspec/changes/{issue_num}-add-the-plan/tasks.md",
                status="added",
            ),
        ],
        truncated=False,
        merge_base="base123",
    )
    client.get_file_at.return_value = unticked_tasks

    draft = read_draft("dan-petty/devops-cli", 335, pull=pull, store=store, client=client)
    readiness = draft_readiness(draft)

    assert draft.kind is DraftKind.STAGE_PLAN
    assert readiness.answer is Answer.READY
