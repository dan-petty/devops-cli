"""Daily LiteLLM gateway failure splits rolled up from Prometheus to the object store (#8624)."""

from __future__ import annotations

import json
import re
from collections import defaultdict
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from typing import Any, Final

from devops_cli.config.defaults import (
    DEFAULT_GATEWAY_ROLLUP_ERROR_LABEL,
    DEFAULT_GATEWAY_ROLLUP_MODEL_LABEL,
    DEFAULT_HTTP_TIMEOUT_SECONDS,
)
from devops_cli.config.settings import Settings, load_settings
from devops_cli.exceptions import DevOpsCLIError, ValidationError
from devops_cli.http.egress import EgressLevel
from devops_cli.prometheus.client import PrometheusClient
from devops_cli.store.kinds import full_object_key, resolve_content_kind
from devops_cli.store.ops import build_client_from_settings

GATEWAY_FAILURE_METRIC: Final[str] = "litellm_deployment_failure_responses_total"
GATEWAY_FAILURES_KIND: Final[str] = "gateway-failures"
GATEWAY_ROLLUP_SCHEDULE: Final[str] = "15 1 * * *"
GATEWAY_ROLLUP_CONTENT_TYPE: Final[str] = "application/json"
_LABEL_NAME_RE: Final[re.Pattern[str]] = re.compile(r"^[a-zA-Z_][a-zA-Z0-9_]*$")


class GatewayRollupError(DevOpsCLIError):
    """Raised when the daily gateway failure rollup cannot produce a valid split."""


@dataclass(frozen=True, slots=True)
class GatewayFailureRow:
    """One daily gateway failure count for a `(model_group, error_class)` pair."""

    day: str
    model_group: str
    error_class: str
    n: int

    def to_dict(self) -> dict[str, str | int]:
        """Serialize the row to a JSON-ready dictionary."""
        return {
            "day": self.day,
            "model_group": self.model_group,
            "error_class": self.error_class,
            "n": self.n,
        }


@dataclass(frozen=True, slots=True)
class GatewayRollupResult:
    """Outcome of querying one UTC day of gateway failures and writing its store object."""

    day: date
    bucket: str
    key: str
    rows: tuple[GatewayFailureRow, ...]
    total_failures: int
    model_label: str
    error_label: str

    def to_dict(self) -> dict[str, Any]:
        """Serialize the rollup summary to a JSON-ready dictionary."""
        return {
            "day": self.day.isoformat(),
            "bucket": self.bucket,
            "key": self.key,
            "model_label": self.model_label,
            "error_label": self.error_label,
            "total_failures": self.total_failures,
            "rows": [row.to_dict() for row in self.rows],
        }


def resolve_rollup_day(day: str | None) -> date:
    """Parse `YYYY-MM-DD` or return yesterday in UTC when `day` is omitted."""
    if day is None:
        return datetime.now(UTC).date() - timedelta(days=1)
    text = day.strip()
    try:
        return date.fromisoformat(text)
    except ValueError as exc:
        raise ValidationError(
            f"Invalid --day '{day}'. Expected ISO UTC date YYYY-MM-DD.",
            field="day",
        ) from exc


def validate_label_name(label: str, *, option: str) -> str:
    """Validate that `label` is a legal PromQL label identifier."""
    cleaned = label.strip()
    if not _LABEL_NAME_RE.match(cleaned):
        raise ValidationError(
            f"Invalid {option} '{label}'. Expected a PromQL label name matching [a-zA-Z_][a-zA-Z0-9_]*.",
            field=option,
        )
    return cleaned


def evaluation_timestamp(day: date) -> str:
    """Return `00:00:00Z` of the day after `day`, closing the full 24h `[1d]` UTC window."""
    next_day = day + timedelta(days=1)
    return f"{next_day.isoformat()}T00:00:00Z"


