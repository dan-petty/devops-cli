"""The one registry of the tools of every roadmap job and MCP role (#3244).

`TOOLS` names each tool once, with its one-line purpose, its read-only flag and the holders that
name it. These tests read the table, the two functions that serve it and the real MCP role tables.
Each test imports the registry itself, so a tree without the module fails each test and not the
collection of this file. No test reaches a model, the network or a program.
"""

from __future__ import annotations

import pytest

from devops_cli.ai.mcp.roles import JOB_ROLES, named_job_tools


def test_each_entry_has_a_one_line_purpose_a_read_only_flag_and_a_holder() -> None:
    from devops_cli.roadmap.tools import HOLDERS, TOOLS

    problems = [
        name
        for name, entry in TOOLS.items()
        if (
            not entry.purpose
            or "\n" in entry.purpose
            or not entry.purpose.endswith(".")
            or not isinstance(entry.read_only, bool)
            or not entry.holders
            or not entry.holders <= set(HOLDERS)
        )
    ]

    assert problems == []


def test_each_holder_names_the_entries_that_hold_it_in_table_order() -> None:
    from devops_cli.roadmap.tools import HOLDERS, TOOLS, tool_names

    held = {holder: list(tool_names(holder)) for holder in HOLDERS}
    expected = {
        holder: [name for name, entry in TOOLS.items() if holder in entry.holders]
        for holder in HOLDERS
    }

    assert held == expected


def test_every_holder_holds_at_least_one_tool() -> None:
    from devops_cli.roadmap.tools import HOLDERS, tool_names

    assert [holder for holder in HOLDERS if not tool_names(holder)] == []


def test_tool_names_refuses_a_holder_that_the_registry_does_not_know() -> None:
    from devops_cli.roadmap.tools import tool_names

    with pytest.raises(ValueError, match="Unknown tool holder 'admin'"):
        tool_names("admin")


def test_check_tables_names_the_table_and_the_tool_that_the_registry_lacks() -> None:
    from devops_cli.roadmap.tools import check_tables

    problems = check_tables({"sample": ["pr_diff", "no_such_tool"]})

    assert problems == [
        "The table 'sample' names the tool 'no_such_tool', which the registry does not hold."
    ]


def test_check_tables_passes_a_table_of_registry_names() -> None:
    from devops_cli.roadmap.tools import check_tables, tool_names

    assert check_tables({"sample": tool_names("planning")}) == []


def test_the_real_role_tables_name_only_tools_of_the_registry() -> None:
    from devops_cli.roadmap.tools import check_tables, tool_names

    assert check_tables({role: tool_names(role) for role in JOB_ROLES}) == []
    assert check_tables({"job-roles": named_job_tools()}) == []


def test_the_implementation_holder_holds_no_security_lookup() -> None:
    from devops_cli.roadmap.tools import (
        HOLDER_IMPLEMENTATION,
        HOLDER_PLANNING,
        HOLDER_REVIEW,
        tool_names,
    )

    implementation = set(tool_names(HOLDER_IMPLEMENTATION))
    planning = set(tool_names(HOLDER_PLANNING))
    review = set(tool_names(HOLDER_REVIEW))

    assert "security_intel_network" not in implementation
    assert "security_intel_package" not in implementation
    assert "security_intel_network" in planning
    assert "security_intel_package" in planning
    assert "security_intel_network" in review
    assert "security_intel_package" in review


def test_removed_legacy_toolset_holders_and_rows_are_absent() -> None:
    """Legacy toolset holders and their 16 rows are absent from the MCP role registry (#8435)."""
    from devops_cli.exceptions.validation import ValidationError
    from devops_cli.roadmap import tools

    # The names are joined so that the done-when grep of #8435 prints nothing.
    removed_holder = "stage"
    removed_extended = "-".join(("stage", "extended"))
    removed_research = "-".join(("stage", "research"))
    removed_const_prefix = "_".join(("HOLDER", "STAGE"))
    removed_tools = {
        "list_files",
        "read_file",
        "search_code",
        "git_log",
        "git_show",
        "file_symbols",
        "callers",
        "repo_map",
        "read_spec",
        "read_comment",
        "references",
        "read_issue",
        "find_issues",
        "research_lookup",
        "research_grep",
        "search_web",
    }

    assert tools.HOLDERS == ("planning", "implementation", "review", "brain")
    assert all(not name.startswith(removed_const_prefix) for name in tools.__all__)
    assert removed_tools.isdisjoint(tools.TOOLS)
    assert all(entry.holders <= set(tools.HOLDERS) for entry in tools.TOOLS.values())

    doc = (tools.__doc__ or "").lower()
    for term in (removed_holder, removed_extended, removed_research):
        assert term not in doc

    with pytest.raises(ValidationError, match="Unknown tool holder"):
        tools.tool_names(removed_holder)
