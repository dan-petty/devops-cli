# 8474: Delete the Jev completeness check

## Why

The Jev completeness check (`roadmap.stage.jev_completeness`, default `False`) has no active decision point (`stage_ready.completeness` removed in PR #8280), its prerequisite closed as not planned (#4317), and its pilot resulted in no-go. Removing its modules, command, counter, setting, fixtures, and spec requirements keeps the codebase clean without affecting active behavior.

## What Changes

- Remove `src/devops_cli/roadmap/jev_completeness.py`, `src/devops_cli/roadmap/jev_completeness_eval.py`, and `src/devops_cli/commands/roadmap_eval_completeness.py` (`devops roadmap eval completeness`).
- Remove `_jev_holds` from `src/devops_cli/roadmap/watch_row.py`, `StageRecordKey.JEV` from `src/devops_cli/roadmap/stores/store.py`, `max_diff_tokens` from `src/devops_cli/ai/jev.py`, `ROADMAP_JEV_COMPLETENESS_TOTAL` from `src/devops_cli/telemetry/instruments.py`, `RoadmapStageConfig.jev_completeness` from `src/devops_cli/config/settings.py`, and completeness constants/texts/help entries.
- Remove `tests/roadmap/test_jev_completeness.py`, `tests/roadmap/test_jev_completeness_eval.py`, `tests/fixtures/roadmap_eval/completeness/`, and update `test_roadmap_watch_row.py`, `test_roadmap_limit_classes.py`, `test_config_declarations.py`, `test_jev.py`, and `tests/module_durations.json`.
- Regenerate docs (`docs/TELEMETRY.md`, `docs/CONFIGURATION.md`, `docs/ENV_VARS.md`, `docs/commands/roadmap.md`) and update `docs/ROADMAP_WORKFLOW.md` and OpenSpec specs (`roadmap-stage/ready` and `jev-limits`).
