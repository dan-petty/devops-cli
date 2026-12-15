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


def _route_repo(
    api: GitHubApiFake,
    repo: str,
    *,
    private: bool = False,
) -> None:
    def _serve(req: Any) -> Any:
        if req.method == "GET" and req.url.path == f"/repos/{repo}":
            return github_json({"private": private})
        return None

    api.serve(_serve)


def test_publish_command_rebuilds_and_uploads_objects_with_utf8(
    cli: Callable[..., Any],
    config: Callable[..., Path],
    github_api: GitHubApiFake,
    store_client: InMemoryStoreClient,
    tmp_path: Path,
) -> None:
    """`devops roadmap review publish <dir>` rebuilds offline and uploads objects to the content store."""
    pytest.importorskip("vl_convert")
    _setup_store_config(config)
    _route_repo(github_api, REPO, private=False)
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
    assert not any(req.method == "POST" for req in github_api.sent)


def test_second_publish_of_unchanged_window_uploads_zero_window_objects(
    cli: Callable[..., Any],
    config: Callable[..., Path],
    github_api: GitHubApiFake,
    store_client: InMemoryStoreClient,
    tmp_path: Path,
) -> None:
    """Rerunning unchanged publish writes 0 window objects."""
    pytest.importorskip("vl_convert")
    _setup_store_config(config)
    _route_repo(github_api, REPO)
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
    _route_repo(github_api, REPO)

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
    _route_repo(github_api, PRIVATE_REPO, private=True)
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
        in result.output
    )
    assert not any(req.url.path.startswith(f"/repos/{REPO}/") for req in github_api.sent)


def test_store_outage_keeps_folder_and_recovers(
    cli: Callable[..., Any],
    config: Callable[..., Path],
    github_api: GitHubApiFake,
    store_client: InMemoryStoreClient,
    tmp_path: Path,
) -> None:
    """Store outage stops at first pending object, keeps folder, and recovers on retry."""
    pytest.importorskip("vl_convert")
    _setup_store_config(config)
    _route_repo(github_api, REPO)
    folder = tmp_path / "week"
    write_review(_sample_data(), folder)

    store_client.failing_operations["PutObject"] = "Store unreachable"
    failed = cli("roadmap", "review", "publish", str(folder))
    assert failed.exit_code != 0
    assert folder.is_dir()

    store_client.failing_operations.clear()
    recovered = cli("roadmap", "review", "publish", str(folder))
    assert recovered.exit_code == 0, recovered.output
    assert f"{WEB_BASE}/project-review/{REPO}/2026-W47/index.html" in recovered.output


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
        _route_repo(github_api, REPO)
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


def test_publish_review_sends_no_tracker_comment_and_has_no_tracker_issue_field(
    config: Callable[..., Path],
    github_api: GitHubApiFake,
    store_client: InMemoryStoreClient,
    tmp_path: Path,
) -> None:
    """#9689: `publish_review` sends zero issue comment requests, drops `tracker_issue`, and help names content store only."""
    from devops_cli.lang import HELP, MESSAGES

    _setup_store_config(config)
    _route_repo(github_api, REPO, private=False)
    folder = tmp_path / "week"
    base = _sample_data()
    write_review(base.model_copy(update={"facts": [base.facts[0]]}), folder)

    report = publish_review(folder)

    assert not hasattr(report, "tracker_issue")
    assert not any(
        req.url.path.startswith(f"/repos/{REPO}/issues/") and req.url.path.endswith("/comments")
        for req in github_api.sent
    )
    assert not hasattr(MESSAGES.roadmap, "review_no_tracker_issue")
    assert "content store" in HELP.roadmap.review_run_publish.lower()
    assert "tracker issue" not in HELP.roadmap.review_run_publish.lower()
    assert "content store" in HELP.roadmap.review_publish.lower()
    assert "tracker issue" not in HELP.roadmap.review_publish.lower()
