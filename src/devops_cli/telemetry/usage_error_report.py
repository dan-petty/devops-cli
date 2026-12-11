"""Aggregate, rank, and classify recorded CLI usage errors (#4840)."""

from __future__ import annotations

import json
import math
import re
from collections import Counter
from collections.abc import Iterable, Iterator, Mapping
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from enum import StrEnum
from pathlib import Path
from typing import Any, Final

from pydantic import BaseModel, ConfigDict

from devops_cli.core.api_fields import api_field_hint
from devops_cli.exceptions.validation import ValidationError
from devops_cli.telemetry.usage_errors import (
    LOG_BODY,
    VALUE_PLACEHOLDER,
    UsageCaller,
    UsageErrorKind,
    ledger_path,
)

DEFAULT_USAGE_ERRORS_SINCE: Final = "7d"
DEFAULT_USAGE_ERRORS_LIMIT: Final = 30
DEFAULT_USAGE_ERRORS_LOKI_LIMIT: Final = 5000
USAGE_ERRORS_LOGQL: Final = f'{{service_name="devops-cli"}} |= "{LOG_BODY}"'

_DURATION_RE: Final = re.compile(r"^([1-9]\d*)([smhdw])$", re.IGNORECASE)
_DURATION_SECONDS: Final[dict[str, int]] = {
    "s": 1,
    "m": 60,
    "h": 3600,
    "d": 86400,
    "w": 604800,
}


class UsageSource(StrEnum):
    """Input source for usage-error ranking."""

    LEDGER = "ledger"
    LOKI = "loki"


class CallerFilter(StrEnum):
    """Caller filter accepted by `devops telemetry usage-errors`."""

    ALL = "all"
    AGENT = "agent"
    PERSON = "person"
    CI = "ci"
    MCP = "mcp"


class ProposalClass(StrEnum):
    """Fix class assigned deterministically to a usage-error group."""

    RESOLVED = "resolved"
    HINTED = "hinted"
    PASSTHROUGH_CANDIDATE = "passthrough_candidate"
    ALIAS_CANDIDATE = "alias_candidate"
    FLAG_CANDIDATE = "flag_candidate"
    FEATURE_CANDIDATE = "feature_candidate"
    HELP_CANDIDATE = "help_candidate"


class UsageErrorRow(BaseModel):
    """One ranked usage-error group row in the report."""

    model_config = ConfigDict(frozen=True)

    kind: UsageErrorKind
    command_path: str
    name: str | None
    count: int
    distinct_days: int
    callers: list[str]
    first_date: str
    last_date: str
    suggestion: str | None
    proposal_class: ProposalClass
    is_proposal: bool


class UsageErrorReport(BaseModel):
    """Ranked usage-error report across a time window and source."""

    model_config = ConfigDict(frozen=True)

    source: UsageSource
    since: datetime
    until: datetime
    caller: CallerFilter
    total_records: int
    total_groups: int
    rows: list[UsageErrorRow]


@dataclass(slots=True)
class _GroupAccumulator:
    count: int = 0
    days: set[date] = field(default_factory=set)
    callers: set[UsageCaller] = field(default_factory=set)
    first_day: date | None = None
    last_day: date | None = None
    suggestions: Counter[str] = field(default_factory=Counter)
    hinted_any: bool = False

    def add(self, at: datetime, caller: UsageCaller, suggestion: str | None, hinted: bool) -> None:
        day = at.date() if at.utcoffset() == timedelta(0) else at.astimezone(UTC).date()
        self.count += 1
        self.days.add(day)
        self.callers.add(caller)
        if self.first_day is None or day < self.first_day:
            self.first_day = day
        if self.last_day is None or day > self.last_day:
            self.last_day = day
        if suggestion:
            self.suggestions[suggestion] += 1
        if hinted:
            self.hinted_any = True


def _parse_iso_timestamp(text: str) -> datetime:
    stripped = text.strip()
    try:
        parsed = datetime.fromisoformat(stripped)
    except ValueError as exc:
        raise ValidationError(
            f"Invalid timestamp or duration {text!r}. Use e.g. '7d', '24h', or ISO-8601 UTC."
        ) from exc
    return parsed.replace(tzinfo=UTC) if parsed.tzinfo is None else parsed.astimezone(UTC)


