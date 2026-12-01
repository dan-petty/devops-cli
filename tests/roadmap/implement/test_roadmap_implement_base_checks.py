"""The implement job spends no repair round on a verification command that cannot pass (#7983): it
proves on the base a documents check that the toolchain of the repository does not declare, and a
plan request ends the repair rounds of a verification.

Git runs for real on a clone with an `origin`. The model is scripted. The commands of the project
are answered at the process edge.
"""

from __future__ import annotations

import json
import subprocess

import pytest

from devops_cli.roadmap.failure import ACTION_BY_CLASS, FailureAction, FailureClass
from devops_cli.roadmap.stores.store import ImplementRecordKey, Item
from tests.support.fakes.process import ProcessAnswer, ProcessCall
from tests.support.implement_step import command_text
from tests.support.model_script import ModelScript, say, tool_calls
from tests.support.roadmap_implement import (
    SHOUT,
    TASKS,
    TICKED_ALL,
    TICKED_FIRST,
    JobWorld,
    group_one_calls,
    group_two_calls,
    undeclare_steps,
)

pytestmark = pytest.mark.usefixtures("keyring_store")

CHECK = "uv run devops ci docs"
FINDING = "k8s/README.md:12: unknown command 'gitops' under 'devops argo'."


def _names_the_check(tasks: str) -> str:
    return tasks.replace("uv run devops docs check", CHECK)


PLAN = _names_the_check(TASKS)


@pytest.fixture
def staged_tasks() -> str:
    return PLAN


def _two_groups(*more: str) -> ModelScript:
    """The replies of a model that completes group 1 and group 2, then says each of `more`."""
    return ModelScript(
        tool_calls(*group_one_calls()),
        say("Group 1 is done."),
        say("Group 1 is done."),
        tool_calls(*group_two_calls(_names_the_check(TICKED_ALL))),
        say("Group 2 is done."),
        *(say(text) for text in more),
    )


def _answer(world: JobWorld, *statuses: int, writes: str | None = None) -> None:
    """Each run of the check exits with the next of `statuses`, and the last one repeats. With
    `writes`, a run also writes that file in the checkout."""
    runs: list[int] = []

    def answer(call: ProcessCall) -> subprocess.CompletedProcess[str]:
        status = statuses[min(len(runs), len(statuses) - 1)]
        runs.append(status)
        if writes is not None:
            assert call.cwd is not None
            (call.cwd / writes).write_text("A report.\n", encoding="utf-8")
        return subprocess.CompletedProcess(
            call.argv, status, stdout=f"{FINDING}\n" if status else "", stderr=""
        )

    world.programs.answer(
        lambda call: command_text(call).startswith(CHECK), ProcessAnswer(side_effect=answer)
    )


def _runs(world: JobWorld) -> int:
    return sum(command_text(call).startswith(CHECK) for call in world.programs.calls)


def _stopped_item(world: JobWorld) -> Item:
    item = world.store.item(1)
    assert item is not None
    return item


def test_a_check_that_fails_on_the_unchanged_checkout_stops_the_item_before_the_model(
    job_world: JobWorld,
) -> None:
    undeclare_steps(job_world.repo)
    _answer(job_world, 1)
    script = _two_groups()

    applied = job_world.run(script)

    record = _stopped_item(job_world).job_record
    report = "\n".join(job_world.issue_comments())
    assert (applied.stopped, script.seen, _runs(job_world)) == ((1,), [], 1)
    assert record[ImplementRecordKey.FAILURE] == "plan_defect"
    assert ACTION_BY_CLASS[FailureClass.PLAN_DEFECT] is not FailureAction.RETRY
    assert f"Failed check: `{CHECK}`" in report
    assert FINDING in report
    assert job_world.origin_log() == ["fix(roadmap): plan"]


def test_a_check_that_a_signal_ends_before_the_model_keeps_the_class_of_the_signal(
    job_world: JobWorld,
) -> None:
    undeclare_steps(job_world.repo)
    _answer(job_world, 137)
    script = _two_groups()

    job_world.run(script)

    failure = _stopped_item(job_world).job_record[ImplementRecordKey.FAILURE]
    assert (script.seen, failure) == ([], "oom")


def test_a_check_that_passes_on_the_unchanged_checkout_keeps_its_repair_rounds(
    job_world: JobWorld,
) -> None:
    undeclare_steps(job_world.repo)
    # The check passes before the first step, fails on the change of group 2, and passes after
    # the repair round.
    _answer(job_world, 0, 1, 0)

    applied = job_world.run(_two_groups("Fixed the document."))

    assert (applied.drafted, applied.stopped, _runs(job_world)) == ((1,), (), 3)


def test_a_check_that_the_toolchain_declares_runs_in_its_step_only(job_world: JobWorld) -> None:
    _answer(job_world, 0)

    applied = job_world.run(_two_groups())

    assert (applied.drafted, _runs(job_world)) == ((1,), 1)


def _answer_and_see(world: JobWorld, status: int) -> list[bool]:
    """Each run of the check exits with `status`. The list takes, for each run, whether the
    checkout held the code of group 1."""
    saw: list[bool] = []

    def answer(call: ProcessCall) -> subprocess.CompletedProcess[str]:
        assert call.cwd is not None
        saw.append((call.cwd / "src/devops_cli/shout.py").exists())
        return subprocess.CompletedProcess(
            call.argv, status, stdout=f"{FINDING}\n" if status else "", stderr=""
        )

    world.programs.answer(
        lambda call: command_text(call).startswith(CHECK), ProcessAnswer(side_effect=answer)
    )
    return saw


