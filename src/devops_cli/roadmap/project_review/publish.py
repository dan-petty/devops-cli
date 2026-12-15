"""Publish a project review folder to the content store and link it on GitHub (#4733)."""

from __future__ import annotations

import html
import json
import tempfile
from dataclasses import dataclass
from pathlib import Path

from pydantic import ValidationError

from devops_cli.config.constants import (
    CONST_GITHUB_COMMENT_MAX_CHARS,
    CONST_ROADMAP_BRAIN_TRACKER_MARKER,
    CONST_ROADMAP_EPIC_LABEL,
)
from devops_cli.config.settings import Settings, load_settings
from devops_cli.exceptions import StoreError, StoreImmutablePathError
from devops_cli.exceptions.roadmap import RoadmapReviewError
from devops_cli.github.client import GitHubClient, IssueView
from devops_cli.github.session import get_github_session
from devops_cli.lang import MESSAGES
from devops_cli.roadmap.project_review.assets import (
    UI_CSS_REL_PATH,
    UI_JS_REL_PATH,
    asset_href,
    bucket_asset_base,
    shared_assets,
)
from devops_cli.roadmap.project_review.catalog import load_catalog
from devops_cli.roadmap.project_review.data import DATA_FILENAME, ReviewData, WindowKind
from devops_cli.roadmap.project_review.page import page_figures
from devops_cli.roadmap.project_review.presentation import format_date_range_human
from devops_cli.roadmap.project_review.rebuild import rebuild_review
from devops_cli.roadmap.stores.comment_registry import (
    CommentJob,
    CommentKind,
    JobComment,
    format_key_line,
)
from devops_cli.roadmap.stores.job_comments import post_client_job_comment
from devops_cli.store.client import StoreClient
from devops_cli.store.kinds import ContentKindSpec, resolve_content_kind
from devops_cli.store.ops import (
    PublishResult,
    build_client_from_settings,
    compute_file_sha256,
    publish_file,
    require_s3_endpoint,
    require_web_base_url,
)

_COMMENT_MARKER_PREFIX = "<!-- devops-project-review window="
_TRUNCATED_NOTE = (
    "\n\n...(truncated to fit GitHub comment limit; see full summary at the report link)\n"
)


@dataclass(frozen=True)
class _WindowArtifact:
    kind: str
    spec: ContentKindSpec
    key_suffix: str
    full_key: str
    local_path: Path
    sha256: str


@dataclass(frozen=True)
class PublishReviewReport:
    """Outcome of publishing one project review folder."""

    repo: str
    window_id: str
    report_url: str
    uploaded_keys: tuple[str, ...]
    skipped_keys: tuple[str, ...]
    tracker_issue: int | None
    dry_run: bool = False


def _load_review(data_path: Path) -> ReviewData:
    try:
        return ReviewData.model_validate_json(data_path.read_text(encoding="utf-8"))
    except (OSError, ValidationError) as error:
        raise RoadmapReviewError(
            MESSAGES.roadmap.review_rebuild_invalid.format(path=data_path, error=error)
        ) from error


def _comment_marker(window_id: str) -> str:
    return f"{_COMMENT_MARKER_PREFIX}{window_id} -->"


def _review_kinds(*, private: bool, window_kind: WindowKind) -> tuple[str, str]:
    data_kind = "project-review-private" if private else "project-review"
    if window_kind is WindowKind.VERSION:
        page_kind = "project-review-version-private" if private else "project-review-version"
    else:
        page_kind = data_kind
    return page_kind, data_kind


def _report_url(web_base: str, *, private: bool, page_index_key: str) -> str:
    base = web_base.rstrip("/")
    prefix = "private/" if private else ""
    return f"{base}/{prefix}{page_index_key}"


