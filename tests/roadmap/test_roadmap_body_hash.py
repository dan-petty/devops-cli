"""The sections and the blocks of the body of an item (#744, #3502, #6627, #6791).

A job block marker bounds a block only where CommonMark reads the marker as an HTML block of its
own, or as the whole last line of a comment that the marker ends. A marker line in an HTML block
that only a blank line ends, such as `<details>`, bounds a block too. A marker that a person quotes
in a code span, a code block or a paragraph is the person's text, so a read keeps it and a write
adds its block at the end.
"""

from __future__ import annotations

import pytest
from markdown_it import MarkdownIt

from devops_cli.config.constants import (
    CONST_ROADMAP_ALTERNATIVES_END_MARKER,
    CONST_ROADMAP_ALTERNATIVES_START_MARKER,
    CONST_ROADMAP_FINDING_TEXT_END_MARKER,
    CONST_ROADMAP_FINDING_TEXT_START_MARKER,
    CONST_ROADMAP_REFINE_END_MARKER,
    CONST_ROADMAP_REFINE_START_MARKER,
    CONST_ROADMAP_TASK_UPDATE_END_MARKER,
    CONST_ROADMAP_TASK_UPDATE_START_MARKER,
)
from devops_cli.roadmap import body_hash
from devops_cli.roadmap.body_hash import extract_section_and_outside, without_alternatives
from devops_cli.roadmap.stores.store import closed_body

_QUOTED_REFINE = (
    f"A person writes `{CONST_ROADMAP_REFINE_START_MARKER}` and "
    f"`{CONST_ROADMAP_REFINE_END_MARKER}`, with the design text between them."
)
_QUOTED_ALTERNATIVES = (
    f"A person writes `{CONST_ROADMAP_ALTERNATIVES_START_MARKER}` and "
    f"`{CONST_ROADMAP_ALTERNATIVES_END_MARKER}`, with the result between them."
)
_REAL_REFINE_BLOCK = (
    "Intro\n\n"
    f"{CONST_ROADMAP_REFINE_START_MARKER}\n"
    "## Proposed design\n"
    "Proposal text.\n"
    f"{CONST_ROADMAP_REFINE_END_MARKER}\n"
    "\nOutro"
)


def test_the_task_update_markers_bound_a_block_and_a_fenced_quote_is_no_bound() -> None:
    """The task update marker pair bounds the section of an update_issue action. A marker that a
    person quotes in a fenced code block stays their text."""
    block = (
        f"Old body\n\n{CONST_ROADMAP_TASK_UPDATE_START_MARKER}\n"
        f"New text\n{CONST_ROADMAP_TASK_UPDATE_END_MARKER}"
    )
    fenced = f"```\n{CONST_ROADMAP_TASK_UPDATE_START_MARKER}\n{CONST_ROADMAP_TASK_UPDATE_END_MARKER}\n```"
    start = block.index(CONST_ROADMAP_TASK_UPDATE_START_MARKER)
    end = block.index(CONST_ROADMAP_TASK_UPDATE_END_MARKER) + len(
        CONST_ROADMAP_TASK_UPDATE_END_MARKER
    )
    assert body_hash.job_block_bounds(
        block, CONST_ROADMAP_TASK_UPDATE_START_MARKER, CONST_ROADMAP_TASK_UPDATE_END_MARKER
    ) == (start, end)
    assert (
        body_hash.block_marker_spans(
            fenced, (CONST_ROADMAP_TASK_UPDATE_START_MARKER, CONST_ROADMAP_TASK_UPDATE_END_MARKER)
        )
        == []
    )


