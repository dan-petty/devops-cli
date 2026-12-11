"""The settings of `devops roadmap resolve` hold one repository list and name the token file of
the resolve pod (#8884).

`roadmap.resolve.repos` was a second copy of `service.repos` that no code read, so it leaves the
model; a config file that still holds it loads and drops it. `roadmap.resolve.github_token_file`
names the file that the init container of the resolve pod writes.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from devops_cli.config.settings import RoadmapResolveConfig, Settings, load_settings


def test_a_config_that_still_holds_resolve_repos_loads_and_drops_it() -> None:
    settings = Settings(roadmap={"resolve": {"repos": ["acme/one"]}})

    assert "repos" not in RoadmapResolveConfig.model_fields
    assert "repos" not in settings.roadmap.resolve.model_dump()


def test_the_token_file_setting_loads_its_path(config: Callable[..., Path], tmp_path: Path) -> None:
    token_file = tmp_path / "token" / "github-token"
    config(roadmap={"resolve": {"github_token_file": str(token_file)}})

    assert load_settings().roadmap.resolve.github_token_file == token_file


def test_the_token_file_setting_is_unset_by_default() -> None:
    assert RoadmapResolveConfig().github_token_file is None
