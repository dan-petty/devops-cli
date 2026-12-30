"""GitHub CLI rate limiter and request pacing subsystem.

Institutes a mandatory pause on gh requests calculated strictly from:
    request delay = time in seconds until next quota reset for this subcommand / remaining requests

A reset that has passed ends its window. GitHub's reset is whole seconds and it may still report
the ended window for a moment, so a request at a passed reset waits until a second past it; a
reset GitHub reports further behind the local clock than the clocks may differ fails closed.

A rate limit that one request meets holds every request of the identity until the wait before
its retry ends, whichever thread sends it (#2474): GitHub asks a client to send nothing more
until then, and its documentation says that requests sent while rate-limited can get the
integration banned.

No initial quotas, no hardcoded default windows, default request rate, or bursting.
"""

from __future__ import annotations

import functools
import hashlib
import json
import logging
import os
import subprocess
import threading
import time
from collections.abc import Callable, Generator, Mapping, Sequence
from contextlib import AbstractContextManager, contextmanager, nullcontext
from contextvars import ContextVar
from dataclasses import dataclass
from datetime import datetime
from email.parser import HeaderParser
from pathlib import Path
from typing import Any, Final, Protocol, assert_never

from filelock import FileLock
from tenacity import RetryCallState, Retrying, stop_after_attempt, wait_random_exponential

from devops_cli.config.constants import (
    CONST_GH_API_DEFAULT_METHOD,
    CONST_GH_API_GRAPHQL_ENDPOINT,
    CONST_GH_API_PARAMS_METHOD,
    CONST_GH_API_SUBCOMMAND,
    CONST_GH_CLI,
    CONST_GH_GRAPHQL_GROUPS,
    CONST_GH_GRAPHQL_PORCELAIN_COMMANDS,
    CONST_GH_QUOTA_CACHE_FILENAME,
    CONST_GH_RATE_LIMIT_CLOCK_SKEW_BOUND_SECONDS,
    CONST_GH_RATE_LIMIT_RESET_MARGIN_SECONDS,
    CONST_GH_REST_AUTOFIX_SEGMENT,
    CONST_GH_REST_CODE_SCANNING_SEGMENT,
    CONST_GH_REST_REPOS_PREFIX,
    CONST_GH_REST_SBOM_SEGMENTS,
    CONST_GH_REST_SEARCH_CODE_PREFIX,
    CONST_GH_REST_SEARCH_PREFIX,
    CONST_GITHUB_HOST,
    CONST_GITHUB_IDENTITY_DIGEST_CHARS,
    CONST_GITHUB_IDENTITY_LIMITERS_KEPT,
)
from devops_cli.config.defaults import (
    DEFAULT_GH_MAX_RATE_LIMIT_WAIT,
    DEFAULT_GH_MUTATION_MIN_INTERVAL_SECONDS,
    DEFAULT_GH_QUOTA_MAX_AGE_SECONDS,
    DEFAULT_GH_QUOTA_REFRESH_TIMEOUT_SECONDS,
    DEFAULT_GH_SECONDARY_MAX_CAP,
    DEFAULT_GH_SECONDARY_RATE_WAIT,
    DEFAULT_GH_SERVER_ERROR_RETRY_FLOOR_SECONDS,
)
from devops_cli.core import clock
from devops_cli.core.process import github_identity, is_local_gh_command, run_subprocess
from devops_cli.exceptions.git import (
    GitHubOperationError,
    GitHubRateLimitError,
    GitHubUnreadError,
)
from devops_cli.exceptions.validation import ValidationError
from devops_cli.github.error_classifier import (
    classify_gh_failure,
    gh_failure_details,
    gh_http_status,
    is_gh_truncated_reply,
    is_gh_unread,
    names_rate_limit,
    parse_retry_after,
)
from devops_cli.github.read_back import ReadBack, ReadBackVerdict, read_back, verdict
from devops_cli.github.request_classifier import (
    describe_gh_api_request,
    gh_command_words,
    is_safe_to_resend,
    is_write_gh_command,
    parse_gh_api_args,
)
from devops_cli.github.request_scope import request_labels
from devops_cli.telemetry.instruments import (
    GITHUB_GRAPHQL_POINTS_TOTAL,
    GITHUB_LEDGER_LOCK_WAIT_SECONDS,
    GITHUB_PACE_WAIT_SECONDS,
    GITHUB_RATE_LIMIT_LIMIT,
    GITHUB_RATE_LIMIT_REMAINING,
    GITHUB_RATE_LIMIT_RESET,
    GITHUB_RATE_LIMIT_USED,
    GITHUB_REQUESTS_TOTAL,
    GITHUB_THROTTLE_WAIT,
    emit,
)

logger = logging.getLogger(__name__)


def _validate_attr_value(name: str, value: Any) -> None:
    """Validate numeric boundaries on quota attributes."""
    if value is None:
        return
    if name in ("remaining", "limit", "used") and value < 0:
        label = "rate limit" if name == "limit" else f"{name} requests"
        raise ValidationError(f"{label} must be non-negative, got {value}")
    if name in ("reset_epoch", "last_request_epoch") and value < 0.0:
        raise ValidationError(f"{name} must be non-negative, got {value}")


