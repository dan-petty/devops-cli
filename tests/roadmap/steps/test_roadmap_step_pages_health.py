"""Tests for devops_cli.roadmap.steps.pages_health: GitHub Pages health checks (#5154)."""

from __future__ import annotations

import base64
import json
import re
import subprocess
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import httpx2
import pytest

from devops_cli.config.settings import RoadmapConfig
from devops_cli.exceptions.tools import DependencyError
from devops_cli.roadmap.intake.intake import NewCandidate
from tests.support.fakes.github import GitHubApiFake, github_json
from tests.support.fakes.process import ProcessAnswer, ProcessFake

pages_health_module: Any = None
try:
    from devops_cli.roadmap.steps import pages_health as loaded_pages_health

    pages_health_module = loaded_pages_health
except ImportError:
    pass

pytestmark = pytest.mark.usefixtures("keyring_store")

REPO = "octo/repo"
SITE_URL = "https://octo.github.io/repo/"
NOW = datetime(2026, 11, 29, 12, 0, tzinfo=UTC)


@pytest.fixture(autouse=True)
def _seed_search_quota(github_api: GitHubApiFake) -> None:
    """Seed the `search` quota resource and default finding-issues search route."""
    from urllib.parse import urlencode

    from devops_cli.config.constants import CONST_ROADMAP_FINDING_ISSUE_MARKER
    from devops_cli.github import rate_limiter

    rate_limiter.get_github_rate_limiter().update_quota(
        "search", remaining=30, limit=30, reset_epoch=time.time() + 600.0
    )
    query = f'"{CONST_ROADMAP_FINDING_ISSUE_MARKER}" in:body is:issue repo:{REPO}'
    github_api.route(
        "GET",
        f"/search/issues?{urlencode({'q': query, 'per_page': 100, 'page': 1})}",
        github_json({"total_count": 0, "incomplete_results": False, "items": []}),
    )


def _allow_lychee(
    process_fake: ProcessFake,
    fail_map: dict[str, list[dict[str, Any]]] | None = None,
) -> Path:
    fake_bin = Path("/usr/local/bin/lychee")
    payload = json.dumps({"fail_map": fail_map or {}})
    process_fake.answer(str(fake_bin), ProcessAnswer(returncode=0, stdout=payload))
    return fake_bin


def _route_workflows(
    github_api: GitHubApiFake,
    files: dict[str, str],
) -> None:
    listing = [
        {"name": name, "path": f".github/workflows/{name}", "type": "file"} for name in files
    ]
    github_api.route("GET", f"/repos/{REPO}/contents/.github/workflows", github_json(listing))
    for name, content in files.items():
        encoded = base64.b64encode(content.encode("utf-8")).decode("ascii")
        github_api.route(
            "GET",
            f"/repos/{REPO}/contents/.github/workflows/{name}",
            github_json({"type": "file", "name": name, "encoding": "base64", "content": encoded}),
        )


def _route_clean_site(
    github_api: GitHubApiFake,
    *,
    live_commit: str | None = "aaa1111",
    last_modified: str | None = None,
    sitemap_xml: str
    | None = f'<?xml version="1.0"?><urlset><url><loc>{SITE_URL}</loc></url></urlset>',
    home_links: list[str] | None = None,
) -> None:
    meta = f'<meta name="devops-build-commit" content="{live_commit}">' if live_commit else ""
    anchors = "".join(f'<a href="{href}">link</a>' for href in (home_links or []))
    html = f"<html><head>{meta}</head><body>{anchors}</body></html>"
    headers = {"Last-Modified": last_modified} if last_modified else {}
    github_api.route("GET", SITE_URL, httpx2.Response(200, headers=headers, text=html))
    if sitemap_xml is None:
        github_api.route("GET", f"{SITE_URL}sitemap.xml", httpx2.Response(404, text="not found"))
    else:
        github_api.route(
            "GET",
            f"{SITE_URL}sitemap.xml",
            httpx2.Response(200, text=sitemap_xml),
        )


def test_pages_health_mode_defaults_to_plan() -> None:
    """Verify `roadmap.pages_health.mode` exists on RoadmapConfig and defaults to `plan` (#5154)."""
    config = RoadmapConfig()

    assert config.pages_health.mode == "plan"