def test_a_quoted_marker_pair_is_no_block() -> None:
    """A quoted pair is the text of a person, so a read keeps it and the text between it, and a
    real block whose markers are each on a line of its own is still cut byte for byte."""
    assert (
        extract_section_and_outside(_QUOTED_REFINE),
        without_alternatives(_QUOTED_ALTERNATIVES),
        extract_section_and_outside(_REAL_REFINE_BLOCK),
    ) == (
        (_QUOTED_REFINE, None),
        _QUOTED_ALTERNATIVES,
        ("Intro\n\n\n\nOutro", "\n## Proposed design\nProposal text.\n"),
    )


def test_a_marker_in_a_code_span_a_code_block_or_a_paragraph_is_no_block() -> None:
    """A fenced code block, an indented code block and a paragraph hold a marker as text, and so
    does a code span after a real start marker: each body keeps its text and gives no section."""
    start = CONST_ROADMAP_REFINE_START_MARKER
    end = CONST_ROADMAP_REFINE_END_MARKER
    fenced = f"```\n{start}\n{end}\n```"
    indented = f"    {start}\n    {end}"
    paragraph = f"A paragraph names {start} and {end}."
    quoted_end = f"{start}\n\nA person writes `{end}` here."

    assert (
        extract_section_and_outside(fenced),
        extract_section_and_outside(indented),
        extract_section_and_outside(paragraph),
        extract_section_and_outside(quoted_end),
    ) == ((fenced, None), (indented, None), (paragraph, None), (quoted_end, None))


_A_BLOCK = f"{CONST_ROADMAP_REFINE_START_MARKER}\nX\n{CONST_ROADMAP_REFINE_END_MARKER}"


@pytest.mark.parametrize(
    "opened",
    [
        pytest.param("<!-- a note", id="comment"),
        pytest.param("<!DOCTYPE html", id="declaration"),
    ],
)
def test_a_marker_that_ends_an_open_html_block_of_a_person_bounds_the_block(opened: str) -> None:
    """CommonMark ends a comment at the first line that holds `-->`, and a declaration at the
    first line that holds `>`. A person opens such a block above a job block, so the start marker
    is the last line of that block, and it bounds the block of refine and of the alternatives job.
    A marker after other text on that last line is the text of the person."""
    head = f"Text.\n\n{opened}\n\n"
    refine = f"{head}{_A_BLOCK}"
    alternatives = f"{head}{CONST_ROADMAP_ALTERNATIVES_START_MARKER}\nX\n{CONST_ROADMAP_ALTERNATIVES_END_MARKER}"
    same_line = f"Text.\n\n{opened} {_A_BLOCK}"

    assert (
        body_hash.job_block_bounds(refine),
        body_hash.job_block_bounds(
            alternatives,
            CONST_ROADMAP_ALTERNATIVES_START_MARKER,
            CONST_ROADMAP_ALTERNATIVES_END_MARKER,
        ),
        body_hash.job_block_bounds(same_line),
    ) == ((len(head), len(refine)), (len(head), len(alternatives)), None)


@pytest.mark.parametrize(
    "text",
    [
        pytest.param("Text.\n\n```python\ncode", id="backtick-fence"),
        pytest.param("Text.\n\n~~~~\ncode", id="tilde-fence"),
        pytest.param("Text.\n\n<pre>\ncode", id="pre"),
        pytest.param("Text.\n\n<!-- a note", id="comment"),
        pytest.param("Text.\n\n<?php echo 1;", id="processing-instruction"),
        pytest.param("Text.\n\n<!DOCTYPE html", id="declaration"),
        pytest.param("Text.\n\n<![CDATA[ data", id="cdata"),
    ],
)
def test_an_open_block_is_closed_so_that_a_block_after_it_is_found(text: str) -> None:
    """CommonMark reads all text after an open fenced code block or an open HTML block as part of
    it. The close goes on a line of its own after the text, so a job block after it is found and
    the text stays as it was."""
    closed = body_hash.close_open_block(text)

    assert (
        closed.startswith(f"{text}\n"),
        extract_section_and_outside(f"{closed}\n\n{_A_BLOCK}")[1],
    ) == (True, "\nX\n")


