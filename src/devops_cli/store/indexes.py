"""Kind and bucket root index page generation (`index.html` and `index.json`)."""

from __future__ import annotations

import html
import json
from collections.abc import Sequence
from dataclasses import dataclass

from devops_cli.store.client import StoreClient
from devops_cli.store.kinds import (
    ContentKindSpec,
    bucket_index_keys,
    index_keys,
    kinds_for_bucket,
)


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
    """Render simple escaped HTML listing all indexed artifacts under `spec`."""
    title = html.escape(f"devops-cli store: {spec.name}")
    items = []
    for entry in entries:
        rel_href = entry.key.removeprefix(spec.prefix)
        items.append(
            f'    <li><a href="{html.escape(rel_href)}">{html.escape(entry.key)}</a>'
            f" ({entry.size} bytes)</li>"
        )
    list_body = "\n".join(items)
    doc = (
        "<!DOCTYPE html>\n"
        '<html lang="en">\n'
        "<head>\n"
        '  <meta charset="utf-8">\n'
        f"  <title>{title}</title>\n"
        "</head>\n"
        "<body>\n"
        f"  <h1>{title}</h1>\n"
        "  <ul>\n"
        f"{list_body}\n"
        "  </ul>\n"
        "</body>\n"
        "</html>\n"
    )
    return doc.encode("utf-8")


def render_bucket_index_json(bucket: str, entries: Sequence[BucketKindEntry]) -> bytes:
    """Render deterministic bucket-root `index.json` bytes."""
    payload = {
        "bucket": bucket,
        "kinds": [entry.to_dict() for entry in entries],
    }
    return (json.dumps(payload, indent=2, sort_keys=False) + "\n").encode("utf-8")


def render_bucket_index_html(bucket: str, entries: Sequence[BucketKindEntry]) -> bytes:
    """Render escaped HTML listing populated content kinds at a bucket root."""
    title = html.escape(f"devops-cli store: {bucket}")
    if entries:
        items = []
        for entry in entries:
            noun = "object" if entry.object_count == 1 else "objects"
            items.append(
                f'    <li><a href="{html.escape(entry.prefix)}">{html.escape(entry.kind)}</a>'
                f" ({entry.object_count} {noun})</li>"
            )
        body_block = "  <ul>\n" + "\n".join(items) + "\n  </ul>\n"
    else:
        body_block = "  <p>No reports have been published to this bucket yet.</p>\n"
    doc = (
        "<!DOCTYPE html>\n"
        '<html lang="en">\n'
        "<head>\n"
        '  <meta charset="utf-8">\n'
        '  <meta name="viewport" content="width=device-width, initial-scale=1">\n'
        f"  <title>{title}</title>\n"
        "  <style>\n"
        "    body { font-family: system-ui, sans-serif; margin: 3rem auto; max-width: 40rem; padding: 0 1rem; color: #1f2328; background: #ffffff; }\n"
        "    a { color: #0969da; }\n"
        "    @media (prefers-color-scheme: dark) { body { color: #e6edf3; background: #0d1117; } a { color: #58a6ff; } }\n"
        "  </style>\n"
        "</head>\n"
        "<body>\n"
        f"  <h1>{title}</h1>\n"
        f"{body_block}"
        "</body>\n"
        "</html>\n"
    )
    return doc.encode("utf-8")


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
