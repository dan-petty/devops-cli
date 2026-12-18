"""The CI job-time premise of the stage job (#4026)."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from devops_cli.github.client import JobRunTime
from devops_cli.roadmap.failure import FailureClass
from devops_cli.roadmap.stage.stage import (
    FalsePremise,
    _time_premise_of,
    job_time_decision,
)
from devops_cli.roadmap.stage.stage_time import (
    JobTimePremise,
    JobTimeReport,
    job_time_failure,
    job_time_premise,
)
from tests.support.fakes.github import GitHubApiFake, github_json

REPO = "dan-petty/devops-cli"
_BODY = (
    "Keep the checks fast.\n\n## Acceptance criteria\n\n"
    "- [ ] The `Tests & Coverage` average job duration stays under 300 s.\n"
)


def _report(*seconds: float, limit: float = 300) -> JobTimeReport:
    runs = tuple(JobRunTime(run_id=index, seconds=value) for index, value in enumerate(seconds))
    return JobTimeReport("Tests & Coverage", len(runs), limit, runs)


def test_the_limit_is_read_from_the_item_body() -> None:
    assert job_time_premise(_BODY) == JobTimePremise("Tests & Coverage", 300)


def test_a_body_with_no_limit_needs_no_job_time_read() -> None:
    assert job_time_premise("The job drops the last comment.") is None


@pytest.mark.parametrize(
    "body",
    [
        "`NodeRebooted` stays true while node uptime is under 1800 seconds.",
        "With `--timeout 2` the command ends in under 4 s.",
        "The job `Tests` is slow. `NodeRebooted` stays true while uptime is under 1800 s.",
    ],
)
def test_a_limit_that_states_no_job_is_not_a_job_time_limit(body: str) -> None:
    assert job_time_premise(body) is None


def test_a_mean_over_the_limit_is_a_failure_naming_the_evidence() -> None:
    failure = job_time_failure(JobTimePremise("Tests & Coverage", 300), _report(328, 328))

    assert failure is not None
    assert ("Tests & Coverage" in failure, "328" in failure, "300" in failure) == (
        True,
        True,
        True,
    )


def test_a_mean_equal_to_the_limit_passes() -> None:
    assert job_time_failure(JobTimePremise("Tests & Coverage", 300), _report(300, 300)) is None


def _body_target(body: str) -> object:
    item = SimpleNamespace(number=1, title="fix(roadmap): the item", body=body)
    return SimpleNamespace(item=item, type_="fix", slug="the-item")


def test_the_rule_is_absent_without_a_repository() -> None:
    assert _time_premise_of(None) is None


def test_a_body_with_no_limit_makes_no_read(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[int] = []
    monkeypatch.setattr(
        "devops_cli.roadmap.stage.stage.check_job_time", lambda *args, **kwargs: calls.append(1)
    )

    premise_of = _time_premise_of(REPO)
    assert premise_of is not None
    assert premise_of(_body_target("The job drops the last comment.")) is None
    assert calls == []


def test_a_mean_over_the_limit_returns_the_item(monkeypatch: pytest.MonkeyPatch) -> None:
    class _Session:
        client = object()

    monkeypatch.setattr("devops_cli.github.session.get_github_session", lambda: _Session())
    monkeypatch.setattr(
        "devops_cli.roadmap.stage.stage.check_job_time", lambda *args, **kwargs: _report(328, 328)
    )

    premise_of = _time_premise_of(REPO)
    assert premise_of is not None
    result = premise_of(_body_target(_BODY))

    assert isinstance(result, FalsePremise)
    assert "328" in result.evidence[0]


@pytest.mark.parametrize(("status", "failure"), [(404, None), (403, FailureClass.CI_INFRA)])
def test_job_time_decision_reads_the_run_listing_once(
    github_api: GitHubApiFake, status: int, failure: FailureClass | None
) -> None:
    """One request, with no second read (#8522). A repository with no `ci.yml` answers 404 and
    is no failure (#10496); a refused read stays `ci_infra`."""
    import httpx2

    path = f"/repos/{REPO}/actions/workflows/ci.yml/runs"

    def serve(request: httpx2.Request) -> httpx2.Response | None:
        if request.url.path == path:
            return github_json({"message": "Refused"}, status=status)
        return None

    github_api.serve(serve)

    result = job_time_decision(REPO, _body_target(_BODY))  # type: ignore[arg-type]

    assert getattr(result, "failure_class", None) is failure
    assert len([req for req in github_api.requested if path in req]) == 1


def test_job_time_decision_relies_on_transport_retry_for_502_then_200(
    github_api: GitHubApiFake,
) -> None:
    """A 502 then 200 on the listing retries once in the session transport (#8522)."""
    import httpx2

    path = f"/repos/{REPO}/actions/workflows/ci.yml/runs"
    answers = iter(
        [
            github_json({"message": "Bad Gateway"}, status=502),
            github_json({"total_count": 0, "workflow_runs": []}),
        ]
    )

    def serve(request: httpx2.Request) -> httpx2.Response | None:
        if request.url.path == path:
            return next(answers)
        return None

    github_api.serve(serve)

    result = job_time_decision(REPO, _body_target(_BODY))  # type: ignore[arg-type]

    assert len(github_api.waits) == 1
    assert result is None or isinstance(result, FalsePremise)


@pytest.mark.parametrize(
    ("seconds", "mean", "passes"),
    [
        pytest.param([300.0] * 10, 300.0, True, id="on-the-limit"),
        pytest.param([290.0, 310.0] * 5 + [], 300.0, True, id="mean-on-the-limit"),
        pytest.param([300.0] * 9 + [310.0], 301.0, False, id="over-the-limit"),
        pytest.param([250.0] * 9 + [400.0], 265.0, True, id="one-slow-run-among-fast-ones"),
    ],
)
def test_the_report_passes_when_the_mean_is_not_over_the_limit(
    seconds: list[float], mean: float, passes: bool
) -> None:
    """The mean is of the runs read, and the limit itself is inside."""
    report = JobTimeReport(
        job="Tests & Coverage",
        wanted=10,
        limit_seconds=300.0,
        runs=tuple(JobRunTime(run_id=i, seconds=s) for i, s in enumerate(seconds)),
    )

    assert (report.mean_seconds, report.passes) == (mean, passes)


def test_the_report_fails_when_fewer_runs_than_wanted_could_be_read() -> None:
    """A mean of three fast runs says nothing of ten, so a short read never passes."""
    report = JobTimeReport(
        job="Tests & Coverage",
        wanted=10,
        limit_seconds=300.0,
        runs=tuple(JobRunTime(run_id=i, seconds=100.0) for i in range(3)),
    )

    assert (report.mean_seconds, report.complete, report.passes) == (100.0, False, False)


def test_a_404_on_the_jobs_of_a_listed_run_stays_ci_infra(github_api: GitHubApiFake) -> None:
    """Only the run listing says that the repository has no `ci.yml` (#10496)."""
    import httpx2

    def serve(request: httpx2.Request) -> httpx2.Response | None:
        if request.url.path == f"/repos/{REPO}/actions/workflows/ci.yml/runs":
            return github_json({"total_count": 1, "workflow_runs": [{"id": 7}]})
        if request.url.path == f"/repos/{REPO}/actions/runs/7/jobs":
            return github_json({"message": "Not Found"}, status=404)
        return None

    github_api.serve(serve)

    result = job_time_decision(REPO, _body_target(_BODY))  # type: ignore[arg-type]

    assert getattr(result, "failure_class", None) is FailureClass.CI_INFRA
