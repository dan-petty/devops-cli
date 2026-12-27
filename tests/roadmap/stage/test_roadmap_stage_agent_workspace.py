"""The workspace of the stage agent (#8039): ready before the first model request.

The agent phase runs in a real temporary git repository, with a stub origin and a clone on the
issue branch. `pre-commit` is faked at the process edge; git runs for real. The phase checks the
branch, records `pre-commit --version`, installs the hooks from the trusted copy of the
configuration in the environment of the agent shell, logs what the repository lacks, and gives the
agent a neutral task text.
"""

from __future__ import annotations

import subprocess
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

from devops_cli.ai.task_loader import load_task_prompt
from devops_cli.config.constants import CONST_PRE_COMMIT_CONFIG_FILENAME
from devops_cli.github.rate_limiter import get_github_rate_limiter
from devops_cli.roadmap.phases.files import RunFolders
from devops_cli.roadmap.stage.stage_agent import STAGE_CHECKS
from devops_cli.roadmap.stage.stage_job_phases import (
    AgentComment,
    StageAgentInput,
    StageEnd,
    StageOutcome,
    prepare_stage_job,
    run_stage_agent,
    stage_task,
)
from tests.support.fakes.process import ProcessCall, ProcessFake
from tests.support.fakes.roadmap_store import InMemoryRoadmapStore
from tests.support.github_identity import fail_the_github_lookup
from tests.support.model_script import ModelScript, say, tool_call
from tests.support.roadmap_stage import STAGE_REPO, StageRepo, run_git, seed_stageable
from tests.support.roadmap_stage_phases import PreCommit

if TYPE_CHECKING:
    from syrupy.assertion import SnapshotAssertion

    from tests.support.fakes.github import GitHubApiFake

pytestmark = [pytest.mark.usefixtures("keyring_store"), pytest.mark.live("git")]

CONFIG = "repos:\n  - repo: local\n    hooks: []\n"
MAKEFILE = "install:\nlint:\ntest:\nbuild:\n"
CHANGE = "1-the-job-drops-a-comment"


@pytest.fixture(autouse=True)
def _fake_github(github_api: GitHubApiFake) -> None:
    """Provide the fake GitHub API and GraphQL quota for the snapshot reads of `prepare`."""
    get_github_rate_limiter().update_quota(
        "graphql", remaining=5000, limit=5000, reset_epoch=time.time() + 600.0
    )


@pytest.fixture
def store() -> InMemoryRoadmapStore:
    return InMemoryRoadmapStore(repo=STAGE_REPO)


def _prepared(
    store: InMemoryRoadmapStore, repo: StageRepo, tmp_path: Path, *, track: dict[str, str]
) -> RunFolders:
    """The run folder that `prepare` handed on, from a repository that tracks `track`."""
    if track:
        repo.track(track)
    folders = RunFolders(tmp_path / "run").make()
    number = seed_stageable(store)
    run = prepare_stage_job(
        store, folders, repo=STAGE_REPO, item=number, source=repo.clone, now=datetime.now(UTC)
    )
    assert run is None
    return folders


def _clone(folders: RunFolders) -> Path:
    return folders.work / "model-clone"


def _agent(folders: RunFolders, script: ModelScript) -> StageOutcome | None:
    """The agent phase in a process with no GitHub login, as its container is."""
    with pytest.MonkeyPatch.context() as patch:
        fail_the_github_lookup(patch)
        return run_stage_agent(folders, model=script.model())


def _prompts(script: ModelScript) -> str:
    """The text of the user prompts that the model saw in its first request."""
    return "\n".join(
        str(part.content)
        for message in script.seen[0]
        for part in getattr(message, "parts", ())
        if type(part).__name__ == "UserPromptPart"
    )


def _log(capsys: pytest.CaptureFixture[str]) -> str:
    output = capsys.readouterr()
    return output.out + output.err


