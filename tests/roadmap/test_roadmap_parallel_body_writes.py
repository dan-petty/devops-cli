"""Refine and the alternatives check keep the block of each other in the body of one item (#11968).

The two units of an item can run at the same time. Each one makes a new body from the body that it
read, and writes it later, after its check-out. The other unit can write its block in that time.
The two units here are two stores on one repository. No test calls a model.
"""

from __future__ import annotations

import json
import logging
import subprocess
from collections.abc import Callable
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest

from devops_cli.config.constants import (
    CONST_ROADMAP_ALTERNATIVES_START_MARKER,
    CONST_ROADMAP_REFINE_END_MARKER,
    CONST_ROADMAP_REFINE_START_MARKER,
)
from devops_cli.exceptions.roadmap import RoadmapEditLostError
from devops_cli.roadmap import alternatives
from devops_cli.roadmap.alternatives import (
    AlternativesReply,
    AlternativesTools,
    AlternativesWriter,
    Check,
    Verdict,
)
from devops_cli.roadmap.alternatives_phases import _apply_publish_outcome
from devops_cli.roadmap.checkout import CHECKOUT_KEYS, CheckoutJob
from devops_cli.roadmap.due import DueSubject, Job, due_jobs
from devops_cli.roadmap.refine import refine
from devops_cli.roadmap.refine.refine import (
    NextStep,
    RefinedItem,
    RefineWriter,
    WebSearch,
    alternatives_wait,
    recorded_check,
)
from devops_cli.roadmap.stores.github_store import GitHubRoadmapStore
from devops_cli.roadmap.stores.store import AlternativesRecordKey, Item, RefineRecordKey
from tests.support.fakes.github_repository import GitHubFake
from tests.support.roadmap_github_store import REPO, fake_store, read, seeded

pytestmark = pytest.mark.usefixtures("keyring_store")

NOW = datetime(2026, 12, 27, 21, 0, tzinfo=UTC)
BLOCK = CONST_ROADMAP_ALTERNATIVES_START_MARKER
SECTION = f"{CONST_ROADMAP_REFINE_START_MARKER}\nDesign\n{CONST_ROADMAP_REFINE_END_MARKER}"

type WriteCheck = Callable[[GitHubRoadmapStore, Check], None]


def _in_a_round(store: GitHubRoadmapStore, check: Check) -> None:
    """The write of `devops roadmap alternatives --confirm`."""
    AlternativesWriter(store, REPO).settle(check)


def _in_the_unit(store: GitHubRoadmapStore, check: Check) -> None:
    """The write of the publish phase of the unit in the cluster."""
    _apply_publish_outcome(store, REPO, check.item, check, None)


BOTH_WRITERS = pytest.mark.parametrize(
    "write_check",
    [pytest.param(_in_a_round, id="round"), pytest.param(_in_the_unit, id="unit")],
)


def _two_units() -> tuple[GitHubFake, GitHubRoadmapStore, GitHubRoadmapStore]:
    """One repository with item 7, the store of its refine unit and that of its alternatives unit."""
    github, refine_store = seeded(i7=("type/bug", "priority/p2-medium", "status/new"))
    return github, refine_store, fake_store(github)


def _check(store: GitHubRoadmapStore, item: Item) -> Check:
    """The check of `item` that says no tool covers the need."""
    tools = AlternativesTools(store=store)
    tools.searches.append(alternatives.Search("scanner", 1))
    reply = AlternativesReply(reason="Nothing fits the need.", verdict=Verdict.NONE)
    check = alternatives.validate_reply(item, reply, tools, NOW, ())
    assert isinstance(check, Check)
    return check


def _wait(item: Item) -> RefinedItem:
    """The result of a refine round on an item with no check."""
    wait = alternatives_wait(item, item.body, on=True)
    assert wait is not None
    return wait


def _write_section(store: GitHubRoadmapStore) -> None:
    """What a refine round leaves in the body and in the record."""
    item = read(store, 7)
    marks = {RefineRecordKey.NEXT_STEP: "blocked"}
    store.set_marks(item, marks, body=f"{item.body}\n\n{SECTION}")