def _window_artifacts(
    folder: Path,
    data: ReviewData,
    *,
    page_kind: str,
    data_kind: str,
) -> list[_WindowArtifact]:
    owner, _, name = data.repo.partition("/")
    window_rel = f"{owner}/{name}/{data.window.id}"
    page_spec = resolve_content_kind(page_kind)
    data_spec = resolve_content_kind(data_kind)

    raw_items: list[tuple[str, ContentKindSpec, str, Path]] = [
        (page_kind, page_spec, f"{window_rel}/index.html", folder / "review.html"),
        (page_kind, page_spec, f"{window_rel}/summary.md", folder / "summary.md"),
    ]
    charts_dir = folder / "charts"
    if charts_dir.is_dir():
        for chart_file in sorted(charts_dir.glob("*.vl.json")):
            raw_items.append(
                (page_kind, page_spec, f"{window_rel}/charts/{chart_file.name}", chart_file)
            )
    raw_items.append((data_kind, data_spec, f"{window_rel}/data.json", folder / DATA_FILENAME))

    return [
        _WindowArtifact(
            kind=kind_name,
            spec=spec,
            key_suffix=rel_key,
            full_key=f"{spec.prefix}{rel_key}",
            local_path=path,
            sha256=compute_file_sha256(path),
        )
        for kind_name, spec, rel_key, path in raw_items
    ]


def planned_publish_keys(folder: Path) -> list[str]:
    """Return store object keys that publishing ``folder`` would target without I/O."""
    data = _load_review(folder / DATA_FILENAME)
    owner, _, name = data.repo.partition("/")
    page_kind, data_kind = _review_kinds(private=False, window_kind=data.window.kind)
    page_prefix = resolve_content_kind(page_kind).prefix
    data_prefix = resolve_content_kind(data_kind).prefix
    base = f"{owner}/{name}/{data.window.id}"
    keys = [
        f"{page_prefix}{base}/index.html",
        f"{page_prefix}{base}/summary.md",
    ]
    charts_dir = folder / "charts"
    if charts_dir.is_dir():
        chart_names = [path.name for path in sorted(charts_dir.glob("*.vl.json"))]
    else:
        chart_names = [
            f"{fig.fact_id}.vl.json" for fig in page_figures(data, catalog=load_catalog())
        ]
    keys.extend(f"{page_prefix}{base}/charts/{chart_name}" for chart_name in chart_names)
    keys.append(f"{data_prefix}{base}/data.json")
    keys.extend(
        [f"{data_prefix}{owner}/{name}/index.json", f"{data_prefix}{owner}/{name}/index.html"]
    )
    return keys


def _preflight_window(
    client: StoreClient, artifacts: list[_WindowArtifact], *, replace: bool
) -> set[str]:
    """Check immutability before any write; return keys whose checksum already matches."""
    unchanged: set[str] = set()
    for artifact in artifacts:
        head = client.head_object(artifact.spec.bucket, artifact.full_key)
        if head is None:
            continue
        if head.sha256 == artifact.sha256:
            unchanged.add(artifact.full_key)
            continue
        if artifact.spec.immutable and not replace:
            raise StoreImmutablePathError(
                f"Immutable path s3://{artifact.spec.bucket}/{artifact.full_key} already exists with "
                "a different checksum; pass `--replace` to overwrite.",
                bucket=artifact.spec.bucket,
                key=artifact.full_key,
                endpoint=client.endpoint_url,
            )
    return unchanged


