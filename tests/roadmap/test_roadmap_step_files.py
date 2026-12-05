"""The code spans of a `Verification:` line that the implement step reads as commands (#3596).

Only a code span that starts with `$ ` is a command. Every other code span of the line is prose and
gives the group no command.
"""

from __future__ import annotations

import pytest

from devops_cli.config.constants import (
    CONST_ROADMAP_ALTERNATIVES_END_MARKER,
    CONST_ROADMAP_ALTERNATIVES_START_MARKER,
    CONST_ROADMAP_REFINE_END_MARKER,
    CONST_ROADMAP_REFINE_START_MARKER,
)
from devops_cli.roadmap.step_files import (
    TaskGroup,
    parse_task_groups,
    section_text,
)

TEST_COMMAND = "uv run pytest tests/roadmap/test_roadmap_step_files.py"


def _group(verification: str) -> TaskGroup:
    """The group of a plan whose one task has the `Verification:` line `verification`."""
    tasks = f"## 1. A group\n\n- [ ] 1.1 Change the file\n  - Verification: {verification}\n"
    [group] = parse_task_groups(tasks)
    return group


def test_a_prose_code_span_beside_a_marked_command_is_no_command() -> None:
    group = _group(f"`tagged_image` splits the reference, and `$ {TEST_COMMAND}` passes")

    assert group.verification_commands == (TEST_COMMAND,)
    assert group.tasks[0].verification == (TEST_COMMAND,)


def test_the_mark_is_removed_before_the_step_reads_the_program() -> None:
    [command] = _group("`$ uv run devops docs check` passes").verification_commands

    assert command == "uv run devops docs check"


def test_a_line_with_no_marked_code_span_gives_the_group_no_command() -> None:
    group = _group(f"`{TEST_COMMAND}` passes")

    assert group.verification_commands == ()


def test_each_marked_command_of_a_line_is_read() -> None:
    group = _group("`$ uv run devops docs check` and `$ uv run devops openspec check` pass")

    assert group.verification_commands == (
        "uv run devops docs check",
        "uv run devops openspec check",
    )


def test_a_section_stops_at_the_marker_of_a_job_block() -> None:
    """An open section ends at a top-level marker of a job block (#6626), so the text of one
    block is not read as text of the section before it."""
    body = (
        "## Acceptance criteria\n\n"
        "- Keep only person text.\n\n"
        f"{CONST_ROADMAP_ALTERNATIVES_START_MARKER}\n"
        "Lacks:\n"
        "- Alternatives item.\n"
        f"{CONST_ROADMAP_ALTERNATIVES_END_MARKER}\n\n"
        f"{CONST_ROADMAP_REFINE_START_MARKER}\n"
        "### Requirement: Refined requirement\n\n"
        "The behavior SHALL work.\n"
        f"{CONST_ROADMAP_REFINE_END_MARKER}\n"
    )

    found = section_text(
        body, frozenset({"acceptance criteria", "requirement: refined requirement"})
    )

    assert "Keep only person text." in found
    assert "The behavior SHALL work." in found
    assert "Alternatives item." not in found


@pytest.mark.parametrize(
    "heading",
    ["- ## 2. Extra", "> ## 2. Extra", "1. ## 2. Extra", "- > ## 2. Extra", "  - ## 2. Extra"],
)
def test_a_heading_inside_a_list_or_a_quote_is_no_group(heading: str) -> None:
    text = f"# Tasks\n\n## 1. First\n\n- [ ] 1.1 Do it\n\n{heading}\n\n- [ ] 2.1 Extra\n"

    groups = parse_task_groups(text)

    assert [g.number for g in groups] == [1]


def test_a_heading_in_a_list_item_is_no_section_of_a_document() -> None:
    body = "# Proposal\n\n- ## Why\n\n  Nested.\n\n## Why\n\nThe real reason.\n\n## Impact\n\nx\n"

    assert section_text(body, frozenset({"why"})) == "## Why\n\nThe real reason."