def parse_usage_window(
    since: str | datetime,
    until: str | datetime | None = None,
    *,
    now: datetime | None = None,
) -> tuple[datetime, datetime, str]:
    """Resolve `(--since, --until)` into aware UTC `(since_dt, until_dt, loki_since)`."""
    ref_now = (now or datetime.now(UTC)).astimezone(UTC)
    if until is None:
        until_dt = ref_now
    elif isinstance(until, datetime):
        until_dt = until.replace(tzinfo=UTC) if until.tzinfo is None else until.astimezone(UTC)
    else:
        until_dt = _parse_iso_timestamp(until)

    if isinstance(since, datetime):
        since_dt = since.replace(tzinfo=UTC) if since.tzinfo is None else since.astimezone(UTC)
        hours = max(1, math.ceil((until_dt - since_dt).total_seconds() / 3600))
        loki_since = f"{hours}h"
    else:
        raw = since.strip()
        match = _DURATION_RE.fullmatch(raw)
        if match is not None:
            amount = int(match.group(1))
            unit = match.group(2).lower()
            since_dt = until_dt - timedelta(seconds=amount * _DURATION_SECONDS[unit])
            loki_since = f"{amount}{unit}"
        else:
            since_dt = _parse_iso_timestamp(raw)
            hours = max(1, math.ceil((until_dt - since_dt).total_seconds() / 3600))
            loki_since = f"{hours}h"

    if since_dt > until_dt:
        raise ValidationError("The --since bound must not be later than --until.")
    return since_dt, until_dt, loki_since


def _rotated_ledger_paths(base: Path) -> list[Path]:
    """Return existing `usage-errors.jsonl` and its rotated backups in deterministic order."""
    if not base.parent.exists():
        return []
    prefix = f"{base.name}."
    backups: list[tuple[int, Path]] = []
    for candidate in base.parent.iterdir():
        if not candidate.name.startswith(prefix) or not candidate.is_file():
            continue
        suffix = candidate.name.removeprefix(prefix)
        if suffix.isdigit():
            backups.append((int(suffix), candidate))
    backups.sort(key=lambda item: item[0])
    paths = [path for _, path in backups]
    if base.is_file():
        paths.insert(0, base)
    return paths


def _stream_ledger_entries(
    base: Path,
) -> Iterator[tuple[datetime, UsageErrorKind, str, str | None, str | None, bool, UsageCaller]]:
    for file_path in _rotated_ledger_paths(base):
        with file_path.open("r", encoding="utf-8") as handle:
            for raw_line in handle:
                line = raw_line.strip()
                if not line:
                    continue
                payload = json.loads(line)
                at_raw = payload.get("at")
                kind_raw = payload.get("kind")
                caller_raw = payload.get("caller")
                if not isinstance(at_raw, str) or not kind_raw or not caller_raw:
                    continue
                at = datetime.fromisoformat(at_raw)
                if at.tzinfo is None:
                    at = at.replace(tzinfo=UTC)
                yield (
                    at,
                    UsageErrorKind(kind_raw),
                    str(payload.get("command_path") or ""),
                    payload.get("name"),
                    payload.get("suggestion"),
                    bool(payload.get("hinted", False)),
                    UsageCaller(caller_raw),
                )


def _try_iso(text: str | None) -> datetime | None:
    if not text:
        return None
    try:
        parsed = datetime.fromisoformat(text.strip())
    except ValueError:
        return None
    return parsed.replace(tzinfo=UTC) if parsed.tzinfo is None else parsed.astimezone(UTC)


