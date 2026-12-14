"""Kind and bucket root index page generation (`index.html` and `index.json`)."""

from __future__ import annotations

import html
import json
from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Final

from devops_cli.design.report import report_css
from devops_cli.store.client import StoreClient
from devops_cli.store.kinds import (
    ContentKindSpec,
    bucket_index_keys,
    index_keys,
    kinds_for_bucket,
)

_KIND_DISPLAY: Final[dict[str, tuple[str, str]]] = {
    "project-review": (
        "Project reviews",
        "Weekly and periodic engineering reviews covering SRE, CI/CD, metrics, and work breakdown.",
    ),
    "project-review-private": (
        "Project reviews (private)",
        "Private repository engineering reviews covering SRE, CI/CD, metrics, and work breakdown.",
    ),
    "project-review-version": (
        "Version reviews",
        "Release-to-release engineering reviews across version tag ranges.",
    ),
    "project-review-version-private": (
        "Version reviews (private)",
        "Private release-to-release engineering reviews across version tag ranges.",
    ),
    "review-window": (
        "Review windows",
        "Published standalone window summaries and verification proofs.",
    ),
    "study": (
        "Design studies",
        "Recorded architecture and operational design studies.",
    ),
    "review-session": (
        "Code review sessions",
        "Archived AI-assisted code review session artifacts.",
    ),
    "gateway-failures": (
        "Gateway failures",
        "Captured LLM gateway failure diagnostics.",
    ),
}


@dataclass(frozen=True)
class IndexObjectEntry:
    """One artifact listed under a content kind's index pages."""

    key: str
    size: int
    sha256: str | None = None
    content_type: str | None = None

    def to_dict(self) -> dict[str, object]:
        """Serialize one entry for `index.json`."""
        return {
            "key": self.key,
            "name": self.key.rsplit("/", 1)[-1],
            "size": self.size,
            "sha256": self.sha256,
            "content_type": self.content_type,
        }


@dataclass(frozen=True)
class BucketKindEntry:
    """One populated content kind listed in a bucket-root index."""

    kind: str
    prefix: str
    object_count: int

    def to_dict(self) -> dict[str, object]:
        """Serialize one kind summary for bucket-root `index.json`."""
        return {
            "kind": self.kind,
            "prefix": self.prefix,
            "href": self.prefix,
            "object_count": self.object_count,
        }


def _format_size(num_bytes: int) -> str:
    for unit, step in (("GiB", 1024**3), ("MiB", 1024**2), ("KiB", 1024)):
        if num_bytes >= step:
            return f"{num_bytes / step:,.1f}\u00a0{unit}"
    return f"{num_bytes:,}\u00a0B"


def _kind_meta(kind_name: str) -> tuple[str, str]:
    if kind_name in _KIND_DISPLAY:
        return _KIND_DISPLAY[kind_name]
    title = kind_name.replace("-", " ").capitalize()
    return (title, f"Published {kind_name} artifacts.")


def _html_shell(*, title: str, breadcrumbs: Sequence[tuple[str, str]], body: str) -> bytes:
    escaped_title = html.escape(title)
    css = report_css()
    crumb_parts: list[str] = []
    for idx, (label, href) in enumerate(breadcrumbs):
        if idx > 0:
            crumb_parts.append('<span aria-hidden="true">/</span>')
        if href:
            crumb_parts.append(f'<a href="{html.escape(href)}">{html.escape(label)}</a>')
        else:
            crumb_parts.append(f'<span aria-current="page">{html.escape(label)}</span>')
    crumb_html = "\n          ".join(crumb_parts)
    doc = (
        "<!DOCTYPE html>\n"
        '<html lang="en">\n'
        "<head>\n"
        '  <meta charset="utf-8">\n'
        '  <meta name="viewport" content="width=device-width, initial-scale=1">\n'
        '  <meta name="color-scheme" content="light dark">\n'
        f"  <title>{escaped_title}</title>\n"
        f"  <style>\n{css}\n  </style>\n"
        "</head>\n"
        "<body>\n"
        '  <main class="report-frame">\n'
        '    <div class="report-content report-content--wide">\n'
        '      <header class="report-topbar">\n'
        '        <nav class="breadcrumb" aria-label="Breadcrumb">\n'
        f"          {crumb_html}\n"
        "        </nav>\n"
        "      </header>\n"
        f"{body}"
        "    </div>\n"
        "  </main>\n"
        "</body>\n"
        "</html>\n"
    )
    return doc.encode("utf-8")