def split_query(
    model_label: str = DEFAULT_GATEWAY_ROLLUP_MODEL_LABEL,
    error_label: str = DEFAULT_GATEWAY_ROLLUP_ERROR_LABEL,
) -> str:
    """Build the PromQL query that splits 1-day gateway failures by model group and error class."""
    model = validate_label_name(model_label, option="--model-label")
    error = validate_label_name(error_label, option="--error-label")
    return (
        f"sum by ({model}, {error}) "
        f'(increase({GATEWAY_FAILURE_METRIC}{{{model}!="",{error}!=""}}[1d]))'
    )


def total_failures_query() -> str:
    """Build the PromQL query that totals all 1-day gateway failures."""
    return f"sum(increase({GATEWAY_FAILURE_METRIC}[1d]))"


def object_key_for_day(day: date) -> str:
    """Return the normalized object key `gateway-failures/dt=<day>/rows.json`."""
    spec = resolve_content_kind(GATEWAY_FAILURES_KIND)
    return full_object_key(spec, f"dt={day.isoformat()}/rows.json")


def _parse_sample_value(sample: Mapping[str, Any]) -> float | None:
    value = sample.get("value")
    if not isinstance(value, Sequence) or isinstance(value, str | bytes) or len(value) < 2:
        return None
    try:
        parsed = float(value[1])
    except TypeError, ValueError:
        return None
    return parsed


def extract_total_failures(payload: Mapping[str, Any]) -> int:
    """Sum the instant-vector series of `total_failures_query` into an integer count."""
    data = payload.get("data")
    results = data.get("result") if isinstance(data, Mapping) else None
    if not isinstance(results, list):
        return 0
    total = 0.0
    for sample in results:
        if not isinstance(sample, Mapping):
            continue
        parsed = _parse_sample_value(sample)
        if parsed is not None and parsed > 0:
            total += parsed
    return max(0, round(total))


def extract_failure_rows(
    payload: Mapping[str, Any],
    *,
    day: date,
    model_label: str = DEFAULT_GATEWAY_ROLLUP_MODEL_LABEL,
    error_label: str = DEFAULT_GATEWAY_ROLLUP_ERROR_LABEL,
) -> list[GatewayFailureRow]:
    """Read an instant-vector Prometheus response into sorted `GatewayFailureRow` entries."""
    data = payload.get("data")
    results = data.get("result") if isinstance(data, Mapping) else None
    if not isinstance(results, list):
        return []

    counts: dict[tuple[str, str], float] = defaultdict(float)
    for sample in results:
        if not isinstance(sample, Mapping):
            continue
        metric = sample.get("metric")
        if not isinstance(metric, Mapping):
            continue
        model_group = str(metric.get(model_label) or "").strip()
        error_class = str(metric.get(error_label) or "").strip()
        if not model_group or not error_class:
            continue
        parsed = _parse_sample_value(sample)
        if parsed is None or parsed <= 0:
            continue
        counts[(model_group, error_class)] += parsed

    day_text = day.isoformat()
    rows: list[GatewayFailureRow] = []
    for (model_group, error_class), raw_count in sorted(counts.items()):
        n = round(raw_count)
        if n > 0:
            rows.append(
                GatewayFailureRow(
                    day=day_text,
                    model_group=model_group,
                    error_class=error_class,
                    n=n,
                )
            )
    return rows


def collect_gateway_failures(
    day: date,
    *,
    prometheus_url: str,
    prometheus_level: EgressLevel,
    model_label: str = DEFAULT_GATEWAY_ROLLUP_MODEL_LABEL,
    error_label: str = DEFAULT_GATEWAY_ROLLUP_ERROR_LABEL,
    timeout: float = DEFAULT_HTTP_TIMEOUT_SECONDS,
) -> tuple[list[GatewayFailureRow], int]:
    """Query Prometheus for `day` and verify that failures produce at least one split row."""
    model = validate_label_name(model_label, option="--model-label")
    error = validate_label_name(error_label, option="--error-label")
    at = evaluation_timestamp(day)
    with PrometheusClient(prometheus_url, prometheus_level, timeout=timeout) as prom:
        split_payload = prom.query(split_query(model, error), at=at)
        total_payload = prom.query(total_failures_query(), at=at)

    rows = extract_failure_rows(split_payload, day=day, model_label=model, error_label=error)
    total_failures = extract_total_failures(total_payload)
    if total_failures > 0 and not rows:
        raise GatewayRollupError(
            f"Gateway failure total is {total_failures} for {day.isoformat()}, but the split "
            f"query returned no series. Verify --model-label ({model}) and --error-label ({error})."
        )
    return rows, total_failures


