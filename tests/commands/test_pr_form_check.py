"""`devops pr create` checks no form of a delivery and the body of a plan only (#8045, #3314).

The check `Semantic PR title` of CI judges each title, so the command opens a draft whatever the
title and the body of a delivery are. A plan whose body breaks the plan form is not opened: the
command exits 1 before it sends the create request, and prints every problem to stderr. No case
reaches GitHub or runs `gh`: the files of the repository are in the in-memory roadmap.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from typer.testing import CliRunner

from devops_cli.commands.pr import app
from devops_cli.core.process import get_process_runner
from devops_cli.dry_run.state import set_dry_run
from tests.support.fakes.process import ProcessAnswer, ProcessFake
from tests.support.fakes.roadmap_store import InMemoryRoadmapStore
from tests.support.gh_process import gh_argv, mentions

REPO = "example/roadmap"
LABELS = "".join(
    f'- name: "{name}"\n  color: "ededed"\n' for name in ("type/feature", "scope/pr", "scope/spec")
)
TITLE = "feat(pr): check the form of a pull request"
BODY = (
    "A title or a body that breaks the form of the project reads as broken after the merge.\n\n"
    "Closes #3198\n\nChange: `openspec/changes/archive/2026-11-02-3198-pull-request-form/`"
)
PULL = "https://example.com/org/repo/pull/1\n"


@pytest.fixture
def runner() -> CliRunner:
    return CliRunner()


CLOSING_ISSUE = json.dumps(
    {
        "data": {
            "repository": {
                "pullRequest": {
                    "closingIssuesReferences": {
                        "totalCount": 1,
                        "nodes": [
                            {
                                "number": 3198,
                                "state": "OPEN",
                                "repository": {"nameWithOwner": REPO},
                                "labels": {"nodes": []},
                            }
                        ],
                    }
                }
            }
        }
    }
)


@pytest.fixture(autouse=True)
def labels(roadmap_store: InMemoryRoadmapStore) -> InMemoryRoadmapStore:
    """The labels file of the repository, which plans with OpenSpec, and the pull request that
    `PULL` names. `tests/commands/test_pr_other_repository.py` holds a repository without
    OpenSpec (#3767)."""
    roadmap_store.seed_file(".github/labels.yml", LABELS)
    roadmap_store.seed_file("openspec/config.yaml", "schema: spec-driven\n")
    roadmap_store.seed_issue("feat(pr): a pull request", pull_request=True)
    return roadmap_store


@pytest.fixture(autouse=True)
def gh(gh_edge: ProcessFake) -> ProcessFake:
    """gh, which opens the pull request and finds that it closes no issue. The Status and the
    labels of an opened pull request are held by their own tests."""
    gh_edge.answer(["gh", "pr", "create"], ProcessAnswer(stdout=PULL))
    gh_edge.answer(mentions("closingIssuesReferences"), ProcessAnswer(stdout=CLOSING_ISSUE))
    return gh_edge


def _create(runner: CliRunner, title: str, body: str, *args: str) -> tuple[Any, list[list[str]]]:
    """Run `devops pr create` and return the result and the `gh` commands it sent that are no read
    of the closing issues."""
    result = runner.invoke(app, ["create", "--title", title, "--body", body, "--repo", REPO, *args])
    sent = [
        argv
        for argv in gh_argv(get_process_runner())  # type: ignore[arg-type]
        if not any("closingIssuesReferences" in a for a in argv)
    ]
    return result, sent


PLAN_TITLE = "docs(spec): plan #3236 revise scope to role tools"
PLAN_BODY = (
    "The plan audits the job-role tools and names the follow-up for the rest of the tools.\n\n"
    "Plans #3236\n\n"
    "Change: `openspec/changes/3236-read-only-tools-take-paths-that/`"
)


def test_a_plan_with_a_plans_line_opens_a_draft(runner: CliRunner) -> None:
    """A plan closes no issue, so its body has `Plans #<issue>` and no `Closes` line (#3314)."""
    result, gh = _create(runner, PLAN_TITLE, PLAN_BODY)
    assert (result.exit_code, len(gh)) == (0, 1)


def test_a_plan_body_with_a_breaking_change_footer_opens_a_draft(runner: CliRunner) -> None:
    """The project marks a breaking change with `BREAKING CHANGE:`, so the plan form refuses no
    repository's body for the words (#7921)."""
    body = PLAN_BODY.replace(
        "\n\nPlans", "\n\nBREAKING CHANGE: a caller passes a new input.\n\nPlans"
    )

    result, gh = _create(runner, PLAN_TITLE, body)

    assert (result.exit_code, len(gh), "BREAKING" in result.stderr) == (0, 1, False)


@pytest.mark.parametrize(
    ("body", "fragment"),
    [
        (PLAN_BODY.replace("Plans #3236", "Closes #3236"), "single line `Plans #3236`"),
        (PLAN_BODY.replace("Plans #3236", "Plans #3236\nCloses #3236"), "closes no issue"),
        (PLAN_BODY.replace("Plans #3236", "Plans #9"), "single line `Plans #3236`"),
        (PLAN_BODY.replace("3236-read", "9-read"), "names issue 9"),
    ],
)
def test_a_plan_body_that_breaks_the_plan_form_opens_nothing(
    runner: CliRunner, body: str, fragment: str
) -> None:
    result, gh = _create(runner, PLAN_TITLE, body)
    assert (result.exit_code, len(gh), fragment in result.stderr) == (1, 0, True)


@pytest.mark.parametrize(
    ("title", "body"),
    [(TITLE, BODY), ("A plain title", ""), ("feat(zzz-unknown)!: x", "No marker line.")],
)
def test_a_delivery_opens_a_draft_whatever_its_title_and_its_body_are(
    runner: CliRunner, title: str, body: str
) -> None:
    result, gh = _create(runner, title, body)
    assert (result.exit_code, len(gh), "--draft" in gh[0], result.stderr) == (0, 1, True, "")


def test_a_dry_run_refuses_a_plan_body_without_a_request(
    runner: CliRunner,
    gh: ProcessFake,
    roadmap_store_repos: list[str],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    (tmp_path / ".git").mkdir()
    (tmp_path / "openspec").mkdir()
    (tmp_path / "openspec" / "config.yaml").write_text("schema: spec-driven\n", encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    set_dry_run(True)
    result = runner.invoke(app, ["create", "--title", PLAN_TITLE, "--body", BODY])
    assert (result.exit_code, roadmap_store_repos, "Plans #3236" in result.stderr) == (1, [], True)


def test_pr_create_reads_body_file_and_short_flag(
    runner: CliRunner, gh: ProcessFake, tmp_path: Path
) -> None:
    """`pr create --body-file` and `-F` read UTF-8 file text and pass it via `--body`."""
    set_dry_run(True)
    body_path = tmp_path / "body.md"
    body_path.write_text(BODY, encoding="utf-8")

    res_long = runner.invoke(
        app, ["create", "--title", TITLE, "--body-file", str(body_path), "--repo", REPO]
    )
    res_short = runner.invoke(
        app, ["create", "--title", TITLE, "-F", str(body_path), "--repo", REPO]
    )

    assert res_long.exit_code == 0
    assert res_short.exit_code == 0
    assert gh.calls == []
    assert "--body" in res_long.stdout
    assert "A title or a body" in res_long.stdout


def test_pr_create_reads_body_file_from_stdin(runner: CliRunner, gh: ProcessFake) -> None:
    """`pr create --body-file -` reads the PR body from standard input."""
    set_dry_run(True)
    res = runner.invoke(
        app,
        ["create", "--title", TITLE, "--body-file", "-", "--repo", REPO],
        input=BODY,
    )

    assert res.exit_code == 0
    assert gh.calls == []
    assert "Closes #3198" in res.stdout


def test_pr_create_rejects_body_and_body_file_together(
    runner: CliRunner, gh: ProcessFake, tmp_path: Path
) -> None:
    """`pr create` exits 2 and names both options when `--body` and `--body-file` are given."""
    body_path = tmp_path / "body.md"
    body_path.write_text(BODY, encoding="utf-8")

    res = runner.invoke(
        app,
        ["create", "--title", TITLE, "--body", "text", "--body-file", str(body_path), "--dry-run"],
    )

    assert res.exit_code == 2
    assert "--body" in res.output
    assert "--body-file" in res.output
    assert gh.calls == []


def test_pr_create_missing_body_file_exits_2(
    runner: CliRunner, gh: ProcessFake, tmp_path: Path
) -> None:
    """`pr create --body-file missing` exits 2 and names `--body-file`."""
    missing = tmp_path / "missing.md"
    res = runner.invoke(app, ["create", "--title", TITLE, "--body-file", str(missing), "--dry-run"])

    assert res.exit_code == 2
    assert "--body-file" in res.output
    assert gh.calls == []
