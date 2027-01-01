"""Tests for the phased review step (`prepare`, `agent`, `publish`) (#7426)."""

from __future__ import annotations

import json
import logging
import os
import time
from collections.abc import Callable, Iterator, Sequence
from pathlib import Path
from typing import Any

import pytest

from devops_cli.ai.client.models import AIClientError, AIKeySpendLimitError, OutputTokenLimitError
from devops_cli.ai.mcp.generator import resolve_click_command
from devops_cli.config.constants import (
    CONST_ROADMAP_PHASE_INPUT_FILE,
    CONST_ROADMAP_PHASE_STATE_FILE,
)
from devops_cli.config.settings import reset_settings_cache
from devops_cli.exceptions import DevOpsCLIError, RoadmapPullReviewLimitError
from devops_cli.exceptions.validation import ValidationError
from devops_cli.github.client import PullStatus
from devops_cli.github.rate_limiter import get_github_rate_limiter
from devops_cli.lang import MESSAGES
from devops_cli.roadmap.phases.files import PhaseOutputError, RunFolders, write_json
from devops_cli.roadmap.phases.names import RunPhase
from devops_cli.roadmap.pr_verdict import VERDICT_LABEL_NAMES, PullKind, Verdict
from devops_cli.roadmap.steps import review, review_confirm
from devops_cli.roadmap.steps.review import (
    Judgement,
    ReviewRecordKey,
    ReviewReport,
    ReviewResult,
)
from devops_cli.roadmap.steps.review_facts import (
    ReplyEvidence,
    ReplyVerdict,
    ReviewCase,
    Reviewer,
    ReviewReply,
)
from devops_cli.roadmap.steps.review_phases import (
    REVIEW_VERDICT_FILE,
    ReviewInput,
    ReviewJudgementData,
    ReviewState,
    ReviewVerdictFile,
    agent_phase,
    prepare_phase,
    publish_phase,
)
from devops_cli.roadmap.stores.store import ImplementRecordKey, ItemField, StageRecordKey
from tests.support.fakes.github import (
    GitHubApiFake,
    github_json,
    github_text,
    route_compare_files,
    route_file,
)
from tests.support.fakes.roadmap_store import InMemoryRoadmapStore

pytestmark = pytest.mark.usefixtures("keyring_store")

Cli = Callable[..., Any]
REPO = "example/project"
HEAD = "a" * 40
BRANCH = "feat/7-sample"
CODE = "src/devops_cli/sample.py"


class _SpyJudge:
    """Fake judge that records the environment during `judge()` and returns a fixed reply."""

    def __init__(self, reply: ReviewReply) -> None:
        self._reply = reply
        self.cases: list[ReviewCase] = []
        self.reviewers: list[Reviewer] = []
        self.saw_app_key: list[bool] = []

    def judge(self, case: ReviewCase, reviewer: Reviewer) -> ReviewReply:
        self.reviewers.append(reviewer)
        self.cases.append(case)
        self.saw_app_key.append("DEVOPS_CLI_SERVICE_GITHUB_APP_PRIVATE_KEY" in os.environ)
        return self._reply


@pytest.fixture
def defects_like_issue(monkeypatch: pytest.MonkeyPatch) -> list[bool]:
    """The runs of the reviewer of defects answer as the reviewer of the issue does. They read a real
    clone, which `test_roadmap_step_review_confirm.py` tests. Holds whether each saw the App key."""
    saw_app_key: list[bool] = []

    def replies(_case: ReviewCase, issue: ReviewReply, **_: object) -> dict[Reviewer, ReviewReply]:
        saw_app_key.append("DEVOPS_CLI_SERVICE_GITHUB_APP_PRIVATE_KEY" in os.environ)
        return dict.fromkeys(Reviewer, issue)

    monkeypatch.setattr(review_confirm, "delivery_replies", replies)
    return saw_app_key


def _route_pull(
    github_api: GitHubApiFake,
    item_num: int,
    pull: int,
    *,
    head: str = HEAD,
    labels: Sequence[str] = (),
) -> None:
    """Answer the read of the open delivery draft `pull` of item `item_num`, which holds `labels`."""
    payload = {
        "number": pull,
        "state": "open",
        "draft": True,
        "merged": False,
        "title": f"feat: deliver #{item_num}",
        "body": f"Closes #{item_num}",
        "mergeable": True,
        "mergeable_state": "clean",
        "head": {"ref": f"feat/{item_num}-sample", "sha": head},
        "base": {"ref": "main"},
        "user": {"login": "devops-cli[bot]"},
        "labels": [{"name": name} for name in labels],
    }
    github_api.route("GET", f"/repos/{REPO}/pulls/{pull}", github_json(payload))


