"""Tests for the read of the job run times of a workflow, from GitHub's Actions API (#2699).

GitHub's API is the fake of the `github_api` fixture, so each case runs the real session and
client over answers that the test gives. The recorded runs and jobs are those of the
`Tests & Coverage` job on `main` on 2026-10-30.
"""

from __future__ import annotations

import json
from typing import TYPE_CHECKING, Any

import pytest

from devops_cli.github.client import JobRunTime
from devops_cli.github.session import get_github_session
from devops_cli.roadmap.stage.stage_time import check_job_time
from tests.support.fakes.github import github_json, next_page
from tests.support.paths import FIXTURES

if TYPE_CHECKING:
    from collections.abc import Sequence

    from tests.support.fakes.github import GitHubApiFake

_RECORDED = json.loads((FIXTURES / "github" / "ci_runs_main.json").read_text(encoding="utf-8"))
_REPO = "octocat/Hello-World"
_RUNS = (
    f"/repos/{_REPO}/actions/workflows/ci.yml/runs"
    "?branch=main&event=push&status=completed&per_page=100"
)
_JOB = "Tests & Coverage"
# The seconds the job took in each recorded run, from its start to its end, newest run first.
_RECORDED_SECONDS = [
    404.0,
    345.0,
    399.0,
    413.0,
    321.0,
    418.0,
    425.0,
    324.0,
    411.0,
    409.0,
    378.0,
    396.0,
]


def _jobs_path(run_id: int | str) -> str:
    return f"/repos/{_REPO}/actions/runs/{run_id}/jobs?per_page=100"


def _route_recorded_runs(api: GitHubApiFake) -> None:
    """Answer the recorded list of runs and the recorded jobs of each."""
    api.route("GET", _RUNS, github_json(_RECORDED["workflow_runs"]))
    for run_id, jobs in _RECORDED["run_jobs"].items():
        api.route("GET", _jobs_path(run_id), github_json(jobs))


def _job(name: str, started: str, completed: str, conclusion: str = "success") -> dict[str, Any]:
    return {
        "name": name,
        "status": "completed",
        "conclusion": conclusion,
        "started_at": started,
        "completed_at": completed,
    }


def _route_runs(api: GitHubApiFake, seconds: Sequence[float | None]) -> list[int]:
    """Route one completed run for each entry, newest first. An entry is the seconds the job took
    in that run, or None for a run that has no such job."""
    ids = list(range(100, 100 + len(seconds)))
    runs = [{"id": run_id, "head_branch": "main", "event": "push"} for run_id in ids]
    api.route("GET", _RUNS, github_json({"total_count": len(runs), "workflow_runs": runs}))
    for run_id, took in zip(ids, seconds, strict=True):
        jobs = [_job("Static Analysis", "2026-10-29T10:00:00Z", "2026-10-29T10:01:00Z")]
        if took is not None:
            end = f"2026-10-29T10:{int(took) // 60:02d}:{int(took) % 60:02d}Z"
            jobs.append(_job(_JOB, "2026-10-29T10:00:00Z", end))
        api.route("GET", _jobs_path(run_id), github_json({"total_count": len(jobs), "jobs": jobs}))
    return ids


# The jobs of a run of release.yml on main (#7980). release.yml calls the release workflow of the
# library github-workflows and, for a release, publish.yml, which calls release-image.yml one
# time for each image. GitHub names each job of a call `<caller job> / <called job>`, so an image
# job is `Publish / <Title> Image / <job>`. A run that makes no release skips the call of
# publish.yml, and GitHub shows it as one skipped job `Publish`.
_IMAGE_STEP_JOBS = ("Build", "Verify", "Attest & Tag")


def _ended_after(seconds: float) -> str:
    return f"2026-10-29T10:{int(seconds) // 60:02d}:{int(seconds) % 60:02d}Z"


def _route_jobs(api: GitHubApiFake, run_id: int, jobs: list[dict[str, Any]]) -> None:
    api.route("GET", _jobs_path(run_id), github_json({"total_count": len(jobs), "jobs": jobs}))


_DEVCONTAINER_JOB = "DevContainer Image"
_DEVCONTAINER_RUNS = (
    f"/repos/{_REPO}/actions/workflows/devcontainer-image.yml/runs"
    "?event=pull_request&status=completed&per_page=100"
)