def _render_window_list_html(repo: str, entries: list[dict[str, str]]) -> str:
    title = html.escape(f"Project reviews — {repo}")
    asset_base = "../../../assets"
    ui_css = html.escape(asset_href(asset_base, UI_CSS_REL_PATH))
    ui_js = html.escape(asset_href(asset_base, UI_JS_REL_PATH))
    newest_first = list(reversed(entries))
    window_items: list[dict[str, str]] = []
    if newest_first:
        rows = []
        for entry in newest_first:
            win_id = html.escape(entry["id"])
            kind = html.escape(entry.get("kind", "week"))
            path = html.escape(entry["path"])
            period_text = format_date_range_human(entry.get("start"), entry.get("end"))
            period = html.escape(period_text)
            summary_rel = entry["path"].removesuffix("index.html") + "summary.md"
            summary_path = html.escape(summary_rel)
            data_rel = f"{entry['id']}/data.json"
            data_path = html.escape(data_rel)
            window_items.append(
                {
                    "id": entry["id"],
                    "kind": entry.get("kind", "week"),
                    "period": period_text,
                    "report_href": entry["path"],
                    "summary_href": summary_rel,
                    "data_href": data_rel,
                }
            )
            rows.append(
                "              <tr>\n"
                f'                <td><a href="{path}"><strong>{win_id}</strong></a></td>\n'
                f'                <td><span class="badge badge-subtle-secondary">{kind}</span></td>\n'
                f'                <td class="tabular-nums">{period}</td>\n'
                f'                <td><a href="{path}">Report</a> · '
                f'<a href="{summary_path}">Summary</a> · '
                f'<a href="{data_path}">Data</a></td>\n'
                "              </tr>"
            )
        table_block = (
            '      <div class="card"><div class="card-body p-0"><div class="table-scroll">\n'
            '        <table class="table mb-0 text-sm">\n'
            "          <thead>\n"
            "            <tr>\n"
            "              <th>Window</th>\n"
            "              <th>Kind</th>\n"
            "              <th>Period (UTC)</th>\n"
            "              <th>Artifacts</th>\n"
            "            </tr>\n"
            "          </thead>\n"
            "          <tbody>\n" + "\n".join(rows) + "\n          </tbody>\n"
            "        </table>\n"
            "      </div></div></div>\n"
        )
    else:
        table_block = '      <p class="text-sm text-muted">No review windows have been published for this repository yet.</p>\n'

    payload = {
        "view": "repo-windows",
        "title": f"Project reviews — {repo}",
        "subtitle": f"{len(entries)} published review window{'' if len(entries) == 1 else 's'}.",
        "breadcrumbs": [
            {"label": "Reports", "href": "../../../index.html"},
            {"label": "Project reviews", "href": "../../index.html"},
            {"label": repo, "href": ""},
        ],
        "windows": window_items,
        "json_href": "index.json",
    }
    safe_json = json.dumps(payload, separators=(",", ":")).replace("<", "\\u003c")
    return (
        "<!DOCTYPE html>\n"
        '<html lang="en">\n'
        "<head>\n"
        '  <meta charset="utf-8">\n'
        '  <meta name="viewport" content="width=device-width, initial-scale=1">\n'
        '  <meta name="color-scheme" content="light dark">\n'
        f"  <title>{title}</title>\n"
        f'  <link rel="stylesheet" href="{ui_css}">\n'
        "</head>\n"
        "<body>\n"
        '  <div id="devops-ui-root" data-ui-mode="index">\n'
        '    <main class="mx-auto max-w-6xl px-4 py-8 sm:px-6 lg:px-8">\n'
        '      <header class="mb-6 border-b border-subtle pb-4">\n'
        '        <nav aria-label="Breadcrumb"><ol class="breadcrumb mb-0">\n'
        '          <li class="breadcrumb-item"><a href="../../../index.html">Reports</a></li>\n'
        '          <li class="breadcrumb-item"><a href="../../index.html">Project reviews</a></li>\n'
        f'          <li class="breadcrumb-item active" aria-current="page">{html.escape(repo)}</li>\n'
        "        </ol></nav>\n"
        "      </header>\n"
        f"      <h1>{title}</h1>\n"
        f'      <p class="text-sm text-muted">{len(entries)} published review window'
        f"{'' if len(entries) == 1 else 's'}.</p>\n"
        f"{table_block}"
        "    </main>\n"
        "  </div>\n"
        f'  <script id="store-index-data" type="application/json">{safe_json}</script>\n'
        f'  <script defer src="{ui_js}"></script>\n'
        "</body>\n"
        "</html>\n"
    )


def _publish_shared_assets(
    settings: Settings, *, private: bool, store_client: StoreClient
) -> list[str]:
    """Ensure Chart.js and report runtime JS exist once in the shared cluster file share."""
    asset_kind = "report-assets-private" if private else "report-assets"
    spec = resolve_content_kind(asset_kind)
    uploaded: list[str] = []
    for asset in shared_assets():
        res = publish_file(
            asset_kind,
            asset.local_path,
            key=asset.rel_key,
            replace=True,
            settings=settings,
        )
        if res.status == "pending":
            raise StoreError(
                MESSAGES.roadmap.review_publish_pending.format(
                    key=res.key, folder=asset.local_path.parent
                ),
                bucket=spec.bucket,
                key=res.key,
                endpoint=store_client.endpoint_url,
                unreachable=True,
            )
        if res.status == "uploaded":
            uploaded.append(res.key)
    return uploaded


