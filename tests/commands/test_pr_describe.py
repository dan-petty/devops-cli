"""`devops pr describe`: the title and the body of the pull request that delivers an issue (#3198).

No case reaches GitHub or runs `gh`: the issue is in the in-memory roadmap, and the checkout is a
temporary directory.
"""

from __future__ import annotations

from datetime import date
from pathlib import Path
from typing import Any

import pytest
from typer.testing import CliRunner

from devops_cli.commands.pr import app
from devops_cli.dry_run.state import set_dry_run
from devops_cli.roadmap.stores.store import ItemField
from tests.support.fakes.roadmap_store import InMemoryRoadmapStore

REPO = "example/roadmap"
ISSUE_TITLE = "feat(pr): build and check the title and body of a pull request"
SLUG = "pull-request-form-check"
WHY = "A title or a body that breaks the form of the project reads as broken after the merge."
PROPOSAL = f"# Proposal\n\n## Why\n\n{WHY}\n\n## What Changes\n\n- A command.\n"


@pytest.fixture
def runner() -> CliRunner:
    return CliRunner()


@pytest.fixture
def issue(roadmap_store: InMemoryRoadmapStore) -> int:
    """Issue 1 of the in-memory repository, an item titled `ISSUE_TITLE`."""
    return roadmap_store.seed_issue(
        ISSUE_TITLE, fields={ItemField.STATUS: "New", ItemField.PRIORITY: "P1-High"}
    )


