"""Tests for devops k8s bootstrap-mattermost command."""

from __future__ import annotations

import json
import socket
import subprocess
from pathlib import Path
from typing import Any

import pytest
from typer.testing import CliRunner

from devops_cli.commands.k8s.mattermost_bootstrap import bootstrap_mattermost
from devops_cli.dry_run import get_dry_run_class
from devops_cli.k8s.manifest_plans import plan_k8s_bootstrap_mattermost
from devops_cli.main import app
from tests.support.fakes.keyring import FakeKeyring
from tests.support.fakes.process import ProcessAnswer, ProcessCall, ProcessFake

runner = CliRunner()


@pytest.fixture
def block_external_calls(monkeypatch: pytest.MonkeyPatch) -> None:
    """Ensure no real subprocess, socket, or process executions occur during dry-run."""

    def _fail_process(*args: Any, **kwargs: Any) -> Any:
        raise AssertionError(f"Unexpected process invocation: {args}, {kwargs}")

    def _fail_socket(*args: Any, **kwargs: Any) -> Any:
        raise AssertionError(f"Unexpected socket call: {args}, {kwargs}")

    monkeypatch.setattr(subprocess, "run", _fail_process)
    monkeypatch.setattr(subprocess, "Popen", _fail_process)
    monkeypatch.setattr(socket, "socket", _fail_socket)
    monkeypatch.setattr(socket, "create_connection", _fail_socket)


def test_bootstrap_mattermost_classification() -> None:
    """Verify that bootstrap-mattermost carries request-plan dry-run class."""
    cls = get_dry_run_class(bootstrap_mattermost)
    assert cls == "request-plan"


def test_plan_k8s_bootstrap_mattermost() -> None:
    """Verify plan_k8s_bootstrap_mattermost returns planned requests."""
    plans = plan_k8s_bootstrap_mattermost(team="homelab", context="homelab-k3s", push_secrets=True)
    assert len(plans) == 3
    assert plans[0].target == "pods"
    assert "--field-selector=status.phase=Running" in plans[0].argv
    assert plans[1].target == "exec"
    assert plans[2].target == "secrets"


def test_bootstrap_mattermost_dry_run(block_external_calls: None, environment_repo: Path) -> None:
    """Executing --dry-run prints request plan and makes zero external requests."""
    res = runner.invoke(app, ["k8s", "bootstrap-mattermost", "--dry-run"])
    assert res.exit_code == 0, f"Command failed with output:\n{res.output}"
    assert "Planned requests" in res.output or "kubectl" in res.output


def test_bootstrap_mattermost_no_pod(process_fake: ProcessFake, environment_repo: Path) -> None:
    """Verify failure when no Mattermost pod is found."""
    process_fake.answer("kubectl", ProcessAnswer(returncode=0, stdout=""))

    res = runner.invoke(app, ["k8s", "bootstrap-mattermost"])
    assert res.exit_code == 1
    assert "No Mattermost pod found" in res.output


_POD_LIST_JSON = json.dumps(
    {"items": [{"metadata": {"name": "mattermost-pod-123"}, "status": {"phase": "Running"}}]}
)
# Recorded shape of `mmctl --local user list --json`: bot users set `is_bot: true`,
# while human accounts omit `is_bot` (treated as false).
_USER_LIST_JSON = json.dumps(
    [
        {"id": "bot_calls_id", "username": "calls", "is_bot": True, "roles": "system_user"},
        {
            "id": "admin_user_id",
            "username": "admin",
            "email": "admin@example.com",
            "roles": "system_admin system_user",
        },
    ]
)

_FULL_FLOW_TABLE = [
    ("get pods", _POD_LIST_JSON),
    ("user list --json", _USER_LIST_JSON),
    ("team list --json", json.dumps([{"id": "team123", "name": "homelab"}])),
    (
        "channel list",
        json.dumps(
            [
                {"id": "chan_alerts", "name": "alerts"},
                {"id": "chan_deploys", "name": "deploys"},
            ]
        ),
    ),
    ("webhook list", "[]"),
    ("webhook create-incoming", json.dumps({"id": "hook_token_abc"})),
    ("apply", "secret/configured"),
]


def _handle_full_flow_cmd(call: ProcessCall) -> ProcessAnswer:
    cmd_str = " ".join(call.argv)
    if "get" in call.argv and "secret" in call.argv:
        return ProcessAnswer(returncode=1, stderr="NotFound")
    for key, val in _FULL_FLOW_TABLE:
        if key in cmd_str:
            return ProcessAnswer(returncode=0, stdout=val)
    return ProcessAnswer(returncode=0, stdout="{}")