@dataclass
class QuotaState:
    """Tracked rate limit metrics for a GitHub API resource / subcommand."""

    remaining: int | None = None
    limit: int | None = None
    reset_epoch: float | None = None
    last_updated: float | None = None
    used: int | None = None
    last_request_epoch: float | None = None

    def __setattr__(self, name: str, value: Any) -> None:
        _validate_attr_value(name, value)
        super().__setattr__(name, value)

    def __post_init__(self) -> None:
        self.validate()

    def validate(self) -> None:
        """Validate that all quota metrics are strictly non-negative when present."""
        int_fields = (
            ("remaining requests", self.remaining),
            ("rate limit", self.limit),
            ("used requests", self.used),
        )
        for name, val in int_fields:
            if val is not None and val < 0:
                raise ValidationError(f"{name} must be non-negative, got {val}")

        float_fields = (
            ("reset_epoch", self.reset_epoch),
            ("last_request_epoch", self.last_request_epoch),
            ("last_updated", self.last_updated),
        )
        for name, f_val in float_fields:
            if f_val is not None and f_val < 0.0:
                raise ValidationError(f"{name} must be non-negative, got {f_val}")

    def is_valid(self, now: float | None = None, max_age: float | None = None) -> bool:
        """Return True if cached quota is active and has not expired past reset epoch or max age.

        Cached values that are not updated on every request or past reset epoch
        should never be used or relied on, except that `calculate_delay` sizes the wait past a
        reset from a window GitHub has just reported.
        """
        current_time = now if now is not None else time.time()
        if max_age is not None and self.last_updated is not None:
            if (current_time - self.last_updated) > max_age:
                return False
        return (
            self.remaining is not None
            and self.reset_epoch is not None
            and self.reset_epoch > current_time
        )

    def record_utilization(self, cost: int = 1) -> None:
        """Update quota utilization: decrement remaining and increment used."""
        if cost < 0:
            raise ValidationError(f"utilization cost must be non-negative, got {cost}")
        if self.remaining is not None:
            self.remaining = max(0, self.remaining - cost)
        if self.used is not None:
            self.used += cost
        now = time.time()
        self.last_updated = now
        self.last_request_epoch = now
        self.validate()

    def to_dict(self) -> dict[str, Any]:
        return {
            "limit": self.limit,
            "remaining": self.remaining,
            "used": self.used,
            "reset_epoch": self.reset_epoch,
            "last_updated": self.last_updated,
            "last_request_epoch": self.last_request_epoch,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> QuotaState:
        """Construct from dictionary preserving None for unknown metrics without defaulting to 0."""
        if not isinstance(data, dict):
            raise GitHubRateLimitError(f"Expected dict for QuotaState, got {type(data).__name__}")
        try:
            limit_val = data.get("limit")
            limit = int(limit_val) if limit_val is not None else None
            rem_val = data.get("remaining")
            remaining = int(rem_val) if rem_val is not None else None
            used_val = data.get("used")
            used = int(used_val) if used_val is not None else None
            reset_val = data.get("reset_epoch")
            reset_epoch = float(reset_val) if reset_val is not None else None
            updated_val = data.get("last_updated")
            last_updated = float(updated_val) if updated_val is not None else None
            last_req_val = data.get("last_request_epoch")
            last_req = float(last_req_val) if last_req_val is not None else None
            return cls(
                limit=limit,
                remaining=remaining,
                used=used,
                reset_epoch=reset_epoch,
                last_updated=last_updated,
                last_request_epoch=last_req,
            )
        except (TypeError, ValueError) as err:
            raise ValidationError(f"Malformed quota state dictionary: {err}") from err


def load_disk_quota(path: Path) -> dict[str, QuotaState]:
    """Load persistent rate limit quota state from disk, discarding expired or stale entries."""
    if not path.is_file():
        return {}
    try:
        content = path.read_text(encoding="utf-8")
        raw = json.loads(content)
    except (OSError, json.JSONDecodeError) as err:
        logger.warning("Failed to read GitHub rate limit quota from %s: %s", path, err)
        return {}

    now = time.time()
    if not isinstance(raw, dict):
        logger.warning("Malformed quota cache at %s: expected JSON object", path)
        return {}

    valid_quotas: dict[str, QuotaState] = {}
    for k, v in raw.items():
        if k == "_global" or not isinstance(v, dict):
            continue
        try:
            state = QuotaState.from_dict(v)
            if state.is_valid(now):
                valid_quotas[k] = state
        except (TypeError, ValueError) as err:
            logger.warning("Discarding malformed quota entry for '%s' in %s: %s", k, path, err)
            continue
    return valid_quotas


def _load_disk_global_meta(path: Path) -> tuple[int, float, int, float, float]:
    """Load global request count, last request timestamp, throttles, wait seconds, and held_until from disk."""
    if not path.is_file():
        return 0, 0.0, 0, 0.0, 0.0
    try:
        content = path.read_text(encoding="utf-8")
        raw = json.loads(content)
        if isinstance(raw, dict):
            g = raw.get("_global", {})
            if isinstance(g, dict):
                total = int(g.get("total_requests", 0))
                last_epoch = float(g.get("last_request_epoch", 0.0))
                throttles = int(g.get("total_throttles", 0))
                wait_sec = float(g.get("total_wait_seconds", 0.0))
                held_until = float(g.get("held_until", 0.0))
                return (
                    max(0, total),
                    max(0.0, last_epoch),
                    max(0, throttles),
                    max(0.0, wait_sec),
                    max(0.0, held_until),
                )
    except (OSError, json.JSONDecodeError, ValueError, TypeError) as err:
        logger.warning("Failed to load global rate limit metadata from %s: %s", path, err)
    return 0, 0.0, 0, 0.0, 0.0


def save_disk_quota(
    quotas: dict[str, QuotaState],
    path: Path,
    total_requests: int = 0,
    last_request_epoch: float = 0.0,
    total_throttles: int = 0,
    total_wait_seconds: float = 0.0,
    held_until: float = 0.0,
) -> None:
    """Persist rate limit quota state and global request metrics to disk atomically."""
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        payload: dict[str, Any] = {
            "_global": {
                "total_requests": max(0, total_requests),
                "last_request_epoch": max(0.0, last_request_epoch),
                "total_throttles": max(0, total_throttles),
                "total_wait_seconds": max(0.0, total_wait_seconds),
                "held_until": max(0.0, held_until),
            }
        }
        for k, v in quotas.items():
            if k != "_global":
                payload[k] = v.to_dict()
        tmp = path.with_suffix(f".tmp.{os.getpid()}")
        tmp.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        tmp.replace(path)
    except OSError as err:
        raise GitHubOperationError(
            f"Failed to persist GitHub rate limit quota to disk at {path}: {err}",
            operation="save_disk_quota",
            details={"path": str(path)},
        ) from err


def _merge_same_epoch_quota(disk_state: QuotaState, mem_state: QuotaState) -> QuotaState:
    """Merge quota states that share the same reset epoch."""
    if disk_state.remaining is None:
        rem = mem_state.remaining
    elif mem_state.remaining is None:
        rem = disk_state.remaining
    else:
        rem = min(disk_state.remaining, mem_state.remaining)

    used_vals = [v for v in (disk_state.used, mem_state.used) if v is not None]
    used = max(used_vals) if used_vals else None
    limit = disk_state.limit or mem_state.limit
    updated_vals = [v for v in (disk_state.last_updated, mem_state.last_updated) if v is not None]
    last_updated = max(updated_vals) if updated_vals else None
    req_vals = [
        v for v in (disk_state.last_request_epoch, mem_state.last_request_epoch) if v is not None
    ]
    last_request = max(req_vals) if req_vals else None
    return QuotaState(
        limit=limit,
        remaining=rem,
        used=used,
        reset_epoch=disk_state.reset_epoch,
        last_updated=last_updated,
        last_request_epoch=last_request,
    )


def merge_single_quota(disk_state: QuotaState, mem_state: QuotaState) -> QuotaState:
    """Merge disk quota state with in-memory quota state preserving freshest consumption."""
    if disk_state.reset_epoch is None:
        return mem_state
    if mem_state.reset_epoch is None:
        return disk_state
    if disk_state.reset_epoch == mem_state.reset_epoch:
        return _merge_same_epoch_quota(disk_state, mem_state)
    return disk_state if disk_state.reset_epoch > mem_state.reset_epoch else mem_state


def calculate_request_delay(
    time_until_reset: float,
    remaining: int,
    limit: int | None = None,
) -> float:
    """Calculate request delay = time until reset / remaining requests.

    Raises ValueError if time_until_reset, remaining, or limit is negative.
    When quota is exhausted (remaining == 0), delay is the full time until reset,
    forcing the rate to zero until requests become available under the reset.
    """
    if time_until_reset < 0.0:
        raise ValidationError(f"time_until_reset must be non-negative, got {time_until_reset}")
    if remaining < 0:
        raise ValidationError(f"remaining requests must be non-negative, got {remaining}")
    if limit is not None and limit < 0:
        raise ValidationError(f"rate limit must be non-negative, got {limit}")

    if remaining == 0:
        return time_until_reset
    if time_until_reset == 0.0:
        return 0.0
    return time_until_reset / remaining


def _detect_porcelain_resource(clean_args: Sequence[str]) -> str:
    """The rate-limit resource a gh porcelain command spends."""
    words = gh_command_words(clean_args)
    if words is None:
        return "core"
    group, verb = words
    if group is None:
        return "core"
    group_lower = group.lower()
    if group_lower in CONST_GH_GRAPHQL_GROUPS:
        return "graphql"
    if verb is not None:
        verb_lower = verb.lower()
        if (group_lower, verb_lower) in CONST_GH_GRAPHQL_PORCELAIN_COMMANDS:
            return "graphql"
    if group_lower == "search":
        if verb is not None and verb.lower() == "code":
            return "code_search"
        return "search"
    return "core"


def _detect_api_resource(api_args: Sequence[str]) -> str:
    """The rate-limit resource a `gh api` command spends, decided from its endpoint."""
    args = parse_gh_api_args(api_args)
    if args is None or args.endpoint is None:
        return "core"
    clean_endpoint = args.endpoint.strip().lstrip("/").split("?", 1)[0].lower()
    if clean_endpoint == CONST_GH_API_GRAPHQL_ENDPOINT:
        return "graphql"
    if clean_endpoint == CONST_GH_REST_SEARCH_CODE_PREFIX or clean_endpoint.startswith(
        f"{CONST_GH_REST_SEARCH_CODE_PREFIX}/"
    ):
        return "code_search"
    if clean_endpoint == CONST_GH_REST_SEARCH_PREFIX or clean_endpoint.startswith(
        f"{CONST_GH_REST_SEARCH_PREFIX}/"
    ):
        return "search"
    parts = clean_endpoint.split("/")
    if len(parts) >= 5 and parts[0] == CONST_GH_REST_REPOS_PREFIX:
        if (parts[3], parts[4]) == CONST_GH_REST_SBOM_SEGMENTS:
            return "dependency_sbom"
        if (
            len(parts) >= 6
            and parts[3] in (CONST_GH_REST_CODE_SCANNING_SEGMENT, "code_scanning")
            and CONST_GH_REST_AUTOFIX_SEGMENT in parts[4:]
        ):
            return "code_scanning_autofix"
    return "core"


def detect_resource(args: Sequence[str]) -> str:
    """Determine the GitHub API rate limit resource / subcommand category."""
    if not args:
        return "core"
    clean_args = _normalize_gh_args(list(args))
    if not clean_args:
        return "core"
    if clean_args[0].lower() == CONST_GH_API_SUBCOMMAND:
        return _detect_api_resource(clean_args[1:])
    return _detect_porcelain_resource(clean_args)


def gh_request_resource(args: Sequence[str]) -> str:
    """The rate-limit resource a `gh` command spends (`core`, `graphql`, `search`, ...), as
    `run_gh` paces it."""
    return detect_resource(_normalize_gh_args(list(args)))


def gh_request_is_paced(args: list[str]) -> bool:
    """Whether `run_gh` paces a `gh` command: all but `gh api rate_limit`, which spends no quota,
    and gh's local commands, which send no request."""
    return not _is_rate_limit_exempt(_normalize_gh_args(args))


def parse_reset_epoch(reset_at: str | None) -> float | None:
    """Parse ISO resetAt string into epoch timestamp."""
    if not reset_at:
        return None
    try:
        clean = reset_at.replace("Z", "+00:00")
        dt = datetime.fromisoformat(clean)
        return dt.timestamp()
    except (ValueError, TypeError) as err:
        raise ValidationError(f"Failed to parse resetAt timestamp '{reset_at}': {err}") from err


GRAPHQL_RATE_LIMIT_SELECTION: Final[str] = "rateLimit { cost limit remaining used resetAt }"


def _extract_graphql_ratelimit_json(
    output: str | Mapping[str, Any], limiter: GitHubRateLimiter
) -> None:
    """Charge the points a GraphQL response's `rateLimit` reports it cost, and track the points
    left; a response without one is charged only `acquire`'s estimate (#9216)."""
    payload: Any
    if isinstance(output, Mapping):
        payload = output
    else:
        try:
            payload = json.loads(output)
        except json.JSONDecodeError, TypeError:
            return
    if not isinstance(payload, Mapping):
        return
    data = payload.get("data", {})
    if not isinstance(data, Mapping):
        return
    rl = data.get("rateLimit")
    if isinstance(rl, Mapping):
        cost = rl.get("cost")
        if isinstance(cost, int):
            limiter.charge_points("graphql", cost)
        rem = rl.get("remaining")
        lim = rl.get("limit")
        used = rl.get("used")
        reset_at = rl.get("resetAt")
        if rem is not None:
            epoch = parse_reset_epoch(str(reset_at)) if reset_at else None
            limiter.update_quota(
                "graphql",
                remaining=int(rem),
                reset_epoch=epoch,
                limit=int(lim) if lim is not None else None,
                used=int(used) if used is not None else None,
            )


def _parse_int_safe(value: str, default: int | None = None) -> int | None:
    """Parse string integer safely without exceptions."""
    try:
        return int(value.strip())
    except ValueError, TypeError:
        return default


def _parse_float_safe(value: str, default: float | None = None) -> float | None:
    """Parse string float safely without exceptions."""
    try:
        return float(value.strip())
    except ValueError, TypeError:
        return default


def _parse_str_nonempty(value: str) -> str | None:
    """Return stripped non-empty header value or None."""
    stripped = value.strip()
    return stripped or None


_HEADER_PARSERS: dict[str, tuple[str, Callable[[str], Any]]] = {
    "x-ratelimit-remaining": ("remaining", _parse_int_safe),
    "x-ratelimit-limit": ("limit", _parse_int_safe),
    "x-ratelimit-used": ("used", _parse_int_safe),
    "x-ratelimit-reset": ("reset_epoch", _parse_float_safe),
    "x-ratelimit-resource": ("resource", _parse_str_nonempty),
    "retry-after": ("retry_after", parse_retry_after),
}


def parse_rate_limit_headers(headers: Mapping[str, str]) -> dict[str, Any]:
    """Parse rate-limit values from HTTP response header mappings case-insensitively."""
    metrics: dict[str, Any] = {}
    for hdr, val in headers.items():
        spec = _HEADER_PARSERS.get(hdr.strip().lower())
        if spec is None:
            continue
        field, parser_fn = spec
        metrics[field] = parser_fn(val)
    return metrics


def parse_gh_include_output(output: str) -> tuple[int | None, dict[str, str], str]:
    """Parse HTTP status, lower-cased headers, and body from `gh api --include` stdout."""
    if not output:
        return None, {}, ""
    normalized = output.replace("\r\n", "\n")
    head, _, body = normalized.partition("\n\n")
    status_line, _, header_text = head.partition("\n")
    tokens = status_line.split()
    if len(tokens) < 2 or not tokens[0].upper().startswith("HTTP/") or not tokens[1].isdigit():
        return None, {}, output
    fields = HeaderParser().parsestr(header_text)
    headers = {name.lower(): val for name, val in fields.items()}
    return int(tokens[1]), headers, body


def _apply_rate_limit_headers(
    headers: Mapping[str, str], resource: str, limiter: GitHubRateLimiter
) -> float | None:
    """Update quota metrics from HTTP headers and return parsed `Retry-After` if present."""
    metrics = parse_rate_limit_headers(headers)
    remaining = metrics.get("remaining")
    reset_epoch = metrics.get("reset_epoch")
    limit = metrics.get("limit")
    used = metrics.get("used")
    if any(val is not None for val in (remaining, reset_epoch, limit, used)):
        limiter.update_quota(
            metrics.get("resource") or resource,
            remaining=remaining,
            reset_epoch=reset_epoch,
            limit=limit,
            used=used,
        )
    retry_after = metrics.get("retry_after")
    return float(retry_after) if retry_after is not None else None


# The epoch at which each wait of a limiter must be over in this context, or None for no limit.
_WAITS_END_BY: ContextVar[float | None] = ContextVar("github_waits_end_by", default=None)


@contextmanager
def github_waits_end_by(epoch: float) -> Generator[None]:
    """Refuse with a `GitHubRateLimitError` each wait for GitHub that would end after `epoch`, for
    each identity: the pause before a request and the wait before a retry. A step with a time limit
    of its own uses it, because a quota can take an hour to reset (#11742). Inside another such
    context, the earlier end holds."""
    outer = _WAITS_END_BY.get()
    token = _WAITS_END_BY.set(epoch if outer is None else min(epoch, outer))
    try:
        yield
    finally:
        _WAITS_END_BY.reset(token)


def github_waits_have_an_end() -> bool:
    """Whether a caller set an end with `github_waits_end_by`. It then handles a rate limit itself,
    so a function that takes a failed read for no answer raises this failure."""
    return _WAITS_END_BY.get() is not None


def _handle_retry_after_wait(
    retry_after: float,
    max_rate_limit_wait: float | None,
    subcommand: str,
) -> float:
    """Validate and return server Retry-After delay unchanged without clamping."""
    if max_rate_limit_wait is not None and retry_after > max_rate_limit_wait:
        raise GitHubRateLimitError(
            f"Required Retry-After wait of {retry_after:.1f}s exceeds max_rate_limit_wait of {max_rate_limit_wait:.1f}s",
            subcommand=subcommand,
            details={"wait": retry_after, "max_rate_limit_wait": max_rate_limit_wait},
        )
    return retry_after


def _utc_text(epoch: float) -> str:
    """`epoch` as a UTC timestamp to the second."""
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(epoch))


