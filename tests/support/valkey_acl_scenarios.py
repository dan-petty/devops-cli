"""The ACL scenarios of `valkey-roadmap`: what each user of the aclfile may and may not do (#9468).

`ROADMAP_STATE_VALKEY_ACL_TEMPLATE` gives the users of the store. fakeredis does not apply its
selectors as a real server does (it refuses a read of sweep under `%R~` and admits `KEYS` of
router), so these scenarios run only against a real `valkey-server` that loads the aclfile of
`acl_file`. `tests/support/valkey_recording.py` records their replies in
`tests/fixtures/valkey/recorded_acl_exchanges.json`, with the SHA-256 of the template, and
`tests/valkey/test_roadmap_state_acl_contract.py` replays them.

Each scenario connects as its first user and changes the user of the connection with `AUTH`. The
passwords are test values that no store uses. Each scenario deletes the keys that it wrote, as
`router`, so the next scenario starts on an empty store. The writes of the sentinel use a fixed
clock, so the request bytes do not change between runs.
"""

from __future__ import annotations

import hashlib
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import UTC, datetime
from types import SimpleNamespace
from typing import Any

import valkey
from valkey.exceptions import ResponseError

from devops_cli.config.constants import CONST_ROADMAP_RUN_RECORD_TTL_SECONDS
from devops_cli.github.repo_ref import RepoRef, service_key
from devops_cli.k8s.cluster_secrets import ROADMAP_STATE_VALKEY_ACL_TEMPLATE
from devops_cli.roadmap.brain_gate import GateOrigin
from devops_cli.roadmap.brain_store import deny_key, entries_key, measure_hashes, pending_key
from devops_cli.roadmap.record_lock import record_lock_key
from devops_cli.roadmap.run_record import read_runs
from devops_cli.roadmap.shared_state import SENTINEL_KEY, SharedState
from devops_cli.roadmap.stores.item_read_model import (
    ITEM_READ_MODEL_TTL_SECONDS,
    item_key,
    open_items_key,
    temp_open_items_key,
)
from devops_cli.valkey.client import ValkeyClient
from devops_cli.valkey.endpoint import parse_valkey_url

# Test values: no store uses them, and the record holds them.
ACL_PASSWORDS = {
    "brain": "brain-test-password",
    "brainmcp": "brainmcp-test-password",
    "agent": "agent-test-password",
    "metrics": "metrics-test-password",
    "router": "router-test-password",
    "sweep": "sweep-test-password",
}
# 2026-12-11T00:00:00Z: the clock of each write of the sentinel.
FIXED_CLOCK = 1_796_947_200.0
# The keys of two request windows of a probe installation, as `limits` names them. Each rate-limit
# resource of GitHub has its own window (#11446).
WINDOW_KEYS = (
    "roadmap:v1:limits:LIMITER/check-probe/core/1/1/hour",
    "roadmap:v1:limits:LIMITER/check-probe/graphql/1/1/hour",
)
DELIVERY_KEY = "roadmap:v1:delivery:acl-probe"
# The maintenance pause of the Service, and the end time of the pause of the scenario (#8979).
PAUSE_KEY = "roadmap:pause"
PAUSE_END = "2026-12-11T12:00:00Z"
# Fixed token for deterministic record lock ACL recording (#4564).
RECORD_LOCK_KEY = record_lock_key("example/app", 1)
RECORD_LOCK_TOKEN = "fixed-record-lock-token"
# Fixed keys for deterministic item read-model ACL recording (#4582).
READ_MODEL_ITEM_KEY = item_key("example/app", 4582)
READ_MODEL_ITEMS_KEY = open_items_key("example/app")
READ_MODEL_TEMP_KEY = temp_open_items_key("example/app", token="fixed")
# The repository and the keys of one run record of the ACL recording (#4589).
RUN_REPO = RepoRef("example/app")
RUN_KEY = RUN_REPO.valkey_key("run", "acl-probe")
RUN_INDEX_KEY = RUN_REPO.valkey_key("runs")
RUN_ALL_KEY = service_key("runs", "all")
# A script that reads its key, as the moving window scripts of `limits` do.
SCRIPT = "return redis.call('LLEN', KEYS[1])"
# How long a client waits for a reply of the server or of the replay.
REPLY_SECONDS = 10.0


