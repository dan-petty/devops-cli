"""Tests for the delivered-issue cue check of `devops docs check` (#4912)."""

from __future__ import annotations

from pathlib import Path

import pytest

from tests.support.fakes.process import ProcessAnswer, ProcessFake

_ACTIVE = "openspec/changes/4563-shared-github-budget/proposal.md"
_ACTIVE_2162 = "openspec/changes/2162-mutation-runs-decide-which-of-the/proposal.md"
_ARCHIVED_2162 = (
    "openspec/changes/archive/2026-12-03-2162-mutation-runs-decide-which-of-the/proposal.md"
)
_ARCHIVED_4563 = "openspec/changes/archive/2026-12-03-4563-shared-github-budget/proposal.md"
_ARCHIVED = "openspec/changes/archive/2026-10-23-1847-openspec-change-folders/proposal.md"
_ARCHIVED_RECORD = "openspec/changes/archive/2026-10-23-1847-openspec-change-folders/tasks.md"


def _write(root: Path, rel: str, content: str) -> Path:
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    return path


@pytest.mark.parametrize("cue", ["not implemented", "awaits #2162", "waits for #2162"])
def test_a_line_with_the_cue_fails(tmp_path: Path, cue: str) -> None:
    """A delivered issue beside the cue is a finding. The other tests give the other cues."""
    from devops_cli.docs.stale_issue import check_stale_issue_cues

    _write(tmp_path, "docs/TESTING.md", f"The row {cue} (#2162).\n")

    assert [d.message for d in check_stale_issue_cues(tmp_path, [_ARCHIVED_2162])] == [
        f'docs/TESTING.md:1: #2162 with "{cue}"'
    ]


def test_active_part_folder_gives_no_finding(tmp_path: Path) -> None:
    """An added active change folder is a plan or part delivery, so it flags no pending line."""
    from devops_cli.docs.stale_issue import check_stale_issue_cues

    _write(tmp_path, "docs/CLUSTER.md", "once #4563 lands\n")

    assert check_stale_issue_cues(tmp_path, [_ACTIVE]) == []


def test_archive_folder_and_pending_cue_fails(tmp_path: Path) -> None:
    """An archived change folder on a line with a pending cue fails with its file, line, issue, and cue."""
    from devops_cli.docs.stale_issue import check_stale_issue_cues

    _write(tmp_path, "docs/CLUSTER.md", "until #4563 lands\n")

    assert [d.message for d in check_stale_issue_cues(tmp_path, [_ARCHIVED_4563])] == [
        'docs/CLUSTER.md:1: #4563 with "until"'
    ]


def test_archived_change_folder_counts(tmp_path: Path) -> None:
    """An added path of the archive names the issue of its folder, not the year of the date."""
    from devops_cli.docs.stale_issue import check_stale_issue_cues

    _write(tmp_path, "k8s/README.md", "Line one.\ntracked in #1847\n")

    assert [d.message for d in check_stale_issue_cues(tmp_path, [_ARCHIVED])] == [
        'k8s/README.md:2: #1847 with "tracked in #1847"'
    ]


def test_archived_change_folder_does_not_deliver_the_year(tmp_path: Path) -> None:
    """The year of the archive date is no issue number."""
    from devops_cli.docs.stale_issue import check_stale_issue_cues

    _write(tmp_path, "k8s/README.md", "tracked in #2026\n")

    assert check_stale_issue_cues(tmp_path, [_ARCHIVED]) == []


def test_record_and_superseded_adr_are_skipped(tmp_path: Path) -> None:
    """A record and a superseded ADR name issues on purpose, so the check leaves them out."""
    from devops_cli.docs.stale_issue import check_stale_issue_cues

    _write(tmp_path, _ARCHIVED_RECORD, "Not yet (#1847)\n")
    _write(
        tmp_path,
        "docs/adr/0002-roadmap-jobs-act-as-a-machine-account.md",
        "---\nstatus: superseded\nsuperseded-by: ['0015']\n---\n\n"
        "# Roadmap jobs act as a machine account\n\nNot yet (#1847)\n",
    )

    assert check_stale_issue_cues(tmp_path, [_ARCHIVED_RECORD]) == []


