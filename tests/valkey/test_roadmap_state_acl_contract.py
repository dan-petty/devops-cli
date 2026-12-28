"""The ACL users of `valkey-roadmap` on the recorded replies of a real `valkey-server` (#9468).

Each scenario of `tests/support/valkey_acl_scenarios.py` runs through a real valkey-py client over
`RecordedValkey`, which replays the replies of a `valkey-server` that loaded the aclfile of
`ROADMAP_STATE_VALKEY_ACL_TEMPLATE` with test passwords. The record keeps the SHA-256 of the
template, so a change of an ACL line fails here until somebody records again. These replies are
the premise that router writes and reads the sentinel, and that sweep reads it as a stage or runner
Job does at `require_sentinel`. They also prove the refusals that
`devops k8s valkey-roadmap-check` reads in its acl row, with no password of the store in git or on
a command line.
"""

from __future__ import annotations

from typing import Any

import pytest
import valkey

from tests.support.valkey_acl_scenarios import (
    ACL_SCENARIOS,
    AclScenario,
    client_as,
    template_sha256,
)
from tests.support.valkey_replay import ACL_RECORD, RecordedValkey

EXPECTED: dict[str, tuple[Any, ...]] = {
    "router_writes_the_sentinel": (True, None, 1, -1, 1),
    "router_is_refused_keys_and_config_get": ("NoPermissionError", "NoPermissionError"),
    "router_runs_the_window_commands": (2, 40, (1, 1, 1), (1, 1, 1)),
    "sweep_reads_the_sentinel": (1, "2026-12-11T00:00:00+00:00", 1),
    "sweep_is_refused_the_writes": (
        "NoPermissionError",
        "NoPermissionError",
        "NoPermissionError",
        0,
        1,
    ),
    "agent_reaches_no_key_but_the_pause": (*("NoPermissionError",) * 10, "None"),
    "router_reaches_no_brain_key": ("NoPermissionError",) * 18,
    "sweep_reads_only_the_brain_kinds_of_a_job": (
        11,
        "brain-item:v",
        "brain-tool:v",
        "brain-ref:NoPermissionError",
        "brain-sync:NoPermissionError",
        "brain-events:NoPermissionError",
        "brain-proposal:NoPermissionError",
        "brain-insight:NoPermissionError",
        "brain-judged:NoPermissionError",
        "brain-run:NoPermissionError",
        "brain-jobdigest:v",
        "brain-deny:v",
        "NoPermissionError",
        "NoPermissionError",
        11,
    ),
    "sweep_reads_the_digest_of_an_item": (
        "new",
        "new",
        [
            {
                "item": 1,
                "checked": "2026-12-11",
                "verdict": "partly",
                "tool": "github.com/example/widget-kit",
                "tool_name": "Widget Kit",
                "rejected_by": [],
            }
        ],
        3,
    ),
    "agent_reads_the_pause": (
        True,
        1,
        -1,
        "2026-12-11T12:00:00+00:00",
        "NoPermissionError",
        "2026-12-11T12:00:00+00:00",
        1,
        None,
    ),
    "sweep_reads_the_pause": (
        True,
        "2026-12-11T12:00:00+00:00",
        "NoPermissionError",
        1,
        None,
    ),
    "metrics_reads_appendonly": ({"appendonly": "no"}, "NoPermissionError"),
    "router_writes_and_sweep_requires_the_sentinel": (True, None, 1),
    "check_writes_the_sentinel_as_router": ("written on a new store", True, 1, 1),
    "router_and_sweep_acquire_record_lock": (
        True,
        True,
        True,
        True,
        True,
        True,
        "NoPermissionError",
    ),
    "router_writes_item_read_model_and_renames_set": (
        2,
        True,
        1,
        True,
        ["4582"],
        "open",
        2,
    ),
    "router_writes_a_run_record_that_agent_cannot_read": (
        5,
        True,
        1,
        1,
        0,
        ["acl-probe"],
        ["acl-probe"],
        3,
        "NoPermissionError",
    ),
    "only_brain_and_brainmcp_read_the_entries": (
        1,
        "brain:v",
        "brainmcp:v",
        "agent:NoPermissionError",
        "router:NoPermissionError",
        "sweep:NoPermissionError",
        "metrics:NoPermissionError",
        1,
    ),
    "the_brain_roles_keep_to_their_pending_hash": (
        1,
        "NoPermissionError",
        "NoPermissionError",
        "NoPermissionError",
        True,
        1,
        1,
        True,
        3,
    ),
    "brainmcp_measures_each_brain_hash": (6, True, True, 6),
    "sweep_acquires_the_sweep_lock": (True, False, 0),
    "sweep_writes_roadmap_state_keys": (
        True,
        "{}",
        True,
        "{}",
        2,
        1,
        True,
        ["4582"],
        2,
        1,
        1,
        7,
    ),
    "sweep_writes_absent_waiting_key": (True, '{"repo":"acme/old"}', 1, 6),
    "sweep_sends_a_job_proposal": (
        "pending",
        "pending",
        "pending",
        "pending",
        "pending",
        "pending",
        "refused_cap:rate",
        True,
    ),
}