def test_bootstrap_mattermost_full_flow(
    process_fake: ProcessFake,
    keyring_store: FakeKeyring,
    monkeypatch: pytest.MonkeyPatch,
    environment_repo: Path,
) -> None:
    """Verify full onboarding execution: team, channels, webhooks, keyring, push."""
    monkeypatch.setenv("DEVOPS_CLI_ARGOCD_GITHUB_APP_ID", "123456")
    monkeypatch.setenv("DEVOPS_CLI_ARGOCD_GITHUB_APP_INSTALLATION_ID", "7890123")
    keyring_store.values.update(
        {
            "argocd_github_app_private_key": "argocd-key",
        }
    )

    process_fake.answer("kubectl", _handle_full_flow_cmd)

    res = runner.invoke(app, ["k8s", "bootstrap-mattermost"])
    assert res.exit_code == 0, f"Failed: {res.output}"
    assert "Mattermost bootstrap complete" in res.output

    # Check keyring values
    assert keyring_store.values.get("mattermost_alerts_hook") == "hook_token_abc"
    assert keyring_store.values.get("mattermost_deploys_hook") == "hook_token_abc"
    assert "mattermost_command_token" not in keyring_store.values
    assert not any("command" in c.argv for c in process_fake.calls)

    # Check secret push applied secrets
    assert any(c.argv[:2] == ("kubectl", "apply") for c in process_fake.calls)


def test_uses_stdlib_json_and_has_no_extract_json_payload() -> None:
    """`mattermost_bootstrap.py` parses with `json.loads` and removes `_extract_json_payload` (#8731)."""
    from devops_cli.commands.k8s import mattermost_bootstrap
    from tests.support.paths import REPO_ROOT

    assert not hasattr(mattermost_bootstrap, "_extract_json_payload")
    source = (
        REPO_ROOT / "src" / "devops_cli" / "commands" / "k8s" / "mattermost_bootstrap.py"
    ).read_text(encoding="utf-8")
    assert "json.loads" in source
    assert "_extract_json_payload" not in source


def test_find_admin_user_id_selects_from_is_bot_and_preferred_user() -> None:
    """User selection reads `is_bot`, treats missing as false, and has no fixed bot-name list (#8731)."""
    import typer

    from devops_cli.commands.k8s.mattermost_bootstrap import _find_admin_user_id

    # Admin user match after an earlier non-bot user.
    users = [
        {"id": "u_first", "username": "alice", "is_bot": False},
        {"id": "u_second", "username": "bob", "is_bot": False},
    ]
    assert _find_admin_user_id(users, preferred_user="bob") == "u_second"

    # Bot before non-bot with no --admin-user match picks first non-bot.
    with_leading_bot = [
        {"id": "b1", "username": "notifier", "is_bot": True},
        {"id": "u1", "username": "alice", "is_bot": False},
    ]
    assert _find_admin_user_id(with_leading_bot, preferred_user="missing") == "u1"

    # Missing is_bot reads as false.
    assert _find_admin_user_id([{"id": "u_no_flag", "username": "alice"}]) == "u_no_flag"

    # Fixed bot-name list is gone: a user named `calls` with is_bot=False is selected.
    assert (
        _find_admin_user_id([{"id": "u_calls", "username": "calls", "is_bot": False}]) == "u_calls"
    )

    # All users are bots -> exit 1.
    with pytest.raises(typer.Exit) as exc_bots:
        _find_admin_user_id([{"id": "b1", "username": "bot", "is_bot": True}])
    assert exc_bots.value.exit_code == 1

    # Non-list payload and missing id on create fail fast.
    from devops_cli.commands.k8s.mattermost_bootstrap import _expect_id_field, _expect_json_list

    with pytest.raises(typer.Exit) as exc_list:
        _expect_json_list({"not": "a list"}, "mmctl user list")
    assert exc_list.value.exit_code == 1
    with pytest.raises(typer.Exit) as exc_id:
        _expect_id_field({"name": "missing-id"}, "mmctl team create")
    assert exc_id.value.exit_code == 1


