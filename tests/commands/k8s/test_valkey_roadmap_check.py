"""`devops k8s valkey-roadmap-check` (#4563, #9468).

With `--in-cluster`, the store rows run in the process over the tier of the roadmap state on an
in-memory server, as in the Job of the check, with no kube context. The fake has no ACL users, so `_AclClient` refuses the commands that an ACL user of
`ROADMAP_STATE_VALKEY_ACL_TEMPLATE` may not run, with the error of a real refusal.
`tests/valkey/test_roadmap_state_acl_contract.py` proves those refusals on the recorded replies of
a real `valkey-server`. On a workstation, the command starts the Job through `execute_job`, which a
test replaces, and probes the perimeter through `probe_from_pod`, which a test replaces too.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator
from types import SimpleNamespace
from typing import Any

import pytest
from fakeredis import FakeServer
from typer.testing import CliRunner
from valkey.exceptions import AuthenticationError, NoPermissionError

from devops_cli.commands.k8s import app as k8s_app
from devops_cli.commands.k8s.cluster_jobs import JobRun
from devops_cli.exceptions.valkey import ValkeyAuthenticationError, ValkeyCommandError
from devops_cli.k8s.cluster_job import VALKEY_ROADMAP_CHECK_TEMPLATE
from devops_cli.roadmap.shared_state import (
    SENTINEL_KEY,
    WINDOW_KEY_PREFIX,
    RequestLimits,
    RequestWindows,
    SharedState,
)
from devops_cli.valkey.cache import (
    ValkeyCacheTier,
    install_roadmap_state_tier,
    reset_roadmap_state_tier,
)
from devops_cli.valkey.client import ValkeyClient
from tests.support.fakes.valkey import valkey_client_on

runner = CliRunner()

_MODULE = "devops_cli.commands.k8s.valkey_roadmap_check"
_SWEEP_VARIABLE = "DEVOPS_CLI_ROADMAP_STATE_SWEEP_PASSWORD"
_METRICS_VARIABLE = "DEVOPS_CLI_ROADMAP_STATE_METRICS_PASSWORD"
# Obvious test values: no real password of the store.
_SWEEP_PASSWORD = "sweep-test-password"
_METRICS_PASSWORD = "metrics-test-password"
_SWEEP_KEYS = ("roadmap:v1:limits:", "roadmap:v1:hold:", "roadmap:v1:halt:")


def _sweep_refuses(words: tuple[str, ...]) -> bool:
    """Whether the ACL line of sweep refuses a write: it writes only its 3 key patterns."""
    name = words[0].upper()
    return name in {"SET", "PERSIST", "DEL"} and not words[1].startswith(_SWEEP_KEYS)


def _router_refuses(words: tuple[str, ...]) -> bool:
    """Whether the ACL line of router refuses the command: `-@dangerous` holds KEYS and CONFIG."""
    return words[0].upper() in {"KEYS", "CONFIG"}


class _AclClient(ValkeyClient):
    """A client over the fake that refuses the commands that `refuses` names with NOPERM, as the
    ACL of its user does, keeps the words of each command, and gives a fixed reply for each
    command of `answers`."""

    def __init__(
        self,
        server: FakeServer,
        refuses: Callable[[tuple[str, ...]], bool] = lambda _words: False,
        answers: dict[tuple[str, ...], Any] | None = None,
    ) -> None:
        self.sent: list[tuple[str, ...]] = []
        inner = valkey_client_on(
            server, after_command=lambda args: self.sent.append(tuple(map(str, args)))
        )
        self.__dict__.update(vars(inner))
        self._refuses = refuses
        self._answers = answers or {}

    def execute(self, *parts: Any) -> Any:
        words = tuple(map(str, parts))
        if words in self._answers:
            self.sent.append(words)
            return self._answers[words]
        if self._refuses(words):
            self.sent.append(words)
            refusal = NoPermissionError("this user has no permissions to run this command")
            raise ValkeyCommandError(str(refusal)) from refusal
        return super().execute(*parts)


class _WrongPassword(ValkeyClient):
    """A client whose each command the server refuses with WRONGPASS."""

    def __init__(self, server: FakeServer) -> None:
        self.__dict__.update(vars(valkey_client_on(server)))

    def execute(self, *parts: Any) -> Any:
        refusal = AuthenticationError("invalid username-password pair or user is disabled")
        raise ValkeyAuthenticationError(str(refusal), host=self.host, port=self.port) from refusal

    def pipeline(self, commands: Any) -> list[Any]:
        return [self.execute(*command) for command in commands]


@pytest.fixture
def store(
    valkey_server: FakeServer, keyring_store: object
) -> Iterator[Callable[[ValkeyClient], None]]:
    """Install a client as the client of the tier of the roadmap state: the configured user. The
    keyring is empty, so a password comes only from its variable."""

    def install(client: ValkeyClient) -> None:
        install_roadmap_state_tier(ValkeyCacheTier(client))

    try:
        yield install
    finally:
        reset_roadmap_state_tier()


@pytest.fixture
def other_users(monkeypatch: pytest.MonkeyPatch) -> dict[str, ValkeyClient]:
    """The clients that `roadmap_state_client_as` gives for sweep and metrics, by user; each call
    is kept in `calls` with its user and password."""
    clients: dict[str, ValkeyClient] = {}
    calls: list[tuple[str, str]] = []

    def client_as(user: str, password: str) -> ValkeyClient | None:
        calls.append((user, password))
        return clients[user]

    monkeypatch.setattr(f"{_MODULE}.roadmap_state_client_as", client_as)
    clients["__calls__"] = calls  # type: ignore[assignment]
    return clients


def _in_cluster(*rows: str, init_sentinel: bool = False) -> Any:
    args = ["valkey-roadmap-check", "--in-cluster"]
    for row in rows:
        args += ["--only", row]
    if init_sentinel:
        args.append("--init-sentinel")
    return runner.invoke(k8s_app, args)


def _with_sentinel(server: FakeServer) -> FakeServer:
    assert SharedState(valkey_client_on(server), "init").write_sentinel()
    return server


def test_in_cluster_only_sentinel_exits_1_and_names_the_key_on_a_store_with_no_sentinel(
    valkey_server: FakeServer, store: Callable[[ValkeyClient], None]
) -> None:
    """A store that holds no sentinel fails the check with exit 1, not 75."""
    store(valkey_client_on(valkey_server))

    result = _in_cluster("sentinel")

    assert (result.exit_code, SENTINEL_KEY in result.output, "holds no" in result.output) == (
        1,
        True,
        True,
    )


def test_in_cluster_only_sentinel_exits_0_when_the_sentinel_is_present(
    valkey_server: FakeServer, store: Callable[[ValkeyClient], None]
) -> None:
    store(valkey_client_on(_with_sentinel(valkey_server)))

    result = _in_cluster("sentinel")

    assert (result.exit_code, "present" in result.output) == (0, True)


@pytest.mark.usefixtures("keyring_store")
def test_in_cluster_only_sentinel_exits_75_when_the_store_does_not_answer(
    config: Callable[..., Any], refusing_port: int
) -> None:
    """A store that does not answer is a fault that can pass: exit 75, so a retry can run."""
    config(
        roadmap={"state": {"url": f"valkey://127.0.0.1:{refusing_port}/0", "username": "router"}}
    )
    reset_roadmap_state_tier()
    try:
        result = _in_cluster("sentinel")
    finally:
        reset_roadmap_state_tier()

    assert (result.exit_code, "did not answer" in result.output) == (75, True)


def test_in_cluster_only_sentinel_exits_1_on_an_authentication_refusal(
    valkey_server: FakeServer, store: Callable[[ValkeyClient], None]
) -> None:
    """A wrong password or user is no fault that can pass: exit 1, also when its error is a
    connection error of valkey-py."""
    store(_WrongPassword(_with_sentinel(valkey_server)))

    result = _in_cluster("sentinel")

    assert (result.exit_code, "ValkeyAuthenticationError" in result.output) == (1, True)


@pytest.mark.usefixtures("keyring_store")
def test_in_cluster_only_sentinel_exits_1_when_no_store_is_configured() -> None:
    install_roadmap_state_tier(None)
    try:
        result = _in_cluster("sentinel")
    finally:
        reset_roadmap_state_tier()

    assert (result.exit_code, "roadmap.state.url" in result.output) == (1, True)


def test_the_sentinel_row_also_reads_as_sweep_when_the_sweep_credential_is_set(
    valkey_server: FakeServer,
    store: Callable[[ValkeyClient], None],
    other_users: dict[str, Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _with_sentinel(valkey_server)
    store(valkey_client_on(valkey_server))
    sweep = _AclClient(valkey_server, _sweep_refuses)
    other_users["sweep"] = sweep
    monkeypatch.setenv(_SWEEP_VARIABLE, _SWEEP_PASSWORD)

    result = _in_cluster("sentinel")

    assert (
        result.exit_code,
        ("EXISTS", SENTINEL_KEY) in sweep.sent,
        other_users["__calls__"],
        _SWEEP_PASSWORD in result.output,
    ) == (0, True, [("sweep", _SWEEP_PASSWORD)], False)


def test_init_sentinel_writes_the_sentinel_when_a_later_row_raises(
    valkey_server: FakeServer,
    store: Callable[[ValkeyClient], None],
    other_users: dict[str, Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The sentinel row runs first, and a row that raises does not stop the next rows: here the
    appendonly row has no password of metrics."""
    router = valkey_client_on(valkey_server)
    store(router)
    other_users["sweep"] = _AclClient(valkey_server, _sweep_refuses)
    monkeypatch.setenv(_SWEEP_VARIABLE, _SWEEP_PASSWORD)

    result = _in_cluster(init_sentinel=True)

    assert (
        result.exit_code,
        router.execute("EXISTS", SENTINEL_KEY),
        "written on a new store, read as sweep too" in result.output,
        _METRICS_VARIABLE in result.output,
    ) == (1, 1, True, True)


