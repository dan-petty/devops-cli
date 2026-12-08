"""Tests for publishing project reviews to the content store and GitHub (#4733)."""

from __future__ import annotations

import json
import socket
import threading
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest

from devops_cli.config.constants import (
    CONST_GITHUB_COMMENT_MAX_CHARS,
    CONST_ROADMAP_BRAIN_TRACKER_MARKER,
    CONST_ROADMAP_EPIC_LABEL,
)
from devops_cli.config.settings import load_settings
from devops_cli.exceptions import (
    ConfigurationError,
    StoreError,
    StoreImmutablePathError,
)
from devops_cli.roadmap.project_review.data import (
    Collection,
    Fact,
    FactStatus,
    ReviewData,
    ReviewWindow,
    WindowKind,
    write_review,
)
from devops_cli.roadmap.project_review.publish import publish_review
from tests.support.fakes.github import GitHubApiFake, github_json
from tests.support.fakes.keyring import FakeKeyring
from tests.support.fakes.store import InMemoryStoreClient

REPO = "example/project"
PRIVATE_REPO = "example/secret-project"
STORE_ENDPOINT = "https://s3.example.com"
WEB_BASE = "https://files.example.com"


@pytest.fixture(autouse=True)
def _store_keyring(keyring_store: FakeKeyring) -> None:
    keyring_store.values["store_access_key_id"] = "test-ak"
    keyring_store.values["store_secret_access_key"] = "test-sk"


def _sample_data(
    *,
    repo: str = REPO,
    kind: WindowKind = WindowKind.WEEK,
    window_id: str = "2026-W47",
    fact_value: int = 9,
    candidates: list[int] | None = None,
) -> ReviewData:
    start = datetime(2026, 11, 16, 0, 0, tzinfo=UTC)
    end = start + timedelta(days=7)
    facts = [
        Fact(
            id="listing.issues_opened",
            section="activity",
            value=fact_value,
            unit="issues",
            n=None,
            source="listing",
            query="repos/{repo}/issues?state=all",
            definition="Issues opened in the window.",
            read_at=end,
            status=FactStatus.OK,
        ),
        Fact(
            id="git.commit_types",
            section="changes",
            value={"feat": fact_value, "fix": 2},
            unit="commits",
            n=fact_value + 2,
            source="git",
            query="git log",
            definition="Commits by type in the window.",
            read_at=end,
            status=FactStatus.OK,
        ),
    ]
    if candidates is not None:
        facts.append(
            Fact(
                id="intake.candidates",
                section="intake",
                value=candidates,
                unit="issues",
                n=len(candidates),
                source="listing",
                query="candidates",
                definition="Brain intake candidates.",
                read_at=end,
                status=FactStatus.OK,
            )
        )
    return ReviewData(
        repo=repo,
        window=ReviewWindow(
            kind=kind,
            id=window_id,
            base_sha="a" * 40,
            head_sha="b" * 40,
            start=start,
            end=end,
            previous_id=None,
        ),
        facts=facts,
        disagreements=[],
        collection=Collection(reads={"listing": 1}, seconds=0.5),
    )


def _setup_store_config(
    config: Callable[..., Path], *, web_base_url: str | None = WEB_BASE
) -> None:
    store_cfg: dict[str, Any] = {"s3_endpoint": STORE_ENDPOINT}
    if web_base_url is not None:
        store_cfg["web_base_url"] = web_base_url
    config({"store": store_cfg})


def _handle_comment_request(
    req: Any, repo: str, tracker_number: int, stored_comments: list[dict[str, Any]]
) -> Any:
    path = req.url.path
    if req.method == "GET" and path == f"/repos/{repo}/issues/{tracker_number}/comments":
        return github_json(stored_comments)
    if req.method == "POST" and path == f"/repos/{repo}/issues/{tracker_number}/comments":
        body = json.loads(req.content.decode("utf-8"))["body"]
        entry = {"id": 900 + len(stored_comments) + 1, "body": body, "user": {"login": "bot"}}
        stored_comments.append(entry)
        return github_json(entry, status=201)
    if req.method == "PATCH" and path.startswith(f"/repos/{repo}/issues/comments/"):
        comment_id = int(path.rsplit("/", 1)[-1])
        body = json.loads(req.content.decode("utf-8"))["body"]
        for entry in stored_comments:
            if entry["id"] == comment_id:
                entry["body"] = body
                return github_json(entry)
        return github_json({"message": "Not Found"}, status=404)
    return None


