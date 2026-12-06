"""Tests for storing and reading runner review sessions in the object store (#4768)."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from devops_cli.ai.mcp.server import review_findings as mcp_review_findings
from devops_cli.ai.review.flags import resolve_stage_flags
from devops_cli.ai.review.runner import ReviewClients, execute_review_workflow
from devops_cli.ai.review_schema import ReviewSessionPayload, SavedFinding
from devops_cli.commands.review import list_findings
from devops_cli.config.settings import load_settings
from devops_cli.core.repo import reset_repo_caches
from devops_cli.dry_run import get_dry_run_class
from devops_cli.exceptions.store import StoreError
from devops_cli.github.repo_ref import RepoRef
from devops_cli.review.session import ReviewSessionStore, new_session_name
from devops_cli.store.kinds import ContentKindSpec
from tests.support.fakes.clock import ClockFake
from tests.support.fakes.keyring import FakeKeyring
from tests.support.fakes.mcp_dispatcher import DispatcherFake
from tests.support.fakes.process import ProcessAnswer, ProcessFake
from tests.support.fakes.store import InMemoryStoreClient

pytestmark = pytest.mark.usefixtures("refuse_requests")

_ENDPOINT = "https://s3.example.com"
_ORIGIN_URL = "https://github.com/Dan-Petty/Devops-Cli.git"
_EXPECTED_PREFIX_ROOT = "sessions/dan-petty/devops-cli"


def _seed_checkout(tmp_path: Path, process_fake: ProcessFake) -> Path:
    repo_dir = (tmp_path / "repo").resolve()
    (repo_dir / ".git").mkdir(parents=True)
    (repo_dir / "app.py").write_text('print("hello")\n', encoding="utf-8")
    reset_repo_caches()
    process_fake.answer(
        lambda call: call.argv[:3] == ("git", "remote", "get-url"),
        ProcessAnswer(stdout=f"{_ORIGIN_URL}\n"),
    )
    return repo_dir


def _configure(
    config: Callable[..., Path],
    keyring_store: FakeKeyring,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    *,
    in_runner: bool = False,
) -> Path:
    data_dir = tmp_path / "data"
    monkeypatch.setenv("DEVOPS_CLI_DATA_DIR", str(data_dir))
    keyring_store.values["store_access_key_id"] = "ak"
    keyring_store.values["store_secret_access_key"] = "sk"
    cfg: dict[str, Any] = {"store": {"s3_endpoint": _ENDPOINT}}
    if in_runner:
        cfg["roadmap"] = {"implement": {"in_runner": True}}
    config(cfg)
    return data_dir


def _finding_payload(title: str) -> bytes:
    payload = ReviewSessionPayload(
        findings=[
            SavedFinding(
                title=title,
                severity="HIGH",
                location="app.py:1",
                description="Example stored finding.",
                status="UNVERIFIED",
            )
        ]
    )
    return payload.model_dump_json(indent=2).encode("utf-8")


def test_runner_review_uploads_all_session_files_to_cache_and_keeps_local(
    tmp_path: Path,
    config: Callable[..., Path],
    keyring_store: FakeKeyring,
    store_client: InMemoryStoreClient,
    process_fake: ProcessFake,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Runner reviews upload every published session file to `cache` and keep the local folder."""
    repo_dir = _seed_checkout(tmp_path, process_fake)
    _configure(config, keyring_store, monkeypatch, tmp_path, in_runner=True)
    session_id = new_session_name()
    target_file = repo_dir / "app.py"
    pages = [f"### File: app.py\n{target_file.read_text(encoding='utf-8')}"]

    execute_review_workflow(
        pages,
        "Path review",
        False,
        ReviewClients(),
        target_type="path",
        target_ref=str(target_file),
        target_dir=repo_dir,
        stage_flags=resolve_stage_flags(no_static_scan=True, no_group_analysis=True),
        session_id=session_id,
        in_runner=True,
    )

    local_dir = ReviewSessionStore.root() / session_id
    expected_prefix = f"{_EXPECTED_PREFIX_ROOT}/{session_id}/"
    local_relpaths = sorted(
        p.relative_to(local_dir).as_posix() for p in local_dir.rglob("*") if p.is_file()
    )
    puts = store_client.calls_for("PutObject")

    assert (
        local_dir.is_dir(),
        "findings.json" in local_relpaths,
        "review.md" in local_relpaths,
        "findings.sarif" in local_relpaths,
        any(rel.startswith("files/") for rel in local_relpaths),
        all(call.bucket == "cache" for call in puts),
        sorted(call.key for call in puts),
    ) == (
        True,
        True,
        True,
        True,
        True,
        True,
        [f"{expected_prefix}{rel}" for rel in local_relpaths],
    )


