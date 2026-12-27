"""The time limits and the switches of the brain read are settings `roadmap.brain.*` (#9692).

Each tier of a brain read stops at its own limit inside the budget of the server (decision 5 and
decision 6 of #9643). The dense arm, the collapse of near-duplicates and the grouping by file stay
off until the eval arm measures them.
"""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from devops_cli.config.settings import RoadmapBrainConfig


def test_the_limits_and_the_switches_have_their_defaults() -> None:
    """The tier limit is 2 s, the embedding limit 3 s, the budget of the server 8 s, and each switch is off."""
    config = RoadmapBrainConfig()

    assert config.tier_timeout_seconds == 2.0
    assert config.embed_timeout_seconds == 3.0
    assert config.server_budget_seconds == 8.0
    assert config.dense is False
    assert config.collapse_duplicates is False
    assert config.group_by_file is False


def test_the_decisions_tier_takes_three_passages_and_at_most_the_ten_that_a_search_shows() -> None:
    assert RoadmapBrainConfig().decision_k == 3
    assert RoadmapBrainConfig(decision_k=10).decision_k == 10
    for refused in (0, 11):
        with pytest.raises(ValidationError, match="decision_k"):
            RoadmapBrainConfig(decision_k=refused)


@pytest.mark.parametrize("name", ["tier_timeout_seconds", "embed_timeout_seconds"])
def test_a_tier_limit_equal_to_the_budget_is_refused(name: str) -> None:
    """A tier limit that is not below the budget of the server is refused."""
    with pytest.raises(ValidationError, match="server_budget_seconds"):
        RoadmapBrainConfig(**{name: 8.0, "server_budget_seconds": 8.0})


@pytest.mark.parametrize("name", ["tier_timeout_seconds", "embed_timeout_seconds"])
def test_a_tier_limit_above_the_budget_is_refused(name: str) -> None:
    with pytest.raises(ValidationError, match="server_budget_seconds"):
        RoadmapBrainConfig(**{name: 9.0})


def test_a_budget_below_a_tier_limit_is_refused() -> None:
    """The check runs on the budget too, so lowering the budget alone cannot break the rule."""
    with pytest.raises(ValidationError, match="server_budget_seconds"):
        RoadmapBrainConfig(server_budget_seconds=3.0)


@pytest.mark.parametrize(
    "name", ["tier_timeout_seconds", "embed_timeout_seconds", "server_budget_seconds"]
)
def test_a_limit_of_zero_is_refused(name: str) -> None:
    with pytest.raises(ValidationError, match="greater than 0"):
        RoadmapBrainConfig(**{name: 0})


def test_lower_limits_inside_the_budget_load() -> None:
    config = RoadmapBrainConfig(
        tier_timeout_seconds=1.0, embed_timeout_seconds=1.5, server_budget_seconds=4.0
    )

    assert (config.tier_timeout_seconds, config.embed_timeout_seconds) == (1.0, 1.5)
    assert config.server_budget_seconds == 4.0


@pytest.mark.parametrize("name", ["dense", "collapse_duplicates", "group_by_file"])
def test_each_switch_turns_on(name: str) -> None:
    assert getattr(RoadmapBrainConfig(**{name: True}), name) is True