def _group_two() -> ModelScript:
    return ModelScript(
        tool_calls(*group_two_calls(_names_the_check(TICKED_ALL))), say("Group 2 is done.")
    )


@pytest.mark.parametrize("staged_tasks", [_names_the_check(TICKED_FIRST)])
@pytest.mark.parametrize("staged_files", [{"src/devops_cli/shout.py": SHOUT}])
def test_a_branch_that_holds_work_proves_the_check_on_the_base(job_world: JobWorld) -> None:
    undeclare_steps(job_world.repo)
    saw = _answer_and_see(job_world, 1)
    script = _group_two()

    applied = job_world.run(script)

    failure = _stopped_item(job_world).job_record[ImplementRecordKey.FAILURE]
    assert (applied.stopped, script.seen, failure) == ((1,), [], "plan_defect")
    assert saw == [False]


@pytest.mark.parametrize("staged_tasks", [_names_the_check(TICKED_FIRST)])
@pytest.mark.parametrize("staged_files", [{"src/devops_cli/shout.py": SHOUT}])
def test_the_steps_see_the_work_of_the_branch_after_the_proof(job_world: JobWorld) -> None:
    undeclare_steps(job_world.repo)
    saw = _answer_and_see(job_world, 0)

    applied = job_world.run(_group_two())

    assert (applied.drafted, saw) == ((1,), [False, True])


def _asks_for(new: str) -> str:
    """The last message of an agent that asks to replace the check with the command `new`."""
    request = {
        "kind": "command",
        "group": 2,
        "defect": "the command fails on the unchanged base",
        "evidence": "it exits 1 with my changes stashed",
        "old": CHECK,
        "new": new,
    }
    return f"```plan-request\n{json.dumps(request)}\n```"


def test_a_plan_request_in_a_repair_turn_ends_the_rounds(job_world: JobWorld) -> None:
    _answer(job_world, 1)
    asks = _asks_for("uv run --locked --script scripts/check.py")

    applied = job_world.run(_two_groups(asks))

    record = _stopped_item(job_world).job_record
    assert (applied.stopped, _runs(job_world)) == ((1,), 2)
    assert record[ImplementRecordKey.FAILURE] == "plan_defect"
    assert record[ImplementRecordKey.LEFT_ACTION] == "wait"


def test_an_allowed_plan_request_in_a_repair_turn_amends_the_plan_at_once(
    job_world: JobWorld,
) -> None:
    _answer(job_world, 1)
    asks = _asks_for("uv run devops docs check")
    # The group runs again after the amendment, and its new check passes.
    script = ModelScript(
        tool_calls(*group_one_calls()),
        say("Group 1 is done."),
        say("Group 1 is done."),
        tool_calls(*group_two_calls(_names_the_check(TICKED_ALL))),
        say("Group 2 is done."),
        say(asks),
        tool_calls(*group_two_calls(TICKED_ALL)),
        say("Group 2 is done."),
    )

    applied = job_world.run(script)

    (comment,) = job_world.sent("POST", "issues/5/comments")
    assert (applied.drafted, _runs(job_world)) == ((1,), 2)
    assert f"`{CHECK}` -> `uv run devops docs check`" in comment["body"]


def test_the_first_step_starts_clean_after_a_check_that_writes_a_file(job_world: JobWorld) -> None:
    undeclare_steps(job_world.repo)
    _answer(job_world, 0, writes="report.txt")

    applied = job_world.run(_two_groups())

    assert (applied.drafted, applied.stopped) == ((1,), ())


def test_a_plan_request_in_a_fix_step_keeps_its_rounds(job_world: JobWorld) -> None:
    """The job judges no request of a fix step, so the request there ends no round."""
    job_world.repo.track({".pre-commit-config.yaml": "repos:\n  - repo: local\n    hooks: []\n"})
    hook_runs: list[int] = []

    def hook(call: ProcessCall) -> subprocess.CompletedProcess[str]:
        hook_runs.append(1)
        status = 1 if len(hook_runs) == 1 else 0
        return subprocess.CompletedProcess(call.argv, status, stdout="error: hook\n", stderr="")

    job_world.programs.answer(
        lambda call: "--hook-stage pre-push" in command_text(call),
        ProcessAnswer(side_effect=hook),
    )
    # The check passes in group 2, fails in the first turn of the fix step, and passes next.
    _answer(job_world, 0, 1, 0)
    changed = SHOUT + "\n\nVALUE = 1\n"
    asks = _asks_for("uv run devops docs check")
    script = ModelScript(
        tool_calls(*group_one_calls()),
        say("Group 1 is done."),
        say("Group 1 is done."),
        tool_calls(*group_two_calls(_names_the_check(TICKED_ALL))),
        say("Group 2 is done."),
        tool_calls(("write_file", {"path": "src/devops_cli/shout.py", "content": changed})),
        say(asks),
        say(asks),
        say("Fixed the check."),
    )

    applied = job_world.run(script)

    assert (applied.drafted, _runs(job_world)) == ((1,), 3)
