"""The Valkey cache tier: an outage turns it off for a cooldown, and a trial turns it on (#2073).

Each test drives the circuit breaker of the tier through the shared Valkey fake, whose server
fails each command while `connected` is False, and through the `clock` fixture, which moves the
wall clock that the breaker reads. No test waits in real time, except the test of a silent host,
which waits one `valkey.timeout` of 0.05 s. The hash, TTL, rename and WATCH commands of the
shared tier of the project brain (#4668) go through the same breaker.
"""

from __future__ import annotations

import logging
import zlib
from typing import TYPE_CHECKING

import pytest
from fakeredis import FakeServer, FakeValkey

from devops_cli.valkey.client import ValkeyClient
from tests.support.fakes.clock import ClockFake
from tests.support.fakes.otlp import FakeCollector
from tests.support.fakes.valkey import (
    SilentValkey,
    bulk_reply,
    serving_valkey,
    valkey_client_on,
)
from tests.support.waits import THREAD_HANDOFF_BOUND_SECONDS, wait_until

if TYPE_CHECKING:
    from pathlib import Path

    from devops_cli.valkey.cache import ValkeyCacheTier

_TIER_LOGGER = "devops_cli.valkey.cache"
# The window of a wait that checks that the listener accepts no second connection.
_QUIET_SECONDS: float = 0.2
_STATE_CHANGE = "The circuit breaker of the Valkey cache tier changed"


def _tier(client: ValkeyClient) -> ValkeyCacheTier:
    """The cache tier over `client`.

    The import is local, so the module loads on a base without the tier.
    """
    from devops_cli.valkey.cache import ValkeyCacheTier

    return ValkeyCacheTier(client)


def _cooldown() -> float:
    """The cooldown of the breaker of the tier, in seconds."""
    from devops_cli.config.defaults import DEFAULT_VALKEY_CACHE_BREAKER_COOLDOWN_SECONDS

    return DEFAULT_VALKEY_CACHE_BREAKER_COOLDOWN_SECONDS


def _changed(old: str, new: str) -> str:
    """The debug record of the tier for one change of the state of its breaker."""
    return f"{_STATE_CHANGE} from {old} to {new}."


def _state_changes(caplog: pytest.LogCaptureFixture) -> list[str]:
    """The records of the tier for the changes of state, in order; not those of failed commands."""
    messages = [record.getMessage() for record in caplog.records if record.name == _TIER_LOGGER]
    return [message for message in messages if message.startswith(_STATE_CHANGE)]