def test_a_ready_checkout_runs_the_model_after_the_version_and_the_hook_install(
    store: InMemoryRoadmapStore,
    stage_repo: StageRepo,
    process_fake: ProcessFake,
    tmp_path: Path,
) -> None:
    pre_commit = PreCommit(process_fake)
    folders = _prepared(
        store, stage_repo, tmp_path, track={CONST_PRE_COMMIT_CONFIG_FILENAME: CONFIG}
    )
    script = ModelScript(say("done"))

    outcome = _agent(folders, script)

    assert outcome is not None
    assert (outcome.end, len(script.seen)) == (StageEnd.ENDED, 1)
    assert [call[0] for call in pre_commit.calls] == ["--version", "install"]
    assert "--install-hooks" in pre_commit.calls[1]


def test_a_wrong_branch_ends_the_phase_before_any_model_request(
    store: InMemoryRoadmapStore,
    stage_repo: StageRepo,
    process_fake: ProcessFake,
    tmp_path: Path,
) -> None:
    pre_commit = PreCommit(process_fake)
    folders = _prepared(store, stage_repo, tmp_path, track={})
    run_git(_clone(folders), "switch", "-q", "-c", "other")
    script = ModelScript(say("done"))

    outcome = _agent(folders, script)

    assert outcome is not None
    assert (outcome.end, script.seen, pre_commit.calls) == (StageEnd.SETUP, [], [])


def test_a_checkout_behind_origin_runs_the_model(
    store: InMemoryRoadmapStore,
    stage_repo: StageRepo,
    process_fake: ProcessFake,
    tmp_path: Path,
) -> None:
    """The plan branch starts at the staged commit, and the default branch may move after it."""
    PreCommit(process_fake)
    folders = _prepared(store, stage_repo, tmp_path, track={})
    stage_repo.track({"NEWS.md": "news\n"})
    run_git(_clone(folders), "fetch", "-q", "origin")
    script = ModelScript(say("done"))

    outcome = _agent(folders, script)

    assert outcome is not None
    assert (outcome.end, len(script.seen)) == (StageEnd.ENDED, 1)