def _project_review_directory_html(
    spec: ContentKindSpec, entries: Sequence[IndexObjectEntry]
) -> str:
    """Group `<owner>/<repo>/<window>/index.html` objects into a human-friendly repo table."""
    repos_windows: dict[str, dict[str, dict[str, str]]] = defaultdict(lambda: defaultdict(dict))
    repo_index_href: dict[str, str] = {}
    for entry in entries:
        rel = entry.key.removeprefix(spec.prefix)
        parts = rel.split("/")
        if len(parts) == 3 and parts[2] == "index.html":
            repo = f"{parts[0]}/{parts[1]}"
            repo_index_href[repo] = rel
        elif len(parts) == 4 and parts[3] in {"index.html", "summary.md", "data.json"}:
            repo = f"{parts[0]}/{parts[1]}"
            window_id = parts[2]
            repos_windows[repo][window_id][parts[3]] = rel

    if not repos_windows:
        return ""

    rows: list[str] = []
    for repo in sorted(repos_windows):
        windows = repos_windows[repo]
        ordered_windows = sorted(windows, reverse=True)
        latest_id = ordered_windows[0]
        latest_files = windows[latest_id]
        latest_href = latest_files.get("index.html") or latest_files.get("summary.md") or ""
        repo_cell = (
            f'<a href="{html.escape(repo_index_href[repo])}"><strong>{html.escape(repo)}</strong></a>'
            if repo in repo_index_href
            else f"<strong>{html.escape(repo)}</strong>"
        )
        latest_cell = (
            f'<a href="{html.escape(latest_href)}"><strong>{html.escape(latest_id)}</strong></a>'
            if latest_href
            else html.escape(latest_id)
        )
        window_links: list[str] = []
        for win_id in ordered_windows[:6]:
            files = windows[win_id]
            target = files.get("index.html")
            if target:
                window_links.append(f'<a href="{html.escape(target)}">{html.escape(win_id)}</a>')
            else:
                window_links.append(html.escape(win_id))
        if len(ordered_windows) > 6:
            window_links.append(f"+{len(ordered_windows) - 6} more")
        rows.append(
            "              <tr>\n"
            f"                <td>{repo_cell}</td>\n"
            f"                <td>{latest_cell}</td>\n"
            f'                <td class="num">{len(ordered_windows)}</td>\n'
            f"                <td>{' · '.join(window_links)}</td>\n"
            "              </tr>"
        )
    return (
        '      <p class="table-caption" id="published-repos">Table 1. Published project reviews by repository (latest first).</p>\n'
        '      <div class="scroll-box" tabindex="0" role="region" aria-labelledby="published-repos">\n'
        "        <table>\n"
        "          <thead>\n"
        "            <tr>\n"
        "              <th>Repository</th>\n"
        "              <th>Latest review</th>\n"
        '              <th class="num">Windows</th>\n'
        "              <th>Recent windows</th>\n"
        "            </tr>\n"
        "          </thead>\n"
        "          <tbody>\n" + "\n".join(rows) + "\n          </tbody>\n"
        "        </table>\n"
        "      </div>\n"
    )


def _raw_objects_table_html(spec: ContentKindSpec, entries: Sequence[IndexObjectEntry]) -> str:
    rows: list[str] = []
    for entry in entries:
        rel_href = entry.key.removeprefix(spec.prefix)
        rows.append(
            "              <tr>\n"
            f'                <td><a href="{html.escape(rel_href)}"><code>{html.escape(entry.key)}</code></a></td>\n'
            f'                <td class="num">{html.escape(_format_size(entry.size))}</td>\n'
            "              </tr>"
        )
    return (
        '      <div class="scroll-box" tabindex="0" role="region" aria-label="Stored artifacts">\n'
        "        <table>\n"
        "          <thead>\n"
        "            <tr>\n"
        "              <th>Object key</th>\n"
        '              <th class="num">Size</th>\n'
        "            </tr>\n"
        "          </thead>\n"
        "          <tbody>\n" + "\n".join(rows) + "\n          </tbody>\n"
        "        </table>\n"
        "      </div>\n"
    )


