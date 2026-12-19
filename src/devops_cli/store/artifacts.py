"""Service job artifact publication to the private `reports-private` bucket (#10725)."""

from __future__ import annotations

import tempfile
from pathlib import Path

from devops_cli.config.settings import Settings, load_settings
from devops_cli.exceptions import StoreError, ValidationError
from devops_cli.github.repo_ref import RepoRef, is_name_segment
from devops_cli.security.sanitizer import redact_text
from devops_cli.store.kinds import ContentKindSpec, resolve_content_kind
from devops_cli.store.ops import (
    build_client_from_settings,
    compute_file_sha256,
    guess_content_type,
    require_s3_endpoint,
    upload_with_immutable_guard,
)
from devops_cli.store.sessions import with_store_retry

ARTIFACTS_KIND = "artifacts"
ARTIFACTS_BUCKET = "reports-private"


def _segment(value: str, field: str) -> str:
    if not is_name_segment(value):
        raise ValidationError(
            f"Artifact {field} '{value}' must be a single safe path segment.", field=field
        )
    return value


def artifact_store_prefix(repo: RepoRef, job: str, item: str, *, prefix: str | None = None) -> str:
    """Return `artifacts/<owner>/<name>/<job>/<item>/` using casefolded `RepoRef.path_parts`."""
    _segment(job, "job")
    _segment(item, "item")
    base = prefix if prefix is not None else resolve_content_kind(ARTIFACTS_KIND).prefix
    base = base if base.endswith("/") else f"{base}/"
    owner, name = repo.path_parts
    return f"{base}{owner}/{name}/{job}/{item}/"


def _require_artifacts_bucket(target: ContentKindSpec, *, key: str) -> None:
    """Refuse any artifact bucket other than private `reports-private` before any request."""
    if target.bucket != ARTIFACTS_BUCKET:
        raise StoreError(
            f"Refusing to publish an artifact to bucket '{target.bucket}'; "
            f"artifacts require private bucket '{ARTIFACTS_BUCKET}'.",
            bucket=target.bucket,
            key=key,
        )


def publish_artifact(
    text: str,
    *,
    repo: RepoRef,
    job: str,
    item: str,
    name: str,
    settings: Settings | None = None,
) -> str:
    """Mask `text`, upload it as one artifact and return its object key, or refuse with a reason."""
    cfg = settings or load_settings()
    if not cfg.artifacts.enabled:
        raise ValidationError(
            "Artifact publishing is off: set artifacts.enabled to true.", field="artifacts.enabled"
        )
    if job not in cfg.artifacts.jobs:
        raise ValidationError(
            f"Job '{job}' is not in artifacts.jobs; add it to publish artifacts.",
            field="artifacts.jobs",
        )
    _segment(name, "name")
    target = resolve_content_kind(ARTIFACTS_KIND)
    prefix = artifact_store_prefix(repo, job, item, prefix=target.prefix)
    key = f"{prefix}{name}"
    _require_artifacts_bucket(target, key=key)

    data = redact_text(text).encode("utf-8")
    if len(data) > cfg.artifacts.max_bytes:
        raise ValidationError(
            f"Artifact is {len(data)} bytes, over artifacts.max_bytes ({cfg.artifacts.max_bytes}).",
            field="artifacts.max_bytes",
        )

    require_s3_endpoint(cfg)
    client = build_client_from_settings(cfg)
    with tempfile.TemporaryDirectory() as tmp:
        source = Path(tmp) / name
        source.write_bytes(data)
        sha256 = compute_file_sha256(source)
        content_type = guess_content_type(source)
        with_store_retry(
            lambda: upload_with_immutable_guard(
                client, target, source, key, sha256=sha256, content_type=content_type, replace=False
            )
        )
    return key
