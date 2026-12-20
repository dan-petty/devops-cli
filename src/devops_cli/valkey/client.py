"""Valkey access: valkey-py behind the egress check and the repo's exception types.

valkey-py resolves the host itself when it dials, so a check that resolves the host before the
dial leaves a window: a rebinding DNS server can give the dial an address that the check did not
see. The connection classes here resolve the host once, when they dial, with `vet_addresses` at
the private egress level, and connect only to the vetted IP literals. Valkey is an internal
service, so every address but a cloud metadata address and a scoped IPv6 address is admitted. This
includes the link-local 169.254.1.2 that a rootless Podman container reaches its host at.

The pool decodes each reply as UTF-8, which would spoil a binary value such as a zlib record of
the shared listing snapshot. A read of a hash value (`hget`, `hget_with_ttl`, `hscan`) sends
valkey-py's per-command option `NEVER_DECODE`, so the value comes back as bytes; a write of bytes
needs no option (#4668).
"""

from __future__ import annotations

import ipaddress
import secrets
import socket
from collections.abc import Callable, Iterator, Mapping, Sequence
from contextlib import contextmanager
from itertools import batched
from typing import Any, Protocol, runtime_checkable

import httpcore2
import valkey
from valkey import exceptions as valkey_exceptions
from valkey.client import NEVER_DECODE
from valkey.connection import Connection, SSLConnection
from valkey.lock import Lock

from devops_cli.config.defaults import (
    DEFAULT_VALKEY_PIPELINE_CHUNK_COMMANDS,
)
from devops_cli.exceptions import SSRFBlockedError
from devops_cli.exceptions.valkey import (
    ValkeyAuthenticationError,
    ValkeyCommandError,
    ValkeyConnectionError,
    ValkeyTimeoutError,
)
from devops_cli.http.egress import EgressLevel, vet_addresses
from devops_cli.valkey.endpoint import ValkeyEndpoint


class _VettedConnection(Connection):
    """A valkey-py connection that resolves its host once for each dial and dials a vetted address.

    valkey-py's own dial would resolve the host again. This dial tries each address that
    `vet_addresses` returns, in answer order, as `socket.create_connection` tries the answers of a
    name, and raises the last failure. An unsafe answer raises `SSRFBlockedError` and a failed lookup
    raises `httpcore2.ConnectError`, before a socket opens. valkey-py does not catch either, and
    `_valkey_failures` makes each a `ValkeyConnectionError`. The client sets no keepalive options,
    so the dial sets none.
    """

    def _connect(self) -> socket.socket:
        failures: list[OSError] = []
        for address in vet_addresses(self.host, self.port, EgressLevel.PRIVATE):
            ip_version = ipaddress.ip_address(address).version
            sock = socket.socket(socket.AF_INET6 if ip_version == 6 else socket.AF_INET)
            try:
                sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
                sock.settimeout(self.socket_connect_timeout)
                sock.connect((address, self.port))
            except OSError as exc:
                sock.close()
                failures.append(exc)
                continue
            except BaseException:
                sock.close()
                raise
            sock.settimeout(self.socket_timeout)
            return sock
        raise failures[-1]


class _VettedSSLConnection(SSLConnection, _VettedConnection):
    """The TLS connection: `SSLConnection` wraps the socket of the vetted dial.

    `SSLConnection._connect` gets its socket from the next class in the method resolution order,
    which is `_VettedConnection`. The TCP connection goes to the vetted IP literal. The handshake
    sends `self.host`, the name of the endpoint, as the server name and checks the certificate
    against it.
    """