def _route_repo_and_tracker(
    api: GitHubApiFake,
    repo: str,
    *,
    private: bool = False,
    tracker_number: int | None = 42,
    comments: list[dict[str, Any]] | None = None,
) -> list[dict[str, Any]]:
    stored_comments: list[dict[str, Any]] = list(comments or [])
    issues = (
        [
            {
                "number": tracker_number,
                "title": "chore(roadmap): track project brain upkeep",
                "state": "open",
                "body": f"Tracker body\n\n{CONST_ROADMAP_BRAIN_TRACKER_MARKER}",
                "labels": [{"name": CONST_ROADMAP_EPIC_LABEL}],
                "comments": len(stored_comments),
            }
        ]
        if tracker_number is not None
        else []
    )

    def _serve(req: Any) -> Any:
        path = req.url.path
        if req.method == "GET" and path == f"/repos/{repo}":
            return github_json({"private": private})
        if req.method == "GET" and path == f"/repos/{repo}/issues":
            return github_json(issues)
        if tracker_number is None:
            return None
        return _handle_comment_request(req, repo, tracker_number, stored_comments)

    api.serve(_serve)
    return stored_comments


def test_publish_command_rebuilds_uploads_objects_with_utf8_and_comments(
    cli: Callable[..., Any],
    config: Callable[..., Path],
    github_api: GitHubApiFake,
    store_client: InMemoryStoreClient,
    tmp_path: Path,
) -> None:
    """`devops roadmap review publish <dir>` rebuilds offline, uploads objects, and comments."""
    pytest.importorskip("vl_convert")
    _setup_store_config(config)
    comments = _route_repo_and_tracker(github_api, REPO, private=False)
    folder = tmp_path / "week"
    write_review(_sample_data(candidates=[101, 102]), folder)

    result = cli("roadmap", "review", "publish", str(folder))

    assert result.exit_code == 0, result.output
    assert (folder / "review.html").is_file()
    assert (folder / "summary.md").is_file()
    assert list((folder / "charts").glob("*.vl.json"))

    html_obj = store_client.objects[("reports", f"project-review/{REPO}/2026-W47/index.html")]
    assert html_obj.content_type == "text/html; charset=utf-8"
    assert html_obj.data.decode("utf-8") == (folder / "review.html").read_text(encoding="utf-8")
    assert (
        "reports",
        f"project-review/{REPO}/2026-W47/summary.md",
    ) in store_client.objects
    assert (
        "reports",
        f"project-review/{REPO}/2026-W47/data.json",
    ) in store_client.objects
    assert any(
        bucket == "reports" and key.startswith(f"project-review/{REPO}/2026-W47/charts/")
        for bucket, key in store_client.objects
    )
    assert len(comments) == 1
    assert "<!-- devops-project-review window=2026-W47 -->" in comments[0]["body"]
    assert f"{WEB_BASE}/project-review/{REPO}/2026-W47/index.html" in comments[0]["body"]
    assert not any(
        req.method == "POST" and req.url.path == f"/repos/{REPO}/issues" for req in github_api.sent
    )


def test_second_publish_of_unchanged_window_uploads_zero_window_objects_and_edits_comment(
    cli: Callable[..., Any],
    config: Callable[..., Path],
    github_api: GitHubApiFake,
    store_client: InMemoryStoreClient,
    tmp_path: Path,
) -> None:
    """Rerunning unchanged publish writes 0 window objects and edits the existing tracker comment."""
    pytest.importorskip("vl_convert")
    _setup_store_config(config)
    comments = _route_repo_and_tracker(github_api, REPO)
    folder = tmp_path / "week"
    write_review(_sample_data(), folder)

    first = cli("roadmap", "review", "publish", str(folder))
    assert first.exit_code == 0, first.output
    store_client.calls.clear()

    second = cli("roadmap", "review", "publish", str(folder))
    assert second.exit_code == 0, second.output
    window_writes = [
        c for c in store_client.calls if c.operation == "PutObject" and "/2026-W47/" in c.key
    ]
    assert window_writes == []
    assert len(comments) == 1


