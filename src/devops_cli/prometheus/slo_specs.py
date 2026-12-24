"""Read Sloth `prometheus/v1` SLO specifications for the catalog, dashboards, and rules (#7504)."""

from __future__ import annotations

import re
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path
from typing import Any, Final

import yaml

from devops_cli.exceptions import ConfigurationError
from devops_cli.prometheus.promql import outer_grouping_labels

# The window of each SLO: 28 days, the built-in `google-28d` window of Sloth.
SLO_WINDOW_DAYS: Final = 28
# The percent that a spec writes its objective in, against the ratio that it records.
_PERCENT: Final = Decimal(100)
# The eight error-ratio windows that Sloth v0.16.0 records for a 28-day SLO.
SLO_RATIO_WINDOWS: Final[tuple[tuple[str, str], ...]] = (
    ("slo:sli_error:ratio_rate5m", "5m"),
    ("slo:sli_error:ratio_rate30m", "30m"),
    ("slo:sli_error:ratio_rate1h", "1h"),
    ("slo:sli_error:ratio_rate2h", "2h"),
    ("slo:sli_error:ratio_rate6h", "6h"),
    ("slo:sli_error:ratio_rate1d", "1d"),
    ("slo:sli_error:ratio_rate3d", "3d"),
    ("slo:sli_error:ratio_rate4w", "4w"),
)
# The range selector of an `increase()` call, up to its `]`, when no modifier follows it. A label value
# can hold parentheses, so the pattern reads a string as one part.
_INCREASE_RANGE: Final = re.compile(r'\bincrease\((?:[^()"]|"(?:[^"\\]|\\.)*")*\](?=\s*\))')
# Every recording-rule metric name that Sloth v0.16.0 emits for a 28-day SLO.
SLO_RECORD_NAMES: Final[tuple[str, ...]] = (
    *(record for record, _ in SLO_RATIO_WINDOWS),
    "slo:objective:ratio",
    "slo:error_budget:ratio",
    "slo:time_period:days",
    "slo:current_burn_rate:ratio",
    "slo:period_burn_rate:ratio",
    "slo:period_error_budget_remaining:ratio",
    "sloth_slo_info",
)


@dataclass(frozen=True)
class SloSpec:
    """One Sloth `prometheus/v1` spec: the service of the catalog and its one SLO."""

    path: Path
    service: str
    name: str
    objective: Decimal
    description: str
    error_query: str
    total_query: str
    alerting_name: str

    @property
    def grouping(self) -> frozenset[str]:
        """The outer labels that the total query groups by."""
        return outer_grouping_labels(self.total_query)

    @property
    def group_name(self) -> str:
        """The legacy stem identifier `slo-<file stem>`."""
        return f"slo-{self.path.stem}"

    @property
    def sloth_id(self) -> str:
        """The `sloth_id` that Sloth assigns to `<service>-<name>`."""
        return f"{self.service}-{self.name}"

    @property
    def error_budget(self) -> Decimal:
        """The budget ratio of the objective: `1 - objective / 100`."""
        return 1 - self.objective / _PERCENT


def _field(document: Any, path: Path, *keys: str) -> Any:
    """Return the nested value under `keys` of a spec document or raise `ConfigurationError`."""
    value = document
    for key in keys:
        if not isinstance(value, dict) or key not in value:
            raise ConfigurationError(f"{path}: the Sloth spec holds no `{'.'.join(keys)}`")
        value = value[key]
    return value


def _alerting_name(slo: Any, path: Path) -> str:
    """The alert name from `alerting.name`, or the CamelCase stem of the spec file."""
    alerting = slo.get("alerting") if isinstance(slo, dict) else None
    name = alerting.get("name") if isinstance(alerting, dict) else None
    if name:
        return str(name)
    return "".join(part.capitalize() for part in path.stem.split("-"))


def load_slo_spec(path: Path) -> SloSpec:
    """Load and validate a single-SLO Sloth `prometheus/v1` spec file."""
    document = yaml.safe_load(path.read_text(encoding="utf-8"))
    slos = _field(document, path, "slos")
    if not isinstance(slos, list) or len(slos) != 1:
        raise ConfigurationError(f"{path}: the Sloth spec holds one SLO")
    (slo,) = slos
    return SloSpec(
        path=path,
        service=str(_field(document, path, "service")),
        name=str(_field(slo, path, "name")),
        objective=Decimal(str(_field(slo, path, "objective"))),
        description=str(_field(slo, path, "description")),
        error_query=str(_field(slo, path, "sli", "events", "error_query")),
        total_query=str(_field(slo, path, "sli", "events", "total_query")),
        alerting_name=_alerting_name(slo, path),
    )


def load_slo_specs(directory: Path) -> list[SloSpec]:
    """Load each Sloth spec in `directory` sorted by file name, rejecting duplicate (service, slo)."""
    specs = [load_slo_spec(path) for path in sorted(directory.glob("*.yaml"))]
    seen: dict[tuple[str, str], Path] = {}
    for spec in specs:
        holder = seen.setdefault((spec.service, spec.name), spec.path)
        if holder != spec.path:
            raise ConfigurationError(
                f"{spec.path}: the service `{spec.service}` already holds the SLO "
                f"`{spec.name}` in {holder}"
            )
    return specs


def event_count_query(template: str, window: str) -> str:
    """An SLO query of a spec for a reader that takes its value as a count of events (#11126).

    It fills `{{.window}}` with `window` and makes the range of each `increase()` `anchored`, which
    takes the difference of real samples. A bare range extrapolates, so it reads the one event of a
    short pod, a sample of 0 and a sample of 1, as 1.5. The spec keeps the bare range, because
    `sloth generate` refuses the modifier. A range of `last_over_time()` also stays bare, because
    Prometheus refuses the modifier there.
    """
    return _INCREASE_RANGE.sub(r"\g<0> anchored", template.replace("{{.window}}", window))


__all__ = [
    "SLO_RATIO_WINDOWS",
    "SLO_RECORD_NAMES",
    "SLO_WINDOW_DAYS",
    "SloSpec",
    "event_count_query",
    "load_slo_spec",
    "load_slo_specs",
]
