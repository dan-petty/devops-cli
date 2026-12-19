"""Tests for 28-day SLO error-budget read, incident feed, and SRE8 implement hold (#7805)."""

from __future__ import annotations

import logging
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest

from devops_cli.config.settings import (
    RoadmapIncidentConfig,
    RoadmapIncidentTriggersConfig,
    Settings,
    load_settings,
)
from devops_cli.exceptions.config import ConfigurationError
from devops_cli.k8s.catalog import CatalogServiceEntry
from devops_cli.k8s.cluster_job import RUNNER_TEMPLATE
from devops_cli.k8s.environment import EnvironmentTree
from devops_cli.prometheus.slo_specs import SLO_WINDOW_DAYS, SloSpec
from devops_cli.roadmap.implement.implement_submit import run_implement_round
from devops_cli.roadmap.project_review.data import (
    QueriedNumber,
    ReviewWindow,
    SloRow,
    SreReview,
    WindowKind,
)
from devops_cli.roadmap.project_review.sre import DEFAULT_SLOS_SUBPATH
from devops_cli.roadmap.run import NO_MODEL_ROWS
from tests.support.fakes.github import GitHubApiFake
from tests.support.fakes.kubernetes import FakeCluster
from tests.support.fakes.roadmap_store import InMemoryRoadmapStore
from tests.support.job_templates import cronjob_template
from tests.support.roadmap_implement import (
    TASKS,
    push_staged_branch,
    route_pull_status,
    seed_staged,
)
from tests.support.roadmap_stage import STAGE_REPO, StageRepo

pytestmark = [
    pytest.mark.usefixtures("keyring_store", "app_slug", "openspec_passes"),
    pytest.mark.live("git"),
]

_NOW = datetime(2026, 12, 10, 12, 0, 0, tzinfo=UTC)
_PROM_URL = "http://prometheus.example.com:9090"


def _window_28d() -> ReviewWindow:
    return ReviewWindow(
        kind=WindowKind.PERIOD,
        id="2026-11-12..2026-12-10",
        base_sha="",
        head_sha="",
        start=_NOW - timedelta(days=SLO_WINDOW_DAYS),
        end=_NOW,
        previous_id=None,
    )


def _slo_row(
    *,
    service: str = "web",
    name: str = "requests-availability",
    budget_used: float = 1.0,
    budget_left: float = 0.0,
    events: float = 100.0,
) -> SloRow:
    return SloRow(
        slo=f"{service}/{name}",
        service=service,
        name=name,
        sli_definition="good requests over total requests",
        objective=0.99,
        events=QueriedNumber(value=events, query="total_q"),
        bad_events=QueriedNumber(value=1.0, query="bad_q"),
        sli=QueriedNumber(value=0.99, query="sli_q"),
        budget=QueriedNumber(value=1.0, query="budget_q"),
        budget_used=QueriedNumber(value=budget_used, query="used_q"),
        budget_left=QueriedNumber(value=budget_left, query="left_q"),
        burn_rate=QueriedNumber(value=1.0, query="burn_q"),
        max_1h_burn_rate=None,
        status="breached" if budget_left <= 0.0 else "met",
    )


def _slo_spec(
    checkout: Path, *, service: str = "web", name: str = "requests-availability"
) -> SloSpec:
    spec_path = checkout.joinpath(*DEFAULT_SLOS_SUBPATH, f"{service}-{name}.yaml")
    return SloSpec(
        path=spec_path,
        service=service,
        name=name,
        objective=Decimal("99.0"),
        description="web availability",
        error_query="err({{.window}})",
        total_query="tot({{.window}})",
        alerting_name="WebRequestsAvailability",
    )


def _catalog() -> tuple[CatalogServiceEntry, ...]:
    return (
        CatalogServiceEntry(
            name="web",
            applications=("web-frontend",),
            tier=1,
            data_class="internal",
        ),
        CatalogServiceEntry(
            name="devops",
            applications=("devops-cli",),
            tier=2,
            data_class="internal",
        ),
    )