def _route_devcontainer_runs(api: GitHubApiFake, seconds: Sequence[float] = (200.0,) * 10) -> None:
    """Route one completed pull request run of devcontainer-image.yml for each entry of `seconds`,
    newest first: the seconds the job `DevContainer Image` took in that run."""
    ids = range(900, 900 + len(seconds))
    runs = [{"id": run_id, "head_branch": "topic", "event": "pull_request"} for run_id in ids]
    api.route(
        "GET", _DEVCONTAINER_RUNS, github_json({"total_count": len(runs), "workflow_runs": runs})
    )
    for run_id, took in zip(ids, seconds, strict=True):
        job = _job(_DEVCONTAINER_JOB, "2026-10-29T10:00:00Z", _ended_after(took))
        _route_jobs(api, run_id, [job])


def _read(count: int = 10) -> list[JobRunTime]:
    return get_github_session().client.get_job_run_times(
        _REPO, workflow="ci.yml", branch="main", job=_JOB, count=count
    )


def test_the_job_seconds_of_the_recorded_runs_are_read_from_the_job_of_each_run(
    github_api: GitHubApiFake,
) -> None:
    """Each run holds many jobs, and only the named one counts, from its start to its end."""
    _route_recorded_runs(github_api)

    read = _read(count=12)

    assert [(run.run_id, run.seconds) for run in read] == [
        (int(run["id"]), seconds)
        for run, seconds in zip(
            _RECORDED["workflow_runs"]["workflow_runs"], _RECORDED_SECONDS, strict=True
        )
    ]


def test_the_read_stops_at_the_wanted_runs_and_asks_for_no_more_jobs(
    github_api: GitHubApiFake,
) -> None:
    """Ten runs are wanted, so the listing of jobs of the eleventh and twelfth run is never asked."""
    _route_recorded_runs(github_api)

    read = _read(count=10)

    runs = _RECORDED["workflow_runs"]["workflow_runs"]
    assert (len(read), github_api.requested) == (
        10,
        [f"GET https://api.github.com{_RUNS}"]
        + [f"GET https://api.github.com{_jobs_path(run['id'])}" for run in runs[:10]],
    )


def test_the_runs_of_an_event_are_listed_with_no_branch_parameter(
    github_api: GitHubApiFake,
) -> None:
    """A read of the `pull_request` runs with an empty branch asks for that event and sends no
    `branch` parameter. A read that names no event still asks for the `push` runs of its branch
    (#7970)."""
    _route_devcontainer_runs(github_api, (300.0,))
    _route_runs(github_api, [100.0])
    client = get_github_session().client

    read = client.get_run_times_of_jobs(
        _REPO,
        workflow="devcontainer-image.yml",
        branch="",
        jobs=(_DEVCONTAINER_JOB,),
        count=1,
        event="pull_request",
    )
    _read(count=1)

    assert (
        [run.seconds for run in read[_DEVCONTAINER_JOB]],
        [line for line in github_api.requested if "/runs?" in line],
    ) == (
        [300.0],
        [
            f"GET https://api.github.com{_DEVCONTAINER_RUNS}",
            f"GET https://api.github.com{_RUNS}",
        ],
    )


def test_a_run_without_the_job_or_with_the_job_cancelled_is_left_out(
    github_api: GitHubApiFake,
) -> None:
    """A run that skipped the job has no time for it, and a cancelled job did not run to its end:
    neither counts toward the wanted runs."""
    ids = _route_runs(github_api, [300.0, None, 200.0, 100.0])
    github_api.route(
        "GET",
        _jobs_path(ids[2]),
        github_json(
            {
                "total_count": 1,
                "jobs": [_job(_JOB, "2026-10-29T10:00:00Z", "2026-10-29T10:09:00Z", "cancelled")],
            }
        ),
    )

    read = _read(count=3)

    assert [(run.run_id, run.seconds) for run in read] == [(ids[0], 300.0), (ids[3], 100.0)]


@pytest.mark.parametrize("conclusion", ["failure", "timed_out"])
def test_a_job_that_ran_to_an_end_counts_whatever_the_run_concluded(
    github_api: GitHubApiFake, conclusion: str
) -> None:
    """A run whose test job failed or timed out is a real sample, and so is a run that failed for
    another job, the guard itself among them. The listing holds every completed run, and the
    job's own conclusion decides (#2699)."""
    ids = _route_runs(github_api, [250.0] * 10)
    runs = [{"id": run_id, "conclusion": "failure"} for run_id in ids]
    github_api.route("GET", _RUNS, github_json({"total_count": 10, "workflow_runs": runs}))
    job = _job(_JOB, "2026-10-29T10:00:00Z", "2026-10-29T10:10:00Z", conclusion)
    github_api.route("GET", _jobs_path(ids[3]), github_json({"total_count": 1, "jobs": [job]}))

    read = _read(count=10)

    assert [run.seconds for run in read] == [250.0] * 3 + [600.0] + [250.0] * 6


