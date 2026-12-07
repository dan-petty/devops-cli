"""Unit tests for Grafana CLI commands and dashboard sync."""

from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import httpx2
import pytest

from tests.support.fakes.dial import record_connects
from tests.support.fakes.dns import DnsFake
from tests.support.fakes.http import WebFake
from tests.support.fakes.keyring import FakeKeyring

pytestmark = pytest.mark.usefixtures("keyring_store")


GRAFANA_ENV = {
    "DEVOPS_CLI_GRAFANA_URL": "http://example.com:3000",
    "DEVOPS_CLI_GRAFANA_TOKEN": "glsa-test",
}
BEARER = "Bearer glsa-test"


def _write_dashboard_repo(root: Path) -> None:
    """Write at `root` a repository whose profile names its environment tree `k8s`, with dashboard
    `a` in the environment folder and dashboard `b` in the product folder."""
    (root / ".git").mkdir()
    (root / ".devops").mkdir()
    (root / ".devops" / "project.toml").write_text('[kubernetes]\ndir = "k8s"\n', "utf-8")
    for folder, uid in (("k8s/monitoring/dashboards", "a"), ("k8s/devops/dashboards", "b")):
        (root / folder).mkdir(parents=True)
        document = {"uid": uid, "title": uid, "panels": []}
        (root / folder / f"{uid}.json").write_text(json.dumps(document), encoding="utf-8")


