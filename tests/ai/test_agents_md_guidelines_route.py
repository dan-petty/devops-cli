"""Generated AGENTS.md routes to shared guidelines index and verifies site URL (#5536)."""

from __future__ import annotations

from typing import TYPE_CHECKING

from devops_cli.ai.instruction_generator import generate_agents_md, parse_project_metadata
from devops_cli.config.constants import (
    CONST_DOCS_SITE_CONFIG_FILE,
    CONST_DOCS_SITE_URL,
    CONST_GUIDELINES_INDEX,
)
from devops_cli.github.pages import verify_pages_configuration
from tests.support.paths import REPO_ROOT

if TYPE_CHECKING:
    from pathlib import Path


def test_generated_agents_md_links_site_guidelines_when_absent(tmp_path: Path) -> None:
    rendered = generate_agents_md(parse_project_metadata(tmp_path))
    expected_url = f"{CONST_DOCS_SITE_URL}docs/guidelines/"
    assert "| apply a shared guideline |" in rendered
    assert f"[{expected_url}]({expected_url})" in rendered


def test_generated_agents_md_links_local_guidelines_and_is_unchanged_by_new_files(
    tmp_path: Path,
) -> None:
    index_file = tmp_path / CONST_GUIDELINES_INDEX
    index_file.parent.mkdir(parents=True)
    index_file.write_text("# Guidelines\n", encoding="utf-8")

    first = generate_agents_md(parse_project_metadata(tmp_path))
    assert (
        f"| apply a shared guideline | [{CONST_GUIDELINES_INDEX}]({CONST_GUIDELINES_INDEX}) |"
        in first
    )

    (tmp_path / "docs" / "guidelines" / "new-rule.md").write_text("# New Rule\n", encoding="utf-8")
    second = generate_agents_md(parse_project_metadata(tmp_path))
    assert first == second
    assert "new-rule" not in second


def test_verify_pages_configuration_checks_site_url_against_constant_when_guidelines_present(
    tmp_path: Path,
) -> None:
    docs_index = tmp_path / CONST_GUIDELINES_INDEX
    docs_index.parent.mkdir(parents=True)
    docs_index.write_text("# Guidelines\n", encoding="utf-8")
    (tmp_path / "docs" / "index.md").write_text("# Overview\n", encoding="utf-8")

    cfg = tmp_path / CONST_DOCS_SITE_CONFIG_FILE
    cfg.write_text(
        '[project]\nsite_name = "demo"\nsite_url = "https://wrong.example.com/"\n'
        'repo_url = "https://github.com/example/demo"\n',
        encoding="utf-8",
    )
    ok_bad, diags_bad = verify_pages_configuration(tmp_path)
    assert ok_bad is False
    assert any("CONST_DOCS_SITE_URL" in line for line in diags_bad)

    cfg.write_text(
        f'[project]\nsite_name = "demo"\nsite_url = "{CONST_DOCS_SITE_URL}"\n'
        'repo_url = "https://github.com/example/demo"\n',
        encoding="utf-8",
    )
    ok_good, _ = verify_pages_configuration(tmp_path)
    assert ok_good is True


def test_scaffolding_knowledge_base_names_shared_guideline_row_and_constant() -> None:
    kb = (
        REPO_ROOT
        / "src"
        / "devops_cli"
        / "ai"
        / "knowledge_base"
        / "devops_cli"
        / "tasks"
        / "agent_instructions_scaffolding.md"
    ).read_text(encoding="utf-8")
    assert "apply a shared guideline" in kb
    assert "CONST_DOCS_SITE_URL" in kb
