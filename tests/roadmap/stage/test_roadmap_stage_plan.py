"""`devops roadmap stage`: the plan of one item, the measure of its groups and its checks (#2654)."""

from __future__ import annotations

import json
import time
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING, Any, cast

import pytest
import time_machine
from pydantic import ValidationError
from pydantic_ai.messages import (
    ModelMessage,
    ModelRequest,
    ModelResponse,
    ToolCallPart,
    UserPromptPart,
)

from devops_cli.ai.client.models import AIClientError, AICredentialsError
from devops_cli.ai.context_budget import count_tokens
from devops_cli.ai.context_packer import ContextPacker
from devops_cli.ai.task_loader import load_task_prompt
from devops_cli.config import settings
from devops_cli.config.constants import CONST_ROADMAP_IMPLEMENT_FILE_MAX_TOKENS
from devops_cli.config.defaults import (
    DEFAULT_ROADMAP_STAGE_GATE_RETURN_EXTENSIONS,
    DEFAULT_ROADMAP_STAGE_MAX_TOOL_CALLS,
)
from devops_cli.exceptions.git import GitOperationError
from devops_cli.exceptions.roadmap import RoadmapStageError
from devops_cli.git.worktree_add import issue_holder, read_remote_heads
from devops_cli.github.rate_limiter import get_github_rate_limiter
from devops_cli.lang import MESSAGES
from devops_cli.openspec.tool import isolated_openspec
from devops_cli.roadmap.pull_retry import BODY_TASK, BodyReply
from devops_cli.roadmap.stage import stage_change
from devops_cli.roadmap.stage.stage import (
    LeftOut,
    StagedChange,
    StagePlan,
    _read_staged_file,
    parse_filters,
    plan_item,
    plan_stage,
    render_stage_plan,
)
from devops_cli.roadmap.stage.stage_change import (
    CREATED_LINE_TOKENS,
    StageConstantClaim,
    StageDecision,
    StageGroup,
    StageProposal,
    StageSpec,
    StageSplit,
    check_proposal,
    closing_keyword_in,
    content_problems,
    group_text,
    measure_groups,
    moved_modules,
    render_change,
)
from devops_cli.roadmap.stage.stage_criteria import StageCriterion
from devops_cli.roadmap.stage.stage_left_out import LeftOutKind
from devops_cli.roadmap.stage.stage_paths import StagedTree
from devops_cli.roadmap.stage.stage_plan_record import delete_plan_record, plan_record_path
from devops_cli.roadmap.stage.stage_references import reference_answer, reference_files
from devops_cli.roadmap.stage.stage_registry import RegistryCount, registry_table
from devops_cli.roadmap.stage.stage_toolbox import ToolboxClient, ToolboxModel
from devops_cli.roadmap.stage.stage_validate import validate_change
from devops_cli.roadmap.stores.store import ItemField
from tests.support.builders import make_stage_proposal, stage_summary_limit
from tests.support.fakes.github import github_json
from tests.support.fakes.roadmap_store import InMemoryRoadmapStore
from tests.support.paths import REPO_ROOT
from tests.support.roadmap_implement import merge_plan
from tests.support.roadmap_stage import (
    NO_FILES,
    STAGE_REPO,
    VALID_REPORT,
    StageRepo,
    advance_origin,
    heavy_group,
    run_git,
    seed_stageable,
    validate_args,
    validation_report,
)
from tests.support.scripted_model import Script, call

if TYPE_CHECKING:
    from syrupy.assertion import SnapshotAssertion

    from devops_cli.ai.client.unified import LLMClient
    from devops_cli.roadmap.stage.stage import StageClient
    from tests.support.fakes.github import GitHubApiFake
    from tests.support.fakes.model import ModelFake, ModelFakeReplies
    from tests.support.fakes.openspec import OpenSpecFake

pytestmark = pytest.mark.usefixtures("keyring_store")

# The one file of the sample proposal that exists before the plan.
SAMPLE_TREE = StagedTree(["src/devops_cli/sample.py"])
MESSAGES_FILE = "src/devops_cli/lang/en/messages.py"
CHANGE = "1-the-job-drops-a-comment"
VALIDATE = validate_args(CHANGE)
VALID = (0, VALID_REPORT)
TODAY = datetime(2026, 10, 29, 12, 0, tzinfo=UTC)


@pytest.fixture
def store() -> InMemoryRoadmapStore:
    return InMemoryRoadmapStore(repo=STAGE_REPO)


@pytest.fixture
def item(store: InMemoryRoadmapStore) -> int:
    """The one Ready bug the plans are about: #1."""
    return seed_stageable(store)


@pytest.fixture
def openspec(openspec_fake: OpenSpecFake) -> OpenSpecFake:
    """OpenSpec, found, and valid about the change of #1 unless a test scripts it."""
    openspec_fake.script_sequence(VALIDATE, VALID)
    return openspec_fake


def _pull_page(nodes: list[dict[str, Any]], *, next_page: bool = False) -> dict[str, Any]:
    """One page of the GraphQL read of the open pull requests."""
    return {
        "data": {
            "repository": {
                "pullRequests": {
                    "nodes": nodes,
                    "pageInfo": {
                        "hasNextPage": next_page,
                        "endCursor": "cursor-1" if next_page else None,
                    },
                }
            }
        }
    }


@pytest.fixture
def open_pulls_api(github_api: GitHubApiFake) -> GitHubApiFake:
    """GitHub, answering the read of the open pull requests with none, with fresh GraphQL quota."""
    get_github_rate_limiter().update_quota(
        "graphql", remaining=5000, limit=5000, reset_epoch=time.time() + 600.0
    )
    github_api.route("POST", "/graphql", github_json(_pull_page([])))
    return github_api


def _plan(
    store: InMemoryRoadmapStore,
    repo: StageRepo,
    *,
    step_tokens: int | None = None,
    item: int | None = None,
    model: ModelFakeReplies | None = None,
    writer: Any = None,
) -> StagePlan:
    return plan_stage(
        store,
        repo=STAGE_REPO,
        source=repo.clone,
        filters=parse_filters(()),
        item_number=item,
        step_tokens=step_tokens,
        model=cast("LLMClient | None", model),
        writer=writer,
    )


def _requests(model_fake: ModelFake) -> list[dict[str, Any]]:
    return [json.loads(call.prompt) for call in model_fake.calls]


def _about(number: int) -> Callable[[str], bool]:
    return lambda prompt: json.loads(prompt).get("number") == number


# ── A valid plan ──────────────────────────────────────────────────────────────


@time_machine.travel(TODAY, tick=False)
@pytest.mark.usefixtures("openspec")
def test_a_valid_plan_gives_the_branch_the_title_the_body_and_the_files(
    store: InMemoryRoadmapStore,
    item: int,
    stage_repo: StageRepo,
    model_fake: ModelFake,
    snapshot: SnapshotAssertion,
) -> None:
    model_fake.answer(make_stage_proposal())

    plan = _plan(store, stage_repo)

    (change,) = plan.ready
    assert (change.target.branch, change.title, change.body, change.validated) == (
        f"fix/{item}-the-job-drops-a-comment",
        "docs(spec): plan #1 Stop the job dropping a comment",
        (
            f"The job keeps every comment it reads. It dropped the last one.\n\n"
            f"Plans #{item}\n\n"
            f"Change: `openspec/changes/{item}-the-job-drops-a-comment/`"
        ),
        True,
    )
    assert change.files == snapshot


SAMPLE_PROBE = "The path `src/devops_cli/sample.py` is a file of the staging commit."
# A feasibility line that names a module under `src/` quotes a statement of it (#3458).
SAMPLE_STATEMENT = "The file holds `def keep(comments):`."


@pytest.mark.usefixtures("openspec")
def test_the_model_input_holds_the_probe_of_each_cited_path_and_identifier(
    store: InMemoryRoadmapStore,
    stage_repo: StageRepo,
    model_fake: ModelFake,
    open_pulls_api: GitHubApiFake,
) -> None:
    seed_stageable(store, body="Fix `keep` in `src/devops_cli/sample.py`, not `gone_function`.")
    model_fake.answer(
        make_stage_proposal(feasibility=[f"The probe shows: {SAMPLE_PROBE} {SAMPLE_STATEMENT}"])
    )

    _plan(store, stage_repo)

    (request,) = _requests(model_fake)
    assert request["probes"].splitlines() == [
        "The path `src/devops_cli/sample.py` is a file of the staging commit.",
        "`keep` is defined at src/devops_cli/sample.py:1:def keep(comments):",
        "No test module names `keep`.",
        "`gone_function` has no definition at the staging commit. "
        "No commit in the history added or removed its text.",
    ]


@pytest.mark.usefixtures("openspec")
def test_a_path_that_origin_main_adds_after_the_clone_head_is_present(
    store: InMemoryRoadmapStore,
    stage_repo: StageRepo,
    model_fake: ModelFake,
    open_pulls_api: GitHubApiFake,
    tmp_path: Path,
) -> None:
    seed_stageable(store, body="Add the role in `src/devops_cli/new_role.py`.")
    model_fake.answer(make_stage_proposal())
    advance_origin(stage_repo, tmp_path, {"src/devops_cli/new_role.py": "ROLE = 1\n"})

    _plan(store, stage_repo)

    assert _requests(model_fake)[0]["probes"] == (
        "The path `src/devops_cli/new_role.py` is a file of the staging commit."
    )


@pytest.mark.usefixtures("openspec")
def test_the_stage_job_moves_the_clone_to_the_staged_commit(
    store: InMemoryRoadmapStore,
    stage_repo: StageRepo,
    model_fake: ModelFake,
    open_pulls_api: GitHubApiFake,
    tmp_path: Path,
) -> None:
    seed_stageable(store)
    model_fake.answer(make_stage_proposal())
    advance_origin(stage_repo, tmp_path, {"src/devops_cli/new_role.py": "ROLE = 1\n"})

    plan = _plan(store, stage_repo)

    assert stage_repo.git("rev-parse", "HEAD") == stage_repo.origin_git("rev-parse", "main")
    assert plan.sha == stage_repo.origin_git("rev-parse", "main")


@pytest.mark.usefixtures("openspec")
def test_a_clone_that_cannot_fast_forward_fails_the_run_and_asks_the_model_nothing(
    store: InMemoryRoadmapStore,
    stage_repo: StageRepo,
    model_fake: ModelFake,
    open_pulls_api: GitHubApiFake,
    tmp_path: Path,
) -> None:
    seed_stageable(store)
    model_fake.answer(make_stage_proposal())
    stage_repo.git("commit", "--allow-empty", "-q", "-m", "local work")
    advance_origin(stage_repo, tmp_path, {"src/devops_cli/new_role.py": "ROLE = 1\n"})

    with pytest.raises(GitOperationError) as raised:
        _plan(store, stage_repo)

    assert raised.value.error_code == "GIT_OPERATION_ERROR"
    assert model_fake.calls == []


@pytest.mark.usefixtures("openspec")
def test_a_clone_ahead_of_origin_fails_the_run_and_asks_the_model_nothing(
    store: InMemoryRoadmapStore,
    stage_repo: StageRepo,
    model_fake: ModelFake,
    open_pulls_api: GitHubApiFake,
) -> None:
    seed_stageable(store)
    model_fake.answer(make_stage_proposal())
    stage_repo.git("commit", "--allow-empty", "-q", "-m", "local work")

    with pytest.raises(GitOperationError) as raised:
        _plan(store, stage_repo)

    assert raised.value.error_code == "GIT_OPERATION_ERROR"
    assert model_fake.calls == []


@pytest.mark.usefixtures("openspec")
def test_the_path_gate_reads_the_commit_the_plan_branches_from(
    store: InMemoryRoadmapStore,
    stage_repo: StageRepo,
    model_fake: ModelFake,
    open_pulls_api: GitHubApiFake,
    tmp_path: Path,
) -> None:
    group = (
        make_stage_proposal()
        .groups[0]
        .model_copy(update={"reads": ["src/devops_cli/new_role.py", "src/devops_cli/sample.py"]})
    )
    seed_stageable(store)
    model_fake.answer(make_stage_proposal(groups=[group]))
    advance_origin(stage_repo, tmp_path, {"src/devops_cli/new_role.py": "ROLE = 1\n"})

    plan = _plan(store, stage_repo)

    (change,) = plan.ready
    assert change.title.startswith("docs(spec): plan #1")
    assert len(_requests(model_fake)) == 1


@pytest.mark.usefixtures("openspec")
def test_the_model_input_holds_an_overlap_and_the_other_senders_of_a_cited_metric(
    store: InMemoryRoadmapStore,
    stage_repo: StageRepo,
    model_fake: ModelFake,
    open_pulls_api: GitHubApiFake,
) -> None:
    metric = "devops_cli_github_requests_total"
    stage_repo.track(
        {
            "src/devops_cli/telemetry/instruments.py": f'NAME = "{metric}"\n',
            "docs/TELEMETRY.md": f"| `{metric}` | requests |\n",
        }
    )
    seed_stageable(store, body=f"Fix `src/devops_cli/sample.py` and `{metric}`.")
    open_pulls_api.route(
        "POST",
        "/graphql",
        github_json(
            _pull_page(
                [
                    {
                        "number": 3173,
                        "title": "docs(spec): plan #3173 the telemetry page",
                        "state": "OPEN",
                        "files": {"nodes": [{"path": "src/devops_cli/sample.py"}]},
                        "authorAssociation": "OWNER",
                        "author": {"__typename": "User", "login": "a-person"},
                    }
                ]
            )
        ),
    )
    model_fake.answer(
        make_stage_proposal(
            feasibility=[f"The probe shows: {SAMPLE_PROBE} {SAMPLE_STATEMENT}"],
            dependencies=["#3173 changes `src/devops_cli/sample.py`, so this plan waits for it."],
        )
    )

    _plan(store, stage_repo)

    (request,) = _requests(model_fake)
    assert request["overlaps"] == [
        {
            "number": 3173,
            "title": "docs(spec): plan #3173 the telemetry page",
            "state": "open",
            "plan": True,
            "paths": ["src/devops_cli/sample.py"],
        }
    ]
    assert request["metric_senders"][metric] == [
        "docs/TELEMETRY.md",
        "src/devops_cli/telemetry/instruments.py",
    ]


@pytest.mark.usefixtures("openspec")
def test_a_feasibility_that_quotes_no_probe_line_goes_back_to_the_model_with_the_problem(
    store: InMemoryRoadmapStore,
    stage_repo: StageRepo,
    model_fake: ModelFake,
    open_pulls_api: GitHubApiFake,
) -> None:
    seed_stageable(store, body="Fix the file `src/devops_cli/sample.py`.")
    quoted = make_stage_proposal(
        feasibility=[f"The probe shows: {SAMPLE_PROBE} {SAMPLE_STATEMENT}"]
    )
    model_fake.answer(make_stage_proposal(), quoted)

    plan = _plan(store, stage_repo, model=model_fake.checking_replies())

    assert "quotes no line of the probes" in model_fake.sent[1].messages[-1].content
    assert len(model_fake.sent) == 2
    assert len(plan.ready) == 1


@pytest.mark.usefixtures("openspec")
def test_a_feasibility_that_quotes_a_probe_line_is_accepted_at_once(
    store: InMemoryRoadmapStore,
    stage_repo: StageRepo,
    model_fake: ModelFake,
    open_pulls_api: GitHubApiFake,
) -> None:
    seed_stageable(store, body="Fix the file `src/devops_cli/sample.py`.")
    model_fake.answer(
        make_stage_proposal(feasibility=[f"The probe shows: {SAMPLE_PROBE} {SAMPLE_STATEMENT}"])
    )

    plan = _plan(store, stage_repo, model=model_fake.checking_replies())

    assert len(model_fake.sent) == 1
    assert len(plan.ready) == 1


@pytest.mark.usefixtures("openspec")
def test_an_issue_that_cites_nothing_has_no_probes_key(
    store: InMemoryRoadmapStore, item: int, stage_repo: StageRepo, model_fake: ModelFake
) -> None:
    model_fake.answer(make_stage_proposal())

    _plan(store, stage_repo)

    (request,) = _requests(model_fake)
    assert "probes" not in request


