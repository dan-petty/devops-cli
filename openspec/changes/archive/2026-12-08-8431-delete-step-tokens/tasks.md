# Tasks

## 1. Tests First (RED)

- [x] 1.1 Add failing test in `tests/roadmap/stage/test_roadmap_stage_settings.py` asserting `"step_tokens"` is absent from `RoadmapStageConfig.model_fields` and stale `step_tokens` in config YAML is ignored
  - Verification: `$ UV_COMPILE_BYTECODE=0 uv run pytest tests/roadmap/stage/test_roadmap_stage_settings.py -q`

## 2. Implementation

- [x] 2.1 Remove `step_tokens` from `src/devops_cli/config/settings.py` and `DEFAULT_ROADMAP_STAGE_STEP_TOKENS` from `src/devops_cli/config/defaults.py`
  - Verification: `$ ! git grep -n step_tokens -- src k8s`
- [x] 2.2 Clean `step_tokens` and `DEFAULT_ROADMAP_STAGE_STEP_TOKENS` / `DEVOPS_CLI_ROADMAP_STAGE_STEP_TOKENS` from `tests/roadmap/stage/test_roadmap_stage_settings.py`, `tests/k8s/test_k8s_configmap.py`, `tests/security/test_config_declarations.py`, and `tests/roadmap/test_roadmap_limit_classes.py`
  - Verification: `$ UV_COMPILE_BYTECODE=0 uv run pytest tests/k8s/test_k8s_configmap.py tests/roadmap/stage/test_roadmap_stage_settings.py tests/security/test_config_declarations.py tests/roadmap/test_roadmap_limit_classes.py -q`

## 3. Documents and Gates

- [x] 3.1 Run `UV_COMPILE_BYTECODE=0 uv run devops docs generate`, verify `! git grep -n step_tokens -- src tests k8s docs`, `UV_COMPILE_BYTECODE=0 uv run devops docs check`, and `UV_COMPILE_BYTECODE=0 make lint`
  - Verification: `$ UV_COMPILE_BYTECODE=0 make lint`