def test_a_job_that_has_not_ended_is_left_out(github_api: GitHubApiFake) -> None:
    """A job that GitHub reports as successful but without an end has no time to read."""
    ids = _route_runs(github_api, [300.0, 200.0])
    running = {"name": _JOB, "conclusion": "success", "started_at": "2026-10-29T10:00:00Z"}
    github_api.route("GET", _jobs_path(ids[0]), github_json({"total_count": 1, "jobs": [running]}))

    assert [(run.run_id, run.seconds) for run in _read(count=2)] == [(ids[1], 200.0)]


def test_the_runs_are_read_page_by_page_until_enough_hold_the_job(
    github_api: GitHubApiFake,
) -> None:
    """The listing follows its next link, so runs on a second page count."""
    first = {"id": 1, "head_branch": "main", "event": "push"}
    second = {"id": 2, "head_branch": "main", "event": "push"}
    second_page = "/repositories/1/actions/workflows/5/runs?page=2"
    github_api.route(
        "GET",
        _RUNS,
        github_json({"total_count": 2, "workflow_runs": [first]}, headers=next_page(second_page)),
    )
    github_api.route("GET", second_page, github_json({"total_count": 2, "workflow_runs": [second]}))
    for run_id, end in ((1, "10:05:00"), (2, "10:03:00")):
        job = _job(_JOB, "2026-10-29T10:00:00Z", f"2026-10-29T{end}Z")
        github_api.route("GET", _jobs_path(run_id), github_json({"total_count": 1, "jobs": [job]}))

    assert [run.seconds for run in _read(count=2)] == [300.0, 180.0]


def test_an_answer_that_holds_no_runs_reads_as_none(github_api: GitHubApiFake) -> None:
    """A workflow with no completed run on the branch gives an empty read, not an error."""
    github_api.route("GET", _RUNS, github_json({"total_count": 0, "workflow_runs": []}))

    assert _read() == []


def _route_sharded_run(
    api: GitHubApiFake,
    shards: list[tuple[str, str]],
    aggregate: tuple[str, str],
    *,
    extra: list[Any],
    run_id: int = 100,
) -> None:
    """Route one run whose check ran in shards: a job `Tests & Coverage (shard n of N)` from the
    start to the end of each of `shards`, the job `Tests & Coverage` from `aggregate[0]` to
    `aggregate[1]`, and the `extra` jobs."""
    runs = [{"id": run_id, "head_branch": "main", "event": "push"}]
    api.route("GET", _RUNS, github_json({"total_count": 1, "workflow_runs": runs}))
    total = len(shards)
    jobs = [
        _job(f"{_JOB} (shard {n} of {total})", start, end)
        for n, (start, end) in enumerate(shards, start=1)
    ]
    jobs.append(_job(_JOB, *aggregate))
    jobs.extend(extra)
    api.route("GET", _jobs_path(run_id), github_json({"total_count": len(jobs), "jobs": jobs}))


def _shards_ending_at_10_03(*starts: str) -> list[tuple[str, str]]:
    return [(start, "2026-10-29T10:03:00Z") for start in starts]


# The shard jobs and the join of `main` run 43018142394 of 2026-11-11. The account runs 20 jobs at
# one time, so the shards started over 412 s and the join started 208 s after the last shard ended.
_QUEUED_SHARDS = [
    ("2026-11-11T12:12:49Z", "2026-11-11T12:19:56Z"),
    ("2026-11-11T12:14:33Z", "2026-11-11T12:20:14Z"),
    ("2026-11-11T12:17:53Z", "2026-11-11T12:23:53Z"),
    ("2026-11-11T12:19:41Z", "2026-11-11T12:24:51Z"),
]


_QUEUED_JOIN = ("2026-11-11T12:28:19Z", "2026-11-11T12:29:04Z")