def _parse_loki_timestamp(ts: str, fallback: str | None = None) -> datetime | None:
    stripped = ts.strip()
    if stripped.isdigit():
        sec, nsec = divmod(int(stripped), 1_000_000_000)
        return datetime.fromtimestamp(sec, tz=UTC) + timedelta(microseconds=nsec // 1000)
    return _try_iso(stripped) or _try_iso(fallback)


def _coerce_bool(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        return value.strip().lower() == "true"
    return bool(value)


def _extract_loki_fields(
    raw_line: str, entry_fields: dict[str, Any], stream_labels: dict[str, str]
) -> dict[str, Any]:
    merged: dict[str, Any] = {**stream_labels, **entry_fields}
    stripped = raw_line.strip()
    if stripped.startswith("{"):
        try:
            decoded = json.loads(stripped)
        except ValueError:
            decoded = None
        if isinstance(decoded, dict):
            attrs = decoded.get("attributes")
            if isinstance(attrs, dict):
                merged.update(attrs)
            merged.update({k: v for k, v in decoded.items() if k != "attributes"})
            return merged
    from devops_cli.k8s.logql import extract_fields_logfmt

    merged.update(extract_fields_logfmt(raw_line))
    return merged


def _field(fields: dict[str, Any], name: str) -> Any:
    prefixed = f"usage.{name}"
    if prefixed in fields:
        return fields[prefixed]
    return fields.get(name)


def _stream_loki_entries(
    *, loki_url: str, loki_since: str, loki_limit: int
) -> Iterator[tuple[datetime, UsageErrorKind, str, str | None, str | None, bool, UsageCaller]]:
    from devops_cli.k8s.logql import execute_loki_query, parse_logql_query

    result = execute_loki_query(
        parse_logql_query(USAGE_ERRORS_LOGQL),
        loki_url=loki_url,
        limit=loki_limit,
        since=loki_since,
    )
    for entry in result.entries:
        fields = _extract_loki_fields(entry.line, entry.fields, entry.stream_labels)
        body = fields.get("body")
        if body is not None and body != LOG_BODY:
            continue
        kind_raw = _field(fields, "kind")
        caller_raw = _field(fields, "caller")
        if not kind_raw or not caller_raw:
            continue
        at = _parse_loki_timestamp(
            entry.timestamp, fields.get("at") if isinstance(fields.get("at"), str) else None
        )
        if at is None:
            continue
        name = _field(fields, "name")
        suggestion = _field(fields, "suggestion")
        yield (
            at,
            UsageErrorKind(str(kind_raw)),
            str(_field(fields, "command_path") or ""),
            str(name) if isinstance(name, str) and name else None,
            str(suggestion) if isinstance(suggestion, str) and suggestion else None,
            _coerce_bool(_field(fields, "hinted")),
            UsageCaller(str(caller_raw)),
        )


def _is_resolved_now(kind: UsageErrorKind, command_path: str, name: str | None) -> bool:
    if kind not in (UsageErrorKind.UNKNOWN_COMMAND, UsageErrorKind.UNKNOWN_OPTION):
        return False
    if not name or name == VALUE_PLACEHOLDER:
        return False
    from devops_cli.core.command_resolver import resolve_command_path, resolve_devops_argv

    tokens = [*command_path.split(), name]
    if kind == UsageErrorKind.UNKNOWN_COMMAND:
        _, other_words = resolve_command_path(tokens)
        return other_words == 0
    return resolve_devops_argv(tokens) is None


def _hint_pairs() -> set[tuple[str, str]]:
    from devops_cli.core.usage_hints import load_usage_hints

    return {(entry.command_path, entry.typed) for entry in load_usage_hints()}


def _passthrough_config() -> tuple[dict[str, tuple[str, ...]], frozenset[str], Mapping[str, str]]:
    from devops_cli.core import passthrough

    paths = {
        tool_path: tuple(entry.devops_paths) for tool_path, entry in passthrough.REGISTRY.items()
    }
    return paths, frozenset(passthrough.NEVER_WRAPPED), passthrough.GROUP_TOOLS


def _strip_gh_prefix(tool_path: str) -> str:
    return tool_path.removeprefix("gh ") if tool_path.startswith("gh ") else tool_path


def _is_never_wrapped(
    cmd_words: tuple[str, ...],
    name: str,
    matched_tool: str,
    never_wrapped: frozenset[str],
) -> bool:
    if _strip_gh_prefix(matched_tool) in never_wrapped or matched_tool in never_wrapped:
        return True
    if cmd_words and cmd_words[0] == "gh":
        typed_gh_words = (*cmd_words[1:], *name.split())
        for verb in never_wrapped:
            verb_words = tuple(verb.split())
            if verb_words and typed_gh_words[: len(verb_words)] == verb_words:
                return True
    return False


def _matched_passthrough_tool(
    cmd_words: tuple[str, ...],
    passthrough_paths: Mapping[str, Iterable[str]],
) -> str | None:
    if not cmd_words:
        return None
    best: tuple[int, str] | None = None
    for tool_path, devops_paths in passthrough_paths.items():
        for devops_path in devops_paths:
            words = tuple(devops_path.split())
            if words and words[0] == "devops":
                words = words[1:]
            if len(words) >= len(cmd_words) and words[: len(cmd_words)] == cmd_words:
                candidate = (len(words), tool_path)
                if best is None or candidate > best:
                    best = candidate
    return None if best is None else best[1]


def _matched_group_tool(
    cmd_words: tuple[str, ...],
    group_tools: Mapping[str, str],
) -> str | None:
    if not cmd_words:
        return None
    best: tuple[int, str] | None = None
    for group_path, tool_name in group_tools.items():
        words = tuple(group_path.split())
        if (
            words
            and tool_name
            and len(cmd_words) >= len(words)
            and cmd_words[: len(words)] == words
        ):
            candidate = (len(words), tool_name)
            if best is None or candidate > best:
                best = candidate
    return None if best is None else best[1]


def _matched_passthrough_candidate_tool(
    kind: UsageErrorKind,
    command_path: str,
    name: str | None,
    passthrough_paths: Mapping[str, Iterable[str]],
    never_wrapped: frozenset[str],
    group_tools: Mapping[str, str],
) -> tuple[bool, str | None]:
    if kind != UsageErrorKind.UNKNOWN_COMMAND:
        return False, None
    if not name or name == VALUE_PLACEHOLDER:
        return False, None
    cmd_words = tuple(command_path.split())
    matched_tool = _matched_passthrough_tool(cmd_words, passthrough_paths)
    if matched_tool is not None:
        return not _is_never_wrapped(cmd_words, name, matched_tool, never_wrapped), None
    group_tool = _matched_group_tool(cmd_words, group_tools)
    if group_tool is None:
        return False, None
    if _is_never_wrapped(cmd_words, name, group_tool, never_wrapped):
        return False, None
    return True, group_tool


def _merge_suggestion(best_suggestion: str | None, api_hint: str | None) -> str | None:
    if not api_hint:
        return best_suggestion
    if not best_suggestion:
        return api_hint
    if api_hint in best_suggestion:
        return best_suggestion
    return f"{best_suggestion}; {api_hint}"


def _classify_group(
    kind: UsageErrorKind,
    command_path: str,
    name: str | None,
    best_suggestion: str | None,
    hinted_any: bool,
    hint_pairs: set[tuple[str, str]],
    passthrough_paths: Mapping[str, Iterable[str]],
    never_wrapped: frozenset[str],
    group_tools: Mapping[str, str],
) -> tuple[ProposalClass, str | None]:
    api_hint = (
        api_field_hint(command_path, name)
        if kind == UsageErrorKind.UNKNOWN_OPTION and name
        else None
    )
    if _is_resolved_now(kind, command_path, name):
        return ProposalClass.RESOLVED, best_suggestion
    if hinted_any or (name is not None and (command_path, name) in hint_pairs):
        return ProposalClass.HINTED, _merge_suggestion(best_suggestion, api_hint)
    is_passthrough, group_tool = _matched_passthrough_candidate_tool(
        kind, command_path, name, passthrough_paths, never_wrapped, group_tools
    )
    if is_passthrough:
        return ProposalClass.PASSTHROUGH_CANDIDATE, (
            group_tool if group_tool is not None else best_suggestion
        )
    if best_suggestion:
        return ProposalClass.ALIAS_CANDIDATE, _merge_suggestion(best_suggestion, api_hint)
    if kind == UsageErrorKind.UNKNOWN_OPTION:
        return ProposalClass.FLAG_CANDIDATE, api_hint
    if kind == UsageErrorKind.UNKNOWN_COMMAND:
        return ProposalClass.FEATURE_CANDIDATE, best_suggestion
    return ProposalClass.HELP_CANDIDATE, best_suggestion


def _most_frequent_suggestion(suggestions: Counter[str]) -> str | None:
    if not suggestions:
        return None
    best, _ = min(suggestions.items(), key=lambda item: (-item[1], item[0]))
    return best


def _aggregate_groups(
    records: Iterable[
        tuple[datetime, UsageErrorKind, str, str | None, str | None, bool, UsageCaller]
    ],
    *,
    since_dt: datetime,
    until_dt: datetime,
    caller_filter: CallerFilter,
) -> tuple[dict[tuple[UsageErrorKind, str, str | None], _GroupAccumulator], int]:
    groups: dict[tuple[UsageErrorKind, str, str | None], _GroupAccumulator] = {}
    total = 0
    target_caller = None if caller_filter == CallerFilter.ALL else UsageCaller(caller_filter.value)

    for at, kind, command_path, name, suggestion, hinted, caller in records:
        if at < since_dt or at > until_dt:
            continue
        if target_caller is not None and caller != target_caller:
            continue
        total += 1
        key = (kind, command_path, name)
        acc = groups.get(key)
        if acc is None:
            acc = _GroupAccumulator()
            groups[key] = acc
        acc.add(at, caller, suggestion, hinted)

    return groups, total


def _thresholds_from_settings() -> tuple[int, int]:
    from devops_cli.config.settings import load_settings

    telemetry = load_settings().telemetry
    return telemetry.usage_errors_min_count, telemetry.usage_errors_min_days


def build_usage_error_report(
    *,
    since: str | datetime = DEFAULT_USAGE_ERRORS_SINCE,
    until: str | datetime | None = None,
    caller: CallerFilter = CallerFilter.ALL,
    source: UsageSource = UsageSource.LEDGER,
    limit: int = DEFAULT_USAGE_ERRORS_LIMIT,
    loki_url: str | None = None,
    loki_limit: int = DEFAULT_USAGE_ERRORS_LOKI_LIMIT,
    min_count: int | None = None,
    min_days: int | None = None,
    now: datetime | None = None,
    base_ledger_path: Path | None = None,
    passthrough_paths: Mapping[str, Iterable[str]] | None = None,
) -> UsageErrorReport:
    """Stream ledger backups or query Loki once, filter the window, and rank usage-error groups."""
    if limit < 0:
        raise ValidationError("--limit must be zero or greater.")

    since_dt, until_dt, loki_since = parse_usage_window(since, until, now=now)
    cfg_min_count, cfg_min_days = _thresholds_from_settings()
    threshold_count = cfg_min_count if min_count is None else min_count
    threshold_days = cfg_min_days if min_days is None else min_days

    if source == UsageSource.LEDGER:
        records = _stream_ledger_entries(base_ledger_path or ledger_path())
    else:
        from devops_cli.k8s.logql import resolve_loki_url

        records = _stream_loki_entries(
            loki_url=resolve_loki_url(loki_url),
            loki_since=loki_since,
            loki_limit=loki_limit,
        )

    groups, total_records = _aggregate_groups(
        records,
        since_dt=since_dt,
        until_dt=until_dt,
        caller_filter=caller,
    )
    hint_pairs = _hint_pairs() if groups else set()
    registry_paths, never_wrapped, group_tools = _passthrough_config()
    active_paths = registry_paths if passthrough_paths is None else passthrough_paths

    ordered_keys = sorted(
        groups.items(),
        key=lambda item: (-item[1].count, item[0][0].value, item[0][1], item[0][2] or ""),
    )

    rows: list[UsageErrorRow] = []
    for (kind, command_path, name), acc in ordered_keys[:limit]:
        best_suggestion = _most_frequent_suggestion(acc.suggestions)
        proposal_class, row_suggestion = _classify_group(
            kind,
            command_path,
            name,
            best_suggestion,
            acc.hinted_any,
            hint_pairs,
            active_paths,
            never_wrapped,
            group_tools,
        )
        distinct_days = len(acc.days)
        rows.append(
            UsageErrorRow(
                kind=kind,
                command_path=command_path,
                name=name,
                count=acc.count,
                distinct_days=distinct_days,
                callers=sorted(c.value for c in acc.callers),
                first_date=acc.first_day.isoformat() if acc.first_day else "",
                last_date=acc.last_day.isoformat() if acc.last_day else "",
                suggestion=row_suggestion,
                proposal_class=proposal_class,
                is_proposal=acc.count >= threshold_count and distinct_days >= threshold_days,
            )
        )

    return UsageErrorReport(
        source=source,
        since=since_dt,
        until=until_dt,
        caller=caller,
        total_records=total_records,
        total_groups=len(groups),
        rows=rows,
    )


def format_group_label(row: UsageErrorRow) -> str:
    """Compact group identifier for table rendering."""
    target = " ".join(part for part in (row.command_path, row.name) if part)
    return f"{row.kind.value}: {target}" if target else row.kind.value


def row_to_table_cells(row: UsageErrorRow) -> list[str]:
    """Render one `UsageErrorRow` as plain table cells."""
    return [
        format_group_label(row),
        str(row.count),
        str(row.distinct_days),
        ", ".join(row.callers),
        row.first_date,
        row.last_date,
        row.suggestion or "",
        row.proposal_class.value,
        "yes" if row.is_proposal else "no",
    ]


__all__ = [
    "DEFAULT_USAGE_ERRORS_LIMIT",
    "DEFAULT_USAGE_ERRORS_LOKI_LIMIT",
    "DEFAULT_USAGE_ERRORS_SINCE",
    "USAGE_ERRORS_LOGQL",
    "CallerFilter",
    "ProposalClass",
    "UsageErrorReport",
    "UsageErrorRow",
    "UsageSource",
    "build_usage_error_report",
    "format_group_label",
    "parse_usage_window",
    "row_to_table_cells",
]
