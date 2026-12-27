"""A refine round writes each item when that item is done (#3631).

A Service stop ends the round and loses at most the item in progress. A write that fails costs the
other items nothing, and the round logs its start and its end with the counts of items taken,
written and failed. An item that changed since the read is skipped: it fails nothing and writes
no result line (#5299). `plan_refine` writes nothing unless the caller gives it a writer.

The roadmap is the in-memory store, the model edge is the fake, and git runs on a temporary
repository.
"""

from __future__ import annotations

import json
import logging
import subprocess
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

from devops_cli.config.constants import (
    CONST_ROADMAP_REFINE_END_MARKER,
    CONST_ROADMAP_REFINE_START_MARKER,
)
from devops_cli.exceptions import RoadmapRefineError, ServiceStoppingError
from devops_cli.exceptions.git import GitHubOperationError
from devops_cli.exceptions.roadmap import RoadmapItemChangedError
from devops_cli.roadmap.body_hash import body_hashes
from devops_cli.roadmap.refine.refine import (
    NextStep,
    RefinementProposal,
    apply_refine,
    plan_refine,
    render_proposal_section,
)
from devops_cli.roadmap.run import _row_span
from devops_cli.roadmap.service_stop import begin_service_stop, reset_service_stop
from devops_cli.roadmap.stores.store import ItemField, RefineRecordKey, ResolveRecordKey
from devops_cli.security.sanitizer import find_secret, redact_text
from tests.support.fakes.roadmap_store import InMemoryRoadmapStore
from tests.support.roadmap_job_result import result_fields
from tests.support.roadmap_refine import (
    comment_bodies,
    proposal_calls,
    require_item,
    run_refine_adapter,
)
from tests.support.service_stop import stop_error

if TYPE_CHECKING:
    from devops_cli.roadmap.stores.store import IssueComment
    from tests.support.fakes.model import ModelFake
    from tests.support.fakes.otlp import FakeCollector

pytestmark = [pytest.mark.usefixtures("keyring_store"), pytest.mark.live("git")]

REPO = "example/roadmap"
_READY = json.dumps(
    {
        "problem_statement": "The item needs a design.",
        "existing_tool": "Pydantic covers the schema check.",
        "acceptance_criteria": [
            {
                "name": "A design",
                "requirement": "The item SHALL have a design.",
                "scenario": "A person reads the item",
                "when": "a person reads the item",
                "then": "the design is in the item",
            }
        ],
    }
)


def _git(cwd: Path, *args: str) -> None:
    subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True)


@pytest.fixture
def git_repo(tmp_path: Path) -> Path:
    """A checkout of `REPO` whose one commit holds `src/sample.py`."""
    repo = tmp_path / "repo"
    (repo / "src").mkdir(parents=True)
    _git(repo, "init", "-q", "-b", "main")
    for key, value in (("user.email", "ci@example.com"), ("user.name", "CI")):
        _git(repo, "config", key, value)
    _git(repo, "config", "commit.gpgsign", "false")
    _git(repo, "remote", "add", "origin", f"https://example.com/{REPO}.git")
    (repo / "src" / "sample.py").write_text("def hello():\n    return 'hi'\n", encoding="utf-8")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "init")
    return repo


class _StopsOnComments(InMemoryRoadmapStore):
    """A store whose second read of the comments of issue `stopped` fails as the request budget
    fails it when the Service is stopping (#2753). The selection makes the first read, so the stop
    falls in the plan of that item, after the plans of the items before it."""

    stopped = 0
    comment_reads = 0

    def comments_on(self, number: int) -> list[IssueComment]:
        if number == self.stopped:
            self.comment_reads += 1
            if self.comment_reads == 2:
                raise stop_error()
        return super().comments_on(number)


def _seed_three(store: InMemoryRoadmapStore) -> list[int]:
    """Three New backlog items on a private repository, refined in the order returned."""
    store.seed_visibility(is_private=True)
    numbers = [
        store.seed_issue(
            f"Item {priority}",
            body=f"Body {priority}",
            fields={ItemField.STATUS: "New", ItemField.PRIORITY: priority},
        )
        for priority in ("P1-High", "P2-Medium", "P3-Low")
    ]
    return numbers


def _statuses(store: InMemoryRoadmapStore, numbers: list[int]) -> list[str | None]:
    return [item.status for item in (store.item(number) for number in numbers) if item]