@contextmanager
def _valkey_failures(host: str, port: int, timeout: float) -> Iterator[None]:
    """Raise the repo's ValkeyError family for a failure valkey-py or the egress check reports."""
    try:
        yield
    except SSRFBlockedError as exc:
        raise ValkeyConnectionError(
            f"The egress check refuses Valkey at {host}:{port}: {exc.details['reason']}.",
            host=host,
            port=port,
        ) from exc
    except httpcore2.ConnectError as exc:
        raise ValkeyConnectionError(
            f"Cannot resolve the Valkey host {host}: {exc}", host=host, port=port
        ) from exc
    except valkey_exceptions.AuthenticationError as exc:
        raise ValkeyAuthenticationError(
            f"Authentication failed for Valkey at {host}:{port}: {exc}", host=host, port=port
        ) from exc
    except valkey_exceptions.TimeoutError as exc:
        raise ValkeyTimeoutError(
            f"Valkey at {host}:{port} timed out after {timeout}s.",
            timeout_seconds=timeout,
            details={"host": host, "port": port},
        ) from exc
    except valkey_exceptions.ConnectionError as exc:
        raise ValkeyConnectionError(
            f"Failed to connect to Valkey at {host}:{port}: {exc}", host=host, port=port
        ) from exc
    except valkey_exceptions.ValkeyError as exc:
        raise ValkeyCommandError(str(exc)) from exc


@runtime_checkable
class ValkeyProtocol(Protocol):
    """Protocol for Valkey client operations."""

    host: str
    port: int
    db: int

    def ping(self) -> bool: ...

    def get(self, key: str) -> str | None: ...

    def set(self, key: str, value: str, ex: int | None = None) -> bool: ...

    def delete(self, *keys: str) -> int: ...

    def mget(self, *keys: str) -> list[str | None]: ...

    def keys(self, pattern: str) -> list[str]: ...

    def scan(
        self, cursor: int = 0, match: str | None = None, count: int | None = None
    ) -> tuple[int, list[str]]: ...

    def info(self, section: str | None = None) -> dict[str, Any]: ...

    def dbsize(self) -> int: ...

    def eval(self, script: str, numkeys: int, *keys_and_args: Any) -> Any: ...

    def flushdb(self) -> bool: ...

    def flushall(self) -> bool: ...

    def bgsave(self) -> str: ...

    def execute(self, *parts: Any) -> Any: ...

    def pipeline(self, commands: Sequence[Sequence[Any]]) -> list[Any]: ...