def acl_file() -> str:
    """The aclfile of the store, with the test passwords."""
    return ROADMAP_STATE_VALKEY_ACL_TEMPLATE.format(**ACL_PASSWORDS)


def template_sha256() -> str:
    """The SHA-256 of the ACL template, which the record keeps."""
    return hashlib.sha256(ROADMAP_STATE_VALKEY_ACL_TEMPLATE.encode()).hexdigest()


def client_as(user: str, port: int) -> valkey.Valkey:
    """A valkey-py client on a loopback port, as `user`."""
    return valkey.Valkey(
        host="127.0.0.1",
        port=port,
        username=user,
        password=ACL_PASSWORDS[user],
        decode_responses=True,
        socket_timeout=REPLY_SECONDS,
    )


def _auth(client: valkey.Valkey, user: str) -> None:
    client.execute_command("AUTH", user, ACL_PASSWORDS[user])


def _refusal(call: Callable[[], Any]) -> str:
    """The class of the error that a call raises, or `none`."""
    try:
        call()
    except ResponseError as exc:
        return type(exc).__name__
    return "none"


def _product(client: valkey.Valkey) -> ValkeyClient:
    """The client of the product over the one connection of `client`, so a later `AUTH` applies
    to it too."""
    return ValkeyClient(
        parse_valkey_url("valkey://127.0.0.1", setting="roadmap.state.url"),
        timeout=REPLY_SECONDS,
        connection_pool=client.connection_pool,
    )


def router_writes_the_sentinel(client: valkey.Valkey) -> tuple[Any, ...]:
    """router writes the sentinel with NX and no TTL, and reads it."""
    first = client.set(SENTINEL_KEY, "2026-12-11T00:00:00+00:00", nx=True)
    second = client.set(SENTINEL_KEY, "again", nx=True)
    return (
        first,
        second,
        client.exists(SENTINEL_KEY),
        client.ttl(SENTINEL_KEY),
        client.delete(SENTINEL_KEY),
    )


def router_is_refused_keys_and_config_get(client: valkey.Valkey) -> tuple[Any, ...]:
    """`-@dangerous` refuses KEYS and CONFIG GET to router."""
    return (
        _refusal(lambda: client.execute_command("KEYS", "roadmap:v1:limits:*")),
        _refusal(lambda: client.execute_command("CONFIG", "GET", "appendonly")),
    )


def router_runs_the_window_commands(client: valkey.Valkey) -> tuple[Any, ...]:
    """router runs TIME, SCRIPT LOAD and EVALSHA on each window key, and deletes the exact key."""
    seconds_and_micros = client.execute_command("TIME")
    sha = client.script_load(SCRIPT)
    windows = [
        (client.lpush(key, "1"), client.evalsha(sha, 1, key), client.delete(key))
        for key in WINDOW_KEYS
    ]
    return len(seconds_and_micros), len(sha), *windows


def sweep_reads_the_sentinel(client: valkey.Valkey) -> tuple[Any, ...]:
    """sweep reads the sentinel under its read selector `%R~roadmap:v1:sentinel`."""
    client.set(SENTINEL_KEY, "2026-12-11T00:00:00+00:00", nx=True)
    _auth(client, "sweep")
    seen = (client.exists(SENTINEL_KEY), client.get(SENTINEL_KEY))
    _auth(client, "router")
    return *seen, client.delete(SENTINEL_KEY)


def sweep_is_refused_the_writes(client: valkey.Valkey) -> tuple[Any, ...]:
    """sweep may not SET or PERSIST the sentinel, and may not write a delivery mark."""
    client.set(SENTINEL_KEY, "2026-12-11T00:00:00+00:00", nx=True)
    _auth(client, "sweep")
    refusals = (
        _refusal(lambda: client.set(SENTINEL_KEY, "x")),
        _refusal(lambda: client.persist(SENTINEL_KEY)),
        _refusal(lambda: client.set(DELIVERY_KEY, "1", ex=5)),
    )
    _auth(client, "router")
    return *refusals, client.exists(DELIVERY_KEY), client.delete(SENTINEL_KEY)


# The brain keys that held the memory before the durable entries, one kind each (#9700).
OLD_BRAIN_KEYS = tuple(
    f"roadmap:v1:brain-{kind}:x"
    for kind in ("item", "tool", "ref", "sync", "events", "proposal", "insight", "judged", "run")
)
# The two of them that the digest of the alternatives check reads (`read_digest`).
DIGEST_KEYS = OLD_BRAIN_KEYS[:2]


