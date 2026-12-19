"""The loader of `soft_cap_defaults.json` and the decision points of the 3 soft caps (#9116)."""

from __future__ import annotations

import json
import logging
from typing import TYPE_CHECKING, Any

import pytest

from devops_cli.config.constants import CONST_ROADMAP_DECISION_POINT_MAX_SERIES
from devops_cli.config.defaults import DEFAULT_ROADMAP_FIX_CHECKS_SOFT_CAP_ROUNDS
from devops_cli.config.settings import Settings
from devops_cli.roadmap.decision_point import (
    DecisionRecord,
    Mode,
    OutcomeRecord,
    chain_of,
    parse_record,
)
from devops_cli.roadmap.decision_registry import REGISTRY
from devops_cli.roadmap.decision_step import Band
from devops_cli.roadmap.soft_cap_defaults import (
    SOFT_CAP_DEFAULTS_FILE,
    load_soft_cap_defaults,
    soft_cap_signals,
    soft_cap_value,
)
from devops_cli.roadmap.soft_cap_points import (
    CONFLICT_ROUNDS_POINT,
    POINTS,
    REFINE_TRIES_POINT,
    REPAIR_ROUNDS_POINT,
    SoftCapCase,
    extension,
    pending,
    remember,
    settle,
)

if TYPE_CHECKING:
    from pathlib import Path

_POINT_NAMES = ("fix_conflict.soft_cap_rounds", "implement.repair_rounds", "refine.max_tries")


def _file(tmp_path: Path, *, ceiling: float, value: float = 2.0) -> Path:
    entry = {
        "signal": "fix_conflict.soft_cap_rounds",
        "job": "fix_conflict",
        "value": value,
        "default": value,
        "ceiling": ceiling,
    }
    other = {**entry, "signal": "implement.repair_rounds", "job": "implement", "value": 12.0}
    path = tmp_path / "soft_cap_defaults.json"
    path.write_text(
        json.dumps(
            {"signals": {"fix_conflict.soft_cap_rounds": entry, "implement.repair_rounds": other}}
        ),
        encoding="utf-8",
    )
    return path


def _settings(**roadmap: dict[str, Any]) -> Settings:
    return Settings(roadmap=roadmap)


def test_the_file_holds_one_signal_for_each_cap_and_no_other() -> None:
    assert soft_cap_signals() == _POINT_NAMES
    assert "stage.ask_seconds" not in SOFT_CAP_DEFAULTS_FILE.read_text(encoding="utf-8")


def test_with_no_setting_set_each_cap_takes_the_value_of_the_file() -> None:
    settings = _settings()

    assert [
        soft_cap_value("fix_conflict.soft_cap_rounds", 4, settings=settings),
        soft_cap_value("implement.repair_rounds", 5, settings=settings),
        soft_cap_value("refine.max_tries", 5, settings=settings),
    ] == [2, 3, 3]


def test_a_set_setting_pins_the_cap_above_the_file(tmp_path: Path) -> None:
    path = _file(tmp_path, ceiling=4.0)
    settings = _settings(fix_conflict={"soft_cap_rounds": 3})

    assert soft_cap_value("fix_conflict.soft_cap_rounds", 4, settings=settings, path=path) == 3


def test_a_pin_above_the_hard_cap_of_the_code_gives_the_hard_cap(tmp_path: Path) -> None:
    path = _file(tmp_path, ceiling=12.0)
    settings = _settings(fix_checks={"soft_cap_rounds": 12})

    assert soft_cap_value("implement.repair_rounds", 5, settings=settings, path=path) == 5


def test_the_agent_repair_rounds_do_not_pin_the_fix_checks_cap() -> None:
    """The agent rounds of 6 of the Service pin no cap, so the point asks at round 3 (#9492)."""
    settings = _settings(implement={"repair_rounds": 6})

    assert soft_cap_value("implement.repair_rounds", 5, settings=settings) == 3


def test_the_new_setting_pins_the_fix_checks_cap() -> None:
    settings = _settings(fix_checks={"soft_cap_rounds": 4})

    assert soft_cap_value("implement.repair_rounds", 5, settings=settings) == 4


def test_the_file_default_of_the_fix_checks_cap_is_the_setting_default() -> None:
    entry = load_soft_cap_defaults().signals["implement.repair_rounds"]

    assert entry.default == DEFAULT_ROADMAP_FIX_CHECKS_SOFT_CAP_ROUNDS


def test_a_pin_above_the_ceiling_of_the_file_gives_the_ceiling(tmp_path: Path) -> None:
    path = _file(tmp_path, ceiling=4.0)
    settings = _settings(fix_conflict={"soft_cap_rounds": 9})

    assert soft_cap_value("fix_conflict.soft_cap_rounds", 8, settings=settings, path=path) == 4


def test_a_file_value_above_the_hard_cap_of_the_code_gives_the_hard_cap(tmp_path: Path) -> None:
    path = _file(tmp_path, ceiling=12.0)

    assert soft_cap_value("implement.repair_rounds", 5, settings=_settings(), path=path) == 5


