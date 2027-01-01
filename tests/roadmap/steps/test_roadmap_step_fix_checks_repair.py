"""The repair of the step `fix-checks` in a runner Job (#5971, #8040): the checkout of the head
branch, the rebase, and the push of the patch of the agent.

Git runs for real on a clone with an `origin`. GitHub's REST API and `gh` are faked at their edges,
and the agent is a function that commits in the checkout.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path
from typing import Any
from urllib.parse import quote

import pytest

from devops_cli.ai.spend.ledger import track_request_spend
from devops_cli.config.constants import CONST_ROADMAP_FIX_CHECKS_RUNS_DIR
from devops_cli.config.settings import load_settings
from devops_cli.core.repo import resolve_data_path
from devops_cli.exceptions import RoadmapImplementError
from devops_cli.github.client import PullStatus
from devops_cli.github.session import get_github_session
from devops_cli.roadmap.failure import FailureClass
from devops_cli.roadmap.phases.agent import AgentReport, AgentRequest, ToolStats
from devops_cli.roadmap.phases.conflict_blocks import ConflictResolution, ResolvedBlock
from devops_cli.roadmap.phases.files import RunFolders
from devops_cli.roadmap.steps import fix_checks_phases
from devops_cli.roadmap.steps.fix_checks import FixChecksReport, Repair
from devops_cli.roadmap.steps.fix_checks_phases import (
    agent_phase,
    job_repair,
    open_checkout,
    prepare_phase,
    publish_phase,
)
from devops_cli.roadmap.stores.store import FixChecksRecordKey, FixChecksResult, ImplementRecordKey
from tests.support.fakes.github import GitHubApiFake, github_json
from tests.support.fakes.model import ModelFake
from tests.support.fakes.process import ProcessAnswer, ProcessFake
from tests.support.fakes.roadmap_store import InMemoryRoadmapStore
from tests.support.git_calls import git_for_real
from tests.support.roadmap_implement import (
    BRANCH,
    CHECK_LINK,
    FAIL,
    PULL,
    push_staged_branch,
    seed_staged,
)
from tests.support.roadmap_stage import STAGE_NAME, STAGE_REPO, StageRepo, advance_origin, run_git
from tests.support.run_folders import read_only_run

pytestmark = [pytest.mark.usefixtures("keyring_store"), pytest.mark.live("git")]

SOURCE = "src/devops_cli/shout.py"
LOG = f"{SOURCE}:1: error: Incompatible return value type\n"

Draft = tuple[StageRepo, InMemoryRoadmapStore, str]


@pytest.fixture(autouse=True)
def _canonical_origin(stage_repo: StageRepo, monkeypatch: pytest.MonkeyPatch) -> None:
    """The local `origin` of the test world stands for the repository on GitHub, whose URL is the
    only origin that `prepare` and `publish` take (#6601)."""
    monkeypatch.setattr(fix_checks_phases, "CONST_GITHUB_CLONE_URL", str(stage_repo.origin))


def _status(head: str) -> dict[str, object]:
    """Pull request 5 as GitHub gives it, a bot draft on the staged branch at `head`."""
    return {
        "state": "open",
        "draft": True,
        "head": {"ref": BRANCH, "sha": head},
        "base": {"ref": "main"},
        "user": {"login": STAGE_NAME},
        "labels": [],
    }


def _route_bot(api: GitHubApiFake) -> None:
    """The reads of the bot identity, the author of the commit that `publish` writes (#6601)."""
    api.route("GET", "/user", github_json({"login": STAGE_NAME}))
    api.route("GET", f"/users/{quote(STAGE_NAME, safe='')}", github_json({"id": 1}))


@pytest.fixture
def draft(
    stage_repo: StageRepo, app_slug: None, github_api_and_gh: tuple[GitHubApiFake, ProcessFake]
) -> Draft:
    """Pull request 5 of item 1: a bot draft on the staged branch whose `Static Analysis` check
    failed on its head."""
    push_staged_branch(stage_repo, files={SOURCE: "def shout(text):\n"})
    head = stage_repo.origin_git("rev-parse", BRANCH)
    api, programs = github_api_and_gh
    programs.answer("git", ProcessAnswer(side_effect=git_for_real))
    programs.answer(lambda call: call.argv[1:3] == ("run", "view"), ProcessAnswer(stdout=LOG))
    api.route("GET", f"/repos/{STAGE_REPO}/pulls/{PULL}", github_json(_status(head)))
    api.route("GET", f"/repos/{STAGE_REPO}/contents/openspec/changes?ref=main", github_json([]))
    api.route(
        "POST", f"/repos/{STAGE_REPO}/issues/{PULL}/comments", github_json({"id": 1}, status=201)
    )
    _route_bot(api)
    failed = {**FAIL, "name": "Static Analysis", "html_url": CHECK_LINK}
    api.route(
        "GET",
        f"/repos/{STAGE_REPO}/commits/{head}/check-runs?per_page=100",
        github_json({"total_count": 1, "check_runs": [failed]}),
    )
    store = InMemoryRoadmapStore(repo=STAGE_REPO)
    number = seed_staged(store)
    held = store.item(number)
    assert held is not None
    store.set_marks(held, {ImplementRecordKey.PR: str(PULL)})
    return stage_repo, store, head


def _commit_fix(checkout: Path) -> None:
    (checkout / SOURCE).write_text("def shout(text):\n    return text.upper()\n", encoding="utf-8")
    run_git(checkout, "add", "-A")
    run_git(
        checkout,
        "-c",
        f"user.name={STAGE_NAME}",
        "-c",
        "user.email=bot@example.com",
        "commit",
        "-q",
        "-m",
        "fix: return the text",
    )


def _repair(seen: list[AgentRequest], work: Callable[[Path], None] | None = _commit_fix) -> Repair:
    """The repair of a runner Job whose agent runs `work` in the checkout. With no `work`, the
    agent adds no commit."""

    def agent(request: AgentRequest) -> AgentReport:
        seen.append(request)
        if work is None:
            return AgentReport()
        work(request.checkout)
        return AgentReport(added=True)

    return replace(job_repair(STAGE_REPO), agent=agent)


def _run_phases(store: InMemoryRoadmapStore, repair: Repair) -> FixChecksReport:
    """Run `prepare_phase`, `agent_phase`, and `publish_phase` on a temporary run folder (#8540)."""
    import tempfile

    client = get_github_session().client
    with tempfile.TemporaryDirectory(prefix="devops-fix-checks-test-") as root:
        folders = RunFolders(Path(root))
        prepared = prepare_phase(
            store,
            client,
            STAGE_REPO,
            PULL,
            head=None,
            check=None,
            repair=repair,
            folders=folders,
        )
        if prepared is not None:
            return prepared
        agent_phase(folders, repair, install_hooks=False)
        published = publish_phase(
            store, client, folders, repair, repo=STAGE_REPO, pull=PULL, head=None, check=None
        )
        assert published is not None
        return published


def _run(store: InMemoryRoadmapStore, repair: Repair) -> tuple[FixChecksResult, str]:
    report = _run_phases(store, repair)
    return report.result, report.reason


def _held(store: InMemoryRoadmapStore) -> str | None:
    item = store.item(1)
    assert item is not None
    return item.job_record.get(FixChecksRecordKey.RESULT)


def test_a_fix_of_the_agent_is_one_commit_of_the_bot_on_the_judged_head(draft: Draft) -> None:
    repo, store, head = draft
    seen: list[AgentRequest] = []

    result, _ = _run(store, _repair(seen))

    new_head = repo.origin_git("rev-parse", BRANCH)
    assert (result, _held(store)) == (FixChecksResult.REPAIRED, "repaired")
    assert repo.origin_git("rev-parse", f"{new_head}~1") == head
    assert repo.origin_git("log", "-1", "--format=%an %s", new_head) == (
        f"{STAGE_NAME} fix: return the text"
    )
    assert LOG.strip() in seen[0].task


def test_a_branch_behind_main_is_rebased_and_pushed_as_one_commit_on_main(
    draft: Draft, tmp_path: Path
) -> None:
    """Main moved after the branch point (#6639, #11065): the real branch commits are rebased onto
    the tip of main with the work of the branch and the fix preserved."""
    repo, store, _head = draft
    advance_origin(repo, tmp_path, {"NEWS.md": "main moved\n"})
    main = repo.origin_git("rev-parse", "main")

    result, _ = _run(store, _repair([]))

    new_head = repo.origin_git("rev-parse", BRANCH)
    assert result is FixChecksResult.REPAIRED
    assert (
        repo.origin_git("merge-base", main, new_head),
        repo.origin_git("show", f"{new_head}:NEWS.md"),
        "upper" in repo.origin_git("show", f"{new_head}:{SOURCE}"),
    ) == (main, "main moved", True)


def test_a_branch_behind_main_with_no_fix_is_pushed_rebased(draft: Draft, tmp_path: Path) -> None:
    repo, store, _head = draft
    advance_origin(repo, tmp_path, {"NEWS.md": "main moved\n"})
    main = repo.origin_git("rev-parse", "main")

    result, _ = _run(store, _repair([], work=None))

    assert (result, _held(store)) == (FixChecksResult.REBASED, "rebased")
    assert repo.origin_git("rev-parse", f"{BRANCH}~1") == main


def test_a_rebase_conflict_stops_the_round_with_no_agent_and_no_push(
    draft: Draft, tmp_path: Path
) -> None:
    repo, store, head = draft
    advance_origin(repo, tmp_path, {SOURCE: "def shout(text):\n    return 1\n"})
    seen: list[AgentRequest] = []

    result, reason = _run(store, _repair(seen))

    assert result is FixChecksResult.STOPPED
    assert SOURCE in reason
    assert (seen, repo.origin_git("rev-parse", BRANCH)) == ([], head)


def test_a_push_whose_lease_moved_keeps_the_other_writer(
    draft: Draft,
    github_api_and_gh: tuple[GitHubApiFake, ProcessFake],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Another writer moves the head branch between the bounded fetch+rebase and push. The
    unpinned `--force-with-lease` refuses the push with `HeadMovedError`, keeping the other
    writer's commit and recording nothing (#5983, #11065)."""
    from devops_cli.roadmap.phases import publish as phases_publish
    from devops_cli.roadmap.steps import fix_checks_phases

    repo, store, head = draft
    api, _ = github_api_and_gh
    moved: list[str] = []
    real_publish = phases_publish.publish_branch

    def publish_with_race(
        target: Any, clone_path: Path, *, default_branch: str, before_push: Any
    ) -> Any:
        def race(tree: Any) -> None:
            before_push(tree)
            sha_tree = repo.git("rev-parse", f"{head}^{{tree}}")
            moved.append(
                repo.git("commit-tree", sha_tree, "-p", head, "-m", "work of another writer")
            )
            repo.git("push", "-q", "origin", f"{moved[0]}:refs/heads/{BRANCH}")

        return real_publish(target, clone_path, default_branch=default_branch, before_push=race)

    judged = github_json(_status(head))
    api.route("GET", f"/repos/{STAGE_REPO}/pulls/{PULL}", judged)
    monkeypatch.setattr(fix_checks_phases, "publish_branch", publish_with_race)

    result, _ = _run(store, _repair([]))

    assert (result, _held(store)) == (FixChecksResult.SKIPPED, None)
    assert repo.origin_git("rev-parse", BRANCH) == moved[0]


@pytest.mark.parametrize("phases", ["all", "separate"])
def test_an_agent_that_rewrites_the_origin_of_the_clone_changes_no_push(
    draft: Draft,
    github_api_and_gh: tuple[GitHubApiFake, ProcessFake],
    tmp_path: Path,
    phases: str,
) -> None:
    """`publish` fetches from and pushes to the repository on GitHub, and reads no origin of the
    clone, so git sends the token to no other repository (#6601, #6655)."""
    repo, store, head = draft
    other = tmp_path / "other.git"
    run_git(tmp_path, "clone", "-q", "--bare", str(repo.origin), str(other))

    def new_origin(checkout: Path) -> None:
        _commit_fix(checkout)
        run_git(checkout, "config", "remote.origin.url", str(other))

    repair = _repair([], work=new_origin)
    if phases == "all":
        result, _ = _run(store, repair)
    else:
        folders = RunFolders(tmp_path / "run")
        client = get_github_session().client
        prepare_phase(
            store, client, STAGE_REPO, PULL, head=head, check=None, repair=repair, folders=folders
        )
        agent_phase(folders, repair, install_hooks=False)
        # The container `publish` mounts the run folder read-only (#3700), and its new
        # repository goes to its own temporary folder (#6743).
        runs = resolve_data_path(load_settings().data.dir) / CONST_ROADMAP_FIX_CHECKS_RUNS_DIR
        with read_only_run(folders, runs):
            report = publish_phase(store, client, folders, repair, repo=STAGE_REPO, pull=PULL)
        assert report is not None
        result = report.result

    _, programs = github_api_and_gh
    assert (result, repo.origin_git("rev-parse", f"{BRANCH}~1")) == (FixChecksResult.REPAIRED, head)
    assert run_git(other, "rev-parse", BRANCH) == head
    assert not any(str(other) in arg for call in programs.calls for arg in call.argv)


@pytest.mark.parametrize(
    ("ref", "sha"),
    [("fix/1-another-branch", ""), (BRANCH, "0" * 40)],
    ids=["missing-head-branch", "sha"],
)
def test_the_checkout_refuses_a_missing_head_branch_or_another_head(
    draft: Draft, tmp_path: Path, ref: str, sha: str
) -> None:
    """The checkout opens only at the judged head of the head branch of the pull request (#5983,
    #6655)."""
    _repo, _store, head = draft
    status = PullStatus(state="open", head_ref=ref, head_sha=sha or head)

    with pytest.raises(RoadmapImplementError, match="not at the judged head"):
        open_checkout(STAGE_REPO, status, 1, tmp_path / "work")


def test_prepare_runs_git_and_gh_only_and_leaves_no_credential_in_the_run_folder(
    draft: Draft,
    github_api_and_gh: tuple[GitHubApiFake, ProcessFake],
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    """`prepare` holds the App key and runs no program of the branch. Its clone holds no
    credential, so the agent phase gets none (#3702)."""
    token = "ghs_" + "a" * 36
    monkeypatch.setenv("GH_TOKEN", token)
    _repo, store, head = draft
    _, programs = github_api_and_gh
    folders = RunFolders(tmp_path / "run")

    prepare_phase(
        store,
        get_github_session().client,
        STAGE_REPO,
        PULL,
        head=head,
        check=None,
        repair=job_repair(STAGE_REPO),
        folders=folders,
    )

    children = {(Path(call.argv[0]).name, call.argv[1]) for call in programs.calls}
    assert {name for name, _ in children} == {"git", "gh"}
    assert {verb for name, verb in children if name == "gh"} == {"run"}
    inputs = json.loads((folders.work / "input.json").read_text(encoding="utf-8"))
    roots = (folders.work, Path(inputs["checkout"]))
    held = [path for root in roots for path in root.rglob("*") if path.is_file()]
    assert any(path.name == "config" and ".git" in path.parts for path in held)
    text = "\n".join(path.read_text(encoding="utf-8", errors="replace") for path in held)
    assert (token in text, "extraheader" in text, "credential" in text) == (False, False, False)


def test_a_moved_remote_head_at_checkout_skips_with_exit_zero(
    draft: Draft,
    github_api_and_gh: tuple[GitHubApiFake, ProcessFake],
    tmp_path: Path,
) -> None:
    """When another commit reaches `origin` on the head branch after GitHub returned `status`,
    the repair step returns `skipped` (`Head has moved`), runs no agent, and exits 0 (#6359)."""
    from devops_cli.commands.roadmap_step_fix_checks import fix_checks_cmd

    repo, store, head = draft
    api, _ = github_api_and_gh
    tree = repo.git("rev-parse", f"{head}^{{tree}}")
    moved = repo.git("commit-tree", tree, "-p", head, "-m", "work of another writer")
    repo.git("push", "-q", "origin", f"{moved}:refs/heads/{BRANCH}")
    seen: list[AgentRequest] = []

    report = _run_phases(store, _repair(seen))

    assert (report.result, report.reason, report.head) == (
        FixChecksResult.SKIPPED,
        "Head has moved",
        head,
    )
    assert (seen, repo.origin_git("rev-parse", BRANCH)) == ([], moved)

    folders = RunFolders(tmp_path / "run")
    client = get_github_session().client
    prepared = prepare_phase(
        store,
        client,
        STAGE_REPO,
        PULL,
        head=head,
        check=None,
        repair=job_repair(STAGE_REPO),
        folders=folders,
    )
    assert prepared is not None
    assert (prepared.result, prepared.reason) == (FixChecksResult.SKIPPED, "Head has moved")
    state = json.loads((folders.state / "state.json").read_text(encoding="utf-8"))
    assert state["ended"] is True
    api.route("GET", f"/repos/{STAGE_REPO}/pulls/{PULL}", github_json(_status(moved)))
    assert (
        publish_phase(
            store, client, folders, job_repair(STAGE_REPO), repo=STAGE_REPO, pull=PULL, head=head
        )
        is None
    )
    assert callable(fix_checks_cmd)


def test_prepare_forwards_trusted_item_comments_to_the_agent_task(draft: Draft) -> None:
    """Trusted comments on the item (such as an earlier failure reason) reach the fix-checks
    agent task in `# Comments on the item` across `prepare` and `agent` (#6189, #8040)."""
    _repo, store, _head = draft
    store.seed_comment(1, "Earlier attempt stopped on ruff E501 in shout.py")
    seen: list[AgentRequest] = []

    result, _ = _run(store, _repair(seen))

    assert result is FixChecksResult.REPAIRED
    assert "# Comments on the item" in seen[0].task
    assert "Earlier attempt stopped on ruff E501 in shout.py" in seen[0].task


def test_a_source_conflict_is_settled_by_the_conflict_model_and_pushed(
    draft: Draft, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A source-file conflict in fix-checks goes through the shared model step and pushes (#6640)."""
    monkeypatch.delenv("GIT_EDITOR", raising=False)
    repo, store, _head = draft
    advance_origin(repo, tmp_path, {SOURCE: "def shout(text):\n    return text.strip()\n"})
    fake = ModelFake()
    fake.answer(
        ConflictResolution(
            resolved=True,
            blocks=(
                ResolvedBlock(
                    path=SOURCE, block=1, take="text", text="    return text.strip().upper()\n"
                ),
            ),
        )
    )
    repair = replace(_repair([]), conflict_model=lambda _item: (fake, 32768))

    report = _run_phases(store, repair)

    assert report.result is FixChecksResult.REPAIRED
    assert len(fake.sent) == 1
    assert "def shout(text):" in fake.sent[0].prompt
    assert (
        repo.origin_git("show", BRANCH + ":" + SOURCE)
        == "def shout(text):\n    return text.upper()"
    )


def test_a_source_conflict_left_unsettled_stops_with_class_conflict(
    draft: Draft, tmp_path: Path
) -> None:
    """An unsettled model conflict stops fix-checks with class `conflict` and pushes nothing."""
    repo, store, head = draft
    advance_origin(repo, tmp_path, {SOURCE: "def shout(text):\n    return 1\n"})
    fake = ModelFake()
    fake.answer(ConflictResolution(resolved=False, reason="cannot merge"))
    repair = replace(_repair([]), conflict_model=lambda _item: (fake, 32768))

    report = _run_phases(store, repair)

    assert report.result is FixChecksResult.STOPPED
    assert report.failure is FailureClass.CONFLICT
    assert repo.origin_git("rev-parse", BRANCH) == head


def test_fix_checks_writes_data_gitignore_in_clone_scratch(draft: Draft) -> None:
    """`open_checkout` writes `.data/.gitignore` before creating `.data/agent/scratch` (#8966)."""
    _repo, store, _head = draft
    seen: list[str] = []

    def check_scratch(checkout: Path) -> None:
        seen.append((checkout / ".data" / ".gitignore").read_text(encoding="utf-8"))
        _commit_fix(checkout)

    result, _ = _run(store, _repair([], work=check_scratch))

    assert result is FixChecksResult.REPAIRED
    assert seen == ["# Automatically created by devops-cli.\n*\n"]


def test_prepare_phase_writes_ends_from_step_time_limit_seconds(
    draft: Draft, tmp_path: Path
) -> None:
    """`prepare_round` writes `ends` into `work/input.json` as its start plus
    `roadmap.implement.step_time_limit_seconds` (#8522)."""
    from datetime import UTC, datetime, timedelta

    import time_machine

    from devops_cli.config.constants import CONST_ROADMAP_PHASE_INPUT_FILE
    from devops_cli.roadmap.steps.fix_checks_phases import AgentInput

    _repo, store, head = draft
    folders = RunFolders(tmp_path / "run")
    frozen = datetime(2026, 12, 14, 12, 0, 0, tzinfo=UTC)

    with time_machine.travel(frozen, tick=False):
        result = prepare_phase(
            store,
            get_github_session().client,
            STAGE_REPO,
            PULL,
            head=head,
            check="Static Analysis",
            repair=_repair([]),
            folders=folders,
        )

    assert result is None
    inputs = AgentInput.model_validate_json(
        (folders.work / CONST_ROADMAP_PHASE_INPUT_FILE).read_text(encoding="utf-8")
    )
    expected = frozen + timedelta(seconds=load_settings().roadmap.implement.step_time_limit_seconds)
    assert inputs.ends == expected


@pytest.mark.parametrize(
    ("report", "stop_reason", "limit"),
    [
        (AgentReport(added=True, tools=ToolStats(calls=3)), "repaired", ""),
        (
            AgentReport(
                reason="The request limit is used up.",
                failure=FailureClass.LIMIT_REACHED,
                limit="max_requests",
                tools=ToolStats(calls=3),
            ),
            "limit_reached",
            "max_requests",
        ),
    ],
)
def test_publish_writes_the_counts_of_the_run_as_the_termination_message(
    draft: Draft, tmp_path: Path, report: AgentReport, stop_reason: str, limit: str
) -> None:
    """The last container of the Job gives the Service the counts of the run (#4589)."""
    _, store, _ = draft

    def agent(request: AgentRequest) -> AgentReport:
        track_request_spend(
            provider="gateway",
            server="default",
            model="example-model",
            prompt_tokens=100,
            completion_tokens=20,
            request_count=2,
        )
        if report.added:
            _commit_fix(request.checkout)
        return report

    repair = replace(job_repair(STAGE_REPO), agent=agent)
    message = tmp_path / "termination-log"
    message.touch()
    folders = RunFolders(tmp_path / "run", termination_message=message)
    client = get_github_session().client

    prepare_phase(
        store, client, STAGE_REPO, PULL, head=None, check=None, repair=repair, folders=folders
    )
    agent_phase(folders, repair, install_hooks=False)
    publish_phase(store, client, folders, repair, repo=STAGE_REPO, pull=PULL, head=None, check=None)

    assert json.loads(message.read_text(encoding="utf-8")) == {
        "requests": 2,
        "input_tokens": 100,
        "output_tokens": 20,
        "tool_calls": 3,
        "stop_reason": stop_reason,
        "limit": limit,
    }


def test_the_task_of_a_plan_draft_implements_nothing(tmp_path: Path) -> None:
    from devops_cli.lang import MESSAGES
    from devops_cli.roadmap.implement.implement_pull import DraftKind
    from devops_cli.roadmap.steps.fix_checks_phases import AgentInput, _task

    inputs = AgentInput(
        repo=STAGE_REPO,
        checkout=str(tmp_path),
        base="0" * 40,
        item=1,
        check="roadmap review",
        log="",
        comments="review text",
        kind=DraftKind.STAGE_PLAN,
    )
    task = _task(inputs, "main")
    assert (
        "holds only a plan" in task,
        "implements nothing" in task,
        "ticks no task" in task,
        "archives nothing" in task,
        task.endswith("review text"),
    ) == (True, True, True, True, True)

    delivery = inputs.model_copy(update={"kind": DraftKind.IMPLEMENT})
    expected = MESSAGES.roadmap.agent_task_review.format(
        check="roadmap review", number=1, repo=STAGE_REPO, default="main", log=""
    )
    assert _task(delivery, "main") == f"{expected}\n\nreview text"


def test_prepare_records_the_kind_of_a_plan_draft(draft: Draft, tmp_path: Path) -> None:
    from devops_cli.roadmap.implement.implement_pull import DraftKind
    from devops_cli.roadmap.steps.fix_checks_phases import AgentInput

    _repo, store, head = draft
    item = store.item(1)
    assert item is not None
    store.set_marks(item, {ImplementRecordKey.PR: None})
    folders = RunFolders(tmp_path / "run")
    prepare_phase(
        store,
        get_github_session().client,
        STAGE_REPO,
        PULL,
        head=head,
        check=None,
        repair=_repair([]),
        folders=folders,
    )
    inputs = AgentInput.model_validate_json(
        (folders.work / "input.json").read_text(encoding="utf-8")
    )
    assert inputs.kind is DraftKind.STAGE_PLAN


def test_a_plan_draft_round_refuses_a_change_outside_the_plan(draft: Draft) -> None:
    repo, store, head = draft
    item = store.item(1)
    assert item is not None
    store.set_marks(item, {ImplementRecordKey.PR: None})

    report = _run_phases(store, _repair([]))

    assert report.result is FixChecksResult.STOPPED
    assert SOURCE in report.reason
    assert repo.origin_git("rev-parse", BRANCH) == head


def test_a_plan_draft_round_removes_a_file_outside_the_plan(draft: Draft) -> None:
    repo, store, head = draft
    item = store.item(1)
    assert item is not None
    store.set_marks(item, {ImplementRecordKey.PR: None})

    def work(checkout: Path) -> None:
        (checkout / SOURCE).unlink()
        run_git(checkout, "add", "-A")
        run_git(
            checkout,
            "-c",
            f"user.name={STAGE_NAME}",
            "-c",
            "user.email=bot@example.com",
            "commit",
            "-q",
            "-m",
            "fix: remove the code",
        )

    report = _run_phases(store, _repair([], work=work))

    new_head = repo.origin_git("rev-parse", BRANCH)
    assert report.result is FixChecksResult.REPAIRED
    assert repo.origin_git("rev-parse", f"{new_head}~1") == head
    tree = repo.origin_git("ls-tree", "-r", "--name-only", new_head).splitlines()
    assert SOURCE not in tree


def test_a_plan_draft_round_pushes_a_change_of_the_plan(
    draft: Draft, github_api_and_gh: tuple[GitHubApiFake, ProcessFake]
) -> None:
    repo, store, _old_head = draft
    api, _programs = github_api_and_gh
    item = store.item(1)
    assert item is not None
    store.set_marks(item, {ImplementRecordKey.PR: None})
    # A plan draft holds only its change folder. Drop the code of the failed check first.
    repo.git("switch", "-q", BRANCH)
    (repo.clone / SOURCE).unlink()
    run_git(repo.clone, "add", "-A")
    run_git(
        repo.clone,
        "-c",
        f"user.name={STAGE_NAME}",
        "-c",
        "user.email=bot@example.com",
        "commit",
        "-q",
        "-m",
        "docs(spec): plan",
    )
    repo.git("push", "-q", "origin", BRANCH)
    repo.git("switch", "-q", "main")
    head = repo.origin_git("rev-parse", BRANCH)
    api.route("GET", f"/repos/{STAGE_REPO}/pulls/{PULL}", github_json(_status(head)))
    failed = {**FAIL, "name": "Static Analysis", "html_url": CHECK_LINK}
    api.route(
        "GET",
        f"/repos/{STAGE_REPO}/commits/{head}/check-runs?per_page=100",
        github_json({"total_count": 1, "check_runs": [failed]}),
    )
    plan_note = "openspec/changes/1-the-job-drops-a-comment/proposal.md"

    def work(checkout: Path) -> None:
        target = checkout / plan_note
        target.write_text(target.read_text(encoding="utf-8") + "\nRepaired.\n", encoding="utf-8")
        run_git(checkout, "add", "-A")
        run_git(
            checkout,
            "-c",
            f"user.name={STAGE_NAME}",
            "-c",
            "user.email=bot@example.com",
            "commit",
            "-q",
            "-m",
            "fix: repair the plan",
        )

    report = _run_phases(store, _repair([], work=work))

    new_head = repo.origin_git("rev-parse", BRANCH)
    assert report.result is FixChecksResult.REPAIRED
    assert repo.origin_git("rev-parse", f"{new_head}~1") == head
    assert "Repaired." in repo.origin_git("show", f"{new_head}:{plan_note}")
