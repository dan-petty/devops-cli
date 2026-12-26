"""The committed skills that call the project commands (#3204): each agent root holds them, and the
roots hold the same text. An agent reads only the skills of its own root, so a skill in one root
reaches one agent."""

from __future__ import annotations

import warnings
from pathlib import Path

import pytest
from pydantic_ai.workspaces import LocalWorkspaceBackend
from pydantic_ai_harness.skills import Skills

from devops_cli.config.constants import CONST_WORKSPACE_SKILLS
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


def test_project_brain_skill_names_its_triggers_and_source_requirement() -> None:
    """The project-brain skill names its search triggers, add triggers, source requirement and the
    rule to fix the source document rather than the brain entry (#4671)."""
    text = (REPO_ROOT / ".agents/skills/project-brain/SKILL.md").read_text(encoding="utf-8")
    lower = text.lower()

    for phrase in (
        "brain search",
        "brain show",
        "brain add",
        "planning a change",
        "choosing a tool",
        "filing an issue",
        "cross-item insight",
        "tool decision with an adr",
        "checked reference implementation",
        "source",
        "fix the source document, never the brain entry",
    ):
        assert phrase in lower


def test_ask_jev_skill_score_levels_describe_situations() -> None:
    """Each copy of ask-jev/SKILL.md uses situation descriptions rather than degree labels (#5285)."""
    for root in SKILL_ROOTS:
        text = (REPO_ROOT / root / "ask-jev/SKILL.md").read_text(encoding="utf-8")
        assert '--level "Trivial"' not in text
        assert '--level "Normal"' not in text
        assert '--level "Hard"' not in text
        assert '--level "The change touches one module and its tests"' in text


def test_ask_jev_skill_links_decision_models_page() -> None:
    """Each copy of ask-jev/SKILL.md links to the knowledge base decision-model page (#5285)."""
    for root in SKILL_ROOTS:
        skill_path = REPO_ROOT / root / "ask-jev/SKILL.md"
        text = skill_path.read_text(encoding="utf-8")
        assert "decision_models.md" in text
        assert (
            REPO_ROOT / "src/devops_cli/ai/knowledge_base/devops_cli/libraries/decision_models.md"
        ).name in text


def test_devops_roadmap_skill_names_study_line_and_writer_rule() -> None:
    """Each copy of `devops-roadmap/SKILL.md` names `devops-study` and the agent writer rule (#5222)."""
    for root in SKILL_ROOTS:
        text = (REPO_ROOT / root / "devops-roadmap/SKILL.md").read_text(encoding="utf-8")
        lower = text.lower()
        assert "devops-study" in text
        assert "agent that files or changes an issue" in lower
