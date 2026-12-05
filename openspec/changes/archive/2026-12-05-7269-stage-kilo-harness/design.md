# Design: #7269

## Architecture

### 1. Settings & Engine Selection
- `DEFAULT_ROADMAP_STAGE_ENGINE = "coder"` (`Literal["coder", "kilo"]`) and `DEFAULT_ROADMAP_STAGE_ENGINE_SHARE = 0` (`0..100`) live in `src/devops_cli/config/defaults.py` and `RoadmapStageConfig` in `src/devops_cli/config/settings.py` with `Variable()`.
- `src/devops_cli/roadmap/stage/stage_engine.py` defines `StageEngine(StrEnum)` (`CODER`, `KILO`) and `select_stage_engine(item, job_name, *, engine, engine_share)`:
  - `engine == "kilo"` returns `StageEngine.KILO`.
  - `engine_share <= 0` returns `StageEngine.CODER`; `engine_share >= 100` returns `StageEngine.KILO`.
  - For `0 < engine_share < 100`, SHA-256 of `f"{item}:{job_name or ''}"` takes the low 32-bit unsigned integer; if `< (engine_share / 100.0) * (1 << 32)`, select `StageEngine.KILO`, else `StageEngine.CODER`.

### 2. Phase Dispatch & Kilo Adapter
- `prepare_stage_job` selects the engine once and writes `engine` to `StageAgentInput` (`work/input.json`) and `StageState` (`state/state.json`).
- `run_stage_agent` runs `_refuse_credentials()` and `_ready_workspace()` unconditionally before dispatching on `inputs.engine`:
  - `coder`: existing `build_stage_agent(...)` flow writing `out/plan.patch` and `out/outcome.json`.
  - `kilo`: `run_kilo_stage_agent(...)` in `src/devops_cli/roadmap/stage/stage_engine_kilo.py`, building `KILO_CONFIG_CONTENT` from the `stage` task AI config (OpenAI-compatible `baseURL`, API key, plugins/MCP disabled) in the scratch `HOME` from `_ready_workspace`, running `kilo run --auto --pure --format json --dir <clone> --model gateway/<model> <prompt>` under `run_subprocess` with the remaining deadline budget, parsing JSON event metrics, and writing `out/plan.patch`, `out/summary.json`, and `out/outcome.json`.
- Missing `kilo` executable before model call maps to `StageEnd.SETUP`; time budget expiry maps to `StageEnd.TIMEOUT`; spend-limit HTTP status maps to `StageEnd.SPEND_LIMIT`; non-zero CLI/provider errors map to `StageEnd.PROVIDER`.

### 3. Result Line & Per-Engine Grade Reporting
- `log_job_result(..., engine: str | None = None)` appends `engine=<name>` after `version=` when `engine` is given; stage job check-ins and attempt logs pass the resolved engine.
- `job_grade_report.py` relaxes `_FIELDS` to `(?: engine=(?P<engine>\S+))?$`, adds `EngineQueryKind` (`engine_counts`, `engine_first_passes`, `engine_tokens_sum`, `engine_seconds_sum`), builds `EngineGrade` entries on `WorkflowGrade.engines` (joining `plans_that_build` from `plan_outcome.py` when verdicts are present), and renders a per-engine table section in `render_grade_report`.
- `RUNNER_TOOLS` registers `_devtools("kilo", "job:stage")` without any `NOT_IN_RUNNER` entry.
