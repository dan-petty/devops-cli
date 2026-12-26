"""The Prometheus HTTP API behind one client, and the checks that run before a request.

`PrometheusClient` sends the instant query, the range query, and the reads of rules and targets.
It dials only what its egress level allows: the HTTP entry point checks each address at the
connect (`devops_cli.http.entry`). It reads with the retry policy of a cluster service
(`devops_cli.http.retry`), so a Prometheus that starts again after a node drain gets more attempts,
and a request that still fails raises one `ServiceRequestError`. The commands and the health gate of
`devops infra apply` share it, so no second copy of the instant query exists. A command prints and
exits; this module raises.

`expression_problem` and `parse_duration` hold the checks that save a round trip: a PromQL
expression that is too long or malformed, and a relative duration such as `30m`.
"""

from __future__ import annotations

import re
import time
from datetime import datetime
from types import TracebackType
from typing import Any, Final, Self

import httpx2

from devops_cli.config.defaults import DEFAULT_HTTP_TIMEOUT_SECONDS
from devops_cli.exceptions.http import ClientLifecycleError
from devops_cli.exceptions.validation import ValidationError
from devops_cli.http.egress import EgressLevel
from devops_cli.http.entry import http_client
from devops_cli.http.retry import SERVICE_READ_RETRY, service_error
from devops_cli.lang import ERRORS
from devops_cli.prometheus.promql import validate_promql

MAX_PROMQL_LENGTH = 4096
MAX_DURATION_SECONDS = 31_536_000.0  # 365 days

_DURATION_UNITS: Final[dict[str, float]] = {
    "y": 31_536_000,
    "w": 604_800,
    "d": 86_400,
    "h": 3_600,
    "m": 60,
    "s": 1,
    "ms": 0.001,
}
_DURATION_RE: Final[re.Pattern[str]] = re.compile(
    r"(?:(?P<y>[0-9]+)y)?"
    r"(?:(?P<w>[0-9]+)w)?"
    r"(?:(?P<d>[0-9]+)d)?"
    r"(?:(?P<h>[0-9]+)h)?"
    r"(?:(?P<m>[0-9]+)m)?"
    r"(?:(?P<s>[0-9]+)s)?"
    r"(?:(?P<ms>[0-9]+)ms)?"
)
_UNIX_TIMESTAMP_RE: Final[re.Pattern[str]] = re.compile(r"^[0-9]+(?:\.[0-9]+)?$")
_RELATIVE_DURATION_RE: Final[re.Pattern[str]] = re.compile(r"^[0-9]+[smhd]$")


class PrometheusContentTypeError(ValueError):
    """Prometheus answered with a content type that is not JSON."""

    def __init__(self, content_type: str) -> None:
        super().__init__(
            ERRORS.prometheus.unexpected_content_type.format(content_type=content_type)
        )
        self.content_type = content_type


class DurationTooLongError(ValueError):
    """A relative duration is longer than 365 days."""


def expression_problem(expr: str) -> str | None:
    """Return why a PromQL expression must not be sent, or None when it may be.

    An over-long or structurally malformed expression fails here, with the offending character
    named, so the round trip is saved and the server's phrasing of the failure is not relayed.
    """
    if len(expr) > MAX_PROMQL_LENGTH:
        return ERRORS.prometheus.expr_too_long.format(max_len=MAX_PROMQL_LENGTH)
    validation = validate_promql(expr)
    if not validation:
        return ERRORS.prometheus.invalid_promql.format(errors=validation.summary)
    return None


def parse_duration(text: str) -> float:
    """Parse a Prometheus duration such as `30m`, `1h30m` or `500ms` to seconds.

    The units `y`, `w`, `d`, `h`, `m`, `s` and `ms` come in this order and each at most one
    time. A plain number is seconds. An unreadable text raises `ValidationError` that names it.
    A duration over 365 days raises `DurationTooLongError`.
    """
    seconds: float
    if text and (match := _DURATION_RE.fullmatch(text)):
        seconds = sum(
            int(number) * _DURATION_UNITS[unit]
            for unit, number in match.groupdict().items()
            if number is not None
        )
    elif _UNIX_TIMESTAMP_RE.fullmatch(text):
        seconds = float(text)
    else:
        raise ValidationError(ERRORS.prometheus.invalid_duration.format(value=text))
    if seconds > MAX_DURATION_SECONDS:
        raise DurationTooLongError("Duration exceeds maximum allowed value (365 days).")
    return seconds


