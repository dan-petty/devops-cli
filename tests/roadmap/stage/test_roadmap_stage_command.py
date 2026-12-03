"""`devops roadmap stage`: the options, the modes, the report and the exit codes (#2654)."""

from __future__ import annotations

from collections.abc import Callable
from typing import TYPE_CHECKING, Any

import pytest

from devops_cli.ai.client import factory
from devops_cli.lang import MESSAGES
from devops_cli.roadmap.stage.stage import dry_run_stage
from devops_cli.roadmap.stage.stage_verify import Verification
from devops_cli.roadmap.stores.store import StageRecordKey
from tests.support.builders import make_stage_proposal
from tests.support.fakes.github import github_json
from tests.support.fakes.roadmap_store import InMemoryRoadmapStore
from tests.support.roadmap_stage import (
    STAGE_REPO,
    VALID_REPORT,
    StageRepo,
    no_findings,
    seed_stageable,
    validate_args,
)
from tests.support.scripted_model import Script, call

if TYPE_CHECKING:
    from tests.support.fakes.github import GitHubApiFake
    from tests.support.fakes.model import ModelFake
    from tests.support.fakes.openspec import OpenSpecFake

pytestmark = pytest.mark.usefixtures("keyring_store")

Cli = Callable[..., Any]


@pytest.fixture(autouse=True)
def valid_openspec(openspec_fake: OpenSpecFake) -> OpenSpecFake:
    for name in ("1-the-job-drops-a-comment", "2-the-job-drops-a-label"):
        openspec_fake.script_sequence(validate_args(name), (0, VALID_REPORT))
    return openspec_fake


def _stage(cli: Cli, repo: StageRepo, *args: str) -> Any:
    return cli("roadmap", "stage", "--repo", STAGE_REPO, "--source", str(repo.clone), *args)


def test_a_plan_prints_the_report_and_writes_nothing(
    cli: Cli,
    roadmap_store: InMemoryRoadmapStore,
    stage_repo: StageRepo,
    model_fake: ModelFake,
    github_api: GitHubApiFake,
) -> None:
    seed_stageable(roadmap_store)
    no_findings(model_fake)
    model_fake.answer(make_stage_proposal())

    result = _stage(cli, stage_repo, "--plan")

    assert result.exit_code == 0, result.output
    assert "# Stage plan for example/roadmap" in result.output
    assert "## To stage" in result.output
    assert (
        "- #1 fix(roadmap): the job drops a comment: branch `fix/1-the-job-drops-a-comment`, 1 task group(s)"
        in result.output
    )
    assert roadmap_store.comments_on(1) == []
    assert stage_repo.origin_git("branch", "--format=%(refname:short)") == "main"
    assert github_api.requested == []


def test_a_run_with_no_mode_flag_is_a_plan_and_says_so(
    cli: Cli, roadmap_store: InMemoryRoadmapStore, stage_repo: StageRepo
) -> None:
    result = _stage(cli, stage_repo)

    assert result.exit_code == 0
    assert "runs as --plan" in result.output
    assert "No item to stage." in result.output


def test_confirm_stages_the_item_and_reports_it(
    cli: Cli,
    roadmap_store: InMemoryRoadmapStore,
    stage_repo: StageRepo,
    model_fake: ModelFake,
    github_api: GitHubApiFake,
) -> None:
    github_api.route(
        "POST",
        f"/repos/{STAGE_REPO}/pulls",
        github_json({"number": 5, "html_url": "https://example.com/pull/5"}, status=201),
    )
    github_api.route(
        "POST",
        f"/repos/{STAGE_REPO}/pulls/5/requested_reviewers",
        github_json({"requested_reviewers": []}),
    )
    seed_stageable(roadmap_store)
    no_findings(model_fake)
    model_fake.answer(make_stage_proposal())

    result = _stage(cli, stage_repo, "--confirm", "--step-tokens", "30000")

    assert result.exit_code == 0, result.output
    assert (
        "Staged 1 item(s), stopped 0 on the budget, removed 0 staged branch(es)." in result.output
    )
    item = roadmap_store.item(1)
    assert item is not None
    assert item.job_record[StageRecordKey.PR] == "5"
    assert "budget of 30000 tokens" in roadmap_store.comments_on(1)[0].body


