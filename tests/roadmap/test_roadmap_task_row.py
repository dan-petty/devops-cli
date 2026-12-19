"""Tests for the `task` row of the roadmap Service: the due check, the Job and the step (#10748)."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING, Any

import pytest
from typer.testing import CliRunner

from devops_cli.commands.roadmap import app as roadmap_app
from devops_cli.github.repo_ref import RepoRef, ServiceRow
from devops_cli.roadmap.run import DEFAULT_DUE_TABLE, _run_task_adapter
from devops_cli.roadmap.stores.store import ImplementRecordKey, ItemField
from devops_cli.roadmap.task_due import task_candidate
from tests.support.fakes.roadmap_store import InMemoryRoadmapStore

if TYPE_CHECKING:
    from tests.support.fakes.kubernetes import FakeCluster

pytestmark = pytest.mark.usefixtures("keyring_store")

REPO = "example-org/example-repo"
NOW = datetime(2026, 12, 19, 12, 0, tzinfo=UTC)
READY = {ItemField.STATUS: "Ready", ItemField.PRIORITY: "P2-Medium"}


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


def test_a_task_that_is_not_ready_is_not_due() -> None:
    store = InMemoryRoadmapStore(repo=REPO)
    store.seed_issue(
        "task: new one",
        labels=["type/task"],
        fields={ItemField.STATUS: "New", ItemField.PRIORITY: "P2-Medium"},
    )

    assert task_candidate(store.open_items()) is None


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


def test_the_task_row_is_in_the_due_table_after_the_other_model_rows() -> None:
    names = [row.name for row in DEFAULT_DUE_TABLE]

    assert names[-1] == "task"
    assert len(names) == 19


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


def test_a_second_submit_of_one_item_gets_existed_and_a_pause_makes_no_unit(
    cluster: FakeCluster, monkeypatch: pytest.MonkeyPatch
) -> None:
    from devops_cli.roadmap.task_submit import submit_task

    first = submit_task(REPO, 7)
    second = submit_task(REPO, 7)

    assert (first.created is not None, second.existed == first.created) == (True, True)
    monkeypatch.setattr("devops_cli.roadmap.task_submit.is_service_poll_paused", lambda: True)
    assert submit_task(REPO, 8).paused is True
    assert {body["metadata"]["name"] for body in _creates(cluster)} == {first.created}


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