class ValkeyClient:
    """The Valkey commands devops-cli runs, sent by valkey-py over vetted connections.

    The client dials the endpoint of one validated Valkey URL (`parse_valkey_url`). Construction
    makes no DNS lookup and opens no connection. Each connection resolves the host once when it
    dials, vets every answer, and dials a vetted address, and then selects the database of the
    endpoint. A `valkeys://` endpoint connects over TLS, which sends the endpoint's host name as
    the server name and checks the certificate against it with the platform CA store. Failures
    raise the `ValkeyError` family. `execute` returns replies as the server sent them, decoded to
    text; the named commands return what valkey-py parses. `timeout` bounds each command and
    `connect_timeout`, which is `timeout` when not given, bounds each connection (valkey-py's
    `socket_timeout` and `socket_connect_timeout`). `connection_pool` replaces the pool the client
    builds from the endpoint, which is how a test connects it to an in-memory server.
    """

    def __init__(
        self,
        endpoint: ValkeyEndpoint,
        *,
        password: str | None = None,
        credential_provider: valkey.credentials.CredentialProvider | None = None,
        timeout: float | None = None,
        connect_timeout: float | None = None,
        connection_pool: valkey.ConnectionPool | None = None,
    ) -> None:
        if timeout is None:
            # `valkey.timeout` of the loaded settings when the caller gives none (#2447).
            from devops_cli.config.settings import load_settings

            timeout = load_settings().valkey.timeout
        self.host, self.port, self.db = endpoint.host, endpoint.port, endpoint.db
        self.timeout = timeout
        self.connect_timeout = timeout if connect_timeout is None else connect_timeout
        connection: dict[str, Any] = (
            {"connection_class": _VettedSSLConnection, "ssl_check_hostname": True}
            if endpoint.tls
            else {"connection_class": _VettedConnection}
        )
        pool = connection_pool or valkey.ConnectionPool(
            host=self.host,
            port=self.port,
            db=self.db,
            password=password,
            credential_provider=credential_provider,
            socket_timeout=timeout,
            socket_connect_timeout=self.connect_timeout,
            decode_responses=True,
            encoding_errors="replace",
            **connection,
        )
        self._valkey = valkey.Valkey(connection_pool=pool)
        self._raw = valkey.Valkey(connection_pool=pool)
        self._raw.response_callbacks.clear()

    def _call(self, command: Callable[..., Any], *args: Any, **kwargs: Any) -> Any:
        """Run one valkey-py call, raising ValkeyError subclasses for its failures."""
        with _valkey_failures(self.host, self.port, self.timeout):
            return command(*args, **kwargs)

    @property
    def connection_pool(self) -> valkey.ConnectionPool:
        """The pool of the client's vetted connections. A library that sends its own commands,
        such as the moving windows of `limits`, takes this pool, so it dials no address that the
        client did not vet (#4563)."""
        pool: valkey.ConnectionPool = self._valkey.connection_pool
        return pool

    def call[T](self, command: Callable[..., T], *args: Any, **kwargs: Any) -> T:
        """Run one call of a library that sends commands on `connection_pool`, raising
        ValkeyError subclasses for the failures of valkey-py, as each command of the client
        does."""
        result: T = self._call(command, *args, **kwargs)
        return result

    def lock(
        self,
        name: str,
        *,
        timeout: float | None = None,
        sleep: float = 0.1,
        blocking: bool = True,
        blocking_timeout: float | None = None,
        thread_local: bool = True,
    ) -> ValkeyLock:
        """Build a `ValkeyLock` over the client connection pool (#4564)."""
        raw_lock = self._valkey.lock(
            name,
            timeout=timeout,
            sleep=sleep,
            blocking=blocking,
            blocking_timeout=blocking_timeout,
            thread_local=thread_local,
        )
        return ValkeyLock(self, raw_lock)

    def execute(self, *parts: Any) -> Any:
        """Send one command and return its reply as the server sent it."""
        return self._call(self._raw.execute_command, *parts)

    def pipeline(self, commands: Sequence[Sequence[Any]]) -> list[Any]:
        """Send commands in batches of one round trip each, without MULTI/EXEC; return the replies."""
        replies: list[Any] = []
        for batch in batched(commands, DEFAULT_VALKEY_PIPELINE_CHUNK_COMMANDS, strict=False):
            queue = self._raw.pipeline(transaction=False)
            for command in batch:
                self._call(queue.execute_command, *command)
            replies.extend(self._call(queue.execute))
        return replies

    def ping(self) -> bool:
        """Whether the server answers PING."""
        return bool(self._call(self._valkey.ping))

    def info(self, section: str | None = None) -> dict[str, Any]:
        """Server telemetry, as valkey-py parses INFO."""
        return dict(self._call(self._valkey.info, section))

    def get(self, key: str) -> str | None:
        """The string at a key, or None."""
        value = self._call(self._valkey.get, key)
        return None if value is None else str(value)

    def set(self, key: str, value: str, ex: int | None = None) -> bool:
        """Set a string, expiring after `ex` seconds when given."""
        return bool(self._call(self._valkey.set, key, value, ex=ex))

    def delete(self, *keys: str) -> int:
        """Delete one or more keys; return the number of keys removed."""
        if not keys:
            return 0
        return int(self._call(self._valkey.delete, *keys))

    def mget(self, *keys: str) -> list[str | None]:
        """Get the values of all specified keys."""
        if not keys:
            return []
        values = self._call(self._valkey.mget, *keys)
        return [str(v) if v is not None else None for v in values]

    def keys(self, pattern: str) -> list[str]:
        """Every key matching a glob pattern."""
        return list(self._call(self._valkey.keys, pattern))

    def scan(
        self, cursor: int = 0, match: str | None = None, count: int | None = None
    ) -> tuple[int, list[str]]:
        """Incrementally iterate over keys."""
        res = self._call(self._valkey.scan, cursor=cursor, match=match, count=count)
        return int(res[0]), [str(k) for k in res[1]]

    def dbsize(self) -> int:
        """The number of keys in the current database."""
        return int(self._call(self._valkey.dbsize))

    def eval(self, script: str, numkeys: int, *keys_and_args: Any) -> Any:
        """Execute a Lua script server-side."""
        return self._call(self._valkey.eval, script, numkeys, *keys_and_args)

    def flushdb(self) -> bool:
        """Delete every key in the current database."""
        return bool(self._call(self._valkey.flushdb))

    def flushall(self) -> bool:
        """Delete every key in every database."""
        return bool(self._call(self._valkey.flushall))

    def bgsave(self) -> str:
        """Start a background snapshot; the server's acknowledgement."""
        return str(self.execute("BGSAVE"))

    def hget(self, key: str, field: str) -> bytes | None:
        """The bytes of one field of the hash at `key`, or None."""
        value = self._call(self._raw.execute_command, "HGET", key, field, **{NEVER_DECODE: True})
        return None if value is None else bytes(value)

    def hget_with_ttl(self, key: str, field: str) -> tuple[bytes | None, int]:
        """The bytes of one field of the hash at `key`, or None, and the time that the key has
        left in milliseconds (`PTTL`: -2 when there is no key, -1 when the key has no TTL), read
        with `HGET` and `PTTL` in one round trip with no MULTI/EXEC (#6611)."""
        # valkey-py's pipeline has no type hints.
        queue: Any = self._raw.pipeline(transaction=False)
        queue.execute_command("HGET", key, field, **{NEVER_DECODE: True})
        queue.execute_command("PTTL", key)
        value, remaining = self._call(queue.execute)
        return (None if value is None else bytes(value)), int(remaining)

    def hset(self, key: str, values: Mapping[str, bytes | str]) -> int:
        """Set fields of the hash at `key`; return the number of fields that are new."""
        words = [word for pair in values.items() for word in pair]
        return int(self._call(self._raw.execute_command, "HSET", key, *words))

    def hdel(self, key: str, *fields: str) -> int:
        """Remove fields of the hash at `key`; return the number of fields removed."""
        if not fields:
            return 0
        return int(self._call(self._raw.execute_command, "HDEL", key, *fields))

    def hscan(self, key: str, cursor: int, count: int) -> tuple[int, dict[str, bytes]]:
        """One step of `HSCAN`: the next cursor, 0 at the end, and the fields of the step with
        the bytes of their values. `count` is the number of fields that the server is asked for.
        A field name that is not UTF-8 reads with the replacement character, as a value does when
        a reader decodes it, so a hash that another writer changed raises no decode error."""
        reply = self._call(
            self._raw.execute_command,
            "HSCAN",
            key,
            cursor,
            "COUNT",
            count,
            **{NEVER_DECODE: True},
        )
        next_cursor, flat = reply
        fields = {
            bytes(name).decode("utf-8", "replace"): bytes(value)
            for name, value in zip(flat[::2], flat[1::2], strict=True)
        }
        return int(next_cursor), fields

    def expire(self, key: str, seconds: int) -> bool:
        """Expire `key` after `seconds`; whether the key exists."""
        return bool(self._call(self._raw.execute_command, "EXPIRE", key, seconds))

    def unlink(self, *keys: str) -> int:
        """Remove keys and free their memory in the background; return the number removed."""
        if not keys:
            return 0
        return int(self._call(self._raw.execute_command, "UNLINK", *keys))

    def rename(self, source: str, target: str) -> bool:
        """Move `source`, with its TTL, onto `target`, which it replaces."""
        return bool(self._call(self._raw.execute_command, "RENAME", source, target) == "OK")

    def _run_watched[T](self, action: Callable[[Any], T], *, lost: T) -> T:
        """Execute a WATCH/MULTI/EXEC action on a transactional pipeline, returning `lost` on
        WatchError unless a connection or timeout error caused it."""
        # valkey-py's pipeline has no type hints.
        pipe: Any = self._raw.pipeline(transaction=True)
        with _valkey_failures(self.host, self.port, self.timeout), pipe:
            try:
                return action(pipe)
            except valkey_exceptions.WatchError as exc:
                failure = exc.__context__
                if isinstance(
                    failure, valkey_exceptions.ConnectionError | valkey_exceptions.TimeoutError
                ):
                    raise failure from None
                return lost

    def watch_and_write(
        self,
        key: str,
        field: str,
        decide: Callable[[bytes | None], Sequence[Sequence[Any]]],
    ) -> bool:
        """Write the commands that `decide` gives in one MULTI/EXEC, unless `key` changed.

        The client WATCHes `key`, reads `field` of its hash as bytes, and gives the bytes to
        `decide`. When `decide` gives no command, nothing is written. When another client changed
        `key` after the WATCH, EXEC writes nothing. In both cases the result is False, and the
        client does not try again, unlike `Valkey.transaction` of valkey-py, which tries again.

        valkey-py also gives a `WatchError` when the connection fails or times out while the
        client watches the key, with that failure as its context. The client raises that failure
        as the `ValkeyError` of its kind, so a lost connection is never a lost race.
        """
        return self._run_watched(lambda pipe: _watched_write(pipe, key, field, decide), lost=False)

    def watch_and_run(
        self,
        keys: Sequence[str],
        decide: Callable[[Callable[..., Any]], Sequence[Sequence[Any]]],
    ) -> bool:
        """Write the commands that `decide` gives in one MULTI/EXEC, unless a watched key changed.

        The client WATCHes each of `keys` and calls `decide` with `read`, a function that sends one
        command at once and gives its reply (a bulk reply as bytes, as `hget` does). `decide` gives
        the commands to write, or none. When `decide` gives no command, nothing is written. When
        another client changed a watched key after the WATCH, EXEC writes nothing. In both cases the
        result is False, and the client does not try again (see `watch_and_write`). A connection
        that fails raises the `ValkeyError` of its kind, never a lost race.
        """
        return self._run_watched(lambda pipe: _watched_run(pipe, keys, decide), lost=False)

    def unlink_if_expiring(self, key: str, within_ms: int) -> int:
        """Remove `key` in one WATCH/MULTI/EXEC transaction when its TTL is below `within_ms` ms.

        Returns 1 when the key was removed, or 0 when the key is missing, has no TTL, has at least
        `within_ms` ms remaining, or another client modified it before EXEC.
        """
        return self._run_watched(
            lambda pipe: _watched_unlink_if_expiring(pipe, key, within_ms), lost=0
        )

    def close(self) -> None:
        """Close every connection the client holds."""
        self._valkey.connection_pool.disconnect()


