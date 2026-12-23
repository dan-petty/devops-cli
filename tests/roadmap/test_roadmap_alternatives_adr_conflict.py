"""Tests for ADR conflict detection in alternatives and mode-gated edit waits in refine (#5514)."""

from __future__ import annotations

import json
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from functools import partial
from pathlib import Path
from typing import Any

import pytest
import yaml
from pydantic_ai.messages import ModelMessage, UserPromptPart
from typer.testing import CliRunner

from devops_cli.commands.roadmap import app as roadmap_app
from devops_cli.config.defaults import DEFAULT_FIRECRAWL_SEARCH_URL
from devops_cli.config.settings import load_settings
from devops_cli.roadmap import alternatives, alternatives_phases
from devops_cli.roadmap.adr_conflict_asked import conflict_asked_of
from devops_cli.roadmap.alternatives import (
    AlternativesReply,
    Verdict,
    plan_alternatives,
)
from devops_cli.roadmap.alternatives_phases import prepare_alternatives, publish_alternatives
from devops_cli.roadmap.decision_point import DecisionRecord, parse_record
from devops_cli.roadmap.references.relevance import relevance_of
from devops_cli.roadmap.refine.refine import NextStep
from devops_cli.roadmap.stage.stage_verify import Verification
from devops_cli.roadmap.stores.store import (
    AlternativesRecordKey,
    CodeSearchHit,
    ItemField,
    ReferenceFacts,
    decode_job_record,
)
from tests.support.fakes.http import WebFake
from tests.support.fakes.jev import JevFake
from tests.support.fakes.model import ModelFake
from tests.support.fakes.roadmap_store import InMemoryRoadmapStore
from tests.support.paths import REPO_ROOT
from tests.support.roadmap_alternatives import apply_alternatives
from tests.support.roadmap_refine import (
    READY,
    git_repo,  # noqa: F401
    refine_round,
)
from tests.support.scripted_model import Script, call

pytestmark = pytest.mark.usefixtures("keyring_store")

REPO = "example/roadmap"
NOW = datetime(2026, 10, 29, 12, 0, tzinfo=UTC)
REFINE_SHA = "0123456789abcdef0123456789abcdef01234567"
PLACED = {ItemField.PRIORITY: "P2-Medium"}

ADR_BODY = """---
status: accepted
date: 2026-10-23
decision-makers: [owner]
issue: 7
---
# Keep queue state in Valkey

## Considered Options

- **Valkey queue**: chosen.
- **Polling loop in memory**: rejected. It loses state on restart.
"""


def _setup_web(
    config: Callable[..., Any], web: WebFake, *, adr_conflicts: str | None = None
) -> None:
    roadmap_cfg = {"alternatives": {"adr_conflicts": adr_conflicts}} if adr_conflicts else {}
    config(
        search={"providers": ["firecrawl"]},
        firecrawl={"api_key": "fc-test"},
        roadmap=roadmap_cfg,
    )
    payload = json.dumps(
        {
            "success": True,
            "data": {
                "web": [{"title": "Hit", "url": "https://example.com/tool", "description": "x"}]
            },
        }
    ).encode()
    web.content(DEFAULT_FIRECRAWL_SEARCH_URL, payload)


def _seed_adr(store: InMemoryRoadmapStore) -> None:
    store.seed_file("docs/adr/9007-queue-state.md", ADR_BODY)


def _prompt_of(messages: list[ModelMessage]) -> dict[str, Any]:
    text = next(
        part.content
        for message in messages
        for part in getattr(message, "parts", ())
        if isinstance(part, UserPromptPart)
    )
    return dict(json.loads(str(text)))


def test_decode_job_record_retains_alternatives_adr_conflict_key() -> None:
    """`decode_job_record` keeps `alternatives.adr_conflict` as a known key."""
    encoded = json.dumps(
        {
            "adr": "9007",
            "option": "Polling loop in memory",
            "quote": "Add a polling loop in memory",
        }
    )
    decoded = decode_job_record({"alternatives.adr_conflict": encoded})
    assert decoded["alternatives.adr_conflict"] == encoded
    assert AlternativesRecordKey.ADR_CONFLICT.value == "alternatives.adr_conflict"


