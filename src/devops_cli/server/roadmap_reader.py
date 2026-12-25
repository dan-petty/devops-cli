"""Valkey read seam for the cluster-private roadmap Service API (#4586, ADR 0029).

`ValkeyReader` is the sole read seam for `/api/v1/roadmap/*`. It reads `valkey-roadmap` through
`roadmap_state_tier()` only — never GitHub, never a model, and never `valkey-devops`:

- `#4582` item read model: `roadmap:v1:items:<owner>/<name>` (open set) and
  `roadmap:v1:item:<owner>/<name>:<n>` (item hash).
- `#4563` shared state keys: `roadmap:v1:sentinel`, `roadmap:v1:halt:<installation>`,
  `roadmap:v1:hold:graphql:<installation>`, `roadmap:v1:limits:*`, and
  `roadmap:v1:sched:<owner>/<name>`.
- `#4589` run records: `roadmap:v1:run:<owner>/<name>:<uid>` and the `roadmap:v1:runs:*` indexes
  (`roadmap.run_record`).
"""

from __future__ import annotations

import json
import time
from collections.abc import Callable, Mapping, Sequence
from datetime import UTC, datetime
from typing import Any, Literal, Protocol

from limits import RateLimitItem, RateLimitItemPerHour, RateLimitItemPerMinute
from limits.storage import RedisStorage
from limits.strategies import MovingWindowRateLimiter
from pydantic import BaseModel, Field

from devops_cli.config.constants import CONST_GITHUB_RATE_LIMIT_RESOURCES
from devops_cli.config.settings import Settings
from devops_cli.exceptions.valkey import ValkeyError
from devops_cli.github.repo_ref import RepoRef, service_key
from devops_cli.roadmap.brain_weekly import public_insights_key
from devops_cli.roadmap.run_record import RunRecord, read_run, read_runs
from devops_cli.roadmap.shared_state import SENTINEL_KEY, WINDOW_KEY_PREFIX
from devops_cli.roadmap.stores.item_read_model import item_key, open_items_key
from devops_cli.valkey.cache import ValkeyCacheTier, roadmap_state_tier


class ValkeyReadError(ValkeyError):
    """Raised when `valkey-roadmap` is unconfigured or fails during a read API request."""


class WindowStat(BaseModel):
    """Snapshot of one shared `limits` moving window."""

    name: str
    limit: int
    remaining: int
    reset_time: int


class RepoSummary(BaseModel):
    """Managed repository summary from `valkey-roadmap`."""

    repo: str
    open_items: int
    schedules: dict[str, str] = Field(default_factory=dict)


class ItemSummary(BaseModel):
    """Read-only item projection stored in `roadmap:v1:item:<repo>:<number>`."""

    repo: str
    number: int
    title: str
    url: str
    state: str
    status: str = ""
    priority: str = ""
    value: str = ""
    effort: str = ""
    owner: str = ""
    milestone: str = ""
    labels: list[str] = Field(default_factory=list)
    updated_at: str = ""
    created_at: str = ""
    parent: int | None = None
    sub_issues: int = 0
    sub_issues_completed: int = 0
    blocked_by: int = 0


class ClaimSummary(BaseModel):
    """Open item with an active `owner` claim in `valkey-roadmap`."""

    repo: str
    number: int
    title: str
    url: str
    owner: str
    status: str = ""
    updated_at: str = ""


class InsightSummary(BaseModel):
    """Public-only project insight projection (no body text, #6599, Option A)."""

    id: str
    title: str
    kind: str = "insight"
    score: float = 0.0
    state: str = ""
    member_count: int = 0
    issue_link: str = ""


class InstallationBudget(BaseModel):
    """Shared GitHub rate-limit windows, GraphQL hold, and halt state of one installation."""

    installation: str
    halted: bool
    halt_reason: str | None = None
    graphql_hold_until: str | None = None
    windows: list[WindowStat] = Field(default_factory=list)


class HealthSnapshot(BaseModel):
    """Aggregate health state of the roadmap Service read from `valkey-roadmap`."""

    status: Literal["ok", "degraded", "down"]
    sentinel: bool
    halts: dict[str, str] = Field(default_factory=dict)
    graphql_holds: dict[str, str] = Field(default_factory=dict)
    limits: dict[str, list[WindowStat]] = Field(default_factory=dict)
    schedules: dict[str, dict[str, str]] = Field(default_factory=dict)


