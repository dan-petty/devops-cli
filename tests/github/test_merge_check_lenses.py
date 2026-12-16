"""The merge check counts the clean review records of the head commit by lens (#9906).

The summary comes from `read_pr_review_records` over the GitHub session that `GitHubApiFake`
answers, and the verdict holds it as data, as `assess_merge_readiness` does. `evaluate_merge_check`
reads nothing else for the criterion `review_lenses`. A plan title keeps the criterion
`active_jobs` off GitHub, so the cases here read no other route.
"""

from __future__ import annotations

from typing import Any

from devops_cli.ai.personas import Persona
from devops_cli.github.merge_check import (
    MergeCheckCriterion,
    MergeCheckReport,
    evaluate_merge_check,
)
from devops_cli.github.merge_readiness import Blocker, BlockerKind, MergeReadiness
from devops_cli.github.review_records import ReviewVerdict, read_pr_review_records
from tests.support.fakes.github import GitHubApiFake, github_json, review_record_comment

_REPO = "example/app"
_HEAD, _OLDER = "a" * 40, "9" * 40
_PR_DATA: dict[str, Any] = {
    "title": "docs(spec): plan #99 add feature",
    "state": "open",
    "draft": False,
    "mergeable_state": "clean",
}


def _verdict(github_api: GitHubApiFake, *comments: dict[str, Any]) -> MergeReadiness:
    """The verdict of a pull request whose issue comments are `comments`, read for `_HEAD`."""
    github_api.route(
        "GET", f"/repos/{_REPO}/issues/42/comments?per_page=100", github_json(list(comments))
    )
    return MergeReadiness(review_records=read_pr_review_records(_REPO, 42, head=_HEAD))


def _record(
    comment_id: int,
    lens: Persona,
    verdict: ReviewVerdict = ReviewVerdict.CLEAN,
    *,
    head: str = _HEAD,
) -> dict[str, Any]:
    """A review record comment of `lens`, written by its own author."""
    return review_record_comment(
        comment_id, head=head, verdict=verdict, lens=lens, author=f"reviewer-{comment_id}"
    )


def _evaluate(verdict: MergeReadiness) -> MergeCheckReport:
    return evaluate_merge_check(_PR_DATA, verdict, "example", "app", 42, list_jobs=lambda _l: ())


def _criterion(report: MergeCheckReport) -> MergeCheckCriterion:
    return next(item for item in report.criteria if item.name == "review_lenses")


def test_review_lenses_is_the_last_criterion(github_api: GitHubApiFake) -> None:
    """The new criterion comes after the seven that exist, so their order does not change."""
    report = _evaluate(_verdict(github_api))

    assert [item.name for item in report.criteria] == [
        "open_not_draft",
        "merge_state",
        "checks",
        "threads",
        "readiness",
        "active_jobs",
        "title_length",
        "review_lenses",
    ]


def test_two_clean_records_of_distinct_lenses_pass(github_api: GitHubApiFake) -> None:
    """A clean `devsecops` record and a clean `qa` record on the head pass, and the detail and the
    line name both lenses."""
    report = _evaluate(_verdict(github_api, _record(1, Persona.DEVSECOPS), _record(2, Persona.QA)))

    criterion = _criterion(report)
    assert criterion.passed is True
    assert criterion.read_error is False
    assert "devsecops" in criterion.detail
    assert "qa" in criterion.detail
    assert report.lenses_line == "lenses: devsecops=1 qa=1"
    assert report.passed is True


def test_two_clean_records_of_one_lens_fail_and_name_the_lens(
    github_api: GitHubApiFake,
) -> None:
    """Two clean `devsecops` records from two authors are one lens: the criterion fails, names
    `devsecops`, and the line counts both records."""
    report = _evaluate(
        _verdict(github_api, _record(1, Persona.DEVSECOPS), _record(2, Persona.DEVSECOPS))
    )

    criterion = _criterion(report)
    assert criterion.passed is False
    assert criterion.read_error is False
    assert "devsecops" in criterion.detail
    assert "1 clean lens" in criterion.detail
    assert report.lenses_line == "lenses: devsecops=2"
    assert report.passed is False
    assert report.only_read_errors is False


def test_a_head_with_no_clean_record_fails_with_zero_lenses(github_api: GitHubApiFake) -> None:
    """With only a `defects` record on the head, no lens is clean."""
    report = _evaluate(_verdict(github_api, _record(1, Persona.QA, ReviewVerdict.DEFECTS)))

    criterion = _criterion(report)
    assert criterion.passed is False
    assert "0 clean lenses" in criterion.detail
    assert report.lenses_line == "lenses: none"


def test_a_head_with_no_review_record_fails_with_zero_lenses(github_api: GitHubApiFake) -> None:
    """A pull request with no review record at all has no clean lens."""
    report = _evaluate(_verdict(github_api))

    criterion = _criterion(report)
    assert criterion.passed is False
    assert criterion.read_error is False
    assert "0 clean lenses" in criterion.detail
    assert report.lenses_line == "lenses: none"


def test_a_clean_record_of_an_older_commit_does_not_count(github_api: GitHubApiFake) -> None:
    """The clean `devsecops` record of an older commit is stale: only the `qa` record counts."""
    report = _evaluate(
        _verdict(
            github_api,
            _record(1, Persona.QA),
            _record(2, Persona.DEVSECOPS, head=_OLDER),
        )
    )

    criterion = _criterion(report)
    assert criterion.passed is False
    assert "devsecops" not in criterion.detail
    assert report.lenses_line == "lenses: qa=1"


def test_the_line_counts_only_the_clean_records_of_each_lens(github_api: GitHubApiFake) -> None:
    """A `defects` record of a lens adds nothing to the count of that lens."""
    report = _evaluate(
        _verdict(
            github_api,
            _record(1, Persona.DEVSECOPS),
            _record(2, Persona.DEVSECOPS, ReviewVerdict.DEFECTS),
            _record(3, Persona.QA),
        )
    )

    assert _criterion(report).passed is True
    assert report.lenses_line == "lenses: devsecops=1 qa=1"


def test_the_line_sorts_the_lenses_by_name(github_api: GitHubApiFake) -> None:
    """The lenses come in the order of their names, whatever the order of the comments."""
    report = _evaluate(
        _verdict(
            github_api,
            _record(1, Persona.QA),
            _record(2, Persona.ARCHITECT),
            _record(3, Persona.DEVSECOPS),
        )
    )

    assert report.lenses_line == "lenses: architect=1 devsecops=1 qa=1"


def test_review_records_that_were_not_read_fail_closed() -> None:
    """With no summary and the blocker of the failed read, the criterion fails as a read error,
    names the cause, and the line is `unknown`. A read error alone is not a verdict failure."""
    unread = Blocker(BlockerKind.DEFECT_UNREAD, "comments API 503")
    report = _evaluate(MergeReadiness(blocking=(unread,)))

    criterion = _criterion(report)
    assert criterion.passed is False
    assert criterion.read_error is True
    assert "comments API 503" in criterion.detail
    assert report.lenses_line == "lenses: unknown"
    assert report.only_read_errors is True


def test_review_records_that_nothing_read_fail_closed() -> None:
    """With no summary and no blocker that names a cause, the criterion still fails closed."""
    report = _evaluate(MergeReadiness())

    criterion = _criterion(report)
    assert criterion.passed is False
    assert criterion.read_error is True
    assert "not read" in criterion.detail
    assert report.lenses_line == "lenses: unknown"
