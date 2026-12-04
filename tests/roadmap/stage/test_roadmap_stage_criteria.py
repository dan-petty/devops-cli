"""The acceptance criteria of an issue (#3019)."""

from __future__ import annotations

from devops_cli.roadmap.stage.stage_criteria import (
    acceptance_criteria,
)

HUMAN_LIST = """### What happened

A plan drops a criterion.

### Acceptance criteria

- [ ] A test with an issue of three criteria is refused.
- [x] The `tasks.md` shows
  which group delivers it.
  - a nested note, no criterion
- A bullet with no box, see [the docs](docs/x.md).

### Source

- [ ] not a criterion, other section
"""
REFINE_BLOCK = """
<!-- devops-roadmap-refine:start -->
## Proposed design

### Acceptance criteria

- Criterion 1: The refine form. Verification: a test.
### Requirement: x
<!-- devops-roadmap-refine:end -->
"""
EXPECTED = [
    "A test with an issue of three criteria is refused.",
    "The `tasks.md` shows which group delivers it.",
    "A bullet with no box, see [the docs](docs/x.md).",
]


def test_the_criteria_are_the_top_level_items_under_the_heading_of_the_human_list() -> None:
    assert acceptance_criteria(HUMAN_LIST) == EXPECTED


def test_the_list_of_the_refine_block_is_not_read() -> None:
    assert acceptance_criteria(HUMAN_LIST + REFINE_BLOCK) == EXPECTED
    assert acceptance_criteria("Text.\n" + REFINE_BLOCK) == []


def test_a_struck_through_unchecked_item_is_no_criterion() -> None:
    body = "## Acceptance criteria\n\n- ~~[ ] Dropped criterion~~\n"

    assert acceptance_criteria(body) == []


def test_a_struck_through_checked_item_is_no_criterion() -> None:
    body = "## Acceptance criteria\n\n- ~~[x] Dropped criterion~~\n"

    assert acceptance_criteria(body) == []


def test_active_items_beside_a_struck_item_keep_their_order() -> None:
    body = "## Acceptance criteria\n\n- ~~[ ] Dropped~~\n- [ ] Kept one\n- [x] Kept two\n"

    assert acceptance_criteria(body) == ["Kept one", "Kept two"]


def test_an_inline_strikethrough_in_an_active_item_keeps_the_item() -> None:
    body = "## Acceptance criteria\n\n- [ ] Keep ~~this~~ text\n"

    assert acceptance_criteria(body) == ["Keep ~~this~~ text"]


def test_acceptance_criteria_stops_at_alternatives_block() -> None:
    """acceptance_criteria stops an open heading at a job block marker so Covers/Lacks do not leak (#6626)."""
    from devops_cli.config.constants import (
        CONST_ROADMAP_ALTERNATIVES_END_MARKER,
        CONST_ROADMAP_ALTERNATIVES_START_MARKER,
    )

    body = (
        "## Acceptance criteria\n\n"
        "- [ ] First criterion\n"
        "- [x] Second criterion\n\n"
        f"{CONST_ROADMAP_ALTERNATIVES_START_MARKER}\n"
        "Alternatives check of 2026-11-21: none.\n"
        "Tool: none found.\n\n"
        "Lacks:\n"
        "- No awareness of job block markers\n"
        f"{CONST_ROADMAP_ALTERNATIVES_END_MARKER}\n"
    )

    assert acceptance_criteria(body) == ["First criterion", "Second criterion"]
