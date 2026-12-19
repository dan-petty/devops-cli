"""Tests for `devops roadmap review due` and `project-review` Argo manifests (#4736)."""

from __future__ import annotations

import os
import subprocess
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
import yaml
from pydantic import ValidationError
from typer.testing import CliRunner

from devops_cli.commands.roadmap_review import review_app
from devops_cli.config.constants import CONST_GITHUB_APP_PRIVATE_KEY_ENV
from devops_cli.config.settings import RoadmapProjectReviewConfig
from devops_cli.exceptions.roadmap import RoadmapReviewError
from devops_cli.roadmap.project_review.due import (
    DueReview,
    select_due_weeks,
)
from tests.support.fakes.process import ProcessFake, popen_answering

REPO_ROOT = Path(__file__).resolve().parents[3]
K8S_DEVOPS = REPO_ROOT / "k8s" / "devops"
REPO = "example/roadmap"


def _monday(dt: datetime) -> datetime:
    utc = dt.astimezone(UTC)
    return (utc - timedelta(days=utc.weekday())).replace(hour=0, minute=0, second=0, microsecond=0)


def _week_entry(monday: datetime) -> dict[str, str]:
    year, week, _ = monday.isocalendar()
    return {
        "id": f"{year}-W{week:02d}",
        "kind": "week",
        "start": monday.isoformat(),
        "end": (monday + timedelta(days=7)).isoformat(),
    }


def test_due_selector_returns_oldest_three_of_seven_missing_weeks() -> None:
    """With one entry 8 weeks before `now` and 7 complete weeks missing after it, select the
    oldest 3 in order and leave the other 4 due (#4736)."""
    now = datetime(2026, 12, 11, 14, 0, tzinfo=UTC)  # Friday of 2026-W50
    current_mon = _monday(now)
    oldest_mon = current_mon - timedelta(weeks=8)
    index = [_week_entry(oldest_mon)]

    selected = select_due_weeks([REPO], now=now, read_index=lambda _repo: index, limit=3)
    all_due = select_due_weeks([REPO], now=now, read_index=lambda _repo: index, limit=None)

    expected_all = [
        _week_entry(current_mon - timedelta(weeks=offset))["id"] for offset in range(7, 0, -1)
    ]
    assert [item.week_id for item in all_due] == expected_all
    assert [item.week_id for item in selected] == expected_all[:3]
    assert len(all_due) - len(selected) == 4


def test_due_selector_reselects_deleted_week_and_never_selects_current_week() -> None:
    """Deleting a complete week's index entry makes it due again; the current week is never
    selected (#4736)."""
    now = datetime(2026, 12, 11, 14, 0, tzinfo=UTC)  # Friday of 2026-W50
    current_mon = _monday(now)
    current_week_id = _week_entry(current_mon)["id"]
    weeks = [current_mon - timedelta(weeks=offset) for offset in range(5, 0, -1)]
    full_index = [_week_entry(m) for m in weeks]

    assert select_due_weeks([REPO], now=now, read_index=lambda _r: full_index, limit=3) == []

    deleted_id = full_index[2]["id"]
    index_after_delete = [entry for entry in full_index if entry["id"] != deleted_id]
    selected = select_due_weeks([REPO], now=now, read_index=lambda _r: index_after_delete, limit=3)

    assert [item.week_id for item in selected] == [deleted_id]
    assert current_week_id not in [item.week_id for item in selected]


def test_due_selector_starts_at_30_days_when_index_empty_or_newer_than_30_days() -> None:
    """With an empty index or an entry 10 days before `now`, scan starts at the first ISO Monday
    at or after `now - 30d`, keeping every selected week inside the 30-day retention window."""
    now = datetime(2026, 12, 11, 14, 0, tzinfo=UTC)
    current_mon = _monday(now)
    recent_mon = current_mon - timedelta(weeks=2)  # ~10-14 days before now
    recent_entry = _week_entry(recent_mon)

    due_empty = select_due_weeks([REPO], now=now, read_index=lambda _r: [], limit=None)
    due_recent = select_due_weeks([REPO], now=now, read_index=lambda _r: [recent_entry], limit=None)

    assert len(due_empty) == 3
    assert all(item.start >= now - timedelta(days=30) for item in due_empty)
    assert [item.week_id for item in due_empty] == sorted(item.week_id for item in due_empty)
    assert [item.week_id for item in due_recent] == [
        item.week_id for item in due_empty if item.week_id != recent_entry["id"]
    ]


