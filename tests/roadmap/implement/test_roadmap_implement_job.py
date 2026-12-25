"""`devops roadmap implement` as a job (#2665, #8040): one agent run on the change of an item, and
the writes of `publish`. Git runs for real on a clone with an `origin`; GitHub, `openspec` and
`pre-commit` are faked at their edges, and the model is scripted."""

from __future__ import annotations

import json
import subprocess
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from pydantic_ai._model_errors import http_status_category
from pydantic_ai.exceptions import ModelHTTPError

from devops_cli.ai.client.models import AICredentialsError
from devops_cli.exceptions import RoadmapImplementError
from devops_cli.exceptions.security import SecurityError
from devops_cli.roadmap.implement import implement_phases as phases
from devops_cli.roadmap.phases.files import RunFolders
from tests.support.fakes.process import ProcessAnswer, ProcessCall
from tests.support.git_calls import git
from tests.support.model_script import ModelScript, say
from tests.support.roadmap_implement import (
    BRANCH,
    PULL,
    WINDOW,
    JobWorld,
    run_implement_phases,
)

pytestmark = pytest.mark.live("git")

MARKER = "<!-- devops roadmap implement -->"


def _record(world: JobWorld) -> tuple[str | None, dict[str, str]]:
    item = world.store.item(world.number)
    assert item is not None
    return item.status, {str(k): v for k, v in item.job_record.items() if v is not None}


def test_a_planned_item_gets_one_commit_and_a_draft_that_closes_it(
    planned_world: JobWorld,
) -> None:
    applied = planned_world.run(planned_world.delivers())

    status, record = _record(planned_world)
    assert (applied.drafted, planned_world.origin_log()) == (
        (1,),
        ["fix(roadmap): keep the last comment"],
    )
    assert (status, record["implement.result"], record["implement.pr"]) == (
        "In Review",
        "drafted",
        str(PULL),
    )
    (edit,) = planned_world.sent("PATCH", f"pulls/{PULL}")
    assert edit["body"].startswith(
        "- The job keeps every comment.\n\n"
        "The job drops the last comment of a thread (#1).\nIt must keep it.\n\nCloses #1\n"
    )
    assert planned_world.pull.ready_calls == []


def test_a_run_with_no_commit_blocks_the_item_and_pushes_nothing(
    planned_world: JobWorld,
) -> None:
    applied = planned_world.run(ModelScript(say("The premise of the item is false.")))

    status, record = _record(planned_world)
    assert (applied.stopped, status, record["implement.stopped"]) == ((1,), "Blocked", "agent")
    assert planned_world.repo.origin_git("branch", "--list", BRANCH) == ""
    assert planned_world.sent("POST", "pulls") == []
    assert "The premise of the item is false." in planned_world.issue_comments()[-1]


def test_a_change_with_no_archive_stops_the_item_at_the_readiness_of_the_draft(
    planned_world: JobWorld,
) -> None:
    applied = planned_world.run(planned_world.delivers(archive=False))

    _, record = _record(planned_world)
    assert (applied.stopped, record["implement.stopped"]) == ((1,), "ready")


def test_the_pull_request_comment_names_what_the_repository_lacks(job_world: JobWorld) -> None:
    job_world.run(job_world.delivers())

    comments = [body["body"] for body in job_world.sent("POST", f"issues/{PULL}/comments")]
    assert any("Makefile" in body and MARKER in body for body in comments)


def test_the_run_in_one_process_installs_no_git_hook(job_world: JobWorld) -> None:
    job_world.repo.track({".pre-commit-config.yaml": "repos: []\n"})

    job_world.run(job_world.delivers())

    runs = [call.argv[1] for call in job_world.programs.calls if call.argv[0] == "pre-commit"]
    assert runs
    assert set(runs) == {"run"}


def _commit(path: Path) -> None:
    (path / "note.txt").write_text("a note\n", encoding="utf-8")
    git(path, "add", "-A")
    git(path, "commit", "-q", "-m", "docs: add the note")


def test_the_phases_hand_the_run_over_in_the_run_folder(
    job_world: JobWorld, tmp_path_factory: pytest.TempPathFactory
) -> None:
    folders = RunFolders(tmp_path_factory.mktemp("run"))
    (target,) = job_world.plan().selected
    state = phases.prepare_implement(job_world.store, job_world.plan().repo, target, folders)
    assert isinstance(state, phases.ImplementState)
    sent = len(job_world.api.sent)
    clone = folders.work / "model-clone"
    job_world.programs.calls.clear()

    script = ModelScript(say("Done."), effects={1: lambda: _commit(clone)})
    phases.agent_implement(folders, phases.AgentTools(script.model(), WINDOW))

    # The agent phase holds no GitHub credential: it sends GitHub no request.
    assert len(job_world.api.sent) == sent
    assert phases.read_implement_outcome(folders).stop is None


def test_a_claim_before_publish_ends_the_run_with_no_push(job_world: JobWorld) -> None:
    tip = job_world.repo.origin_git("rev-parse", BRANCH)
    delivery = job_world.delivery()

    def claimed() -> None:
        delivery()
        job_world.store.add_label(job_world.number, "owner/human")

    applied = job_world.run(ModelScript(say("Done."), effects={1: claimed}))

    assert (applied.yielded, job_world.repo.origin_git("rev-parse", BRANCH)) == ((1,), tip)


# ── The process that holds the App key ────────────────────────────────────────────────────


def _apply(world: JobWorld, plan: Any, script: ModelScript) -> phases.ImplementApplied:
    return run_implement_phases(world.store, plan, model=script.model(), window=WINDOW)


