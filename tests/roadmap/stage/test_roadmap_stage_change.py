"""`devops roadmap stage`: the helpers of `stage_change.py` that other jobs read (#3224)."""

from __future__ import annotations

from devops_cli.roadmap.stage.stage_change import issue_dependencies

ISSUE_ENTRY = "#3201: the check command"
OVERLAP_ENTRY = "an open pull request changes src/devops_cli/roadmap/stage/stage_probe.py"
OTHER_ENTRY = "a metric name and its other files"


def test_the_issue_form_gives_its_number() -> None:
    assert issue_dependencies([ISSUE_ENTRY, OVERLAP_ENTRY]) == [3201]


def test_an_entry_with_no_issue_form_is_skipped() -> None:
    assert issue_dependencies([OTHER_ENTRY]) == []