_REFRESH_OPERATION = "refresh_quota"


def _refresh_failure(proc: subprocess.CompletedProcess[str]) -> GitHubOperationError:
    """The error of a failed `gh api rate_limit`: the class the gh classifier names, such as
    `GitHubUnauthenticatedError` when GitHub refused gh's login or gh had none, or
    `GitHubRateLimitError`, which stops a caller such as intake as a refused write would; else
    `GitHubUnreadError`, as no quota could be read.

    gh writes the failure to stderr and GitHub's error body to stdout, so stderr alone is read.
    """
    stderr = proc.stderr or ""
    details = gh_failure_details(stderr, exit_code=proc.returncode)
    said = details["output"] or f"Process exited with code {proc.returncode}"
    return classify_gh_failure(
        stderr, exit_code=proc.returncode, operation=_REFRESH_OPERATION
    ) or GitHubUnreadError(
        f"Failed to refresh rate limits from GitHub API: {said}",
        operation=_REFRESH_OPERATION,
        details=details,
        is_outage=is_gh_unread(stderr),
    )


def _unreported_resource_error(
    subcommand: str, reported_resets: dict[str, float]
) -> GitHubRateLimitError:
    """GitHub's rate_limit answer gave `subcommand` no `remaining` and `reset`."""
    reported = ", ".join(sorted(reported_resets)) or "none"
    return GitHubRateLimitError(
        f"GitHub's rate_limit answer has no '{subcommand}' quota with remaining and reset; "
        f"it reports: {reported}",
        subcommand=subcommand,
        details={"reported_resources": reported},
    )


def _check_clocks_agree(subcommand: str, reported_reset: float, now: float) -> None:
    """Raise when the clock is further past the reset GitHub just reported than the clocks may
    differ, `CONST_GH_RATE_LIMIT_CLOCK_SKEW_BOUND_SECONDS`."""
    gap = now - reported_reset
    if gap <= CONST_GH_RATE_LIMIT_CLOCK_SKEW_BOUND_SECONDS:
        return
    reset_text, clock_text = _utc_text(reported_reset), _utc_text(now)
    raise GitHubRateLimitError(
        f"The local clock and GitHub's disagree: GitHub's '{subcommand}' quota window reset at "
        f"{reset_text} and the local clock reads {clock_text}, {gap:.2f}s past it, more than the "
        f"{CONST_GH_RATE_LIMIT_CLOCK_SKEW_BOUND_SECONDS:g}s they may differ. "
        "Correct the local clock.",
        subcommand=subcommand,
        details={
            "reported_reset": reset_text,
            "local_clock": clock_text,
            "gap_seconds": f"{gap:.2f}",
        },
    )


def _is_primary_exhausted(state: QuotaState | None) -> bool:
    """Check if quota state indicates primary rate limit exhaustion (remaining == 0)."""
    return (
        state is not None
        and state.remaining == 0
        and state.reset_epoch is not None
        and state.reset_epoch > 0.0
    )


def _calculate_primary_delay(
    state: QuotaState | None,
    max_rate_limit_wait: float | None,
    subcommand: str,
) -> float | None:
    """Calculate wait until reset epoch for primary rate limits (remaining == 0)."""
    if not _is_primary_exhausted(state) or state is None or state.reset_epoch is None:
        return None
    now = time.time()
    if state.reset_epoch <= now:
        return None
    wait = float(state.reset_epoch - now)
    if max_rate_limit_wait is not None and wait > max_rate_limit_wait:
        reset_iso = _utc_text(state.reset_epoch)
        raise GitHubRateLimitError(
            f"Required primary rate limit wait of {wait:.1f}s (reset at {reset_iso}) exceeds max_rate_limit_wait of {max_rate_limit_wait:.1f}s",
            subcommand=subcommand,
            details={
                "wait": wait,
                "reset_epoch": state.reset_epoch,
                "max_rate_limit_wait": max_rate_limit_wait,
            },
        )
    return wait


def _calculate_secondary_delay(
    attempt: int,
    floor: float,
    max_cap: float,
    max_rate_limit_wait: float | None,
    subcommand: str,
) -> float:
    """Calculate secondary rate limit delay using floor and tenacity wait_random_exponential."""
    retry_state = RetryCallState(retry_object=Retrying(), fn=None, args=(), kwargs={})
    retry_state.attempt_number = max(1, attempt)
    wait_strategy = wait_random_exponential(multiplier=1.0, max=max_cap)
    tenacity_wait = float(wait_strategy(retry_state))
    delay = min(floor + tenacity_wait, max_cap)
    if max_rate_limit_wait is not None and delay > max_rate_limit_wait:
        raise GitHubRateLimitError(
            f"Required secondary rate limit backoff of {delay:.1f}s exceeds max_rate_limit_wait of {max_rate_limit_wait:.1f}s",
            subcommand=subcommand,
            details={"wait": delay, "max_rate_limit_wait": max_rate_limit_wait},
        )
    return delay


class RequestGate(Protocol):
    """Gate called before every paced GitHub request; `content` is True for mutations (#4563), and
    `resource` is the rate-limit resource that GitHub counts the request in (#11446)."""

    def __call__(self, *, content: bool = False, resource: str = "core") -> None: ...


_request_gate: RequestGate | None = None
"""What every request waits on before it is paced, or None (#2547, #4563)."""

_pre_admitted = threading.local()
"""Per-thread counts of reads and mutations already admitted before taking a lock (#4564)."""

_quota_ledger_disabled: bool = False
"""When True, cluster Jobs keep GitHub quota state in memory and write no ledger file (#4563)."""


def disable_quota_ledger(*, disabled: bool = True) -> None:
    """Disable or re-enable disk persistence of the GitHub quota ledger for this process (#4563)."""
    global _quota_ledger_disabled
    _quota_ledger_disabled = disabled


def set_request_gate(gate: RequestGate | None) -> None:
    """Make every request that `GitHubRateLimiter.acquire` paces, from any thread, call `gate`
    first, or none when `gate` is None. The gate can wait, and it can raise to refuse the
    request: the shared request windows in `valkey-roadmap` are one (#2547, #4563). A 304 keeps
    its place in the window."""
    global _request_gate
    _request_gate = gate