def _seed_open_delivery(
    store: InMemoryRoadmapStore,
    github_api: GitHubApiFake,
    *,
    head: str = HEAD,
    labels: Sequence[str] = (),
) -> tuple[int, int]:
    """Seed one open green bot delivery PR and route all GitHub reads for `prepare` & `publish`."""
    get_github_rate_limiter().update_quota(
        "graphql", remaining=5000, limit=5000, reset_epoch=time.time() + 600.0
    )
    item_num = store.seed_issue(
        "Sample item",
        body="## Summary\nAdd sample.\n",
        fields={ItemField.PRIORITY: "P2-Medium"},
    )
    branch_name = f"feat/{item_num}-sample"
    pull = store.seed_pull(
        f"feat: deliver #{item_num}", head_ref=branch_name, draft=True, labels=labels
    )
    _route_pull(github_api, item_num, pull, head=head, labels=labels)
    github_api.route(
        "GET",
        f"/repos/{REPO}/commits/{head}/check-runs?per_page=100",
        github_json(
            {
                "check_runs": [
                    {
                        "name": "Tests & Coverage",
                        "status": "completed",
                        "conclusion": "success",
                    }
                ]
            }
        ),
    )
    archive_tasks = f"openspec/changes/archive/2026-12-14-{item_num}-sample/tasks.md"
    route_compare_files(
        github_api,
        REPO,
        "main",
        head,
        {"filename": CODE, "status": "modified"},
        {"filename": archive_tasks, "status": "added"},
        merge_base="0" * 40,
    )
    github_api.route(
        "GET",
        f"/repos/{REPO}/compare/main...{head}",
        github_text(
            f"diff --git a/{CODE} b/{CODE}\n+pass\n",
            media_type="application/vnd.github.diff",
        ),
    )
    route_file(github_api, REPO, archive_tasks, head, "- [x] 1.1 Done\n")
    github_api.route(
        "POST",
        "/graphql",
        github_json(
            {
                "data": {
                    "repository": {
                        "pullRequest": {
                            "reviewThreads": {"nodes": []},
                            "timelineItems": {"nodes": []},
                        },
                        "ref": {
                            "target": {
                                "history": {
                                    "nodes": [
                                        {
                                            "oid": "0" * 40,
                                            "associatedPullRequests": {"nodes": []},
                                        }
                                    ]
                                }
                            }
                        },
                    }
                }
            }
        ),
    )
    return item_num, pull


