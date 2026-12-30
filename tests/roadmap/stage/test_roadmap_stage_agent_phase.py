"""The agent phase of the stage Job (#6705): no GitHub credential, and only what `publish` reads.

The phase refuses the App key, a GitHub token and a gh login, and an output folder that is there
before its outputs. It runs the stage agent in the clone of `prepare` and writes the patch of the
change folder from the base and a `StageOutcome`, which holds the end and fixed counts.
"""

from __future__ import annotations

import errno
import json
import os
import signal
import time
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import TYPE_CHECKING

import pytest
import time_machine
from pydantic import BaseModel, field_serializer
from pydantic_ai.exceptions import ModelAPIError, ModelHTTPError

from devops_cli.ai.client.models import AIClientError
from devops_cli.ai.spend.ledger import SpendLedger
from devops_cli.config.constants import (
    CONST_GITHUB_AGENT_REFUSED_ENV,
    CONST_ROADMAP_PHASE_OUTCOME_FILE,
    CONST_ROADMAP_RUN_MODEL_CLONE_DIRNAME,
    CONST_ROADMAP_STAGE_PLAN_PATCH_FILE,
)
from devops_cli.exceptions import RoadmapStageError
from devops_cli.exceptions.roadmap import PhaseOutputError
from devops_cli.github.rate_limiter import get_github_rate_limiter
from devops_cli.roadmap.attempt_kill import AttemptKill, AttemptKilled
from devops_cli.roadmap.phases.files import RunFolders
from devops_cli.roadmap.stage.stage_job_phases import (
    StageEnd,
    StageOutcome,
    prepare_stage_job,
    run_stage_agent,
)
from tests.support.fakes.roadmap_store import InMemoryRoadmapStore
from tests.support.github_identity import fail_the_github_lookup
from tests.support.model_script import Hang, ModelScript, say, tool_call
from tests.support.roadmap_stage import STAGE_REPO, StageRepo, seed_stageable

if TYPE_CHECKING:
    from tests.support.fakes.github import GitHubApiFake

pytestmark = [pytest.mark.usefixtures("keyring_store", "stage_pre_commit"), pytest.mark.live("git")]


@pytest.fixture(autouse=True)
def _fake_github(github_api: GitHubApiFake) -> None:
    """Provide the fake GitHub API and GraphQL quota for `prepare` snapshot reads (#6831)."""
    get_github_rate_limiter().update_quota(
        "graphql", remaining=5000, limit=5000, reset_epoch=time.time() + 600.0
    )


CHANGE = "1-the-job-drops-a-comment"
ROOT = f"openspec/changes/{CHANGE}"
PROPOSAL = "## Feasibility\n\n**Premise verdict:** holds\n"


@pytest.fixture
def store() -> InMemoryRoadmapStore:
    return InMemoryRoadmapStore(repo=STAGE_REPO)


def _prepared(
    store: InMemoryRoadmapStore, repo: StageRepo, tmp_path: Path, *, now: datetime | None = None
) -> RunFolders:
    folders = RunFolders(tmp_path / "run").make()
    number = seed_stageable(store)
    run = prepare_stage_job(
        store, folders, repo=STAGE_REPO, item=number, source=repo.clone, now=now
    )
    assert run is None
    return folders


def _agent(folders: RunFolders, script: ModelScript) -> StageOutcome | None:
    """The agent phase on `folders`, in a process with no GitHub login, as its container is."""
    with pytest.MonkeyPatch.context() as patch:
        fail_the_github_lookup(patch)
        return run_stage_agent(folders, model=script.model())


def _clone(folders: RunFolders) -> Path:
    return folders.work / CONST_ROADMAP_RUN_MODEL_CLONE_DIRNAME


@pytest.mark.parametrize("name", CONST_GITHUB_AGENT_REFUSED_ENV)
def test_a_credential_in_the_environment_is_refused_before_any_model_call(
    store: InMemoryRoadmapStore,
    stage_repo: StageRepo,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    name: str,
) -> None:
    folders = _prepared(store, stage_repo, tmp_path)
    monkeypatch.setenv(name, "secret-value-1")
    script = ModelScript(say("done"))

    with pytest.raises(RoadmapStageError, match=name):
        _agent(folders, script)

    assert (script.seen, folders.out.exists()) == ([], False)


