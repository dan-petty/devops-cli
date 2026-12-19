"""The `task` run profile: a read and report token set (#10723)."""

from __future__ import annotations

import pytest

from devops_cli.config.constants import (
    CONST_GITHUB_APP_TASK_TOKEN_PERMISSIONS,
)
from devops_cli.exceptions.security import SSRFBlockedError
from devops_cli.github.app_installation import (
    SERVICE_PERMISSION_SETS,
    required_installation_permissions,
)
from devops_cli.http.egress import EgressLevel
from devops_cli.http.entry import http_client
from tests.support.fakes.http import WebFake


def test_the_task_token_holds_three_permissions_and_no_write_to_code() -> None:
    assert CONST_GITHUB_APP_TASK_TOKEN_PERMISSIONS == {
        "contents": "read",
        "issues": "write",
        "pull_requests": "write",
    }


def test_the_installation_grant_check_covers_the_task_set() -> None:
    names = [name for name, _ in SERVICE_PERMISSION_SETS]
    assert "CONST_GITHUB_APP_TASK_TOKEN_PERMISSIONS" in names
    # The set adds no level that another set does not already need.
    assert required_installation_permissions([CONST_GITHUB_APP_TASK_TOKEN_PERMISSIONS]) == dict(
        CONST_GITHUB_APP_TASK_TOKEN_PERMISSIONS
    )


def test_the_checked_fetch_refuses_a_private_address(web: WebFake) -> None:
    with pytest.raises(SSRFBlockedError) as raised:
        http_client(EgressLevel.PUBLIC).get("http://127.0.0.1:8200/v1/sys/health")

    assert (raised.value.error_code, web.requested) == ("SSRF_BLOCKED", [])
