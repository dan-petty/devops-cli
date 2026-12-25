"""A `DEVOPS_CLI_*` variable of a manifest sets a setting or a credential (#11622).

A variable that nothing reads has no effect and gives no error, so the value that the manifest
asks for is not the value that the pod uses.
"""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml

from devops_cli.config.env import CREDENTIALS, get_all_env_var_specs
from devops_cli.config.settings import load_settings, reset_settings_cache
from tests.support.manifest_variables import ingest_environment, variables_of


def _unread(variables: dict[str, str]) -> dict[str, str]:
    """The variables that devops-cli does not declare, with the file of each."""
    read = {spec.env_var for spec in get_all_env_var_specs()}
    read |= {name for credential in CREDENTIALS for name in credential.env_vars}
    return {name: file for name, file in variables.items() if name not in read}


def test_each_variable_of_a_manifest_sets_a_setting_or_a_credential() -> None:
    variables = variables_of()

    assert "DEVOPS_CLI_CONFIG" in variables
    assert _unread(variables) == {}


def test_the_check_names_a_variable_that_nothing_reads(tmp_path: Path) -> None:
    """The check finds an entry with a value and one from a Secret, and names the file."""
    container = {
        "env": [
            {"name": "DEVOPS_CLI_AI_MAX_RETRIES", "value": "1"},
            {"name": "DEVOPS_CLI_AI_NO_SUCH_SETTING", "value": "1"},
            {
                "name": "DEVOPS_CLI_NO_SUCH_TOKEN",
                "valueFrom": {"secretKeyRef": {"name": "example", "key": "token"}},
            },
        ]
    }
    manifest = {"kind": "Pod", "spec": {"containers": [container]}}
    (tmp_path / "pod.yaml").write_text(yaml.safe_dump(manifest), "utf-8")

    assert _unread(variables_of(tmp_path)) == {
        "DEVOPS_CLI_AI_NO_SUCH_SETTING": "pod.yaml",
        "DEVOPS_CLI_NO_SUCH_TOKEN": "pod.yaml",
    }


def test_the_ingest_pod_sends_one_embedding_request_at_a_time(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The settings that the `rag-ingest` pod loads from its variables and its mounted
    configuration hold the limit."""
    for name, value in ingest_environment(tmp_path).items():
        monkeypatch.setenv(name, value)
    reset_settings_cache()

    settings = load_settings()

    assert settings.ai.provider == "gateway"
    assert settings.ai.gateway_concurrency == {"embedding": 1}