def test_session_publisher_refuses_non_cache_bucket_and_writes_no_lifecycle(
    tmp_path: Path,
    config: Callable[..., Path],
    keyring_store: FakeKeyring,
    store_client: InMemoryStoreClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The publisher takes the bucket from `cache`, refuses `reports`, and writes no lifecycle."""
    from devops_cli.store import sessions as session_store

    _configure(config, keyring_store, monkeypatch, tmp_path)
    session_dir = tmp_path / "sess"
    (session_dir / "files").mkdir(parents=True)
    (session_dir / "findings.json").write_text("{}", encoding="utf-8")
    (session_dir / "files" / "a.json").write_text("{}", encoding="utf-8")

    with monkeypatch.context() as mp:
        mp.setattr(
            session_store,
            "resolve_session_target",
            lambda: ContentKindSpec(
                name="reports",
                bucket="reports",
                prefix="sessions/",
                visibility="web",
                immutable=False,
            ),
        )
        with pytest.raises(StoreError) as exc_info:
            session_store.publish_review_session(
                session_dir,
                repo=RepoRef("Dan-Petty/Devops-Cli"),
                session_id="01TESTSESSION0000000000000",
            )
    assert ("reports" in str(exc_info.value), store_client.calls) == (True, [])

    # With default cache target, no lifecycle operations are invoked.
    original_build = session_store.build_client_from_settings

    def tracking_build(*args: Any, **kwargs: Any) -> Any:
        client = original_build(*args, **kwargs)
        assert not hasattr(client, "put_bucket_lifecycle")
        assert not hasattr(client, "put_bucket_lifecycle_configuration")
        return client

    monkeypatch.setattr(session_store, "build_client_from_settings", tracking_build)
    uploaded = session_store.publish_review_session(
        session_dir,
        repo=RepoRef("Dan-Petty/Devops-Cli"),
        session_id="01TESTSESSION0000000000000",
        settings=load_settings(),
    )
    assert (len(uploaded), [c.bucket for c in store_client.calls_for("PutObject")]) == (
        2,
        ["cache", "cache"],
    )


def test_runner_exits_nonzero_and_keeps_local_session_when_store_upload_fails(
    tmp_path: Path,
    cli: Callable[..., Any],
    config: Callable[..., Path],
    keyring_store: FakeKeyring,
    store_client: InMemoryStoreClient,
    process_fake: ProcessFake,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """When every store upload retry fails, the runner review exits nonzero and keeps local files."""
    repo_dir = _seed_checkout(tmp_path, process_fake)
    _configure(config, keyring_store, monkeypatch, tmp_path, in_runner=True)
    monkeypatch.chdir(repo_dir)
    store_client.failing_operations["PutObject"] = "connection reset"

    result = cli(
        "review",
        "path",
        str(repo_dir / "app.py"),
        "--no-static-scan",
        "--no-group-analysis",
    )

    sessions = ReviewSessionStore.sessions()
    assert (
        result.exit_code != 0,
        len(sessions) == 1,
        sessions[0].findings_path.is_file(),
        len(store_client.calls_for("PutObject")) > 1,
    ) == (True, True, True, True)


def test_review_findings_and_mcp_read_stored_session_with_local_precedence(
    tmp_path: Path,
    cli: Callable[..., Any],
    config: Callable[..., Path],
    keyring_store: FakeKeyring,
    store_client: InMemoryStoreClient,
    process_fake: ProcessFake,
    mcp_dispatcher: DispatcherFake,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """CLI and MCP read from store when local is absent, and prefer local without store reads.

    The MCP tool hands `review findings` to the dispatcher, and the command is the one that the
    CLI half of this test proves.
    """
    repo_dir = _seed_checkout(tmp_path, process_fake)
    _configure(config, keyring_store, monkeypatch, tmp_path)
    monkeypatch.chdir(repo_dir)
    session_id = new_session_name()
    prefix = f"{_EXPECTED_PREFIX_ROOT}/{session_id}"

    store_client.seed("cache", f"{prefix}/findings.json", _finding_payload("Stored finding title"))
    store_client.seed(
        "cache", f"{prefix}/candidates.json", _finding_payload("Stored candidate title")
    )

    res_cli = cli("review", "findings", session_id)
    res_cand = cli("review", "findings", session_id, "--candidates")
    mcp_dispatcher.answer("Stored finding title")
    res_mcp = mcp_review_findings(session=session_id)

    assert (
        res_cli.exit_code,
        "Stored finding title" in res_cli.output,
        "Stored candidate title" in res_cand.output,
        "Stored finding title" in res_mcp,
        mcp_dispatcher.last.sub_args == ("review", "findings", session_id),
        not (ReviewSessionStore.root() / session_id).exists(),
        store_client.calls_for("PutObject"),
    ) == (0, True, True, True, True, True, [])

    # Local copy takes precedence with zero store reads.
    store_client.calls.clear()
    local_sess = ReviewSessionStore.session(session_id)
    local_sess.create()
    local_sess.write_findings(
        ReviewSessionPayload(
            findings=[
                SavedFinding(
                    title="Local finding title",
                    severity="LOW",
                    location="app.py:1",
                    description="Local.",
                )
            ]
        )
    )
    local_sess.publish()

    res_local = cli("review", "findings", session_id)
    assert (res_local.exit_code, "Local finding title" in res_local.output, store_client.calls) == (
        0,
        True,
        [],
    )


def test_review_findings_missing_session_dry_run_and_local_only_verify(
    tmp_path: Path,
    cli: Callable[..., Any],
    config: Callable[..., Path],
    keyring_store: FakeKeyring,
    store_client: InMemoryStoreClient,
    process_fake: ProcessFake,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Missing session names both places; dry-run prints planned GET; verify stays local-only."""
    repo_dir = _seed_checkout(tmp_path, process_fake)
    _configure(config, keyring_store, monkeypatch, tmp_path)
    monkeypatch.chdir(repo_dir)
    session_id = new_session_name()
    prefix = f"{_EXPECTED_PREFIX_ROOT}/{session_id}/"

    help_res = cli("review", "findings", "--help")
    dry_res = cli("review", "findings", session_id, "--dry-run")
    dry_run_calls = list(store_client.calls)
    missing_res = cli("review", "findings", session_id)

    assert (
        get_dry_run_class(list_findings) == "request-plan",
        "--dry-run" in help_res.output,
        dry_res.exit_code == 0,
        prefix in dry_res.output,
        dry_run_calls == [],
        missing_res.exit_code == 0,
        str(ReviewSessionStore.root()) in missing_res.output,
        prefix in missing_res.output,
    ) == (True, True, True, True, True, True, True, True)

    # Verify must fail locally even when store holds findings.json, making zero store calls.
    store_client.calls.clear()
    store_client.seed("cache", f"{prefix}findings.json", _finding_payload("Stored only"))
    verify_res = cli("review", "verify", session_id, "--index", "1", "--status", "VERIFIED")
    assert (verify_res.exit_code, store_client.calls) == (1, [])


def test_a_failed_session_upload_is_tried_three_times_with_waits_on_the_clock_seam(
    tmp_path: Path,
    config: Callable[..., Path],
    keyring_store: FakeKeyring,
    store_client: InMemoryStoreClient,
    monkeypatch: pytest.MonkeyPatch,
    clock: ClockFake,
) -> None:
    """A store that answers 503 gets three uploads of the file, with a wait of 0.05 s and one of
    0.1 s between them, and then the publisher raises the error."""
    from devops_cli.store import sessions as session_store

    _configure(config, keyring_store, monkeypatch, tmp_path)
    session_dir = tmp_path / "sess"
    session_dir.mkdir()
    (session_dir / "findings.json").write_text("{}", encoding="utf-8")
    store_client.failing_operations["PutObject"] = 503

    with pytest.raises(StoreError, match="503"):
        session_store.publish_review_session(
            session_dir,
            repo=RepoRef("Dan-Petty/Devops-Cli"),
            session_id="01TESTSESSION0000000000000",
            settings=load_settings(),
        )

    assert (len(store_client.calls_for("PutObject")), clock.waits) == (3, [0.05, 0.1])