def _consume_pre_admitted(*, content: bool) -> bool:
    """Consume one pre-admitted request slot for this thread if available (#4564)."""
    attr = "mutations" if content else "reads"
    remaining = int(getattr(_pre_admitted, attr, 0))
    if remaining <= 0:
        return False
    setattr(_pre_admitted, attr, remaining - 1)
    return True


@contextmanager
def pre_admitted_requests(*, reads: int = 0, mutations: int = 0) -> Generator[None]:
    """Admit `reads` and `mutations` of the REST API against `_request_gate` before entering a
    locked section.

    Calls `_request_gate` before yielding so a full request window waits without holding any
    distributed lock, and credits the current thread so `GitHubRateLimiter.acquire` does not
    double-count the admitted requests (#4564).
    """
    gate = _request_gate
    if gate is None:
        yield
        return
    for _ in range(reads):
        gate(content=False)
    for _ in range(mutations):
        gate(content=True)
    prev_reads = int(getattr(_pre_admitted, "reads", 0))
    prev_mutations = int(getattr(_pre_admitted, "mutations", 0))
    _pre_admitted.reads = prev_reads + reads
    _pre_admitted.mutations = prev_mutations + mutations
    try:
        yield
    finally:
        _pre_admitted.reads = prev_reads
        _pre_admitted.mutations = prev_mutations


