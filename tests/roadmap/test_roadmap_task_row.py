"""Tests for the `task` row of the roadmap Service: the due check, the Job and the step (#10748)."""

from __future__ import annotations

import subprocess
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import TYPE_CHECKING, Any, cast

import pytest
from typer.testing import CliRunner

from devops_cli.ai.client.models import AIClientError
from devops_cli.commands.roadmap import app as roadmap_app
from devops_cli.config.constants import (
    CONST_ROADMAP_TASK_UPDATE_END_MARKER,
    CONST_ROADMAP_TASK_UPDATE_START_MARKER,
)
from devops_cli.exceptions import DevOpsCLIError
from devops_cli.exceptions.git import (
    GitHubOperationError,
    GitHubRateLimitError,
    GitHubUnreadError,
    GitNetworkError,
    GitOperationError,
)
from devops_cli.exceptions.roadmap import SharedStateUnavailableError
from devops_cli.github.repo_ref import RepoRef, ServiceRow
from devops_cli.k8s.cluster_job import task_job_labels, task_job_name
from devops_cli.k8s.cluster_job_api import ClusterJob, JobState
from devops_cli.roadmap.run import DEFAULT_DUE_TABLE, _run_task_adapter
from devops_cli.roadmap.stores.store import (
    CloseReason,
    ImplementRecordKey,
    Item,
    ItemField,
    TaskRecordKey,
)
from devops_cli.roadmap.sweep import SWEEP_EVENTS, rows_of_event_first
from devops_cli.roadmap.task_due import (
    TaskWait,
    due_tasks,
    follow_ups,
    runnable_tasks,
    task_action_marker,
    task_candidate,
    task_cycles,
    task_text_hash,
    task_wait,
)
from devops_cli.roadmap.task_publish import _with_update_section
from tests.support.fakes.roadmap_store import InMemoryRoadmapStore

if TYPE_CHECKING:
    from devops_cli.k8s.cluster_job_api import ClusterJobs
    from tests.support.fakes.kubernetes import FakeCluster

pytestmark = pytest.mark.usefixtures("keyring_store")

REPO = "example-org/example-repo"
NOW = datetime(2026, 12, 19, 12, 0, tzinfo=UTC)
READY = {ItemField.STATUS: "Ready", ItemField.PRIORITY: "P2-Medium"}
NEW = {ItemField.STATUS: "New", ItemField.PRIORITY: "P2-Medium"}


def _creates(cluster: FakeCluster) -> list[dict[str, Any]]:
    return [
        c[1]["body"]
        for c in cluster.custom_objects.calls
        if c[0] == "create_namespaced_custom_object" and c[1]["plural"] == "workflows"
    ]


def test_a_ready_task_item_is_due_and_a_build_item_is_not() -> None:
    """The check picks the open `type/task` item that is `status/ready`, and never a build item
    (#10748)."""
    store = InMemoryRoadmapStore(repo=REPO)
    store.seed_issue("feat: build it", labels=["type/feat"], fields=READY)
    task = store.seed_issue("task: check it", labels=["type/task"], fields=READY)

    picked = task_candidate(store.open_items())

    assert picked is not None
    assert picked.number == task
    build_only = InMemoryRoadmapStore(repo=REPO)
    build_only.seed_issue("feat: build it", labels=["type/feat"], fields=READY)
    assert task_candidate(build_only.open_items()) is None


def _new_task(store: InMemoryRoadmapStore, title: str = "task: new one", **changes: Any) -> int:
    given: dict[str, Any] = {"body": "Find it out.", "labels": ["type/task"], "fields": NEW}
    return store.seed_issue(title, **(given | changes))


def test_a_new_task_that_intake_placed_is_due() -> None:
    """Refine leaves out each task item, so no job sets `status/ready` on one. A New task with a
    Priority is due with no other step (#11368)."""
    store = InMemoryRoadmapStore(repo=REPO)
    number = _new_task(store)

    picked = task_candidate(store.open_items())

    assert picked is not None
    assert picked.number == number


