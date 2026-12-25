"""`devops roadmap refine --job-item`: the refine unit refines one item, and only when the rules of
a round take it at the start of the pod (#4568).
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import TYPE_CHECKING, Any

import pytest
import yaml

from devops_cli.ai.client.models import AIClientError
from devops_cli.config.constants import (
    CONST_ROADMAP_REFINE_OUTSIDE_MARKER,
    CONST_ROADMAP_REFINE_START_MARKER,
    CONST_ROADMAP_STATUS_READY,
)
from devops_cli.core import process as core_process
from devops_cli.exceptions.roadmap import SharedStateUnavailableError
from devops_cli.github.app_installation import ROW_TOKEN_PERMISSIONS
from devops_cli.github.repo_ref import ServiceRow
from devops_cli.roadmap.stores.store import ItemField
from tests.support.fakes.model import ModelAnswer
from tests.support.fakes.roadmap_store import InMemoryRoadmapStore
from tests.support.paths import REPO_ROOT
from tests.support.roadmap_job_result import stderr_result_fields
from tests.support.roadmap_refine import (
    PLACED,
    READY,
    REPO,
    proposal_calls,
    require_item,
    seed_item,
)

if TYPE_CHECKING:
    from tests.support.fakes.model import ModelFake

pytestmark = pytest.mark.usefixtures("keyring_store")


def _job_item(
    cli: Callable[..., Any], source: Path, number: int, *extra: str, confirm: bool = True
) -> Any:
    argv = ["roadmap", "refine", "--repo", REPO, "--source", str(source), "--job-item", str(number)]
    return cli([*argv, *extra, *(["--confirm"] if confirm else [])])


def _has_section(store: InMemoryRoadmapStore, number: int) -> bool:
    return CONST_ROADMAP_REFINE_START_MARKER in store.read_issue_body(number)


def test_job_item_refines_the_named_item_and_no_other_item_that_a_round_would_take(
    git_repo: Path, store: InMemoryRoadmapStore, model_fake: ModelFake, cli: Callable[..., Any]
) -> None:
    """Two New P1 items are both due, and the unit of the first reads no comment of the second
    and calls the model once (#4568)."""
    store.seed_visibility(is_private=True)
    first = seed_item(store, "New", "P1-High")
    second = seed_item(store, "New", "P1-High")
    model_fake.answer(READY)

    result = _job_item(cli, git_repo, first)

    assert (
        result.exit_code,
        _has_section(store, first),
        require_item(store, first).status,
        _has_section(store, second),
        require_item(store, second).status,
        len(proposal_calls(model_fake)),
    ) == (0, True, CONST_ROADMAP_STATUS_READY, False, "New", 1), result.output


def test_job_item_calls_no_model_for_an_item_that_the_rules_make_wait_and_writes_what_it_owes(
    git_repo: Path, store: InMemoryRoadmapStore, model_fake: ModelFake, cli: Callable[..., Any]
) -> None:
    """An item that an account without write access opened waits on a person. A round refines
    no such item, so the unit makes no model call and exits 0, and it writes the one notice that
    the selection owes the author (`--item` would refine the item, since a person asked)."""
    store.seed_visibility(is_private=True)
    outside = store.seed_issue(
        "Outside",
        body="Body outside",
        fields={ItemField.PRIORITY: "P1-High", ItemField.STATUS: "New"},
        author_association="NONE",
    )
    model_fake.answer(READY)

    first = _job_item(cli, git_repo, outside)
    second = _job_item(cli, git_repo, outside)
    notices = [
        c for c in store.comments_on(outside) if CONST_ROADMAP_REFINE_OUTSIDE_MARKER in c.body
    ]

    assert (
        first.exit_code,
        second.exit_code,
        len(proposal_calls(model_fake)),
        _has_section(store, outside),
        len(notices),
    ) == (0, 0, 0, False, 1), first.output


def test_job_item_does_nothing_for_an_item_that_a_round_would_not_take(
    git_repo: Path, store: InMemoryRoadmapStore, model_fake: ModelFake, cli: Callable[..., Any]
) -> None:
    """A unit that waited in the queue behind another unit of the same item finds the item done:
    it holds the record of its last round and an unchanged body, so a round takes it no more.
    The second unit makes no model call and no write (#4568)."""
    store.seed_visibility(is_private=True)
    number = seed_item(store, "New", "P1-High")
    model_fake.answer(READY)
    first = _job_item(cli, git_repo, number)
    calls, writes = len(model_fake.calls), len(store.writes)

    second = _job_item(cli, git_repo, number)

    assert (
        first.exit_code,
        second.exit_code,
        require_item(store, number).status,
        len(model_fake.calls) - calls,
        len(store.writes) - writes,
    ) == (0, 0, CONST_ROADMAP_STATUS_READY, 0, 0), second.output


def test_job_item_and_item_exclude_each_other(
    git_repo: Path, store: InMemoryRoadmapStore, model_fake: ModelFake, cli: Callable[..., Any]
) -> None:
    store.seed_visibility(is_private=True)
    number = seed_item(store, "New", "P1-High")

    result = _job_item(cli, git_repo, number, "--item", str(number))

    assert (result.exit_code, len(model_fake.calls)) == (1, 0)
    assert "--item" in result.output
    assert "--job-item" in result.output


def test_job_item_exits_75_when_a_coordination_key_does_not_answer_and_1_on_a_typed_stop(
    git_repo: Path,
    store: InMemoryRoadmapStore,
    model_fake: ModelFake,
    cli: Callable[..., Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Only 75 gets a retry of the Workflow (JB4 of the service patterns): a key of Valkey that
    does not answer is the one error that a later run can cure, and a failed model call is not."""
    store.seed_visibility(is_private=True)
    number = seed_item(store, "New", "P1-High")

    def unavailable(*_a: Any, **_kw: Any) -> Any:
        raise SharedStateUnavailableError("The coordination key does not answer.")

    with monkeypatch.context() as patched:
        patched.setattr(store, "open_items", unavailable)
        transient = _job_item(cli, git_repo, number)

    model_fake.answer(AIClientError("the gateway timed out"))
    failed = _job_item(cli, git_repo, number)

    assert (transient.exit_code, failed.exit_code) == (75, 1), failed.output


def test_job_item_asks_for_the_token_permissions_of_the_refine_row_only(
    git_repo: Path,
    store: InMemoryRoadmapStore,
    model_fake: ModelFake,
    cli: Callable[..., Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    minted: list[dict[str, str]] = []

    def opened(repo: str, **_kw: Any) -> InMemoryRoadmapStore:
        permissions = core_process.active_token_permissions()
        assert permissions is not None
        minted.append(dict(permissions))
        return store

    monkeypatch.setattr("devops_cli.roadmap.stores.store.get_roadmap_store", opened)
    store.seed_visibility(is_private=True)
    number = seed_item(store, "New", "P1-High")
    model_fake.answer(READY)

    result = _job_item(cli, git_repo, number)

    assert (result.exit_code, minted) == (0, [dict(ROW_TOKEN_PERMISSIONS[ServiceRow.REFINE])])


def test_job_item_writes_one_result_line_with_tokens_and_cost_to_stderr(
    git_repo: Path, store: InMemoryRoadmapStore, model_fake: ModelFake, cli: Callable[..., Any]
) -> None:
    """The spend of the unit goes to its pod log, as the stage Job writes it, because the ledger
    file of a pod ends with the pod (#4568)."""
    store.seed_visibility(is_private=True)
    number = seed_item(store, "New", "P1-High")
    model_fake.answer(
        ModelAnswer(content=READY.model_dump_json(), input_tokens=100, output_tokens=23)
    )

    result = _job_item(cli, git_repo, number)

    lines = [line for line in stderr_result_fields(result.stderr) if line["job"] == "refine"]
    (line,) = lines
    assert (result.exit_code, line["tokens"], "cost_usd_micros" in line) == (0, "123", True)


def test_job_item_writes_nothing_for_an_item_whose_body_changed_during_the_round(
    git_repo: Path, store: InMemoryRoadmapStore, model_fake: ModelFake, cli: Callable[..., Any]
) -> None:
    """The edit checks run in the unit as in a round: a body that a person changed between the
    read and the write stops the write, and the next round reads the item again (ADR 0042)."""
    store.seed_visibility(is_private=True)
    number = seed_item(store, "New", "P1-High")

    def edit_then_answer(_prompt: str) -> Any:
        store.as_actor("alice").write_issue_body(number, "Body P1-High, edited")
        return READY

    model_fake.answer(edit_then_answer)

    result = _job_item(cli, git_repo, number)

    assert (
        result.exit_code,
        store.read_issue_body(number),
        require_item(store, number).status,
    ) == (0, "Body P1-High, edited", "New"), result.output


def test_job_item_without_confirm_is_a_preview_and_writes_nothing(
    git_repo: Path, store: InMemoryRoadmapStore, model_fake: ModelFake, cli: Callable[..., Any]
) -> None:
    store.seed_visibility(is_private=True)
    number = store.seed_issue("Item", body="Body", fields=PLACED)
    store.set_field(require_item(store, number), ItemField.STATUS, "New")
    model_fake.answer(READY)

    result = _job_item(cli, git_repo, number, confirm=False)

    assert (result.exit_code, store.read_issue_body(number)) == (0, "Body")


def test_job_item_without_source_reads_a_blobless_clone_of_the_repository(
    git_repo: Path,
    store: InMemoryRoadmapStore,
    model_fake: ModelFake,
    cli: Callable[..., Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The pod has no checkout, so the unit clones the repository without blobs, as a stage unit
    does, to read the file tree and the commit times of the cited paths (#4568, #5483)."""
    from devops_cli.roadmap import run as run_module

    asked: list[tuple[str, bool]] = []

    def clone(repo: str, *, blobless: bool = False) -> Path:
        asked.append((repo, blobless))
        return git_repo

    monkeypatch.setattr(run_module, "status_clone", clone)
    store.seed_visibility(is_private=True)
    number = seed_item(store, "New", "P1-High")
    model_fake.answer(READY)

    result = cli(["roadmap", "refine", "--repo", REPO, "--job-item", str(number), "--confirm"])

    assert (result.exit_code, asked, _has_section(store, number)) == (
        0,
        [(REPO, True)],
        True,
    ), result.output


def test_the_commands_of_the_workflow_template_refine_the_item(
    git_repo: Path,
    store: InMemoryRoadmapStore,
    model_fake: ModelFake,
    cli: Callable[..., Any],
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    """The commands that the pod runs, read from the WorkflowTemplate, call the model and make the
    item Ready. A pod whose commands do no refine work ends as Succeeded too (#11220)."""
    from devops_cli.roadmap import run as run_module

    store.seed_visibility(is_private=True)
    number = seed_item(store, "New", "P1-High")
    model_fake.answer(READY)
    monkeypatch.setattr(run_module, "status_clone", lambda *_a, **_k: git_repo)
    manifest = REPO_ROOT / "k8s" / "devops" / "workflowtemplate-roadmap-refine.yaml"
    (pod,) = yaml.safe_load(manifest.read_text(encoding="utf-8"))["spec"]["templates"]
    values = {
        "{{workflow.parameters.repo}}": REPO,
        "{{workflow.parameters.item}}": str(number),
        "/run/roadmap": str(tmp_path / "run"),
    }

    results = [
        cli([values.get(arg, arg) for arg in container["args"]])
        for container in (*pod.get("initContainers", ()), pod["container"])
        if container.get("command") == ["devops"]
    ]

    assert (
        [result.exit_code for result in results],
        _has_section(store, number),
        require_item(store, number).status,
        len(proposal_calls(model_fake)),
    ) == ([0] * len(results), True, CONST_ROADMAP_STATUS_READY, 1), results[-1].output