def test_grafana_dashboards_sync_dry_run(
    cli: Callable[..., Any], web: WebFake, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Verify grafana dashboards sync in dry-run mode."""
    _write_dashboard_repo(tmp_path)
    monkeypatch.chdir(tmp_path)

    result = cli("--dry-run", "grafana", "dashboards", "sync")

    assert (result.exit_code, "devops grafana dashboards sync" in result.output, web.recorded) == (
        0,
        True,
        [],
    )


def test_grafana_dashboards_sync_success(
    cli: Callable[..., Any], web: WebFake, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """With no folder, sync saves one dashboard for each file of the environment folder and of the
    product folder (#5292)."""
    _write_dashboard_repo(tmp_path)
    monkeypatch.chdir(tmp_path)
    web.serve(
        lambda request: httpx2.Response(200, json={"slug": "test-dashboard", "status": "success"})
    )

    result = cli("grafana", "dashboards", "sync", env=GRAFANA_ENV)

    saves = [request for request in web.recorded if request.method == "POST"]
    assert (
        result.exit_code,
        "Dashboard sync completed" in result.output,
        sorted(request.json["dashboard"]["uid"] for request in saves),
        {request.headers["authorization"] for request in saves},
    ) == (0, True, ["a", "b"], {BEARER})


def _sync_against(
    cli: Callable[..., Any],
    tmp_path: Path,
    web: WebFake,
    *,
    refused: str | None = None,
    provisioned: bool = False,
) -> tuple[int, str, list[tuple[str, str]]]:
    """Sync dashboards `a`, `b` and `c`; Grafana answers the save of `refused` with a 400."""
    for uid in ("a", "b", "c"):
        (tmp_path / f"{uid}.json").write_text(
            json.dumps({"uid": uid, "title": f"Dashboard {uid}", "panels": []}), encoding="utf-8"
        )
    requests: list[tuple[str, str]] = []

    def grafana(request: httpx2.Request) -> httpx2.Response:
        if request.method == "GET":
            requests.append(("GET", request.url.path.rsplit("/", 1)[-1]))
            return httpx2.Response(
                200, json={"dashboard": {}, "meta": {"provisioned": provisioned}}
            )
        uid = json.loads(request.content)["dashboard"]["uid"]
        requests.append(("POST", uid))
        return httpx2.Response(400 if uid == refused else 200, json={})

    web.serve(grafana)
    result = cli("grafana", "dashboards", "sync", "--dir", str(tmp_path), env=GRAFANA_ENV)
    return result.exit_code, result.output, requests


def test_sync_tries_every_dashboard_and_fails_when_one_is_refused(
    cli: Callable[..., Any], tmp_path: Path, web: WebFake
) -> None:
    """A refused save of one dashboard still saves the others, then exits 1 with the counts."""
    exit_code, output, requests = _sync_against(cli, tmp_path, web, refused="b")

    assert (exit_code, requests, "2 synced, 0 skipped, 1 failed" in output) == (
        1,
        [("POST", "a"), ("POST", "b"), ("GET", "b"), ("POST", "c")],
        True,
    )


def test_sync_skips_a_dashboard_grafana_holds_as_provisioned(
    cli: Callable[..., Any], tmp_path: Path, web: WebFake
) -> None:
    """A refused save of a provisioned dashboard is a skip: the file is named, the exit is 0."""
    exit_code, output, _ = _sync_against(cli, tmp_path, web, refused="b", provisioned=True)

    assert (exit_code, "2 synced, 1 skipped, 0 failed" in output, "b.json" in output) == (
        0,
        True,
        True,
    )


@pytest.mark.parametrize("output", [[], ["--output", "-"]], ids=["no-output", "dash"])
def test_dashboards_get_prints_the_json_on_stdout_and_writes_no_file(
    cli: Callable[..., Any],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    web: WebFake,
    output: list[str],
) -> None:
    """A read command prints on stdout: with no `--output`, or with `-`, it writes no file into the
    work tree (#8942)."""
    monkeypatch.chdir(tmp_path)
    document = {"dashboard": {"title": "Exported"}, "meta": {}}
    web.serve(lambda request: httpx2.Response(200, json=document))

    result = cli("grafana", "dashboards", "get", "cluster-overview", *output, env=GRAFANA_ENV)

    written = [p.name for p in tmp_path.iterdir() if not p.name.startswith(".")]
    assert (result.exit_code, json.loads(result.output), written) == (0, document, [])


def test_each_read_command_prints_what_grafana_holds_and_import_saves_a_dashboard(
    cli: Callable[..., Any], tmp_path: Path, monkeypatch: pytest.MonkeyPatch, web: WebFake
) -> None:
    """Each command sends the token of the settings and prints the rows that Grafana holds."""
    monkeypatch.chdir(tmp_path)
    holds = {
        "/api/dashboards/uid/cluster-overview": {"dashboard": {"title": "Exported"}, "meta": {}},
        "/api/search": [
            {"uid": "cluster-overview", "title": "Cluster Overview", "folderTitle": "General"}
        ],
        "/api/datasources": [
            {"name": "Prometheus", "type": "prometheus", "url": "http://prometheus:9090"}
        ],
        "/api/v1/provisioning/alert-rules": [
            {"uid": "alert-1", "title": "High CPU", "folderUID": "general", "condition": "A"}
        ],
    }
    web.serve(
        lambda request: httpx2.Response(
            200,
            json=holds.get(request.url.path, {"slug": "imported-dash"}),
        )
    )
    sample = tmp_path / "dash.json"
    sample.write_text(json.dumps({"title": "Sample", "panels": []}), encoding="utf-8")
    export_out = tmp_path / "exported.json"

    results = [
        cli("grafana", "dashboards", "list", env=GRAFANA_ENV),
        cli(
            "grafana",
            "dashboards",
            "get",
            "cluster-overview",
            "--output",
            str(export_out),
            env=GRAFANA_ENV,
        ),
        cli("grafana", "dashboards", "update", str(sample), env=GRAFANA_ENV),
        cli("grafana", "search", "--query", "cluster", env=GRAFANA_ENV),
        cli("grafana", "datasources", "list", env=GRAFANA_ENV),
        cli("grafana", "alert-rules", "list", env=GRAFANA_ENV),
    ]

    listed, _, imported, searched, datasources, alerts = results
    assert (
        [result.exit_code for result in results],
        json.loads(export_out.read_text()),
        ("cluster-overview" in listed.output, "Cluster Overview" in listed.output),
        ("cluster-overview" in searched.output, "General" in searched.output),
        ("Prometheus" in datasources.output, "http://prometheus:9090" in datasources.output),
        ("alert-1" in alerts.output, "High CPU" in alerts.output),
        "imported-dash" in imported.output,
    ) == (
        [0] * 6,
        holds["/api/dashboards/uid/cluster-overview"],
        (True, True),
        (True, True),
        (True, True),
        (True, True),
        True,
    )
    assert {request.headers["authorization"] for request in web.recorded} == {BEARER}
    assert [(request.method, request.url) for request in web.recorded] == [
        ("GET", "http://example.com:3000/api/search?type=dash-db"),
        ("GET", "http://example.com:3000/api/dashboards/uid/cluster-overview"),
        ("POST", "http://example.com:3000/api/dashboards/db"),
        ("GET", "http://example.com:3000/api/search?query=cluster"),
        ("GET", "http://example.com:3000/api/datasources"),
        ("GET", "http://example.com:3000/api/v1/provisioning/alert-rules"),
    ]


def test_a_masked_stored_token_is_replaced_by_a_minted_token(
    cli: Callable[..., Any], web: WebFake, keyring_store: FakeKeyring
) -> None:
    """A token that holds only stars is no credential: the command mints one with the admin
    password, keeps it in the keyring and sends it as the bearer token."""
    accounts = "http://example.com:3000/api/serviceaccounts"

    def grafana(request: httpx2.Request) -> httpx2.Response | None:
        route = (request.method, str(request.url))
        answers = {
            ("POST", accounts): httpx2.Response(201, json={"id": 7}),
            ("GET", f"{accounts}/7/tokens"): httpx2.Response(200, json=[]),
            ("POST", f"{accounts}/7/tokens"): httpx2.Response(200, json={"key": "minted-token"}),
            ("GET", "http://example.com:3000/api/datasources"): httpx2.Response(200, json=[]),
        }
        return answers.get(route)

    web.serve(grafana)

    result = cli(
        "grafana",
        "datasources",
        "list",
        env={
            "DEVOPS_CLI_GRAFANA_URL": "http://example.com:3000",
            "DEVOPS_CLI_GRAFANA_TOKEN": "******",
            "DEVOPS_CLI_GRAFANA_PASSWORD": "admin-pw",
        },
    )

    assert (
        result.exit_code,
        web.recorded[-1].url,
        web.recorded[-1].headers["authorization"],
        keyring_store.writes.get("grafana_token"),
    ) == (0, "http://example.com:3000/api/datasources", "Bearer minted-token", "minted-token")


def test_a_refused_grafana_address_ends_the_dashboard_sync_with_the_refusal(
    cli: Callable[..., Any], tmp_path: Path, monkeypatch: pytest.MonkeyPatch, dns: DnsFake
) -> None:
    """Old vs new (#2424): a refused address ends the sync with the refusal, not as a failed file.

    The connect refuses the private answer without the flag. The refusal applies to each file, so
    the sync stops at the first file and exits with the status of `SSRFBlockedError`
    (`SSRF_BLOCKED`, docs/ERRORS.md). Before, each file reported the refusal as a failed file, and
    the sync exited 1.
    """
    for uid in ("a", "b"):
        (tmp_path / f"{uid}.json").write_text(
            json.dumps({"uid": uid, "title": f"Dashboard {uid}", "panels": []}), encoding="utf-8"
        )
    dns.script("example.com", ["192.0.2.10"])
    recorder = record_connects(monkeypatch, [])

    result = cli(
        "grafana",
        "dashboards",
        "sync",
        "--dir",
        str(tmp_path),
        env={
            "DEVOPS_CLI_GRAFANA_URL": "http://example.com:3000",
            "DEVOPS_CLI_GRAFANA_TOKEN": "glsa-test",
            "DEVOPS_CLI_AI_ALLOW_PRIVATE_NETWORK": "false",
        },
    )

    assert (
        result.exit_code,
        type(result.exception),
        result.output.count("the loopback egress level refuses"),
        recorder.dialled,
    ) == (2, SystemExit, 1, [])
