"""The roadmap step `pages-health`: audit GitHub Pages deploy state and internal 404s (#5154).

A run reads GitHub with a token of `CONST_GITHUB_APP_PAGES_HEALTH_TOKEN_PERMISSIONS`: GitHub
answers the Pages read of a private repository with HTTP 403 unless the token has Pages read
(#8889).

The 404 check gives lychee the pages of the sitemap and keeps only the 404s of internal links.
With no internal sitemap page, it gives lychee the home page, never the links of the home page:
lychee checks the links of an input page, and an input that answers 404 stops lychee with no
report (#8889). lychee checks only the links of the site host: an `--include` pattern of the
scheme and host wins over `--exclude .*`, which excludes every other link (#8889). One page of
the site can hold thousands of github.com links, and with no scope the unauthenticated run did
not end in 30 min.
A lychee run that does not end in `CONST_ROADMAP_PAGES_HEALTH_LYCHEE_RUN_TIMEOUT_SECONDS` stops the
step with a `ToolExecutionError` that names lychee and the masked end of its output. So does a run
with another exit code than 0 or 2, or with output that is not a JSON object: lychee exits 1 with
no report when one input page answers 404, and zero findings from that run would close open
finding issues (#8889).
"""

from __future__ import annotations

import base64
import json
import re
import subprocess
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from email.utils import parsedate_to_datetime
from html.parser import HTMLParser
from typing import Any, Final
from urllib.parse import quote, urlencode, urljoin, urlsplit

import httpx2
import yaml

from devops_cli.config.constants import (
    CONST_GITHUB_APP_PAGES_HEALTH_TOKEN_PERMISSIONS,
    CONST_ROADMAP_PAGES_HEALTH_LYCHEE_MAX_RETRIES,
    CONST_ROADMAP_PAGES_HEALTH_LYCHEE_RUN_TIMEOUT_SECONDS,
    CONST_ROADMAP_PAGES_HEALTH_LYCHEE_TIMEOUT_SECONDS,
)
from devops_cli.config.defaults import RowMode
from devops_cli.config.settings import load_settings
from devops_cli.core.binaries import require_binary
from devops_cli.core.process import run_subprocess, token_permissions_scope
from devops_cli.docs.site import BUILD_COMMIT_META
from devops_cli.dry_run.requests import PlannedRequest
from devops_cli.exceptions.git import GitHubNotFoundError
from devops_cli.exceptions.tools import ToolExecutionError
from devops_cli.github.session import GitHubSession, get_github_session
from devops_cli.http.egress import EgressLevel
from devops_cli.http.entry import http_client
from devops_cli.roadmap.finding_issues import (
    FindingCategory,
    FindingEntry,
    FindingIssueGroup,
    FindingIssuesPlan,
    FindingKind,
    dry_run_finding_issues,
    reconcile_finding_issues,
    render_finding_issues_plan,
)
from devops_cli.roadmap.intake.intake import CandidateOutcome, NewCandidate
from devops_cli.roadmap.request_plan import planned_session_read
from devops_cli.security.sanitizer import mask_secrets

_JOB_NAME: Final[str] = "pages-health"
_CHECK_NAME: Final[str] = "pages_health"
_KEY_DEPLOY_PATHS: Final[str] = "pages:deploy-paths"
_KEY_DEPLOY: Final[str] = "pages:deploy"
_DEPLOY_PAGES_ACTION: Final[str] = "actions/deploy-pages"
_BUILD_TYPE_LEGACY: Final[str] = "legacy"
_FAILED_CONCLUSIONS: Final[frozenset[str]] = frozenset(
    {"failure", "timed_out", "cancelled", "action_required"}
)
_FAILED_STATUSES: Final[frozenset[str]] = frozenset({"errored", "failure", "failed"})
_STALE_THRESHOLD: Final[timedelta] = timedelta(hours=24)
_WORKFLOW_DIR: Final[str] = ".github/workflows"
# The characters of the end of the lychee output that the error of a failed run holds.
_LYCHEE_OUTPUT_TAIL_CHARS: Final[int] = 300
# lychee 0.24 exits 0 when no link fails and 2 when a link fails, with the JSON report on stdout.
# It exits 1 on a bad input or a run error and 3 on a bad configuration file, with no report.
_LYCHEE_REPORT_EXIT_CODES: Final[frozenset[int]] = frozenset({0, 2})