def test_resolve_mattermost_pod_falls_back_on_empty_or_non_json_answer(
    process_fake: ProcessFake,
) -> None:
    """Empty or invalid JSON on the first selector moves to the second selector (#8731)."""
    from devops_cli.commands.k8s import mattermost_bootstrap

    for bad_stdout in ("", "not json"):
        seen: list[tuple[str, ...]] = []

        def _handler(
            call: ProcessCall, *, _bad: str = bad_stdout, _seen: list[tuple[str, ...]] = seen
        ) -> ProcessAnswer:
            _seen.append(call.argv)
            if len(_seen) == 1:
                return ProcessAnswer(returncode=0, stdout=_bad)
            return ProcessAnswer(returncode=0, stdout=_POD_LIST_JSON)

        process_fake.answer("kubectl", _handler)
        assert mattermost_bootstrap._resolve_mattermost_pod(None) == "mattermost-pod-123"
        assert len(seen) == 2


def test_mmctl_failures_empty_invalid_json_and_nonzero_exit_fail_fast(
    process_fake: ProcessFake,
    keyring_store: FakeKeyring,
) -> None:
    """Empty output, non-JSON output, or nonzero exit from mmctl prints error and exits 1 (#8731)."""

    # Empty user list -> exit 1.
    def _empty_users(call: ProcessCall) -> ProcessAnswer:
        if "get" in call.argv and "pods" in call.argv:
            return ProcessAnswer(returncode=0, stdout=_POD_LIST_JSON)
        return ProcessAnswer(returncode=0, stdout="")

    process_fake.answer("kubectl", _empty_users)
    res_empty = runner.invoke(app, ["k8s", "bootstrap-mattermost", "--no-push-secrets"])
    assert res_empty.exit_code == 1
    assert "empty" in res_empty.output.lower()

    # Nonzero exit status with valid JSON -> exit 1.
    def _nonzero_users(call: ProcessCall) -> ProcessAnswer:
        if "get" in call.argv and "pods" in call.argv:
            return ProcessAnswer(returncode=0, stdout=_POD_LIST_JSON)
        return ProcessAnswer(returncode=1, stdout=_USER_LIST_JSON)

    process_fake.answer("kubectl", _nonzero_users)
    res_nonzero = runner.invoke(app, ["k8s", "bootstrap-mattermost", "--no-push-secrets"])
    assert res_nonzero.exit_code == 1
    assert "exit status 1" in res_nonzero.output.lower()

    # Non-JSON team create -> exit 1.
    def _bad_team_create(call: ProcessCall) -> ProcessAnswer:
        cmd_str = " ".join(call.argv)
        if "get pods" in cmd_str:
            return ProcessAnswer(returncode=0, stdout=_POD_LIST_JSON)
        if "user list --json" in cmd_str:
            return ProcessAnswer(returncode=0, stdout=_USER_LIST_JSON)
        if "team list --json" in cmd_str:
            return ProcessAnswer(returncode=0, stdout="[]")
        if "team create" in cmd_str:
            return ProcessAnswer(returncode=0, stdout="not json")
        return ProcessAnswer(returncode=0, stdout="[]")

    process_fake.answer("kubectl", _bad_team_create)
    res_bad_team = runner.invoke(app, ["k8s", "bootstrap-mattermost", "--no-push-secrets"])
    assert res_bad_team.exit_code == 1
    assert "invalid json" in res_bad_team.output.lower()


def _handle_missing_resources_cmd(cmd: list[str]) -> str:
    cmd_str = " ".join(cmd)
    table = [
        ("get pods", _POD_LIST_JSON),
        ("user list --json", _USER_LIST_JSON),
        ("team create", json.dumps({"id": "team_created_123", "name": "homelab"})),
        ("channel create", json.dumps({"id": "channel_created_456"})),
        ("webhook create-incoming", json.dumps({"id": "hook_token_abc"})),
        ("team list", "[]"),
        ("channel list", "[]"),
        ("webhook list", "[]"),
    ]
    for key, val in table:
        if key in cmd_str:
            return val
    return "{}"


def _handle_existing_resources_cmd(cmd: list[str]) -> str:
    cmd_str = " ".join(cmd)
    table = [
        ("get pods", _POD_LIST_JSON),
        ("user list --json", _USER_LIST_JSON),
        ("team list", json.dumps([{"id": "team123", "name": "homelab"}])),
        (
            "channel list",
            json.dumps(
                [
                    {"id": "chan_alerts", "name": "alerts"},
                    {"id": "chan_deploys", "name": "deploys"},
                ]
            ),
        ),
        (
            "webhook list",
            json.dumps(
                [
                    {
                        "id": "existing_alert_token",
                        "channel_id": "chan_alerts",
                        "channel_locked": True,
                    },
                    {
                        "id": "existing_deploy_token",
                        "channel_id": "chan_deploys",
                        "channel_locked": True,
                    },
                ]
            ),
        ),
    ]
    for key, val in table:
        if key in cmd_str:
            return val
    return "{}"


