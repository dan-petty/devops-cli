"""The replies of a real Valkey server to the contract scenarios, recorded (#4557).

`record_scenarios` runs each scenario of `tests/support/valkey_scenarios.py` through a valkey-py
client whose port is a recording proxy in front of a real `valkey-server`. The proxy sends each
command on to the server and keeps the command (the words of its RESP array) and the reply (the
RESP2 text that the server sent). Each scenario gets a new client, so its exchanges start with the
handshake of valkey-py: `CLIENT SETINFO LIB-NAME` and `LIB-VER`. The record keeps the version of
the server and of valkey-py, and goes to `tests/fixtures/valkey/recorded_exchanges.json`, which
`RecordedValkey` replays.

`SCRIPT FLUSH` in a scenario removes each script of the server. Never record from a Valkey that
holds other data, such as a Valkey of the cluster. `record_scenarios` connects only to 127.0.0.1
and refuses a server that holds a key. Start a new, empty server with no persistence, and make it
available on a loopback port. Use one of these three ways.

On a Debian workstation, the Debian packages give a server with no install. The server needs
`liblzf.so.1`, which a Debian host often does not have, so download `liblzf1` too. Unpack the
packages in an empty scratch directory, and give the loader their library directory (on amd64):

    apt-get download valkey-server valkey-tools liblzf1
    for f in *.deb; do dpkg-deb -x "$f" root; done
    LD_LIBRARY_PATH=root/usr/lib/x86_64-linux-gnu root/usr/bin/valkey-server --bind 127.0.0.1 \
        --port 6390 --save '' --appendonly no --protected-mode yes

In a cluster, start a temporary Pod of the official image `valkey/valkey` and forward a loopback
port to it. The Pod must be new and empty. Never forward to a Valkey of the cluster that holds
data. Give the Pod the security context of `llm/valkey-devops.yaml` of the environment tree
when the namespace enforces one:

    kubectl -n <namespace> run valkey-contract-record --image=valkey/valkey:<tag> \
        --restart=Never -- valkey-server --bind 127.0.0.1 --save '' --appendonly no \
        --protected-mode yes
    kubectl -n <namespace> port-forward pod/valkey-contract-record 6390:6379

On a workstation with a container engine, start the official image as a local container whose
port is bound on 127.0.0.1 only. The engine forwards a connection from its own address, so the
server runs with `--protected-mode no`; the loopback binding of the port keeps it private. Give
the tag of the version to record, and remove the container at the end (#9691):

    docker run -d --name valkey-contract-record -p 127.0.0.1:6390:6379 valkey/valkey:<tag> \
        valkey-server --save '' --appendonly no --protected-mode no
    docker rm -f valkey-contract-record

Then record:

    uv run pytest -n 0 -m record tests/security/test_scanner_record.py -k "valkey and contract"

Then stop the server. For the Pod, stop the port-forward and delete the Pod:

    kubectl -n <namespace> delete pod valkey-contract-record

The ACL scenarios of `tests/support/valkey_acl_scenarios.py` need a second new server that loads
the aclfile of `ROADMAP_STATE_VALKEY_ACL_TEMPLATE` with the test passwords (#9468). Write
`acl_file()` to an empty scratch directory as `users.acl`, start the server with `--aclfile
<dir>/users.acl` on a loopback port (for the image, mount the directory and bind the port on
127.0.0.1 only), give the port in `DEVOPS_CLI_VALKEY_ACL_RECORD_PORT` (default 6391), and record:

    uv run pytest -n 0 -m record tests/security/test_scanner_record.py -k "valkey and acl"

`record_acl_scenarios` reads the version and the keys of the server as the user `metrics`, and
writes `tests/fixtures/valkey/recorded_acl_exchanges.json` with the SHA-256 of the template.
Record again when the template or an ACL scenario changes. `-k valkey` records both, from both
servers.

Record again when the valkey-py pin in `uv.lock` changes, or when a scenario changes. A new
record of the same scenarios is the same file: each scenario uses fixed keys, tokens and times,
and reads a time to live in whole seconds (`TTL`), which the time between two commands does not
change. `tests/valkey/test_valkey_contract.py` fails until the record is of the locked valkey-py.
"""

from __future__ import annotations

import json
import socket
import socketserver
import threading
from pathlib import Path
from typing import Any

import valkey

from tests.support.valkey_acl_scenarios import (
    ACL_SCENARIOS,
    AclScenario,
    client_as,
    template_sha256,
)
from tests.support.valkey_replay import (
    ACL_RECORD,
    LOOPBACK,
    RECORD,
    SHUTDOWN_POLL_SECONDS,
    TEXT_ERRORS,
    pack_command,
    read_command,
    read_reply,
)
from tests.support.valkey_scenarios import SCENARIOS, ValkeyScenario