class ValkeyLock:
    """Thin wrapper over `valkey.lock.Lock` that maps every command failure to `ValkeyError`."""

    def __init__(self, client: ValkeyClient, lock: Lock) -> None:
        self._client = client
        self._lock = lock

    @property
    def valkey(self) -> Any:
        """The underlying valkey-py client holding the shared connection pool."""
        return self._lock.valkey

    @property
    def name(self) -> str:
        """The Valkey key name of this lock."""
        return str(self._lock.name)

    @property
    def timeout(self) -> float | None:
        """Lock TTL in seconds, or None."""
        return self._lock.timeout

    def acquire(
        self,
        *,
        blocking: bool | None = None,
        blocking_timeout: float | None = None,
        token: str | bytes | None = None,
    ) -> bool:
        """Acquire the lock through `ValkeyClient.call`.

        Generates a random hex token when `token` is omitted so `valkey.lock.Lock` does not call
        `uuid.uuid1()`, which spawns `ip`/`ifconfig` on Linux to read hardware addresses.
        """
        resolved_token = secrets.token_hex(16) if token is None else token
        return bool(
            self._client.call(
                self._lock.acquire,
                blocking=blocking,
                blocking_timeout=blocking_timeout,
                token=resolved_token,
            )
        )

    def extend(self, additional_time: float, *, replace_ttl: bool = False) -> bool:
        """Extend the lock TTL through `ValkeyClient.call`."""
        return bool(self._client.call(self._lock.extend, additional_time, replace_ttl=replace_ttl))

    def reacquire(self) -> bool:
        """Reset the lock TTL through `ValkeyClient.call`."""
        return bool(self._client.call(self._lock.reacquire))

    def owned(self) -> bool:
        """Return whether this lock still owns the Valkey key."""
        return bool(self._client.call(self._lock.owned))

    def release(self) -> None:
        """Release the lock through `ValkeyClient.call`."""
        self._client.call(self._lock.release)