@dataclass(frozen=True)
class _WorkflowInfo:
    name: str
    path: str
    deploys_pages: bool
    push_paths: tuple[str, ...]


@dataclass(frozen=True)
class _LiveSiteSnapshot:
    build_commit: str | None
    last_modified: datetime | None
    internal_links: tuple[str, ...]


@dataclass(frozen=True)
class PagesHealthResult:
    """Output of running or dry-running `pages-health` for one repository."""

    repo: str
    mode: RowMode
    groups: tuple[FindingIssueGroup, ...] = ()
    plan: FindingIssuesPlan | None = None
    requests: tuple[PlannedRequest, ...] = ()
    write_requests: tuple[PlannedRequest, ...] = ()
    dry_run: bool = False
    result_line: str = ""

    def to_json(self) -> str:
        """Render machine-readable step result summary as JSON."""
        payload = {
            "job": _JOB_NAME,
            "repo": self.repo,
            "mode": self.mode,
            "dry_run": self.dry_run,
            "groups": [
                {
                    "key": g.key,
                    "check": g.check,
                    "kind": str(g.normalized_kind()),
                    "category": g.normalized_category().value,
                    "findings_count": len(g.findings),
                }
                for g in self.groups
            ],
            "filed_issues": [number for _, number in (self.plan.filed if self.plan else ())],
            "requests": [{"method": r.method, "target": r.target} for r in self.requests],
            "result_line": self.result_line,
        }
        return json.dumps(payload)


class _HomePageParser(HTMLParser):
    """Extract `devops-build-commit` meta value and anchor hrefs from a live site page."""

    def __init__(self) -> None:
        super().__init__()
        self.build_commit: str | None = None
        self.hrefs: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        values = dict(attrs)
        if tag == "meta" and values.get("name") == BUILD_COMMIT_META:
            content = (values.get("content") or "").strip()
            if content:
                self.build_commit = content
        elif tag == "a":
            href = (values.get("href") or "").strip()
            if href and not href.startswith("#"):
                self.hrefs.append(href)


class _SitemapLocParser(HTMLParser):
    """Extract `<loc>` URLs from `sitemap.xml` without using `xml.etree` on untrusted XML."""

    def __init__(self) -> None:
        super().__init__()
        self._in_loc = False
        self._buf: list[str] = []
        self.urls: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        _ = attrs
        if tag.lower().endswith("loc"):
            self._in_loc = True
            self._buf.clear()

    def handle_data(self, data: str) -> None:
        if self._in_loc:
            self._buf.append(data)

    def handle_endtag(self, tag: str) -> None:
        if self._in_loc and tag.lower().endswith("loc"):
            text = "".join(self._buf).strip()
            if text:
                self.urls.append(text)
            self._in_loc = False
            self._buf.clear()


def _is_internal_url(url: str, site_url: str) -> bool:
    """Whether `url` shares scheme and host with `site_url`."""
    try:
        parsed = urlsplit(url)
        base = urlsplit(site_url)
    except ValueError:
        return False
    return (
        parsed.scheme in ("http", "https")
        and parsed.scheme == base.scheme
        and parsed.netloc.lower() == base.netloc.lower()
    )


def _parse_iso_datetime(value: str | None) -> datetime | None:
    if not value:
        return None
    normalized = value.strip()
    if normalized.endswith("Z"):
        normalized = normalized[:-1] + "+00:00"
    try:
        dt = datetime.fromisoformat(normalized)
    except ValueError:
        return None
    return dt.replace(tzinfo=UTC) if dt.tzinfo is None else dt.astimezone(UTC)