@pytest.mark.parametrize(
    "text",
    [
        pytest.param("Text.", id="paragraph"),
        pytest.param("Text.\n\n```\ncode\n```", id="closed-fence"),
        pytest.param("Text.\n\n<pre>\ncode\n</pre>", id="closed-pre"),
        pytest.param("Text.\n\n<div>\ncode", id="div-that-a-blank-line-ends"),
        pytest.param("Text.\n\n    ```\n    indented code", id="indented-code"),
        pytest.param("> ```\n> code in a quote", id="fence-in-a-quote"),
        pytest.param("", id="empty"),
    ],
)
def test_a_text_with_no_open_block_stays_as_it_is(text: str) -> None:
    """A text that holds no open block, or only a block that the blank line before a job block
    ends, gets no close."""
    assert body_hash.close_open_block(text) == text


_AN_ALTERNATIVES_BLOCK = (
    f"{CONST_ROADMAP_ALTERNATIVES_START_MARKER}\nY\n{CONST_ROADMAP_ALTERNATIVES_END_MARKER}"
)


@pytest.mark.parametrize(
    ("opened", "close"),
    [
        pytest.param("```\nA fence of a person.", "```", id="fence"),
        pytest.param("<pre>\nA pre block of a person.", "</pre>", id="pre"),
        pytest.param("<?php echo 1;", "?>", id="processing-instruction"),
    ],
)
def test_a_block_that_a_person_leaves_open_ends_at_the_blocks_of_the_jobs(
    opened: str, close: str
) -> None:
    """A person leaves a block open above the refine section and the alternatives block, so it
    runs to the end of the body. The start marker line of the first of these job blocks ends it,
    so each reader finds both blocks in the body, and the outside text holds the close of the block
    on a line of its own before the first marker (#6736)."""
    body = f"Text.\n\n{opened}\n\n{_A_BLOCK}\n\n{_AN_ALTERNATIVES_BLOCK}"
    closed = f"Text.\n\n{opened}\n{close}\n\n{_A_BLOCK}\n\n{_AN_ALTERNATIVES_BLOCK}"
    start, end = body_hash.job_block_bounds(body) or (0, 0)

    assert (
        body[start:end],
        body_hash.close_blocks_before_markers(body),
        extract_section_and_outside(body),
        extract_section_and_outside(
            body, CONST_ROADMAP_ALTERNATIVES_START_MARKER, CONST_ROADMAP_ALTERNATIVES_END_MARKER
        )[1],
    ) == (
        _A_BLOCK,
        closed,
        (f"Text.\n\n{opened}\n{close}\n\n\n\n{_AN_ALTERNATIVES_BLOCK}", "\nX\n"),
        "\nY\n",
    )


# A block of the alternatives job that a person quotes in a log.
_A_QUOTED_ALTERNATIVES_BLOCK = (
    f"{CONST_ROADMAP_ALTERNATIVES_START_MARKER}\nQUOTED PERSON LINE\n"
    f"{CONST_ROADMAP_ALTERNATIVES_END_MARKER}"
)
_A_FENCE_IN_THE_SECTION = (
    f"Text.\n\n{CONST_ROADMAP_REFINE_START_MARKER}\nX\n```\nA fence of a person.\n"
    f"{CONST_ROADMAP_REFINE_END_MARKER}\n\n{_AN_ALTERNATIVES_BLOCK}"
)