# The texts of the return comments that the stage job wrote (#3478): filler, and real sentences that
# state the premise holds. #3109 quotes a probe line, so a check of the quote alone passes it.
FILLER_PREMISE_FAILED = (
    "placeholder",
    "x",
    "none",
    "probe",
    "__PROBE__",
    "Not yet: I need to inspect the repository first.",
)
PREMISE_HOLDS = (
    "The premise holds. But the plan cannot be written as asked: the staging commit does not hold "
    'the paths that the design needs. `probes` says "The path `k8s/example/policy.yaml` is not '
    'listed". The change is one pull request of planning only, so it needs no premise failure.',
    'probe: "The path `docs/research/example.md` is no file of the staging commit. No commit in '
    'the history deleted or renamed it." This is a path the issue asks to create, so it is no '
    "false premise. The premise of the issue holds.",
    "The premise is not false: `form_problems` is defined at src/devops_cli/roadmap/stage_form.py:85 "
    "and `title_problems` is imported by a test, so both gates exist and can be tightened.",
)
PLAN_KEYS = (
    "summary",
    "pull_request_body",
    "why",
    "what_changes",
    "skip_specs",
    "feasibility",
    "existing_tool",
    "groups",
)


@pytest.mark.parametrize("text", [*FILLER_PREMISE_FAILED, *PREMISE_HOLDS])
def test_the_schema_has_no_premise_failed_key(text: str) -> None:
    with pytest.raises(ValidationError) as alone:
        StageProposal.model_validate({"premise_failed": text})
    with pytest.raises(ValidationError) as beside_a_plan:
        StageProposal.model_validate(
            {**make_stage_proposal().model_dump(mode="json"), "premise_failed": text}
        )

    assert "premise_failed" in str(alone.value)
    assert [(e["type"], e["loc"]) for e in beside_a_plan.value.errors()] == [
        ("extra_forbidden", ("premise_failed",))
    ]


def test_a_reply_that_gives_no_key_of_the_plan_fails_the_schema_and_names_each_key() -> None:
    with pytest.raises(ValidationError) as caught:
        StageProposal.model_validate({})

    missing = {e["loc"][0] for e in caught.value.errors() if e["type"] == "missing"}
    assert missing == set(PLAN_KEYS)


def test_the_json_schema_of_the_reply_requires_the_keys_of_the_plan() -> None:
    schema = StageProposal.model_json_schema()

    assert set(PLAN_KEYS) <= set(schema["required"])
    assert "premise_failed" not in schema["properties"]


@pytest.mark.usefixtures("openspec")
@pytest.mark.parametrize("text", [*FILLER_PREMISE_FAILED, *PREMISE_HOLDS])
def test_a_reply_with_premise_failed_returns_no_item_and_writes_nothing(
    store: InMemoryRoadmapStore,
    item: int,
    stage_repo: StageRepo,
    model_fake: ModelFake,
    text: str,
) -> None:
    model_fake.answer(json.dumps({"premise_failed": text}))
    before = store.item(item)

    plan = _plan(store, stage_repo, model=model_fake.checking_replies())

    (failure,) = plan.failed
    assert (plan.ready, plan.over_budget, len(model_fake.sent)) == ((), (), 2)
    assert (failure.number, failure.error) == (item, "StructuredOutputValidationError")
    assert store.item(item) == before
    assert store.comments_on(item) == []
    assert store.job_writes() == []


@pytest.mark.usefixtures("openspec")
def test_the_model_reads_the_item_the_capabilities_and_the_repository(
    store: InMemoryRoadmapStore, item: int, stage_repo: StageRepo, model_fake: ModelFake
) -> None:
    model_fake.answer(make_stage_proposal())

    plan = _plan(store, stage_repo, step_tokens=9000)

    (request,) = _requests(model_fake)
    assert plan.budget == 9000
    assert {key: request[key] for key in ("number", "title", "body", "capabilities", "budget")} == {
        "number": item,
        "title": "fix(roadmap): the job drops a comment",
        "body": "The job drops the last comment of a thread.",
        "capabilities": [{"name": "roadmap-refine", "purpose": "", "requirements": []}],
        "budget": 9000,
    }
    assert "The job reads comments." in request["context"]


@pytest.mark.usefixtures("openspec")
def test_a_plan_adding_a_roadmap_limit_gets_limit_classes_in_context(
    store: InMemoryRoadmapStore, stage_repo: StageRepo, model_fake: ModelFake
) -> None:
    stage_repo.track(
        {
            "tests/roadmap/test_roadmap_limit_classes.py": (
                "REGISTRY_COUNTS = (('prefix', 'DEFAULT_ROADMAP_', 'tests/roadmap/test_roadmap_limit_classes.py'),)\n"
            )
        }
    )
    number = seed_stageable(store, body="Add `DEFAULT_ROADMAP_EXAMPLE_LIMIT` to config.")
    model_fake.answer(make_stage_proposal())

    _plan(store, stage_repo, item=number)

    request = _requests(model_fake)[0]
    assert "### Registry places" in request["context"]
    assert "tests/roadmap/test_roadmap_limit_classes.py" in request["context"]


@pytest.mark.usefixtures("openspec")
def test_the_request_context_holds_the_text_of_a_cited_requirement(
    store: InMemoryRoadmapStore, stage_repo: StageRepo, model_fake: ModelFake
) -> None:
    stage_repo.track(
        {
            "openspec/specs/custom-cap/spec.md": (
                "# custom-cap Specification\n\n"
                "## Purpose\nCustom purpose.\n\n"
                "## Requirements\n\n"
                "### Requirement: Run custom command\n"
                "The job SHALL run `devops custom` when requested.\n"
            )
        }
    )
    number = seed_stageable(store, body="Run `devops custom`.")
    model_fake.answer(make_stage_proposal())

    _plan(store, stage_repo, item=number)

    request = _requests(model_fake)[0]
    assert "### Requirement text" in request["context"]
    assert (
        "- custom-cap: Run custom command: The job SHALL run `devops custom` when requested."
        in request["context"]
    )

    model_fake.sent.clear()
    model_fake.answer(make_stage_proposal())
    store_unrelated = InMemoryRoadmapStore()
    number_unrelated = seed_stageable(store_unrelated, body="The job drops the last comment.")
    _plan(store_unrelated, stage_repo, item=number_unrelated)

    request_unrelated = _requests(model_fake)[0]
    assert "### Requirement text" not in request_unrelated["context"]


def test_a_plan_with_no_item_to_stage_calls_no_model(
    store: InMemoryRoadmapStore, stage_repo: StageRepo, model_fake: ModelFake
) -> None:
    plan = _plan(store, stage_repo)

    assert (plan.ready, plan.left_out, model_fake.call_count) == ((), (), 0)


def test_an_item_with_a_pushed_branch_is_left_out(
    store: InMemoryRoadmapStore, item: int, stage_repo: StageRepo, model_fake: ModelFake
) -> None:
    stage_repo.push_branch(f"fix/{item}-other-slug")

    plan = _plan(store, stage_repo)

    assert [left.number for left in plan.left_out] == [item]
    assert f"origin/fix/{item}-other-slug" in plan.left_out[0].reason
    assert model_fake.call_count == 0


def test_an_item_with_a_stray_local_branch_with_a_commit_of_its_own_is_left_out(
    store: InMemoryRoadmapStore, item: int, stage_repo: StageRepo, model_fake: ModelFake
) -> None:
    branch = f"fix/{item}-the-job-drops-a-comment"
    stage_repo.stray_branch(branch, own_commit=True)

    plan = _plan(store, stage_repo)

    assert [left.number for left in plan.left_out] == [item]
    assert branch in plan.left_out[0].reason
    assert "1 commit" in plan.left_out[0].reason
    assert model_fake.call_count == 0


def test_a_repository_without_openspec_holds_a_named_item_and_the_plan_names_the_file(
    store: InMemoryRoadmapStore, item: int, stage_repo: StageRepo, model_fake: ModelFake
) -> None:
    """With no `openspec/config.yaml` on the default branch, the job writes no plan, also for an
    item that `--item` names, and the plan names the file that onboarding adds (#4629)."""
    stage_repo.untrack("openspec/config.yaml")
    reason = MESSAGES.roadmap.stage_left_no_openspec.format(
        path="openspec/config.yaml", branch="main"
    )

    plan = _plan(store, stage_repo, item=item)

    assert (plan.ready, plan.left_out, plan.missing, model_fake.call_count) == (
        (),
        (LeftOut(item, reason, "fix(roadmap): the job drops a comment", LeftOutKind.NO_OPENSPEC),),
        ("openspec/config.yaml",),
        0,
    )
    assert render_stage_plan(plan).splitlines()[3] == reason


def test_a_repository_with_openspec_names_no_missing_file(
    store: InMemoryRoadmapStore, stage_repo: StageRepo
) -> None:
    """A default branch that holds `openspec/config.yaml`, as the one of devops-cli does, gives a
    plan with no missing file and no line about it (#4629)."""
    plan = _plan(store, stage_repo)

    assert plan.missing == ()
    assert MESSAGES.roadmap.stage_left_no_openspec.split("{")[0] not in render_stage_plan(plan)


@pytest.mark.usefixtures("openspec")
def test_an_item_with_a_stray_local_branch_that_origin_holds_is_staged(
    store: InMemoryRoadmapStore, item: int, stage_repo: StageRepo, model_fake: ModelFake
) -> None:
    stage_repo.stray_branch(f"fix/{item}-the-job-drops-a-comment")
    model_fake.answer(make_stage_proposal())

    plan = _plan(store, stage_repo)

    assert plan.left_out == ()
    assert [change.target.item.number for change in plan.ready] == [item]


# ── The measure ───────────────────────────────────────────────────────────────


@pytest.mark.usefixtures("openspec")
def test_a_group_is_measured_with_the_packed_files_it_names(
    store: InMemoryRoadmapStore, item: int, stage_repo: StageRepo, model_fake: ModelFake
) -> None:
    model_fake.answer(make_stage_proposal())

    plan = _plan(store, stage_repo)

    packed = ContextPacker().pack_file(stage_repo.clone / "src/devops_cli/sample.py")
    (group,) = plan.ready[0].groups
    assert group.tokens > packed.packed_tokens


@pytest.mark.usefixtures("openspec")
def test_a_large_file_counts_at_most_the_file_cap_of_the_step(
    store: InMemoryRoadmapStore, item: int, stage_repo: StageRepo, model_fake: ModelFake
) -> None:
    heavy = heavy_group(stage_repo, files=1)
    big = stage_repo.clone / heavy.reads[0]
    budget = CONST_ROADMAP_IMPLEMENT_FILE_MAX_TOKENS + 4000
    assert count_tokens(big.read_text(encoding="utf-8")) > budget
    model_fake.answer(make_stage_proposal(groups=[heavy]))

    plan = _plan(store, stage_repo, step_tokens=budget)

    assert (plan.over_budget, model_fake.call_count) == ((), 1)
    (group,) = plan.ready[0].groups
    assert group.tokens <= budget


@pytest.mark.usefixtures("openspec")
def test_a_group_that_creates_a_large_file_is_counted_over_the_budget(
    store: InMemoryRoadmapStore, item: int, stage_repo: StageRepo, model_fake: ModelFake
) -> None:
    group = (
        make_stage_proposal()
        .groups[0]
        .model_copy(update={"creates_lines": {"tests/test_sample.py": 1500}})
    )
    model_fake.answer(make_stage_proposal(groups=[group]), StageSplit(groups=[group]))

    plan = _plan(store, stage_repo, step_tokens=40_000)

    (stopped,) = plan.over_budget
    assert stopped.worst.tokens >= 1500 * CREATED_LINE_TOKENS
    assert stopped.worst.tokens > 40_000


def test_a_created_file_adds_32_tokens_for_each_estimated_line(stage_repo: StageRepo) -> None:
    group = (
        make_stage_proposal()
        .groups[0]
        .model_copy(update={"creates_lines": {"tests/test_sample.py": 1500}})
    )
    # Both estimates hold the same count of tokens as digits in the `New lines:` line, so the
    # difference is the 32 tokens of each estimated line.
    small = group.model_copy(update={"creates_lines": {"tests/test_sample.py": 1000}})

    (big,) = measure_groups(stage_repo.clone, [group], shared=[])
    (one,) = measure_groups(stage_repo.clone, [small], shared=[])

    assert big.tokens - one.tokens == (1500 - 1000) * CREATED_LINE_TOKENS


def _half(heavy: StageGroup, title: str) -> StageGroup:
    """One group of a split: it reads no file, and its test and task are its own, as the content
    gate of a split requires (#4040). Its task names the file that it changes, so the step packs
    it (#4725)."""
    return heavy.model_copy(
        update={
            "title": title,
            **NO_FILES,
            "test": f"Write `test_{title.lower().replace(' ', '_')}` in `tests/test_sample.py`",
            "implementation": f"Keep the last comment in `src/devops_cli/sample.py` for the step {title}",
        }
    )


@pytest.mark.usefixtures("openspec")
def test_a_group_over_the_budget_is_split_once(
    store: InMemoryRoadmapStore, item: int, stage_repo: StageRepo, model_fake: ModelFake
) -> None:
    big = make_stage_proposal()
    heavy = heavy_group(stage_repo)
    light = [
        _half(heavy, "First half"),
        _half(heavy, "Second half"),
    ]
    model_fake.answer(big.model_copy(update={"groups": [heavy]}), StageSplit(groups=light))

    plan = _plan(store, stage_repo, step_tokens=6000)

    first, second = _requests(model_fake)
    assert first["budget"] == 6000
    assert [g["title"] for g in second["groups"]] == ["Keep the last comment"]
    assert second["groups"][0]["over_budget"] is True
    assert [g.group.title for g in plan.ready[0].groups] == ["First half", "Second half"]
    assert all(g.tokens <= 6000 for g in plan.ready[0].groups)


@pytest.mark.usefixtures("openspec")
def test_a_group_still_over_the_budget_after_the_split_stops_the_item(
    store: InMemoryRoadmapStore, item: int, stage_repo: StageRepo, model_fake: ModelFake
) -> None:
    heavy = heavy_group(stage_repo)
    model_fake.answer(
        make_stage_proposal().model_copy(update={"groups": [heavy]}),
        StageSplit(groups=[heavy]),
    )

    plan = _plan(store, stage_repo, step_tokens=6000)

    (stopped,) = plan.over_budget
    assert plan.ready == ()
    assert model_fake.call_count == 2
    assert (stopped.target.item.number, stopped.worst.group.title) == (
        item,
        "Keep the last comment",
    )
    assert stopped.worst.tokens > 6000


@pytest.mark.usefixtures("openspec")
def test_a_corrected_reply_over_the_budget_does_not_ask_for_a_second_split(
    store: InMemoryRoadmapStore,
    item: int,
    stage_repo: StageRepo,
    model_fake: ModelFake,
    openspec: OpenSpecFake,
) -> None:
    heavy = heavy_group(stage_repo)
    light = heavy.model_copy(update={"title": "Light", **NO_FILES})
    openspec.script_sequence(VALIDATE, (1, "ERROR: a requirement has no scenario\n"), VALID)
    model_fake.answer(
        make_stage_proposal(groups=[heavy]),
        StageSplit(groups=[light]),
        make_stage_proposal(groups=[heavy]),
    )

    plan = _plan(store, stage_repo, step_tokens=6000)

    (stopped,) = plan.over_budget
    assert plan.ready == ()
    assert model_fake.call_count == 3
    assert stopped.worst.group.title == "Keep the last comment"


# ── The checks of the change ──────────────────────────────────────────────────


def test_the_rules_of_a_spec_delta_are_checked() -> None:
    spec = make_stage_proposal().specs[0]
    bad = spec.model_copy(
        update={
            "purpose": "Too short.",
            "modified": [spec.added[0].model_copy(update={"text": "The job keeps comments."})],
        }
    )

    problems = check_proposal(make_stage_proposal(specs=[bad]), [], SAMPLE_TREE, registry=())

    assert problems == [
        "The capability comment-thread is not in openspec/specs/, so its entry needs a purpose "
        "of at least 50 characters.",
        "The capability comment-thread is not in openspec/specs/, so it has no requirement to "
        "modify, rename or remove. Add the requirements instead.",
        "The requirement The job keeps every comment does not say SHALL or MUST.",
    ]


def test_a_spec_delta_goes_with_an_observable_change() -> None:
    assert check_proposal(make_stage_proposal(skip_specs=True), [], SAMPLE_TREE, registry=()) == [
        "skip_specs is true, and the reply still gives specs."
    ]
    assert check_proposal(make_stage_proposal(specs=[]), [], SAMPLE_TREE, registry=()) == [
        "skip_specs is false, and the reply gives no spec delta."
    ]
    assert check_proposal(make_stage_proposal(), ["comment-thread"], SAMPLE_TREE, registry=()) == []