def test_a_run_with_shard_jobs_is_timed_by_its_slowest_shard_and_the_join(
    github_api: GitHubApiFake,
) -> None:
    """The shards run side by side and the job `Tests & Coverage` joins them after the last one,
    so the check ran for its slowest shard plus the join (#3050). The rest of the span, from the
    first start of a shard to the end of the join, is time in the queue and is kept apart (#4634)."""
    _route_sharded_run(
        github_api,
        _shards_ending_at_10_03(
            "2026-10-29T10:00:03Z", "2026-10-29T10:00:00Z", "2026-10-29T10:00:05Z"
        ),
        ("2026-10-29T10:03:10Z", "2026-10-29T10:04:10Z"),
        extra=[],
    )

    assert [(run.seconds, run.queue_seconds) for run in _read(count=1)] == [(240.0, 10.0)]


def test_the_time_a_run_waited_for_runners_is_not_counted(github_api: GitHubApiFake) -> None:
    """Run 43018142394 spans 975 s, but its slowest shard ran 427 s and the join 45 s: the check
    ran 472 s, and the other 503 s are time in the queue (#4634)."""
    _route_sharded_run(github_api, _QUEUED_SHARDS, _QUEUED_JOIN, extra=[], run_id=43018142394)

    assert [(run.run_id, run.seconds, run.queue_seconds) for run in _read(count=1)] == [
        (43018142394, 472.0, 503.0)
    ]


def test_a_shard_without_an_end_is_not_the_slowest_shard(github_api: GitHubApiFake) -> None:
    """A shard that GitHub gives with a start and no end has no run time, so the slowest shard is
    one that ended. Its start still opens the span of the run."""
    runs = [{"id": 100, "head_branch": "main", "event": "push"}]
    github_api.route("GET", _RUNS, github_json({"total_count": 1, "workflow_runs": runs}))
    jobs = [
        {
            "name": f"{_JOB} (shard 1 of 2)",
            "conclusion": "success",
            "started_at": "2026-10-29T10:00:00Z",
        },
        _job(f"{_JOB} (shard 2 of 2)", "2026-10-29T10:00:10Z", "2026-10-29T10:02:10Z"),
        _job(_JOB, "2026-10-29T10:03:00Z", "2026-10-29T10:04:00Z"),
    ]
    github_api.route("GET", _jobs_path(100), github_json({"total_count": 3, "jobs": jobs}))

    assert [(run.seconds, run.queue_seconds) for run in _read(count=1)] == [(180.0, 60.0)]


def test_a_job_with_a_longer_name_does_not_change_the_time_of_the_check(
    github_api: GitHubApiFake,
) -> None:
    """Only the job of the name and the jobs named `<name> (…)` belong to the check: a job named
    `Tests & Coverage Report` that started earlier and ran longer is not one of them."""
    _route_sharded_run(
        github_api,
        _shards_ending_at_10_03("2026-10-29T10:00:00Z"),
        ("2026-10-29T10:03:10Z", "2026-10-29T10:04:10Z"),
        extra=[_job(f"{_JOB} Report", "2026-10-29T09:00:00Z", "2026-10-29T09:30:00Z")],
    )

    assert [(run.seconds, run.queue_seconds) for run in _read(count=1)] == [(240.0, 10.0)]


def test_a_run_whose_aggregate_job_was_cancelled_is_left_out_though_its_shards_ran(
    github_api: GitHubApiFake,
) -> None:
    """The shards began, and the job that ends the check did not run to its end: the run says
    nothing of the time of the check."""
    runs = [{"id": 100, "head_branch": "main", "event": "push"}]
    github_api.route("GET", _RUNS, github_json({"total_count": 1, "workflow_runs": runs}))
    jobs = [
        _job(f"{_JOB} (shard 1 of 1)", "2026-10-29T10:00:00Z", "2026-10-29T10:02:00Z"),
        _job(_JOB, "2026-10-29T10:02:10Z", "2026-10-29T10:02:20Z", "cancelled"),
    ]
    github_api.route("GET", _jobs_path(100), github_json({"total_count": 2, "jobs": jobs}))

    assert _read(count=1) == []


def test_the_check_reads_the_runs_through_the_client(github_api: GitHubApiFake) -> None:
    """`check_job_time` is the client's read, with the wanted count and the limit kept."""
    _route_runs(github_api, [100.0, 200.0])

    report = check_job_time(
        get_github_session().client,
        _REPO,
        workflow="ci.yml",
        branch="main",
        job=_JOB,
        wanted=2,
        limit_seconds=300.0,
    )

    assert (report.mean_seconds, report.passes, report.wanted) == (150.0, True, 2)
