"""The setting `roadmap.project_review.namespaces` (#6615): the project namespaces whose workloads
the project review can name. An empty list means the namespaces come from the repo labels (#10659). The load refuses a name that is not an RFC 1123
label, so a name cannot change the regular expression of a namespace matcher."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from devops_cli.config.settings import RoadmapProjectReviewConfig


def test_a_list_of_labels_loads_in_its_order() -> None:
    loaded = RoadmapProjectReviewConfig.model_validate({"namespaces": ["llm", "devops"]})

    assert loaded.namespaces == ["llm", "devops"]


def test_an_empty_list_is_the_default_and_loads() -> None:
    assert RoadmapProjectReviewConfig().namespaces == []
    assert RoadmapProjectReviewConfig.model_validate({"namespaces": []}).namespaces == []


@pytest.mark.parametrize(
    "namespaces",
    [
        pytest.param(["devops|.*"], id="regular-expression"),
        pytest.param(["Devops"], id="capital-letter"),
        pytest.param(["-devops"], id="leading-hyphen"),
    ],
)
def test_a_name_that_is_not_a_label_is_refused(namespaces: list[str]) -> None:
    with pytest.raises(ValidationError) as caught:
        RoadmapProjectReviewConfig.model_validate({"namespaces": namespaces})

    assert {error["loc"][0] for error in caught.value.errors()} == {"namespaces"}


def test_incident_trigger_defaults_keep_owner_values_and_allow_overrides() -> None:
    loaded = RoadmapProjectReviewConfig()
    triggers = loaded.incident_triggers

    assert (
        triggers.burn_rate,
        triggers.burn_rate_hours,
        triggers.min_events,
        triggers.budget_used_percent,
        triggers.critical_alert_minutes,
        triggers.revert_on_main,
    ) == (14.4, 1.0, 20, 50.0, 30.0, True)

    custom = RoadmapProjectReviewConfig.model_validate(
        {"incident_triggers": {"burn_rate": 10.0, "critical_alert_minutes": 15.0}}
    )
    assert (
        custom.incident_triggers.burn_rate,
        custom.incident_triggers.critical_alert_minutes,
    ) == (
        10.0,
        15.0,
    )

    with pytest.raises(ValidationError) as invalid:
        RoadmapProjectReviewConfig.model_validate({"incident_triggers": {"min_events": 0}})
    assert any(err["loc"][0] == "incident_triggers" for err in invalid.value.errors())
