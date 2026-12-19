"""Tests for publishing Service job artifacts to the private object store (#10725)."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import pytest

from devops_cli.config.constants import CONST_STORE_SESSION_UPLOAD_ATTEMPTS
from devops_cli.config.settings import Settings, load_settings
from devops_cli.exceptions import StoreError, ValidationError
from devops_cli.github.repo_ref import RepoRef
from devops_cli.store.artifacts import artifact_store_prefix, publish_artifact
from devops_cli.store.kinds import ContentKindSpec, resolve_content_kind
from tests.support.fakes.clock import ClockFake
from tests.support.fakes.keyring import FakeKeyring
from tests.support.fakes.store import InMemoryStoreClient

pytestmark = pytest.mark.usefixtures("refuse_requests")

_REPO = RepoRef("Dan-Petty/Devops-Cli")
_PREFIX = "artifacts/dan-petty/devops-cli/research/issue-1/"


def _settings(
    config: Callable[..., Path],
    keyring_store: FakeKeyring,
    *,
    enabled: bool = True,
    jobs: list[str] | None = None,
    max_bytes: int = 1000,
) -> Settings:
    keyring_store.values["store_access_key_id"] = "ak"
    keyring_store.values["store_secret_access_key"] = "sk"
    config(
        {
            "store": {"s3_endpoint": "https://s3.example.com"},
            "artifacts": {
                "enabled": enabled,
                "jobs": ["research"] if jobs is None else jobs,
                "max_bytes": max_bytes,
            },
        }
    )
    return load_settings()


def test_artifacts_kind_is_private_immutable_in_reports_private() -> None:
    """The `artifacts` kind owns the bucket and the prefix."""
    spec = resolve_content_kind("artifacts")
    assert (spec.bucket, spec.prefix, spec.visibility, spec.immutable) == (
        "reports-private",
        "artifacts/",
        "private",
        True,
    )


def test_prefix_is_casefolded_and_validates_each_segment() -> None:
    """The prefix has owner, name, job and item, and refuses an unsafe segment."""
    assert artifact_store_prefix(_REPO, "research", "issue-1") == _PREFIX
    with pytest.raises(ValidationError, match="safe path segment"):
        artifact_store_prefix(_REPO, "../x", "issue-1")
    with pytest.raises(ValidationError, match="safe path segment"):
        artifact_store_prefix(_REPO, "research", "a/b")


def test_disabled_setting_refuses_with_reason(
    config: Callable[..., Path], keyring_store: FakeKeyring, store_client: InMemoryStoreClient
) -> None:
    """`artifacts.enabled=false` refuses a publish and sends no request."""
    settings = _settings(config, keyring_store, enabled=False)
    with pytest.raises(ValidationError, match=r"artifacts\.enabled"):
        publish_artifact(
            "text", repo=_REPO, job="research", item="issue-1", name="r.md", settings=settings
        )
    assert store_client.calls == []


def test_unlisted_job_is_refused(
    config: Callable[..., Path], keyring_store: FakeKeyring, store_client: InMemoryStoreClient
) -> None:
    """A job outside `artifacts.jobs` is refused, and an empty list allows none."""
    for jobs in (["review"], []):
        settings = _settings(config, keyring_store, jobs=jobs)
        with pytest.raises(ValidationError, match=r"artifacts\.jobs"):
            publish_artifact(
                "text", repo=_REPO, job="research", item="issue-1", name="r.md", settings=settings
            )
    assert store_client.calls == []


def test_oversize_artifact_is_refused(
    config: Callable[..., Path], keyring_store: FakeKeyring, store_client: InMemoryStoreClient
) -> None:
    """An artifact over `artifacts.max_bytes` is refused with the limit in the reason."""
    settings = _settings(config, keyring_store, max_bytes=10)
    with pytest.raises(ValidationError, match=r"artifacts\.max_bytes"):
        publish_artifact(
            "x" * 11, repo=_REPO, job="research", item="issue-1", name="r.md", settings=settings
        )
    assert store_client.calls == []


def test_publish_writes_key_under_artifacts_in_kind_bucket(
    config: Callable[..., Path], keyring_store: FakeKeyring, store_client: InMemoryStoreClient
) -> None:
    """A publish writes `artifacts/<owner>/<name>/<job>/<item>/<name>` in `reports-private`."""
    settings = _settings(config, keyring_store)
    key = publish_artifact(
        "# Report", repo=_REPO, job="research", item="issue-1", name="report.md", settings=settings
    )
    puts = store_client.calls_for("PutObject")
    assert (key, [(c.bucket, c.key) for c in puts]) == (
        f"{_PREFIX}report.md",
        [("reports-private", f"{_PREFIX}report.md")],
    )


def test_masked_secret_is_absent_from_uploaded_bytes(
    config: Callable[..., Path], keyring_store: FakeKeyring, store_client: InMemoryStoreClient
) -> None:
    """The text passes the masker before the upload."""
    settings = _settings(config, keyring_store)
    secret = "ghp_" + "a1B2c3D4e5F6g7H8i9J0k1L2m3N4o5P6q7R8"
    key = publish_artifact(
        f"token {secret} end",
        repo=_REPO,
        job="research",
        item="issue-1",
        name="r.md",
        settings=settings,
    )
    stored = store_client.objects[("reports-private", key)].data
    assert (secret.encode() in stored, b"end" in stored) == (False, True)


def test_wrong_bucket_is_refused(
    config: Callable[..., Path],
    keyring_store: FakeKeyring,
    store_client: InMemoryStoreClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A kind bucket other than `reports-private` is refused before any request."""
    from devops_cli.store import artifacts

    settings = _settings(config, keyring_store)
    monkeypatch.setattr(
        artifacts,
        "resolve_content_kind",
        lambda _kind: ContentKindSpec(
            name="artifacts",
            bucket="reports",
            prefix="artifacts/",
            visibility="web",
            immutable=True,
        ),
    )
    with pytest.raises(StoreError, match="reports-private"):
        publish_artifact(
            "t", repo=_REPO, job="research", item="issue-1", name="r.md", settings=settings
        )
    assert store_client.calls == []


def test_store_error_retries_session_attempt_count(
    config: Callable[..., Path],
    keyring_store: FakeKeyring,
    store_client: InMemoryStoreClient,
    clock: ClockFake,
) -> None:
    """A `StoreError` retries up to the attempt count of a session upload, then raises."""
    settings = _settings(config, keyring_store)
    store_client.failing_operations["PutObject"] = "connection reset"
    with pytest.raises(StoreError, match="connection reset"):
        publish_artifact(
            "t", repo=_REPO, job="research", item="issue-1", name="r.md", settings=settings
        )
    assert len(store_client.calls_for("PutObject")) == CONST_STORE_SESSION_UPLOAD_ATTEMPTS
