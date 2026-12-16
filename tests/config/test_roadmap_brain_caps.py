"""The caps of the brain writes are hard settings `roadmap.brain.*` (#9691, ADR 0048).

Each cap and each size of an entry has the default of the budget in decision 4 of #9643. A setting
lowers a cap and never raises it: the ceiling of each one is its default, as the one of
`roadmap.brain.daily_cap_usd` is.
"""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from devops_cli.config.settings import RoadmapBrainConfig

KIB = 1024
MIB = 1024 * KIB

# The default of each cap and each size: the budget of the design.
CAPS: dict[str, int] = {
    "entry_max_bytes": 16 * KIB,
    "variant_max_bytes": 4 * KIB,
    "ws_per_day": 300,
    "job_per_day": 10,
    "job_per_run": 1,
    "pending_ws_max": 1_000,
    "pending_job_max": 100,
    "pending_curator_max": 100,
    "entries_owner_max": 2_000,
    "entries_repo_max": 1_000,
    "entries_bytes_max": 11 * MIB,
    "entries_owner_bytes_max": 4 * MIB,
    "entries_repo_bytes_max": 2 * MIB,
    "pending_ws_bytes_max": 2 * MIB,
    "pending_ws_scope_bytes_max": MIB,
    "pending_job_bytes_max": MIB,
    "pending_job_scope_bytes_max": 256 * KIB,
    "pending_curator_bytes_max": 512 * KIB,
    "deny_bytes_max": 512 * KIB,
    "jobdigest_bytes_max": 448 * KIB,
    "total_bytes_max": 16 * MIB,
}


def test_each_cap_has_the_default_of_its_budget() -> None:
    """The settings hold 21 caps, and each default is the budget of the design."""
    config = RoadmapBrainConfig()

    assert len(CAPS) == 21
    assert {name: getattr(config, name) for name in CAPS} == CAPS


@pytest.mark.parametrize("name", sorted(CAPS))
def test_a_cap_above_its_default_is_refused(name: str) -> None:
    """The ceiling of a hard cap is its default, so a setting never raises it."""
    with pytest.raises(ValidationError, match="less than or equal to"):
        RoadmapBrainConfig(**{name: CAPS[name] + 1})


@pytest.mark.parametrize("name", sorted(CAPS))
def test_a_lower_cap_loads_and_a_cap_below_one_is_refused(name: str) -> None:
    """A setting lowers a cap, and no cap takes 0."""
    assert getattr(RoadmapBrainConfig(**{name: 1}), name) == 1
    with pytest.raises(ValidationError, match="greater than or equal to 1"):
        RoadmapBrainConfig(**{name: 0})


def test_a_cap_has_its_environment_variable(monkeypatch: pytest.MonkeyPatch) -> None:
    """The variable of a cap is `DEVOPS_CLI_ROADMAP_BRAIN_` and its name in upper case."""
    from devops_cli.config.settings import load_settings

    monkeypatch.setenv("DEVOPS_CLI_ROADMAP_BRAIN_TOTAL_BYTES_MAX", str(MIB))

    assert load_settings().roadmap.brain.total_bytes_max == MIB
