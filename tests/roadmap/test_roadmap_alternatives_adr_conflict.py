"""Tests for ADR conflict detection in alternatives and mode-gated edit waits in refine (#5514)."""

from __future__ import annotations

import json
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from pydantic_ai.messages import ModelMessage, UserPromptPart

from devops_cli.config.defaults import DEFAULT_FIRECRAWL_SEARCH_URL
from devops_cli.config.settings import load_settings
from devops_cli.roadmap.alternatives import (
    AlternativesReply,
    Verdict,
    plan_alternatives,
)
from devops_cli.roadmap.refine.refine import NextStep
from devops_cli.roadmap.stage.stage_verify import Verification
from devops_cli.roadmap.stores.store import (
    AlternativesRecordKey,
    ItemField,
    decode_job_record,
)
from tests.support.fakes.http import WebFake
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


def test_a_confirmed_conflict_is_asked_of_the_shadow_point_and_stays_recorded(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The point `alternatives.adr_conflict_asked` gets the confirmed conflict, and a no answer
    changes no record while it runs in shadow (#10605)."""
    from devops_cli.roadmap import alternatives
    from devops_cli.roadmap.adr import Adr
    from devops_cli.roadmap.decision_step import Band

    asked: list[tuple[Any, Any]] = []

    class _Chain:
        def decide(self, given: Any, *, subject: Any) -> Any:
            asked.append((given, subject))
            return type("Record", (), {"band": Band.FLAG})()

    monkeypatch.setattr(alternatives, "conflict_asked_of", lambda settings: _Chain())
    store = InMemoryRoadmapStore(repo=REPO)
    number = store.seed_issue("Add a polling loop in memory", body="Add a polling loop in memory")
    item = store.item(number) or store.issue(number)
    adr = Adr(
        number=9007,
        title="Keep queue state in Valkey",
        options="- **Valkey queue**: chosen.\n- **Polling loop in memory**: rejected.\n",
    )
    reply = AlternativesReply.model_validate(
        {
            "verdict": "none",
            "reason": "r",
            "adr_conflict": {
                "adr": 9007,
                "option": "Polling loop in memory",
                "quote": "Add a polling loop in memory",
            },
        }
    )

    conflict = alternatives._confirmed_adr_conflict(item, reply, [adr], mode="on")

    assert conflict is not None
    assert conflict.option == "Polling loop in memory"
    ((case, subject),) = asked
    assert (case.option, case.adr_title, subject) == (
        "Polling loop in memory",
        "Keep queue state in Valkey",
        f"#{number}",
    )
