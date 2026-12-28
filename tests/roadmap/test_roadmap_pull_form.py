"""The body of a pull request that the jobs write, the plan form, and the rules of the summary of
an issue title (#3198, #3314, #8045).

`roadmap/pull_form.py` holds them and cuts no text. `devops pr describe` builds a body with it
(`tests/commands/test_pr_describe.py`), and `devops pr create` checks a plan body with it
(`tests/commands/test_pr_form_check.py`).
"""

from __future__ import annotations

import re

import pytest
from pydantic import BaseModel
from pydantic import ValidationError as ModelValidationError

from devops_cli.exceptions import ValidationError
from devops_cli.github.client import PullRequestFile
from devops_cli.lang import MESSAGES
from devops_cli.roadmap import grounding, pull_form
from devops_cli.roadmap.pull_form import (
    BODY_MAX_CHARS,
    PLACEHOLDER_ERROR_TYPE,
    SUMMARY_MAX_CHARS,
    ReplyText,
    build_body,
    build_plan_body,
    is_placeholder,
    plan_body_problems,
    plan_body_room,
    refs_footer_problems,
    summary_length,
    summary_problems,
)

CHANGE = "openspec/changes/archive/2026-11-02-3198-pull-request-form-check"
WHY = "A title or a body that breaks the form of the project reads as broken after the merge."
ATTRIBUTION = (
    "Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>",
    "Claude-Session: https://claude.ai/code/session_example",
)


# ── The summary of an issue title ─────────────────────────────────────────────