@pytest.fixture
def runner_env(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    """Configure runner environment variables for phase tests."""
    monkeypatch.setenv("DEVOPS_CLI_ROADMAP_IMPLEMENT_IN_RUNNER", "true")
    monkeypatch.setenv("DEVOPS_CLI_SERVICE_GITHUB_APP_TOKEN_REPOSITORY", REPO)
    monkeypatch.setenv("DEVOPS_CLI_ROADMAP_REVIEW_MODE", "on")
    reset_settings_cache()
    yield
    reset_settings_cache()


@pytest.mark.parametrize("phase", ["prepare", "agent", "publish"])
def test_the_review_command_parses_each_phase_and_the_work_folder(
    phase: str, tmp_path: Path
) -> None:
    """Scenario: The review command parses each phase and the work folder."""
    command = resolve_click_command(("roadmap", "step", "review"))
    args = ["--pull", "12", "--head", HEAD, "--phase", phase, "--work", str(tmp_path)]

    with command.make_context("review", args) as context:
        assert context.params["pull"] == 12
        assert context.params["head"] == HEAD
        assert context.params["phase"] is RunPhase(phase)
        assert context.params["work"] == tmp_path


def test_prepare_clones_and_writes_review_input_and_json_line(
    github_api: GitHubApiFake,
    roadmap_store: InMemoryRoadmapStore,
    tmp_path: Path,
) -> None:
    """Scenario: Prepare fills the work directory."""
    item, pull = _seed_open_delivery(roadmap_store, github_api)
    roadmap_store.seed_comment(item, "Draw the label in the text color.", author_login="a-person")
    cloned: list[tuple[str, str, int, Path]] = []

    def fake_clone(repo: str, status: PullStatus, item: int, work: Path) -> Path:
        cloned.append((repo, status.head_ref, item, work))
        checkout = work / "model-clone"
        checkout.mkdir(parents=True, exist_ok=True)
        return checkout

    folders = RunFolders(tmp_path)
    report = prepare_phase(
        roadmap_store,
        REPO,
        pull,
        head=HEAD,
        folders=folders,
        clone=fake_clone,
        mode="on",
    )

    input_file = folders.work / CONST_ROADMAP_PHASE_INPUT_FILE
    state_file = folders.state / CONST_ROADMAP_PHASE_STATE_FILE
    assert len(cloned) == 1
    assert input_file.is_file()
    assert state_file.is_file()
    case = ReviewInput.model_validate_json(input_file.read_text(encoding="utf-8")).to_case()
    assert "Draw the label in the text color." in case.comments
    payload = json.loads(report.to_json())
    assert payload["job"] == "review"
    assert payload["pull"] == pull
    assert payload["head"] == HEAD


def test_agent_phase_runs_judge_with_no_app_key_and_writes_verdict(
    defects_like_issue: list[bool],
    github_api: GitHubApiFake,
    roadmap_store: InMemoryRoadmapStore,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    """Scenario: The agent phase runs with no App key."""
    _item_num, pull = _seed_open_delivery(roadmap_store, github_api)
    monkeypatch.delenv("DEVOPS_CLI_SERVICE_GITHUB_APP_PRIVATE_KEY", raising=False)

    def fake_clone(repo: str, status: PullStatus, item: int, work: Path) -> Path:
        checkout = work / "model-clone"
        checkout.mkdir(parents=True, exist_ok=True)
        return checkout

    folders = RunFolders(tmp_path)
    prepare_phase(
        roadmap_store,
        REPO,
        pull,
        head=HEAD,
        folders=folders,
        clone=fake_clone,
        mode="on",
    )

    judge = _SpyJudge(
        ReviewReply(
            verdict=ReplyVerdict.MERGEABLE,
            reason="The diff delivers the item cleanly.",
            evidence=[ReplyEvidence(path=CODE, line=1, note="Implements the change.")],
        )
    )
    report = agent_phase(folders, judge=judge)

    verdict_file = folders.out / REVIEW_VERDICT_FILE
    assert report is not None
    assert verdict_file.is_file()
    assert judge.reviewers == [Reviewer.ISSUE]
    assert judge.saw_app_key == [False]
    assert defects_like_issue == [False]
    saved = json.loads(verdict_file.read_text(encoding="utf-8"))
    assert saved["status"] == "ok"
    assert {name: reply["verdict"] for name, reply in saved["replies"].items()} == {
        "issue": "mergeable",
        "defects": "mergeable",
    }


def test_agent_cli_refuses_when_app_key_is_present(
    cli: Cli,
    monkeypatch: pytest.MonkeyPatch,
    runner_env: None,
    tmp_path: Path,
) -> None:
    """The agent phase MUST hold no App key."""
    monkeypatch.setenv("DEVOPS_CLI_SERVICE_GITHUB_APP_PRIVATE_KEY", "fake-key-for-test")
    reset_settings_cache()

    result = cli(
        "roadmap",
        "step",
        "review",
        "--repo",
        REPO,
        "--pull",
        "12",
        "--head",
        HEAD,
        "--phase",
        "agent",
        "--work",
        str(tmp_path),
        "--confirm",
    )

    assert result.exit_code == 1
    data = json.loads(result.stdout.strip())
    assert data["result"] == ReviewResult.STOPPED.value
    assert "DEVOPS_CLI_SERVICE_GITHUB_APP_PRIVATE_KEY" in data["reason"]


def _publish_rule_discard(
    github_api: GitHubApiFake,
    store: InMemoryRoadmapStore,
    folders: RunFolders,
    item_num: int,
    pull: int,
) -> tuple[ReviewReport | None, list[tuple[str, str]]]:
    """Run `publish` on the state of a `prepare` that read no verdict label and whose rules discard
    the delivery. Gives the report, and the branch and lease of each branch delete."""
    reviews = f"/repos/{REPO}/pulls/{pull}/reviews"
    github_api.route("GET", f"{reviews}?per_page=100", github_json([]))
    github_api.route("POST", reviews, github_json({"id": 101}, status=201))
    github_api.route("PATCH", f"/repos/{REPO}/pulls/{pull}", github_json({"state": "closed"}))
    github_api.route("GET", f"/repos/{REPO}/issues/{pull}/comments?per_page=100", github_json([]))
    github_api.route(
        "POST",
        f"/repos/{REPO}/issues/{pull}/comments",
        github_json(
            {"id": 202, "html_url": f"https://github.com/{REPO}/pull/{pull}#issuecomment-202"},
            status=201,
        ),
    )
    status = PullStatus(
        state="open",
        draft=True,
        merged=False,
        head_sha=HEAD,
        head_ref=f"feat/{item_num}-sample",
        base_ref="main",
        title=f"feat: deliver #{item_num}",
        body=f"Closes #{item_num}",
        author="devops-cli[bot]",
        labels=(),
    )
    state = ReviewState(
        repo=REPO,
        pull=pull,
        item=item_num,
        head=HEAD,
        kind=PullKind.DELIVERY.value,
        mode="on",
        rounds=0,
        files=(CODE,),
        status=status.model_dump(mode="json"),
        rule_judgement=ReviewJudgementData.from_judgement(
            Judgement(
                Verdict.DISCARD_IMPLEMENTATION,
                "The delivery must be discarded.",
                (f"`{CODE}`: wrong target",),
                source="rule",
            )
        ),
    )
    write_json(folders.state / CONST_ROADMAP_PHASE_STATE_FILE, state)
    deleted: list[tuple[str, str]] = []
    report = publish_phase(
        store,
        REPO,
        pull,
        folders=folders,
        confirm=True,
        withdraw=lambda branch, lease: deleted.append((branch, lease)),
        mode="on",
    )
    return report, deleted


def test_publish_phase_writes_label_review_and_pushes_discard_branch(
    github_api: GitHubApiFake,
    roadmap_store: InMemoryRoadmapStore,
    tmp_path: Path,
) -> None:
    """Scenario: Publish posts the verdict and the branch."""
    item_num, pull = _seed_open_delivery(roadmap_store, github_api)

    report, deleted = _publish_rule_discard(
        github_api, roadmap_store, RunFolders(tmp_path).make(), item_num, pull
    )

    assert report is not None
    assert report.result is ReviewResult.JUDGED
    assert report.verdict is Verdict.DISCARD_IMPLEMENTATION
    assert report.written is True
    assert deleted == [(f"feat/{item_num}-sample", HEAD)]
    assert pull in roadmap_store.labelled_pulls("verdict/discard-implementation")
    sent_methods = [(req.method, req.url.path) for req in github_api.sent]
    assert ("POST", f"/repos/{REPO}/pulls/{pull}/reviews") in sent_methods
    assert ("PATCH", f"/repos/{REPO}/pulls/{pull}") in sent_methods


def test_publish_discards_nothing_when_another_verdict_label_was_set_after_prepare(
    github_api: GitHubApiFake,
    roadmap_store: InMemoryRoadmapStore,
    tmp_path: Path,
) -> None:
    """Scenario: A person sets another verdict label during a run whose verdict is a discard. The
    review is posted and recorded, but publish deletes no branch, closes no pull request, returns no
    item and keeps the label (#11646)."""
    item_num, pull = _seed_open_delivery(roadmap_store, github_api)
    item = roadmap_store.item(item_num)
    assert item is not None
    marks = {ImplementRecordKey.PR: str(pull)}
    roadmap_store.set_field(item, ItemField.STATUS, "In Review", marks=marks)
    roadmap_store.label_issue(pull, "verdict/fix-implementation")
    _route_pull(github_api, item_num, pull, labels=["verdict/fix-implementation"])

    report, deleted = _publish_rule_discard(
        github_api, roadmap_store, RunFolders(tmp_path).make(), item_num, pull
    )

    assert report is not None
    assert (report.verdict, report.label) == (
        Verdict.DISCARD_IMPLEMENTATION,
        "verdict/fix-implementation",
    )
    assert deleted == []
    writes = [(r.method, r.url.path) for r in github_api.sent if r.method in ("PATCH", "POST")]
    assert [write for write in writes if write[1] != "/graphql"] == [
        ("POST", f"/repos/{REPO}/pulls/{pull}/reviews")
    ]
    assert {name for name in VERDICT_LABEL_NAMES if pull in roadmap_store.labelled_pulls(name)} == {
        "verdict/fix-implementation"
    }
    held = roadmap_store.item(item_num)
    assert held is not None
    assert (held.status, held.job_record.get(ImplementRecordKey.PR)) == ("In Review", str(pull))
    assert held.job_record.get(ReviewRecordKey.VERDICT) == Verdict.DISCARD_IMPLEMENTATION.value
    assert held.job_record.get(ReviewRecordKey.DISCARD) is None
    assert roadmap_store.comments_on(item_num) == []


@pytest.mark.usefixtures("defects_like_issue")
def test_publish_phase_writes_model_verdict_from_agent_output(
    github_api: GitHubApiFake,
    roadmap_store: InMemoryRoadmapStore,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    """End-to-end prepare -> agent -> publish posts model verdict in mode on."""
    item_num, pull = _seed_open_delivery(roadmap_store, github_api)
    github_api.route("GET", f"/repos/{REPO}/pulls/{pull}/reviews?per_page=100", github_json([]))
    github_api.route(
        "POST", f"/repos/{REPO}/pulls/{pull}/reviews", github_json({"id": 101}, status=201)
    )
    monkeypatch.delenv("DEVOPS_CLI_SERVICE_GITHUB_APP_PRIVATE_KEY", raising=False)

    def fake_clone(repo: str, status: PullStatus, item: int, work: Path) -> Path:
        checkout = work / "model-clone"
        checkout.mkdir(parents=True, exist_ok=True)
        return checkout

    message = tmp_path / "termination-log"
    message.touch()
    folders = RunFolders(tmp_path, termination_message=message)
    prepare_phase(
        roadmap_store,
        REPO,
        pull,
        head=HEAD,
        folders=folders,
        clone=fake_clone,
        mode="on",
    )
    agent_phase(
        folders,
        judge=_SpyJudge(
            ReviewReply(
                verdict=ReplyVerdict.NEEDS_FIX,
                reason="Missing edge case check.",
                evidence=[ReplyEvidence(path=CODE, line=10, note="Handles empty input.")],
            )
        ),
    )

    report = publish_phase(
        roadmap_store,
        REPO,
        pull,
        folders=folders,
        confirm=True,
        withdraw=lambda _b, _l: None,
        mode="on",
    )

    assert report is not None
    assert report.result is ReviewResult.JUDGED
    assert report.verdict is Verdict.NEEDS_FIX
    assert report.written is True
    assert json.loads(message.read_text(encoding="utf-8"))["stop_reason"] == "ok"
    assert StageRecordKey.PR not in (
        roadmap_store.item(item_num).job_record if roadmap_store.item(item_num) else {}
    )


@pytest.mark.usefixtures("defects_like_issue")
@pytest.mark.parametrize(
    ("before", "after", "held", "ready"),
    [
        pytest.param(
            {"verdict/mergeable"},
            {"verdict/fix-implementation"},
            {"verdict/fix-implementation"},
            False,
            id="another-label",
        ),
        pytest.param(
            {"verdict/mergeable"},
            {"verdict/issue-changed", "verdict/mergeable"},
            {"verdict/issue-changed", "verdict/mergeable"},
            False,
            id="a-second-label",
        ),
        pytest.param(
            set(), {"verdict/discard-plan"}, {"verdict/discard-plan"}, False, id="a-first-label"
        ),
        pytest.param(
            {"verdict/mergeable"},
            {"verdict/mergeable"},
            {"verdict/mergeable"},
            True,
            id="no-change",
        ),
        pytest.param(
            {"verdict/mergeable"},
            {"scope/roadmap", "verdict/mergeable"},
            {"verdict/mergeable"},
            True,
            id="a-label-that-is-no-verdict",
        ),
        pytest.param(
            {"verdict/fix-implementation"},
            set(),
            {"verdict/mergeable"},
            True,
            id="a-label-taken-off",
        ),
        pytest.param(
            {"verdict/fix-implementation"},
            {"verdict/mergeable"},
            {"verdict/mergeable"},
            True,
            id="the-label-of-the-verdict",
        ),
    ],
)
def test_publish_keeps_a_verdict_label_that_changed_after_prepare(
    before: set[str],
    after: set[str],
    held: set[str],
    ready: bool,
    github_api: GitHubApiFake,
    roadmap_store: InMemoryRoadmapStore,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
    tmp_path: Path,
) -> None:
    """Scenario: A person sets another verdict label during the run. The reviews and the record say
    Mergeable, but the label stays, and the draft stays a draft. With no such change, publish writes
    its label and marks the draft ready (#11646)."""
    item_num, pull = _seed_open_delivery(roadmap_store, github_api, labels=sorted(before))
    item = roadmap_store.item(item_num)
    assert item is not None
    roadmap_store.set_marks(item, {ImplementRecordKey.PR: str(pull)})
    reviews = f"/repos/{REPO}/pulls/{pull}/reviews"
    github_api.route("GET", f"{reviews}?per_page=100", github_json([]))
    github_api.route("POST", reviews, github_json({"id": 101}, status=201))
    github_api.route("GET", f"/repos/{REPO}/issues/{pull}/comments?per_page=100", github_json([]))
    monkeypatch.delenv("DEVOPS_CLI_SERVICE_GITHUB_APP_PRIVATE_KEY", raising=False)
    marked: list[int] = []
    monkeypatch.setattr(review, "mark_ready", lambda repo, number, **_: marked.append(number))
    folders = RunFolders(tmp_path)
    prepare_phase(
        roadmap_store,
        REPO,
        pull,
        head=HEAD,
        folders=folders,
        clone=lambda repo, status, item, work: work,
        mode="on",
    )
    for name in before - after:
        roadmap_store.unlabel_issue(pull, name)
    for name in after - before:
        roadmap_store.label_issue(pull, name)
    _route_pull(github_api, item_num, pull, labels=sorted(after))
    agent_phase(
        folders, judge=_SpyJudge(ReviewReply(verdict=ReplyVerdict.MERGEABLE, reason="Complete."))
    )

    with caplog.at_level(logging.INFO, logger=review.__name__):
        report = publish_phase(roadmap_store, REPO, pull, folders=folders, confirm=True, mode="on")

    assert report is not None
    assert (report.result, report.verdict) == (ReviewResult.JUDGED, Verdict.MERGEABLE)
    assert {
        name for name in VERDICT_LABEL_NAMES if pull in roadmap_store.labelled_pulls(name)
    } == held
    assert report.label == ", ".join(sorted(held))
    assert marked == ([pull] if ready else [])
    item = roadmap_store.item(item_num)
    assert item is not None
    assert item.job_record.get(ReviewRecordKey.VERDICT) == Verdict.MERGEABLE.value
    posted = [
        json.loads(r.content)["body"]
        for r in github_api.sent
        if r.method == "POST" and r.url.path == reviews
    ]
    assert len(posted) == len(Reviewer)
    kept = f"keep the verdict label `{', '.join(sorted(held))}`"
    assert [kept in body for body in posted] == [not ready] * len(Reviewer)
    assert (kept in report.action) is not ready
    assert any(", ".join(sorted(held)) in line for line in caplog.messages) is not ready


def test_review_step_stops_outside_a_runner_with_json_result_line(
    cli: Cli,
    github_api: GitHubApiFake,
    roadmap_store: InMemoryRoadmapStore,
) -> None:
    """Scenario: A run outside a runner stops."""
    result = cli(
        "roadmap",
        "step",
        "review",
        "--repo",
        REPO,
        "--pull",
        "12",
        "--head",
        HEAD,
        "--confirm",
    )

    assert result.exit_code == 1
    assert github_api.sent == []
    payload = json.loads(result.stdout.strip())
    assert payload["job"] == "review"
    assert payload["pull"] == 12
    assert payload["result"] == ReviewResult.STOPPED.value
    assert MESSAGES.roadmap.implement_job_runner_refused in payload["reason"]


def _fake_clone(_repo: str, _status: PullStatus, _item: int, work: Path) -> Path:
    checkout = work / "model-clone"
    checkout.mkdir(parents=True, exist_ok=True)
    return checkout


def _open_status(item_num: int, head: str = HEAD) -> PullStatus:
    return PullStatus(
        state="open",
        draft=True,
        merged=False,
        head_sha=head,
        head_ref=f"feat/{item_num}-sample",
        base_ref="main",
        title=f"feat: deliver #{item_num}",
        body=f"Closes #{item_num}",
        author="devops-cli[bot]",
        labels=(),
    )


def test_prepare_and_publish_cover_off_closed_guarded_waiting_and_holds(
    github_api: GitHubApiFake,
    roadmap_store: InMemoryRoadmapStore,
    tmp_path: Path,
) -> None:
    """`prepare_phase` and `publish_phase` handle off, closed, finish_discard, guarded, waiting and
    held verdict cleanly (#7426)."""
    item_num, pull = _seed_open_delivery(roadmap_store, github_api, labels=("verdict/mergeable",))

    # 1. mode == "off"
    f_off = RunFolders(tmp_path / "off")
    off_report = prepare_phase(
        roadmap_store, REPO, pull, folders=f_off, clone=_fake_clone, mode="off"
    )
    assert off_report.to_json()
    assert json.loads(off_report.to_json())["result"] == ReviewResult.SKIPPED.value
    assert publish_phase(roadmap_store, REPO, pull, folders=f_off, mode="off") is None

    # 2. guarded skip (head mismatch)
    f_guard = RunFolders(tmp_path / "guard")
    guard_report = prepare_phase(
        roadmap_store, REPO, pull, head="b" * 40, folders=f_guard, clone=_fake_clone, mode="on"
    )
    assert json.loads(guard_report.to_json())["result"] == ReviewResult.SKIPPED.value

    # 3. holds (already judged by model for this head + issue text)
    item = roadmap_store.item(item_num)
    assert item is not None
    from devops_cli.roadmap.body_hash import body_hashes

    digest = body_hashes(item.body)[0]
    roadmap_store.set_marks(
        item,
        {
            ReviewRecordKey.KEY: f"{pull}:{HEAD}:{digest[:12]}",
            ReviewRecordKey.SOURCE: "model",
        },
    )
    f_holds = RunFolders(tmp_path / "holds")
    holds_report = prepare_phase(
        roadmap_store, REPO, pull, head=HEAD, folders=f_holds, clone=_fake_clone, mode="on"
    )
    assert json.loads(holds_report.to_json())["result"] == ReviewResult.SKIPPED.value

    # 4. waiting (pending check-run)
    roadmap_store.set_marks(item, {ReviewRecordKey.KEY: None, ReviewRecordKey.SOURCE: None})
    github_api.route(
        "GET",
        f"/repos/{REPO}/commits/{HEAD}/check-runs?per_page=100",
        github_json(
            {
                "check_runs": [
                    {
                        "name": "Tests & Coverage",
                        "status": "in_progress",
                        "conclusion": None,
                    }
                ]
            }
        ),
    )
    f_wait = RunFolders(tmp_path / "wait")
    wait_prep = prepare_phase(
        roadmap_store, REPO, pull, head=HEAD, folders=f_wait, clone=_fake_clone, mode="on"
    )
    assert json.loads(wait_prep.to_json())["result"] == "prepared"
    wait_pub = publish_phase(roadmap_store, REPO, pull, folders=f_wait, confirm=False, mode="plan")
    assert wait_pub is not None
    assert wait_pub.result is ReviewResult.WAIT

    # 5. closed PR without discard mark, then with discard mark
    closed_pr = {
        "number": pull,
        "state": "closed",
        "draft": False,
        "merged": False,
        "title": f"feat: deliver #{item_num}",
        "body": f"Closes #{item_num}",
        "mergeable": False,
        "mergeable_state": "unknown",
        "head": {"ref": f"feat/{item_num}-sample", "sha": HEAD},
        "base": {"ref": "main"},
        "user": {"login": "devops-cli[bot]"},
        "labels": [],
    }
    github_api.route("GET", f"/repos/{REPO}/pulls/{pull}", github_json(closed_pr))
    f_closed = RunFolders(tmp_path / "closed")
    closed_report = prepare_phase(
        roadmap_store, REPO, pull, folders=f_closed, clone=_fake_clone, mode="on"
    )
    assert json.loads(closed_report.to_json())["result"] == ReviewResult.SKIPPED.value

    roadmap_store.set_marks(item, {ReviewRecordKey.DISCARD: f"{pull}:{HEAD}"})
    f_disc = RunFolders(tmp_path / "finish-discard")
    disc_prep = prepare_phase(
        roadmap_store, REPO, pull, folders=f_disc, clone=_fake_clone, mode="on"
    )
    assert json.loads(disc_prep.to_json())["result"] == "prepared"
    withdrawn: list[tuple[str, str]] = []
    disc_pub = publish_phase(
        roadmap_store,
        REPO,
        pull,
        folders=f_disc,
        confirm=True,
        withdraw=lambda b, h: withdrawn.append((b, h)),
        mode="on",
    )
    assert disc_pub is not None
    assert disc_pub.result is ReviewResult.JUDGED
    assert withdrawn == [(f"feat/{item_num}-sample", HEAD)]


def test_agent_and_publish_handle_missing_input_errors_and_plan_mode(
    roadmap_store: InMemoryRoadmapStore,
    tmp_path: Path,
) -> None:
    """`agent_phase` and `publish_phase` handle absent input, limit/provider failures, invalid
    phase JSON, mismatched PR state, missing status/item, and plan mode (#7426)."""
    item_num = roadmap_store.seed_issue("Sample", fields={ItemField.PRIORITY: "P2-Medium"})
    pull = roadmap_store.seed_pull(f"feat: deliver #{item_num}", head_ref=f"feat/{item_num}-sample")
    status = _open_status(item_num)

    # agent_phase returns None when work/input.json is absent
    empty = RunFolders(tmp_path / "empty").make()
    assert agent_phase(empty) is None

    # agent_phase limit_reached -> publish_phase FAILED
    class _RaisingJudge:
        def __init__(self, exc: Exception) -> None:
            self._exc = exc

        def judge(self, _case: ReviewCase, _reviewer: Reviewer) -> ReviewReply:
            raise self._exc

    sample_input = ReviewInput(
        repo=REPO,
        pull=pull,
        head=HEAD,
        item=item_num,
        kind=PullKind.DELIVERY.value,
        title=f"feat: deliver #{item_num}",
        issue="Body",
        plan="",
        diff="+pass\n",
        files=(CODE,),
    )
    base_state = ReviewState(
        repo=REPO,
        pull=pull,
        item=item_num,
        head=HEAD,
        kind=PullKind.DELIVERY.value,
        mode="on",
        rounds=0,
        files=(CODE,),
        status=status.model_dump(mode="json"),
    )

    f_lim = RunFolders(tmp_path / "limit").make()
    write_json(f_lim.state / CONST_ROADMAP_PHASE_STATE_FILE, base_state)
    write_json(f_lim.work / CONST_ROADMAP_PHASE_INPUT_FILE, sample_input)
    lim_agent = agent_phase(f_lim, judge=_RaisingJudge(RoadmapPullReviewLimitError("cap hit")))
    assert lim_agent is not None
    assert lim_agent.status == "limit_reached"
    lim_counts = json.loads((f_lim.out / "counts.json").read_text(encoding="utf-8"))
    assert (lim_counts["stop_reason"], lim_counts["limit"]) == ("limit_reached", "token_budget")
    lim_pub = publish_phase(roadmap_store, REPO, pull, folders=f_lim, confirm=False, mode="plan")
    assert lim_pub is not None
    assert lim_pub.result is ReviewResult.FAILED

    # agent_phase DevOpsCLIError -> publish_phase FAILED
    f_err = RunFolders(tmp_path / "err").make()
    write_json(f_err.state / CONST_ROADMAP_PHASE_STATE_FILE, base_state)
    write_json(f_err.work / CONST_ROADMAP_PHASE_INPUT_FILE, sample_input)
    err_agent = agent_phase(f_err, judge=_RaisingJudge(DevOpsCLIError("gateway 502")))
    assert err_agent is not None
    assert err_agent.status == "failed"
    err_pub = publish_phase(roadmap_store, REPO, pull, folders=f_err, confirm=False, mode="plan")
    assert err_pub is not None
    assert err_pub.result is ReviewResult.FAILED

    # plan mode (writes=False) returns JUDGED with Plan action and written=False
    f_plan = RunFolders(tmp_path / "plan").make()
    write_json(f_plan.state / CONST_ROADMAP_PHASE_STATE_FILE, base_state)
    write_json(
        f_plan.make_out() / REVIEW_VERDICT_FILE,
        ReviewVerdictFile(
            status="ok",
            replies=dict.fromkeys(
                Reviewer,
                ReviewReply(
                    verdict=ReplyVerdict.MERGEABLE,
                    reason="Looks good.",
                    evidence=[ReplyEvidence(path=CODE, line=1, note="Clean.")],
                ),
            ),
        ),
    )
    plan_pub = publish_phase(roadmap_store, REPO, pull, folders=f_plan, confirm=False, mode="plan")
    assert plan_pub is not None
    assert plan_pub.result is ReviewResult.JUDGED
    assert plan_pub.written is False
    assert plan_pub.action.startswith("Plan: ")

    # The reply of one reviewer alone gives no verdict (#5521)
    f_one = RunFolders(tmp_path / "one").make()
    write_json(f_one.state / CONST_ROADMAP_PHASE_STATE_FILE, base_state)
    alone = ReviewReply(verdict=ReplyVerdict.MERGEABLE, reason="Looks good.")
    write_json(
        f_one.make_out() / REVIEW_VERDICT_FILE, ReviewVerdictFile(replies={Reviewer.ISSUE: alone})
    )
    one_pub = publish_phase(roadmap_store, REPO, pull, folders=f_one, confirm=True, mode="on")
    assert one_pub is not None
    assert one_pub.result is ReviewResult.FAILED

    # Invalid state JSON raises PhaseOutputError
    f_bad_state = RunFolders(tmp_path / "bad-state").make()
    (f_bad_state.state / CONST_ROADMAP_PHASE_STATE_FILE).write_text("{bad", encoding="utf-8")
    with pytest.raises(PhaseOutputError, match="review state file"):
        publish_phase(roadmap_store, REPO, pull, folders=f_bad_state)

    # Invalid verdict JSON raises PhaseOutputError
    f_bad_verdict = RunFolders(tmp_path / "bad-verdict").make()
    write_json(f_bad_verdict.state / CONST_ROADMAP_PHASE_STATE_FILE, base_state)
    (f_bad_verdict.make_out() / REVIEW_VERDICT_FILE).write_text("{bad", encoding="utf-8")
    with pytest.raises(PhaseOutputError, match="review verdict file"):
        publish_phase(roadmap_store, REPO, pull, folders=f_bad_verdict)

    # Mismatched repo/pull raises PhaseOutputError
    f_mismatch = RunFolders(tmp_path / "mismatch").make()
    write_json(
        f_mismatch.state / CONST_ROADMAP_PHASE_STATE_FILE,
        ReviewState(repo=REPO, pull=pull + 99, mode="on"),
    )
    with pytest.raises(PhaseOutputError, match="another pull request"):
        publish_phase(roadmap_store, REPO, pull, folders=f_mismatch)

    # Missing status raises PhaseOutputError
    f_no_status = RunFolders(tmp_path / "no-status").make()
    write_json(
        f_no_status.state / CONST_ROADMAP_PHASE_STATE_FILE,
        ReviewState(repo=REPO, pull=pull, mode="on", status=None),
    )
    with pytest.raises(PhaseOutputError, match="no pull request status"):
        publish_phase(roadmap_store, REPO, pull, folders=f_no_status)

    # Missing item in store returns SKIPPED
    f_no_item = RunFolders(tmp_path / "no-item").make()
    write_json(
        f_no_item.state / CONST_ROADMAP_PHASE_STATE_FILE,
        ReviewState(
            repo=REPO,
            pull=pull,
            item=999999,
            head=HEAD,
            kind=PullKind.DELIVERY.value,
            mode="on",
            status=status.model_dump(mode="json"),
        ),
    )
    missing_report = publish_phase(roadmap_store, REPO, pull, folders=f_no_item)
    assert missing_report is not None
    assert missing_report.result is ReviewResult.SKIPPED


class _FailingJudge:
    """Fake judge whose call fails with `error`."""

    def __init__(self, error: DevOpsCLIError) -> None:
        self._error = error

    def judge(self, _case: ReviewCase, _reviewer: Reviewer) -> ReviewReply:
        raise self._error


def _prepared_folders(store: InMemoryRoadmapStore, root: Path) -> tuple[int, RunFolders]:
    """The run folders of one open delivery as `prepare` leaves them for a model verdict."""
    item_num = store.seed_issue("Sample", fields={ItemField.PRIORITY: "P2-Medium"})
    pull = store.seed_pull(f"feat: deliver #{item_num}", head_ref=f"feat/{item_num}-sample")
    folders = RunFolders(root).make()
    write_json(
        folders.state / CONST_ROADMAP_PHASE_STATE_FILE,
        ReviewState(
            repo=REPO,
            pull=pull,
            item=item_num,
            head=HEAD,
            kind=PullKind.DELIVERY.value,
            mode="on",
            files=(CODE,),
            status=_open_status(item_num).model_dump(mode="json"),
        ),
    )
    write_json(
        folders.work / CONST_ROADMAP_PHASE_INPUT_FILE,
        ReviewInput(
            repo=REPO,
            pull=pull,
            head=HEAD,
            item=item_num,
            kind=PullKind.DELIVERY.value,
            title=f"feat: deliver #{item_num}",
            issue="Body",
            plan="",
            diff="+pass\n",
            files=(CODE,),
        ),
    )
    return pull, folders


def _published_result_lines(
    store: InMemoryRoadmapStore,
    pull: int,
    folders: RunFolders,
    caplog: pytest.LogCaptureFixture,
) -> list[str]:
    """The result lines of the job `review` that `publish` logs for `folders`."""
    with caplog.at_level(logging.INFO, logger="devops_cli.roadmap.job_result"):
        report = publish_phase(store, REPO, pull, folders=folders, confirm=True, mode="on")
    assert report is not None
    assert report.result is ReviewResult.FAILED
    return [text for text in caplog.messages if "job=review" in text]


@pytest.mark.parametrize(
    ("error", "written"),
    [
        pytest.param(
            OutputTokenLimitError("structured reply reached the output token limit"),
            "class=output_cap infra=false",
            id="cut reply",
        ),
        pytest.param(
            AIKeySpendLimitError("the key reached its spend limit"),
            "class=spend_limit infra=true",
            id="spent key",
        ),
        pytest.param(
            AIClientError("HTTP 502 Bad Gateway"), "class=provider infra=true", id="provider"
        ),
    ],
)
def test_publish_writes_the_class_that_the_agent_phase_found(
    roadmap_store: InMemoryRoadmapStore,
    caplog: pytest.LogCaptureFixture,
    tmp_path: Path,
    error: DevOpsCLIError,
    written: str,
) -> None:
    """A review that the output token limit cut is no cut of the infrastructure (#11387)."""
    pull, folders = _prepared_folders(roadmap_store, tmp_path)
    agent_phase(folders, judge=_FailingJudge(error))

    lines = _published_result_lines(roadmap_store, pull, folders, caplog)

    assert [written in line for line in lines] == [True], lines


def test_publish_writes_provider_for_a_verdict_file_with_no_class(
    roadmap_store: InMemoryRoadmapStore, caplog: pytest.LogCaptureFixture, tmp_path: Path
) -> None:
    """The class of a verdict file that names none is `provider` (#11387)."""
    pull, folders = _prepared_folders(roadmap_store, tmp_path)
    write_json(
        folders.make_out() / REVIEW_VERDICT_FILE,
        ReviewVerdictFile(status="failed", error="The model call failed: HTTP 502"),
    )

    lines = _published_result_lines(roadmap_store, pull, folders, caplog)

    assert ["class=provider infra=true" in line for line in lines] == [True], lines


def test_review_cli_phase_dispatch_and_error_exits(
    cli: Cli,
    github_api: GitHubApiFake,
    roadmap_store: InMemoryRoadmapStore,
    monkeypatch: pytest.MonkeyPatch,
    runner_env: None,
    tmp_path: Path,
) -> None:
    """`devops roadmap step review --phase` enforces `--work`, dispatches `prepare`/`agent`/
    `publish`, and exits on `DevOpsCLIError` (#7426)."""
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric import rsa
    from fakeredis import FakeServer

    from devops_cli.commands.roadmap_step_review import _run_in_scope
    from devops_cli.roadmap.shared_state import SENTINEL_KEY
    from devops_cli.valkey.cache import ValkeyCacheTier, install_roadmap_state_tier
    from tests.support.fakes.valkey import valkey_client_on

    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    app_pem = key.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8,
        serialization.NoEncryption(),
    ).decode()
    valkey_client = valkey_client_on(FakeServer())
    valkey_client.set(SENTINEL_KEY, "1")
    install_roadmap_state_tier(ValkeyCacheTier(valkey_client))

    owner = REPO.partition("/")[0]
    monkeypatch.setenv("DEVOPS_CLI_SERVICE_GITHUB_APP_APP_ID", "1001")
    monkeypatch.setenv("DEVOPS_CLI_SERVICE_GITHUB_APP_INSTALLATION_IDS", json.dumps({owner: 42}))
    monkeypatch.setenv("DEVOPS_CLI_SERVICE_GITHUB_APP_SLUG", "devops-roadmap")
    monkeypatch.setenv("DEVOPS_CLI_SERVICE_GITHUB_APP_PRIVATE_KEY", app_pem)
    reset_settings_cache()
    github_api.route(
        "POST",
        "/app/installations/42/access_tokens",
        github_json({"token": "ghs_test", "expires_at": "2099-01-01T00:00:00Z"}, status=201),
    )

    # Missing --work exits 1
    no_work = cli("roadmap", "step", "review", "--repo", REPO, "--pull", "12", "--phase", "prepare")
    assert no_work.exit_code == 1

    # Direct _run_in_scope guard without work raises ValidationError
    with pytest.raises(ValidationError, match="--work"):
        _run_in_scope(REPO, 12, HEAD, None, False, RunPhase.PREPARE, None)

    # --phase prepare with mode=off succeeds and prints SKIPPED JSON
    monkeypatch.setenv("DEVOPS_CLI_ROADMAP_REVIEW_MODE", "off")
    reset_settings_cache()
    work_dir = tmp_path / "cli-run"
    prep_res = cli(
        "roadmap",
        "step",
        "review",
        "--repo",
        REPO,
        "--pull",
        "12",
        "--phase",
        "prepare",
        "--work",
        str(work_dir),
    )
    assert prep_res.exit_code == 0
    assert json.loads(prep_res.stdout.strip())["result"] == ReviewResult.SKIPPED.value

    # --phase agent with no App key and no input.json succeeds with empty stdout
    monkeypatch.delenv("DEVOPS_CLI_SERVICE_GITHUB_APP_PRIVATE_KEY", raising=False)
    reset_settings_cache()
    agent_res = cli(
        "roadmap",
        "step",
        "review",
        "--repo",
        REPO,
        "--pull",
        "12",
        "--phase",
        "agent",
        "--work",
        str(work_dir),
    )
    assert agent_res.exit_code == 0

    # --phase publish with ended=True state succeeds
    monkeypatch.setenv("DEVOPS_CLI_SERVICE_GITHUB_APP_PRIVATE_KEY", app_pem)
    reset_settings_cache()
    pub_res = cli(
        "roadmap",
        "step",
        "review",
        "--repo",
        REPO,
        "--pull",
        "12",
        "--phase",
        "publish",
        "--work",
        str(work_dir),
        "--confirm",
    )
    assert pub_res.exit_code == 0

    # DevOpsCLIError (GitHub 500) exits 1
    from devops_cli.core.process import github_identity
    from devops_cli.github.rate_limiter import identity_rate_limiter

    identity_rate_limiter(github_identity().key).update_quota(
        "core", remaining=5000, limit=5000, reset_epoch=time.time() + 600.0
    )
    monkeypatch.setenv("DEVOPS_CLI_ROADMAP_REVIEW_MODE", "on")
    reset_settings_cache()
    github_api.route(
        "GET",
        f"/repos/{REPO}/pulls/12",
        github_json({"message": "internal error"}, status=500),
    )
    err_res = cli(
        "roadmap",
        "step",
        "review",
        "--repo",
        REPO,
        "--pull",
        "12",
        "--phase",
        "prepare",
        "--work",
        str(tmp_path / "err-run"),
    )
    assert err_res.exit_code == 1
