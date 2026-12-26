"""The setting `roadmap.<job>.branch_runs` (#5533, #11390, ADR 0049, AW-J5)."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from devops_cli.config.settings import (
    RoadmapImplementConfig,
    RoadmapRefineConfig,
    RoadmapStageConfig,
    load_settings,
)


def test_each_job_has_one_run_by_default_and_refine_takes_up_to_four() -> None:
    roadmap = load_settings().roadmap
    values = [job.branch_runs for job in (roadmap.stage, roadmap.implement, roadmap.refine)]
    assert values == [1, 1, 1]

    assert RoadmapRefineConfig(branch_runs=4).branch_runs == 4
    for value in (0, 5):
        with pytest.raises(ValidationError, match="branch_runs"):
            RoadmapRefineConfig(branch_runs=value)


@pytest.mark.parametrize("job", [RoadmapStageConfig, RoadmapImplementConfig])
def test_a_job_that_reads_no_branch_runs_refuses_more_than_one_and_says_why(
    job: type[RoadmapStageConfig | RoadmapImplementConfig],
) -> None:
    """A value with no effect would look like a trial that found no gain (#11390)."""
    assert job(branch_runs=1).branch_runs == 1
    for value in (0, 2, 4):
        with pytest.raises(ValidationError, match="branch_runs"):
            job(branch_runs=value)
    with pytest.raises(ValidationError, match="no row of this job reads it"):
        job(branch_runs=2)