def _after_the_body_check(
    monkeypatch: pytest.MonkeyPatch, store: GitHubRoadmapStore, other_unit: Callable[[], None]
) -> None:
    """Let `other_unit` write one time, after the body check of `store` and before its write."""
    read_body = store.read_issue_body
    waiting = [other_unit]

    def read_then_the_other_unit_writes(number: int) -> str:
        body = read_body(number)
        if waiting:
            waiting.pop()()
        return body

    monkeypatch.setattr(store, "read_issue_body", read_then_the_other_unit_writes)


def _check_in(item: Item, job: CheckoutJob) -> tuple[str | None, str | None, str | None]:
    """The unit that holds `item` for `job`, the result of its last check-in, and the attempts."""
    keys, record = CHECKOUT_KEYS[job], item.job_record
    result = record.get(keys.result)
    return (
        record.get(keys.job),
        None if result is None else json.loads(result)["result"],
        record.get(keys.attempts),
    )


def _lines(caplog: pytest.LogCaptureFixture) -> list[str]:
    """The lines of the two jobs on item 7."""
    return [
        record.getMessage()
        for record in caplog.records
        if "#7" in record.getMessage() and "roadmap job result" not in record.getMessage()
    ]


@pytest.mark.parametrize("is_ready", [False, True], ids=["wait", "ready"])
@pytest.mark.parametrize(("before", "after"), [(None, "0"), ("2", "2")])
def test_a_refine_write_keeps_a_block_written_after_its_body_check(
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
    before: str | None,
    after: str,
    is_ready: bool,
) -> None:
    """The store refuses the body of refine. The issue keeps the block, refine checks in with no
    mark of its round and no comment, one line names the item, and the refused write is no
    attempt. A write that also sets the Status is refused in the same way."""
    github, refine_store, alternatives_store = _two_units()
    if before is not None:
        refine_store.set_marks(read(refine_store, 7), {RefineRecordKey.ATTEMPTS: before})
    item = read(refine_store, 7)
    check = _check(alternatives_store, item)
    result = replace(_wait(item), next_step=NextStep.READY, is_ready=True)
    _after_the_body_check(monkeypatch, refine_store, lambda: _in_a_round(alternatives_store, check))

    with caplog.at_level(logging.INFO):
        RefineWriter(refine_store, REPO).settle(result if is_ready else _wait(item))

    found = read(fake_store(github), 7)
    assert (
        BLOCK in github.body(7),
        recorded_check(found, found.body) is not None,
        _check_in(found, CheckoutJob.REFINE),
        found.status,
        found.job_record.get(RefineRecordKey.NEXT_STEP),
        [BLOCK in body or "alternatives" in body for body in github.comments[7]],
        [line for line in _lines(caplog) if line.startswith("Refine did not write #7")] != [],
        [line for line in caplog.messages if "job=refine" in line],
    ) == (True, True, (None, "changed", after), "New", None, [True], True, [])


def test_the_round_after_a_refused_refine_write_goes_on(monkeypatch: pytest.MonkeyPatch) -> None:
    """A refusal needs a write of the other unit, and that write ends the work of the other unit:
    the check is current now, so only refine runs again, and it does not wait."""
    github, refine_store, alternatives_store = _two_units()
    item = read(refine_store, 7)
    check = _check(alternatives_store, item)
    _after_the_body_check(monkeypatch, refine_store, lambda: _in_a_round(alternatives_store, check))
    RefineWriter(refine_store, REPO).settle(_wait(item))

    found = read(fake_store(github), 7)
    due = due_jobs(DueSubject(found, now=NOW))

    assert (Job.ALTERNATIVES in due, Job.REFINE in due) == (False, True)
    assert alternatives_wait(found, found.body, on=True) is None