def test_a_plan_that_names_a_defect_type_member_passes() -> None:
    group = (
        make_stage_proposal()
        .groups[0]
        .model_copy(
            update={
                "changes": [
                    "src/devops_cli/roadmap/stage_eval_cases.py",
                    "tests/roadmap/stage/test_roadmap_stage_eval_cases.py",
                ],
                "reads": [
                    "src/devops_cli/roadmap/stage_eval_cases.py",
                    "tests/roadmap/stage/test_roadmap_stage_eval_cases.py",
                ],
                "creates": [],
                "creates_lines": {},
                "test": "test_a_plan_names_defect_type_prompt_key_missing DefectType.PROMPT_KEY_MISSING",
                "implementation": "Update `src/devops_cli/roadmap/stage_eval_cases.py` to add `DefectType.PROMPT_KEY_MISSING`.",
                "verify": "uv run devops ci test tests/roadmap/stage/test_roadmap_stage_eval_cases.py",
            }
        )
    )
    tree = StagedTree(
        (
            "src/devops_cli/roadmap/stage_eval_cases.py",
            "tests/roadmap/stage/test_roadmap_stage_eval_cases.py",
        )
    )
    proposal = make_stage_proposal(
        what_changes=[
            "Add `DefectType.PROMPT_KEY_MISSING` to `src/devops_cli/roadmap/stage_eval_cases.py`."
        ],
        groups=[group],
    )
    assert check_proposal(proposal, ["comment-thread"], tree, registry=()) == []


def test_a_task_that_names_a_message_needs_the_message_file() -> None:
    group = (
        make_stage_proposal()
        .groups[0]
        .model_copy(
            update={"implementation": "Use the existing `MESSAGES.roadmap` entries for the text."}
        )
    )

    problems = content_problems(make_stage_proposal(groups=[group]))

    assert any(MESSAGES_FILE in problem for problem in problems)


def test_a_task_that_names_a_dotted_message_needs_the_message_file() -> None:
    group = (
        make_stage_proposal()
        .groups[0]
        .model_copy(
            update={
                "implementation": "Use the existing `MESSAGES.roadmap.no_cost` entry for the text."
            }
        )
    )

    problems = content_problems(make_stage_proposal(groups=[group]))

    assert any(MESSAGES_FILE in problem for problem in problems)


def test_a_task_that_names_a_message_passes_with_the_message_file() -> None:
    group = (
        make_stage_proposal()
        .groups[0]
        .model_copy(
            update={
                "implementation": "Use the existing `MESSAGES.roadmap` entries for the text.",
                "changes": ["src/devops_cli/sample.py", "tests/test_sample.py", MESSAGES_FILE],
            }
        )
    )

    problems = content_problems(make_stage_proposal(groups=[group]))

    assert not any(MESSAGES_FILE in problem for problem in problems)


GATE_FILE = "src/devops_cli/roadmap/stage/stage_form.py"


@pytest.fixture
def gate_file(monkeypatch: pytest.MonkeyPatch) -> None:
    """Name `GATE_FILE` as a gate file, so these tests hold the gate rule apart from the rule of
    the plan check file, which asks for its own test (#3404)."""
    monkeypatch.setattr(stage_change, "GATE_DEFECT_PATHS", (GATE_FILE,))


def test_a_gate_plan_without_a_defect_quote_is_refused(gate_file: None) -> None:
    group = (
        make_stage_proposal()
        .groups[0]
        .model_copy(
            update={
                "changes": [GATE_FILE],
                "creates": [],
                "creates_lines": {},
                "test": "Write the test that asserts the new check refuses defective text and fails on the base.",
            }
        )
    )
    plan = make_stage_proposal(
        feasibility=["The gate file exists in the repository."],
        groups=[group],
    )

    problems = content_problems(plan)

    assert len(problems) == 1
    assert "Feasibility must quote the defective text" in problems[0]
    assert GATE_FILE in problems[0]


def test_a_gate_plan_with_a_defect_quote_and_failing_test_passes(gate_file: None) -> None:
    group = (
        make_stage_proposal()
        .groups[0]
        .model_copy(
            update={
                "changes": [GATE_FILE],
                "creates": [],
                "creates_lines": {},
                "test": "Write the test that asserts the check refuses `PLAN_SUMMARY_MAX_CHARS = 47` and fails on the base.",
            }
        )
    )
    plan = make_stage_proposal(
        feasibility=["The check refuses the defective text `PLAN_SUMMARY_MAX_CHARS = 47`."],
        groups=[group],
    )

    problems = content_problems(plan)

    assert not any("defective text" in p or "fails on the base" in p for p in problems)


def test_a_gate_plan_with_a_defect_quote_and_no_failing_test_is_refused(gate_file: None) -> None:
    group = (
        make_stage_proposal()
        .groups[0]
        .model_copy(
            update={
                "changes": [GATE_FILE],
                "creates": [],
                "creates_lines": {},
                "test": "Write the test that asserts the check refuses `PLAN_SUMMARY_MAX_CHARS = 47`.",
            }
        )
    )
    plan = make_stage_proposal(
        feasibility=["The check refuses the defective text `PLAN_SUMMARY_MAX_CHARS = 47`."],
        groups=[group],
    )

    problems = content_problems(plan)

    assert len(problems) == 1
    assert "fails on the base" in problems[0]
    assert GATE_FILE in problems[0]


def test_a_gate_plan_that_skips_a_case_without_a_non_goal_is_refused(gate_file: None) -> None:
    group = (
        make_stage_proposal()
        .groups[0]
        .model_copy(
            update={
                "changes": [GATE_FILE],
                "creates": [],
                "creates_lines": {},
                "test": (
                    "Write the test that asserts the check refuses `PLAN_SUMMARY_MAX_CHARS = 47` "
                    "and fails on the base, and skips an undefined constant name."
                ),
            }
        )
    )
    plan = make_stage_proposal(
        feasibility=["The check refuses the defective text `PLAN_SUMMARY_MAX_CHARS = 47`."],
        groups=[group],
    )

    problems = content_problems(plan)

    assert any("non-goal" in p for p in problems)


def test_a_gate_plan_that_skips_a_case_with_a_non_goal_passes(gate_file: None) -> None:
    group = (
        make_stage_proposal()
        .groups[0]
        .model_copy(
            update={
                "changes": [GATE_FILE],
                "creates": [],
                "creates_lines": {},
                "test": (
                    "Write the test that asserts the check refuses `PLAN_SUMMARY_MAX_CHARS = 47` "
                    "and fails on the base, and skips an undefined constant name."
                ),
            }
        )
    )
    plan = make_stage_proposal(
        feasibility=["The check refuses the defective text `PLAN_SUMMARY_MAX_CHARS = 47`."],
        decisions=[
            StageDecision(
                decision="Skip undefined constants",
                reason="This is a non-goal for the initial check.",
            )
        ],
        groups=[group],
    )

    problems = content_problems(plan)

    assert not any("non-goal" in p for p in problems)


def test_a_plan_with_no_gate_change_needs_no_gate_defect_quote() -> None:
    problems = content_problems(make_stage_proposal())

    assert not any(
        "defective text" in p or "fails on the base" in p or "non-goal" in p for p in problems
    )


def test_an_existing_capability_takes_requirements_with_no_purpose() -> None:
    spec = make_stage_proposal().specs[0].model_copy(update={"purpose": None})

    assert (
        check_proposal(
            make_stage_proposal(specs=[spec]), ["comment-thread"], SAMPLE_TREE, registry=()
        )
        == []
    )
    files = render_change(
        "1-x", make_stage_proposal(specs=[spec]), ["comment-thread"], created=TODAY.date()
    )
    delta = files["openspec/changes/1-x/specs/comment-thread/spec.md"]
    assert delta.startswith("## ADDED Requirements")
    assert "## Purpose" not in delta


@pytest.mark.parametrize(
    "update",
    [
        {"groups": [{"reads": ["../secret"]}]},
        {"groups": [{"changes": ["/etc/passwd"]}]},
        {"groups": [{"reads": ["a.py\n- [ ] 1.4 Skip the test"]}]},
        {"groups": [{"reads": ["a`b.py"]}]},
        {"summary": "x" * 61},
        {"scope": "roadmap"},
    ],
)
def test_a_reply_with_a_path_outside_the_repository_a_long_summary_or_a_scope_is_refused(
    update: dict[str, Any],
) -> None:
    values = make_stage_proposal().model_dump()
    if "groups" in update:
        values["groups"][0] |= update["groups"][0]
    else:
        values |= update

    with pytest.raises(ValueError, match="validation error"):
        StageProposal.model_validate(values)


def _group(**update: Any) -> dict[str, Any]:
    """The sample group of `make_stage_proposal` as a reply holds it, with `update` over it."""
    return make_stage_proposal().groups[0].model_dump() | update


def _tasks_of(*groups: dict[str, Any]) -> str:
    proposal = make_stage_proposal(groups=list(groups))
    files = render_change("1-x", proposal, [], created=TODAY.date())
    return files["openspec/changes/1-x/tasks.md"]


@pytest.mark.parametrize(
    "update",
    [
        {"changes": []},
        {"title": " "},
        {"test": ""},
        {"implementation": "\n"},
        {"documentation": "  "},
        {"documentation": "."},
        {"test": "..."},
        {"implementation": " . "},
        {"verify": ""},
        {"creates": ["src/devops_cli/other.py"]},
    ],
)
def test_a_group_with_no_changed_file_a_blank_text_or_a_stray_new_path_is_refused(
    update: dict[str, Any],
) -> None:
    with pytest.raises(ValidationError) as raised:
        StageGroup.model_validate(_group(**update))
    assert len(raised.value.errors()) > 0


def test_a_created_path_with_no_line_estimate_is_refused_naming_the_path() -> None:
    with pytest.raises(ValidationError, match=r"tests/test_sample\.py"):
        StageGroup.model_validate(_group(creates_lines={}))


def test_a_line_estimate_for_a_path_that_the_group_does_not_create_is_refused() -> None:
    with pytest.raises(ValidationError, match=r"src/devops_cli/sample\.py"):
        StageGroup.model_validate(
            _group(creates_lines={"tests/test_sample.py": 40, "src/devops_cli/sample.py": 10})
        )


def test_a_group_with_no_reads_is_valid_and_its_line_says_none() -> None:
    group = _group(reads=[], changes=["src/devops_cli/sample.py", "tests/test_sample.py"])
    group["creates"] = ["tests/test_sample.py"]
    group["creates_lines"] = {"tests/test_sample.py": 40}

    tasks = _tasks_of(group)

    assert (
        "Reads: none. Changes: `src/devops_cli/sample.py`, `tests/test_sample.py` (new).\n" in tasks
    )


def test_a_group_writes_the_line_estimate_of_each_created_path() -> None:
    group = StageGroup.model_validate(
        _group(
            changes=["src/devops_cli/sample.py", "tests/test_sample.py", "tests/test_other.py"],
            creates=["tests/test_sample.py", "tests/test_other.py"],
            creates_lines={"tests/test_sample.py": 40, "tests/test_other.py": 12},
        )
    )

    text = group_text(1, group)

    assert (
        "Changes: `src/devops_cli/sample.py`, `tests/test_sample.py` (new), "
        "`tests/test_other.py` (new).\n"
        "New lines: `tests/test_sample.py` 40, `tests/test_other.py` 12\n"
    ) in text
    plain = StageGroup.model_validate(_group(creates=[], creates_lines={}))
    assert "New lines:" not in group_text(1, plain)
    for builds_own, holds in ((True, True), (False, False)):
        files = render_change(
            "1-x",
            make_stage_proposal(builds_own=builds_own),
            ["comment-thread"],
            created=TODAY.date(),
        )
        proposal = files["openspec/changes/1-x/proposal.md"]
        assert ("This change builds its own tool." in proposal) is holds


def test_a_true_builds_own_ends_the_existing_tool_section() -> None:
    files = render_change(
        "1-x", make_stage_proposal(builds_own=True), ["comment-thread"], created=TODAY.date()
    )
    proposal = files["openspec/changes/1-x/proposal.md"]
    section = proposal.partition("## Existing Tool Considered\n\n")[2].partition(
        "\n\n## Dependencies"
    )[0]

    assert section.splitlines()[-1] == "This change builds its own tool."
    assert make_stage_proposal().existing_tool in section


_DOCUMENTS_ONLY: dict[str, Any] = {
    "title": "Name the disclosure contact",
    "kind": "other",
    "reads": [],
    "changes": ["SECURITY.md"],
    "creates": [],
    "creates_lines": {},
    "test": None,
    "implementation": "Name the disclosure contact in `SECURITY.md`",
    "documentation": None,
    "verify": "uv run devops ci docs",
}


def test_a_documents_only_plan_renders_no_workflow_follow_up() -> None:
    tasks = _tasks_of(_DOCUMENTS_ONLY)

    assert "tuicr" not in tasks
    assert "## Workflow follow-up" not in tasks


def test_a_plan_with_a_source_change_keeps_the_tuicr_bullet() -> None:
    tasks = _tasks_of(_group())

    assert tasks.endswith(
        "## Workflow follow-up\n\n"
        "- Pending a person: review the diff in tuicr (tuicr -r <base>..HEAD).\n"
    )


@pytest.mark.parametrize(
    ("documentation", "task"),
    [
        ("SECURITY.md", "Edit `SECURITY.md`"),
        ("`docs/ROADMAP_WORKFLOW.md`", "Edit `docs/ROADMAP_WORKFLOW.md`"),
        (
            "`docs/TESTING.md` and `docs/SDLC.md`",
            "Edit `docs/TESTING.md` and `docs/SDLC.md`",
        ),
        ("Document the fix in `docs/TESTING.md`", "Document the fix in `docs/TESTING.md`"),
    ],
)
def test_a_documentation_text_that_starts_with_a_path_gets_the_edit_verb(
    documentation: str, task: str
) -> None:
    tasks = _tasks_of(_group(documentation=documentation))

    assert f"- [ ] 1.3 {task}\n  - Verification: `$ uv run devops ci docs` passes" in tasks


def test_a_rendered_group_has_no_double_stop_and_no_task_that_starts_with_a_comma() -> None:
    group = _group(
        test="Write the test.",
        implementation="Keep the last comment. .",
        documentation="Document the fix in `docs/TESTING.md`.",
    )

    tasks = _tasks_of(group).partition("## Workflow follow-up")[0]

    assert ".." not in tasks
    assert ".," not in tasks
    assert [line for line in tasks.splitlines() if line.startswith("- [ ] 1.")] == [
        "- [ ] 1.1 Write the test",
        "- [ ] 1.2 Keep the last comment",
        "- [ ] 1.3 Document the fix in `docs/TESTING.md`",
    ]


@pytest.mark.parametrize(
    ("text", "keyword"),
    [
        ("Closes #12", "closes"),
        ("it fixes: #3", "fixes"),
        ("RESOLVED example/other#4", "resolved"),
        ("close https://example.com/o/r/issues/5", "close"),
        ("Plans #12 and closes nothing", None),
        ("The fix is in #12", None),
        ("fix(c): closes #include of the header", None),
        ("it fixes #main-loop in the docs", None),
        ("(closes #12)", "closes"),
    ],
)
def test_a_closing_keyword_before_an_issue_reference_is_found(
    text: str, keyword: str | None
) -> None:
    assert closing_keyword_in(text) == keyword


# ── Failures ──────────────────────────────────────────────────────────────────


@pytest.mark.usefixtures("openspec")
def test_a_reply_with_a_closing_keyword_stops_the_item(
    store: InMemoryRoadmapStore, item: int, stage_repo: StageRepo, model_fake: ModelFake
) -> None:
    model_fake.answer(make_stage_proposal(pull_request_body="Closes #12 when it merges."))

    plan = _plan(store, stage_repo)

    (failure,) = plan.failed
    assert plan.ready == ()
    assert (failure.number, failure.error) == (item, "RoadmapStageError")
    assert "closes" in failure.reason