@pytest.mark.parametrize(
    ("body", "closed", "refine", "alternatives"),
    [
        pytest.param(
            f"Text.\n\nThe log:\n```\n{_A_QUOTED_ALTERNATIVES_BLOCK}\nmore log\n\n"
            f"{_AN_ALTERNATIVES_BLOCK}",
            f"Text.\n\nThe log:\n```\n{_A_QUOTED_ALTERNATIVES_BLOCK}\nmore log\n```\n\n"
            f"{_AN_ALTERNATIVES_BLOCK}",
            None,
            "\nY\n",
            id="quoted-block-above-the-block",
        ),
        pytest.param(
            f"## Problem\nExample:\n\n```\n{CONST_ROADMAP_REFINE_START_MARKER}\nperson text",
            None,
            None,
            None,
            id="lone-refine-start",
        ),
        pytest.param(
            f"Intro\n\n```\nAn open fence.\n\n{CONST_ROADMAP_ALTERNATIVES_START_MARKER}\n"
            "PERSON TEXT\n",
            None,
            None,
            None,
            id="lone-alternatives-start",
        ),
        pytest.param(
            f"Text.\n\n{_A_BLOCK}\n\n```\n{_A_BLOCK}\nmore",
            None,
            "\nX\n",
            None,
            id="quoted-block-after-the-block-of-the-job",
        ),
        pytest.param(
            f"Text.\n\n```\nAn open fence.\n\n{_A_BLOCK}\n\nA note after the block.",
            f"Text.\n\n```\nAn open fence.\n```\n\n{_A_BLOCK}\n\nA note after the block.",
            "\nX\n",
            None,
            id="text-after-the-block",
        ),
        pytest.param(
            _A_FENCE_IN_THE_SECTION,
            _A_FENCE_IN_THE_SECTION.replace(
                f"person.\n{CONST_ROADMAP_REFINE_END_MARKER}",
                f"person.\n```\n\n{CONST_ROADMAP_REFINE_END_MARKER}",
            ),
            "\nX\n```\nA fence of a person.\n```\n\n",
            "\nY\n",
            id="fence-in-the-section",
        ),
    ],
)
def test_a_block_that_a_person_leaves_open_holds_their_quotes_up_to_the_blocks_of_the_jobs(
    body: str, closed: str | None, refine: str | None, alternatives: str | None
) -> None:
    """A block that a person leaves open ends at the job blocks at the end of the body: from that
    line on, the job block marker lines are whole blocks, one for each job at most, and none of a
    job whose block comes before the open block. The end marker of a section that a person opens
    a fence in ends that fence. Each other marker line in the open block is a quote of the person:
    a lone marker, a block that a later block of the same job follows, and a block of a job whose
    block comes first. So no write replaces the text of the person (#6736). `closed` None means
    that the body does not change."""
    assert (
        body_hash.close_blocks_before_markers(body),
        extract_section_and_outside(body)[1],
        extract_section_and_outside(
            body, CONST_ROADMAP_ALTERNATIVES_START_MARKER, CONST_ROADMAP_ALTERNATIVES_END_MARKER
        )[1],
    ) == (body if closed is None else closed, refine, alternatives)


@pytest.mark.parametrize(
    "line",
    [
        pytest.param("</details>", id="details-end-tag"),
        pytest.param("<div>x</div>", id="div"),
        pytest.param('<img src="https://example.com/a.png">', id="whole-tag"),
    ],
)
def test_a_marker_line_below_an_html_block_that_a_blank_line_ends_bounds_the_block(
    line: str,
) -> None:
    """CommonMark ends an HTML block of kind 6 or 7 only at a blank line. Kind 6 starts with a tag
    such as `</details>`, and kind 7 is a whole tag on a line of its own. A person removes the blank
    line above each job block, so each start marker is a line of such a block. The job blocks are
    at the end of the body, so the marker line ends that block for a read. Each reader then finds
    both blocks. The outside text holds a blank line before each start marker. So the next read
    parses the marker as an HTML block of its own (#6791)."""
    body = f"Text.\n\n{line}\n{_A_BLOCK}\n{line}\n{_AN_ALTERNATIVES_BLOCK}"
    closed = f"Text.\n\n{line}\n\n{_A_BLOCK}\n{line}\n\n{_AN_ALTERNATIVES_BLOCK}"
    refine = body_hash.job_block_bounds(body) or (0, 0)
    alternatives = body_hash.job_block_bounds(
        body, CONST_ROADMAP_ALTERNATIVES_START_MARKER, CONST_ROADMAP_ALTERNATIVES_END_MARKER
    ) or (0, 0)

    assert (
        body[slice(*refine)],
        body[slice(*alternatives)],
        body_hash.close_blocks_before_markers(body),
        extract_section_and_outside(body),
        extract_section_and_outside(
            body, CONST_ROADMAP_ALTERNATIVES_START_MARKER, CONST_ROADMAP_ALTERNATIVES_END_MARKER
        ),
    ) == (
        _A_BLOCK,
        _AN_ALTERNATIVES_BLOCK,
        closed,
        (f"Text.\n\n{line}\n\n\n{line}\n\n{_AN_ALTERNATIVES_BLOCK}", "\nX\n"),
        (f"Text.\n\n{line}\n\n{_A_BLOCK}\n{line}\n\n", "\nY\n"),
    )


