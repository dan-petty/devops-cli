"""The `.devops/roadmap.toml` file of a repository: `[review] tag_pattern` (#4730). A table that
devops-cli does not read, such as `[project]`, is left out."""

from __future__ import annotations

import pytest

from devops_cli.exceptions import ConfigurationError
from devops_cli.roadmap.project_profile import review_tag_pattern
from tests.support.roadmap_stage import StageRepo

pytestmark = pytest.mark.live("git")

STEPS_FILE = ".devops/roadmap.toml"


def test_the_review_table_gives_the_tag_pattern_and_the_default_is_v_star(
    stage_repo: StageRepo,
) -> None:
    """`[review] tag_pattern` configures the project review tag glob with default `v*` (#4730)."""
    assert review_tag_pattern(stage_repo.clone) == "v*"

    stage_repo.track({STEPS_FILE: '[project]\ntoolchain = "neutral"\n'})
    assert review_tag_pattern(stage_repo.clone) == "v*"

    stage_repo.track(
        {STEPS_FILE: '[project]\ntoolchain = "devops-cli"\n\n[review]\ntag_pattern = "release-*"\n'}
    )
    assert review_tag_pattern(stage_repo.clone) == "release-*"

    (stage_repo.clone / STEPS_FILE).write_text("[review]\nunknown = 'x'\n", encoding="utf-8")
    with pytest.raises(ConfigurationError, match=r"\.devops/roadmap\.toml"):
        review_tag_pattern(stage_repo.clone)

    (stage_repo.clone / STEPS_FILE).write_text(
        "[review]\ntag_pattern = '--exec'\n", encoding="utf-8"
    )
    with pytest.raises(ConfigurationError, match=r"\.devops/roadmap\.toml"):
        review_tag_pattern(stage_repo.clone)

    (stage_repo.clone / STEPS_FILE).write_text("invalid = [toml\n", encoding="utf-8")
    with pytest.raises(ConfigurationError, match=r"\.devops/roadmap\.toml"):
        review_tag_pattern(stage_repo.clone)