# How long the proxy and the clients wait for the server's reply.
SERVER_READ_SECONDS = 10.0


class _RecordingProxy(socketserver.ThreadingMixIn, socketserver.TCPServer):
    """A loopback port that sends each command on to the server and keeps each exchange."""

    daemon_threads = True

    def __init__(self, server_port: int) -> None:
        super().__init__((LOOPBACK, 0), _ProxyHandler)
        self.server_port = server_port
        self.exchanges: list[dict[str, Any]] = []
        self._thread = threading.Thread(
            target=self.serve_forever,
            kwargs={"poll_interval": SHUTDOWN_POLL_SECONDS},
            name="valkey-recording-proxy",
            daemon=True,
        )

    @property
    def port(self) -> int:
        port: int = self.server_address[1]
        return port

    def __enter__(self) -> _RecordingProxy:
        self._thread.start()
        return self

    def __exit__(self, *exc: object) -> None:
        self.shutdown()
        self.server_close()
        self._thread.join()


class _ProxyHandler(socketserver.StreamRequestHandler):
    server: _RecordingProxy

    def handle(self) -> None:
        address = (LOOPBACK, self.server.server_port)
        with (
            socket.create_connection(address, timeout=SERVER_READ_SECONDS) as upstream,
            upstream.makefile("rb") as replies,
        ):
            while (command := read_command(self.rfile)) is not None:
                upstream.sendall(pack_command(command))
                reply = read_reply(replies)
                # The exchange is kept before the client reads the reply, so the record is
                # complete once the client has its last reply.
                self.server.exchanges.append(
                    {"command": command, "reply": reply.decode(errors=TEXT_ERRORS)}
                )
                self.wfile.write(reply)


def _client(port: int) -> valkey.Valkey:
    return valkey.Valkey(
        host=LOOPBACK, port=port, decode_responses=True, socket_timeout=SERVER_READ_SECONDS
    )


def _record_scenario(scenario: ValkeyScenario, server_port: int) -> list[dict[str, Any]]:
    """Run one scenario through the proxy on a new client, and return its exchanges."""
    with _RecordingProxy(server_port) as proxy:
        client = _client(proxy.port)
        try:
            scenario.run(client)
        finally:
            client.close()
        return list(proxy.exchanges)


def _server_version(port: int) -> str:
    """The version of the server, refused when the server holds a key."""
    direct = _client(port)
    try:
        # The keyspace section names each database that holds a key, so it is empty on an empty server.
        if direct.info("keyspace"):
            raise RuntimeError(f"the Valkey on port {port} holds keys; record from an empty one")
        version: str = direct.info("server")["valkey_version"]
    finally:
        direct.close()
    return version


def record_scenarios(port: int) -> Path:
    """Record every scenario from the empty Valkey on a loopback port, and write the record."""
    server_version = _server_version(port)
    record = {
        "valkey_py": valkey.__version__,
        "server": {"valkey_version": server_version},
        "scenarios": {s.name: _record_scenario(s, port) for s in SCENARIOS},
    }
    Path(str(RECORD)).parent.mkdir(parents=True, exist_ok=True)
    Path(str(RECORD)).write_text(json.dumps(record, indent=1) + "\n", encoding="utf-8")
    return Path(str(RECORD))


def _record_acl_scenario(scenario: AclScenario, server_port: int) -> list[dict[str, Any]]:
    """Run one ACL scenario through the proxy on a new client of its user."""
    with _RecordingProxy(server_port) as proxy:
        client = client_as(scenario.user, proxy.port)
        try:
            scenario.run(client)
        finally:
            client.close()
        return list(proxy.exchanges)


def record_acl_scenarios(port: int) -> Path:
    """Record every ACL scenario from the empty Valkey with the test aclfile on a loopback port,
    and write the record with the SHA-256 of the template."""
    direct = client_as("metrics", port)
    try:
        if direct.info("keyspace"):
            raise RuntimeError(f"the Valkey on port {port} holds keys; record from an empty one")
        server_version: str = direct.info("server")["valkey_version"]
    finally:
        direct.close()
    record = {
        "valkey_py": valkey.__version__,
        "server": {"valkey_version": server_version},
        "acl_template_sha256": template_sha256(),
        "scenarios": {s.name: _record_acl_scenario(s, port) for s in ACL_SCENARIOS},
    }
    Path(str(ACL_RECORD)).write_text(json.dumps(record, indent=1) + "\n", encoding="utf-8")
    return Path(str(ACL_RECORD))