@pytest.mark.parametrize(
    "quote",
    [
        pytest.param(f"<details>\n\n```\n{_A_BLOCK}\n```\n\n</details>", id="fence-in-details"),
        pytest.param(f"<pre>\n{_A_BLOCK}\n</pre>", id="pre"),
        pytest.param(f"<?php\n{_A_BLOCK}\n?>", id="processing-instruction"),
    ],
)
def test_a_marker_in_a_block_that_a_close_ends_stays_a_quote_next_to_an_html_block(
    quote: str,
) -> None:
    """A person quotes a job block in a closed fence in a `<details>` part. Or the person quotes
    it in a closed block of a kind that an end text ends. A blank line ends the HTML block
    `<div>x</div>` above the quote. Each marker line is a line of the fence or of the closed block, so it stays the text of
    the person. The body has no block and does not change (#6791)."""
    body = f"Text.\n\n<div>x</div>\n\n{quote}\n\nMore text."

    assert (
        body_hash.close_blocks_before_markers(body),
        extract_section_and_outside(body),
        body_hash.block_marker_spans(body),
    ) == (body, (body, None), [])


_RENDER = MarkdownIt("commonmark").render
_START = CONST_ROADMAP_REFINE_START_MARKER
_END = CONST_ROADMAP_REFINE_END_MARKER


@pytest.mark.parametrize(
    ("body", "refine"),
    [
        pytest.param(
            f"Text.\n\n<details>\n{_START}\nperson *text*\n</details>\n\n{_A_BLOCK}",
            _A_BLOCK,
            id="lone-start-in-details",
        ),
        pytest.param(
            f"Text.\n\n<div>\n{_START}\nold *note*\n{_END}\n</div>\n\n{_A_BLOCK}",
            _A_BLOCK,
            id="pair-in-div-above-the-block",
        ),
        pytest.param(
            f"Text.\n\n<div>\n{_START}\nold *note*\n{_END}\n</div>\n\nMore.",
            None,
            id="pair-in-div",
        ),
        pytest.param(
            f"Text.\n\n<div>x</div>\n```\n{_START}\n```\n\nMore.\n\n{_A_BLOCK}",
            _A_BLOCK,
            id="fence-line-after-a-marker-in-div",
        ),
        pytest.param(
            f"Text.\n\n<div>\n{CONST_ROADMAP_ALTERNATIVES_START_MARKER}\nperson text\n</div>\n\nMore.",
            None,
            id="lone-alternatives-start-in-div",
        ),
        pytest.param(
            f"Text.\n\n<div>x</div>\n{_A_BLOCK}\nA line of a person.",
            None,
            id="block-that-a-line-of-the-person-follows",
        ),
    ],
)
def test_a_marker_in_an_html_block_of_a_person_stays_their_text(
    body: str, refine: str | None
) -> None:
    """A person writes a marker in an HTML block that only a blank line ends. The marker does not
    start the job blocks at the end of the body, so it stays the text of the person (#6791). A
    read finds only the real refine block, and no alternatives marker bounds a block. A write of a
    job block or of the record keeps the body, so GitHub renders the text of the person as
    before. A job block that a line of the person follows in the same HTML block stays unread, as
    on the base."""
    bounds = body_hash.job_block_bounds(body)
    alternatives = (CONST_ROADMAP_ALTERNATIVES_START_MARKER, CONST_ROADMAP_ALTERNATIVES_END_MARKER)

    assert (
        None if bounds is None else body[slice(*bounds)],
        body_hash.block_marker_spans(body, alternatives),
        body_hash.close_blocks_before_markers(body),
        closed_body(body),
        _RENDER(closed_body(body)),
    ) == (refine, [], body, body, _RENDER(body))