def test_a_gh_login_is_refused_before_any_model_call(
    store: InMemoryRoadmapStore, stage_repo: StageRepo, tmp_path: Path
) -> None:
    """The test floor gives the process a GitHub login with no token variable."""
    folders = _prepared(store, stage_repo, tmp_path)
    script = ModelScript(say("done"))

    with pytest.raises(RoadmapStageError, match="finds a GitHub login"):
        run_stage_agent(folders, model=script.model())

    assert (script.seen, folders.out.exists()) == ([], False)


def test_an_output_folder_that_is_there_is_refused_before_any_model_call(
    store: InMemoryRoadmapStore, stage_repo: StageRepo, tmp_path: Path
) -> None:
    folders = _prepared(store, stage_repo, tmp_path)
    folders.out.mkdir()
    script = ModelScript(say("done"))

    with pytest.raises(PhaseOutputError, match="output folder of the run is there"):
        _agent(folders, script)

    assert (script.seen, list(folders.out.iterdir())) == ([], [])


def test_an_edit_with_no_check_ends_unverified_and_hands_over_the_patch(
    store: InMemoryRoadmapStore, stage_repo: StageRepo, tmp_path: Path
) -> None:
    folders = _prepared(store, stage_repo, tmp_path, now=datetime.now(UTC))
    proposal = _clone(folders) / ROOT / "proposal.md"
    script = ModelScript(
        tool_call("write_file", path=f"{ROOT}/design.md", content="# Design\n\nKept.\n"),
        say("done"),
        effects={1: lambda: _write_text(proposal, PROPOSAL)},
    )

    outcome = _agent(folders, script)

    assert outcome is not None
    assert outcome.end is StageEnd.UNVERIFIED
    assert (outcome.requests, outcome.tool_calls) == (3, 1)
    patch = (folders.out / CONST_ROADMAP_STAGE_PLAN_PATCH_FILE).read_text(encoding="utf-8")
    assert f"b/{ROOT}/design.md" in patch
    assert (
        StageOutcome.model_validate_json(
            (folders.out / CONST_ROADMAP_PHASE_OUTCOME_FILE).read_bytes()
        )
        == outcome
    )


def _write_text(path: Path, text: str) -> None:
    path.write_text(text, encoding="utf-8")


def _raise_setup(*_args: object, **_kwargs: object) -> None:
    raise RoadmapStageError("no workspace")


def test_the_outcome_holds_the_model_and_the_cost_of_the_run(
    store: InMemoryRoadmapStore, stage_repo: StageRepo, tmp_path: Path
) -> None:
    """The outcome carries the usage that the spend hook tallied, for the result line (#9645)."""
    folders = _prepared(store, stage_repo, tmp_path, now=datetime.now(UTC))

    outcome = _agent(folders, ModelScript(say("done")))

    assert outcome is not None
    assert outcome.models == 1
    assert outcome.model
    assert outcome.cost_usd_micros is not None
    assert outcome.input_tokens_max is not None


def test_a_run_with_no_model_request_holds_no_usage_field(
    store: InMemoryRoadmapStore, stage_repo: StageRepo, tmp_path: Path
) -> None:
    folders = _prepared(store, stage_repo, tmp_path, now=datetime.now(UTC))
    script = ModelScript(say("done"))
    with pytest.MonkeyPatch.context() as patch:
        fail_the_github_lookup(patch)
        patch.setattr("devops_cli.roadmap.stage.stage_job_phases._ready_workspace", _raise_setup)
        outcome = run_stage_agent(folders, model=script.model())

    assert outcome is not None
    assert outcome.end is StageEnd.SETUP
    assert (outcome.cost_usd_micros, outcome.model, outcome.models) == (None, None, None)