def test_changed_window_refused_without_replace_and_updated_with_replace(
    cli: Callable[..., Any],
    config: Callable[..., Path],
    github_api: GitHubApiFake,
    store_client: InMemoryStoreClient,
    tmp_path: Path,
) -> None:
    """Changed window without `--replace` fails before any upload; `--replace` leaves other windows untouched."""
    pytest.importorskip("vl_convert")
    _setup_store_config(config)
    _route_repo_and_tracker(github_api, REPO)

    w1 = tmp_path / "w1"
    w2 = tmp_path / "w2"
    write_review(_sample_data(window_id="2026-W46", fact_value=5), w1)
    write_review(_sample_data(window_id="2026-W47", fact_value=9), w2)

    assert cli("roadmap", "review", "publish", str(w1)).exit_code == 0
    assert cli("roadmap", "review", "publish", str(w2)).exit_code == 0

    w1_index_before = store_client.objects[
        ("reports", f"project-review/{REPO}/2026-W46/index.html")
    ].sha256
    write_review(_sample_data(window_id="2026-W47", fact_value=12), w2)
    store_client.calls.clear()

    with pytest.raises(StoreImmutablePathError, match="--replace"):
        publish_review(w2, replace=False)
    assert store_client.calls_for("PutObject") == []

    result = cli("roadmap", "review", "publish", str(w2), "--replace")
    assert result.exit_code == 0, result.output
    assert (
        store_client.objects[("reports", f"project-review/{REPO}/2026-W46/index.html")].sha256
        == w1_index_before
    )
    index_json = json.loads(
        store_client.objects[("reports", f"project-review/{REPO}/index.json")].data.decode("utf-8")
    )
    listed_ids = [item["id"] for item in index_json]
    assert listed_ids == ["2026-W46", "2026-W47"]


def test_private_repo_and_version_window_routes_and_prefixes(
    cli: Callable[..., Any],
    config: Callable[..., Path],
    github_api: GitHubApiFake,
    store_client: InMemoryStoreClient,
    tmp_path: Path,
) -> None:
    """Private repo uses `reports-private` + `/private/` URL, and `VERSION` splits page/chart under `version/`."""
    pytest.importorskip("vl_convert")
    _setup_store_config(config)
    comments = _route_repo_and_tracker(github_api, PRIVATE_REPO, private=True)
    folder = tmp_path / "ver"
    write_review(
        _sample_data(repo=PRIVATE_REPO, kind=WindowKind.VERSION, window_id="v0.1.0..v0.2.0"),
        folder,
    )

    result = cli("roadmap", "review", "publish", str(folder))

    assert result.exit_code == 0, result.output
    assert (
        "reports-private",
        f"project-review/version/{PRIVATE_REPO}/v0.1.0..v0.2.0/index.html",
    ) in store_client.objects
    assert (
        "reports-private",
        f"project-review/{PRIVATE_REPO}/v0.1.0..v0.2.0/data.json",
    ) in store_client.objects
    assert (
        f"{WEB_BASE}/private/project-review/version/{PRIVATE_REPO}/v0.1.0..v0.2.0/index.html"
        in comments[0]["body"]
    )
    assert not any(req.url.path.startswith(f"/repos/{REPO}/") for req in github_api.sent)


def test_no_tracker_issue_warns_and_exits_zero(
    cli: Callable[..., Any],
    config: Callable[..., Path],
    github_api: GitHubApiFake,
    store_client: InMemoryStoreClient,
    tmp_path: Path,
) -> None:
    """Repository without a brain tracker issue warns and exits 0."""
    pytest.importorskip("vl_convert")
    _setup_store_config(config)
    _route_repo_and_tracker(github_api, REPO, tracker_number=None)
    folder = tmp_path / "week"
    write_review(_sample_data(), folder)

    result = cli("roadmap", "review", "publish", str(folder))

    assert result.exit_code == 0, result.output
    assert "tracker" in result.output.lower()
    assert not any(req.method == "POST" for req in github_api.sent)


def test_store_outage_posts_pending_note_keeps_folder_and_recovers(
    cli: Callable[..., Any],
    config: Callable[..., Path],
    github_api: GitHubApiFake,
    store_client: InMemoryStoreClient,
    tmp_path: Path,
) -> None:
    """Store outage stops at first pending object, comments `report not published`, keeps folder, and recovers on retry."""
    pytest.importorskip("vl_convert")
    _setup_store_config(config)
    comments = _route_repo_and_tracker(github_api, REPO)
    folder = tmp_path / "week"
    write_review(_sample_data(), folder)

    store_client.failing_operations["PutObject"] = "Store unreachable"
    failed = cli("roadmap", "review", "publish", str(folder))
    assert failed.exit_code != 0
    assert folder.is_dir()
    assert len(comments) == 1
    assert "report not published" in comments[0]["body"].lower()

    store_client.failing_operations.clear()
    recovered = cli("roadmap", "review", "publish", str(folder))
    assert recovered.exit_code == 0, recovered.output
    assert len(comments) == 1
    assert f"{WEB_BASE}/project-review/{REPO}/2026-W47/index.html" in comments[0]["body"]