def format_unix_timestamp(ts: float) -> str:
    """Format Unix epoch seconds cleanly without a redundant `.0` suffix."""
    return str(int(ts)) if ts.is_integer() else str(ts)


def parse_time_option(text: str, now: float | None = None) -> str:
    """Parse a CLI range time option (`--start` or `--end`) for the Prometheus API (#8457).

    Accepts a non-negative Unix timestamp in seconds (plain number, optional fraction), an
    offset-aware RFC 3339 timestamp, or a relative duration before `now` (`30m`, `1h`, `7d`).
    Raises `ValueError` for any other text.
    """
    value = text.strip()
    if not value:
        raise ValidationError(ERRORS.prometheus.invalid_time_option.format(value=text))
    if _UNIX_TIMESTAMP_RE.match(value):
        return value
    if _RELATIVE_DURATION_RE.match(value):
        base = time.time() if now is None else now
        return format_unix_timestamp(base - parse_duration(value))
    if "T" in value or "t" in value or " " in value:
        try:
            dt = datetime.fromisoformat(value)
        except ValueError:
            dt = None
        if dt is not None and dt.tzinfo is not None:
            return format_unix_timestamp(dt.timestamp())
    raise ValidationError(ERRORS.prometheus.invalid_time_option.format(value=text))


class PrometheusClient:
    """A client of one Prometheus server, open for the length of a `with` block."""

    def __init__(
        self,
        base_url: str,
        level: EgressLevel,
        *,
        timeout: float = DEFAULT_HTTP_TIMEOUT_SECONDS,
    ) -> None:
        self._base_url = base_url.rstrip("/")
        self._level = level
        self._timeout = timeout
        self._http: httpx2.Client | None = None

    def __enter__(self) -> Self:
        self._http = http_client(self._level, retries=SERVICE_READ_RETRY)
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        if self._http is not None:
            self._http.close()
            self._http = None

    def query(self, expr: str, *, at: str | None = None) -> dict[str, Any]:
        """Run an instant query and return the JSON answer."""
        params = {"query": expr}
        if at:
            params["time"] = at
        return self._get_json("/api/v1/query", params)

    def query_range(self, expr: str, *, start: str, end: str, step: str) -> dict[str, Any]:
        """Run a range query between two timestamps and return the JSON answer."""
        return self._get_json(
            "/api/v1/query_range", {"query": expr, "start": start, "end": end, "step": step}
        )

    def label_names(self, selector: str, *, start: str) -> list[str]:
        """Return the label names of the series `selector` holds since `start`.

        One read of the label names API answers for every series of the selector. A metric with
        no series in the window gives an empty list.
        """
        answer = self._get_json("/api/v1/labels", {"match[]": selector, "start": start})
        names = answer.get("data") or []
        return [name for name in names if isinstance(name, str)]

    def alerts(self) -> dict[str, Any]:
        """Return active Prometheus alerts. An empty answer is an empty document."""
        return self._get_json("/api/v1/alerts", allow_empty=True)

    def rules(self) -> dict[str, Any]:
        """Return the recording and alerting rules. An empty answer is an empty document."""
        return self._get_json("/api/v1/rules", allow_empty=True)

    def targets(self) -> dict[str, Any]:
        """Return the scrape targets."""
        return self._get_json("/api/v1/targets")

    def _get_json(
        self, path: str, params: dict[str, str] | None = None, *, allow_empty: bool = False
    ) -> dict[str, Any]:
        """GET `path`; raise `ServiceRequestError` for a failed request after its attempts, or
        `PrometheusContentTypeError` for an answer that is not JSON."""
        if self._http is None:
            raise ClientLifecycleError("PrometheusClient is used outside its `with` block")
        try:
            response = self._http.get(
                f"{self._base_url}{path}", params=params, timeout=self._timeout
            )
            response.raise_for_status()
        except httpx2.HTTPError as exc:
            raise service_error("Prometheus", exc, setting="prometheus.url") from exc
        if allow_empty and not response.content:
            return {}
        content_type = response.headers.get("content-type", "")
        if "application/json" not in content_type:
            raise PrometheusContentTypeError(content_type)
        data = response.json()
        return data if isinstance(data, dict) else {}
