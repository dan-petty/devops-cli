"""The counts of one runner Job run (#4589): the agent phase writes them to the run folder, and
`publish`, the last container of the Job, writes them as the termination message of its pod."""

from __future__ import annotations

import json
import logging
from pathlib import Path

import pytest

from devops_cli.ai.spend.ledger import track_request_spend
from devops_cli.roadmap.phases.files import RunFolders
from devops_cli.roadmap.phases.run_counts import (
    RunCounts,
    report_run_counts,
    tallied_run,
    write_run_counts,
)

COUNTS = RunCounts(
    requests=12,
    input_tokens=3400,
    output_tokens=560,
    tool_calls=7,
    stop_reason="limit_reached",
    limit="max_requests",
)


@pytest.fixture
def folders(tmp_path: Path) -> RunFolders:
    """A run folder, and the empty file that the kubelet mounts for the termination message."""
    message = tmp_path / "termination-log"
    message.touch()
    return RunFolders(tmp_path / "run", termination_message=message)


def test_publish_writes_the_counts_of_the_agent_phase_as_the_termination_message(
    folders: RunFolders,
) -> None:
    write_run_counts(folders.make().make_out(), COUNTS)

    report_run_counts(folders)

    text = folders.termination_message.read_text(encoding="utf-8")
    assert len(text.encode("utf-8")) < 4096
    assert json.loads(text) == {
        "requests": 12,
        "input_tokens": 3400,
        "output_tokens": 560,
        "tool_calls": 7,
        "stop_reason": "limit_reached",
        "limit": "max_requests",
    }


def test_the_tally_sums_the_model_calls_that_the_spend_ledger_records() -> None:
    with tallied_run() as tally:
        track_request_spend(
            provider="gateway",
            server="default",
            model="example-model",
            prompt_tokens=100,
            completion_tokens=20,
            request_count=3,
        )
        track_request_spend(
            provider="gateway",
            server="default",
            model="example-model",
            prompt_tokens=50,
            completion_tokens=5,
        )
        track_request_spend(
            provider="gateway",
            server="default",
            model="example-model",
            prompt_tokens=999,
            completion_tokens=999,
            cached=True,
        )

    counts = tally.counts(stop_reason="done", tool_calls=2)

    assert (counts.requests, counts.input_tokens, counts.output_tokens) == (4, 150, 25)
    assert (counts.tool_calls, counts.stop_reason, counts.limit) == (2, "done", "")


def test_a_round_with_no_agent_phase_writes_no_termination_message(folders: RunFolders) -> None:
    report_run_counts(folders)

    assert folders.termination_message.read_text(encoding="utf-8") == ""


def test_outside_a_pod_there_is_no_termination_message(tmp_path: Path) -> None:
    folders = RunFolders(tmp_path / "run", termination_message=tmp_path / "absent")
    write_run_counts(folders.make().make_out(), COUNTS)

    report_run_counts(folders)

    assert not folders.termination_message.exists()


def test_a_counts_file_with_other_text_is_not_copied(
    folders: RunFolders, caplog: pytest.LogCaptureFixture
) -> None:
    """The agent container writes the run folder, so `publish` copies the counts alone."""
    write_run_counts(folders.make().make_out(), COUNTS)
    (folders.out / "counts.json").write_text(
        json.dumps({**COUNTS.model_dump(), "answer": "text of a tool answer"}), encoding="utf-8"
    )

    report_run_counts(folders)

    assert folders.termination_message.read_text(encoding="utf-8") == ""
    assert [r.levelno for r in caplog.records] == [logging.WARNING]
