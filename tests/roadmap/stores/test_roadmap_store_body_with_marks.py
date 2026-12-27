"""The writes of an item that carry a new body: `set_marks` and `set_field` take an optional
`body` and send it with the labels and the record block in one `PATCH` of the issue (#4049).

A job writes the result of one item with one request, so a stop between two requests cannot leave
the new body with the old marks.
"""

from __future__ import annotations

import json
from collections.abc import Callable

import pytest

from devops_cli.exceptions import RoadmapItemChangedError
from devops_cli.roadmap.stores.github_store import body_edits_args, issue_edit_args
from devops_cli.roadmap.stores.store import Item, ItemField, RefineRecordKey, RoadmapStore
from tests.support.fakes.github_repository import GitHubFake
from tests.support.fakes.roadmap_store import InMemoryRoadmapStore
from tests.support.roadmap_github_store import REPO, fake_store, read, seeded

RECORD = "<!-- devops-roadmap-record"


def test_set_marks_body_sends_one_patch_with_the_new_body_and_the_record_block() -> None:
    """The issue is read once, then one `PATCH` carries the new body and the block that holds the
    marks. It carries no labels (#4049)."""
    github, store = seeded(i7=("priority/p2-medium",))
    item = read(store, 7)
    sent = len(github.calls)

    store.set_marks(item, {RefineRecordKey.BODY_HASH: "b1"}, body="New text")

    block = f'{RECORD} {{"refine.body_hash": "b1"}} -->'
    assert (
        github.calls[sent:],
        json.loads(github.stdins[-3] or "{}"),
        github.body(7),
        github.labels(7),
        read(store, 7).job_record,
    ) == (
        [
            ["api", f"repos/{REPO}/issues/7"],
            issue_edit_args(REPO, 7),
            body_edits_args(REPO, 7),
            ["api", f"repos/{REPO}/issues/7"],
        ],
        {"body": f"New text\n\n{block}"},
        f"New text\n\n{block}",
        ["priority/p2-medium"],
        {RefineRecordKey.BODY_HASH: "b1"},
    )


def test_set_marks_body_replaces_the_text_and_keeps_the_marks_the_issue_holds() -> None:
    """The record block the issue holds now is kept, and the new marks join it (#4049)."""
    github, store = seeded(i7=("priority/p2-medium",))
    store.set_marks(read(store, 7), {RefineRecordKey.SECTION_HASH: "s1"})

    store.set_marks(read(store, 7), {RefineRecordKey.BODY_HASH: "b1"}, body="New text")

    item = read(store, 7)
    assert (store.read_issue_body(7), item.job_record, github.body(7).startswith("New text")) == (
        "New text",
        {RefineRecordKey.SECTION_HASH: "s1", RefineRecordKey.BODY_HASH: "b1"},
        True,
    )


def test_set_field_body_sends_one_patch_with_the_labels_the_body_and_the_record() -> None:
    """A field write with a body is still one `PATCH`: the labels, and the body with the block
    that holds the value and the marks (#4049)."""
    github, store = seeded(i7=("type/bug", "priority/p2-medium", "status/new"))
    item = read(store, 7)
    sent = len(github.calls)

    store.set_field(
        item, ItemField.STATUS, "Ready", marks={RefineRecordKey.BODY_HASH: "b1"}, body="New text"
    )

    patches = [args for args in github.writes() if "PATCH" in args]
    assert (
        github.calls[sent:],
        len(patches),
        sorted(json.loads(github.stdins[-3] or "{}")),
        github.labels(7),
        store.read_issue_body(7),
        read(store, 7).job_record,
    ) == (
        [
            ["api", f"repos/{REPO}/issues/7"],
            issue_edit_args(REPO, 7),
            body_edits_args(REPO, 7),
            ["api", f"repos/{REPO}/issues/7"],
        ],
        1,
        ["body", "labels"],
        ["type/bug", "priority/p2-medium", "status/ready"],
        "New text",
        {ItemField.STATUS: "Ready", RefineRecordKey.BODY_HASH: "b1"},
    )