def _record() -> dict[str, Any]:
    import json

    record: dict[str, Any] = json.loads(ACL_RECORD.read_text(encoding="utf-8"))
    return record


def _replay(scenario: AclScenario) -> tuple[tuple[Any, ...], list[str], int]:
    with RecordedValkey(_record()["scenarios"][scenario.name]) as server:
        client = client_as(scenario.user, server.port)
        try:
            seen = scenario.run(client)
        finally:
            client.close()
    return seen, server.unexpected, server.remaining


def _scenario(name: str) -> AclScenario:
    (scenario,) = [s for s in ACL_SCENARIOS if s.name == name]
    return scenario


def test_the_acl_record_matches_the_template() -> None:
    """The record is of the ACL template, of the locked valkey-py and of each scenario."""
    record = _record()
    assert (
        record["acl_template_sha256"],
        record["valkey_py"],
        sorted(record["scenarios"]),
    ) == (template_sha256(), valkey.__version__, sorted(s.name for s in ACL_SCENARIOS))


def test_router_writes_the_sentinel_with_nx_and_reads_it() -> None:
    assert _replay(_scenario("router_writes_the_sentinel")) == (
        EXPECTED["router_writes_the_sentinel"],
        [],
        0,
    )


def test_router_is_refused_keys_and_config_get() -> None:
    assert _replay(_scenario("router_is_refused_keys_and_config_get")) == (
        EXPECTED["router_is_refused_keys_and_config_get"],
        [],
        0,
    )


def test_router_deletes_an_exact_window_key_and_runs_time_script_load_and_evalsha() -> None:
    assert _replay(_scenario("router_runs_the_window_commands")) == (
        EXPECTED["router_runs_the_window_commands"],
        [],
        0,
    )


def test_sweep_reads_the_sentinel_under_its_read_selector() -> None:
    """The premise of the gate: sweep holds `%R~roadmap:v1:sentinel`, and EXISTS gives 1."""
    assert _replay(_scenario("sweep_reads_the_sentinel")) == (
        EXPECTED["sweep_reads_the_sentinel"],
        [],
        0,
    )


def test_sweep_is_refused_set_and_persist_of_the_sentinel_and_a_delivery_write() -> None:
    assert _replay(_scenario("sweep_is_refused_the_writes")) == (
        EXPECTED["sweep_is_refused_the_writes"],
        [],
        0,
    )


def test_agent_reaches_no_key_but_the_pause() -> None:
    """agent holds `%R~roadmap:pause` and no brain kind (#9700)."""
    name = "agent_reaches_no_key_but_the_pause"
    assert _replay(_scenario(name)) == (EXPECTED[name], [], 0)


def test_router_reaches_no_brain_key() -> None:
    """The Service pod runs no round, so router holds no brain kind (#9700)."""
    name = "router_reaches_no_brain_key"
    assert _replay(_scenario(name)) == (EXPECTED[name], [], 0)


def test_sweep_reads_only_the_brain_kinds_of_a_job() -> None:
    """Of the old kinds, sweep reads `brain-item` and `brain-tool` only, and writes neither
    (#9700)."""
    name = "sweep_reads_only_the_brain_kinds_of_a_job"
    assert _replay(_scenario(name)) == (EXPECTED[name], [], 0)


@pytest.mark.usefixtures("keyring_store")
def test_sweep_reads_the_digest_of_an_item() -> None:
    """The two kinds are enough for `read_digest` in `prepare` of `roadmap-alternatives`
    (#9700)."""
    name = "sweep_reads_the_digest_of_an_item"
    assert _replay(_scenario(name)) == (EXPECTED[name], [], 0)


def test_agent_reads_the_pause_and_may_not_write_it() -> None:
    """The premise of #8979: agent and brain hold `%R~roadmap:pause`, so the strict read of a
    scheduled run gives the end time of the pause, and a store with no key gives no pause."""
    assert _replay(_scenario("agent_reads_the_pause")) == (
        EXPECTED["agent_reads_the_pause"],
        [],
        0,
    )


def test_sweep_reads_the_pause_and_may_not_write_it() -> None:
    """The premise of #10142: sweep holds `%R~roadmap:pause`, so `roadmap-resolve --skip-if-paused`
    reads the pause key without NOPERM while still being refused writes."""
    assert _replay(_scenario("sweep_reads_the_pause")) == (
        EXPECTED["sweep_reads_the_pause"],
        [],
        0,
    )


