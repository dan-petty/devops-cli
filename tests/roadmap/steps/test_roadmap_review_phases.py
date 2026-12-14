"""Tests for the phased review step (`prepare`, `agent`, `publish`) (#7426)."""

from __future__ import annotations

import json
import os
import time
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import pytest

from devops_cli.ai.mcp.generator import resolve_click_command
from devops_cli.config.constants import (
    CONST_ROADMAP_PHASE_INPUT_FILE,
    CONST_ROADMAP_PHASE_STATE_FILE,
)
from devops_cli.config.settings import reset_settings_cache
from devops_cli.github.client import PullStatus
from devops_cli.github.rate_limiter import get_github_rate_limiter
from devops_cli.lang import MESSAGES
from devops_cli.roadmap.phases.files import RunFolders, write_json
from devops_cli.roadmap.phases.names import RunPhase
from devops_cli.roadmap.pr_verdict import PullKind, Verdict
from devops_cli.roadmap.steps.review import Judgement, ReviewResult
from devops_cli.roadmap.steps.review_facts import (
    ReplyEvidence,
    ReplyVerdict,
    ReviewCase,
    ReviewReply,
)
from devops_cli.roadmap.steps.review_phases import (
    REVIEW_VERDICT_FILE,
    ReviewJudgementData,
    ReviewState,
    agent_phase,
    prepare_phase,
    publish_phase,
)
from devops_cli.roadmap.stores.store import ItemField, StageRecordKey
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
        self.saw_app_key: list[bool] = []

    def judge(self, case: ReviewCase) -> ReviewReply:
        self.cases.append(case)
        self.saw_app_key.append("DEVOPS_CLI_SERVICE_GITHUB_APP_PRIVATE_KEY" in os.environ)
        return self._reply


def _seed_open_delivery(
    store: InMemoryRoadmapStore,
    github_api: GitHubApiFake,
    *,
    head: str = HEAD,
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
    pull = store.seed_pull(f"feat: deliver #{item_num}", head_ref=branch_name, draft=True)
    pr_payload = {
        "number": pull,
        "state": "open",
        "draft": True,
        "merged": False,
        "title": f"feat: deliver #{item_num}",
        "body": f"Closes #{item_num}",
        "mergeable": True,
        "mergeable_state": "clean",
        "head": {"ref": branch_name, "sha": head},
        "base": {"ref": "main"},
        "user": {"login": "devops-cli[bot]"},
        "labels": [],
    }
    github_api.route("GET", f"/repos/{REPO}/pulls/{pull}", github_json(pr_payload))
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
    _item_num, pull = _seed_open_delivery(roadmap_store, github_api)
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
    payload = json.loads(report.to_json())
    assert payload["job"] == "review"
    assert payload["pull"] == pull
    assert payload["head"] == HEAD


def test_agent_phase_runs_judge_with_no_app_key_and_writes_verdict(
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
    assert len(judge.cases) == 1
    assert judge.saw_app_key == [False]
    saved = json.loads(verdict_file.read_text(encoding="utf-8"))
    assert saved["status"] == "ok"
    assert saved["reply"]["verdict"] == "mergeable"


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


def test_publish_phase_writes_label_review_and_pushes_discard_branch(
    github_api: GitHubApiFake,
    roadmap_store: InMemoryRoadmapStore,
    tmp_path: Path,
) -> None:
    """Scenario: Publish posts the verdict and the branch."""
    item_num, pull = _seed_open_delivery(roadmap_store, github_api)
    branch_name = f"feat/{item_num}-sample"
    # Route write endpoints for publish.
    github_api.route("GET", f"/repos/{REPO}/pulls/{pull}/reviews?per_page=100", github_json([]))
    github_api.route(
        "POST", f"/repos/{REPO}/pulls/{pull}/reviews", github_json({"id": 101}, status=201)
    )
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

    folders = RunFolders(tmp_path).make()
    status = PullStatus(
        state="open",
        draft=True,
        merged=False,
        head_sha=HEAD,
        head_ref=branch_name,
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

    pushed_discards: list[tuple[str, str]] = []

    def fake_withdraw(branch: str, lease: str) -> None:
        pushed_discards.append((branch, lease))

    report = publish_phase(
        roadmap_store,
        REPO,
        pull,
        folders=folders,
        confirm=True,
        withdraw=fake_withdraw,
        mode="on",
    )

    assert report is not None
    assert report.result is ReviewResult.JUDGED
    assert report.verdict is Verdict.DISCARD_IMPLEMENTATION
    assert report.written is True
    assert pushed_discards == [(branch_name, HEAD)]
    assert pull in roadmap_store.labelled_pulls("verdict/discard-implementation")
    sent_methods = [(req.method, req.url.path) for req in github_api.sent]
    assert ("POST", f"/repos/{REPO}/pulls/{pull}/reviews") in sent_methods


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
    assert StageRecordKey.PR not in (
        roadmap_store.item(item_num).job_record if roadmap_store.item(item_num) else {}
    )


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