def test_a_valkey_outage_turns_the_cache_tier_off_until_a_trial_after_the_cooldown(
    valkey_server: FakeServer,
    valkey_client: ValkeyClient,
    clock: ClockFake,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Closed, open, the cooldown, half-open and closed again.

    The server holds the value again while the breaker is open, so a read in the cooldown that
    reached Valkey would get it: each such read is a miss, so none reached Valkey.
    """
    valkey_client.set("cached", "value")
    tier = _tier(valkey_client)

    with caplog.at_level(logging.DEBUG, logger=_TIER_LOGGER):
        closed_read = tier.get("cached")
        valkey_server.connected = False
        failed_read = tier.get("cached")
        valkey_server.connected = True
        tier.set("written-in-the-cooldown", "value", ex=60)
        reads_in_the_cooldown = {tier.get("cached") for _ in range(100)}
        clock.shift(_cooldown() - 1)
        last_read_in_the_cooldown = tier.get("cached")
        clock.shift(1)
        trial_read = tier.get("cached")
        tier.set("written-after-the-trial", "value", ex=60)

    assert (
        closed_read,
        failed_read,
        reads_in_the_cooldown,
        last_read_in_the_cooldown,
        trial_read,
    ) == ("value", None, {None}, None, "value")
    assert (
        valkey_client.get("written-in-the-cooldown"),
        valkey_client.get("written-after-the-trial"),
    ) == (None, "value")
    assert _state_changes(caplog) == [
        _changed("closed", "open"),
        _changed("open", "half-open"),
        _changed("half-open", "closed"),
    ]


def test_a_failed_trial_turns_the_cache_tier_off_for_one_more_cooldown(
    valkey_server: FakeServer,
    valkey_client: ValkeyClient,
    clock: ClockFake,
    caplog: pytest.LogCaptureFixture,
) -> None:
    valkey_client.set("cached", "value")
    tier = _tier(valkey_client)

    with caplog.at_level(logging.DEBUG, logger=_TIER_LOGGER):
        valkey_server.connected = False
        tier.get("cached")
        clock.shift(_cooldown())
        failed_trial = tier.get("cached")
        valkey_server.connected = True
        clock.shift(_cooldown() - 1)
        read_in_the_second_cooldown = tier.get("cached")
        clock.shift(1)
        second_trial = tier.get("cached")

    assert (failed_trial, read_in_the_second_cooldown, second_trial) == (None, None, "value")
    assert _state_changes(caplog) == [
        _changed("closed", "open"),
        _changed("open", "half-open"),
        _changed("half-open", "open"),
        _changed("open", "half-open"),
        _changed("half-open", "closed"),
    ]


def test_a_reply_error_leaves_the_cache_tier_on(
    valkey_client: ValkeyClient, caplog: pytest.LogCaptureFixture
) -> None:
    """A server that answers with an error is up, so the next read goes to Valkey."""
    valkey_client.execute("RPUSH", "a-list", "item")
    valkey_client.set("cached", "value")
    tier = _tier(valkey_client)

    with caplog.at_level(logging.DEBUG, logger=_TIER_LOGGER):
        wrong_type_read = tier.get("a-list")
        next_read = tier.get("cached")

    assert (wrong_type_read, next_read, _state_changes(caplog)) == (None, "value", [])


# The reply text of a user whose ACL refuses the command, as `valkey:rag:embedding:*` got it.
_NOPERM = "NOPERM this user has no permissions to access one of the keys used as arguments"


def _refusing_get(monkeypatch: pytest.MonkeyPatch, valkey_client: ValkeyClient) -> None:
    """Make each `get` of `valkey_client` a reply error of a server that answers and refuses."""

    def refuse(_key: str) -> str | None:
        from devops_cli.exceptions.valkey import ValkeyCommandError

        raise ValkeyCommandError(_NOPERM)

    monkeypatch.setattr(valkey_client, "get", refuse)


def _failed_command_records(caplog: pytest.LogCaptureFixture) -> list[logging.LogRecord]:
    """The records of the tier for a failed command, in order."""
    return [
        record
        for record in caplog.records
        if record.name == _TIER_LOGGER
        and "command of the Valkey cache tier failed" in record.getMessage()
    ]


def test_the_first_reply_error_of_an_op_warns_with_the_op_the_label_and_the_reply(
    valkey_client: ValkeyClient,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """A refused command is a degraded state that lasts, so its first one warns at the default
    level: 276,000 refusals of #9210 gave no log line."""
    _refusing_get(monkeypatch, valkey_client)
    tier = _tier(valkey_client)

    with caplog.at_level(logging.DEBUG, logger=_TIER_LOGGER):
        refused = tier.get("valkey:rag:embedding:key")

    records = _failed_command_records(caplog)
    message = " ".join(record.getMessage() for record in records)
    assert (refused, [record.levelno for record in records]) == (None, [logging.WARNING])
    assert ("get" in message, "reply" in message, "NOPERM" in message) == (True, True, True)


def test_the_second_reply_error_of_an_op_stays_at_debug(
    valkey_client: ValkeyClient,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Each later refusal of the same op and label logs at debug only, so a refusal period does
    not flood the log."""
    _refusing_get(monkeypatch, valkey_client)
    tier = _tier(valkey_client)

    with caplog.at_level(logging.DEBUG, logger=_TIER_LOGGER):
        tier.get("valkey:rag:embedding:first")
        caplog.clear()
        second = tier.get("valkey:rag:embedding:second")

    records = _failed_command_records(caplog)
    assert (second, [record.levelno for record in records]) == (None, [logging.DEBUG])


def test_a_reply_error_leaves_the_breaker_closed_and_counts_one_error(
    valkey_client: ValkeyClient, monkeypatch: pytest.MonkeyPatch, otlp: FakeCollector
) -> None:
    """The breaker and the counter do not change: the server answered, so it is up, and the
    refused command is one failed command of its op and label."""
    _refusing_get(monkeypatch, valkey_client)
    tier = _tier(valkey_client)

    refused = tier.get("valkey:brain:v1:key")

    assert (refused, tier.is_open, _errors(otlp)) == (None, False, {("get", "reply"): 1.0})


def _caches_of_one_process(tmp_path: Path) -> tuple[object, object, object, object]:
    """The Valkey tiers of two embeddings engines, one Radar client and the `ai ingest` store.

    The imports are local, so the module loads on a base without the shared tier.
    """
    from devops_cli.ai.rag.embeddings import EmbeddingsEngine
    from devops_cli.ai.rag.library_store import build_library_vector_store
    from devops_cli.security.vulnerability_lookup import CloudflareRadarClient

    store = build_library_vector_store(tmp_path, semantic_needed=False)
    return (
        EmbeddingsEngine()._l2,
        EmbeddingsEngine()._l2,
        CloudflareRadarClient()._l2,
        store.symbol_cache,
    )


@pytest.mark.usefixtures("keyring_store")
def test_the_caches_of_one_process_share_one_cache_tier(tmp_path: Path) -> None:
    """Two engines, a Radar client and the library store hold one tier, so one breaker (#1992)."""
    first_engine, second_engine, radar, symbols = _caches_of_one_process(tmp_path)

    assert (
        first_engine is not None,
        second_engine is first_engine,
        radar is first_engine,
        symbols is first_engine,
    ) == (True, True, True, True)


@pytest.mark.usefixtures("keyring_store")
def test_while_valkey_refuses_a_second_cache_dials_nothing_in_the_cooldown(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    unexpected_loopback_connects: list[str],
) -> None:
    """The first cache's read dials the refusing Valkey once; the other caches dial nothing.

    A service listens on the configured port through the C socket type, as a port-forward to a
    live Valkey does. The guard refuses each dial and reports it, and the service sees none.
    """
    import _socket
    import socket

    from devops_cli.config.settings import reset_settings_cache

    with socket.socket() as service:
        _socket.socket.bind(service, ("127.0.0.1", 0))
        _socket.socket.listen(service)
        service.setblocking(False)
        port = service.getsockname()[1]
        monkeypatch.setenv("DEVOPS_CLI_VALKEY_URL", f"valkey://127.0.0.1:{port}")
        reset_settings_cache()
        caches = _caches_of_one_process(tmp_path)
        try:
            reads = [cache.get(f"key-{index}") for index, cache in enumerate(caches)]
            dials = list(unexpected_loopback_connects)
        finally:
            unexpected_loopback_connects.clear()

    assert (reads, dials) == ([None] * 4, [f"127.0.0.1:{port} (MainThread)"])


@pytest.mark.usefixtures("keyring_store")
@pytest.mark.parametrize(
    ("valkey_timeout", "expected"),
    [
        pytest.param("2.0", (2.0, "default"), id="the-short-default-under-the-read-timeout"),
        pytest.param("0.05", (0.05, 0.05), id="never-longer-than-the-read-timeout"),
    ],
)
def test_the_shared_tier_waits_a_short_time_for_a_connection(
    monkeypatch: pytest.MonkeyPatch,
    valkey_timeout: str,
    expected: tuple[float, object],
) -> None:
    """A command waits `valkey.timeout`; a connection waits the short default, at most as long."""
    from devops_cli.config.defaults import DEFAULT_VALKEY_CACHE_CONNECT_TIMEOUT_SECONDS
    from devops_cli.config.settings import reset_settings_cache
    from devops_cli.valkey.cache import shared_cache_tier

    monkeypatch.setenv("DEVOPS_CLI_VALKEY_TIMEOUT", valkey_timeout)
    reset_settings_cache()
    tier = shared_cache_tier()
    assert tier is not None
    read, connect = expected
    if connect == "default":
        connect = DEFAULT_VALKEY_CACHE_CONNECT_TIMEOUT_SECONDS

    assert (tier.client.timeout, tier.client.connect_timeout) == (read, connect)


@pytest.mark.usefixtures("keyring_store")
def test_a_valkey_url_that_is_not_valid_turns_each_cache_off_with_one_warning(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """The caches run with no Valkey tier, and the process logs one warning that names the setting."""
    from devops_cli.config.settings import reset_settings_cache

    monkeypatch.setenv("DEVOPS_CLI_VALKEY_URL", "valkey://example.com:99999")
    reset_settings_cache()
    with caplog.at_level(logging.WARNING, logger=_TIER_LOGGER):
        tiers = _caches_of_one_process(tmp_path)
    warnings = [
        record.getMessage()
        for record in caplog.records
        if record.name == _TIER_LOGGER and record.levelno == logging.WARNING
    ]

    assert (tiers, len(warnings), "valkey.url" in (warnings or [""])[0]) == (
        (None, None, None, None),
        1,
        True,
    )


# The password of the cache that the configured tier authenticates with.
_PASSWORD = "FAKE-4704-value"


@pytest.mark.usefixtures("keyring_store")
@pytest.mark.parametrize(
    ("valkey_user", "authenticated"),
    [
        pytest.param("sweep", ["AUTH", "sweep", _PASSWORD], id="the-role-user"),
        pytest.param("", ["AUTH", _PASSWORD], id="the-default-user"),
    ],
)
def test_configured_tier_sends_the_user_of_valkey_username(
    monkeypatch: pytest.MonkeyPatch,
    valkey_user: str,
    authenticated: list[str],
) -> None:
    """The tier of the loaded settings authenticates as the ACL user that `valkey.username`
    names, and as the default user when it names none."""
    from devops_cli.config.settings import reset_settings_cache
    from devops_cli.valkey.cache import shared_cache_tier

    monkeypatch.setenv("DEVOPS_CLI_VALKEY_PASSWORD", _PASSWORD)
    monkeypatch.setenv("DEVOPS_CLI_VALKEY_USER", valkey_user)
    with serving_valkey({"GET": bulk_reply(b"value")}) as (port, received):
        monkeypatch.setenv("DEVOPS_CLI_VALKEY_URL", f"valkey://127.0.0.1:{port}")
        reset_settings_cache()
        tier = shared_cache_tier()
        assert tier is not None
        value = tier.get("key")
        tier.client.close()

    assert (value, received) == ("value", [authenticated, ["GET", "key"]])


# ── The commands of the shared tier of the project brain (#4668) ──────────────

# A zlib value, as the shared listing snapshot keeps each record: bytes that are not UTF-8.
_BINARY = zlib.compress(b'{"number": 7, "title": "a record"}' * 8)


def _errors(otlp: FakeCollector) -> dict[tuple[str, str], float]:
    """The failed commands of the tier, by command and error."""
    from devops_cli.telemetry.instruments import VALKEY_CACHE_ERRORS_TOTAL

    counted: dict[tuple[str, str], float] = {}
    for attributes, value in otlp.points(VALKEY_CACHE_ERRORS_TOTAL.name):
        point = (attributes["op"], attributes["error"])
        counted[point] = counted.get(point, 0) + value
    return counted


def test_the_cache_tier_keeps_a_binary_hash_with_a_ttl(
    valkey_server: FakeServer, valkey_client: ValkeyClient
) -> None:
    """The tier writes and reads bytes that are not UTF-8, sets a TTL, removes a field, renames
    the hash and unlinks it."""
    tier = _tier(valkey_client)
    reader = FakeValkey(server=valkey_server)

    written = tier.hset("hash", {"7": _BINARY, "meta": "text"})
    scanned = tier.hscan("hash", 0, 500)
    expired = tier.expire("hash", 60)
    ttl = reader.ttl("hash")
    removed = tier.hdel("hash", "meta", "missing")
    field = tier.hget("hash", "7")
    renamed = tier.rename("hash", "moved")
    unlinked = tier.unlink("moved", "missing")

    assert (written, scanned, expired, 0 < ttl <= 60, removed, field, renamed, unlinked) == (
        2,
        (0, {"7": _BINARY, "meta": b"text"}),
        True,
        True,
        1,
        _BINARY,
        True,
        1,
    )
    assert reader.exists("hash", "moved") == 0


@pytest.mark.usefixtures("clock")
def test_the_cache_tier_reads_a_value_and_its_ttl_in_one_round_trip(
    valkey_server: FakeServer, valkey_client: ValkeyClient, otlp: FakeCollector
) -> None:
    """The tier reads the value and the remaining TTL of a key with one pipeline: a key with a
    TTL of 5 s gives its value and 5,000 ms, a missing key gives no value and -2, and a read
    while Valkey is down gives no answer and counts a failed `get`."""
    FakeValkey(server=valkey_server).set("fact", "value", ex=5)
    tier = _tier(valkey_client)

    held = tier.get_with_ttl("fact")
    missing = tier.get_with_ttl("missing")
    valkey_server.connected = False
    down = tier.get_with_ttl("fact")

    assert (held, missing, down, _errors(otlp)) == (
        ("value", 5000),
        (None, -2),
        None,
        {("get", "connection"): 1.0},
    )


@pytest.mark.usefixtures("clock")
def test_the_cache_tier_reads_a_hash_field_and_its_ttl_in_one_round_trip(
    valkey_server: FakeServer, valkey_client: ValkeyClient, otlp: FakeCollector
) -> None:
    """The tier reads one field of a hash as bytes and the remaining TTL of its key with one
    pipeline: a hash with a TTL of 5 s gives the bytes of the field and 5,000 ms, a hash with no
    TTL gives -1, a missing key gives no value and -2, and a read while Valkey is down gives no
    answer and counts a failed `hget`."""
    writer = FakeValkey(server=valkey_server)
    writer.hset("hash", "7", _BINARY)
    writer.expire("hash", 5)
    writer.hset("kept", "7", b"text")
    tier = _tier(valkey_client)

    held = tier.hget_with_ttl("hash", "7")
    kept = tier.hget_with_ttl("kept", "7")
    missing = tier.hget_with_ttl("missing", "7")
    valkey_server.connected = False
    down = tier.hget_with_ttl("hash", "7")

    assert (held, kept, missing, down, _errors(otlp)) == (
        (_BINARY, 5000),
        (b"text", -1),
        (None, -2),
        None,
        {("hget", "connection"): 1.0},
    )


@pytest.mark.usefixtures("clock")
def test_the_cache_tier_removes_a_key_only_when_it_expires_within_a_bound(
    valkey_server: FakeServer, valkey_client: ValkeyClient, otlp: FakeCollector
) -> None:
    """The tier reads the TTL of a key and removes the key in one script on the server, only
    when the key has less time left than the bound: under a bound of 6,000 ms a key with a TTL
    of 5 s goes, and a key with a TTL of 10 s, a key with no TTL and a missing key stay. A
    removal while Valkey is down gives no answer and counts a failed `unlink`."""
    writer = FakeValkey(server=valkey_server)
    writer.set("soon", "value", ex=5)
    writer.set("later", "value", ex=10)
    writer.set("kept", "value")
    tier = _tier(valkey_client)

    removed = [tier.unlink_if_expiring(key, 6000) for key in ("soon", "later", "kept", "missing")]
    left = sorted(writer.keys("*"))
    valkey_server.connected = False
    down = tier.unlink_if_expiring("later", 60_000)

    assert (removed, left, down, _errors(otlp)) == (
        [1, 0, 0, 0],
        [b"kept", b"later"],
        None,
        {("unlink", "connection"): 1.0},
    )


@pytest.mark.usefixtures("clock")
def test_unlink_if_expiring_keeps_a_key_modified_before_exec(valkey_server: FakeServer) -> None:
    """When another client refreshes a key after PTTL and before EXEC, WatchError aborts the
    UNLINK and `unlink_if_expiring` returns 0 while keeping the refreshed key."""
    writer = FakeValkey(server=valkey_server)
    writer.set("raced", "old", ex=5)

    def refresh_after_pttl(words: tuple[object, ...]) -> None:
        if str(words[0]).upper() == "PTTL":
            writer.set("raced", "fresh", ex=60)

    client = valkey_client_on(valkey_server, after_command=refresh_after_pttl)
    try:
        removed = _tier(client).unlink_if_expiring("raced", 6000)
    finally:
        client.close()

    assert (removed, writer.get("raced")) == (0, b"fresh")


def test_a_writer_whose_watched_key_changed_writes_nothing(
    valkey_server: FakeServer, valkey_client: ValkeyClient
) -> None:
    """A transaction whose key another client changed after the WATCH writes nothing and is not
    tried again; a transaction with no change writes its commands."""
    other = valkey_client_on(valkey_server)
    tier = _tier(valkey_client)
    other.hset("snapshot", {"meta": "first"})
    seen: list[bytes | None] = []

    def lost(meta: bytes | None) -> list[tuple[str, ...]]:
        seen.append(meta)
        other.hset("snapshot", {"meta": "other"})
        return [("HSET", "snapshot", "meta", "mine")]

    def won(meta: bytes | None) -> list[tuple[str, ...]]:
        seen.append(meta)
        return [("HSET", "snapshot", "meta", "mine"), ("EXPIRE", "snapshot", "60")]

    try:
        lost_write = tier.watch_and_write("snapshot", "meta", lost)
        after_the_lost_write = other.hget("snapshot", "meta")
        refused_write = tier.watch_and_write("snapshot", "meta", lambda meta: [])
        won_write = tier.watch_and_write("snapshot", "meta", won)
        after_the_won_write = other.hget("snapshot", "meta")
    finally:
        other.close()

    assert (
        lost_write,
        after_the_lost_write,
        refused_write,
        won_write,
        after_the_won_write,
        seen,
    ) == (False, b"other", False, True, b"mine", [b"first", b"other"])


def test_the_cache_tier_scans_the_keys_of_one_pattern_and_fails_soft(
    valkey_server: FakeServer, valkey_client: ValkeyClient, otlp: FakeCollector
) -> None:
    """One step of `SCAN` gives the keys that match its pattern, as the brain index counts the
    entries of one repository (#4676). While the server is gone, the step gives None and counts
    `scan`, as each other command of the tier does."""
    tier = _tier(valkey_client)
    FakeValkey(server=valkey_server).mset({"index:acme/a:1": "x", "index:acme/ab:1": "x"})

    scanned = tier.scan(0, "index:acme/a:*", 500)
    valkey_server.connected = False
    failed = tier.scan(0, "index:acme/a:*", 500)

    assert (scanned, failed, _errors(otlp)) == (
        (0, ["index:acme/a:1"]),
        None,
        {("scan", "connection"): 1.0},
    )


@pytest.mark.parametrize(
    "last_command",
    [
        pytest.param("WATCH", id="the-watched-read-fails"),
        pytest.param("HGET", id="the-exec-fails"),
    ],
)
def test_a_valkey_that_goes_away_in_a_watch_transaction_opens_the_breaker(
    valkey_server: FakeServer, otlp: FakeCollector, last_command: str
) -> None:
    """valkey-py gives a `WatchError` for a connection that fails while the client watches a
    key. The tier tells it from a lost race: it counts `error="connection"`, opens the breaker
    and gives None, as for each other command that fails."""

    def go_away(command: tuple[object, ...]) -> None:
        if command[0] == last_command:
            valkey_server.connected = False

    client = valkey_client_on(valkey_server, after_command=go_away)
    tier = _tier(client)
    try:
        written = tier.watch_and_write(
            "snapshot", "meta", lambda meta: [("HSET", "snapshot", "meta", "mine")]
        )
    finally:
        client.close()

    assert (written, tier.is_open, _errors(otlp)) == (
        None,
        True,
        {("watch", "connection"): 1.0},
    )


def test_the_cache_tier_reads_a_hash_whose_field_name_is_not_utf8(
    valkey_server: FakeServer, valkey_client: ValkeyClient
) -> None:
    """A field name that is not UTF-8 reads with the replacement character, as a value that is not
    UTF-8 does, and the other fields read as they are."""
    FakeValkey(server=valkey_server).hset("hash", mapping={b"\xff\xfe": b"x", b"7": _BINARY})

    assert _tier(valkey_client).hscan("hash", 0, 500) == (0, {"\ufffd\ufffd": b"x", "7": _BINARY})


def test_a_failed_tier_command_counts_its_command_and_error(
    valkey_server: FakeServer, valkey_client: ValkeyClient, otlp: FakeCollector
) -> None:
    """The first failed command counts `connection`; a command that the open breaker does not
    send counts `open`, and the server gets nothing."""
    tier = _tier(valkey_client)
    valkey_server.connected = False
    scanned = tier.hscan("hash", 0, 500)
    valkey_server.connected = True
    written = tier.hset("hash", {"1": _BINARY})

    assert (scanned, written, FakeValkey(server=valkey_server).exists("hash"), _errors(otlp)) == (
        None,
        None,
        0,
        {("hscan", "connection"): 1.0, ("hset", "open"): 1.0},
    )


@pytest.mark.usefixtures("keyring_store")
def test_a_silent_valkey_times_out_and_opens_the_breaker(
    silent_valkey: SilentValkey, monkeypatch: pytest.MonkeyPatch, otlp: FakeCollector
) -> None:
    """T3: a Valkey host that accepts the connection and answers no command costs one timeout.

    The tier waits at most 0.25 s for a connection and `valkey.timeout` for a reply. A fact read
    through the tiered mapping gets the source value; its Valkey read counts `timeout` and opens
    the breaker, and no later command opens a second connection to the host.
    """
    from cachetools import cached
    from pydantic import TypeAdapter

    from devops_cli.config.defaults import DEFAULT_VALKEY_CACHE_CONNECT_TIMEOUT_SECONDS
    from devops_cli.config.settings import reset_settings_cache
    from devops_cli.valkey.cache import shared_cache_tier
    from devops_cli.valkey.tiered import TieredMapping

    monkeypatch.setenv("DEVOPS_CLI_VALKEY_URL", f"valkey://127.0.0.1:{silent_valkey.port}")
    monkeypatch.setenv("DEVOPS_CLI_VALKEY_TIMEOUT", "0.05")
    reset_settings_cache()
    tier = shared_cache_tier()
    assert tier is not None

    @cached(TieredMapping("valkey:brain:v1:fact:test", TypeAdapter(str), ttl=60), key=str)
    def read(name: str) -> str:
        return f"source {name}"

    reads = (read("a"), read("b"))
    # The accept thread of the listener records the connection; wait for it with the bound.
    accepted = wait_until(lambda: silent_valkey.connections >= 1, THREAD_HANDOFF_BOUND_SECONDS)
    # A second connection would wait in the backlog of the listener. This short window checks
    # that the thread accepts none, and opens only once it has accepted the first.
    second = wait_until(lambda: silent_valkey.connections > 1, _QUIET_SECONDS)

    assert (
        tier.client.connect_timeout <= DEFAULT_VALKEY_CACHE_CONNECT_TIMEOUT_SECONDS,
        reads,
        tier.is_open,
        accepted,
        second,
        _errors(otlp),
    ) == (
        True,
        ("source a", "source b"),
        True,
        True,
        False,
        {("get", "timeout"): 1.0, ("get", "open"): 1.0, ("set", "open"): 2.0},
    )


@pytest.mark.usefixtures("keyring_store")
def test_an_unset_valkey_url_disables_the_shared_tier_with_no_warning_or_dial(
    isolate_devops_cli_config: Path,
    caplog: pytest.LogCaptureFixture,
    unexpected_loopback_connects: list[str],
    otlp: FakeCollector,
) -> None:
    """When `valkey.url` is unset, `shared_cache_tier()` returns None with no warning, dial, or metric."""
    from devops_cli.config.settings import reset_settings_cache
    from devops_cli.valkey.cache import shared_cache_tier

    text = "\n".join(
        line
        for line in isolate_devops_cli_config.read_text(encoding="utf-8").splitlines()
        if not line.startswith("valkey:") and not line.startswith("  url: valkey://")
    )
    isolate_devops_cli_config.write_text(text + "\n", encoding="utf-8")
    reset_settings_cache()

    with caplog.at_level(logging.WARNING, logger=_TIER_LOGGER):
        tiers = (shared_cache_tier(), shared_cache_tier())
    dials = list(unexpected_loopback_connects)

    assert (tiers, caplog.records, dials, _errors(otlp)) == ((None, None), [], [], {})