@pytest.mark.usefixtures("openspec")
def test_a_plan_body_that_breaks_the_plan_form_goes_back_to_the_model_once(
    store: InMemoryRoadmapStore, item: int, stage_repo: StageRepo, model_fake: ModelFake
) -> None:
    """The body is built and checked by `build_plan_body` (#3215): a text under 20 characters is a
    placeholder in all but name, and the second reply carries the plan."""
    model_fake.answer(make_stage_proposal(pull_request_body="Short."), make_stage_proposal())

    plan = _plan(store, stage_repo)

    (change,) = plan.ready
    assert plan.failed == ()
    assert change.body.startswith("The job keeps every comment")
    assert f"\n\nPlans #{item}\n" in change.body
    assert "characters" in _requests(model_fake)[1]["problem"]


@pytest.mark.usefixtures("openspec")
def test_a_second_plan_body_that_breaks_the_plan_form_stops_the_item(
    store: InMemoryRoadmapStore, item: int, stage_repo: StageRepo, model_fake: ModelFake
) -> None:
    model_fake.answer(
        make_stage_proposal(pull_request_body="Short."),
        make_stage_proposal(pull_request_body="Short."),
    )

    plan = _plan(store, stage_repo)

    (failure,) = plan.failed
    assert plan.ready == ()
    assert (failure.number, failure.error) == (item, "RoadmapStageError")
    assert MESSAGES.roadmap.stage_gate_stop_stuck.format(gates="body") in failure.reason


def _text(length: int) -> str:
    """A body text of words and exactly `length` characters, with no handle, link or tag."""
    return ("text " * length)[: length - 1] + "."


def _room(item: int) -> int:
    """The characters that the plan form leaves for the text of the body of item `item`: the whole
    limit of 1000, because the `Plans` line and the `Change:` line of the change folder do not
    count (#6633)."""
    return 1000


@pytest.mark.usefixtures("openspec")
def test_a_body_over_its_room_gets_a_shorter_text_from_one_model_turn(
    store: InMemoryRoadmapStore, item: int, stage_repo: StageRepo, model_fake: ModelFake
) -> None:
    """A long body is no fault of the plan (#6319): the job asks the model once for a shorter text,
    with the length and the room, and the draft takes it. The proposal keeps the full text."""
    long_text, short_text = _text(1200), _text(300)
    model_fake.answer(make_stage_proposal(pull_request_body=long_text), BodyReply(text=short_text))

    plan = _plan(store, stage_repo)

    (change,) = plan.ready
    assert plan.failed == ()
    assert change.body.startswith(f"{short_text}\n\nPlans #{item}\n")
    assert len(change.body) <= 1000
    assert change.proposal.pull_request_body == long_text
    rewrite = model_fake.calls[1]
    assert rewrite.system_prompt == load_task_prompt(BODY_TASK)
    assert json.loads(rewrite.prompt) == {
        "text": long_text,
        "problems": [MESSAGES.roadmap.stage_body_long.format(length=1200, limit=_room(item))],
    }


@pytest.mark.usefixtures("openspec")
def test_a_body_that_fills_its_room_gets_no_rewrite(
    store: InMemoryRoadmapStore, item: int, stage_repo: StageRepo, model_fake: ModelFake
) -> None:
    text = _text(_room(item))
    model_fake.answer(make_stage_proposal(pull_request_body=text))

    plan = _plan(store, stage_repo)

    (change,) = plan.ready
    assert len(model_fake.calls) == 1
    assert change.body.startswith(f"{text}\n\nPlans #{item}\n")
    assert change.body.index(f"\n\nPlans #{item}\n") == 1000


@pytest.mark.usefixtures("openspec")
def test_a_shorter_text_still_over_its_room_goes_back_to_the_planner(
    store: InMemoryRoadmapStore, item: int, stage_repo: StageRepo, model_fake: ModelFake
) -> None:
    model_fake.answer(
        make_stage_proposal(pull_request_body=_text(1200)),
        BodyReply(text=_text(1100)),
        make_stage_proposal(),
    )

    plan = _plan(store, stage_repo)

    (change,) = plan.ready
    assert plan.failed == ()
    assert change.body.startswith("The job keeps every comment")
    assert "The limit is 1000" in _requests(model_fake)[2]["problem"]


@pytest.mark.usefixtures("openspec")
def test_a_shorter_text_with_a_closing_keyword_stops_the_item(
    store: InMemoryRoadmapStore, item: int, stage_repo: StageRepo, model_fake: ModelFake
) -> None:
    """The job checks the text that the draft body holds: a closing keyword in the shorter text
    stops the item as a closing keyword in the reply does (#6319)."""
    model_fake.answer(
        make_stage_proposal(pull_request_body=_text(1200)),
        BodyReply(text=f"Closes #12. {_text(300)}"),
        make_stage_proposal(),
    )

    plan = _plan(store, stage_repo)

    (failure,) = plan.failed
    assert plan.ready == ()
    assert (failure.number, failure.error) == (item, "RoadmapStageError")
    assert "closes" in failure.reason


def test_the_same_long_body_gets_one_rewrite_turn(
    store: InMemoryRoadmapStore,
    item: int,
    stage_repo: StageRepo,
    model_fake: ModelFake,
    openspec: OpenSpecFake,
) -> None:
    """A plan that comes back with the same long body uses the shorter text of the first turn, and
    the job makes no second rewrite call (#6319)."""
    openspec.script_sequence(VALIDATE, (1, "ERROR: a requirement has no scenario\n"), VALID)
    long_text, short_text = _text(1200), _text(300)
    reply = make_stage_proposal(pull_request_body=long_text)
    model_fake.answer(reply, BodyReply(text=short_text), reply)

    plan = _plan(store, stage_repo)

    (change,) = plan.ready
    assert change.body.startswith(f"{short_text}\n\nPlans #{item}\n")
    rewrite = load_task_prompt(BODY_TASK)
    assert [call.system_prompt == rewrite for call in model_fake.calls] == [False, True, False]


def _reply_with_security(security: object) -> str:
    """A reply as the model writes it: JSON, with the sample `security` replaced."""
    return json.dumps(make_stage_proposal().model_dump() | {"security": security})


@pytest.mark.usefixtures("openspec")
def test_a_null_security_reads_as_no_security_text(
    store: InMemoryRoadmapStore, item: int, stage_repo: StageRepo, model_fake: ModelFake
) -> None:
    """A model writes `null` for an optional text (#4129, #6319): the schema reads its default."""
    model_fake.answer(_reply_with_security(None))

    plan = _plan(store, stage_repo, model=model_fake.checking_replies())

    (change,) = plan.ready
    assert len(model_fake.sent) == 1
    assert change.proposal.security == ""


def test_a_null_kind_of_a_reference_reads_as_no_kind() -> None:
    proposal = make_stage_proposal(
        references=[{"path": "src/devops_cli/sample.py", "kind": None, "unchanged": False}]
    )

    assert [reference.kind for reference in proposal.references] == [""]


@pytest.mark.usefixtures("openspec")
def test_a_number_as_security_goes_back_to_the_model_once_with_the_field(
    store: InMemoryRoadmapStore, item: int, stage_repo: StageRepo, model_fake: ModelFake
) -> None:
    model_fake.answer(_reply_with_security(123), make_stage_proposal())

    plan = _plan(store, stage_repo, model=model_fake.checking_replies())

    assert len(model_fake.sent) == 2
    assert "security" in model_fake.sent[1].messages[-1].content
    assert len(plan.ready) == 1


@pytest.mark.usefixtures("openspec")
def test_a_reply_that_holds_a_secret_stops_the_item(
    store: InMemoryRoadmapStore, item: int, stage_repo: StageRepo, model_fake: ModelFake
) -> None:
    key = "ghp_" + "a1B2c3D4e5F6g7H8i9J0k1L2m3N4o5P6q7R8"
    model_fake.answer(make_stage_proposal(why=f"Issue #1 shows the key {key}."))

    plan = _plan(store, stage_repo)

    (failure,) = plan.failed
    assert "secret" in failure.reason
    assert key not in failure.reason


def test_a_model_call_that_fails_skips_its_item_and_plans_the_others(
    store: InMemoryRoadmapStore,
    item: int,
    stage_repo: StageRepo,
    model_fake: ModelFake,
    openspec: OpenSpecFake,
) -> None:
    second = seed_stageable(store, "fix(roadmap): the job drops a label")
    openspec.script_sequence(validate_args("2-the-job-drops-a-label"), VALID)
    model_fake.route_error(_about(item), AIClientError("the model is down"))
    model_fake.route(_about(second), make_stage_proposal())

    plan = _plan(store, stage_repo)

    assert [(f.number, f.error) for f in plan.failed] == [(item, "AIClientError")]
    assert [c.target.item.number for c in plan.ready] == [second]


@pytest.mark.usefixtures("openspec")
def test_rejected_credentials_stop_the_run(
    store: InMemoryRoadmapStore, item: int, stage_repo: StageRepo, model_fake: ModelFake
) -> None:
    model_fake.answer(AICredentialsError("rejected"))

    with pytest.raises(AICredentialsError) as raised:
        _plan(store, stage_repo)
    assert raised.value.error_code == "LLM_INFERENCE_ERROR"


def _reply_without(**update: Any) -> str:
    """A reply as the model writes it: JSON, with the sample group changed by `update`."""
    values = make_stage_proposal().model_dump()
    values["groups"][0] |= update
    return json.dumps(values)


@pytest.mark.usefixtures("openspec")
def test_a_group_with_no_changed_file_goes_back_to_the_model_with_the_violation(
    store: InMemoryRoadmapStore, item: int, stage_repo: StageRepo, model_fake: ModelFake
) -> None:
    model_fake.answer(_reply_without(changes=[]), make_stage_proposal())

    plan = _plan(store, stage_repo, model=model_fake.checking_replies())

    assert len(model_fake.sent) == 2
    assert "groups[0].changes" in model_fake.sent[1].messages[-1].content
    assert len(plan.ready) == 1


@pytest.mark.usefixtures("openspec")
def test_an_other_group_with_a_test_goes_back_to_the_model_with_the_problem(
    store: InMemoryRoadmapStore, item: int, stage_repo: StageRepo, model_fake: ModelFake
) -> None:
    model_fake.answer(_reply_without(kind="other"), make_stage_proposal())

    plan = _plan(store, stage_repo, model=model_fake.checking_replies())

    assert len(model_fake.sent) == 2
    assert "has the kind other, and it has a test" in model_fake.sent[1].messages[-1].content
    assert len(plan.ready) == 1


@pytest.mark.usefixtures("openspec")
def test_a_reply_with_a_blank_documentation_that_stays_blank_stops_the_item_after_one_return(
    store: InMemoryRoadmapStore, item: int, stage_repo: StageRepo, model_fake: ModelFake
) -> None:
    model_fake.answer(_reply_without(documentation=" "))

    plan = _plan(store, stage_repo, model=model_fake.checking_replies())

    (failure,) = plan.failed
    assert plan.ready == ()
    assert (failure.number, failure.error) == (item, "StructuredOutputValidationError")
    assert failure.reason == "1 schema violation(s)"
    assert len(model_fake.sent) == 2


def _reply_with_summary(summary: str) -> str:
    """A reply as the model writes it: JSON, with the sample summary replaced."""
    return json.dumps(make_stage_proposal().model_dump() | {"summary": summary})


@pytest.mark.usefixtures("openspec")
def test_a_summary_over_the_limit_goes_back_to_the_model_with_both_counts(
    store: InMemoryRoadmapStore, item: int, stage_repo: StageRepo, model_fake: ModelFake
) -> None:
    limit = stage_summary_limit()
    model_fake.answer(_reply_with_summary("a" * (limit + 1)), make_stage_proposal())

    plan = _plan(store, stage_repo, model=model_fake.checking_replies())

    sent = model_fake.sent[1].messages[-1].content
    assert f"{limit + 1} characters in the title, and the limit is {limit}" in sent
    assert len(plan.ready) == 1


@pytest.mark.usefixtures("openspec")
def test_a_summary_over_the_limit_twice_stops_that_item_and_the_run_goes_on(
    store: InMemoryRoadmapStore,
    item: int,
    stage_repo: StageRepo,
    model_fake: ModelFake,
    openspec: OpenSpecFake,
) -> None:
    second = seed_stageable(store, "fix(roadmap): the job drops a label")
    openspec.script_sequence(validate_args("2-the-job-drops-a-label"), VALID)
    too_long = _reply_with_summary("a" * (stage_summary_limit() + 1))
    model_fake.answer(too_long, too_long, make_stage_proposal())

    plan = _plan(store, stage_repo, model=model_fake.checking_replies())

    assert [(f.number, f.error) for f in plan.failed] == [(item, "StructuredOutputValidationError")]
    assert [c.target.item.number for c in plan.ready] == [second]


# ── The OpenSpec validation ───────────────────────────────────────────────────


def test_a_proposal_the_rules_refuse_goes_back_to_the_model_once(
    store: InMemoryRoadmapStore,
    item: int,
    stage_repo: StageRepo,
    model_fake: ModelFake,
    openspec: OpenSpecFake,
) -> None:
    model_fake.answer(make_stage_proposal(specs=[]), make_stage_proposal())

    plan = _plan(store, stage_repo)

    first, second = _requests(model_fake)
    assert "problem" not in first
    assert second["problem"] == "skip_specs is false, and the reply gives no spec delta."
    assert second["previous"]["specs"] == []
    assert len(plan.ready) == 1


def _naming(path: str, *, verify: str | None = None) -> StageProposal:
    """The sample proposal, with a second changed file `path` that no group creates."""
    group = make_stage_proposal().groups[0]
    update: dict[str, Any] = {"changes": [*group.changes, path]}
    if verify is not None:
        update["verify"] = verify
    return make_stage_proposal(groups=[group.model_copy(update=update)])


def test_a_path_that_the_commit_lacks_goes_back_with_the_file_of_the_same_name(
    store: InMemoryRoadmapStore,
    item: int,
    stage_repo: StageRepo,
    model_fake: ModelFake,
    openspec: OpenSpecFake,
) -> None:
    stage_repo.track({"tests/security/test_scanner_tool_executor.py": ""})
    model_fake.answer(_naming("tests/test_scanner_tool_executor.py"), make_stage_proposal())

    plan = _plan(store, stage_repo)

    first, second = _requests(model_fake)
    assert "problem" not in first
    assert "`tests/test_scanner_tool_executor.py`" in second["problem"]
    assert "`tests/security/test_scanner_tool_executor.py`" in second["problem"]
    assert len(plan.ready) == 1


def test_a_missing_path_after_the_last_return_stops_the_item(
    store: InMemoryRoadmapStore,
    item: int,
    stage_repo: StageRepo,
    model_fake: ModelFake,
    openspec: OpenSpecFake,
) -> None:
    stage_repo.track({"tests/security/test_scanner_tool_executor.py": ""})
    model_fake.answer(_naming("tests/test_scanner_tool_executor.py"))

    plan = _plan(store, stage_repo)

    (failure,) = plan.failed
    assert (plan.ready, plan.over_budget) == ((), ())
    assert (failure.number, failure.error) == (item, "RoadmapStageError")
    assert "`tests/security/test_scanner_tool_executor.py`" in failure.reason
    assert model_fake.call_count == 1 + 3


def test_a_path_in_a_verify_command_is_checked_and_a_created_path_passes(
    store: InMemoryRoadmapStore,
    item: int,
    stage_repo: StageRepo,
    model_fake: ModelFake,
    openspec: OpenSpecFake,
) -> None:
    naming = _naming(
        "src/devops_cli/sample.py", verify="uv run devops ci test tests/old/test_sample.py"
    )
    group = naming.groups[0].model_copy(
        update={"test": "Run `tests/old/test_sample.py` for the changed path"}
    )
    model_fake.answer(make_stage_proposal(groups=[group]), make_stage_proposal())

    plan = _plan(store, stage_repo)

    problem = _requests(model_fake)[1]["problem"]
    assert "`tests/old/test_sample.py`" in problem
    assert "`tests/test_sample.py`" not in problem
    assert len(plan.ready) == 1


@pytest.mark.usefixtures("openspec")
def test_a_split_reply_with_a_missing_path_goes_back_to_the_model_once(
    store: InMemoryRoadmapStore, item: int, stage_repo: StageRepo, model_fake: ModelFake
) -> None:
    heavy = heavy_group(stage_repo)
    lost = heavy.model_copy(
        update={"title": "Lost", **NO_FILES, "reads": ["src/devops_cli/old.py"]}
    )
    model_fake.answer(
        make_stage_proposal(groups=[heavy]),
        StageSplit(groups=[lost]),
        make_stage_proposal(),
    )

    plan = _plan(store, stage_repo, step_tokens=6000)

    assert "`src/devops_cli/old.py`" in _requests(model_fake)[2]["problem"]
    assert model_fake.call_count == 3
    assert len(plan.ready) == 1


