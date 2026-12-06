# Design

## Decisions
- Implement `parse_time_option(text, now=None)` in `src/devops_cli/prometheus/client.py` checking non-negative decimals (`^\d+(?:\.\d+)?$`) first, relative durations (`^\d+[smhd]$` via `parse_duration`) second, and offset-aware RFC 3339 timestamps (`datetime.fromisoformat` requiring `tzinfo is not None`) third.
- Keep `parse_duration` untouched for dashboard/query helpers (`pipeline_dashboard.py`, `dashboard_queries.py`).
- Evaluate `--start` and `--end` before `if dry_run or is_dry_run():` so invalid inputs fail with exit code 2 (`typer.BadParameter`) and `--dry-run` plans identical timestamps to live requests.

## Rejected alternatives
- **Editing only help texts**: rejected because relative `--end` and RFC 3339 `--start` remain broken.
- **Putting time parsing inline in `commands/prometheus.py`**: rejected because `query_range` and `analyze` share one parser cleanly in `client.py`.