def _round_lines(caplog: pytest.LogCaptureFixture) -> list[str]:
    """The lines that a round logs at its start and at its end."""
    return [
        record.getMessage()
        for record in caplog.records
        if record.name == "devops_cli.roadmap.refine.refine"
        and record.getMessage().startswith("Refine round")
    ]


def test_a_round_that_stops_in_item_three_keeps_items_one_and_two_and_the_next_round_takes_three(
    git_repo: Path, model_fake: ModelFake, caplog: pytest.LogCaptureFixture
) -> None:
    store = _StopsOnComments(repo=REPO)
    first, second, third = _seed_three(store)
    store.stopped = third
    model_fake.answer(_READY)

    with caplog.at_level(logging.INFO, logger="devops_cli.roadmap.refine.refine"):
        with pytest.raises(ServiceStoppingError) as stopped:
            run_refine_adapter(store, repo=REPO, clone_path=git_repo)
    after_stop = _statuses(store, [first, second, third])
    store.stopped = 0
    asked = len(proposal_calls(model_fake))
    run_refine_adapter(store, repo=REPO, clone_path=git_repo)

    assert (
        stopped.value.error_code,
        after_stop,
        [json.loads(call.prompt)["number"] for call in proposal_calls(model_fake)[asked:]],
        _statuses(store, [first, second, third]),
        _round_lines(caplog)[:2],
    ) == (
        "SERVICE_STOPPING",
        ["Ready", "Ready", "New"],
        [third],
        ["Ready", "Ready", "Ready"],
        [
            f"Refine round for {REPO} started: 3 item(s) taken.",
            f"Refine round for {REPO} ended: taken=3, written=2, failed=0.",
        ],
    )


def test_each_refine_item_runs_as_the_root_of_its_own_trace_linked_to_the_row(
    git_repo: Path, model_fake: ModelFake, otlp: FakeCollector
) -> None:
    """The refine row starts one trace for each item. The root span of each item holds one link
    to the `service.row refine` span, and the trace of the row holds no item span (#9266)."""
    store = InMemoryRoadmapStore(repo=REPO)
    numbers = _seed_three(store)
    model_fake.answer(_READY)

    with _row_span(REPO, "refine"):
        run_refine_adapter(store, repo=REPO, clone_path=git_repo)

    (row,) = [span for span in otlp.spans if span.name == "service.row refine"]
    items = [span for span in otlp.spans if span.name == "service.item refine"]
    assert [
        (
            span.attributes.get("service.item"),
            span.parent_span_id,
            span.trace_id == row.trace_id,
            span.links,
            span.attributes.get("service.result"),
        )
        for span in items
    ] == [
        (str(number), None, False, ((row.trace_id, row.span_id),), "success") for number in numbers
    ]
    assert len({span.trace_id for span in items}) == len(numbers)


def test_an_item_whose_write_fails_ends_its_trace_with_an_error(
    git_repo: Path, model_fake: ModelFake, otlp: FakeCollector
) -> None:
    """The `service.item refine` span of an item whose write fails holds `service.result`
    `error` and the error status, and the spans of the other items hold `success` (#9266)."""
    store = InMemoryRoadmapStore(repo=REPO)
    first, second, third = _seed_three(store)
    store.fail_write(write="set_field", item=second)
    model_fake.answer(_READY)

    with pytest.raises(RoadmapRefineError) as raised, _row_span(REPO, "refine"):
        run_refine_adapter(store, repo=REPO, clone_path=git_repo)

    assert (
        list(raised.value.failed_items),
        [
            (
                span.attributes.get("service.item"),
                span.attributes.get("service.result"),
                span.status_code,
            )
            for span in otlp.spans
            if span.name == "service.item refine"
        ],
    ) == (
        [second],
        [
            (str(first), "success", "STATUS_CODE_OK"),
            (str(second), "error", "STATUS_CODE_ERROR"),
            (str(third), "success", "STATUS_CODE_OK"),
        ],
    )


def test_a_refine_run_of_the_command_line_keeps_each_item_in_its_trace(
    git_repo: Path, model_fake: ModelFake, otlp: FakeCollector
) -> None:
    """A refine with no `item_traces`, as the command `devops roadmap refine` runs it, starts no
    `service.item refine` span, so the trace of the command holds the work of each item (#9266).
    The library spans are off here: the steps of an investigation go in linked traces (#11236)."""
    from devops_cli.telemetry import trace_span

    store = InMemoryRoadmapStore(repo=REPO)
    _seed_three(store)
    model_fake.answer(_READY)

    with trace_span("cli.refine"):
        plan_refine(store, repo=REPO, source=git_repo)

    (command_span,) = [span for span in otlp.spans if span.name == "cli.refine"]
    assert (
        [span.name for span in otlp.spans if span.name.startswith("service.")],
        {span.trace_id for span in otlp.spans},
        len(otlp.spans) > 1,
    ) == ([], {command_span.trace_id}, True)