def agent_reaches_no_key_but_the_pause(client: valkey.Valkey) -> tuple[Any, ...]:
    """agent is refused a read of each old brain kind and a write, and reads the pause (#9700)."""
    return (
        *(_read(lambda key=key: client.hget(key, "f")) for key in OLD_BRAIN_KEYS),
        _refusal(lambda: client.hset(OLD_BRAIN_KEYS[0], "f", "v")),
        _read(lambda: client.get(PAUSE_KEY)),
    )


def router_reaches_no_brain_key(client: valkey.Valkey) -> tuple[Any, ...]:
    """router is refused a write and a read of each old brain kind (#9700)."""
    return (
        *(_refusal(lambda key=key: client.hset(key, "f", "v")) for key in OLD_BRAIN_KEYS),
        *(_read(lambda key=key: client.hget(key, "f")) for key in OLD_BRAIN_KEYS),
    )


def sweep_reads_only_the_brain_kinds_of_a_job(client: valkey.Valkey) -> tuple[Any, ...]:
    """brain writes one hash of each old kind, a job digest and a deny. sweep reads the two kinds of
    the digest of the alternatives check, the job digest and the deny, is refused each other old
    kind, and writes neither kind of the digest (#9700)."""
    keys = (
        *OLD_BRAIN_KEYS,
        RepoRef(MEASURE_SCOPE).valkey_key("brain-jobdigest"),
        deny_key(MEASURE_SCOPE),
    )
    wrote = sum(client.hset(key, "f", "v") for key in keys)
    _auth(client, "sweep")
    reads = [f"{key.split(':')[2]}:{_read(lambda key=key: client.hget(key, 'f'))}" for key in keys]
    writes = [_refusal(lambda key=key: client.hset(key, "f", "x")) for key in DIGEST_KEYS]
    _auth(client, "brain")
    return wrote, *reads, *writes, client.delete(*keys)


def sweep_reads_the_digest_of_an_item(client: valkey.Valkey) -> tuple[Any, ...]:
    """brain writes the index entries of an item and of its near item, as the sync of the sweep
    does, and sweep reads the digest of the item, as `prepare` of `roadmap-alternatives` does
    (#9700)."""
    from devops_cli.roadmap.brain_digest import read_digest
    from devops_cli.roadmap.brain_entries import BrainEntry, tool_key_id
    from devops_cli.roadmap.brain_index import BrainIndex, Related
    from devops_cli.roadmap.stores.store import GitHubState, Verdict
    from devops_cli.valkey.cache import ValkeyCacheTier

    tool = "github.com/example/widget-kit"
    index = BrainIndex(ValkeyCacheTier(_product(client)), RepoRef(MEASURE_SCOPE))
    wrote = [
        index.write(
            BrainEntry(
                number=number,
                state=GitHubState.OPEN,
                verdict=Verdict.PARTLY,
                checked_at=datetime.fromtimestamp(FIXED_CLOCK, UTC),
                body_hash="b" * 64,
                adr_hash="a" * 64,
                tool_id=tool,
                tool_url=f"https://{tool}",
                tool_name="Widget Kit",
                refs=(),
                uses=(),
            ),
            Related(near=near),
        )
        for number, near in ((1, ()), (2, (1,)))
    ]
    _auth(client, "sweep")
    digest = read_digest(index, 2, ())
    _auth(client, "brain")
    scope = RepoRef(MEASURE_SCOPE)
    cleaned = client.delete(
        scope.valkey_key("brain-item", "1"),
        scope.valkey_key("brain-item", "2"),
        scope.valkey_key("brain-tool", tool_key_id(tool)),
    )
    return (
        *(None if one is None else one.value for one in wrote),
        digest.value(),
        cleaned,
    )


