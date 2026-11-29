# Design: #5179 — Tool call errors by class across workflows

## Context
- `ROADMAP_TOOL_CALLS_TOTAL` (`src/devops_cli/telemetry/instruments.py`) currently emits 4 labels (`tool`, `row`, `toolset`, `outcome`) from `ToolboxClient` only (`stage` and `stage_verify`).
- `implement` (`ToolCallLog`), `stage_agent`, `refine`, `alternatives`, `fix_plan`, and `fix_checks` run tools without consistent counter emission or closed error classes.
- `AttemptContext` (`src/devops_cli/roadmap/job_result.py`) already attaches attempt-scoped metrics (`model_calls`, `tokens`, `cost_usd_micros`, `gh_requests`, `seconds`) to `roadmap job result:` lines.
- `devops roadmap eval grades` (`src/devops_cli/roadmap/job_grade_report.py`) executes LogQL instant queries against Loki over `RESULT_LINES`.

## Goals / Non-Goals
- **Goals**:
  - Extend `devops_cli_roadmap_tool_calls_total` with `error_class` over a closed 8-value `StrEnum` (`none`, `refused`, `exit_nonzero`, `timeout`, `output_cap`, `invalid_args`, `model_error`, `cli_usage`) and add `ToolOutcome.REFUSED = "refused"`.
  - Classify invalid arguments via pydantic-ai `Hooks(tool_validate_error=...)` (works across pydantic-ai 2.59 and 2.60+).
  - Classify `devops` usage errors via the usage-error recording signal (`src/devops_cli/telemetry/usage_errors.py`) and subprocess usage ledger activity without brittle error-message parsing.
  - Keep nonzero exit status visible on `Tool call:` lines (`exit <N>`) in `implement_tool_log.py`.
  - Add `tool_calls`, `tool_errors`, `tool_error_top`, and `tool_error_class` to `AttemptContext` / result lines and report per-tool/per-version error rates plus top 3 failing tools (with error classes and attempt failure classes) in `devops roadmap eval grades` when grade < 80.
  - Add `RoadmapToolErrorsRise` alert rule and `promtool test rules` coverage.
- **Non-Goals**:
  - Do not add a `repo` label to `devops_cli_roadmap_tool_calls_total`.
  - Do not scrape Prometheus from `devops roadmap eval grades`; read result lines from Loki only.

## Decisions
1. **Extend `devops_cli_roadmap_tool_calls_total` in place**: Add `error_class` to `start_run` (`error_class="none"`), `end_run`, and direct `emit_tool_call(...)` calls in `src/devops_cli/roadmap/tool_metrics.py`. Preserve `sum by (row, tool, toolset)` semantics in `RoadmapServiceToolUnused`.
2. **Unified error classification in tool wrappers**:
   - `ToolErrorHooks` / `Hooks(tool_validate_error=...)` records `outcome=ToolOutcome.ERROR, error_class=ToolErrorClass.INVALID_ARGS` before argument execution.
   - Tool helpers (`stage_tools.py`, `refine_investigation.py`, `page_fetch.py`, `stage_github.py`, `ask_tools.py`, `item_comments.py`, `mcp.py`) attach explicit `ToolErrorClass` on `error_answer` / `ToolReturn` metadata.
   - `implement_tool_log.py` emits via `emit_tool_call` with `row` (defaulting to `implement`, or `fix_checks` from `fix_checks_repair`) and `toolset="coder"`, classifying shell policy refusals as `outcome="refused", error_class="refused"`, nonzero exits as `outcome="error", error_class="exit_nonzero"` (preserving `exit <status>` on `Tool call:` output), timeouts as `timeout`, usage errors as `cli_usage`, output caps as `output_cap`, and validation errors as `invalid_args`.
   - `stage_agent.py` attaches tool error metrics hooks with `row="stage", toolset="coder"`.
   - `fix_plan` passes `task=fix_plan` / `fix_plan_review` through `ToolboxClient`, mapping them to `row="fix_plan"`.
   - `refine` and `alternatives` pass `row="refine", toolset="refine"` and `row="alternatives", toolset="alternatives"` into `investigate`.
3. **Usage-error signal (`cli_usage`)**:
   - `usage_errors.record_usage_error` advances an in-process counter (`usage_error_sequence()`) and appends to `usage-errors.jsonl`.
   - Tool dispatchers compare in-process `usage_error_sequence()` and, for shell commands, check `usage-errors.jsonl` growth in the step sandbox so both in-process `UsageError` and subprocess `devops` usage failures classify as `ToolErrorClass.CLI_USAGE`.
4. **Attempt result line & `implement` propagation**:
   - `AttemptContext` stores per-tool call/error counts and per-tool error class counts, emitting `tool_calls`, `tool_errors`, `tool_error_top` (highest error count, alphabetical tie-break, or `none`), and `tool_error_class` (dominant error class for `tool_error_top`, or `none`).
   - `StepOutcome` and `ImplementRecordKey.TOOL_STATS` propagate runner pod tool stats to `implement_submit.py` when the Service writes the `implement` result line.
5. **Grade report Loki queries (`job_grade_report.py`)**:
   - Append `GradeQueryKind.TOOL_CALLS` and `GradeQueryKind.TOOL_ERRORS` at the end of `GradeQueryKind` using `LokiFake`-compatible LogQL pipelines over `RESULT_LINES`.
   - Compute workflow and per-version `tool_rates`, rendering tool error rates beside each workflow and version when non-zero/present, and top 3 failing tools (with error classes and attempt failure classes) when grade is `70`, `60`, or `<60`.

## Risks / Trade-offs
- Adding new keys to `AttemptContext` changes result lines inside `attempt_context()` only; tests outside `attempt_context()` and snapshot fixtures with zero tool errors remain unchanged.
- `RoadmapToolErrorsRise` uses `outcome=~"error|refused"` rather than `error_class!="none"` so pre-upgrade series without `error_class` cannot trigger false positives when PromQL reads absent labels as `""`.