def test_a_stop_during_item_one_writes_item_one_and_the_next_round_takes_the_others(
    git_repo: Path, model_fake: ModelFake
) -> None:
    """The Service gets SIGTERM while it refines item 1. Item 1 runs on to its write, then no next
    item starts, and the round ends with the stop. The next round takes items 2 and 3 (#4485)."""
    store = InMemoryRoadmapStore(repo=REPO)
    first, second, third = _seed_three(store)

    def ready(_prompt: str) -> str:
        begin_service_stop()
        return _READY

    model_fake.answer(ready)
    with pytest.raises(ServiceStoppingError) as stopped:
        run_refine_adapter(store, repo=REPO, clone_path=git_repo)
    after_stop = _statuses(store, [first, second, third])
    reset_service_stop()
    asked = len(proposal_calls(model_fake))
    model_fake.answer(_READY)
    run_refine_adapter(store, repo=REPO, clone_path=git_repo)

    assert (
        stopped.value.error_code,
        after_stop,
        [json.loads(call.prompt)["number"] for call in proposal_calls(model_fake)[asked:]],
    ) == ("SERVICE_STOPPING", ["Ready", "New", "New"], [second, third])


def test_a_write_that_fails_costs_the_other_items_nothing_and_the_round_logs_its_counts(
    git_repo: Path, model_fake: ModelFake, caplog: pytest.LogCaptureFixture
) -> None:
    store = InMemoryRoadmapStore(repo=REPO)
    first, second, third = _seed_three(store)
    store.fail_write(write="set_field", item=second)
    model_fake.answer(_READY)

    with caplog.at_level(logging.INFO, logger="devops_cli.roadmap.refine.refine"):
        with pytest.raises(RoadmapRefineError) as raised:
            run_refine_adapter(store, repo=REPO, clone_path=git_repo)

    assert (
        _statuses(store, [first, second, third]),
        list(raised.value.failed_items),
        raised.value.readied_count,
        _round_lines(caplog),
    ) == (
        ["Ready", "New", "Ready"],
        [second],
        2,
        [
            f"Refine round for {REPO} started: 3 item(s) taken.",
            f"Refine round for {REPO} ended: taken=3, written=2, failed=1.",
        ],
    )


def test_plan_refine_without_a_writer_writes_nothing(git_repo: Path, model_fake: ModelFake) -> None:
    store = InMemoryRoadmapStore(repo=REPO)
    numbers = _seed_three(store)
    model_fake.answer(_READY)

    plan = plan_refine(store, repo=REPO, source=git_repo)

    assert (len(plan.refined_items), store.writes, _statuses(store, numbers)) == (
        3,
        [],
        ["New", "New", "New"],
    )


def _lines_of(caplog: pytest.LogCaptureFixture, number: int) -> list[dict[str, str]]:
    """The result, the success flag and the class of each result line of item `number`."""
    return [
        {key: fields[key] for key in ("result", "success", "class")}
        for fields in result_fields(caplog)
        if fields["item"] == f"#{number}" and fields["job"] == "refine"
    ]


@pytest.mark.parametrize(
    ("error", "raises", "lines"),
    [
        pytest.param(
            RoadmapItemChangedError("The Status of the item changed since the read."),
            False,
            [],
            id="item-changed",
        ),
        pytest.param(
            GitHubOperationError("GitHub refused the write."),
            True,
            [{"result": "error", "success": "false", "class": "ci_infra"}],
            id="other-failure",
        ),
    ],
)
def test_only_a_write_that_the_change_of_the_item_refuses_is_a_skip(
    git_repo: Path,
    model_fake: ModelFake,
    caplog: pytest.LogCaptureFixture,
    error: Exception,
    raises: bool,
    lines: list[dict[str, str]],
) -> None:
    """The write of item 2 of 3 fails. When the item changed since the read, the round skips the
    item, writes no result line for it, as an alternatives check does, and ends with no error.
    Another failure of the write still fails the round, names the item and logs `error` (#5299)."""
    store = InMemoryRoadmapStore(repo=REPO)
    first, second, third = _seed_three(store)
    store.fail_write(write="set_field", item=second, error=error)
    model_fake.answer(_READY)

    with caplog.at_level(logging.INFO):
        if raises:
            with pytest.raises(RoadmapRefineError) as raised:
                run_refine_adapter(store, repo=REPO, clone_path=git_repo)
            failed = list(raised.value.failed_items)
        else:
            run_refine_adapter(store, repo=REPO, clone_path=git_repo)
            failed = []

    assert (_statuses(store, [first, second, third]), failed, _lines_of(caplog, second)) == (
        ["Ready", "New", "Ready"],
        [second] if raises else [],
        lines,
    )


