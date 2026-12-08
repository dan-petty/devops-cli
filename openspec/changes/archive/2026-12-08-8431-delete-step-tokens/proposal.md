# Proposal: #8431

## Why
`roadmap.stage.step_tokens` (`DEFAULT_ROADMAP_STAGE_STEP_TOKENS`) has no reader in `src/`. The stage planner that used it was deleted, and committed manifests already omit the key, so keeping the field, default constant, tests, and generated documentation leaves dead configuration behind.

## What Changes
- Remove `step_tokens` from `RoadmapStageConfig` in `src/devops_cli/config/settings.py`.
- Delete `DEFAULT_ROADMAP_STAGE_STEP_TOKENS` from `src/devops_cli/config/defaults.py`.
- Record `DEFAULT_ROADMAP_STAGE_STEP_TOKENS` in `REMOVED` in `tests/roadmap/test_roadmap_limit_classes.py`, remove `DEVOPS_CLI_ROADMAP_STAGE_STEP_TOKENS` from `tests/security/test_config_declarations.py`, and remove `step_tokens` references from `tests/roadmap/stage/test_roadmap_stage_settings.py` and `tests/k8s/test_k8s_configmap.py`.
- Add test coverage asserting `step_tokens` is absent from `RoadmapStageConfig.model_fields` and ignored when present in a config file, and regenerate `docs/` with `devops docs generate`.

## Capabilities
- `roadmap-stage-settings`: Removal of the unread `roadmap.stage.step_tokens` field and constant.
- `k8s-planner-run-job`: Updated template test scenario without `step_tokens`.

## Impact
- Drops dead config declarations and documentation entries while preserving backwards-compatible parsing if stale configs still list `step_tokens`.

## Feasibility
Confirmed against `src/devops_cli/config/settings.py:1590`, `src/devops_cli/config/defaults.py:1175`, `tests/roadmap/stage/test_roadmap_stage_settings.py`, `tests/k8s/test_k8s_configmap.py`, `tests/security/test_config_declarations.py:233`, and `tests/roadmap/test_roadmap_limit_classes.py:349`.

## Existing Tool Considered
Alternatives check recorded `not-applicable` on 2026-12-04 for a chore removing an unread Pydantic field; no open tool applies, and deleting the field and running `devops docs generate` is trivial.
