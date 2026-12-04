"""The rules of the repository that the refine judge reads (#3097): `AGENTS.md` under its heading,
cut to the file cap, and the generic rules of the kit for a checkout that has none."""

from __future__ import annotations

from pathlib import Path

from devops_cli.ai.context_budget import count_tokens
from devops_cli.config.constants import CONST_ROADMAP_IMPLEMENT_FILE_MAX_TOKENS
from devops_cli.roadmap.step_rules import (
    GENERIC_RULES_HEADING,
    RULES_HEADING,
    generic_rules,
    rules_section,
)
from tests.support.paths import REPO_ROOT

TRUNCATED = "[truncated due to context budget]"


def test_a_section_holds_its_text_verbatim_under_its_heading() -> None:
    assert rules_section(RULES_HEADING, "Be brief.") == f"# {RULES_HEADING}\n\nBe brief."


def test_an_agents_md_over_the_cap_is_cut_to_the_cap() -> None:
    section = rules_section(RULES_HEADING, "Rule. " * 40_000)

    assert (
        count_tokens(section)
        <= CONST_ROADMAP_IMPLEMENT_FILE_MAX_TOKENS + count_tokens(RULES_HEADING) + 8,
        TRUNCATED in section,
    ) == (True, True)


def test_the_agents_md_of_this_repository_is_not_cut() -> None:
    text = (REPO_ROOT / "AGENTS.md").read_text(encoding="utf-8")

    assert TRUNCATED not in rules_section(RULES_HEADING, text)


def test_a_checkout_with_no_manifest_gets_generic_rules_that_name_no_python(
    tmp_path: Path,
) -> None:
    rules = generic_rules(tmp_path)

    assert rules != ""
    assert [line for line in rules.splitlines() if "Python" in line] == []
    assert GENERIC_RULES_HEADING.startswith("Generic rules")
