"""Contract tests for the `rumdl_links` docs gate check and runner tool entry (#4899, #4605)."""

from __future__ import annotations

from markdown_it import MarkdownIt

from devops_cli.commands.ci import get_check_spec
from devops_cli.config.constants import (
    CONST_DOCS_CLASS_GENERATED,
    CONST_DOCS_CLASS_HAND_WRITTEN,
    CONST_DOCS_CLASS_PROMPT,
    CONST_DOCS_CLASS_TOOL_GENERATED,
    CONST_GATE_MODULE_ROWS,
    CONST_GATE_ROW_SCRIPT,
)
from devops_cli.core.repo import list_repo_files
from devops_cli.docs.inventory import documents_of_class
from devops_cli.roadmap.runner_tools import RUNNER_TOOLS, ToolSource, tool_names
from tests.gate.rumdl_links import in_scope_documents
from tests.support.paths import REPO_ROOT


def test_docs_row_runs_rumdl() -> None:
    """The `docs` row includes `rumdl_links` and selects the four classes plus `openspec/specs/` (#4605)."""
    spec = get_check_spec("docs")
    expected_cmd = ["uv", "run", "python", "-c", CONST_GATE_ROW_SCRIPT.format(module="rumdl_links")]
    specs_root = REPO_ROOT / "openspec" / "specs"
    changes_root = REPO_ROOT / "openspec" / "changes"
    living_specs = {
        path
        for path in list_repo_files(REPO_ROOT)
        if path.suffix == ".md" and path.is_relative_to(specs_root)
    }
    expected_docs = sorted(
        {
            path
            for doc_class in (
                CONST_DOCS_CLASS_HAND_WRITTEN,
                CONST_DOCS_CLASS_PROMPT,
                CONST_DOCS_CLASS_GENERATED,
                CONST_DOCS_CLASS_TOOL_GENERATED,
            )
            for path in documents_of_class(REPO_ROOT, doc_class)
        }
        | living_specs
    )

    scoped = in_scope_documents(REPO_ROOT)
    assert (
        expected_cmd in spec.also_cmds,
        CONST_GATE_MODULE_ROWS.get("rumdl_links") == "docs",
        scoped == expected_docs,
        REPO_ROOT / "CHANGELOG.md" not in scoped,
        not any(path.is_relative_to(changes_root) for path in scoped),
    ) == (True, True, True, True, True)


def test_stage_doc_holds_trimmed_prefix_spans_and_trailing_space_prose() -> None:
    """`docs/roadmap/stage.md` keeps log prefixes trimmed and states the trailing space in prose (#4605)."""
    stage_text = (REPO_ROOT / "docs" / "roadmap" / "stage.md").read_text(encoding="utf-8")
    tokens = MarkdownIt().parse(stage_text)
    matched: list[tuple[str, str]] = []
    for token in tokens:
        children = token.children or []
        for idx, child in enumerate(children):
            if child.type == "code_inline" and child.content.strip() in {
                "decision",
                "decision outcome",
            }:
                next_text = next(
                    (c.content for c in children[idx + 1 :] if c.type == "text"),
                    "",
                )
                matched.append((child.content, next_text))

    assert matched
    assert all(
        content == content.strip() and "ends with a space" in prose for content, prose in matched
    )


def test_docs_name_md038_and_living_spec_scope() -> None:
    """`CONTRIBUTING.md`, `docs/SDLC.md`, and `docs/TESTING.md` name `MD038` and `openspec/specs` (#4605)."""
    for rel_path in ("CONTRIBUTING.md", "docs/SDLC.md", "docs/TESTING.md"):
        content = (REPO_ROOT / rel_path).read_text(encoding="utf-8")
        assert ("MD038" in content, "openspec/specs" in content) == (True, True), rel_path


def test_runner_tool_names_rumdl() -> None:
    """`RUNNER_TOOLS` holds `rumdl` as a checkout tool for the `ci:docs` row."""
    tool = next((entry for entry in RUNNER_TOOLS if entry.name == "rumdl"), None)
    assert (
        "rumdl" in tool_names(),
        tool is not None,
        tool.source if tool else None,
        "ci:docs" in tool.needed_by if tool else False,
    ) == (True, True, ToolSource.CHECKOUT, True)
