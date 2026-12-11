"""Unit tests for `devops k8s valkey-roadmap-check` (#4563)."""

from __future__ import annotations

from datetime import UTC, datetime

import pytest
from fakeredis import FakeServer
from typer.testing import CliRunner

from devops_cli.commands.k8s import app as k8s_app
from devops_cli.commands.k8s.valkey_roadmap_check import (
    CheckRow,
    run_valkey_roadmap_checks,
)
from devops_cli.roadmap.shared_state import SENTINEL_KEY, SharedState
from tests.support.fakes.valkey import valkey_client_on

runner = CliRunner()


def _server(*, with_sentinel: bool = True) -> FakeServer:
    store = FakeServer(server_type="valkey")
    if with_sentinel:
        assert SharedState(valkey_client_on(store), "42").write_sentinel()
    return store


def test_valkey_roadmap_check_passes_when_all_checks_pass() -> None:
    server = _server(with_sentinel=True)
    router_client = valkey_client_on(server)
    sweep_client = valkey_client_on(server)

    rows = run_valkey_roadmap_checks(
        router_client=router_client,
        sweep_client=sweep_client,
        installation="42",
        perimeter_blocked=lambda: True,
        acl_verified=lambda: (True, "default off; router and sweep scoped"),
        appendonly_value=lambda: "yes",
        clock=lambda: datetime.now(UTC).timestamp(),
        init_sentinel=False,
    )

    assert all(row.passed for row in rows)
    names = {row.check for row in rows}
    assert {"perimeter", "acl", "appendonly", "clock-skew", "shared-window", "sentinel"} <= names


def test_valkey_roadmap_check_fails_and_names_open_namespace_bad_appendonly_and_skew() -> None:
    server = _server(with_sentinel=True)
    router_client = valkey_client_on(server)
    sweep_client = valkey_client_on(server)
    skewed_now = datetime.now(UTC).timestamp() + 90.0

    rows = run_valkey_roadmap_checks(
        router_client=router_client,
        sweep_client=sweep_client,
        installation="42",
        perimeter_blocked=lambda: False,
        acl_verified=lambda: (True, "ok"),
        appendonly_value=lambda: "no",
        clock=lambda: skewed_now,
        init_sentinel=False,
    )

    failed = {row.check: row for row in rows if not row.passed}
    assert {"perimeter", "appendonly", "clock-skew"} == set(failed)
    assert "90" in failed["clock-skew"].result


def test_valkey_roadmap_check_init_sentinel_writes_sentinel_on_new_store() -> None:
    server = _server(with_sentinel=False)
    router_client = valkey_client_on(server)
    sweep_client = valkey_client_on(server)

    rows = run_valkey_roadmap_checks(
        router_client=router_client,
        sweep_client=sweep_client,
        installation="42",
        perimeter_blocked=lambda: True,
        acl_verified=lambda: (True, "ok"),
        appendonly_value=lambda: "yes",
        clock=lambda: datetime.now(UTC).timestamp(),
        init_sentinel=True,
    )

    assert all(row.passed for row in rows)
    assert router_client.execute("EXISTS", SENTINEL_KEY) == 1


def test_valkey_roadmap_check_cli_exits_1_and_names_all_failures(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    bad_rows = [
        CheckRow("perimeter", "valkey-roadmap:6379", "reachable from another namespace", False),
        CheckRow("appendonly", "valkey-roadmap", "appendonly=no", False),
        CheckRow("clock-skew", "valkey-roadmap", "90.0s (limit 5.0s)", False),
    ]
    monkeypatch.setattr(
        "devops_cli.commands.k8s.valkey_roadmap_check._run_live_checks",
        lambda **_kwargs: bad_rows,
    )

    result = runner.invoke(k8s_app, ["valkey-roadmap-check"])

    assert result.exit_code == 1
    for token in ("perimeter", "appendonly", "clock-skew"):
        assert token in result.output


def test_valkey_roadmap_check_cli_dry_run_exits_0() -> None:
    result = runner.invoke(k8s_app, ["valkey-roadmap-check", "--dry-run"])
    assert result.exit_code == 0
    assert "valkey-roadmap-check" in result.output


def test_valkey_roadmap_check_cli_exits_0_when_passing(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    good_rows = [
        CheckRow("perimeter", "valkey-roadmap:6379", "blocked", True),
        CheckRow("acl", "valkey-roadmap", "ok", True),
        CheckRow("appendonly", "valkey-roadmap", "yes", True),
        CheckRow("clock-skew", "valkey-roadmap", "0.01s", True),
        CheckRow("shared-window", "valkey-roadmap", "shared (2/2)", True),
        CheckRow("sentinel", SENTINEL_KEY, "present", True),
    ]
    monkeypatch.setattr(
        "devops_cli.commands.k8s.valkey_roadmap_check._run_live_checks",
        lambda **_kwargs: good_rows,
    )

    result = runner.invoke(k8s_app, ["valkey-roadmap-check"])
    assert result.exit_code == 0


def test_valkey_roadmap_check_live_helpers_cover_perimeter_acl_appendonly_and_runner(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from types import SimpleNamespace

    from devops_cli.commands.k8s.valkey_roadmap_check import (
        _default_perimeter_blocked,
        _live_acl_check,
        _live_appendonly,
        _run_live_checks,
    )
    from devops_cli.exceptions import ValkeyError

    monkeypatch.setattr(
        "devops_cli.commands.k8s.valkey_roadmap_check.probe_from_pod",
        lambda **_kwargs: [SimpleNamespace(reached=False)],
    )
    assert _default_perimeter_blocked(None) is True

    class _FakeClient:
        def __init__(self, responses: list[object]) -> None:
            self._responses = list(responses)

        def execute(self, *_args: object) -> object:
            item = self._responses.pop(0)
            if isinstance(item, Exception):
                raise item
            return item

    ok, msg = _live_acl_check(
        _FakeClient(["PONG"]),  # type: ignore[arg-type]
        _FakeClient(["PONG", ValkeyError("NOPERM")]),  # type: ignore[arg-type]
    )
    assert (ok, "refused delivery write" in msg) == (True, True)

    bad_auth, auth_msg = _live_acl_check(
        _FakeClient([ValkeyError("WRONGPASS")]),  # type: ignore[arg-type]
        _FakeClient([]),  # type: ignore[arg-type]
    )
    assert (bad_auth, "ACL auth failed" in auth_msg) == (False, True)

    bad_write, write_msg = _live_acl_check(
        _FakeClient(["PONG"]),  # type: ignore[arg-type]
        _FakeClient(["PONG", "OK"]),  # type: ignore[arg-type]
    )
    assert (bad_write, "allowed to write" in write_msg) == (False, True)

    assert _live_appendonly(_FakeClient([{"appendonly": "yes"}])) == "yes"  # type: ignore[arg-type]
    assert _live_appendonly(_FakeClient([["appendonly", "no"]])) == "no"  # type: ignore[arg-type]
    assert _live_appendonly(_FakeClient(["unexpected"])) == ""  # type: ignore[arg-type]
    assert _live_appendonly(_FakeClient([ValkeyError("down")])) == "unreadable"  # type: ignore[arg-type]

    server = _server(with_sentinel=True)
    client = valkey_client_on(server)
    monkeypatch.setattr(
        "devops_cli.roadmap.shared_state.shared_state_client",
        lambda: client,
    )
    rows = _run_live_checks(context=None, installation="42", init_sentinel=False)
    assert len(rows) == 6