def test_due_selector_skips_a_week_that_starts_before_the_repository_existed() -> None:
    """A repository made on a Friday of `2026-W48` has no commit at the start of that week, so the
    review of the week ends with an error on each run, and the oldest-first limit keeps every week
    of every repository behind it (#10558). The week of the creation and the weeks before it are
    not due."""
    now = datetime(2026, 12, 14, 18, 7, tzinfo=UTC)
    created = datetime(2026, 11, 27, 15, 46, tzinfo=UTC)  # a Friday of 2026-W48
    due = select_due_weeks(
        [REPO], now=now, read_index=lambda _r: [], limit=None, created_at=lambda _r: created
    )

    assert [item.week_id for item in due] == ["2026-W49", "2026-W50"]


def test_due_selector_never_picks_week_before_retention_cutoff() -> None:
    """On a Monday 30-day lookback, `2026-W46` (starting 35 days before `now`) is not selected;
    the first selected week starts at or after `now - 30d` (#10030)."""
    now = datetime(2026, 12, 14, 18, 7, tzinfo=UTC)
    due = select_due_weeks([REPO], now=now, read_index=lambda _r: [], limit=None)

    assert [item.week_id for item in due] == ["2026-W47", "2026-W48", "2026-W49", "2026-W50"]
    assert all(item.start >= now - timedelta(days=30) for item in due)


