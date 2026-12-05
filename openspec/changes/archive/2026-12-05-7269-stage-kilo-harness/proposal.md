# Proposal: #7269

## Why

The stage Job currently runs only one engine, the stock `Coder` agent (`src/devops_cli/roadmap/stage/stage_agent.py`), which scored grade `60` (19 of 30) on Experiment 1 of `#6519`. To run Experiment 2 safely and compare open harnesses against `Coder` on live items without replacing `Coder` yet, the stage Job needs a pluggable engine adapter for the Kilo CLI behind the existing `prepare`/`agent`/`publish` phase contract.

## What Changes

1. Add `roadmap.stage.engine` (`"coder"` default, `"kilo"`) and `roadmap.stage.engine_share` (`0`..`100`, default `0`) settings in `src/devops_cli/config/settings.py` and `src/devops_cli/config/defaults.py`.
2. Add deterministic engine selection (`select_stage_engine`) hashing `(item, job_name)` in `src/devops_cli/roadmap/stage/stage_engine.py`, carrying the chosen engine through `StageAgentInput`, `StageState`, and `StageAttempt`.
3. Add the Kilo CLI stage engine adapter in `src/devops_cli/roadmap/stage/stage_engine_kilo.py`, invoked after `_refuse_credentials` and `_ready_workspace`, writing `out/plan.patch`, `out/summary.json`, and `out/outcome.json`.
4. Append `engine=<name>` after `version=` on stage result lines via `log_job_result` and parse/report per-engine grades (`EngineGrade`: grade, ratio, plans that build, first passes, tokens/success, seconds/success) in `src/devops_cli/roadmap/job_grade_report.py` and `src/devops_cli/roadmap/plan_outcome.py`.
5. Register `_devtools("kilo", "job:stage")` in `RUNNER_TOOLS` (`src/devops_cli/roadmap/runner_tools.py`).

## Capabilities

### Modified Capabilities
- `stage-agent-phase`: dispatch between `coder` and `kilo` engines behind `_refuse_credentials` and `_ready_workspace`
- `roadmap-job-grades`: parse `engine=` and render per-engine grade rows in `devops roadmap eval grades`
- `roadmap-implement-runner`: register `kilo` in `RUNNER_TOOLS` for `job:stage`

## Impact

- Affected modules: `config/defaults.py`, `config/settings.py`, `roadmap/job_result.py`, `roadmap/job_grade_report.py`, `roadmap/plan_outcome.py`, `roadmap/runner_tools.py`, `roadmap/stage/` (`stage.py`, `stage_job.py`, `stage_job_phases.py`, new `stage_engine.py`, `stage_engine_kilo.py`).
- Live two-engine trial execution stays tracked in `#7958`; `dan-petty/devtools#98` already provides `/usr/local/bin/kilo` (`7.8.40`).

## Feasibility

Confirmed in workspace `w-7269`:
- `/usr/local/bin/kilo` (`7.8.40`) is installed and supports `kilo run --auto --dir <clone> --format json --model <provider/model>` with `KILO_CONFIG_CONTENT` for OpenAI-compatible gateway URL and key isolation in a scratch `HOME`.
- `stage_job_phases.py` isolates credentials via `_refuse_credentials` and workspace hooks via `_ready_workspace`.
- `LokiFake` evaluates metric instant queries on `/loki/api/v1/query` including `engine=` regexp extraction.

## Existing Tool Considered

- **Kilo CLI** (`https://github.com/Kilo-Org/kilocode`, MIT, verdict `in-use` per issue alternatives check and already installed in devtools image via `dan-petty/devtools#98`): covers headless `kilo run --auto` repository editing. Lacks stage phase artifacts (`out/plan.patch`, `out/summary.json`, `out/outcome.json`), engine share selection, `engine=` result field, and per-engine grade rows, which this change adds (~250 lines).