def _edges(world: JobWorld) -> tuple[int, int]:
    """The count of the requests to GitHub and of the programs that started."""
    return len(world.api.sent), len(world.programs.calls)


@pytest.mark.parametrize(
    "settings",
    [
        {"roadmap": {"implement": {"in_runner": False}}},
        {"service": {"github_app": {"token_repository": "example/other"}}},
    ],
    ids=["no-runner", "token-of-another-repository"],
)
def test_a_process_that_may_not_run_the_job_does_nothing_and_stays_as_it_is(
    job_world: JobWorld,
    config: Callable[..., Path],
    settings: dict[str, Any],
) -> None:
    from devops_cli.roadmap.phases.guard import require_runner

    plan = job_world.plan()
    config(settings)
    before = _edges(job_world)

    with pytest.raises(RoadmapImplementError) as refused:
        require_runner(plan.repo)

    assert refused.value.error_code == "ROADMAP_IMPLEMENT_REFUSED"
    assert _edges(job_world) == before


def test_the_job_makes_its_process_unreadable_before_it_does_any_work(
    job_world: JobWorld, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The shell of the agent runs as the user of the job, so `deny_environment_reads` clears its
    dumpable flag (#2667). The spy replaces the kernel call, which would change the test run."""
    from devops_cli.core import process_hardening

    seen: list[tuple[int, int]] = []
    monkeypatch.setattr(
        process_hardening, "_prctl", lambda *_args: (seen.append(_edges(job_world)), 0)[1]
    )
    before = _edges(job_world)

    process_hardening.deny_environment_reads()

    assert seen == [before]


def test_the_job_runs_nothing_when_the_kernel_refuses_to_clear_the_flag(
    job_world: JobWorld, monkeypatch: pytest.MonkeyPatch
) -> None:
    from devops_cli.core import process_hardening

    monkeypatch.setattr("devops_cli.core.process_hardening._prctl", lambda *_args: -1)
    before = _edges(job_world)

    with pytest.raises(RoadmapImplementError, match="PR_SET_DUMPABLE"):
        process_hardening.deny_environment_reads()

    assert _edges(job_world) == before


@pytest.mark.parametrize(
    "refusal",
    [
        ModelHTTPError(401, "example-model", {"error": "no"}),
        ModelHTTPError.for_category(
            http_status_category(402), status_code=402, model_name="example-model"
        ),
    ],
    ids=["refused-key", "spent-quota"],
)
def test_a_refused_key_stops_the_whole_run_and_not_only_the_item(
    job_world: JobWorld, refusal: ModelHTTPError
) -> None:
    with pytest.raises(AICredentialsError) as raised:
        job_world.run(ModelScript(refusal))
    assert raised.value.error_code == "LLM_INFERENCE_ERROR"

    assert job_world.issue_comments() == []


# ── What stops before and after the agent ─────────────────────────────────────────────────


def test_a_claim_made_before_prepare_ends_the_run_before_the_agent(job_world: JobWorld) -> None:
    plan = job_world.plan()
    job_world.store.add_label(job_world.number, "owner/human")
    tip = job_world.repo.origin_git("rev-parse", BRANCH)
    script = ModelScript(say("Done."))

    applied = _apply(job_world, plan, script)

    assert (applied.yielded, script.seen, job_world.repo.origin_git("rev-parse", BRANCH)) == (
        (1,),
        [],
        tip,
    )


def test_a_claim_beats_the_stop_of_a_run(planned_world: JobWorld) -> None:
    def claimed() -> None:
        planned_world.store.add_label(planned_world.number, "owner/human")

    applied = planned_world.run(ModelScript(say("Stuck."), effects={1: claimed}))

    status, record = _record(planned_world)
    assert (applied.yielded, applied.stopped, status == "Blocked") == ((1,), (), False)
    assert record["implement.result"] == "yielded"


def test_a_secret_in_the_path_of_a_conflicted_file_reaches_neither_comment_nor_record(
    job_world: JobWorld,
) -> None:
    """The branch and `main` both add a source file, so the rebase stops on it."""
    secret = "ghp_" + "a" * 36
    name = f"src/{secret}.py"
    repo = job_world.repo
    repo.git("switch", "-q", "-c", "stage-side", f"origin/{BRANCH}")
    repo.track({name: "The branch.\n"})
    repo.git("push", "-q", "--force", "origin", f"stage-side:{BRANCH}")
    repo.git("switch", "-q", "main")
    repo.track({name: "Main.\n"})

    applied = job_world.run(ModelScript(say("Done.")))

    _, record = _record(job_world)
    comment = job_world.issue_comments()[0]
    assert (applied.stopped, record["implement.failure"]) == ((1,), "conflict")
    assert "src/" in comment
    assert secret not in comment + json.dumps(record)


def test_a_command_that_the_process_runner_refuses_stops_as_a_refused_tool(
    job_world: JobWorld,
) -> None:
    def refuse(_call: ProcessCall) -> subprocess.CompletedProcess[str]:
        raise SecurityError("Prohibited dangerous environment variable override: 'PYTEST_ADDOPTS'")

    job_world.repo.track({".pre-commit-config.yaml": "repos: []\n"})
    job_world.programs.answer("pre-commit", ProcessAnswer(side_effect=refuse))

    applied = job_world.run(job_world.delivers())

    _, record = _record(job_world)
    assert (applied.stopped, record["implement.failure"]) == ((1,), "refused_tool")
