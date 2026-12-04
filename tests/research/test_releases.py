"""Tests for release and end-of-life tracking (`Renovate` report + `endoflife.date` API v1) (#3907)."""

from __future__ import annotations

import json
from collections.abc import Callable
from datetime import date
from pathlib import Path
from typing import Any

import httpx2
import pytest

from devops_cli.exceptions.research import InventoryError
from devops_cli.research.models import (
    Component,
    ComponentKind,
    Ecosystem,
    Inventory,
    InventorySummary,
)
from devops_cli.research.releases import (
    EndOfLifeClient,
    build_release_report,
    read_renovate_report,
)
from devops_cli.research.watch import WatchEntry, WatchList
from tests.support.fakes.http import WebFake


def _component(
    name: str = "ghcr.io/berriai/litellm",
    version: str = "1.74.0",
    ecosystem: Ecosystem = Ecosystem.DOCKER,
    kind: ComponentKind = ComponentKind.CONTAINER_IMAGE,
) -> Component:
    return Component(
        kind=kind,
        ecosystem=ecosystem,
        name=name,
        version=version,
        file="k8s/llm.yaml",
        line=12,
    )


def _inventory(*components: Component) -> Inventory:
    return Inventory(
        components=list(components),
        summary=InventorySummary(total=len(components), unknown=0, by_kind={}, by_ecosystem={}),
    )


def _serve_eol_v1(
    web: WebFake,
    product: str,
    releases: list[dict[str, Any]],
) -> None:
    web.respond(
        "GET",
        EndOfLifeClient.PRODUCT_URL.format(product=product),
        200,
        {"schema_version": "1.2.0", "result": {"name": product, "releases": releases}},
    )


def test_renovate_report_extracts_version_behind_flag_and_release_notes(tmp_path: Path) -> None:
    """Each dependency in the Renovate JSON report emits a row with behind status and release notes (#3907)."""
    report_file = tmp_path / "renovate-report.json"
    report_file.write_text(
        json.dumps(
            {
                "packageFiles": {
                    "pip_requirements": [
                        {
                            "packageFile": "pyproject.toml",
                            "deps": [
                                {
                                    "depName": "httpx",
                                    "currentVersion": "0.27.0",
                                    "updates": [
                                        {
                                            "newVersion": "0.28.1",
                                            "releaseNotesUrl": "https://github.com/encode/httpx/releases/tag/0.28.1",
                                        }
                                    ],
                                },
                                {
                                    "depName": "pydantic",
                                    "currentVersion": "2.10.0",
                                    "updates": [],
                                },
                            ],
                        }
                    ]
                }
            }
        ),
        encoding="utf-8",
    )

    rows = read_renovate_report(report_file)

    assert [
        (r.name, r.current_version, r.new_version, r.behind, r.release_notes_url) for r in rows
    ] == [
        (
            "httpx",
            "0.27.0",
            "0.28.1",
            True,
            "https://github.com/encode/httpx/releases/tag/0.28.1",
        ),
        ("pydantic", "2.10.0", "", False, ""),
    ]


def test_missing_explicit_renovate_report_raises_inventory_error(tmp_path: Path) -> None:
    """Reading a missing explicit Renovate report path raises `InventoryError` (#3907)."""
    with pytest.raises(InventoryError, match="renovate"):
        read_renovate_report(tmp_path / "missing.json", missing_ok=False)


def test_endoflife_collector_marks_eol_from_and_sends_requests_only_to_endoflife_date(
    web: WebFake,
) -> None:
    """The collector reads `eolFrom` from `endoflife.date` API v1 and hits only `endoflife.date` (#3907)."""
    _serve_eol_v1(
        web,
        "litellm",
        [
            {"name": "1.74", "isEol": True, "eolFrom": "2026-01-15"},
            {"name": "1.80", "isEol": False, "eolFrom": "2027-06-01"},
        ],
    )
    inv = _inventory(_component("ghcr.io/berriai/litellm", "1.74.0"))
    watch = WatchList(
        watch=[
            WatchEntry(
                ecosystem=Ecosystem.DOCKER,
                name="ghcr.io/berriai/litellm",
                repo="BerriAI/litellm",
                eol="litellm",
            )
        ]
    )

    report = build_release_report(
        inv,
        watch=watch,
        eol_client=EndOfLifeClient(),
        max_requests_per_sweep=10,
        today=date(2026, 11, 29),
    )

    assert [(r.name, r.product, r.eol_from, r.is_eol, r.status) for r in report.eol] == [
        ("ghcr.io/berriai/litellm", "litellm", "2026-01-15", True, "eol")
    ]
    assert report.requests_made == 1
    assert all(url.startswith("https://endoflife.date/") for url in web.requested)


def test_component_without_eol_product_is_no_source_and_makes_zero_requests(
    web: WebFake,
) -> None:
    """Components without an `eol` product record `no source` and send zero HTTP requests (#3907)."""
    inv = _inventory(_component("ghcr.io/example/app", "1.2.3"))

    report = build_release_report(
        inv, watch=WatchList(), eol_client=EndOfLifeClient(), max_requests_per_sweep=5
    )

    assert [(r.name, r.status, r.is_eol) for r in report.eol] == [
        ("ghcr.io/example/app", "no source", False)
    ]
    assert (report.requests_made, web.requested) == (0, [])