def _update_window_list(
    client: StoreClient,
    settings: Settings,
    data: ReviewData,
    *,
    data_kind: str,
    report_url: str,
) -> list[str]:
    owner, _, name = data.repo.partition("/")
    spec = resolve_content_kind(data_kind)
    list_rel_json = f"{owner}/{name}/index.json"
    list_rel_html = f"{owner}/{name}/index.html"
    list_json_key = f"{spec.prefix}{list_rel_json}"

    entries_by_id: dict[str, dict[str, str]] = {}
    if client.head_object(spec.bucket, list_json_key) is not None:
        raw_existing = json.loads(client.get_bytes(spec.bucket, list_json_key).decode("utf-8"))
        if isinstance(raw_existing, list):
            for item in raw_existing:
                if isinstance(item, dict) and isinstance(item.get("id"), str):
                    entries_by_id[item["id"]] = {str(k): str(v) for k, v in item.items()}

    rel_report_path = (
        f"../../version/{owner}/{name}/{data.window.id}/index.html"
        if data.window.kind is WindowKind.VERSION
        else f"{data.window.id}/index.html"
    )
    entries_by_id[data.window.id] = {
        "id": data.window.id,
        "kind": data.window.kind.value,
        "start": data.window.start.isoformat(),
        "end": data.window.end.isoformat(),
        "path": rel_report_path,
        "url": report_url,
    }
    ordered = [entries_by_id[window_id] for window_id in sorted(entries_by_id)]

    uploaded: list[str] = []
    with tempfile.TemporaryDirectory() as tmpdir:
        tmp = Path(tmpdir)
        json_file = tmp / "index.json"
        html_file = tmp / "index.html"
        json_file.write_text(json.dumps(ordered, indent=2) + "\n", encoding="utf-8")
        html_file.write_text(_render_window_list_html(data.repo, ordered), encoding="utf-8")
        for local_file, rel_key in ((json_file, list_rel_json), (html_file, list_rel_html)):
            res = publish_file(
                data_kind,
                local_file,
                key=rel_key,
                replace=True,
                settings=settings,
            )
            if res.status == "pending":
                raise StoreError(
                    MESSAGES.roadmap.review_publish_pending.format(
                        key=res.key, folder=local_file.parent
                    ),
                    bucket=spec.bucket,
                    key=res.key,
                    endpoint=client.endpoint_url,
                    unreachable=True,
                )
            if res.status == "uploaded":
                uploaded.append(res.key)
    return uploaded


def _find_tracker_issue(gh: GitHubClient, repo: str) -> IssueView | None:
    for issue in gh.list_open_issues(repo, limit=100):
        if CONST_ROADMAP_EPIC_LABEL in issue.label_names and CONST_ROADMAP_BRAIN_TRACKER_MARKER in (
            issue.body or ""
        ):
            return issue
    return None


def _comment_budget(window_id: str) -> int:
    key_overhead = len(format_key_line(CommentJob.PROJECT_REVIEW, CommentKind.STATE, window_id)) + 1
    return max(0, CONST_GITHUB_COMMENT_MAX_CHARS - key_overhead)


def _format_tracker_comment(window_id: str, report_url: str, summary_text: str) -> str:
    header = f"{_comment_marker(window_id)}\nReport: {report_url}\n\n"
    full = f"{header}{summary_text}"
    max_body = _comment_budget(window_id)
    if len(full) <= max_body:
        return full
    budget = max(0, max_body - len(header) - len(_TRUNCATED_NOTE))
    return f"{header}{summary_text[:budget]}{_TRUNCATED_NOTE}"


def _format_outage_comment(window_id: str, error_text: str) -> str:
    body = f"{_comment_marker(window_id)}\nreport not published: {error_text}\n"
    return body[: _comment_budget(window_id)]


def _upsert_tracker_comment(gh: GitHubClient, repo: str, window_id: str, body: str) -> int | None:
    tracker = _find_tracker_issue(gh, repo)
    if tracker is None:
        return None
    post_client_job_comment(
        repo,
        tracker.number,
        JobComment(
            job=CommentJob.PROJECT_REVIEW,
            key=window_id,
            kind=CommentKind.STATE,
            body=body,
        ),
        client=gh,
        actor="",
    )
    return tracker.number