@BOTH_WRITERS
def test_a_check_keeps_a_section_written_while_its_model_works(write_check: WriteCheck) -> None:
    """Refine writes its section after the check read the body. The check puts its block in the
    body that the issue holds now, so the section and the paid result both stay."""
    github, refine_store, alternatives_store = _two_units()
    check = _check(alternatives_store, read(alternatives_store, 7))
    _write_section(refine_store)

    write_check(alternatives_store, check)

    found = read(fake_store(github), 7)
    assert (
        SECTION in github.body(7),
        BLOCK in github.body(7),
        found.job_record.get(AlternativesRecordKey.VERDICT),
        Job.ALTERNATIVES in due_jobs(DueSubject(found, now=NOW)),
    ) == (True, True, "none", False)


@BOTH_WRITERS
def test_a_section_written_after_the_body_check_of_a_check_stays(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture, write_check: WriteCheck
) -> None:
    """The store refuses the body of the check. The issue keeps the section and gets no comment,
    the check is due again, and one line names the item. The next round writes the check."""
    github, refine_store, alternatives_store = _two_units()
    check = _check(alternatives_store, read(alternatives_store, 7))
    _after_the_body_check(monkeypatch, alternatives_store, lambda: _write_section(refine_store))

    write_check(alternatives_store, check)

    found = read(fake_store(github), 7)
    assert (
        SECTION in github.body(7),
        BLOCK in github.body(7),
        _check_in(found, CheckoutJob.ALTERNATIVES),
        found.job_record.get(AlternativesRecordKey.VERDICT),
        github.comments.get(7, []),
        _lines(caplog),
        [line for line in caplog.messages if "job=alternatives" in line],
        Job.ALTERNATIVES in due_jobs(DueSubject(found, now=NOW)),
    ) == (
        True,
        False,
        (None, "changed", "0"),
        None,
        [],
        ["Skipping #7: the body changed between the read and the write."],
        [],
        True,
    )

    write_check(alternatives_store, _check(alternatives_store, found))

    last = read(fake_store(github), 7)
    assert (SECTION in github.body(7), BLOCK in github.body(7)) == (True, True)
    assert Job.ALTERNATIVES not in due_jobs(DueSubject(last, now=NOW))


@BOTH_WRITERS
def test_a_check_that_wrote_over_an_edit_of_a_person_is_no_skipped_check(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture, write_check: WriteCheck
) -> None:
    """A person edits the text between the `GET` and the `PATCH` of the store. GitHub has no
    conditional write, so the edit is gone and the store finds that after its write (#9783). The
    error ends the unit, and no line says that the job wrote nothing."""
    github, _, store = _two_units()
    check = _check(store, read(store, 7))
    run = store._run

    def run_after_the_person(args: list[str], **kwargs: Any) -> subprocess.CompletedProcess[str]:
        if "PATCH" in args and BLOCK in str(kwargs.get("input")):
            github.person_edit(7, "The text of the person.")
        return run(args, **kwargs)

    monkeypatch.setattr(store, "_run", run_after_the_person)

    with pytest.raises(RoadmapEditLostError, match="#7 body changed while writing"):
        write_check(store, check)

    assert (BLOCK in github.body(7), _lines(caplog)) == (True, [])


def test_refine_writes_an_item_that_came_from_an_older_listing(tmp_path: Path) -> None:
    """The item of the round is older than the body that the round read. The body that refine writes
    comes from its own read, so the store takes it."""
    github, refine_store, alternatives_store = _two_units()
    listed = read(refine_store, 7)
    _in_a_round(alternatives_store, _check(alternatives_store, listed))

    result = refine.read_round(
        refine_store,
        listed,
        repo=REPO,
        source=tmp_path,
        sha="0" * 40,
        web=WebSearch(on=True),
        max_context_tokens=1000,
        frames={},
        actor=None,
        comments_of=refine_store.comments_on,
        reads=refine.blocker_reads(),
        files=refine.BlobReader(tmp_path, "0" * 40),
    )
    assert isinstance(result, RefinedItem)
    RefineWriter(refine_store, REPO).settle(result)

    found = read(fake_store(github), 7)
    assert (BLOCK in github.body(7), _check_in(found, CheckoutJob.REFINE)) == (
        True,
        (None, "alternatives", "0"),
    )