def agent_reads_the_pause(client: valkey.Valkey) -> tuple[Any, ...]:
    """router writes the maintenance pause, and agent reads its value and its TTL with the strict
    read of a scheduled run, so a run stops while the pause is in force. agent may not write the
    key, brain reads it too, and a store with no key gives no pause (#8979)."""
    from devops_cli.roadmap.pause import read_pause_for_scheduled_run
    from devops_cli.valkey.cache import ValkeyCacheTier

    # No TTL: the reply and the PTTL reply of each read stay the same in each recording.
    written = client.set(PAUSE_KEY, PAUSE_END)
    seen = (client.exists(PAUSE_KEY), client.ttl(PAUSE_KEY))
    now = datetime.fromtimestamp(FIXED_CLOCK, UTC)
    _auth(client, "agent")
    in_force = read_pause_for_scheduled_run(now=now, tier=ValkeyCacheTier(_product(client)))
    refused = _refusal(lambda: client.set(PAUSE_KEY, "x"))
    _auth(client, "brain")
    brain = read_pause_for_scheduled_run(now=now, tier=ValkeyCacheTier(_product(client)))
    _auth(client, "router")
    removed = client.delete(PAUSE_KEY)
    _auth(client, "agent")
    absent = read_pause_for_scheduled_run(now=now, tier=ValkeyCacheTier(_product(client)))
    _auth(client, "router")
    return (
        written,
        *seen,
        None if in_force is None else in_force.isoformat(),
        refused,
        None if brain is None else brain.isoformat(),
        removed,
        absent,
    )


def sweep_reads_the_pause(client: valkey.Valkey) -> tuple[Any, ...]:
    """router writes the maintenance pause, and sweep reads its value and its TTL with the strict
    read of a scheduled run (`roadmap-resolve --skip-if-paused`) while being refused writes
    (#10142)."""
    from devops_cli.roadmap.pause import read_pause_for_scheduled_run
    from devops_cli.valkey.cache import ValkeyCacheTier

    written = client.set(PAUSE_KEY, PAUSE_END)
    now = datetime.fromtimestamp(FIXED_CLOCK, UTC)
    _auth(client, "sweep")
    in_force = read_pause_for_scheduled_run(now=now, tier=ValkeyCacheTier(_product(client)))
    refused = _refusal(lambda: client.set(PAUSE_KEY, "x"))
    _auth(client, "router")
    removed = client.delete(PAUSE_KEY)
    _auth(client, "sweep")
    absent = read_pause_for_scheduled_run(now=now, tier=ValkeyCacheTier(_product(client)))
    _auth(client, "router")
    return (
        written,
        None if in_force is None else in_force.isoformat(),
        refused,
        removed,
        absent,
    )


def metrics_reads_appendonly(client: valkey.Valkey) -> tuple[Any, ...]:
    """metrics reads `appendonly` with CONFIG GET, and may not read a key."""
    return (
        client.config_get("appendonly"),
        _refusal(lambda: client.exists(SENTINEL_KEY)),
    )


def router_writes_and_sweep_requires_the_sentinel(client: valkey.Valkey) -> tuple[Any, ...]:
    """`SharedState.write_sentinel` as router, then `require_sentinel` and `round_hold` as sweep,
    as the Service writes it and a stage or runner Job reads it."""
    product = _product(client)
    wrote = SharedState(product, "init", clock=lambda: FIXED_CLOCK).write_sentinel()
    _auth(client, "sweep")
    sweep = SharedState(product, "4563", clock=lambda: FIXED_CLOCK)
    sweep.require_sentinel()
    hold = sweep.round_hold()
    _auth(client, "router")
    return wrote, hold, client.delete(SENTINEL_KEY)


def check_writes_the_sentinel_as_router(client: valkey.Valkey) -> tuple[Any, ...]:
    """The sentinel row of `devops k8s valkey-roadmap-check --init-sentinel` as router, on a store
    with no sentinel: the row writes it, and `EXISTS` then gives 1 (#9468)."""
    from devops_cli.commands.k8s.valkey_roadmap_check import Row, StoreClients, run_store_rows

    (row,) = run_store_rows(
        StoreClients(user=_product(client)),
        [Row.SENTINEL],
        installation="check",
        init_sentinel=True,
        clock=lambda: FIXED_CLOCK,
    )
    return row.result, row.passed, client.exists(SENTINEL_KEY), client.delete(SENTINEL_KEY)