def _parse_http_datetime(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        dt = parsedate_to_datetime(value.strip())
    except TypeError, ValueError:
        return None
    return dt.replace(tzinfo=UTC) if dt.tzinfo is None else dt.astimezone(UTC)


def _commit_timestamp(commit_payload: Any) -> datetime | None:
    if not isinstance(commit_payload, dict):
        return None
    commit_obj = commit_payload.get("commit")
    if not isinstance(commit_obj, dict):
        return None
    for role in ("committer", "author"):
        actor = commit_obj.get(role)
        if isinstance(actor, dict):
            parsed = _parse_iso_datetime(actor.get("date"))
            if parsed is not None:
                return parsed
    return None


def _decode_contents_text(payload: Any) -> str:
    if not isinstance(payload, dict):
        return ""
    raw_content = payload.get("content")
    if not isinstance(raw_content, str):
        return ""
    if payload.get("encoding") == "base64":
        try:
            return base64.b64decode(raw_content).decode("utf-8", errors="replace")
        except ValueError:
            return ""
    return raw_content


def _parse_workflow_document(workflow_text: str) -> dict[Any, Any] | None:
    """The mapping of a workflow file, or `None` when the text is no YAML mapping."""
    try:
        parsed = yaml.safe_load(workflow_text)
    except yaml.YAMLError:
        return None
    return parsed if isinstance(parsed, dict) else None


def _permissions_grant_pages_write(block: Any) -> bool:
    """Whether a `permissions` block grants `pages: write` (#12388)."""
    return isinstance(block, dict) and str(block.get("pages", "")).strip().lower() == "write"


def _grants_pages_write(parsed: dict[Any, Any]) -> bool:
    """Whether the top level or a job of a workflow file grants `pages: write` (#12388). A caller
    workflow must grant that permission to the shared workflow that runs `actions/deploy-pages`."""
    if _permissions_grant_pages_write(parsed.get("permissions")):
        return True
    jobs = parsed.get("jobs")
    if not isinstance(jobs, dict):
        return False
    return any(
        _permissions_grant_pages_write(job.get("permissions"))
        for job in jobs.values()
        if isinstance(job, dict)
    )


def _extract_push_paths(parsed: dict[Any, Any] | None) -> tuple[str, ...]:
    if parsed is None:
        return ()
    # PyYAML parses an unquoted `on:` trigger key as boolean `True`.
    on_block = parsed.get("on") if "on" in parsed else parsed.get(True)
    if not isinstance(on_block, dict):
        return ()
    push_block = on_block.get("push")
    if not isinstance(push_block, dict):
        return ()
    raw_paths = push_block.get("paths")
    if not isinstance(raw_paths, list):
        return ()
    return tuple(str(item).strip() for item in raw_paths if isinstance(item, str) and item.strip())


def _path_query_prefix(pattern: str) -> str:
    stripped = pattern.strip().lstrip("/")
    if not stripped or stripped == ".":
        return ""
    parts: list[str] = []
    for segment in stripped.split("/"):
        if any(ch in segment for ch in "*?[]"):
            break
        parts.append(segment)
    return "/".join(parts)


def _discover_workflows(
    repo: str,
    session: GitHubSession,
    recorded: list[PlannedRequest],
) -> tuple[_WorkflowInfo, ...]:
    dir_path = f"/repos/{repo}/contents/{_WORKFLOW_DIR}"
    recorded.append(planned_session_read(dir_path, f"repos/{repo}/contents/{_WORKFLOW_DIR}"))
    try:
        entries = session.rest("GET", dir_path)
    except GitHubNotFoundError:
        return ()
    if not isinstance(entries, list):
        return ()

    workflows: list[_WorkflowInfo] = []
    for entry in entries:
        if not isinstance(entry, dict) or entry.get("type") != "file":
            continue
        name = str(entry.get("name", ""))
        path = str(entry.get("path") or f"{_WORKFLOW_DIR}/{name}")
        if not name.endswith((".yml", ".yaml")):
            continue
        file_api = f"/repos/{repo}/contents/{quote(path, safe='/')}"
        recorded.append(planned_session_read(file_api, f"repos/{repo}/contents/{path}"))
        try:
            file_payload = session.rest("GET", file_api)
        except GitHubNotFoundError:
            continue
        text = _decode_contents_text(file_payload)
        parsed = _parse_workflow_document(text)
        workflows.append(
            _WorkflowInfo(
                name=name,
                path=path,
                deploys_pages=_DEPLOY_PAGES_ACTION in text
                or (parsed is not None and _grants_pages_write(parsed)),
                push_paths=_extract_push_paths(parsed),
            )
        )
    return tuple(workflows)


def _fetch_live_site(site_url: str, recorded: list[PlannedRequest]) -> _LiveSiteSnapshot:
    if not site_url:
        return _LiveSiteSnapshot(build_commit=None, last_modified=None, internal_links=())
    recorded.append(PlannedRequest(method="GET", target=site_url, argv=("GET", site_url)))
    try:
        with http_client(EgressLevel.PUBLIC) as client:
            resp = client.get(site_url)
    except OSError, httpx2.HTTPError:
        return _LiveSiteSnapshot(build_commit=None, last_modified=None, internal_links=())
    last_modified = _parse_http_datetime(resp.headers.get("Last-Modified"))
    if resp.status_code >= 400:
        return _LiveSiteSnapshot(build_commit=None, last_modified=last_modified, internal_links=())

    parser = _HomePageParser()
    parser.feed(resp.text)
    parser.close()
    internal = tuple(
        dict.fromkeys(
            absolute
            for href in parser.hrefs
            if _is_internal_url((absolute := urljoin(site_url, href)), site_url)
        )
    )
    return _LiveSiteSnapshot(
        build_commit=parser.build_commit,
        last_modified=last_modified,
        internal_links=internal,
    )


def _site_urls_to_check(
    site_url: str,
    home_snapshot: _LiveSiteSnapshot,
    recorded: list[PlannedRequest],
) -> tuple[str, ...]:
    """The input pages of lychee: the internal URLs of `sitemap.xml`. With no such URL, the home
    page is the one input when it has an internal link, so lychee checks the links of the home
    page. A link is never an input: lychee 0.24 exits 1 with no report when an input answers 404
    (#8889)."""
    if not site_url:
        return ()
    home_page = (site_url,) if home_snapshot.internal_links else ()
    sitemap_url = urljoin(site_url.rstrip("/") + "/", "sitemap.xml")
    recorded.append(PlannedRequest(method="GET", target=sitemap_url, argv=("GET", sitemap_url)))
    try:
        with http_client(EgressLevel.PUBLIC) as client:
            resp = client.get(sitemap_url)
    except OSError, httpx2.HTTPError:
        return home_page

    if resp.status_code != 200:
        return home_page
    parser = _SitemapLocParser()
    parser.feed(resp.text)
    parser.close()
    urls = tuple(dict.fromkeys(url for url in parser.urls if _is_internal_url(url, site_url)))
    return urls or home_page


def _check_deploy_paths(
    repo: str,
    build_type: str | None,
    deploy_workflows: Sequence[_WorkflowInfo],
) -> FindingIssueGroup | None:
    if build_type != _BUILD_TYPE_LEGACY or not deploy_workflows:
        return None
    names = ", ".join(wf.path for wf in deploy_workflows)
    entry = FindingEntry(
        location=deploy_workflows[0].path,
        rule="duplicate-deploy-paths",
        text=(
            f"Pages build_type is 'legacy' while workflow(s) {names} also deploy with "
            f"{_DEPLOY_PAGES_ACTION}."
        ),
        proposed_fix=(
            "Owner action required: change Repository Settings > Pages > Build and deployment "
            "source from Deploy from a branch (legacy) to GitHub Actions."
        ),
    )
    return FindingIssueGroup(
        repo=repo,
        job=_JOB_NAME,
        check=_CHECK_NAME,
        key=_KEY_DEPLOY_PATHS,
        kind=FindingKind.CI,
        category=FindingCategory.PAGES_FAULTS,
        title="set GitHub Pages source to GitHub Actions",
        findings=(entry,),
    )


def _fetch_latest_commits_for_site_paths(
    repo: str,
    session: GitHubSession,
    recorded: list[PlannedRequest],
    *,
    site_paths: Sequence[str],
    branch: str | None,
) -> list[dict[str, Any]]:
    prefixes = tuple(dict.fromkeys(_path_query_prefix(p) for p in site_paths)) or ("",)
    commits: list[dict[str, Any]] = []
    for prefix in prefixes:
        params: dict[str, Any] = {}
        if branch:
            params["sha"] = branch
        if prefix:
            params["path"] = prefix
        params["per_page"] = 5
        query = urlencode(params)
        api_path = f"/repos/{repo}/commits?{query}"
        recorded.append(planned_session_read(api_path, f"repos/{repo}/commits"))
        try:
            page = session.rest("GET", api_path)
        except GitHubNotFoundError:
            continue
        if isinstance(page, list):
            commits.extend(item for item in page if isinstance(item, dict))
    return commits


def _resolve_live_build_time(
    repo: str,
    live_commit: str | None,
    last_modified: datetime | None,
    commits: Sequence[dict[str, Any]],
    session: GitHubSession,
    recorded: list[PlannedRequest],
) -> tuple[datetime | None, str]:
    if live_commit:
        for item in commits:
            if item.get("sha") == live_commit:
                ts = _commit_timestamp(item)
                if ts is not None:
                    return ts, live_commit
        commit_api = f"/repos/{repo}/commits/{quote(live_commit, safe='')}"
        recorded.append(planned_session_read(commit_api, f"repos/{repo}/commits/{live_commit}"))
        try:
            payload = session.rest("GET", commit_api)
        except GitHubNotFoundError:
            payload = None
        ts = _commit_timestamp(payload)
        if ts is not None:
            return ts, live_commit
    return last_modified, live_commit or "Last-Modified"


def _check_legacy_build_failure(
    repo: str,
    build_type: str | None,
    session: GitHubSession,
    recorded: list[PlannedRequest],
) -> FindingEntry | None:
    if build_type != _BUILD_TYPE_LEGACY:
        return None
    builds_path = f"/repos/{repo}/pages/builds"
    recorded.append(planned_session_read(builds_path, f"repos/{repo}/pages/builds"))
    try:
        builds = session.rest("GET", builds_path)
    except GitHubNotFoundError:
        return None
    if not isinstance(builds, list) or not builds or not isinstance(builds[0], dict):
        return None
    status = str(builds[0].get("status", "")).lower()
    conclusion = str(builds[0].get("conclusion", "")).lower()
    if status not in _FAILED_STATUSES and conclusion not in _FAILED_CONCLUSIONS:
        return None
    return FindingEntry(
        location="pages/builds",
        rule="failed-pages-build",
        text=f"Latest legacy Pages build failed (status={status or conclusion}).",
    )


def _check_workflow_run_failures(
    repo: str,
    deploy_workflows: Sequence[_WorkflowInfo],
    session: GitHubSession,
    recorded: list[PlannedRequest],
) -> list[FindingEntry]:
    findings: list[FindingEntry] = []
    for wf in deploy_workflows:
        runs_path = f"/repos/{repo}/actions/workflows/{quote(wf.name, safe='')}/runs?per_page=1"
        recorded.append(
            planned_session_read(runs_path, f"repos/{repo}/actions/workflows/{wf.name}/runs")
        )
        try:
            runs_payload = session.rest("GET", runs_path)
        except GitHubNotFoundError:
            continue
        runs = runs_payload.get("workflow_runs") if isinstance(runs_payload, dict) else None
        if not isinstance(runs, list) or not runs or not isinstance(runs[0], dict):
            continue
        conclusion = str(runs[0].get("conclusion", "")).lower()
        status = str(runs[0].get("status", "")).lower()
        if conclusion in _FAILED_CONCLUSIONS or status in _FAILED_STATUSES:
            findings.append(
                FindingEntry(
                    location=wf.path,
                    rule="failed-deploy-workflow",
                    text=f"Latest run of {wf.path} finished with {conclusion or status}.",
                )
            )
    return findings


def _check_stale_deploy(
    repo: str,
    *,
    build_type: str | None,
    source_branch: str | None,
    source_path: str | None,
    deploy_workflows: Sequence[_WorkflowInfo],
    live_snapshot: _LiveSiteSnapshot,
    session: GitHubSession,
    recorded: list[PlannedRequest],
) -> FindingEntry | None:
    if not deploy_workflows and build_type != _BUILD_TYPE_LEGACY:
        # The `source` field of the Pages settings has no effect with `build_type: workflow`, so
        # it is no site history to compare the live build with (#12388).
        return None
    site_paths = (
        [path for wf in deploy_workflows for path in wf.push_paths]
        if deploy_workflows
        else ([source_path] if source_path else [])
    )
    branch = None if deploy_workflows else source_branch
    if not site_paths and not branch:
        return None
    commits = _fetch_latest_commits_for_site_paths(
        repo, session, recorded, site_paths=site_paths, branch=branch
    )
    newest = max(
        ((item, ts) for item in commits if (ts := _commit_timestamp(item)) is not None),
        key=lambda pair: pair[1],
        default=None,
    )
    if newest is None:
        return None
    newest_commit, newest_dt = newest
    newest_sha = str(newest_commit.get("sha", "unknown"))
    live_dt, live_label = _resolve_live_build_time(
        repo,
        live_snapshot.build_commit,
        live_snapshot.last_modified,
        commits,
        session,
        recorded,
    )
    if live_dt is None or (newest_dt - live_dt) <= _STALE_THRESHOLD:
        return None
    age_hours = int((newest_dt - live_dt).total_seconds() // 3600)
    return FindingEntry(
        location="pages",
        rule="stale-pages-deploy",
        text=(
            f"Live build ({live_label}) is {age_hours}h older than newest site "
            f"commit ({newest_sha})."
        ),
    )


def _check_deploy_health(
    repo: str,
    *,
    build_type: str | None,
    source_branch: str | None,
    source_path: str | None,
    deploy_workflows: Sequence[_WorkflowInfo],
    live_snapshot: _LiveSiteSnapshot,
    session: GitHubSession,
    recorded: list[PlannedRequest],
) -> FindingIssueGroup | None:
    findings: list[FindingEntry] = []
    if legacy_err := _check_legacy_build_failure(repo, build_type, session, recorded):
        findings.append(legacy_err)
    findings.extend(_check_workflow_run_failures(repo, deploy_workflows, session, recorded))
    if stale := _check_stale_deploy(
        repo,
        build_type=build_type,
        source_branch=source_branch,
        source_path=source_path,
        deploy_workflows=deploy_workflows,
        live_snapshot=live_snapshot,
        session=session,
        recorded=recorded,
    ):
        findings.append(stale)
    if not findings:
        return None
    return FindingIssueGroup(
        repo=repo,
        job=_JOB_NAME,
        check=_CHECK_NAME,
        key=_KEY_DEPLOY,
        kind=FindingKind.CI,
        category=FindingCategory.PAGES_FAULTS,
        title="repair failing or stale GitHub Pages deploy",
        findings=tuple(findings),
    )


def _internal_404_url(item: Any, site_url: str) -> str | None:
    if not isinstance(item, dict):
        return None
    target_url = str(item.get("url", "")).strip()
    if not target_url or not _is_internal_url(target_url, site_url):
        return None
    status_obj = item.get("status")
    code = (
        status_obj.get("code")
        if isinstance(status_obj, dict)
        else status_obj
        if isinstance(status_obj, int)
        else None
    )
    if code == 404 or "404" in str(status_obj or ""):
        return target_url
    return None


def _extract_lychee_404_urls(payload: dict[str, Any], site_url: str) -> tuple[str, ...]:
    found = [
        matched
        for map_key in ("fail_map", "error_map")
        if isinstance((mapping := payload.get(map_key)), dict)
        for entries in mapping.values()
        if isinstance(entries, list)
        for item in entries
        if (matched := _internal_404_url(item, site_url)) is not None
    ]
    return tuple(dict.fromkeys(found))


def _lychee_scope_pattern(site_url: str) -> str:
    """The `--include` pattern of the links that `_is_internal_url` counts as internal (#8889):
    the scheme and host of `site_url`, then the end of the URL or its path, query or fragment.
    Scheme and host do not use case, so the pattern does not either."""
    base = urlsplit(site_url)
    return rf"(?i)^{re.escape(f'{base.scheme}://{base.netloc}')}(?:[/?#]|$)"


def _lychee_failed(what: str, raw: str | bytes | None) -> ToolExecutionError:
    """The error of a failed lychee run (#8889): what went wrong and the end of its output on one
    line, masked, as the check tool errors of `docs-audit` are. The full output is masked before
    the join and the cut, so the cut cannot hide a secret from the masker."""
    text = raw.decode("utf-8", "replace") if isinstance(raw, bytes) else (raw or "")
    output = " ".join(mask_secrets(text).split())
    tail = output[-_LYCHEE_OUTPUT_TAIL_CHARS:] if output else "no output"
    return ToolExecutionError(f"lychee {what}: {tail}", tool_name="lychee")


def _lychee_report(proc: subprocess.CompletedProcess[str]) -> dict[str, Any]:
    """The JSON report of a lychee run (#8889). Another exit code than 0 or 2, output that is not
    JSON, or JSON that is not an object is an error of lychee, not a report with no findings."""
    output = proc.stderr if (proc.stderr or "").strip() else proc.stdout
    if proc.returncode not in _LYCHEE_REPORT_EXIT_CODES:
        raise _lychee_failed(f"failed (exit code {proc.returncode})", output)
    try:
        report = json.loads(proc.stdout or "")
    except ValueError as exc:
        raise _lychee_failed(f"printed no JSON (exit code {proc.returncode})", output) from exc
    if not isinstance(report, dict):
        raise _lychee_failed(
            f"printed JSON that is no object (exit code {proc.returncode})", output
        )
    return report


def _check_404_pages(
    repo: str,
    site_url: str,
    home_snapshot: _LiveSiteSnapshot,
    recorded: list[PlannedRequest],
) -> tuple[FindingIssueGroup, ...]:
    lychee_bin = require_binary(
        "lychee", install_hint="Install lychee to verify internal GitHub Pages links."
    )
    urls = _site_urls_to_check(site_url, home_snapshot, recorded)
    if not urls:
        return ()
    argv = [
        str(lychee_bin),
        "--format",
        "json",
        "--no-progress",
        "--include",
        _lychee_scope_pattern(site_url),
        "--exclude",
        ".*",
        "--timeout",
        str(CONST_ROADMAP_PAGES_HEALTH_LYCHEE_TIMEOUT_SECONDS),
        "--max-retries",
        str(CONST_ROADMAP_PAGES_HEALTH_LYCHEE_MAX_RETRIES),
        *urls,
    ]
    try:
        proc = run_subprocess(
            argv,
            check=False,
            quiet=True,
            timeout=CONST_ROADMAP_PAGES_HEALTH_LYCHEE_RUN_TIMEOUT_SECONDS,
        )
    except subprocess.TimeoutExpired as exc:
        raise _lychee_failed(
            f"did not finish in {exc.timeout:g} s", exc.stderr or exc.output
        ) from exc
    broken = _extract_lychee_404_urls(_lychee_report(proc), site_url)
    return tuple(
        FindingIssueGroup(
            repo=repo,
            job=_JOB_NAME,
            check=_CHECK_NAME,
            key=(page_path := urlsplit(broken_url).path or "/"),
            kind=FindingKind.CI,
            category=FindingCategory.LINKS,
            title=f"fix broken Pages URL {page_path}",
            findings=(
                FindingEntry(
                    location=page_path,
                    rule="http-404",
                    text=f"Internal Pages link returned HTTP 404: {broken_url}",
                ),
            ),
        )
        for broken_url in broken
    )


def dry_run_pages_health(repo: str, *, mode: RowMode | None = None) -> PagesHealthResult:
    """Return planned `pages-health` requests without issuing network or tool calls (#5154)."""
    active_mode: RowMode = mode or load_settings().roadmap.pages_health.mode
    if active_mode == "off":
        return PagesHealthResult(
            repo=repo,
            mode=active_mode,
            dry_run=True,
            result_line=f"pages-health skipped for {repo} (mode=off)",
        )
    finding_plan = dry_run_finding_issues(repo, job=_JOB_NAME)
    reads: tuple[PlannedRequest, ...] = (
        planned_session_read(f"/repos/{repo}/pages", f"repos/{repo}/pages"),
        planned_session_read(
            f"/repos/{repo}/contents/{_WORKFLOW_DIR}",
            f"repos/{repo}/contents/{_WORKFLOW_DIR}",
        ),
        planned_session_read(
            f"/repos/{repo}/pages/builds",
            f"repos/{repo}/pages/builds",
            condition="build_type == 'legacy'",
        ),
        planned_session_read(
            f"/repos/{repo}/actions/workflows/<workflow>/runs?per_page=1",
            f"repos/{repo}/actions/workflows/<workflow>/runs",
            condition="deploy workflow exists",
        ),
        planned_session_read(
            f"/repos/{repo}/commits?per_page=5",
            f"repos/{repo}/commits",
        ),
        *finding_plan.requests,
    )
    return PagesHealthResult(
        repo=repo,
        mode=active_mode,
        plan=finding_plan,
        requests=reads,
        write_requests=finding_plan.writes,
        dry_run=True,
        result_line=f"pages-health dry-run for {repo}: {len(reads)} planned read(s)",
    )


def run_pages_health(
    repo: str,
    *,
    mode: RowMode | None = None,
    confirm: bool = False,
    dry_run: bool = False,
    session: GitHubSession | None = None,
    filer: Callable[[NewCandidate], CandidateOutcome | int | None] | None = None,
    now: datetime | None = None,
) -> PagesHealthResult:
    """Audit GitHub Pages deployment health and internal 404 links for `repo` (#5154)."""
    active_mode: RowMode = mode or load_settings().roadmap.pages_health.mode
    if active_mode == "off":
        return PagesHealthResult(
            repo=repo,
            mode=active_mode,
            result_line=f"pages-health skipped for {repo} (mode=off)",
        )
    if dry_run:
        return dry_run_pages_health(repo, mode=active_mode)
    with token_permissions_scope(CONST_GITHUB_APP_PAGES_HEALTH_TOKEN_PERMISSIONS):
        return _audit_pages_health(
            repo,
            active_mode=active_mode,
            confirm=confirm,
            session=session,
            filer=filer,
            now=now,
        )


def _audit_pages_health(
    repo: str,
    *,
    active_mode: RowMode,
    confirm: bool,
    session: GitHubSession | None,
    filer: Callable[[NewCandidate], CandidateOutcome | int | None] | None,
    now: datetime | None,
) -> PagesHealthResult:
    """The reads, the checks and the reconcile of one run of `run_pages_health`."""
    gh_session = session or get_github_session()
    recorded: list[PlannedRequest] = []
    pages_api = f"/repos/{repo}/pages"
    recorded.append(planned_session_read(pages_api, f"repos/{repo}/pages"))
    try:
        pages_data = gh_session.rest("GET", pages_api)
    except GitHubNotFoundError:
        return PagesHealthResult(
            repo=repo,
            mode=active_mode,
            requests=tuple(recorded),
            result_line=f"pages-health: {repo} has no GitHub Pages site",
        )

    if not isinstance(pages_data, dict):
        pages_data = {}
    build_type = pages_data.get("build_type")
    html_url = str(pages_data.get("html_url") or "")
    source = pages_data.get("source") if isinstance(pages_data.get("source"), dict) else {}
    source_branch = source.get("branch") if isinstance(source, dict) else None
    source_path = source.get("path") if isinstance(source, dict) else None

    workflows = _discover_workflows(repo, gh_session, recorded)
    deploy_workflows = tuple(wf for wf in workflows if wf.deploys_pages)
    live_snapshot = _fetch_live_site(html_url, recorded)

    groups: list[FindingIssueGroup] = []
    if deploy_path_group := _check_deploy_paths(repo, build_type, deploy_workflows):
        groups.append(deploy_path_group)
    if deploy_group := _check_deploy_health(
        repo,
        build_type=build_type,
        source_branch=source_branch,
        source_path=source_path,
        deploy_workflows=deploy_workflows,
        live_snapshot=live_snapshot,
        session=gh_session,
        recorded=recorded,
    ):
        groups.append(deploy_group)
    groups.extend(_check_404_pages(repo, html_url, live_snapshot, recorded))

    should_write = active_mode == "on" and confirm
    finding_plan = reconcile_finding_issues(
        groups,
        repo=repo,
        job=_JOB_NAME,
        filer=filer,
        client=gh_session.client,
        confirm=should_write,
        now=now,
        dry_run=False,
    )
    summary = render_finding_issues_plan(finding_plan)
    return PagesHealthResult(
        repo=repo,
        mode=active_mode,
        groups=tuple(groups),
        plan=finding_plan,
        requests=tuple(recorded) + finding_plan.requests,
        write_requests=finding_plan.writes,
        dry_run=False,
        result_line=f"pages-health ({active_mode}) for {repo}: {len(groups)} group(s)\n{summary}",
    )
