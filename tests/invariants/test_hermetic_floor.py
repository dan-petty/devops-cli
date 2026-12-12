"""Hermetic floor invariants: default deny of process, network, and keyring edges, telemetry-off
default, per-test process-wide state resets, and shared `config` and `cli` fixtures (#1310)."""

from __future__ import annotations

import ast
import os
import socket
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from devops_cli.config import os_keyring
from devops_cli.config.constants import CONST_FAIL_TO_PASS_HOST_PATH_GUARD_MESSAGE
from devops_cli.config.settings import load_settings
from devops_cli.telemetry.tracer import get_tracer
from tests.support import waits
from tests.support.fakes.keyring import FakeKeyring
from tests.support.paths import REPO_ROOT
from tests.support.sleep_budget import charged_seconds

_FLOOR_CONFTEST = """\
from __future__ import annotations

import pytest

from tests.conftest import (
    _hermetic_floor_dir,
    configure_edge_markers,
    deny_keyring_edge,
    deny_real_keyring,
    isolate_data_dir,
    isolate_devops_cli_config,
    isolate_docker_host,
    isolate_gh_config,
    isolate_git_config_env,
    isolate_keyring_backends,
    isolate_kubeconfig,
    isolate_llm_response_cache,
    isolate_own_source_repository,
    isolate_session_bus,
    isolate_ssh_agent,
    isolate_tempdir,
    isolate_tiktoken_cache,
    isolate_user_data_root,
    pin_github_session,
    preserve_cwd,
    prevent_external_network_calls,
    pytest_collection_modifyitems,
    pytest_configure as _root_pytest_configure,
    quiet_logfire_console,
    refuse_host_paths,
    refuse_real_programs,
    refuse_real_sleeps,
    refuse_real_sleeps_session,
    refused_program_stand_ins,
    refusing_port,
    reset_dry_run_state,
    reset_process_wide_state,
    runtime_dirs_root,
    unexpected_loopback_connects,
    unserved_side_channel_port,
)
from tests.support import config_write_guard, home_write_guard, spend_write_guard
from tests.support.bootstrap import isolate_home
from tests.support.config_write_guard import config_writes_stay_in_the_run
from tests.support.fakes.clock import clock
from tests.support.fakes.keyring import keyring_store
from tests.support.fakes.model import model_fake
from tests.support.fakes.scanners import scanner_fake
from tests.support.home_write_guard import (
    home_writes_stay_in_the_run,
    pytest_runtest_protocol,
)
from tests.support.spend_write_guard import spend_writes_stay_in_the_run


@pytest.hookimpl(trylast=True)
def pytest_configure(config: pytest.Config) -> None:
    isolate_home(config)
    config_write_guard.pytest_configure(config)
    spend_write_guard.pytest_configure(config)
    home_write_guard.pytest_configure(config)
    _root_pytest_configure(config)


def pytest_unconfigure(config: pytest.Config) -> None:
    config_write_guard.pytest_unconfigure(config)
    spend_write_guard.pytest_unconfigure(config)
    home_write_guard.pytest_unconfigure(config)


from tests.support.config import config
"""


def _run_with_floor(
    pytester: pytest.Pytester,
    monkeypatch: pytest.MonkeyPatch,
    source: str,
    *,
    extra_args: tuple[str, ...] = (),
    extra_conftest: str = "",
) -> pytest.RunResult:
    """Run `source` inside `pytester` with a floor-only conftest in-process (#4890). The real
    home of the inner run, the HOME that its floor replaces, is `pytester.path / "real-home"`.
    pytester sets HOME to `pytester.path`, where the inner run writes its cache, so another
    path under `pytester.path` lies outside both the inner run and its real home.
    `extra_conftest` appends a hook or a fixture to that conftest."""
    real_home = pytester.path / "real-home"
    real_home.mkdir(exist_ok=True)
    monkeypatch.setenv("HOME", str(real_home))
    pytester.makeconftest(_FLOOR_CONFTEST + extra_conftest)
    pytester.makepyfile(test_inner=source)
    return pytester.runpytest(
        "--confcutdir",
        str(pytester.path),
        "-p",
        "no:randomly",
        "-p",
        "no:logfire",
        "-p",
        "no:pytest_logfire",
        "-o",
        f"pythonpath={REPO_ROOT}",
        "-o",
        "asyncio_default_fixture_loop_scope=function",
        *extra_args,
    )