def router_and_sweep_acquire_record_lock(client: valkey.Valkey) -> tuple[Any, ...]:
    """Both router and sweep acquire, extend and release a record lock; agent is refused (#4564)."""
    product = _product(client)
    router_lock = product.lock(RECORD_LOCK_KEY, timeout=60, thread_local=False)
    r_acq = router_lock.acquire(blocking=False, token=RECORD_LOCK_TOKEN)
    r_own = router_lock.owned()
    r_ext = router_lock.extend(60, replace_ttl=True)
    router_lock.release()
    _auth(client, "sweep")
    sweep_lock = product.lock(RECORD_LOCK_KEY, timeout=60, thread_local=False)
    s_acq = sweep_lock.acquire(blocking=False, token=RECORD_LOCK_TOKEN)
    s_own = sweep_lock.owned()
    s_ext = sweep_lock.extend(60, replace_ttl=True)
    sweep_lock.release()
    _auth(client, "agent")
    agent_refused = _refusal(lambda: client.set(RECORD_LOCK_KEY, RECORD_LOCK_TOKEN, nx=True, ex=60))
    return r_acq, r_own, r_ext, s_acq, s_own, s_ext, agent_refused


def router_writes_item_read_model_and_renames_set(client: valkey.Valkey) -> tuple[Any, ...]:
    """router writes an item hash with TTL, atomically renames the temp set, and cleans up (#4582)."""
    wrote_hash = client.hset(READ_MODEL_ITEM_KEY, mapping={"number": "4582", "state": "open"})
    set_ttl = client.expire(READ_MODEL_ITEM_KEY, ITEM_READ_MODEL_TTL_SECONDS)
    added = client.sadd(READ_MODEL_TEMP_KEY, "4582")
    renamed = client.rename(READ_MODEL_TEMP_KEY, READ_MODEL_ITEMS_KEY)
    members = sorted(str(m) for m in client.smembers(READ_MODEL_ITEMS_KEY))
    title_state = client.hget(READ_MODEL_ITEM_KEY, "state")
    cleaned = client.delete(READ_MODEL_ITEM_KEY, READ_MODEL_ITEMS_KEY)
    return wrote_hash, set_ttl, added, renamed, members, title_state, cleaned


def router_writes_a_run_record_that_agent_cannot_read(
    client: valkey.Valkey,
) -> tuple[Any, ...]:
    """router writes a run record with its indexes, reads it as the read API does and trims the
    index, and agent reads none (#4589)."""
    fields = {
        "run_id": "acl-probe",
        "repo": RUN_REPO.key,
        "job": "acl-probe",
        "row": "fix-checks",
        "started_at": "2026-12-11T00:00:00+00:00",
    }
    wrote = client.hset(RUN_KEY, mapping=fields)
    set_ttl = client.expire(RUN_KEY, CONST_ROADMAP_RUN_RECORD_TTL_SECONDS)
    indexed = client.zadd(RUN_INDEX_KEY, {"acl-probe": FIXED_CLOCK})
    listed = client.zadd(RUN_ALL_KEY, {f"{RUN_REPO.key}:acl-probe": FIXED_CLOCK})
    trimmed = client.zremrangebyscore(
        RUN_INDEX_KEY, "-inf", FIXED_CLOCK - CONST_ROADMAP_RUN_RECORD_TTL_SECONDS
    )
    product = _product(client)
    found = [run.run_id for run in read_runs(product, RUN_REPO, None, None)]
    of_all = [run.run_id for run in read_runs(product, None, None, None)]
    cleaned = client.delete(RUN_KEY, RUN_INDEX_KEY, RUN_ALL_KEY)
    _auth(client, "agent")
    refused = _refusal(lambda: client.hgetall(RUN_KEY))
    return wrote, set_ttl, indexed, listed, trimmed, found, of_all, cleaned, refused


ENTRIES_KEY = "roadmap:v1:brain-entries:x"
PENDING_WS_KEY = "roadmap:v1:brain-pending-ws:x"
LIMITS_WS_KEY = "roadmap:v1:brain-limits:ws:x"
PENDING_JOB_KEY = "roadmap:v1:brain-pending-job:x"
# The scope of the hashes that brainmcp measures (#10904).
MEASURE_SCOPE = "example/app"


def only_brain_and_brainmcp_read_the_entries(client: valkey.Valkey) -> tuple[Any, ...]:
    """brain writes one durable entry, and each of the six users reads it: only brain and brainmcp
    get the value (#9691)."""
    wrote = client.hset(ENTRIES_KEY, "f", "v")
    reads: list[str] = []
    for user in ("brain", "brainmcp", "agent", "router", "sweep", "metrics"):
        _auth(client, user)
        reads.append(f"{user}:{_read(lambda: client.hget(ENTRIES_KEY, 'f'))}")
    _auth(client, "brain")
    cleaned = client.delete(ENTRIES_KEY)
    return wrote, *reads, cleaned