def test_shared_window_deletes_its_probe_keys_and_sends_no_keys(
    valkey_server: FakeServer,
    store: Callable[[ValkeyClient], None],
    other_users: dict[str, Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The row admits one request as router and one as sweep on a probe installation, then
    deletes the exact keys of the probe: a window of another installation stays, and no client
    sends KEYS, which router may not run."""
    router = _AclClient(valkey_server, _router_refuses)
    store(router)
    sweep = _AclClient(valkey_server, _sweep_refuses)
    other_users["sweep"] = sweep
    monkeypatch.setenv(_SWEEP_VARIABLE, _SWEEP_PASSWORD)
    RequestWindows(valkey_client_on(valkey_server), "4563", RequestLimits(10, 10, 10)).admit()

    result = _in_cluster("shared-window")

    left = [str(key) for key in valkey_client_on(valkey_server).execute("KEYS", "*")]
    assert (
        result.exit_code,
        "router=2, sweep=2" in result.output,
        [key for key in left if key.startswith(WINDOW_KEY_PREFIX) and "check-" in key],
        [key for key in left if "4563" in key] != [],
        [words for words in router.sent + sweep.sent if words[0].upper() == "KEYS"],
    ) == (0, True, [], True, [])


@pytest.mark.parametrize(
    ("refused", "code"),
    [
        ({"SET", "PERSIST"}, 0),
        ({"SET"}, 1),
        ({"PERSIST"}, 1),
    ],
    ids=["refuses-both", "admits-persist", "admits-delivery-write"],
)
def test_the_acl_row_uses_its_own_sweep_client_and_passes_only_when_sweep_is_refused_both_writes(
    refused: set[str],
    code: int,
    valkey_server: FakeServer,
    store: Callable[[ValkeyClient], None],
    other_users: dict[str, Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _with_sentinel(valkey_server)
    router = _AclClient(valkey_server, _router_refuses)
    store(router)
    sweep = _AclClient(valkey_server, lambda words: words[0].upper() in refused)
    other_users["sweep"] = sweep
    monkeypatch.setenv(_SWEEP_VARIABLE, _SWEEP_PASSWORD)

    result = _in_cluster("acl")

    sweep_writes = [words[0] for words in sweep.sent if words[0] in {"SET", "PERSIST"}]
    assert (
        result.exit_code,
        sweep_writes,
        [words for words in router.sent if words[0] in {"SET", "PERSIST"}],
    ) == (code, ["SET", "PERSIST"], [])


def test_the_appendonly_row_reads_as_the_metrics_client(
    valkey_server: FakeServer,
    store: Callable[[ValkeyClient], None],
    other_users: dict[str, Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """router may not run CONFIG GET: the row reads `appendonly` as the user metrics."""
    store(_AclClient(valkey_server, _router_refuses))
    other_users["metrics"] = _AclClient(
        valkey_server, answers={("CONFIG", "GET", "appendonly"): ["appendonly", "yes"]}
    )
    monkeypatch.setenv(_METRICS_VARIABLE, _METRICS_PASSWORD)

    result = _in_cluster("appendonly")

    assert (result.exit_code, "appendonly=yes" in result.output, other_users["__calls__"]) == (
        0,
        True,
        [("metrics", _METRICS_PASSWORD)],
    )


def test_a_missing_sweep_or_metrics_credential_is_a_fail_row_that_names_its_variable(
    valkey_server: FakeServer, store: Callable[[ValkeyClient], None]
) -> None:
    store(valkey_client_on(_with_sentinel(valkey_server)))

    result = _in_cluster("acl", "appendonly", "shared-window")

    assert (
        result.exit_code,
        _SWEEP_VARIABLE in result.output,
        _METRICS_VARIABLE in result.output,
    ) == (1, True, True)


def test_in_cluster_refuses_only_perimeter() -> None:
    result = _in_cluster("perimeter")

    assert (result.exit_code, "perimeter" in result.output) == (2, True)


@pytest.fixture
def cluster(monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    """`execute_job` and `probe_from_pod` replaced: each call is kept, the Job exits with
    `job_code`, and the probe pod reaches the store when `reached` is True."""
    seen: dict[str, Any] = {"jobs": [], "probes": 0, "job_code": 0, "reached": False}

    def execute_job(args: list[str], context: str | None, **kwargs: Any) -> JobRun:
        seen["jobs"].append({"args": list(args), "context": context, **kwargs})
        return JobRun("valkey-roadmap-check-20261211-000000-abcd", exit_code=seen["job_code"])

    def probe_from_pod(**_kwargs: Any) -> list[Any]:
        seen["probes"] += 1
        return [SimpleNamespace(reached=seen["reached"])]

    monkeypatch.setattr(f"{_MODULE}.execute_job", execute_job)
    monkeypatch.setattr(f"{_MODULE}.probe_from_pod", probe_from_pod)
    monkeypatch.setattr(f"{_MODULE}.resolve_context", lambda context: context)
    return seen


@pytest.mark.parametrize(
    ("job_code", "reached", "init_sentinel", "code"),
    [
        (0, False, False, 0),
        (75, False, False, 75),
        (1, False, True, 1),
        (0, True, False, 1),
    ],
    ids=["pass", "job-unanswered", "job-fails-init", "perimeter-open"],
)
def test_the_workstation_run_probes_the_perimeter_and_runs_the_store_rows_in_the_check_job(
    cluster: dict[str, Any], job_code: int, reached: bool, init_sentinel: bool, code: int
) -> None:
    cluster["job_code"], cluster["reached"] = job_code, reached

    result = runner.invoke(
        k8s_app,
        ["valkey-roadmap-check", "--context", "homelab"]
        + (["--init-sentinel"] if init_sentinel else []),
    )

    (job,) = cluster["jobs"]
    expected_args = ["k8s", "valkey-roadmap-check", "--in-cluster", "--installation", "check"]
    assert (
        result.exit_code,
        cluster["probes"],
        job["template"],
        job["args"],
        job["wait"],
        job["context"],
    ) == (
        code,
        1,
        VALKEY_ROADMAP_CHECK_TEMPLATE,
        expected_args + (["--init-sentinel"] if init_sentinel else []),
        True,
        "homelab",
    )


def test_the_workstation_run_needs_no_roadmap_state_url(cluster: dict[str, Any]) -> None:
    """The workstation names no store: the Job reads it from the ConfigMap of the cluster."""
    install_roadmap_state_tier(None)
    try:
        result = runner.invoke(k8s_app, ["valkey-roadmap-check", "--only", "sentinel"])
    finally:
        reset_roadmap_state_tier()

    (job,) = cluster["jobs"]
    assert (result.exit_code, cluster["probes"], job["args"][-2:]) == (
        0,
        0,
        ["--only", "sentinel"],
    )


def test_only_perimeter_starts_no_job(cluster: dict[str, Any]) -> None:
    result = runner.invoke(k8s_app, ["valkey-roadmap-check", "--only", "perimeter"])

    assert (result.exit_code, cluster["probes"], cluster["jobs"]) == (0, 1, [])


def test_dry_run_lists_the_probe_pod_and_the_job_and_sends_no_request_and_no_password(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def refuse(*_args: Any, **_kwargs: Any) -> Any:
        raise AssertionError("a dry run sends no request")

    monkeypatch.setattr(f"{_MODULE}.execute_job", refuse)
    monkeypatch.setattr(f"{_MODULE}.probe_from_pod", refuse)
    monkeypatch.setenv(_SWEEP_VARIABLE, _SWEEP_PASSWORD)
    monkeypatch.setenv(_METRICS_VARIABLE, _METRICS_PASSWORD)

    result = runner.invoke(k8s_app, ["valkey-roadmap-check", "--init-sentinel", "--dry-run"])

    assert (
        result.exit_code,
        "valkey-roadmap-perimeter" in result.output,
        f"cronjob devops/{VALKEY_ROADMAP_CHECK_TEMPLATE.cronjob}" in result.output,
        "--init-sentinel" in result.output,
        _SWEEP_PASSWORD in result.output or _METRICS_PASSWORD in result.output,
    ) == (0, True, True, True, False)