class GitHubRateLimiter:
    """GitHub rate limiter that institutes a mandatory pause on gh requests.

    Formula:
        request delay = time in seconds until next quota reset for this subcommand / remaining requests

    At a reset that has passed, the delay runs until `CONST_GH_RATE_LIMIT_RESET_MARGIN_SECONDS`
    past it.

    No initial quotas, no hardcoded default windows, default request rate, or bursting.

    A persisted ledger lock is backed by `filelock.FileLock` (`is_singleton=True`), which cannot
    be inherited across `os.fork()`; construct a new `GitHubRateLimiter` after any fork.
    """

    def __init__(
        self,
        persist_path: Path | None = None,
        min_interval: float = 0.0,
        fallback_delay: float = 1.0,
        mutation_min_interval: float = DEFAULT_GH_MUTATION_MIN_INTERVAL_SECONDS,
        quota_max_age: float = DEFAULT_GH_QUOTA_MAX_AGE_SECONDS,
        secondary_rate_wait: float = DEFAULT_GH_SECONDARY_RATE_WAIT,
        secondary_max_cap: float = DEFAULT_GH_SECONDARY_MAX_CAP,
        max_rate_limit_wait: float | None = DEFAULT_GH_MAX_RATE_LIMIT_WAIT,
    ) -> None:
        if mutation_min_interval < 0.0:
            raise ValidationError(
                f"mutation_min_interval must be non-negative, got {mutation_min_interval}"
            )
        if quota_max_age < 0.0:
            raise ValidationError(f"quota_max_age must be non-negative, got {quota_max_age}")
        if secondary_rate_wait < 0.0:
            raise ValidationError(
                f"secondary_rate_wait must be non-negative, got {secondary_rate_wait}"
            )
        if secondary_max_cap < 0.0:
            raise ValidationError(
                f"secondary_max_cap must be non-negative, got {secondary_max_cap}"
            )
        if max_rate_limit_wait is not None and max_rate_limit_wait < 0.0:
            raise ValidationError(
                f"max_rate_limit_wait must be non-negative, got {max_rate_limit_wait}"
            )
        self.persist_path = persist_path
        self.min_interval = min_interval
        self.fallback_delay = fallback_delay
        self.mutation_min_interval = mutation_min_interval
        self.quota_max_age = quota_max_age
        self.secondary_rate_wait = secondary_rate_wait
        self.secondary_max_cap = secondary_max_cap
        self.max_rate_limit_wait = max_rate_limit_wait
        self._lock = threading.RLock()
        self._next_allowed_time: dict[str, float] = {}
        self._last_mutation_epoch: float = 0.0
        self._total_requests: int = 0
        # GraphQL points the responses reported, by resource (#1125).
        self._points_charged: dict[str, int] = {}
        # The requests this process paced, by resource: every gh command and every request
        # the GitHub session sends waits its turn here, each attempt once (#983).
        self._requests_paced: dict[str, int] = {}
        self._last_request_epoch: float = 0.0
        self._total_throttles: int = 0
        self._total_wait_seconds: float = 0.0
        # The time before which no request of the identity goes, after a rate limit (#2474).
        self._held_until: float = 0.0
        self._quotas: dict[str, QuotaState] = {}
        self._ledger_lock_path: Path | None = (
            persist_path.with_suffix(".lock") if persist_path is not None else None
        )
        self._ledger_lock: FileLock | AbstractContextManager[None] = (
            FileLock(self._ledger_lock_path, is_singleton=True)
            if self._ledger_lock_path is not None
            else nullcontext()
        )
        if persist_path:
            self._sync_from_disk_locked()

    @contextmanager
    def _hold_ledger_lock(self, operation: str) -> Generator[None]:
        """Acquire the persisted ledger lock, failing closed with `GitHubOperationError`."""
        if _quota_ledger_disabled or self._ledger_lock_path is None:
            yield
            return
        start = time.perf_counter()
        try:
            self._ledger_lock.__enter__()
        except OSError as err:
            lock_path = str(self._ledger_lock_path or "")
            raise GitHubOperationError(
                f"Failed to acquire GitHub quota ledger lock at {lock_path}: {err}",
                operation=operation,
                details={"path": lock_path},
            ) from err
        emit(
            GITHUB_LEDGER_LOCK_WAIT_SECONDS,
            max(0.0, time.perf_counter() - start),
            {"operation": operation, "row": request_labels()["row"]},
        )
        try:
            yield
        finally:
            try:
                self._ledger_lock.__exit__(None, None, None)
            except OSError as err:
                logger.warning("Failed to release GitHub quota ledger lock: %s", err)

    def _sync_from_disk_locked(self) -> None:
        """Synchronize in-memory quotas and global request counts with disk."""
        if not self.persist_path or _quota_ledger_disabled:
            return
        disk_quotas = load_disk_quota(self.persist_path)
        disk_reqs, disk_last_req, disk_throttles, disk_wait_sec, disk_held_until = (
            _load_disk_global_meta(self.persist_path)
        )
        self._total_requests = max(self._total_requests, disk_reqs)
        self._last_request_epoch = max(self._last_request_epoch, disk_last_req)
        self._total_throttles = max(self._total_throttles, disk_throttles)
        self._total_wait_seconds = max(self._total_wait_seconds, disk_wait_sec)
        self._held_until = max(self._held_until, disk_held_until)
        for subcmd, d_state in disk_quotas.items():
            if subcmd in self._quotas:
                self._quotas[subcmd] = merge_single_quota(d_state, self._quotas[subcmd])
            else:
                self._quotas[subcmd] = d_state

    def _persist_to_disk_locked(self) -> None:
        """Persist state to disk under lock."""
        if self.persist_path and not _quota_ledger_disabled:
            save_disk_quota(
                self._quotas,
                self.persist_path,
                total_requests=self._total_requests,
                last_request_epoch=self._last_request_epoch,
                total_throttles=self._total_throttles,
                total_wait_seconds=self._total_wait_seconds,
                held_until=self._held_until,
            )

    def _set_held_until_locked(self, wait_seconds: float) -> None:
        """Advance and persist `_held_until` under `_lock` (and `_ledger_lock` if persisted)."""
        self._held_until = max(self._held_until, time.time() + max(0.0, wait_seconds))
        self._persist_to_disk_locked()

    def record_throttle(self, wait_seconds: float, *, resource: str) -> None:
        """Record a throttle of a request on `resource` and the wait before its retry, in the
        ledger and as an observation of `devops_cli_github_throttle_wait_seconds`."""
        wait = max(0.0, wait_seconds)
        with self._lock, self._hold_ledger_lock("record_throttle"):
            self._sync_from_disk_locked()
            self._total_throttles += 1
            self._total_wait_seconds += wait
            self._persist_to_disk_locked()
        emit(GITHUB_THROTTLE_WAIT, wait, {"resource": resource})

    def hold_requests(self, wait_seconds: float) -> None:
        """Hold every request this limiter paces, on any resource and from any thread, until
        `wait_seconds` from now: the wait before the retry of a request GitHub rate-limited."""
        with self._lock, self._hold_ledger_lock("hold_requests"):
            self._sync_from_disk_locked()
            self._set_held_until_locked(wait_seconds)

    def hold_for_rate_limit(
        self, retry_after: float | None = None, *, resource: str = "core"
    ) -> float:
        """Hold every request of this identity for `retry_after` when given, else
        `secondary_rate_wait`, and count one throttle on `resource` (#7934)."""
        wait = (
            float(retry_after)
            if retry_after is not None and retry_after > 0.0
            else self.secondary_rate_wait
        )
        self.hold_requests(wait)
        self.record_throttle(wait, resource=resource)
        return wait

    def wait_hold(self) -> float:
        """Wait until any active hold on the ledger ends, sleeping outside `_lock` (#7934)."""
        with self._lock, self._hold_ledger_lock("wait_hold"):
            self._sync_from_disk_locked()
            wait = max(0.0, self._held_until - time.time())
        if wait > 0.0:
            clock.sleep(wait)
        return wait

    def get_total_throttles(self) -> int:
        """Return total tracked rate limit throttle events across processes."""
        with self._lock, self._hold_ledger_lock("get_total_throttles"):
            self._sync_from_disk_locked()
            return self._total_throttles

    def get_total_wait_seconds(self) -> float:
        """Return total accumulated backoff wait seconds across processes."""
        with self._lock, self._hold_ledger_lock("get_total_wait_seconds"):
            self._sync_from_disk_locked()
            return self._total_wait_seconds

    def get_global_request_count(self) -> int:
        """Return total tracked global requests across all processes."""
        with self._lock, self._hold_ledger_lock("get_global_request_count"):
            self._sync_from_disk_locked()
            return self._total_requests

    def get_last_request_epoch(self) -> float:
        """Return timestamp of the most recent global request."""
        with self._lock, self._hold_ledger_lock("get_last_request_epoch"):
            self._sync_from_disk_locked()
            return self._last_request_epoch

    def _resolve_quota_state(self, subcommand: str) -> QuotaState:
        """The quota for `subcommand` under lock: the stored one while valid, else refreshed once.

        GitHub's fresh answer may still carry a reset at or before the clock, as it reports a
        window for a moment after the window ends; `calculate_delay` waits that reset out.
        A failed refresh raises what `_refresh_from_github` raises. Raises GitHubRateLimitError
        when the answer has no `remaining` and `reset` for `subcommand`, or when the clock, read
        before the refresh so its latency never counts, is further past the reset it reported
        than `CONST_GH_RATE_LIMIT_CLOCK_SKEW_BOUND_SECONDS`.
        """
        if self.persist_path:
            self._sync_from_disk_locked()

        state = self._quotas.get(subcommand)
        if state and state.is_valid(time.time(), max_age=self.quota_max_age):
            return state

        started = time.time()
        reported_resets = self._refresh_from_github()
        if subcommand not in reported_resets:
            raise _unreported_resource_error(subcommand, reported_resets)
        _check_clocks_agree(subcommand, reported_resets[subcommand], started)
        return self._quotas[subcommand]

    def _refresh_from_github(self) -> dict[str, float]:
        """Read GitHub's /rate_limit answer into the stored quotas.

        Returns the reset GitHub reported for each resource the answer gave both `remaining` and
        `reset`. When gh fails, it raises the class the gh classifier names, such as
        `GitHubUnauthenticatedError` for a refused login or `GitHubRateLimitError`, and
        `GitHubUnreadError` for any other failure, a run past
        `DEFAULT_GH_QUOTA_REFRESH_TIMEOUT_SECONDS` or an empty answer. A malformed answer
        raises GitHubRateLimitError, so the underlying cause can be identified.
        """
        timeout = DEFAULT_GH_QUOTA_REFRESH_TIMEOUT_SECONDS
        try:
            proc = run_subprocess(
                [CONST_GH_CLI, "api", "rate_limit"],
                check=False,
                quiet=True,
                timeout=timeout,
            )
        except subprocess.TimeoutExpired as exc:
            raise GitHubUnreadError(
                "Failed to refresh rate limits from GitHub API: gh api rate_limit timed out after "
                f"{timeout:g} seconds",
                operation=_REFRESH_OPERATION,
                details={"timeout_seconds": timeout},
                is_outage=True,
            ) from exc
        if proc.returncode != 0:
            raise _refresh_failure(proc)
        if not proc.stdout:
            raise GitHubUnreadError(
                "GitHub rate_limit API returned empty output", operation=_REFRESH_OPERATION
            )
        return _extract_rate_limit_endpoint_response(proc.stdout, self)

    def calculate_delay(self, subcommand: str = "core") -> float:
        """Calculate request delay = time until reset / remaining requests.

        At a reset that has passed, the window has ended and the delay runs until
        `CONST_GH_RATE_LIMIT_RESET_MARGIN_SECONDS` past it. Refreshes a quota that is not valid,
        or raises a `GitHubOperationError` naming why it could not, so the underlying cause can
        be identified.
        """
        with self._lock:
            with self._hold_ledger_lock("calculate_delay"):
                state = self._resolve_quota_state(subcommand)

            now = time.time()
            if state.reset_epoch is None:
                raise GitHubRateLimitError(
                    f"reset_epoch is unknown for subcommand '{subcommand}'",
                    subcommand=subcommand,
                )
            if state.remaining is None:
                raise GitHubRateLimitError(
                    f"remaining requests is unknown for subcommand '{subcommand}'",
                    subcommand=subcommand,
                )
            if state.remaining < 0:
                raise ValidationError(
                    f"remaining requests must be non-negative, got {state.remaining}"
                )

            time_left = state.reset_epoch - now
            if time_left <= 0.0:
                return self._passed_reset_delay(subcommand, state.reset_epoch, now)
            delay = calculate_request_delay(
                time_until_reset=time_left,
                remaining=state.remaining,
                limit=state.limit,
            )
            return max(self.min_interval, delay)

    def _passed_reset_delay(self, subcommand: str, reset_epoch: float, now: float) -> float:
        """The delay at a reset that has passed: until the margin past it, since GitHub's reset
        is whole seconds and GitHub may still report the ended window. Logs one DEBUG record."""
        delay = max(
            self.min_interval, reset_epoch + CONST_GH_RATE_LIMIT_RESET_MARGIN_SECONDS - now, 0.0
        )
        logger.debug(
            "[RateLimit] '%s' quota window reset at %s, %.2fs ago; waiting until at least %s",
            subcommand,
            _utc_text(reset_epoch),
            now - reset_epoch,
            _utc_text(reset_epoch + CONST_GH_RATE_LIMIT_RESET_MARGIN_SECONDS),
        )
        return delay

    def _calculate_target_delay(self, target: str, is_mutation: bool) -> float:
        """Calculate request pacing delay strictly from tracked quota state."""
        delay = self.calculate_delay(target)
        if is_mutation:
            delay = max(delay, self.mutation_min_interval)
        return delay

    def acquire(
        self,
        subcommand: str = "core",
        resource: str | None = None,
        is_mutation: bool = False,
        cost: int = 1,
    ) -> float:
        """Institute mandatory pause of the request delay calculated for that subcommand.

        Synchronizes global tracking across processes and serializes requests. The caller counts
        each request it lets go with `count_request` (#3497). A pause past the end of
        `github_waits_end_by` raises GitHubRateLimitError and takes no slot.
        """
        target = resource or subcommand
        gate = _request_gate
        if gate is not None and not (
            target == "core" and _consume_pre_admitted(content=is_mutation)
        ):
            gate(content=is_mutation, resource=target)
        with self._lock:
            self._requests_paced[target] = self._requests_paced.get(target, 0) + 1
            with self._hold_ledger_lock("acquire"):
                sleep_duration = self._acquire_locked(target, is_mutation=is_mutation, cost=cost)

        if sleep_duration > 0.0:
            logger.debug(
                "[RateLimit] Mandatory pause for '%s': delaying %.2fs",
                target,
                sleep_duration,
            )
            clock.sleep(sleep_duration)

        emit(
            GITHUB_PACE_WAIT_SECONDS,
            sleep_duration,
            {"resource": target, "row": request_labels()["row"]},
        )
        return sleep_duration

    def _acquire_locked(self, target: str, is_mutation: bool = False, cost: int = 1) -> float:
        """Internal lock-guarded execution of rate limit acquisition."""
        if self.persist_path:
            self._sync_from_disk_locked()
        now = time.time()

        delay = self._calculate_target_delay(target, is_mutation)
        state = self._quotas.get(target)

        prev_scheduled = self._next_allowed_time.get(target, 0.0)
        if prev_scheduled < now or (
            state and state.reset_epoch is not None and state.reset_epoch <= now
        ):
            prev_scheduled = now

        # The resource's own schedule follows its quota alone; only the write itself moves to
        # the write slot, so reads after it are never held by another resource's write. A rate
        # limit holds every resource.
        paced_time = max(max(now, prev_scheduled) + delay, self._held_until)
        scheduled_time = self._write_slot_locked(paced_time) if is_mutation else paced_time
        sleep_duration = max(0.0, scheduled_time - now)
        end = _WAITS_END_BY.get()
        if end is not None and sleep_duration > 0.0 and scheduled_time > end:
            raise GitHubRateLimitError(
                f"The pause of {sleep_duration:.1f}s before the request ends after the time that "
                "the caller has",
                subcommand=target,
                details={"wait": sleep_duration},
            )

        self._next_allowed_time[target] = paced_time
        self._last_request_epoch = now + sleep_duration
        if is_mutation:
            self._last_mutation_epoch = scheduled_time
        if state and state.is_valid(now, max_age=self.quota_max_age):
            state.record_utilization(cost=cost)
        self._total_requests += 1
        self._persist_to_disk_locked()

        return sleep_duration

    def _write_slot_locked(self, scheduled_time: float) -> float:
        """A write's slot: at least `mutation_min_interval` after the last write was scheduled,
        whichever resource either uses, so concurrent callers in one process share the spacing."""
        return max(scheduled_time, self._last_mutation_epoch + self.mutation_min_interval)

    @staticmethod
    def _validate_quota_update_args(
        remaining: int | None,
        reset_epoch: float | None,
        limit: int | None,
        used: int | None,
    ) -> None:
        """Validate non-negative bounds for update_quota parameters."""
        for name, val in (
            ("remaining requests", remaining),
            ("rate limit", limit),
            ("used requests", used),
        ):
            if val is not None and val < 0:
                raise ValidationError(f"{name} must be non-negative, got {val}")
        if reset_epoch is not None and reset_epoch < 0.0:
            raise ValidationError(f"reset_epoch must be non-negative, got {reset_epoch}")

    def _apply_quota_update_locked(
        self,
        subcommand: str,
        remaining: int | None,
        reset_epoch: float | None,
        limit: int | None,
        used: int | None,
        now: float,
    ) -> None:
        """Apply quota update syncing and persisting to disk when configured."""
        with self._hold_ledger_lock("update_quota"):
            self._sync_from_disk_locked()
            self._apply_quota_update(subcommand, remaining, reset_epoch, limit, used, now)
            self._persist_to_disk_locked()

    @staticmethod
    def _emit_rate_limit_gauges(
        subcommand: str,
        *,
        remaining: int | None,
        reset_epoch: float | None,
        limit: int | None,
        used: int | None,
    ) -> None:
        """Emit OTLP rate-limit gauges for each non-absent field."""
        attrs = {"resource": subcommand}
        if limit is not None:
            emit(GITHUB_RATE_LIMIT_LIMIT, limit, attrs)
        if remaining is not None:
            emit(GITHUB_RATE_LIMIT_REMAINING, remaining, attrs)
        if used is not None:
            emit(GITHUB_RATE_LIMIT_USED, used, attrs)
        if reset_epoch is not None:
            emit(GITHUB_RATE_LIMIT_RESET, reset_epoch, attrs)

    def update_quota(
        self,
        subcommand: str,
        *,
        remaining: int | None = None,
        reset_epoch: float | None = None,
        limit: int | None = None,
        used: int | None = None,
        **kwargs: Any,
    ) -> None:
        """Update tracked remaining tokens and reset epoch from live response."""
        self._validate_quota_update_args(remaining, reset_epoch, limit, used)
        if all(val is None for val in (remaining, reset_epoch, limit, used)):
            return
        now = time.time()
        with self._lock:
            self._apply_quota_update_locked(subcommand, remaining, reset_epoch, limit, used, now)
        self._emit_rate_limit_gauges(
            subcommand,
            remaining=remaining,
            reset_epoch=reset_epoch,
            limit=limit,
            used=used,
        )

    def _apply_quota_update(
        self,
        subcommand: str,
        remaining: int | None,
        reset_epoch: float | None,
        limit: int | None,
        used: int | None,
        now: float,
    ) -> None:
        """Apply in-memory updates to quota state without resetting utilization on unknown values."""
        state = self._quotas.get(subcommand)
        if state is None:
            self._quotas[subcommand] = QuotaState(
                limit=limit,
                remaining=remaining,
                used=used,
                reset_epoch=reset_epoch,
                last_updated=now,
            )
            return

        if remaining is not None:
            state.remaining = remaining
        if reset_epoch is not None:
            state.reset_epoch = reset_epoch
        if limit is not None:
            state.limit = limit
        if used is not None:
            state.used = used
        state.last_updated = now
        state.validate()

    def record_utilization(self, subcommand: str, cost: int = 1) -> None:
        """Increment used count and decrement remaining quota based on request utilization."""
        with self._lock, self._hold_ledger_lock("record_utilization"):
            self._sync_from_disk_locked()
            self._record_utilization_locked(subcommand, cost)
            self._persist_to_disk_locked()

    def _record_utilization_locked(self, subcommand: str, cost: int) -> None:
        state = self._quotas.get(subcommand)
        if state and state.is_valid():
            state.record_utilization(cost=cost)
            self._total_requests += cost

    def charge_points(self, subcommand: str, points: int) -> None:
        """Charge `points`, the cost a response reported, to `subcommand` (#1125), and add them
        to `devops_cli_github_graphql_points_total`."""
        if points < 0:
            raise ValidationError(f"charged points must be non-negative, got {points}")
        with self._lock:
            self._points_charged[subcommand] = self._points_charged.get(subcommand, 0) + points
        emit(GITHUB_GRAPHQL_POINTS_TOTAL, points, {"row": request_labels()["row"]})

    def points_charged(self, subcommand: str) -> int:
        """The points the responses on `subcommand` reported they cost."""
        with self._lock:
            return self._points_charged.get(subcommand, 0)

    def requests_paced(self) -> dict[str, int]:
        """The requests this process has paced on the ledger, by resource: gh commands and the
        GitHub session's requests alike, each attempt once, a retry included (#983)."""
        with self._lock:
            return dict(self._requests_paced)

    def decrement_quota_estimate(self, subcommand: str, cost: int = 1) -> None:
        """Pessimistically decrement quota estimate when a command lacks rate limit headers."""
        self.record_utilization(subcommand, cost=cost)

    def get_quota(self, subcommand: str) -> QuotaState:
        """Retrieve a copy of current quota state for a subcommand synced with disk."""
        with self._lock:
            with self._hold_ledger_lock("get_quota"):
                self._sync_from_disk_locked()
            state = self._quotas.get(subcommand)
            if state is None:
                return QuotaState()
            return QuotaState(
                limit=state.limit,
                remaining=state.remaining,
                used=state.used,
                reset_epoch=state.reset_epoch,
                last_updated=state.last_updated,
                last_request_epoch=state.last_request_epoch,
            )

    def is_rate_limit_error(self, message: str) -> bool:
        """Whether gh's output names a primary or secondary rate limit, as the gh classifier
        reads it."""
        return names_rate_limit(message)

    def _longest_wait(self) -> float | None:
        """The longest wait that this context allows: `max_rate_limit_wait`, or the time that is
        left until the epoch of `github_waits_end_by`. None is no limit."""
        end = _WAITS_END_BY.get()
        left = None if end is None else max(0.0, end - time.time())
        return min((w for w in (left, self.max_rate_limit_wait) if w is not None), default=None)

    def retry_delay(
        self,
        retry_after: float | None,
        *,
        attempt: int = 1,
        subcommand: str = "core",
        floor: float | None = None,
    ) -> float:
        """The wait before retrying a refused request: the server's Retry-After, else until the
        quota resets when it is spent, else jittered exponential backoff from `floor`, which is
        `secondary_rate_wait` unless given. Raises GitHubRateLimitError for a wait longer than
        `max_rate_limit_wait` or past the end of `github_waits_end_by`."""
        longest = self._longest_wait()
        if retry_after is not None and retry_after > 0.0:
            return _handle_retry_after_wait(retry_after, longest, subcommand)

        with self._lock:
            state = self._quotas.get(subcommand)

        primary_delay = _calculate_primary_delay(state, longest, subcommand)
        if primary_delay is not None:
            return primary_delay

        return _calculate_secondary_delay(
            attempt,
            floor=self.secondary_rate_wait if floor is None else floor,
            max_cap=self.secondary_max_cap,
            max_rate_limit_wait=longest,
            subcommand=subcommand,
        )