def test_alternatives_confirms_adr_conflict_writes_record_and_block_line(
    config: Callable[..., Any],
    web: WebFake,
    tmp_path: Path,
) -> None:
    """A confirmed ADR conflict writes `alternatives.adr_conflict` and one block line."""
    from devops_cli.roadmap.alternatives import AdrConflict

    _setup_web(config, web)
    store = InMemoryRoadmapStore(repo=REPO, is_private=False)
    _seed_adr(store)
    number = store.seed_issue(
        "feat(roadmap): add state loop",
        body="Add a polling loop in memory to keep state across ticks.",
        fields={**PLACED, ItemField.STATUS: "New"},
        author_association="COLLABORATOR",
    )
    reply = AlternativesReply(
        verdict=Verdict.NONE,
        reason="No external library replaces the internal worker loop.",
        adr_conflict=AdrConflict(
            adr=9007,
            option="Polling loop in memory",
            quote="Add a polling loop in memory",
        ),
    )
    script = Script(call("search_web", query="state loop"), reply)

    plan = plan_alternatives(
        store, repo=REPO, source=tmp_path, investigator=script.model(), now=NOW
    )
    apply_alternatives(store, plan)

    item = store.item(number)
    assert item is not None
    decoded = decode_job_record(item.job_record)
    assert "9007" in (decoded.get(AlternativesRecordKey.ADR_CONFLICT) or "")
    assert "ADR 9007" in item.body
    assert "Polling loop in memory" in item.body


@pytest.mark.parametrize(
    ("adr", "option", "quote"),
    [
        (9999, "Polling loop in memory", "Add a polling loop in memory"),
        (9007, "Valkey queue", "Add a polling loop in memory"),
        (9007, "Polling loop in memory", "text absent from item body"),
        (9007, "Polling loop in memory", "hidden only in refine section"),
    ],
)
def test_alternatives_drops_unconfirmed_adr_conflict_proposals(
    config: Callable[..., Any],
    web: WebFake,
    tmp_path: Path,
    adr: int,
    option: str,
    quote: str,
) -> None:
    """Drop `adr_conflict` unless ADR is in decisions, option is rejected, and quote is in item text."""
    from devops_cli.roadmap.alternatives import AdrConflict

    _setup_web(config, web)
    store = InMemoryRoadmapStore(repo=REPO, is_private=False)
    _seed_adr(store)
    body = (
        "Add a polling loop in memory to keep state across ticks.\n\n"
        "<!-- devops-roadmap-refine:start -->\nhidden only in refine section\n"
        "<!-- devops-roadmap-refine:end -->"
    )
    number = store.seed_issue(
        "feat(roadmap): add state loop",
        body=body,
        fields={**PLACED, ItemField.STATUS: "New"},
        author_association="COLLABORATOR",
    )
    reply = AlternativesReply(
        verdict=Verdict.NONE,
        reason="No open library fits this repository state check.",
        adr_conflict=AdrConflict(adr=adr, option=option, quote=quote),
    )
    script = Script(call("search_web", query="state loop"), reply)

    plan = plan_alternatives(
        store, repo=REPO, source=tmp_path, investigator=script.model(), now=NOW
    )
    apply_alternatives(store, plan)

    item = store.item(number)
    assert item is not None
    assert AlternativesRecordKey.ADR_CONFLICT not in decode_job_record(item.job_record)
    assert "conflict:" not in item.body


def test_alternatives_no_adr_dir_writes_no_conflict_and_adds_no_calls(
    config: Callable[..., Any],
    web: WebFake,
    tmp_path: Path,
) -> None:
    """Repositories without `docs/adr/` record no conflict and issue the same model turns."""
    from devops_cli.roadmap.alternatives import AdrConflict

    _setup_web(config, web)
    store = InMemoryRoadmapStore(repo=REPO, is_private=False)
    store.seed_file("README.md", "# Example\n")
    number = store.seed_issue(
        "feat(roadmap): add state loop",
        body="Add a polling loop in memory.",
        fields={**PLACED, ItemField.STATUS: "New"},
        author_association="COLLABORATOR",
    )
    reply = AlternativesReply(
        verdict=Verdict.NONE,
        reason="No open library applies.",
        adr_conflict=AdrConflict(
            adr=9007,
            option="Polling loop in memory",
            quote="Add a polling loop in memory",
        ),
    )
    script = Script(call("search_web", query="state loop"), reply)

    plan = plan_alternatives(
        store, repo=REPO, source=tmp_path, investigator=script.model(), now=NOW
    )
    apply_alternatives(store, plan)

    assert len(script.seen) == 2
    assert "decisions" not in _prompt_of(script.seen[0])
    item = store.item(number)
    assert item is not None
    assert AlternativesRecordKey.ADR_CONFLICT not in decode_job_record(item.job_record)