def _read(call: Callable[[], Any]) -> str:
    """The value that a call reads, or the class of the error that it raises."""
    try:
        return str(call())
    except ResponseError as exc:
        return type(exc).__name__


def the_brain_roles_keep_to_their_pending_hash(client: valkey.Valkey) -> tuple[Any, ...]:
    """sweep may not write the pending hash of a workstation or its window, brainmcp may not
    write the pending hash of a job and reads the size of an entry hash, and brain reads INFO
    (#9691)."""
    wrote = client.hset(ENTRIES_KEY, "f", "v")
    _auth(client, "sweep")
    sweep_pending = _refusal(lambda: client.hset(PENDING_WS_KEY, "f", "v"))
    sweep_limits = _refusal(lambda: client.hset(LIMITS_WS_KEY, "f", "v"))
    _auth(client, "brainmcp")
    mcp_job = _refusal(lambda: client.hset(PENDING_JOB_KEY, "f", "v"))
    mcp_size = client.execute_command("MEMORY", "USAGE", ENTRIES_KEY, "SAMPLES", "0")
    mcp_pending = client.hset(PENDING_WS_KEY, "f", "v")
    mcp_window = client.hset(LIMITS_WS_KEY, "f", "v")
    _auth(client, "brain")
    reads_info = "valkey_version" in client.execute_command("INFO", "server")
    cleaned = client.delete(ENTRIES_KEY, PENDING_WS_KEY, LIMITS_WS_KEY)
    return (
        wrote,
        sweep_pending,
        sweep_limits,
        mcp_job,
        isinstance(mcp_size, int) and mcp_size > 0,
        mcp_pending,
        mcp_window,
        reads_info,
        cleaned,
    )


def brainmcp_measures_each_brain_hash(client: valkey.Valkey) -> tuple[Any, ...]:
    """brain writes one field into each brain hash of a scope, and brainmcp measures them with
    the pipeline of the state cycle and of the caps: each size is above 0 (#10904)."""
    keys = [
        entries_key(MEASURE_SCOPE),
        *(pending_key(origin, MEASURE_SCOPE) for origin in GateOrigin),
        deny_key(MEASURE_SCOPE),
        RepoRef(MEASURE_SCOPE).valkey_key("brain-jobdigest"),
    ]
    wrote = sum(client.hset(key, "f", "v") for key in keys)
    _auth(client, "brainmcp")
    sizes = measure_hashes(_product(client), (MEASURE_SCOPE,))
    _auth(client, "brain")
    cleaned = client.delete(*keys)
    return wrote, sorted(sizes) == sorted(keys), all(size > 0 for size in sizes.values()), cleaned


def sweep_acquires_the_sweep_lock(client: valkey.Valkey) -> tuple[Any, ...]:
    """`sweep` acquires, reads, and releases `roadmap:v1:lock:sweep:<owner>/<name>` (#4574)."""
    from devops_cli.roadmap.sweep import sweep_lock_key

    key = sweep_lock_key("dan-petty/devops-cli")
    lock = client.lock(key, timeout=60, thread_local=False)
    acquired = bool(lock.acquire(blocking=False, token="sweep-lock-test-token"))
    contended = bool(
        client.lock(key, timeout=60, thread_local=False).acquire(
            blocking=False, token="sweep-lock-other-token"
        )
    )
    lock.release()
    return (acquired, contended, client.exists(key))


