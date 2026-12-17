"""The CI job-time premise of a roadmap item (#4026).

An item can state that a CI job stays under a duration. The stage job reads that limit from the
item body, compares it with the mean of the job's last runs, and returns the item to New when the
premise is false, before it spends a plan. A mean equal to the limit passes.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import TYPE_CHECKING, Final

from devops_cli.lang import MESSAGES

if TYPE_CHECKING:
    from devops_cli.github.client import GitHubClient, JobRunTime

# The check name in a code span, then the word "job", then a duration under a limit, as the
# acceptance criteria of an item state it: "`Tests & Coverage` average job duration stays under
# 300 s". A sentence with no "job" states another limit, for example the time of a rule (#10491).
_JOB_TIME_LIMIT: Final[re.Pattern[str]] = re.compile(
    r"`(?P<check>[^`\n]+)`[^.\n]{0,80}?\bjob\b[^.\n]{0,80}?"
    r"\bunder\s+(?P<limit>\d+)\s*(?:s|seconds?)\b",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class JobTimeReport:
    """The seconds a job took in its last runs, and the limit its mean must stay inside."""

    job: str
    wanted: int
    limit_seconds: float
    runs: tuple[JobRunTime, ...]

    @property
    def mean_seconds(self) -> float:
        """The mean of the runs read; 0 when none was read."""
        return sum(run.seconds for run in self.runs) / len(self.runs) if self.runs else 0.0

    @property
    def complete(self) -> bool:
        """Whether GitHub gave all the runs that were asked for."""
        return len(self.runs) >= self.wanted

    @property
    def passes(self) -> bool:
        """Whether all the wanted runs were read and their mean is not over the limit."""
        return self.complete and self.mean_seconds <= self.limit_seconds


def check_job_time(
    client: GitHubClient,
    repo: str,
    *,
    workflow: str,
    branch: str,
    job: str,
    wanted: int,
    limit_seconds: float,
) -> JobTimeReport:
    """Read the time of `job` in the last `wanted` completed runs of `workflow` on `branch` of
    `repo` where it ran to an end."""
    runs = client.get_job_run_times(repo, workflow=workflow, branch=branch, job=job, count=wanted)
    return JobTimeReport(job=job, wanted=wanted, limit_seconds=limit_seconds, runs=tuple(runs))


@dataclass(frozen=True)
class JobTimePremise:
    """The check that the item names, and the limit in seconds that its mean must not exceed."""

    check: str
    limit_seconds: float


def job_time_premise(body: str) -> JobTimePremise | None:
    """The first CI duration limit that `body` states, or None."""
    found = _JOB_TIME_LIMIT.search(body)
    if found is None:
        return None
    return JobTimePremise(found.group("check"), float(found.group("limit")))


def job_time_failure(premise: JobTimePremise, report: JobTimeReport) -> str | None:
    """The evidence that the premise is false, or None when the mean is inside the limit."""
    if report.mean_seconds <= premise.limit_seconds:
        return None
    return MESSAGES.roadmap.stage_job_time_premise.format(
        check=premise.check,
        mean=report.mean_seconds,
        runs=len(report.runs),
        limit=premise.limit_seconds,
    )