def test_request_limit_caps_endoflife_requests(web: WebFake) -> None:
    """Collector stops issuing requests at `max_requests_per_sweep` and reports limit (#3907)."""
    _serve_eol_v1(web, "prod-a", [{"name": "1.0", "isEol": False, "eolFrom": "2028-01-01"}])
    _serve_eol_v1(web, "prod-b", [{"name": "2.0", "isEol": False, "eolFrom": "2028-01-01"}])
    inv = _inventory(
        _component("img-a", "1.0.0"),
        _component("img-b", "2.0.0"),
    )
    watch = WatchList(
        watch=[
            WatchEntry(ecosystem=Ecosystem.DOCKER, name="img-a", repo="o/a", eol="prod-a"),
            WatchEntry(ecosystem=Ecosystem.DOCKER, name="img-b", repo="o/b", eol="prod-b"),
        ]
    )

    report = build_release_report(
        inv,
        watch=watch,
        eol_client=EndOfLifeClient(),
        max_requests_per_sweep=1,
    )

    assert (
        report.requests_made,
        report.request_limit,
        report.limit_reached,
        len(web.requested),
    ) == (
        1,
        1,
        True,
        1,
    )
    assert any(row.status == "limit reached" for row in report.eol)


def test_endoflife_redirect_is_refused(web: WebFake) -> None:
    """`EndOfLifeClient` follows no redirect when `endoflife.date` redirects (#3907)."""
    url = EndOfLifeClient.PRODUCT_URL.format(product="python")
    web.redirect(url, "https://evil.example.net/python")

    result = EndOfLifeClient().fetch_product("python")

    assert (result.status, web.requested) == ("failed", [url])


def test_research_releases_cli_json_and_dry_run(
    tmp_path: Path, web: WebFake, cli: Callable[..., Any]
) -> None:
    """`devops research releases` supports `--json`, `--format yaml`, and `--dry-run` (#3907)."""
    watch_dir = tmp_path / ".devops"
    watch_dir.mkdir(parents=True)
    (watch_dir / "research-watch.toml").write_text(
        '[[watch]]\necosystem = "docker"\nname = "ghcr.io/berriai/litellm"\n'
        'repo = "BerriAI/litellm"\neol = "litellm"\n',
        encoding="utf-8",
    )
    (tmp_path / "Dockerfile").write_text(
        "FROM ghcr.io/berriai/litellm:1.74.0 AS app\n",
        encoding="utf-8",
    )
    report_file = tmp_path / "renovate.json"
    report_file.write_text(
        json.dumps(
            {
                "dependencies": [
                    {
                        "depName": "ghcr.io/berriai/litellm",
                        "currentVersion": "1.74.0",
                        "newVersion": "1.80.0",
                        "releaseNotesUrl": "https://github.com/BerriAI/litellm/releases/tag/v1.80.0",
                    }
                ]
            }
        ),
        encoding="utf-8",
    )
    _serve_eol_v1(web, "litellm", [{"name": "1.74", "isEol": True, "eolFrom": "2026-01-15"}])

    dry = cli(
        "research",
        "releases",
        "--root",
        str(tmp_path),
        "--report",
        str(report_file),
        "--dry-run",
        "--json",
    )
    assert dry.exit_code == 0, dry.output
    assert web.requested == []
    assert "endoflife.date" in dry.output

    res = cli(
        "research",
        "releases",
        "--root",
        str(tmp_path),
        "--report",
        str(report_file),
        "--json",
    )
    assert res.exit_code == 0, res.output
    payload = json.loads(res.output)
    assert payload["renovate"][0]["new_version"] == "1.80.0"
    assert payload["eol"][0]["eol_from"] == "2026-01-15"
    assert payload["eol"][0]["is_eol"] is True

    yaml_res = cli(
        "research",
        "releases",
        "--root",
        str(tmp_path),
        "--report",
        str(report_file),
        "--format",
        "yaml",
    )
    assert yaml_res.exit_code == 0, yaml_res.output
    assert "eol_from: '2026-01-15'" in yaml_res.output or "eol_from: 2026-01-15" in yaml_res.output

    table_res = cli(
        "research",
        "releases",
        "--root",
        str(tmp_path),
        "--report",
        str(report_file),
    )
    assert table_res.exit_code == 0, table_res.output
    assert "endoflife.date" in table_res.output

    missing = cli(
        "research",
        "releases",
        "--root",
        str(tmp_path),
        "--report",
        str(tmp_path / "missing.json"),
    )
    assert missing.exit_code == 1


def test_an_error_status_on_endoflife_sets_failed_lookup(web: WebFake) -> None:
    """An error status from `endoflife.date` produces a failure entry rather than silent pass (#3907)."""
    web.serve(lambda _req: httpx2.Response(503))

    res = EndOfLifeClient().fetch_product("litellm")

    assert res.status == "failed"
    assert "503" in res.reason


def test_parse_v1_releases_rejects_malformed_shapes() -> None:
    """`_parse_v1_releases` raises `ValidationError` on non-object/list answers or missing release lists (#1877)."""
    from devops_cli.exceptions.validation import ValidationError
    from devops_cli.research.releases import _parse_v1_releases

    with pytest.raises(ValidationError, match="not an object or list"):
        _parse_v1_releases("unexpected")
    with pytest.raises(ValidationError, match="holds no releases list"):
        _parse_v1_releases({"result": {"releases": "bad"}})