def test_the_summary_limit_counts_utf16_units() -> None:
    """An emoji is two units, so 31 emoji are 62 units, and a lone surrogate, which a byte that
    is no UTF-8 gives in argv, is one (#3249)."""
    fits = chr(0x1F600) * (SUMMARY_MAX_CHARS // 2)
    (problem,) = summary_problems(chr(0x20000) * (SUMMARY_MAX_CHARS // 2 + 1))

    assert (summary_problems(fits), summary_length("a\udcff")) == ([], 2)
    assert f"The summary has {SUMMARY_MAX_CHARS + 2} characters" in problem


@pytest.mark.parametrize(
    ("summary", "fragment"),
    [
        ("a" * (SUMMARY_MAX_CHARS + 1), f"The limit is {SUMMARY_MAX_CHARS}"),
        ("build the whole thing and...", "ends with `...`"),
        ("build the whole thing and\u2026", "ends with `...`"),
        ("Placeholder.", "is a placeholder"),
        ("plan #2950 plan alternatives coverage telemetry", "repeats the word `plan`"),
        ("plan #2950: Plan alternatives coverage", "repeats the word `plan`"),
        ("plan #2950 Add coverage for #2950", "repeats the issue number `#2950`"),
    ],
)
def test_a_summary_that_breaks_a_rule_names_the_problem(summary: str, fragment: str) -> None:
    (problem,) = summary_problems(summary)

    assert fragment in problem


@pytest.mark.parametrize(
    "summary",
    [
        "keep a label",
        "plan #3200 Refuse placeholder and cut plan text",
        "handle #12 and #13 together",
        "plan #2950 add #29501",
    ],
)
def test_a_real_summary_has_no_problem(summary: str) -> None:
    assert summary_problems(summary) == []


# ── Placeholders ──────────────────────────────────────────────────────────────


FILLER_REFUSAL = "Not yet: I need to inspect the repository first."


@pytest.mark.parametrize(
    "text",
    [
        "x",
        " X. ",
        "y",
        "placeholder",
        "`TBD`",
        "N/A",
        "Lorem ipsum",
        "none",
        "probe",
        "__PROBE__",
        FILLER_REFUSAL,
        "not yet:",
        # The stub texts that the census of 2026-11-11 found in refine sections (#4799).
        "ignore",
        "Pending",
        "draft",
        "temporary",
        "Placeholder not final.",
        # A stub of one more word (#12038).
        "Placeholder reason.",
        "Placeholder evidence.",
        "Placeholder with different words.",
        "  - PLACEHOLDER value.",
        "TODO: run the script",
    ],
)
def test_a_stand_in_text_is_a_placeholder(text: str) -> None:
    assert is_placeholder(text)


@pytest.mark.parametrize(
    "text",
    [
        "keep a label",
        "x-ray the cache",
        "a title",
        "The probe shows the path",
        "Not yet released",
        "Draft the release notes",
        "Ignore the pending items",
        "The placeholder is not final",
        "The placeholder of the template stays in the body.",
        "None of the tests pass.",
        "Test results show a pass.",
        # A first word of `_PLACEHOLDERS` that opens a real text (#12038).
        "- [x] The test passes.",
        "`x` is None when the file is empty",
        "Y axis has no unit",
        "N/A: the change adds no tool",
        "bar chart loses its labels",
    ],
)
def test_a_real_text_is_no_placeholder(text: str) -> None:
    assert not is_placeholder(text)


class _Reply(BaseModel):
    answer: ReplyText


@pytest.mark.parametrize("text", ["x", "probe", "__PROBE__", FILLER_REFUSAL, "Placeholder reason."])
def test_reply_text_refuses_a_placeholder_with_its_error_type(text: str) -> None:
    with pytest.raises(ModelValidationError) as raised:
        _Reply(answer=text)
    assert [error["type"] for error in raised.value.errors()] == [PLACEHOLDER_ERROR_TYPE]


@pytest.mark.parametrize("text", ["", "Pydantic covers the schema check."])
def test_reply_text_keeps_a_blank_text_and_a_real_sentence(text: str) -> None:
    assert _Reply(answer=text).answer == text


# ── The delivery body ─────────────────────────────────────────────────────────


def test_the_body_is_the_text_closes_change_and_the_attribution() -> None:
    body = build_body(why=WHY, issue=3198, change=CHANGE, attribution=ATTRIBUTION)
    assert body == (
        f"{WHY}\n\nCloses #3198\n\nChange: `{CHANGE}/`\n\n{ATTRIBUTION[0]}\n\n{ATTRIBUTION[1]}"
    )


def test_a_body_with_no_change_folder_has_no_change_line() -> None:
    assert build_body(why=WHY, issue=3198, change=None) == f"{WHY}\n\nCloses #3198"


@pytest.mark.parametrize(
    ("why", "attribution"),
    [(f"{WHY} This fixes #1.", ()), (WHY, ("Resolves: other/repo#9",))],
)
def test_a_text_that_closes_another_issue_is_refused(
    why: str, attribution: tuple[str, ...]
) -> None:
    """A model can write the why and the attribution, and the merge would close the issue."""
    with pytest.raises(ValidationError, match="closes 2 issues"):
        build_body(why=why, issue=3198, change=CHANGE, attribution=attribution)


# ── The plan body ─────────────────────────────────────────────────────────────

PLAN_CHANGE = "openspec/changes/3215-pull-form-in-jobs"


def _lengths(problems: list[str]) -> list[str]:
    """The lengths that the problems of the body limit name, as texts."""
    return [n for p in problems for n in re.findall(r"has (\d+) characters\.", p)]


def test_the_plan_body_is_plans_the_text_and_change() -> None:
    body = build_plan_body(why=WHY, issue=3215, change=PLAN_CHANGE)

    assert body == f"{WHY}\n\nPlans #3215\n\nChange: `{PLAN_CHANGE}/`"
    assert plan_body_problems(body, 3215) == []


def test_a_plan_text_that_marks_a_breaking_change_is_accepted() -> None:
    """The project marks a breaking change with a `!` or a `BREAKING CHANGE:` footer
    (`CONTRIBUTING.md`, `commit-message-form`), so no repository refuses the words (#7921)."""
    why = f"{WHY} BREAKING CHANGE: a caller must pass the new required input."

    body = build_plan_body(why=why, issue=3215, change=PLAN_CHANGE)

    assert (why in body, plan_body_problems(body, 3215)) == (True, [])


def test_a_placeholder_plan_text_is_refused() -> None:
    with pytest.raises(ValidationError, match="placeholder"):
        build_plan_body(why="placeholder", issue=3215, change=PLAN_CHANGE)


def test_a_short_plan_text_is_refused() -> None:
    with pytest.raises(ValidationError, match="characters"):
        build_plan_body(why="Short.", issue=3215, change=PLAN_CHANGE)


def test_a_plan_text_that_closes_an_issue_is_refused() -> None:
    with pytest.raises(ValidationError, match="closes no issue"):
        build_plan_body(why=f"{WHY} This closes #7.", issue=3215, change=PLAN_CHANGE)


def test_a_plan_text_over_the_limit_is_refused_and_not_cut() -> None:
    with pytest.raises(ValidationError, match="Shorten the text above `Plans`"):
        build_plan_body(why="A reason that is long. " * 50, issue=3215, change=PLAN_CHANGE)


def test_the_room_of_a_plan_text_is_the_body_limit() -> None:
    """`plan_body_room` is `BODY_MAX_CHARS`: the limit measures the text above `Plans`, so the
    `Plans` line and the `Change:` line leave the room of the text whole (#6633)."""
    assert plan_body_room(3215, PLAN_CHANGE) == BODY_MAX_CHARS
    at_limit = build_plan_body(why="a" * BODY_MAX_CHARS, issue=3215, change=PLAN_CHANGE)
    assert plan_body_problems(at_limit, issue=3215) == []

    with pytest.raises(ValidationError, match="Shorten the text above `Plans`"):
        build_plan_body(why="a" * (BODY_MAX_CHARS + 1), issue=3215, change=PLAN_CHANGE)


@pytest.mark.parametrize(("length", "problems"), [(1000, []), (1001, ["1001"])])
def test_a_plan_body_that_starts_with_a_blank_line_gets_one_measure(
    length: int, problems: list[str]
) -> None:
    """The plan form check and the plan check measure the text above `Plans`, with the whitespace
    at its two ends removed (#6735)."""
    text = "a" * length
    body = f"\n{text}\n\nPlans #3215\n\nChange: `{PLAN_CHANGE}/`"

    assert pull_form.measured_body_text(body, "Plans") == text
    assert _lengths(pull_form.plan_body_problems(body, 3215)) == problems


@pytest.mark.parametrize("plans", ["Plans #3215 ", " Plans #3215", "\tPlans #3215\t"])
def test_a_marker_line_with_whitespace_at_its_ends_is_the_marker_line(plans: str) -> None:
    """The form check takes a `Plans` line with whitespace at its ends as the line, by the rule
    that ends the measured text, so a text at the limit has no problem (#6735)."""
    text = "a" * BODY_MAX_CHARS
    body = f"{text}\n\n{plans}\n\nChange: `{PLAN_CHANGE}/`"

    assert pull_form.measured_body_text(body, "Plans") == text
    assert plan_body_problems(body, 3215) == []


def test_a_padded_marker_line_above_the_marker_line_is_a_second_marker_line() -> None:
    """A padded `Plans` line ends the measured text, so the form check counts it as a line too,
    and the text below it cannot pass the limit unmeasured (#6735)."""
    change = f"Change: `{PLAN_CHANGE}/`"
    body = f"{'a' * 58}\nPlans #3215 \n{'b' * 2000}\n\nPlans #3215\n\n{change}"

    assert len(pull_form.measured_body_text(body, "Plans")) == 58
    assert plan_body_problems(body, 3215) == [MESSAGES.pr.form_plans_missing.format(issue=3215)]


@pytest.mark.parametrize(
    ("plans", "taken"),
    [
        ("Plans #3215", True),
        ("Plans #3215 ", True),
        ("\tPlans #3215", True),
        ("Plans #\uff13\uff12\uff11\uff15", False),
        ("Plans #3215.", False),
    ],
)
def test_each_reader_of_a_plan_body_takes_the_plans_line_by_one_rule(
    plans: str, taken: bool
) -> None:
    """The plan form check, the grounding of a plan and the measure take the
    `Plans` line by one rule, so they cannot disagree on the line of one body (#6735). A digit
    that is not ASCII names no issue: GitHub links no such reference."""
    text = "a" * 100
    body = f"{text}\n\n{plans}\n\nChange: `{PLAN_CHANGE}/`"
    files = [PullRequestFile(filename=f"{PLAN_CHANGE}/proposal.md", status="added")]
    changed = grounding.ChangedFilesRead(files, truncated=False)

    assert (
        MESSAGES.pr.form_plans_missing.format(issue=3215)
        not in pull_form.plan_body_problems(body, 3215),
        grounding.plan_blockers(1, 3215, body, changed, "main") == [],
        pull_form.measured_body_text(body, "Plans") == text,
    ) == (taken, taken, taken)


def test_a_short_plan_text_names_plans_and_where_the_text_goes() -> None:
    body = f"Short.\n\nPlans #3215\n\nChange: `{PLAN_CHANGE}/`"

    (problem,) = plan_body_problems(body, 3215)

    assert ("Plans" in problem, "above" in problem, "20" in problem) == (True, True, True)


# ── The Refs footer of the final paragraph (#9517) ────────────────────────────


def test_a_refs_footer_of_the_final_paragraph_is_a_problem() -> None:
    """release-please writes a `Refs #` line of the final paragraph as a closing reference in the
    body of the release pull request, and GitHub closes that issue when it merges (#9517)."""
    body = f"{WHY}\n\nCloses #704\n\nRefs #123"

    (problem,) = refs_footer_problems(body)

    assert ("Refs #123" in problem, "closing reference" in problem) == (True, True)


def test_a_refs_footer_above_the_final_paragraph_is_no_problem() -> None:
    """A `Refs #` line outside the final paragraph gives no reference at the release."""
    body = f"{WHY}\n\nRefs #123\n\nCloses #704"

    assert refs_footer_problems(body) == []


def test_a_final_paragraph_that_closes_an_issue_is_no_problem() -> None:
    assert refs_footer_problems(f"{WHY}\n\nCloses #123") == []


def test_each_refs_footer_line_of_the_final_paragraph_is_a_problem() -> None:
    body = f"{WHY}\n\nCloses #704\n\nRefs #123\nrefs #456"

    assert len(refs_footer_problems(body)) == 2


@pytest.mark.parametrize("line", ["Refs #<n>", "References #123", "See #123"])
def test_a_final_paragraph_with_no_refs_footer_is_no_problem(line: str) -> None:
    assert refs_footer_problems(f"{WHY}\n\n{line}") == []


def test_a_body_of_one_paragraph_is_its_own_final_paragraph() -> None:
    (problem,) = refs_footer_problems("Refs #123")

    assert "Refs #123" in problem
