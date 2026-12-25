"""The body of the pull request that the implement job writes (#11553).

`_body` builds the body text from the `## What Changes` and `## Why` sections of the proposal: the
`## What Changes` text first, then the `## Why` text. An over-limit pair of sections loses whole
trailing list points or sentences, and a section with no unit that fits goes. A missing section, a
closing keyword, two sections with no unit that fits or a body form refusal falls back to the title
of the issue and writes a WARNING record.
"""

from __future__ import annotations

import logging

import pytest
from markdown_it import MarkdownIt

from devops_cli.roadmap.failure import FailureClass
from devops_cli.roadmap.implement import implement_phases as phases
from devops_cli.roadmap.pull_form import BODY_MAX_CHARS
from devops_cli.roadmap.stores.store import Item

TITLE = "fix(roadmap): the job drops a comment"
CHANGE = "openspec/changes/archive/2026-12-25-7-the-job-drops-a-comment"
WHAT_CHANGES = (
    "- The job keeps every comment of the thread.\n"
    "- A new test covers the last comment of a thread."
)
WHY = "The job drops the last comment of a thread. The gap hides a reply from the reviewer."


def _item(title: str = TITLE) -> Item:
    return Item(number=7, title=title, url="https://example.com/issues/7")


def _text_above_closes(body: str) -> str:
    text, _, _ = body.partition("\n\nCloses #7")
    return text


def test_the_body_holds_what_changes_before_why() -> None:
    body = phases._body(_item(), CHANGE, WHAT_CHANGES, WHY)

    assert body.index("The job keeps every comment") < body.index("The job drops the last comment")
    assert "Closes #7" in body
    assert body.endswith(f"Change: `{CHANGE}/`")


def test_a_section_over_the_limit_loses_whole_trailing_units() -> None:
    points = [
        f"- List point {index} describes one whole change of the delivery." for index in range(20)
    ]
    sentences = [f"Sentence {index} states one whole reason of the fault." for index in range(20)]
    what_changes = "\n".join(points)
    why = " ".join(sentences)

    body = phases._body(_item(), CHANGE, what_changes, why)
    text = _text_above_closes(body)

    assert len(text) <= BODY_MAX_CHARS
    assert text != TITLE
    assert TITLE not in text
    units = [unit for unit in text.split("\n") if unit]
    assert units[0] == points[0]
    assert all(unit in points or unit in sentences for unit in units)
    assert all(unit.endswith(".") for unit in units)
    # The `## Why` text loses its units first, down to one, and then the points go.
    kept = len(units) - 1
    assert units == [*points[:kept], sentences[0]]
    assert len("\n".join([*points[: kept + 1], "", sentences[0]])) > BODY_MAX_CHARS


def test_the_why_loses_its_units_before_a_point_goes() -> None:
    points = [f"- List point {index} describes one whole change." for index in range(10)]
    sentences = [f"Sentence {index} states one whole reason of the fault." for index in range(20)]

    body = phases._body(_item(), CHANGE, "\n".join(points), " ".join(sentences))

    units = [unit for unit in _text_above_closes(body).split("\n") if unit]
    assert units == [*points, *sentences[: len(units) - 10]]
    assert len(units) > 11


def test_a_numbered_list_point_is_one_whole_unit() -> None:
    first = "1. The job keeps every comment of the thread."
    second = "2. A new test covers the last comment of a thread."

    units = phases._section_units(f"{first}\n{second}")

    assert units == [first, second]


def test_a_numbered_list_keeps_whole_points_when_it_shortens() -> None:
    points = [
        f"{index + 1}. List point {index} describes one whole change of the delivery."
        for index in range(20)
    ]
    why = " ".join(f"Sentence {index} states one whole reason of the fault." for index in range(20))

    body = phases._body(_item(), CHANGE, "\n".join(points), why)
    text = _text_above_closes(body)

    assert len(text) <= BODY_MAX_CHARS
    units = [unit for unit in text.split("\n") if unit]
    assert units[0] == points[0]
    assert all(unit in points or unit in why for unit in units)
    assert all(unit != f"{index}." for index in range(1, 21) for unit in units)


def test_an_unindented_continuation_line_stays_with_its_list_point() -> None:
    first = "- The job keeps every comment of the thread\nand drops no reply."
    what_changes = f"{first}\n- A new test covers the last comment of a thread."

    units = phases._section_units(what_changes)

    assert units[0] == "- The job keeps every comment of the thread and drops no reply."
    assert len(units) == 2


def test_an_unindented_continuation_line_is_not_dropped_alone() -> None:
    points = [
        f"- List point {index} describes one whole change\nof the delivery of the item."
        for index in range(20)
    ]
    why = " ".join(f"Sentence {index} states one whole reason of the fault." for index in range(20))

    body = phases._body(_item(), CHANGE, "\n".join(points), why)
    text = _text_above_closes(body)
    expected = [point.replace("\n", " ") for point in points]

    assert len(text) <= BODY_MAX_CHARS
    units = [unit for unit in text.split("\n") if unit]
    assert units[0] == expected[0]
    assert all(unit in expected or unit in why for unit in units)
    list_units = [unit for unit in units if unit.startswith("- List point")]
    assert all(unit in expected for unit in list_units)