def _watched_write(
    pipe: Any,
    key: str,
    field: str,
    decide: Callable[[bytes | None], Sequence[Sequence[Any]]],
) -> bool:
    """WATCH `key`, give `decide` the bytes of `field`, and send its commands in one MULTI/EXEC
    on `pipe`. False when `decide` gives no command; a lost race raises `WatchError`."""
    pipe.watch(key)
    value = pipe.execute_command("HGET", key, field, **{NEVER_DECODE: True})
    commands = decide(None if value is None else bytes(value))
    if not commands:
        return False
    pipe.multi()
    for command in commands:
        pipe.execute_command(*command)
    pipe.execute()
    return True


def _watched_run(
    pipe: Any,
    keys: Sequence[str],
    decide: Callable[[Callable[..., Any]], Sequence[Sequence[Any]]],
) -> bool:
    """WATCH `keys`, give `decide` a function that reads on `pipe`, and send its commands in one
    MULTI/EXEC. False when `decide` gives no command; a lost race raises `WatchError`."""
    pipe.watch(*keys)

    def read(*words: Any) -> Any:
        return pipe.execute_command(*words, **{NEVER_DECODE: True})

    commands = decide(read)
    if not commands:
        return False
    pipe.multi()
    for command in commands:
        pipe.execute_command(*command)
    pipe.execute()
    return True


