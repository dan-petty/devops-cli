"""The commands of Valkey 9 that fakeredis 2.41 lacks for its `valkey` server type (#9691).

The brain store writes a pending proposal with `HSETEX <hash> FNX EX <ttl> FIELDS 1 <id> <json>`,
changes one in place with `HSETEX ... KEEPTTL`, reads the age of a field with `HTTL`, counts with
`HLEN` and measures bytes with `MEMORY USAGE <key> SAMPLES 0`. It reads `INFO` for the fill guard
and the version guard. fakeredis answers `HSETEX` and `HTTL` only for its `redis` type, its
`HSETEX ... KEEPTTL` drops the TTL of the field where Valkey keeps it, and it answers neither
`MEMORY USAGE` nor `INFO`.

Importing this module (the Valkey fake does) therefore does 3 things on the command table of
fakeredis. It lets the `valkey` type answer the hash-field commands that Valkey 9 has. It wraps
`HSETEX` so `KEEPTTL` keeps the field TTL. It adds `MEMORY USAGE` and `INFO`. The contract suite
(`tests/valkey/test_valkey_contract.py`) holds each of these to the recorded replies of Valkey
9.2.2, so a wrong answer of the fake fails there.

`MEMORY USAGE` gives an estimate from the size of the key and of each field and value, which
grows with the data as the real size does. `INFO` gives the version pair of a real Valkey
(`redis_version:7.2.4` and `valkey_version:9.2.2`), a fixed `used_memory` and `maxmemory:134217728`,
and a test changes any of them with `server.info_overrides`, a mapping from the field to its
text, or to None to leave the field out.
"""

from __future__ import annotations

from typing import Any

from fakeredis import _msgs as msgs
from fakeredis._commands import SUPPORTED_COMMANDS, Key, command
from fakeredis._core import CommandItem
from fakeredis.commands_mixins.hash_mixin import HashCommandsMixin
from fakeredis.model import Hash

# The hash-field commands that Valkey 9 has and that fakeredis gives only to its `redis` type.
_VALKEY_HASH_FIELD_COMMANDS = ("hsetex", "hgetex", "httl", "hpttl", "hexpiretime", "hpexpiretime")
_BASE_BYTES = 56
_ENTRY_BYTES = 16
_USED_MEMORY = 1_048_576
_MAXMEMORY = 134_217_728


def _enable_valkey_hash_field_commands() -> None:
    """Let the `valkey` type, and the default `redis` type that a test of the brain builds with
    `FakeServer()`, answer each hash-field command that Valkey 9 has."""
    for name in _VALKEY_HASH_FIELD_COMMANDS:
        SUPPORTED_COMMANDS[name].server_types.update(("redis", "valkey"))


def _keep_the_field_ttl(hsetex: Any) -> Any:
    """`HSETEX` of fakeredis with `KEEPTTL` keeps the TTL of each field that it sets, as Valkey does:
    the wrapper reads the TTL of each field first and puts back each one that the call dropped."""

    def keepttl_hsetex(self: Any, key: CommandItem, *args: bytes) -> Any:
        keeping = b"KEEPTTL" in {word.upper() for word in args}
        held = dict(key.value._expirations) if keeping and isinstance(key.value, Hash) else {}
        reply = hsetex(self, key, *args)
        value = key.value
        for field, when_ms in held.items():
            if field in value and field not in value._expirations:
                value._expirations[field] = when_ms
                value._schedule_expiry(field, when_ms)
        return reply

    return keepttl_hsetex


def _estimate(name: bytes, value: Any) -> int:
    """The bytes of a key: its name, a base, and for a hash each field and value."""
    size = _BASE_BYTES + len(name)
    if isinstance(value, Hash):
        return size + sum(len(field) + len(held) + _ENTRY_BYTES for field, held in value.items())
    return size + len(value) if isinstance(value, bytes) else size


@command(
    name="MEMORY USAGE",
    fixed=(Key(missing_return=None),),
    repeat=(bytes,),
    flags=msgs.FLAG_DO_NOT_CREATE,
    server_types=("redis", "valkey"),
)
def memory_usage(self: Any, key: CommandItem, *args: bytes) -> int | None:
    """`MEMORY USAGE <key> [SAMPLES n]`: the bytes of the key, nil for a key that is missing."""
    return _estimate(key.key, key.value)


@command(name="INFO", fixed=(), repeat=(bytes,), server_types=("redis", "valkey"))
def info(self: Any, *sections: bytes) -> bytes:
    """`INFO`: the server and the memory section of a Valkey 9.2.2 with a 128 MiB `maxmemory`."""
    fields = {
        "redis_version": "7.2.4",
        "valkey_version": "9.2.2",
        "used_memory": str(_USED_MEMORY),
        "maxmemory": str(_MAXMEMORY),
    } | dict(getattr(self._server, "info_overrides", {}))
    lines = "".join(f"{name}:{text}\r\n" for name, text in fields.items() if text is not None)
    return f"# Server\r\n{lines}".encode()


_enable_valkey_hash_field_commands()
HashCommandsMixin.hsetex = _keep_the_field_ttl(HashCommandsMixin.hsetex)
HashCommandsMixin.memory_usage = memory_usage
HashCommandsMixin.info = info