def test_a_task_of_an_outside_author_is_not_due() -> None:
    """The text of an account with no write access starts no agent, also with `status/ready`
    (#11368)."""
    store = InMemoryRoadmapStore(repo=REPO)
    _new_task(store, author_association="NONE", author_login="someone")
    _new_task(store, fields=READY, author_association="NONE", author_login="someone")

    assert task_candidate(store.open_items()) is None


def test_a_task_that_ended_is_due_again_only_after_an_edit_or_ready() -> None:
    """The recorded hash holds a returned task until its text changes or a person sets
    `status/ready` (#11368)."""
    store = InMemoryRoadmapStore(repo=REPO)
    number = _new_task(store)
    item = store.item(number)
    assert item is not None
    ended = item.model_copy(
        update={"job_record": {TaskRecordKey.BODY_HASH: task_text_hash(item.body)}}
    )

    assert task_candidate([ended]) is None
    assert task_candidate([ended.model_copy(update={"body": "Find out more."})]) is not None
    assert task_candidate([ended.model_copy(update={"status": "Ready"})]) is not None


def test_the_update_section_of_the_task_job_makes_no_task_due() -> None:
    """A task may write its marked section in another task item. That is no edit of a person, so
    the hash stays the same (#11368)."""
    section = (
        f"{CONST_ROADMAP_TASK_UPDATE_START_MARKER}\nA note.\n{CONST_ROADMAP_TASK_UPDATE_END_MARKER}"
    )

    assert task_text_hash(f"Find it out.\n\n{section}") == task_text_hash("Find it out.")


def test_a_task_that_the_task_job_filed_waits_for_ready() -> None:
    """A task cannot start a chain of tasks: one that the job filed needs `status/ready`
    (#11368)."""
    store = InMemoryRoadmapStore(repo=REPO)
    body = f"{task_action_marker(4, 0, '0123456789ab')}\nLook at it."
    _new_task(store, body=body)

    assert task_candidate(store.open_items()) is None

    ready = _new_task(store, body=body, fields=READY)
    picked = task_candidate(store.open_items())
    assert picked is not None
    assert picked.number == ready


def test_a_task_waits_for_the_open_issue_that_it_depends_on() -> None:
    """A run before the blocker closed would record the text, and the same text starts no second run
    (#11368)."""
    store = InMemoryRoadmapStore(repo=REPO)
    blocker = store.seed_issue("feat: collect it", labels=["type/feat"], fields=NEW)
    body = f"Judge what it gave.\n\n## Dependencies\n\n- #{blocker}\n"
    waiting = _new_task(store, body=body)

    assert runnable_tasks(store) == []

    free = _new_task(store)
    assert [item.number for item in runnable_tasks(store)] == [free]
    store.close(blocker, CloseReason.COMPLETED)
    assert [item.number for item in runnable_tasks(store)] == [waiting, free]


def test_a_task_waits_for_a_blocker_that_intake_did_not_place() -> None:
    """An open issue with no Priority is no Item, and it still blocks the task (#11368)."""
    store = InMemoryRoadmapStore(repo=REPO)
    blocker = store.seed_issue("fix(kb): correct it", labels=["source/agent"])
    _new_task(store, body=f"Judge it.\n\n## Dependencies\n\n- #{blocker}\n")

    assert runnable_tasks(store) == []


@pytest.mark.parametrize("placed", [True, False])
@pytest.mark.parametrize("blocker_open", [True, False])
def test_an_outside_account_changes_no_wait_of_a_task(blocker_open: bool, placed: bool) -> None:
    """A dependency can name an issue by its title, and any account can open an issue with that
    title. The copy neither hides an open blocker nor holds a free task (#11368), also when intake
    placed it (#11483). An issue that the task names by its number holds it, whoever opened it."""
    store = InMemoryRoadmapStore(repo=REPO)
    blocker = store.seed_issue("feat: collect it", labels=["type/feature"], fields=NEW)
    waiting = _new_task(store, body='Judge it.\n\n## Dependencies\n\n- "feat: collect it"\n')
    if not blocker_open:
        store.close(blocker, CloseReason.COMPLETED)
    before = [item.number for item in runnable_tasks(store)]
    assert before == ([] if blocker_open else [waiting])

    outside = {"author_association": "NONE", "author_login": "someone"}
    copy = store.seed_issue("feat: collect it", fields=NEW if placed else None, **outside)

    assert [item.number for item in runnable_tasks(store)] == before
    store.write_issue_body(waiting, f"Judge it.\n\n## Dependencies\n\n- #{copy}\n")
    assert runnable_tasks(store) == []


