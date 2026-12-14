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
@pytest.mark.live()
@pytest.mark.parametrize(
    ("record", "variable", "default"),
    [
        pytest.param("contract", "DEVOPS_CLI_VALKEY_RECORD_PORT", "6390", id="contract"),
        pytest.param("acl", "DEVOPS_CLI_VALKEY_ACL_RECORD_PORT", "6391", id="acl"),
    ],
)
def test_record_valkey_runs(record: str, variable: str, default: str) -> None:
    """Record the Valkey contract exchanges, or the ACL exchanges of `valkey-roadmap` (#9468),
    inside pytest isolation. Each record reads the loopback port of its own server from its
    variable."""
    from tests.support.valkey_recording import record_acl_scenarios, record_scenarios

    recorders = {"contract": record_scenarios, "acl": record_acl_scenarios}
    written = recorders[record](int(os.environ.get(variable, default)))
    assert written.is_file()


@pytest.mark.record
@pytest.mark.live("git")
def test_record_git_runs() -> None:
    """Record git contract transcripts inside pytest isolation."""
    from tests.support.git_recording import TRANSCRIPTS, record_all, write_all

    recorded = record_all()
    write_all(recorded)
    assert len(list(TRANSCRIPTS.iterdir())) >= len(recorded)


@pytest.mark.record
@pytest.mark.live("kube-linter")
def test_record_the_kube_linter_run_over_the_data_folder_fixture() -> None:
    """Record the kube-linter run over the fixture that holds a `.data` folder, with the pattern
    that a scan of the folder gives it (#9856)."""
    from tests.support.scanner_recording import record_kube_linter_data_folder_run

    written = record_kube_linter_data_folder_run(FIXTURES)
    assert written.is_file()


@pytest.mark.record
@pytest.mark.live("kube-linter")
def test_record_the_kube_linter_builds_under_the_data_folder() -> None:
    """Record how many kustomizations kube-linter builds under a `.data` folder with a `file://`
    remote base, with and without the ignore pattern of a scan (#9856)."""
    from tests.support.scanner_recording import record_kube_linter_build_counts

    written = record_kube_linter_build_counts(FIXTURES)
    assert written.is_file()
