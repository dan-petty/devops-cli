"""`ValkeyClient.watch_and_run`: one `WATCH` over several keys and one `MULTI`/`EXEC` (#9691).

The writer function of the brain store moves an entry from one hash to another and deletes its
pending proposal, so its transaction must watch 3 keys. `watch_and_write` watches one key and reads
one field of it. A lost race writes nothing and is not tried again, as for `watch_and_write`.
"""

from __future__ import annotations

from typing import Any

import pytest
from fakeredis import FakeServer, FakeValkey

from devops_cli.exceptions.valkey import ValkeyConnectionError
from devops_cli.valkey.client import ValkeyClient
from tests.support.fakes.valkey import valkey_client_on


def test_a_write_over_two_hashes_goes_in_one_multi_block(valkey_server: FakeServer) -> None:
    """The client watches the three keys, reads through the function it gives, and sends each
    command of the decision in one `MULTI`/`EXEC` block."""
    blocks: list[list[list[str]]] = []
    client = valkey_client_on(valkey_server, transactions=blocks)
    other = FakeValkey(server=valkey_server, decode_responses=True)
    other.hset("old", "entry", "1")
    other.hset("pending", "p1", "x")
    seen: list[Any] = []

    def decide(read: Any) -> list[tuple[str, ...]]:
        seen.append(read("HGET", "old", "entry"))
        return [("HSET", "new", "entry", "2"), ("HDEL", "old", "entry"), ("HDEL", "pending", "p1")]

    try:
        written = client.watch_and_run(("new", "old", "pending"), decide)
    finally:
        client.close()

    assert (written, seen, other.hgetall("new"), other.hlen("old"), other.hlen("pending")) == (
        True,
        [b"1"],
        {"entry": "2"},
        0,
        0,
    )
    assert blocks == [
        [
            ["MULTI"],
            ["HSET", "new", "entry", "2"],
            ["HDEL", "old", "entry"],
            ["HDEL", "pending", "p1"],
            ["EXEC"],
        ]
    ]


def test_a_watched_key_that_another_client_changed_writes_nothing(
    valkey_server: FakeServer, valkey_client: ValkeyClient
) -> None:
    """Another client that writes any watched key between the read and the `EXEC` makes the
    transaction write nothing, and the client does not try again."""
    other = FakeValkey(server=valkey_server, decode_responses=True)
    other.hset("old", "entry", "1")
    calls: list[int] = []

    def decide(read: Any) -> list[tuple[str, ...]]:
        calls.append(len(calls))
        read("HGET", "old", "entry")
        other.hset("pending", "p1", "raced")
        return [("HSET", "new", "entry", "2")]

    written = valkey_client.watch_and_run(("new", "old", "pending"), decide)

    assert (written, calls, other.exists("new"), other.hget("pending", "p1")) == (
        False,
        [0],
        0,
        "raced",
    )


def test_a_decision_with_no_command_writes_nothing(valkey_client: ValkeyClient) -> None:
    """A function that gives no command leaves the store as it is, and the result is False."""
    assert valkey_client.watch_and_run(("old",), lambda read: []) is False


def test_a_server_that_goes_away_raises_a_valkey_error(valkey_server: FakeServer) -> None:
    """valkey-py gives a `WatchError` for a connection that fails while the client watches keys.
    The client raises the failure as the `ValkeyError` of its kind, and does not report a lost
    race."""

    def go_away(command: tuple[object, ...]) -> None:
        if command[0] == "WATCH":
            valkey_server.connected = False

    client = valkey_client_on(valkey_server, after_command=go_away)
    try:
        with pytest.raises(ValkeyConnectionError, match="connect"):
            client.watch_and_run(("old", "new"), lambda read: [("HSET", "new", "entry", "2")])
    finally:
        client.close()