def test_an_item_that_a_person_changes_during_the_round_is_skipped_and_read_again(
    git_repo: Path, model_fake: ModelFake, caplog: pytest.LogCaptureFixture
) -> None:
    """A person moves item 2 to Blocked while the model works on it. Refine writes nothing for
    item 2, logs one INFO line for it and no warning, writes the others, and the round ends with
    no error. The next round takes item 2 again (ADR 0042, #5299)."""
    store = InMemoryRoadmapStore(repo=REPO)
    first, second, third = _seed_three(store)
    person = store.as_actor("octocat")

    def ready(prompt: str) -> str:
        if json.loads(prompt)["number"] == second and require_item(store, second).status == "New":
            person.remove_label(second, "status/new")
            person.add_label(second, "status/blocked")
        return _READY

    model_fake.answer(ready)
    with caplog.at_level(logging.INFO, logger="devops_cli.roadmap.refine.refine"):
        run_refine_adapter(store, repo=REPO, clone_path=git_repo)
    levels = [
        record.levelno
        for record in caplog.records
        if record.name == "devops_cli.roadmap.refine.refine" and f"#{second}" in record.getMessage()
    ]
    person.remove_label(second, "status/blocked")
    person.add_label(second, "status/new")
    asked = len(proposal_calls(model_fake))
    model_fake.answer(_READY)
    run_refine_adapter(store, repo=REPO, clone_path=git_repo)

    assert (
        _statuses(store, [first, third]),
        levels,
        _round_lines(caplog),
        [json.loads(call.prompt)["number"] for call in proposal_calls(model_fake)[asked:]],
    ) == (
        ["Ready", "Ready"],
        [logging.INFO],
        [
            f"Refine round for {REPO} started: 3 item(s) taken.",
            f"Refine round for {REPO} ended: taken=3, written=2, failed=0.",
        ],
        [second],
    )


def test_an_item_whose_body_a_person_edits_during_the_round_is_skipped_not_written(
    git_repo: Path, model_fake: ModelFake, caplog: pytest.LogCaptureFixture
) -> None:
    """A person edits the body of item 2 while the model works on it. Refine writes nothing for
    item 2, logs no result line for it, not the next step of a body that it did not write, and the
    round counts item 2 as not written (#5299)."""
    store = InMemoryRoadmapStore(repo=REPO)
    _, second, _ = _seed_three(store)
    person = store.as_actor("octocat")

    def ready(prompt: str) -> str:
        if json.loads(prompt)["number"] == second:
            person.write_issue_body(second, "Body P2-Medium, edited by a person")
        return _READY

    model_fake.answer(ready)
    with caplog.at_level(logging.INFO):
        run_refine_adapter(store, repo=REPO, clone_path=git_repo)

    assert (
        require_item(store, second).status,
        _lines_of(caplog, second),
        _round_lines(caplog)[-1],
    ) == (
        "New",
        [],
        f"Refine round for {REPO} ended: taken=3, written=2, failed=0.",
    )


def test_a_section_that_changes_during_the_round_is_not_written(
    git_repo: Path, model_fake: ModelFake
) -> None:
    """A person changes one word between the markers of the refine section while the model works
    on the item. The round writes nothing for it, so its body keeps the section of the person, and
    the next round takes the item with that section (#8478)."""
    store = InMemoryRoadmapStore(repo=REPO)
    store.seed_visibility(is_private=True)
    body = (
        f"Body\n\n{CONST_ROADMAP_REFINE_START_MARKER}\n## Proposed design\nOld.\n"
        f"{CONST_ROADMAP_REFINE_END_MARKER}"
    )
    number = store.seed_issue(
        "Item", body=body, fields={ItemField.STATUS: "New", ItemField.PRIORITY: "P1-High"}
    )
    store.set_marks(
        require_item(store, number),
        {
            RefineRecordKey.BODY_HASH: body_hashes(body)[0],
            RefineRecordKey.SECTION_HASH: body_hashes(body)[1],
        },
    )
    model_fake.answer(_READY)
    plan = plan_refine(store, repo=REPO, source=git_repo)
    person_body = body.replace("Old.", "New.")
    store.as_actor("alice").write_issue_body(number, person_body)
    writes_before = store.job_writes()

    applied = apply_refine(store, plan)

    assert (
        store.read_issue_body(number),
        applied.changed_count,
        store.job_writes() == writes_before,
    ) == (person_body, 1, True)


