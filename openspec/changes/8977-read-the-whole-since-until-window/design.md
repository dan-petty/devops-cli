# Design

## Context

See `proposal.md` for the motivation.

- `_stream_loki_entries` (`src/devops_cli/telemetry/usage_error_report.py:280-315`) calls `execute_loki_query` with `limit` and `since` and with no `start` or `end`. The local filter of `_aggregate_groups` (`:499`) keeps `since_dt <= at <= until_dt`.
- `read_result_lines` (`src/devops_cli/roadmap/version_compare.py:144-191`) holds the only page loop of the repository. It sets the next `end` to `oldest_ns - 1` (`:188`) and keeps the key of each entry in a `seen` set.
- `execute_loki_query` (`src/devops_cli/k8s/logql.py:365-445`) sends `direction=BACKWARD`, takes `start` and `end` as strings, and returns `entries[:limit]`.
- `plan_telemetry_usage_errors` (`src/devops_cli/telemetry/telemetry_plans.py:141-168`) prints `since` and `max(limit, 5000)`. It has 3 call sites: `src/devops_cli/commands/telemetry.py:583`, and `src/devops_cli/roadmap/steps/usage_errors.py:182` and `:230`, which pass `since="7d"` and `limit=30`.
- `parse_usage_window` (`src/devops_cli/telemetry/usage_error_report.py:140-174`) returns `loki_since`, a duration text. It has 2 call sites, and both use it only to fill the request or the plan.

## Goals / Non-Goals

**Goals:**
- One path of the Loki client for a fixed window, which both readers call.
- The bounds of each request equal the `--since`/`--until` window of the command, with `--until` inclusive.
- Each request asks for at most the cap of the server.
- Each entry of the window is returned one time, also when a group of entries with one timestamp crosses a page boundary.

**Non-Goals:**
- `devops k8s logs` keeps its `since` duration: the requirement "Direct LogQL passthrough to Loki" of `k8s-logs` gives it, and it reads the newest lines on purpose.
- `roadmap/plan_outcome.py:397`, `roadmap/judge_verdict.py:316` and `roadmap/project_review/sre.py:331` keep their single `execute_loki_query` call. Each sends `start` and `end` today, so its window is right; its one-page cap is the item #6496 records.
- No warning for a truncated read. The page loop removes the truncation, so a warning would report a state that no longer exists.

## Decisions

### One helper `read_loki_window` in the Loki client

```python
def read_loki_window(
    query: LogQLQuery,
    loki_url: str,
    *,
    start: datetime,
    end: datetime,
    page_limit: int = CONST_LOKI_PAGE_LIMIT,
    end_inclusive: bool = False,
    headers: Mapping[str, str] | None = None,
    level: EgressLevel = EgressLevel.PRIVATE,
) -> Iterator[LogEntry]:
```

It yields each entry one time, in the order of the pages, newest page first. Each request passes `start` and `end` to `execute_loki_query`, so no request holds `since`. Both readers call it, and neither imports `execute_loki_query`.

The generator keeps the report from holding one more copy of the entries that `execute_loki_query` already returns as a list.

### The page rule: oldest timestamp plus 1 ns, with a seen set

Loki returns only the entries whose timestamp is lower than `end`. A full page can cut a group of entries that share the oldest timestamp. The next `end` is `oldest_ns + 1`, so the next page holds the rest of that group, and the helper drops the `(timestamp, line)` keys that it already returned.

The loop stops at three points: an empty page, a page shorter than `page_limit`, or a page that adds no new entry. The last point keeps a group of more than `page_limit` entries with one timestamp from looping for ever.

### The bounds are aware UTC datetimes, converted one time

`_to_ns(moment)` in `logql.py` is `int(utc.timestamp()) * 1_000_000_000 + utc.microsecond * 1000`. The form of `version_compare.py:91`, `int(moment.timestamp() * 1_000_000_000)`, loses the sub-second part above 2^53 ns.

`_stream_loki_entries` passes `end_inclusive=True`, so its first request holds `end` equal to the nanosecond epoch of `--until` plus 1. Loki `end` is exclusive and the local filter keeps `--until` inclusive (`usage_error_report.py:499`), so the two bounds agree.