def test_the_command_plans_with_the_model_of_the_stage_task_as_a_toolbox_model(
    cli: Cli,
    roadmap_store: InMemoryRoadmapStore,
    stage_repo: StageRepo,
    model_fake: ModelFake,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    seed_stageable(roadmap_store)
    script = Script(call("read_file", path="src/devops_cli/sample.py"), make_stage_proposal())
    review = Script(Verification())
    models = {"stage": script, "stage_review": review}
    tasks: list[str] = []

    def task_model(task: str) -> Any:
        tasks.append(task)
        return models[task].model()

    monkeypatch.setattr(factory, "get_task_model", task_model)

    result = _stage(cli, stage_repo, "--plan")

    assert result.exit_code == 0, result.output
    assert (tasks, script.tools_offered[0][:2], review.tools_offered[0][:1]) == (
        ["stage", "stage_review"],
        ["list_files", "read_file"],
        ["list_files"],
    )
    assert "## To stage" in result.output


@pytest.mark.parametrize(
    ("title", "reason"),
    [
        (
            "The board is slow",
            "The title has no Conventional Commit type, so the branch has no type.",
        ),
        (
            "wip: no type",
            "The title type `wip` is not a type of the project, so the branch has no type. "
            + MESSAGES.roadmap.title_type_next_comment,
        ),
        (
            "security(ssh): verify node host keys",
            "The title type `security` is not a type of the project, so the branch has no type. "
            "`devops roadmap retitle` writes `fix(security): verify node host keys`, or names "
            "that title in a comment when a person set the title.",
        ),
    ],
)
def test_a_left_out_item_is_reported_with_its_reason(
    cli: Cli, roadmap_store: InMemoryRoadmapStore, stage_repo: StageRepo, title: str, reason: str
) -> None:
    """The reason names the retitle job only for a type that the job selects (#4508)."""
    seed_stageable(roadmap_store, title)

    result = _stage(cli, stage_repo, "--plan")

    assert "## Left out" in result.output
    assert f"- #1 {title}: {reason}" in result.output


def test_why_lists_the_items_that_matched_no_filter_apart_from_the_left_out_items(
    cli: Cli, roadmap_store: InMemoryRoadmapStore, stage_repo: StageRepo
) -> None:
    seed_stageable(roadmap_store)

    result = _stage(cli, stage_repo, "--plan", "--filter", "priority=p0-critical", "--why")

    assert result.exit_code == 0, result.output
    assert "## Matched no filter" in result.output
    assert (
        "- #1 fix(roadmap): the job drops a comment: The filter takes priority p0-critical. "
        "The item has priority p1-high." in " ".join(result.output.split())
    )
    assert "## Left out" not in result.output


def test_without_why_the_plan_has_no_section_for_the_items_that_matched_no_filter(
    cli: Cli, roadmap_store: InMemoryRoadmapStore, stage_repo: StageRepo
) -> None:
    seed_stageable(roadmap_store)

    result = _stage(cli, stage_repo, "--plan", "--filter", "priority=p0-critical")

    assert result.exit_code == 0, result.output
    assert "Matched no filter" not in result.output
    assert "No item to stage." in result.output


def test_the_items_that_matched_no_filter_are_not_counted_as_skipped() -> None:
    from devops_cli.roadmap.stage.stage import LeftOut, StageApplied, StagePlan, stage_results

    plan = StagePlan(
        STAGE_REPO,
        left_out=(LeftOut(1, "reason"),),
        unmatched=(LeftOut(2, "The filter takes effort low. The item has effort high."),),
    )

    assert set(stage_results(plan, StageApplied())) == {1}


def test_a_failed_item_makes_the_command_exit_1_after_the_others(
    cli: Cli,
    roadmap_store: InMemoryRoadmapStore,
    stage_repo: StageRepo,
    model_fake: ModelFake,
) -> None:
    seed_stageable(roadmap_store)
    model_fake.answer(make_stage_proposal(pull_request_body="Fixes #3 now."))

    result = _stage(cli, stage_repo, "--plan")

    assert result.exit_code == 1
    assert "## Failed" in result.output
    assert "Staging incomplete" in result.output
    assert "#1 (RoadmapStageError" in result.output


@pytest.mark.parametrize(
    ("args", "message"),
    [
        (["--filter", "color=red"], "status, priority, type, value, effort"),
        (["--filter", "status"], "family=value"),
        (["--dry-run", "--confirm"], "Pass one of --dry-run, --plan and --confirm"),
        (["--plan", "--confirm"], "Pass one of --dry-run, --plan and --confirm"),
    ],
)
def test_a_bad_option_is_refused_before_any_request(
    cli: Cli,
    stage_repo: StageRepo,
    github_api: GitHubApiFake,
    model_fake: ModelFake,
    args: list[str],
    message: str,
) -> None:
    result = _stage(cli, stage_repo, *args)

    assert result.exit_code == 1
    assert message in result.output
    assert github_api.requested == []
    assert model_fake.call_count == 0


def test_the_dry_run_makes_no_request_and_lists_the_reads_the_git_commands_and_the_writes(
    cli: Cli,
    stage_repo: StageRepo,
    github_api: GitHubApiFake,
    model_fake: ModelFake,
    openspec_fake: OpenSpecFake,
) -> None:
    result = cli("roadmap", "stage", "--repo", STAGE_REPO, "--dry-run", "--limit", "2")

    assert result.exit_code == 0, result.output
    assert "Dry run: no request was made" in result.output
    shown = result.output.replace("'", "")
    for expected in (
        "git -C <model-clone> ls-remote --heads origin",
        "stage model",
        "openspec validate <change> --strict",
        "git -C <new git folder> push --quiet --force-with-lease=refs/heads/<branch>:<remote tip>",
        "POST https://api.github.com/repos/example/roadmap/pulls",
        "git -C <model-clone> push origin --delete <branch>",
    ):
        assert expected in shown
    assert (github_api.requested, model_fake.call_count, openspec_fake.calls) == ([], 0, [])


def test_the_dry_run_returns_the_plan_marked_as_a_dry_run() -> None:
    plan = dry_run_stage(STAGE_REPO, item=7, limit=1)

    assert (plan.dry_run, plan.ready, bool(plan.requests), bool(plan.write_requests)) == (
        True,
        (),
        True,
        True,
    )
    assert any("issues/7" in request.line() for request in plan.requests)


def test_confirm_reports_the_items_it_returned_after_a_rejected_plan(
    cli: Cli,
    roadmap_store: InMemoryRoadmapStore,
    stage_repo: StageRepo,
    github_api: GitHubApiFake,
) -> None:
    number = seed_stageable(roadmap_store)
    branch = "fix/1-the-job-drops-a-comment"
    pull = roadmap_store.seed_pull("plan of #1", head_ref=branch)
    item = roadmap_store.item(number)
    assert item is not None
    roadmap_store.set_marks(item, {StageRecordKey.PR: str(pull), StageRecordKey.BRANCH: branch})
    github_api.route(
        "GET",
        f"/repos/{STAGE_REPO}/pulls/{pull}",
        github_json(
            {
                "state": "closed",
                "merged": False,
                "draft": False,
                "head": {"sha": "abc", "ref": branch},
            }
        ),
    )

    result = _stage(cli, stage_repo, "--confirm")

    returned = roadmap_store.item(number)
    assert result.exit_code == 0, result.output
    assert "Returned 1 item(s) to New after a rejected plan." in result.output
    assert "## Plans that a person rejected" in result.output
    assert returned is not None
    assert returned.status == "New"
