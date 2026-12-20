"""Tests for running each refine item in its own Argo Workflows pod (#4568)."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING, Any

import pytest

from devops_cli.github.repo_ref import RepoRef
from devops_cli.k8s.cluster_job import (
    COMPONENT_LABEL,
    ITEM_LABEL,
    OWNER_LABEL,
    REFINE_COMPONENT,
    REFINE_WORKFLOW_TEMPLATE,
    REPO_LABEL,
    refine_job_labels,
    refine_job_name,
)
from devops_cli.roadmap import refine_submit
from devops_cli.roadmap.run import WebhookDelivery, _refine_one, _run_refine_adapter
from tests.support.fakes.roadmap_store import InMemoryRoadmapStore
from tests.support.roadmap_refine import REPO, seed_item

if TYPE_CHECKING:
    from tests.support.fakes.kubernetes import FakeCluster
    from tests.support.fakes.model import ModelFake

pytestmark = pytest.mark.usefixtures("keyring_store")

NOW = datetime(2026, 12, 16, 12, 0, tzinfo=UTC)
WORKFLOWS = ("argoproj.io", "v1alpha1", "workflows")


def _creates(cluster: FakeCluster) -> list[dict[str, Any]]:
    return [
        c[1]["body"]
        for c in cluster.custom_objects.calls
        if c[0] == "create_namespaced_custom_object" and c[1]["plural"] == "workflows"
    ]


def _deletes(cluster: FakeCluster) -> list[str]:
    return [
        c[1]["name"]
        for c in cluster.custom_objects.calls
        if c[0] == "delete_namespaced_custom_object" and c[1]["plural"] == "workflows"
    ]


def _argument(body: dict[str, Any], name: str) -> str:
    return next(p["value"] for p in body["spec"]["arguments"]["parameters"] if p["name"] == name)


def _listed_workflow(name: str, item: int, phase: str) -> dict[str, Any]:
    return {
        "apiVersion": "argoproj.io/v1alpha1",
        "kind": "Workflow",
        "metadata": {
            "name": name,
            "namespace": "devops",
            "labels": refine_job_labels(RepoRef(REPO), item),
        },
        "status": {"phase": phase},
    }


def _name_of(store: InMemoryRoadmapStore, number: int) -> str:
    item = store.item(number)
    assert item is not None
    return refine_submit.refine_unit_name(REPO, item)


@pytest.fixture
def store() -> InMemoryRoadmapStore:
    store = InMemoryRoadmapStore(repo=REPO, is_private=True)
    return store


def test_the_row_creates_one_workflow_for_each_selected_item_with_no_model_and_no_wait(
    git_repo: Path, store: InMemoryRoadmapStore, cluster: FakeCluster, model_fake: ModelFake
) -> None:
    first = seed_item(store, "New", "P1-High")
    second = seed_item(store, "New", "P2-Medium")

    outcome = _run_refine_adapter(store, repo=REPO, clone_path=git_repo)

    created = _creates(cluster)
    assert [_argument(body, "item") for body in created] == [str(first), str(second)]
    assert [body["spec"]["workflowTemplateRef"] for body in created] == [
        {"name": REFINE_WORKFLOW_TEMPLATE}
    ] * 2
    assert all("ownerReferences" not in body["metadata"] for body in created)
    assert all(set(body["spec"]) == {"workflowTemplateRef", "arguments"} for body in created)
    assert model_fake.calls == []
    assert not any("watch" in c[0] or "wait" in c[0] for c in cluster.custom_objects.calls)
    assert store.comments_on(first) == []
    assert outcome.queue == 2


def test_a_unit_holds_the_labels_and_the_arguments_of_the_template(
    git_repo: Path, store: InMemoryRoadmapStore, cluster: FakeCluster
) -> None:
    number = seed_item(store, "New", "P1-High")

    _run_refine_adapter(store, repo=REPO, clone_path=git_repo)

    (body,) = _creates(cluster)
    ref = RepoRef(REPO)
    labels = body["metadata"]["labels"]
    assert (
        labels[COMPONENT_LABEL],
        labels[OWNER_LABEL],
        labels[REPO_LABEL],
        labels[ITEM_LABEL],
        body["metadata"]["name"],
    ) == (REFINE_COMPONENT, ref.owner_label, ref.repo_label, str(number), _name_of(store, number))
    owner, name = ref.path_parts
    assert {key: _argument(body, key) for key in ("repo", "repository", "lock", "item")} == {
        "repo": REPO,
        "repository": ref.key,
        "lock": f"{owner}.{name}",
        "item": str(number),
    }


def test_the_row_creates_nothing_for_an_item_that_waits(
    git_repo: Path, store: InMemoryRoadmapStore, cluster: FakeCluster
) -> None:
    store.seed_issue(
        "Outside",
        body="Body",
        fields=dict.fromkeys([]),
        author_association="NONE",
    )

    _run_refine_adapter(store, repo=REPO, clone_path=git_repo)

    assert _creates(cluster) == []


def test_the_row_writes_what_the_selection_owes_the_items_that_wait(
    git_repo: Path, store: InMemoryRoadmapStore, cluster: FakeCluster
) -> None:
    """An account without write access opened the item: the round tells its author once, in the
    row, and the row makes no unit for the item (#3502)."""
    from devops_cli.config.constants import CONST_ROADMAP_REFINE_OUTSIDE_MARKER
    from devops_cli.roadmap.stores.store import ItemField

    outside = store.seed_issue(
        "Outside",
        body="Body",
        fields={ItemField.PRIORITY: "P1-High", ItemField.STATUS: "New"},
        author_association="NONE",
    )

    _run_refine_adapter(store, repo=REPO, clone_path=git_repo)
    _run_refine_adapter(store, repo=REPO, clone_path=git_repo)

    notices = [
        c for c in store.comments_on(outside) if CONST_ROADMAP_REFINE_OUTSIDE_MARKER in c.body
    ]
    assert (len(notices), _creates(cluster)) == (1, [])


def test_two_creates_for_one_item_and_one_body_give_one_name_and_409_the_second(
    git_repo: Path, store: InMemoryRoadmapStore, cluster: FakeCluster
) -> None:
    number = seed_item(store, "New", "P1-High")
    name = _name_of(store, number)

    first = refine_submit.run_refine_round(store, repo=REPO, source=git_repo, now=NOW)
    second = refine_submit.run_refine_round(store, repo=REPO, source=git_repo, now=NOW)

    assert (first.created, first.existed, second.created, second.existed) == (
        (name,),
        (),
        (),
        (name,),
    )


def test_a_body_edit_gives_a_new_name_and_a_write_of_refine_gives_the_same_name(
    git_repo: Path, store: InMemoryRoadmapStore, cluster: FakeCluster
) -> None:
    from devops_cli.config.constants import (
        CONST_ROADMAP_REFINE_END_MARKER,
        CONST_ROADMAP_REFINE_START_MARKER,
    )

    number = seed_item(store, "New", "P1-High")
    first = _name_of(store, number)
    person_body = store.read_issue_body(number)

    store.write_issue_body(
        number,
        f"{person_body}\n\n{CONST_ROADMAP_REFINE_START_MARKER}\nA design.\n"
        f"{CONST_ROADMAP_REFINE_END_MARKER}\n",
    )
    after_refine = _name_of(store, number)
    store.write_issue_body(number, f"{person_body}\n\nA person adds a need.")
    after_edit = _name_of(store, number)

    assert (after_refine == first, after_edit != first) == (True, True)


def test_an_ended_workflow_of_the_same_name_is_deleted_before_the_create_and_a_running_one_is_kept(
    git_repo: Path, store: InMemoryRoadmapStore, cluster: FakeCluster
) -> None:
    ended = seed_item(store, "New", "P1-High")
    running = seed_item(store, "New", "P2-Medium")
    ended_name, running_name = _name_of(store, ended), _name_of(store, running)
    cluster.custom_objects.objects[WORKFLOWS] = [
        _listed_workflow(ended_name, ended, "Failed"),
        _listed_workflow(running_name, running, "Running"),
    ]

    result = refine_submit.run_refine_round(store, repo=REPO, source=git_repo, now=NOW)

    assert (result.deleted, _deletes(cluster)) == ((ended_name,), [ended_name])
    assert ended_name in result.created


def test_the_row_creates_no_unit_while_the_maintenance_pause_holds(
    git_repo: Path,
    store: InMemoryRoadmapStore,
    cluster: FakeCluster,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr("devops_cli.roadmap.refine_submit.is_service_poll_paused", lambda: True)
    seed_item(store, "New", "P1-High")

    result = refine_submit.run_refine_round(store, repo=REPO, source=git_repo, now=NOW)

    assert (result.created, _creates(cluster)) == ((), [])


def test_the_row_keeps_the_queue_of_the_selection(
    git_repo: Path, store: InMemoryRoadmapStore, cluster: FakeCluster
) -> None:
    """Only the items that the limit of the round takes get a unit, and the row keeps the size of
    the whole queue for the backlog rule (#5470)."""
    for _ in range(9):
        seed_item(store, "New", "P2-Medium")

    outcome = _run_refine_adapter(store, repo=REPO, clone_path=git_repo)

    assert (len(_creates(cluster)), outcome.queue) == (7, 9)


def test_a_scoped_refine_of_a_comment_creates_the_unit_of_its_item_and_calls_no_model(
    store: InMemoryRoadmapStore, cluster: FakeCluster, model_fake: ModelFake
) -> None:
    number = seed_item(store, "New", "P1-High")
    other = seed_item(store, "New", "P1-High")
    delivery = WebhookDelivery(event="issue_comment", action="created", repo=REPO, number=number)

    outcome = _refine_one(store, delivery, clone_path=None)

    created = _creates(cluster)
    assert (
        [_argument(body, "item") for body in created],
        str(other) in [_argument(body, "item") for body in created],
        model_fake.calls,
        outcome.queue,
    ) == ([str(number)], False, [], None)
    assert created[0]["metadata"]["name"] == _name_of(store, number)


def test_a_scoped_refine_of_a_delivery_with_no_issue_creates_no_unit(
    store: InMemoryRoadmapStore, cluster: FakeCluster
) -> None:
    seed_item(store, "New", "P1-High")
    delivery = WebhookDelivery(event="issue_comment", action="created", repo=REPO, number=None)

    _refine_one(store, delivery, clone_path=None)

    assert _creates(cluster) == []


def test_the_scoped_refine_needs_no_clone() -> None:
    from devops_cli.roadmap.run import _SCOPED_REFINE

    assert _SCOPED_REFINE.needs_clone is False


def test_refine_job_name_is_deterministic_and_fits_a_resource_name() -> None:
    ref = RepoRef(REPO)

    name = refine_job_name(ref, 42, "a" * 64)

    assert (name == refine_job_name(ref, 42, "a" * 64), len(name) <= 63) == (True, True)
    assert name != refine_job_name(ref, 42, "b" * 64)
    assert name != refine_job_name(ref, 43, "a" * 64)
    assert name.startswith("devops-cli-refine-")