`read_result_lines` keeps its exclusive `end`: its callers give half-open windows, such as `now - 28 days .. now` at `src/devops_cli/commands/roadmap_eval_grades.py:137`.

### The page size is a constant of the server cap

`CONST_LOKI_PAGE_LIMIT: Final[int] = 5000` goes in `src/devops_cli/config/constants.py`, in the form of `CONST_GITHUB_DEFAULT_PAGE_SIZE` (`:1108`), with a comment that names `max_entries_limit_per_query`. It equals the Loki default of that setting, so Loki refuses no request for its size. Three packages read it: `k8s/logql.py`, `roadmap/version_compare.py` and `telemetry/telemetry_plans.py`.

`read_result_lines` keeps its `limit` parameter as the page size, because a test passes 2. `_LOKI_PAGE_LIMIT` of `version_compare.py:29` is deleted.

### `loki_since` goes

`parse_usage_window` returns `(since_dt, until_dt)`, and the `math` import goes with the hour count. A duration text lets Loki resolve the window against now again, which is the defect.

### The plan shows the window

`plan_telemetry_usage_errors(*, source: str, start: datetime, end: datetime, loki_url: str | None = None)` prints `query=<LogQL> (start=<iso>, end=<iso>, limit=5000)`. `<iso>` is the UTC time in `isoformat(timespec="seconds")` with `Z` for the offset, such as `2026-11-13T00:00:00Z`. The plan holds one request: the first page of the paged read.

`src/devops_cli/roadmap/steps/usage_errors.py` passes `parse_usage_window(DEFAULT_USAGE_ERRORS_SINCE, now=now)` at `:230`, which is the window that `build_usage_error_report` reads in the same function, and `parse_usage_window(DEFAULT_USAGE_ERRORS_SINCE)` at `:182`, which takes now. The import `DEFAULT_USAGE_ERRORS_LIMIT` goes.

## Rejected alternatives

- The loop stays in `version_compare.py` and `usage_error_report.py` gets a second one. Rejected: two copies of the boundary rule drift apart, and the second copy repeats the rule of `src/devops_cli/roadmap/version_compare.py:188`.
- The next `end` is `oldest_ns - 1`. Rejected: Loki returns only the entries below `end`, so the entries of the oldest timestamp that did not fit on the page are never read. `read_result_lines` loses them today.
- The helper takes nanosecond integers. Rejected: each caller repeats the conversion, and the epoch unit sits in 3 modules.
- The helper returns a list. Rejected: `_stream_loki_entries` yields records, and a list holds every entry of the window in one more place.
- `max(limit, 5000)` stays the Loki line limit. Rejected: a `--limit` over 5,000 asks for more lines than `max_entries_limit_per_query` allows, and the row count sets the read depth (`src/devops_cli/commands/telemetry.py:586`, `:600`).
- The plan keeps `since=<text>`. Rejected: it would show a parameter that no request sends and would hide the window.
- Warn when a read returns 5,000 lines. Rejected: the count stays wrong, and a caller such as #6496 must split the window by hand.

## Risks / Trade-offs

- A window over 5,000 lines costs more requests → one request for each 5,000 lines, each under the cap of the server. The read stops at the first short page, so a small window costs one request, as today.
- A group of more than 5,000 entries with one timestamp loses its older part → the read stops at a page that adds no entry rather than looping. No timestamp group of this CLI is that large.
- The seen set grows with the window → one `(timestamp, line)` tuple for each entry. `read_result_lines` already returns every attempt, and the report already holds every group, so the set adds no new order of memory.
- `--limit` no longer deepens the read → a window under 5,000 lines prints the same rows as today, and a larger window is now complete instead of truncated. The help of `--limit` already states the printed rows (`docs/commands/telemetry.md:130`).
- `execute_loki_query` keeps its `since` branch for `execute_logql_query` → the branch stays, because `devops k8s logs` sends `since` (`k8s-logs`, "Direct LogQL passthrough to Loki"). No reader of a fixed window takes it.

## Open Questions

None. The dependency #8943 is closed, and `--loki-url` is in the tree.
