"""The size of a runner Job is one row (#8213): the CPU and the memory of the table, the worker count
that equals the CPU limit, and the memory limit that equals the memory request of the row (#7422)."""

from __future__ import annotations

import pytest

from devops_cli.config import settings
from devops_cli.roadmap.implement import implement_size
from devops_cli.roadmap.implement.implement_size import RUNNER_SIZES, WORKERS_VARIABLE

GIB = 1024**3
LIVE_RUN_PEAK_BYTES = 8_800_000_000


def _gibibytes(quantity: str) -> int:
    assert quantity.endswith("Gi")
    return int(quantity.removesuffix("Gi")) * GIB


def test_the_table_has_one_row_of_4_cpus_and_11gi_and_no_plan_count() -> None:
    """The 4-worker run of Job 8122 is the only row that two complete live runs support, so the
    table has no row for a small plan and the Service counts no file of a plan."""
    assert [(row.cpu, row.memory) for row in RUNNER_SIZES] == [("4", "11Gi")]
    assert [
        name
        for name in ("SMALL_PLAN_MAX_FILES", "plan_file_count", "is_plan_path", "runner_size")
        if hasattr(implement_size, name)
    ] == []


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
        {
            "requests": {"cpu": "4", "memory": "11Gi"},
            "limits": {"cpu": "4", "memory": "11Gi"},
        },
    ]


def test_each_row_cites_its_measured_sample_and_its_peak_is_at_most_80_percent_of_the_memory() -> (
    None
):
    """The highest peak is at most 80 % of the limit: the room of T1 in the Kubernetes guideline."""
    for row in RUNNER_SIZES:
        assert (bool(row.sample), row.peak_bytes <= 0.8 * _gibibytes(row.memory)) == (True, True)


def test_the_row_cites_the_two_complete_runs_of_job_8122_and_its_peak() -> None:
    """The measure of the row: the working set of 8.80 GB (74.5 % of 11Gi) in the 4-worker runs
    of Job 8122."""
    (row,) = RUNNER_SIZES
    assert ("8122" in row.sample, row.peak_bytes) == (True, LIVE_RUN_PEAK_BYTES)


PARALLEL_VARIABLE = "DEVOPS_CLI_ROADMAP_IMPLEMENT_MAX_PARALLEL_JOBS"


def _parallel_limit() -> int:
    settings.reset_settings_cache()
    return settings.load_settings().roadmap.implement.max_parallel_jobs


def test_the_parallel_limit_defaults_to_one(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv(PARALLEL_VARIABLE, raising=False)
    assert _parallel_limit() == 1
    monkeypatch.setenv(PARALLEL_VARIABLE, "3")
    assert _parallel_limit() == 3
