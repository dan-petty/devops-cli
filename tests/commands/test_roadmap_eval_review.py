"""Tests for `devops roadmap eval review` and `human-verdict/*` workflow labels (#10751)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from devops_cli.commands.roadmap_eval_review import (
    HUMAN_VERDICT_ISSUE_CHANGED,
    HUMAN_VERDICT_MERGEABLE,
    HUMAN_VERDICT_REJECT,
    evaluate_review_pulls,
)
from devops_cli.roadmap.steps.review_facts import ReplyVerdict, ReviewCase, ReviewReply
from devops_cli.roadmap.workflow_labels import WORKFLOW_LABELS
from tests.support.paths import REPO_ROOT

REPO = "example-org/project"


@dataclass
class _FakeIssue:
    number: int
    body: str


@dataclass
class _FakeFile:
    filename: str
    patch: str = "@@ -1 +1 @@\n-a\n+b"


class _FakeGitHubClient:
    def __init__(
        self,
        pulls: list[dict[str, Any]],
        issues: dict[int, _FakeIssue],
        files: dict[int, list[_FakeFile]],
    ) -> None:
        self._pulls = pulls
        self._issues = issues
        self._files = files
        self.writes: list[str] = []

    def list_closed_pulls(self, repo: str) -> list[dict[str, Any]]:
        assert repo == REPO
        return list(self._pulls)

    def get_issue(self, repo: str, number: int) -> _FakeIssue:
        assert repo == REPO
        return self._issues[number]

    def get_pull_files(self, repo: str, number: int) -> list[_FakeFile]:
        assert repo == REPO
        return list(self._files.get(number, []))


class _FakeJudge:
    def __init__(self, verdicts: dict[int, ReplyVerdict]) -> None:
        self._verdicts = verdicts
        self.cases: list[ReviewCase] = []

    def judge(self, case: ReviewCase) -> ReviewReply:
        self.cases.append(case)
        return ReviewReply(verdict=self._verdicts[case.pull], reason="test verdict")


def test_workflow_labels_declare_human_verdict_family() -> None:
    by_name = {spec.name: spec for spec in WORKFLOW_LABELS}
    for name in (HUMAN_VERDICT_MERGEABLE, HUMAN_VERDICT_REJECT, HUMAN_VERDICT_ISSUE_CHANGED):
        assert name in by_name
        assert by_name[name].color
        assert by_name[name].description


def test_eval_review_filters_labels_builds_cases_and_is_read_only() -> None:
    client = _FakeGitHubClient(
        pulls=[
            {
                "number": 10,
                "title": "feat: good change",
                "body": "Closes #101",
                "labels": [{"name": HUMAN_VERDICT_MERGEABLE}],
            },
            {
                "number": 11,
                "title": "fix: bad change",
                "body": "Closes #102",
                "labels": [{"name": HUMAN_VERDICT_REJECT}],
            },
            {
                "number": 12,
                "title": "chore: stale",
                "body": "Closes #103",
                "labels": [{"name": HUMAN_VERDICT_ISSUE_CHANGED}],
            },
            {
                "number": 13,
                "title": "docs: unlabeled",
                "body": "Closes #104",
                "labels": [],
            },
        ],
        issues={
            101: _FakeIssue(101, "Issue 101 body"),
            102: _FakeIssue(102, "Issue 102 body"),
        },
        files={
            10: [_FakeFile("src/a.py")],
            11: [_FakeFile("src/b.py")],
        },
    )
    judge = _FakeJudge({10: ReplyVerdict.MERGEABLE, 11: ReplyVerdict.NEEDS_FIX})

    report = evaluate_review_pulls(REPO, client=client, judge=judge)

    assert [case.pull for case in judge.cases] == [10, 11]
    assert judge.cases[0].issue == "Issue 101 body"
    assert judge.cases[0].files == ("src/a.py",)
    assert judge.cases[1].issue == "Issue 102 body"
    assert report.agreed == 2
    assert report.count == 2
    assert client.writes == []


def test_eval_review_agreement_mapping_and_render_two_of_three() -> None:
    client = _FakeGitHubClient(
        pulls=[
            {
                "number": 1,
                "title": "feat: one",
                "body": "Closes #1",
                "labels": [{"name": HUMAN_VERDICT_MERGEABLE}],
            },
            {
                "number": 2,
                "title": "fix: two",
                "body": "Closes #2",
                "labels": [{"name": HUMAN_VERDICT_REJECT}],
            },
            {
                "number": 3,
                "title": "feat: three",
                "body": "Closes #3",
                "labels": [{"name": HUMAN_VERDICT_MERGEABLE}],
            },
        ],
        issues={i: _FakeIssue(i, f"Issue {i}") for i in (1, 2, 3)},
        files={i: [_FakeFile(f"src/f{i}.py")] for i in (1, 2, 3)},
    )
    judge = _FakeJudge(
        {
            1: ReplyVerdict.MERGEABLE,
            2: ReplyVerdict.NEEDS_FIX,
            3: ReplyVerdict.NEEDS_FIX,
        }
    )

    report = evaluate_review_pulls(REPO, client=client, judge=judge)

    assert (report.agreed, report.count) == (2, 3)
    assert report.render() == "agreement=0.67 count=3"


def test_review_cmd_dry_run_prints_request_plan(capsys: Any) -> None:
    from devops_cli.commands.roadmap_eval_review import review_cmd

    review_cmd(repo=REPO, dry_run=True)

    captured = capsys.readouterr()
    assert f"/repos/{REPO}/pulls?state=closed" in captured.out
    assert f"/repos/{REPO}/issues/<number>" in captured.out
    assert f"/repos/{REPO}/pulls/<number>/files" in captured.out


def test_job_success_doc_names_eval_review_and_p90_tokens() -> None:
    text = (REPO_ROOT / "docs" / "roadmap" / "job-success.md").read_text(encoding="utf-8")
    assert "devops roadmap eval review" in text
    assert "p90" in text
    assert "input_tokens_max" in text
    assert "`judged` alone does not suffice" in text
