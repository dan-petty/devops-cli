"""The test floor of `tests/conftest.py` isolates the environment of the agent pods (#10353).

An agent pod of WorkflowTemplates `roadmap-implement` and `roadmap-stage` sets
`DEVOPS_CLI_AI_GATEWAY_URL` and the address of its proxy (#11328), and its shell or its hooks pass
the variables to `pytest`. A setting variable wins over the config file, so the test floor removes
it, as it removes `DEVOPS_CLI_CONFIG`.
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
_DIRECT_DIAL_TEST = (
    "tests/http/test_http_egress.py::test_each_caller_dials_at_its_level[osv-without-flag]"
)


@pytest.mark.live("python")
@pytest.mark.timeout(300)
def test_the_test_floor_ignores_the_addresses_of_the_agent_pod() -> None:
    """The gateway URL and the proxy of the pod do not reach a test: one that reads the gateway URL
    from its config file passes (#10353), and one that reads the dialled address too (#11328)."""
    env = {
        **os.environ,
        "DEVOPS_CLI_AI_GATEWAY_URL": "http://127.0.0.1:4100/v1",
        "DEVOPS_CLI_EGRESS_PROXY_URL": "http://127.0.0.1:3128",
    }
    result = subprocess.run(
        [sys.executable, "-m", "pytest", "-q", "-n", "0", _GATEWAY_ONLY_TEST, _DIRECT_DIAL_TEST],
        cwd=REPO_ROOT,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stdout + result.stderr