def test_a_script_that_writes_a_plan_file_ends_the_run_and_the_patch_holds_the_file(
    store: InMemoryRoadmapStore, stage_repo: StageRepo, tmp_path: Path
) -> None:
    """The effect stands in for `python3 <file>` in the shell of the agent: a command that no edit
    pattern of `RequireVerification` matches, so the run records no edit."""
    folders = _prepared(store, stage_repo, tmp_path, now=datetime.now(UTC))
    clone = _clone(folders)

    def script_run() -> None:
        (clone / ROOT / "design.md").write_text("# Design\n\nKept.\n", encoding="utf-8")
        _write_text(clone / ROOT / "proposal.md", PROPOSAL)
        (clone / "PLAN_PULL_REQUEST.md").write_text("# Keep it\n", encoding="utf-8")

    outcome = _agent(folders, ModelScript(say("done"), effects={1: script_run}))

    assert outcome is not None
    assert (outcome.end, outcome.requests) == (StageEnd.ENDED, 1)
    patch = (folders.out / CONST_ROADMAP_STAGE_PLAN_PATCH_FILE).read_text(encoding="utf-8")
    assert f"b/{ROOT}/design.md" in patch
    assert "PLAN_PULL_REQUEST.md" not in patch
    assert sorted(path.name for path in folders.out.iterdir()) == [
        CONST_ROADMAP_PHASE_OUTCOME_FILE,
        CONST_ROADMAP_STAGE_PLAN_PATCH_FILE,
    ]


def test_an_agent_phase_past_its_time_budget_ends_in_timeout_with_no_model_call(
    store: InMemoryRoadmapStore, stage_repo: StageRepo, tmp_path: Path
) -> None:
    folders = _prepared(store, stage_repo, tmp_path, now=datetime(2026, 11, 13, 12, tzinfo=UTC))
    script = ModelScript(say("done"))

    outcome = _agent(folders, script)

    assert outcome is not None
    assert (outcome.end, outcome.requests, script.seen) == (StageEnd.TIMEOUT, 0, [])


def test_a_hanging_stage_model_call_ends_in_timeout_with_one_request(
    store: InMemoryRoadmapStore, stage_repo: StageRepo, tmp_path: Path
) -> None:
    """A Coder model call that hangs past the stage deadline stops via pydantic-ai `timeout=` and
    records the interrupted request (#8522)."""
    from devops_cli.config.constants import CONST_ROADMAP_PHASE_INPUT_FILE

    now = datetime.now(UTC)
    folders = _prepared(store, stage_repo, tmp_path, now=now)
    input_path = folders.work / CONST_ROADMAP_PHASE_INPUT_FILE
    data = json.loads(input_path.read_text(encoding="utf-8"))
    data["deadline"] = (now + timedelta(seconds=2)).isoformat()
    input_path.write_text(json.dumps(data), encoding="utf-8")

    # The wall clock stands still, so the setup of the phase takes no part of the deadline (#10394).
    with time_machine.travel(now, tick=False):
        outcome = _agent(folders, ModelScript(Hang()))

    assert outcome is not None
    assert (outcome.end, outcome.requests) == (StageEnd.TIMEOUT, 1)


class _StoppedModel(BaseModel):
    """A model that gets SIGTERM while pydantic-core runs its serializer."""

    path: str = "a"

    @field_serializer("path")
    def _write(self, value: str) -> str:
        os.kill(os.getpid(), signal.SIGTERM)
        return value


@pytest.mark.parametrize(
    "stop",
    [lambda: os.kill(os.getpid(), signal.SIGTERM), lambda: _StoppedModel().model_dump(mode="json")],
    ids=["stop", "stop-in-a-serializer"],
)
def test_a_sigterm_ends_the_phase_with_its_class_and_no_check_in(
    store: InMemoryRoadmapStore, stage_repo: StageRepo, tmp_path: Path, stop: Callable[[], object]
) -> None:
    """The kill has its class also when pydantic-core changes the exception (#11456)."""
    folders = _prepared(store, stage_repo, tmp_path, now=datetime.now(UTC))
    record = dict(store.item(1).job_record) if store.item(1) is not None else {}
    script = ModelScript(say("done"), effects={1: stop})

    with pytest.raises(AttemptKilled) as killed:
        _agent(folders, script)

    assert (killed.value.kill, killed.value.exit_status) == (AttemptKill.EVICTED, 75)
    item = store.item(1)
    assert item is not None
    assert dict(item.job_record) == record
    assert not (folders.out / CONST_ROADMAP_PHASE_OUTCOME_FILE).exists()