@pytest.fixture
def checkout(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A checkout with the active change folder of issue 1."""
    (tmp_path / ".git").mkdir()
    folder = tmp_path / "openspec" / "changes" / f"1-{SLUG}"
    folder.mkdir(parents=True)
    (folder / "proposal.md").write_text(PROPOSAL, encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    return tmp_path


def _describe(runner: CliRunner, *args: str) -> Any:
    return runner.invoke(app, ["describe", "1", "--repo", REPO, *args])


def _archive(checkout: Path, *, name: str = f"2026-11-02-1-{SLUG}") -> None:
    changes = checkout / "openspec" / "changes"
    (changes / "archive").mkdir()
    (changes / f"1-{SLUG}").rename(changes / "archive" / name)


@pytest.mark.usefixtures("issue", "checkout")
def test_it_prints_the_title_then_the_body_built_from_the_change_folder(
    runner: CliRunner,
) -> None:
    result = _describe(runner, "--summary", "build the form of a pull request")
    today = date.today().isoformat()
    assert (result.exit_code, result.stdout) == (
        0,
        "feat(pr): build the form of a pull request\n\n"
        f"{WHY}\n\nCloses #1\n\n"
        f"Change: `openspec/changes/archive/{today}-1-{SLUG}/`\n",
    )


@pytest.mark.usefixtures("issue")
def test_an_archived_change_names_its_own_folder_and_gets_no_warning(
    runner: CliRunner, checkout: Path
) -> None:
    _archive(checkout)
    result = _describe(runner, "--summary", "build the form of a pull request")
    assert (
        result.exit_code,
        f"Change: `openspec/changes/archive/2026-11-02-1-{SLUG}/`" in result.stdout,
        result.stderr,
    ) == (0, True, "")


@pytest.mark.usefixtures("issue", "checkout")
def test_a_change_that_is_not_archived_says_that_its_date_is_today(runner: CliRunner) -> None:
    result = _describe(runner, "--summary", "build the form of a pull request")
    assert (result.exit_code, date.today().isoformat() in result.stderr) == (0, True)


@pytest.mark.usefixtures("issue", "checkout")
def test_the_attribution_lines_come_after_the_change_line(runner: CliRunner) -> None:
    result = _describe(
        runner,
        "--summary",
        "build the form of a pull request",
        "--attribution",
        "Co-Authored-By: Claude <noreply@anthropic.com>",
        "--attribution",
        "Claude-Session: https://claude.ai/code/session_example",
    )
    assert result.stdout.endswith(
        "/`\n\nCo-Authored-By: Claude <noreply@anthropic.com>\n\n"
        "Claude-Session: https://claude.ai/code/session_example\n"
    )


@pytest.mark.usefixtures("issue", "checkout")
def test_the_why_option_replaces_the_why_of_the_proposal(runner: CliRunner) -> None:
    result = _describe(
        runner, "--summary", "build the form of a pull request", "--why", "A shorter reason, here."
    )
    assert (result.exit_code, "\n\nA shorter reason, here.\n\nCloses #1" in result.stdout) == (
        0,
        True,
    )


@pytest.mark.usefixtures("issue", "checkout")
def test_a_summary_that_gives_a_title_over_72_characters_is_refused_and_nothing_is_printed(
    runner: CliRunner,
) -> None:
    result = _describe(runner, "--summary", "build the form of a pull request " * 3)
    assert (result.exit_code, result.stdout, "at most 72 characters" in result.stderr) == (
        1,
        "",
        True,
    )


@pytest.mark.usefixtures("issue")
def test_a_proposal_with_no_why_is_refused(runner: CliRunner, checkout: Path) -> None:
    proposal = checkout / "openspec" / "changes" / f"1-{SLUG}" / "proposal.md"
    proposal.write_text("# Proposal\n\n## What Changes\n\n- A command.\n", encoding="utf-8")
    result = _describe(runner, "--summary", "build the form of a pull request")
    assert (result.exit_code, "has no section `Why`" in result.stderr) == (1, True)


@pytest.mark.parametrize(
    ("raw_why", "expected_why"),
    [
        ("This change sets the overhead and closes #1.", "This change sets the overhead."),
        ("A bug stopped pr describe. Closes #1.", "A bug stopped pr describe."),
        ("Closes #1. A bug stopped pr describe.", "A bug stopped pr describe."),
        ("Fixes: #1. A bug stopped pr describe.", "A bug stopped pr describe."),
    ],
)
@pytest.mark.usefixtures("issue")
def test_a_why_closing_the_delivered_issue_is_dropped(
    runner: CliRunner, checkout: Path, raw_why: str, expected_why: str
) -> None:
    """`devops pr describe` drops closing clauses targeting the delivered issue (#5398)."""
    proposal = checkout / "openspec" / "changes" / f"1-{SLUG}" / "proposal.md"
    proposal.write_text(f"# Proposal\n\n## Why\n\n{raw_why}\n", encoding="utf-8")
    _archive(checkout)
    result = _describe(runner, "--summary", "build the form of a pull request")

    assert (result.exit_code, result.stderr) == (0, "")
    assert f"\n\n{expected_why}\n\nCloses #1\n" in result.stdout
    assert result.stdout.count("Closes #1") == 1


@pytest.mark.parametrize(
    "bad_why",
    [
        "This closes #7 for good.",
        "This fixes #9999 and closes #1.",
    ],
)
@pytest.mark.usefixtures("issue")
def test_a_why_with_a_closing_keyword_is_refused(
    runner: CliRunner, checkout: Path, bad_why: str
) -> None:
    proposal = checkout / "openspec" / "changes" / f"1-{SLUG}" / "proposal.md"
    proposal.write_text(f"# Proposal\n\n## Why\n\n{bad_why}\n", encoding="utf-8")
    result = _describe(runner, "--summary", "build the form of a pull request")
    assert (result.exit_code, "closing keyword" in result.stderr) == (1, True)


@pytest.mark.usefixtures("issue")
def test_a_why_with_only_delivered_closing_clause_is_refused_as_empty(
    runner: CliRunner, checkout: Path
) -> None:
    proposal = checkout / "openspec" / "changes" / f"1-{SLUG}" / "proposal.md"
    proposal.write_text("# Proposal\n\n## Why\n\nCloses #1.\n", encoding="utf-8")
    result = _describe(runner, "--summary", "build the form of a pull request")
    assert (result.exit_code, "has no section `Why`" in result.stderr) == (1, True)


@pytest.mark.usefixtures("issue", "checkout")
def test_an_issue_with_no_change_folder_is_refused(runner: CliRunner, checkout: Path) -> None:
    (checkout / "openspec" / "changes" / f"1-{SLUG}" / "proposal.md").unlink()
    (checkout / "openspec" / "changes" / f"1-{SLUG}").rmdir()
    result = _describe(runner, "--summary", "build the form of a pull request")
    assert (result.exit_code, "No change folder for issue #1" in result.stderr) == (1, True)


@pytest.mark.usefixtures("roadmap_store", "checkout")
def test_a_number_that_is_no_item_is_refused(runner: CliRunner) -> None:
    result = _describe(runner, "--summary", "build the form of a pull request")
    assert (result.exit_code, "Issue #1 is no item of the roadmap" in result.stderr) == (1, True)


@pytest.mark.usefixtures("issue", "checkout")
def test_it_never_ends_a_text_with_an_ellipsis(runner: CliRunner) -> None:
    result = _describe(runner, "--summary", "build the form of a pull request")
    assert "..." not in result.stdout


def test_a_dry_run_lists_the_read_of_the_issue_and_opens_no_store(
    runner: CliRunner, roadmap_store_repos: list[str]
) -> None:
    set_dry_run(True)
    result = _describe(runner, "--summary", "build the form of a pull request")
    assert (result.exit_code, roadmap_store_repos) == (0, [])
    assert f"repos/{REPO}/issues/1" in result.stdout


def test_branch_infers_missing_issue_and_writes_stderr(
    runner: CliRunner, checkout: Path, process_fake: Any
) -> None:
    """When `<issue>` is omitted on `<type>/<issue>-<slug>`, `pr describe` infers it and notes stderr (#5454)."""
    del checkout
    from tests.support.fakes.process import ProcessAnswer

    process_fake.answer(
        ["git", "branch", "--show-current"], ProcessAnswer(stdout="fix/123-some-slug\n")
    )
    set_dry_run(True)
    result = runner.invoke(app, ["describe", "--repo", REPO, "--summary", "x", "--dry-run"])
    assert (
        result.exit_code,
        f"repos/{REPO}/issues/123" in result.stdout,
        "Issue: #123 (from the branch name)" in result.stderr,
    ) == (0, True, True)


def test_given_issue_argument_wins_over_branch_number(
    runner: CliRunner, checkout: Path, process_fake: Any
) -> None:
    """An explicit `<issue>` argument wins over the branch issue and prints no branch note (#5454)."""
    del checkout
    from tests.support.fakes.process import ProcessAnswer

    process_fake.answer(
        ["git", "branch", "--show-current"], ProcessAnswer(stdout="fix/123-some-slug\n")
    )
    set_dry_run(True)
    result = runner.invoke(app, ["describe", "456", "--repo", REPO, "--summary", "x", "--dry-run"])
    assert (
        result.exit_code,
        f"repos/{REPO}/issues/456" in result.stdout,
        "from the branch name" in result.stderr,
    ) == (0, True, False)


def test_other_branch_keeps_missing_argument_error(
    runner: CliRunner, checkout: Path, process_fake: Any
) -> None:
    """Branches outside `<type>/<issue>-<slug>` keep the `Missing argument` error (#5454)."""
    del checkout
    from tests.support.fakes.process import ProcessAnswer

    process_fake.answer(["git", "branch", "--show-current"], ProcessAnswer(stdout="wip-123\n"))
    result = runner.invoke(app, ["describe", "--repo", REPO, "--summary", "x", "--dry-run"])
    assert (result.exit_code, "Missing argument" in result.stderr) == (2, True)


@pytest.mark.usefixtures("issue", "checkout")
def test_json_format_outputs_title_and_body_and_plain_stays_unchanged(
    runner: CliRunner,
) -> None:
    """`--format json` writes `{"title", "body"}` and plain output stays unlabeled (#5454)."""
    import json

    plain = _describe(runner, "--summary", "build the form of a pull request")
    json_res = _describe(
        runner, "--summary", "build the form of a pull request", "--format", "json"
    )
    assert (plain.exit_code, json_res.exit_code) == (0, 0)
    assert "title:" not in plain.stdout.lower()
    assert "body:" not in plain.stdout.lower()
    payload = json.loads(json_res.stdout)
    assert set(payload.keys()) == {"title", "body"}
    assert all(isinstance(v, str) for v in payload.values())


def test_help_states_plain_output_layout(runner: CliRunner) -> None:
    """`devops pr describe --help` documents the 3-part line layout (#5454)."""
    result = runner.invoke(app, ["describe", "--help"])
    normalized = " ".join(result.stdout.split())
    assert (
        result.exit_code,
        "Line 1 is the title. Line 2 is empty. The body starts on line 3." in normalized,
    ) == (0, True)


def test_pull_request_number_is_rejected_with_issue_hint(
    runner: CliRunner, roadmap_store: InMemoryRoadmapStore, checkout: Path
) -> None:
    """Passing a pull request number exits 1 telling the user to give an issue number (#5454)."""
    del checkout
    pr_num = roadmap_store.seed_issue("feat(pr): some pull request", pull_request=True)
    result = runner.invoke(app, ["describe", str(pr_num), "--repo", REPO, "--summary", "x"])
    assert (
        result.exit_code,
        "pull request" in result.stderr.lower(),
        "issue" in result.stderr.lower(),
    ) == (1, True, True)
