"""The titles and the commit messages that the roadmap jobs generate fit the first line (#8045).

commitizen checks each commit message at the `commit-msg` and `pre-push` hooks, and each pull
request title in CI, with a first line of at most 72 characters. So no generator writes a longer
one. A test does not import commitizen: its import turns off each logger of the process.
"""

from __future__ import annotations

import pytest

from devops_cli.roadmap.commit_title import fitted_message
from devops_cli.roadmap.stage.stage_change import delivery_title
from devops_cli.roadmap.step_commit import step_commit_title

# The limit that `.pre-commit-config.yaml` and the job `Semantic PR title` give `cz check`.
FIRST_LINE = 72
# An issue title with the longest summary that intake files, under a long type and scope.
LONG_ISSUE = f"refactor(devcontainer): {'a' * 60}"
# The first line that a job commit gets when its own is too long.
SHORT_SUBJECT = "chore: commit the work of the job"


@pytest.mark.parametrize(
    ("issue_title", "summary", "kind", "title"),
    [
        (LONG_ISSUE, None, None, f"refactor: {'a' * 60}"),
        (LONG_ISSUE, "b" * 40, "fix", f"fix(devcontainer): {'b' * 40}"),
        ("ci(cli): keep the cache", "b" * 90, None, "ci(cli): keep the cache"),
        ("fix(zzz-unlabelled): keep it", None, None, "fix(zzz-unlabelled): keep it"),
    ],
)
def test_a_delivery_title_fits_the_first_line(
    issue_title: str, summary: str | None, kind: str | None, title: str
) -> None:
    built = delivery_title(issue_title, summary, kind)

    assert built == title
    assert len(built) <= FIRST_LINE


def test_a_long_step_title_goes_into_the_body_of_the_step_commit() -> None:
    step = "Correct " + "the Valkey paragraph " * 5

    message = step_commit_title(LONG_ISSUE, step, 2670)

    assert message == f"{SHORT_SUBJECT}\n\nrefactor(devcontainer): {step} (#2670)"


@pytest.mark.parametrize(
    ("message", "fitted"),
    [
        (f"{LONG_ISSUE} (#2670)", f"{SHORT_SUBJECT}\n\n{LONG_ISSUE} (#2670)"),
        ("fix: keep it (#2670)\n\nPlans #2670.", "fix: keep it (#2670)\n\nPlans #2670."),
    ],
)
def test_the_message_of_a_job_commit_fits_the_first_line_and_keeps_its_text(
    message: str, fitted: str
) -> None:
    assert fitted_message(message) == fitted