def test_plan_mode_changes_nothing_and_on_mode_sets_and_clears_edit_step(
    config: Callable[..., Any],
    web: WebFake,
    git_repo: Path,  # noqa: F811
    model_fake: ModelFake,
    tmp_path: Path,
) -> None:
    """Mode `plan` keeps refine unchanged; mode `on` sets `edit` with ADR details until cleared."""
    from devops_cli.roadmap.alternatives import AdrConflict

    _setup_web(config, web)
    assert load_settings().roadmap.alternatives.adr_conflicts == "plan"

    store = InMemoryRoadmapStore(repo=REPO, is_private=False)
    _seed_adr(store)
    store.seed_issue(
        "feat(roadmap): add state loop",
        body="Add a polling loop in memory to keep state across ticks.",
        fields={**PLACED, ItemField.STATUS: "New"},
        author_association="COLLABORATOR",
    )
    conflict_reply = AlternativesReply(
        verdict=Verdict.NONE,
        reason="No external library applies.",
        adr_conflict=AdrConflict(
            adr=9007,
            option="Polling loop in memory",
            quote="Add a polling loop in memory",
        ),
    )
    alt_plan = plan_alternatives(
        store,
        repo=REPO,
        source=tmp_path,
        investigator=Script(call("search_web", query="state loop"), conflict_reply).model(),
        now=NOW,
    )
    apply_alternatives(store, alt_plan)

    source_dir = git_repo
    model_fake.answer(READY, Verification(findings=[]))

    plan_mode_refine = refine_round(store, source_dir)
    assert plan_mode_refine.refined_items[0].next_step is not NextStep.EDIT

    # Switch setting to `on`: refine puts a new item with current-body conflict into NextStep.EDIT.
    second_number = store.seed_issue(
        "feat(roadmap): second state loop",
        body="Add a polling loop in memory for worker coordination.",
        fields={**PLACED, ItemField.STATUS: "New"},
        author_association="COLLABORATOR",
    )
    second_alt_plan = plan_alternatives(
        store,
        repo=REPO,
        source=tmp_path,
        item_number=second_number,
        investigator=Script(call("search_web", query="state loop"), conflict_reply).model(),
        now=NOW + timedelta(minutes=1),
    )
    apply_alternatives(store, second_alt_plan)

    _setup_web(config, web, adr_conflicts="on")
    on_mode_refine = refine_round(store, source_dir)
    refined = on_mode_refine.refined_items[0]
    assert refined.next_step is NextStep.EDIT
    assert refined.reason_comment is not None
    assert "9007" in refined.reason_comment
    assert "Polling loop in memory" in refined.reason_comment

    # Person edits the body and alternatives runs again cleanly with no conflict.
    updated_body = store.read_issue_body(second_number).replace(
        "Add a polling loop in memory",
        "Store queue state in Valkey",
    )
    store.edit_body_by_hand(second_number, updated_body)
    clean_reply = AlternativesReply(verdict=Verdict.NONE, reason="No external library applies.")
    clean_plan = plan_alternatives(
        store,
        repo=REPO,
        source=source_dir,
        item_number=second_number,
        investigator=Script(call("search_web", query="valkey"), clean_reply).model(),
        now=NOW + timedelta(minutes=5),
    )
    apply_alternatives(store, clean_plan)

    refreshed_item = store.item(second_number)
    assert refreshed_item is not None
    assert AlternativesRecordKey.ADR_CONFLICT not in decode_job_record(refreshed_item.job_record)

    model_fake.reset()
    model_fake.answer(READY, Verification(findings=[]))
    after_edit_refine = refine_round(store, source_dir)
    assert after_edit_refine.refined_items[0].next_step is not NextStep.EDIT


