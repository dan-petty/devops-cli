"""The settings of the decision points (ADR 0044): `ai.decision_model` names the decision model, and
`roadmap.decisions` holds the mode of each registered point."""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest
from pydantic import ValidationError

from devops_cli.config.settings import (
    RoadmapStageConfig,
    Settings,
    is_decision_model_name,
    is_jev_model_target,
    load_settings,
)
from devops_cli.exceptions import ConfigurationError
from devops_cli.roadmap.alternatives_reply_fixable import REPLY_FIXABLE
from devops_cli.roadmap.decision_point import chain_of
from devops_cli.roadmap.decision_registry import REGISTRY
from devops_cli.roadmap.references.relevance import REFERENCE_RELEVANCE

if TYPE_CHECKING:
    from collections.abc import Callable
    from pathlib import Path

    from tests.support.fakes.jev import JevFake


def test_no_decision_model_and_the_3_soft_caps_in_rule_mode_are_the_defaults() -> None:
    settings = Settings()

    assert (settings.ai.decision_model, settings.roadmap.decisions) == (
        "",
        {
            "implement.repair_rounds": "rule",
            "fix_conflict.soft_cap_rounds": "rule",
            "refine.max_tries": "rule",
            "alternatives.adr_conflict_asked": "shadow",
        },
    )


@pytest.mark.parametrize(
    "name",
    [
        "typesafe/jev-1.14",
        "typesafe:jev-1.14",
        "system-one:a-decision-model",
        "litellm:typesafe/jev-1.14",
    ],
)
def test_the_decision_model_takes_the_name_of_a_system_one_model(name: str) -> None:
    assert Settings(ai={"decision_model": name}).ai.decision_model == name


def test_the_decision_model_refuses_a_model_that_writes_text(config: Callable[..., Path]) -> None:
    config(ai={"decision_model": "deepseek-v4.1-flash-1214"})

    with pytest.raises(ConfigurationError, match=r"ai\.decision_model") as refused:
        load_settings()

    assert refused.value.key == "ai.decision_model"


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ("typesafe/jev-1.14", True),
        ("jev-1.13", True),
        ("typesafe/jev-router", False),
        ("jev-router", False),
    ],
)
def test_jev_model_target_requires_version_digit(name: str, expected: bool) -> None:
    assert is_jev_model_target(name) is expected


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ("typesafe/jev-1.14", True),
        ("jev-1.13", True),
        ("litellm:typesafe/jev-1.14", True),
        ("typesafe/jev-router", False),
        ("jev-router", False),
        ("openai-chat:jev-router", False),
        ("litellm:typesafe/jev-router", False),
    ],
)
def test_decision_model_name_refuses_jev_router_and_keeps_versioned_targets(
    name: str, expected: bool
) -> None:
    assert is_decision_model_name(name) is expected


def test_the_decision_model_refuses_jev_router_on_load(config: Callable[..., Path]) -> None:
    config(ai={"decision_model": "typesafe/jev-router"})

    with pytest.raises(ConfigurationError, match=r"ai\.decision_model") as refused:
        load_settings()

    assert refused.value.key == "ai.decision_model"


def test_the_variables_set_the_decision_model_and_the_mode_of_a_point(
    monkeypatch: pytest.MonkeyPatch, config: Callable[..., Path]
) -> None:
    monkeypatch.setenv("DEVOPS_CLI_AI_DECISION_MODEL", "typesafe/jev-1.14")
    monkeypatch.setenv("DEVOPS_CLI_ROADMAP_DECISIONS", '{"alternatives.reply_fixable": "shadow"}')
    config()

    settings = load_settings()

    assert (settings.ai.decision_model, settings.roadmap.decisions) == (
        "typesafe/jev-1.14",
        {"alternatives.reply_fixable": "shadow"},
    )


def test_a_mode_mapping_that_is_no_json_object_names_the_setting(
    monkeypatch: pytest.MonkeyPatch, config: Callable[..., Path]
) -> None:
    monkeypatch.setenv("DEVOPS_CLI_ROADMAP_DECISIONS", "shadow")
    config()

    with pytest.raises(ConfigurationError, match="DEVOPS_CLI_ROADMAP_DECISIONS") as refused:
        load_settings()

    assert (refused.value.key, refused.value.error_code) == (
        "roadmap.decisions",
        "CONFIGURATION_ERROR",
    )


def test_a_key_that_names_no_point_stops_the_load_and_names_the_points(
    config: Callable[..., Path],
) -> None:
    config(roadmap={"decisions": {"alternatives.reply_fixabl": "shadow"}})

    with pytest.raises(
        ConfigurationError, match=r"alternatives\.reply_fixabl.*alternatives\.reply_fixable"
    ):
        load_settings()


def test_a_config_that_still_holds_the_old_screen_key_loads_and_the_point_is_off(
    config: Callable[..., Path],
) -> None:
    config(ai={"decision_model": "typesafe/jev-1.14"}, roadmap={"stage": {"jev_screen": "shadow"}})

    settings = load_settings()

    assert "jev_screen" not in RoadmapStageConfig.model_fields
    assert set(settings.roadmap.decisions) == {
        "implement.repair_rounds",
        "fix_conflict.soft_cap_rounds",
        "refine.max_tries",
        "alternatives.adr_conflict_asked",
    }
    assert chain_of(REPLY_FIXABLE, settings) is None


