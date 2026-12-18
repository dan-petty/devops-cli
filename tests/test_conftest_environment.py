"""The test floor of `tests/conftest.py` isolates the environment of the agent pods (#10353).

The shell of an agent pod of WorkflowTemplates `roadmap-implement` and `roadmap-stage` sets
`DEVOPS_CLI_AI_GATEWAY_URL`, and it passes the variable to `pytest`. A setting variable wins over
the config file, so the test floor removes it, as it removes `DEVOPS_CLI_CONFIG`.
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
_GATEWAY_ONLY_TEST = (
    "tests/ai/test_service_client_configured_urls.py"
    "::test_gateway_only_config_routes_all_calls_to_gateway"
)


@pytest.mark.live("python")
@pytest.mark.timeout(300)
def test_the_test_floor_ignores_the_gateway_url_of_the_agent_pod() -> None:
    """A `DEVOPS_CLI_AI_GATEWAY_URL` in the environment of the shell does not reach a test, so a
    test that reads the gateway URL from its config file passes (#10353)."""
    env = {**os.environ, "DEVOPS_CLI_AI_GATEWAY_URL": "http://127.0.0.1:4100/v1"}
    result = subprocess.run(
        [sys.executable, "-m", "pytest", "-q", "-n", "0", _GATEWAY_ONLY_TEST],
        cwd=REPO_ROOT,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stdout + result.stderr
