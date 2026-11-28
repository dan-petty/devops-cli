"""Opt-in live recording tests for scanner, Docker, Valkey, and git fixtures (#5083)."""

from __future__ import annotations

import os

import pytest

from tests.support.paths import FIXTURES


@pytest.mark.record
@pytest.mark.live("semgrep")
def test_record_scanner_runs() -> None:
    """Record scanner runs, findings runs, and canary outputs inside pytest isolation."""
    from tests.support.scanner_recording import record_scanner_fixtures

    written = record_scanner_fixtures(FIXTURES, tree_base=FIXTURES / "scanner_runs" / "trees")
    assert all(path.is_file() for path in written.values())


@pytest.mark.record
@pytest.mark.live("docker")
def test_record_docker_engine_runs() -> None:
    """Record Docker Engine API contract exchanges inside pytest isolation."""
    from tests.support.docker_engine_recording import RECORD, record_scenarios

    record_scenarios()
    assert RECORD.is_file()


@pytest.mark.record
@pytest.mark.live("valkey-server")
def test_record_valkey_runs() -> None:
    """Record Valkey contract exchanges inside pytest isolation."""
    from tests.support.valkey_recording import RECORD, record_scenarios

    port = int(os.environ.get("DEVOPS_CLI_VALKEY_RECORD_PORT", "6390"))
    record_scenarios(port)
    assert RECORD.is_file()


@pytest.mark.record
@pytest.mark.live("git")
def test_record_git_runs() -> None:
    """Record git contract transcripts inside pytest isolation."""
    from tests.support.git_recording import TRANSCRIPTS, record_all, write_all

    recorded = record_all()
    write_all(recorded)
    assert len(list(TRANSCRIPTS.iterdir())) >= len(recorded)
