"""The digest class of the inbox (#4832): an image that its registry tag no longer names, and the
line that says the read needs the cluster. No request leaves the process."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from datetime import UTC, datetime
from typing import Any

import httpx2
import pytest

from devops_cli.argo.image_pins import ImagePin, PinCheck
from devops_cli.config.constants import CONST_ROADMAP_LABELS_PATH
from devops_cli.exceptions.config import ConfigurationError
from devops_cli.roadmap.inbox import InboxKind, read_inbox, render_inbox
from devops_cli.roadmap.inbox_digest import read_digest_lines
from devops_cli.roadmap.workflow_labels import WORKFLOW_LABELS
from tests.support.fakes.roadmap_store import InMemoryRoadmapStore

REPO = "example/roadmap"
IMAGE = "registry.example.com/team/service:v1.2.3"
PINNED = "sha256:" + "a" * 64
MOVED = "sha256:" + "b" * 64
COMMAND = "devops argo cd applications get devops"


def _application(_name: str) -> Mapping[str, Any]:
    return {"spec": {}}


def _checks(*checks: PinCheck) -> Callable[[Mapping[str, Any]], list[PinCheck]]:
    return lambda _application: list(checks)


def test_a_tag_that_names_another_digest_gives_a_line_with_both_digests_and_the_command() -> None:
    pin = ImagePin(image=IMAGE, digest=PINNED)

    lines = read_digest_lines("devops", _application, _checks(PinCheck(pin, current=MOVED)))

    assert [line.kind for line in lines] == [InboxKind.DIGEST]
    assert IMAGE in lines[0].subject
    assert PINNED[:19] in lines[0].subject
    assert MOVED[:19] in lines[0].subject
    assert lines[0].clear == COMMAND


def test_a_pin_in_step_gives_no_line() -> None:
    pin = ImagePin(image=IMAGE, digest=PINNED)
    assert read_digest_lines("devops", _application, _checks(PinCheck(pin, current=PINNED))) == []


def test_a_registry_that_gave_no_digest_gives_a_line_with_the_cause() -> None:
    pin = ImagePin(image=IMAGE, digest=PINNED)

    lines = read_digest_lines("devops", _application, _checks(PinCheck(pin, error="denied")))

    assert len(lines) == 1
    assert "denied" in lines[0].subject


@pytest.mark.parametrize(
    "error",
    [ConfigurationError("argocd.url is not set"), httpx2.ConnectError("no route to host")],
)
def test_a_read_that_fails_gives_one_line_that_says_the_read_needs_the_cluster(
    error: Exception,
) -> None:
    def _fails(_name: str) -> Mapping[str, Any]:
        raise error

    def _never(_application: Mapping[str, Any]) -> list[PinCheck]:
        raise AssertionError("no registry read follows a failed cluster read")

    lines = read_digest_lines("devops", _fails, _never)

    assert [line.kind for line in lines] == [InboxKind.DIGEST]
    assert "read needs the cluster" in lines[0].subject
    assert str(error) in lines[0].subject
    assert lines[0].clear == COMMAND


def test_the_inbox_lists_the_digest_line_after_the_queue_and_renders_it() -> None:
    now = datetime(2026, 12, 3, 12, 0, tzinfo=UTC)
    store = InMemoryRoadmapStore(repo=REPO, clock=lambda: now)
    store.seed_file(
        CONST_ROADMAP_LABELS_PATH, "- name: scope/cli\n  color: DCDCD6\n  description: x\n"
    )
    store.seed_label("scope/cli", "DCDCD6", "x")
    for spec in WORKFLOW_LABELS:
        store.seed_label(spec.name, spec.color, spec.description)
    line = read_digest_lines(
        "devops", _application, _checks(PinCheck(ImagePin(IMAGE, PINNED), current=MOVED))
    )

    inbox = read_inbox(
        store, repo=REPO, now=now, planned_limit=5, draft_days=3, wait_days=7, cluster_lines=line
    )
    text = render_inbox(inbox, repo=REPO)

    assert [item.kind for item in inbox.jobs] == [InboxKind.DIGEST]
    assert "Counts by class: digest 1." in text
    assert COMMAND in text
