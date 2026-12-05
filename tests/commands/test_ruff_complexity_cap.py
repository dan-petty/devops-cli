"""The Ruff caps of complexity and nesting stay where the hook of `ruff check` reads them
(#586, #1876, #8041).

`.pre-commit-config.yaml` runs `ruff check --config pyproject.toml`, so `pyproject.toml` is the
only Ruff configuration and a nested `ruff.toml` cannot outrank the caps. The checks that read
the resolved settings of Ruff ran in the `lint` row of the old CI command; Ruff and pre-commit give
the same guarantee with the two assertions below.
"""

from __future__ import annotations

import tomllib

import yaml

from devops_cli.config.constants import CONST_PYPROJECT_FILENAME
from devops_cli.config.defaults import DEFAULT_MAX_COMPLEXITY
from tests.support.paths import REPO_ROOT

MAX_NESTED_BLOCKS = 4


def test_pyproject_holds_the_complexity_and_nesting_caps() -> None:
    """The caps are at least as strict as before, and the rules that apply them are selected."""
    ruff = tomllib.loads((REPO_ROOT / CONST_PYPROJECT_FILENAME).read_text(encoding="utf-8"))[
        "tool"
    ]["ruff"]["lint"]

    assert (ruff["mccabe"]["max-complexity"], ruff["pylint"]["max-nested-blocks"]) == (
        DEFAULT_MAX_COMPLEXITY,
        MAX_NESTED_BLOCKS,
    )
    assert {"C901", "PLR1702"} <= set(ruff["select"]) | set(ruff.get("extend-select", ()))


def test_the_ruff_hook_reads_only_pyproject() -> None:
    """The hook pins the configuration file, so no nested file lifts a cap."""
    config = yaml.safe_load((REPO_ROOT / ".pre-commit-config.yaml").read_text(encoding="utf-8"))
    hooks = {hook["id"]: hook for repo in config["repos"] for hook in repo["hooks"]}

    assert "--config pyproject.toml" in hooks["ruff-check"]["entry"]
