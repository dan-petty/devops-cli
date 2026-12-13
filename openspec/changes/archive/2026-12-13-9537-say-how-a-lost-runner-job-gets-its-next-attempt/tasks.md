# Tasks

## 1. Documents

Kind: docs. Changes: `docs/SERVICE_PATTERNS.md`, `docs/CLUSTER.md`.

- [x] 1.1 Write RL4 for the stage Job and the runner Job, and add the item **A lost run** to Runner Jobs in `docs/CLUSTER.md`.
  - Verification: `$ uv run devops docs generate && uv run devops docs check`
- [x] 1.2 Name the tests that exist for the stage exit 75 and for the new attempt of `implement` and `fix-checks`.
  - Verification: `$ uv run pytest tests/roadmap/stage/test_roadmap_stage_prepare_ends.py tests/roadmap/test_roadmap_stop_clear.py::test_a_job_that_ended_without_a_result_is_continued tests/roadmap/test_roadmap_fix_checks_row.py::test_a_job_with_no_result_line_is_none_and_gets_the_next_attempt_after_its_wait -q`

## 2. Spec

Kind: other (spec). Changes: `openspec/changes/9537-say-how-a-lost-runner-job-gets-its-next-attempt/specs/roadmap-implement-runner/spec.md`.

- [x] 2.1 Add the requirement of `roadmap-implement-runner`.
  - Verification: `$ uv run devops openspec validate 9537-say-how-a-lost-runner-job-gets-its-next-attempt --strict`
