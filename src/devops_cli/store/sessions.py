"""Runner review session publication and read helpers backed by the private `cache` bucket (#4768)."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from tenacity import Retrying, retry_if_exception_type, stop_after_attempt, wait_exponential

from devops_cli.config.constants import (
    CONST_STORE_MULTIPART_BYTES,
    CONST_STORE_SESSION_UPLOAD_ATTEMPTS,
)
from devops_cli.config.settings import Settings, load_settings
from devops_cli.core import clock
from devops_cli.exceptions import StoreError, ValidationError
from devops_cli.github.repo_ref import RepoRef, is_name_segment
from devops_cli.store.client import StoreClient
from devops_cli.store.kinds import (
    CACHE_BUCKET,
    SESSION_STORE_PREFIX,
    ContentKindSpec,
    resolve_session_target,
)
from devops_cli.store.ops import (
    build_client_from_settings,
    compute_file_sha256,
    guess_content_type,
    require_s3_endpoint,
)


def session_store_prefix(
    repo: RepoRef,
    session_id: str,
    *,
    prefix: str = SESSION_STORE_PREFIX,
) -> str:
    """Return `sessions/<owner>/<repo>/<session-id>/` using casefolded `RepoRef.path_parts`."""
    if not is_name_segment(session_id):
        raise ValidationError(
            f"Session id '{session_id}' must be a single safe path segment.",
            field="session",
        )
    owner, name = repo.path_parts
    normalized_prefix = prefix if prefix.endswith("/") else f"{prefix}/"
    return f"{normalized_prefix}{owner}/{name}/{session_id}/"


def _require_cache_bucket(target: ContentKindSpec, *, key: str) -> None:
    """Refuse any session bucket other than private `cache` before sending any request."""
    if target.bucket != CACHE_BUCKET:
        raise StoreError(
            f"Refusing to access review session in bucket '{target.bucket}'; "
            f"review sessions require private bucket '{CACHE_BUCKET}'.",
            bucket=target.bucket,
            key=key,
        )


def with_store_retry[T](call: Callable[[], T]) -> T:
    """Run `call`, retrying a `StoreError` up to `CONST_STORE_SESSION_UPLOAD_ATTEMPTS` times."""
    for attempt in Retrying(
        stop=stop_after_attempt(CONST_STORE_SESSION_UPLOAD_ATTEMPTS),
        retry=retry_if_exception_type(StoreError),
        wait=wait_exponential(multiplier=0.05, min=0.05, max=0.2),
        sleep=clock.sleep,
        reraise=True,
    ):
        with attempt:
            return call()
    raise AssertionError("unreachable: tenacity reraises the last StoreError")  # pragma: no cover


def _upload_session_file_with_retry(
    client: StoreClient,
    *,
    bucket: str,
    key: str,
    file_path: Path,
    content_type: str,
    sha256: str,
) -> None:
    with_store_retry(
        lambda: client.upload_file(
            bucket,
            key,
            file_path,
            content_type=content_type,
            sha256=sha256,
            multipart_threshold=CONST_STORE_MULTIPART_BYTES,
            multipart_chunksize=CONST_STORE_MULTIPART_BYTES,
        )
    )


def publish_review_session(
    session_dir: Path,
    *,
    repo: RepoRef,
    session_id: str,
    settings: Settings | None = None,
) -> list[str]:
    """Upload every file of a published review session folder to `cache` at its relative path."""
    target = resolve_session_target()
    prefix = session_store_prefix(repo, session_id, prefix=target.prefix)
    _require_cache_bucket(target, key=prefix)

    cfg_settings = settings or load_settings()
    require_s3_endpoint(cfg_settings)
    client = build_client_from_settings(cfg_settings)

    files = sorted(path for path in session_dir.rglob("*") if path.is_file())
    uploaded_keys: list[str] = []
    for file_path in files:
        rel_path = file_path.relative_to(session_dir).as_posix()
        object_key = f"{prefix}{rel_path}"
        _upload_session_file_with_retry(
            client,
            bucket=target.bucket,
            key=object_key,
            file_path=file_path,
            content_type=guess_content_type(file_path),
            sha256=compute_file_sha256(file_path),
        )
        uploaded_keys.append(object_key)
    return uploaded_keys


def read_review_session_file(
    file_name: str,
    *,
    repo: RepoRef,
    session_id: str,
    settings: Settings | None = None,
) -> bytes | None:
    """Read one stored file of `session_id` from `cache`, returning `None` if absent or unconfigured."""
    if not is_name_segment(file_name):
        raise ValidationError(
            f"Session file '{file_name}' must be a safe file name.",
            field="file_name",
        )
    target = resolve_session_target()
    prefix = session_store_prefix(repo, session_id, prefix=target.prefix)
    _require_cache_bucket(target, key=prefix)

    cfg_settings = settings or load_settings()
    if not cfg_settings.store.s3_endpoint:
        return None
    client = build_client_from_settings(cfg_settings)
    key = f"{prefix}{file_name}"
    try:
        return client.get_bytes(target.bucket, key)
    except StoreError as exc:
        if exc.status_code == 404:
            return None
        raise