def test_a_block_that_a_close_ends_keeps_the_markers_that_it_quotes() -> None:
    """A person quotes a job block in a closed fence and leaves a later fence open. The quote is
    the text of the person, and the open fence holds no job block marker, so the body has no
    block and the text stays as it is (#6736)."""
    body = f"Text.\n\n```\n{_A_BLOCK}\n```\n\n```\nAn open fence."

    assert (
        body_hash.close_blocks_before_markers(body),
        extract_section_and_outside(body),
        body_hash.block_marker_spans(body),
    ) == (body, (body, None), [])


def _a_block_with_an_open_block(start: str, opened: str, end: str) -> str:
    """A job block with `start` and `end`, that holds a block `opened` that a person opens."""
    return f"{start}\nX\n{opened}\nA block of a person.\n{end}"


_A_SECTION_WITH_AN_OPEN_FENCE = _a_block_with_an_open_block(
    CONST_ROADMAP_REFINE_START_MARKER, "```", CONST_ROADMAP_REFINE_END_MARKER
)
_A_SECTION_WITH_AN_OPEN_PRE = _a_block_with_an_open_block(
    CONST_ROADMAP_REFINE_START_MARKER, "<pre>", CONST_ROADMAP_REFINE_END_MARKER
)
_AN_ALTERNATIVES_BLOCK_WITH_AN_OPEN_FENCE = _a_block_with_an_open_block(
    CONST_ROADMAP_ALTERNATIVES_START_MARKER, "```", CONST_ROADMAP_ALTERNATIVES_END_MARKER
)
_AN_ALTERNATIVES_BLOCK_WITH_AN_OPEN_PRE = _a_block_with_an_open_block(
    CONST_ROADMAP_ALTERNATIVES_START_MARKER, "<pre>", CONST_ROADMAP_ALTERNATIVES_END_MARKER
)


@pytest.mark.parametrize(
    ("refine", "alternatives", "refine_first"),
    [
        pytest.param(
            _A_SECTION_WITH_AN_OPEN_FENCE,
            _AN_ALTERNATIVES_BLOCK_WITH_AN_OPEN_PRE,
            True,
            id="refine-first",
        ),
        pytest.param(
            _A_SECTION_WITH_AN_OPEN_PRE,
            _AN_ALTERNATIVES_BLOCK_WITH_AN_OPEN_FENCE,
            False,
            id="alternatives-first",
        ),
    ],
)
def test_each_job_block_marker_can_end_a_block_that_a_person_leaves_open(
    refine: str, alternatives: str, *, refine_first: bool
) -> None:
    """A person leaves a fence open above the job blocks, and a block open in each job block. The
    start marker of the first job block ends the fence above it, and the end marker of each job
    block ends the block in it. So one job ends two open blocks, and each reader finds the four
    markers and both blocks (#6736)."""
    first, second = (refine, alternatives) if refine_first else (alternatives, refine)
    refine_markers = [CONST_ROADMAP_REFINE_START_MARKER, CONST_ROADMAP_REFINE_END_MARKER]
    alternatives_markers = [
        CONST_ROADMAP_ALTERNATIVES_START_MARKER,
        CONST_ROADMAP_ALTERNATIVES_END_MARKER,
    ]
    markers = (
        refine_markers + alternatives_markers
        if refine_first
        else alternatives_markers + refine_markers
    )
    body = f"Text.\n\n~~~\nA fence of a person.\n\n{first}\n\n{second}"
    refine_bounds = body_hash.job_block_bounds(body) or (0, 0)
    alternatives_bounds = body_hash.job_block_bounds(
        body, CONST_ROADMAP_ALTERNATIVES_START_MARKER, CONST_ROADMAP_ALTERNATIVES_END_MARKER
    ) or (0, 0)

    assert (
        [marker for marker, _, _ in body_hash.block_marker_spans(body)],
        body[slice(*refine_bounds)],
        body[slice(*alternatives_bounds)],
    ) == (
        markers,
        refine,
        alternatives,
    )