class RoadmapReader(Protocol):
    """Sole read seam for the roadmap Service read-only API."""

    def read_health(self) -> HealthSnapshot: ...

    def list_repos(self) -> list[RepoSummary]: ...

    def list_items(self, repo: str) -> list[ItemSummary]: ...

    def get_item(self, repo: str, number: int) -> ItemSummary | None: ...

    def list_claims(self) -> list[ClaimSummary]: ...

    def list_budgets(self) -> list[InstallationBudget]: ...

    def list_runs(
        self, repo: str | None, item: int | None, since: float | None
    ) -> list[RunRecord]: ...

    def get_run(self, repo: str, run_id: str) -> RunRecord | None: ...

    def list_insights(self, repo: str) -> list[InsightSummary]: ...


def _decode(raw: Any) -> str:
    if raw is None:
        return ""
    if isinstance(raw, bytes):
        return raw.decode("utf-8", "replace")
    return str(raw)


def _decode_hash(raw: Any) -> dict[str, str]:
    if isinstance(raw, Mapping):
        return {_decode(k): _decode(v) for k, v in raw.items()}
    if isinstance(raw, Sequence) and not isinstance(raw, (str, bytes)):
        out: dict[str, str] = {}
        it = iter(raw)
        for key in it:
            try:
                val = next(it)
            except StopIteration:
                break
            out[_decode(key)] = _decode(val)
        return out
    return {}


def _safe_int(value: str, default: int = 0) -> int:
    try:
        return int(value)
    except TypeError, ValueError:
        return default


def _parse_item_hash(repo_key: str, number: int, fields: Mapping[str, str]) -> ItemSummary:
    raw_labels = fields.get("labels", "[]")
    try:
        parsed_labels = json.loads(raw_labels)
        labels = [str(x) for x in parsed_labels] if isinstance(parsed_labels, list) else []
    except json.JSONDecodeError:
        labels = []
    raw_parent = fields.get("parent", "")
    parent = _safe_int(raw_parent) if raw_parent.strip().isdigit() else None
    return ItemSummary(
        repo=repo_key,
        number=_safe_int(fields.get("number", ""), number),
        title=fields.get("title", ""),
        url=fields.get("url", ""),
        state=fields.get("state", "open"),
        status=fields.get("status", ""),
        priority=fields.get("priority", ""),
        value=fields.get("value", ""),
        effort=fields.get("effort", ""),
        owner=fields.get("owner", ""),
        milestone=fields.get("milestone", ""),
        labels=labels,
        updated_at=fields.get("updated_at", ""),
        created_at=fields.get("created_at", ""),
        parent=parent,
        sub_issues=_safe_int(fields.get("sub_issues", "")),
        sub_issues_completed=_safe_int(fields.get("sub_issues_completed", "")),
        blocked_by=_safe_int(fields.get("blocked_by", "")),
    )