def test_bootstrap_mattermost_creates_missing_team_and_channels(
    process_fake: ProcessFake, keyring_store: FakeKeyring
) -> None:
    """Verify team and channel creation when they do not already exist."""

    def _handler(call: ProcessCall) -> ProcessAnswer:
        return ProcessAnswer(returncode=0, stdout=_handle_missing_resources_cmd(list(call.argv)))

    process_fake.answer("kubectl", _handler)
    res = runner.invoke(app, ["k8s", "bootstrap-mattermost", "--no-push-secrets"])
    assert res.exit_code == 0
    assert "Creating Mattermost team 'homelab'..." in res.output
    assert "Creating channel 'alerts'..." in res.output
    assert "Creating channel 'deploys'..." in res.output


def test_bootstrap_mattermost_reuses_existing_resources(
    process_fake: ProcessFake, keyring_store: FakeKeyring
) -> None:
    """Verify idempotency when webhooks already exist and no slash command is created."""

    def _handler(call: ProcessCall) -> ProcessAnswer:
        return ProcessAnswer(returncode=0, stdout=_handle_existing_resources_cmd(list(call.argv)))

    process_fake.answer("kubectl", _handler)
    res = runner.invoke(app, ["k8s", "bootstrap-mattermost", "--no-push-secrets"])
    assert res.exit_code == 0
    assert keyring_store.values.get("mattermost_alerts_hook") == "existing_alert_token"
    assert keyring_store.values.get("mattermost_deploys_hook") == "existing_deploy_token"
    assert "mattermost_command_token" not in keyring_store.values
    assert not any("command" in c.argv for c in process_fake.calls)


def test_first_running_pod_skips_ended_pods() -> None:
    """Ended pods sorting first are skipped in favor of the Running pod (#7377)."""
    from devops_cli.commands.k8s.mattermost_bootstrap import _first_running_pod

    items = [
        {"metadata": {"name": "mattermost-old"}, "status": {"phase": "Succeeded"}},
        {"metadata": {"name": "mattermost-err"}, "status": {"phase": "Failed"}},
        {"metadata": {"name": "mattermost-live"}, "status": {"phase": "Running"}},
    ]
    assert _first_running_pod(items) == "mattermost-live"


def test_resolve_mattermost_pod_requests_running_phase(process_fake: ProcessFake) -> None:
    """Both selector lookups request `--field-selector=status.phase=Running` (#7377)."""
    from devops_cli.commands.k8s import mattermost_bootstrap

    seen: list[tuple[str, ...]] = []

    def _handler(call: ProcessCall) -> ProcessAnswer:
        seen.append(call.argv)
        payload = (
            {"items": []}
            if len(seen) == 1
            else {"items": [{"metadata": {"name": "mm-run"}, "status": {"phase": "Running"}}]}
        )
        return ProcessAnswer(returncode=0, stdout=json.dumps(payload))

    process_fake.answer("kubectl", _handler)
    pod = mattermost_bootstrap._resolve_mattermost_pod(None)
    assert pod == "mm-run"
    assert len(seen) == 2
    assert all("--field-selector=status.phase=Running" in cmd for cmd in seen)


# Scans mutated source strings in plans.py and flags generated mutmut variants.
@pytest.mark.mutation_skip
def test_source_scan_finds_no_unfiltered_pod_list_first_item_lookup() -> None:
    """No `kubectl get pods` lookup with `.items[0]` lacks `--field-selector=status.phase=Running` (#7377)."""
    from tests.support.paths import REPO_ROOT

    src_root = REPO_ROOT / "src" / "devops_cli"
    offenders: list[str] = []
    for path in sorted(src_root.rglob("*.py")):
        lines = path.read_text(encoding="utf-8").splitlines()
        for idx, line in enumerate(lines):
            if ".items[0]" in line and "jsonpath=" in line:
                window = "\n".join(lines[max(0, idx - 10) : idx + 2])
                if '"pods"' in window and "--field-selector=status.phase=Running" not in window:
                    offenders.append(f"{path.relative_to(REPO_ROOT)}:{idx + 1}")
    assert offenders == []