def test_another_issue_number_passes(tmp_path: Path) -> None:
    """A line that names an issue that the branch does not deliver is no finding."""
    from devops_cli.docs.stale_issue import check_stale_issue_cues

    _write(tmp_path, "docs/TESTING.md", "Not yet (#9999)\n")

    assert check_stale_issue_cues(tmp_path, [_ARCHIVED_2162]) == []


def test_no_added_change_folder_reports_nothing(tmp_path: Path) -> None:
    """A branch that adds no change folder delivers no issue, so the check reads no document."""
    from devops_cli.docs.stale_issue import check_stale_issue_cues

    _write(tmp_path, "docs/TESTING.md", "Not yet (#2174)\n")

    assert check_stale_issue_cues(tmp_path, []) == []


def test_line_with_no_pending_cue_passes(tmp_path: Path) -> None:
    """A delivered issue on a line with no pending cue is no finding."""
    from devops_cli.docs.stale_issue import check_stale_issue_cues

    _write(tmp_path, "docs/TESTING.md", "Delivered in #2162.\n")

    assert check_stale_issue_cues(tmp_path, [_ARCHIVED_2162]) == []


def test_generated_document_and_adr_in_force_are_scanned(tmp_path: Path) -> None:
    """A generated document and an ADR in force are scanned, and a tool-owned spec is not."""
    from devops_cli.docs.stale_issue import check_stale_issue_cues

    _write(tmp_path, "docs/CLI_REFERENCE.md", "# Commands\n\nNot yet (#2162)\n")
    _write(
        tmp_path,
        "docs/adr/0003-a-record-in-force.md",
        "---\nstatus: accepted\n---\n\n# A record in force\n\nNot yet (#2162)\n",
    )
    _write(tmp_path, "openspec/specs/docs-reference-checks/spec.md", "Not yet (#2162)\n")

    assert [d.message for d in check_stale_issue_cues(tmp_path, [_ARCHIVED_2162])] == [
        'docs/CLI_REFERENCE.md:3: #2162 with "not yet"',
        'docs/adr/0003-a-record-in-force.md:7: #2162 with "not yet"',
    ]


def test_no_request_to_github(tmp_path: Path, process_fake: ProcessFake) -> None:
    """The added paths come from one local git diff, and the check sends no other request."""
    from devops_cli.docs.stale_issue import added_change_folder_paths

    process_fake.answer(
        lambda call: "diff" in call.argv,
        ProcessAnswer(returncode=0, stdout=f"{_ACTIVE_2162}\n{_ARCHIVED}\n"),
    )

    assert added_change_folder_paths(tmp_path) == [_ACTIVE_2162, _ARCHIVED]
    assert [call.argv for call in process_fake.calls] == [
        (
            "git",
            "-C",
            str(tmp_path),
            "diff",
            "--name-only",
            "--diff-filter=AR",
            "origin/main...HEAD",
            "--",
            "openspec/changes",
        )
    ]
    assert process_fake.calls[0].local_read is True


def test_git_diff_failure_raises_git_operation_error(
    tmp_path: Path, process_fake: ProcessFake
) -> None:
    """A failed diff stops the check with the reason of git, and the check fetches nothing."""
    from devops_cli.docs.stale_issue import added_change_folder_paths
    from devops_cli.exceptions import GitOperationError

    process_fake.answer(
        lambda call: "diff" in call.argv,
        ProcessAnswer(returncode=128, stderr="fatal: bad revision 'origin/main...HEAD'"),
    )

    with pytest.raises(GitOperationError, match="bad revision"):
        added_change_folder_paths(tmp_path)
    assert len(process_fake.calls) == 1


def test_cue_list_reports_the_census_lines_and_no_prose(tmp_path: Path) -> None:
    """The cue list reports the census cue lines, and no prose line or other issue number."""
    from devops_cli.docs.stale_issue import check_stale_issue_cues

    delivered = [
        f"openspec/changes/archive/2026-12-03-{issue}-census/proposal.md"
        for issue in (1562, 1721, 1723, 2174)
    ]
    _write(
        tmp_path,
        "docs/TESTING.md",
        "once #1562 is reverted\n"
        "until #1721 and #1723 scoped them\n"
        "Not yet (#2174)\n"
        "The draft stays open until a person reviews it.\n"
        "Not yet decided.\n"
        "Not yet (#9999)\n"
        "Delivered in #1562.\n",
    )

    assert [d.message for d in check_stale_issue_cues(tmp_path, delivered)] == [
        'docs/TESTING.md:1: #1562 with "once"',
        'docs/TESTING.md:2: #1721 with "until"',
        'docs/TESTING.md:2: #1723 with "until"',
        'docs/TESTING.md:3: #2174 with "not yet"',
    ]