def test_a_missing_pre_commit_ends_the_phase_as_setup_before_any_model_request(
    store: InMemoryRoadmapStore,
    stage_repo: StageRepo,
    process_fake: ProcessFake,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    pre_commit = PreCommit(process_fake, status=127, output="Executable 'pre-commit' not found")
    folders = _prepared(
        store, stage_repo, tmp_path, track={CONST_PRE_COMMIT_CONFIG_FILENAME: CONFIG}
    )
    script = ModelScript(say("done"))

    outcome = _agent(folders, script)

    assert outcome is not None
    assert (outcome.end, script.seen) == (StageEnd.SETUP, [])
    assert [call[0] for call in pre_commit.calls] == ["--version"]
    assert "setup" in _log(capsys)


def test_the_hooks_are_installed_from_the_configuration_of_the_base_commit(
    store: InMemoryRoadmapStore,
    stage_repo: StageRepo,
    process_fake: ProcessFake,
    tmp_path: Path,
) -> None:
    pre_commit = PreCommit(process_fake)
    folders = _prepared(
        store, stage_repo, tmp_path, track={CONST_PRE_COMMIT_CONFIG_FILENAME: CONFIG}
    )
    (_clone(folders) / CONST_PRE_COMMIT_CONFIG_FILENAME).write_text("repos: []\n", encoding="utf-8")

    _agent(folders, ModelScript(say("done")))

    assert pre_commit.configs == [CONFIG]


def test_a_repository_with_no_hook_configuration_installs_no_hook_and_goes_on(
    store: InMemoryRoadmapStore,
    stage_repo: StageRepo,
    process_fake: ProcessFake,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    pre_commit = PreCommit(process_fake)
    folders = _prepared(store, stage_repo, tmp_path, track={"Makefile": MAKEFILE})
    script = ModelScript(say("done"))

    outcome = _agent(folders, script)

    assert outcome is not None
    assert (outcome.end, len(script.seen)) == (StageEnd.ENDED, 1)
    assert [call[0] for call in pre_commit.calls] == ["--version"]
    assert CONST_PRE_COMMIT_CONFIG_FILENAME in _log(capsys)


def test_a_failed_hook_install_ends_the_phase_as_setup_before_any_model_request(
    store: InMemoryRoadmapStore,
    stage_repo: StageRepo,
    process_fake: ProcessFake,
    tmp_path: Path,
) -> None:
    class Failing(PreCommit):
        def _answer(self, call: ProcessCall) -> subprocess.CompletedProcess[str]:
            done = super()._answer(call)
            fails = call.argv[1] == "install"
            return subprocess.CompletedProcess(call.argv, 1 if fails else 0, done.stdout, "")

    Failing(process_fake)
    folders = _prepared(
        store, stage_repo, tmp_path, track={CONST_PRE_COMMIT_CONFIG_FILENAME: CONFIG}
    )
    script = ModelScript(say("done"))

    outcome = _agent(folders, script)

    assert outcome is not None
    assert (outcome.end, script.seen) == (StageEnd.SETUP, [])


@pytest.mark.parametrize(
    ("files", "named"),
    [
        pytest.param({}, ["Makefile"], id="no-makefile"),
        pytest.param({"Makefile": "test:\n"}, ["install", "lint", "build"], id="few-targets"),
    ],
)
def test_a_repository_with_no_makefile_or_few_targets_warns_in_the_log_and_the_task(
    store: InMemoryRoadmapStore,
    stage_repo: StageRepo,
    process_fake: ProcessFake,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    files: dict[str, str],
    named: list[str],
) -> None:
    PreCommit(process_fake)
    folders = _prepared(
        store,
        stage_repo,
        tmp_path,
        track={CONST_PRE_COMMIT_CONFIG_FILENAME: CONFIG, **files},
    )
    script = ModelScript(say("done"))

    outcome = _agent(folders, script)

    assert outcome is not None
    assert outcome.end is StageEnd.ENDED
    for text in (_log(capsys), _prompts(script)):
        assert all(word in text for word in named)
        assert "Warning:" in text


@pytest.mark.live("sh", "test", "git")
def test_a_commit_of_the_agent_runs_the_installed_hook_in_the_environment_of_the_install(
    store: InMemoryRoadmapStore,
    stage_repo: StageRepo,
    process_fake: ProcessFake,
    tmp_path: Path,
) -> None:
    """The same `HOME`, `PATH` and `PRE_COMMIT_HOME` reach the install, the shell of the agent and
    the hook that the agent's `git commit` starts."""
    seen = tmp_path / "hook-env"
    config = (
        "repos:\n  - repo: local\n    hooks:\n      - id: record\n        name: record\n"
        f"        entry: sh -c 'printenv HOME PRE_COMMIT_HOME PATH > {seen}'\n"
        "        language: system\n        always_run: true\n        pass_filenames: false\n"
    )
    pre_commit = PreCommit(
        process_fake,
        install_hook_script=f"#!/bin/sh\nprintenv HOME PRE_COMMIT_HOME PATH > '{seen}'\n",
    )
    folders = _prepared(
        store, stage_repo, tmp_path, track={CONST_PRE_COMMIT_CONFIG_FILENAME: config}
    )
    shell_env = tmp_path / "shell-env"
    script = ModelScript(
        tool_call(
            "shell",
            command=(
                f"printenv HOME PRE_COMMIT_HOME PATH > {shell_env}; "
                f"echo a > a.txt; git add a.txt; git commit -q -m 'docs: a'"
            ),
        ),
        say("done"),
    )

    _agent(folders, script)

    install = pre_commit.environments[1]
    keys = ("HOME", "PRE_COMMIT_HOME", "PATH")
    installed = [install[key] for key in keys]
    *hook_vars, hook_path = seen.read_text(encoding="utf-8").splitlines()
    # git puts its own exec path first on the PATH of a hook.
    assert (hook_vars, hook_path.endswith(installed[-1])) == (installed[:-1], True)
    assert shell_env.read_text(encoding="utf-8").splitlines() == installed
    assert run_git(_clone(folders), "log", "-1", "--format=%s") == "docs: a"


def test_the_agent_has_one_check_and_it_is_openspec_validate_with_strict() -> None:
    assert len(STAGE_CHECKS) == 1


def _inputs() -> StageAgentInput:
    return StageAgentInput(
        repo="example/roadmap",
        item=7,
        title="fix(roadmap): the job drops a comment",
        url="https://github.com/example/roadmap/issues/7",
        body="The job drops the last comment of a thread.",
        comments=(
            AgentComment(
                number=1,
                author="octocat",
                at=datetime(2026, 12, 1, 9, 30, tzinfo=UTC),
                text="It happens on every thread.",
            ),
        ),
        base="0123456789abcdef0123456789abcdef01234567",
        default="main",
        branch="fix/7-the-job-drops-a-comment",
        change="7-the-job-drops-a-comment",
        deadline=datetime(2026, 12, 1, 12, 0, tzinfo=UTC),
    )


def test_the_instructions_of_the_agent_match_the_snapshot(snapshot: SnapshotAssertion) -> None:
    assert load_task_prompt("roadmap_stage_coder.md") == snapshot


def test_the_instructions_hold_the_pending_agent_and_person_rules() -> None:
    prompt = load_task_prompt("roadmap_stage_coder.md")
    normalized = " ".join(prompt.split())

    assert "Pending an agent:" in normalized
    assert "Pending a person:" in normalized
    assert "SECURITY.md" in normalized
    assert "Agent Steps" in normalized
    assert "review" in normalized
    assert "comment" in normalized


def _stage_prompt() -> str:
    return " ".join(load_task_prompt("roadmap_stage_coder.md").split())


def test_the_stage_prompt_lists_what_the_implement_agent_can_reach() -> None:
    """#11561: the plan held a task that read the profile store of the cluster. #11328: the pod of
    the agent reaches named public hosts only."""
    reach = (
        "The implement agent can reach only the checkout, the model gateway, GitHub and the package "
        "hosts of Python, npm, OpenTofu and Ansible. A proxy refuses each other public host, for "
        "you too."
    )
    forbid = "Write no task that needs a refused host, the cluster, a metric store or a provider account."
    text = _stage_prompt()

    assert reach in text, f"missing rule: {reach}"
    assert forbid in text, f"missing rule: {forbid}"


def test_the_stage_prompt_marks_a_read_that_runs_after_the_merge_as_pending_an_agent() -> None:
    rule = (
        "Write a read that can run after the merge as a plain bullet starting `Pending an agent:` "
        "that names the read and gives its command in a code span."
    )

    assert rule in _stage_prompt(), f"missing rule: {rule}"


def test_the_stage_prompt_returns_the_item_when_its_wanted_result_is_a_live_read() -> None:
    rule = (
        "When the wanted result of the item is, or first needs, a live read that needs the "
        "cluster, a metric store or a provider account, write the verdict `false` and name the "
        "read on that line. The job then returns the item."
    )

    assert rule in _stage_prompt(), f"missing rule: {rule}"


def test_the_task_text_of_an_item_matches_the_snapshot(snapshot: SnapshotAssertion) -> None:
    warnings = ("Warning: the repository has no `Makefile`.",)

    assert stage_task(_inputs(), Path("/run/work/github"), warnings) == snapshot


def test_the_task_text_of_a_rejected_plan_names_the_reason_as_data() -> None:
    inputs = _inputs().model_copy(update={"rejected": "The plan changes too much."})

    text = stage_task(inputs, Path("/run/work/github"), ())

    assert "rejected" in text
    assert "The plan changes too much." in text