def test_a_tracker_is_not_due_until_its_sub_issues_close() -> None:
    """Its sub-issues deliver a tracker, so no answer may close it before them (#11368)."""
    store = InMemoryRoadmapStore(repo=REPO)
    _new_task(store, sub_issues=2, sub_issues_closed=1)
    _new_task(store, labels=["type/task", "type/epic"])
    delivered = _new_task(store, sub_issues=2, sub_issues_closed=2)

    assert [item.number for item in runnable_tasks(store)] == [delivered]


def test_two_tasks_that_wait_for_each_other_are_named_with_their_cycle() -> None:
    """Neither of them ever gets a run, so a person must remove one dependency (#11368)."""
    store = InMemoryRoadmapStore(repo=REPO)
    first = _new_task(store)
    second = _new_task(store, body=f"Judge it.\n\n## Dependencies\n\n- #{first}\n")
    _new_task(store, body=f"Later.\n\n## Dependencies\n\n- #{second}\n")

    assert task_cycles(store.open_items()) == {}

    store.write_issue_body(first, f"Judge it.\n\n## Dependencies\n\n- #{second}\n")
    assert runnable_tasks(store) == []
    assert task_cycles(store.open_items()) == {
        first: (first, second, first),
        second: (second, first, second),
    }


def test_a_task_in_a_cycle_through_a_build_item_is_named() -> None:
    """Refine takes no Ready item, so it does not name this cycle (#11368)."""
    store = InMemoryRoadmapStore(repo=REPO)
    build = store.seed_issue("feat: collect it", labels=["type/feature"], fields=READY)
    task = _new_task(store, body=f"Judge it.\n\n## Dependencies\n\n- #{build}\n")
    store.write_issue_body(build, f"Do it.\n\n## Dependencies\n\n- #{task}\n")

    assert task_cycles(store.open_items()) == {task: (task, build, task)}


@pytest.mark.parametrize("end", ["", "\n", "\n\n\n", "  "])
@pytest.mark.parametrize(
    "body", ["Run it:\n\n```sh\ndevops -h", "See:\n\n<!-- a note", "<pre>\nA log"]
)
def test_the_close_that_a_write_adds_to_an_open_block_is_no_edit(body: str, end: str) -> None:
    """The write of the record and the write of an update section close a block that the text leaves
    open. The text of the person did not change, so the task is not due again (#11368)."""
    store = InMemoryRoadmapStore(repo=REPO)
    number = _new_task(store, body=f"{body}{end}")
    item = store.item(number)
    assert item is not None

    store.set_marks(item, {TaskRecordKey.BODY_HASH: task_text_hash(item.body)})

    assert runnable_tasks(store) == []
    store.write_issue_body(number, _with_update_section(f"{body}{end}", 9, "A note."))
    assert runnable_tasks(store) == []


def test_the_open_issues_of_an_earlier_run_are_found_by_the_number_of_the_task() -> None:
    """The next run gets them, so it files no issue twice. An issue that intake did not place yet
    is one of them. An outside account cannot add one (#11368)."""
    store = InMemoryRoadmapStore(repo=REPO)
    marker = task_action_marker(4, 0, "0123456789ab")
    filed = _new_task(store, title="fix(kb): it", body=f"{marker}\nDo it.", labels=["type/bug"])
    _new_task(store, body=f"{task_action_marker(40, 0, '0123456789ab')}\nDo it.")
    _new_task(store, body=marker, author_association="NONE", author_login="someone")
    fresh = store.seed_issue("fix(kb): new", body=f"{marker}\nDo it.", labels=["source/agent"])
    closed = _new_task(store, body=marker)
    store.close(closed, CloseReason.COMPLETED)

    assert follow_ups(store, 4) == [(filed, "fix(kb): it"), (fresh, "fix(kb): new")]