def test_error_budget_mode_setting_defaults_to_plan() -> None:
    """`roadmap.error_budget.mode` has type `RowMode` and defaults to `plan` (#7805)."""
    from devops_cli.config.settings import RoadmapErrorBudgetConfig

    loaded = load_settings()
    assert loaded.roadmap.error_budget.mode == "plan"
    assert isinstance(loaded.roadmap.error_budget, RoadmapErrorBudgetConfig)


def test_read_slo_budgets_reuses_evaluate_sre_and_load_slo_specs(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """One 28-day budget read calls `evaluate_sre` and `load_slo_specs` once each (#7805)."""
    from devops_cli.roadmap import error_budget as eb_mod

    sre_calls: list[dict[str, Any]] = []
    spec_calls: list[Path] = []
    window = _window_28d()
    fixture_row = _slo_row()
    fixture_spec = _slo_spec(tmp_path)

    def _fake_evaluate_sre(**kwargs: Any) -> SreReview:
        sre_calls.append(kwargs)
        return SreReview(slos=[fixture_row])

    def _fake_load_slo_specs(directory: Path) -> list[SloSpec]:
        spec_calls.append(directory)
        return [fixture_spec]

    monkeypatch.setattr(eb_mod, "evaluate_sre", _fake_evaluate_sre)
    monkeypatch.setattr(eb_mod, "load_slo_specs", _fake_load_slo_specs)

    states = eb_mod.read_slo_budgets(
        tmp_path,
        repo="octocat/Hello-World",
        prometheus_url=_PROM_URL,
        window=window,
    )

    assert len(sre_calls) == 1
    assert sre_calls[0]["checkout"] == tmp_path
    assert sre_calls[0]["window"] == window
    assert sre_calls[0]["prometheus_url"] == _PROM_URL
    assert spec_calls == [tmp_path.joinpath(*DEFAULT_SLOS_SUBPATH)]

    assert len(states) == 1
    assert states[0].slo == "web/requests-availability"
    assert states[0].service == "web"
    assert states[0].budget_left == 0.0
    assert states[0].budget_used_percent == 100.0
    assert states[0].events == 100.0
    assert states[0].spec_path == "k8s/devops/monitoring/slos/web-requests-availability.yaml"

    # Unset Prometheus URL returns no states without calling evaluate_sre.
    assert eb_mod.read_slo_budgets(tmp_path, repo="octocat/Hello-World", prometheus_url=None) == ()
    assert len(sre_calls) == 1


def test_incident_row_is_clone_row_and_passes_budget_states_to_incident_job(
    tmp_path: Path,
    github_api: GitHubApiFake,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """`incident` row clones the repo and feeds `slo_budget_states` that trigger `slo_budget` (#7805)."""
    del github_api
    from devops_cli.roadmap import error_budget as eb_mod
    from devops_cli.roadmap import incident as incident_mod
    from devops_cli.roadmap import run as run_mod

    incident_row = next(row for row in NO_MODEL_ROWS if row.name == "incident")
    assert incident_row.needs_clone is True

    settings = Settings.model_validate(
        {
            "prometheus": {"url": _PROM_URL},
            "roadmap": {"incident": {"mode": "plan"}},
        }
    )
    monkeypatch.setattr(run_mod, "load_settings", lambda: settings)

    read_calls: list[Path] = []
    spent = eb_mod.SloBudgetState(
        slo="web/requests-availability",
        service="web",
        budget_left=0.0,
        budget_used_percent=100.0,
        events=100.0,
        spec_path="k8s/devops/monitoring/slos/web-requests-availability.yaml",
    )

    def _fake_read_budgets(checkout: Path, **kwargs: Any) -> tuple[eb_mod.SloBudgetState, ...]:
        read_calls.append(checkout)
        return (spent,)

    recorded: list[dict[str, Any]] = []

    def _fake_run_incident_job(repo: str, *, config: Any, **kwargs: Any) -> Any:
        recorded.append({"repo": repo, **kwargs})
        return incident_mod.IncidentRunResult(mode=config.mode)

    original_run_incident_job = incident_mod.run_incident_job
    monkeypatch.setattr(eb_mod, "read_slo_budgets", _fake_read_budgets)
    monkeypatch.setattr(incident_mod, "run_incident_job", _fake_run_incident_job)

    incident_row.runner(repo="octocat/Hello-World", clone_path=tmp_path, now=_NOW)

    assert read_calls == [tmp_path]
    assert len(recorded) == 1
    assert recorded[0]["include_global_triggers"] is False
    assert recorded[0]["include_slo_triggers"] is True
    states = recorded[0]["slo_budget_states"]
    assert states == [
        {"slo": "web/requests-availability", "budget_used_percent": 100.0, "events": 100.0}
    ]

    signals = incident_mod.evaluate_slo_budget_triggers(
        states,
        RoadmapIncidentTriggersConfig(),
        now=_NOW,
    )
    assert [s.incident_class for s in signals] == ["slo_budget"]

    # End-to-end through run_incident_job with include_global_triggers=False + include_slo_triggers=True.
    monkeypatch.setattr(incident_mod, "run_incident_job", original_run_incident_job)
    monkeypatch.setattr(incident_mod, "evaluate_required_check_triggers", lambda *a, **kw: [])
    monkeypatch.setattr(incident_mod, "evaluate_revert_commit_triggers", lambda *a, **kw: [])
    res = incident_mod.run_incident_job(
        "octocat/Hello-World",
        config=RoadmapIncidentConfig.model_validate({"mode": "plan"}),
        now=_NOW,
        slo_budget_states=states,
        include_global_triggers=False,
        include_slo_triggers=True,
    )
    assert [s.incident_class for s in res.planned_signals] == ["slo_budget"]


def test_hold_policy_holds_plain_item_and_passes_exempt_classes() -> None:
    """Spent 28-day budget holds plain items and passes SLO fix, P0, and security items (#7805)."""
    from devops_cli.roadmap.error_budget import SloBudgetState, evaluate_error_budget_hold

    catalog = _catalog()
    spent = (
        SloBudgetState(
            slo="web/requests-availability",
            service="web",
            budget_left=0.0,
            budget_used_percent=100.0,
            events=100.0,
            spec_path="k8s/devops/monitoring/slos/web-requests-availability.yaml",
        ),
    )

    plain = evaluate_error_budget_hold(
        labels=("scope/web", "type/feature", "priority/p2-medium"),
        changed_paths=("src/web/handler.py",),
        budget_states=spent,
        catalog=catalog,
    )
    assert plain.action == "hold"
    assert plain.service == "web"
    assert plain.reason == "budget-spent"

    slo_fix = evaluate_error_budget_hold(
        labels=("scope/web", "type/bug"),
        changed_paths=("k8s/devops/monitoring/slos/web-requests-availability.yaml",),
        budget_states=spent,
        catalog=catalog,
    )
    assert slo_fix.action == "pass"
    assert slo_fix.exemption == "slo-fix"

    p0 = evaluate_error_budget_hold(
        labels=("scope/web", "priority/p0-critical"),
        changed_paths=("src/web/handler.py",),
        budget_states=spent,
        catalog=catalog,
    )
    assert p0.action == "pass"
    assert p0.exemption == "p0"

    security = evaluate_error_budget_hold(
        labels=("scope/web", "type/security"),
        changed_paths=("src/web/handler.py",),
        budget_states=spent,
        catalog=catalog,
    )
    assert security.action == "pass"
    assert security.exemption == "security"


def test_match_item_service_by_scope_label_service_path_and_app_path() -> None:
    """Service matching reads `scope/<service>` first, then catalog service or app path segments (#7805)."""
    from devops_cli.roadmap.error_budget import match_item_service

    catalog = _catalog()
    assert match_item_service(("scope/devops",), (), catalog) == "devops"
    assert match_item_service((), ("k8s/devops/configmap.yaml",), catalog) == "devops"
    assert match_item_service((), ("apps/devops-cli/values.yaml",), catalog) == "devops"
    assert match_item_service(("scope/web",), ("k8s/devops/configmap.yaml",), catalog) == "web"
    assert match_item_service((), ("docs/README.md",), catalog) is None


def test_load_service_catalog_uses_profile_fact_and_empty_fallback(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Missing env tree, `ConfigurationError`, or missing `catalog.toml` yields empty catalog (#7805)."""
    from devops_cli.roadmap import error_budget as eb_mod

    # 1. No environment tree -> empty catalog, no exception.
    monkeypatch.setattr(eb_mod, "find_environment", lambda **kw: None)
    assert eb_mod.load_service_catalog(start=tmp_path) == ()

    # 2. Tree with no catalog.toml -> empty catalog.
    empty_tree = tmp_path / "empty_tree"
    empty_tree.mkdir()
    monkeypatch.setattr(
        eb_mod, "find_environment", lambda **kw: EnvironmentTree(empty_tree, tmp_path)
    )
    assert eb_mod.load_service_catalog(start=tmp_path) == ()

    # 3. find_environment raises ConfigurationError -> empty catalog.
    def _raise_cfg(**kw: Any) -> EnvironmentTree | None:
        raise ConfigurationError("no tree")

    monkeypatch.setattr(eb_mod, "find_environment", _raise_cfg)
    assert eb_mod.load_service_catalog(start=tmp_path) == ()

    # 4 & 5. Valid catalog.toml via explicit path and via find_environment.
    valid_tree = tmp_path / "valid_tree"
    valid_tree.mkdir()
    catalog_file = valid_tree / "catalog.toml"
    catalog_file.write_text(
        '[[service]]\nname = "devops"\napplications = ["devops-cli"]\ntier = 2\ndata_class = "internal"\n',
        encoding="utf-8",
    )
    explicit = eb_mod.load_service_catalog(catalog_path=catalog_file)
    assert [entry.name for entry in explicit] == ["devops"]

    monkeypatch.setattr(
        eb_mod, "find_environment", lambda **kw: EnvironmentTree(valid_tree, tmp_path)
    )
    from_env = eb_mod.load_service_catalog(start=tmp_path)
    assert [entry.name for entry in from_env] == ["devops"]


def test_missing_budget_data_applies_no_hold() -> None:
    """No budget state for the matched service returns `pass` naming missing budget data (#7805)."""
    from devops_cli.roadmap.error_budget import evaluate_error_budget_hold

    decision = evaluate_error_budget_hold(
        labels=("scope/web",),
        changed_paths=(),
        budget_states=(),
        catalog=_catalog(),
    )
    assert decision.action == "pass"
    assert decision.service == "web"
    assert "no-budget-data" in decision.reason

    # Remaining positive budget returns pass (budget-available).
    from devops_cli.roadmap.error_budget import SloBudgetState

    available = evaluate_error_budget_hold(
        labels=("scope/web",),
        changed_paths=(),
        budget_states=(
            SloBudgetState(
                slo="web/requests-availability",
                service="web",
                budget_left=0.5,
                budget_used_percent=50.0,
                events=100.0,
            ),
        ),
        catalog=_catalog(),
    )
    assert available.action == "pass"
    assert available.reason == "budget-available"

    # Unmatched service returns pass (no-service-match).
    unmatched = evaluate_error_budget_hold(
        labels=("scope/other",),
        changed_paths=(),
        budget_states=(),
        catalog=_catalog(),
    )
    assert unmatched.action == "pass"
    assert unmatched.reason == "no-service-match"


@pytest.mark.parametrize("mode", ["off", "plan", "on"])
def test_implement_round_respects_error_budget_mode(
    mode: str,
    stage_repo: StageRepo,
    github_api: GitHubApiFake,
    cluster: FakeCluster,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Implement round skips reads in `off`, logs & starts in `plan`, holds in `on` (#7805)."""
    from devops_cli.roadmap import error_budget as eb_mod
    from devops_cli.roadmap.implement import implement_submit as submit_mod

    route_pull_status(github_api)
    store = InMemoryRoadmapStore(repo=STAGE_REPO)
    cluster.custom_objects.objects[("batch", "v1", "cronjobs")] = [
        cronjob_template(RUNNER_TEMPLATE)
    ]
    number = seed_staged(
        store,
        labels=("type/feature", "effort/low", "scope/web"),
        priority="P2-Medium",
    )
    push_staged_branch(stage_repo, number=number, tasks=TASKS)

    settings = Settings.model_validate(
        {
            "prometheus": {"url": _PROM_URL},
            "roadmap": {"error_budget": {"mode": mode}},
        }
    )
    monkeypatch.setattr(submit_mod, "load_settings", lambda: settings)
    monkeypatch.setattr(submit_mod, "load_service_catalog", lambda **kw: _catalog())

    read_calls: list[Path] = []
    spent = (
        eb_mod.SloBudgetState(
            slo="web/requests-availability",
            service="web",
            budget_left=0.0,
            budget_used_percent=100.0,
            events=100.0,
            spec_path="k8s/devops/monitoring/slos/web-requests-availability.yaml",
        ),
    )

    def _fake_read_budgets(checkout: Path, **kw: Any) -> tuple[eb_mod.SloBudgetState, ...]:
        read_calls.append(checkout)
        return spent

    monkeypatch.setattr(submit_mod, "read_slo_budgets", _fake_read_budgets)

    with caplog.at_level(logging.INFO):
        result = run_implement_round(store, repo=STAGE_REPO, source=stage_repo.clone)

    if mode == "off":
        assert read_calls == []
        assert len(result.created) == 1
    elif mode == "plan":
        assert len(read_calls) == 1
        assert len(result.created) == 1
        assert any("budget-spent" in rec.message for rec in caplog.records)
    else:
        assert len(read_calls) == 1
        assert result.created == ()
        assert any("budget-spent" in rec.message for rec in caplog.records)


def test_implement_round_starts_item_when_budget_read_raises(
    stage_repo: StageRepo,
    github_api: GitHubApiFake,
    cluster: FakeCluster,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """A failed budget read logs no-budget-data and starts the item even in mode `on` (#7805)."""
    from devops_cli.roadmap.implement import implement_submit as submit_mod

    route_pull_status(github_api)
    store = InMemoryRoadmapStore(repo=STAGE_REPO)
    cluster.custom_objects.objects[("batch", "v1", "cronjobs")] = [
        cronjob_template(RUNNER_TEMPLATE)
    ]
    number = seed_staged(
        store,
        labels=("type/feature", "effort/low", "scope/web"),
        priority="P2-Medium",
    )
    push_staged_branch(stage_repo, number=number, tasks=TASKS)

    settings = Settings.model_validate(
        {
            "prometheus": {"url": _PROM_URL},
            "roadmap": {"error_budget": {"mode": "on"}},
        }
    )
    monkeypatch.setattr(submit_mod, "load_settings", lambda: settings)
    monkeypatch.setattr(submit_mod, "load_service_catalog", lambda **kw: _catalog())

    def _boom(*a: Any, **kw: Any) -> Any:
        raise RuntimeError("prometheus unreachable")

    monkeypatch.setattr(submit_mod, "read_slo_budgets", _boom)

    with caplog.at_level(logging.INFO):
        result = run_implement_round(store, repo=STAGE_REPO, source=stage_repo.clone)

    assert len(result.created) == 1
    assert any("no budget data" in rec.message.lower() for rec in caplog.records)
