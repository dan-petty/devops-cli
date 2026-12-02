"""The plan reader reads the weakened checks of a plan (#3490): the `## Weakened checks` section of
`proposal.md`, the tests that its entries name, and the record at a commit of the repository.

Git runs for real on a repository in `tmp_path`.
"""

from __future__ import annotations

from datetime import UTC, datetime

import pytest

from devops_cli.roadmap.plan_read import (
    PlanReadError,
    read_change,
    weakened_checks,
)
from devops_cli.roadmap.stage.stage_change import StageProposal, WeakenedCheck, render_change
from tests.support.builders import make_stage_proposal

CREATED = datetime(2026, 11, 5, tzinfo=UTC).date()
ENTRY = "- **`tests/a.py::test_b`**: Stopped: a wrong version. Safeguard: `test_c` holds the claim."
SECOND = (
    "- **`tests/a.py::TestD.test_e` and `tests/f/g.py::test_h`**: Stopped: two old forms. "
    "Safeguard: Stopped: is no word of the form here."
)
PROPOSAL = (
    "# Proposal\n\n## Why\n\nWhy #1.\n\n## Weakened checks\n\n{section}\n\n## Feasibility\n\n- x\n"
)


def _proposal(*lines: str) -> str:
    return PROPOSAL.format(section="\n".join(lines))


def test_each_entry_of_the_section_reads_into_its_three_fields() -> None:
    assert weakened_checks(_proposal(ENTRY, SECOND)) == [
        WeakenedCheck(
            check="`tests/a.py::test_b`",
            stopped="a wrong version.",
            safeguard="`test_c` holds the claim.",
        ),
        WeakenedCheck(
            check="`tests/a.py::TestD.test_e` and `tests/f/g.py::test_h`",
            stopped="two old forms.",
            safeguard="Stopped: is no word of the form here.",
        ),
    ]


def test_a_plan_with_no_section_has_no_entry() -> None:
    assert weakened_checks("# Proposal\n\n## Why\n\nWhy #1.\n") == []


@pytest.mark.parametrize(
    "line",
    [
        "- **`tests/a.py::test_b`**: Stopped: a wrong version.",
        "- `tests/a.py::test_b`: Stopped: a wrong version. Safeguard: a new test.",
        "`tests/a.py::test_b` goes, with no bullet.",
        "- **`tests/a.py::test_b`**: Stopped: a wrong version. Safeguard:  ",
    ],
)
def test_a_line_in_another_form_is_refused_and_named(line: str) -> None:
    with pytest.raises(PlanReadError) as caught:
        weakened_checks(_proposal(ENTRY, line))

    assert (caught.value.path, line.strip() in caught.value.reason) == ("proposal.md", True)


def test_a_check_with_no_text_is_refused_and_is_no_validation_error() -> None:
    with pytest.raises(PlanReadError) as caught:
        weakened_checks(_proposal("- ** **: Stopped: a wrong version. Safeguard: a new test."))

    assert caught.value.path == "proposal.md"


def test_read_change_gives_the_entries_of_the_section() -> None:
    files = render_change("1-sample", make_stage_proposal(), {"comment-thread"}, created=CREATED)
    files["openspec/changes/1-sample/proposal.md"] = files[
        "openspec/changes/1-sample/proposal.md"
    ].replace("## Feasibility", f"## Weakened checks\n\n{ENTRY}\n\n## Feasibility")

    assert [entry.check for entry in read_change(files).weakened_checks] == ["`tests/a.py::test_b`"]


def test_read_change_refuses_a_section_in_another_form() -> None:
    files = render_change("1-sample", make_stage_proposal(), {"comment-thread"}, created=CREATED)
    files["openspec/changes/1-sample/proposal.md"] = files[
        "openspec/changes/1-sample/proposal.md"
    ].replace("## Feasibility", "## Weakened checks\n\nThe test goes.\n\n## Feasibility")

    with pytest.raises(PlanReadError) as caught:
        read_change(files)

    assert caught.value.path == "proposal.md"


def test_the_reply_schema_of_the_stage_model_does_not_show_the_field() -> None:
    """The stage job has no writer of the section, so a key in a reply would be lost."""
    assert "weakened_checks" not in StageProposal.model_json_schema()["properties"]
    assert make_stage_proposal().weakened_checks == []