def render_index_json(spec: ContentKindSpec, entries: Sequence[IndexObjectEntry]) -> bytes:
    """Render deterministic `index.json` bytes for one content kind."""
    payload = {
        "kind": spec.name,
        "bucket": spec.bucket,
        "prefix": spec.prefix,
        "objects": [entry.to_dict() for entry in entries],
    }
    return (json.dumps(payload, indent=2, sort_keys=False) + "\n").encode("utf-8")


def render_index_html(spec: ContentKindSpec, entries: Sequence[IndexObjectEntry]) -> bytes:
    """Render presentation-ready HTML index for all artifacts under `spec`."""
    kind_title, kind_desc = _kind_meta(spec.name)
    is_project_review = spec.name.startswith("project-review")
    grouped = _project_review_directory_html(spec, entries) if is_project_review else ""

    if entries:
        raw_table = _raw_objects_table_html(spec, entries)
        if grouped:
            objects_block = (
                grouped + '      <details class="coverage-details">\n'
                f"        <summary>All stored objects ({len(entries)})</summary>\n"
                + raw_table
                + "      </details>\n"
            )
        else:
            objects_block = (
                '      <p class="table-caption" id="stored-objects">Table 1. Published artifacts.</p>\n'
                + raw_table
            )
    else:
        objects_block = (
            '      <p class="empty-state">No artifacts have been published here yet.</p>\n'
        )

    body = (
        f"      <h1>{html.escape(kind_title)}</h1>\n"
        f'      <p class="report-byline">{html.escape(kind_desc)}</p>\n'
        f"{objects_block}"
    )
    return _html_shell(
        title=f"{kind_title} — devops-cli reports",
        breadcrumbs=[("Reports", "../index.html"), (kind_title, "")],
        body=body,
    )


def render_bucket_index_json(bucket: str, entries: Sequence[BucketKindEntry]) -> bytes:
    """Render deterministic bucket-root `index.json` bytes."""
    payload = {
        "bucket": bucket,
        "kinds": [entry.to_dict() for entry in entries],
    }
    return (json.dumps(payload, indent=2, sort_keys=False) + "\n").encode("utf-8")


def render_bucket_index_html(bucket: str, entries: Sequence[BucketKindEntry]) -> bytes:
    """Render presentation-ready HTML landing page listing populated content kinds at a bucket root."""
    if entries:
        cards: list[str] = []
        for entry in entries:
            kind_title, kind_desc = _kind_meta(entry.kind)
            noun = "artifact" if entry.object_count == 1 else "artifacts"
            cards.append(
                f'        <a class="index-card" href="{html.escape(entry.prefix)}">\n'
                f'          <span class="index-card-title">{html.escape(kind_title)}</span>\n'
                f'          <span class="index-card-meta">{html.escape(kind_desc)}</span>\n'
                f'          <span class="metric-sub">{html.escape(entry.kind)} · {entry.object_count:,} {noun}</span>\n'
                "        </a>"
            )
        body_block = (
            '      <section class="index-cards" aria-label="Report collections">\n'
            + "\n".join(cards)
            + "\n      </section>\n"
        )
    else:
        body_block = (
            '      <p class="empty-state">No reports have been published to this bucket yet.</p>\n'
        )

    body = (
        f"      <h1>Engineering reports</h1>\n"
        f'      <p class="report-byline">Published technical reviews and artifacts in store bucket <code>{html.escape(bucket)}</code>.</p>\n'
        f"{body_block}"
    )
    return _html_shell(
        title=f"Engineering reports — {bucket}",
        breadcrumbs=[("Reports", "")],
        body=body,
    )


