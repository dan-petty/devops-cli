"""The processes in which a roadmap step that runs an agent may act (#2667, #6601)."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import pytest

from devops_cli.exceptions import RoadmapImplementError
from devops_cli.roadmap.phases import guard
from tests.support.roadmap_stage import STAGE_REPO


@pytest.mark.parametrize(
    ("in_runner", "app", "token_repository", "named"),
    [
        (False, True, STAGE_REPO, "roadmap.implement.in_runner"),
        (True, False, STAGE_REPO, "GitHub App"),
        (True, True, "example/other", "example/other"),
        (True, True, None, "unset"),
    ],
    ids=["no-runner", "not-the-app", "token-of-another-repository", "token-of-no-repository"],
)
def test_a_step_runs_only_in_a_runner_job_with_a_token_for_its_one_repository(
    config: Callable[..., Path],
    monkeypatch: pytest.MonkeyPatch,
    in_runner: bool,
    app: bool,
    token_repository: str | None,
    named: str,
) -> None:
    """Without the key of the App the token is the login of a person, which no setting can scope.
    A token for no one repository covers each repository of the App."""
    config(
        roadmap={"implement": {"in_runner": in_runner}},
        service={"github_app": {"token_repository": token_repository}},
    )
    monkeypatch.setattr(guard, "acts_as_github_app", lambda: app)

    with pytest.raises(RoadmapImplementError, match=named):
        guard.require_runner(STAGE_REPO)