def test_long_summary_truncates_comment_to_github_limit_preserving_link(
    config: Callable[..., Path],
    github_api: GitHubApiFake,
    store_client: InMemoryStoreClient,
    tmp_path: Path,
) -> None:
    """Comments longer than `CONST_GITHUB_COMMENT_MAX_CHARS` keep the marker and link within limit."""
    pytest.importorskip("vl_convert")
    _setup_store_config(config)
    comments = _route_repo_and_tracker(github_api, REPO)
    base = _sample_data()
    long_facts = [
        Fact(
            id=f"metric.row_{idx}",
            section="activity",
            value="x" * 100,
            unit="items",
            n=idx,
            source="listing",
            query=f"query-{idx}",
            definition=f"Fact {idx}",
            read_at=base.window.end,
            status=FactStatus.OK,
        )
        for idx in range(700)
    ]
    folder = tmp_path / "long"
    write_review(base.model_copy(update={"facts": long_facts}), folder)

    publish_review(folder)

    assert len(comments) == 1
    body = comments[0]["body"]
    assert len(body) <= CONST_GITHUB_COMMENT_MAX_CHARS
    assert "<!-- devops-project-review window=2026-W47 -->" in body
    assert f"{WEB_BASE}/project-review/{REPO}/2026-W47/index.html" in body


def test_dry_run_and_missing_web_base_url_make_zero_requests(
    cli: Callable[..., Any],
    config: Callable[..., Path],
    github_api: GitHubApiFake,
    store_client: InMemoryStoreClient,
    tmp_path: Path,
) -> None:
    """`--dry-run` sends zero requests and prints keys; missing `store.web_base_url` fails before requests."""
    folder = tmp_path / "week"
    write_review(_sample_data(), folder)

    dry = cli("roadmap", "review", "publish", str(folder), "--dry-run")
    assert dry.exit_code == 0, dry.output
    assert f"project-review/{REPO}/2026-W47/index.html" in dry.output
    assert store_client.calls == []
    assert github_api.sent == []

    config({"store": {"s3_endpoint": STORE_ENDPOINT}})
    with pytest.raises(ConfigurationError, match=r"store\.web_base_url"):
        publish_review(folder)
    assert store_client.calls == []
    assert github_api.sent == []


@pytest.mark.timeout(25)
def test_hung_s3_endpoint_times_out_before_job_deadline(
    config: Callable[..., Path],
    github_api: GitHubApiFake,
    tmp_path: Path,
) -> None:
    """`store.request_timeout_seconds = 1` bounds hung S3 sockets well below `job_deadline_seconds = 30`."""
    pytest.importorskip("vl_convert")
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.bind(("127.0.0.1", 0))
    sock.listen(5)
    port = sock.getsockname()[1]
    accepted: list[socket.socket] = []
    stop_event = threading.Event()

    def _accept_and_hang() -> None:
        sock.settimeout(0.2)
        while not stop_event.is_set():
            try:
                conn, _addr = sock.accept()
                accepted.append(conn)
            except TimeoutError:
                continue

    thread = threading.Thread(target=_accept_and_hang, daemon=True)
    thread.start()
    try:
        config(
            {
                "store": {
                    "s3_endpoint": f"http://127.0.0.1:{port}",
                    "web_base_url": WEB_BASE,
                    "request_timeout_seconds": 1.0,
                },
                "roadmap": {"project_review": {"job_deadline_seconds": 30.0}},
            }
        )
        _route_repo_and_tracker(github_api, REPO)
        folder = tmp_path / "hung"
        write_review(_sample_data(), folder)
        settings = load_settings()
        assert settings.store.request_timeout_seconds == 1.0

        with pytest.raises(StoreError) as raised:
            publish_review(folder)
        assert raised.value.unreachable is True
    finally:
        stop_event.set()
        thread.join(timeout=2)
        for conn in accepted:
            conn.close()
        sock.close()