def publish_review(
    folder: Path,
    *,
    replace: bool = False,
    dry_run: bool = False,
    settings: Settings | None = None,
    gh: GitHubClient | None = None,
) -> PublishReviewReport:
    """Rebuild ``folder`` offline, upload artifacts via ``publish_file``, and link on GitHub."""
    data_path = folder / DATA_FILENAME
    data = _load_review(data_path)
    if dry_run:
        return PublishReviewReport(
            repo=data.repo,
            window_id=data.window.id,
            report_url="",
            uploaded_keys=tuple(planned_publish_keys(folder)),
            skipped_keys=(),
            tracker_issue=None,
            dry_run=True,
        )

    cfg = settings or load_settings()
    web_base = require_web_base_url(cfg)
    require_s3_endpoint(cfg)

    client_gh = gh or get_github_session().client
    is_private = client_gh.get_repo_private(data.repo)
    page_kind, data_kind = _review_kinds(private=is_private, window_kind=data.window.kind)
    owner, _, name = data.repo.partition("/")
    page_spec = resolve_content_kind(page_kind)
    page_index_key = f"{page_spec.prefix}{owner}/{name}/{data.window.id}/index.html"
    asset_base = bucket_asset_base(page_index_key)
    if data.window.kind is WindowKind.VERSION:
        crumbs = [
            {"label": "Reports", "href": "../../../../../index.html"},
            {"label": "Project reviews", "href": "../../../../index.html"},
            {"label": data.repo, "href": f"../../../../{owner}/{name}/index.html"},
            {"label": data.window.id, "href": ""},
        ]
    else:
        crumbs = [
            {"label": "Reports", "href": "../../../../index.html"},
            {"label": "Project reviews", "href": "../../../index.html"},
            {"label": data.repo, "href": "../index.html"},
            {"label": data.window.id, "href": ""},
        ]
    rebuild_review(data_path, asset_base=asset_base, breadcrumbs=crumbs)

    artifacts = _window_artifacts(folder, data, page_kind=page_kind, data_kind=data_kind)
    report_url = _report_url(web_base, private=is_private, page_index_key=artifacts[0].full_key)
    store_client = build_client_from_settings(cfg)

    uploaded: list[str] = []
    skipped: list[str] = []
    try:
        unchanged = _preflight_window(store_client, artifacts, replace=replace)
        uploaded.extend(_publish_shared_assets(cfg, private=is_private, store_client=store_client))
        for artifact in artifacts:
            if artifact.full_key in unchanged:
                skipped.append(artifact.full_key)
                continue
            res: PublishResult = publish_file(
                artifact.kind,
                artifact.local_path,
                key=artifact.key_suffix,
                replace=replace,
                settings=cfg,
            )
            if res.status == "pending":
                raise StoreError(
                    MESSAGES.roadmap.review_publish_pending.format(key=res.key, folder=folder),
                    bucket=artifact.spec.bucket,
                    key=res.key,
                    endpoint=store_client.endpoint_url,
                    unreachable=True,
                )
            uploaded.append(res.key)
        list_uploaded = _update_window_list(
            store_client, cfg, data, data_kind=data_kind, report_url=report_url
        )
        uploaded.extend(list_uploaded)
    except StoreError as exc:
        if exc.unreachable:
            _upsert_tracker_comment(
                client_gh,
                data.repo,
                data.window.id,
                _format_outage_comment(data.window.id, str(exc)),
            )
        raise

    summary_text = (folder / "summary.md").read_text(encoding="utf-8")
    tracker_issue = _upsert_tracker_comment(
        client_gh,
        data.repo,
        data.window.id,
        _format_tracker_comment(data.window.id, report_url, summary_text),
    )
    return PublishReviewReport(
        repo=data.repo,
        window_id=data.window.id,
        report_url=report_url,
        uploaded_keys=tuple(uploaded),
        skipped_keys=tuple(skipped),
        tracker_issue=tracker_issue,
        dry_run=False,
    )