def test_a_why_with_no_unit_that_fits_leaves_what_changes_alone() -> None:
    points = [f"- List point {index} describes one whole change." for index in range(40)]
    why = "b" * BODY_MAX_CHARS + "."

    body = phases._body(_item(), CHANGE, "\n".join(points), why)
    units = _text_above_closes(body).split("\n")

    # One more list point would pass the limit, so the text of the long why costs no point.
    assert units == points[: len(units)]
    assert len("\n".join(points[: len(units) + 1])) > BODY_MAX_CHARS


def test_a_what_changes_with_no_unit_that_fits_leaves_the_why_alone() -> None:
    body = phases._body(_item(), CHANGE, "- " + "a" * BODY_MAX_CHARS + ".", WHY)

    assert _text_above_closes(body).split("\n") == [
        "The job drops the last comment of a thread.",
        "The gap hides a reply from the reviewer.",
    ]


def test_no_unit_that_fits_falls_back_with_a_warning(caplog: pytest.LogCaptureFixture) -> None:
    long = "a" * BODY_MAX_CHARS + "."

    with caplog.at_level(logging.WARNING, logger=phases.__name__):
        body = phases._body(_item(), CHANGE, f"- {long}", long)

    assert _text_above_closes(body) == TITLE
    messages = [record.getMessage() for record in caplog.records]
    assert any("What Changes" in text and str(BODY_MAX_CHARS) in text for text in messages)


@pytest.mark.parametrize(
    ("section", "units"),
    [
        (
            "Run `devops x --title ... --confirm`. It files.",
            ["Run `devops x --title ... --confirm`.", "It files."],
        ),
        ("Why ``a. `b` c.`` stays! Next?", ["Why ``a. `b` c.`` stays!", "Next?"]),
        ("A stray ` sign. The next one.", ["A stray ` sign.", "The next one."]),
        (
            "Use this:\n\n```yaml\nsteps:\n\n- run: x\n```\n\nThen stop.",
            ["Use this:", "` steps: - run: x `", "Then stop."],
        ),
        ("- One:\n  - x\n\n  More.\n- Two.", ["- One: - x More.", "- Two."]),
    ],
)
def test_a_unit_keeps_a_code_span_and_a_block_whole(section: str, units: list[str]) -> None:
    assert phases._section_units(section) == units


@pytest.mark.parametrize("fence", ["```yaml\nsteps:\n\n- run: x", "~~~\n- run: x\n~~~"])
def test_a_code_block_leaves_the_closing_line_as_text(fence: str) -> None:
    body = phases._body(_item(), CHANGE, "- One.", f"Two.\n\n{fence}")

    tokens = MarkdownIt("commonmark").parse(body)
    assert "fence" not in {token.type for token in tokens}
    assert "Closes #7" in [token.content for token in tokens]
    assert "- run: x `" in body


def test_a_handle_after_a_stray_backtick_of_another_sentence_stays_in_code() -> None:
    why = "The parser stops at a ` sign. The owner @octocat reported it."

    body = phases._body(_item(), CHANGE, WHAT_CHANGES, why)

    inline = [token for token in MarkdownIt("commonmark").parse(body) if token.children]
    code = [
        part.content
        for token in inline
        for part in token.children or ()
        if part.type == "code_inline"
    ]
    text = [
        part.content for token in inline for part in token.children or () if part.type == "text"
    ]
    assert "@octocat" in code
    assert not [part for part in text if "@octocat" in part]


@pytest.mark.parametrize(
    ("what_changes", "why", "section"),
    [
        (WHAT_CHANGES, "This work closes #123 when it merges.", "Why"),
        ("- The job closes #123 on the merge.", WHY, "What Changes"),
    ],
)
def test_a_section_with_a_closing_keyword_falls_back_with_a_warning(
    what_changes: str,
    why: str,
    section: str,
    caplog: pytest.LogCaptureFixture,
) -> None:
    with caplog.at_level(logging.WARNING, logger=phases.__name__):
        body = phases._body(_item(), CHANGE, what_changes, why)

    assert _text_above_closes(body) == TITLE
    assert any(
        section in record.getMessage() and "closes" in record.getMessage()
        for record in caplog.records
    )


@pytest.mark.parametrize(
    ("what_changes", "why", "section"),
    [
        ("", WHY, "What Changes"),
        ("   ", WHY, "What Changes"),
        (WHAT_CHANGES, "", "Why"),
    ],
)
def test_a_missing_section_falls_back_with_a_warning(
    what_changes: str,
    why: str,
    section: str,
    caplog: pytest.LogCaptureFixture,
) -> None:
    with caplog.at_level(logging.WARNING, logger=phases.__name__):
        body = phases._body(_item(), CHANGE, what_changes, why)

    assert _text_above_closes(body) == TITLE
    assert any(
        section in record.getMessage() and "absent or empty" in record.getMessage()
        for record in caplog.records
    )


def test_a_title_with_a_closing_keyword_stops_the_item() -> None:
    with pytest.raises(phases._PublishStop) as caught:
        phases._body(_item("fix(roadmap): closes #9"), CHANGE, "", WHY)

    assert caught.value.stop.failure_class == FailureClass.REFUSED_REPLY