@pytest.mark.parametrize("adapter", ["memory", "github"])
def test_set_marks_body_keeps_the_text_when_no_body_is_given(adapter: str) -> None:
    """A write with no `body` leaves the text of the issue as it was, in each adapter (#4049)."""
    store: RoadmapStore
    if adapter == "memory":
        memory = InMemoryRoadmapStore(repo=REPO)
        memory.seed_issue("Text", body="Old text", labels=("priority/p2-medium",))
        store = memory
        number = 1
    else:
        _, store = seeded(i7=("priority/p2-medium",))
        number = 7

    store.set_marks(read(store, number), {RefineRecordKey.BODY_HASH: "b1"})

    assert (store.read_issue_body(number), read(store, number).job_record) == (
        "Old text" if adapter == "memory" else "Text",
        {RefineRecordKey.BODY_HASH: "b1"},
    )


def test_set_marks_body_in_memory_writes_the_body_with_the_marks() -> None:
    """The in-memory store carries a body with the marks in one write, as the GitHub store does,
    and keeps a job's entry for the body (#4049)."""
    memory = InMemoryRoadmapStore(repo=REPO)
    number = memory.seed_issue("Text", body="Old text", labels=("priority/p2-medium",))
    before = len(memory.writes)

    memory.set_marks(read(memory, number), {RefineRecordKey.BODY_HASH: "b1"}, body="New text")

    assert (
        memory.writes[before:],
        memory.read_issue_body(number),
        read(memory, number).job_record,
        [write.operation for write in memory.job_writes()],
    ) == (
        ["set_marks"],
        "New text",
        {RefineRecordKey.BODY_HASH: "b1"},
        ["write_issue_body", "set_mark"],
    )


def _open_store(adapter: str, body: str) -> tuple[RoadmapStore, int]:
    """The store of `adapter`, and the number of its New issue with `body`."""
    if adapter == "memory":
        memory = InMemoryRoadmapStore(repo=REPO)
        fields = {ItemField.PRIORITY: "P2-Medium", ItemField.STATUS: "New"}
        return memory, memory.seed_issue("Text", body=body, fields=fields)
    github = GitHubFake(REPO)
    github.seed_issue(7, labels=("priority/p2-medium", "status/new"), body=body)
    return fake_store(github), 7


WRITES: dict[str, Callable[[RoadmapStore, Item, str], None]] = {
    "set_marks": lambda store, item, body: store.set_marks(
        item, {RefineRecordKey.BODY_HASH: "b1"}, body=body
    ),
    "set_field": lambda store, item, body: store.set_field(
        item, ItemField.STATUS, "Ready", body=body
    ),
    "set_fields": lambda store, item, body: store.set_fields(
        item, {ItemField.STATUS: "Ready"}, body=body
    ),
}


@pytest.mark.parametrize("adapter", ["memory", "github"])
@pytest.mark.parametrize("write", list(WRITES))
def test_a_new_body_replaces_only_the_text_that_the_item_was_read_with(
    adapter: str, write: str
) -> None:
    """The caller made the new body from the text of the item. Another writer changed the text
    since, so the write raises and changes nothing. A second read then lets the write pass
    (#11968)."""
    store, number = _open_store(adapter, "Old text")
    item = read(store, number)
    store.write_issue_body(number, "Old text\n\nA block of another job")
    before = read(store, number)

    with pytest.raises(RoadmapItemChangedError, match=f"The body of #{number} changed"):
        WRITES[write](store, item, "New text")
    refused = read(store, number)
    WRITES[write](store, refused, "New text")

    assert (refused, store.read_issue_body(number)) == (before, "New text")


@pytest.mark.parametrize("adapter", ["memory", "github"])
def test_a_new_body_passes_after_a_write_of_the_caller_closed_an_open_block(adapter: str) -> None:
    """A write of marks from the same read adds the close of a fence that the text leaves open
    (#6729). That is no change of another writer, so the write of the body passes (#11968)."""
    store, number = _open_store(adapter, "Text.\n\n```python\nx = 1")
    item = read(store, number)
    store.set_marks(item, {RefineRecordKey.JOB: "unit"})

    store.set_marks(item, {RefineRecordKey.JOB: None}, body="New text")

    assert store.read_issue_body(number) == "New text"
