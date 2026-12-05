## 1. Settings & Engine Selection

- [x] Add `StageEngineMode`, `DEFAULT_ROADMAP_STAGE_ENGINE`, and `DEFAULT_ROADMAP_STAGE_ENGINE_SHARE` to `src/devops_cli/config/defaults.py`, `RoadmapStageConfig.engine` / `engine_share` to `src/devops_cli/config/settings.py`, and register the limit entry in `tests/roadmap/test_roadmap_limit_classes.py`.
- [x] Add `StageEngine` and deterministic `select_stage_engine` in `src/devops_cli/roadmap/stage/stage_engine.py`, tested in `tests/roadmap/stage/test_roadmap_stage_engine.py` and `tests/security/test_config_declarations.py`.

## 2. Kilo Adapter & Phase Integration

- [x] Add `src/devops_cli/roadmap/stage/stage_engine_kilo.py` implementing headless `kilo run --auto` execution in the isolated clone environment and JSON event aggregation.
- [x] Update `src/devops_cli/roadmap/stage/stage_job_phases.py` (`StageAgentInput`, `StageState`, `run_stage_agent`, `_Publish`, `prepare_stage_job`) so Kilo runs after `_refuse_credentials` and writes `out/plan.patch`, `out/summary.json`, and `out/outcome.json`, verified in `tests/roadmap/stage/test_roadmap_stage_engine_kilo.py` and `tests/roadmap/stage/test_roadmap_stage_agent_phase.py`.

## 3. Result Line, Grade Report & Runner Tools

- [x] Add optional `engine=` suffix after `version=` in `src/devops_cli/roadmap/job_result.py` and pass it from `src/devops_cli/roadmap/stage/stage.py`, `src/devops_cli/roadmap/stage/stage_job.py`, and `src/devops_cli/roadmap/stage/stage_job_phases.py`, tested in `tests/roadmap/stage/test_roadmap_stage_job_entry.py`.
- [x] Add `EngineQueryKind`, `EngineGrade`, and per-engine grade parsing/rendering in `src/devops_cli/roadmap/job_grade_report.py` and `src/devops_cli/roadmap/plan_outcome.py`, tested in `tests/roadmap/test_job_grade_report.py`.
- [x] Register `_devtools("kilo", "job:stage")` in `src/devops_cli/roadmap/runner_tools.py`, tested in `tests/roadmap/test_roadmap_runner_tools.py`.
- [x] Run targeted pytest suites, `make lint` / `uv run devops docs check`, and archive the change.
