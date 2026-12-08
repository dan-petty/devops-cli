"""Shared domain models for Prometheus API responses."""

from __future__ import annotations

from enum import StrEnum

from pydantic import BaseModel, Field, field_validator


class PrometheusSeries(BaseModel):
    """A single time-series result from a Prometheus query."""

    labels: dict[str, str] = Field(default_factory=dict)
    value: str = ""  # instant query: single value string
    values: list[tuple[float, str]] = Field(default_factory=list)  # (timestamp, value)

    @property
    def label_str(self) -> str:
        """Render labels as a comma-separated key=value string, excluding __name__."""
        return ", ".join(f"{k}={v}" for k, v in self.labels.items() if k != "__name__")

    @property
    def series_str(self) -> str:
        """Render series as PromQL selector (`name{k="v"}`, `name`, `{k="v"}`, or `{}`) (#8940)."""
        name = self.labels.get("__name__", "")
        pairs = ", ".join(f'{k}="{v}"' for k, v in self.labels.items() if k != "__name__")
        if name:
            return f"{name}{{{pairs}}}" if pairs else name
        return f"{{{pairs}}}"


def _parse_instant_series(item: dict[str, object]) -> PrometheusSeries:
    """Parse single series entry from instant query result."""
    raw_metric = item.get("metric")
    labels = {str(k): str(v) for k, v in raw_metric.items()} if isinstance(raw_metric, dict) else {}
    val_pair = item.get("value", [None, ""])
    value = str(val_pair[1]) if isinstance(val_pair, list) and len(val_pair) > 1 else ""
    return PrometheusSeries(labels=labels, value=value)


def _parse_prometheus_series_values(raw_values: object) -> list[tuple[float, str]]:
    """Parse timestamp-value pairs for a Prometheus series."""
    if not isinstance(raw_values, list):
        return []
    values: list[tuple[float, str]] = []
    for pair in raw_values:
        if not (isinstance(pair, list) and len(pair) == 2):
            continue
        try:
            values.append((float(pair[0]), str(pair[1])))
        except ValueError, TypeError:
            continue
    return values


def _parse_range_series(item: dict[str, object]) -> PrometheusSeries:
    """Parse single series entry from range query result."""
    raw_metric = item.get("metric")
    labels = {str(k): str(v) for k, v in raw_metric.items()} if isinstance(raw_metric, dict) else {}
    raw_values = item.get("values", [])
    values = _parse_prometheus_series_values(raw_values)
    return PrometheusSeries(labels=labels, values=values)


class PrometheusQueryResult(BaseModel):
    """Parsed response from /api/v1/query or /api/v1/query_range."""

    status: str
    series: list[PrometheusSeries] = Field(default_factory=list)
    error: str = ""

    @field_validator("status", mode="before")
    @classmethod
    def _normalize_status(cls, v: object) -> str:
        return str(v)

    @classmethod
    def from_instant_response(cls, data: dict[str, object]) -> PrometheusQueryResult:
        """Parse a Prometheus instant query API response dict."""
        status = str(data.get("status", ""))
        error = str(data.get("error", ""))
        results = data.get("data", {})
        if isinstance(results, dict):
            results = results.get("result", [])
        series: list[PrometheusSeries] = []
        if isinstance(results, list):
            series = [_parse_instant_series(item) for item in results if isinstance(item, dict)]
        return cls(status=status, series=series, error=error)

    @classmethod
    def from_range_response(cls, data: dict[str, object]) -> PrometheusQueryResult:
        """Parse a Prometheus range query API response dict."""
        status = str(data.get("status", ""))
        error = str(data.get("error", ""))
        results = data.get("data", {})
        if isinstance(results, dict):
            results = results.get("result", [])
        series: list[PrometheusSeries] = []
        if isinstance(results, list):
            series = [_parse_range_series(item) for item in results if isinstance(item, dict)]
        return cls(status=status, series=series, error=error)


class TrendDirection(StrEnum):
    """Direction of a metric series' fitted trend."""

    RISING = "rising"
    FALLING = "falling"
    FLAT = "flat"


class MetricAnomaly(BaseModel):
    """A single sample deviating materially from its series baseline."""

    index: int = Field(..., description="Position of the sample within the series")
    timestamp: float = Field(default=0.0, description="Unix timestamp of the sample")
    value: float = Field(default=0.0, description="Observed sample value")
    z_score: float = Field(default=0.0, description="Standard deviations from the mean")
    direction: str = Field(default="above", description="Whether the sample sits above or below")


class SeriesAnalysis(BaseModel):
    """Distribution, anomalies, and projection for one metric series."""

    sample_count: int = Field(default=0, description="Number of usable samples analyzed")
    minimum: float = Field(default=0.0, description="Smallest observed value")
    maximum: float = Field(default=0.0, description="Largest observed value")
    mean: float = Field(default=0.0, description="Arithmetic mean")
    median: float = Field(default=0.0, description="Median value")
    stdev: float = Field(default=0.0, description="Sample standard deviation")
    latest: float = Field(default=0.0, description="Most recent value")
    slope: float = Field(default=0.0, description="Least-squares slope per sample")
    trend: TrendDirection = Field(
        default=TrendDirection.FLAT, description="Classified trend direction"
    )
    anomalies: list[MetricAnomaly] = Field(
        default_factory=list, description="Samples exceeding the z-score threshold"
    )
    smoothed: list[float] = Field(
        default_factory=list, description="Exponentially weighted moving average"
    )
    forecast: list[float] = Field(
        default_factory=list, description="Projected values beyond the observed window"
    )

    @property
    def has_anomalies(self) -> bool:
        """Report whether any sample breached the anomaly threshold."""
        return bool(self.anomalies)
