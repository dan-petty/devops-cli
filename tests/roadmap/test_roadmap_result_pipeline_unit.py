"""Tests for pipeline version and unit fields on roadmap job result lines (#5500)."""

from __future__ import annotations

import logging

import pytest

from devops_cli.roadmap import job_result
from tests.support.roadmap_job_result import result_fields


def test_log_job_result_emits_pipeline_constant_independent_of_release_version(
    caplog: pytest.LogCaptureFixture, monkeypatch: pytest.MonkeyPatch
) -> None:
    """`pipeline` equals `job_result.PIPELINE_VERSION` and stays constant across `__version__`."""
    pipeline_version = job_result.PIPELINE_VERSION
    with caplog.at_level(logging.INFO):
        monkeypatch.setattr(job_result, "__version__", "0.0.1")
        job_result.log_job_result(job_result.RoadmapJob.STAGE, "owner/repo", 1, "staged")
        monkeypatch.setattr(job_result, "__version__", "0.0.2")
        job_result.log_job_result(job_result.RoadmapJob.STAGE, "owner/repo", 2, "staged")

    parsed = result_fields(caplog)
    assert len(parsed) == 2
    assert parsed[0]["pipeline"] == str(pipeline_version)
    assert parsed[1]["pipeline"] == str(pipeline_version)


def test_log_job_result_emits_unit_and_hyphen_placeholder(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """`unit` writes the sanitized unit name when passed, else `-`."""
    with caplog.at_level(logging.INFO):
        job_result.log_job_result(
            job_result.RoadmapJob.STAGE, "owner/repo", 1, "staged", unit="stage-123"
        )
        job_result.log_job_result(job_result.RoadmapJob.STAGE, "owner/repo", 2, "staged")

    parsed = result_fields(caplog)
    assert [row["unit"] for row in parsed] == ["stage-123", "-"]


def test_every_roadmap_job_logs_pipeline_and_unit(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Every `RoadmapJob` member emits both `pipeline` and `unit` on its result line."""
    with caplog.at_level(logging.INFO):
        for job in job_result.RoadmapJob:
            job_result.log_job_result(job, "owner/repo", 7, "ok")

    parsed = result_fields(caplog)
    assert len(parsed) == len(job_result.RoadmapJob)
    for row in parsed:
        assert row["pipeline"] == str(job_result.PIPELINE_VERSION)
        assert row["unit"] == "-"
