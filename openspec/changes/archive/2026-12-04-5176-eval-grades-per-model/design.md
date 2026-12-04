# Design

## Decisions
1. **Model and route pattern on the result line**: Keep `_name()` (`[A-Za-z0-9_.-]{1,64}`) unchanged for workflow enums and failure classes, and add `_model_name()` (`[A-Za-z0-9_.:/-]{1,128}`) for `model` and `route` fields so `qwen3.8:27b`, `local/qwen3.8:27b`, `openrouter/deepseek/deepseek-v4.1-flash-1017`, and `anthropic/claude-sonnet-5-5` pass unmasked.
2. **Most-frequent served model and input token percentiles**: Record each request's `(served_model, route, input_tokens)` in `AttemptContext` (and in `ToolStats` / `ImplementRecordKey.TOOLS` for pod-isolated `implement` runs). Select the most frequent served model (breaking ties alphabetically), count distinct served models as `models`, and compute integer `input_tokens_p50` (`round(median(...))`) and `input_tokens_max`. In `record_run_spend`, pass per-reply samples and request counts so both metrics (`AI_REQUESTS_TOTAL`) and `AttemptContext` reflect individual model requests while keeping one `ai_spend_records` row per run.
3. **Reuse existing pricing/tier helpers and `statsmodels`**: Derive `hosted` using `_is_local_tier` from `ai.spend.pricing` (`not _is_local_tier(route or model)`). Derive `context_window` from `load_settings().ai.for_task(task).context_window`. Compute Wilson intervals via `wilson_interval` (`statsmodels`).
4. **Tier thresholds & owner hold as module constants**: Put `_LOCAL_GRADE_FLOORS`, `_FRONTIER_MAX_GRADE`, `_CAPABILITY_CLASSES`, `_HELD_FRONTIER_MODEL = "claude-sonnet-5-5"`, and `_HELD_FRONTIER_DATE = "2026-11-11"` in `roadmap/job_grade_report.py`. Do not touch Grafana dashboards (#3655) or `grade-check` issues (#5173); those consume the report output.

## Rejected alternatives
- **Use route name only without `model=`**: `local/qwen3.8:27b` still holds `:` and `/`, and does not distinguish served fallbacks (`answered`).
- **Replace `:` and `/` with `-`**: Collides distinct model/route identifiers and breaks joins with `ai.tasks.*` config.
- **Put thresholds in settings**: Thresholds are measured analysis rules, not runtime configuration.