def sweep_writes_roadmap_state_keys(client: valkey.Valkey) -> tuple[Any, ...]:
    """`sweep` reads and writes `sched`, `release`, `item`, `items` (with `RENAME`), `run`, and
    `runs` (#11133)."""
    sched_key = RUN_REPO.valkey_key("sched")
    release_key = RUN_REPO.valkey_key("release")
    wrote_sched = client.set(sched_key, "{}")
    read_sched = client.get(sched_key)
    wrote_release = client.set(release_key, "{}")
    read_release = client.get(release_key)
    wrote_item = client.hset(READ_MODEL_ITEM_KEY, mapping={"number": "4582", "state": "open"})
    added = client.sadd(READ_MODEL_TEMP_KEY, "4582")
    renamed = client.rename(READ_MODEL_TEMP_KEY, READ_MODEL_ITEMS_KEY)
    members = sorted(str(m) for m in client.smembers(READ_MODEL_ITEMS_KEY))
    wrote_run = client.hset(RUN_KEY, mapping={"run_id": "acl-probe", "repo": RUN_REPO.key})
    indexed = client.zadd(RUN_INDEX_KEY, {"acl-probe": FIXED_CLOCK})
    listed = client.zadd(RUN_ALL_KEY, {f"{RUN_REPO.key}:acl-probe": FIXED_CLOCK})
    cleaned = client.delete(
        sched_key,
        release_key,
        READ_MODEL_ITEM_KEY,
        READ_MODEL_ITEMS_KEY,
        RUN_KEY,
        RUN_INDEX_KEY,
        RUN_ALL_KEY,
    )
    return (
        wrote_sched,
        read_sched,
        wrote_release,
        read_release,
        wrote_item,
        added,
        renamed,
        members,
        wrote_run,
        indexed,
        listed,
        cleaned,
    )


def sweep_writes_absent_waiting_key(client: valkey.Valkey) -> tuple[Any, ...]:
    """`sweep` writes, reads, and unlinks `roadmap:v1:absent:*`, and unlinks each state key kind
    (#11134)."""
    absent_key = "roadmap:v1:absent:0123456789abcdef"
    sched_key = RUN_REPO.valkey_key("sched")
    release_key = RUN_REPO.valkey_key("release")
    wrote_absent = client.set(absent_key, '{"repo":"acme/old"}')
    read_absent = client.get(absent_key)
    unlinked_absent = client.unlink(absent_key)
    client.set(sched_key, "{}")
    client.set(release_key, "{}")
    client.hset(READ_MODEL_ITEM_KEY, mapping={"number": "4582", "state": "open"})
    client.sadd(READ_MODEL_ITEMS_KEY, "4582")
    client.hset(RUN_KEY, mapping={"run_id": "acl-probe", "repo": RUN_REPO.key})
    client.zadd(RUN_INDEX_KEY, {"acl-probe": FIXED_CLOCK})
    unlinked_state = (
        int(client.unlink(sched_key) or 0)
        + int(client.unlink(release_key) or 0)
        + int(client.unlink(READ_MODEL_ITEM_KEY) or 0)
        + int(client.unlink(READ_MODEL_ITEMS_KEY) or 0)
        + int(client.unlink(RUN_KEY) or 0)
        + int(client.unlink(RUN_INDEX_KEY) or 0)
    )
    return (wrote_absent, read_absent, unlinked_absent, unlinked_state)


@dataclass(frozen=True)
class AclScenario:
    """A scenario: its name, the user that it connects as, and its calls."""

    name: str
    user: str
    run: Callable[[valkey.Valkey], tuple[Any, ...]]


@contextmanager
def _fixed_limits_clock() -> Iterator[None]:
    """Freeze the clock that `limits` gives its moving-window scripts, so a record replays."""
    from limits.storage import redis as limits_redis

    real = limits_redis.time
    limits_redis.time = SimpleNamespace(time=lambda: FIXED_CLOCK)
    try:
        yield
    finally:
        limits_redis.time = real