# ── The secret check of the design reply and the Ready mark (#11860) ──────────


def _masked_secret() -> str:
    """A credential token, built at runtime so this file holds no masked text."""
    return "ghp_" + "a1B2c3D4e5F6g7H8i9J0k1L2m3N4o5P6q7R8"


def _masked_reply(secret: str) -> dict[str, object]:
    reply = json.loads(_READY)
    reply["acceptance_criteria"][0]["then"] = f"the value {secret} is in use"
    return reply


def _section_match(reply: dict[str, object]) -> object:
    section = render_proposal_section(RefinementProposal.model_validate(reply), [], "0" * 40, set())
    match = find_secret(section)
    assert match is not None
    return match


def _seed_round_item(store: InMemoryRoadmapStore, body: str = "Body") -> int:
    store.seed_visibility(is_private=True)
    return store.seed_issue(
        "Item", body=body, fields={ItemField.STATUS: "New", ItemField.PRIORITY: "P1-High"}
    )


def test_a_masked_design_reply_is_replaced_by_a_readable_reply(
    git_repo: Path, model_fake: ModelFake
) -> None:
    """A design reply that holds a masked example gets one replacement request that names the
    changed line and mask label, and refine writes the readable reply (#11860)."""
    secret = _masked_secret()
    store = InMemoryRoadmapStore(repo=REPO)
    number = _seed_round_item(store)
    first = _masked_reply(secret)
    first["problem_statement"] = "The first masked design."
    model_fake.answer(json.dumps(first), _READY)

    plan = plan_refine(store, repo=REPO, source=git_repo)
    apply_refine(store, plan)

    body = store.read_issue_body(number)
    match = _section_match(first)
    calls = proposal_calls(model_fake)
    findings = json.loads(calls[1].prompt)["judge_findings"]
    assert (
        len(calls),
        plan.refined_items[0].is_ready,
        require_item(store, number).status,
        "The item needs a design." in body,
        "The first masked design." in body,
        secret in body,
        any(str(match.line) in finding and match.label in finding for finding in findings),
        any(secret in call.prompt for call in model_fake.calls),
    ) == (2, True, "Ready", True, False, False, True, False)


def test_two_masked_design_replies_write_no_design_and_return_the_item_on_edit(
    git_repo: Path, model_fake: ModelFake
) -> None:
    """When both design replies fail the secret check, refine writes no section, comments the
    changed line, and returns the item with the next step `edit` (#11860)."""
    secret = _masked_secret()
    store = InMemoryRoadmapStore(repo=REPO)
    number = _seed_round_item(store)
    before = store.read_issue_body(number)
    masked = _masked_reply(secret)
    model_fake.answer(json.dumps(masked), json.dumps(masked))

    plan = plan_refine(store, repo=REPO, source=git_repo)
    apply_refine(store, plan)

    refined = plan.refined_items[0]
    match = _section_match(masked)
    comments = comment_bodies(store, number)
    body = store.read_issue_body(number)
    assert (
        refined.next_step,
        refined.is_ready,
        require_item(store, number).status,
        body,
        "## Proposed design" in body,
        any(str(match.line) in comment and match.label in comment for comment in comments),
        len(proposal_calls(model_fake)),
    ) == (NextStep.EDIT, False, "New", before, False, True, 2)


def test_a_masked_existing_body_text_prevents_the_ready_mark(
    git_repo: Path, model_fake: ModelFake
) -> None:
    """A masked value in existing body text keeps the item off Ready, writes the readable design
    section, and posts a comment that names the changed line (#11860)."""
    secret = _masked_secret()
    store = InMemoryRoadmapStore(repo=REPO)
    number = _seed_round_item(store, body=f"Body with {secret}")
    model_fake.answer(_READY)

    plan = plan_refine(store, repo=REPO, source=git_repo)
    apply_refine(store, plan)

    refined = plan.refined_items[0]
    body = store.read_issue_body(number)
    match = find_secret(body)
    comments = comment_bodies(store, number)
    assert match is not None
    assert (
        "## Proposed design" in body,
        refined.is_ready,
        refined.next_step,
        require_item(store, number).status,
        any(str(match.line) in comment and match.label in comment for comment in comments),
    ) == (True, False, NextStep.EDIT, "New", True)