_FINDING_TEXT = (
    f"{CONST_ROADMAP_FINDING_TEXT_START_MARKER}\n## Findings\nOld text.\n\n"
    f"{CONST_ROADMAP_FINDING_TEXT_END_MARKER}"
)
_NEW_FINDING_TEXT = (
    f"{CONST_ROADMAP_FINDING_TEXT_START_MARKER}\n## Findings\nNew text.\n\n"
    f"{CONST_ROADMAP_FINDING_TEXT_END_MARKER}"
)
_REFINE_BLOCK = (
    f"{CONST_ROADMAP_REFINE_START_MARKER}\n## Proposed design\nPlan.\n"
    f"{CONST_ROADMAP_REFINE_END_MARKER}"
)
_ALTERNATIVES_BLOCK = (
    f"{CONST_ROADMAP_ALTERNATIVES_START_MARKER}\nAlternatives check.\n"
    f"{CONST_ROADMAP_ALTERNATIVES_END_MARKER}"
)


def test_replace_marked_text_keeps_the_job_blocks_after_the_marker_pair() -> None:
    """The text between the marker pair is replaced and the job blocks after it stay."""
    body = f"{_FINDING_TEXT}\n\n{_REFINE_BLOCK}\n\n{_ALTERNATIVES_BLOCK}"

    assert body_hash.replace_marked_text(
        body,
        _NEW_FINDING_TEXT,
        start_marker=CONST_ROADMAP_FINDING_TEXT_START_MARKER,
        end_marker=CONST_ROADMAP_FINDING_TEXT_END_MARKER,
    ) == (f"{_NEW_FINDING_TEXT}\n\n{_REFINE_BLOCK}\n\n{_ALTERNATIVES_BLOCK}")


def test_replace_marked_text_cuts_an_unmarked_body_at_the_first_job_block() -> None:
    """A body with job blocks and no marker pair keeps the blocks from the first job block."""
    body = f"Old finding text.\n\n{_REFINE_BLOCK}\n\n{_ALTERNATIVES_BLOCK}"

    assert body_hash.replace_marked_text(
        body,
        _NEW_FINDING_TEXT,
        start_marker=CONST_ROADMAP_FINDING_TEXT_START_MARKER,
        end_marker=CONST_ROADMAP_FINDING_TEXT_END_MARKER,
    ) == (f"{_NEW_FINDING_TEXT}\n\n{_REFINE_BLOCK}\n\n{_ALTERNATIVES_BLOCK}")


def test_replace_marked_text_replaces_a_body_with_no_pair_and_no_job_block() -> None:
    """A body with no marker pair and no job block is replaced in full."""
    assert (
        body_hash.replace_marked_text(
            "Old finding text.",
            _NEW_FINDING_TEXT,
            start_marker=CONST_ROADMAP_FINDING_TEXT_START_MARKER,
            end_marker=CONST_ROADMAP_FINDING_TEXT_END_MARKER,
        )
        == _NEW_FINDING_TEXT
    )