def test_a_signal_that_no_setting_pins_is_refused(tmp_path: Path) -> None:
    """The signal is in the file, so only the missing setting refuses it."""
    path = tmp_path / "soft_cap_defaults.json"
    entry = {"signal": "stage.ask_seconds", "job": "stage", "value": 9.0, "default": 9.0}
    path.write_text(
        json.dumps({"signals": {"stage.ask_seconds": {**entry, "ceiling": 20.0}}}),
        encoding="utf-8",
    )

    with pytest.raises(ValueError, match=r"stage\.ask_seconds"):
        soft_cap_value("stage.ask_seconds", 5, settings=_settings(), path=path)


def test_the_registry_holds_the_3_points_within_the_series_bound() -> None:
    assert set(_POINT_NAMES) <= set(REGISTRY.names)
    assert REGISTRY.series_count <= CONST_ROADMAP_DECISION_POINT_MAX_SERIES
    for point in POINTS:
        assert point.supports_rule_mode
        assert set(point.bands) == set(Band)
        assert {label[3] for label in point.series()} >= {Mode.RULE.value}


def test_the_default_of_the_decision_modes_runs_the_3_points_in_rule_mode() -> None:
    settings = _settings()

    for point in POINTS:
        chain = chain_of(point, settings)
        assert chain is not None
        assert chain.mode is Mode.RULE


def test_the_names_of_the_default_modes_are_the_names_of_the_points() -> None:
    soft_cap_modes = {
        name for name in _settings().roadmap.decisions if name != "alternatives.adr_conflict_asked"
    }
    assert soft_cap_modes == {point.name for point in POINTS}


@pytest.mark.parametrize("point", POINTS, ids=lambda point: point.name)
def test_a_falling_count_extends_and_writes_one_decision_line(
    point: Any, caplog: pytest.LogCaptureFixture
) -> None:
    with caplog.at_level(logging.INFO):
        answer = extension(point, SoftCapCase(rounds=3, current=1, previous=2), subject=7)

    (record,) = [
        parse_record(r.getMessage())
        for r in caplog.records
        if r.getMessage().startswith("decision ")
    ]
    assert isinstance(record, DecisionRecord)
    assert (answer.extends, answer.decision_id, record.id, record.point, record.band) == (
        True,
        record.id,
        answer.decision_id,
        point.name,
        Band.CONTINUE,
    )
    assert record.digest == {"rounds": 3, "current": 1, "previous": 2}


@pytest.mark.parametrize("case", [(2, 2), (3, 2), (2, None)], ids=["flat", "rising", "first"])
def test_a_count_that_did_not_fall_stops_with_a_flag(
    case: tuple[int, int | None], caplog: pytest.LogCaptureFixture
) -> None:
    current, previous = case
    with caplog.at_level(logging.INFO):
        answer = extension(
            REPAIR_ROUNDS_POINT,
            SoftCapCase(rounds=3, current=current, previous=previous),
            subject=7,
        )

    (record,) = [
        parse_record(r.getMessage())
        for r in caplog.records
        if r.getMessage().startswith("decision ")
    ]
    assert isinstance(record, DecisionRecord)
    assert (answer.extends, record.band) == (False, Band.FLAG)


def test_a_plan_asks_the_rule_and_writes_no_line(caplog: pytest.LogCaptureFixture) -> None:
    with caplog.at_level(logging.INFO):
        answer = extension(
            CONFLICT_ROUNDS_POINT,
            SoftCapCase(rounds=2, current=1, previous=2),
            subject=7,
            record=False,
        )

    assert (answer.extends, answer.decision_id) == (True, "")
    assert not [r for r in caplog.records if r.getMessage().startswith("decision")]


def test_a_point_that_is_off_keeps_the_rule_of_the_job(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    monkeypatch.setattr(
        "devops_cli.roadmap.soft_cap_points.load_settings",
        lambda: Settings(roadmap={"decisions": {}}),
    )
    with caplog.at_level(logging.INFO):
        answer = extension(
            REFINE_TRIES_POINT, SoftCapCase(rounds=3, current=1, previous=2), subject=7
        )

    assert (answer.extends, answer.decision_id) == (True, "")
    assert not [r for r in caplog.records if r.getMessage().startswith("decision")]


def test_settle_writes_one_outcome_line_for_each_id_with_the_result(
    caplog: pytest.LogCaptureFixture,
) -> None:
    held = remember(remember(None, "a"), "b")
    with caplog.at_level(logging.INFO):
        count = settle(REPAIR_ROUNDS_POINT, held, success=False)

    records = [parse_record(r.getMessage()) for r in caplog.records]
    outcomes = [r for r in records if isinstance(r, OutcomeRecord)]
    assert (count, pending(held)) == (2, ("a", "b"))
    assert [(o.id, o.point, o.result, o.must_run) for o in outcomes] == [
        ("a", "implement.repair_rounds", "failure", False),
        ("b", "implement.repair_rounds", "failure", False),
    ]