def test_off_mode_clears_recorded_conflict_and_chosen_option_is_rejected(
    config: Callable[..., Any],
    web: WebFake,
    tmp_path: Path,
) -> None:
    """Mode `off` records no conflict and clears any prior `alternatives.adr_conflict`."""
    from devops_cli.roadmap.alternatives import AdrConflict

    _setup_web(config, web)
    store = InMemoryRoadmapStore(repo=REPO, is_private=False)
    _seed_adr(store)
    number = store.seed_issue(
        "feat(roadmap): add state loop",
        body="Add a polling loop in memory to keep state across ticks.",
        fields={**PLACED, ItemField.STATUS: "New"},
        author_association="COLLABORATOR",
    )
    reply = AlternativesReply(
        verdict=Verdict.NONE,
        reason="No external library replaces the internal worker loop.",
        adr_conflict=AdrConflict(
            adr=9007,
            option="Polling loop in memory",
            quote="Add a polling loop in memory",
        ),
    )
    first = plan_alternatives(
        store,
        repo=REPO,
        source=tmp_path,
        investigator=Script(call("search_web", query="state loop"), reply).model(),
        now=NOW,
    )
    apply_alternatives(store, first)
    item_before = store.item(number)
    assert item_before is not None
    assert AlternativesRecordKey.ADR_CONFLICT in decode_job_record(item_before.job_record)

    _setup_web(config, web, adr_conflicts="off")
    second = plan_alternatives(
        store,
        repo=REPO,
        source=tmp_path,
        item_number=number,
        investigator=Script(call("search_web", query="state loop"), reply).model(),
        now=NOW + timedelta(minutes=1),
    )
    apply_alternatives(store, second)
    item_after = store.item(number)
    assert item_after is not None
    assert not decode_job_record(item_after.job_record).get(AlternativesRecordKey.ADR_CONFLICT)
    assert "ADR 9007 conflict:" not in item_after.body


def test_alternatives_and_refine_docs_name_adr_conflict_setting_and_gate() -> None:
    """`docs/roadmap/alternatives.md` and `docs/roadmap/refine.md` document the conflict feature."""
    for rel in ("docs/roadmap/alternatives.md", "docs/roadmap/refine.md"):
        text = (REPO_ROOT / rel).read_text(encoding="utf-8")
        assert "adr_conflict" in text
        assert "roadmap.alternatives.adr_conflicts" in text
        assert "30" in text


CONFLICT_REPLY = AlternativesReply.model_validate(
    {
        "verdict": "none",
        "reason": "No external library replaces the internal worker loop.",
        "adr_conflict": {
            "adr": 9007,
            "option": "Polling loop in memory",
            "quote": "Add a polling loop in memory",
        },
        "reference_queries": ["asyncio polling loop"],
    }
)