_GLOBAL_LOCK = threading.RLock()


@functools.lru_cache(maxsize=1)
def _identity_cache_root() -> Path:
    """The identity cache root under the platform user cache directory (#6529)."""
    from platformdirs import user_cache_dir

    from devops_cli.config.constants import CONST_APP_NAME

    return Path(user_cache_dir(CONST_APP_NAME))


def resolve_identity_cache_dir(identity: str) -> Path:
    """The directory of the identity that the key `identity` names, under the user cache directory.

    It is named by the first hex characters of the key's SHA-256, so no path holds a token or a
    login. gh's token is its own key, so two tokens of one account get two directories, and each
    answer's headers correct the figures. A GitHub App's key is its installation, so every
    installation token it mints keeps one directory.
    """
    digest = hashlib.sha256(identity.encode("utf-8")).hexdigest()
    return _identity_cache_root() / digest[:CONST_GITHUB_IDENTITY_DIGEST_CHARS]


def resolve_quota_cache_path() -> Path:
    """The session identity's quota ledger; its response cache sits beside it."""
    return resolve_identity_cache_dir(github_identity().key) / CONST_GH_QUOTA_CACHE_FILENAME


@functools.lru_cache(maxsize=CONST_GITHUB_IDENTITY_LIMITERS_KEPT)
def _ledger_limiter(persist_path: Path) -> GitHubRateLimiter:
    """The one rate limiter over the quota ledger at `persist_path`."""
    return GitHubRateLimiter(persist_path=persist_path)


def _in_cluster_job() -> bool:
    """Whether this process is a runner or stage Job that uses shared Valkey windows (#4563)."""
    return (
        _quota_ledger_disabled
        or os.environ.get("DEVOPS_CLI_ROADMAP_IMPLEMENT_IN_RUNNER", "").strip().lower() == "true"
        or bool(os.environ.get("DEVOPS_CLI_ROADMAP_STAGE_JOB", "").strip())
    )


@functools.lru_cache(maxsize=CONST_GITHUB_IDENTITY_LIMITERS_KEPT)
def _memory_limiter(_identity: str) -> GitHubRateLimiter:
    """An in-memory rate limiter for a cluster Job, writing no disk quota ledger file (#4563)."""
    return GitHubRateLimiter(persist_path=None)


_identity_limiters: dict[str, GitHubRateLimiter] = {}


def reset_github_rate_limiter() -> None:
    """Forget every identity's rate limiter, so the next one reads its ledger from disk again,
    and remove the request gate."""
    global _quota_ledger_disabled
    set_request_gate(None)
    _quota_ledger_disabled = False
    with _GLOBAL_LOCK:
        _identity_limiters.clear()
        _ledger_limiter.cache_clear()
        _memory_limiter.cache_clear()
        _identity_cache_root.cache_clear()


def identity_rate_limiter(identity: str) -> GitHubRateLimiter:
    """The rate limiter of the identity that the key `identity` names: its quota ledger and the
    pacing of its requests, one per identity, which `run_gh` and that identity's session share.
    Cluster Jobs keep quota state in memory and write no ledger file (#4563)."""
    with _GLOBAL_LOCK:
        existing = _identity_limiters.get(identity)
        if existing is not None:
            return existing
        if _in_cluster_job():
            limiter = _memory_limiter(identity)
        else:
            ledger = resolve_identity_cache_dir(identity) / CONST_GH_QUOTA_CACHE_FILENAME
            limiter = _ledger_limiter(ledger)
        _identity_limiters[identity] = limiter
        return limiter


def get_github_rate_limiter() -> GitHubRateLimiter:
    """The rate limiter of the process's identity, keeping that identity's quota and cache."""
    return identity_rate_limiter(github_identity().key)


def _normalize_gh_args(args: list[str]) -> list[str]:
    """Strip redundant leading gh CLI executable if present in argument list."""
    if args and (args[0] == CONST_GH_CLI or args[0] == "gh"):
        return list(args[1:])
    return list(args)


def validate_gh_cwd(cwd: Path | None) -> Path | None:
    """Validate that cwd exists, is a directory, and does not target forbidden system paths."""
    if cwd is None:
        return None
    p = Path(cwd)
    if not p.exists() or not p.is_dir():
        raise ValidationError(f"Invalid cwd directory: '{cwd}'")
    resolved = p.resolve()
    resolved_str = str(resolved)
    forbidden_prefixes = ("/etc", "/root", "/boot", "/dev", "/proc", "/sys")
    if any(resolved_str == f or resolved_str.startswith(f + "/") for f in forbidden_prefixes):
        raise ValidationError(f"Prohibited system path for cwd: '{cwd}'")
    return resolved