def test_legacy_build_with_deploy_workflow_reports_deploy_paths_and_reads_both_histories(
    github_api: GitHubApiFake,
    process_fake: ProcessFake,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Legacy Pages + actions/deploy-pages workflow emits `pages:deploy-paths` and reads both histories."""
    assert pages_health_module is not None
    _allow_lychee(process_fake)
    github_api.route(
        "GET",
        f"/repos/{REPO}/pages",
        github_json(
            {
                "status": "built",
                "html_url": SITE_URL,
                "build_type": "legacy",
                "source": {"branch": "main", "path": "/docs"},
            }
        ),
    )
    _route_workflows(
        github_api,
        {
            "pages.yml": (
                "on:\n  push:\n    paths:\n      - 'docs/**'\n"
                "jobs:\n  deploy:\n    steps:\n      - uses: actions/deploy-pages@v4\n"
            )
        },
    )
    github_api.route("GET", f"/repos/{REPO}/pages/builds", github_json([{"status": "built"}]))
    github_api.route(
        "GET",
        f"/repos/{REPO}/actions/workflows/pages.yml/runs?per_page=1",
        github_json({"workflow_runs": [{"conclusion": "success", "status": "completed"}]}),
    )
    commit_iso = (NOW - timedelta(hours=1)).isoformat()
    github_api.route(
        "GET",
        f"/repos/{REPO}/commits?path=docs&per_page=5",
        github_json([{"sha": "aaa1111", "commit": {"committer": {"date": commit_iso}}}]),
    )
    _route_clean_site(github_api, live_commit="aaa1111")

    result = pages_health_module.run_pages_health(REPO, mode="plan", now=NOW)
    keys = [group.key for group in result.groups]
    deploy_group = result.groups[0]

    assert keys == ["pages:deploy-paths"]
    assert "GitHub Actions" in deploy_group.findings[0].proposed_fix
    assert any(req.endswith(f"/repos/{REPO}/pages/builds") for req in github_api.requested)
    assert any(
        req.endswith(f"/repos/{REPO}/actions/workflows/pages.yml/runs?per_page=1")
        for req in github_api.requested
    )
    assert not any(
        req.startswith("PATCH ") and req.endswith(f"/repos/{REPO}/pages")
        for req in github_api.requested
    )


def test_workflow_build_skips_deploy_paths_and_pages_builds_and_discovers_site_yml(
    github_api: GitHubApiFake,
    process_fake: ProcessFake,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Workflow-built Pages discovers arbitrary deploy workflows such as site.yml and skips pages/builds."""
    assert pages_health_module is not None
    _allow_lychee(process_fake)
    github_api.route(
        "GET",
        f"/repos/{REPO}/pages",
        github_json({"status": "built", "html_url": SITE_URL, "build_type": "workflow"}),
    )
    _route_workflows(
        github_api,
        {
            "site.yml": (
                "on:\n  push:\n    paths:\n      - 'site/**'\n"
                "jobs:\n  deploy:\n    steps:\n      - uses: actions/deploy-pages@v4\n"
            )
        },
    )
    github_api.route(
        "GET",
        f"/repos/{REPO}/actions/workflows/site.yml/runs?per_page=1",
        github_json({"workflow_runs": [{"conclusion": "success", "status": "completed"}]}),
    )
    commit_iso = (NOW - timedelta(hours=1)).isoformat()
    github_api.route(
        "GET",
        f"/repos/{REPO}/commits?path=site&per_page=5",
        github_json([{"sha": "aaa1111", "commit": {"committer": {"date": commit_iso}}}]),
    )
    _route_clean_site(github_api, live_commit="aaa1111")

    result = pages_health_module.run_pages_health(REPO, mode="plan", now=NOW)
    targets = [req.target for req in result.requests]

    assert result.groups == ()
    assert any(t == f"repos/{REPO}/actions/workflows/site.yml/runs" for t in targets)
    assert not any(t.endswith("pages/builds") for t in targets)


def test_legacy_only_build_reads_pages_builds_and_uses_source_path(
    github_api: GitHubApiFake,
    process_fake: ProcessFake,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Legacy site with no deploy workflow reads pages/builds, skips workflow runs, and checks source.path."""
    assert pages_health_module is not None
    _allow_lychee(process_fake)
    github_api.route(
        "GET",
        f"/repos/{REPO}/pages",
        github_json(
            {
                "status": "built",
                "html_url": SITE_URL,
                "build_type": "legacy",
                "source": {"branch": "main", "path": "/docs"},
            }
        ),
    )
    _route_workflows(github_api, {"ci.yml": "on:\n  push:\njobs:\n  test:\n    runs-on: ubuntu\n"})
    github_api.route("GET", f"/repos/{REPO}/pages/builds", github_json([{"status": "built"}]))
    old_iso = (NOW - timedelta(hours=26)).isoformat()
    new_iso = (NOW - timedelta(hours=1)).isoformat()
    github_api.route(
        "GET",
        f"/repos/{REPO}/commits?sha=main&path=docs&per_page=5",
        github_json([{"sha": "newsha1", "commit": {"committer": {"date": new_iso}}}]),
    )
    github_api.route(
        "GET",
        f"/repos/{REPO}/commits/oldsha1",
        github_json({"sha": "oldsha1", "commit": {"committer": {"date": old_iso}}}),
    )
    _route_clean_site(github_api, live_commit="oldsha1")

    result = pages_health_module.run_pages_health(REPO, mode="plan", now=NOW)
    targets = [req.target for req in result.requests]

    assert [group.key for group in result.groups] == ["pages:deploy"]
    detail = result.groups[0].findings[0].text
    assert "oldsha1" in detail
    assert "newsha1" in detail
    assert f"repos/{REPO}/pages/builds" in targets
    assert not any("actions/workflows" in t for t in targets)


_CALLER_WORKFLOW = (
    "on:\n  push:\n    paths:\n      - 'site/**'\n"
    "jobs:\n  deploy:\n    permissions:\n      pages: write\n      id-token: write\n"
    "    uses: dan-petty/github-workflows/.github/workflows/pages.yml@abc1234\n"
)


def test_caller_workflow_with_a_path_filter_gives_no_stale_finding(
    github_api: GitHubApiFake,
    process_fake: ProcessFake,
) -> None:
    """A caller workflow with `pages: write` counts as a deploy workflow, so the path filter of
    the workflow selects the site commits and the `source` field of the Pages settings has no
    effect with `build_type: workflow` (#12388)."""
    assert pages_health_module is not None
    _allow_lychee(process_fake)
    github_api.route(
        "GET",
        f"/repos/{REPO}/pages",
        github_json(
            {
                "status": "built",
                "html_url": SITE_URL,
                "build_type": "workflow",
                "source": {"branch": "main", "path": "/"},
            }
        ),
    )
    _route_workflows(github_api, {"pages.yml": _CALLER_WORKFLOW})
    github_api.route(
        "GET",
        f"/repos/{REPO}/actions/workflows/pages.yml/runs?per_page=1",
        github_json({"workflow_runs": [{"conclusion": "success", "status": "completed"}]}),
    )
    old_iso = (NOW - timedelta(hours=30)).isoformat()
    main_iso = (NOW - timedelta(hours=1)).isoformat()
    github_api.route(
        "GET",
        f"/repos/{REPO}/commits?path=site&per_page=5",
        github_json([{"sha": "oldsha1", "commit": {"committer": {"date": old_iso}}}]),
    )
    github_api.route(
        "GET",
        f"/repos/{REPO}/commits?sha=main&per_page=5",
        github_json([{"sha": "main111", "commit": {"committer": {"date": main_iso}}}]),
    )
    github_api.route(
        "GET",
        f"/repos/{REPO}/commits/oldsha1",
        github_json({"sha": "oldsha1", "commit": {"committer": {"date": old_iso}}}),
    )
    _route_clean_site(github_api, live_commit="oldsha1")

    result = pages_health_module.run_pages_health(REPO, mode="plan", now=NOW)

    assert result.groups == ()


def test_caller_workflow_with_a_new_site_commit_gives_a_stale_finding(
    github_api: GitHubApiFake,
    process_fake: ProcessFake,
) -> None:
    """The stale check compares the live build with the newest commit of the path filter of a
    caller workflow with a top-level `permissions: pages: write` (#12388)."""
    assert pages_health_module is not None
    _allow_lychee(process_fake)
    github_api.route(
        "GET",
        f"/repos/{REPO}/pages",
        github_json({"status": "built", "html_url": SITE_URL, "build_type": "workflow"}),
    )
    _route_workflows(
        github_api,
        {
            "pages.yml": (
                "permissions:\n  pages: write\non:\n  push:\n    paths:\n      - 'site/**'\n"
                "jobs:\n  deploy:\n    uses: dan-petty/github-workflows/.github/workflows/"
                "pages.yml@abc1234\n"
            )
        },
    )
    github_api.route(
        "GET",
        f"/repos/{REPO}/actions/workflows/pages.yml/runs?per_page=1",
        github_json({"workflow_runs": [{"conclusion": "success", "status": "completed"}]}),
    )
    site_iso = (NOW - timedelta(hours=4)).isoformat()
    old_iso = (NOW - timedelta(hours=30)).isoformat()
    github_api.route(
        "GET",
        f"/repos/{REPO}/commits?path=site&per_page=5",
        github_json([{"sha": "newsha1", "commit": {"committer": {"date": site_iso}}}]),
    )
    github_api.route(
        "GET",
        f"/repos/{REPO}/commits/oldsha1",
        github_json({"sha": "oldsha1", "commit": {"committer": {"date": old_iso}}}),
    )
    _route_clean_site(github_api, live_commit="oldsha1")

    result = pages_health_module.run_pages_health(REPO, mode="plan", now=NOW)

    assert [group.key for group in result.groups] == ["pages:deploy"]
    assert [finding.rule for finding in result.groups[0].findings] == ["stale-pages-deploy"]


def test_a_failed_run_of_a_caller_workflow_gives_a_finding(
    github_api: GitHubApiFake,
    process_fake: ProcessFake,
) -> None:
    """The latest run of a recognised caller workflow gives a `failed-deploy-workflow` finding
    when it failed (#12388)."""
    assert pages_health_module is not None
    _allow_lychee(process_fake)
    github_api.route(
        "GET",
        f"/repos/{REPO}/pages",
        github_json({"status": "built", "html_url": SITE_URL, "build_type": "workflow"}),
    )
    _route_workflows(github_api, {"pages.yml": _CALLER_WORKFLOW})
    github_api.route(
        "GET",
        f"/repos/{REPO}/actions/workflows/pages.yml/runs?per_page=1",
        github_json({"workflow_runs": [{"conclusion": "failure", "status": "completed"}]}),
    )
    github_api.route(
        "GET",
        f"/repos/{REPO}/commits?path=site&per_page=5",
        github_json([]),
    )
    _route_clean_site(github_api, live_commit="oldsha1")

    result = pages_health_module.run_pages_health(REPO, mode="plan", now=NOW)

    assert [group.key for group in result.groups] == ["pages:deploy"]
    finding = result.groups[0].findings[0]
    assert (finding.rule, finding.location) == (
        "failed-deploy-workflow",
        ".github/workflows/pages.yml",
    )


def test_workflow_build_type_without_a_deploy_workflow_gives_no_stale_finding(
    github_api: GitHubApiFake,
    process_fake: ProcessFake,
) -> None:
    """With `build_type: workflow` and no recognised deploy workflow, the `source` field of the
    Pages settings selects no commits and gives no stale finding (#12388)."""
    assert pages_health_module is not None
    _allow_lychee(process_fake)
    github_api.route(
        "GET",
        f"/repos/{REPO}/pages",
        github_json(
            {
                "status": "built",
                "html_url": SITE_URL,
                "build_type": "workflow",
                "source": {"branch": "main", "path": "/"},
            }
        ),
    )
    _route_workflows(github_api, {"ci.yml": "on:\n  push:\njobs:\n  test:\n    runs-on: ubuntu\n"})
    main_iso = (NOW - timedelta(hours=1)).isoformat()
    old_iso = (NOW - timedelta(hours=30)).isoformat()
    github_api.route(
        "GET",
        f"/repos/{REPO}/commits?sha=main&per_page=5",
        github_json([{"sha": "main111", "commit": {"committer": {"date": main_iso}}}]),
    )
    github_api.route(
        "GET",
        f"/repos/{REPO}/commits/oldsha1",
        github_json({"sha": "oldsha1", "commit": {"committer": {"date": old_iso}}}),
    )
    _route_clean_site(github_api, live_commit="oldsha1")

    result = pages_health_module.run_pages_health(REPO, mode="plan", now=NOW)

    assert result.groups == ()
    assert not any("/commits" in request.target for request in result.requests)


def test_failed_run_and_last_modified_fallback_detect_pages_deploy(
    github_api: GitHubApiFake,
    process_fake: ProcessFake,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Failed deploy conclusion and >24 h stale Last-Modified fallback each produce `pages:deploy`."""
    assert pages_health_module is not None
    _allow_lychee(process_fake)
    github_api.route(
        "GET",
        f"/repos/{REPO}/pages",
        github_json({"status": "built", "html_url": SITE_URL, "build_type": "workflow"}),
    )
    _route_workflows(
        github_api,
        {
            "pages.yml": (
                "on:\n  push:\n    paths:\n      - 'docs/**'\n"
                "jobs:\n  deploy:\n    steps:\n      - uses: actions/deploy-pages@v4\n"
            )
        },
    )
    github_api.route(
        "GET",
        f"/repos/{REPO}/actions/workflows/pages.yml/runs?per_page=1",
        github_json({"workflow_runs": [{"conclusion": "failure", "status": "completed"}]}),
    )
    new_iso = (NOW - timedelta(hours=1)).isoformat()
    github_api.route(
        "GET",
        f"/repos/{REPO}/commits?path=docs&per_page=5",
        github_json([{"sha": "newsha2", "commit": {"committer": {"date": new_iso}}}]),
    )
    stale_http_date = "Sat, 28 Nov 2026 10:00:00 GMT"
    _route_clean_site(github_api, live_commit=None, last_modified=stale_http_date)

    result = pages_health_module.run_pages_health(REPO, mode="plan", now=NOW)

    assert [group.key for group in result.groups] == ["pages:deploy"]
    assert len(result.groups[0].findings) == 2


@pytest.mark.parametrize(
    "sitemap",
    [
        httpx2.Response(404, text="not found"),
        httpx2.ConnectError,
        httpx2.Response(
            200, text="<urlset><url><loc>https://external.example.com/page</loc></url></urlset>"
        ),
    ],
    ids=["sitemap-404", "sitemap-unread", "sitemap-with-no-internal-url"],
)
def test_with_no_sitemap_page_lychee_checks_the_links_of_the_home_page(
    github_api: GitHubApiFake,
    process_fake: ProcessFake,
    sitemap: httpx2.Response | type[httpx2.TransportError],
) -> None:
    """When `sitemap.xml` answers 404, cannot be read or holds no internal URL, the home page is
    the one lychee input. lychee checks its links: lychee 0.24 exits 1 with no report when an
    input answers 404, so a link of the home page is never an input. lychee puts the internal 404
    in `error_map` and exits 2, and the external link in `excluded_map` (#8889)."""
    assert pages_health_module is not None
    report = {
        "error_map": {
            SITE_URL: [
                {
                    "url": f"{SITE_URL}guide/missing.html",
                    "status": {"text": "Rejected status code: 404 Not Found", "code": 404},
                }
            ]
        },
        "excluded_map": {
            SITE_URL: [{"url": "https://external.example.com/gone", "status": {"text": "Excluded"}}]
        },
    }
    process_fake.answer(
        "/usr/local/bin/lychee", ProcessAnswer(returncode=2, stdout=json.dumps(report))
    )
    github_api.route(
        "GET",
        f"/repos/{REPO}/pages",
        github_json({"status": "built", "html_url": SITE_URL, "build_type": "workflow"}),
    )
    _route_workflows(github_api, {})
    _route_clean_site(
        github_api,
        live_commit=None,
        home_links=["guide/missing.html", "https://external.example.com/gone"],
    )
    github_api.route("GET", f"{SITE_URL}sitemap.xml", sitemap)

    result = pages_health_module.run_pages_health(REPO, mode="plan", now=NOW)
    (call,) = [call for call in process_fake.calls if call.argv[0].endswith("lychee")]

    assert (
        [group.key for group in result.groups],
        call.argv[call.argv.index("--max-retries") + 2 :],
    ) == (["/repo/guide/missing.html"], (SITE_URL,))


def _route_site_with_sitemap(github_api: GitHubApiFake) -> None:
    """A workflow-built site with no deploy workflow and a sitemap of two pages."""
    github_api.route(
        "GET",
        f"/repos/{REPO}/pages",
        github_json({"status": "built", "html_url": SITE_URL, "build_type": "workflow"}),
    )
    _route_workflows(github_api, {})
    _route_clean_site(
        github_api,
        live_commit=None,
        sitemap_xml=(
            f"<urlset><url><loc>{SITE_URL}</loc></url>"
            f"<url><loc>{SITE_URL}CHANGELOG/</loc></url></urlset>"
        ),
    )


def _lychee_option(argv: tuple[str, ...], option: str) -> str:
    """The value that follows `option` in the lychee argv."""
    return argv[argv.index(option) + 1]


def test_lychee_checks_only_the_links_of_the_site_host_with_the_limits_of_the_step(
    github_api: GitHubApiFake,
    process_fake: ProcessFake,
) -> None:
    """The step keeps only internal 404s, so lychee checks only the links of the site host: the
    `--include` pattern wins over `--exclude .*`, which excludes every other link. The request
    timeout, the retries and the time limit of the run come from the constants (#8889)."""
    from devops_cli.config.constants import (
        CONST_ROADMAP_PAGES_HEALTH_LYCHEE_MAX_RETRIES,
        CONST_ROADMAP_PAGES_HEALTH_LYCHEE_RUN_TIMEOUT_SECONDS,
        CONST_ROADMAP_PAGES_HEALTH_LYCHEE_TIMEOUT_SECONDS,
    )

    assert pages_health_module is not None
    _allow_lychee(process_fake)
    _route_site_with_sitemap(github_api)

    pages_health_module.run_pages_health(REPO, mode="plan", now=NOW)
    (call,) = [call for call in process_fake.calls if call.argv[0].endswith("lychee")]

    assert (
        _lychee_option(call.argv, "--exclude"),
        _lychee_option(call.argv, "--timeout"),
        _lychee_option(call.argv, "--max-retries"),
        call.timeout,
        call.argv[-2:],
    ) == (
        ".*",
        str(CONST_ROADMAP_PAGES_HEALTH_LYCHEE_TIMEOUT_SECONDS),
        str(CONST_ROADMAP_PAGES_HEALTH_LYCHEE_MAX_RETRIES),
        CONST_ROADMAP_PAGES_HEALTH_LYCHEE_RUN_TIMEOUT_SECONDS,
        (SITE_URL, f"{SITE_URL}CHANGELOG/"),
    )


@pytest.mark.parametrize(
    ("url", "checked"),
    [
        (f"{SITE_URL}guide/missing/", True),
        ("https://octo.github.io/other-repo/", True),
        ("https://octo.github.io", True),
        ("https://github.com/octo/repo/issues/404", False),
        ("http://octo.github.io/repo/", False),
        ("https://octo.github.io.example.com/repo/", False),
        ("https://octo.github.io:8443/repo/", False),
        ("mailto:someone@example.com", False),
    ],
)
def test_the_lychee_scope_matches_the_urls_that_the_step_counts_as_internal(
    github_api: GitHubApiFake,
    process_fake: ProcessFake,
    url: str,
    checked: bool,
) -> None:
    """The `--include` pattern matches a URL exactly when `_is_internal_url` counts it as a link
    of the site: the same scheme and host. lychee does not check another link (#8889)."""
    assert pages_health_module is not None
    _allow_lychee(process_fake)
    _route_site_with_sitemap(github_api)

    pages_health_module.run_pages_health(REPO, mode="plan", now=NOW)
    (call,) = [call for call in process_fake.calls if call.argv[0].endswith("lychee")]
    pattern = _lychee_option(call.argv, "--include")

    assert (
        re.search(pattern, url) is not None,
        pages_health_module._is_internal_url(url, SITE_URL),
    ) == (checked, checked)


def test_an_internal_404_of_the_lychee_report_is_a_finding_and_an_excluded_link_is_not(
    github_api: GitHubApiFake,
    process_fake: ProcessFake,
) -> None:
    """lychee 0.24 puts a 404 in `error_map` and a link out of the scope in `excluded_map`. The
    internal 404 gives one group, and the excluded external link gives none (#8889)."""
    assert pages_health_module is not None
    report = {
        "error_map": {
            f"{SITE_URL}CHANGELOG/": [
                {
                    "url": f"{SITE_URL}guide/missing/",
                    "status": {"text": "Rejected status code: 404 Not Found", "code": 404},
                }
            ]
        },
        "excluded_map": {
            f"{SITE_URL}CHANGELOG/": [
                {"url": "https://github.com/octo/repo/issues/404", "status": {"text": "Excluded"}}
            ]
        },
    }
    process_fake.answer(
        "/usr/local/bin/lychee", ProcessAnswer(returncode=2, stdout=json.dumps(report))
    )
    _route_site_with_sitemap(github_api)

    result = pages_health_module.run_pages_health(REPO, mode="plan", now=NOW)
    (call,) = [call for call in process_fake.calls if call.argv[0].endswith("lychee")]

    assert (
        [group.key for group in result.groups],
        re.search(_lychee_option(call.argv, "--include"), f"{SITE_URL}guide/missing/") is not None,
        re.search(
            _lychee_option(call.argv, "--include"), "https://github.com/octo/repo/issues/404"
        ),
    ) == (["/repo/guide/missing/"], True, None)


def test_a_lychee_run_past_its_time_limit_raises_a_tool_error_with_masked_output(
    github_api: GitHubApiFake,
    process_fake: ProcessFake,
) -> None:
    """A lychee run that does not end in its time limit stops the step with a `ToolExecutionError`
    that names lychee, the limit and the masked end of its output, not an unexpected error
    (#8889)."""
    from devops_cli.config.constants import CONST_ROADMAP_PAGES_HEALTH_LYCHEE_RUN_TIMEOUT_SECONDS
    from devops_cli.exceptions.tools import ToolExecutionError

    assert pages_health_module is not None
    password = "Zq7xLm2Pv9Rt4Kw8"
    process_fake.answer(
        "/usr/local/bin/lychee",
        ProcessAnswer(
            side_effect=subprocess.TimeoutExpired(
                cmd=["lychee"],
                timeout=CONST_ROADMAP_PAGES_HEALTH_LYCHEE_RUN_TIMEOUT_SECONDS,
                stderr=f"[WARN] https://user:{password}@example.com/repo is slow".encode(),
            )
        ),
    )
    _route_site_with_sitemap(github_api)

    with pytest.raises(ToolExecutionError) as caught:
        pages_health_module.run_pages_health(REPO, mode="plan", now=NOW)

    message = str(caught.value)
    assert (
        caught.value.details.get("tool_name"),
        message.startswith(
            f"lychee did not finish in {CONST_ROADMAP_PAGES_HEALTH_LYCHEE_RUN_TIMEOUT_SECONDS:g} s"
        ),
        "is slow" in message,
        password in message,
    ) == ("lychee", True, True, False)


@pytest.mark.parametrize("returncode", [1, 3])
def test_a_lychee_exit_code_of_a_run_error_raises_a_tool_error_with_masked_output(
    github_api: GitHubApiFake,
    process_fake: ProcessFake,
    returncode: int,
) -> None:
    """lychee 0.24 exits 0 when no link fails and 2 when a link fails, with the JSON report on
    stdout. It exits 1 or 3 with no report when an input or its configuration is bad, for example
    a sitemap page that answers 404. The step stops with a `ToolExecutionError` that names lychee,
    the exit code and the masked end of its stderr, and does not report zero findings (#8889)."""
    from devops_cli.exceptions.tools import ToolExecutionError

    assert pages_health_module is not None
    password = "Zq7xLm2Pv9Rt4Kw8"
    process_fake.answer(
        "/usr/local/bin/lychee",
        ProcessAnswer(
            returncode=returncode,
            stdout="",
            stderr=(
                f"Error: Cannot read input content from URL https://user:{password}@example.com/"
                ": status code 404 Not Found"
            ),
        ),
    )
    _route_site_with_sitemap(github_api)

    with pytest.raises(ToolExecutionError) as caught:
        pages_health_module.run_pages_health(REPO, mode="plan", now=NOW)

    message = str(caught.value)
    assert (
        caught.value.details.get("tool_name"),
        message.startswith(f"lychee failed (exit code {returncode})"),
        "status code 404 Not Found" in message,
        password in message,
    ) == ("lychee", True, True, False)


@pytest.mark.parametrize(
    ("returncode", "stdout", "what"),
    [
        (0, "", "printed no JSON"),
        (0, "not-json", "printed no JSON"),
        (2, "[]", "printed JSON that is no object"),
    ],
)
def test_a_lychee_report_that_is_no_json_object_raises_a_tool_error(
    github_api: GitHubApiFake,
    process_fake: ProcessFake,
    returncode: int,
    stdout: str,
    what: str,
) -> None:
    """With exit code 0 or 2, lychee 0.24 prints its report as a JSON object. Other output is an
    error of lychee and not a report with no findings (#8889)."""
    from devops_cli.exceptions.tools import ToolExecutionError

    assert pages_health_module is not None
    process_fake.answer(
        "/usr/local/bin/lychee", ProcessAnswer(returncode=returncode, stdout=stdout)
    )
    _route_site_with_sitemap(github_api)

    with pytest.raises(ToolExecutionError) as caught:
        pages_health_module.run_pages_health(REPO, mode="plan", now=NOW)

    assert (
        caught.value.details.get("tool_name"),
        str(caught.value).startswith(f"lychee {what} (exit code {returncode})"),
    ) == ("lychee", True)


def test_missing_pages_site_returns_no_groups(github_api: GitHubApiFake) -> None:
    """GET /repos/{owner}/{repo}/pages answering 404 yields 0 groups cleanly."""
    assert pages_health_module is not None
    github_api.route(
        "GET", f"/repos/{REPO}/pages", github_json({"message": "Not Found"}, status=404)
    )

    result = pages_health_module.run_pages_health(REPO, mode="plan", now=NOW)

    assert result.groups == ()


def test_modes_off_plan_on_and_dry_run_behave_as_specified(
    github_api: GitHubApiFake,
    process_fake: ProcessFake,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """`off` and `dry_run` send 0 requests; `plan` sends 0 writes; `on` files through intake."""
    assert pages_health_module is not None

    off_res = pages_health_module.run_pages_health(REPO, mode="off", now=NOW)
    assert off_res.groups == ()
    assert github_api.requested == []

    dry_res = pages_health_module.run_pages_health(REPO, mode="plan", dry_run=True, now=NOW)
    assert dry_res.dry_run is True
    assert len(dry_res.requests) > 0
    assert github_api.requested == []

    _allow_lychee(
        process_fake,
        fail_map={SITE_URL: [{"url": f"{SITE_URL}broken.html", "status": {"code": 404}}]},
    )
    github_api.route(
        "GET",
        f"/repos/{REPO}/pages",
        github_json({"status": "built", "html_url": SITE_URL, "build_type": "workflow"}),
    )
    _route_workflows(
        github_api,
        {
            "pages.yml": (
                "on:\n  push:\n    paths:\n      - 'docs/**'\n"
                "jobs:\n  deploy:\n    steps:\n      - uses: actions/deploy-pages@v4\n"
            )
        },
    )
    github_api.route(
        "GET",
        f"/repos/{REPO}/actions/workflows/pages.yml/runs?per_page=1",
        github_json({"workflow_runs": [{"conclusion": "success", "status": "completed"}]}),
    )
    commit_iso = (NOW - timedelta(hours=1)).isoformat()
    github_api.route(
        "GET",
        f"/repos/{REPO}/commits?path=docs&per_page=5",
        github_json([{"sha": "aaa1111", "commit": {"committer": {"date": commit_iso}}}]),
    )
    _route_clean_site(github_api, live_commit="aaa1111")

    filed: list[NewCandidate] = []

    def fake_filer(candidate: NewCandidate) -> int:
        filed.append(candidate)
        return 999

    plan_res = pages_health_module.run_pages_health(
        REPO, mode="plan", confirm=True, filer=fake_filer, now=NOW
    )
    assert filed == []
    assert plan_res.plan is not None
    assert plan_res.plan.filed == ()

    on_res = pages_health_module.run_pages_health(
        REPO, mode="on", confirm=True, filer=fake_filer, now=NOW
    )
    assert len(filed) == 1
    assert on_res.plan is not None
    assert on_res.plan.filed[0][1] == 999


def test_missing_lychee_raises_dependency_error_naming_lychee(
    github_api: GitHubApiFake,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """When `lychee` is absent from PATH, the step raises DependencyError naming `lychee`."""
    assert pages_health_module is not None
    monkeypatch.setenv("PATH", str(tmp_path))
    github_api.route(
        "GET",
        f"/repos/{REPO}/pages",
        github_json({"status": "built", "html_url": SITE_URL, "build_type": "workflow"}),
    )
    _route_workflows(github_api, {})
    _route_clean_site(github_api, live_commit=None)

    with pytest.raises(DependencyError) as raised:
        pages_health_module.run_pages_health(REPO, mode="plan", now=NOW)

    assert "lychee" in str(raised.value).lower()


def test_dry_run_off_and_edge_payloads_produce_expected_results(
    github_api: GitHubApiFake,
    process_fake: ProcessFake,
) -> None:
    """Verify dry-run mode=off, malformed workflow/lychee payloads, and Last-Modified fallback (#5154)."""
    assert pages_health_module is not None

    off_dry = pages_health_module.dry_run_pages_health(REPO, mode="off")
    assert off_dry.dry_run is True
    assert "mode=off" in off_dry.result_line

    # Route non-array/empty workflows, invalid YAML, non-YAML file, and Last-Modified fallback
    github_api.route(
        "GET",
        f"/repos/{REPO}/pages",
        github_json({"status": "built", "html_url": SITE_URL, "build_type": "workflow"}),
    )
    github_api.route(
        "GET",
        f"/repos/{REPO}/contents/.github/workflows",
        github_json(
            [
                {"name": "README.md", "path": ".github/workflows/README.md", "type": "file"},
                {"name": "subdir", "path": ".github/workflows/subdir", "type": "dir"},
                {"name": "broken.yml", "path": ".github/workflows/broken.yml", "type": "file"},
                {"name": "pages.yml", "path": ".github/workflows/pages.yml", "type": "file"},
            ]
        ),
    )
    broken_b64 = base64.b64encode(b"::: [invalid yaml").decode("ascii")
    pages_b64 = base64.b64encode(
        b"jobs:\n  deploy:\n    steps:\n      - uses: actions/deploy-pages@v4\n"
    ).decode("ascii")
    github_api.route(
        "GET",
        f"/repos/{REPO}/contents/.github/workflows/broken.yml",
        github_json({"encoding": "base64", "content": broken_b64}),
    )
    github_api.route(
        "GET",
        f"/repos/{REPO}/contents/.github/workflows/pages.yml",
        github_json({"encoding": "base64", "content": pages_b64}),
    )
    github_api.route(
        "GET",
        f"/repos/{REPO}/actions/workflows/pages.yml/runs?per_page=1",
        github_json({"message": "Not Found"}, status=404),
    )
    last_mod_str = "Sun, 29 Nov 2026 11:30:00 GMT"
    github_api.route(
        "GET",
        SITE_URL,
        httpx2.Response(
            200,
            headers={"Last-Modified": last_mod_str},
            text="<html><head></head><body><a href='docs/page.html'>Page</a></body></html>",
        ),
    )
    github_api.route("GET", f"{SITE_URL}sitemap.xml", httpx2.Response(404, text=""))
    _allow_lychee(
        process_fake,
        fail_map={
            SITE_URL: [
                {"url": f"{SITE_URL}docs/page.html", "status": {"code": 500}},
                {"url": "https://other.example.com/404", "status": {"code": 404}},
                "not-a-dict",
            ]
        },
    )

    result = pages_health_module.run_pages_health(REPO, mode="plan", now=NOW)
    assert result.groups == ()


def test_legacy_build_passing_and_http_error_return_no_groups(
    github_api: GitHubApiFake,
    process_fake: ProcessFake,
) -> None:
    """Verify passing legacy build and HTTP 502 homepage yield no false findings (#5154)."""
    assert pages_health_module is not None

    github_api.route(
        "GET",
        f"/repos/{REPO}/pages",
        github_json({"status": "built", "html_url": SITE_URL, "build_type": "legacy"}),
    )
    _route_workflows(github_api, {})
    github_api.route(
        "GET",
        f"/repos/{REPO}/pages/builds",
        github_json([{"status": "built", "conclusion": "success"}]),
    )
    github_api.route(
        "GET",
        SITE_URL,
        httpx2.Response(502, text="Bad Gateway"),
    )
    github_api.route("GET", f"{SITE_URL}sitemap.xml", httpx2.Response(404, text=""))
    _allow_lychee(process_fake, fail_map=None)

    res_502 = pages_health_module.run_pages_health(REPO, mode="plan", now=NOW)
    assert res_502.groups == ()


def test_direct_commit_lookup_flags_stale_deploy(
    github_api: GitHubApiFake,
    process_fake: ProcessFake,
) -> None:
    """Verify direct `/commits/{sha}` lookup flags a stale live build (>24h old) (#5154)."""
    assert pages_health_module is not None

    github_api.route(
        "GET",
        f"/repos/{REPO}/pages",
        github_json({"status": "built", "html_url": SITE_URL, "build_type": "workflow"}),
    )
    _route_workflows(
        github_api,
        {
            "pages.yml": (
                "on:\n  push:\n    paths:\n      - 'docs/**'\n"
                "jobs:\n  deploy:\n    steps:\n      - uses: actions/deploy-pages@v4\n"
            )
        },
    )
    github_api.route(
        "GET",
        f"/repos/{REPO}/actions/workflows/pages.yml/runs?per_page=1",
        github_json({"workflow_runs": []}),
    )
    old_iso = (NOW - timedelta(hours=36)).isoformat()
    recent_iso = (NOW - timedelta(hours=1)).isoformat()
    github_api.route(
        "GET",
        f"/repos/{REPO}/commits?path=docs&per_page=5",
        github_json([{"sha": "new1111", "commit": {"committer": {"date": recent_iso}}}]),
    )
    github_api.route(
        "GET",
        f"/repos/{REPO}/commits/old2222",
        github_json({"sha": "old2222", "commit": {"author": {"date": old_iso}}}),
    )
    _route_clean_site(github_api, live_commit="old2222")
    _allow_lychee(process_fake, fail_map=None)

    res_stale = pages_health_module.run_pages_health(REPO, mode="plan", now=NOW)
    assert [g.rule for g in res_stale.groups[0].findings] == ["stale-pages-deploy"]


def test_legacy_failure_and_transport_errors(
    github_api: GitHubApiFake,
    process_fake: ProcessFake,
) -> None:
    """Verify legacy Pages build failure, Z-suffix timestamps, and network errors (#5154)."""
    assert pages_health_module is not None

    # 1. Failing legacy Pages build + non-base64 workflow + Z timestamp + no page to give lychee
    github_api.route(
        "GET",
        f"/repos/{REPO}/pages",
        github_json(
            {
                "status": "errored",
                "html_url": SITE_URL,
                "build_type": "legacy",
                "source": {"branch": "gh-pages", "path": "/"},
            }
        ),
    )
    github_api.route(
        "GET",
        f"/repos/{REPO}/contents/.github/workflows",
        github_json([{"name": "plain.yml", "path": ".github/workflows/plain.yml", "type": "file"}]),
    )
    github_api.route(
        "GET",
        f"/repos/{REPO}/contents/.github/workflows/plain.yml",
        github_json({"encoding": "plain", "content": "on: []\n"}),
    )
    github_api.route(
        "GET",
        f"/repos/{REPO}/pages/builds",
        github_json([{"status": "errored", "conclusion": "failure"}]),
    )
    github_api.route(
        "GET",
        f"/repos/{REPO}/commits?sha=gh-pages&per_page=5",
        github_json([{"sha": "z111", "commit": {"committer": {"date": "2026-11-29T10:00:00Z"}}}]),
    )
    github_api.route("GET", SITE_URL, httpx2.ConnectError)
    github_api.route("GET", f"{SITE_URL}sitemap.xml", httpx2.ConnectError)
    _allow_lychee(process_fake)

    res_legacy = pages_health_module.run_pages_health(REPO, mode="plan", now=NOW)
    assert [g.key for g in res_legacy.groups] == ["pages:deploy"]


def test_builds_404_returns_no_groups(
    github_api: GitHubApiFake,
    process_fake: ProcessFake,
) -> None:
    """Verify `/pages/builds` 404 yields no findings (#5154). A lychee report that is not a JSON
    object is an error (#8889): see `test_a_lychee_report_that_is_no_json_object_raises_a_tool_error`."""
    assert pages_health_module is not None

    github_api.route(
        "GET",
        f"/repos/{REPO}/pages",
        github_json(
            {
                "status": "built",
                "html_url": SITE_URL,
                "build_type": "legacy",
                "source": {"branch": "gh-pages", "path": "/"},
            }
        ),
    )
    _route_workflows(github_api, {})
    github_api.route(
        "GET",
        f"/repos/{REPO}/pages/builds",
        github_json({"message": "Not Found"}, status=404),
    )
    github_api.route("GET", f"{SITE_URL}sitemap.xml", httpx2.Response(200, text="<urlset/>"))
    github_api.route(
        "GET",
        SITE_URL,
        httpx2.Response(200, text="<html><body><a href='docs/a.html'>A</a></body></html>"),
    )
    _allow_lychee(process_fake)

    res_list = pages_health_module.run_pages_health(REPO, mode="plan", now=NOW)
    assert res_list.groups == ()
