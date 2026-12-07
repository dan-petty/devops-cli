"""Invariant: the branch form of the code is the form that the `branch-name` pre-commit hook and
release-please hold (#2337).

`devops repos worktrees add` builds a branch name and reads the issue out of one. The hook refuses
a commit on a branch that breaks the form, except `ci/repository-template`, and
`release-please-config.json` lists the types. When
the three disagree, `add` makes a branch that the hook then refuses.
"""

from __future__ import annotations

import re

import pytest
import yaml

from devops_cli.git.branch_form import parse_branch, slug_from_title
from tests.support.paths import REPO_ROOT


def test_a_branch_gives_its_type_issue_and_slug() -> None:
    parts = parse_branch("feat/2657-staged-takeover")

    assert parts is not None
    assert (parts.type, parts.issue, parts.slug) == ("feat", 2657, "staged-takeover")


@pytest.mark.parametrize("branch", [None, "main", "feat/2657", "wip/2657-x", "feat/2657-Bad"])
def test_a_branch_that_breaks_the_form_has_no_parts(branch: str | None) -> None:
    assert parse_branch(branch) is None


def test_slug_from_title_derives_valid_slug() -> None:
    assert (
        slug_from_title("feat(openspec): scaffold the change folder")
        == "scaffold-the-change-folder"
    )
    assert slug_from_title("fix: bug description") == "bug-description"
    assert slug_from_title("chore(deps): update uv and python") == "update-uv-and-python"


def test_slug_from_title_fails_on_empty_or_non_ascii_summary() -> None:
    with pytest.raises(ValueError, match="Cannot derive a valid slug"):
        slug_from_title("feat:")
    with pytest.raises(ValueError, match="Cannot derive a valid slug"):
        slug_from_title("::: ???")


def test_branch_name_hook_refuses_copilot_and_accepts_project_forms() -> None:
    """The `branch-name` pre-commit hook refuses Copilot branches and accepts `<type>/<issue>-<slug>`
    and `ci/repository-template` (#8453)."""
    config = yaml.safe_load((REPO_ROOT / ".pre-commit-config.yaml").read_text(encoding="utf-8"))
    hooks = [hook for repo in config["repos"] for hook in repo["hooks"]]
    branch_hook = next(hook for hook in hooks if hook.get("alias") == "branch-name")
    pattern = re.compile(branch_hook["args"][1])
    copilot_branch = "copilot" + "/fix-login"
    assert pattern.match(copilot_branch) is not None
    assert pattern.match("fix/123-login") is None
    assert pattern.match("ci/repository-template") is None