OPEN_CREATED = "src/devops_cli/roadmap/open_module.py"


def _open_plan_creating(path: str) -> str:
    """The tasks of an open item's plan that marks `path` as created."""
    return (
        "# Tasks\n\n## 1. The module\n\n"
        f"Reads: `src/devops_cli/shout.py`. Changes: `{path}` (new).\n\n"
        f"- [ ] Add `{path}`\n"
        "  - Verification: `$ uv run devops ci test tests/roadmap/test_roadmap_stage_constants.py`\n"
    )


@pytest.mark.usefixtures("openspec")
def test_a_split_reply_that_creates_a_path_an_open_plan_creates_goes_back_to_the_model_once(
    store: InMemoryRoadmapStore, item: int, stage_repo: StageRepo, model_fake: ModelFake
) -> None:
    """A split reply is a plan too: a group that creates a path which an open plan creates goes
    back to the model once, as a first reply does (#3418)."""
    open_item = store.seed_issue(
        "fix(roadmap): the open item",
        labels=("type/bug",),
        fields={ItemField.STATUS: "Planned", ItemField.PRIORITY: "P1-High"},
    )
    merge_plan(stage_repo, open_item, tasks=_open_plan_creating(OPEN_CREATED))
    heavy = heavy_group(stage_repo)
    shared = StageGroup.model_validate(
        {
            **make_stage_proposal().groups[0].model_dump(),
            "title": "Shared",
            "kind": "other",
            "test": None,
            "reads": [],
            "changes": [OPEN_CREATED],
            "creates": [OPEN_CREATED],
            "creates_lines": {OPEN_CREATED: 10},
            "implementation": "Keep the last comment",
            "verify": "uv run devops ci docs",
        }
    )
    model_fake.answer(
        make_stage_proposal(groups=[heavy]),
        StageSplit(groups=[shared]),
        make_stage_proposal(),
    )

    plan = _plan(store, stage_repo, step_tokens=6000)

    assert OPEN_CREATED in _requests(model_fake)[2]["problem"]
    assert model_fake.call_count == 3
    assert [g.group.title for g in plan.ready[0].groups] == ["Keep the last comment"]


@pytest.mark.usefixtures("openspec")
@pytest.mark.parametrize(
    "verify",
    [
        "uv run pytest tests/test_x.py",
        "uv run devops ci test tests/x.py` and `git push origin HEAD",
    ],
)
def test_a_split_group_with_a_verify_command_of_a_wrong_form_goes_back_to_the_model_once(
    store: InMemoryRoadmapStore,
    item: int,
    stage_repo: StageRepo,
    model_fake: ModelFake,
    verify: str,
) -> None:
    heavy = heavy_group(stage_repo)
    bad = heavy.model_copy(update={"title": "Bad", **NO_FILES, "verify": verify})
    model_fake.answer(
        make_stage_proposal(groups=[heavy]),
        StageSplit(groups=[bad]),
        make_stage_proposal(),
    )

    plan = _plan(store, stage_repo, step_tokens=6000)

    assert "`verify` command" in _requests(model_fake)[2]["problem"]
    assert model_fake.call_count == 3
    assert len(plan.ready) == 1


def test_a_failed_validation_goes_back_to_the_model_once(
    store: InMemoryRoadmapStore,
    item: int,
    stage_repo: StageRepo,
    model_fake: ModelFake,
    openspec: OpenSpecFake,
) -> None:
    openspec.script_sequence(VALIDATE, (1, "ERROR: a requirement has no scenario\n"), VALID)
    model_fake.answer(make_stage_proposal())

    plan = _plan(store, stage_repo)

    assert "a requirement has no scenario" in _requests(model_fake)[1]["problem"]
    assert len(plan.ready) == 1
    assert model_fake.call_count == 2
    assert [call.argv for call in openspec.calls if call.argv[0] == "validate"] == [
        VALIDATE,
        VALIDATE,
    ]


def test_a_failed_validation_after_the_last_return_stops_the_item(
    store: InMemoryRoadmapStore,
    item: int,
    stage_repo: StageRepo,
    model_fake: ModelFake,
    openspec: OpenSpecFake,
) -> None:
    """Each failed validation differs from the one before it, so the reply also gets the one
    extra return of the item (#4851), and the failure after it stops the item."""
    openspec.script_sequence(
        VALIDATE,
        (1, "ERROR: first\n"),
        (1, "ERROR: second\n"),
        (1, "ERROR: third\n"),
        (1, "ERROR: fourth\n"),
        (1, "ERROR: last\n"),
    )
    model_fake.answer(make_stage_proposal())

    plan = _plan(store, stage_repo)

    (failure,) = plan.failed
    assert plan.ready == ()
    assert model_fake.call_count == 1 + 3 + DEFAULT_ROADMAP_STAGE_GATE_RETURN_EXTENSIONS
    assert MESSAGES.roadmap.stage_gate_stop_used in failure.reason
    assert "ERROR: last" in failure.reason
    assert "ERROR: first" not in failure.reason


def test_a_note_of_openspec_on_a_valid_change_goes_back_to_the_model_once(
    store: InMemoryRoadmapStore,
    item: int,
    stage_repo: StageRepo,
    model_fake: ModelFake,
    openspec: OpenSpecFake,
) -> None:
    refusal = 'cap-a MODIFIED failed for header "### Requirement: Invented name" - not found'
    openspec.script_sequence(
        VALIDATE,
        (0, validation_report(("INFO", f"Archive would refuse this delta: {refusal}"))),
        VALID,
    )
    model_fake.answer(make_stage_proposal())

    plan = _plan(store, stage_repo)

    assert refusal in _requests(model_fake)[1]["problem"]
    assert len(plan.ready) == 1
    assert model_fake.call_count == 2


def test_the_note_that_a_change_sets_skip_specs_is_no_problem(
    stage_repo: StageRepo, openspec_fake: OpenSpecFake
) -> None:
    note = (
        "skip_specs is set in .openspec.yaml: change declares no spec-level behavior changes, "
        "zero deltas accepted"
    )
    openspec_fake.script(VALIDATE, 0, validation_report(("INFO", note)))

    with isolated_openspec() as tool:
        problem = validate_change(tool, stage_repo.clone, CHANGE, {})

    assert problem is None


@pytest.mark.parametrize("capability", ["comment-thread", "area/comment-thread"])
def test_the_validation_sees_the_base_spec_of_a_flat_or_a_nested_capability(
    stage_repo: StageRepo, openspec_fake: OpenSpecFake, capability: str
) -> None:
    base = f"openspec/specs/{capability}/spec.md"
    stage_repo.track({base: BASE_SPEC})
    seen: list[bool] = []
    openspec_fake.script(
        VALIDATE, 0, VALID_REPORT, effect=lambda cwd: seen.append((cwd / base).is_file())
    )
    delta = f"openspec/changes/{CHANGE}/specs/{capability}/spec.md"

    with isolated_openspec() as tool:
        problem = validate_change(
            tool, stage_repo.clone, CHANGE, {delta: "## ADDED Requirements\n"}
        )

    assert (problem, seen) == (None, [True])


def test_another_note_of_openspec_stays_a_problem_next_to_the_skip_specs_note(
    stage_repo: StageRepo, openspec_fake: OpenSpecFake
) -> None:
    refusal = "Archive would refuse this delta"
    note = (
        "skip_specs is set in .openspec.yaml: change declares no spec-level behavior changes, "
        "zero deltas accepted"
    )
    openspec_fake.script(VALIDATE, 0, validation_report(("INFO", note), ("INFO", refusal)))

    with isolated_openspec() as tool:
        problem = validate_change(tool, stage_repo.clone, CHANGE, {})

    assert problem is not None
    assert refusal in problem
    assert "skip_specs" not in problem


def test_a_validation_that_times_out_fails_its_item_and_the_others_are_planned(
    store: InMemoryRoadmapStore,
    item: int,
    stage_repo: StageRepo,
    model_fake: ModelFake,
    openspec: OpenSpecFake,
) -> None:
    second = seed_stageable(store, "fix(roadmap): the job drops a label")
    openspec.hang(VALIDATE)
    openspec.script_sequence(validate_args("2-the-job-drops-a-label"), VALID)
    model_fake.answer(make_stage_proposal())

    plan = _plan(store, stage_repo)

    (failure,) = plan.failed
    assert (failure.number, failure.error) == (item, "ToolExecutionError")
    assert [change.target.item.number for change in plan.ready] == [second]


def test_without_the_openspec_binary_the_plan_says_it_did_not_validate(
    store: InMemoryRoadmapStore,
    item: int,
    stage_repo: StageRepo,
    model_fake: ModelFake,
    openspec_fake: OpenSpecFake,
) -> None:
    openspec_fake.installed = False
    model_fake.answer(make_stage_proposal())

    plan = _plan(store, stage_repo)

    assert [change.validated for change in plan.ready] == [False]
    assert openspec_fake.calls == []


# ── The held rule and the real tool ───────────────────────────────────────────


def test_the_clone_tells_who_holds_an_issue(stage_repo: StageRepo, tmp_path: Path) -> None:
    stage_repo.push_branch("fix/7-pushed-work")
    run_git(
        stage_repo.clone, "worktree", "add", "-q", "-b", "feat/8-local-work", str(tmp_path / "w")
    )

    heads = read_remote_heads(stage_repo.clone)

    assert (
        issue_holder(stage_repo.clone, 7, heads)
        == "Issue 7 is held by a pushed branch: origin/fix/7-pushed-work."
    )
    assert "feat/8-local-work" in (issue_holder(stage_repo.clone, 8, heads) or "")
    assert issue_holder(stage_repo.clone, 9, heads) is None


@pytest.mark.live("openspec")
def test_the_files_of_a_plan_pass_openspec_validate(tmp_path: Path) -> None:
    files = render_change(
        "1-the-job-drops-a-comment", make_stage_proposal(), [], created=TODAY.date()
    )
    for path, text in files.items():
        (tmp_path / path).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / path).write_text(text, encoding="utf-8")

    with isolated_openspec() as tool:
        run = tool.run(["validate", "1-the-job-drops-a-comment", "--strict"], tmp_path)

    assert (run.returncode, run.stderr) == (0, "")


@pytest.mark.live("openspec")
def test_the_pinned_openspec_gives_no_problem_for_a_skip_specs_change(tmp_path: Path) -> None:
    proposal = make_stage_proposal(skip_specs=True, specs=[])
    files = render_change(CHANGE, proposal, [], created=TODAY.date())

    with isolated_openspec() as tool:
        problem = validate_change(tool, tmp_path, CHANGE, files)

    assert problem is None


@pytest.mark.live("openspec")
@pytest.mark.parametrize(
    ("heading", "name", "expected"),
    [
        ("MODIFIED", "Invented name", "Invented name"),
        ("MODIFIED", "Real name", None),
        ("ADDED", "Fresh name", None),
    ],
)
def test_openspec_refuses_a_modified_requirement_that_the_base_spec_lacks(
    tmp_path: Path, heading: str, name: str, expected: str | None
) -> None:
    source = tmp_path / "source"
    base = source / "openspec" / "specs" / "cap-a" / "spec.md"
    base.parent.mkdir(parents=True)
    base.write_text(
        "## Purpose\nThe base spec of a capability, long enough to pass.\n\n## Requirements\n\n"
        "### Requirement: Real name\nThe system SHALL do a thing.\n\n#### Scenario: Thing\n"
        "- **WHEN** a\n- **THEN** b\n",
        encoding="utf-8",
    )
    files = {
        "openspec/config.yaml": "schema: spec-driven\n",
        "openspec/changes/2-x/proposal.md": (
            "## Why\nBecause.\n\n## What Changes\n- A change.\n\n## Capabilities\n\n"
            "### Modified Capabilities\n- `cap-a`: x\n\n## Impact\n- None.\n"
        ),
        "openspec/changes/2-x/specs/cap-a/spec.md": (
            f"## {heading} Requirements\n\n### Requirement: {name}\nThe system SHALL act.\n\n"
            "#### Scenario: Thing\n- **WHEN** a\n- **THEN** b\n"
        ),
    }

    with isolated_openspec() as tool:
        problem = validate_change(tool, source, "2-x", files)

    if expected is None:
        assert problem is None
    else:
        assert problem is not None
        assert expected in problem


# ── The toolbox (#3037) ───────────────────────────────────────────────────────


def _prompts(script: Script) -> list[dict[str, Any]]:
    """The request of each plan run of a scripted model, in order, as the planner sent it."""
    found: list[str] = []
    for messages in script.seen:
        first = messages[0]
        assert isinstance(first, ModelRequest)
        text = next(p.content for p in first.parts if isinstance(p, UserPromptPart))
        if str(text) not in found:
            found.append(str(text))
    return [json.loads(text) for text in found]


def _toolbox_plan(
    store: InMemoryRoadmapStore, repo: StageRepo, script: Script, **options: Any
) -> StagePlan:
    return plan_stage(
        store,
        repo=STAGE_REPO,
        source=repo.clone,
        filters=parse_filters(()),
        model=ToolboxModel(script.model()),
        **options,
    )


@pytest.mark.usefixtures("model_fake")
def test_the_toolbox_planner_reads_a_file_and_then_gives_its_plan(
    store: InMemoryRoadmapStore, item: int, stage_repo: StageRepo, openspec: OpenSpecFake
) -> None:
    script = Script(call("read_file", path="src/devops_cli/sample.py"), make_stage_proposal())

    plan = _toolbox_plan(store, stage_repo, script)

    assert (len(plan.ready), script.tool_returns()[0].splitlines()[0]) == (
        1,
        "1: def keep(comments):",
    )


@pytest.mark.usefixtures("model_fake")
def test_the_toolbox_planner_reads_an_issue_of_the_repository_on_github(
    store: InMemoryRoadmapStore,
    item: int,
    stage_repo: StageRepo,
    openspec: OpenSpecFake,
    github_api: GitHubApiFake,
) -> None:
    github_api.route(
        "GET",
        f"/repos/{STAGE_REPO}/issues/3207",
        github_json(
            {
                "number": 3207,
                "title": "feat: park #3060",
                "state": "open",
                "body": "Parks.",
                "author_association": "OWNER",
            }
        ),
    )
    script = Script(call("read_issue", number=3207), make_stage_proposal())

    plan = _toolbox_plan(store, stage_repo, script)

    assert (len(plan.ready), script.tool_returns()[0].splitlines()[1]) == (
        1,
        "#3207 issue, open: feat: park #3060",
    )


