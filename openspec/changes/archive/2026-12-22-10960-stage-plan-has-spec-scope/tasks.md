# Tasks

## 1. Behavior

- [x] 1.1 Pass `has_spec_scope` through `plan_texts` and read `.github/labels.yml` from `source` in `stage_job_phases.py`
  - Verification: `$ uv run pytest tests/roadmap/stage/test_roadmap_stage_candidate.py -q`

## 2. Documents

- [x] 2.1 Validate OpenSpec archive
  - Verification: `$ uv run devops openspec archive 10960-stage-plan-has-spec-scope`