def _watched_unlink_if_expiring(pipe: Any, key: str, within_ms: int) -> int:
    """WATCH `key`, read its PTTL, and UNLINK it in MULTI/EXEC when below `within_ms` ms."""
    pipe.watch(key)
    remaining = int(pipe.execute_command("PTTL", key))
    if remaining < 0 or remaining >= within_ms:
        return 0
    pipe.multi()
    pipe.execute_command("UNLINK", key)
    (removed,) = pipe.execute()
    return int(removed)


_VALKEY_CLIENT_OVERRIDE: ValkeyProtocol | None = None


def install_valkey_client(override: ValkeyProtocol | None) -> None:
    """Install or remove a Valkey client override for tests."""
    global _VALKEY_CLIENT_OVERRIDE
    _VALKEY_CLIENT_OVERRIDE = override


def reset_valkey_client() -> None:
    """Reset the Valkey client override."""
    global _VALKEY_CLIENT_OVERRIDE
    _VALKEY_CLIENT_OVERRIDE = None


def resolve_valkey_client(
    endpoint: ValkeyEndpoint | str | None = None,
    *,
    password: str | None = None,
    timeout: float | None = None,
) -> ValkeyProtocol:
    """Supply a connected Valkey client for the configured endpoint or override."""
    if _VALKEY_CLIENT_OVERRIDE is not None:
        return _VALKEY_CLIENT_OVERRIDE
    from devops_cli.config.settings import get_valkey_password, load_settings
    from devops_cli.valkey.endpoint import parse_valkey_url

    ep: ValkeyEndpoint
    pwd: str | None = password
    to: float | None = timeout
    if endpoint is None:
        settings = load_settings()
        cfg = settings.valkey
        ep = cfg.endpoint
        if pwd is None:
            pwd = get_valkey_password(settings)
        if to is None:
            to = cfg.timeout
    elif isinstance(endpoint, str):
        settings = load_settings()
        ep = parse_valkey_url(endpoint, setting="valkey.url")
        if pwd is None:
            pwd = get_valkey_password(settings)
        if to is None:
            to = settings.valkey.timeout
    else:
        ep = endpoint
    return ValkeyClient(ep, password=pwd, timeout=to)