def test_a_task_that_waits_for_a_person_is_named_and_a_due_one_is_not() -> None:
    """The inbox lists a task that the job left open, and one that the job filed (#11368)."""
    store = InMemoryRoadmapStore(repo=REPO)
    _new_task(store)
    left = _new_task(store)
    item = store.item(left)
    assert item is not None
    store.set_marks(item, {TaskRecordKey.BODY_HASH: task_text_hash(item.body)})
    filed = _new_task(store, body=f"{task_action_marker(4, 0, '0123456789ab')}\nLook at it.")
    _new_task(
        store,
        body=f"{task_action_marker(4, 1, '0123456789ab')}\nTaken.",
        labels=["type/task", "owner/human"],
    )

    waits = {item.number: task_wait(item) for item in store.open_items()}

    assert {number: wait for number, wait in waits.items() if wait is not None} == {
        left: TaskWait.LEFT_OPEN,
        filed: TaskWait.FILED,
    }


@pytest.mark.parametrize("owner", ["Human", "Agent", "Service"])
def test_a_held_task_is_skipped(owner: str) -> None:
    """A claim of the family `owner/*` holds the item, so the check skips it and takes the next
    one (#10748)."""
    store = InMemoryRoadmapStore(repo=REPO)
    store.seed_issue("task: held", labels=["type/task"], fields={**READY, ItemField.OWNER: owner})
    free = store.seed_issue("task: free", labels=["type/task"], fields=READY)

    picked = task_candidate(store.open_items())

    assert picked is not None
    assert picked.number == free


def test_a_stopped_task_is_skipped() -> None:
    store = InMemoryRoadmapStore(repo=REPO)
    number = store.seed_issue("task: stopped", labels=["type/task"], fields=READY)
    item = store.item(number)
    assert item is not None
    stopped = item.model_copy(update={"job_record": {ImplementRecordKey.STOPPED: "yes"}})

    assert task_candidate([stopped]) is None


def test_the_check_takes_one_item_in_number_order() -> None:
    store = InMemoryRoadmapStore(repo=REPO)
    first = store.seed_issue("task: one", labels=["type/task"], fields=READY)
    store.seed_issue("task: two", labels=["type/task"], fields=READY)

    picked = task_candidate(store.open_items())

    assert picked is not None
    assert picked.number == first