def test_metrics_reads_config_get_appendonly() -> None:
    assert _replay(_scenario("metrics_reads_appendonly")) == (
        EXPECTED["metrics_reads_appendonly"],
        [],
        0,
    )


@pytest.mark.usefixtures("keyring_store")
def test_write_sentinel_as_router_then_require_sentinel_as_sweep_passes() -> None:
    """`SharedState.write_sentinel` as router, then `require_sentinel` and `round_hold` as sweep,
    raise nothing: a stage or runner Job finds the sentinel that the Service wrote."""
    assert _replay(_scenario("router_writes_and_sweep_requires_the_sentinel")) == (
        EXPECTED["router_writes_and_sweep_requires_the_sentinel"],
        [],
        0,
    )


@pytest.mark.usefixtures("keyring_store")
def test_init_sentinel_as_router_leaves_exists_sentinel_1() -> None:
    """`run_store_rows` with `init_sentinel=True` as router writes the sentinel under the ACL of
    the template, and `EXISTS roadmap:v1:sentinel` then gives 1 (#9468, criterion c)."""
    assert _replay(_scenario("check_writes_the_sentinel_as_router")) == (
        EXPECTED["check_writes_the_sentinel_as_router"],
        [],
        0,
    )


def test_router_and_sweep_acquire_extend_and_release_record_lock() -> None:
    """Both router and sweep hold `~roadmap:v1:lock:record:*` and run lock commands; agent cannot."""
    assert _replay(_scenario("router_and_sweep_acquire_record_lock")) == (
        EXPECTED["router_and_sweep_acquire_record_lock"],
        [],
        0,
    )


def test_router_writes_item_read_model_and_renames_set() -> None:
    """router holds `~roadmap:v1:item:*`, `~roadmap:v1:items:*`, and `+rename` after `-@dangerous` (#4582)."""
    assert _replay(_scenario("router_writes_item_read_model_and_renames_set")) == (
        EXPECTED["router_writes_item_read_model_and_renames_set"],
        [],
        0,
    )


def test_router_writes_a_run_record_that_agent_cannot_read() -> None:
    """router holds `~roadmap:v1:run:*` and `~roadmap:v1:runs:*` (#4589)."""
    assert _replay(_scenario("router_writes_a_run_record_that_agent_cannot_read")) == (
        EXPECTED["router_writes_a_run_record_that_agent_cannot_read"],
        [],
        0,
    )


def test_only_brain_and_brainmcp_read_the_entries() -> None:
    """Requirement: only `brain` and `brainmcp` read `roadmap:v1:brain-entries:<scope>` (#9691)."""
    name = "only_brain_and_brainmcp_read_the_entries"
    assert _replay(_scenario(name)) == (EXPECTED[name], [], 0)


def test_the_brain_roles_keep_to_their_pending_hash() -> None:
    """Requirement: sweep and brainmcp are refused the writes of the other roles, brainmcp reads
    the size of an entry hash and brain reads INFO (#9691)."""
    name = "the_brain_roles_keep_to_their_pending_hash"
    assert _replay(_scenario(name)) == (EXPECTED[name], [], 0)


def test_brainmcp_measures_each_brain_hash_with_the_pipeline_of_the_state_cycle() -> None:
    """The premise of the brain gauges and of the caps of a workstation proposal: brainmcp reads
    the size of each brain hash of a scope, the job digest too, in one pipeline (#10904)."""
    assert _replay(_scenario("brainmcp_measures_each_brain_hash")) == (
        EXPECTED["brainmcp_measures_each_brain_hash"],
        [],
        0,
    )


def test_sweep_acquires_the_sweep_lock() -> None:
    """`sweep` acquires, contends with, and releases its per-repository lock key (#4574)."""
    assert _replay(_scenario("sweep_acquires_the_sweep_lock")) == (
        EXPECTED["sweep_acquires_the_sweep_lock"],
        [],
        0,
    )


def test_sweep_writes_roadmap_state_keys() -> None:
    """`sweep` reads and writes `sched`, `release`, `item`, `items` (with `RENAME`), `run`, and
    `runs` (#11133)."""
    assert _replay(_scenario("sweep_writes_roadmap_state_keys")) == (
        EXPECTED["sweep_writes_roadmap_state_keys"],
        [],
        0,
    )


@pytest.mark.usefixtures("keyring_store")
def test_sweep_sends_a_job_proposal_and_wrong_flags() -> None:
    """`sweep` sends a job lesson, 5 `wrong` flags of one run and a sixth refused flag, and
    measures the job digest hash, with no `NOPERM` (#11727)."""
    assert _replay(_scenario("sweep_sends_a_job_proposal")) == (
        EXPECTED["sweep_sends_a_job_proposal"],
        [],
        0,
    )
