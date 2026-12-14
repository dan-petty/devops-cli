"""The size of a runner Job is one row (#8213): the CPU and the memory of the table, the worker count
that equals the CPU limit, and the memory limit that equals the memory request of the row (#7422)."""

from __future__ import annotations

import pytest

from devops_cli.config import settings
from devops_cli.github.repo_ref import ServiceRow
from devops_cli.roadmap.implement.implement_size import RUNNER_SIZES, WORKERS_VARIABLE, runner_size

MIB = 1024**2
GIB = 1024**3
# The ladder, the largest row first: the row of the implement Job, then the row of each job type
# that a 7-day measurement sizes (#9813).
LADDER = [("4", "16Gi"), ("3", "6Gi"), ("1", "512Mi")]
# The row of each job type that has its own row. A job type that is not here gets the first row.
OWN_ROWS = {
    ServiceRow.DOCS_AUDIT: ("3", "6Gi"),
    ServiceRow.FIX_CONFLICT: ("1", "512Mi"),
}


def _bytes(quantity: str) -> int:
    for suffix, unit in (("Gi", GIB), ("Mi", MIB)):
        if quantity.endswith(suffix):
            return int(quantity.removesuffix(suffix)) * unit
    raise AssertionError(quantity)


def test_the_table_is_the_ladder_of_three_rows_largest_first() -> None:
    """The row of the implement Job stays at 4 CPUs and 16Gi: only a run that the kernel killed at
    11Gi shows what a run needs. The fix-checks Job runs the same checks and keeps it. The
    docs-audit and fix-conflict Jobs have a smaller row from a measurement (#9813)."""
    assert [(row.cpu, row.memory) for row in RUNNER_SIZES] == LADDER


def test_each_job_type_gets_its_row_and_a_job_type_with_no_measurement_gets_the_first() -> None:
    """The implement and fix-checks Jobs need the first row, and infra-plan and infra-apply had no
    pod in 7 days."""
    assert {row: (runner_size(row).cpu, runner_size(row).memory) for row in ServiceRow} == {
        row: OWN_ROWS.get(row, LADDER[0]) for row in ServiceRow
    }


def test_the_worker_count_of_each_row_is_its_cpu_limit() -> None:
    for row in RUNNER_SIZES:
        resources = row.resources()
        assert (
            row.env,
            resources["requests"]["cpu"],
            resources["limits"]["cpu"],
        ) == ({WORKERS_VARIABLE: row.cpu}, row.cpu, row.cpu)


def test_the_memory_limit_of_each_row_equals_its_memory_request() -> None:
    """The scheduler places a Job by its request, so a Job that may grow past the request takes
    memory from the other pods of the node (#7422)."""
    assert [row.resources() for row in RUNNER_SIZES] == [
        {"requests": {"cpu": cpu, "memory": memory}, "limits": {"cpu": cpu, "memory": memory}}
        for cpu, memory in LADDER
    ]


def test_each_row_cites_its_measured_sample_and_its_peak_is_at_most_80_percent_of_the_memory() -> (
    None
):
    """The highest peak is at most 80 % of the limit: the room of T1 in the Kubernetes guideline."""
    for row in RUNNER_SIZES:
        assert (bool(row.sample), row.peak_bytes <= 0.8 * _bytes(row.memory)) == (True, True)


def test_the_memory_of_a_row_that_a_measurement_sizes_is_the_peak_plus_half_rounded_up() -> None:
    """The owner sets the request of a measured job type to its peak plus 50 % (#9813). The row
    rounds that up to a whole GiB, or to 512 MiB under 1 GiB, so no row holds more than 1 GiB
    over it."""
    for job_type in OWN_ROWS:
        row = runner_size(job_type)
        wanted = 1.5 * row.peak_bytes
        assert wanted <= _bytes(row.memory) < wanted + GIB


PARALLEL_VARIABLE = "DEVOPS_CLI_ROADMAP_IMPLEMENT_MAX_PARALLEL_JOBS"


def _parallel_limit() -> int:
    settings.reset_settings_cache()
    return settings.load_settings().roadmap.implement.max_parallel_jobs


def test_the_parallel_limit_defaults_to_one(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv(PARALLEL_VARIABLE, raising=False)
    assert _parallel_limit() == 1
    monkeypatch.setenv(PARALLEL_VARIABLE, "3")
    assert _parallel_limit() == 3
