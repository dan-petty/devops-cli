# Tasks: Log tokens on intake result lines

- [x] Add `embed_tokens` / `propose_tokens` hooks in `tests/support/roadmap_intake.py` and failing tests in `tests/roadmap/intake/test_roadmap_intake_job_result.py`.
- [x] Add `tokens: int = 0` to `IntakeDecision`, attribute embedding batch and triage tokens in `_Planner`, and log `tokens` in `apply_intake` (`src/devops_cli/roadmap/intake/intake.py`).
- [x] Update `openspec/specs/roadmap-intake-writes/spec.md` and run `devops ci --check` and `devops ci fail-to-pass --base origin/main`.