def test_check_docs_reports_the_stale_issue_cue(tmp_path: Path, process_fake: ProcessFake) -> None:
    """The docs row reports a delivered issue that a document still names as pending."""
    from devops_cli.docs.generator import DocGenerator

    _write(tmp_path, "pyproject.toml", "[project]\nname = 'sample'\n")
    _write(tmp_path, "docs/TESTING.md", "Not yet (#2162)\n")
    process_fake.answer(
        lambda call: "git" in call.argv and "diff" in call.argv,
        ProcessAnswer(returncode=0, stdout=f"{_ARCHIVED_2162}\n"),
    )

    ok, errors = DocGenerator(tmp_path).check_docs(
        tmp_path, docs={}, check_argv=False, check_paths=True
    )

    assert (ok, [error.message for error in errors if "docs/TESTING.md:1" in error.message]) == (
        False,
        ['docs/TESTING.md:1: #2162 with "not yet"'],
    )


def test_cue_in_another_sentence_gives_no_finding(tmp_path: Path) -> None:
    """A pending cue in another sentence on the same line gives no finding (#8189)."""
    from devops_cli.docs.stale_issue import check_stale_issue_cues

    _write(
        tmp_path,
        "docs/TESTING.md",
        "The plan landed (#2162). The row waits until a person stops it.\n",
    )

    assert check_stale_issue_cues(tmp_path, [_ARCHIVED_2162]) == []


def test_cue_in_the_issue_sentence_gives_a_finding(tmp_path: Path) -> None:
    """A pending cue in the same sentence as the delivered issue still gives one finding (#8189)."""
    from devops_cli.docs.stale_issue import check_stale_issue_cues

    _write(tmp_path, "docs/TESTING.md", "The row waits until a person stops it (#2162).\n")

    assert len(check_stale_issue_cues(tmp_path, [_ARCHIVED_2162])) == 1


def test_the_finding_names_the_issue_and_the_cue(tmp_path: Path) -> None:
    """A finding names the issue and cue, while dotted tokens do not split a sentence (#8189)."""
    from devops_cli.docs.stale_issue import check_stale_issue_cues

    _write(
        tmp_path,
        "docs/TESTING.md",
        "See v0.279.4 e.g. the row waits until a person stops it (#2162).\n",
    )

    assert [d.message for d in check_stale_issue_cues(tmp_path, [_ARCHIVED_2162])] == [
        'docs/TESTING.md:1: #2162 with "until"'
    ]


def test_adr_with_status_history_entry_for_issue_allows_frozen_body_cue(tmp_path: Path) -> None:
    """An accepted ADR whose immutable body names a delivered issue passes once Status History
    records that the fact is out of date (#3066)."""
    from devops_cli.docs.stale_issue import check_stale_issue_cues

    _write(
        tmp_path,
        "docs/adr/0028-sample.md",
        "---\nstatus: accepted\n---\n\n# Sample ADR\n\n"
        "- #2162 parks a change until baseline passes.\n\n"
        "## Status History\n\n"
        "2026-12-05: Fact out of date: #2162 landed (#2162).\n",
    )

    assert check_stale_issue_cues(tmp_path, [_ARCHIVED_2162]) == []


def test_adr_with_unrelated_status_history_still_fails_body_cue(tmp_path: Path) -> None:
    """A Status History section that does not record the delivered issue still flags the body
    cue (#3066)."""
    from devops_cli.docs.stale_issue import check_stale_issue_cues

    _write(
        tmp_path,
        "docs/adr/0028-sample.md",
        "---\nstatus: accepted\n---\n\n# Sample ADR\n\n"
        "- #2162 parks a change until baseline passes.\n\n"
        "## Status History\n\n"
        "2026-12-01: Fact out of date: #9999 changed something else (#9999).\n",
    )

    assert [d.message for d in check_stale_issue_cues(tmp_path, [_ARCHIVED_2162])] == [
        'docs/adr/0028-sample.md:7: #2162 with "until"'
    ]