def _is_rate_limit_check(args: list[str]) -> bool:
    """Determine whether the command is a read-only rate limit inspection."""
    clean = [a.lower() for a in args if a not in (CONST_GH_CLI, "gh")]
    return len(clean) >= 2 and clean[0] == "api" and clean[1].lstrip("/") == "rate_limit"


def _prints_rate_limit_answer(args: list[str]) -> bool:
    """Whether the command is a rate-limit check whose stdout ends with GitHub's /rate_limit
    answer, which `_post_process_run` reads into the quotas. An output flag such as `--jq` makes
    gh print something else, which `run_gh` returns unread (#1886). A `--hostname` that names
    another host answers for that host, not for github.com, so its quotas stay unchanged (#1968)."""
    if not _is_rate_limit_check(args):
        return False
    api_args = parse_gh_api_args(args[1:])
    if api_args is None or not api_args.prints_body:
        return False
    if api_args.hostname is not None and api_args.hostname != CONST_GITHUB_HOST:
        return False
    return True


def _is_rate_limit_exempt(args: list[str]) -> bool:
    """Determine whether the command is a read-only rate limit inspection or local non-API command."""
    clean = [a.lower() for a in args if a not in (CONST_GH_CLI, "gh")]
    return bool(clean) and (is_local_gh_command(clean) or _is_rate_limit_check(clean))


def _parse_resource_quota(
    r_name: str, r_info: dict[str, Any]
) -> tuple[int, float | None, int | None, int | None]:
    try:
        reset_val = r_info.get("reset")
        reset_epoch = float(reset_val) if reset_val is not None else None
        rem_val = int(r_info["remaining"])
        limit_val = int(r_info["limit"]) if r_info.get("limit") is not None else None
        used_val = int(r_info["used"]) if r_info.get("used") is not None else None
        return rem_val, reset_epoch, limit_val, used_val
    except (ValueError, TypeError) as exc:
        raise GitHubRateLimitError(
            f"Malformed rate limit metric for resource '{r_name}': {exc}",
            operation="refresh_quota",
            details={"resource": str(r_name), "error": str(exc)},
        ) from exc


def _update_single_resource_quota(
    r_name: str, r_info: Any, limiter: GitHubRateLimiter
) -> float | None:
    """Store one resource of a /rate_limit answer; the reset it reported, if any."""
    if not isinstance(r_info, dict) or r_info.get("remaining") is None:
        return None
    rem_val, reset_epoch, limit_val, used_val = _parse_resource_quota(r_name, r_info)
    limiter.update_quota(
        r_name,
        remaining=rem_val,
        limit=limit_val,
        used=used_val,
        reset_epoch=reset_epoch,
    )
    return reset_epoch


def _extract_rate_limit_endpoint_response(
    output: str, limiter: GitHubRateLimiter
) -> dict[str, float]:
    """Update quotas directly from /rate_limit endpoint response.

    Returns the reset reported for each resource the answer gave both `remaining` and `reset`.
    """
    try:
        payload = json.loads(output)
    except (json.JSONDecodeError, TypeError) as exc:
        raise GitHubRateLimitError(
            "Invalid rate_limit payload format from GitHub API",
            operation="refresh_quota",
        ) from exc
    if not isinstance(payload, dict):
        raise GitHubRateLimitError(
            "Invalid rate_limit payload format from GitHub API",
            operation="refresh_quota",
        )
    resources = payload.get("resources")
    if not isinstance(resources, dict):
        raise GitHubRateLimitError(
            "Missing resources dictionary in rate_limit payload from GitHub API",
            operation="refresh_quota",
        )
    resets = {
        r_name: _update_single_resource_quota(r_name, r_info, limiter)
        for r_name, r_info in resources.items()
    }
    return {r_name: reset for r_name, reset in resets.items() if reset is not None}


def _has_include_headers(clean_args: Sequence[str]) -> bool:
    """Whether `clean_args` invokes `gh api` with `-i` / `--include`."""
    if not clean_args or clean_args[0].lower() != CONST_GH_API_SUBCOMMAND:
        return False
    api_args = parse_gh_api_args(clean_args[1:])
    return api_args is not None and api_args.include


def _post_process_run(
    proc: subprocess.CompletedProcess[str],
    resource: str,
    limiter: GitHubRateLimiter,
    reads_quota: bool = False,
    is_exempt: bool = False,
    include_headers: bool = False,
) -> float | None:
    """Extract rate limit metrics from `--include` headers or JSON payloads, and return Retry-After.

    With `reads_quota`, the /rate_limit answer is read only when gh succeeded: a failed
    `gh api rate_limit` has GitHub's error body on stdout, and its caller reads the failure, as
    `_refresh_from_github` does (#983).
    """
    stdout = proc.stdout or ""
    body = stdout
    retry_after: float | None = None
    if include_headers and stdout:
        _, headers, parsed_body = parse_gh_include_output(stdout)
        body = parsed_body
        if not is_exempt and headers:
            retry_after = _apply_rate_limit_headers(headers, resource, limiter)
    if reads_quota:
        if proc.returncode == 0 and body:
            _extract_rate_limit_endpoint_response(body, limiter)
        return None
    if is_exempt:
        return None

    if resource == "graphql" and body:
        _extract_graphql_ratelimit_json(body, limiter)
    return retry_after


def gh_request_method(clean_args: Sequence[str], *, is_mutation: bool) -> str:
    """The HTTP method of the request a gh command sends: the one `gh api` sends, which is POST
    for GraphQL. gh chooses the requests of its other commands, so such a command, and a `gh api`
    argv that does not parse, counts as POST when it writes and GET when it reads (#2475)."""
    if clean_args and clean_args[0] == CONST_GH_API_SUBCOMMAND:
        args = parse_gh_api_args(clean_args[1:])
        if args is not None:
            return args.method
    return CONST_GH_API_PARAMS_METHOD if is_mutation else CONST_GH_API_DEFAULT_METHOD


def count_request(resource: str, method: str, status: int | None, labels: dict[str, str]) -> None:
    """Count one paced attempt in `devops_cli_github_requests_total` with the HTTP status of its
    answer. An attempt with no answer, and a gh command, count with status `none` (#3497). The
    metric counts every attempt, and a 304 keeps its place in the shared request windows (#4563).
    `labels` hold the repository and job row of the sender's request scope."""
    status_label = "none" if status is None else str(status)
    from devops_cli.roadmap.job_result import record_attempt_gh

    record_attempt_gh()
    emit(
        GITHUB_REQUESTS_TOTAL,
        1,
        {"resource": resource, "method": method, "status": status_label, **labels},
    )


@dataclass(slots=True)
class _GhAttempt:
    """One executed `gh` attempt, its parsed `--include` Retry-After, and computed backoff.
    `server_error` is True when the backoff is for an HTTP 5xx and not for a rate limit, and
    `truncated_reply` is True when it follows a reply that ended early."""

    proc: subprocess.CompletedProcess[str]
    retry_after: float | None = None
    backoff: float = 0.0
    server_error: bool = False
    truncated_reply: bool = False


def _execute_gh_single_attempt(
    full_cmd: list[str],
    input: str | None,
    cwd: Path | None,
    quiet: bool,
    timeout: float,
    capture_output: bool,
    target_resource: str,
    limiter: GitHubRateLimiter,
    reads_quota: bool,
    is_exempt: bool,
    is_mutation: bool,
    cost: int,
    method: str,
    include_headers: bool,
) -> _GhAttempt:
    """Execute a single attempt of GitHub CLI command under rate limiting."""
    if not is_exempt:
        limiter.acquire(subcommand=target_resource, is_mutation=is_mutation, cost=cost)
        count_request(target_resource, method, None, request_labels())
    try:
        proc = run_subprocess(
            full_cmd,
            input=input,
            cwd=cwd,
            check=False,
            quiet=quiet,
            timeout=timeout,
            capture_output=capture_output,
        )
    except subprocess.TimeoutExpired:
        proc = subprocess.CompletedProcess(
            args=full_cmd,
            returncode=124,
            stdout="",
            stderr=f"GitHub API command timed out after {timeout} seconds",
        )
    retry_after = _post_process_run(
        proc,
        target_resource,
        limiter,
        reads_quota=reads_quota,
        is_exempt=is_exempt,
        include_headers=include_headers,
    )
    return _GhAttempt(proc=proc, retry_after=retry_after)


def _should_retry_attempt(
    retry_state: RetryCallState,
    *,
    limiter: GitHubRateLimiter,
    target_resource: str,
    full_cmd: list[str],
    back: ReadBack | None,
    cwd: Path | None,
    quiet: bool,
    timeout: float,
    capture_output: bool,
    safe_to_resend: bool = False,
) -> bool:
    """Compute backoff and hold every request of the identity on rate-limited attempts.

    The hold runs on every rate-limited attempt including the final one, because GitHub asked for
    that wait with no request (#2474, #2523). Backoff errors propagate at once without retrying.
    A `gh api` request that is safe to send again also waits from the floor of a 5xx, with no
    hold, after an attempt whose stderr names an HTTP 5xx (#9193): GitHub did not limit the
    identity, and a second send of such a request sets the same state.

    A safe write whose reply ended early is read back before it goes again (#9355). The read-back
    keeps the write's failure when it proves nothing, gives the attempt the object that GitHub
    holds when it proves that GitHub applied the write, and sends the write again when it proves
    that GitHub did not.
    """
    outcome = retry_state.outcome
    if outcome is None or outcome.failed:
        return False
    attempt: _GhAttempt = outcome.result()
    if attempt.proc.returncode == 0:
        return False
    stderr = attempt.proc.stderr or ""
    if back is not None and is_gh_truncated_reply(stderr):
        return _retry_after_truncated_reply(
            retry_state,
            attempt,
            limiter=limiter,
            full_cmd=full_cmd,
            back=back,
            target_resource=target_resource,
            cwd=cwd,
            quiet=quiet,
            timeout=timeout,
            capture_output=capture_output,
        )
    if not limiter.is_rate_limit_error(stderr):
        status = gh_http_status(stderr)
        if not (safe_to_resend and status is not None and 500 <= status <= 599):
            return False
        attempt.backoff = limiter.retry_delay(
            None,
            attempt=retry_state.attempt_number,
            subcommand=target_resource,
            floor=DEFAULT_GH_SERVER_ERROR_RETRY_FLOOR_SECONDS,
        )
        attempt.server_error = True
        return attempt.backoff > 0.0
    backoff = limiter.retry_delay(
        attempt.retry_after, attempt=retry_state.attempt_number, subcommand=target_resource
    )
    if backoff <= 0.0:
        return False
    limiter.hold_requests(backoff)
    attempt.backoff = backoff
    return True


