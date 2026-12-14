# Design

## Context

`measure_useful` (`src/devops_cli/roadmap/resolve_measure.py`) previously measured only `resolve` items via `ResolveRecordKey.ANSWERED_AT` and incremented `devops_cli_roadmap_resolve_useful_total{useful}`. The `split` row (`src/devops_cli/roadmap/split/split.py`) records `split.parts` and `split.filed_at` on each stalled item.

## Decisions

1. **Single counter with `row` label**: Rename `devops_cli_roadmap_resolve_useful_total` to `devops_cli_roadmap_row_useful_total` with labels `row` (`resolve` | `split`) and `useful` (`true` | `false`). Rejected: a separate `devops_cli_roadmap_split_useful_total` counter, which duplicates queries.
2. **Shared 7-day window and helper**: Rename `CONST_ROADMAP_RESOLVE_USEFUL_DAYS` to `CONST_ROADMAP_USEFUL_DAYS` and parameterize `measure_useful(..., row: UsefulRow = UsefulRow.RESOLVE)` over the row's timestamp key, useful mark key, and predicate.
3. **Measure parts, not parent**: A split item stays open as the parent of its parts, so `_split_useful` inspects Status label events (excluding `status/new`) and close events on the part issues listed in `split.parts` within 7 days of `split.filed_at`.
4. **Dashboard query**: Update `Steward useful share` to aggregate `sum by (row)` over `devops_cli_roadmap_row_useful_total{job=~"$job"}` with `legendFormat: "{{row}}"`.