@pytest.fixture
def conflict_item(
    config: Callable[..., Any], monkeypatch: pytest.MonkeyPatch, web: WebFake, jev: JevFake
) -> tuple[InMemoryRoadmapStore, int]:
    """A store with an ADR, an item that asks for its rejected option, and one reference link of
    the item. Each point of the check runs in its default mode on the fake decision model."""
    _setup_web(config, web)
    monkeypatch.setenv("DEVOPS_CLI_AI_DECISION_MODEL", "typesafe/jev-1.14")
    for name in ("DEVOPS_CLI_SERVICE_GITHUB_APP_PRIVATE_KEY", "GH_TOKEN", "GITHUB_TOKEN"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(
        alternatives, "conflict_asked_of", partial(conflict_asked_of, model=jev.model)
    )
    monkeypatch.setattr(alternatives_phases, "relevance_of", partial(relevance_of, model=jev.model))
    store = InMemoryRoadmapStore(repo=REPO, is_private=False)
    _seed_adr(store)
    store.seed_reference_facts(
        ReferenceFacts(
            full_name="example/loop",
            url="https://github.com/example/loop",
            private=False,
            license="MIT",
            pushed_at=NOW - timedelta(days=5),
            stars=100,
            head_sha=REFINE_SHA,
        )
    )
    store.seed_other_file("example/loop", "src/loop.py", "def polling(): ...\n", ref=REFINE_SHA)
    store.seed_code_search(
        "asyncio polling loop", CodeSearchHit(repository="example/loop", path="src/loop.py")
    )
    number = store.seed_issue(
        "feat(roadmap): add state loop",
        body="Add a polling loop in memory to keep state across ticks.",
        fields={**PLACED, ItemField.STATUS: "New"},
        author_association="COLLABORATOR",
    )
    return store, number


def _script() -> Any:
    return Script(call("search_web", query="state loop"), CONFLICT_REPLY).model()


def _template_containers_with(variable: str) -> set[str]:
    """The containers of WorkflowTemplate `roadmap-alternatives` whose environment has `variable`."""
    path = REPO_ROOT / "k8s/devops/workflowtemplate-roadmap-alternatives.yaml"
    (template,) = yaml.safe_load(path.read_text(encoding="utf-8"))["spec"]["templates"]
    return {
        container["name"]
        for container in (*template["initContainers"], template["container"])
        if any(entry["name"] == variable for entry in container["env"])
    }


def test_the_phase_that_asks_about_a_conflict_is_the_container_with_the_model_key(
    conflict_item: tuple[InMemoryRoadmapStore, int],
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    jev: JevFake,
) -> None:
    """`publish` holds the GitHub write token and no model key (ADR 0061), so a request from it
    gets HTTP 401. The `agent` phase asks, its pod log holds the decision record with the
    probability, and `publish` records the conflict whatever the band (#10605). `publish` verifies
    a reference link, and a default mode of `brain.reference_relevance` asks nothing there (#11159).
    """
    store, number = conflict_item
    jev.picks["asks_rejected_option"] = 0.02
    monkeypatch.setattr(alternatives_phases, "get_task_model", lambda _task: _script())
    work = tmp_path / "run"
    asked: dict[str, int] = {}

    prepare_alternatives(
        store, repo=REPO, item_number=number, work_dir=work, source=tmp_path, now=NOW
    )
    asked["prepare"] = len(jev.requests)
    agent = CliRunner().invoke(
        roadmap_app,
        ["alternatives", "--repo", REPO, "--job-item", str(number), "--confirm"]
        + ["--phase", "agent", "--work", str(work)],
    )
    asked["agent"] = len(jev.requests) - sum(asked.values())
    (check,) = publish_alternatives(store, repo=REPO, work_dir=work).checks
    asked["publish"] = len(jev.requests) - sum(asked.values())

    assert (agent.exit_code, check.references_found) == (0, 1)
    assert asked == {"prepare": 0, "agent": 1, "publish": 0}
    assert {phase for phase, count in asked.items() if count} == _template_containers_with(
        "DEVOPS_CLI_AI_API_KEY"
    )
    lines = [json.loads(line) for line in agent.stderr.splitlines() if line.startswith("{")]
    (record,) = [
        found
        for line in lines
        if isinstance(found := parse_record(line["message"]), DecisionRecord)
    ]
    assert (record.point, record.subject, record.resolver, record.answers) == (
        "alternatives.adr_conflict_asked",
        f"#{number}",
        "model",
        {"asks_rejected_option": 0.02},
    )
    item = store.item(number)
    assert item is not None
    assert "9007" in (
        decode_job_record(item.job_record).get(AlternativesRecordKey.ADR_CONFLICT) or ""
    )


def test_a_check_in_one_process_asks_about_a_confirmed_conflict_once(
    conflict_item: tuple[InMemoryRoadmapStore, int], tmp_path: Path, jev: JevFake
) -> None:
    """A check with no phases has the key in its process, and it asks one question about the
    conflict that it records."""
    store, _ = conflict_item

    plan = plan_alternatives(store, repo=REPO, source=tmp_path, investigator=_script(), now=NOW)

    assert [check.adr_conflict is not None for check in plan.checks] == [True]
    (request,) = jev.requests
    assert request["state"] == {
        "adr": "Keep queue state in Valkey",
        "rejected_option": "Polling loop in memory",
        "adr_options": request["state"]["adr_options"],
        "item_quote": "Add a polling loop in memory",
        "item_title": "feat(roadmap): add state loop",
    }


def test_an_unconfirmed_conflict_is_not_asked(
    conflict_item: tuple[InMemoryRoadmapStore, int], tmp_path: Path, jev: JevFake
) -> None:
    """A quote that is not in the item gives no conflict, so the point has no question."""
    store, number = conflict_item
    store.write_issue_body(number, "Keep state across ticks.")

    plan = plan_alternatives(store, repo=REPO, source=tmp_path, investigator=_script(), now=NOW)

    assert ([check.adr_conflict for check in plan.checks], jev.requests) == ([None], [])