def _retry_after_truncated_reply(
    retry_state: RetryCallState,
    attempt: _GhAttempt,
    *,
    limiter: GitHubRateLimiter,
    full_cmd: list[str],
    back: ReadBack,
    target_resource: str,
    cwd: Path | None,
    quiet: bool,
    timeout: float,
    capture_output: bool,
) -> bool:
    """Read a safe write back after a reply that ended early, and decide whether it goes again.

    The read-back is one GET with no retry of its own: a retried read multiplies the attempts of
    one ambiguous write, and a rate-limited read means that GitHub is not answering reads now, so
    the state is unread. `APPLIED` keeps the object that GitHub holds and no resend, `NOT_APPLIED`
    waits from the floor of a 5xx and sends the write again, and `UNPROVEN` keeps the failure.
    """
    answer = run_gh(
        list(back.argv),
        cwd=cwd,
        quiet=quiet,
        timeout=timeout,
        capture_output=capture_output,
        max_retries=0,
    )
    found = verdict(back, answer)
    logger.info(
        "[RateLimit] Read back '%s' after a truncated reply: %s", back.endpoint, found.value
    )
    match found:
        case ReadBackVerdict.APPLIED:
            attempt.proc = _applied_proc(full_cmd, back, answer)
            return False
        case ReadBackVerdict.NOT_APPLIED:
            attempt.backoff = limiter.retry_delay(
                None,
                attempt=retry_state.attempt_number,
                subcommand=target_resource,
                floor=DEFAULT_GH_SERVER_ERROR_RETRY_FLOOR_SECONDS,
            )
            attempt.truncated_reply = True
            return attempt.backoff > 0.0
        case ReadBackVerdict.UNPROVEN:
            return False
        case _ as other:
            assert_never(other)


def _applied_proc(
    full_cmd: list[str],
    back: ReadBack,
    answer: subprocess.CompletedProcess[str],
) -> subprocess.CompletedProcess[str]:
    """The result of a write that GitHub applied: exit 0, with the object that the read-back
    returned, or no output when the write removed its object."""
    stdout = "" if back.removes else (answer.stdout or "")
    return subprocess.CompletedProcess(full_cmd, 0, stdout=stdout, stderr="")


def _attempt_of(retry_state: RetryCallState) -> _GhAttempt | None:
    """The attempt that `retry_state` holds, or None when its call raised."""
    outcome = retry_state.outcome
    return None if outcome is None or outcome.failed else outcome.result()


def _attempt_wait(retry_state: RetryCallState) -> float:
    """Return the precomputed backoff recorded by `_should_retry_attempt`."""
    attempt = _attempt_of(retry_state)
    return 0.0 if attempt is None else attempt.backoff


def _attempt_reason(attempt: _GhAttempt) -> str:
    """What the wait of `attempt` is for: a truncated reply, an HTTP 5xx or a rate limit."""
    if attempt.truncated_reply:
        return "Truncated reply"
    return "Server error" if attempt.server_error else "Rate limit"


def _before_rate_limit_sleep(
    retry_state: RetryCallState,
    *,
    limiter: GitHubRateLimiter,
    target_resource: str,
) -> None:
    """Log INFO retry notice and record throttle wait before sleeping."""
    attempt = _attempt_of(retry_state)
    logger.info(
        "[RateLimit] %s encountered on attempt %d for '%s'. Pausing %.2fs",
        "Rate limit" if attempt is None else _attempt_reason(attempt),
        retry_state.attempt_number,
        target_resource,
        _attempt_wait(retry_state),
    )
    limiter.record_throttle(_attempt_wait(retry_state), resource=target_resource)


def _on_rate_limit_exhausted(
    retry_state: RetryCallState,
    *,
    full_cmd: list[str],
    max_retries: int,
    target_resource: str,
) -> _GhAttempt:
    """Log a warning when retries are exhausted on a rate limit, a 5xx or a truncated reply and
    return the final attempt."""
    attempt = _attempt_of(retry_state)
    logger.warning(
        "[RateLimit] %s persisted after %d retries for '%s'",
        "Rate limit" if attempt is None else _attempt_reason(attempt),
        max_retries,
        target_resource,
    )
    if attempt is None:
        return _GhAttempt(
            proc=subprocess.CompletedProcess(args=full_cmd, returncode=1, stdout="", stderr="")
        )
    return attempt


def _calculate_effective_cost(clean_args: list[str], target_resource: str, cost: int) -> int:
    """Calculate effective cost of command for rate limit tracking."""
    if cost != 1:
        return cost
    is_graphql = target_resource == "graphql"
    is_project = bool(clean_args and clean_args[0] == "project")
    return 2 if (is_graphql or is_project) else cost


def _run_gh_retry_loop(
    full_cmd: list[str],
    clean_args: list[str],
    input: str | None,
    valid_cwd: Path | None,
    quiet: bool,
    timeout: float,
    capture_output: bool,
    target_resource: str,
    limiter: GitHubRateLimiter,
    reads_quota: bool,
    is_exempt: bool,
    is_mutation: bool,
    effective_cost: int,
    max_retries: int,
) -> subprocess.CompletedProcess[str]:
    """Execute command with `tenacity.Retrying` retries and rate-limit backoff."""
    method = gh_request_method(clean_args, is_mutation=is_mutation)
    include_headers = _has_include_headers(clean_args)
    is_api = bool(clean_args and clean_args[0] == CONST_GH_API_SUBCOMMAND)
    request = (
        describe_gh_api_request(clean_args[1:], input=input, cwd=valid_cwd) if is_api else None
    )
    back = read_back(clean_args[1:], input=input, cwd=valid_cwd) if is_api else None
    retrying = Retrying(
        retry=functools.partial(
            _should_retry_attempt,
            limiter=limiter,
            target_resource=target_resource,
            full_cmd=full_cmd,
            safe_to_resend=request is not None and is_safe_to_resend(request),
            back=back,
            cwd=valid_cwd,
            quiet=quiet,
            timeout=timeout,
            capture_output=capture_output,
        ),
        stop=stop_after_attempt(max(1, max_retries + 1)),
        wait=_attempt_wait,
        before_sleep=functools.partial(
            _before_rate_limit_sleep, limiter=limiter, target_resource=target_resource
        ),
        sleep=lambda seconds: clock.sleep(seconds),
        retry_error_callback=functools.partial(
            _on_rate_limit_exhausted,
            full_cmd=full_cmd,
            max_retries=max_retries,
            target_resource=target_resource,
        ),
    )
    attempt: _GhAttempt = retrying(
        _execute_gh_single_attempt,
        full_cmd,
        input,
        valid_cwd,
        quiet,
        timeout,
        capture_output,
        target_resource,
        limiter,
        reads_quota,
        is_exempt,
        is_mutation,
        effective_cost,
        method,
        include_headers,
    )
    return attempt.proc


def _raise_for_status(
    proc: subprocess.CompletedProcess[str], full_cmd: list[str], check: bool
) -> None:
    """Raise CalledProcessError if check is True and returncode is non-zero."""
    if check and proc.returncode != 0:
        raise subprocess.CalledProcessError(
            proc.returncode,
            full_cmd,
            output=proc.stdout,
            stderr=proc.stderr,
        )


def run_gh(
    args: list[str],
    *,
    input: str | None = None,
    cwd: Path | None = None,
    check: bool = False,
    quiet: bool = False,
    timeout: float = 30.0,
    max_retries: int = 2,
    resource: str | None = None,
    cost: int = 1,
    capture_output: bool = True,
) -> subprocess.CompletedProcess[str]:
    """Execute a GitHub CLI command via centralized rate limiting, pacing, and backoff.

    Enforces mandatory pause calculated from:
        request delay = time in seconds until next quota reset for this subcommand / remaining requests
    and, at a reset that has passed, until `CONST_GH_RATE_LIMIT_RESET_MARGIN_SECONDS` past it.
    """
    valid_cwd = validate_gh_cwd(cwd) if cwd is not None else None
    clean_args = _normalize_gh_args(args)
    full_cmd = [CONST_GH_CLI, *clean_args]
    if is_local_gh_command(clean_args):
        # They need no identity, so they run outside the session's ledger.
        proc = run_subprocess(
            full_cmd,
            input=input,
            cwd=valid_cwd,
            quiet=quiet,
            timeout=timeout,
            capture_output=capture_output,
        )
        _raise_for_status(proc, full_cmd, check)
        return proc
    limiter = get_github_rate_limiter()
    target_resource = resource or detect_resource(clean_args)
    reads_quota = _prints_rate_limit_answer(clean_args)
    is_exempt = _is_rate_limit_exempt(clean_args)
    is_mutation = not is_exempt and is_write_gh_command(clean_args, input=input, cwd=valid_cwd)

    effective_cost = _calculate_effective_cost(clean_args, target_resource, cost)

    proc = _run_gh_retry_loop(
        full_cmd,
        clean_args,
        input,
        valid_cwd,
        quiet,
        timeout,
        capture_output,
        target_resource,
        limiter,
        reads_quota,
        is_exempt,
        is_mutation,
        effective_cost,
        max_retries,
    )
    _raise_for_status(proc, full_cmd, check)
    return proc
