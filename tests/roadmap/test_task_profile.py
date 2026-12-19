"""The `task` run profile: a read and report token set and a path allowlist (#10723)."""

from __future__ import annotations

import pytest

from devops_cli.config.constants import (
    CONST_GITHUB_APP_TASK_TOKEN_PERMISSIONS,
    CONST_TASK_WRITE_PATHS,
)
from devops_cli.exceptions.security import SSRFBlockedError
from devops_cli.github.app_installation import (
    SERVICE_PERMISSION_SETS,
    required_installation_permissions,
)
from devops_cli.http.egress import EgressLevel
from devops_cli.http.entry import http_client
from devops_cli.roadmap.task_profile import task_push_refused_paths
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


def test_a_push_to_source_is_refused() -> None:
    assert task_push_refused_paths(["src/devops_cli/cli.py"]) == ["src/devops_cli/cli.py"]


@pytest.mark.parametrize(
    "path",
    [
        ".github/workflows/ci.yml",
        "docs/research/../../src/x.md",
        "docs/research/script.py",
        "docs/research",
        "/docs/research/a.md",
        "config.yaml",
    ],
)
def test_a_path_outside_the_list_or_not_markdown_is_refused(path: str) -> None:
    assert task_push_refused_paths([path]) == [path]


def test_a_markdown_report_under_the_research_path_is_allowed() -> None:
    assert CONST_TASK_WRITE_PATHS == ("docs/research/",)
    assert task_push_refused_paths(["docs/research/finding.md", "docs/research/a/b.md"]) == []


def test_one_refused_path_among_allowed_ones_is_returned() -> None:
    paths = ["docs/research/a.md", "src/x.py"]
    assert task_push_refused_paths(paths) == ["src/x.py"]


def test_the_checked_fetch_refuses_a_private_address(web: WebFake) -> None:
    with pytest.raises(SSRFBlockedError) as raised:
        http_client(EgressLevel.PUBLIC).get("http://127.0.0.1:8200/v1/sys/health")

    assert (raised.value.error_code, web.requested) == ("SSRF_BLOCKED", [])
