"""Unit tests for content-kind mappings, pending queue persistence, gauge updates, and indexes."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from devops_cli.exceptions import ValidationError
from devops_cli.store.indexes import rebuild_bucket_index, rebuild_kind_indexes
from devops_cli.store.kinds import (
    CONTENT_KINDS,
    bucket_index_keys,
    full_object_key,
    index_keys,
    kinds_for_bucket,
    resolve_content_kind,
)
from devops_cli.store.queue import (
    PendingUpload,
    append_pending_upload,
    read_pending_uploads,
    write_pending_uploads,
)
from tests.support.fakes.otlp import FakeCollector
from tests.support.fakes.store import InMemoryStoreClient


def test_content_kind_lookup_resolves_buckets_prefixes_visibility_and_immutability() -> None:
    """Each known content kind maps to its bucket, prefix, visibility, and immutability."""
    study = resolve_content_kind("study")
    window = resolve_content_kind("review-window")
    session = resolve_content_kind("review-session")

    assert (study.bucket, study.prefix, study.visibility, study.immutable) == (
        "reports-private",
        "studies/",
        "private",
        True,
    )
    assert (window.bucket, window.prefix, window.visibility, window.immutable) == (
        "reports",
        "windows/",
        "web",
        True,
    )
    assert (session.bucket, session.prefix, session.visibility, session.immutable) == (
        "reports-private",
        "sessions/",
        "private",
        False,
    )
    assert set(CONTENT_KINDS) == {
        "review-window",
        "study",
        "review-session",
        "project-review",
        "project-review-private",
        "project-review-version",
        "project-review-version-private",
        "report-assets",
        "report-assets-private",
        "gateway-failures",
        "artifacts",
    }
    assert (
        resolve_content_kind("report-assets").bucket,
        resolve_content_kind("report-assets").prefix,
        resolve_content_kind("report-assets").listed_in_bucket_index,
    ) == ("reports", "assets/", False)
    assert (
        resolve_content_kind("report-assets-private").bucket,
        resolve_content_kind("report-assets-private").prefix,
        resolve_content_kind("report-assets-private").listed_in_bucket_index,
    ) == ("reports-private", "assets/", False)
    assert (
        resolve_content_kind("project-review").bucket,
        resolve_content_kind("project-review").prefix,
        resolve_content_kind("project-review").visibility,
        resolve_content_kind("project-review").immutable,
    ) == ("reports", "project-review/", "web", True)
    assert (
        resolve_content_kind("project-review-private").bucket,
        resolve_content_kind("project-review-private").prefix,
        resolve_content_kind("project-review-private").visibility,
        resolve_content_kind("project-review-private").immutable,
    ) == ("reports-private", "project-review/", "private", True)
    assert (
        resolve_content_kind("project-review-version").prefix,
        resolve_content_kind("project-review-version-private").bucket,
    ) == ("project-review/version/", "reports-private")


def test_resolve_content_kind_rejects_unknown_kind() -> None:
    """Unknown content kinds raise ValidationError rather than guessing a bucket."""
    with pytest.raises(ValidationError) as raised:
        resolve_content_kind("unknown-kind")
    assert "unknown-kind" in raised.value.message


def test_full_object_key_normalizes_prefix_and_rejects_traversal() -> None:
    """Keys normalize under their kind prefix and refuse parent directory traversal."""
    study = resolve_content_kind("study")
    assert full_object_key(study, "report.json") == "studies/report.json"
    assert full_object_key(study, "studies/report.json") == "studies/report.json"
    assert index_keys(study) == ("studies/index.html", "studies/index.json")

    with pytest.raises(ValidationError) as raised:
        full_object_key(study, "../secret.txt")
    assert ".." in raised.value.message


def test_pending_queue_append_and_drain_emit_pending_uploads_gauge(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, otlp: FakeCollector
) -> None:
    """Appending and draining the queue emits `devops_cli_store_pending_uploads` at 1 then 0."""
    monkeypatch.setenv("DEVOPS_CLI_DATA_DIR", str(tmp_path / "data"))
    artifact = tmp_path / "study.json"
    artifact.write_text('{"ok": true}\n', encoding="utf-8")

    entry = PendingUpload(
        kind="study",
        local_path=str(artifact),
        key="studies/study.json",
        sha256="abc123",
        content_type="application/json",
    )
    count_after_append = append_pending_upload(entry)
    assert count_after_append == 1
    assert [value for _attrs, value in otlp.points("devops_cli_store_pending_uploads")] == [1.0]
    queued = read_pending_uploads()
    assert [(item.kind, item.key, item.sha256) for item in queued] == [
        ("study", "studies/study.json", "abc123")
    ]

    count_after_drain = write_pending_uploads([])
    assert count_after_drain == 0
    assert read_pending_uploads() == []

    values = [value for _attrs, value in otlp.points("devops_cli_store_pending_uploads")]
    assert values == [1.0, 0.0]


def test_rebuild_kind_indexes_merges_lagging_listing_with_newly_written_keys(
    store_client: InMemoryStoreClient, tmp_path: Path
) -> None:
    """Index pages include newly written keys even when ListObjectsV2 omits them."""
    store_client.omit_recent_uploads_from_list = True
    window_spec = resolve_content_kind("review-window")
    store_client.seed(
        "reports",
        "windows/2026-10/report.html",
        b"<html>old</html>",
        content_type="text/html",
        sha256="oldsha",
    )

    payload = b"<html>new</html>"
    new_file = tmp_path / "2026-11.html"
    new_file.write_bytes(payload)
    bound = store_client.bind(endpoint_url="https://s3.example.com")
    bound.upload_file(
        "reports",
        "windows/2026-11/report.html",
        new_file,
        content_type="text/html",
        sha256="newsha",
    )

    rebuild_kind_indexes(
        bound,
        window_spec,
        written_objects=[
            ("windows/2026-11/report.html", len(payload), "newsha", "text/html"),
        ],
    )

    html_obj = store_client.objects[("reports", "windows/index.html")]
    json_obj = store_client.objects[("reports", "windows/index.json")]
    parsed = json.loads(json_obj.data.decode("utf-8"))
    listed_keys = [row["key"] for row in parsed["objects"]]

    assert listed_keys == ["windows/2026-10/report.html", "windows/2026-11/report.html"]
    html_text = html_obj.data.decode("utf-8")
    assert "windows/2026-10/report.html" in html_text
    assert "windows/2026-11/report.html" in html_text


def test_guess_content_type_adds_utf8_charset_to_text_types(tmp_path: Path) -> None:
    """Text MIME types receive `; charset=utf-8` while binary/JSON types stay concise."""
    from devops_cli.store.ops import guess_content_type

    assert guess_content_type(tmp_path / "index.html") == "text/html; charset=utf-8"
    assert guess_content_type(tmp_path / "notes.txt") == "text/plain; charset=utf-8"
    assert guess_content_type(tmp_path / "data.json") == "application/json"


def test_bucket_index_helpers_and_rebuild_writes_root_index_with_populated_kinds(
    store_client: InMemoryStoreClient, tmp_path: Path
) -> None:
    """Rebuilding a kind index also writes bucket-root index.html/index.json for populated kinds only."""
    assert bucket_index_keys() == ("index.html", "index.json")
    assert [spec.name for spec in kinds_for_bucket("reports")] == [
        "report-assets",
        "project-review",
        "project-review-version",
        "review-window",
    ]
    assert [spec.name for spec in kinds_for_bucket("artifacts")] == ["artifacts"]
    assert [spec.name for spec in kinds_for_bucket("reports-private")] == [
        "report-assets-private",
        "gateway-failures",
        "project-review-private",
        "project-review-version-private",
        "review-session",
        "study",
    ]

    store_client.omit_recent_uploads_from_list = True
    store_client.seed(
        "reports",
        "windows/2026-10/report.html",
        b"<html>old</html>",
        content_type="text/html; charset=utf-8",
        sha256="oldsha",
    )
    store_client.seed(
        "reports",
        "windows/index.html",
        b"<html>windows index</html>",
        content_type="text/html; charset=utf-8",
    )

    payload = b"<html>review</html>"
    review_file = tmp_path / "review.html"
    review_file.write_bytes(payload)
    bound = store_client.bind(endpoint_url="https://s3.example.com")
    bound.upload_file(
        "reports",
        "project-review/dan-petty/demo/2026-W47/index.html",
        review_file,
        content_type="text/html; charset=utf-8",
        sha256="revsha",
    )

    rebuild_kind_indexes(
        bound,
        resolve_content_kind("project-review"),
        written_objects=[
            (
                "project-review/dan-petty/demo/2026-W47/index.html",
                len(payload),
                "revsha",
                "text/html; charset=utf-8",
            ),
        ],
    )

    root_html = store_client.objects[("reports", "index.html")].data.decode("utf-8")
    root_json = json.loads(store_client.objects[("reports", "index.json")].data.decode("utf-8"))

    assert root_json == {
        "bucket": "reports",
        "kinds": [
            {
                "kind": "project-review",
                "prefix": "project-review/",
                "href": "project-review/",
                "object_count": 1,
            },
            {
                "kind": "review-window",
                "prefix": "windows/",
                "href": "windows/",
                "object_count": 1,
            },
        ],
    }
    assert 'href="project-review/"' in root_html
    assert 'href="windows/"' in root_html
    assert 'href="project-review/version/"' not in root_html


def test_rebuild_bucket_index_distinguishes_nested_prefixes_and_handles_empty_bucket(
    store_client: InMemoryStoreClient,
) -> None:
    """Nested prefixes count separately and an empty bucket still writes valid root index files."""
    bound = store_client.bind(endpoint_url="https://s3.example.com")

    rebuild_bucket_index(bound, "reports-private")
    empty_json = json.loads(
        store_client.objects[("reports-private", "index.json")].data.decode("utf-8")
    )
    empty_html = store_client.objects[("reports-private", "index.html")].data.decode("utf-8")
    assert empty_json == {"bucket": "reports-private", "kinds": []}
    assert "No reports have been published" in empty_html

    store_client.seed(
        "reports",
        "project-review/version/dan-petty/demo/v1..v2/index.html",
        b"<html/>",
        content_type="text/html; charset=utf-8",
    )
    store_client.seed(
        "reports",
        "project-review/version/index.html",
        b"<html/>",
        content_type="text/html; charset=utf-8",
    )

    rebuild_bucket_index(bound, "reports")
    nested_json = json.loads(store_client.objects[("reports", "index.json")].data.decode("utf-8"))
    assert nested_json == {
        "bucket": "reports",
        "kinds": [
            {
                "kind": "project-review-version",
                "prefix": "project-review/version/",
                "href": "project-review/version/",
                "object_count": 1,
            }
        ],
    }