def test_mode_off_makes_no_job(
    cluster: FakeCluster, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The row mode defaults to `off`, and the mode `off` creates no Workflow (#10748)."""
    from devops_cli.config.settings import RoadmapConfig

    assert RoadmapConfig().task.mode == "off"
    store = InMemoryRoadmapStore(repo=REPO)
    store.seed_issue("task: check it", labels=["type/task"], fields=READY)

    _run_task_adapter(store, repo=REPO, repo_dir=tmp_path, now=NOW)

    assert _creates(cluster) == []


def test_mode_plan_makes_one_workflow_for_one_item(
    cluster: FakeCluster, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("DEVOPS_CLI_ROADMAP_TASK_MODE", "plan")
    store = InMemoryRoadmapStore(repo=REPO)
    first = store.seed_issue("task: one", labels=["type/task"], fields=READY)
    store.seed_issue("task: two", labels=["type/task"], fields=READY)

    _run_task_adapter(store, repo=REPO, repo_dir=tmp_path, now=NOW)

    created = _creates(cluster)
    assert len(created) == 1
    assert created[0]["spec"]["workflowTemplateRef"] == {"name": "roadmap-task"}
    parameters = {p["name"]: p["value"] for p in created[0]["spec"]["arguments"]["parameters"]}
    assert parameters["item"] == str(first)
    assert created[0]["metadata"]["name"].startswith("devops-cli-task-")
    assert (
        RepoRef(REPO).unit_name(ServiceRow.TASK, f"item-{first}", first)
        == (created[0]["metadata"]["name"])
    )


def test_the_task_row_runs_before_each_row_that_can_use_up_the_sweep() -> None:
    """A sweep has 10 minutes and one request window for all its rows. The row `task` only submits a
    Workflow, so it runs before the rows that read much (#11368)."""
    names = [row.name for row in DEFAULT_DUE_TABLE]

    assert names[:2] == ["recover", "task"]
    assert len(names) == 19
    for event in ("", *SWEEP_EVENTS):
        swept = rows_of_event_first(event)
        assert swept.index("task") < swept.index("watch")
        assert swept.index("task") < swept.index("alternatives")


def test_the_step_ends_planned_with_no_model_call_and_no_write(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """`devops roadmap step task` ends with the result `planned` (#10748)."""
    store = InMemoryRoadmapStore(repo=REPO)
    number = store.seed_issue("task: check it", labels=["type/task"], fields=READY)
    from devops_cli.roadmap.stores.store import install_roadmap_store

    install_roadmap_store(lambda _repo, **_: store)
    monkeypatch.setenv("DEVOPS_CLI_ROADMAP_TASK_MODE", "plan")

    result = CliRunner().invoke(
        roadmap_app, ["step", "task", "--repo", REPO, "--item", str(number)]
    )

    assert result.exit_code == 0, result.output
    assert '"result": "planned"' in result.stdout
    assert store.job_writes() == []


def _tasks(*titles: str) -> tuple[InMemoryRoadmapStore, list[Item]]:
    store = InMemoryRoadmapStore(repo=REPO)
    for title in titles:
        _new_task(store, title)
    return store, due_tasks(store.open_items())


def test_a_second_submit_of_one_item_gets_existed_and_a_pause_makes_no_unit(
    cluster: FakeCluster, monkeypatch: pytest.MonkeyPatch
) -> None:
    from devops_cli.roadmap.task_submit import submit_task

    _, due = _tasks("task: one")
    first = submit_task(REPO, due)
    second = submit_task(REPO, due)

    assert (first.created is not None, second.existed == first.created) == (True, True)
    monkeypatch.setattr("devops_cli.roadmap.task_submit.is_service_poll_paused", lambda: True)
    assert submit_task(REPO, due).paused is True
    assert {body["metadata"]["name"] for body in _creates(cluster)} == {first.created}


def _unit(due: list[Item], index: int, state: JobState, ended: datetime | None) -> ClusterJob:
    ref = RepoRef(REPO)
    number = due[index].number
    return ClusterJob(
        name=task_job_name(ref, number),
        state=state,
        ended=ended,
        labels=task_job_labels(ref, number),
        workflow=True,
    )


class _Units:
    """The cluster calls of `submit_task` on a fixed list of units."""

    def __init__(self, *units: ClusterJob) -> None:
        self.units = units
        self.created: list[str] = []
        self.deleted: list[str] = []

    def list_workflows(self, _labels: dict[str, str]) -> tuple[ClusterJob, ...]:
        return self.units

    def delete_workflow(self, name: str) -> None:
        self.deleted.append(name)

    def create_workflow(self, body: dict[str, Any], **_: Any) -> None:
        self.created.append(body["metadata"]["name"])


def test_a_failed_unit_does_not_block_the_next_task() -> None:
    """The failed Workflow of one item stays for 8 days. The row takes the next item, and runs the
    failed one again after the wait (#11368)."""
    from devops_cli.roadmap.task_submit import submit_task

    _, due = _tasks("task: one", "task: two")
    first, second = (task_job_name(RepoRef(REPO), item.number) for item in due)

    recent = _Units(_unit(due, 0, JobState.FAILED, NOW - timedelta(hours=1)))
    assert submit_task(REPO, due, jobs=cast("ClusterJobs", recent), now=NOW).created == second
    assert recent.deleted == []

    old = _Units(_unit(due, 0, JobState.FAILED, NOW - timedelta(hours=25)))
    assert submit_task(REPO, due, jobs=cast("ClusterJobs", old), now=NOW).created == first
    assert old.deleted == [first]


def test_a_running_unit_holds_the_lane_and_a_succeeded_one_does_not() -> None:
    from devops_cli.roadmap.task_submit import submit_task

    _, due = _tasks("task: one", "task: two")
    first, second = (task_job_name(RepoRef(REPO), item.number) for item in due)

    running = _Units(_unit(due, 1, JobState.RUNNING, None))
    held = submit_task(REPO, due, jobs=cast("ClusterJobs", running), now=NOW)
    assert (held.created, held.existed, running.created) == (None, second, [])

    ended = _Units(_unit(due, 0, JobState.SUCCEEDED, NOW))
    assert submit_task(REPO, due, jobs=cast("ClusterJobs", ended), now=NOW).created == first
    assert ended.deleted == [first]


@pytest.mark.parametrize(
    ("error", "code"),
    [
        (AIClientError("The model call failed.", status=503), 75),
        (GitHubRateLimitError("The limit is reached."), 75),
        (GitHubUnreadError("GitHub gave no answer."), 75),
        (GitNetworkError("git clone failed: Could not resolve host: github.com"), 75),
        (SharedStateUnavailableError("Valkey does not answer."), 75),
        (subprocess.TimeoutExpired(["git", "clone"], 120), 75),
        # The title of the issue is no evidence of a fault.
        (GitHubOperationError("Could not open the issue 'retry on HTTP 500': HTTP 422"), 1),
        (GitOperationError("git checkout failed: pathspec did not match"), 1),
        (DevOpsCLIError("a defect"), 1),
    ],
)
def test_a_transient_fault_of_the_step_ends_with_the_retry_code(
    monkeypatch: pytest.MonkeyPatch, error: Exception, code: int
) -> None:
    """The template runs the pod again on exit code 75 only (#11368)."""
    store = InMemoryRoadmapStore(repo=REPO)
    number = _new_task(store)
    from devops_cli.roadmap.stores.store import install_roadmap_store

    install_roadmap_store(lambda _repo, **_: store)
    monkeypatch.setenv("DEVOPS_CLI_ROADMAP_TASK_MODE", "on")

    def fail(*_: Any, **__: Any) -> Any:
        raise error

    monkeypatch.setattr("devops_cli.commands.roadmap_step_task._agent_of", lambda *_: fail)

    result = CliRunner().invoke(
        roadmap_app, ["step", "task", "--repo", REPO, "--item", str(number)]
    )

    assert result.exit_code == code, result.output


def test_the_step_names_no_item_when_none_is_due(monkeypatch: pytest.MonkeyPatch) -> None:
    from devops_cli.roadmap.stores.store import install_roadmap_store

    store = InMemoryRoadmapStore(repo=REPO)
    install_roadmap_store(lambda _repo, **_: store)

    result = CliRunner().invoke(roadmap_app, ["step", "task", "--repo", REPO])

    assert result.exit_code == 0, result.output
    assert '"item": null' in result.stdout
    assert '"mode": "off"' in result.stdout


def test_the_step_in_a_dry_run_reads_nothing_and_names_the_given_item(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr("devops_cli.commands.roadmap_step_task.is_dry_run", lambda: True)

    result = CliRunner().invoke(roadmap_app, ["step", "task", "--repo", REPO, "--item", "5"])

    assert result.exit_code == 0, result.output
    assert '"item": 5' in result.stdout


def test_the_step_refuses_a_repository_that_is_no_owner_and_name() -> None:
    result = CliRunner().invoke(roadmap_app, ["step", "task", "--repo", "noslash"])

    assert result.exit_code == 1


def test_the_step_reports_a_store_error(monkeypatch: pytest.MonkeyPatch) -> None:
    from devops_cli.exceptions import DevOpsCLIError
    from devops_cli.roadmap.stores.store import install_roadmap_store

    def broken(_repo: str, **_: Any) -> Any:
        raise DevOpsCLIError("store down")

    install_roadmap_store(broken)

    result = CliRunner().invoke(roadmap_app, ["step", "task", "--repo", REPO])

    assert result.exit_code == 1


def test_the_step_names_the_due_item_when_none_is_given() -> None:
    from devops_cli.roadmap.stores.store import install_roadmap_store

    store = InMemoryRoadmapStore(repo=REPO)
    number = store.seed_issue("task: check it", labels=["type/task"], fields=READY)
    install_roadmap_store(lambda _repo, **_: store)

    result = CliRunner().invoke(roadmap_app, ["step", "task", "--repo", REPO])

    assert result.exit_code == 0, result.output
    assert f'"item": {number}' in result.stdout
