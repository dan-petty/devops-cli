"""The contract of the Valkey fake: it answers valkey-py's calls as a Valkey server does (#4557).

Each scenario of `tests/support/valkey_scenarios.py` runs twice: once over `FakeValkey` on a fresh
`FakeServer`, and once through a real valkey-py client over the replies of a real `valkey-server`,
recorded in `tests/fixtures/valkey/recorded_exchanges.json`. `RecordedValkey` replays them in
order on a loopback port that the test binds, offline, and fails a command that the record does
not hold. Both runs must show what each case writes out; where they differ, the fake is wrong.

Covered: `SET NX EX`; `SET EXAT`, `KEEPTTL` and an expiry in the past; `HINCRBY` and its refusal
of a field that holds no integer; `ZADD` with a trim by score and by rank; a `WATCH` transaction
that another client made fail; `HSCAN` and `HGET` of binary values with `NEVER_DECODE`; `RENAME`
of a temporary hash with a TTL onto a hash that exists; `EXPIRE`, `HDEL` and `UNLINK` (#4668); and
the commands of the brain store (#9691): `HSETEX ... FNX EX` (a new field with its own TTL, refused
for a field that exists), `HSETEX ... KEEPTTL` (a changed field keeps its TTL), `HLEN`, and
`MEMORY USAGE <key> SAMPLES 0` alone and in a pipeline.

Not recorded: Lua scripting (`EVAL`, `EVALSHA`, `Lock`, `limits` moving window, omitted because
`fakeredis` drops the optional `lupa` Lua extra on Python 3.15); RESP3; a server that fails or
stops in the middle of a session.
"""

from __future__ import annotations

from typing import Any

import pytest
import valkey
from fakeredis import FakeServer, FakeValkey

from tests.support.valkey_replay import RecordedValkey, load_record, scenario_exchanges
from tests.support.valkey_scenarios import (
    BINARY_VALUE,
    FAR_EXPIRY,
    SCENARIOS,
    ValkeyScenario,
)

# How long the client over the record waits for a reply; the replay answers at once.
REPLY_SECONDS = 5.0

EXPECTED: dict[str, tuple[Any, ...]] = {
    "set_nx_ex": (True, None, "first", True, 1),
    "set_exat": (True, FAR_EXPIRY, True, FAR_EXPIRY, "second", True, None, 1),
    "hincrby": (
        5,
        3,
        ("ResponseError", "hash value is not an integer"),
        {"count": "3", "text": "x"},
        1,
    ),
    "zadd_and_trim": (4, 2, [("c", 3.0), ("d", 4.0)], 1, 2, ["d", "e"], 1),
    "watch_lost": ("first", "WatchError", "other", 1),
    "hscan_bytes": (2, 0, [(b"1", BINARY_VALUE), (b"2", BINARY_VALUE)], BINARY_VALUE, 1),
    "rename_hash_ttl": (True, True, {"1": "new"}, 0, 1),
    "expire_hdel_unlink": (True, True, 1, ["1", "meta"], 2, 0),
    "hsetex_fnx_ex": (1, 0, "first", True, -1, 1),
    "hsetex_keepttl": (1, 1, [("plain", "second"), ("timed", "second")], True, -1, 1),
    "hlen": (3, 2, 0, 1),
    "memory_usage_samples_0": (True, True, True, None, 2),
}


def _over_fake(scenario: ValkeyScenario, server: FakeServer) -> tuple[Any, ...]:
    client = FakeValkey(server=server, decode_responses=True)
    try:
        return scenario.run(client)
    finally:
        client.close()


def _over_recording(scenario: ValkeyScenario) -> tuple[tuple[Any, ...], list[str], int]:
    with RecordedValkey(scenario_exchanges(scenario.name)) as server:
        client = valkey.Valkey(
            host="127.0.0.1", port=server.port, decode_responses=True, socket_timeout=REPLY_SECONDS
        )
        try:
            seen = scenario.run(client)
        finally:
            client.close()
    return seen, server.unexpected, server.remaining


def test_the_record_is_of_the_locked_valkey_py() -> None:
    """Verify the recorded exchanges are those of the valkey-py that `uv.lock` installs."""
    assert (load_record()["valkey_py"], sorted(load_record()["scenarios"])) == (
        valkey.__version__,
        sorted(scenario.name for scenario in SCENARIOS),
    )


# The wall clock stands still, so the fake reads no time between two commands of a scenario and a
# bounded TTL is the same on a loaded host. The replay reads no clock.
@pytest.mark.usefixtures("clock")
@pytest.mark.parametrize("scenario", SCENARIOS, ids=lambda scenario: scenario.name)
def test_the_fake_answers_each_scenario_as_the_recorded_server(
    scenario: ValkeyScenario, valkey_server: FakeServer
) -> None:
    """Verify the fake and valkey-py over the recorded server show the same, with no stray command."""
    assert (_over_fake(scenario, valkey_server), *_over_recording(scenario)) == (
        EXPECTED[scenario.name],
        EXPECTED[scenario.name],
        [],
        0,
    )