def encode_rollup_payload(
    day: date,
    rows: Sequence[GatewayFailureRow],
    *,
    model_label: str = DEFAULT_GATEWAY_ROLLUP_MODEL_LABEL,
    error_label: str = DEFAULT_GATEWAY_ROLLUP_ERROR_LABEL,
) -> bytes:
    """Encode the daily failure rows as one UTF-8 JSON object."""
    document = {
        "day": day.isoformat(),
        "model_label": model_label,
        "error_label": error_label,
        "rows": [row.to_dict() for row in rows],
    }
    return (json.dumps(document, indent=2, sort_keys=True) + "\n").encode("utf-8")


def write_gateway_rollup(
    day: date,
    rows: Sequence[GatewayFailureRow],
    *,
    model_label: str = DEFAULT_GATEWAY_ROLLUP_MODEL_LABEL,
    error_label: str = DEFAULT_GATEWAY_ROLLUP_ERROR_LABEL,
    settings: Settings | None = None,
    store_endpoint: str | None = None,
) -> tuple[str, str]:
    """Write `rows` as one JSON object under the `gateway-failures` store kind."""
    cfg_settings = settings or load_settings()
    spec = resolve_content_kind(GATEWAY_FAILURES_KIND)
    key = object_key_for_day(day)
    client = build_client_from_settings(cfg_settings, endpoint_url=store_endpoint)
    payload = encode_rollup_payload(day, rows, model_label=model_label, error_label=error_label)
    client.put_bytes(spec.bucket, key, payload, content_type=GATEWAY_ROLLUP_CONTENT_TYPE)
    return spec.bucket, key


def run_gateway_rollup(
    day: date,
    *,
    prometheus_url: str,
    prometheus_level: EgressLevel,
    model_label: str = DEFAULT_GATEWAY_ROLLUP_MODEL_LABEL,
    error_label: str = DEFAULT_GATEWAY_ROLLUP_ERROR_LABEL,
    settings: Settings | None = None,
    store_endpoint: str | None = None,
    timeout: float = DEFAULT_HTTP_TIMEOUT_SECONDS,
) -> GatewayRollupResult:
    """Collect daily gateway failure splits from Prometheus and write them to the object store."""
    model = validate_label_name(model_label, option="--model-label")
    error = validate_label_name(error_label, option="--error-label")
    rows, total_failures = collect_gateway_failures(
        day,
        prometheus_url=prometheus_url,
        prometheus_level=prometheus_level,
        model_label=model,
        error_label=error,
        timeout=timeout,
    )
    bucket, key = write_gateway_rollup(
        day,
        rows,
        model_label=model,
        error_label=error,
        settings=settings,
        store_endpoint=store_endpoint,
    )
    return GatewayRollupResult(
        day=day,
        bucket=bucket,
        key=key,
        rows=tuple(rows),
        total_failures=total_failures,
        model_label=model,
        error_label=error,
    )


__all__ = [
    "GATEWAY_FAILURES_KIND",
    "GATEWAY_FAILURE_METRIC",
    "GATEWAY_ROLLUP_CONTENT_TYPE",
    "GATEWAY_ROLLUP_SCHEDULE",
    "GatewayFailureRow",
    "GatewayRollupError",
    "GatewayRollupResult",
    "collect_gateway_failures",
    "encode_rollup_payload",
    "evaluation_timestamp",
    "extract_failure_rows",
    "extract_total_failures",
    "object_key_for_day",
    "resolve_rollup_day",
    "run_gateway_rollup",
    "split_query",
    "total_failures_query",
    "validate_label_name",
    "write_gateway_rollup",
]
