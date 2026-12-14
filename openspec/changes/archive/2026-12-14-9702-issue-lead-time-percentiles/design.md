# Design: #9702 — Issue lead time percentiles and aging items

## Context

- `src/devops_cli/roadmap/project_review/catalog.yaml` computes listing facts from one shared `repos/{repo}/issues?state=all` read via `jq`.
- `IssueRecord` already carries `created_at`, `closed_at`, and `state_reason`, while `Item` dropped `created_at` and `closed_at` in `item_of`.
- `get_item_age_metrics` already calls `store.items()`, which returns open and closed items.

## Decisions

1. **Nearest-rank percentile in both `jq` and Python.** Use exact integer arithmetic: rank = `((p * n + 99) // 100)` (1-based), returning `empty` / `None` for an empty sample. This matches the issue acceptance criteria (1 h..20 h -> p50 = 10 h, p85 = 17 h) without adding a heavy numeric dependency.
2. **Zero new GitHub requests.** Both catalog facts reuse `query: repos/{repo}/issues?state=all`, and `get_item_age_metrics` filters `store.items()` in memory for completed issues closed in `(now - 7d, now]`.
3. **Missing value is never zero.** When the 7-day window holds no completed issue, `ItemPhaseMetric.aging_count` is `None` and `_emit_item_phases` emits no `devops_cli_roadmap_aging_items` series.
4. **Declared gauge instrument.** Declare `ROADMAP_AGING_ITEMS` (`devops_cli_roadmap_aging_items`, Gauge, unit `1`) in `src/devops_cli/telemetry/instruments.py` and regenerate `docs/TELEMETRY.md`.
