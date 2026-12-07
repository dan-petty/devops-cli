# Tasks

## 1. Behavior

- [x] 1.1 Write failing tests for `usage_errors` step filtering, grouping, mode gating, safe bodies, CLI execution, hints, and Kubernetes manifests
  - Verification: `$ uv run pytest -q tests/roadmap/steps/test_roadmap_step_usage_errors.py tests/commands/test_roadmap_step_usage_errors.py`
- [x] 1.2 Add `RoadmapUsageErrorsConfig`, `usage_errors` step module and CLI command, `usage_hints.yaml` `by_design` entries, and `k8s/devops/` manifests
  - Verification: `$ uv run pytest -q tests/roadmap tests/telemetry tests/core tests/commands/k8s`

## 2. Documents

- [x] 2.1 Regenerate docs, validate OpenSpec change, and run `make lint` and `devops test fail-to-pass`
  - Verification: `$ npm exec --offline -- openspec validate --all --strict && make lint`