@pytest.mark.parametrize("mode", ["off", "shadow", "rule", "on"])
def test_the_reply_fixable_point_takes_each_mode_because_its_cuts_are_fitted(mode: str) -> None:
    settings = Settings(roadmap={"decisions": {"alternatives.reply_fixable": mode}})

    assert settings.roadmap.decisions == {"alternatives.reply_fixable": mode}


def test_a_mode_that_is_not_off_shadow_rule_or_on_is_refused() -> None:
    with pytest.raises(ValidationError, match="decisions"):
        Settings(roadmap={"decisions": {"alternatives.reply_fixable": "always"}})


def test_the_registry_holds_each_point_with_its_fitted_cuts() -> None:
    fitted = {
        "alternatives.reply_fixable",
        "alternatives.adr_conflict_asked",
        "brain.reference_relevance",
        "docs.prose_claim",
        "premise.verdict",
        "resolve.question_class",
        "intake.proposal",
        "implement.repair_rounds",
        "fix_conflict.soft_cap_rounds",
        "refine.max_tries",
    }
    for name in REGISTRY.names:
        point = REGISTRY.point(name)
        if name in fitted:
            assert point.cuts.is_file()
            assert point.thresholds().step == name
        else:
            assert not point.requires_fit_bar or not point.cuts.is_file()
    assert REGISTRY.names == (
        "alternatives.adr_conflict_asked",
        "alternatives.reply_fixable",
        "brain.reference_relevance",
        "docs.prose_claim",
        "fix_conflict.soft_cap_rounds",
        "implement.repair_rounds",
        "intake.proposal",
        "premise.verdict",
        "refine.max_tries",
        "resolve.question_class",
    )
    assert REGISTRY.series_count == 104


def test_the_reference_relevance_runs_in_shadow_and_its_start_cuts_refuse_the_mode_on(
    config: Callable[..., Path],
) -> None:
    """The point has start cuts with no labelled case (#4672): `shadow` loads, and the fit bar
    refuses `on` until a fit."""
    config(roadmap={"decisions": {"brain.reference_relevance": "shadow"}})

    assert load_settings().roadmap.decisions == {"brain.reference_relevance": "shadow"}

    config(roadmap={"decisions": {"brain.reference_relevance": "on"}})
    with pytest.raises(ConfigurationError, match=r"brain\.reference_relevance"):
        load_settings()


def test_removed_brain_decision_points_are_absent_from_registry_and_package() -> None:
    """#9689: `brain.merge_same_need` and `brain.entry_quality` are gone along with their modules, cuts, defaults, and constants."""
    import importlib
    from pathlib import Path

    from devops_cli.config import constants, defaults
    from devops_cli.roadmap import decision_table

    assert "brain.merge_same_need" not in REGISTRY.names
    assert "brain.entry_quality" not in REGISTRY.names
    assert "brain.merge_same_need" not in decision_table.POINT_CUTS
    assert "brain.entry_quality" not in decision_table.POINT_CUTS
    for module_name in ("devops_cli.roadmap.brain_merge", "devops_cli.roadmap.brain_quality"):
        with pytest.raises(ModuleNotFoundError, match=module_name):
            importlib.import_module(module_name)
    roadmap_dir = Path(decision_table.__file__).parent
    assert not (roadmap_dir / "brain_merge_same_need_cuts.json").exists()
    assert not (roadmap_dir / "brain_entry_quality_cuts.json").exists()
    for name in (
        "DEFAULT_ROADMAP_BRAIN_CONSOLIDATE_MAX_JEV",
        "DEFAULT_ROADMAP_BRAIN_EVALUATE_MAX_JEV",
        "DEFAULT_ROADMAP_BRAIN_CONSOLIDATE_CAP_USD",
        "DEFAULT_ROADMAP_BRAIN_EVALUATE_CAP_USD",
    ):
        assert not hasattr(defaults, name)
    for name in (
        "CONST_ROADMAP_BRAIN_MERGE_DECISION_TIMEOUT_SECONDS",
        "CONST_ROADMAP_BRAIN_EVALUATE_DECISION_TIMEOUT_SECONDS",
    ):
        assert not hasattr(constants, name)


def test_a_point_runs_only_in_shadow_or_on_and_with_a_decision_model(jev: JevFake) -> None:
    def settings(model: str, mode: str | None) -> Settings:
        decisions = {} if mode is None else {"brain.reference_relevance": mode}
        return Settings(ai={"decision_model": model}, roadmap={"decisions": decisions})

    assert chain_of(REFERENCE_RELEVANCE, settings("typesafe/jev-1.14", None)) is None
    assert chain_of(REFERENCE_RELEVANCE, settings("typesafe/jev-1.14", "off")) is None
    assert chain_of(REFERENCE_RELEVANCE, settings("", "shadow"), model=jev.model) is None
    chain = chain_of(REFERENCE_RELEVANCE, settings("typesafe/jev-1.14", "shadow"), model=jev.model)
    assert chain is not None
    assert (chain.point, chain.mode.value) == (REFERENCE_RELEVANCE, "shadow")
    assert jev.requests == []