def sweep_sends_a_job_proposal(client: valkey.Valkey) -> tuple[Any, ...]:
    """`sweep` sends one job lesson, 5 `wrong` flags of one run and a sixth that its own window
    refuses, and measures the job digest hash (#11727)."""
    from devops_cli.roadmap.brain_store import Caller, ProposalRequest, propose
    from devops_cli.valkey.cache import ValkeyCacheTier, install_roadmap_state_tier

    scope = MEASURE_SCOPE
    deny = deny_key(scope)
    digest = RepoRef(scope).valkey_key("brain-jobdigest")
    pending = pending_key(GateOrigin.JOB, scope)
    windows = (
        "roadmap:v1:brain-limits:job:LIMITER/example/app/10/1/day",
        "roadmap:v1:brain-limits:job:LIMITER/run/run-1/1/1/day",
        "roadmap:v1:brain-limits:job:LIMITER/wrong/run/run-1/5/1/day",
    )
    _auth(client, "brain")
    client.hset(deny, "f", "v")
    client.hset(digest, "f", "v")
    _auth(client, "sweep")
    install_roadmap_state_tier(ValkeyCacheTier(_product(client)))
    caller = Caller(GateOrigin.JOB, "engine-1", scope=scope, run="run-1")
    now = datetime.fromtimestamp(FIXED_CLOCK, UTC)
    try:
        with _fixed_limits_clock():
            lesson = propose(
                caller,
                ProposalRequest(
                    op="add",
                    kind="lesson",
                    scope=scope,
                    title="ACL job lesson",
                    body="The tests of example/app run in one job.",
                    topic="check:tests",
                ),
                now=now,
            )
            flags = [
                propose(
                    caller,
                    ProposalRequest(
                        op="wrong",
                        kind="",
                        scope=scope,
                        body=f"Wrong flag {number}.",
                        identifier=f"{number:016x}",
                        topic="check:wrong",
                    ),
                    now=now,
                )
                for number in range(1, 7)
            ]
    finally:
        install_roadmap_state_tier(None)
    size = client.execute_command("MEMORY", "USAGE", digest, "SAMPLES", "0")
    _auth(client, "brain")
    client.delete(deny, digest)
    _auth(client, "sweep")
    client.delete(pending, *windows)
    answers = [lesson.answer, *(flag.answer for flag in flags)]
    return (*answers, isinstance(size, int) and size > 0)


ACL_SCENARIOS: tuple[AclScenario, ...] = (
    AclScenario("router_writes_the_sentinel", "router", router_writes_the_sentinel),
    AclScenario(
        "router_is_refused_keys_and_config_get", "router", router_is_refused_keys_and_config_get
    ),
    AclScenario("router_runs_the_window_commands", "router", router_runs_the_window_commands),
    AclScenario("sweep_reads_the_sentinel", "router", sweep_reads_the_sentinel),
    AclScenario("sweep_is_refused_the_writes", "router", sweep_is_refused_the_writes),
    AclScenario("agent_reaches_no_key_but_the_pause", "agent", agent_reaches_no_key_but_the_pause),
    AclScenario("router_reaches_no_brain_key", "router", router_reaches_no_brain_key),
    AclScenario(
        "sweep_reads_only_the_brain_kinds_of_a_job",
        "brain",
        sweep_reads_only_the_brain_kinds_of_a_job,
    ),
    AclScenario("sweep_reads_the_digest_of_an_item", "brain", sweep_reads_the_digest_of_an_item),
    AclScenario("agent_reads_the_pause", "router", agent_reads_the_pause),
    AclScenario("sweep_reads_the_pause", "router", sweep_reads_the_pause),
    AclScenario("metrics_reads_appendonly", "metrics", metrics_reads_appendonly),
    AclScenario(
        "router_writes_and_sweep_requires_the_sentinel",
        "router",
        router_writes_and_sweep_requires_the_sentinel,
    ),
    AclScenario(
        "check_writes_the_sentinel_as_router", "router", check_writes_the_sentinel_as_router
    ),
    AclScenario(
        "router_and_sweep_acquire_record_lock", "router", router_and_sweep_acquire_record_lock
    ),
    AclScenario(
        "router_writes_item_read_model_and_renames_set",
        "router",
        router_writes_item_read_model_and_renames_set,
    ),
    AclScenario(
        "router_writes_a_run_record_that_agent_cannot_read",
        "router",
        router_writes_a_run_record_that_agent_cannot_read,
    ),
    AclScenario(
        "only_brain_and_brainmcp_read_the_entries",
        "brain",
        only_brain_and_brainmcp_read_the_entries,
    ),
    AclScenario(
        "the_brain_roles_keep_to_their_pending_hash",
        "brain",
        the_brain_roles_keep_to_their_pending_hash,
    ),
    AclScenario("brainmcp_measures_each_brain_hash", "brain", brainmcp_measures_each_brain_hash),
    AclScenario("sweep_acquires_the_sweep_lock", "sweep", sweep_acquires_the_sweep_lock),
    AclScenario("sweep_writes_roadmap_state_keys", "sweep", sweep_writes_roadmap_state_keys),
    AclScenario("sweep_writes_absent_waiting_key", "sweep", sweep_writes_absent_waiting_key),
    AclScenario("sweep_sends_a_job_proposal", "sweep", sweep_sends_a_job_proposal),
)
