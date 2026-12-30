"""Tests for the registered `intake.proposal` decision point (#5275)."""

from __future__ import annotations

import json
import logging
from datetime import UTC, datetime
from typing import TYPE_CHECKING, Any

import pytest

from devops_cli.roadmap.decision_point import (
    DecisionRecord,
    OutcomeRecord,
    join,
    parse_record,
    record_outcome,
)
from devops_cli.roadmap.decision_table import POINT_CUTS
from devops_cli.roadmap.intake.intake_jev import JevField
from devops_cli.roadmap.intake.intake_jev_shadow import ShadowIntakeModel
from devops_cli.roadmap.intake.intake_model import GatewayIntakeModel, build_intake_model
from tests.support.roadmap_intake import FakeModel, Roadmap

if TYPE_CHECKING:
    from collections.abc import Callable

    from tests.support.fakes.jev import JevFake
    from tests.support.fakes.otlp import FakeCollector

COUNTER = "devops_cli_decision_point_total"
AT = datetime(2026, 12, 5, 12, 0, tzinfo=UTC)


def test_cuts_table_names_the_file_that_holds_the_prior_cuts() -> None:
    """`POINT_CUTS` maps `intake.proposal` to `intake_proposal_cuts.json`."""
    cuts_path = POINT_CUTS["intake.proposal"]
    assert cuts_path.is_file()
    data = json.loads(cuts_path.read_text(encoding="utf-8"))
    assert data["step"] == "intake.proposal"


def test_shadow_mode_writes_decision_record_emits_shared_counter_and_joins_outcome(
    roadmap: Roadmap,
    jev: JevFake,
    otlp: FakeCollector,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Shadow mode writes an ADR 0044 DecisionRecord, increments `decision_point_total`, and joins."""
    roadmap.issue("Cache embeddings")
    triage = FakeModel(topics=("embeddings",))
    shadow = ShadowIntakeModel(triage, jev.model, now=lambda: AT)

    with caplog.at_level(logging.INFO):
        roadmap.run(shadow)

    records = [
        rec
        for r in caplog.records
        if isinstance((rec := parse_record(r.getMessage())), DecisionRecord)
        and rec.point == "intake.proposal"
    ]
    assert len(records) == 1
    decision = records[0]
    outcome: OutcomeRecord = record_outcome(decision, must_run=False, weight=1, result="placed")
    joined = join([decision], [outcome])
    assert len(joined.fit_cases()) == 1

    points = [attrs for attrs, _ in otlp.points(COUNTER) if attrs.get("point") == "intake.proposal"]
    assert len(points) == 1


def test_off_mode_uses_triage_only_and_priority_field_stays_readable(
    roadmap: Roadmap, jev: JevFake, config: Callable[..., Any], keyring_store: Any
) -> None:
    """Mode `off` sends no Jev request; `JevField.PRIORITY` stays defined for shadow reports."""
    config(roadmap={"decisions": {"intake.proposal": "off"}})
    model = build_intake_model()
    assert isinstance(model, GatewayIntakeModel)
    assert JevField.PRIORITY.value == "priority"

    roadmap.issue("Check off mode")
    triage = FakeModel(topics=("off",))
    roadmap.run(triage)
    assert jev.requests == []
    assert len(triage.requests) == 1
