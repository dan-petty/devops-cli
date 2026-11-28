"""Contract tests for the `rumdl_links` docs gate check and runner tool entry (#4899)."""

from __future__ import annotations

from devops_cli.commands.ci import get_check_spec
from devops_cli.config.constants import (
    CONST_DOCS_CLASS_GENERATED,
    CONST_DOCS_CLASS_HAND_WRITTEN,
    CONST_DOCS_CLASS_PROMPT,
    CONST_DOCS_CLASS_TOOL_GENERATED,
    CONST_GATE_MODULE_ROWS,
    CONST_GATE_ROW_SCRIPT,
)
from devops_cli.docs.inventory import documents_of_class
from devops_cli.roadmap.runner_tools import RUNNER_TOOLS, ToolSource, tool_names
from tests.gate.rumdl_links import in_scope_documents
from tests.support.paths import REPO_ROOT


def test_docs_row_runs_rumdl() -> None:
    """The `docs` row includes `rumdl_links` and selects the four classes."""
    spec = get_check_spec("docs")
    expected_cmd = ["uv", "run", "python", "-c", CONST_GATE_ROW_SCRIPT.format(module="rumdl_links")]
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
    )

    assert (
        expected_cmd in spec.also_cmds,
        CONST_GATE_MODULE_ROWS.get("rumdl_links") == "docs",
        in_scope_documents(REPO_ROOT) == expected_docs,
    ) == (True, True, True)


def test_runner_tool_names_rumdl() -> None:
    """`RUNNER_TOOLS` holds `rumdl` as a checkout tool for the `ci:docs` row."""
    tool = next((entry for entry in RUNNER_TOOLS if entry.name == "rumdl"), None)
    assert (
        "rumdl" in tool_names(),
        tool is not None,
        tool.source if tool else None,
        "ci:docs" in tool.needed_by if tool else False,
    ) == (True, True, ToolSource.CHECKOUT, True)