def test_uncaught_and_caught_process_reaches_fail_with_edge_name(
    pytester: pytest.Pytester, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A test that starts a non-exempt process without a fake fails naming the process edge,
    both when the error propagates and when the code under test catches `Exception`."""
    result = _run_with_floor(
        pytester,
        monkeypatch,
        """
        import subprocess

        def test_uncaught():
            subprocess.run(["gh", "api", "user"])

        def test_caught():
            try:
                subprocess.run(["gh", "api", "user"])
            except Exception:
                pass
        """,
    )
    result.assert_outcomes(failed=2, errors=2)
    output = result.stdout.str()
    assert "process edge reached without a fake: gh api user" in output


def test_live_marker_allows_installed_binary_and_conftest_has_no_host_skip(
    pytester: pytest.Pytester, monkeypatch: pytest.MonkeyPatch
) -> None:
    """`@pytest.mark.live` allows an installed tool and `tests/conftest.py` keeps only the `bwrap`
    capability skip in `pytest_collection_modifyitems` (#1310, #8639)."""
    result = _run_with_floor(
        pytester,
        monkeypatch,
        """
        import subprocess
        import pytest

        @pytest.mark.live("echo")
        def test_present_live_tool():
            completed = subprocess.run(["echo", "ready"], capture_output=True, text=True, check=True)
            assert completed.stdout.strip() == "ready"
        """,
    )
    result.assert_outcomes(passed=1)

    conftest_source = (REPO_ROOT / "tests" / "conftest.py").read_text(encoding="utf-8")
    assert "_missing_live_binary" not in conftest_source
    tree = ast.parse(conftest_source)
    hook = next(
        node
        for node in tree.body
        if isinstance(node, ast.FunctionDef) and node.name == "pytest_collection_modifyitems"
    )
    skip_calls = [
        ast.unparse(node)
        for node in ast.walk(hook)
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and node.func.attr == "skip"
    ]
    assert len(skip_calls) == 1
    assert "bubblewrap is not installed" in skip_calls[0]


def test_the_floor_refuses_bubblewrap_in_a_test_without_the_bwrap_mark(
    pytester: pytest.Pytester, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A review runs its tools in the sandbox by default (#2096). There a real tool starts as the
    program that bubblewrap confines, and a refusal of the tool by its name does not see it. So
    bubblewrap starts only in a test with the `bwrap` mark. The floor refuses the start before
    the program runs, so the case is the same on a host with bubblewrap and on one without it.
    The `bwrap` tests themselves show that the mark lets bubblewrap start."""
    result = _run_with_floor(
        pytester,
        monkeypatch,
        """
        import subprocess

        def test_unmarked():
            subprocess.run(["bwrap", "--version"])
        """,
    )
    assert "process edge reached without a fake: bwrap --version" in result.stdout.str()
    assert result.parseoutcomes().get("passed", 0) == 0


def test_the_floor_refuses_openspec_without_openspec_contract_or_live_mark(
    pytester: pytest.Pytester, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The process guard allows `openspec` only under `openspec_contract` or `live("openspec")` (#5250)."""
    result = _run_with_floor(
        pytester,
        monkeypatch,
        """
        import subprocess
        import pytest

        def test_unmarked():
            subprocess.run(["openspec", "--version"])
        """,
    )
    assert "process edge reached without a fake: openspec --version" in result.stdout.str()
    assert result.parseoutcomes().get("passed", 0) == 0


def test_the_floor_refuses_kubectl_and_its_offline_renderers(
    pytester: pytest.Pytester, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A test starts no kubectl, `kubectl kustomize` and `kubectl patch --local` included (ADR
    0056). A test that started the real renderer passed where kubectl was installed and failed in
    the runner image of that time, which held no kubectl (#5132). The floor refuses the start
    before the program runs, so the case is the same on a host with kubectl and on one without
    it."""
    result = _run_with_floor(
        pytester,
        monkeypatch,
        """
        import subprocess

        def test_kustomize(tmp_path):
            subprocess.run(["kubectl", "kustomize", str(tmp_path)])

        def test_patch_local(tmp_path):
            subprocess.run(["kubectl", "patch", "--local", "-f", str(tmp_path), "-p", "{}"])
        """,
    )
    output = result.stdout.str()
    assert (
        "process edge reached without a fake: kubectl kustomize" in output,
        "process edge reached without a fake: kubectl patch --local" in output,
        result.parseoutcomes().get("passed", 0),
    ) == (True, True, 0)


def test_uncaught_and_caught_network_reaches_fail_with_edge_name(
    pytester: pytest.Pytester, monkeypatch: pytest.MonkeyPatch
) -> None:
    """External connects, unowned loopback ports, unowned AF_UNIX sockets, and external DNS
    lookups fail naming the network edge even when caught by `except Exception:`."""
    result = _run_with_floor(
        pytester,
        monkeypatch,
        """
        import socket

        def test_external_connect_caught():
            sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            try:
                sock.connect(("93.184.215.14", 443))
            except Exception:
                pass
            finally:
                sock.close()

        def test_unowned_loopback_caught():
            sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            try:
                sock.connect(("127.0.0.1", 6379))
            except Exception:
                pass
            finally:
                sock.close()

        def test_unowned_unix_socket_caught(tmp_path):
            sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            try:
                sock.connect(str(tmp_path / "unowned.sock"))
            except Exception:
                pass
            finally:
                sock.close()

        def test_external_dns_caught():
            try:
                socket.getaddrinfo("example.com", 443)
            except Exception:
                pass
        """,
    )
    result.assert_outcomes(passed=4, errors=4)
    output = result.stdout.str()
    assert "network edge reached without a fake" in output
    assert "93.184.215.14:443" in output
    assert "127.0.0.1:6379" in output
    assert "unowned.sock" in output
    assert "dns:example.com" in output


def test_a_record_test_reaches_a_loopback_port_that_no_socket_of_the_run_binds(
    pytester: pytest.Pytester, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A recorder of a live fixture reads a server of another process on a loopback port (#9468).
    A test with the `record` mark reaches the port, so the operating system gives its refusal and
    the floor records no reach. A test without the mark is refused by the floor, and a host that
    is not loopback stays refused for both."""
    result = _run_with_floor(
        pytester,
        monkeypatch,
        """
        import socket
        import pytest

        def _free_port():
            with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
                probe.bind(("127.0.0.1", 0))
                return probe.getsockname()[1]

        def _connect(address):
            with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
                sock.connect(address)

        @pytest.mark.record
        def test_record_reaches_loopback():
            with pytest.raises(ConnectionRefusedError):
                _connect(("127.0.0.1", _free_port()))

        @pytest.mark.record
        def test_record_external_caught():
            with pytest.raises(RuntimeError):
                _connect(("93.184.215.14", 443))

        def test_unmarked_loopback_caught():
            with pytest.raises(ConnectionRefusedError):
                _connect(("127.0.0.1", _free_port()))
        """,
        extra_args=("-m", "record or not record"),
    )
    result.assert_outcomes(passed=3, errors=2)
    errors = [line for line in result.stdout.lines if line.startswith("ERROR ")]
    assert sorted(line.split("::")[1].split(" ")[0] for line in errors) == [
        "test_record_external_caught",
        "test_unmarked_loopback_caught",
    ]


def test_unreachable_marker_refuses_endpoint_without_failing_teardown(
    pytester: pytest.Pytester, monkeypatch: pytest.MonkeyPatch
) -> None:
    """`@pytest.mark.unreachable` refuses the named endpoint or hostname without failing the test."""
    result = _run_with_floor(
        pytester,
        monkeypatch,
        """
        import socket
        import pytest

        @pytest.mark.unreachable("127.0.0.1:6379", "example.com")
        def test_unreachable_targets_refused_cleanly():
            with pytest.raises(ConnectionRefusedError):
                sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
                try:
                    sock.connect(("127.0.0.1", 6379))
                finally:
                    sock.close()
            with pytest.raises(socket.gaierror):
                socket.getaddrinfo("example.com", 443)
        """,
    )
    result.assert_outcomes(passed=1)


def test_in_process_tcp_and_unix_servers_pass(tmp_path: Path) -> None:
    """A connect to a loopback port or AF_UNIX socket that the test itself listens on passes."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as server:
        server.bind(("127.0.0.1", 0))
        server.listen(1)
        port = server.getsockname()[1]
        with socket.create_connection(("127.0.0.1", port), timeout=1.0) as client:
            accepted, _ = server.accept()
            with accepted:
                client.sendall(b"ping")
                assert accepted.recv(4) == b"ping"

    unix_path = str(tmp_path / "s.sock")
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as unix_server:
        unix_server.bind(unix_path)
        unix_server.listen(1)
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as unix_client:
            unix_client.connect(unix_path)
            accepted, _ = unix_server.accept()
            with accepted:
                unix_client.sendall(b"pong")
                assert accepted.recv(4) == b"pong"


def test_caught_udp_sends_and_name_lookups_fail_with_edge_name(
    pytester: pytest.Pytester, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A UDP send to a host that is not loopback, and each name lookup of `socket` for an external
    name or address, fail naming the network edge even when caught by `except Exception:` (#4711)."""
    result = _run_with_floor(
        pytester,
        monkeypatch,
        """
        import socket

        def test_udp_sendto_caught():
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
                try:
                    sock.sendto(b"x", ("192.0.2.1", 53))
                except Exception:
                    pass

        def test_udp_sendmsg_caught():
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
                try:
                    sock.sendmsg([b"x"], [], 0, ("192.0.2.2", 53))
                except Exception:
                    pass

        def test_gethostbyname_caught():
            try:
                socket.gethostbyname("example.com")
            except Exception:
                pass

        def test_gethostbyname_ex_caught():
            try:
                socket.gethostbyname_ex("example.net")
            except Exception:
                pass

        def test_gethostbyaddr_caught():
            try:
                socket.gethostbyaddr("192.0.2.3")
            except Exception:
                pass

        def test_getnameinfo_caught():
            try:
                socket.getnameinfo(("192.0.2.4", 443), 0)
            except Exception:
                pass
        """,
    )
    result.assert_outcomes(passed=6, errors=6)
    output = result.stdout.str()
    assert "network edge reached without a fake" in output
    for edge in (
        "192.0.2.1:53",
        "192.0.2.2:53",
        "dns:example.com",
        "dns:example.net",
        "dns:192.0.2.3",
        "dns:192.0.2.4",
    ):
        assert edge in output


def test_loopback_udp_and_numeric_lookups_pass() -> None:
    """A UDP send to a loopback socket of the test, and a lookup that needs no DNS query, pass."""
    with (
        socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as server,
        socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as client,
    ):
        server.bind(("127.0.0.1", 0))
        server.settimeout(5.0)
        address = server.getsockname()
        client.sendto(b"ping", address)
        assert server.recv(4) == b"ping"
        client.sendmsg([b"pong"], [], 0, address)
        assert server.recv(4) == b"pong"
    assert socket.gethostbyname("192.0.2.5") == "192.0.2.5"
    numeric = socket.NI_NUMERICHOST | socket.NI_NUMERICSERV
    assert socket.getnameinfo(("192.0.2.6", 443), numeric) == ("192.0.2.6", "443")


def test_git_refuses_a_network_remote_at_once() -> None:
    """The git config of the isolated HOME allows only the local transport, so a real git child
    refuses an https or ssh remote before it makes a lookup or asks for a credential (#4711)."""
    for transport, remote in (
        ("https", "https://example.com/example/repo.git"),
        ("ssh", "ssh://git@example.com/example/repo.git"),
    ):
        completed = subprocess.run(
            ["git", "ls-remote", remote],
            capture_output=True,
            text=True,
            timeout=30,
            check=False,
        )
        assert completed.returncode != 0
        assert f"transport '{transport}' not allowed" in completed.stderr


def test_uncaught_and_caught_keyring_reaches_fail_and_fake_restores_deny(
    pytester: pytest.Pytester, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A keyring or D-Bus reach through the keyring seam without a fake fails naming the keyring
    edge even when caught, `keyring_store` in one test leaves the deny edge for the next, and
    code that calls the `keyring` library itself meets the deny backend."""
    result = _run_with_floor(
        pytester,
        monkeypatch,
        """
        import keyring
        from devops_cli.config import os_keyring

        def test_with_fake_keyring(keyring_store):
            os_keyring.keyring_write("token", "secret-val")
            assert os_keyring.keyring_read("token") == "secret-val"

        def test_after_fake_keyring_is_denied_again():
            os_keyring.keyring_read("token")

        def test_caught_bus_reach_fails_teardown():
            try:
                os_keyring.session_bus_running(__import__("pathlib").Path("bus"))
            except Exception:
                pass

        def test_caught_library_reach_fails_teardown():
            try:
                keyring.set_password("devops-cli", "token", "secret-val")
            except Exception:
                pass
        """,
    )
    result.assert_outcomes(passed=3, failed=1, errors=3)
    output = result.stdout.str()
    assert (
        "keyring edge reached without a fake: devops-cli/token" in output,
        "keyring edge reached without a fake: session-bus/bus" in output,
    ) == (True, True)


def test_a_model_call_without_a_fake_fails_at_teardown_and_with_one_passes(
    pytester: pytest.Pytester, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A test that reaches the model edge through `get_llm_client` without `model_fake` errors at
    teardown naming the network edge, and the same call on `model_fake` passes and is recorded.
    The floor fails the test at teardown, so the call itself cannot be asserted in one test."""
    result = _run_with_floor(
        pytester,
        monkeypatch,
        """
        from devops_cli.ai.client import get_llm_client

        def test_model_call_without_a_fake(clock):
            try:
                get_llm_client().chat("be brief", "x")
            except Exception:
                pass

        def test_model_call_on_the_fake(model_fake):
            model_fake.answer("fake reply")
            assert get_llm_client().chat("be brief", "x").content == "fake reply"
            assert model_fake.call_count == 1
        """,
    )
    result.assert_outcomes(passed=2, errors=1)
    output = result.stdout.str()
    assert "network edge reached without a fake" in output
    assert "ERROR test_inner.py::test_model_call_without_a_fake" in output


def test_keyring_store_installs_an_isolated_fake(keyring_store: FakeKeyring) -> None:
    """`keyring_store` installs an empty in-memory `FakeKeyring` through the keyring seam."""
    os_keyring.keyring_write("user", "value")

    assert (os_keyring.keyring_read("user"), keyring_store.values) == ("value", {"user": "value"})


def test_telemetry_is_off_by_default_and_opts_in_through_config(
    config: Callable[..., Path],
) -> None:
    """The floor turns telemetry export off by default; a test opts in through `config`."""
    assert load_settings().telemetry.enabled is False
    assert get_tracer().enabled is False

    config(telemetry={"enabled": True, "service_name": "floor-test"})
    assert load_settings().telemetry.enabled is True
    assert get_tracer().enabled is True


def test_config_writes_overrides_and_isolates_tests(
    pytester: pytest.Pytester, monkeypatch: pytest.MonkeyPatch
) -> None:
    """`config` writes overrides into the per-test `config.yaml` and resets the settings cache,
    and two tests do not see each other's overrides."""
    result = _run_with_floor(
        pytester,
        monkeypatch,
        """
        from devops_cli.config.settings import load_settings

        def test_first_override(config):
            config(github={"default_org": "first-org"})
            assert load_settings().github.default_org == "first-org"

        def test_second_does_not_see_first_override(config):
            assert load_settings().github.default_org != "first-org"
            config({"github": {"default_org": "second-org"}})
            assert load_settings().github.default_org == "second-org"
        """,
    )
    result.assert_outcomes(passed=2)


def test_the_runner_variable_of_the_outer_environment_reaches_no_test(
    pytester: pytest.Pytester, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The pod of a runner Job sets `DEVOPS_CLI_ROADMAP_IMPLEMENT_IN_RUNNER` before pytest starts,
    and a variable wins over the config file (#3990). The floor removes the variable for each
    test, so a test gets `roadmap.implement.in_runner` from its config alone."""
    monkeypatch.setenv("DEVOPS_CLI_ROADMAP_IMPLEMENT_IN_RUNNER", "true")
    result = _run_with_floor(
        pytester,
        monkeypatch,
        """
        import os

        from devops_cli.config.settings import load_settings

        def test_the_default_is_outside_a_runner():
            assert (
                os.environ.get("DEVOPS_CLI_ROADMAP_IMPLEMENT_IN_RUNNER"),
                load_settings().roadmap.implement.in_runner,
            ) == (None, False)

        def test_the_config_puts_the_test_in_a_runner(config):
            config(roadmap={"implement": {"in_runner": True}})
            assert load_settings().roadmap.implement.in_runner is True
        """,
    )
    result.assert_outcomes(passed=2)


def test_process_wide_state_resets_between_tests(
    pytester: pytest.Pytester, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Process-wide state mutated in one test is reset by the floor before the next test runs."""
    result = _run_with_floor(
        pytester,
        monkeypatch,
        """
        from devops_cli.dry_run.state import is_dry_run, set_dry_run

        def test_mutate_state():
            set_dry_run(True)
            assert is_dry_run() is True

        def test_state_was_reset():
            assert is_dry_run() is False
        """,
    )
    result.assert_outcomes(passed=2)


@pytest.mark.real_sleep
def test_a_thread_that_emits_after_its_test_exports_to_the_floor_refusing_port(
    pytester: pytest.Pytester, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A daemon thread that records a metric after its test ends builds a tracer from the real
    settings: the isolation of the test is gone, and the settings turn export on. The floor names
    its refusing port for telemetry in the process environment, so that export reaches no
    collector, and the test that runs next passes. A worker that waits for its next test gives a
    wide gap between the two, which the inner hook holds open here (#8325).

    The test removes the config and the endpoint of its own isolation, so the gap of the inner
    run reads the real settings, as the runner of a test does."""
    monkeypatch.delenv("DEVOPS_CLI_CONFIG", raising=False)
    monkeypatch.delenv("DEVOPS_CLI_TELEMETRY_ENDPOINT", raising=False)
    result = _run_with_floor(
        pytester,
        monkeypatch,
        """
        import threading
        import time

        from devops_cli.telemetry.instruments import COMMAND_TOTAL, emit

        def test_a_leaves_a_thread_that_records_a_metric_after_the_test():
            def record_later():
                time.sleep(0.1)
                emit(COMMAND_TOTAL, 1.0, {"command": "probe", "status": "ok"})

            threading.Thread(target=record_later, name="probe-late-record", daemon=True).start()

        def test_the_metric_after_the_test_reaches_no_collector():
            pass
        """,
        extra_conftest="""
import time


def pytest_runtest_logfinish(nodeid, location):
    time.sleep(0.3)
""",
    )
    result.assert_outcomes(passed=2)


def test_cli_fixture_runs_app_in_process_with_stdin(cli: Callable[..., Any]) -> None:
    """`cli` invokes `devops <args>` in-process with the floor's terminal settings and `input=`."""
    version_result = cli("--version")
    assert version_result.exit_code == 0
    assert "devops" in version_result.stdout.lower()

    help_result = cli(["--help"], input="ignored\n")
    assert help_result.exit_code == 0
    assert "Usage:" in help_result.stdout


def _tree(root: Path) -> dict[str, str | None]:
    """Each path under `root`, relative, with a file's text, or None for a directory."""
    return {
        path.relative_to(root).as_posix(): path.read_text(encoding="utf-8")
        if path.is_file()
        else None
        for path in sorted(root.rglob("*"))
    }


def test_a_config_write_outside_the_run_fails_at_the_write_naming_the_test(
    pytester: pytest.Pytester, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A test that opens a config file for writing, renames a file onto one or removes one
    outside its run's temporary directory fails at that operation, naming itself, also when it
    catches the failure, and so does a `save_settings` of a changed key without isolation. The
    file stays as it was.
    A config file under `tmp_path` and another file outside stay writable (#1921).

    The files outside the inner run lie in this test's own temporary directory, so a guard that
    lets a write through changes nothing a person keeps."""
    outside = pytester.path / "outside"
    (outside / "kept").mkdir(parents=True)
    (outside / "kept" / "config.yaml").write_text("ssh:\n  key_prefix: kept\n", encoding="utf-8")
    (outside / "checkout" / ".git").mkdir(parents=True)
    checkout_config = "ssh:\n  key_prefix: devops_cli\n"
    (outside / "checkout" / "config.yaml").write_text(checkout_config, encoding="utf-8")
    before = _tree(outside)
    result = _run_with_floor(
        pytester,
        monkeypatch,
        f"""
        import os
        from pathlib import Path

        from devops_cli.config.settings import load_settings, save_settings

        OUTSIDE = Path({str(outside)!r})

        def test_opens_for_writing():
            (OUTSIDE / "config.yaml").write_text("ssh: null\\n", encoding="utf-8")

        def test_renames_onto(tmp_path):
            staged = tmp_path / "staged.yaml"
            staged.write_text("ssh: null\\n", encoding="utf-8")
            os.replace(staged, OUTSIDE / ".devops.yaml")

        def test_removes():
            os.remove(OUTSIDE / "kept" / "config.yaml")

        def test_catches_the_failure():
            try:
                (OUTSIDE / "kept" / "config.yaml").write_text("ssh: null\\n", encoding="utf-8")
            except Exception:
                pass

        def test_saves_settings_without_isolation(monkeypatch):
            monkeypatch.delenv("DEVOPS_CLI_CONFIG")
            monkeypatch.chdir(OUTSIDE / "checkout")
            settings = load_settings()
            settings.ssh.key_prefix = "changed"
            save_settings(settings)

        def test_writes_a_config_file_under_tmp_path(tmp_path):
            (tmp_path / "config.yaml").write_text("ssh: null\\n", encoding="utf-8")

        def test_writes_another_file_outside():
            (OUTSIDE / "notes.txt").write_text("notes\\n", encoding="utf-8")
        """,
    )
    result.assert_outcomes(passed=2, failed=5, errors=5)
    output = result.stdout.str()
    refused = [line for line in output.splitlines() if "config write outside the run's" in line]
    failing = {
        "test_opens_for_writing",
        "test_renames_onto",
        "test_removes",
        "test_catches_the_failure",
        "test_saves_settings_without_isolation",
    }
    named = {test for test in failing for line in refused if f"::{test} (call)" in line}
    assert named == failing
    assert _tree(outside) == {**before, "notes.txt": "notes\n"}


def test_a_spend_ledger_write_outside_the_run_fails_at_the_write_naming_the_test(
    pytester: pytest.Pytester, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A test that opens a spend ledger for writing outside its run's temporary directory
    fails at that operation, naming itself, also when it catches the failure, and so does
    a SpendLedger instantiation pointing outside. A spend ledger under tmp_path stays
    writable (#2192)."""
    outside = pytester.path / "outside"
    outside.mkdir(parents=True)
    result = _run_with_floor(
        pytester,
        monkeypatch,
        f"""
        import os
        import sqlite3
        from pathlib import Path

        from devops_cli.ai.spend.ledger import SpendLedger

        OUTSIDE = Path({str(outside)!r})

        def test_opens_spend_ledger_for_writing():
            SpendLedger(OUTSIDE / "spend.db")

        def test_direct_sqlite3_connect_outside():
            sqlite3.connect(str(OUTSIDE / "spend.db"))

        def test_direct_file_write_outside():
            (OUTSIDE / "spend.db").write_text("corrupted\\n", encoding="utf-8")

        def test_catches_the_failure():
            try:
                SpendLedger(OUTSIDE / "spend.db")
            except Exception:
                pass

        def test_writes_spend_ledger_under_tmp_path(tmp_path):
            SpendLedger(tmp_path / "spend.db")

        def test_writes_another_db_outside():
            conn = sqlite3.connect(str(OUTSIDE / "other.db"))
            conn.close()
        """,
    )
    result.assert_outcomes(passed=2, failed=4, errors=4)
    output = result.stdout.str()
    refused = [
        line for line in output.splitlines() if "spend ledger write outside the run's" in line
    ]
    failing = {
        "test_opens_spend_ledger_for_writing",
        "test_direct_sqlite3_connect_outside",
        "test_direct_file_write_outside",
        "test_catches_the_failure",
    }
    named = {test for test in failing for line in refused if f"::{test} (call)" in line}
    assert named == failing


def test_a_write_under_the_real_home_fails_at_the_write_naming_the_test(
    pytester: pytest.Pytester, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A test that opens a file for writing, opens a descriptor for writing, renames a file onto
    one or removes one under the real home, the HOME that the floor replaces, fails at that
    operation, naming itself, also when it catches the failure. The files stay as they were. A
    read under the real home, and a write under `tmp_path`, under the isolated HOME and outside
    the real home pass (#4739).

    The real home of the inner run lies in this test's own temporary directory, so a guard that
    lets a write through changes nothing a person keeps."""
    real_home = pytester.path / "real-home"
    (real_home / "tools").mkdir(parents=True)
    (real_home / "tools" / "gitleaks").write_text("real\n", encoding="utf-8")
    outside = pytester.path / "outside"
    outside.mkdir()
    before = _tree(real_home)
    result = _run_with_floor(
        pytester,
        monkeypatch,
        f"""
        import os
        from pathlib import Path

        REAL_HOME = Path({str(real_home)!r})
        OUTSIDE = Path({str(outside)!r})

        def test_opens_for_writing():
            (REAL_HOME / "notes.txt").write_text("notes\\n", encoding="utf-8")

        def test_opens_a_descriptor_for_writing():
            os.close(os.open(REAL_HOME / "tools" / "gitleaks", os.O_WRONLY | os.O_TRUNC))

        def test_renames_onto(tmp_path):
            staged = tmp_path / "gitleaks"
            staged.write_text("#!/bin/sh\\necho mytool\\n", encoding="utf-8")
            os.replace(staged, REAL_HOME / "tools" / "gitleaks")

        def test_removes():
            os.remove(REAL_HOME / "tools" / "gitleaks")

        def test_catches_the_failure():
            try:
                (REAL_HOME / "tools" / "gitleaks").write_text("stub\\n", encoding="utf-8")
            except Exception:
                pass

        def test_reads_under_the_real_home():
            assert (REAL_HOME / "tools" / "gitleaks").read_text(encoding="utf-8") == "real\\n"

        def test_writes_under_tmp_path(tmp_path):
            (tmp_path / "notes.txt").write_text("notes\\n", encoding="utf-8")

        def test_writes_under_the_isolated_home():
            (Path.home() / "notes.txt").write_text("notes\\n", encoding="utf-8")

        def test_writes_outside_the_real_home():
            (OUTSIDE / "notes.txt").write_text("notes\\n", encoding="utf-8")
        """,
    )
    result.assert_outcomes(passed=4, failed=5, errors=5)
    output = result.stdout.str()
    refused = [line for line in output.splitlines() if "write under the real home" in line]
    failing = {
        "test_opens_for_writing",
        "test_opens_a_descriptor_for_writing",
        "test_renames_onto",
        "test_removes",
        "test_catches_the_failure",
    }
    named = {test for test in failing for line in refused if f"::{test} (call)" in line}
    assert named == failing
    assert _tree(real_home) == before


def test_the_home_write_guard_calls_no_function_that_a_test_replaces(
    pytester: pytest.Pytester, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A test that replaces `os.lstat` with a function that removes a file, as the worktree
    reclaim tests do, passes. The guard checks the removal and calls no replaced function, so the
    function runs once and the removal does not start the guard again (#4739)."""
    result = _run_with_floor(
        pytester,
        monkeypatch,
        """
        import os

        def test_replaces_lstat_with_a_function_that_removes_a_file(tmp_path, monkeypatch):
            doomed = tmp_path / "doomed.txt"
            doomed.write_text("doomed\\n", encoding="utf-8")
            real_lstat = os.lstat
            calls = []

            def removing_lstat(path, *args, **kwargs):
                calls.append(os.fspath(path))
                if os.fspath(path) == os.fspath(doomed) and doomed.exists():
                    doomed.unlink()
                return real_lstat(path, *args, **kwargs)

            monkeypatch.setattr(os, "lstat", removing_lstat)
            try:
                os.lstat(doomed)
            except FileNotFoundError:
                pass
            assert calls == [os.fspath(doomed)]
            assert not doomed.exists()
        """,
    )
    result.assert_outcomes(passed=1)


def test_a_support_helper_writes_nothing_outside_the_run(
    pytester: pytest.Pytester, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A support helper refuses a path outside the run's temporary directory before its first
    write: `hold_to_the_run`, which a helper calls before it writes, fails on a path outside the
    run (#4739).

    The path lies in this test's own temporary directory, so a helper that writes changes nothing
    a person keeps."""
    outside = pytester.path / "outside"
    outside.mkdir()
    result = _run_with_floor(
        pytester,
        monkeypatch,
        f"""
        from pathlib import Path

        import pytest

        from tests.support.home_write_guard import hold_to_the_run

        def test_holds_a_path_outside_the_run():
            with pytest.raises(pytest.fail.Exception, match="outside the run's temporary"):
                hold_to_the_run(Path({str(outside)!r}) / "tool")
        """,
    )
    result.assert_outcomes(passed=1)
    assert _tree(outside) == {}


_HOLD_A_PATH_FROM_PLAIN_PYTHON = (
    "import sys\n"
    "from pathlib import Path\n"
    "sys.path.insert(0, sys.argv[1])\n"
    "from tests.support.home_write_guard import hold_to_the_run\n"
    "hold_to_the_run(Path(sys.argv[2]))\n"
)


@pytest.mark.live("python")
def test_a_support_helper_called_outside_pytest_writes_nothing(tmp_path: Path) -> None:
    """`hold_to_the_run`, called from plain Python with no pytest run, as an agent once called a
    support helper, stops before the first write of the helper and says why (#4739).

    The HOME of the child process lies in this test's own temporary directory, so a helper that
    writes changes nothing a person keeps. The child keeps `PYTHONPATH`: the Service image test
    job finds pytest and the test dependencies only there (#4891). `-P` keeps the working
    directory off the import path, and `-s` drops the user site directory."""
    home = tmp_path / "home"
    home.mkdir()
    env = {name: value for name, value in os.environ.items() if name != "DEVOPS_CLI_USER_DATA_ROOT"}
    env["HOME"] = str(home)
    child = subprocess.run(
        [
            sys.executable,
            "-P",
            "-s",
            "-c",
            _HOLD_A_PATH_FROM_PLAIN_PYTHON,
            str(REPO_ROOT),
            str(tmp_path / "links"),
        ],
        cwd=tmp_path,
        env=env,
        capture_output=True,
        text=True,
        check=False,
        timeout=120,
    )
    assert child.returncode != 0
    assert "no pytest run is active" in child.stderr
    assert sorted(home.rglob("*")) == []


def test_test_modules_repeat_no_floor_resets() -> None:
    """None of the 15 autouse fixtures repeating floor resets remain in test modules (#2173)."""
    target_fixtures = {
        ("tests/k8s/test_k8s_service_proxy.py", "clear_configuration_cache"),
        ("tests/security/test_secret_resolution.py", "_reset_resolver_singleton"),
        ("tests/telemetry/test_telemetry_logfire.py", "_clean_logfire_state"),
        ("tests/ai/rag/test_knowledge_base_sync.py", "clean_kb_sync_state"),
        ("tests/core/test_gitignore_evaluation.py", "clear_indexes"),
        ("tests/ai/client/test_ai_request_priority.py", "_clean_state"),
        ("tests/k8s/test_k8s_service.py", "reset_k8s_service"),
        ("tests/ai/client/test_ollama_dynamic_leasing.py", "_reset_slots"),
        ("tests/ai/mcp/test_mcp_domain_hydration.py", "reset_domain_gate"),
        ("tests/k8s/test_k8s_context_resolution.py", "clear_context_cache"),
        ("tests/commands/test_config_field_validation.py", "_reset_cache"),
        ("tests/ai/rag/test_investigation_context.py", "_reset_investigation_cache"),
        ("tests/commands/test_ci_dry_run.py", "reset_dry_run_state"),
        ("tests/dry_run/test_dry_run_command_decorator.py", "reset_dry_run_state"),
        ("tests/commands/test_review_rules_pack.py", "_reset_dry_run"),
    }

    found: list[str] = []
    for rel_path, fixture_name in target_fixtures:
        full_path = REPO_ROOT / rel_path
        if not full_path.exists():
            continue
        try:
            tree = ast.parse(full_path.read_text(encoding="utf-8"), filename=str(full_path))
        except Exception:  # noqa: BLE001, S112
            continue
        for node in ast.walk(tree):
            if isinstance(node, ast.FunctionDef) and node.name == fixture_name:
                found.append(f"{rel_path}:{fixture_name}")

    assert not found, f"Autouse floor reset fixtures still present: {found}"


def test_dead_test_helper_files_are_deleted() -> None:
    """The five test files that test test helpers or conftest rather than src/ are deleted (#2173)."""
    dead_files = [
        "tests/ai/client/test_model_fixture.py",
        "tests/core/test_support_waits.py",
        "tests/core/test_support_hung_children.py",
        "tests/config/test_per_test_timeout.py",
        "tests/core/test_openblas_worker_threads.py",
    ]
    existing = [f for f in dead_files if (REPO_ROOT / f).exists()]
    assert not existing, f"Dead test helper files still exist: {existing}"


def test_host_path_access_to_proc_or_tiktoken_fails_with_edge_name(
    pytester: pytest.Pytester, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A test attempting to open /proc or /usr/local/share/tiktoken fails naming the edge (#2165)."""
    result = _run_with_floor(
        pytester,
        monkeypatch,
        """
        def test_proc_access():
            with open("/proc/mounts", "r") as f:
                f.read()

        def test_tiktoken_share_access():
            with open("/usr/local/share/tiktoken/test.bpe", "r") as f:
                f.read()
        """,
    )
    result.assert_outcomes(failed=2, errors=2)
    output = result.stdout.str()
    guard = CONST_FAIL_TO_PASS_HOST_PATH_GUARD_MESSAGE
    assert f"{guard}: /proc/mounts" in output
    assert f"{guard}: /usr/local/share/tiktoken/test.bpe" in output


def test_tokenizer_cache_points_to_the_recorded_directory(
    pytester: pytest.Pytester, monkeypatch: pytest.MonkeyPatch
) -> None:
    """TIKTOKEN_CACHE_DIR and DATA_GYM_CACHE_DIR point to the recorded encoding, so every host
    gives the same exact count (#2165, #3265)."""
    result = _run_with_floor(
        pytester,
        monkeypatch,
        """
        import os
        from pathlib import Path
        from devops_cli.ai.context_budget import count_tokens

        def test_cache_is_recorded():
            tiktoken_dir = Path(os.environ["TIKTOKEN_CACHE_DIR"])
            data_gym_dir = Path(os.environ["DATA_GYM_CACHE_DIR"])
            assert tiktoken_dir.is_dir()
            assert list(tiktoken_dir.iterdir())
            assert data_gym_dir == tiktoken_dir
            assert count_tokens("hello world") == 2
        """,
    )
    result.assert_outcomes(passed=1)


def test_scanner_fake_path_contains_only_stand_ins_and_interpreter(
    pytester: pytest.Pytester, monkeypatch: pytest.MonkeyPatch
) -> None:
    """scanner_fake sets PATH with only fake.bin_dir and the Python interpreter directory (#2165)."""
    result = _run_with_floor(
        pytester,
        monkeypatch,
        """
        import os
        import sys
        from pathlib import Path

        def test_path(scanner_fake):
            paths = os.environ["PATH"].split(os.pathsep)
            assert len(paths) == 2
            assert paths[0] == str(scanner_fake.bin_dir)
            assert paths[1] == str(Path(sys.executable).parent)
        """,
    )
    result.assert_outcomes(passed=1)


def test_no_host_decided_skips_in_test_suite() -> None:
    """No test in the test suite skips based on host filesystem, permissions, or symlinks (#2165)."""
    import re

    host_skip_patterns = [
        re.compile(r"pytest\.skip\([^)]*symlink", re.IGNORECASE),
        re.compile(r"pytest\.skip\([^)]*filesystem rejects", re.IGNORECASE),
        re.compile(r"pytest\.skip\([^)]*this user reads a file", re.IGNORECASE),
    ]
    violations: list[str] = []
    tests_root = REPO_ROOT / "tests"
    for py_file in tests_root.rglob("*.py"):
        if py_file.name == "test_hermetic_floor.py":
            continue
        text = py_file.read_text(encoding="utf-8")
        for pattern in host_skip_patterns:
            if pattern.search(text):
                violations.append(f"{py_file.relative_to(REPO_ROOT)}: matches {pattern.pattern}")
    assert not violations, f"Host-decided skips found: {violations}"


def test_the_floor_drops_the_shell_config_variable() -> None:
    """A devcontainer shell exports `DEVOPS_CLI_CONFIG`, and the floor drops it before a test
    reads settings (#5268)."""
    text = REPO_ROOT / "tests/conftest.py"

    assert 'os.environ.pop("DEVOPS_CLI_CONFIG", None)' in text.read_text(encoding="utf-8")


def test_a_default_run_deselects_only_tests_marked_k8s(
    pytester: pytest.Pytester, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A default run deselects only tests that carry the k8s mark (#4007, #5910). Offline tests
    in a k8s directory carry no mark, so the default run does not deselect them."""
    real_home = pytester.path / "real-home"
    real_home.mkdir(exist_ok=True)
    monkeypatch.setenv("HOME", str(real_home))
    k8s_dir = pytester.path / "tests" / "k8s"
    k8s_dir.mkdir(parents=True, exist_ok=True)
    (k8s_dir / "test_k8s_offline.py").write_text(
        """
import pytest

def test_unmarked():
    pass

@pytest.mark.k8s
def test_marked():
    pass
""",
        encoding="utf-8",
    )
    pytester.makeconftest(_FLOOR_CONFTEST)
    result = pytester.runpytest(
        "--confcutdir",
        str(pytester.path),
        "-p",
        "no:randomly",
        "-p",
        "no:logfire",
        "-p",
        "no:pytest_logfire",
        "-o",
        f"pythonpath={REPO_ROOT}",
        "-o",
        "asyncio_default_fixture_loop_scope=function",
        "tests/k8s/test_k8s_offline.py",
    )
    result.assert_outcomes(passed=1, deselected=1)


@pytest.mark.real_sleep
def test_the_floor_refuses_real_sleeps_exceeding_budget(
    pytester: pytest.Pytester, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A test that sleeps for real past the 0.25 s budget fails unless marked real_sleep (#4669).
    A poll of `wait_until` past the budget passes, because it waits for another thread (#6696)."""
    result = _run_with_floor(
        pytester,
        monkeypatch,
        """
        import time
        import pytest

        from tests.support import waits

        def test_unmarked_sleep_fails():
            time.sleep(0.3)

        @pytest.mark.real_sleep
        def test_marked_sleep_passes():
            time.sleep(0.3)

        def test_budgeted_sleep_passes():
            time.sleep(0.01)

        def test_wait_until_poll_past_the_budget_passes(monkeypatch):
            monkeypatch.setattr(waits, "POLL_INTERVAL_SECONDS", 0.3)
            reads = []

            def condition():
                reads.append(True)
                return len(reads) > 1

            assert waits.wait_until(condition)
        """,
    )
    result.assert_outcomes(passed=4, errors=1)
    failed_lines = [line for line in result.stdout.lines if "real sleep of" in line]
    assert len(failed_lines) >= 1
    assert "exceeded 0.25 s budget" in failed_lines[0]


@pytest.mark.real_sleep
def test_the_floor_refuses_real_sleep_async_exceeding_budget(
    pytester: pytest.Pytester, monkeypatch: pytest.MonkeyPatch
) -> None:
    """An async test calling `clock.sleep_async` past 0.25 s fails unless marked real_sleep (#8520)."""
    result = _run_with_floor(
        pytester,
        monkeypatch,
        """
        import anyio
        import pytest
        from devops_cli.core import clock

        def test_unmarked_sleep_async_fails():
            anyio.run(clock.sleep_async, 0.3)

        @pytest.mark.real_sleep
        def test_marked_sleep_async_passes():
            anyio.run(clock.sleep_async, 0.3)
        """,
    )
    result.assert_outcomes(passed=2, errors=1)
    failed_lines = [line for line in result.stdout.lines if "real sleep of" in line]
    assert len(failed_lines) >= 1
    assert "exceeded 0.25 s budget" in failed_lines[0]


_THREAD_OWNER_SOURCE = """
import threading
import time

from tests.support.sleep_budget import charged_seconds
from tests.support.waits import THREAD_HANDOFF_BOUND_SECONDS, wait_until

HANDOFF = threading.Event()
SLEPT = threading.Event()


def sleeper():
    HANDOFF.wait(THREAD_HANDOFF_BOUND_SECONDS)
    time.sleep({sleep_seconds})
    SLEPT.set()


def test_a_starts_a_thread_that_outlives_it():
    threading.Thread(target=sleeper, name="leaky-sleeper", daemon=True).start()


def test_b_sleeps_nothing():
    HANDOFF.set()
    assert wait_until(SLEPT.is_set)
    assert charged_seconds() == 0.0
"""


@pytest.mark.real_sleep
def test_a_thread_of_an_earlier_test_charges_no_later_test(
    pytester: pytest.Pytester, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A thread that a first test starts and leaves running sleeps while a second test runs. The
    sleep charges the first test, not the second one, which reads no charge of its own, and the
    session reports at its end the charge that arrived after the first test ended (#9079)."""
    result = _run_with_floor(pytester, monkeypatch, _THREAD_OWNER_SOURCE.format(sleep_seconds=0.3))
    result.assert_outcomes(passed=2, errors=1)
    output = result.stdout.str()
    assert "real sleep of" not in output
    assert any(
        "test_inner.py::test_a_starts_a_thread_that_outlives_it" in line and "leaky-sleeper" in line
        for line in result.stdout.lines
    )


@pytest.mark.real_sleep
def test_a_thread_started_by_a_leaked_thread_charges_its_owner_test(
    pytester: pytest.Pytester, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A leaked thread of a first test starts a child thread while a second test runs. The child
    keeps the owner of the thread that started it, so its sleep charges the first test and not the
    second one (#9079)."""
    result = _run_with_floor(
        pytester,
        monkeypatch,
        """
        import threading
        import time

        from tests.support.sleep_budget import charged_seconds
        from tests.support.waits import THREAD_HANDOFF_BOUND_SECONDS, wait_until

        HANDOFF = threading.Event()
        SLEPT = threading.Event()


        def grandchild():
            time.sleep(0.3)
            SLEPT.set()


        def leaky_parent():
            HANDOFF.wait(THREAD_HANDOFF_BOUND_SECONDS)
            threading.Thread(target=grandchild, name="grandchild", daemon=True).start()


        def test_a_starts_a_thread_that_starts_a_thread():
            threading.Thread(target=leaky_parent, name="leaky-parent", daemon=True).start()


        def test_b_sleeps_nothing():
            HANDOFF.set()
            assert wait_until(SLEPT.is_set)
            assert charged_seconds() == 0.0
        """,
    )
    result.assert_outcomes(passed=2, errors=1)
    assert "real sleep of" not in result.stdout.str()
    assert any(
        "test_inner.py::test_a_starts_a_thread_that_starts_a_thread" in line
        and "grandchild" in line
        for line in result.stdout.lines
    )


@pytest.mark.real_sleep
def test_a_thread_of_the_test_that_sleeps_past_the_budget_fails_that_test(
    pytester: pytest.Pytester, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A thread that the test starts itself charges the test, and the floor fails the test at its
    teardown when the sleep passes the budget (#9079)."""
    result = _run_with_floor(
        pytester,
        monkeypatch,
        """
        import threading
        import time

        from tests.support.waits import THREAD_HANDOFF_BOUND_SECONDS

        def test_starts_a_thread_that_sleeps_past_the_budget():
            thread = threading.Thread(target=time.sleep, args=(0.3,), name="own-sleeper")
            thread.start()
            thread.join(THREAD_HANDOFF_BOUND_SECONDS)
            assert not thread.is_alive()
        """,
    )
    result.assert_outcomes(passed=1, errors=1)
    failed_lines = [line for line in result.stdout.lines if "real sleep of" in line]
    assert len(failed_lines) >= 1
    assert "real sleep of 0.30 s exceeded 0.25 s budget" in failed_lines[0]


@pytest.mark.real_sleep
def test_a_sleep_of_a_thread_with_no_owner_charges_no_test(
    pytester: pytest.Pytester, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A thread that `threading.Thread.start` did not start, such as one of
    `_thread.start_new_thread`, belongs to no test, so its sleep charges no test and fails nothing
    (#9079)."""
    result = _run_with_floor(
        pytester,
        monkeypatch,
        """
        import _thread
        import threading
        import time

        from tests.support.sleep_budget import charged_seconds
        from tests.support.waits import wait_until

        SLEPT = threading.Event()


        def sleeper():
            time.sleep(0.3)
            SLEPT.set()


        def test_starts_a_thread_that_no_test_owns():
            _thread.start_new_thread(sleeper, ())
            assert wait_until(SLEPT.is_set)
            assert charged_seconds() == 0.0
        """,
    )
    result.assert_outcomes(passed=1)


@pytest.mark.real_sleep
def test_a_late_charge_within_the_budget_fails_nothing(
    pytester: pytest.Pytester, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A late charge of 0.3 s fails the session at its end, and one of 0.01 s fails nothing. The
    two runs hold the same nodeids, so the second run proves that a late charge of an earlier
    session in the same process adds nothing to a later one (#9079)."""
    over = _run_with_floor(pytester, monkeypatch, _THREAD_OWNER_SOURCE.format(sleep_seconds=0.3))
    over.assert_outcomes(passed=2, errors=1)
    within = _run_with_floor(pytester, monkeypatch, _THREAD_OWNER_SOURCE.format(sleep_seconds=0.01))
    within.assert_outcomes(passed=2)


def test_a_wait_until_poll_past_the_budget_is_charged_nothing(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A poll of `wait_until` that waits longer than the 0.25 s budget costs the test nothing:
    the poll waits for another thread, which a loaded host stretches (#6696)."""
    monkeypatch.setattr(waits, "POLL_INTERVAL_SECONDS", 0.3)
    reads: list[bool] = []

    def condition() -> bool:
        reads.append(True)
        return len(reads) > 1

    before = charged_seconds()
    assert waits.wait_until(condition)
    assert charged_seconds() == before


def test_floor_inner_run_loads_no_tests_support_plugin(
    pytester: pytest.Pytester, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Inner `pytester` runs use a floor-only conftest and load zero `tests.support` plugins (#4890)."""
    result = _run_with_floor(
        pytester, monkeypatch, "def test_ok():\n    assert True\n", extra_args=("--trace-config",)
    )
    result.assert_outcomes(passed=1)
    assert "tests.support" not in "\n".join(result.stdout.lines)


_SYS_PATH_GUARD_INNER_TESTS = """
import sys

import pytest

LAST_ENTRY = sys.path[-1]


def test_leaves_an_entry():
    sys.path.insert(0, "/example/leaked")


def test_takes_an_entry_off():
    sys.path.remove(LAST_ENTRY)


def test_adds_an_entry_again():
    sys.path.insert(0, LAST_ENTRY)


def test_moves_an_entry():
    sys.path.insert(0, sys.path.pop())


@pytest.fixture
def broken_teardown():
    yield
    raise RuntimeError("the teardown broke")


def test_leaks_and_breaks_its_teardown(broken_teardown):
    sys.path.insert(0, "/example/silent")


def test_restores_its_entry(monkeypatch):
    monkeypatch.syspath_prepend("/example/restored")


class TestAnAutouseFixture:
    @pytest.fixture(autouse=True)
    def prepend(self, monkeypatch):
        monkeypatch.syspath_prepend("/example/autouse")

    def test_sees_the_entry_of_the_fixture(self):
        assert sys.path[0] == "/example/autouse"


def test_sees_the_path_of_the_run():
    leaked = [entry for entry in sys.path if entry.startswith("/example/")]
    assert (leaked, sys.path.count(LAST_ENTRY), sys.path[-1]) == ([], 1, LAST_ENTRY)
"""


def test_a_test_that_leaves_sys_path_changed_fails_at_teardown_naming_the_entries(
    pytester: pytest.Pytester,
) -> None:
    """The sys.path guard fails a test at teardown when the test adds an entry, adds an entry
    again, takes an entry off or moves an entry. The guard also restores the path when a fixture
    teardown fails. The next test gets the path of the run back. A test whose `monkeypatch`
    restores the path passes, also when an autouse fixture made the change (#8717)."""
    pytester.makeconftest('pytest_plugins = ("tests.support.sys_path_guard",)\n')
    pytester.makepyfile(test_inner=_SYS_PATH_GUARD_INNER_TESTS)

    result = pytester.runpytest(
        "-p",
        "no:randomly",
        "-p",
        "no:logfire",
        "-p",
        "no:pytest_logfire",
        "-o",
        f"pythonpath={REPO_ROOT}",
        "-o",
        "asyncio_default_fixture_loop_scope=function",
    )

    result.assert_outcomes(passed=8, errors=5)
    stdout = result.stdout.str()
    assert (
        "test_leaves_an_entry left sys.path changed: added ['/example/leaked'], removed []"
        in stdout,
        "test_takes_an_entry_off left sys.path changed: added [], removed ['" in stdout,
        "test_adds_an_entry_again left sys.path changed: added ['" in stdout,
        "test_moves_an_entry left sys.path changed: the order of the entries changed" in stdout,
        "RuntimeError: the teardown broke" in stdout,
        "test_leaks_and_breaks_its_teardown left sys.path changed: added ['/example/silent']"
        in stdout,
        "test_restores_its_entry left" in stdout,
        "test_sees_the_entry_of_the_fixture left" in stdout,
    ) == (True, True, True, True, True, True, False, False)


def test_session_host_path_and_program_guards_restore_on_teardown(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Session-scoped `refuse_host_paths` and `refuse_real_programs` restore globals when a
    pytest session exits so in-process callers (such as mutmut after `pytest.main`) can open
    files and run commands in the root checkout (#7905)."""
    import builtins
    import io
    import subprocess

    import tests.conftest as root_conftest

    orig_open = builtins.open
    orig_io_open = io.open
    orig_popen = subprocess.Popen.__init__

    def fake_open(*args: object, **kwargs: object) -> object:
        return orig_open(*args, **kwargs)  # type: ignore[arg-type]

    def fake_io_open(*args: object, **kwargs: object) -> object:
        return orig_io_open(*args, **kwargs)  # type: ignore[arg-type]

    def fake_popen(self: object, *args: object, **kwargs: object) -> None:
        return orig_popen(self, *args, **kwargs)  # type: ignore[arg-type]

    monkeypatch.setattr(root_conftest, "_HOST_PATH_GUARD_INSTALLED", False)
    monkeypatch.setattr(root_conftest, "_PROCESS_GUARD_INSTALLED", False)
    monkeypatch.setattr(builtins, "open", fake_open)
    monkeypatch.setattr(io, "open", fake_io_open)
    monkeypatch.setattr(subprocess.Popen, "__init__", fake_popen)

    host_gen = iter(root_conftest.refuse_host_paths.__wrapped__() or ())
    next(host_gen, None)
    assert builtins.open is not fake_open
    for _ in host_gen:
        pass

    assert builtins.open is fake_open
    assert io.open is fake_io_open
    assert root_conftest._HOST_PATH_GUARD_INSTALLED is False

    prog_gen = iter(root_conftest.refuse_real_programs.__wrapped__() or ())
    next(prog_gen, None)
    assert subprocess.Popen.__init__ is not fake_popen
    for _ in prog_gen:
        pass

    assert subprocess.Popen.__init__ is fake_popen
    assert root_conftest._PROCESS_GUARD_INSTALLED is False


def test_isolate_tempdir_restores_tempfile_tempdir_when_test_monkeypatches_it(
    tmp_path: Path,
) -> None:
    """Test-level `monkeypatch.setattr(tempfile, 'tempdir', ...)` must not leak across teardown."""
    import tempfile

    import tests.conftest as root_conftest

    custom = tmp_path / "custom"
    custom.mkdir()
    fresh_mp = pytest.MonkeyPatch()
    outer_tempdir = tempfile.tempdir
    sentinel = str(tmp_path / "sentinel")
    tempfile.tempdir = sentinel
    try:
        gen = iter(root_conftest.isolate_tempdir.__wrapped__(tmp_path, fresh_mp))
        next(gen)
        fresh_mp.setattr(tempfile, "tempdir", str(custom))

        for _ in gen:
            pass
        fresh_mp.undo()

        assert tempfile.tempdir == sentinel
    finally:
        tempfile.tempdir = outer_tempdir