class ValkeyReader:
    """Production `RoadmapReader` reading `valkey-roadmap` through `roadmap_state_tier()`."""

    def __init__(
        self,
        settings: Settings,
        *,
        tier_factory: Callable[[], ValkeyCacheTier | None] = roadmap_state_tier,
        clock: Callable[[], float] = time.time,
    ) -> None:
        self._settings = settings
        self._tier_factory = tier_factory
        self._clock = clock

    def _require_tier(self) -> ValkeyCacheTier:
        tier = self._tier_factory()
        if tier is None:
            raise ValkeyReadError("valkey-roadmap is not configured")
        return tier

    def _managed_repos(self) -> list[RepoRef]:
        refs = [RepoRef(repo) for repo in self._settings.service.repos]
        return sorted(refs, key=lambda r: r.key)

    def _installations(self) -> list[str]:
        inst_ids = sorted(
            {str(v) for v in self._settings.service.github_app.installation_ids.values()}
        )
        return inst_ids

    def _window_specs(self) -> tuple[tuple[str, RateLimitItem, str], ...]:
        svc = self._settings.service
        hourly = RateLimitItemPerHour(svc.github_requests_per_hour)
        return (
            *(
                (f"{resource}_per_hour", hourly, resource)
                for resource in CONST_GITHUB_RATE_LIMIT_RESOURCES
            ),
            (
                "content_per_minute",
                RateLimitItemPerMinute(svc.github_content_requests_per_minute),
                "content",
            ),
            (
                "content_per_hour",
                RateLimitItemPerHour(svc.github_content_requests_per_hour),
                "content",
            ),
        )

    def _read_windows(self, tier: ValkeyCacheTier, installation: str) -> list[WindowStat]:
        storage = RedisStorage(
            "valkey://",
            connection_pool=tier.client.connection_pool,  # type: ignore[arg-type]
            key_prefix=WINDOW_KEY_PREFIX,
        )
        limiter = MovingWindowRateLimiter(storage)
        stats: list[WindowStat] = []
        for name, item, scope in self._window_specs():
            res = tier.client.call(limiter.get_window_stats, item, installation, scope)
            stats.append(
                WindowStat(
                    name=name,
                    limit=item.amount,
                    remaining=int(res.remaining),
                    reset_time=int(res.reset_time),
                )
            )
        return stats

    def _read_schedules(self, tier: ValkeyCacheTier, ref: RepoRef) -> dict[str, str]:
        raw = tier.client.execute("HGETALL", ref.valkey_key("sched"))
        return dict(sorted(_decode_hash(raw).items()))

    def _read_open_numbers(self, tier: ValkeyCacheTier, ref: RepoRef) -> list[int]:
        raw = tier.client.execute("SMEMBERS", open_items_key(ref))
        if not raw:
            return []
        nums: list[int] = []
        for member in raw:
            text = _decode(member)
            if text.isdigit():
                nums.append(int(text))
        return sorted(nums)

    def read_health(self) -> HealthSnapshot:
        tier = self._require_tier()
        try:
            sentinel = bool(int(tier.client.execute("EXISTS", SENTINEL_KEY)))
            halts: dict[str, str] = {}
            graphql_holds: dict[str, str] = {}
            limits_map: dict[str, list[WindowStat]] = {}
            now_ts = self._clock()
            for inst in self._installations():
                halt_raw = tier.client.execute("GET", service_key("halt", inst))
                if halt_raw is not None:
                    halts[inst] = _decode(halt_raw)
                hold_at = int(
                    tier.client.execute("EXPIRETIME", service_key("hold", f"graphql:{inst}"))
                )
                if hold_at > now_ts:
                    graphql_holds[inst] = datetime.fromtimestamp(hold_at, UTC).isoformat()
                limits_map[inst] = self._read_windows(tier, inst)
            schedules = {ref.key: self._read_schedules(tier, ref) for ref in self._managed_repos()}
        except (ValkeyError, ConnectionError, OSError) as exc:
            raise ValkeyReadError(f"valkey-roadmap read failed: {exc}") from exc

        if not sentinel or halts:
            status: Literal["ok", "degraded", "down"] = "down"
        elif graphql_holds or any(
            stat.remaining < 1 for stats in limits_map.values() for stat in stats
        ):
            status = "degraded"
        else:
            status = "ok"
        return HealthSnapshot(
            status=status,
            sentinel=sentinel,
            halts=halts,
            graphql_holds=graphql_holds,
            limits=limits_map,
            schedules=schedules,
        )

    def list_repos(self) -> list[RepoSummary]:
        tier = self._require_tier()
        try:
            summaries: list[RepoSummary] = []
            for ref in self._managed_repos():
                count = int(tier.client.execute("SCARD", open_items_key(ref)))
                schedules = self._read_schedules(tier, ref)
                summaries.append(RepoSummary(repo=ref.key, open_items=count, schedules=schedules))
            return summaries
        except (ValkeyError, ConnectionError, OSError) as exc:
            raise ValkeyReadError(f"valkey-roadmap read failed: {exc}") from exc

    def list_items(self, repo: str) -> list[ItemSummary]:
        tier = self._require_tier()
        ref = RepoRef(repo)
        try:
            numbers = self._read_open_numbers(tier, ref)
            if not numbers:
                return []
            commands = [("HGETALL", item_key(ref, num)) for num in numbers]
            rows = tier.client.pipeline(commands)
        except (ValkeyError, ConnectionError, OSError) as exc:
            raise ValkeyReadError(f"valkey-roadmap read failed: {exc}") from exc
        items: list[ItemSummary] = []
        for num, raw in zip(numbers, rows, strict=True):
            fields = _decode_hash(raw)
            if fields:
                items.append(_parse_item_hash(ref.key, num, fields))
        return items

    def get_item(self, repo: str, number: int) -> ItemSummary | None:
        tier = self._require_tier()
        ref = RepoRef(repo)
        try:
            raw = tier.client.execute("HGETALL", item_key(ref, number))
        except (ValkeyError, ConnectionError, OSError) as exc:
            raise ValkeyReadError(f"valkey-roadmap read failed: {exc}") from exc
        fields = _decode_hash(raw)
        if not fields:
            return None
        return _parse_item_hash(ref.key, number, fields)

    def list_runs(self, repo: str | None, item: int | None, since: float | None) -> list[RunRecord]:
        tier = self._require_tier()
        ref = RepoRef(repo) if repo else None
        try:
            return read_runs(tier.client, ref, item, since)
        except (ValkeyError, ConnectionError, OSError) as exc:
            raise ValkeyReadError(f"valkey-roadmap read failed: {exc}") from exc

    def get_run(self, repo: str, run_id: str) -> RunRecord | None:
        tier = self._require_tier()
        try:
            return read_run(tier.client, RepoRef(repo), run_id)
        except (ValkeyError, ConnectionError, OSError) as exc:
            raise ValkeyReadError(f"valkey-roadmap read failed: {exc}") from exc

    def list_insights(self, repo: str) -> list[InsightSummary]:
        tier = self._require_tier()
        ref = RepoRef(repo)
        try:
            raw = tier.client.execute("HGETALL", public_insights_key(ref.key))
        except (ValkeyError, ConnectionError, OSError) as exc:
            raise ValkeyReadError(f"valkey-roadmap read failed: {exc}") from exc
        fields = _decode_hash(raw)
        insights: list[InsightSummary] = []
        for field_id, raw_json in fields.items():
            try:
                data = json.loads(raw_json)
            except json.JSONDecodeError:
                continue
            if not isinstance(data, dict):
                continue
            raw_score = data.get("score", 0.0)
            try:
                score = float(raw_score)
            except TypeError, ValueError:
                score = 0.0
            raw_count = data.get("member_count", 0)
            try:
                member_count = int(raw_count)
            except TypeError, ValueError:
                member_count = 0
            insights.append(
                InsightSummary(
                    id=str(data.get("id") or field_id),
                    title=str(data.get("title") or ""),
                    kind=str(data.get("kind") or "insight"),
                    score=score,
                    state=str(data.get("state") or ""),
                    member_count=member_count,
                    issue_link=str(data.get("issue_link") or ""),
                )
            )
        return sorted(insights, key=lambda ins: (-ins.score, ins.id))

    def list_claims(self) -> list[ClaimSummary]:
        claims: list[ClaimSummary] = []
        for ref in self._managed_repos():
            for item in self.list_items(ref.key):
                if item.owner:
                    claims.append(
                        ClaimSummary(
                            repo=item.repo,
                            number=item.number,
                            title=item.title,
                            url=item.url,
                            owner=item.owner,
                            status=item.status,
                            updated_at=item.updated_at,
                        )
                    )
        return sorted(claims, key=lambda c: (c.repo, c.number))

    def list_budgets(self) -> list[InstallationBudget]:
        tier = self._require_tier()
        try:
            now_ts = self._clock()
            budgets: list[InstallationBudget] = []
            for inst in self._installations():
                halt_raw = tier.client.execute("GET", service_key("halt", inst))
                hold_at = int(
                    tier.client.execute("EXPIRETIME", service_key("hold", f"graphql:{inst}"))
                )
                hold_iso = (
                    datetime.fromtimestamp(hold_at, UTC).isoformat() if hold_at > now_ts else None
                )
                windows = self._read_windows(tier, inst)
                budgets.append(
                    InstallationBudget(
                        installation=inst,
                        halted=halt_raw is not None,
                        halt_reason=_decode(halt_raw) if halt_raw is not None else None,
                        graphql_hold_until=hold_iso,
                        windows=windows,
                    )
                )
            return budgets
        except (ValkeyError, ConnectionError, OSError) as exc:
            raise ValkeyReadError(f"valkey-roadmap read failed: {exc}") from exc


__all__ = [
    "ClaimSummary",
    "HealthSnapshot",
    "InsightSummary",
    "InstallationBudget",
    "ItemSummary",
    "RepoSummary",
    "RoadmapReader",
    "ValkeyReadError",
    "ValkeyReader",
    "WindowStat",
]
