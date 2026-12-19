"""Content-kind mappings and normalized object key helpers for the content store."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Final, Literal

from devops_cli.exceptions import ValidationError


@dataclass(frozen=True)
class ContentKindSpec:
    """Bucket, prefix, visibility, and immutability policy for one store content kind."""

    name: str
    bucket: str
    prefix: str
    visibility: Literal["web", "private"]
    immutable: bool
    listed_in_bucket_index: bool = True


CONTENT_KINDS: Final[dict[str, ContentKindSpec]] = {
    "review-window": ContentKindSpec(
        name="review-window",
        bucket="reports",
        prefix="windows/",
        visibility="web",
        immutable=True,
    ),
    "study": ContentKindSpec(
        name="study",
        bucket="reports-private",
        prefix="studies/",
        visibility="private",
        immutable=True,
    ),
    "review-session": ContentKindSpec(
        name="review-session",
        bucket="reports-private",
        prefix="sessions/",
        visibility="private",
        immutable=False,
    ),
    "project-review": ContentKindSpec(
        name="project-review",
        bucket="reports",
        prefix="project-review/",
        visibility="web",
        immutable=True,
    ),
    "project-review-private": ContentKindSpec(
        name="project-review-private",
        bucket="reports-private",
        prefix="project-review/",
        visibility="private",
        immutable=True,
    ),
    "project-review-version": ContentKindSpec(
        name="project-review-version",
        bucket="reports",
        prefix="project-review/version/",
        visibility="web",
        immutable=True,
    ),
    "project-review-version-private": ContentKindSpec(
        name="project-review-version-private",
        bucket="reports-private",
        prefix="project-review/version/",
        visibility="private",
        immutable=True,
    ),
    "report-assets": ContentKindSpec(
        name="report-assets",
        bucket="reports",
        prefix="assets/",
        visibility="web",
        immutable=False,
        listed_in_bucket_index=False,
    ),
    "report-assets-private": ContentKindSpec(
        name="report-assets-private",
        bucket="reports-private",
        prefix="assets/",
        visibility="private",
        immutable=False,
        listed_in_bucket_index=False,
    ),
    "artifacts": ContentKindSpec(
        name="artifacts",
        bucket="reports-private",
        prefix="artifacts/",
        visibility="private",
        immutable=True,
    ),
    "gateway-failures": ContentKindSpec(
        name="gateway-failures",
        bucket="reports-private",
        prefix="gateway-failures/",
        visibility="private",
        immutable=False,
    ),
}

CACHE_BUCKET: Final[str] = "cache"
SESSION_STORE_PREFIX: Final[str] = "sessions/"
SESSION_STORE_TARGET: Final[ContentKindSpec] = ContentKindSpec(
    name="cache",
    bucket=CACHE_BUCKET,
    prefix=SESSION_STORE_PREFIX,
    visibility="private",
    immutable=False,
)


def resolve_session_target() -> ContentKindSpec:
    """Return the private `cache` target for runner review session storage (#4768)."""
    return SESSION_STORE_TARGET


def resolve_content_kind(kind: str) -> ContentKindSpec:
    """Look up a content kind specification or raise `ValidationError`."""
    spec = CONTENT_KINDS.get(kind)
    if spec is None:
        valid = ", ".join(sorted(CONTENT_KINDS))
        raise ValidationError(
            f"Unknown content kind '{kind}'. Expected one of: {valid}.",
            field="kind",
        )
    return spec


def full_object_key(spec: ContentKindSpec, key: str) -> str:
    """Normalize an object key under `spec.prefix` and reject parent traversal."""
    normalized = key.strip().lstrip("/")
    if not normalized:
        raise ValidationError("Object key must not be empty.", field="key")
    parts = [part for part in normalized.split("/") if part]
    if any(part in {".", ".."} for part in parts):
        raise ValidationError(
            f"Object key '{key}' must not contain '.' or '..' path segments.",
            field="key",
        )
    joined = "/".join(parts)
    if joined.startswith(spec.prefix):
        return joined
    return f"{spec.prefix}{joined}"


def index_keys(spec: ContentKindSpec) -> tuple[str, str]:
    """Return the `(index.html, index.json)` object keys at the root of `spec.prefix`."""
    return (f"{spec.prefix}index.html", f"{spec.prefix}index.json")


BUCKET_INDEX_HTML: Final[str] = "index.html"
BUCKET_INDEX_JSON: Final[str] = "index.json"


def bucket_index_keys() -> tuple[str, str]:
    """Return the `(index.html, index.json)` object keys at a bucket root."""
    return (BUCKET_INDEX_HTML, BUCKET_INDEX_JSON)


def kinds_for_bucket(bucket: str) -> tuple[ContentKindSpec, ...]:
    """Return all content kinds stored in `bucket`, ordered deterministically by prefix and name."""
    matched = [spec for spec in CONTENT_KINDS.values() if spec.bucket == bucket]
    return tuple(sorted(matched, key=lambda spec: (spec.prefix, spec.name)))