def test_a_ready_item_passes_the_stage_secret_check(git_repo: Path, model_fake: ModelFake) -> None:
    """A Ready item that refine writes has a title and body that `redact_text` leaves unchanged,
    the predicate of stage selection (#11860)."""
    store = InMemoryRoadmapStore(repo=REPO)
    number = _seed_round_item(store)
    model_fake.answer(_READY)

    plan = plan_refine(store, repo=REPO, source=git_repo)
    apply_refine(store, plan)

    item = require_item(store, number)
    assert (
        plan.refined_items[0].is_ready,
        item.status,
        redact_text(item.title),
        redact_text(item.body),
    ) == (True, "Ready", item.title, item.body)


def test_a_masked_title_waits_with_no_model_call_until_its_correction(
    git_repo: Path, model_fake: ModelFake
) -> None:
    """No round can correct a title, so refine asks no model while the mask changes the title, and
    takes the item after the correction (#11860)."""
    secret = _masked_secret()
    store = InMemoryRoadmapStore(repo=REPO)
    number = _seed_round_item(store)
    store.rename_by_hand(number, f"fix: the token {secret} stays")

    held = plan_refine(store, repo=REPO, source=git_repo)
    calls_while_held = len(model_fake.calls)
    store.rename_by_hand(number, "fix: the token stays")
    model_fake.answer(_READY)
    apply_refine(store, plan_refine(store, repo=REPO, source=git_repo))

    (reason,) = held.waiting_items[0].details
    assert (
        held.refined_items,
        calls_while_held,
        "The title" in reason,
        secret in reason,
        require_item(store, number).status,
    ) == ([], 0, True, False, "Ready")


def test_two_masked_design_replies_spend_no_call_in_the_next_round(
    git_repo: Path, model_fake: ModelFake
) -> None:
    """The round records the answers of resolve that it read, so an item with such answers waits
    for its body edit and asks no model again (#11860)."""
    store = InMemoryRoadmapStore(repo=REPO)
    number = _seed_round_item(store)
    store.set_marks(require_item(store, number), {ResolveRecordKey.ANSWERS_HASH: "h-1"})
    masked = json.dumps(_masked_reply(_masked_secret()))
    model_fake.answer(masked, masked, masked, masked)

    apply_refine(store, plan_refine(store, repo=REPO, source=git_repo))
    calls = len(proposal_calls(model_fake))
    apply_refine(store, plan_refine(store, repo=REPO, source=git_repo))

    assert (calls, len(proposal_calls(model_fake))) == (2, 2)


def test_two_masked_design_replies_on_an_item_that_a_person_set_ready_wait_for_an_answer(
    git_repo: Path, model_fake: ModelFake
) -> None:
    """Refine does not take back the Ready of a person. The item gets no further model call until
    a person answers, and a comment then brings it back one time (#11860)."""
    store = InMemoryRoadmapStore(repo=REPO)
    store.seed_visibility(is_private=True)
    number = store.seed_issue(
        "Item", body="Body", fields={ItemField.STATUS: "Ready", ItemField.PRIORITY: "P1-High"}
    )
    masked = json.dumps(_masked_reply(_masked_secret()))
    model_fake.answer(masked, masked)

    apply_refine(store, plan_refine(store, repo=REPO, source=git_repo))
    first = require_item(store, number)
    calls = len(proposal_calls(model_fake))
    apply_refine(store, plan_refine(store, repo=REPO, source=git_repo))
    calls_after_wait = len(proposal_calls(model_fake))
    store.seed_comment(number, "Use a placeholder in the example.", author_login="owner")
    model_fake.answer(_READY)
    apply_refine(store, plan_refine(store, repo=REPO, source=git_repo))
    apply_refine(store, plan_refine(store, repo=REPO, source=git_repo))

    assert (
        first.status,
        first.job_record[RefineRecordKey.NEXT_STEP],
        calls,
        calls_after_wait,
        len(proposal_calls(model_fake)),
        require_item(store, number).job_record[RefineRecordKey.NEXT_STEP],
    ) == ("Ready", "edit", 2, 2, 3, "ready")
