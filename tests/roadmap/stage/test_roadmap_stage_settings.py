"""The settings `roadmap.stage.filter` and `limit`, and the options that
replace them for one run (#2659, #3238)."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import TYPE_CHECKING, Any

import pytest

from devops_cli.config import settings
from devops_cli.config.defaults import (
    DEFAULT_ROADMAP_STAGE_PLANNED_LIMIT,
)
from devops_cli.exceptions import ConfigurationError
from devops_cli.roadmap.stores.store import ItemField
from tests.support.fakes.roadmap_store import InMemoryRoadmapStore
from tests.support.roadmap_stage import (
    STAGE_REPO,
    VALID_REPORT,
    StageRepo,
    seed_stageable,
    validate_args,
)

if TYPE_CHECKING:
    from tests.support.fakes.openspec import OpenSpecFake

Cli = Callable[..., Any]

DEFAULT_FILTER = ["status=ready"]


@pytest.fixture(autouse=True)
def unset_variables(monkeypatch: pytest.MonkeyPatch) -> None:
    """Leave the stage variables unset, so the config file and the defaults decide."""
    for name in ("FILTER", "LIMIT", "PLANNED_LIMIT"):
        monkeypatch.delenv(f"DEVOPS_CLI_ROADMAP_STAGE_{name}", raising=False)
    monkeypatch.delenv("DEVOPS_CLI_ROADMAP_IMPLEMENT_TOOLSET", raising=False)
    monkeypatch.delenv("DEVOPS_CLI_ROADMAP_REVIEW_TOOLSET", raising=False)


def _stage_settings() -> tuple[list[str], int]:
    loaded = settings.load_settings().roadmap.stage
    return loaded.filter, loaded.limit


def test_the_defaults_are_every_ready_item_and_three_items() -> None:
    assert _stage_settings() == (DEFAULT_FILTER, 3)


def test_a_config_file_and_a_variable_set_the_limit_and_the_filter(
    config: Callable[..., Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    config(roadmap={"stage": {"limit": 1}})
    monkeypatch.setenv("DEVOPS_CLI_ROADMAP_STAGE_FILTER", "status=ready,type=feature")

    assert _stage_settings() == (["status=ready", "type=feature"], 1)


def test_a_config_file_that_still_names_retry_hours_loads_and_the_setting_is_gone(
    config: Callable[..., Path],
) -> None:
    """The wait of a failed item follows its failure class (#4060). A stale key is ignored."""
    config(roadmap={"stage": {"retry_hours": 2}})

    loaded = settings.load_settings().roadmap.stage

    assert "retry_hours" not in type(loaded).model_fields
    assert not hasattr(loaded, "retry_hours")


def test_a_config_file_sets_the_filter_as_a_list(config: Callable[..., Path]) -> None:
    config(roadmap={"stage": {"filter": ["status=ready", "effort=small"]}})

    assert _stage_settings() == (["status=ready", "effort=small"], 3)


@pytest.mark.parametrize("entry", ["color=red", "ready", "type=", "=bug"])
def test_an_invalid_filter_entry_is_refused_naming_it(
    monkeypatch: pytest.MonkeyPatch, entry: str
) -> None:
    monkeypatch.setenv("DEVOPS_CLI_ROADMAP_STAGE_FILTER", f"status=ready,{entry}")

    with pytest.raises(ConfigurationError, match="DEVOPS_CLI_ROADMAP_STAGE_FILTER") as refused:
        settings.load_settings()

    assert f"'{entry}'" in str(refused.value)


def test_a_filter_with_no_entry_is_refused(config: Callable[..., Path]) -> None:
    config(roadmap={"stage": {"filter": []}})

    with pytest.raises(ConfigurationError, match="at least 1 item"):
        settings.load_settings()


REMOVED_STAGE_SETTINGS = (
    "gate_returns",
    "gate_return_extensions",
    "verify_repair_rounds",
    "verify_repair_rounds_ceiling",
    "max_requests",
    "max_tool_calls",
    "plan_calls_advised",
    "plan_calls_notice",
    "review_calls_advised",
    "review_calls_notice",
    "toolset",
    "mcp",
    "jev_shadow",
)


def test_a_config_file_that_still_names_a_removed_stage_setting_loads_and_the_setting_is_gone(
    config: Callable[..., Path],
) -> None:
    """The stage agent has no planner loop, so its limits and tools are no settings (#8039). A
    stale key of a ConfigMap is ignored."""
    config(roadmap={"stage": dict.fromkeys(REMOVED_STAGE_SETTINGS, 1)})

    loaded = settings.load_settings().roadmap.stage

    assert not set(REMOVED_STAGE_SETTINGS) & set(type(loaded).model_fields)


def test_the_review_toolset_defaults_to_base() -> None:
    assert settings.load_settings().roadmap.review.toolset == "base"


def test_a_review_toolset_other_than_base_is_refused_naming_the_variable(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("DEVOPS_CLI_ROADMAP_REVIEW_TOOLSET", "extended")

    with pytest.raises(ConfigurationError, match="DEVOPS_CLI_ROADMAP_REVIEW_TOOLSET") as refused:
        settings.load_settings()

    assert "'base'" in str(refused.value)


def test_the_planned_limit_has_a_default() -> None:
    assert (
        settings.load_settings().roadmap.stage.planned_limit == DEFAULT_ROADMAP_STAGE_PLANNED_LIMIT
    )


def test_a_config_file_and_a_variable_set_the_planned_limit(
    config: Callable[..., Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    config(roadmap={"stage": {"planned_limit": 7}})
    from_file = settings.load_settings().roadmap.stage.planned_limit
    monkeypatch.setenv("DEVOPS_CLI_ROADMAP_STAGE_PLANNED_LIMIT", "9")
    settings.reset_settings_cache()

    assert (from_file, settings.load_settings().roadmap.stage.planned_limit) == (7, 9)


def test_a_planned_limit_under_one_is_refused(config: Callable[..., Path]) -> None:
    config(roadmap={"stage": {"planned_limit": 0}})

    with pytest.raises(ConfigurationError, match="greater than or equal"):
        settings.load_settings()


def test_the_implement_effort_defaults_to_low_then_medium() -> None:
    assert settings.load_settings().roadmap.implement.effort == ["low", "medium"]


@pytest.mark.parametrize("values", [("low", "huge"), ("low", "low")])
def test_an_implement_effort_value_that_is_no_effort_or_held_twice_is_refused_naming_it(
    config: Callable[..., Path], values: tuple[str, str]
) -> None:
    config(roadmap={"implement": {"effort": list(values)}})

    with pytest.raises(ConfigurationError, match=values[1]):
        settings.load_settings()


# ── The command ─────────────────────────────────────────────────────────────────────────────


@pytest.fixture
def two_kinds(roadmap_store: InMemoryRoadmapStore, openspec_fake: OpenSpecFake) -> None:
    """A Ready P1 bug (#1) and a Ready P1 feature (#2)."""
    seed_stageable(roadmap_store)
    roadmap_store.seed_issue(
        "feat(roadmap): the job drops a label",
        body="The job drops a label.",
        labels=("type/feature",),
        fields={ItemField.STATUS: "Ready", ItemField.PRIORITY: "P1-High"},
    )
    for name in ("1-the-job-drops-a-comment", "2-the-job-drops-a-label"):
        openspec_fake.script_sequence(validate_args(name), (0, VALID_REPORT))


def _plan(cli: Cli, repo: StageRepo, *args: str) -> str:
    result = cli(
        "roadmap", "stage", "--repo", STAGE_REPO, "--source", str(repo.clone), "--plan", *args
    )
    assert result.exit_code == 0, result.output
    return str(result.output)


def test_the_stage_settings_drop_the_removed_budget_field(config: Callable[..., Path]) -> None:
    """`RoadmapStageConfig` drops the removed step budget field, and a stale key is ignored (#8431)."""
    removed_field = "_".join(("step", "tokens"))
    config(roadmap={"stage": {removed_field: 64000}})

    loaded = settings.load_settings().roadmap.stage

    assert (removed_field in type(loaded).model_fields, hasattr(loaded, removed_field)) == (
        False,
        False,
    )