def _match_kind_for_key(
    key: str,
    kinds_by_longest_prefix: Sequence[ContentKindSpec],
) -> ContentKindSpec | None:
    """Return the most specific content kind whose prefix owns `key`."""
    for kind in kinds_by_longest_prefix:
        if key.startswith(kind.prefix):
            return kind
    return None


def rebuild_bucket_index(
    client: StoreClient,
    bucket: str,
    *,
    written_objects: Sequence[tuple[str, int, str | None, str | None]] = (),
    active_kinds: Sequence[ContentKindSpec] = (),
) -> tuple[str, str]:
    """Merge `ListObjectsV2` with `written_objects` and write bucket-root `index.html` and `index.json`."""
    html_key, json_key = bucket_index_keys()
    bucket_kinds = kinds_for_bucket(bucket)
    kinds_by_longest_prefix = sorted(
        bucket_kinds,
        key=lambda spec: (len(spec.prefix), spec.name),
        reverse=True,
    )
    kind_index_set: set[str] = {html_key, json_key}
    for kind in bucket_kinds:
        kind_index_set.update(index_keys(kind))

    listed_keys = {listed.key for listed in client.list_objects(bucket, "")}
    active_kind_names = {kind.name for kind in active_kinds if kind.bucket == bucket}
    all_keys = listed_keys | {full_key for full_key, _size, _sha, _ctype in written_objects}

    keys_by_kind: dict[str, set[str]] = {kind.name: set() for kind in bucket_kinds}
    for key in all_keys:
        if key in kind_index_set:
            continue
        matched = _match_kind_for_key(key, kinds_by_longest_prefix)
        if matched is not None:
            keys_by_kind[matched.name].add(key)

    entries: list[BucketKindEntry] = []
    for kind in bucket_kinds:
        if not kind.listed_in_bucket_index:
            continue
        kind_html, _kind_json = index_keys(kind)
        has_kind_index = kind_html in listed_keys or kind.name in active_kind_names
        count = len(keys_by_kind[kind.name])
        if has_kind_index and count > 0:
            entries.append(
                BucketKindEntry(
                    kind=kind.name,
                    prefix=kind.prefix,
                    object_count=count,
                )
            )

    client.put_bytes(
        bucket,
        json_key,
        render_bucket_index_json(bucket, entries),
        content_type="application/json",
    )
    client.put_bytes(
        bucket,
        html_key,
        render_bucket_index_html(bucket, entries),
        content_type="text/html; charset=utf-8",
    )
    return (html_key, json_key)


def rebuild_kind_indexes(
    client: StoreClient,
    spec: ContentKindSpec,
    *,
    written_objects: Sequence[tuple[str, int, str | None, str | None]] = (),
    update_bucket_index: bool = True,
) -> tuple[str, str]:
    """Merge `ListObjectsV2` with `written_objects` and write `index.html` and `index.json`."""
    html_key, json_key = index_keys(spec)
    excluded = {html_key, json_key}
    merged: dict[str, IndexObjectEntry] = {}

    for listed in client.list_objects(spec.bucket, spec.prefix):
        if listed.key in excluded:
            continue
        merged[listed.key] = IndexObjectEntry(
            key=listed.key,
            size=listed.size,
            sha256=listed.sha256,
        )

    for full_key, size, sha256, content_type in written_objects:
        if full_key in excluded:
            continue
        merged[full_key] = IndexObjectEntry(
            key=full_key,
            size=size,
            sha256=sha256,
            content_type=content_type,
        )

    ordered = [merged[key] for key in sorted(merged)]
    client.put_bytes(
        spec.bucket,
        json_key,
        render_index_json(spec, ordered),
        content_type="application/json",
    )
    client.put_bytes(
        spec.bucket,
        html_key,
        render_index_html(spec, ordered),
        content_type="text/html; charset=utf-8",
    )
    if update_bucket_index:
        rebuild_bucket_index(
            client,
            spec.bucket,
            written_objects=written_objects,
            active_kinds=(spec,),
        )
    return (html_key, json_key)
