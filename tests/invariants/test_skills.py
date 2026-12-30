"""The committed skills that call the project commands (#3204): each agent root holds them, and the
roots hold the same text. An agent reads only the skills of its own root, so a skill in one root
reaches one agent."""

from __future__ import annotations

import re
import warnings
from pathlib import Path

import pytest
from pydantic_ai.workspaces import LocalWorkspaceBackend
from pydantic_ai_harness.skills import Skills

from devops_cli.config.constants import CONST_WORKSPACE_SKILLS
from devops_cli.roadmap.signal_link import parse_study_links
from tests.support.paths import REPO_ROOT

SKILL_ROOTS = (".claude/skills", ".agents/skills", ".kilocode/skills")
PROJECT_SKILLS = (
    "new-scaffold/SKILL.md",
    "devops-openspec-new/SKILL.md",
    "devops-pr-ci/SKILL.md",
    "devops-review/SKILL.md",
    "devops-pr-review/SKILL.md",
    "ask-jev/SKILL.md",
    "devops-roadmap/SKILL.md",
    "project-brain/SKILL.md",
)


@pytest.mark.parametrize("skill", PROJECT_SKILLS)
def test_every_project_skill_holds_the_same_text_in_each_root(skill: str) -> None:
    """Each project skill exists in all three agent roots with one text, so no agent reads an
    older copy."""
    texts = {(REPO_ROOT / root / skill).read_text(encoding="utf-8") for root in SKILL_ROOTS}

    assert len(texts) == 1


def test_each_claude_skill_is_for_each_workspace_or_only_for_this_repository() -> None:
    """A new skill joins `CONST_WORKSPACE_SKILLS`, whose links a repos workspace gets, or it is named
    here as a skill that writes only files of this repository (#11373)."""
    skills = {path.parent.name for path in (REPO_ROOT / ".claude/skills").glob("*/SKILL.md")}

    assert skills == {*CONST_WORKSPACE_SKILLS, "new-scaffold"}


async def _skipped(folder: Path, root: str) -> list[str]:
    """One message for each `SKILL.md` of `root` that the skill loader of a Job agent leaves out
    (`src/devops_cli/roadmap/phases/agent.py`). The loader parses the frontmatter with PyYAML. A
    Python warning of the load is an error."""
    skills = Skills[None](root, missing_directories="skip")
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        catalog = await skills.load(LocalWorkspaceBackend(folder))
    return [entry.message for entry in catalog.skipped]


@pytest.mark.parametrize("root", SKILL_ROOTS)
async def test_the_skill_loader_skips_no_skill_of_a_root(root: str) -> None:
    """The loader reads each `SKILL.md` of each agent root. An agent gets no skill whose
    frontmatter does not parse (#8187)."""
    assert await _skipped(REPO_ROOT, root) == []


async def test_the_skill_loader_names_a_skill_whose_frontmatter_does_not_parse(
    tmp_path: Path,
) -> None:
    """A value with a colon and a space and no quotes is a second mapping. The loader names the
    file, so the check of the roots fails for it (#8187)."""
    skill = tmp_path / "skills" / "demo" / "SKILL.md"
    skill.parent.mkdir(parents=True)
    skill.write_text("---\nname: demo\ndescription: one: two\n---\n\n# Demo\n", encoding="utf-8")

    skipped = await _skipped(tmp_path, "skills")

    assert len(skipped) == 1
    assert str(skill) in skipped[0]


def test_the_study_line_of_the_devops_roadmap_skill_parses() -> None:
    """The skill gives an agent the form of the study line. The parser of `signal_link.py` reads
    that form, so no study line of an agent is lost (#5222)."""
    skill = REPO_ROOT / ".agents/skills/devops-roadmap/SKILL.md"
    comments = re.findall(r"`(<!-- .*? -->)`", skill.read_text(encoding="utf-8"))
    filled = "\n\n".join(comments).replace("YYYY-MM-DD", "2026-11-12")

    assert len(parse_study_links(filled)) == 1
