"""`devops roadmap halt` shows the halt of an installation and clears it only with `--confirm`.

A refusal of the identity halts each round of the installation with the key
`roadmap:v1:halt:<installation>` of `valkey-roadmap`, which has no TTL (#4563). The tests reach
the in-memory store that `roadmap_state_valkey` installs as the tier of the roadmap state.
"""

from __future__ import annotations

from typing import Any

import pytest
from fakeredis import FakeServer, FakeValkey

from devops_cli.roadmap.shared_state import SharedState
from tests.support.fakes.valkey import valkey_client_on

_KEY = "roadmap:v1:halt:4563"
_RECORD = '{"repo": "example/repository", "kind": "GitHubAuthError"}'

pytestmark = pytest.mark.usefixtures("roadmap_state_valkey")


def _halt(server: FakeServer) -> None:
    assert SharedState(valkey_client_on(server), "4563").halt(_RECORD)


def test_the_halt_shows_its_record(cli: Any, valkey_server: FakeServer) -> None:
    _halt(valkey_server)

    result = cli("roadmap", "halt", "--installation", "4563")

    assert (result.exit_code, _RECORD in result.output, _KEY in result.output) == (0, True, True)


def test_an_installation_with_no_halt_says_so(cli: Any) -> None:
    result = cli("roadmap", "halt", "--installation", "4563")

    assert (result.exit_code, "has no halt" in result.output) == (0, True)


def test_a_clear_without_confirm_keeps_the_halt(cli: Any, valkey_server: FakeServer) -> None:
    _halt(valkey_server)

    result = cli("roadmap", "halt", "--installation", "4563", "--clear")

    assert (result.exit_code, "--confirm" in result.output) == (0, True)
    assert FakeValkey(server=valkey_server, decode_responses=True).get(_KEY) == _RECORD


def test_a_clear_with_confirm_deletes_the_halt(cli: Any, valkey_server: FakeServer) -> None:
    _halt(valkey_server)

    result = cli("roadmap", "halt", "--installation", "4563", "--clear", "--confirm")

    assert (result.exit_code, "Deleted" in result.output) == (0, True)
    assert FakeValkey(server=valkey_server, decode_responses=True).exists(_KEY) == 0


def test_a_store_that_does_not_answer_exits_75(cli: Any, valkey_server: FakeServer) -> None:
    valkey_server.connected = False

    result = cli("roadmap", "halt", "--installation", "4563")

    assert result.exit_code == 75


def test_the_dry_run_names_the_key_and_sends_no_command(
    cli: Any, valkey_server: FakeServer
) -> None:
    valkey_server.connected = False

    result = cli("roadmap", "halt", "--installation", "4563", "--clear", "--dry-run")

    assert (result.exit_code, f"DEL {_KEY}" in result.output) == (0, True)


def test_no_installation_is_a_usage_error(cli: Any, config: Any) -> None:
    config(service={"github_app": {"installation_id": None}})

    result = cli("roadmap", "halt")

    assert (result.exit_code, "--installation" in result.output) == (2, True)


def test_the_help_names_clear_and_confirm(cli: Any) -> None:
    result = cli("roadmap", "halt", "--help")

    assert (result.exit_code, "--clear" in result.output, "--confirm" in result.output) == (
        0,
        True,
        True,
    )