def test_due_cli_run_caps_at_three_and_passes_timeout_publish_replace(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """`devops roadmap review due --run` with 4 due weeks invokes the runner 3 times in order
    with `review_timeout_seconds` and `--publish --replace`, then exits 0 (#4736)."""
    now = datetime(2026, 12, 11, 14, 0, tzinfo=UTC)
    current_mon = _monday(now)
    four_due = [
        DueReview(
            repo=REPO,
            week_id=_week_entry(current_mon - timedelta(weeks=offset))["id"],
            start=current_mon - timedelta(weeks=offset),
            end=current_mon - timedelta(weeks=offset - 1),
        )
        for offset in (4, 3, 2, 1)
    ]
    calls: list[tuple[str, str, int, tuple[str, ...]]] = []

    monkeypatch.setattr(
        "devops_cli.commands.roadmap_review.collect_due_reviews",
        lambda **_kwargs: list(four_due),
    )

    def _fake_runner(
        item: DueReview,
        *,
        timeout_seconds: int,
        publish: bool,
        replace: bool,
        **_kwargs: Any,
    ) -> None:
        flags = tuple(f for f, on in (("--publish", publish), ("--replace", replace)) if on)
        calls.append((item.repo, item.week_id, timeout_seconds, flags))

    monkeypatch.setattr("devops_cli.commands.roadmap_review.execute_due_review", _fake_runner)

    res = CliRunner().invoke(review_app, ["due", "--run"])

    assert res.exit_code == 0, res.output
    assert calls == [
        (four_due[0].repo, four_due[0].week_id, 480, ("--publish", "--replace")),
        (four_due[1].repo, four_due[1].week_id, 480, ("--publish", "--replace")),
        (four_due[2].repo, four_due[2].week_id, 480, ("--publish", "--replace")),
    ]


def test_due_cli_run_continues_after_a_failed_review_and_exits_with_the_failure(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A failed review does not stop the later due weeks. The command runs every selected week,
    then fails and names each failed week (#10656)."""
    current_mon = _monday(datetime(2026, 12, 11, 14, 0, tzinfo=UTC))
    due = [
        DueReview(
            repo=repo,
            week_id="2026-W48",
            start=current_mon - timedelta(weeks=2),
            end=current_mon - timedelta(weeks=1),
        )
        for repo in ("example/first", "example/second", "example/third")
    ]
    ran: list[str] = []

    monkeypatch.setattr(
        "devops_cli.commands.roadmap_review.collect_due_reviews", lambda **_kwargs: list(due)
    )

    def _fake_runner(item: DueReview, **_kwargs: Any) -> None:
        ran.append(item.repo)
        if item.repo == "example/first":
            raise RoadmapReviewError(
                f"Project review failed for {item.repo} (2026-W48): clone failed"
            )

    monkeypatch.setattr("devops_cli.commands.roadmap_review.execute_due_review", _fake_runner)

    res = CliRunner().invoke(review_app, ["due", "--run"])

    assert ran == ["example/first", "example/second", "example/third"]
    assert res.exit_code != 0
    assert "example/first" in res.output
    assert "example/second" not in res.output


def test_due_cli_window_routes_version_review_with_publish_replace(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """`devops roadmap review due --run --window v1.0.0..v1.1.0 --repo example/roadmap` runs
    that version window with timeout, `--publish`, and `--replace` (#4736)."""
    recorded: list[dict[str, Any]] = []

    def _fake_version_runner(**kwargs: Any) -> None:
        recorded.append(kwargs)

    monkeypatch.setattr(
        "devops_cli.commands.roadmap_review.execute_version_review", _fake_version_runner
    )

    res = CliRunner().invoke(
        review_app,
        ["due", "--run", "--window", "v1.0.0..v1.1.0", "--repo", REPO],
    )

    assert res.exit_code == 0, res.output
    assert len(recorded) == 1
    assert recorded[0]["repo"] == REPO
    assert recorded[0]["window"] == "v1.0.0..v1.1.0"
    assert recorded[0]["timeout_seconds"] == 480
    assert recorded[0]["publish"] is True
    assert recorded[0]["replace"] is True


def test_due_cli_dry_run_plans_without_external_calls() -> None:
    """`devops roadmap review due --dry-run` prints planned requests and exits 0."""
    res = CliRunner().invoke(review_app, ["due", "--dry-run"])
    assert res.exit_code == 0, res.output
    assert "Planned requests" in res.output or "project-review" in res.output


def test_project_review_settings_defaults_and_ceilings() -> None:
    """`roadmap.project_review.due_limit` defaults to 3 and `review_timeout_seconds` to 480,
    with ADR 0048 hard ceilings enforced."""
    cfg = RoadmapProjectReviewConfig()
    assert cfg.due_limit == 3
    assert cfg.review_timeout_seconds == 480
    assert cfg.due_limit * cfg.review_timeout_seconds + 300 <= cfg.job_deadline_seconds

    with pytest.raises(ValidationError, match="less than or equal"):
        RoadmapProjectReviewConfig(due_limit=100)
    with pytest.raises(ValidationError, match="less than or equal"):
        RoadmapProjectReviewConfig(review_timeout_seconds=1800)


def test_project_review_manifests_match_contract() -> None:
    """WorkflowTemplate, CronWorkflow, NetworkPolicy, and kustomization satisfy #4736."""
    wt = yaml.safe_load((K8S_DEVOPS / "workflowtemplate-project-review.yaml").read_text("utf-8"))
    cw = yaml.safe_load((K8S_DEVOPS / "cronworkflow-project-review.yaml").read_text("utf-8"))
    np = yaml.safe_load((K8S_DEVOPS / "networkpolicy-project-review.yaml").read_text("utf-8"))
    kust = yaml.safe_load((K8S_DEVOPS / "kustomization.yaml").read_text("utf-8"))

    assert wt["kind"] == "WorkflowTemplate"
    assert wt["metadata"]["name"] == "project-review"
    assert wt["spec"]["activeDeadlineSeconds"] == 1800
    assert wt["spec"]["synchronization"]["mutexes"] == [{"name": "project-review"}]
    assert wt["spec"]["automountServiceAccountToken"] is False
    assert wt["spec"]["podMetadata"]["labels"]["app.kubernetes.io/component"] == "project-review"
    assert wt["spec"]["podMetadata"]["labels"]["app.kubernetes.io/name"] == "devops-cli-job"
    entry_steps = {step["name"]: step["when"] for step in wt["spec"]["templates"][0]["steps"][0]}
    assert entry_steps == {
        "run-due": "'{{workflow.parameters.window}}' == ''",
        "run-version": "'{{workflow.parameters.window}}' != ''",
    }
    templates_by_name = {tpl["name"]: tpl for tpl in wt["spec"]["templates"]}
    for tpl_name in ("due-review", "version-review"):
        env_map = {
            item["name"]: item.get("value")
            for item in templates_by_name[tpl_name]["container"]["env"]
        }
        assert (
            env_map.get("DEVOPS_CLI_PROMETHEUS_URL")
            == "http://prometheus-server.monitoring.svc.cluster.local:9090"
        )

    assert cw["kind"] == "CronWorkflow"
    assert cw["spec"]["schedules"] == ["7 * * * *"]
    assert cw["spec"]["timezone"] == "UTC"
    assert cw["spec"]["startingDeadlineSeconds"] == 3600
    assert cw["spec"]["concurrencyPolicy"] == "Forbid"
    assert cw["spec"]["workflowSpec"]["workflowTemplateRef"]["name"] == "project-review"

    assert np["kind"] == "NetworkPolicy"
    assert np["metadata"]["name"] == "project-review"
    assert np["spec"]["policyTypes"] == ["Egress"]

    for fname in (
        "workflowtemplate-project-review.yaml",
        "cronworkflow-project-review.yaml",
        "networkpolicy-project-review.yaml",
    ):
        assert fname in kust["resources"]


def test_read_window_index_and_collect_due_reviews_cover_public_and_private_buckets() -> None:
    """`read_window_index` and `collect_due_reviews` read `reports` or `reports-private` by
    repository privacy and handle absent or non-list index payloads (#4736)."""
    import json
    from types import SimpleNamespace

    from devops_cli.roadmap.project_review.due import collect_due_reviews, read_window_index

    now = datetime(2026, 12, 11, 14, 0, tzinfo=UTC)
    current_mon = _monday(now)
    entry = _week_entry(current_mon - timedelta(weeks=1))

    class _FakeStore:
        def __init__(self, payloads: dict[tuple[str, str], bytes]) -> None:
            self._payloads = payloads

        def head_object(self, bucket: str, key: str) -> object | None:
            return {"ok": True} if (bucket, key) in self._payloads else None

        def get_bytes(self, bucket: str, key: str) -> bytes:
            return self._payloads[(bucket, key)]

    pub_key = ("reports", "project-review/example/pub/index.json")
    priv_key = ("reports-private", "project-review/example/priv/index.json")
    bad_key = ("reports", "project-review/example/bad/index.json")
    store = _FakeStore(
        {
            pub_key: json.dumps([entry]).encode("utf-8"),
            priv_key: json.dumps([entry, {"id": "not-dated", "start": "bad"}]).encode("utf-8"),
            bad_key: json.dumps({"not": "a list"}).encode("utf-8"),
        }
    )
    assert read_window_index("example/missing", store_client=store, is_private=False) == []  # type: ignore[arg-type]
    assert read_window_index("example/bad", store_client=store, is_private=False) == []  # type: ignore[arg-type]
    assert len(read_window_index("example/pub", store_client=store, is_private=False)) == 1  # type: ignore[arg-type]

    created = datetime(2026, 12, 1, 12, tzinfo=UTC)
    fake_gh = SimpleNamespace(
        get_repo_facts=lambda repo: SimpleNamespace(
            private=repo.endswith("/priv"), created_at=created if repo.endswith("/pub") else None
        )
    )
    due = collect_due_reviews(
        repos=["example/pub", "example/priv"],
        now=now,
        gh=fake_gh,  # type: ignore[arg-type]
        store_client=store,  # type: ignore[arg-type]
        limit=None,
    )
    # `example/pub` was made on 2026-12-01, after the start of each due week (#10558).
    assert [(item.repo, item.week_id) for item in due] == [
        ("example/priv", "2026-W47"),
        ("example/priv", "2026-W48"),
    ]


def test_execute_due_and_version_review_subprocess_and_error_paths(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """`execute_due_review` and `execute_version_review` clone full history, invoke `review run`,
    and raise `RoadmapReviewError` on clone or run failure (#4736)."""
    from types import SimpleNamespace

    from devops_cli.exceptions.roadmap import RoadmapReviewError
    from devops_cli.roadmap.project_review.due import (
        execute_due_review,
        execute_version_review,
        planned_due_reviews,
    )

    calls: list[tuple[tuple[str, ...], int | None]] = []

    def _ok_run(argv: Any, **_kwargs: Any) -> Any:
        calls.append((tuple(str(a) for a in argv), _kwargs.get("timeout")))
        return SimpleNamespace(returncode=0, stdout="", stderr="")

    monkeypatch.setattr("devops_cli.roadmap.project_review.due.run_subprocess", _ok_run)
    due = DueReview(
        repo=REPO,
        week_id="2026-W49",
        start=datetime(2026, 11, 30, tzinfo=UTC),
        end=datetime(2026, 12, 7, tzinfo=UTC),
    )
    execute_due_review(due, timeout_seconds=480, clone_dir=tmp_path)
    execute_due_review(due, timeout_seconds=480)
    execute_version_review(repo=REPO, window="v1.0.0..v1.1.0", timeout_seconds=480)

    assert any("--depth" not in argv and "clone" in argv for argv, _ in calls)
    assert any(
        "--week" in argv and "--publish" in argv and "--replace" in argv for argv, _ in calls
    )
    assert any("--version" in argv and "v1.0.0..v1.1.0" in argv for argv, _ in calls)

    monkeypatch.setattr(
        "devops_cli.roadmap.project_review.due.run_subprocess",
        lambda *_args, **_kwargs: SimpleNamespace(returncode=1, stdout="", stderr="boom"),
    )
    with pytest.raises(RoadmapReviewError, match="Could not clone"):
        execute_due_review(due, timeout_seconds=480)
    with pytest.raises(RoadmapReviewError, match="Project review failed"):
        execute_due_review(due, timeout_seconds=480, clone_dir=tmp_path)

    win_plan = planned_due_reviews([REPO], window="v1.0.0..v1.1.0", run=True)
    due_plan = planned_due_reviews([REPO], run=True)
    assert len(win_plan) == 2
    assert len(due_plan) == 2


def test_the_due_review_child_gets_the_credentials_of_its_parent(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """The child `devops roadmap review run` gets each credential that the pod of the
    `project-review` WorkflowTemplate gives its parent: the GitHub App key, the model key, the
    state store password and the object store keys. Without the App key, the child asks gh for a
    token, and the pod has no gh login (#9956)."""
    from devops_cli.roadmap.project_review.due import execute_due_review

    credentials = {
        CONST_GITHUB_APP_PRIVATE_KEY_ENV: "example-app-key",
        "DEVOPS_CLI_AI_API_KEY": "example-model-key",
        "DEVOPS_CLI_ROADMAP_STATE_PASSWORD": "example-state-password",
        "DEVOPS_CLI_STORE_ACCESS_KEY_ID": "example-store-id",
        "DEVOPS_CLI_STORE_SECRET_ACCESS_KEY": "example-store-key",
    }
    for name, value in credentials.items():
        monkeypatch.setenv(name, value)
    child_envs: list[dict[str, str]] = []

    def review_child(args: Any, **call: Any) -> subprocess.CompletedProcess[str]:
        child_envs.append(dict(call["env"]))
        return subprocess.CompletedProcess(args, 0, "", "")

    monkeypatch.setattr(
        subprocess, "Popen", popen_answering(review_child, answers=lambda words: "review" in words)
    )
    due = DueReview(
        repo=REPO,
        week_id="2026-W49",
        start=datetime(2026, 11, 30, tzinfo=UTC),
        end=datetime(2026, 12, 7, tzinfo=UTC),
    )

    execute_due_review(due, timeout_seconds=480, clone_dir=tmp_path)

    [child_env] = child_envs
    assert {name: child_env.get(name) for name in credentials} == credentials


@pytest.mark.live("python")
def test_the_due_review_child_starts_review_run_and_imports_nothing_from_its_clone(
    process_fake: ProcessFake, tmp_path: Path
) -> None:
    """The argv that `execute_due_review` gives its runner starts `devops roadmap review run` in
    the clone of the reviewed repository, and a module in that clone takes the place of no
    dependency (#9923)."""
    from devops_cli.roadmap.project_review.due import execute_due_review

    clone = tmp_path / "clone"
    clone.mkdir()
    (clone / "typer.py").write_text(
        "raise SystemExit('the child imported typer.py of the clone')\n"
    )
    due = DueReview(
        repo=REPO,
        week_id="2026-W49",
        start=datetime(2026, 11, 30, tzinfo=UTC),
        end=datetime(2026, 12, 7, tzinfo=UTC),
    )

    execute_due_review(due, timeout_seconds=480, clone_dir=clone)

    [call] = process_fake.calls
    words = call.argv[: call.argv.index("run") + 1]
    child = subprocess.run(
        [*words, "--help"],
        cwd=call.cwd,
        env={**os.environ, "PYTHONPATH": str(REPO_ROOT / "src")},
        capture_output=True,
        text=True,
        check=False,
    )

    assert child.returncode == 0, child.stderr
    assert "roadmap review run [OPTIONS]" in child.stdout


def test_due_cli_list_empty_and_window_preview_paths(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """`devops roadmap review due` lists due weeks without running, handles empty due list, and
    prints `--window` without `--run` (#4736)."""
    monkeypatch.setattr("devops_cli.commands.roadmap_review.collect_due_reviews", lambda **_k: [])
    empty = CliRunner().invoke(review_app, ["due"])
    assert empty.exit_code == 0
    assert "No due weekly project reviews" in empty.output

    due = DueReview(
        repo=REPO,
        week_id="2026-W49",
        start=datetime(2026, 11, 30, tzinfo=UTC),
        end=datetime(2026, 12, 7, tzinfo=UTC),
    )
    monkeypatch.setattr(
        "devops_cli.commands.roadmap_review.collect_due_reviews", lambda **_k: [due]
    )
    listed = CliRunner().invoke(review_app, ["due"])
    assert listed.exit_code == 0
    assert "2026-W49" in listed.output

    win_preview = CliRunner().invoke(
        review_app, ["due", "--window", "v1.0.0..v1.1.0", "--repo", REPO]
    )
    assert win_preview.exit_code == 0
    assert "v1.0.0..v1.1.0" in win_preview.output