def test_a_run_folder_that_prepare_ended_gets_no_output(tmp_path: Path) -> None:
    folders = RunFolders(tmp_path / "run").make()

    assert _agent(folders, ModelScript(say("done"))) is None
    assert not folders.out.exists()


def test_a_model_api_error_ends_in_provider(
    store: InMemoryRoadmapStore, stage_repo: StageRepo, tmp_path: Path
) -> None:
    """A request that fails before any output leaves no response and no ledger row, so the run
    counts 0 requests."""
    folders = _prepared(store, stage_repo, tmp_path, now=datetime.now(UTC))
    script = ModelScript(ModelAPIError("test-model", "model failure"))

    outcome = _agent(folders, script)

    assert outcome is not None
    assert (outcome.end, outcome.requests) == (StageEnd.PROVIDER, 0)


def test_a_spend_limit_error_ends_in_spend_limit(
    store: InMemoryRoadmapStore, stage_repo: StageRepo, tmp_path: Path
) -> None:
    folders = _prepared(store, stage_repo, tmp_path, now=datetime.now(UTC))
    body = {"error": {"message": "Key limit exceeded"}}
    script = ModelScript(ModelHTTPError(403, "test-model", body=json.dumps(body)))

    outcome = _agent(folders, script)

    assert outcome is not None
    assert (outcome.end, outcome.requests) == (StageEnd.SPEND_LIMIT, 0)


def test_an_http_402_of_the_model_ends_in_spend_limit(
    store: InMemoryRoadmapStore, stage_repo: StageRepo, tmp_path: Path
) -> None:
    """A 402 says that the key has too few credits, whatever its body says (#7261)."""
    folders = _prepared(store, stage_repo, tmp_path, now=datetime.now(UTC))
    body = {"error": {"message": "This request requires more credits, or fewer max_tokens."}}
    script = ModelScript(ModelHTTPError(402, "test-model", body=json.dumps(body)))

    outcome = _agent(folders, script)

    assert outcome is not None
    assert (outcome.end, outcome.requests) == (StageEnd.SPEND_LIMIT, 0)


