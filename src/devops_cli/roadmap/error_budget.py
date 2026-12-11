"""Shared 28-day SLO error-budget read and SRE8 implement hold policy (#7805).

One budget read (`read_slo_budgets`) evaluates the repository's Sloth specs over a 28-day window
by calling `evaluate_sre` and `load_slo_specs` once each, feeding both the `incident` row and the
`implement` row hold without duplicating Prometheus queries or Sloth spec parsing.

The SRE8 hold policy (`evaluate_error_budget_hold`) matches an item to a service from the
environment tree's `catalog.toml` (loaded via `find_environment` with an empty-catalog fallback so
repositories without an environment tree never raise `ConfigurationError`) and holds plain items
for services with a spent 28-day budget (`budget_left <= 0.0`), while exempting fixes of the spent
SLO's spec, `priority/p0-critical` items, and `type/security` items.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import TYPE_CHECKING, Any, Final, Literal

import httpx2

from devops_cli.exceptions.base import DevOpsCLIError
from devops_cli.exceptions.config import ConfigurationError
from devops_cli.exceptions.k8s import CatalogError
from devops_cli.k8s.catalog import CATALOG_TOML_NAME, CatalogServiceEntry, load_catalog_entries
from devops_cli.k8s.environment import find_environment
from devops_cli.prometheus.slo_rules import SLO_WINDOW_DAYS, load_slo_specs
from devops_cli.roadmap.project_review.data import ReviewWindow, WindowKind
from devops_cli.roadmap.project_review.sre import DEFAULT_SLOS_SUBPATH, evaluate_sre

if TYPE_CHECKING:
    from devops_cli.config.settings import Settings

_SCOPE_PREFIX: Final = "scope/"
_P0_LABEL: Final = "priority/p0-critical"
_SECURITY_LABEL: Final = "type/security"
ERROR_BUDGET_READ_ERRORS: Final[tuple[type[Exception], ...]] = (
    DevOpsCLIError,
    httpx2.HTTPError,
    OSError,
    ValueError,
    RuntimeError,
)


@dataclass(frozen=True)
class SloBudgetState:
    """28-day error-budget snapshot of one Sloth SLO (#7805)."""

    slo: str
    service: str
    budget_left: float
    budget_used_percent: float
    events: float
    spec_path: str | None = None

    def to_incident_dict(self) -> dict[str, Any]:
        """Return the dict shape consumed by `evaluate_slo_budget_triggers`."""
        return {
            "slo": self.slo,
            "budget_used_percent": self.budget_used_percent,
            "events": self.events,
        }


@dataclass(frozen=True)
class ErrorBudgetHoldDecision:
    """Outcome of asking the SRE8 error-budget hold for one roadmap item (#7805)."""

    action: Literal["hold", "pass"]
    service: str | None = None
    reason: str = ""
    exemption: str | None = None
    slo: str | None = None


def _default_28d_window(now: datetime | None = None) -> ReviewWindow:
    end = (now or datetime.now(UTC)).astimezone(UTC)
    start = end - timedelta(days=SLO_WINDOW_DAYS)
    return ReviewWindow(
        kind=WindowKind.PERIOD,
        id=f"{start.date().isoformat()}..{end.date().isoformat()}",
        base_sha="",
        head_sha="",
        start=start,
        end=end,
        previous_id=None,
    )


def _relative_posix(path: Path, checkout: Path) -> str:
    try:
        return path.relative_to(checkout).as_posix()
    except ValueError:
        return path.as_posix()


def _normalize_path(raw: str) -> str:
    return Path(raw.strip()).as_posix().lstrip("./")


def read_slo_budgets(
    checkout: Path,
    *,
    repo: str,
    prometheus_url: str | None,
    window: ReviewWindow | None = None,
    now: datetime | None = None,
    slo_dir: Path | None = None,
) -> tuple[SloBudgetState, ...]:
    """Read 28-day error-budget states once via `evaluate_sre` and `load_slo_specs` (#7805)."""
    if not prometheus_url:
        return ()
    review_window = window or _default_28d_window(now)
    specs_path = slo_dir if slo_dir is not None else checkout.joinpath(*DEFAULT_SLOS_SUBPATH)
    specs = load_slo_specs(specs_path)
    spec_paths = {
        f"{spec.service}/{spec.name}": _relative_posix(spec.path, checkout) for spec in specs
    }
    review = evaluate_sre(
        checkout=checkout,
        repo=repo,
        window=review_window,
        prometheus_url=prometheus_url,
        slo_dir=slo_dir,
    )
    return tuple(
        SloBudgetState(
            slo=row.slo,
            service=row.service,
            budget_left=row.budget_left.value,
            budget_used_percent=row.budget_used.value * 100.0,
            events=row.events.value,
            spec_path=spec_paths.get(row.slo),
        )
        for row in review.slos
    )


def load_service_catalog(
    *,
    catalog_path: Path | None = None,
    start: Path | None = None,
    settings: Settings | None = None,
) -> tuple[CatalogServiceEntry, ...]:
    """Load `catalog.toml` from `catalog_path` or `find_environment`, returning `()` when absent."""
    if catalog_path is not None:
        target = catalog_path / CATALOG_TOML_NAME if catalog_path.is_dir() else catalog_path
    else:
        try:
            env = find_environment(settings=settings, start=start)
        except ConfigurationError:
            return ()
        if env is None:
            return ()
        target = env.root / CATALOG_TOML_NAME
    if not target.is_file():
        return ()
    try:
        return load_catalog_entries(target)
    except CatalogError:
        return ()


def match_item_service(
    labels: Iterable[str],
    changed_paths: Iterable[str],
    catalog: Sequence[CatalogServiceEntry],
) -> str | None:
    """Match an item to a catalog service by `scope/<service>` label first, else changed path segments."""
    if not catalog:
        return None
    service_names = {entry.name for entry in catalog}
    app_to_service = {app: entry.name for entry in catalog for app in entry.applications}

    for raw_label in labels:
        label = raw_label.strip().lower()
        if label.startswith(_SCOPE_PREFIX):
            candidate = label[len(_SCOPE_PREFIX) :].strip()
            if candidate in service_names:
                return candidate

    for raw_path in changed_paths:
        for segment in Path(raw_path).parts:
            if segment in service_names:
                return segment
            if segment in app_to_service:
                return app_to_service[segment]

    return None


def evaluate_error_budget_hold(
    *,
    labels: Iterable[str],
    changed_paths: Iterable[str],
    budget_states: Sequence[SloBudgetState],
    catalog: Sequence[CatalogServiceEntry],
) -> ErrorBudgetHoldDecision:
    """Evaluate SRE8 error-budget hold for one item against 28-day SLO budgets and exemptions."""
    label_list = tuple(labels)
    path_list = tuple(changed_paths)
    service = match_item_service(label_list, path_list, catalog)
    if service is None:
        return ErrorBudgetHoldDecision(action="pass", reason="no-service-match")

    service_states = [state for state in budget_states if state.service == service]
    if not service_states:
        return ErrorBudgetHoldDecision(action="pass", service=service, reason="no-budget-data")

    spent = [state for state in service_states if state.budget_left <= 0.0]
    if not spent:
        return ErrorBudgetHoldDecision(action="pass", service=service, reason="budget-available")

    normalized_labels = {label.strip().lower() for label in label_list}
    if _P0_LABEL in normalized_labels:
        return ErrorBudgetHoldDecision(
            action="pass",
            service=service,
            reason="exempt:p0",
            exemption="p0",
            slo=spent[0].slo,
        )
    if _SECURITY_LABEL in normalized_labels:
        return ErrorBudgetHoldDecision(
            action="pass",
            service=service,
            reason="exempt:security",
            exemption="security",
            slo=spent[0].slo,
        )

    normalized_paths = {_normalize_path(path) for path in path_list if path.strip()}
    for state in spent:
        if state.spec_path and _normalize_path(state.spec_path) in normalized_paths:
            return ErrorBudgetHoldDecision(
                action="pass",
                service=service,
                reason="exempt:slo-fix",
                exemption="slo-fix",
                slo=state.slo,
            )

    return ErrorBudgetHoldDecision(
        action="hold",
        service=service,
        reason="budget-spent",
        slo=spent[0].slo,
    )