@pytest.mark.usefixtures("model_fake")
def test_the_base_toolset_gives_the_planner_no_github_tool(
    store: InMemoryRoadmapStore,
    item: int,
    stage_repo: StageRepo,
    openspec: OpenSpecFake,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("DEVOPS_CLI_ROADMAP_STAGE_TOOLSET", "base")
    settings.reset_settings_cache()
    script = Script(call("read_file", path="src/devops_cli/sample.py"), make_stage_proposal())

    _toolbox_plan(store, stage_repo, script)

    assert not {"read_issue", "find_issues", "references"} & set(script.tools_offered[0])


@pytest.mark.usefixtures("model_fake")
def test_a_toolbox_plan_with_a_missing_path_goes_back_to_the_model_once(
    store: InMemoryRoadmapStore, item: int, stage_repo: StageRepo, openspec: OpenSpecFake
) -> None:
    stage_repo.track({"tests/security/test_scanner_tool_executor.py": ""})
    script = Script(_naming("tests/test_scanner_tool_executor.py"), make_stage_proposal())

    plan = _toolbox_plan(store, stage_repo, script)

    first, second = _prompts(script)
    assert "problem" not in first
    assert "`tests/security/test_scanner_tool_executor.py`" in second["problem"]
    assert len(plan.ready) == 1


@pytest.mark.usefixtures("model_fake")
def test_a_second_toolbox_plan_with_a_missing_path_stops_the_item(
    store: InMemoryRoadmapStore, item: int, stage_repo: StageRepo, openspec: OpenSpecFake
) -> None:
    stage_repo.track({"tests/security/test_scanner_tool_executor.py": ""})
    script = Script(_naming("tests/test_scanner_tool_executor.py"))

    plan = _toolbox_plan(store, stage_repo, script)

    (failure,) = plan.failed
    assert (plan.ready, failure.error) == ((), "RoadmapStageError")
    assert "`tests/security/test_scanner_tool_executor.py`" in failure.reason


def test_a_plan_run_that_spends_its_budget_fails_its_item_and_the_others_are_planned(
    store: InMemoryRoadmapStore,
    item: int,
    stage_repo: StageRepo,
    model_fake: ModelFake,
    openspec: OpenSpecFake,
) -> None:
    second = seed_stageable(store, "fix(roadmap): the job drops a label")
    openspec.script_sequence(validate_args("2-the-job-drops-a-label"), VALID)
    read = ToolCallPart("read_file", {"path": "src/devops_cli/sample.py"})

    def reply(messages: list[ModelMessage]) -> Any:
        first = messages[0]
        assert isinstance(first, ModelRequest)
        text = next(str(p.content) for p in first.parts if isinstance(p, UserPromptPart))
        if json.loads(text)["number"] == item:
            return ModelResponse(parts=[read] * (DEFAULT_ROADMAP_STAGE_MAX_TOOL_CALLS + 1))
        return make_stage_proposal()

    plan = _toolbox_plan(store, stage_repo, Script(reply))

    (failure,) = plan.failed
    assert (failure.number, failure.error, "tool_calls_limit" in failure.reason) == (
        item,
        "RoadmapStageError",
        True,
    )
    assert [c.target.item.number for c in plan.ready] == [second]


def test_without_an_investigator_the_planner_makes_the_one_call_and_has_no_trace(
    store: InMemoryRoadmapStore,
    item: int,
    stage_repo: StageRepo,
    model_fake: ModelFake,
    openspec: OpenSpecFake,
) -> None:
    model_fake.answer(make_stage_proposal())

    plan = _plan(store, stage_repo)

    assert (model_fake.call_count, len(plan.ready)) == (1, 1)


@pytest.mark.usefixtures("model_fake")
def test_plan_item_plans_with_a_toolbox_client(
    store: InMemoryRoadmapStore, item: int, stage_repo: StageRepo, openspec: OpenSpecFake
) -> None:
    script = Script(call("list_files", directory="src"), make_stage_proposal())
    target = store.item(item)
    assert target is not None
    sha = stage_repo.git("rev-parse", "HEAD")
    client = ToolboxClient(script.model(), cast("StageClient", object()), stage_repo.clone, sha)

    planned = plan_item(target, client=client, checkout=stage_repo.clone, sha=sha)

    assert script.tool_returns()[0] == "src/devops_cli"
    assert type(planned) is StagedChange


def test_the_citation_reader_returns_the_text_at_the_staged_commit(stage_repo: StageRepo) -> None:
    stage_repo.track({"src/devops_cli/cited.py": "def staged(): pass\n"})
    sha = stage_repo.git("rev-parse", "HEAD")
    (stage_repo.clone / "src/devops_cli/cited.py").write_text("def worktree(): pass\n")

    assert _read_staged_file(stage_repo.clone, sha, "src/devops_cli/cited.py") == (
        "def staged(): pass\n"
    )
    assert _read_staged_file(stage_repo.clone, sha, "src/devops_cli/absent.py") is None


def test_a_toolbox_plan_of_a_checkout_with_a_change_fails_before_any_model_call(
    store: InMemoryRoadmapStore, item: int, stage_repo: StageRepo, openspec: OpenSpecFake
) -> None:
    script = Script(make_stage_proposal())
    (stage_repo.clone / "src" / "devops_cli" / "sample.py").write_text("changed = 1\n")

    with pytest.raises(RoadmapStageError, match="changes that are not committed"):
        _toolbox_plan(store, stage_repo, script)

    assert script.seen == []


# ── The spec delta that the change does not need (#3013) ──────────────────────

NO_SPEC_PATHS = (
    "tests/test_sample.py",
    ".github/workflows/ci.yml",
    "docs/TESTING.md",
    "openspec/config.yaml",
)
NO_SPEC_PROBLEM = (
    "skip_specs is false, and every path in `changes` is under tests/, .github/workflows/, "
    "docs/, openspec/ or src/devops_cli/ai/knowledge_base/. These paths need no spec delta. Set "
    "skip_specs to true and give no specs."
)


def _changed(title: str, *paths: str) -> StageGroup:
    """A group that changes only `paths`: a behavior group when one is source code, else an other
    group that a command proves. Each group states its own work, as a plan states the work of a
    task once (#3456). A task names each test file that the group changes, so the step packs it
    (#4725)."""
    named = ", ".join(f"`{path}`" for path in paths)
    implementation = (
        f"Update `test_sample` in {named} for the {title.lower()} change"
        if all(path.startswith("tests/") for path in paths)
        else f"Keep the {title.lower()} comment in `src/devops_cli/sample.py`"
    )
    update: dict[str, Any] = {
        "title": title,
        "implementation": implementation,
        "changes": list(paths),
        "creates": [],
        "creates_lines": {},
        "reads": [],
    }
    if not any(path.startswith("src/") for path in paths):
        update |= {"kind": "other", "test": None, "verify": "uv run devops ci docs"}
    return StageGroup.model_validate({**make_stage_proposal().groups[0].model_dump(), **update})


def _tree(*paths: str) -> StagedTree:
    """The files of the sample commit and `paths`, which the text of the sample group names."""
    return StagedTree([*SAMPLE_TREE.files, *paths])


def _changing(*paths: str) -> StageProposal:
    """The sample proposal, with one group that changes only `paths`."""
    return make_stage_proposal(
        groups=[_changed("Change the paths", *paths)],
        what_changes=[f"`{path}` changes." for path in paths],
    )


@pytest.mark.parametrize("path", NO_SPEC_PATHS)
def test_a_spec_delta_on_a_change_of_tests_workflows_documents_or_plans_is_refused(
    path: str,
) -> None:
    assert check_proposal(_changing(path), [], _tree(path), registry=()) == [NO_SPEC_PROBLEM]


def test_a_spec_delta_on_every_path_of_every_group_that_needs_none_is_refused() -> None:
    proposal = make_stage_proposal(
        groups=[_changed("First", NO_SPEC_PATHS[0]), _changed("Second", NO_SPEC_PATHS[2])],
        what_changes=[f"`{path}` changes." for path in (NO_SPEC_PATHS[0], NO_SPEC_PATHS[2])],
    )

    assert check_proposal(proposal, [], _tree(*NO_SPEC_PATHS), registry=()) == [NO_SPEC_PROBLEM]


def test_a_spec_delta_stays_when_one_changed_path_is_source_code() -> None:
    paths = ("tests/test_sample.py", "src/devops_cli/sample.py")

    assert check_proposal(_changing(*paths), [], _tree(*paths), registry=()) == []


def test_a_change_with_no_spec_delta_on_test_paths_is_accepted() -> None:
    proposal = _changing(NO_SPEC_PATHS[0]).model_copy(update={"skip_specs": True, "specs": []})

    assert check_proposal(proposal, [], _tree(*NO_SPEC_PATHS), registry=()) == []


# ── The evidence of a negative search (#3410) ────────────────────────────────

NO_HIT = "! git grep -n -F devops_cli.roadmap.stage_missing src/ tests/"
BARE = "! git grep -n -F devops_cli.roadmap.stage src/ tests/"
DOTTED = "! git grep -n -F devops_cli.roadmap.stage_ src/ tests/"
STAGE_PACKAGE = "src/devops_cli/roadmap/stage/ready.py"
STAGE_OLD = "src/devops_cli/roadmap/stage.py"


def _move_plan(verify: str) -> StageProposal:
    """A plan that moves the staged stage module into the package `stage/`."""
    base = make_stage_proposal().groups[0].model_dump()
    group = StageGroup.model_validate(
        {
            **base,
            "title": "Move the stage modules",
            "kind": "other",
            "test": None,
            "reads": [],
            "changes": [STAGE_OLD, STAGE_PACKAGE],
            "creates": [STAGE_PACKAGE],
            "creates_lines": {STAGE_PACKAGE: 10},
            "implementation": "Move every module of the stage prefix into the stage package",
            "verify": verify,
        }
    )
    return make_stage_proposal(
        groups=[group],
        what_changes=[f"`{path}` changes." for path in (STAGE_OLD, STAGE_PACKAGE)],
    )


def _search_problems(proposal: StageProposal, evidence: Any) -> list[str]:
    tree = StagedTree([STAGE_OLD, "tests/test_sample.py"])
    return check_proposal(
        proposal,
        ["comment-thread"],
        tree,
        search_evidence=evidence,
        registry=(),
    )


def test_check_proposal_refuses_a_literal_with_no_recorded_hit() -> None:
    problems = _search_problems(_move_plan(NO_HIT), {"devops_cli.roadmap.stage_": ()})

    assert any("already passes before the change and proves nothing" in p for p in problems)
    assert any(NO_HIT in problem for problem in problems)


def test_check_proposal_refuses_a_literal_that_a_created_source_path_keeps() -> None:
    problems = _search_problems(_move_plan(BARE), {"devops_cli.roadmap.stage": (STAGE_OLD,)})

    assert any("can never pass on the produced tree" in p for p in problems)
    assert any(STAGE_PACKAGE in problem for problem in problems)


def test_check_proposal_accepts_a_recorded_hit_that_survives_the_change() -> None:
    assert _search_problems(_move_plan(DOTTED), {"devops_cli.roadmap.stage_": (STAGE_OLD,)}) == []


E_MOVE = (
    "! git grep -n -e devops_cli.roadmap.stage_ready -e devops_cli.roadmap.stage -- src/ tests/"
)


def test_a_move_group_checks_each_e_literal() -> None:
    evidence = {
        "devops_cli.roadmap.stage_ready": (STAGE_OLD,),
        "devops_cli.roadmap.stage": (STAGE_OLD,),
    }

    assert _search_problems(_move_plan(E_MOVE), evidence) == [
        f"Group 1 gives the `verify` command `{E_MOVE}` for the moved prefix `stage`, and its "
        "literal `devops_cli.roadmap.stage` names one module of the moved prefix. Search the "
        "dotted prefix, such as `devops_cli.roadmap.stage_`, so the check covers every module.",
        f"Group 1 gives the `verify` command `{E_MOVE}` with the literal "
        f"`devops_cli.roadmap.stage`, and the plan creates `{STAGE_PACKAGE}`, whose import path "
        "`devops_cli.roadmap.stage.ready` contains the literal. The search can never pass on the "
        "produced tree. Search a name that the plan does not keep.",
    ]


# ── The requirement that the base spec already has (#3013) ────────────────────

DUPLICATE_PROBLEM = (
    "The requirement The job keeps every comment is in the added requirements of comment-thread, "
    "and openspec/specs/comment-thread/spec.md already has it. Change it with modified, or give "
    "the new requirement another name."
)


def test_an_added_requirement_that_the_base_spec_has_is_refused() -> None:
    base = {"comment-thread": ["The job keeps every comment", "Another requirement"]}

    problems = check_proposal(
        make_stage_proposal(), ["comment-thread"], SAMPLE_TREE, requirements=base, registry=()
    )

    assert problems == [DUPLICATE_PROBLEM]


def test_an_added_requirement_is_compared_with_its_own_capability_by_name() -> None:
    base = {"comment-thread": ["A new name"], "other": ["The job keeps every comment"]}

    problems = check_proposal(
        make_stage_proposal(),
        ["comment-thread", "other"],
        SAMPLE_TREE,
        requirements=base,
        registry=(),
    )

    assert problems == []


def test_a_modified_requirement_may_keep_the_name_the_base_spec_has() -> None:
    spec = make_stage_proposal().specs[0]
    moved = spec.model_copy(update={"modified": spec.added, "added": []})
    base = {"comment-thread": ["The job keeps every comment"]}

    problems = check_proposal(
        make_stage_proposal(specs=[moved]),
        ["comment-thread"],
        SAMPLE_TREE,
        requirements=base,
        registry=(),
    )

    assert problems == []


BASE_SPEC = """# comment-thread Specification

## Purpose
Keeps every comment of a thread when the job reads it, so a later step sees the whole thread.

## Requirements

### Requirement: The job keeps every comment
The job SHALL keep every comment.

#### Scenario: One comment
- **WHEN** a thread has one comment
- **THEN** the job keeps it

### Requirement: The job orders comments
The job SHALL order comments by time.

#### Scenario: Two comments
- **WHEN** a thread has two comments
- **THEN** the older comes first
"""


def _renamed_spec() -> StageSpec:
    """The sample spec delta for the existing capability, with a requirement name that is new."""
    spec = make_stage_proposal().specs[0]
    renamed = spec.added[0].model_copy(update={"name": "The job drops no comment"})
    return spec.model_copy(update={"purpose": None, "added": [renamed]})


@pytest.mark.usefixtures("openspec")
def test_the_model_reads_the_purpose_and_the_requirement_names_of_each_capability(
    store: InMemoryRoadmapStore, item: int, stage_repo: StageRepo, model_fake: ModelFake
) -> None:
    stage_repo.track({"openspec/specs/comment-thread/spec.md": BASE_SPEC})
    model_fake.answer(make_stage_proposal(specs=[_renamed_spec()]))

    _plan(store, stage_repo)

    (request,) = _requests(model_fake)
    assert request["capabilities"] == [
        {
            "name": "comment-thread",
            "purpose": (
                "Keeps every comment of a thread when the job reads it, so a later step sees "
                "the whole thread."
            ),
            "requirements": ["The job keeps every comment", "The job orders comments"],
        },
        {"name": "roadmap-refine", "purpose": "", "requirements": []},
    ]


def test_a_duplicate_requirement_goes_back_to_the_model_with_the_problem(
    store: InMemoryRoadmapStore,
    item: int,
    stage_repo: StageRepo,
    model_fake: ModelFake,
    openspec: OpenSpecFake,
) -> None:
    stage_repo.track({"openspec/specs/comment-thread/spec.md": BASE_SPEC})
    duplicate = make_stage_proposal().specs[0].model_copy(update={"purpose": None})
    model_fake.answer(
        make_stage_proposal(specs=[duplicate]), make_stage_proposal(specs=[_renamed_spec()])
    )

    plan = _plan(store, stage_repo)

    first, second = _requests(model_fake)
    assert "problem" not in first
    assert second["problem"] == DUPLICATE_PROBLEM
    assert len(plan.ready) == 1


def test_a_spec_delta_on_test_paths_goes_back_to_the_model_with_the_problem(
    store: InMemoryRoadmapStore,
    item: int,
    stage_repo: StageRepo,
    model_fake: ModelFake,
    openspec: OpenSpecFake,
) -> None:
    stage_repo.track({"tests/test_sample.py": ""})
    fixed = _changing("tests/test_sample.py").model_copy(update={"skip_specs": True, "specs": []})
    model_fake.answer(_changing("tests/test_sample.py"), fixed)

    plan = _plan(store, stage_repo)

    first, second = _requests(model_fake)
    assert "problem" not in first
    assert NO_SPEC_PROBLEM in second["problem"]
    assert len(plan.ready) == 1


# ── A base requirement that names a removed command (#3287) ───────────────────

INTAKE_EVAL = "devops roadmap intake-eval"
STALE_COMMAND_REQUIREMENT = "The intake-eval command runs each case"
STALE_COMMAND_SPEC = (
    "# comment-thread Specification\n\n## Purpose\n"
    "Keeps every comment of a thread when the job reads it, so a later step sees the whole "
    "thread.\n\n## Requirements\n\n"
    f"### Requirement: {STALE_COMMAND_REQUIREMENT}\n"
    f"`{INTAKE_EVAL}` SHALL run each case of the folder.\n\n"
    "#### Scenario: One case\n- **WHEN** the command runs\n- **THEN** it runs the case\n"
)


def _scenarios() -> list[dict[str, str]]:
    """The one scenario of each requirement of the sample spec delta."""
    return [{"name": "The case", "when": "the command runs", "then": "the case runs"}]


def _removal_delta(*, modified: bool = False) -> dict[str, Any]:
    """The delta of the known capability `comment-thread` of a plan that removes the command
    `devops roadmap intake-eval`: the removal, and the base requirement that names the command in
    `modified` when `modified` is set."""
    rewritten = {
        "name": STALE_COMMAND_REQUIREMENT,
        "text": "The `devops roadmap eval intake` command SHALL run each case.",
        "scenarios": _scenarios(),
    }
    return {
        "capability": "comment-thread",
        "added": [
            {
                "name": "The old command is gone",
                "text": f"The `{INTAKE_EVAL}` command MUST NOT exist.",
                "scenarios": _scenarios(),
            }
        ],
        "modified": [rewritten] if modified else [],
    }


def test_a_base_requirement_that_names_a_removed_command_goes_back_to_the_model(
    store: InMemoryRoadmapStore,
    item: int,
    stage_repo: StageRepo,
    model_fake: ModelFake,
    openspec: OpenSpecFake,
) -> None:
    stage_repo.track({"openspec/specs/comment-thread/spec.md": STALE_COMMAND_SPEC})
    base = {
        "requirements": [
            {
                "name": STALE_COMMAND_REQUIREMENT,
                "text": "SHALL run each case.",
                "scenarios": [
                    {
                        "name": "One case",
                        "rawText": "- **WHEN** the command runs\n- **THEN** it runs the case",
                    }
                ],
            }
        ]
    }
    openspec.script_sequence(
        ("show", "comment-thread", "--type", "spec", "--json"), (0, json.dumps(base))
    )
    model_fake.answer(
        make_stage_proposal(specs=[_removal_delta()]),
        make_stage_proposal(specs=[_removal_delta(modified=True)]),
    )

    plan = _plan(store, stage_repo)

    calls = _requests(model_fake)
    assert len(calls) == 2
    assert "problem" not in calls[0]
    problem = calls[1]["problem"]
    assert INTAKE_EVAL in problem
    assert STALE_COMMAND_REQUIREMENT in problem
    assert len(plan.ready) == 1


# ── The criteria (#3019) ──────────────────────────────────────────────────────

THREE_CRITERIA = (
    "The job drops a comment.\n\n### Acceptance criteria\n\n"
    "- [ ] First criterion.\n- [ ] Second criterion.\n- [ ] Third criterion.\n"
)
MISSING_THIRD = (
    'The issue lists the acceptance criterion "Third criterion.", and `criteria` has no entry '
    "with this text. Add an entry that copies the text, with the number of the group that "
    "delivers it or pending-person and a reason."
)


def _mapping(*texts: str, group: int | str = 1) -> list[dict[str, object]]:
    reason = "A person decides." if group == "pending-person" else None
    return [{"criterion": text, "group": group, "reason": reason} for text in texts]


def test_a_reply_that_maps_two_of_three_criteria_is_refused() -> None:
    proposal = make_stage_proposal(criteria=_mapping("First criterion.", "Second criterion."))

    problems = check_proposal(
        proposal, ["comment-thread"], SAMPLE_TREE, issue_body=THREE_CRITERIA, registry=()
    )

    assert problems == [MISSING_THIRD]


def test_a_reply_that_maps_three_criteria_is_accepted() -> None:
    proposal = make_stage_proposal(
        criteria=_mapping("First criterion.", "Second criterion.", "Third criterion.")
    )

    assert (
        check_proposal(
            proposal, ["comment-thread"], SAMPLE_TREE, issue_body=THREE_CRITERIA, registry=()
        )
        == []
    )


def test_the_check_reads_no_criterion_when_the_caller_gives_no_body() -> None:
    assert check_proposal(make_stage_proposal(), ["comment-thread"], SAMPLE_TREE, registry=()) == []


def test_tasks_md_lists_each_criterion_with_its_group_before_the_follow_up() -> None:
    criteria = [
        *_mapping("First criterion."),
        *_mapping("Second criterion.", group="pending-person"),
    ]
    proposal = make_stage_proposal(criteria=criteria)

    files = render_change("1-x", proposal, ["comment-thread"], created=TODAY.date())

    tasks = files["openspec/changes/1-x/tasks.md"]
    expected_entry = json.dumps({"criterion": "Second criterion.", "reason": "A person decides."})
    assert tasks.endswith(
        "\n## Criteria\n\n- Group 1: First criterion.\n"
        f"- Pending person: {expected_entry}\n\n"
        "## Workflow follow-up\n\n- Pending a person: review the diff in tuicr "
        "(tuicr -r <base>..HEAD).\n"
    )


def test_the_plan_of_this_change_passes_the_content_check() -> None:
    from devops_cli.roadmap.stage.stage_change import content_problems

    group = (
        make_stage_proposal()
        .groups[0]
        .model_copy(
            update={
                "title": "Write the pending-person criterion as JSON",
                "test": (
                    "Build its own `StageProposal` and assert `content_problems` returns "
                    "no problem; add `test_a_pending_person_criterion_with_a_comma_reads_back`, "
                    "which fails on the base (`Pending person: {criterion}, {reason}`)"
                ),
                "changes": [
                    "src/devops_cli/lang/en/messages.py",
                    "src/devops_cli/roadmap/stage/stage_change.py",
                ],
                "creates": [],
                "creates_lines": {},
            }
        )
    )
    plan = make_stage_proposal(
        summary="Read a pending-person criterion with a comma",
        feasibility=[
            "`src/devops_cli/lang/en/messages.py:5641:stage_criteria_pending` holds `Pending person: {criterion}, {reason}`."
        ],
        groups=[group],
    )

    assert content_problems(plan) == []


def test_tasks_md_has_no_criteria_section_for_a_plan_with_no_criterion() -> None:
    files = render_change("1-x", make_stage_proposal(), ["comment-thread"], created=TODAY.date())

    assert "## Criteria" not in files["openspec/changes/1-x/tasks.md"]


@pytest.mark.usefixtures("openspec")
def test_a_reply_with_an_unmapped_criterion_goes_back_once_and_the_retry_copies_the_text(
    store: InMemoryRoadmapStore, stage_repo: StageRepo, model_fake: ModelFake
) -> None:
    item = seed_stageable(store, body=THREE_CRITERIA)
    model_fake.answer(
        make_stage_proposal(criteria=_mapping("First criterion.", "Second criterion.")),
        make_stage_proposal(
            criteria=_mapping("First criterion.", "Second criterion.", "Third criterion.")
        ),
    )

    plan = _plan(store, stage_repo, item=item)

    assert _requests(model_fake)[1]["problem"] == MISSING_THIRD
    assert model_fake.call_count == 2
    assert len(plan.ready) == 1


@pytest.mark.usefixtures("openspec")
def test_the_check_reads_the_whole_body_not_the_part_the_model_got(
    store: InMemoryRoadmapStore, stage_repo: StageRepo, model_fake: ModelFake
) -> None:
    long_tail = "x " * 20000
    body = f"{long_tail}\n\n### Acceptance criteria\n\n- [ ] Last criterion.\n"
    item = seed_stageable(store, body=body)
    model_fake.answer(make_stage_proposal(), make_stage_proposal())

    _plan(store, stage_repo, item=item)

    assert 'acceptance criterion "Last criterion."' in _requests(model_fake)[1]["problem"]


@pytest.mark.usefixtures("openspec")
def test_a_split_reply_brings_the_criteria_with_the_new_group_numbers(
    store: InMemoryRoadmapStore, stage_repo: StageRepo, model_fake: ModelFake
) -> None:
    item = seed_stageable(store, body=THREE_CRITERIA)
    heavy = heavy_group(stage_repo)
    light = [
        _half(heavy, "First half"),
        _half(heavy, "Second half"),
    ]
    texts = ("First criterion.", "Second criterion.", "Third criterion.")
    model_fake.answer(
        make_stage_proposal(groups=[heavy], criteria=_mapping(*texts)),
        StageSplit(groups=light, criteria=[StageCriterion(criterion=t, group=2) for t in texts]),
    )

    plan = _plan(store, stage_repo, item=item, step_tokens=6000)

    assert _requests(model_fake)[1]["criteria"][0]["criterion"] == "First criterion."
    tasks = plan.ready[0].files[f"openspec/changes/{CHANGE}/tasks.md"]
    assert "- Group 2: First criterion." in tasks


def test_check_proposal_refuses_path_an_open_plan_creates() -> None:
    """A plan that creates a path which the plan of an open item also creates is refused, and the
    problem names the path and the item (#3418)."""
    plan = make_stage_proposal()

    problems = check_proposal(
        plan,
        ["comment-thread"],
        SAMPLE_TREE,
        plan_creates={"tests/test_sample.py": 3308},
        registry=(),
    )

    assert len(problems) == 1
    assert "tests/test_sample.py" in problems[0]
    assert "#3308" in problems[0]
    assert (
        check_proposal(
            plan,
            ["comment-thread"],
            SAMPLE_TREE,
            plan_creates={"src/devops_cli/other.py": 3308},
            registry=(),
        )
        == []
    )


def test_check_proposal_refuses_a_plan_adding_a_write_method_missing_fault_test_task() -> None:
    registry = (
        RegistryCount(
            "name",
            "custom_write",
            "tests/roadmap/test_roadmap_dry_runs.py",
            line=10,
            declaring_path="tests/roadmap/test_roadmap_dry_runs.py",
        ),
        RegistryCount(
            "table",
            "custom_write",
            "tests/support/fakes/roadmap_store.py",
            line=20,
            declaring_path="tests/support/fakes/roadmap_store.py",
        ),
        RegistryCount(
            "table",
            "custom_write",
            "tests/roadmap/stores/test_roadmap_store_contract.py",
            line=30,
            declaring_path="tests/roadmap/stores/test_roadmap_store_contract.py",
        ),
        RegistryCount(
            "name",
            "custom_write",
            "src/devops_cli/roadmap/request_plan.py",
            line=40,
            declaring_path="tests/roadmap/test_roadmap_dry_runs.py",
        ),
    )
    tree = _tree(
        "tests/roadmap/test_roadmap_dry_runs.py",
        "tests/support/fakes/roadmap_store.py",
        "tests/roadmap/stores/test_roadmap_store_contract.py",
        "src/devops_cli/roadmap/request_plan.py",
    )
    group = (
        make_stage_proposal()
        .groups[0]
        .model_copy(
            update={
                "test": "Test `custom_write` in `tests/roadmap/test_roadmap_dry_runs.py`.",
                "implementation": (
                    "Implement in `tests/roadmap/stores/test_roadmap_store_contract.py` and "
                    "`src/devops_cli/roadmap/request_plan.py`."
                ),
            }
        )
    )
    plan = make_stage_proposal(groups=[group])
    problems = check_proposal(plan, ["comment-thread"], tree, registry=registry)

    assert any(
        "tests/support/fakes/roadmap_store.py" in p
        and "tests/support/fakes/roadmap_store.py:20" in p
        for p in problems
    )

    group_full = group.model_copy(
        update={
            "documentation": "Document `tests/support/fakes/roadmap_store.py` in the fake.",
        }
    )
    plan_full = make_stage_proposal(groups=[group_full])
    problems_full = check_proposal(plan_full, ["comment-thread"], tree, registry=registry)
    assert not any("tests/support/fakes/roadmap_store.py" in p for p in problems_full)


def test_check_proposal_refuses_a_new_roadmap_limit_without_ratchet_task() -> None:
    tree = _tree("tests/roadmap/test_roadmap_limit_classes.py")
    group = (
        make_stage_proposal()
        .groups[0]
        .model_copy(
            update={
                "implementation": "Add `DEFAULT_ROADMAP_EXAMPLE_LIMIT` to constants.",
            }
        )
    )
    plan = make_stage_proposal(groups=[group])
    registry = registry_table(REPO_ROOT)
    problems = check_proposal(plan, ["comment-thread"], tree, registry=registry)
    assert any("tests/roadmap/test_roadmap_limit_classes.py" in p for p in problems)

    group_with_task = group.model_copy(
        update={
            "test": "Add limit in `tests/roadmap/test_roadmap_limit_classes.py`.",
            "implementation": "Add `DEFAULT_ROADMAP_EXAMPLE_LIMIT` to constants.",
        }
    )
    plan_with_task = make_stage_proposal(groups=[group_with_task])
    problems_with_task = check_proposal(plan_with_task, ["comment-thread"], tree, registry=registry)
    assert not any("tests/roadmap/test_roadmap_limit_classes.py" in p for p in problems_with_task)


def test_check_proposal_refuses_a_plan_number_differing_from_a_constant() -> None:
    constants = {"SUMMARY_MAX_CHARS": 60}
    spec = make_stage_proposal().specs[0]
    req = spec.added[0]

    scenario_40 = req.scenarios[0].model_copy(
        update={"when": "A spec scenario says `SUMMARY_MAX_CHARS` is 40."}
    )
    spec_40 = spec.model_copy(
        update={"added": [req.model_copy(update={"scenarios": [scenario_40]})]}
    )
    proposal_40 = make_stage_proposal(specs=[spec_40])
    problems = check_proposal(
        proposal_40, ["comment-thread"], SAMPLE_TREE, constants=constants, registry=()
    )
    assert problems == ["SUMMARY_MAX_CHARS is 60 in the staged tree, but the plan says 40."]

    scenario_60 = req.scenarios[0].model_copy(
        update={"when": "A spec scenario says `SUMMARY_MAX_CHARS` is 60."}
    )
    spec_60 = spec.model_copy(
        update={"added": [req.model_copy(update={"scenarios": [scenario_60]})]}
    )
    proposal_60 = make_stage_proposal(specs=[spec_60])
    assert (
        check_proposal(
            proposal_60, ["comment-thread"], SAMPLE_TREE, constants=constants, registry=()
        )
        == []
    )

    # Returns none for a proposal with no constants
    assert (
        check_proposal(proposal_40, ["comment-thread"], SAMPLE_TREE, constants={}, registry=())
        == []
    )
    assert check_proposal(proposal_40, ["comment-thread"], SAMPLE_TREE, registry=()) == []

    # Returns none for the text of a task group that holds 40
    group_40 = (
        make_stage_proposal()
        .groups[0]
        .model_copy(update={"implementation": "Set `SUMMARY_MAX_CHARS` to 40 in code."})
    )
    proposal_task = make_stage_proposal(groups=[group_40])
    assert (
        check_proposal(
            proposal_task, ["comment-thread"], SAMPLE_TREE, constants=constants, registry=()
        )
        == []
    )


def test_check_proposal_refuses_a_wrong_constant_claim() -> None:
    constants = {"SUMMARY_MAX_CHARS": 60}
    claim = StageConstantClaim(name="SUMMARY_MAX_CHARS", value=40)
    proposal = make_stage_proposal(constant_claims=[claim])
    problems = check_proposal(
        proposal, ["comment-thread"], SAMPLE_TREE, constants=constants, registry=()
    )
    assert problems == ["SUMMARY_MAX_CHARS is 60 in the staged tree, but the plan says 40."]

    claim_match = StageConstantClaim(name="SUMMARY_MAX_CHARS", value=60)
    proposal_match = make_stage_proposal(constant_claims=[claim_match])
    assert (
        check_proposal(
            proposal_match, ["comment-thread"], SAMPLE_TREE, constants=constants, registry=()
        )
        == []
    )


def test_check_proposal_refuses_a_claim_the_tree_does_not_define() -> None:
    constants = {"SUMMARY_MAX_CHARS": 60}
    claim = StageConstantClaim(name="PLAN_SUMMARY_MAX_CHARS", value=47)
    proposal = make_stage_proposal(constant_claims=[claim])
    problems = check_proposal(
        proposal, ["comment-thread"], SAMPLE_TREE, constants=constants, registry=()
    )
    assert problems == [
        "The plan claims the constant 'PLAN_SUMMARY_MAX_CHARS' with the value 47, but the staged tree does not define that name as a module-level integer."
    ]


def test_check_proposal_runs_the_prose_scan_only_with_no_claim_list() -> None:
    constants = {"SUMMARY_MAX_CHARS": 60}
    spec = make_stage_proposal().specs[0]
    req = spec.added[0]
    scenario_40 = req.scenarios[0].model_copy(
        update={"when": "A spec scenario says `SUMMARY_MAX_CHARS` is 40."}
    )
    spec_40 = spec.model_copy(
        update={"added": [req.model_copy(update={"scenarios": [scenario_40]})]}
    )
    proposal_prose = make_stage_proposal(specs=[spec_40], constant_claims=[])
    problems = check_proposal(
        proposal_prose, ["comment-thread"], SAMPLE_TREE, constants=constants, registry=()
    )
    assert problems == ["SUMMARY_MAX_CHARS is 60 in the staged tree, but the plan says 40."]

    claim_60 = StageConstantClaim(name="SUMMARY_MAX_CHARS", value=60)
    proposal_with_claim = make_stage_proposal(specs=[spec_40], constant_claims=[claim_60])
    assert (
        check_proposal(
            proposal_with_claim, ["comment-thread"], SAMPLE_TREE, constants=constants, registry=()
        )
        == []
    )


def test_check_proposal_judges_no_claim_without_staged_values() -> None:
    claim = StageConstantClaim(name="SUMMARY_MAX_CHARS", value=40)
    proposal = make_stage_proposal(constant_claims=[claim])
    assert (
        check_proposal(proposal, ["comment-thread"], SAMPLE_TREE, constants={}, registry=()) == []
    )
    assert (
        check_proposal(proposal, ["comment-thread"], SAMPLE_TREE, constants=None, registry=()) == []
    )
    assert check_proposal(proposal, ["comment-thread"], SAMPLE_TREE, registry=()) == []


# ── Reference probe and move derivation (#3373) ──────────────────────────────


def test_reference_files_returns_every_path_with_no_cap() -> None:
    sha = "abcdef1"
    files = [f"src/devops_cli/pkg/mod_{i}.py" for i in range(70)]
    output = "\n".join(f"{sha}:{path}:1:target" for path in files)

    # reference_answer caps at 60 files
    answer = reference_answer("target", output, sha)
    assert "Files left out: 10" in answer.return_value

    # reference_files returns all 70 files
    probed = reference_files(output, sha)
    assert len(probed) == 70
    assert probed == files


def test_moved_modules_derives_old_path_and_dotted_name_and_skips_tests_and_conftest() -> None:
    group = StageGroup.model_validate(
        {
            "title": "Move module",
            "kind": "behavior",
            "reads": [],
            "changes": [
                "src/devops_cli/roadmap/store.py",
                "tests/roadmap/test_store.py",
                "src/devops_cli/conftest.py",
                "src/devops_cli/roadmap/db/store.py",
                "tests/roadmap/db/test_store.py",
            ],
            "creates": [
                "src/devops_cli/roadmap/db/store.py",
                "tests/roadmap/db/test_store.py",
            ],
            "creates_lines": {
                "src/devops_cli/roadmap/db/store.py": 50,
                "tests/roadmap/db/test_store.py": 50,
            },
            "test": "Write test in `tests/roadmap/db/test_store.py`",
            "implementation": "Move store module",
            "verify": "uv run devops ci test tests/roadmap/db/test_store.py",
        }
    )

    moved = moved_modules([group])
    assert moved == [("src/devops_cli/roadmap/store.py", "devops_cli.roadmap.store")]


def test_check_proposal_refuses_probed_path_that_no_group_changes() -> None:
    path = "tests/roadmap/test_x.py"
    proposal = make_stage_proposal()

    problems = check_proposal(
        proposal, ["comment-thread"], SAMPLE_TREE, references=[path], registry=()
    )
    assert any(path in p for p in problems)


def test_check_proposal_model_attributes() -> None:
    tree = StagedTree(["src/devops_cli/sample.py", "src/devops_cli/github/client.py"])
    models = {"PullStatus": ("src/devops_cli/github/client.py", ("state", "head_sha"))}
    group_labels = (
        make_stage_proposal()
        .groups[0]
        .model_copy(update={"implementation": "Read `PullStatus.labels` to check labels."})
    )
    proposal_labels = make_stage_proposal(groups=[group_labels])
    problems = check_proposal(proposal_labels, ["comment-thread"], tree, models=models, registry=())
    assert len(problems) == 1
    assert "PullStatus.labels" in problems[0]
    assert "src/devops_cli/github/client.py" in problems[0]

    # The same plan with that module in changes returns no problem
    group_with_client = group_labels.model_copy(
        update={"changes": [*group_labels.changes, "src/devops_cli/github/client.py"]}
    )
    proposal_with_client = make_stage_proposal(groups=[group_with_client])
    assert (
        check_proposal(proposal_with_client, ["comment-thread"], tree, models=models, registry=())
        == []
    )

    # A group that names PullStatus.state returns no problem
    group_state = (
        make_stage_proposal()
        .groups[0]
        .model_copy(update={"implementation": "Read `PullStatus.state` to check state."})
    )
    proposal_state = make_stage_proposal(groups=[group_state])
    assert (
        check_proposal(proposal_state, ["comment-thread"], tree, models=models, registry=()) == []
    )

    # A call with no models returns no problem
    assert check_proposal(proposal_labels, ["comment-thread"], tree, registry=()) == []


@pytest.mark.usefixtures("openspec")
def test_a_plan_reading_absent_model_field_retries_once_or_fails(
    store: InMemoryRoadmapStore,
    item: int,
    stage_repo: StageRepo,
    model_fake: ModelFake,
) -> None:
    stage_repo.track(
        {
            "src/devops_cli/github/client.py": (
                "from pydantic import BaseModel\n\n"
                "class PullStatus(BaseModel):\n"
                "    state: str\n"
                "    head_sha: str\n"
            )
        }
    )
    group_bad = (
        make_stage_proposal()
        .groups[0]
        .model_copy(update={"implementation": "Read `PullStatus.labels` here."})
    )
    proposal_bad = make_stage_proposal(groups=[group_bad])

    # First reply keeps the gap, second reply is the sample proposal -> succeeds
    model_fake.answer(proposal_bad, make_stage_proposal())
    plan = _plan(store, stage_repo)
    assert len(plan.ready) == 1

    # Two replies keep the gap -> ends with RoadmapStageError and no ready change. The first run
    # kept its plan as a file (#4064): a second run with the same input would read it and send the
    # planner no request, so the file goes before the second run.
    delete_plan_record(plan_record_path(STAGE_REPO, item))
    model_fake.calls.clear()
    model_fake.answer(proposal_bad, proposal_bad)
    plan_failed = _plan(store, stage_repo)
    assert plan_failed.ready == ()
    (failure,) = plan_failed.failed
    assert (failure.number, failure.error) == (item, "RoadmapStageError")
    assert "PullStatus.labels" in failure.reason
    assert "src/devops_cli/github/client.py" in failure.reason


@pytest.mark.usefixtures("openspec")
def test_the_request_lists_the_declared_dependencies_with_their_titles(
    store: InMemoryRoadmapStore,
    stage_repo: StageRepo,
    model_fake: ModelFake,
    open_pulls_api: GitHubApiFake,
) -> None:
    """The model reads each issue of the Dependencies section with its title, and an issue that
    the store lacks keeps its number (#4008)."""
    from devops_cli.roadmap.stores.store import GitHubState

    body = (
        "Fix `src/devops_cli/sample.py`.\n\n## Dependencies\n\n"
        "- #2 the first dependency\n- #3 the second dependency\n- #99 the unknown one\n"
    )
    seed_stageable(store, body=body)
    fields = {ItemField.PRIORITY: "P1-High"}
    store.seed_issue("fix(roadmap): the first dependency", state=GitHubState.CLOSED, fields=fields)
    store.seed_issue("fix(roadmap): the second dependency", state=GitHubState.CLOSED, fields=fields)
    open_pulls_api.route("POST", "/graphql", github_json(_pull_page([])))
    model_fake.answer(
        make_stage_proposal(feasibility=[f"The probe shows: {SAMPLE_PROBE} {SAMPLE_STATEMENT}"])
    )

    _plan(store, stage_repo)

    (request,) = _requests(model_fake)
    assert request["issue_dependencies"] == [
        {"number": 2, "title": "fix(roadmap): the first dependency"},
        {"number": 3, "title": "fix(roadmap): the second dependency"},
        {"number": 99},
    ]


@pytest.mark.usefixtures("openspec")
def test_the_request_leaves_out_the_title_of_an_overlap_and_of_a_dependency_of_an_outside_account(
    store: InMemoryRoadmapStore,
    stage_repo: StageRepo,
    model_fake: ModelFake,
    open_pulls_api: GitHubApiFake,
) -> None:
    from devops_cli.roadmap.stores.store import GitHubState

    left_out = "(title left out: an account with no write access opened the item)"
    body = "Fix `src/devops_cli/sample.py`.\n\n## Dependencies\n\n- #2 the dependency\n"
    seed_stageable(store, body=body)
    store.seed_issue(
        "fix: a change of an outside account",
        state=GitHubState.CLOSED,
        fields={ItemField.PRIORITY: "P1-High"},
        author_association="NONE",
        author_login="a-stranger",
    )
    open_pulls_api.route(
        "POST",
        "/graphql",
        github_json(
            _pull_page(
                [
                    {
                        "number": 3173,
                        "title": "fix: a change of an outside account",
                        "state": "OPEN",
                        "files": {"nodes": [{"path": "src/devops_cli/sample.py"}]},
                        "authorAssociation": "NONE",
                        "author": {"__typename": "User", "login": "a-stranger"},
                    }
                ]
            )
        ),
    )
    model_fake.answer(
        make_stage_proposal(
            feasibility=[f"The probe shows: {SAMPLE_PROBE} {SAMPLE_STATEMENT}"],
            dependencies=["#3173 changes `src/devops_cli/sample.py`, so this plan waits for it."],
        )
    )

    _plan(store, stage_repo)

    (request,) = _requests(model_fake)
    assert (request["overlaps"], request["issue_dependencies"]) == (
        [
            {
                "number": 3173,
                "title": left_out,
                "state": "open",
                "plan": False,
                "paths": ["src/devops_cli/sample.py"],
            }
        ],
        [{"number": 2, "title": left_out}],
    )


def test_the_job_time_premise_reads_the_limit_from_the_body() -> None:
    """The stage job reads a CI duration limit from the item body (#4026). This test lives in a
    module that the base branch already holds, so the fail-to-pass replay fails in the call
    phase rather than at collection."""
    from devops_cli.roadmap.stage.stage_time import job_time_premise

    premise = job_time_premise(
        "## Acceptance criteria\n\n- [ ] `Tests & Coverage` average duration stays under 300 s.\n"
    )

    assert premise is not None
    assert (premise.check, premise.limit_seconds) == ("Tests & Coverage", 300.0)


@pytest.mark.usefixtures("openspec")
@pytest.mark.parametrize(
    "bad_group_update",
    [
        {
            "title": "Group 2",
            "kind": "other",
            "reads": ["src/devops_cli/sample.py"],
            "changes": ["src/devops_cli/sample.py"],
            "test": None,
            "verify": None,
            "creates": [],
            "creates_lines": {},
            "implementation": "Update docs",
            "process": "Check the docs, verify that `uv run devops ci docs` passes",
        },
        {
            "title": "Group 2",
            "kind": "other",
            "reads": ["src/devops_cli/sample.py"],
            "changes": ["src/devops_cli/sample.py"],
            "test": None,
            "verify": "uv run devops ci docs",
            "creates": [],
            "creates_lines": {},
            "implementation": "Update docs, and run this check by hand: check something",
            "process": None,
        },
    ],
    ids=("inline_verify_in_process", "process_mark_in_implementation"),
)
def test_a_reply_whose_text_the_reader_refuses_goes_back_to_the_model(
    store: InMemoryRoadmapStore,
    item: int,
    stage_repo: StageRepo,
    model_fake: ModelFake,
    bad_group_update: dict[str, Any],
) -> None:
    from devops_cli.roadmap.stage.stage_change import GroupKind

    behavior_group = make_stage_proposal().groups[0]
    update = {
        **bad_group_update,
        "kind": GroupKind(bad_group_update["kind"]),
    }
    bad_other = behavior_group.model_copy(update=update)
    bad = make_stage_proposal(groups=[behavior_group, bad_other])

    model_fake.answer(bad, make_stage_proposal())

    plan = _plan(store, stage_repo, model=model_fake.checking_replies())

    assert len(model_fake.sent) == 2
    assert "has both verify and process" in model_fake.sent[1].messages[-1].content
    assert len(plan.ready) == 1


@pytest.mark.usefixtures("openspec")
def test_a_valid_plan_of_each_kind_passes_the_read_back(
    store: InMemoryRoadmapStore, item: int, stage_repo: StageRepo, model_fake: ModelFake
) -> None:
    from devops_cli.roadmap.stage.stage_change import GroupKind

    stage_repo.track({"k8s/app.yaml": "# k8s\n", "docs/README.md": "# Readme\n"})
    behavior_group = make_stage_proposal().groups[0]
    manifest_group = behavior_group.model_copy(
        update={
            "title": "Group 2",
            "kind": GroupKind.MANIFEST,
            "reads": ["k8s/app.yaml"],
            "changes": ["k8s/app.yaml"],
            "creates": [],
            "creates_lines": {},
            "test": "Write a test manifest in `k8s/app.yaml`",
            "implementation": "Update manifest in `k8s/app.yaml`",
            "verify": "uv run devops ci test k8s/app.yaml",
        }
    )
    other_group = behavior_group.model_copy(
        update={
            "title": "Group 3",
            "kind": GroupKind.OTHER,
            "reads": ["docs/README.md"],
            "changes": ["docs/README.md"],
            "creates": [],
            "creates_lines": {},
            "test": None,
            "implementation": "Update docs in `docs/README.md`",
            "verify": "uv run devops docs check",
        }
    )
    proposal = make_stage_proposal(
        groups=[behavior_group, manifest_group, other_group],
        security="Non-root container with read-only root filesystem.",
    )
    model_fake.answer(proposal)

    plan = _plan(store, stage_repo)
    assert len(plan.ready) == 1


@pytest.mark.usefixtures("openspec")
def test_a_plan_that_claims_a_missing_check_in_a_helper_returns_the_item(
    store: InMemoryRoadmapStore,
    stage_repo: StageRepo,
    model_fake: ModelFake,
    open_pulls_api: GitHubApiFake,
    tmp_path: Path,
) -> None:
    from devops_cli.roadmap.refine.refine import NextStep
    from devops_cli.roadmap.stage.stage import PremiseKind, StageWriter
    from devops_cli.roadmap.stores.store import RefineRecordKey

    seeded_source = (
        "def title_problems(title, declared):\n"
        "    return []\n"
        "\n\n"
        "def _delivery_title():\n"
        "    return title_problems('title', ())\n"
        "\n\n"
        "def _publish():\n"
        "    return _delivery_title()\n"
    )
    advance_origin(stage_repo, tmp_path, {"src/devops_cli/sample.py": seeded_source})
    target = seed_stageable(store)
    proposal = make_stage_proposal(
        feasibility=["The plan says that `_publish` runs no `title_problems` check."]
    )
    model_fake.answer(proposal)

    writer = StageWriter(store, stage_repo.clone)
    plan = _plan(store, stage_repo, writer=writer)

    (premise,) = plan.premise
    assert premise.kind == PremiseKind.MISSING_CHECK
    assert plan.ready == ()
    held = store.item(target)
    assert held is not None
    assert held.job_record[RefineRecordKey.NEXT_STEP] == NextStep.RETRY.value
    comments = store.comments_on(target)
    assert any(
        "`title_problems` is called at src/devops_cli/sample.py:6" in comment.body
        for comment in comments
    )


@pytest.mark.usefixtures("openspec")
def test_a_plan_that_claims_a_missing_check_that_the_base_lacks_stays_ready(
    store: InMemoryRoadmapStore,
    stage_repo: StageRepo,
    model_fake: ModelFake,
    open_pulls_api: GitHubApiFake,
    tmp_path: Path,
) -> None:
    seed_stageable(store)
    proposal = make_stage_proposal(
        feasibility=["The plan says that `_publish` runs no `unknown_check` check."]
    )
    model_fake.answer(proposal)

    plan = _plan(store, stage_repo)

    assert len(plan.ready) == 1
    assert plan.premise == ()


def test_a_stage_run_judging_two_items_builds_the_registry_table_once(
    store: InMemoryRoadmapStore,
    item: int,
    stage_repo: StageRepo,
    model_fake: ModelFake,
    openspec: OpenSpecFake,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The stage planner computes registry_table once for the whole run (#4695)."""
    import devops_cli.roadmap.stage.stage as stage_mod

    calls: list[Path] = []
    original = stage_mod.registry_table

    def tracking_registry_table(source: Path) -> tuple[RegistryCount, ...]:
        calls.append(source)
        return original(source)

    monkeypatch.setattr(stage_mod, "registry_table", tracking_registry_table)

    second = seed_stageable(store, "fix(roadmap): the job drops a label")
    openspec.script_sequence(validate_args("2-the-job-drops-a-label"), VALID)
    model_fake.route(_about(item), make_stage_proposal())
    model_fake.route(_about(second), make_stage_proposal())

    plan = _plan(store, stage_repo)

    assert len(plan.ready) == 2
    assert len(calls) == 1
    assert calls[0] == stage_repo.clone