def test_a_model_http_429_logs_one_line_with_the_end_the_type_and_the_status(
    store: InMemoryRoadmapStore,
    stage_repo: StageRepo,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """A run that a model error stops writes one line: the end, the type of the error and its HTTP
    status. The line holds no text of the model and no text of the answer body (#8205)."""
    folders = _prepared(store, stage_repo, tmp_path, now=datetime.now(UTC))
    body = {"error": {"message": "the gateway holds no deployment"}}
    script = ModelScript(ModelHTTPError(429, "test-model", body=json.dumps(body)))

    outcome = _agent(folders, script)

    assert outcome is not None
    assert outcome.end is StageEnd.PROVIDER
    output = capsys.readouterr()
    lines = [line for line in (output.out + output.err).splitlines() if "stopped" in line]
    assert len(lines) == 1
    assert all(word in lines[0] for word in ("provider", "ModelHTTPError", "429"))
    assert "deployment" not in lines[0]


def test_a_client_error_with_a_status_logs_that_status_in_the_stop_line(
    store: InMemoryRoadmapStore,
    stage_repo: StageRepo,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """An error of the AI client holds its HTTP status in `status`, so the stop line names it."""
    folders = _prepared(store, stage_repo, tmp_path, now=datetime.now(UTC))
    script = ModelScript(AIClientError("the key is refused", status=401))

    outcome = _agent(folders, script)

    assert outcome is not None
    output = capsys.readouterr()
    lines = [line for line in (output.out + output.err).splitlines() if "stopped" in line]
    assert len(lines) == 1
    assert all(word in lines[0] for word in ("AIClientError", "401"))
    assert "refused" not in lines[0]


def test_a_command_that_does_not_start_in_time_does_not_end_the_stage_run(
    store: InMemoryRoadmapStore,
    stage_repo: StageRepo,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The workspace of pydantic-ai raises a plain `TimeoutError` when the host does not start a
    process in its grace period. The model gets a failed call, and the run goes on (#11240)."""
    from pydantic_ai.workspaces import _host

    folders = _prepared(store, stage_repo, tmp_path, now=datetime.now(UTC))
    script = ModelScript(
        tool_call("shell", command="ls"),
        say("done"),
        effects={1: lambda: monkeypatch.setattr(_host, "_SPAWN_GRACE", 0.0)},
    )

    outcome = _agent(folders, script)

    assert outcome is not None
    assert (outcome.end, outcome.requests, outcome.tool_calls) == (StageEnd.ENDED, 2, 1)


def test_an_error_of_the_workspace_ends_the_stage_run_with_an_outcome(
    store: InMemoryRoadmapStore,
    stage_repo: StageRepo,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """`publish` reads an outcome with the end `ci_infra`, and not only a failed container. The
    stop line holds the text of the error, which no other record of the run holds (#11240)."""
    from pydantic_ai.workspaces import LocalWorkspaceBackend

    async def broken(*_args: object, **_kwargs: object) -> None:
        raise OSError(errno.EMFILE, "Too many open files")

    folders = _prepared(store, stage_repo, tmp_path, now=datetime.now(UTC))
    monkeypatch.setattr(LocalWorkspaceBackend, "run", broken)

    outcome = _agent(folders, ModelScript(tool_call("shell", command="ls"), say("done")))

    assert outcome is not None
    assert (outcome.end, outcome.requests) == (StageEnd.CI_INFRA, 1)
    assert (folders.out / CONST_ROADMAP_PHASE_OUTCOME_FILE).is_file()
    output = capsys.readouterr()
    [line] = [line for line in (output.out + output.err).splitlines() if "stopped" in line]
    assert all(word in line for word in ("ci_infra", "OSError", "Too many open files"))


def test_each_tool_call_of_the_agent_logs_one_line_with_the_tool_and_its_outcome(
    store: InMemoryRoadmapStore,
    stage_repo: StageRepo,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """The agent phase writes one line for each tool call, as the implement agent does, so a
    person sees what the agent does while it runs (#8205). A line holds no argument."""
    folders = _prepared(store, stage_repo, tmp_path, now=datetime.now(UTC))
    script = ModelScript(
        tool_call("write_file", path=f"{ROOT}/design.md", content="# Design\n\nSECRETTEXT\n"),
        say("done"),
    )

    _agent(folders, script)

    output = capsys.readouterr()
    log = output.out + output.err
    assert "agent call 1: write_file ok" in log
    assert "SECRETTEXT" not in log


def test_a_stage_run_that_fails_after_the_first_request_keeps_its_spend_record(
    store: InMemoryRoadmapStore,
    stage_repo: StageRepo,
    tmp_path: Path,
    spend_ledger: SpendLedger,
) -> None:
    """A completed model request before a failure keeps its spend ledger row (#8894). The failed
    second request leaves no response and no ledger row, so it is not counted."""
    import contextlib
    import sqlite3

    folders = _prepared(store, stage_repo, tmp_path, now=datetime.now(UTC))
    script = ModelScript(
        tool_call("read_file", path=f"{ROOT}/proposal.md"),
        ModelAPIError("test-model", "model failure"),
    )

    outcome = _agent(folders, script)

    assert outcome is not None
    assert (outcome.end, outcome.requests) == (StageEnd.PROVIDER, 1)
    with contextlib.closing(sqlite3.connect(spend_ledger.db_path)) as conn:
        rows = conn.execute(
            "SELECT request_type, stage FROM ai_spend_records ORDER BY id"
        ).fetchall()
    assert rows == [("agent_run", "stage")]
