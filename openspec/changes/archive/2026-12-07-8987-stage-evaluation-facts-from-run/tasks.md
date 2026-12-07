# Tasks

## 1. Behavior

- [x] 1.1 Write failing tests for Coder trace fact extraction, `publish` failure forwarding, and `unknown` counts on missing traces.
  - Verification: `$ UV_COMPILE_BYTECODE=0 uv run pytest tests/roadmap/test_attempt_evaluation.py -q`
- [x] 1.2 Add `grep`/`list_files` to `_SEARCH_TOOLS`, `int | None` / `unknown` handling to `RunFacts` and `build_run_facts`, and trace-fact wiring across `run_stage_agent`, `StageOutcome`, `StageAttempt`, `check_in`, and `deadline_end`.
  - Verification: `$ UV_COMPILE_BYTECODE=0 uv run pytest tests/roadmap/test_attempt_evaluation.py tests/roadmap/stage/test_roadmap_stage_agent_phase.py tests/roadmap/stage/test_roadmap_stage_publish.py tests/roadmap/stage/test_roadmap_stage_job.py -q`

## 2. Documents

- [x] 2.1 Update `openspec/specs/roadmap-attempt-evaluation/spec.md` and validate/archive the change.
  - Verification: `$ openspec validate 8987-stage-evaluation-facts-from-run --strict`
