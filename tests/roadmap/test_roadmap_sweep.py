"""Unit tests for the reconcile sweep and one-shot metrics runner (#4574)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock

import pytest

from devops_cli.exceptions import GitNetworkError
from devops_cli.exceptions.k8s import ClusterJobExistsError
from devops_cli.exceptions.roadmap import SharedStateUnavailableError
from devops_cli.exceptions.valkey import ValkeyConnectionError
from devops_cli.github.repo_ref import RepoRef
from devops_cli.k8s.cluster_job import (
    SWEEP_WORKFLOW_TEMPLATE,
    sweep_job_name,
    sweep_workflow,
)
from devops_cli.k8s.cluster_secrets import ROADMAP_STATE_VALKEY_ACL_TEMPLATE
from devops_cli.roadmap.failure import FailureClass
from devops_cli.roadmap.run import NO_MODEL_ROWS
from devops_cli.roadmap.sweep import (
    SWEEP_EXCLUDED_ROWS,
    SWEEP_LOCK_KIND,
    SWEEP_ROWS,
    acquire_sweep_lock,
    repo_tick_due,
    round_interval_minutes,
    run_metrics_sweep,
    run_sweep_for_repo,
    should_skip_near_cap,
    submit_sweep_workflow,
    sweep_lock_key,
)
from devops_cli.telemetry.instruments import SERVICE_JOBS_TOTAL
from tests.support.fakes.otlp import FakeCollector, counter_value


def _sweep_acl_line() -> str:
    (line,) = (
        entry
        for entry in ROADMAP_STATE_VALKEY_ACL_TEMPLATE.splitlines()
        if entry.startswith("user sweep ")
    )
    return line


def test_sweep_acl_template_grants_sweep_lock_pattern() -> None:
    """The `sweep` ACL user holds `~roadmap:v1:lock:sweep:*` (#4574)."""
    assert "~roadmap:v1:lock:sweep:*" in _sweep_acl_line().split()


def test_sweep_lock_key_uses_repo_ref() -> None:
    """The lock key is `roadmap:v1:lock:sweep:<owner>/<name>` casefolded via `RepoRef`."""
    assert SWEEP_LOCK_KIND == "lock:sweep"
    assert sweep_lock_key("Dan-Petty/DevOps-CLI") == "roadmap:v1:lock:sweep:dan-petty/devops-cli"
    assert sweep_lock_key(RepoRef("Example/App")) == "roadmap:v1:lock:sweep:example/app"


def test_round_interval_minutes_rounds_up_to_five_minute_tick() -> None:
    """Intervals round up to the next 5-minute tick, minimum 5."""
    assert round_interval_minutes(0) == 5
    assert round_interval_minutes(5) == 5
    assert round_interval_minutes(11) == 15
    assert round_interval_minutes(15) == 15
    assert round_interval_minutes(61) == 65


def test_repo_tick_due_offsets_by_index_mod_five() -> None:
    """Repository index 3 with interval 15 is due at minute 18, not minute 15."""
    assert repo_tick_due(18, 15, repo_index=3) is True
    assert repo_tick_due(15, 15, repo_index=3) is False
    assert repo_tick_due(3, 15, repo_index=3) is True
    assert repo_tick_due(33, 15, repo_index=3) is True


def test_sweep_rows_cover_no_model_rows_except_metrics_and_status_pages() -> None:
    """`SWEEP_ROWS` includes every `NO_MODEL_ROWS` member except metrics and status pages."""
    assert SWEEP_EXCLUDED_ROWS == frozenset({"metrics", "github_status", "cloudflare_status"})
    sweep_names = [row.name for row in SWEEP_ROWS]
    expected_no_model = [row.name for row in NO_MODEL_ROWS if row.name not in SWEEP_EXCLUDED_ROWS]
    assert sweep_names[: len(expected_no_model)] == expected_no_model
    for excluded in SWEEP_EXCLUDED_ROWS:
        assert excluded not in sweep_names
    for model_or_submit in ("intake", "refine", "alternatives", "task"):
        assert model_or_submit in sweep_names


def test_held_lock_skips_all_steps_and_writes_no_due_key() -> None:
    """When another sweep holds the repository lock, no step runs and no due key is written."""
    lock = MagicMock()
    lock.acquire.return_value = False
    client = MagicMock()
    client.lock.return_value = lock

    called: list[str] = []
    result = run_sweep_for_repo(
        "dan-petty/devops-cli",
        client=client,
        step_runner=lambda name: called.append(name),
    )

    assert result.skipped_locked is True
    assert called == []
    client.set.assert_not_called()
    lock.release.assert_not_called()


def test_valkey_connection_error_fails_closed_exit_75() -> None:
    """When Valkey refuses the connection, `acquire_sweep_lock` raises exit 75 error."""
    lock = MagicMock()
    lock.acquire.side_effect = ValkeyConnectionError("refused")
    client = MagicMock()
    client.lock.return_value = lock

    called: list[str] = []
    with pytest.raises(SharedStateUnavailableError) as exc_info:
        run_sweep_for_repo(
            "dan-petty/devops-cli",
            client=client,
            step_runner=lambda name: called.append(name),
        )

    assert exc_info.value.exit_code == 75
    assert called == []


def test_should_skip_near_cap_skips_metrics_first_and_keeps_urgent_rows() -> None:
    """Near the request cap, non-urgent rows skip without waiting while implement/recover run."""
    assert should_skip_near_cap("metrics", remaining_ratio=0.05) is True
    assert should_skip_near_cap("github_status", remaining_ratio=0.05) is True
    assert should_skip_near_cap("cloudflare_status", remaining_ratio=0.05) is True
    assert should_skip_near_cap("implement", remaining_ratio=0.05) is False
    assert should_skip_near_cap("recover", remaining_ratio=0.05) is False
    assert should_skip_near_cap("metrics", remaining_ratio=0.80) is False


def test_acquire_sweep_lock_returns_guard_and_releases_on_exit() -> None:
    """Acquiring a free lock yields a guard and releases it cleanly when done."""
    lock = MagicMock()
    lock.acquire.return_value = True
    lock.extend.return_value = True
    client = MagicMock()
    client.lock.return_value = lock

    with acquire_sweep_lock("example/app", client=client, renew_interval=60.0) as acquired:
        assert acquired is True
        lock.acquire.assert_called_once_with(blocking=False)

    lock.release.assert_called_once()


def test_run_sweep_runs_orphan_rule_before_stage_and_skips_near_cap() -> None:
    """The sweep calls the orphan check before stage work and skips non-urgent rows near cap."""
    lock = MagicMock()
    lock.acquire.return_value = True
    client = MagicMock()
    client.lock.return_value = lock

    order: list[str] = []
    result = run_sweep_for_repo(
        "example/app",
        client=client,
        remaining_ratio=lambda: 0.05,
        orphan_check=lambda: order.append("orphan"),
        step_runner=lambda name: order.append(name),
    )

    assert result.skipped_locked is False
    assert "orphan" in order
    assert "implement" in order
    assert "recover" in order
    assert order.index("orphan") < order.index("stage") if "stage" in order else True
    assert "metrics" not in result.ran
    assert "onboard" in result.skipped_budget


@pytest.mark.parametrize(("before", "after", "runs"), [(0.8, 0.02, False), (0.02, 0.8, True)])
def test_the_request_budget_is_read_after_the_wait_for_the_lock(
    before: float, after: float, runs: bool
) -> None:
    """The other sweep spends requests while the sweep of an event waits, so the budget from before
    the wait does not decide."""
    budget = [before]
    lock = MagicMock()

    def _acquire(**_kwargs: Any) -> bool:
        budget[0] = after
        return True

    lock.acquire.side_effect = _acquire
    client = MagicMock()
    client.lock.return_value = lock

    result = run_sweep_for_repo(
        "example/app",
        client=client,
        due_names=("release_comments",),
        remaining_ratio=lambda: budget[0],
        step_runner=lambda _name: None,
        event="release.published",
    )

    assert result.ran == (("release_comments",) if runs else ())
    assert result.skipped_budget == (() if runs else ("release_comments",))


def test_two_events_in_one_tick_produce_one_create_and_one_409() -> None:
    """Two wake hints for the same repo in one 5-minute tick share a name: 1 create, 1 409."""
    ref = RepoRef("dan-petty/devops-cli")
    t1 = datetime(2026, 12, 22, 10, 12, 0, tzinfo=UTC)
    t2 = t1 + timedelta(minutes=2)
    assert sweep_job_name(ref, t1) == sweep_job_name(ref, t2)
    t3 = datetime(2026, 12, 22, 10, 15, 0, tzinfo=UTC)
    assert sweep_job_name(ref, t3) != sweep_job_name(ref, t1)

    wf = sweep_workflow(ref, sweep_job_name(ref, t1))
    assert wf["spec"]["workflowTemplateRef"] == {"name": SWEEP_WORKFLOW_TEMPLATE}

    jobs = MagicMock()
    jobs.list_workflows.return_value = ()
    jobs.create_workflow.side_effect = [None, ClusterJobExistsError("exists")]

    first = submit_sweep_workflow("dan-petty/devops-cli", now=t1, jobs=jobs)
    second = submit_sweep_workflow("dan-petty/devops-cli", now=t2, jobs=jobs)

    assert first.created == second.existed
    assert first.existed is None
    assert second.created is None
    assert jobs.create_workflow.call_count == 2


def test_run_metrics_sweep_reads_each_status_page_once_for_all_repos() -> None:
    """`run_metrics_sweep` fetches GitHub and Cloudflare status once across 7 repositories."""
    repos = [f"example/repo-{i}" for i in range(7)]
    gh_calls = 0
    cf_calls = 0
    recorded: list[tuple[str, str, str]] = []
    metrics_ran: list[str] = []

    def fake_gh() -> str:
        nonlocal gh_calls
        gh_calls += 1
        return "gh-ok"

    def fake_cf() -> str:
        nonlocal cf_calls
        cf_calls += 1
        return "cf-ok"

    result = run_metrics_sweep(
        repos,
        fetch_github=fake_gh,
        fetch_cloudflare=fake_cf,
        emit_status=lambda status, source, repo: recorded.append((repo, source, status)),
        run_repo_metrics=lambda repo: metrics_ran.append(repo),
    )

    assert gh_calls == 1
    assert cf_calls == 1
    assert len(result.repos) == 7
    assert metrics_ran == repos
    assert len([r for r in recorded if r[1] == "github"]) == 7
    assert len([r for r in recorded if r[1] == "cloudflare"]) == 7


def test_the_metrics_run_counts_each_repository(otlp: FakeCollector) -> None:
    """`run_metrics_sweep` counts the metrics job of each repository under the row `metrics`. The
    first repository fails with a network error: the sweep counts the error, handles it, keeps
    going to the second repository, and the failed list still names the first (#11126, #11128)."""
    repos = ["example/first", "example/second"]

    def run_repo_metrics(repo: str) -> None:
        if repo == "example/first":
            raise GitNetworkError("timeout")

    result = run_metrics_sweep(repos, run_repo_metrics=run_repo_metrics)

    assert (
        counter_value(
            otlp,
            SERVICE_JOBS_TOTAL.name,
            {
                "repo": "example/first",
                "row": "metrics",
                "result": "error",
                "severity": "handled_error",
                "class": FailureClass.NETWORK.value,
            },
        ),
        counter_value(
            otlp,
            SERVICE_JOBS_TOTAL.name,
            {
                "repo": "example/second",
                "row": "metrics",
                "result": "success",
                "severity": "ok",
                "class": "none",
            },
        ),
        result.repos,
        any("example/first" in name for name in result.failed),
    ) == (1.0, 1.0, ("example/second",), True)


def test_run_sweep_runs_steps_in_pipeline_order_and_rereads_after_each() -> None:
    """When two deterministic steps are due, the sweep runs them in order and rereads after each."""
    lock = MagicMock()
    lock.acquire.return_value = True
    client = MagicMock()
    client.lock.return_value = lock

    events: list[str] = []
    run_sweep_for_repo(
        "example/app",
        client=client,
        due_names=("implement", "watch"),
        step_runner=lambda name: events.append(f"run:{name}"),
        reread_item=lambda name: events.append(f"reread:{name}"),
    )

    assert events == ["run:implement", "reread:implement", "run:watch", "reread:watch"]


def test_sweep_cmd_dry_run_empty_locked_and_run(monkeypatch: pytest.MonkeyPatch) -> None:
    """`devops roadmap sweep` covers dry-run, empty target list, locked skip, and full pass."""
    from types import SimpleNamespace

    from typer.testing import CliRunner

    from devops_cli.commands.roadmap import app as roadmap_app
    from devops_cli.roadmap import run as run_mod
    from devops_cli.roadmap import shared_state, sweep
    from devops_cli.roadmap.stage import stage_pending
    from devops_cli.roadmap.stores import store as store_mod

    runner = CliRunner()
    fake_settings = SimpleNamespace(service=SimpleNamespace(repos=["example/app"]))
    monkeypatch.setattr("devops_cli.config.settings.load_settings", lambda: fake_settings)
    monkeypatch.setattr(
        "devops_cli.commands.roadmap_jobs._skip_scheduled_run_if_paused", lambda *_: None
    )

    dry = runner.invoke(roadmap_app, ["sweep", "--dry-run"])
    assert dry.exit_code == 0
    assert "Dry run: would sweep 1 repos: example/app" in dry.output

    fake_settings.service.repos = []
    empty = runner.invoke(roadmap_app, ["sweep"])
    assert empty.exit_code == 0
    assert "No repositories configured for sweep." in empty.output

    fake_settings.service.repos = ["example/app"]
    fake_windows = SimpleNamespace(remaining_ratio=lambda: 0.8)
    monkeypatch.setattr(
        shared_state, "install_shared_windows", lambda _r, optional=True: fake_windows
    )
    fake_store = SimpleNamespace(open_items=lambda: [SimpleNamespace(number=1)])
    monkeypatch.setattr(store_mod, "get_roadmap_store", lambda _r, listing=None: fake_store)
    monkeypatch.setattr(stage_pending, "orphan_mark", lambda _item, _now: None)
    ran_steps: list[tuple[str, str]] = []
    monkeypatch.setattr(
        run_mod,
        "run_due_jobs",
        lambda repo, _store, *, batch, table: ran_steps.append((repo, table[0].name)),
    )

    def _run_sweep(
        repo: str,
        *,
        remaining_ratio: Any = None,
        orphan_check: Any = None,
        step_runner: Any = None,
        due_names: tuple[str, ...] = (),
        event: str = "unset",
    ) -> Any:
        assert (due_names, event) == (tuple(row.name for row in sweep.SWEEP_ROWS), "")
        assert remaining_ratio() == pytest.approx(0.8)
        orphan_check()
        step_runner(sweep.SWEEP_ROWS[0].name)
        return sweep.SweepResult(repo=repo, ran=("watch",))

    monkeypatch.setattr(sweep, "run_sweep_for_repo", _run_sweep)
    ok = runner.invoke(roadmap_app, ["sweep", "--repo", "example/app"])
    assert ok.exit_code == 0
    assert "Swept example/app: ran=1 skipped_budget=0 failed=0" in ok.output
    assert ran_steps == [("example/app", sweep.SWEEP_ROWS[0].name)]

    monkeypatch.setattr(
        sweep,
        "run_sweep_for_repo",
        lambda repo, **_kw: sweep.SweepResult(repo=repo, skipped_locked=True),
    )
    locked = runner.invoke(roadmap_app, ["sweep", "--repo", "example/app"])
    assert locked.exit_code == 0
    assert "Skipped example/app: sweep lock held." in locked.output


def test_metrics_cmd_dry_run_empty_and_collect(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """`devops roadmap metrics` covers dry-run, empty target list, and single status emit."""
    from types import SimpleNamespace

    from typer.testing import CliRunner

    from devops_cli.commands.roadmap import app as roadmap_app
    from devops_cli.roadmap import run as run_mod
    from devops_cli.roadmap import shared_state
    from devops_cli.roadmap.stores import store as store_mod
    from devops_cli.telemetry import service_status

    runner = CliRunner()
    fake_settings = SimpleNamespace(service=SimpleNamespace(repos=["example/a", "example/b"]))
    monkeypatch.setattr("devops_cli.config.settings.load_settings", lambda: fake_settings)
    monkeypatch.setattr(
        "devops_cli.commands.roadmap_jobs._skip_scheduled_run_if_paused", lambda *_: None
    )

    dry = runner.invoke(roadmap_app, ["metrics", "--dry-run"])
    assert dry.exit_code == 0
    assert "Dry run: would collect status and metrics for 2 repos" in dry.output

    fake_settings.service.repos = []
    empty = runner.invoke(roadmap_app, ["metrics"])
    assert empty.exit_code == 0
    assert "No repositories configured for metrics." in empty.output

    fake_settings.service.repos = ["example/a", "example/b"]
    monkeypatch.setattr(run_mod, "_resolve_data_dir", lambda _d=None: tmp_path)
    monkeypatch.setattr(shared_state, "install_shared_windows", lambda _r, optional=True: None)
    monkeypatch.setattr(store_mod, "get_roadmap_store", lambda _r, listing: SimpleNamespace())
    emitted: list[str] = []
    collected: list[str] = []
    monkeypatch.setattr(service_status, "fetch_github_status", lambda: SimpleNamespace(ok=True))
    monkeypatch.setattr(service_status, "fetch_cloudflare_status", lambda: SimpleNamespace(ok=True))
    monkeypatch.setattr(
        service_status,
        "emit_service_status_telemetry",
        lambda _status, source: emitted.append(source),
    )
    monkeypatch.setattr(
        run_mod,
        "_run_metrics_adapter",
        lambda _store, *, repo, clone_path, repo_dir: collected.append(repo),
    )
    res = runner.invoke(roadmap_app, ["metrics"])
    assert res.exit_code == 0
    assert collected == ["example/a", "example/b"]
    assert emitted == ["github", "cloudflare"]
